"""A comment or a reply posted from the page shows in its place as soon as its write is answered, drawn from the
comments read at once after it, while every other read the view makes again and every later poll of the watch wait:
in the inbox's preview, on an issue's page and on a project's brief, for a new comment, a reply and a comment on a
passage. It is the reader's own, and the toast that says what was committed comes with it, never before. While the
write is on its way the composer says it is being sent and sends nothing more; a refusal puts the text back with its
words. An older read of the comments that answers after the one made at once takes nothing away, and the refresh of
the view that follows the write draws nothing the post drew already."""

from dataclasses import dataclass
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

WATCH = "/api/state/watch"
INBOXED = "52-a-comment-shows-late"
INBOXED_TEXT = "A comment posted from the inbox shows only after every list is read again."
NEIGHBOUR = "51-the-feed-counts-a-reply-twice"
ISSUE = "53-the-watch-reads-too-often"
ISSUE_TEXT = "The watch asks the server once every three seconds.\n\nIt could ask less while the tab is hidden."
PROJECT = "9-replies-that-show-at-once"
BRIEF = "Every write of a comment shows in its place at once.\n\nThe lists catch up after it."
FILES = sf.PRODUCTS | {
    f"issues/{NEIGHBOUR}.md": sf.issue("The feed counts a reply twice", text="A reply by the command counts twice in the feed."),
    f"issues/{INBOXED}.md": sf.issue("A comment shows late", text=INBOXED_TEXT),
    f"issues/{ISSUE}.md": sf.issue("The watch reads too often", state="todo", text=ISSUE_TEXT),
    f"projects/{PROJECT}.md": sf.project("Replies that show at once", issues=[ISSUE], text=BRIEF),
}
FIRST_WORDS = {INBOXED: "A comment posted from the inbox", ISSUE: "The watch asks the server", PROJECT: "Every write of a comment"}
BODY = "Seen at once, see https://example.test/notes for the timings."
REFUSED = "the state repository could not be read"


@dataclass(frozen=True)
class Place:
    address: str
    folder: str
    kind: str
    name: str


PLACES = {
    "the inbox's preview": Place(f"/inbox?group=off&issue={INBOXED}", "issues", "issue", INBOXED),
    "an issue's page": Place(f"/issues/{ISSUE}", "issues", "issue", ISSUE),
    "a project's brief": Place(f"/projects/{PROJECT}?tab=brief", "projects", "project", PROJECT),
}
WHAT = ("comment", "reply", "passage")
# Each toast as it is drawn, with whether a message of the page held the words then.
TOASTS = """(words) => {
  window.told = [];
  const t = document.getElementById("ck-toast");
  const drawn = () => [...document.querySelectorAll("[data-cd=thread] [data-cd=message]")].some((m) => m.textContent.includes(words));
  new MutationObserver(() => window.told.push([t.textContent, drawn()])).observe(t, { childList: true, subtree: true, characterData: true });
}"""


@pytest.fixture
def state(isolated) -> pf.State:
    return pf.State(sf.state_path(isolated), [sf.seed(isolated, FILES)])


def section(page, place: Place):
    return page.locator(cd("comments", kind=place.kind, name=place.name))


def text_body(page):
    return page.locator(cd("text-body"))


def path_of(place: Place) -> str:
    return f"/api/{place.folder}/{place.name}/comments"


def posts(page, place: Place) -> list[str]:
    sent: list[str] = []
    page.on("request", lambda request: sent.append(request.url) if request.method == "POST" and urlsplit(request.url).path == path_of(place) else None)
    return sent


def others_wait(page, place: Place) -> pf.Held:
    """From the post of an action on the thing's comments on, holds every read of the server but that of the thing's
    comments, and every read of the watch but the one each write makes itself: all that the view reads again after a
    write, and every poll after it."""
    seen = {"posts": 0, "watches": 0}

    def matches(method: str, url: str) -> bool:
        path = urlsplit(url).path
        if method == "POST" and path == path_of(place):
            seen["posts"] += 1
            return False
        if not seen["posts"] or method != "GET" or not path.startswith("/api/") or path == path_of(place):
            return False
        if path == WATCH and seen["watches"] < seen["posts"]:
            seen["watches"] += 1
            return False
        return True

    return pf.hold(page, matches, count=1_000)


