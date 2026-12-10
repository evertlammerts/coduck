"""Rules 4.1 to 4.30 and 8.5 to 8.7 of the page of 1.7.0: the head of a review in two lines under its bar, line 1
where the review belongs, its product and the issues and projects that name it, and line 2 where it lands and who
opened it, with the notices under them; the bar without the id; and the block About this review in Overview's column,
with nothing of the head or of About leaving its block at 1440, 1280 and 1024 wide; and what a screen reader is told
of them. Driven through the data-cd hooks of part B's HOOKS.md."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from urllib.parse import quote, unquote, urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd
from statecases import F

AGENT = rp.AGENT
WIDGETS = "https://example.test/acme/widgets.git"
PRODUCT = "1-widgets"
PRODUCT_TITLE = "Widgets"
SEEDED = "Bring in the products, projects and issues of the head of a review\n"

BOARD = "1-the-widget-board"
GEARS = "2-the-gear-board"
RELEASE = "3-release-plans"
DOCS = "4-docs-sweep"
LONG_PROJECT = "5-the-prepared-statements"
ON_BOARD = "11-draw-the-widget-head"
ALONE = "12-cut-long-titles"
SECOND = "13-keep-the-ids"
SHARED = "14-share-the-gears"
CLOSED = "15-an-old-fix"
LONG_ISSUE = "16-keep-the-type-after-a-rebind"
NO_STATE = "17-an-issue-without-a-state"
# Each project with its title and its board.
PROJECTS = {
    BOARD: ("The widget board", [ON_BOARD, SHARED]),
    GEARS: ("The gear board", [SHARED]),
    RELEASE: ("Release plans", []),
    DOCS: ("Docs sweep", []),
    LONG_PROJECT: ("The prepared statements of the C API", [LONG_ISSUE]),
}
# Each issue with its title and its state: ON_BOARD and LONG_ISSUE stand on one board each, SHARED on two, the rest on
# none.
ISSUES = {
    ON_BOARD: ("Draw the widget head", "todo"),
    ALONE: ("Cut long titles", "todo"),
    SECOND: ("Keep the ids", "in progress"),
    SHARED: ("Share the gears", "todo"),
    CLOSED: ("An old fix", "complete"),
    LONG_ISSUE: ("Keep the type of a prepared statement's result after a rebind of its parameters", "todo"),
}

LONG_BRANCH = "fix/keep-the-type-of-a-prepared-statement-result-after-a-rebind"
LONG_TITLE = "Keep the type of a prepared statement's result when the statement runs a second time after a rebind of its parameters"
LONG_REMOTE = "https://example.test/a-very-long-mirror-account/widgets-python-extensions-nightly.git"
UPSTREAM = "https://example.test/upstream-organisation/widgets-python-extensions.git"
OTHER_BASE = "https://example.test/acme/widgets-upstream.git"

WIDTHS = (1440, 1280, 1024)
COLUMN = ["notes", "yours", "labels", "about", "files", "threads", "commits"]


# ==== the state, the review and the holders that name it


def project_file(name: str, reviews: Sequence[str] = ()) -> str:
    title, board = PROJECTS[name]
    return sf.project(title, product=PRODUCT, issues=list(board) or None, reviews=list(reviews) or None)


def issue_file(name: str, reviews: Sequence[str] = ()) -> str:
    title, state = ISSUES[name]
    return sf.issue(title, product=PRODUCT, state=state, reviews=list(reviews) or None)


def seeded(isolated) -> pf.State:
    """The state repository with two products, the projects and the issues, none naming a review yet, in place of the
    one the product fixture made."""
    files = {
        f"products/{PRODUCT}.md": sf.product(PRODUCT_TITLE, origin=WIDGETS, labels=["page"]),
        "products/2-gears.md": sf.product("Gears", origin="https://example.test/acme/gears.git"),
    }
    files |= {f"projects/{name}.md": project_file(name) for name in PROJECTS}
    files |= {f"issues/{name}.md": issue_file(name) for name in ISSUES}
    return pf.State(sf.state_path(isolated), [sf.seed(isolated, files, message=SEEDED)])


def name_it(state: pf.State, name: str, issues: Sequence[str] = (), projects: Sequence[str] = ()) -> None:
    """Has the issues and the projects given name the review, by hand in one commit on main."""
    files = {f"issues/{n}.md": issue_file(n, [name]) for n in issues} | {f"projects/{n}.md": project_file(n, [name]) for n in projects}
    if files:
        state.commit(files)


def opened(repo: g.Repo, coduck, note, isolated, *options: str) -> tuple[pf.State, str]:
    """The seeded state and the review of the demo repo's branch, whose clone's remote origin is the product's."""
    state = seeded(isolated)
    g.git(repo.root, "remote", "set-url", "origin", WIDGETS)
    return state, rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, *options)


def rewritten(isolated, name: str, **fields) -> None:
    """Rewrites the review's record with the fields given, a value of None taking a field away."""
    record = rp.kept(isolated, name).review | fields
    g.rewrite_review(rp.store(isolated), name, {key: value for key, value in record.items() if value is not None})


# ==== the hooks


def where(page: Page) -> Locator:
    """Line 1, where the review belongs."""
    return page.locator(cd("review-where"))


def line_2(page: Page) -> Locator:
    """Line 2, where the review lands and who opened it."""
    return rp.facts(page).locator(cd("review-branch"))


def about(page: Page) -> Locator:
    return page.locator(cd("review-about"))


def more(page: Page) -> Locator:
    return where(page).locator(cd("part-more"))


def entry(page: Page, kind: str, name: str) -> Locator:
    return where(page).locator(cd("where-entry", kind=kind, name=name))


def address(server, name: str) -> str:
    """The address of the review's page, its name one segment with its slashes written %2F (rule 477)."""
    return server.url(f"/reviews/{quote(name, safe=':@')}")


# The entries line 1 draws: one folded into "+N" may stay in the page, undrawn.
ENTRIES = "(found) => found.filter((el) => el.getClientRects().length > 0).map((el) => [el.dataset.kind, el.dataset.name, el.dataset.board || ''])"


def expect_entries(page: Page, expected: Sequence[tuple[str, str, str]], timeout: float = 10) -> None:
    """Waits until line 1 shows exactly these entries, each as its kind, its name and the board it shows, in order."""
    last: list = []

    def holds() -> bool:
        nonlocal last
        last = [tuple(found) for found in where(page).locator(cd("where-entry")).evaluate_all(ENTRIES)]
        return last == list(expected)

    try:
        pf.until(holds, timeout=timeout)
    except AssertionError:
        raise AssertionError(f"line 1 shows the entries {last}, not {list(expected)}") from None


def words(locator: Locator) -> str:
    """The words the element shows, its white space joined, the dots between parts left out."""
    return " ".join(locator.inner_text().replace("•", " ").replace("·", " ").split())


def shows(locator: Locator, text: str) -> None:
    """The element shows the text, whole or cut at its end with an ellipsis."""
    shown = words(locator)
    cut = shown.rstrip(".…").rstrip()
    assert shown == text or (shown != cut and text.startswith(cut)), f"it shows {shown!r}, not {text!r}"


