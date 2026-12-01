"""The endpoint Discord sends interactions to."""

from datetime import UTC, datetime

from litestar import Controller, Response, post
from litestar.background_tasks import BackgroundTask, BackgroundTasks
from litestar.datastructures import State
from litestar.di import NamedDependency
from litestar.params import JSONBody
from litestar.status_codes import HTTP_200_OK
from sqlalchemy.ext.asyncio import AsyncSession

from wgm.domain.discord.client import DiscordClient
from wgm.domain.discord.commands import (
    command_name,
    find_subcommand,
    press_button,
    run_command,
    suggest,
)
from wgm.domain.discord.context import CommandContext
from wgm.domain.discord.deferred import finish_command
from wgm.domain.discord.guards import require_discord_signature
from wgm.domain.discord.schemas import (
    AutocompleteResponse,
    Interaction,
    InteractionResponse,
    InteractionResponseType,
    InteractionType,
    MessageData,
    MessageFlags,
    ModalResponse,
)
from wgm.lib.settings import Settings
from wgm.lib.timing import timed


class DiscordController(Controller):
    """Receives signed interactions from Discord."""

    path = "/discord"
    tags = ["Discord"]
    guards = [require_discord_signature]

    @post("/interactions", status_code=HTTP_200_OK)
    async def interactions(
        self,
        data: JSONBody[Interaction],
        state: State,
        db_session: NamedDependency[AsyncSession],
    ) -> Response[InteractionResponse | AutocompleteResponse | ModalResponse]:
        """Answer an interaction.

        Discord sends a PING when the endpoint URL is saved, and expects a PONG.
        Buttons and submitted forms go to the plugin owning their custom_id.
        """
        if data.type is InteractionType.PING:
            return Response(InteractionResponse(type=InteractionResponseType.PONG))
        settings: Settings = state.settings
        discord: DiscordClient = state.discord
        sub = find_subcommand(state.plugins, data.data)
        if data.type is InteractionType.APPLICATION_COMMAND and not (
            sub and sub.opens_form
        ):
            return Response(
                InteractionResponse(
                    type=InteractionResponseType.DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE,
                    data=MessageData(flags=MessageFlags.EPHEMERAL),
                ),
                background=BackgroundTask(
                    finish_command,
                    data,
                    settings,
                    discord,
                    state.db_config,
                    state.plugins,
                ),
            )
        ctx = CommandContext(
            interaction=data,
            settings=settings,
            discord=discord,
            session=db_session,
            now=datetime.now(UTC),
            plugins=state.plugins,
        )
        if data.type is InteractionType.APPLICATION_COMMAND_AUTOCOMPLETE:
            with timed("autocomplete", command_name(sub)):
                return Response(await suggest(ctx))
        if data.type is InteractionType.APPLICATION_COMMAND:
            with timed("command", command_name(sub)):
                return Response(await run_command(ctx))  # a form, so it can't wait
        custom_id = data.data.custom_id if data.data else ""
        with timed("button", custom_id.split(":")[0]):
            answer = await press_button(ctx)
        return Response(
            answer,
            background=BackgroundTasks([BackgroundTask(work) for work in ctx.later])
            if ctx.later
            else None,
        )
