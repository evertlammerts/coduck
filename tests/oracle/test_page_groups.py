"""Rule 60: the reviews whose first project is one stand together as a group in the reviews menu's panel, and rule
181: the list page draws no group, each of its rows keeps the chip of its project, in the order of activity; a project
names a review by its file in the state repository. Driven through the page's data-cd test hooks."""

import re
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import reviewpage as rp
import statefixtures as sf
from conftest import AGENT

HOUR = 3600
DAY = 24 * HOUR
DOCS = "3-duck-docs"
LIST = "4-review-list"
LONE = "5-lone-effort"
TITLES = {DOCS: "Duck docs", LIST: "Review list", LONE: "Lone effort"}
PROJECTS = {f"projects/{project}.md": sf.project(title) for project, title in TITLES.items()}

expect.set_options(timeout=10_000)

ROWS = "[data-cd=row]"
GROUPS = "[data-cd=project-group]"
MENU_ROWS = "[data-cd=menu-row]"
MENU_GROUPS = "[data-cd=menu-project-group]"
# The groups and the loose rows of a scope in their order: a group as its project and the reviews of its rows, a
# loose row as its review.
LAYOUT = """(found, [groups, rows]) => found
  .filter((el) => el.matches(groups) || !el.closest(groups))
  .map((el) => (el.matches(groups) ? [el.dataset.project, [...el.querySelectorAll(rows)].map((row) => row.dataset.review)] : el.dataset.review))"""


@pytest.fixture
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(browser):
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    assert errors == []


def section(page, name: str):
    return page.locator(f"[data-cd=section][data-section={name}]")


def state_button(page, value: str):
    return page.locator(f'[data-cd=list-bar][data-bar=reviews] [data-cd=bar-state][data-value="{value}"]')


def chip(page, review: str):
    return row(page, review).locator("[data-cd=project-ref]")


def row(page, review: str):
    return page.locator(f'[data-cd=row][data-review="{review}"]')


def panel(page):
    return page.locator("[data-cd=menu-panel]")


def menu_section(page, name: str):
    return panel(page).locator(f"[data-cd=menu-group][data-group={name}]")


def menu_row(page, review: str):
    return panel(page).locator(f'[data-cd=menu-row][data-review="{review}"]')


def layout(scope, menu: bool = False) -> list:
    groups, rows = (MENU_GROUPS, MENU_ROWS) if menu else (GROUPS, ROWS)
    return scope.locator(f"{rows}, {groups}").evaluate_all(LAYOUT, [groups, rows])


def unordered(items: list) -> list:
    return sorted(((item[0], sorted(item[1])) if isinstance(item, list | tuple) else (item, []) for item in items), key=str)


def ordered(items: list) -> list:
    return [[item[0], list(item[1])] if isinstance(item, list | tuple) else item for item in items]


def expect_layout(scope, expected: list, menu: bool = False, in_order: bool = True) -> None:
    """Waits until the scope shows exactly the groups and loose rows expected, a group written as its project and its
    reviews; in their order unless in_order is false."""
    shape = ordered if in_order else unordered
    deadline = time.monotonic() + 10
    while (found := shape(layout(scope, menu))) != shape(expected):
        if time.monotonic() > deadline:
            raise AssertionError(f"the layout is {found}, not {shape(expected)}")
        time.sleep(0.1)


def box(locator) -> dict:
    found = locator.bounding_box()
    assert found is not None
    return found


def opened(repo, coduck, note, name: str, project: str | None = None, title: str | None = None, when: int | None = None) -> tuple[str, Path]:
    """Opens a review of a new branch from main named name, which the project given names, and returns the review's
    name and the branch's worktree; with when, in seconds since the epoch, the branch's commit and the open are dated
    then, since a review's activity is the newest time among its commits, rule 358."""
    path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
    dated: dict[str, str | None] | None = None
    if when is not None:
        g.restamp(path, when)
        dated = {"GIT_AUTHOR_DATE": f"@{when} +0000", "GIT_COMMITTER_DATE": f"@{when} +0000"}
    return coduck.opened(coduck(path, "review", "new", *(("-i", project) if project else ()), note(f"# {title or f'Add {name}'}\n"), env=dated)), path


