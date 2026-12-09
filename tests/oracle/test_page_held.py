"""Rules 466 to 472: the actions written on this instance that did not land, held back by the replay of its sync. While
any is held the cog counts it as one more thing that needs attention, the settings hold the row Held back, and a
notice under the app bar on every page says how many did not land, before the notices of the remote, one notice at a
time; its cross closes it for the browser tab until a newer one is held. The page /held lists every held entry, newest
first, with its kind, its thing, when it was written and when it was held, why, and what it held as text alone, with
Try again, Drop, which asks first, and for a Post all Back to drafts; it follows the held entries in place, keeps the
reader and an open question through a redraw, and closes nothing by accident. A review's page names its own held
entries in its facts. Each entry is held back for real: a second instance of the state repository writes while cut
off from the remote over what the first instance changes meanwhile, as tests/syncfixtures.py makes them."""

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import heldpage as hp
import landingcases as lc
import pagefixtures as pf
import remotefixtures as rf
import reviewpage as rp
import synccasefixtures as sc
import syncfixtures as sync
from conftest import CoDuck
from heldpage import CONVERSATION, FOLLOWS
from pagefixtures import cd

expect.set_options(timeout=10_000)

ROW_LINE = "What you wrote here that did not land, to try again or drop"
NOTICE_REST = "The state changed at the remote before they reached it; each waits for you to try it again or drop it."
NONE_HELD = "Nothing is held back. Everything you wrote here landed, or waits to be pushed."
ASKS = "Drop it for good? It is written nowhere, here or at the remote."
LANDED = "It landed, and goes to the remote with the next push."
DECLINED = "pre-receive hook declined"
# A drafted reply whose text would link, embolden and plant an element if it were rendered as Markdown or as HTML.
DRAFTED = 'Reads **well**; see [the guide](https://example.test/guide) and <b data-cd="planted">this</b>.'
SUMMARY = "Approved from the second machine."
ITEMS = ["products", "remote", "held", "problems", "keys"]


@pytest.fixture
def pair(isolated, repo, coduck, start_server, tmp_path) -> hp.Pair:
    return sync.pair(isolated, repo, coduck, start_server, tmp_path)


def on_the_bar(page) -> None:
    """Fails unless the notice of held actions stands under the app bar, outside the page."""
    shown = hp.held_notice(page)
    assert shown.evaluate("(el) => !el.closest('#app')")
    bar = max(pf.app_bar(page).locator(cd("app-tab")).evaluate_all("(found) => found.map((el) => el.getBoundingClientRect().bottom)"))
    box, app = shown.bounding_box(), page.locator("#app").bounding_box()
    assert box is not None and app is not None
    assert box["y"] >= bar - 1 and box["y"] + box["height"] <= app["y"] + 1


def other_review(pair: hp.Pair, note) -> str:
    """A second review, which the first instance opens of a branch of its own clone and the second takes in; answers
    its name."""
    first, second, remote = pair
    worktree = g.branch_worktree(first.repo, "second", {"second.txt": "A second file.\n"}, "Add a second file")
    name = CoDuck.opened(first.run("review", "new", note("# Add a second file\n\nWhat the branch does, in a sentence.\n"), cwd=worktree))
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    return name


def outside_every_card(page, point: list[float]) -> bool:
    return page.evaluate("([x, y]) => { const el = document.elementFromPoint(x, y); return !!el && !el.closest('[data-cd=held-entry]'); }", point)


# ==== where the page says that something is held back, rule 466


