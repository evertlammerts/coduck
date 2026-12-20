"""Rules 487 to 490 in the page: how it learns of a change and how it draws a write. It asks the watch twice a second
while its tab is shown and every three seconds while it is hidden, one request at a time, and reads the review's and
the listing's versions when the signal moved and every three seconds while shown, so that another's reply or comment
shows within a second and a commit on the branch within three, and a poll that moved nothing reads nothing else. A
write says Sending until it is drawn from a read begun after its answer, keeps what is typed meanwhile, puts a refused
text back with its words and is never told back as news; a watch that has not answered for five seconds is marked in
the app bar and reads everything again once it answers; and a run of changes keeps what is typed, the caret, an open
finder and the reader's place. Driven through the data-cd hooks, with the page's own clock installed and moved where
a test counts its polls."""

import re
import time
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import latencypage as lp
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
import syncfixtures as sync
from pagefixtures import cd

ISSUE = "41-the-watch-asks-twice-a-second"
ISSUE_TITLE = "The watch asks twice a second"
OTHER = "42-the-feed-reads-on-every-poll"
INBOXED = "43-a-comment-in-the-inbox-shows-late"
FILES = sf.REVIEWED | {
    f"issues/{ISSUE}.md": sf.issue(ISSUE_TITLE, state="todo", text="The page asks the watch twice a second while its tab is shown."),
    f"issues/{OTHER}.md": sf.issue("The feed reads on every poll", state="todo", text="Every answer of the watch reads the feed again."),
    f"issues/{INBOXED}.md": sf.issue("A comment in the inbox shows late", text="The box goes empty and the comment shows seconds later."),
}
WATCH = lp.WATCH
BODY = "Seen at once, see https://example.test/notes for the timings."
MORE = " And more."
MEANWHILE = "Written by another client meanwhile."
NOTE = "The timings are in https://example.test/notes."
REFUSED = "the state repository could not be read"
# Rule 487: the watch is asked every half second while the tab is shown and every three seconds while it is hidden.
SHOWN_MS, HIDDEN_MS = 500, 3000
# Rule 487: another's write shows within a second, here with the slack a loaded machine needs; a page that asks at the
# old pace of three seconds shows a write made just after its look about three seconds later.
WITHIN = 2.0
# Rule 487: a commit on the branch moves no signal and shows by the review's own read every three seconds, here with
# the slack a loaded machine needs.
BRANCH_WITHIN = 3 + 3
# Rule 489: a watch that has not answered for five seconds is lost.
LOST_MS = 5000
LOST_TITLE = r"The page has not heard from the server since .+\. It shows what it read then, and reads everything again once the server answers\."
PLACES = ("an issue's page", "a review's page")
SELECTED = "(el) => [el.selectionStart, el.selectionEnd]"


@pytest.fixture
def quiet(isolated) -> pf.State:
    """The product of the repos of the tests, two issues and one in the inbox, in a state repository with no remote,
    so that no push, acceptance or fetch moves the watch while a test counts what the page asks."""
    return pf.State(sf.state_path(isolated), [sf.seed(isolated, FILES, remote=False)])


def issue_page(tab, server):
    """Opens the issue's page and answers the section of its comments once it is drawn."""
    tab.goto(server.url(f"/issues/{ISSUE}"))
    section = tab.locator(cd("comments", kind="issue", name=ISSUE))
    expect(section.locator(cd("composer", key="new")).locator(cd("cmp-text"))).to_have_value("")
    return section


def review_page(tab, server, repo, coduck, note) -> str:
    """Opens a review of the demo repo's branch and its page in Direct mode; answers its name once it is drawn."""
    name = rp.opened(coduck, repo.worktree, note)
    tab.goto(rp.address(server, name))
    expect(rp.head(tab)).to_have_attribute("data-name", name)
    expect(tab.locator("[data-cd=commit-list] [data-cd=commit]")).to_have_count(1)
    rp.direct(tab)
    return name


