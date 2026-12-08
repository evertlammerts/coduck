"""The table of how a thread on lines of an issue follows them through main: the issue as main holds it when the
thread is written on its lines 8 and 9, what is done on main after, the file as main holds it then, and where the
thread is: the lines it sits on while it is current, and for an outdated one the place where the diff from the
text it was written on to main puts its lines, or no place. Lines count the whole file, its header included."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import gitfixtures as g
import statefixtures as sf

ISSUE = "19-threads-keep-their-lines"
PATH = f"issues/{ISSUE}.md"
TITLE = "Threads keep their lines"
TEXT = "The page reads each comment from its ref.\nA thread on lines follows them through main.\nThe command prints where each thread is now.\n\nA last paragraph closes the text."
BEFORE = sf.issue(TITLE, state="todo", text=TEXT)
# The thread sits on the second and third lines of the text.
LINES = (8, 9)
OTHER = "20-another-issue"
FILES = sf.PRODUCTS | {PATH: BEFORE, f"issues/{OTHER}.md": sf.issue("Another issue", state="todo")}
NEW_TEXT = "The first new line.\nThe second new line.\nThe third new line."
THREADED = "A thread on lines follows them through main.\nThe command prints where each thread is now.\n"
INSERTED = BEFORE.replace("The page reads", "Two lines come first now.\nThey push the rest down.\nThe page reads")
EDITED = BEFORE.replace("where each thread is now", "where each thread sits now")
DELETED = BEFORE.replace(THREADED, "")
UNREADABLE = BEFORE.replace("state: todo\n", "")
FROM_A_CLONE = BEFORE.replace("The page reads", "One line from a clone.\nThe page reads")


@dataclass(frozen=True)
class Hand:
    """A commit on main made by hand, as another program would: the files given take the place of theirs."""

    files: dict[str, str | None]


@dataclass(frozen=True)
class Command:
    """A coduck command that changes the issue by a commit on main, and what it reads on standard input."""

    args: tuple[str, ...]
    input: str | None = None


@dataclass(frozen=True)
class Merged:
    """A clone of the state repository commits the files given while the command changes main, then merges main and
    pushes the merge commit."""

    files: dict[str, str]
    command: Command


@dataclass(frozen=True)
class Rewritten:
    """Main's commit, the one the thread was written on, is made again by hand with the same tree, and the old commit
    is pruned, so that the state repository no longer holds it."""


@dataclass(frozen=True)
class Case:
    """What is done on main, the issue's file as main holds it after, and the thread's position and place then, each
    None where it has none."""

    name: str
    done: Hand | Command | Merged | Rewritten
    after: str
    position: tuple[int, int] | None
    place: tuple[int, int] | None


LABEL = Command(("issues", "add", ISSUE, "labels", "comments"))

CASES = [
    Case("unchanged", Hand({f"issues/{OTHER}.md": sf.issue("Another issue", state="in progress")}), BEFORE, (8, 9), (8, 9)),
    Case("lines inserted above", Hand({PATH: INSERTED}), INSERTED, (10, 11), (10, 11)),
    Case("a label added to the header", LABEL, sf.issue(TITLE, state="todo", labels=["comments"], text=TEXT), (10, 11), (10, 11)),
    Case("the title changed", Command(("issues", "set", ISSUE, "title", "Threads", "follow", "their", "lines")), sf.issue("Threads follow their lines", state="todo", text=TEXT), (8, 9), (8, 9)),
    Case("a line in the range edited", Hand({PATH: EDITED}), EDITED, None, (8, 9)),
    Case("the range deleted", Hand({PATH: DELETED}), DELETED, None, (7, 7)),
    Case("the text replaced", Command(("issues", "text", ISSUE, "-"), NEW_TEXT + "\n"), sf.issue(TITLE, state="todo", text=NEW_TEXT), None, (7, 9)),
    Case("a merge from a clone", Merged({PATH: FROM_A_CLONE}, LABEL), sf.issue(TITLE, state="todo", labels=["comments"], text="One line from a clone.\n" + TEXT), (11, 12), (11, 12)),
    Case("the file became unreadable", Hand({PATH: UNREADABLE}), UNREADABLE, (7, 8), (7, 8)),
    # A thread names the text it was written on, which main still holds when its commit is made again, rule 353.
    Case("the commit is unknown", Rewritten(), BEFORE, (8, 9), (8, 9)),
]


def follow(case: Case, isolated: sf.Isolated, coduck, cwd: Path) -> None:
    """Does on main of the test's state repository what the case says, running coduck in cwd."""
    path = sf.state_path(isolated)
    done = case.done
    if isinstance(done, Hand):
        sf.hand_commit(path, done.files)
    elif isinstance(done, Command):
        coduck.ok(cwd, *done.args, input=done.input)
    elif isinstance(done, Merged):
        clone = sf.clone(path, cwd / "clone")
        g.commit_files(clone, done.files, "Add a line in a clone")
        coduck.ok(cwd, *done.command.args, input=done.command.input)
        g.git(clone, "fetch", "-q", "origin")
        g.merge_into_branch(clone, "origin/main")
        pushed = sf.push(clone)
        assert pushed.returncode == 0, pushed.stderr
    else:
        old = sf.head(path)
        info = g.commit_info(path, old)
        again = sf.make_commit(path, info.tree, info.parents, "Bring in the files again\n", sf.HAND, sf.T1)
        g.update_ref(path, sf.MAIN, again, old)
        # What the repository holds of the remote's main keeps the old commit, rules 383 and 386, until the hand that
        # makes it unknown rewrites that too.
        for ref, sha in g.refs(path, g.REMOTES_SIDE).items():
            if ref.endswith("/heads/main") and sha == old:
                g.git(path, "update-ref", ref, again, old)
        g.prune_unreachable(path)
