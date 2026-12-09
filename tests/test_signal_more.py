"""The signal of a change, rules 422 and 423, as the implementation builds it: a signal that cannot be written fails
no write, and each reader reads the signal before what it guards, so that a write made just after that read is
seen at the reader's next look and not only at its fallback."""

from __future__ import annotations

import io
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

import gitfixtures as g
import gitstarts as gs
import latencyfixtures as lf
import remotefixtures as rf
import statefixtures as sf
from coduck import cli, common, remote, server, watch

# Well above a look of a quarter of a second, for a loaded machine, and far below the fallbacks the tests set.
SOON_ENOUGH = 3
# The seconds a wait must start no git after its first read before the test writes, so that the write lands after it.
QUIET = 0.2
ISSUE = "2-split-the-parser"
FILES = sf.REVIEWED | {f"issues/{ISSUE}.md": sf.issue("Split the parser", state="todo", labels=["core"])}


class Asked(Exception):
    """Raised by a stand-in on its second call, which ends the loop under test."""


def test_a_signal_that_cannot_be_written_or_read_fails_nothing(coduck, isolated, tmp_path):
    store = rf.seeded(isolated)
    folder = isolated.state / "coduck"
    (folder / common.SIGNAL).unlink(missing_ok=True)
    (folder / common.SIGNAL).mkdir()
    before = rf.refs_of(store)

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the signal cannot be")
    unreadable = common.signalled()
    (folder / common.SIGNAL).rmdir()
    (folder / common.SIGNAL).write_text("")
    half_written = [common.signalled(), common.signalled()]

    assert rf.refs_of(store)[rf.MAIN] != before[rf.MAIN]
    assert unreadable is None
    # Two reads of a signal found half written must differ, or a poll between two writes answers from memory.
    assert None not in half_written and "" not in half_written and half_written[0] != half_written[1]


def test_the_watch_reads_its_keys_before_its_digests_and_answers_from_memory_while_they_hold(isolated, monkeypatch, tmp_path):
    (isolated.state / "coduck").mkdir(parents=True)
    reads: list[str | None] = []

    def digests() -> dict:
        reads.append(common.signalled())
        if len(reads) == 1:
            # A write that moves its ref just after the digests were read.
            common.signal()
        return {"version": None, "comments": None, "reviews": None, "pins": None}

    stamp = ["before the pusher read its configuration"]
    made: list[str] = []

    def digest() -> tuple[None, str]:
        made.append(stamp[0])
        if len(made) == 2:
            # The digest's own read of the configuration moves what the stamp is made of.
            stamp[0] = "the URL the configuration holds"
        return None, stamp[0]

    monkeypatch.setattr(server.issues, "watch", digests)
    monkeypatch.setattr(server.remote.PUSHER, "digest", digest)
    monkeypatch.setattr(server.remote.PUSHER, "stamp", lambda: stamp[0])
    kept = server.Watch()

    answers = [kept.answer(), kept.answer(), kept.answer()]
    stamp[0] = "a remote set by a command"
    answers.append(kept.answer())
    monkeypatch.setattr(server, "FALLBACK", 0.2)
    time.sleep(0.3)
    answers.append(kept.answer())
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "elsewhere"))
    answers.append(kept.answer())

    assert len(reads) == 5
    assert [answer["signal"] for answer in answers] == [reads[0], reads[1], reads[1], reads[2], reads[3], reads[4]]
    assert (reads[0] != reads[1] == reads[2] == reads[3], reads[4]) == (True, None)


def test_wait_reads_the_signal_before_the_news(isolated, monkeypatch):
    (isolated.state / "coduck").mkdir(parents=True)
    monkeypatch.setattr(cli, "POLL_SECONDS", 30)
    asked: list[float] = []

    def news() -> tuple[str | None, list[dict]]:
        asked.append(time.monotonic())
        if len(asked) == 2:
            raise Asked
        common.signal()
        return None, []

    with pytest.raises(Asked):
        cli.waited(news, time.monotonic() + 30)

    assert asked[1] - asked[0] < SOON_ENOUGH


def test_watch_reads_the_signal_before_the_refs(isolated, monkeypatch, tmp_path):
    (isolated.state / "coduck").mkdir(parents=True)
    listed: list[float] = []

    def tips(where: object) -> dict[str, str]:
        listed.append(time.monotonic())
        if len(listed) == 2:
            raise Asked
        common.signal()
        return {}

    monkeypatch.setattr(watch, "tips", tips)
    monkeypatch.setattr(watch, "FALLBACK", 30)
    monkeypatch.setattr(watch.store, "repository", lambda: tmp_path)
    with pytest.raises(Asked):
        watch.run(watch.Filters(), io.StringIO())

    assert listed[1] - listed[0] < SOON_ENOUGH


def test_the_pusher_reads_the_signal_before_it_looks(isolated, monkeypatch):
    (isolated.state / "coduck").mkdir(parents=True)
    monkeypatch.setattr(remote, "SOON", 30)
    pusher = remote.Pusher()
    looks: list[float] = []
    second = threading.Event()

    def look() -> None:
        looks.append(time.monotonic())
        if len(looks) == 1:
            common.signal()
        else:
            second.set()

    monkeypatch.setattr(pusher, "look", look)
    pusher.begin()
    try:
        came = second.wait(10)
    finally:
        pusher.end()

    assert came, "the pusher did not look again after the signal moved"
    assert looks[1] - looks[0] < SOON_ENOUGH


