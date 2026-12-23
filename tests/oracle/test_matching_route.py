"""Rule 972: `GET /api/matching/issues?q=TEXT`, the route by which the page asks which issues a filter keeps. It
answers the names of those issues, in the order of names, with the commit of main they were read at; a filter that
the parse or the table of an issue refuses is refused with 400, the words of the refusal and the place of the
mistake; an empty filter keeps every issue that can be read; the route takes one `q` and nothing else; while the
state repository cannot be read it refuses with 409, as every read is refused then; and it reads what the server
holds for the commit of main, so that an answer costs the walk over the issues and no read of git beyond what a
read of the state repository as a whole costs, a refusal none at all."""

from pathlib import Path
from urllib.parse import quote

import filtercases as fc
import gitfixtures as g
import gitstarts as gs
import statefixtures as sf

ROOT = Path(__file__).resolve().parents[2]
ROUTE = "/api/matching/issues"
ONE_Q = "the issues that a filter keeps are asked for with one q, the filter, and nothing else"
PARSE_REFUSED = [case for case in fc.CASES if "error" in case]
AFTER_THE_COLON = "is followed by a blank: a condition goes on right after its colon, and a word with a colon stands in quotes"
NO_STATE = "430-no-state"
FOLD, PLAN = fc.named(410, 411)


def asked(server, text: str):
    """The answer of the route to the filter of the text."""
    return server.get(f"{ROUTE}?q={quote(text, safe='')}")


def test_the_route_names_the_issues_that_each_case_keeps(server, isolated):
    """Rules 969 and 972: over the state repository of the world, the route answers the text of every case that
    keeps issues with the names that the case holds, in the order of names, and with the commit of main."""
    main = fc.seed(isolated)
    version = sf.main(sf.state_path(isolated))

    answers = {case["name"]: asked(server, case["text"]) for case in fc.KEPT}

    assert {name: (answer.status, answer.json) for name, answer in answers.items() if answer.status != 200} == {}
    assert {name: answer.json for name, answer in answers.items() if set(answer.json) != {"version", "names"} or answer.json["version"] != version} == {}
    assert {case["name"]: answers[case["name"]].json["names"] for case in fc.KEPT if answers[case["name"]].json["names"] != case["issues"]} == {}
    assert main is not None and len(fc.KEPT) > 200


def test_the_route_refuses_a_filter_with_the_words_and_the_place_of_the_mistake(server, isolated):
    """Rules 962 and 972: a text that the parse refuses and one that the table of an issue refuses are answered
    with 400, the words of the refusal as `error` and the place of the mistake as `place`, counted from 1, and
    nothing else, for every such case of the file. A word, a colon and a blank are refused with the place of the
    colon, which the page marks, whatever stands before it."""
    fc.seed(isolated)
    refused = [(case["name"], case["text"], case["error"]) for case in PARSE_REFUSED] + [(case["name"], case["text"], case["refused"]) for case in fc.REFUSED]
    at_the_colon = {"Fix: the bar": 4, "fix: the bar": 4, "label: core": 6, "  label: core": 8, "no: label": 3}

    answers = {name: (asked(server, text), told) for name, text, told in refused}
    colons = {text: asked(server, text) for text in at_the_colon}

    assert {name: (answer.status, answer.json) for name, (answer, told) in answers.items() if (answer.status, answer.json) != (400, {"error": told["words"], "place": told["place"]})} == {}
    assert (len(PARSE_REFUSED), len(fc.REFUSED)) == (90, 15)
    assert asked(server, "label:").json == {"error": 'a value is missing at 7, after "label:"', "place": 7}
    assert asked(server, "label:core OR").json == {"error": "OR at 12 has no term after it", "place": 12}
    assert {text: (answer.status, answer.json) for text, answer in colons.items()} == {text: (400, {"error": f"the colon at {place} {AFTER_THE_COLON}", "place": place}) for text, place in at_the_colon.items()}
    assert asked(server, 'Say "hello').json == {"error": 'the quote at 5 is never closed; a quote meant as a character stands inside quotes as \\"', "place": 5}


