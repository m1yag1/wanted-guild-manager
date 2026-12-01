"""When an event is posted: a set number of hours before it starts.

Set by `WGM_EVENT_POST_HOURS` and `WGM_EVENT_POST_EARLIEST`, read by the event
plugin.
"""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from attrs import frozen

from wgm.db.models import Event
from wgm.domain.discord.context import CommandContext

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
