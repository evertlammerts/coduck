"""Rules 50 and 53 to 55 in the page: the state of a review on its header and its row, what is new for the reviewer
on the row, the question Approve asks while threads are unresolved, and the keys j and k, driven through the page's
data-rl test hooks."""

import re
import time
from datetime import UTC, datetime

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g

TROUBLESHOOTING = (21, 22)
HOUR = 3600
DAY = 24 * HOUR
REVIEWS = "(rows) => rows.map((row) => row.dataset.review)"
FLASHED = re.compile(r"\bflash\b")

expect.set_options(timeout=10_000)


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield page
            assert errors == []
        finally:
            browser.close()


def pumped(page, check, timeout: float = 10) -> None:
    """Waits until check holds while letting the page run, so that its routed requests reach their handlers."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        page.wait_for_timeout(100)


def until(check, timeout: float = 10):
    deadline = time.monotonic() + timeout
    while not (value := check()):
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        time.sleep(0.1)
    return value


def section(page, name: str):
    return page.locator(f"[data-rl=section][data-section={name}]")


def row(page, review: str):
    return page.locator(f'[data-rl=row][data-review="{review}"]')


def expect_rows(scope, expected: list[str]) -> None:
    """Waits until the scope shows a row for exactly the reviews expected, in their order."""
    deadline = time.monotonic() + 10
    while (found := scope.locator("[data-rl=row]").evaluate_all(REVIEWS)) != expected:
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows are {found}, not {expected}")
        time.sleep(0.1)


def aged_branch(repo, name: str, when: int):
    """A new branch from main in a worktree of its own, with one commit made at when."""
    path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
    g.restamp(path, when)
    return path


def listed(server, repo, number: int = 1) -> dict:
    (found,) = [r for r in server.reviews()["reviews"] if (r["repo"], r["number"]) == (repo.name, number)]
    return found


def expect_status(chip, status: str, text: str) -> None:
    expect(chip).to_have_attribute("data-status", status)
    expect(chip).to_have_text(text)


def test_page_shows_the_state_of_a_review(repo, redline, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    chip = page.locator("[data-rl=status]")
    page.goto(server.url(f"/r/{repo.name}/1"))

    expect_status(chip, "needs-input", "Needs input")

    server.post_all(repo.name, 1, "approve").expect_ok()

    expect_status(chip, "approved", "Approved")

    redline.ok(repo.worktree, "ready")

    expect_status(chip, "ready", "Ready")

    page.goto(server.url("/"))

    expect_status(row(page, "demo/1").locator("[data-rl=status]"), "ready", "Ready")

    page.goto(server.url(f"/r/{repo.name}/1"))
    redline.ok(repo.worktree, "reply", "conversation", note("A check failed upstream; the fix follows."))

    expect_status(chip, "needs-input", "Needs input")
    expect(page.locator('[data-rl=thread][data-thread="conversation"] [data-rl=ready-event]')).to_contain_text("gave the ready signal")

    server.done(repo.name, 1).expect_ok()

    expect(page.locator(".prhead")).to_contain_text("Done")
    expect(chip).to_have_count(0)


def test_row_shows_the_state_and_what_is_new(repo, redline, server, note, page):
    now = int(time.time())
    g.restamp(repo.worktree, now - 8 * DAY)
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opened = datetime.fromtimestamp(now - 8 * DAY, UTC).isoformat(timespec="seconds")
    g.rewrite_review(repo.root, 1, g.read_review(repo.root, 1).review | {"opened": opened}, when=now - 8 * DAY)
    drafted = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    g.wait_past(int(datetime.fromisoformat(drafted["at"]).timestamp()))
    worktrees = {n: aged_branch(repo, name, now - HOUR) for n, name in ((2, "ready"), (3, "answered"), (4, "approved"))}
    for n, path in worktrees.items():
        redline.ok(path, "open", note(f"# Add {path.name}\n"))
    server.post_all(repo.name, 2, "approve").expect_ok()
    redline.ok(worktrees[2], "ready")
    # Open, the latest activity first: demo/3 was answered after demo/4 was approved, demo/1 has only a draft.
    server.post_all(repo.name, 4, "approve").expect_ok()
    g.wait_past(g.committer_time(repo.root, "refs/redline/4"))
    server.act_ok(repo.name, 3, "direct", "reply", thread="conversation", body="Add a test, please.")
    redline.ok(worktrees[3], "reply", "conversation", note("The test is in."))
    g.commit_files(worktrees[3], {"test.txt": "test\n"}, "Add a test")
    marks = {n: row(page, f"demo/{n}").locator("[data-rl=new-mark]") for n in (1, 2, 3, 4)}
    badge = page.locator("[data-rl=new-badge]")

    page.goto(server.url("/"))

    expect_rows(section(page, "ready"), ["demo/2"])
    expect_rows(section(page, "open"), ["demo/3", "demo/4", "demo/1"])
    for n, status, text in ((1, "needs-input", "Needs input"), (2, "ready", "Ready"), (3, "needs-input", "Needs input"), (4, "approved", "Approved")):
        expect_status(row(page, f"demo/{n}").locator("[data-rl=status]"), status, text)
    expect(marks[1]).to_have_attribute("data-reason", "unreviewed")
    expect(marks[1]).to_have_text("Not reviewed yet, 8d")
    expect(marks[1]).to_have_attribute("title", re.compile("you have not written in it yet; you have drafts to post"))
    expect(marks[2]).to_have_attribute("data-reason", "ready")
    expect(marks[2]).to_contain_text("Said ready")
    expect(marks[3]).to_have_attribute("data-reason", "messages")
    expect(marks[3]).to_contain_text("New messages")
    expect(marks[3]).to_have_attribute("title", re.compile("started a thread or reopened one; the branch has commits since your last write"))
    expect(marks[4]).to_be_hidden()
    expect(badge).to_have_attribute("data-count", "3")
    expect(page).to_have_title("(3) Reviews: redline")
    assert listed(server, repo, 3)["new"] == ["messages", "commits"]

    g.wait_past(g.committer_time(repo.root, "answered"))
    server.act_ok(repo.name, 3, "direct", "reply", thread="conversation", body="Thanks.")

    expect(marks[3]).to_be_hidden()
    expect(badge).to_have_attribute("data-count", "2")
    expect(page.locator("[data-rl=list-changed]")).to_be_hidden()

    redline.ok(worktrees[4], "reply", "conversation", note("Pushed upstream as owner/demo#7."))

    expect(page.locator("[data-rl=list-changed]")).to_be_visible()
    expect(marks[4]).to_be_visible()
    expect(marks[4]).to_have_attribute("data-reason", "messages")
    expect(row(page, "demo/4").locator("[data-rl=status]")).to_have_attribute("data-status", "approved")

    page.locator("[data-rl=list-show]").click()

    expect(row(page, "demo/4").locator("[data-rl=status]")).to_have_attribute("data-status", "needs-input")


def test_the_tasks_tab_shows_the_state_of_the_projects_other_reviews(repo, redline, server, note, page):
    fence = "-" * 3
    g.commit_files(repo.worktree, {"plan/demo.epic.md": f"{fence}\nproject: demo\n{fence}\n\n# Demo epic\n"}, "Add the plan")
    redline.ok(repo.worktree, "open", "-p", "demo", note(g.DESCRIPTION))
    for name in ("approved", "asked"):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        redline.ok(path, "open", "-p", "demo", note(f"# Add {name}\n"))
    server.post_all(repo.name, 2, "approve").expect_ok()
    others = page.locator("[data-rl=project-review]")

    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=tab][data-tab=tasks]").click()

    expect(others).to_have_count(2)
    expect_status(page.locator('[data-rl=project-review][data-review="demo/2"] [data-rl=status]'), "approved", "Approved")
    expect(page.locator('[data-rl=project-review][data-review="demo/3"] [data-rl=status]')).to_have_attribute("data-status", "needs-input")


def test_approve_names_the_unresolved_threads(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    first = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    drafted = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(13, 13), commit=head, body="Refuse an empty list?")
    resolved = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    on_the_description = server.new_thread(repo.name, 1, path=None, side="new", lines=(1, 1), commit=g.commit_of(repo.root, "refs/redline/1"), body="A shorter title?")
    reopened = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not sum?")
    for tid in (resolved, reopened):
        server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    server.act_ok(repo.name, 1, "scratch", "resolve", thread=drafted)
    server.act_ok(repo.name, 1, "scratch", "reopen", thread=reopened)
    new_thread = server.act_ok(repo.name, 1, "scratch", "thread", anchor=server.anchor("notes.txt", "new", (1, 1), head), body="A drafted question.").json["id"]
    ask = page.locator("[data-rl=unresolved]")
    confirm = page.locator("[data-rl=post-confirm]")
    page.goto(server.url(f"/r/{repo.name}/1"))

    page.locator("[data-rl=post-all]").click()

    expect(ask).to_have_count(0)
    expect(confirm).to_have_text("Post review")

    page.locator("[data-rl=verdict][data-verdict=approve]").click()

    expect(ask).to_contain_text("4 threads are not resolved")
    items = ask.locator("[data-rl=unresolved-thread]")
    expect(items).to_have_count(4)
    assert sorted(items.evaluate_all("(found) => found.map((el) => el.dataset.thread || el.dataset.draft)")) == sorted([first, on_the_description, reopened, new_thread])
    expect(ask.locator(f'[data-rl=unresolved-thread][data-draft="{new_thread}"]')).to_contain_text("notes.txt, line 1")
    expect(ask.locator(f'[data-rl=unresolved-thread][data-thread="{first}"]')).to_contain_text("doc.md, lines 21 to 22")
    expect(confirm).to_have_text("Approve anyway")

    page.locator("[data-rl=verdict][data-verdict=comment]").click()

    expect(ask).to_have_count(0)
    expect(confirm).to_have_text("Post review")

    page.locator("[data-rl=verdict][data-verdict=approve]").click()
    ask.locator(f'[data-rl=unresolved-thread][data-thread="{first}"]').click()

    expect(page.locator("[role=dialog]")).to_have_count(0)
    expect(page.locator(f'[data-rl=file][data-path="doc.md"] [data-rl=thread][data-thread="{first}"]')).to_be_in_viewport()

    page.locator("[data-rl=post-all]").click()

    expect(confirm).to_have_text("Approve anyway")

    confirm.click()

    expect(page.locator("[role=dialog]")).to_have_count(0)
    until(lambda: listed(server, repo)["status"] == "approved")
    states = {t["id"]: t["state"] for t in server.review(repo.name, 1)["threads"]}
    assert {tid: states[tid] for tid in (first, drafted, resolved, on_the_description, reopened)} == {first: "open", drafted: "resolved", resolved: "resolved", on_the_description: "open", reopened: "open"}
    assert len(states) == 7


def test_approve_with_all_threads_resolved_asks_nothing(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    resolved = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    drafted = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(13, 13), commit=head, body="Refuse an empty list?")
    server.act_ok(repo.name, 1, "direct", "resolve", thread=resolved)
    server.act_ok(repo.name, 1, "scratch", "resolve", thread=drafted)
    redline.ok(repo.worktree, "reply", "conversation", note("The conversation is no thread to resolve."))
    page.goto(server.url(f"/r/{repo.name}/1"))

    page.locator("[data-rl=post-all]").click()
    page.locator("[data-rl=verdict][data-verdict=approve]").click()

    expect(page.locator("[data-rl=verdict][data-verdict=approve]")).to_have_attribute("aria-checked", "true")
    expect(page.locator("[data-rl=unresolved]")).to_have_count(0)
    expect(page.locator("[data-rl=post-confirm]")).to_have_text("Post review")

    page.locator("[data-rl=post-confirm]").click()

    until(lambda: listed(server, repo)["status"] == "approved")


def test_j_and_k_skip_resolved_threads(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    first = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(13, 13), commit=head, body="On the mean.")
    reopening = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(1, 1), commit=head, body="On the title.")
    resolved = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="On the guide.")
    resolving = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="On delta.")
    for tid in (reopening, resolved):
        server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    server.act_ok(repo.name, 1, "scratch", "reopen", thread=reopening)
    drafted_resolve = server.act_ok(repo.name, 1, "scratch", "resolve", thread=resolving).json["id"]
    draft = server.act_ok(repo.name, 1, "scratch", "thread", anchor=server.anchor("calc.py", "new", (2, 2), head), body="A drafted thread.").json["id"]
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=tab][data-tab=files]").click()
    expect(page.locator("[data-rl=thread]")).to_have_count(4)
    expect(page.locator("[data-rl=draft]")).to_have_count(1)
    page.locator("#col").click(position={"x": 5, "y": 5})

    steps = []
    for key in ("j", "j", "j", "j", "k"):
        page.keyboard.press(key)
        steps.append(page.locator("#navpos").inner_text())

    assert steps == ["Thread 1 of 3", "Thread 2 of 3", "Thread 3 of 3", "No more threads below", "Thread 2 of 3"]
    for tid in (first, reopening):
        expect(page.locator(f'[data-rl=thread][data-thread="{tid}"]')).to_have_class(FLASHED)
    expect(page.locator(f'[data-rl=draft][data-draft="{draft}"]')).to_have_class(FLASHED)
    for tid in (resolved, resolving):
        expect(page.locator(f'[data-rl=thread][data-thread="{tid}"]')).not_to_have_class(FLASHED)

    server.delete(f"/api/reviews/{repo.name}/1/drafts/{drafted_resolve}").expect_ok()
    page.reload()
    page.locator("[data-rl=tab][data-tab=files]").click()
    expect(page.locator(f'[data-rl=thread][data-thread="{resolving}"] [data-rl=message]')).to_have_count(1)
    page.locator("#col").click(position={"x": 5, "y": 5})
    page.keyboard.press("j")

    expect(page.locator("#navpos")).to_have_text("Thread 1 of 4")


def test_approve_waits_for_a_write_on_its_way_and_asks_again(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    held: list = []
    ask = page.locator("[data-rl=unresolved]")
    confirm = page.locator("[data-rl=post-confirm]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=mode] [data-mode=direct]").click()
    page.locator("[data-rl=tab][data-tab=files]").click()
    page.route("**/actions", lambda route: held.append(route) if not held else route.continue_())
    doc = page.locator('[data-rl=file][data-path="doc.md"]')
    doc.locator('[data-rl=line][data-side=new][data-line="21"]').click()
    doc.locator("[data-rl=composer] textarea").fill("Say which status.")
    doc.locator("[data-rl=composer-submit]").click()
    pumped(page, lambda: held)

    page.locator("[data-rl=post-all]").click()
    page.locator("[data-rl=verdict][data-verdict=approve]").click()

    expect(ask).to_have_count(0)

    confirm.click()
    page.wait_for_timeout(500)
    held[0].continue_()

    expect(ask).to_contain_text("1 thread is not resolved")
    expect(confirm).to_have_text("Approve anyway")
    page.wait_for_timeout(500)
    assert [e for e in g.read_review(repo.root, 1).threads.get("conversation", []) if e["type"] == "verdict"] == []

    confirm.click()

    until(lambda: listed(server, repo)["status"] == "approved")


def test_approve_sends_nothing_while_the_review_could_not_be_read_again(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    held: list = []
    failing: list = []
    posted: list = []
    ask = page.locator("[data-rl=unresolved]")
    confirm = page.locator("[data-rl=post-confirm]")
    unread = page.locator("[role=dialog] [data-rl=post-error]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=mode] [data-mode=direct]").click()
    page.locator("[data-rl=tab][data-tab=files]").click()
    page.on("request", lambda request: posted.append(request.url) if request.method == "POST" and request.url.endswith("/post") else None)
    page.route("**/actions", lambda route: held.append(route) if not held else route.continue_())
    page.route(f"**/api/reviews/{repo.name}/1/version", lambda route: route.abort() if failing else route.continue_())
    doc = page.locator('[data-rl=file][data-path="doc.md"]')
    doc.locator('[data-rl=line][data-side=new][data-line="21"]').click()
    doc.locator("[data-rl=composer] textarea").fill("Say which status.")
    doc.locator("[data-rl=composer-submit]").click()
    pumped(page, lambda: held)

    page.locator("[data-rl=post-all]").click()
    page.locator("[data-rl=verdict][data-verdict=approve]").click()
    confirm.click()
    page.wait_for_timeout(500)
    failing.append(True)
    held[0].continue_()

    expect(unread).to_contain_text("could not be read again, so nothing was posted")
    expect(unread).to_contain_text("Reload the page")
    expect(ask).to_have_count(0)
    page.wait_for_timeout(500)
    assert posted == []
    assert [e for e in g.read_review(repo.root, 1).threads.get("conversation", []) if e["type"] == "verdict"] == []

    failing.clear()

    expect(ask).to_contain_text("1 thread is not resolved")
    expect(unread).to_have_count(0)
    expect(confirm).to_have_text("Approve anyway")

    confirm.click()

    until(lambda: listed(server, repo)["status"] == "approved")
    assert len(posted) == 1
