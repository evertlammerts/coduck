"""The head of a review of 1.7.0 where the head tests leave it open: the tooltip of the repository by the source the
view read it from, a repository whose path has one segment, a clone with remotes of other names only, a branch whose
upstream is another branch, the base's repository in the view, the head fitted again whenever its width changes, by
the window or by the file tree, and the commits' menu of line 2, which no box of the head cuts off."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import reviewpage as rp
import test_page_review_head_more as hm
from pagefixtures import cd

ADDRESS = "https://example.test/acme/widgets-ready.git"
FORK = "https://example.test/acme/widgets-fork.git"


def nothing_recorded(isolated, name: str) -> None:
    """Takes every address out of the review's record, so that the view reads the clone here for one."""
    hm.rewritten(isolated, name, origin=None, found=None, remote=None)


def with_upstream(repo: g.Repo, merge: str = g.BRANCH) -> None:
    """Makes a remote fork the upstream of the review's branch in the clone, of the branch given."""
    g.add_setting(repo.root, "remote.fork.url", FORK)
    g.add_setting(repo.root, f"branch.{g.BRANCH}.remote", "fork")
    g.add_setting(repo.root, f"branch.{g.BRANCH}.merge", f"refs/heads/{merge}")


# Each source of the repository: the record's fields and what the clone holds, and the tooltip of the repository.
TOOLTIPS = {
    "remote": ({"remote": {"url": ADDRESS, "branch": g.BRANCH}}, None, f"The remote the ready signal checked: {ADDRESS}"),
    "origin": ({"origin": ADDRESS, "found": None}, None, f"The repository the branch was pushed from when the review was opened: {ADDRESS}"),
    "found": ({"origin": None, "found": {"url": ADDRESS}}, None, f"The remote whose address was the product's origin when the review was opened, {ADDRESS}"),
    "upstream": (None, "upstream", f"The remote of the branch's upstream in the clone here, {FORK}: the review recorded no repository"),
    "clone-origin": (None, None, f"The remote origin of the clone here, {g.ORIGIN}: the review recorded no repository"),
    "folder": (None, "bare", "A clone of this machine with no remote: {folder}"),
}


@pytest.mark.parametrize("source", list(TOOLTIPS))
def test_the_tooltip_of_the_repository_says_where_it_was_read(source, repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling on rule 4.14: the repository's tooltip has the words the round 2 mockups give its
    source, the address whole after them, and for a clone with no remote the words of the rule."""
    fields, clone, words = TOOLTIPS[source]
    name = rp.opened(coduck, repo.worktree, note)
    if fields is None:
        nothing_recorded(isolated, name)
    else:
        hm.rewritten(isolated, name, **fields)
    if clone == "upstream":
        with_upstream(repo)
    if clone == "bare":
        g.forget_setting(repo.root, "remote.origin.url")

    tab.goto(hm.address(server, name))

    shown = hm.line_2(tab).locator(cd("review-repo"))
    expect(shown).to_have_attribute("data-source", source)
    expect(shown).to_have_attribute("title", words.format(folder=repo.root.resolve()))


def test_a_repository_of_one_segment_shows_that_segment(repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling on rule 4.15: an address whose path has one segment shows that one segment."""
    name = rp.opened(coduck, repo.worktree, note)
    hm.rewritten(isolated, name, remote={"url": "https://example.test/widgets.git", "branch": g.BRANCH})

    tab.goto(hm.address(server, name))

    expect(hm.line_2(tab).locator(cd("review-repo"))).to_have_text("widgets")


def test_a_clone_with_remotes_of_other_names_only_is_named_by_its_folder(repo, coduck, note, isolated, server):
    """The coordinator's ruling on rule 4.14: a clone here whose branch has no upstream and that has remotes, none
    named origin, gives the folder of the clone, as one with no remote does."""
    name = rp.opened(coduck, repo.worktree, note)
    nothing_recorded(isolated, name)
    g.git(repo.root, "remote", "rename", "origin", "mirror")

    assert server.review(name)["repository"] == {"source": "folder", "path": str(repo.root.resolve())}


def test_an_upstream_of_another_branch_is_no_source(repo, coduck, note, isolated, server):
    """Rule 4.14 by review.upstream_of: the branch's upstream counts only where it is the branch of the same name on a
    remote, so an upstream of another branch, as git worktree add sets one, leaves the clone's remote origin."""
    name = rp.opened(coduck, repo.worktree, note)
    nothing_recorded(isolated, name)
    with_upstream(repo, merge="main")

    assert server.review(name)["repository"] == {"source": "clone-origin", "url": g.ORIGIN}


# Each base: how the review was opened, the baseRemote its record then takes, and the view's baseRepository.
BASE_REPOSITORIES = {
    "a local branch": (("-b", "main"), None, None),
    "the branch's own repository": (("-b", "origin/main"), None, None),
    "the branch's repository written another way": (("-b", "origin/main"), "ssh://git@example.test/coduck.git", None),
    "another repository": (("-b", "origin/main"), "https://example.test/upstream-org/coduck.git", "https://example.test/upstream-org/coduck.git"),
}


@pytest.mark.parametrize("case", list(BASE_REPOSITORIES))
def test_the_view_names_the_base_repository_only_where_it_is_another(case, repo, coduck, note, isolated, server):
    """Rule 4.16: the view gives the record's baseRemote as baseRepository only where it is not one repository with
    the branch's by issues.origin_key, null for a local branch and for the branch's own repository however written."""
    options, base_remote, expected = BASE_REPOSITORIES[case]
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, *options)
    if base_remote is not None:
        hm.rewritten(isolated, name, baseRemote=base_remote)

    view = server.review(name)

    assert (view["repository"]["url"], view["baseRepository"]) == (g.ORIGIN, expected)