def first_comments_read_after_the_post(page, place: Place) -> pf.Held:
    """Holds the first read of the thing's comments that follows the post of an action on them."""
    seen = {"post": False}

    def matches(method: str, url: str) -> bool:
        path = urlsplit(url).path
        if method == "POST" and path == path_of(place):
            seen["post"] = True
        return seen["post"] and method == "GET" and path == path_of(place)

    return pf.hold(page, matches)


def opened(page, place: Place, what: str, tid: str | None):
    """Opens the composer of what in the place, as a reader does, and answers it."""
    if what == "comment":
        return section(page, place).locator(cd("composer", key="new"))
    if what == "reply":
        page.locator(cd("thread", thread=tid or "")).locator(cd("thread-reply")).click()
        return page.locator(cd("composer", thread=tid or ""))
    page.evaluate("() => getSelection().removeAllRanges()")
    text_body(page).locator("p", has_text=FIRST_WORDS[place.name]).locator(cd("passage-comment")).click()
    return page.locator(cd("passage")).locator(cd("composer"))


def posted(page, place: Place, what: str, tid: str | None):
    """Where the post of what stands once it shows: a thread with the comments on the whole thing, the thread replied
    to, or a thread under the paragraph of the text it is on."""
    if what == "comment":
        return section(page, place).locator(cd("thread"), has_text=BODY)
    if what == "reply":
        return page.locator(cd("thread", thread=tid or "")).locator(cd("message", number="2"))
    return text_body(page).locator(cd("thread"), has_text=BODY)


def ready(page, server, place: Place, what: str) -> str | None:
    """The thread a reply goes to, written before the page opens the place, and the place drawn."""
    tid = server.new_comment(place.folder, place.name, "Does a reply by the command show at once too?") if what == "reply" else None
    page.goto(server.url(place.address))
    expect(section(page, place).locator(cd("composer", key="new")).locator(cd("cmp-text"))).to_have_value("")
    expect(text_body(page).locator("p", has_text=FIRST_WORDS[place.name]).locator(cd("passage-comment"))).to_have_count(1)
    return tid


def expect_sending(composer, text: str) -> None:
    expect(composer.locator(cd("cmp-text"))).to_have_value(text)
    expect(composer).to_have_attribute("data-state", "sending")
    expect(composer.locator(cd("cmp-submit"))).to_be_disabled()
    expect(composer.locator(cd("cmp-submit"))).to_have_text("Sending")


@pytest.mark.parametrize("what", WHAT)
@pytest.mark.parametrize("where", PLACES)
def test_a_post_shows_in_its_place_while_every_other_read_and_poll_waits(where, what, server, state, tab):
    place = PLACES[where]
    tid = ready(tab, server, place, what)
    composer = opened(tab, place, what, tid)
    composer.locator(cd("cmp-text")).fill(BODY)
    held = others_wait(tab, place)

    composer.locator(cd("cmp-text")).press("Meta+Enter")

    shown = posted(tab, place, what, tid)
    expect(shown).to_have_count(1)
    expect(shown.locator(cd("person")).last).to_have_attribute("data-name", pf.REVIEWER)
    expect(tab.locator(cd("thread-waiting"))).to_have_count(0)
    if what == "comment":
        expect(composer.locator(cd("cmp-text"))).to_have_value("")
    else:
        expect(composer).to_have_count(0)
    pf.until(lambda: tab.evaluate("true") and held.seen > 0, what="the view reading again, held")
    held.release()


