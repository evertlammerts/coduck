"""Rules 438 to 441: coduck review new of the branch checked out. Its description is optional: without one the review's
title is the branch's name until a description gives one, and a description with no first line to take a title from
is refused as before. Its product is the one -p names, which the registry then keeps for the clone, else the one the
registry names for the clone, of several the one whose origin is a remote of the clone, else the one product whose
origin is a remote of the clone; an open never makes a product. A branch of a product with an open review takes no
other, whichever clone opened it, and open prints the name, the branch, the product and what names the review."""

import json
from pathlib import Path

from test_registry import (
    FORK,
    PAGE,
    clone_of,
    registry,
    registry_file,
    second_clone,
    with_page,
)

import gitfixtures as g
import statefixtures as sf
from conftest import PRODUCT

NO_TITLE = "the description has no first line to take the title from"
SPLIT = "# Keep the split as tall as its column\n\nThe split view keeps its height.\n"


def opened_line(name: str, branch: str, product: str = PRODUCT, holders: str = "") -> str:
    return f"opened review {name} of {branch} for product {product}{holders}\n"


def worktree_of(repo: g.Repo, branch: str, folder: str) -> Path:
    """A worktree of the repo on a new branch from main, in a folder of the name given, with one commit of its own."""
    path = g.add_worktree(repo.root, repo.root.parent / folder, branch)
    g.commit_files(path, {f"{folder}.txt": f"{folder}\n"}, f"Add {folder}")
    return path


def test_open_without_a_description_takes_the_branchs_name_as_its_title(repo, coduck, server, isolated, note):
    branch = "docs/Split_height.v2"
    worktree = worktree_of(repo, branch, "split")
    name = f"{PRODUCT}:{branch}"

    made = coduck(worktree, "review", "new")
    review = g.read_review(sf.state_path(isolated), name)
    shown = coduck.ok(worktree, "review", "show").out.split("\n")

    assert sf.outcome(made) == (0, opened_line(name, branch), "")
    assert (review.review["title"], review.description) == (branch, "")
    assert server.entry(name)["title"] == branch
    assert shown[0] == branch
    assert registry(isolated)["clones"] == {PRODUCT: [clone_of(repo)]}


def test_a_later_description_gives_the_review_its_title(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new"))
    store = sf.state_path(isolated)
    untitled = g.read_review(store, name).review["title"]

    coduck.ok(repo.worktree, "review", "text", note(SPLIT))
    described = g.read_review(store, name)

    assert (name, untitled) == (f"{PRODUCT}:{g.BRANCH}", g.BRANCH)
    assert (described.review["title"], described.description) == ("Keep the split as tall as its column", SPLIT)
    assert server.entry(name)["title"] == "Keep the split as tall as its column"
    assert list(g.stored(store)) == [name]


def test_an_empty_description_file_is_still_refused(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    refs = g.refs(store)

    refused = [coduck(repo.worktree, "review", "new", note(text)) for text in ("", "\n\n  \n", "#\n\nNo title above.\n")]
    from_input = coduck(repo.worktree, "review", "new", "-", input="")

    assert [sf.outcome(r) for r in (*refused, from_input)] == [(1, "", f"coduck: {NO_TITLE}\n")] * 4
    assert g.refs(store) == refs
    assert coduck.opened(coduck(repo.worktree, "review", "new")) == f"{PRODUCT}:{g.BRANCH}"


def test_a_clone_registered_for_one_product_opens_for_it_whatever_its_remotes(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    store = sf.state_path(isolated)
    coduck.opened(coduck(worktree_of(repo, "page", "page"), "review", "new", "-p", "the-page", note("# Add the page\n")))
    fork = g.make_repo(tmp_path / "forks", "fork", origin=FORK)
    coduck.ok(fork.worktree, "product", "register", "coduck")

    in_the_repo = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))
    in_the_fork = coduck(worktree_of(fork, "second", "fork-second"), "review", "new", note("# Add second\n"))

    assert sf.outcome(in_the_repo) == (0, opened_line(f"{PAGE}:{g.BRANCH}", g.BRANCH, PAGE), "")
    assert sf.outcome(in_the_fork) == (0, opened_line(f"{PRODUCT}:second", "second"), "")
    # The product came from the registry, so the record names no remote it was found by.
    assert ["found" in g.read_review(store, name).review for name in (f"{PAGE}:{g.BRANCH}", f"{PRODUCT}:second")] == [False, False]


def test_a_clone_registered_for_two_products_opens_for_the_one_its_remotes_fit(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    coduck.opened(coduck(worktree_of(repo, "page", "page"), "review", "new", "-p", PAGE, note("# Add the page\n")))
    coduck.ok(repo.worktree, "product", "register", PRODUCT)

    opened = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))

    assert registry(isolated)["clones"] == {PAGE: [clone_of(repo)], PRODUCT: [clone_of(repo)]}
    assert sf.outcome(opened) == (0, opened_line(f"{PRODUCT}:{g.BRANCH}", g.BRANCH), "")


