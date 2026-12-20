"""Rules 491 to 500 in the page: the finder of issues in a box of a text of the state repository. Typing # where a
word starts opens a list of the issues whose name and title hold every word typed after it, an issue whose id is
those words first, then those whose id starts with them, open ones before closed ones and the newest first, at most
8; a heading, code, a # inside a word and every field that takes no Markdown open nothing. The arrows move the mark
while the focus stays in the box, Enter, Tab or a click put a link to the issue's page at the caret, and Escape, a
space, a line break or a caret that leaves closes it with the text as typed. It stands under the # and follows the
box, and a redraw, an upload and a reload lose nothing. The address of a thing's page is a link to it in every text.
Driven through the data-cd hooks on the example state, with the keys and the pointer of a reader."""

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect

import assetcases as ac
import findercases as fc
import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from coduck.issues import order
from pagefixtures import cd

LOCK = "16-a-lock-for-the-pins-file"
KEEP = "14-keep-the-pins-in-a-file"
DRAG = "36-drag-the-pins"
FOLD = "12-fold-the-feed-sections"
# The issue whose page holds the composers, itself one that #pins finds.
ISSUE = KEEP
INBOXED = "1-the-feed-forgets-its-scroll"
PROJECT = "1-the-feed"
PRODUCT = "1-coduck"
# What #pins finds in the example state: the newest open issue first, the cancelled one last.
PINS = [LOCK, KEEP, DRAG]
TITLES = {LOCK: "A lock for the pins file", KEEP: "Keep the pins in a file of the state folder", DRAG: "Drag the pins", FOLD: "Fold the sections of the feed"}
# The first paragraph of the texts a passage is commented on.
PASSAGES = {ISSUE: "One file, written under a lock.", INBOXED: "Open the feed, scroll, close it: it opens at the top.", PROJECT: "Pins, reviews and the inbox in one panel."}
SHOWN = 8
WIDTH = 360
TEXT_FIELD = 'textarea[data-cd="field"][data-field="text"]'
WHY_FIELD = 'input[data-cd="field"][data-field="why"]'
SELECTED = "(el) => [el.selectionStart, el.selectionEnd]"
LEADING_ID = re.compile(r"([a-z]*(?:0|[1-9][0-9]*))(?=-|$)")


def link(name: str) -> str:
    """The link the finder puts in for the issue, rule 498."""
    return f"[{TITLES[name]}](/issues/{name})"


# ==== the finder and the box


def finder(page: Page) -> Locator:
    return pf.menu(page, "issue-finder")


def finder_rows(page: Page) -> Locator:
    return finder(page).locator(cd("finder-row"))


def expect_finder(page: Page, names: list[str]) -> None:
    """Waits until the finder is open and shows rows of exactly these issues, in this order."""
    expect(finder(page)).to_be_visible()
    pf.expect_names(finder_rows(page), names)


def expect_no_finder(page: Page) -> None:
    expect(finder(page)).to_have_count(0)


SHOWS = """() => {
  const m = document.querySelector('[data-cd="ck-menu"][data-menu="issue-finder"]');
  return m ? [...m.querySelectorAll('[data-cd="finder-row"]')].map((el) => el.dataset.name) : null;
}"""


def shows(page: Page) -> list[str] | None:
    """The names of the rows the finder shows, none when nothing fits, None while it is closed."""
    return page.evaluate(SHOWS)


def settled(page: Page, want: list[str] | None, timeout: float = 2) -> list[str] | None:
    """What the finder shows once it shows want, or what it shows when the time runs out."""
    try:
        pf.until(lambda: shows(page) == want, timeout=timeout)
    except AssertionError:
        pass
    return shows(page)


WATCH = """() => {
  window.finderSeen = false;
  const look = () => {
    if (document.querySelector('[data-cd="ck-menu"][data-menu="issue-finder"]')) window.finderSeen = true;
  };
  look();
  new MutationObserver(look).observe(document.documentElement, { subtree: true, childList: true, attributes: true });
}"""


def watch_finder(page: Page) -> None:
    """From now on, notes whether the finder opened, however briefly."""
    page.evaluate(WATCH)


def finder_seen(page: Page) -> bool:
    return page.evaluate("() => window.finderSeen")


def caret(field: Locator) -> tuple[int, int]:
    start, end = field.evaluate(SELECTED)
    return start, end


def set_caret(field: Locator, at: int) -> None:
    field.evaluate("(el, at) => el.setSelectionRange(at, at)", at)


def type_after(field: Locator, before: str, words: str) -> None:
    """Puts before in the field, its caret at the end, and types the words there key by key."""
    field.fill(before)
    field.page.keyboard.type(words)


START = """(el, [text, at]) => {
  el.focus({ preventScroll: true });
  el.value = text;
  el.setSelectionRange(at, at);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}"""


def start(field: Locator, text: str, at: int | None = None) -> None:
    """Gives the field the focus and the text, its caret at at or at the end, without scrolling anything."""
    field.evaluate(START, [text, len(text) if at is None else at])


def comment_field(scope: Locator | Page) -> Locator:
    """The field of the composer of a new comment on the whole thing."""
    return scope.locator(cd("comments")).locator(cd("composer", thread="")).locator(cd("cmp-text"))


def issue_page(page: Page, server, name: str = ISSUE) -> Locator:
    """Opens the page of the issue and answers the field of its composer of a new comment, once drawn."""
    page.goto(server.url(f"/issues/{name}"))
    field = comment_field(page)
    expect(field).to_be_visible()
    return field


def text_editor(page: Page, server, address: str) -> Locator:
    """Opens the page and the editor of its text, and answers its field."""
    page.goto(server.url(address))
    page.locator(cd("text-edit")).first.click()
    field = page.locator(cd("text-input"))
    expect(field).to_be_visible()
    return field


def kept_words(page: Page) -> list[str]:
    """The texts the composers of comments keep for the tab."""
    return page.evaluate("() => Object.keys(sessionStorage).filter((k) => k.startsWith('coduck.comment ')).map((k) => JSON.parse(sessionStorage.getItem(k)).text)")


# ==== the order of rule 493, read from the rows the server gives


def listing(server) -> list[dict]:
    return server.get("/api/issues").expect_ok().json["issues"]


def id_of(name: str) -> str:
    found = LEADING_ID.match(name)
    return found[1] if found else name


