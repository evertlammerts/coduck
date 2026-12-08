"""Rules 91 to 95 for issues: reporting and writing them, their state, product, labels, children, what blocks them and
their pull requests, showing and listing them, and the short forms that name them on the command line. Rule 121: the
reviews an issue names."""

import json

import pytest

import gitfixtures as g
import reviewcases as rc
import statecases as cases
import statefixtures as sf
from coduck import tasks

F = cases.F
REPORT = "# A diff of 1e5 lines (or more) hangs the page\n\nA review whose diff holds 100000 lines leaves the page blank.\n"
REPORTED = f"{F}\nproduct: 1-coduck\nstate: inbox\nlabels:\n  - defect\n{F}\n" + REPORT
NO_STATE = f"{F}\nproduct: 1-coduck\n{F}\n# Issue without state\n\nThis issue is missing the required state field.\n"
UNREADABLE = "issue i1-no-state cannot be changed while its header cannot be read: issues/i1-no-state.md:1: the header has no state"
NO_PRODUCT = "a new issue needs a product, and no project or issue it is made a part of has one; name the product with -p, or make the issue a part of one that has one"
ORDERED_ONLY = "-b places an item among children, issues or reviews, whose order a board shows"
X = {"issues/19-x.md": sf.issue("Wait never returns", text="The text.")}
SHOWN_FILE = (
    f"{F}\nproduct: 1-coduck\nstate: todo\nlabels:\n  - defect\n  - crash\nchildren:\n  - 13-a\n  - 99-gone\nblocked-by:\n  - 15-z\n  - 98-nothing\n"
    f"pull-requests:\n  - example/coduck#1\nreviews:\n  - 4-add-the-state-repository\nowner: someone\n{F}\n# Wait never returns\n\nThe text.\n\nMore text.\n"
)
AROUND_THE_SHOWN = {
    "projects/3-p.md": sf.project("The project", issues=["19-x"]),
    "issues/12-parent.md": sf.issue("Parent", state="todo", children=["19-x"]),
    "issues/13-a.md": sf.issue("A child", state="todo", children=["14-b"]),
    "issues/14-b.md": sf.issue("A grandchild"),
    "issues/15-z.md": sf.issue("Blocker", state="in progress"),
    "issues/20-w.md": sf.issue("Blocked one", state="todo", blocked_by=["19-x"]),
    "issues/19-x.md": sf.issue("Wait never returns"),
    "issues/21-orphan.md": sf.issue("Orphan", product="999-gone"),
}


def fields_of(text: str) -> dict:
    return {field.key: field.value if field.items is None else list(field.items) for field in tasks.parse_header(text).fields}


def test_reporting_from_a_file_puts_it_in_the_inbox(coduck, isolated, note, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)

    reported = coduck(tmp_path, "-n", "diff-session", "issues", "new", "-p", "coduck", "-l", "defect", note(REPORT))
    commit = sf.head(path)
    without_a_last_newline = coduck(tmp_path, "issues", "new", "-p", "coduck", note("# Second report\n\nNo newline at its end."))

    assert sf.outcome(reported) == (0, "created issue 1-a-diff-of-1e5-lines-or-more-hangs-the-page, inbox\n", "")
    assert sf.file_at(path, "issues/1-a-diff-of-1e5-lines-or-more-hangs-the-page.md") == REPORTED
    assert sf.changes(path, commit) == {"issues/1-a-diff-of-1e5-lines-or-more-hangs-the-page.md": "A"}
    assert sf.outcome(without_a_last_newline) == (0, "created issue 2-second-report, inbox\n", "")
    assert sf.file_at(path, "issues/2-second-report.md") == f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# Second report\n\nNo newline at its end.\n"
    assert sf.subjects(path)[:2] == ["create issue 2-second-report", "create issue 1-a-diff-of-1e5-lines-or-more-hangs-the-page"]


def test_reporting_from_standard_input(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)
    before = sf.main(path)

    reported = coduck(tmp_path, "-n", "diff-session", "issues", "new", "-p", "coduck", "-l", "defect", "-", input=REPORT)
    no_title = coduck(tmp_path, "issues", "new", "-p", "coduck", "-", input="Words and no heading.\n")

    assert sf.outcome(reported) == (0, "created issue 1-a-diff-of-1e5-lines-or-more-hangs-the-page, inbox\n", "")
    assert sf.file_at(path, "issues/1-a-diff-of-1e5-lines-or-more-hangs-the-page.md") == REPORTED
    assert sf.outcome(no_title) == (1, "", "coduck: standard input has no heading of level one to take the title from; give the title with -t\n")
    assert sf.log(path)[1].sha == before


def test_a_title_given_with_t_heads_the_text(coduck, isolated, note, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)

    with_a_file = coduck(tmp_path, "issues", "new", "-p", "coduck", "-t", "Fix the wait", note("The wait never returns.\n"))
    alone = coduck(tmp_path, "issues", "new", "-p", "coduck", "-t", "Only a title")
    from_input = coduck(tmp_path, "issues", "new", "-p", "coduck", "-t", "From the input", "-", input="Text from the input.\n")
    padded = coduck(tmp_path, "issues", "new", "-p", "coduck", "-t", "  Padded  ")
    written = sf.head(path)
    refused = {title: coduck(tmp_path, "issues", "new", "-p", "coduck", "-t", title) for title in ("", "   ", "two\nlines", "a bell\a")}

    assert [sf.outcome(result) for result in (with_a_file, alone, from_input, padded)] == [
        (0, "created issue 1-fix-the-wait, inbox\n", ""),
        (0, "created issue 2-only-a-title, inbox\n", ""),
        (0, "created issue 3-from-the-input, inbox\n", ""),
        (0, "created issue 4-padded, inbox\n", ""),
    ]
    assert {name: text for name, text in sf.files_at(path).items() if name.startswith("issues/")} == {
        "issues/1-fix-the-wait.md": f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# Fix the wait\n\nThe wait never returns.\n",
        "issues/2-only-a-title.md": f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# Only a title\n",
        "issues/3-from-the-input.md": f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# From the input\n\nText from the input.\n",
        "issues/4-padded.md": f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# Padded\n",
    }
    assert {title: sf.outcome(result) for title, result in refused.items()} == {title: (1, "", f"coduck: a title is one line that holds more than space: {title!r}\n") for title in refused}
    assert sf.main(path) == written


