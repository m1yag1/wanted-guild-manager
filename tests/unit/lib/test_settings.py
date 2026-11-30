from pathlib import Path

import attrs
import pytest

from wgm.lib.settings import MissingSettingError, Settings, app_version, load_settings

KEY = "WGM_DISCORD_PUBLIC_KEY"


def test_reads_the_discord_public_key() -> None:
    settings = Settings.from_env({KEY: " abc123 "})

    assert settings.discord.public_key == "abc123"


@pytest.mark.parametrize("env", [{}, {KEY: "  "}])
def test_names_the_missing_variable(env: dict[str, str]) -> None:
    with pytest.raises(MissingSettingError, match=KEY):
        Settings.from_env(env)


def test_loads_values_from_the_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"{KEY}=from-file\n")

    settings = load_settings(environ={}, env_file=env_file)

    assert settings.discord.public_key == "from-file"


def test_environment_variables_win_over_the_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"{KEY}=from-file\n")

    settings = load_settings(environ={KEY: "from-environment"}, env_file=env_file)

    assert settings.discord.public_key == "from-environment"


def test_the_env_file_is_optional(tmp_path: Path) -> None:
    settings = load_settings(
        environ={KEY: "from-environment"}, env_file=tmp_path / "missing.env"
    )

    assert settings.discord.public_key == "from-environment"


def test_ignores_empty_entries_in_the_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"{KEY}\n")

    with pytest.raises(MissingSettingError, match=KEY):
        load_settings(environ={}, env_file=env_file)


def test_reads_the_optional_discord_values() -> None:
    settings = Settings.from_env(
        {
            KEY: "abc",
            "WGM_DISCORD_APPLICATION_ID": "123",
            "WGM_DISCORD_BOT_TOKEN": " token ",
            "WGM_DISCORD_GUILD_ID": "456",
        }
    )

    assert settings.discord.application_id == "123"
    assert settings.discord.bot_token == "token"
    assert settings.discord.guild_id == "456"


def test_optional_discord_values_default_to_empty() -> None:
    settings = Settings.from_env({KEY: "abc"})

    assert settings.discord.bot_token == ""


def test_event_times_default_to_eastern() -> None:
    assert str(Settings.from_env({KEY: "abc"}).timezone) == "America/New_York"


def test_the_time_zone_can_be_changed() -> None:
    settings = Settings.from_env({KEY: "abc", "WGM_TIMEZONE": "Europe/London"})

    assert str(settings.timezone) == "Europe/London"


def test_discord_api_url_can_point_elsewhere() -> None:
    settings = Settings.from_env({KEY: "abc", "WGM_DISCORD_API_URL": "http://x"})

    assert settings.discord.api_url == "http://x"


def test_the_builder_page_is_inside_the_package_unless_moved() -> None:
    default = Settings.from_env({KEY: "abc"}).web_dir
    moved = Settings.from_env({KEY: "abc", "WGM_WEB_DIR": "/srv/web"}).web_dir

    assert default.parts[-2:] == ("wgm", "web")
    assert moved == Path("/srv/web")


def test_the_version_file_is_in_the_working_directory_unless_moved() -> None:
    default = Settings.from_env({KEY: "abc"}).version_file
    moved = Settings.from_env({KEY: "abc", "WGM_VERSION_FILE": "/srv/V"}).version_file

    assert default == Path("VERSION")
    assert moved == Path("/srv/V")


def test_an_empty_version_file_is_unknown(tmp_path: Path) -> None:
    version = tmp_path / "VERSION"
    version.write_text("\n")

    settings = attrs.evolve(Settings.from_env({KEY: "abc"}), version_file=version)

    assert app_version(settings) == "unknown"
