"""Static rules: who can be placed where, and saving a board safely.

The builder page and the slash commands both use these, so the rules live in
one place.
"""

import hashlib
import secrets
from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from attrs import frozen
from sqlalchemy.ext.asyncio import AsyncSession

from wgm.db.models import (
    STATIC_SIZE,
    BuilderLink,
    BuilderSession,
    Event,
    Signup,
    SignupStatus,
    Static,
    StaticBoard,
    StaticMember,
)
from wgm.db.models.static import NAME_LENGTH
from wgm.domain.discord.client import DiscordApiError, DiscordClient
from wgm.domain.statics.post import statics_components
from wgm.domain.statics.repositories import (
    BuilderLinkRepository,
    BuilderSessionRepository,
    StaticBoardRepository,
)

PLACEABLE = (SignupStatus.ATTENDING, SignupStatus.TENTATIVE)
"""Answers that put a member on the builder's list."""


class BoardError(ValueError):
    """A board that breaks a rule; the message says which, for the admin."""


class PublishError(RuntimeError):
    """The statics couldn't be posted; the message says what to do."""


class StaleBoardError(RuntimeError):
    """Someone saved the board since this copy was loaded."""


@frozen
class BoardMember:
    """Someone who can be placed, or was placed and has since withdrawn."""

    user_id: str
    name: str
    role: str | None
    class_name: str | None
    status: SignupStatus | None
    """None when they no longer have an answer at all."""
    withdrawn: bool


@frozen
class StaticPlan:
    """One static as the builder sends or shows it."""

    id: str
    name: str
    member_ids: tuple[str, ...]
    locked: bool = False


@frozen
class BoardView:
    """An event's board: who's signed up and how they're split."""

    event: Event
    members: tuple[BoardMember, ...]
    statics: tuple[StaticPlan, ...]
    version: int
    published_at: datetime | None
    changed_since_publish: bool


def _placeable(event: Event) -> dict[str, Signup]:
    return {s.user_id: s for s in event.signups if s.status in PLACEABLE}


def _members(event: Event, board: StaticBoard) -> tuple[BoardMember, ...]:
    """Everyone signed up, then anyone placed who has withdrawn since."""
    active = _placeable(event)
    answers = {s.user_id: s for s in event.signups}
    members = [
        BoardMember(s.user_id, s.character_name, s.role, s.class_name, s.status, False)
        for s in active.values()
    ]
    for static in board.statics:
        for placed in static.members:
            if placed.user_id in active:
                continue
            answer = answers.get(placed.user_id)
            members.append(
                BoardMember(
                    placed.user_id,
                    placed.character_name,
                    answer.role if answer else None,
                    answer.class_name if answer else None,
                    answer.status if answer else None,
                    True,
                )
            )
    return tuple(members)


def _plans(board: StaticBoard) -> tuple[StaticPlan, ...]:
    return tuple(
        StaticPlan(
            str(static.id),
            static.name,
            tuple(m.user_id for m in static.members),
            static.locked,
        )
        for static in board.statics
    )


def _id(text: str) -> UUID:
    """The page's ID for a static, or a new one if it isn't a UUID."""
    try:
        return UUID(text)
    except ValueError:
        return uuid4()


