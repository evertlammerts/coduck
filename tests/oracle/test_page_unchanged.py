"""Rules 88 and 89 in the page: a file at the head of the branch that the review does not change has a card of its
own when it holds a thread, a drafted thread or a pending edit, with its threads on their lines, the lines around them
and the folds of rules 65 and 66, and the tree shows a balloon with the number of threads of every file that holds
them. Driven through the data-cd hooks."""

import re

import pytest
from playwright.sync_api import expect, sync_playwright
from test_page_folds import CONTROLS, LAYOUT, ROW_ABOVE, numbered
from test_page_places import BLOCK_ABOVE

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st

expect.set_options(timeout=10_000)

PATHS = "(els) => els.map((el) => el.dataset.path)"
COLLAPSED = re.compile(r"\bcollapsed\b")
KEPT_MD = "# Kept guide\n\nThe first paragraph\nruns over two lines.\n\n```sql run\nSELECT 42 AS answer;\n```\n\nThe last line.\n"


@pytest.fixture
def name(repo, coduck, note):
    """The name of the review of the demo branch, opened before the browser starts."""
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def page(name):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield page
            assert errors == []
        finally:
            browser.close()


def kept(repo, files) -> str:
    """Commits the files on main and merges main into the branch, so that the review does not change them, and
    returns the branch head."""
    g.commit_on_main(repo, files, "Add files both sides keep")
    return g.merge_into_branch(repo.worktree, "main")


def open_files(page, server, name) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()


def card(page, path: str):
    return page.locator(f'[data-cd=file][data-path="{path}"]')


def thread(scope, tid: str):
    return scope.locator(f'[data-cd=thread][data-thread="{tid}"]')


def number(scope, line: int):
    return scope.locator(f'[data-cd=line][data-side=new][data-line="{line}"]')


def show_all(scope):
    return scope.locator("[data-cd=fold] [data-cd=fold-all]")


def fold(scope, hidden: int):
    return scope.locator(f'[data-cd=fold][data-hidden="{hidden}"]')


def layout(scope) -> list:
    return scope.evaluate(LAYOUT)


def unchanged_head(scope):
    return scope.locator(".card-head [data-cd=unchanged]")


def files_count(page):
    return page.locator("[data-cd=tab][data-tab=files] .cnt")


def test_an_unchanged_file_with_a_thread_has_a_card_with_the_lines_around_it(repo, server, name, page):
    head = kept(repo, {"same.txt": numbered(20)})
    tid = server.new_thread(name, path="same.txt", side="new", lines=(8, 9), commit=head, body="On a file outside the changes.")
    kept(repo, {"same.txt": "Line 0.\n" + numbered(20)})
    page.goto(server.url(f"/reviews/{name}"))
    expect(page.locator("[data-cd=review-facts]")).to_contain_text("3 files changed")
    expect(page.locator(".ov-side .s-file")).to_have_count(3)

    page.locator("[data-cd=tab][data-tab=files]").click()

    same = card(page, "same.txt")
    expect(unchanged_head(same)).to_have_count(1)
    expect(same.locator(".card-head")).to_contain_text("Not changed")
    expect(thread(same, tid).locator("[data-cd=thread-lines]")).to_have_text("Lines 9 to 10")
    assert layout(same) == ["Show all 5 lines", [6, 13], "Show all 8 lines"]
    assert thread(same, tid).evaluate(ROW_ABOVE) == 10
    expect(files_count(page)).to_have_text("3")


def test_threads_far_apart_in_an_unchanged_file_have_their_windows_and_folds_between(repo, server, name, page):
    head = kept(repo, {"long.txt": numbered(100)})
    for line in (10, 90):
        server.new_thread(name, path="long.txt", side="new", lines=(line, line), commit=head, body=f"On line {line}.")
    open_files(page, server, name)
    long = card(page, "long.txt")
    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 73 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", [7, 13], "Show all 73 lines", [87, 93], "Show all 7 lines"]
    assert long.evaluate(CONTROLS) == [
        [6, "fold-all: Show all 6 lines"],
        [73, "fold-down: Show lines 14 to 33", "fold-all: Show all 73 lines", "fold-up: Show lines 67 to 86"],
        [7, "fold-all: Show all 7 lines"],
    ]

    fold(long, 73).locator("[data-cd=fold-down]").click()

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 53 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", [7, 33], "Show all 53 lines", [87, 93], "Show all 7 lines"]

    fold(long, 53).locator("[data-cd=fold-all]").click()

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", [7, 93], "Show all 7 lines"]