def test_a_file_without_a_title_or_with_a_header_is_refused(coduck, isolated, note, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)
    before = sf.main(path)
    no_title = note("Only words, and no heading.\n")
    level_two = note("## A heading of level two\n")
    with_a_header = note(f"{F}\nstate: todo\n{F}\n# With a header\n")
    nul = tmp_path / "nul.md"
    nul.write_bytes(b"# A title\n\n\0\n")
    latin = tmp_path / "latin.md"
    latin.write_bytes(b"# Caf\xe9\n")

    results = {file: coduck(tmp_path, "issues", "new", "-p", "coduck", file) for file in (no_title, level_two, with_a_header, nul, latin)}
    projects = coduck(tmp_path, "projects", "new", "-p", "coduck", no_title)
    products = coduck(tmp_path, "products", "new", with_a_header)

    assert {file: sf.outcome(result) for file, result in results.items() if file != latin} == {
        no_title: (1, "", f"coduck: {no_title} has no heading of level one to take the title from; give the title with -t\n"),
        level_two: (1, "", f"coduck: {level_two} has no heading of level one to take the title from; give the title with -t\n"),
        with_a_header: (1, "", f"coduck: {with_a_header} opens with a header; give the fields with the options, and the title and text in {with_a_header}\n"),
        nul: (1, "", f"coduck: {nul} holds a NUL byte, and the files of the state repository are text\n"),
    }
    assert (results[latin].status, results[latin].out) == (1, "")
    assert results[latin].err.startswith(f"coduck: {latin} is not UTF-8 text: ")
    assert sf.outcome(projects) == (1, "", f"coduck: {no_title} has no heading of level one to take the title from; give the title with -t\n")
    assert sf.outcome(products) == (1, "", f"coduck: {with_a_header} opens with a header; give the fields with the options, and the title and text in {with_a_header}\n")
    assert sf.main(path) == before


def test_an_issue_made_in_a_project_or_under_an_issue_is_proposed_in_one_commit(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)

    project = coduck(tmp_path, "projects", "new", "-p", "coducks-page", "-t", "Threads follow their lines")
    hold = coduck(tmp_path, "issues", "new", "-i", "1", "-t", "Keep the anchor of each thread")
    after_hold = sf.head(path)
    test = coduck(tmp_path, "issues", "new", "-c", "1", "-t", "A test that rebases the branch mid review")
    after_test = sf.head(path)
    document = coduck(tmp_path, "issues", "new", "-i", "1", "-t", "Document how a thread moves")
    blocked = coduck(tmp_path, "issues", "add", "3", "blocked-by", "1")
    shown = coduck(tmp_path, "projects", "show", "1")
    accepted = coduck(tmp_path, "issues", "set", "1", "state", "todo")
    files = sf.files_at(path)

    assert [sf.outcome(result) for result in (project, hold, test, document, blocked)] == [
        (0, "created project 1-threads-follow-their-lines, open\n", ""),
        (0, "created issue 1-keep-the-anchor-of-each-thread, proposed, in project 1-threads-follow-their-lines\n", ""),
        (0, "created issue 2-a-test-that-rebases-the-branch-mid-review, proposed, a part of issue 1-keep-the-anchor-of-each-thread\n", ""),
        (0, "created issue 3-document-how-a-thread-moves, proposed, in project 1-threads-follow-their-lines\n", ""),
        (0, "blocked-by of issue 3-document-how-a-thread-moves: 1-keep-the-anchor-of-each-thread\n", ""),
    ]
    assert sf.block(shown.out, "board:") == [
        "  1-keep-the-anchor-of-each-thread  proposed  Keep the anchor of each thread",
        "    2-a-test-that-rebases-the-branch-mid-review  proposed  A test that rebases the branch mid review",
        "  3-document-how-a-thread-moves  proposed, blocked  Document how a thread moves",
    ]
    assert sf.outcome(accepted) == (0, "state of issue 1-keep-the-anchor-of-each-thread: todo\n", "")
    assert sf.changes(path, after_hold) == {"issues/1-keep-the-anchor-of-each-thread.md": "A", "projects/1-threads-follow-their-lines.md": "M"}
    assert sf.changes(path, after_test) == {"issues/2-a-test-that-rebases-the-branch-mid-review.md": "A", "issues/1-keep-the-anchor-of-each-thread.md": "M"}
    assert sf.subjects(path)[2:6] == [
        "create issue 3-document-how-a-thread-moves in project 1-threads-follow-their-lines",
        "create issue 2-a-test-that-rebases-the-branch-mid-review as a part of issue 1-keep-the-anchor-of-each-thread",
        "create issue 1-keep-the-anchor-of-each-thread in project 1-threads-follow-their-lines",
        "create project 1-threads-follow-their-lines",
    ]
    assert files["projects/1-threads-follow-their-lines.md"] == (
        f"{F}\nproduct: 2-coducks-page\nstate: open\nissues:\n  - 1-keep-the-anchor-of-each-thread\n  - 3-document-how-a-thread-moves\n{F}\n# Threads follow their lines\n"
    )
    assert files["issues/1-keep-the-anchor-of-each-thread.md"] == (
        f"{F}\nproduct: 2-coducks-page\nstate: todo\nchildren:\n  - 2-a-test-that-rebases-the-branch-mid-review\n{F}\n# Keep the anchor of each thread\n"
    )
    assert files["issues/2-a-test-that-rebases-the-branch-mid-review.md"] == f"{F}\nproduct: 2-coducks-page\nstate: proposed\n{F}\n# A test that rebases the branch mid review\n"


