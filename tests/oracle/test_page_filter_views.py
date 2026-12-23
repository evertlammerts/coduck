"""Rule 974: the filter of the search field in pinned views, on Home and in the inbox, over the world of the cases
of the filter language. A view of Issues is pinned with the text of the field as the address holds it, the dialog
of Pin this view shows that text as written, and no view is pinned while the text of the field is refused. On Home
a view of Issues with a text shows the rows that the list at its address shows: Home asks the route for the names
that the text keeps, once for each text and not once for each row, at its load and after every change that it
reads again for, and draws from them by the list's own code; a view whose text the language refuses says so, with
the server's words and the copy of the text, and holds no issue. The field of the inbox takes the language by the
code of the field of Issues, with its own placeholder, its note under the row of the field and its chips, a chip
that says the text of the list, Enter and Escape that leave the field, and its own words for an empty list. The
page holds no rule of the language: every word about a mistake is the server's. Driven through the data-cd hooks,
with the page's own clock held where a test counts its times or its reads, or needs every read that a change
starts to have begun."""

from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

import test_page_filter_field as ff
from playwright.sync_api import Error, Locator, Page, expect

import filtercases as fc
import latencypage as lp
import pagefixtures as pf
import statefixtures as sf
from coduck import issues
from pagefixtures import cd

ROOT = Path(__file__).resolve().parents[2]
FOLD, PLAN, FIX = ff.FOLD, ff.PLAN, ff.FIX
SORT, DRAW, PAUSE, REPORT = fc.named(414, 415, 418, 420)
LATER = fc.seconds("2026-12-22T12:00:00+00:00")
MEND = "Open the view, mend the text and pin it again; then unpin this one."
NO_FILTER = "The text of this view is no filter: "
REFUSED = "filter refused"
# The inbox of these tests: the open issues of the world, moved there by one commit, and the one it held.
INBOX = sorted([*ff.OPEN, REPORT], key=issues.order)
INBOX_PLACEHOLDER = "Filter by words, or as no:label"
INBOX_LABEL = "Filter the inbox by words of the title or the name, or by a filter"
NONE_MATCHES = "No issue in the inbox matches these filters."
# A handful of the cases of the file that name no state, since the issues of this inbox have the state inbox: words
# alone, a phrase, a comma, a negation, no: and has:, a project, a parent and a day.
INBOX_HANDFUL = ["fold list", '"list bar"', "label:core,p1", "-label:core", "no:label", "has:twin", "project:3 no:assignee", "parent:412 no:child", "created:>=2026-12-01"]
# The views of Issues that Home is held to: a name, the text of its field and its state.
VIEWS = [
    ("Core or urgent", "label:core,p1", "open"),
    ("Not paired", "no:twin is:open -state:inbox,proposed", "open"),
    ("Paired and closed", "has:twin", "closed"),
    ("Core or page", "(label:core OR label:page) is:open", "all"),
    ("Of the bar", "project:3 no:assignee", "open"),
    ("Not core", "-label:core", "all"),
]
BY_STATE = {"open": ff.OPEN, "closed": ff.CLOSED, "all": ff.OPEN + ff.CLOSED}
READ_FAILED = "CoDuck could not read the state repository: the server failed. "
# The route of the listing of the reviews, which every page reads again after a change of `main`.
REVIEWS = "/api/reviews"
# Whether the search field has the focus.
FOCUSED = "() => document.activeElement !== null && document.activeElement.dataset.cd === 'list-search'"
# The left and the right edge of an element, in whole pixels, and the heights of the bar of the inbox and of what
# stands in its row: the box of the field, the chips, and the note under them.
EDGES = "(el) => { const at = el.getBoundingClientRect(); return [Math.round(at.left), Math.round(at.right)]; }"
BAR = """() => {
  const high = (selector) => Math.round(document.querySelector(selector).getBoundingClientRect().height);
  return { bar: high(".inbox-bar"), field: high("[data-cd=filter-box]"), chips: high("[data-cd=active-filters]"), note: high("[data-f=filter-note]") };
}"""


def view_query(text: str, state: str = "open") -> str:
    """The query of a view of Issues with this text and state, as the list writes its address."""
    return urlencode({"q": text} | ({} if state == "open" else {"state": state}))


def home_view(page: Page, name: str) -> Locator:
    """The list of a pinned view of Issues on Home."""
    return page.locator(cd("home-list", list="view", kind="issue", name=name))


def others(page: Page) -> Locator:
    return page.locator(cd("home-list", list="others", kind="issue"))


def expect_kept(scope: Locator, names) -> None:
    """Waits until the list of Home holds exactly the rows of these names and shows them all, Show more pressed
    as long as it stands there."""
    want = sorted(names, key=issues.order)
    last: list[str] = []

    def holds() -> bool:
        nonlocal last
        more = scope.locator(cd("show-more"))
        if more.count():
            try:
                more.click(timeout=2000)
            except Error:
                return False
        last = sorted(scope.locator(cd("issue-row")).evaluate_all(pf.NAMES), key=issues.order)
        return last == want and scope.get_attribute("data-n") == str(len(want))

    try:
        pf.until(holds)
    except AssertionError:
        raise AssertionError(f"the list of Home shows {last}, not {want}") from None


def stepped_until(page: Page, found: lp.Asked, check, what: str, holding: int = 0) -> None:
    """Moves the page's paused clock on, half a second at a time, until check holds, and then twice more, so that
    what the page asks after it has its answer too, but for holding reads that a test holds."""
    for _ in range(16):
        lp.step(page, found, holding=holding)
        if check():
            lp.steps(page, found, 2, holding=holding)
            return
    raise AssertionError(f"{what} did not hold within 8 seconds of the page's clock")


def reads_begun(page: Page, found: lp.Asked, held: pf.Held, listed: int) -> None:
    """Moves the page's paused clock on until every read of the inbox that a change by hand starts has begun.
    There are two: the one after the change of `main`, which sends the one request that held holds, and the one
    after the listing of the reviews, which the page reads again after the change and which makes every view
    read once more, a step of the clock after its answer; listed is how many answers of the listing the page
    had before the change. Both reads wait for the request held, so a text that the field takes from here on
    is newer than every read under way."""
    stepped_until(page, found, lambda: held.seen == 1 and found.answers(REVIEWS) > listed, "the reads of the inbox after the change", holding=1)


def inboxed(isolated) -> None:
    """The world of the cases with its open issues in the inbox, moved there by one commit by hand."""
    fc.seed(isolated)
    sf.hand_commit(sf.state_path(isolated), {f"issues/{name}.md": fc.issue_file(fc.ISSUES[name] | {"state": "inbox"}) for name in ff.OPEN}, when=LATER)


def inbox_rows(page: Page) -> list[str]:
    return sorted(page.locator(cd("inbox-row")).evaluate_all(pf.NAMES), key=issues.order)


def expect_inbox(page: Page, names) -> None:
    """Waits until the list of the inbox shows exactly the rows of these names, in whatever order."""
    want = sorted(names, key=issues.order)
    last: list[str] = []

    def holds() -> bool:
        nonlocal last
        last = inbox_rows(page)
        return last == want

    try:
        pf.until(holds)
    except AssertionError:
        raise AssertionError(f"the inbox shows {last}, not {want}") from None


def in_inbox(text: str) -> list[str]:
    """The issues of the case of this text that stand in the inbox of these tests."""
    return [name for name in ff.BY_TEXT[text]["issues"] if name in INBOX]