def test_an_outdated_thread_in_an_unchanged_file_sits_at_its_place_or_on_top(repo, server, name, page):
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    on_doc = server.new_thread(name, path="doc.md", side="old", lines=(removed, removed), commit=g.merge_base(repo.root, "main", "feature"), body="Why drop this?")
    head = kept(repo, {"long.txt": numbered(30)})
    on_long = server.new_thread(name, path="long.txt", side="new", lines=(10, 10), commit=head, body="On line ten.")
    kept(repo, {"long.txt": numbered(30).replace("Line 10.", "Line ten.")})
    g.commit_files(repo.worktree, {"doc.md": g.DOC}, "Restore the guide")
    assert server.thread(name, on_long)["place"] == {"startLine": 10, "endLine": 10}

    open_files(page, server, name)

    long, doc = card(page, "long.txt"), card(page, "doc.md")
    expect(thread(long, on_long)).to_have_attribute("data-outdated", "true")
    expect(thread(long, on_long).locator("[data-cd=written-on]")).to_contain_text("Line 10.")
    assert thread(long, on_long).evaluate(ROW_ABOVE) == 10
    assert layout(long) == ["Show all 6 lines", [7, 13], "Show all 17 lines"]
    expect(thread(doc.locator("[data-cd=changed-since]"), on_doc)).to_have_count(1)
    assert layout(doc) == [f"Show all {len(g.DOC.splitlines())} lines"]


def test_a_draft_a_pending_edit_or_a_resolved_thread_alone_gives_a_card(repo, server, name, page):
    head = kept(repo, {"drafted.txt": numbered(30), "edited.txt": numbered(25), "resolved.txt": numbered(40)})
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("drafted.txt", "new", (5, 5), head), body="A drafted thread.")
    server.act_ok(name, "direct", "edit", path="edited.txt", commit=head, text=numbered(26))
    resolved = server.new_thread(name, path="resolved.txt", side="new", lines=(20, 20), commit=head, body="Settled.")
    server.act_ok(name, "direct", "resolve", thread=resolved)

    open_files(page, server, name)

    drafted, edited, settled = card(page, "drafted.txt"), card(page, "edited.txt"), card(page, "resolved.txt")
    expect(drafted.locator("[data-cd=draft]")).to_contain_text("A drafted thread.")
    assert drafted.locator("[data-cd=draft]").evaluate(ROW_ABOVE) == 5
    assert layout(drafted) == ["Show all 1 line", [2, 8], "Show all 22 lines"]
    expect(edited.locator("[data-cd=pending-edit]")).to_contain_text("Line 26.")
    assert layout(edited) == ["Show all 25 lines"]
    expect(thread(settled, resolved)).to_have_class(COLLAPSED)
    assert thread(settled, resolved).evaluate(ROW_ABOVE) == 20
    assert layout(settled) == ["Show all 16 lines", [17, 23], "Show all 17 lines"]


def test_a_file_gone_at_the_head_stays_in_the_section_at_the_end(repo, server, name, page):
    head = g.commit_files(repo.worktree, {"gone.txt": "gone\n"}, "Add a file")
    tid = server.new_thread(name, path="gone.txt", side="new", lines=(1, 1), commit=head, body="Is this file needed?")
    g.commit_files(repo.worktree, {"gone.txt": None}, "Drop the file again")

    open_files(page, server, name)

    stray = page.locator(".card.stray")
    expect(stray.locator(".card-head")).to_have_text("Threads and edits on files that are not at the head of the branch")
    expect(thread(stray, tid).locator("[data-cd=written-on]")).to_contain_text("gone")
    expect(card(page, "gone.txt")).to_have_count(0)
    expect(page.locator('.tfile[data-path="gone.txt"]')).to_have_count(0)