def test_a_held_action_shows_a_notice_a_count_and_a_settings_row(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    server = second.served()
    items = tab.locator(cd("settings-menu")).locator(cd("settings-item"))
    row = hp.settings_row(tab, "held")
    shown = hp.held_notice(tab)
    tab.goto(server.url("/issues"))
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "0")
    hp.open_settings(tab)
    pf.expect_attrs(items, "data-item", ITEMS)
    expect(row).to_contain_text("Held back")
    expect(row).to_contain_text("none")
    expect(row).to_contain_text(ROW_LINE)
    hp.close_settings(tab)
    expect(shown).to_have_count(0)

    hp.notes_held(pair, name, 2)

    expect(shown).to_be_visible(timeout=FOLLOWS)
    expect(shown.locator("b, strong")).to_have_text("2 actions you wrote here did not land.")
    expect(shown).to_contain_text(NOTICE_REST)
    expect(shown.locator(cd("held-show"))).to_have_text("Show them")
    expect(shown.locator(cd("held-show"))).to_have_attribute("href", "/held")
    expect(shown.locator(cd("notice-close"))).to_have_count(1)
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "1", timeout=FOLLOWS)
    expect(hp.cog(tab)).to_have_attribute("title", re.compile(r"\b2 actions held back\b"))
    hp.open_settings(tab)
    pf.expect_attrs(items, "data-item", ITEMS)
    expect(row).to_have_attribute("href", "/held")
    expect(row.locator(cd("held-count"))).to_have_text("2")
    expect(row.locator(cd("held-count"))).to_have_attribute("data-n", "2")
    expect(row).to_contain_text(ROW_LINE)
    row.click()
    tab.wait_for_url(server.url("/held"))
    expect(hp.held_list(tab)).to_be_visible()

    for address in ("/", f"/reviews/{name}", "/projects", "/held"):
        tab.goto(server.url(address))
        expect(shown).to_be_visible()
        expect(hp.notices(tab)).to_have_count(1)
        on_the_bar(tab)
    tab.goto(server.url("/issues"))
    shown.locator(cd("held-show")).click()
    tab.wait_for_url(server.url("/held"))
    expect(hp.cards(tab)).to_have_count(2)


def test_the_notice_of_held_actions_closes_for_the_tab_until_another_is_held(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    _, (entry,) = hp.notes_held(pair, name)
    server = second.served()
    shown = hp.held_notice(tab)
    tab.goto(server.url("/issues"))
    expect(shown).to_be_visible()

    shown.locator(cd("notice-close")).click()

    expect(shown).to_have_count(0)
    assert tab.evaluate("() => sessionStorage.getItem('coduck.notice.held')") == entry["id"]
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "1")
    for address in ("/projects", f"/reviews/{name}", "/held", "/issues"):
        tab.goto(server.url(address))
        expect(hp.cog_count(tab)).to_have_attribute("data-n", "1")
        tab.wait_for_timeout(1_000)
        expect(shown).to_have_count(0)
    other = tab.context.new_page()
    try:
        other.goto(server.url("/issues"))
        expect(hp.held_notice(other)).to_be_visible()
    finally:
        other.close()

    _, newer = hp.resolve_held(pair, name)

    expect(shown).to_be_visible(timeout=FOLLOWS)
    expect(shown).to_contain_text("2 actions you wrote here did not land.")
    assert second.held()[0]["id"] == newer["id"]


def test_the_notice_of_held_actions_stands_before_the_notice_of_a_failed_push(pair, note, tab):
    _, second, remote = pair
    name = hp.served(pair, note)
    _, (entry,) = hp.notes_held(pair, name)
    server = second.served()
    rf.declining(remote)
    server.act_ok(name, "direct", "reply", thread=CONVERSATION, body="Written while the remote refuses every push.")
    hp.until_view(second, rf.failed, "the refused push")
    tab.goto(server.url("/issues"))

    expect(hp.held_notice(tab)).to_be_visible()
    expect(hp.remote_notice(tab)).to_have_count(0)
    expect(hp.notices(tab)).to_have_count(1)
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "2")

    hp.held_notice(tab).locator(cd("notice-close")).click()

    expect(hp.remote_notice(tab)).to_have_attribute("data-why", "failed")
    expect(hp.remote_notice(tab)).to_contain_text(DECLINED)
    expect(hp.held_notice(tab)).to_have_count(0)
    expect(hp.notices(tab)).to_have_count(1)
    other = tab.context.new_page()
    try:
        other.goto(server.url("/issues"))
        expect(hp.held_notice(other)).to_be_visible()
        expect(hp.remote_notice(other)).to_have_count(0)

        server.delete(f"/api/held/{entry['id']}").expect_ok()

        expect(hp.remote_notice(other)).to_have_attribute("data-why", "failed", timeout=FOLLOWS)
        expect(hp.held_notice(other)).to_have_count(0)
        expect(hp.notices(other)).to_have_count(1)
    finally:
        other.close()