def opened(where: str, tab, server, repo, coduck, note) -> list[str]:
    """Opens the place and answers the paths of the versions it reads beside the watch: the listing's, and on a review
    the review's."""
    if where == "an issue's page":
        issue_page(tab, server)
        return [lp.LISTING]
    name = review_page(tab, server, repo, coduck, note)
    return [lp.LISTING, f"{server.at(name)}/version"]


# ==== rule 487: one poll, twice a second


@pytest.mark.parametrize("where", PLACES)
def test_the_page_polls_the_watch_twice_a_second_while_shown_and_every_three_seconds_while_hidden(where, repo, coduck, note, quiet, server, tab):
    tab.add_init_script(lp.VISIBILITY)
    tab.clock.install()
    asked = lp.asked(tab)
    versions = opened(where, tab, server, repo, coduck, note)
    lp.pause(tab, asked)
    lp.steps(tab, asked, 2)

    first = asked.count(WATCH)
    lp.steps(tab, asked, 12, SHOWN_MS)
    shown = asked.count(WATCH) - first

    held = pf.hold(tab, lp.is_get(WATCH))
    lp.steps(tab, asked, 2, SHOWN_MS, holding=1)
    waited = held.seen
    lp.steps(tab, asked, 6, SHOWN_MS, holding=1)
    one_at_a_time = held.seen
    held.release()
    lp.settle(tab, asked)

    lp.hide(tab)
    lp.settle(tab, asked)
    first, read = asked.count(WATCH), sum(asked.count(path) for path in versions)
    lp.steps(tab, asked, 3 * HIDDEN_MS // SHOWN_MS, SHOWN_MS)
    hidden = asked.count(WATCH) - first
    read_hidden = sum(asked.count(path) for path in versions) - read

    assert 11 <= shown <= 13, f"{shown} reads of the watch in six seconds of a shown tab"
    assert (waited, one_at_a_time) == (1, 1), "the page asked the watch again while an answer was still on its way"
    assert 2 <= hidden <= 3, f"{hidden} reads of the watch in nine seconds of a hidden tab"
    assert read_hidden == 0, "a hidden tab read its versions while the watch moved nothing"


def comment_thread(section, body: str):
    return section.locator(cd("thread"), has_text=body)


def test_another_processs_reply_shows_on_an_open_review_within_a_second(repo, coduck, note, quiet, server, tab):
    name = review_page(tab, server, repo, coduck, note)
    reply = rp.conversation(tab).locator(cd("message"), has_text=MEANWHILE)
    # Just after the review's own read of its version, which at the old pace comes again three seconds later.
    lp.next_answer(tab, f"{server.at(name)}/version")

    server.act_ok(name, "direct", "reply", thread="conversation", body=MEANWHILE)
    written = time.monotonic()

    took = lp.seconds_until(tab, lambda: reply.count() == 1, written, what="the reply drawn")
    assert took < WITHIN, f"the reply showed {took:.2f} seconds after it was written"


def test_another_processs_comment_shows_on_an_issue_within_a_second(quiet, server, tab):
    section = issue_page(tab, server)
    shown = comment_thread(section, MEANWHILE)
    lp.next_answer(tab, WATCH)

    server.new_comment("issues", ISSUE, MEANWHILE)
    written = time.monotonic()

    took = lp.seconds_until(tab, lambda: shown.count() == 1, written, what="the comment drawn")
    assert took < WITHIN, f"the comment showed {took:.2f} seconds after it was written"


def test_a_commit_on_the_branch_shows_within_three_seconds(repo, coduck, note, quiet, start_server, tab):
    # Its turns come only when something asks for one, so that no turn records the head and moves the signal: the
    # commit shows by the review's own read alone.
    server = start_server(argv=sync.ASKED.argv())
    name = review_page(tab, server, repo, coduck, note)
    lp.next_answer(tab, f"{server.at(name)}/version")

    commit = g.commit_files(repo.worktree, {"later.txt": "A file the branch gains after the review opened.\n"}, "Add a later file")
    written = time.monotonic()

    drawn = tab.locator(cd("commit-list")).locator(cd("commit", sha=commit))
    took = lp.seconds_until(tab, lambda: drawn.count() == 1, written, timeout=20, what="the commit drawn")
    assert took < BRANCH_WITHIN, f"the commit showed {took:.2f} seconds after it was made"


@pytest.mark.parametrize("where", PLACES)
def test_a_poll_that_moved_nothing_reads_nothing_else(where, repo, coduck, note, quiet, server, tab):
    tab.clock.install()
    asked = lp.asked(tab)
    versions = opened(where, tab, server, repo, coduck, note)
    lp.pause(tab, asked)
    lp.steps(tab, asked, 4)
    lp.count_draws(tab)
    start, answers = len(asked.sent), asked.answers(WATCH)

    for _ in range(100):
        if asked.answers(WATCH) - answers >= 12:
            break
        lp.step(tab, asked, SHOWN_MS)
    others = [path for path in asked.sent[start:] if path != WATCH]

    assert asked.answers(WATCH) - answers >= 12
    assert set(others) <= set(versions), others
    assert all(others.count(path) <= 3 for path in versions), f"over twelve answers of the watch that moved nothing the page read {others}"
    assert lp.draws(tab) == [], "a poll that moved nothing drew"


# ==== rule 488: a write is drawn at once after its answer, and never told back as news

WRITES = ("a reply", "a comment", "a star", "a note")


def later_read(tab, path: str) -> pf.Late:
    """The next read of the path, answered by the server at once and held from the page until it is delivered."""
    return pf.late(tab, lp.is_get(path), count=1)


def answered_and_held(tab, older: pf.Late) -> None:
    rp.pumped(tab, lambda: len(older.held) == 1, timeout=15, what="the read after the other client's write, answered and held")


def watched_on(tab, asked: lp.Asked, answers: int) -> None:
    """Waits until the watch answered the page that many times more."""
    count = asked.answers(WATCH)
    rp.pumped(tab, lambda: asked.answers(WATCH) >= count + answers, timeout=20, what=f"{answers} more answers of the watch")


@pytest.mark.parametrize("what", WRITES)
def test_a_write_is_drawn_by_a_read_begun_after_its_answer(what, repo, coduck, note, quiet, server, tab):
    asked = lp.asked(tab)
    if what in ("a reply", "a note"):
        name = review_page(tab, server, repo, coduck, note)
        older = later_read(tab, f"{server.at(name)}/version")
        server.act_ok(name, "direct", "reply", thread="conversation", body=MEANWHILE)
        answered_and_held(tab, older)
        if what == "a reply":
            field = tab.locator('textarea[data-key="conv"]')
            field.fill(BODY)
            tab.locator('.composer[data-key="conv"]').locator(cd("composer-submit")).click()
            result = rp.conversation(tab).locator(cd("message"), has_text=BODY)
        else:
            tab.locator(cd("note-add")).click()
            tab.locator(cd("note-text")).fill(NOTE)
            tab.locator(cd("note-save")).click()
            result = tab.locator(cd("note"), has_text=NOTE)
        others = rp.conversation(tab).locator(cd("message"), has_text=MEANWHILE)
    elif what == "a comment":
        section = issue_page(tab, server)
        older = later_read(tab, f"/api/issues/{ISSUE}/comments")
        server.new_comment("issues", ISSUE, MEANWHILE)
        answered_and_held(tab, older)
        field = section.locator(cd("composer", key="new")).locator(cd("cmp-text"))
        field.fill(BODY)
        field.press("Meta+Enter")
        result, others = comment_thread(section, BODY), comment_thread(section, MEANWHILE)
    else:
        issue_page(tab, server)
        star = tab.locator(cd("head")).locator(cd("star", kind="issue", name=ISSUE))
        expect(star).to_have_attribute("aria-pressed", "false")
        older = later_read(tab, "/api/pins/stars")
        pf.star(server, "issues", OTHER)
        answered_and_held(tab, older)
        star.click()
        result, others = tab.locator(cd("head")).locator(f'{cd("star", kind="issue", name=ISSUE)}[aria-pressed="true"]'), None

    expect(result).to_have_count(1)
    if what in ("a reply", "a comment"):
        expect(field).to_have_value("")
    older.deliver()
    watched_on(tab, asked, 3)
    tab.wait_for_timeout(600)

    expect(result).to_have_count(1)
    if others is not None:
        expect(others).to_have_count(1)
    if what == "a star":
        assert {ISSUE, OTHER} <= set(pf.stars_of(server)["issues"])


def test_the_writers_own_comment_is_never_marked_new_or_told_twice(isolated, server, tab):
    # A remote, so that the push of the comment and its acceptance move the signal once more after the write.
    sf.seed(isolated, FILES)
    asked = lp.asked(tab)
    tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
    preview = tab.locator(cd("preview"))
    section = preview.locator(cd("comments", kind="issue", name=INBOXED))
    field = section.locator(cd("composer", key="new")).locator(cd("cmp-text"))
    expect(field).to_have_value("")
    row = tab.locator(cd("inbox-row", name=INBOXED))
    expect(row).to_be_visible()
    lp.watch_toasts(tab, f'{cd("preview")} {cd("thread")}', BODY)

    field.fill(BODY)
    field.press("Meta+Enter")

    posted = comment_thread(section, BODY)
    expect(posted).to_have_count(1)
    kept = posted.element_handle()
    watched_on(tab, asked, 4)
    server.settled()
    watched_on(tab, asked, 2)
    tab.wait_for_timeout(600)

    assert kept.evaluate("(el) => el.isConnected"), "the comment posted was drawn again"
    expect(posted).to_have_count(1)
    expect(field).to_have_value("")
    expect(preview.locator(cd("thread-waiting"))).to_have_count(0)
    expect(preview.locator(cd("message-new"))).to_have_count(0)
    expect(row.locator(cd("threads-mark"))).to_have_attribute("data-n", "1")
    expect(row.locator(cd("waiting-mark"))).to_have_count(0)
    news = [(words, drawn) for words, drawn in lp.told(tab) if "a new comment" in words]
    assert news == [(f"the comments ref of issue {INBOXED}: a new comment", True)], lp.told(tab)


# The boxes a write is sent from, rule 488: a reply in the conversation of a review, and the editor of a note.
BOXES = ("a reply", "a note")


def box_of(what: str, tab, server, repo, coduck, note):
    """Opens the review and the box, and answers the review's name, the box, its field, its button, the button's
    words, the route the write is sent to, and what the write draws."""
    name = review_page(tab, server, repo, coduck, note)
    if what == "a reply":
        box = tab.locator('[data-cd=composer][data-key="conv"]')
        return name, box, box.locator("textarea"), box.locator(cd("composer-submit")), "Comment", f"{server.at(name)}/actions", rp.conversation(tab).locator(cd("message"), has_text=BODY)
    tab.locator(cd("note-add")).click()
    box = tab.locator(cd("note-editor"))
    return name, box, box.locator(cd("note-text")), box.locator(cd("note-save")), "Save note", f"{server.at(name)}/notes", tab.locator(cd("note"), has_text=NOTE)


def expect_sending(box, field, button, text: str) -> None:
    expect(field).to_have_value(text)
    expect(field).to_be_editable()
    expect(box).to_have_attribute("data-state", "sending")
    expect(button).to_be_disabled()
    expect(button).to_have_text("Sending")


def first_read_after(tab, method: str, path: str, read: str) -> pf.Held:
    """Holds the first read of the path read that follows a request of the method to path."""
    seen = {"sent": False}

    def matches(asked: str, url: str) -> bool:
        if asked == method and urlsplit(url).path == path:
            seen["sent"] = True
        return seen["sent"] and asked == "GET" and urlsplit(url).path == read

    return pf.hold(tab, matches)


@pytest.mark.parametrize("what", BOXES)
def test_a_box_keeps_its_text_and_says_sending_until_the_draw(what, repo, coduck, note, quiet, server, tab, isolated):
    name, box, field, button, words, route, result = box_of(what, tab, server, repo, coduck, note)
    text = BODY if what == "a reply" else NOTE
    field.fill(text)
    lp.watch_toasts(tab, f'{cd("note")}, {cd("message")}', text)
    read = first_read_after(tab, "POST", route, server.at(name))
    post = rp.held(tab, "POST", route)

    button.click()
    rp.pumped(tab, lambda: post.seen == 1, what="the write on its way")

    expect_sending(box, field, button, text)
    if what == "a reply":
        field.press(pf.END)
        tab.keyboard.type(MORE)
        text += MORE
        expect_sending(box, field, button, text)
        rp.tab_button(tab, "files").click()
        rp.tab_button(tab, "overview").click()
        expect_sending(box, field, button, text)
    post.release()
    rp.pumped(tab, lambda: read.seen == 1, what="the read after the write's answer, held")
    tab.wait_for_timeout(600)

    expect_sending(box, field, button, text)
    expect(result).to_have_count(0)
    assert lp.told(tab) == []

    read.release()

    expect(result).to_have_count(1)
    if what == "a reply":
        expect(field).to_have_value(MORE)
        expect(box).not_to_have_attribute("data-state", "sending")
        expect(button).to_be_enabled()
        expect(button).to_have_text(words)
        assert rp.kept(isolated, name).messages("conversation").count(BODY) == 1
    else:
        expect(box).to_have_count(0)
        expect(rp.say(tab, "Note saved.")).to_be_visible()
        assert lp.told(tab) and all(drawn for _, drawn in lp.told(tab)), lp.told(tab)


@pytest.mark.parametrize("what", BOXES)
def test_a_refused_write_puts_the_text_back_with_its_words(what, repo, coduck, note, quiet, server, tab, isolated):
    name, box, field, button, words, route, result = box_of(what, tab, server, repo, coduck, note)
    text = BODY if what == "a reply" else NOTE
    field.fill(text)
    rp.failed(tab, "POST", route, error=REFUSED)
    post = rp.held(tab, "POST", route)

    button.click()
    rp.pumped(tab, lambda: post.seen == 1, what="the write on its way")
    expect_sending(box, field, button, text)
    post.release()

    expect(box).to_contain_text(REFUSED)
    expect(field).to_have_value(text)
    expect(box).not_to_have_attribute("data-state", "sending")
    expect(button).to_be_enabled()
    expect(button).to_have_text(words)
    expect(result).to_have_count(0)
    kept = rp.kept(isolated, name)
    assert text not in kept.messages("conversation")
    assert not any(path.startswith("notes/") for path in kept.files)


# ==== rule 489: when the watch is lost


def lost_mark(tab):
    return pf.app_bar(tab).locator(cd("watch-lost"))


def test_a_watch_that_stops_answering_shows_the_mark_and_reads_everything_once_it_answers(quiet, server, tab):
    tab.clock.install()
    asked = lp.asked(tab)
    section = issue_page(tab, server)
    field = section.locator(cd("composer", key="new")).locator(cd("cmp-text"))
    field.fill(BODY)
    lp.pause(tab, asked)
    lp.steps(tab, asked, 2)
    mark = lost_mark(tab)
    gone = lp.away(tab)

    lp.steps(tab, asked, (LOST_MS - SHOWN_MS) // SHOWN_MS)
    early = mark.count()
    lp.steps(tab, asked, 3)

    expect(mark).to_be_visible()
    expect(mark).to_have_text("Not following changes")
    expect(mark).to_have_attribute("title", re.compile(LOST_TITLE))
    expect(mark).to_have_attribute("data-since", re.compile(r"."))
    search = pf.app_bar(tab).locator(cd("search"))
    assert rp.box(mark)["x"] + rp.box(mark)["width"] <= rp.box(search)["x"], "the mark stands right of the search"
    first = gone.failed
    lp.steps(tab, asked, 12)
    while_lost = gone.failed - first
    read = asked.count(f"/api/issues/{ISSUE}")
    gone.on = False
    for _ in range(8):
        if not mark.count():
            break
        lp.step(tab, asked)
    lp.steps(tab, asked, 2)

    assert early == 0, "the mark showed before the watch had been lost for five seconds"
    assert 1 <= while_lost <= 3, f"{while_lost} reads of the watch in six seconds of a lost watch"
    expect(mark).to_have_count(0)
    assert asked.count(f"/api/issues/{ISSUE}") > read, "the page did not read the issue again once the watch answered"
    expect(field).to_have_value(BODY)


def test_a_watch_lost_for_less_than_five_seconds_shows_nothing(quiet, server, tab):
    tab.clock.install()
    asked = lp.asked(tab)
    issue_page(tab, server)
    lp.pause(tab, asked)
    lp.steps(tab, asked, 2)
    lp.watch_for(tab, cd("watch-lost"))
    gone = lp.away(tab)

    lp.steps(tab, asked, (LOST_MS - 2 * SHOWN_MS) // SHOWN_MS)
    failed = gone.failed
    gone.on = False
    lp.steps(tab, asked, 8)

    assert failed >= 6
    assert not lp.was_seen(tab), "the mark of a lost watch showed for a watch lost less than five seconds"
    expect(lost_mark(tab)).to_have_count(0)


# ==== rule 490: a redraw keeps the reader at the new pace


def test_typing_an_open_menu_and_the_place_survive_a_run_of_changes(repo, coduck, note, quiet, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    asked = lp.asked(tab)
    rp.files_tab(tab, server, name)
    doc = rp.card(tab, "doc.md")
    doc.locator('[data-cd=line][data-side=new][data-line="21"]').click()
    composer = doc.locator(cd("composer"))
    field = composer.locator("textarea")
    expect(field).to_be_focused()
    field.evaluate("(el) => el.scrollIntoView({ block: 'center' })")
    typed = "Does it hold for #watch"
    tab.keyboard.type(typed)
    finder = pf.menu(tab, "issue-finder")
    expect(finder).to_be_visible()
    pf.expect_names(finder.locator(cd("finder-row")), [ISSUE])
    place = rp.box(composer)["y"]
    lp.count_draws(tab)
    replies = []

    for n, key in enumerate(" asks twice a second"):
        if n % 2 == 0 and len(replies) < 10:
            replies.append(coduck.spawn(repo.worktree, "review", "reply", "conversation", note(f"Reply {len(replies) + 1} of ten.")))
        tab.keyboard.type(key)
        typed += key
        tab.wait_for_timeout(100)
    for proc in replies:
        assert coduck.finish(proc, 60).status == 0
    lp.rested(tab, asked, server.at(name))

    assert lp.draws(tab), "nothing of the replies was drawn"
    expect(field).to_have_value(typed)
    expect(field).to_be_focused()
    assert field.evaluate(SELECTED) == [len(typed), len(typed)]
    expect(finder).to_be_visible()
    pf.expect_names(finder.locator(cd("finder-row")), [ISSUE])
    assert abs(rp.box(composer)["y"] - place) <= 2, "the composer moved on the screen"

    tab.keyboard.press("Escape")
    rp.tab_button(tab, "overview").click()
    expect(rp.conversation(tab).locator(cd("message"), has_text=" of ten.")).to_have_count(10)
