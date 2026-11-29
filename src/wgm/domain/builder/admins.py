"""Whether someone on the builder page is still an admin, asked at most once a
minute per person, since the page checks for updates every few seconds."""

import time
from collections.abc import Callable

from attrs import define, field

from wgm.domain.discord.client import DiscordClient
from wgm.domain.discord.permissions import is_admin

ADMIN_CHECK_SECONDS = 60.0


@define
class AdminCheck:
    """Asks Discord, then reuses the answer for `seconds`."""

    discord: DiscordClient
    seconds: float = ADMIN_CHECK_SECONDS
    clock: Callable[[], float] = time.monotonic
    _answers: dict[tuple[str, str], tuple[float, bool]] = field(factory=dict)

    async def allows(self, guild_id: str, user_id: str) -> bool:
        """Whether the user is a WGM admin in the server, at most a minute old."""
        key = (guild_id, user_id)
        cached = self._answers.get(key)
        if cached and self.clock() - cached[0] < self.seconds:
            return cached[1]
        answer = await is_admin(self.discord, guild_id, user_id)
        self._answers[key] = (self.clock(), answer)
        return answer