def test_a_card_stays_when_its_file_leaves_or_joins_the_changes(repo, server, name, page):
    head = kept(repo, {"dates.txt": numbered(60)})
    on_delta = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    on_dates = server.new_thread(name, path="dates.txt", side="new", lines=(30, 30), commit=head, body="On line 30.")
    open_files(page, server, name)
    dates, notes = card(page, "dates.txt"), card(page, "notes.txt")
    fold(dates, 26).locator("[data-cd=fold-all]").click()
    expect(show_all(dates)).to_have_text(["Show all 27 lines"])

    g.commit_files(repo.worktree, {"notes.txt": g.NOTES}, "Drop delta")

    expect(unchanged_head(notes)).to_have_count(1)
    expect(thread(notes, on_delta)).to_have_attribute("data-outdated", "true")
    expect(thread(notes, on_delta).locator("[data-cd=written-on]")).to_have_count(1)
    assert thread(notes, on_delta).evaluate(ROW_ABOVE) == 3
    expect(files_count(page)).to_have_text("2")
    assert page.locator("[data-cd=file]").evaluate_all(PATHS) == ["calc.py", "dates.txt", "doc.md", "notes.txt"]

    g.commit_files(repo.worktree, {"dates.txt": numbered(60).replace("Line 50.", "Line fifty.")}, "Spell line 50")

    expect(dates.locator(".card-head .st-M")).to_have_count(1)
    expect(files_count(page)).to_have_text("3")
    assert layout(dates) == [[1, 33], "Show all 13 lines", "@@", [47, 53], "Show all 7 lines"]
    assert thread(dates, on_dates).evaluate(ROW_ABOVE) == 30
    assert page.locator("[data-cd=file]").evaluate_all(PATHS) == ["calc.py", "dates.txt", "doc.md", "notes.txt"]


def test_a_card_without_changed_lines_shows_its_threads_on_their_lines(repo, server, name, page):
    for path in ("calc.py", "notes.txt"):
        (repo.worktree / path).chmod(0o755)
    head = g.commit_files(repo.worktree, {"calc.py": g.CALC, "notes.txt": g.NOTES}, "Take back the mean and delta, and make both files executable")
    tid = server.new_thread(name, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not sum?")

    open_files(page, server, name)

    calc, notes = card(page, "calc.py"), card(page, "notes.txt")
    for each in (calc, notes):
        expect(each).to_contain_text("No lines changed.")
        expect(each.locator(".card-head .st-M")).to_have_count(1)
    expect(thread(calc, tid)).to_be_visible()
    assert thread(calc, tid).evaluate(ROW_ABOVE) == 2
    assert (layout(calc), layout(notes)) == ([[1, 5], "Show all 4 lines"], ["Show all 3 lines"])
    expect(files_count(page)).to_have_text("3")


def test_a_binary_unchanged_file_lists_its_threads(repo, server, name, page):
    head = kept(repo, {"image.bin": "one\0\ntwo\n"})
    tid = server.new_thread(name, path="image.bin", side="new", lines=(1, 1), commit=head, body="What is this file?")

    open_files(page, server, name)

    image = card(page, "image.bin")
    expect(image).to_contain_text("Binary file, not shown.")
    expect(thread(image.locator("[data-cd=file-threads]"), tid)).to_have_count(1)
    expect(unchanged_head(image)).to_have_count(1)
    expect(page.locator('.tfile[data-path="image.bin"] [data-cd=tree-threads]')).to_have_text("1")


@pytest.mark.parametrize("view", ["diff", "rendered", "split"])
def test_an_unchanged_markdown_file_in_each_view(repo, server, name, page, view):
    head = kept(repo, {"kept.md": KEPT_MD})
    tid = server.new_thread(name, path="kept.md", side="new", lines=(3, 4), commit=head, body="Say what it shows.")
    open_files(page, server, name)
    md = card(page, "kept.md")

    if view != "diff":
        md.locator(f"[data-cd=view][data-view={view}]").click()

    expect(thread(md, tid)).to_be_visible()
    if view == "rendered":
        assert thread(md, tid).evaluate(BLOCK_ABOVE) == [3, 4]
    else:
        assert thread(md, tid).evaluate(ROW_ABOVE) == 4
    if view == "diff":
        assert layout(md) == [[1, 7], "Show all 3 lines"]
    else:
        expect(md.locator("[data-cd=run-block]")).to_be_enabled()
        expect(md.locator(".legend")).to_have_count(0)
    if view == "split":
        expect(md.locator("[data-cd=split-badge]")).to_have_count(1)
    expect(md.locator("[data-nav-change], .cd-block-added, .cd-block-changed")).to_have_count(0)
    expect(md.locator(".card-head [data-cd=edit-file]")).to_have_count(1)


@pytest.mark.parametrize("how", ["click", "drag"])
def test_a_comment_starts_on_a_line_of_an_unchanged_file(repo, server, name, page, isolated, how):
    head = kept(repo, {"same.txt": numbered(20)})
    server.new_thread(name, path="same.txt", side="new", lines=(10, 10), commit=head, body="On line 10.")
    open_files(page, server, name)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    same = card(page, "same.txt")
    expect(number(same, 12)).to_be_visible()

    if how == "click":
        number(same, 9).click()
    else:
        number(same, 10).evaluate("(el) => el.scrollIntoView({ block: 'center' })")
        for line, step in ((8, page.mouse.down), (12, page.mouse.up)):
            box = number(same, line).bounding_box()
            assert box is not None
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=6)
            step()
    same.locator("[data-cd=composer] textarea").fill("Started on a file outside the changes.")
    same.locator("[data-cd=composer-submit]").click()

    expect(same.locator("[data-cd=thread]", has_text="Started on a file outside the changes.")).to_have_count(1)
    review = g.read_review(sf.state_path(isolated), name)
    lines = (9, 9) if how == "click" else (8, 12)
    assert review.threads[review.thread_with("Started on a file outside the changes.")][0]["anchor"] == server.anchor("same.txt", "new", lines, head)


