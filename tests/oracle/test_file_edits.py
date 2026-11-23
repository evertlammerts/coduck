"""Rules 22 and 23: an edit can add or remove a file, and can replace pending edits of its file."""

import gitfixtures as g

NEW = "tasks/notes.md"
NEW_TEXT = "# Notes\n\nA file that Evert added.\n"


def edits_of(server, repo, path: str) -> list[dict]:
    return [e for e in server.review(repo.name, 1)["edits"] if e["path"] == path]


def pending_edit(server, repo, path: str, text: str | None, **fields) -> str:
    """Has Evert edit, add or remove a file of the branch in direct mode and returns the edit's id."""
    made = server.act_ok(repo.name, 1, "direct", "edit", path=path, commit=g.head(repo.worktree), text=text, **fields)
    return made.json["edit"]


def test_edit_adds_a_file(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    refs_before = g.refs(repo.root)

    edit = pending_edit(server, repo, NEW, NEW_TEXT)

    review = g.read_review(repo.root, 1)
    record = review.edits[edit]
    assert (record["commit"], record["path"], record["state"], record["change"]) == (head, NEW, "pending", "add")
    assert review.files[f"edits/{edit}.text"] == NEW_TEXT
    assert f"edits/{edit}.base" not in review.files
    assert "new file mode 100644" in review.patches[edit]
    assert g.apply_patch(repo.root, head, review.patches[edit], NEW) == NEW_TEXT
    assert {name: sha for name, sha in g.refs(repo.root).items() if name != "refs/redline/1"} == {name: sha for name, sha in refs_before.items() if name != "refs/redline/1"}
    assert g.status(repo.worktree) == ""
    (shown,) = edits_of(server, repo, NEW)
    assert (shown["change"], shown["after"], shown["current"]) == ("add", NEW_TEXT, True)
    printed = redline.ok(repo.worktree, "show", "-u").out
    assert NEW in printed and "new file mode 100644" in printed


def test_edit_removes_a_file(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)

    edit = pending_edit(server, repo, "notes.txt", None)

    review = g.read_review(repo.root, 1)
    assert review.edits[edit]["change"] == "remove"
    assert review.edits[edit]["state"] == "pending"
    assert review.files[f"edits/{edit}.base"] == g.NOTES_ON_BRANCH
    assert f"edits/{edit}.text" not in review.files
    assert "deleted file mode 100644" in review.patches[edit]
    assert g.apply_patch(repo.root, head, review.patches[edit], "notes.txt") is None
    assert g.rev_parse(repo.root, "feature") == head
    (shown,) = edits_of(server, repo, "notes.txt")
    assert (shown["change"], shown["after"], shown["current"]) == ("remove", None, True)


def test_added_file_under_a_file_is_refused(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    before = g.rev_parse(repo.root, "refs/redline/1")

    under_a_file = server.act(repo.name, 1, "direct", "edit", path="doc.md/part.md", commit=head, text="x\n")
    drafted = server.act(repo.name, 1, "scratch", "edit", path="doc.md/part.md", commit=head, text="x\n")

    assert under_a_file.status == 400, under_a_file.body
    assert drafted.status == 400, drafted.body
    assert g.rev_parse(repo.root, "refs/redline/1") == before
    assert server.drafts(repo.name) == []


def test_removal_of_a_missing_file_is_refused(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    before = g.rev_parse(repo.root, "refs/redline/1")

    missing = server.act(repo.name, 1, "direct", "edit", path=NEW, commit=head, text=None)

    assert missing.status == 400, missing.body
    assert g.rev_parse(repo.root, "refs/redline/1") == before


def test_drafted_add_and_remove_wait_for_post_all(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    before = g.rev_parse(repo.root, "refs/redline/1")

    added = server.act(repo.name, 1, "scratch", "edit", path=NEW, commit=head, text=NEW_TEXT)
    removed = server.act(repo.name, 1, "scratch", "edit", path="notes.txt", commit=head, text=None)

    assert added.ok and removed.ok, (added.body, removed.body)
    assert g.rev_parse(repo.root, "refs/redline/1") == before
    drafts = {d["path"]: d for d in server.drafts(repo.name)}
    assert drafts[NEW]["text"] == NEW_TEXT and drafts[NEW]["current"] is True
    assert drafts["notes.txt"]["text"] is None and drafts["notes.txt"]["current"] is True
    assert "+# Notes" in drafts[NEW]["patch"]
    assert "-alpha" in drafts["notes.txt"]["patch"]

    posted = server.post_all(repo.name, 1, "comment")

    assert posted.ok, posted.body
    review = g.read_review(repo.root, 1)
    assert g.commit_info(repo.root, "refs/redline/1").parents == [before]
    assert sorted((e["path"], e["change"], e["state"]) for e in review.edits.values()) == [("notes.txt", "remove", "pending"), (NEW, "add", "pending")]
    assert server.drafts(repo.name) == []


def test_pull_applies_an_added_and_a_removed_file(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    added = pending_edit(server, repo, NEW, NEW_TEXT)
    removed = pending_edit(server, repo, "notes.txt", None)
    head = g.head(repo.worktree)

    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert g.head(repo.worktree) == head
    assert (repo.worktree / NEW).read_text() == NEW_TEXT
    assert not (repo.worktree / "notes.txt").exists()
    assert g.status(repo.worktree) == f"D  notes.txt\nA  {NEW}\n"
    review = g.read_review(repo.root, 1)
    assert review.edits[added]["state"] == "taken"
    assert review.edits[removed]["state"] == "taken"


def test_pull_takes_a_removal_the_branch_already_made(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    removed = pending_edit(server, repo, "notes.txt", None)
    added = pending_edit(server, repo, NEW, NEW_TEXT)
    g.commit_files(repo.worktree, {"notes.txt": None, NEW: NEW_TEXT}, "Drop the notes and add the new file")

    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert g.status(repo.worktree) == ""
    review = g.read_review(repo.root, 1)
    assert review.edits[removed]["state"] == "taken"
    assert review.edits[added]["state"] == "taken"


def test_pull_leaves_a_removal_of_a_changed_file_pending(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    removed = pending_edit(server, repo, "notes.txt", None)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a note")
    head = g.head(repo.worktree)

    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 1
    assert "notes.txt" in pulled.out + pulled.err
    assert g.head(repo.worktree) == head
    assert g.status(repo.worktree) == ""
    assert g.read_review(repo.root, 1).edits[removed]["state"] == "pending"
    (shown,) = edits_of(server, repo, "notes.txt")
    assert shown["current"] is False


def test_edits_say_whether_they_are_current(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    doc = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    pending_edit(server, repo, "doc.md", doc)
    server.act_ok(repo.name, 1, "scratch", "edit", path="calc.py", commit=head, text=g.CALC_ON_BRANCH + "\n# a note\n")

    (posted,) = edits_of(server, repo, "doc.md")
    (drafted,) = server.drafts(repo.name)
    assert (posted["change"], posted["after"], posted["current"]) == ("edit", doc, True)
    assert drafted["current"] is True

    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH + "\nOne more line.\n", "calc.py": g.CALC_ON_BRANCH + "\n# another\n"}, "Change both files")

    (posted,) = edits_of(server, repo, "doc.md")
    (drafted,) = server.drafts(repo.name)
    assert posted["current"] is False
    assert drafted["current"] is False


def test_edit_replaces_a_pending_edit_of_its_file(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first_text = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    both_text = first_text.replace("in its own worktree.", "in a worktree of its own.")
    first = pending_edit(server, repo, "doc.md", first_text)
    before = g.rev_parse(repo.root, "refs/redline/1")

    second = pending_edit(server, repo, "doc.md", both_text, replaces=[first])

    review = g.read_review(repo.root, 1)
    assert g.commit_info(repo.root, "refs/redline/1").parents == [before]
    assert review.edits[first]["state"] == "withdrawn"
    assert review.edits[first]["replacedBy"] == second
    assert review.edits[second]["state"] == "pending"

    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert (repo.worktree / "doc.md").read_text() == both_text
    assert g.status(repo.worktree) == "M  doc.md\n"


def test_replacing_an_edit_of_another_file_is_refused(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    other = pending_edit(server, repo, "calc.py", g.CALC_ON_BRANCH + "\n# a note\n")
    before = g.rev_parse(repo.root, "refs/redline/1")
    doc = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")

    of_another_file = server.act(repo.name, 1, "direct", "edit", path="doc.md", commit=head, text=doc, replaces=[other])
    unknown = server.act(repo.name, 1, "direct", "edit", path="doc.md", commit=head, text=doc, replaces=["0" * 8])
    no_list = server.act(repo.name, 1, "direct", "edit", path="doc.md", commit=head, text=doc, replaces=other)

    assert (of_another_file.status, unknown.status, no_list.status) == (400, 400, 400), (of_another_file.body, unknown.body, no_list.body)
    assert g.rev_parse(repo.root, "refs/redline/1") == before


def test_edit_built_on_a_pulled_edit_waits_for_its_commit(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    first_text = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    back_and_more = g.DOC_ON_BRANCH.replace("in its own worktree.", "in a worktree of its own.")
    first = pending_edit(server, repo, "doc.md", first_text)
    drafted = server.act(repo.name, 1, "scratch", "edit", path="doc.md", commit=head, text=back_and_more, replaces=[first])
    assert drafted.ok, drafted.body
    redline.ok(repo.worktree, "pull")
    before = g.rev_parse(repo.root, "refs/redline/1")

    direct = server.act(repo.name, 1, "direct", "edit", path="doc.md", commit=head, text=back_and_more, replaces=[first])
    posted = server.post_all(repo.name, 1, "comment")

    assert (direct.status, posted.status) == (409, 409)
    assert "the branch does not hold yet" in direct.json["error"] and first in posted.json["error"]
    assert g.rev_parse(repo.root, "refs/redline/1") == before
    assert len(server.drafts(repo.name)) == 1

    committed = g.commit_staged(repo.worktree, "[Evert] Say status 1")
    posted = server.post_all(repo.name, 1, "comment")

    assert posted.ok, posted.body
    review = g.read_review(repo.root, 1)
    (second,) = [eid for eid in review.edits if eid != first]
    assert review.edits[first]["state"] == "taken" and "replacedBy" not in review.edits[first]
    assert (review.edits[second]["state"], review.edits[second]["commit"]) == ("pending", committed)

    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert (repo.worktree / "doc.md").read_text() == back_and_more


def test_draft_built_on_a_pulled_edit_can_take_it_back_whole(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    first_text = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    first = pending_edit(server, repo, "doc.md", first_text)
    drafted = server.act_ok(repo.name, 1, "scratch", "edit", path="doc.md", commit=head, text=first_text + "\nMore.\n", replaces=[first])
    (draft,) = server.drafts(repo.name)
    redline.ok(repo.worktree, "pull")
    g.commit_staged(repo.worktree, "[Evert] Say status 1")

    changed = server.put(f"/api/reviews/{repo.name}/1/drafts/{draft['id']}", {"kind": "edit", "path": "doc.md", "commit": head, "text": g.DOC_ON_BRANCH, "replaces": [first]})
    without_a_pulled_edit = server.act(repo.name, 1, "scratch", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH)

    assert drafted.ok and changed.ok, changed.body
    assert without_a_pulled_edit.status == 400
    server.post_all(repo.name, 1, "comment").expect_ok()
    redline.ok(repo.worktree, "pull")
    assert (repo.worktree / "doc.md").read_text() == g.DOC_ON_BRANCH


def test_edit_built_on_a_pulled_edit_is_refused_when_the_branch_holds_the_file_otherwise(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    first_text = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    second_text = first_text.replace("in its own worktree.", "in a worktree of its own.")
    on_the_first = g.DOC_ON_BRANCH + "\nA line more.\n"
    first = pending_edit(server, repo, "doc.md", first_text)
    second = pending_edit(server, repo, "doc.md", second_text, replaces=[first])
    redline.ok(repo.worktree, "pull")
    g.commit_staged(repo.worktree, "[Evert] Say status 1, in a worktree of its own")

    on_a_replaced_edit = server.act(repo.name, 1, "direct", "edit", path="doc.md", commit=head, text=on_the_first, replaces=[first])
    g.commit_files(repo.worktree, {"doc.md": second_text + "\nThe agent went on.\n"}, "Go on")
    on_a_file_that_moved_on = server.act(repo.name, 1, "direct", "edit", path="doc.md", commit=head, text=on_the_first, replaces=[second])

    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH}, "Put the file back as it was")
    on_a_file_put_back = server.act(repo.name, 1, "direct", "edit", path="doc.md", commit=head, text=on_the_first, replaces=[second])

    assert (on_a_replaced_edit.status, on_a_file_that_moved_on.status, on_a_file_put_back.status) == (409, 409, 409)
    assert f"edit {first}, replaced since by edit {second}" in on_a_replaced_edit.json["error"]
    assert "the branch does not hold the file as that edit left it" in on_a_file_that_moved_on.json["error"]
    assert "the branch does not hold the file as that edit left it" in on_a_file_put_back.json["error"]
    assert {eid: e["state"] for eid, e in g.read_review(repo.root, 1).edits.items()} == {first: "withdrawn", second: "taken"}


def test_drafted_edit_replaces_at_post_all(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    first_text = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    both_text = first_text.replace("in its own worktree.", "in a worktree of its own.")
    first = pending_edit(server, repo, "doc.md", first_text)

    drafted = server.act(repo.name, 1, "scratch", "edit", path="doc.md", commit=head, text=both_text, replaces=[first])

    assert drafted.ok, drafted.body
    assert g.read_review(repo.root, 1).edits[first]["state"] == "pending"
    (draft,) = server.drafts(repo.name)
    assert draft["replaces"] == [first]

    posted = server.post_all(repo.name, 1, "comment")

    assert posted.ok, posted.body
    review = g.read_review(repo.root, 1)
    (second,) = [eid for eid in review.edits if eid != first]
    assert review.edits[first]["state"] == "withdrawn"
    assert review.edits[first]["replacedBy"] == second
    assert review.edits[second]["state"] == "pending"


def test_added_file_in_a_git_folder_is_refused(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    before = g.rev_parse(repo.root, "refs/redline/1")

    as_git_reads_it = (".git/hooks/post-checkout", "sub/.GIT/config", "sub/.git./x.md", "sub/.git /x.md", "sub/GIT~1/x.md", "sub/.git . ./x.md", "sub/.git:stream/x.md", "sub\\.git\\x.md", "sub/.git:a\nb/x.md")
    refused = [server.act(repo.name, 1, mode, "edit", path=path, commit=head, text="x\n").status for path in as_git_reads_it for mode in ("direct", "scratch")]

    assert refused == [400] * 2 * len(as_git_reads_it)
    assert g.rev_parse(repo.root, "refs/redline/1") == before

    beside = (".github/x.md", "sub/.gitx/x.md", "sub/git~2/x.md", "sub/a.git/x.md", "sub/.g\u0131t/x.md")
    for path in beside:
        server.act_ok(repo.name, 1, "direct", "edit", path=path, commit=head, text="x\n")
    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert g.staged_paths(repo.worktree) == sorted(beside)


def test_removal_of_a_file_that_is_no_text_is_refused(repo, redline, server, note):
    (repo.worktree / "raw.bin").write_bytes(b"\x00\x01\x02")
    g.git(repo.worktree, "add", "raw.bin")
    g.commit_staged(repo.worktree, "Add a binary file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))

    refused = server.act(repo.name, 1, "direct", "edit", path="raw.bin", commit=g.head(repo.worktree), text=None)

    assert refused.status == 400, refused.body


def test_pull_of_an_added_file_the_branch_also_gained(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    clashing = pending_edit(server, repo, NEW, NEW_TEXT)
    blocked = pending_edit(server, repo, "tasks/other.md", "# Other\n")
    g.commit_files(repo.worktree, {NEW: "# Notes\n\nA file the agent added.\n"}, "Add the notes another way")
    (repo.worktree / "tasks" / "other.md").write_text("an untracked file in the way\n")

    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 1
    review = g.read_review(repo.root, 1)
    assert review.edits[clashing]["state"] == "taken"
    assert "<<<<<<<" in (repo.worktree / NEW).read_text()
    assert review.edits[blocked]["state"] == "pending"


def test_pull_takes_a_removal_when_a_folder_took_the_files_place(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    removed = pending_edit(server, repo, "notes.txt", None)
    g.commit_files(repo.worktree, {"notes.txt": None}, "Drop the notes")
    g.commit_files(repo.worktree, {"notes.txt/inner.txt": "inside\n"}, "Make the notes a folder")

    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert g.read_review(repo.root, 1).edits[removed]["state"] == "taken"
    assert g.status(repo.worktree) == ""


def test_an_edit_is_not_current_when_its_path_is_no_plain_file_or_the_branch_is_gone(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    pending_edit(server, repo, NEW, NEW_TEXT)
    server.act_ok(repo.name, 1, "scratch", "edit", path="other/new.md", commit=head, text="y\n")
    assert [e["current"] for e in edits_of(server, repo, NEW)] == [True]
    assert [d["current"] for d in server.drafts(repo.name)] == [True]

    g.commit_files(repo.worktree, {f"{NEW}/child.md": "now a folder\n", "other": "now a file\n"}, "Put a folder and a file in the way")

    assert [e["current"] for e in edits_of(server, repo, NEW)] == [False]
    assert [d["current"] for d in server.drafts(repo.name)] == [False]

    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")

    assert [e["current"] for e in edits_of(server, repo, NEW)] == [False]
    assert [d["current"] for d in server.drafts(repo.name)] == [False]


def test_a_draft_says_what_it_does_to_its_file(repo, redline, server, note):
    (repo.worktree / "empty.md").write_text("")
    g.git(repo.worktree, "add", "empty.md")
    g.commit_staged(repo.worktree, "Add an empty file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)

    server.act_ok(repo.name, 1, "scratch", "edit", path="new-empty.md", commit=head, text="")
    server.act_ok(repo.name, 1, "scratch", "edit", path="empty.md", commit=head, text=None)
    server.act_ok(repo.name, 1, "scratch", "edit", path="doc.md", commit=head, text=g.DOC_ON_BRANCH + "more\n", replaces=[])

    drafts = {d["path"]: d for d in server.drafts(repo.name)}
    assert {path: d["change"] for path, d in drafts.items()} == {"new-empty.md": "add", "empty.md": "remove", "doc.md": "edit"}
    assert "replaces" not in drafts["doc.md"]


def test_a_taken_edit_is_current_until_the_branch_holds_it(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    doc = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    pending_edit(server, repo, "doc.md", doc)
    held = pending_edit(server, repo, "calc.py", g.CALC_ON_BRANCH + "\n# a note\n")
    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH + "\n# a note\n"}, "Add the note the edit adds")

    redline.ok(repo.worktree, "pull")

    (taken,) = edits_of(server, repo, "doc.md")
    (already,) = edits_of(server, repo, "calc.py")
    assert (taken["state"], taken["current"]) == ("taken", True)
    assert (already["id"], already["state"], already["current"]) == (held, "taken", False)

    g.commit_staged(repo.worktree, "[Evert] Say status 1")

    assert edits_of(server, repo, "doc.md")[0]["current"] is False


def test_a_taken_edit_waits_for_its_commit_only_until_the_branch_moves(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    pending_edit(server, repo, "doc.md", g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1."))
    redline.ok(repo.worktree, "pull")
    assert edits_of(server, repo, "doc.md")[0]["current"] is True

    g.commit_only(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "A commit of something else")

    assert edits_of(server, repo, "doc.md")[0]["current"] is False


def test_an_added_file_is_not_current_below_a_folder_another_edit_names(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    pending_edit(server, repo, "tasks", "a file named as a folder will be\n")
    pending_edit(server, repo, "tasks/inside.md", "inside\n")
    assert [e["current"] for path in ("tasks", "tasks/inside.md") for e in edits_of(server, repo, path)] == [True, True]

    g.commit_files(repo.worktree, {"tasks/other.md": "the folder exists now\n"}, "Make tasks a folder")

    assert [e["current"] for e in edits_of(server, repo, "tasks")] == [False]
    assert [e["current"] for e in edits_of(server, repo, "tasks/inside.md")] == [True]
