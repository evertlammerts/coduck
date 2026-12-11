"""Rule 96: the server's routes for products, projects, issues and problems, their answers and their refusals, which
are the command's, the names they take as given, and the guards on every route."""

import gitfixtures as g
import statecases as cases
import statefixtures as sf
import storedfixtures as st
from conftest import REVIEWER, VERSION

F = cases.F
CODUCK = {"name": "1-coduck", "title": "CoDuck"}
NO_STATE = f"{F}\nproduct: 1-coduck\n{F}\n# Bad one\n"
STATES = {"inbox": 0, "proposed": 0, "todo": 0, "in progress": 0, "paused": 0, "complete": 0, "cancelled": 0, "unreadable": 0, "missing": 0}
NO_PRODUCT = "a new issue needs a product, and no project or issue it is made a part of has one"
# What the command adds to a refusal of the model: how to give it right on its command line.
NO_PRODUCT_ENDING = "; name the product with -p, or make the issue a part of one that has one"
UNREADABLE = "issue i1-no-state cannot be changed while its header cannot be read: issues/i1-no-state.md:1: the header has no state"
NO_PARTS = {"projects": [], "issues": []}


def seeded(isolated) -> str:
    """Two products, a project of three issues one of which names nothing, issues that block, hold and cannot be
    read, and one issue changed a day later by another hand; answers main."""
    sf.seed(
        isolated,
        {
            "products/1-coduck.md": sf.product("CoDuck", origin="https://example.test/coduck", labels=["defect"]),
            "products/2-coducks-page.md": sf.product("CoDuck's page"),
            "projects/1-p.md": sf.project("The project", labels=["planning"], issues=["1-a", "2-b", "999-x"]),
            "issues/1-a.md": sf.issue("First", state="todo", labels=["defect"]),
            "issues/2-b.md": sf.issue("Second", state="todo"),
            "issues/3-c.md": sf.issue("Third", blocked_by=["1-a"], children=["1-a", "2-b"]),
            "issues/i1-bad.md": NO_STATE,
        },
    )
    return sf.hand_commit(sf.state_path(isolated), {"issues/2-b.md": sf.issue("Second", state="complete")}, author="Other Hand", when=sf.T1)


