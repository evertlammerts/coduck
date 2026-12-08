"""Rules 90, 92 and 97: the state repository, where it is, how it is made, read and written, who writes there, and
writes that meet."""

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

import gitfixtures as g
import statecases as cases
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, REVIEWER, VERSION, WEBUSER, rival_git

README = (
    "# CoDuck's state repository This repository holds the products, projects and issues that CoDuck keeps, one Markdown file each in `products/`, `projects/` and"
    " `issues/`. The file `format` holds the version of their format, which CoDuck's README describes in its section \"The state repository\". CoDuck changes these"
    " files by commits on `main`, and so can you: change a field and leave the others as they are, and never rename, move or delete a file."
)
REPORT = "# A diff of 1e5 lines (or more) hangs the page\n\nA review whose diff holds 100000 lines leaves the page blank.\n"
SETTINGS = ("core.bare", "receive.denyNonFastForwards", "receive.denyDeletes", "core.logAllRefUpdates", "core.sharedRepository")


def made_temporaries(isolated) -> list[str]:
    """What is left in the state folder of a repository that was being made."""
    folder = sf.state_path(isolated).parent
    return sorted(path.name for path in folder.iterdir() if path.name.startswith(".state-")) if folder.is_dir() else []


def test_reads_before_the_first_write_find_nothing_and_make_nothing(coduck, server, isolated, tmp_path):
    reads = {args: coduck(tmp_path, *args) for args in [("issues", "list"), ("issues", "list", "-a"), ("issues", "inbox"), ("projects", "list", "-a"), ("products", "list")]}
    problems = coduck(tmp_path, "problems")
    as_json = coduck(tmp_path, "problems", "-j")
    shown = coduck(tmp_path, "issues", "show", "1")
    answers = {route: server.get(route) for route in ("/api/state/version", "/api/issues", "/api/projects", "/api/products", "/api/problems")}

    assert {args: sf.outcome(result) for args, result in reads.items()} == dict.fromkeys(reads, (0, "", ""))
    assert sf.outcome(problems) == (0, "no problems in 0 products, 0 projects and 0 issues\n", "")
    assert (as_json.status, json.loads(as_json.out)) == (0, {"version": None, "problems": []})
    assert sf.outcome(shown) == (1, "", "coduck: there is no issue 1\n")
    assert {route: (answer.status, answer.json) for route, answer in answers.items()} == {
        "/api/state/version": (200, {"version": None}),
        "/api/issues": (200, {"version": None, "issues": []}),
        "/api/projects": (200, {"version": None, "projects": []}),
        "/api/products": (200, {"version": None, "products": []}),
        "/api/problems": (200, {"version": None, "problems": []}),
    }
    assert not sf.state_path(isolated).exists()
    assert made_temporaries(isolated) == []


def test_the_first_write_makes_a_bare_repository_on_main(coduck, isolated, tmp_path):
    made = coduck(tmp_path, "products", "new", "-t", "CoDuck")
    path = sf.state_path(isolated)
    history = sf.log(path)
    first = sf.files_at(path, history[-1].sha) if history else {}

    assert sf.outcome(made) == (0, "created product 1-coduck\n", "")
    assert sf.head_ref(path) == sf.MAIN
    assert sf.settings(path, SETTINGS) == {
        "core.bare": "true",
        "receive.denyNonFastForwards": "true",
        "receive.denyDeletes": "true",
        "core.logAllRefUpdates": "true",
        "core.sharedRepository": "0600",
    }
    assert [(c.author_name, c.author_email, c.committer_name, st.without_action(c.message)) for c in history] == [
        (AGENT, "", AGENT, f"create product 1-coduck\n\nRole: agent\nCoduck: {VERSION}\n"),
        ("coduck", "", "coduck", f"make the state repository\n\nCoduck: {VERSION}\n"),
    ]
    assert [len(c.parents) for c in history] == [1, 0]
    assert sorted(first) == ["README.md", "format"]
    assert first["format"] == "1\n"
    assert first["README.md"].startswith("# CoDuck's state repository\n\n")
    assert " ".join(first["README.md"].split()) == README
    assert (path / "logs" / "refs" / "heads" / "main").is_file()
    assert sf.open_to_others(path) == []
    assert made_temporaries(isolated) == []


