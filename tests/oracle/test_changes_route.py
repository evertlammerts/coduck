"""Rule 96 for a change of many things, POST /api/changes: one commit on main for a list of changes of products,
projects and issues, all of one action, each made on what the ones before it made, or no commit at all when one of
them is refused; what it answers for each change, its subject and the form of its commit, which are those of the
single writes, a set made over the value it was read with, an undo as the inverse changes, the limits, the guards,
and another writer at the same time."""

from pathlib import Path
from typing import Any

import gitfixtures as g
import statecases as cases
import statefixtures as sf
import storedfixtures as st
from conftest import NO_HOST, REVIEWER, VERSION, rival_git

F = cases.F
PRODUCTS = sf.PRODUCTS
FOLDERS = {"issue": "issues", "project": "projects", "product": "products"}
NO_STATE = f"{F}\nproduct: 1-coduck\n{F}\n# Issue without state\n"
UNREADABLE = "issue i1-no-state cannot be changed while its header cannot be read: issues/i1-no-state.md:1: the header has no state"
ONE_ACTION = "a change of many things is one action"
LIMITS = "a change of many things takes changes, a list of 1 to 500 changes"
MOST = 500
# How many of the changes that wrote the subject of a commit names before it counts the rest.
NAMED = 10
TRAILERS = f"Role: reviewer\nCoduck: {VERSION}\n"
SEED = PRODUCTS | {
    "projects/1-p.md": sf.project("The page", labels=["planning"], issues=["1-a", "2-b"], text="The brief."),
    "issues/1-a.md": sf.issue("A", labels=["defect"], text="The text of A."),
    "issues/2-b.md": sf.issue("B", state="todo"),
    "issues/3-c.md": sf.issue("C", children=["1-a"]),
    "issues/4-d.md": sf.issue("D"),
    "issues/i1-no-state.md": NO_STATE,
}


def seeded(isolated, files=SEED) -> Path:
    sf.seed(isolated, files)
    return sf.state_path(isolated)


def newest(path: Path) -> g.Commit:
    return g.commit_info(path, sf.MAIN)


def subject(commit: g.Commit) -> str:
    return commit.message.split("\n", 1)[0]


def outcome(answer) -> tuple[int, Any]:
    return answer.status, answer.json


def file_of(change: dict) -> str:
    return f"{FOLDERS[change['kind']]}/{change['name']}.md"


def single(change: dict) -> tuple[str, str, dict]:
    """The single write that makes what one change of a batch makes: the same body at the route of its thing and
    field."""
    route = f"/api/{FOLDERS[change['kind']]}/{change['name']}"
    if "set" in change:
        return "PUT", f"{route}/{change['set']}", {key: change[key] for key in ("value", "over") if key in change}
    return "POST", f"{route}/{change['field']}", {key: value for key, value in change.items() if key in ("add", "remove", "move", "before")}


def test_a_batch_is_one_commit(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)
    files_before = sf.files_at(path)

    answer = server.changes([sf.set_change("issue", "1-a", "state", "todo"), sf.set_change("issue", "2-b", "state", "in progress"), sf.set_change("project", "1-p", "state", "closed")])
    commit = newest(path)

    assert outcome(answer) == (200, {"version": g.version_of(path, commit.sha), "results": [{"value": "todo", "wrote": True}, {"value": "in progress", "wrote": True}, {"value": "closed", "wrote": True}]})
    assert commit.parents == [before]
    assert sf.changes(path, commit.sha) == {"issues/1-a.md": "M", "issues/2-b.md": "M", "projects/1-p.md": "M"}
    assert sf.files_at(path) == files_before | {
        "issues/1-a.md": sf.issue("A", state="todo", labels=["defect"], text="The text of A."),
        "issues/2-b.md": sf.issue("B", state="in progress"),
        "projects/1-p.md": sf.project("The page", state="closed", labels=["planning"], issues=["1-a", "2-b"], text="The brief."),
    }


def test_set_takes_the_titles_states_products_and_texts_of_issues_and_projects(server, isolated):
    path = seeded(isolated)
    files_before = sf.files_at(path)
    changes = [
        sf.set_change("issue", "1-a", "title", "A, renamed"),
        sf.set_change("issue", "1-a", "product", "2-coducks-page"),
        sf.set_change("issue", "1-a", "text", "A new text."),
        sf.set_change("issue", "2-b", "state", "complete"),
        sf.set_change("project", "1-p", "title", "The page, renamed"),
        sf.set_change("project", "1-p", "product", "2-coducks-page"),
        sf.set_change("project", "1-p", "text", "A new brief."),
        sf.set_change("project", "1-p", "state", "closed"),
    ]

    answer = server.changes(changes)
    commit = newest(path)

    assert outcome(answer) == (200, {"version": g.version_of(path, commit.sha), "results": [{"value": change["value"], "wrote": True} for change in changes]})
    assert subject(commit) == (
        "set title of issue 1-a; set product of issue 1-a to 2-coducks-page; set text of issue 1-a; set state of issue 2-b to complete; "
        "set title of project 1-p; set product of project 1-p to 2-coducks-page; set text of project 1-p; set state of project 1-p to closed"
    )
    assert sf.files_at(path) == files_before | {
        "issues/1-a.md": sf.issue("A, renamed", product="2-coducks-page", labels=["defect"], text="A new text."),
        "issues/2-b.md": sf.issue("B", state="complete"),
        "projects/1-p.md": sf.project("The page, renamed", product="2-coducks-page", state="closed", labels=["planning"], issues=["1-a", "2-b"], text="A new brief."),
    }


