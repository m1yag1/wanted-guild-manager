"""When an event is posted: a set number of hours before it starts.

Set by `WGM_EVENT_POST_HOURS` and `WGM_EVENT_POST_EARLIEST`, read by the event
plugin. An event made earlier than that is saved with `post_at` and waits; a
job posts it when the time comes (ADR 0021).
"""

import logging
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig
from attrs import frozen

from wgm.db.models import Event
from wgm.domain.discord.client import DiscordApiError, DiscordClient
from wgm.domain.discord.context import CommandContext
from wgm.domain.events.roster import is_closed, post_components
from wgm.domain.events.services import EventServices
from wgm.plugins.spec import JobContext

logger = logging.getLogger(__name__)

MAX_POST_HOURS = 7 * 24
"""Events can be posted at most a week before the start."""


def parse_hours(text: str) -> int:
    """`WGM_EVENT_POST_HOURS`: 0 to a week.

    Raises:
        ValueError: It isn't a whole number in that range.
    """
    hours = int(text)
    if not 0 <= hours <= MAX_POST_HOURS:
        raise ValueError(text)
    return hours


def parse_clock(text: str) -> time | None:
    """`WGM_EVENT_POST_EARLIEST`: a 24-hour time like 09:00, or `any`.

    Raises:
        ValueError: It isn't a time like 09:00.
    """
    if text.strip().casefold() == "any":
        return None
    moment = time.fromisoformat(text.strip())
    return time(moment.hour, moment.minute)


@frozen
class PostTime:
    """How long before the start events are posted."""

    hours: int
    """0 posts right away."""
    earliest: time | None
    """No posts before this time of day. None: any time."""
    zone: ZoneInfo
    """The time zone `earliest` is in: the one times are entered in."""

    def due(self, event: Event) -> datetime | None:
        """When to post the event, or None to post it right away.

        That's `hours` before the start. If that's earlier in the day than
        `earliest`, it moves to `earliest` that same day, unless that would be
        after sign-ups close.
        """
        if not self.hours:
            return None
        due = event.starts_at - timedelta(hours=self.hours)
        if self.earliest is None:
            return due
        local = due.astimezone(self.zone)
        if local.time() >= self.earliest:
            return due
        moved = datetime.combine(local.date(), self.earliest, self.zone)
        moved = moved.astimezone(UTC)
        return moved if moved < (event.closes_at or event.starts_at) else due

    def describe(self) -> str:
        """Such as "24 hours before the start, not before 09:00 America/New_York"."""
        if not self.hours:
            return "right away"
        unit = "hour" if self.hours == 1 else "hours"
        when = f"{self.hours} {unit} before the start"
        if self.earliest is None:
            return when
        return f"{when}, not before {self.earliest:%H:%M} {self.zone}"


def post_time(ctx: CommandContext) -> PostTime:
    """The post time the event plugin's settings give."""
    config = ctx.plugins.config["event"]
    return PostTime(
        config["post_hours"], config["post_earliest"], ctx.settings.timezone
    )


def _stamp(moment: datetime | None) -> int:
    return int(moment.timestamp()) if moment else 0


def not_posted(event: Event) -> str:
    """Why nobody can join a waiting event yet."""
    return (
        f"**{event.title}** isn't posted yet. Sign-ups open when it goes up "
        f"<t:{_stamp(event.post_at)}:R>."
    )


OVERDUE = timedelta(minutes=5)
"""How late a post can be before the list warns about it."""


def waiting_line(event: Event, now: datetime) -> str:
    """For `/wgm event list`: when a waiting event goes up, or that it's late."""
    if event.post_at and event.post_at < now - OVERDUE:
        return (
            f"Overdue: I couldn't post it in <#{event.channel_id}> yet. "
            "Check `/wgm event settings`."
        )
    return f"Posts <t:{_stamp(event.post_at)}:R>, then sign-ups open"


async def post_waiting(
    db: SQLAlchemyAsyncConfig, discord: DiscordClient, now: datetime
) -> int:
    """Post every waiting event whose time has come, soonest start first.

    Each goes in the server's event channel, or the channel it was made in if
    none is set. One that can't be posted stays waiting for the next run.
    Returns how many were posted.
    """
    posted = 0
    async with db.get_session() as session:
        group = EventServices(session)
        for event in await group.events.due_to_post(now):
            settings = await group.guilds.for_guild(event.guild_id)
            channel_id = settings.event_channel_id or event.channel_id or ""
            try:
                event.message_id = await discord.post_message(
                    channel_id, post_components(event, now)
                )
            except DiscordApiError as error:
                logger.warning("Could not post event %s: %s", event.id, error)
                continue
            event.channel_id = channel_id
            if is_closed(event, now):
                event.closed_post_at = now
            await group.events.update(event)
            await session.commit()
            posted += 1
    return posted


async def post_job(ctx: JobContext) -> int:
    """The event plugin's job: post what is due as of now."""
    return await post_waiting(ctx.db, ctx.discord, ctx.clock())
