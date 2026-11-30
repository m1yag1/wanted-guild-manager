"""Answer presses of the sign-up buttons under an event post.

Pressing Not attending opens a small form for an optional reason, which only
admins see. Submitting it records the answer.

The same buttons come in reminder DMs. There Discord sends the user but not
the server member, so the member is looked up in the event's server, and the
DM is redrawn instead of the post.
"""

from uuid import UUID

import msgspec

from wgm.db.models import Event, SignupStatus
from wgm.domain.discord.client import DiscordApiError
from wgm.domain.discord.context import NO_PINGS, CommandContext, private_reply
from wgm.domain.discord.schemas import (
    InteractionResponse,
    InteractionResponseType,
    Member,
    MessageData,
    MessageFlags,
    ModalData,
    ModalResponse,
)
from wgm.domain.events.class_picker import class_prompt
from wgm.domain.events.dms import dm_components
from wgm.domain.events.posts import open_event, update_post
from wgm.domain.events.roster import CHOICES, post_components
from wgm.domain.events.services import Answer, EventServices

REASON = "reason"
"""The form's custom_id prefix and its text field's id."""
REASON_LENGTH = 200


def parse_custom_id(custom_id: str) -> tuple[UUID, str] | None:
    """`signup:<event id>:<choice>` -> (event id, choice), or None."""
    parts = custom_id.split(":")
    if len(parts) != 3 or parts[0] != "signup" or parts[2] not in CHOICES:  # noqa: PLR2004
        return None
    try:
        return UUID(parts[1]), parts[2]
    except ValueError:
        return None


def _name(member: Member) -> str:
    return member.nick or member.user.global_name or member.user.username


def in_dm(ctx: CommandContext) -> bool:
    """Whether the button was pressed in a direct message."""
    return ctx.interaction.guild_id is None


async def who(ctx: CommandContext, event: Event) -> Member | InteractionResponse:
    """The member who pressed, or the reply when they aren't in its server.

    In a DM they're looked up in the event's server, for their nickname.
    """
    if ctx.interaction.member is not None:
        return ctx.interaction.member
    if ctx.interaction.user is None:
        return private_reply("That button isn't one of ours.")
    try:
        found = await ctx.discord.member(event.guild_id, ctx.interaction.user.id)
    except DiscordApiError:
        return private_reply(f"You're no longer in the server **{event.title}** is in.")
    return msgspec.convert(found, Member)


async def redrawn(event: Event, ctx: CommandContext) -> InteractionResponse:
    """Replace the message the member pressed: the post, or their reminder DM.

    From a DM, the post is updated through the API.
    """
    if in_dm(ctx):
        await update_post(ctx, event)
        signup = ctx.services(EventServices).events.signup(event, ctx.user_id)
        components = dm_components(event, ctx.now, signup)
    else:
        components = post_components(event, ctx.now)
    return InteractionResponse(
        type=InteractionResponseType.UPDATE_MESSAGE,
        data=MessageData(
            components=components,
            flags=MessageFlags.IS_COMPONENTS_V2,
            allowed_mentions=NO_PINGS,
        ),
    )


async def _redraw_dm(ctx: CommandContext, event: Event) -> None:
    """Show the member's new answer in the DM they pressed."""
    message = ctx.interaction.message
    if message is None:
        return
    signup = ctx.services(EventServices).events.signup(event, ctx.user_id)
    try:
        await ctx.discord.edit_message(
            message.channel_id or ctx.interaction.channel_id or "",
            message.id,
            dm_components(event, ctx.now, signup),
        )
    except DiscordApiError:
        return  # The answer is saved; only the DM shows an old one.


def reason_form(event: Event, last: str | None = None) -> ModalResponse:
    """The Not attending form, with one optional text field.

    It's filled in with the member's last reason for this event, if any.
    """
    return ModalResponse(
        ModalData(
            custom_id=f"{REASON}:{event.id}",
            title="Not attending"[:45],
            components=[
                {
                    "type": 1,
                    "components": [
                        {
                            "type": 4,  # text input
                            "custom_id": REASON,
                            "style": 2,  # paragraph
                            "label": "Reason (optional, only admins see it)",
                            "required": False,
                            "max_length": REASON_LENGTH,
                            **({"value": last} if last else {}),
                        }
                    ],
                }
            ],
        )
    )


async def press(ctx: CommandContext) -> InteractionResponse | ModalResponse:
    """Record the member's answer and redraw the post.

    A role answer brings back the class they last brought in that role, so
    the post shows one even if they skip the class picker. Pressing the
    answer they already gave never takes them off: their role reopens the
    class picker, and Not attending reopens the reason form.
    Members change their answer by pressing another button.
    """
    data = ctx.interaction.data
    parsed = parse_custom_id(data.custom_id if data else "")
    if parsed is None:
        return private_reply("That button isn't one of ours.")
    event = await open_event(ctx, parsed[0])
    if not isinstance(event, Event):
        return event
    member = await who(ctx, event)
    if not isinstance(member, Member):
        return member
    events = ctx.services(EventServices).events
    status, role = CHOICES[parsed[1]]
    if status is SignupStatus.NOT_ATTENDING:
        return reason_form(event, await events.last_reason(event, member.user.id))
    current = events.signup(event, member.user.id)
    if not (current and (current.status, current.role) == (status, role)):
        answer = Answer(member.user.id, _name(member), status, role, by=member.user.id)
        event = await events.set_answer(event, answer, ctx.now)
    signup = events.signup(event, member.user.id)
    if role is not None and signup is not None and signup.class_name is None:
        # Bring back the class they last brought in this role, if any.
        last = await events.last_class(event.guild_id, member.user.id, role)
        if last is not None:
            event = await events.set_class(event, signup, last)
    if role is None:
        return await redrawn(event, ctx)
    # Ask for their class privately; the post is redrawn through the API.
    await update_post(ctx, event)
    if in_dm(ctx):
        # Update the DM too, through the API, since the reply is the picker.
        await _redraw_dm(ctx, event)
    return InteractionResponse(
        type=InteractionResponseType.CHANNEL_MESSAGE_WITH_SOURCE,
        data=await class_prompt(ctx, event, role),
    )


async def submit_reason(ctx: CommandContext) -> InteractionResponse:
    """Record Not attending, with the reason from the form if one was given."""
    data = ctx.interaction.data
    custom_id = data.custom_id if data else ""
    try:
        event_id = UUID(custom_id.removeprefix(f"{REASON}:"))
    except ValueError:
        event_id = None
    if data is None or event_id is None:
        return private_reply("That form isn't one of ours.")
    event = await open_event(ctx, event_id)
    if not isinstance(event, Event):
        return event
    member = await who(ctx, event)
    if not isinstance(member, Member):
        return member
    reason = data.field(REASON).strip()[:REASON_LENGTH] or None
    answer = Answer(
        member.user.id,
        _name(member),
        SignupStatus.NOT_ATTENDING,
        None,
        by=member.user.id,
        reason=reason,
    )
    event = await ctx.services(EventServices).events.set_answer(event, answer, ctx.now)
    return await redrawn(event, ctx)
