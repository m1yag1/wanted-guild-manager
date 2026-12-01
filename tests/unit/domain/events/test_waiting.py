"""Events that wait to be posted, then go up when the posting job runs."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig

from tests.fixtures.app import Interact
from tests.fixtures.discord import (
    ADMIN_ROLE_ID,
    GUILD_ID,
    MakeButton,
    MakeCommand,
    post_words,
)
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.models import Event
from wgm.domain.discord.client import DiscordClient
from wgm.domain.events.posting import post_job, post_waiting
from wgm.domain.events.services import EventService, GuildSettingsService
from wgm.plugins import JobContext

ADMIN = {"roles": (ADMIN_ROLE_ID,)}
APP_ID = "1310000000000000000"
CHANNEL = "1290000000000000001"
"""Where the commands run; events post here when no event channel is set."""
POSTING = str((1 << 10) | (1 << 11) | (1 << 14) | (1 << 16))
EVENT = {"title": "Siege night", "type": "Siege", "date": "2099-12-05", "time": "20:00"}
# 2099-12-05 20:00 Eastern is 2099-12-06 01:00 UTC; 24 hours before is 8 PM.
STARTS = datetime(2099, 12, 6, 1, 0, tzinfo=UTC)
POSTS = STARTS - timedelta(hours=24)
EASTERN = ZoneInfo("America/New_York")


@pytest.fixture
def post_hours() -> str:
    """Post events 24 hours before they start, so new ones wait."""
    return "24"


@pytest.fixture(autouse=True)
def roles(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    """Discord says the app can post in the command's channel."""
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [
            {"id": GUILD_ID, "name": "@everyone", "permissions": POSTING},
            {"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"},
        ],
    )
    discord_api.responses[f"GET /guilds/{GUILD_ID}/members/{APP_ID}"] = (
        200,
        {"roles": []},
    )
    discord_api.responses[f"GET /channels/{CHANNEL}"] = (
        200,
        {"id": CHANNEL, "name": "sign-up", "permission_overwrites": []},
    )
    return discord_api


@pytest.fixture
async def discord(discord_api: FakeDiscordApi) -> AsyncIterator[DiscordClient]:
    async with httpx.AsyncClient() as http:
        yield DiscordClient("test-token", discord_api.url, http)


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


def _posts(api: FakeDiscordApi) -> list[Any]:
    return [r for r in api.requests if r.method == "POST" and "/messages" in r.path]


def _discord_writes(api: FakeDiscordApi) -> list[str]:
    return [
        f"{r.method} {r.path}"
        for r in api.requests
        if r.method in ("POST", "PATCH", "DELETE") and r.path.startswith("/channels")
    ]


async def _events(db_config: SQLAlchemyAsyncConfig) -> dict[str, Event]:
    async with db_config.get_session() as session:
        found = await EventService(session=session).get_many()
    return {event.title: event for event in found}


@pytest.fixture
async def waiting(
    interact: Interact, wgm_command: MakeCommand, db_config: SQLAlchemyAsyncConfig
) -> Event:
    await interact(wgm_command("event create", **ADMIN, **EVENT))
    return (await _events(db_config))["Siege night"]


