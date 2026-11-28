"""The builder page's API: sign in with a one-time link, load and save the board."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig
from litestar import Litestar
from litestar.testing import AsyncTestClient

from tests.fixtures.discord import ADMIN_ROLE_ID, GUILD_ID
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.models import Event, EventType, Signup, SignupStatus
from wgm.domain.statics.services import StaticServices

ADMIN_ID = "4242"
WRITE = {"X-WGM": "1"}
A, T = SignupStatus.ATTENDING, SignupStatus.TENTATIVE


@pytest.fixture(autouse=True)
def discord(discord_api: FakeDiscordApi) -> FakeDiscordApi:
    """The admin is in the server with the wgm-admin role."""
    discord_api.responses[f"GET /guilds/{GUILD_ID}/roles"] = (
        200,
        [
            {"id": GUILD_ID, "name": "@everyone", "permissions": "0"},
            {"id": ADMIN_ROLE_ID, "name": "wgm-admin", "permissions": "0"},
            {"id": "77", "name": "Officer", "permissions": str(1 << 3)},
        ],
    )
    discord_api.responses[f"GET /guilds/{GUILD_ID}/members/{ADMIN_ID}"] = (
        200,
        {"roles": [ADMIN_ROLE_ID]},
    )
    return discord_api


async def _event(db_config: SQLAlchemyAsyncConfig, **extra: Any) -> Event:
    async with db_config.get_session() as session:
        event = Event(
            guild_id=GUILD_ID,
            title="Siege night",
            event_type=EventType(guild_id=GUILD_ID, name="Siege"),
            starts_at=datetime(2099, 12, 6, 1, tzinfo=UTC),
            created_by=ADMIN_ID,
            signups=[
                Signup(
                    user_id="1",
                    character_name="Aegis",
                    status=A,
                    role="Tank",
                    class_name="Crusader",
                ),
                Signup(user_id="2", character_name="Ghost", status=T, role="DPS"),
            ],
            **extra,
        )
        session.add(event)
        await session.commit()
        return event


async def _link(
    db_config: SQLAlchemyAsyncConfig, event: Event, now: datetime | None = None
) -> str:
    async with db_config.get_session() as session:
        token = await StaticServices(session).links.issue(
            GUILD_ID, ADMIN_ID, event.id, now or datetime.now(UTC)
        )
        await session.commit()
        return token


@pytest.fixture
async def client(app: Litestar) -> AsyncIterator[AsyncTestClient[Litestar]]:
    async with AsyncTestClient(app) as client:
        yield client


async def _sign_in(client: AsyncTestClient[Litestar], token: str) -> int:
    response = await client.post("/api/session", json={"token": token}, headers=WRITE)
    return response.status_code


@pytest.mark.anyio
async def test_a_link_signs_in_and_shows_the_board(
    client: AsyncTestClient[Litestar], db_config: SQLAlchemyAsyncConfig
) -> None:
    event = await _event(db_config)
    response = await client.post(
        "/api/session", json={"token": await _link(db_config, event)}, headers=WRITE
    )
    board = (await client.get("/api/board")).json()

    assert response.status_code == 204
    cookie = response.headers["set-cookie"]
    assert "wgm_builder=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/api" in cookie
    assert board["event"] == {
        "id": str(event.id),
        "title": "Siege night",
        "type": "Siege",
        "startsAt": "2099-12-06T01:00:00Z",
        "signupsOpen": True,
    }
    assert board["members"][0] == {
        "userId": "1",
        "name": "Aegis",
        "role": "Tank",
        "className": "Crusader",
        "status": "attending",
        "withdrawn": False,
    }
    assert board["members"][1]["status"] == "tentative"
    assert board["statics"] == []
    assert board["version"] == 0
    assert board["publishedAt"] is None


@pytest.mark.anyio
async def test_saving_returns_the_new_board_and_refuses_stale_copies(
    client: AsyncTestClient[Litestar], db_config: SQLAlchemyAsyncConfig
) -> None:
    event = await _event(db_config)
    await _sign_in(client, await _link(db_config, event))
    plan = {
        "statics": [{"id": "new", "name": "Mako", "memberIds": ["1", "2"]}],
        "version": 0,
    }

    saved = await client.put("/api/board", json=plan, headers=WRITE)
    stale = await client.put("/api/board", json=plan, headers=WRITE)
    broken = await client.put(
        "/api/board",
        json={
            "statics": [{"id": "x", "name": "Mako", "memberIds": ["9"]}],
            "version": 1,
        },
        headers=WRITE,
    )
    again = (await client.get("/api/board")).json()

    assert saved.status_code == 200
    assert saved.json()["version"] == 1
    assert saved.json()["statics"][0]["memberIds"] == ["1", "2"]
    assert saved.json()["statics"][0]["locked"] is False
    assert stale.status_code == 409
    assert "Another admin" in stale.json()["detail"]
    assert broken.status_code == 400
    assert "Only members signed up" in broken.json()["detail"]
    assert again["statics"][0]["name"] == "Mako"


@pytest.mark.anyio
async def test_a_link_works_once_and_bad_ones_are_refused(
    client: AsyncTestClient[Litestar], db_config: SQLAlchemyAsyncConfig
) -> None:
    event = await _event(db_config)
    token = await _link(db_config, event)
    old = await _link(db_config, event, datetime.now(UTC) - timedelta(minutes=11))

    first = await _sign_in(client, token)
    second = await client.post("/api/session", json={"token": token}, headers=WRITE)
    expired = await client.post("/api/session", json={"token": old}, headers=WRITE)

    assert first == 204
    assert second.status_code == 401
    assert "isn't valid" in second.json()["detail"]
    assert expired.status_code == 401
    assert "expired" in expired.json()["detail"]


@pytest.mark.anyio
async def test_changes_need_the_wgm_header(
    client: AsyncTestClient[Litestar], db_config: SQLAlchemyAsyncConfig
) -> None:
    event = await _event(db_config)
    token = await _link(db_config, event)

    no_header = await client.post("/api/session", json={"token": token})
    await _sign_in(client, token)
    save = await client.put("/api/board", json={"statics": [], "version": 0})
    leave = await client.delete("/api/session")

    assert no_header.status_code == 403
    assert save.status_code == 403
    assert leave.status_code == 403


@pytest.mark.anyio
async def test_without_a_session_the_board_is_closed(
    client: AsyncTestClient[Litestar], db_config: SQLAlchemyAsyncConfig
) -> None:
    event = await _event(db_config)
    await _sign_in(client, await _link(db_config, event))

    out = await client.delete("/api/session", headers=WRITE)
    after = await client.get("/api/board")
    client.cookies.clear()
    never = await client.get("/api/board")

    assert out.status_code == 204
    assert "Max-Age=0" in out.headers["set-cookie"]
    assert after.status_code == 401
    assert never.status_code == 401
    assert "/wgm static build" in never.json()["detail"]


@pytest.mark.anyio
async def test_losing_the_admin_role_cuts_access(
    client: AsyncTestClient[Litestar],
    db_config: SQLAlchemyAsyncConfig,
    discord: FakeDiscordApi,
) -> None:
    event = await _event(db_config)
    await _sign_in(client, await _link(db_config, event))

    discord.responses[f"GET /guilds/{GUILD_ID}/members/{ADMIN_ID}"] = (
        200,
        {"roles": ["77"]},
    )
    via_administrator = await client.get("/api/board")  # Administrator counts
    discord.responses[f"GET /guilds/{GUILD_ID}/members/{ADMIN_ID}"] = (
        200,
        {"roles": []},
    )
    no_role = await client.get("/api/board")
    discord.responses[f"GET /guilds/{GUILD_ID}/members/{ADMIN_ID}"] = (
        404,
        {"message": "Unknown Member"},
    )
    left = await client.get("/api/board")

    assert via_administrator.status_code == 200
    assert no_role.status_code == 403
    assert "wgm-admin" in no_role.json()["detail"]
    assert left.status_code == 403


@pytest.mark.anyio
async def test_a_deleted_event_closes_the_board(
    client: AsyncTestClient[Litestar], db_config: SQLAlchemyAsyncConfig
) -> None:
    event = await _event(db_config, deleted_at=datetime(2099, 1, 1, tzinfo=UTC))
    await _sign_in(client, await _link(db_config, event))

    response = await client.get("/api/board")

    assert response.status_code == 401
    assert "This event is gone" in response.json()["detail"]


@pytest.mark.anyio
async def test_sessions_expire_after_12_hours(db_config: SQLAlchemyAsyncConfig) -> None:
    event = await _event(db_config)
    now = datetime.now(UTC)
    async with db_config.get_session() as session:
        services = StaticServices(session)
        link = await services.links.redeem(await _link(db_config, event), now)
        token = await services.sessions.start(link, now)

        assert (
            await services.sessions.find(token, now + timedelta(hours=11)) is not None
        )
        assert await services.sessions.find(token, now + timedelta(hours=12)) is None