def opened_inbox(page: Page, server, isolated, path: str = "/inbox?group=off", rows=INBOX, held: bool = False) -> lp.Asked:
    """Seeds the inbox of these tests and opens it at the address; with held, the page's clock is installed and
    stopped once the page has drawn. Answers what the page asks of the server from then on."""
    inboxed(isolated)
    if held:
        page.clock.install()
    found = lp.asked(page)
    page.goto(server.url(path))
    expect_inbox(page, rows)
    if held:
        lp.pause(page, found)
    return found


def chip(page: Page) -> Locator:
    """The chip of the text among the filters that the inbox shows beside its field."""
    return page.locator(cd("active-filter", facet="q"))


def list_empty(page: Page) -> Locator:
    return page.locator("[data-f=rows]").locator(cd("empty"))


def expect_bar_of_one_row(page: Page) -> None:
    """Waits until the bar of the inbox is as high as the taller of its field and its chips, and the place of the
    note takes no room: the bar of an inbox that shows no note."""
    last: dict[str, int] = {}

    def holds() -> bool:
        nonlocal last
        last = page.evaluate(BAR)
        return last["note"] == 0 and last["bar"] == max(last["field"], last["chips"])

    try:
        pf.until(holds)
    except AssertionError:
        raise AssertionError(f"the bar of the inbox is higher than its row: {last}") from None


# ==== pinned views


def test_the_pin_dialog_shows_the_text_as_written_and_pins_the_address(server, isolated, tab):
    """Rule 974: a view of Issues is pinned with the text of the field as the address holds it, in the format the
    pins had. The dialog of Pin this view shows the address, which holds the text percent encoded, and under it
    the text as it is written, never read as markup; a view without a text gets no such line."""
    ff.opened(tab, server, isolated)
    dialog = pf.dialog(tab, "view-pin")
    text = "label:core no:twin"

    ff.field(tab).fill(text)
    ff.expect_rows(tab, [FOLD, FIX])
    pf.view_pin(tab).click()

    expect(dialog).to_be_visible()
    expect(dialog.locator(cd("view-text"))).to_have_text(f"Its text: {text}")
    expect(dialog.locator(cd("view-text")).locator("code")).to_have_text(text)
    expect(dialog).to_contain_text("The view is this address as it is now: /issues?q=label%3Acore+no%3Atwin.")

    dialog.locator(cd("field", field="name")).fill("Core, not paired")
    dialog.locator(cd("dialog-ok")).click()

    expect(pf.view_pin(tab)).to_have_text("Pinned")
    view = {"name": "Core, not paired", "page": "issues", "query": "q=label%3Acore+no%3Atwin"}
    assert pf.views_of(server) == [view]
    assert pf.pins_held(isolated) == {"format": 2, "projects": [], "views": [view]}

    ff.field(tab).fill('"<i>fold" list')
    ff.expect_query(tab, {"q": ['"<i>fold" list']})
    pf.view_pin(tab).click()

    expect(dialog.locator(cd("view-text"))).to_have_text('Its text: "<i>fold" list')
    expect(dialog.locator("i")).to_have_count(0)

    dialog.locator(cd("dialog-cancel")).click()
    ff.field(tab).fill("")
    ff.state_button(tab, "closed").click()
    ff.expect_query(tab, {"state": ["closed"]})
    pf.view_pin(tab).click()

    expect(dialog).to_contain_text("The view is this address as it is now: /issues?state=closed.")
    expect(dialog.locator(cd("view-text"))).to_have_count(0)


def test_the_pin_dialog_of_the_reviews_list_is_as_it_was(server, isolated, tab):
    """Rule 974: the Reviews list takes no filter, and the dialog that pins its view shows its address alone."""
    fc.seed(isolated)
    tab.goto(server.url("/reviews?q=fold"))
    dialog = pf.dialog(tab, "view-pin")

    pf.view_pin(tab, "reviews").click()

    expect(dialog).to_contain_text("The view is this address as it is now: /reviews?q=fold.")
    expect(dialog.locator(cd("view-text"))).to_have_count(0)


def test_no_view_is_pinned_while_the_text_of_the_field_is_refused(server, isolated, tab):
    """Rules 973 and 974: while the note says that the text of the field is no filter, Pin this view is off and
    a press on it opens no dialog and pins nothing, at a text typed and at an address written by hand, and a view
    pinned at the address stays pinned; once the text of the list is put back, the dialog pins that text."""
    found = ff.opened(tab, server, isolated)
    pin, dialog = pf.view_pin(tab), pf.dialog(tab, "view-pin")
    ff.typed(tab, found, "label:core")
    ff.expect_rows(tab, ff.CORE)

    ff.typed(tab, found, "label:core OR")
    ff.field(tab).press("Enter")

    expect(ff.words(tab)).to_have_text(ff.NO_TERM)
    expect(pin).to_be_disabled()
    expect(pin).to_have_attribute("title", ff.NO_VIEW)
    pin.click(force=True)
    lp.settle(tab, found)
    assert (dialog.count(), pf.views_of(server)) == (0, [])

    ff.field(tab).press("Escape")
    expect(pin).to_be_enabled()
    pin.click()

    expect(dialog.locator(cd("view-text"))).to_have_text("Its text: label:core")

    dialog.locator(cd("field", field="name")).fill("Core")
    dialog.locator(cd("dialog-ok")).click()
    expect(pin).to_have_text("Pinned")
    ff.typed(tab, found, "label:core (")
    ff.field(tab).press("Enter")

    expect(ff.words(tab)).to_have_text(ff.refusal("label:core (")[1])
    expect(pin).to_have_text("Pinned")
    expect(pin).to_be_disabled()
    pin.click(force=True)
    lp.settle(tab, found)
    assert pf.views_of(server) == [{"name": "Core", "page": "issues", "query": "q=label%3Acore"}]

    tab.goto(server.url("/issues?q=label%3A"))

    expect(ff.words(tab)).to_have_text(ff.MISSING)
    expect(pin).to_be_disabled()
    pin.click(force=True)
    assert dialog.count() == 0


# ==== Home


def test_a_view_pinned_with_a_filter_shows_on_home_the_rows_of_the_list_at_its_address(server, isolated, tab):
    """Rules 969 and 974: for views of Issues pinned with a handful of the cases of the file, each with its state,
    the list of the view on Home holds the issues of the case that the state keeps, its head counts them, and
    Issues at the address of the view shows the same rows."""
    fc.seed(isolated)
    for name, text, state in VIEWS:
        pf.pin_view(server, "issues", name, view_query(text, state))
    kept = {name: [issue for issue in ff.BY_TEXT[text]["issues"] if issue in BY_STATE[state]] for name, text, state in VIEWS}
    counted = {"Core or urgent": "4 open issues", "Not paired": "8 open issues", "Paired and closed": "1 closed issue", "Core or page": "4 issues", "Of the bar": "4 open issues", "Not core": "10 issues"}

    tab.goto(server.url("/"))

    for name, text, state in VIEWS:
        expect_kept(home_view(tab, name), kept[name])
        expect(home_view(tab, name).locator(cd("list-head"))).to_contain_text(counted[name])
        expect(home_view(tab, name).locator(cd("list-open"))).to_have_attribute("href", f"/issues?{view_query(text, state)}")
        expect(home_view(tab, name).locator(cd("view-refused"))).to_have_count(0)
    assert {name: len(found) for name, found in kept.items()} == {"Core or urgent": 4, "Not paired": 8, "Paired and closed": 1, "Core or page": 4, "Of the bar": 4, "Not core": 10}

    for name, text, state in VIEWS:
        tab.goto(server.url(f"/issues?{view_query(text, state)}"))

        ff.expect_rows(tab, kept[name])
        expect(pf.view_pin(tab)).to_have_text("Pinned")
        expect(pf.view_pin(tab)).to_have_attribute("data-name", name)


