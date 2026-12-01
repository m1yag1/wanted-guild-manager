"""The `/wgm event ...` subcommands."""

from datetime import datetime
from typing import Any

from wgm.db.models import Event, EventType, GuildSettings
from wgm.domain.discord.channel_check import ChannelCheck, check_channel
from wgm.domain.discord.client import DiscordApiError
from wgm.domain.discord.context import CommandContext, Subcommand, private_reply
from wgm.domain.discord.options import (
    CHANNEL,
    STRING,
    TEXT_CHANNEL,
    boolean,
    choice,
    integer,
    text,
    user,
)
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import InteractionResponse
from wgm.domain.events.cancel_all import SUBCOMMAND as CANCEL_ALL
from wgm.domain.events.classes import WEAPONS
from wgm.domain.events.posts import update_post
from wgm.domain.events.roster import (
    BUTTON_LABELS,
    CHOICES,
    closing_line,
    heading,
    post_components,
    reasons,
    tally,
)
from wgm.domain.events.services import (
    MAX_CLOSE_MINUTES,
    MAX_POST_HOURS,
    Answer,
    EventInputError,
    EventServices,
    NewTimes,
    closing_time,
    parse_clock,
    parse_start,
    reschedule,
    show_clock,
)
from wgm.domain.statics.buttons import build_buttons


def services(ctx: CommandContext) -> EventServices:
    """The event plugin's services for this interaction."""
    return ctx.services(EventServices)


def _minutes(name: str, description: str, *, required: bool) -> dict[str, Any]:
    return integer(name, description, required=required, low=0, high=MAX_CLOSE_MINUTES)


async def check(ctx: CommandContext, channel_id: str) -> ChannelCheck:
    """Whether the app can post in a channel, as a checklist."""
    return await check_channel(
        ctx.discord,
        guild_id=ctx.guild_id,
        app_id=ctx.interaction.application_id,
        channel_id=channel_id,
    )


async def post_event(ctx: CommandContext, event: Event) -> InteractionResponse:
    """Save a new event and post it, or explain why it couldn't be posted.

    The post goes in the server's event channel, or where the command ran.
    """
    configured = (await services(ctx).guilds.for_guild(ctx.guild_id)).event_channel_id
    channel_id = configured or ctx.interaction.channel_id or ""
    event = await services(ctx).events.create(event)
    try:
        message_id = await ctx.discord.post_message(
            channel_id, post_components(event, ctx.now)
        )
    except DiscordApiError:
        await services(ctx).events.delete(event.id)
        report = (await check(ctx, channel_id)).report()
        return private_reply(
            f"I couldn't post in <#{channel_id}>, so the event wasn't created.\n\n"
            f"{report}"
        )
    event.channel_id, event.message_id = channel_id, message_id
    await services(ctx).events.update(event)
    return private_reply(f"Posted **{event.title}** in <#{channel_id}>.")


