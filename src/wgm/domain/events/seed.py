"""`/wgm event seed`: ready-made test events for trying the event plugin by hand.

Only there in dev mode (`WGM_DEV_MODE=true`, staging only). Elsewhere it's
neither registered with Discord nor answered.
"""

from datetime import datetime, timedelta
from typing import Any

from attrs import frozen

from wgm.db.models import Event, EventType, SharkFact, Signup, SignupStatus
from wgm.domain.discord.context import CommandContext, Subcommand
from wgm.domain.discord.options import choice
from wgm.domain.discord.permissions import ADMIN_ROLE
from wgm.domain.discord.schemas import InteractionResponse
from wgm.domain.events.commands import post_event
from wgm.domain.events.services import EventServices

TEST_TYPE = "Test"
"""The type test events use. It's kept off the server's list of types."""
ROSTER = [
    ("Kael", SignupStatus.ATTENDING, "Tank", None, "Crusader"),
    ("Brask", SignupStatus.ATTENDING, "Tank", None, "Guardian"),
    ("Mira", SignupStatus.ATTENDING, "Healer", None, "Seeker"),
    ("Rook", SignupStatus.ATTENDING, "Healer", None, "Oracle"),
    ("Lyra", SignupStatus.ATTENDING, "DPS", None, "Mobilist"),
    ("Thorn", SignupStatus.ATTENDING, "DPS", None, "Predator"),
    ("Sable", SignupStatus.ATTENDING, "DPS", None, "Infiltrator"),
    ("Orin", SignupStatus.ATTENDING, "DPS", None, "Liberator"),
    ("Ash", SignupStatus.TENTATIVE, None, None, None),
    ("Juno", SignupStatus.TENTATIVE, None, None, None),
    ("Vex", SignupStatus.NOT_ATTENDING, None, "Working late", None),
    ("Nyx", SignupStatus.NOT_ATTENDING, None, None, None),
]
"""Made-up members for the busy roster preset."""


@frozen
class Preset:
    """A kind of test event."""

    title: str
    starts_in: timedelta
    closes_before: timedelta | None
    """None leaves the close time unset, like events made before closing existed."""
    roster: bool = False
    description: str | None = None
    posts_in: timedelta | None = None
    """Wait this long before posting it, whatever WGM_EVENT_POST_HOURS says.
    None posts it right away."""


PRESETS = {
    "posts-soon": Preset(
        "Posts soon",
        timedelta(days=2),
        timedelta(minutes=30),
        posts_in=timedelta(minutes=2),
    ),
    "closes-soon": Preset("Closes soon", timedelta(minutes=35), timedelta(minutes=30)),
    "closed": Preset("Already closed", timedelta(minutes=20), timedelta(minutes=30)),
    "busy": Preset(
        "Busy roster",
        timedelta(days=1),
        timedelta(minutes=30),
        roster=True,
        description="We're fighting the Krakens tonight, so bring all you've got!",
    ),
    "old-style": Preset("Old style", timedelta(minutes=40), None),
}


def made_by(ctx: CommandContext, now: datetime) -> str:
    """Who seeded it and when, so test events can be told apart: "Dana 13:25".

    The server nickname is used if there is one; the smoke tests' bot is "smoke".
    """
    member = ctx.interaction.member
    who = (
        (member.nick or member.user.global_name or member.user.username)
        if member
        else ""
    ) or "someone"
    return f"{who} {now.astimezone(ctx.settings.timezone):%H:%M}"


def test_event(
    preset: Preset,
    ctx: CommandContext,
    now: datetime,
    event_type: EventType,
    fact: SharkFact | None,
) -> Event:
    """A test event for a preset, starting relative to `now`.

    Its type is Test and its title says who made it and when, so the post
    reads like "[Test] Busy roster · Dana 13:25".
    """
    starts_at = now + preset.starts_in
    event = Event(
        guild_id=ctx.guild_id,
        title=f"{preset.title} · {made_by(ctx, now)}",
        event_type=event_type,
        description=preset.description,
        shark_fact=fact,
        starts_at=starts_at,
        closes_at=starts_at - preset.closes_before if preset.closes_before else None,
        created_by=ctx.user_id,
    )
    if event.closes_at and event.closes_at <= now:
        # Posted already locked, so the close job has nothing left to do.
        event.closed_post_at = now
    if preset.roster:
        event.signups.extend(
            Signup(
                user_id=f"test-{n}",
                character_name=name,
                status=status,
                role=role,
                reason=reason,
                class_name=class_name,
            )
            for n, (name, status, role, reason, class_name) in enumerate(
                ROSTER, start=1
            )
        )
    return event


async def _seed(ctx: CommandContext, values: dict[str, Any]) -> InteractionResponse:
    preset = PRESETS[str(values["preset"])]
    group = ctx.services(EventServices)
    event_type = await group.types.unlisted(ctx.guild_id, TEST_TYPE, ctx.now)
    fact = await group.facts.pick()
    post_at = ctx.now + preset.posts_in if preset.posts_in else None
    return await post_event(
        ctx, test_event(preset, ctx, ctx.now, event_type, fact), post_at
    )


DEV_SUBCOMMANDS = (
    Subcommand(
        ("event", "seed"),
        "Post a test event (dev mode only)",
        _seed,
        (ADMIN_ROLE,),
        [choice("preset", "Kind of test event", tuple(PRESETS))],
    ),
)
