"""The three commands that run git or gh as the user typed them and then do what CoDuck adds, rules 442 to 455:
coduck worktree add opens a review of the new worktree's branch, coduck clone puts the new clone in the registry,
making its product where none has its origin, and coduck pr checkout opens the review of the pull request gh checked
out. Only a person or an agent runs them, rule 468: nothing of the server imports this module. It is the one module
that runs gh; git runs through git.py, whose passed and clone_passed run it as typed. What git or gh print is the
user's and is never read: what they made is found from git worktree list, the folder's entries and the clone's own
configuration, and the pull request from gh pr view alone."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from coduck import clones, common, git, issues, review, state

# Seconds gh pr view may run before it is stopped with its group, read from the module each time it runs.
VIEW_SECONDS = 60
VIEW_FIELDS = ("url", "title", "body", "baseRefName", "headRefOid")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# The end of a pull request's address after its repository's.
PULL = re.compile(r"/pull/[0-9]+\Z")


@dataclass(frozen=True)
class Opening:
    """What an open takes from CoDuck's options, found before git or gh runs, rule 443: the clone the command runs in,
    its shared git directory, the product with how it was found, the labels, and the projects and issues that name
    the review, each in full."""

    clone: Path
    product: str
    found: dict | None
    labels: Sequence[str]
    projects: list[str]
    parents: list[str]


def opening(cwd: Path, product: str | None, labels: Sequence[str], projects: Sequence[str], parents: Sequence[str]) -> Opening:
    """Rule 443: the clone cwd is in, refused in git's words where it is in none, the product of an open there, rule
    439, the projects and issues looked up and the labels checked, each refused as open refuses it, and the registry,
    which the open writes, refused where this version cannot write it, so that nothing of these is refused after git
    or gh ran."""
    clone = git.common_dir(cwd)
    cat = issues.catalog(state.read(), stamps=False)
    named, found = review.product_for_open(clone, cat, product)
    held = issues.unique(issues.lookup(cat, "project", given) for given in projects)
    parts = issues.unique(issues.lookup(cat, "issue", given) for given in parents)
    kept = issues.unique(map(issues.label_value, labels))
    clones.writable()
    return Opening(clone, named, found, kept, held, parts)


def opened(made: Opening, branch: str, base: tuple[str, str | None], description: str | None, by: common.Writer) -> str:
    """Rules 438 to 441: opens the review of the branch as open does, with the description given or none, and prints
    open's line; answers its name."""
    holders = [("project", held) for held in made.projects] + [("issue", held) for held in made.parents]
    name = review.open_review(made.clone, branch, base[0], description, by, made.product, made.labels, made.found, holders, base[1])
    print(f"opened review {name} of {branch} for product {made.product}" + "".join(f", in project {p}" for p in made.projects) + "".join(f", a part of issue {p}" for p in made.parents))
    return name


def open_review_of(product: str, branch: str) -> str | None:
    """Rules 445 and 453: the open review of the branch in the product, one opened before 1.5.0 among them, whichever
    clone opened it, None where there is none."""
    taken = sorted(review.open_of(review.records_of(state.path(), review.tips()), branch, [product]), key=issues.order)
    return taken[0] if taken else None


def new_worktree(clone: Path, before: Sequence[git.Worktree]) -> git.Worktree | None:
    """Rule 444: the one worktree of the clone whose folder the list read before git or gh ran lacks, None where there
    is none; several, as when another process added one meanwhile, are refused, since which one was made cannot be
    told."""
    known = {worktree.path for worktree in before}
    made = [worktree for worktree in git.worktrees(clone) if worktree.path not in known]
    if len(made) > 1:
        raise common.Refused(f"git made one of the new worktrees {issues.joined([str(worktree.path) for worktree in made])}, and coduck cannot tell which, so no review was opened; run coduck review new in it")
    return made[0] if made else None


