"""Run git and gh as the m1yag1-agent GitHub App instead of the repo owner.

`inv github.bot --run "git push -u origin my-branch"` gets a fresh
installation token for this repository only and runs the command with it, so
commits, pushes, pull requests and review replies come from
`m1yag1-agent[bot]`. The token lasts one hour and is never printed or saved.

The app's private key stays in the macOS Keychain (base64 encoded) and only
ever reaches `openssl` through a pipe. Nothing secret lives in this file: the
client ID and bot user ID are public identifiers.
"""

import base64
import json
import os
import re
import subprocess
import time
from collections.abc import Mapping
from http import HTTPStatus

import httpx
from attrs import frozen
from invoke.context import Context
from invoke.exceptions import Exit
from invoke.tasks import task

from tasks.errors import friendly_errors

CLIENT_ID = "Iv23lig2G1KZlyVt7Skw"
BOT_LOGIN = "m1yag1-agent[bot]"
BOT_USER_ID = 362369522
BOT_EMAIL = f"{BOT_USER_ID}+{BOT_LOGIN}@users.noreply.github.com"
KEYCHAIN_SERVICE = "claude-github-app"
KEYCHAIN_ACCOUNT = "private-key"
API = "https://api.github.com"

# GitHub refuses a JWT that expires more than 10 minutes out, and suggests
# backdating it a minute for clock drift.
JWT_BACKDATE = 60
JWT_LIFETIME = 540

# The credential helper reads the token from the environment, so it never
# appears in git's config or in a process listing.
CREDENTIAL_HELPER = (
    '!f() { test "$1" = get && echo username=x-access-token '
    '&& echo "password=$BOT_GH_TOKEN"; }; f'
)


class BotError(RuntimeError):
    """The bot could not get a token."""


