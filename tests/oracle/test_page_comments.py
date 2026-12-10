"""Comments on issues and projects in the page: threads on the whole thing and on passages of its text, which post at
once and are replied to, resolved and opened again; where a thread on lines sits, an outdated one too; the agent's
word that waits on the reviewer, on the thread and on the rows of Issues, the inbox and a board; cancelling with a
reason; the addresses of a thread and of a message; a long text folded above its comments; the page following the
command and keeping what is being written; and what a refusal keeps; through the page's data-cd hooks."""

import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import followcases as fc
import gitfixtures as g
import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

ISSUE = "41-the-feed-misses-a-reply"
TITLE = "The feed misses a reply"
FIRST = "The feed counts the reviews that wait on the reviewer."
SECOND = "A reply in a thread of an issue does not move that count."
THIRD = "The reviewer finds it only by opening the issue."
LAST_SENTENCE = "The count should take the threads that wait on the reviewer."
LAST = f"{LAST_SENTENCE} A resolved one waits on nobody."
TEXT = f"{FIRST}\n{SECOND}\n{THIRD}\n\n{LAST}"
# Lines count the whole file: the header is 1 to 4, the title 5, the first paragraph 7 to 9 and the last 11.
ISSUE_FILE = sf.issue(TITLE, state="todo", text=TEXT)
PATH = f"issues/{ISSUE}.md"
INBOXED = "42-a-reply-by-mail-is-lost"
INBOXED_FILE = sf.issue("A reply by mail is lost", text="A reply sent by mail never reaches the thread.")
CANCELLED = "43-the-badge-blinks"
CANCELLED_FILE = sf.issue("The badge blinks", text="The count on the feed button blinks on every poll.")
BOARDED = "44-count-the-waiting-threads"
QUIET = "45-a-thread-resolved-long-ago"
LONG = "46-a-long-report"
LONG_TEXT = "\n\n".join(f"Paragraph {n} of a report long enough to fold above its comments." for n in range(1, 61))
LONG_LINES = len(LONG_TEXT.split("\n"))
PROJECT = "8-comments-on-things"
BRIEF_FIRST = "Comments on issues and projects, kept in refs of the state repository."
BRIEF_SECOND = "A thread on lines follows them through main."
BRIEF_LAST = "The page shows each thread under the paragraph it is on."
# The project's header is 1 to 6, with its list of issues, the title 7 and the brief's first paragraph 9 to 10.
BRIEF = f"{BRIEF_FIRST}\n{BRIEF_SECOND}\n\n{BRIEF_LAST}"
FILES = sf.PRODUCTS | {
    PATH: ISSUE_FILE,
    f"issues/{INBOXED}.md": INBOXED_FILE,
    f"issues/{CANCELLED}.md": CANCELLED_FILE,
    f"issues/{BOARDED}.md": sf.issue("Count the waiting threads", state="todo"),
    f"issues/{QUIET}.md": sf.issue("A thread resolved long ago", state="todo"),
    f"issues/{LONG}.md": sf.issue("A long report", state="todo", text=LONG_TEXT),
    f"projects/{PROJECT}.md": sf.project("Comments on things", issues=[BOARDED], text=BRIEF),
}
FORK = "fork-session"
WATCH = "/api/state/watch"
ADDRESSED = re.compile(r"\baddressed\b")
HREFS = "(links) => links.map((a) => a.getAttribute('href'))"
VALUES = "(fields) => fields.map((el) => el.value)"
DATETIMES = "(found) => found.map((el) => el.getAttribute('datetime'))"
SELECTED = "(el) => [el.selectionStart, el.selectionEnd]"
STRAY = {"notes.txt": "A note written by hand.\n"}

# Selects the first run of the words in the element's text, across the line breaks a paragraph keeps, as a reader's
# drag does; answers the selection as the browser reads it.
SELECT = r"""(el, words) => {
  const parts = [];
  let text = "";
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    parts.push({ node, from: text.length });
    text += node.nodeValue;
  }
  const pattern = new RegExp(words.split(" ").map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+"), "u");
  const found = pattern.exec(text);
  if (!found) return null;
  const at = (offset, end) => {
    const part = parts.filter((p) => (end ? p.from < offset : p.from <= offset)).pop();
    return [part.node, offset - part.from];
  };
  const range = document.createRange();
  range.setStart(...at(found.index, false));
  range.setEnd(...at(found.index + found[0].length, true));
  const selection = getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
  return selection.toString();
}"""

# Where a thread stands among the blocks of the shown text: "under" when it comes after the block that holds the
# words and before the one that holds next, outside the section of the comments on the whole thing.
UNDER = r"""([id, words, next]) => {
  const thread = document.querySelector(`[data-cd="thread"][data-thread="${id}"]`);
  if (!thread) return "no such thread";
  if (thread.closest("[data-cd=comments]")) return "with the comments on the whole thing";
  const flat = (el) => el.textContent.replace(/\s+/g, " ");
  const blocks = [...document.querySelectorAll("[data-cd=text-body] p, [data-cd=text-body] li")].filter((b) => !b.closest("[data-cd=thread], [data-cd=composer], [data-cd=passage]"));
  const block = blocks.find((b) => flat(b).includes(words));
  if (!block) return "no block holds the words";
  if (!(block.compareDocumentPosition(thread) & Node.DOCUMENT_POSITION_FOLLOWING)) return "above its block";
  const after = next ? blocks.find((b) => flat(b).includes(next)) : null;
  if (after && !(thread.compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING)) return "below the next block";
  return "under";
}"""


@pytest.fixture
def state(isolated) -> pf.State:
    """An issue with a text of two paragraphs, two issues in the inbox, an issue on the board of a project with a
    brief, an issue whose one thread is resolved, and a long report, in one commit on main."""
    return pf.State(sf.state_path(isolated), [sf.seed(isolated, FILES)])


def head(page):
    return page.locator(cd("head"))


def comments(page):
    return page.locator(cd("comments"))


def thread(page, tid: str):
    return page.locator(cd("thread", thread=tid))


def message(page, tid: str, number: int):
    return thread(page, tid).locator(cd("message", number=str(number)))


def new_composer(page):
    """The composer of a new comment on the whole thing."""
    return comments(page).locator(cd("composer", thread=""))


def passage_composer(page):
    """The composer of a new comment on a passage, under the block it is on."""
    return page.locator(cd("passage")).locator(cd("composer", thread=""))


def block(page, words: str):
    """The paragraph of the shown text that holds the words."""
    return page.locator(cd("text-body")).locator("p", has_text=words)


def select_words(scope, words: str) -> None:
    """Selects the words in the element, as a reader does before the comment button of its block."""
    assert scope.evaluate(SELECT, words) is not None, f"no run of {words!r} to select"


def no_selection(page) -> None:
    page.evaluate("() => getSelection().removeAllRanges()")


def expect_under(page, tid: str, words: str, next_words: str | None = None) -> None:
    """Waits until the thread stands under the paragraph that holds the words, before the next one."""
    last = ""

    def holds() -> bool:
        nonlocal last
        last = page.evaluate(UNDER, [tid, words, next_words])
        return last == "under"

    try:
        pf.until(holds, what=f"thread {tid} under the paragraph of {words!r}")
    except AssertionError:
        raise AssertionError(f"thread {tid} is not under the paragraph of {words!r}: {last}") from None


def span(lines: tuple[int, int], blob: str) -> dict:
    """An anchor as the route takes it, by the blob of the text its lines are of, rule 353."""
    return {"startLine": lines[0], "endLine": lines[1], "blob": blob}


def anchor(path: str, lines: tuple[int, int], blob: str) -> dict:
    """An anchor as the open event of a thread records it."""
    return {"path": path, "side": "new", "startLine": lines[0], "endLine": lines[1], "blob": blob}


def text_at(store: Path, commit: str | None, path: str = PATH) -> str:
    """The blob of the file at the path in the commit of main."""
    return g.git(store, "rev-parse", f"{commit}:{path}").strip()


def written_before_on(store: Path, folder: str, name: str, tid: str, commit: str) -> None:
    """Gives the thread the anchor that a version before 1.5.0 wrote, on the commit given, by a commit by hand on the
    comments ref, as a thread kept from before is."""
    ref = sf.comments_ref(folder, name)
    tip = g.commit_of(store, ref)
    files = g.tree_files(store, tip)
    events = [json.loads(line) for line in g.git(store, "cat-file", "blob", files[f"threads/{tid}.jsonl"]).splitlines() if line.strip()]
    events[0]["anchor"] = {key: value for key, value in events[0]["anchor"].items() if key != "blob"} | {"commit": commit}
    files[f"threads/{tid}.jsonl"] = g.hash_text(store, g.jsonl(*events))
    g.git(store, "update-ref", ref, g.git(store, "commit-tree", g.nested_tree(store, files), "-p", tip, input="Write the thread as before by hand\n").strip(), tip)


def threads_of(state: pf.State, folder: str, name: str) -> dict[str, list[dict]]:
    return sf.comment_threads(state.path, folder, name)


def thread_holding(page, words: str):
    """The one thread on the page that holds the words."""
    found = page.locator(cd("thread"), has_text=words)
    expect(found).to_have_count(1)
    return found


def line_of(n: int) -> int:
    """The line of the long report's file that holds its paragraph n."""
    return 5 + 2 * n


def requests_to(page, method: str, part: str) -> list[str]:
    """The addresses of every request of the method whose address holds the part, as they are sent from now on."""
    sent: list[str] = []
    page.on("request", lambda request: sent.append(request.url) if request.method == method and part in request.url else None)
    return sent


def posts_to(page, folder: str, name: str) -> pf.Held:
    return pf.hold(page, lambda method, url: method == "POST" and url.endswith(f"/api/{folder}/{name}/comments"))


def blind(page) -> pf.Held:
    """Holds every read of the watch from now on, so that the page learns nothing of a change made behind it until
    release; a write reads the watch too, so the test releases right after the write is sent."""
    return pf.hold(page, lambda method, url: WATCH in url, count=1_000)


def settled(page) -> None:
    """Gives a second write the page should not send the time it would take to be sent and answered."""
    page.wait_for_timeout(600)


def by_hand(state: pf.State, folder: str, name: str, files: dict) -> str:
    """Commits the files on the comments ref of the thing by hand, None taking one away, as another program would;
    answers the new tip."""
    ref = sf.comments_ref(folder, name)
    old = g.commit_of(state.path, ref)
    new = sf.make_commit(state.path, sf.tree_of(state.path, sf.with_files(state.path, sf.entries_at(state.path, old), files)), [old], "Change the comments by hand\n", sf.HAND, sf.T1)
    g.git(state.path, "update-ref", ref, new, old)
    return new


# ==== posting, replying, resolving


def test_comments_on_an_issue_post_at_once(server, state, tab):
    section = comments(tab)
    composer = new_composer(tab)
    field = composer.locator(cd("cmp-text"))
    history = head(tab).locator(cd("fact-history")).locator(cd("time"))
    tab.goto(server.url(f"/issues/{ISSUE}"))

    expect(section).to_have_attribute("data-kind", "issue")
    expect(section).to_have_attribute("data-name", ISSUE)
    expect(section.locator(cd("comments-head"))).to_contain_text("none yet")
    expect(field).to_have_attribute("placeholder", "Comment on the issue")
    expect(composer).to_contain_text("Kept in the comments ref of the issue, not in its file.")
    expect(composer.locator(cd("cmp-submit"))).to_have_text("Comment")
    expect(tab.locator(cd("mode"))).to_have_count(0)
    expect(tab.locator(cd("post-all"))).to_have_count(0)
    stamps = history.evaluate_all(DATETIMES)
    before = state.version

    field.fill("  \n ")
    composer.locator(cd("cmp-submit")).click()
    settled(tab)

    assert sf.comment_tip(state.path, "issues", ISSUE) is None
    expect(section.locator(cd("thread"))).to_have_count(0)

    field.fill("Does the feed count a reply by an agent too?")
    composer.locator(cd("cmp-submit")).click()

    posted = section.locator(cd("thread"))
    expect(posted).to_have_count(1)
    expect(posted.locator(cd("message"))).to_have_count(1)
    expect(posted.locator(cd("message", number="1"))).to_contain_text("Does the feed count a reply by an agent too?")
    expect(posted.locator(cd("message", number="1")).locator(cd("person"))).to_have_attribute("data-name", pf.REVIEWER)
    expect(posted.locator(cd("thread-quote"))).to_have_count(0)
    expect(field).to_have_value("")
    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {ISSUE}: a new comment")
    expect(section.locator(cd("comments-head"))).to_contain_text("1 open thread")
    threads = threads_of(state, "issues", ISSUE)
    tid = sf.thread_with(threads, "Does the feed count a reply by an agent too?")
    expect(posted).to_have_attribute("data-thread", tid)
    expect(posted).to_have_attribute("data-state", "open")
    assert [(event["type"], event["author"], event["role"]) for event in threads[tid]] == [("open", pf.REVIEWER, "reviewer"), ("message", pf.REVIEWER, "reviewer")]
    assert "anchor" not in threads[tid][0]
    # A comment is no change of the issue: main stays, and so does its latest activity.
    assert sf.main(state.path) == before
    assert history.evaluate_all(DATETIMES) == stamps


