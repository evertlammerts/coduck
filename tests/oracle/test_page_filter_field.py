"""Rule 973: the search field of Issues as a filter field, over the world of the cases of the filter language. The
field says by its placeholder and by the question mark at its right end that it takes a filter; the page asks the
route at every change of the text and for an empty text not at all, and draws only the newest answer; a text that
the server takes gives the list its rows, beside the state and the facets, and the address its `q`; one that the
server refuses leaves the rows and the address as they were and shows the server's words in a note under the field,
with the place of the mistake marked in a copy of the text, once the text stood still for a second or at Enter, and
Pin this view is off meanwhile; a page opened at a refused address shows the note at once and no row; an ask that
fails takes the place of no answer, so the list keeps what it read before, and an address whose ask fails is drawn
whole, with the note of the failure; the words of an empty list say what the text keeps; and the keys, the panel
behind the question mark and what a screen reader hears. The page holds no rule of the language: every word about
a mistake is the server's. Driven through the data-cd hooks, with the page's own clock held where a test counts
its times or its reads, or needs every read that a change starts to have begun."""

import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import Page, expect

import filtercases as fc
import latencypage as lp
import pagefixtures as pf
import statefixtures as sf
from coduck import filters, issues
from pagefixtures import cd

ROOT = Path(__file__).resolve().parents[2]
ROUTE = "/api/matching/issues"
PLACEHOLDER = "Search the issues by title or name, or filter them: label:core no:twin"
LABEL = "Search the issues by words of the title or the name, or by a filter"
HOW = "How to filter"
QUOTES = "To search for a text as it is written, put it in quotes."
NO_VIEW = "The text in the field is no filter, so there is no view to pin"
SAME = "Escape does the same"
MISSING = 'a value is missing at 7, after "label:"'
NO_TERM = "OR at 12 has no term after it"
AT_THE_COLON = "is followed by a blank: a condition goes on right after its colon, and a word with a colon stands in quotes"
NOT_ASKED = "CoDuck could not ask about this text: "
TOO_LONG = f"{NOT_ASKED}it is too long for a request."
NO_NAMES = f"{NOT_ASKED}the server's answer could not be read."
NO_STAR = "No starred issue is kept by the filters. A star on a row, or s on the row under the cursor, puts it here."
NO_MATCH = "No other issue is kept by the filters."
NOT_SHOWN = "Nothing shows while the text is refused."
# What the note and the sections say at an address whose ask failed: where the page asks the text again with every
# read, and where it does not, as for a text too long for a request.
NO_ROW_UNTIL = "No row shows until CoDuck can ask about it; it asks again by itself."
NO_ROW_SINCE = "No row shows, since CoDuck cannot ask about it."
NOT_ASKED_YET = "Nothing shows until CoDuck can ask about the text."
# How the sentence of a text that keeps nothing goes on after the text.
KEEPS_NOTHING = "now. If you expected some, check how it is written: a word, a label or a name that no issue holds keeps nothing, with no warning."
OLD_WORDS = "is no mistake"
DROPPED = "the state or the filters at the left drop."
# What the page reads when it reads again after a read that it missed, the ask of the route among it.
READ_AGAIN = (ROUTE, "/api/issues", "/api/products", "/api/projects", "/api/feed")
# The route of the listing of the reviews, which every page reads again after a change of `main`.
REVIEWS = "/api/reviews"
# The route of the rows of the issues, which a list of issues and Home read once at each of their reads.
ROWS = "/api/issues"
# The times of the field, in milliseconds: from an ask without an answer to its mark, and from the last key to the
# note of a refusal and to the line of the count.
ASKING_MS, STILL_MS = 300, 1000
# The world of the cases as Issues lists it: the open issues outside the inbox, and the closed ones.
BY_TEXT = {case["text"]: case for case in fc.CASES}
OPEN = [name for name in fc.NAMES if fc.ISSUES[name]["state"] in ("proposed", "todo", "in progress", "paused")]
CLOSED = [name for name in fc.NAMES if fc.ISSUES[name]["state"] in ("complete", "cancelled")]
FOLD, PLAN, FIX = fc.named(410, 411, 412)
CORE = [FOLD, PLAN, FIX]
DRAW = fc.named(415)[0]
LATER = fc.seconds("2026-12-22T12:00:00+00:00")
# A handful of the cases of the file, among them words alone, a negation, no: and has:, a comma, quotes, an OR in
# parentheses, a project, a parent and a day.
HANDFUL = [
    "fold list",
    '"list bar"',
    "label:core,p1",
    "-label:core",
    "no:label",
    "has:twin",
    "no:twin is:open -state:inbox,proposed",
    'state:todo,"in progress"',
    "project:3 no:assignee",
    "(label:core OR label:page) is:open",
    "NOT (has:twin OR state:inbox)",
    "is:blocked",
    "created:>=2026-12-01",
    "parent:412 no:child",
]
# The framed examples of the panel, each a filter that a click adds to the field, DAY standing for the first day of
# the month now, and the names it lists, those of the server's table of an issue.
EXAMPLES = ["no:label", "has:twin", "is:open", "is:closed", "is:blocked", 'state:todo,"in progress"', "(no:label OR no:assignee) is:open", "created:>=DAY"]
SELECTED = "(el) => [el.selectionStart, el.selectionEnd]"
ADDRESS = "() => location.pathname + location.search"
# The contrast of two colours as the browser computed them, by the rule of WCAG 2.
RATIO = """([one, other]) => {
  const light = (colour) => {
    const [r, g, b] = colour.match(/[0-9.]+/g).slice(0, 3).map((v) => {
      const c = Number(v) / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const [a, b] = [light(one), light(other)].sort((x, y) => y - x);
  return (a + 0.05) / (b + 0.05);
}"""
WHITE = "rgb(255, 255, 255)"
WARN = "rgb(138, 75, 8)"
FAINT = "rgb(138, 148, 163)"
STYLE = "(el, name) => getComputedStyle(el)[name]"
# What of a panel stands out of it or out of the window, each by its hook or its tag and the start of its text.
OUTSIDE = """(panel) => {
  const box = panel.getBoundingClientRect();
  const out = box.left < 0 || box.right > innerWidth || panel.scrollWidth > panel.clientWidth ? ["the panel"] : [];
  for (const el of panel.querySelectorAll("*")) {
    const at = el.getBoundingClientRect();
    if (at.width && (at.left < box.left - 0.5 || at.right > box.right + 0.5)) out.push(`${el.dataset.cd || el.tagName}: ${el.textContent.slice(0, 40)}`);
  }
  return out;
}"""


def field(page):
    return page.locator(cd("list-search"))


def box(page):
    return page.locator(cd("filter-box"))


def note(page):
    return page.locator(cd("filter-note"))


def words(page):
    return note(page).locator(cd("filter-words"))


def echo(page):
    return note(page).locator(cd("filter-echo"))


def mark(page):
    return note(page).locator(cd("filter-at"))


def says(page):
    return note(page).locator(cd("filter-shows"))


def back(page):
    return note(page).locator(cd("filter-back"))


def how(page):
    return note(page).locator(cd("filter-how"))


def count_line(page):
    return page.locator(cd("filter-count"))


def help_button(page):
    return page.locator(cd("filter-help"))


def panel(page):
    return page.locator(cd("filter-panel"))


def example(page, text: str):
    return panel(page).locator(cd("filter-example", text=text))


def region(page):
    """What holds the rows of the list, busy while an ask waits."""
    return page.locator("[data-f=sections]")


def state_button(page, which: str):
    return pf.bar(page, "issues").locator(cd("bar-state", value=which))


def empty(page, which: str):
    return pf.section(page, which).locator(cd("empty"))


def row(page, name: str):
    return page.locator(cd("issue-row", name=name))


def shown(page) -> list[str]:
    """The names of the rows that the list shows, in the order of names."""
    return sorted(page.locator(cd("issue-row")).evaluate_all(pf.NAMES), key=issues.order)


def expect_rows(page, names) -> None:
    """Waits until the list shows exactly the rows of these names, in whatever order."""
    want = sorted(names, key=issues.order)
    last: list[str] = []

    def holds() -> bool:
        nonlocal last
        last = shown(page)
        return last == want

    try:
        pf.until(holds)
    except AssertionError:
        raise AssertionError(f"the list shows {last}, not {want}") from None


def address(page) -> str:
    """The address as it stands, a replaceState among it, which page.url learns only later."""
    return page.evaluate(ADDRESS)


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(address(page)).query)


def expect_query(page, expected: dict[str, list[str]]) -> None:
    pf.until(lambda: query(page) == expected, what=f"the address holding {expected}")


def counts(page) -> list[str | None]:
    """The counts of Open, Closed and All as the bar says them."""
    return [state_button(page, which).get_attribute("data-n") for which in ("open", "closed", "all")]


def asked_texts(page) -> list[str]:
    """Notes, from now on, the text of every ask of the route that the page sends, in the order sent."""
    sent: list[str] = []
    page.on("request", lambda request: sent.extend(parse_qs(urlsplit(request.url).query, keep_blank_values=True).get("q", [])) if urlsplit(request.url).path == ROUTE else None)
    return sent


def is_ask(text: str):
    """A matcher of pagefixtures' hold and failing for the ask of exactly this text."""
    return lambda method, url: method == "GET" and urlsplit(url).path == ROUTE and parse_qs(urlsplit(url).query, keep_blank_values=True).get("q") == [text]


def unanswered(page, matches) -> pf.Failing:
    """Fails every request whose method and address match as one sent to a server that is not there, while the
    answer's on is true, and lets them through while it is false."""
    told = pf.Failing()

    def handle(route) -> None:
        if told.on and matches(route.request.method, route.request.url):
            told.failed.append(route.request.url)
            route.abort("connectionrefused")
        else:
            route.fallback()

    page.route("**/*", handle)
    return told


def answered_without_names(page, matches, kind: str, body: str) -> pf.Failing:
    """Answers every request whose method and address match with the status 200 and a body of this kind that
    holds no names, as what stands between the page and the server may, while the answer's on is true, and lets
    them through while it is false."""
    told = pf.Failing()

    def handle(route) -> None:
        if told.on and matches(route.request.method, route.request.url):
            told.failed.append(route.request.url)
            route.fulfill(status=200, content_type=kind, body=body)
        else:
            route.fallback()

    page.route("**/*", handle)
    return told


@contextmanager
def unreadable(isolated) -> Generator[str]:
    """While it holds, the state repository cannot be read, rule 90: it is set aside, and a folder that is no git
    repository stands at its path. Answers the words with which the server refuses every read meanwhile."""
    path = sf.state_path(isolated)
    aside = isolated.state / "set-aside.git"
    path.rename(aside)
    path.mkdir()
    try:
        yield f"{path} is no git repository, so CoDuck keeps no state there: move it away, and the next change makes the state repository"
    finally:
        path.rmdir()
        aside.rename(path)


def refusal(text: str) -> tuple[int, str]:
    """The place and the words with which the server refuses a filter of issues."""
    try:
        issues.issue_filter(text)
    except filters.Invalid as invalid:
        return invalid.place, invalid.words
    raise AssertionError(f"{text} is a filter of issues")


def taken(text: str) -> bool:
    """Whether the server takes the text as a filter of issues."""
    try:
        issues.issue_filter(text)
    except filters.Invalid:
        return False
    return True


