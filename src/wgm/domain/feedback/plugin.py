"""The feedback plugin: members tell admins about the guild or the bot."""

from collections.abc import Mapping

from wgm.domain.discord.context import ButtonHandler, CommandContext, Subcommand
from wgm.domain.feedback.commands import PREFIX, SUBCOMMANDS, submit
from wgm.plugins.spec import Job, PluginConfig, SettingSpec


class FeedbackPlugin:
    """`/wgm feedback ...`."""

    name = "feedback"
    settings: tuple[SettingSpec, ...] = ()

    def subcommands(self) -> tuple[Subcommand, ...]:
        """`/wgm feedback send` and `/wgm feedback types`."""
        return SUBCOMMANDS

    def dev_subcommands(self) -> tuple[Subcommand, ...]:
        """None yet."""
        return ()

    def buttons(self) -> Mapping[str, ButtonHandler]:
        """The feedback form."""
        return {PREFIX: submit}

    def jobs(self, config: PluginConfig) -> tuple[Job, ...]:
        """None."""
        return ()

    async def setup(self, ctx: CommandContext) -> str | None:
        """Nothing to set up."""
        return None
