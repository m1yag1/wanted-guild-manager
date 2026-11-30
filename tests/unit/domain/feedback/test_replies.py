"""`/wgm feedback reply`: admins answer, senders get a DM and see it listed."""

import json
from typing import Any

import pytest

from tests.fixtures.app import Interact
from tests.fixtures.discord import GUILD_ID, MakeCommand, MakeForm, post_words
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.config import database_config
from wgm.domain.feedback.services import FeedbackServices, Sender
from wgm.lib.settings import Settings

ME = "53908232506183680"
ADMIN = {"permissions": str(1 << 5)}  # Manage Server
VEX = Sender("300", "Vex")
OPEN_DM = "POST /users/@me/channels"


@pytest.fixture(autouse=True)
def api(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (200, [])
    discord_api.responses[OPEN_DM] = (200, {"id": "d300"})
    return discord_api


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


def _as_admin(body: bytes) -> bytes:
    payload = json.loads(body)
    payload["member"]["permissions"] = ADMIN["permissions"]
    return json.dumps(payload).encode()


async def _send(settings: Settings, words: str, sender: Sender | None) -> None:
    async with database_config(settings.database_url).get_session() as session:
        group = FeedbackServices(session)
        kind = await group.types.find(GUILD_ID, "wgm-bug")
        assert kind is not None
        await group.feedback.send(GUILD_ID, kind, words, sender)
        await session.commit()


async def _reply(
    interact: Interact, wgm_command: MakeCommand, wgm_form: MakeForm, words: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    form = await interact(wgm_command("feedback reply", number=1, **ADMIN))
    done = await interact(
        _as_admin(wgm_form(form["data"]["custom_id"], reason=words, field="text"))
    )
    return form, done


@pytest.mark.anyio
async def test_a_reply_is_dmed_and_listed(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_form: MakeForm,
    api: FakeDiscordApi,
    settings: Settings,
) -> None:
    await _send(settings, "The DM was blank " + "y" * 400, VEX)

    form, done = await _reply(interact, wgm_command, wgm_form, "Fixed, thanks!")
    await _reply(interact, wgm_command, wgm_form, "Deployed now.")
    listed = await interact(wgm_command("feedback list", **ADMIN))

    assert form["type"] == 9
    assert form["data"]["title"] == "Reply to #1 (wgm-bug)"
    box = form["data"]["components"][0]["components"][0]
    assert box["label"] == "Your reply, DMed to Vex"
    assert _content(done) == "Replied to #1. Vex got it as a DM."
    opened = [r.body for r in api.requests if r.path == "/users/@me/channels"]
    assert opened == [{"recipient_id": "300"}, {"recipient_id": "300"}]
    dm = next(r for r in api.requests if r.path == "/channels/d300/messages")
    words = post_words(dm.body)
    assert words.startswith(
        "**Kael** replied to your **wgm-bug** feedback #1:\nFixed, thanks!"
    )
    assert "-# You wrote:\n> The DM was blank " in words
    assert words.endswith("…")
    assert "↳ **Kael** (+1 earlier): Deployed now." in _content(listed)


@pytest.mark.anyio
async def test_the_sender_sees_replies_in_their_own_list(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_form: MakeForm,
    settings: Settings,
) -> None:
    await _send(settings, "Mine", Sender(ME, "Kael"))

    await _reply(interact, wgm_command, wgm_form, "Got it")
    mine = await interact(wgm_command("feedback list"))

    assert "↳ **Kael**: Got it" in _content(mine)


@pytest.mark.anyio
async def test_anonymous_feedback_gets_no_dm(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_form: MakeForm,
    api: FakeDiscordApi,
    settings: Settings,
) -> None:
    await _send(settings, "Secret", None)

    form, done = await _reply(interact, wgm_command, wgm_form, "Noted")

    assert form["data"]["components"][0]["components"][0]["label"] == "Your reply"
    assert _content(done) == (
        "Replied to #1. It's anonymous, so it only shows in admins' lists."
    )
    assert not any(r.path == "/users/@me/channels" for r in api.requests)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("answer", "note"),
    [
        (
            (403, {"message": "Cannot send messages to this user", "code": 50007}),
            "Vex's privacy settings block DMs, so they'll see it in "
            "`/wgm feedback list`.",
        ),
        (
            (500, {"message": "down"}),
            "I couldn't DM Vex; they'll see it in `/wgm feedback list`.",
        ),
    ],
)
async def test_the_reply_is_kept_when_the_dm_fails(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_form: MakeForm,
    api: FakeDiscordApi,
    settings: Settings,
    answer: tuple[int, dict[str, Any]],
    note: str,
) -> None:
    await _send(settings, "Hello", VEX)
    api.responses["POST /channels/d300/messages"] = answer

    _, done = await _reply(interact, wgm_command, wgm_form, "Hi")
    listed = await interact(wgm_command("feedback list", **ADMIN))

    assert _content(done) == f"Replied to #1. {note}"
    assert "↳ **Kael**: Hi" in _content(listed)


@pytest.mark.anyio
async def test_reply_problems(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_form: MakeForm,
    settings: Settings,
) -> None:
    await _send(settings, "Hello", VEX)
    form = await interact(wgm_command("feedback reply", number=1, **ADMIN))
    custom_id = form["data"]["custom_id"]

    missing = await interact(wgm_command("feedback reply", number=7, **ADMIN))
    member = await interact(wgm_command("feedback reply", number=1))
    member_form = await interact(wgm_form(custom_id, field="text"))
    blank = await interact(_as_admin(wgm_form(custom_id, reason="  ", field="text")))
    bad = await interact(_as_admin(wgm_form("feedback:reply:nope", field="text")))
    gone = await interact(
        _as_admin(
            wgm_form(
                "feedback:reply:00000000-0000-0000-0000-000000000000", field="text"
            )
        )
    )
    elsewhere = json.loads(_as_admin(wgm_form(custom_id, field="text")))
    elsewhere["guild_id"] = "999"
    other = await interact(json.dumps(elsewhere).encode())

    assert _content(missing) == "There's no feedback #7."
    assert _content(member).startswith("You need the wgm-admin role")
    assert _content(member_form) == "You need the wgm-admin role to reply to feedback."
    assert _content(blank) == "Write 1 to 1000 characters of reply."
    assert _content(bad) == "That form isn't one of ours."
    assert _content(gone) == "That form isn't one of ours."
    assert _content(other) == "That form isn't one of ours."