def test_add_puts_items_into_the_lists_of_issues_and_projects(server, isolated):
    path = seeded(isolated)
    files_before = sf.files_at(path)

    answer = server.changes(
        [
            sf.add_change("issue", "1-a", "labels", ["crash", "slow page"]),
            sf.add_change("issue", "3-c", "children", ["2-b"]),
            sf.add_change("issue", "3-c", "children", ["4-d"], before="1-a"),
            sf.add_change("issue", "2-b", "blocked-by", ["4-d"]),
            sf.add_change("issue", "2-b", "pull-requests", ["example/coduck#12"]),
            sf.add_change("project", "1-p", "issues", ["3-c"], before="2-b"),
            sf.add_change("project", "1-p", "labels", ["page"]),
        ]
    )
    commit = newest(path)

    assert outcome(answer) == (
        200,
        {
            "version": g.version_of(path, commit.sha),
            "results": [
                {"was": ["defect"], "items": ["defect", "crash", "slow page"], "wrote": True},
                {"was": ["1-a"], "items": ["1-a", "2-b"], "wrote": True},
                {"was": ["1-a", "2-b"], "items": ["4-d", "1-a", "2-b"], "wrote": True},
                {"was": [], "items": ["4-d"], "wrote": True},
                {"was": [], "items": ["example/coduck#12"], "wrote": True},
                {"was": ["1-a", "2-b"], "items": ["1-a", "3-c", "2-b"], "wrote": True},
                {"was": ["planning"], "items": ["planning", "page"], "wrote": True},
            ],
        },
    )
    assert subject(commit) == (
        "add crash, slow page to labels of issue 1-a; add 2-b to children of issue 3-c; add 4-d to children of issue 3-c; add 4-d to blocked-by of issue 2-b; "
        "add example/coduck#12 to pull-requests of issue 2-b; add 3-c to issues of project 1-p; add page to labels of project 1-p"
    )
    assert sf.files_at(path) == files_before | {
        "issues/1-a.md": sf.issue("A", labels=["defect", "crash", "slow page"], text="The text of A."),
        "issues/2-b.md": sf.issue("B", state="todo", blocked_by=["4-d"], pull_requests=["example/coduck#12"]),
        "issues/3-c.md": sf.issue("C", children=["4-d", "1-a", "2-b"]),
        "projects/1-p.md": sf.project("The page", labels=["planning", "page"], issues=["1-a", "3-c", "2-b"], text="The brief."),
    }


REMOVING = PRODUCTS | {
    "projects/1-p.md": sf.project("The page", labels=["planning", "page"], issues=["1-a", "98-lost", "2-b"]),
    "issues/1-a.md": sf.issue("A", labels=["defect", "crash"], children=["2-b", "99-gone"], blocked_by=["3-c"], pull_requests=["example/coduck#1", "example/coduck#2"]),
    "issues/2-b.md": sf.issue("B"),
    "issues/3-c.md": sf.issue("C", state="todo"),
}


def test_remove_takes_items_out_as_they_are_written(server, isolated):
    path = seeded(isolated, REMOVING)
    files_before = sf.files_at(path)

    answer = server.changes(
        [
            sf.remove_change("issue", "1-a", "labels", ["crash"]),
            sf.remove_change("issue", "1-a", "children", ["99-gone"]),
            sf.remove_change("issue", "1-a", "blocked-by", ["3-c"]),
            sf.remove_change("issue", "1-a", "pull-requests", ["example/coduck#1"]),
            sf.remove_change("project", "1-p", "issues", ["98-lost", "2-b"]),
            sf.remove_change("project", "1-p", "labels", ["planning", "page"]),
        ]
    )
    commit = newest(path)

    assert outcome(answer) == (
        200,
        {
            "version": g.version_of(path, commit.sha),
            "results": [
                {"was": ["defect", "crash"], "items": ["defect"], "wrote": True},
                {"was": ["2-b", "99-gone"], "items": ["2-b"], "wrote": True},
                {"was": ["3-c"], "items": [], "wrote": True},
                {"was": ["example/coduck#1", "example/coduck#2"], "items": ["example/coduck#2"], "wrote": True},
                {"was": ["1-a", "98-lost", "2-b"], "items": ["1-a"], "wrote": True},
                {"was": ["planning", "page"], "items": [], "wrote": True},
            ],
        },
    )
    assert subject(commit) == (
        "remove crash from labels of issue 1-a; remove 99-gone from children of issue 1-a; remove 3-c from blocked-by of issue 1-a; "
        "remove example/coduck#1 from pull-requests of issue 1-a; remove 98-lost, 2-b from issues of project 1-p; remove planning, page from labels of project 1-p"
    )
    assert sf.changes(path, commit.sha) == {"issues/1-a.md": "M", "projects/1-p.md": "M"}
    assert sf.files_at(path) == files_before | {
        "issues/1-a.md": sf.issue("A", labels=["defect"], children=["2-b"], pull_requests=["example/coduck#2"]),
        "projects/1-p.md": sf.project("The page", issues=["1-a"]),
    }


MOVING = PRODUCTS | {
    "projects/1-p.md": sf.project("The board", issues=["1-a", "2-b", "3-c", "4-d"]),
    "issues/1-a.md": sf.issue("A"),
    "issues/2-b.md": sf.issue("B"),
    "issues/3-c.md": sf.issue("C"),
    "issues/4-d.md": sf.issue("D"),
    "issues/5-e.md": sf.issue("E", children=["1-a", "2-b", "4-d"]),
}


def test_move_reorders_children_and_the_issues_of_a_project(server, isolated):
    path = seeded(isolated, MOVING)
    files_before = sf.files_at(path)

    answer = server.changes(
        [
            sf.move_change("project", "1-p", "issues", "4-d", before="1-a"),
            sf.move_change("project", "1-p", "issues", "3-c", before="1-a"),
            sf.move_change("issue", "5-e", "children", "1-a"),
        ]
    )
    commit = newest(path)

    assert outcome(answer) == (
        200,
        {
            "version": g.version_of(path, commit.sha),
            "results": [
                {"was": ["1-a", "2-b", "3-c", "4-d"], "items": ["4-d", "1-a", "2-b", "3-c"], "wrote": True},
                {"was": ["4-d", "1-a", "2-b", "3-c"], "items": ["4-d", "3-c", "1-a", "2-b"], "wrote": True},
                {"was": ["1-a", "2-b", "4-d"], "items": ["2-b", "4-d", "1-a"], "wrote": True},
            ],
        },
    )
    assert subject(commit) == "move 4-d in issues of project 1-p; move 3-c in issues of project 1-p; move 1-a in children of issue 5-e"
    assert sf.files_at(path) == files_before | {
        "projects/1-p.md": sf.project("The board", issues=["4-d", "3-c", "1-a", "2-b"]),
        "issues/5-e.md": sf.issue("E", children=["2-b", "4-d", "1-a"]),
    }


