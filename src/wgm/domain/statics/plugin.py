"""The static plugin: building statics for events (ADR 0015)."""

from collections.abc import Mapping

from wgm.domain.discord.context import ButtonHandler, CommandContext, Subcommand
from wgm.domain.statics.buttons import PREFIX
from wgm.domain.statics.commands import SUBCOMMANDS, press_build, setup_line
from wgm.plugins.spec import Job, PluginConfig, SettingSpec


class StaticPlugin:
    """`/wgm static ...` and the Build statics buttons."""

    name = "static"
    settings: tuple[SettingSpec, ...] = ()

    def subcommands(self) -> tuple[Subcommand, ...]:
        """`/wgm static build` and `/wgm static channel`."""
        return SUBCOMMANDS

    def dev_subcommands(self) -> tuple[Subcommand, ...]:
        """None yet."""
        return ()

    def buttons(self) -> Mapping[str, ButtonHandler]:
        """The Build statics buttons in /wgm event list."""
        return {PREFIX: press_build}

    def jobs(self, config: PluginConfig) -> tuple[Job, ...]:
        """None."""
        return ()

    async def setup(self, ctx: CommandContext) -> str | None:
        """Point to the static check-ins channel, or check it."""
        return await setup_line(ctx)
