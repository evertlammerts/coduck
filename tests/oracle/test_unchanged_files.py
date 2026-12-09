"""Rule 88 on the server: beside the files a review changes, its view names the files at the head of the branch that
it does not change and that hold a thread, a drafted thread or a pending edit, and the file of each answers with its
text at the head on both sides and no hunks."""

import json

import gitfixtures as g
import statefixtures as sf

SAME = "one\ntwo\nthree\nfour\n"


def unchanged(path: str, binary: bool = False) -> dict:
    return {"path": path, "status": None, "additions": 0, "deletions": 0, "binary": binary, "language": "plaintext"}


def kept(repo, files) -> str:
    """Commits the files on main and merges main into the branch, so that the review does not change them, and
    returns the branch head."""
    g.commit_on_main(repo, files, "Add files both sides keep")
    return g.merge_into_branch(repo.worktree, "main")


def edit_of(server, name: str, path: str) -> str:
    (found,) = [e["id"] for e in server.review(name)["edits"] if e["path"] == path]
    return found


def test_the_review_view_names_the_unchanged_files_that_hold_threads_drafts_or_edits(repo, coduck, server, note):
    g.commit_files(repo.worktree, {"gone.txt": "gone\n"}, "Add a file the branch drops again")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = kept(repo, dict.fromkeys(("thread.txt", "drafted.txt", "edited.txt", "drafted-edit.txt", "withdrawn.txt", "taken.txt", "withdrawing.txt"), SAME))
    server.new_thread(name, path="gone.txt", side="new", lines=(1, 1), commit=head, body="Is this file needed?")
    head = g.commit_files(repo.worktree, {"gone.txt": None}, "Drop the file again")
    before = server.review(name)["files"]
    for path in ("taken.txt", "withdrawing.txt"):
        server.act_ok(name, "direct", "edit", path=path, commit=head, text="taken\n")
    server.act_ok(name, "scratch", "withdraw", edit=edit_of(server, name, "withdrawing.txt"))
    coduck.ok(repo.worktree, "review", "pull")
    server.new_thread(name, path="thread.txt", side="new", lines=(2, 2), commit=head, body="On two.")
    server.new_thread(name, path="doc.md", side="new", lines=(21, 21), commit=head, body="On a changed file.")
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("drafted.txt", "new", (3, 3), head), body="A drafted thread.")
    server.act_ok(name, "direct", "edit", path="edited.txt", commit=head, text="edited\n")
    server.act_ok(name, "scratch", "edit", path="drafted-edit.txt", commit=head, text="drafted\n")
    server.act_ok(name, "direct", "edit", path="withdrawn.txt", commit=head, text="withdrawn\n")
    server.act_ok(name, "direct", "withdraw", edit=edit_of(server, name, "withdrawn.txt"))

    view = server.review(name)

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
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    kept(repo, {"same.txt": SAME})
    isolated.drafts_dir.mkdir(parents=True, exist_ok=True)
    (isolated.drafts_dir / f"{g.version_of(store, g.history(store, g.review_ref(name))[-1])}.json").write_text(json.dumps(UNREADABLE_DRAFTS))

    view = server.get(f"/api/reviews/{name}")

    assert view.status == 200, view.body
    assert ([d["id"] for d in view.json["drafts"]], view.json["unchangedFiles"]) == (["d1", "d2", "d3", "d4"], [])