def test_the_rows_of_a_view_on_home_follow_an_issue_that_enters_or_leaves_its_filter(server, isolated, tab):
    """Rule 974: Home reads the names that the text of a view keeps again with its rows, so an issue that another
    writer gives the label of the filter enters the list of the view, and one that loses it leaves, without a
    reload; an issue that leaves stands under Other open issues, one that enters no longer does; and Issues at
    the address of the view shows the rows that Home shows."""
    fc.seed(isolated)
    pf.pin_view(server, "issues", "Core", view_query("label:core"))
    path = sf.state_path(isolated)
    tab.goto(server.url("/"))
    expect_kept(home_view(tab, "Core"), ff.CORE)
    expect_kept(others(tab), [name for name in ff.OPEN if name not in ff.CORE])

    sf.hand_commit(path, {f"issues/{PLAN}.md": fc.issue_file(fc.ISSUES[PLAN] | {"labels": ["p1"]}), f"issues/{DRAW}.md": fc.issue_file(fc.ISSUES[DRAW] | {"labels": ["c", "CORE"]})}, when=LATER)

    expect_kept(home_view(tab, "Core"), [FOLD, FIX, DRAW])
    expect_kept(others(tab), [name for name in ff.OPEN if name not in (FOLD, FIX, DRAW)])
    expect(home_view(tab, "Core").locator(cd("list-head"))).to_contain_text("3 open issues")

    sf.hand_commit(path, {f"issues/{FIX}.md": fc.issue_file(fc.ISSUES[FIX] | {"state": "complete"})}, when=LATER + 60)

    expect_kept(home_view(tab, "Core"), [FOLD, DRAW])

    tab.goto(server.url(f"/issues?{view_query('label:core')}"))

    ff.expect_rows(tab, [FOLD, DRAW])


def test_a_view_of_words_alone_is_as_it_was_on_home(server, isolated, tab):
    """Rule 974: a view whose text is words alone keeps on Home the issues whose name or title holds each word,
    in any case, as before Home asked the route, and a view without a text the issues that its clicks keep; each
    shows the rows of the list at its address."""
    fc.seed(isolated)
    views = [("Folds", "q=FOLD", fc.named(410, 416)), ("Fold a list", "q=fold+list", [FOLD]), ("The pause", "q=418+pause&state=all", [PAUSE]), ("Nothing", "q=no-such-words", []), ("By its label", "label=core", [FOLD, PLAN])]
    for name, query, _ in views:
        pf.pin_view(server, "issues", name, query)

    tab.goto(server.url("/"))

    for name, _, kept in views:
        expect_kept(home_view(tab, name), kept)
    expect(home_view(tab, "Nothing").locator(cd("empty"))).to_have_text("The view keeps no issue now.")

    for name, query, kept in views:
        tab.goto(server.url(f"/issues?{query}"))

        ff.expect_rows(tab, kept)


def test_home_asks_the_route_once_for_each_text_of_a_view_and_not_for_each_row(server, isolated, tab):
    """Rule 974: at its load Home asks the route once for the text of each view of Issues that has one, the text
    as the query of the view holds it: once for a text that two views share, nothing for a view without a text
    or with one of blanks alone, nothing for a view of the Reviews list, and nothing for a row. It asks nothing
    more while nothing changes, and asks each text once again after a change of `main`, after a comment and after
    a pin, since each of them can change what a text keeps or which texts there are."""
    fc.seed(isolated)
    path = sf.state_path(isolated)
    for name, query in (("Core", "q=label%3Acore"), ("Core of any state", "q=label%3Acore&state=all"), ("Folds", "q=fold"), ("By its label", "label=core"), ("Blanks", "q=++")):
        pf.pin_view(server, "issues", name, query)
    pf.pin_view(server, "reviews", "Reviews of the fold", "q=label%3Acore+fold")
    tab.clock.install()
    found = lp.asked(tab)
    sent = ff.asked_texts(tab)

    tab.goto(server.url("/"))
    expect_kept(home_view(tab, "Core"), ff.CORE)
    expect_kept(home_view(tab, "Folds"), fc.named(410, 416))
    expect_kept(home_view(tab, "Blanks"), ff.OPEN)
    lp.pause(tab, found)
    at_load = Counter(sent)
    lp.steps(tab, found, 4)
    at_rest = Counter(sent)

    sf.hand_commit(path, {f"issues/{PLAN}.md": fc.issue_file(fc.ISSUES[PLAN] | {"labels": ["p1"]})}, when=LATER)
    stepped_until(tab, found, lambda: sent.count("fold") > 1, "the asks after the change of main")
    expect_kept(home_view(tab, "Core"), [FOLD, FIX])
    after_main = Counter(sent)

    server.new_comment("issues", FOLD, "Does the group stay folded after a reload?")
    stepped_until(tab, found, lambda: sent.count("fold") > 2, "the asks after the comment")
    after_comment = Counter(sent)

    pf.pin_view(server, "issues", "Without a label", "q=no%3Alabel")
    stepped_until(tab, found, lambda: sent.count("fold") > 3, "the asks after the pin")
    expect_kept(home_view(tab, "Without a label"), fc.named(422, 423))
    after_pin = Counter(sent)

    assert at_load == {"label:core": 1, "fold": 1}
    assert at_rest == at_load
    assert after_main == {"label:core": 2, "fold": 2}
    assert after_comment == {"label:core": 3, "fold": 3}
    assert after_pin == {"label:core": 4, "fold": 4, "no:label": 1}


def test_an_ask_of_a_view_that_fails_fails_the_read_of_home_and_is_read_again(server, isolated, tab):
    """Rule 974: an ask of the text of a view that fails otherwise than by a refusal fails the read of Home, as
    every read that fails does, and makes no view that keeps every issue or none. At its load Home says that it
    could not read, draws no list, asks again at each poll, and draws itself once the route answers, with the
    rows of every view. Where Home is drawn and an ask fails at a refresh, the lists stay as they were drawn, the
    page says so once, and once the route answers again the lists follow what changed."""
    fc.seed(isolated)
    path = sf.state_path(isolated)
    pf.pin_view(server, "issues", "Core", view_query("label:core"))
    pf.pin_view(server, "issues", "Urgent", view_query("label:p1"))
    down = pf.failing(tab, ff.is_ask("label:core"), status=500, error="the server failed")

    tab.goto(server.url("/"))

    expect(tab.locator(cd("read-failed"))).to_have_text(f"{READ_FAILED}The page draws itself once it answers again.")
    pf.until(lambda: tab.evaluate("true") and len(down.failed) > 2, what="the ask read again at the polls")
    assert (tab.locator(cd("home-list")).count(), tab.locator(cd("read-failed")).count()) == (0, 1)

    down.on = False

    expect_kept(home_view(tab, "Core"), ff.CORE)
    expect_kept(home_view(tab, "Urgent"), [PLAN, SORT])
    expect(tab.locator(cd("read-failed"))).to_have_count(0)

    lp.watch_toasts(tab, cd("home-list"), "")
    down.on = True
    failed = len(down.failed)
    sf.hand_commit(path, {f"issues/{PLAN}.md": fc.issue_file(fc.ISSUES[PLAN] | {"labels": ["fresh"]})}, when=LATER)

    expect(pf.toast(tab)).to_have_text(f"{READ_FAILED}The page shows what it read before, and reads again on the next poll.")
    pf.until(lambda: tab.evaluate("true") and len(down.failed) > failed + 2, what="the ask read again at the polls")
    assert [words for words, _ in lp.told(tab)] == [f"{READ_FAILED}The page shows what it read before, and reads again on the next poll."]
    expect_kept(home_view(tab, "Core"), ff.CORE)
    expect_kept(home_view(tab, "Urgent"), [PLAN, SORT])
    expect(home_view(tab, "Core").locator(cd("list-head"))).to_contain_text("3 open issues")

    down.on = False

    expect_kept(home_view(tab, "Core"), [FOLD, FIX])
    expect_kept(home_view(tab, "Urgent"), [SORT])


