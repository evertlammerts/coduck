"""The command and the routes of products, projects and issues where the oracle tests leave them open, rules 92 to
96: the lists in JSON and the filters they keep, what show prints of each kind and of what cannot be read, the items
of a list named as written there or by a short form, the count of problems, the routes' shapes and writer, and what
a file can hold that no change may break: a text that would open a header, a list item a header cannot hold, a name
with a control character, an empty folder, a board deeper than the command prints, and a FILE's own line ends."""

import json
import re
import shutil

import pytest

import gitfixtures as g
import statecases as cases
import statefixtures as sf
from conftest import AGENT, CLIUSER, VERSION, git_config

F = cases.F
NO_STATE = f"{F}\nproduct: 1-coduck\n{F}\n# Issue without state\n"
NO_PRODUCT = "a new issue needs a product, and no project or issue it is made a part of has one"


def test_a_list_in_json_is_the_servers_rows_that_its_filters_keep(coduck, server, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/1-a.md": sf.issue("A", state="todo", labels=["defect"]),
            "issues/2-b.md": sf.issue("B", labels=["defect"]),
            "issues/3-c.md": sf.issue("C", state="complete", labels=["defect"]),
            "issues/4-d.md": sf.issue("D", product="2-coducks-page"),
            "projects/1-p.md": sf.project("P"),
            "projects/2-q.md": sf.project("Q", state="closed"),
        },
    )
    version = sf.main(sf.state_path(isolated))
    rows = {kind: {row["name"]: row for row in server.get(f"/api/{kind}").expect_ok().json[kind]} for kind in sf.KINDS}
    lists = [
        ("product", "list", "-j"),
        ("project", "list", "-j"),
        ("project", "list", "-j", "-a"),
        ("issue", "list", "-j", "-l", "defect"),
        ("issue", "list", "-j", "-a", "-p", "coduck"),
        ("issue", "inbox", "-j"),
    ]

    found = {args: coduck(tmp_path, *args) for args in lists}

    def listed(kind: str, *names: str) -> dict:
        return {"version": version, kind: [rows[kind][name] for name in names]}

    assert {args: (result.status, json.loads(result.out)) for args, result in found.items()} == {
        ("product", "list", "-j"): (0, listed("products", "1-coduck", "2-coducks-page")),
        ("project", "list", "-j"): (0, listed("projects", "1-p")),
        ("project", "list", "-j", "-a"): (0, listed("projects", "1-p", "2-q")),
        ("issue", "list", "-j", "-l", "defect"): (0, listed("issues", "2-b", "1-a")),
        ("issue", "list", "-j", "-a", "-p", "coduck"): (0, listed("issues", "2-b", "1-a", "3-c")),
        ("issue", "inbox", "-j"): (0, listed("issues", "2-b", "4-d")),
    }