def test_a_link_at_the_head_is_listed_and_served_as_a_changed_link_is(repo, coduck, server, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    main = g.checkout_worktree(repo, tmp_path / "main", "main")
    (main / "link.txt").symlink_to("notes.txt")
    g.git(main, "add", "link.txt")
    g.git(main, "commit", "-q", "-m", "Add a link")
    g.remove_worktree(repo, main)
    head = g.merge_into_branch(repo.worktree, "main")
    server.new_thread(name, path="link.txt", side="new", lines=(1, 1), commit=head, body="Why a link?")

    view = server.review(name)
    shown = server.get(f"/api/reviews/{name}/file?path=link.txt")

    assert view["unchangedFiles"] == [unchanged("link.txt")]
    assert shown.json == unchanged("link.txt") | {"oldText": "notes.txt", "newText": "notes.txt", "hunks": []}


def test_a_resolved_or_outdated_thread_keeps_its_file_listed(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = kept(repo, {"resolved.txt": SAME, "outdated.txt": SAME})
    resolved = server.new_thread(name, path="resolved.txt", side="new", lines=(2, 2), commit=head, body="Settled.")
    server.act_ok(name, "direct", "resolve", thread=resolved)
    outdated = server.new_thread(name, path="outdated.txt", side="new", lines=(2, 2), commit=head, body="On two.")
    kept(repo, {"outdated.txt": SAME.replace("two", "TWO")})
    assert server.thread(name, outdated)["outdated"]

    view = server.review(name)

    assert view["unchangedFiles"] == [unchanged("outdated.txt"), unchanged("resolved.txt")]


def test_unchanged_files_need_both_ends_of_the_span(repo, coduck, server, note):
    head = kept(repo, {"same.txt": SAME})
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    first_name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add an unrelated file\n")))
    for n, (name, commit) in enumerate(((first_name, head), (second_name, g.head(second))), start=1):
        server.new_thread(name, path="same.txt", side="new", lines=(2, 2), commit=commit, body=f"On review {n}.")
    server.done(second_name).expect_ok()
    g.commit_files(second, {"same.txt": None}, "Drop the kept file after the review")
    g.create_branch(repo.root, "to-delete", "main")
    server.post(f"/api/reviews/{first_name}/base", {"base": "to-delete"}).expect_ok()
    g.delete_branch(repo.root, "to-delete")

    no_base = server.review(first_name)
    no_base_file = server.get(f"/api/reviews/{first_name}/file?path=same.txt")
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    no_branch = server.review(first_name)
    done = server.review(second_name)

    assert (no_base["head"] is not None, no_base["mergeBase"], no_base["unchangedFiles"]) == (True, None, [])
    assert (no_base_file.status, no_base_file.json["error"]) == (404, f"review {first_name} has no changes to show: its branch is gone, or its base is gone or shares no history with it")
    # With its branch gone the review shows the span it recorded, both of whose ends the clone holds, rule 355.
    assert (no_branch["head"], no_branch["unchangedFiles"]) == (head, [unchanged("same.txt")])
    assert done["unchangedFiles"] == [unchanged("same.txt")]
    assert server.get(f"/api/reviews/{second_name}/file?path=same.txt").json == unchanged("same.txt") | {"oldText": SAME, "newText": SAME, "hunks": []}


def test_a_file_that_joins_the_changes_leaves_the_unchanged_files(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = kept(repo, {"same.txt": SAME})
    server.new_thread(name, path="same.txt", side="new", lines=(2, 2), commit=head, body="On two.")

    g.commit_files(repo.worktree, {"same.txt": SAME + "five\n"}, "Add a line to the kept file")
    joined = server.review(name)
    g.commit_files(repo.worktree, {"same.txt": SAME}, "Take the line back")
    left = server.review(name)

    assert ([f["path"] for f in joined["files"]], joined["unchangedFiles"]) == (["calc.py", "doc.md", "notes.txt", "same.txt"], [])
    assert ([f["path"] for f in left["files"]], left["unchangedFiles"]) == (["calc.py", "doc.md", "notes.txt"], [unchanged("same.txt")])


def test_file_view_serves_an_unchanged_file_at_the_head_it_is_given(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    kept(repo, {"same.txt": SAME, "image.bin": "one\0\ntwo\n", "src/a.txt": "a\n"})
    read = server.review(name)
    kept(repo, {"same.txt": "zero\n" + SAME})
    file = f"/api/reviews/{name}/file?path="

    at_read = server.get(f"{file}same.txt&mergeBase={read['mergeBase']}&head={read['head']}")
    now = server.get(f"{file}same.txt")
    image = server.get(f"{file}image.bin")
    folder, missing, malformed = server.get(f"{file}src"), server.get(f"{file}nothing.txt"), server.get(f"{file}src//a.txt")

    assert at_read.json == unchanged("same.txt") | {"oldText": SAME, "newText": SAME, "hunks": []}
    assert now.json == unchanged("same.txt") | {"oldText": "zero\n" + SAME, "newText": "zero\n" + SAME, "hunks": []}
    assert image.json == unchanged("image.bin", binary=True) | {"oldText": None, "newText": None, "hunks": []}
    assert (folder.status, missing.status, malformed.status) == (404, 404, 400)


def test_a_thread_on_a_file_the_review_does_not_change_follows_its_lines_through_a_merge(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = kept(repo, {"same.txt": SAME})
    tid = server.new_thread(name, path="same.txt", side="new", lines=(2, 3), commit=head, body="On two and three.")

    kept(repo, {"same.txt": "zero\n" + SAME})
    moved = server.thread(name, tid)
    kept(repo, {"same.txt": "zero\n" + SAME.replace("three", "THREE")})
    rewritten = server.thread(name, tid)

    assert (moved["position"], moved["outdated"]) == ({"startLine": 3, "endLine": 4}, False)
    assert (rewritten["position"], rewritten["place"], rewritten["outdated"]) == (None, {"startLine": 3, "endLine": 4}, True)