def test_a_review_whose_branch_changes_nothing_shows_cards_for_its_threads(repo, server, name, page):
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(3, 3), commit=g.head(repo.worktree), body="On gamma.")
    g.commit_files(repo.worktree, dict(g.MAIN_FILES), "Take every change back")

    open_files(page, server, name)

    expect(page.locator("[data-cd=no-changes]")).to_have_text("The branch changes no files.")
    expect(thread(card(page, "notes.txt"), tid)).to_be_visible()
    expect(page.locator('.tfile[data-path="notes.txt"]')).to_have_count(1)
    expect(page.locator("[data-cd=review-facts]")).to_contain_text("0 files changed")
    expect(files_count(page)).to_have_text("0")


def test_a_done_review_shows_unchanged_files_read_only(repo, server, name, page):
    head = kept(repo, {"kept.md": "# Kept\n\nOne line.\n"})
    # Done keeps the span the review recorded, so the merged head is recorded first, rules 354 and 359.
    st.record_head(server, name).expect_ok()
    tid = server.new_thread(name, path="kept.md", side="new", lines=(3, 3), commit=head, body="On the line.")
    server.act_ok(name, "direct", "edit", path="kept.md", commit=head, text="# Kept\n\nAnother line.\n")
    server.done(name).expect_ok()
    g.commit_files(repo.worktree, {"kept.md": None}, "Drop the file after the review")

    open_files(page, server, name)

    md = card(page, "kept.md")
    expect(thread(md, tid)).to_be_visible()
    expect(md.locator("[data-cd=pending-edit]")).to_contain_text("Never taken in")
    expect(number(md, 3)).to_have_count(1)
    expect(md.locator("[data-act=line], [data-cd=edit-file]")).to_have_count(0)