def test_the_lists_and_their_rows(server, isolated):
    version = seeded(isolated)

    products = server.get("/api/products").expect_ok().json
    projects = server.get("/api/projects").expect_ok().json
    issues = server.get("/api/issues").expect_ok().json
    rows = {row["name"]: row for row in issues["issues"]}

    assert (products["version"], projects["version"], issues["version"]) == (version,) * 3
    assert {row["name"]: row for row in products["products"]} == {
        "1-coduck": {
            "name": "1-coduck",
            "path": "products/1-coduck.md",
            "title": "CoDuck",
            "origin": "https://example.test/coduck",
            "labels": ["defect"],
            "issues": {"open": 2, "closed": 1},
            "projects": {"open": 1, "closed": 0},
            "created": sf.stamp(sf.T0),
            "changed": sf.stamp(sf.T0),
            "unreadable": False,
            "problems": 0,
        },
        "2-coducks-page": {
            "name": "2-coducks-page",
            "path": "products/2-coducks-page.md",
            "title": "CoDuck's page",
            "origin": None,
            "labels": [],
            "issues": {"open": 0, "closed": 0},
            "projects": {"open": 0, "closed": 0},
            "created": sf.stamp(sf.T0),
            "changed": sf.stamp(sf.T0),
            "unreadable": False,
            "problems": 0,
        },
    }
    assert projects["projects"] == [
        {
            "name": "1-p",
            "path": "projects/1-p.md",
            "title": "The project",
            "product": CODUCK,
            "state": "open",
            "labels": ["planning"],
            "counts": STATES | {"todo": 1, "complete": 1, "missing": 1},
            "blocked": 0,
            "issueCount": 3,
            "created": sf.stamp(sf.T0),
            "changed": sf.stamp(sf.T0),
            "active": sf.stamp(sf.T1, "Other Hand"),
            "activity": sf.stamp(sf.T1, "Other Hand"),
            "unreadable": False,
            "problems": 1,
        }
    ]
    assert sorted(rows) == ["1-a", "2-b", "3-c", "i1-bad"]
    assert rows["1-a"] == {
        "name": "1-a",
        "path": "issues/1-a.md",
        "title": "First",
        "product": CODUCK,
        "state": "todo",
        "open": True,
        "blocked": False,
        "blockers": 0,
        "labels": ["defect"],
        "childCount": 0,
        "openChildren": 0,
        "partOf": {"projects": ["1-p"], "issues": ["3-c"]},
        "projects": ["1-p"],
        "created": sf.stamp(sf.T0),
        "changed": sf.stamp(sf.T0),
        "activity": sf.stamp(sf.T0),
        "unreadable": False,
        "problems": 0,
    }
    assert (rows["2-b"]["state"], rows["2-b"]["open"], rows["2-b"]["created"], rows["2-b"]["changed"]) == ("complete", False, sf.stamp(sf.T0), sf.stamp(sf.T1, "Other Hand"))
    assert (rows["3-c"]["state"], rows["3-c"]["blocked"], rows["3-c"]["childCount"], rows["3-c"]["partOf"]) == ("inbox", True, 2, NO_PARTS)
    # 3-c holds the issues of the board as its children, and stands on no board itself.
    assert (rows["2-b"]["projects"], rows["2-b"]["activity"], rows["3-c"]["projects"]) == (["1-p"], sf.stamp(sf.T1, "Other Hand"), [])
    assert rows["i1-bad"] == {
        "name": "i1-bad",
        "path": "issues/i1-bad.md",
        "title": "Bad one",
        "product": None,
        "state": None,
        "open": False,
        "blocked": False,
        "blockers": 0,
        "labels": [],
        "childCount": 0,
        "openChildren": 0,
        "partOf": NO_PARTS,
        "projects": [],
        "created": sf.stamp(sf.T0),
        "changed": sf.stamp(sf.T0),
        "activity": sf.stamp(sf.T0),
        "unreadable": True,
        "problems": 1,
    }


def test_one_product_project_and_issue(server, isolated):
    version = seeded(isolated)
    path = sf.state_path(isolated)

    issue = server.get("/api/issues/3-c").expect_ok().json
    first = server.get("/api/issues/1-a").expect_ok().json["issue"]
    project = server.get("/api/projects/1-p").expect_ok().json
    product = server.get("/api/products/1-coduck").expect_ok().json
    missing = {route: server.get(route) for route in ("/api/issues/99", "/api/projects/9", "/api/products/9")}
    files = sf.files_at(path)

    assert (issue["version"], project["version"], product["version"]) == (version,) * 3
    view = issue["issue"]
    assert {key: view[key] for key in ("name", "state", "blocked", "childCount")} == {"name": "3-c", "state": "inbox", "blocked": True, "childCount": 2}
    assert view["fields"] == [
        {"key": "product", "line": 2, "value": "1-coduck"},
        {"key": "state", "line": 3, "value": "inbox"},
        {"key": "blocked-by", "line": 4, "items": ["1-a"]},
        {"key": "children", "line": 6, "items": ["1-a", "2-b"]},
    ]
    assert (view["text"], view["raw"]) == ("", files["issues/3-c.md"])
    assert view["board"] == [
        {"name": "1-a", "title": "First", "state": "todo", "open": True, "blocked": False, "labels": ["defect"], "product": CODUCK, "missing": False, "unreadable": False, "loop": False, "repeat": False, "children": []},
        {"name": "2-b", "title": "Second", "state": "complete", "open": False, "blocked": False, "labels": [], "product": CODUCK, "missing": False, "unreadable": False, "loop": False, "repeat": False, "children": []},
    ]
    assert view["blockedBy"] == [{"name": "1-a", "title": "First", "state": "todo", "open": True, "missing": False, "unreadable": False}]
    assert (view["blocks"], view["pullRequests"], view["reviews"], view["partOf"], view["problems"], view["offered"]) == ([], [], [], NO_PARTS, [], ["defect"])
    assert (first["blocks"], first["partOf"]) == (["3-c"], {"projects": [{"name": "1-p", "title": "The project", "state": "open"}], "issues": [{"name": "3-c", "title": "Third", "state": "inbox"}]})
    shown = project["project"]
    assert (shown["fields"][-1], shown["raw"], shown["reviews"], shown["offered"]) == ({"key": "issues", "line": 6, "items": ["1-a", "2-b", "999-x"]}, files["projects/1-p.md"], [], ["defect"])
    assert [(row["name"], row["missing"], row["children"]) for row in shown["board"]] == [("1-a", False, []), ("2-b", False, []), ("999-x", True, [])]
    assert shown["problems"] == [{"path": "projects/1-p.md", "line": 9, "words": "issues names 999-x, which is no issue", "group": "reference", "kind": "project", "name": "1-p", "field": "issues", "ref": "999-x"}]
    held = product["product"]
    assert (held["fields"], held["raw"], held["problems"]) == (
        [{"key": "origin", "line": 2, "value": "https://example.test/coduck"}, {"key": "labels", "line": 3, "items": ["defect"]}],
        files["products/1-coduck.md"],
        [],
    )
    assert held["labelsInUse"] == [{"label": "defect", "issues": 1, "projects": 0, "offered": True}, {"label": "planning", "issues": 0, "projects": 1, "offered": False}]
    assert {route: (answer.status, answer.json) for route, answer in missing.items()} == {
        "/api/issues/99": (404, {"error": "there is no issue 99"}),
        "/api/projects/9": (404, {"error": "there is no project 9"}),
        "/api/products/9": (404, {"error": "there is no product 9"}),
    }


