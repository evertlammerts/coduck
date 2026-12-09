"""The routes of the page for products, projects and issues: the addresses that serve the page, the feed, the watch
the pages poll, the search, names resolved as the command resolves them, the pins and their ref, the loops, and the
blocked issues a project row counts."""

import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import gitfixtures as g
import pagefixtures as pf
import pinsfixtures as pinsf
import statefixtures as sf
from statecases import F

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "src" / "coduck" / "page" / "index.html"
# Not under schema/, which holds the formats of a review alone.
PINS_SCHEMA = ROOT / "src" / "coduck" / "stored" / "pins" / "1" / "pins.schema.json"
SERVED = ["/reviews", "/projects", "/projects/1-the-feed", "/projects/no-such", "/issues", "/issues/14", "/issues/no-such-issue", "/inbox", "/products", "/products/coduck", "/problems", "/issues/%E2%9C%93"]
NOT_SERVED = ["/reviews/", "/issues/", "/projects/", "/products/", "/issues/14/x", "/inbox/x", "/problems/x", "/product", "/project/1-the-feed", "/issue/14", "/products/1-coduck/x"]
HEX16 = re.compile(r"[0-9a-f]{16}")


def told(answer) -> tuple[int, object]:
    """The status and the body of an answer, the version a write of the pins answers taken out, rule 421."""
    body = answer.json
    return answer.status, {key: value for key, value in body.items() if key != "version"} if isinstance(body, dict) else body


def rows(server, folder: str) -> dict[str, dict]:
    return {row["name"]: row for row in server.get(f"/api/{folder}").expect_ok().json[folder]}


def test_page_addresses_serve_the_page(server, example_state):
    page = INDEX.read_bytes()

    served = {address: server.get(address) for address in SERVED}
    refused = {address: server.get(address) for address in NOT_SERVED}

    assert {address: (answer.status, answer.headers["Content-Type"], answer.body == page) for address, answer in served.items()} == dict.fromkeys(SERVED, (200, "text/html; charset=utf-8", True))
    assert {address: (answer.status, answer.json) for address, answer in refused.items()} == {address: (404, {"error": f"nothing at GET {address}"}) for address in NOT_SERVED}
    assert server.get("/").body == page


# The states of an open issue outside the inbox, which the feed's latest issues hold, rule 169.
OUTSIDE = ("proposed", "todo", "in progress", "paused")


def test_feed_counts_the_inbox_and_problems_and_holds_the_latest_and_pins(server, isolated, example_state):
    issues = rows(server, "issues")
    changed_later = [name for name, _, _ in reversed(pf.LATER)]
    # The example's issues were written an hour apart and three changed later, so their latest activity is that order.
    by_activity = [*changed_later, *(name for name in reversed(pf.ISSUE_NAMES) if name not in changed_later)]
    latest = [name for name in by_activity if issues[name]["state"] in OUTSIDE]

    before = server.get("/api/feed").expect_ok().json
    server.put("/api/pins/2-pins-on-the-box", {}).expect_ok()
    server.put("/api/pins/1-the-feed", {}).expect_ok()
    pinned = server.get("/api/feed").expect_ok().json
    pinsf.written_in(isolated, json.dumps({"format": 1, "projects": ["77-gone", "1-the-feed"]}))
    gone = server.get("/api/feed").expect_ok().json["pins"]
    projects = rows(server, "projects")

    assert before == {"version": example_state.version, "inbox": 8, "problems": 4, "open": 21, "latest": [issues[name] for name in latest[:10]], "pins": [], "pinsProblem": None}
    assert [row["name"] for row in before["latest"]] == [
        "22-draw-the-board",
        "17-write-the-readme-of-duckling",
        "39-links-in-the-text",
        "28-children-loop-b",
        "27-children-loop-a",
        "26-keys-for-the-board",
        "25-a-dark-theme",
        "24-show-the-names-of-reviews",
        "23-the-server-answers-the-feed",
        "21-loop-b",
    ]
    assert [row["projects"] for row in before["latest"][:3]] == [["1-the-feed"], [], []]
    assert pinned["pins"] == [{"name": "2-pins-on-the-box", "project": projects["2-pins-on-the-box"]}, {"name": "1-the-feed", "project": projects["1-the-feed"]}]
    assert gone == [{"name": "77-gone", "project": None}, {"name": "1-the-feed", "project": projects["1-the-feed"]}]


