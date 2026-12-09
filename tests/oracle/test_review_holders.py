"""Rule 121: issues and projects name reviews in their reviews, a list the commands and the page write in order; a
reference is to a review that is here or not; the projects of a review are those that name it and those through an
issue that names it; open -i and -c name the review in the same transaction as its ref. The catalog and the watch
read the reviews of the state repository besides main."""

import json
import os
import sys
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from conftest import PRODUCT, rival_git

NAME = "1-coduck:feature"
SECOND = "1-coduck:second"
NOTHING = "a review is named in full, by its branch, or by its branch and round, and one opened before 1.5.0 by its id or by its words, as coduck review list prints them"
HOLDERS = {
    "projects/1-split.md": sf.project("Split", product=PRODUCT),
    "projects/2-pages.md": sf.project("Pages", product=PRODUCT, issues=["1-height"]),
    "projects/3-docs.md": sf.project("Docs", product=PRODUCT),
    "issues/1-height.md": sf.issue("Height", product=PRODUCT, state="todo", children=["2-width"]),
    "issues/2-width.md": sf.issue("Width", product=PRODUCT, state="todo"),
}


def two_reviews(repo, coduck, isolated, note) -> tuple[str, str]:
    """The state repository with the product, projects and issues of HOLDERS, and two open reviews of the repo."""
    sf.seed(isolated, sf.REVIEWED | HOLDERS)
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    return first, coduck.opened(coduck(second, "review", "new", note("# Add an unrelated file\n")))


def test_projects_and_issues_add_move_and_remove_reviews(repo, coduck, server, isolated, note, tmp_path):
    first, second = two_reviews(repo, coduck, isolated, note)
    path = sf.state_path(isolated)
    reviews_before = g.stored(path)

    results = [
        coduck(tmp_path, "project", "add", "split", "reviews", "feature"),
        coduck(tmp_path, "project", "add", "-b", "feature", "split", "reviews", "second"),
        coduck(tmp_path, "project", "move", "split", "reviews", "second"),
        coduck(tmp_path, "project", "remove", "split", "reviews", "feature"),
        coduck(tmp_path, "issue", "add", "height", "reviews", "second", "feature"),
        coduck(tmp_path, "issue", "move", "-b", "second", "height", "reviews", NAME),
    ]
    by_the_page = server.post("/api/issues/2-width/reviews", {"add": [second]})
    # A change of many things takes one action word, so the page places the second review before the first by adding it so.
    placed_by_the_page = server.changes([sf.add_change("project", "3-docs", "reviews", [first]), sf.add_change("project", "3-docs", "reviews", [second], before=first)])
    files = sf.files_at(path)

    assert [sf.outcome(r) for r in results] == [
        (0, f"reviews of project 1-split: {first}\n", ""),
        (0, f"reviews of project 1-split: {second}, {first}\n", ""),
        (0, f"reviews of project 1-split: {first}, {second}\n", ""),
        (0, f"reviews of project 1-split: {second}\n", ""),
        (0, f"reviews of issue 1-height: {second}, {first}\n", ""),
        (0, f"reviews of issue 1-height: {first}, {second}\n", ""),
    ]
    assert (by_the_page.status, by_the_page.json["items"]) == (200, [second])
    assert placed_by_the_page.status == 200, placed_by_the_page.body
    assert sf.subjects(path)[:8] == [
        f"add {first} to reviews of project 3-docs; add {second} to reviews of project 3-docs",
        f"add {second} to reviews of issue 2-width",
        f"move {first} in reviews of issue 1-height",
        f"add {second}, {first} to reviews of issue 1-height",
        f"remove {first} from reviews of project 1-split",
        f"move {second} in reviews of project 1-split",
        f"add {second} to reviews of project 1-split",
        f"add {first} to reviews of project 1-split",
    ]
    assert files["projects/1-split.md"] == sf.project("Split", product=PRODUCT, reviews=[second])
    assert files["projects/3-docs.md"] == sf.project("Docs", product=PRODUCT, reviews=[second, first])
    assert files["issues/1-height.md"] == sf.issue("Height", product=PRODUCT, state="todo", children=["2-width"], reviews=[first, second])
    assert files["issues/2-width.md"] == sf.issue("Width", product=PRODUCT, state="todo", reviews=[second])
    assert g.stored(path) == reviews_before


def test_a_review_name_must_be_here_to_be_added(repo, coduck, server, isolated, note, tmp_path):
    two_reviews(repo, coduck, isolated, note)
    path = sf.state_path(isolated)
    before = sf.main(path)

    commands = [coduck(tmp_path, "project", "add", "split", "reviews", given) for given in ("9", "coduck/4", "7-a-review-of-elsewhere")]
    answers = [
        server.post("/api/projects/1-split/reviews", {"add": ["7-a-review-of-elsewhere"]}),
        server.post("/api/projects/1-split/reviews", {"add": ["1"]}),
        server.changes([sf.add_change("issue", "1-height", "reviews", ["7-a-review-of-elsewhere"])]),
    ]
    several = coduck(tmp_path, "issue", "add", "height", "reviews", "feature", "x")

    assert [sf.outcome(r) for r in commands] == [(1, "", f"coduck: there is no review {given}: {NOTHING}\n") for given in ("9", "coduck/4", "7-a-review-of-elsewhere")]
    assert [(a.status, a.json["error"]) for a in answers[:2]] == [(404, "there is no review 7-a-review-of-elsewhere"), (404, "there is no review 1")]
    assert (answers[2].status, answers[2].json) == (404, {"error": "issue 1-height: there is no review 7-a-review-of-elsewhere", "change": 0})
    assert sf.outcome(several) == (1, "", f"coduck: there is no review x: {NOTHING}\n")
    assert sf.main(path) == before


