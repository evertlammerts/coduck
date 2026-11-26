"""Rule 62: a comment being written, and a drafted one, sit where the posted thread would."""

from urllib.parse import urlencode

import gitfixtures as g
from conftest import Server

TROUBLESHOOTING = (21, 22)
REMOVED = "Run the command in a worktree."
ABOVE = ("# Field guide\n", "# Field guide\n\nVersion two of the guide.\n")
SPLIT = ("in its own worktree. Read", "in its own worktree.\nRead")
FOURTH = "The notes gain a fourth item."
READING = {"position", "place", "version", "head", "mergeBase"}


def lines(first: int, last: int) -> dict:
    return {"startLine": first, "endLine": last}


def rewritten(text: str, *changes: tuple[str, str]) -> str:
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def place_of(server, repo, query: dict):
    return server.get(f"/api/reviews/{repo.name}/1/place?{urlencode(query)}")


def state_of(server, repo) -> dict:
    """The head, merge base and version of the review as the page reads them, which a request for a place names."""
    review = server.review(repo.name, 1)
    return {"head": review["head"] or "", "mergeBase": review["mergeBase"] or "", "version": review["version"]}


def answered(server, repo, anchor: dict, state: dict) -> dict:
    resp = place_of(server, repo, anchor | state)
    assert resp.status == 200, resp.body
    return resp.json


def state_files(isolated) -> dict:
    return {path: path.read_bytes() for path in sorted(isolated.state.rglob("*")) if path.is_file()}


MALFORMED = {
    "no side": {"path": "doc.md", "startLine": "1", "endLine": "1"},
    "a side that is none": {"path": "doc.md", "side": "both", "startLine": "1", "endLine": "1"},
    "line 0": {"path": "doc.md", "side": "new", "startLine": "0", "endLine": "1"},
    "lines backwards": {"path": "doc.md", "side": "new", "startLine": "3", "endLine": "2"},
    "a line that is no number": {"path": "doc.md", "side": "new", "startLine": "one", "endLine": "1"},
    "a negative line": {"path": "doc.md", "side": "new", "startLine": "-1", "endLine": "1"},
    "a short commit": {"path": "doc.md", "side": "new", "startLine": "1", "endLine": "1", "commit": "abc1234"},
    "the old side of the description": {"side": "old", "startLine": "1", "endLine": "1"},
    "a path out of the repo": {"path": "../doc.md", "side": "new", "startLine": "1", "endLine": "1"},
    "an empty path": {"path": "", "side": "new", "startLine": "1", "endLine": "1"},
    "a field it does not take": {"path": "doc.md", "side": "new", "startLine": "1", "endLine": "1", "body": "Hello."},
    "lines the file does not have": {"path": "doc.md", "side": "new", "startLine": "1", "endLine": "99"},
    "a file the commit does not have": {"path": "nowhere.md", "side": "new", "startLine": "1", "endLine": "1"},
    "a description commit that is no version of the review": {"side": "new", "startLine": "1", "endLine": "1"},
    "a line number of five thousand digits": {"path": "doc.md", "side": "new", "startLine": "1", "endLine": "9" * 5000},
}


