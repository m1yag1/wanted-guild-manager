"""A builder link for smoke tests, made the way an admin gets one in Discord.

Only there in dev mode (staging), and only with the WGM_SMOKE_SECRET bearer
token. It runs `/wgm event seed preset:busy` and `/wgm static build` through the
same command code Discord's interactions do, as the bot's own account, so the
role checks, the statics-on check and the link are all the real ones. The bot
needs the wgm-admin role in the test server.
"""

import hmac
from datetime import UTC, datetime
from typing import Any, cast

import msgspec
from litestar import Controller, Request, post
from litestar.datastructures import State
from litestar.di import NamedDependency
from litestar.exceptions import ClientException, NotAuthorizedException
from sqlalchemy.ext.asyncio import AsyncSession

from wgm.domain.builder.schemas import Camel
from wgm.domain.discord.commands import run_command
from wgm.domain.discord.context import CommandContext
from wgm.domain.discord.schemas import Interaction, InteractionResponse
from wgm.domain.events.seed import PRESETS, TEST_TYPE
from wgm.domain.events.services import EventServices
from wgm.lib.settings import Settings

PRESET = "busy"
SUB_COMMAND, SUB_COMMAND_GROUP, STRING = 1, 2, 3


class SmokeLink(Camel):
    url: str
    event_id: str


def _command(
    settings: Settings, roles: list[str], channel_id: str, *path_and_value: Any
) -> Interaction:
    """A /wgm interaction as the bot, like one Discord would send."""
    *path, (name, value) = path_and_value
    options: list[dict[str, Any]] = [{"name": name, "type": STRING, "value": value}]
    for part in reversed(path):
        options = [
            {
                "name": part,
                "type": SUB_COMMAND
                if options[0]["type"] == STRING
                else SUB_COMMAND_GROUP,
                "options": options,
            }
        ]
    app_id = settings.discord.application_id
    return msgspec.convert(
        {
            "id": "0",
            "application_id": app_id,
            "type": 2,
            "token": "smoke",
            "version": 1,
            "guild_id": settings.discord.guild_id,
            "channel_id": channel_id,
            "data": {"name": "wgm", "options": options},
            "member": {"user": {"id": app_id, "username": "smoke"}, "roles": roles},
        },
        Interaction,
    )


def _content(reply: InteractionResponse) -> str:
    return reply.data.content if reply.data else ""


async def _run(ctx: CommandContext) -> InteractionResponse:
    """Run a command that answers with a message, never a form."""
    return cast(InteractionResponse, await run_command(ctx))


class SmokeController(Controller):
    """Registered only in dev mode."""

    path = "/api/dev"
    tags = ["Dev"]
    include_in_schema = False

    @post("/builder-link")
    async def builder_link(
        self,
        request: Request[Any, Any, State],
        state: State,
        db_session: NamedDependency[AsyncSession],
    ) -> SmokeLink:
        """Seed a test event and return a one-time builder link for it."""
        settings: Settings = state.settings
        given = request.headers.get("authorization", "").removeprefix("Bearer ")
        if not settings.smoke_secret or not hmac.compare_digest(
            given, settings.smoke_secret
        ):
            raise NotAuthorizedException("Send the smoke secret as a bearer token.")
        guild_id, app_id = settings.discord.guild_id, settings.discord.application_id
        member = await state.discord.member(guild_id, app_id)
        guilds = EventServices(db_session).guilds
        channel_id = (await guilds.for_guild(guild_id)).event_channel_id
        if channel_id is None:
            raise ClientException(
                "Set the test server's event channel first: /wgm event channel."
            )

        def ctx(interaction: Interaction) -> CommandContext:
            return CommandContext(
                interaction=interaction,
                settings=settings,
                discord=state.discord,
                session=db_session,
                now=datetime.now(UTC),
                plugins=state.plugins,
            )

        roles = list(member.get("roles", []))
        seeded = await _run(
            ctx(
                _command(
                    settings, roles, channel_id, "event", "seed", ("preset", PRESET)
                )
            )
        )
        if not _content(seeded).startswith("Posted"):
            raise ClientException(f"Seeding failed: {_content(seeded)}")
        await db_session.commit()
        title = PRESETS[PRESET].title
        events = await EventServices(db_session).events.upcoming(
            guild_id, datetime.now(UTC)
        )
        event = max(  # the one just seeded
            (
                e
                for e in events
                if e.title.startswith(title) and e.type_name == TEST_TYPE
            ),
            key=lambda e: e.created_at,
        )
        built = await _run(
            ctx(
                _command(
                    settings,
                    roles,
                    channel_id,
                    "static",
                    "build",
                    ("event", str(event.id)),
                )
            )
        )
        await db_session.commit()
        rows = (built.data.components if built.data else None) or []
        urls = [b.get("url", "") for row in rows for b in row.get("components", [])]
        if not urls:
            raise ClientException(f"No link: {_content(built)}")
        return SmokeLink(url=urls[0], event_id=str(event.id))
