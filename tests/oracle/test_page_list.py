"""Rules 19, 20, 42, 43, 53 and 59: the list page, its sections by state and the author on its rows, the project
control of a review, what the page marks as new since the reviewer last looked, whoever of the agents wrote it, and
the session that posted a message for the reviewer, driven through the page's data-cd test hooks."""

import json
import re
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, git_config

TROUBLESHOOTING = (21, 22)
HOUR = 3600
DAY = 24 * HOUR
SESSION = "names-worker"
# An agent is its robot icon, whose title says Agent; no word stands beside its name.
AGENT_ICON = '[title="Agent"]'
OTHER = "tasks-worker"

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


def finished_at(repo, number: int, when: int) -> None:
    """Makes a finished review look as if it finished at when, in seconds since the epoch."""
    g.rewrite_review(repo.root, number, g.read_review(repo.root, number).review | {"finished": iso(when)})


def aged_branch(repo, name: str, when: int) -> Path:
    """A new branch from main in a worktree of its own, with one commit made at when."""
    path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
    g.restamp(path, when)
    return path


def options(select) -> list[str]:
    return sorted(value for value in select.locator("option").evaluate_all("(found) => found.map((o) => o.value)") if value)


def test_list_follows_changes_without_a_reload(repo, coduck, server, note, page, browser):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Over to you.")
    badge = page.locator("[data-cd=menu] [data-cd=new-badge]")
    bar = page.locator("[data-cd=list-changed]")
    unread = row(page, "demo/1").locator("[data-cd=unread]")
    mark = row(page, "demo/1").locator("[data-cd=new-mark]")
    page.goto(server.url("/"))
    expect_rows(section(page, "open"), ["demo/1"])
    expect(badge).to_have_attribute("data-count", "0")
    expect(unread).to_contain_text("2 new")
    expect(mark).to_be_hidden()
    expect(bar).to_be_hidden()
    page.evaluate("() => { window.keptAcrossPolls = true; }")
    top = row(page, "demo/1").bounding_box()["y"]

    coduck.ok(repo.worktree, "reply", "conversation", note("Done, have a look."))

    expect(mark).to_be_visible()
    expect(mark).to_have_attribute("data-reason", "messages")
    expect(page).to_have_title("(1) Reviews: CoDuck")
    expect(badge).to_have_attribute("data-count", "1")
    expect(unread).to_contain_text("3 new")
    expect(bar).to_be_hidden()

    server.post_all(repo.name, 1, "approve").expect_ok()
    coduck.ok(repo.worktree, "ready")

    expect(bar).to_be_visible()
    expect(mark).to_have_attribute("data-reason", "ready")
    assert row(page, "demo/1").bounding_box()["y"] == top
    assert page.evaluate(REACHABLE, "[data-cd=filter-text]")
    assert page.evaluate(REACHABLE, "[data-cd=row]")
    expect_rows(section(page, "open"), ["demo/1"])
    expect_rows(section(page, "ready"), [])

    page.locator("[data-cd=list-show]").click()

    expect_rows(section(page, "ready"), ["demo/1"])
    expect_rows(section(page, "open"), [])
    expect(bar).to_be_hidden()
    expect(page.locator("#lists")).to_be_focused()

    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))

    expect(bar).to_be_visible()
    expect(badge).to_have_attribute("data-count", "2")
    expect_rows(section(page, "open"), [])

    page.locator("[data-cd=list-show]").click()

    expect_rows(section(page, "open"), ["demo/2"])
    assert page.evaluate("() => window.keptAcrossPolls") is True

    profile = browser.new_context(viewport={"width": 1400, "height": 900})
    profile.add_init_script(HIDDEN)
    hidden = profile.new_page()
    hidden.goto(server.url("/"))
    expect_rows(section(hidden, "ready"), ["demo/1"])
    expect(hidden).to_have_title("(2) Reviews: CoDuck")

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Thanks, one more question.", needsInput=True)

    expect(bar).to_be_visible()
    expect(mark).to_be_hidden()
    expect(row(page, "demo/2").locator("[data-cd=new-mark]")).to_be_visible()
    expect(page).to_have_title("(1) Reviews: CoDuck")
    expect(hidden).to_have_title("(1) Reviews: CoDuck")
    expect(hidden.locator("[data-cd=list-changed]")).to_be_hidden()

    hidden.evaluate(SHOWN)

    expect(hidden.locator("[data-cd=list-changed]")).to_be_visible()


