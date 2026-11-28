"""Data access for statics: every query lives here."""

from uuid import UUID

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import select

from wgm.db.models import BuilderLink, BuilderSession, StaticBoard


class StaticBoardRepository(SQLAlchemyAsyncRepository[StaticBoard]):
    """Each event's board of statics."""

    model_type = StaticBoard

    async def of_event(self, event_id: UUID) -> StaticBoard | None:
        """The event's board, with its statics and their members, if it has one."""
        statement = select(StaticBoard).where(StaticBoard.event_id == event_id)
        return await self.session.scalar(statement)


class BuilderLinkRepository(SQLAlchemyAsyncRepository[BuilderLink]):
    """One-time links to the builder page."""

    model_type = BuilderLink


class BuilderSessionRepository(SQLAlchemyAsyncRepository[BuilderSession]):
    """Signed-in admins on the builder page."""

    model_type = BuilderSession