def test_each_write_through_the_api(server, isolated):
    answers = [
        server.post("/api/products", {"title": "CoDuck", "origin": "https://example.test/coduck", "labels": ["defect"], "text": "The engine."}),
        server.post("/api/products", {"title": "CoDuck's page"}),
        server.post("/api/projects", {"product": "1-coduck", "title": "The project", "labels": ["planning"], "text": "The brief."}),
        server.post("/api/issues", {"title": "First", "product": "1-coduck", "labels": ["defect"], "text": "Its text."}),
        server.post("/api/issues", {"title": "Second", "projects": ["1-the-project"], "parents": ["1-first"]}),
        server.put("/api/issues/1-first/state", {"value": "todo"}),
        server.put("/api/issues/1-first/title", {"value": "First, renamed"}),
        server.put("/api/issues/1-first/product", {"value": "2-coducks-page"}),
        server.put("/api/issues/1-first/text", {"value": "A new text."}),
        server.put("/api/products/1-coduck/origin", {"value": None}),
        server.post("/api/issues/1-first/labels", {"add": ["crash"]}),
        server.post("/api/issues/1-first/labels", {"remove": ["defect"]}),
        server.post("/api/projects/1-the-project/issues", {"add": ["1-first"], "before": "2-second"}),
        server.post("/api/projects/1-the-project/issues", {"move": "1-first"}),
        server.post("/api/projects/1-the-project/issues", {"move": "1-first", "before": "2-second"}),
        server.put("/api/projects/1-the-project/state", {"value": "closed"}),
    ]
    path = sf.state_path(isolated)
    history = sf.log(path)
    versions = [g.version_of(path, commit.sha) for commit in reversed(history[: len(answers)])]
    files = sf.files_at(path)

    assert [answer.status for answer in answers] == [200] * len(answers)
    assert [answer.json["version"] for answer in answers] == versions
    bodies = [{key: value for key, value in answer.json.items() if key != "version"} for answer in answers]
    assert bodies[:8] + bodies[9:] == [
        {"name": "1-coduck"},
        {"name": "2-coducks-page"},
        {"name": "1-the-project"},
        {"name": "1-first", "state": "inbox"},
        {"name": "2-second", "state": "proposed"},
        {"value": "todo"},
        {"value": "First, renamed"},
        {"value": "2-coducks-page"},
        {"value": None},
        {"was": ["defect"], "items": ["defect", "crash"]},
        {"was": ["defect", "crash"], "items": ["crash"]},
        {"was": ["2-second"], "items": ["1-first", "2-second"]},
        {"was": ["1-first", "2-second"], "items": ["2-second", "1-first"]},
        {"was": ["2-second", "1-first"], "items": ["1-first", "2-second"]},
        {"value": "closed"},
    ]
    assert set(bodies[8]) == {"value"}
    assert {(commit.author_name, commit.author_email) for commit in history[: len(answers)]} == {(REVIEWER, "")}
    assert {tuple(st.without_action_trailer(g.trailers(path, commit.sha))) for commit in history[: len(answers)]} == {("Role: reviewer", f"Coduck: {VERSION}")}
    assert files["products/1-coduck.md"] == f"{F}\nlabels:\n  - defect\n{F}\n# CoDuck\n\nThe engine.\n"
    assert files["projects/1-the-project.md"] == f"{F}\nproduct: 1-coduck\nstate: closed\nlabels:\n  - planning\nissues:\n  - 1-first\n  - 2-second\n{F}\n# The project\n\nThe brief.\n"
    assert files["issues/1-first.md"] == f"{F}\nproduct: 2-coducks-page\nstate: todo\nlabels:\n  - crash\nchildren:\n  - 2-second\n{F}\n# First, renamed\n\nA new text.\n"
    assert files["issues/2-second.md"] == f"{F}\nproduct: 1-coduck\nstate: proposed\n{F}\n# Second\n"