def test_the_tree_shows_a_balloon_per_file_with_threads_and_a_plain_icon_for_an_unchanged_file(repo, server, name, page):
    head = kept(repo, {"dates.txt": numbered(10), "edited.txt": numbered(10)})
    for line in (1, 3, 21):
        server.new_thread(name, path="doc.md", side="new", lines=(line, line), commit=head, body=f"On line {line}.")
    server.act_ok(name, "direct", "resolve", thread=server.new_thread(name, path="doc.md", side="new", lines=(5, 5), commit=head, body="Settled."))
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("doc.md", "new", (8, 8), head), body="A drafted thread.")
    server.new_thread(name, path="dates.txt", side="new", lines=(4, 4), commit=head, body="On line 4.")
    server.act_ok(name, "direct", "edit", path="edited.txt", commit=head, text=numbered(11))

    open_files(page, server, name)

    def entry(path: str):
        return page.locator(f'.tfile[data-path="{path}"]')

    expect(entry("doc.md").locator("[data-cd=tree-threads]")).to_have_text("4")
    expect(entry("dates.txt").locator("[data-cd=tree-threads]")).to_have_text("1")
    for path in ("calc.py", "edited.txt", "notes.txt"):
        expect(entry(path).locator("[data-cd=tree-threads]")).to_have_count(0)
    for path in ("dates.txt", "edited.txt"):
        expect(entry(path).locator("[data-cd=unchanged]")).to_have_count(1)
        expect(entry(path).locator(".st:not([data-cd=unchanged]), .tmeta")).to_have_count(0)
    expect(entry("edited.txt").locator("[data-cd=tree-edit]")).to_have_count(1)
    assert page.locator(".tfile").evaluate_all(PATHS) == ["calc.py", "dates.txt", "doc.md", "edited.txt", "notes.txt"]
    expect(page.locator(".tree-title")).to_have_text("3 files")


def test_a_thread_the_agent_starts_on_an_unchanged_file_gets_a_card_without_a_reload(repo, coduck, server, note, name, page):
    kept(repo, {"same.txt": numbered(10)})
    open_files(page, server, name)
    expect(card(page, "doc.md")).to_be_visible()

    coduck.ok(repo.worktree, "review", "comment", "same.txt:5", note("A question on a file outside the changes."))

    same = card(page, "same.txt")
    expect(same.locator("[data-cd=thread]")).to_contain_text("A question on a file outside the changes.")
    assert layout(same) == ["Show all 1 line", [2, 8], "Show all 2 lines"]


def test_change_keys_skip_unchanged_cards_and_thread_keys_step_into_them(repo, server, name, page):
    head = kept(repo, {"dates.txt": numbered(10)})
    server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="On the mean.")
    on_dates = server.new_thread(name, path="dates.txt", side="new", lines=(5, 5), commit=head, body="On line 5.")
    open_files(page, server, name)
    dates = card(page, "dates.txt")
    expect(thread(dates, on_dates)).to_be_visible()
    page.locator("#col").click(position={"x": 5, "y": 5})

    steps = []
    for key in ("j", "j"):
        page.keyboard.press(key)
        steps.append(page.locator("#navpos").inner_text())

    assert steps == ["Thread 1 of 2", "Thread 2 of 2"]
    expect(thread(dates, on_dates)).to_be_in_viewport()
    expect(dates.locator("[data-nav-change]")).to_have_count(0)


def test_a_thread_link_and_a_file_link_open_the_card_of_an_unchanged_file(repo, server, name, page):
    head = kept(repo, {"dates.txt": numbered(80)})
    tid = server.new_thread(name, path="dates.txt", side="new", lines=(60, 60), commit=head, body="Far down the file.")

    page.goto(server.url(f"/reviews/{name}/thread/{tid}"))

    expect(thread(card(page, "dates.txt"), tid)).to_be_in_viewport()

    page.goto(server.url(f"/reviews/{name}/blob/dates.txt"))

    expect(card(page, "dates.txt").locator(".card-head")).to_be_in_viewport()
    expect(page.locator("[data-cd=blob]")).to_have_count(0)


def test_without_a_span_a_current_thread_at_the_end_shows_the_lines_it_is_on(repo, server, name, page):
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(3, 3), commit=g.head(repo.worktree), body="On gamma.")
    g.commit_files(repo.worktree, {"notes.txt": "zero\n" + g.NOTES_ON_BRANCH}, "Put a note above the others")
    g.create_branch(repo.root, "to-delete", "main")
    server.post(f"/api/reviews/{name}/base", {"base": "to-delete"}).expect_ok()
    g.delete_branch(repo.root, "to-delete")

    open_files(page, server, name)

    stray = page.locator(".card.stray")
    expect(page.locator("[data-cd=no-span]")).to_be_visible()
    expect(stray.locator(".card-head")).to_have_text("Threads and edits, while there are no changes to show")
    expect(thread(stray, tid).locator("[data-cd=thread-lines]")).to_have_text("Line 4")
    assert thread(stray, tid).locator("[data-cd=on-lines] .od-line").evaluate_all("(rows) => rows.map((r) => [...r.children].map((c) => c.textContent))") == [["4", "gamma"]]


