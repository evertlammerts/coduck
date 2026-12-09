"""Links to files of other repositories where the oracle leaves them open, rules 157 to 167: the refusal of two clones
that know a repository and hold none of the ref, one sentence each; candidates git takes in no ref name, never asked;
a remote that is a path of this machine, never read as a repository on github.com; and the words of coduck link for a
commit and for a HEAD the clone does not know; and an address that holds a NUL or a line end once decoded, refused
before git is asked anything, with git asked for exactly the objects a good address names."""

import ast
import os
import sys
from pathlib import Path
from urllib.parse import quote

import pytest

import gitfixtures as g
import linkcases as lc
from coduck import git as coduck_git
from coduck import links
from conftest import PRODUCT


def opened_clone(tmp_path: Path, coduck, note, name: str, branch: str = g.BRANCH) -> g.Repo:
    """A clone of the repository of linkcases with an open review of its branch, named branch, and its remote's main
    fetched."""
    made = g.github_clone(tmp_path / "clones", name, lc.OWNER, lc.REPO)
    g.fetched(made.root, "origin/main", g.commit_of(made.root, "main"))
    if branch != g.BRANCH:
        g.git(made.worktree, "branch", "-m", branch)
    coduck.opened(coduck(made.worktree, "review", "new", "-p", PRODUCT, note(f"# A review of {name}\n")))
    return made


def test_two_clones_that_hold_none_of_the_ref_each_say_why_in_one_refusal(repo, coduck, server, note, tmp_path):
    first, second = opened_clone(tmp_path, coduck, note, "a-demo"), opened_clone(tmp_path, coduck, note, "b-demo", "docs")
    clones = [str(made.git_dir.resolve()) for made in (first, second)]

    refused = server.get(f"/api/linked?url={quote(f'{lc.BASE}/blob/gone/docs/usage.md', safe='')}")

    sentence = "the clone {} holds no branch, tag or commit of remote origin that gone/docs/usage.md starts with; it may not have fetched it"
    assert (refused.status, refused.json) == (404, {"error": ". ".join(sentence.format(clone) for clone in clones)})
    assert "https://" not in refused.json["error"]


def test_a_candidate_git_takes_in_no_ref_name_is_never_asked():
    asked = links.candidates("origin", ["a..b", "c:d", "e^f", "g h", "docs", "usage.md"])

    assert asked == []
    assert [name for _, _, name, _ in links.candidates("origin", ["release", "1.1", "usage.md"])] == [
        "refs/remotes/origin/release/1.1",
        "refs/tags/release/1.1",
        "refs/heads/release/1.1",
        "refs/remotes/origin/release",
        "refs/tags/release",
        "refs/heads/release",
    ]


def test_a_remote_that_is_a_path_of_this_machine_names_no_repository_of_github(tmp_path):
    lookalike = tmp_path / "github.com" / lc.OWNER / lc.REPO

    assert links.fits(str(lookalike), lc.OWNER, lc.REPO) is False
    assert links.fits(f"git@github.com:{lc.OWNER}/{lc.REPO}.git", lc.OWNER.upper(), lc.REPO) is True
    assert links.github_repository(str(lookalike)) is None
    assert links.github_repository(f"ssh://git@GitHub.com:22/{lc.OWNER}/{lc.REPO}.git/") == (lc.OWNER, lc.REPO)


def test_link_says_the_commit_and_a_head_the_clone_does_not_know(coduck, tmp_path):
    made = g.github_clone(tmp_path / "clones", "demo", lc.OWNER, lc.REPO)
    commit = g.commit_of(made.root, "main")

    at_a_commit = coduck(made.worktree, "link", "-a", commit, "docs/gone.md")
    at_head = coduck(made.worktree, "link", "-a", "HEAD", "doc.md")

    assert (at_a_commit.status, at_a_commit.err) == (1, f"coduck: docs/gone.md is no file at the commit {commit[:7]}: nothing is there\n")
    assert (at_head.status, at_head.err) == (1, "coduck: this clone does not know which branch is HEAD of remote origin; git remote set-head origin BRANCH says it\n")


