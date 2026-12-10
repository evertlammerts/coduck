"""Rules 425 and 426 as git.py holds them against what changes under a process: a batch answers for the repository as
it is, after a gc pruned what it read and after the repository was replaced at its path; a read of a stalled batch
ends within its time and ending the batches never waits on one; a batch retired by the cap starts no more; two
readers of one batch that fails halfway through an answer each get their own; a read and a write need no temporary
folder of the system; files_at reads a ref's name by a git of its own; and what a process remembers of the state
repository follows its configuration."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

import gitfixtures as g
import gitstarts as gs
import system
from coduck import common, review
from coduck import git as coduck_git
from coduck import state as store

GIT = shutil.which("git") or "git"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
FIRST, SECOND = b"read by the first reader\n" * 40000, b"read by the second reader\n"


def long(option: str) -> str:
    """git's long option of the name."""
    return "-" * 2 + option


def written(git_dir: Path, *args: str, input: bytes | None = None) -> str:
    return subprocess.run([GIT, long(f"git-dir={git_dir}"), *args], input=input, capture_output=True, check=True).stdout.decode(errors="surrogateescape").strip()


def blob(git_dir: Path, data: bytes) -> str:
    return written(git_dir, "hash-object", "-w", long("stdin"), input=data)


def commit(git_dir: Path, top: str, *parents: str) -> str:
    return written(git_dir, "-c", "user.name=Example", "-c", "user.email=", "commit-tree", top, *(arg for parent in parents for arg in ("-p", parent)), input=b"a commit\n")


def with_file(git_dir: Path, name: str, data: bytes) -> str:
    return written(git_dir, "mktree", input=f"100644 blob {blob(git_dir, data)}\t{name}\n".encode())


def bare(path: Path) -> Path:
    written(path, "init", long("quiet"), long("bare"))
    return path


def gone(pid: int, timeout: float = 10) -> bool:
    deadline = time.monotonic() + timeout
    while system.alive(pid):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


@pytest.fixture
def objects(tmp_path: Path) -> Iterator[Path]:
    found = bare(tmp_path / "objects.git")
    # git's list of the variables that name a repo is asked once in a process, before any log starts here.
    coduck_git.ignored_variables()
    yield found
    coduck_git.end_batches()


def test_a_batch_answers_for_a_commit_a_gc_pruned_as_a_fresh_cat_file_does(objects):
    kept = commit(objects, EMPTY_TREE)
    pruned = commit(objects, with_file(objects, "a.txt", b"pruned\n"), kept)
    written(objects, "update-ref", "refs/heads/main", kept)
    written(objects, "update-ref", "refs/heads/gone", pruned)
    written(objects, "repack", "-a", "-d", "-q")
    before = (coduck_git.object_type(objects, pruned), list(coduck_git.commit_times(objects, [pruned])))
    written(objects, "update-ref", "-d", "refs/heads/gone")
    written(objects, "reflog", "expire", long("expire=now"), long("all"))
    written(objects, "gc", long("prune=now"), "-q")
    fresh = subprocess.run([GIT, long(f"git-dir={objects}"), "cat-file", "-t", pruned], capture_output=True, check=False).returncode

    after = (coduck_git.object_type(objects, pruned), coduck_git.commit_times(objects, [pruned]), coduck_git.object_type(objects, kept))

    assert before == ("commit", [pruned])
    assert fresh != 0
    assert after == (None, {}, "commit")


