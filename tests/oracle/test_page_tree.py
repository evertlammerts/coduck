"""Rules 128 to 142: the whole tree of the branch on Files changed. All files, off after every load, shows every entry
of the head beside the files the review changes, each folder a row of its own, read once when first opened at the head
shown; a file without a card opens one with every line, which takes comments and, for Markdown, an edit, and stays
until a load unless something of the review holds it; links, binary files and submodules; a review with no changes,
with no clone or no span, and a done one; a push; the tree's scroll, focus, keys, balloons, marks, folds and counts.
Driven through the data-cd hooks."""

import re
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

ON = re.compile(rp.ON)
CLI = "src/coduck/cli.py"
BINARY = b"\x00\x01\x02 no text\n"
LINES = "(found) => found.map((el) => Number(el.dataset.line))"


def threads_with(isolated, name: str, body: str) -> list[str]:
    review = rp.kept(isolated, name)
    return [tid for tid in review.threads if body in review.messages(tid)]


def open_from_tree(page, path: str):
    """Clicks the row of a file without a card and answers the card it gives."""
    row = rp.tree_file(page, path)
    expect(row).to_have_attribute("data-act", "open-file")
    row.click()
    card = rp.card(page, path)
    expect(card.locator(".card-head")).to_be_visible()
    return card


def comment_on_line(card, line: int, body: str) -> None:
    card.locator(f'[data-cd=line][data-side=new][data-line="{line}"]').click()
    composer = card.locator(cd("composer")).last
    composer.locator("textarea").fill(body)
    composer.locator(cd("composer-submit")).click()


def comment_on_the_file(card, body: str) -> None:
    card.locator(cd("file-comment")).click()
    composer = card.locator(cd("composer")).first
    composer.locator("textarea").fill(body)
    composer.locator(cd("composer-submit")).click()


def test_all_files_is_off_after_a_load(repo, coduck, note, server, tab):
    name, worktree = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)

    expect(rp.all_files(tab)).to_have_text("All files")
    expect(rp.all_files(tab)).to_have_attribute("aria-pressed", "false")
    rp.expect_rows(tab, rp.TREE_OFF)

    rp.all_files_on(tab)

    rp.expect_rows(tab, rp.TREE_ON)

    coduck.ok(worktree, "review", "comment", "README.md", note("Is the readme still true?"))

    expect(rp.tree_file(tab, "README.md").locator(cd("tree-threads"))).to_have_text("1")
    expect(rp.all_files(tab)).to_have_attribute("aria-pressed", "true")
    rp.expect_rows(tab, rp.TREE_ON)

    rp.files_tab(tab, server, name)

    expect(rp.all_files(tab)).to_have_attribute("aria-pressed", "false")
    rp.expect_rows(tab, [*rp.TREE_OFF, "README.md"])


def test_all_files_shows_the_head_with_the_plain_icon(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)

    rp.all_files_on(tab)

    rp.expect_rows(tab, rp.TREE_ON)
    for path in ("README.md", CLI, "notes.txt"):
        row = rp.tree_file(tab, path)
        expect(row).to_have_attribute("data-kind", "file")
        expect(row).to_have_attribute("data-act", "open-file")
        expect(row).not_to_have_attribute("data-card", "true")
        expect(row.locator(cd("unchanged"))).to_have_count(1)
        expect(row.locator(f".st:not({cd('unchanged')}), .tmeta, {cd('tree-threads')}, {cd('tree-edit')}")).to_have_count(0)
    for path, status in (("src/coduck/review.py", "M"), ("src/coduck/tree.py", "A"), ("src/coduck/old.py", "D"), ("legacy/one.py", "D")):
        row = rp.tree_file(tab, path)
        expect(row).to_have_attribute("data-card", "true")
        expect(row).to_have_attribute("data-act", "goto-file")
        expect(row.locator(".st")).to_have_text(status)
    expect(rp.tree_file(tab, "src/coduck/review.py").locator(".tmeta")).to_contain_text("+1")
    pf.expect_attrs(tab.locator(cd("file")), "data-path", rp.TREE_CHANGED)


