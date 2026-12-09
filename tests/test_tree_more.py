"""The tree route where the oracle leaves it open, rules 129 to 131: the order of the entries by code point with folders
first and the kind of each mode, the top answered as the empty path, a head the clone lacks, the refusals of the
query before the review is looked up, and a finished review read at the head it recorded."""

import gitfixtures as g
import statefixtures as sf

DOUBLE = "-" * 2
DESCRIPTION = "# Show the whole tree\n\nEvery folder of the head.\n"


def opened(coduck, worktree, note) -> str:
    return coduck.opened(coduck.ok(worktree, "review", "new", note(DESCRIPTION)))


def with_a_link_and_a_submodule(worktree) -> str:
    """Commits a folder whose names differ in case, a link and a submodule's entry on the branch; answers the head.
    The second of the two names reaches the commit through the index alone, so that a file system that folds case
    cannot lose it."""
    g.write_files(worktree, {"tree/b.txt": "b\n", "tree/a/inner.txt": "inner\n", "tree/Z/inner.txt": "inner\n"})
    (worktree / "tree" / "latest.md").symlink_to("b.txt")
    g.git(worktree, "add", "tree")
    blob = g.git(worktree, "hash-object", "-w", f"{DOUBLE}stdin", input="B\n").strip()
    g.git(worktree, "update-index", f"{DOUBLE}add", f"{DOUBLE}cacheinfo", f"100644,{blob},tree/B.txt")
    g.git(worktree, "update-index", f"{DOUBLE}add", f"{DOUBLE}cacheinfo", f"160000,{g.head(worktree)},tree/vendored")
    g.git(worktree, "commit", "-q", "-m", "Add a tree of every kind")
    return g.head(worktree)


def test_a_folder_lists_folders_first_then_the_rest_each_by_code_point(repo, coduck, server, note):
    head = with_a_link_and_a_submodule(repo.worktree)
    name = opened(coduck, repo.worktree, note)

    found = server.get(f"/api/reviews/{name}/tree?path=tree&head={head}").expect_ok().json

    assert found == {
        "head": head,
        "path": "tree",
        "entries": [
            {"name": "Z", "path": "tree/Z", "kind": "folder"},
            {"name": "a", "path": "tree/a", "kind": "folder"},
            {"name": "B.txt", "path": "tree/B.txt", "kind": "file"},
            {"name": "b.txt", "path": "tree/b.txt", "kind": "file"},
            {"name": "latest.md", "path": "tree/latest.md", "kind": "link"},
            {"name": "vendored", "path": "tree/vendored", "kind": "submodule"},
        ],
    }


def test_the_top_is_the_empty_path_at_the_head_now_without_a_head_named(repo, coduck, server, note):
    name = opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)

    found = server.get(f"/api/reviews/{name}/tree").expect_ok().json

    assert (found["head"], found["path"]) == (head, "")
    assert [entry["path"] for entry in found["entries"]] == sorted(g.git(repo.worktree, "ls-tree", f"{DOUBLE}name-only", head).split())
    assert {entry["kind"] for entry in found["entries"]} == {"file"}


def test_a_finished_review_lists_the_head_it_recorded_and_a_head_the_clone_lacks_is_none(repo, coduck, server, isolated, note):
    name = opened(coduck, repo.worktree, note)
    recorded = g.head(repo.worktree)
    server.done(name).expect_ok()
    g.commit_files(repo.worktree, {"later.txt": "later\n"}, "Go on after Done")

    found = server.get(f"/api/reviews/{name}/tree").expect_ok().json
    lacking = server.get(f"/api/reviews/{name}/tree?head={'0' * 40}")
    store = sf.state_path(isolated)

    assert found["head"] == recorded == g.read_review(store, name).review["doneHead"]
    assert "later.txt" not in [entry["name"] for entry in found["entries"]]
    assert (lacking.status, lacking.json) == (404, {"error": "no such folder at the head: "})


def test_a_malformed_query_is_refused_before_the_review_is_looked_up(server):
    answers = {query: server.get(f"/api/reviews/9-nothing/tree?{query}") for query in ("path=", "path=a&path=b", "since=1", "head=abc", "path=../a", "path=a/")}

    assert {query: (answer.status, answer.json["error"]) for query, answer in answers.items()} == {
        "path=": (400, "a query value is empty or holds a NUL"),
        "path=a&path=b": (400, "the tree takes path and head, each at most once"),
        "since=1": (400, "the tree takes path and head, each at most once"),
        "head=abc": (400, "head names a commit by its full id"),
        "path=../a": (400, "not a path of a file in the repo: '../a'"),
        "path=a/": (400, "not a path of a file in the repo: 'a/'"),
    }
