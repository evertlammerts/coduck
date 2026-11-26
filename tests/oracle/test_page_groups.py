"""Rule 60: the reviews of one project stand together as a group in each section of the list page that holds two or
more of them, and in the reviews menu's panel, driven through the page's data-rl test hooks."""

import re
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
from conftest import AGENT

HOUR = 3600
DAY = 24 * HOUR
DOCS = "duck-docs"
LIST = "redline-list"
LONE = "lone-effort"

expect.set_options(timeout=10_000)

ROWS = "[data-rl=row]"
GROUPS = "[data-rl=project-group]"
MENU_ROWS = "[data-rl=menu-row]"
MENU_GROUPS = "[data-rl=menu-project-group]"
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
    return page.locator(f"[data-rl=section][data-section={name}]")


def group(page, name: str, project: str):
    return section(page, name).locator(f'{GROUPS}[data-project="{project}"]')


def row(page, review: str):
    return page.locator(f'[data-rl=row][data-review="{review}"]')


def panel(page):
    return page.locator("[data-rl=menu-panel]")


def menu_section(page, name: str):
    return panel(page).locator(f"[data-rl=menu-group][data-group={name}]")


def menu_row(page, review: str):
    return panel(page).locator(f'[data-rl=menu-row][data-review="{review}"]')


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


def opened(repo, redline, note, name: str, project: str | None = None, title: str | None = None, when: int | None = None) -> Path:
    """Opens a review of a new branch from main named name, in the project given, and returns its worktree; with
    when, in seconds since the epoch, the branch's commit is dated then."""
    path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
    if when is not None:
        g.restamp(path, when)
    redline.ok(path, "open", *(("-p", project) if project else ()), note(f"# {title or f'Add {name}'}\n"))
    return path


def last_write_at(repo, number: int, when: int) -> None:
    """Makes the review's last write look as if it was made at when, in seconds since the epoch."""
    g.rewrite_review(repo.root, number, g.read_review(repo.root, number).review, when=when)


