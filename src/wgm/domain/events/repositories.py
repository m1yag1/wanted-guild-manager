"""Data access for the event plugin: every query lives here.

Services hold the event rules and call these. See Advanced Alchemy's
repository pattern.
"""

from datetime import datetime
from uuid import UUID

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import func, select

from wgm.db.models import (
    Event,
    EventType,
    GuildSettings,
    MemberClass,
    SharkFact,
    Signup,
    SignupChange,
)


class EventRepository(SQLAlchemyAsyncRepository[Event]):
    """Events and the questions asked about them."""

    model_type = Event

    async def upcoming(
        self, guild_id: str, now: datetime, *, cancelled: bool = False
    ) -> list[Event]:
        """Events in a server that have not started, soonest first.

        Deleted events are never included, and cancelled ones only on request.
        """
        statement = (
            select(Event)
            .where(
                Event.guild_id == guild_id,
                Event.starts_at > now,
                Event.deleted_at.is_(None),
            )
            .order_by(Event.starts_at)
        )
        if not cancelled:
            statement = statement.where(Event.cancelled_at.is_(None))
        return list(await self.session.scalars(statement))

    async def due_to_lock(self, now: datetime) -> list[Event]:
        """Posted events whose sign-ups have closed but whose post still has buttons."""
        statement = select(Event).where(
            func.coalesce(Event.closes_at, Event.starts_at) <= now,
            Event.closed_post_at.is_(None),
            Event.message_id.is_not(None),
            Event.cancelled_at.is_(None),
            Event.deleted_at.is_(None),
        )
        return list(await self.session.scalars(statement))

    async def due_to_post(self, now: datetime) -> list[Event]:
        """Waiting events whose post time has come and that haven't started,
        soonest start first."""
        statement = (
            select(Event)
            .where(
                Event.post_at <= now,
                Event.starts_at > now,
                Event.message_id.is_(None),
                Event.cancelled_at.is_(None),
                Event.deleted_at.is_(None),
            )
            .order_by(Event.starts_at, Event.created_at)
        )
        return list(await self.session.scalars(statement))

    async def started_before(self, cutoff: datetime) -> list[Event]:
        """Events in any server that started before `cutoff` and aren't deleted."""
        statement = select(Event).where(
            Event.starts_at < cutoff, Event.deleted_at.is_(None)
        )
        return list(await self.session.scalars(statement))

    async def class_counts(self, guild_id: str, role: str) -> dict[str, int]:
        """How often this server's members brought each class in a role."""
        statement = (
            select(Signup.class_name, func.count())
            .join(Event)
            .where(
                Event.guild_id == guild_id,
                Signup.role == role,
                Signup.class_name.is_not(None),
            )
            .group_by(Signup.class_name)
        )
        rows = await self.session.execute(statement)
        return {str(name): int(count) for name, count in rows.all()}


class SignupChangeRepository(SQLAlchemyAsyncRepository[SignupChange]):
    """The history of roster changes."""

    model_type = SignupChange

    async def for_event(self, event_id: UUID) -> list[SignupChange]:
        """Every roster change for an event, oldest first."""
        statement = (
            select(SignupChange)
            .where(SignupChange.event_id == event_id)
            .order_by(SignupChange.created_at)
        )
        return list(await self.session.scalars(statement))

    async def last_reason(self, event_id: UUID, user_id: str) -> str | None:
        """A member's most recent Not attending reason for an event."""
        found: str | None = await self.session.scalar(
            select(SignupChange.reason)
            .where(
                SignupChange.event_id == event_id,
                SignupChange.user_id == user_id,
                SignupChange.reason.is_not(None),
            )
            .order_by(SignupChange.created_at.desc())
            .limit(1)
        )
        return found


class MemberClassRepository(SQLAlchemyAsyncRepository[MemberClass]):
    """The class each member last brought for each role."""

    model_type = MemberClass


class EventTypeRepository(SQLAlchemyAsyncRepository[EventType]):
    """Each server's kinds of event, and the starter rows."""

    model_type = EventType

    async def owned_by(self, guild_id: str | None) -> list[EventType]:
        """A server's types, archived too, oldest first. None: the starters."""
        owner = (
            EventType.guild_id.is_(None)
            if guild_id is None
            else EventType.guild_id == guild_id
        )
        statement = (
            select(EventType)
            .where(owner)
            .order_by(EventType.created_at, EventType.name)
        )
        return list(await self.session.scalars(statement))


class GuildSettingsRepository(SQLAlchemyAsyncRepository[GuildSettings]):
    """Per-server settings."""

    model_type = GuildSettings


class SharkFactRepository(SQLAlchemyAsyncRepository[SharkFact]):
    """Shark facts. 🦈"""

    model_type = SharkFact

    async def random(self) -> SharkFact | None:
        """Any one fact, or None if there are none."""
        found: SharkFact | None = await self.session.scalar(
            select(SharkFact).order_by(func.random()).limit(1)
        )
        return found
