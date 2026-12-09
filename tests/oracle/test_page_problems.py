"""Problems: what CoDuck could not use as written in the state repository, grouped by the server's groups with a chip
to each group, each problem linked to the thing it belongs to, the loops of children and blocked-by listed apart,
the lines as `coduck state problems` prints them, the words when nothing is wrong, and from 1.2.0 the reviews this
version cannot read; through the page's data-cd hooks."""

import re

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewcases as rc
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd
from statecases import F

# What the example state's problems become with three more files: one of each group but unreadable and repository.
MORE = {
    "issues/41-a-strange-state.md": sf.issue("A strange state", state="active"),
    "issues/42-a-gap-in-the-header.md": f"{F}\nproduct: 1-coduck\n\nstate: todo\n{F}\n# A gap in the header\n",
    "issues/notes.md": "# Notes\n\nNot an issue.\n",
}
TITLES = {
    "unreadable": "Files that are no text",
    "header": "A header CoDuck cannot read",
    "field": "A field CoDuck cannot use",
    "state": "A state CoDuck does not know",
    "product": "A product that is not found",
    "reference": "A name that leads nowhere",
    "stray": "Files that are no product, project or issue",
    "repository": "A folder that is no folder",
}
# The groups of the example state with MORE, in the order of the server's groups, each with its problems by path.
GROUPS = [
    ("header", ["issues/42-a-gap-in-the-header.md"]),
    ("field", ["issues/i1-no-state.md", "projects/6-no-state.md"]),
    ("state", ["issues/41-a-strange-state.md"]),
    ("product", ["issues/6-an-issue-of-a-product-that-is-gone.md"]),
    ("reference", ["issues/12-fold-the-feed-sections.md"]),
    ("stray", ["issues/notes.md"]),
]
# The thing each problem of the example state with MORE belongs to, by its path; a stray file belongs to none.
ABOUT = {
    "issues/42-a-gap-in-the-header.md": "/issues/42-a-gap-in-the-header",
    "issues/i1-no-state.md": "/issues/i1-no-state",
    "projects/6-no-state.md": "/projects/6-no-state",
    "issues/41-a-strange-state.md": "/issues/41-a-strange-state",
    "issues/6-an-issue-of-a-product-that-is-gone.md": "/issues/6-an-issue-of-a-product-that-is-gone",
    "issues/12-fold-the-feed-sections.md": "/issues/12-fold-the-feed-sections",
}
FIXED = {
    "issues/i1-no-state.md": None,
    "projects/6-no-state.md": None,
    "issues/6-an-issue-of-a-product-that-is-gone.md": None,
    "issues/12-fold-the-feed-sections.md": sf.issue("Fold the sections of the feed", state="todo", labels=["page"], children=["13-count-the-folded-rows"]),
}


def problem(page, path: str):
    return page.locator(cd("problem", path=path))


def test_grouped_with_chips_to_each_group(server, example_state, tab):
    example_state.commit(MORE)
    problems = server.get("/api/problems").expect_ok().json["problems"]
    groups = tab.locator(cd("problem-group"))
    chips = tab.locator(cd("problems-index")).locator(cd("problems-chip"))

    tab.goto(server.url("/problems"))

    expect(tab.locator(cd("page-title"))).to_have_text("Problems")
    expect(tab.locator(cd("page-count"))).to_have_text("7 problems in 7 files or folders")
    expect(groups).to_have_count(len(GROUPS))
    assert groups.evaluate_all("(found) => found.map((el) => [el.dataset.group, el.dataset.n])") == [[group, str(len(paths))] for group, paths in GROUPS]
    assert chips.evaluate_all("(found) => found.map((el) => [el.dataset.group, el.dataset.n, el.getAttribute('href')])") == [[group, str(len(paths)), f"#{group}"] for group, paths in GROUPS]
    for group, paths in GROUPS:
        shown = tab.locator(cd("problem-group", group=group))
        expect(shown).to_have_attribute("id", group)
        expect(shown.locator(cd("group-title"))).to_have_text(TITLES[group])
        expect(tab.locator(cd("problems-chip", group=group))).to_contain_text(TITLES[group])
        assert shown.locator(cd("problem")).evaluate_all("(found) => found.map((el) => el.dataset.path)") == paths
    for found in problems:
        shown = problem(tab, found["path"])
        expect(shown).to_have_attribute("data-line", "" if found["line"] is None else str(found["line"]))
        expect(shown).to_contain_text(found["words"])
        expect(shown).to_contain_text("It repairs nothing.")

    tab.locator(cd("problems-chip", group="stray")).click()

    tab.wait_for_url(server.url("/problems#stray"))
    assert tab.locator(cd("problem-group", group="stray")).evaluate("(el) => el.getBoundingClientRect().top < innerHeight")


def test_each_links_to_its_thing(server, example_state, tab):
    example_state.commit(MORE)

    tab.goto(server.url("/problems"))

    for path, href in ABOUT.items():
        expect(problem(tab, path).locator(cd("problem-about"))).to_have_attribute("href", href)
    expect(problem(tab, "issues/i1-no-state.md").locator(cd("problem-about"))).to_contain_text("An issue without a state")
    expect(problem(tab, "projects/6-no-state.md").locator(cd("problem-about"))).to_contain_text("A project without a state")
    expect(problem(tab, "issues/notes.md").locator(cd("problem-about"))).to_have_count(0)

    problem(tab, "issues/i1-no-state.md").locator(cd("problem-about")).click()

    tab.wait_for_url(server.url("/issues/i1-no-state"))
    expect(tab.locator(cd("problem-box"))).to_contain_text("the header has no state")

    tab.goto(server.url("/problems"))
    problem(tab, "projects/6-no-state.md").locator(cd("problem-about")).click()

    tab.wait_for_url(server.url("/projects/6-no-state"))


