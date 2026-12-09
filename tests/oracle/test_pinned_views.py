"""Rules 143 to 151, the server's side: the views of Issues the reviewer pins are kept beside the projects in the pins
ref of the state repository, rule 415, in format 2 while one is pinned and in format 1 while none is; the routes under
/api/pins/views pin, rename and unpin them under the one write lock, refuse two of one name or one query, and refuse
pins this version cannot read, as the routes of the pins of projects do."""

import fcntl
import json
import os
import threading
import time
from pathlib import Path
from urllib.parse import quote

import pytest
from jsonschema import Draft202012Validator

import gitfixtures as g
import pinsfixtures as pins
import statefixtures as sf

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = {form: ROOT / "src" / "coduck" / "stored" / "pins" / str(form) / "pins.schema.json" for form in (1, 2)}
PROJECTS = {"projects/1-the-feed.md": sf.project("The feed"), "projects/2-pins-on-the-box.md": sf.project("Pins on the box")}
CLOSED = {"name": "Closed page issues", "page": "issues", "query": "state=closed&label=page"}
BUGS = {"name": "Open bugs", "page": "issues", "query": "label=bug"}
NAME_WORDS = "a view's name is one line of 1 to 80 characters, neither . nor .."
QUERY_WORDS = "a view's query is what follows the ? of the address of its page, one line of at most 2000 characters without #"
PAGE_WORDS = "a view's page is issues or reviews"


def at(name: str) -> str:
    """The address of a view, its name one segment with its slashes encoded."""
    return f"/api/pins/views/{quote(name, safe='')}"


def valid(form: int, held: object) -> bool:
    return not list(Draft202012Validator(json.loads(SCHEMAS[form].read_text())).iter_errors(held))


def stored(view: dict) -> tuple[str, str, str]:
    return view["name"], view["page"], view["query"]


def held(isolated) -> dict:
    found = pins.held_in(isolated)
    assert found is not None, "the pins ref is there"
    return found


def told(answer) -> tuple[int, object]:
    """The status and the body of an answer, the version a write of the pins answers taken out, rule 421."""
    body = answer.json
    return answer.status, {key: value for key, value in body.items() if key != "version"} if isinstance(body, dict) else body


@pytest.fixture
def projects(isolated):
    sf.seed(isolated, sf.PRODUCTS | PROJECTS)


def test_a_view_is_pinned_renamed_and_unpinned(server, isolated, projects):
    slashed = {"name": "Page / docs", "page": "reviews", "query": "label=docs"}
    renamed = {"name": "Closed on the page", "page": "issues", "query": CLOSED["query"]}

    answers = [
        server.views(),
        server.post("/api/pins/views", CLOSED),
        server.post("/api/pins/views", BUGS),
        server.post("/api/pins/views", {"name": "  Page / docs  ", "page": "reviews", "query": slashed["query"]}),
        server.put(at(CLOSED["name"]), {"name": renamed["name"]}),
        server.views(),
        server.delete(at(BUGS["name"])),
        server.delete(at(BUGS["name"])),
        server.put(at("Gone"), {"name": "Still gone"}),
        server.delete(at(slashed["name"])),
        server.post("/api/pins/views", BUGS, write_header=False),
        server.put(at(renamed["name"]), {"name": "Unheard"}, write_header=False),
        server.delete(at(renamed["name"]), write_header=False),
        server.views(),
    ]

    assert [told(a) for a in answers] == [
        (200, {"views": []}),
        (200, {"views": [CLOSED]}),
        (200, {"views": [CLOSED, BUGS]}),
        (200, {"views": [CLOSED, BUGS, slashed]}),
        (200, {"views": [renamed, BUGS, slashed]}),
        (200, {"views": [renamed, BUGS, slashed]}),
        (200, {"views": [renamed, slashed]}),
        (404, {"error": "no view named Open bugs is pinned"}),
        (404, {"error": "no view named Gone is pinned"}),
        (200, {"views": [renamed]}),
        (403, answers[10].json),
        (403, answers[11].json),
        (403, answers[12].json),
        (200, {"views": [renamed]}),
    ]
    assert held(isolated) == sf.pins_of([], [stored(renamed)])


