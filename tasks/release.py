"""Start a release (ADR 0019).

`inv release.start` bumps the version, adds it to CHANGELOG.md and opens a
`chore(release): vX.Y.Z` pull request from a `release/vX.Y.Z` branch. Merging it
deploys staging as usual; once that passes, Deploy staging tags the commit and
starts Deploy production on the tag.
"""

from collections.abc import Callable
from pathlib import Path

from invoke.context import Context
from invoke.tasks import task

from tasks.config import ROOT
from tasks.errors import friendly_errors
from tasks.shell import Shell, say

Echo = Callable[[str], None]

CHANGELOG = ROOT / "CHANGELOG.md"


class ReleaseError(RuntimeError):
    """The release can't be started from here."""


def start(
    shell: Shell,
    changelog: Path,
    version: str,
    echo: Echo,
    *,
    git: str = "git",
    gh: str = "gh",
    cliff: str = "git-cliff",
) -> str:
    """Open the release pull request and return its version.

    Args:
        version: Such as v0.2.0; empty means let git-cliff pick it from the
            Conventional Commits since the last tag.

    Raises:
        ReleaseError: There are uncommitted changes.
    """
    if shell.run([git, "status", "--porcelain"]).strip():
        raise ReleaseError("Commit or stash your changes first.")
    shell.run([git, "fetch", "origin", "main"])
    version = version or shell.run([cliff, "--bumped-version"]).strip()
    branch = f"release/{version}"
    title = f"chore(release): {version}"
    shell.run([git, "switch", "--create", branch, "origin/main"])
    # Prepend only this release, so earlier entries stay as they were written.
    shell.run([cliff, "--unreleased", "--tag", version, "--prepend", str(changelog)])
    notes = shell.run([cliff, "--tag", version, "--unreleased", "--strip", "all"])
    shell.run([git, "add", str(changelog)])
    shell.run([git, "commit", "--message", title])
    shell.run([git, "push", "--set-upstream", "origin", branch])
    url = shell.run(
        [
            gh, "pr", "create", "--base", "main", "--head", branch,
            "--title", title, "--body", notes,
        ]
    ).strip()  # fmt: skip
    echo(f"Opened {url}")
    echo("Merging it deploys staging, then production once staging passes.")
    return version


@task(
    name="start",
    help={
        "version": "Version such as v0.2.0 (default: picked from the commits).",
        "changelog": "Changelog file (default CHANGELOG.md).",
        "git": "Path to git.",
        "gh": "Path to gh.",
        "cliff": "Path to git-cliff.",
    },
)
@friendly_errors
def start_task(
    c: Context,
    version: str = "",
    changelog: str = str(CHANGELOG),
    git: str = "git",
    gh: str = "gh",
    cliff: str = "git-cliff",
) -> None:
    """Bump the version, write CHANGELOG.md and open the release pull request."""
    start(Shell(c), Path(changelog), version, say, git=git, gh=gh, cliff=cliff)