def test_an_issue_made_in_two_projects_and_under_an_issue_is_one_commit(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"projects/1-p.md": sf.project("P"), "projects/2-q.md": sf.project("Q"), "issues/1-a.md": sf.issue("A", state="todo")})
    path = sf.state_path(isolated)

    made = coduck(tmp_path, "issues", "new", "-i", "1", "-i", "2", "-c", "1", "-t", "In two projects")

    assert sf.outcome(made) == (0, "created issue 2-in-two-projects, proposed, in project 1-p, in project 2-q, a part of issue 1-a\n", "")
    assert sf.subjects(path)[0] == "create issue 2-in-two-projects in project 1-p in project 2-q as a part of issue 1-a"
    assert sf.changes(path, sf.MAIN) == {"issues/2-in-two-projects.md": "A", "projects/1-p.md": "M", "projects/2-q.md": "M", "issues/1-a.md": "M"}


def test_the_product_comes_from_the_project_or_parent(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"projects/1-p.md": sf.project("P", product="2-coducks-page"), "issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B", product="999-gone")})
    path = sf.state_path(isolated)

    from_the_project = coduck(tmp_path, "issues", "new", "-i", "1", "-t", "From the project")
    from_the_parent = coduck(tmp_path, "issues", "new", "-c", "1", "-t", "From the parent")
    given = coduck(tmp_path, "issues", "new", "-p", "2", "-c", "1", "-t", "Given")
    written = sf.head(path)
    from_nothing = coduck(tmp_path, "issues", "new", "-t", "From nothing")
    from_a_parent_without_one = coduck(tmp_path, "issues", "new", "-c", "2", "-t", "From a parent without one")
    files = sf.files_at(path)

    assert [result.status for result in (from_the_project, from_the_parent, given)] == [0, 0, 0]
    assert [fields_of(files[f"issues/{name}.md"])["product"] for name in ("3-from-the-project", "4-from-the-parent", "5-given")] == ["2-coducks-page", "1-coduck", "2-coducks-page"]
    assert [sf.outcome(result) for result in (from_nothing, from_a_parent_without_one)] == [(1, "", f"coduck: {NO_PRODUCT}\n")] * 2
    assert sf.main(path) == written


def test_any_state_can_be_given_and_an_unknown_one_is_refused(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"projects/1-p.md": sf.project("P"), "issues/1-a.md": sf.issue("A", state="todo")})
    path = sf.state_path(isolated)

    made = {name: coduck(tmp_path, "issues", "new", *given, "-t", f"Case {n}") for n, (name, given, _) in enumerate(cases.NEW_STATE)}
    written = sf.head(path)
    refused = coduck(tmp_path, "issues", "new", "-p", "1-coduck", "-s", "done", "-t", "Done")
    files = sf.files_at(path)

    assert {name: result.status for name, result in made.items()} == dict.fromkeys(made, 0)
    assert {name: result.out.removesuffix("\n").split(", ")[1] for name, result in made.items()} == {name: state for name, _, state in cases.NEW_STATE}
    assert {name: fields_of(files[f"issues/{n + 2}-case-{n}.md"])["state"] for n, (name, _, _) in enumerate(cases.NEW_STATE)} == {name: state for name, _, state in cases.NEW_STATE}
    assert sf.outcome(refused) == (1, "", f"coduck: {cases.UNKNOWN_ISSUE_STATE}\n")
    assert sf.main(path) == written


def test_a_new_issue_gets_the_next_id_and_words_from_its_title(coduck, isolated, tmp_path):
    names = ("1-a", "2-b", "r5-x", "7", "7-other", "007-leading", "100x", "notes")
    sf.seed(isolated, sf.PRODUCTS | {f"issues/{name}.md": sf.issue(name) for name in names})
    path = sf.state_path(isolated)

    made = [coduck(tmp_path, "issues", "new", "-p", "1", "-t", title) for title in ("Café crème", "!!!", "x" * 61, "CoDuck's page")]

    assert [sf.outcome(result) for result in made] == [
        (0, "created issue 8-cafe-creme, inbox\n", ""),
        (0, "created issue 9, inbox\n", ""),
        (0, "created issue 10, inbox\n", ""),
        (0, "created issue 11-coducks-page, inbox\n", ""),
    ]
    assert sf.file_at(path, "issues/9.md") == f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# !!!\n"
    assert sf.file_at(path, "issues/10.md") == f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# {'x' * 61}\n"


@pytest.mark.parametrize(("names", "expected"), rc.NEXT, ids=[f"next-{n}" for n in range(len(rc.NEXT))])
def test_ids_with_letters_do_not_count_toward_the_next(coduck, isolated, tmp_path, names, expected):
    sf.seed(isolated, sf.PRODUCTS | {f"issues/{name}.md": sf.issue(name) for name in names})
    path = sf.state_path(isolated)

    made = coduck(tmp_path, "issues", "new", "-p", "1", "-t", "Add an unrelated file")

    assert sf.outcome(made) == (0, f"created issue {expected}-add-an-unrelated-file, inbox\n", "")
    assert sorted(file for file in sf.files_at(path) if file.startswith("issues/")) == sorted(f"issues/{name}.md" for name in [*names, f"{expected}-add-an-unrelated-file"])


