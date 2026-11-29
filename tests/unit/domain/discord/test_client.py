"""The Discord client: role cache, rate limits, members and DMs."""

import httpx
import pytest

from tests.fixtures.discord_api import FakeDiscordApi
from wgm.domain.discord.client import (
    ROLE_NAMES_SECONDS,
    DiscordApiError,
    DiscordClient,
    DmClosedError,
)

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


def _member(user_id: int) -> dict[str, object]:
    return {"user": {"id": str(user_id)}, "roles": []}


@pytest.mark.anyio
async def test_members_are_listed_a_page_at_a_time(
    discord_api: FakeDiscordApi,
) -> None:
    first = [_member(n) for n in range(1, 1001)]
    discord_api.responses["GET /guilds/1/members?limit=1000&after=0"] = (200, first)
    discord_api.responses["GET /guilds/1/members?limit=1000&after=1000"] = (
        200,
        [_member(1001)],
    )

    async with httpx.AsyncClient() as http:
        members = await DiscordClient("t", discord_api.url, http).members("1")

    assert len(members) == 1001
    assert members[-1]["user"] == {"id": "1001"}


@pytest.mark.anyio
async def test_a_dm_opens_the_channel_then_posts(discord_api: FakeDiscordApi) -> None:
    discord_api.responses["POST /users/@me/channels"] = (200, {"id": "77"})

    async with httpx.AsyncClient() as http:
        channel = await DiscordClient("t", discord_api.url, http).send_dm("5", [])

    assert channel == "77"
    assert [(r.method, r.path) for r in discord_api.requests] == [
        ("POST", "/users/@me/channels"),
        ("POST", "/channels/77/messages"),
    ]
    assert discord_api.requests[0].body == {"recipient_id": "5"}


@pytest.mark.anyio
async def test_closed_dms_raise_their_own_error(discord_api: FakeDiscordApi) -> None:
    discord_api.responses["POST /users/@me/channels"] = (200, {"id": "77"})
    discord_api.responses["POST /channels/77/messages"] = (
        403,
        {"message": "Cannot send messages to this user", "code": 50007},
    )

    async with httpx.AsyncClient() as http:
        discord = DiscordClient("t", discord_api.url, http)
        with pytest.raises(DmClosedError) as raised:
            await discord.send_dm("5", [])

    assert (raised.value.status, raised.value.code) == (403, 50007)


@pytest.mark.anyio
async def test_other_errors_keep_their_code(discord_api: FakeDiscordApi) -> None:
    discord_api.responses["GET /channels/7"] = (404, {"code": 10003})
    discord_api.responses["GET /channels/8"] = (500, "oops")

    async with httpx.AsyncClient() as http:
        discord = DiscordClient("t", discord_api.url, http)
        with pytest.raises(DiscordApiError) as known:
            await discord.channel("7")
        with pytest.raises(DiscordApiError) as unknown:
            await discord.channel("8")

    assert not isinstance(known.value, DmClosedError)
    assert (known.value.code, unknown.value.code) == (10003, None)
