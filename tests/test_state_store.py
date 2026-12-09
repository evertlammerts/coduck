"""The state repository under products, projects and issues, rules 90, 92, 93 and 97: where it is and how the first write
makes it, the repositories and formats it refuses, what a snapshot of main holds, that a write is one commit on main
that keeps every entry it does not name, that writers who meet all land, the names writes go under, and the history
of each file."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from coduck import common, state
from coduck import git as coduck_git
from conftest import NAMES, VERSION, git_config

MAIN = "refs/heads/main"
AGENT = common.Writer("diff-session", common.AGENT)
REVIEWER = common.Writer("Eva", common.REVIEWER)
# The type of object git keeps under each mode a tree entry can have.
TYPES = {"100644": "blob", "100755": "blob", "120000": "blob", "160000": "commit", "040000": "tree"}
# A commit of another repository, which a submodule entry names and this one does not hold.
SUBMODULE = "1" * 40
MADE = f"make the state repository\n\nCoduck: {VERSION}\n"
README = (
    "# CoDuck's state repository\n\nThis repository holds the products, projects and issues that CoDuck keeps, one Markdown file each in "
    "`products/`, `projects/` and `issues/`. The file `format` holds the version of their format, which CoDuck's README describes in its "
    'section "The state repository". CoDuck changes these files by commits on `main`, and so can you: change a field and leave the '
    "others as they are, and never rename, move or delete a file.\n"
)
# Entries of every kind a hand commit can bring, by path as mode and content, or the commit a submodule names.
FOREIGN: dict[str, tuple[str, str | bytes]] = {
    "README.md": ("100644", "# Kept as the hand wrote it\n"),
    "format": ("100644", "1\n"),
    "notes.txt": ("100644", "notes at the top\n"),
    "run.sh": ("100755", "#!/bin/sh\n"),
    "link": ("120000", "README.md"),
    "sub": ("160000", SUBMODULE),
    ".github/workflows/ci.yml": ("100644", "on: push\n"),
    "issues/1-a.md": ("100644", "# A\n"),
    "issues/2-b.md": ("100755", "# B\n"),
    "issues/3-link.md": ("120000", "1-a.md"),
    "issues/4-sub.md": ("160000", SUBMODULE),
    "issues/5.md": ("100644", b"\xff\xfe is no UTF-8\n"),
    "issues/notes.md": ("100644", "loose notes\n"),
    "issues/2025/6-old.md": ("100644", "# Old\n"),
    "products/1-p.md": ("100644", "# P\n"),
}
WRITER = """
import sys
import time
from pathlib import Path

from coduck import common, state

name, count, signals = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
(signals / f"{name}.ready").touch()
deadline = time.monotonic() + 30
while not (signals / "go").exists():
    if time.monotonic() > deadline:
        sys.exit("no signal to start came")
    time.sleep(0.002)


def adding(k):
    def change(snapshot):
        shared = snapshot.files.get("issues/shared.md", b"")
        files = {"issues/shared.md": shared + f"{name} {k}\\n".encode(), f"issues/{name}-{k}.md": f"{k}\\n".encode()}
        return state.Made(f"add {name} {k} to issues/shared.md", files, {})

    return change


for k in range(count):
    state.write(common.Writer(name, common.AGENT), adding(k))
"""


def main_commit() -> str | None:
    return g.rev_parse(state.path(), MAIN)


def leftovers() -> list[str]:
    """What is in the state folder beside the state repository, the signal of a change, the file changed that every
    write leaves there, rule 422, and the log of actions and its lock, actions.log and write.lock, rules 380 and 382."""
    folder = state.path().parent
    kept = ("changed", "actions.log", "write.lock")
    return sorted(path.name for path in folder.iterdir() if path != state.path() and path.name not in kept) if folder.is_dir() else []


def entries(rev: str, where: Path | None = None) -> dict[str, tuple[str, str, str]]:
    """Every entry of rev's tree at every depth, folders included, as git lists it: mode, type and object id."""
    found = {}
    for entry in g.git(where or state.path(), "ls-tree", "-r", "-t", "-z", rev).split("\0"):
        if entry:
            meta, _, path = entry.partition("\t")
            mode, kind, sha = meta.split()
            found[path] = (mode, kind, sha)
    return found


def blob(data: str | bytes, where: Path | None = None) -> str:
    return coduck_git.hash_blob(where or state.path(), data.encode() if isinstance(data, str) else data)


def tree(items: Mapping[str, tuple[str, str]], where: Path | None = None) -> str:
    """A tree of the items, by path as mode and object id, with a folder for each folder a path names."""
    here: list[str] = []
    folders: dict[str, dict[str, tuple[str, str]]] = {}
    for path, (mode, sha) in items.items():
        top, _, rest = path.partition("/")
        if rest:
            folders.setdefault(top, {})[rest] = (mode, sha)
        else:
            here.append(f"{mode} {TYPES[mode]} {sha}\t{path}")
    here += [f"040000 tree {tree(inside, where)}\t{name}" for name, inside in folders.items()]
    return g.git(where or state.path(), "mktree", input="".join(f"{line}\n" for line in here)).strip()


def planted(spec: Mapping[str, tuple[str, str | bytes]], where: Path | None = None) -> dict[str, tuple[str, str]]:
    """The spec's entries as mode and object id: the content of a file or link stored as a blob."""
    return {path: (mode, str(value) if mode in ("160000", "040000") else blob(value, where)) for path, (mode, value) in spec.items()}


