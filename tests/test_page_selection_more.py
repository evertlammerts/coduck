"""One action on the rows checked at a time, whatever starts it: a key, a pick in a panel or a button. A pick made
while another action is being written does nothing and is not kept for later, and a pick made after it is built from
the rows checked then; on the inbox and on a board, through the page's data-cd hooks."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import boardcases as bc
import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

CASE, TOAST = pf.INBOX_NEWEST[0], pf.INBOX_NEWEST[1]
FILE = {issue.name: issue.file for issue in pf.ISSUES}
INBOX = "/inbox?group=off"
BOARD = f"/projects/{bc.P}"


def changes_posted(method: str, url: str) -> bool:
    return method == "POST" and urlsplit(url).path == "/api/changes"


def writes(method: str, url: str) -> bool:
    return method != "GET" and urlsplit(url).path.startswith("/api/")


def state_of(name: str, value: str, over: str) -> dict:
    return sf.set_change("issue", name, "state", value, over=over)


def triaged(name: str, state: str) -> str:
    return FILE[name].replace("state: inbox\n", f"state: {state}\n")


def batches(sent: list[list[dict]]) -> list[list[dict]]:
    """The writes of changes, without the comments posted beside them, which read as a change of the field comments."""
    return [one for one in sent if one[0].get("field") != "comments"]


def check_two(page) -> None:
    pf.expect_names(page.locator(cd("inbox-row")), pf.INBOX_NEWEST)
    pf.click_box(page, CASE)
    pf.click_box(page, TOAST)


def test_a_pick_while_the_key_a_accepts_the_issues_checked_does_nothing(server, example_state, tab):
    path = example_state.path
    original = sf.files_at(path)
    tab.goto(server.url(INBOX))
    check_two(tab)
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    held = pf.hold(tab, changes_posted)

    tab.keyboard.press("a")
    pf.until(lambda: tab.evaluate("true") and held.seen >= 1, what="the acceptance on its way, and held")
    tab.keyboard.press("l")
    labels = pf.menu(tab, "action-labels")
    expect(pf.choice(labels, "urgent")).to_have_attribute("aria-checked", "mixed")
    pf.choice(labels, "urgent").click()
    held.release()

    accepted = pf.landed(tab, path, before)
    pf.expect_names(tab.locator(cd("inbox-row")), pf.INBOX_NEWEST[2:])
    expect(labels).to_have_count(0)
    # A write after it, which a pick kept for later would stand before.
    tab.keyboard.press("u")
    pf.landed(tab, path, accepted)
    accept = [state_of(CASE, "todo", "inbox"), state_of(TOAST, "todo", "inbox")]
    assert sent == [accept, [state_of(TOAST, "inbox", "todo"), state_of(CASE, "inbox", "todo")]]
    assert sf.files_at(path) == original


def test_a_pick_while_the_key_c_cancels_the_issues_checked_with_a_why_does_nothing(server, example_state, tab):
    path = example_state.path
    tab.goto(server.url(INBOX))
    check_two(tab)
    tab.keyboard.press("c")
    cancel = pf.dialog(tab, "cancel")
    cancel.locator(cd("field", field="why")).fill("A duplicate of 3")
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    held = pf.hold(tab, changes_posted)

    cancel.locator(cd("dialog-ok")).click()
    pf.until(lambda: tab.evaluate("true") and held.seen >= 1, what="the cancel on its way, and held")
    # The dialog is let go while its write is under way, which leaves the rows checked and their panels at hand.
    tab.keyboard.press("Escape")
    expect(cancel).to_have_count(0)
    tab.keyboard.press("l")
    labels = pf.menu(tab, "action-labels")
    pf.choice(labels, "urgent").click()
    held.release()

    cancelled = pf.landed(tab, path, before)
    pf.expect_names(tab.locator(cd("inbox-row")), pf.INBOX_NEWEST[2:])
    tab.keyboard.press("u")
    pf.landed(tab, path, cancelled)
    cancelling = [state_of(CASE, "cancelled", "inbox"), state_of(TOAST, "cancelled", "inbox")]
    assert batches(sent) == [cancelling, [state_of(TOAST, "inbox", "cancelled"), state_of(CASE, "inbox", "cancelled")]]
    assert sf.file_at(path, f"issues/{CASE}.md") == FILE[CASE]
    assert sf.file_at(path, f"issues/{TOAST}.md") == FILE[TOAST]


def test_a_pick_while_a_key_of_the_board_writes_does_nothing(server, isolated, tab):
    bc.seed(isolated)
    path = sf.state_path(isolated)
    tab.goto(server.url(BOARD))
    pf.click_box(tab, bc.A)
    pf.click_box(tab, bc.B)
    tab.keyboard.press("j")
    tab.keyboard.press("j")
    expect(tab.locator(cd("board-row", name=bc.B))).to_have_attribute("aria-current", "true")
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    held = pf.hold(tab, writes)

    tab.keyboard.press("a")
    pf.until(lambda: tab.evaluate("true") and held.seen >= 1, what="the acceptance on its way, and held")
    pf.choice(pf.open_action(tab, "board", "state"), "paused").click()
    held.release()

    accepted = pf.landed(tab, path, before)
    expect(tab.locator(cd("board-row", name=bc.B)).locator(cd("issue-state"))).to_have_attribute("data-state", "todo")
    # A pick after it, built from the rows as they are drawn then.
    pf.choice(pf.open_action(tab, "board", "state"), "paused").click()
    pf.landed(tab, path, accepted)
    assert sent == [[sf.set_change("issue", bc.B, "state", "todo")], [state_of(bc.A, "paused", "todo"), state_of(bc.B, "paused", "todo")]]