def ranked(listed: list[dict], query: str) -> list[str]:
    """The issues rule 493 shows for the query, in their order: those whose name and title hold every word, the one
    whose id is the query, then those whose id starts with it, then the rest, each part open ones first, then the
    newest made first, then by name; at most SHOWN."""
    words = query.lower().split()
    wanted = query.strip().lower()
    fits = [row for row in listed if not row["unreadable"] and all(word in f"{row['name']} {row['title']}".lower() for word in words)]

    def part(name: str) -> int:
        ident = id_of(name)
        return 0 if ident == wanted else 1 if ident.startswith(wanted) else 2

    fits.sort(key=lambda row: order(row["name"]))
    fits.sort(key=lambda row: row["created"]["at"], reverse=True)
    fits.sort(key=lambda row: (part(row["name"]), not row["open"]))
    return [row["name"] for row in fits][:SHOWN]


# ==== where things stand on the screen

# The rectangle of the line of the character at at in the field, measured on a copy of the field's text and style.
LINE_AT = """(el, at) => {
  const style = getComputedStyle(el);
  const mirror = document.createElement("div");
  for (const name of ["boxSizing", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth", "borderStyle", "fontFamily", "fontSize", "fontWeight", "fontStyle", "letterSpacing", "lineHeight", "textTransform", "wordSpacing", "textIndent", "tabSize"]) mirror.style[name] = style[name];
  Object.assign(mirror.style, { position: "absolute", visibility: "hidden", left: "0px", top: "0px", width: `${el.offsetWidth}px`, whiteSpace: "pre-wrap", overflowWrap: "break-word" });
  mirror.textContent = el.value.slice(0, at);
  const mark = document.createElement("span");
  mark.textContent = el.value.slice(at, at + 1) || "#";
  mirror.append(mark);
  document.body.append(mirror);
  const outer = mirror.getBoundingClientRect();
  const r = mark.getBoundingClientRect();
  mirror.remove();
  const box = el.getBoundingClientRect();
  const line = parseFloat(style.lineHeight);
  const middle = box.top + (r.top + r.bottom) / 2 - outer.top - el.scrollTop;
  return { left: box.left + r.left - outer.left - el.scrollLeft, top: middle - line / 2, bottom: middle + line / 2 };
}"""


def line_at(field: Locator, at: int) -> dict:
    """Where the character at at stands: its left edge, and the top and bottom of its line."""
    return field.evaluate(LINE_AT, at)


# Words that fill the first line of the field but for room for #pins and 40 pixels.
FILLING = """(el) => {
  const style = getComputedStyle(el);
  const pen = document.createElement("canvas").getContext("2d");
  pen.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  const room = el.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - pen.measureText("#pins").width - 40;
  let text = "";
  while (pen.measureText(`${text}word `).width < room) text += "word ";
  return text;
}"""

# Scrolls the nearest ancestor of the field that scrolls by up to by pixels, down when by is positive, and answers how
# far it moved.
SCROLL_PANE = """(el, by) => {
  let pane = el.parentElement;
  while (pane && !(pane.scrollHeight > pane.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(pane).overflowY))) pane = pane.parentElement;
  pane = pane || document.scrollingElement;
  const was = pane.scrollTop;
  pane.scrollTop = was + by;
  return pane.scrollTop - was;
}"""


def beside(page: Page, field: Locator, at: int) -> bool:
    """Whether the finder stands at the character at at: its left edge under it, and just under its line or just
    above it, covering none of it."""
    found = finder(page).bounding_box()
    if found is None:
        return False
    line = line_at(field, at)
    under = -3 <= found["y"] - line["bottom"] <= 16
    above = -3 <= line["top"] - (found["y"] + found["height"]) <= 16
    return abs(found["x"] - line["left"]) <= 8 and (under or above)


# ==== the boxes of rule 491

REVIEW_BOXES = [
    "a review's thread on lines",
    "a review's thread on a file as a whole",
    "a reply in a review",
    "the conversation of a review",
    "a drafted thread changed",
    "the summary of Post all",
    "the description of a review",
    "a note of a review",
]
THING_BOXES = [
    "the text of an issue",
    "the text of a project",
    "the text of a product",
    "a new comment on an issue",
    "a reply on an issue",
    "a comment on a passage of an issue",
    "a new comment in the inbox's preview",
    "a reply in the inbox's preview",
    "a comment on a passage in the inbox's preview",
    "a new comment on a project's brief",
    "a reply on a project's brief",
    "a comment on a passage of a project's brief",
    "the text of New issue on Issues",
    "the text of an issue reported in the inbox",
    "the text of a new issue on a board",
    "the brief of New project",
    "the why of the inbox's Cancel",
]
NOT_BOXES = [
    "the editor of a file of the branch",
    "the title of an issue",
    "the search of the app bar",
    "the title of New issue",
]
WITH_A_REVIEW = {*REVIEW_BOXES, "the editor of a file of the branch"}


def comment_box(page: Page, server, case: str, threads: dict[str, str]) -> Locator:
    """Opens a composer of comments: new, a reply or on a passage, on an issue's page, in the inbox's preview or on
    a project's brief."""
    if "inbox" in case:
        page.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
        scope = page.locator(cd("preview"))
        expect(scope.locator(cd("comments"))).to_have_attribute("data-name", INBOXED)
        thing, tid = INBOXED, threads["inbox"]
    elif "project" in case:
        page.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
        scope = page.locator(cd("brief"))
        thing, tid = PROJECT, threads["project"]
    else:
        page.goto(server.url(f"/issues/{ISSUE}"))
        scope = page.locator("body")
        thing, tid = ISSUE, threads["issue"]
    if case.startswith("a new comment"):
        return comment_field(page.locator(cd("preview")) if "inbox" in case else page)
    if case.startswith("a reply"):
        thread = page.locator(cd("thread", thread=tid))
        thread.locator(cd("thread-reply")).click()
        return thread.locator(cd("composer", thread=tid)).locator(cd("cmp-text"))
    scope.locator(cd("text-body")).locator("p", has_text=PASSAGES[thing]).locator(cd("passage-comment")).click()
    return page.locator(cd("passage")).locator(cd("composer", thread="")).locator(cd("cmp-text"))


