"""Rules 24, 91, 93 and 94 on the tables of `tests/statecases.py`: what a header reads as, names, ids and words,
titles, the bytes the header writer and the title and text writers give, the short forms of the command line, boards,
blocking, and the problems, read from a main built without git."""

import pytest

import statecases as cases
import statefixtures as sf
from coduck import common, tasks

F = cases.F
PRODUCT = {"products/1-a.md": ""}
FOLDERS = {"issue": "issues", "project": "projects", "product": "products"}
THING = {"issue": sf.issue("X", product="1-a", state="todo"), "project": sf.project("X", product="1-a"), "product": ""}
NO_STATE = f"{F}\nproduct: 1-a\nchildren:\n  - 2-b\n{F}\n# Issue without state\n"


def issues():
    return sf.coduck_module("issues")


def as_read(header: tasks.Header) -> dict:
    fields = [{"key": f.key, "line": f.line} | ({"value": f.value} if f.items is None else {"items": list(f.items)}) for f in header.fields]
    return {"present": header.present, "unclosed": header.unclosed, "crlf": header.crlf, "ok": header.ok, "fields": fields, "problems": [list(p) for p in header.problems]}


def draw(rows: list[dict]) -> str:
    """A board as the table of boards writes it: each row's name and marks, then its own rows in parentheses."""
    marks = ("loop", "repeat", "missing", "unreadable")
    return ", ".join(row["name"] + "".join(f" {mark}" for mark in marks if row[mark]) + (f"({draw(row['children'])})" if row["children"] else "") for row in rows)


@pytest.mark.parametrize(("text", "expected"), [pytest.param(text, expected, id=name) for name, text, expected in cases.HEADERS])
def test_header_cases(text, expected):
    assert as_read(tasks.parse_header(text)) == expected


@pytest.mark.parametrize(("title", "words"), cases.WORDS, ids=[f"words-{n}" for n in range(len(cases.WORDS))])
def test_words_from_a_title(title, words):
    module = issues()

    assert module.words(title) == words
    assert module.name_for("7", title) == (f"7-{words}" if words else "7")


def test_names_and_ids():
    module = issues()

    assert [name for name in cases.VALID_NAMES if module.id_of(name) is None] == []
    assert {name: module.id_of(name) for name in cases.INVALID_NAMES} == dict.fromkeys(cases.INVALID_NAMES)
    assert {name: module.id_of(name) for name, _ in cases.IDS} == dict(cases.IDS)


@pytest.mark.parametrize(("names", "expected"), cases.NEXT_IDS, ids=[f"next-{n}" for n in range(len(cases.NEXT_IDS))])
def test_next_id(names, expected):
    assert issues().next_id(names) == expected


@pytest.mark.parametrize(("text", "title"), [pytest.param(text, title, id=name) for name, text, title in cases.TITLES])
def test_title_of_a_file(text, title):
    found = sf.catalog(PRODUCT | {"issues/5-x.md": text}).things["issue"]["5-x"]

    assert found.title == (title or "5-x")


@pytest.mark.parametrize(("text", "title", "expected"), [pytest.param(text, title, expected, id=name) for name, text, title, expected in cases.TITLE_WRITES])
def test_writing_a_title(text, title, expected):
    assert issues().with_title(text, title) == expected


@pytest.mark.parametrize(("title", "heading"), cases.HEADINGS)
def test_a_heading_keeps_every_hash_of_its_title(title, heading):
    assert issues().heading(title) == heading


@pytest.mark.parametrize("title", [title for title, _ in cases.WORDS] + [title for title, _ in cases.HEADINGS], ids=[f"title-{n}" for n in range(len(cases.WORDS) + len(cases.HEADINGS))])
def test_a_written_title_reads_back(title):
    written = issues().with_title(cases.ISSUE_HEADER + "# Old\n\nText.\n", title)

    assert sf.catalog(PRODUCT | {"issues/5-x.md": written}).things["issue"]["5-x"].title == title


@pytest.mark.parametrize(("text", "key", "value", "expected"), [pytest.param(text, key, value, expected, id=name) for name, text, key, value, expected in cases.FIELD_WRITES])
def test_writing_a_field(text, key, value, expected):
    assert sf.coduck_module("tasks").with_field(text, key, value) == expected


@pytest.mark.parametrize(
    ("key", "value"),
    [("owner", value) for value in cases.SCALARS_READ_BACK] + [("labels", [value]) for value in cases.ITEMS_READ_BACK],
    ids=[f"value-{n}" for n in range(len(cases.SCALARS_READ_BACK))] + [f"item-{n}" for n in range(len(cases.ITEMS_READ_BACK))],
)
def test_values_that_need_quotes_read_back_as_written(key, value):
    header = tasks.parse_header(sf.coduck_module("tasks").with_field(cases.BASE, key, value))

    assert header.ok
    assert {field.key: field.value if field.items is None else list(field.items) for field in header.fields} == {"product": "1-a", "state": "inbox", key: value}


