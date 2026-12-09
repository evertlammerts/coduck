"""Rules 380 to 385: the log of actions of the state repository on one machine, actions.log in the state folder, a
write ahead log. Every write is an entry there, whole and durable, before any ref moves; the local ref of anything is
its copy, refs/fetched/..., with the pending parts applied in the log's order; the next holder of the write lock
finishes a step that stopped between a record and its mark; a torn tail is cut, and a broken log, one of another state
repository or one in a format this version does not know stops every write and says where. The remote's side, which a
fetch of a later increment brings, is set up by each test itself: it moves the incoming ref of a ref by hand, with a
commit another instance made, and runs the replay as the sync would."""

from __future__ import annotations

import http.client
import json
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import pytest

import gitfixtures as g
import gitstarts as gs
import logfixtures as lf
import remotefixtures as rf
import statefixtures as sf
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, Response, Result, git_config
from logfixtures import Bench, action_of, note_record
from pagefixtures import until

MAIN = sf.MAIN
TITLE = "Push the state"
BROKEN_END = "; nothing is written or pushed until it is mended by hand"


@pytest.fixture
def benches(repo, coduck, isolated, note, tmp_path) -> Callable[..., Bench]:
    return lf.bench_maker(repo, coduck, isolated, note, tmp_path)


def broken_words(number: int) -> re.Pattern[str]:
    """Rule 384, item 2: the words of a refusal for a broken log, a command's after coduck: and a newline."""
    return re.compile(rf"the log of actions of {re.escape(str(lf.log_file()))} is broken at record {number}: [^\n]+{re.escape(BROKEN_END)}")


def test_an_entry_holds_everything_its_replay_needs(benches, isolated, tmp_path):
    """Rules 380 and 384, item 13: an entry holds its inputs by value, the lines a comment copied from the clone among
    them, and what it made, its times among them, so that a replay of it on a commit another instance made writes the
    same commit after the clone is moved away, the clock has moved on and the settings name other writers, as a twin
    of the state folder writes from the same log with the clone and the settings in place."""
    bench = benches()
    name = bench.open()
    ref = g.review_ref(name)
    before = bench.tip(ref)
    copied = g.CALC_ON_BRANCH.splitlines()[12]
    bench.ok("review", "comment", "calc.py:13", bench.note("Say why the mean rounds."))
    made = bench.tip(ref)
    eid = action_of(bench.store, made)
    (entry,) = [found for found in lf.entries() if found["id"] == eid]
    theirs = lf.instance_commit(bench.store, before, {"notes/0a1b2c3d.json": note_record("Seen on the other machine.")}, "note by Ada", "Ada", "reviewer")
    lf.fetched(bench.store, ref, theirs)
    twin = tmp_path / "twin"
    shutil.copytree(isolated.state, twin, symlinks=True)

    in_twin = lf.replay(tmp_path, [ref], env={"XDG_STATE_HOME": str(twin)})
    g.wait_past(int(time.time()))
    shutil.move(bench.repo.root.parent, tmp_path / "moved-away")
    here = lf.replay(tmp_path, [ref], env=git_config({CLIUSER: "someone-else", WEBUSER: "Another Eva", "user.name": "Another Name"}))

    assert (in_twin.status, in_twin.err) == (0, "")
    assert (here.status, here.err) == (0, "")
    rebuilt = bench.tip(ref)
    assert rebuilt == g.commit_of(twin / "coduck" / "state.git", ref)
    assert rebuilt != made
    assert lf.carried(bench.store, rebuilt, before) == [(theirs, action_of(bench.store, theirs)), (rebuilt, eid)]
    assert g.commit_info(bench.store, rebuilt).author_name == AGENT
    (thread,) = [events for tid, events in g.read_review(bench.store, name).threads.items() if tid != "conversation"]
    assert (thread[0]["lines"], thread[1]["body"]) == ([copied], "Say why the mean rounds.")
    assert copied in json.dumps(entry)
    assert lf.pending_ids(ref) == [eid]