DOUBLE = "-" * 2
# A git on the path that logs, for each command, its arguments and, for cat-file, the names a batch read sends on its
# standard input, which it passes on; a batch kept open, rule 426, sends each read in one write, logged as it comes.
NAMING_GIT = """#!{python}
import os
import subprocess
import sys

args = sys.argv[1:]
if "cat-file" in args and "{double}batch-command" in args:
    kept = subprocess.Popen([{git!r}, *args], stdin=subprocess.PIPE)
    while data := os.read(0, 1 << 16):
        with open({log!r}, "a") as out:
            out.write(repr((args, data)) + "\\n")
        kept.stdin.write(data)
        kept.stdin.flush()
    kept.stdin.close()
    sys.exit(kept.wait())
data = sys.stdin.buffer.read() if "cat-file" in args else None
with open({log!r}, "a") as out:
    out.write(repr((args, data)) + "\\n")
if data is None:
    os.execv({git!r}, [{git!r}, *args])
sys.exit(subprocess.run([{git!r}, *args], input=data).returncode)
"""


def naming_git(tmp_path: Path) -> tuple[dict[str, str], Path]:
    real = next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
    folder, log = tmp_path / "naming-bin", tmp_path / "git-names.log"
    folder.mkdir()
    (folder / "git").write_text(NAMING_GIT.format(python=sys.executable, log=str(log), git=str(real), double=DOUBLE))
    (folder / "git").chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, log


def batches(log: Path, clone: str) -> list[list[str]]:
    """The names each batch read of cat-file sent to git in the clone, in the order they were sent, without the word
    of a batch kept open that says what to read of each."""
    calls = [ast.literal_eval(line) for line in log.read_text().splitlines()]
    sent = [(f"{DOUBLE}batch-command" in args, data.decode().split("\0")[:-1]) for args, data in calls if "cat-file" in args and f"{DOUBLE}git-dir={clone}" in args and data]
    return [[name.partition(" ")[2] for name in names] if kept else names for kept, names in sent]


def test_an_address_never_asks_git_for_more_than_the_objects_it_names(repo, coduck, start_server, note, tmp_path):
    made = opened_clone(tmp_path, coduck, note, "demo")
    clone, commit = str(made.git_dir.resolve()), g.commit_of(made.root, "main")
    env, log = naming_git(tmp_path)
    server = start_server(env)
    shape = "not the address of a file on github.com: CoDuck reads https://github.com/OWNER/REPO/blob/REF/PATH, with no user, password or port"
    log.write_text("")

    injected = server.get(f"/api/linked?url={quote(f'{lc.BASE}/blob/main/docs%00other:docs/usage.md', safe='')}")
    broken = server.get(f"/api/linked?url={quote(f'{lc.BASE}/blob/main/docs%0Ausage.md', safe='')}")
    asked_before_a_read = batches(log, clone)
    found = server.get(f"/api/linked?url={quote(f'{lc.BASE}/blob/main/doc.md', safe='')}")

    assert [(r.status, r.json) for r in (injected, broken)] == [(400, {"error": shape})] * 2
    assert asked_before_a_read == []
    assert (found.status, found.json["commit"], found.json["path"]) == (200, commit, "doc.md")
    assert batches(log, clone) == [
        ["refs/remotes/origin/main^{commit}", "refs/tags/main^{commit}", "refs/heads/main^{commit}"],
        [f"{commit}:"],
        [f"{commit}:doc.md"],
    ]


def test_a_batch_read_refuses_a_name_that_holds_its_separator(tmp_path):
    nowhere = tmp_path / "no-repository"

    for read in (coduck_git.object_ids, coduck_git.read_blobs, coduck_git.tree_modes):
        with pytest.raises(coduck_git.GitError, match="^a name of an object holds a NUL, which separates the names of a batch read$"):
            read(nowhere, ["main:docs\0other:docs/usage.md"])
