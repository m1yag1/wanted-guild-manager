"""Static rules and saving a board."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig
from sqlalchemy.ext.asyncio import AsyncSession

from wgm.db.models import Event, Signup, SignupStatus
from wgm.domain.statics.services import (
    BoardError,
    BoardView,
    StaleBoardError,
    StaticPlan,
    StaticServices,
)

A, T, N = SignupStatus.ATTENDING, SignupStatus.TENTATIVE, SignupStatus.NOT_ATTENDING
ROSTER = [  # user, name, status, role, class
    ("1", "Aegis", A, "Tank", "Crusader"),
    ("2", "Lunara", A, "Healer", "Oracle"),
    ("3", "Kael", A, "DPS", "Ranger"),
    ("4", "Ghost", T, "DPS", None),
    ("5", "Nope", N, None, None),
    *[(str(n), f"Dps{n}", A, "DPS", "Ravager") for n in range(6, 12)],
]


async def _event(session: AsyncSession) -> Event:
    event = Event(
        guild_id="g",
        title="Siege",
        starts_at=datetime(2099, 1, 1, tzinfo=UTC),
        created_by="42",
        signups=[
            Signup(user_id=u, character_name=n, status=s, role=r, class_name=c)
            for u, n, s, r, c in ROSTER
        ],
    )
    session.add(event)
    await session.flush()
    await session.refresh(event, ["signups"])
    return event


def _plan(name: str, *members: str, locked: bool = False, id: str = "") -> StaticPlan:
    return StaticPlan(id or str(uuid4()), name, members, locked)


def _layout(view: BoardView) -> dict[str, tuple[str, ...]]:
    return {s.name: s.member_ids for s in view.statics}


@pytest.mark.anyio
async def test_a_new_board_lists_who_can_be_placed(
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    async with db_config.get_session() as session:
        event = await _event(session)
        view = await StaticServices(session).boards.view(event)

    names = [m.name for m in view.members]
    assert names[:4] == ["Aegis", "Lunara", "Kael", "Ghost"]
    assert "Nope" not in names  # not attending
    assert view.members[3].status is T  # tentative members can be placed
    assert view.members[0].class_name == "Crusader"
    assert view.statics == ()
    assert view.version == 0


@pytest.mark.anyio
async def test_saving_stores_statics_in_order_and_bumps_the_version(
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    async with db_config.get_session() as session:
        event = await _event(session)
        boards = StaticServices(session).boards
        saved = await boards.save(
            event,
            [_plan(" Hammerhead ", "1", "2", "3", locked=True), _plan("Mako", "4")],
            version=0,
        )
        again = await boards.view(event)

    assert _layout(saved) == {"Hammerhead": ("1", "2", "3"), "Mako": ("4",)}
    assert saved.statics[0].locked
    assert saved.version == again.version == 1
    assert _layout(again) == _layout(saved)
    assert not again.changed_since_publish


@pytest.mark.anyio
async def test_a_stale_save_is_refused(db_config: SQLAlchemyAsyncConfig) -> None:
    async with db_config.get_session() as session:
        event = await _event(session)
        boards = StaticServices(session).boards
        await boards.save(event, [_plan("Mako", "1")], version=0)

        with pytest.raises(StaleBoardError, match="Another admin"):
            await boards.save(event, [_plan("Mako", "2")], version=0)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("plans", "problem"),
    [
        ([_plan("  ")], "name of 1 to 40"),
        ([_plan("x" * 41)], "name of 1 to 40"),
        ([_plan("Mako", "1", "2", "3", "6", "7", "8", "9")], "more than 6"),
        ([_plan("Mako", "1"), _plan("Tiger", "1")], "**Aegis** is in two statics"),
        ([_plan("Mako", "5")], "Only members signed up"),  # not attending
        ([_plan("Mako", "nobody")], "Only members signed up"),
    ],
)
async def test_boards_that_break_a_rule_are_refused(
    db_config: SQLAlchemyAsyncConfig, plans: list[StaticPlan], problem: str
) -> None:
    async with db_config.get_session() as session:
        event = await _event(session)
        boards = StaticServices(session).boards

        with pytest.raises(BoardError, match=problem.replace("*", r"\*")):
            await boards.save(event, plans, version=0)
        assert (await boards.view(event)).version == 0


@pytest.mark.anyio
async def test_a_locked_static_keeps_its_members_until_unlocked(
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    async with db_config.get_session() as session:
        event = await _event(session)
        boards = StaticServices(session).boards
        first = await boards.save(event, [_plan("Mako", "1", locked=True)], version=0)
        mako = first.statics[0].id

        with pytest.raises(BoardError, match=r"Unlock \*\*Mako\*\*"):
            await boards.save(event, [_plan("Mako", "1", "2", locked=True, id=mako)], 1)
        unlocked = await boards.save(event, [_plan("Mako", "1", "2", id=mako)], 1)
        renamed = await boards.save(
            event, [_plan("Shark", "1", "2", locked=True, id=mako)], 2
        )

    assert _layout(unlocked) == {"Mako": ("1", "2")}
    assert renamed.statics[0].id == mako  # the page's ID is kept
    assert renamed.statics[0].locked


@pytest.mark.anyio
async def test_members_who_withdraw_stay_where_they_were_but_cant_move(
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    async with db_config.get_session() as session:
        event = await _event(session)
        boards = StaticServices(session).boards
        first = await boards.save(event, [_plan("Mako", "3", "6")], version=0)
        mako = first.statics[0].id
        kael = next(s for s in event.signups if s.user_id == "3")
        kael.status, kael.role = SignupStatus.NOT_ATTENDING, None  # as the button does
        dps6 = next(s for s in event.signups if s.user_id == "6")
        await session.delete(dps6)
        await session.flush()
        await session.refresh(event, ["signups"])

        view = await boards.view(event)
        kept = await boards.save(event, [_plan("Mako", "3", "6", id=mako)], 1)
        with pytest.raises(BoardError, match="Only members signed up"):
            await boards.save(event, [_plan("Mako", id=mako), _plan("Tiger", "3")], 2)
        dropped = await boards.save(event, [_plan("Mako", id=mako)], 2)

    withdrawn = {m.name: m for m in view.members if m.withdrawn}
    assert set(withdrawn) == {"Kael", "Dps6"}
    assert withdrawn["Kael"].status is N
    assert withdrawn["Kael"].role is None
    assert withdrawn["Dps6"].status is None  # no answer left at all
    assert _layout(kept) == {"Mako": ("3", "6")}
    assert not any(m.withdrawn for m in dropped.members)


@pytest.mark.anyio
async def test_changes_after_publishing_are_flagged(
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    async with db_config.get_session() as session:
        event = await _event(session)
        services = StaticServices(session)
        await services.boards.save(event, [_plan("Mako", "1")], version=0)
        board = await services.boards.repository.of_event(event.id)
        assert board is not None
        board.published_at = datetime(2099, 1, 1, tzinfo=UTC)
        await session.flush()

        changed = await services.boards.save(
            event, [_plan("Mako", "1", "2")], version=1
        )

    assert changed.changed_since_publish
    assert changed.published_at is not None


@pytest.mark.anyio
async def test_a_page_id_that_isnt_a_uuid_gets_a_new_one(
    db_config: SQLAlchemyAsyncConfig,
) -> None:
    async with db_config.get_session() as session:
        event = await _event(session)
        saved = await StaticServices(session).boards.save(
            event, [_plan("Mako", id="new-1")], version=0
        )

    assert saved.statics[0].id != "new-1"
    assert len(saved.statics[0].id) == 36