def repo_slug(remote_url: str) -> str:
    """Return `owner/repo` from a github.com SSH or HTTPS remote URL.

    Raises:
        BotError: The URL is not a github.com repository.
    """
    match = re.fullmatch(
        r"(?:git@github\.com:|ssh://git@github\.com/|https://github\.com/)"
        r"([^/]+/[^/]+?)(?:\.git)?/?",
        remote_url.strip(),
    )
    if not match:
        raise BotError(f"origin is not a github.com repository: {remote_url}")
    return match.group(1)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def sign_rs256(message: bytes, private_key_pem: bytes) -> bytes:
    """Sign with RS256 through `openssl`, passing the key over a pipe.

    Raises:
        BotError: `openssl` could not sign with the key.
    """
    read_fd, write_fd = os.pipe()
    try:
        with subprocess.Popen(
            ["openssl", "dgst", "-sha256", "-sign", f"/dev/fd/{read_fd}"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            pass_fds=(read_fd,),
        ) as openssl:
            os.close(read_fd)
            read_fd = -1
            with os.fdopen(write_fd, "wb") as key_pipe:
                write_fd = -1
                key_pipe.write(private_key_pem)
            signature, stderr = openssl.communicate(message)
    finally:
        for fd in (read_fd, write_fd):
            if fd >= 0:
                os.close(fd)
    if openssl.returncode != 0:
        raise BotError(f"openssl could not sign: {stderr.decode().strip()}")
    return signature


def make_jwt(private_key_pem: bytes, client_id: str, now: int) -> str:
    """Build the JWT GitHub asks for before it hands out installation tokens."""
    header = _b64url(json.dumps({"typ": "JWT", "alg": "RS256"}).encode())
    claims = {"iat": now - JWT_BACKDATE, "exp": now + JWT_LIFETIME, "iss": client_id}
    payload = _b64url(json.dumps(claims).encode())
    unsigned = f"{header}.{payload}"
    return f"{unsigned}.{_b64url(sign_rs256(unsigned.encode(), private_key_pem))}"


def keychain_private_key() -> bytes:
    """Read the app's private key from the macOS Keychain.

    Raises:
        BotError: The key is not in the Keychain.
    """
    result = subprocess.run(
        [
            "security",
            "find-generic-password",
            "-s",
            KEYCHAIN_SERVICE,
            "-a",
            KEYCHAIN_ACCOUNT,
            "-w",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise BotError(f"no private key in the Keychain under {KEYCHAIN_SERVICE}")
    return base64.b64decode(result.stdout.strip())


@frozen
class GitHubApp:
    """Turns the app's JWT into a token for one repository."""

    client: httpx.Client

    def installation_token(self, jwt: str, slug: str) -> str:
        """Return an installation token limited to `slug`.

        Raises:
            BotError: The app is not installed on the repository, or GitHub
                refused the token.
        """
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {jwt}",
        }
        installation = self.client.get(
            f"{API}/repos/{slug}/installation", headers=headers
        )
        if installation.status_code == HTTPStatus.NOT_FOUND:
            raise BotError(
                f"the app is not installed on {slug}; add it on the app's "
                "Configure page"
            )
        if installation.is_error:
            raise BotError(f"GitHub refused the app: {installation.text}")
        response = self.client.post(
            f"{API}/app/installations/{installation.json()['id']}/access_tokens",
            headers=headers,
            json={"repositories": [slug.split("/", 1)[1]]},
        )
        if response.is_error:
            raise BotError(f"GitHub refused a token for {slug}: {response.text}")
        token: str = response.json()["token"]
        return token

    def covered_repos(self, token: str) -> list[str]:
        """Return the repositories an installation token can reach."""
        response = self.client.get(
            f"{API}/installation/repositories",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"token {token}",
            },
        )
        response.raise_for_status()
        return [repo["full_name"] for repo in response.json()["repositories"]]


def bot_env(base: Mapping[str, str], token: str) -> dict[str, str]:
    """Return `base` changed so git and gh act as the bot for one command.

    Pushes go over HTTPS with the token while fetches keep the remote as it
    is, other credential helpers are skipped, and commits are not signed with
    the owner's personal key.
    """
    env = {
        key: value
        for key, value in base.items()
        if key not in {"GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN"}
        and not key.startswith("GIT_CONFIG_")
    }
    git_config = [
        ("url.https://github.com/.pushInsteadOf", "git@github.com:"),
        ("credential.https://github.com.helper", ""),
        ("credential.https://github.com.helper", CREDENTIAL_HELPER),
        ("commit.gpgsign", "false"),
        ("tag.gpgsign", "false"),
    ]
    env |= {
        "GH_TOKEN": token,
        "BOT_GH_TOKEN": token,
        "GIT_AUTHOR_NAME": BOT_LOGIN,
        "GIT_AUTHOR_EMAIL": BOT_EMAIL,
        "GIT_COMMITTER_NAME": BOT_LOGIN,
        "GIT_COMMITTER_EMAIL": BOT_EMAIL,
        "GIT_CONFIG_COUNT": str(len(git_config)),
    }
    for index, (key, value) in enumerate(git_config):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def token_for_origin(client: httpx.Client) -> tuple[str, str]:
    """Return this checkout's `owner/repo` and a fresh bot token for it.

    Raises:
        BotError: No usable origin, key or installation.
    """
    remote = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
        check=False,
    )
    if remote.returncode != 0:
        raise BotError("this folder has no git origin")
    slug = repo_slug(remote.stdout)
    jwt = make_jwt(keychain_private_key(), CLIENT_ID, int(time.time()))
    return slug, GitHubApp(client).installation_token(jwt, slug)


@task(
    help={
        "run": 'The command to run as the bot, quoted: --run "git push -u origin x".',
        "check": "Only show which repository the token covers.",
    }
)
@friendly_errors
def bot(c: Context, run: str = "", check: bool = False) -> None:
    """Run a git or gh command as m1yag1-agent[bot] instead of the repo owner."""
    if not run and not check:
        raise BotError('pass --run "<command>" or --check')
    with httpx.Client(timeout=30) as client:
        slug, token = token_for_origin(client)
        if check:
            covered = ", ".join(GitHubApp(client).covered_repos(token))
            print(f"{slug} as {BOT_LOGIN}; the token covers {covered}")
            return
    result = c.run(
        run,
        env=bot_env(os.environ, token),
        replace_env=True,
        warn=True,
        in_stream=False,
    )
    if result is not None and not result.ok:
        raise Exit(code=result.exited)