def test_list_sections_follow_the_state(repo, coduck, server, note, page, isolated, tmp_path):
    now = int(time.time())
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    gone = g.make_repo(tmp_path / "gone", name="gone")
    coduck.ok(gone.worktree, "open", note("# A repo that goes away\n"))
    shutil.rmtree(tmp_path / "gone")
    g.restamp(other.worktree, now - 8 * DAY)
    coduck.ok(other.worktree, "open", note("# Change the other repo\n"))
    g.rewrite_review(other.root, 1, g.read_review(other.root, 1).review | {"opened": iso(now - 8 * DAY)}, when=now - 8 * DAY)
    g.restamp(repo.worktree, now - HOUR)
    coduck.ok(repo.worktree, "open", "-p", "review-list", note(g.DESCRIPTION))
    later, third = aged_branch(repo, "second", now - HOUR), aged_branch(repo, "third", now - HOUR)
    coduck.ok(later, "open", note("# Add second\n"))
    coduck.ok(third, "open", note("# Add third\n"))
    # Done: other/3 finished a day ago, demo/4 three days ago, demo/5 twenty days ago.
    for number, name, days in ((4, "fourth", 3), (5, "fifth", 20)):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        coduck.ok(path, "open", note(f"# Add {name}\n"))
        server.done(repo.name, number).expect_ok()
        finished_at(repo, number, now - days * DAY)
    sixth = aged_branch(repo, "sixth", now - HOUR)
    coduck.ok(sixth, "open", note("# Add sixth\n"))
    other_second = aged_branch(other, "second", now - HOUR)
    coduck.ok(other_second, "open", note("# Add the other second\n"))
    other_third = g.branch_worktree(other, "third", {"third.txt": "third\n"}, "Add third")
    coduck.ok(other_third, "open", note("# Add the other third\n"))
    server.done(other.name, 3).expect_ok()
    finished_at(other, 3, now - DAY)
    # Open, the latest activity first: demo/2 has a commit dated ten minutes ahead, demo/1 a draft made after demo/3
    # was approved, and other/1 nothing since its opening eight days ago.
    server.post_all(repo.name, 3, "approve").expect_ok()
    g.wait_past(g.committer_time(repo.root, "refs/coduck/3"))
    head = g.head(repo.worktree)
    server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.")
    server.act_ok(repo.name, 2, "direct", "reply", thread="conversation", body="One more file, please.")
    g.commit_files(later, {"more.txt": "more\n"}, "Add more", when=g.committer_time(repo.root, "refs/coduck/2") + 600)
    # Ready, the latest activity first: other/2 was said ready a second after demo/6.
    server.post_all(repo.name, 6, "approve").expect_ok()
    coduck.ok(sixth, "ready")
    g.wait_past(g.committer_time(repo.root, "refs/coduck/6"))
    server.post_all(other.name, 2, "approve").expect_ok()
    coduck.ok(other_second, "ready")

    page.goto(server.url("/"))

    expect_rows(section(page, "open"), ["demo/2", "demo/1", "demo/3", "other/1"])
    expect_rows(section(page, "ready"), ["other/2", "demo/6"])
    expect_rows(section(page, "done"), ["other/3", "demo/4"])
    assert page.locator("[data-cd=section]").evaluate_all("(found) => found.map((s) => s.dataset.section)") == ["open", "ready", "done"]
    first = row(page, "demo/1")
    for text in (g.TITLE, "#1", "demo", "feature", "main", "1 open thread", "1 draft", "1 pending edit"):
        expect(first).to_contain_text(text)
    expect(first.locator("[data-cd=author]")).to_have_text(AGENT)
    expect(first.locator("[data-cd=project-link]")).to_have_attribute("href", "/?project=review-list")
    expect(first.locator("[data-cd=idle]")).to_have_count(0)
    expect(row(page, "other/1").locator("[data-cd=idle]")).to_have_count(1)
    states = dict.fromkeys(("demo/1", "demo/2", "other/1"), "needs-input") | {"demo/3": "approved", "other/2": "ready", "demo/6": "ready"}
    for review, state in states.items():
        expect(row(page, review).locator("[data-cd=status]")).to_have_attribute("data-status", state)
    marks = {"demo/1": "drafts", "demo/2": "commits", "other/1": "unreviewed", "other/2": "ready", "demo/6": "ready"}
    for review, reason in marks.items():
        expect(row(page, review).locator("[data-cd=new-mark]")).to_have_attribute("data-reason", reason)
    expect(row(page, "demo/3").locator("[data-cd=new-mark]")).to_be_hidden()
    for review in ("demo/4", "other/3"):
        expect(row(page, review)).to_contain_text("Done")
        expect(row(page, review).locator("[data-cd=status], [data-cd=new-mark]")).to_have_count(0)
    missing = page.locator('[data-cd=missing-repo][data-repo="gone"]')
    expect(missing).to_have_count(1)
    assert follows(page, missing, page.locator("[data-cd=section]").first)

    missing.locator("[data-cd=remove-repo]").click()

    expect(missing).to_have_count(0)
    assert {Path(line).parent.name for line in isolated.repos_file.read_text().splitlines() if line.strip()} == {"demo", "other"}

    coduck.ok(other.worktree, "reply", "conversation", note("Back at it."))

    expect(row(page, "other/1").locator("[data-cd=idle]")).to_have_count(0)
    expect(page.locator("[data-cd=list-changed]")).to_be_visible()
    expect_rows(section(page, "open"), ["demo/2", "demo/1", "demo/3", "other/1"])

    page.locator("[data-cd=list-show]").click()

    expect_rows(section(page, "open"), ["demo/2", "other/1", "demo/1", "demo/3"])


def test_done_window_and_its_switch(repo, coduck, server, note, page):
    now = int(time.time())
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    days_since = {2: 10, 3: 2, 4: 200, 5: 20, 6: 60}
    for number, days in days_since.items():
        path = g.branch_worktree(repo, f"done-{number}", {f"done-{number}.txt": "done\n"}, f"Add done {number}")
        coduck.ok(path, "open", note(f"# Finish part {number}\n"))
        server.done(repo.name, number).expect_ok()
        finished_at(repo, number, now - days * DAY)
    done = section(page, "done")
    window = page.locator("[data-cd=done-window]")

    page.goto(server.url("/"))

    expect_rows(done, ["demo/3", "demo/2"])
    expect_rows(section(page, "open"), ["demo/1"])

    window.locator("[data-window='30']").click()

    expect_rows(done, ["demo/3", "demo/2", "demo/5"])
    assert query(page)["done"] == ["30"]

    window.locator("[data-window='90']").click()

    expect_rows(done, ["demo/3", "demo/2", "demo/5", "demo/6"])

    window.locator("[data-window=all]").click()

    expect_rows(done, ["demo/3", "demo/2", "demo/5", "demo/6", "demo/4"])
    assert query(page)["done"] == ["all"]

    page.reload()

    expect_rows(done, ["demo/3", "demo/2", "demo/5", "demo/6", "demo/4"])

    window.locator("[data-window='14']").click()

    expect_rows(done, ["demo/3", "demo/2"])

    page.goto(server.url("/?done=30"))

    expect_rows(done, ["demo/3", "demo/2", "demo/5"])


