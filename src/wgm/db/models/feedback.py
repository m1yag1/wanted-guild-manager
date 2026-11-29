"""Feedback members send about the guild or the bot, and its kinds."""

from datetime import datetime

from advanced_alchemy.base import UUIDAuditBase
from advanced_alchemy.types import DateTimeUTC
from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

HINT_LENGTH = 100
"""Discord's limit for the text box's placeholder, where the hint shows."""


class FeedbackType(UUIDAuditBase):
    """A kind of feedback, such as wgm-bug. Admins manage the list.

    Rows without a server are the starter list, added by a migration. A server
    gets its own copy of them the first time it needs its types.
    """

    __tablename__ = "feedback_type"
    __table_args__ = (UniqueConstraint("guild_id", "name"),)

    guild_id: Mapped[str | None] = mapped_column(String(32), index=True)
    """None for the starter rows that new servers copy."""
    name: Mapped[str] = mapped_column(String(32))
    hint: Mapped[str | None] = mapped_column(String(HINT_LENGTH), default=None)
    """Shown in the empty text box, such as how to describe a bug."""
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTimeUTC(timezone=True), default=None
    )
    """When an admin removed it from the list. Feedback that uses it keeps it."""
