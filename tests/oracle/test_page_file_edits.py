"""Rule 23 in the page: the editor of a whole file opens on the reviewer's pending edit of it and replaces that edit,
or on the head when that edit is not current, and a file saved back as the head has it withdraws the edit; a draft
built on a pending edit posts once what pull took in is committed, and says until then that it waits for that
commit; and the editor saves nothing over a change of its file that it has not seen, nor over one that pull took in
and that is not committed yet; driven through the page's data-cd test hooks."""

from playwright.sync_api import expect

import gitfixtures as g
import statefixtures as sf
from pagefixtures import cd

expect.set_options(timeout=10_000)

FIRST = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
BOTH = FIRST.replace("in its own worktree.", "in a worktree of its own.")
ELSEWHERE = g.DOC_ON_BRANCH.replace("in its own worktree.", "in a worktree of its own.")
TYPED = "\nA line from the editor.\n"
SEEN = "Another change of doc.md was made since this editor opened"


def open_files(page, server, name: str, mode: str) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    page.locator(f"[data-cd=mode] [data-mode={mode}]").click()
    page.locator(cd("tab", tab="files")).click()


def doc(page):
    return page.locator(cd("file", path="doc.md"))


def area(page):
    return page.locator("[data-cd=editor] textarea")


def edits_of(server, name: str, state: str = "pending") -> list[dict]:
    return [e for e in server.review(name)["edits"] if e["path"] == "doc.md" and e["state"] == state]


def pump(page, check, timeout: float = 10):
    """Waits for what a click writes, where nothing the page shows tells that it has landed, while the page's
    requests keep running."""
    waited = 0.0
    while not (value := check()):
        if waited > timeout:
            raise AssertionError(f"not true within {timeout} seconds")
        page.wait_for_timeout(100)
        waited += 0.1
    return value


