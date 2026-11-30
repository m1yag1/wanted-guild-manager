"""`/wgm feedback list` and `done`: members see their own, admins everyone's."""

import json
from typing import Any

import pytest

from tests.fixtures.app import Interact
from tests.fixtures.discord import GUILD_ID, MakeButton, MakeCommand
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.config import database_config
from wgm.domain.feedback.services import FeedbackServices, Sender
from wgm.lib.settings import Settings

ME = "53908232506183680"
ADMIN = {"permissions": str(1 << 5)}  # Manage Server


@pytest.fixture(autouse=True)
def roles(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (200, [])
    return discord_api


def _content(reply: dict[str, Any]) -> str:
    return str(reply["data"]["content"])


def _buttons(reply: dict[str, Any]) -> list[dict[str, Any]]:
    rows = reply["data"].get("components") or []
    return [b for row in rows for b in row["components"]]


def _as_admin(body: bytes) -> bytes:
    payload = json.loads(body)
    payload["member"]["permissions"] = ADMIN["permissions"]
    return json.dumps(payload).encode()


async def _send(
    settings: Settings, *items: tuple[str, str, Sender | None], guild: str = GUILD_ID
) -> None:
    """Save feedback as (type, text, sender) straight into the database."""
    async with database_config(settings.database_url).get_session() as session:
        group = FeedbackServices(session)
        for kind_name, words, sender in items:
            kind = await group.types.find(guild, kind_name)
            assert kind is not None
            await group.feedback.send(guild, kind, words, sender)
        await session.commit()


KAEL = Sender(ME, "Kael")
VEX = Sender("300", "Vex")


@pytest.mark.anyio
async def test_members_see_only_their_own_feedback(
    interact: Interact, wgm_command: MakeCommand, settings: Settings
) -> None:
    await _send(
        settings,
        ("Guild", "More siege nights", KAEL),
        ("wgm-bug", "The DM was blank", VEX),
        ("Guild", "Secret thoughts", None),
        ("wgm-feature", "x" * 300, KAEL),
    )

    mine = await interact(wgm_command("feedback list"))
    everyone = await interact(wgm_command("feedback list", mine=False))

    assert _content(mine).startswith("**Your feedback** (open, 2) · page 1 of 1\n\n")
    assert "**#4** · wgm-feature · Kael · <t:" in _content(mine)
    assert "> " + "x" * 119 + "…" in _content(mine)
    assert "**#1** · Guild · Kael" in _content(mine)
    assert "Vex" not in _content(mine)
    assert "Secret" not in _content(mine)
    assert not _buttons(mine)
    assert _content(everyone) == _content(mine)  # `mine` is only for admins


@pytest.mark.anyio
async def test_admins_see_everyone_and_can_narrow_it(
    interact: Interact, wgm_command: MakeCommand, settings: Settings
) -> None:
    await _send(
        settings,
        ("Guild", "More siege nights", KAEL),
        ("wgm-bug", "The DM was blank", VEX),
        ("Guild", "Secret thoughts", None),
    )

    every = await interact(wgm_command("feedback list", **ADMIN))
    bugs = await interact(wgm_command("feedback list", type="WGM-bug", **ADMIN))
    mine = await interact(wgm_command("feedback list", mine=True, **ADMIN))
    unknown = await interact(wgm_command("feedback list", type="Raids", **ADMIN))

    assert _content(every).startswith("**Feedback** (open, 3) · page 1 of 1")
    assert "**#3** · Guild · Anonymous · <t:" in _content(every)
    assert _content(every).index("#1") < _content(every).index("#3")  # oldest first
    assert "**#2** · wgm-bug · Vex" in _content(bugs)
    assert "#1" not in _content(bugs)
    assert _content(mine).startswith("**Your feedback** (open, 1)")
    assert _content(unknown) == "Pick a feedback type from the list as you type."


@pytest.mark.anyio
async def test_done_takes_feedback_off_the_open_list(
    interact: Interact, wgm_command: MakeCommand, settings: Settings
) -> None:
    await _send(settings, ("Guild", "More siege nights", KAEL))

    done = await interact(wgm_command("feedback done", number=1, **ADMIN))
    again = await interact(wgm_command("feedback done", number=1, **ADMIN))
    missing = await interact(wgm_command("feedback done", number=9, **ADMIN))
    open_list = await interact(wgm_command("feedback list", **ADMIN))
    all_list = await interact(wgm_command("feedback list", show="all", **ADMIN))
    member = await interact(wgm_command("feedback done", number=1))

    assert _content(done) == "Marked #1 done. It's off the open list."
    assert _content(again).startswith("#1 was already marked done <t:")
    assert _content(again).endswith(f"by <@{ME}>.")
    assert _content(missing) == "There's no feedback #9."
    assert _content(open_list) == "There's no open feedback in the server's list."
    assert "**#1** · Guild · Kael · <t:" in _content(all_list)
    assert "· ✅ done" in _content(all_list)
    assert _content(member).startswith("You need the wgm-admin role")


@pytest.mark.anyio
async def test_an_empty_list_of_your_own(
    interact: Interact, wgm_command: MakeCommand
) -> None:
    reply = await interact(wgm_command("feedback list", show="all"))

    assert _content(reply) == "There's no feedback in your list."


@pytest.mark.anyio
async def test_long_lists_page_with_newer_and_older(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    settings: Settings,
) -> None:
    await _send(settings, *[("Guild", f"Idea {n}", KAEL) for n in range(1, 8)])

    first = await interact(wgm_command("feedback list", **ADMIN))
    older, newer = _buttons(first)
    second = await interact(_as_admin(wgm_button(newer["custom_id"])))
    back = await interact(_as_admin(wgm_button(_buttons(second)[0]["custom_id"])))

    assert _content(first).startswith("**Feedback** (open, 7) · page 1 of 2")
    assert "**#1**" in _content(first)
    assert "**#5**" in _content(first)
    assert "**#6**" not in _content(first)
    assert (older["label"], newer["label"]) == ("Older", "Newer")
    assert older["disabled"]
    assert not newer["disabled"]
    assert second["type"] == 7
    assert _content(second).startswith("**Feedback** (open, 7) · page 2 of 2")
    assert "**#6**" in _content(second)
    assert "**#7**" in _content(second)
    assert _buttons(second)[1]["disabled"]
    assert _content(back) == _content(first)


@pytest.mark.anyio
async def test_a_page_that_no_longer_exists_shows_the_last_one(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    settings: Settings,
) -> None:
    await _send(settings, *[("Guild", f"Idea {n}", KAEL) for n in range(1, 7)])
    first = await interact(wgm_command("feedback list"))
    await interact(wgm_command("feedback done", number=1, **ADMIN))

    older = await interact(wgm_button(_buttons(first)[1]["custom_id"]))

    assert _content(older).startswith("**Your feedback** (open, 5) · page 1 of 1")
    assert not older["data"]["components"]


@pytest.mark.anyio
async def test_everyone_s_pages_need_the_admin_role(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    settings: Settings,
) -> None:
    await _send(settings, *[("Guild", f"Idea {n}", VEX) for n in range(1, 7)])
    first = await interact(wgm_command("feedback list", **ADMIN))

    pressed = await interact(wgm_button(_buttons(first)[1]["custom_id"]))

    assert _content(pressed) == (
        "You need the wgm-admin role to see everyone's feedback."
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "custom_id",
    ["feedback:page:x:*:o:m", "feedback:page:0:nope:o:m", "feedback:page:0"],
)
async def test_page_buttons_that_are_not_ours(
    interact: Interact, wgm_button: MakeButton, custom_id: str
) -> None:
    reply = await interact(wgm_button(custom_id))

    assert _content(reply) == "That button isn't one of ours."


@pytest.mark.anyio
async def test_a_type_filter_survives_paging(
    interact: Interact,
    wgm_command: MakeCommand,
    wgm_button: MakeButton,
    settings: Settings,
) -> None:
    await _send(settings, *[("wgm-bug", f"Bug {n}", KAEL) for n in range(1, 7)])
    await _send(settings, ("Guild", "Not a bug", KAEL))
    first = await interact(wgm_command("feedback list", type="wgm-bug", show="all"))

    second = await interact(wgm_button(_buttons(first)[1]["custom_id"]))

    assert _content(second).startswith("**Your feedback** (all, 6) · page 2 of 2")
    assert "Not a bug" not in _content(second)
