"""Rules 91 to 95 for projects: made open with a product and a brief, the issues of their board named in their own file,
closed and opened again, their board, and a project that cannot be read. Rule 121: the reviews a project names and
those its issues name. Rules 870 to 872: the field twin of a project, what it is kept equal to on GitHub, an issue
as owner/repo#N or a GitHub Project as orgs/NAME/projects/N or users/NAME/projects/N: project set writes it, project
unset empties it, project show and its -j give it where the project holds one, and a file that holds another form
is unusable."""

import json

import pytest

import gitfixtures as g
import statecases as cases
import statefixtures as sf

F = cases.F
ORDERED_ONLY = "-b places an item among children, issues or reviews, whose order a board shows"
NO_STATE = f"{F}\nproduct: 1-coduck\nissues:\n  - 1-a\n{F}\n# Project without state\n\nThis project is missing the required state field.\n"


def test_a_project_is_made_open_with_its_product_and_brief(coduck, isolated, note, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)

    made = coduck(tmp_path, "project", "new", "-p", "coduck", "-l", "planning", "-l", "review", note("# Threads\n\nThe brief.\n"))
    commit = sf.head(path)
    titled = coduck(tmp_path, "project", "new", "-p", "2", "-t", "Only a title")
    written = sf.head(path)
    no_product = coduck(tmp_path, "project", "new", "-t", "No product")
    no_such_product = coduck(tmp_path, "project", "new", "-p", "99", "-t", "No such product")
    shown = coduck(tmp_path, "project", "show", "threads")
    lines = shown.out.split("\n")

    assert sf.outcome(made) == (0, "created project 1-threads, open\n", "")
    assert sf.file_at(path, "projects/1-threads.md") == f"{F}\nproduct: 1-coduck\nstate: open\nlabels:\n  - planning\n  - review\n{F}\n# Threads\n\nThe brief.\n"
    assert sf.changes(path, commit) == {"projects/1-threads.md": "A"}
    assert sf.subjects(path)[:2] == ["create project 2-only-a-title", "create project 1-threads"]
    assert sf.outcome(titled) == (0, "created project 2-only-a-title, open\n", "")
    assert sf.file_at(path, "projects/2-only-a-title.md") == f"{F}\nproduct: 2-coducks-page\nstate: open\n{F}\n# Only a title\n"
    assert (no_product.status, no_product.out) == (2, "")
    assert sf.outcome(no_such_product) == (1, "", "coduck: there is no product 99\n")
    assert sf.main(path) == written
    assert lines[:4] == ["project 1-threads: Threads", "product: 1-coduck (CoDuck)", "state: open", "labels: planning, review"]
    assert "  The brief." in lines
    assert lines[-2:] == [f"version: {g.version_of(path, written)}", ""]


