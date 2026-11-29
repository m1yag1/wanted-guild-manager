"""`/wgm feedback send`: a form with the type's hint, saved and numbered."""

import json
from typing import Any

import pytest
from sqlalchemy import select

from tests.fixtures.app import Interact
from tests.fixtures.discord import GUILD_ID, MakeCommand, MakeForm
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.config import database_config
from wgm.db.models import Feedback
from wgm.lib.settings import Settings

SENDER = "53908232506183680"


@pytest.fixture(autouse=True)
def roles(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (200, [])
    return discord_api


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


def _box(form: dict[str, Any]) -> dict[str, Any]:
    box: dict[str, Any] = form["data"]["components"][0]["components"][0]
    return box


async def _saved(settings: Settings) -> list[Feedback]:
    async with database_config(settings.database_url).get_session() as session:
        found = await session.scalars(select(Feedback).order_by(Feedback.number))
        return list(found)


@pytest.mark.anyio
async def test_send_opens_a_form_with_the_hint_then_saves_it(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_form: MakeForm,
    settings: Settings,
) -> None:
    form = await interact(wgm_command("feedback send", type="WGM-BUG"))
    thanks = await interact(
        wgm_form(form["data"]["custom_id"], reason="  The DM was blank. ", field="text")
    )

    assert form["type"] == 9
    assert form["data"]["title"] == "Feedback: wgm-bug"
    assert _box(form)["label"] == "Your feedback"
    assert _box(form)["placeholder"].startswith("What did you do")
    assert _box(form)["max_length"] == 1000
    assert _content(thanks) == (
        "Thanks! Your **wgm-bug** feedback is #1. Admins can see it's from you."
    )
    [saved] = await _saved(settings)
    assert (saved.number, saved.text, saved.author_id, saved.author_name) == (
        1,
        "The DM was blank.",
        SENDER,
        "Kael",
    )
    assert saved.feedback_type is not None
    assert saved.feedback_type.name == "wgm-bug"
    assert not saved.anonymous


@pytest.mark.anyio
async def test_anonymous_feedback_stores_no_sender(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_form: MakeForm,
    settings: Settings,
) -> None:
    first = await interact(wgm_command("feedback send", type="Guild"))
    await interact(wgm_form(first["data"]["custom_id"], field="text"))
    form = await interact(wgm_command("feedback send", type="guild", anonymous=True))
    thanks = await interact(wgm_form(form["data"]["custom_id"], field="text"))

    assert _box(form)["label"] == "Your feedback, sent anonymously"
    assert _content(thanks) == (
        "Thanks! Your **Guild** feedback is #2. "
        "It's anonymous: no one can see who sent it."
    )
    saved = await _saved(settings)
    assert [(f.number, f.author_id, f.author_name) for f in saved] == [
        (1, SENDER, "Kael"),
        (2, None, None),
    ]
    assert saved[1].anonymous


@pytest.mark.anyio
async def test_types_without_a_hint_and_unknown_types(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    admin = {"permissions": str(1 << 5)}  # Manage Server
    await interact(
        wgm_command("feedback types", action="hint", name="Guild", hint="-", **admin)
    )

    form = await interact(wgm_command("feedback send", type="Guild"))
    unknown = await interact(wgm_command("feedback send", type="Raids"))

    assert "placeholder" not in _box(form)
    assert _content(unknown) == "Pick a feedback type from the list as you type."


@pytest.mark.anyio
async def test_blank_feedback_is_refused(
    interact: Interact, wgm_command: MakeCommand, wgm_form: MakeForm
) -> None:
    form = await interact(wgm_command("feedback send", type="Guild"))

    reply = await interact(
        wgm_form(form["data"]["custom_id"], reason="   ", field="text")
    )

    assert _content(reply) == "Write 1 to 1000 characters of feedback."


@pytest.mark.anyio
@pytest.mark.parametrize(
    "custom_id",
    [
        "feedback:send:not-an-id:n",
        "feedback:send:00000000-0000-0000-0000-000000000000:n",
        "feedback:send:{id}:x",
        "feedback:other",
        "feedback:send:{id}:n:extra",
    ],
)
async def test_forms_that_are_not_ours(
    interact: Interact, wgm_command: MakeCommand, wgm_form: MakeForm, custom_id: str
) -> None:
    form = await interact(wgm_command("feedback send", type="Guild"))
    kind_id = form["data"]["custom_id"].split(":")[2]

    reply = await interact(wgm_form(custom_id.format(id=kind_id), field="text"))

    assert _content(reply) == "That form isn't one of ours."


@pytest.mark.anyio
async def test_a_form_from_another_server_or_a_dm(
    interact: Interact, wgm_command: MakeCommand, wgm_form: MakeForm
) -> None:
    form = await interact(wgm_command("feedback send", type="Guild"))
    elsewhere = json.loads(wgm_form(form["data"]["custom_id"], field="text"))
    elsewhere["guild_id"] = "999"

    other = await interact(json.dumps(elsewhere).encode())
    dm = await interact(wgm_form(form["data"]["custom_id"], field="text", in_dm=True))

    assert _content(other) == "That form isn't one of ours."
    assert _content(dm) == "That form isn't one of ours."


@pytest.mark.anyio
async def test_send_needs_a_server(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    reply = await interact(wgm_command("feedback send", type="Guild", in_server=False))

    assert _content(reply) == "Run this in a server."
