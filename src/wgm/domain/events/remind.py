"""`/wgm event remind`: DM the guild members who haven't answered an event yet.

Only members with the wgm-guildmate role get one, and only once per event.
Nothing is sent until the admin presses Send in the private reply. Each DM
holds the sign-up buttons, so members answer right there.
"""

import logging
from functools import partial
from typing import Any
from uuid import UUID

from attrs import frozen

from wgm.db.models import Event
from wgm.domain.discord.client import DiscordApiError, DmClosedError
from wgm.domain.discord.context import CommandContext, Subcommand, private_reply
from wgm.domain.discord.permissions import ADMIN_ROLE, GUILDMATE_ROLE
from wgm.domain.discord.schemas import (
    InteractionResponse,
    InteractionResponseType,
    MessageData,
    MessageFlags,
)
from wgm.domain.events.commands import EVENT_OPTION, NOT_FOUND, suggest
from wgm.domain.events.dms import dm_components
from wgm.domain.events.posting import not_posted
from wgm.domain.events.roster import is_closed
from wgm.domain.events.services import EventServices

logger = logging.getLogger(__name__)

PREFIX = "remind"
ACTION_ROW, BUTTON, PRIMARY, SECONDARY = 1, 2, 1, 2
NAMED = 20
"""Members named in the report when their DMs are closed; the rest are counted."""


@frozen
class Guildmate:
    """A member to remind."""

    user_id: str
    name: str


def _name(member: dict[str, Any]) -> str:
    user = member["user"]
    return str(member.get("nick") or user.get("global_name") or user["username"])


def _plural(count: int, word: str = "member") -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _why_not(ctx: CommandContext, event: Event | None) -> str | None:
    """Why this event can't be reminded about, or None if it can."""
    if event is None or event.cancelled_at or event.starts_at <= ctx.now:
        return NOT_FOUND
    if event.waiting:
        return f"{not_posted(event)} Reminders can go out after that."
    if is_closed(event, ctx.now):
        return f"Sign-ups for **{event.title}** have closed."
    if event.reminded_at:
        return (
            f"**{event.title}** was already reminded "
            f"<t:{int(event.reminded_at.timestamp())}:R> by <@{event.reminded_by}>. "
            "Reminders go out once per event."
        )
    return None


async def _unanswered(ctx: CommandContext, event: Event) -> list[Guildmate] | str:
    """Guildmates who haven't answered, or why there's no one to ask."""
    role_id = (await ctx.discord.role_ids(ctx.guild_id)).get(GUILDMATE_ROLE)
    if role_id is None:
        return (
            f"There's no {GUILDMATE_ROLE} role yet. Run `/wgm setup` to create it, "
            "then give it to the in-game guild's members."
        )
    answered = {signup.user_id for signup in event.signups}
    found = [
        Guildmate(member["user"]["id"], _name(member))
        for member in await ctx.discord.members(ctx.guild_id)
        if role_id in member.get("roles", [])
        and not member["user"].get("bot")
        and member["user"]["id"] not in answered
    ]
    if not found:
        return f"Everyone with {GUILDMATE_ROLE} has answered **{event.title}**."
    return found


async def _ask(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    events = ctx.services(EventServices).events
    event = await events.in_guild(str(values["event"]), ctx.guild_id)
    problem = _why_not(ctx, event)
    if problem or event is None:
        return private_reply(problem or NOT_FOUND)
    members = await _unanswered(ctx, event)
    if isinstance(members, str):
        return private_reply(members)
    count = len(members)
    return InteractionResponse(
        type=InteractionResponseType.CHANNEL_MESSAGE_WITH_SOURCE,
        data=MessageData(
            content=(
                f"DM {_plural(count)} with {GUILDMATE_ROLE} who haven't answered "
                f"**{event.title}**? Each DM has the sign-up buttons. "
                "Reminders go out once per event."
            ),
            flags=MessageFlags.EPHEMERAL,
            allowed_mentions={"parse": []},
            components=[
                {
                    "type": ACTION_ROW,
                    "components": [
                        {
                            "type": BUTTON,
                            "style": PRIMARY,
                            "label": f"Send {count} DM" + ("" if count == 1 else "s"),
                            "custom_id": f"{PREFIX}:go:{event.id}",
                        },
                        {
                            "type": BUTTON,
                            "style": SECONDARY,
                            "label": "Not now",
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
    """Send marks the event reminded and DMs in the background; Not now doesn't.

    Who to DM is worked out again, in case someone answered meanwhile.
    """
    if not await ctx.may((ADMIN_ROLE,)):
        return private_reply("You need the wgm-admin role to send reminders.")
    data = ctx.interaction.data
    parts = (data.custom_id if data else "").split(":")
    if len(parts) != 3 or parts[1] != "go":  # noqa: PLR2004
        return _done("No reminders were sent.")
    events = ctx.services(EventServices).events
    try:
        event = await events.in_guild(str(UUID(parts[2])), ctx.guild_id)
    except ValueError:
        event = None
    problem = _why_not(ctx, event)
    if problem or event is None:
        return _done(problem or NOT_FOUND)
    members = await _unanswered(ctx, event)
    if isinstance(members, str):
        return _done(members)
    event.reminded_at, event.reminded_by = ctx.now, ctx.user_id
    await events.update(event)
    message = dm_components(event, ctx.now, None)
    ctx.later.append(partial(_send, ctx, event.title, members, message))
    return _done(f"Sending {_plural(len(members), 'DM')} for **{event.title}**…")


async def _send(
    ctx: CommandContext,
    title: str,
    members: list[Guildmate],
    message: list[dict[str, Any]],
) -> None:
    """DM each member, then report how it went in the private reply."""
    closed: list[str] = []
    failed: list[str] = []
    for member in members:
        try:
            await ctx.discord.send_dm(member.user_id, message)
        except DmClosedError:
            closed.append(member.name)
        except DiscordApiError:
            logger.exception("Couldn't DM a reminder")
            failed.append(member.name)
    sent = len(members) - len(closed) - len(failed)
    lines = [f"Sent {_plural(sent, 'reminder')} for **{title}**."]
    if closed:
        names = ", ".join(closed[:NAMED])
        more = len(closed) - NAMED
        names += f" and {more} more" if more > 0 else ""
        lines.append(
            f"Couldn't DM {_plural(len(closed))}, whose privacy settings block "
            f"DMs: {names}"
        )
    if failed:
        lines.append(f"Couldn't DM {', '.join(failed)}: Discord gave an error.")
    try:
        await ctx.discord.edit_original(
            ctx.interaction.application_id,
            ctx.interaction.token,
            {
                "content": "\n".join(lines),
                "components": [],
                "allowed_mentions": {"parse": []},
            },
        )
    except DiscordApiError:
        logger.exception("Couldn't report how reminders went")


SUBCOMMAND = Subcommand(
    ("event", "remind"),
    f"DM members with {GUILDMATE_ROLE} who haven't answered (once per event)",
    _ask,
    (ADMIN_ROLE,),
    [EVENT_OPTION],
    suggest=suggest,
)