def test_issues_are_added_placed_moved_and_removed_in_the_projects_file(coduck, isolated, tmp_path):
    issues = {f"issues/{name}.md": sf.issue(title) for name, title in [("11-read-the-design-again", "Read the design"), ("12-notes-on-a-finished-review", "Review notes"), ("447-a-diff-of-1e5-lines-or-more-hangs-the-page", "A big diff")]}
    sf.seed(isolated, sf.PRODUCTS | issues | {"projects/2-p.md": sf.project("P", issues=["11-read-the-design-again", "12-notes-on-a-finished-review"])})
    path = sf.state_path(isolated)

    results = [
        coduck(tmp_path, "project", "add", "2", "issues", "447", "-b", "12"),
        coduck(tmp_path, "project", "move", "2", "issues", "11"),
        coduck(tmp_path, "project", "move", "-b", "447", "2", "issues", "12"),
        coduck(tmp_path, "project", "remove", "2", "issues", "11"),
        coduck(tmp_path, "project", "add", "2", "labels", "planning"),
    ]
    written = sf.head(path)
    placed_label = coduck(tmp_path, "project", "add", "-b", "12", "2", "labels", "review")
    files = sf.files_at(path)

    assert [sf.outcome(result) for result in results] == [
        (0, "issues of project 2-p: 11-read-the-design-again, 447-a-diff-of-1e5-lines-or-more-hangs-the-page, 12-notes-on-a-finished-review\n", ""),
        (0, "issues of project 2-p: 447-a-diff-of-1e5-lines-or-more-hangs-the-page, 12-notes-on-a-finished-review, 11-read-the-design-again\n", ""),
        (0, "issues of project 2-p: 12-notes-on-a-finished-review, 447-a-diff-of-1e5-lines-or-more-hangs-the-page, 11-read-the-design-again\n", ""),
        (0, "issues of project 2-p: 12-notes-on-a-finished-review, 447-a-diff-of-1e5-lines-or-more-hangs-the-page\n", ""),
        (0, "labels of project 2-p: planning\n", ""),
    ]
    assert sf.subjects(path)[:5] == [
        "add planning to labels of project 2-p",
        "remove 11-read-the-design-again from issues of project 2-p",
        "move 12-notes-on-a-finished-review in issues of project 2-p",
        "move 11-read-the-design-again in issues of project 2-p",
        "add 447-a-diff-of-1e5-lines-or-more-hangs-the-page to issues of project 2-p",
    ]
    assert [sf.changes(path, commit.sha) for commit in sf.log(path)[:5]] == [{"projects/2-p.md": "M"}] * 5
    assert files["projects/2-p.md"] == sf.project("P", issues=["12-notes-on-a-finished-review", "447-a-diff-of-1e5-lines-or-more-hangs-the-page"], labels=["planning"])
    assert {name: text for name, text in files.items() if name.startswith("issues/")} == issues
    assert (placed_label.status, placed_label.out) == (2, "")
    assert ORDERED_ONLY in placed_label.err
    assert sf.main(path) == written


def test_a_project_is_closed_and_opened_again(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"projects/1-p.md": sf.project("P one", issues=["1-a", "2-b"]), "projects/2-q.md": sf.project("Q two"), "issues/1-a.md": sf.issue("A", state="todo"), "issues/2-b.md": sf.issue("B", state="complete")})
    path = sf.state_path(isolated)
    p = ("1-p", "open", "1-coduck", "1 open, 1 closed", "P one")
    q = ("2-q", "open", "1-coduck", "0 open, 0 closed", "Q two")

    listed = coduck(tmp_path, "project", "list")
    closed = coduck(tmp_path, "project", "set", "1", "state", "closed")
    without_it = coduck(tmp_path, "project", "list")
    with_it = coduck(tmp_path, "project", "list", "-a")
    opened = coduck(tmp_path, "project", "set", "1", "state", "open")
    again = coduck(tmp_path, "project", "list")
    written = sf.head(path)
    refused = coduck(tmp_path, "project", "set", "1", "state", "active")

    assert sf.outcome(listed) == (0, sf.aligned([p, q]), "")
    assert sf.outcome(closed) == (0, "state of project 1-p: closed\n", "")
    assert sf.outcome(without_it) == (0, sf.aligned([q]), "")
    assert sf.outcome(with_it) == (0, sf.aligned([q, ("1-p", "closed", "1-coduck", "1 open, 1 closed", "P one")]), "")
    assert sf.outcome(opened) == (0, "state of project 1-p: open\n", "")
    assert sf.outcome(again) == (0, sf.aligned([p, q]), "")
    assert sf.subjects(path)[:2] == ["set state of project 1-p to open", "set state of project 1-p to closed"]
    assert sf.outcome(refused) == (1, "", f"coduck: {cases.UNKNOWN_PROJECT_STATE}\n")
    assert sf.main(path) == written