def test_the_api_refuses_as_the_command_does(coduck, server, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/19-x.md": sf.issue("X", labels=["defect"]),
            "issues/13-a.md": sf.issue("A"),
            "issues/14-b.md": sf.issue("B"),
            "issues/i1-no-state.md": f"{F}\nproduct: 1-coduck\n{F}\n# Issue without state\n",
            "projects/1-p.md": sf.project("P"),
        },
    )
    path = sf.state_path(isolated)
    before = sf.main(path)
    pairs = [
        (("issue", "set", "19", "state", "done"), ("PUT", "/api/issues/19-x/state", {"value": "done"}), 400, cases.UNKNOWN_ISSUE_STATE, ""),
        (("project", "set", "1", "state", "active"), ("PUT", "/api/projects/1-p/state", {"value": "active"}), 400, cases.UNKNOWN_PROJECT_STATE, ""),
        (("issue", "set", "19", "title", " "), ("PUT", "/api/issues/19-x/title", {"value": " "}), 400, "a title is one line that holds more than space: ' '", ""),
        (("issue", "add", "19", "labels", " "), ("POST", "/api/issues/19-x/labels", {"add": [" "]}), 400, "a label is one line without control characters that holds more than space: ' '", ""),
        (("issue", "add", "19", "pull-requests", "#136"), ("POST", "/api/issues/19-x/pull-requests", {"add": ["#136"]}), 400, '"#136" is no pull request in the form owner/repo#N', ""),
        (("product", "set", "1", "origin", "x", "y"), ("PUT", "/api/products/1-coduck/origin", {"value": "x y"}), 400, "an origin is one line without white space or control characters: 'x y'", ""),
        (("issue", "new", "-t", "Nowhere"), ("POST", "/api/issues", {"title": "Nowhere"}), 400, NO_PRODUCT, NO_PRODUCT_ENDING),
        (("issue", "set", "i1", "state", "todo"), ("PUT", "/api/issues/i1-no-state/state", {"value": "todo"}), 409, UNREADABLE, ""),
        (("issue", "remove", "19", "labels", "crash"), ("POST", "/api/issues/19-x/labels", {"remove": ["crash"]}), 409, "crash is not among the labels of issue 19-x", ""),
        (("issue", "add", "-b", "14", "19", "children", "13"), ("POST", "/api/issues/19-x/children", {"add": ["13-a"], "before": "14-b"}), 409, "14-b is not among the children of issue 19-x", ""),
        (("issue", "add", "19", "children", "99"), ("POST", "/api/issues/19-x/children", {"add": ["99"]}), 404, "there is no issue 99", ""),
    ]

    commands = [coduck(tmp_path, *args) for args, _, _, _, _ in pairs]
    answers = [server.request(method, route, body) for _, (method, route, body), _, _, _ in pairs]

    assert [sf.outcome(result) for result in commands] == [(1, "", f"coduck: {message}{ending}\n") for _, _, _, message, ending in pairs]
    assert [(answer.status, answer.json) for answer in answers] == [(status, {"error": message}) for _, _, status, message, _ in pairs]
    assert sf.main(path) == before


