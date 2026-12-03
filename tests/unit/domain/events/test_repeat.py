"""Repeating events: made with `repeat`, then one week at a time by a job."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import httpx
import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig

from tests.fixtures.app import Interact
from tests.fixtures.discord import ADMIN_ROLE_ID, GUILD_ID, MakeCommand
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.models import Event, EventSeries
from wgm.domain.discord.client import DiscordClient
from wgm.domain.events.repeat import make_next_weeks, repeat_job
from wgm.domain.events.services import EventServices
from wgm.plugins import JobContext

ADMIN = {"roles": (ADMIN_ROLE_ID,)}
EVENT = {"title": "Siege night", "type": "Siege", "date": "2099-12-05", "time": "20:00"}
NINE = time(9, 0)
# Saturday 2026-10-31 20:00 Eastern (EDT) is 2026-11-01 00:00 UTC. DST ends the
# next morning, so a week later 20:00 Eastern (EST) is 2026-11-08 01:00 UTC.
FIRST = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
SECOND = datetime(2026, 11, 8, 1, 0, tzinfo=UTC)
STARTED = FIRST + timedelta(hours=1)


@pytest.fixture(autouse=True)
def roles(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [{"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"}],
    )
    return discord_api


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


async def _rows(db_config: SQLAlchemyAsyncConfig) -> tuple[list[Event], list[Any]]:
    async with db_config.get_session() as session:
        group = EventServices(session)
        events = await group.events.get_many(order_by=[("starts_at", False)])
        return list(events), list(await group.series.get_many())


async def _series(
    db_config: SQLAlchemyAsyncConfig,
    *,
    stopped: bool = False,
    first_day: date = date(2026, 10, 31),
    every_weeks: int = 1,
    latest_at: datetime = FIRST,
    **latest: Any,
) -> None:
    """A Saturday 20:00 series that starts on FIRST's day; its latest week is FIRST."""
    async with db_config.get_session() as session:
        group = EventServices(session)
        series = await group.series.create(
            EventSeries(
                guild_id=GUILD_ID,
                title="Siege night",
                description="Versus Ruin",
                weekday=5,
                first_day=first_day,
                every_weeks=every_weeks,
                start_time=time(20, 0),
                timezone="America/New_York",
                close_minutes=30,
                created_by="42",
                stopped_at=FIRST if stopped else None,
            )
        )
        await group.events.create(
            Event(
                guild_id=GUILD_ID,
                title="Siege night",
                starts_at=latest_at,
                created_by="42",
                channel_id="7",
                message_id="1",
                series_id=series.id,
                **latest,
            )
        )
        await session.commit()


@pytest.mark.anyio
async def test_repeat_weekly_makes_a_series_with_the_first_week(
    interact: Interact, wgm_command: MakeCommand, db_config: SQLAlchemyAsyncConfig
) -> None:
    reply = await interact(
        wgm_command("event create", **ADMIN, **EVENT, close=45, repeat="weekly")
    )
    events, series = await _rows(db_config)

    assert _content(reply).endswith(
        "\nIt repeats every Saturday at 20:00 America/New_York."
    )
    [made] = series
    assert (made.weekday, made.start_time, made.close_minutes) == (5, time(20), 45)
    assert (made.first_day, made.every_weeks) == (date(2099, 12, 5), 1)
    assert (made.title, made.timezone, made.stopped_at) == (
        "Siege night",
        "America/New_York",
        None,
    )
    assert made.event_type is not None
    assert made.event_type.name == "Siege"
    assert [event.series_id for event in events] == [made.id]


@pytest.mark.anyio
async def test_repeat_bi_weekly_makes_a_series_two_weeks_apart(
    interact: Interact, wgm_command: MakeCommand, db_config: SQLAlchemyAsyncConfig
) -> None:
    reply = await interact(
        wgm_command("event create", **ADMIN, **EVENT, repeat="bi-weekly")
    )
    _, [made] = await _rows(db_config)

    assert _content(reply).endswith(
        "\nIt repeats every 2 weeks on Saturday at 20:00 America/New_York."
    )
    assert (made.first_day, made.every_weeks) == (date(2099, 12, 5), 2)


@pytest.mark.anyio
@pytest.mark.parametrize("repeat", [{}, {"repeat": "once"}])
async def test_once_is_the_default_and_makes_no_series(
    interact: Interact,
    wgm_command: MakeCommand,
    db_config: SQLAlchemyAsyncConfig,
    repeat: dict[str, str],
) -> None:
    reply = await interact(wgm_command("event create", **ADMIN, **EVENT, **repeat))
    events, series = await _rows(db_config)

    assert "repeats" not in _content(reply)
    assert (series, [event.series_id for event in events]) == ([], [None])