def opened(page, server, isolated, path: str = "/issues", rows=OPEN, held: bool = False) -> lp.Asked:
    """Seeds the world of the cases and opens Issues at the address; with held, the page's clock is installed and
    stopped once the page has drawn, so that its timers run only as the test moves the clock. Answers what the page
    asks of the server from then on."""
    fc.seed(isolated)
    if held:
        page.clock.install()
    found = lp.asked(page)
    page.goto(server.url(path))
    expect_rows(page, rows)
    if held:
        lp.pause(page, found)
    return found


def stopped(page) -> None:
    """Installs the page's clock before the page loads and stops it a minute from now, so that from its first
    draw the page's timers run only as the test moves the clock. The clock goes forward alone, so a day written
    here would stop no clock once that day has passed."""
    page.clock.install()
    page.clock.pause_at(time.time() + 60)


def typed(page, found: lp.Asked, text: str, holding: int = 0) -> None:
    """Gives the field the text, as one change of it, and waits until the page has the answers of what it asked."""
    field(page).fill(text)
    lp.settle(page, found, holding)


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
    """Moves the page's paused clock on until every read of a list that a change by hand starts has begun. There
    are two: the one after the change of `main`, which sends the one request that held holds, and the one after
    the listing of the reviews, which the page reads again after the change and which makes every view read once
    more, a step of the clock after its answer; listed is how many answers of the listing the page had before
    the change. Both reads wait for the request held, so a text that the field takes from here on is newer than
    every read under way."""
    stepped_until(page, found, lambda: held.seen == 1 and found.answers(REVIEWS) > listed, "the reads of the list after the change", holding=1)


def ratio(page, one: str, other: str) -> float:
    return page.evaluate(RATIO, [one, other])


# ==== what tells that the field takes a filter


def test_the_field_says_that_it_takes_a_filter(server, isolated, tab):
    """Rule 973: the placeholder keeps the words of the search and adds an example, a screen reader hears that the
    field takes words or a filter, a question mark stands at the right end of the field at all times, the field
    leaves room for it, and nothing else is drawn until a text is refused: no note and no mark on the field."""
    opened(tab, server, isolated)

    expect(field(tab)).to_have_attribute("placeholder", PLACEHOLDER)
    expect(field(tab)).to_have_attribute("aria-label", LABEL)
    expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
    expect(help_button(tab)).to_have_text("?")
    expect(help_button(tab)).to_have_attribute("title", HOW)
    expect(help_button(tab)).to_have_attribute("aria-label", HOW)
    expect(help_button(tab)).to_have_attribute("aria-expanded", "false")
    expect(note(tab)).to_have_count(0)
    expect(count_line(tab)).to_have_attribute("role", "status")
    expect(count_line(tab)).to_have_text("")
    inside, mark_box, line = field(tab).bounding_box(), help_button(tab).bounding_box(), count_line(tab).bounding_box()
    assert inside is not None and mark_box is not None and line is not None
    assert inside["x"] + inside["width"] - 34 <= mark_box["x"] and mark_box["x"] + mark_box["width"] <= inside["x"] + inside["width"]
    assert inside["y"] <= mark_box["y"] and mark_box["y"] + mark_box["height"] <= inside["y"] + inside["height"]
    assert field(tab).evaluate(STYLE, "paddingRight") == "34px"
    assert (line["width"], line["height"]) == (1, 1), "the line of the count is for a screen reader alone"

    field(tab).fill("label:core")
    expect_rows(tab, CORE)

    expect(help_button(tab)).to_be_visible()
    expect(note(tab)).to_have_count(0)


def test_the_lists_that_take_no_filter_ask_the_route_nothing(server, isolated, tab):
    """Rule 973: the Reviews list and Projects keep their search of words: they draw no question mark and no note,
    and what is typed there asks the route nothing."""
    fc.seed(isolated)
    sent = asked_texts(tab)
    found = lp.asked(tab)

    for path, placeholder in (("/reviews", "Filter by title, id, author, branch, product or project"), ("/projects", "Search the projects by title or name")):
        tab.goto(server.url(path))
        expect(field(tab)).to_have_attribute("placeholder", placeholder)
        typed(tab, found, "label:core")
        typed(tab, found, "label:")

        expect(box(tab)).to_have_count(0)
        expect(help_button(tab)).to_have_count(0)
        expect(note(tab)).to_have_count(0)

    assert sent == []


# ==== when the page asks, and what a text that is taken shows


def test_each_change_of_the_text_asks_once_as_it_stands_and_an_empty_text_asks_nothing(server, isolated, tab):
    """Rule 973: the page asks the route at every change of the text, with the text as the field holds it, and
    asks nothing for a text that is empty or of blanks alone, which keeps every row; the address holds the text
    without the blanks around it."""
    found = opened(tab, server, isolated)
    sent = asked_texts(tab)

    for text in ("f", "fo", "fold", "  fold list"):
        typed(tab, found, text)
    expect_rows(tab, [FOLD])
    expect_query(tab, {"q": ["fold list"]})
    before = list(sent)
    typed(tab, found, "   ")

    expect_rows(tab, OPEN)
    expect_query(tab, {})

    typed(tab, found, "")

    expect_rows(tab, OPEN)
    assert (before, sent) == (["f", "fo", "fold", "  fold list"], before)


def test_the_list_shows_the_rows_that_the_route_names_for_a_filter(server, isolated, tab):
    """Rules 969 and 973: for a handful of the cases of the file, the list shows the issues of the case that the
    state keeps, the address holds the text, the counts of the states are taken through the text, and nothing
    marks the field; under All the list shows every issue of the case outside the inbox."""
    opened(tab, server, isolated)

    for text in HANDFUL:
        kept = BY_TEXT[text]["issues"]
        field(tab).fill(text)

        expect_rows(tab, [name for name in kept if name in OPEN])
        expect_query(tab, {"q": [text]})
        assert counts(tab) == [str(len([name for name in kept if name in group])) for group in (OPEN, CLOSED, OPEN + CLOSED)], text
        expect(note(tab)).to_have_count(0)
        expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
        expect(pf.view_pin(tab)).to_be_enabled()

    state_button(tab, "all").click()
    for text in HANDFUL[:6]:
        field(tab).fill(text)

        expect_rows(tab, [name for name in BY_TEXT[text]["issues"] if name in OPEN + CLOSED])
        expect_query(tab, {"q": [text], "state": ["all"]})


def test_the_text_joins_the_state_and_the_facets_by_and(server, isolated, tab):
    """Rule 973: the list keeps what the text and every click keep: a facet narrows the rows of the text and its
    counts are taken through the text, and each control clears its own: the clear of a facet leaves the text, and
    an emptied field leaves the facet."""
    opened(tab, server, isolated)
    field(tab).fill("no:label")
    expect_rows(tab, fc.named(422, 423))

    pf.expect_facet(tab, "product", [("1-lantern", 1), ("2-beacon", 1)])
    pf.facet_value(tab, "product", "2-beacon").click()

    expect_rows(tab, fc.named(423))
    expect_query(tab, {"q": ["no:label"], "product": ["2-beacon"]})
    assert counts(tab) == ["1", "0", "1"]

    pf.facets(tab).locator(cd("facet-clear", facet="product")).click()

    expect_rows(tab, fc.named(422, 423))
    expect(field(tab)).to_have_value("no:label")
    expect_query(tab, {"q": ["no:label"]})

    pf.facet_value(tab, "product", "2-beacon").click()
    expect_rows(tab, fc.named(423))
    field(tab).fill("")

    expect_rows(tab, fc.named(418, 423))
    expect_query(tab, {"product": ["2-beacon"]})
    assert (pf.chosen(tab, "product"), counts(tab)) == (["2-beacon"], ["2", "2", "4"])


def test_an_address_of_words_alone_keeps_its_rows(server, isolated, tab):
    """Rule 973: a `q` of words alone keeps the rows whose name or title holds each word, in any case, as before
    the field took a filter, and the field shows the words."""
    opened(tab, server, isolated, "/issues?q=FOLD+list", [FOLD])

    expect(field(tab)).to_have_value("FOLD list")
    expect(note(tab)).to_have_count(0)
    assert address(tab) == "/issues?q=FOLD+list"

    tab.goto(server.url("/issues?q=418+pause&state=all"))

    expect_rows(tab, fc.named(418))
    expect(field(tab)).to_have_value("418 pause")


def test_the_rows_of_a_filter_follow_a_change_by_anyone(server, isolated, tab):
    """Rule 973: the names that the text keeps are read again with the rows at every change of the state
    repository, so a label that another writer gives an issue brings its row into the list of the text."""
    opened(tab, server, isolated)
    field(tab).fill("label:fresh")
    expect_rows(tab, [])

    sf.hand_commit(sf.state_path(isolated), {f"issues/{PLAN}.md": fc.issue_file(fc.ISSUES[PLAN] | {"labels": ["fresh"]})}, when=fc.seconds("2026-12-22T12:00:00+00:00"))

    expect_rows(tab, [PLAN])
    expect(field(tab)).to_have_value("label:fresh")


def test_the_names_read_with_the_rows_are_taken_only_for_the_text_of_the_list(server, isolated, tab):
    """Rule 973: the rows and the names drawn are of one text. A read of the rows that began before the field
    made another text the list's brings the names of the text that the list had then, and the view does not take
    them: the rows and the address stay those of the text of the field, from no text to a text and from one text
    to another. The page's clock is held, and the field takes its text only once every read that the change
    starts has begun, so that the names which come with the rows are those of the text that the list had before,
    and no read that began after the field took its text draws in their place."""
    found = opened(tab, server, isolated, held=True)
    path = sf.state_path(isolated)

    rows_read = pf.hold(tab, lp.is_get("/api/issues"))
    listed = found.answers(REVIEWS)
    sf.hand_commit(path, {f"issues/{PLAN}.md": fc.issue_file(fc.ISSUES[PLAN] | {"labels": ["core", "p1", "fresh"]})}, when=fc.seconds("2026-12-22T12:00:00+00:00"))
    reads_begun(tab, found, rows_read, listed)
    typed(tab, found, "label:core", holding=1)
    expect_rows(tab, CORE)
    expect_query(tab, {"q": ["label:core"]})
    rows_read.release()
    lp.settle(tab, found)

    assert (shown(tab), query(tab), field(tab).input_value()) == (CORE, {"q": ["label:core"]}, "label:core")

    names_read = pf.hold(tab, is_ask("label:core"))
    listed = found.answers(REVIEWS)
    sf.hand_commit(path, {f"issues/{FOLD}.md": fc.issue_file(fc.ISSUES[FOLD] | {"labels": ["core", "fresh"]})}, when=fc.seconds("2026-12-22T13:00:00+00:00"))
    reads_begun(tab, found, names_read, listed)
    typed(tab, found, "label:p1", holding=1)
    expect_rows(tab, fc.named(411, 414))
    expect_query(tab, {"q": ["label:p1"]})
    names_read.release()
    lp.settle(tab, found)

    assert (shown(tab), query(tab), field(tab).input_value()) == (fc.named(411, 414), {"q": ["label:p1"]}, "label:p1")