@pytest.mark.parametrize("where", PLACES)
def test_the_text_leaves_its_field_only_as_the_comment_takes_its_place_and_the_toast_follows(where, server, state, tab):
    place = PLACES[where]
    ready(tab, server, place, "comment")
    composer = section(tab, place).locator(cd("composer", key="new"))
    composer.locator(cd("cmp-text")).fill(BODY)
    tab.evaluate(TOASTS, BODY)
    read = first_comments_read_after_the_post(tab, place)

    composer.locator(cd("cmp-text")).press("Meta+Enter")
    pf.until(lambda: tab.evaluate("true") and read.seen == 1 and sf.comment_tip(state.path, place.folder, place.name) is not None, what="the comments read after the write, held")
    tab.wait_for_timeout(600)

    expect_sending(composer, BODY)
    expect(section(tab, place).locator(cd("thread"))).to_have_count(0)
    assert tab.evaluate("() => window.told") == []

    read.release()

    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    expect(composer.locator(cd("cmp-text"))).to_have_value("")
    expect(composer).not_to_have_attribute("data-state", "sending")
    expect(pf.toast(tab)).to_have_text(f"the comments ref of {place.kind} {place.name}: a new comment")
    told = tab.evaluate("() => window.told")
    assert told and all(drawn for _, drawn in told), told


@pytest.mark.parametrize("what", ("comment", "reply"))
def test_while_the_write_is_on_its_way_the_composer_says_so_and_sends_once(what, server, state, tab):
    place = PLACES["an issue's page"]
    tid = ready(tab, server, place, what)
    composer = opened(tab, place, what, tid)
    field = composer.locator(cd("cmp-text"))
    field.fill(BODY)
    sent = posts(tab, place)
    held = pf.hold(tab, lambda method, url: method == "POST" and urlsplit(url).path == path_of(place))

    composer.locator(cd("cmp-submit")).click()
    pf.until(lambda: tab.evaluate("true") and held.seen == 1, what="the post on its way")

    expect_sending(composer, BODY)
    field.press("Meta+Enter")
    field.press("Control+Enter")
    composer.locator(cd("cmp-submit")).click(force=True)
    field.press(pf.END)
    tab.keyboard.type(" More.")
    expect_sending(composer, f"{BODY} More.")
    tab.wait_for_timeout(600)
    assert len(sent) == 1

    held.release()

    expect(posted(tab, place, what, tid)).to_have_count(1)
    expect(field).to_have_value(f"{BODY} More.")
    expect(composer).not_to_have_attribute("data-state", "sending")
    expect(composer.locator(cd("cmp-submit"))).to_be_enabled()
    expect(composer.locator(cd("cmp-submit"))).to_have_text("Comment" if what == "comment" else "Reply")
    assert len(sent) == 1


def test_the_inbox_draws_a_composer_being_sent_again_as_being_sent(server, state, tab):
    place = PLACES["the inbox's preview"]
    ready(tab, server, place, "comment")
    composer = section(tab, place).locator(cd("composer", key="new"))
    composer.locator(cd("cmp-text")).fill(BODY)
    held = pf.hold(tab, lambda method, url: method == "POST" and urlsplit(url).path == path_of(place))
    composer.locator(cd("cmp-text")).press("Meta+Enter")
    pf.until(lambda: tab.evaluate("true") and held.seen == 1, what="the post on its way")
    expect_sending(composer, BODY)

    tab.locator(cd("inbox-row", name=NEIGHBOUR)).click()
    expect(tab.locator(cd("preview"))).to_have_attribute("data-name", NEIGHBOUR)
    tab.locator(cd("inbox-row", name=INBOXED)).click()
    expect(tab.locator(cd("preview"))).to_have_attribute("data-name", INBOXED)

    expect_sending(composer, BODY)

    held.release()

    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    expect(composer.locator(cd("cmp-text"))).to_have_value("")
    expect(composer.locator(cd("cmp-submit"))).to_have_text("Comment")


