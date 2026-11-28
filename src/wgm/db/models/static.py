"""Statics: the 6-person parties members are split into for an event (ADR 0015)."""

from datetime import datetime
from uuid import UUID

from advanced_alchemy.base import UUIDAuditBase
from advanced_alchemy.types import DateTimeUTC
from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

STATIC_SIZE = 6
"""A party in Throne and Liberty holds six."""
NAME_LENGTH = 40


class StaticBoard(UUIDAuditBase):
    """An event's statics as a whole: what the builder page loads and saves."""

    __tablename__ = "static_board"

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("event.id", ondelete="CASCADE"), unique=True
    )
    version: Mapped[int] = mapped_column(default=0, server_default="0")
    """Goes up with each save, so two admins can't overwrite each other."""
    channel_id: Mapped[str | None] = mapped_column(String(32), default=None)
    message_id: Mapped[str | None] = mapped_column(String(32), default=None)
    """The published post in the static check-ins channel."""
    published_at: Mapped[datetime | None] = mapped_column(
        DateTimeUTC(timezone=True), default=None
    )
    published_by: Mapped[str | None] = mapped_column(String(32), default=None)
    """Discord user ID of the admin who last published."""
    changed_since_publish: Mapped[bool] = mapped_column(
        default=False, server_default="0"
    )

    statics: Mapped[list["Static"]] = relationship(
        back_populates="board",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="Static.position",
    )


class Static(UUIDAuditBase):
    """One party, such as Hammerhead."""

    __tablename__ = "static"

    board_id: Mapped[UUID] = mapped_column(
        ForeignKey("static_board.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(NAME_LENGTH))
    position: Mapped[int] = mapped_column(default=0)
    """Its place on the page, left to right."""
    locked: Mapped[bool] = mapped_column(default=False, server_default="0")
    """Finished: nobody moves in or out until an admin unlocks it."""

    board: Mapped[StaticBoard] = relationship(back_populates="statics")
    members: Mapped[list["StaticMember"]] = relationship(
        back_populates="static",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="StaticMember.slot",
    )


class StaticMember(UUIDAuditBase):
    """A member placed in a static. A member is in at most one per event."""

    __tablename__ = "static_member"
    __table_args__ = (UniqueConstraint("event_id", "user_id"),)

    static_id: Mapped[UUID] = mapped_column(
        ForeignKey("static.id", ondelete="CASCADE"), index=True
    )
    event_id: Mapped[UUID] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"))
    """Repeats the board's event, so the database refuses a member in two statics."""
    user_id: Mapped[str] = mapped_column(String(32))
    """Discord user ID."""
    character_name: Mapped[str] = mapped_column(String(64))
    """Kept so a member who withdraws after being placed still shows by name."""
    slot: Mapped[int] = mapped_column(default=0)

    static: Mapped[Static] = relationship(back_populates="members")


class BuilderLink(UUIDAuditBase):
    """A one-time link that opens the builder for an admin (ADR 0015).

    Only a hash of the token is kept, so the table can't be used to sign in.
    """

    __tablename__ = "builder_link"

    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    """SHA-256 of the token, in hex."""
    guild_id: Mapped[str] = mapped_column(String(32))
    user_id: Mapped[str] = mapped_column(String(32))
    """The admin it was made for."""
    event_id: Mapped[UUID] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTimeUTC(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(
        DateTimeUTC(timezone=True), default=None
    )


class BuilderSession(UUIDAuditBase):
    """A signed-in admin on the builder page, for one event.

    Made when a one-time link is used. The browser holds a random token in a
    cookie; only its hash is kept here.
    """

    __tablename__ = "builder_session"

    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    guild_id: Mapped[str] = mapped_column(String(32))
    user_id: Mapped[str] = mapped_column(String(32))
    event_id: Mapped[UUID] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTimeUTC(timezone=True))
