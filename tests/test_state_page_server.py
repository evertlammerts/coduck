"""The server side of the page for products, projects and issues where the oracle tests do not reach it: the lock of
the pins with two writers at once, pins edited by hand and pins this version cannot read, the schema of the pins and
that the package ships it, the memo of the catalog, the order and the caps of the search, the
loops, the blocked issues a project row counts, the newest of the inbox, what the watch digests, a save of a title or
a text over the value it was opened with, and the list routes, which read no query."""

from __future__ import annotations

import fcntl
import http.client
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import zipfile
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import gitfixtures as g
import pinsfixtures as pinsf
import statecases as cases
import statefixtures as sf
from coduck import comments, common, issues, pins
from coduck import git as coduck_git
from coduck.server import Handler, Listener
from runfixtures import REAL_UV

F = cases.F
ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "src" / "coduck" / "stored" / "pins" / "1" / "pins.schema.json"
DOUBLE = "-" * 2
PRODUCTS = sf.PRODUCTS
# Long enough for a writer that waits on the lock to show it waits, short enough to keep the test quick.
PAUSE = 0.3
LIMIT = 20


# The reviewer, as the server writes for the reviewer.
WRITER = common.Writer("Eva", common.REVIEWER)


def bare(found: dict) -> dict:
    """What a write of the pins answers, the version it answers taken out, rule 421."""
    return {key: value for key, value in found.items() if key != "version"}


def started(*calls) -> list[threading.Thread]:
    threads = [threading.Thread(target=call, daemon=True) for call in calls]
    for thread in threads:
        thread.start()
    return threads


def ended(threads: list[threading.Thread]) -> bool:
    """Whether every thread ended within the time limit."""
    deadline = time.monotonic() + LIMIT
    for thread in threads:
        thread.join(max(0, deadline - time.monotonic()))
    return not any(thread.is_alive() for thread in threads)


# Pins a hand may leave that this version cannot read, by what is wrong with them.
UNREADABLE_PINS = {
    "no JSON": b'{"format": 1, "projects": ["1-p"]',
    "a comma too many": b'{"format": 1, "projects": ["1-p",]}',
    "no UTF-8": b'{"format": 1, "projects": ["\xff"]}',
    "another format": b'{"format": 2, "projects": ["1-p"]}',
    "a format of true": b'{"format": true, "projects": ["1-p"]}',
    "a format as text": b'{"format": "1", "projects": ["1-p"]}',
    "a format of 1.5": b'{"format": 1.5, "projects": ["1-p"]}',
    "no format": b'{"projects": ["1-p"]}',
    "no projects": b'{"format": 1}',
    "projects as text": b'{"format": 1, "projects": "1-p"}',
    "a name that is no text": b'{"format": 1, "projects": [1]}',
    "an empty name": b'{"format": 1, "projects": [""]}',
    "a name twice": b'{"format": 1, "projects": ["1-p", "1-p"]}',
    "a field it does not know": b'{"format": 1, "projects": ["1-p"], "owner": "Eva"}',
    "a list": b'[{"format": 1, "projects": ["1-p"]}]',
}
NO_JSON = {"no JSON", "a comma too many", "no UTF-8"}


def test_a_second_writer_of_the_pins_waits_for_the_lock(isolated):
    isolated.write_lock.parent.mkdir(parents=True)
    held = os.open(isolated.write_lock, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(held, fcntl.LOCK_EX)
    answers = []

    try:
        writer = started(lambda: answers.append(pins.pin(WRITER, "1-p")["pins"]))
        time.sleep(PAUSE)
        waited = writer[0].is_alive() and pinsf.tip(sf.state_path(isolated)) is None
    finally:
        os.close(held)

    assert waited
    assert ended(writer)
    assert answers == [["1-p"]]
    assert pins.read() == ["1-p"]


def test_two_writers_at_once_lose_no_pin(isolated, monkeypatch):
    pins.pin(WRITER, "1-p")
    reading = pins.content

    def slow(where: Path, commit: str | None) -> pins.Pins:
        found = reading(where, commit)
        time.sleep(PAUSE)
        return found

    monkeypatch.setattr(pins, "content", slow)
    writers = started(lambda: pins.pin(WRITER, "2-q"), lambda: pins.pin(WRITER, "3-r"), lambda: pins.unpin(WRITER, "1-p"))
    finished = ended(writers)
    monkeypatch.setattr(pins, "content", reading)

    assert finished
    assert sorted(pins.read()) == ["2-q", "3-r"]


def test_a_pins_file_edited_by_hand_is_read_as_written_and_rewritten_only_by_a_change(server, isolated):
    sf.seed(isolated, PRODUCTS | {"projects/1-p.md": sf.project("P"), "projects/2-q.md": sf.project("Q"), "projects/3-r.md": sf.project("R")})
    store = sf.state_path(isolated)
    by_hand = b'{\n    "projects": [ "2-q", "9-gone", "1-p" ],\n    "format": 1\n}\n'
    pinsf.written(store, by_hand)

    read = server.get("/api/pins").expect_ok().json
    feed = server.get("/api/feed").expect_ok().json
    again = bare(server.put("/api/pins/1-p", {}).expect_ok().json)
    untouched = pinsf.data(store)
    added = bare(server.put("/api/pins/3-r", {}).expect_ok().json)
    dropped = bare(server.delete("/api/pins/9-gone").expect_ok().json)
    written = pinsf.held(store)

    assert read == {"pins": ["2-q", "9-gone", "1-p"]}
    assert [(pin["name"], None if pin["project"] is None else pin["project"]["title"]) for pin in feed["pins"]] == [("2-q", "Q"), ("9-gone", None), ("1-p", "P")]
    assert (again, untouched) == ({"pins": ["2-q", "9-gone", "1-p"]}, by_hand)
    assert added == {"pins": ["2-q", "9-gone", "1-p", "3-r"]}
    assert dropped == {"pins": ["2-q", "1-p", "3-r"]}
    assert written == {"format": 1, "projects": ["2-q", "1-p", "3-r"]}


def test_a_pins_file_this_version_cannot_read_is_refused_by_the_pins_alone_and_left_as_it_is(server, isolated):
    sf.seed(isolated, PRODUCTS | {"projects/1-p.md": sf.project("P"), "issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B", state="todo")})
    store = sf.state_path(isolated)
    refused = (409, {"error": pinsf.UNREADABLE_WORDS})
    fine = server.get("/api/feed").expect_ok().json
    told = (200, fine | {"pinsProblem": pinsf.UNREADABLE_WORDS})

    def asked() -> tuple:
        pinned = [(answer.status, answer.json) for answer in (server.get("/api/pins"), server.put("/api/pins/1-p", {}), server.delete("/api/pins/1-p"))]
        feed, watch = server.get("/api/feed"), server.get("/api/state/watch")
        return pinned, (feed.status, feed.json), (watch.status, (watch.json or {}).get("pins"))

    found = {}
    for case, data in UNREADABLE_PINS.items():
        pinsf.written(store, data)
        found[case] = (asked(), pinsf.data(store) == data)
    pinsf.committed(store, pinsf.a_folder(store))
    folder = asked()

    assert (fine["inbox"], fine["open"], [row["name"] for row in fine["latest"]], fine["pins"], fine["pinsProblem"]) == (1, 1, ["2-b"], [], None)
    assert {case: (pinned, feed, kept) for case, ((pinned, feed, _), kept) in found.items()} == dict.fromkeys(UNREADABLE_PINS, ([refused] * 3, told, True))
    # Rule 418: the watch gives every pins ref it cannot read one fixed digest.
    assert [watch for (_, _, watch), _ in found.values()] == [(200, pinsf.UNREADABLE)] * len(UNREADABLE_PINS)
    assert folder == ([refused] * 3, told, (200, pinsf.UNREADABLE))


