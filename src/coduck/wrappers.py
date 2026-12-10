"""The two commands that run git as the user typed it and then do what CoDuck adds, rules 442 to 449: coduck worktree
add opens a review of the new worktree's branch, and coduck clone puts the new clone in the registry, making its
product where none has its origin; and what an open after git or gh shares, which gh.py's coduck gh pr checkout uses
too. Only a person or an agent runs them, rule 468: nothing of the server imports this module. git runs through
git.py, whose passed and clone_passed run it as typed. What git prints is the user's and is never read: what it made
is found from git worktree list, the folder's entries and the clone's own configuration."""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from coduck import clones, common, git, issues, review, state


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