ORDER = "(root, hooks) => [...root.querySelectorAll('[data-cd]')].map((el) => el.dataset.cd).filter((hook) => hooks.includes(hook))"


def order(scope: Locator, hooks: Sequence[str]) -> list[str]:
    """The hooks of the list found in the scope, in the order they stand."""
    return scope.evaluate(ORDER, list(hooks))


# ==== measures


# Each chip, button and line of a block whose box leaves the block, or whose content runs past its own width, and the
# block itself where it leaves the window or its parent.
OUTSIDE = """(block, [items, lines]) => {
  const name = (el) => el.dataset.cd || `${el.tagName.toLowerCase()} "${el.textContent.trim().slice(0, 30)}"`;
  const shown = (el) => { const b = el.getBoundingClientRect(); return b.width > 0 && b.height > 0 && getComputedStyle(el).visibility !== "hidden"; };
  const r = block.getBoundingClientRect();
  const found = [];
  if (r.right > document.documentElement.clientWidth + 0.5) found.push(`${name(block)} ends at ${Math.round(r.right)}, past the window`);
  const p = block.parentElement.getBoundingClientRect();
  if (r.left < p.left - 0.5 || r.right > p.right + 0.5) found.push(`${name(block)} spans ${Math.round(r.left)} to ${Math.round(r.right)}, outside its parent`);
  for (const el of block.querySelectorAll(items)) {
    if (!shown(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.left < r.left - 0.5 || b.right > r.right + 0.5) found.push(`${name(el)} spans ${Math.round(b.left)} to ${Math.round(b.right)}, outside ${Math.round(r.left)} to ${Math.round(r.right)}`);
  }
  for (const el of [block, ...block.querySelectorAll(lines)]) {
    if (shown(el) && el.scrollWidth > el.clientWidth + 1) found.push(`${name(el)} runs to ${el.scrollWidth} in ${el.clientWidth}`);
  }
  return found;
}"""
HEAD_ITEMS = "a, button, code, [data-cd=where-entry], [data-cd=review-repo], [data-cd=base-repo], [data-cd=review-author], [data-cd=lands-where], [data-cd=lands-who], [data-cd=branch-relation]"
HEAD_LINES = "[data-cd=review-where], [data-cd=review-branch], [data-cd=lands-where], [data-cd=lands-who]"
ABOUT_ITEMS = "a, button, code, [data-cd=holder], [data-cd=code-here], [data-cd=code-path], [data-cd=about-buttons]"
ABOUT_LINES = "[data-cd=part-of], [data-cd=holder], [data-cd=code-here], [data-cd=about-buttons]"


def expect_inside(block: Locator, items: str, lines: str, what: str, timeout: float = 5) -> None:
    """Waits until no chip, button or line of the block leaves it."""
    last: list[str] = []

    def holds() -> bool:
        nonlocal last
        last = block.evaluate(OUTSIDE, [items, lines])
        return last == []

    try:
        pf.until(holds, timeout=timeout)
    except AssertionError:
        raise AssertionError(f"{what}: " + "; ".join(last)) from None


ONE_ROW = """(root, items) => {
  const boxes = [...root.querySelectorAll(items)].map((el) => el.getBoundingClientRect()).filter((b) => b.width > 0 && b.height > 0);
  return boxes.length > 0 && Math.max(...boxes.map((b) => b.top)) < Math.min(...boxes.map((b) => b.bottom));
}"""
LINE_1_ITEMS = "[data-cd=review-product], [data-cd=where-entry], [data-cd=part-more], [data-cd=where-none]"


def one_row(scope: Locator, items: str) -> bool:
    """Whether every element of the items in the scope that is drawn shares one row."""
    return scope.evaluate(ONE_ROW, items)


def same_row(one: Locator, other: Locator) -> bool:
    a, b = rp.box(one), rp.box(other)
    return a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]


WIDTH_OF = """(el, text) => {
  const probe = document.createElement("span");
  const style = getComputedStyle(el);
  probe.style.cssText = "position:absolute;visibility:hidden;white-space:pre";
  for (const key of ["fontFamily", "fontSize", "fontWeight", "fontStyle", "letterSpacing"]) probe.style[key] = style[key];
  probe.textContent = text;
  document.body.appendChild(probe);
  const width = probe.getBoundingClientRect().width;
  probe.remove();
  return width;
}"""
CUT_AT_END = "(el) => /(\\u2026|\\.\\.\\.)\\s*$/.test(el.textContent) || (getComputedStyle(el).textOverflow === 'ellipsis' && el.scrollWidth > el.clientWidth + 1)"
CUT_AT_START = (
    "(el) => /^\\s*(\\u2026|\\.\\.\\.)/.test(el.textContent) || "
    "(getComputedStyle(el).textOverflow === 'ellipsis' && getComputedStyle(el).direction === 'rtl' && el.scrollWidth > el.clientWidth + 1)"
)


def width_of(locator: Locator, text: str) -> float:
    """The width the text takes in the element's font."""
    return locator.evaluate(WIDTH_OF, text)


def holds_at_least(locator: Locator, text: str, n: int) -> bool:
    """Whether the element is wide enough for the first n characters of its text, an ellipsis counted among them."""
    return rp.box(locator)["width"] >= 0.9 * width_of(locator, text[: n - 1] + "…")


def at_width(page: Page, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 900})


# ==== the cases of the head, as the mockups of round 2 name them


@dataclass
class Head:
    """What the head of a review shows: its name, the entries line 1 shows with how many it folds into +N, and line
    2: the repository as shown with its source and the address its tooltip holds, the branch, the base's repository
    where it differs, the base, the commits, and how a finished review ended; the words the relation line starts with,
    None for no such line, and whether Record this head ends it; the line of no clone; whether it is the long case."""

    name: str
    entries: list[tuple[str, str, str]] = field(default_factory=list)
    more: int = 0
    repo: tuple[str, str, str] = ("acme/widgets", "origin", WIDGETS)
    branch: str = g.BRANCH
    base_repo: str | None = None
    base: str = "main"
    commits: str = "1 commit"
    finished: bool = False
    relation: str | None = None
    record: bool = False
    clone: bool = True
    long: bool = False


# The cases of round 2's mockups, and an open review with no clone beside the finished one of the mockup: the open one
# carries the mark No code here, whose sentence takes a line of its own (rule 4.20), the finished one none.
CASES = ["none", "project", "issue", "project-issue", "two-issues", "many", "boards", "finished", "noclone", "noclone-finished", "norepo", "long", "relation"]