def test_a_pack_added_restarts_no_batch_and_a_pack_gone_restarts_it_once(objects, tmp_path, monkeypatch):
    first = commit(objects, with_file(objects, "a.txt", b"packed first\n"))
    written(objects, "update-ref", "refs/heads/main", first)
    written(objects, "repack", "-d", "-q")
    starts = gs.Starts(tmp_path / "log")
    monkeypatch.setenv("PATH", str(starts.env["PATH"]))
    own = os.getpid()

    read_first = coduck_git.read_objects(objects, [f"{first}:a.txt"])
    second = commit(objects, with_file(objects, "b.txt", b"packed second\n"), first)
    written(objects, "update-ref", "refs/heads/main", second)
    written(objects, "repack", "-d", "-q")
    added = (coduck_git.read_objects(objects, [f"{second}:b.txt"]), len(starts.since(0, own)))
    written(objects, "repack", "-a", "-d", "-q")
    after_gone = (coduck_git.read_objects(objects, [f"{first}:a.txt", f"{second}:b.txt"]), coduck_git.object_type(objects, second))
    batches = [start for start in starts.since(0, own) if start.command == "cat-file"]

    assert read_first == [("blob", b"packed first\n")]
    assert added == ([("blob", b"packed second\n")], 1)
    assert after_gone == ([("blob", b"packed first\n"), ("blob", b"packed second\n")], "commit")
    assert len(batches) == 2 and all(long("batch-command") in start.args for start in batches)


def test_a_batch_answers_for_a_repository_replaced_at_its_path(objects, tmp_path):
    held = commit(objects, with_file(objects, "a.txt", b"in the first repository\n"))
    written(objects, "update-ref", "refs/heads/main", held)
    written(objects, "repack", "-a", "-d", "-q")
    before = coduck_git.object_type(objects, held)
    objects.rename(tmp_path / "moved.git")
    bare(objects)

    assert (before, coduck_git.object_type(objects, held), coduck_git.read_objects(objects, [f"{held}:a.txt"])) == ("commit", None, [None])


