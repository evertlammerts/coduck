"""Rules 50, 53 to 55 and 85 in the page: the state of a review on its header and its row, what is new for the
reviewer on the row, the question Approve asks while threads are unresolved, the keys j and k, and the mark needs
input that a message can carry, driven through the page's data-cd test hooks."""

import re
import time
from datetime import UTC, datetime

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
from conftest import REVIEWER

TROUBLESHOOTING = (21, 22)
HOUR = 3600
DAY = 24 * HOUR
REVIEWS = "(rows) => rows.map((row) => row.dataset.review)"
FLASHED = re.compile(r"\bflash\b")
SESSION = "page-states-worker"
FORK = "page-states-fork"
MARK_LABEL = "Comment and mark not ready"
MARKED = "marked the review as needing input"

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
    return page.locator(f"[data-cd=section][data-section={name}]")


def row(page, review: str):
    return page.locator(f'[data-cd=row][data-review="{review}"]')


def expect_rows(scope, expected: list[str]) -> None:
    """Waits until the scope shows a row for exactly the reviews expected, in their order."""
    deadline = time.monotonic() + 10
    while (found := scope.locator("[data-cd=row]").evaluate_all(REVIEWS)) != expected:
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


def test_page_shows_the_state_of_a_review(repo, coduck, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    chip = page.locator("[data-cd=status]")
    page.goto(server.url(f"/r/{repo.name}/1"))

    expect_status(chip, "needs-input", "Needs input")

    server.post_all(repo.name, 1, "approve").expect_ok()

    expect_status(chip, "approved", "Approved")

    coduck.ok(repo.worktree, "ready")

    expect_status(chip, "ready", "Ready")

    page.goto(server.url("/"))

    expect_status(row(page, "demo/1").locator("[data-cd=status]"), "ready", "Ready")

    page.goto(server.url(f"/r/{repo.name}/1"))
    coduck.ok(repo.worktree, "reply", "conversation", note("A check failed upstream; the fix follows."))

    expect(page.locator('[data-cd=thread][data-thread="conversation"] [data-cd=message]').last).to_contain_text("A check failed upstream")
    expect_status(chip, "ready", "Ready")
    expect(page.locator('[data-cd=thread][data-thread="conversation"] [data-cd=ready-event]')).to_contain_text("gave the ready signal")

    server.done(repo.name, 1).expect_ok()

    expect(page.locator(".prhead")).to_contain_text("Done")
    expect(chip).to_have_count(0)


def test_row_shows_the_state_and_what_is_new(repo, coduck, server, note, page):
    now = int(time.time())
    g.restamp(repo.worktree, now - 8 * DAY)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opened = datetime.fromtimestamp(now - 8 * DAY, UTC).isoformat(timespec="seconds")
    g.rewrite_review(repo.root, 1, g.read_review(repo.root, 1).review | {"opened": opened}, when=now - 8 * DAY)
    drafted = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    g.wait_past(int(datetime.fromisoformat(drafted["at"]).timestamp()))
    worktrees = {n: aged_branch(repo, name, now - HOUR) for n, name in ((2, "ready"), (3, "answered"), (4, "approved"))}
    for n, path in worktrees.items():
        coduck.ok(path, "open", note(f"# Add {path.name}\n"))
    server.post_all(repo.name, 2, "approve").expect_ok()
    coduck.ok(worktrees[2], "ready")
    # Open, the latest activity first: demo/3 was answered after demo/4 was approved, demo/1 has only a draft.
    server.post_all(repo.name, 4, "approve").expect_ok()
    g.wait_past(g.committer_time(repo.root, "refs/coduck/4"))
    server.act_ok(repo.name, 3, "direct", "reply", thread="conversation", body="Add a test, please.")
    coduck.ok(worktrees[3], "reply", "conversation", note("The test is in."))
    g.commit_files(worktrees[3], {"test.txt": "test\n"}, "Add a test")
    marks = {n: row(page, f"demo/{n}").locator("[data-cd=new-mark]") for n in (1, 2, 3, 4)}
    badge = page.locator("[data-cd=menu] [data-cd=new-badge]")

    page.goto(server.url("/"))

    expect_rows(section(page, "ready"), ["demo/2"])
    expect_rows(section(page, "open"), ["demo/3", "demo/4", "demo/1"])
    for n, status, text in ((1, "needs-input", "Needs input"), (2, "ready", "Ready"), (3, "needs-input", "Needs input"), (4, "approved", "Approved")):
        expect_status(row(page, f"demo/{n}").locator("[data-cd=status]"), status, text)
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
    expect(page).to_have_title("(3) Reviews: CoDuck")
    assert listed(server, repo, 3)["new"] == ["messages", "commits"]

    g.wait_past(g.committer_time(repo.root, "answered"))
    server.act_ok(repo.name, 3, "direct", "reply", thread="conversation", body="Thanks.")

    expect(marks[3]).to_be_hidden()
    expect(badge).to_have_attribute("data-count", "2")
    expect(page.locator("[data-cd=list-changed]")).to_be_hidden()

    coduck.ok(worktrees[4], "reply", "conversation", note("Pushed upstream as owner/demo#7."))

    expect(page.locator("[data-cd=list-changed]")).to_be_visible()
    expect(marks[4]).to_be_visible()
    expect(marks[4]).to_have_attribute("data-reason", "messages")
    expect(row(page, "demo/4").locator("[data-cd=status]")).to_have_attribute("data-status", "approved")

    page.locator("[data-cd=list-show]").click()

    expect_rows(section(page, "open"), ["demo/4", "demo/3", "demo/1"])
    expect(row(page, "demo/4").locator("[data-cd=status]")).to_have_attribute("data-status", "approved")


def test_the_tasks_tab_shows_the_state_of_the_projects_other_reviews(repo, coduck, server, note, page):
    fence = "-" * 3
    g.commit_files(repo.worktree, {"plan/demo.epic.md": f"{fence}\nproject: demo\n{fence}\n\n# Demo epic\n"}, "Add the plan")
    coduck.ok(repo.worktree, "open", "-p", "demo", note(g.DESCRIPTION))
    for name in ("approved", "asked"):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        coduck.ok(path, "open", "-p", "demo", note(f"# Add {name}\n"))
    server.post_all(repo.name, 2, "approve").expect_ok()
    others = page.locator("[data-cd=project-review]")

    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-cd=tab][data-tab=tasks]").click()

    expect(others).to_have_count(2)
    expect_status(page.locator('[data-cd=project-review][data-review="demo/2"] [data-cd=status]'), "approved", "Approved")
    expect(page.locator('[data-cd=project-review][data-review="demo/3"] [data-cd=status]')).to_have_attribute("data-status", "needs-input")