def arranged(case: str, repo: g.Repo, coduck, note, isolated, server, tmp_path) -> Head:
    """The review of one case of round 2's mockups, with its holders and its clone as the case needs them."""
    state = seeded(isolated)
    if case == "norepo":
        g.forget_setting(repo.root, "remote.origin.url")
        name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", PRODUCT)
        name_it(state, name)
        return Head(name, repo=(repo.name, "folder", str(repo.root.resolve())))
    g.git(repo.root, "remote", "set-url", "origin", WIDGETS)
    if case == "long":
        g.add_setting(repo.root, "remote.upstream.url", UPSTREAM)
        g.fetched(repo.root, "upstream/main", g.commit_of(repo.root, "main"))
        name, _ = rp.branch_review(repo, coduck, note, LONG_BRANCH, LONG_TITLE, "-b", "upstream/main")
        rewritten(isolated, name, remote={"url": LONG_REMOTE, "branch": LONG_BRANCH})
        name_it(state, name, issues=[LONG_ISSUE])
        return Head(
            name,
            [("issue", LONG_ISSUE, LONG_PROJECT)],
            repo=("a-very-long-mirror-account/widgets-python-extensions-nightly", "remote", LONG_REMOTE),
            branch=LONG_BRANCH,
            base_repo="upstream-organisation/widgets-python-extensions",
            long=True,
        )
    name = rp.opened(coduck, repo.worktree, note)
    if case == "issue":
        name = g.named_before(rp.store(isolated), name)
    holders = {
        "none": ((), ()),
        "project": ((), (RELEASE,)),
        "issue": ((ALONE,), ()),
        "project-issue": ((ON_BOARD,), (BOARD,)),
        "two-issues": ((ALONE, SECOND), ()),
        "many": ((ON_BOARD, ALONE, SECOND, SHARED), (BOARD, RELEASE, DOCS)),
        "boards": ((SHARED,), ()),
        "finished": ((), (RELEASE,)),
        "noclone": ((), (RELEASE,)),
        "noclone-finished": ((), (RELEASE,)),
        "relation": ((), (RELEASE,)),
    }[case]
    name_it(state, name, *holders)
    shown = {
        "none": [],
        "issue": [("issue", ALONE, "")],
        "project-issue": [("issue", ON_BOARD, BOARD)],
        "two-issues": [("issue", ALONE, ""), ("issue", SECOND, "")],
        "many": [("issue", ON_BOARD, BOARD), ("issue", ALONE, "")],
        "boards": [("issue", SHARED, "")],
    }.get(case, [("project", RELEASE, "")])
    head = Head(name, shown, more=4 if case == "many" else 0)
    if case in ("finished", "noclone-finished"):
        server.post_all(name, "approve").expect_ok()
        server.done(name).expect_ok()
        head.finished = True
    if case in ("noclone", "noclone-finished"):
        rp.move_away(repo, tmp_path)
        head.clone, head.commits = False, "0 commits"
    if case == "noclone":
        head.relation = "No clone of this machine holds the recorded head"
    if case == "relation":
        g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file")
        head.relation, head.record = "The branch here is at", True
    return head


LINE_2 = ["review-repo", "branch", "base-repo", "base", "review-author", "review-commits", "review-finished"]


def expect_lines(page: Page, head: Head) -> None:
    """Rules 4.1, 4.5, 4.9, 4.13 to 4.20: line 1 and line 2 of the case, the relation line and the line of no clone
    under them, and the bar without the id."""
    expect(where(page)).to_be_visible()
    pill = where(page).locator(cd("review-product")).locator(cd("product-pill"))
    expect(pill).to_have_attribute("href", f"/products/{PRODUCT}")
    expect(pill).to_have_attribute("title", f"Product {PRODUCT_TITLE}: opens its page")
    expect_entries(page, head.entries)
    if head.entries:
        assert rp.box(where(page).locator(cd("review-product")))["x"] < rp.box(where(page).locator(cd("where-entry")).first)["x"]
        expect(where(page).locator(cd("where-none"))).to_have_count(0)
    else:
        expect(where(page).locator(cd("where-none"))).to_have_text("in no project and no issue")
    if head.more:
        expect(more(page)).to_have_attribute("data-n", str(head.more))
        expect(more(page)).to_have_text(f"+{head.more}")
    else:
        expect(more(page)).to_have_count(0)

    lands = line_2(page)
    repository = lands.locator(cd("review-repo"))
    shown_repo, source, held = head.repo
    expect(repository).to_have_attribute("data-source", source)
    expect(repository).to_have_attribute("title", re.compile(re.escape(held)))
    shows(repository, shown_repo)
    expect(lands.locator(cd("branch"))).to_have_attribute("title", head.branch)
    shows(lands.locator(cd("branch")), head.branch)
    expect(lands.locator(cd("base"))).to_have_text(head.base)
    if head.base_repo is None:
        expect(lands.locator(cd("base-repo"))).to_have_count(0)
    else:
        shows(lands.locator(cd("base-repo")), head.base_repo)
    author = lands.locator(cd("review-author"))
    expect(author).to_contain_text(AGENT)
    expect(author).to_contain_text("opened this review")
    expect(author.locator('[title="Agent"]')).to_have_count(1)
    expect(author.locator("time")).to_have_count(1)
    expect(lands.locator(cd("review-commits"))).to_have_text(re.compile(rf"^\s*{head.commits}\s*$"))
    if head.finished:
        expect(lands.locator(cd("review-finished"))).to_have_text(re.compile(r"^\s*done\s+\S"))
        expect(rp.state_pill(page)).to_have_attribute("data-state", "done")
    else:
        expect(lands.locator(cd("review-finished"))).to_have_count(0)
    found = order(lands, [*LINE_2, "commits-new"])
    if "commits-new" in found:
        assert found.index("commits-new") == found.index("review-commits") + 1, found
    wanted = [hook for hook in LINE_2 if (hook != "base-repo" or head.base_repo) and (hook != "review-finished" or head.finished)]
    assert [hook for hook in found if hook != "commits-new"] == wanted
    assert order(lands.locator(cd("lands-where")), LINE_2) == wanted[: wanted.index("base") + 1]
    assert order(lands.locator(cd("lands-who")), LINE_2) == wanted[wanted.index("base") + 1 :]
    if not head.long:
        assert words(lands.locator(cd("lands-where"))) == " ".join([shown_repo, head.branch, "into", *([head.base_repo] if head.base_repo else []), head.base])
        finished = r" done \S.*" if head.finished else ""
        assert re.fullmatch(rf"{re.escape(AGENT)} opened this review \S.*? {head.commits}( \d+ new)?{finished}", words(lands.locator(cd("lands-who")))), words(lands.locator(cd("lands-who")))

    relation = page.locator(cd("branch-relation"))
    if head.relation is not None:
        expect(relation).to_contain_text(head.relation)
        expect(lands.locator(cd("branch-relation"))).to_have_count(0)
        assert rp.box(relation)["y"] >= rp.box(lands)["y"] + rp.box(lands)["height"] - 1
        last = relation.evaluate("(el) => el.lastElementChild && el.lastElementChild.dataset.cd")
        assert (last == "record-head") == head.record, f"the relation line ends with {last}"
        expect(relation.locator(cd("record-head"))).to_have_count(1 if head.record else 0)
    else:
        expect(relation).to_have_count(0)
    missing = rp.facts(page).locator(cd("clone-missing"))
    if head.clone:
        expect(missing).to_have_count(0)
    else:
        expect(missing).to_contain_text("No clone of this machine holds the branch")
        assert rp.box(missing)["y"] >= rp.box(lands)["y"] + rp.box(lands)["height"] - 1
    expect(rp.head(page).locator(cd("num"))).to_have_count(0)


