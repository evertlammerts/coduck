"""The head of a review of 1.7.0 where the head tests leave it open: the tooltip of the repository by the source the
view read it from, a repository whose path has one segment, a clone with remotes of other names only, a branch whose
upstream is another branch, the base's repository in the view, the head fitted again whenever its width changes, by
the window or by the file tree, and the commits' menu of line 2, which no box of the head cuts off; and from the
outside round, a long product title in line 1, a project reached through many issues in About, the focus of the head
and of Part of through a redraw and a fold, and the boards' words of a title with a comma."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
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
    "origin": ({"origin": ADDRESS, "found": None}, None, f"The remote origin of the clone the review was opened in: {ADDRESS}"),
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


def test_an_upstream_of_another_name_is_the_remote_of_the_branch(repo, coduck, note, isolated, server):
    """Rule 4.14: the remote of the branch's upstream names the repository whatever the upstream branch is called
    there, so a branch that tracks main of a remote fork names the fork, before the clone's remote origin."""
    name = rp.opened(coduck, repo.worktree, note)
    nothing_recorded(isolated, name)
    with_upstream(repo, merge="main")

    assert server.review(name)["repository"] == {"source": "upstream", "url": FORK}


def test_an_upstream_in_the_clone_itself_is_no_remote(repo, coduck, note, isolated, server):
    """Rule 4.14: an upstream that is a branch of the clone itself, the remote ".", names no repository, so the clone's
    remote origin does."""
    name = rp.opened(coduck, repo.worktree, note)
    nothing_recorded(isolated, name)
    g.add_setting(repo.root, f"branch.{g.BRANCH}.remote", ".")
    g.add_setting(repo.root, f"branch.{g.BRANCH}.merge", "refs/heads/main")

    assert server.review(name)["repository"] == {"source": "clone-origin", "url": g.ORIGIN}


def test_an_upstream_given_as_an_address_names_that_address(repo, coduck, note, isolated, server):
    """Rule 4.14: an upstream whose remote is an address itself, as gh sets one for a fork, names that address,
    without its credentials."""
    name = rp.opened(coduck, repo.worktree, note)
    nothing_recorded(isolated, name)
    g.add_setting(repo.root, f"branch.{g.BRANCH}.remote", "https://robot:s3cret@example.test/acme/widgets-fork.git")
    g.add_setting(repo.root, f"branch.{g.BRANCH}.merge", "refs/heads/patch-1")

    assert server.review(name)["repository"] == {"source": "upstream", "url": FORK}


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


# ==== from the outside round

LONG_PRODUCT = "The widgets of the prepared statements and of every other part of the C API that a binding reads"


def inside(scope, item) -> bool:
    """Whether the item is drawn whole inside the scope's box, by the width."""
    outer, inner = rp.box(scope), rp.box(item)
    return outer["x"] - 0.5 <= inner["x"] and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + 0.5


