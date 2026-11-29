"""The Discord client's short-lived role cache."""

import httpx
import pytest

from tests.fixtures.discord_api import FakeDiscordApi
from wgm.domain.discord.client import ROLE_NAMES_SECONDS, DiscordApiError, DiscordClient

ROLES = "/guilds/1/roles"


@pytest.mark.anyio
async def test_role_ids_are_reused_for_a_minute_and_after_creating_a_role(
    discord_api: FakeDiscordApi,
) -> None:
    discord_api.responses[f"GET {ROLES}"] = (200, [{"id": "9", "name": "wgm-admin"}])
    discord_api.responses[f"POST {ROLES}"] = (200, {"id": "10"})
    clock = [0.0]

    def fetches() -> int:
        return sum(1 for r in discord_api.requests if r.method == "GET")

    async with httpx.AsyncClient() as http:
        discord = DiscordClient("t", discord_api.url, http, clock=lambda: clock[0])
        first = await discord.role_ids("1")
        await discord.role_ids("1")
        reused = fetches()
        clock[0] = ROLE_NAMES_SECONDS
        await discord.role_ids("1")
        expired = fetches()
        await discord.create_role("1", "wgm-guildmate")
        await discord.role_ids("1")
        after_create = fetches()

    assert first == {"wgm-admin": "9"}
    assert (reused, expired, after_create) == (1, 2, 3)


@pytest.mark.anyio
async def test_rate_limits_are_waited_out(discord_api: FakeDiscordApi) -> None:
    path = "/channels/7/messages/8"
    discord_api.responses[f"PATCH {path}"] = [
        (429, {"message": "You are being rate limited.", "retry_after": 0.4}),
        (429, {"message": "slow down"}),  # no retry_after: header or 1 second
        (200, {}),
    ]
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    async with httpx.AsyncClient() as http:
        discord = DiscordClient("t", discord_api.url, http, sleep=sleep)
        await discord.edit_message("7", "8", [])

    assert waited == [0.4, 1.0]
    assert sum(1 for r in discord_api.requests if r.method == "PATCH") == 3


@pytest.mark.anyio
async def test_giving_up_after_five_rate_limits(discord_api: FakeDiscordApi) -> None:
    discord_api.responses["PATCH /channels/7/messages/8"] = [(429, {"retry_after": 0})]

    async def sleep(seconds: float) -> None:
        return None

    async with httpx.AsyncClient() as http:
        discord = DiscordClient("t", discord_api.url, http, sleep=sleep)
        with pytest.raises(DiscordApiError, match="429"):
            await discord.edit_message("7", "8", [])