@pytest.mark.parametrize("case", CASES)
def test_the_head_is_two_lines_and_nothing_leaves_its_block(case, repo, coduck, note, isolated, server, tmp_path, tab):
    """Rules 4.1 to 4.21 and 4.30 in each case of round 2's mockups: line 1 with the product and the entries, line 2
    with Where and Who, the lines under them; at 1440, 1280 and 1024 wide line 1 stays one row, no chip, button or line
    of the head or of About leaves its block, and at 1440 and 1280 line 2 is one row but in the long case."""
    head = arranged(case, repo, coduck, note, isolated, server, tmp_path)
    at_width(tab, WIDTHS[0])

    tab.goto(address(server, head.name))

    expect_lines(tab, head)
    for width in WIDTHS:
        at_width(tab, width)
        expect_inside(rp.facts(tab), HEAD_ITEMS, HEAD_LINES, f"the head of {case} at {width}")
        expect_inside(about(tab), ABOUT_ITEMS, ABOUT_LINES, f"About of {case} at {width}")
        assert one_row(where(tab), LINE_1_ITEMS), f"line 1 of {case} wraps at {width}"
        if width != 1024 and not head.long:
            assert same_row(line_2(tab).locator(cd("review-repo")), line_2(tab).locator(cd("review-author"))), f"line 2 of {case} is not one row at {width}"


# ==== the bar


def test_the_review_bar_shows_no_id_for_any_kind_of_review(repo, coduck, note, isolated, server, tab):
    """Rule 4.2: the bar's first line holds no id after the title, for a review named by its branch, one named before
    1.5.0 by an id and words, and one made before 1.0.0; the title's tooltip holds it whole."""
    _, by_branch = opened(repo, coduck, note, isolated)
    before, _ = rp.branch_review(repo, coduck, note, "second", "Name the second review")
    before = g.named_before(rp.store(isolated), before)
    oldest, _ = rp.branch_review(repo, coduck, note, "third", "Name the third review")
    oldest = g.named_before(rp.store(isolated), oldest)
    rewritten(isolated, oldest, formerly="example-tool/4")

    for name, title in ((by_branch, g.TITLE), (before, "Name the second review"), (oldest, "Name the third review")):
        tab.goto(address(server, name))

        expect(rp.head(tab).locator(cd("top-title"))).to_have_text(title)
        expect(rp.head(tab).locator(cd("top-title"))).to_have_attribute("title", title)
        expect(where(tab)).to_be_visible()
        expect(rp.head(tab).locator(cd("num"))).to_have_count(0)


def test_the_bar_that_stays_shows_neither_line(repo, coduck, note, isolated, server, tab):
    """Rule 4.3: the bar that stays while the body scrolls is the review bar alone; line 1 and line 2 scroll away with
    the body."""
    seeded(isolated)
    g.git(repo.root, "remote", "set-url", "origin", WIDGETS)
    long = g.DESCRIPTION + "".join(f"\nParagraph {n} of a description long enough to scroll the page.\n" for n in range(1, 81))
    name = rp.opened(coduck, repo.worktree, note, long)
    tab.goto(address(server, name))
    expect(where(tab)).to_be_in_viewport()
    expect(line_2(tab)).to_be_in_viewport()
    expect(rp.head(tab).locator(f"{cd('review-where')}, {cd('review-branch')}")).to_have_count(0)
    at = rp.box(line_2(tab))["y"]

    tab.mouse.move(500, 700)
    tab.mouse.wheel(0, 2000)

    pf.until(lambda: rp.box(line_2(tab))["y"] < at - 300, what="line 2 scrolling away with the body")
    expect(rp.head(tab).locator(cd("top-title"))).to_be_in_viewport()
    expect(where(tab)).not_to_be_in_viewport()


def test_the_facts_hold_no_counts_no_name_and_no_change(repo, coduck, note, isolated, server, tab):
    """Rule 4.4: the files count, the open threads count, the drafts count, the name line, the product's Change and
    question mark and the branch line's Change base and question mark are gone from the facts."""
    _, name = opened(repo, coduck, note, isolated)
    server.new_thread(name, path="doc.md", side="new", lines=(21, 21), commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("doc.md", "new", (22, 22), g.head(repo.worktree)), body="A draft.")

    tab.goto(address(server, name))

    expect(where(tab)).to_be_visible()
    facts = rp.facts(tab)
    for hook in ("review-name", "name-copy", "product-change", "change-base", "help"):
        expect(facts.locator(cd(hook))).to_have_count(0)
    for gone in ("files changed", "file changed", "open thread", "draft"):
        expect(facts).not_to_contain_text(re.compile(gone, re.IGNORECASE))


# ==== line 1


def test_the_product_opens_its_page_and_stands_nowhere_else(repo, coduck, note, isolated, server, tab):
    """Rules 4.5 and 4.6: the product is the first chip of line 1, a link to its page, and stands nowhere else on the
    page; a product that is gone reads a muted "under no product" in its place, which is no link."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, projects=[RELEASE])
    tab.goto(address(server, name))
    pill = where(tab).locator(cd("product-pill"))
    expect(pill).to_have_attribute("title", f"Product {PRODUCT_TITLE}: opens its page")
    expect_entries(tab, [("project", RELEASE, "")])
    expect(tab.locator(f'#app a[href="/products/{PRODUCT}"]')).to_have_count(1)
    expect(about(tab)).not_to_contain_text(PRODUCT_TITLE)

    state.commit({f"products/{PRODUCT}.md": None})

    product = where(tab).locator(cd("review-product"))
    expect(product).to_have_text("under no product")
    expect(product.locator("a")).to_have_count(0)
    assert product.evaluate("(el) => !el.closest('a')")
    expect(tab.locator(cd("product-pill"))).to_have_count(0)


def test_line_1_shows_issues_first_and_a_board_once(repo, coduck, note, isolated, server, tab):
    """Rule 4.7: each issue that names the review is an entry, as "Project › Issue" where it stands on exactly one
    board, issues first in the order Part of lists them, then each project that names the review directly, unless an
    issue's entry shows it as its board."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, issues=[ALONE], projects=[RELEASE])
    tab.goto(address(server, name))

    expect_entries(tab, [("issue", ALONE, ""), ("project", RELEASE, "")])

    name_it(state, name, issues=[ON_BOARD], projects=[BOARD])

    expect_entries(tab, [("issue", ON_BOARD, BOARD), ("issue", ALONE, "")])
    expect(more(tab)).to_have_attribute("data-n", "1")
    expect(more(tab)).to_have_attribute("title", re.compile(r"Release plans|3-release-plans"))
    board = entry(tab, "issue", ON_BOARD)
    expect(board.locator(cd("project-ref", name=BOARD))).to_have_count(1)
    expect(board.locator(cd("issue-ref", name=ON_BOARD))).to_have_count(1)
    expect(board.locator(cd("where-sep"))).to_have_text("›")
    assert rp.box(board.locator(cd("project-ref")))["x"] < rp.box(board.locator(cd("issue-ref")))["x"]
    expect(where(tab).locator(cd("project-ref", name=BOARD))).to_have_count(1)