@pytest.mark.parametrize("what", WHAT)
@pytest.mark.parametrize("where", ("the inbox's preview", "an issue's page"))
def test_a_refused_post_puts_the_text_back_with_its_words(where, what, server, state, tab):
    place = PLACES[where]
    tid = ready(tab, server, place, what)
    composer = opened(tab, place, what, tid)
    composer.locator(cd("cmp-text")).fill(BODY)
    pf.fail(tab, lambda method, url: method == "POST" and urlsplit(url).path == path_of(place), error=REFUSED)
    held = pf.hold(tab, lambda method, url: method == "POST" and urlsplit(url).path == path_of(place))

    composer.locator(cd("cmp-text")).press("Meta+Enter")
    pf.until(lambda: tab.evaluate("true") and held.seen == 1, what="the post on its way")
    expect_sending(composer, BODY)
    held.release()

    expect(composer.locator(cd("cmp-error"))).to_have_text(REFUSED)
    expect(composer.locator(cd("cmp-text"))).to_have_value(BODY)
    expect(composer).not_to_have_attribute("data-state", "sending")
    expect(composer.locator(cd("cmp-submit"))).to_be_enabled()
    expect(composer.locator(cd("cmp-submit"))).to_have_text("Reply" if what == "reply" else "Comment")
    expect(tab.locator(cd("message"), has_text=BODY)).to_have_count(0)
    assert not any(e["type"] == "message" and e["body"] == BODY for events in sf.comment_threads(state.path, place.folder, place.name).values() for e in events)


@pytest.mark.parametrize("where", ("the inbox's preview", "an issue's page"))
def test_resolve_and_open_again_show_while_every_other_read_and_poll_waits(where, server, state, tab):
    place = PLACES[where]
    tid = ready(tab, server, place, "reply")
    box = tab.locator(cd("thread", thread=tid or ""))
    expect(box).to_have_attribute("data-state", "open")
    held = others_wait(tab, place)

    box.locator(cd("thread-resolve")).click()

    expect(box).to_have_attribute("data-state", "resolved")
    expect(box.locator(cd("thread-fold"))).to_have_attribute("aria-expanded", "false")
    expect(box.locator(cd("message"))).to_have_count(0)
    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {place.name}: thread resolved")
    held.release()
    held = others_wait(tab, place)
    box.locator(cd("thread-fold")).click()

    box.locator(cd("thread-reopen")).click()

    expect(box).to_have_attribute("data-state", "open")
    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {place.name}: thread opened again")
    held.release()


def test_an_older_read_of_the_comments_that_answers_late_takes_nothing_away(server, state, tab):
    place = PLACES["the inbox's preview"]
    ready(tab, server, place, "comment")
    older = pf.late(tab, lambda method, url: method == "GET" and urlsplit(url).path == path_of(place), count=1)
    state.commit({f"issues/{NEIGHBOUR}.md": sf.issue("The feed counts a reply twice", text="A reply by the command counts twice in the feed, and so does one by the page.")})
    pf.until(lambda: tab.evaluate("true") and len(older.held) == 1, timeout=15, what="a read of the comments after the commit, answered and held")
    composer = section(tab, place).locator(cd("composer", key="new"))
    composer.locator(cd("cmp-text")).fill(BODY)
    held = others_wait(tab, place)

    composer.locator(cd("cmp-text")).press("Meta+Enter")
    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    older.deliver()
    tab.wait_for_timeout(600)

    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    held.release()
    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)


@pytest.mark.parametrize("where", PLACES)
def test_the_refresh_after_a_post_draws_nothing_it_drew_already(where, server, state, tab):
    place = PLACES[where]
    ready(tab, server, place, "comment")
    composer = section(tab, place).locator(cd("composer", key="new"))
    composer.locator(cd("cmp-text")).fill(BODY)
    held = others_wait(tab, place)
    answered: list[str] = []
    tab.on("requestfinished", lambda request: answered.append(request.url))
    composer.locator(cd("cmp-text")).press("Meta+Enter")
    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    button = text_body(tab).locator("p", has_text=FIRST_WORDS[place.name]).locator(cd("passage-comment")).element_handle()
    posted_thread = section(tab, place).locator(cd("thread"), has_text=BODY).element_handle()
    waiting = [route.request.url for route in held.routes]
    assert waiting, "the view read nothing again"

    held.release()
    pf.until(lambda: tab.evaluate("true") and all(url in answered for url in waiting), what="every read of the refresh answered")
    tab.wait_for_timeout(1000)

    assert button.evaluate("(el) => el.isConnected"), "the passage button under the reader was drawn again"
    assert posted_thread.evaluate("(el) => el.isConnected"), "the thread posted was drawn again"