def worktree_add(passed: list[str], by: common.Writer, product: str | None, base: str | None, labels: Sequence[str], projects: Sequence[str], parents: Sequence[str]) -> int:
    """Rules 443 to 445: git worktree add with the arguments passed, after the product, the base and the holders are
    found, and an open of the new worktree's branch with no description. Answers the exit code."""
    cwd = Path.cwd()
    made = opening(cwd, product, labels, projects, parents)
    against = review.base_of(made.clone, base)
    before = git.worktrees(made.clone)
    code = git.passed(["worktree", "add", *passed], cwd)
    if code != 0:
        print(f"coduck: git worktree add exited with {code}, so no review was opened", file=sys.stderr)
        return code
    worktree = new_worktree(made.clone, before)
    if worktree is None:
        raise common.Refused("git made no worktree that coduck can find, so no review was opened")
    if worktree.branch is None:
        raise common.Refused(f"the new worktree {worktree.path} has a detached HEAD, so no review was opened; check out a branch there and run coduck review new")
    taken = open_review_of(made.product, worktree.branch)
    if taken is not None:
        print(f"branch {worktree.branch} has an open review already: review {taken}; the worktree is made and no review was opened")
        return 0
    opened(made, worktree.branch, against, None, by)
    return 0


def title_from(url: str, given: str | None) -> str:
    """Rule 448: the title of the product a clone makes: the one -t gives, else the last segment of the URL without
    its credentials, its query and its fragment, refused where no title is left."""
    title = review.last_segment(issues.without_secrets(url)) if given is None else given
    if not title.strip():
        raise common.Refused("give the product's title with -t")
    return title


def clone(url: str, folder: str | None, by: common.Writer, product: str | None, title: str | None) -> int:
    """Rules 446 to 449: git clone of the URL into the folder given or one of git's choosing, after -p is looked up
    and -t checked, and then the new clone in the registry of the product -p names, or of the one product whose origin
    it fits, or of the product made from its URL where none has that origin. Every message names the URL without its
    credentials, its query and its fragment. Answers the exit code."""
    cwd = Path.cwd()
    named = None if product is None else issues.lookup(issues.catalog(state.read(), stamps=False), "product", product)
    given = None if title is None else issues.title_value(title)
    before = set(os.listdir(cwd)) if folder is None else set()
    code = git.clone_passed(url, folder, cwd)
    if code != 0:
        print(f"coduck: git clone exited with {code}, so no product was made and no clone registered", file=sys.stderr)
        return code
    shown = issues.without_secrets(url)
    untold = common.Refused(f"git cloned {shown}, and coduck cannot tell into which folder; run coduck product register in the clone")
    if folder is None:
        added = set(os.listdir(cwd)) - before
        if len(added) != 1:
            raise untold
        folder = added.pop()
    where = cwd / folder
    cloned = git.own_repository(where)
    if cloned is None:
        raise untold
    remotes = review.remotes_of(cloned)
    if named is None:
        cat = issues.catalog(state.read(), stamps=False)
        fits = issues.unique(name for name, _, _ in issues.products_for(cat, remotes))
        if len(fits) > 1:
            print(f"the clone fits {issues.joined(fits)} by their origins; coduck review new names the product with -p")
            return 0
        if fits:
            named = fits[0]
        else:
            if not remotes:
                raise common.Refused(f"git cloned {shown} into {where}, which has no remote, so no product was made and no clone registered; run coduck product register in the clone")
            origin = issues.without_secrets(remotes[0][1])
            made = title_from(origin, given)
            clones.writable()
            named = issues.create_product(by, made, "", origin)["name"]
            print(f"created product {named} with origin {origin}")
    clones.add(named, cloned)
    print(f"clone {cloned} is a clone of product {named} on this machine")
    return 0


def gh_on_path() -> None:
    """Rule 450: refuses coduck pr checkout before anything else where gh is not on the PATH."""
    if shutil.which("gh") is None:
        raise common.Refused("coduck pr checkout runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login")