def finished_at(repo, number: int, when: int) -> None:
    """Makes a finished review look as if it finished at when, in seconds since the epoch."""
    record = g.read_review(repo.root, number).review
    g.rewrite_review(repo.root, number, record | {"finished": datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")})


def test_a_projects_reviews_form_a_group_in_their_section(repo, redline, server, note, page, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    redline.ok(repo.worktree, "open", "-p", DOCS, note(g.DESCRIPTION))
    opened(repo, redline, note, "approved", DOCS)
    opened(repo, redline, note, "listed", LIST)
    redline.ok(other.worktree, "open", "-p", LIST, note("# Change the other repo\n"))
    opened(repo, redline, note, "loose")
    ready = {n: opened(repo, redline, note, name, project) for n, name, project in ((5, "ready", DOCS), (6, "also-ready", DOCS), (7, "ready-alone", None))}
    for name, project in (("finished", DOCS), ("also-finished", DOCS), ("finished-listed", LIST), ("finished-alone", None)):
        opened(repo, redline, note, name, project)
    for number in (2, 3):
        server.post_all(repo.name, number, "approve").expect_ok()
    server.post_all(other.name, 1, "approve").expect_ok()
    for number, path in ready.items():
        server.post_all(repo.name, number, "approve").expect_ok()
        redline.ok(path, "ready")
    for number in (8, 9, 10, 11):
        server.done(repo.name, number).expect_ok()

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/2"]), (LIST, ["demo/3", "other/1"]), "demo/4"], in_order=False)
    expect_layout(section(page, "ready"), [(DOCS, ["demo/5", "demo/6"]), "demo/7"], in_order=False)
    expect_layout(section(page, "done"), [(DOCS, ["demo/8", "demo/9"]), "demo/10", "demo/11"], in_order=False)
    for name, count in (("open", "5 reviews"), ("ready", "3 reviews"), ("done", "4 reviews")):
        expect(section(page, name).locator(".lsec-h")).to_contain_text(count)
    for name, project, new in (("open", DOCS, "1 new for you"), ("open", LIST, None), ("ready", DOCS, "2 new for you"), ("done", DOCS, None)):
        heading = group(page, name, project).locator("[data-rl=group-heading]")
        chip = heading.locator("[data-rl=project-link]")
        expect(chip).to_have_text(project)
        expect(chip).to_have_attribute("href", f"/?project={project}")
        expect(heading.locator("[data-rl=group-count]")).to_have_text("2 reviews")
        if new:
            expect(heading.locator("[data-rl=group-new]")).to_be_visible()
            expect(heading.locator("[data-rl=group-new]")).to_have_text(new)
        else:
            expect(heading.locator("[data-rl=group-new]")).to_be_hidden()
        expect(group(page, name, project).locator("[data-rl=project-link]")).to_have_count(1)
        first = group(page, name, project).locator(ROWS).first
        assert heading.evaluate("(heading, first) => Boolean(heading.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING)", first.element_handle())
    grouped = row(page, "demo/1")
    for text in (g.TITLE, "#1", "demo", "feature", "main"):
        expect(grouped).to_contain_text(text)
    expect(grouped.locator("[data-rl=author]")).to_have_text(AGENT)
    expect(grouped.locator("[data-rl=status]")).to_have_attribute("data-status", "needs-input")
    expect(grouped.locator("[data-rl=new-mark]")).to_have_attribute("data-reason", "unreviewed")
    expect(row(page, "demo/2").locator("[data-rl=status]")).to_have_attribute("data-status", "approved")
    expect(row(page, "demo/8")).to_contain_text("Done")
    for review in ("demo/1", "demo/2", "demo/3", "other/1", "demo/5", "demo/6", "demo/8", "demo/9"):
        expect(row(page, review).locator("[data-rl=project-link]")).to_have_count(0)
    expect(row(page, "demo/10").locator("[data-rl=project-link]")).to_have_attribute("href", f"/?project={LIST}")
    for inside, loose in (("demo/1", "demo/4"), ("demo/5", "demo/7"), ("demo/8", "demo/11")):
        assert box(row(page, inside))["x"] > box(row(page, loose))["x"]

    heading = group(page, "open", DOCS).locator("[data-rl=group-heading]")
    heading.click(position={"x": box(heading)["width"] - 4, "y": box(heading)["height"] / 2})
    page.wait_for_timeout(300)

    assert page.url == server.url("/")

    heading.locator("[data-rl=project-link]").click()

    expect(page).to_have_url(server.url(f"/?project={DOCS}"))
    expect_layout(section(page, "open"), ["demo/1", "demo/2"], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)
    expect(row(page, "demo/2").locator("[data-rl=project-link]")).to_have_count(1)

    row(page, "demo/2").locator("[data-rl=author]").click()

    expect(page).to_have_url(server.url(f"/r/{repo.name}/2"))


def test_a_group_stands_where_its_newest_review_would(repo, redline, server, note, page):
    now = int(time.time())
    # Open, the latest activity first: demo/3 an hour ago, demo/1 two hours ago, demo/5 three, and so on.
    hours = {1: (None, 2), 2: (DOCS, 4), 3: (DOCS, 1), 4: (LIST, 5), 5: (LIST, 3), 6: (None, 6), 7: (DOCS, 7)}
    for number, (project, ago) in hours.items():
        opened(repo, redline, note, f"open-{number}", project, when=now - ago * HOUR)
        last_write_at(repo, number, now - ago * HOUR)
    # Done, the newest finished first: demo/9 a day ago, demo/8 two days ago, demo/11 two and a half, demo/10 three.
    finished = {8: (DOCS, 2 * DAY), 9: (None, DAY), 10: (DOCS, 3 * DAY), 11: (None, 2 * DAY + 12 * HOUR)}
    for number, (project, ago) in finished.items():
        opened(repo, redline, note, f"done-{number}", project)
        server.done(repo.name, number).expect_ok()
        finished_at(repo, number, now - ago)

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, ["demo/3", "demo/2", "demo/7"]), "demo/1", (LIST, ["demo/5", "demo/4"]), "demo/6"])
    expect_layout(section(page, "done"), ["demo/9", (DOCS, ["demo/8", "demo/10"]), "demo/11"])