ABOVE = "A paragraph written above the rest."
# The page's clock stands five minutes after the commit of the state, and moves only by window.step.
CLOCK = f"(() => {{ const base = {sf.T0 * 1000} + 5 * 60000; Date.now = () => base + (window.step || 0); }})();"


def first_comments_read_after_the_post_fails(page, place: Place) -> list[str]:
    """Answers the first read of the thing's comments that follows the post of an action on them with 503."""
    seen = {"post": False}

    def matches(method: str, url: str) -> bool:
        path = urlsplit(url).path
        if method == "POST" and path == path_of(place):
            seen["post"] = True
        return seen["post"] and method == "GET" and path == path_of(place)

    return pf.fail(page, matches, error=REFUSED)


def deaf_until_the_post(page, place: Place) -> pf.Held:
    """Holds every read of the watch made before the post of an action on the thing's comments."""
    seen = {"post": False}

    def matches(method: str, url: str) -> bool:
        path = urlsplit(url).path
        if method == "POST" and path == path_of(place):
            seen["post"] = True
        return not seen["post"] and method == "GET" and path == WATCH

    return pf.hold(page, matches, count=1_000)


def stored_with(state: pf.State, place: Place, body: str) -> int:
    return sum(e["type"] == "message" and e["body"] == body for events in sf.comment_threads(state.path, place.folder, place.name).values() for e in events)


def test_a_second_press_on_the_paragraph_of_a_passage_being_sent_keeps_it_sending_and_posts_once(server, state, tab):
    place = PLACES["an issue's page"]
    ready(tab, server, place, "passage")
    composer = opened(tab, place, "passage", None)
    field = composer.locator(cd("cmp-text"))
    field.fill(BODY)
    sent = posts(tab, place)
    held = pf.hold(tab, lambda method, url: method == "POST" and urlsplit(url).path == path_of(place))
    field.press("Meta+Enter")
    pf.until(lambda: tab.evaluate("true") and held.seen == 1, what="the post on its way")
    expect_sending(composer, BODY)

    opened(tab, place, "passage", None)

    expect_sending(composer, BODY)
    field.press("Meta+Enter")
    held.release()

    expect(posted(tab, place, "passage", None)).to_have_count(1)
    expect(composer).to_have_count(0)
    opened(tab, place, "passage", None)
    expect(field).to_have_value("")
    field.press("Meta+Enter")
    tab.wait_for_timeout(600)
    assert len(sent) == 1
    assert stored_with(state, place, BODY) == 1
    expect(posted(tab, place, "passage", None)).to_have_count(1)


@pytest.mark.parametrize("where", ("the inbox's preview", "an issue's page"))
def test_a_post_whose_first_read_fails_is_said_once_its_comment_shows(where, server, state, tab):
    place = PLACES[where]
    ready(tab, server, place, "comment")
    composer = section(tab, place).locator(cd("composer", key="new"))
    composer.locator(cd("cmp-text")).fill(BODY)
    tab.evaluate(TOASTS, BODY)
    failed = first_comments_read_after_the_post_fails(tab, place)

    composer.locator(cd("cmp-text")).press("Meta+Enter")
    pf.until(lambda: tab.evaluate("true") and len(failed) == 1, what="the first read of the comments after the post, failed")

    expect(composer.locator(cd("cmp-text"))).to_have_value("")
    expect(composer.locator(cd("cmp-submit"))).to_have_text("Comment")
    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    expect(pf.toast(tab)).to_have_text(f"the comments ref of {place.kind} {place.name}: a new comment")
    told = tab.evaluate("() => window.told")
    news = [drawn for text, drawn in told if "a new comment" in text]
    assert news == [True], told
    assert "could not read" in told[0][0], told
    assert stored_with(state, place, BODY) == 1


