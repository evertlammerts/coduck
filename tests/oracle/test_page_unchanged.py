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

expect.set_options(timeout=10_000)

PATHS = "(els) => els.map((el) => el.dataset.path)"
COLLAPSED = re.compile(r"\bcollapsed\b")
KEPT_MD = "# Kept guide\n\nThe first paragraph\nruns over two lines.\n\n```sql run\nSELECT 42 AS answer;\n```\n\nThe last line.\n"


@pytest.fixture
def page(repo, coduck, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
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


def open_files(page, server, repo) -> None:
    page.goto(server.url(f"/r/{repo.name}/1"))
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


def test_an_unchanged_file_with_a_thread_has_a_card_with_the_lines_around_it(repo, server, page):
    head = kept(repo, {"same.txt": numbered(20)})
    tid = server.new_thread(repo.name, 1, path="same.txt", side="new", lines=(8, 9), commit=head, body="On a file outside the changes.")
    kept(repo, {"same.txt": "Line 0.\n" + numbered(20)})
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator(".prhead")).to_contain_text("3 files changed")
    expect(page.locator(".ov-side .s-file")).to_have_count(3)

    page.locator("[data-cd=tab][data-tab=files]").click()

    same = card(page, "same.txt")
    expect(unchanged_head(same)).to_have_count(1)
    expect(same.locator(".card-head")).to_contain_text("Not changed")
    expect(thread(same, tid).locator("[data-cd=thread-lines]")).to_have_text("Lines 9 to 10")
    assert layout(same) == ["Show all 5 lines", [6, 13], "Show all 8 lines"]
    assert thread(same, tid).evaluate(ROW_ABOVE) == 10
    expect(files_count(page)).to_have_text("3")


def test_threads_far_apart_in_an_unchanged_file_have_their_windows_and_folds_between(repo, server, page):
    head = kept(repo, {"long.txt": numbered(100)})
    for line in (10, 90):
        server.new_thread(repo.name, 1, path="long.txt", side="new", lines=(line, line), commit=head, body=f"On line {line}.")
    open_files(page, server, repo)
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


def test_an_outdated_thread_in_an_unchanged_file_sits_at_its_place_or_on_top(repo, server, page):
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    on_doc = server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed, removed), commit=g.merge_base(repo.root, "main", "feature"), body="Why drop this?")
    head = kept(repo, {"long.txt": numbered(30)})
    on_long = server.new_thread(repo.name, 1, path="long.txt", side="new", lines=(10, 10), commit=head, body="On line ten.")
    kept(repo, {"long.txt": numbered(30).replace("Line 10.", "Line ten.")})
    g.commit_files(repo.worktree, {"doc.md": g.DOC}, "Restore the guide")
    assert server.thread(repo.name, 1, on_long)["place"] == {"startLine": 10, "endLine": 10}

    open_files(page, server, repo)

    long, doc = card(page, "long.txt"), card(page, "doc.md")
    expect(thread(long, on_long)).to_have_attribute("data-outdated", "true")
    expect(thread(long, on_long).locator("[data-cd=written-on]")).to_contain_text("Line 10.")
    assert thread(long, on_long).evaluate(ROW_ABOVE) == 10
    assert layout(long) == ["Show all 6 lines", [7, 13], "Show all 17 lines"]
    expect(thread(doc.locator("[data-cd=changed-since]"), on_doc)).to_have_count(1)
    assert layout(doc) == [f"Show all {len(g.DOC.splitlines())} lines"]


def test_a_draft_a_pending_edit_or_a_resolved_thread_alone_gives_a_card(repo, server, page):
    head = kept(repo, {"drafted.txt": numbered(30), "edited.txt": numbered(25), "resolved.txt": numbered(40)})
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=server.anchor("drafted.txt", "new", (5, 5), head), body="A drafted thread.")
    server.act_ok(repo.name, 1, "direct", "edit", path="edited.txt", commit=head, text=numbered(26))
    resolved = server.new_thread(repo.name, 1, path="resolved.txt", side="new", lines=(20, 20), commit=head, body="Settled.")
    server.act_ok(repo.name, 1, "direct", "resolve", thread=resolved)

    open_files(page, server, repo)

    drafted, edited, settled = card(page, "drafted.txt"), card(page, "edited.txt"), card(page, "resolved.txt")
    expect(drafted.locator("[data-cd=draft]")).to_contain_text("A drafted thread.")
    assert drafted.locator("[data-cd=draft]").evaluate(ROW_ABOVE) == 5
    assert layout(drafted) == ["Show all 1 line", [2, 8], "Show all 22 lines"]
    expect(edited.locator("[data-cd=pending-edit]")).to_contain_text("Line 26.")
    assert layout(edited) == ["Show all 25 lines"]
    expect(thread(settled, resolved)).to_have_class(COLLAPSED)
    assert thread(settled, resolved).evaluate(ROW_ABOVE) == 20
    assert layout(settled) == ["Show all 16 lines", [17, 23], "Show all 17 lines"]