def test_a_view_whose_text_is_refused_says_so_on_home_and_holds_no_issue(server, isolated, tab):
    """Rule 974: a view whose text the language refuses, as one pinned by an older version, holds no issue on
    Home: its head says "filter refused" in the place of its count, and in the place of its rows stand the
    server's words, in the tone of a warning, the copy of the text with the character at the place marked, an
    empty cell where the place is past the end, shown as written and never as markup, and how to mend the view.
    Its issues stand under Other open issues, its head keeps the pin and the pencil, and Open the view leads to
    Issues at its address, where the note says the same words."""
    fc.seed(isolated)
    refused = [("No term", "label:core OR", "O"), ("No value", "label:", ""), ("Markup", '"<i>fold', '"')]
    for name, text, _ in refused:
        pf.pin_view(server, "issues", name, view_query(text))
    pf.pin_view(server, "issues", "Urgent", view_query("label:p1"))

    tab.goto(server.url("/"))

    expect_kept(home_view(tab, "Urgent"), [PLAN, SORT])
    for name, text, marked in refused:
        found = home_view(tab, name)
        place, words = ff.refusal(text)
        expect(found).to_have_attribute("data-n", "0")
        expect(found.locator(cd("list-head"))).to_contain_text(REFUSED)
        expect(found.locator(cd("view-refused")).locator(cd("view-words"))).to_have_text(f"{NO_FILTER}{words}")
        expect(found.locator(cd("view-echo"))).to_have_text(text)
        expect(found.locator(cd("view-echo")).locator(cd("filter-at"))).to_have_attribute("data-place", str(place))
        expect(found.locator(cd("view-echo")).locator(cd("filter-at"))).to_have_text(marked)
        expect(found.locator(cd("view-mend"))).to_have_text(MEND)
        expect(found.locator(cd("issue-row"))).to_have_count(0)
        expect(found.locator(cd("empty"))).to_have_count(0)
        expect(found.locator(cd("view-unpin"))).to_be_enabled()
        expect(found.locator(cd("view-rename"))).to_be_enabled()
        expect(found.locator(cd("list-open"))).to_have_attribute("href", f"/issues?{view_query(text)}")
    expect(home_view(tab, "No term").locator(cd("view-words"))).to_have_text(f"{NO_FILTER}{ff.NO_TERM}")
    expect(home_view(tab, "No value").locator(cd("view-words"))).to_have_text(f"{NO_FILTER}{ff.MISSING}")
    expect(home_view(tab, "Markup").locator("i")).to_have_count(0)
    assert home_view(tab, "No term").locator(cd("view-words")).evaluate(ff.STYLE, "color") == ff.WARN
    count = home_view(tab, "No term").locator(cd("list-head")).locator(cd("refused-count"))
    expect(count).to_have_text(REFUSED)
    expect(count.locator("svg")).to_be_visible()
    assert count.evaluate(ff.STYLE, "color") == ff.WARN
    expect_kept(others(tab), [name for name in ff.OPEN if name not in (PLAN, SORT)])

    home_view(tab, "No term").locator(cd("list-open")).click()

    expect(ff.words(tab)).to_have_text(ff.NO_TERM)
    expect(ff.field(tab)).to_have_value("label:core OR")
    expect(pf.view_pin(tab)).to_be_disabled()
    assert ff.shown(tab) == []


def test_a_refused_view_is_mended_by_a_view_of_the_mended_text(server, isolated, tab):
    """Rule 974: the way that Home names mends a refused view: Issues at its address takes a mended text, which
    is pinned as a view of its own, and the refused view is unpinned on Home, where the new view shows its rows."""
    fc.seed(isolated)
    pf.pin_view(server, "issues", "Core", view_query("label:core OR"))
    tab.goto(server.url("/"))
    expect(home_view(tab, "Core").locator(cd("view-refused"))).to_be_visible()

    home_view(tab, "Core").locator(cd("list-open")).click()
    expect(ff.words(tab)).to_have_text(ff.NO_TERM)
    ff.field(tab).fill("label:core")
    ff.expect_rows(tab, ff.CORE)
    pf.view_pin(tab).click()
    dialog = pf.dialog(tab, "view-pin")
    dialog.locator(cd("field", field="name")).fill("Core, mended")
    dialog.locator(cd("dialog-ok")).click()
    expect(pf.view_pin(tab)).to_have_text("Pinned")
    tab.goto(server.url("/"))
    home_view(tab, "Core").locator(cd("view-unpin")).click()

    expect(home_view(tab, "Core")).to_have_count(0)
    expect_kept(home_view(tab, "Core, mended"), ff.CORE)
    assert pf.views_of(server) == [{"name": "Core, mended", "page": "issues", "query": "q=label%3Acore"}]


# ==== the inbox


def test_the_field_of_the_inbox_says_that_it_takes_a_filter(server, isolated, tab):
    """Rule 974: the field of the inbox says by its shorter placeholder that it takes a filter, a screen reader
    hears that it takes words or a filter, and the question mark stands at its right end; until a text is
    refused no note stands in the page, and the note has its place in the page for what comes into it, which
    takes no room: the bar is as high as its one row."""
    opened_inbox(tab, server, isolated)

    expect(ff.field(tab)).to_have_attribute("placeholder", INBOX_PLACEHOLDER)
    expect(ff.field(tab)).to_have_attribute("aria-label", INBOX_LABEL)
    expect(ff.field(tab)).not_to_have_attribute("aria-invalid", "true")
    expect(ff.help_button(tab)).to_have_text("?")
    expect(ff.help_button(tab)).to_have_attribute("title", ff.HOW)
    expect(ff.note(tab)).to_have_count(0)
    expect(tab.locator("[data-f=filter-note]")).to_have_attribute("role", "status")
    expect(ff.count_line(tab)).to_have_attribute("role", "status")
    expect(chip(tab)).to_have_count(0)
    expect_bar_of_one_row(tab)
    inside, mark_box = ff.field(tab).bounding_box(), ff.help_button(tab).bounding_box()
    assert inside is not None and mark_box is not None
    assert inside["x"] + inside["width"] - 34 <= mark_box["x"] and mark_box["x"] + mark_box["width"] <= inside["x"] + inside["width"]
    assert ff.field(tab).evaluate(ff.STYLE, "paddingRight") == "34px"


def test_the_inbox_shows_the_rows_that_the_route_names_for_a_filter(server, isolated, tab):
    """Rules 969 and 974: for a handful of the cases of the file, the list of the inbox shows the issues of the
    case that stand in the inbox, each text asked once as the field holds it, the address holds the text, the
    head of the list counts the rows, the chip beside the field says the text as it is written, without quotes
    around it, and nothing marks the field."""
    found = opened_inbox(tab, server, isolated)
    sent = ff.asked_texts(tab)

    for text in INBOX_HANDFUL:
        ff.typed(tab, found, text)

        expect_inbox(tab, in_inbox(text))
        ff.expect_query(tab, {"group": ["off"], "q": [text]})
        expect(tab.locator(cd("list-count"))).to_have_attribute("data-n", str(len(in_inbox(text))))
        expect(chip(tab)).to_have_text(text)
        expect(ff.note(tab)).to_have_count(0)
        expect(ff.field(tab)).not_to_have_attribute("aria-invalid", "true")

    assert sent == INBOX_HANDFUL
    assert [len(in_inbox(text)) for text in INBOX_HANDFUL] == [1, 1, 4, 9, 3, 1, 4, 1, 8]

    ff.typed(tab, found, "   ")

    expect_inbox(tab, INBOX)
    ff.expect_query(tab, {"group": ["off"]})
    expect(chip(tab)).to_have_count(0)
    assert sent == INBOX_HANDFUL


