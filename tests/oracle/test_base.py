"""Rule 15: the base is part of the review."""

import gitfixtures as g
from conftest import AGENT

REMOVED = "Run the command in a worktree."


def test_open_records_the_base_as_a_full_ref(repo, redline, note):
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", main)
    g.fetched(repo.root, "upstream/release", main)
    g.git(repo.root, "tag", "v1", main)
    names = ["main", "refs/heads/main", "origin/main", "refs/remotes/upstream/release"]
    worktrees = [g.branch_worktree(repo, f"topic-{n}", {f"topic-{n}.txt": f"{n}\n"}, f"Add topic {n}") for n in range(len(names))]
    refs_before = g.refs(repo.root)

    refused = {name: redline(repo.worktree, "open", "-b", name, note(g.DESCRIPTION)) for name in ("nowhere", "main^", "HEAD", "v1", "refs/tags/v1")}

    assert {name: r.status for name, r in refused.items() if r.status != 1 or name not in r.err} == {}
    assert g.refs(repo.root) == refs_before

    opened = [redline(path, "open", "-b", name, note(f"# Topic {n}\n")) for n, (path, name) in enumerate(zip(worktrees, names, strict=True))]

    assert [r.status for r in opened] == [0, 0, 0, 0], [r.err for r in opened]
    assert [g.read_review(repo.root, n).review["base"] for n in (1, 2, 3, 4)] == [
        "refs/heads/main",
        "refs/heads/main",
        "refs/remotes/origin/main",
        "refs/remotes/upstream/release",
    ]


def test_default_base_is_origins_head_else_main_else_master(repo, redline, note):
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/trunk", main)
    g.set_remote_head(repo.root, "origin", "trunk")
    worktrees = [repo.worktree] + [g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for name in ("second", "third", "fourth")]

    from_origin = redline(worktrees[0], "open", note(g.DESCRIPTION))
    g.set_remote_head(repo.root, "origin", None)
    from_main = redline(worktrees[1], "open", note("# Add second\n"))
    g.rename_branch(repo.root, "main", "master")
    from_master = redline(worktrees[2], "open", note("# Add third\n"))
    g.rename_branch(repo.root, "master", "stable")
    without_a_default = redline(worktrees[3], "open", note("# Add fourth\n"))

    assert [r.status for r in (from_origin, from_main, from_master)] == [0, 0, 0], [r.err for r in (from_origin, from_main, from_master)]
    assert [g.read_review(repo.root, n).review["base"] for n in (1, 2, 3)] == ["refs/remotes/origin/trunk", "refs/heads/main", "refs/heads/master"]
    assert without_a_default.status == 1
    assert without_a_default.err.strip()
    assert set(g.refs(repo.root, "refs/redline/")) == {"refs/redline/1", "refs/redline/2", "refs/redline/3"}


def test_changing_the_base_is_recorded_and_moves_the_diff(repo, redline, server, note):
    followup = g.branch_worktree(repo, "followup", {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", start="feature")
    redline.ok(followup, "open", note("# Add a fifth note\n"))
    removed = g.line_number(g.DOC, REMOVED)
    on_main = g.merge_base(repo.root, "main", "followup")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed, removed), commit=on_main, body="Why drop this?")
    before = g.rev_parse(repo.root, "refs/redline/1")
    assert {f["path"] for f in server.review(repo.name, 1)["files"]} == {"doc.md", "calc.py", "notes.txt"}
    assert [t["outdated"] for t in server.review(repo.name, 1)["threads"] if t["id"] == tid] == [False]

    changed = redline(followup, "base", "feature")

    assert changed.status == 0, changed.err
    assert g.commit_info(repo.root, "refs/redline/1").parents == [before]
    assert g.commit_info(repo.root, "refs/redline/1").author_name == AGENT
    assert g.changed_paths(repo.root, "refs/redline/1") == {"review.json", "threads/conversation.jsonl"}
    record = g.read_review(repo.root, 1)
    assert record.review["base"] == "refs/heads/feature"
    assert [{k: e[k] for k in ("type", "author", "from", "to")} for e in record.threads["conversation"]] == [
        {"type": "base", "author": AGENT, "from": "refs/heads/main", "to": "refs/heads/feature"}
    ]
    view = server.review(repo.name, 1)
    assert view["review"]["base"] == "refs/heads/feature"
    assert view["mergeBase"] == g.rev_parse(repo.root, "feature")
    assert [(f["path"], f["additions"], f["deletions"]) for f in view["files"]] == [("notes.txt", 1, 0)]
    assert [c["subject"] for c in view["commits"]] == ["Add a fifth note"]
    assert [t["outdated"] for t in view["threads"] if t["id"] == tid] == [True]
    assert [r["base"] for r in server.reviews()["reviews"]] == ["refs/heads/feature"]

    after = g.rev_parse(repo.root, "refs/redline/1")
    again = redline(followup, "base", "refs/heads/feature")
    onto_itself = redline(followup, "base", "followup")
    nowhere = redline(followup, "base", "nowhere")

    assert again.status == 0, again.err
    assert (onto_itself.status, nowhere.status) == (1, 1)
    assert onto_itself.err.strip() and nowhere.err.strip()
    assert g.rev_parse(repo.root, "refs/redline/1") == after


