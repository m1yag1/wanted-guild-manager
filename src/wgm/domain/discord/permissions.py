"""Who may run which /wgm command.

Each command lists the role names allowed to run it; an empty list means
everyone. Members with Discord's Manage Server permission may always run
admin commands, so a server owner can get started before any WGM role exists.
"""

from typing import TYPE_CHECKING

from wgm.domain.discord.client import DiscordApiError

if TYPE_CHECKING:
    from wgm.domain.discord.client import DiscordClient

ADMIN_ROLE = "wgm-admin"
GUILDMATE_ROLE = "wgm-guildmate"
"""Members of the in-game guild, as opposed to everyone in the server.

Event reminders only go to them.
"""
WGM_ROLES = {
    ADMIN_ROLE: "the members who run events",
    GUILDMATE_ROLE: "every member of the in-game guild, so reminders reach them",
}
"""Roles `/wgm setup` creates, with who should get each one."""

ADMINISTRATOR = 1 << 3
MANAGE_GUILD = 1 << 5


def is_server_manager(permissions: str) -> bool:
    """Whether a member's permission bits include Manage Server."""
    return bool(int(permissions or "0") & MANAGE_GUILD)


def may_run(
    allowed_roles: tuple[str, ...],
    member_role_ids: list[str],
    member_permissions: str,
    role_ids_by_name: dict[str, str],
) -> bool:
    """Whether a member may run a command limited to `allowed_roles`."""
    if not allowed_roles or is_server_manager(member_permissions):
        return True
    allowed_ids = {role_ids_by_name.get(name) for name in allowed_roles}
    return any(role_id in allowed_ids for role_id in member_role_ids)


async def is_admin(discord: "DiscordClient", guild_id: str, user_id: str) -> bool:
    """Whether someone is a WGM admin right now: wgm-admin, or Manage Server.

    For places without an interaction to read roles from, such as the builder
    page. Someone who left the server isn't.
    """
    try:
        member = await discord.member(guild_id, user_id)
    except DiscordApiError:
        return False
    roles = await discord.roles(guild_id)
    held = {*member.get("roles", []), guild_id}  # @everyone's ID is the server's
    bits = 0
    for role in roles:
        if role["id"] in held:
            bits |= int(role.get("permissions") or "0")
    if bits & ADMINISTRATOR:
        bits |= MANAGE_GUILD
    names = {role["name"]: role["id"] for role in roles}
    return may_run((ADMIN_ROLE,), list(held), str(bits), names)
