"""Repeating events: each series gets its next week once the latest week starts.

Only one week of a series exists at a time (ADR 0022). Each week is a normal
event with its own sign ups; nothing carries over. Times are kept as the wall
clock in the series' time zone, so 20:00 stays 20:00 across daylight saving.
"""

import calendar
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig

from wgm.db.models import Event, EventSeries, SharkFact
from wgm.domain.events.posting import PostTime
from wgm.domain.events.services import EventServices, closing_time
from wgm.plugins.spec import JobContext

WEEK = timedelta(days=7)
EVERY_WEEKS = {"weekly": 1, "bi-weekly": 2}
"""How many weeks apart each `repeat` choice is."""
REPEATS = ("once", *EVERY_WEEKS)
"""The `repeat` choices on `/wgm event create`."""


def repeating(
    event: Event, zone: ZoneInfo, close_minutes: int, every_weeks: int
) -> EventSeries:
    """A series repeating `event` every few weeks, on its weekday and time in `zone`."""
    local = event.starts_at.astimezone(zone)
    return EventSeries(
        guild_id=event.guild_id,
        title=event.title,
        event_type=event.event_type,
        description=event.description,
        weekday=local.weekday(),
        first_day=local.date(),
        every_weeks=every_weeks,
        start_time=local.time(),
        timezone=zone.key,
        close_minutes=close_minutes,
        created_by=event.created_by,
    )


def repeats_line(series: EventSeries) -> str:
    """Such as "It repeats every 2 weeks on Sunday at 20:00 America/New_York."."""
    day = calendar.day_name[series.weekday]
    every = day if series.every_weeks == 1 else f"{series.every_weeks} weeks on {day}"
    return f"It repeats every {every} at {series.start_time:%H:%M} {series.timezone}."


def next_start(series: EventSeries, latest: datetime, now: datetime) -> datetime:
    """The series' next scheduled start after `latest`, at its wall-clock time.

    Weeks are counted from the series' first day. The next one is at least
    half a step after `latest`, so a week moved a few days either way doesn't
    shift the series or make an extra week. Weeks whose sign-ups would already
    be closed at `now`, such as while the app was down, are skipped.
    """
    zone = ZoneInfo(series.timezone)
    step = WEEK * series.every_weeks
    earliest = latest.astimezone(zone).date() + timedelta(days=step.days // 2)
    close = timedelta(minutes=series.close_minutes)
    day = series.first_day
    while True:
        starts_at = datetime.combine(day, series.start_time, zone).astimezone(UTC)
        if day >= earliest and starts_at - close > now:
            return starts_at
        day += step


def next_week(
    series: EventSeries, latest: Event, now: datetime, fact: SharkFact | None
) -> Event:
    """The series' next week, after `latest`, waiting in `latest`'s channel."""
    starts_at = next_start(series, latest.starts_at, now)
    return Event(
        guild_id=series.guild_id,
        title=series.title,
        event_type_id=series.event_type_id,
        starts_at=starts_at,
        closes_at=closing_time(starts_at, series.close_minutes, now),
        description=series.description,
        shark_fact=fact,
        created_by=series.created_by,
        channel_id=latest.channel_id,
        series_id=series.id,
    )


async def make_next_weeks(
    db: SQLAlchemyAsyncConfig, now: datetime, hours: int, earliest: time | None
) -> int:
    """Make the next week of every active series whose latest week has started.

    A cancelled or deleted week still counts as the latest. The new week waits
    for the posting job, `hours` before it starts but not before `earliest`
    (see `PostTime`). Returns how many weeks were made.
    """
    made = 0
    async with db.get_session() as session:
        group = EventServices(session)
        for series in await group.series.active():
            latest = await group.events.latest_in_series(series)
            if latest is None or latest.starts_at > now:
                continue
            event = next_week(series, latest, now, await group.facts.pick())
            due = PostTime(hours, earliest, ZoneInfo(series.timezone)).due(event)
            event.post_at = due or now
            await group.events.create(event)
            made += 1
        await session.commit()
    return made


async def repeat_job(ctx: JobContext) -> int:
    """The event plugin's job: make the weeks that are due as of now."""
    return await make_next_weeks(
        ctx.db, ctx.clock(), ctx.config["post_hours"], ctx.config["post_earliest"]
    )