def last_write_at(isolated, name: str, when: int) -> None:
    """Makes the review's last write look as if it was made at when, in seconds since the epoch."""
    g.rewrite_review(rp.store(isolated), name, rp.kept(isolated, name).review, when=when)


def finished_at(isolated, name: str, when: int, written: int | None = None) -> None:
    """Makes a finished review look as if it finished at when, in seconds since the epoch, in a write made at written
    when given."""
    record = rp.kept(isolated, name).review
    g.rewrite_review(rp.store(isolated), name, record | {"finished": datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")}, when=written)


def test_a_projects_reviews_form_no_group_and_keep_its_chip(repo, coduck, server, note, page, isolated, tmp_path):
    rp.seeded(isolated, PROJECTS)
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-i", DOCS)
    approved, _ = opened(repo, coduck, note, "approved", DOCS)
    listed, _ = opened(repo, coduck, note, "listed", LIST)
    elsewhere = rp.opened(coduck, other.worktree, note, "# Change the other repo\n", "-i", LIST)
    loose, _ = opened(repo, coduck, note, "loose")
    ready = dict(opened(repo, coduck, note, name, project) for name, project in (("ready", DOCS), ("also-ready", DOCS), ("ready-alone", None)))
    finished = [opened(repo, coduck, note, name, project)[0] for name, project in (("finished", DOCS), ("also-finished", DOCS), ("finished-listed", LIST), ("finished-alone", None))]
    for name in (approved, listed, elsewhere):
        server.post_all(name, "approve").expect_ok()
    for name, path in ready.items():
        server.post_all(name, "approve").expect_ok()
        g.pushed(path)
        coduck.ok(path, "review", "ready")
    for name in finished:
        server.done(name).expect_ok()
    readied = list(ready)

    page.goto(server.url("/reviews"))

    expect_layout(section(page, "rest"), [first, approved, listed, elsewhere, loose, *readied], in_order=False)
    expect(section(page, "rest").locator(".lsec-h")).to_contain_text("8 reviews")
    for hook in ("project-group", "group-heading", "group-count", "group-new"):
        expect(page.locator(f"[data-cd={hook}]")).to_have_count(0)
    grouped = row(page, first)
    for text in (g.TITLE, "feature", "main"):
        expect(grouped).to_contain_text(text)
    expect(grouped.locator("[data-cd=num]")).to_have_text("feature")
    expect(grouped.locator("[data-cd=author]")).to_have_text(AGENT)
    expect(grouped.locator("[data-cd=status]")).to_have_attribute("data-status", "needs-input")
    expect(grouped.locator("[data-cd=new-mark]")).to_have_attribute("data-reason", "unreviewed")
    expect(row(page, approved).locator("[data-cd=status]")).to_have_attribute("data-status", "approved")
    for review, project in ((first, DOCS), (approved, DOCS), (listed, LIST), (elsewhere, LIST), (readied[0], DOCS), (readied[1], DOCS)):
        expect(chip(page, review)).to_have_text(TITLES[project])
        expect(chip(page, review)).to_have_attribute("href", f"/projects/{project}")
    for inside, alone in ((first, loose), (readied[0], readied[2])):
        assert box(row(page, inside))["x"] == box(row(page, alone))["x"]

    state_button(page, "done").click()

    expect_layout(section(page, "rest"), finished, in_order=False)
    expect(section(page, "rest").locator(".lsec-h")).to_contain_text("4 reviews")
    expect(row(page, finished[0])).to_contain_text("Done")
    for review, project in ((finished[0], DOCS), (finished[1], DOCS), (finished[2], LIST)):
        expect(chip(page, review)).to_have_attribute("href", f"/projects/{project}")
    expect(chip(page, finished[3])).to_have_count(0)
    assert box(row(page, finished[0]))["x"] == box(row(page, finished[3]))["x"]

    chip(page, finished[0]).click()

    expect(page).to_have_url(server.url(f"/projects/{DOCS}"))

    page.goto(server.url("/reviews"))
    row(page, approved).locator("[data-cd=author]").click()

    expect(page).to_have_url(server.url(f"/reviews/{approved}"))


def test_the_reviews_of_a_project_stand_in_the_order_of_activity(repo, coduck, server, note, page, isolated):
    rp.seeded(isolated, PROJECTS)
    now = int(time.time())
    n: dict[int, str] = {}
    # Open, the latest activity first: the third an hour ago, the first two hours ago, the fifth three, and so on.
    hours = {1: (None, 2), 2: (DOCS, 4), 3: (DOCS, 1), 4: (LIST, 5), 5: (LIST, 3), 6: (None, 6), 7: (DOCS, 7)}
    for number, (project, ago) in hours.items():
        n[number], _ = opened(repo, coduck, note, f"open-{number}", project, when=now - ago * HOUR)
        last_write_at(isolated, n[number], now - ago * HOUR)
    # Done, the latest activity first, which is when each finished: the ninth a day ago, the eighth two days ago, the
    # eleventh two and a half, the tenth three.
    finished = {8: (DOCS, 2 * DAY), 9: (None, DAY), 10: (DOCS, 3 * DAY), 11: (None, 2 * DAY + 12 * HOUR)}
    for number, (project, ago) in finished.items():
        n[number], path = opened(repo, coduck, note, f"done-{number}", project, when=now - ago)
        # A review's activity is the newest time among its commits, so Done itself is dated when it finished, rule 358.
        coduck.ok(path, "review", "done", env={"GIT_AUTHOR_DATE": f"@{now - ago} +0000", "GIT_COMMITTER_DATE": f"@{now - ago} +0000"})
        finished_at(isolated, n[number], now - ago, written=now - ago)

    page.goto(server.url("/reviews"))

    expect_layout(section(page, "rest"), [n[3], n[1], n[5], n[2], n[4], n[6], n[7]])

    state_button(page, "done").click()

    expect_layout(section(page, "rest"), [n[9], n[8], n[11], n[10]])


def test_one_review_of_a_project_is_no_group(repo, coduck, server, note, page, isolated):
    rp.seeded(isolated, PROJECTS)
    n: dict[int, str] = {}
    n[1], _ = opened(repo, coduck, note, "alone", LONE)
    spread = {}
    for number in (2, 3, 4):
        n[number], spread[number] = opened(repo, coduck, note, f"spread-{number}", LIST)
    for number in (5, 6, 7):
        n[number], _ = opened(repo, coduck, note, f"docs-{number}", DOCS)
    for number in (8, 9):
        n[number], _ = opened(repo, coduck, note, f"plain-{number}")
    server.post_all(n[3], "approve").expect_ok()
    g.pushed(spread[3])
    coduck.ok(spread[3], "review", "ready")
    for number in (4, 7):
        server.done(n[number]).expect_ok()

    page.goto(server.url("/reviews"))

    expect_layout(section(page, "rest"), [n[5], n[6], n[1], n[2], n[3], n[8], n[9]], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)
    for number, project in ((1, LONE), (2, LIST), (3, LIST), (5, DOCS), (6, DOCS)):
        expect(chip(page, n[number])).to_have_attribute("href", f"/projects/{project}")
    for number in (8, 9):
        expect(chip(page, n[number])).to_have_count(0)
    assert box(row(page, n[1]))["x"] == box(row(page, n[8]))["x"]

    state_button(page, "done").click()

    expect_layout(section(page, "rest"), [n[4], n[7]], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)
    for number, project in ((4, LIST), (7, DOCS)):
        expect(chip(page, n[number])).to_have_attribute("href", f"/projects/{project}")


def test_filters_keep_the_rows_with_their_projects_chips(repo, coduck, server, note, page, isolated, tmp_path):
    rp.seeded(isolated, PROJECTS)
    now = int(time.time())
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    install, _ = opened(repo, coduck, note, "install-guide", DOCS, "Write the install guide")
    upgrade, _ = opened(repo, coduck, note, "upgrade-guide", DOCS, "Write the upgrade guide")
    diagram = rp.opened(coduck, other.worktree, note, "# Draw the API diagram\n", "-i", DOCS)
    plain, _ = opened(repo, coduck, note, "plain")
    done = []
    for name, days in (("recent", 2), ("older", 20)):
        done.append(opened(repo, coduck, note, name, DOCS)[0])
        server.done(done[-1]).expect_ok()
        finished_at(isolated, done[-1], now - days * DAY)
    recent, older = done
    search = page.locator("[data-cd=list-search]")
    rest = section(page, "rest")

    page.goto(server.url("/reviews"))

    expect_layout(rest, [install, upgrade, diagram, plain], in_order=False)
    for review in (install, upgrade, diagram):
        expect(chip(page, review)).to_have_attribute("href", f"/projects/{DOCS}")
    expect(page.locator(GROUPS)).to_have_count(0)

    state_button(page, "done").click()

    expect_layout(rest, [recent, older], in_order=False)
    expect(chip(page, recent)).to_have_count(1)

    search.fill("guide")

    expect_layout(rest, [])

    state_button(page, "open").click()

    expect_layout(rest, [install, upgrade], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)

    search.fill("install")

    expect_layout(rest, [install])
    expect(page.locator(GROUPS)).to_have_count(0)
    expect(chip(page, install)).to_have_count(1)

    page.goto(server.url(f"/reviews?project={DOCS}"))

    expect_layout(rest, [install, upgrade, diagram], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)
    for review in (install, upgrade, diagram):
        expect(chip(page, review)).to_have_count(1)

    state_button(page, "done").click()

    expect_layout(rest, [recent, older], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)


def test_a_changed_project_changes_the_chips_of_the_rows_in_place(repo, coduck, server, note, page, isolated):
    rp.seeded(isolated, PROJECTS)
    now = int(time.time())
    n: dict[int, str] = {}
    # The reviewer's reply to the first below keeps it the latest active, so that the order of the rows stays.
    for number, name, project in ((1, "first", DOCS), (2, "second", DOCS), (3, "third", None)):
        n[number], _ = opened(repo, coduck, note, name, project, when=now - number * HOUR)
        last_write_at(isolated, n[number], now - number * HOUR)
    rest = section(page, "rest")
    cursor = row(page, n[3])

    page.goto(server.url("/reviews"))

    expect_layout(rest, [n[1], n[2], n[3]])
    for number in (1, 2):
        expect(chip(page, n[number])).to_have_attribute("href", f"/projects/{DOCS}")
    expect(chip(page, n[3])).to_have_count(0)

    server.act_ok(n[1], "direct", "reply", thread="conversation", body="Looks good so far.")

    expect(row(page, n[1]).locator("[data-cd=new-mark]")).to_be_hidden()

    for _ in range(3):
        page.keyboard.press("j")
    expect(cursor).to_have_attribute("aria-current", "true")
    page.evaluate("() => { window.keptAcrossRedraws = true; }")

    coduck.ok(repo.worktree, "project", "add", DOCS, "reviews", n[3])

    expect(chip(page, n[3])).to_have_attribute("href", f"/projects/{DOCS}")
    expect_layout(rest, [n[1], n[2], n[3]])
    expect(page.locator(GROUPS)).to_have_count(0)
    expect(cursor).to_have_attribute("aria-current", "true")

    coduck.ok(repo.worktree, "project", "remove", DOCS, "reviews", n[2])

    expect(chip(page, n[2])).to_have_count(0)
    expect_layout(rest, [n[1], n[2], n[3]])

    coduck.ok(repo.worktree, "project", "remove", DOCS, "reviews", n[1])

    expect(chip(page, n[1])).to_have_count(0)
    expect_layout(rest, [n[1], n[2], n[3]])
    expect(page.locator(GROUPS)).to_have_count(0)
    expect(chip(page, n[3])).to_have_attribute("href", f"/projects/{DOCS}")
    expect(cursor).to_have_attribute("aria-current", "true")
    expect(page.locator("[data-cd=row][aria-current=true]")).to_have_count(1)
    assert page.evaluate("() => window.keptAcrossRedraws") is True


def test_the_list_redraws_its_rows_in_the_order_of_activity(repo, coduck, server, note, page, isolated):
    rp.seeded(isolated, PROJECTS)
    now = int(time.time())
    # Open, the latest activity first: the first an hour ago, the loose second two hours ago, the third three.
    n: dict[int, str] = {}
    paths = {}
    for number, name, project in ((1, "first", DOCS), (2, "loose", None), (3, "second", DOCS)):
        n[number], paths[number] = opened(repo, coduck, note, name, project, when=now - number * HOUR)
        last_write_at(isolated, n[number], now - number * HOUR)
    unread = row(page, n[3]).locator("[data-cd=unread]")

    page.goto(server.url("/reviews"))

    expect_layout(section(page, "rest"), [n[1], n[2], n[3]])
    expect(unread).to_have_text(re.compile(r"^\d+ new$"))
    seen = unread.text_content()

    g.commit_files(paths[3], {"more.txt": "more\n"}, "Add more", when=now - 90 * 60)

    expect(unread).not_to_have_text(seen)
    expect_layout(section(page, "rest"), [n[1], n[3], n[2]])

    g.commit_files(paths[2], {"more.txt": "more\n"}, "Add more", when=now - 60)

    expect_layout(section(page, "rest"), [n[2], n[1], n[3]])
    expect(page.locator(GROUPS)).to_have_count(0)


def test_the_menu_groups_a_projects_reviews(repo, coduck, server, note, page, isolated, tmp_path):
    rp.seeded(isolated, PROJECTS)
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    n: dict[int, str] = {}
    for number, name, project in ((1, "first", DOCS), (2, "second", DOCS), (3, "plain", None), (4, "alone", LONE)):
        n[number], _ = opened(repo, coduck, note, name, project)
    ready = {}
    for number, name, project in ((5, "listed", LIST), (6, "docs-ready", DOCS)):
        n[number], ready[number] = opened(repo, coduck, note, name, project)
    elsewhere = rp.opened(coduck, other.worktree, note, "# Change the other repo\n", "-i", LIST)
    n[7], _ = opened(repo, coduck, note, "finished", DOCS)
    for number, path in ready.items():
        server.post_all(n[number], "approve").expect_ok()
        g.pushed(path)
        coduck.ok(path, "review", "ready")
    server.post_all(elsewhere, "approve").expect_ok()
    g.pushed(other.worktree)
    coduck.ok(other.worktree, "review", "ready")
    server.done(n[7]).expect_ok()
    opening = [(DOCS, [n[1], n[2]]), n[3], n[4]]
    readied = [(LIST, [n[5], elsewhere]), n[6]]

    page.goto(server.url("/reviews"))
    page.locator("[data-cd=menu]").click()

    expect_layout(menu_section(page, "open"), opening, menu=True, in_order=False)
    expect_layout(menu_section(page, "ready"), readied, menu=True, in_order=False)
    for name, count in (("open", "4"), ("ready", "3")):
        expect(menu_section(page, name).locator("[data-cd=menu-count]")).to_have_text(count)
    heading = panel(page).locator(f'{MENU_GROUPS}[data-project="{LIST}"] [data-cd=menu-project-heading]')
    expect(heading).to_have_text(LIST)
    assert heading.evaluate("(el) => !el.closest('a, button, [data-act]')")
    expect(panel(page).locator(MENU_GROUPS)).to_have_count(2)
    assert box(menu_row(page, n[1]))["x"] > box(menu_row(page, n[3]))["x"]

    coduck.ok(repo.worktree, "project", "add", DOCS, "reviews", n[4])

    expect_layout(menu_section(page, "open"), [(DOCS, [n[1], n[2], n[4]]), n[3]], menu=True, in_order=False)
    expect(panel(page)).to_be_visible()

    menu_row(page, n[2]).click()

    expect(rp.head(page).locator("[data-cd=top-title]")).to_contain_text("Add second")
    assert urlsplit(page.url).path == f"/reviews/{n[2]}"
    expect(panel(page)).to_have_count(0)

    page.locator("[data-cd=menu]").click()

    expect_layout(menu_section(page, "open"), [(DOCS, [n[1], n[2], n[4]]), n[3]], menu=True, in_order=False)
    expect_layout(menu_section(page, "ready"), readied, menu=True, in_order=False)
    expect(menu_row(page, n[2])).to_have_attribute("aria-current", "page")
