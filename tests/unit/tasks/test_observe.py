from pathlib import Path

import pytest
from invoke.context import Context

from tasks.config import ROOT, DropletConfig
from tasks.observe import (
    logs_command,
    logs_task,
    run_ssh,
    smoke_task,
    ssh_command,
    status_command,
    status_task,
)
from tasks.shell import CommandError, Shell
from tests.fixtures.commands import MakeFakeCommand
from tests.fixtures.discord_api import FakeDiscordApi
from tests.fixtures.droplet import IP


def test_ssh_command_uses_the_project_key(config: DropletConfig) -> None:
    command = ssh_command(config, IP, "uptime")

    assert command[:3] == ["ssh", "-i", str(config.ssh_key_path)]
    assert command[-2:] == [f"deploy@{IP}", "uptime"]
    assert "IdentitiesOnly=yes" in command


def test_run_ssh_retries_when_ssh_cannot_connect(
    fake_command: MakeFakeCommand,
) -> None:
    reset = {"code": 255, "stderr": "Connection reset by peer", "first": 2}
    ssh = fake_command("ssh", [("uptime", reset), ("uptime", {"stdout": "up\n"})])
    waits: list[float] = []

    output = run_ssh(Shell(Context()), [str(ssh.path), "uptime"], wait=waits.append)

    assert output == "up\n"
    assert waits == [5, 10]


def test_run_ssh_gives_up_after_the_last_attempt(
    fake_command: MakeFakeCommand,
) -> None:
    ssh = fake_command("ssh", [("", {"code": 255})])

    with pytest.raises(CommandError):
        run_ssh(Shell(Context()), [str(ssh.path)], attempts=3, wait=lambda _: None)

    assert len(ssh.calls()) == 3


def test_run_ssh_does_not_retry_a_failing_remote_command(
    fake_command: MakeFakeCommand,
) -> None:
    ssh = fake_command("ssh", [("", {"code": 1})])

    with pytest.raises(CommandError):
        run_ssh(Shell(Context()), [str(ssh.path)], attempts=3, wait=lambda _: None)

    assert len(ssh.calls()) == 1


def test_app_logs_come_from_journald(config: DropletConfig) -> None:
    command = logs_command(config.environment("staging"), "app", "1h ago", 200)

    assert command == "journalctl -u wgm-staging --since '1h ago' --no-pager"


def test_nginx_logs_come_from_its_files(config: DropletConfig) -> None:
    command = logs_command(config.environment("staging"), "nginx", "", 50)

    assert command == (
        "tail -n 50 /var/log/nginx/wgm-staging.access.log"
        " /var/log/nginx/wgm-staging.error.log"
    )


def test_unknown_log_service(config: DropletConfig) -> None:
    with pytest.raises(ValueError, match="'app' or 'nginx'"):
        logs_command(config.environment("staging"), "db", "", 1)


def test_status_checks_service_version_ping_and_certificate(
    config: DropletConfig,
) -> None:
    command = status_command(config.environment("staging"), IP)

    assert "systemctl is-active wgm-staging" in command
    assert "/opt/wgm/staging/current/VERSION" in command
    assert "http://127.0.0.1:8001/ping" in command
    assert "staging.203-0-113-7.sslip.io:443" in command


@pytest.mark.parametrize(
    ("since", "expected"),
    [("1h", "--since '1h ago'"), ("2026-11-26", "--since '2026-11-26'")],
)
def test_logs_task(
    fake_command: MakeFakeCommand,
    config_file: Path,
    written_inventory: Path,
    since: str,
    expected: str,
) -> None:
    ssh = fake_command("ssh")

    logs_task(
        Context(),
        since=since,
        ssh=str(ssh.path),
        config_file=str(config_file),
        inventory=str(written_inventory),
    )

    assert expected in ssh.args()[0][-1]


def test_status_task_prints_the_report(
    fake_command: MakeFakeCommand,
    discord_api: FakeDiscordApi,
    config_file: Path,
    written_inventory: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ssh = fake_command("ssh", [("systemctl", {"stdout": "service: active\n"})])
    secrets = tmp_path / ".env.staging"
    secrets.write_text("WGM_DISCORD_PUBLIC_KEY=abc\nWGM_DISCORD_BOT_TOKEN=t\n")
    discord_api.responses["GET /applications/@me"] = (
        200,
        {"interactions_endpoint_url": None},
    )

    status_task(
        Context(),
        ssh=str(ssh.path),
        config_file=str(config_file),
        inventory=str(written_inventory),
        secrets=str(secrets),
        api_url=discord_api.url,
    )

    out = capsys.readouterr().out
    assert "service: active" in out
    assert "discord endpoint: not set" in out


def test_status_task_without_a_bot_token(
    fake_command: MakeFakeCommand,
    config_file: Path,
    written_inventory: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ssh = fake_command("ssh")
    secrets = tmp_path / ".env.staging"
    secrets.write_text("WGM_DISCORD_PUBLIC_KEY=abc\n")

    status_task(
        Context(),
        ssh=str(ssh.path),
        config_file=str(config_file),
        inventory=str(written_inventory),
        secrets=str(secrets),
    )

    assert "not checked" in capsys.readouterr().out


@pytest.mark.parametrize("install", [False, True])
def test_smoke_runs_playwright_against_the_live_site(
    fake_command: MakeFakeCommand,
    config_file: Path,
    written_inventory: Path,
    install: bool,
    tmp_path: Path,
) -> None:
    npm = fake_command("npm", env_keys=("WGM_SITE", "WGM_SMOKE_SECRET"))
    secrets = tmp_path / ".env.staging"
    secrets.write_text("WGM_DISCORD_PUBLIC_KEY=abc\nWGM_SMOKE_SECRET=shh\n")

    smoke_task(
        Context(),
        env="staging",
        npm=str(npm.path),
        install=install,
        config_file=str(config_file),
        inventory=str(written_inventory),
        secrets=str(secrets),
    )

    calls = npm.calls()
    web = str(ROOT / "web")
    assert calls[-1]["args"] == ["--prefix", web, "run", "smoke"]
    assert calls[-1]["env"]["WGM_SITE"] == "https://staging.203-0-113-7.sslip.io"
    assert calls[-1]["env"]["WGM_SMOKE_SECRET"] == "shh"
    assert len(calls) == (2 if install else 1)
    if install:
        assert calls[0]["args"][-3:] == ["install", "--with-deps", "chromium"]
