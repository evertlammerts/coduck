"""Rules 19, 20, 42, 43, 53, 59 and 181: the list page, its rows under the states Open, Done and All of its bar, and the
author on its rows, which it draws
again in place on every change, the projects that name a review, what the page marks as new since the reviewer last
looked, whoever of the agents wrote it, and the session that posted a message for the reviewer, driven through the
page's data-cd test hooks."""

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import pagefixtures as pf
import reviewcases as rc
import reviewpage as rp
import statefixtures as sf
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, git_config

TROUBLESHOOTING = (21, 22)
HOUR = 3600
DAY = 24 * HOUR
SESSION = "names-worker"
# An agent is its robot icon, whose title says Agent; no word stands beside its name.
AGENT_ICON = '[title="Agent"]'
OTHER = "tasks-worker"
LIST = "3-review-list"
DOCS = "4-duck-docs"
ENDED = "5-old-effort"
PROJECTS = {
    f"projects/{LIST}.md": sf.project("Review list"),
    f"projects/{DOCS}.md": sf.project("Duck docs"),
    f"projects/{ENDED}.md": sf.project("Old effort"),
}

expect.set_options(timeout=10_000)

REVIEWS = "(rows) => rows.map((row) => row.dataset.review)"
FOLLOWS = "([first, then]) => Boolean(first.compareDocumentPosition(then) & Node.DOCUMENT_POSITION_FOLLOWING)"
HIDDEN = """
window.hiddenForTest = true;
Object.defineProperty(document, "hidden", { configurable: true, get: () => window.hiddenForTest });
Object.defineProperty(document, "visibilityState", { configurable: true, get: () => (window.hiddenForTest ? "hidden" : "visible") });
"""
SHOWN = "() => { window.hiddenForTest = false; document.dispatchEvent(new Event('visibilitychange')); }"
REACHABLE = """(selector) => {
  const el = document.querySelector(selector);
  const box = el.getBoundingClientRect();
  return el.contains(document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2));
}"""
CORRUPT = """(opening) => {
  for (const key of Object.keys(localStorage)) if (key.includes(opening)) localStorage.setItem(key, '{"version": "zzz", "head": 7}');
}"""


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
    return browser.new_page(viewport={"width": 1400, "height": 900})


def until(check, timeout: float = 10):
    deadline = time.monotonic() + timeout
    while not (value := check()):
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        time.sleep(0.1)
    return value