def test_the_pins_schema_is_valid_shipped_and_holds_what_coduck_writes_and_reads(isolated, tmp_path):
    schema = json.loads(SCHEMA.read_text())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    pins.pin(WRITER, "1-p")
    pins.pin(WRITER, "2-q")
    pins.unpin(WRITER, "1-p")
    pins.pin(WRITER, "1-p")
    written = pinsf.held(sf.state_path(isolated))
    invalid = {case for case, data in UNREADABLE_PINS.items() if case not in NO_JSON and list(validator.iter_errors(json.loads(data)))}
    uv = shutil.which("uv")
    assert uv, "the check builds the package with uv"
    source = tmp_path / "source"
    shutil.copytree(ROOT / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__"))
    for named_by_the_metadata in ("LICENSE", "README.md", "pyproject.toml"):
        shutil.copy(ROOT / named_by_the_metadata, source / named_by_the_metadata)
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"} | (REAL_UV or {})

    built = subprocess.run([uv, "build", "-q", f"{DOUBLE}wheel", f"{DOUBLE}offline", "-o", str(tmp_path / "dist"), str(source)], env=env, capture_output=True, text=True, timeout=30, check=False)

    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert written == {"format": 1, "projects": ["2-q", "1-p"]}
    assert list(validator.iter_errors(written)) == []
    assert invalid == set(UNREADABLE_PINS) - NO_JSON
    assert (pins.pins_in(b'{"format": 1.0, "projects": []}'), list(validator.iter_errors({"format": 1.0, "projects": []}))) == (pins.Pins(), [])
    assert built.returncode == 0, built.stderr
    (wheel,) = (tmp_path / "dist").glob("*.whl")
    with zipfile.ZipFile(wheel) as package:
        assert package.read("coduck/stored/pins/1/pins.schema.json") == SCHEMA.read_bytes()
        assert package.read("coduck/stored/pins/3/pins.schema.json") == STARS_SCHEMA.read_bytes()


def test_the_catalog_is_read_once_and_followed_after_a_commit(isolated, monkeypatch):
    sf.seed(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A")})
    path = sf.state_path(isolated)
    seeded = sf.main(path)
    reads = []
    reading = issues.catalog

    def counted(snapshot, stamps=True):
        reads.append((snapshot.commit, stamps))
        return reading(snapshot, stamps)

    monkeypatch.setattr(issues, "catalog", counted)

    first, second, third = issues.current(), issues.current(), issues.current()
    moved = sf.hand_commit(path, {"issues/2-b.md": sf.issue("B")})
    after, last = issues.current(), issues.current()

    assert reads == [(seeded, True)]
    assert first is second is third
    assert after is last
    assert (first.version, sorted(first.things["issue"])) == (seeded, ["1-a"])
    assert (after.version, sorted(after.things["issue"])) == (moved, ["1-a", "2-b"])
    assert after.stamps["issues/2-b.md"][0].at == sf.iso(sf.T1)


def test_readers_at_once_read_the_catalog_once(isolated, monkeypatch):
    sf.seed(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A")})
    reads = []
    reading = issues.catalog

    def slow(snapshot, stamps=True):
        reads.append(snapshot.commit)
        time.sleep(PAUSE)
        return reading(snapshot, stamps)

    monkeypatch.setattr(issues, "catalog", slow)
    got = []
    readers = started(*[lambda: got.append(issues.current())] * 4)

    assert ended(readers)
    assert reads == [sf.main(sf.state_path(isolated))]
    assert len(got) == 4 and all(cat is got[0] for cat in got)


def searched(found: dict) -> dict:
    return {kind: [row["name"] for row in found[kind]] for kind in ("issues", "projects", "products")}


def test_search_puts_open_first_then_the_newest_and_caps_each_kind(isolated):
    sf.seed(
        isolated,
        {
            "products/1-coduck.md": sf.product("CoDuck"),
            "products/2-coducks-page.md": sf.product("CoDuck's page"),
            "products/3-duck-pond.md": sf.product("Duck pond"),
            "products/4-ducklings.md": sf.product("Ducklings"),
            "products/5-geese.md": sf.product("Geese"),
            "products/6-bad-duck.md": f"{F}\norigin: [a, b]\n{F}\n# Bad duck\n",
            "projects/1-duck-board.md": sf.project("Duck board"),
            "projects/5-duck-yard.md": sf.project("Duck yard"),
            "projects/6-duck-bad.md": sf.project("Duck bad", state=None),
            "issues/1-duck-a.md": sf.issue("Duck a", state="todo"),
            "issues/2-duck-b.md": sf.issue("Duck b", state="complete"),
            "issues/3-duck-c.md": sf.issue("Duck c"),
            "issues/i1-duck-bad.md": sf.issue("Duck bad", state=None),
        },
    )
    path = sf.state_path(isolated)
    sf.hand_commit(
        path,
        {
            "projects/3-duck-run.md": sf.project("Duck run"),
            "issues/4-duck-d.md": sf.issue("Duck d", state="cancelled"),
            "issues/5-duck-e.md": sf.issue("Duck e", state="in progress"),
            "issues/6-duck-f.md": sf.issue("Duck f", state="paused"),
        },
        when=sf.T1,
    )
    sf.hand_commit(
        path,
        {
            "projects/2-duck-pen.md": sf.project("Duck pen", state="closed"),
            "projects/4-duck-pond.md": sf.project("Duck pond"),
            "issues/7-duck-g.md": sf.issue("Duck g", state="proposed"),
            "issues/8-duck-h.md": sf.issue("Duck h", state="complete"),
        },
        when=sf.T2,
    )
    cat = issues.current()

    found = {query: issues.search(cat, query) for query in ("duck", "DUCK POND", "geese")}
    every = searched(found["duck"])
    rows = found["duck"]

    assert every == {
        "issues": ["7-duck-g", "5-duck-e", "6-duck-f", "1-duck-a", "3-duck-c", "8-duck-h"],
        "projects": ["4-duck-pond", "3-duck-run", "1-duck-board", "5-duck-yard"],
        "products": ["1-coduck", "2-coducks-page", "3-duck-pond"],
    }
    assert rows["version"] == sf.main(path)
    assert rows["issues"][0] == issues.issue_row(cat, "7-duck-g")
    assert rows["projects"][0] == issues.project_row(cat, "4-duck-pond")
    assert rows["products"][0] == issues.product_row(cat, "1-coduck")
    assert searched(found["DUCK POND"]) == {"issues": [], "projects": ["4-duck-pond"], "products": ["3-duck-pond"]}
    assert searched(found["geese"]) == {"issues": [], "projects": [], "products": ["5-geese"]}


def test_search_matches_every_casefolded_word_in_the_name_or_the_title():
    cat = sf.catalog(
        PRODUCTS
        | {
            "issues/10-enten.md": sf.issue("Die Straße der Enten"),
            "issues/11-hund.md": sf.issue("Der Hund"),
            "issues/i1-enten.md": sf.issue("Enten ohne Zustand", state=None),
        }
    )

    found = {query: searched(issues.search(cat, query))["issues"] for query in ("STRASSE enten", "10-enten", "enten hund", "hund 11", "  der  ", "ß")}

    assert found == {"STRASSE enten": ["10-enten"], "10-enten": ["10-enten"], "enten hund": [], "hund 11": ["11-hund"], "  der  ": ["10-enten", "11-hund"], "ß": ["10-enten"]}


def test_a_search_takes_one_q_of_words_within_its_limit(server, isolated):
    sf.seed(isolated, PRODUCTS | {"issues/1-duck.md": sf.issue("Duck")})
    words = "a search takes one q of words, at most 200 characters and no NUL"
    queries = ["", "?q=", "?q=%20%20", "?q=duck&q=duck", "?q=duck&kind=issues", "?q=duck%00", "?q=" + "d" * 201, "?Q=duck"]

    refused = {query: server.get(f"/api/search{query}") for query in queries}
    longest = server.get("/api/search?q=" + "duck+" * 40)

    assert {query: (answer.status, answer.json) for query, answer in refused.items()} == dict.fromkeys(queries, (400, {"error": words}))
    assert (longest.status, searched(longest.json)["issues"]) == (200, ["1-duck"])


def test_loops_are_each_listed_once_from_their_least_name():
    cat = sf.catalog(
        PRODUCTS
        | {
            "issues/2-b.md": sf.issue("B", children=["10-a"]),
            "issues/10-a.md": sf.issue("A", children=["2-b"]),
            "issues/3-c.md": sf.issue("C", children=["3-c"]),
            "issues/4-d.md": sf.issue("D", children=["5-e", "6-f"]),
            "issues/5-e.md": sf.issue("E", children=["4-d"]),
            "issues/6-f.md": sf.issue("F", children=["4-d"]),
            "issues/7-g.md": sf.issue("G", children=["i1-bad", "99-gone"]),
            "issues/i1-bad.md": sf.issue("Bad", state=None, children=["7-g"]),
            "issues/11-k.md": sf.issue("K", blocked_by=["12-l"]),
            "issues/12-l.md": sf.issue("L", blocked_by=["13-m"]),
            "issues/13-m.md": sf.issue("M", state="complete", blocked_by=["11-k"]),
            "issues/20-t.md": sf.issue("T", blocked_by=["22-v"]),
            "issues/21-u.md": sf.issue("U", blocked_by=["20-t"]),
            "issues/22-v.md": sf.issue("V", blocked_by=["21-u"]),
            "issues/30-a.md": sf.issue("A", children=["31-b", "32-c"]),
            "issues/31-b.md": sf.issue("B", children=["30-a", "32-c"]),
            "issues/32-c.md": sf.issue("C", children=["30-a", "31-b"]),
        }
    )

    found = issues.loops(cat)

    assert found["more"] is False
    assert found["loops"] == [
        {"field": "children", "names": ["2-b", "10-a"]},
        {"field": "children", "names": ["3-c"]},
        {"field": "children", "names": ["4-d", "5-e"]},
        {"field": "children", "names": ["4-d", "6-f"]},
        {"field": "children", "names": ["30-a", "31-b"]},
        {"field": "children", "names": ["30-a", "31-b", "32-c"]},
        {"field": "children", "names": ["30-a", "32-c"]},
        {"field": "children", "names": ["30-a", "32-c", "31-b"]},
        {"field": "children", "names": ["31-b", "32-c"]},
        {"field": "blocked-by", "names": ["11-k", "12-l", "13-m"]},
        {"field": "blocked-by", "names": ["20-t", "22-v", "21-u"]},
    ]


@pytest.mark.timeout(30)
def test_a_loop_or_a_chain_as_long_as_a_large_store_is_found_quickly():
    size = 3000
    cycle = {f"issues/{n}-c.md": sf.issue(f"C {n}", children=[f"{n % size + 1}-c"]) for n in range(1, size + 1)}
    chain = {f"issues/{n}-k.md": sf.issue(f"K {n}", children=[f"{n + 1}-k"] if n < size else None) for n in range(1, size + 1)}
    cat = sf.catalog(PRODUCTS | cycle | chain)

    start = time.monotonic()
    found = issues.loops(cat)
    took = time.monotonic() - start

    assert found == {"loops": [{"field": "children", "names": [f"{n}-c" for n in range(1, size + 1)]}], "more": False}
    assert took < 5


def test_loops_stop_at_the_cap_and_say_whether_there_are_more():
    itself = {f"issues/{n}-i.md": sf.issue(f"I {n}", children=[f"{n}-i"]) for n in range(1, 101)}
    blocked = {"issues/200-b.md": sf.issue("B", blocked_by=["200-b"])}

    exactly = issues.loops(sf.catalog(PRODUCTS | itself))
    one_more = issues.loops(sf.catalog(PRODUCTS | itself | blocked))

    assert exactly == {"loops": [{"field": "children", "names": [f"{n}-i"]} for n in range(1, 101)], "more": False}
    assert one_more == exactly | {"more": True}


@pytest.mark.timeout(30)
def test_a_dense_store_answers_its_first_loops_within_a_second(server, isolated):
    names = [f"{n}-n" for n in range(1, 16)]
    sf.seed(isolated, PRODUCTS | {f"issues/{name}.md": sf.issue(name, children=[other for other in names if other != name]) for name in names})

    start = time.monotonic()
    answer = server.get("/api/loops")
    took = time.monotonic() - start
    found = answer.json

    assert (answer.status, set(found), found["version"], found["more"]) == (200, {"version", "loops", "more"}, sf.main(sf.state_path(isolated)), True)
    assert len(found["loops"]) == 100
    assert len({tuple(loop["names"]) for loop in found["loops"]}) == 100
    assert {(loop["field"], loop["names"][0]) for loop in found["loops"]} == {("children", "1-n")}
    assert found["loops"][0] == {"field": "children", "names": ["1-n", "2-n"]}
    assert took < 1


def test_a_project_row_counts_the_distinct_open_blocked_issues_of_its_board():
    cat = sf.catalog(
        PRODUCTS
        | {
            "projects/1-p.md": sf.project("P", issues=["1-a", "2-b", "4-d", "7-g", "8-h", "9-i"]),
            "projects/2-q.md": sf.project("Q", state=None, issues=["1-a"]),
            "projects/3-r.md": sf.project("R"),
            "issues/1-a.md": sf.issue("A", state="todo", blocked_by=["5-e"], children=["3-c"]),
            "issues/2-b.md": sf.issue("B", state="complete", blocked_by=["5-e"]),
            "issues/3-c.md": sf.issue("C", blocked_by=["5-e"]),
            "issues/4-d.md": sf.issue("D", state="todo", blocked_by=["6-f"]),
            "issues/5-e.md": sf.issue("E", state="todo"),
            "issues/6-f.md": sf.issue("F", state="complete"),
            "issues/7-g.md": sf.issue("G", state="todo", children=["3-c"]),
            "issues/8-h.md": sf.issue("H", state="todo", blocked_by=["99-gone"]),
            "issues/9-i.md": sf.issue("I", state="todo", blocked_by=["i1-bad"]),
            "issues/i1-bad.md": sf.issue("Bad", state=None),
        }
    )

    found = {name: issues.project_row(cat, name)["blocked"] for name in ("1-p", "2-q", "3-r")}

    assert found == {"1-p": 2, "2-q": 0, "3-r": 0}


def test_the_feed_holds_the_ten_latest_open_issues_outside_the_inbox_by_name_where_they_were_active_at_once(isolated):
    others = {"issues/13-reported.md": sf.issue("Reported"), "issues/14-done.md": sf.issue("Done", state="complete"), "issues/i1-bad.md": sf.issue("Bad", state=None)}
    states = {"issues/15-paused.md": sf.issue("Paused", state="paused"), "issues/16-proposed.md": sf.issue("Proposed", state="proposed"), "issues/17-going.md": sf.issue("Going", state="in progress")}
    sf.seed(isolated, PRODUCTS | {f"issues/{n}-open.md": sf.issue(f"Open {n}", state="todo") for n in range(1, 13)} | others | states)
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"issues/3-open.md": sf.issue("Open 3, changed", state="todo")}, when=sf.T1)
    sf.hand_commit(path, {"issues/5-open.md": sf.issue("Open 5, changed", state="todo")}, when=sf.T2)
    sf.hand_commit(path, {"issues/13-reported.md": sf.issue("Reported, changed")}, when=sf.T2)
    cat = issues.current()
    comments.act(common.Writer("ada", common.REVIEWER), "issue", "7-open", {"kind": "thread", "body": "Is this still open?"}, cat)

    found = issues.feed(cat, [])

    assert (found["version"], found["inbox"], found["problems"], found["open"], found["pins"]) == (cat.version, 1, 1, 15, [])
    assert [row["name"] for row in found["latest"]] == ["7-open", "5-open", "3-open", "1-open", "2-open", "4-open", "6-open", "8-open", "9-open", "10-open"]
    assert found["latest"][0] == issues.issue_row(cat, "7-open", issues.commented(path))
    assert (found["latest"][0]["activity"]["by"], found["latest"][0]["activity"]["role"], found["latest"][1]["activity"]) == ("ada", common.REVIEWER, sf.stamp(sf.T2))


def test_the_watch_digests_the_comments_refs_and_the_pins_ref(isolated):
    before = issues.watch()
    sf.seed(isolated, PRODUCTS)
    path = sf.state_path(isolated)
    seeded = sf.head(path)
    plain = issues.watch()
    g.git(path, "update-ref", "refs/coduck/comments/issues/1-a", seeded)
    commented = issues.watch()
    g.git(path, "update-ref", "refs/coduck/other", seeded)
    g.git(path, "update-ref", "refs/heads/mainline", seeded)
    elsewhere = issues.watch()
    moved = sf.hand_commit(path, {"issues/1-a.md": sf.issue("A")})
    g.git(path, "update-ref", "refs/coduck/comments/issues/1-a", moved)
    answered = issues.watch()
    pins.pin(WRITER, "1-p")
    pinned = issues.watch()
    pins.unpin(WRITER, "1-p")
    pins.pin(WRITER, "1-p")
    again = issues.watch()
    versions = [g.version_of(path, commit) for commit in pinsf.chain(path)]
    # The check after every test reads each ref under refs/coduck/ as a review or as comments, and these are neither.
    for ref in ("refs/coduck/comments/issues/1-a", "refs/coduck/other"):
        g.git(path, "update-ref", "-d", ref)

    # The digest of the remote is the server's, whose pusher keeps the outcome of the last push.
    assert {key: before[key] for key in ("version", "comments", "reviews", "pins")} == {"version": None, "comments": None, "reviews": None, "pins": None}
    assert {key: plain[key] for key in ("version", "comments", "reviews", "pins")} == {"version": seeded, "comments": None, "reviews": None, "pins": None}
    assert (commented["version"], len(commented["comments"]), int(commented["comments"], 16) >= 0, commented["pins"]) == (seeded, 16, True, None)
    assert elsewhere == commented
    assert answered["version"] == moved
    assert answered["comments"] not in (None, commented["comments"])
    # Rule 418: the digest of the pins is the version of the pins ref, so a pin made again moves it on.
    assert [pinned["pins"], again["pins"]] == [versions[0], versions[-1]] and len(versions) == 3
    assert again == pinned | {"pins": again["pins"]}


def test_a_stamp_says_which_side_wrote_its_commit_and_the_history_is_one_log(isolated, monkeypatch):
    agent, reviewer = common.Writer("stamp-agent", common.AGENT), common.Writer("Eva", common.REVIEWER)

    def at(when: int) -> None:
        for name, value in g.dated(when).items():
            monkeypatch.setenv(name, value)
        # Rule 358: a commit made of an entry takes the time of its entry.
        monkeypatch.setattr(common, "now", lambda: sf.iso(when))

    at(sf.T0)
    issues.create_product(agent, "CoDuck", "")
    at(sf.T0 + 1)
    issues.create_project(agent, "1-coduck", "P", "")
    at(sf.T0 + 2)
    issues.create_issue(agent, "A", "", product="1-coduck", projects=["1-p"])
    at(sf.T0 + 3)
    issues.set_value(reviewer, "issue", "1-a", "state", "todo")
    sf.hand_commit(sf.state_path(isolated), {"issues/2-b.md": sf.issue("B")}, when=sf.T0 + 4)
    running = coduck_git.run
    logs = []

    def counted(args, **kwargs):
        logs.extend(["log"] if "log" in args else [])
        return running(args, **kwargs)

    monkeypatch.setattr(coduck_git, "run", counted)
    cat = issues.current()
    monkeypatch.setattr(coduck_git, "run", running)
    rows = {kind: {row["name"]: row for row in issues.listing(kind, cat)[issues.FOLDERS[kind]]} for kind in ("issue", "project", "product")}

    def stamped(row: dict, *keys: str) -> list[dict]:
        return [row[key] for key in keys]

    assert logs == ["log"]
    assert stamped(rows["product"]["1-coduck"], "created", "changed") == [sf.stamp(sf.T0, "stamp-agent", "agent")] * 2
    assert stamped(rows["project"]["1-p"], "created", "changed", "active") == [sf.stamp(sf.T0 + 1, "stamp-agent", "agent"), sf.stamp(sf.T0 + 2, "stamp-agent", "agent"), sf.stamp(sf.T0 + 3, "Eva", "reviewer")]
    assert stamped(rows["issue"]["1-a"], "created", "changed") == [sf.stamp(sf.T0 + 2, "stamp-agent", "agent"), sf.stamp(sf.T0 + 3, "Eva", "reviewer")]
    assert stamped(rows["issue"]["2-b"], "created", "changed") == [sf.stamp(sf.T0 + 4)] * 2


def test_an_issue_row_counts_its_open_blockers_and_its_open_children():
    cat = sf.catalog(
        PRODUCTS
        | {
            "issues/1-a.md": sf.issue("A", blocked_by=["2-b", "3-c", "99-gone", "i1-bad", "4-d", "2-b"], children=["5-e", "6-f", "99-gone", "i1-bad", "7-g", "5-e"]),
            "issues/2-b.md": sf.issue("B", state="todo"),
            "issues/3-c.md": sf.issue("C", state="complete"),
            "issues/4-d.md": sf.issue("D", state="paused"),
            "issues/5-e.md": sf.issue("E", state="in progress"),
            "issues/6-f.md": sf.issue("F", state="cancelled"),
            "issues/7-g.md": sf.issue("G", state="proposed"),
            "issues/8-h.md": sf.issue("H", blocked_by=["3-c"], children=["6-f"]),
            "issues/i1-bad.md": sf.issue("Bad", state=None, blocked_by=["2-b"], children=["5-e"]),
        }
    )

    found = {name: {key: issues.issue_row(cat, name)[key] for key in ("blocked", "blockers", "childCount", "openChildren")} for name in ("1-a", "8-h", "2-b", "i1-bad")}

    assert found == {
        "1-a": {"blocked": True, "blockers": 2, "childCount": 5, "openChildren": 2},
        "8-h": {"blocked": False, "blockers": 0, "childCount": 1, "openChildren": 0},
        "2-b": {"blocked": False, "blockers": 0, "childCount": 0, "openChildren": 0},
        "i1-bad": {"blocked": False, "blockers": 0, "childCount": 0, "openChildren": 0},
    }


def test_a_name_of_nothing_carries_the_one_name_it_may_mean(server, isolated):
    sf.seed(
        isolated,
        PRODUCTS
        | {
            "issues/14-keep-the-pins.md": sf.issue("Keep the pins"),
            "issues/15-a.md": sf.issue("A"),
            "issues/15-b.md": sf.issue("B"),
            "issues/i1-no-state.md": sf.issue("No state", state=None),
            "projects/1-the-feed.md": sf.project("The feed"),
        },
    )
    asked = ["issues/14-keep", "issues/14-x-y", "issues/i1-wrong", "issues/15-c", "issues/keep", "issues/nothing", "issues/99", "projects/1-feed", "products/2-page"]

    answers = {path: server.get(f"/api/names/{path}") for path in asked}

    assert {path: (answer.status, answer.json) for path, answer in answers.items()} == {
        "issues/14-keep": (404, {"error": "there is no issue 14-keep", "hint": "14-keep-the-pins"}),
        "issues/14-x-y": (404, {"error": "there is no issue 14-x-y", "hint": "14-keep-the-pins"}),
        "issues/i1-wrong": (404, {"error": "there is no issue i1-wrong", "hint": "i1-no-state"}),
        "issues/15-c": (404, {"error": "there is no issue 15-c"}),
        "issues/keep": (404, {"error": "there is no issue keep"}),
        "issues/nothing": (404, {"error": "there is no issue nothing"}),
        "issues/99": (404, {"error": "there is no issue 99"}),
        "projects/1-feed": (404, {"error": "there is no project 1-feed", "hint": "1-the-feed"}),
        "products/2-page": (404, {"error": "there is no product 2-page", "hint": "2-coducks-page"}),
    }


def test_a_product_that_is_no_product_is_still_named_and_the_command_says_so_as_before(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        PRODUCTS
        | {
            "issues/1-orphan.md": sf.issue("Orphan", product="9-gone"),
            "issues/2-a.md": sf.issue("A", children=["1-orphan"]),
            "issues/3-none.md": sf.issue("None", product=None),
            "issues/i1-bad.md": sf.issue("Bad", product="9-gone", state=None),
            "projects/1-p.md": sf.project("P", product="9-gone", issues=["1-orphan"]),
        },
    )
    cat = issues.current()
    gone = {"name": "9-gone", "title": None}

    found = {
        "issue row": issues.issue_row(cat, "1-orphan")["product"],
        "issue view": issues.issue_view(cat, "1-orphan")["product"],
        "board row": issues.issue_view(cat, "2-a")["board"][0]["product"],
        "project row": issues.project_row(cat, "1-p")["product"],
        "project view": issues.project_view(cat, "1-p")["product"],
        "no product field": issues.issue_row(cat, "3-none")["product"],
        "cannot be read": issues.issue_row(cat, "i1-bad")["product"],
        "a product": issues.issue_row(cat, "2-a")["product"],
    }
    shown = [coduck(tmp_path, kind, "show", "1") for kind in ("issues", "projects")]
    listed = coduck(tmp_path, "issues", "list", "-a")

    assert found == {
        "issue row": gone,
        "issue view": gone,
        "board row": gone,
        "project row": gone,
        "project view": gone,
        "no product field": None,
        "cannot be read": None,
        "a product": {"name": "1-coduck", "title": "CoDuck"},
    }
    assert [result.out.split("\n")[1] for result in shown] == ["product: none, 9-gone names no product"] * 2
    assert [line.split()[:3] for line in listed.out.splitlines() if line.startswith("1-orphan")] == [["1-orphan", "inbox", "no"]]


def test_a_project_view_names_the_reviews_its_issues_name_in_the_order_of_its_board():
    cat = sf.catalog(
        PRODUCTS
        | {
            "projects/1-p.md": sf.project("P", issues=["1-a", "3-c", "99-gone", "i1-bad", "2-b"], reviews=["7-r"]),
            "projects/2-q.md": sf.project("Q", state=None, issues=["1-a"]),
            "projects/3-r.md": sf.project("R", issues=["3-c"]),
            "issues/1-a.md": sf.issue("A", reviews=["4-r", "5-r"], children=["2-b"]),
            "issues/2-b.md": sf.issue("B", reviews=["5-r", "6-r"]),
            "issues/3-c.md": sf.issue("C", reviews=["7-r", "4-r"]),
            "issues/i1-bad.md": sf.issue("Bad", state=None, reviews=["8-r"]),
        }
    )

    found = {name: issues.project_view(cat, name)["reviewsThrough"] for name in ("1-p", "2-q", "3-r")}

    assert found == {
        "1-p": [{"name": "4-r", "here": False, "issues": ["1-a", "3-c"]}, {"name": "5-r", "here": False, "issues": ["1-a", "2-b"]}, {"name": "6-r", "here": False, "issues": ["2-b"]}],
        "2-q": [],
        "3-r": [{"name": "7-r", "here": False, "issues": ["3-c"]}, {"name": "4-r", "here": False, "issues": ["3-c"]}],
    }


# What each problem of a case of the table is about: the field, and the name as written that leads nowhere or
# stands twice.
ABOUT = {
    "a field twice": {"field": "product"},
    "a list that never closes": {"field": "labels"},
    "a comment in the header": {},
    "an indented line": {},
    "a header that never closes": {},
    "an issue without a header": {},
    "no product": {"field": "product"},
    "a list for the state": {"field": "state"},
    "a list for the origin": {"field": "origin"},
    "a state of no issue": {"field": "state"},
    "a product of a project that names nothing": {"field": "product", "ref": "99-p"},
    "children that name nothing": {"field": "children", "ref": "99-gone"},
    "issues of a project that name nothing": {"field": "issues", "ref": "99-gone"},
    "a name twice in one list": {"field": "children", "ref": "6-y"},
    "a review twice": {"field": "reviews", "ref": "4-r"},
    "a pull request in another form": {"field": "pull-requests"},
    "a file with a NUL byte": {},
    "a folder": {},
    "issues is no folder": {},
}


def test_a_problem_says_in_fields_which_field_and_which_name_it_is_about():
    files = {name: found for name, found, _, _ in cases.PROBLEMS}

    found = {}
    for name in ABOUT:
        (problem,) = sf.catalog({"products/1-a.md": ""} | files[name]).problems
        shown = problem.as_dict()
        found[name] = {key: shown[key] for key in ("field", "ref") if key in shown}

    assert found == ABOUT


def test_a_save_of_a_text_or_a_title_over_a_value_the_thing_no_longer_holds_is_refused_with_the_value_it_holds(server, isolated):
    sf.seed(
        isolated,
        {
            "products/1-coduck.md": sf.product("CoDuck", text="The engine."),
            "issues/1-a.md": sf.issue("A", text="Old text."),
            "projects/1-p.md": sf.project("P", text="Old brief."),
        },
    )
    path = sf.state_path(isolated)
    things = {"issues": ("1-a", sf.issue("Another A", text="Another text.")), "projects": ("1-p", sf.project("Another P", text="Another brief.")), "products": ("1-coduck", sf.product("Another CoDuck", text="Another engine."))}
    opened = {folder: server.get(f"/api/{folder}/{name}").expect_ok().json[issues.KIND_OF[folder]] for folder, (name, _) in things.items()}
    sf.hand_commit(path, {f"{folder}/{name}.md": file for folder, (name, file) in things.items()})
    moved = sf.main(path)
    stored = {folder: server.get(f"/api/{folder}/{name}").expect_ok().json[issues.KIND_OF[folder]] for folder, (name, _) in things.items()}

    def put(folder: str, field: str, body: dict) -> tuple[int, dict]:
        answer = server.put(f"/api/{folder}/{things[folder][0]}/{field}", body)
        return answer.status, answer.json

    refused = {(folder, field): put(folder, field, {"value": "Mine", "over": opened[folder][field]}) for folder in things for field in ("text", "title")}
    after_refusals = sf.main(path)
    over_the_new = {(folder, field): put(folder, field, {"value": "Mine", "over": stored[folder][field]})[0] for folder in things for field in ("text", "title")}
    without = put("issues", "text", {"value": "Without over."})
    without_commit = sf.head(path)
    the_same = put("issues", "text", {"value": "Without over.", "over": "a text it never held"})
    malformed = [put("issues", "text", {"value": "Mine", "over": None}), put("issues", "title", {"value": "Mine", "over": 3})]

    assert refused == {
        (folder, field): (409, {"error": f"{issues.KIND_OF[folder]} {things[folder][0]} has another {field} since it was opened", "value": stored[folder][field]} | ({"conflict": f"<<<<<<< this instance\nMine\n=======\n{stored[folder][field]}\n>>>>>>> the remote\n"} if field == "text" else {}))
        for folder in things
        for field in ("text", "title")
    }
    assert [stored[folder]["text"] for folder in things] == ["Another text.", "Another brief.", "Another engine."]
    assert after_refusals == moved
    assert over_the_new == dict.fromkeys(over_the_new, 200)
    assert {folder: (view["title"], view["text"]) for folder, view in ((folder, server.get(f"/api/{folder}/{name}").json[issues.KIND_OF[folder]]) for folder, (name, _) in things.items()) if folder != "issues"} == {"projects": ("Mine", "Mine"), "products": ("Mine", "Mine")}
    assert without == (200, {"version": g.version_of(path, without_commit), "value": "Without over."})
    assert the_same == (200, {"version": g.version_of(path, without_commit), "value": "Without over."})
    assert sf.main(path) == without_commit
    assert [status for status, _ in malformed] == [400] * 2


def test_a_save_over_a_value_compares_again_when_another_writer_moved_main_first(isolated, monkeypatch):
    sf.seed(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A", text="Old text.")})
    path = sf.state_path(isolated)
    update_ref = coduck_git.update_ref
    rivals = []

    def a_rival_first(*args, **kwargs):
        if not rivals:
            rivals.append(sf.hand_commit(path, {"issues/1-a.md": sf.issue("A, renamed", text="The rival's text.")}))
        return update_ref(*args, **kwargs)

    monkeypatch.setattr(coduck_git, "update_ref", a_rival_first)
    writer = common.Writer("Eva", common.REVIEWER)

    with pytest.raises(issues.Stale) as text:
        issues.set_text(writer, "issue", "1-a", "Mine.", over="Old text.")
    with pytest.raises(issues.Stale) as title:
        issues.set_value(writer, "issue", "1-a", "title", "Mine", over="A")

    assert (str(text.value), text.value.value) == ("issue 1-a has another text since it was opened", "The rival's text.")
    assert (str(title.value), title.value.value) == ("issue 1-a has another title since it was opened", "A, renamed")
    assert sf.main(path) == rivals[0]


def test_a_change_of_state_over_a_state_the_thing_no_longer_holds_is_refused_with_the_state_it_holds(server, isolated):
    sf.seed(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A"), "projects/1-p.md": sf.project("P", state="closed"), "products/3-p.md": sf.product("P", origin="https://example.test/p")})
    path = sf.state_path(isolated)
    moved = sf.hand_commit(path, {"issues/1-a.md": sf.issue("A", state="todo")})

    def put(route: str, body: dict) -> tuple[int, dict]:
        answer = server.put(route, body)
        return answer.status, answer.json

    stale_issue = put("/api/issues/1-a/state", {"value": "cancelled", "over": "inbox"})
    stale_project = put("/api/projects/1-p/state", {"value": "open", "over": "open"})
    refused_main = sf.main(path)
    over_the_stored = [put("/api/issues/1-a/state", {"value": "cancelled", "over": "todo"}), put("/api/projects/1-p/state", {"value": "open", "over": "closed"})]
    without = put("/api/issues/1-a/state", {"value": "inbox"})
    written = sf.head(path)
    the_same = put("/api/issues/1-a/state", {"value": "inbox", "over": "complete"})
    malformed = [put("/api/issues/1-a/state", {"value": "todo", "over": None})]

    assert stale_issue == (409, {"error": "issue 1-a has another state since it was read", "value": "todo"})
    assert stale_project == (409, {"error": "project 1-p has another state since it was read", "value": "closed"})
    assert refused_main == moved
    assert [status for status, _ in over_the_stored] == [200, 200]
    assert without == (200, {"version": g.version_of(path, written), "value": "inbox"})
    assert the_same == (200, {"version": g.version_of(path, written), "value": "inbox"})
    assert sf.main(path) == written
    assert [status for status, _ in malformed] == [400]


def test_a_change_of_state_over_a_state_compares_again_when_another_writer_moved_main_first(isolated, monkeypatch):
    sf.seed(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A")})
    path = sf.state_path(isolated)
    update_ref = coduck_git.update_ref
    rivals = []

    def a_rival_first(*args, **kwargs):
        if not rivals:
            rivals.append(sf.hand_commit(path, {"issues/1-a.md": sf.issue("A", state="paused")}))
        return update_ref(*args, **kwargs)

    monkeypatch.setattr(coduck_git, "update_ref", a_rival_first)

    with pytest.raises(issues.Stale) as stale:
        issues.set_value(common.Writer("Eva", common.REVIEWER), "issue", "1-a", "state", "todo", over="inbox")

    assert (str(stale.value), stale.value.value) == ("issue 1-a has another state since it was read", "paused")
    assert sf.main(path) == rivals[0]


def test_the_list_routes_read_no_query_so_a_state_in_the_address_is_the_pages_alone(server, isolated):
    sf.seed(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B", state="complete"), "projects/1-p.md": sf.project("P"), "projects/2-q.md": sf.project("Q", state="closed")})

    plain = {folder: server.get(f"/api/{folder}").expect_ok().json for folder in sf.KINDS}
    asked = {folder: server.get(f"/api/{folder}?state=all&state=no-such-state&label=x").expect_ok().json for folder in sf.KINDS}

    assert asked == plain
    assert [row["name"] for row in plain["issues"]["issues"]] == ["1-a", "2-b"]


VIEWS_SCHEMA = ROOT / "src" / "coduck" / "stored" / "pins" / "2" / "pins.schema.json"
STARS_SCHEMA = ROOT / "src" / "coduck" / "stored" / "pins" / "3" / "pins.schema.json"


def test_views_are_pinned_renamed_and_unpinned_beside_the_projects_in_formats_1_and_2(server, isolated):
    sf.seed(isolated, PRODUCTS | {"projects/1-p.md": sf.project("P")})
    first, second = Draft202012Validator(json.loads(SCHEMA.read_text())), Draft202012Validator(json.loads(VIEWS_SCHEMA.read_text()))
    store = sf.state_path(isolated)
    server.put("/api/pins/1-p", {}).expect_ok()
    in_format_1 = pinsf.data(store)

    pinned = server.post("/api/pins/views", {"name": "  Closed page issues  ", "page": "issues", "query": "state=closed&label=page"}).expect_ok().json
    written = pinsf.data(store)
    in_format_2 = json.loads(written or b"null")
    same_name = server.put("/api/pins/views/Closed%20page%20issues", {"name": "Closed page issues"}).expect_ok().json
    untouched = pinsf.data(store)
    renamed = bare(server.put("/api/pins/views/Closed%20page%20issues", {"name": "Page / closed"}).expect_ok().json)
    projects = server.get("/api/pins").expect_ok().json
    unpinned = bare(server.delete("/api/pins/views/Page%20%2F%20closed").expect_ok().json)

    assert bare(pinned) == {"views": [{"name": "Closed page issues", "page": "issues", "query": "state=closed&label=page"}]}
    assert in_format_2 == {"format": 2, "projects": ["1-p"], "views": [{"name": "Closed page issues", "page": "issues", "query": "state=closed&label=page"}]}
    assert list(second.iter_errors(in_format_2)) == []
    assert (same_name, untouched) == (pinned, written)
    assert renamed == {"views": [{"name": "Page / closed", "page": "issues", "query": "state=closed&label=page"}]}
    assert projects == {"pins": ["1-p"]}
    assert unpinned == {"views": []}
    assert pinsf.data(store) == in_format_1
    assert list(first.iter_errors(json.loads(in_format_1 or b"null"))) == []


def test_the_routes_of_views_refuse_what_they_do_not_take(server, isolated):
    name_rule = "a view's name is one line of 1 to 80 characters, neither . nor .."
    query_rule = "a view's query is what follows the ? of the address of its page, one line of at most 2000 characters without #"
    server.post("/api/pins/views", {"name": "Open", "page": "issues", "query": "state=open"}).expect_ok()
    before = pinsf.tip(sf.state_path(isolated))

    answers = [
        server.post("/api/pins/views", {"page": "issues", "name": " ", "query": "q=a"}),
        server.post("/api/pins/views", {"page": "issues", "name": "x" * 81, "query": "q=a"}),
        server.post("/api/pins/views", {"page": "issues", "name": "two\nlines", "query": "q=a"}),
        server.post("/api/pins/views", {"page": "issues", "name": 1, "query": "q=a"}),
        server.post("/api/pins/views", {"page": "issues", "name": "Hashed", "query": "q=a#top"}),
        server.post("/api/pins/views", {"page": "issues", "name": "Long", "query": "q=" + "a" * 1999}),
        server.post("/api/pins/views", {"page": "issues", "name": "Plain", "query": None}),
        server.post("/api/pins/views", {"page": "issues", "name": "Plain"}),
        server.put("/api/pins/views/Open", {"name": "Shut", "query": "q=a"}),
        server.put("/api/pins/views/Open", {"name": ""}),
        server.post("/api/pins/views", {"page": "issues", "name": "Open", "query": "q=a"}),
        server.post("/api/pins/views", {"page": "issues", "name": "Again", "query": "state=open"}),
        server.put("/api/pins/views/Shut", {"name": "Closed"}),
        server.delete("/api/pins/views/Shut"),
        server.post("/api/pins/views", {"page": "issues", "name": " .. ", "query": "q=dots"}),
        server.put("/api/pins/views/Open", {"name": "."}),
        server.post("/api/pins/views", {"page": "inbox", "name": "Inbox", "query": "q=a"}),
        server.post("/api/pins/views", {"page": None, "name": "Inbox", "query": "q=a"}),
    ]

    assert [(a.status, a.json["error"]) for a in answers] == [
        (400, name_rule),
        (400, name_rule),
        (400, name_rule),
        (400, name_rule),
        (400, query_rule),
        (400, query_rule),
        (400, query_rule),
        (400, "a pin of a view takes its name, its page and its query"),
        (400, "a rename of a view takes its new name"),
        (400, name_rule),
        (409, "a view named Open is pinned already"),
        (409, "this view is pinned already, as Open"),
        (404, "no view named Shut is pinned"),
        (404, "no view named Shut is pinned"),
        (400, name_rule),
        (400, name_rule),
        (400, "a view's page is issues or reviews"),
        (400, "a view's page is issues or reviews"),
    ]
    assert pinsf.tip(sf.state_path(isolated)) == before
    on_the_other_page = server.post("/api/pins/views", {"page": "reviews", "name": "Open reviews", "query": "state=open"}).expect_ok().json["views"]
    every = server.post("/api/pins/views", {"page": "issues", "name": "Every issue", "query": ""}).expect_ok().json["views"]
    assert on_the_other_page == [{"name": "Open", "page": "issues", "query": "state=open"}, {"name": "Open reviews", "page": "reviews", "query": "state=open"}]
    assert every[-1] == {"name": "Every issue", "page": "issues", "query": ""}
    assert server.post("/api/pins/views", {"page": "reviews", "name": "Open", "query": "q=other"}).json == {"error": "a view named Open is pinned already"}


def test_a_view_named_with_dots_by_hand_is_read_and_shown(server, isolated):
    sf.seed(isolated, PRODUCTS, remote=False)
    written = json.dumps({"format": 2, "projects": [], "views": [{"name": "..", "page": "issues", "query": "state=closed"}]}).encode()
    pinsf.written_in(isolated, written)

    shown = server.get("/api/pins/views")

    assert (shown.status, shown.json) == (200, {"views": [{"name": "..", "page": "issues", "query": "state=closed"}]})
    assert pinsf.data(sf.state_path(isolated)) == written


def test_the_server_starts_without_asking_the_resolver_for_its_name(monkeypatch):
    """The server listens on 127.0.0.1 and asks no resolver who that is: a reverse lookup can wait on a slow resolver,
    as on the macOS runners of GitHub, for longer than a start may take."""

    def asked(*args: object) -> str:
        raise AssertionError("the server asked the resolver for its name")

    monkeypatch.setattr(socket, "getfqdn", asked)
    httpd = Listener(("127.0.0.1", 0), Handler)
    try:
        assert (httpd.server_name, httpd.server_port) == ("127.0.0.1", httpd.socket.getsockname()[1])
        assert httpd.server_port > 0
    finally:
        httpd.server_close()


def test_the_server_answers_every_one_of_many_connections_made_at_once(server):
    """A browser opens many connections to a page at once; where the system refuses a connection beyond the server's
    listen queue, some of them would fail."""
    count = 100
    start = threading.Barrier(count)
    outcomes: list[str] = []

    def ask() -> None:
        try:
            start.wait(timeout=30)
            conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=20)
            conn.request("GET", "/api/version")
            outcomes.append(str(conn.getresponse().status))
            conn.close()
        except (OSError, http.client.HTTPException, threading.BrokenBarrierError) as error:
            outcomes.append(type(error).__name__)

    threads = [threading.Thread(target=ask) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert sorted(set(outcomes)) == ["200"]
    assert len(outcomes) == count
