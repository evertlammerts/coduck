"""Rules 442 to 445: coduck worktree add runs git worktree add as the user typed it and opens the review of the new
worktree's branch. CoDuck's options stand between worktree and add, every argument after add is git's and reaches it
as given; the product, the base, the projects and the issues are found before git runs, so a wrong one makes no
worktree; git runs with the clone's hooks, the user's environment and the command's own streams; the new worktree is
the one git worktree list holds after git and lacked before. A failing git ends the command with git's code, a branch
with an open review gets its worktree and no second review, and CoDuck never takes away what git made."""

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

import gitfixtures as g
import statefixtures as sf
from conftest import AGENT, PRODUCT, environment

DOUBLE = "-" * 2
BRANCH = "split-height"
NAME = f"{PRODUCT}:{BRANCH}"


def opened(name: str, branch: str) -> str:
    return f"opened review {name} of {branch} for product {PRODUCT}\n"


def store_of(isolated) -> Path:
    return sf.state_path(isolated)


def registry(isolated) -> dict | None:
    """The registry of clones of the test's state repository, None where none was written."""
    path = isolated.state / "coduck" / "clones.json"
    return json.loads(path.read_text()) if path.exists() else None


def kept(repo: g.Repo, isolated) -> tuple:
    """What a refused command must leave as it was: the refs of the state repository, the registry, and the clone's
    branches and worktrees."""
    return g.refs(store_of(isolated)), registry(isolated), g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root)


def hook(repo: g.Repo, text: str) -> None:
    """Gives the clone a post-checkout hook of its own, which git runs after it checks out a new worktree."""
    path = repo.git_dir / "hooks" / "post-checkout"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def test_every_argument_after_add_reaches_git_as_given_its_end_of_options_marker_too(repo, coduck, isolated):
    made = coduck(repo.root, "worktree", "add", "-b", BRANCH, DOUBLE, f"-{BRANCH}")

    path = (repo.root / f"-{BRANCH}").resolve()
    assert made.status == 0, made.err
    assert made.out.endswith(opened(NAME, BRANCH))
    assert g.worktrees(repo.root)[path] == f"refs/heads/{BRANCH}"
    assert g.read_review(store_of(isolated), NAME).review["branch"] == BRANCH


def test_coducks_options_stand_before_add_and_a_b_after_it_is_gits(repo, coduck, isolated, tmp_path):
    g.create_branch(repo.root, "release", "main")
    store = store_of(isolated)

    # The value of -l is the word add, and the verb is the add after it.
    first = coduck(repo.root, "worktree", "-b", "release", "-l", "add", "add", "-b", BRANCH, f"../{BRANCH}")
    second = coduck(tmp_path, "-C", repo.root, "-n", "other-agent", "worktree", "-brelease", "-lpage", "add", "../keep-split", "-b", "keep-split")

    assert first.status == 0, first.err
    assert second.status == 0, second.err
    assert first.out.endswith(opened(NAME, BRANCH))
    assert second.out.endswith(opened(f"{PRODUCT}:keep-split", "keep-split"))
    found = {path: branch for path, branch in g.worktrees(repo.root).items() if path.name in (BRANCH, "keep-split")}
    assert found == {(repo.root.parent / BRANCH).resolve(): f"refs/heads/{BRANCH}", (repo.root.parent / "keep-split").resolve(): "refs/heads/keep-split"}
    records = [g.read_review(store, name).review for name in (NAME, f"{PRODUCT}:keep-split")]
    assert [(r["branch"], r["base"], r.get("baseRemote"), r.get("labels"), r["author"]) for r in records] == [(BRANCH, "release", None, ["add"], AGENT), ("keep-split", "release", None, ["page"], "other-agent")]