def test_plus_n_names_what_it_hides_and_shows_part_of(repo, coduck, note, isolated, server, tab):
    """Rules 4.8 and 8.10: the first two entries show, then "+N" for the rest, a button whose tooltip names the hidden
    entries; from Files changed a click shows Overview, as o does, scrolls the column to About's Part of and puts the
    focus on its heading."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, issues=[ON_BOARD, ALONE, SECOND, SHARED], projects=[BOARD, RELEASE, DOCS])
    rp.files_tab(tab, server, name)
    expect_entries(tab, [("issue", ON_BOARD, BOARD), ("issue", ALONE, "")])
    plus = more(tab)
    expect(plus).to_have_attribute("data-n", "4")
    told = plus.get_attribute("title") or ""
    for title, hidden in (("Keep the ids", "issue 13"), ("Share the gears", "issue 14"), ("Release plans", RELEASE), ("Docs sweep", DOCS)):
        assert title in told or hidden in told.lower(), f"the tooltip {told!r} does not name {title}"

    plus.click()

    expect(rp.tab_button(tab, "overview")).to_have_class(re.compile(rp.ON))
    heading = about(tab).locator(cd("part-of-head"))
    expect(heading).to_be_focused()
    expect(heading).to_have_attribute("tabindex", "-1")
    expect(heading).to_be_in_viewport()


def test_with_no_entry_line_1_says_so_in_muted_italics(repo, coduck, note, isolated, server, tab):
    """Rules 4.9 and 8.5: with no entry, line 1 reads the product, then "in no project and no issue" in muted italics,
    plain text and no link."""
    _, name = opened(repo, coduck, note, isolated)

    tab.goto(address(server, name))

    none = where(tab).locator(cd("where-none"))
    expect(none).to_have_text("in no project and no issue")
    assert none.evaluate("(el) => getComputedStyle(el).fontStyle") == "italic"
    assert none.evaluate("(el) => !el.closest('a, button') && !el.querySelector('a, button')")
    expect(where(tab).locator(cd("where-entry"))).to_have_count(0)
    expect(more(tab)).to_have_count(0)


def test_an_issue_on_several_boards_shows_alone_and_names_its_boards(repo, coduck, note, isolated, server, tab):
    """Rule 4.10: an issue on several boards is an entry of its own, its chip's tooltip "Issue N: TITLE. On the boards
    of A and B", and About shows the boards as projects through it, without a cross."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, issues=[SHARED])
    tab.goto(address(server, name))

    expect_entries(tab, [("issue", SHARED, "")])
    chip = entry(tab, "issue", SHARED).locator(cd("issue-ref"))
    board, gears = r"(The widget board|1-the-widget-board)", r"(The gear board|2-the-gear-board)"
    expect(chip).to_have_attribute("title", re.compile(rf"^Issue 14: Share the gears\. On the boards of {board} and {gears}$"))
    for project in (BOARD, GEARS):
        through = about(tab).locator(cd("holder", kind="project", name=project))
        expect(through).to_have_attribute("data-through", SHARED)
        expect(through).to_contain_text("through 14")
        expect(through.locator(cd("unhold"))).to_have_count(0)


def with_part_of(page: Page, name: str, issues: Sequence[str]) -> None:
    """Answers every read of the review's view with the issues given added to its Part of, as when the view and the
    rows of issues the page read last disagree: the server lists only issues it can read."""

    def handle(route) -> None:
        if route.request.method == "GET" and unquote(urlsplit(route.request.url).path) == f"/api/reviews/{name}":
            answer = route.fetch()
            view = answer.json()
            view["partOf"]["issues"] = [*view["partOf"]["issues"], *issues]
            route.fulfill(response=answer, json=view)
        else:
            route.fallback()

    page.route("**/*", handle)


def test_a_closed_issue_is_an_entry_and_one_that_cannot_be_read_is_none(repo, coduck, note, isolated, server, tab):
    """Rule 4.11, as the coordinator ruled it: a name in Part of that leads nowhere and an issue CoDuck cannot read are
    no entries of line 1, and a closed issue is an entry, drawn closed. The server's Part of lists neither of the two,
    so they reach the page only when the view and the rows of issues it read last disagree; Part of in About shows
    what it shows today."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, issues=[CLOSED])
    state.commit({f"issues/{NO_STATE}.md": f"{F}\nproduct: {PRODUCT}\n{F}\n# An issue without a state\n"})
    with_part_of(tab, name, [NO_STATE, "99-never-written"])

    tab.goto(address(server, name))

    expect_entries(tab, [("issue", CLOSED, "")])
    expect(entry(tab, "issue", CLOSED).locator(cd("issue-ref"))).to_have_attribute("data-why", "closed")
    for nowhere in (NO_STATE, "99-never-written"):
        expect(where(tab).locator(cd("issue-ref", name=nowhere))).to_have_count(0)


def expect_chip_keeps_id_and_dot(chip: Locator, issue: str) -> None:
    """Rule 4.12: an issue chip keeps its id and its dot, whatever its title gives way to."""
    expect(chip.locator("code")).to_have_text(issue.split("-", 1)[0])
    expect(chip.locator("code")).to_be_visible()
    expect(chip.locator(f'[title="{ISSUES[issue][1]}"]')).to_be_visible()


def test_line_1_cuts_titles_and_folds_but_never_wraps(repo, coduck, note, isolated, server, tab):
    """Rule 4.12: line 1 never wraps; an issue title cuts with an ellipsis to 34 characters at most at any width, and
    down to 18 as room runs out, a project title down to 12, then the second entry folds into "+N"; every chip keeps
    its id and dot, and its tooltip holds its title whole."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, issues=[ON_BOARD, LONG_ISSUE])
    long_issue, long_project = ISSUES[LONG_ISSUE][0], PROJECTS[LONG_PROJECT][0]
    tab.goto(address(server, name))
    expect_entries(tab, [("issue", ON_BOARD, BOARD), ("issue", LONG_ISSUE, LONG_PROJECT)])
    chip = entry(tab, "issue", LONG_ISSUE).locator(cd("issue-ref"))
    title = chip.locator(cd("chip-title"))

    for width in WIDTHS:
        at_width(tab, width)
        expect_inside(rp.facts(tab), HEAD_ITEMS, HEAD_LINES, f"the head at {width}")
        assert one_row(where(tab), LINE_1_ITEMS), f"line 1 wraps at {width}"
        expect(chip).to_have_attribute("title", re.compile(re.escape(long_issue)))
        expect_chip_keeps_id_and_dot(chip, LONG_ISSUE)
        assert title.evaluate(CUT_AT_END), f"the long issue title is not cut at {width}"
        assert rp.box(title)["width"] <= width_of(title, long_issue[:34] + "…") + 2, f"the issue title shows more than 34 characters at {width}"
        assert holds_at_least(title, long_issue, 18), f"the issue title shows fewer than 18 characters at {width}"
        project = entry(tab, "issue", LONG_ISSUE).locator(cd("project-ref")).locator(cd("chip-title"))
        assert holds_at_least(project, long_project, 12), f"the project title shows fewer than 12 characters at {width}"

    at_width(tab, 600)

    expect_entries(tab, [("issue", ON_BOARD, BOARD)])
    expect(more(tab)).to_have_attribute("data-n", "1")
    assert one_row(where(tab), LINE_1_ITEMS), "line 1 wraps at 600"
    expect_inside(where(tab), "a, button, code, [data-cd=where-entry]", HEAD_LINES, "line 1 at 600")
    expect_chip_keeps_id_and_dot(entry(tab, "issue", ON_BOARD).locator(cd("issue-ref")), ON_BOARD)


