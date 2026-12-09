"""Rules 15 and 356: the base is part of the review, and its record names it as a branch: its name, with the URL of
the remote whose branch it is, or with none for a branch of the clone itself."""

import gitfixtures as g
import statefixtures as sf
from conftest import AGENT

REMOVED = "Run the command in a worktree."
UPSTREAM = "https://example.test/upstream/coduck"


def base_of(store, name: str) -> tuple[str, str | None]:
    """The base the review's record names, and the URL of the remote whose branch it is, None for a local branch."""
    record = g.read_review(store, name).review
    return record["base"], record.get("baseRemote")


def test_open_records_the_base_as_a_branch_name(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", main)
    g.git(repo.root, "config", "remote.upstream.url", UPSTREAM)
    g.fetched(repo.root, "upstream/release", main)
    g.fetched(repo.root, "unnamed/release", main)
    g.git(repo.root, "tag", "v1", main)
    names = ["main", "refs/heads/main", "origin/main", "refs/remotes/upstream/release", "topic-0"]
    worktrees = [g.branch_worktree(repo, f"topic-{n}", {f"topic-{n}.txt": f"{n}\n"}, f"Add topic {n}") for n in range(len(names))]
    refs_before = (g.refs(repo.root), g.refs(store))

    refused = {name: coduck(repo.worktree, "review", "new", "-b", name, note(g.DESCRIPTION)) for name in ("nowhere", "main^", "HEAD", "v1", "refs/tags/v1")}
    of_no_remote = coduck(repo.worktree, "review", "new", "-b", "unnamed/release", note(g.DESCRIPTION))

    assert {name: r.status for name, r in refused.items() if r.status != 1 or name not in r.err} == {}
    assert sf.outcome(of_no_remote) == (1, "", "coduck: unnamed/release is the branch of no remote of this clone with a URL, so the review cannot name whose branch it is; add the remote or name another base\n")
    assert (g.refs(repo.root), g.refs(store)) == refs_before

    opened = [coduck(path, "review", "new", "-b", name, note(f"# Topic {n}\n")) for n, (path, name) in enumerate(zip(worktrees, names, strict=True))]

    assert [r.status for r in opened] == [0] * len(names), [r.err for r in opened]
    assert [base_of(store, coduck.opened(r)) for r in opened] == [("main", None), ("main", None), ("main", g.ORIGIN), ("release", UPSTREAM), ("topic-0", None)]


def test_default_base_is_origins_head_else_main_else_master(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/trunk", main)
    g.set_remote_head(repo.root, "origin", "trunk")
    worktrees = [repo.worktree] + [g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for name in ("second", "third", "fourth")]

    from_origin = coduck(worktrees[0], "review", "new", note(g.DESCRIPTION))
    g.set_remote_head(repo.root, "origin", None)
    from_main = coduck(worktrees[1], "review", "new", note("# Add second\n"))
    g.rename_branch(repo.root, "main", "master")
    from_master = coduck(worktrees[2], "review", "new", note("# Add third\n"))
    g.rename_branch(repo.root, "master", "stable")
    without_a_default = coduck(worktrees[3], "review", "new", note("# Add fourth\n"))

    assert [r.status for r in (from_origin, from_main, from_master)] == [0, 0, 0], [r.err for r in (from_origin, from_main, from_master)]
    names = [coduck.opened(r) for r in (from_origin, from_main, from_master)]
    assert [base_of(store, name) for name in names] == [("trunk", g.ORIGIN), ("main", None), ("master", None)]
    assert without_a_default.status == 1
    assert without_a_default.err.strip()
    assert set(g.stored(store)) == set(names)


def test_changing_the_base_is_recorded_and_moves_the_diff(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    followup = g.branch_worktree(repo, "followup", {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", start="feature")
    name = coduck.opened(coduck(followup, "review", "new", note("# Add a fifth note\n")))
    removed = g.line_number(g.DOC, REMOVED)
    on_main = g.merge_base(repo.root, "main", "followup")
    tid = server.new_thread(name, path="doc.md", side="old", lines=(removed, removed), commit=on_main, body="Why drop this?")
    before = g.rev_parse(store, g.review_ref(name))
    assert {f["path"] for f in server.review(name)["files"]} == {"doc.md", "calc.py", "notes.txt"}
    assert [t["outdated"] for t in server.review(name)["threads"] if t["id"] == tid] == [False]

    changed = coduck(followup, "review", "set", "base", "feature")

    assert changed.status == 0, changed.err
    assert g.commit_info(store, g.review_ref(name)).parents == [before]
    assert g.commit_info(store, g.review_ref(name)).author_name == AGENT
    assert g.changed_paths(store, g.review_ref(name)) == {"review.json", "threads/conversation.jsonl"}
    record = g.read_review(store, name)
    assert base_of(store, name) == ("feature", None)
    assert [{k: e.get(k) for k in ("type", "author", "from", "to", "fromRemote", "toRemote")} for e in record.threads["conversation"]] == [
        {"type": "base", "author": AGENT, "from": "main", "to": "feature", "fromRemote": None, "toRemote": None}
    ]
    view = server.review(name)
    assert view["review"]["base"] == "feature"
    assert view["mergeBase"] == g.rev_parse(repo.root, "feature")
    assert [(f["path"], f["additions"], f["deletions"]) for f in view["files"]] == [("notes.txt", 1, 0)]
    assert [c["subject"] for c in view["commits"]] == ["Add a fifth note"]
    assert [t["outdated"] for t in view["threads"] if t["id"] == tid] == [True]
    assert [r["base"] for r in server.reviews()["reviews"]] == ["feature"]

    after = g.rev_parse(store, g.review_ref(name))
    again = coduck(followup, "review", "set", "base", "refs/heads/feature")
    onto_itself = coduck(followup, "review", "set", "base", "followup")
    nowhere = coduck(followup, "review", "set", "base", "nowhere")

    assert again.status == 0, again.err
    assert (onto_itself.status, nowhere.status) == (1, 1)
    assert onto_itself.err.strip() and nowhere.err.strip()
    assert g.rev_parse(store, g.review_ref(name)) == after


def test_a_remote_tracking_base_is_reviewed(repo, coduck, server, note):
    fetched = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", fetched)
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-b", "origin/main", note(g.DESCRIPTION)))
    removed = g.line_number(g.DOC, REMOVED)
    tid = server.new_thread(name, path="doc.md", side="old", lines=(removed, removed), commit=fetched, body="Why drop this?")
    read = server.review(name)
    local = g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    g.merge_into_branch(repo.worktree, "main")

    before_the_fetch = server.review(name)
    g.fetched(repo.root, "origin/main", local)
    after_the_fetch = server.review(name)

    assert (read["review"]["base"], read["review"].get("baseRemote"), read["baseRef"]) == ("main", g.ORIGIN, "refs/remotes/origin/main")
    assert read["mergeBase"] == fetched
    assert {f["path"] for f in read["files"]} == {"doc.md", "calc.py", "notes.txt"}
    assert before_the_fetch["mergeBase"] == fetched
    assert {f["path"] for f in before_the_fetch["files"]} == {"doc.md", "calc.py", "notes.txt", "extra.txt"}
    assert [t["outdated"] for t in before_the_fetch["threads"] if t["id"] == tid] == [False]
    assert after_the_fetch["mergeBase"] == local
    assert {f["path"] for f in after_the_fetch["files"]} == {"doc.md", "calc.py", "notes.txt"}
    assert [t["outdated"] for t in after_the_fetch["threads"] if t["id"] == tid] == [True]
    assert g.rev_parse(repo.root, "refs/remotes/origin/main") == local


def test_a_review_whose_base_is_gone_shows_its_description_until_the_base_changes(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    g.create_branch(repo.root, "to-delete", "main")
    g.fetched(repo.root, "origin/gone", g.commit_of(repo.root, "main"))
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    names = [coduck.opened(coduck(repo.worktree, "review", "new", "-b", "to-delete", note(g.DESCRIPTION))), coduck.opened(coduck(second, "review", "new", "-b", "origin/gone", note("# Add an unrelated file\n")))]
    g.delete_branch(repo.root, "to-delete")
    g.git(repo.root, "update-ref", "-d", "refs/remotes/origin/gone")

    gone = [server.review(name) for name in names]
    shown = coduck(repo.worktree, "review", "show")
    coduck.ok(repo.worktree, "review", "set", "base", "main")
    coduck.ok(second, "review", "set", "base", "main")
    back = [server.review(name) for name in names]

    assert [(v["description"], v["mergeBase"], v["commits"], v["files"]) for v in gone] == [
        (g.DESCRIPTION, None, [], []),
        ("# Add an unrelated file\n", None, [], []),
    ]
    assert [v["head"] for v in gone] == [g.rev_parse(repo.root, "feature"), g.rev_parse(repo.root, "second")]
    assert shown.status == 0, shown.err
    assert "The notes gain a fourth item." in shown.out
    assert [v["review"]["base"] for v in back] == ["main", "main"]
    assert [v["mergeBase"] for v in back] == [g.merge_base(repo.root, "main", "feature"), g.merge_base(repo.root, "main", "second")]
    assert [{f["path"] for f in v["files"]} for v in back] == [{"doc.md", "calc.py", "notes.txt"}, {"extra.txt"}]
    assert [base_of(store, name) for name in names] == [("main", None), ("main", None)]
    assert [[(e["from"], e.get("fromRemote"), e.get("toRemote")) for e in g.read_review(store, name).threads["conversation"]] for name in names] == [[("to-delete", None, None)], [("gone", g.ORIGIN, None)]]
