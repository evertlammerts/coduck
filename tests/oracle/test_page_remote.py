"""Rule 113: the page shows the remote of the state repository. A notice under the app bar on every page says when
there is no remote or the last push failed, with git's words, and takes no room while there is nothing to say; its
cross closes it for the browser tab's session, and a failure after a push that went through shows it again. The
notice and the remote's dialog offer Try again after a failure. The settings menu holds the row Remote, which says
the state of the remote and opens the dialog that sets, changes and takes away the remote; a URL the server refuses,
by its own check or by git's in the test push, keeps the dialog open with those words. The cog counts problems as
one, a missing remote as one and a failed push as one. The page follows a remote set or taken away by the command
without a reload, and a removal that answers late closes no other dialog."""

import time
from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import remotefixtures as rf
import statefixtures as sf
from pagefixtures import cd
from remotefixtures import ISSUE, NOT_SET, SLACK, SOON

# Long enough for the pusher to look, for its view to change and for the page to poll after it.
FOLLOWS = (SOON + SLACK + 3) * 1000
ORIGIN = "https://example.test/ada/coduck"
NO_REMOTE = "has no remote, so your products, projects, issues and reviews are on this machine alone."
DECLINED = "pre-receive hook declined"
NO_REPOSITORY = "does not appear to be a git repository"
# What the example state needs to have no problems, as the tests of the app bar fix them.
FIXED = {
    "issues/i1-no-state.md": None,
    "projects/6-no-state.md": None,
    "issues/6-an-issue-of-a-product-that-is-gone.md": None,
    "issues/12-fold-the-feed-sections.md": sf.issue("Fold the sections of the feed", state="todo", labels=["page"], children=["13-count-the-folded-rows"]),
}


def every_page(name: str) -> list[str]:
    return ["/", f"/reviews/{name}", "/projects", "/projects/1-the-feed", "/issues", "/issues/14-keep-the-pins-in-a-file", "/inbox", "/products", "/products/1-coduck", "/problems"]


def notice(page):
    return page.locator(cd("remote-notice"))


def cog_count(page):
    return pf.app_bar(page).locator(cd("settings-count"))


def remote_row(page):
    return page.locator(cd("settings-menu")).locator(cd("settings-item", item="remote"))


def open_settings(page) -> None:
    pf.app_bar(page).locator(cd("settings")).click()
    expect(page.locator(cd("settings-menu"))).to_be_visible()


def open_dialog(page, state: str | None = None):
    """Opens the remote's dialog from the settings menu and answers it, once the row Remote says the state given, when
    one is, so that the page has read the remote and the feed."""
    open_settings(page)
    if state is not None:
        expect(remote_row(page)).to_have_attribute("data-state", state, timeout=FOLLOWS)
    remote_row(page).click()
    box = pf.dialog(page, "remote")
    expect(box).to_be_visible()
    return box


def times_in(scope) -> list[str]:
    return scope.locator(cd("time")).evaluate_all("(found) => found.map((el) => el.getAttribute('datetime'))")


def row_once(page) -> list[str]:
    """The times the row Remote shows in the settings menu, opened for a look and closed again: the menu shows what
    the page had read when it opened."""
    open_settings(page)
    found = times_in(remote_row(page))
    page.keyboard.press("Escape")
    expect(page.locator(cd("settings-menu"))).to_have_count(0)
    return found