@pytest.mark.anyio
async def test_far_off_events_are_saved_to_post_later(
    interact: Interact,
    wgm_command: MakeCommand,
    roles: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    created = await interact(wgm_command("event create", **ADMIN, **EVENT))
    listed = await interact(wgm_command("event list"))
    event = (await _events(db_config))["Siege night"]

    stamp = int(POSTS.timestamp())
    assert _content(created) == (
        f"Saved **Siege night**. I'll post it in <#{CHANNEL}> <t:{stamp}:f> "
        f"(<t:{stamp}:R>). Until then it shows in `/wgm event list`, but nobody "
        "can sign up."
    )
    assert _posts(roles) == []
    assert (event.waiting, event.post_at, event.channel_id) == (True, POSTS, CHANNEL)
    assert f"Posts <t:{stamp}:R>, then sign-ups open\nAttending 0" in _content(listed)


@pytest.mark.anyio
async def test_a_waiting_event_is_refused_where_the_app_cannot_post(
    interact: Interact,
    wgm_command: MakeCommand,
    roles: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    roles.responses[f"GET /channels/{CHANNEL}"] = (403, {"message": "Missing Access"})

    created = await interact(wgm_command("event create", **ADMIN, **EVENT))

    assert _content(created).startswith(
        f"I can't post in <#{CHANNEL}>, so the event wasn't created."
    )
    assert await _events(db_config) == {}


@pytest.mark.anyio
async def test_the_job_posts_due_events_soonest_start_first(
    db_config: SQLAlchemyAsyncConfig,
    discord: DiscordClient,
    discord_api: FakeDiscordApi,
) -> None:
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    async with db_config.get_session() as session:
        events = EventService(session=session)
        rows: list[tuple[str, int, int, dict[str, Any]]] = [
            ("Later", 30, -1, {}),
            ("Sooner", 20, -5, {}),
            ("Not yet", 25, 1, {}),
            ("Cancelled", 21, -1, {"cancelled_at": now}),
            ("Started", -1, -30, {}),
            ("Posted", 22, -1, {"message_id": "9"}),
        ]
        for title, starts, post_at, extra in rows:
            await events.create(
                Event(
                    guild_id=GUILD_ID,
                    title=title,
                    starts_at=now + timedelta(hours=starts),
                    post_at=now + timedelta(minutes=post_at),
                    channel_id=CHANNEL,
                    created_by="42",
                    **extra,
                ),
                auto_commit=True,
            )

    first = await post_waiting(db_config, discord, now)
    again = await post_job(JobContext(db_config, discord, {}, clock=lambda: now))
    found = await _events(db_config)

    assert (first, again) == (2, 0)
    titles = [post_words(r.body).splitlines()[0] for r in _posts(discord_api)]
    assert ["Sooner" in titles[0], "Later" in titles[1]] == [True, True]
    assert found["Sooner"].message_id == "5550001"
    assert not found["Sooner"].waiting
    assert found["Not yet"].waiting


@pytest.mark.anyio
async def test_the_job_uses_the_event_channel_and_retries_when_it_cannot_post(
    interact: Interact,
    wgm_command: MakeCommand,
    discord_api: FakeDiscordApi,
    discord: DiscordClient,
    db_config: SQLAlchemyAsyncConfig,
    waiting: Event,
) -> None:
    now = datetime.now(UTC)
    discord_api.responses[f"POST /channels/{CHANNEL}/messages"] = (
        403,
        {"message": "Missing Access"},
    )
    async with db_config.get_session() as session:
        waiting.post_at = now - timedelta(hours=1)  # due an hour ago
        await EventService(session=session).update(waiting, auto_commit=True)

    failed = await post_waiting(db_config, discord, now)
    listed = await interact(wgm_command("event list"))
    async with db_config.get_session() as session:
        await GuildSettingsService(session=session).set_event_channel(GUILD_ID, "888")
        await session.commit()
    posted = await post_waiting(db_config, discord, now)
    event = (await _events(db_config))["Siege night"]

    assert failed == 0
    assert "Overdue: I couldn't post it in <#" in _content(listed)
    assert posted == 1
    assert (event.channel_id, event.message_id) == ("888", "5550001")
    assert _discord_writes(discord_api)[-1] == "POST /channels/888/messages"


@pytest.mark.anyio
async def test_a_post_that_goes_up_after_closing_is_locked(
    db_config: SQLAlchemyAsyncConfig, discord: DiscordClient, waiting: Event
) -> None:
    now = STARTS - timedelta(minutes=10)

    await post_waiting(db_config, discord, now)
    event = (await _events(db_config))["Siege night"]

    assert event.closed_post_at == now


@pytest.mark.anyio
async def test_nobody_joins_a_waiting_event(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    roles: FakeDiscordApi,
    waiting: Event,
) -> None:
    event_id = str(waiting.id)
    said = (
        "**Siege night** isn't posted yet. Sign-ups open when it goes up "
        f"<t:{int(POSTS.timestamp())}:R>."
    )

    added = await interact(
        wgm_command("event add", event=event_id, member="2", answer="dps", **ADMIN)
    )
    removed = await interact(
        wgm_command("event remove", event=event_id, member="2", **ADMIN)
    )
    reminded = await interact(wgm_command("event remind", event=event_id, **ADMIN))
    pressed = await interact(wgm_button(f"signup:{event_id}:tank"))

    assert _content(added) == said
    assert _content(removed) == said
    assert _content(reminded) == f"{said} Reminders can go out after that."
    assert _content(pressed) == said
    assert _discord_writes(roles) == []


@pytest.mark.anyio
async def test_waiting_events_change_without_touching_discord(
    interact: Interact,
    wgm_command: MakeCommand,
    roles: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
    waiting: Event,
) -> None:
    event_id = str(waiting.id)

    edited = await interact(
        wgm_command("event edit", event=event_id, date="2099-12-06", **ADMIN)
    )
    moved = (await _events(db_config))["Siege night"]
    tomorrow = (datetime.now(UTC) + timedelta(hours=3)).astimezone(EASTERN)
    soon = await interact(
        wgm_command(
            "event edit",
            event=event_id,
            date=f"{tomorrow:%Y-%m-%d}",
            time=f"{tomorrow:%H:%M}",
            **ADMIN,
        )
    )
    inside = (await _events(db_config))["Siege night"]
    cancelled = await interact(wgm_command("event cancel", event=event_id, **ADMIN))
    deleted = await interact(wgm_command("event delete", event=event_id, **ADMIN))

    later = int((POSTS + timedelta(days=1)).timestamp())
    assert f"Posts <t:{later}:R>, then sign-ups open" in _content(edited)
    assert moved.post_at == POSTS + timedelta(days=1)
    assert "Posts <t:" in _content(soon)
    assert inside.post_at is not None
    assert inside.post_at <= datetime.now(UTC)  # inside the window: post now
    assert _content(cancelled) == "Cancelled **Siege night**. It was never posted."
    assert _content(deleted) == (
        "Deleted **Siege night**. It was never posted. Its data is kept in the "
        "database."
    )
    assert _discord_writes(roles) == []


@pytest.mark.anyio
async def test_cancel_all_skips_waiting_events(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    roles: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
    waiting: Event,
) -> None:
    await interact(wgm_command("event cancel-all", **ADMIN))
    pressed = json.loads(wgm_button("cancelall:go:*"))
    pressed["member"]["roles"] = [ADMIN_ROLE_ID]
    await interact(json.dumps(pressed).encode())

    assert (await _events(db_config))["Siege night"].cancelled_at is not None
    assert [w for w in _discord_writes(roles) if "/messages/" in w] == []