def hand_commit(items: Mapping[str, tuple[str, str]], parents: list[str], author: str = "Hand Writer", when: int | None = None) -> str:
    """A commit of the items that a person made without CoDuck, on the parents."""
    env = {"GIT_AUTHOR_NAME": author, "GIT_COMMITTER_NAME": author} | (g.dated(when) if when else {})
    above = [arg for parent in parents for arg in ("-p", parent)]
    return g.git(state.path(), "commit-tree", tree(items), *above, "-m", f"a change by {author}", env=env).strip()


def seed(spec: Mapping[str, tuple[str, str | bytes]], author: str = "Hand Writer", when: int | None = None) -> str:
    """A state repository made by hand: a bare repository at the state path with one commit on main."""
    g.init_bare(state.path())
    commit = hand_commit(planted(spec), [], author, when)
    g.git(state.path(), "update-ref", MAIN, commit)
    return commit


def seed_foreign() -> str:
    """A state repository made by hand whose main holds an entry of every kind, an empty folder among them, which
    only plumbing makes."""
    g.init_bare(state.path())
    commit = hand_commit(planted(FOREIGN) | {"projects/empty": ("040000", tree({}))}, [])
    g.git(state.path(), "update-ref", MAIN, commit)
    return commit


def worktree_files(worktree: Path) -> dict[str, bytes]:
    return {str(path.relative_to(worktree)): path.read_bytes() for path in worktree.rglob("*") if path.is_file() and ".git" not in path.relative_to(worktree).parts}


def plain(files: Mapping[str, str | bytes]) -> dict[str, tuple[str, str | bytes]]:
    return {path: ("100644", data) for path, data in files.items()}


def adding(files: Mapping[str, str], subject: str = "create issue 1-a", result: dict | None = None) -> Callable[[state.Snapshot], state.Made]:
    """A change that writes the files, whatever main holds."""
    return lambda snapshot: state.Made(subject, {path: text.encode() for path, text in files.items()}, result or {})


def listing(where: Path) -> list[tuple[str, bytes | None]]:
    """Every path under the folder, or the file itself, with the bytes of each file."""
    if where.is_file():
        return [("", where.read_bytes())]
    return sorted((str(path.relative_to(where)), path.read_bytes() if path.is_file() else None) for path in where.rglob("*"))


def refusals() -> dict[str, str]:
    """What each way into the state repository says of what is at its path."""
    ways: dict[str, Callable[[], object]] = {
        "read": state.read,
        "version": state.version,
        "names": state.names,
        "make": state.make,
        "write": lambda: state.write(AGENT, adding({"issues/1-a.md": "# A\n"})),
    }
    found = {}
    for name, way in ways.items():
        try:
            way()
            found[name] = "no refusal"
        except state.Unreadable as error:
            found[name] = str(error)
    return found


def test_reads_before_the_first_write_find_nothing_and_make_nothing(isolated):
    snapshot = state.read()

    assert state.path() == isolated.state / "coduck" / "state.git"
    assert snapshot == state.Snapshot(None, {}, {})
    assert state.version() is None
    assert state.history(snapshot) == {}
    assert state.names() == common.Names("Eva", "oracle-agent")
    assert not (isolated.state / "coduck").exists()


def test_the_first_write_makes_a_bare_repository_on_main_readable_by_its_user_alone(isolated, tmp_path, monkeypatch):
    template = tmp_path / "template"
    g.write_files(template, {"description": "the user's own\n", "hooks/post-update": "#!/bin/sh\nexit 1\n"})
    monkeypatch.setenv("GIT_TEMPLATE_DIR", str(template))
    before = os.umask(0)
    try:
        state.write(AGENT, adding({"issues/1-a.md": "# A\n"}))
        state.write(AGENT, adding({"issues/2-b.md": "# B\n"}, "create issue 2-b"))
    finally:
        os.umask(before)

    where = state.path()
    root = g.commit_info(where, g.history(where, MAIN)[-1])
    local = dict(line.split("=", 1) for line in g.git(where, "config", "-f", str(where / "config"), "-l").splitlines())
    open_to_others = [str(path.relative_to(where)) for path in [where, *where.rglob("*")] if path.lstat().st_mode & 0o077]
    assert open_to_others == []
    assert coduck_git.is_bare(where) is True
    assert g.git(where, "symbolic-ref", "HEAD").strip() == MAIN
    assert {path.name for path in where.iterdir()} & {"hooks", "description", "info"} == set()
    assert {key: local.get(key) for key in ("core.bare", "core.sharedrepository", "receive.denynonfastforwards", "receive.denydeletes", "core.logallrefupdates")} == {
        "core.bare": "true",
        "core.sharedrepository": "0600",
        "receive.denynonfastforwards": "true",
        "receive.denydeletes": "true",
        "core.logallrefupdates": "true",
    }
    assert (root.author_name, root.author_email, root.committer_name, st.without_action(root.message)) == ("coduck", "", "coduck", MADE)
    assert g.tree_files(where, root.sha).keys() == {"README.md", "format"}
    assert g.read_blob(where, root.sha, "README.md") == README
    assert g.read_blob(where, root.sha, "format") == "1\n"
    assert leftovers() == []


