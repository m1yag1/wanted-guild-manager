"""The feedback plugin's rules: kinds of feedback, and later the feedback."""

from datetime import datetime

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from attrs import frozen
from sqlalchemy.ext.asyncio import AsyncSession

from wgm.db.models import Feedback, FeedbackReply, FeedbackType
from wgm.db.models.feedback import HINT_LENGTH, TEXT_LENGTH
from wgm.domain.feedback.repositories import (
    FeedbackRepository,
    FeedbackTypeRepository,
    Filter,
)

TYPE_LENGTH = 32


class FeedbackInputError(ValueError):
    """What an admin typed can't be used; the message says why."""


def _named(types: list[FeedbackType], typed: str) -> FeedbackType | None:
    """The type that `typed` names, ignoring case and spaces at the ends."""
    wanted = typed.strip().casefold()
    return next((kind for kind in types if kind.name.casefold() == wanted), None)


class FeedbackTypeService(
    SQLAlchemyAsyncRepositoryService[FeedbackType, FeedbackTypeRepository]
):
    """Each server's kinds of feedback. Removing one archives it."""

    repository_type = FeedbackTypeRepository

    async def _all(self, guild_id: str) -> list[FeedbackType]:
        """Every type the server has had, archived ones too, oldest first.

        A server that has never had any gets a copy of the starter rows.
        """
        found = await self.repository.owned_by(guild_id)
        if not found:
            starters = await self.repository.owned_by(None)
            found = list(
                await self.create_many(
                    [
                        FeedbackType(guild_id=guild_id, name=t.name, hint=t.hint)
                        for t in starters
                    ]
                )
            )
        return found

    async def listed(self, guild_id: str) -> list[FeedbackType]:
        """The server's current kinds of feedback."""
        return [kind for kind in await self._all(guild_id) if kind.archived_at is None]

    async def find(self, guild_id: str, typed: str) -> FeedbackType | None:
        """The listed type that `typed` names, ignoring case, or None."""
        return _named(await self.listed(guild_id), typed)

    async def add(self, guild_id: str, name: str) -> list[FeedbackType]:
        """Put a kind of feedback on the list, or back on it, and return the list.

        Raises:
            FeedbackInputError: The name is blank, too long or already listed.
        """
        name = " ".join(name.split())
        if not name or len(name) > TYPE_LENGTH:
            raise FeedbackInputError(f"Use a name of 1 to {TYPE_LENGTH} characters.")
        every = await self._all(guild_id)
        found = _named(every, name)
        if found is not None and found.archived_at is None:
            raise FeedbackInputError(f"**{name}** is already on the list.")
        if found is None:
            await self.create(FeedbackType(guild_id=guild_id, name=name))
        else:
            found.archived_at = None
            await self.update(found)
        return await self.listed(guild_id)

    async def remove(
        self, guild_id: str, name: str, now: datetime
    ) -> list[FeedbackType]:
        """Archive a kind of feedback and return the list. Its feedback keeps it.

        Raises:
            FeedbackInputError: It isn't on the list.
        """
        found = await self._listed_one(guild_id, name)
        found.archived_at = now
        await self.update(found)
        return await self.listed(guild_id)

    async def set_hint(self, guild_id: str, name: str, hint: str) -> FeedbackType:
        """Change the hint members see for a type; blank or - clears it.

        Raises:
            FeedbackInputError: It isn't on the list, or the hint is too long.
        """
        hint = " ".join(hint.split())
        if len(hint) > HINT_LENGTH:
            raise FeedbackInputError(f"Keep the hint to {HINT_LENGTH} characters.")
        found = await self._listed_one(guild_id, name)
        found.hint = None if hint in ("", "-") else hint
        return await self.update(found)

    async def _listed_one(self, guild_id: str, name: str) -> FeedbackType:
        found = await self.find(guild_id, name)
        if found is None:
            raise FeedbackInputError(f"**{name.strip()}** isn't on the list.")
        return found


@frozen
class Sender:
    """Who sent feedback: their Discord ID and server nickname."""

    user_id: str
    name: str


class FeedbackService(SQLAlchemyAsyncRepositoryService[Feedback, FeedbackRepository]):
    """Feedback members send, numbered per server."""

    repository_type = FeedbackRepository

    async def send(
        self, guild_id: str, kind: FeedbackType, text: str, sender: Sender | None
    ) -> Feedback:
        """Save feedback under the server's next number.

        `sender` None makes it anonymous: nothing about them is stored.

        Raises:
            FeedbackInputError: The text is blank or too long.
        """
        text = text.strip()
        if not text or len(text) > TEXT_LENGTH:
            raise FeedbackInputError(
                f"Write 1 to {TEXT_LENGTH} characters of feedback."
            )
        return await self.create(
            Feedback(
                guild_id=guild_id,
                number=await self.repository.last_number(guild_id) + 1,
                feedback_type=kind,
                text=text,
                author_id=sender.user_id if sender else None,
                author_name=sender.name if sender else None,
            )
        )

    async def page(
        self, guild_id: str, which: Filter, page: int
    ) -> tuple[list[Feedback], int]:
        """Page `page` (from 0) of the feedback `which` picks, and the total."""
        return await self.repository.page(
            guild_id, which, offset=page * PAGE_SIZE, limit=PAGE_SIZE
        )

    async def mark_done(
        self, guild_id: str, number: int, by: str, now: datetime
    ) -> Feedback:
        """Mark feedback handled, keeping it.

        Raises:
            FeedbackInputError: There's no such number, or it's already done.
        """
        found = await self.numbered(guild_id, number)
        if found.done_at is not None:
            raise FeedbackInputError(
                f"#{number} was already marked done "
                f"<t:{int(found.done_at.timestamp())}:R> by <@{found.done_by}>."
            )
        found.done_at, found.done_by = now, by
        return await self.update(found)

    async def numbered(self, guild_id: str, number: int) -> Feedback:
        """A server's feedback by its number.

        Raises:
            FeedbackInputError: There's no such number.
        """
        found = await self.repository.numbered(guild_id, number)
        if found is None:
            raise FeedbackInputError(f"There's no feedback #{number}.")
        return found

    async def reply(self, feedback: Feedback, text: str, by: Sender) -> FeedbackReply:
        """Add an admin's reply to feedback.

        Raises:
            FeedbackInputError: The text is blank or too long.
        """
        text = text.strip()
        if not text or len(text) > TEXT_LENGTH:
            raise FeedbackInputError(f"Write 1 to {TEXT_LENGTH} characters of reply.")
        answer = FeedbackReply(text=text, by=by.user_id, by_name=by.name)
        feedback.replies.append(answer)
        await self.update(feedback)
        return answer


PAGE_SIZE = 5
"""Feedback per list page: with each one's latest reply, a page stays under
Discord's 2000 characters."""


class FeedbackServices:
    """The feedback plugin's services, sharing one database session."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.types = FeedbackTypeService(session=session)
        self.feedback = FeedbackService(session=session)
