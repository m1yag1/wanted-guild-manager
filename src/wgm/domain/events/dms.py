"""An event as a direct message: what reminders send to members.

It holds the same sign-up buttons as the post, so members can answer from the
DM. Pressing one redraws the DM with their answer and updates the post.
"""

from datetime import datetime
from typing import Any

from wgm.db.models import Event, Signup
from wgm.domain.events.roster import (
    ACTION_ROW,
    BUTTON_LABELS,
    CHOICES,
    CONTAINER,
    OPEN,
    SEPARATOR,
    TEXT,
    buttons,
    closing_line,
    when,
)

BUTTON, LINK = 2, 5


def post_url(event: Event) -> str:
    """A link to the event's post in its channel."""
    return (
        f"https://discord.com/channels/{event.guild_id}/{event.channel_id}/"
        f"{event.message_id}"
    )


def answer_label(signup: Signup | None) -> str:
    """Attending · DPS, Tentative or Not attending; empty without an answer."""
    if signup is None:
        return ""
    choice = next(
        key
        for key, (status, role) in CHOICES.items()
        if (status, role) == (signup.status, signup.role)
    )
    label = BUTTON_LABELS[choice]
    return f"Attending · {label}" if signup.role else label


def dm_components(
    event: Event, now: datetime, signup: Signup | None
) -> list[dict[str, Any]]:
    """The DM: title, time, the member's answer, sign-up buttons, a link."""
    answer = answer_label(signup)
    status = (
        f"You're down as **{answer}**. Press another button to change it."
        if answer
        else "You haven't answered yet."
    )
    inside = [
        {"type": TEXT, "content": f"## 🦈 [{event.type_name}] {event.title}"},
        {"type": TEXT, "content": f"{when(event.starts_at)}\n{status}"},
        {"type": SEPARATOR, "divider": True, "spacing": 1},
        *buttons(event, now),
        {
            "type": ACTION_ROW,
            "components": [
                {
                    "type": BUTTON,
                    "style": LINK,
                    "label": "Open the post",
                    "url": post_url(event),
                }
            ],
        },
        {"type": TEXT, "content": f"-# {closing_line(event, now)}"},
    ]
    return [{"type": CONTAINER, "accent_color": OPEN, "components": inside}]
