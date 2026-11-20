"""Rule 3: anchors move with the text, or go outdated."""

import gitfixtures as g
from conftest import Server

TROUBLESHOOTING = (21, 22)


def test_anchor_follows_lines_shifted_by_an_insert_above(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    g.commit_files(
        repo.worktree,
        {"doc.md": g.DOC_ON_BRANCH.replace("# Field guide\n", "# Field guide\n\nVersion two of the guide.\n")},
        "Add a version line",
    )

    thread = server.thread(repo.name, 1, tid)

    assert thread["outdated"] is False
    assert thread["position"] == {"startLine": 23, "endLine": 24}
    assert thread["anchor"] == Server.anchor("doc.md", "new", TROUBLESHOOTING, head)
    assert thread["state"] == "open"


def test_anchor_outdated_when_its_line_changes(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?")
    renamed = g.CALC_ON_BRANCH.replace("def add(a, b):", "def plus(a, b):")
    g.commit_files(repo.worktree, {"calc.py": renamed}, "Rename add")
    assert server.thread(repo.name, 1, tid)["position"] == {"startLine": 2, "endLine": 2}
    g.commit_files(repo.worktree, {"calc.py": renamed.replace("return a + b", "return b + a")}, "Swap the operands")

    thread = server.thread(repo.name, 1, tid)

    assert thread["outdated"] is True
    assert thread["position"] is None
    assert thread["anchor"] == Server.anchor("calc.py", "new", (2, 2), head)
    assert thread["events"][0]["type"] == "open"
    assert thread["events"][0]["lines"] == ["    return a + b"]


def test_reindented_line_is_outdated(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    line = g.line_number(g.CALC_ON_BRANCH, "return sum(values)")
    tid = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(line, line), commit=head, body="What of an empty list?")
    g.commit_files(
        repo.worktree,
        {"calc.py": g.CALC_ON_BRANCH.replace("    return sum(values)", "  return sum(values)")},
        "Indent mean by two spaces",
    )

    thread = server.thread(repo.name, 1, tid)

    assert thread["outdated"] is True
    assert thread["position"] is None


def test_rewrapped_paragraph_is_outdated(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    rewrapped = g.DOC_ON_BRANCH.replace(
        "When the command fails, it says why on its error output\nand exits with a status other than zero.\n",
        "When the command fails, it says why on its error output and exits\nwith a status other than zero.\n",
    )
    assert rewrapped != g.DOC_ON_BRANCH
    g.commit_files(repo.worktree, {"doc.md": rewrapped}, "Rewrap the troubleshooting paragraph")

    thread = server.thread(repo.name, 1, tid)

    assert thread["outdated"] is True
    assert thread["position"] is None


def test_renamed_file_outdates_its_threads(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    on_notes = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    on_doc = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    g.rename_file(repo.worktree, "notes.txt", "list.txt", "Rename the notes")

    renamed = server.thread(repo.name, 1, on_notes)
    untouched = server.thread(repo.name, 1, on_doc)

    assert renamed["outdated"] is True
    assert renamed["position"] is None
    assert untouched["outdated"] is False
    assert untouched["position"] == {"startLine": 21, "endLine": 22}


def test_anchor_follows_its_lines_through_a_rebase(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    on_changed_lines = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(1, 1), commit=head, body="A good title.")
    g.commit_on_main(repo, {"doc.md": g.DOC.replace("# Field guide\n", "# The field guide\n\nVersion two.\n")}, "Retitle the guide")
    rebased = g.rebase(repo.worktree, "main")
    assert not g.is_ancestor(repo.root, head, rebased)
    assert g.has_object(repo.root, head)

    thread = server.thread(repo.name, 1, tid)
    changed = server.thread(repo.name, 1, on_changed_lines)

    assert thread["outdated"] is False
    assert thread["position"] == {"startLine": 23, "endLine": 24}
    assert thread["anchor"] == Server.anchor("doc.md", "new", TROUBLESHOOTING, head)
    assert (changed["outdated"], changed["position"]) == (True, None)


def test_anchor_outdated_when_its_commit_no_longer_exists(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Edit the guide, the calculator and the notes, and add a file")
    assert g.read_blob(repo.root, "feature", "doc.md") == g.DOC_ON_BRANCH
    assert server.thread(repo.name, 1, tid)["position"] == {"startLine": 21, "endLine": 22}
    g.prune_unreachable(repo.root)
    assert not g.has_object(repo.root, head)

    thread = server.thread(repo.name, 1, tid)

    assert thread["outdated"] is True
    assert thread["position"] is None
    assert thread["events"][0]["lines"] == g.DOC_ON_BRANCH.splitlines()[20:22]


def test_old_side_anchor_outdated_when_the_base_moves(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    written_against = g.merge_base(repo.root, "main", "feature")
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed, removed), commit=written_against, body="Why drop this?")
    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH + "\n\nZERO = 0\n"}, "Add a constant")
    assert server.thread(repo.name, 1, tid)["position"] == {"startLine": removed, "endLine": removed}
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    merged = g.merge_into_branch(repo.worktree, "main")
    assert g.merge_base(repo.root, "main", "feature") != written_against
    assert g.read_blob(repo.root, merged, "doc.md") == g.DOC_ON_BRANCH
    assert g.read_blob(repo.root, "main", "doc.md") == g.DOC

    thread = server.thread(repo.name, 1, tid)

    assert thread["outdated"] is True
    assert thread["position"] is None


def test_old_side_anchor_outdated_when_its_lines_come_back(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    written_against = g.merge_base(repo.root, "main", "feature")
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed, removed), commit=written_against, body="Why drop this?")
    assert server.thread(repo.name, 1, tid)["outdated"] is False
    g.commit_files(
        repo.worktree,
        {"doc.md": g.DOC_ON_BRANCH.replace("in its own worktree.", "in a worktree.")},
        "Bring the old sentence back",
    )

    thread = server.thread(repo.name, 1, tid)

    assert thread["outdated"] is True
    assert thread["position"] is None


def test_outdated_open_thread_counts_as_open(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?")
    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return b + a")}, "Swap the operands")

    thread = server.thread(repo.name, 1, tid)
    listed = [r for r in server.reviews()["reviews"] if r["repo"] == repo.name and r["number"] == 1]
    waiting = redline(repo.worktree, "show", "-u")

    assert thread["outdated"] is True
    assert thread["state"] == "open"
    assert [r["openThreads"] for r in listed] == [1]
    assert waiting.status == 0, waiting.err
    assert "Why not use sum?" in waiting.out

    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)

    assert [r["openThreads"] for r in server.reviews()["reviews"] if r["repo"] == repo.name] == [0]


def test_description_thread_follows_the_same_rule(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    written_on = g.commit_of(repo.root, "refs/redline/1")
    line = g.line_number(g.DESCRIPTION, "The notes gain a fourth item.")
    tid = server.new_thread(repo.name, 1, path=None, side="new", lines=(line, line), commit=written_on, body="Say which item.")
    assert "path" not in g.read_review(repo.root, 1).threads[tid][0]["anchor"]
    longer = g.DESCRIPTION.replace("calculator a mean.\n", "calculator a mean.\n\nThe guide also gains a version line.\n")
    redline.ok(repo.worktree, "describe", note(longer))

    shifted = server.thread(repo.name, 1, tid)

    assert shifted["outdated"] is False
    assert shifted["position"] == {"startLine": line + 2, "endLine": line + 2}
    assert shifted["anchor"] == Server.anchor(None, "new", (line, line), written_on)

    redline.ok(repo.worktree, "describe", note(longer.replace("a fourth item.", "a fifth item.")))

    changed = server.thread(repo.name, 1, tid)

    assert changed["outdated"] is True
    assert changed["position"] is None
