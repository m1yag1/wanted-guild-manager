"""`/wgm feedback ...`: kinds of feedback, with a hint for each.

Sending, listing and replying to feedback come in later changes.
"""

from typing import Any

from wgm.db.models import FeedbackType
from wgm.db.models.feedback import HINT_LENGTH
from wgm.domain.discord.context import CommandContext, Subcommand, private_reply
from wgm.domain.discord.options import choice, text
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import InteractionResponse
from wgm.domain.feedback.services import FeedbackInputError, FeedbackServices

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


async def suggest(
    ctx: CommandContext, option: str, typed: str
) -> list[tuple[str, str]]:
    """The server's feedback types, as the admin types."""
    listed = await services(ctx).types.listed(ctx.guild_id)
    wanted = typed.strip().casefold()
    return [(t.name, t.name) for t in listed if wanted in t.name.casefold()]


SUBCOMMANDS = (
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