def pumped(page, check, timeout: float = 10) -> None:
    """Waits until check holds while letting the page run, so that its routed requests reach their handlers."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        page.wait_for_timeout(100)


def section(page, name: str):
    return page.locator(f"[data-cd=section][data-section={name}]")


def state_button(page, value: str):
    return pf.bar(page, "reviews").locator(f'[data-cd=bar-state][data-value="{value}"]')


def row(page, review: str):
    return page.locator(f'[data-cd=row][data-review="{review}"]')


def expect_rows(scope, expected: list[str] | set[str]) -> None:
    """Waits until the scope shows a row for exactly the reviews expected, in their order when they are a list."""
    deadline = time.monotonic() + 10
    while True:
        found = scope.locator("[data-cd=row]").evaluate_all(REVIEWS)
        if (found if isinstance(expected, list) else sorted(found)) == (expected if isinstance(expected, list) else sorted(expected)):
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows are {found}, not {expected}")
        time.sleep(0.1)


def follows(page, first, then) -> bool:
    return page.evaluate(FOLLOWS, [first.element_handle(), then.element_handle()])


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def iso(when: int) -> str:
    return datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")


def id_of(name: str) -> str:
    """The id of a review, the number its name starts with, or what follows the product of a review named by its
    branch, rule 478."""
    return name.partition(":")[2] or name.split("-", 1)[0]


def finished_at(isolated, name: str, when: int) -> None:
    """Makes a finished review look as if it finished at when, in seconds since the epoch."""
    g.rewrite_review(rp.store(isolated), name, rp.kept(isolated, name).review | {"finished": iso(when)})


def aged_branch(repo, name: str, when: int) -> Path:
    """A new branch from main in a worktree of its own, with one commit made at when."""
    path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
    g.restamp(path, when)
    return path


def opening_of(isolated, name: str) -> str:
    """The version of the commit that opened the review, which the page keeps what it showed under."""
    return g.version_of(rp.store(isolated), g.history(rp.store(isolated), g.review_ref(name))[-1])


def test_list_follows_changes_in_place_and_keeps_the_cursor(repo, coduck, server, note, page, browser):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.act_ok(name, "direct", "reply", thread="conversation", body="Over to you.")
    badge = page.locator("[data-cd=menu] [data-cd=new-badge]")
    unread = row(page, name).locator("[data-cd=unread]")
    mark = row(page, name).locator("[data-cd=new-mark]")
    page.goto(server.url("/reviews"))
    expect_rows(section(page, "rest"), [name])
    expect(badge).to_have_attribute("data-count", "0")
    expect(unread).to_contain_text("2 new")
    expect(mark).to_be_hidden()
    page.evaluate("() => { window.keptAcrossPolls = true; }")
    page.keyboard.press("j")
    expect(row(page, name)).to_have_attribute("aria-current", "true")

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Done, have a look."))

    expect(mark).to_be_visible()
    expect(mark).to_have_attribute("data-reason", "messages")
    expect(page).to_have_title("(1) Reviews: CoDuck")
    expect(badge).to_have_attribute("data-count", "1")
    expect(unread).to_contain_text("3 new")

    server.post_all(name, "approve").expect_ok()
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")

    expect_rows(section(page, "rest"), [name])
    expect(section(page, "ready")).to_have_count(0)
    expect(mark).to_have_attribute("data-reason", "ready")
    expect(row(page, name)).to_have_attribute("aria-current", "true")
    assert page.evaluate(REACHABLE, "[data-cd=list-search]")
    assert page.evaluate(REACHABLE, "[data-cd=row]")

    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    added = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))

    expect_rows(section(page, "rest"), {added, name})
    expect(badge).to_have_attribute("data-count", "2")
    expect(row(page, name)).to_have_attribute("aria-current", "true")
    assert page.evaluate("() => window.keptAcrossPolls") is True

    profile = browser.new_context(viewport={"width": 1400, "height": 900})
    profile.add_init_script(HIDDEN)
    hidden = profile.new_page()
    hidden.goto(server.url("/reviews"))
    expect_rows(section(hidden, "rest"), {name, added})
    expect(hidden).to_have_title("(2) Reviews: CoDuck")

    server.act_ok(name, "direct", "reply", thread="conversation", body="Thanks, one more question.", needsInput=True)

    expect_rows(section(page, "rest"), {name, added})
    expect(mark).to_be_hidden()
    expect(row(page, added).locator("[data-cd=new-mark]")).to_be_visible()
    expect(page).to_have_title("(1) Reviews: CoDuck")
    expect(hidden).to_have_title("(1) Reviews: CoDuck")

    hidden.evaluate(SHOWN)

    expect_rows(section(hidden, "rest"), {name, added})
    expect(section(hidden, "ready")).to_have_count(0)


def test_open_holds_the_ready_reviews_and_done_shows_the_finished(repo, coduck, server, note, page, isolated, tmp_path):
    rp.seeded(isolated, PROJECTS)
    store = rp.store(isolated)
    now = int(time.time())
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    g.restamp(other.worktree, now - 8 * DAY)
    # A review's activity is the newest time among its commits, so the open itself is dated eight days ago, rule 358.
    eight_days_ago = f"@{now - 8 * DAY} +0000"
    elsewhere = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n"), env={"GIT_AUTHOR_DATE": eight_days_ago, "GIT_COMMITTER_DATE": eight_days_ago}))
    g.rewrite_review(store, elsewhere, rp.kept(isolated, elsewhere).review | {"opened": iso(now - 8 * DAY)}, when=now - 8 * DAY)
    g.restamp(repo.worktree, now - HOUR)
    first = coduck.opened(coduck(repo.worktree, "review", "new", "-i", LIST, note(g.DESCRIPTION)))
    later, third_path = aged_branch(repo, "second", now - HOUR), aged_branch(repo, "third", now - HOUR)
    second = coduck.opened(coduck(later, "review", "new", note("# Add second\n")))
    third = coduck.opened(coduck(third_path, "review", "new", note("# Add third\n")))
    # Done: the other repo's third finished a day ago, the fourth three days ago, the fifth twenty days ago.
    done = {}
    for name, days in (("fourth", 3), ("fifth", 20)):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        done[name] = coduck.opened(coduck(path, "review", "new", note(f"# Add {name}\n")))
        server.done(done[name]).expect_ok()
        finished_at(isolated, done[name], now - days * DAY)
    sixth_path = aged_branch(repo, "sixth", now - HOUR)
    sixth = coduck.opened(coduck(sixth_path, "review", "new", note("# Add sixth\n")))
    other_second_path = aged_branch(other, "other-second", now - HOUR)
    other_second = coduck.opened(coduck(other_second_path, "review", "new", note("# Add the other second\n")))
    other_third_path = g.branch_worktree(other, "other-third", {"third.txt": "third\n"}, "Add third")
    other_third = coduck.opened(coduck(other_third_path, "review", "new", note("# Add the other third\n")))
    server.done(other_third).expect_ok()
    finished_at(isolated, other_third, now - DAY)
    # Open, the latest activity first: the second has a commit dated ten minutes ahead, the first a draft made after the
    # third was approved, and the other repo's first nothing since its opening eight days ago.
    server.post_all(third, "approve").expect_ok()
    g.wait_past(g.committer_time(store, g.review_ref(third)))
    head = g.head(repo.worktree)
    server.new_thread(first, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    server.act_ok(first, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(first, "scratch", "reply", thread="conversation", body="A drafted reply.")
    server.act_ok(second, "direct", "reply", thread="conversation", body="One more file, please.")
    g.commit_files(later, {"more.txt": "more\n"}, "Add more", when=g.committer_time(store, g.review_ref(second)) + 600)
    # Ready, the latest activity first, both after the first's draft: the other repo's second was said ready a second
    # after the sixth.
    g.wait_past(g.committer_time(store, g.review_ref(second)))
    server.post_all(sixth, "approve").expect_ok()
    g.pushed(sixth_path)
    coduck.ok(sixth_path, "review", "ready")
    g.wait_past(g.committer_time(store, g.review_ref(sixth)))
    server.post_all(other_second, "approve").expect_ok()
    g.pushed(other_second_path)
    coduck.ok(other_second_path, "review", "ready")

    page.goto(server.url("/reviews"))

    expect_rows(section(page, "rest"), [second, other_second, sixth, first, third, elsewhere])
    assert page.locator("[data-cd=section]").evaluate_all("(found) => found.map((s) => s.dataset.section)") == ["starred", "rest"]
    for value, n in (("open", 6), ("done", 3), ("all", 9)):
        expect(state_button(page, value)).to_have_attribute("data-n", str(n))
    first_row = row(page, first)
    for text in (g.TITLE, "feature", "main", "1 open thread", "1 draft", "1 pending edit"):
        expect(first_row).to_contain_text(text)
    expect(first_row.locator("[data-cd=num]")).to_have_text(id_of(first))
    expect(first_row.locator("[data-cd=author]")).to_have_text(AGENT)
    expect(first_row.locator("[data-cd=project-ref]")).to_have_attribute("href", f"/projects/{LIST}")
    expect(first_row.locator("[data-cd=idle]")).to_have_count(0)
    expect(row(page, elsewhere).locator("[data-cd=idle]")).to_have_count(1)
    states = dict.fromkeys((first, second, elsewhere), "needs-input") | {third: "approved", other_second: "ready", sixth: "ready"}
    for review, state in states.items():
        expect(row(page, review).locator("[data-cd=status]")).to_have_attribute("data-status", state)
    marks = {first: "drafts", second: "commits", elsewhere: "unreviewed", other_second: "ready", sixth: "ready"}
    for review, reason in marks.items():
        expect(row(page, review).locator("[data-cd=new-mark]")).to_have_attribute("data-reason", reason)
    expect(row(page, third).locator("[data-cd=new-mark]")).to_be_hidden()
    # Past the second of the other repo's ready, so that the reply comes after it and no tie is left to the names.
    g.wait_past(g.committer_time(store, g.review_ref(other_second)))

    coduck.ok(other.worktree, "review", "reply", "conversation", note("Back at it."))

    expect(row(page, elsewhere).locator("[data-cd=idle]")).to_have_count(0)
    expect_rows(section(page, "rest"), [second, elsewhere, other_second, sixth, first, third])

    state_button(page, "done").click()

    expect_rows(section(page, "rest"), {other_third, done["fourth"], done["fifth"]})
    for review in (done["fourth"], other_third):
        expect(row(page, review)).to_contain_text("Done")
        expect(row(page, review).locator("[data-cd=status], [data-cd=new-mark]")).to_have_count(0)


def test_done_shows_every_finished_review_and_the_done_window_is_not_read(repo, coduck, server, note, page, isolated):
    now = int(time.time())
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    n: dict[int, str] = {}
    days_since = {2: 10, 3: 2, 4: 200, 5: 20, 6: 60}
    for number, days in days_since.items():
        path = g.branch_worktree(repo, f"done-{number}", {f"done-{number}.txt": "done\n"}, f"Add done {number}")
        n[number] = coduck.opened(coduck(path, "review", "new", note(f"# Finish part {number}\n")))
        server.done(n[number]).expect_ok()
        finished_at(isolated, n[number], now - days * DAY)
    rows = section(page, "rest")
    every = {n[3], n[2], n[5], n[6], n[4]}

    page.goto(server.url("/reviews"))

    expect_rows(rows, [first])
    expect(page.locator("[data-cd=done-window]")).to_have_count(0)

    state_button(page, "done").click()

    expect_rows(rows, every)
    assert query(page) == {"state": ["done"]}

    page.reload()

    expect_rows(rows, every)

    for address in ("/reviews?done=30", "/reviews?done=all", "/reviews?done=14"):
        page.goto(server.url(address))

        expect_rows(rows, [first])
        expect(state_button(page, "open")).to_have_attribute("aria-pressed", "true")


def test_text_filter_finds_finished_reviews_and_survives_a_reload(repo, coduck, server, note, page, isolated, tmp_path):
    rp.seeded(isolated, PROJECTS)
    now = int(time.time())
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    first = coduck.opened(coduck(repo.worktree, "review", "new", "-i", LIST, note(g.DESCRIPTION)))
    fifth = g.branch_worktree(repo, "fifth-note", {"notes.txt": g.NOTES + "epsilon\n"}, "Add a fifth note")
    finished = coduck.opened(coduck(fifth, "review", "new", note("# Add a fifth note\n")))
    server.done(finished).expect_ok()
    finished_at(isolated, finished, now - 200 * DAY)
    tidy = g.branch_worktree(repo, "cleanup-pass", {"calc.py": g.CALC.replace("result = []", "result = list()")}, "Tidy the calculator")
    tidied = coduck.opened(coduck(tidy, "review", "new", note("# Tidy the calculator\n")))
    elsewhere = coduck.opened(coduck(other.worktree, "review", "new", "-i", DOCS, note("# Change the other repo\n")))
    text = page.locator("[data-cd=list-search]")

    page.goto(server.url("/reviews"))

    expect_rows(page, {first, tidied, elsewhere})

    text.fill("FIFTH")

    expect_rows(page, set())
    expect(state_button(page, "done")).to_have_attribute("data-n", "1")

    state_button(page, "done").click()

    expect_rows(page, {finished})
    assert query(page) == {"q": ["FIFTH"], "state": ["done"]}

    page.reload()

    expect(text).to_have_value("FIFTH")
    expect_rows(page, {finished})
    state_button(page, "all").click()

    # The words find a project by its title, as the row shows it.
    for words, found in (
        ("calculator edit", {first}),
        ("cleanup", {tidied}),
        ("duck docs", {elsewhere}),
        ("review list GUIDE", {first}),
        ("other", {elsewhere}),
        ("cleanup-pass", {tidied}),
        (AGENT, {first, finished, tidied, elsewhere}),
        ("main", set()),
    ):
        text.fill(words)

        expect_rows(page, found)

    text.fill("")

    expect_rows(page, {first, finished, tidied, elsewhere})

    state_button(page, "open").click()

    expect_rows(page, {first, tidied, elsewhere})


def test_the_project_facet_offers_a_finished_reviews_project_and_keeps_its_choice(repo, coduck, server, note, page, isolated, tmp_path):
    rp.seeded(isolated, PROJECTS)
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    first = coduck.opened(coduck(repo.worktree, "review", "new", "-i", LIST, note(g.DESCRIPTION)))
    opened = {}
    for name, project in (("docs", DOCS), ("plain", None)):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        opened[name] = coduck.opened(coduck(path, "review", "new", *(("-i", project) if project else ()), note(f"# Add {name}\n")))
    elsewhere = coduck.opened(coduck(other.worktree, "review", "new", "-i", LIST, note("# Change the other repo\n")))
    ended_path = g.branch_worktree(other, "ended", {"ended.txt": "ended\n"}, "Add ended")
    ended = coduck.opened(coduck(ended_path, "review", "new", "-i", ENDED, note("# An effort that ended\n")))
    server.done(ended).expect_ok()

    page.goto(server.url("/reviews?state=all"))

    expect_rows(page, {first, opened["docs"], opened["plain"], elsewhere, ended})
    pf.expect_facet(page, "project", [(LIST, 2), (DOCS, 1), (ENDED, 1), ("none", 1)])

    state_button(page, "open").click()

    pf.expect_facet(page, "project", [(LIST, 2), (DOCS, 1), ("none", 1)])

    pf.facet_value(page, "project", LIST).click()

    expect_rows(page, {first, elsewhere})
    assert query(page) == {"project": [LIST]}

    page.reload()

    expect_rows(page, {first, elsewhere})
    assert pf.chosen(page, "project") == [LIST]
    expect(pf.facet_value(page, "project", LIST)).to_contain_text("Review list")

    page.goto(server.url(f"/reviews?project={DOCS}"))

    expect_rows(page, {opened["docs"]})
    assert pf.chosen(page, "project") == [DOCS]
    expect(pf.facet_value(page, "project", DOCS)).to_contain_text("Duck docs")


def test_a_project_link_opens_the_projects_page(repo, coduck, server, note, page, isolated, tmp_path):
    rp.seeded(isolated, PROJECTS)
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    first = coduck.opened(coduck(repo.worktree, "review", "new", "-i", LIST, note(g.DESCRIPTION)))
    done_path = g.branch_worktree(repo, "done", {"done.txt": "done\n"}, "Add done")
    finished = coduck.opened(coduck(done_path, "review", "new", "-i", LIST, note("# A finished part\n")))
    server.done(finished).expect_ok()
    docs = g.branch_worktree(repo, "docs", {"docs.txt": "docs\n"}, "Add docs")
    documented = coduck.opened(coduck(docs, "review", "new", "-i", DOCS, note("# Write the docs\n")))
    elsewhere = coduck.opened(coduck(other.worktree, "review", "new", "-i", LIST, note("# Change the other repo\n")))
    project_page = server.url(f"/projects/{LIST}")

    page.goto(server.url("/reviews"))

    expect_rows(page, {first, documented, elsewhere})

    state_button(page, "all").click()

    expect_rows(page, {first, finished, documented, elsewhere})
    link = row(page, finished).locator("[data-cd=project-ref]")
    expect(link).to_have_attribute("href", f"/projects/{LIST}")

    link.click()

    expect(page).to_have_url(project_page)

    page.goto(server.url(f"/reviews/{elsewhere}"))
    rp.holder(page, "project", LIST).locator("[data-cd=project-ref]").click()

    expect(page).to_have_url(project_page)


def test_badge_counts_what_is_new(repo, coduck, server, start_server, note, page, tmp_path):
    now = int(time.time())
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    waiting = aged_branch(repo, "waiting", now - HOUR)
    waited = coduck.opened(coduck(waiting, "review", "new", note("# Wait for the agent\n")))
    server.act_ok(waited, "direct", "reply", thread="conversation", body="Over to you.")
    done = g.branch_worktree(repo, "done", {"done.txt": "done\n"}, "Add done")
    finished = coduck.opened(coduck(done, "review", "new", note("# Done\n")))
    server.done(finished).expect_ok()
    g.restamp(other.worktree, now - HOUR)
    elsewhere = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n")))
    badge = page.locator("[data-cd=menu] [data-cd=new-badge]")

    page.goto(server.url("/reviews"))

    expect(badge).to_have_attribute("data-count", "2")
    expect(badge).to_contain_text("2")

    page.goto(server.url("/reviews?q=other"))

    expect_rows(page, {elsewhere})
    expect(badge).to_have_attribute("data-count", "2")

    page.goto(server.url(f"/reviews/{waited}"))

    expect(badge).to_have_attribute("data-count", "2")

    server.act_ok(elsewhere, "direct", "reply", thread="conversation", body="Over to you too.")

    expect(badge).to_have_attribute("data-count", "1")

    coduck.ok(waiting, "review", "reply", "conversation", note("Done, have a look."))

    expect(badge).to_have_attribute("data-count", "2")

    # A server that reads the command user in the state repository alone: the other clone's own setting, which names
    # Eva, the web user, is never read, so that review shows as any other.
    g.git(other.root, "config", "coduck.cliuser", REVIEWER)
    names_from_state = start_server(git_config({WEBUSER: REVIEWER}))
    page.goto(names_from_state.url(f"/reviews/{elsewhere}"))

    expect(rp.head(page)).to_be_visible()
    expect(page.locator(".notice.fail")).to_have_count(0)
    expect(badge).to_have_attribute("data-count", "2")

    names_from_state.act_ok(waited, "direct", "reply", thread="conversation", body="Thanks, one more thing.")

    expect(badge).to_have_attribute("data-count", "1")

    names_from_state.act_ok(waited, "scratch", "reply", thread="conversation", body="A drafted reply.")

    expect(badge).to_have_attribute("data-count", "2")


def stored(page, opening: str) -> list[str]:
    """The values the page keeps in the browser's local storage under a key that names the opening version."""
    return [value for key, value in page.evaluate("() => Object.entries(localStorage)") if opening in key]