def test_text_filter_finds_finished_reviews_and_survives_a_reload(repo, coduck, server, note, page, tmp_path):
    now = int(time.time())
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    coduck.ok(repo.worktree, "open", "-p", "review-list", note(g.DESCRIPTION))
    fifth = g.branch_worktree(repo, "fifth-note", {"notes.txt": g.NOTES + "epsilon\n"}, "Add a fifth note")
    coduck.ok(fifth, "open", note("# Add a fifth note\n"))
    server.done(repo.name, 2).expect_ok()
    finished_at(repo, 2, now - 200 * DAY)
    tidy = g.branch_worktree(repo, "cleanup-pass", {"calc.py": g.CALC.replace("result = []", "result = list()")}, "Tidy the calculator")
    coduck.ok(tidy, "open", note("# Tidy the calculator\n"))
    coduck.ok(other.worktree, "open", "-p", "duck-docs", note("# Change the other repo\n"))
    text = page.locator("[data-cd=filter-text]")
    window = page.locator("[data-cd=done-window]")

    page.goto(server.url("/"))

    expect_rows(page, {"demo/1", "demo/3", "other/1"})
    expect(window).to_be_visible()

    text.fill("FIFTH")

    expect_rows(section(page, "done"), ["demo/2"])
    expect_rows(page, {"demo/2"})
    expect(window).to_be_hidden()
    assert query(page)["q"] == ["FIFTH"]

    page.reload()

    expect(text).to_have_value("FIFTH")
    expect_rows(page, {"demo/2"})

    for words, found in (
        ("calculator edit", {"demo/1"}),
        ("cleanup", {"demo/3"}),
        ("duck-docs", {"other/1"}),
        ("review-list GUIDE", {"demo/1"}),
        ("other", {"other/1"}),
        ("3", {"demo/3"}),
        (AGENT, {"demo/1", "demo/2", "demo/3", "other/1"}),
        ("main", set()),
    ):
        text.fill(words)

        expect_rows(page, found)

    text.fill("")

    expect_rows(page, {"demo/1", "demo/3", "other/1"})
    expect(window).to_be_visible()


