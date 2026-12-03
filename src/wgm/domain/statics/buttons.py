"""Build statics buttons, shown to admins in /wgm event list.

Kept apart from the commands so the event plugin can use it without importing
this plugin's commands, which build on the event plugin.
"""

from typing import Any

from wgm.db.models import Event

PREFIX = "static"
"""custom_id prefix of the Build statics buttons."""
ACTION_ROW, BUTTON, SECONDARY = 1, 2, 2


def uses_statics(event: Event) -> bool:
    """Events of a type with statics turned off, such as Guild Raid, have none."""
    return event.event_type is None or event.event_type.statics


def build_buttons(numbered: list[tuple[int, Event]]) -> list[dict[str, Any]]:
    """Rows of Build statics buttons for /wgm event list, up to 25 events.

    Each is labelled with the event's number in the list, such as
    "3 · Build statics", so events with the same title can be told apart.
    """
    buttons = [
        {
            "type": BUTTON,
            "style": SECONDARY,
            "label": f"{number} · Build statics",
            "custom_id": f"{PREFIX}:{event.id}",
        }
        for number, event in numbered
        if uses_statics(event)
    ][:25]
    return [
        {"type": ACTION_ROW, "components": buttons[i : i + 5]}
        for i in range(0, len(buttons), 5)
    ]