def test_a_failed_read_after_a_post_keeps_nothing_from_an_older_read_that_answers_after_it(server, state, tab):
    place = PLACES["the inbox's preview"]
    ready(tab, server, place, "comment")
    older = pf.late(tab, lambda method, url: method == "GET" and urlsplit(url).path == path_of(place), count=1)
    server.new_comment(place.folder, place.name, "Written by the command meanwhile.")
    pf.until(lambda: tab.evaluate("true") and len(older.held) == 1, timeout=15, what="the read of the comments after the command, answered and held")
    composer = section(tab, place).locator(cd("composer", key="new"))
    composer.locator(cd("cmp-text")).fill(BODY)
    held = others_wait(tab, place)
    failed = first_comments_read_after_the_post_fails(tab, place)
    composer.locator(cd("cmp-text")).press("Meta+Enter")
    pf.until(lambda: tab.evaluate("true") and len(failed) == 1, what="the first read of the comments after the post, failed")
    expect(composer.locator(cd("cmp-text"))).to_have_value("")

    older.deliver()

    expect(section(tab, place).locator(cd("thread"), has_text="Written by the command meanwhile.")).to_have_count(1)
    held.release()
    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)


@pytest.mark.parametrize("where", ("an issue's page", "a project's brief"))
def test_a_relative_time_that_steps_before_the_refresh_draws_nothing_again_and_reads_now(where, server, state, tab):
    place = PLACES[where]
    tab.add_init_script(CLOCK)
    ready(tab, server, place, "comment")
    history = tab.locator(cd("head")).locator(cd("fact-history")).locator(cd("time")).first
    expect(history).to_have_text("5 minutes ago")
    composer = section(tab, place).locator(cd("composer", key="new"))
    composer.locator(cd("cmp-text")).fill(BODY)
    held = others_wait(tab, place)
    answered: list[str] = []
    tab.on("requestfinished", lambda request: answered.append(request.url))
    composer.locator(cd("cmp-text")).press("Meta+Enter")
    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    button = text_body(tab).locator("p", has_text=FIRST_WORDS[place.name]).locator(cd("passage-comment")).element_handle()
    waiting = [route.request.url for route in held.routes]
    assert waiting, "the view read nothing again"
    tab.evaluate("() => { window.step = 2 * 60000; }")

    held.release()
    pf.until(lambda: tab.evaluate("true") and all(url in answered for url in waiting), what="every read of the refresh answered")
    tab.wait_for_timeout(1000)

    assert button.evaluate("(el) => el.isConnected"), "the passage button under the reader was drawn again"
    expect(history).to_have_text("7 minutes ago")


def test_a_passage_comment_read_on_a_newer_main_than_the_text_waits_in_the_section_for_the_text(server, state, tab):
    place = PLACES["an issue's page"]
    ready(tab, server, place, "passage")
    composer = opened(tab, place, "passage", None)
    composer.locator(cd("cmp-text")).fill(BODY)
    deaf = deaf_until_the_post(tab, place)
    held = others_wait(tab, place)
    state.commit({f"issues/{ISSUE}.md": sf.issue("The watch reads too often", state="todo", text=f"{ABOVE}\n\n{ISSUE_TEXT}")})
    tab.wait_for_timeout(600)

    composer.locator(cd("cmp-text")).press("Meta+Enter")

    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    expect(text_body(tab).locator(cd("thread"))).to_have_count(0)
    expect(text_body(tab)).not_to_contain_text(ABOVE)
    deaf.release()
    held.release()

    expect(text_body(tab)).to_contain_text(ABOVE)
    under = text_body(tab).locator(cd("thread"), has_text=BODY)
    expect(under).to_have_count(1)
    before = under.evaluate("(el) => el.closest('.comments-under').previousElementSibling.textContent")
    assert FIRST_WORDS[place.name] in before, before


