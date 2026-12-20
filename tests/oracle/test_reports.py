"""Rules 37 to 40: a command can run in another directory and name a review from anywhere, the command prints its
version, a wait waits until there is news, and pull says what a taken edit replaced."""

import itertools
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from coduck import cli
from conftest import (
    AGENT,
    CLIUSER,
    NAMES,
    PRODUCT,
    REVIEWER,
    WEBUSER,
    environment,
    git_config,
)

ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = ROOT / "pyproject.toml"
SOURCE = ROOT / "src"
DECADE = 10 * 365 * 24 * 3600
FIRST = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
SECOND = g.DOC_ON_BRANCH.replace("in its own worktree.", "in a worktree of its own.")
BOTH = FIRST.replace("in its own worktree.", "in a worktree of its own.") + "\nA closing line.\n"
CALC_NOTED = g.CALC_ON_BRANCH + "\n# A note of Eva's\n"
NAME = "1-coduck:feature"
NAMED_HOW = "a review is named in full, by its branch, or by its branch and round, and one opened before 1.5.0 by its id or by its words, as coduck review list prints them"


def elsewhere(tmp_path: Path) -> Path:
    """A new folder outside every repo, where a command starts."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    return folder


def test_dash_c_runs_a_command_as_if_started_in_the_directory(repo, coduck, server, isolated, note, tmp_path):
    outside = elsewhere(tmp_path)
    store = sf.state_path(isolated)
    in_worktree = ["-C", repo.worktree]

    opened = coduck(outside, *in_worktree, "review", "new", note(g.DESCRIPTION))
    shown = coduck(outside, *in_worktree, "review", "show")
    version = g.version_of(store, g.review_ref(NAME))
    server.act_ok(NAME, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    pulled = coduck(outside, *in_worktree, "review", "pull")

    assert opened.status == 0, opened.err
    assert opened.out == f"opened review {NAME} of {g.BRANCH} for product {PRODUCT}\n"
    assert shown.status == 0, shown.err
    assert shown.out.endswith(f"\nversion: {version}\n")
    assert pulled.status == 0, pulled.err
    assert g.status(repo.worktree).startswith("M  notes.txt\n")

    # Neither the environment nor any file of git's layers for the state repository names the web user, and the
    # server reads no clone's user.name, so it refuses to start wherever it starts.
    without_webuser = git_config({CLIUSER: AGENT})
    refused_here = coduck(outside, "server", "run", "-p", "0", env=without_webuser)
    refused_in_worktree = coduck(outside, *in_worktree, "server", "run", "-p", "0", env=without_webuser, timeout=30)

    assert refused_here.status == 1
    assert (refused_in_worktree.status, refused_in_worktree.err) == (1, refused_here.err)


def test_dash_c_reads_relative_files_from_the_directory(repo, coduck, isolated, note, tmp_path):
    outside = elsewhere(tmp_path)
    store = sf.state_path(isolated)
    answers = tmp_path / "answers"
    answers.mkdir()
    (repo.worktree / "description.md").write_text(g.DESCRIPTION)
    (outside / "description.md").write_text("# A description in the folder the command started in\n")
    (answers / "answer.md").write_text("Read from the folder that -C names.\n")
    (outside / "answer.md").write_text("Read from the folder the command started in.\n")
    relative = os.path.relpath(repo.worktree, outside)

    opened = coduck(outside, "-C", relative, "review", "new", "description.md")
    replied = coduck(outside, "-C", answers, "review", "reply", "-r", NAME, "conversation", "answer.md")

    assert opened.status == 0, opened.err
    assert g.read_review(store, NAME).review["title"] == g.TITLE
    assert replied.status == 0, replied.err
    assert g.read_review(store, NAME).messages("conversation") == ["Read from the folder that -C names.\n"]


def test_dash_c_refuses_what_is_no_directory(coduck, tmp_path):
    missing = tmp_path / "nowhere"
    a_file = tmp_path / "a-file"
    a_file.write_text("no folder\n")
    commands = (["review", "list"], ["skill"], ["version"])

    refused = [(path, coduck(tmp_path, "-C", path, *command)) for path in (missing, a_file) for command in commands]

    assert [r.status for _, r in refused] == [1] * 6
    assert [r.out for _, r in refused] == [""] * 6
    assert [r.err for _, r in refused] == [f"coduck: cannot run in {path}, which is no directory CoDuck can enter\n" for path, _ in refused]


def test_a_review_is_named_by_its_name_from_anywhere(repo, coduck, server, isolated, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.git(other.worktree, "branch", "-m", "work")
    other_name = coduck.opened(coduck(other.worktree, "review", "new", note("# Review 1 of another repo\n")))
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    g.create_branch(repo.root, "next", "main")
    other_before = g.rev_parse(store, g.review_ref(other_name))
    outside = elsewhere(tmp_path)
    named = ["-r", name]

    shown = coduck(outside, "review", "show", *named)
    commented = coduck(outside, "review", "comment", *named, "calc.py:13", note("A question asked from elsewhere."))
    tid = g.read_review(store, name).thread_with("A question asked from elsewhere.")
    changed = [
        coduck(outside, "review", "reply", *named, tid, note("An answer from elsewhere.")),
        coduck(outside, "review", "resolve", *named, tid),
        coduck(outside, "review", "reopen", *named, tid),
        coduck(outside, "review", "text", *named, note(g.DESCRIPTION + "\nDescribed from elsewhere.\n")),
        coduck(outside, "review", "set", "base", *named, "next"),
    ]
    version = coduck.version(outside, *named)
    unanswered = coduck(outside, "review", "show", *named, "-u")
    server.act_ok(name, "direct", "reply", thread="conversation", body="Eva answers the review named from elsewhere.")
    waited = coduck(outside, "review", "wait", *named, "-s", version, "-t", "10")
    finished = coduck(outside, "review", "done", *named)

    assert shown.status == 0, shown.err
    assert shown.out.startswith(f"{g.TITLE}\n")
    assert commented.status == 0, commented.err
    assert [(r.status, r.err) for r in changed] == [(0, "")] * len(changed)
    assert unanswered.status == 0, unanswered.err
    assert unanswered.out == f"version: {version}\n"
    assert waited.status == 0, waited.err
    assert "Eva answers the review named from elsewhere." in waited.out
    assert finished.status == 0, finished.err
    review = g.read_review(store, name)
    assert (review.review["state"], review.review["base"]) == ("done", "next")
    assert review.description == g.DESCRIPTION + "\nDescribed from elsewhere.\n"
    assert [e["type"] for e in review.threads[tid]] == ["open", "message", "message", "resolve", "reopen"]
    assert g.rev_parse(store, g.review_ref(other_name)) == other_before

    # The names of the clone the command runs in would refuse it, and those of the review's clone would name the
    # writer: neither clone's names are read.
    g.git(other.root, "config", CLIUSER, REVIEWER)
    g.git(repo.root, "config", CLIUSER, "demo-agent")
    names_of_the_repos = git_config({WEBUSER: REVIEWER})

    shown_in_other = coduck(other.worktree, "review", "show", env=names_of_the_repos)
    from_other = coduck(other.worktree, "review", "reply", *named, "conversation", note("Written under a name no clone gives."), env=names_of_the_repos)

    assert shown_in_other.status == 0, shown_in_other.err
    assert from_other.status == 0, from_other.err
    last = g.read_review(store, name).threads["conversation"][-1]
    assert (last["author"], last["body"]) == ("agent", "Written under a name no clone gives.")


def test_an_unknown_review_is_refused_and_git_says_why_it_cannot_read(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    refs_before = g.refs(store, g.STORED)
    outside = elsewhere(tmp_path)

    unknown = coduck(outside, "review", "reply", "-r", "nosuch/1", "conversation", note("Nobody reads this."))
    no_such_review = coduck(outside, "review", "show", "-r", "2")

    assert (unknown.status, no_such_review.status) == (1, 1)
    assert [r.out for r in (unknown, no_such_review)] == ["", ""]
    assert unknown.err == f"coduck: there is no review nosuch/1: {NAMED_HOW}\n"
    assert "no review 2" in no_such_review.err
    assert g.refs(store, g.STORED) == refs_before

    # A clone that is still at its path is not missing when git cannot read it: git says why.
    unreadable = git_config(NAMES | {"core.bare": "not-a-boolean"})
    shown = coduck(outside, "review", "show", "-r", name, env=unreadable)
    waited = coduck(outside, "review", "wait", "-r", name, "-t", "5", env=unreadable)

    assert [(r.status, r.out) for r in (shown, waited)] == [(1, "")] * 2
    assert ["core.bare" in r.err and "missing" not in r.err for r in (shown, waited)] == [True, True]


def test_a_malformed_review_name_names_no_review(repo, coduck, isolated, note):
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    store = sf.state_path(isolated)
    before = g.refs(store, g.STORED)
    values = ["a/b/1", "/1", f"{repo.name}/", f"{repo.name}/0", f"{repo.name}/x", "0", "x"]

    refused = [(value, coduck(repo.worktree, "review", command, "-r", value, *rest)) for value in values for command, rest in (("show", []), ("reply", ["conversation", "-"]))]

    assert [(r.status, r.out, r.err) for _, r in refused] == [(1, "", f"coduck: there is no review {value}: {NAMED_HOW}\n") for value, _ in refused]
    assert g.refs(store, g.STORED) == before


def test_pull_by_name_still_needs_its_worktree(repo, coduck, server, isolated, note, tmp_path):
    # A fork's remote alone makes it no clone of the review's product, so pull reads the code elsewhere.
    other = g.make_repo(tmp_path / "others", "other", origin="https://example.test/ada/coduck-fork")
    # Made in the same second as the fixture's repo its branch would be the very commit the review records.
    g.restamp(other.worktree, sf.T0)
    g.prune_unreachable(other.root)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edited = g.NOTES_ON_BRANCH + "epsilon\n"
    edit = server.act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=edited).json["edit"]
    before = g.rev_parse(store, g.review_ref(name))
    outside = elsewhere(tmp_path)
    named = ["-r", name]

    # The other repo's worktree has a branch of the same name with the same notes, which the edit would apply to.
    refused = [coduck(place, "review", "pull", *named) for place in (outside, repo.root, other.worktree)]

    assert [r.status for r in refused] == [1, 1, 1]
    assert [r.out for r in refused] == ["", "", ""]
    assert [r.err for r in refused] == [f"coduck: review {name} is of {g.BRANCH}; pull runs in a worktree that has it checked out\n"] * 3
    assert g.rev_parse(store, g.review_ref(name)) == before
    assert g.read_review(store, name).edits[edit]["state"] == "pending"
    assert [g.status(path) for path in (repo.root, repo.worktree, other.worktree)] == ["", "", ""]

    # A bare repo is the review's clone and its HEAD names the review's branch, yet it is no worktree.
    shared = g.init_bare(tmp_path / "bare" / "shared")
    g.create_branch(shared, "main", g.lone_commit(shared, "Start the notes", {"notes.txt": g.NOTES}))
    linked = g.add_worktree(shared, tmp_path / "bare" / "shared-feature", "notes")
    g.commit_files(linked, {"notes.txt": g.NOTES_ON_BRANCH}, "Add a note")
    shared_name = coduck.opened(coduck(linked, "review", "new", "-p", PRODUCT, note(g.DESCRIPTION)))
    g.point_head(shared, "notes")

    in_bare = coduck(shared, "review", "pull", "-r", shared_name)

    assert (in_bare.status, in_bare.out) == (1, "")
    assert in_bare.err == f"coduck: review {shared_name} is of notes; pull runs in a worktree that has it checked out\n"

    pulled = coduck(outside, "-C", repo.worktree, "review", "pull", *named)

    assert pulled.status == 0, pulled.err
    assert g.read_review(store, name).edits[edit]["state"] == "taken"
    assert (repo.worktree / "notes.txt").read_text() == edited
    assert g.status(repo.worktree) == "M  notes.txt\n"
    assert g.status(other.worktree) == ""


def test_version_prints_the_package_version(coduck, tmp_path):
    version = tomllib.loads(PYPROJECT.read_text())["project"]["version"]

    printed = coduck(tmp_path, "version")
    refused = [coduck(tmp_path, "version", *extra) for extra in (["more"], ["-r", "1"], ["-j"])]

    assert printed.status == 0, printed.err
    assert (printed.out, printed.err) == (f"coduck {version}\n", "")
    assert [r.status for r in refused] == [2, 2, 2]
    assert [r.out for r in refused] == ["", "", ""]


def test_version_reads_no_repo_and_no_names(coduck, tmp_path):
    equal_names = git_config({CLIUSER: "Eva", WEBUSER: "eva"})

    refused = coduck(tmp_path, "product", "register", env=equal_names)
    printed = coduck(tmp_path, "version", env=equal_names)

    assert (refused.status, CLIUSER in refused.err) == (1, True), "the names must stop a command that reads them, or the next line shows nothing"
    assert printed.status == 0, printed.err
    assert printed.out.startswith("coduck ")


def test_version_without_an_installed_package_is_refused(tmp_path):
    # The interpreter the virtual environment was made from has no CoDuck installed, so it runs the source alone.
    python = Path(sys.base_prefix) / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}"
    env = environment({"PYTHONPATH": str(SOURCE)})

    missing = subprocess.run([python, "-c", "from importlib import metadata; metadata.version('coduck')"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    refused = subprocess.run([python, "-m", "coduck", "version"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)

    assert "PackageNotFoundError" in missing.stderr, "the check needs an interpreter without an installed CoDuck"
    assert (refused.returncode, refused.stdout) == (1, "")
    assert refused.stderr == "coduck: CoDuck runs from its source here, not from an installed package, so it has no version to print\n"


def test_wait_without_a_limit_outlasts_the_old_default(repo, coduck, server, note, monkeypatch, capsys):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", coduck.version(repo.worktree))

    time.sleep(4)

    assert waiting.poll() is None, "a wait without -t ended without news"
    server.act_ok(name, "direct", "reply", thread="conversation", body="Eva answers a waiting agent.")
    woke = coduck.finish(waiting, timeout=20)
    assert woke.status == 0, woke.err
    assert "Eva answers a waiting agent." in woke.out

    # A clock that moves on ten years at every reading would end a wait with any time limit at its first look.
    clocks = {key: itertools.count(time.monotonic(), DECADE) for key in ("monotonic", "time")}
    looks: list[float] = []

    def sleep(seconds: float) -> None:
        looks.append(seconds)
        # At the third look, whatever else of the command slept before it, as git's reader does in shorter steps.
        if seconds == cli.LOOK_SECONDS and looks.count(cli.LOOK_SECONDS) == 3:
            server.act_ok(name, "direct", "reply", thread="conversation", body="Eva answers decades later.")

    version = coduck.version(repo.worktree)
    with monkeypatch.context() as patched:
        patched.setattr(time, "monotonic", lambda: next(clocks["monotonic"]))
        patched.setattr(time, "time", lambda: next(clocks["time"]))
        patched.setattr(time, "sleep", sleep)
        patched.chdir(repo.worktree)

        status = cli.main(["review", "wait", "-s", version])

    assert status == 0
    # Ending the command's reader of git objects sleeps too, in shorter steps, once the wait is over.
    assert [seconds for seconds in looks if seconds == cli.LOOK_SECONDS] == [cli.LOOK_SECONDS] * 3
    assert "Eva answers decades later." in capsys.readouterr().out


def test_wait_with_a_limit_times_out_with_exit_1(repo, coduck, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    version = coduck.version(repo.worktree)
    started = time.monotonic()

    result = coduck(repo.worktree, "review", "wait", "-s", version, "-t", "3", timeout=30)
    from_own_last = coduck(repo.worktree, "review", "wait", "-t", "3", timeout=30)

    elapsed = time.monotonic() - started
    assert (result.status, from_own_last.status) == (1, 1), (result.err, from_own_last.err)
    assert result.err == from_own_last.err == f"no news on review {name} since {version}\n"
    assert 6 <= elapsed < 40


def test_a_wait_whose_git_fails_says_why_and_the_others_wait_on(repo, coduck, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    version = coduck.version(repo.worktree)
    settings = tmp_path / "settings.gitconfig"
    settings.write_text("")
    in_worktree = coduck.spawn(repo.worktree, "review", "wait", "-s", version)
    in_main = coduck.spawn(repo.root, "review", "wait", "-r", name, "-s", version)
    broken_later = coduck.spawn(repo.worktree, "review", "wait", "-s", version, env={"GIT_CONFIG_GLOBAL": str(settings)})
    time.sleep(3)
    assert (in_worktree.poll(), in_main.poll(), broken_later.poll()) == (None, None, None)

    # The clone stays where it is, and git fails for a setting it cannot read.
    settings.write_text("[core]\n\tbare = not-a-boolean\n")
    broken = coduck.finish(broken_later, timeout=20)

    assert (broken.status, broken.out) == (1, "")
    assert "core.bare" in broken.err
    assert "start the wait again" not in broken.err and "no review" not in broken.err
    assert (in_worktree.poll(), in_main.poll()) == (None, None)


def test_pull_names_the_edits_the_taken_one_replaced(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)

    def edit(path: str, text: str, **fields) -> str:
        return server.act_ok(name, "direct", "edit", path=path, commit=g.head(repo.worktree), text=text, **fields).json["edit"]

    first = edit("doc.md", FIRST)
    second = edit("doc.md", SECOND)
    alone = edit("calc.py", CALC_NOTED)
    both = edit("doc.md", BOTH, replaces=[second, first])

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert pulled.out.splitlines() == [
        f"took edit {alone} of calc.py by {REVIEWER} into the worktree and its index",
        f"took edit {both} of doc.md by {REVIEWER} into the worktree and its index; it replaces edits {first} and {second}",
    ]
    assert (repo.worktree / "doc.md").read_text() == BOTH
    edits = g.read_review(store, name).edits
    assert {eid: edits[eid]["state"] for eid in (first, second, alone, both)} == {first: "withdrawn", second: "withdrawn", alone: "taken", both: "taken"}

    g.commit_staged(repo.worktree, f"[{REVIEWER}] Take the first edits")
    started = edit("notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    went_on = edit("notes.txt", g.NOTES_ON_BRANCH + "epsilon\nzeta\n", replaces=[started])
    ended = edit("notes.txt", g.NOTES_ON_BRANCH + "epsilon\nzeta\neta\n", replaces=[went_on])
    summed = edit("calc.py", CALC_NOTED.replace("return a + b", "return b + a"))
    resummed = edit("calc.py", CALC_NOTED.replace("return a + b", "return sum((a, b))"), replaces=[summed])
    g.commit_files(repo.worktree, {"calc.py": CALC_NOTED.replace("return a + b", "return a+b")}, "Tighten the sum")

    clashed = coduck(repo.worktree, "review", "pull")

    assert clashed.status == 1
    assert clashed.out.splitlines() == [f"took edit {ended} of notes.txt by {REVIEWER} into the worktree and its index; it replaces edits {started} and {went_on}"]
    assert clashed.err.splitlines() == [f"edit {resummed} of calc.py by {REVIEWER} clashes with the branch: resolve the conflict markers in calc.py; the edit counts as taken; it replaces edit {summed}"]
    edits = g.read_review(store, name).edits
    assert [edits[eid]["state"] for eid in (started, went_on, ended, summed, resummed)] == ["withdrawn", "withdrawn", "taken", "withdrawn", "taken"]
