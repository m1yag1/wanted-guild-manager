"""Timing lines: how long a block took, and whether it raised."""

import logging

import pytest

from wgm.lib.timing import timed


class Clock:
    """Moves on a quarter second each time it's read."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 0.25
        return self.now


def _lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "wgm.timing"]


def test_logs_the_duration_in_milliseconds(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="wgm.timing")

    with timed("command", "event list", Clock()):
        pass

    assert _lines(caplog) == ['timing kind=command name="event list" status=ok ms=250']


def test_marks_errors_and_lets_them_through(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="wgm.timing")

    with pytest.raises(RuntimeError), timed("job", "post", Clock()):
        raise RuntimeError("boom")

    assert _lines(caplog) == ['timing kind=job name="post" status=error ms=250']
