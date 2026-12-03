"""Rule 60: the reviews whose first project is one stand together as a group in each section of the list page that
holds two or more of them, and in the reviews menu's panel; a project names a review by its file in the state
repository. Driven through the page's data-cd test hooks."""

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


def group(page, name: str, project: str):
    return section(page, name).locator(f'{GROUPS}[data-project="{project}"]')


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
    name and the branch's worktree; with when, in seconds since the epoch, the branch's commit is dated then."""
    path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
    if when is not None:
        g.restamp(path, when)
    return rp.opened(coduck, path, note, f"# {title or f'Add {name}'}\n", *(("-i", project) if project else ())), path


def last_write_at(isolated, name: str, when: int) -> None:
    """Makes the review's last write look as if it was made at when, in seconds since the epoch."""
    g.rewrite_review(rp.store(isolated), name, rp.kept(isolated, name).review, when=when)


def finished_at(isolated, name: str, when: int) -> None:
    """Makes a finished review look as if it finished at when, in seconds since the epoch."""
    record = rp.kept(isolated, name).review
    g.rewrite_review(rp.store(isolated), name, record | {"finished": datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")})


def test_a_projects_reviews_form_a_group_in_their_section(repo, coduck, server, note, page, isolated, tmp_path):
    rp.seeded(isolated, PROJECTS)
    other = g.make_repo(tmp_path / "elsewhere", name="other")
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
        coduck.ok(path, "ready")
    for name in finished:
        server.done(name).expect_ok()
    readied = list(ready)

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, [first, approved]), (LIST, [listed, elsewhere]), loose], in_order=False)
    expect_layout(section(page, "ready"), [(DOCS, readied[:2]), readied[2]], in_order=False)
    expect_layout(section(page, "done"), [(DOCS, finished[:2]), finished[2], finished[3]], in_order=False)
    for name, count in (("open", "5 reviews"), ("ready", "3 reviews"), ("done", "4 reviews")):
        expect(section(page, name).locator(".lsec-h")).to_contain_text(count)
    for name, project, new in (("open", DOCS, "1 new for you"), ("open", LIST, None), ("ready", DOCS, "2 new for you"), ("done", DOCS, None)):
        heading = group(page, name, project).locator("[data-cd=group-heading]")
        chip = heading.locator("[data-cd=project-ref]")
        expect(chip).to_have_text(TITLES[project])
        expect(chip).to_have_attribute("href", f"/projects/{project}")
        expect(heading.locator("[data-cd=group-count]")).to_have_text("2 reviews")
        if new:
            expect(heading.locator("[data-cd=group-new]")).to_be_visible()
            expect(heading.locator("[data-cd=group-new]")).to_have_text(new)
        else:
            expect(heading.locator("[data-cd=group-new]")).to_be_hidden()
        expect(group(page, name, project).locator("[data-cd=project-ref]")).to_have_count(1)
        first_row = group(page, name, project).locator(ROWS).first
        assert heading.evaluate("(heading, first) => Boolean(heading.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING)", first_row.element_handle())
    grouped = row(page, first)
    for text in (g.TITLE, "feature", "main"):
        expect(grouped).to_contain_text(text)
    expect(grouped.locator("[data-cd=num]")).to_have_text("1")
    expect(grouped.locator("[data-cd=author]")).to_have_text(AGENT)
    expect(grouped.locator("[data-cd=status]")).to_have_attribute("data-status", "needs-input")
    expect(grouped.locator("[data-cd=new-mark]")).to_have_attribute("data-reason", "unreviewed")
    expect(row(page, approved).locator("[data-cd=status]")).to_have_attribute("data-status", "approved")
    expect(row(page, finished[0])).to_contain_text("Done")
    for review in (first, approved, listed, elsewhere, *readied[:2], *finished[:2]):
        expect(row(page, review).locator("[data-cd=project-ref]")).to_have_count(0)
    expect(row(page, finished[2]).locator("[data-cd=project-ref]")).to_have_attribute("href", f"/projects/{LIST}")
    for inside, alone in ((first, loose), (readied[0], readied[2]), (finished[0], finished[3])):
        assert box(row(page, inside))["x"] > box(row(page, alone))["x"]

    heading = group(page, "open", DOCS).locator("[data-cd=group-heading]")
    heading.click(position={"x": box(heading)["width"] - 4, "y": box(heading)["height"] / 2})
    page.wait_for_timeout(300)

    assert page.url == server.url("/")

    heading.locator("[data-cd=project-ref]").click()

    expect(page).to_have_url(server.url(f"/projects/{DOCS}"))

    page.goto(server.url("/"))
    row(page, approved).locator("[data-cd=author]").click()

    expect(page).to_have_url(server.url(f"/reviews/{approved}"))


