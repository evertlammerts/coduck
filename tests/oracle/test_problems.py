"""Rule 93: what does not fit in the state repository, listed word for word by `coduck state problems` and the server,
shown on the thing it belongs to, and stopping nothing else; and reading at the size of a real store."""

import json
import time
from collections import Counter

import statecases as cases
import statefixtures as sf

F = cases.F


def as_line(problem: dict) -> str:
    return f"{problem['path']}: {problem['words']}" if problem["line"] is None else f"{problem['path']}:{problem['line']}: {problem['words']}"


def test_problems_lists_every_problem_of_the_broken_set(coduck, isolated, tmp_path):
    sf.seed(isolated, cases.BROKEN, format=None)

    found = coduck(tmp_path, "state", "problems")

    assert sf.outcome(found) == (1, "".join(f"{line}\n" for line in cases.BROKEN_PROBLEMS), "")


def test_no_problems_says_what_was_read(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "projects/1-p.md": sf.project("P", issues=["1-a"]),
            "projects/2-q.md": sf.project("Q", state="closed"),
            "issues/1-a.md": sf.issue("A", children=["2-b"]),
            "issues/2-b.md": sf.issue("B", blocked_by=["3-c"]),
            "issues/3-c.md": sf.issue("C", state="complete", pull_requests=["example/coduck#1"]),
        },
    )
    path = sf.state_path(isolated)
    before = sf.main(path)

    found = coduck(tmp_path, "state", "problems")

    assert sf.outcome(found) == (0, "no problems in 2 products, 2 projects and 3 issues\n", "")
    assert sf.main(path) == before


def test_problems_j(coduck, server, isolated, tmp_path):
    sf.seed(isolated, cases.BROKEN, format=None)
    path = sf.state_path(isolated)

    as_json = coduck(tmp_path, "state", "problems", "-j")
    answer = server.get("/api/problems")

    assert as_json.status == 1
    assert json.loads(as_json.out) == answer.json
    assert answer.json["version"] == sf.main(path)
    assert [as_line(problem) for problem in answer.json["problems"]] == cases.BROKEN_PROBLEMS
    assert [(problem["kind"], problem["name"]) for problem in answer.json["problems"]] == cases.BROKEN_OWNERS
    assert [problem["group"] for problem in answer.json["problems"]] == cases.BROKEN_GROUPS
    assert [{key: problem[key] for key in ("field", "ref") if key in problem} for problem in answer.json["problems"]] == cases.BROKEN_ABOUT
    assert {tuple(sorted(set(problem) - {"field", "ref"})) for problem in answer.json["problems"]} == {("group", "kind", "line", "name", "path", "words")}


def test_each_problem_shows_on_its_thing(coduck, server, isolated, tmp_path):
    sf.seed(isolated, cases.BROKEN, format=None)

    i4 = server.get("/api/issues/i4-product-not-found").expect_ok().json["issue"]
    i7 = server.get("/api/issues/i7-bare-id-reference").expect_ok().json["issue"]
    i1 = server.get("/api/issues/i1-no-state").expect_ok().json["issue"]
    p2 = server.get("/api/projects/p2-unknown-state").expect_ok().json["project"]
    rows = {row["name"]: row["problems"] for row in server.get("/api/issues").expect_ok().json["issues"]}
    shown = coduck(tmp_path, "issue", "show", "i4")

    assert (i4["problems"], i4["product"], i4["unreadable"]) == (
        [
            {
                "path": "issues/i4-product-not-found.md",
                "line": 2,
                "words": "product names 999-nonexistent-product, which is no product",
                "group": "product",
                "kind": "issue",
                "name": "i4-product-not-found",
                "field": "product",
                "ref": "999-nonexistent-product",
            }
        ],
        {"name": "999-nonexistent-product", "title": None},
        False,
    )
    assert [problem["words"] for problem in i7["problems"]] == [f"blocked-by names 2, which is no issue{cases.HINT}"]
    assert i7["blockedBy"] == [{"name": "2", "title": None, "state": None, "open": False, "missing": True, "unreadable": False}]
    assert (i7["blocked"], [problem["line"] for problem in i7["problems"]]) == (False, [5])
    assert (i1["problems"], i1["unreadable"], i1["state"], i1["raw"]) == (
        [{"path": "issues/i1-no-state.md", "line": 1, "words": "the header has no state", "group": "field", "kind": "issue", "name": "i1-no-state", "field": "state"}],
        True,
        None,
        cases.BROKEN["issues/i1-no-state.md"],
    )
    assert [as_line(problem) for problem in p2["problems"]] == ["projects/p2-unknown-state.md:3: \"active\" is no state; a project's state is open or closed"]
    assert rows == dict.fromkeys(cases.BROKEN_USABLE["issue"] + cases.BROKEN_UNUSABLE["issue"], 0) | Counter(name for kind, name in cases.BROKEN_OWNERS if kind == "issue")
    assert shown.out.split("\n")[:3] == ["issue i4-product-not-found: Issue with nonexistent product", "product: none, 999-nonexistent-product names no product", "state: inbox"]
    assert sf.block(shown.out, "problems:") == ["  issues/i4-product-not-found.md:2: product names 999-nonexistent-product, which is no product"]