def test_approve_names_the_unresolved_threads(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    first = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    drafted = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(13, 13), commit=head, body="Refuse an empty list?")
    resolved = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    on_the_description = server.new_thread(repo.name, 1, path=None, side="new", lines=(1, 1), commit=g.commit_of(repo.root, "refs/coduck/1"), body="A shorter title?")
    reopened = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not sum?")
    for tid in (resolved, reopened):
        server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    server.act_ok(repo.name, 1, "scratch", "resolve", thread=drafted)
    server.act_ok(repo.name, 1, "scratch", "reopen", thread=reopened)
    new_thread = server.act_ok(repo.name, 1, "scratch", "thread", anchor=server.anchor("notes.txt", "new", (1, 1), head), body="A drafted question.").json["id"]
    ask = page.locator("[data-cd=unresolved]")
    confirm = page.locator("[data-cd=post-confirm]")
    page.goto(server.url(f"/r/{repo.name}/1"))

    page.locator("[data-cd=post-all]").click()

    expect(ask).to_have_count(0)
    expect(confirm).to_have_text("Post review")

    page.locator("[data-cd=verdict][data-verdict=approve]").click()

    expect(ask).to_contain_text("4 threads are not resolved")
    items = ask.locator("[data-cd=unresolved-thread]")
    expect(items).to_have_count(4)
    assert sorted(items.evaluate_all("(found) => found.map((el) => el.dataset.thread || el.dataset.draft)")) == sorted([first, on_the_description, reopened, new_thread])
    expect(ask.locator(f'[data-cd=unresolved-thread][data-draft="{new_thread}"]')).to_contain_text("notes.txt, line 1")
    expect(ask.locator(f'[data-cd=unresolved-thread][data-thread="{first}"]')).to_contain_text("doc.md, lines 21 to 22")
    expect(confirm).to_have_text("Approve anyway")

    page.locator("[data-cd=verdict][data-verdict=comment]").click()

    expect(ask).to_have_count(0)
    expect(confirm).to_have_text("Post review")

    page.locator("[data-cd=verdict][data-verdict=approve]").click()
    ask.locator(f'[data-cd=unresolved-thread][data-thread="{first}"]').click()

    expect(page.locator("[role=dialog]")).to_have_count(0)
    expect(page.locator(f'[data-cd=file][data-path="doc.md"] [data-cd=thread][data-thread="{first}"]')).to_be_in_viewport()

    page.locator("[data-cd=post-all]").click()

    expect(confirm).to_have_text("Approve anyway")

    confirm.click()

    expect(page.locator("[role=dialog]")).to_have_count(0)
    until(lambda: listed(server, repo)["status"] == "approved")
    states = {t["id"]: t["state"] for t in server.review(repo.name, 1)["threads"]}
    assert {tid: states[tid] for tid in (first, drafted, resolved, on_the_description, reopened)} == {first: "open", drafted: "resolved", resolved: "resolved", on_the_description: "open", reopened: "open"}
    assert len(states) == 7