def test_comments_on_a_project_brief_as_on_an_issue(server, state, tab):
    section = comments(tab)
    composer = new_composer(tab)
    brief_tab = tab.locator(cd("project-tab", tab="brief"))
    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))

    expect(section).to_have_attribute("data-kind", "project")
    expect(section).to_have_attribute("data-name", PROJECT)
    expect(composer.locator(cd("cmp-text"))).to_have_attribute("placeholder", "Comment on the brief")
    expect(composer).to_contain_text("Kept in the comments ref of the project, not in its file.")
    expect(brief_tab).to_have_attribute("data-n", "0")
    before = state.version

    composer.locator(cd("cmp-text")).fill("Should a resolved thread stay on the brief?")
    composer.locator(cd("cmp-submit")).click()

    expect(section.locator(cd("thread"))).to_have_count(1)
    expect(pf.toast(tab)).to_have_text(f"the comments ref of project {PROJECT}: a new comment")
    expect(brief_tab).to_have_attribute("data-n", "1")
    whole = sf.thread_with(threads_of(state, "projects", PROJECT), "Should a resolved thread stay on the brief?")
    expect(section.locator(cd("thread", thread=whole))).to_have_count(1)

    paragraph = tab.locator(cd("brief")).locator(cd("text-body")).locator("p", has_text=BRIEF_FIRST)
    select_words(paragraph, "follows them through main")
    paragraph.locator(cd("passage-comment")).click()

    passage = passage_composer(tab)
    expect(passage.locator(cd("cmp-text"))).to_be_focused()
    expect(tab.locator(cd("passage")).locator(cd("thread-quote"))).to_contain_text("follows them through main")
    passage.locator(cd("cmp-text")).fill("Through main of the state repository, not of a review.")
    passage.locator(cd("cmp-submit")).click()

    on_lines = thread_holding(tab, "Through main of the state repository, not of a review.")
    tid = on_lines.get_attribute("data-thread") or ""
    expect_under(tab, tid, BRIEF_FIRST, BRIEF_LAST)
    expect(brief_tab).to_have_attribute("data-n", "2")
    opened = threads_of(state, "projects", PROJECT)[tid][0]
    assert opened["anchor"] == anchor(f"projects/{PROJECT}.md", (10, 10), text_at(state.path, before, f"projects/{PROJECT}.md"))
    assert opened["quote"] == "follows them through main"
    assert opened["lines"] == [BRIEF_SECOND]
    assert sf.main(state.path) == before


def test_reply_resolve_open_again(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    box = thread(tab, tid)
    reply = box.locator(cd("composer", thread=tid))
    head_words = comments(tab).locator(cd("comments-head"))
    tab.goto(server.url(f"/issues/{ISSUE}"))

    expect(box).to_have_attribute("data-state", "open")
    expect(box.locator(cd("thread-reply"))).to_have_text("Write a reply")
    expect(box.locator(cd("thread-resolve"))).to_have_text("Resolve")
    expect(box.locator(cd("thread-reopen"))).to_have_count(0)
    before = state.version

    box.locator(cd("thread-reply")).click()

    expect(reply.locator(cd("cmp-text"))).to_be_focused()
    expect(reply.locator(cd("cmp-text"))).to_have_attribute("placeholder", "Write a reply")
    expect(reply.locator(cd("cmp-submit"))).to_have_text("Reply")
    reply.locator(cd("cmp-text")).fill("Not kept.")
    reply.locator(cd("cmp-cancel")).click()

    expect(reply).to_have_count(0)
    assert len(threads_of(state, "issues", ISSUE)[tid]) == 2

    box.locator(cd("thread-reply")).click()
    reply.locator(cd("cmp-text")).fill("And one sent by mail?")
    reply.locator(cd("cmp-submit")).click()

    expect(message(tab, tid, 2)).to_contain_text("And one sent by mail?")
    expect(reply).to_have_count(0)
    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {ISSUE}: a reply")
    assert [event["type"] for event in threads_of(state, "issues", ISSUE)[tid]] == ["open", "message", "message"]

    box.locator(cd("thread-resolve")).click()

    # A resolved thread folds to one row, marked resolved, as a resolved thread of a review does; unfolded, it shows
    # its messages with Open again alone.
    expect(box).to_have_attribute("data-state", "resolved")
    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {ISSUE}: thread resolved")
    expect(box.locator(cd("thread-resolved"))).to_have_text("Resolved")
    expect(message(tab, tid, 1)).to_have_count(0)
    expect(box.locator(cd("thread-reopen"))).to_have_count(0)
    box.locator(cd("thread-fold")).click()
    expect(message(tab, tid, 1)).to_be_visible()
    expect(message(tab, tid, 2)).to_be_visible()
    expect(box.locator(cd("thread-reopen"))).to_have_text("Open again")
    expect(box.locator(cd("thread-reopen"))).to_be_visible()
    expect(box.locator(cd("thread-resolve"))).to_have_count(0)
    expect(box.locator(cd("thread-reply"))).to_have_count(0)
    expect(head_words).to_contain_text("1 resolved")
    last = threads_of(state, "issues", ISSUE)[tid][-1]
    assert (last["type"], last["author"], last["role"]) == ("resolve", pf.REVIEWER, "reviewer")

    box.locator(cd("thread-reopen")).click()

    expect(box).to_have_attribute("data-state", "open")
    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {ISSUE}: thread opened again")
    expect(box.locator(cd("thread-resolved"))).to_have_count(0)
    expect(message(tab, tid, 2)).to_be_visible()
    expect(box.locator(cd("thread-resolve"))).to_be_visible()
    expect(box.locator(cd("thread-reply"))).to_be_visible()
    expect(box.locator(cd("thread-reopen"))).to_have_count(0)
    expect(head_words).to_contain_text("1 open thread")
    assert threads_of(state, "issues", ISSUE)[tid][-1]["type"] == "reopen"
    assert sf.main(state.path) == before


# ==== passages and where a thread on lines sits


def test_a_passage_comment_sits_under_its_paragraph(server, state, tab):
    first = block(tab, SECOND)
    last = block(tab, LAST_SENTENCE)
    composer = passage_composer(tab)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(first.locator(cd("passage-comment"))).to_have_count(1)
    expect(last.locator(cd("passage-comment"))).to_have_count(1)
    before = state.version

    select_words(first, "does not move that count")
    first.locator(cd("passage-comment")).click()

    expect(composer.locator(cd("cmp-text"))).to_be_focused()
    expect(composer.locator(cd("cmp-text"))).to_have_attribute("placeholder", "Comment on this passage")
    expect(tab.locator(cd("passage")).locator(cd("thread-quote"))).to_contain_text("does not move that count")
    composer.locator(cd("cmp-text")).fill("Should a reply move it?")
    composer.locator(cd("cmp-submit")).click()

    one = thread_holding(tab, "Should a reply move it?")
    tid = one.get_attribute("data-thread") or ""
    expect_under(tab, tid, SECOND, LAST_SENTENCE)
    expect(one.locator(cd("thread-quote"))).to_contain_text("does not move that count")
    expect(tab.locator(cd("passage-mark", thread=tid))).to_have_text("does not move that count")
    expect(comments(tab).locator(cd("thread"))).to_have_count(0)
    opened = threads_of(state, "issues", ISSUE)[tid][0]
    assert (opened["anchor"], opened["quote"], opened["lines"]) == (anchor(PATH, (8, 8), text_at(state.path, before)), "does not move that count", [SECOND])

    # Words over a line break of the paragraph are quoted on one line, on both lines they stand on.
    select_words(first, "that count. The reviewer finds")
    first.locator(cd("passage-comment")).click()
    expect(tab.locator(cd("passage")).locator(cd("thread-quote"))).to_contain_text("that count. The reviewer finds")
    composer.locator(cd("cmp-text")).fill("Over two lines.")
    composer.locator(cd("cmp-submit")).click()

    two = thread_holding(tab, "Over two lines.")
    tid = two.get_attribute("data-thread") or ""
    expect_under(tab, tid, SECOND, LAST_SENTENCE)
    opened = threads_of(state, "issues", ISSUE)[tid][0]
    assert (opened["anchor"], opened["quote"], opened["lines"]) == (anchor(PATH, (8, 9), text_at(state.path, before)), "that count. The reviewer finds", [SECOND, THIRD])

    # Without a selection the thread is on the paragraph's first sentence.
    no_selection(tab)
    last.locator(cd("passage-comment")).click()
    expect(tab.locator(cd("passage")).locator(cd("thread-quote"))).to_contain_text(LAST_SENTENCE)
    composer.locator(cd("cmp-text")).fill("Which threads?")
    composer.locator(cd("cmp-submit")).click()

    three = thread_holding(tab, "Which threads?")
    tid = three.get_attribute("data-thread") or ""
    expect_under(tab, tid, LAST_SENTENCE)
    opened = threads_of(state, "issues", ISSUE)[tid][0]
    assert (opened["anchor"], opened["quote"], opened["lines"]) == (anchor(PATH, (11, 11), text_at(state.path, before)), LAST_SENTENCE, [LAST])

    last.locator(cd("passage-comment")).click()
    composer.locator(cd("cmp-text")).fill("Not kept.")
    composer.locator(cd("cmp-cancel")).click()

    expect(composer).to_have_count(0)
    assert len(threads_of(state, "issues", ISSUE)) == 3
    assert sf.main(state.path) == before


def test_a_selection_longer_than_a_quote_is_cut_and_keeps_its_lines(server, state, tab):
    # Each duck is two units of a JavaScript string and one character of the quote's limit.
    ducks = " ".join(f"duck{n} \U0001f986" for n in range(1, 41))
    tail = "The second line of a long passage."
    assert len(ducks) > 300
    state.commit({"issues/47-a-long-passage.md": sf.issue("A long passage", state="todo", text=f"{ducks}\n{tail}")})
    paragraph = block(tab, tail)
    tab.goto(server.url("/issues/47-a-long-passage"))
    expect(paragraph.locator(cd("passage-comment"))).to_have_count(1)

    select_words(paragraph, f"{ducks} {tail}")
    paragraph.locator(cd("passage-comment")).click()
    passage_composer(tab).locator(cd("cmp-text")).fill("All of it.")
    passage_composer(tab).locator(cd("cmp-submit")).click()

    one = thread_holding(tab, "All of it.")
    tid = one.get_attribute("data-thread") or ""
    expect_under(tab, tid, tail)
    opened = threads_of(state, "issues", "47-a-long-passage")[tid][0]
    assert (opened["anchor"]["startLine"], opened["anchor"]["endLine"]) == (7, 8)
    assert 0 < len(opened["quote"]) <= 300
    assert "\n" not in opened["quote"]
    assert opened["quote"].startswith("duck1 \U0001f986 duck2 \U0001f986")
    expect(one.locator(cd("thread-quote"))).to_contain_text("duck1 \U0001f986 duck2")


# The followcases issue with two paragraphs written above its text and a line of its thread's range edited.
MOVED = fc.BEFORE.replace("The page reads", "Two paragraphs come first now.\n\nThe page reads").replace("where each thread is now", "where each thread sits now")


def test_an_outdated_one_sits_at_its_place(coduck, server, isolated, tab, tmp_path):
    # With a remote, a fetch brings the commit that is made unknown back from what was pushed.
    written_on = sf.seed(isolated, fc.FILES, remote=False)
    path = sf.state_path(isolated)
    placed = server.new_comment("issues", fc.ISSUE, "Placed where its lines went.", anchor=span(fc.LINES, text_at(path, written_on, fc.PATH)), quote="follows them through main")
    sf.hand_commit(path, {f"issues/{fc.OTHER}.md": sf.issue("Another issue", state="in progress")})
    gone = sf.head(path)
    lost = server.new_comment("issues", fc.ISSUE, "Written on a commit that is gone.", anchor=span((11, 11), text_at(path, gone, fc.PATH)), quote="A last paragraph")
    # A thread by a blob follows its text wherever main keeps it, so the one kept from before names the commit that goes.
    written_before_on(path, "issues", fc.ISSUE, lost, gone)
    fc.follow(fc.Case("the commit is unknown", fc.Rewritten(), fc.BEFORE, None, None), isolated, coduck, tmp_path)
    moved = sf.hand_commit(path, {fc.PATH: MOVED})
    current = server.new_comment("issues", fc.ISSUE, "On the paragraph written first.", anchor=span((7, 7), text_at(path, moved, fc.PATH)), quote="Two paragraphs come first now.")
    header = server.new_comment("issues", fc.ISSUE, "Is todo the right state?", anchor=span((3, 3), text_at(path, moved, fc.PATH)))
    view = {t["id"]: t for t in server.comments("issues", fc.ISSUE)["threads"]}
    assert (view[placed]["outdated"], view[placed]["place"]) == (True, {"startLine": 10, "endLine": 11})
    assert (view[lost]["outdated"], view[lost]["place"]) == (True, None)
    assert (view[current]["outdated"], view[header]["outdated"]) == (False, False)
    tab.goto(server.url(f"/issues/{fc.ISSUE}"))

    expect(thread(tab, placed)).to_have_attribute("data-outdated", "true")
    expect(thread(tab, placed).locator(cd("thread-outdated"))).to_contain_text("outdated")
    expect(thread(tab, placed).locator(cd("thread-quote"))).to_contain_text("follows them through main")
    expect_under(tab, placed, "The page reads each comment from its ref.", "A last paragraph closes the text.")
    expect_under(tab, current, "Two paragraphs come first now.", "The page reads each comment from its ref.")
    expect(thread(tab, current)).not_to_have_attribute("data-outdated", "true")
    expect(thread(tab, current).locator(cd("thread-outdated"))).to_have_count(0)
    # A thread without a place, and one on lines of the header, which no block of the text holds, sit with the
    # comments on the whole issue.
    expect(comments(tab).locator(cd("thread", thread=lost))).to_have_attribute("data-outdated", "true")
    expect(comments(tab).locator(cd("thread", thread=lost)).locator(cd("thread-quote"))).to_contain_text("A last paragraph")
    expect(comments(tab).locator(cd("thread", thread=header))).to_have_count(1)
    expect(comments(tab).locator(cd("thread", thread=header))).not_to_have_attribute("data-outdated", "true")


def test_the_threads_no_block_holds_stand_oldest_first_whatever_their_ids(server, state, tab):
    newest = server.new_comment("issues", ISSUE, "The newest comment, posted in the page.")
    lines = ISSUE_FILE.split("\n")

    def log(at: str, body: str, **on) -> str:
        """The log of a thread opened by the reviewer at the time, its first message the body."""
        events = [{"type": "open", "author": pf.REVIEWER, "role": "reviewer", "at": at, **on}, {"type": "message", "author": pf.REVIEWER, "role": "reviewer", "at": at, "body": body}]
        return "".join(json.dumps(event) + "\n" for event in events)

    # By the time of their first event; the order of the ids is another.
    by_time = {
        "ffff0001": log("2020-01-01T10:00:00+00:00", "The oldest comment on the whole issue."),
        "eeee0002": log("2020-01-01T12:00:00+00:00", "On the product line of the header.", anchor=anchor(PATH, (2, 2), text_at(state.path, state.version)), lines=[lines[1]]),
        "0000bbbb": log("2020-01-02T10:00:00+00:00", "The second comment on the whole issue."),
        # Written before 1.5.0, as an anchor on a commit.
        "1111dddd": log("2020-01-02T12:00:00+00:00", "Written on a commit that is gone.", anchor={"path": PATH, "side": "new", "startLine": 8, "endLine": 8, "commit": "a" * 40}, lines=[SECOND]),
        "8888cccc": log("2020-01-03T10:00:00+00:00", "The third comment on the whole issue."),
    }
    by_hand(state, "issues", ISSUE, {f"threads/{tid}.jsonl": text for tid, text in by_time.items()})
    order = [*by_time, newest]
    assert sorted(order) != order
    view = {t["id"]: t for t in server.comments("issues", ISSUE)["threads"]}
    assert (view["eeee0002"]["outdated"], view["1111dddd"]["outdated"], view["1111dddd"]["place"]) == (False, True, None)
    tab.goto(server.url(f"/issues/{ISSUE}"))

    pf.expect_attrs(comments(tab).locator(cd("thread")), "data-thread", order)


# ==== the agent's side, and what waits on the reviewer


def test_an_agents_reply_shows_and_marks_waiting(coduck, server, state, tab, note, tmp_path):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    box = thread(tab, tid)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(message(tab, tid, 1)).to_be_visible()
    expect(box.locator(cd("thread-waiting"))).to_have_count(0)
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    coduck.ok(tmp_path, "issue", "reply", ISSUE, tid, note("Not yet: the feed reads the reviews alone."))

    said = message(tab, tid, 2)
    expect(said).to_contain_text("Not yet: the feed reads the reviews alone.")
    expect(said.locator(cd("person"))).to_have_attribute("data-name", pf.AGENT)
    expect(said.locator('[title="Agent"]')).to_have_count(1)
    expect(box.locator(cd("thread-waiting"))).to_have_text("waiting for you")

    coduck.ok(tmp_path, "-n", FORK, "issue", "reply", "-w", ISSUE, tid, note("Then count them too, as we agreed."))

    expect(message(tab, tid, 3)).to_contain_text("Then count them too, as we agreed.")
    expect(message(tab, tid, 3).locator(cd("person"))).to_have_attribute("data-name", pf.REVIEWER)
    expect(box.locator(cd("thread-waiting"))).to_have_count(0)

    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("The inbox count misses them as well."))

    started = comments(tab).locator(cd("thread"), has_text="The inbox count misses them as well.")
    expect(started.locator(cd("thread-waiting"))).to_have_text("waiting for you")
    expect(box.locator(cd("thread-waiting"))).to_have_count(0)
    assert tab.evaluate("() => window.keptAcrossPolls === true")


