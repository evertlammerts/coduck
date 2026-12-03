"""Rules 115 and 116: a review's name is an id and the words of its title at opening, never changed, ids with letters
not counting toward the next; on the command line and in an address a review is named in full, by its id or by its
words, several at one step refused with the names; without -r a command takes the open review of the current branch
in the clone it runs in; REPO/N names nothing; a ref whose name follows no rule is a problem and stops nothing else."""

import json

import pytest

import gitfixtures as g
import reviewcases as cases
import statefixtures as sf
from conftest import PRODUCT

NAME = "1-edit-the-guide-the-calculator-and-the-notes"


def copied(store, source: str, names: list[str]) -> None:
    """Makes the state repository keep the review named source under each of the names instead, as copies of the
    state repository that met, or a hand, would: a review's record holds no name, so each copy is a review."""
    tip = g.commit_of(store, g.review_ref(source))
    for name in names:
        g.git(store, "update-ref", g.review_ref(name), tip, "")
    if source not in names:
        g.git(store, "update-ref", "-d", g.review_ref(source), tip)


def named_in_show(result) -> str:
    """The name show prints at the start of its second line, before the product."""
    assert result.status == 0, result.err
    line = result.out.split("\n")[1]
    assert ", product " in line, line
    return line.split(", product ", 1)[0]


@pytest.mark.parametrize(("title", "name"), cases.NAMES, ids=[f"name-{n}" for n in range(len(cases.NAMES))])
def test_a_name_is_the_next_id_and_the_words_of_the_title(repo, coduck, isolated, note, title, name):
    made = coduck(repo.worktree, "open", note(f"# {title}\n\nWhy the change.\n"))

    assert sf.outcome(made) == (0, f"opened review {name} of {g.BRANCH} for product {PRODUCT}\n", "")
    assert list(g.stored(sf.state_path(isolated))) == [name]


def test_a_title_changed_later_changes_no_name(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)

    coduck.ok(repo.worktree, "describe", note("# Guide and calculator, shorter\n\nLess to read.\n"))
    by_the_agent = g.read_review(store, name).review["title"]
    server.act_ok(name, "direct", "describe", text="# Guide, calculator and notes\n\nAs the reviewer put it.\n")

    assert by_the_agent == "Guide and calculator, shorter"
    assert list(g.stored(store)) == [name]
    assert server.review(name)["review"]["title"] == "Guide, calculator and notes"
    assert server.entry(name)["title"] == "Guide, calculator and notes"
    assert named_in_show(coduck(tmp_path, "show", "-r", "edit-the-guide-the-calculator-and-the-notes")) == name
    assert sf.outcome(coduck(tmp_path, "show", "-r", "guide-calculator-and-notes")) == (1, "", f"coduck: {cases.nothing('guide-calculator-and-notes').message}\n")


@pytest.mark.parametrize(("names", "expected"), cases.NEXT, ids=[f"next-{n}" for n in range(len(cases.NEXT))])
def test_ids_with_letters_do_not_count_toward_the_next(repo, coduck, isolated, note, names, expected):
    store = sf.state_path(isolated)
    copied(store, coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION))), names)
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")

    made = coduck(second, "open", note("# Add an unrelated file\n"))

    assert sf.outcome(made) == (0, f"opened review {expected}-add-an-unrelated-file of second for product {PRODUCT}\n", "")
    assert sorted(g.stored(store)) == sorted([*names, f"{expected}-add-an-unrelated-file"])


FOUND = [pytest.param(*case[1:], id=case[0]) for case in cases.LOOKUPS if not isinstance(case[3], cases.Refused)]
SEVERAL = [pytest.param(*case[1:], id=case[0]) for case in cases.LOOKUPS if isinstance(case[3], cases.Refused) and not case[3].not_found]
NOTHING = [pytest.param(*case[1:], id=case[0]) for case in cases.LOOKUPS if isinstance(case[3], cases.Refused) and case[3].not_found]


@pytest.mark.parametrize(("names", "given", "expected"), FOUND)
def test_r_takes_the_name_the_id_or_the_words(repo, coduck, server, isolated, note, tmp_path, names, given, expected):
    copied(sf.state_path(isolated), coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION))), names)

    shown = coduck(tmp_path, "show", "-r", given)
    found = server.get(f"/api/names/reviews/{given}")

    assert named_in_show(shown) == expected
    assert (found.status, found.json) == (200, {"name": expected})
    assert server.review(expected)["name"] == expected


@pytest.mark.parametrize(("names", "given", "refused"), SEVERAL)
def test_r_refuses_what_fits_several(repo, coduck, server, isolated, note, tmp_path, names, given, refused):
    store = sf.state_path(isolated)
    copied(store, coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION))), names)
    before = g.refs(store)

    commands = [coduck(tmp_path, "show", "-r", given), coduck(repo.worktree, "reply", "-r", given, "conversation", note("To which one?"))]
    found = server.get(f"/api/names/reviews/{given}")

    assert [sf.outcome(r) for r in commands] == [(1, "", f"coduck: {refused.message}\n")] * 2
    assert (found.status, found.json["error"], found.json["names"]) == (409, refused.message, names)
    assert g.refs(store) == before