def test_a_file_gone_at_the_head_stays_in_the_section_at_the_end(repo, server, page):
    head = g.commit_files(repo.worktree, {"gone.txt": "gone\n"}, "Add a file")
    tid = server.new_thread(repo.name, 1, path="gone.txt", side="new", lines=(1, 1), commit=head, body="Is this file needed?")
    g.commit_files(repo.worktree, {"gone.txt": None}, "Drop the file again")

    open_files(page, server, repo)

    stray = page.locator(".card.stray")
    expect(stray.locator(".card-head")).to_have_text("Threads and edits on files that are not at the head of the branch")
    expect(thread(stray, tid).locator("[data-cd=written-on]")).to_contain_text("gone")
    expect(card(page, "gone.txt")).to_have_count(0)
    expect(page.locator('.tfile[data-path="gone.txt"]')).to_have_count(0)


def test_a_card_stays_when_its_file_leaves_or_joins_the_changes(repo, server, page):
    head = kept(repo, {"dates.txt": numbered(60)})
    on_delta = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    on_dates = server.new_thread(repo.name, 1, path="dates.txt", side="new", lines=(30, 30), commit=head, body="On line 30.")
    open_files(page, server, repo)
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


def test_a_card_without_changed_lines_shows_its_threads_on_their_lines(repo, server, page):
    for path in ("calc.py", "notes.txt"):
        (repo.worktree / path).chmod(0o755)
    head = g.commit_files(repo.worktree, {"calc.py": g.CALC, "notes.txt": g.NOTES}, "Take back the mean and delta, and make both files executable")
    tid = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not sum?")

    open_files(page, server, repo)

    calc, notes = card(page, "calc.py"), card(page, "notes.txt")
    for each in (calc, notes):
        expect(each).to_contain_text("No lines changed.")
        expect(each.locator(".card-head .st-M")).to_have_count(1)
    expect(thread(calc, tid)).to_be_visible()
    assert thread(calc, tid).evaluate(ROW_ABOVE) == 2
    assert (layout(calc), layout(notes)) == ([[1, 5], "Show all 4 lines"], ["Show all 3 lines"])
    expect(files_count(page)).to_have_text("3")


def test_a_binary_unchanged_file_lists_its_threads(repo, server, page):
    head = kept(repo, {"image.bin": "one\0\ntwo\n"})
    tid = server.new_thread(repo.name, 1, path="image.bin", side="new", lines=(1, 1), commit=head, body="What is this file?")

    open_files(page, server, repo)

    image = card(page, "image.bin")
    expect(image).to_contain_text("Binary file, not shown.")
    expect(thread(image.locator("[data-cd=file-threads]"), tid)).to_have_count(1)
    expect(unchanged_head(image)).to_have_count(1)
    expect(page.locator('.tfile[data-path="image.bin"] [data-cd=tree-threads]')).to_have_text("1")


@pytest.mark.parametrize("view", ["diff", "rendered", "split"])
def test_an_unchanged_markdown_file_in_each_view(repo, server, page, view):
    head = kept(repo, {"kept.md": KEPT_MD})
    tid = server.new_thread(repo.name, 1, path="kept.md", side="new", lines=(3, 4), commit=head, body="Say what it shows.")
    open_files(page, server, repo)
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
def test_a_comment_starts_on_a_line_of_an_unchanged_file(repo, server, page, how):
    head = kept(repo, {"same.txt": numbered(20)})
    server.new_thread(repo.name, 1, path="same.txt", side="new", lines=(10, 10), commit=head, body="On line 10.")
    open_files(page, server, repo)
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
    review = g.read_review(repo.root, 1)
    lines = (9, 9) if how == "click" else (8, 12)
    assert review.threads[review.thread_with("Started on a file outside the changes.")][0]["anchor"] == server.anchor("same.txt", "new", lines, head)


