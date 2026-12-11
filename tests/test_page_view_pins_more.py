"""Pinned views of 1.7.0 without the feed, rules 7.1 to 7.6, 7.8, 8.8, 8.9 and 3.10 of the page's round 2: on Home a
view's head starts with its pin, a pressed button that unpins at once, then its name, a pencil that renames it, its
count words and Open the view; an unpin drops the view's list, its rows falling to the last list, and its toast's
Undo pins the view again last, refused in the server's words where its name is taken by then; the pencil opens the
dialog Rename the view, which refuses in the server's words and keeps what was typed; the head of Issues and of the
Reviews list at a pinned view has the same pencil after the view's name; the bar's Pinned unpins with Undo; an
unpin and a rename act once until the page shows them; the focus goes where rules 8.8 and 8.9 say; and a pinned
view of New for you is a list of Home with its own count words, which holds the reviews of pinned project cards too.
Driven through the data-cd hooks named in part C's hook file."""

import re
import time
from collections.abc import Sequence
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import listcases as cases
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

CORE, CORE_QUERY = "Core issues", "label=core"
PAUSED, PAUSED_QUERY = "Paused work", "q=pause"
CORE_VIEW = {"name": CORE, "page": "issues", "query": CORE_QUERY}
PAUSED_VIEW = {"name": PAUSED, "page": "issues", "query": PAUSED_QUERY}
TAKEN = "a view named {} is pinned already"
NAME_RULE = "a view's name is one line of 1 to 80 characters, neither . nor .."
# The head of a view as Home draws it, in order: its pin, its pencil and Open the view by their hooks in brackets,
# every other piece as its words, neighbouring words joined.
PARTS = """(head) => {
  const out = [];
  const visit = (node) => {
    for (const child of node.childNodes) {
      if (child.nodeType === Node.ELEMENT_NODE && ["view-unpin", "view-rename", "list-open"].includes(child.dataset.cd)) out.push(`[${child.dataset.cd}]`);
      else if (child.nodeType === Node.ELEMENT_NODE) visit(child);
      else if (child.nodeType === Node.TEXT_NODE && child.textContent.trim()) {
        const words = child.textContent.replace(/\\s+/g, " ").trim();
        const last = out.length - 1;
        if (last >= 0 && !out[last].startsWith("[")) out[last] = `${out[last]} ${words}`;
        else out.push(words);
      }
    }
  };
  visit(head);
  return out;
}"""
LINE = "|"
LIST = "(list) => [...list.querySelectorAll('[data-cd=issue-row], [data-cd=review-line], [data-cd=star-line]')].map((el) => (el.dataset.cd === 'star-line' ? '|' : el.dataset.name))"
FOCUSED = "(selector) => !!document.activeElement && document.activeElement.matches(selector)"


def home(page: Page, server) -> None:
    page.goto(server.url("/"))
    expect(page.locator(cd("home-section"))).to_have_count(3)


def view_list(page: Page, name: str) -> Locator:
    return page.locator(cd("home-list", list="view", name=name))


def others(page: Page, kind: str = "issue") -> Locator:
    return page.locator(cd("home-list", list="others", kind=kind))


def selector_in_view(name: str, hook: str) -> str:
    return f'[data-cd="home-list"][data-list="view"][data-name="{name}"] [data-cd="list-head"] [data-cd="{hook}"][data-name="{name}"]'


def unpin_of(page: Page, name: str) -> Locator:
    """The pin button of a view's head on Home."""
    return page.locator(selector_in_view(name, "view-unpin"))


def pencil_of(page: Page, name: str) -> Locator:
    """The pencil of a view's head on Home."""
    return page.locator(selector_in_view(name, "view-rename"))


OTHERS_OPEN = '[data-cd="home-list"][data-list="others"][data-kind="issue"] [data-cd="list-open"]'


def expect_focus(page: Page, selector: str, what: str) -> None:
    pf.until(lambda: page.evaluate(FOCUSED, selector), what=what)


def expect_list(scope: Locator, expected: Sequence[str], timeout: float = 10) -> None:
    """Waits until the list of Home shows exactly these rows in this order, LINE after its starred ones."""
    last: list[str] = []
    deadline = time.monotonic() + timeout
    while True:
        last = scope.evaluate(LIST) if scope.count() == 1 else [f"{scope.count()} lists"]
        if last == list(expected):
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"the list shows {last}, not {list(expected)}")
        time.sleep(0.05)


def views_now(page: Page, server, expected: list[dict], what: str) -> None:
    pf.until(lambda: page.evaluate("true") and pf.views_of(server) == expected, what=what)