def test_words_alone_are_compared_as_the_server_folds_them(server, isolated, tab):
    """Rules 963 and 973: words alone keep the rows whose name or title holds each of them, compared as the
    server compares every value, by case folding, where the page once lowered both sides. The two differ for a
    few letters, of which the sharp s is the one of the titles here: it and `ss` find each other, in either
    case, so that such a text keeps more rows than it kept and never fewer."""
    fc.seed(isolated)
    street, grades = "430-name-the-street", "431-sort-by-grade"
    sf.hand_commit(
        sf.state_path(isolated),
        {f"issues/{street}.md": sf.issue("Name the Straße", product="1-lantern", state="todo"), f"issues/{grades}.md": sf.issue("Sort by CLASS", product="1-lantern", state="todo")},
        when=fc.seconds("2026-12-22T12:00:00+00:00"),
    )
    tab.goto(server.url("/issues"))
    expect_rows(tab, [*OPEN, street, grades])
    kept = {}

    for text in ("straße", "strasse", "STRASSE", "ß", "ss", "class", "ſtraße"):
        field(tab).fill(text)
        expect_query(tab, {"q": [text]})
        kept[text] = shown(tab)

    assert kept == {"straße": [street], "strasse": [street], "STRASSE": [street], "ß": [street, grades], "ss": [street, grades], "class": [grades], "ſtraße": [street]}


def test_the_panel_stands_inside_a_narrow_window(server, isolated, tab):
    """Rule 973: in a window too narrow for what to type and what it keeps side by side, the panel of the
    question mark stands inside the window and nothing of it stands out of it or is cut."""
    opened(tab, server, isolated)
    out = {}

    for width in (700, 560, 480, 420, 340):
        tab.set_viewport_size({"width": width, "height": 900})
        help_button(tab).click()
        expect(panel(tab)).to_be_visible()
        out[width] = panel(tab).evaluate(OUTSIDE)
        tab.keyboard.press("Escape")
        expect(panel(tab)).to_have_count(0)

    assert {width: found for width, found in out.items() if found} == {}


def test_a_status_line_says_the_count_a_second_after_the_last_key(server, isolated, tab):
    """Rule 973: a line that no eye sees says how many issues the list shows, one second after the last change of
    the text and not before, for a text that is taken and for a field that was emptied."""
    found = opened(tab, server, isolated, held=True)
    line = count_line(tab)
    said = {}

    for text, rows in (("label:core", CORE), ("has:twin", [PLAN]), ("label:zzz", []), ("", OPEN)):
        typed(tab, found, text)
        expect_rows(tab, rows)
        tab.clock.run_for(STILL_MS - 1)
        early = line.text_content()
        tab.clock.run_for(1)
        said[text] = (early, line.text_content())

    assert said == {"label:core": ("", "3 issues shown"), "has:twin": ("", "1 issue shown"), "label:zzz": ("", "No issue shown"), "": ("", "11 issues shown")}


# ==== a text that is refused


def test_a_text_on_its_way_to_a_filter_shows_no_note(server, isolated, tab):
    """Rule 973: a refusal is not shown while the text is typed: `label:` stands for 999 milliseconds and then
    becomes `label:core`, and no note stood in the page at any time; until the new text is taken, the rows and
    the address are those before, the field is not marked and Pin this view is on."""
    found = opened(tab, server, isolated, held=True)
    lp.watch_for(tab, cd("filter-note"))

    typed(tab, found, "label:")
    tab.clock.run_for(STILL_MS - 1)
    meanwhile = (shown(tab), query(tab), field(tab).get_attribute("aria-invalid"), pf.view_pin(tab).is_enabled())
    typed(tab, found, "label:core")

    expect_rows(tab, CORE)
    expect_query(tab, {"q": ["label:core"]})
    tab.clock.run_for(3 * STILL_MS)
    lp.settle(tab, found)
    assert meanwhile == (OPEN, {}, None, True)
    assert not lp.was_seen(tab)


def test_a_refusal_shows_once_the_text_stood_still_for_a_second(server, isolated, tab):
    """Rule 973: a text that the server refuses shows its note one second after the last change of the text and
    not before: the server's words as they came, the copy of the text with the place of the mistake marked, here
    an empty cell past its end, whose rows the list still shows, and how to put that text back; the field is
    marked invalid and described by the note, which is a status; the rows and the address stay those of the text
    taken last; and Pin this view is off, its title saying why."""
    found = opened(tab, server, isolated, held=True)
    typed(tab, found, "label:core")
    expect_rows(tab, CORE)

    typed(tab, found, "label:")
    tab.clock.run_for(STILL_MS - 1)
    early = (note(tab).count(), field(tab).get_attribute("aria-invalid"), pf.view_pin(tab).is_enabled())
    lp.count_draws(tab)
    tab.clock.run_for(1)

    expect(words(tab)).to_have_text(MISSING)
    expect(echo(tab)).to_have_text("label:")
    expect(mark(tab)).to_have_attribute("data-place", "7")
    expect(mark(tab)).to_have_text("")
    expect(says(tab)).to_have_text(f"The rows are still those of label:core. {QUOTES}")
    expect(back(tab)).to_have_text("Put label:core back")
    expect(back(tab)).to_have_attribute("title", SAME)
    expect(how(tab)).to_have_text(HOW)
    expect(note(tab)).to_have_attribute("role", "status")
    expect(field(tab)).to_have_attribute("aria-invalid", "true")
    expect(field(tab)).to_have_attribute("aria-describedby", note(tab).get_attribute("id") or "no id")
    expect(field(tab)).to_have_value("label:")
    expect(pf.view_pin(tab)).to_be_disabled()
    expect(pf.view_pin(tab)).to_have_attribute("title", NO_VIEW)
    assert early == (0, None, True)
    assert (shown(tab), query(tab)) == (CORE, {"q": ["label:core"]})
    assert [draw for draw in lp.draws(tab) if "DIV" in draw or "issue-row" in draw or "section" in draw] == [], "the note drew the rows again"
    above, under, rows = field(tab).bounding_box(), note(tab).bounding_box(), pf.bar(tab, "issues").bounding_box()
    assert above is not None and under is not None and rows is not None
    assert above["y"] + above["height"] <= under["y"] and under["y"] + under["height"] <= rows["y"], "the note stands between the field and the rows"


def test_enter_shows_a_refusal_at_once(server, isolated, tab):
    """Rule 973: Enter in the field shows the refusal of its text with no wait, the marked character in the copy,
    also where the answer comes after the key; with no text taken before, the note says that the rows are those
    without a text and offers to empty the field."""
    found = opened(tab, server, isolated, held=True)

    typed(tab, found, "label:core OR")
    before = note(tab).count()
    field(tab).press("Enter")

    expect(words(tab)).to_have_text(NO_TERM)
    expect(echo(tab)).to_have_text("label:core OR")
    expect(mark(tab)).to_have_attribute("data-place", "12")
    expect(mark(tab)).to_have_text("O")
    expect(says(tab)).to_have_text(f"The rows are still those without a text. {QUOTES}")
    expect(back(tab)).to_have_text("Empty the field")
    expect(back(tab)).to_have_attribute("title", SAME)
    expect(field(tab)).to_be_focused()
    assert (before, shown(tab), query(tab)) == (0, OPEN, {})

    typed(tab, found, "")
    expect(note(tab)).to_have_count(0)
    late = pf.hold(tab, is_ask("label:"))
    field(tab).fill("label:")
    pf.until(lambda: tab.evaluate("true") and late.seen == 1, what="the ask of the text held")
    field(tab).press("Enter")
    waiting = note(tab).count()
    late.release()

    expect(words(tab)).to_have_text(MISSING)
    assert waiting == 0


def test_a_note_that_shows_follows_the_text_and_goes_when_a_text_is_taken(server, isolated, tab):
    """Rule 973: while the note shows, the refusal of each further text takes the place of the one before as it
    comes, with no wait, the text shown as it was typed and never read as markup, and a text that the server takes
    takes the note away with its answer: the rows, the address and Pin this view are then the new text's, and
    nothing marks the field."""
    found = opened(tab, server, isolated, held=True)
    typed(tab, found, "label:core OR")
    field(tab).press("Enter")
    expect(words(tab)).to_have_text(NO_TERM)

    typed(tab, found, "label:core OR (")

    expect(words(tab)).to_have_text(refusal("label:core OR (")[1])
    expect(mark(tab)).to_have_attribute("data-place", "15")
    expect(mark(tab)).to_have_text("(")

    typed(tab, found, '"<i>fold')

    expect(words(tab)).to_have_text(refusal('"<i>fold')[1])
    expect(echo(tab)).to_have_text('"<i>fold')
    expect(note(tab).locator("i")).to_have_count(0)

    typed(tab, found, "(label:core OR label:page) is:open")

    expect(note(tab)).to_have_count(0)
    expect_rows(tab, BY_TEXT["(label:core OR label:page) is:open"]["issues"])
    expect_query(tab, {"q": ["(label:core OR label:page) is:open"]})
    expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
    assert field(tab).get_attribute("aria-describedby") is None
    expect(pf.view_pin(tab)).to_be_enabled()
    expect(pf.view_pin(tab)).not_to_have_attribute("title", NO_VIEW)


def test_a_word_a_colon_and_a_blank_are_refused_with_the_mark_on_the_colon(server, isolated, tab):
    """Rule 973 over rule 962: a word, a colon and then a blank, as the title `fix: the bar` and the condition
    `label: core` typed with a blank, are refused at the colon, whatever stands before it: the note holds the
    server's words of the colon, the mark of the place stands on the colon in the copy of the text, and a click
    on the copy selects the colon in the field; the rows and the address stay as they were."""
    found = opened(tab, server, isolated, held=True)

    for text in ("fix: the bar", "label: core"):
        place, said = refusal(text)
        typed(tab, found, text)
        field(tab).press("Enter")

        expect(words(tab)).to_have_text(said)
        expect(echo(tab)).to_have_text(text)
        expect(mark(tab)).to_have_attribute("data-place", str(place))
        expect(mark(tab)).to_have_text(":")
        expect(field(tab)).to_have_attribute("aria-invalid", "true")
        echo(tab).click()
        assert field(tab).evaluate(SELECTED) == [place - 1, place]
        assert (place, said) == (text.index(":") + 1, f"the colon at {place} {AT_THE_COLON}")
        assert (shown(tab), query(tab)) == (OPEN, {})


def test_the_copy_marks_the_place_and_a_click_on_it_selects_it_in_the_field(server, isolated, tab):
    """Rule 973: a click on the copy of the text selects the marked character in the field, from the place less
    one to the place, and the end of the text where the place is past it; a long text is cut to thirty characters
    before the place and twenty after it, with an ellipsis at each end that is cut; and the place counts a
    character outside the basic plane once, as the server counts it."""
    found = opened(tab, server, isolated, held=True)
    long = "alpha beta gamma delta epsilon zeta eta OR OR theta iota kappa lambda mu nu xi"
    place, said = refusal(long)

    typed(tab, found, "label:core OR")
    field(tab).press("Enter")
    expect(mark(tab)).to_have_text("O")
    echo(tab).click()
    one = (field(tab).evaluate(SELECTED), field(tab).evaluate("(el) => el === document.activeElement"))

    typed(tab, found, "label:")
    expect(mark(tab)).to_have_attribute("data-place", "7")
    echo(tab).click()
    past = field(tab).evaluate(SELECTED)

    typed(tab, found, long)
    expect(words(tab)).to_have_text(said)
    expect(echo(tab)).to_have_text(f"…{long[place - 31 : place - 1]}{long[place - 1 : place + 20]}…")
    expect(mark(tab)).to_have_text("O")
    echo(tab).click()
    cut = field(tab).evaluate(SELECTED)

    typed(tab, found, "🦆 OR")
    expect(words(tab)).to_have_text("OR at 3 has no term after it")
    expect(mark(tab)).to_have_text("O")
    echo(tab).click()
    wide = field(tab).evaluate(SELECTED)

    assert (one, past, cut, wide) == (([11, 12], True), [6, 6], [place - 1, place], [3, 4])
    assert place == 41


