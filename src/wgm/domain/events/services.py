"""Event rules and storage."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from attrs import frozen
from sqlalchemy.ext.asyncio import AsyncSession

from wgm.db.models import (
    DEFAULT_CLOSE_MINUTES,
    DEFAULT_POST_HOURS,
    Event,
    EventType,
    GuildSettings,
    MemberClass,
    SharkFact,
    Signup,
    SignupAction,
    SignupChange,
    SignupStatus,
)
from wgm.domain.events.repositories import (
    EventRepository,
    EventTypeRepository,
    GuildSettingsRepository,
    MemberClassRepository,
    SharkFactRepository,
    SignupChangeRepository,
)

TYPE_LENGTH = 32
"""The longest event type name."""
MAX_CLOSE_MINUTES = 7 * 24 * 60
"""Sign-ups can close at most a week before the start."""
MAX_POST_HOURS = 7 * 24
"""Events can be posted at most a week before the start."""


class EventInputError(ValueError):
    """The manager typed something we cannot use; the message says what."""


def parse_start(day: str, clock: str, zone: ZoneInfo, now: datetime) -> datetime:
    """Turn a typed date and time in `zone` into a UTC datetime in the future.

    Args:
        day: Like 2026-12-05.
        clock: 24-hour time like 20:00.
        zone: The guild's time zone.
        now: The current time, to reject past events.

    Raises:
        EventInputError: The date or time is malformed or in the past.
    """
    try:
        local = datetime.combine(
            date.fromisoformat(day.strip()), time.fromisoformat(clock.strip())
        )
    except ValueError:
        raise EventInputError(
            "Use a date like 2026-12-05 and a 24-hour time like 20:00."
        ) from None
    starts_at = local.replace(tzinfo=zone).astimezone(UTC)
    if starts_at <= now:
        raise EventInputError("That time has already passed.")
    return starts_at


def closing_time(starts_at: datetime, minutes: int, now: datetime) -> datetime:
    """When sign-ups close: `minutes` before the start, which must be later than now.

    Raises:
        EventInputError: Sign-ups would already be closed.
    """
    closes_at = starts_at - timedelta(minutes=minutes)
    if closes_at <= now:
        raise EventInputError(
            f"Sign-ups would close {minutes} minutes before the start, which has "
            "already passed. Use a later start or a smaller `close`."
        )
    return closes_at


def parse_clock(clock: str) -> int:
    """A 24-hour time like 09:00 as minutes after midnight.

    Raises:
        EventInputError: It isn't a time like 09:00.
    """
    try:
        moment = time.fromisoformat(clock.strip())
    except ValueError:
        raise EventInputError("Use a 24-hour time like 09:00.") from None
    return moment.hour * 60 + moment.minute


def show_clock(minutes: int) -> str:
    """540 -> "09:00"."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def post_time(event: Event, settings: GuildSettings, zone: ZoneInfo) -> datetime | None:
    """When the event should be posted, or None to post it right away.

    That's `post_hours` before the start. If that's earlier in the day than
    `post_earliest`, it moves to `post_earliest` that same day, unless that
    would be after sign-ups close.
    """
    if not settings.post_hours:
        return None
    due = event.starts_at - timedelta(hours=settings.post_hours)
    if settings.post_earliest is None:
        return due
    local = due.astimezone(zone)
    earliest = time(settings.post_earliest // 60, settings.post_earliest % 60)
    if local.time() >= earliest:
        return due
    moved = datetime.combine(local.date(), earliest, zone).astimezone(UTC)
    return moved if moved < (event.closes_at or event.starts_at) else due


@frozen
class Answer:
    """A member's answer for an event, and who gave it."""

    user_id: str
    name: str
    status: SignupStatus
    role: str | None
    by: str
    """The member themselves, or the admin who set it."""
    reason: str | None = None
    class_name: str | None = None
    """Set by an admin; members pick theirs after answering."""


@frozen
class NewTimes:
    """What an edit changes about when an event happens. None keeps it."""

    day: str | None = None
    clock: str | None = None
    close: int | None = None
    """Minutes before the start that sign-ups close."""


def reschedule(event: Event, new: NewTimes, zone: ZoneInfo, now: datetime) -> None:
    """Move an event's start and close times. Missing parts stay as they are.

    Moving the start keeps the same gap before sign-ups close unless `close`
    gives a new one. Sign-ups that are still open must stay open. Sign-ups that
    already closed may stay closed, or reopen when the close moves later.

    Raises:
        EventInputError: The new times are malformed, already passed, or would
            close sign-ups that are open now.
    """
    local = event.starts_at.astimezone(zone)
    starts_at = event.starts_at
    if new.day is not None or new.clock is not None:
        starts_at = parse_start(
            new.day or local.date().isoformat(),
            new.clock or f"{local:%H:%M}",
            zone,
            now,
        )
    gap = event.starts_at - (event.closes_at or event.starts_at)
    minutes = new.close if new.close is not None else int(gap.total_seconds() // 60)
    closes_at = starts_at - timedelta(minutes=minutes)
    was_open = now < (event.closes_at or event.starts_at)
    if was_open:
        closes_at = closing_time(starts_at, minutes, now)
    event.starts_at, event.closes_at = starts_at, closes_at
    if closes_at > now:
        event.closed_post_at = None


class EventService(SQLAlchemyAsyncRepositoryService[Event, EventRepository]):
    """Event rules: answers, classes, the roster history."""

    repository_type = EventRepository

    @property
    def _history(self) -> SignupChangeRepository:
        return SignupChangeRepository(session=self.repository.session)

    @property
    def _classes(self) -> MemberClassRepository:
        return MemberClassRepository(session=self.repository.session)

    async def upcoming(
        self, guild_id: str, now: datetime, *, cancelled: bool = False
    ) -> list[Event]:
        """Events in a server that have not started, soonest first."""
        return await self.repository.upcoming(guild_id, now, cancelled=cancelled)

    async def due_to_lock(self, now: datetime) -> list[Event]:
        """Posted events whose sign-ups have closed but whose post still has buttons."""
        return await self.repository.due_to_lock(now)

    async def started_before(self, cutoff: datetime) -> list[Event]:
        """Events that started before `cutoff` and aren't deleted, in any server."""
        return await self.repository.started_before(cutoff)

    async def class_counts(self, guild_id: str, role: str) -> dict[str, int]:
        """How often this server's members brought each class in a role."""
        return await self.repository.class_counts(guild_id, role)

    async def find(self, event_id: UUID) -> Event | None:
        """An event by ID, with its sign ups. Deleted events aren't found."""
        return await self.get_one_or_none(id=event_id, deleted_at=None)

    async def in_guild(self, event_id: str, guild_id: str) -> Event | None:
        """An event in this server by its ID as text, or None."""
        try:
            found = await self.find(UUID(event_id))
        except ValueError:
            return None
        return found if found and found.guild_id == guild_id else None

    def signup(self, event: Event, user_id: str) -> Signup | None:
        """A member's current answer for an event, if any."""
        return next((s for s in event.signups if s.user_id == user_id), None)

    async def set_answer(self, event: Event, answer: Answer, now: datetime) -> Event:
        """Record a member's answer, replacing any earlier one, and log it.

        New answers and status or role changes after sign-ups close are marked
        late. Changing only the class keeps the late mark as it was.
        """
        closed = now >= (event.closes_at or event.starts_at)
        current = self.signup(event, answer.user_id)
        action = SignupAction.CHANGED
        if current is None:
            action = SignupAction.ADDED
            current = Signup(user_id=answer.user_id)
            event.signups.append(current)
        changed = (current.status, current.role) != (answer.status, answer.role)
        late = closed if changed else current.late
        if current.role != answer.role:
            current.class_name = None
        current.character_name, current.status, current.role = (
            answer.name,
            answer.status,
            answer.role,
        )
        if answer.class_name:
            await self._use_class(event, current, answer.class_name)
        current.reason = answer.reason
        current.changed_by, current.late = answer.by, late
        await self._log(event, current, action, answer.by, late)
        return await self.update(event)

    async def remove_answer(
        self, event: Event, user_id: str, by: str, now: datetime
    ) -> Event:
        """Take a member off the roster and log it. Does nothing if not on it."""
        current = self.signup(event, user_id)
        if current is not None:
            event.signups.remove(current)
            late = now >= (event.closes_at or event.starts_at)
            await self._log(event, current, SignupAction.REMOVED, by, late)
        return await self.update(event)

    async def set_class(self, event: Event, signup: Signup, class_name: str) -> Event:
        """Record the class a signed-up member is bringing, and remember it."""
        await self._use_class(event, signup, class_name)
        return await self.update(event)

    async def last_class(self, guild_id: str, user_id: str, role: str) -> str | None:
        """The class a member last brought in a role in this server."""
        found = await self._classes.get_one_or_none(
            guild_id=guild_id, user_id=user_id, role=role
        )
        return found.class_name if found else None

    async def last_reason(self, event: Event, user_id: str) -> str | None:
        """The member's most recent Not attending reason for this event."""
        return await self._history.last_reason(event.id, user_id)

    async def history(self, event: Event) -> list[SignupChange]:
        """Every roster change for an event, oldest first."""
        return await self._history.for_event(event.id)

    async def _use_class(self, event: Event, signup: Signup, class_name: str) -> None:
        signup.class_name = class_name
        role = signup.role or ""
        remembered = await self._classes.get_one_or_none(
            guild_id=event.guild_id, user_id=signup.user_id, role=role
        )
        if remembered is None:
            await self._classes.add(
                MemberClass(
                    guild_id=event.guild_id,
                    user_id=signup.user_id,
                    role=role,
                    class_name=class_name,
                )
            )
        else:
            remembered.class_name = class_name

    async def _log(
        self,
        event: Event,
        signup: Signup,
        action: SignupAction,
        by: str,
        late: bool,  # noqa: FBT001
    ) -> None:
        removed = action is SignupAction.REMOVED
        await self._history.add(
            SignupChange(
                event_id=event.id,
                user_id=signup.user_id,
                character_name=signup.character_name,
                action=action,
                status=None if removed else signup.status,
                role=None if removed else signup.role,
                reason=None if removed else signup.reason,
                changed_by=by,
                late=late,
            )
        )


class GuildSettingsService(
    SQLAlchemyAsyncRepositoryService[GuildSettings, GuildSettingsRepository]
):
    """Stores per-server settings."""

    repository_type = GuildSettingsRepository

    async def for_guild(self, guild_id: str) -> GuildSettings:
        """A server's settings, with defaults if never changed."""
        found = await self.get_one_or_none(guild_id=guild_id)
        return found or GuildSettings(
            guild_id=guild_id,
            close_minutes=DEFAULT_CLOSE_MINUTES,
            post_hours=DEFAULT_POST_HOURS,
        )

    async def _change(self, guild_id: str, **values: Any) -> GuildSettings:
        settings = await self.get_one_or_none(guild_id=guild_id)
        if settings is None:
            return await self.create(GuildSettings(guild_id=guild_id, **values))
        for name, value in values.items():
            setattr(settings, name, value)
        return await self.update(settings)

    async def set_event_channel(self, guild_id: str, channel_id: str) -> GuildSettings:
        """Choose where event posts go."""
        return await self._change(guild_id, event_channel_id=channel_id)

    async def set_static_channel(self, guild_id: str, channel_id: str) -> GuildSettings:
        """Choose where published statics go."""
        return await self._change(guild_id, static_channel_id=channel_id)

    async def set_close_minutes(self, guild_id: str, minutes: int) -> GuildSettings:
        """Choose how long before the start sign-ups close, for new events."""
        return await self._change(guild_id, close_minutes=minutes)

    async def set_post_time(
        self, guild_id: str, hours: int, earliest: int | None
    ) -> GuildSettings:
        """Choose how long before the start events are posted, and how early
        in the day (minutes after midnight, None for any time)."""
        return await self._change(guild_id, post_hours=hours, post_earliest=earliest)


def _named(types: list[EventType], typed: str) -> EventType | None:
    """The type that `typed` names, ignoring case and spaces at the ends."""
    wanted = typed.strip().casefold()
    return next((kind for kind in types if kind.name.casefold() == wanted), None)


class EventTypeService(
    SQLAlchemyAsyncRepositoryService[EventType, EventTypeRepository]
):
    """Each server's kinds of event. Removing one archives it."""

    repository_type = EventTypeRepository

    async def _all(self, guild_id: str) -> list[EventType]:
        """Every type the server has had, archived ones too, oldest first.

        A server that has never had any gets a copy of the starter rows.
        """
        found = await self.repository.owned_by(guild_id)
        if not found:
            starters = await self.repository.owned_by(None)
            found = list(
                await self.create_many(
                    [
                        EventType(guild_id=guild_id, name=t.name, statics=t.statics)
                        for t in starters
                    ]
                )
            )
        return found

    async def listed(self, guild_id: str) -> list[EventType]:
        """The server's current kinds of event."""
        return [kind for kind in await self._all(guild_id) if kind.archived_at is None]

    async def find(self, guild_id: str, typed: str) -> EventType | None:
        """The listed type that `typed` names, ignoring case, or None."""
        return _named(await self.listed(guild_id), typed)

    async def add(self, guild_id: str, name: str) -> list[EventType]:
        """Put a kind of event on the list, or back on it, and return the list.

        Raises:
            EventInputError: The name is blank, too long or already listed.
        """
        name = " ".join(name.split())
        if not name or len(name) > TYPE_LENGTH:
            raise EventInputError(f"Use a name of 1 to {TYPE_LENGTH} characters.")
        every = await self._all(guild_id)
        found = _named(every, name)
        if found is not None and found.archived_at is None:
            raise EventInputError(f"**{name}** is already on the list.")
        if found is None:
            await self.create(EventType(guild_id=guild_id, name=name))
        else:
            found.archived_at = None
            await self.update(found)
        return await self.listed(guild_id)

    async def remove(self, guild_id: str, name: str, now: datetime) -> list[EventType]:
        """Archive a kind of event and return the list. Its events keep it.

        Raises:
            EventInputError: It isn't on the list.
        """
        found = await self.find(guild_id, name)
        if found is None:
            raise EventInputError(f"**{name.strip()}** isn't on the list.")
        found.archived_at = now
        await self.update(found)
        return await self.listed(guild_id)

    async def set_statics(self, guild_id: str, name: str, on: bool) -> EventType:
        """Turn statics (6-person parties) on or off for a listed type.

        Raises:
            EventInputError: It isn't on the list.
        """
        found = await self.find(guild_id, name)
        if found is None:
            raise EventInputError(f"**{name.strip()}** isn't on the list.")
        found.statics = on
        return await self.update(found)

    async def unlisted(self, guild_id: str, name: str, now: datetime) -> EventType:
        """A type that's kept off the list, made archived if it's missing.

        Test events use one called Test, so it never shows up for admins.
        """
        found = _named(await self._all(guild_id), name)
        if found is None:
            found = await self.create(
                EventType(guild_id=guild_id, name=name, archived_at=now)
            )
        return found


class SharkFactService(
    SQLAlchemyAsyncRepositoryService[SharkFact, SharkFactRepository]
):
    """Shark facts for posts without a description. 🦈"""

    repository_type = SharkFactRepository

    async def pick(self) -> SharkFact | None:
        """A random fact for a new event, or None if there are none."""
        return await self.repository.random()


class EventServices:
    """The event plugin's services, sharing one database session.

    Built once per interaction (see `CommandContext.services`) or per job run.
    Advanced Alchemy 1.13 adds `ServiceGroup` for this; it isn't stable yet.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.events = EventService(session=session)
        self.types = EventTypeService(session=session)
        self.guilds = GuildSettingsService(session=session)
        self.facts = SharkFactService(session=session)