def test_the_text_of_the_inbox_joins_its_facets_and_follows_a_change_by_anyone(server, isolated, tab):
    """Rule 974: the list of the inbox keeps what the text and every facet keep, the counts of the facets are
    taken through the text, and the names that the text keeps are read again with the rows, so a label that
    another writer gives an issue of the inbox brings its row into the list of the text."""
    opened_inbox(tab, server, isolated)
    ff.field(tab).fill("no:label")
    expect_inbox(tab, fc.named(420, 422, 423))

    assert tab.locator(cd("facet", facet="product")).locator(cd("facet-value")).evaluate_all(pf.FACET_VALUES) == [["1-lantern", 1], ["2-beacon", 2]]
    tab.locator(cd("facet", facet="product")).locator(cd("facet-value", value="2-beacon")).click()

    expect_inbox(tab, fc.named(420, 423))
    ff.expect_query(tab, {"group": ["off"], "product": ["2-beacon"], "q": ["no:label"]})
    expect(ff.field(tab)).to_have_value("no:label")

    tab.locator(cd("active-filter", facet="product")).click()
    ff.field(tab).fill("label:fresh")
    expect_inbox(tab, [])

    sf.hand_commit(sf.state_path(isolated), {f"issues/{REPORT}.md": fc.issue_file(fc.ISSUES[REPORT] | {"labels": ["fresh"]})}, when=LATER + 60)

    expect_inbox(tab, [REPORT])
    expect(ff.field(tab)).to_have_value("label:fresh")


def test_the_names_read_with_the_rows_of_the_inbox_are_taken_only_for_the_text_of_its_list(server, isolated, tab):
    """Rule 974: the rows and the names that the inbox draws are of one text. A read of the rows that began
    before the field made another text the list's brings the names of the text that the list had then, and the
    inbox does not take them: the rows, the address and the chip stay those of the text of the field, from no
    text to a text and from one text to another. The page's clock is held, and the field takes its text only
    once every read that the change starts has begun, so that the names which come with the rows are those of
    the text that the list had before, and no read that began after the field took its text draws in their
    place."""
    found = opened_inbox(tab, server, isolated, held=True)
    path = sf.state_path(isolated)
    inbox = {"state": "inbox"}

    rows_read = pf.hold(tab, lp.is_get("/api/issues"))
    listed = found.answers(REVIEWS)
    sf.hand_commit(path, {f"issues/{PLAN}.md": fc.issue_file(fc.ISSUES[PLAN] | inbox | {"labels": ["core", "p1", "fresh"]})}, when=LATER + 60)
    reads_begun(tab, found, rows_read, listed)
    ff.typed(tab, found, "label:core", holding=1)
    expect_inbox(tab, ff.CORE)
    ff.expect_query(tab, {"group": ["off"], "q": ["label:core"]})
    rows_read.release()
    lp.settle(tab, found)

    assert (inbox_rows(tab), ff.query(tab), ff.field(tab).input_value(), chip(tab).text_content()) == (ff.CORE, {"group": ["off"], "q": ["label:core"]}, "label:core", "label:core")

    names_read = pf.hold(tab, ff.is_ask("label:core"))
    listed = found.answers(REVIEWS)
    sf.hand_commit(path, {f"issues/{FOLD}.md": fc.issue_file(fc.ISSUES[FOLD] | inbox | {"labels": ["core", "fresh"]})}, when=LATER + 120)
    reads_begun(tab, found, names_read, listed)
    ff.typed(tab, found, "label:p1", holding=1)
    expect_inbox(tab, [PLAN, SORT])
    ff.expect_query(tab, {"group": ["off"], "q": ["label:p1"]})
    names_read.release()
    lp.settle(tab, found)

    assert (inbox_rows(tab), ff.query(tab), ff.field(tab).input_value(), chip(tab).text_content()) == ([PLAN, SORT], {"group": ["off"], "q": ["label:p1"]}, "label:p1", "label:p1")


def test_the_line_of_the_count_of_the_inbox_counts_the_issues_of_a_folded_group(server, isolated, tab):
    """Rule 974: the line that no eye sees says, one second after the last change of the text, how many issues
    the head of the list counts, those of a group that is folded among them, of which no row shows."""
    found = opened_inbox(tab, server, isolated, path="/inbox", held=True)
    lantern = [name for name in INBOX if fc.ISSUES[name]["product"] == "1-lantern"]
    kept = in_inbox("label:core,p1")

    tab.locator(cd("group-head", group="1-lantern")).click()
    expect_inbox(tab, [name for name in INBOX if name not in lantern])
    ff.typed(tab, found, "label:core,p1")
    expect(tab.locator(cd("list-count"))).to_have_attribute("data-n", "4")
    tab.clock.run_for(ff.STILL_MS - 1)
    early = ff.count_line(tab).text_content()
    tab.clock.run_for(1)

    expect(ff.count_line(tab)).to_have_text("4 issues shown")
    expect(tab.locator(cd("list-group", group="1-lantern"))).to_have_attribute("data-n", "4")
    assert (early, inbox_rows(tab), len(kept), [name for name in kept if name not in lantern]) == ("", [], 4, [])