def test_one_review_of_a_project_is_no_group(repo, redline, server, note, page):
    opened(repo, redline, note, "alone", LONE)
    spread = [opened(repo, redline, note, f"spread-{n}", LIST) for n in (2, 3, 4)]
    for n in (5, 6, 7):
        opened(repo, redline, note, f"docs-{n}", DOCS)
    for n in (8, 9):
        opened(repo, redline, note, f"plain-{n}")
    server.post_all(repo.name, 3, "approve").expect_ok()
    redline.ok(spread[1], "ready")
    for number in (4, 7):
        server.done(repo.name, number).expect_ok()

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, ["demo/5", "demo/6"]), "demo/1", "demo/2", "demo/8", "demo/9"], in_order=False)
    expect_layout(section(page, "ready"), ["demo/3"])
    expect_layout(section(page, "done"), ["demo/4", "demo/7"], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(1)
    for review, project in (("demo/1", LONE), ("demo/2", LIST), ("demo/3", LIST), ("demo/4", LIST), ("demo/7", DOCS)):
        expect(row(page, review).locator("[data-rl=project-link]")).to_have_attribute("href", f"/?project={project}")
    for review in ("demo/8", "demo/9"):
        expect(row(page, review).locator("[data-rl=project-link]")).to_have_count(0)
    assert box(row(page, "demo/1"))["x"] == box(row(page, "demo/8"))["x"]


def test_filters_keep_groups_of_two_or_more(repo, redline, server, note, page, tmp_path):
    now = int(time.time())
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    opened(repo, redline, note, "install-guide", DOCS, "Write the install guide")
    opened(repo, redline, note, "upgrade-guide", DOCS, "Write the upgrade guide")
    redline.ok(other.worktree, "open", "-p", DOCS, note("# Draw the API diagram\n"))
    opened(repo, redline, note, "plain")
    for number, name, days in ((4, "recent", 2), (5, "older", 20)):
        opened(repo, redline, note, name, DOCS)
        server.done(repo.name, number).expect_ok()
        finished_at(repo, number, now - days * DAY)
    text = page.locator("[data-rl=filter-text]")
    repos = page.locator("[data-rl=filter-repo]")
    count = group(page, "open", DOCS).locator("[data-rl=group-count]")

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/2", "other/1"]), "demo/3"], in_order=False)
    expect(count).to_have_text("3 reviews")
    expect_layout(section(page, "done"), ["demo/4"])
    expect(row(page, "demo/4").locator("[data-rl=project-link]")).to_have_count(1)

    page.locator("[data-rl=done-window] [data-window='30']").click()

    expect_layout(section(page, "done"), [(DOCS, ["demo/4", "demo/5"])])

    text.fill("guide")

    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/2"])], in_order=False)
    expect(count).to_have_text("2 reviews")
    expect(group(page, "open", DOCS).locator("[data-rl=group-new]")).to_have_text("2 new for you")
    expect_layout(section(page, "done"), [])

    text.fill("install")

    expect_layout(section(page, "open"), ["demo/1"])
    expect(page.locator(GROUPS)).to_have_count(0)
    expect(row(page, "demo/1").locator("[data-rl=project-link]")).to_have_count(1)

    text.fill("")
    repos.select_option("other")

    expect_layout(section(page, "open"), ["other/1"])
    expect(row(page, "other/1").locator("[data-rl=project-link]")).to_have_count(1)

    repos.select_option("demo")

    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/2"]), "demo/3"], in_order=False)
    expect_layout(section(page, "done"), [(DOCS, ["demo/4", "demo/5"])])

    page.goto(server.url(f"/?project={DOCS}"))

    expect_layout(section(page, "open"), ["demo/1", "demo/2", "other/1"], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)
    for review in ("demo/1", "demo/2", "other/1"):
        expect(row(page, review).locator("[data-rl=project-link]")).to_have_count(1)
    expect_layout(section(page, "done"), ["demo/4"])

    page.locator("[data-rl=done-window] [data-window='30']").click()

    expect_layout(section(page, "done"), ["demo/4", "demo/5"])
    expect(page.locator(GROUPS)).to_have_count(0)


def test_a_changed_project_shows_after_the_list_is_shown_again(repo, redline, server, note, page):
    now = int(time.time())
    # The reviewer's reply to demo/1 below keeps it the latest active, so that the order of the rows stays.
    for number, name, project in ((1, "first", DOCS), (2, "second", DOCS), (3, "third", None)):
        opened(repo, redline, note, name, project, when=now - number * HOUR)
        last_write_at(repo, number, now - number * HOUR)
    bar = page.locator("[data-rl=list-changed]")
    heading = group(page, "open", DOCS).locator("[data-rl=group-heading]")
    show = page.locator("[data-rl=list-show]")

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/2"]), "demo/3"], in_order=False)
    expect(heading.locator("[data-rl=group-new]")).to_have_text("2 new for you")

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Looks good so far.")

    expect(row(page, "demo/1").locator("[data-rl=new-mark]")).to_be_hidden()
    expect(heading.locator("[data-rl=group-new]")).to_have_text("1 new for you")
    expect(bar).to_be_hidden()

    redline.ok(repo.worktree, "project", "-r", "3", DOCS)

    expect(bar).to_be_visible()
    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/2"]), "demo/3"], in_order=False)
    expect(heading.locator("[data-rl=group-count]")).to_have_text("2 reviews")

    show.click()

    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/2", "demo/3"])], in_order=False)
    expect(heading.locator("[data-rl=group-count]")).to_have_text("3 reviews")
    expect(heading.locator("[data-rl=group-new]")).to_have_text("2 new for you")
    expect(bar).to_be_hidden()

    redline.ok(repo.worktree, "project", "-r", "2", "-d")

    expect(bar).to_be_visible()
    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/2", "demo/3"])], in_order=False)

    show.click()

    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/3"]), "demo/2"], in_order=False)
    expect(row(page, "demo/2").locator("[data-rl=project-link]")).to_have_count(0)

    redline.ok(repo.worktree, "project", "-r", "1", "-d")

    expect(bar).to_be_visible()
    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/3"]), "demo/2"], in_order=False)

    show.click()

    expect_layout(section(page, "open"), ["demo/1", "demo/2", "demo/3"], in_order=False)
    expect(page.locator(GROUPS)).to_have_count(0)
    expect(row(page, "demo/3").locator("[data-rl=project-link]")).to_have_attribute("href", f"/?project={DOCS}")


def test_the_bar_compares_the_list_as_drawn(repo, redline, server, note, page):
    now = int(time.time())
    # Open, the latest activity first: demo/1 an hour ago, the loose demo/2 two hours ago, demo/3 three.
    paths = {}
    for number, name, project in ((1, "first", DOCS), (2, "loose", None), (3, "second", DOCS)):
        paths[number] = opened(repo, redline, note, name, project, when=now - number * HOUR)
        last_write_at(repo, number, now - number * HOUR)
    bar = page.locator("[data-rl=list-changed]")
    unread = row(page, "demo/3").locator("[data-rl=unread]")

    page.goto(server.url("/"))

    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/3"]), "demo/2"])
    expect(unread).to_have_text(re.compile(r"^\d+ new$"))
    seen = unread.text_content()

    # demo/3 now comes before demo/2 in the order, which its group draws already.
    g.commit_files(paths[3], {"more.txt": "more\n"}, "Add more", when=now - 90 * 60)

    expect(unread).not_to_have_text(seen)
    expect(bar).to_be_hidden()
    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/3"]), "demo/2"])

    g.commit_files(paths[2], {"more.txt": "more\n"}, "Add more", when=now - 60)

    expect(bar).to_be_visible()
    expect_layout(section(page, "open"), [(DOCS, ["demo/1", "demo/3"]), "demo/2"])

    page.locator("[data-rl=list-show]").click()

    expect_layout(section(page, "open"), ["demo/2", (DOCS, ["demo/1", "demo/3"])])
    expect(bar).to_be_hidden()


def test_the_menu_groups_a_projects_reviews(repo, redline, server, note, page, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    for name, project in (("first", DOCS), ("second", DOCS), ("plain", None), ("alone", LONE)):
        opened(repo, redline, note, name, project)
    ready = {5: opened(repo, redline, note, "listed", LIST), 6: opened(repo, redline, note, "docs-ready", DOCS)}
    redline.ok(other.worktree, "open", "-p", LIST, note("# Change the other repo\n"))
    opened(repo, redline, note, "finished", DOCS)
    for number, path in ready.items():
        server.post_all(repo.name, number, "approve").expect_ok()
        redline.ok(path, "ready")
    server.post_all(other.name, 1, "approve").expect_ok()
    redline.ok(other.worktree, "ready")
    server.done(repo.name, 7).expect_ok()
    opening = [(DOCS, ["demo/1", "demo/2"]), "demo/3", "demo/4"]
    readied = [(LIST, ["demo/5", "other/1"]), "demo/6"]

    page.goto(server.url("/"))
    expect_layout(section(page, "ready"), readied, in_order=False)
    page.locator("[data-rl=menu]").click()

    expect_layout(menu_section(page, "open"), opening, menu=True, in_order=False)
    expect_layout(menu_section(page, "ready"), readied, menu=True, in_order=False)
    for name, count in (("open", "4"), ("ready", "3")):
        expect(menu_section(page, name).locator("[data-rl=menu-count]")).to_have_text(count)
        assert layout(menu_section(page, name), menu=True) == layout(section(page, name))
    heading = panel(page).locator(f'{MENU_GROUPS}[data-project="{LIST}"] [data-rl=menu-project-heading]')
    expect(heading).to_have_text(LIST)
    assert heading.evaluate("(el) => !el.closest('a, button, [data-act]')")
    expect(panel(page).locator(MENU_GROUPS)).to_have_count(2)
    assert box(menu_row(page, "demo/1"))["x"] > box(menu_row(page, "demo/3"))["x"]

    redline.ok(repo.worktree, "project", "-r", "4", DOCS)

    expect_layout(menu_section(page, "open"), [(DOCS, ["demo/1", "demo/2", "demo/4"]), "demo/3"], menu=True, in_order=False)
    expect(page.locator("[data-rl=list-changed]")).to_be_visible()
    expect_layout(section(page, "open"), opening, in_order=False)

    menu_row(page, "demo/2").click()

    expect(page.locator(".prhead h1")).to_contain_text("Add second")
    assert urlsplit(page.url).path == f"/r/{repo.name}/2"
    expect(panel(page)).to_have_count(0)

    page.locator("[data-rl=menu]").click()

    expect_layout(menu_section(page, "open"), [(DOCS, ["demo/1", "demo/2", "demo/4"]), "demo/3"], menu=True, in_order=False)
    expect_layout(menu_section(page, "ready"), readied, menu=True, in_order=False)
    expect(menu_row(page, "demo/2")).to_have_attribute("aria-current", "page")
