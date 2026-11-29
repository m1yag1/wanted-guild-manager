"""`/wgm event remind`: DM guildmates who haven't answered, once per event."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest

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
from wgm.db.config import database_config
from wgm.domain.events.services import EventService
from wgm.lib.settings import Settings

ADMIN = {"roles": (ADMIN_ROLE_ID,)}
EVENT = {"title": "Siege night", "type": "Siege", "date": "2099-12-05", "time": "20:00"}
GUILDMATE_ROLE_ID = "901"
KAEL, MASON, VEX = "53908232506183680", "200", "300"
MEMBERS = f"GET /guilds/{GUILD_ID}/members?limit=1000&after=0"
OPEN_DM = "POST /users/@me/channels"


def _member(
    user_id: str,
    name: str,
    *,
    roles: tuple[str, ...] = (GUILDMATE_ROLE_ID,),
    **user: Any,
) -> dict[str, Any]:
    return {
        "user": {"id": user_id, "username": name.lower(), **user},
        "nick": None,
        "roles": list(roles),
    }


@pytest.fixture(autouse=True)
def api(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [
            {"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"},
            {"id": GUILDMATE_ROLE_ID, "name": "wgm-guildmate", "permissions": "0"},
        ],
    )
    discord_api.responses[MEMBERS] = (
        200,
        [
            _member(KAEL, "Kael"),
            _member(MASON, "Mason", global_name="Mase"),
            _member(VEX, "Vex"),
            _member("400", "Helper", bot=True),
            _member("500", "Visitor", roles=()),
        ],
    )
    discord_api.responses[OPEN_DM] = [(200, {"id": "d200"}), (200, {"id": "d300"})]
    discord_api.responses["POST /channels/d300/messages"] = (
        403,
        {"message": "Cannot send messages to this user", "code": 50007},
    )
    return discord_api


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


def _buttons(reply: dict[str, Any]) -> list[dict[str, Any]]:
    rows = reply["data"].get("components") or []
    return [b for row in rows for b in row["components"]]


def _as_admin(body: bytes) -> bytes:
    payload = json.loads(body)
    payload["member"]["roles"] = [ADMIN_ROLE_ID]
    return json.dumps(payload).encode()


def _report(api: FakeDiscordApi) -> str:
    """What the private reply says once every DM has gone out."""
    edits = [
        str(r.body["content"])
        for r in api.requests
        if r.method == "PATCH" and "@original" in r.path
    ]
    return edits[-1]


def _dms(api: FakeDiscordApi) -> list[str]:
    return [
        r.body["recipient_id"] for r in api.requests if r.path == "/users/@me/channels"
    ]


async def _create(
    interact: Interact, wgm_command: MakeCommand, api: FakeDiscordApi
) -> str:
    await interact(wgm_command("event create", **ADMIN, **EVENT))
    post = [r for r in api.requests if r.method == "POST"][-1].body
    return str(post_buttons(post)[0]["custom_id"].split(":")[1])


@pytest.mark.anyio
async def test_asks_first_then_dms_guildmates_who_have_not_answered(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    await interact(wgm_button(f"signup:{event_id}:tentative"))  # Kael answers

    asked = await interact(wgm_command("event remind", event=event_id, **ADMIN))
    sent = await interact(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))

    assert _content(asked).startswith(
        "DM 2 members with wgm-guildmate who haven't answered **Siege night**?"
    )
    assert [b["label"] for b in _buttons(asked)] == ["Send 2 DMs", "Not now"]
    assert sent["type"] == 7
    assert _content(sent) == "Sending 2 DMs for **Siege night**…"
    assert _dms(api) == [MASON, VEX]
    dm = next(r for r in api.requests if r.path == "/channels/d200/messages")
    assert "You haven't answered yet." in post_words(dm.body)
    assert [b["label"] for b in post_buttons(dm.body)][:3] == ["Healer", "Tank", "DPS"]
    assert _report(api) == (
        "Sent 1 reminder for **Siege night**.\n"
        "Couldn't DM 1 member, whose privacy settings block DMs: vex"
    )


@pytest.mark.anyio
async def test_reminders_go_out_once_per_event(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
    settings: Settings,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    asked = await interact(wgm_command("event remind", event=event_id, **ADMIN))
    go = _as_admin(wgm_button(_buttons(asked)[0]["custom_id"]))
    await interact(go)

    again = await interact(wgm_command("event remind", event=event_id, **ADMIN))
    pressed_again = await interact(go)

    assert _content(again).startswith("**Siege night** was already reminded <t:")
    assert f"by <@{KAEL}>. Reminders go out once per event." in _content(again)
    assert _content(pressed_again).startswith("**Siege night** was already reminded")
    assert len(_dms(api)) == 3  # Kael, Mason and Vex, once
    async with database_config(settings.database_url).get_session() as session:
        event = await EventService(session=session).get(UUID(event_id))
    assert event.reminded_by == KAEL


@pytest.mark.anyio
async def test_not_now_sends_nothing(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    asked = await interact(wgm_command("event remind", event=event_id, **ADMIN))

    kept = await interact(_as_admin(wgm_button(_buttons(asked)[1]["custom_id"])))
    later = await interact(wgm_command("event remind", event=event_id, **ADMIN))

    assert _content(kept) == "No reminders were sent."
    assert not _dms(api)
    assert _content(later).startswith("DM 3 members")


@pytest.mark.anyio
async def test_only_admins_remind(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)

    asked = await interact(wgm_command("event remind", event=event_id))
    pressed = await interact(wgm_button(f"remind:go:{event_id}"))

    assert _content(asked).startswith("You need the wgm-admin role")
    assert _content(pressed) == "You need the wgm-admin role to send reminders."


@pytest.mark.anyio
@pytest.mark.parametrize("custom_id", ["remind:go:not-an-id", "remind:go:{gone}"])
async def test_buttons_for_events_that_are_gone(
    interact: Interact, wgm_button: MakeButton, custom_id: str
) -> None:
    gone = "00000000-0000-0000-0000-000000000000"

    reply = await interact(_as_admin(wgm_button(custom_id.format(gone=gone))))

    assert _content(reply) == "Pick an upcoming event from the list as you type."


@pytest.mark.anyio
async def test_closed_events_and_unknown_events(
    interact: Interact,
    wgm_command: MakeCommand,
    api: FakeDiscordApi,
    settings: Settings,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    async with database_config(settings.database_url).get_session() as session:
        events = EventService(session=session)
        event = await events.get(UUID(event_id))
        event.closes_at = datetime.now(UTC) - timedelta(minutes=1)
        await events.update(event, auto_commit=True)

    closed = await interact(wgm_command("event remind", event=event_id, **ADMIN))
    unknown = await interact(wgm_command("event remind", event="nope", **ADMIN))

    assert _content(closed) == "Sign-ups for **Siege night** have closed."
    assert _content(unknown) == "Pick an upcoming event from the list as you type."


@pytest.mark.anyio
async def test_no_guildmate_role_or_no_one_left(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    asked = await interact(wgm_command("event remind", event=event_id, **ADMIN))
    api.responses[MEMBERS] = (200, [_member(KAEL, "Kael")])
    await interact(wgm_button(f"signup:{event_id}:tentative"))

    everyone = await interact(wgm_command("event remind", event=event_id, **ADMIN))
    pressed = await interact(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))
    api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [{"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"}],
    )
    no_role = await interact(wgm_command("event remind", event=event_id, **ADMIN))

    assert (
        _content(everyone)
        == "Everyone with wgm-guildmate has answered **Siege night**."
    )
    assert _content(pressed) == _content(everyone)
    assert _content(no_role).startswith(
        "There's no wgm-guildmate role yet. Run `/wgm setup` to create it"
    )
    assert not _dms(api)


@pytest.mark.anyio
async def test_many_closed_dms_and_other_errors_in_the_report(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    closed = [_member(str(1000 + n), f"M{n}") for n in range(22)]
    api.responses[MEMBERS] = (200, [*closed, _member("2000", "Oops")])
    api.responses[OPEN_DM] = [
        *([(200, {"id": "d300"})] * 22),
        (500, {"message": "down"}),
    ]
    asked = await interact(wgm_command("event remind", event=event_id, **ADMIN))

    await interact(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))

    names = ", ".join(f"m{n}" for n in range(20))
    assert _report(api) == (
        "Sent 0 reminders for **Siege night**.\n"
        "Couldn't DM 22 members, whose privacy settings block DMs: "
        f"{names} and 2 more\n"
        "Couldn't DM oops: Discord gave an error."
    )


@pytest.mark.anyio
async def test_dms_still_go_out_if_the_report_fails(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    asked = await interact(wgm_command("event remind", event=event_id, **ADMIN))
    press = json.loads(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))
    note = (
        f"PATCH /webhooks/{press['application_id']}/{press['token']}/messages/@original"
    )
    api.responses[note] = (404, {"message": "Unknown Webhook"})

    done = await interact(json.dumps(press).encode())

    assert _content(done) == "Sending 3 DMs for **Siege night**…"
    assert len(_dms(api)) == 3


@pytest.mark.anyio
async def test_a_clean_report_when_every_dm_arrives(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    api: FakeDiscordApi,
) -> None:
    event_id = await _create(interact, wgm_command, api)
    api.responses[MEMBERS] = (200, [_member(MASON, "Mason")])
    asked = await interact(wgm_command("event remind", event=event_id, **ADMIN))

    await interact(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))

    assert [b["label"] for b in _buttons(asked)][0] == "Send 1 DM"
    assert _report(api) == "Sent 1 reminder for **Siege night**."