def test_the_listing_shows_a_review_whose_branch_was_pruned_with_no_clone(repo, coduck, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.commit_of(repo.worktree, "HEAD")
    g.git(repo.root, "gc", "-q")
    try:
        before = [entry["clone"] for entry in review.listing()["reviews"]]
        shown = review.review_view(name)["review"]["head"]
        g.git(repo.root, "worktree", "remove", long("force"), str(repo.worktree))
        g.git(repo.root, "branch", "-D", repo.branch)
        g.git(repo.root, "reflog", "expire", long("expire=now"), long("all"))
        g.git(repo.root, "gc", long("prune=now"), "-q")

        after = [entry["clone"] for entry in review.listing()["reviews"]]
        view = review.review_view(name)
    finally:
        coduck_git.end_batches()

    assert (before, shown) == ([{"path": str(repo.git_dir.resolve())}], head)
    assert after == [None]
    assert view["review"]["head"] == head


def test_a_read_of_a_stalled_batch_ends_within_its_time_as_a_git_that_timed_out(objects, monkeypatch):
    data = blob(objects, SECOND)
    coduck_git.read_blobs(objects, [data])
    pid = coduck_git.batch(objects).pid
    assert pid is not None
    monkeypatch.setattr(coduck_git, "READ_SECONDS", 1)
    raised: list[Exception] = []
    reader = threading.Thread(target=lambda: raised.extend(catch(lambda: coduck_git.read_blobs(objects, [data]))))
    os.kill(pid, signal.SIGSTOP)
    try:
        reader.start()
        reader.join(20)
        stopped = gone(pid)
    finally:
        os.kill(pid, signal.SIGKILL) if system.alive(pid) else None
        reader.join(20)

    assert not reader.is_alive()
    assert [type(error) for error in raised] == [coduck_git.Stopped]
    assert str(raised[0]) == "git cat-file did not end within 1 seconds, so it was stopped"
    assert stopped
    assert coduck_git.read_blobs(objects, [data]) == [SECOND]


def catch(call) -> list[Exception]:
    try:
        call()
    except Exception as error:  # noqa: BLE001
        return [error]
    return []


def test_ending_the_batches_never_waits_on_a_stalled_one(objects, monkeypatch):
    data = blob(objects, SECOND)
    coduck_git.read_blobs(objects, [data])
    stalled = coduck_git.batch(objects)
    pid = stalled.pid
    assert pid is not None
    monkeypatch.setattr(coduck_git, "GRACE", 1)
    answers: list[object] = []
    reader = threading.Thread(target=lambda: answers.extend(catch(lambda: answers.append(coduck_git.read_blobs(objects, [data])))))
    ender = threading.Thread(target=coduck_git.end_batches)
    os.kill(pid, signal.SIGSTOP)
    try:
        reader.start()
        deadline = time.monotonic() + 10
        while not stalled.lock.locked() and time.monotonic() < deadline:
            time.sleep(0.01)
        started = time.monotonic()
        ender.start()
        ender.join(20)
        took = time.monotonic() - started
        reader.join(20)
    finally:
        os.kill(pid, signal.SIGKILL) if system.alive(pid) else None
        ender.join(20)
        reader.join(20)

    assert not ender.is_alive() and not reader.is_alive()
    assert took < 4
    assert gone(pid)
    assert answers == [[SECOND]] or [type(answer) for answer in answers] == [coduck_git.GitError]


def test_a_batch_retired_by_the_cap_starts_no_more(objects, tmp_path, monkeypatch):
    other = bare(tmp_path / "other.git")
    data = blob(objects, SECOND)
    monkeypatch.setattr(coduck_git, "LIVE", 1)
    retired = coduck_git.batch(objects)
    coduck_git.batch(other)

    with pytest.raises(coduck_git.Retired):
        retired.contents([data])
    started = retired.pid

    assert started is None
    assert coduck_git.read_blobs(objects, [data]) == [SECOND]


def test_two_readers_of_a_batch_that_fails_halfway_through_an_answer_each_get_their_own(objects, monkeypatch):
    first, second = blob(objects, FIRST), blob(objects, SECOND)
    coduck_git.read_blobs(objects, [second])
    shared = coduck_git.batch(objects)
    pids: list[int | None] = [shared.pid]
    waiting = threading.Event()
    reads = [0]
    more = coduck_git.Batch.more

    def failing(self, deadline: float, seconds: float) -> None:
        # The first reader's git is killed with part of its answer read and the second reader waiting on the lock.
        reads[0] += 1
        if reads[0] == 3:
            waiting.set()
            time.sleep(0.3)
            assert self.proc is not None
            os.kill(self.proc.pid, signal.SIGKILL)
        more(self, deadline, seconds)

    monkeypatch.setattr(coduck_git.Batch, "more", failing)
    answers: dict[str, list[object]] = {"first": [], "second": []}
    readers = {
        "first": threading.Thread(target=lambda: answers["first"].extend(catch(lambda: answers["first"].append(coduck_git.read_blobs(objects, [first]))))),
        "second": threading.Thread(target=lambda: (waiting.wait(10), answers["second"].extend(catch(lambda: answers["second"].append(coduck_git.read_blobs(objects, [second])))))),
    }
    for reader in readers.values():
        reader.start()
    for reader in readers.values():
        reader.join(30)
    pids.append(shared.pid)

    assert all(not reader.is_alive() for reader in readers.values())
    assert answers == {"first": [[FIRST]], "second": [[SECOND]]}
    assert pids[0] != pids[1]


def test_a_read_and_a_write_of_the_state_repository_need_no_temporary_folder(isolated, monkeypatch):
    where = store.make()
    coduck_git.end_batches()
    monkeypatch.setattr(tempfile, "tempdir", str(isolated.home / "no-such-folder"))
    writer = common.Writer("agent", common.AGENT)

    read = store.read()
    made = store.write(writer, lambda snapshot: store.Made("add a note", {"notes.md": b"A note.\n"}))
    starts = gs.Starts(isolated.home.parent / "log")
    monkeypatch.setenv("PATH", str(starts.env["PATH"]))
    starts.refuse("hash-object")
    with pytest.raises(coduck_git.GitError, match="hash-object is refused"):
        store.write(writer, lambda snapshot: store.Made("add a second note", {"later.md": b"Later.\n"}))

    assert read.commit is not None and made["version"] is not None
    assert store.read().files["notes.md"] == b"A note.\n"
    assert [path.name for path in where.iterdir() if path.name.startswith("coduck-")] == []
    assert not (isolated.home / "no-such-folder").exists()


def test_files_at_reads_a_refs_name_by_a_git_of_its_own(objects):
    held = commit(objects, with_file(objects, "a.txt", b"one line\n"))
    written(objects, "update-ref", "refs/heads/main", held)

    assert coduck_git.files_at(objects, "refs/heads/main", ["a.txt", "b.txt"]) == {"a.txt": b"one line\n", "b.txt": None}
    assert coduck_git.files_at(objects, held[:12], ["a.txt"]) == {"a.txt": b"one line\n"}
    with pytest.raises(coduck_git.GitError):
        coduck_git.files_at(objects, "refs/heads/none", ["a.txt"])


def test_a_state_repository_given_a_worktree_by_hand_is_refused_by_a_warm_process(isolated):
    where = store.make()
    writer = common.Writer("agent", common.AGENT)
    main = written(where, "rev-parse", "refs/heads/main")

    with coduck_git.remembering():
        assert store.repository() == where
        written(where, "config", "core.bare", "false")
        with pytest.raises(store.Unreadable, match="with a worktree"):
            store.write(writer, lambda snapshot: store.Made("add a note", {"notes.md": b"A note.\n"}))

    assert written(where, "rev-parse", "refs/heads/main") == main


def test_a_broken_configuration_is_refused_by_a_warm_process_as_by_a_fresh_one(isolated):
    where = store.make()

    with coduck_git.remembering():
        with coduck_git.operation():
            store.version()
        with (where / "config").open("a") as config:
            config.write("[broken\n")
        with coduck_git.operation(), pytest.raises(store.Unreadable) as warm:
            store.version()
    with pytest.raises(store.Unreadable) as fresh:
        store.version()
    (where / "config").write_text((where / "config").read_text().replace("[broken\n", ""))

    assert str(warm.value) == str(fresh.value)


def test_blobs_are_written_in_a_repository_whose_path_holds_a_line_break(tmp_path):
    odd = bare(tmp_path / "new\nline.git")

    ids = coduck_git.hash_blobs(odd, [b"one\n", b"", b"two\n"])

    assert ids == [blob(odd, data) for data in (b"one\n", b"", b"two\n")]
    assert [path.name for path in odd.iterdir() if path.name.startswith("coduck-")] == []
    coduck_git.end_batches()


def test_a_submodule_entry_whose_commit_the_repository_lacks_names_no_object_and_restarts_no_batch(objects):
    """git answers `missing` for such an entry before 2.51 and `submodule` from it on; the batch reads both alike."""
    kept = blob(objects, SECOND)
    top = written(objects, "mktree", input=f"160000 commit {'1' * 40}\tduck\n100644 blob {kept}\tkept.txt\n".encode())
    names = [f"{top}:duck", f"{top}:kept.txt"]
    coduck_git.read_blobs(objects, [kept])
    shared = coduck_git.batch(objects)
    pid = shared.pid

    ids = coduck_git.object_ids(objects, names)
    contents = coduck_git.read_objects(objects, names)

    assert ids == [None, (kept, "blob")]
    assert contents == [None, ("blob", SECOND)]
    assert shared.pid == pid


@pytest.mark.parametrize("with_content", [False, True], ids=["info", "contents"])
def test_the_answer_submodule_is_read_as_no_object_and_the_next_answer_in_step(objects, with_content):
    """What git 2.51 and later answer for a submodule entry, fed to the reader as git writes it in the -Z mode."""
    kept = blob(objects, SECOND)
    one = coduck_git.Batch(objects)
    one.held += f"{'1' * 40} submodule\0{kept} blob {len(SECOND)}\0".encode() + (SECOND + b"\0" if with_content else b"")

    answers = [one.answer(with_content, time.monotonic() + 10, 10) for _ in range(2)]

    assert answers == [None, (kept, "blob", SECOND if with_content else b"")]
    assert bytes(one.held) == b""