def test_a_refusal_counts_its_place_in_the_text_as_it_was_sent(server, isolated):
    """Rule 972: the place of a refusal counts in the text of `q` as it stands, the blanks before the filter among
    it, so that the page can mark it in what was typed."""
    fc.seed(isolated)

    led = asked(server, "  label:")
    line = asked(server, "label:core\nno:twin")

    assert (led.status, led.json) == (400, {"error": 'a value is missing at 9, after "label:"', "place": 9})
    assert (line.status, line.json["place"]) == (400, 11)


def test_an_empty_filter_keeps_every_issue_that_can_be_read(server, isolated):
    """Rules 958, 967 and 972: an empty `q`, and one of blanks alone, is the empty filter, which keeps every issue
    that CoDuck can read and none that it cannot."""
    fc.seed(isolated)
    path = sf.state_path(isolated)
    sf.hand_commit(path, {f"issues/{NO_STATE}.md": sf.issue("An issue without its state", product="1-lantern", state=None)}, when=fc.seconds("2026-12-21T00:00:00+00:00"))

    empty, blank, every = asked(server, ""), asked(server, "  \t"), asked(server, "is:open OR is:closed")

    assert [(answer.status, answer.json) for answer in (empty, blank, every)] == [(200, {"version": sf.main(path), "names": fc.NAMES})] * 3


def test_the_route_takes_one_q_and_nothing_else(server, isolated):
    """Rule 972: the route is a read of issues alone that takes its filter as `q`, once, and no other parameter;
    anything else is refused with 400 and words that say so, and there is no such route of another kind and no
    write there."""
    fc.seed(isolated)
    queries = ["", "?", "?q=fold&q=list", "?q=fold&state=open", "?Q=fold", "?text=fold"]

    refused = {query: server.get(f"{ROUTE}{query}") for query in queries}
    others = [server.get("/api/matching/projects?q=fold"), server.get("/api/matching?q=fold"), server.get(f"{ROUTE}/410?q=fold"), server.post(f"{ROUTE}?q=fold", {})]

    assert {query: (answer.status, answer.json) for query, answer in refused.items()} == dict.fromkeys(queries, (400, {"error": ONE_Q}))
    assert [answer.status for answer in others] == [404, 404, 404, 404]


def test_a_request_whose_line_is_too_long_never_reaches_the_route(server, isolated):
    """Rule 972: the server reads a request line of at most 65536 bytes. A longer one it answers with 414 and no
    JSON before any route sees it, whatever the text; a text that it can read and that is longer than a filter
    may be is the language's to refuse, at the place of the first character too many."""
    fc.seed(isolated)

    read, unread = asked(server, "x" * 65000), asked(server, "x" * 66000)

    assert (read.status, read.json) == (400, {"error": "the character at 1001 is one too many: a filter has at most 1000", "place": 1001})
    assert (unread.status, unread.headers["Content-Type"].split(";")[0], unread.body.startswith(b"{")) == (414, "text/html", False)


def test_a_state_repository_that_cannot_be_read_refuses_a_filter_as_it_refuses_every_read(server, isolated):
    """Rules 90 and 972: while the state repository cannot be read, as with a folder at its path that is no git
    repository, the route answers a filter that the language takes, the empty one among them, with 409 and the
    words of that refusal, which are those of the listing of the issues and of the watch then: a failure of the
    state and of no text, which passes once the state can be read. A filter that the language refuses is refused
    with 400 as ever, since it is refused before anything is read."""
    path = sf.state_path(isolated)
    path.mkdir(parents=True)
    cannot = (409, {"error": f"{path} is no git repository, so CoDuck keeps no state there: move it away, and the next change makes the state repository"})

    kept, empty, refused = asked(server, "label:core"), asked(server, ""), asked(server, "label:")
    others = [server.get("/api/issues"), server.get("/api/state/watch")]
    path.rmdir()
    after = asked(server, "label:core")

    assert [(answer.status, answer.json) for answer in (kept, empty, *others)] == [cannot] * 4
    assert (refused.status, refused.json) == (400, {"error": 'a value is missing at 7, after "label:"', "place": 7})
    assert (after.status, after.json) == (200, {"version": None, "names": []})