def test_a_snapshot_holds_every_entry_but_folders_and_the_plain_files_at_the_top_and_in_the_three_folders(isolated):
    commit = seed_foreign()

    snapshot = state.read()

    assert snapshot.commit == commit
    assert snapshot.entries == {path: state.Entry(*item) for path, item in entries(MAIN).items() if item[1] != "tree"}
    assert sorted(snapshot.entries) == sorted(FOREIGN)
    assert snapshot.files == {
        "README.md": b"# Kept as the hand wrote it\n",
        "format": b"1\n",
        "notes.txt": b"notes at the top\n",
        "run.sh": b"#!/bin/sh\n",
        "issues/1-a.md": b"# A\n",
        "issues/2-b.md": b"# B\n",
        "issues/5.md": b"\xff\xfe is no UTF-8\n",
        "issues/notes.md": b"loose notes\n",
        "products/1-p.md": b"# P\n",
    }


def test_a_write_keeps_every_entry_it_does_not_touch(isolated):
    commit = seed_foreign()
    before = entries(MAIN)
    texts = {"issues/1-a.md": "# A, again\n", "issues/2-b.md": "# B, again\n", "issues/7-new.md": "# New\n", "projects/1-x.md": "# X\n"}

    written = state.write(AGENT, adding(texts, "set text of issue 1-a"))

    after = entries(g.commit_of_version(state.path(), MAIN, written["version"]))
    touched = {
        "issues/1-a.md": ("100644", "blob", blob("# A, again\n")),
        "issues/2-b.md": ("100755", "blob", blob("# B, again\n")),
        "issues/7-new.md": ("100644", "blob", blob("# New\n")),
        "projects/1-x.md": ("100644", "blob", blob("# X\n")),
    }
    holders = {"issues", "projects"}
    assert {path: after[path] for path in touched} == touched
    assert {path: item for path, item in after.items() if path not in {*touched, *holders}} == {path: item for path, item in before.items() if path not in {*touched, *holders}}
    assert g.commit_info(state.path(), g.commit_of_version(state.path(), MAIN, written["version"])).parents == [commit]


def test_tree_with_keeps_links_submodules_and_modes(tmp_path):
    where = g.init_bare(tmp_path / "trees.git")
    items = planted(
        {
            "run.sh": ("100755", "#!/bin/sh\n"),
            "link": ("120000", "run.sh"),
            "sub": ("160000", SUBMODULE),
            "deep/a/b.txt": ("100644", "deep\n"),
            "issues/1-a.md": ("100644", "# A\n"),
            "issues/2-b.md": ("100755", "# B\n"),
            "issues/3-link.md": ("120000", "1-a.md"),
            "issues/4-sub.md": ("160000", SUBMODULE),
            "issues/2025/6-old.md": ("100644", "# Old\n"),
        },
        where,
    )
    commit = g.git(where, "commit-tree", tree(items, where), "-m", "by hand").strip()
    before = entries(commit, where)
    files = {"top.md": blob("top\n", where), "issues/1-a.md": blob("# A2\n", where), "issues/2-b.md": blob("# B2\n", where), "issues/7-c.md": blob("# C\n", where), "products/1-p.md": blob("# P\n", where)}

    built = coduck_git.tree_with(where, commit, files)
    fresh = coduck_git.tree_with(where, None, {"format": blob("1\n", where), "issues/1-a.md": blob("# A\n", where)})

    after = entries(built, where)
    written = {path: (("100755" if path == "issues/2-b.md" else "100644"), "blob", sha) for path, sha in files.items()}
    assert {path: after[path] for path in written} == written
    assert {path: item for path, item in after.items() if path not in {*written, "issues", "products"}} == {path: item for path, item in before.items() if path not in {*written, "issues"}}
    assert fresh == tree(planted(plain({"format": "1\n", "issues/1-a.md": "# A\n"}), where), where)


def test_tree_with_refuses_to_write_where_no_plain_file_can_go(tmp_path):
    where = g.init_bare(tmp_path / "trees.git")
    items = planted(
        {
            "run.sh": ("100755", "#!/bin/sh\n"),
            "link": ("120000", "run.sh"),
            "sub": ("160000", SUBMODULE),
            "issues/3-link.md": ("120000", "1-a.md"),
            "issues/4-sub.md": ("160000", SUBMODULE),
            "issues/2025/6-old.md": ("100644", "# Old\n"),
        },
        where,
    )
    commit = g.git(where, "commit-tree", tree(items, where), "-m", "by hand").strip()
    some = blob("x\n", where)

    def refusal(path: str) -> str:
        try:
            coduck_git.tree_with(where, commit, {path: some})
        except ValueError as error:
            return str(error)
        return "written"

    found = {path: refusal(path) for path in ("run.sh/x.md", "link/x.md", "sub/x.md", "issues/3-link.md", "issues/4-sub.md", "issues/2025", "issues/2025/7.md", "a/b/c.md")}

    assert found == {
        "run.sh/x.md": "run.sh/x.md is not written: run.sh is no folder",
        "link/x.md": "link/x.md is not written: link is no folder",
        "sub/x.md": "sub/x.md is not written: sub is no folder",
        "issues/3-link.md": "issues/3-link.md is not written: it is a link, not a plain file",
        "issues/4-sub.md": "issues/4-sub.md is not written: it is a submodule, not a plain file",
        "issues/2025": "issues/2025 is not written: it is a folder, not a plain file",
        "issues/2025/7.md": "written",
        "a/b/c.md": "written",
    }