def test_open_p_of_another_product_adds_it_and_the_next_plain_open_asks_which(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    store = sf.state_path(isolated)
    fork = g.make_repo(tmp_path / "forks", "fork", origin=FORK)
    coduck.opened(coduck(fork.worktree, "review", "new", "-p", "coduck", note(g.DESCRIPTION)))
    plain = coduck(worktree_of(fork, "plain", "fork-plain"), "review", "new", note("# Add plain\n"))

    other = coduck(worktree_of(fork, "page", "fork-page"), "review", "new", "-p", "the-page", note("# Add the page\n"))
    refs = g.refs(store)
    asked = coduck(worktree_of(fork, "third", "fork-third"), "review", "new", note("# Add third\n"))

    assert sf.outcome(plain) == (0, opened_line(f"{PRODUCT}:plain", "plain"), "")
    assert sf.outcome(other) == (0, opened_line(f"{PAGE}:page", "page", PAGE), "")
    assert registry(isolated)["clones"] == {PRODUCT: [clone_of(fork)], PAGE: [clone_of(fork)]}
    assert sf.outcome(asked) == (1, "", f"coduck: {PRODUCT} and {PAGE} are both products of this clone on this machine; name the product with -p\n")
    assert g.refs(store) == refs


def test_a_branch_with_an_open_review_takes_no_other_whichever_clone_opened_it(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    twin = second_clone(repo, tmp_path, "twin")

    in_the_twin = coduck(twin, "review", "new", note("# The twin's own change\n"))
    registry_file(isolated).unlink()
    known_nowhere = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))
    before = g.named_before(store, name)
    of_before = coduck(twin, "review", "new", note(g.DESCRIPTION))
    refs = g.refs(store)
    for_the_page = coduck(twin, "review", "new", "-p", PAGE, note("# The page's side of it\n"))

    assert [sf.outcome(r) for r in (in_the_twin, known_nowhere)] == [(1, "", f"coduck: branch {g.BRANCH} has an open review already: review {name}\n")] * 2
    assert sf.outcome(of_before) == (1, "", f"coduck: branch {g.BRANCH} has an open review already: review {before}\n")
    assert set(g.refs(store)) - set(refs) == {g.review_ref(f"{PAGE}:{g.BRANCH}")}
    assert sf.outcome(for_the_page) == (0, opened_line(f"{PAGE}:{g.BRANCH}", g.BRANCH, PAGE), "")


def test_open_prints_the_name_the_branch_the_product_and_the_holders(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {"projects/1-split.md": sf.project("Split", product=PRODUCT), "projects/2-pages.md": sf.project("Pages", product=PRODUCT), "issues/1-height.md": sf.issue("Height", product=PRODUCT, state="todo")})
    branch = "docs/split-height"
    worktree = worktree_of(repo, branch, "split")

    first = coduck(worktree, "review", "new", "-i", "split", "-i", "2", "-c", "height", note(SPLIT))
    server.done(f"{PRODUCT}:{branch}").expect_ok()
    second = coduck(worktree, "review", "new")

    assert sf.outcome(first) == (0, opened_line(f"{PRODUCT}:{branch}", branch, holders=", in project 1-split, in project 2-pages, a part of issue 1-height"), "")
    assert sf.outcome(second) == (0, opened_line(f"{PRODUCT}:{branch}:2", branch), "")
    assert [coduck.opened(r) for r in (first, second)] == [f"{PRODUCT}:{branch}", f"{PRODUCT}:{branch}:2"]
    assert json.loads(coduck.ok(worktree, "review", "show", "-j").out)["name"] == f"{PRODUCT}:{branch}:2"
