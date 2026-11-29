"""The builder page's API: sign in with a one-time link, then load and save
the event's statics (ADR 0015).

The session cookie holds a random token; the database keeps its hash, the
admin, the server and the one event it's for. Every request checks the admin
still has the wgm-admin role, so taking the role away cuts access at once.
"""

from datetime import UTC, datetime
from typing import Any

from litestar import Controller, Request, Response, delete, get, post, put
from litestar.datastructures import Cookie, State
from litestar.di import NamedDependency, Provide
from litestar.exceptions import (
    ClientException,
    NotAuthorizedException,
    PermissionDeniedException,
)
from litestar.params import JSONBody
from litestar.status_codes import HTTP_204_NO_CONTENT, HTTP_409_CONFLICT
from sqlalchemy.ext.asyncio import AsyncSession

from wgm.db.models import BuilderSession, Event
from wgm.domain.builder.schemas import (
    BoardIn,
    BoardOut,
    EventOut,
    MemberOut,
    PublishOut,
    SessionIn,
    StaticOut,
)
from wgm.domain.discord.permissions import is_admin
from wgm.domain.events.services import EventServices
from wgm.domain.statics.services import (
    SESSION_LIFETIME,
    BoardError,
    BoardView,
    LinkError,
    PublishError,
    StaleBoardError,
    StaticPlan,
    StaticServices,
)
from wgm.lib.settings import Settings

AnyRequest = Request[Any, Any, State]

COOKIE = "wgm_builder"
CSRF_HEADER = "X-WGM"
"""Changes must carry this header; other sites can't add it to a form post."""


def _now() -> datetime:
    return datetime.now(UTC)


def _require_header(request: AnyRequest) -> None:
    if request.headers.get(CSRF_HEADER) != "1":
        raise PermissionDeniedException(f"Send the {CSRF_HEADER}: 1 header.")


def _cookie(settings: Settings, value: str, max_age: int) -> Cookie:
    return Cookie(
        key=COOKIE,
        value=value,
        path="/api",
        max_age=max_age,
        httponly=True,
        secure=settings.public_url.startswith("https://"),
        samesite="strict",
    )


async def provide_session(
    request: AnyRequest, db_session: NamedDependency[AsyncSession], state: State
) -> BuilderSession:
    """The signed-in admin, or 401 (no session) or 403 (no longer an admin)."""
    token = request.cookies.get(COOKIE, "")
    found = await StaticServices(db_session).sessions.find(token, _now())
    if found is None:
        raise NotAuthorizedException(
            "Open the builder from Discord with /wgm static build."
        )
    if not await is_admin(state.discord, found.guild_id, found.user_id):
        raise PermissionDeniedException("You need the wgm-admin role to build statics.")
    return found


async def _event(db_session: AsyncSession, signed_in: BuilderSession) -> Event:
    event = await EventServices(db_session).events.find(signed_in.event_id)
    if event is None:
        raise NotAuthorizedException("This event is gone. Pick another in Discord.")
    return event


def _out(view: BoardView, now: datetime) -> BoardOut:
    event = view.event
    return BoardOut(
        event=EventOut(
            id=str(event.id),
            title=event.title,
            type=event.type_name,
            starts_at=event.starts_at,
            signups_open=(event.closes_at or event.starts_at) > now,
        ),
        members=[
            MemberOut(
                user_id=m.user_id,
                name=m.name,
                role=m.role,
                class_name=m.class_name,
                status=m.status.value if m.status else None,
                withdrawn=m.withdrawn,
            )
            for m in view.members
        ],
        statics=[
            StaticOut(
                id=s.id, name=s.name, member_ids=list(s.member_ids), locked=s.locked
            )
            for s in view.statics
        ],
        version=view.version,
        published_at=view.published_at,
        changed_since_publish=view.changed_since_publish,
    )


class BuilderApiController(Controller):
    """Sign-in and the board, for the builder page."""

    path = "/api"
    tags = ["Builder"]

    @post("/session", status_code=HTTP_204_NO_CONTENT)
    async def sign_in(
        self,
        data: JSONBody[SessionIn],
        request: AnyRequest,
        state: State,
        db_session: NamedDependency[AsyncSession],
    ) -> Response[None]:
        """Swap a one-time link's token for a session cookie."""
        _require_header(request)
        services = StaticServices(db_session)
        try:
            link = await services.links.redeem(data.token, _now())
        except LinkError as error:
            raise NotAuthorizedException(str(error)) from error
        token = await services.sessions.start(link, _now())
        await db_session.commit()
        cookie = _cookie(state.settings, token, int(SESSION_LIFETIME.total_seconds()))
        return Response(None, cookies=[cookie])

    @delete("/session", status_code=HTTP_204_NO_CONTENT)
    async def sign_out(
        self,
        request: AnyRequest,
        state: State,
        db_session: NamedDependency[AsyncSession],
    ) -> Response[None]:
        """End the session, if there is one."""
        _require_header(request)
        await StaticServices(db_session).sessions.end(request.cookies.get(COOKIE, ""))
        await db_session.commit()
        return Response(None, cookies=[_cookie(state.settings, "", 0)])

    @get("/board", dependencies={"signed_in": Provide(provide_session)})
    async def board(
        self,
        signed_in: NamedDependency[BuilderSession],
        db_session: NamedDependency[AsyncSession],
    ) -> BoardOut:
        """The event's sign-ups and statics."""
        event = await _event(db_session, signed_in)
        view = await StaticServices(db_session).boards.view(event)
        await db_session.commit()
        return _out(view, _now())

    @put("/board", dependencies={"signed_in": Provide(provide_session)})
    async def save(
        self,
        data: JSONBody[BoardIn],
        request: AnyRequest,
        signed_in: NamedDependency[BuilderSession],
        db_session: NamedDependency[AsyncSession],
    ) -> BoardOut:
        """Save every static at once. 409 if someone saved since this copy."""
        _require_header(request)
        event = await _event(db_session, signed_in)
        plans = [
            StaticPlan(s.id, s.name, tuple(s.member_ids), s.locked)
            for s in data.statics
        ]
        try:
            view = await StaticServices(db_session).boards.save(
                event, plans, data.version
            )
        except StaleBoardError as error:
            raise ClientException(str(error), status_code=HTTP_409_CONFLICT) from error
        except BoardError as error:
            raise ClientException(str(error)) from error
        await db_session.commit()
        return _out(view, _now())

    @post("/board/publish", dependencies={"signed_in": Provide(provide_session)})
    async def publish(
        self,
        request: AnyRequest,
        state: State,
        signed_in: NamedDependency[BuilderSession],
        db_session: NamedDependency[AsyncSession],
    ) -> PublishOut:
        """Post the statics in the check-ins channel, or update the last post."""
        _require_header(request)
        event = await _event(db_session, signed_in)
        guild = await EventServices(db_session).guilds.for_guild(event.guild_id)
        try:
            view, link = await StaticServices(db_session).boards.publish(
                event, signed_in.user_id, guild.static_channel_id, state.discord, _now()
            )
        except PublishError as error:
            raise ClientException(str(error)) from error
        await db_session.commit()
        return PublishOut(message_url=link, board=_out(view, _now()))