def test_a_long_product_title_gives_way_last_so_that_an_entry_and_plus_n_show(repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling on rules 4.8 and 4.12: once the issue and project titles are cut and the second entry is
    folded, the product's title is cut too, down to 12 characters, so that the first entry and "+N" always show."""
    state, name = hm.opened(repo, coduck, note, isolated)
    state.commit({f"products/{hm.PRODUCT}.md": sf.product(LONG_PRODUCT, origin=hm.WIDGETS, labels=["page"])})
    hm.name_it(state, name, issues=[hm.ON_BOARD, hm.LONG_ISSUE])
    line = hm.where(tab)
    pill = line.locator(cd("review-product")).locator(cd("product-pill"))

    for width in (1440, 1024, 700):
        hm.at_width(tab, width)
        tab.goto(hm.address(server, name))
        expect(pill).to_have_attribute("title", f"Product {LONG_PRODUCT}: opens its page")
        hm.expect_entries(tab, [("issue", hm.ON_BOARD, hm.BOARD)])
        expect(hm.more(tab)).to_have_attribute("data-n", "1")

        assert inside(line, hm.entry(tab, "issue", hm.ON_BOARD)), f"the first entry runs out of line 1 at {width}"
        assert inside(line, hm.more(tab)), f'"+N" runs out of line 1 at {width}'
        assert line.evaluate("(el) => el.scrollWidth <= el.clientWidth + 1"), f"line 1 runs over at {width}"
        title = pill.locator("span")
        assert hm.holds_at_least(title, LONG_PRODUCT, 12), f"the product title shows fewer than 12 characters at {width}"
        if width == 700:
            assert title.evaluate("(el) => el.scrollWidth > el.clientWidth + 1"), "the product title is not cut at 700"


LONG_BOARD = "30-the-long-board"
STEPS = [f"{n}-step-{n}" for n in range(31, 36)]


def test_a_project_through_many_issues_names_two_and_how_many_more(repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling on rules 4.26 and 4.30: a project reached through many issues names two of them, then
    "and N more", the whole list in the tooltip, and stays inside its chip and the column at 1024."""
    state, name = hm.opened(repo, coduck, note, isolated)
    files = {f"issues/{n}.md": sf.issue(f"Step {n.split('-')[0]}", product=hm.PRODUCT, state="todo", reviews=[name]) for n in STEPS}
    state.commit(files | {f"projects/{LONG_BOARD}.md": sf.project("The long board", product=hm.PRODUCT, issues=STEPS)})
    hm.at_width(tab, 1024)

    tab.goto(hm.address(server, name))

    through = hm.about(tab).locator(cd("holder", kind="project", name=LONG_BOARD))
    expect(through).to_contain_text(re.compile(r"through\s+31,\s+32\s+and\s+3\s+more"))
    words = through.get_by_text(re.compile(r"^through")).last
    expect(words).to_have_attribute("title", re.compile(r"31, 32, 33, 34 and 35"))
    hm.expect_inside(hm.about(tab), hm.ABOUT_ITEMS, hm.ABOUT_LINES, "About at 1024")
    assert inside(through, words), "the words through stand outside their chip"


def focused_in(page: Page, selector: str) -> bool:
    return page.evaluate("(selector) => !!(document.activeElement && document.activeElement.closest(selector))", selector)


def test_plus_n_keeps_the_focus_when_part_of_changes_elsewhere(repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling: a control of the head that is still there after the redraw keeps the focus, here
    "+N" when another hand makes the review part of one more project."""
    state, name = hm.opened(repo, coduck, note, isolated)
    hm.name_it(state, name, issues=[hm.ON_BOARD, hm.ALONE, hm.SECOND])
    tab.goto(hm.address(server, name))
    plus = hm.more(tab)
    expect(plus).to_have_attribute("data-n", "1")
    plus.focus()

    hm.name_it(state, name, projects=[hm.RELEASE])

    expect(plus).to_have_attribute("data-n", "2")
    expect(plus).to_be_focused()


def test_a_chip_of_line_1_that_goes_hands_the_focus_to_the_next_control(repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling: where the focused control of line 1 is gone after the redraw, the focus goes to the
    next control of line 1."""
    state, name = hm.opened(repo, coduck, note, isolated)
    hm.name_it(state, name, issues=[hm.ALONE, hm.SECOND])
    tab.goto(hm.address(server, name))
    hm.expect_entries(tab, [("issue", hm.ALONE, ""), ("issue", hm.SECOND, "")])
    hm.entry(tab, "issue", hm.ALONE).locator(cd("issue-ref")).focus()

    state.commit({f"issues/{hm.ALONE}.md": hm.issue_file(hm.ALONE)})

    hm.expect_entries(tab, [("issue", hm.SECOND, "")])
    expect(hm.entry(tab, "issue", hm.SECOND).locator(cd("issue-ref"))).to_be_focused()


def test_a_fold_hands_the_focus_to_plus_n_and_an_unfold_keeps_it_in_line_1(repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling: a resize that folds the focused second entry gives the focus to the next control of
    line 1, "+N", and one that unfolds it again, which takes "+N" away, keeps the focus in line 1."""
    state, name = hm.opened(repo, coduck, note, isolated)
    hm.name_it(state, name, issues=[hm.ON_BOARD, hm.LONG_ISSUE])
    hm.at_width(tab, 1440)
    tab.goto(hm.address(server, name))
    hm.expect_entries(tab, [("issue", hm.ON_BOARD, hm.BOARD), ("issue", hm.LONG_ISSUE, hm.LONG_PROJECT)])
    hm.entry(tab, "issue", hm.LONG_ISSUE).locator(cd("issue-ref")).focus()

    hm.at_width(tab, 600)

    expect(hm.more(tab)).to_be_focused()

    hm.at_width(tab, 1440)

    expect(hm.more(tab)).to_have_count(0)
    pf.until(lambda: focused_in(tab, "[data-cd=review-where]"), what="the focus in line 1")


def test_a_chip_of_part_of_keeps_the_focus_when_part_of_changes_elsewhere(repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling: a chip of Part of that is still there after the redraw keeps the focus, when another
    hand makes the review part of one more project."""
    state, name = hm.opened(repo, coduck, note, isolated)
    hm.name_it(state, name, issues=[hm.ALONE])
    tab.goto(hm.address(server, name))
    chip = hm.about(tab).locator(cd("holder", kind="issue", name=hm.ALONE)).locator(cd("issue-ref"))
    expect(chip).to_be_visible()
    chip.focus()

    hm.name_it(state, name, projects=[hm.RELEASE])

    expect(hm.about(tab).locator(cd("holder", kind="project", name=hm.RELEASE))).to_be_visible()
    expect(chip).to_be_focused()


def test_the_boards_of_an_issue_are_joined_whatever_their_titles_hold(repo, coduck, note, isolated, server, tab):
    """Rule 4.10 and the coordinator's ruling: the titles of the boards are joined with commas and a last "and", and a
    comma inside a title stays as it is."""
    state, name = hm.opened(repo, coduck, note, isolated)
    shared = "41-shared-far"
    boards = {"21-alpha": "Alpha", "22-beta": "Beta", "23-gamma": "Gamma, phase 2"}
    files = {f"projects/{n}.md": sf.project(title, product=hm.PRODUCT, issues=[shared]) for n, title in boards.items()}
    state.commit(files | {f"issues/{shared}.md": sf.issue("Far and shared", product=hm.PRODUCT, state="todo", reviews=[name])})

    tab.goto(hm.address(server, name))

    chip = hm.entry(tab, "issue", shared).locator(cd("issue-ref"))
    expect(chip).to_have_attribute("title", "Issue 41: Far and shared. On the boards of Alpha, Beta and Gamma, phase 2")


PAGE = Path(__file__).resolve().parents[1] / "src" / "coduck" / "page"
FEED_MENU = ("menu-btn", "reviews-menu", "rv-group", "rv-gh", "rv-row", "rv-t", "rv-where", "rv-ph", "rv-project", "rv-note", "rv-all")


def test_the_stylesheet_keeps_no_rule_of_the_feeds_menu():
    """The feed is gone, and with it its menu: no element of the page carries a class of that menu any more, and the
    stylesheet of the review keeps no rule for one."""
    code = "\n".join(path.read_text() for path in sorted(PAGE.glob("*.js")) + [PAGE / "index.html"])
    css = (PAGE / "style.css").read_text()
    for name in FEED_MENU:
        assert not re.search(rf"""["' ]{re.escape(name)}["' ]""", code), f"the page still draws the class {name}"
        assert not re.search(rf"\.{re.escape(name)}(?![\w-])", css), f"style.css still styles the class {name}"


# The keys the page knows its controls by across a redraw (controlOf of ui.js): the tag and every data attribute but
# the counts shown, of each control drawn in the block, in the order they stand.
CONTROL_KEYS = """(block) => [...block.querySelectorAll("a, button")].filter((el) => el.getClientRects().length > 0)
  .map((el) => [el.tagName, ...Object.keys(el.dataset).filter((k) => k !== "n" && k !== "state").sort().map((k) => `${k}=${el.dataset[k]}`)].join(" "))"""
TWO_BOARDS = {"36-the-first-board": ["37-first-a", "38-first-b"], "39-the-second-board": ["40-second-a", "41-second-b"]}


def test_a_through_link_keeps_the_focus_and_no_two_controls_are_alike(repo, coduck, note, isolated, server, tab):
    """The coordinator's ruling on the focus: every control of line 1 and of Part of is told from every other by what
    it carries, two board chips of one project and the links "through" among them, so that a redraw from a change made
    elsewhere gives the focus back to the same link "through" it was on."""
    state, name = hm.opened(repo, coduck, note, isolated)
    files = {f"projects/{board}.md": sf.project(f"Board {board.split('-')[0]}", product=hm.PRODUCT, issues=issues) for board, issues in TWO_BOARDS.items()}
    files |= {f"issues/{n}.md": sf.issue(f"Issue {n.split('-')[0]}", product=hm.PRODUCT, state="todo", reviews=[name]) for issues in TWO_BOARDS.values() for n in issues}
    state.commit(files)
    tab.goto(hm.address(server, name))
    last = hm.about(tab).locator(cd("holder", kind="project", name="39-the-second-board")).get_by_role("link", name="41", exact=True)
    expect(last).to_be_visible()
    for block in (hm.where(tab), hm.about(tab).locator(cd("part-of"))):
        keys = block.evaluate(CONTROL_KEYS)
        assert len(keys) == len(set(keys)), f"two controls are alike: {sorted(k for k in keys if keys.count(k) > 1)}"
    last.focus()

    hm.name_it(state, name, projects=[hm.RELEASE])

    expect(hm.about(tab).locator(cd("holder", kind="project", name=hm.RELEASE))).to_be_visible()
    expect(last).to_be_focused()
