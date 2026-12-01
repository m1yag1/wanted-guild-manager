"""`/wgm event seed`: test events, only in dev mode."""

import re
from typing import Any

import pytest
from attrs import evolve

from tests.fixtures.app import Interact
from tests.fixtures.discord import (
    ADMIN_ROLE_ID,
    GUILD_ID,
    MakeButton,
    MakeCommand,
    post_buttons,
    post_words,
)
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.lib.settings import Settings

ADMIN = {"roles": (ADMIN_ROLE_ID,)}
APP_ID = "1310000000000000000"


@pytest.fixture
def settings(settings: Settings) -> Settings:
    """Staging-style settings, with dev mode on."""
    return evolve(settings, dev_mode=True)


@pytest.fixture(autouse=True)
def roles(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [{"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"}],
    )
    return discord_api


def _post(api: FakeDiscordApi) -> dict[str, Any]:
    body: dict[str, Any] = [r for r in api.requests if r.method == "POST"][-1].body
    return body


def _post_edits(api: FakeDiscordApi) -> list[Any]:
    return [
        r.body
        for r in api.requests
        if r.method == "PATCH" and r.path.startswith("/channels/")
    ]


def _disabled(post: dict[str, Any]) -> list[bool]:
    return [b["disabled"] for b in post_buttons(post)]


@pytest.mark.anyio
async def test_seed_posts_each_preset(
    interact: Interact, wgm_command: MakeCommand, roles: FakeDiscordApi
) -> None:
    posts = {}
    for preset in ("closes-soon", "closed", "busy", "old-style"):
        reply = await interact(wgm_command("event seed", preset=preset, **ADMIN))
        assert reply["data"]["content"].startswith("Posted **")
        posts[preset] = _post(roles)
    listed = await interact(wgm_command("event list"))

    assert "🔒 Sign-ups close <t:" in post_words(posts["closes-soon"])
    assert not any(_disabled(posts["closes-soon"]))
    assert "🔒 Sign-ups closed <t:" in post_words(posts["closed"])
    assert all(_disabled(posts["closed"]))
    assert (
        "🗡️ **DPS (4)**\nLyra (Mobilist), Thorn (Predator), Sable (Infiltrator), "
        "Orin (Liberator)" in post_words(posts["busy"])
    )
    assert "**Not attending (2)**: Vex, Nyx" in post_words(posts["busy"])
    assert re.search(
        r"## 🦈 \[Test\] Old style · Kael \d\d:\d\d\n-# Shark fact: ",
        post_words(posts["old-style"]),
    )
    assert re.search(
        r"## 🦈 \[Test\] Busy roster · Kael \d\d:\d\d\nWe're fighting the Krakens",
        post_words(posts["busy"]),
    )
    assert "Attending 8 · Tentative 2 · Not attending 2" in listed["data"]["content"]


@pytest.mark.anyio
async def test_members_can_press_buttons_on_a_busy_test_event(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    roles: FakeDiscordApi,
) -> None:
    await interact(wgm_command("event seed", preset="busy", **ADMIN))
    custom_id = post_buttons(_post(roles))[1]["custom_id"]  # Tank

    await interact(wgm_button(custom_id))

    assert "🛡️ **Tanks (3)**\nKael (Crusader), Brask (Guardian), Kael" in post_words(
        _post_edits(roles)[-1]
    )


@pytest.mark.anyio
async def test_seed_is_for_admins(interact: Interact, wgm_command: MakeCommand) -> None:
    reply = await interact(wgm_command("event seed", preset="busy"))

    assert reply["data"]["content"].startswith("You need the wgm-admin role")


@pytest.mark.anyio
async def test_config_and_help_show_dev_mode_commands(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    shown = await interact(wgm_command("config show", **ADMIN))
    helped = await interact(wgm_command("help", **ADMIN))

    assert (
        "Plugins: event, static, feedback\n`/wgm event settings`"
        in shown["data"]["content"]
    )
    assert "`/wgm event seed`: Post a test event" in helped["data"]["content"]


@pytest.mark.anyio
async def test_a_closed_test_event_stays_locked_when_edited_or_reopens_when_moved(
    interact: Interact, wgm_command: MakeCommand, roles: FakeDiscordApi
) -> None:
    await interact(wgm_command("event seed", preset="closed", **ADMIN))
    post = _post(roles)
    event_id = post_buttons(post)[0]["custom_id"].split(":")[1]

    await interact(wgm_command("event edit", event=event_id, title="Renamed", **ADMIN))
    renamed = _post_edits(roles)[-1]
    await interact(
        wgm_command("event edit", event=event_id, date="2099-12-05", **ADMIN)
    )
    moved = _post_edits(roles)[-1]

    assert "🔒 Sign-ups closed <t:" in post_words(renamed)
    assert all(_disabled(renamed))
    assert "🔒 Sign-ups close <t:" in post_words(moved)
    assert not any(_disabled(moved))


@pytest.mark.anyio
async def test_posts_soon_waits_two_minutes_whatever_the_post_hours(
    interact: Interact, wgm_command: MakeCommand, roles: FakeDiscordApi
) -> None:
    channel = "1290000000000000001"
    posting = str((1 << 10) | (1 << 11) | (1 << 14) | (1 << 16))
    roles.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [
            {"id": GUILD_ID, "name": "@everyone", "permissions": posting},
            {"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"},
        ],
    )
    roles.responses[f"GET /guilds/{GUILD_ID}/members/{APP_ID}"] = (200, {"roles": []})
    roles.responses[f"GET /channels/{channel}"] = (
        200,
        {"id": channel, "name": "sign-up", "permission_overwrites": []},
    )

    reply = await interact(wgm_command("event seed", preset="posts-soon", **ADMIN))
    listed = await interact(wgm_command("event list"))

    assert re.match(
        rf"Saved \*\*Posts soon · Kael \d\d:\d\d\*\*\. I'll post it in <#{channel}> ",
        reply["data"]["content"],
    )
    assert "Posts <t:" in listed["data"]["content"]
    assert [r for r in roles.requests if r.method == "POST"] == []
