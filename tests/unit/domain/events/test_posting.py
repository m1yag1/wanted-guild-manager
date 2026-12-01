"""When events are posted: WGM_EVENT_POST_HOURS and WGM_EVENT_POST_EARLIEST."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from wgm.db.models import Event
from wgm.domain.events.posting import PostTime, parse_clock, parse_hours

EASTERN = ZoneInfo("America/New_York")
NINE = time(9, 0)


def _starting(local: datetime) -> Event:
    starts_at = local.replace(tzinfo=EASTERN).astimezone(UTC)
    return Event(
        guild_id="1",
        title="Siege",
        starts_at=starts_at,
        closes_at=starts_at - timedelta(minutes=30),
        created_by="42",
    )


@pytest.mark.parametrize(
    ("starts", "hours", "earliest", "posts"),
    [
        # Saturday 8 PM: Friday 8 PM, after 9 AM so it doesn't move.
        (datetime(2026, 12, 5, 20), 24, NINE, datetime(2026, 12, 4, 20)),
        # Saturday 7 AM: Friday 7 AM is too early, so Friday 9 AM.
        (datetime(2026, 12, 5, 7), 24, NINE, datetime(2026, 12, 4, 9)),
        # Any time of day: Friday 7 AM.
        (datetime(2026, 12, 5, 7), 24, None, datetime(2026, 12, 4, 7)),
        # 9 AM would be after sign-ups close at 6:30, so 5 AM stands.
        (datetime(2026, 12, 5, 7), 2, NINE, datetime(2026, 12, 5, 5)),
        # Across the spring clock change: 9 AM on each side of it.
        (datetime(2026, 3, 8, 7), 24, NINE, datetime(2026, 3, 7, 9)),
        (datetime(2026, 3, 9, 7), 24, NINE, datetime(2026, 3, 8, 9)),
        # 0 hours: post right away.
        (datetime(2026, 12, 5, 7), 0, NINE, None),
    ],
)
def test_events_post_hours_before_the_start_but_not_too_early_in_the_day(
    starts: datetime, hours: int, earliest: time | None, posts: datetime | None
) -> None:
    due = PostTime(hours, earliest, EASTERN).due(_starting(starts))

    local = due.astimezone(EASTERN).replace(tzinfo=None) if due else None
    assert local == posts


@pytest.mark.parametrize(
    ("hours", "earliest", "said"),
    [
        (24, NINE, "24 hours before the start, not before 09:00 America/New_York"),
        (1, None, "1 hour before the start"),
        (0, NINE, "right away"),
    ],
)
def test_the_post_time_reads_as_a_sentence(
    hours: int, earliest: time | None, said: str
) -> None:
    assert PostTime(hours, earliest, EASTERN).describe() == said


def test_the_settings_are_hours_up_to_a_week_and_a_clock_time() -> None:
    assert parse_hours("0") == 0
    assert parse_hours("168") == 168
    assert parse_clock(" 09:30 ") == time(9, 30)
    assert parse_clock("ANY") is None
    for bad in ("-1", "169", "1.5"):
        with pytest.raises(ValueError):
            parse_hours(bad)
    with pytest.raises(ValueError):
        parse_clock("9am")
