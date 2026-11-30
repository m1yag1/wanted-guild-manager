"""Look at what is running on the droplet: logs and status."""

import time
from collections.abc import Callable
from pathlib import Path

from invoke.context import Context
from invoke.tasks import task

from tasks.config import CONFIG_FILE, ROOT, DropletConfig, Environment
from tasks.discord import (
    API_URL,
    DiscordRest,
    endpoint_report,
    interactions_url,
    secrets_file,
)
from tasks.droplet import INVENTORY, read_ip, ssh_options
from tasks.errors import friendly_errors
from tasks.shell import CommandError, Shell, say
from wgm.lib.settings import load_settings


def ssh_command(
    config: DropletConfig, ip: str, remote: str, ssh: str = "ssh"
) -> list[str]:
    """An ssh command that runs `remote` on the droplet as the deploy user."""
    return [
        ssh,
        "-i", str(config.ssh_key_path),
        *ssh_options(config),
        f"{config.user}@{ip}",
        remote,
    ]  # fmt: skip


# ssh exits with 255 when ssh itself fails, such as a connection reset by a busy
# sshd. Any other code comes from the remote command.
SSH_FAILED = 255


def run_ssh(
    shell: Shell,
    command: list[str],
    *,
    capture: bool = True,
    attempts: int = 4,
    wait: Callable[[float], None] = time.sleep,
) -> str:
    """Run an ssh command, retrying when ssh cannot connect.

    Raises:
        CommandError: The remote command failed, or ssh failed every attempt.
    """
    for attempt in range(1, attempts):
        try:
            return shell.run(command, capture=capture)
        except CommandError as error:
            if error.returncode != SSH_FAILED:
                raise
            say(f"ssh could not connect, retrying ({attempt}/{attempts - 1})")
            wait(5 * attempt)
    return shell.run(command, capture=capture)


def logs_command(env: Environment, service: str, since: str, lines: int) -> str:
    """The remote command that shows an environment's logs.

    Raises:
        ValueError: `service` is not "app" or "nginx".
    """
    if service == "app":
        return f"journalctl -u wgm-{env.name} --since '{since}' --no-pager"
    if service == "nginx":
        prefix = f"/var/log/nginx/wgm-{env.name}"
        return f"tail -n {lines} {prefix}.access.log {prefix}.error.log"
    raise ValueError(f"Unknown service {service!r}; expected 'app' or 'nginx'.")


def status_command(env: Environment, ip: str) -> str:
    """The remote command that reports an environment's health."""
    host = env.hostname(ip)
    return " ; ".join(
        [
            f"echo service: $(systemctl is-active wgm-{env.name})",
            f"echo version: $(cat /opt/wgm/{env.name}/current/VERSION"
            " 2>/dev/null || echo none)",
            f"echo ping: $(curl -fsS http://127.0.0.1:{env.port}/ping || echo failed)",
            f"echo certificate: $(echo | openssl s_client -connect {host}:443"
            f" -servername {host} 2>/dev/null | openssl x509 -noout -enddate"
            " || echo none)",
        ]
    )


HELP = {
    "env": "Environment (default staging).",
    "ssh": "Path to ssh.",
    "config_file": "Settings file (default deploy/droplet.toml).",
    "inventory": "Inventory file (default deploy/ansible/inventories).",
}


@task(
    name="logs",
    help=HELP
    | {
        "service": "app (default) or nginx.",
        "since": "How far back for app logs, such as 1h or 2026-11-26 (default 1h).",
        "lines": "How many nginx log lines (default 200).",
    },
)
@friendly_errors
def logs_task(
    c: Context,
    env: str = "staging",
    service: str = "app",
    since: str = "1h",
    lines: int = 200,
    ssh: str = "ssh",
    config_file: str = str(CONFIG_FILE),
    inventory: str = str(INVENTORY),
) -> None:
    """Show an environment's app or nginx logs."""
    config = DropletConfig.load(Path(config_file))
    environment = config.environment(env)
    since = f"{since} ago" if since[-1:] in "smhd" and since[:-1].isdigit() else since
    remote = logs_command(environment, service, since, lines)
    command = ssh_command(config, read_ip(Path(inventory)), remote, ssh)
    run_ssh(Shell(c), command, capture=False)


@task(
    name="status",
    help=HELP
    | {
        "secrets": "Secrets file (default .env.<env>).",
        "api_url": "Discord API base URL.",
    },
)
@friendly_errors
def status_task(
    c: Context,
    env: str = "staging",
    ssh: str = "ssh",
    config_file: str = str(CONFIG_FILE),
    inventory: str = str(INVENTORY),
    secrets: str = "",
    api_url: str = API_URL,
) -> None:
    """Show an environment's service, version, health, certificate and Discord link."""
    config = DropletConfig.load(Path(config_file))
    environment = config.environment(env)
    ip = read_ip(Path(inventory))
    command = ssh_command(config, ip, status_command(environment, ip), ssh)
    say(run_ssh(Shell(c), command).rstrip())
    discord = load_settings(environ={}, env_file=secrets_file(env, secrets)).discord
    if not discord.bot_token:
        say("discord endpoint: not checked (no bot token)")
        return
    rest = DiscordRest(discord.bot_token, api_url)
    say(endpoint_report(rest, interactions_url(config, env, ip)))


@task(
    name="smoke",
    help={k: v for k, v in HELP.items() if k != "ssh"}
    | {
        "npm": "Path to npm.",
        "install": "Install Playwright's browser first (CI).",
        "secrets": "Secrets file with WGM_SMOKE_SECRET (default .env.<env>).",
    },
)
@friendly_errors
def smoke_task(
    c: Context,
    env: str = "staging",
    npm: str = "npm",
    install: bool = False,
    config_file: str = str(CONFIG_FILE),
    inventory: str = str(INVENTORY),
    secrets: str = "",
) -> None:
    """Run the Playwright tests against an environment's live site (its /demo).

    With WGM_SMOKE_SECRET in the secrets file, they also sign in (dev mode only).
    """
    config = DropletConfig.load(Path(config_file))
    site = f"https://{config.environment(env).hostname(read_ip(Path(inventory)))}"
    web = str(ROOT / "web")
    secret = load_settings(environ={}, env_file=secrets_file(env, secrets)).smoke_secret
    shell = Shell(c, {"WGM_SITE": site, "WGM_SMOKE_SECRET": secret})
    if install:
        shell.run(
            [
                npm,
                "--prefix",
                web,
                "exec",
                "--",
                "playwright",
                "install",
                "--with-deps",
                "chromium",
            ]
        )
    say(f"Smoke testing {site}...")
    shell.run([npm, "--prefix", web, "run", "smoke"], capture=False)