def test_a_broken_file_stops_nothing_else(coduck, server, isolated, tmp_path):
    sf.seed(isolated, cases.BROKEN, format=None)
    path = sf.state_path(isolated)

    listed = coduck(tmp_path, "issue", "list", "-a")
    shown = coduck(tmp_path, "issue", "show", "1")
    results = [
        coduck(tmp_path, "issue", "new", "-p", "1", "-t", "A new issue"),
        coduck(tmp_path, "issue", "set", "2", "state", "complete"),
        coduck(tmp_path, "project", "add", "1", "issues", "7"),
        coduck(tmp_path, "product", "add", "1", "labels", "new-label"),
    ]
    answer = server.post("/api/issues", {"title": "From the page", "product": "1-a-product"})
    problems = coduck(tmp_path, "state", "problems")

    assert listed.status == 0
    assert sorted(line.split()[0] for line in listed.out.splitlines()) == sorted(cases.BROKEN_USABLE["issue"] + cases.BROKEN_UNUSABLE["issue"])
    assert shown.out.split("\n")[0] == "issue 1-a-valid-issue: A valid issue"
    assert [sf.outcome(result) for result in results] == [
        (0, "created issue 11-a-new-issue, inbox\n", ""),
        (0, "state of issue 2-another-valid-issue: complete\n", ""),
        (0, "issues of project 1-a-project: 1-a-valid-issue, 2-another-valid-issue, 7\n", ""),
        (0, "labels of product 1-a-product: bug, feature, custom-label, new-label\n", ""),
    ]
    assert (answer.status, answer.json["name"]) == (200, "12-from-the-page")
    assert sf.outcome(problems) == (1, "".join(f"{line}\n" for line in cases.BROKEN_PROBLEMS), "")
    assert len(sf.log(path)) == 6


def test_files_that_follow_no_rule_are_left_alone(coduck, server, isolated, tmp_path):
    odd = {"issues/30-binary.md": cases.GOOD_ISSUE.encode() + b"\0", "issues/31-link.md": cases.Link("1-a-valid-issue.md"), "issues/32-sub.md": cases.Submodule(), "issues/33-latin.md": b"caf\xe9\n"}
    sf.seed(isolated, cases.BROKEN | odd, format=None)
    path = sf.state_path(isolated)
    untouched = ["issues/007-leading-zeros.md", "issues/2025/i10-in-subfolder.md", "issues/99.comments.md", "issues/notes.md", *odd]
    before = sf.entries_at(path)

    made = coduck(tmp_path, "issue", "new", "-p", "1", "-t", "After the odd ones")
    coduck.ok(tmp_path, "issue", "set", "1", "state", "todo")
    coduck.ok(tmp_path, "project", "add", "1", "issues", "7")
    server.post("/api/issues", {"title": "From the page", "product": "1-a-product"}).expect_ok()
    after = sf.entries_at(path)
    problems = coduck(tmp_path, "state", "problems")

    assert sf.outcome(made) == (0, "created issue 34-after-the-odd-ones, inbox\n", "")
    assert {name: after[name] for name in untouched} == {name: before[name] for name in untouched}
    assert problems.out.splitlines() == sorted(
        [
            *cases.BROKEN_PROBLEMS,
            "issues/30-binary.md: the file is no text: it holds a NUL byte",
            "issues/31-link.md: the file is no plain file but a link",
            "issues/32-sub.md: the file is no plain file but a submodule",
            "issues/33-latin.md: the file is no text: it is not UTF-8",
        ]
    )