def test_escape_puts_the_text_of_the_list_back_and_then_empties_the_field(server, isolated, tab):
    """Rule 973: Escape in the field, while the note shows, puts the text of the list back and takes the note
    away, with the rows, their page and the address as they were; Escape again empties the field and the `q` of
    the address; and the action of the note does what Escape does and leaves the focus in the field."""
    found = opened(tab, server, isolated, held=True)
    typed(tab, found, "label:core")
    expect_rows(tab, CORE)
    typed(tab, found, "label:core OR")
    field(tab).press("Enter")
    expect(words(tab)).to_have_text(NO_TERM)

    field(tab).press("Escape")

    expect(field(tab)).to_have_value("label:core")
    expect(note(tab)).to_have_count(0)
    expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
    expect(pf.view_pin(tab)).to_be_enabled()
    assert (shown(tab), query(tab)) == (CORE, {"q": ["label:core"]})

    field(tab).press("Escape")

    expect(field(tab)).to_have_value("")
    expect_rows(tab, OPEN)
    expect_query(tab, {})

    typed(tab, found, "label:p1")
    expect_rows(tab, fc.named(411, 414))
    typed(tab, found, "label:p1 (")
    field(tab).press("Enter")
    expect(back(tab)).to_have_text("Put label:p1 back")
    back(tab).click()

    expect(field(tab)).to_have_value("label:p1")
    expect(field(tab)).to_be_focused()
    expect(note(tab)).to_have_count(0)
    assert (shown(tab), query(tab)) == (fc.named(411, 414), {"q": ["label:p1"]})

    typed(tab, found, "")
    typed(tab, found, "label:")
    field(tab).press("Enter")
    expect(back(tab)).to_have_text("Empty the field")
    back(tab).click()

    expect(field(tab)).to_have_value("")
    expect(field(tab)).to_be_focused()
    expect(note(tab)).to_have_count(0)


def test_escape_puts_the_text_of_the_list_back_before_the_note_of_a_refusal_shows(server, isolated, tab):
    """Rule 973: what Escape does hangs on no clock: on a text that the server refused, or could not be asked
    about, it puts the text of the list back also in the second before the note shows, with the rows and the
    address as they are, and no note comes after it; on a text whose answer has not come it empties the field."""
    found = opened(tab, server, isolated, held=True)
    typed(tab, found, "label:core")
    expect_rows(tab, CORE)
    lp.watch_for(tab, cd("filter-note"))

    typed(tab, found, "label:core OR")
    field(tab).press("Escape")

    expect(field(tab)).to_have_value("label:core")
    assert (shown(tab), query(tab)) == (CORE, {"q": ["label:core"]})

    pf.failing(tab, is_ask("label:core ("))
    typed(tab, found, "label:core (")
    field(tab).press("Escape")

    expect(field(tab)).to_have_value("label:core")
    tab.clock.run_for(2 * STILL_MS)
    lp.settle(tab, found)
    assert (shown(tab), query(tab), lp.was_seen(tab)) == (CORE, {"q": ["label:core"]}, False)

    waits = pf.hold(tab, is_ask("label:core OR label:p1"))
    field(tab).fill("label:core OR label:p1")
    pf.until(lambda: tab.evaluate("true") and waits.seen == 1, what="the ask of the text held")
    field(tab).press("Escape")

    expect(field(tab)).to_have_value("")
    expect_rows(tab, OPEN)
    expect_query(tab, {})


def test_an_ask_that_waits_is_marked_after_300_ms_and_the_rows_stay_usable(server, isolated, tab):
    """Rule 973: until the answer nothing changes; from 300 milliseconds without one the box of the field says
    that it asks and the region of the rows is busy, both until the answer, and the magnifier pulses, or stands
    at half strength for a reader who asked for less motion; the rows of the text taken last stay and a click on
    one opens its issue."""
    opened(tab, server, isolated, held=True)
    first = pf.hold(tab, is_ask("label:core"))

    field(tab).fill("label:core")
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the ask of the text held")
    tab.clock.run_for(ASKING_MS - 1)
    early = (box(tab).get_attribute("data-state"), region(tab).get_attribute("aria-busy"))
    tab.clock.run_for(1)

    expect(box(tab)).to_have_attribute("data-state", "asking")
    expect(region(tab)).to_have_attribute("aria-busy", "true")
    assert (early, shown(tab), query(tab), note(tab).count()) == ((None, None), OPEN, {}, 0)

    magnifier = box(tab).locator(".filter-q svg")
    pulse = [magnifier.evaluate(STYLE, name) for name in ("animationName", "animationDuration", "animationIterationCount")]
    tab.emulate_media(reduced_motion="reduce")
    still = [magnifier.evaluate(STYLE, name) for name in ("animationName", "opacity")]
    tab.emulate_media(reduced_motion="no-preference")

    assert (pulse, still) == (["ck-asking", "1.2s", "infinite"], ["none", "0.5"])

    first.release()

    expect_rows(tab, CORE)
    expect(box(tab)).not_to_have_attribute("data-state", "asking")
    expect(region(tab)).not_to_have_attribute("aria-busy", "true")

    pf.hold(tab, is_ask("label:p1"))
    field(tab).fill("label:p1")
    tab.clock.run_for(ASKING_MS)
    expect(box(tab)).to_have_attribute("data-state", "asking")
    row(tab, FOLD).locator(cd("row-title")).click()

    tab.wait_for_url(server.url(f"/issues/{FOLD}"))


def test_an_answer_that_a_later_text_overtook_is_dropped_unseen(server, isolated, tab):
    """Rule 973: only the answer of the text that the field holds is drawn. The refusal of `label:`, answered
    after the field went on to `label:core`, shows no note at any time; the names of `fold`, answered after the
    field went on to a text that is refused, never become the rows or the address; and a refusal that is
    answered later than the second after the last key shows as it comes."""
    found = opened(tab, server, isolated, held=True)
    lp.watch_for(tab, cd("filter-note"))
    first = pf.hold(tab, is_ask("label:"))

    field(tab).fill("label:")
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the ask of the first text held")
    field(tab).fill("label:core")
    expect_rows(tab, CORE)
    first.release()
    lp.settle(tab, found)
    tab.clock.run_for(2 * STILL_MS)
    lp.settle(tab, found)

    assert (lp.was_seen(tab), shown(tab), query(tab)) == (False, CORE, {"q": ["label:core"]})

    typed(tab, found, "")
    expect_rows(tab, OPEN)
    second = pf.hold(tab, is_ask("fold"))
    field(tab).fill("fold")
    pf.until(lambda: tab.evaluate("true") and second.seen == 1, what="the ask of the second text held")
    lp.count_draws(tab)
    typed(tab, found, "fold (", holding=1)
    second.release()
    lp.settle(tab, found)

    assert [draw for draw in lp.draws(tab) if "filter" not in draw] == [], "an overtaken answer drew the list"
    assert (shown(tab), query(tab), lp.was_seen(tab)) == (OPEN, {}, False)

    typed(tab, found, "")
    third = pf.hold(tab, is_ask("label:core OR"))
    field(tab).fill("label:core OR")
    pf.until(lambda: tab.evaluate("true") and third.seen == 1, what="the ask of the third text held")
    tab.clock.run_for(STILL_MS)
    waiting = note(tab).count()
    third.release()

    expect(words(tab)).to_have_text(NO_TERM)
    assert waiting == 0


def test_an_ask_that_fails_says_so_in_the_note_and_is_asked_again(server, isolated, tab):
    """Rule 973: an ask that fails shows in the note by the rule of a refusal, with the words of the failure and
    no copy of the text, and the rows stay: here the failure of a state repository that cannot be read, which the
    server answers to every read with 409, the route's among them. Such a note says nothing of the text, so it
    marks nothing and says nothing of how a filter is written: the field is described by it and is not invalid,
    it keeps its magnifier, Pin this view stays on, and the note has neither the sentence on quotes nor How to
    filter; a refusal that takes its place marks the field, turns Pin this view off and has both, and a failure
    that takes the place of a refusal takes them away again. Once the state can be read again the page asks the
    text again and draws its rows."""
    found = opened(tab, server, isolated, held=True)
    sent = asked_texts(tab)

    with unreadable(isolated) as cannot:
        typed(tab, found, "label:core")
        before = note(tab).count()
        tab.clock.run_for(STILL_MS)
        lp.settle(tab, found)

        expect(words(tab)).to_have_text(f"{NOT_ASKED}{cannot}.")
        expect(echo(tab)).to_have_count(0)
        expect(says(tab)).to_have_text("The rows are still those without a text.")
        expect(back(tab)).to_have_text("Empty the field")
        expect(how(tab)).to_have_count(0)
        expect(field(tab)).to_have_attribute("aria-describedby", note(tab).get_attribute("id") or "no id")
        expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
        expect(box(tab).locator(".filter-q svg")).to_be_visible()
        expect(box(tab).locator(".filter-bad svg")).to_be_hidden()
        expect(pf.view_pin(tab)).to_be_enabled()
        assert (before, shown(tab), query(tab), field(tab).evaluate(STYLE, "borderTopColor") != WARN) == (0, OPEN, {}, True)

        typed(tab, found, "label:")

        expect(words(tab)).to_have_text(MISSING)
        expect(says(tab)).to_have_text(f"The rows are still those without a text. {QUOTES}")
        expect(how(tab)).to_have_text(HOW)
        expect(field(tab)).to_have_attribute("aria-invalid", "true")
        expect(box(tab).locator(".filter-bad svg")).to_be_visible()
        expect(pf.view_pin(tab)).to_be_disabled()

        typed(tab, found, "label:core")

        expect(words(tab)).to_have_text(f"{NOT_ASKED}{cannot}.")
        expect(says(tab)).to_have_text("The rows are still those without a text.")
        expect(how(tab)).to_have_count(0)
        expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
        expect(box(tab).locator(".filter-bad svg")).to_be_hidden()
        expect(pf.view_pin(tab)).to_be_enabled()
        expect(pf.view_pin(tab)).not_to_have_attribute("title", NO_VIEW)

        polled = len(found.sent)
        lp.steps(tab, found, 4)

        later = found.sent[polled:]
        assert ([path for path in later if path in READ_AGAIN], sent) == ([], ["label:core", "label:", "label:core"]), "the page read again while the state could not be read"
        assert later.count(lp.WATCH) >= 3

    lp.steps(tab, found, 4)

    expect(note(tab)).to_have_count(0)
    expect_rows(tab, CORE)
    expect_query(tab, {"q": ["label:core"]})
    assert sent == ["label:core", "label:", "label:core", "label:core"]