def test_rows_and_board_show_open_and_waiting(coduck, server, state, tab, note, tmp_path):
    asked = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("The inbox count misses them as well."))
    done = server.new_comment("issues", ISSUE, "Is the old badge gone?")
    server.comment("issues", ISSUE, "resolve", thread=done).expect_ok()
    coduck.ok(tmp_path, "issue", "comment", INBOXED, note("Mail arrives after the thread is resolved."))
    server.new_comment("issues", BOARDED, "Count them per project too?")
    gone = server.new_comment("issues", QUIET, "Still needed?")
    server.comment("issues", QUIET, "resolve", thread=gone).expect_ok()
    assert server.get("/api/comments").json["issues"] == {
        ISSUE: {"open": 2, "resolved": 1, "waiting": 1},
        INBOXED: {"open": 1, "resolved": 0, "waiting": 1},
        BOARDED: {"open": 1, "resolved": 0, "waiting": 0},
        QUIET: {"open": 0, "resolved": 1, "waiting": 0},
    }
    row = tab.locator(cd("issue-row", name=ISSUE))
    shown = row.locator(cd("when")).locator(cd("time"))
    tab.goto(server.url("/issues"))

    expect(row.locator(cd("waiting-mark"))).to_have_attribute("data-n", "1")
    expect(row.locator(cd("waiting-mark"))).to_have_text("1 thread waiting")
    expect(row.locator(cd("threads-mark"))).to_have_count(0)
    for name in (QUIET, LONG):
        expect(tab.locator(cd("issue-row", name=name))).to_be_visible()
        expect(tab.locator(cd("issue-row", name=name)).locator(cd("threads-mark"))).to_have_count(0)
        expect(tab.locator(cd("issue-row", name=name)).locator(cd("waiting-mark"))).to_have_count(0)
    updated = shown.get_attribute("datetime")
    assert updated is not None
    # A time is shown to the second, so the reply comes a second after the last comment to move it.
    g.wait_past(int(datetime.fromisoformat(updated).timestamp()))

    coduck.ok(tmp_path, "issue", "reply", ISSUE, asked, note("It does not yet."))

    expect(row.locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(row.locator(cd("waiting-mark"))).to_have_text("2 threads waiting")
    expect(row.locator(cd("threads-mark"))).to_have_count(0)
    expect(shown).not_to_have_attribute("datetime", updated)
    assert (shown.get_attribute("datetime") or "") > updated

    tab.goto(server.url("/inbox?group=off"))

    inboxed = tab.locator(cd("inbox-row", name=INBOXED))
    expect(inboxed.locator(cd("threads-mark"))).to_have_attribute("data-n", "1")
    expect(inboxed.locator(cd("threads-mark"))).to_have_text("1 open thread")
    expect(inboxed.locator(cd("waiting-mark"))).to_have_attribute("data-n", "1")
    expect(tab.locator(cd("inbox-row", name=CANCELLED))).to_be_visible()
    expect(tab.locator(cd("inbox-row", name=CANCELLED)).locator(cd("threads-mark"))).to_have_count(0)

    tab.goto(server.url(f"/projects/{PROJECT}?layout=state"))

    card = tab.locator(cd("board-card", name=BOARDED))
    expect(card.locator(cd("threads-mark"))).to_have_attribute("data-n", "1")
    expect(card.locator(cd("waiting-mark"))).to_have_count(0)

    tab.goto(server.url(f"/projects/{PROJECT}"))

    on_board = tab.locator(cd("board-row", name=BOARDED))
    expect(on_board.locator(cd("threads-mark"))).to_have_attribute("data-n", "1")
    expect(on_board.locator(cd("waiting-mark"))).to_have_count(0)


def test_the_inbox_preview_holds_the_comments_of_the_issue(coduck, server, state, tab, note, tmp_path):
    coduck.ok(tmp_path, "issue", "comment", INBOXED, note("Mail arrives after the thread is resolved."))
    preview = tab.locator(cd("preview"))
    section = preview.locator(cd("comments"))
    tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))

    expect(section).to_have_attribute("data-name", INBOXED)
    expect(section.locator(cd("thread"))).to_have_count(1)
    expect(section.locator(cd("thread-waiting"))).to_have_text("waiting for you")
    composer = section.locator(cd("composer", thread=""))
    composer.locator(cd("cmp-text")).fill("Which mail client sends it?")
    composer.locator(cd("cmp-submit")).click()

    expect(section.locator(cd("thread"))).to_have_count(2)
    expect(preview).to_have_attribute("data-name", INBOXED)
    expect(tab.locator(cd("inbox-row", name=INBOXED))).to_be_visible()
    assert pf.file_at(state, f"issues/{INBOXED}.md") == INBOXED_FILE
    sf.thread_with(threads_of(state, "issues", INBOXED), "Which mail client sends it?")