# A little more rows than a call takes arguments in the Chromium these tests drive, which is about 124,000.
PAST_THE_LIMIT = 130_000


def test_opening_the_whole_fold_of_a_file_past_the_argument_limit_shows_its_last_line(repo, server, name, page):
    head = kept(repo, {"huge.txt": "".join(f"{n}\n" for n in range(1, PAST_THE_LIMIT + 1))})
    server.new_thread(name, path="huge.txt", side="new", lines=(10, 10), commit=head, body="On line 10.")
    open_files(page, server, name)
    huge = card(page, "huge.txt")
    expect(number(huge, 13)).to_be_visible()

    fold(huge, PAST_THE_LIMIT - 13).locator("[data-cd=fold-all]").click()

    expect(number(huge, PAST_THE_LIMIT)).to_have_count(1)


# A letter at U+FF21, which sorts before one at U+1F600 by code point, as git sorts paths, but after it by UTF-16 unit.
WIDE, FACE = "\uff21.txt", "\U0001f600.txt"


def test_cards_go_in_the_order_git_gives_paths(repo, server, name, page):
    g.commit_files(repo.worktree, {WIDE: "wide\n"}, "Add a file with a wide letter for a name")
    head = kept(repo, {FACE: "face\n"})
    server.new_thread(name, path=FACE, side="new", lines=(1, 1), commit=head, body="On the face.")

    open_files(page, server, name)

    expect(card(page, FACE)).to_have_count(1)
    assert page.locator("[data-cd=file]").evaluate_all(PATHS) == ["calc.py", "doc.md", "notes.txt", WIDE, FACE]
    assert page.locator(".tfile").evaluate_all(PATHS) == ["calc.py", "doc.md", "notes.txt", WIDE, FACE]


# The file that holds the change the position of the change keys names, as "Change 2 of 4".
AT_CHANGE = """(k) => [...document.querySelectorAll("#col [data-nav-change]")].filter((el) => el.getClientRects().length > 0)[k - 1].closest("[data-cd=file]").dataset.path"""


def test_change_keys_step_over_an_unchanged_card_between_two_changed_files(repo, server, name, page):
    head = kept(repo, {"dates.txt": numbered(10)})
    server.new_thread(name, path="dates.txt", side="new", lines=(5, 5), commit=head, body="On line 5.")
    open_files(page, server, name)
    expect(card(page, "dates.txt").locator("[data-cd=thread]")).to_be_visible()
    page.locator("#col").click(position={"x": 5, "y": 5})

    steps = []
    for key in ("n", "n", "n", "n", "p", "p", "p"):
        page.keyboard.press(key)
        shown = page.locator("#navpos").inner_text()
        steps.append((shown, page.evaluate(AT_CHANGE, int(shown.split()[1]))))

    assert steps == [
        ("Change 1 of 4", "calc.py"),
        ("Change 2 of 4", "doc.md"),
        ("Change 3 of 4", "doc.md"),
        ("Change 4 of 4", "notes.txt"),
        ("Change 3 of 4", "doc.md"),
        ("Change 2 of 4", "doc.md"),
        ("Change 1 of 4", "calc.py"),
    ]