@pytest.mark.parametrize("remote", [True, False], ids=["with a remote", "with no remote"])
def test_a_write_is_in_the_log_before_its_ref_moves(benches, start_server, tmp_path, remote):
    """Rules 381 and 384, item 4: at the moment git starts to move the ref of a write, of a command and of the server,
    the log holds the write's entry whole, with the action id the new commit carries and a part on that ref, and no
    mark after it."""
    bench = benches(remote)
    stopper = lf.Stopper(tmp_path, lf.log_file())
    name = bench.coduck.opened(bench.run("review", "new", bench.note(g.DESCRIPTION), env=stopper.env))
    server = start_server(stopper.env, gs.quiet_server())
    server.act_ok(name, "direct", "reply", thread="conversation", body="Read the guide again.")
    bench.ok("review", "note", "add", bench.note("Waits for the second look."), env=stopper.env)

    seen = []
    for call in stopper.calls():
        for ref, new in call.moves().items():
            if new is None or not ref.startswith(lf.RECORD):
                continue
            assert call.log is not None, f"there was no log when git moved {ref}"
            records = lf.records(call.log)
            eid = action_of(bench.store, new)
            (at,) = [record for record in records if record.kind == "entry" and record.payload["entry"]["id"] == eid]
            assert ref in [part["ref"] for part in at.payload["entry"]["parts"]]
            assert [record.kind for record in records[at.number :] if record.kind == "applied"] == []
            seen.append((ref, eid))
    assert [ref for ref, _ in seen] == [g.review_ref(name)] * 3


def test_a_write_answers_before_anything_is_pushed(benches, start_server, tmp_path):
    """Rules 381 and 382: a write of the server answers while the push of the writes before it is held on its way,
    and so does a command's, which never pushes; both stay pending in the log until the push the remote took, after
    which the copy is the local ref and nothing is pending."""
    bench = benches()
    assert bench.remote is not None
    name = bench.open()
    ref = g.review_ref(name)
    pushing = rf.logging_git(tmp_path)
    pushing.hold("push")
    server = start_server(pushing.env, rf.quick(soon=1))
    until(lambda: pushing.pushes(), timeout=20, what="a push on its way")

    server.act_ok(name, "direct", "reply", thread="conversation", body="Read the guide again.")
    replied = bench.run("review", "reply", "conversation", bench.note("It is read."), env=pushing.env)

    assert (replied.status, replied.err) == (0, "")
    assert rf.refs_of(bench.remote).get(ref) is None
    assert pushing.ended() == []
    assert [action for _, action in lf.carried(bench.store, bench.tip(ref))][-2:] == lf.pending_ids(ref)[-2:]
    pushing.release("push")
    # The records of what the remote took are durable before the copy moves, so the test waits for both.
    until(lambda: rf.refs_of(bench.remote).get(ref) == bench.tip(ref) and lf.pending_ids(ref) == [] and g.rev_parse(bench.store, lf.copy_of(ref)) == bench.tip(ref), timeout=30, what="the push of every write")
    assert g.rev_parse(bench.store, lf.incoming_of(ref)) == bench.tip(ref)
    assert lf.ref_problems(bench.store) == []


def test_with_no_remote_an_entry_leaves_the_log_once_its_commit_is_durable(benches, start_server, tmp_path):
    """Rules 381 and 384, items 10 and 11: with no remote, the local ref is its own copy, and an entry leaves the log
    once its mark is written: after each write nothing is pending or held and the log holds no entry of an earlier
    write; a write stopped after its ref moved and before its mark is still in the log, and the next command writes
    the mark and takes it out. The log's header names the state repository by the first commit of its main."""
    bench = benches(remote=False)
    stopper = lf.Stopper(tmp_path, lf.log_file())
    name = bench.open()
    ref = g.review_ref(name)
    server = start_server(None, gs.quiet_server())
    root = g.history(bench.store, MAIN)[-1]

    left = []
    for write in (lambda: server.act_ok(name, "direct", "reply", thread="conversation", body="Read it again."), lambda: bench.ok("review", "note", "add", bench.note("Waits."))):
        write()
        eid = action_of(bench.store, bench.tip(ref))
        left.append((lf.pending_ids(ref), lf.held_ids(), set(lf.entry_ids()) <= {eid}))
    stopper.arm("after")
    stopped = bench.run("review", "reply", "conversation", bench.note("Stopped before its mark."), env=stopper.env)
    stopped_at = bench.tip(ref)
    in_the_log = lf.records()
    listed = bench.run("review", "list", cwd=tmp_path)

    assert left == [([], [], True)] * 2
    header = lf.records()[0]
    assert (header.number, header.kind, header.payload["state"]) == (1, "header", root)
    assert stopped.status == -9
    assert (in_the_log[-1].kind, in_the_log[-1].payload["entry"]["id"]) == ("entry", action_of(bench.store, stopped_at))
    assert listed.status == 0, listed.err
    assert bench.tip(ref) == stopped_at
    assert (lf.pending_ids(ref), lf.held_ids(), set(lf.entry_ids()) <= {action_of(bench.store, stopped_at)}) == ([], [], True)
    assert lf.records()[-1].kind == "applied"
    assert g.refs(bench.store, lf.FETCHED) == {}


