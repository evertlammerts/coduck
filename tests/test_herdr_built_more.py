"""What the build of coduck herdr does beyond the oracle's tests of rules 530 to 543: which herdr runs when
HERDR_BIN_PATH names none, a call that runs past its time, a round whose list of panes herdr refuses or whose listing
holds an entry of another shape, a refusal of herdr without words, a proxy of the environment, the files line reads,
and the screen names discuss reads as review show does."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

import herdrfixtures as hf
import system
from conftest import CLIUSER, WEBUSER, CoDuck, Result, git_config
from herdrfixtures import pieces

NO_HERDR = "runs herdr, the terminal workspace for coding agents, which HERDR_BIN_PATH does not name and the PATH does not hold; install it from https://herdr.dev"
THREAD = "http://localhost:8090/reviews/5-kite-tail/thread/a1b2c3d4"
# A herdr that keeps its own pid and that of a child of its group, then sleeps past any limit of a test.
SLOW = """#!{python} -sS
import os
import subprocess
import sys
import time

child = subprocess.Popen([sys.executable, "-sSc", "import time; time.sleep(60)"])
with open({kept!r}, "w") as kept:
    kept.write(str(os.getpid()) + " " + str(child.pid))
time.sleep(60)
"""


def entry(name: str, author: str) -> dict:
    """An entry of the server's listing of an open review that is new for the reviewer for a message."""
    return {"name": name, "author": author, "state": "open", "status": "needs-input", "new": ["messages"], "newSince": "2026-12-01T10:00:00+00:00", "opened": "2026-12-01T09:00:00+00:00"}


@dataclass
class Marks:
    herdr: hf.Herdr
    listing: hf.Listing
    coduck: CoDuck
    here: Path
    state: Path

    @property
    def marks_file(self) -> Path:
        return self.state / "coduck" / "herdr" / "marks.json"

    def run(self, *args: object, env: dict[str, str | None] | None = None) -> Result:
        return self.coduck(self.here, "herdr", "marks", *args, env=self.herdr.env() | (env or {}))

    def once(self, env: dict[str, str | None] | None = None) -> Result:
        return self.run("once", "-p", self.listing.port, env=env)


@pytest.fixture
def m(coduck: CoDuck, isolated, tmp_path: Path) -> Iterator[Marks]:
    listing = hf.Listing()
    here = tmp_path / "here"
    here.mkdir()
    yield Marks(hf.stand_in(tmp_path / "herdr"), listing, coduck, here, isolated.state)
    listing.close()


# Rules 530 and 549: herdr is the program HERDR_BIN_PATH names where it is set, and a call stops with its group


def test_a_herdr_bin_path_that_names_no_program_is_refused_though_the_path_holds_herdr(m: Marks, tmp_path: Path):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [entry("1-a", "one")]
    done = m.once(env={"HERDR_BIN_PATH": str(tmp_path / "no-herdr-here")})
    assert (done.status, done.out, done.err) == (1, "", f"coduck: coduck herdr marks once {NO_HERDR}\n")
    assert m.herdr.taken() == [] and not m.marks_file.exists()


