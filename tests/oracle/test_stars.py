"""Rules 186 to 191, the server's side: a star is the reviewer's mark on one issue or one review, kept beside the
projects and the views in the pins ref of the state repository, rule 415, in format 3 while a star is set; the routes
under /api/pins/stars set it and take it away under the one write lock, refuse what names nothing, and refuse pins
this version cannot read, as the routes of the pins and the views do."""

import fcntl
import json
import os
import threading
import time
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import gitfixtures as g
import pinsfixtures as pins
import statefixtures as sf
from statecases import F

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = {form: ROOT / "src" / "coduck" / "stored" / "pins" / str(form) / "pins.schema.json" for form in (1, 2, 3)}
SPLIT, OTHER, BAD = "1-split-the-parser", "2-keep-the-parser-small", "i1-no-state"
FILES = sf.REVIEWED | {
    f"issues/{SPLIT}.md": sf.issue("Split the parser", state="todo"),
    f"issues/{OTHER}.md": sf.issue("Keep the parser small", state="todo"),
    f"issues/{BAD}.md": f"{F}\nproduct: {sf.REVIEWED_PRODUCT}\n{F}\n# No state\n",
    "projects/1-the-feed.md": sf.project("The feed", product=sf.REVIEWED_PRODUCT),
}
VIEW = {"name": "Mine", "page": "reviews", "query": "q=parser"}
BODY = "a star takes nothing but the kind and the name of what it marks, in its address"
NO_STARS = {"stars": {"issues": [], "reviews": []}}


def star(kind: str, name: str) -> str:
    return f"/api/pins/stars/{kind}/{name}"


def stars(issues: list[str], reviews: list[str]) -> dict:
    return {"stars": {"issues": issues, "reviews": reviews}}


def held(isolated) -> dict:
    found = pins.held_in(isolated)
    assert found is not None, "the pins ref is there"
    return found


def valid(form: int, found: object) -> bool:
    return not list(Draft202012Validator(json.loads(SCHEMAS[form].read_text())).iter_errors(found))


def told(answer) -> tuple[int, object]:
    """The status and the body of an answer, the version a write of the pins answers taken out, rule 421."""
    body = answer.json
    return answer.status, {key: value for key, value in body.items() if key != "version"} if isinstance(body, dict) else body


@pytest.fixture
def review(repo, coduck, isolated, note) -> str:
    """The state repository with two issues, one that cannot be read, a project, and a review of the repo's branch;
    answers the review's name."""
    sf.seed(isolated, FILES)
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


def test_a_star_is_set_and_taken_away_on_an_issue_and_a_review(server, isolated, review):
    answers = [
        server.get("/api/pins/stars"),
        server.put(star("issues", SPLIT), {}),
        server.put(star("reviews", review), {}),
        server.put(star("issues", OTHER), {}),
        server.put(star("issues", SPLIT), {}),
        server.delete(star("issues", SPLIT)),
        server.delete(star("issues", SPLIT)),
        server.delete(star("reviews", review)),
        server.delete(star("reviews", review)),
        server.put(star("issues", SPLIT), {}, write_header=False),
        server.delete(star("issues", OTHER), write_header=False),
        server.get("/api/pins/stars"),
    ]

    assert [told(a) for a in answers] == [
        (200, NO_STARS),
        (200, stars([SPLIT], [])),
        (200, stars([SPLIT], [review])),
        (200, stars([SPLIT, OTHER], [review])),
        (200, stars([SPLIT, OTHER], [review])),
        (200, stars([OTHER], [review])),
        (404, {"error": f"issue {SPLIT} is not starred"}),
        (200, stars([OTHER], [])),
        (404, {"error": f"review {review} is not starred"}),
        (403, answers[9].json),
        (403, answers[10].json),
        (200, stars([OTHER], [])),
    ]
    assert held(isolated) == sf.pins_of([], stars=([OTHER], []))


def test_a_star_is_one_commit_on_the_pins_ref_and_moves_the_watch(server, isolated, review):
    store = sf.state_path(isolated)
    refs = g.refs(store, (sf.MAIN, "refs/coduck/"))
    watched = [server.get("/api/state/watch").expect_ok().json]

    writes = (
        lambda: server.put(star("issues", SPLIT), {}),
        lambda: server.put(star("reviews", review), {}),
        lambda: server.delete(star("issues", SPLIT)),
        lambda: server.delete(star("reviews", review)),
    )
    for write in writes:
        write().expect_ok()
        watched.append(server.get("/api/state/watch").expect_ok().json)

    # Rule 419: each write is one commit on the pins ref, and no version of main, a review or a comments ref moves.
    assert {ref: sha for ref, sha in g.refs(store, (sf.MAIN, "refs/coduck/")).items() if ref != pins.REF} == refs
    assert pins.subjects(store) == [f"star issue {SPLIT}", f"star review {review}", f"unstar issue {SPLIT}", f"unstar review {review}"]
    assert len({w["version"] for w in watched}) == 1
    assert len({w["reviews"] for w in watched}) == 1
    assert watched[0]["pins"] is None
    assert [w["pins"] for w in watched[1:]] == [g.version_of(store, commit) for commit in pins.chain(store)]