def test_a_batch_changes_products_too(server, isolated):
    path = seeded(isolated, PRODUCTS | {"products/3-p.md": sf.product("P", origin="https://example.test/p", labels=["defect"], text="The engine."), "products/4-q.md": sf.product("Q")})
    files_before = sf.files_at(path)

    sets = server.changes(
        [
            sf.set_change("product", "3-p", "origin", None),
            sf.set_change("product", "4-q", "origin", "https://example.test/q"),
            sf.set_change("product", "3-p", "title", "P, renamed", over="P"),
            sf.set_change("product", "3-p", "text", "A new engine.", over="The engine."),
        ]
    )
    set_commit = newest(path)
    adds = server.changes([sf.add_change("product", "3-p", "labels", ["crash"]), sf.add_change("product", "4-q", "labels", ["page", "crash"])])
    removes = server.changes([sf.remove_change("product", "3-p", "labels", ["defect"])])

    assert outcome(sets) == (
        200,
        {"version": g.version_of(path, set_commit.sha), "results": [{"value": None, "wrote": True}, {"value": "https://example.test/q", "wrote": True}, {"value": "P, renamed", "wrote": True}, {"value": "A new engine.", "wrote": True}]},
    )
    assert subject(set_commit) == "remove origin of product 3-p; set origin of product 4-q to https://example.test/q; set title of product 3-p; set text of product 3-p"
    assert [outcome(answer)[0] for answer in (adds, removes)] == [200, 200]
    assert [answer.json["results"] for answer in (adds, removes)] == [
        [{"was": ["defect"], "items": ["defect", "crash"], "wrote": True}, {"was": [], "items": ["page", "crash"], "wrote": True}],
        [{"was": ["defect", "crash"], "items": ["crash"], "wrote": True}],
    ]
    assert sf.subjects(path)[:2] == ["remove defect from labels of product 3-p", "add crash to labels of product 3-p; add page, crash to labels of product 4-q"]
    assert sf.files_at(path) == files_before | {
        "products/3-p.md": sf.product("P, renamed", labels=["crash"], text="A new engine."),
        "products/4-q.md": sf.product("Q", origin="https://example.test/q", labels=["page", "crash"]),
    }


def test_a_change_sees_what_the_changes_before_it_made(server, isolated):
    path = seeded(isolated)

    sets = server.changes(
        [
            sf.set_change("issue", "1-a", "state", "todo", over="inbox"),
            sf.set_change("issue", "1-a", "state", "in progress", over="todo"),
            sf.set_change("issue", "1-a", "title", "A, renamed"),
            sf.set_change("issue", "1-a", "text", "Its new text."),
        ]
    )
    set_commit = newest(path)
    adds = server.changes([sf.add_change("issue", "1-a", "labels", ["crash"]), sf.add_change("issue", "1-a", "labels", ["crash", "slow page"]), sf.add_change("issue", "1-a", "labels", ["crash"])])
    add_commit = newest(path)
    removes = server.changes([sf.remove_change("issue", "1-a", "labels", ["defect"]), sf.remove_change("issue", "1-a", "labels", ["defect"])])

    assert outcome(sets) == (
        200,
        {"version": g.version_of(path, set_commit.sha), "results": [{"value": "todo", "wrote": True}, {"value": "in progress", "wrote": True}, {"value": "A, renamed", "wrote": True}, {"value": "Its new text.", "wrote": True}]},
    )
    assert sf.changes(path, set_commit.sha) == {"issues/1-a.md": "M"}
    assert subject(set_commit) == "set state of issue 1-a to todo; set state of issue 1-a to in progress; set title of issue 1-a; set text of issue 1-a"
    assert outcome(adds) == (
        200,
        {
            "version": g.version_of(path, add_commit.sha),
            "results": [
                {"was": ["defect"], "items": ["defect", "crash"], "wrote": True},
                {"was": ["defect", "crash"], "items": ["defect", "crash", "slow page"], "wrote": True},
                {"was": ["defect", "crash", "slow page"], "items": ["defect", "crash", "slow page"], "wrote": False},
            ],
        },
    )
    assert add_commit.parents == [set_commit.sha]
    assert subject(add_commit) == "add crash to labels of issue 1-a; add slow page to labels of issue 1-a"
    assert outcome(removes) == (409, {"error": "issue 1-a: defect is not among the labels of issue 1-a", "change": 1})
    assert sf.main(path) == add_commit.sha
    assert sf.file_at(path, "issues/1-a.md") == sf.issue("A, renamed", state="in progress", labels=["defect", "crash", "slow page"], text="Its new text.")


def test_nothing_writes_nothing(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)

    sets = server.changes(
        [
            sf.set_change("issue", "1-a", "state", "inbox"),
            sf.set_change("issue", "2-b", "title", "B"),
            sf.set_change("project", "1-p", "text", "The brief."),
            sf.set_change("issue", "1-a", "state", "inbox", over="todo"),
        ]
    )
    adds = server.changes([sf.add_change("issue", "1-a", "labels", ["defect"]), sf.add_change("project", "1-p", "issues", ["2-b"]), sf.add_change("issue", "3-c", "children", ["1-a"])])
    moves = server.changes([sf.move_change("project", "1-p", "issues", "2-b"), sf.move_change("project", "1-p", "issues", "1-a", before="2-b")])

    assert outcome(sets) == (200, {"version": before, "results": [{"value": "inbox", "wrote": False}, {"value": "B", "wrote": False}, {"value": "The brief.", "wrote": False}, {"value": "inbox", "wrote": False}]})
    assert outcome(adds) == (
        200,
        {"version": before, "results": [{"was": ["defect"], "items": ["defect"], "wrote": False}, {"was": ["1-a", "2-b"], "items": ["1-a", "2-b"], "wrote": False}, {"was": ["1-a"], "items": ["1-a"], "wrote": False}]},
    )
    assert outcome(moves) == (200, {"version": before, "results": [{"was": ["1-a", "2-b"], "items": ["1-a", "2-b"], "wrote": False}] * 2})
    assert sf.main(path) == before
    assert len(sf.log(path)) == 1


def test_the_subject(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)

    answer = server.changes(
        [
            sf.set_change("issue", "1-a", "state", "todo"),
            sf.set_change("issue", "2-b", "state", "todo"),
            sf.set_change("project", "1-p", "state", "closed"),
            sf.set_change("issue", "3-c", "title", "C, renamed"),
        ]
    )
    batch = newest(path)
    alone = server.put("/api/issues/4-d/state", {"value": "todo"})
    one = newest(path)

    assert outcome(answer) == (
        200,
        {"version": g.version_of(path, batch.sha), "results": [{"value": "todo", "wrote": True}, {"value": "todo", "wrote": False}, {"value": "closed", "wrote": True}, {"value": "C, renamed", "wrote": True}]},
    )
    assert batch.parents == [before]
    assert st.without_action(batch.message) == f"set state of issue 1-a to todo; set state of project 1-p to closed; set title of issue 3-c\n\n{TRAILERS}"
    assert sf.changes(path, batch.sha) == {"issues/1-a.md": "M", "projects/1-p.md": "M", "issues/3-c.md": "M"}
    assert alone.status == 200
    assert st.without_action(one.message) == f"set state of issue 4-d to todo\n\n{TRAILERS}"
    assert (batch.author_name, batch.author_email, batch.committer_name, st.without_action_trailer(g.trailers(path, batch.sha))) == (REVIEWER, "", REVIEWER, ["Role: reviewer", f"Coduck: {VERSION}"])
    assert (one.author_name, one.author_email, one.committer_name, st.without_action_trailer(g.trailers(path, one.sha))) == (REVIEWER, "", REVIEWER, ["Role: reviewer", f"Coduck: {VERSION}"])