def review_box(page: Page, server, case: str, review: str, tid: str) -> Locator:
    """Opens a box of the review's page, or the editor of a file of its branch."""
    page.goto(rp.address(server, review))
    expect(rp.head(page)).to_have_attribute("data-name", review)
    calc = rp.card(page, "calc.py")
    if case == "a review's thread on lines":
        rp.tab_button(page, "files").click()
        calc.locator('[data-cd=line][data-side=new][data-line="13"]').click()
        return calc.locator(cd("composer")).first.locator("textarea")
    if case == "a review's thread on a file as a whole":
        rp.tab_button(page, "files").click()
        calc.locator(cd("file-comment")).click()
        return calc.locator(cd("composer")).first.locator("textarea")
    if case == "a reply in a review":
        rp.tab_button(page, "files").click()
        page.locator(f'[data-act=open-reply][data-id="{tid}"]').click()
        return rp.thread(calc, tid).locator("textarea")
    if case == "the conversation of a review":
        return page.locator('textarea[data-key="conv"]')
    if case == "a drafted thread changed":
        rp.tab_button(page, "files").click()
        page.locator("[data-cd=draft] [data-act=draft-edit]").first.click()
        return page.locator('textarea[data-key^="draft:"]')
    if case == "the summary of Post all":
        rp.head(page).locator(cd("post-all")).click()
        return page.locator('textarea[data-key="summary"]')
    if case == "the description of a review":
        page.locator(cd("edit-description")).click()
        return page.locator('textarea[data-key="desc"]')
    if case == "a note of a review":
        page.locator(cd("note-add")).click()
        return page.locator(cd("note-text"))
    rp.tab_button(page, "files").click()
    rp.card(page, "doc.md").locator(cd("edit-file")).click()
    return page.locator(cd("editor")).locator("textarea")


def opened_box(page: Page, server, case: str, threads: dict[str, str], review: str | None) -> Locator:
    """Opens the box, or the field that is none, on its page, and answers its field."""
    if case in WITH_A_REVIEW:
        assert review is not None
        return review_box(page, server, case, review, threads["review"])
    if case == "the text of an issue":
        return text_editor(page, server, f"/issues/{ISSUE}")
    if case == "the text of a project":
        return text_editor(page, server, f"/projects/{PROJECT}?tab=brief")
    if case == "the text of a product":
        return text_editor(page, server, f"/products/{PRODUCT}")
    if "comment" in case or "reply" in case:
        return comment_box(page, server, case, threads)
    if case in ("the text of New issue on Issues", "the title of New issue"):
        page.goto(server.url("/issues"))
        page.locator(cd("new-issue")).click()
        return pf.dialog(page, "new-issue").locator(TEXT_FIELD if case.startswith("the text") else 'input[data-cd="field"][data-field="title"]')
    if case == "the text of an issue reported in the inbox":
        page.goto(server.url("/inbox"))
        page.locator(cd("report")).click()
        return pf.dialog(page, "report").locator(TEXT_FIELD)
    if case == "the text of a new issue on a board":
        page.goto(server.url(f"/projects/{PROJECT}"))
        page.locator(cd("add-issue")).first.click()
        pf.menu(page, "add-issue").locator(cd("ck-find")).fill("A new plan for the board")
        pf.menu(page, "add-issue").locator(cd("ck-new")).click()
        return pf.dialog(page, "project-issue").locator(TEXT_FIELD)
    if case == "the brief of New project":
        page.goto(server.url("/projects"))
        page.locator(cd("new-project")).click()
        return pf.dialog(page, "new-project").locator(TEXT_FIELD)
    if case == "the why of the inbox's Cancel":
        page.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
        page.locator(cd("preview")).locator(cd("triage-cancel")).click()
        return pf.dialog(page, "cancel").locator(WHY_FIELD)
    if case == "the title of an issue":
        page.goto(server.url(f"/issues/{ISSUE}"))
        page.locator(cd("head")).locator(cd("title-edit")).click()
        return page.locator(cd("head")).locator(cd("title-input"))
    assert case == "the search of the app bar"
    page.goto(server.url(f"/issues/{ISSUE}"))
    return pf.app_bar(page).locator(cd("search"))


def made_for(case: str, repo, coduck, note, server) -> tuple[dict[str, str], str | None]:
    """The threads the boxes reply to, and the review of a box of a review, with a draft to change."""
    threads = {
        "issue": server.new_comment("issues", ISSUE, "Which file holds the pins?"),
        "inbox": server.new_comment("issues", INBOXED, "Does it forget the scroll of the inbox too?"),
        "project": server.new_comment("projects", PROJECT, "Which issues come first?"),
    }
    if case not in WITH_A_REVIEW:
        return threads, None
    review = rp.opened(coduck, repo.worktree, note)
    threads["review"] = server.new_thread(review, path="calc.py", side="new", lines=(13, 13), commit=g.head(repo.worktree), body="Refuse an empty list?")
    server.act_ok(review, "scratch", "thread", anchor=server.anchor("doc.md", "new", (21, 21), g.head(repo.worktree)), body="A draft to change.")
    return threads, review


# ==== rule 491: the boxes


@pytest.mark.parametrize("case", REVIEW_BOXES + THING_BOXES + NOT_BOXES)
def test_the_finder_opens_in_every_box_and_in_no_other_field(case, repo, coduck, note, server, example_state, tab):
    threads, review = made_for(case, repo, coduck, note, server)
    if case in NOT_BOXES:
        # The finder works on this state, so that its absence below is the field's.
        type_after(issue_page(tab, server), "See ", "#pins")
        expect_finder(tab, PINS)

    field = opened_box(tab, server, case, threads, review)
    expect(field).to_be_visible()
    type_after(field, "See ", "#pins")

    expect(field).to_have_value("See #pins")
    if case in NOT_BOXES:
        tab.wait_for_timeout(500)
        expect_no_finder(tab)
        expect(tab.locator(cd("finder-row"))).to_have_count(0)
    else:
        expect_finder(tab, PINS)
        expect(field).to_be_focused()
        assert caret(field) == (len("See #pins"), len("See #pins"))


# ==== rule 492: where it opens