def test_help_before_add_is_coducks_and_after_it_is_gits(repo, coduck, isolated):
    before = kept(repo, isolated)

    ours = coduck(repo.root, "worktree", "-h")
    theirs = coduck(repo.root, "worktree", "add", "-h")
    git_help = g.git_run(repo.root, "worktree", "add", "-h")

    assert (ours.status, ours.err) == (0, "")
    assert ours.out.startswith("usage: coduck worktree")
    assert [option for option in ("-b BASE", "-p PRODUCT", "-l LABEL", "-i PROJECT", "-c ISSUE", "add") if option not in ours.out] == []
    assert DOUBLE not in ours.out
    # git ends this help with 129, and a newer one, as 2.56, with 0, having made no worktree for CoDuck to find.
    said = f"git worktree add exited with {git_help.returncode}" if git_help.returncode else "git made no worktree that coduck can find"
    assert sf.outcome(theirs) == (git_help.returncode or 1, git_help.stdout, git_help.stderr + f"coduck: {said}, so no review was opened\n")
    assert kept(repo, isolated) == before


@pytest.mark.parametrize("status", [129, 0], ids=["a git that ends its help with 129", "a newer git, which ends it with 0"])
def test_the_help_of_git_ends_as_git_ends_it_and_with_1_where_git_ended_with_0(repo, coduck, isolated, tmp_path, status):
    """What follows add is git's: CoDuck ends as git ended, and where git ended with 0 and made no worktree, as a
    newer git does for its help, with 1 and the words of a git that made none."""
    real = shutil.which("git")
    standin = tmp_path / "bin" / "git"
    standin.parent.mkdir()
    standin.write_text(f'#!/bin/sh\nif [ "$1 $2 $3" = "worktree add -h" ]; then echo "the usage of the stand-in"; exit {status}; fi\nexec "{real}" "$@"\n')
    standin.chmod(0o755)
    before = kept(repo, isolated)

    theirs = coduck(repo.root, "worktree", "add", "-h", env={"PATH": f"{standin.parent}{os.pathsep}{os.environ['PATH']}"})

    said = f"git worktree add exited with {status}" if status else "git made no worktree that coduck can find"
    assert sf.outcome(theirs) == (status or 1, "the usage of the stand-in\n", f"coduck: {said}, so no review was opened\n")
    assert kept(repo, isolated) == before


@pytest.mark.parametrize("args", [(), ("-l", "page"), ("-l", "add"), ("list",)], ids=["nothing", "an option alone", "add as an option's value", "another verb of git worktree"])
def test_worktree_without_add_is_a_usage_error(repo, coduck, isolated, args):
    """Rule 442: without the word add, as a verb and not as the value of one of CoDuck's options, the command is used
    wrongly and runs no git."""
    before = kept(repo, isolated)

    made = coduck(repo.root, "worktree", *args)

    assert (made.status, made.out) == (2, "")
    assert "coduck worktree takes add, then the arguments of git worktree add" in made.err
    assert kept(repo, isolated) == before


@pytest.mark.parametrize("option", ["-p", "-b", "-i", "-c"])
def test_a_wrong_option_of_coduck_ends_it_before_git_makes_a_worktree(repo, coduck, isolated, note, option):
    before = kept(repo, isolated)
    # An open refuses the same value in the same words, rule 443.
    refused = coduck(repo.worktree, "review", "new", option, "nothing", note(g.DESCRIPTION))
    assert refused.status == 1, refused.out

    made = coduck(repo.root, "worktree", option, "nothing", "add", "-b", BRANCH, f"../{BRANCH}")

    assert sf.outcome(made) == (1, "", refused.err)
    assert not (repo.root.parent / BRANCH).exists()
    assert kept(repo, isolated) == before


def test_outside_every_clone_it_is_refused_in_gits_words_before_git_runs(repo, coduck, isolated, tmp_path):
    """Rule 443: the folder must be in a clone, which git itself says where it is not; git worktree add never runs, so
    the code is 1 and not git's."""
    nowhere = tmp_path / "nowhere"
    nowhere.mkdir()
    words = g.git_run(nowhere, "rev-parse", f"{DOUBLE}git-common-dir").stderr.strip()
    before = kept(repo, isolated)

    made = coduck(nowhere, "worktree", "add", "-b", BRANCH, f"../{BRANCH}")

    assert sf.outcome(made) == (1, "", f"coduck: {words}\n")
    assert not (tmp_path / BRANCH).exists()
    assert kept(repo, isolated) == before


