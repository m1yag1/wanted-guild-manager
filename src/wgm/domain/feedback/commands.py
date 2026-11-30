"""`/wgm feedback ...`: sending feedback, and kinds of feedback with hints.

`send` opens a form with one text box, showing the type's hint. Submitting it
saves the feedback. Listing is in `listing`, replying in `replies`.
"""

from typing import Any
from uuid import UUID

from wgm.db.models import FeedbackType
from wgm.db.models.feedback import HINT_LENGTH, TEXT_LENGTH
from wgm.domain.discord.context import CommandContext, Subcommand, private_reply
from wgm.domain.discord.options import boolean, choice, text
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import (
    InteractionResponse,
    Member,
    ModalData,
    ModalResponse,
)
from wgm.domain.feedback.services import (
    FeedbackInputError,
    FeedbackServices,
    Sender,
)

PREFIX = "feedback"
"""The form's custom_id prefix: `feedback:send:<type id>:<a|n>`."""
FIELD = "text"
ANONYMOUS, NAMED = "a", "n"

TYPE_ACTIONS = ("list", "add", "remove", "hint")


def services(ctx: CommandContext) -> FeedbackServices:
    """The feedback services for this interaction."""
    return ctx.services(FeedbackServices)


def _label(kind: FeedbackType) -> str:
    """**wgm-bug**: What did you do... or **Guild** (no hint)."""
    return (
        f"**{kind.name}**: {kind.hint}" if kind.hint else f"**{kind.name}** (no hint)"
    )


async def _types(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    action, name = str(values["action"]), str(values.get("name", "")).strip()
    if action != "list" and not name:
        return private_reply(f"Give the `name` of the type to {action}.")
    types = services(ctx).types
    try:
        match action:
            case "add":
                listed = await types.add(ctx.guild_id, name)
                done = f"Added **{' '.join(name.split())}**. Feedback types now"
            case "remove":
                listed = await types.remove(ctx.guild_id, name, ctx.now)
                done = f"Removed **{name}**. Its feedback keeps it. Feedback types now"
            case "hint":
                kind = await types.set_hint(
                    ctx.guild_id, name, str(values.get("hint", ""))
                )
                listed = await types.listed(ctx.guild_id)
                done = f"Changed the hint for **{kind.name}**. Feedback types now"
            case _:
                listed = await types.listed(ctx.guild_id)
                done = "This server's feedback types"
    except FeedbackInputError as error:
        return private_reply(str(error))
    lines = "\n".join(f"• {_label(kind)}" for kind in listed)
    return private_reply(f"{done}:\n{lines or 'none yet. Add one with `action:add`'}")


async def _send(
    ctx: CommandContext, values: dict[str, Any]
) -> InteractionResponse | ModalResponse:
    kind = await services(ctx).types.find(ctx.guild_id, str(values["type"]))
    if kind is None:
        return private_reply("Pick a feedback type from the list as you type.")
    anonymous = bool(values.get("anonymous", False))
    return ModalResponse(
        ModalData(
            custom_id=f"{PREFIX}:send:{kind.id}:{ANONYMOUS if anonymous else NAMED}",
            title=f"Feedback: {kind.name}"[:45],
            components=[
                {
                    "type": 1,
                    "components": [
                        {
                            "type": 4,  # text input
                            "custom_id": FIELD,
                            "style": 2,  # paragraph
                            "label": "Your feedback, sent anonymously"
                            if anonymous
                            else "Your feedback",
                            "required": True,
                            "max_length": TEXT_LENGTH,
                            **({"placeholder": kind.hint} if kind.hint else {}),
                        }
                    ],
                }
            ],
        )
    )


def member_name(member: Member) -> str:
    """How the member shows in the server: nickname, display name or username."""
    return member.nick or member.user.global_name or member.user.username


async def submit(ctx: CommandContext) -> InteractionResponse:
    """Save the feedback from a submitted form."""
    data, member = ctx.interaction.data, ctx.interaction.member
    parts = (data.custom_id if data else "").split(":")
    group = services(ctx)
    kind = None
    if len(parts) == 4 and parts[1] == "send" and parts[3] in (ANONYMOUS, NAMED):  # noqa: PLR2004
        try:
            kind = await group.types.get_one_or_none(id=UUID(parts[2]))
        except ValueError:
            kind = None
    if data is None or member is None or kind is None or kind.guild_id != ctx.guild_id:
        return private_reply("That form isn't one of ours.")
    anonymous = parts[3] == ANONYMOUS
    sender = None if anonymous else Sender(member.user.id, member_name(member))
    try:
        saved = await group.feedback.send(ctx.guild_id, kind, data.field(FIELD), sender)
    except FeedbackInputError as error:
        return private_reply(str(error))
    who = (
        "It's anonymous: no one can see who sent it."
        if anonymous
        else "Admins can see it's from you."
    )
    return private_reply(
        f"Thanks! Your **{kind.name}** feedback is #{saved.number}. {who}"
    )


async def suggest(
    ctx: CommandContext, option: str, typed: str
) -> list[tuple[str, str]]:
    """The server's feedback types, as the member types."""
    listed = await services(ctx).types.listed(ctx.guild_id)
    wanted = typed.strip().casefold()
    return [(t.name, t.name) for t in listed if wanted in t.name.casefold()]


SUBCOMMANDS = (
    Subcommand(
        ("feedback", "send"),
        "Tell the admins something about the guild or the bot",
        _send,
        options=[
            text(
                "type",
                "What it's about, such as wgm-bug",
                max_length=32,
                autocomplete=True,
            ),
            boolean(
                "anonymous",
                "Hide who sent it, from everyone (default no)",
                required=False,
            ),
        ],
        suggest=suggest,
        opens_form=True,
    ),
    Subcommand(
        ("feedback", "types"),
        "List, add or remove this server's kinds of feedback, or change a hint",
        _types,
        (ADMIN_ROLE,),
        [
            choice("action", "What to do", TYPE_ACTIONS),
            {
                **text(
                    "name",
                    "The type to add, remove or change, such as wgm-bug",
                    max_length=32,
                    autocomplete=True,
                ),
                "required": False,
            },
            {
                **text(
                    "hint",
                    "With action:hint, what members see in the text box; - for none",
                    max_length=HINT_LENGTH,
                ),
                "required": False,
            },
        ],
        suggest=suggest,
    ),
)