def test_the_finder_opens_on_a_hash_at_the_start_of_a_word(server, example_state, tab):
    listed = listing(server)
    field = issue_page(tab, server)
    type_after(field, "See ", "#")
    expect_finder(tab, ranked(listed, ""))
    wrong: dict[str, tuple[str, list[str] | None]] = {}

    for case, before, after, query in fc.TRIGGERS:
        field.fill("")
        field.fill(before[:-1] + after)
        set_caret(field, len(before) - 1)
        if before[-1] == "\n":
            tab.keyboard.insert_text("\n")
        else:
            tab.keyboard.type(before[-1])
        want = None if query is None else ranked(listed, query)
        tab.wait_for_timeout(150)
        found = settled(tab, want)
        if found != want or field.input_value() != before + after:
            wrong[case] = (field.input_value(), found)

    assert wrong == {}


def test_a_heading_opens_nothing(server, example_state, tab):
    field = issue_page(tab, server)
    typed = "# The plan\n\n## Steps\n\n   ### Three spaces in\nA line.\n#"
    field.focus()
    watch_finder(tab)

    tab.keyboard.type(typed)
    tab.wait_for_timeout(300)

    assert not finder_seen(tab)
    expect(field).to_have_value(typed)

    tab.keyboard.type("12")

    expect_finder(tab, [FOLD])
    expect(field).to_have_value(typed + "12")


def test_code_opens_nothing(server, example_state, tab):
    field = issue_page(tab, server)
    typed = "Run `git log #12` to see.\n\n```\n#12 stays a comment\n# and so does this\n```\n\n~~~\nSee #12\n~~~\n"
    field.focus()
    watch_finder(tab)

    tab.keyboard.type(typed)
    tab.wait_for_timeout(300)

    assert not finder_seen(tab)
    expect(field).to_have_value(typed)

    tab.keyboard.type("#12")

    expect_finder(tab, [FOLD])
    expect(field).to_have_value(typed + "#12")


# ==== rule 493: what it searches, and in which order


def test_the_finder_filters_by_every_word_in_the_name_and_title(server, example_state, tab):
    field = issue_page(tab, server)
    asked = rp.requests(tab)

    for words, names in (
        ("#pins file", [LOCK, KEEP]),
        ("#FILE PINS", [LOCK, KEEP]),
        ("#lock pins", [LOCK]),
        # Every issue the page reads: the inbox's, a cancelled one, and by a word of the name or of the title alone.
        ("#forgets", [INBOXED]),
        ("#badge", ["38-the-old-badge"]),
        ("#12-fold", [FOLD]),
        ("#problem", ["4-the-cog-counts-twice"]),
    ):
        type_after(field, "See ", words)
        expect_finder(tab, names)

    assert [path for path in asked if path.startswith("/api/search")] == []
    assert len([path for path in asked if path == "/api/issues"]) <= 1


def test_an_issue_whose_id_is_the_query_comes_first(server, example_state, tab):
    field = issue_page(tab, server)

    type_after(field, "See ", "#1")

    # Issue 1 is the oldest; then 10 to 19, whose ids start with 1; 21 and 31, which hold a 1 elsewhere, after them.
    expect_finder(tab, [INBOXED, "19-move-the-cog", "18-a-label-nobody-offers", "17-write-the-readme-of-duckling", LOCK, "15-search-titles-and-names", KEEP, "13-count-the-folded-rows"])
    expect(finder_rows(tab)).to_have_count(SHOWN)

    type_after(field, "See ", "#3")

    # 30 to 38 are closed and still come before 13 and 23, which are open but whose ids do not start with 3.
    expect_finder(tab, ["3-search-misses-capitals", "39-links-in-the-text", "38-the-old-badge", "37-a-second-cog", DRAG, "35-keep-a-database", "34-a-search-index", "33-the-feed-button"])


def test_open_issues_come_before_closed_ones_and_the_newest_first(server, example_state, tab):
    field = issue_page(tab, server)

    type_after(field, "See ", "#keep")

    # The cancelled one is the newer of the two.
    expect_finder(tab, [KEEP, "35-keep-a-database"])

    type_after(field, "See ", "#the feed")

    expect_finder(tab, ["23-the-server-answers-the-feed", FOLD, INBOXED, "33-the-feed-button"])

    type_after(field, "See ", "#")

    expect_finder(tab, ["39-links-in-the-text", "28-children-loop-b", "27-children-loop-a", "26-keys-for-the-board", "25-a-dark-theme", "24-show-the-names-of-reviews", "23-the-server-answers-the-feed", "22-draw-the-board"])


# ==== rule 494: what a row shows


TITLED = "40-one-file-for-the-pins"
LONG_TITLE = "Keep the pins of every project, every view and every star in one file that the server writes under a lock"

# The colour and the opacity the reader sees the title of the row in.
LOOK = """(row, title) => {
  const walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
  let node = walker.nextNode();
  while (node && !node.nodeValue.includes(title)) node = walker.nextNode();
  const el = node ? node.parentElement : row;
  let opacity = 1;
  for (let at = el; at; at = at.parentElement) opacity *= Number(getComputedStyle(at).opacity);
  return [getComputedStyle(el).color, opacity];
}"""


def test_a_row_shows_the_state_the_title_and_the_id(server, example_state, tab):
    example_state.commit({f"issues/{TITLED}.md": sf.issue(LONG_TITLE, state="todo")})
    field = issue_page(tab, server)

    type_after(field, "See ", "#pins")

    expect_finder(tab, [TITLED, *PINS])
    rows = finder_rows(tab)
    pf.expect_attrs(rows, "aria-selected", ["true", "false", "false", "false"])
    pf.expect_attrs(rows.locator(".ck-dot"), "title", ["todo", "in progress", "todo", "cancelled"])
    assert pf.texts(rows.locator(cd("num"))) == ["40", "16", "14", "36"]
    for name in PINS:
        expect(finder(tab).locator(cd("finder-row", name=name))).to_contain_text(TITLES[name])
    long = finder(tab).locator(cd("finder-row", name=TITLED))
    expect(long).to_contain_text(LONG_TITLE[:30])
    # One line each, the long title cut at its end so that the row stays in the finder and its id shows.
    heights = [box["height"] for box in rows.evaluate_all("(found) => found.map((el) => el.getBoundingClientRect().toJSON())")]
    assert max(heights) - min(heights) <= 1
    popover, row, ident = rp.box(finder(tab)), rp.box(long), rp.box(long.locator(cd("num")))
    assert row["x"] + row["width"] <= popover["x"] + popover["width"] + 0.5
    assert row["x"] <= ident["x"] and ident["x"] + ident["width"] <= row["x"] + row["width"] + 0.5
    closed = finder(tab).locator(cd("finder-row", name=DRAG)).evaluate(LOOK, TITLES[DRAG])
    opened = finder(tab).locator(cd("finder-row", name=LOCK)).evaluate(LOOK, TITLES[LOCK])
    assert closed != opened, "a closed issue's row looks as an open one's"