def test_tree_with_writes_at_every_depth_and_keeps_every_other_entry(tmp_path):
    where = g.init_bare(tmp_path / "trees.git")
    items = planted(
        {
            "issues/1-a.md": ("100644", "# A\n"),
            "assets/issues/1-a/shot.png": ("100644", b"\x89PNG"),
            "assets/issues/1-a/run.sh": ("100755", "#!/bin/sh\n"),
            "assets/issues/1-a/link": ("120000", "shot.png"),
            "assets/reviews/7-r/sub": ("160000", SUBMODULE),
            "assets/notes.txt": ("100644", "by hand\n"),
            "assets/products": ("100644", "a file where a folder would go\n"),
        },
        where,
    )
    commit = g.git(where, "commit-tree", tree(items, where), "-m", "by hand").strip()
    before = entries(commit, where)
    files = {"assets/issues/1-a/crash.png": blob(b"\x89PNG crash", where), "assets/issues/1-a/run.sh": blob("#!/bin/sh\nexit 0\n", where), "assets/issues/2-b/a/b/c.txt": blob("deep\n", where), "assets/projects/3-p/plan.pdf": blob(b"%PDF", where)}
    built = coduck_git.tree_with(where, commit, files)
    after = entries(built, where)
    folders = {"assets", "assets/issues", "assets/issues/1-a", "assets/issues/2-b", "assets/issues/2-b/a", "assets/issues/2-b/a/b", "assets/projects", "assets/projects/3-p"}

    def refusal(path: str) -> str:
        try:
            coduck_git.tree_with(where, commit, {path: files["assets/issues/1-a/crash.png"]})
        except ValueError as error:
            return str(error)
        return "written"

    objects = g.git(where, "count-objects")
    refused = {path: refusal(path) for path in ("assets/products/1-p/logo.png", "assets/issues/1-a/link", "assets/reviews/7-r/sub/x.png", "assets/issues/1-a")}

    assert {path: after[path] for path in files} == {path: ("100755" if path.endswith("run.sh") else "100644", "blob", sha) for path, sha in files.items()}
    assert {path: item for path, item in after.items() if path not in {*files, *folders}} == {path: item for path, item in before.items() if path not in {*files, *folders}}
    assert {path for path, item in after.items() if item[1] == "tree"} == folders | {"issues", "assets/reviews", "assets/reviews/7-r"}
    assert g.git(where, "count-objects") == objects
    assert refused == {
        "assets/products/1-p/logo.png": "assets/products/1-p/logo.png is not written: assets/products is no folder",
        "assets/issues/1-a/link": "assets/issues/1-a/link is not written: it is a link, not a plain file",
        "assets/reviews/7-r/sub/x.png": "assets/reviews/7-r/sub/x.png is not written: assets/reviews/7-r/sub is no folder",
        "assets/issues/1-a": "assets/issues/1-a is not written: it is a folder, not a plain file",
    }


def test_a_write_is_one_commit_on_main_by_the_writer_with_its_subject_and_trailers(isolated):
    state.make()
    made = main_commit()

    by_agent = state.write(AGENT, adding({"issues/1-a.md": "# A\n"}, "create issue 1-a", {"name": "1-a"}))
    by_reviewer = state.write(REVIEWER, adding({"issues/1-a.md": "# A, renamed\n"}, "set title of issue 1-a", {"value": "A, renamed"}))

    where = state.path()
    agents, reviewers = g.commit_info(where, g.commit_of_version(where, MAIN, by_agent["version"])), g.commit_info(where, g.commit_of_version(where, MAIN, by_reviewer["version"]))
    assert by_agent == {"version": g.version_of(where, agents.sha), "name": "1-a"}
    assert by_reviewer == {"version": g.version_of(where, reviewers.sha), "value": "A, renamed"}
    assert main_commit() == reviewers.sha
    assert (agents.parents, agents.author_name, agents.author_email, agents.committer_name, st.without_action(agents.message)) == (
        [made],
        "diff-session",
        "",
        "diff-session",
        f"create issue 1-a\n\nRole: agent\nCoduck: {VERSION}\n",
    )
    assert (reviewers.parents, reviewers.author_name, reviewers.author_email, st.without_action(reviewers.message)) == (
        [agents.sha],
        "Eva",
        "",
        f"set title of issue 1-a\n\nRole: reviewer\nCoduck: {VERSION}\n",
    )
    assert g.changed_paths(where, agents.sha) == {"issues/1-a.md"}


def test_a_subject_outside_the_vocabulary_writes_nothing(isolated):
    state.make()
    made = main_commit()

    def refusal(subject: str) -> str:
        try:
            state.write(AGENT, adding({"issues/1-a.md": "# A\n"}, subject))
        except ValueError:
            return "refused"
        return "written"

    found = {subject: refusal(subject) for subject in ("rename issue 1-a", "Create issue 1-a", "create issue 1-a\n\nmore", "create issue 1-a\r", "")}

    assert found == dict.fromkeys(found, "refused")
    assert main_commit() == made