def test_a_remote_tracking_base_is_reviewed(repo, redline, server, note):
    fetched = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", fetched)
    redline.ok(repo.worktree, "open", "-b", "origin/main", note(g.DESCRIPTION))
    removed = g.line_number(g.DOC, REMOVED)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed, removed), commit=fetched, body="Why drop this?")
    read = server.review(repo.name, 1)
    local = g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    g.merge_into_branch(repo.worktree, "main")

    before_the_fetch = server.review(repo.name, 1)
    g.fetched(repo.root, "origin/main", local)
    after_the_fetch = server.review(repo.name, 1)

    assert read["review"]["base"] == "refs/remotes/origin/main"
    assert read["mergeBase"] == fetched
    assert {f["path"] for f in read["files"]} == {"doc.md", "calc.py", "notes.txt"}
    assert before_the_fetch["mergeBase"] == fetched
    assert {f["path"] for f in before_the_fetch["files"]} == {"doc.md", "calc.py", "notes.txt", "extra.txt"}
    assert [t["outdated"] for t in before_the_fetch["threads"] if t["id"] == tid] == [False]
    assert after_the_fetch["mergeBase"] == local
    assert {f["path"] for f in after_the_fetch["files"]} == {"doc.md", "calc.py", "notes.txt"}
    assert [t["outdated"] for t in after_the_fetch["threads"] if t["id"] == tid] == [True]
    assert g.rev_parse(repo.root, "refs/remotes/origin/main") == local


def test_a_review_whose_base_is_gone_shows_its_description_until_the_base_changes(repo, redline, server, note):
    g.create_branch(repo.root, "to-delete", "main")
    g.fetched(repo.root, "origin/gone", g.commit_of(repo.root, "main"))
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(repo.worktree, "open", "-b", "to-delete", note(g.DESCRIPTION))
    redline.ok(second, "open", "-b", "origin/gone", note("# Add an unrelated file\n"))
    g.delete_branch(repo.root, "to-delete")
    g.git(repo.root, "update-ref", "-d", "refs/remotes/origin/gone")

    gone = [server.review(repo.name, n) for n in (1, 2)]
    shown = redline(repo.worktree, "show")
    redline.ok(repo.worktree, "base", "main")
    redline.ok(second, "base", "main")
    back = [server.review(repo.name, n) for n in (1, 2)]

    assert [(v["description"], v["mergeBase"], v["commits"], v["files"]) for v in gone] == [
        (g.DESCRIPTION, None, [], []),
        ("# Add an unrelated file\n", None, [], []),
    ]
    assert [v["head"] for v in gone] == [g.rev_parse(repo.root, "feature"), g.rev_parse(repo.root, "second")]
    assert shown.status == 0, shown.err
    assert "The notes gain a fourth item." in shown.out
    assert [v["review"]["base"] for v in back] == ["refs/heads/main", "refs/heads/main"]
    assert [v["mergeBase"] for v in back] == [g.merge_base(repo.root, "main", "feature"), g.merge_base(repo.root, "main", "second")]
    assert [{f["path"] for f in v["files"]} for v in back] == [{"doc.md", "calc.py", "notes.txt"}, {"extra.txt"}]
    assert [[e["from"] for e in g.read_review(repo.root, n).threads["conversation"]] for n in (1, 2)] == [["refs/heads/to-delete"], ["refs/remotes/origin/gone"]]
