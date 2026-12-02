"""Removing old events after WGM_EVENT_KEEP_HOURS."""

from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig
from attrs import evolve

from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.models import Event
from wgm.domain.discord.client import DiscordClient
from wgm.domain.events.plugin import EventPlugin
from wgm.domain.events.retention import keep_hours_job, remove_old_events
from wgm.domain.events.seed import TEST_TYPE
from wgm.domain.events.services import EventService, EventServices
from wgm.lib.settings import DiscordSettings, Settings
from wgm.plugins import JobContext, PluginError, load_plugins

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


@pytest.fixture
async def discord(discord_api: FakeDiscordApi) -> AsyncIterator[DiscordClient]:
    async with httpx.AsyncClient() as http:
        yield DiscordClient("test-token", discord_api.url, http)


async def _event(
    db_config: SQLAlchemyAsyncConfig,
    title: str,
    started: timedelta,
    message_id: str | None = None,
    **extra: object,
) -> None:
    async with db_config.get_session() as session:
        await EventService(session=session).create(
            Event(
                guild_id="1",
                title=title,
                starts_at=NOW - started,
                created_by="42",
                channel_id="7",
                message_id=message_id,
                **extra,
            ),
            auto_commit=True,
        )


async def _deleted(db_config: SQLAlchemyAsyncConfig) -> dict[str, datetime | None]:
    async with db_config.get_session() as session:
        events = await EventService(session=session).get_many()
    return {event.title: event.deleted_at for event in events}


@pytest.mark.anyio
async def test_old_events_lose_their_post_and_are_soft_deleted(
    db_config: SQLAlchemyAsyncConfig,
    discord: DiscordClient,
    discord_api: FakeDiscordApi,
) -> None:
    await _event(db_config, "old", timedelta(days=2), "1")
    await _event(db_config, "cancelled", timedelta(days=3), "2", cancelled_at=NOW)
    await _event(db_config, "never posted", timedelta(days=2))
    await _event(db_config, "yesterday", timedelta(hours=20), "3")
    await _event(db_config, "upcoming", -timedelta(days=1), "4")
    earlier = NOW - timedelta(days=5)
    await _event(db_config, "deleted", timedelta(days=9), "5", deleted_at=earlier)

    first = await remove_old_events(db_config, discord, NOW, keep_hours=24)
    second = await remove_old_events(db_config, discord, NOW, keep_hours=24)

    assert (first, second) == (3, 0)
    assert [(r.method, r.path) for r in discord_api.requests] == [
        ("DELETE", "/channels/7/messages/1"),
        ("DELETE", "/channels/7/messages/2"),
    ]
    assert await _deleted(db_config) == {
        "old": NOW,
        "cancelled": NOW,
        "never posted": NOW,
        "yesterday": None,
        "upcoming": None,
        "deleted": earlier,
    }


@pytest.mark.anyio
async def test_test_events_go_an_hour_after_they_are_made(
    db_config: SQLAlchemyAsyncConfig, discord: DiscordClient
) -> None:
    async with db_config.get_session() as session:
        test_type = await EventServices(session).types.unlisted("1", TEST_TYPE, NOW)
        await session.commit()
    tomorrow = -timedelta(days=1)
    made = NOW - timedelta(hours=2)
    await _event(
        db_config, "smoke", tomorrow, event_type_id=test_type.id, created_at=made
    )
    await _event(
        db_config,
        "just seeded",
        tomorrow,
        event_type_id=test_type.id,
        created_at=NOW - timedelta(minutes=30),
    )
    await _event(db_config, "real", tomorrow, created_at=made)

    removed = await remove_old_events(db_config, discord, NOW, keep_hours=1)

    assert removed == 1
    assert await _deleted(db_config) == {
        "smoke": NOW,
        "just seeded": None,
        "real": None,
    }


@pytest.mark.anyio
async def test_posts_already_gone_are_fine_and_other_errors_retry_later(
    db_config: SQLAlchemyAsyncConfig,
    discord: DiscordClient,
    discord_api: FakeDiscordApi,
) -> None:
    await _event(db_config, "gone", timedelta(days=2), "1")
    await _event(db_config, "down", timedelta(days=2), "2")
    discord_api.responses["DELETE /channels/7/messages/1"] = (404, {"code": 10008})
    discord_api.responses["DELETE /channels/7/messages/2"] = (500, {})

    removed = await remove_old_events(db_config, discord, NOW, keep_hours=24)

    assert removed == 1
    assert await _deleted(db_config) == {"gone": NOW, "down": None}


@pytest.mark.anyio
async def test_the_job_uses_its_clock_and_keep_hours(
    db_config: SQLAlchemyAsyncConfig, discord: DiscordClient
) -> None:
    await _event(db_config, "old", timedelta(days=2))
    config = {"keep_hours": 72}
    three = JobContext(db_config, discord, config, clock=lambda: NOW)
    later = JobContext(
        db_config, discord, config, clock=lambda: NOW + timedelta(days=1, hours=1)
    )

    assert await keep_hours_job(three) == 0
    assert await keep_hours_job(later) == 1


def _config(**env: str) -> Mapping[str, Any]:
    settings = Settings(discord=DiscordSettings(public_key="abc"))
    return load_plugins(evolve(settings, plugins=("event",), environ=env)).config[
        "event"
    ]


def test_the_job_runs_hourly_and_at_start_only_when_keep_hours_is_set() -> None:
    unset, one = _config(), _config(WGM_EVENT_KEEP_HOURS="1")

    assert unset["keep_hours"] is None
    assert [job.name for job in EventPlugin().jobs(unset)] == [
        "make next weeks",
        "post waiting events",
        "lock closed posts",
    ]
    assert one["keep_hours"] == 1
    assert [(j.name, j.seconds, j.at_start) for j in EventPlugin().jobs(one)] == [
        ("make next weeks", 60.0, False),
        ("post waiting events", 60.0, False),
        ("lock closed posts", 60.0, False),
        ("remove old events", 3600.0, True),
    ]


@pytest.mark.parametrize("text", ["0", "-1", "soon"])
def test_keep_hours_must_be_a_positive_whole_number(text: str) -> None:
    with pytest.raises(PluginError, match="WGM_EVENT_KEEP_HOURS"):
        _config(WGM_EVENT_KEEP_HOURS=text)
