"""Rule 88 on the server: beside the files a review changes, its view names the files at the head of the branch that
it does not change and that hold a thread, a drafted thread or a pending edit, and the file of each answers with its
text at the head on both sides and no hunks."""

import json

import gitfixtures as g

SAME = "one\ntwo\nthree\nfour\n"


def unchanged(path: str, binary: bool = False) -> dict:
    return {"path": path, "status": None, "additions": 0, "deletions": 0, "binary": binary, "language": "plaintext"}


def kept(repo, files) -> str:
    """Commits the files on main and merges main into the branch, so that the review does not change them, and
    returns the branch head."""
    g.commit_on_main(repo, files, "Add files both sides keep")
    return g.merge_into_branch(repo.worktree, "main")


def edit_of(server, repo, path: str) -> str:
    (found,) = [e["id"] for e in server.review(repo.name)["edits"] if e["path"] == path]
    return found


def test_the_review_view_names_the_unchanged_files_that_hold_threads_drafts_or_edits(repo, coduck, server, note):
    g.commit_files(repo.worktree, {"gone.txt": "gone\n"}, "Add a file the branch drops again")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = kept(repo, dict.fromkeys(("thread.txt", "drafted.txt", "edited.txt", "drafted-edit.txt", "withdrawn.txt", "taken.txt", "withdrawing.txt"), SAME))
    server.new_thread(repo.name, 1, path="gone.txt", side="new", lines=(1, 1), commit=head, body="Is this file needed?")
    head = g.commit_files(repo.worktree, {"gone.txt": None}, "Drop the file again")
    before = server.review(repo.name)["files"]
    for path in ("taken.txt", "withdrawing.txt"):
        server.act_ok(repo.name, 1, "direct", "edit", path=path, commit=head, text="taken\n")
    server.act_ok(repo.name, 1, "scratch", "withdraw", edit=edit_of(server, repo, "withdrawing.txt"))
    coduck.ok(repo.worktree, "pull")
    server.new_thread(repo.name, 1, path="thread.txt", side="new", lines=(2, 2), commit=head, body="On two.")
    server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(21, 21), commit=head, body="On a changed file.")
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=server.anchor("drafted.txt", "new", (3, 3), head), body="A drafted thread.")
    server.act_ok(repo.name, 1, "direct", "edit", path="edited.txt", commit=head, text="edited\n")
    server.act_ok(repo.name, 1, "scratch", "edit", path="drafted-edit.txt", commit=head, text="drafted\n")
    server.act_ok(repo.name, 1, "direct", "edit", path="withdrawn.txt", commit=head, text="withdrawn\n")
    server.act_ok(repo.name, 1, "direct", "withdraw", edit=edit_of(server, repo, "withdrawn.txt"))

    view = server.review(repo.name)

    assert view["unchangedFiles"] == [unchanged(path) for path in ("drafted-edit.txt", "drafted.txt", "edited.txt", "thread.txt", "withdrawing.txt")]
    assert view["files"] == before


# Drafts the drafts file may hold that no check of the server lets in today: a thread without an anchor or with none
# at all, a withdraw of an edit the review never had, and an edit whose path is no text.
UNREADABLE_DRAFTS = [
    {"id": "d1", "kind": "thread", "body": "No anchor."},
    {"id": "d2", "kind": "thread", "anchor": None, "body": "An empty anchor."},
    {"id": "d3", "kind": "withdraw", "edit": "deadbeef"},
    {"id": "d4", "kind": "edit", "path": 5, "commit": "0" * 40, "text": "five\n"},
]


def test_a_draft_that_names_no_file_fails_no_read_and_gives_no_card(repo, coduck, server, note, isolated):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    kept(repo, {"same.txt": SAME})
    isolated.drafts_dir.mkdir(parents=True, exist_ok=True)
    (isolated.drafts_dir / f"{g.history(repo.root, 'refs/coduck/1')[-1]}.json").write_text(json.dumps(UNREADABLE_DRAFTS))

    view = server.get(f"/api/reviews/{repo.name}/1")

    assert view.status == 200, view.body
    assert ([d["id"] for d in view.json["drafts"]], view.json["unchangedFiles"]) == (["d1", "d2", "d3", "d4"], [])


