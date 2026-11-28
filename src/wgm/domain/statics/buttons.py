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
    """Events of a type with statics turned off, such as Guild Bosses, have none."""
    return event.event_type is None or event.event_type.statics


def build_buttons(events: list[Event]) -> list[dict[str, Any]]:
    """Rows of Build statics buttons for /wgm event list, up to 25 events."""
    buttons = [
        {
            "type": BUTTON,
            "style": SECONDARY,
            "label": f"Build statics · {event.title}"[:80],
            "custom_id": f"{PREFIX}:{event.id}",
        }
        for event in events
        if uses_statics(event)
    ][:25]
    return [
        {"type": ACTION_ROW, "components": buttons[i : i + 5]}
        for i in range(0, len(buttons), 5)
    ]
