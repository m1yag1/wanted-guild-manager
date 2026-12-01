"""The private class dropdown a member gets after pressing Tank, Healer or DPS.

Pressing the role already brings back the class they last brought in it, so
the message names the class they're down with and pre-selects it. Picking
another class applies it at once. "Other classes" offers the classes the
first dropdown left out, such as Seeker played as DPS. "Confirm <class>"
keeps the pre-selected class and closes the message.

Only one dropdown shows at a time: "Other classes" swaps the message for a
button per role, and each of those for that role's dropdown, with a button
back to the member's own role.

Custom ids: `class:pick:<event>:<role>:<n>` for dropdowns,
`class:ok:<event>:<role>:<class>`, `class:more:<event>:<role>`,
`class:group:<event>:<role>:<group role>` and `class:back:<event>:<role>`.
"""

from typing import Any
from uuid import UUID

from wgm.db.models import Event
from wgm.domain.discord.context import CommandContext, private_reply
from wgm.domain.discord.schemas import (
    InteractionResponse,
    InteractionResponseType,
    MessageData,
    MessageFlags,
)
from wgm.domain.events.classes import WEAPONS, ranked, the_rest
from wgm.domain.events.posts import open_event, update_post
from wgm.domain.events.services import EventServices

PREFIX = "class"
SELECT, BUTTON, ACTION_ROW = 3, 2, 1
PRIMARY, SECONDARY = 1, 2


def _select(
    event: Event, role: str, n: int, names: list[str], *, chosen: str | None = None
) -> dict[str, Any]:
    return {
        "type": ACTION_ROW,
        "components": [
            {
                "type": SELECT,
                "custom_id": f"{PREFIX}:pick:{event.id}:{role}:{n}",
                "placeholder": "Pick your class",
                "options": [
                    {
                        "label": name,
                        "value": name,
                        "description": WEAPONS[name],
                        "default": name == chosen,
                    }
                    for name in names
                ],
            }
        ],
    }


async def class_prompt(ctx: CommandContext, event: Event, role: str) -> MessageData:
    """The private message: a dropdown and Other classes.

    If the member already has a class for this event, it's named,
    pre-selected and gets a Confirm button.
    """
    events = ctx.services(EventServices).events
    shown = ranked(role, await events.class_counts(event.guild_id, role))
    signup = events.signup(event, ctx.user_id)
    current = signup.class_name if signup and signup.role == role else None
    content = (
        f"You're down as **{role}** ({current}) for **{event.title}**. "
        "Pick another to change it."
        if current
        else f"You're down as **{role}** for **{event.title}**. "
        "Which class are you bringing?"
    )
    more = {
        "type": BUTTON,
        "style": SECONDARY,
        "label": "Other classes",
        "custom_id": f"{PREFIX}:more:{event.id}:{role}",
    }
    confirm = {
        "type": BUTTON,
        "style": PRIMARY,
        "label": f"Confirm {current}",
        "custom_id": f"{PREFIX}:ok:{event.id}:{role}:{current}",
    }
    buttons = [confirm, more] if current else [more]
    return MessageData(
        content=content,
        flags=MessageFlags.EPHEMERAL,
        components=[
            _select(event, role, 0, shown, chosen=current),
            {"type": ACTION_ROW, "components": buttons},
        ],
        allowed_mentions={"parse": []},
    )


def _replace(message: MessageData) -> InteractionResponse:
    """Swap the private class message for another, keeping one dropdown."""
    return InteractionResponse(
        type=InteractionResponseType.UPDATE_MESSAGE,
        data=MessageData(content=message.content, components=message.components),
    )


def _other_classes(
    event: Event, role: str, rest: dict[str, list[str]], group: list[str]
) -> MessageData:
    """Buttons for each role's other classes, or one role's classes to pick from.

    Only one dropdown shows at a time, with Back to the role's own classes.
    """
    back = {
        "type": BUTTON,
        "style": SECONDARY,
        "label": f"Back to {role} classes",
        "custom_id": f"{PREFIX}:back:{event.id}:{role}",
    }
    chosen = group[0] if group and group[0] in rest else None
    if chosen is None:
        groups = [
            {
                "type": BUTTON,
                "style": PRIMARY,
                "label": f"{name} classes",
                "custom_id": f"{PREFIX}:group:{event.id}:{role}:{name}",
            }
            for name in rest
        ]
        return MessageData(
            content=f"Which role's classes? You'll still be down as **{role}**.",
            components=[{"type": ACTION_ROW, "components": [*groups, back]}],
        )
    return MessageData(
        content=f"{chosen} classes, to bring as **{role}**:",
        components=[
            _select(event, role, 1, rest[chosen]),
            {"type": ACTION_ROW, "components": [back]},
        ],
    )


def _done(content: str) -> InteractionResponse:
    """Replace the private class message, removing its dropdowns."""
    return InteractionResponse(
        type=InteractionResponseType.UPDATE_MESSAGE,
        data=MessageData(content=content, components=[]),
    )


async def _navigate(
    ctx: CommandContext, event: Event, role: str, action: str, group: list[str]
) -> MessageData:
    if action == "back":
        return await class_prompt(ctx, event, role)
    events = ctx.services(EventServices).events
    shown = ranked(role, await events.class_counts(event.guild_id, role))
    return _other_classes(event, role, the_rest(shown), group)


async def pick_class(ctx: CommandContext) -> InteractionResponse:
    """Answer the dropdown, Confirm or Other classes."""
    data = ctx.interaction.data
    parts = (data.custom_id if data else "").split(":")
    try:
        action, event_id, role = parts[1], UUID(parts[2]), parts[3]
    except (IndexError, ValueError):
        return private_reply("That button isn't one of ours.")
    event = await open_event(ctx, event_id)
    if not isinstance(event, Event):
        return event
    events = ctx.services(EventServices).events
    signup = events.signup(event, ctx.user_id)
    if signup is None or signup.role != role:
        return _done(f"You're not down as {role} for **{event.title}** anymore.")
    if action in ("back", "more", "group"):
        return _replace(await _navigate(ctx, event, role, action, parts[4:]))
    if action == "ok":
        picked = parts[4] if parts[4:] else ""
    else:
        picked = data.values[0] if action == "pick" and data and data.values else ""
    if picked not in WEAPONS:
        return private_reply("That class isn't on the list.")
    event = await events.set_class(event, signup, picked)
    problem = await update_post(ctx, event)
    return _done(
        f"You're down as **{role}** ({picked}) for **{event.title}**.{problem}"
    )