def is_issues_read(method: str, url: str) -> bool:
    return method == "GET" and urlsplit(url).path == "/api/issues"


def test_the_finder_says_when_nothing_fits(server, example_state, tab):
    field = issue_page(tab, server)
    # A change of main drops the issues the page read; its read of them again is held, and the finder's first read,
    # which is that one, waits with it.
    reads = pf.hold(tab, is_issues_read, count=1_000)
    example_state.commit({"issues/40-pins-written-meanwhile.md": sf.issue("Pins written meanwhile", state="todo")})
    rp.pumped(tab, lambda: reads.seen >= 1, timeout=15, what="the issues read again after the change of main")

    type_after(field, "See ", "#pins")

    expect(finder(tab).locator(cd("finder-reading"))).to_contain_text("Reading the issues")
    expect(finder_rows(tab)).to_have_count(0)

    reads.release()

    expect_finder(tab, ["40-pins-written-meanwhile", *PINS])
    expect(finder(tab).locator(cd("finder-reading"))).to_have_count(0)

    type_after(field, "See ", "#zzz")

    expect(finder(tab).locator(cd("finder-none"))).to_have_text("No issue has these words.")
    expect(finder_rows(tab)).to_have_count(0)

    for _ in "zzz":
        tab.keyboard.press("Backspace")

    expect(finder_rows(tab)).to_have_count(SHOWN)
    expect(finder(tab).locator(cd("finder-none"))).to_have_count(0)

    # A first read of the finder that fails, on a page that has read the issues before main moved.
    field = issue_page(tab, server)
    failing = pf.failing(tab, is_issues_read)
    example_state.commit({"issues/41-pins-written-later.md": sf.issue("Pins written later", state="todo")})
    rp.pumped(tab, lambda: len(failing.failed) >= 1, timeout=15, what="the issues read again and refused")

    type_after(field, "See ", "#pins")

    expect(finder(tab)).to_contain_text("the state repository could not be read")
    expect(finder_rows(tab)).to_have_count(0)

    tab.keyboard.type("x")

    expect(field).to_have_value("See #pinsx")
    expect(field).to_be_focused()
    failing.on = False


# ==== rule 495: the keys and the pointer


def test_arrows_move_and_enter_or_tab_chooses_with_the_focus_in_the_box(server, example_state, tab):
    field = issue_page(tab, server)
    sent = rp.writes(tab)
    field.fill("See \nThe second line.")
    set_caret(field, len("See "))

    tab.keyboard.type("#pins")

    expect_finder(tab, PINS)
    pf.expect_attrs(finder_rows(tab), "aria-selected", ["true", "false", "false"])

    tab.keyboard.press("ArrowDown")

    pf.expect_attrs(finder_rows(tab), "aria-selected", ["false", "true", "false"])
    assert caret(field) == (len("See #pins"), len("See #pins"))
    expect(field).to_be_focused()

    tab.keyboard.press("ArrowDown")

    pf.expect_attrs(finder_rows(tab), "aria-selected", ["false", "false", "true"])

    tab.keyboard.press("ArrowUp")

    pf.expect_attrs(finder_rows(tab), "aria-selected", ["false", "true", "false"])
    assert caret(field) == (len("See #pins"), len("See #pins"))
    expect(field).to_have_value("See #pins\nThe second line.")

    tab.keyboard.press("Enter")

    expect(field).to_have_value(f"See {link(KEEP)}\nThe second line.")
    expect_no_finder(tab)
    expect(field).to_be_focused()
    assert caret(field) == (len(f"See {link(KEEP)}"), len(f"See {link(KEEP)}"))

    tab.keyboard.type(" and #lock")
    expect_finder(tab, [LOCK])
    tab.keyboard.press("Tab")

    expect(field).to_have_value(f"See {link(KEEP)} and {link(LOCK)}\nThe second line.")
    expect_no_finder(tab)
    expect(field).to_be_focused()

    # Enter in the inbox's Why cancels the issue, but not while the finder has it.
    tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
    tab.locator(cd("preview")).locator(cd("triage-cancel")).click()
    why = pf.dialog(tab, "cancel").locator(WHY_FIELD)
    type_after(why, "A duplicate of ", "#lock")
    expect_finder(tab, [LOCK])

    tab.keyboard.press("Enter")

    expect(why).to_have_value(f"A duplicate of {link(LOCK)}")
    expect(why).to_be_focused()
    expect(pf.dialog(tab, "cancel")).to_be_visible()
    tab.wait_for_timeout(300)
    assert sent == []
    assert pf.file_at(example_state, f"issues/{INBOXED}.md") == next(issue.file for issue in pf.ISSUES if issue.name == INBOXED)


def test_ctrl_enter_posts_the_text_as_typed(server, example_state, tab):
    field = issue_page(tab, server)
    type_after(field, "Look at ", "#pins")
    expect_finder(tab, PINS)
    # The post is held, so that the composer keeps its words while the finder is seen to close.
    post = rp.held(tab, "POST", f"/api/issues/{ISSUE}/comments")

    field.press("Control+Enter")

    rp.pumped(tab, lambda: post.seen == 1, what="the post sent")
    expect_no_finder(tab)
    expect(field).to_have_value("Look at #pins")
    sent = post.routes[0].request.post_data_json
    assert sent is not None and sent["body"] == "Look at #pins"

    post.release()

    expect(comment_field(tab)).to_have_value("")
    expect(tab.locator(cd("comments")).locator(cd("thread"), has_text="Look at #pins")).to_have_count(1)
    expect_no_finder(tab)
    sf.thread_with(sf.comment_threads(example_state.path, "issues", ISSUE), "Look at #pins")


def test_a_click_on_a_row_chooses_it(server, example_state, tab):
    field = issue_page(tab, server)
    type_after(field, "See ", "#pins")
    expect_finder(tab, PINS)
    row = rp.box(finder(tab).locator(cd("finder-row", name=DRAG)))

    tab.mouse.move(row["x"] + row["width"] / 2, row["y"] + row["height"] / 2)
    tab.mouse.down()

    expect(field).to_be_focused()
    expect(finder(tab)).to_be_visible()

    tab.mouse.up()

    expect(field).to_have_value(f"See {link(DRAG)}")
    expect(field).to_be_focused()
    expect_no_finder(tab)
    assert caret(field) == (len(f"See {link(DRAG)}"), len(f"See {link(DRAG)}"))