def test_page_keeps_what_it_showed_in_the_browser(repo, coduck, server, note, browser, page, isolated):
    store = rp.store(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first = g.head(repo.worktree)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for review."))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=first, body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It exits with 1."))
    never_opened = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second = coduck.opened(coduck(never_opened, "review", "new", note("# Add second\n")))
    opening = opening_of(isolated, name)
    unread = row(page, name).locator("[data-cd=unread]")
    control = row(page, second).locator("[data-cd=unread]")
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    commits = page.locator("[data-cd=commit-list]")

    page.goto(server.url("/reviews"))

    expect(unread).to_contain_text("4 new")

    page.goto(rp.address(server, name))

    expect(conversation).to_contain_text("Ready for review.")
    shown = g.version_of(store, g.review_ref(name))
    until(lambda: any(shown in value and first in value for value in stored(page, opening)), timeout=2.5)

    page.goto(server.url("/reviews"))

    expect(control).to_be_visible()
    expect(unread).to_have_count(0)

    coduck.ok(repo.worktree, "review", "reply", tid, note("And with 2 on a usage error."))
    pushed = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    page.reload()

    expect(unread).to_contain_text("2 new")

    page.goto(rp.address(server, name))

    expect(commits.locator(f'[data-cd=commit][data-sha="{pushed}"]')).to_have_attribute("data-new", "true")
    expect(commits.locator(f'[data-cd=commit][data-sha="{first}"]')).not_to_have_attribute("data-new", "true")
    expect(commits.locator("[data-cd=new-divider]")).to_have_count(1)
    expect(conversation.locator("[data-cd=thread-new]")).to_have_count(0)
    page.locator("[data-cd=tab][data-tab=files]").click()
    thread = page.locator(f'[data-cd=file][data-path="doc.md"] [data-cd=thread][data-thread="{tid}"]')
    expect(thread.locator("[data-cd=thread-new]")).to_have_count(1)
    expect(thread.locator("[data-cd=message-new]")).to_have_count(1)
    expect(thread.locator("[data-cd=message]", has_text="And with 2 on a usage error.").locator("[data-cd=message-new]")).to_have_count(1)

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("One more thing."))
    page.locator("[data-cd=tab][data-tab=overview]").click()

    expect(conversation).to_contain_text("One more thing.")
    latest = g.version_of(store, g.review_ref(name))
    until(lambda: any(latest in value and pushed in value for value in stored(page, opening)))

    page.reload()

    expect(conversation).to_contain_text("One more thing.")
    expect(commits.locator('[data-cd=commit][data-new="true"]')).to_have_count(0)
    expect(conversation.locator("[data-cd=thread-new]")).to_have_count(0)
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(thread).to_contain_text("And with 2 on a usage error.")
    expect(thread.locator("[data-cd=thread-new]")).to_have_count(0)

    page.goto(server.url("/reviews"))

    expect(control).to_be_visible()
    expect(unread).to_have_count(0)

    profile = browser.new_context(viewport={"width": 1400, "height": 900})
    elsewhere = profile.new_page()
    elsewhere.goto(server.url("/reviews"))

    expect(row(elsewhere, name).locator("[data-cd=unread]")).to_contain_text("7 new")

    other_tab = profile.new_page()
    other_tab.goto(rp.address(server, name))

    expect(other_tab.locator('[data-cd=thread][data-thread="conversation"]')).to_contain_text("One more thing.")
    expect(row(elsewhere, second).locator("[data-cd=unread]")).to_be_visible()
    expect(row(elsewhere, name).locator("[data-cd=unread]")).to_have_count(0)


