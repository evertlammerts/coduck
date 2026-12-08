"""Rules 425 to 427, as git.py builds them: the trees a batch walks read as ls-tree reads them, a path that names a
link, a submodule, a folder or a step outside the tree among them; the trees a write builds are written in one
mktree with the ids git gives them and its blobs as they are; and an operation reads its refs once, follows its own
writes, and reads them anew after a write that failed, under a lock it took and once it has ended."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

import gitstarts as gs
from coduck import clones
from coduck import git as coduck_git

GIT = shutil.which("git") or "git"
REF = "refs/heads/feature"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def long(option: str) -> str:
    """git's long option of the name."""
    return "-" * 2 + option


def written(git_dir: Path, *args: str, input: bytes | None = None) -> str:
    return subprocess.run([GIT, long(f"git-dir={git_dir}"), *args], input=input, capture_output=True, check=True).stdout.decode(errors="surrogateescape").strip()


def blob(git_dir: Path, data: bytes) -> str:
    return written(git_dir, "hash-object", "-w", long("stdin"), input=data)


def tree(git_dir: Path, entries: list[tuple[str, str, str, str]]) -> str:
    return written(git_dir, "mktree", "-z", input="".join(f"{mode} {kind} {sha}\t{name}\0" for mode, kind, sha, name in entries).encode())


def commit(git_dir: Path, top: str, *parents: str) -> str:
    return written(git_dir, "-c", "user.name=Example", "-c", "user.email=", "commit-tree", top, *(arg for parent in parents for arg in ("-p", parent)), input=b"a commit\n")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    found = tmp_path / "objects.git"
    written(found, "init", long("quiet"), long("bare"))
    # git's list of the variables that name a repo is asked once in a process, before any log starts here.
    coduck_git.ignored_variables()
    return found


@pytest.fixture
def held(repo: Path) -> str:
    """A commit whose tree holds a plain file, an executable, a link, a submodule, an empty folder and folders two deep,
    with names that sort differently as files and as folders."""
    text, other = blob(repo, b"one line\n"), blob(repo, b"other\n")
    written(repo, "mktree", input=b"")
    inner = tree(repo, [("100644", "blob", text, "deep.txt")])
    folder = tree(repo, [("100644", "blob", other, "notes.md"), ("040000", "tree", inner, "inner")])
    top = tree(
        repo,
        [
            ("100644", "blob", text, "a.txt"),
            ("100755", "blob", other, "run.sh"),
            ("120000", "blob", blob(repo, b"a.txt"), "link"),
            ("160000", "commit", "1" * 40, "module"),
            ("040000", "tree", EMPTY_TREE, "empty"),
            ("040000", "tree", folder, "a"),
            ("100644", "blob", other, "a-b"),
        ],
    )
    return commit(repo, top)


def test_the_batch_lists_a_tree_as_ls_tree_does(repo, held):
    # A ref's name is read by ls-tree itself, never by the batch, so it gives what ls-tree gives.
    written(repo, "update-ref", "refs/heads/main", held)

    walked = (coduck_git.tree_items(repo, held), coduck_git.tree_with_folders(repo, held), coduck_git.tree_listing(repo, held), coduck_git.list_tree(repo, held))
    by_ls_tree = (coduck_git.tree_items(repo, "refs/heads/main"), coduck_git.tree_with_folders(repo, "refs/heads/main"), coduck_git.tree_listing(repo, "refs/heads/main"), coduck_git.list_tree(repo, "refs/heads/main"))

    assert [list(found.items()) for found in walked] == [list(found.items()) for found in by_ls_tree]
    assert "a/inner/deep.txt" in walked[0] and "empty" in walked[1] and "module" in walked[3]