def test_a_refusal_in_the_inbox_shows_under_the_row_of_the_field_and_its_chips(server, isolated, tab):
    """Rules 973 and 974: in the inbox a text that the server refuses shows nothing while it is typed, and its
    note one second after the last change of the text and not before: the server's words, the copy with its
    mark, whose rows the list still shows and how to put that text back. The note stands under the row of the
    field and its chips and above the list, and draws no row; the field is marked invalid and described by it;
    the rows, the address and the chip stay those of the text taken last; a further refusal takes its place as
    it comes, and a text that is taken takes the note away, with the room it took."""
    found = opened_inbox(tab, server, isolated, held=True)
    lp.watch_for(tab, cd("filter-note"))

    ff.typed(tab, found, "label:")
    tab.clock.run_for(ff.STILL_MS - 1)
    meanwhile = (inbox_rows(tab), ff.query(tab), ff.field(tab).get_attribute("aria-invalid"))
    ff.typed(tab, found, "label:core")
    expect_inbox(tab, ff.CORE)
    tab.clock.run_for(3 * ff.STILL_MS)
    lp.settle(tab, found)

    assert meanwhile == (INBOX, {"group": ["off"]}, None)
    assert not lp.was_seen(tab), "a text on its way to a filter showed a note"

    ff.typed(tab, found, "label:")
    tab.clock.run_for(ff.STILL_MS - 1)
    early = (ff.note(tab).count(), ff.field(tab).get_attribute("aria-invalid"))
    lp.count_draws(tab)
    tab.clock.run_for(1)

    expect(ff.words(tab)).to_have_text(ff.MISSING)
    expect(ff.echo(tab)).to_have_text("label:")
    expect(ff.mark(tab)).to_have_attribute("data-place", "7")
    expect(ff.mark(tab)).to_have_text("")
    expect(ff.says(tab)).to_have_text(f"The rows are still those of label:core. {ff.QUOTES}")
    expect(ff.back(tab)).to_have_text("Put label:core back")
    expect(ff.back(tab)).to_have_attribute("title", ff.SAME)
    expect(ff.how(tab)).to_have_text(ff.HOW)
    expect(ff.note(tab)).to_have_attribute("role", "status")
    expect(ff.field(tab)).to_have_attribute("aria-invalid", "true")
    expect(ff.field(tab)).to_have_attribute("aria-describedby", ff.note(tab).get_attribute("id") or "no id")
    expect(chip(tab)).to_have_text("label:core")
    assert early == (0, None)
    assert (inbox_rows(tab), ff.query(tab)) == (ff.CORE, {"group": ["off"], "q": ["label:core"]})
    assert [draw for draw in lp.draws(tab) if "filter" not in draw and "list-search" not in draw] == [], "the note drew the list again"
    above, beside, under, below = ff.box(tab).bounding_box(), tab.locator(cd("active-filters")).bounding_box(), ff.note(tab).bounding_box(), tab.locator("[data-f=layout]").bounding_box()
    assert above is not None and beside is not None and under is not None and below is not None
    assert max(above["y"] + above["height"], beside["y"] + beside["height"]) <= under["y"] and under["y"] + under["height"] <= below["y"], "the note stands under the row of the field and its chips"
    assert abs(above["y"] + above["height"] / 2 - beside["y"] - beside["height"] / 2) <= 2 and above["x"] + above["width"] <= beside["x"], "the chips stand beside the field"

    ff.typed(tab, found, "label:core OR")

    expect(ff.words(tab)).to_have_text(ff.NO_TERM)
    expect(ff.mark(tab)).to_have_text("O")

    ff.back(tab).click()

    expect(ff.field(tab)).to_have_value("label:core")
    expect(ff.note(tab)).to_have_count(0)

    ff.typed(tab, found, "label:core OR")
    ff.field(tab).press("Enter")
    expect(ff.words(tab)).to_have_text(ff.NO_TERM)
    ff.typed(tab, found, "label:p1")

    expect(ff.note(tab)).to_have_count(0)
    expect_inbox(tab, [PLAN, SORT])
    ff.expect_query(tab, {"group": ["off"], "q": ["label:p1"]})
    expect(ff.field(tab)).not_to_have_attribute("aria-invalid", "true")
    assert ff.field(tab).get_attribute("aria-describedby") is None
    expect_bar_of_one_row(tab)

    tab.clock.run_for(ff.STILL_MS)

    expect(ff.count_line(tab)).to_have_text("2 issues shown")


def test_enter_and_escape_leave_the_field_of_the_inbox_but_enter_on_a_text_that_is_not_taken(server, isolated, tab):
    """Rule 974: the keys of the field that differ in the inbox. `/` puts the cursor in the field. Enter on a
    text that is taken leaves the field, with the text and its rows, so that the keys of the list act again;
    Enter on a text that is refused shows the refusal at once and stays in the field. Escape does what it does
    on Issues, it puts the text of the list back while the text is refused and else empties the field, and then
    leaves the field. Enter on a text whose answer has not come stays in the field until the answer, and leaves
    it when the answer takes the text, so that the keys of the list act on the rows of that text."""
    found = opened_inbox(tab, server, isolated, held=True)
    folds = fc.named(410, 416)

    tab.keyboard.press("/")
    expect(ff.field(tab)).to_be_focused()
    tab.keyboard.type("fold")
    lp.settle(tab, found)
    expect_inbox(tab, folds)
    tab.keyboard.press("Enter")

    expect(ff.field(tab)).not_to_be_focused()
    expect(ff.field(tab)).to_have_value("fold")
    assert (inbox_rows(tab), ff.query(tab)) == (folds, {"group": ["off"], "q": ["fold"]})

    tab.keyboard.press("j")

    expect(tab.locator(cd("inbox-row", name=FOLD))).to_have_attribute("aria-current", "true")

    tab.keyboard.press("/")
    expect(ff.field(tab)).to_be_focused()
    tab.keyboard.insert_text("label:")
    lp.settle(tab, found)
    before = ff.note(tab).count()
    tab.keyboard.press("Enter")

    expect(ff.words(tab)).to_have_text(ff.MISSING)
    expect(ff.field(tab)).to_be_focused()
    expect(ff.says(tab)).to_have_text(f"The rows are still those of fold. {ff.QUOTES}")
    assert (before, inbox_rows(tab)) == (0, folds)

    tab.keyboard.press("Escape")

    expect(ff.field(tab)).to_have_value("fold")
    expect(ff.field(tab)).not_to_be_focused()
    expect(ff.note(tab)).to_have_count(0)
    assert (inbox_rows(tab), ff.query(tab)) == (folds, {"group": ["off"], "q": ["fold"], "issue": [FOLD]})

    tab.keyboard.press("/")
    expect(ff.field(tab)).to_be_focused()
    tab.keyboard.press("Escape")

    expect(ff.field(tab)).to_have_value("")
    expect(ff.field(tab)).not_to_be_focused()
    expect_inbox(tab, INBOX)
    ff.expect_query(tab, {"group": ["off"], "issue": [FOLD]})

    waits = pf.hold(tab, ff.is_ask("unfold"))
    ff.field(tab).fill("unfold")
    pf.until(lambda: tab.evaluate("true") and waits.seen == 1, what="the ask of the text held")
    ff.field(tab).press("Enter")
    still = (tab.evaluate(FOCUSED), inbox_rows(tab))
    waits.release()

    expect_inbox(tab, fc.named(416))
    expect(ff.field(tab)).not_to_be_focused()
    expect(ff.field(tab)).to_have_value("unfold")
    assert still == (True, INBOX)

    tab.keyboard.press("x")

    expect(pf.row_check(tab, fc.named(416)[0])).to_be_checked()
    expect(ff.field(tab)).to_have_value("unfold")


def test_enter_before_the_answer_leaves_the_field_of_the_inbox_only_for_the_text_it_was_pressed_on(server, isolated, tab):
    """Rule 974: Enter on a text whose answer has not come leaves the field of the inbox only when the answer
    takes that text while the reader stayed with it. A key typed after Enter is meant for the field, and the
    field keeps the focus when the text that it made is taken; so it does for a reader who left the field after
    Enter and came back to it; and where the answer refuses the text or fails, the note shows at once and the
    field keeps the focus, also when the text is asked again and taken."""
    found = opened_inbox(tab, server, isolated)
    folds = fc.named(410, 416)

    first = pf.hold(tab, ff.is_ask("fol"))
    ff.field(tab).fill("fol")
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the ask of the text held")
    ff.field(tab).press("Enter")
    tab.keyboard.type("d")
    first.release()

    expect_inbox(tab, folds)
    ff.expect_query(tab, {"group": ["off"], "q": ["fold"]})
    lp.settle(tab, found)
    assert tab.evaluate(FOCUSED)

    second = pf.hold(tab, ff.is_ask("fold list"))
    ff.field(tab).fill("fold list")
    pf.until(lambda: tab.evaluate("true") and second.seen == 1, what="the ask of the text held")
    ff.field(tab).press("Enter")
    tab.locator(cd("page-title")).click()
    away = tab.evaluate(FOCUSED)
    tab.keyboard.press("/")
    expect(ff.field(tab)).to_be_focused()
    second.release()

    expect_inbox(tab, [FOLD])
    lp.settle(tab, found)
    assert (away, tab.evaluate(FOCUSED)) == (False, True)

    third = pf.hold(tab, ff.is_ask("label:"))
    ff.field(tab).fill("label:")
    pf.until(lambda: tab.evaluate("true") and third.seen == 1, what="the ask of the text held")
    ff.field(tab).press("Enter")
    third.release()

    expect(ff.words(tab)).to_have_text(ff.MISSING)
    expect(ff.field(tab)).to_be_focused()
    assert inbox_rows(tab) == [FOLD]

    down = pf.failing(tab, ff.is_ask("label:core"), status=500, error="the server failed")
    fourth = pf.hold(tab, ff.is_ask("label:core"))
    ff.field(tab).fill("label:core")
    pf.until(lambda: tab.evaluate("true") and fourth.seen == 1, what="the ask of the text held")
    ff.field(tab).press("Enter")
    fourth.release()

    expect(ff.words(tab)).to_have_text(f"{ff.NOT_ASKED}the server failed.")
    expect(ff.field(tab)).to_be_focused()

    down.on = False

    expect_inbox(tab, ff.CORE)
    expect(ff.note(tab)).to_have_count(0)
    lp.settle(tab, found)
    assert tab.evaluate(FOCUSED)