def test_a_subject_of_more_than_ten_changes_names_the_first_ten_and_counts_the_rest(server, isolated):
    path = seeded(isolated, PRODUCTS | {f"issues/{n}-i.md": sf.issue(f"Issue {n}") for n in range(1, 14)})

    ten = server.changes([sf.set_change("issue", "1-i", "state", "inbox")] + [sf.set_change("issue", f"{n}-i", "state", "todo") for n in range(2, 12)])
    of_ten = newest(path)
    twelve = server.changes([sf.set_change("issue", f"{n}-i", "state", "paused") for n in range(2, 14)])
    of_twelve = newest(path)

    assert ten.status == 200, ten.body
    assert [result["wrote"] for result in ten.json["results"]] == [False] + [True] * 10
    assert st.without_action(of_ten.message) == "; ".join(f"set state of issue {n}-i to todo" for n in range(2, 12)) + f"\n\n{TRAILERS}"
    assert twelve.status == 200, twelve.body
    assert st.without_action(of_twelve.message) == "; ".join(f"set state of issue {n}-i to paused" for n in range(2, 2 + NAMED)) + f"; and 2 more\n\n{TRAILERS}"
    assert len(sf.changes(path, of_twelve.sha)) == 12


def test_a_batch_holds_one_to_500_changes(server, isolated):
    path = seeded(isolated, PRODUCTS | {f"issues/{n}-i.md": sf.issue(f"Issue {n}") for n in range(1, MOST + 1)})
    before = sf.main(path)
    one = sf.set_change("issue", "1-i", "state", "todo")

    refused = [
        server.post("/api/changes", {"changes": []}),
        server.post("/api/changes", {"changes": [one] * (MOST + 1)}),
        server.post("/api/changes", {}),
        server.post("/api/changes", {"changes": one}),
        server.post("/api/changes", {"changes": None}),
        server.post("/api/changes", {"changes": [one], "message": "Triage the inbox"}),
    ]
    not_an_object = server.post("/api/changes", [one])
    after_the_refusals = sf.main(path)
    most = server.changes([sf.set_change("issue", f"{n}-i", "state", "todo") for n in range(1, MOST + 1)])
    commit = newest(path)

    assert [outcome(answer) for answer in refused] == [(400, {"error": LIMITS})] * len(refused)
    assert outcome(not_an_object) == (400, {"error": "the request body must be a JSON object"})
    assert after_the_refusals == before
    assert outcome(most) == (200, {"version": g.version_of(path, commit.sha), "results": [{"value": "todo", "wrote": True}] * MOST})
    assert commit.parents == [before]
    assert len(sf.changes(path, commit.sha)) == MOST
    assert st.without_action(commit.message) == "; ".join(f"set state of issue {n}-i to todo" for n in range(1, NAMED + 1)) + f"; and {MOST - NAMED} more\n\n{TRAILERS}"


def test_mixed_actions_are_refused(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)
    change = {
        "set": sf.set_change("issue", "1-a", "state", "todo"),
        "add": sf.add_change("issue", "1-a", "labels", ["crash"]),
        "remove": sf.remove_change("issue", "1-a", "labels", ["defect"]),
        "move": sf.move_change("project", "1-p", "issues", "1-a"),
        "origin taken away": sf.set_change("product", "1-coduck", "origin", None),
    }
    mixed = [("set", "add"), ("add", "remove"), ("remove", "move"), ("move", "set"), ("set", "set", "remove"), ("add", "move", "add"), ("origin taken away", "remove")]

    answers = [server.changes([change[word] for word in words]) for words in mixed]

    assert [outcome(answer) for answer in answers] == [(400, {"error": ONE_ACTION})] * len(mixed)
    assert sf.main(path) == before


def test_one_refusal_refuses_all(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)
    refs_before = g.refs(path)
    files_before = sf.files_at(path)
    crash = sf.add_change("issue", "1-a", "labels", ["crash"])
    todo = sf.set_change("issue", "1-a", "state", "todo")
    batches = [
        [crash, sf.add_change("issue", "3-c", "children", ["2-b"], before="4-d"), sf.add_change("issue", "3-c", "children", ["99"])],
        [crash, sf.add_change("project", "1-p", "issues", ["99"]), sf.add_change("issue", "i1-no-state", "labels", ["crash"])],
        [todo, sf.set_change("issue", "2-b", "state", "paused"), sf.set_change("issue", "i1-no-state", "state", "todo")],
        [todo, sf.set_change("issue", "99", "state", "todo"), sf.set_change("issue", "2-b", "state", "done")],
        [sf.remove_change("issue", "1-a", "labels", ["defect"]), sf.remove_change("issue", "2-b", "labels", ["defect"])],
        [sf.move_change("project", "1-p", "issues", "2-b", before="1-a"), sf.move_change("project", "1-p", "issues", "3-c")],
    ]

    answers = [server.changes(changes) for changes in batches]

    assert [outcome(answer) for answer in answers] == [
        (409, {"error": "issue 3-c: 4-d is not among the children of issue 3-c", "change": 1}),
        (404, {"error": "project 1-p: there is no issue 99", "change": 1}),
        (409, {"error": f"issue i1-no-state: {UNREADABLE}", "change": 2}),
        # The values of every change are checked before main is read, as a single write checks its value first.
        (400, {"error": f"issue 2-b: {cases.UNKNOWN_ISSUE_STATE}", "change": 2}),
        (409, {"error": "issue 2-b: defect is not among the labels of issue 2-b", "change": 1}),
        (409, {"error": "project 1-p: 3-c is not among the issues of project 1-p", "change": 1}),
    ]
    assert sf.main(path) == before
    assert g.refs(path) == refs_before
    assert sf.files_at(path) == files_before