class StaticBoardService(
    SQLAlchemyAsyncRepositoryService[StaticBoard, StaticBoardRepository]
):
    """Load and save an event's statics."""

    repository_type = StaticBoardRepository

    async def _board(self, event: Event) -> StaticBoard:
        """The event's board, made empty the first time it's asked for."""
        board = await self.repository.of_event(event.id)
        if board is None:
            board = await self.create(StaticBoard(event_id=event.id), auto_refresh=True)
        return board

    async def view(self, event: Event) -> BoardView:
        """What the builder shows for an event."""
        return self._view(event, await self._board(event))

    def _view(self, event: Event, board: StaticBoard) -> BoardView:
        return BoardView(
            event=event,
            members=_members(event, board),
            statics=_plans(board),
            version=board.version,
            published_at=board.published_at,
            changed_since_publish=board.changed_since_publish,
        )

    async def save(
        self, event: Event, plans: Sequence[StaticPlan], version: int
    ) -> BoardView:
        """Replace the event's statics with `plans` and return the new board.

        Args:
            event: The event, with its sign ups.
            plans: Every static, in page order.
            version: The board version the admin started from.

        Raises:
            StaleBoardError: The board was saved by someone else since.
            BoardError: The plans break a rule.
        """
        board = await self._board(event)
        if version != board.version:
            raise StaleBoardError("Another admin changed this board. Reload it.")
        names = self._check(event, board, plans)
        board.statics.clear()
        await self.repository.session.flush()  # free the members before re-adding
        for position, plan in enumerate(plans):
            board.statics.append(
                Static(
                    id=_id(plan.id),
                    name=plan.name.strip(),
                    position=position,
                    locked=plan.locked,
                    members=[
                        StaticMember(
                            event_id=event.id,
                            user_id=user_id,
                            character_name=names[user_id],
                            slot=slot,
                        )
                        for slot, user_id in enumerate(plan.member_ids)
                    ],
                )
            )
        board.version += 1
        board.changed_since_publish = board.published_at is not None
        await self.repository.session.flush()
        await self.repository.session.refresh(board, ["statics"])  # and their members
        return self._view(event, board)

    async def publish(
        self,
        event: Event,
        by: str,
        channel_id: str | None,
        discord: DiscordClient,
        now: datetime,
    ) -> tuple[BoardView, str]:
        """Post the statics in the check-ins channel, or update the last post.

        Returns the board and a link to the post.

        Raises:
            PublishError: No channel is set, or the app can't post there.
        """
        if channel_id is None:
            raise PublishError(
                "Choose where statics are published first: /wgm static channel."
            )
        board = await self._board(event)
        components = statics_components(self._view(event, board), by)
        message_id = None
        if board.message_id and board.channel_id == channel_id:
            try:
                await discord.edit_message(channel_id, board.message_id, components)
                message_id = board.message_id
            except DiscordApiError:
                message_id = None  # deleted: post a new one
        if message_id is None:
            try:
                message_id = await discord.post_message(channel_id, components)
            except DiscordApiError as error:
                raise PublishError(
                    "I couldn't post in the static channel. Check it with /wgm setup."
                ) from error
        board.channel_id, board.message_id = channel_id, message_id
        board.published_at, board.published_by = now, by
        board.changed_since_publish = False
        board.version += 1  # other admins' pages notice
        await self.repository.session.flush()
        link = (
            f"https://discord.com/channels/{event.guild_id}/{channel_id}/{message_id}"
        )
        return self._view(event, board), link

    def _check(
        self, event: Event, board: StaticBoard, plans: Sequence[StaticPlan]
    ) -> dict[str, str]:
        """Check `plans` against the rules; return the names of everyone placed.

        Raises:
            BoardError: The first rule broken.
        """
        active = _placeable(event)
        was = {str(s.id): s for s in board.statics}
        placed_before = {
            m.user_id: (str(s.id), m.character_name)
            for s in board.statics
            for m in s.members
        }
        names: dict[str, str] = {}
        for plan in plans:
            name = plan.name.strip()
            if not 1 <= len(name) <= NAME_LENGTH:
                raise BoardError(
                    f"Give each static a name of 1 to {NAME_LENGTH} characters."
                )
            if len(plan.member_ids) > STATIC_SIZE:
                raise BoardError(f"**{name}** has more than {STATIC_SIZE} members.")
            before = was.get(plan.id)
            if (
                before is not None
                and before.locked
                and plan.locked
                and plan.member_ids != tuple(m.user_id for m in before.members)
            ):
                raise BoardError(f"Unlock **{before.name}** to change it.")
            for user_id in plan.member_ids:
                if user_id in names:
                    raise BoardError(f"**{names[user_id]}** is in two statics.")
                if user_id in active:
                    names[user_id] = active[user_id].character_name
                elif placed_before.get(user_id, ("", ""))[0] == plan.id:
                    names[user_id] = placed_before[user_id][1]  # withdrew; may stay
                else:
                    raise BoardError(
                        "Only members signed up for the event can be placed."
                    )
        return names


LINK_LIFETIME = timedelta(minutes=10)
SESSION_LIFETIME = timedelta(hours=12)


class LinkError(ValueError):
    """The link can't be used; the message says why."""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class BuilderLinkService(
    SQLAlchemyAsyncRepositoryService[BuilderLink, BuilderLinkRepository]
):
    """One-time links that open the builder for one admin and one event."""

    repository_type = BuilderLinkRepository

    async def issue(
        self, guild_id: str, user_id: str, event_id: UUID, now: datetime
    ) -> str:
        """A new link token, good once for `LINK_LIFETIME`. Only its hash is kept."""
        token = secrets.token_urlsafe(32)
        await self.create(
            BuilderLink(
                token_hash=_hash(token),
                guild_id=guild_id,
                user_id=user_id,
                event_id=event_id,
                expires_at=now + LINK_LIFETIME,
            )
        )
        return token

    async def redeem(self, token: str, now: datetime) -> BuilderLink:
        """Use a link: it can't be used again.

        Raises:
            LinkError: The token is unknown, already used or expired.
        """
        link = await self.get_one_or_none(token_hash=_hash(token))
        if link is None or link.used_at is not None:
            raise LinkError(
                "This link isn't valid. Get a new one with /wgm static build."
            )
        if link.expires_at <= now:
            raise LinkError(
                "This link has expired. Get a new one with /wgm static build."
            )
        link.used_at = now
        return await self.update(link)


class BuilderSessionService(
    SQLAlchemyAsyncRepositoryService[BuilderSession, BuilderSessionRepository]
):
    """Admins signed in to the builder page with a one-time link."""

    repository_type = BuilderSessionRepository

    async def start(self, link: BuilderLink, now: datetime) -> str:
        """Sign in the admin a used link was for; returns the cookie's token."""
        token = secrets.token_urlsafe(32)
        await self.create(
            BuilderSession(
                token_hash=_hash(token),
                guild_id=link.guild_id,
                user_id=link.user_id,
                event_id=link.event_id,
                expires_at=now + SESSION_LIFETIME,
            )
        )
        return token

    async def find(self, token: str, now: datetime) -> BuilderSession | None:
        """The live session a cookie's token belongs to, or None."""
        found = await self.get_one_or_none(token_hash=_hash(token))
        return found if found and found.expires_at > now else None

    async def end(self, token: str) -> None:
        """Sign out: the token stops working."""
        await self.delete_where(token_hash=_hash(token))


class StaticServices:
    """The statics services, sharing one database session."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.boards = StaticBoardService(session=session)
        self.links = BuilderLinkService(session=session)
        self.sessions = BuilderSessionService(session=session)