def test_files_at_and_tree_entry_read_each_kind_of_entry(repo, held):
    asked = ["a.txt", "run.sh", "a/inner/deep.txt", "a", "link", "module", "empty", "missing.txt", "missing/below.txt", "a.txt/below", "link/below", "a//notes.md", "./a.txt", "a/../a.txt", ""]

    found = coduck_git.files_at(repo, held, asked)
    entries = {path: coduck_git.tree_entry(repo, held, path) for path in asked}

    assert found == {
        "a.txt": b"one line\n",
        "run.sh": b"other\n",
        "a/inner/deep.txt": b"one line\n",
        "a": False,
        "link": False,
        "module": False,
        "empty": False,
        "missing.txt": None,
        "missing/below.txt": None,
        "a.txt/below": False,
        "link/below": False,
        "a//notes.md": False,
        "./a.txt": False,
        "a/../a.txt": False,
        "": False,
    }
    assert {path: entry[:2] for path, entry in entries.items() if entry is not None} == {
        "a.txt": ("100644", "blob"),
        "run.sh": ("100755", "blob"),
        "a/inner/deep.txt": ("100644", "blob"),
        "a": ("040000", "tree"),
        "link": ("120000", "blob"),
        "module": ("160000", "commit"),
        "empty": ("040000", "tree"),
    }
    assert coduck_git.files_at(repo, None, ["a.txt"]) == {"a.txt": False}


def test_a_tree_is_written_in_one_mktree_with_the_ids_git_gives(repo, tmp_path, monkeypatch):
    one, two = blob(repo, b"one\n"), blob(repo, b"two\n")
    files = {"review.json": one, "threads/b.jsonl": two, "threads/a.jsonl": one, "threads/a/inner.txt": two, "edits/x.patch": one}
    # git's own index builds the same tree, which settles what its id is.
    index = tmp_path / "index"
    for path, sha in files.items():
        subprocess.run([GIT, long(f"git-dir={repo}"), "update-index", long("add"), long("cacheinfo"), f"100644,{sha},{path}"], env=os.environ | {"GIT_INDEX_FILE": str(index)}, check=True)
    by_git = subprocess.run([GIT, long(f"git-dir={repo}"), "write-tree"], env=os.environ | {"GIT_INDEX_FILE": str(index)}, capture_output=True, check=True).stdout.decode().strip()
    log = gs.Starts(tmp_path / "log")
    monkeypatch.setenv("PATH", str(log.env["PATH"]))

    made = coduck_git.write_tree(repo, files)
    empty = coduck_git.write_tree(repo, {})

    assert made == by_git
    assert empty == EMPTY_TREE
    assert [start.args[-2:] for start in log.since(0, os.getpid())] == [("-z", long("batch")), ("-z", long("batch"))]


def test_blobs_are_written_in_one_hash_object_as_they_are(repo, tmp_path, monkeypatch):
    # Attributes that would turn line ends and filter every file, which a write of CoDuck's must not apply.
    (repo / "info").mkdir(exist_ok=True)
    (repo / "info" / "attributes").write_text("* text eol=crlf filter=shout\n")
    written(repo, "config", "filter.shout.clean", "tr a-z A-Z")
    contents = [b"one\nline\n", b"", b"\x00binary\r\n"]
    log = gs.Starts(tmp_path / "log")
    monkeypatch.setenv("PATH", str(log.env["PATH"]))

    ids = coduck_git.hash_blobs(repo, contents)
    starts = log.since(0, os.getpid())

    assert ids == [written(repo, "hash-object", long("stdin"), input=data) for data in contents]
    assert coduck_git.read_blobs(repo, ids) == contents
    assert [start.args[-3:] for start in starts if "hash-object" in start.args] == [("-w", long("no-filters"), long("stdin-paths"))]
    assert coduck_git.hash_blobs(repo, []) == []


