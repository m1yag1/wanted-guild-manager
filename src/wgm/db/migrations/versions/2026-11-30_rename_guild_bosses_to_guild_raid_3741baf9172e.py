"""rename guild bosses to guild raid

Revision ID: 3741baf9172e
Revises: b766671fcb37
Create Date: 2026-11-30 13:14:54.974403

"""

import warnings

import sqlalchemy as sa
from alembic import op
from advanced_alchemy.types import GUID, DateTimeUTC


# Autogenerate writes these as sa.<Type>. Add any other Advanced Alchemy type a
# model starts using (here and in script.py.mako).
sa.GUID = GUID
sa.DateTimeUTC = DateTimeUTC

# revision identifiers, used by Alembic.
revision = '3741baf9172e'
down_revision = 'b766671fcb37'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        with op.get_context().autocommit_block():
            schema_upgrades()
            data_upgrades()

def downgrade() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        with op.get_context().autocommit_block():
            data_downgrades()
            schema_downgrades()

def schema_upgrades() -> None:
    """schema upgrade migrations go here."""
    pass

def schema_downgrades() -> None:
    """schema downgrade migrations go here."""
    pass

OLD_NAME = "Guild Bosses"
NEW_NAME = "Guild Raid"


def _rename(old: str, new: str) -> None:
    """Rename a type in the starter rows and every server, keeping its id.

    Skips a guild that already has a type called ``new``, so the
    (guild_id, name) unique constraint holds.
    """
    event_type = sa.table(
        "event_type", sa.column("guild_id", sa.String(32)), sa.column("name", sa.String(32))
    )
    taken = event_type.alias("taken")
    op.execute(
        event_type.update()
        .where(event_type.c.name == old)
        .where(
            ~sa.exists().where(
                taken.c.name == new,
                taken.c.guild_id.is_not_distinct_from(event_type.c.guild_id),
            )
        )
        .values(name=new)
    )


def data_upgrades() -> None:
    """Rename Guild Bosses to Guild Raid."""
    _rename(OLD_NAME, NEW_NAME)


def data_downgrades() -> None:
    """Rename Guild Raid back to Guild Bosses."""
    _rename(NEW_NAME, OLD_NAME)