VALID = sf.set_change("issue", "1-a", "state", "todo")
SHAPES = [
    "set state of issue 1-a to todo",
    ["issue", "1-a", "state", "todo"],
    {},
    {"kind": "issues", "name": "1-a", "set": "state", "value": "todo"},
    {"kind": "review", "name": "1-a", "set": "state", "value": "todo"},
    {"name": "1-a", "set": "state", "value": "todo"},
    {"kind": "issue", "set": "state", "value": "todo"},
    {"kind": "issue", "name": ["1-a"], "set": "state", "value": "todo"},
    {"kind": "issue", "name": "1-a", "set": "state"},
    {"kind": "issue", "name": "1-a", "set": "state", "value": 3},
    {"kind": "issue", "name": "1-a", "set": "state", "value": None},
    {"kind": "issue", "name": "1-a", "set": 3, "value": "todo"},
    {"kind": "issue", "name": "1-a", "set": "owner", "value": "someone"},
    {"kind": "issue", "name": "1-a", "set": "labels", "value": "crash"},
    {"kind": "project", "name": "1-p", "set": "origin", "value": "https://example.test/p"},
    {"kind": "product", "name": "1-coduck", "set": "state", "value": "open"},
    {"kind": "issue", "name": "1-a", "set": "title", "value": "Mine", "over": None},
    {"kind": "issue", "name": "1-a", "set": "title", "value": "Mine", "over": 3},
    {"kind": "issue", "name": "1-a", "set": "product", "value": "2-coducks-page", "over": "1-coduck"},
    {"kind": "product", "name": "1-coduck", "set": "origin", "value": "https://example.test/q", "over": "https://example.test/p"},
    {"kind": "issue", "name": "1-a", "set": "state", "value": "todo", "also": "this"},
    {"kind": "issue", "name": "1-a", "set": "state", "field": "state", "value": "todo"},
    {"kind": "issue", "name": "1-a", "set": "state", "value": "todo", "before": "2-b"},
    {"kind": "issue", "name": "1-a", "field": "labels"},
    {"kind": "issue", "name": "1-a", "add": ["crash"]},
    {"kind": "issue", "name": "1-a", "field": 3, "add": ["crash"]},
    {"kind": "issue", "name": "1-a", "field": "labels", "add": "crash"},
    {"kind": "issue", "name": "1-a", "field": "labels", "add": [1]},
    {"kind": "issue", "name": "1-a", "field": "labels", "add": ["crash"], "remove": ["defect"]},
    {"kind": "issue", "name": "1-a", "field": "labels", "add": ["crash"], "value": "crash"},
    {"kind": "issue", "name": "1-a", "field": "labels", "add": ["crash"], "before": "defect"},
    {"kind": "issue", "name": "1-a", "field": "labels", "move": "defect"},
    {"kind": "issue", "name": "3-c", "field": "children", "move": ["1-a"]},
    {"kind": "issue", "name": "3-c", "field": "children", "remove": ["1-a"], "before": "1-a"},
    {"kind": "issue", "name": "3-c", "field": "children", "add": ["2-b"], "before": 3},
    {"kind": "issue", "name": "1-a", "field": "owner", "add": ["someone"]},
    {"kind": "issue", "name": "1-a", "field": "state", "add": ["todo"]},
    {"kind": "product", "name": "1-coduck", "field": "issues", "add": ["1-a"]},
    {"kind": "project", "name": "1-p", "field": "children", "add": ["1-a"]},
    {"kind": "issue", "title": "A new issue", "product": "1-coduck"},
]


def test_a_change_of_a_shape_the_route_does_not_know_is_refused(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)

    alone = [server.changes([shape]) for shape in SHAPES]
    second = server.changes([VALID, {"kind": "issue", "name": "2-b", "set": "state", "value": 3}])

    assert [(answer.status, sorted(answer.json or {}), (answer.json or {}).get("change")) for answer in alone] == [(400, ["change", "error"], 0)] * len(SHAPES)
    assert [shape for shape, answer in zip(SHAPES, alone, strict=True) if not isinstance(answer.json["error"], str)] == []
    assert (second.status, sorted(second.json), second.json["change"]) == (400, ["change", "error"], 1)
    assert sf.main(path) == before


def test_a_set_may_name_the_value_it_was_made_over(server, isolated):
    path = seeded(isolated)
    moved = sf.hand_commit(path, {"issues/2-b.md": sf.issue("B by hand", state="paused", text="A text by hand.")})
    stale = [
        [sf.set_change("issue", "1-a", "state", "todo", over="inbox"), sf.set_change("issue", "2-b", "title", "B, mine", over="B")],
        [sf.set_change("issue", "2-b", "text", "My text.", over="")],
        [sf.set_change("project", "1-p", "text", "My brief.", over="The brief."), sf.set_change("issue", "2-b", "state", "todo", over="todo")],
        [sf.set_change("project", "1-p", "title", "Mine", over="The board")],
    ]

    refused = [server.changes(changes) for changes in stale]
    after_the_refusals = sf.main(path)
    over_the_stored = server.changes(
        [
            sf.set_change("issue", "1-a", "state", "todo", over="inbox"),
            sf.set_change("issue", "2-b", "title", "B, mine", over="B by hand"),
            sf.set_change("issue", "2-b", "text", "My text.", over="A text by hand."),
            sf.set_change("issue", "2-b", "state", "todo", over="paused"),
            sf.set_change("project", "1-p", "text", "My brief.", over="The brief."),
        ]
    )
    written = newest(path)
    the_same = server.changes([sf.set_change("issue", "2-b", "state", "todo", over="complete")])

    assert [outcome(answer) for answer in refused] == [
        (409, {"error": "issue 2-b: issue 2-b has another title since it was opened", "value": "B by hand", "change": 1}),
        (409, {"error": "issue 2-b: issue 2-b has another text since it was opened", "value": "A text by hand.", "change": 0}),
        (409, {"error": "issue 2-b: issue 2-b has another state since it was read", "value": "paused", "change": 1}),
        (409, {"error": "project 1-p: project 1-p has another title since it was opened", "value": "The page", "change": 0}),
    ]
    assert after_the_refusals == moved
    assert outcome(over_the_stored) == (200, {"version": g.version_of(path, written.sha), "results": [{"value": value, "wrote": True} for value in ("todo", "B, mine", "My text.", "todo", "My brief.")]})
    assert written.parents == [moved]
    assert outcome(the_same) == (200, {"version": g.version_of(path, written.sha), "results": [{"value": "todo", "wrote": False}]})
    assert sf.main(path) == written.sha
    assert {name: sf.file_at(path, name) for name in ("issues/1-a.md", "issues/2-b.md", "projects/1-p.md")} == {
        "issues/1-a.md": sf.issue("A", state="todo", labels=["defect"], text="The text of A."),
        "issues/2-b.md": sf.issue("B, mine", state="todo", text="My text."),
        "projects/1-p.md": sf.project("The page", labels=["planning"], issues=["1-a", "2-b"], text="My brief."),
    }


BOARD = PRODUCTS | {
    "projects/1-p.md": sf.project("The board", issues=["1-a", "2-b", "3-c"]),
    "issues/1-a.md": sf.issue("A", labels=["core"]),
    "issues/2-b.md": sf.issue("B", state="todo"),
    "issues/3-c.md": sf.issue("C", labels=["core", "p1"]),
}