@pytest.mark.parametrize("first", ["command", "server"])
def test_a_server_and_a_command_writing_at_once_make_two_entries_in_order(benches, start_server, tmp_path, first):
    """Rules 382 and 384, item 12: two real processes write one review at once. The first is held at the git that
    moves its ref, which it starts holding the write lock; the second does not answer and appends nothing while the
    first holds it; once the first goes on, both write, the first's entry and commit before the second's, each with its
    own action id, and nothing is lost or made twice."""
    bench = benches()
    name = bench.open()
    ref = g.review_ref(name)
    stopper = lf.Stopper(tmp_path, lf.log_file())
    server = start_server(stopper.env if first == "server" else None, gs.quiet_server())
    answers: list[Response] = []

    def by_server() -> None:
        answers.append(server.act(name, "direct", "reply", thread="conversation", body="The server writes."))

    def by_command() -> subprocess.Popen[str]:
        return bench.coduck.spawn(bench.repo.worktree, "review", "reply", "conversation", bench.note("The command writes."), env=stopper.env if first == "command" else None)

    stopper.arm("hold")
    writing = threading.Thread(target=by_server)
    if first == "command":
        proc = by_command()
        stopper.wait_held()
        entries = len(lf.entry_ids())
        writing.start()
    else:
        writing.start()
        stopper.wait_held()
        entries = len(lf.entry_ids())
        proc = by_command()
    time.sleep(1)
    waiting = (answers == [], proc.poll() is None, len(lf.entry_ids()))
    stopper.release()
    writing.join(60)
    done = bench.coduck.finish(proc, 60)

    assert waiting == (True, True, entries)
    assert (done.status, done.err) == (0, "")
    assert [answer.status for answer in answers] == [200]
    order = [AGENT, REVIEWER] if first == "command" else [REVIEWER, AGENT]
    written = lf.carried(bench.store, bench.tip(ref))[-2:]
    assert [g.commit_info(bench.store, sha).author_name for sha, _ in written] == order
    ids = [action for _, action in written]
    assert len(set(ids)) == 2
    assert [eid for eid in lf.entry_ids() if eid in ids] == ids
    assert lf.pending_ids(ref)[-2:] == ids
    bodies = [event["body"] for event in g.read_review(bench.store, name).threads["conversation"] if event["type"] == "message"]
    assert bodies[-2:] == (["The command writes.", "The server writes."] if first == "command" else ["The server writes.", "The command writes."])


@dataclass
class Run:
    """A scripted run of writes, pushes the remote takes and refuses, a replay on what the remote moved, a try again
    and a drop, every process of it with the stopper on its path, and the step at which the stopper is armed."""

    bench: Bench
    stopper: lf.Stopper
    start_server: Callable
    stop: str
    mode: str
    armed_on: dict[str, str] = field(default_factory=dict)

    @property
    def env(self) -> dict[str, str | None]:
        return self.stopper.env

    def command(self, *args: object, outside: bool = False) -> Result:
        return self.bench.run(*args, env=self.env, cwd=self.bench.tmp_path if outside else None)

    def review(self) -> str:
        (name,) = g.stored(self.bench.store)
        return name

    def here(self, step: str) -> None:
        """Arms the stopper just before what a step writes, where the run stops there, and keeps the refs as they are
        then."""
        if step == self.stop:
            self.armed_on.update(g.refs(self.bench.store, "refs/"))
            self.stopper.arm(self.mode)


def open_step(run: Run) -> None:
    run.here("open")
    run.command("review", "new", run.bench.note(g.DESCRIPTION))