def test_repo_and_project_filters(repo, coduck, server, note, page, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    coduck.ok(repo.worktree, "open", "-p", "review-list", note(g.DESCRIPTION))
    for name, project in (("docs", "duck-docs"), ("plain", None)):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        coduck.ok(path, "open", *(("-p", project) if project else ()), note(f"# Add {name}\n"))
    coduck.ok(other.worktree, "open", "-p", "review-list", note("# Change the other repo\n"))
    ended = g.branch_worktree(other, "ended", {"ended.txt": "ended\n"}, "Add ended")
    coduck.ok(ended, "open", "-p", "old-effort", note("# An effort that ended\n"))
    server.done(other.name, 2).expect_ok()
    repos = page.locator("[data-cd=filter-repo]")
    projects = page.locator("[data-cd=filter-project]")

    page.goto(server.url("/"))

    expect_rows(page, {"demo/1", "demo/2", "demo/3", "other/1", "other/2"})
    assert options(repos) == ["demo", "other"]
    assert options(projects) == ["duck-docs", "old-effort", "review-list"]

    repos.select_option("other")

    expect_rows(page, {"other/1", "other/2"})
    assert query(page)["repo"] == ["other"]

    projects.select_option("review-list")

    expect_rows(page, {"other/1"})

    repos.select_option("")

    expect_rows(page, {"demo/1", "other/1"})
    assert "repo" not in query(page)
    assert query(page)["project"] == ["review-list"]

    page.reload()

    expect_rows(page, {"demo/1", "other/1"})
    expect(projects).to_have_value("review-list")
    expect(repos).to_have_value("")

    page.goto(server.url("/?repo=demo&project=duck-docs"))

    expect_rows(page, {"demo/2"})
    expect(repos).to_have_value("demo")


def test_project_link_opens_the_project_view(repo, coduck, server, note, page, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    coduck.ok(repo.worktree, "open", "-p", "review-list", note(g.DESCRIPTION))
    done = g.branch_worktree(repo, "done", {"done.txt": "done\n"}, "Add done")
    coduck.ok(done, "open", "-p", "review-list", note("# A finished part\n"))
    server.done(repo.name, 2).expect_ok()
    docs = g.branch_worktree(repo, "docs", {"docs.txt": "docs\n"}, "Add docs")
    coduck.ok(docs, "open", "-p", "duck-docs", note("# Write the docs\n"))
    coduck.ok(other.worktree, "open", "-p", "review-list", note("# Change the other repo\n"))
    summary = page.locator("[data-cd=project-summary]")
    view = server.url("/?project=review-list")

    page.goto(server.url("/"))

    expect_rows(page, {"demo/1", "demo/2", "demo/3", "other/1"})
    expect(summary).to_have_count(0)
    # The open demo/1 and other/1 form a group whose heading carries the project (rule 60); demo/2 is a row of its own.
    link = row(page, "demo/2").locator("[data-cd=project-link]")
    expect(link).to_have_attribute("href", "/?project=review-list")

    link.click()

    expect(page).to_have_url(view)
    expect_rows(page, {"demo/1", "demo/2", "other/1"})
    expect(summary).to_contain_text("3 reviews, 2 open, in demo and other")
    expect(page.locator("[data-cd=filter-project]")).to_have_value("review-list")

    page.goto(server.url("/r/other/1"))
    page.locator("[data-cd=project-link]").click()

    expect(page).to_have_url(view)
    expect_rows(page, {"demo/1", "demo/2", "other/1"})


def test_badge_counts_what_is_new(repo, coduck, server, start_server, note, page, tmp_path):
    now = int(time.time())
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    waiting = aged_branch(repo, "waiting", now - HOUR)
    coduck.ok(waiting, "open", note("# Wait for the agent\n"))
    server.act_ok(repo.name, 2, "direct", "reply", thread="conversation", body="Over to you.")
    done = g.branch_worktree(repo, "done", {"done.txt": "done\n"}, "Add done")
    coduck.ok(done, "open", note("# Done\n"))
    server.done(repo.name, 3).expect_ok()
    g.restamp(other.worktree, now - HOUR)
    coduck.ok(other.worktree, "open", note("# Change the other repo\n"))
    badge = page.locator("[data-cd=menu] [data-cd=new-badge]")

    page.goto(server.url("/"))

    expect(badge).to_have_attribute("data-count", "2")
    expect(badge).to_contain_text("2")

    page.goto(server.url("/?repo=other&q=other"))

    expect_rows(page, {"other/1"})
    expect(badge).to_have_attribute("data-count", "2")

    page.goto(server.url(f"/r/{repo.name}/2"))

    expect(badge).to_have_attribute("data-count", "2")

    server.act_ok(other.name, 1, "direct", "reply", thread="conversation", body="Over to you too.")

    expect(badge).to_have_attribute("data-count", "1")

    coduck.ok(waiting, "reply", "conversation", note("Done, have a look."))

    expect(badge).to_have_attribute("data-count", "2")

    # A server that leaves the command user to each repo's configuration, where the other repo names Eva.
    g.git(other.root, "config", "coduck.cliuser", REVIEWER)
    names_from_repos = start_server(git_config({WEBUSER: REVIEWER}))
    page.goto(names_from_repos.url("/r/other/1"))

    expect(page.locator(".notice.fail")).to_be_visible()
    expect(badge).to_have_attribute("data-count", "2")

    names_from_repos.act_ok(repo.name, 2, "direct", "reply", thread="conversation", body="Thanks, one more thing.")

    expect(badge).to_have_attribute("data-count", "1")

    names_from_repos.act_ok(repo.name, 2, "scratch", "reply", thread="conversation", body="A drafted reply.")

    expect(badge).to_have_attribute("data-count", "2")


def test_page_changes_a_reviews_project(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    for name, project in (("docs", "duck-docs"), ("list", "review-list"), ("ended", None)):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        coduck.ok(path, "open", *(("-p", project) if project else ()), note(f"# Add {name}\n"))
    server.done(repo.name, 4).expect_ok()
    shown = page.locator("[data-cd=project]")
    change = page.locator("[data-cd=change-project]")
    choices = page.locator("[data-cd=project-choice]")

    def project_of(number: int) -> str | None:
        return g.read_review(repo.root, number).review.get("project")

    def last_event(number: int) -> dict:
        found = [e for e in g.read_review(repo.root, number).threads["conversation"] if e["type"] == "project"]
        return {k: found[-1][k] for k in ("type", "author", "from", "to") if k in found[-1]}

    page.goto(server.url(f"/r/{repo.name}/1"))

    expect(shown).to_have_attribute("data-project", "")

    change.click()

    expect(choices).to_have_count(2)
    assert sorted(choices.evaluate_all("(found) => found.map((c) => c.dataset.project)")) == ["duck-docs", "review-list"]
    before = g.rev_parse(repo.root, "refs/coduck/1")

    page.locator('[data-cd=project-choice][data-project="duck-docs"]').click()

    expect(shown).to_have_attribute("data-project", "duck-docs")
    until(lambda: project_of(1) == "duck-docs")
    assert g.commit_info(repo.root, "refs/coduck/1").parents == [before]
    assert last_event(1) == {"type": "project", "author": REVIEWER, "to": "duck-docs"}

    change.click()
    page.locator("[data-cd=project-input]").fill("new-effort")
    page.locator("[data-cd=project-confirm]").click()

    expect(shown).to_have_attribute("data-project", "new-effort")
    until(lambda: project_of(1) == "new-effort")

    change.click()
    page.locator("[data-cd=project-none]").click()

    expect(shown).to_have_attribute("data-project", "")
    until(lambda: project_of(1) is None)
    assert last_event(1) == {"type": "project", "author": REVIEWER, "from": "new-effort"}

    kept = g.rev_parse(repo.root, "refs/coduck/1")
    change.click()
    page.locator("[data-cd=project-input]").fill("x" * 65)
    page.locator("[data-cd=project-confirm]").click()

    expect(page.locator("[data-cd=project-error]")).to_be_visible()
    expect(page.locator("[data-cd=project-input]")).to_be_focused()
    expect(shown).to_have_attribute("data-project", "")
    assert g.rev_parse(repo.root, "refs/coduck/1") == kept

    page.goto(server.url(f"/r/{repo.name}/4"))
    change.click()
    page.locator('[data-cd=project-choice][data-project="review-list"]').click()

    expect(shown).to_have_attribute("data-project", "review-list")
    until(lambda: project_of(4) == "review-list")
    assert g.read_review(repo.root, 4).review["state"] == "done"


def stored(page, opening: str) -> list[str]:
    """The values the page keeps in the browser's local storage under a key that names the opening commit."""
    return [value for key, value in page.evaluate("() => Object.entries(localStorage)") if opening in key]


def test_page_keeps_what_it_showed_in_the_browser(repo, coduck, server, note, browser, page, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first = g.head(repo.worktree)
    coduck.ok(repo.worktree, "reply", "conversation", note("Ready for review."))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=first, body="Say which status.")
    coduck.ok(repo.worktree, "reply", tid, note("It exits with 1."))
    never_opened = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(never_opened, "open", note("# Add second\n"))
    opening = g.history(repo.root, "refs/coduck/1")[-1]
    unread = row(page, "demo/1").locator("[data-cd=unread]")
    control = row(page, "demo/2").locator("[data-cd=unread]")
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    commits = page.locator("[data-cd=commit-list]")

    page.goto(server.url("/"))

    expect(unread).to_contain_text("4 new")

    page.goto(server.url(f"/r/{repo.name}/1"))

    expect(conversation).to_contain_text("Ready for review.")
    shown = g.commit_of(repo.root, "refs/coduck/1")
    until(lambda: any(shown in value and first in value for value in stored(page, opening)), timeout=2.5)

    page.goto(server.url("/"))

    expect(control).to_be_visible()
    expect(unread).to_have_count(0)

    coduck.ok(repo.worktree, "reply", tid, note("And with 2 on a usage error."))
    pushed = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    page.reload()

    expect(unread).to_contain_text("2 new")

    page.goto(server.url(f"/r/{repo.name}/1"))

    expect(commits.locator(f'[data-cd=commit][data-sha="{pushed}"]')).to_have_attribute("data-new", "true")
    expect(commits.locator(f'[data-cd=commit][data-sha="{first}"]')).not_to_have_attribute("data-new", "true")
    expect(commits.locator("[data-cd=new-divider]")).to_have_count(1)
    expect(conversation.locator("[data-cd=thread-new]")).to_have_count(0)
    page.locator("[data-cd=tab][data-tab=files]").click()
    thread = page.locator(f'[data-cd=file][data-path="doc.md"] [data-cd=thread][data-thread="{tid}"]')
    expect(thread.locator("[data-cd=thread-new]")).to_have_count(1)
    expect(thread.locator("[data-cd=message-new]")).to_have_count(1)
    expect(thread.locator("[data-cd=message]", has_text="And with 2 on a usage error.").locator("[data-cd=message-new]")).to_have_count(1)

    coduck.ok(repo.worktree, "reply", "conversation", note("One more thing."))
    page.locator("[data-cd=tab][data-tab=overview]").click()

    expect(conversation).to_contain_text("One more thing.")
    latest = g.commit_of(repo.root, "refs/coduck/1")
    until(lambda: any(latest in value and pushed in value for value in stored(page, opening)))

    page.reload()

    expect(conversation).to_contain_text("One more thing.")
    expect(commits.locator('[data-cd=commit][data-new="true"]')).to_have_count(0)
    expect(conversation.locator("[data-cd=thread-new]")).to_have_count(0)
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(thread).to_contain_text("And with 2 on a usage error.")
    expect(thread.locator("[data-cd=thread-new]")).to_have_count(0)

    page.goto(server.url("/"))

    expect(control).to_be_visible()
    expect(unread).to_have_count(0)

    profile = browser.new_context(viewport={"width": 1400, "height": 900})
    elsewhere = profile.new_page()
    elsewhere.goto(server.url("/"))

    expect(row(elsewhere, "demo/1").locator("[data-cd=unread]")).to_contain_text("7 new")

    other_tab = profile.new_page()
    other_tab.goto(server.url(f"/r/{repo.name}/1"))

    expect(other_tab.locator('[data-cd=thread][data-thread="conversation"]')).to_contain_text("One more thing.")
    expect(row(elsewhere, "demo/2").locator("[data-cd=unread]")).to_be_visible()
    expect(row(elsewhere, "demo/1").locator("[data-cd=unread]")).to_have_count(0)

    shutil.rmtree(repo.root.parent)
    server.delete(f"/api/repos/{repo.name}").expect_ok()
    again = g.make_repo(tmp_path / "again", name=repo.name)
    coduck.ok(again.worktree, "open", note("# Another review under the same name\n"))
    replacement = g.history(again.root, "refs/coduck/1")[-1]

    expect(other_tab.locator(f'[data-cd=commit][data-sha="{g.head(again.worktree)}"]')).to_have_attribute("data-new", "true")
    until(lambda: stored(other_tab, replacement))


def test_page_toasts_a_push(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first = g.head(repo.worktree)
    toast = page.locator("[data-cd=toast]")
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    commits = page.locator("[data-cd=commit-list]")
    old = commits.locator(f'[data-cd=commit][data-sha="{first}"]')
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(old).to_have_count(1)
    until(lambda: stored(page, g.history(repo.root, "refs/coduck/1")[-1]))
    page.reload()
    expect(old).to_have_count(1)
    expect(old).not_to_have_attribute("data-new", "true")

    coduck.ok(repo.worktree, "reply", "conversation", note("Ready for review."))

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

    page.evaluate(CORRUPT, g.history(repo.root, "refs/coduck/1")[-1])
    page.reload()

    expect(old).to_have_count(1)
    expect(conversation).to_contain_text("Seen, thanks.")

    last = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "theta\n"}, "Add an eighth note")

    expect(toast).to_contain_text("agent pushed 1 commit")

    g.git(repo.root, "update-ref", "refs/heads/main", last)

    expect(toast).to_be_hidden()
    expect(commits.locator("[data-cd=commit]")).to_have_count(0)


def test_page_marks_what_any_agent_wrote_as_new(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "-n", SESSION, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    opening = g.history(repo.root, "refs/coduck/1")[-1]
    unread = row(page, "demo/1").locator("[data-cd=unread]")
    toast = page.locator("[data-cd=toast]")
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    thread = page.locator(f'[data-cd=file][data-path="doc.md"] [data-cd=thread][data-thread="{tid}"]')

    page.goto(server.url("/"))

    expect(unread).to_have_text("2 new")

    page.goto(server.url(f"/r/{repo.name}/1"))
    until(lambda: any(g.commit_of(repo.root, "refs/coduck/1") in value for value in stored(page, opening)))
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    head = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note")

    expect(toast).to_be_visible()
    expect(toast).to_contain_text(f"{SESSION} pushed 2 commits")

    until(lambda: any(head in value for value in stored(page, opening)))
    page.goto(server.url("/"))
    expect(row(page, "demo/1")).to_be_visible()
    coduck.ok(repo.worktree, "-n", OTHER, "reply", tid, note("It exits with 1."))
    coduck.ok(repo.worktree, "-n", SESSION, "reply", "conversation", note("Ready for another look."))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Looking now.")
    page.reload()

    expect(unread).to_have_text("2 new")

    page.goto(server.url(f"/r/{repo.name}/1"))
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


def test_row_shows_the_author_and_the_filter_finds_it(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "-n", SESSION, "open", note(g.DESCRIPTION))
    for number, name, given in ((2, "second", ("-n", OTHER)), (3, "third", ()), (4, "fourth", ("-n", OTHER))):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        coduck.ok(path, *given, "open", note(f"# Add {name}\n"))
    server.done(repo.name, 4).expect_ok()
    finished_at(repo, 4, int(time.time()) - 200 * DAY)
    text = page.locator("[data-cd=filter-text]")

    page.goto(server.url("/"))

    expect_rows(page, {"demo/1", "demo/2", "demo/3"})
    for review, author in (("demo/1", SESSION), ("demo/2", OTHER), ("demo/3", AGENT)):
        expect(row(page, review).locator("[data-cd=author]")).to_have_text(author)

    for words, found in (
        (SESSION, {"demo/1"}),
        (OTHER.upper(), {"demo/2", "demo/4"}),
        ("worker add", {"demo/2", "demo/4"}),
        (AGENT, {"demo/3"}),
        (REVIEWER, set()),
    ):
        text.fill(words)

        expect_rows(page, found)

    text.fill(OTHER)

    expect(row(page, "demo/4").locator("[data-cd=author]")).to_have_text(OTHER)


def test_page_labels_by_the_recorded_side(repo, coduck, server, start_server, note, page):
    coduck.ok(repo.worktree, "-n", "Bea", "open", note(g.DESCRIPTION))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Say which status.")
    coduck.ok(repo.worktree, "-n", "Bea", "reply", "conversation", note("It exits with 1."))
    # A server whose web user has the name the agent wrote under.
    bea = start_server(git_config({CLIUSER: AGENT, WEBUSER: "Bea"}))
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    by_reviewer = conversation.locator("[data-cd=message]", has_text="Say which status.")
    by_agent = conversation.locator("[data-cd=message]", has_text="It exits with 1.")

    page.goto(bea.url(f"/r/{repo.name}/1"))

    expect(by_agent.locator(AGENT_ICON)).to_have_count(1)
    expect(by_agent.locator("[data-cd=message-new]")).to_have_count(1)
    expect(by_reviewer).to_contain_text(REVIEWER)
    expect(by_reviewer.locator(AGENT_ICON)).to_have_count(0)
    expect(by_reviewer.locator("[data-cd=message-new]")).to_have_count(0)


def test_page_shows_who_posted_for_the_reviewer(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "-n", SESSION, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, "-n", SESSION, "reply", tid, note("Which status do you want?"))
    coduck.ok(repo.worktree, "-n", OTHER, "reply", "-w", tid, note("Status 1, as we agreed."))
    coduck.ok(repo.worktree, "-n", OTHER, "reply", "-w", "conversation", note("Fine by me."))
    coduck.ok(repo.worktree, "-n", SESSION, "reply", "conversation", note("Thanks."))
    coduck.ok(repo.worktree, "-n", OTHER, "comment", "-w", "calc.py:13", note("Refuse an empty list."))
    question = g.read_review(repo.root, 1).thread_with("Refuse an empty list.")
    server.act_ok(repo.name, 1, "direct", "resolve", thread=question)
    conversation = page.locator('[data-cd=thread][data-thread="conversation"]')
    thread = page.locator(f'[data-cd=file][data-path="doc.md"] [data-cd=thread][data-thread="{tid}"]')
    folded = page.locator(f'[data-cd=file][data-path="calc.py"] [data-cd=thread][data-thread="{question}"]')

    page.goto(server.url(f"/r/{repo.name}/1"))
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


def test_list_page_names_a_repo_that_needs_migration(repo, coduck, server, note, page, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(other.worktree, "open", note("# Change the other repo\n"))
    g.as_format_1(repo.root, 1)
    line = page.locator(f'[data-cd=refused-repo][data-repo="{repo.name}"]')

    page.goto(server.url("/"))

    expect(line).to_contain_text(f"review 1 of {repo.name} is in format 1; run coduck migrate")
    expect_rows(page, {"other/1"})
    assert follows(page, line, page.locator("[data-cd=section]").first)

    coduck.ok(tmp_path, "migrate")
    page.locator("[data-cd=list-show]").click()

    expect(line).to_have_count(0)
    expect_rows(page, {"demo/1", "other/1"})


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


def test_page_records_what_it_showed_only_once_shown(repo, coduck, server, note, browser):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opening = g.history(repo.root, "refs/coduck/1")[-1]
    commits = "[data-cd=commit-list] [data-cd=commit]"
    review = server.url(f"/r/{repo.name}/1")

    view = f"/api/reviews/{repo.name}/1"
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
    addressed.goto(server.url(f"/r/{repo.name}/1/blob/doc.md"))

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
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))
    coduck.ok(other.worktree, "open", note("# Change the other repo\n"))
    # A server that leaves the command user to each repo's configuration, where the other repo names Eva.
    g.git(other.root, "config", "coduck.cliuser", REVIEWER)
    server = start_server(git_config({WEBUSER: REVIEWER}))
    demo_news, other_news = f"/api/reviews/{repo.name}/1/news", "/api/reviews/other/1/news"
    troubled = {"now": False}

    def news(route) -> None:
        if troubled["now"] and urlsplit(route.request.url).path == demo_news:
            route.fulfill(status=500, content_type="application/json", body='{"error": "a moment of trouble"}')
        else:
            route.continue_()

    def answer(path: str, status: int):
        return lambda response: urlsplit(response.url).path == path and response.status == status

    page.route(lambda url: urlsplit(url).path.endswith("/news"), news)
    unread = row(page, f"{repo.name}/1").locator("[data-cd=unread]")

    with page.expect_response(answer(other_news, 200)):
        page.goto(server.url("/"))

    expect(unread).to_contain_text("2 new")
    expect(row(page, "other/1").locator("[data-cd=unread]")).to_contain_text("2 new")

    troubled["now"] = True
    with page.expect_response(answer(demo_news, 500), timeout=10_000):
        server.act_ok(repo.name, 2, "direct", "reply", thread="conversation", body="A change elsewhere.")
    page.wait_for_timeout(500)

    expect(unread).to_contain_text("2 new")

    troubled["now"] = False
    with page.expect_response(answer(demo_news, 200), timeout=10_000):
        server.act_ok(repo.name, 2, "direct", "reply", thread="conversation", body="Another change elsewhere.")

    expect(unread).to_contain_text("2 new")


def test_list_page_shows_its_rows_after_a_failed_first_listing(repo, coduck, server, note, page, tmp_path):
    gone = g.make_repo(tmp_path / "gone", name="gone")
    coduck.ok(gone.worktree, "open", note("# A repo that goes away\n"))
    shutil.rmtree(tmp_path / "gone")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    notice = page.locator(".notice.fail")
    page.route(is_listing, first_listing_fails())

    page.goto(server.url("/"))

    expect(notice).to_contain_text("the listing is down for a moment")
    expect_rows(page, {f"{repo.name}/1"})
    expect(notice).to_have_count(0)

    page.route(lambda url: urlsplit(url).path == "/api/repos/gone", lambda route: route.fulfill(status=500, content_type="application/json", body='{"error": "the repo list is busy"}'))
    page.locator('[data-cd=missing-repo][data-repo="gone"] [data-cd=remove-repo]').click()

    expect(notice).to_contain_text("the repo list is busy")
    expect(page.locator("[data-cd=section]")).to_have_count(3)
    assert follows(page, notice, page.locator("[data-cd=section]").first)

    page.wait_for_timeout(3500)

    expect(notice).to_contain_text("the repo list is busy")
    expect_rows(page, {f"{repo.name}/1"})
    expect(page.locator('[data-cd=missing-repo][data-repo="gone"]')).to_have_count(1)

    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))

    expect(page.locator("[data-cd=list-changed]")).to_be_visible()
    expect_rows(page, {f"{repo.name}/1"})
    expect(notice).to_contain_text("the repo list is busy")

    page.locator("[data-cd=list-show]").click()

    expect_rows(page, {f"{repo.name}/1", f"{repo.name}/2"})
    expect(notice).to_contain_text("the repo list is busy")

    page.locator("[data-cd=dismiss-notice]").click()

    expect(notice).to_have_count(0)