def test_show_prints_every_field_and_the_text(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | AROUND_THE_SHOWN)
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"issues/19-x.md": SHOWN_FILE}, author="Other Hand")

    shown = coduck(tmp_path, "issues", "show", "19")
    orphan = coduck(tmp_path, "issues", "show", "orphan")

    assert sf.outcome(shown) == (
        0,
        "\n".join(
            [
                "issue 19-x: Wait never returns",
                "product: 1-coduck (CoDuck)",
                "state: todo, blocked",
                "labels: defect, crash",
                "part of: project 3-p (The project), issue 12-parent (Parent)",
                "children:",
                "  13-a  todo  A child",
                "    14-b  inbox  A grandchild",
                "  99-gone  not found",
                "blocked by:",
                "  15-z  in progress  Blocker",
                "  98-nothing  not found",
                "blocks: 20-w",
                "pull requests: example/coduck#1",
                "reviews: 4-add-the-state-repository (not here)",
                "other fields:",
                "  owner: someone",
                f"created by {sf.HAND} at {sf.iso(sf.T0)}",
                f"changed by Other Hand at {sf.iso(sf.T1)}",
                "problems:",
                "  issues/19-x.md:9: children names 99-gone, which is no issue",
                "  issues/19-x.md:12: blocked-by names 98-nothing, which is no issue",
                "",
                "  The text.",
                "",
                "  More text.",
                "",
                f"version: {sf.main(path)}",
                "",
            ]
        ),
        "",
    )
    assert (orphan.status, orphan.out.split("\n")[:3]) == (0, ["issue 21-orphan: Orphan", "product: none, 999-gone names no product", "state: inbox"])


def test_show_j_is_the_servers_view(coduck, server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | AROUND_THE_SHOWN | {"issues/19-x.md": SHOWN_FILE, "issues/i1-no-state.md": NO_STATE})

    shown = {name: coduck(tmp_path, *args) for name, args in [("19-x", ("issues", "show", "-j", "19")), ("i1-no-state", ("issues", "show", "-j", "i1"))]}
    others = {route: coduck(tmp_path, *args) for route, args in [("/api/projects/3-p", ("projects", "show", "-j", "3")), ("/api/products/1-coduck", ("products", "show", "-j", "coduck"))]}

    assert [result.status for result in [*shown.values(), *others.values()]] == [0] * 4
    assert {name: json.loads(result.out) for name, result in shown.items()} == {name: server.get(f"/api/issues/{name}").json for name in shown}
    assert {route: json.loads(result.out) for route, result in others.items()} == {route: server.get(route).json for route in others}


def test_list_filters_and_order(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/1-a.md": sf.issue("First todo", state="todo", labels=["defect"]),
            "issues/2-b.md": sf.issue("In the inbox", product="2-coducks-page", labels=["defect", "crash"]),
            "issues/3-c.md": sf.issue("Done already", state="complete"),
        },
    )
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"issues/4-d.md": sf.issue("Second todo", state="todo", labels=["crash"]), "issues/5-e.md": sf.issue("Under way", state="in progress", blocked_by=["1-a"])}, when=sf.T1)
    sf.hand_commit(path, {"issues/6-f.md": sf.issue("Dropped", product="2-coducks-page", state="cancelled")}, when=sf.T2)
    lists = [
        (),
        ("-p", "coduck"),
        ("-s", "todo", "-s", "inbox"),
        ("-l", "defect"),
        ("-l", "defect", "-l", "crash"),
        ("-p", "coducks-page", "-s", "todo"),
        ("-a", "-s", "complete", "-s", "cancelled"),
        ("-p", "1", "-p", "2"),
    ]
    found = {args: coduck(tmp_path, "issues", "list", *args) for args in lists}
    sf.hand_commit(path, {"issues/i1-bad.md": f"{F}\nproduct: 1-coduck\n{F}\n# Bad one\n"}, when=sf.T2)
    everything = coduck(tmp_path, "issues", "list", "-a")
    b = ("2-b", "inbox", "2-coducks-page", "In the inbox")
    d = ("4-d", "todo", "1-coduck", "Second todo")
    a = ("1-a", "todo", "1-coduck", "First todo")
    e = ("5-e", "in progress, blocked", "1-coduck", "Under way")
    c = ("3-c", "complete", "1-coduck", "Done already")
    f = ("6-f", "cancelled", "2-coducks-page", "Dropped")

    assert {args: sf.outcome(result) for args, result in found.items()} == {
        (): (0, sf.aligned([b, d, a, e]), ""),
        ("-p", "coduck"): (0, sf.aligned([d, a, e]), ""),
        ("-s", "todo", "-s", "inbox"): (0, sf.aligned([b, d, a]), ""),
        ("-l", "defect"): (0, sf.aligned([b, a]), ""),
        ("-l", "defect", "-l", "crash"): (0, sf.aligned([b]), ""),
        ("-p", "coducks-page", "-s", "todo"): (0, "", ""),
        ("-a", "-s", "complete", "-s", "cancelled"): (0, sf.aligned([c, f]), ""),
        ("-p", "1", "-p", "2"): (0, sf.aligned([b, d, a, e]), ""),
    }
    assert sf.outcome(everything) == (0, sf.aligned([b, d, a, e, c, f, ("i1-bad", "unreadable", "no product", "Bad one")]), "")


def test_inbox_lists_the_inbox_across_products(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/447-a-diff-of-1e5-lines-or-more-hangs-the-page.md": sf.issue("A diff of 1e5 lines (or more) hangs the page"),
            "issues/448-already-triaged.md": sf.issue("Already triaged", state="todo"),
            "issues/449-reported-and-planned.md": sf.issue("Reported and planned"),
            "issues/451-flaky-page-test.md": sf.issue("Flaky page test", product="2-coducks-page"),
            "projects/1-p.md": sf.project("P", issues=["449-reported-and-planned"]),
        },
    )

    inbox = coduck(tmp_path, "issues", "inbox")
    of_coduck = coduck(tmp_path, "issues", "inbox", "-p", "coduck")
    triaged = coduck(tmp_path, "issues", "set", "447", "state", "todo")
    moved = coduck(tmp_path, "issues", "set", "451", "product", "1-coduck")
    dropped = coduck(tmp_path, "issues", "set", "451", "state", "cancelled")
    after = coduck(tmp_path, "issues", "inbox")
    diff = ("447-a-diff-of-1e5-lines-or-more-hangs-the-page", "inbox", "1-coduck", "A diff of 1e5 lines (or more) hangs the page")
    planned = ("449-reported-and-planned", "inbox", "1-coduck", "Reported and planned")
    flaky = ("451-flaky-page-test", "inbox", "2-coducks-page", "Flaky page test")

    assert sf.outcome(inbox) == (0, sf.aligned([diff, planned, flaky]), "")
    assert sf.outcome(of_coduck) == (0, sf.aligned([diff, planned]), "")
    assert [sf.outcome(result) for result in (triaged, moved, dropped)] == [
        (0, "state of issue 447-a-diff-of-1e5-lines-or-more-hangs-the-page: todo\n", ""),
        (0, "product of issue 451-flaky-page-test: 1-coduck\n", ""),
        (0, "state of issue 451-flaky-page-test: cancelled\n", ""),
    ]
    assert sf.outcome(after) == (0, sf.aligned([planned]), "")