def test_git_runs_as_typed_with_the_clones_hooks(repo, coduck, isolated, tmp_path):
    marks = tmp_path / "marks"
    hook(repo, f'#!/bin/sh\nprintf "%s %s %s %s\\n" "$1" "$2" "$3" "$SPLIT_MARK" >> "{marks}"\n')
    start = g.commit_of(repo.root, "main")

    made = coduck(repo.root, "worktree", "add", "-b", BRANCH, f"../{BRANCH}", env={"SPLIT_MARK": "typed-by-the-user"})

    assert made.status == 0, made.err
    assert made.out.endswith(opened(NAME, BRANCH))
    assert marks.read_text() == f"{'0' * 40} {start} 1 typed-by-the-user\n"


def test_gits_words_reach_the_terminal_as_git_wrote_them(repo, coduck, isolated):
    # The same command for another branch from the same commit, run by git alone, says what git says.
    plain = g.git_run(repo.root, "worktree", "add", "-b", "by-git", "../by-git")
    assert plain.returncode == 0, plain.stderr

    made = coduck(repo.root, "worktree", "add", "-b", BRANCH, f"../{BRANCH}")

    assert plain.stdout + plain.stderr != ""
    assert sf.outcome(made) == (0, plain.stdout.replace("by-git", BRANCH) + opened(NAME, BRANCH), plain.stderr.replace("by-git", BRANCH))


def test_an_interrupt_reaches_git_and_opens_nothing(repo, coduck, isolated, tmp_path):
    """Rule 443: Ctrl-C interrupts the command's whole group, git and its hook among it; git ends, and the command
    waits for it, opens nothing and exits with 130."""
    waiting = tmp_path / "waiting"
    hook(repo, f'#!/bin/sh\n: > "{waiting}"\nexec sleep 60\n')
    proc = subprocess.Popen(coduck.command("worktree", "add", "-b", BRANCH, f"../{BRANCH}"), cwd=repo.root, env=environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        deadline = time.monotonic() + 30
        while not waiting.exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert waiting.exists(), "git never ran the hook"
        os.killpg(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()

    assert proc.returncode == 130, err
    assert "Traceback" not in err
    assert opened(NAME, BRANCH) not in out
    assert g.stored(store_of(isolated)) == {}


def test_worktree_add_with_gits_b_opens_a_review_of_the_new_branch(repo, coduck, isolated):
    start = g.commit_of(repo.root, "main")

    made = coduck(repo.root, "worktree", "add", "-b", BRANCH, f"../{BRANCH}")

    assert made.status == 0, made.err
    assert made.out.endswith(opened(NAME, BRANCH))
    assert g.worktrees(repo.root)[(repo.root.parent / BRANCH).resolve()] == f"refs/heads/{BRANCH}"
    found = g.read_review(store_of(isolated), NAME)
    assert {key: found.review.get(key) for key in ("branch", "base", "title", "head", "author", "state")} == {"branch": BRANCH, "base": "main", "title": BRANCH, "head": start, "author": AGENT, "state": "open"}
    assert not found.description
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [str(repo.git_dir.resolve())]}}


def test_a_worktree_on_the_branch_git_names_after_its_folder_gets_its_review(repo, coduck, isolated):
    made = coduck(repo.root, "worktree", "add", f"../{BRANCH}")

    assert made.status == 0, made.err
    assert made.out.endswith(opened(NAME, BRANCH))
    assert g.worktrees(repo.root)[(repo.root.parent / BRANCH).resolve()] == f"refs/heads/{BRANCH}"
    assert g.read_review(store_of(isolated), NAME).review["branch"] == BRANCH


def test_a_worktree_of_a_branch_whose_review_is_done_opens_its_next_round(repo, coduck, isolated, note):
    first = coduck.opened(coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "done")
    g.remove_worktree(repo, repo.worktree)

    made = coduck(repo.root, "worktree", "add", "../feature-again", g.BRANCH)

    assert first == f"{PRODUCT}:{g.BRANCH}"
    assert made.status == 0, made.err
    assert made.out.endswith(opened(f"{PRODUCT}:{g.BRANCH}:2", g.BRANCH))
    assert g.read_review(store_of(isolated), f"{PRODUCT}:{g.BRANCH}:2").review["state"] == "open"