# ==== line 2


FORMS = {
    "https": ({"remote": {"url": "https://example.test/acme/widgets.git", "branch": g.BRANCH}}, "remote", "acme/widgets", "https://example.test/acme/widgets.git"),
    "an ssh host alias": ({"remote": {"url": "git@example.test-alias:acme/widgets.git", "branch": g.BRANCH}}, "remote", "acme/widgets", "git@example.test-alias:acme/widgets.git"),
    "ssh with a port": ({"remote": {"url": "ssh://git@example.test:2222/acme/widgets", "branch": g.BRANCH}}, "remote", "acme/widgets", "ssh://git@example.test:2222/acme/widgets"),
    "a deeper path": ({"remote": {"url": "https://example.test/group/team/widgets.git", "branch": g.BRANCH}}, "remote", "team/widgets", "https://example.test/group/team/widgets.git"),
    "a token in the clone's remote": ({"origin": None, "found": None}, "clone-origin", "acme/widgets", "https://example.test/acme/widgets.git"),
    "nothing recorded and no clone": ({"origin": None, "found": None}, "none", "no repository recorded", None),
}


@pytest.mark.parametrize("form", list(FORMS))
def test_the_repository_shows_as_owner_and_name(form, repo, coduck, note, isolated, server, tab, tmp_path):
    """Rules 4.14 and 4.15: the repository shows as the last two segments of its path, whatever the host, its tooltip
    the address without credentials; with nothing recorded and no clone, a muted "no repository recorded"."""
    fields, source, shown, held = FORMS[form]
    _, name = opened(repo, coduck, note, isolated)
    rewritten(isolated, name, **fields)
    if form == "a token in the clone's remote":
        g.git(repo.root, "remote", "set-url", "origin", "https://robot:s3cret@example.test/acme/widgets.git")
    if form == "nothing recorded and no clone":
        rp.move_away(repo, tmp_path)

    tab.goto(address(server, name))

    repository = line_2(tab).locator(cd("review-repo"))
    expect(repository).to_have_attribute("data-source", source)
    expect(repository).to_have_text(shown)
    if held is not None:
        expect(repository).to_have_attribute("title", re.compile(re.escape(held)))
    expect(repository).not_to_have_attribute("title", re.compile("s3cret"))
    expect(line_2(tab)).not_to_contain_text("s3cret")


BASES = {
    "a local branch": (("-b", "main"), None, None),
    "a remote of the branch's repository": (("-b", "origin/main"), None, "main of acme/widgets, read here as origin/main"),
    "the branch's repository written another way": (("-b", "origin/main"), "git@example.test:acme/widgets.git", "main of acme/widgets, read here as origin/main"),
    "another repository": (("-b", "upstream/main"), None, "main of acme/widgets-upstream, read here as upstream/main"),
}


@pytest.mark.parametrize("base", list(BASES))
def test_the_base_shows_by_its_branch_and_its_repository_only_where_it_differs(base, repo, coduck, note, isolated, server, tab):
    """Rule 4.16: the base shows by the record's branch name, never by a remote's name; the base's repository stands
    before it only where it is another repository than the branch's, as issues.origin_key compares them; the base's
    tooltip names it as the clone reads it."""
    options, origin, title = BASES[base]
    main = g.commit_of(repo.root, "main")
    g.git(repo.root, "remote", "set-url", "origin", WIDGETS)
    g.fetched(repo.root, "origin/main", main)
    g.add_setting(repo.root, "remote.upstream.url", OTHER_BASE)
    g.fetched(repo.root, "upstream/main", main)
    seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, *options)
    if origin is not None:
        rewritten(isolated, name, origin=origin, found=None)

    tab.goto(address(server, name))

    shown = line_2(tab).locator(cd("lands-where")).locator(cd("base"))
    expect(shown).to_have_text("main")
    assert order(line_2(tab).locator(cd("lands-where")), ["review-repo", "branch", "base-repo", "base"]) == ["review-repo", "branch", *(["base-repo"] if base == "another repository" else []), "base"]
    if title is not None:
        expect(shown).to_have_attribute("title", title)
    if base == "another repository":
        expect(line_2(tab).locator(cd("base-repo"))).to_have_text("acme/widgets-upstream")
        expect(line_2(tab).locator(cd("base-repo"))).to_have_attribute("title", re.compile(re.escape(OTHER_BASE)))
    else:
        expect(line_2(tab).locator(cd("base-repo"))).to_have_count(0)


def test_a_long_head_gives_way_in_the_order_of_the_rules(repo, coduck, note, isolated, server, tmp_path, tab):
    """Rules 4.17 and 4.21: at 1024 the long case moves Who to a line of its own with no leading dot; the branch cuts
    at its end down to 10 characters, the repositories down to 14, with their full words in their tooltips; the long
    title cuts in the bar and stands whole in the description's heading."""
    head = arranged("long", repo, coduck, note, isolated, server, tmp_path)
    at_width(tab, 1024)

    tab.goto(address(server, head.name))

    lands = line_2(tab)
    expect(lands.locator(cd("review-repo"))).to_be_visible()
    expect_inside(rp.facts(tab), HEAD_ITEMS, HEAD_LINES, "the long head at 1024")
    author = lands.locator(cd("review-author"))
    assert not same_row(lands.locator(cd("review-repo")), author), "Who stands on the line of Where at 1024"
    leading = lands.locator(cd("lands-who")).evaluate(
        "(who, author) => [...who.querySelectorAll('*')].filter((el) => !author.contains(el) && !el.contains(author)).map((el) => el.getBoundingClientRect())"
        ".filter((b) => b.width > 0 && b.height > 0 && b.right <= author.getBoundingClientRect().left + 0.5).length",
        author.element_handle(),
    )
    assert leading == 0, "Who on a line of its own starts with something before the author"
    for hook, full, least in (("branch", LONG_BRANCH, 10), ("review-repo", "a-very-long-mirror-account/widgets-python-extensions-nightly", 14), ("base-repo", "upstream-organisation/widgets-python-extensions", 14)):
        part = lands.locator(cd(hook))
        expect(part).to_have_attribute("title", re.compile(re.escape(full)))
        if part.evaluate(CUT_AT_END):
            assert holds_at_least(part, full, least), f"{hook} shows fewer than {least} characters"
    title = rp.head(tab).locator(cd("top-title"))
    expect(title).to_have_attribute("title", LONG_TITLE)
    assert title.evaluate(CUT_AT_END), "the long title is not cut in the bar"
    expect(tab.locator(".desc-card h1")).to_have_text(LONG_TITLE)