def test_the_feed_takes_the_latest_by_name_when_they_changed_at_once(server, isolated):
    written = {f"issues/{n}-planned-{n}.md": sf.issue(f"Planned {n}", state="todo") for n in range(1, 13)}
    sf.seed(isolated, sf.PRODUCTS | written | {f"issues/{n}-reported-{n}.md": sf.issue(f"Reported {n}") for n in range(13, 16)})

    feed = server.get("/api/feed").expect_ok().json

    assert (feed["inbox"], feed["open"], [row["name"] for row in feed["latest"]]) == (3, 12, [f"{n}-planned-{n}" for n in range(1, 11)])


def test_watch_moves_with_main_and_pins(server, isolated, example_state):
    nothing = server.get("/api/state/watch")

    example_state.commit({"issues/40-a-new-one.md": sf.issue("A new one")})
    moved = server.get("/api/state/watch").expect_ok().json
    server.put("/api/pins/1-the-feed", {}).expect_ok()
    pinned = server.get("/api/state/watch").expect_ok().json
    server.put("/api/pins/2-pins-on-the-box", {}).expect_ok()
    again = server.get("/api/state/watch").expect_ok().json
    server.delete("/api/pins/2-pins-on-the-box").expect_ok()
    back = server.get("/api/state/watch").expect_ok().json
    versions = [g.version_of(sf.state_path(isolated), commit) for commit in pinsf.chain(sf.state_path(isolated))]

    assert (nothing.status, set(nothing.json)) == (200, {"version", "comments", "reviews", "pins", "remote", "held", "signal"})
    assert apart(nothing.json) == {"version": example_state.commits[-2], "comments": None, "reviews": None, "pins": None, "held": None}
    assert apart(moved) == {"version": example_state.version, "comments": None, "reviews": None, "pins": None, "held": None}
    assert (pinned["version"], pinned["comments"]) == (example_state.version, None)
    # Rule 418: the digest of the pins is the version of the pins ref, so an unpin moves it on, never back.
    assert [pinned["pins"], again["pins"], back["pins"]] == versions
    assert apart(back) == apart(pinned) | {"pins": back["pins"]}


def apart(watched: dict) -> dict:
    """The watch without the digest of the remote, which the pushes to a seeded store's remote move meanwhile, and
    without the signal of a change, which every write draws anew at random, rule 422."""
    return {key: value for key, value in watched.items() if key not in ("remote", "signal")}


def test_watch_before_the_state_repository_is_made(server, isolated):
    answer = server.get("/api/state/watch")

    assert (answer.status, answer.json) == (200, {"version": None, "comments": None, "reviews": None, "pins": None, "remote": None, "held": None, "signal": None})
    assert not sf.state_path(isolated).exists()


def test_search_finds_by_words_of_title_and_name_and_caps_each_kind(server, isolated, example_state):
    issue_files = {n: sf.issue(f"Capped issue {n}", state="todo" if n != 2 else "complete") for n in range(1, 8)}
    # An hour apart, but for the last two, which share their commit and so the time they were created.
    for group in ([1], [2], [3], [4], [5], [7, 6]):
        example_state.commit({f"issues/{40 + n}-capped-issue-{n}.md": issue_files[n] for n in group})
    example_state.commit({f"projects/{6 + n}-capped-project-{n}.md": sf.project(f"Capped project {n}") for n in range(1, 6)} | {f"products/{3 + n}-capped-product-{n}.md": sf.product(f"Capped product {n}") for n in range(1, 5)})
    issues, projects, products = rows(server, "issues"), rows(server, "projects"), rows(server, "products")

    def found(query: str) -> dict:
        answer = server.get(f"/api/search?q={query}").expect_ok().json
        assert answer["version"] == example_state.version
        assert set(answer) == {"version", "issues", "projects", "products"}
        for folder, listed in (("issues", issues), ("projects", projects), ("products", products)):
            assert [row == listed[row["name"]] for row in answer[folder]] == [True] * len(answer[folder])
        return {folder: [row["name"] for row in answer[folder]] for folder in ("issues", "projects", "products")}

    assert found("pins") == {"issues": ["16-a-lock-for-the-pins-file", "14-keep-the-pins-in-a-file", "36-drag-the-pins"], "projects": ["2-pins-on-the-box"], "products": []}
    assert found("KEEP%20pins") == {"issues": ["14-keep-the-pins-in-a-file"], "projects": [], "products": []}
    assert found("keep") == {"issues": ["14-keep-the-pins-in-a-file", "35-keep-a-database"], "projects": [], "products": []}
    assert found("16") == {"issues": ["16-a-lock-for-the-pins-file"], "projects": [], "products": []}
    assert found("state") == {"issues": ["14-keep-the-pins-in-a-file"], "projects": [], "products": []}
    assert found("coduck%27s") == {"issues": [], "projects": [], "products": ["2-coduck"]}
    capped = found("capped")
    assert capped["issues"] == ["46-capped-issue-6", "47-capped-issue-7", "45-capped-issue-5", "44-capped-issue-4", "43-capped-issue-3", "41-capped-issue-1"]
    assert len(capped["projects"]) == 4 and set(capped["projects"]) <= {f"{6 + n}-capped-project-{n}" for n in range(1, 6)}
    assert len(capped["products"]) == 3 and set(capped["products"]) <= {f"{3 + n}-capped-product-{n}" for n in range(1, 5)}
    assert found("nothing%20at%20all") == {"issues": [], "projects": [], "products": []}


