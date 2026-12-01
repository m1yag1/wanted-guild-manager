"""`/wgm event cancel-all`: cancel every upcoming event, or every one of a type.

Nothing happens until the admin presses the red button in the private reply.
Each event is cancelled the way `/wgm event cancel` does it: the post stays up,
marked Cancelled, with its buttons removed.
"""

import logging
from functools import partial
from typing import Any

from wgm.db.models import Event
from wgm.domain.discord.client import DiscordApiError
from wgm.domain.discord.context import CommandContext, Subcommand, private_reply
from wgm.domain.discord.options import text
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import (
    InteractionResponse,
    InteractionResponseType,
    MessageData,
    MessageFlags,
)
from wgm.domain.events.roster import post_components
from wgm.domain.events.services import EventServices

logger = logging.getLogger(__name__)

PREFIX = "cancelall"
ACTION_ROW, BUTTON, SECONDARY, DANGER = 1, 2, 2, 4
ALL = "*"
SHOWN = 15
"""Events listed by name in the confirmation; the rest are counted."""


async def _matching(ctx: CommandContext, kind: str) -> list[Event]:
    """Upcoming, not cancelled events, of one type unless `kind` is ALL."""
    events = await ctx.services(EventServices).events.upcoming(ctx.guild_id, ctx.now)
    wanted = kind.strip().casefold()
    return [e for e in events if kind == ALL or e.type_name.casefold() == wanted]


def _plural(count: int) -> str:
    return f"{count} upcoming event{'' if count == 1 else 's'}"


async def _ask(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    kind = str(values.get("type") or ALL).strip() or ALL
    events = await _matching(ctx, kind)
    of_type = "" if kind == ALL else f" of type **{kind}**"
    if not events:
        return private_reply(f"There are no upcoming events{of_type} to cancel.")
    lines = [f"• **{e.title}** · <t:{int(e.starts_at.timestamp())}:f>" for e in events]
    more = len(lines) - SHOWN
    listed = "\n".join(lines[:SHOWN]) + (f"\n…and {more} more" if more > 0 else "")
    return InteractionResponse(
        type=InteractionResponseType.CHANNEL_MESSAGE_WITH_SOURCE,
        data=MessageData(
            content=(
                f"This cancels {_plural(len(events))}{of_type}:\n{listed}\n\n"
                "Their posts stay up, marked Cancelled, without buttons."
            ),
            flags=MessageFlags.EPHEMERAL,
            allowed_mentions={"parse": []},
            components=[
                {
                    "type": ACTION_ROW,
                    "components": [
                        {
                            "type": BUTTON,
                            "style": DANGER,
                            "label": f"Cancel {len(events)} event"
                            + ("" if len(events) == 1 else "s"),
                            "custom_id": f"{PREFIX}:go:{kind}"[:100],
                        },
                        {
                            "type": BUTTON,
                            "style": SECONDARY,
                            "label": "Keep them",
                            "custom_id": f"{PREFIX}:keep",
                        },
                    ],
                }
            ],
        ),
    )


def _done(content: str) -> InteractionResponse:
    """Replace the confirmation, removing its buttons."""
    return InteractionResponse(
        type=InteractionResponseType.UPDATE_MESSAGE,
        data=MessageData(
            content=content, components=[], allowed_mentions={"parse": []}
        ),
    )


async def press(ctx: CommandContext) -> InteractionResponse:
    """The red button cancels them all; Keep them changes nothing.

    The events are cancelled at once. Their posts are edited afterwards, since
    Discord only allows a few edits a second and answers must come within 3.
    """
    if not await ctx.may((ADMIN_ROLE,)):
        return private_reply("You need the wgm-admin role to cancel events.")
    data = ctx.interaction.data
    _, action, kind = ((data.custom_id if data else "").split(":", 2) + ["", ""])[:3]
    if action != "go":
        return _done("Nothing was cancelled.")
    events = await _matching(ctx, kind)
    if not events:
        return _done("Nothing left to cancel: they were already cancelled or started.")
    posts = []
    for event in events:
        event.cancelled_at = ctx.now
        await ctx.services(EventServices).events.update(event)
        if event.message_id is None:
            continue  # Waiting: never posted, so no post to redraw.
        posts.append(
            (
                event.channel_id or "",
                event.message_id or "",
                post_components(event, ctx.now),
            )
        )
    done = f"Cancelled {_plural(len(events))}."
    ctx.later.append(partial(_edit_posts, ctx, posts, done))
    return _done(f"{done} Updating their posts…")


async def _edit_posts(
    ctx: CommandContext, posts: list[tuple[str, str, list[dict[str, Any]]]], done: str
) -> None:
    """Redraw each post as Cancelled, then say how it went in the private reply."""
    failed: dict[str, int] = {}
    for channel_id, message_id, components in posts:
        try:
            await ctx.discord.edit_message(channel_id, message_id, components)
        except DiscordApiError:
            failed[channel_id] = failed.get(channel_id, 0) + 1
    problems = "".join(
        f"\nI couldn't update {count} of the posts in <#{channel}>. "
        "They may have been deleted."
        for channel, count in failed.items()
    )
    note = problems or " Their posts say so."
    try:
        await ctx.discord.edit_original(
            ctx.interaction.application_id,
            ctx.interaction.token,
            {
                "content": done + note,
                "components": [],
                "allowed_mentions": {"parse": []},
            },
        )
    except DiscordApiError:
        logger.exception("Couldn't report how cancel-all went")


async def suggest(
    ctx: CommandContext, option: str, typed: str
) -> list[tuple[str, str]]:
    """Types of the upcoming events, including Test, as the admin types."""
    events = await _matching(ctx, ALL)
    names = sorted({e.type_name for e in events})
    return [(n, n) for n in names if typed.strip().casefold() in n.casefold()]


SUBCOMMAND = Subcommand(
    ("event", "cancel-all"),
    "Cancel every upcoming event, or every one of a type",
    _ask,
    (ADMIN_ROLE,),
    [
        {
            **text("type", "Only events of this type, such as Test", autocomplete=True),
            "required": False,
        }
    ],
    suggest=suggest,
)