def test_an_ask_is_asked_again_after_each_failure_that_can_pass(server, isolated, tab):
    """Rule 973: beside the failure of a state repository that cannot be read, two more can pass, and the page
    asks the text again at its next read after each: an ask that the server did not answer, as while it is away,
    and one that it answered with a failure of its own, a status of 500 or more. Each is asked again while it
    fails, and once the server answers the note goes and the rows and the address are those of the text. The
    note of such a text says whose rows the list still shows and how to put that text back, and nothing of how a
    filter is written: no sentence on quotes and no How to filter."""
    found = opened(tab, server, isolated, held=True)
    failures = [
        ("label:core", CORE, unanswered(tab, is_ask("label:core")), NOT_ASKED, "The rows are still those without a text.", "Empty the field"),
        ("label:p1", fc.named(411, 414), pf.failing(tab, is_ask("label:p1"), status=500, error="the server failed"), f"{NOT_ASKED}the server failed.", "The rows are still those of label:core.", "Put label:core back"),
    ]

    for text, kept, down, said, whose, undo in failures:
        typed(tab, found, text)
        tab.clock.run_for(STILL_MS)
        lp.steps(tab, found, 4)

        expect(words(tab)).to_contain_text(said)
        expect(echo(tab)).to_have_count(0)
        expect(says(tab)).to_have_text(whose)
        expect(back(tab)).to_have_text(undo)
        expect(how(tab)).to_have_count(0)
        assert (len(down.failed) > 1, query(tab).get("q") == [text]) == (True, False), f"{text} was not asked again while its ask failed"

        down.on = False
        lp.steps(tab, found, 4)

        expect(note(tab)).to_have_count(0)
        expect_rows(tab, kept)
        expect_query(tab, {"q": [text]})


def test_a_failure_that_the_text_causes_is_said_once_and_not_asked_again(server, isolated, tab):
    """Rules 972 and 973: a text whose request the server cannot read, since its line is longer than a server
    reads, shows in the note as an ask that failed, in words of its own, and marks nothing; the text itself is
    the cause, so the page does not ask it again and reads nothing again for it: in the seconds after, it sends
    its polls alone. A text of one character more than the language takes is the server's to refuse, at the
    place of that character, with the copy cut at its start. And an ask that the server turns down in another
    way than by failing itself is asked once: only a failure that can pass is asked again."""
    found = opened(tab, server, isolated, held=True)
    sent = asked_texts(tab)
    long, over = ":" * 22000, "x" * 1001

    typed(tab, found, long)
    tab.clock.run_for(STILL_MS)
    lp.settle(tab, found)

    expect(words(tab)).to_have_text(TOO_LONG)
    expect(echo(tab)).to_have_count(0)
    expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
    expect(pf.view_pin(tab)).to_be_enabled()
    assert (shown(tab), query(tab), sent) == (OPEN, {}, [long])

    asked = len(found.sent)
    lp.steps(tab, found, 6)
    later = found.sent[asked:]

    assert [path for path in later if path in READ_AGAIN] == [], "the page read again for a text that it cannot ask"
    assert later.count(lp.WATCH) >= 5 and sent == [long]

    typed(tab, found, over)

    expect(words(tab)).to_have_text("the character at 1001 is one too many: a filter has at most 1000")
    expect(mark(tab)).to_have_attribute("data-place", "1001")
    expect(mark(tab)).to_have_text("x")
    expect(echo(tab)).to_have_text("…" + "x" * 31)
    expect(field(tab)).to_have_attribute("aria-invalid", "true")
    expect(pf.view_pin(tab)).to_be_disabled()
    assert (shown(tab), query(tab), sent) == (OPEN, {}, [long, over])

    pf.failing(tab, is_ask("label:p1"), status=403, error="this is not allowed")
    typed(tab, found, "label:p1")

    expect(words(tab)).to_have_text(f"{NOT_ASKED}this is not allowed.")
    lp.steps(tab, found, 6)
    assert (shown(tab), query(tab), sent) == (OPEN, {}, [long, over, "label:p1"]), "a failure that cannot pass was asked again"


def test_an_answer_is_dropped_when_the_field_was_emptied_or_its_text_put_back(server, isolated, tab):
    """Rule 973: only the answer of the text that the field holds is drawn, also where no later ask overtook it:
    the names of a text that is answered after the field was emptied, by hand or by Escape, and after the text
    of the list was put back, by Escape or by the action of the note, never become the rows or the address."""
    found = opened(tab, server, isolated, held=True)

    first = pf.hold(tab, is_ask("label:p1"))
    field(tab).fill("label:p1")
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the ask of the first text held")
    field(tab).fill("")
    first.release()
    lp.settle(tab, found)

    assert (shown(tab), query(tab), field(tab).input_value()) == (OPEN, {}, "")

    second = pf.hold(tab, is_ask("label:a"))
    field(tab).fill("label:a")
    pf.until(lambda: tab.evaluate("true") and second.seen == 1, what="the ask of the second text held")
    field(tab).press("Escape")
    second.release()
    lp.settle(tab, found)

    assert (shown(tab), query(tab), field(tab).input_value()) == (OPEN, {}, "")

    typed(tab, found, "label:core")
    expect_rows(tab, CORE)
    for text, put_back in (("label:b", lambda: field(tab).press("Escape")), ("label:c", lambda: back(tab).click())):
        typed(tab, found, "label:core OR")
        field(tab).press("Enter")
        expect(words(tab)).to_have_text(NO_TERM)
        later = pf.hold(tab, is_ask(text))
        field(tab).fill(text)
        pf.until(lambda later=later: tab.evaluate("true") and later.seen == 1, what="the ask of a later text held")
        put_back()

        expect(field(tab)).to_have_value("label:core")
        expect(note(tab)).to_have_count(0)

        later.release()
        lp.settle(tab, found)

        assert (shown(tab), query(tab), field(tab).input_value(), note(tab).count()) == (CORE, {"q": ["label:core"]}, "label:core", 0), text


def test_a_refusal_is_said_only_of_the_text_that_the_field_holds(server, isolated, tab):
    """Rule 973: Enter shows the refusal of the text that the field holds then and of no later one: a text typed
    after Enter is refused in silence until it stood still for a second. And a refusal is said only of the text
    that the field holds: while a second refused text is still being asked, neither the second after the last
    key nor Enter shows the refusal of the first, which never showed."""
    found = opened(tab, server, isolated, held=True)
    typed(tab, found, "label:core")
    expect_rows(tab, CORE)
    field(tab).press("Enter")
    lp.watch_for(tab, cd("filter-note"))

    typed(tab, found, "label:")
    tab.clock.run_for(STILL_MS - 1)
    early = lp.was_seen(tab)
    tab.clock.run_for(1)

    expect(words(tab)).to_have_text(MISSING)
    assert not early, "a text typed after Enter showed its refusal at once"

    typed(tab, found, "label:core")
    expect(note(tab)).to_have_count(0)
    typed(tab, found, "label:")
    lp.watch_for(tab, cd("filter-note"))
    late = pf.hold(tab, is_ask("label:core OR"))
    field(tab).fill("label:core OR")
    pf.until(lambda: tab.evaluate("true") and late.seen == 1, what="the ask of the second refused text held")
    tab.clock.run_for(STILL_MS)
    still = lp.was_seen(tab)
    field(tab).press("Enter")
    entered = lp.was_seen(tab)
    late.release()

    expect(words(tab)).to_have_text(NO_TERM)
    assert (still, entered) == (False, False), "the refusal of a text that the field no longer holds showed"


# ==== an empty answer, and a page opened at a refused address


def test_a_text_that_leaves_the_list_empty_says_which_of_two_things_happened(server, isolated, tab):
    """Rule 973: where a text leaves both sections empty, Everything else says that the text keeps no issue here
    now, in words that are true of a label written otherwise and of a filter that rightly keeps nothing, so that
    nobody is told to check what they did not write, or how many issues it keeps that the state or the facets
    drop, the count of the other state; Starred keeps its words, no note shows, and the counts of the states are
    those through the text. A section that is empty beside one that is not, Everything else under a Starred that
    holds the one issue of the text among them, and a list that the clicks alone empty, keep their words."""
    opened(tab, server, isolated)

    field(tab).fill("label:zzz")

    expect(empty(tab, pf.REST)).to_have_text(f"No issue here is kept by label:zzz {KEEPS_NOTHING}")
    expect(empty(tab, pf.STARRED)).to_have_text(NO_STAR)
    expect(note(tab)).to_have_count(0)
    assert counts(tab) == ["0", "0", "0"]
    assert OLD_WORDS not in (tab.locator("#app").text_content() or "")

    field(tab).fill("label:core no:label is:open")

    expect(empty(tab, pf.REST)).to_have_text(f"No issue here is kept by label:core no:label is:open {KEEPS_NOTHING}")
    expect(note(tab)).to_have_count(0)
    assert OLD_WORDS not in (tab.locator("#app").text_content() or "")

    field(tab).fill("is:closed")

    expect(empty(tab, pf.REST)).to_have_text(f"is:closed keeps 2 issues here, all of which {DROPPED}")
    expect(empty(tab, pf.STARRED)).to_have_text(NO_STAR)
    assert counts(tab) == ["0", "2", "2"]

    field(tab).fill("has:twin is:closed")

    expect(empty(tab, pf.REST)).to_have_text(f"has:twin is:closed keeps 1 issue here, which {DROPPED}")

    field(tab).fill("state:inbox")

    expect(empty(tab, pf.REST)).to_have_text(f"No issue here is kept by state:inbox {KEEPS_NOTHING}")

    field(tab).fill("<i>zzz</i>")

    expect(empty(tab, pf.REST)).to_have_text(f"No issue here is kept by <i>zzz</i> {KEEPS_NOTHING}")
    expect(empty(tab, pf.REST).locator("i")).to_have_count(0)

    field(tab).fill("label:core")

    expect_rows(tab, CORE)
    expect(empty(tab, pf.STARRED)).to_have_text(NO_STAR)
    expect(empty(tab, pf.REST)).to_have_count(0)

    pf.star(server, "issues", FIX)
    field(tab).fill("412")

    pf.expect_names(pf.section(tab, pf.STARRED).locator(cd("issue-row")), [FIX], timeout=15)
    expect(empty(tab, pf.REST)).to_have_text(NO_MATCH)
    expect(empty(tab, pf.STARRED)).to_have_count(0)

    tab.goto(server.url("/issues?state=closed&product=1-lantern"))

    expect(empty(tab, pf.REST)).to_have_text(NO_MATCH)
    expect(empty(tab, pf.STARRED)).to_have_text(NO_STAR)