# ==== rule 496: when it closes, and what it leaves

ESCAPES = ["a review's composer", "the note's dialog", "the dialog New issue"]


@pytest.mark.parametrize("place", ESCAPES)
def test_escape_closes_the_finder_alone_and_leaves_the_text(place, repo, coduck, note, server, example_state, tab):
    if place == "the dialog New issue":
        tab.goto(server.url("/issues"))
        tab.locator(cd("new-issue")).click()
        around = pf.dialog(tab, "new-issue")
        field = around.locator(TEXT_FIELD)
    else:
        review = rp.opened(coduck, repo.worktree, note)
        tab.goto(rp.address(server, review))
        expect(rp.head(tab)).to_have_attribute("data-name", review)
        if place == "the note's dialog":
            tab.locator(cd("note-add")).click()
            around = tab.locator(cd("note-editor"))
            field = tab.locator(cd("note-text"))
        else:
            around = tab.locator('[data-cd=composer][data-key="conv"]')
            field = around.locator("textarea")
    type_after(field, "See ", "#pins")
    expect_finder(tab, PINS)

    tab.keyboard.press("Escape")

    expect_no_finder(tab)
    expect(around).to_be_visible()
    expect(field).to_have_value("See #pins")
    expect(field).to_be_focused()
    assert caret(field) == (len("See #pins"), len("See #pins"))


def test_a_space_after_the_hash_or_after_words_that_fit_nothing_closes_it(server, example_state, tab):
    field = issue_page(tab, server)
    type_after(field, "See ", "#")
    expect_finder(tab, ranked(listing(server), ""))

    tab.keyboard.type(" ")

    expect_no_finder(tab)
    expect(field).to_have_value("See # ")

    tab.keyboard.type("#zzz")
    expect(finder(tab).locator(cd("finder-none"))).to_be_visible()
    tab.keyboard.type(" ")

    expect_no_finder(tab)
    expect(field).to_have_value("See # #zzz ")

    tab.keyboard.type("#pins")
    expect_finder(tab, PINS)
    tab.keyboard.type(" ")

    # A space after words that fit is part of the query.
    expect_finder(tab, PINS)

    tab.keyboard.type("file")

    expect_finder(tab, [LOCK, KEEP])

    for _ in "pins file":
        tab.keyboard.press("Backspace")

    expect_finder(tab, ranked(listing(server), ""))
    expect(field).to_have_value("See # #zzz #")

    tab.keyboard.press("Backspace")

    expect_no_finder(tab)
    expect(field).to_have_value("See # #zzz ")

    tab.keyboard.type("#pins")
    expect_finder(tab, PINS)
    tab.keyboard.insert_text("\n")

    expect_no_finder(tab)
    expect(field).to_have_value("See # #zzz #pins\n")


def test_moving_the_caret_away_closes_it(server, example_state, tab):
    field = issue_page(tab, server)
    type_after(field, "Before.", " See #pins")
    expect_finder(tab, PINS)

    tab.keyboard.press("ArrowLeft")

    # The caret is still in the query.
    expect(finder(tab)).to_be_visible()

    tab.keyboard.press(pf.HOME)

    expect_no_finder(tab)

    tab.keyboard.press(pf.END)
    tab.wait_for_timeout(300)

    # Moving back to the # opens nothing; typing does.
    expect_no_finder(tab)

    tab.keyboard.type(" #lock")
    expect_finder(tab, [LOCK])
    tab.keyboard.press("Shift+ArrowLeft")

    expect_no_finder(tab)

    tab.keyboard.press(pf.END)
    tab.keyboard.type(" #keep")
    expect_finder(tab, [KEEP, "35-keep-a-database"])
    box = rp.box(field)
    tab.mouse.click(box["x"] + 14, box["y"] + 14)

    expect_no_finder(tab)

    tab.keyboard.press(pf.END)
    tab.keyboard.type(" #drag")
    expect_finder(tab, [DRAG])
    set_caret(field, 0)

    expect_no_finder(tab)

    tab.keyboard.press(pf.END)
    tab.keyboard.type(" #sections")
    expect_finder(tab, [FOLD])
    tab.locator(cd("comments")).locator(cd("comments-head")).click()

    expect_no_finder(tab)
    expect(field).to_have_value("Before. See #pins #lock #keep #drag #sections")


# ==== rule 497: where it stands


def test_the_finder_stands_under_the_hash_and_above_the_line_at_the_foot_of_the_window(server, example_state, tab):
    field = issue_page(tab, server)
    start(field, "See ")
    tab.keyboard.type("#pins")
    expect_finder(tab, PINS)

    popover, hash_ = rp.box(finder(tab)), line_at(field, len("See "))

    assert abs(popover["width"] - WIDTH) <= 1
    assert abs(popover["x"] - hash_["left"]) <= 8
    assert hash_["bottom"] - 3 <= popover["y"] <= hash_["bottom"] + 16

    # A # near the right edge of a narrow window.
    tab.set_viewport_size({"width": 800, "height": 900})
    field = issue_page(tab, server)
    words = field.evaluate(FILLING)
    start(field, words)
    tab.keyboard.type("#pins")
    expect_finder(tab, PINS)

    popover, hash_ = rp.box(finder(tab)), line_at(field, len(words))

    assert abs(hash_["top"] - line_at(field, 0)["top"]) <= 1, "the words fill more than the first line"
    assert hash_["left"] + WIDTH > 800, "the # leaves room for the finder at its right"
    assert popover["x"] + popover["width"] <= 800 + 0.5
    assert popover["x"] < hash_["left"]
    assert hash_["bottom"] - 3 <= popover["y"] <= hash_["bottom"] + 16

    # A line at the foot of a low window.
    tab.set_viewport_size({"width": 1400, "height": 600})
    field = issue_page(tab, server)
    start(field, "See ")
    tab.keyboard.type("#pins")
    expect_finder(tab, PINS)

    popover, hash_ = rp.box(finder(tab)), line_at(field, len("See "))

    assert 600 - hash_["bottom"] < popover["height"], "the window has room under the line"
    assert abs(popover["x"] - hash_["left"]) <= 8
    assert hash_["top"] - 16 <= popover["y"] + popover["height"] <= hash_["top"] + 3
    assert popover["y"] >= 0


