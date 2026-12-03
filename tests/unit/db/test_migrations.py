import sqlite3
from pathlib import Path

import pytest
from advanced_alchemy.alembic.commands import AlembicCommands
from advanced_alchemy.extensions.litestar import SQLAlchemyAsyncConfig

from wgm.db.config import database_config


@pytest.fixture
def db_file(tmp_path: Path) -> Path:
    return tmp_path / "migrations.db"


@pytest.fixture
def commands(db_file: Path) -> AlembicCommands:
    return AlembicCommands(
        sqlalchemy_config=database_config(f"sqlite+aiosqlite:///{db_file}")
    )


def _tables(db_file: Path) -> set[str]:
    with sqlite3.connect(db_file) as db:
        rows = db.execute("select name from sqlite_master where type = 'table'")
        return {name for (name,) in rows}


def test_upgrade_creates_the_tables(commands: AlembicCommands, db_file: Path) -> None:
    commands.upgrade()

    assert {"event", "signup", "ddl_version"} <= _tables(db_file)


def test_models_match_the_migrations(commands: AlembicCommands) -> None:
    """Fails when a model changes without a migration (run make-migrations)."""
    commands.upgrade()

    commands.check()


def test_downgrade_removes_the_tables(commands: AlembicCommands, db_file: Path) -> None:
    commands.upgrade()

    commands.downgrade("base")

    assert not {"event", "signup"} & _tables(db_file)


BEFORE_GUILD_RAID = "b766671fcb37"
"""The revision before Guild Bosses became Guild Raid."""


def _type_names(db_file: Path) -> list[tuple[str | None, str]]:
    with sqlite3.connect(db_file) as db:
        rows = db.execute("select guild_id, name from event_type")
        return sorted(rows, key=lambda row: (row[0] or "", row[1]))


def _add_type(db_file: Path, guild_id: str, name: str) -> None:
    with sqlite3.connect(db_file) as db:
        db.execute(
            "insert into event_type (id, guild_id, name, created_at, updated_at)"
            " values (randomblob(16), ?, ?, '2026-11-30', '2026-11-30')",
            (guild_id, name),
        )


def test_guild_bosses_becomes_guild_raid_and_back(
    commands: AlembicCommands, db_file: Path
) -> None:
    """Server 2 already made its own Guild Raid, so its Guild Bosses stays."""
    commands.upgrade(BEFORE_GUILD_RAID)
    _add_type(db_file, "1", "Guild Bosses")
    _add_type(db_file, "2", "Guild Bosses")
    _add_type(db_file, "2", "Guild Raid")

    commands.upgrade()
    upgraded = _type_names(db_file)
    commands.downgrade(BEFORE_GUILD_RAID)
    downgraded = _type_names(db_file)

    starters = [(None, "Boonstone"), (None, "Inter-server"), (None, "Riftstone")]
    assert upgraded == [
        *starters[:1],
        (None, "Guild Raid"),
        *starters[1:],
        (None, "Siege"),
        ("1", "Guild Raid"),
        ("2", "Guild Bosses"),
        ("2", "Guild Raid"),
    ]
    assert downgraded == [
        *starters[:1],
        (None, "Guild Bosses"),
        *starters[1:],
        (None, "Siege"),
        ("1", "Guild Bosses"),
        ("2", "Guild Bosses"),
        ("2", "Guild Raid"),
    ]


BEFORE_EVERY_FEW_WEEKS = "25666298d6e6"
"""The revision before series could repeat every few weeks."""


def test_existing_series_repeat_weekly_from_their_first_week(
    commands: AlembicCommands, db_file: Path
) -> None:
    """The first week is Sat 20:00 Eastern, which is already Sunday in UTC."""
    commands.upgrade(BEFORE_EVERY_FEW_WEEKS)
    with sqlite3.connect(db_file) as db:
        db.execute(
            "insert into event_series (id, guild_id, title, weekday, start_time,"
            " timezone, close_minutes, created_by, created_at, updated_at)"
            " values (zeroblob(16), '1', 'Siege', 5, '20:00:00',"
            " 'America/New_York', 30, '42', '2026-12-01', '2026-12-01')"
        )
        for starts_at in ("2026-12-13 01:00:00+00:00", "2026-12-06 01:00:00+00:00"):
            db.execute(
                "insert into event (id, guild_id, title, starts_at, closes_at,"
                " created_by, series_id, created_at, updated_at) values"
                " (randomblob(16), '1', 'Siege', ?, ?, '42', zeroblob(16),"
                " '2026-12-01', '2026-12-01')",
                (starts_at, starts_at),
            )

    commands.upgrade()

    with sqlite3.connect(db_file) as db:
        row = db.execute("select first_day, every_weeks from event_series").fetchone()
    assert row == ("2026-12-05", 1)


def test_config_points_at_the_packaged_migrations(database_url: str) -> None:
    config: SQLAlchemyAsyncConfig = database_config(database_url)

    assert config.alembic_config.script_location.endswith("wgm/db/migrations")