def test_an_operation_reads_its_refs_once_and_follows_its_own_writes(repo, held, tmp_path, monkeypatch):
    first = commit(repo, EMPTY_TREE)
    second, third, fourth = (commit(repo, EMPTY_TREE, parent) for parent in (first, held, first))
    written(repo, "update-ref", REF, first)
    log = gs.Starts(tmp_path / "log")
    monkeypatch.setenv("PATH", str(log.env["PATH"]))
    own = os.getpid()

    with coduck_git.operation():
        before = coduck_git.ref_commit(repo, REF)
        # Another writer moves the ref, which the operation read already.
        written(repo, "update-ref", REF, second)
        kept = (coduck_git.ref_commit(repo, REF), coduck_git.refs(repo, "refs/heads/"))
        listed = len(log.since(0, own))
        with pytest.raises(coduck_git.GitError):
            coduck_git.update_ref(repo, REF, third, before)
        anew = coduck_git.ref_commit(repo, REF)
        coduck_git.update_ref(repo, REF, third, anew)
        coduck_git.transaction(repo, [f"create {REF}-more {fourth}", f"update {REF} {fourth} {third}"])
        own_writes = (coduck_git.ref_commit(repo, REF), coduck_git.ref_commit(repo, f"{REF}-more"))
        coduck_git.transaction(repo, [f"delete {REF}-more {fourth}"])
        deleted = coduck_git.ref_commit(repo, f"{REF}-more")
        reads_after = [start.args for start in log.since(0, own)[listed:] if "update-ref" not in start.args]
    written(repo, "update-ref", REF, first)
    after = coduck_git.ref_commit(repo, REF)

    assert (before, kept) == (first, (first, {REF: first}))
    assert listed == 1
    assert anew == second
    assert own_writes == (fourth, fourth)
    assert deleted is None
    # Only the read after the failed write lists the refs again.
    assert len(reads_after) == 1 and "for-each-ref" in reads_after[0]
    assert after == first


@pytest.mark.parametrize("wrote", [True, False], ids=["another writer appended to the log", "a hand moved the ref"])
def test_a_lock_taken_reads_the_refs_anew_where_another_writer_wrote(repo, isolated, wrote):
    """Rule 382: the lock forgets the refs an operation listed where a CoDuck process wrote since, as the stamp of the
    log of actions tells, and keeps them where only a hand moved a ref, which the compare and swap of a write meets."""
    first = commit(repo, EMPTY_TREE)
    second = commit(repo, EMPTY_TREE, first)
    written(repo, "update-ref", REF, first)
    log = isolated.state / "coduck" / "actions.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(b"")

    with coduck_git.operation():
        before = coduck_git.ref_commit(repo, REF)
        written(repo, "update-ref", REF, second)
        if wrote:
            # What an append of another writer leaves the stamp, a size of its own; recovery cuts this torn tail.
            log.write_bytes(b"0")
        unlocked = coduck_git.ref_commit(repo, REF)
        with clones.held():
            locked = coduck_git.ref_commit(repo, REF)

    assert (before, unlocked, locked) == (first, first, second if wrote else first)


def test_a_setting_written_in_an_operation_is_read_anew(repo):
    with coduck_git.operation():
        unset = coduck_git.settings(["remote.origin.url"], git_dir=repo)
        coduck_git.set_config(repo, "remote.origin.url", "https://example.test/state.git")
        given = coduck_git.settings(["remote.origin.url"], git_dir=repo)
        coduck_git.unset_config(repo, "remote.origin.url")
        taken = coduck_git.settings(["remote.origin.url"], git_dir=repo)

    assert (unset, given, taken) == ({}, {"remote.origin.url": "https://example.test/state.git"}, {})


def test_what_a_process_remembers_ends_with_it_and_with_its_path(tmp_path, monkeypatch):
    bare = tmp_path / "bare.git"
    written(bare, "init", long("quiet"), long("bare"))
    coduck_git.ignored_variables()
    log = gs.Starts(tmp_path / "log")
    monkeypatch.setenv("PATH", str(log.env["PATH"]))

    def asked(question) -> tuple[object, int]:
        before = len(log.since(0, os.getpid()))
        return question(), len(log.since(0, os.getpid())) - before

    with coduck_git.remembering():
        first = [asked(lambda: coduck_git.is_bare(bare)), asked(lambda: coduck_git.is_bare(bare)), asked(lambda: coduck_git.is_repository(bare))]
        shutil.rmtree(bare)
        gone = [asked(lambda: coduck_git.is_bare(bare)), asked(lambda: coduck_git.is_repository(bare))]
        written(bare, "init", long("quiet"), long("bare"))
        again = asked(lambda: coduck_git.is_bare(bare))
    outside = [asked(lambda: coduck_git.is_bare(bare)), asked(lambda: coduck_git.is_bare(bare))]

    assert first == [(True, 1), (True, 0), (True, 0)]
    assert gone == [(None, 1), (False, 0)]
    assert again == (True, 1)
    assert outside == [(True, 1), (True, 1)]