LINES = "".join(f"Line {n}.\n" for n in range(1, 11))


def test_the_finder_follows_the_box_when_it_scrolls(server, example_state, tab):
    for n in range(1, 5):
        server.new_comment("issues", ISSUE, f"Comment {n}, which makes the page longer than the window.")
    tab.set_viewport_size({"width": 1400, "height": 600})
    field = issue_page(tab, server)
    field.evaluate("(el) => el.scrollIntoView({ block: 'center' })")
    start(field, "See ")
    tab.keyboard.type("#pins")
    expect_finder(tab, PINS)
    assert beside(tab, field, len("See "))

    moved = field.evaluate(SCROLL_PANE, -40)

    assert moved <= -10, "the pane around the box does not scroll"
    pf.until(lambda: beside(tab, field, len("See ")), what="the finder at its # after the pane scrolled")

    # The # on the fifth of ten lines, in the middle of a box that shows three.
    at = LINES.index("Line 6.") - 1
    start(field, LINES, at)
    field.evaluate("(el) => { el.scrollTop = 67; }")
    tab.keyboard.type(" #pins")
    expect_finder(tab, PINS)
    assert beside(tab, field, at + 1)

    field.evaluate("(el) => { el.scrollTop += 11; }")

    pf.until(lambda: beside(tab, field, at + 1), what="the finder at its # after the box scrolled")


# ==== rule 498: what choosing inserts


def test_choosing_inserts_a_link_to_the_issues_page_and_keeps_the_caret_after_it(server, example_state, tab):
    field = text_editor(tab, server, f"/issues/{ISSUE}")
    text = field.input_value()
    field.fill(f"{text}\n\nBefore  and after.")
    set_caret(field, len(f"{text}\n\nBefore "))
    tab.keyboard.type("#pins")
    expect_finder(tab, PINS)

    tab.keyboard.press("Enter")

    expect(field).to_have_value(f"{text}\n\nBefore {link(LOCK)} and after.")
    assert caret(field) == (len(f"{text}\n\nBefore {link(LOCK)}"), len(f"{text}\n\nBefore {link(LOCK)}"))
    expect(field).to_be_focused()
    expect_no_finder(tab)
    # The box's state follows the text put in, as it follows typing.
    expect(tab.locator(cd("text-preview")).locator(cd("thing-link", kind="issue", name=LOCK))).to_have_text(TITLES[LOCK])

    tab.keyboard.type("!")

    expect(field).to_have_value(f"{text}\n\nBefore {link(LOCK)}! and after.")

    tab.locator(cd("text-save")).click()

    pf.until(lambda: f"Before {link(LOCK)}! and after." in pf.file_at(example_state, f"issues/{ISSUE}.md"), what="the text with the link saved")


BRACKETS = "40-the-draft-label"
BRACKETS_TITLE = "The [draft] label and a back\\slash"


def test_a_title_with_brackets_is_escaped(server, example_state, tab):
    example_state.commit({f"issues/{BRACKETS}.md": sf.issue(BRACKETS_TITLE, state="todo")})
    assert {row["name"]: row["title"] for row in listing(server)}[BRACKETS] == BRACKETS_TITLE
    field = issue_page(tab, server)
    type_after(field, "See ", "#draft label")
    expect_finder(tab, [BRACKETS])

    tab.keyboard.press("Enter")

    expect(field).to_have_value("See [The \\[draft\\] label and a back\\\\slash](/issues/40-the-draft-label)")

    tab.locator(cd("comments")).locator(cd("composer", thread="")).locator(cd("cmp-submit")).click()

    posted = tab.locator(cd("comments")).locator(cd("thread")).locator(cd("thing-link", kind="issue", name=BRACKETS))
    expect(posted).to_have_text(BRACKETS_TITLE)
    expect(posted).to_have_attribute("href", f"/issues/{BRACKETS}")


def test_the_inserted_link_is_kept_through_a_reload_of_a_comment_composer(server, example_state, tab):
    field = issue_page(tab, server)
    type_after(field, "See ", "#pins")
    expect_finder(tab, PINS)
    tab.keyboard.press("ArrowDown")

    tab.keyboard.press("Enter")

    expect(field).to_have_value(f"See {link(KEEP)}")
    pf.until(lambda: kept_words(tab) == [f"See {link(KEEP)}"], what="the composer's kept words holding the link")

    tab.reload()

    expect(comment_field(tab)).to_have_value(f"See {link(KEEP)}")


# ==== rule 499: the address of a thing's page is a link in every text

LINKED = "40-links-to-pages"
LINKS = f"See [the lock](/issues/{LOCK}), [the feed](/projects/{PROJECT}) and [CoDuck](/products/{PRODUCT})."


def test_a_link_to_an_issues_address_opens_its_page_from_an_issues_text_and_comments(server, example_state, tab):
    example_state.commit({f"issues/{LINKED}.md": sf.issue("Links to pages", state="todo", text=LINKS)})
    server.new_comment("issues", LINKED, f"And [the lock again](/issues/{LOCK}).")
    tab.goto(server.url(f"/issues/{LINKED}"))
    body = tab.locator(cd("text-body")).first

    for kind, name, words in (("issue", LOCK, "the lock"), ("project", PROJECT, "the feed"), ("product", PRODUCT, "CoDuck")):
        found = body.locator(cd("thing-link", kind=kind, name=name))
        expect(found).to_have_text(words)
        expect(found).to_have_attribute("href", f"/{kind}s/{name}")
        assert found.get_attribute("target") is None

    body.locator(cd("thing-link", kind="issue", name=LOCK)).click()

    tab.wait_for_url(server.url(f"/issues/{LOCK}"))
    expect(tab.locator(cd("head")).locator(cd("title"))).to_have_text(TITLES[LOCK])

    tab.goto(server.url(f"/issues/{LINKED}"))
    commented = tab.locator(cd("comments")).locator(cd("thing-link", kind="issue", name=LOCK))
    expect(commented).to_have_text("the lock again")
    assert commented.get_attribute("target") is None

    commented.click()

    tab.wait_for_url(server.url(f"/issues/{LOCK}"))


