"""What the tests of the entries of main and of the comments refs share, rules 391 and 392: a state repository whose
remote cannot be reached, so that every write stays pending in the log of actions; another instance of it in a state
folder of its own, whose comments ref comes in as a fetch brings it; the replay; the entries held back; and the
values of the line of what a commit was made over."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
import storedfixtures as st

MAIN = sf.MAIN
# The name another instance writes under, so that its commits are told apart from this instance's.
OTHER = "other-agent"
# A folder in the test's own folder that is never made, so that every push fails and every write stays in the log.
UNREACHABLE = Path("remotes") / "unreachable.git"


def offline(isolated, files: dict) -> Path:
    """The state repository with the files given, made by plumbing, whose remote cannot be reached, so that every
    write stays pending in the log; the remote's copy of main is its first commit, as a push the remote took leaves
    it. Answers its path."""
    first = sf.seed(isolated, files, remote=False)
    store = sf.state_path(isolated)
    g.git(store, "config", "remote.origin.url", str(isolated.state.parent / UNREACHABLE))
    g.git(store, "update-ref", lf.copy_of(MAIN), first)
    return store


def came_in_on_main(store: Path, parent: str, files: dict) -> str:
    """A commit another instance made on main over parent, with the files given, that a fetch brought in; answers
    it."""
    commit = lf.main_commit(store, parent, files)
    lf.fetched(store, MAIN, commit)
    return commit


@dataclass(frozen=True)
class Other:
    """Another instance of the state repository: a copy of it in a state folder of its own, with the environment of
    a command that writes there."""

    store: Path
    env: dict[str, str | None]


def other_instance(store: Path, tmp_path: Path) -> Other:
    """Another instance whose state repository holds what this one holds now, as one that fetched it would."""
    folder = tmp_path / "other"
    shutil.copytree(store, folder / "coduck" / sf.FOLDER, symlinks=True)
    return Other(folder / "coduck" / sf.FOLDER, {"XDG_STATE_HOME": str(folder)})


def came_in(store: Path, other: Other, ref: str) -> str:
    """Brings the other instance's ref, with its objects, into the state repository as what the remote holds of it,
    under refs/incoming/, as a fetch does, and answers its commit."""
    g.git(other.store, "push", "-q", str(store), f"{ref}:{lf.incoming_of(ref)}")
    return g.commit_of(store, lf.incoming_of(ref))


def replayed(cwd: Path, *refs: str) -> None:
    """Builds the refs again on what came in, rule 389, under the lock in a process of its own."""
    done = lf.replay(cwd, refs)
    assert done.status == 0, done.err


def held() -> list[tuple]:
    """Of each entry held back, newest first, its id, its kind, its thing and its reasons, as GET /api/held gives
    them, rule 390."""
    return [(item["id"], item["kind"], item["thing"], item["reasons"]) for item in lf.actions().held_items()]


def leaves(value: object) -> list[object]:
    """Every value at the end of a JSON value's mappings and lists."""
    if isinstance(value, dict):
        return [leaf for item in value.values() for leaf in leaves(item)]
    if isinstance(value, list):
        return [leaf for item in value for leaf in leaves(item)]
    return [value]


def made_over(store: Path, sha: str) -> dict:
    """The line of what the commit's action was made over, rule 351."""
    return st.parts_of(g.commit_info(store, sha).message)[1]


def subject(store: Path, sha: str) -> str:
    return g.commit_info(store, sha).message.split("\n", 1)[0]


def stamped(store: Path, sha: str) -> tuple[str, str]:
    """The author and the committer lines of a commit: names, addresses and times."""
    header = g.git(store, "cat-file", "commit", sha).partition("\n\n")[0]
    found = dict(line.split(" ", 1) for line in header.splitlines() if line.startswith(("author ", "committer ")))
    return found["author"], found["committer"]


def after(store: Path, ref: str, commit: str | None = None) -> list[str]:
    """The commits of the ref's first parent chain after the commit given, or all of them for None, oldest first."""
    return g.history(store, ref if commit is None else f"{commit}..{ref}")[::-1]


def sides(text: str) -> dict[str, list[str]]:
    """The two sides of the one conflict a text merged by git holds between its markers, by their labels."""
    lines = text.split("\n")
    start = next(n for n, line in enumerate(lines) if line.startswith("<<<<<<< "))
    middle = lines.index("=======", start)
    end = next(n for n in range(middle, len(lines)) if lines[n].startswith(">>>>>>> "))
    return {lines[start].removeprefix("<<<<<<< "): lines[start + 1 : middle], lines[end].removeprefix(">>>>>>> "): lines[middle + 1 : end]}