# ==== the page of held back actions, rules 467 and 471


def test_the_held_page_lists_each_entry_with_its_kind_thing_reason_and_what_it_held(pair, note, tab):
    first, second, _ = pair
    name = hp.served(pair, note, lc.DESCRIPTION)
    thread = hp.questioned(pair, name)

    def there(server) -> None:
        server.act_ok(name, "direct", "resolve", thread=thread)
        server.act_ok(name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION)
        server.act_ok(name, "scratch", "reply", thread=CONVERSATION, body=DRAFTED)
        server.post_all(name, "approve", SUMMARY).expect_ok()

    def here() -> None:
        first.served().act_ok(name, "direct", "reply", thread=thread, body="The title changes once more.")
        first.ok("review", "text", note(lc.RIVAL_DESCRIPTION))

    resolved, described, posted = hp.held_back(pair, there, here)
    held = second.held()
    assert sc.held_of(second) == {
        posted["id"]: ("post", [lc.CHANGED_SINCE.replace(lc.NAME, name)]),
        described["id"]: ("describe", [f"{lc.BOTH_SIDES}\n{lc.CONFLICT}"]),
        resolved["id"]: ("resolve", [lc.came_in(thread)]),
    }
    tab.goto(second.served().url("/held"))

    expect(tab).to_have_title("Held back: CoDuck")
    expect(hp.held_list(tab)).to_be_visible()
    pf.expect_attrs(hp.cards(tab), "data-id", [posted["id"], described["id"], resolved["id"]])
    for item, words in zip(held, ("Post all", "Description", "Resolve"), strict=True):
        shown = hp.card(tab, item["id"])
        expect(shown).to_contain_text(words)
        expect(shown).to_have_attribute("data-kind", re.compile(r"."))
        expect(shown.locator(f'a[href="/reviews/{name}"]').first).to_be_visible()
        assert [at for at in hp.times_in(shown) if at in (item["at"], item["heldAt"])] == [item["at"], item["heldAt"]], item["id"]
        why = hp.said(shown.locator(cd("held-reason")))
        # A describe's reason goes on with its conflict text, which the card shows once, in its block.
        conflict = isinstance(item["shows"].get("conflict"), str)
        assert [reason for reason in item["reasons"] if hp.flat(reason.split("\n")[0] if conflict else reason) not in why] == [], why
    post = hp.card(tab, posted["id"]).locator(cd("held-shows"))
    expect(post).to_contain_text(re.compile("approve", re.IGNORECASE))
    expect(post).to_contain_text(SUMMARY)
    assert hp.flat(DRAFTED) in hp.said(post)
    conflict = hp.card(tab, described["id"]).locator(cd("held-shows")).locator("pre")
    assert conflict.evaluate("(el) => el.textContent").rstrip("\n") == lc.CONFLICT.rstrip("\n")
    expect(tab.locator(cd("held-shows")).locator("a, strong, img, [data-cd=planted]")).to_have_count(0)