def test_an_undo_is_the_batch_of_the_inverse_changes_made_over_what_the_batch_wrote(server, isolated):
    path = seeded(isolated, BOARD)
    original = sf.files_at(path)
    steps = [
        (
            [sf.set_change("issue", "1-a", "state", "todo", over="inbox"), sf.set_change("issue", "2-b", "state", "todo", over="todo"), sf.set_change("issue", "3-c", "state", "todo", over="inbox")],
            [sf.set_change("issue", "1-a", "state", "inbox", over="todo"), sf.set_change("issue", "3-c", "state", "inbox", over="todo")],
        ),
        ([sf.add_change("issue", "1-a", "labels", ["p1"]), sf.add_change("issue", "3-c", "labels", ["p1"])], [sf.remove_change("issue", "1-a", "labels", ["p1"])]),
        ([sf.remove_change("project", "1-p", "issues", ["2-b"])], [sf.add_change("project", "1-p", "issues", ["2-b"], before="3-c")]),
        ([sf.move_change("project", "1-p", "issues", "3-c", before="1-a")], [sf.move_change("project", "1-p", "issues", "3-c")]),
    ]

    done = []
    for forward, inverse in steps:
        made = server.changes(forward)
        undone = server.changes(inverse)
        done.append((made.status, [result.get("wrote") for result in (made.json or {}).get("results", [])], undone.status, sf.files_at(path) == original))
    again = server.changes([sf.set_change("issue", "1-a", "state", "todo", over="inbox")])
    by_hand = sf.hand_commit(path, {"issues/1-a.md": sf.issue("A", state="paused", labels=["core"])})
    late = server.changes([sf.set_change("issue", "1-a", "state", "inbox", over="todo")])

    assert done == [(200, [True, False, True], 200, True), (200, [True, False], 200, True), (200, [True], 200, True), (200, [True], 200, True)]
    assert again.status == 200
    assert outcome(late) == (409, {"error": "issue 1-a: issue 1-a has another state since it was read", "value": "paused", "change": 0})
    assert sf.main(path) == by_hand


EVERY_WRITE = {
    "products/1-coduck.md": sf.product("CoDuck", origin="https://example.test/coduck", labels=["defect"], text="Code reviews kept in git."),
    "products/2-coducks-page.md": sf.product("CoDuck's page"),
    "projects/1-p.md": sf.project("The page", labels=["planning"], issues=["13-a", "14-b"], text="The brief."),
    "issues/19-x.md": sf.issue("Wait never returns", labels=["defect"], children=["13-a"], text="The text."),
    "issues/13-a.md": sf.issue("A child"),
    "issues/14-b.md": sf.issue("Another child"),
    "issues/15-z.md": sf.issue("A blocker", state="in progress"),
}
WRITES = [
    sf.set_change("issue", "19-x", "state", "todo"),
    sf.set_change("issue", "19-x", "title", "Wait returns at last", over="Wait never returns"),
    sf.set_change("issue", "19-x", "product", "2-coducks-page"),
    sf.set_change("issue", "19-x", "text", "A new text.", over="The text."),
    sf.add_change("issue", "19-x", "labels", ["crash", "slow page"]),
    sf.remove_change("issue", "19-x", "labels", ["defect"]),
    sf.add_change("issue", "19-x", "children", ["14-b"], before="13-a"),
    sf.move_change("issue", "19-x", "children", "14-b"),
    sf.remove_change("issue", "19-x", "children", ["13-a"]),
    sf.add_change("issue", "19-x", "blocked-by", ["15-z"]),
    sf.add_change("issue", "19-x", "pull-requests", ["example/coduck#7"]),
    sf.set_change("project", "1-p", "state", "closed", over="open"),
    sf.set_change("project", "1-p", "title", "The page, done"),
    sf.set_change("project", "1-p", "product", "2-coducks-page"),
    sf.set_change("project", "1-p", "text", "The new brief.", over="The brief."),
    sf.add_change("project", "1-p", "issues", ["19-x"], before="14-b"),
    sf.move_change("project", "1-p", "issues", "14-b", before="13-a"),
    sf.remove_change("project", "1-p", "issues", ["13-a"]),
    sf.add_change("project", "1-p", "labels", ["page"]),
    sf.set_change("product", "1-coduck", "origin", None),
    sf.set_change("product", "1-coduck", "origin", "https://example.test/duck"),
    sf.set_change("product", "1-coduck", "title", "CoDuck, the tool", over="CoDuck"),
    sf.set_change("product", "1-coduck", "text", "Reviews kept in git.", over="Code reviews kept in git."),
    sf.add_change("product", "1-coduck", "labels", ["crash"]),
    sf.remove_change("product", "1-coduck", "labels", ["defect"]),
]


def test_a_batch_of_one_change_writes_what_its_single_write_writes(server, isolated):
    path = seeded(isolated, EVERY_WRITE)

    batched = []
    alone = []
    for change in WRITES:
        file = file_of(change)
        before = sf.file_at(path, file)
        answer = server.changes([change])
        commit = newest(path)
        results = (answer.json or {}).get("results")
        batched.append((answer.status, (answer.json or {}).get("version") == g.version_of(path, commit.sha), results, subject(commit), sf.changes(path, commit.sha), sf.file_at(path, file)))
        sf.hand_commit(path, {file: before})
        answer = server.request(*single(change))
        commit = newest(path)
        rest = {key: value for key, value in (answer.json or {}).items() if key != "version"}
        alone.append((answer.status, True, [rest | {"wrote": True}], subject(commit), {file: "M"}, sf.file_at(path, file)))

    assert batched == alone
    assert [status for status, *_ in alone] == [200] * len(WRITES)


REFUSED = [
    sf.set_change("issue", "19-x", "state", "done"),
    sf.set_change("project", "1-p", "state", "active"),
    sf.set_change("issue", "19-x", "title", " "),
    sf.add_change("issue", "19-x", "labels", [" "]),
    sf.add_change("issue", "19-x", "pull-requests", ["#136"]),
    sf.set_change("product", "1-coduck", "origin", "x y"),
    sf.set_change("issue", "19-x", "text", "# A heading\n\nText."),
    sf.set_change("issue", "i1-no-state", "state", "todo"),
    sf.remove_change("issue", "19-x", "labels", ["crash"]),
    sf.add_change("issue", "19-x", "children", ["14-b"], before="15-z"),
    sf.add_change("issue", "19-x", "children", ["99"]),
    sf.set_change("issue", "19", "state", "todo"),
    sf.set_change("issue", "19-x", "product", "99"),
    sf.set_change("issue", "19-x", "title", "Mine", over="Not its title"),
    sf.set_change("project", "1-p", "title", "Mine", over="Not its title"),
    sf.move_change("project", "1-p", "issues", "15-z"),
    sf.add_change("issue", "19-x", "blocked-by", ["98"]),
    sf.set_change("project", "1-p", "text", "Mine.", over="Another brief."),
    sf.set_change("issue", "19-x", "state", "todo", over="complete"),
]