def test_a_detached_worktree_is_made_and_no_review_opened(repo, coduck, isolated):
    path = (repo.root.parent / "loose").resolve()

    made = coduck(repo.root, "worktree", "add", f"{DOUBLE}detach", "../loose", "main")

    assert made.status == 1
    assert made.err.endswith(f"coduck: the new worktree {path} has a detached HEAD, so no review was opened; check out a branch there and run coduck review new\n")
    assert g.worktrees(repo.root)[path] is None
    assert g.stored(store_of(isolated)) == {}


def test_a_worktree_another_process_adds_meanwhile_makes_it_refuse_to_guess(repo, coduck, isolated):
    hook(repo, f"#!/bin/sh\n[ -e ../meanwhile ] || git worktree add -q {DOUBLE}detach ../meanwhile\n")
    made_by_hand = (repo.root.parent / BRANCH).resolve()
    meanwhile = (repo.root.parent / "meanwhile").resolve()

    made = coduck(repo.root, "worktree", "add", "-b", BRANCH, f"../{BRANCH}")

    both = [f"coduck: git made one of the new worktrees {one} and {other}, and coduck cannot tell which, so no review was opened; run coduck review new in it\n" for one, other in ((made_by_hand, meanwhile), (meanwhile, made_by_hand))]
    assert made.status == 1
    assert [line for line in both if made.err.endswith(line)] != []
    listed = g.worktrees(repo.root)
    assert (listed[made_by_hand], listed[meanwhile]) == (f"refs/heads/{BRANCH}", None)
    assert g.stored(store_of(isolated)) == {}


def test_a_failing_git_ends_it_with_gits_code_and_opens_nothing(repo, coduck, isolated):
    before = kept(repo, isolated)

    made = coduck(repo.root, "worktree", "add", "-b", g.BRANCH, "../again")
    plain = g.git_run(repo.root, "worktree", "add", "-b", g.BRANCH, "../again")

    assert plain.returncode not in (0, 1)
    assert sf.outcome(made) == (plain.returncode, plain.stdout, plain.stderr + f"coduck: git worktree add exited with {plain.returncode}, so no review was opened\n")
    assert kept(repo, isolated) == before


def test_a_branch_with_an_open_review_gets_its_worktree_and_no_second_review(repo, coduck, isolated, note, tmp_path):
    twin = g.make_repo(tmp_path / "twins", "twin")
    there = g.branch_worktree(twin, BRANCH, {"split.txt": "split\n"}, "Keep the split")
    assert coduck.opened(coduck.ok(there, "review", "new", note(g.DESCRIPTION))) == NAME
    store = store_of(isolated)
    tip = g.commit_of(store, g.review_ref(NAME))

    made = coduck(repo.root, "worktree", "add", "-b", BRANCH, f"../{BRANCH}")

    assert made.status == 0, made.err
    assert made.out.endswith(f"branch {BRANCH} has an open review already: review {NAME}; the worktree is made and no review was opened\n")
    assert g.worktrees(repo.root)[(repo.root.parent / BRANCH).resolve()] == f"refs/heads/{BRANCH}"
    assert (g.stored(store), g.commit_of(store, g.review_ref(NAME))) == ({NAME: tip}, tip)


@pytest.mark.parametrize(
    ("args", "folder", "branch", "words"),
    [
        (("../main-again", "main"), "main-again", "main", "branch main cannot be reviewed against itself"),
        ((f"{DOUBLE}orphan", "-b", "fresh", "../fresh"), "fresh", "fresh", "branch fresh has no commits"),
    ],
    ids=["the base itself", "a branch with no commits"],
)
def test_an_open_refused_after_git_leaves_the_worktree(repo, coduck, isolated, args, folder, branch, words):
    made = coduck(repo.root, "worktree", "add", *args)

    assert made.status == 1
    assert made.err.endswith(f"coduck: {words}\n")
    assert g.worktrees(repo.root)[(repo.root.parent / folder).resolve()] == f"refs/heads/{branch}"
    assert g.stored(store_of(isolated)) == {}
