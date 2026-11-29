"""The dev-mode builder link for smoke tests, made through the real commands."""

from collections.abc import AsyncIterator

import attrs
import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig
from litestar import Litestar
from litestar.testing import AsyncTestClient

from tests.fixtures.discord import ADMIN_ROLE_ID, GUILD_ID
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.domain.events.services import EventServices
from wgm.lib.settings import Settings

APP_ID = "1310000000000000000"
SITE = "http://wgm.test"  # http, so the test client sends the Secure-less cookie
SECRET = "s3cret-for-smoke"
BEARER = {"Authorization": f"Bearer {SECRET}"}


@pytest.fixture
def dev_mode() -> bool:
    return True


@pytest.fixture
def public_url() -> str:
    return SITE


@pytest.fixture
def settings(settings: Settings, dev_mode: bool, public_url: str) -> Settings:
    discord = attrs.evolve(settings.discord, application_id=APP_ID, guild_id=GUILD_ID)
    return attrs.evolve(
        settings,
        discord=discord,
        dev_mode=dev_mode,
        smoke_secret=SECRET,
        public_url=public_url,
    )


@pytest.fixture(autouse=True)
def discord(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    """The bot is in the test server with the wgm-admin role."""
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [
            {"id": GUILD_ID, "name": "@everyone", "permissions": "0"},
            {"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"},
        ],
    )
    discord_api.responses[f"GET /guilds/{GUILD_ID}/members/{APP_ID}"] = (
        200,
        {"roles": [ADMIN_ROLE_ID]},
    )
    return discord_api


@pytest.fixture
async def client(
    app: Litestar, db_config: SQLAlchemyAsyncConfig
) -> AsyncIterator[AsyncTestClient[Litestar]]:
    async with db_config.get_session() as session:
        await EventServices(session).guilds.set_event_channel(GUILD_ID, "777")
        await session.commit()
    async with AsyncTestClient(app) as client:
        yield client


@pytest.mark.anyio
async def test_the_link_signs_in_to_a_seeded_test_event(
    client: AsyncTestClient[Litestar], discord: FakeDiscordApi
) -> None:
    response = await client.post("/api/dev/builder-link", headers=BEARER)
    link = response.json()
    token = link["url"].split("#t=")[1]
    signed_in = await client.post(
        "/api/session", json={"token": token}, headers={"X-WGM": "1"}
    )
    got = await client.get("/api/board")
    board = got.json()
    assert got.status_code == 200, got.text

    assert response.status_code == 201
    assert link["url"].startswith(f"{SITE}/builder/#t=")
    assert signed_in.status_code == 204
    assert board["event"]["id"] == link["eventId"]
    assert board["event"]["title"].startswith("Busy roster · smoke ")
    assert board["event"]["type"] == "Test"
    assert "Kael" in [m["name"] for m in board["members"]]
    posted = [r for r in discord.requests if r.method == "POST"]
    assert posted[-1].path == "/channels/777/messages"  # seeded like /wgm event seed


@pytest.mark.anyio
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nope"}])
async def test_the_secret_is_required(
    client: AsyncTestClient[Litestar], headers: dict[str, str]
) -> None:
    response = await client.post("/api/dev/builder-link", headers=headers)

    assert response.status_code == 401


@pytest.mark.anyio
@pytest.mark.parametrize("dev_mode", [False])
async def test_it_only_exists_in_dev_mode(client: AsyncTestClient[Litestar]) -> None:
    response = await client.post("/api/dev/builder-link", headers=BEARER)

    assert response.status_code == 404


@pytest.mark.anyio
async def test_the_bot_needs_the_admin_role(
    client: AsyncTestClient[Litestar], discord: FakeDiscordApi
) -> None:
    discord.responses[f"GET /guilds/{GUILD_ID}/members/{APP_ID}"] = (200, {"roles": []})

    response = await client.post("/api/dev/builder-link", headers=BEARER)

    assert response.status_code == 400
    assert "Seeding failed: You need the wgm-admin role" in response.json()["detail"]


@pytest.mark.anyio
@pytest.mark.parametrize("public_url", [""])
async def test_a_missing_address_is_reported(client: AsyncTestClient[Litestar]) -> None:
    response = await client.post("/api/dev/builder-link", headers=BEARER)

    assert response.status_code == 400
    assert "No link:" in response.json()["detail"]
    assert "WGM_PUBLIC_URL" in response.json()["detail"]


@pytest.mark.anyio
async def test_the_event_channel_must_be_set(
    app: Litestar, db_config: SQLAlchemyAsyncConfig
) -> None:
    async with AsyncTestClient(app) as client:  # no event channel set
        response = await client.post("/api/dev/builder-link", headers=BEARER)

    assert response.status_code == 400
    assert "/wgm event channel" in response.json()["detail"]