CARET = "() => { const field = document.activeElement; return [field.dataset.cd, field.selectionStart, field.selectionEnd]; }"
STORE = "([id, version, head]) => localStorage.setItem(`coduck.seen.${id}`, JSON.stringify({ version, head }))"


def test_open_project_menu_follows_the_listing(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    alpha = g.branch_worktree(repo, "alpha", {"alpha.txt": "alpha\n"}, "Add alpha")
    coduck.ok(alpha, "open", "-p", "alpha", note("# Add alpha\n"))
    choices = page.locator("[data-cd=project-choice]")
    field = page.locator("[data-cd=project-input]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-cd=change-project]").click()
    expect(choices).to_have_count(1)
    field.press_sequentially("ne")
    field.press("ArrowLeft")

    beta = g.branch_worktree(repo, "beta", {"beta.txt": "beta\n"}, "Add beta")
    coduck.ok(beta, "open", "-p", "beta", note("# Add beta\n"))

    expect(choices).to_have_count(2)
    assert page.evaluate(CARET) == ["project-input", 1, 1]
    page.keyboard.type("w")
    expect(field).to_have_value("nwe")


def test_one_listing_read_at_a_time(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    reads: list = []

    def hold_the_first(route) -> None:
        reads.append(route)
        if len(reads) > 1:
            route.continue_()

    page.route(is_listing, hold_the_first)
    page.goto(server.url("/"))

    page.wait_for_timeout(4000)

    assert len(reads) == 1
    reads[0].continue_()
    expect_rows(page, {f"{repo.name}/1"})


def test_news_for_an_older_pair_sets_no_count(repo, coduck, server, note, browser):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    entry = server.reviews()["reviews"][0]
    profile = browser.new_context(viewport={"width": 1400, "height": 900})
    listing = profile.new_page()
    reads: list = []

    def news(route) -> None:
        reads.append(route)
        if len(reads) not in (1, 3):
            route.continue_()

    listing.route(lambda url: urlsplit(url).path == f"/api/reviews/{repo.name}/1/news", news)
    unread = row(listing, f"{repo.name}/1").locator("[data-cd=unread]")
    listing.goto(server.url("/"))
    expect_rows(listing, {f"{repo.name}/1"})
    listing.wait_for_timeout(500)
    assert len(reads) == 1
    other = profile.new_page()
    other.goto(server.url("/api/version"))
    other.evaluate(STORE, [entry["id"], entry["version"], "ab" * 20])
    expect(unread).to_contain_text("1 new")

    reads[0].fulfill(status=200, content_type="application/json", body=json.dumps({"commits": 50, "actions": 49}))
    listing.wait_for_timeout(500)

    expect(unread).to_contain_text("1 new")

    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))

    expect(listing.locator("[data-cd=list-changed]")).to_be_visible()
    expect(unread).to_contain_text("1 new")
    listing.wait_for_timeout(500)
    assert len(reads) == 3
    reads[2].continue_()


