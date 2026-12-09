"""Rule 426: one cat-file in its batch command mode for each repository a process reads, started at its first read and
shared by every reader of objects, which finds an object written after it started, loose or in a new pack; a batch
that dies is started once more for the request, and a second failure is git's error; and nothing of a batch outlives
the command or the server that started it."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pytest

import gitfixtures as g
import gitstarts as gs
import latencyfixtures as lf
import system
from coduck import git as coduck_git
from conftest import CoDuck, environment

# The git of the machine, by its path, which writes the objects of a test past the stand-in that logs the readers.
GIT = shutil.which("git")
# The two hyphens of git's long options, which no text of the tests holds as such.
LONG = "-" * 2
BEFORE, LOOSE, PACKED = b"written before the batch started\n", b"written loose after it started\n", b"written into a pack of its own\n"


def written(git_dir: Path, *args: str, input: bytes | None = None) -> str:
    assert GIT is not None
    return subprocess.run([GIT, f"{LONG}git-dir={git_dir}", *args], input=input, capture_output=True, check=True).stdout.decode().strip()


def packed(git_dir: Path, ids: list[str]) -> list[str]:
    """Writes the objects into a new pack of their own and takes their loose files away; answers those still loose."""
    written(git_dir, "pack-objects", "-q", str(git_dir / "objects" / "pack" / "pack"), input="".join(f"{sha}\n" for sha in ids).encode())
    written(git_dir, "prune-packed")
    return [sha for sha in ids if (git_dir / "objects" / sha[:2] / sha[2:]).exists()]


def gone(pid: int, timeout: float = 10) -> bool:
    deadline = time.monotonic() + timeout
    while system.alive(pid):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


def in_batch_mode(start: gs.Start) -> bool:
    return start.command == "cat-file" and LONG + "batch-command" in start.given


def cat_files(log: gs.Starts, parent: int) -> list[gs.Start]:
    """Every cat-file that the process started, in any mode."""
    return [start for start in log.since(0, parent) if start.command == "cat-file"]


@pytest.fixture
def objects(tmp_path: Path) -> Path:
    """A bare repository that holds one blob, BEFORE."""
    repo = tmp_path / "objects.git"
    written(repo, "init", "-q", LONG + "bare")
    written(repo, "hash-object", "-w", LONG + "stdin", input=BEFORE)
    return repo


@pytest.fixture
def log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> gs.Starts:
    """The stand-in for git on the PATH of this process, which logs every git CoDuck's readers start here."""
    found = gs.Starts(tmp_path)
    path = found.env["PATH"]
    assert path is not None
    monkeypatch.setenv("PATH", path)
    return found


def test_a_batch_reads_what_was_written_after_it_started(objects, log):
    own = os.getpid()
    before = written(objects, "hash-object", LONG + "stdin", input=BEFORE)
    first = coduck_git.read_blobs(objects, [before])
    started = log.since(0, own)
    loose = written(objects, "hash-object", "-w", LONG + "stdin", input=LOOSE)
    loose_read = (coduck_git.read_blobs(objects, [loose]), coduck_git.object_type(objects, loose))
    tree = written(objects, "mktree", input=f"100644 blob {loose}\tnotes.txt\n".encode())
    commit = written(objects, "commit-tree", tree, input=b"Written after the batch started\n")
    loose_left = packed(objects, [loose, tree, commit])
    found = coduck_git.read_objects(objects, [commit])[0]
    packed_read = (
        None if found is None else found[0],
        coduck_git.tree_entries(objects, [f"{commit}:"]),
        coduck_git.list_tree(objects, commit),
        coduck_git.files_at(objects, commit, ["notes.txt"]),
    )
    newest = written(objects, "hash-object", "-w", LONG + "stdin", input=PACKED)
    loose_left += packed(objects, [newest])
    newest_read = (coduck_git.read_blobs(objects, [newest]), coduck_git.object_ids(objects, [newest, f"{commit}:notes.txt"]))
    later = log.since(0, own)[len(started) :]

    assert first == [BEFORE]
    assert [in_batch_mode(start) for start in started if start.command == "cat-file"] == [True]
    assert later == []
    assert (loose_left, len(list((objects / "objects" / "pack").glob("*.pack")))) == ([], 2)
    assert loose_read == ([LOOSE], "blob")
    assert packed_read == ("commit", [{"notes.txt": loose}], {"notes.txt": loose}, {"notes.txt": LOOSE})
    assert newest_read == ([PACKED], [(newest, "blob"), (loose, "blob")])