@pytest.mark.parametrize("query", ["", "?q=", "?q=a&q=b", "?q=" + "a" * 201, "?q=a%00b"])
def test_a_search_needs_one_query_of_at_most_200_characters(query, server, example_state):
    answer = server.get(f"/api/search{query}")

    assert answer.status == 400
    assert set(answer.json) == {"error"}


def test_a_search_of_200_characters_is_answered(server, example_state):
    answer = server.get("/api/search?q=" + "a" * 200)

    assert (answer.status, answer.json) == (200, {"version": example_state.version, "issues": [], "projects": [], "products": []})


def test_names_resolve_as_the_command_does(coduck, server, example_state, tmp_path):
    example_state.commit({"issues/14-another-fourteen.md": sf.issue("Another fourteen")})
    asked = {
        ("issues", "14"): None,
        ("issues", "16"): "16-a-lock-for-the-pins-file",
        ("issues", "keep-the-pins-in-a-file"): "14-keep-the-pins-in-a-file",
        ("issues", "14-keep-the-pins-in-a-file"): "14-keep-the-pins-in-a-file",
        ("projects", "1"): "1-the-feed",
        ("projects", "the-feed"): "1-the-feed",
        ("products", "coduck"): None,
        ("products", "3"): "3-duckling",
        ("issues", "nothing"): None,
        ("issues", "i1"): "i1-no-state",
        ("projects", "6"): "6-no-state",
    }

    answers = {key: server.get(f"/api/names/{key[0]}/{key[1]}") for key in asked}
    shown = {key: coduck(tmp_path, key[0].removesuffix("s"), "show", key[1]) for key in asked}

    for key, name in asked.items():
        if name is not None:
            assert (answers[key].status, answers[key].json) == (200, {"name": name}), key
            assert shown[key].out.startswith(f"{key[0].removesuffix('s')} {name}"), key
    assert (answers[("issues", "14")].status, answers[("issues", "14")].json) == (409, {"error": "issue 14 is the id of 14-another-fourteen and 14-keep-the-pins-in-a-file; name the issue in full", "names": ["14-another-fourteen", "14-keep-the-pins-in-a-file"]})
    assert (answers[("products", "coduck")].status, answers[("products", "coduck")].json) == (409, {"error": "coduck is the words of 1-coduck and 2-coduck; name the product in full", "names": ["1-coduck", "2-coduck"]})
    assert (answers[("issues", "nothing")].status, answers[("issues", "nothing")].json) == (404, {"error": "there is no issue nothing"})
    for key in (("issues", "14"), ("products", "coduck"), ("issues", "nothing")):
        assert (shown[key].status, shown[key].err) == (1, f"coduck: {answers[key].json['error']}\n"), key
    assert server.get("/api/names/reviews/1").status == 404
    assert server.get("/api/names/issues").status == 404


def test_pins_are_added_in_order_and_removed(server, isolated, example_state):
    answers = [
        server.get("/api/pins"),
        server.put("/api/pins/2-pins-on-the-box", {}),
        server.put("/api/pins/1-the-feed", {}),
        server.put("/api/pins/2-pins-on-the-box", {}),
        server.get("/api/pins"),
        server.delete("/api/pins/2-pins-on-the-box"),
        server.delete("/api/pins/2-pins-on-the-box"),
        server.put("/api/pins/99-no-such-project", {}),
        server.put("/api/pins/1", {}),
        server.put("/api/pins/4-old-work", {"at": 0}),
        server.put("/api/pins/4-old-work", {}, write_header=False),
        server.delete("/api/pins/1-the-feed", write_header=False),
        server.put("/api/pins/4-old-work", {}),
        server.get("/api/pins"),
    ]

    assert [told(answer) for answer in answers] == [
        (200, {"pins": []}),
        (200, {"pins": ["2-pins-on-the-box"]}),
        (200, {"pins": ["2-pins-on-the-box", "1-the-feed"]}),
        (200, {"pins": ["2-pins-on-the-box", "1-the-feed"]}),
        (200, {"pins": ["2-pins-on-the-box", "1-the-feed"]}),
        (200, {"pins": ["1-the-feed"]}),
        (404, {"error": "2-pins-on-the-box is not pinned"}),
        (404, {"error": "there is no project 99-no-such-project"}),
        (404, {"error": "there is no project 1"}),
        (400, answers[9].json),
        (403, answers[10].json),
        (403, answers[11].json),
        (200, {"pins": ["1-the-feed", "4-old-work"]}),
        (200, {"pins": ["1-the-feed", "4-old-work"]}),
    ]
    assert sf.main(sf.state_path(isolated)) == example_state.version


