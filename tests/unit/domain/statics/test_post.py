"""How published statics read."""

from datetime import UTC, datetime

from wgm.db.models import Event, SignupStatus
from wgm.domain.events.roster import post_text
from wgm.domain.statics.post import statics_components
from wgm.domain.statics.services import BoardMember, BoardView, StaticPlan

A = SignupStatus.ATTENDING


def _member(
    uid: str, role: str | None, cls: str | None = None, **extra: object
) -> BoardMember:
    defaults: dict[str, object] = {"status": A, "withdrawn": False}
    defaults.update(extra)
    return BoardMember(uid, f"P{uid}", role, cls, **defaults)  # type: ignore[arg-type]


def _text(*statics: StaticPlan, members: tuple[BoardMember, ...]) -> str:
    event = Event(
        guild_id="g",
        title="Siege",
        starts_at=datetime(2099, 1, 1, tzinfo=UTC),
        created_by="1",
    )
    view = BoardView(event, members, statics, 1, None, False)
    return post_text(statics_components(view, "42"))


def test_full_and_open_statics() -> None:
    roster = (
        _member("1", "Tank"),
        _member("2", "Healer"),
        *(_member(str(n), "DPS") for n in range(3, 8)),
    )
    full = StaticPlan("a", "Mako", ("1", "2", "3", "4", "5", "6"))
    extra = StaticPlan("b", "Tiger", ("1", "2", "3", "4", "5"))

    text = _text(full, extra, members=roster)

    assert "### 1. Mako (6/6)" in text
    assert "-# Full" in text
    assert "### 2. Tiger (5/6)" in text
    assert "-# Missing: DPS" in text


def test_extra_roles_leave_open_slots_and_withdrawn_members_are_marked() -> None:
    roster = (
        _member("1", "Tank"),
        _member("2", "Tank"),
        _member("3", "Healer"),
        *(_member(str(n), "DPS") for n in range(4, 8)),
        _member("9", None, withdrawn=True, status=None),
    )
    crowded = StaticPlan("a", "Bull", ("1", "2", "3", "4", "5", "6"))
    left = StaticPlan("b", "Reef", ("9",))
    empty = StaticPlan("c", "Thresher", ())

    text = _text(crowded, left, empty, members=roster)

    assert "-# Missing: DPS" in text  # two tanks took a DPS slot
    assert "▫️ **P9** (withdrew)" in text
    assert "### 3. Thresher (0/6)\nNobody yet" in text


def test_a_full_static_with_two_healers_still_shows_the_missing_dps() -> None:
    roster = (
        _member("1", "Tank"),
        _member("2", "Healer"),
        _member("3", "Healer"),
        *(_member(str(n), "DPS") for n in range(4, 7)),
    )
    text = _text(
        StaticPlan("a", "Mako", ("1", "2", "3", "4", "5", "6")), members=roster
    )

    assert "-# Missing: DPS" in text


def test_members_read_like_the_sign_up_post() -> None:
    roster = (
        _member("1", "Healer", "Seeker"),
        _member("2", "DPS", "Mobilist", status=SignupStatus.TENTATIVE),
        _member("3", "Tank"),
    )
    text = _text(StaticPlan("a", "Mako", ("1", "2", "3")), members=roster)

    assert "💚 **P1** (Seeker)" in text
    assert "🗡️ **P2** (Mobilist, tentative)" in text
    assert "🛡️ **P3**\n" in text  # no class yet: just the name
