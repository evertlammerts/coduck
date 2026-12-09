"""Rule 73: a run specification, a name, a Python version and a list of requirements, is a file of its own in the
review ref, made, changed and removed in the page alone, written like a note but moving nothing: no state, nothing
new, no news and no activity."""

import json
import time

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from conftest import REVIEWER, side_trailers

HOUR = 3600
SPEC = {"name": "pandas on 3.12", "python": "3.12", "requirements": ["duckdb==2.0.1", "pandas==2.2.3"]}
CHANGED = {"name": "polars on 3.13", "python": "3.13.1", "requirements": ["duckdb==1.5.6", "polars", "pyarrow>=17"]}


def specs_url(name: str, sid: str | None = None) -> str:
    return f"/api/reviews/{name}/specs" + (f"/{sid}" if sid else "")


def version(store, name: str) -> str:
    return g.commit_of(store, g.review_ref(name))


def acted(store, name: str) -> int:
    return g.committer_time(store, g.review_ref(name))


def stored(store, name: str) -> dict[str, dict]:
    """The run specifications of the review's tree, by id."""
    files = g.read_review(store, name).files
    return {path.removeprefix("specs/").removesuffix(".json"): json.loads(text) for path, text in files.items() if path.startswith("specs/")}


def lines(items: list[str]) -> str:
    return "".join(f"{item}\n" for item in items)


def test_a_specification_is_made_changed_and_removed(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    before = version(store, name)

    made = server.post(specs_url(name), SPEC)

    assert made.status == 200, made.body
    sid = made.json["spec"]
    assert made.json == {"version": g.version_of(store, g.review_ref(name)), "spec": sid}
    assert len(sid) == 8 and int(sid, 16) >= 0
    commit = g.commit_info(store, g.review_ref(name))
    assert (commit.parents, commit.author_name, st.without_action(commit.message)) == ([before], REVIEWER, f"spec by {REVIEWER}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("reviewer")))
    assert g.changed_paths(store, g.review_ref(name)) == {f"specs/{sid}.json"}
    record = stored(store, name)[sid]
    assert {k: v for k, v in record.items() if k != "at"} == SPEC | {"author": REVIEWER, "role": "reviewer", "seq": 1}
    assert server.review(name)["specs"] == [{"id": sid} | record]
    assert json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)["specs"] == [{"id": sid} | record]

    second = server.post(specs_url(name), {"name": "plain 3.14", "python": "3.14", "requirements": []}).expect_ok().json["spec"]
    changed = server.put(specs_url(name, sid=sid), CHANGED)

    assert changed.status == 200, changed.body
    assert changed.json == {"version": g.version_of(store, g.review_ref(name))}
    now = stored(store, name)
    assert {k: now[sid][k] for k in ("author", "role", "at", "seq")} == {k: record[k] for k in ("author", "role", "at", "seq")}
    assert {k: now[sid][k] for k in (*CHANGED, "changedBy", "changedRole")} == CHANGED | {"changedBy": REVIEWER, "changedRole": "reviewer"}
    assert now[second]["seq"] == 2
    assert [s["id"] for s in server.review(name)["specs"]] == [sid, second]
    unchanged = version(store, name)

    again = server.put(specs_url(name, sid=sid), CHANGED)

    assert (again.status, again.json) == (200, {"version": g.version_of(store, unchanged)})
    assert (version(store, name), stored(store, name)) == (unchanged, now)

    removed = server.delete(specs_url(name, sid=sid))

    assert removed.status == 200, removed.body
    assert removed.json == {"version": g.version_of(store, g.review_ref(name))}
    assert list(stored(store, name)) == [second]
    assert [s["id"] for s in server.review(name)["specs"]] == [second]
    history = g.history(store, g.review_ref(name))
    assert [g.commit_info(store, sha).message.split(" by ")[0] for sha in history[:4]] == ["spec"] * 4
    refs = g.refs(store, g.STORED)

    gone = [
        server.delete(specs_url(name, sid=sid)).status,
        server.put(specs_url(name, sid=sid), SPEC).status,
        server.put(specs_url(name, sid="notanid"), SPEC).status,
        server.post(specs_url("2-no-such-review"), SPEC).status,
    ]

    assert gone == [404, 404, 404, 404]
    assert g.refs(store, g.STORED) == refs


def test_a_specification_changes_no_state_and_wakes_no_one(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    names = {1: coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))}
    approved = g.branch_worktree(repo, "approved", {"approved.txt": "approved\n"}, "Add approved")
    g.restamp(approved, int(time.time()) - HOUR)
    names[2] = coduck.opened(coduck(approved, "review", "new", note("# Add approved\n")))
    server.post_all(names[2], "approve").expect_ok()
    g.pushed(approved)
    coduck.ok(approved, "review", "ready")
    answered = g.branch_worktree(repo, "answered", {"answered.txt": "answered\n"}, "Add answered")
    g.restamp(answered, int(time.time()) - HOUR)
    names[3] = coduck.opened(coduck(answered, "review", "new", note("# Add answered\n")))
    server.act_ok(names[3], "direct", "reply", thread="conversation", body="Why this file?")
    coduck.ok(answered, "review", "reply", "conversation", note("It holds the answer."))
    numbers = (1, 2, 3)
    seen = {n: (version(store, names[n]), server.entry(names[n])["head"]) for n in numbers}

    def read(number: int) -> tuple:
        entry = server.entry(names[number])
        return entry["status"], entry["new"], entry["activity"]

    before = {n: read(n) for n in numbers}
    waiting = [coduck.spawn(path, "review", "wait", "-s", seen[n][0], "-t", "60") for n, path in zip(numbers, (repo.worktree, approved, answered), strict=True)]
    g.wait_past(max(acted(store, names[n]) for n in numbers))

    for n in numbers:
        sid = server.post(specs_url(names[n]), SPEC).expect_ok().json["spec"]
        server.put(specs_url(names[n], sid), CHANGED).expect_ok()
        server.post(specs_url(names[n]), SPEC).expect_ok()
        server.delete(specs_url(names[n], sid)).expect_ok()
    after = {n: read(n) for n in numbers}
    news = {n: server.get(f"/api/reviews/{names[n]}/news?seenVersion={seen[n][0]}&seenHead={seen[n][1]}").json for n in numbers}
    # Long enough for each waiter to look at the review again after the specifications, as it does every two seconds.
    time.sleep(2.5)
    asleep = [w.poll() for w in waiting]
    for n in numbers:
        server.act_ok(names[n], "direct", "reply", thread="conversation", body=f"Something new in review {n}.")
    woke = [coduck.finish(w, timeout=20) for w in waiting]

    assert [b[:2] for b in before.values()] == [("needs-input", ["unreviewed"]), ("ready", ["ready"]), ("needs-input", ["messages"])]
    assert after == before
    assert news == {n: {"commits": 0, "actions": 0} for n in numbers}
    assert asleep == [None] * len(numbers)
    assert [w.status for w in woke] == [0] * len(numbers)
    for n, w in zip(numbers, woke, strict=True):
        assert f"Something new in review {n}." in w.out
        assert [line for line in w.out.splitlines() if line.startswith("spec by")] == []
    assert all(len(stored(store, names[n])) == 1 for n in numbers)