def test_set_changes_one_line(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("Wait never returns", labels=["defect"], owner="someone", text="The text.")})
    path = sf.state_path(isolated)
    before = sf.file_at(path, "issues/19-x.md")

    state = coduck(tmp_path, "issues", "set", "19", "state", "todo")
    after_state = sf.file_at(path, "issues/19-x.md")
    title = coduck(tmp_path, "issues", "set", "19", "title", "The", "wait", "never", "returns")
    after_title = sf.file_at(path, "issues/19-x.md")
    product = coduck(tmp_path, "issues", "set", "19", "product", "coducks-page")
    after_product = sf.file_at(path, "issues/19-x.md")
    two_words = coduck(tmp_path, "issues", "set", "19", "state", "in", "progress")
    after_two_words = sf.file_at(path, "issues/19-x.md")
    written = sf.head(path)
    refused = [coduck(tmp_path, "issues", "set", "19", *args) for args in (("title", " "), ("product", "99"), ("state", "done"))]
    usage = [coduck(tmp_path, "issues", "set", "19", *args) for args in (("owner", "me"), ("state",), ("labels", "x"))]

    assert [sf.outcome(result) for result in (state, title, product, two_words)] == [
        (0, "state of issue 19-x: todo\n", ""),
        (0, "title of issue 19-x: The wait never returns\n", ""),
        (0, "product of issue 19-x: 2-coducks-page\n", ""),
        (0, "state of issue 19-x: in progress\n", ""),
    ]
    assert after_state == before.replace("state: inbox\n", "state: todo\n")
    assert after_title == after_state.replace("# Wait never returns\n", "# The wait never returns\n")
    assert after_product == after_title.replace("product: 1-coduck\n", "product: 2-coducks-page\n")
    assert after_two_words == after_product.replace("state: todo\n", "state: in progress\n")
    assert sf.subjects(path)[:4] == [
        "set state of issue 19-x to in progress",
        "set product of issue 19-x to 2-coducks-page",
        "set title of issue 19-x",
        "set state of issue 19-x to todo",
    ]
    assert [sf.changes(path, commit.sha) for commit in sf.log(path)[:4]] == [{"issues/19-x.md": "M"}] * 4
    assert [sf.outcome(result) for result in refused] == [
        (1, "", "coduck: a title is one line that holds more than space: ' '\n"),
        (1, "", "coduck: there is no product 99\n"),
        (1, "", f"coduck: {cases.UNKNOWN_ISSUE_STATE}\n"),
    ]
    assert [(result.status, result.out) for result in usage] == [(2, "")] * 3
    assert sf.main(path) == written