def test_a_group_stands_where_its_newest_review_would(repo, coduck, server, note, page, isolated):
    rp.seeded(isolated, PROJECTS)
    now = int(time.time())
    n: dict[int, str] = {}
    # Open, the latest activity first: the third an hour ago, the first two hours ago, the fifth three, and so on.
    hours = {1: (None, 2), 2: (DOCS, 4), 3: (DOCS, 1), 4: (LIST, 5), 5: (LIST, 3), 6: (None, 6), 7: (DOCS, 7)}
    for number, (project, ago) in hours.items():
        n[number], _ = opened(repo, coduck, note, f"open-{number}", project, when=now - ago * HOUR)
        last_write_at(isolated, n[number], now - ago * HOUR)
    # Done, the newest finished first: the ninth a day ago, the eighth two days ago, the eleventh two and a half, the
    # tenth three.
    finished = {8: (DOCS, 2 * DAY), 9: (None, DAY), 10: (DOCS, 3 * DAY), 11: (None, 2 * DAY + 12 * HOUR)}
    for number, (project, ago) in finished.items():
        n[number], _ = opened(repo, coduck, note, f"done-{number}", project)
        server.done(n[number]).expect_ok()
        finished_at(isolated, n[number], now - ago)

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, [n[3], n[2], n[7]]), n[1], (LIST, [n[5], n[4]]), n[6]])
    expect_layout(section(page, "done"), [n[9], (DOCS, [n[8], n[10]]), n[11]])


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
    coduck.ok(spread[3], "ready")
    for number in (4, 7):
        server.done(n[number]).expect_ok()

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, [n[5], n[6]]), n[1], n[2], n[8], n[9]], in_order=False)
    expect_layout(section(page, "ready"), [n[3]])
    expect_layout(section(page, "done"), [n[4], n[7]], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(1)
    for number, project in ((1, LONE), (2, LIST), (3, LIST), (4, LIST), (7, DOCS)):
        expect(row(page, n[number]).locator("[data-cd=project-ref]")).to_have_attribute("href", f"/projects/{project}")
    for number in (8, 9):
        expect(row(page, n[number]).locator("[data-cd=project-ref]")).to_have_count(0)
    assert box(row(page, n[1]))["x"] == box(row(page, n[8]))["x"]


def test_filters_keep_groups_of_two_or_more(repo, coduck, server, note, page, isolated, tmp_path):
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
    count = group(page, "open", DOCS).locator("[data-cd=group-count]")

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, [install, upgrade, diagram]), plain], in_order=False)
    expect(count).to_have_text("3 reviews")
    expect_layout(section(page, "done"), [recent])
    expect(row(page, recent).locator("[data-cd=project-ref]")).to_have_count(1)

    page.locator("[data-cd=done-window] [data-window='30']").click()

    expect_layout(section(page, "done"), [(DOCS, [recent, older])])

    search.fill("guide")

    expect_layout(section(page, "open"), [(DOCS, [install, upgrade])], in_order=False)
    expect(count).to_have_text("2 reviews")
    expect(group(page, "open", DOCS).locator("[data-cd=group-new]")).to_have_text("2 new for you")
    expect_layout(section(page, "done"), [])

    search.fill("install")

    expect_layout(section(page, "open"), [install])
    expect(page.locator(GROUPS)).to_have_count(0)
    expect(row(page, install).locator("[data-cd=project-ref]")).to_have_count(1)

    page.goto(server.url(f"/?project={DOCS}"))

    expect_layout(section(page, "open"), [install, upgrade, diagram], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)
    for review in (install, upgrade, diagram):
        expect(row(page, review).locator("[data-cd=project-ref]")).to_have_count(1)
    expect_layout(section(page, "done"), [recent])

    page.locator("[data-cd=done-window] [data-window='30']").click()

    expect_layout(section(page, "done"), [recent, older])
    expect(page.locator(GROUPS)).to_have_count(0)


def test_a_changed_project_regroups_the_list_in_place(repo, coduck, server, note, page, isolated):
    rp.seeded(isolated, PROJECTS)
    now = int(time.time())
    n: dict[int, str] = {}
    # The reviewer's reply to the first below keeps it the latest active, so that the order of the rows stays.
    for number, name, project in ((1, "first", DOCS), (2, "second", DOCS), (3, "third", None)):
        n[number], _ = opened(repo, coduck, note, name, project, when=now - number * HOUR)
        last_write_at(isolated, n[number], now - number * HOUR)
    heading = group(page, "open", DOCS).locator("[data-cd=group-heading]")
    cursor = row(page, n[3])

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, [n[1], n[2]]), n[3]], in_order=False)
    expect(heading.locator("[data-cd=group-new]")).to_have_text("2 new for you")

    server.act_ok(n[1], "direct", "reply", thread="conversation", body="Looks good so far.")

    expect(row(page, n[1]).locator("[data-cd=new-mark]")).to_be_hidden()
    expect(heading.locator("[data-cd=group-new]")).to_have_text("1 new for you")

    for _ in range(3):
        page.keyboard.press("j")
    expect(cursor).to_have_attribute("aria-current", "true")
    page.evaluate("() => { window.keptAcrossRedraws = true; }")

    coduck.ok(repo.worktree, "projects", "add", DOCS, "reviews", n[3])

    expect_layout(section(page, "open"), [(DOCS, [n[1], n[2], n[3]])], in_order=False)
    expect(heading.locator("[data-cd=group-count]")).to_have_text("3 reviews")
    expect(heading.locator("[data-cd=group-new]")).to_have_text("2 new for you")
    expect(cursor).to_have_attribute("aria-current", "true")

    coduck.ok(repo.worktree, "projects", "remove", DOCS, "reviews", n[2])

    expect_layout(section(page, "open"), [(DOCS, [n[1], n[3]]), n[2]], in_order=False)
    expect(row(page, n[2]).locator("[data-cd=project-ref]")).to_have_count(0)

    coduck.ok(repo.worktree, "projects", "remove", DOCS, "reviews", n[1])

    expect_layout(section(page, "open"), [n[1], n[2], n[3]], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)
    expect(row(page, n[3]).locator("[data-cd=project-ref]")).to_have_attribute("href", f"/projects/{DOCS}")
    expect(cursor).to_have_attribute("aria-current", "true")
    expect(page.locator("[data-cd=row][aria-current=true]")).to_have_count(1)
    assert page.evaluate("() => window.keptAcrossRedraws") is True