# ==== About this review


def column(page: Page) -> list[str]:
    return page.locator("[data-sec]").evaluate_all("(found) => found.map((el) => el.dataset.sec)")


HEADING_STYLE = "(el) => { const s = getComputedStyle(el); return [el.tagName, s.fontSize, s.fontWeight, s.textTransform]; }"


def test_about_stands_unfolded_in_the_place_of_part_of(repo, coduck, note, isolated, server, tab):
    """Rules 4.22 to 4.24 and 8.7: About this review is a section of Overview's column after Labels, never folded, its
    heading in the column's heading style, holding Part of, then Code here, then the row of buttons."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, projects=[RELEASE])

    tab.goto(address(server, name))

    expect(about(tab).locator(cd("holder", kind="project", name=RELEASE))).to_be_visible()
    pf.until(lambda: column(tab) == COLUMN, what=f"the column in the order {COLUMN}")
    assert about(tab).evaluate("(el) => el.tagName") == "SECTION"
    expect(about(tab)).to_have_attribute("data-sec", "about")
    heading = about(tab).get_by_role("heading", name="About this review", exact=True)
    expect(heading).to_have_count(1)
    files = tab.locator('[data-sec="files"]').get_by_role("heading").first
    assert heading.evaluate(HEADING_STYLE) == files.evaluate(HEADING_STYLE)
    expect(about(tab).locator("details, summary")).to_have_count(0)
    expect(heading.locator("button")).to_have_count(0)
    parts = [about(tab).locator(cd(hook)) for hook in ("part-of", "code-here", "about-buttons")]
    tops = [rp.box(part)["y"] for part in parts]
    assert tops == sorted(tops) and len(set(tops)) == 3, tops
    for part in parts:
        expect(part).to_be_visible()


def test_part_of_lists_everything_that_names_the_review(repo, coduck, note, isolated, server, tab):
    """Rule 4.25: Part of lists every issue and project that names the review, the two the head shows among them,
    each with its cross, and the projects through an issue, which have none; a cross takes one away."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, issues=[ON_BOARD, ALONE, SECOND, SHARED], projects=[BOARD, RELEASE, DOCS])
    tab.goto(address(server, name))
    expect_entries(tab, [("issue", ON_BOARD, BOARD), ("issue", ALONE, "")])
    part = about(tab).locator(cd("part-of"))

    for kind, held in (("issue", ON_BOARD), ("issue", ALONE), ("issue", SECOND), ("issue", SHARED), ("project", BOARD), ("project", RELEASE), ("project", DOCS)):
        expect(part.locator(cd("holder", kind=kind, name=held)).locator(cd("unhold", kind=kind, name=held))).to_have_count(1)
    through = part.locator(cd("holder", kind="project", name=GEARS))
    expect(through).to_have_attribute("data-through", SHARED)
    expect(through.locator(cd("unhold"))).to_have_count(0)

    part.locator(cd("holder", kind="issue", name=ON_BOARD)).locator(cd("unhold")).click()

    rp.pumped(tab, lambda: name not in pf.file_at(state, f"issues/{ON_BOARD}.md"), what="the issue no longer naming the review")
    expect_entries(tab, [("issue", ALONE, ""), ("issue", SECOND, "")])
    expect(more(tab)).to_have_attribute("data-n", "4")


def test_a_chip_of_about_never_leaves_its_block(repo, coduck, note, isolated, server, tab):
    """Rules 4.26 and 4.30: at 1024 a chip of About cuts its title with an ellipsis and keeps its id and dot, its cross
    stands inside its border at its right, and a "through N" stands inside too, before its end."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, issues=[LONG_ISSUE, SHARED])
    at_width(tab, 1024)
    tab.goto(address(server, name))
    issue = about(tab).locator(cd("holder", kind="issue", name=LONG_ISSUE))
    expect(issue).to_be_visible()

    expect_inside(about(tab), ABOUT_ITEMS, ABOUT_LINES, "About at 1024")
    chip, cross = issue.locator(cd("issue-ref")), issue.locator(cd("unhold"))
    assert chip.locator(cd("chip-title")).evaluate(CUT_AT_END), "the long title is not cut in About"
    expect_chip_keeps_id_and_dot(chip, LONG_ISSUE)
    held, x = rp.box(issue), rp.box(cross)
    assert held["x"] <= x["x"] and x["x"] + x["width"] <= held["x"] + held["width"] + 0.5, "the cross stands outside the chip"
    assert x["x"] >= rp.box(chip)["x"] + rp.box(chip)["width"] - 0.5, "the cross stands before the chip's title"
    through = about(tab).locator(cd("holder", kind="project", name=LONG_PROJECT))
    expect(through).to_contain_text("through 16")
    words_box = through.get_by_text(re.compile(r"through\s+16")).last
    inside, b = rp.box(through), rp.box(words_box)
    assert inside["x"] <= b["x"] and b["x"] + b["width"] <= inside["x"] + inside["width"] + 0.5, "through 16 stands outside its chip"


def test_code_here_shows_the_end_of_the_clones_path(repo, coduck, note, isolated, server, tab, tmp_path):
    """Rule 4.27: Code here shows the clone's path, cut at its start with an ellipsis so that its end shows, its tooltip
    the path whole; with no clone it reads "No clone of this machine"."""
    _, name = opened(repo, coduck, note, isolated)
    path = server.review(name)["clone"]["path"]
    at_width(tab, 1024)
    tab.goto(address(server, name))

    here = about(tab).locator(cd("code-here"))
    expect(here).to_contain_text("Code here")
    shown = here.locator(cd("code-path"))
    expect(shown).to_have_attribute("title", path)
    expect_inside(about(tab), ABOUT_ITEMS, ABOUT_LINES, "About at 1024")
    assert shown.evaluate(CUT_AT_START), "the path is not cut at its start"
    assert shown.evaluate("(el) => el.textContent.replace(/[\\u200e\\u200f]/g, '').trim().endsWith('/.git')")

    rp.move_away(repo, tmp_path)
    tab.reload()

    expect(about(tab).locator(cd("code-here"))).to_contain_text("No clone of this machine")
    expect(about(tab).locator(cd("code-path"))).to_have_count(0)
    expect(about(tab).locator(cd("change-base"))).to_have_count(0)


def test_the_buttons_of_a_review_named_by_its_branch(repo, coduck, note, isolated, server, tab):
    """Rule 4.28 on a review named by its product and branch: Change base and Copy name with its question mark, which
    says the name never changes and that the review keeps its product, and no Change the product; Copy name copies
    the full name and toasts it, its tooltip holding the name."""
    _, name = opened(repo, coduck, note, isolated)
    tab.context.grant_permissions(["clipboard-read", "clipboard-write"])
    tab.goto(address(server, name))
    buttons = about(tab).locator(cd("about-buttons"))
    expect(buttons.locator(cd("change-base"))).to_be_visible()
    expect(buttons.locator(cd("about-product"))).to_have_count(0)
    expect(about(tab).locator(cd("product-change"))).to_have_count(0)
    copy = buttons.locator(cd("about-name")).locator(cd("name-copy"))
    expect(copy).to_have_text("Copy name")
    expect(copy).to_have_attribute("title", re.compile(re.escape(name)))

    copy.click()

    rp.copied(tab, name)
    expect(pf.toast(tab)).to_contain_text(f"Copied {name}")
    told = rp.help_of(tab, buttons.locator(cd("about-name")))
    expect(told).to_contain_text("never changes")
    expect(told).to_contain_text(re.compile(r"keeps\b.*\bproduct|product, which it keeps"))
    expect(told).not_to_contain_text("Made from")


def test_the_buttons_of_a_review_named_before_1_5_0(repo, coduck, note, isolated, server, tab):
    """Rule 4.28 and the rulings, point 8, on a review named before 1.5.0 and made before 1.0.0: Change the product is
    offered, its question mark saying how the product was found without naming the clone, and Copy name's question
    mark adds where the review was made from."""
    _, name = opened(repo, coduck, note, isolated)
    name = g.named_before(rp.store(isolated), name)
    rewritten(isolated, name, formerly="example-tool/4")

    tab.goto(address(server, name))

    product = about(tab).locator(cd("about-buttons")).locator(cd("about-product"))
    expect(product.locator(cd("product-change"))).to_have_text(re.compile(r"^\s*Change the product\s*$"))
    found = rp.help_of(tab, product)
    expect(found).to_contain_text("Found when the review was opened from a remote of its clone")
    expect(found).to_contain_text(WIDGETS)
    expect(found).not_to_contain_text("reads its code in")
    tab.keyboard.press("Escape")
    told = rp.help_of(tab, about(tab).locator(cd("about-name")))
    expect(told).to_contain_text("never changes")
    expect(told).to_contain_text("Made from the review example-tool/4")


def test_about_on_a_finished_review_has_no_change_base_and_still_writes(repo, coduck, note, isolated, server, tab):
    """Rule 4.29: a finished review's About shows the same but Change base, and its crosses and Adds still work, since
    they write other files."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, projects=[RELEASE])
    server.post_all(name, "approve").expect_ok()
    server.done(name).expect_ok()
    tab.goto(address(server, name))
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "done")
    expect(about(tab).locator(cd("about-name")).locator(cd("name-copy"))).to_be_visible()
    expect(about(tab).locator(cd("change-base"))).to_have_count(0)

    about(tab).locator(cd("holder", kind="project", name=RELEASE)).locator(cd("unhold")).click()

    rp.pumped(tab, lambda: name not in pf.file_at(state, f"projects/{RELEASE}.md"), what="the project no longer naming the review")

    about(tab).locator(cd("hold-project")).click()
    rp.pick(tab, "project", DOCS)

    rp.pumped(tab, lambda: name in pf.file_at(state, f"projects/{DOCS}.md"), what="the project naming the review")
    expect_entries(tab, [("project", DOCS, "")])


