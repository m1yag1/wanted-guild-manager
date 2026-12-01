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
from wgm.db.models.feedback import Feedback, FeedbackReply, FeedbackType
from wgm.db.models.guild import (
    DEFAULT_CLOSE_MINUTES,
    DEFAULT_POST_HOURS,
    GuildSettings,
)
from wgm.db.models.static import (
    STATIC_SIZE,
    BuilderLink,
    BuilderSession,
    Static,
    StaticBoard,
    StaticMember,
)

__all__ = [
    "BuilderLink",
    "BuilderSession",
    "DEFAULT_CLOSE_MINUTES",
    "DEFAULT_POST_HOURS",
    "Event",
    "EventType",
    "Feedback",
    "FeedbackReply",
    "FeedbackType",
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