def test_the_list_redraws_its_groups_in_the_order_of_activity(repo, coduck, server, note, page, isolated):
    rp.seeded(isolated, PROJECTS)
    now = int(time.time())
    # Open, the latest activity first: the first an hour ago, the loose second two hours ago, the third three.
    n: dict[int, str] = {}
    paths = {}
    for number, name, project in ((1, "first", DOCS), (2, "loose", None), (3, "second", DOCS)):
        n[number], paths[number] = opened(repo, coduck, note, name, project, when=now - number * HOUR)
        last_write_at(isolated, n[number], now - number * HOUR)
    unread = row(page, n[3]).locator("[data-cd=unread]")

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, [n[1], n[3]]), n[2]])
    expect(unread).to_have_text(re.compile(r"^\d+ new$"))
    seen = unread.text_content()

    # The third now comes before the second in the order, which its group draws already.
    g.commit_files(paths[3], {"more.txt": "more\n"}, "Add more", when=now - 90 * 60)

    expect(unread).not_to_have_text(seen)
    expect_layout(section(page, "open"), [(DOCS, [n[1], n[3]]), n[2]])

    g.commit_files(paths[2], {"more.txt": "more\n"}, "Add more", when=now - 60)

    expect_layout(section(page, "open"), [n[2], (DOCS, [n[1], n[3]])])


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
        coduck.ok(path, "ready")
    server.post_all(elsewhere, "approve").expect_ok()
    coduck.ok(other.worktree, "ready")
    server.done(n[7]).expect_ok()
    opening = [(DOCS, [n[1], n[2]]), n[3], n[4]]
    readied = [(LIST, [n[5], elsewhere]), n[6]]

    page.goto(server.url("/"))
    expect_layout(section(page, "ready"), readied, in_order=False)
    page.locator("[data-cd=menu]").click()

    expect_layout(menu_section(page, "open"), opening, menu=True, in_order=False)
    expect_layout(menu_section(page, "ready"), readied, menu=True, in_order=False)
    for name, count in (("open", "4"), ("ready", "3")):
        expect(menu_section(page, name).locator("[data-cd=menu-count]")).to_have_text(count)
        assert layout(menu_section(page, name), menu=True) == layout(section(page, name))
    heading = panel(page).locator(f'{MENU_GROUPS}[data-project="{LIST}"] [data-cd=menu-project-heading]')
    expect(heading).to_have_text(LIST)
    assert heading.evaluate("(el) => !el.closest('a, button, [data-act]')")
    expect(panel(page).locator(MENU_GROUPS)).to_have_count(2)
    assert box(menu_row(page, n[1]))["x"] > box(menu_row(page, n[3]))["x"]

    coduck.ok(repo.worktree, "projects", "add", DOCS, "reviews", n[4])

    expect_layout(menu_section(page, "open"), [(DOCS, [n[1], n[2], n[4]]), n[3]], menu=True, in_order=False)
    expect_layout(section(page, "open"), [(DOCS, [n[1], n[2], n[4]]), n[3]], in_order=False)
    expect(panel(page)).to_be_visible()

    menu_row(page, n[2]).click()

    expect(rp.head(page).locator("[data-cd=top-title]")).to_contain_text("Add second")
    assert urlsplit(page.url).path == f"/reviews/{n[2]}"
    expect(panel(page)).to_have_count(0)

    page.locator("[data-cd=menu]").click()

    expect_layout(menu_section(page, "open"), [(DOCS, [n[1], n[2], n[4]]), n[3]], menu=True, in_order=False)
    expect_layout(menu_section(page, "ready"), readied, menu=True, in_order=False)
    expect(menu_row(page, n[2])).to_have_attribute("aria-current", "page")