def test_a_removal_that_succeeds_waits_for_a_fresh_listing(repo, coduck, server, note, page, tmp_path):
    gone = g.make_repo(tmp_path / "gone", name="gone")
    coduck.ok(gone.worktree, "open", note("# A repo that goes away\n"))
    shutil.rmtree(tmp_path / "gone")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    failing = {"next": False}

    def listing(route) -> None:
        if failing["next"]:
            failing["next"] = False
            route.fulfill(status=503, content_type="application/json", body=json.dumps({"error": "the listing is down for a moment"}))
        else:
            route.continue_()

    deletes: list = []
    page.route(is_listing, listing)
    page.route(lambda url: urlsplit(url).path == "/api/repos/gone", lambda route: deletes.append(route))
    missing = page.locator('[data-cd=missing-repo][data-repo="gone"]')
    page.goto(server.url("/"))
    expect(missing).to_have_count(1)
    failing["next"] = True
    missing.locator("[data-cd=remove-repo]").click()
    pumped(page, lambda: deletes)
    page.evaluate("() => { window.rowBefore = document.querySelector('[data-cd=row]'); }")

    page.wait_for_timeout(3500)

    assert page.evaluate("() => document.querySelector('[data-cd=row]') === window.rowBefore")

    with page.expect_response(lambda response: is_listing(response.url) and response.status == 503):
        deletes[0].continue_()
    page.wait_for_timeout(300)

    assert [r["name"] for r in server.reviews()["repos"]] == [repo.name]
    expect(page.locator(".notice.fail")).to_have_count(0)
    expect(missing.locator("[data-cd=remove-repo]")).to_be_disabled()
    expect(missing).to_have_count(0)

    bar = page.locator("[data-cd=list-changed]")
    shutil.rmtree(repo.root.parent)
    expect(bar).to_be_visible()
    page.locator("[data-cd=list-show]").click()
    page.route(lambda url: urlsplit(url).path == f"/api/repos/{repo.name}", lambda route: route.fulfill(status=500, content_type="application/json", body=json.dumps({"error": "the repo list is busy"})))
    page.locator(f'[data-cd=missing-repo][data-repo="{repo.name}"] [data-cd=remove-repo]').click()
    expect(page.locator(".notice.fail")).to_contain_text("the repo list is busy")

    server.delete(f"/api/repos/{repo.name}").expect_ok()
    expect(bar).to_be_visible()
    page.locator("[data-cd=list-show]").click()

    expect(page.locator("#lists")).to_contain_text("No repos are registered")
    expect(page.locator(".notice.fail")).to_contain_text("the repo list is busy")