def test_the_column_is_about_290_px_at_1024_and_330_from_1280(repo, coduck, note, isolated, server, tab):
    """Rule 4.30: the column of About is about 290 px wide at 1024 and 330 px at 1280 and up."""
    _, name = opened(repo, coduck, note, isolated)
    tab.goto(address(server, name))
    expect(about(tab)).to_be_visible()

    for width, wide in ((1024, 290), (1280, 330), (1440, 330)):
        at_width(tab, width)
        pf.until(lambda wide=wide: abs(rp.box(about(tab))["width"] - wide) <= 25, timeout=5, what=f"About about {wide} px wide at {width}")


# ==== what a screen reader is told


def test_a_screen_reader_reads_line_1_as_a_list(repo, coduck, note, isolated, server, tab):
    """Rule 8.5: line 1 is a list labelled "Where the review belongs", each entry a list item; the "›" is hidden from
    screen readers, and the issue of a "Project › Issue" entry adds ", on the board of PROJECT" to its name; "+N" is a
    button named "N more: show all it is part of", which moves the focus to Part of's heading."""
    state, name = opened(repo, coduck, note, isolated)
    name_it(state, name, issues=[ON_BOARD, ALONE, SECOND], projects=[BOARD])
    tab.goto(address(server, name))
    expect_entries(tab, [("issue", ON_BOARD, BOARD), ("issue", ALONE, "")])

    listed = tab.get_by_role("list", name="Where the review belongs", exact=True)
    expect(listed).to_have_count(1)
    expect(listed).to_have_attribute("data-cd", "review-where")
    for item in where(tab).locator(cd("where-entry")).all():
        expect(item).to_have_role("listitem")
    sep = entry(tab, "issue", ON_BOARD).locator(cd("where-sep"))
    assert sep.evaluate("(el) => !!el.closest('[aria-hidden=true]')"), "the › is read out"
    issue = entry(tab, "issue", ON_BOARD).locator(cd("issue-ref"))
    expect(issue).to_have_accessible_name(re.compile(r", on the board of (The widget board|1-the-widget-board)$"))
    plus = more(tab)
    expect(plus).to_have_role("button")
    expect(plus).to_have_accessible_name("1 more: show all it is part of")

    plus.focus()
    tab.keyboard.press("Enter")

    expect(about(tab).locator(cd("part-of-head"))).to_be_focused()


def test_line_2_is_plain_text_but_the_commits_button(repo, coduck, note, isolated, server, tab):
    """Rule 8.6: line 2 holds no link and no control but the commits button; the repositories and the branch carry
    their full words in a title."""
    head = arranged("long", repo, coduck, note, isolated, server, None)
    tab.goto(address(server, head.name))
    lands = line_2(tab)
    expect(lands.locator(cd("review-repo"))).to_be_visible()

    expect(lands.locator("a")).to_have_count(0)
    controls = lands.locator("button, [role=button], [role=link], [tabindex]:not([tabindex='-1'])")
    pf.expect_attrs(controls, "data-cd", ["review-commits"])
    expect(lands.locator(cd("branch"))).to_have_attribute("title", LONG_BRANCH)
    expect(lands.locator(cd("review-repo"))).to_have_attribute("title", re.compile(re.escape(LONG_REMOTE)))
    expect(lands.locator(cd("base-repo"))).to_have_attribute("title", re.compile(re.escape(UPSTREAM)))


def test_about_is_a_section_and_copy_name_is_read_out(repo, coduck, note, isolated, server, tab):
    """Rule 8.7: About is a section with its heading, and Copy name's toast is read out by the toast's live region."""
    _, name = opened(repo, coduck, note, isolated)
    tab.context.grant_permissions(["clipboard-read", "clipboard-write"])
    tab.goto(address(server, name))
    expect(about(tab).get_by_role("heading", name="About this review", exact=True)).to_have_count(1)
    assert about(tab).evaluate("(el) => el.tagName") == "SECTION"

    about(tab).locator(cd("name-copy")).click()

    told = pf.toast(tab)
    expect(told).to_contain_text(f"Copied {name}")
    expect(told).to_have_attribute("role", "status")
    expect(told).to_have_attribute("aria-live", "polite")
