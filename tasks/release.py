"""Prepare and tag releases (ADR 0019).

A release is a `chore(release): vX.Y.Z` pull request that only updates
CHANGELOG.md. Once it is merged, `inv release.tag` tags that commit, and the
tag starts the Deploy production workflow.
"""

import re
from collections.abc import Callable
from pathlib import Path

from invoke.context import Context
from invoke.tasks import task

from tasks.config import ROOT
from tasks.errors import friendly_errors
from tasks.shell import Shell, say

Echo = Callable[[str], None]

CHANGELOG = ROOT / "CHANGELOG.md"
HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\]", re.MULTILINE)


class ReleaseError(RuntimeError):
    """The release can't be tagged from here."""


def prepare(
    shell: Shell, changelog: Path, version: str, echo: Echo, cliff: str = "git-cliff"
) -> str:
    """Write CHANGELOG.md for the next version and return that version.

    Args:
        version: Such as v0.2.0; empty means let git-cliff pick it from the
            commits since the last tag.
    """
    version = version or shell.run([cliff, "--bumped-version"]).strip()
    shell.run([cliff, "--tag", version, "--output", str(changelog)])
    echo(f"Wrote {changelog.name} for {version}.")
    echo(f'Next: open a pull request with the commit "chore(release): {version}".')
    return version


def changelog_version(changelog: Path) -> str:
    """The newest version in CHANGELOG.md, such as v0.1.0.

    Raises:
        ReleaseError: The changelog has no released version yet.
    """
    found = HEADING.search(changelog.read_text()) if changelog.exists() else None
    if found is None:
        raise ReleaseError(
            f"No version in {changelog.name}. Run `inv release.prepare`."
        )
    return f"v{found.group(1)}"


def tag(shell: Shell, changelog: Path, echo: Echo, git: str = "git") -> str:
    """Tag the merged release commit on main and push the tag.

    Raises:
        ReleaseError: HEAD isn't the release commit, or isn't on origin/main.
    """
    version = changelog_version(changelog)
    subject = shell.run([git, "log", "-1", "--format=%s"]).strip()
    if subject != f"chore(release): {version}":
        raise ReleaseError(
            f'HEAD is "{subject}", not "chore(release): {version}". '
            "Merge the release pull request and check out main first."
        )
    shell.run([git, "fetch", "origin", "main"])
    head = shell.run([git, "rev-parse", "HEAD"]).strip()
    main = shell.run([git, "rev-parse", "origin/main"]).strip()
    if head != main:
        raise ReleaseError("HEAD is not origin/main. Pull main first.")
    shell.run([git, "tag", "--annotate", version, "--message", f"Release {version}"])
    shell.run([git, "push", "origin", version])
    echo(f"Tagged and pushed {version}. Approve its deploy in the Actions tab.")
    return version


FILES = {"changelog": "Changelog file (default CHANGELOG.md)."}


@task(
    name="prepare",
    help=FILES
    | {
        "version": "Version such as v0.2.0 (default: picked from the commits).",
        "cliff": "Path to git-cliff.",
    },
)
@friendly_errors
def prepare_task(
    c: Context,
    version: str = "",
    changelog: str = str(CHANGELOG),
    cliff: str = "git-cliff",
) -> None:
    """Write CHANGELOG.md for the next release."""
    prepare(Shell(c), Path(changelog), version, say, cliff)


@task(name="tag", help=FILES | {"git": "Path to git."})
@friendly_errors
def tag_task(c: Context, changelog: str = str(CHANGELOG), git: str = "git") -> None:
    """Tag the merged release commit and push the tag (starts the deploy)."""
    tag(Shell(c), Path(changelog), say, git)
