"""What the build of coduck herdr does beyond the oracle's tests of rules 530 to 543: which herdr runs when
HERDR_BIN_PATH names none, a call that runs past its time and one under way when the command is stopped, a round whose
list of panes herdr refuses or whose listing holds an entry of another shape, in once and in the watch, a refusal of
herdr without words, a proxy of the environment, the files line reads and a file nested too deep to read, the screen
names discuss reads as review show does, and the record each discussion keeps of its own."""

from __future__ import annotations

import json
import re
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import herdrfixtures as hf
import system
from conftest import AGENT, CLIUSER, PRODUCT, WEBUSER, CoDuck, Result, git_config
from herdrfixtures import pieces, plain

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
# JSON nested deeper than Python's reader recurses.
DEEP = "[" * 100_000 + "]" * 100_000
THREAD_ID = re.compile(r"thread ([0-9a-f]{8})\n")
REVIEW = f"{PRODUCT}:{g.BRANCH}"
FORK = f"{AGENT}-discussion"
SESSION_ID = "5e551017-0000-4000-8000-000000000001"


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
        {key: value for key, value in entry("1-a", "one").items() if key != "status"},
    ],
    ids=["fields missing", "reasons as a text", "no author", "no status"],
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


# A command of herdr that is stopped while a call of herdr runs stops that call with its group: an interrupt ends it
# with 130, and SIGTERM as that signal ends a process


def slow_herdr(tmp_path: Path) -> tuple[Path, Path]:
    """A folder that holds a herdr which sleeps past any limit of a test, and the file it keeps its pids in."""
    slow = tmp_path / "slow"
    slow.mkdir()
    kept = tmp_path / "pids"
    (slow / "herdr").write_text(SLOW.format(python=sys.executable, kept=str(kept)))
    (slow / "herdr").chmod(0o755)
    return slow, kept


