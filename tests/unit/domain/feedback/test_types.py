"""`/wgm feedback types`: each server's kinds of feedback, with hints."""

import json
from typing import Any

import pytest

from tests.fixtures.app import Interact
from tests.fixtures.discord import ADMIN_ROLE_ID, GUILD_ID, MakeCommand
from tests.fixtures.discord_api import FakeDiscordApi

ADMIN = {"roles": (ADMIN_ROLE_ID,)}
STARTERS = (
    "• **Guild**: What's going well, or what should change?\n"
    "• **wgm-bug**: What did you do, what did you expect, and what happened?\n"
    "• **wgm-feature**: As a ___, I want ___ so that ___."
)


@pytest.fixture(autouse=True)
def roles(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [{"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"}],
    )
    return discord_api


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


@pytest.mark.anyio
async def test_servers_start_with_the_starter_types(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    reply = await interact(wgm_command("feedback types", action="list", **ADMIN))

    assert _content(reply) == f"This server's feedback types:\n{STARTERS}"


@pytest.mark.anyio
async def test_add_remove_and_add_back(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    def types(action: str, **values: str) -> bytes:
        return wgm_command("feedback types", action=action, **values, **ADMIN)

    added = await interact(types("add", name="  Event   ideas "))
    twice = await interact(types("add", name="event ideas"))
    removed = await interact(types("remove", name="wgm-bug"))
    gone = await interact(types("remove", name="wgm-bug"))
    back = await interact(types("add", name="WGM-bug"))
    blank = await interact(types("add"))
    long = await interact(types("add", name="x" * 33))

    assert _content(added).startswith("Added **Event ideas**. Feedback types now:\n")
    assert _content(added).endswith("• **Event ideas** (no hint)")
    assert _content(twice) == "**event ideas** is already on the list."
    assert _content(removed).startswith("Removed **wgm-bug**. Its feedback keeps it.")
    assert "• **wgm-bug**" not in _content(removed)
    assert _content(gone) == "**wgm-bug** isn't on the list."
    assert "• **wgm-bug**: What did you do" in _content(back)
    assert _content(blank) == "Give the `name` of the type to add."
    assert _content(long) == "Use a name of 1 to 32 characters."


@pytest.mark.anyio
async def test_hints_change_and_clear(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    def hint(name: str, text: str | None = None) -> bytes:
        values = {"hint": text} if text is not None else {}
        return wgm_command(
            "feedback types", action="hint", name=name, **values, **ADMIN
        )

    changed = await interact(hint("guild", "  Be   kind,  be specific. "))
    cleared = await interact(hint("wgm-feature", "-"))
    missing = await interact(hint("wgm-bug"))
    unknown = await interact(hint("Nope", "Hi"))
    long = await interact(hint("Guild", "x" * 101))

    assert _content(changed).startswith(
        "Changed the hint for **Guild**. Feedback types now:\n"
        "• **Guild**: Be kind, be specific."
    )
    assert "• **wgm-feature** (no hint)" in _content(cleared)
    assert "• **wgm-bug** (no hint)" in _content(missing)
    assert _content(unknown) == "**Nope** isn't on the list."
    assert _content(long) == "Keep the hint to 100 characters."


@pytest.mark.anyio
async def test_only_admins_manage_types(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    reply = await interact(wgm_command("feedback types", action="list"))

    assert _content(reply).startswith("You need the wgm-admin role")


@pytest.mark.anyio
async def test_type_names_are_suggested(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    typing = json.loads(
        wgm_command("feedback types", action="hint", name="WGM", **ADMIN)
    )
    typing["type"] = 4
    typing["data"]["options"][0]["options"][0]["options"][1]["focused"] = True

    suggested = await interact(json.dumps(typing).encode())

    assert [c["value"] for c in suggested["data"]["choices"]] == [
        "wgm-bug",
        "wgm-feature",
    ]


@pytest.mark.anyio
async def test_removing_every_type(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    for name in ("Guild", "wgm-bug", "wgm-feature"):
        reply = await interact(
            wgm_command("feedback types", action="remove", name=name, **ADMIN)
        )

    assert _content(reply).endswith("none yet. Add one with `action:add`")