def test_line_1_unfolds_again_when_the_window_widens(repo, coduck, note, isolated, server, tab):
    """Rule 4.12 both ways: the second entry that folded into "+N" in a narrow window stands again, and "+N" goes,
    once the window is wide again, the issue title back to its 34 characters at most."""
    state, name = hm.opened(repo, coduck, note, isolated)
    hm.name_it(state, name, issues=[hm.ON_BOARD, hm.LONG_ISSUE])
    hm.at_width(tab, 1440)
    tab.goto(hm.address(server, name))
    both = [("issue", hm.ON_BOARD, hm.BOARD), ("issue", hm.LONG_ISSUE, hm.LONG_PROJECT)]
    hm.expect_entries(tab, both)
    title = hm.entry(tab, "issue", hm.LONG_ISSUE).locator(cd("issue-ref")).locator(cd("chip-title"))
    wide = rp.box(title)["width"]

    hm.at_width(tab, 600)

    hm.expect_entries(tab, both[:1])
    expect(hm.more(tab)).to_have_attribute("data-n", "1")

    hm.at_width(tab, 1440)

    hm.expect_entries(tab, both)
    expect(hm.more(tab)).to_have_count(0)
    assert rp.box(title)["width"] == pytest.approx(wide, abs=1)


def test_the_head_is_fitted_again_when_the_file_tree_shows_or_hides(repo, coduck, note, isolated, server, tab):
    """Rules 4.17 and 4.30 on Files changed, where the head stands beside the file tree: showing the tree narrows the
    head with no change of the window, and line 2 then puts who opened the review on a line of its own; hiding it
    brings both groups back to one line. Nothing of the head leaves it either way."""
    head = hm.arranged("long", repo, coduck, note, isolated, server, None)
    hm.at_width(tab, 1440)
    tab.goto(hm.address(server, head.name))
    rp.tab_button(tab, "files").click()
    expect(tab.locator("#tree .tree-head")).to_be_visible()
    lands = hm.line_2(tab)
    where, who = lands.locator(cd("lands-where")), lands.locator(cd("lands-who"))
    toggle = rp.tree(tab).locator(".tree-head [data-act=toggle-tree]")

    expect(lands).to_have_class(re.compile(r"\bwho-apart\b"))
    assert not hm.same_row(where, who)
    hm.expect_inside(rp.facts(tab), hm.HEAD_ITEMS, hm.HEAD_LINES, "the head beside the tree")

    toggle.click()

    expect(tab.locator(cd("tree-show"))).to_have_count(1)
    expect(lands).not_to_have_class(re.compile(r"\bwho-apart\b"))
    assert hm.same_row(where, who)
    hm.expect_inside(rp.facts(tab), hm.HEAD_ITEMS, hm.HEAD_LINES, "the head with the tree hidden")

    tab.locator(cd("tree-show")).click()

    expect(lands).to_have_class(re.compile(r"\bwho-apart\b"))
    hm.expect_inside(rp.facts(tab), hm.HEAD_ITEMS, hm.HEAD_LINES, "the head beside the tree again")


def test_who_stays_inside_a_head_narrower_than_its_own_line(repo, coduck, note, isolated, server, tab):
    """Rule 4.30 past the widths the rules measure: at 700 with the tree shown the head is narrower than who opened
    the review on a line of its own, whose parts then go on to another line, and the page never scrolls sideways
    for the head."""
    _, name = hm.opened(repo, coduck, note, isolated)
    hm.at_width(tab, 700)
    rp.files_tab(tab, server, name)
    expect(tab.locator(cd("tree-show"))).to_have_count(0)

    hm.expect_inside(rp.facts(tab), hm.HEAD_ITEMS, hm.HEAD_LINES, "the head at 700 beside the tree")
    assert tab.locator("#rv-top").evaluate("(top) => [...top.querySelectorAll('*')].every((el) => el.getBoundingClientRect().right <= top.getBoundingClientRect().right + 0.5)")


def test_the_commits_menu_of_line_2_shows_whole(repo, coduck, note, isolated, server, tab):
    """Line 2 cuts what runs over in its group Where alone: the menu of the commits, which opens under the commits
    button of Who, stands whole over the page, its last commit the topmost element where it is drawn."""
    _, name = hm.opened(repo, coduck, note, isolated)
    hm.at_width(tab, 1024)
    tab.goto(hm.address(server, name))
    button = hm.line_2(tab).locator(cd("review-commits"))
    expect(button).to_be_visible()

    button.click()

    menu = rp.facts(tab).locator(".commits-menu")
    expect(menu).to_be_visible()
    last = menu.locator(".cm").last
    box = rp.box(last)
    assert tab.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('.commits-menu')", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
    assert rp.box(menu)["y"] + rp.box(menu)["height"] > rp.box(hm.line_2(tab))["y"] + rp.box(hm.line_2(tab))["height"]
