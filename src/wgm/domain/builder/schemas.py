"""What the builder page and the API send each other (web/src/api/types.ts)."""

from datetime import datetime

import msgspec

from wgm.domain.events.roster import SignupState


class Camel(msgspec.Struct, rename="camel"):
    """JSON keys in camelCase, as the page's TypeScript uses."""


class SessionIn(Camel):
    """The one-time token from the link the admin opened."""

    token: str


class EventOut(Camel):
    id: str
    title: str
    type: str
    starts_at: datetime
    signups: SignupState
    """waiting (not posted yet), open (the list may still change) or closed."""


class MemberOut(Camel):
    user_id: str
    name: str
    role: str | None
    """Tank, Healer or DPS; None for someone who withdrew with no role left."""
    class_name: str | None
    status: str | None
    """attending or tentative; for withdrawn members, their last answer, if any."""
    withdrawn: bool


class StaticOut(Camel):
    id: str
    name: str
    member_ids: list[str]
    locked: bool


class BoardOut(Camel):
    event: EventOut
    members: list[MemberOut]
    statics: list[StaticOut]
    version: int
    published_at: datetime | None
    changed_since_publish: bool


class StaticIn(Camel):
    id: str
    name: str
    member_ids: list[str]
    locked: bool = False


class BoardIn(Camel):
    """A save: every static, in page order, and the version it started from."""

    statics: list[StaticIn]
    version: int


class PublishOut(Camel):
    """Where the published statics are."""

    message_url: str
    board: BoardOut