def test_setting_what_is_set_writes_nothing(coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("Wait never returns", labels=["defect"], text="The text.")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    results = [
        coduck(tmp_path, "issues", "set", "19", "state", "inbox"),
        coduck(tmp_path, "issues", "set", "19", "title", "Wait", "never", "returns"),
        coduck(tmp_path, "issues", "set", "19", "product", "1-coduck"),
        coduck(tmp_path, "issues", "add", "19", "labels", "defect"),
        coduck(tmp_path, "issues", "text", "19", note("The text.\n")),
    ]
    answers = [server.put("/api/issues/19-x/state", {"value": "inbox"}), server.post("/api/issues/19-x/labels", {"add": ["defect"]})]

    assert [sf.outcome(result) for result in results] == [
        (0, "state of issue 19-x: inbox\n", ""),
        (0, "title of issue 19-x: Wait never returns\n", ""),
        (0, "product of issue 19-x: 1-coduck\n", ""),
        (0, "labels of issue 19-x: defect\n", ""),
        (0, "issue 19-x has a new text\n", ""),
    ]
    assert [(answer.status, answer.json) for answer in answers] == [(200, {"version": before, "value": "inbox"}), (200, {"version": before, "was": ["defect"], "items": ["defect"]})]
    assert sf.main(path) == before


def test_the_text_is_replaced_below_the_title(coduck, isolated, note, tmp_path):
    header = f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n"
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": header + "# Wait never returns\n\nThe old text.\n"})
    path = sf.state_path(isolated)

    replaced = coduck(tmp_path, "issues", "text", "19", note("A new text.\n\nIts second paragraph.\n"))
    after_a_file = sf.file_at(path, "issues/19-x.md")
    from_input = coduck(tmp_path, "issues", "text", "19", "-", input="From the input.\n")
    after_input = sf.file_at(path, "issues/19-x.md")
    emptied = coduck(tmp_path, "issues", "text", "19", note(""))
    after_emptying = sf.file_at(path, "issues/19-x.md")
    written = sf.head(path)
    a_heading = note("# A new title\n\nText.\n")
    refused = coduck(tmp_path, "issues", "text", "19", a_heading)

    assert [sf.outcome(result) for result in (replaced, from_input, emptied)] == [(0, "issue 19-x has a new text\n", "")] * 3
    assert after_a_file == header + "# Wait never returns\n\nA new text.\n\nIts second paragraph.\n"
    assert after_input == header + "# Wait never returns\n\nFrom the input.\n"
    assert after_emptying == header + "# Wait never returns\n"
    assert sf.subjects(path)[:3] == ["set text of issue 19-x"] * 3
    assert sf.outcome(refused) == (1, "", f"coduck: {a_heading} opens with a heading of level one, and the text goes below the title; change the title with set\n")
    assert sf.main(path) == written


def test_labels_are_added_and_removed(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | X)
    path = sf.state_path(isolated)
    before = sf.file_at(path, "issues/19-x.md")

    added = coduck(tmp_path, "issues", "add", "19", "labels", "crash", "defect")
    after_adding = sf.file_at(path, "issues/19-x.md")
    again = coduck(tmp_path, "issues", "add", "19", "labels", "defect", "slow page")
    removed = coduck(tmp_path, "issues", "remove", "19", "labels", "crash")
    emptied = coduck(tmp_path, "issues", "remove", "19", "labels", "defect", "slow page")
    written = sf.head(path)
    blank = coduck(tmp_path, "issues", "add", "19", "labels", " ")
    placed = coduck(tmp_path, "issues", "add", "-b", "crash", "19", "labels", "x")
    subjects = sf.subjects(path)

    assert [sf.outcome(result) for result in (added, again, removed, emptied)] == [
        (0, "labels of issue 19-x: crash, defect\n", ""),
        (0, "labels of issue 19-x: crash, defect, slow page\n", ""),
        (0, "labels of issue 19-x: defect, slow page\n", ""),
        (0, "labels of issue 19-x: none\n", ""),
    ]
    assert after_adding == sf.issue("Wait never returns", labels=["crash", "defect"], text="The text.")
    assert sf.file_at(path, "issues/19-x.md") == before
    assert [subjects[0], subjects[1], subjects[3]] == ["remove defect, slow page from labels of issue 19-x", "remove crash from labels of issue 19-x", "add crash, defect to labels of issue 19-x"]
    assert sf.outcome(blank) == (1, "", "coduck: a label is one line without control characters that holds more than space: ' '\n")
    assert (placed.status, placed.out) == (2, "")
    assert ORDERED_ONLY in placed.err
    assert sf.main(path) == written


def test_children_are_added_placed_moved_and_removed(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | X | {f"issues/{name}.md": sf.issue(name) for name in ("13-a", "14-b", "15-z", "20-w")})
    path = sf.state_path(isolated)

    results = [
        coduck(tmp_path, "issues", "add", "19", "children", "13", "14"),
        coduck(tmp_path, "issues", "add", "-b", "13", "19", "children", "15"),
        coduck(tmp_path, "issues", "move", "19", "children", "15"),
        coduck(tmp_path, "issues", "move", "-b", "13", "19", "children", "14"),
        coduck(tmp_path, "issues", "remove", "19", "children", "13"),
        coduck(tmp_path, "issues", "add", "19", "children", "19"),
    ]
    written = sf.head(path)
    refused = [coduck(tmp_path, "issues", "add", "-b", "20", "19", "children", "13"), coduck(tmp_path, "issues", "add", "19", "children", "99")]

    assert [sf.outcome(result) for result in results] == [
        (0, "children of issue 19-x: 13-a, 14-b\n", ""),
        (0, "children of issue 19-x: 15-z, 13-a, 14-b\n", ""),
        (0, "children of issue 19-x: 13-a, 14-b, 15-z\n", ""),
        (0, "children of issue 19-x: 14-b, 13-a, 15-z\n", ""),
        (0, "children of issue 19-x: 14-b, 15-z\n", ""),
        (0, "children of issue 19-x: 14-b, 15-z, 19-x\n", ""),
    ]
    assert sf.file_at(path, "issues/19-x.md") == sf.issue("Wait never returns", children=["14-b", "15-z", "19-x"], text="The text.")
    assert sf.subjects(path)[:6] == [
        "add 19-x to children of issue 19-x",
        "remove 13-a from children of issue 19-x",
        "move 14-b in children of issue 19-x",
        "move 15-z in children of issue 19-x",
        "add 15-z to children of issue 19-x",
        "add 13-a, 14-b to children of issue 19-x",
    ]
    assert [sf.outcome(result) for result in refused] == [(1, "", "coduck: 20-w is not among the children of issue 19-x\n"), (1, "", "coduck: there is no issue 99\n")]
    assert sf.main(path) == written


def test_blocked_by_and_whether_an_issue_is_blocked(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("Wait never returns", state="todo"), "issues/15-z.md": sf.issue("Blocker", state="in progress")})
    path = sf.state_path(isolated)

    added = coduck(tmp_path, "issues", "add", "19", "blocked-by", "15")
    blocked_list = coduck(tmp_path, "issues", "list")
    blocked_show = coduck(tmp_path, "issues", "show", "19")
    blocker_show = coduck(tmp_path, "issues", "show", "15")
    coduck.ok(tmp_path, "issues", "set", "15", "state", "complete")
    free_list = coduck(tmp_path, "issues", "list", "-a")
    free_show = coduck(tmp_path, "issues", "show", "19")

    assert sf.outcome(added) == (0, "blocked-by of issue 19-x: 15-z\n", "")
    assert sf.file_at(path, "issues/19-x.md") == sf.issue("Wait never returns", state="todo", blocked_by=["15-z"])
    assert blocked_list.out == sf.aligned([("19-x", "todo, blocked", "1-coduck", "Wait never returns"), ("15-z", "in progress", "1-coduck", "Blocker")])
    assert "state: todo, blocked" in blocked_show.out.split("\n")
    assert sf.block(blocked_show.out, "blocked by:") == ["  15-z  in progress  Blocker"]
    assert "blocks: 19-x" in blocker_show.out.split("\n")
    assert free_list.out == sf.aligned([("19-x", "todo", "1-coduck", "Wait never returns"), ("15-z", "complete", "1-coduck", "Blocker")])
    assert "state: todo" in free_show.out.split("\n")
    assert sf.block(free_show.out, "blocked by:") == ["  15-z  complete  Blocker"]