def server_reply(run: Run) -> None:
    server = run.start_server(run.env, gs.quiet_server())
    run.here("server reply")
    try:
        server.act(run.review(), "direct", "reply", thread="conversation", body="The reviewer reads the guide.")
    except (http.client.HTTPException, OSError):
        pass
    server.stop()


def head_and_note(run: Run) -> None:
    g.commit_files(run.bench.repo.worktree, {"extra.txt": "One more file.\n"}, "Add one more file")
    run.here("head and note")
    run.command("review", "note", "add", run.bench.note("The branch moved on."))


def record_at_copies(store: Path) -> bool:
    copies = g.refs(store, lf.FETCHED)
    return all(copies.get(lf.copy_of(ref)) == tip for ref, tip in g.refs(store, lf.RECORD).items())


def accepted_push(run: Run) -> None:
    run.here("accepted push")
    server = run.start_server(run.env, rf.quick(soon=1))
    assert server.proc is not None
    until(lambda: server.proc.poll() is not None or record_at_copies(run.bench.store), timeout=30, what="the push the remote took")  # type: ignore[union-attr]
    server.stop()


def refused_push(run: Run) -> None:
    assert run.bench.remote is not None
    rf.declining(run.bench.remote)
    run.command("review", "reply", "conversation", run.bench.note("The agent answers while the remote refuses."))
    server = run.start_server(run.env, rf.quick(soon=1))
    rf.until_view(server, rf.failed, 30, "a push the remote refused")
    server.stop()
    rf.accepting(run.bench.remote)


def replay_step(run: Run) -> None:
    store = run.bench.store
    run.command("issue", "new", "-p", "1-coduck", "-t", "Keep the log whole", outside=True)
    run.command("issue", "set", rf.ISSUE, "title", "Push the state soon", outside=True)
    run.command("issue", "set", rf.ISSUE, "state", "paused", outside=True)
    copy = g.commit_of(store, lf.copy_of(MAIN))
    theirs = lf.main_commit(store, copy, {f"issues/{rf.ISSUE}.md": sf.issue("Push the whole state", state="in progress", text="The state repository goes to its remote soon after a change.")})
    lf.fetched(store, MAIN, theirs)
    run.here("replay")
    lf.replay(run.bench.tmp_path, [MAIN], env=run.env)


def held_of(text: str) -> str:
    (found,) = [lf.entry_id(entry) for entry in lf.actions().held() if text in json.dumps(entry)]
    return found


def try_again(run: Run) -> None:
    title = held_of("Push the state soon")
    run.command("issue", "set", rf.ISSUE, "title", TITLE, outside=True)
    run.here("try again")
    run.command("held", "retry", title, outside=True)


def drop_step(run: Run) -> None:
    run.command("held", "drop", held_of("paused"), outside=True)


STEPS: list[tuple[str, Callable[[Run], None]]] = [
    ("open", open_step),
    ("server reply", server_reply),
    ("head and note", head_and_note),
    ("accepted push", accepted_push),
    ("refused push", refused_push),
    ("replay", replay_step),
    ("try again", try_again),
    ("drop", drop_step),
]
# Each place a stop can fall between a record and its mark: just before and just after the ref move that follows an
# entry of a command, of the server, and of a head recorded before an author's note; an accepted push's records; a
# replay's record; a try again's record; and, last, the move of the recovery that finishes a stopped open, stopped in
# its turn. A refused push and a drop move no ref, and take in comes with the fetch of a later increment.
STOPS = [(step, mode, False) for step in ("open", "server reply", "head and note", "accepted push", "replay", "try again") for mode in ("before", "after")] + [("open", "before", True)]