def test_the_pins_form_is_valid(server, isolated, example_state):
    schema = json.loads(PINS_SCHEMA.read_text())
    server.put("/api/pins/3-the-search", {}).expect_ok()
    server.put("/api/pins/1-the-feed", {}).expect_ok()

    held = pinsf.held_in(isolated)

    assert held == {"format": 1, "projects": ["3-the-search", "1-the-feed"]}
    Draft202012Validator.check_schema(schema)
    assert list(Draft202012Validator(schema).iter_errors(held)) == []
    assert [error.message for error in Draft202012Validator(schema).iter_errors({"format": 2, "projects": []})] != []
    assert sf.files_at(sf.state_path(isolated)).get("pins.json") is None


@pytest.mark.parametrize("held", [json.dumps({"format": 2, "projects": ["1-the-feed"]}), "{", json.dumps(["1-the-feed"]), json.dumps({"format": 1, "projects": "1-the-feed"})])
def test_a_pins_file_in_another_format_is_refused(held, server, isolated, example_state):
    pinsf.written_in(isolated, held)
    words = pinsf.UNREADABLE_WORDS

    answers = [server.get("/api/pins"), server.put("/api/pins/3-the-search", {}), server.delete("/api/pins/1-the-feed")]

    assert [(answer.status, answer.json) for answer in answers] == [(409, {"error": words})] * 3
    assert pinsf.text(sf.state_path(isolated)) == held


def test_loops_are_listed_once_each(server, example_state):
    example_state.commit(
        {
            "issues/50-x.md": sf.issue("X", children=["48-y"]),
            "issues/48-y.md": sf.issue("Y", children=["49-z"]),
            "issues/49-z.md": sf.issue("Z", children=["50-x"]),
            "issues/51-itself.md": sf.issue("Itself", blocked_by=["51-itself"]),
            "issues/52-unreadable.md": f"{F}\nproduct: 1-coduck\nchildren:\n  - 53-reads\n{F}\n# Unreadable\n",
            "issues/53-reads.md": sf.issue("Reads", children=["52-unreadable"]),
        }
    )

    answer = server.get("/api/loops").expect_ok().json

    assert answer["version"] == example_state.version
    assert sorted(answer["loops"], key=lambda loop: (loop["field"], loop["names"])) == [
        {"field": "blocked-by", "names": ["20-loop-a", "21-loop-b"]},
        {"field": "blocked-by", "names": ["51-itself"]},
        {"field": "children", "names": ["27-children-loop-a", "28-children-loop-b"]},
        {"field": "children", "names": ["48-y", "49-z", "50-x"]},
    ]


def test_project_rows_count_their_blocked_issues(server, example_state):
    example_state.commit(
        {
            "projects/7-blocked.md": sf.project("Blocked", issues=["52-holder", "14-keep-the-pins-in-a-file", "20-loop-a", "53-closed-and-blocked"]),
            "issues/52-holder.md": sf.issue("Holder", state="todo", children=["14-keep-the-pins-in-a-file", "21-loop-b"]),
            "issues/53-closed-and-blocked.md": sf.issue("Closed and blocked", state="cancelled", blocked_by=["16-a-lock-for-the-pins-file"]),
        }
    )

    projects = rows(server, "projects")
    one = server.get("/api/projects/7-blocked").expect_ok().json["project"]

    assert {name: row["blocked"] for name, row in projects.items()} == {
        "1-the-feed": 0,
        "2-pins-on-the-box": 1,
        "3-the-search": 0,
        "4-old-work": 0,
        "5-an-empty-plan": 0,
        "6-no-state": 0,
        "7-blocked": 3,
    }
    assert one["blocked"] == 3