def unpinned_toast(page: Page, name: str) -> None:
    """The toast of an unpin: its words, then Undo."""
    expect(pf.toast(page)).to_have_text(re.compile(rf"^Unpinned the view {re.escape(name)}\.\s*Undo$"))
    expect(pf.toast(page).locator(cd("toast-undo"))).to_be_visible()


def two_views(isolated, server) -> None:
    """The issues of the list cases, with the views Core issues, which keeps B and A, and Paused work, which keeps H,
    pinned in that order; the last list of Issues on Home then holds G and F_."""
    cases.seed(isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pf.pin_view(server, "issues", PAUSED, PAUSED_QUERY)


# ==== rule 7.1: the head of a view on Home


def test_a_views_head_on_home_is_its_pin_its_name_its_pencil_its_count_and_open_the_view(server, isolated, tab):
    two_views(isolated, server)
    home(tab, server)

    pin = unpin_of(tab, CORE)
    expect(pin).to_have_attribute("aria-pressed", "true")
    expect(pin).to_have_attribute("title", f"Unpin the view {CORE}")
    expect(pin).to_have_attribute("aria-label", f"Unpin the view {CORE}")
    assert pin.evaluate("(el) => el.tagName") == "BUTTON"
    pencil = pencil_of(tab, CORE)
    expect(pencil).to_have_attribute("title", "Rename the view")
    assert pencil.evaluate("(el) => el.tagName") == "BUTTON"
    for name, words in ((CORE, "2 open issues"), (PAUSED, "1 open issue")):
        head = view_list(tab, name).locator(cd("list-head"))
        assert head.evaluate(PARTS) == ["[view-unpin]", name, "[view-rename]", words, "[list-open]"]
    expect(view_list(tab, CORE).locator(cd("list-open"))).to_have_text("Open the view")


# ==== rules 7.2, 7.8 and 8.8: an unpin on Home, its Undo, and the focus


def test_an_unpin_on_home_drops_the_list_moves_the_focus_and_undo_pins_the_view_again_last(server, isolated, tab):
    two_views(isolated, server)
    home(tab, server)
    pf.expect_names(others(tab).locator(cd("issue-row")), [cases.G, cases.F_])
    sent = rp.writes(tab)

    unpin_of(tab, CORE).click()

    unpinned_toast(tab, CORE)
    expect(view_list(tab, CORE)).to_have_count(0)
    pf.expect_names(others(tab).locator(cd("issue-row")), [cases.G, cases.F_, cases.B, cases.A])
    views_now(tab, server, [PAUSED_VIEW], "the view unpinned")
    expect_focus(tab, selector_in_view(PAUSED, "view-unpin"), "the focus on the next view's pin")
    assert [method for method, _ in sent] == ["DELETE"]

    pf.toast(tab).locator(cd("toast-undo")).click()

    views_now(tab, server, [PAUSED_VIEW, CORE_VIEW], "the view pinned again, last")
    pf.expect_names(tab.locator(cd("home-list", list="view")), [PAUSED, CORE])
    pf.expect_names(others(tab).locator(cd("issue-row")), [cases.G, cases.F_])
    expect_focus(tab, selector_in_view(CORE, "view-unpin"), "the focus on the pin of the view pinned again")
    assert sent[1:] == [("POST", "/api/pins/views")]

    unpin_of(tab, CORE).click()

    unpinned_toast(tab, CORE)
    expect(view_list(tab, CORE)).to_have_count(0)
    expect_focus(tab, OTHERS_OPEN, "the focus on the next list's Open link")

    unpin_of(tab, PAUSED).click()

    unpinned_toast(tab, PAUSED)
    expect(tab.locator(cd("home-list", list="view"))).to_have_count(0)
    expect_focus(tab, OTHERS_OPEN, "the focus on the next list's Open link")
    views_now(tab, server, [], "every view unpinned")
    pf.expect_names(others(tab).locator(cd("issue-row")), [cases.H, cases.G, cases.F_, cases.B, cases.A])
    pf.expect_attrs(tab.locator(cd("home-list")), "data-list", ["others", "others"])


def test_undo_of_an_unpin_is_refused_in_the_servers_words_once_the_name_is_taken(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    home(tab, server)
    taken = {"name": CORE, "page": "issues", "query": "label=p1"}

    unpin_of(tab, CORE).click()

    unpinned_toast(tab, CORE)
    pf.toast(tab).hover()
    views_now(tab, server, [], "the view unpinned")
    pf.pin_view(server, "issues", CORE, "label=p1")
    pf.expect_names(view_list(tab, CORE).locator(cd("issue-row")), [cases.H, cases.B])

    pf.toast(tab).locator(cd("toast-undo")).click()

    expect(pf.toast(tab)).to_have_text(TAKEN.format(CORE))
    expect(pf.toast(tab)).to_have_class(re.compile(r"\bck-fail\b"))
    assert pf.views_of(server) == [taken]


# ==== rules 7.3 and 8.8: the pencil on Home and its dialog


def test_the_pencil_on_home_renames_in_its_dialog_refused_in_the_servers_words_and_gives_the_focus_back(server, isolated, tab):
    two_views(isolated, server)
    home(tab, server)
    dialog = pf.dialog(tab, "view-rename")
    field = dialog.locator(cd("field", field="name"))
    error = dialog.locator(cd("ck-error"))

    pencil_of(tab, CORE).click()

    expect(dialog).to_be_visible()
    expect(field).to_have_value(CORE)
    pf.until(lambda: field.evaluate("(el) => document.activeElement === el && el.selectionStart === 0 && el.selectionEnd === el.value.length"), what="the name selected in the field")
    expect(dialog.locator(cd("dialog-ok"))).to_have_text("Rename the view")

    # Each refusal follows one of other words, so that the words shown are those of the attempt just made.
    tries = [(PAUSED, TAKEN.format(PAUSED))]
    for bad in ("", ".", "..", "x" * 81):
        tries += [(bad, NAME_RULE), (PAUSED, TAKEN.format(PAUSED))]
    for typed, words in tries:
        field.fill(typed)
        dialog.locator(cd("dialog-ok")).click()

        expect(error).to_have_text(words)
        expect(field).to_have_value(typed)
        expect(dialog).to_be_visible()
    assert pf.views_of(server) == [CORE_VIEW, PAUSED_VIEW]

    field.fill("Core work")
    field.press("Enter")

    expect(pf.toast(tab)).to_have_text(f"Renamed the view {CORE} to Core work.")
    expect(dialog).to_have_count(0)
    assert pf.views_of(server) == [{"name": "Core work", "page": "issues", "query": CORE_QUERY}, PAUSED_VIEW]
    pf.expect_names(tab.locator(cd("home-list", list="view")), ["Core work", PAUSED])
    expect_focus(tab, selector_in_view("Core work", "view-rename"), "the focus back on the pencil after the rename")

    pencil_of(tab, "Core work").click()
    expect(field).to_have_value("Core work")
    dialog.locator(cd("dialog-cancel")).click()

    expect(dialog).to_have_count(0)
    expect_focus(tab, selector_in_view("Core work", "view-rename"), "the focus back on the pencil after Cancel")
    assert pf.views_of(server) == [{"name": "Core work", "page": "issues", "query": CORE_QUERY}, PAUSED_VIEW]


# ==== rule 7.6: an unpin and a rename act once until the page shows them


def test_an_unpin_and_a_rename_act_once_until_the_page_shows_them(server, isolated, tab):
    two_views(isolated, server)
    home(tab, server)
    unpins = pf.hold(tab, lambda method, url: method == "DELETE" and urlsplit(url).path.startswith("/api/pins/views/"))

    unpin_of(tab, CORE).click()
    rp.pumped(tab, lambda: unpins.seen == 1, what="the unpin sent")
    unpin_of(tab, CORE).click(force=True)
    tab.wait_for_timeout(500)

    assert unpins.seen == 1
    unpins.release()
    expect(view_list(tab, CORE)).to_have_count(0)
    tab.wait_for_timeout(300)
    assert unpins.seen == 1
    assert pf.views_of(server) == [PAUSED_VIEW]

    renames = pf.hold(tab, lambda method, url: method == "PUT" and urlsplit(url).path.startswith("/api/pins/views/"))
    pencil_of(tab, PAUSED).click()
    dialog = pf.dialog(tab, "view-rename")
    dialog.locator(cd("field", field="name")).fill("Paused things")
    dialog.locator(cd("dialog-ok")).click()
    rp.pumped(tab, lambda: renames.seen == 1, what="the rename sent")
    if dialog.count():
        dialog.locator(cd("dialog-ok")).click(force=True)
    tab.wait_for_timeout(500)

    assert renames.seen == 1
    renames.release()
    expect(pf.toast(tab)).to_have_text(f"Renamed the view {PAUSED} to Paused things.")
    tab.wait_for_timeout(300)
    assert renames.seen == 1
    assert pf.views_of(server) == [{"name": "Paused things", "page": "issues", "query": PAUSED_QUERY}]


# ==== rule 7.4: the pencil at a list's pinned view


LISTS = [
    pytest.param("issues", "issues", CORE_QUERY, id="issues"),
    pytest.param("reviews", "reviews", "label=page", id="reviews"),
]


@pytest.mark.parametrize(("which", "page", "query"), LISTS)
def test_the_head_of_a_list_at_a_pinned_view_has_a_pencil_after_its_name(server, isolated, tab, which, page, query):
    cases.seed(isolated)
    pf.pin_view(server, page, CORE, query)
    head_pencil = tab.locator(f'{cd("page-count")} + {cd("view-rename")}')
    tab.goto(server.url(f"/{page}?{query}"))
    expect(tab.locator(cd("page-count"))).to_have_text(f"the pinned view {CORE}")
    expect(pf.view_pin(tab, which)).to_have_text("Pinned")

    expect(head_pencil).to_have_attribute("data-name", CORE)
    expect(head_pencil).to_have_attribute("title", "Rename the view")

    head_pencil.click()

    dialog = pf.dialog(tab, "view-rename")
    expect(dialog.locator(cd("field", field="name"))).to_have_value(CORE)
    dialog.locator(cd("field", field="name")).fill("Core work")
    dialog.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_have_text(f"Renamed the view {CORE} to Core work.")
    expect(tab.locator(cd("page-count"))).to_have_text("the pinned view Core work")
    expect(head_pencil).to_have_attribute("data-name", "Core work")
    expect(pf.view_pin(tab, which)).to_have_attribute("data-name", "Core work")
    assert pf.views_of(server) == [{"name": "Core work", "page": page, "query": query}]

    tab.goto(server.url(f"/{page}"))

    expect(pf.view_pin(tab, which)).to_have_text("Pin this view")
    expect(tab.locator(cd("view-rename"))).to_have_count(0)


# ==== rules 7.5 and 8.9: the bar's Pinned


BAR_VIEWS = [
    pytest.param("issues", "issues", CORE_QUERY, PAUSED_QUERY, id="issues"),
    pytest.param("reviews", "reviews", "label=page", "state=done", id="reviews"),
]


@pytest.mark.parametrize(("which", "page", "query", "other"), BAR_VIEWS)
def test_the_bars_pinned_unpins_with_undo_and_keeps_the_focus(server, isolated, tab, which, page, query, other):
    cases.seed(isolated)
    pf.pin_view(server, page, CORE, query)
    pf.pin_view(server, page, PAUSED, other)
    pin = pf.view_pin(tab, which)
    tab.goto(server.url(f"/{page}?{query}"))
    expect(pin).to_have_text("Pinned")

    pin.click()

    unpinned_toast(tab, CORE)
    expect(pin).to_have_text("Pin this view")
    expect(pin).to_have_attribute("aria-pressed", "false")
    expect_focus(tab, f'{cd("list-bar", bar=which)} {cd("view-pin")}', "the focus kept on the bar's control")
    views_now(tab, server, [{"name": PAUSED, "page": page, "query": other}], "the view unpinned")

    pf.toast(tab).locator(cd("toast-undo")).click()

    views_now(tab, server, [{"name": PAUSED, "page": page, "query": other}, {"name": CORE, "page": page, "query": query}], "the view pinned again, last")
    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("data-name", CORE)


# ==== rule 3.10: a pinned view of New for you on Home


RELEASE = "1-release-work"
WAITING = "Waiting on me"


def test_a_pinned_view_of_new_for_you_is_a_list_of_home_with_its_own_words(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, {f"projects/{RELEASE}.md": sf.project("Release work")})
    carded = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-i", RELEASE)
    starred, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")
    quiet, _ = rp.branch_review(repo, coduck, note, "guide-links", "Link the guide")
    server.post_all(quiet, "comment", "Looks fine so far.").expect_ok()
    server.put(f"/api/pins/{RELEASE}", {}).expect_ok()
    pf.star(server, "reviews", starred)
    card = tab.locator(cd("home-project", name=RELEASE)).locator(cd("home-list", list="project", kind="review"))
    view = tab.locator(cd("home-list", list="view", kind="review", name=WAITING))
    home(tab, server)
    expect_list(card, [carded])
    expect_list(others(tab, "review"), [starred, LINE, quiet])
    expect(tab.locator(cd("home-list", list="view"))).to_have_count(0)

    pf.pin_view(server, "reviews", WAITING, "state=new")

    expect_list(view, [starred, LINE, carded])
    expect(view.locator(cd("list-head"))).to_contain_text("2 reviews new for you, 1 starred")
    expect_list(card, [carded])
    expect_list(others(tab, "review"), [quiet])
