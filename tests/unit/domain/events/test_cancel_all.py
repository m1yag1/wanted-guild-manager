"""`/wgm event cancel-all`: confirm first, then cancel like /wgm event cancel."""

import json
from typing import Any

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

ADMIN = {"roles": (ADMIN_ROLE_ID,)}
WHEN = {"date": "2099-12-05", "time": "20:00"}


@pytest.fixture(autouse=True)
def roles(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [{"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"}],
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


async def _create(
    interact: Interact, wgm_command: MakeCommand, title: str, kind: str
) -> None:
    await interact(wgm_command("event create", title=title, type=kind, **WHEN, **ADMIN))


def _edits(api: FakeDiscordApi) -> list[dict[str, Any]]:
    """The event posts the app edited."""
    return [
        r.body
        for r in api.requests
        if r.method == "PATCH" and r.path.startswith("/channels")
    ]


def _final_word(api: FakeDiscordApi) -> str:
    """What the private reply says once every post has been edited."""
    edits = [
        str(r.body["content"])
        for r in api.requests
        if r.method == "PATCH" and "@original" in r.path
    ]
    return next(e for e in reversed(edits) if e.startswith("Cancelled"))


@pytest.mark.anyio
async def test_asks_first_then_cancels_every_upcoming_event(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    roles: FakeDiscordApi,
) -> None:
    await _create(interact, wgm_command, "Rift run", "Riftstone")
    await _create(interact, wgm_command, "Siege night", "Siege")

    asked = await interact(wgm_command("event cancel-all", **ADMIN))
    before = _edits(roles)
    go = _buttons(asked)[0]
    done = await interact(_as_admin(wgm_button(go["custom_id"])))
    listed = await interact(wgm_command("event list"))

    assert asked["data"]["flags"] == 64
    assert _content(asked).startswith(
        "This cancels 2 upcoming events:\n• **Rift run** · <t:"
    )
    assert "Their posts stay up, marked Cancelled" in _content(asked)
    assert go["label"] == "Cancel 2 events"
    assert go["style"] == 4
    assert before == []  # nothing happens until the button is pressed
    assert done["type"] == 7
    assert _content(done) == "Cancelled 2 upcoming events. Updating their posts…"
    assert done["data"]["components"] == []
    assert _final_word(roles) == "Cancelled 2 upcoming events. Their posts say so."
    assert len(_edits(roles)) == 2
    assert all("Cancelled" in post_words(edit) for edit in _edits(roles))
    assert all(post_buttons(edit) == [] for edit in _edits(roles))
    assert _content(listed) == "No upcoming events."


@pytest.mark.anyio
async def test_a_type_limits_what_is_cancelled_and_is_suggested(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
) -> None:
    await _create(interact, wgm_command, "Rift run", "Riftstone")
    await _create(interact, wgm_command, "Siege night", "Siege")
    typing = json.loads(wgm_command("event cancel-all", type="si", **ADMIN))
    typing["type"] = 4
    typing["data"]["options"][0]["options"][0]["options"][0]["focused"] = True

    suggested = await interact(json.dumps(typing).encode())
    asked = await interact(wgm_command("event cancel-all", type="siege", **ADMIN))
    done = await interact(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))
    listed = await interact(wgm_command("event list"))

    assert suggested["data"]["choices"] == [{"name": "Siege", "value": "Siege"}]
    assert _content(asked).startswith(
        "This cancels 1 upcoming event of type **siege**:"
    )
    assert _buttons(asked)[0]["label"] == "Cancel 1 event"
    assert _content(done).startswith("Cancelled 1 upcoming event.")
    assert "Rift run" in _content(listed)
    assert "Siege night" not in _content(listed)


@pytest.mark.anyio
async def test_keep_them_and_nothing_to_cancel(
    interact: Interact, wgm_command: MakeCommand, wgm_button: MakeButton
) -> None:
    none = await interact(wgm_command("event cancel-all", **ADMIN))
    none_of_type = await interact(
        wgm_command("event cancel-all", type="Siege", **ADMIN)
    )
    await _create(interact, wgm_command, "Rift run", "Riftstone")
    asked = await interact(wgm_command("event cancel-all", **ADMIN))
    kept = await interact(_as_admin(wgm_button(_buttons(asked)[1]["custom_id"])))
    still = await interact(wgm_command("event list"))
    await interact(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))
    again = await interact(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))

    assert _content(none) == "There are no upcoming events to cancel."
    assert (
        _content(none_of_type)
        == "There are no upcoming events of type **Siege** to cancel."
    )
    assert _content(kept) == "Nothing was cancelled."
    assert "Rift run" in _content(still)
    assert _content(again).startswith("Nothing left to cancel")


@pytest.mark.anyio
async def test_only_admins_can_cancel_all(
    interact: Interact, wgm_command: MakeCommand, wgm_button: MakeButton
) -> None:
    await _create(interact, wgm_command, "Rift run", "Riftstone")

    typed = await interact(wgm_command("event cancel-all"))
    pressed = await interact(wgm_button("cancelall:go:*"))
    still = await interact(wgm_command("event list"))

    assert _content(typed).startswith("You need the wgm-admin role")
    assert _content(pressed).startswith("You need the wgm-admin role")
    assert "Rift run" in _content(still)


@pytest.mark.anyio
async def test_long_lists_are_shortened(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    for n in range(17):
        await _create(interact, wgm_command, f"Run {n}", "Riftstone")

    asked = await interact(wgm_command("event cancel-all", **ADMIN))

    assert _content(asked).count("• **Run") == 15
    assert "…and 2 more" in _content(asked)


@pytest.mark.anyio
async def test_posts_are_edited_slowly_enough_and_failures_are_counted(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    roles: FakeDiscordApi,
) -> None:
    for title in ("One", "Two", "Three"):
        await _create(interact, wgm_command, title, "Riftstone")
    posts = [
        r.path
        for r in roles.requests
        if r.method == "POST" and r.path.endswith("/messages")
    ]
    channel = posts[0].split("/")[2]
    edit = f"PATCH /channels/{channel}/messages/5550001"  # the fake gives one ID
    roles.responses[edit] = [
        (429, {"retry_after": 0}),  # Discord says wait: try again
        (200, {}),
        (404, {"message": "Unknown Message"}),
        (404, {"message": "Unknown Message"}),
    ]
    asked = await interact(wgm_command("event cancel-all", **ADMIN))

    await interact(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))

    assert len(_edits(roles)) == 4  # one retried after the rate limit
    assert _final_word(roles) == (
        "Cancelled 3 upcoming events.\n"
        f"I couldn't update 2 of the posts in <#{channel}>. They may have been deleted."
    )


@pytest.mark.anyio
async def test_posts_are_still_edited_if_the_final_note_fails(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    roles: FakeDiscordApi,
) -> None:
    await _create(interact, wgm_command, "Rift run", "Riftstone")
    asked = await interact(wgm_command("event cancel-all", **ADMIN))
    press = json.loads(_as_admin(wgm_button(_buttons(asked)[0]["custom_id"])))
    note = (
        f"PATCH /webhooks/{press['application_id']}/{press['token']}/messages/@original"
    )
    roles.responses[note] = (404, {"message": "Unknown Webhook"})

    done = await interact(json.dumps(press).encode())

    assert _content(done).startswith("Cancelled 1 upcoming event.")
    assert len(_edits(roles)) == 1