def running(pids: list[int], seconds: float = 10) -> list[int]:
    """Those of the pids that still run once all are gone or the seconds have passed."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and any(system.alive(pid) for pid in pids):
        time.sleep(0.1)
    return [pid for pid in pids if system.alive(pid)]


@pytest.mark.parametrize(
    ("verb", "number", "code"),
    [("once", signal.SIGTERM, -signal.SIGTERM), ("watch", signal.SIGTERM, -signal.SIGTERM), ("once", signal.SIGINT, 130), ("watch", signal.SIGINT, 130)],
    ids=["once terminated", "watch terminated", "once interrupted", "watch interrupted"],
)
def test_a_command_stopped_while_herdr_runs_stops_herdr_with_its_group(m: Marks, tmp_path: Path, verb: str, number: int, code: int):
    slow, kept = slow_herdr(tmp_path)
    m.listing.reviews = [entry("1-a", "one")]
    proc = m.coduck.spawn(m.here, "herdr", "marks", verb, "-p", m.listing.port, env={"PATH": f"{slow}:{m.herdr.git_folder}"})
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not (kept.exists() and len(kept.read_text().split()) == 2):
        time.sleep(0.05)
    pids = [int(pid) for pid in kept.read_text().split()]
    proc.send_signal(number)
    done = m.coduck.finish(proc, timeout=30)
    assert (done.status, done.out) == (code, "")
    assert "Traceback" not in done.err, done.err
    assert running(pids) == []
    assert not m.marks_file.exists()


# An answer or a file of another shape is one the marks cannot read wherever they read it, and never ends the watch


def test_the_watch_outlives_a_listing_entry_of_another_shape(m: Marks, tmp_path: Path):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [entry("2-b", "one"), {key: value for key, value in entry("1-a", "one").items() if key != "status"}]
    watch = hf.watching(tmp_path / "watch", m.herdr.env(), "herdr", "marks", "watch", "-p", m.listing.port, POLL_SECONDS=0.2, RENEW_SECONDS=600)
    said = tmp_path / "watch" / "child.err"
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and "review 1-a" not in said.read_text() and watch.poll() is None:
            time.sleep(0.1)
        time.sleep(1)
        assert watch.poll() is None and "Traceback" not in said.read_text(), said.read_text()
        assert hf.reports(m.herdr.taken())["pane"] == {}
        m.listing.reviews = [entry("2-b", "one")]
        found: dict = {}
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and found != {"w1:p1": {"rv": "◆"}}:
            found |= hf.reports(m.herdr.taken())["pane"]
            time.sleep(0.1)
        assert found == {"w1:p1": {"rv": "◆"}}
        watch.send_signal(signal.SIGINT)
        assert watch.wait(timeout=20) == 130
    finally:
        if watch.poll() is None:
            watch.terminate()
            watch.wait(timeout=20)


@pytest.mark.parametrize("answered", ["listing", "pane list"])
def test_an_answer_nested_too_deep_is_one_the_round_cannot_read(m: Marks, answered: str):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [entry("1-a", "one")]
    if answered == "listing":
        m.listing.text = DEEP
    else:
        m.herdr.answer("pane list", out=DEEP)
    done = m.once()
    assert (done.status, done.out) == (1, "")
    assert done.err.count("\n") == 1 and "Traceback" not in done.err, done.err[-500:]
    assert hf.reports(m.herdr.taken())["pane"] == {} and not m.marks_file.exists()


@pytest.mark.parametrize("nested", ["marks.json", "discussions/one.json"])
def test_line_prints_nothing_for_a_file_nested_too_deep_to_read(m: Marks, nested: str):
    folder = m.state / "coduck" / "herdr"
    (folder / "discussions").mkdir(parents=True)
    (folder / nested).write_text(DEEP)
    done = m.run("line", "one", 120, 0)
    assert (done.status, done.out, done.err) == (0, "", "")


@pytest.mark.parametrize("nested", ["marks.json", "owners.json"])
def test_a_round_passes_over_a_file_nested_too_deep_to_read(m: Marks, nested: str):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [entry("1-a", "one")]
    folder = m.state / "coduck" / "herdr"
    folder.mkdir(parents=True)
    (folder / nested).write_text(DEEP)
    done = m.once()
    assert (done.status, done.out) == (0, "")
    assert ("owners.json" in done.err) == (nested == "owners.json") and "Traceback" not in done.err, done.err[-500:]
    assert hf.reports(m.herdr.taken())["pane"] == {"w1:p1": {"rv": "◆"}}
    assert plain(m.run("line", "one", 120, 0).out).strip() == "◆ 1 message"


# Rules 531 and 542: each discussion keeps a record of its own, which no later one writes over while its agent runs,
# whatever kind it is


@dataclass
class Discussed:
    """A review with two threads the reviewer started, its session as the one Claude Code agent herdr lists, and the
    folder a fresh session of workspace w5 opens in."""

    herdr: hf.Herdr
    coduck: CoDuck
    here: Path
    state: Path
    threads: list[str]

    @property
    def folder(self) -> Path:
        return self.state / "coduck" / "herdr" / "discussions"

    def run(self, *args: str) -> Result:
        return self.coduck(self.here, "herdr", "discuss", *args, env=self.herdr.env() | {"HERDR_WORKSPACE_ID": "w5"})

    def record(self, fork: str) -> dict:
        return json.loads((self.folder / f"{fork}.json").read_text())


@pytest.fixture
def two(repo, coduck: CoDuck, note: Callable[[str], Path], isolated, tmp_path: Path) -> Discussed:
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    threads = []
    for where, text in (("calc.py:12-13", "Who divides by zero?"), ("notes.txt:4", "Why delta?")):
        found = THREAD_ID.search(coduck.ok(repo.worktree, "review", "comment", "-w", where, note(text)).out)
        assert found is not None
        threads.append(found[1])
    here = tmp_path / "here"
    here.mkdir()
    herdr = hf.stand_in(tmp_path / "herdr")
    herdr.agents(hf.agent(AGENT, "w1:p2", session=SESSION_ID))
    return Discussed(herdr, coduck, here, isolated.state, threads)


def opened(fork: str, thread: str) -> str:
    return f"opened {fork} for http://localhost:8090/reviews/{REVIEW}/thread/{thread}\n"


def test_two_fresh_discussions_of_one_author_keep_a_record_each_while_their_agents_run(two: Discussed):
    first, second = two.threads
    session = hf.agent(AGENT, "w1:p2", session=SESSION_ID)
    done = two.run("-k", "codex", f"/reviews/{REVIEW}/thread/{first}")
    assert done.out == opened(FORK, first), done.err
    two.herdr.agents(session, hf.agent(None, "w5:p7", kind="codex", name=FORK))
    done = two.run("-k", "codex", f"/reviews/{REVIEW}/thread/{second}")
    assert done.out == opened(f"{FORK}-2", second), done.err
    assert [two.record(FORK)["thread"], two.record(f"{FORK}-2")["thread"], two.record(f"{FORK}-2")["agent"]] == [first, second, f"{FORK}-2"]
    two.herdr.agents(session, hf.agent(None, "w5:p7", kind="codex", name=FORK), hf.agent(None, "w5:p8", kind="codex", name=f"{FORK}-2"))
    done = two.run("-k", "codex", f"/reviews/{REVIEW}/thread/{first}")
    assert (done.status, done.err) == (1, f"coduck: thread {first} of review {REVIEW} is discussed already in {FORK}, which still runs\n")
    two.herdr.agents(session, hf.agent(None, "w5:p8", kind="codex", name=f"{FORK}-2"))
    done = two.run("-k", "codex", f"/reviews/{REVIEW}/thread/{first}")
    assert done.out == opened(FORK, first), done.err
    assert sorted(path.name for path in two.folder.iterdir()) == [f"{FORK}-2.json", f"{FORK}.json"]
    assert two.record(f"{FORK}-2")["thread"] == second


def test_a_record_that_cannot_be_read_is_never_written_over(two: Discussed):
    two.folder.mkdir(parents=True)
    (two.folder / f"{FORK}.json").write_text("{not json")
    done = two.run("-k", "codex", f"/reviews/{REVIEW}/thread/{two.threads[0]}")
    assert done.out == opened(f"{FORK}-2", two.threads[0]), done.err
    assert (two.folder / f"{FORK}.json").read_text() == "{not json"