def test_the_board_marks_loops_repeats_and_missing_names(coduck, server, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/8-loop-a.md": sf.issue("Loop A", children=["9-loop-b"]),
            "issues/9-loop-b.md": sf.issue("Loop B", children=["8-loop-a"]),
            "issues/5-e.md": sf.issue("Its own child", state="todo", children=["5-e"]),
            "projects/1-p.md": sf.project("P", issues=["8-loop-a", "9-loop-b", "999-x", "5-e", "8-loop-a"]),
        },
    )

    shown = coduck(tmp_path, "project", "show", "1")
    problems = coduck(tmp_path, "state", "problems")
    board = server.get("/api/projects/1-p").expect_ok().json["project"]["board"]

    assert sf.block(shown.out, "board:") == [
        "  8-loop-a  inbox  Loop A",
        "    9-loop-b  inbox  Loop B",
        "      8-loop-a  inbox  Loop A (loop)",
        "  9-loop-b  inbox  Loop B (shown above)",
        "  999-x  not found",
        "  5-e  todo  Its own child",
        "    5-e  todo  Its own child (loop)",
    ]
    assert sf.outcome(problems) == (
        1,
        "projects/1-p.md:7: issues names 999-x, which is no issue\nprojects/1-p.md:9: issues names 8-loop-a twice; it counts once, at its first place\n",
        "",
    )
    assert [(row["name"], row["loop"], row["repeat"], row["missing"], [child["name"] for child in row["children"]]) for row in board] == [
        ("8-loop-a", False, False, False, ["9-loop-b"]),
        ("9-loop-b", False, True, False, []),
        ("999-x", False, False, True, []),
        ("5-e", False, False, False, ["5-e"]),
    ]
    assert [(row["name"], row["loop"], row["children"]) for row in board[0]["children"][0]["children"]] == [("8-loop-a", True, [])]
    assert [(row["name"], row["loop"], row["children"]) for row in board[3]["children"]] == [("5-e", True, [])]


def test_reviews_are_kept_and_shown_as_not_here(coduck, server, isolated, tmp_path):
    review = "4-add-the-state-repository"
    sf.seed(isolated, sf.PRODUCTS | {"projects/1-p.md": sf.project("P", reviews=[review]), "issues/1-a.md": sf.issue("A", reviews=[review, "demo-3"])})
    path = sf.state_path(isolated)

    project = server.get("/api/projects/1-p").expect_ok().json["project"]
    issue = server.get("/api/issues/1-a").expect_ok().json["issue"]
    shown = coduck(tmp_path, "project", "show", "1")
    problems = coduck(tmp_path, "state", "problems")
    added = coduck(tmp_path, "project", "add", "1", "issues", "1")

    assert project["reviews"] == [{"name": review, "here": False}]
    assert issue["reviews"] == [{"name": review, "here": False}, {"name": "demo-3", "here": False}]
    assert f"reviews: {review} (not here)" in shown.out.split("\n")
    assert problems.status == 0
    assert added.status == 0
    assert sf.file_at(path, "projects/1-p.md") == f"{F}\nproduct: 1-coduck\nstate: open\nreviews:\n  - {review}\nissues:\n  - 1-a\n{F}\n# P\n"