def test_cancel_with_a_reason_comments_why(server, state, tab):
    preview = tab.locator(cd("preview"))
    cancel = pf.dialog(tab, "cancel")
    tab.goto(server.url(f"/inbox?group=off&issue={CANCELLED}"))
    expect(preview).to_have_attribute("data-name", CANCELLED)
    before = state.version

    preview.locator(cd("triage-cancel")).click()

    expect(cancel).to_contain_text("A why becomes a comment on the issue, in its comments ref and not in its file.")
    cancel.locator(cd("cancel-why", why="Not a defect")).click()
    expect(cancel.locator(cd("field", field="why"))).to_have_value("Not a defect")
    cancel.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_contain_text(f"issues/{CANCELLED}.md: state inbox becomes cancelled, so it leaves the inbox, and the comment why goes to its comments ref.")
    pf.until(lambda: sf.comment_tip(state.path, "issues", CANCELLED) is not None, what="the comment why on its ref")
    assert pf.file_at(state, f"issues/{CANCELLED}.md") == CANCELLED_FILE.replace("state: inbox\n", "state: cancelled\n")
    assert pf.subjects_since(state, before) == [f"set state of issue {CANCELLED} to cancelled"]
    threads = threads_of(state, "issues", CANCELLED)
    assert [[(event["type"], event["author"], event["role"], event.get("body")) for event in events] for events in threads.values()] == [[("open", pf.REVIEWER, "reviewer", None), ("message", pf.REVIEWER, "reviewer", "Not a defect")]]
    assert "anchor" not in next(iter(threads.values()))[0]
    tip = sf.comment_tip(state.path, "issues", CANCELLED)

    tab.locator(cd("triaged")).locator(cd("undo")).click()

    expect(pf.toast(tab)).to_contain_text(f"issues/{CANCELLED}.md: state cancelled becomes inbox, so it is back in the inbox. The comment why stays; resolve it if it no longer holds.")
    assert pf.file_at(state, f"issues/{CANCELLED}.md") == CANCELLED_FILE
    assert sf.comment_tip(state.path, "issues", CANCELLED) == tip

    tab.locator(cd("inbox-row", name=INBOXED)).click()
    expect(preview).to_have_attribute("data-name", INBOXED)
    preview.locator(cd("triage-cancel")).click()
    cancel.locator(cd("field", field="why")).fill("   ")
    cancel.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_contain_text(f"issues/{INBOXED}.md: state inbox becomes cancelled, so it leaves the inbox.")
    expect(pf.toast(tab)).not_to_contain_text("comment why")
    pf.until(lambda: "state: cancelled\n" in pf.file_at(state, f"issues/{INBOXED}.md"), what="the second cancel on main")
    settled(tab)
    assert sf.comment_tip(state.path, "issues", INBOXED) is None

    tab.goto(server.url(f"/issues/{CANCELLED}"))

    expect(comments(tab).locator(cd("thread")).locator(cd("message", number="1"))).to_contain_text("Not a defect")


# ==== addresses


def test_a_thread_address_opens_at_the_thread(coduck, server, state, tab, note, tmp_path):
    asked = server.new_comment("issues", LONG, "Is the report too long to read?")
    coduck.ok(tmp_path, "issue", "reply", LONG, asked, note("It folds above its comments."))
    server.comment("issues", LONG, "reply", thread=asked, body="Then keep it as it is.").expect_ok()
    done = server.new_comment("issues", LONG, "Was paragraph 2 wrong?")
    server.comment("issues", LONG, "resolve", thread=done).expect_ok()
    deep = server.new_comment("issues", LONG, "Paragraph 55 says what 54 says.", anchor=span((line_of(55), line_of(55)), text_at(state.path, state.version, f"issues/{LONG}.md")), quote="Paragraph 55 of a report")
    on_brief = server.new_comment("projects", PROJECT, "Does the brief need a third paragraph?")

    for tid in (asked, done, deep):
        tab.goto(server.url(f"/issues/{LONG}/thread/{tid}"))

        box = thread(tab, tid)
        expect(box).to_have_class(ADDRESSED)
        expect(box).to_be_in_viewport()
        expect(tab.locator(".addressed")).to_have_count(1)
        expect(tab.locator(cd("address-missing"))).to_have_count(0)
        expect(message(tab, tid, 1)).to_be_visible()
        if tid == deep:
            expect(tab.locator(cd("text-fold"))).to_have_attribute("aria-expanded", "true")
            expect_under(tab, deep, "Paragraph 55 of a report", "Paragraph 56 of a report")

    tab.goto(server.url(f"/issues/{LONG}/thread/{asked}/2"))

    marked = message(tab, asked, 2)
    expect(marked).to_contain_text("It folds above its comments.")
    expect(marked).to_have_class(ADDRESSED)
    expect(marked).to_be_in_viewport()
    expect(tab.locator(".addressed")).to_have_count(1)
    expect(thread(tab, asked).locator(cd("message-link"))).to_have_count(3)
    assert thread(tab, asked).locator(cd("message-link")).evaluate_all(HREFS) == [f"/issues/{LONG}/thread/{asked}/{n}" for n in (1, 2, 3)]

    tab.goto(server.url(f"/issues/46/thread/{asked}"))

    tab.wait_for_url(server.url(f"/issues/{LONG}/thread/{asked}"))
    expect(thread(tab, asked)).to_have_class(ADDRESSED)

    tab.goto(server.url(f"/projects/{PROJECT}/thread/{on_brief}/1"))

    expect(tab.locator(cd("project-tab", tab="brief"))).to_have_attribute("aria-selected", "true")
    expect(message(tab, on_brief, 1)).to_have_class(ADDRESSED)
    expect(message(tab, on_brief, 1)).to_be_in_viewport()
    assert thread(tab, on_brief).locator(cd("message-link")).evaluate_all(HREFS) == [f"/projects/{PROJECT}/thread/{on_brief}/1"]


def test_an_address_of_no_thread_says_so(server, state, tab):
    asked = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    missing = tab.locator(cd("address-missing"))
    for path, says in (
        (f"/issues/{ISSUE}/thread/0000aaaa", "This issue holds no thread 0000aaaa."),
        (f"/issues/{ISSUE}/thread/{asked}/2", f"Thread {asked} of this issue holds no comment 2."),
        (f"/issues/{ISSUE}/thread/{asked}/0", f"Thread {asked} of this issue holds no comment 0."),
        (f"/projects/{PROJECT}/thread/0000aaaa", "This project holds no thread 0000aaaa."),
    ):
        tab.goto(server.url(path))

        expect(missing).to_have_text(says)
        expect(head(tab).locator(cd("title"))).to_be_visible()
        expect(tab.locator(".addressed")).to_have_count(0)

    tab.goto(server.url(f"/issues/{ISSUE}/thread/{asked}/2"))

    expect(missing).to_have_count(1)
    expect(message(tab, asked, 1)).to_be_visible()


# ==== a long text, and the page following changes


def test_a_long_text_folds_above_its_comments(server, state, tab):
    fold = tab.locator(cd("text")).locator(cd("text-fold"))
    section = comments(tab)
    tab.goto(server.url(f"/issues/{LONG}"))

    expect(fold).to_have_text(f"Show the whole text, {LONG_LINES} lines")
    expect(fold).to_have_attribute("aria-expanded", "false")
    expect(section).to_be_in_viewport()

    fold.click()

    expect(fold).to_have_attribute("aria-expanded", "true")
    expect(fold).to_have_text("Fold the text")
    expect(section).not_to_be_in_viewport()
    expect(block(tab, "Paragraph 60 of")).to_be_visible()

    fold.click()

    expect(fold).to_have_attribute("aria-expanded", "false")
    expect(section).to_be_in_viewport()

    tab.goto(server.url(f"/issues/{ISSUE}"))

    expect(comments(tab)).to_be_visible()
    expect(tab.locator(cd("text-fold"))).to_have_count(0)


def test_a_comment_being_written_survives_a_refresh(coduck, server, state, tab, note, tmp_path):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    box = thread(tab, tid)
    whole = new_composer(tab).locator(cd("cmp-text"))
    reply = box.locator(cd("composer", thread=tid)).locator(cd("cmp-text"))
    passage = passage_composer(tab).locator(cd("cmp-text"))
    labels = tab.locator(cd("side", side="labels")).locator(cd("fact-labels"))
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(box.locator(cd("thread-reply"))).to_have_text("Write a reply")
    box.locator(cd("thread-reply")).click()
    reply.fill("Half a reply.")
    no_selection(tab)
    block(tab, LAST_SENTENCE).locator(cd("passage-comment")).click()
    passage.fill("Half a comment on a passage.")
    whole.fill("Half a comment, still being written.")
    whole.evaluate("(el) => el.setSelectionRange(5, 9)")
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    coduck.ok(tmp_path, "issue", "add", ISSUE, "labels", "flaky")

    expect(labels.locator(cd("label", label="flaky"))).to_have_count(1)
    expect(whole).to_have_value("Half a comment, still being written.")
    expect(whole).to_be_focused()
    assert whole.evaluate(SELECTED) == [5, 9]
    expect(reply).to_have_value("Half a reply.")
    expect(passage).to_have_value("Half a comment on a passage.")
    expect(tab.locator(cd("passage")).locator(cd("thread-quote"))).to_contain_text(LAST_SENTENCE)

    coduck.ok(tmp_path, "issue", "reply", ISSUE, tid, note("Not yet."))

    expect(message(tab, tid, 2)).to_contain_text("Not yet.")
    expect(whole).to_have_value("Half a comment, still being written.")
    expect(whole).to_be_focused()
    assert whole.evaluate(SELECTED) == [5, 9]
    expect(reply).to_have_value("Half a reply.")
    expect(passage).to_have_value("Half a comment on a passage.")
    assert tab.evaluate("() => window.keptAcrossPolls === true")


def test_the_page_follows_a_comment_by_the_command_and_keeps_the_place(coduck, server, state, tab, note, tmp_path):
    fold = tab.locator(cd("text-fold"))
    whole = new_composer(tab).locator(cd("cmp-text"))
    reading = block(tab, "Paragraph 30 of")
    tab.set_viewport_size({"width": 1400, "height": 600})
    tab.goto(server.url(f"/issues/{LONG}"))
    expect(fold).to_have_attribute("aria-expanded", "false")
    fold.click()
    expect(fold).to_have_attribute("aria-expanded", "true")
    whole.fill("Half a comment on the whole report.")
    whole.evaluate("(el) => el.blur()")
    reading.evaluate("(el) => el.scrollIntoView({block: 'start'})")
    tab.wait_for_timeout(200)
    top = reading.evaluate("(el) => el.getBoundingClientRect().top")
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    coduck.ok(tmp_path, "issue", "comment", "-l", str(line_of(10)), LONG, note("Paragraph 10 says it twice."))

    above = thread_holding(tab, "Paragraph 10 says it twice.")
    expect_under(tab, above.get_attribute("data-thread") or "", "Paragraph 10 of a report", "Paragraph 11 of a report")
    assert abs(reading.evaluate("(el) => el.getBoundingClientRect().top") - top) < 2

    coduck.ok(tmp_path, "issue", "comment", LONG, note("The report could be shorter."))

    expect(comments(tab).locator(cd("thread"), has_text="The report could be shorter.")).to_have_count(1)
    assert abs(reading.evaluate("(el) => el.getBoundingClientRect().top") - top) < 2
    expect(fold).to_have_attribute("aria-expanded", "true")
    expect(whole).to_have_value("Half a comment on the whole report.")
    assert tab.evaluate("() => window.keptAcrossPolls === true")


# ==== refusals, and posts under way