def pumped(page, check, what: str, timeout: float = 15) -> None:
    """Waits until check holds while the page runs, so that its routed requests reach their handlers."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} did not hold within {timeout} seconds")
        page.wait_for_timeout(50)


def failing(coduck, start_server, isolated, tmp_path):
    """A state repository whose remote took the test push when it was set and refuses every push since, and a server
    whose push of a later change failed: the store, the remote and the server."""
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=rf.configured())
    server = start_server(rf.configured(), argv=rf.quick(soon=1))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes")
    rf.until_view(server, rf.failed, 1 + SLACK, "the failed push")
    return store, remote, server


def test_the_notice_without_a_remote_closes_for_the_session(server, isolated, tab):
    store = rf.seeded(isolated)
    shown = notice(tab)
    tab.goto(server.url("/issues"))

    expect(shown).to_be_visible()
    expect(shown).to_have_attribute("data-why", "none")
    expect(shown).to_contain_text("Nothing is backed up.")
    expect(shown).to_contain_text(f"The state repository default at {store} {NO_REMOTE}")
    expect(shown.locator(cd("remote-setup"))).to_have_text("Set up a remote")
    expect(cog_count(tab)).to_have_attribute("data-n", "1")
    expect(cog_count(tab)).to_be_visible()

    shown.locator(cd("notice-close")).click()

    expect(shown).to_have_count(0)
    expect(cog_count(tab)).to_have_attribute("data-n", "1")
    for address in ("/issues", "/projects"):
        tab.goto(server.url(address))
        expect(cog_count(tab)).to_have_attribute("data-n", "1")
        tab.wait_for_timeout(500)
        expect(shown).to_have_count(0)
    other = tab.context.new_page()
    try:
        other.goto(server.url("/issues"))
        expect(notice(other)).to_have_attribute("data-why", "none")
    finally:
        other.close()


def test_the_notice_shows_on_every_page_under_the_app_bar(repo, coduck, note, server, example_state, tab, tmp_path):
    coduck.ok(tmp_path, "state", "remote", "remove")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    for address in every_page(name):
        tab.goto(server.url(address))

        expect(notice(tab)).to_have_count(1)
        expect(notice(tab)).to_be_visible()
        assert notice(tab).evaluate("(el) => !el.closest('#app')"), address
        bar = max(pf.app_bar(tab).locator(cd("app-tab")).evaluate_all("(found) => found.map((el) => el.getBoundingClientRect().bottom)"))
        box, app = notice(tab).bounding_box(), tab.locator("#app").bounding_box()
        assert box is not None and app is not None, address
        assert box["y"] >= bar - 1 and box["y"] + box["height"] <= app["y"] + 1, address


def test_the_notice_takes_no_room_while_there_is_a_remote(repo, coduck, note, server, isolated, tab):
    sf.seed(isolated, rf.FILES)
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-p", "1-coduck", note(g.DESCRIPTION)))

    for address in ("/", f"/reviews/{name}", "/issues", "/projects/1-a-remote-for-the-state"):
        tab.goto(server.url(address))
        expect(pf.app_bar(tab).locator(cd("app-tab")).first).to_be_visible()
        tab.wait_for_timeout(2_000)

        expect(notice(tab)).to_have_count(0)
        # On a review's page the way back stands between the bar and the page, rule 192.
        below = tab.locator(cd("way-back")) if address.startswith("/reviews/") else tab.locator("#app")
        bar, app = pf.app_bar(tab).bounding_box(), below.bounding_box()
        assert bar is not None and app is not None, address
        assert abs(app["y"] - (bar["y"] + bar["height"])) <= 0.5, address


def test_the_dialog_sets_the_remote_and_the_notice_goes(server, isolated, tab, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    tab.goto(server.url("/projects"))
    expect(notice(tab).locator(cd("remote-setup"))).to_be_visible()

    notice(tab).locator(cd("remote-setup")).click()

    box = pf.dialog(tab, "remote")
    expect(box).to_be_visible()
    expect(box.locator(cd("remote-url"))).to_have_count(0)
    expect(box.locator(cd("remote-remove"))).to_have_count(0)
    expect(box.locator(cd("remote-retry"))).to_have_count(0)
    box.locator(cd("field", field="remote")).fill(str(remote))
    box.locator(cd("dialog-ok")).click()

    expect(box).to_have_count(0)
    assert sf.settings(store, [rf.KEY]) == {rf.KEY: str(remote)}
    assert rf.refs_of(remote) == rf.pushable(store)
    expect(notice(tab)).to_have_count(0)
    expect(cog_count(tab)).to_have_attribute("data-n", "0")
    expect(cog_count(tab)).to_be_hidden()
    open_settings(tab)
    expect(remote_row(tab)).to_have_attribute("data-state", "set")
    expect(remote_row(tab)).to_contain_text(str(remote))


def test_a_refused_url_keeps_the_dialog_with_its_words(server, isolated, tab, tmp_path):
    store = rf.seeded(isolated, {"products/3-coducks-own-code.md": sf.product("CoDuck's own code", origin=ORIGIN)})
    gone = tmp_path / "remotes" / "gone.git"
    tab.goto(server.url("/issues"))
    expect(notice(tab)).to_have_attribute("data-why", "none")

    box = open_dialog(tab)

    field, error = box.locator(cd("field", field="remote")), box.locator(cd("ck-error"))
    refused = {
        "x y": ["an origin is one line without white space or control characters: 'x y'"],
        f"{ORIGIN}.git": [f"{ORIGIN}.git is the origin of product 3-coducks-own-code, and nothing of CoDuck's state goes to a product's repository"],
        str(gone): [NOT_SET, NO_REPOSITORY],
    }
    for value, words in refused.items():
        field.fill(value)
        box.locator(cd("dialog-ok")).click()

        for part in words:
            expect(error).to_contain_text(part)
        expect(box).to_be_visible()
        expect(field).to_have_value(value)
    assert sf.settings(store, [rf.KEY]) == {}
    box.locator(cd("dialog-cancel")).click()
    expect(box).to_have_count(0)
    expect(notice(tab)).to_have_attribute("data-why", "none")


def test_the_dialog_changes_and_takes_away_the_remote(coduck, server, isolated, tab, tmp_path):
    store = rf.seeded(isolated)
    first, second = rf.bare(tmp_path, "first.git"), rf.bare(tmp_path, "second.git")
    coduck.ok(tmp_path, "state", "remote", "set", first)
    tab.goto(server.url("/issues"))

    box = open_dialog(tab, "set")

    expect(box.locator(cd("remote-url"))).to_have_text(str(first))
    expect(box.locator(cd("remote-remove"))).to_have_text("Take the remote away")
    expect(box.locator(cd("field", field="remote"))).to_have_value("")
    box.locator(cd("field", field="remote")).fill(str(second))
    box.locator(cd("dialog-ok")).click()
    expect(box).to_have_count(0)
    assert sf.settings(store, [rf.KEY]) == {rf.KEY: str(second)}
    assert rf.refs_of(second) == rf.pushable(store)

    box = open_dialog(tab)
    expect(box.locator(cd("remote-url"))).to_have_text(str(second))
    box.locator(cd("remote-remove")).click()

    expect(box).to_have_count(0)
    assert sf.settings(store, [rf.KEY]) == {}
    expect(notice(tab)).to_have_attribute("data-why", "none")
    expect(cog_count(tab)).to_have_attribute("data-n", "1")
    open_settings(tab)
    expect(remote_row(tab)).to_have_attribute("data-state", "none")


def test_a_failed_push_shows_a_notice_and_counts_on_the_cog(coduck, start_server, isolated, tab, tmp_path):
    _store, remote, server = failing(coduck, start_server, isolated, tmp_path)
    told = rf.view(server)

    tab.goto(server.url("/issues"))

    shown = notice(tab)
    expect(shown).to_have_attribute("data-why", "failed")
    expect(shown).to_contain_text(f"The last push to {remote} failed at")
    expect(shown).to_contain_text(DECLINED)
    assert times_in(shown) == [told["last"]["at"]]
    expect(shown).not_to_contain_text("tries again")
    expect(shown.locator(cd("remote-retry"))).to_have_text("Try again")
    expect(shown.locator(cd("remote-setup"))).to_have_count(0)
    expect(shown.locator(cd("notice-close"))).to_have_count(1)
    expect(cog_count(tab)).to_have_attribute("data-n", "1")
    open_settings(tab)
    expect(remote_row(tab)).to_have_attribute("data-state", "failed")
    expect(remote_row(tab)).to_contain_text("the last push failed")


def test_try_again_in_the_notice_and_in_the_dialog_pushes_and_the_failure_goes(coduck, start_server, isolated, tab, tmp_path):
    store, remote, server = failing(coduck, start_server, isolated, tmp_path)
    tab.goto(server.url("/issues"))
    expect(notice(tab)).to_have_attribute("data-why", "failed")
    rf.accepting(remote)

    notice(tab).locator(cd("remote-retry")).click()

    expect(notice(tab)).to_have_count(0, timeout=FOLLOWS)
    expect(cog_count(tab)).to_have_attribute("data-n", "0")
    assert rf.refs_of(remote) == rf.pushable(store)

    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes again")
    expect(notice(tab)).to_have_attribute("data-why", "failed", timeout=FOLLOWS)
    box = open_dialog(tab)
    expect(box.locator(cd("remote-retry"))).to_have_text("Fetch and push now")
    rf.accepting(remote)
    box.locator(cd("remote-retry")).click()

    expect(notice(tab)).to_have_count(0, timeout=FOLLOWS)
    expect(cog_count(tab)).to_have_attribute("data-n", "0")
    assert rf.refs_of(remote) == rf.pushable(store)


def test_a_failure_shows_its_notice_after_the_notice_without_a_remote_was_closed(coduck, start_server, isolated, tab, tmp_path):
    rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    server = start_server(rf.configured(), argv=rf.quick(soon=1))
    tab.goto(server.url("/issues"))
    expect(notice(tab)).to_have_attribute("data-why", "none")
    notice(tab).locator(cd("notice-close")).click()
    expect(notice(tab)).to_have_count(0)

    coduck.ok(tmp_path, "state", "remote", "set", remote, env=rf.configured())
    rf.until_view(server, rf.went, 1 + SLACK, "the push to the remote")
    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes")

    expect(notice(tab)).to_have_attribute("data-why", "failed", timeout=FOLLOWS)


def test_a_closed_failure_stays_closed_while_the_pushes_fail_and_comes_back_for_a_new_failure(coduck, start_server, isolated, note, tab, tmp_path):
    store, remote, server = failing(coduck, start_server, isolated, tmp_path)
    tab.goto(server.url("/issues"))
    expect(notice(tab)).to_have_attribute("data-why", "failed")
    first = rf.view(server)["last"]["at"]

    notice(tab).locator(cd("notice-close")).click()

    expect(notice(tab)).to_have_count(0)
    time.sleep(1.2)
    server.post("/api/remote/push", {}).expect_ok()
    rf.until_view(server, lambda found: rf.failed(found) and found["last"]["at"] != first, SLACK, "Try again, failing too")
    tab.wait_for_timeout(7_000)
    expect(notice(tab)).to_have_count(0)
    expect(cog_count(tab)).to_have_attribute("data-n", "1")

    rf.accepting(remote)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Written once the remote takes pushes again."))
    expect(cog_count(tab)).to_have_attribute("data-n", "0", timeout=FOLLOWS)
    rf.landed(remote, store, SLACK, "the push of the change")
    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Written while the remote refuses again."))

    expect(notice(tab)).to_have_attribute("data-why", "failed", timeout=FOLLOWS)
    expect(notice(tab)).to_contain_text(DECLINED)


def test_the_settings_row_is_drawn_again_when_the_feed_answers_after_the_remote(server, isolated, tab):
    rf.seeded(isolated)
    remote_answered = []
    tab.on("response", lambda response: remote_answered.append(response.url) if urlsplit(response.url).path == "/api/remote" else None)
    feed = pf.hold(tab, lambda method, url: urlsplit(url).path == "/api/feed")
    tab.goto(server.url("/issues"))
    open_settings(tab)
    deadline = time.monotonic() + 10
    while not remote_answered and time.monotonic() < deadline:
        tab.wait_for_timeout(50)
    assert remote_answered
    row = remote_row(tab)
    expect(row).to_have_attribute("data-state", "")

    feed.release()

    expect(row).to_have_attribute("data-state", "none")
    expect(row).to_contain_text("not set up")


def test_the_settings_row_says_the_state_of_the_remote(coduck, server, isolated, tab, tmp_path):
    rf.seeded(isolated)
    tab.goto(server.url("/issues"))
    open_settings(tab)

    pf.expect_attrs(tab.locator(cd("settings-menu")).locator(cd("settings-item")), "data-item", ["products", "remote", "held", "problems", "keys"])
    row = remote_row(tab)
    expect(row).to_have_attribute("data-state", "none")
    expect(row).to_contain_text("Remote")
    expect(row).to_contain_text("not set up")
    row.click()
    expect(tab.locator(cd("settings-menu"))).to_have_count(0)
    expect(pf.dialog(tab, "remote")).to_be_visible()
    pf.dialog(tab, "remote").locator(cd("dialog-cancel")).click()

    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    told = rf.until_view(server, rf.went, SOON + SLACK, "the first push of the server")
    expect(cog_count(tab)).to_have_attribute("data-n", "0", timeout=FOLLOWS)
    pf.until(lambda: row_once(tab) == [told["last"]["at"]], timeout=FOLLOWS / 1000, what="the row with the time of the last push")
    open_settings(tab)
    expect(row).to_have_attribute("data-state", "set")
    expect(row).to_contain_text("set up")
    expect(row).to_contain_text(str(remote))
    tab.keyboard.press("Escape")

    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes")
    rf.until_view(server, rf.failed, SOON + SLACK, "the failed push")
    expect(cog_count(tab)).to_have_attribute("data-n", "1", timeout=FOLLOWS)
    open_settings(tab)
    expect(row).to_have_attribute("data-state", "failed")
    expect(row).to_contain_text("the last push failed")


def test_the_page_follows_a_remote_set_by_the_command_without_a_reload(coduck, server, isolated, tab, tmp_path):
    rf.seeded(isolated)
    tab.goto(server.url("/projects"))
    expect(notice(tab)).to_have_attribute("data-why", "none")
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    coduck.ok(tmp_path, "state", "remote", "set", rf.bare(tmp_path))

    expect(notice(tab)).to_have_count(0, timeout=FOLLOWS)
    expect(cog_count(tab)).to_have_attribute("data-n", "0")

    coduck.ok(tmp_path, "state", "remote", "remove")

    expect(notice(tab)).to_have_attribute("data-why", "none", timeout=FOLLOWS)
    expect(cog_count(tab)).to_have_attribute("data-n", "1")
    assert tab.evaluate("() => window.keptAcrossPolls === true")


def test_the_cog_counts_problems_as_one_and_a_missing_remote_or_a_failed_push_as_one(coduck, server, example_state, tab, tmp_path):
    count = cog_count(tab)
    tab.goto(server.url("/issues"))
    expect(count).to_have_attribute("data-n", "1")

    coduck.ok(tmp_path, "state", "remote", "remove")
    expect(count).to_have_attribute("data-n", "2", timeout=FOLLOWS)
    expect(count).to_have_text("2")

    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    expect(count).to_have_attribute("data-n", "1", timeout=FOLLOWS)

    rf.declining(remote)
    example_state.commit({"issues/41-written-while-the-remote-refuses.md": sf.issue("Written while the remote refuses", state="todo")})
    expect(count).to_have_attribute("data-n", "2", timeout=FOLLOWS)

    example_state.commit(FIXED)
    expect(count).to_have_attribute("data-n", "1", timeout=FOLLOWS)
    expect(count).to_have_text("1")


def test_no_notice_shows_while_there_is_no_state_repository(coduck, server, isolated, tab, tmp_path):
    for address in ("/", "/issues"):
        tab.goto(server.url(address))
        tab.wait_for_timeout(2_000)

        expect(notice(tab)).to_have_count(0)
        expect(cog_count(tab)).to_have_attribute("data-n", "0")
    assert not sf.state_path(isolated).exists()

    coduck.ok(tmp_path, "product", "new", "-t", "Made while the page looked")

    expect(notice(tab)).to_have_attribute("data-why", "none", timeout=FOLLOWS)
    expect(cog_count(tab)).to_have_attribute("data-n", "1")


def test_a_removal_that_answers_after_its_dialog_closed_closes_no_other_dialog(coduck, server, isolated, tab, tmp_path):
    store = rf.seeded(isolated)
    coduck.ok(tmp_path, "state", "remote", "set", rf.bare(tmp_path))
    held = pf.hold(tab, lambda method, url: method == "DELETE" and urlsplit(url).path == "/api/remote")
    tab.goto(server.url("/issues"))
    box = open_dialog(tab, "set")

    box.locator(cd("remote-remove")).click()
    pumped(tab, lambda: held.seen == 1, "the removal sent and held")
    tab.keyboard.press("Escape")
    expect(box).to_have_count(0)
    tab.keyboard.press("?")
    shortcuts = pf.dialog(tab, "shortcuts")
    expect(shortcuts).to_be_visible()
    held.release()

    pumped(tab, lambda: sf.settings(store, [rf.KEY]) == {}, "the removal answered")
    tab.wait_for_timeout(1_000)
    expect(shortcuts).to_be_visible()


def test_a_url_with_a_user_name_and_a_password_is_shown_as_git_has_it(coduck, start_server, isolated, tab, tmp_path):
    rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    rewritten = rf.configured({f"url.{remote}.insteadOf": rf.PASSWORD_URL})
    coduck.ok(tmp_path, "state", "remote", "set", rf.PASSWORD_URL, env=rewritten)
    server = start_server(rewritten, argv=rf.quick(soon=1))
    tab.goto(server.url("/issues"))

    box = open_dialog(tab, "set")

    expect(box.locator(cd("remote-url"))).to_have_text(rf.PASSWORD_URL)
