"""ORM models. Import every model here so Alembic sees all tables."""

from wgm.db.models.event import (
    Event,
    EventType,
    MemberClass,
    SharkFact,
    Signup,
    SignupAction,
    SignupChange,
    SignupStatus,
)
from wgm.db.models.guild import (
    DEFAULT_CLOSE_MINUTES,
    GuildSettings,
)

__all__ = [
    "DEFAULT_CLOSE_MINUTES",
    "Event",
    "EventType",
    "MemberClass",
    "SharkFact",
    "GuildSettings",
    "Signup",
    "SignupAction",
    "SignupChange",
    "SignupStatus",
]
