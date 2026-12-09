"""Rules 381, 382 and 384, item 4, in the implementation: every git CoDuck starts makes the objects it writes and the
refs it moves durable by its own settings; a write makes its entry durable before its ref moves and the folder of the
loose ref it moved durable after; and the log costs a write no git process, with a remote and pending entries as with
none."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import gitfixtures as g
import gitstarts as gs
import logfixtures as lf
import remotefixtures as rf
import statefixtures as sf
from conftest import REVIEWER
from pagefixtures import until

DURABLE = ("committed,reference", "fsync")


def test_every_git_coduck_starts_makes_its_objects_and_refs_durable(repo, coduck, note, isolated, start_server, tmp_path):
    """Every git that a command or the server starts, for reads, writes, the test push of a remote and the server's
    push alike, takes core.fsync=committed,reference and core.fsyncMethod=fsync, as the real git reads its settings
    for that start, whatever the repository's configuration and the user's say."""
    asking = lf.Asking(tmp_path)
    bare = g.init_bare(tmp_path / "remotes" / "state.git")
    pids: list[int] = []

    def run(cwd: Path, *args: object) -> str:
        proc = coduck.spawn(cwd, *args, env=asking.env)
        pids.append(proc.pid)
        result = coduck.finish(proc, 60)
        assert result.status == 0, result.err
        return result.out

    name = coduck.opened(coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    run(repo.worktree, "review", "comment", "calc.py:13", note("Say why the mean rounds."))
    run(tmp_path, "state", "remote", "set", str(bare))
    run(repo.worktree, "review", "show")
    run(tmp_path, "review", "list")
    run(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Keep every write")
    server = start_server(asking.env, rf.quick(soon=1))
    assert server.proc is not None
    pids.append(server.proc.pid)
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    store = sf.state_path(isolated)
    until(lambda: rf.refs_of(bare).get(g.review_ref(name)) == g.commit_of(store, g.review_ref(name)), timeout=30, what="the push of the review")
    server.stop()

    starts = [start for start in asking.starts() if start["parent"] in pids]
    commands = {arg for start in starts for arg in start["args"] if not arg.startswith("-")}
    assert {"update-ref", "push", "cat-file", "commit-tree"} <= commands
    assert [start["args"] for start in starts if (start["fsync"], start["method"]) != DURABLE] == []


def test_a_write_makes_its_log_and_the_folders_of_the_refs_it_moved_durable(repo, coduck, note, isolated, monkeypatch):
    """Rule 381: of the fsyncs a write of the server's makes, one is of the log while its ref still holds the commit
    before the write, and one, after the ref moved, of the folder that holds the ref's loose file, so that git's rename
    into place is durable too."""
    from coduck import common, review

    name = coduck.opened(coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    ref = g.review_ref(name)
    store = sf.state_path(isolated)
    before = g.commit_of(store, ref)
    place = review.place_of(name)
    synced: list[tuple[tuple[int, int], str | None]] = []
    real = os.fsync

    def fsync(handle: int) -> None:
        found = os.fstat(handle)
        synced.append(((found.st_dev, found.st_ino), g.rev_parse(store, ref)))
        real(handle)

    with monkeypatch.context() as patched:
        patched.setattr(os, "fsync", fsync)
        review.act(place, common.Writer(REVIEWER, "reviewer"), "reply", review.action_of({"kind": "reply", "thread": "conversation", "body": "Durable once answered."}))
    after = g.commit_of(store, ref)

    def key(path: Path) -> tuple[int, int]:
        found = os.stat(path)
        return found.st_dev, found.st_ino

    assert (store / ref).is_file(), "the review's ref is a loose ref"
    assert [tip for at, tip in synced if at == key(lf.log_file())][:1] == [before]
    assert after in [tip for at, tip in synced if at == key((store / ref).parent)]


@pytest.mark.parametrize("writer", ["command", "server"])
def test_a_write_runs_no_git_process_for_the_log(repo, coduck, note, isolated, start_server, tmp_path, writer):
    """Rule 382: the log costs a write one lock, its fsyncs and the signal, and no git process: a write starts the
    same git commands, as many times each, with a remote and entries pending as with no remote, none of them names
    the log, and one of them moves a ref, the ref written."""
    sf.seed(isolated, lf.FILES, remote=False)
    name = coduck.opened(coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    ref = g.review_ref(name)
    starts = gs.Starts(tmp_path)
    server = start_server(starts.env, gs.quiet_server()) if writer == "server" else None

    def write(text: str) -> list[gs.Start]:
        if server is None:
            return starts.ok(coduck, repo.worktree, "review", "reply", "conversation", note(text))
        return starts.during(server, lambda: server.act_ok(name, "direct", "reply", thread="conversation", body=text))

    write("The first answer, which reads what later ones keep.")
    alone = write("An answer with no remote.")
    lf.remote_set(coduck, tmp_path, tmp_path)
    write("An answer the remote has not taken.")
    write("Another one.")
    pending = write("An answer with two before it pending.")

    assert len(lf.pending_ids(ref)) == 3
    assert gs.counted(pending) == gs.counted(alone), starts.report("the write with entries pending", pending) + "\n" + starts.report("the write with no remote", alone)
    assert [start for start in pending + alone if any(lf.LOG in arg for arg in start.args)] == []
    assert [start.command for start in pending if start.command == "update-ref"] == ["update-ref"]
    (moving,) = [start for start in pending if start.command == "update-ref"]
    assert ref in moving.given