def test_page_file_editor_builds_on_a_pending_edit(repo, coduck, note, server, isolated, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    open_files(tab, server, name, "direct")

    doc(tab).locator(cd("edit-file")).click()
    area(tab).fill(FIRST)
    tab.locator(cd("editor-save")).click()
    (one,) = pump(tab, lambda: edits_of(server, name))

    doc(tab).locator(cd("edit-file")).click()
    expect(area(tab)).to_have_value(FIRST)
    area(tab).fill(BOTH)
    tab.locator(cd("editor-save")).click()
    (two,) = pump(tab, lambda: [e for e in edits_of(server, name) if e["id"] != one["id"]])

    assert two["after"] == BOTH
    (replaced,) = edits_of(server, name, "withdrawn")
    assert (replaced["id"], replaced["replacedBy"]) == (one["id"], two["id"])

    doc(tab).locator(cd("edit-file")).click()
    expect(area(tab)).to_have_value(BOTH)
    area(tab).fill(g.DOC_ON_BRANCH)
    tab.locator(cd("editor-save")).click()
    pump(tab, lambda: not edits_of(server, name))

    assert len(edits_of(server, name, "withdrawn")) == 2
    assert server.drafts(name) == []


def test_page_does_not_open_the_editor_on_a_change_that_waits_for_its_commit(repo, coduck, note, server, isolated, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    open_files(tab, server, name, "direct")
    server.act_ok(name, "direct", "edit", path="doc.md", commit=g.head(repo.worktree), text=FIRST)
    expect(doc(tab).locator(cd("pending-edit"))).to_have_count(1)
    doc(tab).locator(cd("edit-file")).click()
    editor = tab.locator(cd("editor"))
    expect(area(tab)).to_have_value(FIRST)
    area(tab).fill(BOTH)
    coduck.ok(repo.worktree, "review", "pull")
    expect(doc(tab).locator(cd("pending-edit"))).to_have_count(0)
    before = g.rev_parse(store, g.review_ref(name))

    tab.locator(cd("editor-save")).click()

    expect(tab.locator("#toast")).to_contain_text("not committed yet")
    assert g.rev_parse(store, g.review_ref(name)) == before
    tab.locator("[data-act=editor-cancel]").click()
    expect(editor).to_have_count(0)

    doc(tab).locator(cd("edit-file")).click()

    expect(tab.locator("#toast")).to_contain_text("not committed yet")
    expect(editor).to_have_count(0)


def test_page_editor_does_not_save_over_a_change_it_has_not_seen(repo, coduck, note, server, isolated, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    open_files(tab, server, name, "direct")
    doc(tab).locator(cd("edit-file")).click()
    area(tab).fill(g.DOC_ON_BRANCH + TYPED)
    server.act_ok(name, "direct", "edit", path="doc.md", commit=g.head(repo.worktree), text=FIRST)
    expect(doc(tab).locator(cd("pending-edit"))).to_have_count(1)

    tab.locator(cd("editor-save")).click()

    expect(tab.locator("#toast")).to_contain_text(SEEN)
    expect(area(tab)).to_have_value(g.DOC_ON_BRANCH + TYPED)
    assert [e["after"] for e in edits_of(server, name)] == [FIRST]


def test_page_posts_a_draft_built_on_a_pulled_edit_once_it_is_committed(repo, coduck, note, server, isolated, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    open_files(tab, server, name, "direct")
    server.act_ok(name, "direct", "edit", path="doc.md", commit=g.head(repo.worktree), text=FIRST)
    (first,) = edits_of(server, name)
    expect(doc(tab).locator(cd("pending-edit"))).to_have_count(1)
    tab.locator("[data-cd=mode] [data-mode=scratch]").click()
    doc(tab).locator(cd("edit-file")).click()
    expect(area(tab)).to_have_value(FIRST)
    area(tab).fill(BOTH)
    tab.locator(cd("editor-save")).click()
    (draft,) = pump(tab, lambda: server.drafts(name))
    assert (draft["text"], draft["replaces"]) == (BOTH, [first["id"]])
    coduck.ok(repo.worktree, "review", "pull")
    g.commit_staged(repo.worktree, "[Eva] Say status 1")

    posted = server.post_all(name, "comment")

    assert posted.ok, posted.body
    coduck.ok(repo.worktree, "review", "pull")
    assert (repo.worktree / "doc.md").read_text() == BOTH


def test_page_editor_does_not_save_over_a_draft_that_changed_under_it(repo, coduck, note, server, isolated, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    open_files(tab, server, name, "scratch")
    doc(tab).locator(cd("edit-file")).click()
    area(tab).fill(FIRST)
    tab.locator(cd("editor-save")).click()
    (draft,) = pump(tab, lambda: server.drafts(name))
    expect(tab.locator(cd("editor"))).to_have_count(0)
    doc(tab).locator(cd("edit-file")).click()
    expect(area(tab)).to_have_value(FIRST)
    area(tab).fill(FIRST + TYPED)
    server.put(f"/api/reviews/{name}/drafts/{draft['id']}", {"kind": "edit", "path": "doc.md", "commit": draft["commit"], "text": ELSEWHERE}).expect_ok()
    expect(doc(tab).locator(cd("edit-draft"))).to_contain_text("in a worktree of its own.")

    tab.locator(cd("editor-save")).click()

    expect(tab.locator("#toast")).to_contain_text(SEEN)
    assert [d["text"] for d in server.drafts(name)] == [ELSEWHERE]


def post_dialog(page):
    return page.get_by_role("dialog", name="Post your review")


def test_a_draft_built_on_a_pulled_edit_says_so_until_the_branch_holds_it(repo, coduck, note, server, isolated, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    open_files(tab, server, name, "direct")
    server.act_ok(name, "direct", "edit", path="doc.md", commit=g.head(repo.worktree), text=FIRST)
    (first,) = edits_of(server, name)
    expect(doc(tab).locator(cd("pending-edit"))).to_have_count(1)
    tab.locator("[data-cd=mode] [data-mode=scratch]").click()
    doc(tab).locator(cd("edit-file")).click()
    expect(area(tab)).to_have_value(FIRST)
    area(tab).fill(BOTH)
    tab.locator(cd("editor-save")).click()
    drafted = doc(tab).locator(cd("edit-draft"))
    expect(drafted).to_have_count(1)
    expect(tab.locator(cd("draft-held"))).to_have_count(0)
    held = f"built on edit {first['id']}, which coduck review pull took in and the branch does not hold yet"

    coduck.ok(repo.worktree, "review", "pull")

    expect(drafted.locator(cd("draft-held"))).to_contain_text(held)
    tab.locator(cd("post-all")).click()
    expect(post_dialog(tab).locator(cd("draft-held"))).to_contain_text(held)
    post_dialog(tab).locator("[data-act=modal-close]").first.click()
    expect(post_dialog(tab)).to_have_count(0)

    g.commit_staged(repo.worktree, "[Eva] Say status 1")

    expect(drafted.locator(cd("draft-held"))).to_have_count(0)
    tab.locator(cd("post-all")).click()
    expect(post_dialog(tab)).to_be_visible()
    expect(post_dialog(tab).locator(cd("draft-held"))).to_have_count(0)


def test_the_editor_opens_on_the_head_over_a_pending_edit_that_is_not_current(repo, coduck, note, server, isolated, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    open_files(tab, server, name, "direct")
    server.act_ok(name, "direct", "edit", path="doc.md", commit=g.head(repo.worktree), text=FIRST)
    (first,) = edits_of(server, name)
    moved = g.DOC_ON_BRANCH + "\nA line the agent adds.\n"
    g.commit_files(repo.worktree, {"doc.md": moved}, "Add a line to the guide")
    expect(doc(tab)).to_contain_text("A line the agent adds.")
    assert [e["current"] for e in edits_of(server, name)] == [False]

    doc(tab).locator(cd("edit-file")).click()

    expect(area(tab)).to_have_value(moved)
    area(tab).fill(moved + TYPED)
    tab.locator(cd("editor-save")).click()
    (made,) = pump(tab, lambda: [e for e in edits_of(server, name) if e["id"] != first["id"]])
    assert made["after"] == moved + TYPED
    assert {e["id"]: (e["state"], "replacedBy" in e) for e in server.review(name)["edits"]} == {first["id"]: ("pending", False), made["id"]: ("pending", False)}


def test_a_file_saved_back_as_the_head_has_it_in_scratch_drafts_a_withdraw_of_its_pending_edit(repo, coduck, note, server, isolated, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    open_files(tab, server, name, "direct")
    server.act_ok(name, "direct", "edit", path="doc.md", commit=g.head(repo.worktree), text=FIRST)
    (first,) = edits_of(server, name)
    expect(doc(tab).locator(cd("pending-edit"))).to_have_count(1)
    tab.locator("[data-cd=mode] [data-mode=scratch]").click()
    doc(tab).locator(cd("edit-file")).click()
    expect(area(tab)).to_have_value(FIRST)
    area(tab).fill(g.DOC_ON_BRANCH)

    tab.locator(cd("editor-save")).click()

    (draft,) = pump(tab, lambda: server.drafts(name))
    assert (draft["kind"], draft["edit"]) == ("withdraw", first["id"])
    expect(tab.locator("#toast")).to_contain_text("The file is as the branch has it again.")
    assert [e["id"] for e in edits_of(server, name)] == [first["id"]]
    server.post_all(name, "comment").expect_ok()
    assert [e["id"] for e in edits_of(server, name, "withdrawn")] == [first["id"]]
