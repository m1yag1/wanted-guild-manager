"""`/wgm static ...`: where statics are published, and links to the builder."""

from typing import Any

from wgm.db.models import Event
from wgm.domain.discord.context import CommandContext, Subcommand, private_reply
from wgm.domain.discord.options import CHANNEL, TEXT_CHANNEL
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import (
    InteractionResponse,
    InteractionResponseType,
    MessageData,
    MessageFlags,
)
from wgm.domain.events.commands import EVENT_OPTION, check
from wgm.domain.events.roster import LISTED_AFTER_START, SignupState, signup_state
from wgm.domain.events.services import EventServices
from wgm.domain.statics.buttons import uses_statics
from wgm.domain.statics.services import LINK_LIFETIME, StaticServices

ACTION_ROW, BUTTON, LINK = 1, 2, 5
NOT_FOUND = "Pick an upcoming event that uses statics from the list as you type."
LABELS = {
    SignupState.CLOSED: "sign-ups closed",
    SignupState.OPEN: "sign-ups open",
    SignupState.WAITING: "not posted yet",
}
"""Autocomplete labels, in the order the events are listed."""
ORDER = list(LABELS)
NOTES = {
    SignupState.CLOSED: "",
    SignupState.OPEN: "\nSign-ups are still open, so the list may change.",
    SignupState.WAITING: "\nIt isn't posted yet, so nobody can sign up.",
}


async def _buildable(ctx: CommandContext) -> list[Event]:
    """Events that use statics, from an hour after their start: closed first,
    then open, then waiting."""
    events = ctx.services(EventServices).events
    since = ctx.now - LISTED_AFTER_START
    found = [e for e in await events.upcoming(ctx.guild_id, since) if uses_statics(e)]
    return sorted(
        found, key=lambda e: (ORDER.index(signup_state(e, ctx.now)), e.starts_at)
    )


def _label(event: Event, ctx: CommandContext) -> str:
    if event.starts_at <= ctx.now:
        return "started"
    return LABELS[signup_state(event, ctx.now)]


async def suggest(
    ctx: CommandContext, option: str, typed: str
) -> list[tuple[str, str]]:
    """Events to build statics for, as the admin types."""
    return [
        (f"{e.title} · {_label(e, ctx)}", str(e.id))
        for e in await _buildable(ctx)
        if typed.strip().casefold() in e.title.casefold()
    ]


async def builder_link(ctx: CommandContext, event_id: str) -> InteractionResponse:
    """A private message with a one-time link that opens the builder."""
    event = next((e for e in await _buildable(ctx) if str(e.id) == event_id), None)
    if event is None:
        return private_reply(NOT_FOUND)
    if not ctx.settings.public_url:
        return private_reply(
            "The builder's address isn't set up yet. Ask whoever runs WGM to set "
            "WGM_PUBLIC_URL."
        )
    token = await ctx.services(StaticServices).links.issue(
        ctx.guild_id, ctx.user_id, event.id, ctx.now
    )
    minutes = int(LINK_LIFETIME.total_seconds() // 60)
    note = NOTES[signup_state(event, ctx.now)]
    return InteractionResponse(
        type=InteractionResponseType.CHANNEL_MESSAGE_WITH_SOURCE,
        data=MessageData(
            content=(
                f"Build the statics for **{event.title}**. This link is just for "
                f"you and works once, in the next {minutes} minutes.{note}"
            ),
            flags=MessageFlags.EPHEMERAL,
            components=[
                {
                    "type": ACTION_ROW,
                    "components": [
                        {
                            "type": BUTTON,
                            "style": LINK,
                            "label": "Open the builder",
                            "url": f"{ctx.settings.public_url}/builder/#t={token}",
                        }
                    ],
                }
            ],
        ),
    )


async def _build(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    return await builder_link(ctx, str(values["event"]))


async def press_build(ctx: CommandContext) -> InteractionResponse:
    """A Build statics button in /wgm event list: admins only."""
    if not await ctx.may((ADMIN_ROLE,)):
        return private_reply("You need the wgm-admin role to build statics.")
    data = ctx.interaction.data
    return await builder_link(ctx, (data.custom_id if data else "").partition(":")[2])


async def _channel(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    channel_id = str(values["channel"])
    result = await check(ctx, channel_id)
    if not result.ok:
        return private_reply(
            f"I didn't save <#{channel_id}> because I can't post there yet.\n\n"
            f"{result.report()}\nThen run this command again."
        )
    await ctx.services(EventServices).guilds.set_static_channel(
        ctx.guild_id, channel_id
    )
    return private_reply(
        f"Published statics will go in <#{channel_id}>.\n\n{result.report()}"
    )


async def setup_line(ctx: CommandContext) -> str:
    """What `/wgm setup` says about the static check-ins channel."""
    settings = await ctx.services(EventServices).guilds.for_guild(ctx.guild_id)
    if settings.static_channel_id is None:
        return "Next, choose where statics are published: `/wgm static channel`."
    return (await check(ctx, settings.static_channel_id)).report()


SUBCOMMANDS = (
    Subcommand(
        ("static", "build"),
        "Get a private link to build an event's statics",
        _build,
        (ADMIN_ROLE,),
        [EVENT_OPTION],
        suggest=suggest,
    ),
    Subcommand(
        ("static", "channel"),
        "Choose the channel where statics are published",
        _channel,
        (ADMIN_ROLE,),
        [
            {
                "type": CHANNEL,
                "name": "channel",
                "description": "The static check-ins channel",
                "required": True,
                "channel_types": [TEXT_CHANNEL],
            }
        ],
    ),
)
