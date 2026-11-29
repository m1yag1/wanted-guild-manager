"""Answering from a reminder DM: the same buttons, with no server in the press."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.fixtures.app import Interact
from tests.fixtures.discord import (
    ADMIN_ROLE_ID,
    DM_CHANNEL,
    GUILD_ID,
    MakeButton,
    MakeCommand,
    MakeForm,
    post_buttons,
    post_words,
)
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.models import Event
from wgm.domain.events.dms import dm_components
from wgm.domain.events.roster import post_text

ADMIN = {"roles": (ADMIN_ROLE_ID,)}
EVENT = {"title": "Siege night", "type": "Siege", "date": "2099-12-05", "time": "20:00"}
USER = "53908232506183680"
DM = "8880001"
"""The reminder DM's message ID."""


@pytest.fixture(autouse=True)
def api(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [{"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"}],
    )
    discord_api.responses[f"GET /guilds/{GUILD_ID}/members/{USER}"] = (
        200,
        {"user": {"id": USER, "username": "kael"}, "nick": "Kael", "roles": []},
    )
    return discord_api


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


def _edits(api: FakeDiscordApi, channel: str) -> list[str]:
    return [
        post_words(r.body)
        for r in api.requests
        if r.method == "PATCH" and r.path.startswith(f"/channels/{channel}/")
    ]


async def _create(
    interact: Interact, wgm_command: MakeCommand, api: FakeDiscordApi
) -> str:
    await interact(wgm_command("event create", **ADMIN, **EVENT))
    post = [r for r in api.requests if r.method == "POST"][-1].body
    return str(post_buttons(post)[0]["custom_id"].split(":")[1])


def _post_channel(api: FakeDiscordApi) -> str:
    """The channel the event was posted in: /channels/<id>/messages."""
    return next(r for r in api.requests if r.method == "POST").path.split("/")[2]


@pytest.mark.anyio
async def test_tentative_from_a_dm_redraws_the_dm_and_the_post(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)

    reply = await interact(
        wgm_button(f"signup:{event_id}:tentative", message_id=DM, in_dm=True)
    )

    assert reply["type"] == 7
    words = post_words(reply["data"])
    assert words.startswith("## 🦈 [Siege] Siege night\n<t:")
    assert "You're down as **Tentative**. Press another button" in words
    assert "Sign-ups close <t:" in words
    labels = [b["label"] for b in post_buttons(reply["data"])]
    assert labels == [
        "Healer",
        "Tank",
        "DPS",
        "Tentative",
        "Not attending",
        "Open the post",
    ]
    link = post_buttons(reply["data"])[-1]
    assert link["url"].startswith(f"https://discord.com/channels/{GUILD_ID}/")
    assert "**Tentative (1)**: Kael" in _edits(api, _post_channel(api))[-1]


@pytest.mark.anyio
async def test_a_role_from_a_dm_asks_for_a_class_and_updates_the_dm(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)

    prompt = await interact(
        wgm_button(f"signup:{event_id}:dps", message_id=DM, in_dm=True)
    )
    dropdown = prompt["data"]["components"][0]["components"][0]
    picked = await interact(
        wgm_button(dropdown["custom_id"], values=["Seeker"], message_id="1", in_dm=True)
    )

    assert _content(prompt).startswith("You're down as **DPS** for **Siege night**")
    dm = next(
        r for r in api.requests if r.path == f"/channels/{DM_CHANNEL}/messages/{DM}"
    )
    assert "You're down as **Attending · DPS**" in post_words(dm.body)
    assert "🗡️ **DPS (1)**\nKael" in _edits(api, _post_channel(api))[0]
    assert _content(picked) == "You're down as **DPS** (Seeker) for **Siege night**."


@pytest.mark.anyio
async def test_not_attending_from_a_dm_takes_a_reason(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    wgm_form: MakeForm,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)

    form = await interact(
        wgm_button(f"signup:{event_id}:not_attending", message_id=DM, in_dm=True)
    )
    reply = await interact(wgm_form(f"reason:{event_id}", in_dm=True))

    assert form["type"] == 9
    assert reply["type"] == 7
    assert "You're down as **Not attending**" in post_words(reply["data"])
    assert "Not attending (1)" in _edits(api, _post_channel(api))[-1]


@pytest.mark.anyio
async def test_a_dm_press_from_someone_who_left_the_server(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    api.responses[f"GET /guilds/{GUILD_ID}/members/{USER}"] = (404, {"code": 10007})

    reply = await interact(wgm_button(f"signup:{event_id}:tank", in_dm=True))

    assert _content(reply) == "You're no longer in the server **Siege night** is in."


@pytest.mark.anyio
async def test_a_press_with_no_one_behind_it(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    payload = json.loads(wgm_button(f"signup:{event_id}:tank", in_dm=True))
    payload.pop("user")

    reply = await interact(json.dumps(payload).encode())

    assert _content(reply) == "That button isn't one of ours."


@pytest.mark.anyio
async def test_the_answer_is_kept_when_the_dm_cannot_be_redrawn(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    api.responses[f"PATCH /channels/{DM_CHANNEL}/messages/{DM}"] = (
        404,
        {"code": 10008},
    )
    no_message = json.loads(wgm_button(f"signup:{event_id}:healer", in_dm=True))
    no_message.pop("message")

    failed = await interact(
        wgm_button(f"signup:{event_id}:tank", message_id=DM, in_dm=True)
    )
    skipped = await interact(json.dumps(no_message).encode())

    assert _content(failed).startswith("You're down as **Tank**")
    assert _content(skipped).startswith("You're down as **Healer**")
    assert "💚 **Healers (1)**\nKael" in _edits(api, _post_channel(api))[-1]


@pytest.mark.anyio
async def test_a_reason_from_someone_who_left_the_server(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_form: MakeForm,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    api.responses[f"GET /guilds/{GUILD_ID}/members/{USER}"] = (404, {"code": 10007})

    reply = await interact(wgm_form(f"reason:{event_id}", in_dm=True))

    assert _content(reply) == "You're no longer in the server **Siege night** is in."


def test_a_dm_before_answering_says_so() -> None:
    event = Event(
        guild_id=GUILD_ID,
        title="Siege night",
        starts_at=datetime(2099, 12, 6, 1, tzinfo=UTC),
        created_by=USER,
    )

    words = post_text(dm_components(event, datetime(2099, 12, 1, tzinfo=UTC), None))

    assert "You haven't answered yet." in words
