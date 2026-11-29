"""The builder's admin check asks Discord at most once a minute per person."""

import httpx
import pytest

from tests.fixtures.discord import ADMIN_ROLE_ID, GUILD_ID
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.domain.builder.admins import AdminCheck
from wgm.domain.discord.client import DiscordClient


class Clock:
    """Time that moves only when a test says so."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.anyio
async def test_answers_are_reused_for_a_minute(discord_api: FakeDiscordApi) -> None:
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [{"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"}],
    )
    member = f"GET /guilds/{GUILD_ID}/members/7"
    discord_api.responses[member] = (200, {"roles": [ADMIN_ROLE_ID]})
    clock = Clock()

    async with httpx.AsyncClient() as http:
        check = AdminCheck(DiscordClient("t", discord_api.url, http), clock=clock)
        first = await check.allows(GUILD_ID, "7")
        discord_api.responses[member] = (200, {"roles": []})
        clock.now += 59
        cached = await check.allows(GUILD_ID, "7")
        clock.now += 2
        fresh = await check.allows(GUILD_ID, "7")

    asks = [r for r in discord_api.requests if r.path.endswith("/members/7")]
    assert (first, cached, fresh) == (True, True, False)
    assert len(asks) == 2