@pytest.mark.parametrize(("step", "mode", "again"), STOPS, ids=[f"{step} {mode}" + (", its recovery stopped" if again else "") for step, mode, again in STOPS])
def test_the_local_ref_is_always_its_copy_with_the_pending_parts_applied(benches, start_server, tmp_path, step, mode, again):
    """Rule 383: after every step of a scripted run, each local ref of the state repository is its copy with the
    pending parts on it applied in the log's order, each as one commit, and no action id is on two commits of a ref.
    One step is stopped by a kill just before or just after the git that moves its refs: until the next command each
    ref it moves reads as it was before the step or as the step set it, and the next command finishes the step, the
    commit the stopped process made or was making on its ref."""
    bench = benches()
    stopper = lf.Stopper(tmp_path, lf.log_file())
    run = Run(bench, stopper, start_server, step, mode)

    for name, act in STEPS:
        act(run)
        if name == step:
            stopped = stopper.stopped()
            assert stopped is not None, f"the step {name} was not stopped"
            moves = stopped.moves()
            now = g.refs(bench.store, "refs/")
            assert {ref: now.get(ref) for ref in moves} == {ref: run.armed_on.get(ref) if mode == "before" else new for ref, new in moves.items()}
            if again:
                stopper.arm("after")
                assert bench.run("review", "list", env=stopper.env, cwd=tmp_path).status == -9
                assert stopper.stopped() != stopped
            listed = bench.run("review", "list", cwd=tmp_path)
            assert listed.status == 0, listed.err
            after = g.refs(bench.store, "refs/")
            assert [ref for ref, new in moves.items() if new is not None and not (ref in after and g.is_ancestor(bench.store, new, after[ref]))] == []
        assert lf.ref_problems(bench.store) == [], f"after the step {name}"


@pytest.mark.parametrize("mode", ["before", "after"])
def test_a_stop_after_a_replays_verdicts_is_finished_by_the_next_command(benches, tmp_path, mode):
    """Rules 383 and 384, item 8: a replay on a main another instance moved writes its record replayed with its
    verdicts, then moves the refs and the copy at once, then the mark. Stopped just before or just after that move, the
    next command finishes it from the record: the copy is the remote's main, main is it with the entry that landed on
    it, the entry that did not land is held back, and each is so once."""
    bench = benches()
    store = bench.store
    bench.ok("issue", "new", "-p", "1-coduck", "-t", "Keep the log whole", cwd=tmp_path)
    landing = lf.entry_ids()[-1]
    bench.ok("issue", "set", rf.ISSUE, "title", "Push the state soon", cwd=tmp_path)
    holding = lf.entry_ids()[-1]
    copy = g.commit_of(store, lf.copy_of(MAIN))
    theirs = lf.main_commit(store, copy, {f"issues/{rf.ISSUE}.md": sf.issue("Push the whole state", state="todo", text="The state repository goes to its remote soon after a change.")})
    lf.fetched(store, MAIN, theirs)
    stopper = lf.Stopper(tmp_path, lf.log_file())
    stopper.arm(mode)

    stopped = lf.replay(tmp_path, [MAIN], env=stopper.env)
    kinds = [record.kind for record in lf.records()]
    listed = bench.run("review", "list", cwd=tmp_path)

    assert stopped.status == -9
    assert kinds[-1] == "replayed"
    assert listed.status == 0, listed.err
    assert g.commit_of(store, lf.copy_of(MAIN)) == theirs
    assert [action for _, action in lf.carried(store, bench.tip(MAIN), theirs)] == [landing]
    assert (lf.pending_ids(MAIN), lf.held_ids()) == ([landing], [holding])
    files = sf.files_at(store)
    assert "issues/20-keep-the-log-whole.md" in files
    assert "\n# Push the whole state\n" in files[f"issues/{rf.ISSUE}.md"]
    assert [record.kind for record in lf.records()].count("replayed") == 1
    assert lf.ref_problems(store) == []


@pytest.mark.parametrize("where", ["main", "a review"])
def test_recovery_never_drops_a_commit_no_entry_made(benches, tmp_path, where):
    """Rules 383 and 393: a write stopped between its entry and its ref move leaves its entry for the next holder of
    the lock; when a hand has meanwhile added a commit to that ref, recovery never builds the ref again: the commit by
    hand stays where it is, the entry stays in the log, and coduck state problems names the ref."""
    bench = benches()
    store = bench.store
    name = bench.open()
    ref = MAIN if where == "main" else g.review_ref(name)
    problems_before = bench.run("state", "problems", cwd=tmp_path)
    stopper = lf.Stopper(tmp_path, lf.log_file())
    stopper.arm("before")
    if where == "main":
        stopped = bench.run("issue", "new", "-p", "1-coduck", "-t", "Stopped before its ref moved", env=stopper.env, cwd=tmp_path)
    else:
        stopped = bench.run("review", "reply", "conversation", bench.note("Stopped before its ref moved."), env=stopper.env)
    eid = lf.entry_ids()[-1]
    if where == "main":
        hand = sf.hand_commit(store, {"products/3-by-hand.md": "# By hand\n"})
    else:
        hand = g.rewrite_files(store, name, {"PR.md": g.DESCRIPTION + "\nA line by hand.\n"})

    listed = bench.run("review", "list", cwd=tmp_path)
    again = bench.run("review", "list", cwd=tmp_path)
    problems = bench.run("state", "problems", cwd=tmp_path)

    assert stopped.status == -9
    assert (listed.status, again.status) == (0, 0), listed.err
    assert bench.tip(ref) == hand
    assert eid in lf.entry_ids()
    shown = "main" if where == "main" else name
    assert shown not in problems_before.out
    assert shown in problems.out