def test_loops_listed(server, example_state, tab):
    loops = tab.locator(cd("loops"))

    tab.goto(server.url("/problems"))

    expect(loops).to_have_attribute("data-n", "2")
    expect(loops).to_contain_text("Loops")
    blocked = loops.locator(cd("loop", field="blocked-by"))
    children = loops.locator(cd("loop", field="children"))
    expect(blocked).to_contain_text("A loop of blocked-by, of 2 issues")
    expect(children).to_contain_text("A loop of children, of 2 issues")
    pf.expect_names(blocked.locator(cd("issue-ref")), ["20-loop-a", "21-loop-b", "20-loop-a"])
    pf.expect_names(children.locator(cd("issue-ref")), ["27-children-loop-a", "28-children-loop-b", "27-children-loop-a"])
    expect(blocked).to_contain_text("is blocked by")
    expect(children).to_contain_text("has as a child")
    expect(blocked.locator(cd("issue-ref", name="21-loop-b")).first).to_have_attribute("href", "/issues/21-loop-b")
    expect(tab.locator(cd("page-count"))).to_have_text("4 problems in 4 files or folders")
    expect(tab.locator(cd("problems-index")).locator(cd("problems-chip"))).to_have_count(3)


def test_as_the_command_prints_them(coduck, server, example_state, tab, tmp_path):
    example_state.commit(MORE)
    printed = coduck(tmp_path, "state", "problems")
    show = tab.locator(cd("show-check"))
    check = tab.locator(cd("check-text"))

    tab.goto(server.url("/problems"))

    assert printed.status == 1
    expect(show).to_have_text("Show them as coduck state problems prints them")
    expect(show).to_have_attribute("aria-expanded", "false")
    expect(check).to_be_hidden()

    show.click()

    expect(check).to_be_visible()
    expect(show).to_have_attribute("aria-expanded", "true")
    assert check.evaluate("(el) => el.textContent").split("\n") == ["$ coduck state problems", *printed.out.rstrip("\n").split("\n")]

    show.click()

    expect(check).to_be_hidden()
    expect(show).to_have_attribute("aria-expanded", "false")


def test_no_problems_says_so(server, example_state, tab):
    example_state.commit(FIXED)
    assert server.get("/api/problems").expect_ok().json["problems"] == []

    tab.goto(server.url("/problems"))

    expect(tab.locator(cd("no-problems"))).to_have_text("Nothing is wrong. CoDuck read every file of the state repository and could use each one as written.")
    expect(tab.locator(cd("page-count"))).to_have_text("nothing is wrong")
    expect(tab.locator(cd("problem-group"))).to_have_count(0)
    expect(tab.locator(cd("problems-index"))).to_have_count(0)
    expect(tab.locator(cd("show-check"))).to_have_count(0)
    expect(tab.locator(cd("loops"))).to_have_attribute("data-n", "2")
    expect(pf.app_bar(tab).locator(cd("settings-count"))).to_be_hidden()


# ==== the second round of fixes


def test_a_first_read_overtaken_by_a_refresh_that_fails_shows_the_failure(server, example_state, tab):
    notice = tab.locator(cd("read-failed"))

    pf.overtaken(tab, example_state, "/api/problems", server.url("/problems"))

    expect(notice).to_be_visible()
    expect(notice).to_contain_text("the state repository could not be read")
    expect(tab.locator(cd("page-title"))).to_have_text("Problems")


# ==== 1.2.0


def test_a_review_that_cannot_be_read_has_its_group_and_row(repo, coduck, note, server, isolated, tab):
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "second", "Add a second review")
    kept, _ = rp.branch_review(repo, coduck, note, "kept", "Keep a review this version reads")
    for name in (first, second):
        record = rp.kept(isolated, name).review
        g.rewrite_review(rp.store(isolated), name, {key: value for key, value in record.items() if key not in g.OF_THE_STORE + g.OF_FORMAT_9} | {"format": 7, "repo": repo.name, "base": g.full_ref(record["base"])})
    refs = [found["path"] for found in server.get("/api/problems").expect_ok().json["problems"] if found["group"] == "review"]
    group = tab.locator(cd("problem-group", group="review"))
    chip = tab.locator(cd("problems-index")).locator(cd("problems-chip", group="review"))

    tab.goto(server.url("/problems"))

    assert sorted(refs) == sorted(g.review_ref(name) for name in (first, second))
    expect(group).to_have_attribute("data-kind", "review")
    expect(group).to_have_attribute("data-n", "2")
    expect(group).to_have_attribute("id", "review")
    expect(group.locator(cd("group-title"))).not_to_be_empty()
    pf.expect_attrs(group.locator(cd("problem")), "data-path", refs)
    for name, ref in zip(sorted((first, second)), sorted(refs), strict=True):
        expect(problem(tab, ref)).to_contain_text(name)
        expect(problem(tab, ref)).to_contain_text(rc.stored_older(name, 7))
    expect(problem(tab, g.review_ref(kept))).to_have_count(0)
    expect(chip).to_have_attribute("data-n", "2")
    expect(chip).to_have_attribute("href", "#review")
    expect(tab.locator(cd("problem"))).to_have_count(2)
    expect(tab.locator(cd("page-count"))).to_have_text(re.compile(r"^2 problems\b"))
    expect(pf.app_bar(tab).locator(cd("settings-count"))).to_have_attribute("data-n", "1")