def test_a_project_that_cannot_be_read_shows_no_board_and_its_issues_stay_issues(coduck, server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"projects/p1-no-state.md": NO_STATE, "issues/1-a.md": sf.issue("A", state="todo")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    shown = coduck(tmp_path, "project", "show", "p1")
    project = server.get("/api/projects/p1-no-state").expect_ok().json["project"]
    issue = server.get("/api/issues/1-a").expect_ok().json["issue"]
    listed = coduck(tmp_path, "issue", "list")
    refused = [coduck(tmp_path, *args) for args in (("project", "add", "p1", "issues", "1"), ("project", "set", "p1", "state", "open"), ("issue", "new", "-i", "p1", "-t", "In it"))]

    assert sf.outcome(shown) == (
        0,
        "\n".join(
            [
                "project p1-no-state: Project without state",
                "cannot be read:",
                "  projects/p1-no-state.md:1: the header has no state",
                "",
                f"  {F}",
                "  product: 1-coduck",
                "  issues:",
                "    - 1-a",
                f"  {F}",
                "  # Project without state",
                "",
                "  This project is missing the required state field.",
                "",
                f"version: {before}",
                "",
            ]
        ),
        "",
    )
    assert (project["board"], project["state"], project["unreadable"], project["raw"]) == (None, None, True, NO_STATE)
    assert issue["partOf"] == {"projects": [], "issues": []}
    assert sf.outcome(listed) == (0, "1-a  todo  1-coduck  A\n", "")
    message = "project p1-no-state cannot be changed while its header cannot be read: projects/p1-no-state.md:1: the header has no state"
    assert [sf.outcome(result) for result in refused] == [(1, "", f"coduck: {message}\n")] * 3
    assert sf.main(path) == before


def test_closing_a_project_changes_none_of_its_issues(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"projects/1-p.md": sf.project("P", issues=["1-a", "2-b"]), "issues/1-a.md": sf.issue("A", state="todo"), "issues/2-b.md": sf.issue("B", state="in progress", children=["1-a"])})
    path = sf.state_path(isolated)
    before = sf.files_at(path)

    closed = coduck(tmp_path, "project", "set", "1", "state", "closed")
    after = sf.files_at(path)
    listed = coduck(tmp_path, "issue", "list")

    assert sf.outcome(closed) == (0, "state of project 1-p: closed\n", "")
    assert sf.changes(path, sf.MAIN) == {"projects/1-p.md": "M"}
    assert {name: text for name, text in after.items() if name != "projects/1-p.md"} == {name: text for name, text in before.items() if name != "projects/1-p.md"}
    assert sf.outcome(listed) == (0, sf.aligned([("1-a", "todo", "1-coduck", "A"), ("2-b", "in progress", "1-coduck", "B")]), "")


def test_a_project_shows_its_reviews_and_those_through_its_issues(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, sf.REVIEWED | {"projects/1-p.md": sf.project("P", issues=["1-a"]), "issues/1-a.md": sf.issue("A", children=["2-b"]), "issues/2-b.md": sf.issue("B")})
    path = sf.state_path(isolated)
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_tree = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    second = coduck.opened(coduck(second_tree, "review", "new", note("# Add an unrelated file\n")))
    sf.hand_commit(path, {"issues/1-a.md": sf.issue("A", children=["2-b"], reviews=[second, "7-gone"]), "issues/2-b.md": sf.issue("B", reviews=[first, second])})

    named = coduck(tmp_path, "project", "add", "p", "reviews", "feature")
    project = server.get("/api/projects/1-p").expect_ok().json["project"]
    shown = coduck(tmp_path, "project", "show", "p")

    assert sf.outcome(named) == (0, f"reviews of project 1-p: {first}\n", "")
    product = {"name": sf.REVIEWED_PRODUCT, "title": "CoDuck"}
    assert project["reviews"] == [{"name": first, "here": True, "title": g.TITLE, "state": "open", "product": product}]
    assert project["reviewsThrough"] == [
        {"name": second, "issues": ["1-a", "2-b"], "here": True, "title": "Add an unrelated file", "state": "open", "product": product},
        {"name": "7-gone", "issues": ["1-a"], "here": False},
    ]
    assert f"reviews: {first} (open)" in shown.out.split("\n")
    assert server.review(second)["projects"] == ["1-p"]
    assert server.review(first)["partOf"] == {"issues": ["2-b"], "projects": ["1-p"]}


# ==== the twin of a project

P = "projects/1-p.md"
# What a project may be kept equal to on GitHub: an issue, and a GitHub Project of an organization or of a user.
PROJECT_TWINS = ["owner/repo#12", "orgs/acme/projects/7", "users/ada-l/projects/31"]
# what is wrong with it, and a value that is no twin of a project
NO_PROJECT_TWINS = [
    ("an issue with the number 0", "a/b#0"),
    ("a repository alone", "a/b"),
    ("a GitHub Project without its owner's kind", "acme/projects/7"),
    ("a GitHub Project with the number 0", "orgs/acme/projects/0"),
    ("a GitHub Project of another kind of owner", "teams/acme/projects/7"),
    ("the address of a GitHub Project", "https://github.com/orgs/acme/projects/7"),
    ("a blank", "orgs/acme /projects/7"),
]