def test_page_toasts_a_push(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first = g.head(repo.worktree)
    toast = page.locator("[data-cd=toast]")
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    commits = page.locator("[data-cd=commit-list]")
    old = commits.locator(f'[data-cd=commit][data-sha="{first}"]')
    page.goto(rp.address(server, name))
    expect(old).to_have_count(1)
    until(lambda: stored(page, opening_of(isolated, name)))
    page.reload()
    expect(old).to_have_count(1)
    expect(old).not_to_have_attribute("data-new", "true")

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for review."))

    expect(conversation).to_contain_text("Ready for review.")
    expect(toast).to_be_hidden()

    pushed = [
        g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note"),
        g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note"),
    ]

    expect(toast).to_be_visible()
    expect(toast).to_contain_text("agent pushed 2 commits")
    page.locator("[data-cd=post-all]").click()
    expect(page.locator("[role=dialog]")).to_have_count(1)

    page.locator("[data-cd=toast-show]").click()

    expect(page.locator("[role=dialog]")).to_have_count(0)

    rows = [commits.locator(f'[data-cd=commit][data-sha="{sha}"]') for sha in pushed]
    for found in rows:
        expect(found).to_have_attribute("data-new", "true")
        expect(found).to_be_in_viewport()
    expect(old).not_to_have_attribute("data-new", "true")
    divider = commits.locator("[data-cd=new-divider]")
    expect(divider).to_contain_text("New since you last looked")
    assert follows(page, old, divider)
    assert follows(page, divider, rows[0])

    page.locator("[data-cd=mode] [data-mode=direct]").click()
    composer = conversation.locator("[data-cd=composer]").last
    composer.locator("textarea").fill("Seen, thanks.")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\neta\n"}, "Add a seventh note")
    composer.locator("[data-cd=composer-submit]").click()

    expect(conversation).to_contain_text("Seen, thanks.")
    expect(toast).to_be_visible()
    expect(toast).to_contain_text("agent pushed 3 commits")

    g.git(repo.root, "update-ref", "refs/heads/feature", first)

    expect(toast).to_be_hidden()
    expect(commits.locator("[data-cd=commit]")).to_have_count(1)

    page.evaluate(CORRUPT, opening_of(isolated, name))
    page.reload()

    expect(old).to_have_count(1)
    expect(conversation).to_contain_text("Seen, thanks.")

    last = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "theta\n"}, "Add an eighth note")

    expect(toast).to_contain_text("agent pushed 1 commit")

    g.git(repo.root, "update-ref", "refs/heads/main", last)

    expect(toast).to_be_hidden()
    expect(commits.locator("[data-cd=commit]")).to_have_count(0)


