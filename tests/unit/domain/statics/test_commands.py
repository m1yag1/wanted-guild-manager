"""`/wgm static ...`, the Build statics buttons, and one-time builder links."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import attrs
import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig

from tests.fixtures.app import Interact
from tests.fixtures.discord import (
    ADMIN_ROLE_ID,
    GUILD_ID,
    MakeButton,
    MakeCommand,
    post_buttons,
)
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.domain.events.services import EventService
from wgm.domain.statics.services import LinkError, StaticServices
from wgm.lib.settings import Settings

SITE = "https://wgm.test"
CHANNEL = "888"
APP_ID = "1310000000000000000"
POSTING = str((1 << 10) | (1 << 11) | (1 << 14) | (1 << 16))
ADMIN = {"roles": (ADMIN_ROLE_ID,)}
SIEGE = {"title": "Siege night", "type": "Siege", "date": "2099-12-05", "time": "20:00"}
GUILD_RAID = {**SIEGE, "title": "Guild raid night", "type": "Guild Raid"}


@pytest.fixture
def public_url() -> str:
    """Where the app is reached; a test can parametrize it away."""
    return SITE


@pytest.fixture
def settings(settings: Settings, public_url: str) -> Settings:
    return attrs.evolve(settings, public_url=public_url)


@pytest.fixture(autouse=True)
def api(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [
            {"id": GUILD_ID, "name": "@everyone", "permissions": POSTING},
            {"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"},
            {"id": "901", "name": "wgm-guildmate", "permissions": "0"},
        ],
    )
    discord_api.responses[f"GET /guilds/{GUILD_ID}/members/{APP_ID}"] = (
        200,
        {"roles": []},
    )
    discord_api.responses[f"GET /channels/{CHANNEL}"] = (
        200,
        {"id": CHANNEL, "name": "static-checkins", "permission_overwrites": []},
    )
    return discord_api


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


def _buttons(reply: dict[str, Any]) -> list[dict[str, Any]]:
    rows = reply["data"].get("components") or []
    return [button for row in rows for button in row["components"]]


async def _event(
    interact: Interact, wgm_command: MakeCommand, api: FakeDiscordApi, **values: str
) -> str:
    await interact(wgm_command("event create", **ADMIN, **values))
    post = [r for r in api.requests if r.method == "POST"][-1].body
    return str(post_buttons(post)[0]["custom_id"].split(":")[1])


def _typing(command: bytes, option: str) -> bytes:
    payload = json.loads(command)
    payload["type"] = 4
    for each in payload["data"]["options"][0]["options"][0]["options"]:
        each["focused"] = each["name"] == option
    return json.dumps(payload).encode()


def _token(reply: dict[str, Any]) -> str:
    url = str(_buttons(reply)[0]["url"])
    assert url.startswith(f"{SITE}/builder/#t=")
    return url.split("#t=")[1]


@pytest.mark.anyio
async def test_build_gives_a_private_one_time_link(
    interact: Interact,
    wgm_command: MakeCommand,
    api: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    event_id = await _event(interact, wgm_command, api, **SIEGE)

    reply = await interact(wgm_command("static build", event=event_id, **ADMIN))

    assert reply["data"]["flags"] == 64
    assert _content(reply).startswith("Build the statics for **Siege night**.")
    assert "works once, in the next 10 minutes" in _content(reply)
    assert "Sign-ups are still open" in _content(reply)
    assert _buttons(reply)[0]["style"] == 5
    now = datetime.now(UTC)
    async with db_config.get_session() as session:
        link = await StaticServices(session).links.redeem(_token(reply), now)
    assert str(link.event_id) == event_id
    assert link.guild_id == GUILD_ID


@pytest.mark.anyio
async def test_only_events_that_use_statics_can_be_built(
    interact: Interact, wgm_command: MakeCommand, api: FakeDiscordApi
) -> None:
    siege = await _event(interact, wgm_command, api, **SIEGE)
    guild_raid = await _event(interact, wgm_command, api, **GUILD_RAID)

    refused = await interact(wgm_command("static build", event=guild_raid, **ADMIN))
    unknown = await interact(wgm_command("static build", event="nope", **ADMIN))
    suggested = await interact(
        _typing(wgm_command("static build", event="", **ADMIN), "event")
    )
    member = await interact(wgm_command("static build", event=siege))

    assert _content(refused).startswith("Pick an upcoming event that uses statics")
    assert _content(unknown) == _content(refused)
    assert suggested["data"]["choices"] == [
        {"name": "Siege night · sign-ups open", "value": siege}
    ]
    assert _content(member).startswith("You need the wgm-admin role")


@pytest.mark.anyio
async def test_events_whose_sign_ups_closed_come_first(
    interact: Interact,
    wgm_command: MakeCommand,
    api: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    later = await _event(interact, wgm_command, api, **SIEGE)
    closed = await _event(
        interact,
        wgm_command,
        api,
        **{**SIEGE, "title": "Riftstone", "date": "2099-12-06"},
    )
    async with db_config.get_session() as session:
        events = EventService(session=session)
        event = await events.get(UUID(closed))
        event.closes_at = datetime.now(UTC) - timedelta(minutes=1)
        await events.update(event, auto_commit=True)

    suggested = await interact(
        _typing(wgm_command("static build", event="", **ADMIN), "event")
    )
    built = await interact(wgm_command("static build", event=closed, **ADMIN))

    assert [c["value"] for c in suggested["data"]["choices"]] == [closed, later]
    assert suggested["data"]["choices"][0]["name"] == "Riftstone · sign-ups closed"
    assert "still open" not in _content(built)


@pytest.mark.anyio
async def test_events_not_posted_yet_come_last(
    interact: Interact,
    wgm_command: MakeCommand,
    api: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    waiting = await _event(
        interact,
        wgm_command,
        api,
        **{**SIEGE, "title": "Boonstone", "date": "2099-12-04"},
    )
    posted = await _event(interact, wgm_command, api, **SIEGE)
    async with db_config.get_session() as session:
        events = EventService(session=session)
        event = await events.get(UUID(waiting))
        event.message_id = None
        event.post_at = datetime.now(UTC) + timedelta(days=1)
        await events.update(event, auto_commit=True)

    suggested = await interact(
        _typing(wgm_command("static build", event="", **ADMIN), "event")
    )
    built = await interact(wgm_command("static build", event=waiting, **ADMIN))

    assert suggested["data"]["choices"] == [
        {"name": "Siege night · sign-ups open", "value": posted},
        {"name": "Boonstone · not posted yet", "value": waiting},
    ]
    assert "It isn't posted yet, so nobody can sign up." in _content(built)
    assert "still open" not in _content(built)


@pytest.mark.anyio
async def test_statics_can_be_built_until_an_hour_after_the_start(
    interact: Interact,
    wgm_command: MakeCommand,
    api: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    started = await _event(interact, wgm_command, api, **SIEGE)
    too_late = await _event(
        interact, wgm_command, api, **{**SIEGE, "title": "Riftstone"}
    )
    now = datetime.now(UTC)
    async with db_config.get_session() as session:
        events = EventService(session=session)
        for event_id, ago in ((started, 59), (too_late, 61)):
            event = await events.get(UUID(event_id))
            event.starts_at = now - timedelta(minutes=ago)
            event.closes_at = event.starts_at
            await events.update(event, auto_commit=True)

    suggested = await interact(
        _typing(wgm_command("static build", event="", **ADMIN), "event")
    )
    built = await interact(wgm_command("static build", event=started, **ADMIN))
    refused = await interact(wgm_command("static build", event=too_late, **ADMIN))

    assert suggested["data"]["choices"] == [
        {"name": "Siege night · started", "value": started}
    ]
    assert _content(built).startswith("Build the statics for **Siege night**.")
    assert _content(refused).startswith("Pick an upcoming event that uses statics")


@pytest.mark.anyio
@pytest.mark.parametrize("public_url", [""])
async def test_no_link_without_the_apps_address(
    interact: Interact, wgm_command: MakeCommand, api: FakeDiscordApi
) -> None:
    event_id = await _event(interact, wgm_command, api, **SIEGE)

    reply = await interact(wgm_command("static build", event=event_id, **ADMIN))

    assert "WGM_PUBLIC_URL" in _content(reply)
    assert not _buttons(reply)


@pytest.mark.anyio
async def test_event_list_offers_admins_build_buttons(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    siege = await _event(interact, wgm_command, api, **SIEGE)
    await _event(interact, wgm_command, api, **{**GUILD_RAID, "date": "2099-12-06"})

    admin_list = await interact(wgm_command("event list", **ADMIN))
    member_list = await interact(wgm_command("event list"))
    pressed = await interact(wgm_button(f"static:{siege}"))

    assert [b["label"] for b in _buttons(admin_list)] == ["1 · Build statics"]
    assert _buttons(admin_list)[0]["custom_id"] == f"static:{siege}"
    assert not _buttons(member_list)
    assert _content(pressed).startswith("You need the wgm-admin role")


@pytest.mark.anyio
async def test_events_with_the_same_title_get_numbered_buttons(
    interact: Interact, wgm_command: MakeCommand, api: FakeDiscordApi
) -> None:
    first = await _event(interact, wgm_command, api, **SIEGE)
    second = await _event(interact, wgm_command, api, **{**SIEGE, "date": "2099-12-12"})

    listed = await interact(wgm_command("event list", **ADMIN))

    assert "**1.** **Siege night**" in _content(listed)
    assert "**2.** **Siege night**" in _content(listed)
    assert [(b["label"], b["custom_id"]) for b in _buttons(listed)] == [
        ("1 · Build statics", f"static:{first}"),
        ("2 · Build statics", f"static:{second}"),
    ]


@pytest.mark.anyio
async def test_build_buttons_give_admins_a_link(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    siege = await _event(interact, wgm_command, api, **SIEGE)
    body = json.loads(wgm_button(f"static:{siege}"))
    body["member"]["roles"] = [ADMIN_ROLE_ID]
    bad = json.loads(wgm_button("static:nope"))
    bad["member"]["roles"] = [ADMIN_ROLE_ID]

    pressed = await interact(json.dumps(body).encode())
    broken = await interact(json.dumps(bad).encode())

    assert _content(pressed).startswith("Build the statics for **Siege night**.")
    assert _token(pressed)
    assert _content(broken).startswith("Pick an upcoming event")


@pytest.mark.anyio
async def test_links_work_once_and_expire(
    interact: Interact,
    wgm_command: MakeCommand,
    api: FakeDiscordApi,
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    event_id = await _event(interact, wgm_command, api, **SIEGE)
    first = _token(await interact(wgm_command("static build", event=event_id, **ADMIN)))
    second = _token(
        await interact(wgm_command("static build", event=event_id, **ADMIN))
    )
    now = datetime.now(UTC)

    async with db_config.get_session() as session:
        links = StaticServices(session).links
        await links.redeem(first, now)
        with pytest.raises(LinkError, match="isn't valid"):
            await links.redeem(first, now)
        with pytest.raises(LinkError, match="isn't valid"):
            await links.redeem("made-up", now)
        with pytest.raises(LinkError, match="expired"):
            await links.redeem(second, now + timedelta(minutes=11))
        stored = await links.list()

    assert first != second
    assert all(first not in link.token_hash for link in stored)  # only hashes kept


@pytest.mark.anyio
async def test_static_channel_is_checked_saved_and_shown_by_setup(
    interact: Interact, wgm_command: MakeCommand, api: FakeDiscordApi
) -> None:
    before = await interact(wgm_command("setup", **ADMIN))
    saved = await interact(wgm_command("static channel", channel=CHANNEL, **ADMIN))
    after = await interact(wgm_command("setup", **ADMIN))
    api.responses[f"GET /channels/{CHANNEL}"] = (403, {"message": "Missing Access"})
    refused = await interact(wgm_command("static channel", channel=CHANNEL, **ADMIN))
    member = await interact(wgm_command("static channel", channel=CHANNEL))

    assert "Next, choose where statics are published" in _content(before)
    assert _content(saved).startswith(f"Published statics will go in <#{CHANNEL}>.")
    assert "Next, choose where statics are published" not in _content(after)
    assert _content(refused).startswith(f"I didn't save <#{CHANNEL}>")
    assert _content(member).startswith("You need the wgm-admin role")