def test_a_list_refuses_a_state_or_a_product_that_is_not_there(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A")})

    results = [coduck(tmp_path, *args) for args in (("issue", "list", "-s", "done"), ("issue", "list", "-p", "99"), ("issue", "inbox", "-p", "nothing"), ("project", "list", "-p", "99"))]

    assert [sf.outcome(result) for result in results] == [
        (1, "", f"coduck: {cases.UNKNOWN_ISSUE_STATE}\n"),
        (1, "", "coduck: there is no product 99\n"),
        (1, "", "coduck: there is no product nothing\n"),
        (1, "", "coduck: there is no product 99\n"),
    ]


def test_problems_counts_one_of_a_kind_in_the_singular(coduck, isolated, tmp_path):
    sf.seed(isolated, {"products/1-coduck.md": "# CoDuck\n", "projects/1-p.md": sf.project("P"), "issues/1-a.md": sf.issue("A")})

    found = coduck(tmp_path, "state", "problems")

    assert sf.outcome(found) == (0, "no problems in 1 product, 1 project and 1 issue\n", "")


def test_the_items_of_a_list_are_named_as_written_there_or_by_a_short_form(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X", children=["99-gone", "13-a", "14-b"])} | {f"issues/{name}.md": sf.issue(name) for name in ("13-a", "14-b", "15-c")})
    path = sf.state_path(isolated)

    results = [
        coduck(tmp_path, "issue", "move", "-b", "99-gone", "19", "children", "b"),
        coduck(tmp_path, "issue", "add", "-b", "99-gone", "19", "children", "15"),
        coduck(tmp_path, "issue", "remove", "19", "children", "13", "99-gone"),
    ]
    written = sf.head(path)
    refused = [coduck(tmp_path, "issue", "remove", "19", "children", "99"), coduck(tmp_path, "issue", "move", "19", "children", "a")]

    assert [sf.outcome(result) for result in results] == [
        (0, "children of issue 19-x: 14-b, 99-gone, 13-a\n", ""),
        (0, "children of issue 19-x: 14-b, 15-c, 99-gone, 13-a\n", ""),
        (0, "children of issue 19-x: 14-b, 15-c\n", ""),
    ]
    assert sf.file_at(path, "issues/19-x.md") == sf.issue("X", children=["14-b", "15-c"])
    assert [sf.outcome(result) for result in refused] == [(1, "", "coduck: there is no issue 99\n"), (1, "", "coduck: 13-a is not among the children of issue 19-x\n")]
    assert sf.main(path) == written


def test_moving_an_item_to_where_it_stands_writes_nothing(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X", children=["13-a", "14-b"])} | {f"issues/{name}.md": sf.issue(name) for name in ("13-a", "14-b")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    results = [coduck(tmp_path, "issue", "move", "19", "children", "14"), coduck(tmp_path, "issue", "move", "-b", "14", "19", "children", "13")]

    assert [sf.outcome(result) for result in results] == [(0, "children of issue 19-x: 13-a, 14-b\n", "")] * 2
    assert sf.main(path) == before


def test_drop_takes_no_value(coduck, isolated, tmp_path):
    sf.seed(isolated, {"products/1-coduck.md": sf.product("CoDuck", origin="https://example.test/d")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    dropped = coduck(tmp_path, "product", "unset", "1", "origin", "https://example.test/e")

    assert (dropped.status, dropped.out) == (2, "")
    assert "unrecognized arguments: https://example.test/e" in dropped.err
    assert sf.main(path) == before


def test_a_refused_text_or_title_says_what_is_wrong_and_only_the_command_says_how_to_give_it(coduck, server, isolated, note, tmp_path):
    untitled = f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\nWords only.\n"
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X"), "issues/20-y.md": untitled})
    path = sf.state_path(isolated)
    before = sf.main(path)
    texts = {"heading": "# A title\n\nText.\n", "header": f"{F}\nstate: todo\n{F}\n# T\n", "titled": "# Another title\n", "buried": "Words.\n\n# A heading\n"}
    files = {key: note(text) for key, text in texts.items()}
    # Each refusal: the command, the request, the words of both with the place of the text, and the command's ending.
    refusals = [
        (("issue", "text", "19", files["heading"]), ("PUT", "/api/issues/19-x/text", {"value": texts["heading"]}), "{} opens with a heading of level one, and the text goes below the title", "; change the title with set"),
        (("issue", "new", "-p", "1", files["header"]), ("POST", "/api/issues", {"title": "Y", "product": "1-coduck", "text": texts["header"]}), "{} opens with a header", "; give the fields with the options, and the title and text in {}"),
        (
            ("issue", "new", "-p", "1", "-t", "Y", files["titled"]),
            ("POST", "/api/issues", {"title": "Y", "product": "1-coduck", "text": texts["titled"]}),
            "{} opens with a heading of level one, and a title is given as well",
            "; give the title with -t or in {}, not both",
        ),
        (
            ("issue", "text", "20", files["buried"]),
            ("PUT", "/api/issues/20-y/text", {"value": texts["buried"]}),
            "{} holds a heading of level one, and issue 20-y has no title, so it would become its title",
            "; change the title with set",
        ),
    ]

    commands = [coduck(tmp_path, *args) for args, _, _, _ in refusals]
    answers = [server.request(method, route, body) for _, (method, route, body), _, _ in refusals]

    assert [sf.outcome(result) for result in commands] == [(1, "", f"coduck: {words.format(args[-1])}{ending.format(args[-1])}\n") for args, _, words, ending in refusals]
    assert [(answer.status, answer.json) for answer in answers] == [(400, {"error": words.format("the text")}) for _, _, words, _ in refusals]
    assert [answer.json["error"] for answer in answers if re.search(r"(?<!\S)-[a-z]\b|\b(set|options?)\b", answer.json["error"])] == []
    assert sf.main(path) == before


def test_a_state_command_reads_its_file_from_the_folder_that_C_names(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    (folder / "report.md").write_text("# From elsewhere\n")

    made = coduck(tmp_path, "-C", folder, "issue", "new", "-p", "1", "report.md")

    assert sf.outcome(made) == (0, "created issue 1-from-elsewhere, inbox\n", "")


def test_show_leaves_out_every_line_a_thing_has_no_value_for(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A"), "projects/1-p.md": sf.project("P")})
    version = sf.main(sf.state_path(isolated))
    stamps = [f"created by {sf.HAND} at {sf.iso(sf.T0)}", f"changed by {sf.HAND} at {sf.iso(sf.T0)}", "", f"version: {version}", ""]

    shown = [coduck(tmp_path, kind, "show", "1") for kind in ("issue", "project", "product")]

    assert [sf.outcome(result) for result in shown] == [
        (0, "\n".join(["issue 1-a: A", "product: 1-coduck (CoDuck)", "state: inbox", *stamps]), ""),
        (0, "\n".join(["project 1-p: P", "product: 1-coduck (CoDuck)", "state: open", *stamps]), ""),
        (0, "\n".join(["product 1-coduck: CoDuck", "issues: 1 open, 0 closed", "projects: 1 open, 0 closed", *stamps]), ""),
    ]


def test_show_of_a_product_and_of_a_project_prints_every_line(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        {
            "products/1-coduck.md": sf.product("CoDuck", origin="https://example.test/coduck", labels=["defect", "feature"], owner="someone", text="The engine."),
            "projects/1-p.md": sf.project("P", labels=["planning"], issues=["1-a", "2-b"], reviews=["4-r"], owner="someone", text="The brief.\n\nIts second paragraph."),
            "projects/2-q.md": sf.project("Q", product="9-gone"),
            "issues/1-a.md": sf.issue("A", state="todo", labels=["defect", "crash"], children=["2-b"]),
            "issues/2-b.md": sf.issue("B", state="complete"),
        },
    )
    version = sf.main(sf.state_path(isolated))
    stamps = [f"created by {sf.HAND} at {sf.iso(sf.T0)}", f"changed by {sf.HAND} at {sf.iso(sf.T0)}"]

    product = coduck(tmp_path, "product", "show", "coduck")
    project = coduck(tmp_path, "project", "show", "1")
    orphan = coduck(tmp_path, "project", "show", "q")

    assert sf.outcome(product) == (
        0,
        "\n".join(
            [
                "product 1-coduck: CoDuck",
                "origin: https://example.test/coduck",
                "labels offered: defect, feature",
                "labels in use: defect (1 issue), crash (1 issue, not offered), planning (1 project, not offered)",
                "issues: 1 open, 1 closed",
                "projects: 1 open, 0 closed",
                "other fields:",
                "  owner: someone",
                *stamps,
                "",
                "  The engine.",
                "",
                f"version: {version}",
                "",
            ]
        ),
        "",
    )
    assert sf.outcome(project) == (
        0,
        "\n".join(
            [
                "project 1-p: P",
                "product: 1-coduck (CoDuck)",
                "state: open",
                "labels: planning",
                "board:",
                "  1-a  todo  A",
                "    2-b  complete  B",
                "  2-b  complete  B (shown above)",
                "reviews: 4-r (not here)",
                "other fields:",
                "  owner: someone",
                *stamps,
                "",
                "  The brief.",
                "",
                "  Its second paragraph.",
                "",
                f"version: {version}",
                "",
            ]
        ),
        "",
    )
    assert orphan.out.split("\n")[:4] == ["project 2-q: Q", "product: none, 9-gone names no product", "state: open", stamps[0]]
    assert sf.block(orphan.out, "problems:") == ["  projects/2-q.md:2: product names 9-gone, which is no product"]


def test_show_marks_an_issue_that_cannot_be_read_on_a_board_and_among_the_blockers(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        sf.PRODUCTS
        | {
            "issues/1-a.md": sf.issue("A", children=["i1-no-state"], blocked_by=["i1-no-state"]),
            "issues/i1-no-state.md": NO_STATE,
            "projects/1-p.md": sf.project("P", issues=["i1-no-state", "1-a"]),
        },
    )

    issue = coduck(tmp_path, "issue", "show", "1")
    project = coduck(tmp_path, "project", "show", "1")

    assert "state: inbox" in issue.out.split("\n")
    assert sf.block(issue.out, "children:") == ["  i1-no-state  cannot be read  Issue without state"]
    assert sf.block(issue.out, "blocked by:") == ["  i1-no-state  cannot be read  Issue without state"]
    assert sf.block(project.out, "board:") == ["  i1-no-state  cannot be read  Issue without state", "  1-a  inbox  A", "    i1-no-state  cannot be read  Issue without state (shown above)"]


def test_a_file_that_is_no_text_is_shown_as_one_that_cannot_be_read(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/30-binary.md": cases.GOOD_ISSUE.encode() + b"\0", "issues/31-link.md": cases.Link("30-binary.md")})
    version = sf.main(sf.state_path(isolated))

    shown = [coduck(tmp_path, "issue", "show", given) for given in ("30", "31")]

    assert [sf.outcome(result) for result in shown] == [
        (0, f"issue 30-binary: 30-binary\ncannot be read:\n  issues/30-binary.md: the file is no text: it holds a NUL byte\n\nversion: {version}\n", ""),
        (0, f"issue 31-link: 31-link\ncannot be read:\n  issues/31-link.md: the file is no plain file but a link\n\nversion: {version}\n", ""),
    ]


def test_the_state_of_a_repository_that_is_not_there_yet(server, isolated):
    answer = server.get("/api/state")

    assert (answer.status, answer.json) == (200, {"version": None, "name": "default", "path": str(sf.state_path(isolated)), "format": 1, "problems": 0, "release": VERSION})
    assert not sf.state_path(isolated).exists()


def test_a_refused_write_through_the_api_makes_no_repository(server, isolated):
    answers = [
        server.post("/api/issues", {"title": "X"}),
        server.post("/api/projects", {"title": "X", "product": "1-coduck"}),
        server.put("/api/issues/1-a/state", {"value": "todo"}),
        server.post("/api/issues/1-a/labels", {"add": ["x"]}),
    ]

    assert [(answer.status, answer.json) for answer in answers] == [
        (400, {"error": NO_PRODUCT}),
        (404, {"error": "there is no product 1-coduck"}),
        (404, {"error": "there is no issue 1-a"}),
        (404, {"error": "there is no issue 1-a"}),
    ]
    assert not sf.state_path(isolated).exists()


def test_a_list_change_through_the_api_takes_its_items_and_its_place_as_written(server, isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X", children=["13-a"]), "issues/13-a.md": sf.issue("A"), "issues/14-b.md": sf.issue("B")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    answers = [
        server.post("/api/issues/19-x/children", {"move": "14-b"}),
        server.post("/api/issues/19-x/children", {"move": "13-a", "before": "14-b"}),
        server.post("/api/issues/19-x/children", {"remove": ["13"]}),
        server.post("/api/issues/19-x/children", {"add": ["14-b"], "before": None}),
        server.post("/api/issues/19-x/children", {"move": "13-a", "add": ["14-b"]}),
    ]

    assert [(answer.status, answer.json) for answer in answers[:3]] == [
        (409, {"error": "14-b is not among the children of issue 19-x"}),
        (409, {"error": "14-b is not among the children of issue 19-x"}),
        (409, {"error": "13 is not among the children of issue 19-x"}),
    ]
    assert [(answer.status, set(answer.json)) for answer in answers[3:]] == [(400, {"error"})] * 2
    assert sf.main(path) == before


def test_the_api_refuses_a_text_that_is_no_text_of_a_file(server, isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    answers = [server.put("/api/issues/19-x/text", {"value": None}), server.post("/api/issues", {"title": "Y", "product": "1-coduck", "text": "a\0b"})]

    assert [(answer.status, answer.json) for answer in answers] == [
        (400, {"error": "a change of the text of an issue takes its value, text"}),
        (400, {"error": "the text holds a NUL byte, and the files of the state repository are text"}),
    ]
    assert sf.main(path) == before


def test_a_server_whose_state_repository_names_no_web_user_writes_nothing_there(start_server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)
    before = sf.main(path)
    # A repo the server starts in that names a web user names none for the state repository, so the server does not start.
    g.init_repo(tmp_path / "server-1")
    g.git(tmp_path / "server-1", "config", "coduck.webuser", "Repo Reviewer")
    with pytest.raises(RuntimeError) as unstarted:
        start_server(git_config({CLIUSER: AGENT}))
    # A server started while the state repository named its web user, whose setting is taken away after.
    g.git(path, "config", "coduck.webuser", "Store Reviewer")
    serving = start_server(git_config({CLIUSER: AGENT}))
    g.forget_setting(path, "coduck.webuser")

    made = serving.post("/api/issues", {"title": "X", "product": "1-coduck"})
    listed = serving.get("/api/products")

    assert str(unstarted.value) == "coduck server run exited with 1: coduck: git has neither coduck.webuser nor user.name set, and the server needs a name to write as; set coduck.webuser for your user in git, as the Quickstart shows"
    assert (made.status, made.json) == (409, {"error": f"git has neither coduck.webuser nor user.name set for {path}"})
    assert listed.status == 200
    assert sf.main(path) == before


def test_a_text_that_would_open_with_a_header_is_refused_however_many_line_ends_stand_before_it(coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"products/3-bare.md": "", "issues/19-x.md": sf.issue("X"), "projects/1-p.md": sf.project("P")})
    path = sf.state_path(isolated)
    before = sf.main(path)
    text = f"\n{F}\norigin: https://injected.example\n{F}\nbody\n"
    injected = note(text)
    things = [("products", "3", "3-bare"), ("issues", "19", "19-x"), ("projects", "1", "1-p")]

    commands = [coduck(tmp_path, folder.removesuffix("s"), "text", given, injected) for folder, given, _ in things]
    answers = [server.put(f"/api/{folder}/{name}/text", {"value": text}) for folder, _, name in things]
    made = [coduck(tmp_path, "product", "new", "-t", "Q", injected), server.post("/api/products", {"title": "Q", "text": text})]

    refused = (1, "", f"coduck: {injected} opens with a header; give the fields with the options, and the title and text in {injected}\n")
    assert [sf.outcome(result) for result in [*commands, made[0]]] == [refused] * 4
    assert [(answer.status, answer.json) for answer in [*answers, made[1]]] == [(400, {"error": "the text opens with a header"})] * 4
    assert sf.main(path) == before


def test_dropping_the_last_field_keeps_an_empty_header_before_three_hyphens_in_the_text(coduck, isolated, tmp_path):
    body = f"{F}\norigin: https://body.example\n{F}\n# P\n"
    sf.seed(isolated, {"products/1-p.md": f"{F}\norigin: https://old.example\n{F}\n" + body})
    path = sf.state_path(isolated)

    dropped = coduck(tmp_path, "product", "unset", "1", "origin")
    shown = coduck(tmp_path, "product", "show", "1")
    problems = coduck(tmp_path, "state", "problems")

    assert sf.outcome(dropped) == (0, "origin of product 1-p: none\n", "")
    assert sf.file_at(path, "products/1-p.md") == f"{F}\n{F}\n" + body
    assert shown.out.split("\n")[:2] == ["product 1-p: P", "issues: 0 open, 0 closed"]
    assert problems.status == 0


def test_a_new_issue_that_a_holder_names_already_keeps_its_place_there(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"projects/1-q.md": sf.project("Q", issues=["10-x"]), "projects/2-r.md": sf.project("R"), "issues/9-y.md": sf.issue("Y", children=["10-x"])})
    path = sf.state_path(isolated)
    holders = {name: sf.file_at(path, name) for name in ("projects/1-q.md", "issues/9-y.md")}

    made = coduck(tmp_path, "issue", "new", "-i", "1", "-i", "2", "-c", "9", "-t", "X")
    problems = coduck(tmp_path, "state", "problems")

    assert sf.outcome(made) == (0, "created issue 10-x, proposed, in project 1-q, in project 2-r, a part of issue 9-y\n", "")
    assert sf.changes(path, sf.MAIN) == {"issues/10-x.md": "A", "projects/2-r.md": "M"}
    assert {name: sf.file_at(path, name) for name in holders} == holders
    assert sf.file_at(path, "projects/2-r.md") == sf.project("R", issues=["10-x"])
    assert problems.status == 0


def test_a_file_keeps_its_windows_line_ends(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X")})
    path = sf.state_path(isolated)
    report = tmp_path / "report.md"
    report.write_bytes(b"# A report\r\n\r\nIts text.\r\n")
    text = tmp_path / "text.md"
    text.write_bytes(b"Line one.\r\nLine two.\r\n")

    results = [
        coduck(tmp_path, "issue", "new", "-p", "1", report),
        coduck(tmp_path, "issue", "new", "-p", "1", "-", input="# From the input\r\n\r\nIts text.\r\n"),
        coduck(tmp_path, "issue", "text", "19", text),
    ]
    files = sf.files_at(path)

    assert [sf.outcome(result) for result in results] == [
        (0, "created issue 20-a-report, inbox\n", ""),
        (0, "created issue 21-from-the-input, inbox\n", ""),
        (0, "issue 19-x has a new text\n", ""),
    ]
    assert files["issues/20-a-report.md"] == f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# A report\r\n\r\nIts text.\r\n"
    assert files["issues/21-from-the-input.md"] == f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\n# From the input\r\n\r\nIts text.\r\n"
    assert files["issues/19-x.md"] == sf.issue("X") + "\nLine one.\r\nLine two.\r\n"


def test_an_empty_folder_with_the_name_of_a_file_is_a_problem_and_its_name_is_passed_over(coduck, server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-x.md": cases.EmptyFolder()})
    path = sf.state_path(isolated)

    problems = coduck(tmp_path, "state", "problems")
    made = coduck(tmp_path, "issue", "new", "-p", "1", "-t", "X")
    answer = server.post("/api/issues", {"title": "X", "product": "1-coduck"})

    assert sf.outcome(problems) == (1, "issues/1-x.md/: a folder inside issues/, which holds files alone; CoDuck reads nothing in it\n", "")
    assert sf.outcome(made) == (0, "created issue 2-x, inbox\n", "")
    assert (answer.status, answer.json["name"]) == (200, "3-x")
    assert sorted(name for name in sf.files_at(path) if name.startswith("issues/")) == ["issues/2-x.md", "issues/3-x.md"]


def test_an_item_a_header_cannot_hold_is_named_and_only_its_removal_rewrites_the_list(coduck, server, isolated, tmp_path):
    holder = f"{F}\nproduct: 1-coduck\nstate: inbox\nchildren:\n  - 13-a\r\n  - 14-b\n{F}\n# X\n"
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": holder} | {f"issues/{name}.md": sf.issue(name) for name in ("13-a", "14-b", "15-c")})
    path = sf.state_path(isolated)
    before = sf.main(path)
    words = "issue 19-x holds '13-a\\r' in children, on line 5 of issues/19-x.md, and CoDuck cannot write such an item into a header; the list changes only by taking that item out"

    refused = [
        coduck(tmp_path, "issue", "add", "19", "children", "15"),
        coduck(tmp_path, "issue", "remove", "19", "children", "14"),
        coduck(tmp_path, "issue", "move", "19", "children", "13-a\r"),
        coduck(tmp_path, "issue", "new", "-c", "19", "-t", "Y"),
    ]
    answer = server.post("/api/issues/19-x/children", {"add": ["15-c"]})
    refused_main = sf.main(path)
    taken_out = coduck(tmp_path, "issue", "remove", "19", "children", "13-a\r")

    assert [sf.outcome(result) for result in refused] == [(1, "", f"coduck: {words}\n")] * 4
    assert (answer.status, answer.json) == (409, {"error": words})
    assert refused_main == before
    assert sf.outcome(taken_out) == (0, "children of issue 19-x: 14-b\n", "")
    assert sf.file_at(path, "issues/19-x.md") == sf.issue("X", children=["14-b"])
    assert sf.subjects(path)[0] == "remove '13-a\\r' from children of issue 19-x"


def test_a_name_or_label_with_a_control_character_is_changed_as_written_and_shown_in_the_subject(coduck, server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/19-x.md": sf.issue("X", labels=["bell\a"], children=["bad\tname", "13-a"], blocked_by=["tab\there"]), "issues/13-a.md": sf.issue("A")})
    path = sf.state_path(isolated)

    results = [
        coduck(tmp_path, "issue", "move", "19", "children", "bad\tname"),
        coduck(tmp_path, "issue", "remove", "19", "children", "bad\tname"),
        coduck(tmp_path, "issue", "remove", "19", "labels", "bell\a"),
    ]
    answer = server.post("/api/issues/19-x/blocked-by", {"remove": ["tab\there"]})

    assert [sf.outcome(result) for result in results] == [(0, "children of issue 19-x: 13-a, bad\tname\n", ""), (0, "children of issue 19-x: 13-a\n", ""), (0, "labels of issue 19-x: none\n", "")]
    assert (answer.status, answer.json["items"]) == (200, [])
    assert sf.subjects(path)[:4] == [
        "remove 'tab\\there' from blocked-by of issue 19-x",
        "remove 'bell\\x07' from labels of issue 19-x",
        "remove 'bad\\tname' from children of issue 19-x",
        "move 'bad\\tname' in children of issue 19-x",
    ]
    assert sf.file_at(path, "issues/19-x.md") == sf.issue("X", children=["13-a"])


def test_a_board_deeper_than_the_command_prints_as_json_is_refused_and_the_route_answers_it(coduck, server, isolated, tmp_path):
    chain = {f"issues/{n}-c.md": sf.issue(f"C {n}", children=[f"{n + 1}-c"] if n < 600 else None) for n in range(1, 601)}
    sf.seed(isolated, sf.PRODUCTS | chain | {"projects/1-q.md": sf.project("Q", issues=["1-c"])})

    project = coduck(tmp_path, "project", "show", "-j", "1")
    issue = coduck(tmp_path, "issue", "show", "-j", "1")
    lines = coduck(tmp_path, "project", "show", "1")
    answer = server.get("/api/projects/1-q")

    deeper = "nests deeper than the command prints as JSON; the server may answer it at"
    assert sf.outcome(project) == (1, "", f"coduck: the board of project 1-q {deeper} /api/projects/1-q\n")
    assert sf.outcome(issue) == (1, "", f"coduck: the board of issue 1-c {deeper} /api/issues/1-c\n")
    assert (lines.status, len(sf.block(lines.out, "board:"))) == (0, 600)
    assert answer.status == 200


def test_the_version_is_refused_where_a_read_is(server, isolated):
    path = sf.state_path(isolated)
    g.init_bare(path)
    no_main = server.get("/api/state/version")
    shutil.rmtree(path)
    sf.seed(isolated, sf.PRODUCTS, format=None)
    no_format = server.get("/api/state/version")
    shutil.rmtree(path)
    sf.seed(isolated, sf.PRODUCTS, format="2\n")
    newer = server.get("/api/state/version")

    assert [(answer.status, answer.json) for answer in (no_main, no_format, newer)] == [
        (409, {"error": f"the state repository {path} has no branch main"}),
        (409, {"error": f"the state repository {path} holds no file format, so CoDuck cannot tell its format and reads and writes nothing there"}),
        (409, {"error": f"the state repository {path} is in format 2, written by a newer CoDuck; this version reads and writes format 1 alone"}),
    ]


def test_a_board_deeper_than_the_server_writes_as_json_is_refused_in_words(server, isolated):
    chain = {f"issues/{n}-c.md": sf.issue(f"C {n}", children=[f"{n + 1}-c"] if n < 5000 else None) for n in range(1, 5001)}
    sf.seed(isolated, sf.PRODUCTS | chain | {"projects/1-q.md": sf.project("Q", issues=["1-c"])})

    answer = server.get("/api/projects/1-q")

    assert (answer.status, answer.json) == (409, {"error": "the board of project 1-q nests deeper than the server writes JSON"})


def test_new_without_a_title_and_without_a_file_is_a_usage_error(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)

    neither = coduck(tmp_path, "issue", "new", "-p", "1")

    assert (neither.status, neither.out) == (2, "")
    assert "give the title with -t, or a FILE whose first heading of level one is the title" in neither.err


def test_a_text_brings_no_title_line_into_a_file_that_has_none(coduck, server, isolated, note, tmp_path):
    untitled = {
        "products/3-bare.md": "",
        "issues/19-x.md": f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\nWords only.\n",
        "projects/1-p.md": f"{F}\nproduct: 1-coduck\nstate: open\n{F}\nA brief.\n",
    }
    sf.seed(isolated, sf.PRODUCTS | untitled)
    path = sf.state_path(isolated)
    before = sf.main(path)
    things = [("product", "products", "3", "3-bare"), ("issue", "issues", "19", "19-x"), ("project", "projects", "1", "1-p")]
    # A heading that gives the title the file shows already, its name, and an empty one.
    texts = {name: [f"Intro.\n\n# {name}\n\nRest.\n", "Intro.\n\n#\n\nRest.\n"] for _, _, _, name in things}

    sources = {(kind, name, text): note(text) for kind, _, _, name in things for text in texts[name]}

    commands = {(kind, name, text): coduck(tmp_path, kind, "text", given, sources[kind, name, text]) for kind, folder, given, name in things for text in texts[name]}
    answers = {(kind, name, text): server.put(f"/api/{folder}/{name}/text", {"value": text}) for kind, folder, _, name in things for text in texts[name]}

    def words(kind: str, name: str, source: object) -> str:
        return f"{source} holds a heading of level one, and {kind} {name} has no title, so it would become its title"

    assert {key: sf.outcome(result) for key, result in commands.items()} == {key: (1, "", f"coduck: {words(key[0], key[1], sources[key])}; change the title with set\n") for key in commands}
    assert {key: (answer.status, answer.json) for key, answer in answers.items()} == {key: (400, {"error": words(key[0], key[1], "the text")}) for key in answers}
    assert sf.main(path) == before


def test_writing_the_same_text_again_changes_nothing(coduck, server, isolated, note, tmp_path):
    files = {
        "products/3-bare.md": "",
        "issues/19-x.md": f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\nWords only.\n",
        "issues/20-y.md": sf.issue("Y", text="Old text."),
        "projects/1-p.md": f"{F}\nproduct: 1-coduck\nstate: open\n{F}\nA brief.\n",
        "projects/2-q.md": sf.project("Q", text="Old brief."),
    }
    sf.seed(isolated, sf.PRODUCTS | files)
    path = sf.state_path(isolated)
    untitled = ["Plain words.\n", "Words.\n\n```\n# In a fence\n```\n", "Words.\n\n## Level two\n"]
    titled = ["Words.\n\n# A second heading\n", "Words.\n\n#\n\nMore.\n"]
    writes = [("products", "3", "3-bare", text) for text in untitled] + [("products", "1", "1-coduck", text) for text in titled]
    writes += [("issues", "19", "19-x", text) for text in untitled] + [("issues", "20", "20-y", text) for text in titled]
    writes += [("projects", "1", "1-p", text) for text in untitled] + [("projects", "2", "2-q", text) for text in titled]

    unchanged = []
    for folder, given, name, text in writes:
        first = coduck(tmp_path, folder.removesuffix("s"), "text", given, note(text))
        written = sf.head(path)
        again = coduck(tmp_path, folder.removesuffix("s"), "text", given, note(text))
        answer = server.put(f"/api/{folder}/{name}/text", {"value": text})
        unchanged.append((folder, name, text, first.status, again.out == first.out, answer.status, answer.json["version"] == g.version_of(path, written), sf.main(path) == written))

    assert unchanged == [(folder, name, text, 0, True, 200, True, True) for folder, given, name, text in writes]