def test_added_deleted_and_unchanged_files_share_a_folder(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    reads = rp.tree_reads(tab, name)
    rp.files_tab(tab, server, name)

    rp.all_files_on(tab)

    rp.expect_rows(tab, rp.TREE_ON)
    assert [row for row in rp.tree_rows(tab) if row.startswith("src/coduck/") and not row.endswith("/")] == [CLI, "src/coduck/old.py", "src/coduck/review.py", "src/coduck/tree.py"]
    expect(rp.tree_file(tab, CLI).locator(cd("unchanged"))).to_have_count(1)
    expect(rp.tree_file(tab, "src/coduck/old.py").locator(".st")).to_have_text("D")
    expect(rp.tree_dir(tab, "legacy/")).to_have_attribute("aria-expanded", "true")
    expect(rp.tree_file(tab, "legacy/one.py").locator(".st")).to_have_text("D")
    tab.evaluate("true")
    assert "legacy" not in [folder for folder, _ in reads]

    rp.tree_file(tab, "src/coduck/old.py").click()

    expect(rp.card(tab, "src/coduck/old.py").locator(".card-head")).to_be_in_viewport()


def test_a_renamed_file_shows_its_two_paths(repo, coduck, note, server, tab):
    g.commit_on_main(repo, rp.TREE_MAIN, "Lay out the folders")
    name, worktree = rp.branch_review(repo, coduck, note, "rename-the-guide", "Rename the guide", files={"docs/guide.md": rp.GUIDE + "\nA third paragraph.\n"})
    tid = server.new_thread(name, path="docs/guide.md", side="new", lines=(1, 1), commit=g.head(worktree), body="Keep the title?")
    g.rename_file(worktree, "docs/guide.md", "docs/manual.md", "Rename the guide to the manual")
    rp.files_tab(tab, server, name)
    expect(rp.tree_file(tab, "docs/guide.md")).to_be_visible()

    rp.all_files_on(tab)

    expect(rp.tree_dir(tab, "docs/")).to_have_attribute("aria-expanded", "true")
    assert [row for row in rp.tree_rows(tab) if row.startswith("docs/")] == ["docs/", "docs/guide.md", "docs/manual.md"]
    expect(rp.tree_file(tab, "docs/guide.md").locator(".st")).to_have_text("D")
    expect(rp.tree_file(tab, "docs/manual.md").locator(".st")).to_have_text("A")
    expect(rp.tree_file(tab, "docs/guide.md").locator(cd("tree-threads"))).to_have_text("1")
    expect(rp.thread(rp.card(tab, "docs/guide.md"), tid)).to_be_visible()
    expect(rp.card(tab, "docs/manual.md")).to_have_count(1)


def test_a_folder_is_read_once_when_first_opened(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    head = server.review(name)["head"]
    reads = rp.tree_reads(tab, name)
    docs = rp.tree_dir(tab, "docs/")
    loading = rp.tree(tab).locator(cd("tree-loading"))
    rp.files_tab(tab, server, name)
    tab.evaluate("true")
    assert reads == []

    rp.all_files_on(tab)

    rp.expect_rows(tab, rp.TREE_ON)
    assert sorted(reads) == [("", head), ("src", head), ("src/coduck", head)]
    held = pf.hold(tab, rp.is_tree_read(name, "docs"))

    docs.click()

    expect(docs).to_have_attribute("aria-expanded", "true")
    expect(loading).to_have_text("Loading")
    held.release()
    expect(rp.tree_file(tab, "docs/guide.md")).to_be_visible()
    expect(loading).to_have_count(0)

    docs.click()

    expect(rp.tree_file(tab, "docs/guide.md")).to_have_count(0)

    docs.click()

    expect(rp.tree_file(tab, "docs/guide.md")).to_be_visible()

    rp.all_files(tab).click()

    rp.expect_rows(tab, rp.TREE_OFF)

    rp.all_files(tab).click()

    expect(rp.tree_file(tab, "docs/guide.md")).to_be_visible()
    tab.evaluate("true")
    assert sorted(reads) == [("", head), ("docs", head), ("src", head), ("src/coduck", head)]


def test_folders_stand_unjoined(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    rp.expect_rows(tab, rp.TREE_OFF)
    expect(rp.tree_dir(tab, "src/coduck/").locator(".tname")).to_have_text("src/coduck")

    rp.all_files_on(tab)

    rp.expect_rows(tab, rp.TREE_ON)
    expect(rp.tree_dir(tab, "src/").locator(".tname")).to_have_text("src")
    expect(rp.tree_dir(tab, "src/coduck/").locator(".tname")).to_have_text("coduck")
    pf.expect_attrs(rp.tree(tab).locator(cd("tree-dir")), "aria-expanded", ["false", "true", "true", "true", "false", "false"])


def test_a_click_opens_a_card_with_every_line(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    row = rp.tree_file(tab, CLI)

    cli = open_from_tree(tab, CLI)

    expect(cli.locator(".card-head")).to_be_in_viewport()
    expect(cli.locator(f".card-head {cd('unchanged')}")).to_have_count(1)
    expect(cli.locator(".card-head")).to_contain_text("Not changed")
    expect(rp.new_lines(cli)).to_have_count(30)
    assert rp.new_lines(cli).evaluate_all(LINES) == list(range(1, 31))
    expect(cli.locator(cd("fold"))).to_have_count(0)
    expect(cli).to_contain_text("Line 30.")
    expect(row).to_have_attribute("data-card", "true")
    expect(row).to_have_attribute("data-act", "goto-file")

    rp.tree_file(tab, "src/coduck/old.py").click()

    expect(rp.card(tab, "src/coduck/old.py").locator(".card-head")).to_be_in_viewport()


def test_a_comment_on_lines_and_on_the_file_posts_from_a_tree_card(repo, coduck, note, server, isolated, tab):
    name, worktree = rp.tree_review(repo, coduck, note)
    head = g.head(worktree)
    rp.files_tab(tab, server, name, direct_mode=True)
    rp.all_files_on(tab)
    cli = open_from_tree(tab, CLI)

    comment_on_line(cli, 12, "Why twelve?")

    expect(cli.locator(cd("thread"), has_text="Why twelve?")).to_have_count(1)
    rp.pumped(tab, lambda: len(threads_with(isolated, name, "Why twelve?")) == 1, what="the thread on a line in the review")

    comment_on_the_file(cli, "Is the whole command needed?")

    expect(rp.whole_threads(cli)).to_contain_text("Is the whole command needed?")
    rp.pumped(tab, lambda: len(threads_with(isolated, name, "Is the whole command needed?")) == 1, what="the thread on the file in the review")
    threads = rp.kept(isolated, name).threads
    ((on_line,), (on_file,)) = threads_with(isolated, name, "Why twelve?"), threads_with(isolated, name, "Is the whole command needed?")
    assert threads[on_line][0]["anchor"] == server.anchor(CLI, "new", (12, 12), head)
    assert threads[on_file][0]["anchor"] == rp.whole(CLI, "new", head)

    rp.files_tab(tab, server, name)

    expect(rp.thread(rp.card(tab, CLI), on_line)).to_be_visible()
    expect(rp.thread(rp.card(tab, CLI), on_file)).to_have_attribute("data-whole", "true")


def test_a_tree_card_stays_until_a_load(repo, coduck, note, server, tab):
    name, worktree = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    cli = open_from_tree(tab, CLI)

    rp.all_files(tab).click()

    expect(rp.all_files(tab)).to_have_attribute("aria-pressed", "false")
    expect(cli.locator(".card-head")).to_be_visible()
    expect(rp.tree_file(tab, CLI)).to_have_attribute("data-card", "true")
    expect(rp.tree_dir(tab, "docs/")).to_have_count(0)

    coduck.ok(worktree, "review", "comment", "README.md", note("Is the readme still true?"))

    expect(rp.card(tab, "README.md")).to_be_visible()
    expect(cli.locator(".card-head")).to_be_visible()

    rp.files_tab(tab, server, name)

    expect(rp.card(tab, "README.md")).to_be_visible()
    expect(rp.card(tab, CLI)).to_have_count(0)
    expect(rp.all_files(tab)).to_have_attribute("aria-pressed", "false")


def test_a_tree_card_with_a_draft_or_a_resolved_thread_survives_a_load(repo, coduck, note, server, isolated, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    cli = open_from_tree(tab, CLI)

    comment_on_line(cli, 3, "Drafted on line three.")

    expect(cli.locator(cd("draft"))).to_contain_text("Drafted on line three.")
    rp.pumped(tab, lambda: [d["body"] for d in server.drafts(name)] == ["Drafted on line three."], what="the draft kept by the server")
    rp.direct(tab)
    readme = open_from_tree(tab, "README.md")
    comment_on_line(readme, 1, "Is the title right?")
    rp.pumped(tab, lambda: len(threads_with(isolated, name, "Is the title right?")) == 1, what="the thread on the readme")
    (tid,) = threads_with(isolated, name, "Is the title right?")
    server.act_ok(name, "direct", "resolve", thread=tid)
    rp.tree_dir(tab, "tests/").click()
    open_from_tree(tab, "tests/test_cli.py")

    rp.files_tab(tab, server, name)

    expect(rp.card(tab, CLI).locator(cd("draft"))).to_contain_text("Drafted on line three.")
    expect(rp.card(tab, "README.md").locator(cd("thread", thread=tid))).to_have_count(1)
    expect(rp.card(tab, "tests/test_cli.py")).to_have_count(0)
    pf.expect_attrs(tab.locator(cd("file")), "data-path", ["legacy/one.py", CLI, "src/coduck/old.py", "src/coduck/review.py", "src/coduck/tree.py", "README.md"])


def test_a_link_a_binary_file_and_a_submodule(repo, coduck, note, server, isolated, tab):
    g.commit_on_main(repo, {"docs/logo.bin": BINARY}, "Add the logo")
    rp.with_entries(repo, {"latest.txt": ("120000", g.hash_text(repo.root, "doc.md")), "vendored": ("160000", g.commit_of(repo.root, "main"))}, "Add a link and a submodule")
    name, worktree = rp.branch_review(repo, coduck, note, "special-entries", "Look at the special entries")
    head = g.head(worktree)
    files_read: list[str] = []
    tab.on("request", lambda request: files_read.extend(parse_qs(urlsplit(request.url).query).get("path", [])) if urlsplit(request.url).path == f"/api/reviews/{name}/file" else None)
    rp.files_tab(tab, server, name, direct_mode=True)
    rp.all_files_on(tab)
    link, module = rp.tree_file(tab, "latest.txt"), rp.tree_file(tab, "vendored")

    expect(link).to_have_attribute("data-kind", "link")
    expect(module).to_have_attribute("data-kind", "submodule")
    assert module.evaluate("(el) => el.tagName") == "SPAN"

    module.click()
    linked = open_from_tree(tab, "latest.txt")

    expect(linked.locator("tr.ln td.code")).to_have_text(["doc.md"])
    expect(rp.card(tab, "vendored")).to_have_count(0)
    tab.evaluate("true")
    assert "vendored" not in files_read

    rp.tree_dir(tab, "docs/").click()
    logo = open_from_tree(tab, "docs/logo.bin")

    expect(logo).to_contain_text("Binary file, not shown.")

    comment_on_the_file(logo, "Smaller, please.")

    expect(rp.whole_threads(logo)).to_contain_text("Smaller, please.")
    rp.pumped(tab, lambda: len(threads_with(isolated, name, "Smaller, please.")) == 1, what="the thread on the logo")
    (tid,) = threads_with(isolated, name, "Smaller, please.")
    assert rp.kept(isolated, name).threads[tid][0]["anchor"] == rp.whole("docs/logo.bin", "new", head)


def test_an_unchanged_markdown_file_from_the_tree_is_edited(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    text = rp.GUIDE + "\nA third paragraph.\n"
    rp.files_tab(tab, server, name, direct_mode=True)
    rp.all_files_on(tab)
    rp.tree_dir(tab, "docs/").click()
    guide = open_from_tree(tab, "docs/guide.md")
    expect(guide.locator(f".card-head {cd('edit-file')}")).to_be_visible()

    guide.locator(cd("edit-file")).click()
    tab.locator("[data-cd=editor] textarea").fill(text)
    tab.locator(cd("editor-save")).click()

    expect(guide.locator(cd("pending-edit"))).to_have_count(1)
    assert [(e["path"], e["state"], e["after"]) for e in server.review(name)["edits"]] == [("docs/guide.md", "pending", text)]

    rp.files_tab(tab, server, name)

    expect(rp.card(tab, "docs/guide.md").locator(cd("pending-edit"))).to_have_count(1)
    expect(rp.tree_file(tab, "docs/guide.md").locator(cd("tree-edit"))).to_have_count(1)


def test_a_review_with_no_changes_shows_the_tree_at_once(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    g.commit_files(repo.worktree, dict(g.MAIN_FILES), "Take every change back")
    tab.goto(rp.address(server, name))

    rp.tab_button(tab, "files").click()

    expect(tab.locator(cd("no-changes"))).to_have_text("The branch changes no files.")
    expect(rp.all_files(tab)).to_have_attribute("aria-pressed", "true")
    rp.expect_rows(tab, ["calc.py", "doc.md", "notes.txt"])
    expect(rp.tree(tab).locator(".tree-title")).to_have_text("0 files")
    expect(rp.tab_button(tab, "files").locator(".cnt")).to_have_text("0")

    calc = open_from_tree(tab, "calc.py")

    expect(rp.new_lines(calc)).to_have_count(len(g.CALC.splitlines()))


def test_a_missing_clone_offers_no_all_files(repo, coduck, note, server, tab, tmp_path):
    whole = rp.opened(coduck, repo.worktree, note)
    unspanned, _ = rp.branch_review(repo, coduck, note, "on-a-gone-base", "Change the notes on a base that goes")
    g.create_branch(repo.root, "to-delete", "main")
    server.post(f"/api/reviews/{unspanned}/base", {"base": "to-delete"}).expect_ok()
    g.delete_branch(repo.root, "to-delete")
    other = g.make_repo(tmp_path / "elsewhere", "other")
    work = g.branch_worktree(other, "work", {"other.txt": "other\n"}, "Keep the other checkout")
    moved = rp.opened(coduck, work, note, "# Keep the other checkout\n\nIt moves later.\n")
    rp.move_away(other, tmp_path)
    rp.files_tab(tab, server, whole)
    expect(rp.all_files(tab)).to_be_visible()

    for name, words in ((moved, "No changes to show while the clone is missing."), (unspanned, "No changes to show:")):
        tab.goto(rp.address(server, name))
        rp.tab_button(tab, "files").click()

        expect(tab.locator(cd("no-span"))).to_contain_text(words)
        expect(tab.locator(cd("tree-all"))).to_have_count(0)
        expect(tab.locator(f"{cd('tree-file')}, {cd('tree-dir')}")).to_have_count(0)


def test_a_done_review_shows_its_recorded_head_read_only(repo, coduck, note, server, tab):
    name, worktree = rp.tree_review(repo, coduck, note)
    recorded = g.head(worktree)
    server.done(name).expect_ok()
    g.commit_files(worktree, {"src/coduck/after.py": "after = True\n"}, "Go on after the review")
    reads = rp.tree_reads(tab, name)
    rp.files_tab(tab, server, name)

    rp.all_files_on(tab)

    rp.expect_rows(tab, rp.TREE_ON)
    assert {head for _, head in reads} == {recorded}
    cli = open_from_tree(tab, CLI)
    expect(rp.new_lines(cli)).to_have_count(30)
    expect(cli.locator(f"[data-act=line], {cd('edit-file')}, {cd('file-comment')}")).to_have_count(0)


def test_a_push_reads_the_open_folders_again_and_drops_a_gone_card(repo, coduck, note, server, tab):
    name, worktree = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    rp.tree_dir(tab, "tests/").click()
    gone = open_from_tree(tab, "tests/test_cli.py")
    gone.locator('[data-cd=line][data-side=new][data-line="1"]').click()
    gone.locator(cd("composer")).last.locator("textarea").fill("Kept while the file goes.")
    reads = rp.tree_reads(tab, name)

    g.commit_on_main(repo, {"tests/test_cli.py": None, "src/coduck/later.py": "later = True\n"}, "Drop a test and add a module")
    moved = g.rebase(worktree)

    expect(rp.tree_file(tab, "src/coduck/later.py")).to_be_visible()
    expect(rp.tree_file(tab, "tests/test_cli.py")).to_have_count(0)
    expect(rp.tree_file(tab, "tests/test_review.py")).to_be_visible()
    expect(rp.card(tab, "tests/test_cli.py")).to_have_count(0)
    expect(tab.locator(".card.stray [data-cd=composer] textarea")).to_have_value("Kept while the file goes.")
    expect(tab.locator("#body")).not_to_contain_text("This file did not load")
    rp.pumped(tab, lambda: {"", "src", "src/coduck", "tests"} <= {folder for folder, head in reads if head == moved}, what="the open folders read at the new head")
    assert {folder for folder, head in reads if head == moved} == {"", "src", "src/coduck", "tests"}


def test_a_redraw_keeps_the_trees_scroll_and_focus(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    rp.kept_on_both(repo, {f"many/f-{n:02}.txt": f"{n}\n" for n in range(1, 61)} | {"zone/inner.txt": "inner\n"})
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    rp.expect_rows(tab, ["many/", "zone/", "calc.py", "doc.md", "notes.txt"])
    rp.tree_dir(tab, "many/").click()
    expect(rp.tree_file(tab, "many/f-60.txt")).to_be_attached()
    zone = rp.tree_dir(tab, "zone/")
    zone.scroll_into_view_if_needed()
    at = rp.tree_scroll(tab)
    assert at is not None and at > 0

    zone.focus()
    tab.keyboard.press("Enter")

    expect(rp.tree_file(tab, "zone/inner.txt")).to_be_visible()
    expect(zone).to_have_attribute("aria-expanded", "true")
    assert rp.focused_row(tab) == "zone/"
    assert rp.tree_scroll(tab) == pytest.approx(at, abs=2)

    coduck.ok(repo.worktree, "review", "comment", "many/f-60.txt", note("Why sixty files?"))

    expect(rp.tree_file(tab, "many/f-60.txt").locator(cd("tree-threads"))).to_have_text("1")
    assert rp.focused_row(tab) == "zone/"
    assert rp.tree_scroll(tab) == pytest.approx(at, abs=2)


def test_keys_open_folders_and_files(repo, coduck, note, server, tab):
    name, worktree = rp.tree_review(repo, coduck, note)
    server.new_thread(name, path="src/coduck/review.py", side="new", lines=(9, 9), commit=g.head(worktree), body="A ninth line?")
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    docs, guide = rp.tree_dir(tab, "docs/"), rp.tree_file(tab, "docs/guide.md")
    docs.focus()

    tab.keyboard.press("Enter")

    expect(docs).to_have_attribute("aria-expanded", "true")
    expect(guide).to_be_visible()

    tab.keyboard.press("Space")

    expect(docs).to_have_attribute("aria-expanded", "false")
    expect(guide).to_have_count(0)

    tab.keyboard.press("Enter")
    expect(guide).to_be_visible()
    tab.keyboard.press("Tab")

    expect(guide).to_be_focused()

    tab.keyboard.press("Enter")

    expect(rp.card(tab, "docs/guide.md").locator(".card-head")).to_be_in_viewport()
    expect(guide).to_have_attribute("data-card", "true")

    rp.tree_file(tab, "src/coduck/review.py").focus()
    tab.keyboard.press("n")

    expect(tab.locator("#navpos")).to_have_text(re.compile(r"^Change \d+ of \d+$"))

    tab.keyboard.press("j")

    expect(tab.locator("#navpos")).to_have_text("Thread 1 of 1")


def test_balloons_marks_and_folds_hold(repo, coduck, note, server, tab):
    name, worktree = rp.tree_review(repo, coduck, note)
    head = g.head(worktree)
    server.new_thread(name, path="src/coduck/review.py", side="new", lines=(9, 9), commit=head, body="A ninth line?")
    server.new_thread(name, path="README.md", side="new", lines=(1, 1), commit=head, body="The title?")
    server.act_ok(name, "direct", "edit", path="docs/guide.md", commit=head, text=rp.GUIDE + "\nMore.\n")
    review, readme, guide = (rp.tree_file(tab, path) for path in ("src/coduck/review.py", "README.md", "docs/guide.md"))
    rp.files_tab(tab, server, name)

    expect(review.locator(cd("tree-threads"))).to_have_text("1")
    expect(readme.locator(cd("tree-threads"))).to_have_text("1")
    expect(guide.locator(cd("tree-threads"))).to_have_count(0)
    expect(guide.locator(cd("tree-edit"))).to_have_count(1)
    expect(review.locator(cd("tree-edit"))).to_have_count(0)

    rp.tree_dir(tab, "src/coduck/").click()

    expect(review).to_have_count(0)

    rp.all_files_on(tab)

    expect(rp.tree_dir(tab, "src/")).to_have_attribute("aria-expanded", "true")
    expect(rp.tree_dir(tab, "src/coduck/")).to_have_attribute("aria-expanded", "false")
    expect(review).to_have_count(0)
    expect(rp.tree_dir(tab, "docs/")).to_have_attribute("aria-expanded", "true")
    expect(readme.locator(cd("tree-threads"))).to_have_text("1")
    expect(guide.locator(cd("tree-edit"))).to_have_count(1)

    rp.tree_dir(tab, "tests/").click()
    expect(rp.tree_file(tab, "tests/test_cli.py")).to_be_visible()
    rp.all_files(tab).click()

    expect(rp.tree_dir(tab, "tests/")).to_have_count(0)

    rp.all_files(tab).click()

    expect(rp.tree_dir(tab, "tests/")).to_have_attribute("aria-expanded", "true")
    expect(rp.tree_dir(tab, "src/coduck/")).to_have_attribute("aria-expanded", "false")

    rp.tree_dir(tab, "src/coduck/").click()

    expect(review.locator(cd("tree-threads"))).to_have_text("1")


def test_the_counts_stay_those_of_the_changes(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)

    def counted() -> None:
        expect(rp.tab_button(tab, "files").locator(".cnt")).to_have_text("4")
        # From 1.7.0 the head of a review counts no files: the tab does.
        expect(rp.facts(tab)).not_to_contain_text("files changed")
        expect(rp.tree(tab).locator(".tree-title")).to_have_text("4 files")

    counted()
    rp.all_files_on(tab)
    rp.expect_rows(tab, rp.TREE_ON)
    counted()
    open_from_tree(tab, CLI)
    counted()


def test_a_folder_that_fails_says_so_and_loads_on_the_next_opening(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    docs = rp.tree_dir(tab, "docs/")
    failure = rp.tree(tab).locator(cd("tree-failed"))
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    rp.expect_rows(tab, rp.TREE_ON)
    refused = pf.fail(tab, rp.is_tree_read(name, "docs"), status=500, error="a git call failed")

    docs.click()

    expect(failure).to_have_text("The folder did not load: a git call failed")
    expect(rp.tree_file(tab, "docs/guide.md")).to_have_count(0)

    docs.click()
    expect(failure).to_have_count(0)
    docs.click()

    expect(rp.tree_file(tab, "docs/guide.md")).to_be_visible()
    expect(failure).to_have_count(0)
    assert len(refused) == 1