TORN = ["in its length", "in its digest", "in its payload", "before its newline"]


@pytest.mark.parametrize("cut", TORN)
def test_a_torn_tail_is_cut_at_recovery_and_nothing_else_is_lost(benches, tmp_path, cut):
    """Rule 384, items 2 and 3: a last record cut short, as a stop in the middle of an append leaves it, is a torn
    tail. The next holder of the lock cuts it back to the last whole record and goes on: every record before it stays
    as it was, the entries pending before stay pending, and the write appends after them."""
    bench = benches()
    name = bench.open()
    ref = g.review_ref(name)
    bench.ok("review", "note", "add", bench.note("Waits for the second look."))
    bench.ok("review", "reply", "conversation", bench.note("Read it again."))
    log = lf.log_file()
    whole = log.read_bytes()
    pending = lf.pending_ids(ref)
    last = lf.entries()[-1]
    frame = lf.framed({"kind": "entry", "format": 1, "entry": last | {"id": "f" * 32}})
    digest = frame.index(b" ") + 1
    ends = {"in its length": 1, "in its digest": digest + 20, "in its payload": digest + 65 + 10, "before its newline": len(frame) - 1}
    log.write_bytes(whole + frame[: ends[cut]])

    replied = bench.run("review", "reply", "conversation", bench.note("Written after the torn tail."))

    assert (replied.status, replied.err) == (0, "")
    assert log.read_bytes().startswith(whole)
    records = lf.records()
    assert "f" * 32 not in lf.entry_ids()
    assert lf.pending_ids(ref) == [*pending, action_of(bench.store, bench.tip(ref))]
    assert [record.kind for record in records][-2:] == ["entry", "applied"]
    assert lf.ref_problems(bench.store) == []


def three_pending(bench: Bench) -> tuple[str, list[int]]:
    """A review with three writes pending on it besides its open, and the numbers of their entries' records."""
    name = bench.open()
    bench.ok("review", "note", "add", bench.note("Waits for the second look."))
    bench.ok("review", "reply", "conversation", bench.note("Read it again."))
    bench.ok("review", "reply", "conversation", bench.note("And once more."))
    return name, [record.number for record in lf.records() if record.kind == "entry"]


@pytest.mark.parametrize("damage", ["digest", "no json", "unknown kind"])
@pytest.mark.parametrize("which", ["in the middle", "the last whole record"])
def test_a_broken_record_in_the_middle_stops_writes_and_says_where(benches, start_server, tmp_path, damage, which):
    """Rule 384, item 2: a whole record whose digest does not match, whose payload is no JSON, or of a kind this
    version does not know, is a broken log, in the middle and as the last record alike, since only a record cut short is
    torn. Every write of a command and of the server is refused with words that name the file and the record; reads go
    on; nothing is written and nothing after the record is dropped; mended by hand, the writes go on."""
    bench = benches()
    name, numbers = three_pending(bench)
    log = lf.log_file()
    whole = log.read_bytes()
    number = numbers[2] if which == "in the middle" else len(lf.records())
    lf.damaged(log, number, damage)
    damaged_log = log.read_bytes()
    refs = g.refs(bench.store, "refs/")
    server = start_server(None, gs.quiet_server())

    by_command = bench.run("review", "reply", "conversation", bench.note("Not written."))
    by_server = server.act(name, "direct", "reply", thread="conversation", body="Not written either.")
    shown = bench.run("review", "show")
    listed = bench.run("review", "list", cwd=tmp_path)
    read = server.get(server.at(name))

    assert (by_command.status, by_command.out) == (1, "")
    assert broken_words(number).fullmatch(by_command.err.removeprefix("coduck: ").removesuffix("\n")), by_command.err
    assert by_server.status == 409
    assert broken_words(number).fullmatch(by_server.json["error"]), by_server.json
    assert (shown.status, listed.status, read.status) == (0, 0, 200)
    assert g.refs(bench.store, "refs/") == refs
    assert log.read_bytes() == damaged_log

    log.write_bytes(whole)
    mended = bench.run("review", "reply", "conversation", bench.note("Written once it was mended."))
    assert (mended.status, mended.err) == (0, "")


