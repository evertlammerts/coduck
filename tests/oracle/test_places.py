"""Rule 49: an outdated thread sits where the diff put its lines."""

import json

import pytest

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st

TROUBLESHOOTING = (21, 22)
REMOVED = "Run the command in a worktree."
SUGGESTION = "Swap them.\n\n```suggestion\n    return b + a\n```"

# Two lines above every thread, so that no place is the lines the thread was written on.
ABOVE = ("# Field guide\n", "# Field guide\n\nVersion two of the guide.\n")

REPLACED = {
    "one line by one": ((16, 16), [("in its own worktree.", "in a worktree of its own.")], (18, 18)),
    "one line by several": ((16, 16), [("in its own worktree. Read", "in its own worktree.\nRead")], (18, 19)),
    "several lines by fewer": (TROUBLESHOOTING, [("error output\nand exits", "error output and exits")], (23, 23)),
    "a thread across two hunks": ((8, 12), [("run it once.", "run it one time."), ("- another item", "- a second item")], (10, 14)),
    "a line inserted between its lines": (TROUBLESHOOTING, [("error output\nand exits", "error output\nand on its log,\nand exits")], (23, 25)),
    "one line of a block that was rewritten": (
        (22, 22),
        [("When the command fails, it says why on its error output\nand exits with a status other than zero.\n", "On failure the command says why on its\nerror output, and it exits with a status\nother than zero.\n")],
        (23, 25),
    ),
}

# The notes before the thread is written on them, its lines, the notes after, and the place.
ENDS = {
    "a file replaced whole": (g.NOTES_ON_BRANCH, (2, 3), "one\ntwo\n", (1, 2)),
    "a file reduced to one line": (g.NOTES_ON_BRANCH, (3, 4), "alpha\n", (1, 1)),
    "a final newline added": ("alpha\nbeta\ngamma\ndelta", (3, 4), "alpha\nalpha two\nbeta\ngamma\ndelta\n", (4, 5)),
    "a final newline dropped": (g.NOTES_ON_BRANCH, (3, 4), "alpha\nalpha two\nbeta\ngamma\ndelta", (4, 5)),
    "no final newline at either end": ("alpha\nbeta\ngamma\ndelta", (3, 4), "alpha\nalpha two\nbeta\ngamma\nDelta", (4, 5)),
}


def lines(first: int, last: int) -> dict:
    return {"startLine": first, "endLine": last}


def rewritten(text: str, *changes: tuple[str, str]) -> str:
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def where(thread: dict) -> tuple[bool, dict | None, dict | None]:
    return thread["outdated"], thread["position"], thread["place"]


@pytest.mark.parametrize("case", REPLACED)
def test_an_outdated_thread_sits_on_the_lines_that_replaced_its_own(repo, coduck, server, note, case):
    anchored, changes, place = REPLACED[case]
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=anchored, commit=head, body="On these lines.")
    g.commit_files(repo.worktree, {"doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE, *changes)}, "Change the guide")

    thread = server.thread(name, tid)

    assert where(thread) == (True, None, lines(*place))
    assert (thread["anchor"]["startLine"], thread["anchor"]["endLine"]) == anchored
    assert thread["events"][0]["lines"] == g.DOC_ON_BRANCH.splitlines()[anchored[0] - 1 : anchored[1]]


@pytest.mark.parametrize("case", ENDS)
def test_an_outdated_thread_on_a_file_rewritten_whole_or_at_its_end_has_a_place(repo, coduck, server, note, case):
    before, anchored, after, place = ENDS[case]
    if before != g.NOTES_ON_BRANCH:
        g.commit_files(repo.worktree, {"notes.txt": before}, "Drop the final newline of the notes")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="notes.txt", side="new", lines=anchored, commit=g.head(repo.worktree), body="On these notes.")
    g.commit_files(repo.worktree, {"notes.txt": after}, "Change the notes")

    assert where(server.thread(name, tid)) == (True, None, lines(*place))


def test_an_outdated_thread_on_deleted_lines_sits_where_the_deletion_follows(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    on_list = server.new_thread(name, path="doc.md", side="new", lines=(11, 12), commit=head, body="On the list.")
    on_title = server.new_thread(name, path="doc.md", side="new", lines=(1, 1), commit=head, body="On the title.")
    on_the_last = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="On the last lines.")
    section = "\n## Troubleshooting\n\nWhen the command fails, it says why on its error output\nand exits with a status other than zero.\n"
    g.commit_files(repo.worktree, {"doc.md": rewritten(g.DOC_ON_BRANCH, ("# Field guide\n\n", ""), ("- one item\n- another item\n", ""), (section, ""))}, "Drop the title, the list and the last section")

    in_the_middle = server.thread(name, on_list)
    at_the_top = server.thread(name, on_title)
    at_the_end = server.thread(name, on_the_last)

    assert where(in_the_middle) == (True, None, lines(8, 8))
    assert where(at_the_top) == (True, None, lines(1, 1))
    assert where(at_the_end) == (True, None, lines(13, 13))


def remove_the_file(repo, server, name: str, head: str) -> str:
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    g.commit_files(repo.worktree, {"notes.txt": None}, "Remove the notes")
    return tid


def rename_the_file(repo, server, name: str, head: str) -> str:
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    g.rename_file(repo.worktree, "notes.txt", "list.txt", "Rename the notes")
    return tid


def empty_the_file(repo, server, name: str, head: str) -> str:
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    g.commit_files(repo.worktree, {"notes.txt": ""}, "Empty the notes")
    return tid


def replace_a_link_with_a_file(repo, server, name: str, head: str) -> str:
    (repo.worktree / "link").symlink_to("notes.txt")
    g.git(repo.worktree, "add", "link")
    head = g.commit_staged(repo.worktree, "Link the notes")
    tid = server.new_thread(name, path="link", side="new", lines=(1, 1), commit=head, body="Why a link?")
    (repo.worktree / "link").unlink()
    g.commit_files(repo.worktree, {"link": "one\ntwo\n"}, "Make the link a file")
    return tid


def replace_the_file_with_a_link(repo, server, name: str, head: str) -> str:
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    (repo.worktree / "notes.txt").unlink()
    (repo.worktree / "notes.txt").symlink_to("doc.md")
    g.git(repo.worktree, "add", "notes.txt")
    g.commit_staged(repo.worktree, "Make the notes a link")
    return tid


def prune_the_commit(repo, server, name: str, head: str) -> str:
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    g.replace_last_commit(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH.replace("delta", "Delta")}, "Edit the guide, the calculator and the notes")
    g.prune_unreachable(repo.root)
    assert not g.has_object(repo.root, head)
    return tid