def test_the_file_keeps_format_1_until_a_view_and_returns_to_it(server, isolated, projects):
    server.put("/api/pins/1-the-feed", {}).expect_ok()
    before_a_view = held(isolated)
    server.post("/api/pins/views", CLOSED).expect_ok()
    with_a_view = held(isolated)
    server.post("/api/pins/views", BUGS).expect_ok()
    server.delete(at(CLOSED["name"])).expect_ok()
    with_the_other = held(isolated)
    server.delete(at(BUGS["name"])).expect_ok()
    after_the_last = held(isolated)

    assert before_a_view == sf.pins_of(["1-the-feed"])
    assert with_a_view == sf.pins_of(["1-the-feed"], [stored(CLOSED)])
    assert with_the_other == sf.pins_of(["1-the-feed"], [stored(BUGS)])
    assert after_the_last == sf.pins_of(["1-the-feed"])
    assert [valid(1, before_a_view), valid(2, with_a_view), valid(2, with_the_other), valid(1, after_the_last)] == [True] * 4


def test_a_pins_file_of_1_0_0_is_read_as_it_is(server, isolated, projects):
    store = sf.state_path(isolated)
    # Written by hand, as 1.0.0 reads it: its keys in another order, on one line, with no line end.
    written = '{"projects": ["2-pins-on-the-box", "1-the-feed"], "format": 1}'
    pins.written(store, written)

    views = server.views()
    pinned = server.get("/api/pins")
    feed = server.get("/api/feed").expect_ok().json

    assert (views.status, views.json) == (200, {"views": []})
    assert (pinned.status, pinned.json) == (200, {"pins": ["2-pins-on-the-box", "1-the-feed"]})
    assert ([row["name"] for row in feed["pins"]], feed["pinsProblem"]) == (["2-pins-on-the-box", "1-the-feed"], None)
    assert pins.text(store) == written

    server.post("/api/pins/views", CLOSED).expect_ok()

    assert held(isolated) == sf.pins_of(["2-pins-on-the-box", "1-the-feed"], [stored(CLOSED)])


def test_a_format_2_file_without_a_view_reads_as_no_view(server, isolated, projects):
    store = sf.state_path(isolated)
    written = json.dumps(sf.pins_of(["1-the-feed"], []))
    pins.written(store, written)

    views, pinned = server.views(), server.get("/api/pins")

    assert [(views.status, views.json), (pinned.status, pinned.json)] == [(200, {"views": []}), (200, {"pins": ["1-the-feed"]})]
    assert valid(2, json.loads(written))
    assert pins.text(store) == written


def test_pins_of_projects_keep_the_views_and_answer_as_before(server, isolated, projects):
    server.post("/api/pins/views", CLOSED).expect_ok()

    answers = [
        server.put("/api/pins/1-the-feed", {}),
        server.put("/api/pins/2-pins-on-the-box", {}),
        server.get("/api/pins"),
        server.delete("/api/pins/1-the-feed"),
    ]
    with_views = held(isolated)
    feed = server.get("/api/feed").expect_ok().json
    server.post("/api/pins/views", BUGS).expect_ok()
    with_projects = held(isolated)

    assert [told(a) for a in answers] == [
        (200, {"pins": ["1-the-feed"]}),
        (200, {"pins": ["1-the-feed", "2-pins-on-the-box"]}),
        (200, {"pins": ["1-the-feed", "2-pins-on-the-box"]}),
        (200, {"pins": ["2-pins-on-the-box"]}),
    ]
    assert with_views == sf.pins_of(["2-pins-on-the-box"], [stored(CLOSED)])
    assert ([row["name"] for row in feed["pins"]], feed["pinsProblem"]) == (["2-pins-on-the-box"], None)
    assert with_projects == sf.pins_of(["2-pins-on-the-box"], [stored(CLOSED), stored(BUGS)])
    assert server.views().json == {"views": [CLOSED, BUGS]}


def test_two_views_of_one_name_or_one_query_are_refused(server, isolated, projects):
    server.post("/api/pins/views", CLOSED).expect_ok()
    server.post("/api/pins/views", BUGS).expect_ok()
    store = sf.state_path(isolated)
    before = pins.tip(store)
    taken = f"a view named {CLOSED['name']} is pinned already"
    twin = f"this view is pinned already, as {CLOSED['name']}"

    refused = [
        server.post("/api/pins/views", {"name": CLOSED["name"], "page": "issues", "query": "label=docs"}),
        server.post("/api/pins/views", {"name": f" {CLOSED['name']}\t", "page": "reviews", "query": "label=docs"}),
        server.post("/api/pins/views", {"name": "Docs", "page": "issues", "query": CLOSED["query"]}),
        server.put(at(BUGS["name"]), {"name": CLOSED["name"]}),
        server.put(at(BUGS["name"]), {"name": f"  {CLOSED['name']}  "}),
    ]

    assert [(a.status, a.json) for a in refused] == [(409, {"error": taken}), (409, {"error": taken}), (409, {"error": twin}), (409, {"error": taken}), (409, {"error": taken})]
    assert pins.tip(store) == before

    # Names are compared exactly, and labels chosen in another order make another query.
    other_case = server.post("/api/pins/views", {"name": CLOSED["name"].lower(), "page": "issues", "query": "label=docs"})
    other_order = server.post("/api/pins/views", {"name": "The other order", "page": "issues", "query": "label=page&state=closed"})

    assert (other_case.status, other_order.status) == (200, 200)
    assert [v["name"] for v in server.views().json["views"]] == [CLOSED["name"], BUGS["name"], CLOSED["name"].lower(), "The other order"]