@pytest.mark.anyio
async def test_no_series_is_kept_when_the_first_week_cannot_be_posted(
    interact: Interact,
    wgm_command: MakeCommand,
    discord_api: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    discord_api.responses["POST /channels/1290000000000000001/messages"] = (
        403,
        {"message": "Missing Access"},
    )

    reply = await interact(
        wgm_command("event create", **ADMIN, **EVENT, repeat="weekly")
    )

    assert "so the event wasn't created" in _content(reply)
    assert await _rows(db_config) == ([], [])


@pytest.mark.anyio
async def test_the_next_week_keeps_the_eastern_time_across_daylight_saving(
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    await _series(db_config)

    made = await make_next_weeks(db_config, STARTED, 24, NINE)
    events, [series] = await _rows(db_config)

    assert made == 1
    _, second = events
    assert (second.starts_at, second.closes_at, second.post_at) == (
        SECOND,
        SECOND - timedelta(minutes=30),
        SECOND - timedelta(hours=24),
    )
    assert (second.title, second.description, second.series_id) == (
        "Siege night",
        "Versus Ruin",
        series.id,
    )
    assert (second.channel_id, second.message_id, second.signups) == ("7", None, [])
    assert second.waiting
    assert second.shark_fact is not None


@pytest.mark.anyio
async def test_one_week_exists_at_a_time(db_config: SQLAlchemyAsyncConfig) -> None:
    await _series(db_config)

    before = await make_next_weeks(db_config, FIRST - timedelta(minutes=1), 24, NINE)
    made = await make_next_weeks(db_config, STARTED, 24, NINE)
    again = await make_next_weeks(db_config, STARTED + timedelta(minutes=1), 24, NINE)
    events, _ = await _rows(db_config)

    assert (before, made, again) == (0, 1, 0)
    assert [event.starts_at for event in events] == [FIRST, SECOND]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("now", "starts"),
    [
        # Down for two weeks: the next week is the coming Saturday.
        (datetime(2026, 11, 20, 12, 0, tzinfo=UTC), datetime(2026, 11, 22, 1, 0)),
        # Down until SECOND's sign-ups closed: it's skipped too.
        (SECOND - timedelta(minutes=10), SECOND + timedelta(days=7)),
    ],
)
async def test_missed_weeks_are_skipped(
    db_config: SQLAlchemyAsyncConfig, now: datetime, starts: datetime
) -> None:
    await _series(db_config)

    await make_next_weeks(db_config, now, 24, NINE)
    events, _ = await _rows(db_config)

    starts = starts.replace(tzinfo=UTC)
    assert (events[-1].starts_at, events[-1].post_at) == (
        starts,
        starts - timedelta(hours=24),
    )


@pytest.mark.anyio
async def test_every_2_weeks_skips_a_week(db_config: SQLAlchemyAsyncConfig) -> None:
    await _series(db_config, every_weeks=2)

    await make_next_weeks(db_config, STARTED, 24, NINE)
    events, _ = await _rows(db_config)

    assert events[-1].starts_at == SECOND + timedelta(days=7)


@pytest.mark.anyio
@pytest.mark.parametrize("days", [-2, 2])
async def test_moving_one_week_keeps_the_series_on_its_day(
    db_config: SQLAlchemyAsyncConfig, days: int
) -> None:
    """The latest week moved to Thursday or Monday: next week is still Saturday."""
    await _series(db_config, latest_at=FIRST + timedelta(days=days))

    await make_next_weeks(db_config, SECOND - timedelta(days=4), 24, NINE)
    events, _ = await _rows(db_config)

    assert events[-1].starts_at == SECOND


@pytest.mark.anyio
async def test_a_series_moved_a_week_later_starts_on_its_new_first_day(
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    """Every 2 weeks from SECOND, after FIRST became a different event."""
    await _series(db_config, first_day=date(2026, 11, 7), every_weeks=2)

    await make_next_weeks(db_config, STARTED, 24, NINE)
    events, _ = await _rows(db_config)

    assert events[-1].starts_at == SECOND


@pytest.mark.anyio
@pytest.mark.parametrize(
    "latest",
    [{"cancelled_at": FIRST}, {"deleted_at": FIRST, "deleted_by": "42"}],
)
async def test_a_cancelled_or_deleted_week_does_not_stop_the_series(
    db_config: SQLAlchemyAsyncConfig, latest: dict[str, Any]
) -> None:
    await _series(db_config, **latest)

    made = await make_next_weeks(db_config, STARTED, 24, NINE)
    events, _ = await _rows(db_config)

    assert made == 1
    assert (events[-1].starts_at, events[-1].cancelled_at) == (SECOND, None)


@pytest.mark.anyio
async def test_a_stopped_series_makes_nothing(db_config: SQLAlchemyAsyncConfig) -> None:
    await _series(db_config, stopped=True)

    made = await make_next_weeks(db_config, STARTED, 24, NINE)
    events, _ = await _rows(db_config)

    assert (made, len(events)) == (0, 1)


@pytest.mark.anyio
async def test_the_job_uses_its_clock_and_the_post_settings(
    db_config: SQLAlchemyAsyncConfig, discord_api: FakeDiscordApi
) -> None:
    await _series(db_config)
    config = {"post_hours": 0, "post_earliest": None}
    async with httpx.AsyncClient() as http:
        discord = DiscordClient("t", discord_api.url, http)
        made = await repeat_job(JobContext(db_config, discord, config, lambda: STARTED))
    events, _ = await _rows(db_config)

    assert made == 1
    assert events[-1].post_at == STARTED  # 0 hours: the post job puts it up now
