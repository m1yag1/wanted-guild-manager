"""`/wgm event list`: a page of upcoming events at a time, with Prev and Next."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig

from tests.fixtures.app import Interact
from tests.fixtures.discord import (
    ADMIN_ROLE_ID,
    GUILD_ID,
    MakeButton,
    MakeCommand,
)
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.models import Event, Signup, SignupStatus
from wgm.domain.events.listing import MESSAGE_LIMIT, PER_PAGE, fit
from wgm.domain.events.services import EventService

ADMIN = {"roles": (ADMIN_ROLE_ID,)}
ORIGINAL = (
    "PATCH /webhooks/1310000000000000000/fake-interaction-token/messages/@original"
)


@pytest.fixture(autouse=True)
def roles(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [{"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"}],
    )
    return discord_api


async def _add_events(
    db_config: SQLAlchemyAsyncConfig,
    count: int,
    *,
    title: str = "Siege",
    absent: int = 0,
) -> None:
    """Upcoming events a day apart, each with `absent` members giving a reason."""
    start = datetime.now(UTC) + timedelta(days=1)
    async with db_config.get_session() as session:
        events = EventService(session=session)
        for number in range(count):
            starts_at = start + timedelta(days=number)
            event = Event(
                guild_id=GUILD_ID,
                title=f"{title} {number + 1}"[:100],
                starts_at=starts_at,
                closes_at=starts_at - timedelta(minutes=30),
                created_by="1",
            )
            event.signups = [
                Signup(
                    user_id=str(member),
                    character_name=f"Member{member:02}"[:64],
                    status=SignupStatus.NOT_ATTENDING,
                    reason="Working the night shift again this week, sorry",
                )
                for member in range(absent)
            ]
            await events.create(event)
        await session.commit()


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


def _nav(reply: dict[str, Any]) -> list[dict[str, Any]]:
    rows = reply["data"].get("components") or []
    return [
        b for row in rows for b in row["components"] if "eventlist" in b["custom_id"]
    ]


def _admin(body: bytes) -> bytes:
    payload = json.loads(body)
    payload["member"]["roles"] = [ADMIN_ROLE_ID]
    return json.dumps(payload).encode()


@pytest.mark.anyio
async def test_one_page_has_no_page_line_or_buttons(
    interact: Interact, wgm_command: MakeCommand, db_config: SQLAlchemyAsyncConfig
) -> None:
    await _add_events(db_config, PER_PAGE)

    reply = await interact(wgm_command("event list"))

    assert reply["data"]["flags"] == 64
    assert _content(reply).startswith("**1.** **Siege 1**")
    assert "Siege 5" in _content(reply)
    assert "Page" not in _content(reply)
    assert _nav(reply) == []


@pytest.mark.anyio
async def test_many_events_come_a_page_at_a_time(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    await _add_events(db_config, 12)

    first = await interact(wgm_command("event list"))
    prev, after = _nav(first)
    second = await interact(wgm_button(after["custom_id"]))
    last = await interact(wgm_button(_nav(second)[1]["custom_id"]))
    back = await interact(wgm_button(_nav(last)[0]["custom_id"]))

    assert _content(first).startswith("**Page 1 of 3** · 12 upcoming events\n\n")
    assert "Siege 5" in _content(first)
    assert "Siege 6" not in _content(first)
    assert prev["disabled"] is True
    assert after["disabled"] is False
    assert second["type"] == 7  # replaces the private reply
    assert _content(second).startswith("**Page 2 of 3**")
    assert "**6.** **Siege 6**" in _content(second)  # numbers carry on
    assert _content(last).startswith("**Page 3 of 3**")
    assert "**12.** **Siege 12**" in _content(last)
    assert _nav(last)[1]["disabled"] is True
    assert _content(back).startswith("**Page 2 of 3**")


def _statics_labels(reply: dict[str, Any]) -> list[str]:
    rows = reply["data"].get("components") or []
    return [
        b["label"]
        for row in rows
        for b in row["components"]
        if b["custom_id"].startswith("static:")
    ]


@pytest.mark.anyio
async def test_build_statics_buttons_match_the_page_numbers(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    await _add_events(db_config, 7)

    first = await interact(wgm_command("event list", roles=(ADMIN_ROLE_ID,)))
    second = await interact(_admin(wgm_button(_nav(first)[1]["custom_id"])))

    assert _statics_labels(first) == [f"{n} · Build statics" for n in range(1, 6)]
    assert _statics_labels(second) == ["6 · Build statics", "7 · Build statics"]


@pytest.mark.anyio
async def test_events_stay_listed_for_an_hour_after_the_start(
    interact: Interact, wgm_command: MakeCommand, db_config: SQLAlchemyAsyncConfig
) -> None:
    now = datetime.now(UTC)
    async with db_config.get_session() as session:
        events = EventService(session=session)
        for title, ago in (("Siege", 59), ("Riftstone", 61)):
            starts_at = now - timedelta(minutes=ago)
            await events.create(
                Event(
                    guild_id=GUILD_ID,
                    title=title,
                    starts_at=starts_at,
                    closes_at=starts_at,
                    created_by="1",
                )
            )
        await session.commit()

    reply = await interact(wgm_command("event list", roles=(ADMIN_ROLE_ID,)))

    assert _content(reply).startswith("**1.** **Siege**")
    assert "\nSign-ups closed <t:" in _content(reply)
    assert "Riftstone" not in _content(reply)
    assert _statics_labels(reply) == ["1 · Build statics"]


@pytest.mark.anyio
async def test_a_page_past_the_end_shows_the_last_one(
    interact: Interact,
    wgm_button: MakeButton,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    await _add_events(db_config, 7)

    late = await interact(wgm_button("eventlist:9"))
    broken = await interact(wgm_button("eventlist:nope"))

    assert _content(late).startswith("**Page 2 of 2**")
    assert _content(broken).startswith("**Page 1 of 2**")


@pytest.mark.anyio
async def test_pressing_after_every_event_is_gone(
    interact: Interact, wgm_button: MakeButton
) -> None:
    reply = await interact(wgm_button("eventlist:1"))

    assert _content(reply) == "No upcoming events."
    assert reply["data"]["components"] == []


@pytest.mark.anyio
async def test_a_page_always_fits_in_one_message(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    # Long titles and 40 reasons each: far more than a message holds.
    await _add_events(db_config, 12, title="W" * 100, absent=40)

    first = await interact(wgm_command("event list", **ADMIN))
    second = await interact(_admin(wgm_button("eventlist:1")))

    assert len(_content(first)) <= MESSAGE_LIMIT
    assert len(_content(second)) <= MESSAGE_LIMIT
    assert "Not attending: Member00 (Working the night shift" in _content(first)
    assert "…" in _content(first)


def test_fit_shortens_at_a_comma() -> None:
    assert fit("a, b, c", 10) == "a, b, c"
    assert fit("Not attending: Kael, Nyx, Vex", 25) == "Not attending: Kael…"
