"""The event plugin: events, sign-up buttons, and posting and locking posts."""

from collections.abc import Mapping

from wgm.domain.discord.context import ButtonHandler, CommandContext, Subcommand
from wgm.domain.events.buttons import REASON, press, submit_reason
from wgm.domain.events.cancel_all import PREFIX as CANCEL_ALL
from wgm.domain.events.cancel_all import press as press_cancel_all
from wgm.domain.events.class_picker import PREFIX as CLASS
from wgm.domain.events.class_picker import pick_class
from wgm.domain.events.closing import close_job
from wgm.domain.events.commands import SUBCOMMANDS, setup_line
from wgm.domain.events.listing import PREFIX as LIST
from wgm.domain.events.listing import press_page
from wgm.domain.events.posting import (
    MAX_POST_HOURS,
    parse_clock,
    parse_hours,
    post_job,
)
from wgm.domain.events.remind import PREFIX as REMIND
from wgm.domain.events.remind import SUBCOMMAND as REMIND_COMMAND
from wgm.domain.events.remind import press as press_remind
from wgm.domain.events.repeat import repeat_job
from wgm.domain.events.retention import keep_hours_job
from wgm.domain.events.seed import DEV_SUBCOMMANDS
from wgm.plugins.spec import Job, PluginConfig, SettingSpec

HOUR = 3600.0


def _seconds(text: str) -> float:
    seconds = float(text)
    if seconds <= 0:
        raise ValueError(text)
    return seconds


def _keep_hours(text: str) -> int | None:
    """Empty keeps events forever."""
    if text == "":
        return None
    hours = int(text)
    if hours <= 0:
        raise ValueError(text)
    return hours


class EventPlugin:
    """`/wgm event ...`, the sign-up buttons, and the repeat, post, close and
    keep-days jobs."""

    name = "event"
    settings: tuple[SettingSpec, ...] = (
        SettingSpec(
            "close_check_seconds",
            "how often to check for closed sign-ups, in seconds, such as 60",
            default="60",
            parse=_seconds,
        ),
        SettingSpec(
            "keep_hours",
            "how many hours after it starts to remove an event's post, such as 1;"
            " empty keeps events forever",
            default="",
            parse=_keep_hours,
        ),
        SettingSpec(
            "post_hours",
            f"how many hours before it starts to post an event, 0 to {MAX_POST_HOURS};"
            " 0 posts right away",
            default="24",
            parse=parse_hours,
        ),
        SettingSpec(
            "post_earliest",
            "no event posts before this 24-hour time of day, such as 09:00, in"
            " WGM_TIMEZONE; any for any time",
            default="09:00",
            parse=parse_clock,
        ),
    )

    def subcommands(self) -> tuple[Subcommand, ...]:
        """`/wgm event create`, `list`, `remind`, `settings` and the rest."""
        return (*SUBCOMMANDS, REMIND_COMMAND)

    def dev_subcommands(self) -> tuple[Subcommand, ...]:
        """`/wgm event seed`, to post test events."""
        return DEV_SUBCOMMANDS

    def buttons(self) -> Mapping[str, ButtonHandler]:
        """Sign-up buttons, the reason form, class dropdown, cancel-all, remind,
        and the list's Prev and Next."""
        return {
            "signup": press,
            REASON: submit_reason,
            CLASS: pick_class,
            CANCEL_ALL: press_cancel_all,
            REMIND: press_remind,
            LIST: press_page,
        }

    def jobs(self, config: PluginConfig) -> tuple[Job, ...]:
        """Make repeating events' next weeks, post waiting events when their time
        comes, lock posts as their sign-ups close, and remove old ones if asked.
        All but removing share `close_check_seconds`."""
        every = config["close_check_seconds"]
        repeat = Job("make next weeks", every, repeat_job)
        lock = Job("lock closed posts", every, close_job)
        post = Job("post waiting events", every, post_job)
        if config["keep_hours"] is None:
            return (repeat, post, lock)
        remove = Job("remove old events", HOUR, keep_hours_job, at_start=True)
        return (repeat, post, lock, remove)

    async def setup(self, ctx: CommandContext) -> str | None:
        """Point to the event channel, or check it."""
        return await setup_line(ctx)