def test_the_file_takes_format_3_with_a_star_and_goes_back_to_2_or_1(server, isolated, review):
    steps = []
    for write in (
        lambda: server.put("/api/pins/1-the-feed", {}),
        lambda: server.put(star("issues", SPLIT), {}),
        lambda: server.delete(star("issues", SPLIT)),
        lambda: server.post("/api/pins/views", VIEW),
        lambda: server.put(star("reviews", review), {}),
        lambda: server.delete(star("reviews", review)),
    ):
        write().expect_ok()
        steps.append(held(isolated))
    view = (VIEW["name"], VIEW["page"], VIEW["query"])

    assert steps == [
        sf.pins_of(["1-the-feed"]),
        sf.pins_of(["1-the-feed"], stars=([SPLIT], [])),
        sf.pins_of(["1-the-feed"]),
        sf.pins_of(["1-the-feed"], [view]),
        sf.pins_of(["1-the-feed"], [view], stars=([], [review])),
        sf.pins_of(["1-the-feed"], [view]),
    ]
    assert [valid(found["format"], found) for found in steps] == [True] * len(steps)
    assert [valid(3, found) for found in steps] == [False, True, False, False, True, False]


def test_a_pins_file_of_1_1_0_is_read_as_it_is(server, isolated, review):
    store = sf.state_path(isolated)
    # Written by hand, as 1.1.0 reads it: its keys in another order, on one line, with no line end.
    written = json.dumps({"views": [VIEW], "projects": ["1-the-feed"], "format": 2})
    pins.written(store, written)

    read = [server.get("/api/pins/stars"), server.views(), server.get("/api/pins")]

    assert [(a.status, a.json) for a in read] == [(200, NO_STARS), (200, {"views": [VIEW]}), (200, {"pins": ["1-the-feed"]})]
    assert pins.text(store) == written

    server.put(star("issues", SPLIT), {}).expect_ok()

    assert held(isolated) == sf.pins_of(["1-the-feed"], [(VIEW["name"], VIEW["page"], VIEW["query"])], stars=([SPLIT], []))


def test_pins_and_views_keep_the_stars(server, isolated, review):
    server.put(star("issues", SPLIT), {}).expect_ok()
    server.put(star("reviews", review), {}).expect_ok()

    answers = [
        server.put("/api/pins/1-the-feed", {}),
        server.post("/api/pins/views", VIEW),
        server.put(f"/api/pins/views/{VIEW['name']}", {"name": "Mine on the parser"}),
        server.delete("/api/pins/views/Mine%20on%20the%20parser"),
        server.delete("/api/pins/1-the-feed"),
    ]
    feed = server.get("/api/feed").expect_ok().json

    assert [told(a) for a in answers] == [
        (200, {"pins": ["1-the-feed"]}),
        (200, {"views": [VIEW]}),
        (200, {"views": [VIEW | {"name": "Mine on the parser"}]}),
        (200, {"views": []}),
        (200, {"pins": []}),
    ]
    assert (feed["pins"], feed["pinsProblem"]) == ([], None)
    assert held(isolated) == sf.pins_of([], stars=([SPLIT], [review]))
    assert server.get("/api/pins/stars").json == stars([SPLIT], [review])


