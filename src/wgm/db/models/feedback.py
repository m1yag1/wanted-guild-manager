"""Feedback members send about the guild or the bot, and its kinds."""

from datetime import datetime
from uuid import UUID

from advanced_alchemy.base import UUIDAuditBase
from advanced_alchemy.types import DateTimeUTC
from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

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


TEXT_LENGTH = 1000


class Feedback(UUIDAuditBase):
    """What one member sent, about the guild or the bot.

    Anonymous feedback stores nothing about who sent it, so no one can find
    out later, not even from the database.
    """

    __tablename__ = "feedback"
    __table_args__ = (UniqueConstraint("guild_id", "number"),)

    guild_id: Mapped[str] = mapped_column(String(32), index=True)
    number: Mapped[int]
    """Counts up from 1 in each server, so admins can refer to #12."""
    feedback_type_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("feedback_type.id", ondelete="SET NULL"), default=None
    )
    feedback_type: Mapped[FeedbackType | None] = relationship(lazy="selectin")
    text: Mapped[str] = mapped_column(String(TEXT_LENGTH))
    author_id: Mapped[str | None] = mapped_column(String(32), default=None)
    """Discord user ID of the sender; None when sent anonymously."""
    author_name: Mapped[str | None] = mapped_column(String(64), default=None)
    """The sender's server nickname when they sent it; None when anonymous."""
    done_at: Mapped[datetime | None] = mapped_column(
        DateTimeUTC(timezone=True), default=None
    )
    """When an admin marked it handled. It's kept, off the open list."""
    done_by: Mapped[str | None] = mapped_column(String(32), default=None)
    """Discord user ID of the admin who marked it done."""

    replies: Mapped[list["FeedbackReply"]] = relationship(
        back_populates="feedback",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="FeedbackReply.created_at",
    )

    @property
    def anonymous(self) -> bool:
        """Whether the sender chose not to be named."""
        return self.author_id is None


class FeedbackReply(UUIDAuditBase):
    """An admin's answer to feedback. Its sender sees it in their list."""

    __tablename__ = "feedback_reply"

    feedback_id: Mapped[UUID] = mapped_column(
        ForeignKey("feedback.id", ondelete="CASCADE"), index=True
    )
    feedback: Mapped[Feedback] = relationship(back_populates="replies")
    text: Mapped[str] = mapped_column(String(TEXT_LENGTH))
    by: Mapped[str] = mapped_column(String(32))
    """Discord user ID of the admin who replied."""
    by_name: Mapped[str] = mapped_column(String(64))
    """The admin's server nickname when they replied."""