def test_lines_changed_since_the_page_read_them_are_refused_and_lose_nothing(server, state, tab):
    mine = "Mine, written on the lines as the page read them."
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(block(tab, SECOND).locator(cd("passage-comment"))).to_have_count(1)
    read_at = state.version
    polls = blind(tab)
    select_words(block(tab, SECOND), "does not move that count")
    block(tab, SECOND).locator(cd("passage-comment")).click()
    passage_composer(tab).locator(cd("cmp-text")).fill(mine)
    changed = ISSUE_FILE.replace("does not move that count", "leaves that count as it is")
    state.commit({PATH: changed})

    passage_composer(tab).locator(cd("cmp-submit")).click()
    polls.release()

    words = f"a thread on lines 8 to 8 of {PATH} at the text {text_at(state.path, read_at)} would be outdated at once; its blob must be a text the file had on main of the state repository, and its lines unchanged from there to main"
    expect(tab.locator(cd("cmp-error"))).to_have_text(words)
    expect(block(tab, "leaves that count as it is")).to_be_visible()
    settled(tab)
    assert mine in tab.locator(cd("cmp-text")).evaluate_all(VALUES)
    expect(tab.locator(cd("cmp-error"))).to_have_text(words)
    assert sf.comment_tip(state.path, "issues", ISSUE) is None

    # Lines that only moved since the page read them are taken, and the thread sits where they are now.
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(block(tab, "leaves that count as it is").locator(cd("passage-comment"))).to_have_count(1)
    read_at = state.version
    polls = blind(tab)
    select_words(block(tab, "leaves that count as it is"), "leaves that count as it is")
    block(tab, "leaves that count as it is").locator(cd("passage-comment")).click()
    passage_composer(tab).locator(cd("cmp-text")).fill("On lines that only moved.")
    state.commit({PATH: changed.replace(FIRST, f"A line written above the rest.\n{FIRST}")})

    passage_composer(tab).locator(cd("cmp-submit")).click()
    polls.release()

    one = thread_holding(tab, "On lines that only moved.")
    tid = one.get_attribute("data-thread") or ""
    expect_under(tab, tid, "leaves that count as it is", LAST_SENTENCE)
    assert threads_of(state, "issues", ISSUE)[tid][0]["anchor"] == anchor(PATH, (8, 8), text_at(state.path, read_at))
    assert {t["id"]: t["position"] for t in server.comments("issues", ISSUE)["threads"]}[tid] == {"startLine": 9, "endLine": 9}
    expect(tab.locator(cd("cmp-error"))).to_have_count(0)


def test_a_comments_ref_that_cannot_be_read_says_why_and_the_page_still_draws(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "A thread in a ref that breaks.")
    ref = sf.comments_ref("issues", ISSUE)
    why = f"the comments ref {ref} holds what this version cannot read: it holds notes.txt, which is neither comments.json nor the log of a thread"
    problem = comments(tab).locator(cd("comments-problem"))
    field = new_composer(tab).locator(cd("cmp-text"))
    kept = "Written before the ref broke again."
    by_hand(state, "issues", ISSUE, STRAY)
    try:
        tab.goto(server.url(f"/issues/{ISSUE}"))

        expect(problem).to_have_text(why)
        expect(head(tab).locator(cd("title"))).to_have_text(TITLE)
        expect(tab.locator(cd("text-body"))).to_contain_text(FIRST)
        expect(tab.locator(cd("side", side="part"))).to_be_visible()
        expect(tab.locator(cd("thread"))).to_have_count(0)
        expect(tab.locator(cd("composer"))).to_have_count(0)
        expect(tab.locator(cd("passage-comment"))).to_have_count(0)

        by_hand(state, "issues", ISSUE, {"notes.txt": None})

        expect(thread(tab, tid)).to_be_visible()
        expect(problem).to_have_count(0)

        field.fill(kept)
        polls = blind(tab)
        by_hand(state, "issues", ISSUE, STRAY)
        new_composer(tab).locator(cd("cmp-submit")).click()
        polls.release()

        expect(tab.locator(cd("cmp-error"))).to_have_text(why)
        expect(field).to_have_value(kept)
        expect(problem).to_have_text(why)
        expect(field).to_have_value(kept)

        by_hand(state, "issues", ISSUE, {"notes.txt": None})

        expect(thread(tab, tid)).to_be_visible()
        expect(field).to_have_value(kept)
        new_composer(tab).locator(cd("cmp-submit")).click()

        expect(comments(tab).locator(cd("thread"))).to_have_count(2)
        sf.thread_with(threads_of(state, "issues", ISSUE), kept)
    finally:
        # The check after every test reads each comments ref at its tip in the schemas of comments.
        if "notes.txt" in g.tree_files(state.path, ref):
            by_hand(state, "issues", ISSUE, {"notes.txt": None})


def test_a_double_click_on_comment_posts_once(server, state, tab):
    composer = new_composer(tab)
    posts = requests_to(tab, "POST", f"/api/issues/{ISSUE}/comments")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(composer.locator(cd("cmp-text"))).to_have_value("")
    composer.locator(cd("cmp-text")).fill("Posted with a double click.")
    first = posts_to(tab, "issues", ISSUE)

    composer.locator(cd("cmp-submit")).dblclick()
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the first post on its way")
    first.release()

    expect(comments(tab).locator(cd("thread"))).to_have_count(1)
    expect(composer.locator(cd("cmp-text"))).to_have_value("")
    settled(tab)
    assert len(posts) == 1
    assert len(threads_of(state, "issues", ISSUE)) == 1
    expect(comments(tab).locator(cd("thread"))).to_have_count(1)


