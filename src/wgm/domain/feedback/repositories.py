"""Data access for the feedback plugin: every query lives here."""

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import select

from wgm.db.models import FeedbackType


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