@pytest.mark.parametrize(("names", "given", "refused"), NOTHING)
def test_r_repo_n_names_nothing(repo, coduck, server, isolated, note, tmp_path, names, given, refused):
    store = sf.state_path(isolated)
    copied(store, coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION))), names)
    before = g.refs(store)

    commands = [coduck(tmp_path, "show", "-r", given), coduck(repo.worktree, "reply", "-r", given, "conversation", note("Anyone?")), coduck(repo.worktree, "wait", "-r", given, "-t", "0")]
    found = server.get(f"/api/names/reviews/{given}")

    assert [sf.outcome(r) for r in commands] == [(1, "", f"coduck: {refused.message}\n")] * 3
    assert found.status == 404
    assert g.refs(store) == before


def test_an_address_of_before_reaches_no_review(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))

    answers = {path: server.get(path) for path in (f"/api/reviews/{repo.name}/1", f"/api/reviews/{repo.name}/1/version", "/api/reviews/1", f"/api/reviews/{name}/version")}

    assert {path: a.status for path, a in answers.items()} == {f"/api/reviews/{repo.name}/1": 404, f"/api/reviews/{repo.name}/1/version": 404, "/api/reviews/1": 404, f"/api/reviews/{name}/version": 200}


def test_without_r_the_open_review_of_the_branch_in_this_clone(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    twin = g.make_repo(tmp_path / "twins", "twin")
    plain = g.branch_worktree(repo, "plain", {"plain.txt": "plain\n"}, "Add a plain file")

    in_the_twin = coduck(twin.worktree, "show")
    replied_in_the_twin = coduck(twin.worktree, "reply", "conversation", note("Nothing here yet."))
    in_plain = coduck(plain, "show")
    twin_name = coduck.opened(coduck(twin.worktree, "open", note("# The twin's own change\n")))
    here = coduck(repo.worktree, "show")
    there = coduck(twin.worktree, "show")
    coduck.ok(repo.worktree, "reply", "conversation", note("From the first clone."))

    assert sf.outcome(in_the_twin) == (1, "", f"coduck: branch {g.BRANCH} has no open review in this clone\n")
    assert sf.outcome(replied_in_the_twin) == (1, "", f"coduck: branch {g.BRANCH} has no open review in this clone\n")
    assert sf.outcome(in_plain) == (1, "", "coduck: branch plain has no open review in this clone\n")
    assert (named_in_show(here), named_in_show(there)) == (name, twin_name)
    store = sf.state_path(isolated)
    assert [e["body"] for e in g.read_review(store, name).threads["conversation"] if e["type"] == "message"] == ["From the first clone."]
    assert "conversation" not in g.read_review(store, twin_name).threads

    server.done(name).expect_ok()

    assert sf.outcome(coduck(repo.worktree, "show")) == (1, "", f"coduck: branch {g.BRANCH} has no open review in this clone\n")
    assert named_in_show(coduck(repo.worktree, "show", "-r", name)) == name


def test_a_ref_whose_name_follows_no_rule_is_a_problem(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    tip = g.commit_of(store, g.review_ref(name))
    g.git(store, "update-ref", g.review_ref("Bad_Name"), tip, "")
    g.git(store, "update-ref", g.review_ref("5-empty"), g.lone_commit(store, "No review"), "")
    g.git(store, "update-ref", g.review_ref("6-older"), tip, "")
    record = g.read_review(store, "6-older").review
    g.rewrite_review(store, "6-older", {key: value for key, value in record.items() if key not in g.OF_THE_STORE} | {"format": 7, "repo": repo.name})
    bad = ["Bad_Name", "5-empty", "6-older"]

    problems = coduck(tmp_path, "problems")
    as_json = json.loads(coduck(tmp_path, "problems", "-j").out)
    listing = server.reviews()["reviews"]
    printed = coduck(tmp_path, "list")
    shown = coduck(repo.worktree, "show")
    replied = coduck(repo.worktree, "reply", "conversation", note("The others stop nothing."))

    assert problems.status == 1
    lines = problems.out.splitlines()
    assert [sum(line.startswith(f"{g.review_ref(n)}: ") for line in lines) for n in bad] == [1, 1, 1]
    assert [line for line in lines if line.startswith(f"{g.review_ref('6-older')}: ")] == [f"{g.review_ref('6-older')}: {cases.stored_older('6-older', 7)}"]
    assert sorted(p["path"] for p in as_json["problems"] if p["group"] == "review") == sorted(g.review_ref(n) for n in bad)
    assert sorted((e["name"], "refused" in e) for e in listing) == sorted([(name, False), *((n, True) for n in bad)])
    assert [e["refused"] for e in listing if e["name"] == "6-older"] == [cases.stored_older("6-older", 7)]
    assert printed.status == 0, printed.err
    rows = printed.out.splitlines()
    assert rows[0].startswith(f"{name}  ")
    # After the rows, in the order git lists the refs.
    assert [line.split(": ", 1)[0] for line in rows[1:]] == ["5-empty", "6-older", "Bad_Name"]
    assert rows[2] == f"6-older: {cases.stored_older('6-older', 7)}"
    assert named_in_show(shown) == name
    assert replied.status == 0, replied.err
    assert sf.outcome(coduck(tmp_path, "show", "-r", "Bad_Name")) == (1, "", f"coduck: {cases.nothing('Bad_Name').message}\n")
