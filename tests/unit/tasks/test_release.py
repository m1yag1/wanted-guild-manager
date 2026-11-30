from pathlib import Path

import pytest
from invoke.context import Context

from tasks.release import (
    ReleaseError,
    changelog_version,
    prepare,
    prepare_task,
    tag,
    tag_task,
)
from tasks.shell import Shell
from tests.fixtures.commands import FakeCommand, MakeFakeCommand

CHANGELOG = "# Changelog\n\n## [0.2.0] - 2026-12-01\n\n## [0.1.0] - 2026-11-30\n"


@pytest.fixture
def changelog(tmp_path: Path) -> Path:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(CHANGELOG)
    return path


def _git(
    fake_command: MakeFakeCommand,
    subject: str = "chore(release): v0.2.0",
    main: str = "abc",
) -> FakeCommand:
    return fake_command(
        "git",
        [
            ("log -1", {"stdout": f"{subject}\n"}),
            ("rev-parse HEAD", {"stdout": "abc\n"}),
            ("rev-parse origin/main", {"stdout": f"{main}\n"}),
        ],
    )


def test_prepare_lets_git_cliff_pick_the_version(
    fake_command: MakeFakeCommand, changelog: Path
) -> None:
    cliff = fake_command("git-cliff", [("--bumped-version", {"stdout": "v0.3.0\n"})])
    messages: list[str] = []

    version = prepare(Shell(Context()), changelog, "", messages.append, str(cliff.path))

    assert version == "v0.3.0"
    assert cliff.args()[-1] == ["--tag", "v0.3.0", "--output", str(changelog)]
    assert "chore(release): v0.3.0" in messages[-1]


def test_prepare_uses_the_given_version(
    fake_command: MakeFakeCommand, changelog: Path
) -> None:
    cliff = fake_command("git-cliff")

    prepare_task(
        Context(), version="v1.0.0", changelog=str(changelog), cliff=str(cliff.path)
    )

    assert cliff.args() == [["--tag", "v1.0.0", "--output", str(changelog)]]


def test_reads_the_newest_version(changelog: Path) -> None:
    assert changelog_version(changelog) == "v0.2.0"


@pytest.mark.parametrize("text", [None, "# Changelog\n\n## [Unreleased]\n"])
def test_no_version_yet(tmp_path: Path, text: str | None) -> None:
    path = tmp_path / "CHANGELOG.md"
    if text is not None:
        path.write_text(text)

    with pytest.raises(ReleaseError, match="inv release.prepare"):
        changelog_version(path)


def test_tags_the_release_commit_and_pushes(
    fake_command: MakeFakeCommand, changelog: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git = _git(fake_command)

    tag_task(Context(), changelog=str(changelog), git=str(git.path))

    assert git.args()[-2:] == [
        ["tag", "--annotate", "v0.2.0", "--message", "Release v0.2.0"],
        ["push", "origin", "v0.2.0"],
    ]
    assert "Tagged and pushed v0.2.0" in capsys.readouterr().out


def test_refuses_a_commit_that_is_not_the_release(
    fake_command: MakeFakeCommand, changelog: Path
) -> None:
    git = _git(fake_command, subject="feat(events): something")

    with pytest.raises(ReleaseError, match="Merge the release pull request"):
        tag(Shell(Context()), changelog, print, str(git.path))

    assert not any(args[0] == "tag" for args in git.args())


def test_refuses_a_commit_that_is_not_on_main(
    fake_command: MakeFakeCommand, changelog: Path
) -> None:
    git = _git(fake_command, main="def")

    with pytest.raises(ReleaseError, match="Pull main first"):
        tag(Shell(Context()), changelog, print, str(git.path))

    assert not any(args[0] in ("tag", "push") for args in git.args())