def test_a_review_whose_branch_changes_nothing_shows_cards_for_its_threads(repo, server, page):
    tid = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(3, 3), commit=g.head(repo.worktree), body="On gamma.")
    g.commit_files(repo.worktree, dict(g.MAIN_FILES), "Take every change back")

    open_files(page, server, repo)

    expect(page.locator("[data-cd=no-changes]")).to_have_text("The branch changes no files.")
    expect(thread(card(page, "notes.txt"), tid)).to_be_visible()
    expect(page.locator('.tfile[data-path="notes.txt"]')).to_have_count(1)
    expect(page.locator(".prhead")).to_contain_text("0 files changed")
    expect(files_count(page)).to_have_text("0")


def test_a_done_review_shows_unchanged_files_read_only(repo, server, page):
    head = kept(repo, {"kept.md": "# Kept\n\nOne line.\n"})
    tid = server.new_thread(repo.name, 1, path="kept.md", side="new", lines=(3, 3), commit=head, body="On the line.")
    server.act_ok(repo.name, 1, "direct", "edit", path="kept.md", commit=head, text="# Kept\n\nAnother line.\n")
    server.done(repo.name, 1).expect_ok()
    g.commit_files(repo.worktree, {"kept.md": None}, "Drop the file after the review")

    open_files(page, server, repo)

    md = card(page, "kept.md")
    expect(thread(md, tid)).to_be_visible()
    expect(md.locator("[data-cd=pending-edit]")).to_contain_text("Never taken in")
    expect(number(md, 3)).to_have_count(1)
    expect(md.locator("[data-act=line], [data-cd=edit-file]")).to_have_count(0)


def test_the_tree_shows_a_balloon_per_file_with_threads_and_a_plain_icon_for_an_unchanged_file(repo, server, page):
    head = kept(repo, {"dates.txt": numbered(10), "edited.txt": numbered(10)})
    for line in (1, 3, 21):
        server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(line, line), commit=head, body=f"On line {line}.")
    server.act_ok(repo.name, 1, "direct", "resolve", thread=server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(5, 5), commit=head, body="Settled."))
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=server.anchor("doc.md", "new", (8, 8), head), body="A drafted thread.")
    server.new_thread(repo.name, 1, path="dates.txt", side="new", lines=(4, 4), commit=head, body="On line 4.")
    server.act_ok(repo.name, 1, "direct", "edit", path="edited.txt", commit=head, text=numbered(11))

    open_files(page, server, repo)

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


def test_a_thread_the_agent_starts_on_an_unchanged_file_gets_a_card_without_a_reload(repo, coduck, server, note, page):
    kept(repo, {"same.txt": numbered(10)})
    open_files(page, server, repo)
    expect(card(page, "doc.md")).to_be_visible()

    coduck.ok(repo.worktree, "comment", "same.txt:5", note("A question on a file outside the changes."))

    same = card(page, "same.txt")
    expect(same.locator("[data-cd=thread]")).to_contain_text("A question on a file outside the changes.")
    assert layout(same) == ["Show all 1 line", [2, 8], "Show all 2 lines"]


def test_change_keys_skip_unchanged_cards_and_thread_keys_step_into_them(repo, server, page):
    head = kept(repo, {"dates.txt": numbered(10)})
    server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(13, 13), commit=head, body="On the mean.")
    on_dates = server.new_thread(repo.name, 1, path="dates.txt", side="new", lines=(5, 5), commit=head, body="On line 5.")
    open_files(page, server, repo)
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


def test_a_thread_link_and_a_file_link_open_the_card_of_an_unchanged_file(repo, server, page):
    head = kept(repo, {"dates.txt": numbered(80)})
    tid = server.new_thread(repo.name, 1, path="dates.txt", side="new", lines=(60, 60), commit=head, body="Far down the file.")

    page.goto(server.url(f"/r/{repo.name}/1/thread/{tid}"))

    expect(thread(card(page, "dates.txt"), tid)).to_be_in_viewport()

    page.goto(server.url(f"/r/{repo.name}/1/blob/dates.txt"))

    expect(card(page, "dates.txt").locator(".card-head")).to_be_in_viewport()
    expect(page.locator("[data-cd=blob]")).to_have_count(0)
