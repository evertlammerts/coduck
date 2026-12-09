"""Rules 35 and 56 in the page: Done, which takes no note, and the list's section of finished reviews, driven through
the page's data-cd test hooks."""

import time
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import reviewpage as rp
import statefixtures as sf

HOUR = 3600
DAY = 24 * HOUR
REVIEWS = "(rows) => rows.map((row) => row.dataset.name)"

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
    return page.locator(f"[data-cd=section][data-section={name}]")


def row(page, name: str):
    return page.locator(f'[data-cd=row][data-name="{name}"]')


def expect_rows(scope, expected: list[str]) -> None:
    """Waits until the scope shows a row for exactly the reviews expected, in their order."""
    deadline = time.monotonic() + 10
    while (found := scope.locator("[data-cd=row]").evaluate_all(REVIEWS)) != expected:
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows are {found}, not {expected}")
        time.sleep(0.1)


def finished_at(isolated, name: str, when: int) -> None:
    """Makes a finished review look as if it finished at when, in seconds since the epoch."""
    store = sf.state_path(isolated)
    stamp = datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")
    g.rewrite_review(store, name, g.read_review(store, name).review | {"finished": stamp})


def test_page_marks_a_review_done(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    draft = server.act_ok(name, "scratch", "reply", thread="conversation", body="Not posted yet.").json["id"]
    page.goto(rp.address(server, name))
    done = page.locator("[data-cd=done]")

    expect(page.locator("[data-cd=merge], [data-cd=close]")).to_have_count(0)
    expect(done).to_be_disabled()
    expect(page.locator("[data-cd=finish-held]")).to_contain_text("Post or drop your 1 draft first")

    page.locator(f'[data-act=draft-delete][data-id="{draft}"]').click()

    expect(done).to_be_enabled()

    done.click()

    expect(page.locator("[data-cd=done-pending]")).to_contain_text("1 pending edit")
    expect(page.locator("[data-cd=done-pending]")).to_contain_text("never be taken in")
    expect(page.locator("[role=dialog] input, [role=dialog] textarea")).to_have_count(0)

    page.locator("[data-cd=done-confirm]").click()

    expect(rp.state_pill(page)).to_have_text("Done")
    expect(page.locator("[data-cd=finished]")).to_contain_text("messages post at once")
    expect(done).to_have_count(0)
    store = sf.state_path(isolated)
    review = g.read_review(store, name)
    assert (review.review["state"], "note" in review.review) == ("done", False)
    assert [e["state"] for e in review.edits.values()] == ["pending"]


def test_list_shows_done_reviews_under_the_state_done(repo, coduck, server, note, page, isolated):
    store = sf.state_path(isolated)
    now = int(time.time())
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    names = {}
    for branch_name, title in [("second", "Add second"), ("third", "Add third"), ("fourth", "Add fourth"), ("fifth", "Add fifth"), ("sixth", "Add sixth")]:
        path = g.branch_worktree(repo, branch_name, {f"{branch_name}.txt": f"{branch_name}\n"}, title)
        names[branch_name] = coduck.opened(coduck(path, "review", "new", note(f"# {title}\n")))
    start = g.commit_of(repo.root, "main")
    server.done(names["second"]).expect_ok()
    server.done(names["third"]).expect_ok()
    g.finished_before(store, names["fourth"], "merged", mergeCommit=g.land(repo, "fourth"), mergedBase=start, mergedHead=g.commit_of(repo.root, "fourth"))
    g.finished_before(store, names["fifth"], "closed", closedBase=start, closedHead=g.commit_of(repo.root, "fifth"))
    server.done(names["sixth"]).expect_ok()
    for name, days in [(names["second"], 1), (names["third"], 2), (names["fourth"], 3), (names["fifth"], 4), (names["sixth"], 20)]:
        finished_at(isolated, name, now - days * DAY)
    rows = section(page, "rest")
    done = page.locator('[data-cd=list-bar][data-bar=reviews] [data-cd=bar-state][data-value="done"]')

    page.goto(server.url("/reviews"))

    expect_rows(rows, [first])
    assert page.locator("[data-cd=section]").evaluate_all("(found) => found.map((s) => s.dataset.section)") == ["starred", "rest"]
    expect(done).to_contain_text("Done")
    expect(done).to_have_attribute("data-n", "5")

    done.click()

    rp.expect_shown(rows, list(names.values()))
    expect(done).to_have_attribute("aria-pressed", "true")
    expect(row(page, names["second"])).to_contain_text("Done")
    expect(row(page, names["third"])).to_contain_text("Done")
    expect(row(page, names["fourth"])).to_contain_text("Merged")
    expect(row(page, names["fifth"])).to_contain_text("Closed")
    assert parse_qs(urlsplit(page.url).query) == {"state": ["done"]}

    page.goto(server.url("/reviews?done=30"))

    expect_rows(rows, [first])

    page.goto(rp.address(server, names["fourth"]))

    expect(rp.state_pill(page)).to_have_text("Merged")
    expect(page.locator("[data-cd=finish]")).to_contain_text("Merged")
    expect(page.locator("[data-cd=done]")).to_have_count(0)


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


def test_done_waits_for_a_save_on_its_way_and_asks_again(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=g.head(repo.worktree), body="```suggestion\nIt fails loudly.\n```")
    page.goto(rp.address(server, name))
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    page.locator("[data-cd=tab][data-tab=files]").click()
    held = Held(page, "**/actions")
    page.locator(f'[data-cd=thread][data-thread="{tid}"] [data-cd=apply]').click()
    pumped(page, lambda: held.routes)
    page.locator("[data-cd=tab][data-tab=overview]").click()
    page.locator("[data-cd=done]").click()

    expect(page.locator("[data-cd=done-pending]")).to_have_count(0)

    page.locator("[data-cd=done-confirm]").click()
    page.wait_for_timeout(1000)

    store = sf.state_path(isolated)
    assert g.read_review(store, name).review["state"] == "open"

    refused: list[str] = []

    def the_refresh_after_the_apply_fails_once(route) -> None:
        if refused:
            route.continue_()
        else:
            refused.append(route.request.url)
            route.fulfill(status=503, content_type="application/json", body='{"error": "down for a moment"}')

    page.route(f"**/api/reviews/{name}/version", the_refresh_after_the_apply_fails_once)
    held.armed = False
    held.routes[0].continue_()

    expect(page.locator("[data-cd=done-pending]")).to_contain_text("1 pending edit")
    assert refused
    expect(page.locator("[data-cd=done-error]")).to_contain_text("changed")
    review = g.read_review(store, name)
    assert (review.review["state"], [e["state"] for e in review.edits.values()]) == ("open", ["pending"])

    page.locator("[data-cd=done-confirm]").click()

    expect(rp.state_pill(page)).to_have_text("Done")


def test_the_done_dialog_says_when_the_review_is_finished_elsewhere(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    page.goto(rp.address(server, name))
    page.locator("[data-cd=done]").click()

    server.done(name).expect_ok()

    expect(page.locator("[data-cd=done-finished]")).to_be_visible()
    expect(page.locator("[data-cd=done-confirm]")).to_be_disabled()
    store = sf.state_path(isolated)
    assert g.read_review(store, name).review["state"] == "done"


def test_a_done_or_a_change_of_base_refused_after_its_dialog_closed_says_why(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    g.create_branch(repo.root, "stable", "main")
    page.goto(rp.address(server, name))
    toast = page.locator("#toast")

    for path, opening, field, value, confirm in (
        ("**/done", "[data-cd=done]", None, None, "[data-cd=done-confirm]"),
        ("**/base", "[data-cd=change-base]", "[data-cd=base-input]", "stable", "[data-cd=base-confirm]"),
    ):
        held = Held(page, path)
        page.locator(opening).click()
        if field is not None:
            page.locator(field).fill(value)
        page.locator(confirm).click()
        pumped(page, lambda held=held: held.routes)
        page.keyboard.press("Escape")

        expect(page.locator(confirm)).to_have_count(0)

        held.routes[0].fulfill(status=409, content_type="application/json", body=f'{{"error": "Refused for the test at {path}."}}')

        expect(toast).to_contain_text(f"Refused for the test at {path}.")
        page.unroute(path)

    store = sf.state_path(isolated)
    record = g.read_review(store, name).review
    assert (record["state"], record["base"]) == ("open", "main")


def test_a_done_whose_refresh_fails_shows_the_review_finished_and_says_so(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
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

    page.goto(rp.address(server, name))
    page.route("**/done", done_lands)
    page.route(f"**/api/reviews/{name}/version", refreshes_fail_after_it)
    page.locator("[data-cd=done]").click()
    page.locator("[data-cd=done-confirm]").click()

    expect(page.locator("#toast")).to_contain_text("could not refresh: down for a moment")
    expect(rp.state_pill(page)).to_have_text("Done")
    expect(page.locator("[data-cd=done], [data-cd=post-all], [data-cd=mode], [data-cd=edit-description]")).to_have_count(0)
    pumped(page, lambda: len(refused) >= 2)
    expect(rp.state_pill(page)).to_have_text("Done")
    store = sf.state_path(isolated)
    assert g.read_review(store, name).review["state"] == "done"


def test_the_page_takes_the_review_as_done_the_moment_done_lands(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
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

    page.goto(rp.address(server, name))
    page.route("**/done", done_lands)
    page.route(f"**/api/reviews/{name}/version", refresh_held_after_it)
    page.locator("[data-cd=done]").click()
    page.locator("[data-cd=done-confirm]").click()
    pumped(page, lambda: refreshes)

    expect(page.locator("[data-cd=done], [data-cd=done-confirm], [data-cd=post-all]")).to_have_count(0)
    expect(rp.state_pill(page)).to_have_text("Done")

    refreshes[0].continue_()

    expect(page.locator("#toast")).to_have_text("The review is done.")
    page.wait_for_timeout(1000)
    assert len(sent) == 1
    store = sf.state_path(isolated)
    assert g.read_review(store, name).review["state"] == "done"


def test_post_all_and_change_base_dialogs_take_nothing_once_the_review_is_finished(repo, coduck, server, note, page, isolated):
    store = sf.state_path(isolated)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    first_name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    g.create_branch(repo.root, "stable", "main")
    page.goto(rp.address(server, first_name))
    page.locator("[data-cd=post-all]").click()
    page.locator('textarea[data-key="summary"]').fill("A summary kept to be copied.")
    page.locator("[data-cd=verdict][data-verdict=approve]").click()

    server.done(first_name).expect_ok()

    expect(page.locator("[data-cd=post-finished]")).to_be_visible()
    expect(page.locator("[data-cd=post-confirm]")).to_be_disabled()
    expect(page.locator('textarea[data-key="summary"]')).to_have_value("A summary kept to be copied.")

    page.goto(rp.address(server, second_name))
    page.locator("[data-cd=change-base]").click()
    page.locator("[data-cd=base-input]").fill("stable")

    server.done(second_name).expect_ok()

    expect(page.locator("[data-cd=base-finished]")).to_be_visible()
    expect(page.locator("[data-cd=base-confirm]")).to_be_disabled()
    expect(page.locator("[data-cd=base-input]")).to_have_value("stable")
    assert [g.read_review(store, name).review["state"] for name in (first_name, second_name)] == ["done", "done"]
    assert "conversation" not in g.read_review(store, first_name).threads
