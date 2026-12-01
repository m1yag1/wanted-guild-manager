"""How long commands, buttons and background jobs take, as one log line each.

    timing kind=command name="event list" status=ok ms=812

Search the app logs for `timing` (`inv logs`) to work out latency, such as the
slowest commands or a percentile per name. `status` is `error` when the work
raised.
"""

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

logger = logging.getLogger("wgm.timing")

Clock = Callable[[], float]
"""Seconds from an arbitrary start, such as time.perf_counter."""


@contextmanager
def timed(kind: str, name: str, clock: Clock = time.perf_counter) -> Iterator[None]:
    """Log how long the block took, and whether it raised.

    `kind` is what ran, such as command, button or job; `name` which one.
    """
    start = clock()
    status = "error"
    try:
        yield
        status = "ok"
    finally:
        ms = round((clock() - start) * 1000)
        logger.info('timing kind=%s name="%s" status=%s ms=%d', kind, name, status, ms)