def test_a_link_at_the_head_is_listed_and_served_as_a_changed_link_is(repo, coduck, server, note, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    main = g.checkout_worktree(repo, tmp_path / "main", "main")
    (main / "link.txt").symlink_to("notes.txt")
    g.git(main, "add", "link.txt")
    g.git(main, "commit", "-q", "-m", "Add a link")
    g.remove_worktree(repo, main)
    head = g.merge_into_branch(repo.worktree, "main")
    server.new_thread(repo.name, 1, path="link.txt", side="new", lines=(1, 1), commit=head, body="Why a link?")

    view = server.review(repo.name)
    shown = server.get(f"/api/reviews/{repo.name}/1/file?path=link.txt")

    assert view["unchangedFiles"] == [unchanged("link.txt")]
    assert shown.json == unchanged("link.txt") | {"oldText": "notes.txt", "newText": "notes.txt", "hunks": []}


def test_a_resolved_or_outdated_thread_keeps_its_file_listed(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = kept(repo, {"resolved.txt": SAME, "outdated.txt": SAME})
    resolved = server.new_thread(repo.name, 1, path="resolved.txt", side="new", lines=(2, 2), commit=head, body="Settled.")
    server.act_ok(repo.name, 1, "direct", "resolve", thread=resolved)
    outdated = server.new_thread(repo.name, 1, path="outdated.txt", side="new", lines=(2, 2), commit=head, body="On two.")
    kept(repo, {"outdated.txt": SAME.replace("two", "TWO")})
    assert server.thread(repo.name, 1, outdated)["outdated"]

    view = server.review(repo.name)

    assert view["unchangedFiles"] == [unchanged("outdated.txt"), unchanged("resolved.txt")]


def test_unchanged_files_need_both_ends_of_the_span(repo, coduck, server, note):
    head = kept(repo, {"same.txt": SAME})
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(second, "open", note("# Add an unrelated file\n"))
    for number, commit in ((1, head), (2, g.head(second))):
        server.new_thread(repo.name, number, path="same.txt", side="new", lines=(2, 2), commit=commit, body=f"On review {number}.")
    server.done(repo.name, 2).expect_ok()
    g.commit_files(second, {"same.txt": None}, "Drop the kept file after the review")
    g.create_branch(repo.root, "to-delete", "main")
    server.post(f"/api/reviews/{repo.name}/1/base", {"base": "to-delete"}).expect_ok()
    g.delete_branch(repo.root, "to-delete")

    no_base = server.review(repo.name, 1)
    no_base_file = server.get(f"/api/reviews/{repo.name}/1/file?path=same.txt")
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    no_branch = server.review(repo.name, 1)
    done = server.review(repo.name, 2)

    assert (no_base["head"] is not None, no_base["mergeBase"], no_base["unchangedFiles"]) == (True, None, [])
    assert (no_base_file.status, no_base_file.json["error"]) == (404, "review 1 has no changes to show: its branch is gone, or its base is gone or shares no history with it")
    assert (no_branch["head"], no_branch["unchangedFiles"]) == (None, [])
    assert done["unchangedFiles"] == [unchanged("same.txt")]
    assert server.get(f"/api/reviews/{repo.name}/2/file?path=same.txt").json == unchanged("same.txt") | {"oldText": SAME, "newText": SAME, "hunks": []}


def test_a_file_that_joins_the_changes_leaves_the_unchanged_files(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = kept(repo, {"same.txt": SAME})
    server.new_thread(repo.name, 1, path="same.txt", side="new", lines=(2, 2), commit=head, body="On two.")

    g.commit_files(repo.worktree, {"same.txt": SAME + "five\n"}, "Add a line to the kept file")
    joined = server.review(repo.name)
    g.commit_files(repo.worktree, {"same.txt": SAME}, "Take the line back")
    left = server.review(repo.name)

    assert ([f["path"] for f in joined["files"]], joined["unchangedFiles"]) == (["calc.py", "doc.md", "notes.txt", "same.txt"], [])
    assert ([f["path"] for f in left["files"]], left["unchangedFiles"]) == (["calc.py", "doc.md", "notes.txt"], [unchanged("same.txt")])


def test_file_view_serves_an_unchanged_file_at_the_head_it_is_given(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    kept(repo, {"same.txt": SAME, "image.bin": "one\0\ntwo\n", "src/a.txt": "a\n"})
    read = server.review(repo.name)
    kept(repo, {"same.txt": "zero\n" + SAME})
    file = f"/api/reviews/{repo.name}/1/file?path="

    at_read = server.get(f"{file}same.txt&mergeBase={read['mergeBase']}&head={read['head']}")
    now = server.get(f"{file}same.txt")
    image = server.get(f"{file}image.bin")
    folder, missing, malformed = server.get(f"{file}src"), server.get(f"{file}nothing.txt"), server.get(f"{file}src//a.txt")

    assert at_read.json == unchanged("same.txt") | {"oldText": SAME, "newText": SAME, "hunks": []}
    assert now.json == unchanged("same.txt") | {"oldText": "zero\n" + SAME, "newText": "zero\n" + SAME, "hunks": []}
    assert image.json == unchanged("image.bin", binary=True) | {"oldText": None, "newText": None, "hunks": []}
    assert (folder.status, missing.status, malformed.status) == (404, 404, 400)


def test_a_thread_on_a_file_the_review_does_not_change_follows_its_lines_through_a_merge(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = kept(repo, {"same.txt": SAME})
    tid = server.new_thread(repo.name, 1, path="same.txt", side="new", lines=(2, 3), commit=head, body="On two and three.")

    kept(repo, {"same.txt": "zero\n" + SAME})
    moved = server.thread(repo.name, 1, tid)
    kept(repo, {"same.txt": "zero\n" + SAME.replace("three", "THREE")})
    rewritten = server.thread(repo.name, 1, tid)

    assert (moved["position"], moved["outdated"]) == ({"startLine": 3, "endLine": 4}, False)
    assert (rewritten["position"], rewritten["place"], rewritten["outdated"]) == (None, {"startLine": 3, "endLine": 4}, True)