def test_a_write_is_one_commit_on_main_with_its_author_and_trailers(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)
    before = sf.main(path)

    reported = coduck(tmp_path, "-n", "diff-session", "issues", "new", "-p", "coduck", "-l", "defect", "-", input=REPORT)
    report = g.commit_info(path, sf.MAIN)
    report_trailers = g.trailers(path, sf.MAIN)
    triaged = coduck(tmp_path, "issues", "set", "1", "state", "todo")
    triage = g.commit_info(path, sf.MAIN)

    assert sf.outcome(reported) == (0, "created issue 1-a-diff-of-1e5-lines-or-more-hangs-the-page, inbox\n", "")
    assert report.parents == [before]
    assert (report.author_name, report.author_email, report.committer_name) == ("diff-session", "", "diff-session")
    assert st.without_action(report.message) == f"create issue 1-a-diff-of-1e5-lines-or-more-hangs-the-page\n\nRole: agent\nCoduck: {VERSION}\n"
    assert st.without_action_trailer(report_trailers) == ["Role: agent", f"Coduck: {VERSION}"]
    assert sf.changes(path, report.sha) == {"issues/1-a-diff-of-1e5-lines-or-more-hangs-the-page.md": "A"}
    assert sf.outcome(triaged) == (0, "state of issue 1-a-diff-of-1e5-lines-or-more-hangs-the-page: todo\n", "")
    assert (triage.parents, triage.author_name, triage.author_email) == ([report.sha], AGENT, "")
    assert st.without_action(triage.message) == f"set state of issue 1-a-diff-of-1e5-lines-or-more-hangs-the-page to todo\n\nRole: agent\nCoduck: {VERSION}\n"
    assert sf.changes(path, triage.sha) == {"issues/1-a-diff-of-1e5-lines-or-more-hangs-the-page.md": "M"}


def test_the_server_writes_as_the_web_user_on_the_reviewers_side(server, isolated):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)
    before = sf.main(path)

    made = server.post("/api/issues", {"title": "Found in the page", "product": "1-coduck"})
    commit = g.commit_info(path, sf.MAIN)

    assert (made.status, made.json) == (200, {"version": g.version_of(path, commit.sha), "name": "1-found-in-the-page", "state": "inbox"})
    assert (commit.parents, commit.author_name, commit.author_email, commit.committer_name) == ([before], REVIEWER, "", REVIEWER)
    assert st.without_action(commit.message) == f"create issue 1-found-in-the-page\n\nRole: reviewer\nCoduck: {VERSION}\n"


def test_names_are_read_in_the_state_repository(coduck, start_server, repo, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)
    user = tmp_path / "user.gitconfig"
    user.write_text("[user]\n\tname = Global Name\n[coduck]\n\tcliuser = global-agent\n")
    env = {"GIT_CONFIG_COUNT": None, "GIT_CONFIG_GLOBAL": str(user)}
    g.git(repo.root, "config", "coduck.cliuser", "repo-agent")
    g.git(repo.root, "config", "coduck.webuser", "Repo Reviewer")

    by_global = coduck(repo.worktree, "issues", "new", "-p", "coduck", "-t", "First", env=env)
    g.git(path, "config", "coduck.cliuser", "state-agent")
    by_the_repository = coduck(repo.worktree, "issues", "new", "-p", "coduck", "-t", "Second", env=env)
    serving = start_server(env)
    server_by_global = serving.post("/api/issues", {"title": "Third", "product": "1-coduck"})
    g.git(path, "config", "coduck.webuser", "State Reviewer")
    server_by_the_repository = serving.post("/api/issues", {"title": "Fourth", "product": "1-coduck"})

    assert [r.status for r in (by_global, by_the_repository)] == [0, 0]
    assert [a.status for a in (server_by_global, server_by_the_repository)] == [200, 200]
    assert [c.author_name for c in sf.log(path)][:4] == ["State Reviewer", "Global Name", "state-agent", "global-agent"]