def test_a_batch_of_one_change_is_refused_as_its_single_write_is_with_its_thing_named(server, isolated):
    path = seeded(isolated, EVERY_WRITE | {"issues/i1-no-state.md": NO_STATE})
    before = sf.main(path)

    batched = [outcome(server.changes([change])) for change in REFUSED]
    alone = [outcome(server.request(*single(change))) for change in REFUSED]

    assert batched == [
        (status, {"error": f"{change['kind']} {change['name']}: {answer['error']}", "change": 0} | ({"value": answer["value"]} if "value" in answer else {}))
        for change, (status, answer) in zip(REFUSED, alone, strict=True)
    ]
    assert [status for status, _ in alone] == [400] * 7 + [409, 409, 409, 404, 404, 404, 409, 409, 409, 404, 409, 409]
    assert sf.main(path) == before


def test_a_batch_needs_the_header_and_the_host(server, isolated):
    path = seeded(isolated)
    other = [sf.set_change("issue", "2-b", "state", "paused")]

    first = server.changes([sf.set_change("issue", "1-a", "state", "todo")])
    written = sf.main(path)
    without_the_header = server.changes(other, write_header=False)
    from_another_host = server.changes(other, host="evil.example")
    without_a_host = server.changes(other, host=NO_HOST)
    a_read = server.get("/api/changes")

    assert first.status == 200, first.body
    assert outcome(without_the_header) == (403, {"error": "a write must carry the header X-Coduck: 1"})
    assert outcome(from_another_host) == (403, {"error": "the Host header must name this server"})
    assert outcome(without_a_host) == (403, {"error": "the Host header must name this server"})
    assert outcome(a_read) == (404, {"error": "nothing at GET /api/changes"})
    assert sf.main(path) == written
    assert len(sf.log(path)) == 2