def no_project_twin(value: str) -> str:
    return f'"{value}" is no twin of a project: an issue in the form owner/repo#N, with N of 1 or more, or a GitHub Project in the form orgs/NAME/projects/N or users/NAME/projects/N'


def with_twin(value: str) -> str:
    """The file of a project written by hand, with the twin given after its product and its state."""
    return f"{F}\nproduct: 1-coduck\nstate: open\ntwin: {value}\nissues:\n  - 1-a\n{F}\n# P\n"


@pytest.mark.parametrize("value", PROJECT_TWINS)
def test_set_writes_the_twin_of_a_project_and_unset_empties_it(coduck, isolated, tmp_path, value):
    """Rules 870 and 871: the twin of a project is an issue on GitHub or a GitHub Project. set writes it into the
    header and prints it, a second set of the same value writes nothing, and unset empties it and prints none; each
    is one commit that changes the file of the project alone."""
    sf.seed(isolated, sf.PRODUCTS | {P: sf.project("P", issues=["1-a"], text="The brief."), "issues/1-a.md": sf.issue("A")})
    path = sf.state_path(isolated)
    before = sf.file_at(path, P)

    set_ = coduck(tmp_path, "-n", "planner", "project", "set", "1", "twin", value)
    after_set = sf.file_at(path, P)
    again = coduck(tmp_path, "project", "set", "1", "twin", value)
    problems = coduck(tmp_path, "state", "problems")
    unset = coduck(tmp_path, "project", "unset", "1", "twin")
    after_unset = sf.file_at(path, P)
    written = sf.main(path)
    unset_again = coduck(tmp_path, "project", "unset", "1", "twin")

    assert [sf.outcome(result) for result in (set_, again, unset, unset_again)] == [
        (0, f"twin of project 1-p: {value}\n", ""),
        (0, f"twin of project 1-p: {value}\n", ""),
        (0, "twin of project 1-p: none\n", ""),
        (0, "twin of project 1-p: none\n", ""),
    ]
    assert after_set == sf.project("P", issues=["1-a"], twin=value, text="The brief.")
    assert (problems.status, problems.out) == (0, "no problems in 2 products, 1 project and 1 issue\n")
    assert after_unset == before
    assert sf.subjects(path)[:2] == ["remove twin of project 1-p", f"set twin of project 1-p to {value}"]
    assert [sf.changes(path, commit.sha) for commit in sf.log(path)[:2]] == [{P: "M"}] * 2
    assert sf.log(path)[1].author_name == "planner"
    assert sf.main(path) == written


