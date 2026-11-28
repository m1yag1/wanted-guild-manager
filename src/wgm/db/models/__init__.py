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
from wgm.db.models.static import (
    STATIC_SIZE,
    BuilderLink,
    Static,
    StaticBoard,
    StaticMember,
)

__all__ = [
    "BuilderLink",
    "DEFAULT_CLOSE_MINUTES",
    "Event",
    "EventType",
    "MemberClass",
    "STATIC_SIZE",
    "SharkFact",
    "Static",
    "StaticBoard",
    "StaticMember",
    "GuildSettings",
    "Signup",
    "SignupAction",
    "SignupChange",
    "SignupStatus",
]