def test_a_reply_typed_while_a_post_is_under_way_is_not_lost(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    composer = new_composer(tab)
    reply = thread(tab, tid).locator(cd("composer", thread=tid))
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(thread(tab, tid).locator(cd("thread-reply"))).to_have_text("Write a reply")
    composer.locator(cd("cmp-text")).fill("A new thread, posted slowly.")
    first = posts_to(tab, "issues", ISSUE)

    composer.locator(cd("cmp-submit")).click()
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the post on its way")
    thread(tab, tid).locator(cd("thread-reply")).click()
    reply.locator(cd("cmp-text")).press_sequentially("A reply typed meanwhile.")
    first.release()

    expect(comments(tab).locator(cd("thread"))).to_have_count(2)
    settled(tab)
    expect(reply.locator(cd("cmp-text"))).to_have_value("A reply typed meanwhile.")
    expect(reply.locator(cd("cmp-text"))).to_be_focused()
    expect(composer.locator(cd("cmp-text"))).to_have_value("")

    reply.locator(cd("cmp-submit")).click()

    expect(message(tab, tid, 2)).to_contain_text("A reply typed meanwhile.")
    assert [event["type"] for event in threads_of(state, "issues", ISSUE)[tid]] == ["open", "message", "message"]


def test_what_is_typed_while_a_comment_is_posted_stays_in_its_field(server, state, tab):
    field = new_composer(tab).locator(cd("cmp-text"))
    posted, typed = "Posted first.", "Posted first. Typed while it was posted."
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(field).to_have_value("")
    field.fill(posted)
    first = posts_to(tab, "issues", ISSUE)

    new_composer(tab).locator(cd("cmp-submit")).click()
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the post on its way")
    field.press("End")
    tab.keyboard.type(" Typed while it was posted.")
    first.release()

    expect(comments(tab).locator(cd("thread"), has_text=posted)).to_have_count(1)
    settled(tab)
    expect(field).to_have_value(typed)
    sf.thread_with(threads_of(state, "issues", ISSUE), posted)


# ==== the fixes after the outside reviews of the page


FAILED = "a git call failed"
TOASTS = "() => { window.toasts = []; const t = document.getElementById('ck-toast'); new MutationObserver(() => window.toasts.push(t.textContent)).observe(t, { childList: true }); }"
# The form of a message: each element's tag and hook, down to its body, whose content is the message's own.
SHAPE = r"""(el) => {
  const shape = (n) => (n.classList.contains("msg-body") ? "body" : [n.tagName, n.dataset.cd || "", [...n.children].map(shape)]);
  return shape(el);
}"""

# Selects the first whole word of the shown text, outside what the page drew into it, and answers the button that
# comments on the block holding it.
SELECT_WORD = r"""(word) => {
  const root = document.querySelector("[data-cd=text-body]");
  const parts = [];
  let text = "";
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (n.parentElement.closest("[data-cd=thread], [data-cd=composer], [data-cd=passage], button")) continue;
    parts.push({ node: n, from: text.length });
    text += n.nodeValue;
  }
  const found = new RegExp(`(?<![A-Za-z])${word}(?![A-Za-z])`).exec(text);
  if (!found) return null;
  const at = (offset, end) => {
    const part = parts.filter((p) => (end ? p.from < offset : p.from <= offset)).pop();
    return [part.node, offset - part.from];
  };
  const range = document.createRange();
  range.setStart(...at(found.index, false));
  range.setEnd(...at(found.index + word.length, true));
  getSelection().removeAllRanges();
  getSelection().addRange(range);
  let el = range.startContainer.parentElement;
  while (el && el !== root && !el.querySelector(":scope > [data-cd=passage-comment]")) el = el.parentElement;
  return el && el !== root ? el.querySelector(":scope > [data-cd=passage-comment]") : null;
}"""


def pumped(page, check, what: str, timeout: float = 15) -> None:
    """Waits until check holds while the page runs, so that its routed requests reach their handlers."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} did not hold within {timeout} seconds")
        page.wait_for_timeout(50)


def watch_answers(page) -> list[int]:
    """Counts every answer of the watch from now on: one entry per answer."""
    seen: list[int] = []
    page.on("response", lambda answer: seen.append(1) if answer.request.method == "GET" and urlsplit(answer.url).path == WATCH else None)
    return seen


def toasts(page) -> list[str]:
    return page.evaluate("() => window.toasts")


def reads_of(path: str):
    return lambda method, url: method == "GET" and urlsplit(url).path == path


def preview_field(page):
    """The field of the composer of a new comment in the preview of the inbox."""
    return page.locator(cd("preview")).locator(cd("comments")).locator(cd("composer", thread="")).locator(cd("cmp-text"))


def shown_in_preview(page, name: str) -> None:
    expect(page.locator(cd("preview")).locator(cd("comments"))).to_have_attribute("data-name", name)


# == C1: a composer belongs to its thing


def test_a_post_on_one_issue_leaves_the_composer_of_another_as_it_is(server, state, tab):
    field = preview_field(tab)
    tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
    shown_in_preview(tab, INBOXED)
    tab.locator(cd("inbox-row", name=CANCELLED)).click()
    shown_in_preview(tab, CANCELLED)
    field.fill("Kept for the badge issue.")
    tab.locator(cd("inbox-row", name=INBOXED)).click()
    shown_in_preview(tab, INBOXED)
    expect(field).to_have_value("")
    field.fill("Posted on the mail issue.")
    held = posts_to(tab, "issues", INBOXED)

    tab.locator(cd("preview")).locator(cd("cmp-submit")).click()
    pumped(tab, lambda: held.seen == 1, "the post on its way")
    tab.locator(cd("inbox-row", name=CANCELLED)).click()
    shown_in_preview(tab, CANCELLED)
    expect(field).to_have_value("Kept for the badge issue.")
    # The badge issue's comments are read again only when the test says, so that the reader types before that.
    later = pf.hold(tab, reads_of(f"/api/issues/{CANCELLED}/comments"), count=1_000)
    held.release()

    expect(pf.toast(tab)).to_contain_text(f"the comments ref of issue {INBOXED}: a new comment")
    settled(tab)
    expect(field).to_have_value("Kept for the badge issue.")
    field.press("Meta+ArrowRight" if sys.platform == "darwin" else "End")
    tab.keyboard.type(" More.")
    later.release()
    settled(tab)
    expect(field).to_have_value("Kept for the badge issue. More.")
    assert sf.comment_tip(state.path, "issues", CANCELLED) is None

    tab.locator(cd("inbox-row", name=INBOXED)).click()

    shown_in_preview(tab, INBOXED)
    expect(field).to_have_value("")
    sf.thread_with(threads_of(state, "issues", INBOXED), "Posted on the mail issue.")


def test_a_comment_on_one_issue_posts_while_another_is_under_way(server, state, tab):
    field = preview_field(tab)
    tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
    shown_in_preview(tab, INBOXED)
    field.fill("Posted on the mail issue.")
    held = posts_to(tab, "issues", INBOXED)
    tab.locator(cd("preview")).locator(cd("cmp-submit")).click()
    pumped(tab, lambda: held.seen == 1, "the first post on its way")
    other = requests_to(tab, "POST", f"/api/issues/{CANCELLED}/comments")
    tab.locator(cd("inbox-row", name=CANCELLED)).click()
    shown_in_preview(tab, CANCELLED)
    field.fill("Posted on the badge issue meanwhile.")

    tab.locator(cd("preview")).locator(cd("cmp-submit")).click()

    pumped(tab, lambda: len(other) == 1, "the post on the badge issue sent while the other is under way", timeout=5)
    held.release()
    pumped(tab, lambda: sf.comment_tip(state.path, "issues", INBOXED) is not None and sf.comment_tip(state.path, "issues", CANCELLED) is not None, "both posts written")
    sf.thread_with(threads_of(state, "issues", CANCELLED), "Posted on the badge issue meanwhile.")


# == C2: what is typed is kept for the tab


def test_what_is_typed_survives_a_reload_and_the_way_back(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    whole = new_composer(tab).locator(cd("cmp-text"))
    reply = thread(tab, tid).locator(cd("composer", thread=tid)).locator(cd("cmp-text"))
    passage = passage_composer(tab).locator(cd("cmp-text"))
    quote = tab.locator(cd("passage")).locator(cd("thread-quote"))
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(thread(tab, tid).locator(cd("thread-reply"))).to_have_text("Write a reply")
    thread(tab, tid).locator(cd("thread-reply")).click()
    reply.fill("Half a reply.")
    select_words(block(tab, SECOND), "does not move that count")
    block(tab, SECOND).locator(cd("passage-comment")).click()
    passage.fill("Half a comment on a passage.")
    whole.fill("Half a comment, still being written.")

    def kept() -> None:
        expect(whole).to_have_value("Half a comment, still being written.")
        expect(reply).to_have_value("Half a reply.")
        expect(passage).to_have_value("Half a comment on a passage.")
        expect(quote).to_contain_text("does not move that count")

    tab.reload()

    kept()

    head(tab).locator(cd("fact-product")).locator(cd("product-pill")).click()
    tab.wait_for_url(server.url("/products/1-coduck"))
    tab.go_back()

    tab.wait_for_url(server.url(f"/issues/{ISSUE}"))
    kept()

    # What is posted or cancelled is no longer kept.
    passage_composer(tab).locator(cd("cmp-submit")).click()
    thread_holding(tab, "Half a comment on a passage.")
    thread(tab, tid).locator(cd("composer", thread=tid)).locator(cd("cmp-cancel")).click()
    expect(reply).to_have_count(0)
    tab.reload()

    expect(whole).to_have_value("Half a comment, still being written.")
    expect(reply).to_have_count(0)
    expect(passage).to_have_count(0)
    opened = threads_of(state, "issues", ISSUE)[sf.thread_with(threads_of(state, "issues", ISSUE), "Half a comment on a passage.")][0]
    assert opened["anchor"] == anchor(PATH, (8, 8), text_at(state.path, state.version))


def test_an_issue_that_leaves_the_inbox_keeps_its_words_for_its_page_and_takes_no_keys(coduck, server, state, tab, tmp_path):
    field = preview_field(tab)
    words = "A comment half written on the mail issue."
    tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
    shown_in_preview(tab, INBOXED)
    field.fill(words)
    tab.locator(cd("inbox-row", name=CANCELLED)).click()
    shown_in_preview(tab, CANCELLED)
    tab.locator(cd("inbox-row", name=INBOXED)).click()
    shown_in_preview(tab, INBOXED)
    expect(field).to_have_value(words)
    field.press("End")
    expect(field).to_be_focused()

    coduck.ok(tmp_path, "issue", "set", INBOXED, "state", "todo")

    shown_in_preview(tab, CANCELLED)
    tab.keyboard.type("xyz")
    settled(tab)
    expect(field).to_have_value("")
    expect(field).not_to_be_focused()
    assert sf.comment_tip(state.path, "issues", CANCELLED) is None

    tab.goto(server.url(f"/issues/{INBOXED}"))

    expect(new_composer(tab).locator(cd("cmp-text"))).to_have_value(words)


# == C3: a why that is refused


def test_a_refused_why_still_cancels_and_keeps_the_why(server, state, tab):
    server.new_comment("issues", CANCELLED, "A thread written before the ref breaks.")
    preview = tab.locator(cd("preview"))
    cancel = pf.dialog(tab, "cancel")
    tab.goto(server.url(f"/inbox?group=off&issue={CANCELLED}"))
    shown_in_preview(tab, CANCELLED)
    by_hand(state, "issues", CANCELLED, STRAY)
    try:
        preview.locator(cd("triage-cancel")).click()
        cancel.locator(cd("field", field="why")).fill("Not a defect")
        cancel.locator(cd("dialog-ok")).click()

        expect(cancel).to_have_count(0)
        expect(pf.toast(tab)).to_contain_text(f"issues/{CANCELLED}.md: state inbox becomes cancelled, so it leaves the inbox")
        expect(pf.toast(tab)).to_contain_text("the comment why is not written")
        expect(pf.toast(tab)).to_have_class(re.compile(r"\bck-fail\b"))
        assert pf.file_at(state, f"issues/{CANCELLED}.md") == CANCELLED_FILE.replace("state: inbox\n", "state: cancelled\n")
        expect(preview).to_have_attribute("data-name", INBOXED)

        tab.keyboard.press("a")

        pumped(tab, lambda: "state: todo\n" in pf.file_at(state, f"issues/{INBOXED}.md"), "the next triage key acting at once", timeout=5)

        tab.goto(server.url(f"/issues/{CANCELLED}"))

        expect(comments(tab).locator(cd("comments-problem"))).to_be_visible()
        expect(new_composer(tab).locator(cd("cmp-text"))).to_have_value("Not a defect")
    finally:
        # The check after every test reads each comments ref at its tip in the schemas of comments.
        by_hand(state, "issues", CANCELLED, {"notes.txt": None})


# == C4: the text and the comments of one commit


def test_passage_controls_wait_until_the_text_and_the_comments_are_of_one_commit(server, state, tab):
    polls = blind(tab)
    talk = pf.hold(tab, reads_of(f"/api/issues/{ISSUE}/comments"))
    viewed: list[str] = []

    def later_view(method: str, url: str) -> bool:
        if not reads_of(f"/api/issues/{ISSUE}")(method, url):
            return False
        viewed.append(url)
        return len(viewed) > 1

    again = pf.hold(tab, later_view, count=1_000)
    answered: list[str] = []
    tab.on("response", lambda answer: answered.append(answer.url) if urlsplit(answer.url).path == f"/api/issues/{ISSUE}" else None)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    pumped(tab, lambda: talk.seen == 1 and len(answered) == 1, "the text read and the comments read held")
    moved = state.commit({PATH: ISSUE_FILE.replace("does not move that count", "leaves that count as it is")})

    talk.release()
    settled(tab)

    expect(tab.locator(cd("passage-comment"))).to_have_count(0)
    pumped(tab, lambda: len(viewed) > 1, "the text read again")
    settled(tab)
    expect(tab.locator(cd("passage-comment"))).to_have_count(0)

    again.release()

    expect(block(tab, "leaves that count as it is").locator(cd("passage-comment"))).to_have_count(1)
    select_words(block(tab, FIRST), "counts the reviews")
    block(tab, FIRST).locator(cd("passage-comment")).click()
    passage_composer(tab).locator(cd("cmp-text")).fill("On the commit the text was read at.")
    passage_composer(tab).locator(cd("cmp-submit")).click()
    polls.release()

    tid = thread_holding(tab, "On the commit the text was read at.").get_attribute("data-thread") or ""
    assert threads_of(state, "issues", ISSUE)[tid][0]["anchor"] == anchor(PATH, (7, 7), text_at(state.path, moved))


# == C5 and E3: the lines of a comment on each kind of block


EVERY_KIND = "49-every-kind-of-block"
EVERY_LINES = [
    "Alpha bravo charlie.",
    "Delta echo foxtrot.",
    "",
    "Golf hotel  ",
    "India juliet\\",
    "Kilo lima.",
    "",
    "Mike `november",
    "oscar` papa.",
    "",
    "Quebec *romeo",
    "sierra* tango.",
    "",
    "Uniform [victor",
    "whiskey](../projects/8-comments-on-things.md) xray.",
    "",
    "Bravado [cobalt](https://example.test/page",
    '"A title on the next line") dahlia.',
    "",
    "> Yankee zulu",
    "> amber basil.",
    "",
    "- Cedar dune",
    "  ember fern.",
    "- Grove harbor.",
    "",
    "* Ivory jade",
    "  * Kettle lemon",
    "    maple nectar.",
    "",
    "## Olive pepper",
    "",
    "| Quartz | Raven |",
    "|-|-|",
    "| Saffron | Thistle |",
    "| Umber | Violet |",
    "",
    "```text",
    "Willow xenon",
    "Yarrow zinnia",
    "```",
    "",
    "    Acorn birch",
    "    Clover daisy",
]
EVERY_TEXT = "\n".join(EVERY_LINES)
EVERY_FILE = sf.issue("Every kind of block", state="todo", text=EVERY_TEXT)
# Each block of the text with every word in it, each word standing once in the file. In these the rendered text
# holds a line break for each line ending of the source, so a comment is on the line its words stand on.
BY_WORD = {
    "a paragraph": "Alpha bravo charlie Delta echo foxtrot",
    "hard breaks": "Golf hotel India juliet Kilo lima",
    "emphasis across lines": "Quebec romeo sierra tango",
    "a link's text across lines": "Uniform victor whiskey xray",
    "a quote": "Yankee zulu amber basil",
    "list items and a continuation": "Cedar dune ember fern Grove harbor",
    "a nested item": "Ivory jade Kettle lemon maple nectar",
    "a heading": "Olive pepper",
    "a table": "Quartz Raven Saffron Thistle Umber Violet",
    "a fenced block": "Willow xenon Yarrow zinnia",
    "an indented block": "Acorn birch Clover daisy",
}
# In these the rendered text holds fewer line breaks than the source holds line endings, so a comment on any word is
# on the lines of the whole block.
BY_BLOCK = {
    "a code span across lines": "Mike november oscar papa",
    "a link whose title stands on the next line": "Bravado cobalt dahlia",
}


def line_of_word(word: str) -> int:
    found = [n for n, line in enumerate(EVERY_FILE.split("\n"), start=1) if re.search(rf"(?<![A-Za-z]){word}(?![A-Za-z])", line)]
    assert len(found) == 1, f"{word} stands on lines {found}"
    return found[0]


def lines_sent(page, words: list[str]) -> dict[str, tuple[int, int, str]]:
    """Comments on each word in turn, as a reader selects it and presses its block's button; answers the lines and
    the quote each post sent."""
    sent: list[dict] = []
    page.on("request", lambda request: sent.append(request.post_data_json) if request.method == "POST" and request.url.endswith(f"/api/issues/{EVERY_KIND}/comments") else None)
    got = {}
    for word in words:
        button = page.evaluate_handle(SELECT_WORD, word).as_element()
        assert button is not None, f"{word} is in no block with a comment button"
        button.click()
        passage_composer(page).locator(cd("cmp-text")).fill(f"On {word}.")
        passage_composer(page).locator(cd("cmp-submit")).click()
        thread_holding(page, f"On {word}.")
        posted = sent[-1]
        got[word] = (posted["anchor"]["startLine"], posted["anchor"]["endLine"], posted["quote"])
    return got


@pytest.mark.parametrize("kind", BY_WORD)
def test_each_word_of_a_block_is_on_the_line_of_its_source(kind, server, state, tab):
    state.commit({f"issues/{EVERY_KIND}.md": EVERY_FILE})
    tab.goto(server.url(f"/issues/{EVERY_KIND}"))
    expect(tab.locator(cd("passage-comment")).first).to_be_attached()
    words = BY_WORD[kind].split()

    got = lines_sent(tab, words)

    assert got == {word: (line_of_word(word), line_of_word(word), word) for word in words}


@pytest.mark.parametrize("kind", BY_BLOCK)
def test_each_word_of_a_block_with_fewer_breaks_than_lines_is_on_the_whole_block(kind, server, state, tab):
    state.commit({f"issues/{EVERY_KIND}.md": EVERY_FILE})
    tab.goto(server.url(f"/issues/{EVERY_KIND}"))
    expect(tab.locator(cd("passage-comment")).first).to_be_attached()
    words = BY_BLOCK[kind].split()
    block_lines = (line_of_word(words[0]), line_of_word(words[-1]))
    assert block_lines[0] < block_lines[1]

    got = lines_sent(tab, words)

    assert got == {word: (*block_lines, word) for word in words}


CODE_SPAN = "Use `\nvalue\n`, then."
FLAT = "(el) => el.textContent.replace(/\\s+/g, ' ').trim()"


def test_a_code_span_across_lines_is_drawn_as_before(repo, coduck, server, state, tab, note):
    state.commit({"issues/50-a-code-span-over-lines.md": sf.issue("A code span over lines", state="todo", text=CODE_SPAN)})
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-p", sf.REVIEWED_PRODUCT, note(g.DESCRIPTION)))
    tab.goto(server.url("/issues/50-a-code-span-over-lines"))

    expect(block(tab, "Use")).to_be_visible()
    assert block(tab, "Use").evaluate(FLAT) == "Use value, then."

    on_file = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=g.head(repo.worktree), body=CODE_SPAN)
    tab.goto(server.url(f"/reviews/{name}/thread/{on_file}"))
    said = tab.locator(cd("thread", thread=on_file)).locator(cd("message", number="1")).locator("p", has_text="Use")

    expect(said).to_be_visible()
    assert said.evaluate(FLAT) == "Use value, then."


# == C6: reads older than the watch, and reads that fail


def test_a_view_of_the_comments_older_than_the_watch_is_read_again(server, state, tab):
    polls = blind(tab)
    late = pf.late(tab, reads_of(f"/api/issues/{ISSUE}/comments"), count=1)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    pumped(tab, lambda: len(late.held) == 1, "the first read of the comments answered by the server")
    server.new_comment("issues", ISSUE, "Posted after the page read the comments.")
    answers = watch_answers(tab)
    polls.release()
    pumped(tab, lambda: len(answers) >= 1, "the first answer of the watch")

    late.deliver()

    expect(comments(tab).locator(cd("thread"), has_text="Posted after the page read the comments.")).to_have_count(1)


def test_a_summary_older_than_the_watch_is_read_again(coduck, server, state, tab, note, tmp_path):
    polls = blind(tab)
    late = pf.late(tab, reads_of("/api/comments"), count=1)
    row = tab.locator(cd("issue-row", name=ISSUE))
    tab.goto(server.url("/issues"))
    pumped(tab, lambda: len(late.held) == 1, "the first read of the summary answered by the server")
    # By an agent, since a line of Issues marks only the threads that wait on the reviewer, rule 180.
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Posted after the page read the summary."))
    answers = watch_answers(tab)
    polls.release()
    pumped(tab, lambda: len(answers) >= 1, "the first answer of the watch")

    late.deliver()

    expect(row.locator(cd("waiting-mark"))).to_have_attribute("data-n", "1")


def test_a_refresh_of_the_comments_that_fails_keeps_the_threads_and_says_so_once(coduck, server, state, tab, note, tmp_path):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(message(tab, tid, 1)).to_be_visible()
    tab.evaluate(TOASTS)
    answers = watch_answers(tab)
    reads = pf.failing(tab, reads_of(f"/api/issues/{ISSUE}/comments"), error=FAILED)

    coduck.ok(tmp_path, "issue", "reply", ISSUE, tid, note("Written while the comments cannot be read."))
    pumped(tab, lambda: len(reads.failed) > 0, "the refresh after the reply")
    first, seen = len(reads.failed), len(answers)
    pumped(tab, lambda: len(answers) >= seen + 3, "three more polls")

    assert len(toasts(tab)) == 1
    assert FAILED in toasts(tab)[0]
    assert len(reads.failed) > first
    expect(message(tab, tid, 1)).to_be_visible()
    expect(tab.locator(cd("read-failed"))).to_have_count(0)

    reads.on = False

    expect(message(tab, tid, 2)).to_contain_text("Written while the comments cannot be read.")
    assert len(toasts(tab)) == 1


def test_a_first_read_of_the_comments_that_fails_says_so_in_the_shared_line(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    reads = pf.failing(tab, reads_of(f"/api/issues/{ISSUE}/comments"), error=FAILED)
    tab.goto(server.url(f"/issues/{ISSUE}"))

    expect(comments(tab).locator(cd("read-failed"))).to_contain_text(f"CoDuck could not read the comments: {FAILED}.")
    expect(head(tab).locator(cd("title"))).to_have_text(TITLE)

    reads.on = False

    expect(message(tab, tid, 1)).to_be_visible()
    expect(comments(tab).locator(cd("read-failed"))).to_have_count(0)


# Each page with its row of the issue and the mark that counts its threads: a line of Issues marks only the threads that
# wait on the reviewer, rule 180, so an agent writes the comments there.
MARKED = {
    "/issues": (cd("issue-row", name=ISSUE), ISSUE, "waiting-mark"),
    "/inbox?group=off": (cd("inbox-row", name=INBOXED), INBOXED, "threads-mark"),
    f"/projects/{PROJECT}?layout=state": (cd("board-card", name=BOARDED), BOARDED, "threads-mark"),
}


@pytest.mark.parametrize("address", MARKED)
def test_a_refresh_of_the_summary_that_fails_keeps_the_marks_and_says_so_once(address, coduck, server, state, tab, note, tmp_path):
    holder, name, hook = MARKED[address]

    def comment(words: str) -> None:
        if hook == "waiting-mark":
            coduck.ok(tmp_path, "issue", "comment", name, note(words))
        else:
            server.new_comment("issues", name, words)

    comment("The first open thread.")
    mark = tab.locator(holder).locator(cd(hook))
    tab.goto(server.url(address))
    expect(mark).to_have_attribute("data-n", "1")
    tab.evaluate(TOASTS)
    answers = watch_answers(tab)
    reads = pf.failing(tab, reads_of("/api/comments"), error=FAILED)

    comment("The second open thread.")
    pumped(tab, lambda: len(reads.failed) > 0, "the refresh after the comment")
    seen = len(answers)
    pumped(tab, lambda: len(answers) >= seen + 3, "three more polls")

    expect(mark).to_have_attribute("data-n", "1")
    assert len(toasts(tab)) == 1
    assert FAILED in toasts(tab)[0]

    reads.on = False

    expect(mark).to_have_attribute("data-n", "2")
    assert len(toasts(tab)) == 1


# == C7: a text that holds a composer is shown whole


def test_a_text_that_holds_an_open_composer_shows_whole(server, state, tab):
    fold = tab.locator(cd("text-fold"))
    field = passage_composer(tab).locator(cd("cmp-text"))
    whole_shown = "() => { const b = document.querySelector('[data-cd=text-body]'); const p = [...b.querySelectorAll('p')].pop(); return p.getBoundingClientRect().bottom <= b.getBoundingClientRect().bottom + 1; }"
    tab.goto(server.url(f"/issues/{LONG}"))
    expect(fold).to_have_attribute("aria-expanded", "false")
    assert tab.evaluate(whole_shown) is False
    no_selection(tab)

    block(tab, "Paragraph 3 of").locator(cd("passage-comment")).click()

    expect(field).to_be_focused()
    expect(fold).to_have_count(0)
    assert tab.evaluate(whole_shown) is True
    expect(field).to_be_in_viewport()

    field.fill("Words in a composer of the text.")
    field.evaluate("(el) => el.blur()")
    settled(tab)

    expect(fold).to_have_count(0)
    assert tab.evaluate(whole_shown) is True

    passage_composer(tab).locator(cd("cmp-cancel")).click()

    expect(fold).to_have_count(1)


# == C8: the threads of a text being edited


def test_the_threads_on_a_text_being_edited_stand_in_the_section(server, state, tab):
    on_issue = server.new_comment("issues", ISSUE, "On the second line.", anchor=span((8, 8), text_at(state.path, state.version)), quote="does not move that count")
    on_brief = server.new_comment("projects", PROJECT, "On the brief's second line.", anchor=span((10, 10), text_at(state.path, state.version, f"projects/{PROJECT}.md")), quote="follows them through main")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect_under(tab, on_issue, SECOND, LAST_SENTENCE)

    tab.locator(cd("text")).locator(cd("text-edit")).click()

    expect(tab.locator(cd("text-input"))).to_be_visible()
    expect(comments(tab).locator(cd("thread", thread=on_issue))).to_be_visible()

    tab.locator(cd("text-cancel")).click()

    expect_under(tab, on_issue, SECOND, LAST_SENTENCE)

    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    expect_under(tab, on_brief, BRIEF_FIRST, BRIEF_LAST)
    tab.locator(cd("brief")).locator(cd("text-edit")).click()
    tab.locator(cd("brief")).locator(cd("text-input")).fill("A brief being written.")
    server.post(f"/api/projects/{PROJECT}/labels", {"add": ["redrawn"]}).expect_ok()
    expect(head(tab).locator(cd("fact-labels")).locator(cd("label", label="redrawn"))).to_have_count(1)

    expect(comments(tab).locator(cd("thread", thread=on_brief))).to_be_visible()
    expect(tab.locator(cd("brief")).locator(cd("text-input"))).to_have_value("A brief being written.")

    tab.locator(cd("brief")).locator(cd("text-cancel")).click()

    expect_under(tab, on_brief, BRIEF_FIRST, BRIEF_LAST)


# == C9: one form with a review


def test_a_message_and_a_reopen_look_as_on_a_review(repo, coduck, server, state, tab, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-p", sf.REVIEWED_PRODUCT, note(g.DESCRIPTION)))
    on_file = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=g.head(repo.worktree), body="A comment by the reviewer.")
    coduck.ok(repo.worktree, "review", "reply", on_file, note("A reply by the agent."))
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    coduck.ok(tmp_path, "issue", "reply", ISSUE, tid, note("An answer by the agent."))
    server.comment("issues", ISSUE, "resolve", thread=tid).expect_ok()
    server.comment("issues", ISSUE, "reopen", thread=tid).expect_ok()
    on_review = tab.locator(cd("thread", thread=on_file)).locator(cd("message"))
    # Opened once before, so that nothing of the review is new for the reader and no message carries that mark.
    tab.goto(server.url(f"/reviews/{name}/thread/{on_file}"))
    expect(on_review).to_have_count(2)
    pumped(tab, lambda: tab.evaluate("() => Object.keys(localStorage).some((key) => key.startsWith('coduck.seen.'))"), "the review marked as seen")
    tab.reload()
    expect(on_review).to_have_count(2)
    expect(on_review.locator(cd("message-new"))).to_have_count(0)
    shapes = [found.evaluate(SHAPE) for found in on_review.all()]

    tab.goto(server.url(f"/issues/{ISSUE}"))

    expect(message(tab, tid, 2)).to_be_visible()
    assert [message(tab, tid, 1).evaluate(SHAPE), message(tab, tid, 2).evaluate(SHAPE)] == shapes
    expect(thread(tab, tid)).to_contain_text(f"{pf.REVIEWER} resolved the thread")
    expect(thread(tab, tid)).to_contain_text(f"{pf.REVIEWER} reopened the thread")


# == C10: white space alone


def test_white_space_alone_sends_nothing_and_shows_no_error(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    posts = requests_to(tab, "POST", f"/api/issues/{ISSUE}/comments")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(thread(tab, tid).locator(cd("thread-reply"))).to_have_text("Write a reply")

    new_composer(tab).locator(cd("cmp-text")).fill("  \n\t ")
    new_composer(tab).locator(cd("cmp-submit")).click()
    new_composer(tab).locator(cd("cmp-text")).press("Control+Enter")
    thread(tab, tid).locator(cd("thread-reply")).click()
    thread(tab, tid).locator(cd("composer", thread=tid)).locator(cd("cmp-text")).fill("   ")
    thread(tab, tid).locator(cd("composer", thread=tid)).locator(cd("cmp-submit")).click()
    no_selection(tab)
    block(tab, LAST_SENTENCE).locator(cd("passage-comment")).click()
    passage_composer(tab).locator(cd("cmp-text")).fill(" \n ")
    passage_composer(tab).locator(cd("cmp-submit")).click()
    settled(tab)

    assert posts == []
    expect(tab.locator(cd("cmp-error"))).to_have_count(0)
    assert len(threads_of(state, "issues", ISSUE)) == 1


# == what no test pinned before


def test_a_passage_posted_after_the_header_grew_keeps_the_lines_it_was_read_on(coduck, server, state, tab, tmp_path):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(block(tab, SECOND).locator(cd("passage-comment"))).to_have_count(1)
    read_at = state.version
    select_words(block(tab, SECOND), "does not move that count")
    block(tab, SECOND).locator(cd("passage-comment")).click()
    passage_composer(tab).locator(cd("cmp-text")).fill("Posted after the header grew.")

    coduck.ok(tmp_path, "issue", "add", ISSUE, "blocked-by", CANCELLED)

    expect(tab.locator(cd("side", side="blocked-by"))).to_have_attribute("data-n", "1")
    expect(passage_composer(tab).locator(cd("cmp-text"))).to_have_value("Posted after the header grew.")
    passage_composer(tab).locator(cd("cmp-submit")).click()

    tid = thread_holding(tab, "Posted after the header grew.").get_attribute("data-thread") or ""
    expect_under(tab, tid, SECOND, LAST_SENTENCE)
    assert threads_of(state, "issues", ISSUE)[tid][0]["anchor"] == anchor(PATH, (8, 8), text_at(state.path, read_at))
    assert {t["id"]: t["position"] for t in server.comments("issues", ISSUE)["threads"]}[tid] == {"startLine": 10, "endLine": 10}
    expect(tab.locator(cd("cmp-error"))).to_have_count(0)


def test_control_enter_posts_once(server, state, tab):
    field = new_composer(tab).locator(cd("cmp-text"))
    posts = requests_to(tab, "POST", f"/api/issues/{ISSUE}/comments")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(field).to_have_value("")
    field.fill("Posted with Control and Enter.")
    held = posts_to(tab, "issues", ISSUE)

    field.press("Control+Enter")
    pumped(tab, lambda: held.seen == 1, "the post on its way")
    field.press("Control+Enter")
    field.press("Control+Enter")
    held.release()

    expect(comments(tab).locator(cd("thread"))).to_have_count(1)
    settled(tab)
    assert len(posts) == 1
    assert len(threads_of(state, "issues", ISSUE)) == 1
    expect(field).to_have_value("")


def test_a_double_click_on_resolve_and_on_open_again_writes_once_each(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    box = thread(tab, tid)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(box.locator(cd("thread-resolve"))).to_be_visible()

    box.locator(cd("thread-resolve")).dblclick()

    expect(box).to_have_attribute("data-state", "resolved")
    settled(tab)
    assert [event["type"] for event in threads_of(state, "issues", ISSUE)[tid]] == ["open", "message", "resolve"]

    box.locator(cd("thread-fold")).click()
    box.locator(cd("thread-reopen")).dblclick()

    expect(box).to_have_attribute("data-state", "open")
    settled(tab)
    assert [event["type"] for event in threads_of(state, "issues", ISSUE)[tid]] == ["open", "message", "resolve", "reopen"]


def test_the_mark_of_an_address_goes_with_the_next_click_or_key(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    tab.goto(server.url(f"/issues/{ISSUE}/thread/{tid}"))
    expect(thread(tab, tid)).to_have_class(ADDRESSED)

    tab.keyboard.press("Shift")

    expect(tab.locator(".addressed")).to_have_count(0)

    tab.goto(server.url(f"/issues/{ISSUE}/thread/{tid}/1"))
    expect(message(tab, tid, 1)).to_have_class(ADDRESSED)

    head(tab).locator(cd("title")).click()

    expect(tab.locator(".addressed")).to_have_count(0)

    tab.goto(server.url(f"/issues/{ISSUE}/thread/0000aaaa"))
    expect(tab.locator(cd("address-missing"))).to_be_visible()

    tab.keyboard.press("Shift")

    expect(tab.locator(cd("address-missing"))).to_have_count(0)


def test_the_brief_keeps_its_composers_through_a_refresh_and_a_change_of_tab(server, state, tab):
    tid = server.new_comment("projects", PROJECT, "Should a resolved thread stay on the brief?")
    whole = new_composer(tab).locator(cd("cmp-text"))
    reply = thread(tab, tid).locator(cd("composer", thread=tid)).locator(cd("cmp-text"))
    passage = passage_composer(tab).locator(cd("cmp-text"))
    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    expect(thread(tab, tid).locator(cd("thread-reply"))).to_have_text("Write a reply")
    thread(tab, tid).locator(cd("thread-reply")).click()
    reply.fill("Half a reply on the brief.")
    select_words(tab.locator(cd("brief")).locator(cd("text-body")).locator("p", has_text=BRIEF_FIRST), "follows them through main")
    tab.locator(cd("brief")).locator(cd("text-body")).locator("p", has_text=BRIEF_FIRST).locator(cd("passage-comment")).click()
    passage.fill("Half a comment on the brief's words.")
    whole.fill("Half a comment on the project.")

    server.post(f"/api/projects/{PROJECT}/labels", {"add": ["redrawn"]}).expect_ok()

    expect(head(tab).locator(cd("fact-labels")).locator(cd("label", label="redrawn"))).to_have_count(1)
    expect(whole).to_have_value("Half a comment on the project.")
    expect(whole).to_be_focused()
    expect(reply).to_have_value("Half a reply on the brief.")
    expect(passage).to_have_value("Half a comment on the brief's words.")

    tab.locator(cd("project-tab", tab="board")).click()
    expect(tab.locator(cd("project-tab", tab="board"))).to_have_attribute("aria-selected", "true")
    tab.locator(cd("project-tab", tab="brief")).click()

    expect(whole).to_have_value("Half a comment on the project.")
    expect(reply).to_have_value("Half a reply on the brief.")
    expect(passage).to_have_value("Half a comment on the brief's words.")
    expect(tab.locator(cd("passage")).locator(cd("thread-quote"))).to_contain_text("follows them through main")


def test_a_passage_refused_as_outdated_says_how_to_comment_again(server, state, tab):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(block(tab, SECOND).locator(cd("passage-comment"))).to_have_count(1)
    polls = blind(tab)
    select_words(block(tab, SECOND), "does not move that count")
    block(tab, SECOND).locator(cd("passage-comment")).click()
    passage_composer(tab).locator(cd("cmp-text")).fill("On lines that changed.")
    state.commit({PATH: ISSUE_FILE.replace("does not move that count", "leaves that count as it is")})

    passage_composer(tab).locator(cd("cmp-submit")).click()
    polls.release()

    composer = tab.locator(cd("composer"), has=tab.locator(cd("cmp-error")))
    expect(composer.locator(cd("cmp-error"))).to_contain_text("would be outdated at once")
    expect(composer).to_contain_text("To comment on the text as it is now, select the words again and press the button of their paragraph.")


def test_a_click_on_the_time_of_a_message_copies_its_address(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "Does the feed count a reply by an agent too?")
    link = message(tab, tid, 1).locator(cd("message-link"))
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(link).to_have_attribute("href", f"/issues/{ISSUE}/thread/{tid}/1")

    link.click()

    expect(pf.toast(tab)).to_have_text(f"Copied {server.url(f'/issues/{ISSUE}/thread/{tid}/1')}")
    assert tab.url == server.url(f"/issues/{ISSUE}")


def test_a_reply_to_a_thread_that_is_gone_keeps_its_words(server, state, tab):
    tid = server.new_comment("issues", ISSUE, "A thread whose ref goes.")
    reply = tab.locator(cd("composer", thread=tid))
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(thread(tab, tid).locator(cd("thread-reply"))).to_have_text("Write a reply")
    thread(tab, tid).locator(cd("thread-reply")).click()
    reply.locator(cd("cmp-text")).fill("A reply to a thread that is gone.")

    g.git(state.path, "update-ref", "-d", sf.comments_ref("issues", ISSUE))

    expect(thread(tab, tid)).to_have_count(0)
    expect(reply.locator(cd("cmp-text"))).to_have_value("A reply to a thread that is gone.")
    expect(comments(tab)).to_contain_text(f"Your reply in thread {tid}")

    reply.locator(cd("cmp-submit")).click()

    expect(reply.locator(cd("cmp-error"))).to_have_text(f"issue {ISSUE} has no thread {tid}")
    expect(reply.locator(cd("cmp-text"))).to_have_value("A reply to a thread that is gone.")

    reply.locator(cd("cmp-cancel")).click()

    expect(reply).to_have_count(0)
    assert sf.comment_tip(state.path, "issues", ISSUE) is None


# == round two: the preview of the inbox after a commit, and its failing reads


def test_the_preview_keeps_its_passage_buttons_after_a_commit_on_another_issue(server, state, tab):
    paragraph = tab.locator(cd("preview")).locator(cd("text-body")).locator("p", has_text="never reaches the thread")
    tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
    shown_in_preview(tab, INBOXED)
    expect(paragraph.locator(cd("passage-comment"))).to_have_count(1)

    moved = state.commit({f"issues/{CANCELLED}.md": CANCELLED_FILE.replace("# The badge blinks", "# The badge blinks twice")})

    expect(tab.locator(cd("inbox-row", name=CANCELLED))).to_contain_text("The badge blinks twice")
    settled(tab)
    expect(paragraph.locator(cd("passage-comment"))).to_have_count(1)
    select_words(paragraph, "never reaches the thread")
    paragraph.locator(cd("passage-comment")).click()
    passage_composer(tab).locator(cd("cmp-text")).fill("Posted on the commit the page followed.")
    passage_composer(tab).locator(cd("cmp-submit")).click()

    tid = thread_holding(tab, "Posted on the commit the page followed.").get_attribute("data-thread") or ""
    assert threads_of(state, "issues", INBOXED)[tid][0]["anchor"] == anchor(f"issues/{INBOXED}.md", (7, 7), text_at(state.path, moved, f"issues/{INBOXED}.md"))


def test_the_inbox_reads_failing_comments_once_per_poll(server, state, tab):
    server.new_comment("issues", INBOXED, "A thread read before the reads fail.")
    tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
    expect(tab.locator(cd("preview")).locator(cd("thread"))).to_have_count(1)
    tab.evaluate(TOASTS)
    reads = pf.failing(tab, reads_of(f"/api/issues/{INBOXED}/comments"), status=500, error=FAILED)
    # The reads of the comments failed so far at each answer of the watch.
    at_answer: list[int] = []
    tab.on("response", lambda answer: at_answer.append(len(reads.failed)) if urlsplit(answer.url).path == WATCH else None)

    state.commit({f"issues/{CANCELLED}.md": CANCELLED_FILE.replace("# The badge blinks", "# The badge blinks twice")})

    pumped(tab, lambda: len(reads.failed) > 0, "the refresh after the commit")
    seen = len(at_answer)
    pumped(tab, lambda: len(at_answer) >= seen + 5, "five more answers of the watch", timeout=40)
    asked = at_answer[seen + 4] - at_answer[seen]
    assert asked <= 5, f"{asked} reads of the comments over four polls"
    assert len(toasts(tab)) == 1
    assert FAILED in toasts(tab)[0]
    expect(tab.locator(cd("preview")).locator(cd("thread"))).to_have_count(1)