def test_only_failed_files_are_read_again(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opening = g.history(repo.root, "refs/coduck/1")[-1]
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
    page.goto(server.url(f"/r/{repo.name}/1"))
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


def test_project_menu_waits_for_the_reload_after_a_save(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    docs = g.branch_worktree(repo, "docs", {"docs.txt": "docs\n"}, "Add docs")
    coduck.ok(docs, "open", "-p", "duck-docs", note("# Add docs\n"))
    view = f"/api/reviews/{repo.name}/1"
    held: list = []
    holding = {"next": False}

    def review_view(route) -> None:
        if holding["next"]:
            holding["next"] = False
            held.append(route)
        else:
            route.continue_()

    page.route(lambda url: urlsplit(url).path == view, review_view)
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator("[data-cd=commit-list] [data-cd=commit]")).to_have_count(1)
    page.locator("[data-cd=change-project]").click()
    holding["next"] = True

    page.locator('[data-cd=project-choice][data-project="duck-docs"]').click()
    pumped(page, lambda: held)

    assert g.read_review(repo.root, 1).review["project"] == "duck-docs"
    expect(page.locator("[data-cd=project-input]")).to_be_disabled()
    expect(page.locator('[data-cd=project-choice][data-project="duck-docs"]')).to_be_disabled()
    expect(page.locator("[data-cd=project-none]")).to_be_disabled()

    held[0].fulfill(status=500, content_type="application/json", body=json.dumps({"error": "the review is out of reach"}))

    expect(page.locator("#toast")).to_contain_text("Saved, but the page could not refresh")
    expect(page.locator("[data-cd=project-choice]")).to_have_count(0)

    posts: list = []
    page.route(lambda url: urlsplit(url).path == f"{view}/project", lambda route: posts.append(route))
    page.locator("[data-cd=change-project]").click()
    page.locator("[data-cd=project-none]").click()
    pumped(page, lambda: posts)
    page.locator(".prhead h1").click()
    expect(page.locator("[data-cd=project-none]")).to_have_count(0)

    posts[0].fulfill(status=500, content_type="application/json", body=json.dumps({"error": "the project list is busy"}))

    expect(page.locator("#toast")).to_contain_text("The project did not change: the project list is busy")

    page.locator("[data-cd=change-project]").click()
    page.locator("[data-cd=project-none]").click()
    pumped(page, lambda: len(posts) == 2)
    page.locator("[data-cd=menu]").click()
    expect(page.locator("[data-cd=menu-panel]")).to_be_visible()

    posts[1].continue_()

    expect(page.locator("[data-cd=project]")).to_have_attribute("data-project", "")
    expect(page.locator("[data-cd=menu-panel]")).to_be_visible()


def test_a_slow_news_answer_holds_back_no_other_row(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))
    slow = f"/api/reviews/{repo.name}/1/news"
    held: list = []

    def news(route) -> None:
        if urlsplit(route.request.url).path == slow:
            held.append(route)
        else:
            route.continue_()

    page.route(lambda url: urlsplit(url).path.endswith("/news"), news)
    page.goto(server.url("/"))

    expect(row(page, f"{repo.name}/2").locator("[data-cd=unread]")).to_contain_text("2 new")
    expect(row(page, f"{repo.name}/1").locator("[data-cd=unread]")).to_have_count(0)
    assert len(held) == 1

    held[0].continue_()

    expect(row(page, f"{repo.name}/1").locator("[data-cd=unread]")).to_contain_text("2 new")