def test_a_batch_that_meets_another_writer_is_made_again_on_the_new_main(start_server, isolated, tmp_path):
    path = seeded(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B")})
    env, marker = rival_git(tmp_path, tmp_path, "issues", "add", "1-a", "labels", "defect")
    server = start_server(env)

    answer = server.changes([sf.add_change("issue", "1-a", "labels", ["crash"]), sf.add_change("issue", "2-b", "labels", ["crash"])])
    history = sf.log(path)

    # Made again on the rival's commit, the change sees the label the rival added.
    assert outcome(answer) == (200, {"version": g.version_of(path, history[0].sha), "results": [{"was": ["defect"], "items": ["defect", "crash"], "wrote": True}, {"was": [], "items": ["crash"], "wrote": True}]})
    assert marker.exists()
    assert [(commit.author_name, subject(commit)) for commit in history] == [
        (REVIEWER, "add crash to labels of issue 1-a; add crash to labels of issue 2-b"),
        ("rival-agent", "add defect to labels of issue 1-a"),
        (sf.HAND, "Bring in the files"),
    ]
    assert history[0].parents == [history[1].sha]
    assert {name: sf.file_at(path, name) for name in ("issues/1-a.md", "issues/2-b.md")} == {"issues/1-a.md": sf.issue("A", labels=["defect", "crash"]), "issues/2-b.md": sf.issue("B", labels=["crash"])}


def test_a_batch_that_meets_another_writer_is_refused_as_a_whole_when_a_value_it_was_made_over_moved(start_server, isolated, tmp_path):
    path = seeded(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B")})
    env, marker = rival_git(tmp_path, tmp_path, "issues", "set", "2-b", "state", "paused")
    server = start_server(env)

    answer = server.changes([sf.set_change("issue", "1-a", "state", "todo", over="inbox"), sf.set_change("issue", "2-b", "state", "todo", over="inbox")])
    history = sf.log(path)

    assert outcome(answer) == (409, {"error": "issue 2-b: issue 2-b has another state since it was read", "value": "paused", "change": 1})
    assert marker.exists()
    assert [commit.author_name for commit in history] == ["rival-agent", sf.HAND]
    assert {name: sf.file_at(path, name) for name in ("issues/1-a.md", "issues/2-b.md")} == {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B", state="paused")}


# ==== the list a change of a list found, and the list it was made over

ORDERED = PRODUCTS | {
    "projects/1-p.md": sf.project("The board", issues=["1-a", "2-b", "3-c"]),
    "issues/1-a.md": sf.issue("A", labels=["defect"]),
    "issues/2-b.md": sf.issue("B"),
    "issues/3-c.md": sf.issue("C"),
    "issues/4-d.md": sf.issue("D"),
}


def made_over(change: dict, items) -> dict:
    """A change of a list that names the list it was made over, as given."""
    return change | {"over": items}


def test_a_change_of_a_list_answers_the_list_it_found_and_the_list_it_left(server, isolated):
    seeded(isolated, ORDERED)

    adds = server.changes([sf.add_change("project", "1-p", "issues", ["4-d"], before="2-b"), sf.add_change("project", "1-p", "issues", ["4-d"])])
    removes = server.changes([sf.remove_change("project", "1-p", "issues", ["1-a"]), sf.remove_change("project", "1-p", "issues", ["3-c"])])
    moves = server.changes([sf.move_change("project", "1-p", "issues", "2-b", before="4-d"), sf.move_change("project", "1-p", "issues", "4-d")])
    single = server.post("/api/projects/1-p/issues", {"move": "2-b"})
    labels = server.post("/api/issues/1-a/labels", {"add": ["crash"]})

    # In a batch, was is what the changes before it made, which main may never have held.
    assert [result for answer in (adds, removes, moves) for result in answer.json["results"]] == [
        {"was": ["1-a", "2-b", "3-c"], "items": ["1-a", "4-d", "2-b", "3-c"], "wrote": True},
        {"was": ["1-a", "4-d", "2-b", "3-c"], "items": ["1-a", "4-d", "2-b", "3-c"], "wrote": False},
        {"was": ["1-a", "4-d", "2-b", "3-c"], "items": ["4-d", "2-b", "3-c"], "wrote": True},
        {"was": ["4-d", "2-b", "3-c"], "items": ["4-d", "2-b"], "wrote": True},
        {"was": ["4-d", "2-b"], "items": ["2-b", "4-d"], "wrote": True},
        {"was": ["2-b", "4-d"], "items": ["2-b", "4-d"], "wrote": False},
    ]
    assert [(answer.status, {key: value for key, value in answer.json.items() if key != "version"}) for answer in (single, labels)] == [
        (200, {"was": ["2-b", "4-d"], "items": ["4-d", "2-b"]}),
        (200, {"was": ["defect"], "items": ["defect", "crash"]}),
    ]


def test_a_change_of_a_list_may_name_the_list_it_was_made_over(server, isolated):
    path = seeded(isolated, ORDERED)
    reordered = sf.hand_commit(path, {"projects/1-p.md": sf.project("The board", issues=["2-b", "1-a", "3-c"])})

    refused = [
        server.changes([made_over(sf.add_change("issue", "1-a", "labels", ["crash"]), ["defect"]), made_over(sf.add_change("project", "1-p", "issues", ["4-d"]), ["1-a", "2-b", "3-c"])]),
        server.changes([made_over(sf.move_change("project", "1-p", "issues", "3-c", before="1-a"), ["1-a", "2-b", "3-c"])]),
        server.changes([made_over(sf.remove_change("project", "1-p", "issues", ["1-a"]), ["2-b", "1-a", "3-c"]), made_over(sf.remove_change("project", "1-p", "issues", ["3-c"]), ["2-b", "1-a", "3-c"])]),
        server.changes([made_over(sf.remove_change("project", "1-p", "issues", ["4-d"]), ["1-a"])]),
        server.changes([made_over(sf.add_change("issue", "1-a", "labels", ["crash"]), "defect")]),
        server.post("/api/projects/1-p/issues", {"move": "2-b", "over": ["1-a", "2-b", "3-c"]}),
    ]
    after_the_refusals = sf.main(path)
    made = server.changes(
        [
            made_over(sf.move_change("project", "1-p", "issues", "3-c", before="2-b"), ["2-b", "1-a", "3-c"]),
            made_over(sf.move_change("project", "1-p", "issues", "1-a", before="3-c"), ["3-c", "2-b", "1-a"]),
        ]
    )
    commit = newest(path)
    nothing = server.changes([made_over(sf.add_change("project", "1-p", "issues", ["2-b"]), ["4-d"])])

    assert [outcome(answer) for answer in refused] == [
        (409, {"error": "project 1-p: project 1-p has other issues since they were read", "value": ["2-b", "1-a", "3-c"], "change": 1}),
        (409, {"error": "project 1-p: project 1-p has other issues since they were read", "value": ["2-b", "1-a", "3-c"], "change": 0}),
        # The second is compared with what the first made, a list main never held.
        (409, {"error": "project 1-p: project 1-p has other issues since they were read", "value": ["2-b", "3-c"], "change": 1}),
        # An item that is gone refuses before the list is compared.
        (409, {"error": "project 1-p: 4-d is not among the issues of project 1-p", "change": 0}),
        (400, {"error": "issue 1-a: over is the labels the change was made over, as a list of items", "change": 0}),
        (409, {"error": "project 1-p has other issues since they were read", "value": ["2-b", "1-a", "3-c"]}),
    ]
    assert after_the_refusals == reordered
    assert outcome(made) == (
        200,
        {
            "version": g.version_of(path, commit.sha),
            "results": [
                {"was": ["2-b", "1-a", "3-c"], "items": ["3-c", "2-b", "1-a"], "wrote": True},
                {"was": ["3-c", "2-b", "1-a"], "items": ["1-a", "3-c", "2-b"], "wrote": True},
            ],
        },
    )
    assert commit.parents == [reordered]
    # A change that writes nothing is no refusal, whatever its over says.
    assert outcome(nothing) == (200, {"version": g.version_of(path, commit.sha), "results": [{"was": ["1-a", "3-c", "2-b"], "items": ["1-a", "3-c", "2-b"], "wrote": False}]})
    assert sf.file_at(path, "projects/1-p.md") == sf.project("The board", issues=["1-a", "3-c", "2-b"])
    assert sf.file_at(path, "issues/1-a.md") == ORDERED["issues/1-a.md"]


def test_the_undo_of_a_removal_and_of_a_move_is_built_from_was_and_made_over_items(server, isolated):
    path = seeded(isolated, ORDERED)
    original = sf.files_at(path)
    steps = [
        # Taken out, then put back before the item that followed it in was.
        (sf.remove_change("project", "1-p", "issues", ["2-b"]), {"was": ["1-a", "2-b", "3-c"], "items": ["1-a", "3-c"]}, sf.add_change("project", "1-p", "issues", ["2-b"], before="3-c")),
        # Moved to the end, then moved back before the item that followed it in was.
        (sf.move_change("project", "1-p", "issues", "1-a"), {"was": ["1-a", "2-b", "3-c"], "items": ["2-b", "3-c", "1-a"]}, sf.move_change("project", "1-p", "issues", "1-a", before="2-b")),
        # Moved first from the end, then moved back to the end, since nothing followed it in was.
        (sf.move_change("project", "1-p", "issues", "3-c", before="1-a"), {"was": ["1-a", "2-b", "3-c"], "items": ["3-c", "1-a", "2-b"]}, sf.move_change("project", "1-p", "issues", "3-c")),
    ]

    seen = []
    for forward, result, back in steps:
        made = server.changes([forward])
        undone = server.changes([made_over(back, made.json["results"][0]["items"])])
        seen.append((made.status, {key: made.json["results"][0][key] for key in ("was", "items")}, undone.status, sf.files_at(path) == original))
    removed = server.changes([sf.remove_change("project", "1-p", "issues", ["2-b"])])
    theirs = sf.hand_commit(path, {"projects/1-p.md": sf.project("The board", issues=["3-c", "1-a"])})
    late = server.changes([made_over(sf.add_change("project", "1-p", "issues", ["2-b"], before="3-c"), removed.json["results"][0]["items"])])

    assert seen == [(200, result, 200, True) for _, result, _ in steps]
    assert outcome(late) == (409, {"error": "project 1-p: project 1-p has other issues since they were read", "value": ["3-c", "1-a"], "change": 0})
    assert sf.main(path) == theirs


def test_a_batch_that_meets_another_writer_compares_a_list_it_was_made_over_again(start_server, isolated, tmp_path):
    path = seeded(isolated, PRODUCTS | {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B")})
    env, marker = rival_git(tmp_path, tmp_path, "issues", "add", "1-a", "labels", "defect")
    server = start_server(env)

    answer = server.changes([made_over(sf.add_change("issue", "2-b", "labels", ["crash"]), []), made_over(sf.add_change("issue", "1-a", "labels", ["crash"]), [])])
    history = sf.log(path)

    assert outcome(answer) == (409, {"error": "issue 1-a: issue 1-a has other labels since they were read", "value": ["defect"], "change": 1})
    assert marker.exists()
    assert [commit.author_name for commit in history] == ["rival-agent", sf.HAND]
    assert {name: sf.file_at(path, name) for name in ("issues/1-a.md", "issues/2-b.md")} == {"issues/1-a.md": sf.issue("A", labels=["defect"]), "issues/2-b.md": sf.issue("B")}