def test_a_name_that_is_not_here_is_removed_as_written(repo, coduck, server, isolated, note, tmp_path):
    first, _ = two_reviews(repo, coduck, isolated, note)
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"projects/1-split.md": sf.project("Split", product=PRODUCT, reviews=["7-a-review-of-elsewhere", first, "8-gone"])})

    view = server.get("/api/projects/1-split").expect_ok().json["project"]["reviews"]
    taken = coduck(tmp_path, "project", "remove", "split", "reviews", "7-a-review-of-elsewhere")
    by_the_page = server.post("/api/projects/1-split/reviews", {"remove": ["8-gone"]})
    problems = coduck(tmp_path, "state", "problems")

    assert [(r["name"], r["here"]) for r in view] == [("7-a-review-of-elsewhere", False), (first, True), ("8-gone", False)]
    assert sf.outcome(taken) == (0, f"reviews of project 1-split: {first}, 8-gone\n", "")
    assert (by_the_page.status, by_the_page.json["items"]) == (200, [first])
    assert sf.file_at(path, "projects/1-split.md") == sf.project("Split", product=PRODUCT, reviews=[first])
    assert problems.status == 0, problems.out


def test_the_projects_of_a_review_are_named_and_through_issues(repo, coduck, server, isolated, note, tmp_path):
    first, second = two_reviews(repo, coduck, isolated, note)
    path = sf.state_path(isolated)
    sf.hand_commit(
        path,
        {
            "projects/1-split.md": sf.project("Split", product=PRODUCT, reviews=[first]),
            "projects/3-docs.md": sf.project("Docs", product=PRODUCT, issues=["2-width"], reviews=[first]),
            "issues/2-width.md": sf.issue("Width", product=PRODUCT, state="todo", reviews=[first]),
        },
    )

    view = server.review(first)
    entry = server.entry(first)
    other = server.review(second)
    shown = coduck.ok(repo.worktree, "review", "show").out.split("\n")

    assert view["partOf"] == {"issues": ["2-width"], "projects": ["1-split", "3-docs"]}
    assert view["projects"] == ["1-split", "2-pages", "3-docs"]
    assert (entry["partOf"], entry["projects"]) == (view["partOf"], view["projects"])
    assert (other["partOf"], other["projects"]) == ({"issues": [], "projects": []}, [])
    assert "projects: 1-split, 2-pages (through issue 2-width), 3-docs" in shown
    assert not any(line.startswith("projects:") for line in coduck.ok(tmp_path, "review", "show", "-r", second).out.split("\n"))
    project = server.get("/api/projects/2-pages").expect_ok().json["project"]
    assert [(r["name"], r["issues"]) for r in project["reviewsThrough"]] == [(first, ["2-width"])]


# A git that, just before the first ref update of the command it runs for, lets a hand commit on main of the state
# repository land first, with the real git.
HAND_GIT = """#!{python}
import os
import sys

args = sys.argv[1:]
if "update-ref" in args and not os.path.exists({marker!r}):
    open({marker!r}, "x").close()
    sys.path.insert(0, {tests!r})
    import statefixtures
    from pathlib import Path
    os.environ["PATH"] = {path!r}
    statefixtures.hand_commit(Path({store!r}), {files!r})
os.execv({git!r}, [{git!r}, *args])
"""


def hand_git(tmp_path: Path, store: Path, files: dict[str, str]) -> tuple[dict[str, str], Path]:
    real = next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
    marker, folder = tmp_path / "hand-ran", tmp_path / "hand-bin"
    folder.mkdir()
    wrapper = folder / "git"
    wrapper.write_text(HAND_GIT.format(python=sys.executable, marker=str(marker), tests=str(Path(__file__).resolve().parents[1]), path=os.environ["PATH"], store=str(store), files=files, git=str(real)))
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, marker


UNREADABLE_SPLIT = f"{sf.F}\nproduct: {PRODUCT}\n{sf.F}\n# Split\n"