def test_a_name_equal_to_the_web_user_is_refused_before_anything_is_made(coduck, isolated, tmp_path):
    refused = [coduck(tmp_path, "-n", name, *args) for name in (REVIEWER, REVIEWER.upper()) for args in (("products", "new", "-t", "CoDuck"), ("issues", "new", "-p", "coduck", "-t", "X"))]
    reading = coduck(tmp_path, "-n", REVIEWER, "issues", "list")
    malformed_reading = coduck(tmp_path, "-n", "an <agent>", "products", "list")

    assert [(r.status, r.out) for r in refused] == [(1, "")] * 4
    assert [r.err for r in refused if "-n" not in r.err or WEBUSER not in r.err] == []
    assert [sf.outcome(r) for r in (reading, malformed_reading)] == [(0, "", "")] * 2
    assert not sf.state_path(isolated).exists()


def test_reads_take_main_and_not_a_clone_with_changes(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-x.md": sf.issue("On main", state="todo")})
    path = sf.state_path(isolated)
    work = sf.clone(path, tmp_path / "browse")
    g.commit_files(work, {"issues/1-x.md": sf.issue("In the clone", state="paused"), "issues/2-y.md": sf.issue("Only in the clone")}, "Change it in the clone")
    elsewhere = sf.push(work, refspec="HEAD:refs/heads/elsewhere")

    shown = coduck(tmp_path, "issues", "show", "1")
    listed = coduck(tmp_path, "issues", "list", "-a")

    assert elsewhere.returncode == 0, elsewhere.stderr
    assert (shown.status, shown.out.split("\n")[:3]) == (0, ["issue 1-x: On main", "product: 1-coduck (CoDuck)", "state: todo"])
    assert sf.outcome(listed) == (0, "1-x  todo  1-coduck  On main\n", "")


def test_hand_edits_pushed_from_a_clone_are_read_and_kept(coduck, isolated, tmp_path):
    F = sf.F
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-x.md": sf.issue("X")})
    path = sf.state_path(isolated)
    work = sf.clone(path, tmp_path / "browse")
    edited = f"{F}\nproduct: 1-coduck\nowner: 'someone'  \nstate: todo\nlabels: [a, b]\n{F}\n# X, by hand\n\nA text by hand.\n"
    by_hand = g.commit_files(work, {"issues/1-x.md": edited}, "Triage by hand")
    pushed = sf.push(work)

    shown = coduck(tmp_path, "issues", "show", "1")
    changed = coduck(tmp_path, "issues", "add", "1", "labels", "c")

    assert pushed.returncode == 0, pushed.stderr
    assert (shown.status, shown.out.split("\n")[:4]) == (0, ["issue 1-x: X, by hand", "product: 1-coduck (CoDuck)", "state: todo", "labels: a, b"])
    assert sf.outcome(changed) == (0, "labels of issue 1-x: a, b, c\n", "")
    assert sf.file_at(path, "issues/1-x.md") == f"{F}\nproduct: 1-coduck\nowner: 'someone'  \nstate: todo\nlabels:\n  - a\n  - b\n  - c\n{F}\n# X, by hand\n\nA text by hand.\n"
    assert g.commit_info(path, sf.MAIN).parents == [by_hand]


def test_a_push_that_would_drop_a_write_is_refused(coduck, isolated, tmp_path):
    coduck.ok(tmp_path, "products", "new", "-t", "CoDuck")
    path = sf.state_path(isolated)
    work = sf.clone(path, tmp_path / "browse")
    coduck.ok(tmp_path, "issues", "new", "-p", "coduck", "-t", "Written by CoDuck")
    written = sf.main(path)
    g.commit_files(work, {"notes.txt": "A note by hand.\n"}, "Add a note by hand")

    plain = sf.push(work)
    forced = sf.push(work, force=True)
    deleted = sf.push(work, refspec=":main")
    after_the_refusals = sf.main(path)
    g.git(work, "pull", "-q", "-r")
    again = sf.push(work)

    assert [result.returncode != 0 for result in (plain, forced, deleted)] == [True, True, True]
    assert after_the_refusals == written
    assert again.returncode == 0, again.stderr
    assert sf.log(path)[1].sha == written
    assert sf.file_at(path, "notes.txt") == "A note by hand.\n"


def test_concurrent_commands_both_land(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)

    running = [coduck.spawn(tmp_path, "-n", f"session-{n}", "issues", "new", "-p", "coduck", "-t", f"Issue of session {n}") for n in range(3)]
    results = [coduck.finish(proc, timeout=60) for proc in running]
    names = [result.out.removeprefix("created issue ").split(",")[0] for result in results]

    assert [sf.outcome(result)[0] for result in results] == [0, 0, 0], [result.err for result in results]
    assert sorted(name.split("-")[0] for name in names) == ["1", "2", "3"]
    assert sorted(name for name in sf.files_at(path) if name.startswith("issues/")) == sorted(f"issues/{name}.md" for name in names)
    assert [len(commit.parents) for commit in sf.log(path)] == [1, 1, 1, 0]


def test_a_clash_on_main_is_retried(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    path = sf.state_path(isolated)
    env, marker = rival_git(tmp_path, tmp_path, "issues", "new", "-p", "coduck", "-t", "The rival's issue")

    mine = coduck(tmp_path, "issues", "new", "-p", "coduck", "-t", "My issue", env=env)

    assert sf.outcome(mine) == (0, "created issue 2-my-issue, inbox\n", "")
    assert marker.exists()
    assert sf.subjects(path) == ["create issue 2-my-issue", "create issue 1-the-rivals-issue", "Bring in the files"]
    assert [commit.author_name for commit in sf.log(path)] == [AGENT, "rival-agent", sf.HAND]


def test_concurrent_additions_to_one_list_both_land(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-x.md": sf.issue("X"), "issues/2-a.md": sf.issue("A"), "issues/3-b.md": sf.issue("B")})
    path = sf.state_path(isolated)
    env, marker = rival_git(tmp_path, tmp_path, "issues", "add", "1", "children", "3")

    mine = coduck(tmp_path, "issues", "add", "1", "children", "2", env=env)

    assert sf.outcome(mine) == (0, "children of issue 1-x: 3-b, 2-a\n", "")
    assert marker.exists()
    assert sf.file_at(path, "issues/1-x.md") == sf.issue("X", children=["3-b", "2-a"])
    assert sf.subjects(path)[:2] == ["add 2-a to children of issue 1-x", "add 3-b to children of issue 1-x"]


def test_a_set_and_an_add_on_one_file_both_land(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-x.md": sf.issue("X")})
    path = sf.state_path(isolated)
    env, marker = rival_git(tmp_path, tmp_path, "issues", "set", "1", "state", "todo")

    mine = coduck(tmp_path, "issues", "add", "1", "labels", "defect", env=env)

    assert sf.outcome(mine) == (0, "labels of issue 1-x: defect\n", "")
    assert marker.exists()
    assert sf.file_at(path, "issues/1-x.md") == sf.issue("X", state="todo", labels=["defect"])


# A git that, just before the first ref update of the command it runs for, lets a hand make the state repository at
# its path first, by plumbing, with the real git: its first commit and then a product's.
HAND_MAKES = """#!{python}
import os
import sys

args = sys.argv[1:]
if "update-ref" in args and not os.path.exists({marker!r}):
    open({marker!r}, "x").close()
    sys.path.insert(0, {tests!r})
    from pathlib import Path
    import gitfixtures
    import statefixtures
    os.environ["PATH"] = {path!r}
    store = Path({store!r})
    gitfixtures.init_bare(store)
    gitfixtures.point_head(store, "main")
    tree = statefixtures.tree_of(store, statefixtures.with_files(store, {{}}, {{"format": "1\\n"}}))
    first = statefixtures.make_commit(store, tree, [], "make the state repository\\n", "coduck", None)
    gitfixtures.git(store, "update-ref", statefixtures.MAIN, first, "")
    statefixtures.hand_commit(store, {{"products/1-rival-product.md": "# Rival product\\n"}}, message="create product 1-rival-product\\n")
os.execv({git!r}, [{git!r}, *args])
"""


def hand_makes(tmp_path: Path, store: Path) -> tuple[dict[str, str], Path]:
    """A PATH whose git lets a hand make the state repository at store just before the first ref update, and the file
    that says the hand ran."""
    real = next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
    marker, folder = tmp_path / "hand-ran", tmp_path / "hand-bin"
    folder.mkdir()
    wrapper = folder / "git"
    wrapper.write_text(HAND_MAKES.format(python=sys.executable, marker=str(marker), tests=str(Path(__file__).resolve().parents[1]), path=os.environ["PATH"], store=str(store), git=str(real)))
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, marker


def test_two_first_writes_make_one_repository(coduck, isolated, tmp_path):
    # Rule 382: under the one lock no CoDuck writer makes the repository while another makes it, but a hand can.
    env, marker = hand_makes(tmp_path, sf.state_path(isolated))

    mine = coduck(tmp_path, "products", "new", "-t", "My product", env=env)
    path = sf.state_path(isolated)

    assert sf.outcome(mine) == (0, "created product 2-my-product\n", "")
    assert marker.exists()
    assert sf.subjects(path) == ["create product 2-my-product", "create product 1-rival-product", "make the state repository"]
    assert made_temporaries(isolated) == []


def test_first_writes_at_once_make_one_repository(coduck, isolated, tmp_path):
    running = [coduck.spawn(tmp_path, "products", "new", "-t", f"Product {n}") for n in range(3)]
    results = [coduck.finish(proc, timeout=60) for proc in running]
    path = sf.state_path(isolated)
    subjects = sf.subjects(path)

    assert [result.status for result in results] == [0, 0, 0], [result.err for result in results]
    assert subjects[-1] == "make the state repository"
    assert sorted(subjects[:-1]) == sorted(f"create product {result.out.removeprefix('created product ').strip()}" for result in results)
    assert [len(commit.parents) for commit in sf.log(path)] == [1, 1, 1, 0]
    assert made_temporaries(isolated) == []


def test_a_folder_that_is_no_repository_is_refused(coduck, server, isolated, tmp_path):
    path = sf.state_path(isolated)
    path.mkdir(parents=True)
    (path / "notes.txt").write_text("Mine.\n")
    message = f"{path} is no git repository, so CoDuck keeps no state there: move it away, and the next change makes the state repository"

    in_a_folder = [coduck(tmp_path, *args) for args in (("issues", "list"), ("problems",), ("products", "new", "-t", "CoDuck"))]
    answers = [server.get("/api/issues"), server.post("/api/products", {"title": "CoDuck"})]
    left = sorted(item.name for item in path.iterdir())
    shutil.rmtree(path)
    path.write_text("A file where the repository goes.\n")
    in_a_file = [coduck(tmp_path, *args) for args in (("issues", "list"), ("products", "new", "-t", "CoDuck"))]

    assert [sf.outcome(result) for result in in_a_folder] == [(1, "", f"coduck: {message}\n")] * 3
    assert [(answer.status, answer.json) for answer in answers] == [(409, {"error": message})] * 2
    assert left == ["notes.txt"]
    assert [sf.outcome(result) for result in in_a_file] == [(1, "", f"coduck: {message}\n")] * 2
    assert path.read_text() == "A file where the repository goes.\n"


def test_a_repository_with_a_worktree_is_refused(coduck, server, isolated, tmp_path):
    path = sf.state_path(isolated)
    g.init_repo(path)
    message = f"{path} is a git repository with a worktree; the state repository is bare, so that no checkout lags behind what CoDuck writes"

    results = [coduck(tmp_path, *args) for args in (("issues", "list"), ("problems",), ("products", "new", "-t", "CoDuck"))]
    answers = [server.get("/api/products"), server.post("/api/products", {"title": "CoDuck"})]

    assert [sf.outcome(result) for result in results] == [(1, "", f"coduck: {message}\n")] * 3
    assert [(answer.status, answer.json) for answer in answers] == [(409, {"error": message})] * 2
    assert g.rev_parse(path, "HEAD") is None


def test_a_newer_format_is_neither_read_nor_written(coduck, server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-x.md": sf.issue("X")}, format="2\n")
    path = sf.state_path(isolated)
    before = sf.main(path)
    message = f"the state repository {path} is in format 2, written by a newer CoDuck; this version reads and writes format 1 alone"

    results = [coduck(tmp_path, *args) for args in (("issues", "list"), ("products", "show", "1"), ("problems",), ("issues", "new", "-p", "1", "-t", "Y"), ("issues", "set", "1", "state", "todo"))]
    answers = [server.get("/api/issues"), server.get("/api/state"), server.post("/api/issues", {"title": "Y", "product": "1-coduck"}), server.put("/api/issues/1-x/state", {"value": "todo"})]

    assert [sf.outcome(result) for result in results] == [(1, "", f"coduck: {message}\n")] * 5
    assert [(answer.status, answer.json) for answer in answers] == [(409, {"error": message})] * 4
    assert sf.main(path) == before


def test_a_missing_or_unreadable_format_is_refused(coduck, server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS, format=None)
    path = sf.state_path(isolated)
    no_format = f"the state repository {path} holds no file format, so CoDuck cannot tell its format and reads and writes nothing there"
    no_number = f"the file format of the state repository {path} holds 'one', which is no format: a format is a whole number from 1 up"
    no_main = f"the state repository {path} has no branch main"
    reads_and_writes = (("products", "list"), ("products", "new", "-t", "CoDuck"))

    without = [coduck(tmp_path, *args) for args in reads_and_writes] + [server.get("/api/products")]
    sf.hand_commit(path, {"format": "one"})
    in_words = [coduck(tmp_path, *args) for args in reads_and_writes] + [server.get("/api/products")]
    shutil.rmtree(path)
    g.init_bare(path)
    empty = [coduck(tmp_path, *args) for args in reads_and_writes] + [server.get("/api/products")]

    assert [sf.outcome(result) for result in without[:2]] == [(1, "", f"coduck: {no_format}\n")] * 2
    assert (without[2].status, without[2].json) == (409, {"error": no_format})
    assert [sf.outcome(result) for result in in_words[:2]] == [(1, "", f"coduck: {no_number}\n")] * 2
    assert (in_words[2].status, in_words[2].json) == (409, {"error": no_number})
    assert [sf.outcome(result) for result in empty[:2]] == [(1, "", f"coduck: {no_main}\n")] * 2
    assert (empty[2].status, empty[2].json) == (409, {"error": no_main})
    assert sf.main(path) is None


def test_coduck_never_deletes_renames_or_moves_a_file(coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, cases.BROKEN, format=None)
    path = sf.state_path(isolated)
    commands = [
        ("products", "new", "-t", "Second product"),
        ("products", "set", "1", "title", "Renamed product"),
        ("products", "set", "-d", "1", "origin"),
        ("products", "add", "1", "labels", "extra"),
        ("products", "text", "1", note("A new text of the product.\n")),
        ("projects", "new", "-p", "1", "-t", "A second project"),
        ("projects", "add", "1", "issues", "7"),
        ("projects", "move", "-b", "1", "1", "issues", "7"),
        ("projects", "remove", "1", "issues", "2"),
        ("projects", "set", "1", "state", "closed"),
        ("issues", "new", "-c", "1", "-i", "1", "-t", "A child in a project"),
        ("issues", "set", "1", "title", "A valid issue, renamed"),
        ("issues", "add", "1", "children", "2", "10"),
        ("issues", "move", "1", "children", "2"),
        ("issues", "remove", "1", "children", "10"),
        ("issues", "remove", "i7", "blocked-by", "2"),
        ("issues", "text", "1", note("A new text of the issue.\n")),
    ]
    results = [coduck(tmp_path, *args) for args in commands]
    answers = [
        server.post("/api/issues", {"title": "From the page", "product": "1-a-product", "parents": ["1-a-valid-issue"]}),
        server.put("/api/issues/1-a-valid-issue/state", {"value": "complete"}),
        server.post("/api/issues/10-unlisted-label/labels", {"remove": ["unlisted-label"]}),
        server.put("/api/products/2-no-header/origin", {"value": "https://example.test/two"}),
    ]
    written = [commit for commit in sf.log(path) if f"Coduck: {VERSION}" in g.trailers(path, commit.sha)]

    assert {args: result.err for args, result in zip(commands, results, strict=True) if result.status != 0} == {}
    assert [answer.status for answer in answers] == [200] * 4
    assert len(written) == len(commands) + len(answers)
    assert {commit.message.split("\n", 1)[0]: sorted(set(sf.changes(path, commit.sha).values())) for commit in written if not set(sf.changes(path, commit.sha).values()) <= {"A", "M"}} == {}


@pytest.mark.no_product
def test_nothing_is_written_beside_main(coduck, server, repo, isolated, tmp_path):
    status_before = g.status(repo.worktree)
    refs_before = g.refs(repo.root)

    for args in (("products", "new", "-t", "CoDuck"), ("issues", "new", "-p", "coduck", "-t", "From a worktree"), ("issues", "set", "1", "state", "todo"), ("problems",), ("issues", "list")):
        coduck(repo.worktree, *args)
    server.post("/api/issues", {"title": "From the page", "product": "1-coduck"}).expect_ok()
    path = sf.state_path(isolated)

    assert g.refs(path) == {sf.MAIN: sf.main(path)}
    assert sf.head_ref(path) == sf.MAIN
    assert len(sf.log(path)) == 5
    assert g.status(repo.worktree) == status_before
    assert g.refs(repo.root) == refs_before
    assert not (isolated.state / "coduck" / "repos").exists()


def test_the_repository_takes_nothing_from_the_users_templates_and_starts_on_main(coduck, isolated, tmp_path):
    templates = tmp_path / "templates"
    (templates / "hooks").mkdir(parents=True)
    (templates / "hooks" / "post-update").write_text("#!/bin/sh\nexit 1\n")
    (templates / "description").write_text("From the user's templates.\n")
    user = tmp_path / "user.gitconfig"
    user.write_text(f"[init]\n\tdefaultBranch = trunk\n\ttemplateDir = {templates}\n")

    made = coduck(tmp_path, "products", "new", "-t", "CoDuck", env={"GIT_CONFIG_GLOBAL": str(user)})
    path = sf.state_path(isolated)

    assert sf.outcome(made) == (0, "created product 1-coduck\n", "")
    assert sf.head_ref(path) == sf.MAIN
    assert sf.subjects(path) == ["create product 1-coduck", "make the state repository"]
    assert [name for name in ("hooks", "description") if (path / name).exists()] == []