def test_a_page_opened_at_a_refused_address_shows_the_note_at_once_and_no_row(server, isolated, tab):
    """Rule 973: at an address whose `q` the server refuses, the note stands with the first draw, with no wait:
    the server's words, the copy with its mark, that no row shows and how to empty the field; no row is drawn,
    both sections say why, every count is 0, Pin this view is off, and the address stays as it is, also through
    a click on a state, until a text is taken, which brings its rows and its address."""
    fc.seed(isolated)
    stopped(tab)
    found = lp.asked(tab)

    tab.goto(server.url("/issues?q=label%3A&state=all"))

    expect(words(tab)).to_have_text(MISSING)
    expect(echo(tab)).to_have_text("label:")
    expect(mark(tab)).to_have_attribute("data-place", "7")
    expect(mark(tab)).to_have_text("")
    expect(says(tab)).to_have_text(f"No row shows: this address holds a text that is no filter. {QUOTES}")
    expect(back(tab)).to_have_text("Empty the field")
    expect(field(tab)).to_have_value("label:")
    expect(field(tab)).to_have_attribute("aria-invalid", "true")
    expect(empty(tab, pf.STARRED)).to_have_text(NOT_SHOWN)
    expect(empty(tab, pf.REST)).to_have_text(NOT_SHOWN)
    expect(pf.view_pin(tab)).to_be_disabled()
    expect(pf.view_pin(tab)).to_have_attribute("title", NO_VIEW)
    assert (shown(tab), counts(tab), address(tab)) == ([], ["0", "0", "0"], "/issues?q=label%3A&state=all")
    assert pf.facets(tab).locator(cd("facet-value")).evaluate_all(pf.FACET_VALUES) == [["none", 0]]

    state_button(tab, "closed").click()

    expect(state_button(tab, "closed")).to_have_attribute("aria-pressed", "true")
    expect_query(tab, {"q": ["label:"], "state": ["closed"]})
    expect(words(tab)).to_have_text(MISSING)
    assert shown(tab) == []

    typed(tab, found, "label:,")

    expect(words(tab)).to_have_text(refusal("label:,")[1])
    expect(says(tab)).to_have_text(f"No row shows: this address holds a text that is no filter. {QUOTES}")
    assert query(tab) == {"q": ["label:"], "state": ["closed"]}

    typed(tab, found, "label:c")

    expect(note(tab)).to_have_count(0)
    expect_rows(tab, fc.named(419))
    expect_query(tab, {"q": ["label:c"], "state": ["closed"]})
    expect(pf.view_pin(tab)).to_be_enabled()


def test_escape_at_a_refused_address_empties_the_field(server, isolated, tab):
    """Rule 973: at a refused address the list has no text to put back, so Escape in the field empties it, as the
    action of the note says, and the list shows its rows without a text."""
    opened(tab, server, isolated, "/issues?q=lable%3Abug", [])
    expect(words(tab)).to_have_text(refusal("lable:bug")[1])
    expect(mark(tab)).to_have_text("l")

    field(tab).press("Escape")

    expect(field(tab)).to_have_value("")
    expect(note(tab)).to_have_count(0)
    expect_rows(tab, OPEN)
    expect_query(tab, {})


# ==== an ask that fails at a read of the list


def test_a_failed_ask_at_a_refresh_keeps_the_rows_the_counts_and_the_checks(server, isolated, tab):
    """Rule 973: a failure never takes the place of an answer. Where the list holds what the server answered for
    its text at an earlier read, an ask of that text that fails at a refresh keeps it: the rows, the counts and
    a checked row stay, the address is as it was, the rows are drawn as the read found them, and the page says
    nothing, no note and no toast, while it asks again with every read. The text of the list typed anew, and
    Enter on it, show no note either, since the list holds its answer. Once the server answers, the list follows
    what changed meanwhile. The bar shows the counts of the states while no row is checked, so the test unchecks
    its row to read them."""
    found = opened(tab, server, isolated, held=True)
    typed(tab, found, "label:core")
    expect_rows(tab, CORE)
    pf.click_box(tab, FOLD)
    pf.expect_checked(tab, [FOLD], [PLAN, FIX])
    lp.watch_for(tab, f'{cd("filter-note")}, {cd("read-failed")}')
    lp.watch_toasts(tab, cd("issue-row"), "")
    down = pf.failing(tab, is_ask("label:core"), status=500, error="the server failed")

    sf.hand_commit(
        sf.state_path(isolated),
        {f"issues/{PLAN}.md": fc.issue_file(fc.ISSUES[PLAN] | {"title": "Plan the bar anew", "labels": ["p1"]}), f"issues/{DRAW}.md": fc.issue_file(fc.ISSUES[DRAW] | {"labels": ["c", "core"]})},
        when=LATER,
    )
    stepped_until(tab, found, lambda: len(down.failed) > 2, "the text asked again at the reads that follow a failure")

    expect(row(tab, PLAN).locator(cd("row-title"))).to_have_text("Plan the bar anew")
    pf.expect_checked(tab, [FOLD], [PLAN, FIX])
    expect(pf.selected(tab, "issues")).to_have_attribute("data-total", "3")
    pf.click_box(tab, FOLD)
    kept = (shown(tab), counts(tab), query(tab), note(tab).count())
    pf.click_box(tab, FOLD)

    pf.expect_checked(tab, [FOLD], [PLAN, FIX])
    assert kept == (CORE, ["3", "0", "3"], {"q": ["label:core"]}, 0)

    asks = len(down.failed)
    field(tab).fill("label:core")
    lp.settle(tab, found)
    field(tab).press("Enter")
    retyped = (len(down.failed) - asks, note(tab).count(), shown(tab))
    tab.clock.run_for(STILL_MS)
    lp.settle(tab, found)

    assert retyped == (1, 0, CORE)
    assert (lp.was_seen(tab), lp.told(tab)) == (False, [])

    down.on = False
    stepped_until(tab, found, lambda: shown(tab) == [FOLD, FIX, DRAW], "the rows of the text once its ask was answered")

    pf.expect_checked(tab, [FOLD], [FIX, DRAW])
    pf.click_box(tab, FOLD)
    assert (counts(tab), query(tab), lp.was_seen(tab), lp.told(tab)) == (["3", "0", "3"], {"q": ["label:core"]}, False, [])


def test_an_address_whose_ask_fails_is_drawn_whole_with_the_note_of_the_failure(server, isolated, tab):
    """Rule 973: Issues opened at an address whose ask fails is drawn whole, since that ask alone failed and no
    read of the list did. The field holds the text of the address, and the note stands with the first draw: the
    words of the failure, that no row shows until CoDuck can ask and that it asks again by itself, and how to
    empty the field, with no copy, no sentence on quotes and no How to filter. No row shows, every count is 0,
    both sections say why, and the address keeps its `q`. Nothing marks the field, which keeps its magnifier and
    is not invalid, and Pin this view is on, since the failure says nothing of the text. The page asks again
    with each read that the failure brings, once for a read of the rows and never more than once for a poll, and
    once the server answers the list draws the rows of the text and the note goes, without a reload."""
    fc.seed(isolated)
    down = pf.failing(tab, is_ask("label:core"), status=500, error="the server failed")
    tab.clock.install()
    found = lp.asked(tab)

    tab.goto(server.url("/issues?q=label%3Acore"))

    expect(words(tab)).to_have_text(f"{NOT_ASKED}the server failed.")
    lp.pause(tab, found)
    expect(tab.locator(cd("read-failed"))).to_have_count(0)
    expect(tab.locator(cd("page-title"))).to_have_text("Issues")
    expect(says(tab)).to_have_text(NO_ROW_UNTIL)
    expect(back(tab)).to_have_text("Empty the field")
    expect(echo(tab)).to_have_count(0)
    expect(how(tab)).to_have_count(0)
    expect(field(tab)).to_have_value("label:core")
    expect(field(tab)).to_have_attribute("aria-describedby", note(tab).get_attribute("id") or "no id")
    expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
    expect(box(tab).locator(".filter-q svg")).to_be_visible()
    expect(box(tab).locator(".filter-bad svg")).to_be_hidden()
    expect(empty(tab, pf.STARRED)).to_have_text(NOT_ASKED_YET)
    expect(empty(tab, pf.REST)).to_have_text(NOT_ASKED_YET)
    expect(pf.view_pin(tab)).to_have_text("Pin this view")
    expect(pf.view_pin(tab)).to_be_enabled()
    assert (shown(tab), counts(tab), address(tab)) == ([], ["0", "0", "0"], "/issues?q=label%3Acore")
    assert ("filter-refused" in (box(tab).get_attribute("class") or ""), field(tab).evaluate(STYLE, "borderTopColor") == WARN) == (False, False)

    asks, reads, polls = len(down.failed), found.count(ROWS), found.count(lp.WATCH)
    lp.steps(tab, found, 6)
    asks, reads, polls = len(down.failed) - asks, found.count(ROWS) - reads, found.count(lp.WATCH) - polls

    assert asks == reads and 2 <= asks <= polls, f"the text was asked {asks} times in {reads} reads of the rows and {polls} polls"
    assert (shown(tab), words(tab).text_content()) == ([], f"{NOT_ASKED}the server failed.")

    down.on = False
    stepped_until(tab, found, lambda: shown(tab) == CORE, "the rows of the text once its ask was answered")

    expect(note(tab)).to_have_count(0)
    expect(pf.view_pin(tab)).to_be_enabled()
    assert (counts(tab), address(tab), field(tab).input_value(), field(tab).get_attribute("aria-describedby")) == (["3", "0", "3"], "/issues?q=label%3Acore", "label:core", None)


def test_escape_at_an_address_whose_ask_fails_empties_the_field(server, isolated, tab):
    """Rule 973: at an address whose ask fails the list has no text to put back, so Escape in the field empties
    it, as the action of the note says, and the list shows every row, at an address without `q`. Until then a
    text typed over it that the server refuses says its own refusal, and that no row shows until CoDuck can ask
    about the text of the address, which the note then names."""
    fc.seed(isolated)
    pf.failing(tab, is_ask("label:core"), status=500, error="the server failed")
    stopped(tab)
    tab.goto(server.url("/issues?q=label%3Acore&state=all"))
    expect(words(tab)).to_have_text(f"{NOT_ASKED}the server failed.")

    field(tab).fill("label:")
    field(tab).press("Enter")

    expect(words(tab)).to_have_text(MISSING)
    expect(says(tab)).to_have_text(f"No row shows until CoDuck can ask about label:core; it asks again by itself. {QUOTES}")
    expect(back(tab)).to_have_text("Empty the field")
    expect(how(tab)).to_have_text(HOW)
    assert (shown(tab), query(tab)) == ([], {"q": ["label:core"], "state": ["all"]})

    field(tab).press("Escape")

    expect(field(tab)).to_have_value("")
    expect(note(tab)).to_have_count(0)
    expect_rows(tab, OPEN + CLOSED)
    expect_query(tab, {"state": ["all"]})


def test_the_note_of_a_text_typed_over_a_failed_address_follows_the_rows_once_the_ask_is_answered(server, isolated, tab):
    """Rule 973: the note of a text typed since says whose rows the list shows, so it is drawn again with the
    read that changes them. At an address whose ask fails, the note of a refused text typed over it says that no
    row shows until CoDuck can ask about the text of the address, and offers to empty the field; once that ask
    is answered the rows of the address come, and the note, still that of the refused text, says that the rows
    are those of the text of the address and offers to put it back, as Escape then does."""
    fc.seed(isolated)
    down = pf.failing(tab, is_ask("label:core"), status=500, error="the server failed")
    stopped(tab)
    found = lp.asked(tab)
    tab.goto(server.url("/issues?q=label%3Acore&state=all"))
    expect(words(tab)).to_have_text(f"{NOT_ASKED}the server failed.")

    field(tab).fill("label:")
    field(tab).press("Enter")

    expect(words(tab)).to_have_text(MISSING)
    expect(says(tab)).to_have_text(f"No row shows until CoDuck can ask about label:core; it asks again by itself. {QUOTES}")
    expect(back(tab)).to_have_text("Empty the field")

    down.on = False
    stepped_until(tab, found, lambda: shown(tab) == CORE, "the rows of the text of the address once its ask was answered")

    expect(words(tab)).to_have_text(MISSING)
    expect(says(tab)).to_have_text(f"The rows are still those of label:core. {QUOTES}")
    expect(back(tab)).to_have_text("Put label:core back")
    expect(field(tab)).to_have_value("label:")
    assert query(tab) == {"q": ["label:core"], "state": ["all"]}

    field(tab).press("Escape")

    expect(field(tab)).to_have_value("label:core")
    expect(note(tab)).to_have_count(0)
    assert (shown(tab), query(tab)) == (CORE, {"q": ["label:core"], "state": ["all"]})