@pytest.mark.parametrize("value", [pytest.param(value, id=why) for why, value in NO_PROJECT_TWINS])
def test_a_value_that_is_no_twin_of_a_project_is_refused_and_a_file_that_holds_it_is_unusable(coduck, isolated, tmp_path, value):
    """Rules 870 and 871: set refuses a value in another form, and a file that holds one, written by hand, has one
    problem, of the group field, and uses none of its fields, as an issue whose twin cannot be read (rule 585)."""
    sf.seed(isolated, sf.PRODUCTS | {P: sf.project("P"), "issues/1-a.md": sf.issue("A")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    refused = coduck(tmp_path, "project", "set", "1", "twin", value)
    found = sf.catalog(sf.PRODUCTS | {P: with_twin(value), "issues/1-a.md": sf.issue("A")})

    assert sf.outcome(refused) == (1, "", f"coduck: {no_project_twin(value)}\n")
    assert sf.main(path) == before
    assert [(sf.problem_line(problem), problem.group, problem.field) for problem in found.problems] == [(f"{P}:4: {no_project_twin(value)}", "field", "twin")]
    assert (found.things["project"]["1-p"].usable, found.things["project"]["1-p"].items("issues")) == (False, [])


def test_the_twin_of_a_project_is_optional_and_takes_one_value():
    """Rule 870: a project without a twin, or with an empty one, has no problem, and its twin is read as every field
    of one value is; two values, or a value in brackets, are a problem of the field."""
    fine = {"none": sf.project("P"), "an empty one": with_twin(""), "an empty one in quotes": with_twin('""'), "a GitHub Project": with_twin("orgs/acme/projects/7"), "an issue as a list of one item": with_twin("\n  - owner/repo#12")}
    wrong = {"two twins": with_twin("[owner/repo#12, orgs/acme/projects/7]"), "a twin in brackets": with_twin("[owner/repo#12]")}
    files = {case: sf.PRODUCTS | {P: file, "issues/1-a.md": sf.issue("A")} for case, file in (fine | wrong).items()}
    problems = {case: [(sf.problem_line(problem), problem.field) for problem in sf.catalog(held).problems] for case, held in files.items()}

    assert {case: found for case, found in problems.items() if case in fine and found} == {}
    assert {case: found for case, found in problems.items() if case in wrong and found != [(f"{P}:4: twin takes one value", "twin")]} == {}
    assert {case: sf.catalog(files[case]).things["project"]["1-p"].value("twin") for case in fine} == {"none": None, "an empty one": None, "an empty one in quotes": None, "a GitHub Project": "orgs/acme/projects/7", "an issue as a list of one item": "owner/repo#12"}


def test_unset_takes_the_twin_of_a_project_alone_and_the_help_says_so(coduck, isolated, tmp_path):
    """Rule 871: unset takes no other field of a project and no value, set takes the twin with a value alone, and the
    help of a project lists unset after set and names the twin alone there."""
    sf.seed(isolated, sf.PRODUCTS | {P: sf.project("P", twin="owner/repo#12")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    usage = [coduck(tmp_path, "project", *words) for words in (("unset", "1", "state"), ("unset", "1", "title"), ("unset", "1", "product"), ("unset", "1", "twin", "owner/repo#12"), ("unset", "1"), ("set", "1", "twin"), ("add", "1", "twin", "owner/repo#12"))]
    of_project, of_set, of_unset = (coduck(tmp_path, "project", *words, "-h") for words in ((), ("set",), ("unset",)))

    assert [(result.status, result.out, result.err.startswith("usage: ")) for result in usage] == [(2, "", True)] * len(usage)
    assert sf.main(path) == before
    assert [result.status for result in (of_project, of_set, of_unset)] == [0, 0, 0]
    assert [line.split()[0] for line in of_project.out.split("\n") if line.startswith("  ") and line.split()[0] in ("set", "unset", "add")] == ["set", "unset", "add"]
    assert ("twin" in of_set.out, "orgs/NAME/projects/N" in of_set.out, "OWNER/NAME#N" in of_set.out) == (True, True, True)
    assert ("twin" in of_unset.out, [field for field in ("title", "state", "product", "labels", "issues") if field in of_unset.out]) == (True, [])
    assert of_unset.out.split("\n")[0] == "usage: coduck project unset [-h] PROJECT FIELD"


def test_show_prints_the_twin_of_a_project_and_its_json_holds_it_where_it_has_one(coduck, server, isolated, tmp_path):
    """Rule 872: project show prints a line twin: VALUE where the project holds one, after its board and not among
    the other fields; its JSON and the view the page reads hold twin beside the fields as written; and the view of
    a project without a twin has no such key, so that it is what it was before the field came, as that of an issue
    is (rule 588)."""
    twin = "orgs/acme/projects/7"
    sf.seed(isolated, sf.PRODUCTS | {P: sf.project("P", issues=["1-a"], twin=twin, owner="someone", text="The brief."), "projects/2-q.md": sf.project("Q", owner="someone"), "issues/1-a.md": sf.issue("A", state="todo")})
    path = sf.state_path(isolated)

    shown = coduck(tmp_path, "project", "show", "1")
    without = coduck(tmp_path, "project", "show", "2")
    as_json = {name: coduck(tmp_path, "project", "show", "-j", name) for name in ("1", "2")}
    views = {name: json.loads(result.out)["project"] for name, result in as_json.items()}

    assert sf.outcome(shown) == (
        0,
        "\n".join(
            [
                "project 1-p: P",
                "product: 1-coduck (CoDuck)",
                "state: open",
                "board:",
                "  1-a  todo  A",
                f"twin: {twin}",
                "other fields:",
                "  owner: someone",
                f"created by {sf.HAND} at {sf.iso(sf.T0)}",
                f"changed by {sf.HAND} at {sf.iso(sf.T0)}",
                "",
                "  The brief.",
                "",
                f"version: {sf.main(path)}",
                "",
            ]
        ),
        "",
    )
    assert without.out.split("\n")[:5] == ["project 2-q: Q", "product: 1-coduck (CoDuck)", "state: open", "other fields:", "  owner: someone"]
    assert (views["1"]["twin"], "twin" in views["2"], sorted(set(views["1"]) - set(views["2"]))) == (twin, False, ["twin"])
    assert {"key": "twin", "line": 6, "value": twin} in views["1"]["fields"]
    assert {name: json.loads(result.out) for name, result in as_json.items()} == {"1": server.get("/api/projects/1-p").json, "2": server.get("/api/projects/2-q").json}


def test_the_routes_take_the_twin_of_a_project_and_null_takes_it_away(server, isolated):
    """Rule 872 with 589: a PUT sets the twin of a project with the checks of the command, over the twin it was read
    with where it says so, null takes it away, and a change of many things takes it as it takes the twin of an
    issue."""
    twin, other = "owner/repo#12", "users/ada/projects/3"
    sf.seed(isolated, sf.PRODUCTS | {P: sf.project("P"), "projects/2-q.md": sf.project("Q")})
    path = sf.state_path(isolated)

    written = [
        server.put("/api/projects/1-p/twin", {"value": twin}),
        server.put("/api/projects/1-p/twin", {"value": other, "over": twin}),
        server.put("/api/projects/1-p/twin", {"value": None, "over": other}),
    ]
    many = server.changes([sf.set_change("project", "1-p", "twin", other), sf.set_change("project", "2-q", "twin", twin)])
    after = sf.main(path)
    refused = [
        server.put("/api/projects/1-p/twin", {"value": "orgs/acme/projects/0"}),
        server.put("/api/projects/1-p/twin", {"value": twin, "over": "stale/one#1"}),
        server.put("/api/projects/1-p/state", {"value": None}),
    ]

    assert [(answer.status, {key: value for key, value in answer.json.items() if key != "version"}) for answer in written] == [(200, {"value": twin}), (200, {"value": other}), (200, {"value": None})]
    assert (many.status, many.json["results"]) == (200, [{"value": other, "wrote": True}, {"value": twin, "wrote": True}])
    assert sf.subjects(path)[:4] == [f"set twin of project 1-p to {other}; set twin of project 2-q to {twin}", "remove twin of project 1-p", f"set twin of project 1-p to {other}", f"set twin of project 1-p to {twin}"]
    assert (sf.file_at(path, P), sf.file_at(path, "projects/2-q.md")) == (sf.project("P", twin=other), sf.project("Q", twin=twin))
    assert [(answer.status, answer.json) for answer in refused] == [
        (400, {"error": no_project_twin("orgs/acme/projects/0")}),
        (409, {"error": "project 1-p has another twin since it was read", "value": other}),
        (400, {"error": "a change of the state of a project takes its value, text"}),
    ]
    assert sf.main(path) == after
