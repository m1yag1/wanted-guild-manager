"""The feedback plugin: members tell admins about the guild or the bot."""

from collections.abc import Mapping

from wgm.domain.discord.context import ButtonHandler, CommandContext, Subcommand
from wgm.domain.feedback.commands import PREFIX, SUBCOMMANDS
from wgm.domain.feedback.listing import SUBCOMMANDS as LIST_SUBCOMMANDS
from wgm.domain.feedback.listing import respond
from wgm.domain.feedback.replies import SUBCOMMAND as REPLY
from wgm.plugins.spec import Job, PluginConfig, SettingSpec


class FeedbackPlugin:
    """`/wgm feedback ...`."""

    name = "feedback"
    settings: tuple[SettingSpec, ...] = ()

    def subcommands(self) -> tuple[Subcommand, ...]:
        """`/wgm feedback send`, `list`, `reply`, `done` and `types`."""
        send, types = SUBCOMMANDS
        listing, done = LIST_SUBCOMMANDS
        return (send, listing, REPLY, done, types)

    def dev_subcommands(self) -> tuple[Subcommand, ...]:
        """None yet."""
        return ()

    def buttons(self) -> Mapping[str, ButtonHandler]:
        """The feedback and reply forms, and the list's page buttons."""
        return {PREFIX: respond}

    def jobs(self, config: PluginConfig) -> tuple[Job, ...]:
        """None."""
        return ()

    async def setup(self, ctx: CommandContext) -> str | None:
        """Nothing to set up."""
        return None