def test_a_call_of_herdr_that_runs_past_its_time_is_stopped_with_its_group(m: Marks, tmp_path: Path):
    slow = tmp_path / "slow"
    slow.mkdir()
    (slow / "herdr").write_text(SLOW.format(python=sys.executable, kept=str(tmp_path / "pids")))
    (slow / "herdr").chmod(0o755)
    m.listing.reviews = [entry("1-a", "one")]
    began = time.monotonic()
    done = subprocess.run(
        hf.child("herdr", "marks", "once", "-p", m.listing.port, CALL_SECONDS=1),
        cwd=m.here,
        env=hf.environment({"PATH": f"{slow}:{m.herdr.git_folder}"}),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert (done.returncode, done.stdout) == (1, "")
    assert done.stderr == "coduck: herdr pane list did not end within 1 seconds, so it was stopped\n"
    assert time.monotonic() - began < 30
    pids = [int(pid) for pid in (tmp_path / "pids").read_text().split()]
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and any(system.alive(pid) for pid in pids):
        time.sleep(0.1)
    assert [pid for pid in pids if system.alive(pid)] == []
    assert not m.marks_file.exists()


def test_a_refusal_of_herdr_without_words_says_how_it_ended(m: Marks):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [entry("1-a", "one")]
    m.herdr.answer("pane report-metadata", code=3)
    done = m.once()
    assert (done.status, done.out) == (1, "")
    assert done.err == "coduck: pane w1:p1: herdr pane report-metadata failed: it exited with 3\n"


# Rule 534: a round that cannot read what it needs makes no report and leaves marks.json as it is


def test_a_round_whose_list_of_panes_herdr_refuses_reports_nothing_and_keeps_marks_json(m: Marks):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [entry("1-a", "one")]
    assert m.once().status == 0
    m.herdr.taken()
    before = (m.marks_file.read_bytes(), m.marks_file.stat().st_mtime_ns)
    m.herdr.refuse("pane list")
    m.listing.reviews = []
    done = m.once()
    assert (done.status, done.out) == (1, "")
    assert done.err.count("\n") == 1 and "herdr pane list failed" in done.err, done.err
    assert [start.step for start in m.herdr.taken()] == ["pane list"]
    assert (m.marks_file.read_bytes(), m.marks_file.stat().st_mtime_ns) == before


@pytest.mark.parametrize(
    "listed",
    [
        {"name": "1-a", "author": "one", "state": "open"},
        entry("1-a", "one") | {"new": "messages"},
        entry("1-a", "one") | {"author": None},
    ],
    ids=["fields missing", "reasons as a text", "no author"],
)
def test_a_listing_that_holds_an_entry_of_another_shape_makes_no_call_of_herdr(m: Marks, listed: dict):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [entry("2-b", "one"), listed]
    done = m.once()
    assert (done.status, done.out) == (1, "")
    assert done.err.count("\n") == 1 and "review 1-a" in done.err and "Traceback" not in done.err, done.err
    assert m.herdr.taken() == [] and not m.marks_file.exists()


def test_the_marks_reach_the_server_past_a_proxy_of_the_environment(m: Marks):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [entry("1-a", "one")]
    nowhere = f"http://127.0.0.1:{hf.free_port()}"
    done = m.once(env={"http_proxy": nowhere, "HTTP_PROXY": nowhere, "no_proxy": None, "NO_PROXY": None})
    assert (done.status, done.err) == (0, "")
    assert hf.reports(m.herdr.taken())["pane"] == {"w1:p1": {"rv": "◆"}}


# Rule 536: line reads marks.json and the discussion file of the session's name, and no other file


@pytest.mark.parametrize("name", ["../kept", ".kept"], ids=["a slash", "a dot first"])
def test_line_reads_no_discussion_for_a_name_that_cannot_name_a_discussion_file(m: Marks, name: str):
    record = json.dumps({"review": "5-kite-tail", "thread": "a1b2c3d4", "url": THREAD, "agent": "kept"})
    folder = m.state / "coduck" / "herdr" / "discussions"
    folder.mkdir(parents=True)
    (folder.parent / "kept.json").write_text(record)
    (folder / ".kept.json").write_text(record)
    (folder / "kept.json").write_text(record)
    done = m.run("line", name, 120, 0)
    assert (done.status, done.out, done.err) == (0, "", "")
    assert [shown for shown, _, _ in pieces(m.run("line", "kept", 120, 0).out)] == ["↳ 5 thread"]


# The row of discuss reads the screen names, as review show does


def test_discuss_refuses_while_the_screen_names_are_equal_before_it_asks_herdr(m: Marks):
    equal = git_config({CLIUSER: "Eva", WEBUSER: "eva"})
    done = m.coduck(m.here, "herdr", "discuss", "/reviews/1-coduck:feature/thread/conversation", env=m.herdr.env() | equal)
    assert (done.status, done.out) == (1, "")
    assert "the same name as coduck.webuser" in done.err and done.err.count("\n") == 1, done.err
    assert m.herdr.taken() == []
