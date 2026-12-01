"""Per-server settings that admins change with /wgm config."""

from advanced_alchemy.base import UUIDAuditBase
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

DEFAULT_CLOSE_MINUTES = 30
DEFAULT_POST_HOURS = 24


class GuildSettings(UUIDAuditBase):
    """Settings for one Discord server."""

    __tablename__ = "guild_settings"

    guild_id: Mapped[str] = mapped_column(String(32), unique=True)
    event_channel_id: Mapped[str | None] = mapped_column(String(32), default=None)
    """Where event posts go. Unset: the channel the command ran in."""
    close_minutes: Mapped[int] = mapped_column(
        default=DEFAULT_CLOSE_MINUTES, server_default=str(DEFAULT_CLOSE_MINUTES)
    )
    """Sign-ups close this many minutes before an event starts."""
    post_hours: Mapped[int] = mapped_column(
        default=DEFAULT_POST_HOURS, server_default=str(DEFAULT_POST_HOURS)
    )
    """Events are posted this many hours before they start. 0: right away."""
    post_earliest: Mapped[int | None] = mapped_column(default=None)
    """No posts before this time of day, in minutes after midnight in the bot's
    time zone, such as 540 for 09:00. Unset: any time of day."""
    static_channel_id: Mapped[str | None] = mapped_column(String(32), default=None)
    """Where published statics go: the static check-ins channel."""