def test_no_such_thing_no_star_a_body_and_another_kind_are_refused(server, isolated, review):
    store = sf.state_path(isolated)
    older = "9-an-older-review"
    g.git(store, "update-ref", g.review_ref(older), g.commit_of(store, g.review_ref(review)), "")
    record = g.read_review(store, review).review
    g.rewrite_review(store, older, {k: v for k, v in record.items() if k not in g.OF_THE_STORE + g.OF_FORMAT_9} | {"format": 7, "repo": "demo", "base": g.full_ref(record["base"])})

    answers = {
        "no such issue": server.put(star("issues", "99-nothing"), {}),
        "an issue by its id": server.put(star("issues", "1"), {}),
        "no such review": server.put(star("reviews", "99-nothing"), {}),
        "a review this version does not read": server.put(star("reviews", older), {}),
        "a body": server.put(star("issues", SPLIT), {"at": 0}),
        "another kind": server.put(star("projects", "1-the-feed"), {}),
        "no star": server.delete(star("issues", SPLIT)),
    }

    assert {what: (a.status, a.json) for what, a in answers.items()} == {
        "no such issue": (404, {"error": "there is no issue 99-nothing"}),
        "an issue by its id": (404, {"error": "there is no issue 1"}),
        "no such review": (404, {"error": "there is no review 99-nothing"}),
        "a review this version does not read": (404, {"error": f"there is no review {older}"}),
        "a body": (400, {"error": BODY}),
        "another kind": (404, {"error": "nothing at PUT /api/pins/stars/projects/1-the-feed"}),
        "no star": (404, {"error": f"issue {SPLIT} is not starred"}),
    }
    assert pins.tip(store) is None


def test_an_issue_that_cannot_be_read_can_be_starred(server, isolated, review):
    starred = server.put(star("issues", BAD), {})

    assert told(starred) == (200, stars([BAD], []))
    assert held(isolated) == sf.pins_of([], stars=([BAD], []))


def test_two_stars_at_once_lose_neither(server, isolated, review):
    lock_path = isolated.write_lock
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    answers: dict[str, object] = {}

    def put(kind: str, name: str) -> None:
        answers[name] = server.put(star(kind, name), {})

    lock = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        racing = [threading.Thread(target=put, args=pair) for pair in (("issues", SPLIT), ("reviews", review))]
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
    assert sorted(answers) == sorted([SPLIT, review])
    assert server.get("/api/pins/stars").json == stars([SPLIT], [review])


def test_a_star_of_a_review_whose_ref_is_gone_stays(server, isolated, review):
    store = sf.state_path(isolated)
    server.put(star("reviews", review), {}).expect_ok()
    server.put(star("issues", OTHER), {}).expect_ok()
    tip = g.commit_of(store, g.review_ref(review))
    g.git(store, "update-ref", "-d", g.review_ref(review), tip)
    sf.hand_commit(store, {f"issues/{OTHER}.md": None}, message="Take an issue away by hand\n")

    kept = server.get("/api/pins/stars")
    again = server.put(star("reviews", review), {})
    g.git(store, "update-ref", g.review_ref(review), tip, "")
    back = server.get("/api/pins/stars")
    taken = server.delete(star("issues", OTHER))

    assert (kept.status, kept.json) == (200, stars([OTHER], [review]))
    assert (again.status, again.json) == (404, {"error": f"there is no review {review}"})
    assert back.json == stars([OTHER], [review])
    # Nothing but its route takes away the star of an issue whose file is gone.
    assert told(taken) == (200, stars([], [review]))


@pytest.mark.parametrize(("text", "schema_refuses"), [pytest.param(text, refuses, id=case) for case, text, refuses in sf.BROKEN_STARS])
def test_an_unreadable_pins_file_is_refused_by_every_route_of_stars(server, isolated, review, text, schema_refuses):
    store = sf.state_path(isolated)
    pins.written(store, text)
    words = pins.UNREADABLE_WORDS

    answers = [
        server.get("/api/pins/stars"),
        server.put(star("issues", SPLIT), {}),
        server.delete(star("issues", SPLIT)),
        server.put(star("reviews", review), {}),
        server.get("/api/pins"),
        server.views(),
    ]
    feed = server.get("/api/feed").expect_ok().json

    assert [(a.status, a.json) for a in answers] == [(409, {"error": words})] * len(answers)
    assert (feed["pins"], feed["pinsProblem"]) == ([], words)
    assert pins.text(store) == text
    if schema_refuses is not None:
        assert valid(3, json.loads(text)) != schema_refuses


def test_the_schema_of_format_3_says_what_coduck_writes(server, isolated, review):
    found = {form: json.loads(path.read_text()) for form, path in SCHEMAS.items()}
    server.put("/api/pins/1-the-feed", {}).expect_ok()
    server.put(star("issues", SPLIT), {}).expect_ok()
    written = held(isolated)

    for schema in found.values():
        Draft202012Validator.check_schema(schema)
    assert found[3]["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert (found[3]["properties"]["projects"], found[3]["properties"]["views"]) == (found[2]["properties"]["projects"], found[2]["properties"]["views"])
    assert (valid(3, written), valid(2, written), valid(1, written)) == (True, False, False)