def test_open_i_and_c_name_the_review_in_one_transaction(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, sf.REVIEWED | HOLDERS | {"projects/p4-no-state.md": f"{sf.F}\nproduct: {PRODUCT}\n{sf.F}\n# No state\n"})
    path = sf.state_path(isolated)
    main = sf.main(path)

    refused = [
        coduck(repo.worktree, "review", "new", "-i", "9", note(g.DESCRIPTION)),
        coduck(repo.worktree, "review", "new", "-c", "1", "-c", "99", note(g.DESCRIPTION)),
        coduck(repo.worktree, "review", "new", "-i", "split", "-i", "p4", note(g.DESCRIPTION)),
    ]

    assert [r.status for r in refused] == [1, 1, 1]
    assert [r.err for r in refused[:2]] == ["coduck: there is no project 9\n", "coduck: there is no issue 99\n"]
    assert (sf.main(path), g.stored(path)) == (main, {})

    (tmp_path / "unreadable").mkdir()
    env, ran = hand_git(tmp_path / "unreadable", path, {"projects/1-split.md": UNREADABLE_SPLIT})
    made_unreadable = coduck(repo.worktree, "review", "new", "-i", "split", "-c", "height", note(g.DESCRIPTION), env=env)
    unreadable_main = sf.main(path)

    assert ran.exists()
    assert made_unreadable.status == 1
    assert made_unreadable.err.startswith("coduck: project 1-split cannot be changed while its header cannot be read: ")
    assert g.stored(path) == {}
    assert [c.parents for c in sf.log(path)[:1]] == [[main]]

    sf.hand_commit(path, {"projects/1-split.md": sf.project("Split", product=PRODUCT)}, when=sf.T2)
    readable_main = sf.main(path)
    (tmp_path / "rival").mkdir()
    env, ran = rival_git(tmp_path / "rival", tmp_path, "issue", "new", "-p", PRODUCT, note("# The rival's issue\n"))
    made = coduck(repo.worktree, "review", "new", "-i", "split", "-i", "3", "-c", "height", note(g.DESCRIPTION), env=env)

    assert ran.exists()
    assert sf.outcome(made) == (0, f"opened review {NAME} of {g.BRANCH} for product {PRODUCT}, in project 1-split, in project 3-docs, a part of issue 1-height\n", "")
    log = sf.log(path)
    assert [c.message.split("\n")[0] for c in log[:2]] == [
        f"add {NAME} to reviews of project 1-split; add {NAME} to reviews of project 3-docs; add {NAME} to reviews of issue 1-height",
        "create issue 3-the-rivals-issue",
    ]
    assert (log[1].parents, readable_main != unreadable_main) == ([readable_main], True)
    assert sf.changes(path, log[0].sha) == {"projects/1-split.md": "M", "projects/3-docs.md": "M", "issues/1-height.md": "M"}
    files = sf.files_at(path)
    assert files["projects/1-split.md"] == sf.project("Split", product=PRODUCT, reviews=[NAME])
    assert files["issues/1-height.md"] == sf.issue("Height", product=PRODUCT, state="todo", children=["2-width"], reviews=[NAME])
    assert list(g.stored(path)) == [NAME]
    assert server.review(NAME)["partOf"] == {"issues": ["1-height"], "projects": ["1-split", "3-docs"]}


def test_show_prints_reviews_with_their_state(repo, coduck, server, isolated, note, tmp_path):
    first, second = two_reviews(repo, coduck, isolated, note)
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"projects/1-split.md": sf.project("Split", product=PRODUCT, reviews=[first, "8-gone", second]), "issues/2-width.md": sf.issue("Width", product=PRODUCT, state="todo", reviews=[second])})
    server.done(second).expect_ok()

    project = coduck(tmp_path, "project", "show", "split")
    issue = coduck(tmp_path, "issue", "show", "width")
    rows = server.get("/api/projects/1-split").expect_ok().json["project"]["reviews"]
    as_json = json.loads(coduck(tmp_path, "issue", "show", "-j", "width").out)["issue"]["reviews"]

    assert f"reviews: {first} (open), 8-gone (not here), {second} (done)" in project.out.split("\n")
    assert f"reviews: {second} (done)" in issue.out.split("\n")
    product = {"name": PRODUCT, "title": "CoDuck"}
    assert rows == [
        {"name": first, "here": True, "title": g.TITLE, "state": "open", "product": product},
        {"name": "8-gone", "here": False},
        {"name": second, "here": True, "title": "Add an unrelated file", "state": "done", "product": product},
    ]
    assert as_json == [rows[2]]


def test_the_catalog_and_the_watch_follow_the_reviews(repo, coduck, server, isolated, note, tmp_path):
    first, _ = two_reviews(repo, coduck, isolated, note)
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"projects/1-split.md": sf.project("Split", product=PRODUCT, reviews=[first])})
    watched = server.get("/api/state/watch").expect_ok().json
    main = sf.main(path)
    before = server.get("/api/projects/1-split").expect_ok().json["project"]["reviews"]

    coduck.ok(repo.worktree, "review", "text", note("# A new title for the guide\n"))
    coduck.ok(repo.worktree, "review", "done")
    after = server.get("/api/projects/1-split").expect_ok().json["project"]["reviews"]
    watched_after = server.get("/api/state/watch").expect_ok().json

    assert [(r["title"], r["state"]) for r in before] == [(g.TITLE, "open")]
    assert [(r["title"], r["state"]) for r in after] == [("A new title for the guide", "done")]
    assert watched_after["version"] == watched["version"]
    assert watched_after["reviews"] != watched["reviews"]
    assert len(watched_after["reviews"]) == 16
    assert sf.main(path) == main
