import base64
import json
import subprocess
from pathlib import Path

import httpx
import pytest

from tasks.bot import (
    BOT_EMAIL,
    BOT_LOGIN,
    JWT_BACKDATE,
    JWT_LIFETIME,
    BotError,
    GitHubApp,
    bot_env,
    make_jwt,
    repo_slug,
)

SLUG = "m1yag1/wanted-guild-manager"


def _unb64url(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


@pytest.fixture(scope="module")
def key_pair(tmp_path_factory: pytest.TempPathFactory) -> tuple[bytes, Path]:
    """A throwaway RSA key, and its public half on disk for openssl to verify."""
    folder = tmp_path_factory.mktemp("key")
    private = folder / "private.pem"
    public = folder / "public.pem"
    subprocess.run(
        ["openssl", "genrsa", "-out", private, "2048"], check=True, capture_output=True
    )
    subprocess.run(
        ["openssl", "rsa", "-in", private, "-pubout", "-out", public],
        check=True,
        capture_output=True,
    )
    return private.read_bytes(), public


@pytest.mark.parametrize(
    "url",
    [
        "git@github.com:m1yag1/wanted-guild-manager.git",
        "git@github.com:m1yag1/wanted-guild-manager",
        "https://github.com/m1yag1/wanted-guild-manager.git\n",
        "ssh://git@github.com/m1yag1/wanted-guild-manager.git",
    ],
)
def test_repo_slug_reads_github_remotes(url: str) -> None:
    assert repo_slug(url) == SLUG


def test_repo_slug_refuses_other_hosts() -> None:
    with pytest.raises(BotError, match="not a github.com repository"):
        repo_slug("git@gitlab.com:m1yag1/wanted-guild-manager.git")


def test_jwt_has_githubs_claims_and_a_valid_signature(
    key_pair: tuple[bytes, Path], tmp_path: Path
) -> None:
    private, public = key_pair
    jwt = make_jwt(private, "Iv-test", now=1_000_000)
    header, payload, signature = jwt.split(".")

    assert json.loads(_unb64url(header)) == {"typ": "JWT", "alg": "RS256"}
    assert json.loads(_unb64url(payload)) == {
        "iat": 1_000_000 - JWT_BACKDATE,
        "exp": 1_000_000 + JWT_LIFETIME,
        "iss": "Iv-test",
    }
    assert JWT_LIFETIME < 600
    signature_file = tmp_path / "signature"
    signature_file.write_bytes(_unb64url(signature))
    verified = subprocess.run(
        ["openssl", "dgst", "-sha256", "-verify", public, "-signature", signature_file],
        input=f"{header}.{payload}".encode(),
        capture_output=True,
        check=False,
    )
    assert verified.returncode == 0, verified.stderr


def test_jwt_reports_a_bad_key() -> None:
    with pytest.raises(BotError, match="openssl could not sign"):
        make_jwt(b"not a key", "Iv-test", now=0)


def test_bot_env_acts_as_the_bot_and_keeps_the_rest() -> None:
    env = bot_env(
        {"PATH": "/bin", "GITHUB_TOKEN": "owner", "GIT_CONFIG_COUNT": "9"}, "t0ken"
    )

    assert env["PATH"] == "/bin"
    assert "GITHUB_TOKEN" not in env
    assert env["GH_TOKEN"] == env["BOT_GH_TOKEN"] == "t0ken"
    assert env["GIT_AUTHOR_NAME"] == env["GIT_COMMITTER_NAME"] == BOT_LOGIN
    assert env["GIT_AUTHOR_EMAIL"] == env["GIT_COMMITTER_EMAIL"] == BOT_EMAIL
    config = [
        (env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"])
        for i in range(int(env["GIT_CONFIG_COUNT"]))
    ]
    assert ("commit.gpgsign", "false") in config
    assert ("url.https://github.com/.pushInsteadOf", "git@github.com:") in config
    assert all("t0ken" not in value for _, value in config)


def test_bot_env_gives_git_the_token_over_https(tmp_path: Path) -> None:
    env = bot_env(
        {"PATH": "/usr/bin:/bin:/opt/homebrew/bin", "HOME": str(tmp_path)}, "t0ken"
    )
    filled = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "username=x-access-token" in filled.stdout
    assert "password=t0ken" in filled.stdout


class FakeGitHub:
    """Answers the two calls the token exchange makes."""

    def __init__(self, installed: bool = True) -> None:
        self.installed = installed
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == f"/repos/{SLUG}/installation":
            return (
                httpx.Response(200, json={"id": 42})
                if self.installed
                else httpx.Response(404)
            )
        if path == "/app/installations/42/access_tokens":
            return httpx.Response(201, json={"token": "t0ken"})
        if path == "/installation/repositories":
            return httpx.Response(200, json={"repositories": [{"full_name": SLUG}]})
        return httpx.Response(500)


def test_token_is_limited_to_the_one_repo() -> None:
    github = FakeGitHub()
    app = GitHubApp(httpx.Client(transport=httpx.MockTransport(github)))

    assert app.installation_token("jw.t", SLUG) == "t0ken"
    assert app.covered_repos("t0ken") == [SLUG]
    exchange = github.requests[1]
    assert exchange.headers["Authorization"] == "Bearer jw.t"
    assert json.loads(exchange.content) == {"repositories": ["wanted-guild-manager"]}


def test_token_refused_when_the_app_is_not_installed() -> None:
    app = GitHubApp(
        httpx.Client(transport=httpx.MockTransport(FakeGitHub(installed=False)))
    )

    with pytest.raises(BotError, match="not installed on"):
        app.installation_token("jw.t", SLUG)