def test_an_empty_list_of_the_inbox_says_what_the_text_keeps(server, isolated, tab):
    """Rule 974: where the text keeps no issue of the inbox, the empty list says so, in the words of Issues for
    the inbox, the text shown as written, and that this is no mistake; where the text keeps issues that the
    facets drop, and where the facets alone leave nothing, it keeps the words it had. Clear all filters stands
    under either and empties the field with the facets."""
    opened_inbox(tab, server, isolated)

    ff.field(tab).fill("label:zzz")

    expect(list_empty(tab)).to_have_text(f"No issue in the inbox is kept by label:zzz. {ff.NO_MISTAKE}")
    expect(tab.locator(cd("clear-filters"))).to_be_visible()
    expect(ff.note(tab)).to_have_count(0)
    expect(tab.locator(cd("list-count"))).to_have_attribute("data-n", "0")

    ff.field(tab).fill("<i>zzz</i>")

    expect(list_empty(tab)).to_have_text(f"No issue in the inbox is kept by <i>zzz</i>. {ff.NO_MISTAKE}")
    expect(list_empty(tab).locator("i")).to_have_count(0)

    ff.field(tab).fill("is:closed")

    expect(list_empty(tab)).to_have_text(f"No issue in the inbox is kept by is:closed. {ff.NO_MISTAKE}")

    tab.goto(server.url("/inbox?group=off&product=2-beacon&q=label%3Acore"))

    expect(list_empty(tab)).to_have_text(NONE_MATCHES)
    expect(chip(tab)).to_have_text("label:core")

    tab.locator(cd("clear-filters")).click()

    expect_inbox(tab, INBOX)
    expect(ff.field(tab)).to_have_value("")
    ff.expect_query(tab, {"group": ["off"]})

    tab.goto(server.url("/inbox?group=off&product=2-beacon&label=core"))

    expect(list_empty(tab)).to_have_text(NONE_MATCHES)


def test_the_inbox_opened_at_a_refused_address_shows_the_note_at_once_and_no_row(server, isolated, tab):
    """Rule 974: at an address of the inbox whose `q` the server refuses, the note stands with the first rows
    read, with no wait: the server's words, the copy with its mark, that no row shows and how to empty the
    field; the list is empty and says why, under it Clear all filters, every count is 0, that of the head of the
    list and that of each value of a facet, the chip says the text of the address, and the address keeps its `q`
    until a text is taken, also through a click on a facet, which then narrows the rows of the text that is
    taken. Escape there empties the field, since the list has no text to put back."""
    inboxed(isolated)
    tab.clock.install()
    tab.clock.pause_at(fc.seconds("2026-12-23T08:00:00+00:00"))
    found = lp.asked(tab)

    tab.goto(server.url("/inbox?group=off&q=label%3A"))

    expect(ff.words(tab)).to_have_text(ff.MISSING)
    expect(ff.echo(tab)).to_have_text("label:")
    expect(ff.mark(tab)).to_have_attribute("data-place", "7")
    expect(ff.says(tab)).to_have_text(f"No row shows: this address holds a text that is no filter. {ff.QUOTES}")
    expect(ff.back(tab)).to_have_text("Empty the field")
    expect(ff.field(tab)).to_have_value("label:")
    expect(ff.field(tab)).to_have_attribute("aria-invalid", "true")
    expect(list_empty(tab)).to_have_text(ff.NOT_SHOWN)
    expect(tab.locator(cd("clear-filters"))).to_be_visible()
    expect(chip(tab)).to_have_text("label:")
    expect(tab.locator(cd("list-count"))).to_have_attribute("data-n", "0")
    expect(tab.locator(cd("list-count"))).to_have_text("0 issues of 12")
    assert (inbox_rows(tab), ff.query(tab)) == ([], {"group": ["off"], "q": ["label:"]})
    assert tab.locator(cd("facet-value")).evaluate_all(pf.FACET_VALUES) == [["yes", 0], ["no", 0]]

    ff.typed(tab, found, "label:,")

    expect(ff.words(tab)).to_have_text(ff.refusal("label:,")[1])
    assert ff.query(tab) == {"group": ["off"], "q": ["label:"]}

    tab.locator(cd("facet", facet="inproject")).locator(cd("facet-value", value="no")).click()

    expect(tab.locator(cd("active-filter", facet="inproject"))).to_be_visible()
    expect(ff.words(tab)).to_have_text(ff.refusal("label:,")[1])
    expect(chip(tab)).to_have_text("label:")
    assert (inbox_rows(tab), ff.query(tab)) == ([], {"group": ["off"], "inproject": ["no"], "q": ["label:"]})
    assert tab.locator(cd("facet-value")).evaluate_all(pf.FACET_VALUES) == [["yes", 0], ["no", 0]]

    ff.typed(tab, found, "label:core")

    expect(ff.note(tab)).to_have_count(0)
    expect_inbox(tab, [PLAN, FIX])
    ff.expect_query(tab, {"group": ["off"], "inproject": ["no"], "q": ["label:core"]})
    assert tab.locator(cd("facet", facet="inproject")).locator(cd("facet-value")).evaluate_all(pf.FACET_VALUES) == [["yes", 1], ["no", 2]]

    tab.locator(cd("active-filter", facet="inproject")).click()

    expect_inbox(tab, ff.CORE)
    ff.expect_query(tab, {"group": ["off"], "q": ["label:core"]})

    tab.goto(server.url("/inbox?group=off&q=lable%3Abug"))
    expect(ff.words(tab)).to_have_text(ff.refusal("lable:bug")[1])
    ff.field(tab).press("Escape")

    expect(ff.field(tab)).to_have_value("")
    expect(ff.note(tab)).to_have_count(0)
    expect_inbox(tab, INBOX)
    ff.expect_query(tab, {"group": ["off"]})


def test_the_chip_of_the_text_and_clear_all_empty_the_field_of_the_inbox(server, isolated, tab):
    """Rule 974: the chip of the text says the text of the list, also while the field holds a text that is
    refused, and a click on it empties the field and takes the note away, as Clear all does with the facets; an
    answer that comes after it is dropped unseen."""
    found = opened_inbox(tab, server, isolated, held=True)
    ff.typed(tab, found, "label:core")
    expect_inbox(tab, ff.CORE)
    ff.typed(tab, found, "label:core OR")
    ff.field(tab).press("Enter")
    expect(ff.words(tab)).to_have_text(ff.NO_TERM)

    expect(chip(tab)).to_have_text("label:core")
    chip(tab).click()

    expect(ff.field(tab)).to_have_value("")
    expect(ff.note(tab)).to_have_count(0)
    expect(ff.field(tab)).not_to_have_attribute("aria-invalid", "true")
    expect_inbox(tab, INBOX)
    ff.expect_query(tab, {"group": ["off"]})

    tab.locator(cd("facet", facet="product")).locator(cd("facet-value", value="1-lantern")).click()
    ff.typed(tab, found, "label:p1")
    expect_inbox(tab, [PLAN, SORT])
    late = pf.hold(tab, ff.is_ask("label:a"))
    ff.field(tab).fill("label:a")
    pf.until(lambda: tab.evaluate("true") and late.seen == 1, what="the ask of the text held")
    tab.locator(cd("clear-all")).click()
    late.release()
    lp.settle(tab, found)

    expect(ff.field(tab)).to_have_value("")
    expect_inbox(tab, INBOX)
    ff.expect_query(tab, {"group": ["off"]})
    expect(tab.locator(cd("active-filter"))).to_have_count(0)


