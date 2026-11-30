"""Remove old events after WGM_EVENT_KEEP_DAYS.

Once an event started more than that many days ago, its post is removed from
Discord and the event is soft deleted, like `/wgm event delete`: the row and its
sign ups stay in the database. `deleted_by` stays empty, which says the app
removed it rather than an admin. Unset, events are kept forever.
"""

import logging
from datetime import datetime, timedelta

from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig

from wgm.domain.discord.client import DiscordApiError, DiscordClient
from wgm.domain.events.closing import GONE
from wgm.domain.events.services import EventServices
from wgm.plugins.spec import JobContext

logger = logging.getLogger(__name__)


async def remove_old_events(
    db: SQLAlchemyAsyncConfig, discord: DiscordClient, now: datetime, keep_days: int
) -> int:
    """Remove the posts of events past their keep days. Returns how many."""
    removed = 0
    async with db.get_session() as session:
        events = EventServices(session).events
        for event in await events.started_before(now - timedelta(days=keep_days)):
            if event.message_id:
                try:
                    await discord.delete_message(
                        event.channel_id or "", event.message_id
                    )
                except DiscordApiError as error:
                    if error.status not in GONE:
                        logger.warning("Could not remove event %s: %s", event.id, error)
                        continue
            event.deleted_at = now
            await events.update(event)
            removed += 1
        await session.commit()
    return removed


async def keep_days_job(ctx: JobContext) -> int:
    """The event plugin's job: remove what is past its keep days as of now."""
    return await remove_old_events(
        ctx.db, ctx.discord, ctx.clock(), ctx.config["keep_days"]
    )