def test_a_specification_must_be_well_formed(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    sid = server.post(specs_url(name), SPEC).expect_ok().json["spec"]
    refs = g.refs(store, g.STORED)
    bodies = [
        {},
        {k: v for k, v in SPEC.items() if k != "name"},
        SPEC | {"name": ""},
        SPEC | {"name": "   "},
        SPEC | {"name": "two\nlines"},
        SPEC | {"name": "x" * 65},
        SPEC | {"name": 5},
        SPEC | {"python": "three"},
        SPEC | {"python": "3"},
        SPEC | {"python": "3.12\n"},
        SPEC | {"python": 3.12},
        SPEC | {"requirements": "duckdb"},
        SPEC | {"requirements": [""]},
        SPEC | {"requirements": [" duckdb"]},
        SPEC | {"requirements": ["duckdb\npandas"]},
        SPEC | {"requirements": ["-r requirements.txt"]},
        SPEC | {"requirements": ["# a comment"]},
        SPEC | {"requirements": [5]},
        SPEC | {"requirements": ["x" * 201]},
        SPEC | {"requirements": [f"package{n}" for n in range(51)]},
        SPEC | {"requirements": ["duckdb\ud800"]},
        SPEC | {"name": "pandas \udfff"},
        SPEC | {"more": 1},
    ]

    made = [server.post(specs_url(name), body).status for body in bodies]
    changed = [server.put(specs_url(name, sid=sid), body).status for body in bodies]

    assert made == changed == [400] * len(bodies)
    assert g.refs(store, g.STORED) == refs

    longest = server.post(specs_url(name), {"name": "x" * 64, "python": "3.12.11", "requirements": [f"package{n}" for n in range(50)]})

    assert longest.status == 200, longest.body


def test_a_finished_review_takes_specifications(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server.done(name).expect_ok()
    record = g.read_review(store, name).review

    sid = server.post(specs_url(name), SPEC).expect_ok().json["spec"]
    server.put(specs_url(name, sid=sid), CHANGED).expect_ok()

    assert [s["name"] for s in server.review(name)["specs"]] == [CHANGED["name"]]
    assert g.read_review(store, name).review == record

    server.delete(specs_url(name, sid=sid)).expect_ok()

    assert stored(store, name) == {}


def test_a_specification_that_is_no_json_refuses_its_review_and_can_be_removed(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server.post(specs_url(name), SPEC).expect_ok()
    g.rewrite_files(store, name, {"specs/0abcdef0.json": "[]"})
    reason = f"review {name} holds a run specification 0abcdef0 that is no JSON object"

    viewed = server.get(f"/api/reviews/{name}")
    shown = coduck(repo.worktree, "review", "show", "-j")

    assert (viewed.status, viewed.json) == (409, {"error": reason})
    assert (shown.status, shown.err) == (1, f"coduck: {reason}\n")

    removed = server.delete(specs_url(name, sid="0abcdef0"))

    assert removed.status == 200, removed.body
    assert [s["name"] for s in server.review(name)["specs"]] == [SPEC["name"]]