def test_a_change_of_nothing_writes_nothing(isolated):
    nothing_before_the_repository = state.write(AGENT, lambda snapshot: None)
    made_by_nothing = state.path().exists()
    state.write(AGENT, adding({"issues/1-a.md": "# A\n"}))
    before = g.commit_of(state.path(), MAIN)

    found = [
        state.write(AGENT, lambda snapshot: None),
        state.write(AGENT, lambda snapshot: state.Made("set title of issue 1-a", {}, {"value": "A"})),
        state.write(AGENT, adding({"issues/1-a.md": "# A\n"}, "set title of issue 1-a", {"value": "A"})),
    ]

    assert nothing_before_the_repository == {"version": None}
    assert made_by_nothing is False
    assert found == [{"version": g.version_of(state.path(), before)}, {"version": g.version_of(state.path(), before), "value": "A"}, {"version": g.version_of(state.path(), before), "value": "A"}]
    assert main_commit() == before


def test_a_failed_write_leaves_main_and_the_state_folder_as_they_were(isolated):
    def refuse(snapshot: state.Snapshot) -> state.Made:
        raise common.Malformed("a label is one line")

    with pytest.raises(common.Malformed):
        state.write(AGENT, refuse)
    made_by_a_refusal = state.path().exists()
    seed(FOREIGN)
    before = main_commit()

    with pytest.raises(common.Malformed):
        state.write(AGENT, refuse)
    with pytest.raises(common.Refused) as no_folder:
        state.write(AGENT, adding({"link/x.md": "x\n"}))

    assert made_by_a_refusal is False
    assert str(no_folder.value) == "link/x.md is not written: link is no folder"
    assert main_commit() == before


def test_two_writers_that_meet_on_one_commit_both_land(isolated):
    state.make()
    made = main_commit()
    where = state.path()
    calls: Counter[str] = Counter()

    # Rule 382: under the one lock only a hand moves main between a write's read and its update.
    def appending(snapshot: state.Snapshot) -> state.Made:
        calls["bob"] += 1
        if calls["bob"] == 1:
            sf.hand_commit(where, {"issues/shared.md": "ann\n"}, author="ann")
        shared = snapshot.files.get("issues/shared.md", b"")
        return state.Made("add bob to issues/shared.md", {"issues/shared.md": shared + b"bob\n"}, {"name": "bob"})

    result = state.write(common.Writer("bob", common.AGENT), appending)

    newest, older, first = g.history(where, MAIN)
    assert first == made
    assert calls == {"bob": 2}
    assert [g.commit_info(where, sha).author_name for sha in (newest, older)] == ["bob", "ann"]
    assert g.read_blob(where, MAIN, "issues/shared.md") == "ann\nbob\n"
    assert result == {"version": g.version_of(where, newest), "name": "bob"}


def test_two_first_writes_make_one_repository(isolated, monkeypatch):
    init_bare = coduck_git.init_bare
    made: list[str] = []

    # Rule 382: under the one lock no CoDuck writer makes the repository while another makes it, but a hand can, in
    # the form CoDuck makes it.
    def a_hand_first(where: Path) -> None:
        if not made:
            store = state.path()
            g.init_bare(store)
            g.point_head(store, "main")
            tree = sf.tree_of(store, sf.with_files(store, {}, {"README.md": README, "format": "1\n"}))
            made.append(sf.make_commit(store, tree, [], state.message(state.MADE, state.MAKER), state.MAKER.name, None))
            g.git(store, "update-ref", MAIN, made[0], "")
        init_bare(where)

    monkeypatch.setattr(coduck_git, "init_bare", a_hand_first)

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(state.write, AGENT, adding({f"issues/{n}.md": f"# {n}\n"}, f"create issue {n}")) for n in ("1", "2")]
        for future in futures:
            future.result(timeout=30)

    where = state.path()
    commits = [g.commit_info(where, sha) for sha in g.history(where, MAIN)]
    assert len(commits) == 3
    assert [st.without_action(commit.message) for commit in commits if not commit.parents] == [MADE]
    assert [commit.sha for commit in commits if not commit.parents] == made
    assert {path: g.read_blob(where, MAIN, path) for path in ("issues/1.md", "issues/2.md")} == {"issues/1.md": "# 1\n", "issues/2.md": "# 2\n"}
    assert leftovers() == []


