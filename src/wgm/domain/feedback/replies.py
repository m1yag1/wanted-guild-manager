"""`/wgm feedback reply`: an admin answers feedback.

The reply is saved under the feedback, shows in lists, and is DMed to the
sender. Anonymous feedback has no sender to DM, so its replies only show in
the admins' list.

Form custom_id: `feedback:reply:<feedback id>`.
"""

from typing import Any
from uuid import UUID

from wgm.db.models import Feedback
from wgm.db.models.feedback import TEXT_LENGTH
from wgm.domain.discord.client import DiscordApiError, DmClosedError
from wgm.domain.discord.context import CommandContext, Subcommand, private_reply
from wgm.domain.discord.options import integer
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import InteractionResponse, ModalData, ModalResponse
from wgm.domain.feedback.commands import FIELD, PREFIX, member_name, services
from wgm.domain.feedback.services import FeedbackInputError, Sender

QUOTED = 300
"""Characters of the feedback quoted in the DM."""
TEXT, CONTAINER = 10, 17


def _kind(item: Feedback) -> str:
    return item.feedback_type.name if item.feedback_type else "Feedback"


async def _ask(
    ctx: CommandContext, values: dict[str, Any]
) -> InteractionResponse | ModalResponse:
    try:
        item = await services(ctx).feedback.numbered(
            ctx.guild_id, int(values["number"])
        )
    except FeedbackInputError as error:
        return private_reply(str(error))
    return ModalResponse(
        ModalData(
            custom_id=f"{PREFIX}:reply:{item.id}",
            title=f"Reply to #{item.number} ({_kind(item)})"[:45],
            components=[
                {
                    "type": 1,
                    "components": [
                        {
                            "type": 4,  # text input
                            "custom_id": FIELD,
                            "style": 2,  # paragraph
                            "label": "Your reply"
                            if item.anonymous
                            else f"Your reply, DMed to {item.author_name}"[:45],
                            "required": True,
                            "max_length": TEXT_LENGTH,
                        }
                    ],
                }
            ],
        )
    )


def _dm(item: Feedback, text: str, admin: str) -> list[dict[str, Any]]:
    quoted = " ".join(item.text.split())
    if len(quoted) > QUOTED:
        quoted = quoted[: QUOTED - 1].rstrip() + "…"
    return [
        {
            "type": CONTAINER,
            "components": [
                {
                    "type": TEXT,
                    "content": f"**{admin}** replied to your **{_kind(item)}** "
                    f"feedback #{item.number}:\n{text}",
                },
                {"type": TEXT, "content": f"-# You wrote:\n> {quoted}"},
            ],
        }
    ]


async def submit_reply(ctx: CommandContext) -> InteractionResponse:
    """Save an admin's reply and DM it to the sender."""
    if not await ctx.may((ADMIN_ROLE,)):
        return private_reply("You need the wgm-admin role to reply to feedback.")
    data, member = ctx.interaction.data, ctx.interaction.member
    group = services(ctx).feedback
    try:
        item = await group.get_one_or_none(
            id=UUID((data.custom_id if data else "").removeprefix(f"{PREFIX}:reply:"))
        )
    except ValueError:
        item = None
    if data is None or member is None or item is None or item.guild_id != ctx.guild_id:
        return private_reply("That form isn't one of ours.")
    admin = member_name(member)
    try:
        answer = await group.reply(
            item, data.field(FIELD), Sender(member.user.id, admin)
        )
    except FeedbackInputError as error:
        return private_reply(str(error))
    note = await _deliver(ctx, item, answer.text, admin)
    return private_reply(f"Replied to #{item.number}. {note}")


async def _deliver(ctx: CommandContext, item: Feedback, text: str, admin: str) -> str:
    """DM the reply to the sender, and say how that went."""
    if item.author_id is None:
        return "It's anonymous, so it only shows in admins' lists."
    try:
        await ctx.discord.send_dm(item.author_id, _dm(item, text, admin))
    except DmClosedError:
        return (
            f"{item.author_name}'s privacy settings block DMs, so they'll see it "
            "in `/wgm feedback list`."
        )
    except DiscordApiError:
        return (
            f"I couldn't DM {item.author_name}; they'll see it in `/wgm feedback list`."
        )
    return f"{item.author_name} got it as a DM."


SUBCOMMAND = Subcommand(
    ("feedback", "reply"),
    "Answer feedback; the sender gets it as a DM",
    _ask,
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
    opens_form=True,
)