def test_approve_with_all_threads_resolved_asks_nothing(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    resolved = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    drafted = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(13, 13), commit=head, body="Refuse an empty list?")
    server.act_ok(repo.name, 1, "direct", "resolve", thread=resolved)
    server.act_ok(repo.name, 1, "scratch", "resolve", thread=drafted)
    coduck.ok(repo.worktree, "reply", "conversation", note("The conversation is no thread to resolve."))
    page.goto(server.url(f"/r/{repo.name}/1"))

    page.locator("[data-cd=post-all]").click()
    page.locator("[data-cd=verdict][data-verdict=approve]").click()

    expect(page.locator("[data-cd=verdict][data-verdict=approve]")).to_have_attribute("aria-checked", "true")
    expect(page.locator("[data-cd=unresolved]")).to_have_count(0)
    expect(page.locator("[data-cd=post-confirm]")).to_have_text("Post review")

    page.locator("[data-cd=post-confirm]").click()

    until(lambda: listed(server, repo)["status"] == "approved")


def test_j_and_k_skip_resolved_threads(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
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
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(page.locator("[data-cd=thread]")).to_have_count(4)
    expect(page.locator("[data-cd=draft]")).to_have_count(1)
    page.locator("#col").click(position={"x": 5, "y": 5})

    steps = []
    for key in ("j", "j", "j", "j", "k"):
        page.keyboard.press(key)
        steps.append(page.locator("#navpos").inner_text())

    assert steps == ["Thread 1 of 3", "Thread 2 of 3", "Thread 3 of 3", "No more threads below", "Thread 2 of 3"]
    for tid in (first, reopening):
        expect(page.locator(f'[data-cd=thread][data-thread="{tid}"]')).to_have_class(FLASHED)
    expect(page.locator(f'[data-cd=draft][data-draft="{draft}"]')).to_have_class(FLASHED)
    for tid in (resolved, resolving):
        expect(page.locator(f'[data-cd=thread][data-thread="{tid}"]')).not_to_have_class(FLASHED)

    server.delete(f"/api/reviews/{repo.name}/1/drafts/{drafted_resolve}").expect_ok()
    page.reload()
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(page.locator(f'[data-cd=thread][data-thread="{resolving}"] [data-cd=message]')).to_have_count(1)
    page.locator("#col").click(position={"x": 5, "y": 5})
    page.keyboard.press("j")

    expect(page.locator("#navpos")).to_have_text("Thread 1 of 4")


def test_approve_waits_for_a_write_on_its_way_and_asks_again(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    held: list = []
    ask = page.locator("[data-cd=unresolved]")
    confirm = page.locator("[data-cd=post-confirm]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    page.locator("[data-cd=tab][data-tab=files]").click()
    page.route("**/actions", lambda route: held.append(route) if not held else route.continue_())
    doc = page.locator('[data-cd=file][data-path="doc.md"]')
    doc.locator('[data-cd=line][data-side=new][data-line="21"]').click()
    doc.locator("[data-cd=composer] textarea").fill("Say which status.")
    doc.locator("[data-cd=composer-submit]").click()
    pumped(page, lambda: held)

    page.locator("[data-cd=post-all]").click()
    page.locator("[data-cd=verdict][data-verdict=approve]").click()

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


def test_approve_sends_nothing_while_the_review_could_not_be_read_again(repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    held: list = []
    failing: list = []
    posted: list = []
    ask = page.locator("[data-cd=unresolved]")
    confirm = page.locator("[data-cd=post-confirm]")
    unread = page.locator("[role=dialog] [data-cd=post-error]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    page.locator("[data-cd=tab][data-tab=files]").click()
    page.on("request", lambda request: posted.append(request.url) if request.method == "POST" and request.url.endswith("/post") else None)
    page.route("**/actions", lambda route: held.append(route) if not held else route.continue_())
    page.route(f"**/api/reviews/{repo.name}/1/version", lambda route: route.abort() if failing else route.continue_())
    doc = page.locator('[data-cd=file][data-path="doc.md"]')
    doc.locator('[data-cd=line][data-side=new][data-line="21"]').click()
    doc.locator("[data-cd=composer] textarea").fill("Say which status.")
    doc.locator("[data-cd=composer-submit]").click()
    pumped(page, lambda: held)

    page.locator("[data-cd=post-all]").click()
    page.locator("[data-cd=verdict][data-verdict=approve]").click()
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


def conversation_of(page):
    return page.locator('[data-cd=thread][data-thread="conversation"]')


def marks_in(repo) -> list[dict]:
    return [e for e in g.read_review(repo.root, 1).threads.get("conversation", []) if e["type"] == "needs-input"]


def test_a_composer_that_posts_at_once_can_mark_the_review_not_ready(repo, coduck, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.post_all(repo.name, 1, "approve").expect_ok()
    coduck.ok(repo.worktree, "ready")
    chip = page.locator("[data-cd=status]")
    conv = page.locator('[data-cd=composer][data-key="conv"]')
    marks = page.locator("[data-cd=composer-mark]")
    doc = page.locator('[data-cd=file][data-path="doc.md"]')
    page.goto(server.url(f"/r/{repo.name}/1"))

    expect_status(chip, "ready", "Ready")
    expect(conv).to_be_visible()
    expect(marks).to_have_count(0)

    page.locator("[data-cd=mode] [data-mode=direct]").click()

    expect(conv.locator("[data-cd=composer-mark]")).to_have_text(MARK_LABEL)
    expect(conv.locator("[data-cd=composer-mark]")).to_be_disabled()

    page.locator("[data-cd=tab][data-tab=files]").click()
    doc.locator(f'[data-act=open-reply][data-id="{tid}"]').click()
    doc.locator('[data-cd=line][data-side=new][data-line="21"]').click()
    reply, comment = (doc.locator(f"[data-cd=composer].kind-{kind}") for kind in ("reply", "comment"))

    expect(reply.locator("[data-cd=composer-mark]")).to_have_text(MARK_LABEL)
    expect(comment.locator("[data-cd=composer-mark]")).to_have_text(MARK_LABEL)

    reply.locator("textarea").fill("Status 1 is enough.")
    reply.locator("[data-cd=composer-submit]").click()

    expect(doc.locator(f'[data-cd=thread][data-thread="{tid}"] [data-cd=message]').last).to_contain_text("Status 1 is enough.")
    expect_status(chip, "ready", "Ready")
    assert marks_in(repo) == []

    comment.locator("textarea").fill("Say so in the title too.")
    comment.locator("[data-cd=composer-mark]").click()

    expect_status(chip, "needs-input", "Needs input")
    expect(marks).to_have_count(0)
    (mark,) = marks_in(repo)
    assert {k: v for k, v in mark.items() if k != "at"} == {"type": "needs-input", "author": REVIEWER, "role": "reviewer"}
    assert sorted(t["events"][-1]["body"] for t in server.review(repo.name, 1)["threads"] if t["events"][-1]["type"] == "message") == ["Say so in the title too.", "Status 1 is enough."]

    page.locator("[data-cd=tab][data-tab=overview]").click()

    expect(conversation_of(page).locator("[data-cd=needs-input-event]")).to_contain_text(f"{REVIEWER} {MARKED}")


def test_post_all_can_mark_the_review_not_ready(repo, coduck, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.post_all(repo.name, 1, "approve").expect_ok()
    chip = page.locator("[data-cd=status]")
    choices = page.locator("[data-cd=verdict]")
    marking = page.locator("[data-cd=verdict][data-verdict=needs-input]")
    confirm = page.locator("[data-cd=post-confirm]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect_status(chip, "approved", "Approved")

    page.locator("[data-cd=post-all]").click()

    expect(choices).to_have_count(3)
    assert choices.evaluate_all("(found) => found.map((el) => el.dataset.verdict)") == ["comment", "approve", "needs-input"]
    expect(marking).to_contain_text(MARK_LABEL)

    marking.click()

    expect(marking).to_have_attribute("aria-checked", "true")
    expect(page.locator("[data-cd=unresolved]")).to_have_count(0)
    expect(confirm).to_be_disabled()

    page.locator('[data-cd=composer][data-key="summary"] textarea').fill("The guide needs a line on status 2.")

    expect(confirm).to_have_text("Post review")
    expect(confirm).to_be_enabled()

    confirm.click()

    expect(page.locator("[role=dialog]")).to_have_count(0)
    expect_status(chip, "needs-input", "Needs input")
    expect(conversation_of(page).locator("[data-cd=needs-input-event]")).to_contain_text(f"{REVIEWER} {MARKED}")
    expect(conversation_of(page)).to_contain_text("The guide needs a line on status 2.")
    events = g.read_review(repo.root, 1).threads["conversation"]
    assert [(e["type"], e.get("verdict")) for e in events[-2:]] == [("verdict", "comment"), ("needs-input", None)]

    page.locator("[data-cd=post-all]").click()

    expect(choices).to_have_count(2)
    expect(marking).to_have_count(0)


def test_the_mark_is_offered_only_on_an_approved_or_ready_review(repo, coduck, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    chip = page.locator("[data-cd=status]")
    conv = page.locator('[data-cd=composer][data-key="conv"]')
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-cd=mode] [data-mode=direct]").click()

    expect_status(chip, "needs-input", "Needs input")
    expect(conv).to_be_visible()
    expect(page.locator("[data-cd=composer-mark]")).to_have_count(0)

    page.locator("[data-cd=post-all]").click()

    expect(page.locator("[data-cd=verdict]")).to_have_count(2)
    expect(page.locator("[data-cd=verdict][data-verdict=needs-input]")).to_have_count(0)

    page.locator("[role=dialog] [data-act=modal-close]").first.click()
    server.post_all(repo.name, 1, "approve").expect_ok()

    expect_status(chip, "approved", "Approved")
    expect(conv.locator("[data-cd=composer-mark]")).to_have_count(1)

    page.locator("[data-cd=mode] [data-mode=scratch]").click()

    expect(page.locator("[data-cd=composer-mark]")).to_have_count(0)


def test_the_conversation_shows_who_marked_the_review(repo, coduck, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.post_all(repo.name, 1, "approve").expect_ok()
    coduck.ok(repo.worktree, "-n", SESSION, "reply", "-i", tid, note("Which status do you want?"))
    coduck.ok(repo.worktree, "-n", FORK, "reply", "-w", "-i", "conversation", note("Status 2, as we agreed."))
    lines = conversation_of(page).locator("[data-cd=needs-input-event]")
    page.goto(server.url(f"/r/{repo.name}/1"))

    expect(lines).to_have_count(2)
    expect(lines.nth(0)).to_contain_text(f"{SESSION} {MARKED}")
    expect(lines.nth(1)).to_contain_text(MARKED)
    expect(lines.nth(1)).to_contain_text(REVIEWER)
    expect(lines.nth(1).locator("[data-cd=through]")).to_have_text(f"through {FORK}")
    assert conversation_of(page).locator("[data-cd=message], [data-cd=needs-input-event]").evaluate_all("(found) => found.map((el) => el.dataset.cd)") == ["needs-input-event", "message", "needs-input-event"]


def test_a_plain_message_leaves_a_ready_review_in_ready(repo, coduck, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.post_all(repo.name, 1, "approve").expect_ok()
    coduck.ok(repo.worktree, "ready")
    mark = row(page, "demo/1").locator("[data-cd=new-mark]")
    page.goto(server.url("/"))

    expect_rows(section(page, "ready"), ["demo/1"])
    expect_rows(section(page, "open"), [])

    coduck.ok(repo.worktree, "reply", "conversation", note("Pushed upstream as owner/demo#7."))

    expect(mark).to_have_attribute("data-reason", "messages")

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="I merged it.")

    expect(mark).to_be_hidden()
    expect(page.locator("[data-cd=list-changed]")).to_be_hidden()

    page.reload()

    expect_rows(section(page, "ready"), ["demo/1"])
    expect_rows(section(page, "open"), [])
    expect_status(row(page, "demo/1").locator("[data-cd=status]"), "ready", "Ready")

    coduck.ok(repo.worktree, "reply", "-i", "conversation", note("A check failed upstream: the fix is the next commit."))

    expect(page.locator("[data-cd=list-changed]")).to_be_visible()

    page.locator("[data-cd=list-show]").click()

    expect_rows(section(page, "open"), ["demo/1"])
    expect_rows(section(page, "ready"), [])
    expect_status(row(page, "demo/1").locator("[data-cd=status]"), "needs-input", "Needs input")


def test_post_all_forgets_the_marked_choice_once_the_review_no_longer_offers_it(repo, coduck, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.post_all(repo.name, 1, "approve").expect_ok()
    chip = page.locator("[data-cd=status]")
    choices = page.locator("[data-cd=verdict]")
    commenting = page.locator("[data-cd=verdict][data-verdict=comment]")
    marking = page.locator("[data-cd=verdict][data-verdict=needs-input]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect_status(chip, "approved", "Approved")
    page.locator("[data-cd=post-all]").click()
    marking.click()
    expect(marking).to_have_attribute("aria-checked", "true")

    coduck.ok(repo.worktree, "reply", "-i", "conversation", note("A check failed upstream: the fix is the next commit."))

    expect_status(chip, "needs-input", "Needs input")
    expect(choices).to_have_count(2)
    expect(commenting).to_have_attribute("aria-checked", "true")

    server.post_all(repo.name, 1, "approve").expect_ok()

    expect_status(chip, "approved", "Approved")
    expect(choices).to_have_count(3)
    expect(commenting).to_have_attribute("aria-checked", "true")
    expect(marking).to_have_attribute("aria-checked", "false")

    page.locator('[data-cd=composer][data-key="summary"] textarea').fill("Seen the fix.")
    page.locator("[data-cd=post-confirm]").click()

    expect(page.locator("[role=dialog]")).to_have_count(0)
    expect(conversation_of(page)).to_contain_text("Seen the fix.")
    expect_status(chip, "approved", "Approved")
    events = g.read_review(repo.root, 1).threads["conversation"]
    assert (events[-1]["type"], events[-1]["verdict"], len(marks_in(repo))) == ("verdict", "comment", 1)


def test_ctrl_enter_posts_a_message_without_the_mark(repo, coduck, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.post_all(repo.name, 1, "approve").expect_ok()
    chip = page.locator("[data-cd=status]")
    conv = page.locator('[data-cd=composer][data-key="conv"]')
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    expect(conv.locator("[data-cd=composer-mark]")).to_have_text(MARK_LABEL)

    conv.locator("textarea").fill("Seen, thanks.")
    conv.locator("textarea").press("Control+Enter")

    expect(conversation_of(page).locator("[data-cd=message]").last).to_contain_text("Seen, thanks.")
    expect_status(chip, "approved", "Approved")
    assert marks_in(repo) == []
    assert g.read_review(repo.root, 1).threads["conversation"][-1]["body"] == "Seen, thanks."