@pytest.mark.parametrize(("text", "new", "expected"), [pytest.param(text, new, expected, id=name) for name, text, new, expected in cases.TEXT_WRITES])
def test_writing_the_text(text, new, expected):
    assert issues().with_text(text, new) == expected


def test_writing_the_text_of_a_file_without_a_title_replaces_its_body():
    written = issues().with_text(cases.TEXT_HEADER + "Old body.\n\nMore of it.\n", "New text.\n")

    assert written.startswith(cases.TEXT_HEADER)
    assert written.removeprefix(cases.TEXT_HEADER).strip("\n") == "New text."


@pytest.mark.parametrize(("kind", "names", "given", "expected"), [pytest.param(*case[1:], id=case[0]) for case in cases.LOOKUPS if not isinstance(case[4], cases.Refused)])
def test_lookups(kind, names, given, expected):
    found = sf.catalog(PRODUCT | {f"{FOLDERS[kind]}/{name}.md": THING[kind] for name in names})

    assert issues().lookup(found, kind, given) == expected


@pytest.mark.parametrize(("kind", "names", "given", "expected"), [pytest.param(*case[1:], id=case[0]) for case in cases.LOOKUPS if isinstance(case[4], cases.Refused)])
def test_lookups_that_are_refused(kind, names, given, expected):
    found = sf.catalog(PRODUCT | {f"{FOLDERS[kind]}/{name}.md": THING[kind] for name in names})

    with pytest.raises(common.Refused) as refused:
        issues().lookup(found, kind, given)

    assert (str(refused.value), isinstance(refused.value, common.NotFound)) == (expected.message, expected.not_found)


@pytest.mark.parametrize(("issues_of", "board", "drawn"), [pytest.param(*case[1:], id=case[0]) for case in cases.BOARDS])
def test_boards(issues_of, board, drawn):
    files = {f"issues/{name}.md": sf.issue(name, product="1-a", state=state, children=children) for name, (state, children) in issues_of.items()}
    found = sf.catalog(PRODUCT | files | {"projects/1-p.md": sf.project("P", product="1-a", issues=board)})

    assert draw(issues().project_view(found, "1-p")["board"]) == drawn


def test_a_board_shows_an_issue_that_cannot_be_read_without_its_children():
    files = {"issues/i1-no-state.md": NO_STATE, "issues/2-b.md": THING["issue"], "projects/1-p.md": sf.project("P", product="1-a", issues=["i1-no-state"])}

    (row,) = issues().project_view(sf.catalog(PRODUCT | files), "1-p")["board"]

    assert (row["name"], row["title"], row["state"], row["unreadable"], row["children"]) == ("i1-no-state", "Issue without state", None, True, [])


def test_a_project_that_cannot_be_read_has_no_board():
    files = {"issues/1-a.md": THING["issue"], "projects/p1-no-state.md": f"{F}\nproduct: 1-a\nissues:\n  - 1-a\n{F}\n# Project without state\n"}

    view = issues().project_view(sf.catalog(PRODUCT | files), "p1-no-state")

    assert view["board"] is None


@pytest.mark.parametrize(("issues_of", "name", "blocked"), [pytest.param(*case[1:], id=case[0]) for case in cases.BLOCKING])
def test_blocking(issues_of, name, blocked):
    files = {f"issues/{n}.md": NO_STATE if spec is None else sf.issue(n, product="1-a", state=spec[0], blocked_by=spec[1]) for n, spec in issues_of.items()}

    assert issues().issue_row(sf.catalog(PRODUCT | files), name)["blocked"] is blocked


def test_the_broken_set_has_exactly_its_problems():
    found = sf.catalog(cases.BROKEN, format=None)
    problems = sorted(found.problems, key=lambda p: (p.path, -1 if p.line is None else p.line))

    assert [sf.problem_line(p) for p in problems] == cases.BROKEN_PROBLEMS
    assert [(p.kind, p.name) for p in problems] == cases.BROKEN_OWNERS
    assert [p.group for p in problems] == cases.BROKEN_GROUPS
    assert {kind: {name: thing.usable for name, thing in things.items()} for kind, things in found.things.items()} == {
        kind: dict.fromkeys(cases.BROKEN_USABLE[kind], True) | dict.fromkeys(cases.BROKEN_UNUSABLE[kind], False) for kind in FOLDERS
    }


@pytest.mark.parametrize(("files", "expected", "groups"), [pytest.param(files, expected, groups, id=name) for name, files, expected, groups in cases.PROBLEMS])
def test_each_problem_has_its_words_and_its_group(files, expected, groups):
    found = sf.catalog(PRODUCT | files)

    assert sorted((sf.problem_line(p), p.group) for p in found.problems) == list(zip(expected, groups, strict=True))


def test_every_group_is_that_of_some_problem_and_no_problem_is_of_another():
    assert issues().PROBLEM_GROUPS == tuple(cases.GROUPS)
    # The problems of review refs are no case of the files' table: test_review_names makes them from refs.
    assert sorted({group for *_, groups in cases.PROBLEMS for group in groups}) == sorted(group for group in cases.GROUPS if group != "review")
