"""How published statics look in the static check-ins channel.

One Components V2 box: the event, then each static with its members' roles and
classes, and what each static is still missing. Names are plain text, so
publishing never pings anyone.
"""

from typing import TYPE_CHECKING, Any

from wgm.db.models import STATIC_SIZE, SignupStatus

if TYPE_CHECKING:  # services builds posts with this module
    from wgm.domain.statics.services import BoardMember, BoardView, StaticPlan

TEXT, SEPARATOR, CONTAINER = 10, 14, 17
COLOR = 0x0EA5E9
ROLE_ICONS = {"Tank": "🛡️", "Healer": "💚", "DPS": "🗡️"}
TARGETS = {"Tank": 1, "Healer": 1, "DPS": STATIC_SIZE - 2}


def _member_line(member: "BoardMember") -> str:
    """🛡️ **Kael** (Crusader), like the sign-up post: name first, notes after."""
    icon = ROLE_ICONS.get(member.role or "", "▫️")
    status = (
        "withdrew"
        if member.withdrawn
        else "tentative"
        if member.status is SignupStatus.TENTATIVE
        else ""
    )
    notes = [note for note in (member.class_name, status) if note]
    return f"{icon} **{member.name}**" + (f" ({', '.join(notes)})" if notes else "")


def _missing(static: "StaticPlan", members: dict[str, "BoardMember"]) -> str:
    """Missing: Healer, 2 DPS, or Full once it holds 1 tank, 1 healer and 4 DPS."""
    placed = [members[i] for i in static.member_ids if i in members]
    counts = {role: sum(1 for m in placed if m.role == role) for role in TARGETS}
    gaps = [
        role
        if TARGETS[role] - counts[role] == 1
        else f"{TARGETS[role] - counts[role]} {role}"
        for role in TARGETS
        if counts[role] < TARGETS[role]
    ]
    return "Missing: " + ", ".join(gaps) if gaps else "Full"


def statics_components(view: "BoardView", by: str) -> list[dict[str, Any]]:
    """The whole post, as one colored box."""
    members = {m.user_id: m for m in view.members}
    event = view.event
    seconds = int(event.starts_at.timestamp())
    inside: list[dict[str, Any]] = [
        {"type": TEXT, "content": f"## 🦈 Shivers · {event.title}\n<t:{seconds}:F>"},
    ]
    for number, static in enumerate(view.statics, start=1):
        lines = [_member_line(members[i]) for i in static.member_ids if i in members]
        inside += [
            {"type": SEPARATOR, "divider": True, "spacing": 1},
            {
                "type": TEXT,
                "content": "\n".join(
                    [
                        # The team calls statics by number: "### 1. Hammerhead".
                        f"### {number}. {static.name} "
                        f"({len(static.member_ids)}/{STATIC_SIZE})",
                        *(lines or ["Nobody yet"]),
                        f"-# {_missing(static, members)}",
                    ]
                ),
            },
        ]
    if not view.statics:
        inside.append({"type": TEXT, "content": "No statics yet."})
    inside.append({"type": TEXT, "content": f"-# Posted by <@{by}>"})
    return [{"type": CONTAINER, "accent_color": COLOR, "components": inside}]
