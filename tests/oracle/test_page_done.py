"""Rules 34, 35 and 48 in the page: an approved review's row, Done with its note and the links in it, and the
list's section of finished reviews, driven through the page's data-rl test hooks."""

import time
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g

HOUR = 3600
DAY = 24 * HOUR
NOTE = "Landed upstream in owner/demo#7."
REVIEWS = "(rows) => rows.map((row) => row.dataset.review)"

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


def finished_at(repo, number: int, when: int) -> None:
    """Makes a finished review look as if it finished at when, in seconds since the epoch."""
    stamp = datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")
    g.rewrite_review(repo.root, number, g.read_review(repo.root, number).review | {"finished": stamp})


def test_row_shows_an_approved_review(repo, redline, server, note, page):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(second, int(time.time()) - HOUR)
    redline.ok(second, "open", note("# Add second\n"))
    server.post_all(repo.name, 1, "approve").expect_ok()
    g.wait_past(g.committer_time(repo.root, "refs/redline/1"))
    server.post_all(repo.name, 2, "comment", "Over to you.").expect_ok()

    page.goto(server.url("/"))

    expect_rows(section(page, "agent"), ["demo/2", "demo/1"])
    expect(row(page, "demo/1").locator("[data-rl=approved]")).to_have_text("Approved")
    expect(row(page, "demo/2").locator("[data-rl=approved]")).to_have_count(0)

    g.wait_past(g.committer_time(repo.root, "refs/redline/1"))
    redline.ok(repo.worktree, "reply", "conversation", note("Pushed upstream as owner/demo#7."))
    expect(page.locator("[data-rl=list-changed]")).to_be_visible()
    page.locator("[data-rl=list-show]").click()

    expect_rows(section(page, "you"), ["demo/1"])
    expect(row(page, "demo/1").locator("[data-rl=approved]")).to_have_count(0)