def test_page_marks_what_any_agent_wrote_as_new(repo, coduck, server, note, page, isolated):
    store = rp.store(isolated)
    name = coduck.opened(coduck(repo.worktree, "-n", SESSION, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    opening = opening_of(isolated, name)
    unread = row(page, name).locator("[data-cd=unread]")
    toast = page.locator("[data-cd=toast]")
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    thread = page.locator(f'[data-cd=file][data-path="doc.md"] [data-cd=thread][data-thread="{tid}"]')

    page.goto(server.url("/reviews"))

    expect(unread).to_have_text("2 new")

    page.goto(rp.address(server, name))
    until(lambda: any(g.version_of(store, g.review_ref(name)) in value for value in stored(page, opening)))
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    head = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note")

    expect(toast).to_be_visible()
    expect(toast).to_contain_text(f"{SESSION} pushed 2 commits")

    until(lambda: any(head in value for value in stored(page, opening)))
    page.goto(server.url("/reviews"))
    expect(row(page, name)).to_be_visible()
    coduck.ok(repo.worktree, "-n", OTHER, "review", "reply", tid, note("It exits with 1."))
    coduck.ok(repo.worktree, "-n", SESSION, "review", "reply", "conversation", note("Ready for another look."))
    server.act_ok(name, "direct", "reply", thread="conversation", body="Looking now.")
    page.reload()

    expect(unread).to_have_text("2 new")

    page.goto(rp.address(server, name))
    by_session = conversation.locator("[data-cd=message]", has_text="Ready for another look.")
    by_reviewer = conversation.locator("[data-cd=message]", has_text="Looking now.")

    expect(by_session.locator("[data-cd=message-new]")).to_have_count(1)
    expect(by_session.locator(AGENT_ICON)).to_have_count(1)
    expect(by_reviewer.locator("[data-cd=message-new]")).to_have_count(0)
    expect(by_reviewer.locator(AGENT_ICON)).to_have_count(0)
    expect(conversation.locator("[data-cd=thread-new]")).to_have_count(1)

    page.locator("[data-cd=tab][data-tab=files]").click()
    by_other = thread.locator("[data-cd=message]", has_text="It exits with 1.")

    expect(thread.locator("[data-cd=thread-new]")).to_have_count(1)
    expect(by_other.locator("[data-cd=message-new]")).to_have_count(1)
    expect(by_other.locator(AGENT_ICON)).to_have_count(1)
    expect(thread.locator("[data-cd=message]", has_text="Say which status.").locator("[data-cd=message-new]")).to_have_count(0)


def test_row_shows_the_author_and_the_filter_finds_it(repo, coduck, server, note, page, isolated):
    n = {1: coduck.opened(coduck(repo.worktree, "-n", SESSION, "review", "new", note(g.DESCRIPTION)))}
    for number, name, given in ((2, "second", ("-n", OTHER)), (3, "third", ()), (4, "fourth", ("-n", OTHER))):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        n[number] = coduck.opened(coduck(path, *given, "review", "new", note(f"# Add {name}\n")))
    server.done(n[4]).expect_ok()
    finished_at(isolated, n[4], int(time.time()) - 200 * DAY)
    text = page.locator("[data-cd=list-search]")

    page.goto(server.url("/reviews"))

    expect_rows(page, {n[1], n[2], n[3]})
    for number, author in ((1, SESSION), (2, OTHER), (3, AGENT)):
        expect(row(page, n[number]).locator("[data-cd=author]")).to_have_text(author)

    for words, found in (
        (SESSION, {n[1]}),
        (OTHER.upper(), {n[2]}),
        ("worker add", {n[2]}),
        (AGENT, {n[3]}),
        (REVIEWER, set()),
    ):
        text.fill(words)

        expect_rows(page, found)

    state_button(page, "all").click()
    for words, found in ((OTHER.upper(), {n[2], n[4]}), ("worker add", {n[2], n[4]})):
        text.fill(words)

        expect_rows(page, found)

    text.fill(OTHER)

    expect(row(page, n[4]).locator("[data-cd=author]")).to_have_text(OTHER)


def test_page_labels_by_the_recorded_side(repo, coduck, server, start_server, note, page):
    name = coduck.opened(coduck(repo.worktree, "-n", "Bea", "review", "new", note(g.DESCRIPTION)))
    server.act_ok(name, "direct", "reply", thread="conversation", body="Say which status.")
    coduck.ok(repo.worktree, "-n", "Bea", "review", "reply", "conversation", note("It exits with 1."))
    # A server whose web user has the name the agent wrote under.
    bea = start_server(git_config({CLIUSER: AGENT, WEBUSER: "Bea"}))
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    by_reviewer = conversation.locator("[data-cd=message]", has_text="Say which status.")
    by_agent = conversation.locator("[data-cd=message]", has_text="It exits with 1.")

    page.goto(rp.address(bea, name))

    expect(by_agent.locator(AGENT_ICON)).to_have_count(1)
    expect(by_agent.locator("[data-cd=message-new]")).to_have_count(1)
    expect(by_reviewer).to_contain_text(REVIEWER)
    expect(by_reviewer.locator(AGENT_ICON)).to_have_count(0)
    expect(by_reviewer.locator("[data-cd=message-new]")).to_have_count(0)


def test_page_shows_who_posted_for_the_reviewer(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "-n", SESSION, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, "-n", SESSION, "review", "reply", tid, note("Which status do you want?"))
    coduck.ok(repo.worktree, "-n", OTHER, "review", "reply", "-w", tid, note("Status 1, as we agreed."))
    coduck.ok(repo.worktree, "-n", OTHER, "review", "reply", "-w", "conversation", note("Fine by me."))
    coduck.ok(repo.worktree, "-n", SESSION, "review", "reply", "conversation", note("Thanks."))
    coduck.ok(repo.worktree, "-n", OTHER, "review", "comment", "-w", "calc.py:13", note("Refuse an empty list."))
    question = rp.kept(isolated, name).thread_with("Refuse an empty list.")
    server.act_ok(name, "direct", "resolve", thread=question)
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    thread = page.locator(f'[data-cd=file][data-path="doc.md"] [data-cd=thread][data-thread="{tid}"]')
    folded = page.locator(f'[data-cd=file][data-path="calc.py"] [data-cd=thread][data-thread="{question}"]')

    page.goto(rp.address(server, name))
    posted = conversation.locator("[data-cd=message]", has_text="Fine by me.")
    by_session = conversation.locator("[data-cd=message]", has_text="Thanks.")

    expect(posted.locator("[data-cd=through]")).to_have_text(f"through {OTHER}")
    expect(posted).to_contain_text(REVIEWER)
    expect(posted.locator(AGENT_ICON)).to_have_count(0)
    expect(posted.locator("[data-cd=message-new]")).to_have_count(0)
    expect(by_session.locator("[data-cd=through]")).to_have_count(0)
    expect(by_session.locator("[data-cd=message-new]")).to_have_count(1)
    expect(by_session.locator(AGENT_ICON)).to_have_count(1)

    page.locator("[data-cd=tab][data-tab=files]").click()
    in_thread = thread.locator("[data-cd=message]", has_text="Status 1, as we agreed.")

    expect(in_thread.locator("[data-cd=through]")).to_have_text(f"through {OTHER}")
    expect(in_thread).to_contain_text(REVIEWER)
    expect(in_thread.locator(AGENT_ICON)).to_have_count(0)
    expect(in_thread.locator("[data-cd=message-new]")).to_have_count(0)
    for body in ("Say which status.", "Which status do you want?"):
        expect(thread.locator("[data-cd=message]", has_text=body).locator("[data-cd=through]")).to_have_count(0)
    expect(folded.locator("[data-cd=message]")).to_have_count(0)
    expect(folded).to_contain_text(f"{REVIEWER} through {OTHER} Refuse an empty list.")
    expect(folded.locator("[data-cd=through]")).to_have_text(f"through {OTHER}")


def test_list_page_names_a_review_it_cannot_read(repo, coduck, server, note, page, isolated, tmp_path):
    store = rp.store(isolated)
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    elsewhere = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n")))
    record = rp.kept(isolated, name).review
    g.rewrite_review(store, name, {key: value for key, value in record.items() if key not in g.OF_THE_STORE + g.OF_FORMAT_9} | {"format": 7, "repo": repo.name, "base": g.full_ref(record["base"])})
    line = page.locator(f'[data-cd=refused-review][data-name="{name}"]')

    page.goto(server.url("/reviews"))

    expect(line).to_contain_text(rc.stored_older(name, 7))
    expect_rows(page, {elsewhere})
    assert follows(page, line, page.locator("[data-cd=section]").first)

    g.rewrite_review(store, name, record)

    expect(line).to_have_count(0)
    expect_rows(page, {name, elsewhere})


def is_listing(url: str) -> bool:
    return urlsplit(url).path == "/api/reviews"


def first_listing_fails(reason: str = "the listing is down for a moment"):
    """A route handler under which the first read fails with the reason and every later one passes."""
    seen: list = []

    def handle(route) -> None:
        seen.append(route)
        if len(seen) == 1:
            route.fulfill(status=503, content_type="application/json", body=json.dumps({"error": reason}))
        else:
            route.continue_()

    return handle


def test_page_records_what_it_showed_only_once_shown(repo, coduck, server, note, browser, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    opening = opening_of(isolated, name)
    commits = "[data-cd=commit-list] [data-cd=commit]"
    review = rp.address(server, name)

    view = f"/api/reviews/{name}"
    held: list = []
    late = browser.new_page(viewport={"width": 1400, "height": 900})
    late.route(lambda url: urlsplit(url).path == view, lambda route: route.continue_() if held else held.append(route))
    late.goto(review)
    late.wait_for_timeout(4000)

    assert stored(late, opening) == []
    expect(late.locator(commits)).to_have_count(0)

    held[0].continue_()

    expect(late.locator(commits)).to_have_count(1)
    until(lambda: stored(late, opening), timeout=2.5)

    failing = browser.new_page(viewport={"width": 1400, "height": 900})
    errors: list[str] = []
    failing.on("pageerror", lambda error: errors.append(str(error)))
    failing.route(is_listing, first_listing_fails())
    failing.goto(review)

    expect(failing.locator(commits)).to_have_count(1)
    expect(failing.locator("[data-cd=menu] [data-cd=new-badge]")).to_have_count(0)
    expect(failing.locator(".notice.fail")).to_have_count(0)
    expect(failing.locator("[data-cd=menu] [data-cd=new-badge]")).to_have_attribute("data-count", "1")
    assert errors == []

    file_reads: list = []
    broken = browser.new_page(viewport={"width": 1400, "height": 900})

    def notes_file(route) -> None:
        file_reads.append(route)
        if len(file_reads) == 1:
            route.fulfill(status=503, content_type="application/json", body='{"error": "the file is out of reach"}')
        elif len(file_reads) > 2:
            route.continue_()

    broken.route(lambda url: urlsplit(url).path.endswith("/file") and "notes.txt" in url, notes_file)
    broken.goto(review)

    expect(broken.locator(commits)).to_have_count(1)
    broken.wait_for_timeout(1500)
    assert len(file_reads) == 2
    assert stored(broken, opening) == []

    file_reads[1].continue_()

    until(lambda: stored(broken, opening), timeout=2.5)

    recovering = browser.new_page(viewport={"width": 1400, "height": 900})
    recovering.route(lambda url: urlsplit(url).path == view, first_listing_fails("the review is out of reach"))
    recovering.goto(review)

    expect(recovering.locator(".notice.fail")).to_contain_text("the review is out of reach")
    expect(recovering.locator(commits)).to_have_count(1)
    expect(recovering.locator(".notice.fail")).to_have_count(0)
    until(lambda: stored(recovering, opening), timeout=2.5)

    addressed = browser.new_page(viewport={"width": 1400, "height": 900})
    addressed.route(lambda url: urlsplit(url).path == view, first_listing_fails("the review is out of reach"))
    addressed.goto(rp.address(server, name, "/blob/doc.md"))

    expect(addressed.locator(".notice.fail")).to_contain_text("the review is out of reach")
    expect(addressed.locator("[data-cd=tab][data-tab=files]")).to_have_class(re.compile(r"\bon\b"))
    expect(addressed.locator('[data-cd=file][data-path="doc.md"]')).to_have_count(1)

    veiled_profile = browser.new_context(viewport={"width": 1400, "height": 900})
    veiled_profile.add_init_script(HIDDEN)
    veiled = veiled_profile.new_page()
    veiled.route(lambda url: urlsplit(url).path == view, first_listing_fails("the review is out of reach"))
    veiled.goto(review)
    expect(veiled.locator(".notice.fail")).to_contain_text("the review is out of reach")
    veiled.wait_for_timeout(3500)
    expect(veiled.locator(".notice.fail")).to_contain_text("the review is out of reach")

    veiled.evaluate(SHOWN)

    expect(veiled.locator(commits)).to_have_count(1, timeout=1500)

    profile = browser.new_context(viewport={"width": 1400, "height": 900})
    profile.add_init_script(HIDDEN)
    hidden = profile.new_page()
    hidden.goto(review)

    expect(hidden.locator(commits)).to_have_count(1)
    hidden.wait_for_timeout(3500)
    assert stored(hidden, opening) == []

    hidden.evaluate(SHOWN)

    until(lambda: stored(hidden, opening), timeout=2.5)


def test_unread_counts_survive_failed_news(repo, coduck, start_server, note, page, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_path = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second = coduck.opened(coduck(second_path, "review", "new", note("# Add second\n")))
    elsewhere = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n")))
    # A server that reads the command user in the state repository alone: the other clone's own setting, which names
    # Eva, the web user, is never read.
    g.git(other.root, "config", "coduck.cliuser", REVIEWER)
    server = start_server(git_config({WEBUSER: REVIEWER}))
    first_news, other_news = f"/api/reviews/{first}/news", f"/api/reviews/{elsewhere}/news"
    troubled = {"now": False}

    def news(route) -> None:
        if troubled["now"] and urlsplit(route.request.url).path == first_news:
            route.fulfill(status=500, content_type="application/json", body='{"error": "a moment of trouble"}')
        else:
            route.continue_()

    def answer(path: str, status: int):
        return lambda response: urlsplit(response.url).path == path and response.status == status

    page.route(lambda url: urlsplit(url).path.endswith("/news"), news)
    unread = row(page, first).locator("[data-cd=unread]")

    with page.expect_response(answer(other_news, 200)):
        page.goto(server.url("/reviews"))

    expect(unread).to_contain_text("2 new")
    expect(row(page, elsewhere).locator("[data-cd=unread]")).to_contain_text("2 new")

    troubled["now"] = True
    with page.expect_response(answer(first_news, 500), timeout=10_000):
        server.act_ok(second, "direct", "reply", thread="conversation", body="A change elsewhere.")
    page.wait_for_timeout(500)

    expect(unread).to_contain_text("2 new")

    troubled["now"] = False
    with page.expect_response(answer(first_news, 200), timeout=10_000):
        server.act_ok(second, "direct", "reply", thread="conversation", body="Another change elsewhere.")

    expect(unread).to_contain_text("2 new")


def test_list_page_shows_its_rows_after_a_failed_first_listing(repo, coduck, server, note, page):
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    notice = page.locator(".notice.fail")
    page.route(is_listing, first_listing_fails())

    page.goto(server.url("/reviews"))

    expect(notice).to_contain_text("the listing is down for a moment")
    expect_rows(page, {first})
    expect(notice).to_have_count(0)

    second_path = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second = coduck.opened(coduck(second_path, "review", "new", note("# Add second\n")))

    expect_rows(page, {first, second})


STORE = "([id, version, head]) => localStorage.setItem(`coduck.seen.${id}`, JSON.stringify({ version, head }))"
ALPHA = "3-alpha-one"
BETA = "4-beta-one"


def test_the_project_facet_follows_the_listing(repo, coduck, server, note, page, isolated):
    rp.seeded(isolated, {f"projects/{ALPHA}.md": sf.project("Alpha"), f"projects/{BETA}.md": sf.project("Beta")})
    coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    alpha = g.branch_worktree(repo, "alpha", {"alpha.txt": "alpha\n"}, "Add alpha")
    coduck.opened(coduck(alpha, "review", "new", "-i", ALPHA, note("# Add alpha\n")))
    page.goto(server.url("/reviews"))
    pf.expect_facet(page, "project", [(ALPHA, 1), ("none", 1)])

    beta = g.branch_worktree(repo, "beta", {"beta.txt": "beta\n"}, "Add beta")
    coduck.opened(coduck(beta, "review", "new", "-i", BETA, note("# Add beta\n")))

    pf.expect_facet(page, "project", [(ALPHA, 1), (BETA, 1), ("none", 1)])


def test_one_listing_read_at_a_time(repo, coduck, server, note, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    reads: list = []

    def hold_the_first(route) -> None:
        reads.append(route)
        if len(reads) > 1:
            route.continue_()

    page.route(is_listing, hold_the_first)
    page.goto(server.url("/reviews"))

    page.wait_for_timeout(4000)

    assert len(reads) == 1
    reads[0].continue_()
    expect_rows(page, {name})


def test_news_for_an_older_pair_sets_no_count(repo, coduck, server, note, browser):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    entry = server.reviews()["reviews"][0]
    profile = browser.new_context(viewport={"width": 1400, "height": 900})
    listing = profile.new_page()
    reads: list = []

    def news(route) -> None:
        reads.append(route)
        if len(reads) not in (1, 3):
            route.continue_()

    listing.route(lambda url: urlsplit(url).path == f"/api/reviews/{name}/news", news)
    unread = row(listing, name).locator("[data-cd=unread]")
    listing.goto(server.url("/reviews"))
    expect_rows(listing, {name})
    listing.wait_for_timeout(500)
    assert len(reads) == 1
    other = profile.new_page()
    other.goto(server.url("/api/version"))
    other.evaluate(STORE, [entry["opening"], entry["version"], "ab" * 20])
    expect(unread).to_contain_text("1 new")

    reads[0].fulfill(status=200, content_type="application/json", body=json.dumps({"commits": 50, "actions": 49}))
    listing.wait_for_timeout(500)

    expect(unread).to_contain_text("1 new")

    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    added = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))

    expect(row(listing, added)).to_be_visible()
    expect(unread).to_contain_text("1 new")
    listing.wait_for_timeout(500)
    assert len(reads) == 3
    reads[2].continue_()


def test_only_failed_files_are_read_again(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    opening = opening_of(isolated, name)
    reads: dict[str, int] = {}
    failing = {"now": True}

    def files(route) -> None:
        path = parse_qs(urlsplit(route.request.url).query)["path"][0]
        reads[path] = reads.get(path, 0) + 1
        if path == "notes.txt" and failing["now"]:
            route.fulfill(status=503, content_type="application/json", body=json.dumps({"error": "the file is out of reach"}))
        else:
            route.continue_()

    page.route(lambda url: urlsplit(url).path.endswith("/file"), files)
    page.goto(rp.address(server, name))
    expect(page.locator("[data-cd=commit-list] [data-cd=commit]")).to_have_count(1)
    page.evaluate("() => { window.bodyBefore = document.querySelector('#body').firstElementChild; }")

    pumped(page, lambda: reads.get("notes.txt", 0) >= 3)
    page.wait_for_timeout(300)

    assert reads == {"calc.py": 1, "doc.md": 1, "notes.txt": 3}
    assert page.evaluate("() => document.querySelector('#body').firstElementChild === window.bodyBefore")
    assert stored(page, opening) == []

    failing["now"] = False

    until(lambda: stored(page, opening), timeout=5)
    assert (reads["calc.py"], reads["doc.md"]) == (1, 1)


def test_a_slow_news_answer_holds_back_no_other_row(repo, coduck, server, note, page):
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_path = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second = coduck.opened(coduck(second_path, "review", "new", note("# Add second\n")))
    slow = f"/api/reviews/{first}/news"
    held: list = []

    def news(route) -> None:
        if urlsplit(route.request.url).path == slow:
            held.append(route)
        else:
            route.continue_()

    page.route(lambda url: urlsplit(url).path.endswith("/news"), news)
    page.goto(server.url("/reviews"))

    expect(row(page, second).locator("[data-cd=unread]")).to_contain_text("2 new")
    expect(row(page, first).locator("[data-cd=unread]")).to_have_count(0)
    assert len(held) == 1

    held[0].continue_()

    expect(row(page, first).locator("[data-cd=unread]")).to_contain_text("2 new")