def test_a_link_to_an_issues_address_opens_its_page_in_a_new_tab_from_a_review(repo, coduck, note, server, example_state, tab):
    review = rp.opened(coduck, repo.worktree, note, f"# Keep the pins\n\nThe work of [the lock](/issues/{LOCK}).\n")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"It needs [the lock first](/issues/{LOCK})."))
    tab.goto(rp.address(server, review))
    described = tab.locator(".desc-inner").locator(cd("thing-link", kind="issue", name=LOCK))
    replied = rp.conversation(tab).locator(cd("thing-link", kind="issue", name=LOCK))

    expect(described).to_have_text("the lock")
    expect(replied).to_have_text("the lock first")
    for found in (described, replied):
        expect(found).to_have_attribute("href", f"/issues/{LOCK}")
        expect(found).to_have_attribute("target", "_blank")

    for found in (described, replied):
        with tab.context.expect_page() as opening:
            found.click()
        page = opening.value
        page.wait_for_url(server.url(f"/issues/{LOCK}"))
        page.close()

    expect(rp.head(tab)).to_have_attribute("data-name", review)


# ==== rule 500: the text and the focus are never lost

REDRAWS = ["a review's composer", "a comment composer of the inbox"]


@pytest.mark.parametrize("place", REDRAWS)
def test_a_reply_by_the_command_keeps_the_finder_open_with_its_rows(place, repo, coduck, note, server, example_state, tab, tmp_path):
    if place == "a review's composer":
        review = rp.opened(coduck, repo.worktree, note)
        tab.goto(rp.address(server, review))
        expect(rp.head(tab)).to_have_attribute("data-name", review)
        field = tab.locator('textarea[data-key="conv"]')
        shown = rp.conversation(tab)
    else:
        tab.goto(server.url(f"/inbox?group=off&issue={INBOXED}"))
        shown = tab.locator(cd("preview")).locator(cd("comments"))
        expect(shown).to_have_attribute("data-name", INBOXED)
        field = comment_field(tab.locator(cd("preview")))
    type_after(field, "See ", "#pins")
    expect_finder(tab, PINS)

    if place == "a review's composer":
        coduck.ok(repo.worktree, "review", "reply", "conversation", note("An answer that arrives while the reviewer types."))
    else:
        coduck.ok(tmp_path, "issue", "comment", INBOXED, note("An answer that arrives while the reviewer types."))

    expect(shown).to_contain_text("An answer that arrives while the reviewer types.")
    tab.wait_for_timeout(300)
    expect_finder(tab, PINS)
    expect(field).to_have_value("See #pins")
    expect(field).to_be_focused()
    assert caret(field) == (len("See #pins"), len("See #pins"))

    tab.keyboard.press("Enter")

    expect(field).to_have_value(f"See {link(LOCK)}")
    expect_no_finder(tab)


def test_the_finder_never_changes_what_is_typed_but_on_a_choice(server, example_state, tab):
    tid = server.new_comment("issues", ISSUE, "Which file holds the pins?")
    field = issue_page(tab, server)
    sent = rp.writes(tab)
    typed = "One #pins"
    type_after(field, "", typed)
    expect_finder(tab, PINS)
    tab.keyboard.press("ArrowDown")
    tab.keyboard.press("Escape")
    tab.keyboard.type(" two #zzz ")
    tab.keyboard.type("#lock")
    expect_finder(tab, [LOCK])
    tab.keyboard.press(pf.HOME)
    tab.keyboard.press(pf.END)

    expect(field).to_have_value("One #pins two #zzz #lock")
    expect_no_finder(tab)
    tab.wait_for_timeout(300)
    assert sent == []

    # An upload under way at the end of the text, then a choice after it.
    upload = rp.held(tab, "POST", f"/api/issues/{ISSUE}/assets")
    field.evaluate(PASTE, ["notes.txt", "text/plain", "Notes taken while the board was slow.\n"])
    placeholder = "![Uploading notes.txt…]()"
    expect(field).to_have_value(f"One #pins two #zzz #lock\n{placeholder}")
    rp.pumped(tab, lambda: upload.seen >= 1, what="the upload sent")
    tab.keyboard.type(" and #pins")
    expect_finder(tab, PINS)

    tab.keyboard.press("Enter")

    expect(field).to_have_value(f"One #pins two #zzz #lock\n{placeholder} and {link(LOCK)}")
    expect(field).to_be_focused()

    upload.release()

    expect(field).to_have_value(f"One #pins two #zzz #lock\n{ac.markdown('issues', ISSUE, 'notes.txt')} and {link(LOCK)}")
    expect(field).to_be_focused()
    assert sent == [("POST", f"/api/issues/{ISSUE}/assets")]

    # An upload that lands in another box while the finder is open leaves it open, and the text as typed.
    thread = tab.locator(cd("thread", thread=tid))
    thread.locator(cd("thread-reply")).click()
    reply = thread.locator(cd("composer", thread=tid)).locator(cd("cmp-text"))
    other = rp.held(tab, "POST", f"/api/issues/{ISSUE}/assets")
    reply.evaluate(PASTE, ["plan.txt", "text/plain", "A plan for the pins.\n"])
    rp.pumped(tab, lambda: other.seen >= 1, what="the upload in the reply sent")
    field.focus()
    set_caret(field, len(field.input_value()))
    tab.keyboard.type(" #drag")
    expect_finder(tab, [DRAG])

    other.release()

    expect(reply).to_have_value(ac.markdown("issues", ISSUE, "plan.txt"))
    tab.wait_for_timeout(300)
    expect_finder(tab, [DRAG])
    expect(field).to_be_focused()
    expect(field).to_have_value(f"One #pins two #zzz #lock\n{ac.markdown('issues', ISSUE, 'notes.txt')} and {link(LOCK)} #drag")

    tab.keyboard.press("Enter")

    expect(field).to_have_value(f"One #pins two #zzz #lock\n{ac.markdown('issues', ISSUE, 'notes.txt')} and {link(LOCK)} {link(DRAG)}")
    assert sent == [("POST", f"/api/issues/{ISSUE}/assets")] * 2


PASTE = """(el, [name, type, text]) => {
  const data = new DataTransfer();
  data.items.add(new File([text], name, { type }));
  el.focus();
  el.setSelectionRange(el.value.length, el.value.length);
  el.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
}"""