def test_api_names_are_exact(server, isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X"), "issues/13-a.md": sf.issue("A"), "projects/1-p.md": sf.project("P")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    answers = {
        "an issue by its id": server.get("/api/issues/19"),
        "an issue by its words": server.get("/api/issues/x"),
        "a project by its id": server.get("/api/projects/1"),
        "a product by its words": server.get("/api/products/coduck"),
        "a change of an issue by its id": server.put("/api/issues/19/state", {"value": "todo"}),
        "a child by its id": server.post("/api/issues/19-x/children", {"add": ["13"]}),
        "a product by its words in a new issue": server.post("/api/issues", {"title": "Y", "product": "coduck"}),
        "a project by its id in a new issue": server.post("/api/issues", {"title": "Y", "projects": ["1"]}),
        "a parent by its id in a new issue": server.post("/api/issues", {"title": "Y", "parents": ["19"]}),
        "a product by its id for a project": server.post("/api/projects", {"title": "Y", "product": "1"}),
    }

    assert {name: answer.status for name, answer in answers.items()} == dict.fromkeys(answers, 404)
    assert answers["an issue by its id"].json == {"error": "there is no issue 19"}
    assert answers["a product by its words in a new issue"].json == {"error": "there is no product coduck"}
    assert sf.main(path) == before


