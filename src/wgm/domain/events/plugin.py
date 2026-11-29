"""The event plugin: events, sign-up buttons, and locking posts at close."""

from collections.abc import Mapping

from wgm.domain.discord.context import ButtonHandler, CommandContext, Subcommand
from wgm.domain.events.buttons import REASON, press, submit_reason
from wgm.domain.events.cancel_all import PREFIX as CANCEL_ALL
from wgm.domain.events.cancel_all import press as press_cancel_all
from wgm.domain.events.class_picker import PREFIX as CLASS
from wgm.domain.events.class_picker import pick_class
from wgm.domain.events.closing import close_job
from wgm.domain.events.commands import SUBCOMMANDS, setup_line
from wgm.domain.events.remind import PREFIX as REMIND
from wgm.domain.events.remind import SUBCOMMAND as REMIND_COMMAND
from wgm.domain.events.remind import press as press_remind
from wgm.domain.events.seed import DEV_SUBCOMMANDS
from wgm.plugins.spec import Job, PluginConfig, SettingSpec


def _seconds(text: str) -> float:
    seconds = float(text)
    if seconds <= 0:
        raise ValueError(text)
    return seconds


class EventPlugin:
    """`/wgm event ...`, the sign-up buttons, and the close-lock job."""

    name = "event"
    settings: tuple[SettingSpec, ...] = (
        SettingSpec(
            "close_check_seconds",
            "how often to check for closed sign-ups, in seconds, such as 60",
            default="60",
            parse=_seconds,
        ),
    )

    def subcommands(self) -> tuple[Subcommand, ...]:
        """`/wgm event create`, `list`, `remind`, `settings` and the rest."""
        return (*SUBCOMMANDS, REMIND_COMMAND)

    def dev_subcommands(self) -> tuple[Subcommand, ...]:
        """`/wgm event seed`, to post test events."""
        return DEV_SUBCOMMANDS

    def buttons(self) -> Mapping[str, ButtonHandler]:
        """Sign-up buttons, the reason form, class dropdown, cancel-all, remind."""
        return {
            "signup": press,
            REASON: submit_reason,
            CLASS: pick_class,
            CANCEL_ALL: press_cancel_all,
            REMIND: press_remind,
        }

    def jobs(self, config: PluginConfig) -> tuple[Job, ...]:
        """Lock posts as their sign-ups close."""
        return (Job("lock closed posts", config["close_check_seconds"], close_job),)

    async def setup(self, ctx: CommandContext) -> str | None:
        """Point to the event channel, or check it."""
        return await setup_line(ctx)