def test_a_kind_that_is_no_folder_is_read_as_empty_and_its_writes_are_refused(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues": "Not a folder.\n", "projects/1-p.md": sf.project("P")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    listed = coduck(tmp_path, "issue", "list", "-a")
    problems = coduck(tmp_path, "state", "problems")
    refused = [coduck(tmp_path, *args) for args in (("issue", "new", "-p", "1", "-t", "X"), ("issue", "new", "-i", "1", "-t", "X"))]
    refused_main = sf.main(path)
    other_kinds = coduck(tmp_path, "product", "new", "-t", "Third")

    assert sf.outcome(listed) == (0, "", "")
    assert sf.outcome(problems) == (1, "issues: issues is no folder, so CoDuck reads no issues\n", "")
    assert [sf.outcome(result) for result in refused] == [(1, "", "coduck: issues is no folder, so CoDuck writes no issues\n")] * 2
    assert refused_main == before
    assert sf.outcome(other_kinds) == (0, "created product 3-third\n", "")
    assert sf.file_at(path, "issues") == "Not a folder.\n"


def test_what_is_no_problem(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        {
            "products/1-coduck.md": sf.product("CoDuck", labels=["defect"]),
            "products/2-no-header.md": "# Product with no header\n",
            "issues/7.md": sf.issue("Seven"),
            "issues/7-other-words.md": sf.issue("Seven again"),
            "issues/8-loop-a.md": sf.issue("Loop A", children=["9-loop-b"]),
            "issues/9-loop-b.md": sf.issue("Loop B", children=["8-loop-a"]),
            "issues/10-unlisted-label.md": sf.issue("Unlisted label", labels=["unlisted-label"]),
            "issues/11-a.md": sf.issue("Blocks B", blocked_by=["12-b"]),
            "issues/12-b.md": sf.issue("Blocks A", blocked_by=["11-a"]),
            "issues/13-reviewed.md": sf.issue("Reviewed elsewhere", reviews=["4-add-the-state-repository"]),
            "issues/14-open-child.md": sf.issue("Open child", state="todo"),
            "issues/15-complete-parent.md": sf.issue("Complete parent", state="complete", children=["14-open-child"]),
            "projects/1-closed.md": sf.project("Closed", state="closed", issues=["14-open-child"], reviews=["5-not-here"]),
            "projects/2-open.md": sf.project("Open"),
        },
    )

    found = coduck(tmp_path, "state", "problems")

    assert sf.outcome(found) == (0, "no problems in 2 products, 2 projects and 10 issues\n", "")


def test_a_store_of_the_size_of_a_real_one_reads_without_problems(coduck, server, large_store, tmp_path):
    started = time.monotonic()
    problems = coduck(tmp_path, "state", "problems", timeout=30)
    listed = coduck(tmp_path, "issue", "list", "-a", timeout=30)
    rows = server.get("/api/issues").expect_ok().json["issues"]
    took = time.monotonic() - started

    assert sf.outcome(problems) == (0, "no problems in 2 products, 17 projects and 446 issues\n", "")
    assert len(listed.out.splitlines()) == 446
    assert Counter(row["state"] for row in rows) == Counter({"todo": 177, "in progress": 150, "inbox": 52, "complete": 34, "proposed": 19, "cancelled": 8, "paused": 6})
    assert took < 20