def test_concurrent_writers_lose_no_write(isolated, tmp_path):
    signals = tmp_path / "signals"
    signals.mkdir()
    names, count = [f"writer-{n}" for n in range(1, 5)], 6
    procs = [subprocess.Popen([sys.executable, "-c", WRITER, name, str(count), str(signals)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for name in names]
    try:
        end = time.monotonic() + 45
        while not all((signals / f"{name}.ready").exists() for name in names) and time.monotonic() < end and all(proc.poll() is None for proc in procs):
            time.sleep(0.01)
        (signals / "go").touch()
        errors = [proc.communicate(timeout=max(0.1, end - time.monotonic()))[1] for proc in procs]
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()

    where = state.path()
    commits = [g.commit_info(where, sha) for sha in g.history(where, MAIN)]
    lines = (g.read_blob(where, MAIN, "issues/shared.md") or "").splitlines()
    assert [proc.returncode for proc in procs] == [0] * len(names), errors
    assert sorted(lines) == sorted(f"{name} {k}" for name in names for k in range(count))
    assert {name: [line for line in lines if line.startswith(f"{name} ")] for name in names} == {name: [f"{name} {k}" for k in range(count)] for name in names}
    assert {g.read_blob(where, MAIN, f"issues/{name}-{k}.md") for name in names for k in range(count)} == {f"{k}\n" for k in range(count)}
    assert len(commits) == 1 + len(names) * count
    assert all(len(commit.parents) <= 1 for commit in commits)
    assert [st.without_action(commit.message) for commit in commits if not commit.parents] == [MADE]
    assert leftovers() == []


def test_an_endless_clash_is_refused_after_the_attempts(isolated, monkeypatch):
    state.make()
    before = main_commit()
    tries: list[str | None] = []

    def clash(git_dir: Path, ref: str, new: str, old: str | None) -> None:
        tries.append(old)
        raise coduck_git.GitError(f"cannot lock ref '{ref}': is at {'0' * 40} but expected {old}")

    monkeypatch.setattr(coduck_git, "update_ref", clash)
    monkeypatch.setattr(common, "pause", lambda: None)

    with pytest.raises(common.Refused) as refused:
        state.write(AGENT, adding({"issues/1-a.md": "# A\n"}))

    assert str(refused.value) == f"could not add a commit to main of the state repository {state.path()}: cannot lock ref 'refs/heads/main': is at {'0' * 40} but expected {before}"
    assert not isinstance(refused.value, state.Unreadable)
    assert tries == [before] * common.ATTEMPTS
    assert main_commit() == before


def test_a_crash_while_making_leaves_no_repository_in_place(isolated, monkeypatch):
    def crash(git_dir: Path, ref: str, new: str, old: str | None) -> None:
        raise coduck_git.GitError("cannot lock ref 'refs/heads/main'")

    def refuse(source: object, target: object) -> None:
        raise PermissionError(13, "Permission denied")

    with monkeypatch.context() as patched:
        patched.setattr(coduck_git, "update_ref", crash)
        with pytest.raises(coduck_git.GitError):
            state.write(AGENT, adding({"issues/1-a.md": "# A\n"}))
    after_a_crash = (state.path().exists(), leftovers())
    with monkeypatch.context() as patched:
        patched.setattr(os, "rename", refuse)
        with pytest.raises(PermissionError):
            state.write(AGENT, adding({"issues/1-a.md": "# A\n"}))
    after_a_refused_rename = (state.path().exists(), leftovers())

    written = state.write(AGENT, adding({"issues/1-a.md": "# A\n"}))

    assert after_a_crash == (False, [])
    assert after_a_refused_rename == (False, [])
    assert g.read_blob(state.path(), g.commit_of_version(state.path(), MAIN, written["version"]), "issues/1-a.md") == "# A\n"


NO_REPOSITORY: dict[str, Callable[[Path], object]] = {
    "an empty folder": lambda where: where.mkdir(parents=True),
    "a folder of files": lambda where: g.write_files(where, {"notes.txt": "mine\n", "issues/1-a.md": "# A\n"}),
    "a file": lambda where: (where.parent.mkdir(parents=True), where.write_text("state\n")),
}
WITH_A_WORKTREE: dict[str, Callable[[Path], object]] = {
    "a repository with a worktree": lambda where: g.init_repo(where),
    "a git directory that is not bare": lambda where: (g.init_bare(where), g.git(where, "config", "core.bare", "false")),
}


@pytest.mark.parametrize("layout", NO_REPOSITORY)
def test_a_path_that_holds_no_git_repository_is_refused(isolated, layout):
    where = state.path()
    NO_REPOSITORY[layout](where)
    before = listing(where)

    found = refusals()

    message = f"{where} is no git repository, so CoDuck keeps no state there: move it away, and the next change makes the state repository"
    assert found == dict.fromkeys(found, message)
    assert listing(where) == before


@pytest.mark.parametrize("layout", WITH_A_WORKTREE)
def test_a_repository_with_a_worktree_is_refused(isolated, layout):
    where = state.path()
    WITH_A_WORKTREE[layout](where)
    before = listing(where)

    found = refusals()

    message = f"{where} is a git repository with a worktree; the state repository is bare, so that no checkout lags behind what CoDuck writes"
    assert found == dict.fromkeys(found, message)
    assert listing(where) == before


def unreadable(spec: Mapping[str, tuple[str, str | bytes]] | None) -> tuple[str, str, bool]:
    """What read and write say of a state repository made by hand with the spec on main, or with no main for None,
    and whether main stayed where it was."""
    if spec is None:
        g.init_bare(state.path())
    else:
        seed(spec)
    before = main_commit()
    said = []
    for way in (state.read, lambda: state.write(AGENT, adding({"issues/1-a.md": "# A\n"}))):
        try:
            way()
            said.append("no refusal")
        except state.Unreadable as error:
            said.append(str(error))
    return said[0], said[1], main_commit() == before


NO_FORMAT = "the state repository {} holds no file format, so CoDuck cannot tell its format and reads and writes nothing there"
NO_NUMBER = "the file format of the state repository {} holds {!r}, which is no format: a format is a whole number from 1 up"
NEWER = "the state repository {} is in format {}, written by a newer CoDuck; this version reads and writes format 1 alone"
FORMATS: dict[str, tuple[dict[str, tuple[str, str | bytes]] | None, str]] = {
    "no main": (None, "the state repository {} has no branch main"),
    "no format": (plain({"README.md": "# R\n"}), NO_FORMAT),
    "a folder named format": (plain({"format/1": "1\n"}), NO_FORMAT),
    "a link named format": ({"format": ("120000", "1")}, NO_FORMAT),
    "a word": (plain({"format": "x\n"}), NO_NUMBER.format("{}", "x\n")),
    "a leading zero": (plain({"format": "01\n"}), NO_NUMBER.format("{}", "01\n")),
    "zero": (plain({"format": "0\n"}), NO_NUMBER.format("{}", "0\n")),
    "nothing": (plain({"format": ""}), NO_NUMBER.format("{}", "")),
    "two lines": (plain({"format": "1\n\n"}), NO_NUMBER.format("{}", "1\n\n")),
    "a blank first": (plain({"format": " 1\n"}), NO_NUMBER.format("{}", " 1\n")),
    "a Windows line end": (plain({"format": "1\r\n"}), NO_NUMBER.format("{}", "1\r\n")),
    "no UTF-8": (plain({"format": b"\xff\n"}), NO_NUMBER.format("{}", "�\n")),
    "format 2": (plain({"format": "2\n"}), NEWER.format("{}", 2)),
    "format 10 with no line end": (plain({"format": "10"}), NEWER.format("{}", 10)),
}


@pytest.mark.parametrize("case", FORMATS)
def test_a_repository_in_no_format_this_version_reads_is_neither_read_nor_written(isolated, case):
    spec, words = FORMATS[case]

    said = unreadable(spec)

    message = words.format(state.path())
    assert said == (message, message, True)


def test_format_1_is_read_with_or_without_its_line_end(isolated):
    seed(plain({"format": "1"}))
    without = state.read()
    shutil.rmtree(state.path())
    seed(plain({"format": "1\n"}))
    with_line_end = state.read()

    assert (without.files, with_line_end.files) == ({"format": b"1"}, {"format": b"1\n"})


def test_an_older_format_asks_for_a_migration(isolated, monkeypatch):
    monkeypatch.setattr(state, "FORMAT", 2)

    said = unreadable(plain({"format": "1\n"}))

    message = f"the state repository {state.path()} is in format 1; run coduck state migrate"
    assert said == (message, message, True)


def test_nothing_is_read_from_a_worktree(isolated, tmp_path, monkeypatch):
    state.write(AGENT, adding({"issues/1-a.md": "one\n"}))
    on_main = main_commit()
    clone = tmp_path / "clone"
    g.git(tmp_path, "clone", "-q", str(state.path()), str(clone))
    g.commit_files(clone, {"issues/1-a.md": "two\n", "issues/9-z.md": "nine\n", "format": "2\n"}, "a commit in the clone alone")
    g.write_files(clone, {"issues/1-a.md": "three\n", "issues/8-y.md": "eight\n"})
    g.git(clone, "add", "issues/8-y.md")
    before = (g.head(clone), g.git(clone, "ls-files", "-s"), worktree_files(clone))

    with monkeypatch.context() as inside:
        inside.chdir(clone)
        for name, value in {"GIT_DIR": clone / ".git", "GIT_WORK_TREE": clone, "GIT_INDEX_FILE": clone / ".git" / "index"}.items():
            inside.setenv(name, str(value))
        snapshot = state.read()
        version = state.version()
        written = state.write(AGENT, adding({"issues/2-b.md": "# B\n"}, "create issue 2-b"))

    assert snapshot.commit == version == on_main
    assert snapshot.files == {"README.md": README.encode(), "format": b"1\n", "issues/1-a.md": b"one\n"}
    assert {path: g.read_blob(state.path(), g.commit_of_version(state.path(), MAIN, written["version"]), path) for path in g.tree_files(state.path(), g.commit_of_version(state.path(), MAIN, written["version"]))} == {
        "README.md": README,
        "format": "1\n",
        "issues/1-a.md": "one\n",
        "issues/2-b.md": "# B\n",
    }
    assert (g.head(clone), g.git(clone, "ls-files", "-s"), worktree_files(clone)) == before


def test_names_are_read_in_the_state_repository_and_before_it_exists_outside_every_repository(isolated, tmp_path, monkeypatch):
    user = tmp_path / "user.gitconfig"
    user.write_text("[coduck]\n\twebuser = Eva\n\tcliuser = global-agent\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(user))
    monkeypatch.delenv("GIT_CONFIG_COUNT")
    elsewhere = g.init_repo(tmp_path / "elsewhere")
    g.git(elsewhere, "config", "coduck.cliuser", "repo-agent")
    monkeypatch.chdir(elsewhere)

    before = (state.names(), state.writer(None), state.writer("diff-session"), state.reviewer())
    with pytest.raises(common.Refused) as as_the_web_user:
        state.writer("eva")
    made_before = state.path().exists()
    state.make()
    g.git(state.path(), "config", "coduck.cliuser", "state-agent")
    after = (state.names(), state.writer(None), state.reviewer())

    assert before == (
        common.Names("Eva", "global-agent"),
        common.Writer("global-agent", common.AGENT),
        common.Writer("diff-session", common.AGENT),
        common.Writer("Eva", common.REVIEWER),
    )
    assert str(as_the_web_user.value).startswith("the name that -n gives, eva, is the name of coduck.webuser, Eva, ignoring case")
    assert made_before is False
    assert after == (common.Names("Eva", "state-agent"), common.Writer("state-agent", common.AGENT), common.Writer("Eva", common.REVIEWER))


def test_the_server_has_no_name_to_write_under_without_a_web_user(isolated, monkeypatch):
    monkeypatch.delenv("GIT_CONFIG_COUNT")

    with pytest.raises(common.Refused) as refused:
        state.reviewer()

    assert str(refused.value) == f"git has neither coduck.webuser nor user.name set for {state.path()}"
    assert not state.path().exists()


def signed(commit: str) -> str:
    """The commit with a signature header added, which no key made."""
    raw = g.git(state.path(), "cat-file", "commit", commit)
    header, _, message = raw.partition("\n\n")
    signature = "gpgsig " + "-" * 5 + "BEGIN PGP SIGNATURE" + "-" * 5 + "\n \n " + "-" * 5 + "END PGP SIGNATURE" + "-" * 5
    return g.git(state.path(), "hash-object", "-t", "commit", "-w", "-" * 2 + "stdin", input=f"{header}\n{signature}\n\n{message}").strip()


def test_history_of_created_and_changed_across_merges(isolated, monkeypatch):
    for name, value in git_config(NAMES | {"log.showRoot": "false", "log.follow": "true", "color.ui": "always", "log.showSignature": "true"}).items():
        monkeypatch.setenv(name, value)
    t = 1_700_000_000
    root = seed(plain({"format": "1\n", "issues/9-root.md": "# Root\n"}), "Ros", t)
    kept = planted(plain({"format": "1\n", "issues/9-root.md": "# Root\n"}))
    one = hand_commit(kept | planted(plain({"issues/1-a.md": "a1\n", "issues/3-c.md": "c1\n", "products/1-p.md": "p1\n"})), [root], "Ann", t + 1)
    two = signed(hand_commit(kept | planted(plain({"issues/1-a.md": "a1\n", "products/1-p.md": "p2\n", "notes/x.md": "x\n"})), [one], "Bob", t + 2))
    # Made on a machine whose clock was behind, so its time is before its parent's.
    side = hand_commit(kept | planted(plain({"issues/1-a.md": "a2\n", "issues/2-b.md": "b1\n", "issues/3-c.md": "c1\n", "products/1-p.md": "p1\n"})), [one], "Sid", t - 100)
    merged = hand_commit(kept | planted(plain({"issues/1-a.md": "a2\n", "issues/2-b.md": "b1\n", "products/1-p.md": "p2\n", "notes/x.md": "x\n"})), [two, side], "Mia", t + 4)
    later = kept | planted(plain({"issues/1-a.md": "a2\n", "issues/2-b.md": "b2\n", "issues/3-c.md": "c2\n", "notes/x.md": "x\n"}))
    three = hand_commit(later | planted(plain({"products/1-p.md": "p2\n"})), [merged], "Cy", t + 5)
    four = hand_commit(later | planted(plain({"products/1-p.md": "p3\n"})), [three], "Dee", t + 6)
    same_change = hand_commit(later | planted(plain({"products/1-p.md": "p3\n"})), [three], "Eli", t + 7)
    rejoined = hand_commit(later | planted(plain({"products/1-p.md": "p3\n"})), [four, same_change], "Mo", t + 8)
    g.git(state.path(), "update-ref", MAIN, rejoined)

    found = state.history(state.read())
    log = coduck_git.file_log(state.path(), rejoined, ["issues"])

    def stamp(offset: int, by: str) -> state.Stamp:
        return state.Stamp(common.iso(t + offset), by)

    assert found == {
        "issues/9-root.md": (stamp(0, "Ros"), stamp(0, "Ros")),
        "issues/1-a.md": (stamp(1, "Ann"), stamp(-100, "Sid")),
        "issues/2-b.md": (stamp(-100, "Sid"), stamp(5, "Cy")),
        "issues/3-c.md": (stamp(5, "Cy"), stamp(5, "Cy")),
        "products/1-p.md": (stamp(1, "Ann"), stamp(7, "Eli")),
    }
    assert log == [
        (three, "Cy", t + 5, "a change by Cy\n", [("M", "issues/2-b.md"), ("A", "issues/3-c.md")]),
        (two, "Bob", t + 2, "a change by Bob\n", [("D", "issues/3-c.md")]),
        (side, "Sid", t - 100, "a change by Sid\n", [("M", "issues/1-a.md"), ("A", "issues/2-b.md")]),
        (one, "Ann", t + 1, "a change by Ann\n", [("A", "issues/1-a.md"), ("A", "issues/3-c.md")]),
        (root, "Ros", t, "a change by Ros\n", [("A", "issues/9-root.md")]),
    ]


def test_a_store_of_the_size_of_a_real_one_reads_without_problems_and_quickly(large_store):
    issues = sf.coduck_module("issues")

    started = time.monotonic()
    catalog = issues.catalog(state.read())
    took = time.monotonic() - started

    states = Counter(thing.value("state") for thing in catalog.things["issue"].values())
    assert catalog.problems == []
    assert states == {"inbox": 52, "proposed": 19, "todo": 177, "in progress": 150, "paused": 6, "complete": 34, "cancelled": 8}
    assert took < 3