def test_an_address_whose_ask_is_turned_down_says_that_it_asks_again_and_does(server, isolated, tab):
    """Rule 973: the note of an address whose ask failed says what the page does. An ask that the server turns
    down otherwise than by refusing the text, as with a 403, is no answer that the page keeps, so the page asks
    the text of its list again with every read, as after a failure of the server's own, and the note says that
    it asks again by itself, of the address's own text and where it names that text beside the refusal of
    another; only where the page keeps the failure as the route's answer, as for a text too long for a request,
    does the note say that CoDuck cannot ask. Once the ask is answered the rows come and the note goes."""
    fc.seed(isolated)
    down = pf.failing(tab, is_ask("label:core"), status=403, error="this is not allowed")
    tab.clock.install()
    found = lp.asked(tab)

    tab.goto(server.url("/issues?q=label%3Acore"))

    expect(words(tab)).to_have_text(f"{NOT_ASKED}this is not allowed.")
    lp.pause(tab, found)
    expect(says(tab)).to_have_text(NO_ROW_UNTIL)
    expect(empty(tab, pf.REST)).to_have_text(NOT_ASKED_YET)
    expect(pf.view_pin(tab)).to_be_enabled()

    asks, reads, polls = len(down.failed), found.count(ROWS), found.count(lp.WATCH)
    lp.steps(tab, found, 6)
    asks, reads, polls = len(down.failed) - asks, found.count(ROWS) - reads, found.count(lp.WATCH) - polls

    assert asks == reads and 2 <= asks <= polls, f"the text was asked {asks} times in {reads} reads of the rows and {polls} polls"

    field(tab).fill("label:")
    field(tab).press("Enter")

    expect(words(tab)).to_have_text(MISSING)
    expect(says(tab)).to_have_text(f"No row shows until CoDuck can ask about label:core; it asks again by itself. {QUOTES}")

    field(tab).fill("label:core")
    lp.settle(tab, found)

    expect(words(tab)).to_have_text(f"{NOT_ASKED}this is not allowed.")
    expect(says(tab)).to_have_text(NO_ROW_UNTIL)

    down.on = False
    stepped_until(tab, found, lambda: shown(tab) == CORE, "the rows of the text once its ask was answered")

    expect(note(tab)).to_have_count(0)
    assert (counts(tab), address(tab)) == (["3", "0", "3"], "/issues?q=label%3Acore")


def test_an_answer_that_holds_no_names_is_an_ask_that_failed_and_is_asked_again(server, isolated, tab):
    """Rule 973: an answer with the status 200 that holds no names, as the page of what stands between the
    browser and the server in the place of the server's JSON, is neither names nor a refusal of the text, so it
    is an ask that failed, and a read that the page missed: the page keeps no such answer. At an address the
    list is drawn whole, the note says in words of CoDuck's own that the answer could not be read and that it
    asks again by itself, and the text is asked again with every read, once for a read; once the server
    answers, the rows come. A text typed whose answer is JSON without names says the same over the rows of the
    list and is asked again too, until the server answers it."""
    fc.seed(isolated)
    down = answered_without_names(tab, is_ask("label:core"), "text/html", "<!doctype html><title>Sign in</title>")
    tab.clock.install()
    found = lp.asked(tab)

    tab.goto(server.url("/issues?q=label%3Acore"))

    expect(words(tab)).to_have_text(NO_NAMES)
    lp.pause(tab, found)
    expect(tab.locator(cd("read-failed"))).to_have_count(0)
    expect(says(tab)).to_have_text(NO_ROW_UNTIL)
    expect(back(tab)).to_have_text("Empty the field")
    expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
    expect(empty(tab, pf.REST)).to_have_text(NOT_ASKED_YET)
    assert (shown(tab), counts(tab), address(tab)) == ([], ["0", "0", "0"], "/issues?q=label%3Acore")

    asks, reads, polls = len(down.failed), found.count(ROWS), found.count(lp.WATCH)
    lp.steps(tab, found, 6)
    asks, reads, polls = len(down.failed) - asks, found.count(ROWS) - reads, found.count(lp.WATCH) - polls

    assert asks == reads and 2 <= asks <= polls, f"the text was asked {asks} times in {reads} reads of the rows and {polls} polls"

    down.on = False
    stepped_until(tab, found, lambda: shown(tab) == CORE, "the rows of the text once its ask was answered")

    expect(note(tab)).to_have_count(0)

    empty_answer = answered_without_names(tab, is_ask("label:p1"), "application/json", "{}")
    typed(tab, found, "label:p1")
    field(tab).press("Enter")

    expect(words(tab)).to_have_text(NO_NAMES)
    expect(says(tab)).to_have_text("The rows are still those of label:core.")
    assert (shown(tab), query(tab)) == (CORE, {"q": ["label:core"]})

    lp.steps(tab, found, 4)
    assert len(empty_answer.failed) > 1, "a text typed whose answer held no names was not asked again"

    empty_answer.on = False
    stepped_until(tab, found, lambda: shown(tab) == fc.named(411, 414), "the rows of the text typed once its ask was answered")

    expect(note(tab)).to_have_count(0)
    expect_query(tab, {"q": ["label:p1"]})


def test_an_address_whose_ask_failed_shows_the_refusal_once_the_server_answers_with_one(server, isolated, tab):
    """Rule 973: the failure of an ask says nothing of the text, so an address whose ask failed may hold a text
    that is no filter: once the server answers, the note says its refusal in the place of the failure, with the
    copy, the sentence on quotes and How to filter, the field is marked, both sections say that the text is
    refused, and Pin this view, which was on, is off."""
    fc.seed(isolated)
    down = pf.failing(tab, is_ask("label:"), status=500, error="the server failed")
    stopped(tab)
    found = lp.asked(tab)
    tab.goto(server.url("/issues?q=label%3A"))
    expect(words(tab)).to_have_text(f"{NOT_ASKED}the server failed.")
    expect(says(tab)).to_have_text(NO_ROW_UNTIL)
    expect(pf.view_pin(tab)).to_be_enabled()

    down.on = False
    stepped_until(tab, found, lambda: words(tab).text_content() == MISSING, "the refusal of the text once its ask was answered")

    expect(words(tab)).to_have_text(MISSING)
    expect(echo(tab)).to_have_text("label:")
    expect(says(tab)).to_have_text(f"No row shows: this address holds a text that is no filter. {QUOTES}")
    expect(how(tab)).to_have_text(HOW)
    expect(field(tab)).to_have_attribute("aria-invalid", "true")
    expect(empty(tab, pf.REST)).to_have_text(NOT_SHOWN)
    expect(pf.view_pin(tab)).to_be_disabled()
    expect(pf.view_pin(tab)).to_have_attribute("title", NO_VIEW)
    assert (shown(tab), address(tab)) == ([], "/issues?q=label%3A")


def test_an_address_whose_text_is_too_long_for_a_request_says_so_and_is_asked_once(server, isolated, tab):
    """Rules 972 and 973: an address may hold a text that the page cannot ask about, since the request of the
    ask writes a blank as three characters where the address writes one, and so is longer than a server reads.
    The page is drawn whole, the note says that the text is too long for a request and that no row shows, since
    CoDuck cannot ask about it, and the text is asked once: in the seconds after, the page sends its polls
    alone."""
    fc.seed(isolated)
    long = " ".join(["a"] * 17000)
    sent = asked_texts(tab)
    tab.clock.install()
    found = lp.asked(tab)

    tab.goto(server.url(f"/issues?{urlencode({'q': long})}"))

    expect(words(tab)).to_have_text(TOO_LONG)
    lp.pause(tab, found)
    expect(says(tab)).to_have_text(NO_ROW_SINCE)
    expect(back(tab)).to_have_text("Empty the field")
    expect(how(tab)).to_have_count(0)
    expect(field(tab)).not_to_have_attribute("aria-invalid", "true")
    expect(empty(tab, pf.REST)).to_have_text(NOT_ASKED_YET)
    assert (shown(tab), counts(tab)) == ([], ["0", "0", "0"])

    asked = len(found.sent)
    lp.steps(tab, found, 6)
    later = found.sent[asked:]

    assert [path for path in later if path in READ_AGAIN] == [], "the page read again for a text that it cannot ask"
    assert later.count(lp.WATCH) >= 5 and sent == [long]


def test_a_pinned_view_whose_ask_fails_is_unpinned_at_its_address(server, isolated, tab):
    """Rules 973 and 974: Issues at the address of a pinned view whose ask fails is drawn whole too, and Pinned
    is on there, with the title it has at every view, so that the view can be unpinned where it opened: a click
    unpins it, and the control, which then reads Pin this view, stays on and keeps the focus."""
    fc.seed(isolated)
    pf.pin_view(server, "issues", "Core", "q=label%3Acore")
    pf.failing(tab, is_ask("label:core"), status=500, error="the server failed")
    pin = pf.view_pin(tab)
    stopped(tab)
    found = lp.asked(tab)

    tab.goto(server.url("/issues?q=label%3Acore"))

    expect(words(tab)).to_have_text(f"{NOT_ASKED}the server failed.")
    expect(says(tab)).to_have_text(NO_ROW_UNTIL)
    expect(tab.locator(cd("page-count"))).to_have_text("the pinned view Core")
    expect(pin).to_have_text("Pinned")
    expect(pin).to_be_enabled()
    expect(pin).to_have_attribute("title", "Pinned as Core; a click unpins it")

    pin.click()
    stepped_until(tab, found, lambda: pin.text_content() == "Pin this view", "the view unpinned")

    expect(pin).to_be_enabled()
    expect(pin).to_be_focused()
    expect(words(tab)).to_have_text(f"{NOT_ASKED}the server failed.")
    assert pf.views_of(server) == []


# ==== the way back, the keys and the panel


def test_the_way_back_leads_to_the_list_of_the_text_taken_last(server, isolated, tab):
    """Rules 193, 197 and 973: a row opened while the text of the field is refused records the list of the text
    taken last, whose rows show; the way back leads to that address and lands on the row, with the text in the
    field and no note."""
    opened(tab, server, isolated)
    field(tab).fill("label:core")
    expect_rows(tab, CORE)
    field(tab).fill("label:core OR")
    field(tab).press("Enter")
    expect(words(tab)).to_have_text(NO_TERM)

    row(tab, PLAN).locator(cd("row-title")).click()
    tab.wait_for_url(server.url(f"/issues/{PLAN}"))
    way = tab.locator(cd("way-back"))

    expect(way.locator(cd("back"))).to_have_text("Issues (matching label:core)")
    expect(way.locator(cd("back"))).to_have_attribute("href", "/issues?q=label%3Acore")
    expect(way.locator(cd("walk"))).to_have_attribute("data-of", "3")

    way.locator(cd("back")).click()

    expect_rows(tab, CORE)
    expect(row(tab, PLAN)).to_have_attribute("aria-current", "true")
    expect(field(tab)).to_have_value("label:core")
    expect(note(tab)).to_have_count(0)
    assert address(tab) == "/issues?q=label%3Acore"