def test_a_write_of_a_command_is_pushed_long_before_soon(coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    target = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", target)
    start_server(argv=rf.quick(soon=60))
    rf.landed(target, store, 1 + rf.SLACK, "the push at the start")

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written by a command")
    written = time.monotonic()
    rf.landed(target, store, 1 + rf.SLACK, "the push of the command's write")

    assert time.monotonic() - written < 1 + rf.SLACK


def test_the_watch_under_threads_answers_what_a_fresh_read_would_and_keeps_the_newest(isolated, monkeypatch):
    (isolated.state / "coduck").mkdir(parents=True)
    # What the refs hold, the last write whose signal is written, and the pusher's outcome, each only ever growing.
    state = {"refs": 0, "told": 0, "outcome": 0}
    computed: list[int] = []

    def digests() -> dict:
        computed.append(state["refs"])
        time.sleep(0.001)
        return {"version": computed[-1], "comments": None, "reviews": None, "pins": None}

    def digest() -> tuple[int, tuple[str, int]]:
        found = state["outcome"]
        return found, ("stamp", found)

    monkeypatch.setattr(server, "FALLBACK", 60)
    monkeypatch.setattr(server.issues, "watch", digests)
    monkeypatch.setattr(server.remote.PUSHER, "digest", digest)
    monkeypatch.setattr(server.remote.PUSHER, "stamp", lambda: ("stamp", state["outcome"]))
    kept = server.Watch()
    seen: list[tuple[int, int, dict, int, int]] = []
    written = threading.Event()

    def write() -> None:
        for step in range(1, 151):
            state["refs"] = step
            common.signal()
            state["told"] = step
            if step % 3 == 0:
                state["outcome"] += 1
            time.sleep(0.0005)
        written.set()

    def poll() -> None:
        while not written.is_set():
            told, outcome = state["told"], state["outcome"]
            answer = kept.answer()
            seen.append((told, outcome, answer, state["refs"], state["outcome"]))

    threads = [threading.Thread(target=write), *(threading.Thread(target=poll) for _ in range(8))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    last = kept.answer()

    assert [(told, answer["version"], refs) for told, _, answer, refs, _ in seen if not told <= answer["version"] <= refs] == []
    assert [(before, answer["remote"], after) for _, before, answer, _, after in seen if not before <= answer["remote"] <= after] == []
    assert 1 < len(computed) < len(seen), "the polls did not share the memory"
    assert (last["version"], last["remote"], kept.kept is not None and kept.kept[2]["version"]) == (150, state["outcome"], 150)


@pytest.mark.parametrize("kind", ["review", "issue"])
def test_a_wait_returns_at_its_time_limit_a_write_whose_signal_could_not_be_written(kind, repo, coduck, server, note, isolated, tmp_path):
    sf.seed(isolated, FILES)
    body = "Written while the signal cannot be."
    cwd, args, write = waiting_for(kind, repo, coduck, server, note, tmp_path, body)
    folder = isolated.state / "coduck"
    (folder / common.SIGNAL).unlink(missing_ok=True)
    (folder / common.SIGNAL).mkdir()
    log = gs.Starts(tmp_path)
    waiting = coduck.spawn(cwd, *args, "-t", "1", env=log.env)
    lf.settled(log, waiting.pid, QUIET)

    write()
    still = waiting.poll() is None
    out, err = waiting.communicate(timeout=30)

    assert still, "the wait ended before the write, so the machine was too slow for the test"
    assert (waiting.returncode, body in out) == (0, True), err


def test_a_wait_returns_at_its_time_limit_a_ref_moved_by_hand_in_its_last_second(repo, coduck, note, isolated, tmp_path):
    sf.seed(isolated, FILES)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store, ref = sf.state_path(isolated), g.review_ref(name)
    log = gs.Starts(tmp_path)
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", coduck.version(repo.worktree), "-t", "1", env=log.env)
    lf.settled(log, waiting.pid, QUIET)

    old = g.commit_of(store, ref)
    moved = g.git(store, "commit-tree", g.commit_info(store, old).tree, "-p", old, input="Moved by hand\n").strip()
    g.git(store, "update-ref", ref, moved, old)
    still = waiting.poll() is None
    out, err = waiting.communicate(timeout=30)

    assert still, "the wait ended before the move, so the machine was too slow for the test"
    assert (waiting.returncode, "Moved by hand" in out) == (0, True), err


def waiting_for(kind: str, repo, coduck, server, note, tmp_path: Path, body: str) -> tuple[Path, list[str], Callable[[], object]]:
    """Where a wait of the kind runs, its arguments but its time limit, and a write of the reviewer that is its news."""
    if kind == "review":
        name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
        return repo.worktree, ["review", "wait", "-s", coduck.version(repo.worktree)], lambda: server.act_ok(name, "direct", "reply", thread="conversation", body=body)
    return tmp_path, ["issue", "wait", ISSUE], lambda: server.new_comment("issues", ISSUE, body)


def test_a_wait_reads_once_more_when_its_look_at_the_signal_outlasts_its_time_limit(isolated, monkeypatch, capsys):
    (isolated.state / "coduck").mkdir(parents=True)
    monkeypatch.setattr(cli, "LOOK_SECONDS", 0.02)
    monkeypatch.setattr(cli, "POLL_SECONDS", 30)
    looks: list[float] = []
    asked: list[float] = []
    item = {"subject": "reply by Eva", "threads": [], "edits": [], "description": None, "state": None}

    def signalled() -> str | None:
        looks.append(time.monotonic())
        if len(looks) == 2:
            time.sleep(0.15)
        return "0" * 16

    def news() -> tuple[str | None, list[dict]]:
        asked.append(time.monotonic())
        return "a-version", [item] if len(looks) >= 2 else []

    monkeypatch.setattr(common, "signalled", signalled)

    found = cli.waited(news, time.monotonic() + 0.12)

    assert (found, len(asked)) == (True, 2)
    assert capsys.readouterr().out == "reply by Eva\nversion: a-version\n"