def test_a_batch_that_dies_is_started_again_once(objects, log):
    own = os.getpid()
    before = written(objects, "hash-object", LONG + "stdin", input=BEFORE)
    other = written(objects, "hash-object", "-w", LONG + "stdin", input=LOOSE)

    first = coduck_git.read_blobs(objects, [before])
    assert [in_batch_mode(start) for start in cat_files(log, own)] == [True], "the first read started no single batch"
    (killed,) = cat_files(log, own)
    os.kill(killed.pid, signal.SIGKILL)
    assert gone(killed.pid)
    again = coduck_git.read_blobs(objects, [other])
    after_one = cat_files(log, own)
    assert [in_batch_mode(start) for start in after_one] == [True, True], "the read after the batch died started no single batch more"
    os.kill(after_one[-1].pid, signal.SIGKILL)
    assert gone(after_one[-1].pid)
    log.refuse("cat-file")
    with pytest.raises(coduck_git.GitError):
        coduck_git.read_blobs(objects, [before])
    after_two = cat_files(log, own)
    log.refuse(None)
    afterwards = coduck_git.read_blobs(objects, [other])

    assert (first, again, afterwards) == ([BEFORE], [LOOSE], [LOOSE])
    # The dead batch is started once more for the request, which then fails as git's error, and the next request
    # starts a batch of its own.
    assert len(after_two) == 3
    assert len(cat_files(log, own)) == 4


def opened(repo: g.Repo, coduck: CoDuck, note: Callable[[str], Path]) -> str:
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


def run(coduck: CoDuck, cwd: Path, log: gs.Starts, *args: str) -> int:
    """Runs a command in a session of its own, so that its group is its alone, until it ends; answers its pid."""
    proc = subprocess.Popen(coduck.command(*args), cwd=cwd, env=environment(log.env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    proc.communicate(timeout=60)
    return proc.pid


def shown(repo, coduck, start_server, log, note, tmp_path) -> int:
    opened(repo, coduck, note)
    return run(coduck, repo.worktree, log, "review", "show")


def listed(repo, coduck, start_server, log, note, tmp_path) -> int:
    return run(coduck, tmp_path, log, "issue", "list", "-a")


def refused(repo, coduck, start_server, log, note, tmp_path) -> int:
    opened(repo, coduck, note)
    return run(coduck, repo.worktree, log, "review", "reply", "no-such-thread", str(note("Nobody reads this.")))


def interrupted(repo, coduck, start_server, log, note, tmp_path) -> int:
    opened(repo, coduck, note)
    proc = subprocess.Popen(coduck.command("review", "wait", "-t", "60"), cwd=repo.worktree, env=environment(log.env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        lf.settled(log, proc.pid, 0.3)
        proc.send_signal(signal.SIGINT)
        proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
    return proc.pid


def stopped(repo, coduck, start_server, log, note, tmp_path) -> int:
    name = opened(repo, coduck, note)
    server = start_server(log.env)
    server.review(name)
    assert server.proc is not None
    # The server alone is asked to end, as the service manager asks it, and not its group, which would end its git too.
    os.kill(server.proc.pid, signal.SIGTERM)
    server.proc.wait(timeout=60)
    return server.proc.pid


ENDINGS = {"show": shown, "a list of issues": listed, "a refusal": refused, "wait, interrupted": interrupted, "the server, stopped": stopped}


@pytest.mark.parametrize("ending", ENDINGS.values(), ids=ENDINGS.keys())
def test_a_command_leaves_no_batch_running(ending, repo, coduck, start_server, log, note, tmp_path):
    pid = ending(repo, coduck, start_server, log, note, tmp_path)

    left = [start for start in log.since(0, pid) if system.alive(start.pid)]
    group = system.group_members(pid)
    batches = [start for start in log.since(0, pid) if in_batch_mode(start)]

    assert batches != [], log.report("the command, which started no cat-file in its batch command mode,", log.since(0, pid))
    assert (left, group) == ([], [])
