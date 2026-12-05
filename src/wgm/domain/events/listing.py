"""`/wgm event list`: upcoming events, and ones that started in the last hour, a
page at a time.

A server can have many events planned, and a Discord message holds only 2,000
characters, so the list shows a few events per page with Prev and Next
buttons. The page is in the button's custom_id: a press reads that page again
and replaces the private reply.
"""

from typing import Any

from advanced_alchemy.filters import LimitOffset
from advanced_alchemy.service import OffsetPagination

from wgm.db.models import Event
from wgm.domain.discord.context import NO_PINGS, CommandContext
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import (
    InteractionResponse,
    InteractionResponseType,
    MessageData,
    MessageFlags,
)
from wgm.domain.events.posting import waiting_line
from wgm.domain.events.roster import (
    LISTED_AFTER_START,
    closing_line,
    heading,
    reasons,
    tally,
)
from wgm.domain.events.services import EventServices
from wgm.domain.statics.buttons import build_buttons

PREFIX = "eventlist"
"""custom_id prefix of the Prev and Next buttons."""
PER_PAGE = 5
MESSAGE_LIMIT = 2000
"""Discord's limit on a message's text."""
HEADER_ROOM = 100
"""Kept free for the page line above the events."""
BLOCK_ROOM = (MESSAGE_LIMIT - HEADER_ROOM) // PER_PAGE - 2
"""Characters each event may use, less the blank line between events."""
ACTION_ROW, BUTTON, SECONDARY = 1, 2, 2


def fit(line: str, room: int) -> str:
    """Shorten a comma-separated line to `room` characters, ending in "…"."""
    if len(line) <= room:
        return line
    return line[: room - 1].rsplit(", ", 1)[0] + "…"


def block(event: Event, number: int, ctx: CommandContext, *, admin: bool) -> str:
    """One event: its number in the list, heading, when it posts or closes, the
    tally, and for admins the reasons for not attending, shortened to fit the
    event's room."""
    status = (
        waiting_line(event, ctx.now) if event.waiting else closing_line(event, ctx.now)
    )
    text = "\n".join((f"**{number}.** {heading(event)}", status, tally(event)))
    absent = reasons(event) if admin else ""
    room = BLOCK_ROOM - len(text) - 1
    return f"{text}\n{fit(absent, room)}" if absent else text


def _pages(result: OffsetPagination[Event]) -> int:
    return max(-(-result.total // PER_PAGE), 1)


def _nav(page: int, pages: int) -> dict[str, Any]:
    """Prev and Next, greyed out at the ends."""
    return {
        "type": ACTION_ROW,
        "components": [
            {
                "type": BUTTON,
                "style": SECONDARY,
                "label": "◀ Prev",
                "custom_id": f"{PREFIX}:{page - 1}",
                "disabled": page == 0,
            },
            {
                "type": BUTTON,
                "style": SECONDARY,
                "label": "Next ▶",
                "custom_id": f"{PREFIX}:{page + 1}",
                "disabled": page >= pages - 1,
            },
        ],
    }


async def _read(ctx: CommandContext, page: int) -> OffsetPagination[Event]:
    """A page of upcoming events, and ones that started within
    LISTED_AFTER_START so their statics can still be built; the last page if
    `page` is past the end, such as after events were cancelled."""
    events = ctx.services(EventServices).events
    since = ctx.now - LISTED_AFTER_START

    async def read(number: int) -> OffsetPagination[Event]:
        window = LimitOffset(limit=PER_PAGE, offset=number * PER_PAGE)
        return await events.upcoming_page(ctx.guild_id, since, window)

    result = await read(max(page, 0))
    if result.offset and not result.items:
        result = await read(_pages(result) - 1)
    return result


async def page_message(ctx: CommandContext, page: int) -> MessageData:
    """The list's text and buttons for one page."""
    result = await _read(ctx, page)
    if not result.items:
        return MessageData(content="No upcoming events.", components=[])
    # Numbers carry on across pages, and the page's buttons use the same ones.
    numbered = list(enumerate(result.items, start=result.offset + 1))
    admin = await ctx.may((ADMIN_ROLE,))
    number, pages = result.offset // PER_PAGE, _pages(result)
    text = "\n\n".join(block(event, n, ctx, admin=admin) for n, event in numbered)
    statics = admin and "static" in ctx.plugins.names
    rows = build_buttons(numbered) if statics else []
    if pages > 1:
        header = f"**Page {number + 1} of {pages}** · {result.total} upcoming events"
        text = f"{header}\n\n{text}"
        rows.append(_nav(number, pages))
    return MessageData(content=text, components=rows)


async def list_events(ctx: CommandContext) -> InteractionResponse:
    """`/wgm event list`: the first page, privately."""
    message = await page_message(ctx, 0)
    message.components = message.components or None
    message.flags = MessageFlags.EPHEMERAL
    message.allowed_mentions = NO_PINGS
    return InteractionResponse(
        type=InteractionResponseType.CHANNEL_MESSAGE_WITH_SOURCE, data=message
    )


async def press_page(ctx: CommandContext) -> InteractionResponse:
    """Prev or Next: replace the private reply with that page."""
    data = ctx.interaction.data
    raw = (data.custom_id if data else "").partition(":")[2]
    page = int(raw) if raw.lstrip("-").isdigit() else 0
    message = await page_message(ctx, page)
    message.allowed_mentions = NO_PINGS
    return InteractionResponse(
        type=InteractionResponseType.UPDATE_MESSAGE, data=message
    )