def test_the_balloon_counts_each_open_or_drafted_thread_once(repo, coduck, server, note, name, page):
    head = kept(repo, {"dates.txt": numbered(20)})
    talked = server.new_thread(name, path="dates.txt", side="new", lines=(2, 2), commit=head, body="On line 2.")
    for words in ("A first answer.", "A second answer."):
        coduck.ok(repo.worktree, "review", "reply", talked, note(words))
    outdated = server.new_thread(name, path="dates.txt", side="new", lines=(10, 10), commit=head, body="On line 10.")
    head = kept(repo, {"dates.txt": numbered(20).replace("Line 10.", "Line ten.")})
    assert server.thread(name, outdated)["outdated"]
    draft = server.act_ok(name, "scratch", "thread", anchor=server.anchor("dates.txt", "new", (15, 15), head), body="A drafted thread.").json["id"]
    open_files(page, server, name)
    balloon = page.locator('.tfile[data-path="dates.txt"] [data-cd=tree-threads]')
    expect(balloon).to_have_text("3")

    server.act_ok(name, "direct", "resolve", thread=talked)

    expect(balloon).to_have_text("2")

    server.delete(f"/api/reviews/{name}/drafts/{draft}").expect_ok()

    expect(balloon).to_have_text("1")


def test_an_unchanged_file_that_did_not_load_shows_its_error_and_is_read_again(repo, server, name, page):
    head = kept(repo, {"same.txt": numbered(10)})
    tid = server.new_thread(name, path="same.txt", side="new", lines=(5, 5), commit=head, body="On line 5.")
    failed: list[str] = []
    # The page reads the file again at its first poll, so the reads after the failed one wait until the error was
    # seen, or it would be on the screen for a few milliseconds only.
    held: list = []
    seen: list[bool] = []

    def fail_once(route) -> None:
        if not failed:
            failed.append(route.request.url)
            route.fulfill(status=500, content_type="application/json", body='{"error": "the file could not be read"}')
        elif not seen:
            held.append(route)
        else:
            route.continue_()

    page.route(lambda url: "/file?path=same.txt" in url, fail_once)
    open_files(page, server, name)
    same = card(page, "same.txt")

    expect(same).to_contain_text("This file did not load: the file could not be read")
    expect(unchanged_head(same)).to_have_count(1)
    expect(thread(same.locator("[data-cd=file-threads]"), tid)).to_have_count(1)
    seen.append(True)
    for route in held:
        route.continue_()

    expect(number(same, 5)).to_be_visible()
    assert thread(same, tid).evaluate(ROW_ABOVE) == 5


def test_a_comment_being_written_on_a_card_that_goes_moves_to_the_section_at_the_end(repo, server, name, page):
    head = kept(repo, {"same.txt": numbered(10)})
    draft = server.act_ok(name, "scratch", "thread", anchor=server.anchor("same.txt", "new", (5, 5), head), body="A drafted thread.").json["id"]
    open_files(page, server, name)
    same = card(page, "same.txt")
    number(same, 3).click()
    same.locator("[data-cd=composer] textarea").fill("Kept while the card goes.")

    server.delete(f"/api/reviews/{name}/drafts/{draft}").expect_ok()

    expect(same).to_have_count(0)
    expect(page.locator(".card.stray [data-cd=composer] textarea")).to_have_value("Kept while the card goes.")


def test_a_link_or_a_drafted_withdraw_alone_gives_a_card(repo, coduck, server, name, page, tmp_path):
    main = g.checkout_worktree(repo, tmp_path / "main", "main")
    (main / "link.txt").symlink_to("notes.txt")
    (main / "taken.txt").write_text(numbered(5))
    g.git(main, "add", "link.txt", "taken.txt")
    g.git(main, "commit", "-q", "-m", "Add a link and a file")
    g.remove_worktree(repo, main)
    head = g.merge_into_branch(repo.worktree, "main")
    tid = server.new_thread(name, path="link.txt", side="new", lines=(1, 1), commit=head, body="Why a link?")
    server.act_ok(name, "direct", "edit", path="taken.txt", commit=head, text=numbered(6))
    (edit,) = [e["id"] for e in server.review(name)["edits"]]
    withdraw = server.act_ok(name, "scratch", "withdraw", edit=edit).json["id"]
    coduck.ok(repo.worktree, "review", "pull")

    open_files(page, server, name)

    link, taken = card(page, "link.txt"), card(page, "taken.txt")
    expect(thread(link, tid)).to_be_visible()
    expect(link.locator("tr.ln td.code")).to_have_text(["notes.txt"])
    expect(taken.locator(f'[data-cd=withdraw-draft][data-draft="{withdraw}"]')).to_contain_text("taken")
    assert layout(taken) == ["Show all 5 lines"]