def test_an_ask_of_the_inbox_that_fails_marks_nothing_and_is_asked_again(server, isolated, tab):
    """Rules 973 and 974: in the inbox an ask that fails shows in the note by the times of a refusal, with the
    words of the failure and no copy, and marks nothing; the page asks the text again at its next read of the
    rows, and once the server answers the note goes and the rows and the address are those of the text."""
    found = opened_inbox(tab, server, isolated, held=True)
    down = pf.failing(tab, ff.is_ask("label:core"), status=500, error="the server failed")

    ff.typed(tab, found, "label:core")
    tab.clock.run_for(ff.STILL_MS)
    lp.steps(tab, found, 4)

    expect(ff.words(tab)).to_have_text(f"{ff.NOT_ASKED}the server failed.")
    expect(ff.echo(tab)).to_have_count(0)
    expect(ff.field(tab)).not_to_have_attribute("aria-invalid", "true")
    assert (len(down.failed) > 1, inbox_rows(tab), ff.query(tab)) == (True, INBOX, {"group": ["off"]})

    down.on = False
    lp.steps(tab, found, 4)

    expect(ff.note(tab)).to_have_count(0)
    expect_inbox(tab, ff.CORE)
    ff.expect_query(tab, {"group": ["off"], "q": ["label:core"]})


def test_the_question_mark_of_the_inbox_opens_the_panel_of_the_language(server, isolated, tab):
    """Rule 974: the question mark of the field of the inbox opens the panel of the field of Issues, inside the
    window; a click on a boxed example gives the field that text, the focus and its rows and closes the panel,
    and an ask that waits marks the box of the field and the list."""
    opened_inbox(tab, server, isolated, held=True)

    ff.help_button(tab).click()

    expect(ff.panel(tab)).to_be_visible()
    expect(ff.panel(tab)).to_have_attribute("role", "dialog")
    assert ff.panel(tab).evaluate(ff.OUTSIDE) == []

    ff.example(tab, "no:label").click()

    expect(ff.field(tab)).to_have_value("no:label")
    expect(ff.field(tab)).to_be_focused()
    expect(ff.panel(tab)).to_have_count(0)
    expect_inbox(tab, fc.named(420, 422, 423))

    held = pf.hold(tab, ff.is_ask("no:label has:twin"))
    ff.field(tab).fill("no:label has:twin")
    pf.until(lambda: tab.evaluate("true") and held.seen == 1, what="the ask of the text held")
    tab.clock.run_for(ff.ASKING_MS)

    expect(ff.box(tab)).to_have_attribute("data-state", "asking")
    expect(tab.locator("[data-f=rows]")).to_have_attribute("aria-busy", "true")

    held.release()

    expect_inbox(tab, [])
    expect(ff.box(tab)).not_to_have_attribute("data-state", "asking")
    expect(tab.locator("[data-f=rows]")).not_to_have_attribute("aria-busy", "true")


def test_the_panel_stands_at_the_right_edge_of_its_field_or_else_at_its_left_edge(server, isolated, tab):
    """Rule 974: the panel of the question mark stands with its right edge at the right edge of its field where
    it stands inside the window so, as on Issues; under the field of the inbox, which is narrower than the
    panel and stands at the left of the page, its left edge stands at the left edge of the field; and in a
    window too narrow for either it stands inside the window, with nothing of it cut."""
    at = {}

    def opened_at(where: str, width: int) -> None:
        tab.set_viewport_size({"width": width, "height": 900})
        ff.help_button(tab).click()
        expect(ff.panel(tab)).to_be_visible()
        at[where, width] = (ff.box(tab).evaluate(EDGES), ff.panel(tab).evaluate(EDGES), ff.panel(tab).evaluate(ff.OUTSIDE))
        tab.keyboard.press("Escape")
        expect(ff.panel(tab)).to_have_count(0)

    ff.opened(tab, server, isolated)
    for width in (1280, 700, 640, 480):
        opened_at("issues", width)
    tab.goto(server.url("/inbox?group=off"))
    expect(ff.field(tab)).to_be_visible()
    for width in (1280, 700, 480):
        opened_at("inbox", width)

    assert {where: out for where, (_, _, out) in at.items() if out} == {}
    for where in (("issues", 1280), ("issues", 700)):
        (_, right), (left, edge), _ = at[where]
        assert (edge, left >= 8) == (right, True), f"the panel of {where} stands at the right edge of its field"
    for where in (("inbox", 1280), ("inbox", 700)):
        (left, right), (edge, end), _ = at[where]
        assert (edge, end > right) == (left, True), f"the panel of {where} stands at the left edge of its field"
    for where, width in (("issues", 640), ("issues", 480), ("inbox", 480)):
        _, (left, right), _ = at[where, width]
        assert 8 <= left and right <= width - 8, f"the panel of {where} at {width} pixels stands inside the window"


# ==== the documents


def test_the_documents_say_where_else_a_filter_is_taken():
    """Rule 974: the page of the language names the field of the inbox beside the field of Issues in its first
    paragraph and says, where it describes the field, what a pinned view holds, what Home shows of it and what
    differs in the inbox; the reference gives the line of the dialog of Pin this view, what Home asks and what
    it shows for a refused view, and the placeholder, the keys, Enter before the answer, the place of the
    panel, the chip and the words of an empty list of the inbox; and the page on finding things names the inbox's
    field."""
    page = (ROOT / "docs" / "filters.md").read_text(encoding="utf-8")
    first = " ".join(page.split("\n\n")[1].split())
    shown = " ".join(page.split("\n### In the search field of Issues\n")[1].split("\n## ")[0].split())
    reference = " ".join((ROOT / "docs" / "reference.md").read_text(encoding="utf-8").split())
    finding = " ".join((ROOT / "docs" / "finding-things.md").read_text(encoding="utf-8").split())

    assert "the field of the inbox" in first and "The other lists of the page take none" in first
    assert [said for said in ("A pinned view of Issues holds the text", "Home asks the server", f'"{REFUSED}"', "The field of the inbox takes a filter by the same rules", "Enter leaves the field") if said not in shown] == []
    assert [
        said
        for said in (
            '"Its text: label:core no:twin"',
            "Home asks the server which issues the text of each such view keeps, once for each text",
            f'"{REFUSED}"',
            f'"{NO_FILTER}OR at 12 has no term after it"',
            f'"{MEND}"',
            f'"{INBOX_PLACEHOLDER}"',
            "Enter on a text that is taken leaves the field",
            "on a text whose answer has not come it leaves the field when the answer takes that text",
            "How to filter opens with its left edge at the left edge of the field",
            f'"No issue in the inbox is kept by label:cor. {ff.NO_MISTAKE}"',
            f'"{NONE_MATCHES}"',
            "the chip of the text says the text of the list as it is written",
        )
        if said not in reference
    ] == []
    assert "The field of the inbox takes a filter too" in finding