@pytest.mark.parametrize("last", ["pending, its last step marked", "pending, its last step unfinished", "with nothing to apply"])
def test_a_log_of_another_state_repository_is_never_applied(benches, tmp_path, last):
    """Rule 384, item 7: a log whose header names another state repository, by the first commit of its main, is never
    applied here. While it holds something to apply, an entry pending or a step stopped before its mark, none of it
    reaches a ref of this state repository, every write is refused with words that name the file, and the file stays as
    it was; one that holds nothing to apply is written anew with this state repository's header by the first write,
    which lands."""
    bench = benches(remote=last != "with nothing to apply")
    bench.open()
    if last == "pending, its last step unfinished":
        stopper = lf.Stopper(tmp_path, lf.log_file())
        stopper.arm("before")
        assert bench.run("review", "reply", "conversation", bench.note("Stopped before its mark."), env=stopper.env).status == -9
    other = SimpleNamespace(state=tmp_path / "other-state")
    sf.seed(other, lf.FILES, message="Another state repository\n", remote=False)
    there = sf.state_path(other)
    copied = there.parent / lf.LOG
    shutil.copyfile(lf.log_file(), copied)
    refs = g.refs(there, "refs/")
    env = {"XDG_STATE_HOME": str(other.state)}

    made = bench.run("issue", "new", "-p", "1-coduck", "-t", "Mine", env=env, cwd=tmp_path)
    listed = bench.run("review", "list", env=env, cwd=tmp_path)

    assert listed.status == 0, listed.err
    assert g.refs(there, "refs/coduck/") == {}
    if last == "with nothing to apply":
        assert (made.status, made.err) == (0, "")
        assert lf.records(copied)[0].payload["state"] == g.history(there, MAIN)[-1]
        assert "issues/20-mine.md" in sf.files_at(there)
        return
    assert (made.status, made.out) == (1, "")
    assert made.err.startswith(f"coduck: the log of actions of {copied} ") and made.err.endswith(f"{BROKEN_END}\n"), made.err
    assert g.refs(there, "refs/") == refs
    assert copied.read_bytes() == lf.log_file().read_bytes()


@pytest.mark.parametrize("where", ["its header", "an entry"])
def test_a_log_in_a_format_this_version_does_not_know_stops_writes(benches, start_server, tmp_path, where):
    """Rule 384, items 2 and 7: a record of a format this version does not know, the header's or an entry's, stops
    every write with words that name the file and the record, and the server pushes nothing of the state repository,
    while reads go on and the file stays as it was."""
    bench = benches()
    assert bench.remote is not None
    name, numbers = three_pending(bench)
    log = lf.log_file()
    number = 1 if where == "its header" else numbers[1]
    lf.damaged(log, number, "unknown format")
    damaged_log = log.read_bytes()
    refs = g.refs(bench.store, "refs/")
    remote_refs = rf.refs_of(bench.remote)

    by_command = bench.run("review", "note", "add", bench.note("Not written."))
    server = start_server(None, rf.quick(soon=1))
    by_server = server.act(name, "direct", "reply", thread="conversation", body="Not written either.")
    time.sleep(3)
    read = server.get(server.at(name))

    assert (by_command.status, by_command.out) == (1, "")
    assert broken_words(number).fullmatch(by_command.err.removeprefix("coduck: ").removesuffix("\n")), by_command.err
    assert (by_server.status, read.status) == (409, 200)
    assert rf.refs_of(bench.remote) == remote_refs
    assert g.refs(bench.store, "refs/") == refs
    assert log.read_bytes() == damaged_log