def test_the_answer_follows_main_and_the_comments(server, coduck, isolated, note, tmp_path):
    """Rules 967 and 972: the names are those of the commit that main points at when the route is asked, and for
    `updated:` of the comments as they stand then: a change of a file by anyone and a comment by anyone are in the
    next answer, with nothing kept from the one before."""
    fc.seed(isolated)
    path = sf.state_path(isolated)
    first = sf.main(path)
    before = (asked(server, "label:fresh").json, asked(server, "updated:2026-12-24").json)

    sf.hand_commit(path, {f"issues/{PLAN}.md": fc.issue_file(fc.ISSUES[PLAN] | {"labels": ["fresh"]})}, when=fc.seconds("2026-12-22T12:00:00+00:00"))
    changed = asked(server, "label:fresh").json
    coduck.ok(tmp_path, "issue", "comment", FOLD, note("Does the group stay folded after a reload?"), env=g.dated(fc.seconds("2026-12-24T10:00:00+00:00")))
    commented = asked(server, "updated:2026-12-24").json

    assert before == ({"version": first, "names": []}, {"version": first, "names": []})
    assert (changed, sf.main(path) != first) == ({"version": sf.main(path), "names": [PLAN]}, True)
    assert commented == {"version": sf.main(path), "names": [FOLD]}


def test_an_answer_reads_no_more_of_git_than_a_read_of_the_state_repository(isolated, tmp_path, start_server):
    """Rule 972: the route answers from the catalog that the server holds for the commit of main, so a filter
    starts no git that a read of the state repository as a whole does not start, whichever attribute it names, the
    boards and the parents among them; the first that names `updated:` starts two more, one that reads the newest
    commits of the comments refs that the server has not read before and one log of the attaches, which the
    catalog keeps, and the next none; and a filter that is refused starts none at all, since it is refused before
    anything is read."""
    fc.seed(isolated)
    starts = gs.Starts(tmp_path)
    server = start_server(starts.env, gs.quiet_server())
    server.new_comment("issues", FOLD, "Does the group stay folded after a reload?")
    server.get("/api/state").expect_ok()
    whole = starts.during(server, lambda: server.get("/api/state").expect_ok())

    plain = starts.during(server, lambda: asked(server, "label:core no:twin fold").expect_ok())
    derived = starts.during(server, lambda: asked(server, "project:3 OR parent:412 OR blocks:415 OR is:blocked").expect_ok())
    first = starts.during(server, lambda: asked(server, "updated:>=2026-12-01").expect_ok())
    again = starts.during(server, lambda: asked(server, "updated:>=2026-12-01 -updated:2026-12-05").expect_ok())
    refused = starts.during(server, lambda: asked(server, "label:"))
    unknown = starts.during(server, lambda: asked(server, "lable:bug"))

    assert gs.beyond(plain, whole) == [], starts.report("a filter of a label, of no twin and of a word", gs.beyond(plain, whole))
    assert gs.beyond(derived, whole) == [], starts.report("a filter of a project, a parent and a blocker", gs.beyond(derived, whole))
    assert gs.counted(gs.beyond(first, whole)) == {"rev-list": 1, "log": 1}, starts.report("the first filter that names updated", gs.beyond(first, whole))
    assert gs.beyond(again, whole) == [], starts.report("a second filter that names updated", gs.beyond(again, whole))
    assert (refused, unknown) == ([], []), starts.report("a filter that is refused", [*refused, *unknown])
    assert len(whole) <= 2, starts.report("a read of the state repository as a whole", whole)


def test_the_documents_say_what_the_route_answers():
    """Rule 972: the reference lists the route among the routes of the state repository, with what it answers,
    what it refuses, that an empty text keeps every issue and what a state repository that cannot be read
    answers, and the page of the language says, in its part on the errors, that the server answers a refusal
    with its words and its place."""
    reference = " ".join((ROOT / "docs" / "reference.md").read_text(encoding="utf-8").split())
    errors = " ".join((ROOT / "docs" / "filters.md").read_text(encoding="utf-8").split("\n## Errors\n")[1].split("\n## ")[0].split())

    assert '- `GET /api/matching/issues?q=TEXT` answers `{"version", "names"}`' in reference
    assert "answers 400 with `error`, the words of the refusal, and `place`, the place of the mistake" in reference
    assert "An empty TEXT, or one of blanks alone, keeps every issue that can be read" in reference
    assert "A state repository that CoDuck cannot read answers 409 to a filter that the language takes, as to every read, and 400 as ever to one that it refuses" in reference
    assert "`GET /api/matching/issues?q=TEXT`" in errors and "answers 400 with `error`, the words, and `place`, the place" in errors