def test_the_held_page_says_when_nothing_is_held(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    _, (entry,) = hp.notes_held(pair, name)
    server = second.served()
    none = tab.locator(cd("held-none"))
    tab.goto(server.url("/held"))
    expect(hp.card(tab, entry["id"])).to_be_visible()
    expect(none).to_have_count(0)
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    server.delete(f"/api/held/{entry['id']}").expect_ok()

    expect(none).to_have_text(NONE_HELD, timeout=FOLLOWS)
    expect(hp.cards(tab)).to_have_count(0)
    assert tab.evaluate("() => window.keptAcrossPolls === true")
    tab.goto(server.url("/held"))
    expect(tab).to_have_title("Held back: CoDuck")
    expect(hp.held_list(tab)).to_be_visible()
    expect(none).to_have_text(NONE_HELD)
    expect(hp.cards(tab)).to_have_count(0)
    expect(hp.held_notice(tab)).to_have_count(0)


def test_the_held_page_keeps_the_reader_and_an_open_drop_question_through_a_redraw(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    hp.notes_held(pair, name, 6)
    ids = [item["id"] for item in second.held()]
    server = second.served()
    tab.set_viewport_size({"width": 1500, "height": 600})
    tab.goto(server.url("/held"))
    pf.expect_attrs(hp.cards(tab), "data-id", ids)
    pf.expect_attrs(hp.cards(tab), "data-keep", [f"held {eid}" for eid in ids])
    reading = hp.card(tab, ids[2])
    reading.locator(cd("held-drop")).click()
    expect(reading.locator(cd("held-drop-confirm"))).to_be_visible()
    reading.evaluate("(el) => el.scrollIntoView({block: 'start'})")
    tab.wait_for_timeout(200)
    top = reading.evaluate("(el) => el.getBoundingClientRect().top")
    above = hp.card(tab, ids[0]).evaluate("(el) => el.getBoundingClientRect().height")
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    server.delete(f"/api/held/{ids[0]}").expect_ok()

    expect(hp.card(tab, ids[0])).to_have_count(0, timeout=FOLLOWS)
    expect(reading.locator(cd("held-drop-confirm"))).to_be_visible()
    expect(reading).to_contain_text(ASKS)
    assert above > 50
    assert abs(reading.evaluate("(el) => el.getBoundingClientRect().top") - top) < 2
    assert tab.evaluate("() => window.keptAcrossPolls === true")

    server.delete(f"/api/held/{ids[2]}").expect_ok()

    expect(reading).to_have_count(0, timeout=FOLLOWS)
    expect(tab.locator(cd("held-drop-confirm"))).to_have_count(0)
    pf.expect_attrs(hp.cards(tab), "data-id", [ids[1], *ids[3:]])


def test_escape_and_a_click_outside_close_nothing_on_the_held_page(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    hp.notes_held(pair, name, 2)
    ids = [item["id"] for item in second.held()]
    server = second.served()
    sent = rp.writes(tab)
    tab.goto(server.url("/held"))
    shown = hp.card(tab, ids[0])
    shown.locator(cd("held-drop")).click()
    confirm = shown.locator(cd("held-drop-confirm"))
    expect(confirm).to_be_visible()

    tab.keyboard.press("Escape")
    tab.wait_for_timeout(500)

    expect(confirm).to_be_visible()
    expect(shown).to_contain_text(ASKS)
    beside = hp.held_list(tab).evaluate("(list) => { const box = list.getBoundingClientRect(); return [Math.max(4, box.left - 20), box.top + 40]; }")
    above = hp.held_list(tab).evaluate("(list) => { const card = list.querySelector('[data-cd=held-entry]').getBoundingClientRect(); return [card.left + 10, card.top - 6]; }")
    assert outside_every_card(tab, beside) and outside_every_card(tab, above)

    for point in (beside, above):
        tab.mouse.click(*point)
        tab.wait_for_timeout(500)

        expect(confirm).to_be_visible()
    assert urlsplit(tab.url).path == "/held"
    pf.expect_attrs(hp.cards(tab), "data-id", ids)
    assert sent == []


# ==== Try again, rule 468


def test_try_again_lands_an_entry_whose_reason_is_gone(pair, note, tab):
    first, second, remote = pair
    name = hp.served(pair, note)
    (nid,), (entry,) = hp.notes_held(pair, name)
    hp.renoted(first.served(), name, nid, hp.ONCE)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    server = second.served()
    tab.goto(server.url("/held"))
    shown = hp.card(tab, entry["id"])
    expect(shown.locator(cd("held-reason"))).to_contain_text(lc.note_changed(nid))
    sent = rp.writes(tab)

    shown.locator(cd("held-retry")).click()

    expect(shown).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text(LANDED)
    assert sent == [("POST", f"/api/held/{entry['id']}")]
    assert second.held() == []
    sync.both_at_rest(first, second, remote)
    assert [[found["text"] for found in sync.review_read(instance, name)["notes"]] for instance in (first, second)] == [[hp.TWICE]] * 2


def test_try_again_keeps_an_entry_held_again_with_its_new_reason(pair, note, tab):
    first, second, remote = pair
    name = hp.served(pair, note)
    thread, entry = hp.resolve_held(pair, name)
    first.ok("review", "done")
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    now = lc.NO_RESOLVE.replace(lc.NAME, name)
    server = second.served()
    tab.goto(server.url("/held"))
    shown = hp.card(tab, entry["id"])
    reason = shown.locator(cd("held-reason"))
    expect(reason).to_contain_text(lc.came_in(thread))
    sent = rp.writes(tab)

    shown.locator(cd("held-retry")).click()

    expect(pf.toast(tab)).to_contain_text(f"Still held back: {now}")
    expect(reason).to_contain_text(now)
    expect(reason).not_to_contain_text(lc.came_in(thread))
    expect(shown).to_be_visible()
    pf.expect_attrs(hp.cards(tab), "data-id", [entry["id"]])
    assert sent == [("POST", f"/api/held/{entry['id']}")]
    assert sc.held_of(second) == {entry["id"]: ("resolve", [now])}


# ==== Drop, rule 469


def test_drop_asks_first_and_drops_only_after_the_second_press(pair, note, tab):
    first, second, remote = pair
    name = hp.served(pair, note)
    _, (entry,) = hp.notes_held(pair, name)
    server = second.served()
    tab.goto(server.url("/held"))
    shown = hp.card(tab, entry["id"])
    sent = rp.writes(tab)

    shown.locator(cd("held-drop")).click()

    expect(shown).to_contain_text(ASKS)
    expect(shown.locator(cd("held-drop-keep"))).to_have_text("Keep it")
    expect(shown.locator(cd("held-drop-confirm"))).to_have_text("Drop")
    tab.wait_for_timeout(1_000)
    assert sent == []
    assert [item["id"] for item in second.held()] == [entry["id"]]

    shown.locator(cd("held-drop-confirm")).click()

    expect(shown).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text("Dropped.")
    assert sent == [("DELETE", f"/api/held/{entry['id']}")]
    assert second.held() == []
    sync.both_at_rest(first, second, remote)
    assert [[found["text"] for found in sync.review_read(instance, name)["notes"]] for instance in (first, second)] == [[hp.THRICE]] * 2


def test_keep_it_leaves_the_entry_as_it_was(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    (nid,), (entry,) = hp.notes_held(pair, name)
    server = second.served()
    tab.goto(server.url("/held"))
    shown = hp.card(tab, entry["id"])
    expect(shown.locator(cd("held-reason"))).to_contain_text(lc.note_changed(nid))
    tools = hp.controls(shown)
    why = hp.said(shown.locator(cd("held-reason")))
    sent = rp.writes(tab)
    shown.locator(cd("held-drop")).click()
    expect(shown.locator(cd("held-drop-keep"))).to_be_visible()

    shown.locator(cd("held-drop-keep")).click()

    expect(shown.locator(cd("held-drop-confirm"))).to_have_count(0)
    expect(shown).not_to_contain_text(ASKS)
    expect(shown.locator(cd("held-drop"))).to_be_visible()
    assert (hp.controls(shown), hp.said(shown.locator(cd("held-reason")))) == (tools, why)
    tab.wait_for_timeout(1_000)
    assert sent == []
    assert sc.held_of(second) == {entry["id"]: ("note", [lc.note_changed(nid)])}


# ==== Back to drafts, rule 470


def test_a_held_post_all_goes_back_to_drafts(pair, note, tab):
    first, second, remote = pair
    name = hp.served(pair, note)
    thread = hp.questioned(pair, name)
    nid = hp.noted(first.served(), name, hp.ONCE)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    bodies = {CONVERSATION: "Drafted for the conversation.", thread: "Drafted on the thread."}

    def there(server) -> None:
        for on, body in bodies.items():
            server.act_ok(name, "scratch", "reply", thread=on, body=body)
        server.post_all(name, "approve", SUMMARY).expect_ok()
        hp.renoted(server, name, nid, hp.TWICE)

    def here() -> None:
        first.ok("review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n"))
        hp.renoted(first.served(), name, nid, hp.THRICE)

    posted, renote = hp.held_back(pair, there, here)
    server = second.served()
    assert ([item["kind"] for item in second.held()], server.drafts(name)) == (["note", "post"], [])
    tab.goto(server.url("/held"))
    shown = hp.card(tab, posted["id"])
    expect(shown).to_be_visible()
    assert hp.controls(shown) == ["held-drafts", "held-retry", "held-drop"]
    assert hp.controls(hp.card(tab, renote["id"])) == ["held-retry", "held-drop"]
    sent = rp.writes(tab)

    shown.locator(cd("held-drafts")).click()

    told = pf.toast(tab)
    expect(told).to_contain_text("Your drafts are back on")
    expect(told).to_contain_text("to read again and post.")
    expect(told.locator(f'a[href="/reviews/{name}"]')).to_have_count(1)
    expect(shown).to_have_count(0)
    pf.expect_attrs(hp.cards(tab), "data-id", [renote["id"]])
    assert sent == [("POST", f"/api/held/{posted['id']}/drafts")]
    assert sorted((draft["thread"], draft["body"]) for draft in server.drafts(name)) == sorted(bodies.items())
    assert [item["id"] for item in second.held()] == [renote["id"]]

    tab.goto(rp.address(server, name))

    expect(tab.locator("[data-cd=post-all] .post-n")).to_have_text("2")
    expect(rp.conversation(tab)).to_contain_text(bodies[CONVERSATION])
    rp.tab_button(tab, "files").click()
    expect(rp.thread(tab.locator("#app"), thread)).to_contain_text(bodies[thread])


# ==== a review's page, rule 472


def test_a_reviews_page_names_its_own_held_actions(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    other = other_review(pair, note)
    server = second.served()
    line = rp.facts(tab).locator(cd("review-held"))
    tab.goto(rp.address(server, name))
    expect(rp.facts(tab)).to_be_visible()
    expect(line).to_have_count(0)

    hp.notes_held(pair, name, 2)

    expect(line).to_be_visible(timeout=FOLLOWS)
    expect(line).to_have_attribute("data-n", "2")
    expect(line).to_contain_text("2 actions you wrote on this review did not land.")
    show = line.locator("a", has_text="Show them")
    expect(show).to_have_attribute("href", re.compile(r"^/held\b"))
    expect(rp.head(tab).locator(cd("review-held"))).to_have_count(0)
    held = second.held()

    tab.goto(rp.address(server, other))
    expect(rp.facts(tab)).to_be_visible()
    tab.wait_for_timeout(1_000)
    expect(tab.locator(cd("review-held"))).to_have_count(0)
    tab.goto(rp.address(server, name))
    show.click()

    tab.wait_for_url(re.compile(r"/held\b"))
    pf.expect_attrs(hp.cards(tab), "data-id", [item["id"] for item in held])
    expect(hp.card(tab, held[0]["id"])).to_be_in_viewport()

    tab.goto(rp.address(server, name))
    expect(line).to_be_visible()
    for item in held:
        server.delete(f"/api/held/{item['id']}").expect_ok()

    expect(line).to_have_count(0, timeout=FOLLOWS)