def test_page_marks_a_review_done_with_a_note(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    draft = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Not posted yet.").json["id"]
    page.goto(server.url(f"/r/{repo.name}/1"))
    done = page.locator("[data-rl=done]")
    field = page.locator("[data-rl=done-note]")

    expect(page.locator("[data-rl=merge], [data-rl=close]")).to_have_count(0)
    expect(done).to_be_disabled()
    expect(page.locator("[data-rl=finish-held]")).to_contain_text("Post or drop your 1 draft first")

    page.locator(f'[data-act=draft-delete][data-id="{draft}"]').click()

    expect(done).to_be_enabled()

    done.click()

    expect(page.locator("[data-rl=done-pending]")).to_contain_text("1 pending edit")
    expect(page.locator("[data-rl=done-pending]")).to_contain_text("never be taken in")

    field.fill("x" * 201)
    page.locator("[data-rl=done-confirm]").click()

    expect(page.locator("[data-rl=done-error]")).to_be_visible()
    expect(field).to_have_value("x" * 201)
    assert g.read_review(repo.root, 1).review["state"] == "open"

    field.fill(NOTE)
    page.locator("[data-rl=done-confirm]").click()

    expect(page.locator(".prhead .state")).to_have_text("Done")
    expect(page.locator("[data-rl=finish] [data-rl=note]")).to_have_text(NOTE)
    expect(page.locator("[data-rl=finished]")).to_contain_text("messages post at once")
    expect(done).to_have_count(0)
    expect(field).to_have_count(0)
    review = g.read_review(repo.root, 1)
    assert (review.review["state"], review.review["note"]) == ("done", NOTE)
    assert [e["state"] for e in review.edits.values()] == ["pending"]


def test_list_shows_done_reviews_in_their_section(repo, redline, server, note, page):
    now = int(time.time())
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    for name in ("second", "third", "fourth", "fifth", "sixth"):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        redline.ok(path, "open", note(f"# Add {name}\n"))
    start = g.commit_of(repo.root, "main")
    server.done(repo.name, 2, NOTE).expect_ok()
    server.done(repo.name, 3).expect_ok()
    g.finished_before(repo.root, 4, "merged", mergeCommit=g.land(repo, "fourth"), mergedBase=start, mergedHead=g.commit_of(repo.root, "fourth"))
    g.finished_before(repo.root, 5, "closed", closedBase=start, closedHead=g.commit_of(repo.root, "fifth"))
    server.done(repo.name, 6, "Dropped long ago.").expect_ok()
    for number, days in ((2, 1), (3, 2), (4, 3), (5, 4), (6, 20)):
        finished_at(repo, number, now - days * DAY)
    done = section(page, "done")

    page.goto(server.url("/"))

    expect_rows(done, ["demo/2", "demo/3", "demo/4", "demo/5"])
    assert page.locator("[data-rl=section]").evaluate_all("(found) => found.map((s) => s.dataset.section)") == ["you", "agent", "done"]
    expect(done).to_contain_text("Recently done")
    expect(row(page, "demo/2")).to_contain_text("Done")
    expect(row(page, "demo/2").locator("[data-rl=note]")).to_have_text(NOTE)
    expect(row(page, "demo/3")).to_contain_text("Done")
    expect(row(page, "demo/3").locator("[data-rl=note]")).to_have_count(0)
    expect(row(page, "demo/4")).to_contain_text("Merged")
    expect(row(page, "demo/5")).to_contain_text("Closed")

    page.locator("[data-rl=done-window] [data-window='30']").click()

    expect_rows(done, ["demo/2", "demo/3", "demo/4", "demo/5", "demo/6"])
    assert parse_qs(urlsplit(page.url).query)["done"] == ["30"]

    page.goto(server.url("/?done=30"))

    expect_rows(done, ["demo/2", "demo/3", "demo/4", "demo/5", "demo/6"])

    page.goto(server.url(f"/r/{repo.name}/4"))

    expect(page.locator(".prhead .state")).to_have_text("Merged")
    expect(page.locator("[data-rl=finish]")).to_contain_text("Merged")
    expect(page.locator("[data-rl=done]")).to_have_count(0)


class Held:
    """Holds every request to the pattern while armed, to be let through or answered by the test."""

    def __init__(self, page, pattern: str) -> None:
        self.armed = True
        self.routes: list = []
        page.route(pattern, self.handle)

    def handle(self, route) -> None:
        if self.armed:
            self.routes.append(route)
        else:
            route.continue_()


def pumped(page, check, timeout: float = 10) -> None:
    """Waits until check holds while letting the page run, so that its routed requests reach their handlers."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        page.wait_for_timeout(100)


def test_done_waits_for_a_save_on_its_way_and_asks_again(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(21, 22), commit=g.head(repo.worktree), body="```suggestion\nIt fails loudly.\n```")
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=mode] [data-mode=direct]").click()
    page.locator("[data-rl=tab][data-tab=files]").click()
    held = Held(page, "**/actions")
    page.locator(f'[data-rl=thread][data-thread="{tid}"] [data-rl=apply]').click()
    pumped(page, lambda: held.routes)
    page.locator("[data-rl=tab][data-tab=overview]").click()
    page.locator("[data-rl=done]").click()

    expect(page.locator("[data-rl=done-pending]")).to_have_count(0)

    page.locator("[data-rl=done-confirm]").click()
    page.wait_for_timeout(1000)

    assert g.read_review(repo.root, 1).review["state"] == "open"

    refused: list[str] = []

    def the_refresh_after_the_apply_fails_once(route) -> None:
        if refused:
            route.continue_()
        else:
            refused.append(route.request.url)
            route.fulfill(status=503, content_type="application/json", body='{"error": "down for a moment"}')

    page.route(f"**/api/reviews/{repo.name}/1/version", the_refresh_after_the_apply_fails_once)
    held.armed = False
    held.routes[0].continue_()

    expect(page.locator("[data-rl=done-pending]")).to_contain_text("1 pending edit")
    assert refused
    expect(page.locator("[data-rl=done-error]")).to_contain_text("changed")
    review = g.read_review(repo.root, 1)
    assert (review.review["state"], [e["state"] for e in review.edits.values()]) == ("open", ["pending"])

    page.locator("[data-rl=done-confirm]").click()

    expect(page.locator(".prhead .state")).to_have_text("Done")


def test_the_done_dialog_keeps_its_note_when_the_review_is_finished_elsewhere(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=done]").click()
    page.locator("[data-rl=done-note]").fill("Typed here and not sent.")

    server.done(repo.name, 1, NOTE).expect_ok()

    expect(page.locator("[data-rl=done-finished]")).to_be_visible()
    expect(page.locator("[data-rl=done-note]")).to_have_value("Typed here and not sent.")
    expect(page.locator("[data-rl=done-confirm]")).to_be_disabled()
    assert g.read_review(repo.root, 1).review["note"] == NOTE


def test_a_done_or_a_change_of_base_refused_after_its_dialog_closed_says_why(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.create_branch(repo.root, "stable", "main")
    page.goto(server.url(f"/r/{repo.name}/1"))
    toast = page.locator("#toast")

    for path, opening, field, value, confirm in (
        ("**/done", "[data-rl=done]", "[data-rl=done-note]", NOTE, "[data-rl=done-confirm]"),
        ("**/base", "[data-rl=change-base]", "[data-rl=base-input]", "stable", "[data-rl=base-confirm]"),
    ):
        held = Held(page, path)
        page.locator(opening).click()
        page.locator(field).fill(value)
        page.locator(confirm).click()
        pumped(page, lambda held=held: held.routes)
        page.keyboard.press("Escape")

        expect(page.locator(field)).to_have_count(0)

        held.routes[0].fulfill(status=409, content_type="application/json", body=f'{{"error": "Refused for the test at {path}."}}')

        expect(toast).to_contain_text(f"Refused for the test at {path}.")
        page.unroute(path)

    record = g.read_review(repo.root, 1).review
    assert (record["state"], record["base"]) == ("open", "refs/heads/main")


def test_a_done_whose_refresh_fails_shows_the_review_finished_and_says_so(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    answered: list[bool] = []
    refused: list[str] = []

    def done_lands(route) -> None:
        answer = route.fetch()
        answered.append(True)
        route.fulfill(response=answer)

    def refreshes_fail_after_it(route) -> None:
        if answered:
            refused.append(route.request.url)
            route.fulfill(status=503, content_type="application/json", body='{"error": "down for a moment"}')
        else:
            route.continue_()

    page.goto(server.url(f"/r/{repo.name}/1"))
    page.route("**/done", done_lands)
    page.route(f"**/api/reviews/{repo.name}/1/version", refreshes_fail_after_it)
    page.locator("[data-rl=done]").click()
    page.locator("[data-rl=done-note]").fill(NOTE)
    page.locator("[data-rl=done-confirm]").click()

    expect(page.locator("#toast")).to_contain_text("could not refresh: down for a moment")
    expect(page.locator(".prhead .state")).to_have_text("Done")
    expect(page.locator("[data-rl=done], [data-rl=post-all], [data-rl=mode], [data-rl=edit-description]")).to_have_count(0)
    pumped(page, lambda: len(refused) >= 2)
    expect(page.locator(".prhead .state")).to_have_text("Done")
    assert g.read_review(repo.root, 1).review["state"] == "done"


def test_the_page_takes_the_review_as_done_the_moment_done_lands(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    sent: list[str] = []
    refreshes: list = []

    def done_lands(route) -> None:
        answer = route.fetch()
        sent.append(route.request.url)
        route.fulfill(response=answer)

    def refresh_held_after_it(route) -> None:
        if sent and not refreshes:
            refreshes.append(route)
        else:
            route.continue_()

    page.goto(server.url(f"/r/{repo.name}/1"))
    page.route("**/done", done_lands)
    page.route(f"**/api/reviews/{repo.name}/1/version", refresh_held_after_it)
    page.locator("[data-rl=done]").click()
    page.locator("[data-rl=done-confirm]").click()
    pumped(page, lambda: refreshes)

    expect(page.locator("[data-rl=done], [data-rl=done-confirm], [data-rl=post-all]")).to_have_count(0)
    expect(page.locator(".prhead .state")).to_have_text("Done")

    refreshes[0].continue_()

    expect(page.locator("#toast")).to_have_text("The review is done.")
    page.wait_for_timeout(1000)
    assert len(sent) == 1
    assert g.read_review(repo.root, 1).review["state"] == "done"


def test_post_all_and_change_base_dialogs_take_nothing_once_the_review_is_finished(repo, redline, server, note, page):
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Add second\n"))
    g.create_branch(repo.root, "stable", "main")
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=post-all]").click()
    page.locator('textarea[data-key="summary"]').fill("A summary kept to be copied.")
    page.locator("[data-rl=verdict][data-verdict=approve]").click()

    server.done(repo.name, 1).expect_ok()

    expect(page.locator("[data-rl=post-finished]")).to_be_visible()
    expect(page.locator("[data-rl=post-confirm]")).to_be_disabled()
    expect(page.locator('textarea[data-key="summary"]')).to_have_value("A summary kept to be copied.")

    page.goto(server.url(f"/r/{repo.name}/2"))
    page.locator("[data-rl=change-base]").click()
    page.locator("[data-rl=base-input]").fill("stable")

    server.done(repo.name, 2).expect_ok()

    expect(page.locator("[data-rl=base-finished]")).to_be_visible()
    expect(page.locator("[data-rl=base-confirm]")).to_be_disabled()
    expect(page.locator("[data-rl=base-input]")).to_have_value("stable")
    assert [g.read_review(repo.root, n).review["state"] for n in (1, 2)] == ["done", "done"]
    assert "conversation" not in g.read_review(repo.root, 1).threads


LINKED_NOTE = "Landed in owner/demo#7, its run at https://example.invalid/runs/42."
LINKS = "(found) => found.map((a) => [a.textContent, a.getAttribute('href'), a.target])"


def nowhere_else(page, server) -> None:
    """Answers every request for another site in the page's browser with a page of its own, so a link opens without
    the network."""
    page.context.route(lambda url: not url.startswith(server.url("/")), lambda route: route.fulfill(status=200, content_type="text/plain", body="another site"))


def opened_by(page, link) -> str:
    """The address of the tab that a click on the link opens."""
    with page.context.expect_page() as opened:
        link.click()
    opened.value.wait_for_load_state()
    return opened.value.url


def test_a_done_note_links_the_pull_request_it_names(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.done(repo.name, 1, LINKED_NOTE).expect_ok()
    nowhere_else(page, server)
    expected = [["owner/demo#7", "https://github.com/owner/demo/issues/7", "_blank"], ["https://example.invalid/runs/42", "https://example.invalid/runs/42", "_blank"]]
    on_row = row(page, "demo/1").locator("[data-rl=note]")

    page.goto(server.url("/"))

    expect(on_row).to_have_text(LINKED_NOTE)
    assert on_row.locator("a").evaluate_all(LINKS) == expected
    assert opened_by(page, on_row.locator("a").first) == "https://github.com/owner/demo/issues/7"
    page.wait_for_timeout(500)
    assert page.url == server.url("/")
    expect(row(page, "demo/1")).to_be_visible()

    page.goto(server.url(f"/r/{repo.name}/1"))
    in_review = page.locator("[data-rl=finish] [data-rl=note]")

    expect(in_review).to_have_text(LINKED_NOTE)
    assert in_review.locator("a").evaluate_all(LINKS) == expected
    assert opened_by(page, in_review.locator("a").last) == "https://example.invalid/runs/42"
    assert page.url == server.url(f"/r/{repo.name}/1")


def test_a_done_note_with_markup_stays_text(repo, redline, server, note, page):
    marked = """<b>"Tom & Jerry's"</b> landed in owner/demo#7 &amp; <i>more"""
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.done(repo.name, 1, marked).expect_ok()
    on_row = row(page, "demo/1").locator("[data-rl=note]")
    in_review = page.locator("[data-rl=finish] [data-rl=note]")

    page.goto(server.url("/"))

    expect(on_row).to_have_text(marked)
    assert on_row.locator("a").evaluate_all(LINKS) == [["owner/demo#7", "https://github.com/owner/demo/issues/7", "_blank"]]
    expect(on_row.locator("b, i")).to_have_count(0)

    page.goto(server.url(f"/r/{repo.name}/1"))

    expect(in_review).to_have_text(marked)
    assert in_review.locator("a").evaluate_all(LINKS) == [["owner/demo#7", "https://github.com/owner/demo/issues/7", "_blank"]]
    expect(in_review.locator("b, i")).to_have_count(0)


def test_a_done_note_links_whole_addresses(repo, redline, server, note, page):
    wrapped = "https://example.invalid/Change_(review)"
    named = "https://example.invalid/review/O'Reilly"
    whole = f"See {wrapped}, ({wrapped}) and {named}, then {wrapped}."
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.done(repo.name, 1, whole).expect_ok()
    on_row = row(page, "demo/1").locator("[data-rl=note]")

    page.goto(server.url("/"))

    expect(on_row).to_have_text(whole)
    assert [href for _, href, _ in on_row.locator("a").evaluate_all(LINKS)] == [wrapped, wrapped, named, wrapped]
