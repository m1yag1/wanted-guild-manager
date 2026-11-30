"""Data access for the feedback plugin: every query lives here."""

from uuid import UUID

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from attrs import frozen
from sqlalchemy import ColumnElement, func, select

from wgm.db.models import Feedback, FeedbackType


@frozen
class Filter:
    """Which feedback a list shows."""

    type_id: UUID | None = None
    open_only: bool = True
    author_id: str | None = None
    """Only this sender's; None for everyone's (admins)."""


class FeedbackTypeRepository(SQLAlchemyAsyncRepository[FeedbackType]):
    """Each server's kinds of feedback, and the starter rows."""

    model_type = FeedbackType

    async def owned_by(self, guild_id: str | None) -> list[FeedbackType]:
        """A server's types, archived too, oldest first. None: the starters."""
        owner = (
            FeedbackType.guild_id.is_(None)
            if guild_id is None
            else FeedbackType.guild_id == guild_id
        )
        statement = (
            select(FeedbackType)
            .where(owner)
            .order_by(FeedbackType.created_at, FeedbackType.name)
        )
        return list(await self.session.scalars(statement))


class FeedbackRepository(SQLAlchemyAsyncRepository[Feedback]):
    """What members sent."""

    model_type = Feedback

    async def last_number(self, guild_id: str) -> int:
        """The highest feedback number in a server, or 0 before any."""
        statement = select(func.max(Feedback.number)).where(
            Feedback.guild_id == guild_id
        )
        return int(await self.session.scalar(statement) or 0)

    async def page(
        self, guild_id: str, which: Filter, *, offset: int, limit: int
    ) -> tuple[list[Feedback], int]:
        """One page of a server's feedback, newest first, and how many in all."""
        where: list[ColumnElement[bool]] = [Feedback.guild_id == guild_id]
        if which.type_id is not None:
            where.append(Feedback.feedback_type_id == which.type_id)
        if which.open_only:
            where.append(Feedback.done_at.is_(None))
        if which.author_id is not None:
            where.append(Feedback.author_id == which.author_id)
        total = await self.session.scalar(
            select(func.count()).select_from(Feedback).where(*where)
        )
        found = await self.session.scalars(
            select(Feedback)
            .where(*where)
            .order_by(Feedback.number.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(found), int(total or 0)

    async def numbered(self, guild_id: str, number: int) -> Feedback | None:
        """A server's feedback by its number."""
        return await self.session.scalar(
            select(Feedback).where(
                Feedback.guild_id == guild_id, Feedback.number == number
            )
        )