def test_state_writes_need_the_header_and_the_host(server, isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X"), "projects/1-p.md": sf.project("P")})
    path = sf.state_path(isolated)
    before = sf.main(path)
    writes = [
        ("POST", "/api/products", {"title": "Y"}),
        ("POST", "/api/projects", {"title": "Y", "product": "1-coduck"}),
        ("POST", "/api/issues", {"title": "Y", "product": "1-coduck"}),
        ("PUT", "/api/issues/19-x/state", {"value": "todo"}),
        ("PUT", "/api/issues/19-x/text", {"value": "A text."}),
        ("PUT", "/api/products/1-coduck/origin", {"value": "https://example.test/x"}),
        ("POST", "/api/issues/19-x/labels", {"add": ["x"]}),
        ("POST", "/api/projects/1-p/issues", {"add": ["19-x"]}),
    ]
    reads = ["/api/state", "/api/state/version", "/api/problems", "/api/products", "/api/projects", "/api/issues", "/api/issues/19-x", "/api/projects/1-p", "/api/products/1-coduck"]

    without_the_header = {(method, route): server.request(method, route, body, write_header=False).status for method, route, body in writes}
    from_another_host = {(method, route): server.request(method, route, body, host="evil.example").status for method, route, body in writes}
    reads_from_another_host = {route: server.get(route, host=f"evil.example:{server.port}").status for route in reads}
    reads_here = {route: server.get(route).status for route in reads}

    assert without_the_header == dict.fromkeys(without_the_header, 403)
    assert from_another_host == dict.fromkeys(from_another_host, 403)
    assert reads_from_another_host == dict.fromkeys(reads, 403)
    assert reads_here == dict.fromkeys(reads, 200)
    assert sf.main(path) == before


def test_the_version_moves_with_each_write(server, isolated):
    path = sf.state_path(isolated)

    before_any = server.get("/api/state/version").expect_ok().json
    made = server.post("/api/products", {"title": "CoDuck"}).expect_ok().json
    after_making = server.get("/api/state/version").expect_ok().json
    state = server.get("/api/state").expect_ok().json
    issue = server.post("/api/issues", {"title": "X", "product": "1-coduck"}).expect_ok().json
    after_the_issue = server.get("/api/state/version").expect_ok().json
    nothing = server.put("/api/issues/1-x/state", {"value": "inbox"}).expect_ok().json
    after_nothing = server.get("/api/state/version").expect_ok().json
    by_hand = sf.hand_commit(path, {"issues/notes.md": "A note in the wrong place.\n"}, when=None)
    after_the_hand = server.get("/api/state").expect_ok().json

    assert before_any == {"version": None}
    assert made["version"] == after_making["version"] == g.version_of(path, sf.log(path)[2].sha)
    assert state == {"version": made["version"], "name": "default", "path": str(path), "format": 1, "problems": 0, "release": VERSION}
    assert issue["version"] == after_the_issue["version"] == g.version_of(path, sf.log(path)[1].sha)
    assert nothing == {"version": issue["version"], "value": "inbox"}
    assert after_nothing == after_the_issue
    assert after_the_hand == {"version": by_hand, "name": "default", "path": str(path), "format": 1, "problems": 1, "release": VERSION}


def test_malformed_bodies(server, isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X"), "issues/13-a.md": sf.issue("A"), "projects/1-p.md": sf.project("P")})
    path = sf.state_path(isolated)
    before = sf.main(path)
    malformed = [
        ("POST", "/api/issues", {"title": "Y", "product": "1-coduck", "owner": "someone"}),
        ("POST", "/api/issues", {"title": 3, "product": "1-coduck"}),
        ("POST", "/api/issues", {"product": "1-coduck"}),
        ("POST", "/api/issues", {"title": "Y", "product": ["1-coduck"]}),
        ("POST", "/api/issues", {"title": "Y", "product": "1-coduck", "labels": "defect"}),
        ("POST", "/api/issues", {"title": "Y", "product": "1-coduck", "labels": [1]}),
        ("POST", "/api/issues", {"title": "Y", "product": "1-coduck", "state": "done"}),
        ("POST", "/api/issues", {"title": "Y", "projects": "1-p"}),
        ("POST", "/api/issues", ["Y"]),
        ("POST", "/api/products", {"title": "Y", "product": "1-coduck"}),
        ("POST", "/api/projects", {"title": "Y"}),
        ("POST", "/api/projects", {"title": "Y", "product": "1-coduck", "state": "open"}),
        ("PUT", "/api/issues/19-x/state", {"value": 1}),
        ("PUT", "/api/issues/19-x/state", {"value": None}),
        ("PUT", "/api/issues/19-x/title", {"value": None}),
        ("PUT", "/api/issues/19-x/state", {}),
        ("PUT", "/api/issues/19-x/state", {"value": "todo", "also": "this"}),
        ("POST", "/api/issues/19-x/labels", {"add": ["x"], "remove": ["y"]}),
        ("POST", "/api/issues/19-x/labels", {"add": ["x"], "before": "y"}),
        ("POST", "/api/issues/19-x/labels", {"move": "x"}),
        ("POST", "/api/issues/19-x/children", {"move": ["13-a"]}),
        ("POST", "/api/issues/19-x/children", {"add": "13-a"}),
        ("POST", "/api/issues/19-x/children", {"remove": ["13-a"], "before": "13-a"}),
        ("POST", "/api/issues/19-x/children", {}),
        ("POST", "/api/projects/1-p/issues", {"add": [], "before": 3}),
    ]
    not_routes = [
        ("PUT", "/api/issues/19-x/owner", {"value": "someone"}),
        ("PUT", "/api/issues/19-x/labels", {"value": "x"}),
        ("POST", "/api/issues/19-x/state", {"add": ["todo"]}),
        ("PUT", "/api/products/1-coduck/state", {"value": "open"}),
        ("POST", "/api/products/1-coduck/issues", {"add": ["19-x"]}),
        ("PUT", "/api/projects/1-p/origin", {"value": "https://example.test/x"}),
        ("DELETE", "/api/issues/19-x", None),
    ]

    answers = {(method, route, repr(body)): server.request(method, route, body) for method, route, body in malformed}
    missing = {(method, route): server.request(method, route, body).status for method, route, body in not_routes}

    assert {key: answer.status for key, answer in answers.items()} == dict.fromkeys(answers, 400)
    assert [key for key, answer in answers.items() if set(answer.json or {}) != {"error"}] == []
    assert missing == dict.fromkeys(missing, 404)
    assert sf.main(path) == before