def bring_the_old_line_back(repo, server, name: str, head: str) -> str:
    removed = g.line_number(g.DOC, REMOVED)
    tid = server.new_thread(name, path="doc.md", side="old", lines=(removed, removed), commit=g.merge_base(repo.root, "main", "feature"), body="Why drop this?")
    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("in its own worktree.", "in a worktree.")}, "Bring the old sentence back")
    return tid


@pytest.mark.parametrize("outdate", [remove_the_file, rename_the_file, empty_the_file, replace_a_link_with_a_file, replace_the_file_with_a_link, prune_the_commit, bring_the_old_line_back])
def test_an_outdated_thread_without_a_file_or_a_commit_has_no_place(repo, coduck, server, note, outdate):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = outdate(repo, server, name, g.head(repo.worktree))

    assert where(server.thread(name, tid)) == (True, None, None)


def test_a_place_is_no_position(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    suggested = server.new_thread(name, path="calc.py", side="new", lines=(2, 2), commit=head, body=SUGGESTION)
    current = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    removed = g.line_number(g.DOC, REMOVED)
    current_old = server.new_thread(name, path="doc.md", side="old", lines=(removed, removed), commit=g.merge_base(repo.root, "main", "feature"), body="Why drop this?")
    server.act_ok(name, "direct", "reply", thread="conversation", body="Nearly there.")
    g.commit_files(
        repo.worktree,
        {"calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return a + b + 0"), "doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE)},
        "Add a zero and a version line",
    )
    # The server records the new head within a turn, which moves the ref: recorded first, the ref then stands still.
    st.record_head(server, name).expect_ok()
    ref_before = g.rev_parse(store, g.review_ref(name))

    applied = {mode: server.act(name, mode, "apply", thread=suggested, message=0) for mode in ("direct", "scratch")}
    threads = {t["id"]: t for t in server.review(name)["threads"]}

    assert where(threads[suggested]) == (True, None, lines(2, 2))
    assert {mode: (r.status, "is outdated" in r.json["error"]) for mode, r in applied.items()} == {"direct": (400, True), "scratch": (400, True)}
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert server.drafts(name) == []
    assert where(threads[current]) == (False, lines(23, 24), lines(23, 24))
    assert where(threads[current_old]) == (False, lines(removed, removed), lines(removed, removed))
    assert (threads["conversation"]["position"], threads["conversation"]["place"]) == (None, None)


def test_an_outdated_description_thread_has_a_place(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    written_on = server.review(name)["descriptionBlob"]
    line = g.line_number(g.DESCRIPTION, "The notes gain a fourth item.")
    tid = server.new_thread(name, path=None, side="new", lines=(line, line), blob=written_on, body="Say which item.")
    changed = rewritten(g.DESCRIPTION, (f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n"), ("a fourth item.", "a fifth item."))
    coduck.ok(repo.worktree, "review", "text", note(changed))

    thread = server.thread(name, tid)

    assert where(thread) == (True, None, lines(line + 2, line + 2))
    assert changed.splitlines()[line + 1] == "The notes gain a fifth item."


def test_show_names_the_place_of_an_outdated_thread(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    threads = {
        "current": server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status."),
        "placed": server.new_thread(name, path="doc.md", side="new", lines=(16, 16), commit=head, body="Which worktree?"),
        "unplaced": server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?"),
    }
    g.commit_files(
        repo.worktree,
        {"doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE, ("in its own worktree. Read", "in its own worktree.\nRead")), "notes.txt": None},
        "Split a sentence and remove the notes",
    )

    shown = coduck.ok(repo.worktree, "review", "show").out.splitlines()
    as_json = {t["id"]: t for t in json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)["threads"]}
    helped = " ".join(coduck.ok(repo.worktree, "review", "show", "-h").out.split())

    assert f"thread {threads['current']} on doc.md, lines 21 to 22, open, now lines 24 to 25" in shown
    assert f"thread {threads['placed']} on doc.md, line 16, open, outdated, placed at lines 18 to 19" in shown
    assert f"thread {threads['unplaced']} on notes.txt, line 4, open, outdated" in shown
    assert {name: where(as_json[tid]) for name, tid in threads.items()} == {
        "current": (False, lines(24, 25), lines(24, 25)),
        "placed": (True, None, lines(18, 19)),
        "unplaced": (True, None, None),
    }
    assert ("outdated" in helped, "position" in helped, "place" in helped) == (True, True, True)