def pr_checkout(passed: list[str], by: common.Writer, product: str | None, labels: Sequence[str], projects: Sequence[str], parents: Sequence[str]) -> int:
    """Rules 450 to 454: gh pr checkout with the arguments passed, after the product and the holders are found, then
    gh pr view of the branch it checked out, and an open of that branch against the pull request's base, with its
    title and text as the description and its address as a note; that gh is on the PATH is the caller's to check
    before anything else, gh_on_path. Answers the exit code."""
    cwd = Path.cwd()
    made = opening(cwd, product, labels, projects, parents)
    before = git.worktrees(made.clone)
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        code = git.waited(subprocess.Popen(["gh", "pr", "checkout", *passed], cwd=cwd))
    finally:
        git.forget_all()
    if code != 0:
        print(f"coduck: gh pr checkout exited with {code}, so no review was opened", file=sys.stderr)
        return code
    worktree = new_worktree(made.clone, before)
    folder, branch = (git.toplevel(cwd), git.current_branch(cwd)) if worktree is None else (worktree.path, worktree.branch)
    if branch is None:
        raise common.Refused("the pull request is checked out with a detached HEAD, so no review was opened")
    taken = open_review_of(made.product, branch)
    if taken is not None:
        print(f"branch {branch} has an open review already: review {taken}; the pull request is checked out and nothing was opened")
        return 0
    pull = viewed(folder, branch)
    head = git.ref_commit(made.clone, review.LOCAL + branch)
    oid = pull["headRefOid"]
    if head is None or COMMIT.fullmatch(oid) is None or not (oid == head or git.is_ancestor(made.clone, oid, head)):
        raise common.Refused(f"gh pr view names pull request {pull['url']}, whose head {oid} branch {branch} does not hold, so no review was opened; open it with coduck review new")
    body = pull["body"].replace("\r\n", "\n")
    name = opened(made, branch, pull_base(made.clone, pull["url"], pull["baseRefName"]), f"# {pull['title']}\n\n{body}" if body else f"# {pull['title']}\n", by)
    try:
        note = review.add_note(review.place_of(name, folder), by, review.note_text(pull["url"]))["note"]
    except (common.Refused, git.GitError, OSError) as error:
        raise common.Refused(f"review {name} was opened and its note of the pull request was refused: {error}") from None
    print(f"added note {note} to review {name}")
    return 0


def pull_base(clone: Path, url: str, base: str) -> tuple[str, str]:
    """Rules 356 and 452: the pull request's base, as a record keeps it: the branch of that name of the pull
    request's own repository, its address without the closing /pull/N, as the clone knows it under the first of its
    remotes whose URL is that repository that has it, with that URL without credentials; never a local branch.
    Refused where no remote of the clone is that repository, and where none of those has the branch."""
    repository = PULL.sub("", url)
    fitting = [(name, held) for name, held in review.remotes_of(clone) if issues.one_repository(held, repository)]
    if not fitting:
        raise common.Refused(f"the pull request is of {repository}, and no remote of this clone is that repository; add a remote for it and fetch it, then run coduck review new -b REMOTE/{base}")
    found = next(((name, held) for name, held in fitting if git.ref_commit(clone, f"refs/remotes/{name}/{base}") is not None), None)
    if found is None:
        raise common.Refused(f"the pull request's base {base} is no branch of {fitting[0][0]} that this clone knows; fetch it, then run coduck review new -b {fitting[0][0]}/{base}")
    return base, issues.without_secrets(found[1])


def viewed(folder: Path, branch: str) -> dict[str, str]:
    """Rules 451 and 454: gh pr view of the pull request the branch checked out in the folder belongs to, by gh's own
    answer, with standard input empty and stopped with its group after VIEW_SECONDS: the fields asked, each a text.
    Refused where gh fails, runs past its time, prints no JSON object or lacks a field."""

    def failed(words: str) -> common.Refused:
        return common.Refused(f"gh checked out branch {branch}, and gh pr view could not say its pull request: {words}; open the review with coduck review new")

    try:
        proc = git.bounded(["gh", "pr", "view", "--json", ",".join(VIEW_FIELDS)], "pr view", folder, None, dict(os.environ), VIEW_SECONDS, None)
    except git.Stopped:
        raise failed(f"it did not end within {VIEW_SECONDS:g} seconds, so it was stopped") from None
    if proc.returncode != 0:
        raise failed(proc.stderr.decode(errors="replace").strip() or f"it exited with {proc.returncode}")
    try:
        answer = json.loads(proc.stdout)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise failed("it printed no JSON object")
    missing = [key for key in VIEW_FIELDS if not isinstance(answer.get(key), str)]
    if missing:
        raise failed(f"its answer lacks {issues.joined(missing)}")
    return {key: answer[key] for key in VIEW_FIELDS}