async def _create(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    settings = await services(ctx).guilds.for_guild(ctx.guild_id)
    try:
        starts_at = parse_start(
            str(values["date"]), str(values["time"]), ctx.settings.timezone, ctx.now
        )
        minutes = int(values.get("close", settings.close_minutes))
        closes_at = closing_time(starts_at, minutes, ctx.now)
        event_type = await _known_type(ctx, values["type"])
    except EventInputError as error:
        return private_reply(str(error))
    return await post_event(
        ctx,
        Event(
            guild_id=ctx.guild_id,
            title=str(values["title"]).strip(),
            event_type=event_type,
            starts_at=starts_at,
            closes_at=closes_at,
            description=_description(values.get("description")),
            shark_fact=await services(ctx).facts.pick(),
            created_by=ctx.user_id,
        ),
    )


async def _list(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    upcoming = await services(ctx).events.upcoming(ctx.guild_id, ctx.now)
    admin = bool(upcoming) and await ctx.may((ADMIN_ROLE,))
    posts = [
        "\n".join(
            line
            for line in (
                heading(event),
                closing_line(event, ctx.now),
                tally(event),
                reasons(event) if admin else "",
            )
            if line
        )
        for event in upcoming
    ]
    reply = private_reply("\n\n".join(posts) or "No upcoming events.")
    if admin and "static" in ctx.plugins.names and reply.data:
        reply.data.components = build_buttons(upcoming) or None
    return reply


async def _channel(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    channel_id = str(values["channel"])
    result = await check(ctx, channel_id)
    if not result.ok:
        return private_reply(
            f"I didn't save <#{channel_id}> because I can't post there yet.\n\n"
            f"{result.report()}\nThen run this command again."
        )
    await services(ctx).guilds.set_event_channel(ctx.guild_id, channel_id)
    return private_reply(
        f"New events will be posted in <#{channel_id}>.\n\n{result.report()}"
    )


def _before(minutes: int) -> str:
    """30 -> "30 minutes before the start"; 0 -> "at the start"."""
    if minutes == 0:
        return "at the start"
    unit = "minute" if minutes == 1 else "minutes"
    return f"{minutes} {unit} before the start"


async def _close_time(
    ctx: CommandContext, values: dict[str, Any]
) -> InteractionResponse:
    minutes = int(values["minutes"])
    await services(ctx).guilds.set_close_minutes(ctx.guild_id, minutes)
    return private_reply(
        f"Sign-ups for new events will close {_before(minutes)}. "
        "Events already posted keep their closing time."
    )


def _posted(settings: GuildSettings, zone: str) -> str:
    """When events are posted, such as "24 hours before the start, not before
    09:00 America/New_York"."""
    if not settings.post_hours:
        return "right away"
    unit = "hour" if settings.post_hours == 1 else "hours"
    when = f"{settings.post_hours} {unit} before the start"
    if settings.post_earliest is None:
        return when
    return f"{when}, not before {show_clock(settings.post_earliest)} {zone}"


ANY_TIME = "any"
"""Typed as `earliest` to post at any time of day."""


async def _post_time(
    ctx: CommandContext, values: dict[str, Any]
) -> InteractionResponse:
    hours = int(values["hours"])
    guilds = services(ctx).guilds
    earliest = (await guilds.for_guild(ctx.guild_id)).post_earliest
    typed = str(values.get("earliest", "")).strip()
    try:
        if typed:
            earliest = None if typed.casefold() == ANY_TIME else parse_clock(typed)
    except EventInputError as error:
        return private_reply(f"{error} Or `{ANY_TIME}` to post at any time of day.")
    settings = await guilds.set_post_time(ctx.guild_id, hours, earliest)
    waiting = (
        " Until then they show in `/wgm event list`, but nobody can sign up."
        if hours
        else ""
    )
    return private_reply(
        f"Events will be posted {_posted(settings, str(ctx.settings.timezone))}."
        f"{waiting}"
    )


async def _settings(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    settings = await services(ctx).guilds.for_guild(ctx.guild_id)
    channel = "not set (events post where the command runs)"
    details = ""
    if settings.event_channel_id:
        channel = f"<#{settings.event_channel_id}>"
        result = await check(ctx, settings.event_channel_id)
        warning = "" if result.ok else "⚠️ Events can't be posted there yet.\n"
        details = f"\n\n{warning}{result.report()}"
    return private_reply(
        f"**Event settings**\nChannel: {channel}\n"
        f"Posted: {_posted(settings, str(ctx.settings.timezone))}\n"
        f"Sign-ups close: {_before(settings.close_minutes)}\n"
        f"Times are entered in: {ctx.settings.timezone}{details}"
    )


def _optional(option: dict[str, Any]) -> dict[str, Any]:
    return {**option, "required": False}


EVENT_OPTION = {
    "type": STRING,
    "name": "event",
    "description": "Start typing the event's name",
    "required": True,
    "autocomplete": True,
}


async def suggest(
    ctx: CommandContext, option: str, typed: str
) -> list[tuple[str, str]]:
    """Suggestions for the event, type, class and type name options.

    Classes are alphabetical and match on name or weapons, since Discord
    shows only the first 25.
    """
    if option == "event":
        return await _suggest(ctx, typed, cancelled=False)
    if option in ("type", "name"):
        listed = await services(ctx).types.listed(ctx.guild_id)
        return [(t.name, t.name) for t in listed if _matches(typed, t.name)]
    labels = [
        (f"{name} · {weapons}", name) for name, weapons in sorted(WEAPONS.items())
    ]
    return [(label, name) for label, name in labels if _matches(typed, label)]


async def suggest_any_events(
    ctx: CommandContext, option: str, typed: str
) -> list[tuple[str, str]]:
    """Upcoming events, including cancelled ones, which are marked."""
    return await _suggest(ctx, typed, cancelled=True)


def _matches(typed: str, name: str) -> bool:
    return typed.strip().casefold() in name.casefold()


async def _suggest(
    ctx: CommandContext, typed: str, *, cancelled: bool
) -> list[tuple[str, str]]:
    zone = ctx.settings.timezone
    found = await services(ctx).events.upcoming(
        ctx.guild_id, ctx.now, cancelled=cancelled
    )
    return [
        (
            f"{event.title} · {_local(event.starts_at, zone)}"
            + (" (cancelled)" if event.cancelled_at else ""),
            str(event.id),
        )
        for event in found
        if _matches(typed, event.title)
    ]


def _local(moment: datetime, zone: Any) -> str:
    """Sat Dec 5, 8:00 PM in the guild's time zone (suggestions can't use <t:>)."""
    local = moment.astimezone(zone)
    return f"{local:%a %b} {local.day}, {local:%I:%M %p}".replace(" 0", " ")


async def _upcoming(ctx: CommandContext, values: dict[str, Any]) -> Event | None:
    event = await services(ctx).events.in_guild(str(values["event"]), ctx.guild_id)
    if event is None or event.cancelled_at or event.starts_at <= ctx.now:
        return None
    return event


NOT_FOUND = "Pick an upcoming event from the list as you type."


async def _edit(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    event = await _upcoming(ctx, values)
    if event is None:
        return private_reply(NOT_FOUND)
    changes = {key: values[key] for key in EDITABLE if key in values}
    if not changes:
        return private_reply(
            "Nothing to change. Pick a new title, type, date, time, close or "
            "description."
        )
    try:
        event_type = event.event_type
        if "type" in changes:
            event_type = await _known_type(ctx, changes["type"])
        reschedule(
            event,
            NewTimes(
                day=_text_or_none(changes.get("date")),
                clock=_text_or_none(changes.get("time")),
                close=int(changes["close"]) if "close" in changes else None,
            ),
            ctx.settings.timezone,
            ctx.now,
        )
    except EventInputError as error:
        return private_reply(str(error))
    if "title" in changes:
        event.title = str(changes["title"]).strip()
    if "description" in changes:
        event.description = _description(changes["description"])
    event.event_type = event_type
    problem = await update_post(ctx, event)
    await services(ctx).events.update(event)
    return private_reply(
        f"Updated **{event.title}**: {', '.join(changes)}.\n"
        f"{heading(event)}\n{closing_line(event, ctx.now)}{problem}"
    )


async def _known_type(ctx: CommandContext, typed: object) -> EventType:
    """The server's listed type that the member typed.

    Raises:
        EventInputError: It isn't one of the server's types.
    """
    found = await services(ctx).types.find(ctx.guild_id, str(typed))
    if found is None:
        raise EventInputError(
            f"**{str(typed).strip()}** isn't one of this server's event types. "
            "Add it first with `/wgm event types action:add`."
        )
    return found


def _description(value: object) -> str | None:
    """Typed description text; blank or "-" means none (show a shark fact)."""
    text = str(value or "").strip()
    return None if text in ("", "-") else text


def _text_or_none(value: object) -> str | None:
    return None if value is None else str(value)


EDITABLE = ("title", "type", "date", "time", "close", "description")


async def _cancel(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    event = await _upcoming(ctx, values)
    if event is None:
        return private_reply(NOT_FOUND)
    event.cancelled_at = ctx.now
    problem = await update_post(ctx, event)
    await services(ctx).events.update(event)
    return private_reply(
        f"Cancelled **{event.title}**. The post now says so and has no buttons."
        f"{problem}"
    )


async def _delete(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    event = await services(ctx).events.in_guild(str(values["event"]), ctx.guild_id)
    if event is None:
        return private_reply(NOT_FOUND)
    event.deleted_at, event.deleted_by = ctx.now, ctx.user_id
    await services(ctx).events.update(event)
    problem = ""
    try:
        await ctx.discord.delete_message(event.channel_id or "", event.message_id or "")
    except DiscordApiError as error:
        if error.status != NOT_FOUND_STATUS:
            problem = (
                f"\nI couldn't remove its post in <#{event.channel_id}>, so "
                "you may want to delete it by hand."
            )
    return private_reply(
        f"Deleted **{event.title}** and removed its post. Its sign ups are "
        f"kept in the database.{problem}"
    )


NOT_FOUND_STATUS = 404
"""The post was already gone."""


async def _add(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    event = await _upcoming(ctx, values)
    data = ctx.interaction.data
    if event is None or data is None:
        return private_reply(NOT_FOUND)
    user_id, choice_id = str(values["member"]), str(values["answer"])
    if data.resolved.is_bot(user_id):
        return private_reply("That's a bot, not a member.")
    name = data.resolved.name(user_id)
    status, role = CHOICES[choice_id]
    class_name = str(values.get("class", "")).strip().title() or None
    if class_name and (role is None or class_name not in WEAPONS):
        return private_reply(
            "Pick a class from the list, and only with Tank, Healer or DPS."
        )
    answer = Answer(user_id, name, status, role, by=ctx.user_id, class_name=class_name)
    event = await services(ctx).events.set_answer(event, answer, ctx.now)
    problem = await update_post(ctx, event)
    await services(ctx).events.update(event)
    signup = services(ctx).events.signup(event, user_id)
    late = signup is not None and signup.late
    notes = [n for n in (class_name, "late" if late else "") if n]
    note = f" ({', '.join(notes)})" if notes else ""
    return private_reply(
        f"Put **{name}** down as {BUTTON_LABELS[choice_id]}{note} for "
        f"**{event.title}**.{problem}"
    )


async def _remove(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    event = await _upcoming(ctx, values)
    data = ctx.interaction.data
    if event is None or data is None:
        return private_reply(NOT_FOUND)
    user_id = str(values["member"])
    name = data.resolved.name(user_id)
    if services(ctx).events.signup(event, user_id) is None:
        return private_reply(f"**{name}** isn't on the roster for **{event.title}**.")
    event = await services(ctx).events.remove_answer(
        event, user_id, ctx.user_id, ctx.now
    )
    problem = await update_post(ctx, event)
    await services(ctx).events.update(event)
    return private_reply(
        f"Took **{name}** off the roster for **{event.title}**.{problem}"
    )


TYPE_ACTIONS = ("list", "add", "remove", "statics")


async def _types(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    action, name = str(values["action"]), str(values.get("name", "")).strip()
    if action != "list" and not name:
        return private_reply(f"Give the `name` of the type to {action}.")
    try:
        match action:
            case "add":
                listed = await services(ctx).types.add(ctx.guild_id, name)
                done = f"Added **{' '.join(name.split())}**. Event types now"
            case "statics":
                if "on" not in values:
                    return private_reply("Give `on:True` or `on:False` with statics.")
                kind = await services(ctx).types.set_statics(
                    ctx.guild_id, name, bool(values["on"])
                )
                listed = await services(ctx).types.listed(ctx.guild_id)
                state = "on" if kind.statics else "off"
                done = f"Statics are {state} for **{kind.name}**. Event types now"
            case "remove":
                listed = await services(ctx).types.remove(ctx.guild_id, name, ctx.now)
                done = (
                    f"Removed **{name}**. Events that use it keep it. Event types now"
                )
            case _:
                listed = await services(ctx).types.listed(ctx.guild_id)
                done = "This server's event types"
    except EventInputError as error:
        return private_reply(str(error))
    names = ", ".join(_type_label(t) for t in listed)
    names = names or "none yet. Add one with `action:add`"
    return private_reply(f"{done}: {names}")


def _type_label(kind: EventType) -> str:
    """Siege, or Guild Raid (no statics)."""
    return kind.name if kind.statics else f"{kind.name} (no statics)"


async def setup_line(ctx: CommandContext) -> str:
    """What `/wgm setup` says about the event channel."""
    channel_id = (await services(ctx).guilds.for_guild(ctx.guild_id)).event_channel_id
    if channel_id is None:
        return "Next, choose where events go: `/wgm event channel`."
    return (await check(ctx, channel_id)).report()


SUBCOMMANDS = (
    Subcommand(
        ("event", "create"),
        "Post a new event",
        _create,
        (ADMIN_ROLE,),
        [
            text("title", "What the event is called", max_length=100),
            text("type", "Kind of event, from this server's list", autocomplete=True),
            text("date", "Day, like 2026-12-05"),
            text("time", "24-hour start time in the guild's time zone, like 20:00"),
            _minutes(
                "close",
                "Minutes before the start that sign-ups close (default: server's)",
                required=False,
            ),
            _optional(
                text(
                    "description",
                    "A line under the title, like who we're fighting",
                    max_length=200,
                )
            ),
        ],
        suggest=suggest,
    ),
    Subcommand(
        ("event", "edit"),
        "Change an upcoming event; its post updates too",
        _edit,
        (ADMIN_ROLE,),
        [
            EVENT_OPTION,
            _optional(text("title", "New title", max_length=100)),
            _optional(text("type", "New kind of event", autocomplete=True)),
            _optional(text("date", "New day, like 2026-12-05")),
            _optional(text("time", "New 24-hour start time, like 20:00")),
            _minutes(
                "close",
                "New minutes before the start that sign-ups close",
                required=False,
            ),
            _optional(
                text(
                    "description",
                    "New line under the title; - to show a shark fact instead",
                    max_length=200,
                )
            ),
        ],
        suggest=suggest,
    ),
    Subcommand(
        ("event", "cancel"),
        "Cancel an upcoming event; its post says so",
        _cancel,
        (ADMIN_ROLE,),
        [EVENT_OPTION],
        suggest=suggest,
    ),
    CANCEL_ALL,
    Subcommand(
        ("event", "delete"),
        "Delete an event and its post (the data is kept)",
        _delete,
        (ADMIN_ROLE,),
        [EVENT_OPTION],
        suggest=suggest_any_events,
    ),
    Subcommand(
        ("event", "add"),
        "Put a member on an event's roster, even after sign-ups close",
        _add,
        (ADMIN_ROLE,),
        [
            EVENT_OPTION,
            user("member", "Who to add"),
            text(
                "answer",
                "Their answer",
                choices=[{"name": v, "value": k} for k, v in BUTTON_LABELS.items()],
            ),
            _optional(
                text("class", "Their class, such as Crusader", autocomplete=True)
            ),
        ],
        suggest=suggest,
    ),
    Subcommand(
        ("event", "remove"),
        "Take a member off an event's roster, even after sign-ups close",
        _remove,
        (ADMIN_ROLE,),
        [EVENT_OPTION, user("member", "Who to take off")],
        suggest=suggest,
    ),
    Subcommand(
        ("event", "types"),
        "List, add or remove this server's kinds of event, or turn statics on or off",
        _types,
        (ADMIN_ROLE,),
        [
            choice("action", "What to do", TYPE_ACTIONS),
            _optional(
                text(
                    "name",
                    "The type to add, remove or change, such as Siege",
                    max_length=32,
                    autocomplete=True,
                )
            ),
            boolean(
                "on",
                "With action:statics, whether its events use statics",
                required=False,
            ),
        ],
        suggest=suggest,
    ),
    Subcommand(("event", "list"), "List upcoming events", _list),
    Subcommand(
        ("event", "channel"),
        "Choose the channel where events are posted",
        _channel,
        (ADMIN_ROLE,),
        [
            {
                "type": CHANNEL,
                "name": "channel",
                "description": "Channel for event posts, such as #sign-up",
                "required": True,
                "channel_types": [TEXT_CHANNEL],
            }
        ],
    ),
    Subcommand(
        ("event", "close-time"),
        "Choose how long before the start sign-ups close",
        _close_time,
        (ADMIN_ROLE,),
        [_minutes("minutes", "Minutes before the start, such as 30", required=True)],
    ),
    Subcommand(
        ("event", "post-time"),
        "Choose how long before the start events are posted",
        _post_time,
        (ADMIN_ROLE,),
        [
            integer(
                "hours",
                "Hours before the start, such as 24; 0 posts right away",
                required=True,
                low=0,
                high=MAX_POST_HOURS,
            ),
            _optional(
                text(
                    "earliest",
                    f"No posts before this time of day, like 09:00; {ANY_TIME} for "
                    "any time",
                    max_length=5,
                )
            ),
        ],
    ),
    Subcommand(
        ("event", "settings"), "Show the event settings", _settings, (ADMIN_ROLE,)
    ),
)