def test_a_view_names_its_page_and_one_name_serves_both_pages(server, isolated, projects):
    reviews = {"name": "Mine", "page": "reviews", "query": "q=oracle-agent"}
    issues = {"name": "Mine on issues", "page": "issues", "query": "q=oracle-agent"}

    answers = [
        server.post("/api/pins/views", reviews),
        server.post("/api/pins/views", {"name": "Mine", "page": "issues", "query": "label=bug"}),
        server.post("/api/pins/views", issues),
        server.post("/api/pins/views", {"name": "Mine again", "page": "reviews", "query": "q=oracle-agent"}),
        server.put(at(issues["name"]), {"name": "Mine"}),
        server.put(at("Mine"), {"name": "My reviews"}),
        server.delete(at(issues["name"])),
        server.views(),
    ]
    renamed = reviews | {"name": "My reviews"}

    # The same query on the other page is another view; a name serves one view of either page.
    assert [told(a) for a in answers] == [
        (200, {"views": [reviews]}),
        (409, {"error": "a view named Mine is pinned already"}),
        (200, {"views": [reviews, issues]}),
        (409, {"error": "this view is pinned already, as Mine"}),
        (409, {"error": "a view named Mine is pinned already"}),
        (200, {"views": [renamed, issues]}),
        (200, {"views": [renamed]}),
        (200, {"views": [renamed]}),
    ]
    assert held(isolated) == sf.pins_of([], [stored(renamed)])
    assert valid(2, held(isolated))


NAMES = [("an empty name", ""), ("a name of white space", "   "), ("a name of 81 characters", "a" * 81), ("a name of two lines", "Closed\npage"), ("a name with a carriage return", "Closed\rpage"), ("a name that is no text", 7), ("no name", None), ("a dot", "."), ("two dots", ".."), ("a dot with spaces around it", " . "), ("two dots with spaces around them", " .. ")]
QUERIES = [("a query of 2001 characters", "a" * 2001), ("a query with #", "label=page#top"), ("a query of two lines", "label=page\nstate=closed"), ("a query that is no text", 7), ("no query", None)]


PAGES = [("another page", "inbox"), ("a page in capitals", "Issues"), ("a page that is no text", 1), ("no page", None)]
MALFORMED = (
    [pytest.param(name, "issues", "label=page", NAME_WORDS, id=case) for case, name in NAMES]
    + [pytest.param("A view", "issues", query, QUERY_WORDS, id=case) for case, query in QUERIES]
    + [pytest.param("A view", page, "label=page", PAGE_WORDS, id=case) for case, page in PAGES]
)


@pytest.mark.parametrize(("name", "page", "query", "words"), MALFORMED)
def test_a_malformed_name_or_query_is_refused(server, isolated, projects, name, page, query, words):
    renamed_from = server.post("/api/pins/views", {"name": "Kept", "page": "issues", "query": "label=kept"}).expect_ok()
    before = pins.tip(sf.state_path(isolated))

    pinned = server.post("/api/pins/views", {"name": name, "page": page, "query": query})
    renamed = server.put(at("Kept"), {"name": name}) if words == NAME_WORDS else None

    assert renamed_from.status == 200
    assert (pinned.status, pinned.json) == (400, {"error": words})
    assert renamed is None or (renamed.status, renamed.json) == (400, {"error": words})
    assert pins.tip(sf.state_path(isolated)) == before


def test_the_routes_of_views_take_their_fields_alone(server, isolated, projects):
    server.post("/api/pins/views", CLOSED).expect_ok()
    before = held(isolated)

    refused = [
        server.post("/api/pins/views", CLOSED | {"name": "With more", "pinned": "2026-12-03"}),
        server.post("/api/pins/views", {"name": "No page", "query": "label=x"}),
        server.post("/api/pins/views", ["Listed", "label=x"]),
        server.put(at(CLOSED["name"]), {"name": "Renamed", "query": "label=x"}),
        server.put(at(CLOSED["name"]), {"name": "Renamed", "page": "reviews"}),
        server.put(at(CLOSED["name"]), {}),
        server.delete(at(CLOSED["name"]) + "/more"),
    ]
    boundary = [server.post("/api/pins/views", {"name": "b" * 80, "page": "issues", "query": "c" * 2000}), server.post("/api/pins/views", {"name": "Everything", "page": "reviews", "query": ""})]

    assert [a.status for a in refused] == [400, 400, 400, 400, 400, 400, 404]
    assert [a.status for a in boundary] == [200, 200]
    assert before is not None and before["views"] == [CLOSED]
    assert [v["name"] for v in server.views().json["views"]] == [CLOSED["name"], "b" * 80, "Everything"]


