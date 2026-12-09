"""What the tests of latency and of the batch share besides the stand-in for git of gitstarts: when a process of their
own has read git and waits for its next look, read from that stand-in's log, and the signal of a change as the state
folder holds it, rule 422."""

from __future__ import annotations

import re
import time
from pathlib import Path

import gitstarts

# Rule 422: the signal of a change, one line of sixteen hex digits.
SIGNAL = re.compile(r"[0-9a-f]{16}")


def settled(starts: gitstarts.Starts, parent: int, quiet: float, timeout: float = 30) -> None:
    """Waits until the process has started git and then none for the quiet seconds, so that it has read and waits
    for its next look."""
    deadline = time.monotonic() + timeout
    count, since = 0, time.monotonic()
    while True:
        now, found = time.monotonic(), len(starts.since(0, parent))
        if found != count:
            count, since = found, now
        elif count and now - since >= quiet:
            return
        assert now < deadline, f"process {parent} started {count} git processes and then none for {quiet} seconds not within {timeout} seconds"
        time.sleep(0.01)


def signal_of(state: Path) -> str | None:
    """The signal of a change in the state folder of the state home given, rule 422, None where there is none yet;
    a file that holds anything but one line of sixteen hex digits fails the test."""
    path = state / "coduck" / "changed"
    if not path.exists():
        return None
    # It is written in place, so a read that meets a write in progress finds it half written and reads again.
    deadline = time.monotonic() + 2
    while not SIGNAL.fullmatch((text := path.read_text()).removesuffix("\n")) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert SIGNAL.fullmatch(text.removesuffix("\n")), f"the signal holds {text!r}, not one line of sixteen hex digits"
    return text.removesuffix("\n")