# The page's clock stands five minutes after it was started, and moves only by window.step.
CLOCK_FROM_NOW = "(() => { const real = Date.now(); Date.now = () => real + 5 * 60000 + (window.step || 0); })();"
# The words of each toast as it is given, also of two given in one turn.
EACH_TOAST = """() => {
  window.each = [];
  const t = document.getElementById("ck-toast");
  new MutationObserver((records) => {
    for (const r of records) for (const n of r.addedNodes) if (n.nodeType === 1 && n.classList.contains("ck-toast-t")) window.each.push(n.textContent);
  }).observe(t, { childList: true });
}"""


def test_a_toast_owed_while_another_post_goes_through_is_given_too(server, state, tab):
    place = PLACES["an issue's page"]
    first, second = "Posted while the reads failed.", "Posted once they answered again."
    ready(tab, server, place, "comment")
    field = section(tab, place).locator(cd("composer", key="new")).locator(cd("cmp-text"))
    tab.evaluate(EACH_TOAST)
    held = others_wait(tab, place)
    failed = first_comments_read_after_the_post_fails(tab, place)
    field.fill(first)
    field.press("Meta+Enter")
    pf.until(lambda: tab.evaluate("true") and len(failed) == 1, what="the first read of the comments after the post, failed")
    expect(field).to_have_value("")

    field.fill(second)
    field.press("Meta+Enter")

    expect(section(tab, place).locator(cd("thread"), has_text=first)).to_have_count(1)
    expect(section(tab, place).locator(cd("thread"), has_text=second)).to_have_count(1)
    expect(field).to_have_value("")
    pf.until(lambda: tab.evaluate("true") and len([w for w in tab.evaluate("() => window.each") if "a new comment" in w]) >= 2, what="two toasts of a new comment")
    tab.wait_for_timeout(600)
    each = tab.evaluate("() => window.each")
    assert [w for w in each if "a new comment" in w] == [f"the comments ref of issue {place.name}: a new comment"] * 2, each
    assert stored_with(state, place, first) == 1
    assert stored_with(state, place, second) == 1
    held.release()


@pytest.mark.parametrize("where", ("the inbox's preview", "an issue's page"))
def test_the_times_of_messages_read_now_after_a_refresh_that_draws_nothing(where, server, state, tab):
    place = PLACES[where]
    tab.add_init_script(CLOCK_FROM_NOW)
    tid = server.new_comment(place.folder, place.name, "Does a resolve keep its time?")
    server.comment(place.folder, place.name, "resolve", thread=tid).expect_ok()
    ready(tab, server, place, "comment")
    box = tab.locator(cd("thread", thread=tid))
    box.locator(cd("thread-fold")).click()
    said = box.locator(cd("message", number="1")).locator(cd("message-link")).locator("time")
    resolved = box.locator(".th-event time")
    expect(said).to_have_text("5m ago")
    expect(resolved).to_have_text("5m ago")
    composer = section(tab, place).locator(cd("composer", key="new"))
    composer.locator(cd("cmp-text")).fill(BODY)
    held = others_wait(tab, place)
    answered: list[str] = []
    tab.on("requestfinished", lambda request: answered.append(request.url))
    composer.locator(cd("cmp-text")).press("Meta+Enter")
    expect(section(tab, place).locator(cd("thread"), has_text=BODY)).to_have_count(1)
    kept = box.element_handle()
    waiting = [route.request.url for route in held.routes]
    assert waiting, "the view read nothing again"
    tab.evaluate("() => { window.step = 2 * 60000; }")

    held.release()
    pf.until(lambda: tab.evaluate("true") and all(url in answered for url in waiting), what="every read of the refresh answered")
    tab.wait_for_timeout(1000)

    assert kept.evaluate("(el) => el.isConnected"), "the thread was drawn again"
    expect(said).to_have_text("7m ago")
    expect(resolved).to_have_text("7m ago")