def test_pull_requests_take_the_form_owner_repo_n(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | X)
    path = sf.state_path(isolated)

    added = coduck(tmp_path, "issues", "add", "19", "pull-requests", "example/coduck#1", "example/coduck-page#22")
    removed = coduck(tmp_path, "issues", "remove", "19", "pull-requests", "example/coduck#1")
    shown = coduck(tmp_path, "issues", "show", "19")
    written = sf.head(path)
    refused = [coduck(tmp_path, "issues", "add", "19", "pull-requests", value) for value in ("#136", "https://example.test/coduck/pull/1")]
    placed = coduck(tmp_path, "issues", "add", "-b", "example/coduck-page#22", "19", "pull-requests", "example/coduck#2")

    assert [sf.outcome(result) for result in (added, removed)] == [
        (0, "pull-requests of issue 19-x: example/coduck#1, example/coduck-page#22\n", ""),
        (0, "pull-requests of issue 19-x: example/coduck-page#22\n", ""),
    ]
    assert "pull requests: example/coduck-page#22" in shown.out.split("\n")
    assert [sf.outcome(result) for result in refused] == [
        (1, "", 'coduck: "#136" is no pull request in the form owner/repo#N\n'),
        (1, "", 'coduck: "https://example.test/coduck/pull/1" is no pull request in the form owner/repo#N\n'),
    ]
    assert (placed.status, placed.out) == (2, "")
    assert ORDERED_ONLY in placed.err
    assert sf.main(path) == written


def test_an_issue_is_named_in_full_by_id_or_by_words_and_ambiguity_is_refused(coduck, isolated, tmp_path):
    names = ("7", "7-other-words", "19-x", "21-a", "21-b", "22-a", "22-b", "22-c", "23-same-words", "24-same-words", "r5-wait")
    sf.seed(isolated, sf.PRODUCTS | {f"issues/{name}.md": sf.issue(f"Title of {name}") for name in names})
    path = sf.state_path(isolated)

    named = {given: coduck(tmp_path, "issues", "show", given).out.split("\n")[0] for given in ("7", "7-other-words", "other-words", "19", "x", "19-x", "r5", "wait")}
    refused = {given: coduck(tmp_path, "issues", "show", given) for given in ("21", "22", "same-words", "a", "R5", "issues/19-x.md", "19-")}
    written = coduck(tmp_path, "issues", "set", "x", "state", "todo")

    assert named == {
        "7": "issue 7: Title of 7",
        "7-other-words": "issue 7-other-words: Title of 7-other-words",
        "other-words": "issue 7-other-words: Title of 7-other-words",
        "19": "issue 19-x: Title of 19-x",
        "x": "issue 19-x: Title of 19-x",
        "19-x": "issue 19-x: Title of 19-x",
        "r5": "issue r5-wait: Title of r5-wait",
        "wait": "issue r5-wait: Title of r5-wait",
    }
    assert {given: sf.outcome(result) for given, result in refused.items()} == {
        "21": (1, "", "coduck: issue 21 is the id of 21-a and 21-b; name the issue in full\n"),
        "22": (1, "", "coduck: issue 22 is the id of 22-a, 22-b and 22-c; name the issue in full\n"),
        "same-words": (1, "", "coduck: same-words is the words of 23-same-words and 24-same-words; name the issue in full\n"),
        "a": (1, "", "coduck: a is the words of 21-a and 22-a; name the issue in full\n"),
        "R5": (1, "", "coduck: there is no issue R5\n"),
        "issues/19-x.md": (1, "", "coduck: there is no issue issues/19-x.md\n"),
        "19-": (1, "", "coduck: there is no issue 19-\n"),
    }
    assert sf.outcome(written) == (0, "state of issue 19-x: todo\n", "")
    assert sf.changes(path, sf.MAIN) == {"issues/19-x.md": "M"}


def test_an_issue_that_cannot_be_read_is_shown_and_not_changed(coduck, isolated, note, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/i1-no-state.md": NO_STATE, "issues/19-x.md": sf.issue("X")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    shown = coduck(tmp_path, "issues", "show", "i1")
    changes = [
        ("issues", "set", "i1", "state", "todo"),
        ("issues", "set", "i1", "title", "A new title"),
        ("issues", "add", "i1", "labels", "x"),
        ("issues", "remove", "i1", "children", "19"),
        ("issues", "text", "i1", note("A new text.\n")),
        ("issues", "new", "-c", "i1", "-p", "coduck", "-t", "A part of it"),
    ]
    refused = {args: coduck(tmp_path, *args) for args in changes}
    listed = coduck(tmp_path, "issues", "list", "-a")

    assert sf.outcome(shown) == (
        0,
        "\n".join(
            [
                "issue i1-no-state: Issue without state",
                "cannot be read:",
                "  issues/i1-no-state.md:1: the header has no state",
                "",
                f"  {F}",
                "  product: 1-coduck",
                f"  {F}",
                "  # Issue without state",
                "",
                "  This issue is missing the required state field.",
                "",
                f"version: {before}",
                "",
            ]
        ),
        "",
    )
    assert {args: sf.outcome(result) for args, result in refused.items()} == dict.fromkeys(changes, (1, "", f"coduck: {UNREADABLE}\n"))
    assert sf.outcome(listed) == (0, sf.aligned([("19-x", "inbox", "1-coduck", "X"), ("i1-no-state", "unreadable", "no product", "Issue without state")]), "")
    assert sf.main(path) == before


def test_removing_what_is_not_there_is_refused(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/19-x.md": sf.issue("X", labels=["defect"], children=["13-a"], pull_requests=["example/coduck#2"]),
            "issues/13-a.md": sf.issue("A"),
            "issues/14-b.md": sf.issue("B"),
            "projects/1-p.md": sf.project("P", issues=["13-a"]),
        },
    )
    path = sf.state_path(isolated)
    before = sf.main(path)

    expected = [
        (("issues", "remove", "19", "labels", "crash"), "crash is not among the labels of issue 19-x"),
        (("issues", "remove", "19", "children", "14-b"), "14-b is not among the children of issue 19-x"),
        (("issues", "move", "19", "children", "14-b"), "14-b is not among the children of issue 19-x"),
        (("issues", "remove", "19", "pull-requests", "example/coduck#1"), "example/coduck#1 is not among the pull-requests of issue 19-x"),
        (("projects", "remove", "1", "issues", "14-b"), "14-b is not among the issues of project 1-p"),
        (("projects", "move", "1", "issues", "14-b"), "14-b is not among the issues of project 1-p"),
        (("issues", "move", "-b", "14-b", "19", "children", "13-a"), "14-b is not among the children of issue 19-x"),
        (("projects", "add", "-b", "14-b", "1", "issues", "19"), "14-b is not among the issues of project 1-p"),
    ]

    refused = {args: coduck(tmp_path, *args) for args, _ in expected}

    assert {args: sf.outcome(result) for args, result in refused.items()} == {args: (1, "", f"coduck: {message}\n") for args, message in expected}
    assert sf.main(path) == before


