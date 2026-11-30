"""`/wgm feedback list` and `/wgm feedback done`.

Members see their own feedback (never anonymous feedback, which has no sender
to match). Admins see everyone's, or only their own with `mine`. Lists are 5
to a page, newest first, with Newer and Older buttons.

Page buttons: `feedback:page:<page>:<type id or *>:<o|a>:<m|e>` for open or all,
and mine or everyone's.
"""

from typing import Any
from uuid import UUID

from wgm.db.models import Feedback
from wgm.domain.discord.context import CommandContext, Subcommand, private_reply
from wgm.domain.discord.options import boolean, choice, integer, text
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import (
    InteractionResponse,
    InteractionResponseType,
    MessageData,
    MessageFlags,
    ModalResponse,
)
from wgm.domain.feedback.commands import PREFIX, services, submit, suggest
from wgm.domain.feedback.replies import submit_reply
from wgm.domain.feedback.repositories import Filter
from wgm.domain.feedback.services import PAGE_SIZE, FeedbackInputError

ALL_TYPES = "*"
OPEN, ALL = "o", "a"
MINE, EVERYONE = "m", "e"
SHOW_CHOICES = ("open", "all")
SHOWN_TEXT = 120
"""Characters of each feedback's text, and of its latest reply, in a list.

With 5 to a page, this keeps a page under Discord's 2000 characters."""
ACTION_ROW, BUTTON, SECONDARY = 1, 2, 2


def _cut(text: str) -> str:
    words = " ".join(text.split())
    if len(words) > SHOWN_TEXT:
        words = words[: SHOWN_TEXT - 1].rstrip() + "…"
    return words


def _entry(item: Feedback) -> str:
    """**#12** · wgm-bug · Kael · <t:…:R> · ✅ done, the text quoted, then
    the latest reply."""
    kind = item.feedback_type.name if item.feedback_type else "Feedback"
    who = item.author_name or "Anonymous"
    done = " · ✅ done" if item.done_at else ""
    when = f"<t:{int(item.created_at.timestamp())}:R>"
    lines = [
        f"**#{item.number}** · {kind} · {who} · {when}{done}",
        f"> {_cut(item.text)}",
    ]
    if item.replies:
        last = item.replies[-1]
        earlier = len(item.replies) - 1
        more = f" (+{earlier} earlier)" if earlier else ""
        lines.append(f"↳ **{last.by_name}**{more}: {_cut(last.text)}")
    return "\n".join(lines)


def _custom_id(page: int, which: Filter) -> str:
    return ":".join(
        (
            PREFIX,
            "page",
            str(page),
            str(which.type_id) if which.type_id else ALL_TYPES,
            OPEN if which.open_only else ALL,
            MINE if which.author_id else EVERYONE,
        )
    )


async def _shown(ctx: CommandContext, which: Filter, page: int) -> MessageData:
    """One page of the list, with buttons to the newer and older pages."""
    found, total = await services(ctx).feedback.page(ctx.guild_id, which, page)
    if total == 0:
        whose = "your" if which.author_id else "the server's"
        state = "open " if which.open_only else ""
        return MessageData(
            content=f"There's no {state}feedback in {whose} list.",
            flags=MessageFlags.EPHEMERAL,
            components=[],
            allowed_mentions={"parse": []},
        )
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    page = min(page, pages - 1)
    if not found:  # The list got shorter since this page was shown.
        found, total = await services(ctx).feedback.page(ctx.guild_id, which, page)
    title = "Your feedback" if which.author_id else "Feedback"
    state = "open" if which.open_only else "all"
    head = f"**{title}** ({state}, {total}) · page {page + 1} of {pages}"
    buttons = [
        {
            "type": BUTTON,
            "style": SECONDARY,
            "label": label,
            "custom_id": _custom_id(to, which),
            "disabled": not 0 <= to < pages,
        }
        for label, to in (("Newer", page - 1), ("Older", page + 1))
    ]
    return MessageData(
        content="\n\n".join([head, *(_entry(item) for item in found)]),
        flags=MessageFlags.EPHEMERAL,
        components=[{"type": ACTION_ROW, "components": buttons}] if pages > 1 else [],
        allowed_mentions={"parse": []},
    )


async def _list(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    type_id = None
    if values.get("type"):
        kind = await services(ctx).types.find(ctx.guild_id, str(values["type"]))
        if kind is None:
            return private_reply("Pick a feedback type from the list as you type.")
        type_id = kind.id
    admin = await ctx.may((ADMIN_ROLE,))
    mine = not admin or bool(values.get("mine", False))
    which = Filter(
        type_id=type_id,
        open_only=values.get("show", "open") == "open",
        author_id=ctx.user_id if mine else None,
    )
    return InteractionResponse(
        type=InteractionResponseType.CHANNEL_MESSAGE_WITH_SOURCE,
        data=await _shown(ctx, which, 0),
    )


async def _page(ctx: CommandContext) -> InteractionResponse:
    """Show another page of a list; everyone's lists need the admin role."""
    data = ctx.interaction.data
    parts = (data.custom_id if data else "").split(":")
    try:
        _, _, page, kind, state, whose = parts
        type_id = None if kind == ALL_TYPES else UUID(kind)
        number = int(page)
    except ValueError:
        return private_reply("That button isn't one of ours.")
    if whose != MINE and not await ctx.may((ADMIN_ROLE,)):
        return private_reply("You need the wgm-admin role to see everyone's feedback.")
    which = Filter(
        type_id=type_id,
        open_only=state == OPEN,
        author_id=ctx.user_id if whose == MINE else None,
    )
    shown = await _shown(ctx, which, max(number, 0))
    return InteractionResponse(
        type=InteractionResponseType.UPDATE_MESSAGE,
        data=MessageData(
            content=shown.content,
            components=shown.components,
            allowed_mentions={"parse": []},
        ),
    )


async def respond(ctx: CommandContext) -> InteractionResponse | ModalResponse:
    """The feedback and reply forms, and the list's page buttons."""
    data = ctx.interaction.data
    custom_id = data.custom_id if data else ""
    if custom_id.startswith(f"{PREFIX}:page:"):
        return await _page(ctx)
    if custom_id.startswith(f"{PREFIX}:reply:"):
        return await submit_reply(ctx)
    return await submit(ctx)


async def _done(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    number = int(values["number"])
    try:
        item = await services(ctx).feedback.mark_done(
            ctx.guild_id, number, ctx.user_id, ctx.now
        )
    except FeedbackInputError as error:
        return private_reply(str(error))
    return private_reply(f"Marked #{item.number} done. It's off the open list.")


SUBCOMMANDS = (
    Subcommand(
        ("feedback", "list"),
        "Your feedback, or everyone's for admins, newest first",
        _list,
        options=[
            {
                **text(
                    "type",
                    "Only this type, such as wgm-bug",
                    max_length=32,
                    autocomplete=True,
                ),
                "required": False,
            },
            {
                **choice("show", "Open only (default) or all", SHOW_CHOICES),
                "required": False,
            },
            boolean("mine", "Admins: only your own feedback", required=False),
        ],
        suggest=suggest,
    ),
    Subcommand(
        ("feedback", "done"),
        "Mark feedback handled; it's kept, off the open list",
        _done,
        (ADMIN_ROLE,),
        [
            integer(
                "number",
                "The feedback's number, such as 12",
                required=True,
                low=1,
                high=999_999,
            )
        ],
    ),
)