def test_a_view_is_one_commit_on_the_pins_ref_and_moves_the_watch(server, isolated, projects):
    store = sf.state_path(isolated)
    refs = g.refs(store, (sf.MAIN, "refs/coduck/"))
    watched = [server.get("/api/state/watch").expect_ok().json]

    for write in (lambda: server.post("/api/pins/views", CLOSED), lambda: server.put(at(CLOSED["name"]), {"name": "Renamed"}), lambda: server.delete(at("Renamed"))):
        write().expect_ok()
        watched.append(server.get("/api/state/watch").expect_ok().json)

    # Rule 419: each write is one commit on the pins ref, and no version of main, a review or a comments ref moves.
    assert {ref: sha for ref, sha in g.refs(store, (sf.MAIN, "refs/coduck/")).items() if ref != pins.REF} == refs
    assert pins.subjects(store) == [f"pin view {CLOSED['name']}", f"rename view {CLOSED['name']} to Renamed", "unpin view Renamed"]
    assert len({w["version"] for w in watched}) == 1
    assert watched[0]["pins"] is None
    assert [w["pins"] for w in watched[1:]] == [g.version_of(store, commit) for commit in pins.chain(store)]
    assert sf.files_at(store).get("pins.json") is None


def test_two_pins_at_once_lose_neither(server, isolated, projects):
    lock_path = isolated.write_lock
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    answers: dict[str, object] = {}

    def pin(view: dict) -> None:
        answers[view["name"]] = server.post("/api/pins/views", view)

    lock = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        racing = [threading.Thread(target=pin, args=(view,)) for view in (CLOSED, BUGS)]
        for thread in racing:
            thread.start()
        time.sleep(1)
        # Both writes wait on the lock this test holds, so they meet once it is let go.
        waited = dict(answers)
    finally:
        os.close(lock)
    for thread in racing:
        thread.join(timeout=30)

    assert waited == {}
    assert sorted(answers) == sorted([CLOSED["name"], BUGS["name"]])
    assert sorted(v["name"] for v in held(isolated)["views"]) == sorted([CLOSED["name"], BUGS["name"]])


@pytest.mark.parametrize(("text", "schema_refuses"), [pytest.param(text, refuses, id=case) for case, text, refuses in sf.BROKEN_PINS])
def test_an_unreadable_pins_file_is_refused_by_every_route_of_views(server, isolated, projects, text, schema_refuses):
    store = sf.state_path(isolated)
    pins.written(store, text)
    words = pins.UNREADABLE_WORDS

    answers = [
        server.views(),
        server.post("/api/pins/views", BUGS),
        server.put(at("A"), {"name": "B"}),
        server.delete(at("A")),
        server.get("/api/pins"),
        server.put("/api/pins/1-the-feed", {}),
    ]
    feed = server.get("/api/feed").expect_ok().json

    assert [(a.status, a.json) for a in answers] == [(409, {"error": words})] * len(answers)
    assert (feed["pins"], feed["pinsProblem"]) == ([], words)
    assert pins.text(store) == text
    if schema_refuses is not None:
        assert valid(2, json.loads(text)) != schema_refuses


def test_the_schemas_of_both_formats_say_what_coduck_writes(server, isolated, projects):
    found = {form: json.loads(path.read_text()) for form, path in SCHEMAS.items()}
    server.put("/api/pins/1-the-feed", {}).expect_ok()
    server.post("/api/pins/views", CLOSED).expect_ok()
    written = held(isolated)

    for schema in found.values():
        Draft202012Validator.check_schema(schema)
    assert found[2]["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert found[2]["properties"]["projects"] == found[1]["properties"]["projects"]
    assert (valid(2, written), valid(1, written)) == (True, False)
    assert (valid(1, sf.pins_of(["1-the-feed"])), valid(2, sf.pins_of(["1-the-feed"]))) == (True, False)
    assert valid(2, sf.pins_of([], [("a" * 80, "issues", "q" * 2000), ("Everything", "reviews", "")]))
