"""Fixtures for building the application under test."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from advanced_alchemy.alembic.commands import AlembicCommands
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig
from litestar import Litestar
from litestar.testing import AsyncTestClient
from nacl.signing import SigningKey

from tests.fixtures.discord import Sign
from tests.fixtures.discord_api import FakeDiscordApi
from wgm.db.config import database_config
from wgm.lib.settings import DiscordSettings, Settings
from wgm.server.app import create_app


@pytest.fixture
def anyio_backend() -> str:
    """Run async tests on asyncio only."""
    return "asyncio"


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    """A SQLite database in a temporary folder."""
    return f"sqlite+aiosqlite:///{tmp_path / 'wgm.db'}"


@pytest.fixture
def db_config(database_url: str) -> SQLAlchemyAsyncConfig:
    """A migrated database. Migrations run before an async test starts."""
    config = database_config(database_url)
    AlembicCommands(sqlalchemy_config=config).upgrade()
    return config


@pytest.fixture
def post_hours() -> str:
    """WGM_EVENT_POST_HOURS for the app. 0 posts events right away, so tests
    of other things see a post at once. Parametrize it to test waiting."""
    return "0"


@pytest.fixture
def settings(
    signing_key: SigningKey,
    database_url: str,
    discord_api: FakeDiscordApi,
    tmp_path: Path,
    post_hours: str,
) -> Settings:
    """Settings whose Discord key matches `signing_key` and API is the local fake."""
    return Settings(
        discord=DiscordSettings(
            public_key=signing_key.verify_key.encode().hex(),
            bot_token="test-token",
            api_url=discord_api.url,
        ),
        database_url=database_url,
        version_file=tmp_path / "VERSION",
        environ={"WGM_EVENT_POST_HOURS": post_hours},
    )


@pytest.fixture
def app(settings: Settings) -> Litestar:
    """The application built with test settings, on a migrated database."""
    AlembicCommands(sqlalchemy_config=database_config(settings.database_url)).upgrade()
    return create_app(settings)


Interact = Callable[[bytes], Awaitable[dict[str, Any]]]


@pytest.fixture
def interact(app: Litestar, sign: Sign, discord_api: FakeDiscordApi) -> Interact:
    """Send a signed interaction and return what the member ends up seeing.

    Slash commands answer "thinking..." first and then edit in the real reply
    through Discord's API, so for those this returns that edited-in reply.
    """

    async def send(body: bytes) -> dict[str, Any]:
        signed, headers = sign(body)
        async with AsyncTestClient(app=app) as client:
            response = await client.post(
                "/discord/interactions", content=signed, headers=headers
            )
        assert response.status_code == 200, response.text
        reply: dict[str, Any] = response.json()
        if reply["type"] != 5:
            return reply
        edit = [r for r in discord_api.requests if r.method == "PATCH"][-1]
        assert edit.path.endswith("/messages/@original")
        return {"type": 4, "data": edit.body}

    return send