def test_the_keys_of_the_field(server, isolated, tab):
    """Rule 973: `/` puts the cursor in the field, and inside it `/` and `?` are characters and open nothing;
    Enter on a text that is taken changes nothing; Escape on a text that is not refused empties the field, by the
    page itself."""
    found = opened(tab, server, isolated)

    tab.keyboard.press("/")
    expect(field(tab)).to_be_focused()
    tab.keyboard.type("fold/list?")
    lp.settle(tab, found)

    expect(field(tab)).to_have_value("fold/list?")
    expect(pf.dialog(tab, "shortcuts")).to_have_count(0)
    expect_rows(tab, [])

    field(tab).fill("fold")
    expect_rows(tab, fc.named(410, 416))
    field(tab).press("Enter")
    lp.settle(tab, found)

    expect(field(tab)).to_have_value("fold")
    expect(field(tab)).to_be_focused()
    expect(note(tab)).to_have_count(0)

    field(tab).press("Escape")

    expect(field(tab)).to_have_value("")
    expect(field(tab)).to_be_focused()
    expect_rows(tab, OPEN)
    expect_query(tab, {})


def test_the_question_mark_opens_the_panel_of_the_language(server, isolated, tab):
    """Rule 973: the question mark opens its panel at a click or at Enter and never on hover; the panel is a
    dialog under the right end of the field that holds the lines of the language, how a quote is written inside
    quotes among them, the framed examples, each a filter that the server takes, the names of the table of an
    issue and the command that prints the whole; a
    click on an example gives the field that text, the focus and the rows and closes the panel, a second example
    is added after one blank, and Escape closes the panel, gives the question mark the focus and leaves the text
    of the field."""
    opened(tab, server, isolated)
    button = help_button(tab)
    day = tab.evaluate("() => new Date().toISOString().slice(0, 8)") + "01"
    framed = [text.replace("DAY", day) for text in EXAMPLES]

    button.hover()
    tab.wait_for_timeout(300)
    hovered = (panel(tab).count(), tab.locator(cd("ck-help")).count())
    button.click()

    expect(panel(tab)).to_be_visible()
    expect(panel(tab)).to_have_attribute("role", "dialog")
    expect(panel(tab)).to_have_attribute("aria-label", HOW)
    expect(panel(tab).locator(cd("filter-heading"))).to_have_text(HOW)
    expect(button).to_have_attribute("aria-expanded", "true")
    assert hovered == (0, 0)
    assert panel(tab).locator(cd("filter-example")).evaluate_all("(found) => found.map((el) => [el.dataset.text, el.textContent])") == [[text, text] for text in framed]
    assert [text for text in framed if not taken(text)] == []
    assert pf.texts(panel(tab).locator(cd("filter-attribute"))) == sorted(one.name for one in issues.ISSUE_ATTRIBUTES.attributes)
    expect(panel(tab).locator(cd("filter-docs"))).to_have_attribute("data-text", "coduck docs filters")
    expect(panel(tab).locator(cd("filter-docs"))).to_have_text("coduck docs filters")
    for said in (
        "Words keep the issues whose name or title holds each of them. A filter says more:",
        "carries one of the two; label:core label:p1 carries both",
        "does not carry it; NOT before a term says the same",
        'side by side is "and"; OR and parentheses as written',
        f"made on that day or after; updated:{day}..{day[:8]}21 is a range",
        'these words together; quotes also make words of what a filter would read, and inside them a quote is written \\"',
        "A condition names one of:",
        "The whole language:",
        'The filter joins the state and the filters at the left by "and". A click on a framed example adds it to the field.',
    ):
        expect(panel(tab)).to_contain_text(said)
    at, under = panel(tab).bounding_box(), box(tab).bounding_box()
    assert at is not None and under is not None
    assert under["y"] + under["height"] <= at["y"] and abs(at["x"] + at["width"] - (under["x"] + under["width"])) <= 2, "the panel stands under the right end of the field"

    example(tab, "no:label").click()

    expect(field(tab)).to_have_value("no:label")
    expect(field(tab)).to_be_focused()
    expect(panel(tab)).to_have_count(0)
    expect(button).to_have_attribute("aria-expanded", "false")
    expect_rows(tab, [name for name in BY_TEXT["no:label"]["issues"] if name in OPEN])

    button.click()
    example(tab, "is:open").click()

    expect(field(tab)).to_have_value("no:label is:open")
    expect_query(tab, {"q": ["no:label is:open"]})

    button.focus()
    tab.keyboard.press("Enter")
    expect(panel(tab)).to_be_visible()
    tab.keyboard.press("Escape")

    expect(panel(tab)).to_have_count(0)
    expect(button).to_be_focused()
    expect(field(tab)).to_have_value("no:label is:open")

    button.click()
    expect(panel(tab)).to_be_visible()
    button.click()

    expect(panel(tab)).to_have_count(0)

    button.click()
    panel(tab).locator(cd("filter-docs")).click()

    expect(pf.toast(tab)).to_contain_text("coduck docs filters")


def test_the_action_of_the_note_opens_the_panel(server, isolated, tab):
    """Rule 973: How to filter in the note opens the panel of the question mark, under the field."""
    opened(tab, server, isolated)
    field(tab).fill("label:")
    field(tab).press("Enter")
    expect(words(tab)).to_have_text(MISSING)

    how(tab).click()

    expect(panel(tab)).to_be_visible()
    expect(help_button(tab)).to_have_attribute("aria-expanded", "true")
    expect(words(tab)).to_have_text(MISSING)


def test_the_marks_of_a_refusal_rest_on_no_colour_alone_and_keep_their_contrast(server, isolated, tab):
    """Rule 973: a refusal is said by a sign, by words and by an underline, none by colour alone: the field has
    the border of the warning tone and the warning sign in the place of the magnifier; the words of the server
    are 6.8 to 1 on the page, the sentence under them at least 4.5 to 1, the underline of the marked character
    6.0 to 1 on its tint, and no text of the note is in the faint grey of the page's hints."""
    opened(tab, server, isolated, "/issues?q=label%3Acore+OR", [])
    expect(words(tab)).to_have_text(NO_TERM)

    said, sentence = words(tab).evaluate(STYLE, "color"), says(tab).evaluate(STYLE, "color")
    tint, line = mark(tab).evaluate(STYLE, "backgroundColor"), mark(tab).evaluate(STYLE, "borderBottomColor")
    colours = note(tab).locator("*").evaluate_all("(found) => found.map((el) => getComputedStyle(el).color)")

    assert (said, field(tab).evaluate(STYLE, "borderTopColor"), line) == (WARN, WARN, WARN)
    assert (mark(tab).evaluate(STYLE, "borderBottomStyle"), mark(tab).evaluate(STYLE, "borderBottomWidth")) == ("solid", "2px")
    assert 6.7 <= ratio(tab, said, WHITE) <= 6.9 and ratio(tab, sentence, WHITE) >= 4.5 and 5.9 <= ratio(tab, line, tint) <= 6.1
    assert ratio(tab, echo(tab).evaluate(STYLE, "color"), tint) >= 7
    assert FAINT not in colours and len(colours) > 5
    assert box(tab).locator(".filter-bad svg").evaluate(STYLE, "color") == WARN
    expect(box(tab).locator(".filter-bad svg")).to_be_visible()
    expect(box(tab).locator(".filter-q svg")).to_be_hidden()
    sign, inside = box(tab).locator(".filter-bad svg").bounding_box(), field(tab).bounding_box()
    assert sign is not None and inside is not None
    assert abs(sign["y"] + sign["height"] / 2 - inside["y"] - inside["height"] / 2) <= 1, "the sign stands at the middle of the field, where the magnifier stands"

    field(tab).fill("label:core")

    expect_rows(tab, CORE)
    expect(box(tab).locator(".filter-q svg")).to_be_visible()
    expect(box(tab).locator(".filter-bad svg")).to_be_hidden()
    assert field(tab).evaluate(STYLE, "borderTopColor") != WARN


# ==== the documents


def test_the_documents_say_that_the_search_field_of_issues_takes_a_filter():
    """Rule 973: the page of the language says in its first paragraph that the search field of the Issues list
    takes a filter beside the command, and, under a heading of its own in the part on the errors, what the field
    shows for a mistake and for a text that could not be asked about, that an ask that fails takes the place of
    no answer, and which letters words now find; the reference gives the placeholder, the words of the note, of
    Pin this view and of an empty list, the keys of the field, the letters, what a failed ask marks and when it
    is asked again, what the list keeps when an ask fails and what an address whose ask fails shows; and the
    page on finding things names the filter."""
    page = (ROOT / "docs" / "filters.md").read_text(encoding="utf-8")
    first = " ".join(page.split("\n\n")[1].split())
    shown = " ".join(page.split("\n### In the search field of Issues\n")[1].split("\n## ")[0].split())
    reference = " ".join((ROOT / "docs" / "reference.md").read_text(encoding="utf-8").split())
    finding = " ".join((ROOT / "docs" / "finding-things.md").read_text(encoding="utf-8").split())

    assert "`coduck issue list -q FILTER`" in first and "the search field of the Issues list" in first
    assert "(#in-the-search-field-of-issues)" in first and "The other lists of the page take none" in first
    assert [
        said
        for said in (
            "stood unchanged for one second, or at Enter",
            "`OR at 12 has no term after it`",
            "a click on the copy selects that character in the field",
            "Pin this view is off",
            "shows the note at once",
            "opens How to filter",
            '`strasse` now finds a title with "Straße"',
            "the field gets no border and no sign of a warning",
            "it has neither the sentence on quotes nor How to filter",
            "An ask that fails never takes the place of an answer",
            "as one opened at an address whose ask fails, is drawn whole all the same",
        )
        if said not in shown
    ] == []
    assert [
        said
        for said in (
            f'"{PLACEHOLDER}"',
            '"OR at 12 has no term after it"',
            '"The rows are still those of label:core."',
            '"The rows are still those without a text."',
            "Put label:core back",
            "Empty the field",
            f'"{NO_VIEW}"',
            '"No row shows: this address holds a text that is no filter."',
            f'"{NOT_SHOWN}"',
            f'"No issue here is kept by label:cor {KEEPS_NOTHING}"',
            f'"is:closed keeps 2 issues here, all of which {DROPPED}"',
            "`Esc`, put the text of the list back while it is refused, and else empty the field",
            '`strasse` finds "Straße"',
            f'"{TOO_LONG}"',
            "Escape puts the text of the list back while the text is refused or could not be asked, whether the note shows yet or not",
            "Pin this view stays on",
            "has neither the sentence on quotes nor How to filter",
            "The page asks the text again once the server can answer it, as after it was away, after it failed, and after it could not read the state repository",
            "An ask that fails never takes the place of an answer",
            "the rows, the counts and the rows checked stay",
            f'"{NO_ROW_UNTIL}"',
            f'"{NO_ROW_SINCE}"',
            f'"{NOT_ASKED_YET}"',
        )
        if said not in reference
    ] == []
    assert OLD_WORDS not in reference
    assert "On Issues the field takes a [filter](filters.md) too" in finding