def test_a_name_that_leads_nowhere_can_be_removed_as_written(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/19-x.md": sf.issue("X", children=["99-gone", "13-a"], blocked_by=["98-nothing"]),
            "issues/13-a.md": sf.issue("A"),
            "projects/1-p.md": sf.project("P", issues=["97-lost", "13-a"]),
        },
    )
    path = sf.state_path(isolated)
    problems_before = coduck(tmp_path, "problems")

    results = [
        coduck(tmp_path, "issues", "remove", "19", "children", "99-gone"),
        coduck(tmp_path, "issues", "remove", "19", "blocked-by", "98-nothing"),
        coduck(tmp_path, "projects", "remove", "1", "issues", "97-lost"),
    ]
    problems_after = coduck(tmp_path, "problems")
    files = sf.files_at(path)

    assert problems_before.status == 1
    assert [sf.outcome(result) for result in results] == [
        (0, "children of issue 19-x: 13-a\n", ""),
        (0, "blocked-by of issue 19-x: none\n", ""),
        (0, "issues of project 1-p: 13-a\n", ""),
    ]
    assert files["issues/19-x.md"] == sf.issue("X", children=["13-a"])
    assert files["projects/1-p.md"] == sf.project("P", issues=["13-a"])
    assert problems_after.status == 0


def test_part_of_is_read_from_the_holders(coduck, server, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/19-x.md": sf.issue("X"),
            "projects/3-p.md": sf.project("The project", issues=["19-x"]),
            "projects/4-q.md": sf.project("A closed one", state="closed", issues=["19-x"]),
            "projects/p1-no-state.md": f"{F}\nproduct: 1-coduck\nissues:\n  - 19-x\n{F}\n# Without a state\n",
            "issues/12-parent.md": sf.issue("Parent", state="todo", children=["19-x"]),
            "issues/i1-no-state.md": f"{F}\nproduct: 1-coduck\nchildren:\n  - 19-x\n{F}\n# Without a state\n",
        },
    )

    view = server.get("/api/issues/19-x").expect_ok().json["issue"]
    (row,) = [found for found in server.get("/api/issues").expect_ok().json["issues"] if found["name"] == "19-x"]
    shown = coduck(tmp_path, "issues", "show", "19")

    assert row["partOf"] == {"projects": ["3-p", "4-q"], "issues": ["12-parent"]}
    assert view["partOf"] == {
        "projects": [{"name": "3-p", "title": "The project", "state": "open"}, {"name": "4-q", "title": "A closed one", "state": "closed"}],
        "issues": [{"name": "12-parent", "title": "Parent", "state": "todo"}],
    }
    assert "part of: project 3-p (The project), project 4-q (A closed one), issue 12-parent (Parent)" in shown.out.split("\n")


def test_an_issue_names_reviews_in_order_and_shows_each_with_its_state(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, sf.REVIEWED | X | {"issues/20-y.md": sf.issue("Another", reviews=["19-x"])})
    path = sf.state_path(isolated)
    first = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    second_tree = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    second = coduck.opened(coduck(second_tree, "open", note("# Add an unrelated file\n")))
    coduck.ok(second_tree, "done")

    added = coduck(tmp_path, "issues", "add", "19", "reviews", "second", "feature", "second")
    placed = coduck(tmp_path, "issues", "move", "-b", "second", "19", "reviews", "feature")
    shown = coduck(tmp_path, "issues", "show", "19")
    view = server.get("/api/issues/19-x").expect_ok().json["issue"]
    other = server.get("/api/issues/20-y").expect_ok().json["issue"]

    assert sf.outcome(added) == (0, f"reviews of issue 19-x: {second}, {first}\n", "")
    assert sf.outcome(placed) == (0, f"reviews of issue 19-x: {first}, {second}\n", "")
    assert sf.file_at(path, "issues/19-x.md") == sf.issue("Wait never returns", reviews=[first, second], text="The text.")
    assert f"reviews: {first} (open), {second} (done)" in shown.out.split("\n")
    product = {"name": sf.REVIEWED_PRODUCT, "title": "CoDuck"}
    assert view["reviews"] == [
        {"name": first, "here": True, "title": g.TITLE, "state": "open", "product": product},
        {"name": second, "here": True, "title": "Add an unrelated file", "state": "done", "product": product},
    ]
    assert other["reviews"] == [{"name": "19-x", "here": False}]
    assert view["partOf"] == {"projects": [], "issues": []}
