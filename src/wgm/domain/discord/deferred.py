"""Finish slash commands after telling Discord we are working on them.

Discord waits only 3 seconds for an answer. Commands that call Discord's API or
the database answer "thinking..." at once, then run here and edit the reply in.
"""

import logging
from datetime import UTC, datetime

import msgspec
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig

from wgm.domain.discord.client import DiscordApiError, DiscordClient
from wgm.domain.discord.commands import command_name, find_subcommand, run_command
from wgm.domain.discord.context import CommandContext, private_reply
from wgm.domain.discord.schemas import (
    Interaction,
    InteractionResponse,
    ModalResponse,
)
from wgm.lib.settings import Settings
from wgm.lib.timing import timed
from wgm.plugins import Plugins

logger = logging.getLogger(__name__)

SOMETHING_WRONG = "Something went wrong. Please try again."


async def finish_command(
    interaction: Interaction,
    settings: Settings,
    discord: DiscordClient,
    db: SQLAlchemyAsyncConfig,
    plugins: Plugins,
) -> None:
    """Run the command in its own session and edit the real reply in.

    The timing covers both, since the member waits for the edit.
    """
    name = command_name(find_subcommand(plugins, interaction.data))
    with timed("command", name):
        await _finish(interaction, settings, discord, db, plugins)


async def _finish(
    interaction: Interaction,
    settings: Settings,
    discord: DiscordClient,
    db: SQLAlchemyAsyncConfig,
    plugins: Plugins,
) -> None:
    async with db.get_session() as session:
        ctx = CommandContext(
            interaction=interaction,
            settings=settings,
            discord=discord,
            session=session,
            now=datetime.now(UTC),
            plugins=plugins,
        )
        # Never a form here: commands that open one run at once (`opens_form`).
        reply: InteractionResponse | ModalResponse
        try:
            reply = await run_command(ctx)
            await session.commit()
        except Exception:
            logger.exception("/wgm command failed")
            await session.rollback()
            reply = private_reply(SOMETHING_WRONG)
    try:
        await _edit(discord, interaction, reply)
    except DiscordApiError:
        # Such as a reply over Discord's size limits. Without an edit the
        # member would see "thinking..." forever.
        logger.exception("Discord refused the reply to a /wgm command")
        await _edit(discord, interaction, private_reply(SOMETHING_WRONG))


async def _edit(
    discord: DiscordClient,
    interaction: Interaction,
    reply: InteractionResponse | ModalResponse,
) -> None:
    await discord.edit_original(
        interaction.application_id, interaction.token, msgspec.to_builtins(reply.data)
    )
