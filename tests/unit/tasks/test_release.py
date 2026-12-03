from pathlib import Path

import pytest
from invoke.context import Context

from tasks.release import ReleaseError, start, start_task
from tasks.shell import Shell
from tests.fixtures.commands import FakeCommand, MakeFakeCommand


def _tools(
    fake_command: MakeFakeCommand, *, dirty: bool = False
) -> tuple[FakeCommand, FakeCommand, FakeCommand]:
    git = fake_command(
        "git", [("status", {"stdout": " M tasks/x.py\n" if dirty else ""})]
    )
    hub = fake_command(
        "gh", [("pr create", {"stdout": "https://github.com/o/r/pull/9\n"})]
    )
    cliff = fake_command(
        "git-cliff",
        [
            ("--bumped-version", {"stdout": "v0.3.0\n"}),
            ("--unreleased", {"stdout": "### Added\n\n- Things\n"}),
        ],
    )
    return git, hub, cliff


def test_opens_the_release_pull_request(
    fake_command: MakeFakeCommand, tmp_path: Path
) -> None:
    git, hub, cliff = _tools(fake_command)
    changelog = tmp_path / "CHANGELOG.md"
    messages: list[str] = []

    version = start(
        Shell(Context()),
        changelog,
        "",
        messages.append,
        git=str(git.path),
        gh=str(hub.path),
        cliff=str(cliff.path),
    )

    assert version == "v0.3.0"
    assert git.args()[2:] == [
        ["switch", "--create", "release/v0.3.0", "origin/main"],
        ["add", str(changelog)],
        ["commit", "--message", "chore(release): v0.3.0"],
        ["push", "--set-upstream", "origin", "release/v0.3.0"],
    ]
    assert [
        "--unreleased",
        "--tag",
        "v0.3.0",
        "--prepend",
        str(changelog),
    ] in cliff.args()
    assert hub.args() == [
        [
            "pr", "create", "--base", "main", "--head", "release/v0.3.0",
            "--title", "chore(release): v0.3.0", "--body", "### Added\n\n- Things\n",
        ]
    ]  # fmt: skip
    assert messages[0] == "Opened https://github.com/o/r/pull/9"


def test_uses_the_given_version(fake_command: MakeFakeCommand, tmp_path: Path) -> None:
    git, hub, cliff = _tools(fake_command)

    start_task(
        Context(),
        version="v1.0.0",
        changelog=str(tmp_path / "CHANGELOG.md"),
        git=str(git.path),
        gh=str(hub.path),
        cliff=str(cliff.path),
    )

    assert not any("--bumped-version" in args for args in cliff.args())
    assert ["switch", "--create", "release/v1.0.0", "origin/main"] in git.args()


def test_refuses_uncommitted_changes(
    fake_command: MakeFakeCommand, tmp_path: Path
) -> None:
    git, hub, cliff = _tools(fake_command, dirty=True)

    with pytest.raises(ReleaseError, match="Commit or stash"):
        start(
            Shell(Context()),
            tmp_path / "CHANGELOG.md",
            "",
            print,
            git=str(git.path),
            gh=str(hub.path),
            cliff=str(cliff.path),
        )

    assert git.args() == [["status", "--porcelain"]]
    assert cliff.args() == hub.args() == []