def test_the_place_of_an_anchor_is_read_without_writing(repo, redline, server, note, isolated):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first = g.head(repo.worktree)
    written_on = g.commit_of(repo.root, "refs/redline/1")
    merge_base = g.merge_base(repo.root, "main", "feature")
    removed = g.line_number(g.DOC, REMOVED)
    fourth = g.line_number(g.DESCRIPTION, FOURTH)
    anchors = {
        "moved": Server.anchor("doc.md", "new", TROUBLESHOOTING, first),
        "changed": Server.anchor("doc.md", "new", (16, 16), first),
        "deleted": Server.anchor("notes.txt", "new", (4, 4), first),
        "in a removed file": Server.anchor("calc.py", "new", (13, 13), first),
        "on the description, moved": Server.anchor(None, "new", (3, 4), written_on),
        "on the description, changed": Server.anchor(None, "new", (fourth, fourth), written_on),
        "on removed lines": Server.anchor("doc.md", "old", (removed, removed), merge_base),
    }
    threads = {name: server.new_thread(repo.name, 1, path=a.get("path"), side=a["side"], lines=(a["startLine"], a["endLine"]), commit=a["commit"], body=f"Posted {name}.") for name, a in anchors.items()}
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft that stays.")
    before = state_of(server, repo)
    g.commit_files(
        repo.worktree,
        {"doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE, SPLIT), "notes.txt": g.NOTES, "calc.py": None},
        "Add a version line, split a sentence, drop delta and the calculator",
    )
    redline.ok(repo.worktree, "describe", note(rewritten(g.DESCRIPTION, (f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n"), ("a fourth item.", "a fifth item."))))
    gone = g.commit_files(repo.worktree, {"extra.txt": "one\n"}, "Add a file")
    g.replace_last_commit(repo.worktree, {"extra.txt": "two\n"}, "Add a file")
    g.prune_unreachable(repo.root)
    assert not g.has_object(repo.root, gone)
    elsewhere = g.commit_on_main(repo, {"elsewhere.txt": "elsewhere\n"}, "Add a file on main only")
    head = g.head(repo.worktree)
    version = g.commit_of(repo.root, "refs/redline/1")
    now = state_of(server, repo)
    assert now == {"head": head, "mergeBase": merge_base, "version": version}
    anchors |= {
        "on old lines of another commit": Server.anchor("doc.md", "old", (16, 16), first),
        "unchanged at the head": Server.anchor("doc.md", "new", (24, 25), head),
        "on a commit that is gone": Server.anchor("extra.txt", "new", (1, 1), gone),
        "on the description at a commit that is gone": Server.anchor(None, "new", (1, 1), gone),
        "on a commit that never was": Server.anchor("extra.txt", "new", (1, 1), "0" * 40),
    }
    malformed = {case: urlencode({"commit": head} | now | fields) for case, fields in MALFORMED.items()}
    on_doc = Server.anchor("doc.md", "new", (1, 1), head)
    malformed |= {
        "a field given twice": urlencode(on_doc | now) + "&startLine=2",
        "a blob named as the commit": urlencode(on_doc | now | {"commit": g.git(repo.root, "rev-parse", f"{head}:doc.md").strip()}),
        "a tree named as the commit": urlencode(on_doc | now | {"commit": g.git(repo.root, "rev-parse", f"{head}^{{tree}}").strip()}),
        "no state named": urlencode(on_doc),
        "a head named short": urlencode(on_doc | now | {"head": head[:7]}),
        "a head the branch never had": urlencode(on_doc | now | {"head": elsewhere}),
        "a merge base the review never had": urlencode(on_doc | now | {"mergeBase": head}),
        "a version the review never had": urlencode(on_doc | now | {"version": head}),
    }
    refs_before = g.refs(repo.root)
    state_before = state_files(isolated)

    found = {name: answered(server, repo, anchor, now) for name, anchor in anchors.items()}
    earlier = {name: answered(server, repo, anchors[name], before) for name in ("moved", "changed", "on the description, moved")}
    refused = {case: server.get(f"/api/reviews/{repo.name}/1/place?{query}") for case, query in malformed.items()}

    assert {name: set(answer) for name, answer in found.items()} == {name: READING for name in anchors}
    assert {name: (answer["version"], answer["head"], answer["mergeBase"]) for name, answer in found.items()} == {name: (version, head, merge_base) for name in anchors}
    assert {name: (answer["position"], answer["version"], answer["head"]) for name, answer in earlier.items()} == {
        "moved": (lines(*TROUBLESHOOTING), before["version"], first),
        "changed": (lines(16, 16), before["version"], first),
        "on the description, moved": (lines(3, 4), before["version"], first),
    }
    assert {name: (answer["position"], answer["place"]) for name, answer in found.items()} == {
        "moved": (lines(24, 25), lines(24, 25)),
        "changed": (None, lines(18, 19)),
        "deleted": (None, lines(3, 3)),
        "in a removed file": (None, None),
        "on the description, moved": (lines(5, 6), lines(5, 6)),
        "on the description, changed": (None, lines(fourth + 2, fourth + 2)),
        "on removed lines": (lines(removed, removed), lines(removed, removed)),
        "on old lines of another commit": (None, None),
        "unchanged at the head": (lines(24, 25), lines(24, 25)),
        "on a commit that is gone": (None, None),
        "on the description at a commit that is gone": (None, None),
        "on a commit that never was": (None, None),
    }
    shown = {t["id"]: (t["position"], t["place"]) for t in server.review(repo.name, 1)["threads"]}
    assert {name: shown[tid] for name, tid in threads.items()} == {name: (found[name]["position"], found[name]["place"]) for name in threads}
    assert {case: (resp.status, bool(resp.json["error"])) for case, resp in refused.items()} == {case: (400, True) for case in malformed}
    assert (g.refs(repo.root), state_files(isolated)) == (refs_before, state_before)


def test_a_drafted_thread_has_a_place(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first = g.head(repo.worktree)
    written_on = g.commit_of(repo.root, "refs/redline/1")
    fourth = g.line_number(g.DESCRIPTION, FOURTH)
    drafted = {
        "moved": Server.anchor("doc.md", "new", TROUBLESHOOTING, first),
        "changed": Server.anchor("doc.md", "new", (16, 16), first),
        "in a removed file": Server.anchor("calc.py", "new", (13, 13), first),
        "on the description": Server.anchor(None, "new", (fourth, fourth), written_on),
    }
    ids = {name: server.act_ok(repo.name, 1, "scratch", "thread", anchor=anchor, body=f"Drafted {name}.").json["id"] for name, anchor in drafted.items()}
    g.commit_files(repo.worktree, {"doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE, SPLIT), "calc.py": None}, "Add a version line, split a sentence and drop the calculator")
    redline.ok(repo.worktree, "describe", note(rewritten(g.DESCRIPTION, (f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n"), ("a fourth item.", "a fifth item."))))

    drafts = {d["id"]: d for d in server.drafts(repo.name, 1)}

    assert {name: (drafts[did]["position"], drafts[did].get("place", "none given")) for name, did in ids.items()} == {
        "moved": (lines(24, 25), lines(24, 25)),
        "changed": (None, lines(18, 19)),
        "in a removed file": (None, None),
        "on the description": (None, lines(fourth + 2, fourth + 2)),
    }
    found = {name: answered(server, repo, anchor, state_of(server, repo)) for name, anchor in drafted.items()}
    assert {name: (drafts[did]["position"], drafts[did]["place"]) for name, did in ids.items()} == {name: (a["position"], a["place"]) for name, a in found.items()}
