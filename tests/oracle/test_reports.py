"""Rules 37 to 40: a command can name another directory or repo, the command prints its version, a wait waits until
there is news, and pull says what a taken edit replaced."""

import itertools
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import gitfixtures as g
from conftest import AGENT, CLIUSER, NAMES, REVIEWER, WEBUSER, environment, git_config
from redline import cli

ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = ROOT / "pyproject.toml"
SOURCE = ROOT / "src"
DECADE = 10 * 365 * 24 * 3600
FIRST = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
SECOND = g.DOC_ON_BRANCH.replace("in its own worktree.", "in a worktree of its own.")
BOTH = FIRST.replace("in its own worktree.", "in a worktree of its own.") + "\nA closing line.\n"
CALC_NOTED = g.CALC_ON_BRANCH + "\n# A note of Evert's\n"


def elsewhere(tmp_path: Path) -> Path:
    """A new folder outside every repo, where a command starts."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    return folder


def test_dash_c_runs_a_command_as_if_started_in_the_directory(repo, redline, server, note, tmp_path):
    outside = elsewhere(tmp_path)
    archive = g.init_bare(tmp_path / "archive.git")
    in_worktree = ["-C", repo.worktree]

    opened = redline(outside, *in_worktree, "open", note(g.DESCRIPTION))
    shown = redline(outside, *in_worktree, "show")
    version = g.rev_parse(repo.root, "refs/redline/1")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    pulled = redline(outside, *in_worktree, "pull")
    (repo.worktree / "loose.task.md").write_text("# A task without a header\n")
    checked_here = redline(outside, "check")
    checked = redline(outside, *in_worktree, "check")
    bundled = redline(outside, *in_worktree, "bundle", tmp_path / "reviews.bundle")
    pushed = redline(outside, *in_worktree, "push", archive)
    registered = redline(outside, *in_worktree, "register")

    assert opened.status == 0, opened.err
    assert opened.out == f"opened review 1 of {g.BRANCH} in {repo.name}\n"
    assert shown.status == 0, shown.err
    assert shown.out.endswith(f"\nversion: {version}\n")
    assert pulled.status == 0, pulled.err
    assert g.status(repo.worktree).startswith("M  notes.txt\n")
    assert checked_here.status == 2
    assert checked.status == 1, checked.err
    assert checked.out.startswith("loose.task.md:1: ")
    assert bundled.status == 0, bundled.err
    assert g.bundle_heads(repo.root, tmp_path / "reviews.bundle") == ["refs/redline/1"]
    assert pushed.status == 0, pushed.err
    assert list(g.refs(archive).values()) == [g.commit_of(repo.root, "refs/redline/1")]
    assert registered.status == 0, registered.err
    assert "registered already" in registered.out

    # Neither the environment nor any file outside the repo names the web user, so only the repo's user.name lets
    # the server start.
    without_webuser = git_config({CLIUSER: AGENT})
    refused_here = redline(outside, "serve", "-p", "0", env=without_webuser)
    serving = redline.spawn(outside, *in_worktree, "serve", "-p", "0", env=without_webuser)
    assert serving.stdout is not None
    first_line = serving.stdout.readline()

    assert refused_here.status == 1
    assert first_line.startswith("listening on http://127.0.0.1:"), redline.finish(serving, timeout=10).err


def test_dash_c_reads_relative_files_from_the_directory(repo, redline, note, tmp_path):
    outside = elsewhere(tmp_path)
    answers = tmp_path / "answers"
    answers.mkdir()
    (repo.worktree / "description.md").write_text(g.DESCRIPTION)
    (outside / "description.md").write_text("# A description in the folder the command started in\n")
    (answers / "answer.md").write_text("Read from the folder that -C names.\n")
    (outside / "answer.md").write_text("Read from the folder the command started in.\n")
    relative = os.path.relpath(repo.worktree, outside)

    opened = redline(outside, "-C", relative, "open", "description.md")
    bundled = redline(outside, "-C", relative, "bundle", "reviews.bundle")
    replied = redline(outside, "-C", answers, "reply", "-r", f"{repo.name}/1", "conversation", "answer.md")

    assert opened.status == 0, opened.err
    assert g.read_review(repo.root, 1).review["title"] == g.TITLE
    assert bundled.status == 0, bundled.err
    assert (repo.worktree / "reviews.bundle").is_file()
    assert not (outside / "reviews.bundle").exists()
    assert replied.status == 0, replied.err
    assert g.read_review(repo.root, 1).messages("conversation") == ["Read from the folder that -C names.\n"]


def test_dash_c_refuses_what_is_no_directory(redline, tmp_path):
    missing = tmp_path / "nowhere"
    a_file = tmp_path / "a-file"
    a_file.write_text("no folder\n")
    commands = (["list"], ["skill"], ["version"])

    refused = [(path, redline(tmp_path, "-C", path, *command)) for path in (missing, a_file) for command in commands]

    assert [r.status for _, r in refused] == [1] * 6
    assert [r.out for _, r in refused] == [""] * 6
    assert [r.err for _, r in refused] == [f"redline: cannot run in {path}, which is no directory redline can enter\n" for path, _ in refused]


def test_a_review_is_named_by_repo_and_number_from_anywhere(repo, redline, server, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    redline.ok(other.worktree, "open", note("# Review 1 of another repo\n"))
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.create_branch(repo.root, "next", "main")
    other_before = g.rev_parse(other.root, "refs/redline/1")
    outside = elsewhere(tmp_path)
    named = ["-r", f"{repo.name}/1"]

    shown = redline(outside, "show", *named)
    commented = redline(outside, "comment", *named, "calc.py:13", note("A question asked from elsewhere."))
    tid = g.read_review(repo.root, 1).thread_with("A question asked from elsewhere.")
    changed = [
        redline(outside, "reply", *named, tid, note("An answer from elsewhere.")),
        redline(outside, "resolve", *named, tid),
        redline(outside, "reopen", *named, tid),
        redline(outside, "describe", *named, note(g.DESCRIPTION + "\nDescribed from elsewhere.\n")),
        redline(outside, "base", *named, "next"),
        redline(outside, "project", *named, "redline-reqs"),
    ]
    version = redline.version(outside, *named)
    unanswered = redline(outside, "show", *named, "-u")
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Evert answers the review named from elsewhere.")
    waited = redline(outside, "wait", *named, "-s", version, "-t", "10")
    finished = redline(outside, "done", *named, note("Landed elsewhere.\n"))

    assert shown.status == 0, shown.err
    assert shown.out.startswith(f"{g.TITLE}\n")
    assert commented.status == 0, commented.err
    assert [(r.status, r.err) for r in changed] == [(0, "")] * len(changed)
    assert unanswered.status == 0, unanswered.err
    assert unanswered.out == f"version: {version}\n"
    assert waited.status == 0, waited.err
    assert "Evert answers the review named from elsewhere." in waited.out
    assert finished.status == 0, finished.err
    review = g.read_review(repo.root, 1)
    assert (review.review["state"], review.review["note"], review.review["base"], review.review["project"]) == ("done", "Landed elsewhere.", "refs/heads/next", "redline-reqs")
    assert review.description == g.DESCRIPTION + "\nDescribed from elsewhere.\n"
    assert [e["type"] for e in review.threads[tid]] == ["open", "message", "message", "resolve", "reopen"]
    assert g.rev_parse(other.root, "refs/redline/1") == other_before

    # The names of the repo the command runs in would refuse it; the names of the review's repo hold.
    g.git(other.root, "config", CLIUSER, REVIEWER)
    g.git(repo.root, "config", CLIUSER, "demo-agent")
    names_of_the_repos = git_config({WEBUSER: REVIEWER})

    refused_in_other = redline(other.worktree, "show", env=names_of_the_repos)
    from_other = redline(other.worktree, "reply", *named, "conversation", note("Written as the name of the review's repo."), env=names_of_the_repos)

    assert refused_in_other.status == 1
    assert CLIUSER in refused_in_other.err
    assert from_other.status == 0, from_other.err
    last = g.read_review(repo.root, 1).threads["conversation"][-1]
    assert (last["author"], last["body"]) == ("demo-agent", "Written as the name of the review's repo.")


def test_an_unknown_or_missing_repo_is_refused(repo, redline, server, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    redline.ok(other.worktree, "open", note(g.DESCRIPTION))
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    other_git_dir = str(other.git_dir.resolve())
    other_refs = g.refs(other.root, "refs/redline/")
    moved = other.root.rename(other.root.with_name("other-moved"))
    demo_refs = g.refs(repo.root, "refs/redline/")
    outside = elsewhere(tmp_path)

    unknown = redline(outside, "reply", "-r", "nosuch/1", "conversation", note("Nobody reads this."))
    missing = redline(outside, "reply", "-r", "other/1", "conversation", note("Nobody reads this either."))
    no_such_review = redline(outside, "show", "-r", f"{repo.name}/2")

    assert (unknown.status, missing.status, no_such_review.status) == (1, 1, 1)
    assert [r.out for r in (unknown, missing, no_such_review)] == ["", "", ""]
    assert "nosuch" in unknown.err and "registered" in unknown.err
    assert "missing" in missing.err and other_git_dir in missing.err
    assert "no review 2" in no_such_review.err
    assert g.refs(moved, "refs/redline/") == other_refs
    assert g.refs(repo.root, "refs/redline/") == demo_refs
    assert {r["name"]: r["missing"] for r in server.reviews()["repos"]} == {repo.name: False, "other": True}

    # A repo that is still at its path is not missing when git cannot read it: git says why.
    unreadable = git_config(NAMES | {"core.bare": "not-a-boolean"})
    shown = redline(outside, "show", "-r", f"{repo.name}/1", env=unreadable)
    waited = redline(outside, "wait", "-r", f"{repo.name}/1", "-t", "5", env=unreadable)

    assert [(r.status, r.out) for r in (shown, waited)] == [(1, "")] * 2
    assert ["core.bare" in r.err and "missing" not in r.err for r in (shown, waited)] == [True, True]


def test_a_malformed_review_name_is_a_usage_error(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    before = g.rev_parse(repo.root, "refs/redline/1")
    values = ["a/b/1", "/1", f"{repo.name}/", f"{repo.name}/0", f"{repo.name}/x", "0", "x"]

    refused = [redline(repo.worktree, command, "-r", value, *rest) for value in values for command, rest in (("show", []), ("reply", ["conversation", "-"]))]

    assert [r.status for r in refused] == [2] * len(refused)
    assert [r.out for r in refused] == [""] * len(refused)
    assert g.rev_parse(repo.root, "refs/redline/1") == before


def test_pull_by_repo_and_number_still_needs_its_worktree(repo, redline, server, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    edited = g.NOTES_ON_BRANCH + "epsilon\n"
    edit = server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=edited).json["edit"]
    before = g.rev_parse(repo.root, "refs/redline/1")
    outside = elsewhere(tmp_path)
    named = ["-r", f"{repo.name}/1"]

    # The other repo's worktree has a branch of the same name with the same notes, which the edit would apply to.
    refused = [redline(place, "pull", *named) for place in (outside, repo.root, other.worktree)]

    assert [r.status for r in refused] == [1, 1, 1]
    assert [r.out for r in refused] == ["", "", ""]
    assert [r.err for r in refused] == [f"redline: review 1 of {repo.name} is of {g.BRANCH}; pull runs in the worktree that has it checked out\n"] * 3
    assert g.rev_parse(repo.root, "refs/redline/1") == before
    assert g.read_review(repo.root, 1).edits[edit]["state"] == "pending"
    assert [g.status(path) for path in (repo.root, repo.worktree, other.worktree)] == ["", "", ""]

    # A bare repo is the review's repo and its HEAD names the review's branch, yet it is no worktree.
    shared = g.init_bare(tmp_path / "bare" / "shared")
    g.create_branch(shared, "main", g.lone_commit(shared, "Start the notes", {"notes.txt": g.NOTES}))
    linked = g.add_worktree(shared, tmp_path / "bare" / "shared-feature", g.BRANCH)
    g.commit_files(linked, {"notes.txt": g.NOTES_ON_BRANCH}, "Add a note")
    redline.ok(linked, "open", note(g.DESCRIPTION))
    g.point_head(shared, g.BRANCH)

    in_bare = redline(shared, "pull", "-r", "shared/1")

    assert (in_bare.status, in_bare.out) == (1, "")
    assert in_bare.err == f"redline: review 1 of shared is of {g.BRANCH}; pull runs in the worktree that has it checked out\n"

    pulled = redline(outside, "-C", repo.worktree, "pull", *named)

    assert pulled.status == 0, pulled.err
    assert g.read_review(repo.root, 1).edits[edit]["state"] == "taken"
    assert (repo.worktree / "notes.txt").read_text() == edited
    assert g.status(repo.worktree) == "M  notes.txt\n"
    assert g.status(other.worktree) == ""


def test_version_prints_the_package_version(redline, tmp_path):
    version = tomllib.loads(PYPROJECT.read_text())["project"]["version"]

    printed = redline(tmp_path, "version")
    refused = [redline(tmp_path, "version", *extra) for extra in (["more"], ["-r", "1"], ["-j"])]

    assert printed.status == 0, printed.err
    assert (printed.out, printed.err) == (f"redline {version}\n", "")
    assert [r.status for r in refused] == [2, 2, 2]
    assert [r.out for r in refused] == ["", "", ""]


def test_version_reads_no_repo_and_no_names(redline, tmp_path):
    equal_names = git_config({CLIUSER: "Evert", WEBUSER: "evert"})

    refused = redline(tmp_path, "register", env=equal_names)
    printed = redline(tmp_path, "version", env=equal_names)

    assert (refused.status, CLIUSER in refused.err) == (1, True), "the names must stop a command that reads them, or the next line shows nothing"
    assert printed.status == 0, printed.err
    assert printed.out.startswith("redline ")


def test_version_without_an_installed_package_is_refused(tmp_path):
    # The interpreter the virtual environment was made from has no redline installed, so it runs the source alone.
    python = Path(sys.base_prefix) / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}"
    env = environment({"PYTHONPATH": str(SOURCE)})

    missing = subprocess.run([python, "-c", "from importlib import metadata; metadata.version('redline')"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    refused = subprocess.run([python, "-m", "redline", "version"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)

    assert "PackageNotFoundError" in missing.stderr, "the check needs an interpreter without an installed redline"
    assert (refused.returncode, refused.stdout) == (1, "")
    assert refused.stderr == "redline: redline runs from its source here, not from an installed package, so it has no version to print\n"


def test_wait_without_a_limit_outlasts_the_old_default(repo, redline, server, note, monkeypatch, capsys):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    waiting = redline.spawn(repo.worktree, "wait", "-s", redline.version(repo.worktree))

    time.sleep(4)

    assert waiting.poll() is None, "a wait without -t ended without news"
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Evert answers a waiting agent.")
    woke = redline.finish(waiting, timeout=20)
    assert woke.status == 0, woke.err
    assert "Evert answers a waiting agent." in woke.out

    # A clock that moves on ten years at every reading would end a wait with any time limit at its first look.
    clocks = {name: itertools.count(time.monotonic(), DECADE) for name in ("monotonic", "time")}
    looks: list[float] = []

    def sleep(seconds: float) -> None:
        looks.append(seconds)
        if len(looks) == 3:
            server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Evert answers decades later.")

    version = redline.version(repo.worktree)
    with monkeypatch.context() as patched:
        patched.setattr(time, "monotonic", lambda: next(clocks["monotonic"]))
        patched.setattr(time, "time", lambda: next(clocks["time"]))
        patched.setattr(time, "sleep", sleep)
        patched.chdir(repo.worktree)

        status = cli.main(["wait", "-s", version])

    assert status == 0
    assert len(looks) == 3
    assert "Evert answers decades later." in capsys.readouterr().out


def test_wait_with_a_limit_times_out_with_exit_1(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    version = redline.version(repo.worktree)
    started = time.monotonic()

    result = redline(repo.worktree, "wait", "-s", version, "-t", "3", timeout=30)
    from_own_last = redline(repo.worktree, "wait", "-t", "3", timeout=30)

    elapsed = time.monotonic() - started
    assert (result.status, from_own_last.status) == (1, 1), (result.err, from_own_last.err)
    assert result.err == from_own_last.err == f"no news on review 1 since {version}\n"
    assert 6 <= elapsed < 40


def test_wait_says_when_its_repo_is_gone(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    version = redline.version(repo.worktree)
    git_dir = str(repo.git_dir.resolve())
    settings = tmp_path / "settings.gitconfig"
    settings.write_text("")
    in_worktree = redline.spawn(repo.worktree, "wait", "-s", version)
    in_main = redline.spawn(repo.root, "wait", "-r", "1", "-s", version)
    broken_later = redline.spawn(repo.worktree, "wait", "-s", version, env={"GIT_CONFIG_GLOBAL": str(settings)})
    time.sleep(3)
    assert (in_worktree.poll(), in_main.poll(), broken_later.poll()) == (None, None, None)

    # The repo stays where it is, and git fails for a setting it cannot read.
    settings.write_text("[core]\n\tbare = not-a-boolean\n")
    broken = redline.finish(broken_later, timeout=20)

    assert (broken.status, broken.out) == (1, "")
    assert "core.bare" in broken.err
    assert "start the wait again" not in broken.err and "no review" not in broken.err
    assert (in_worktree.poll(), in_main.poll()) == (None, None)

    moved = repo.root.rename(repo.root.with_name("demo-moved"))
    ended = [redline.finish(proc, timeout=20) for proc in (in_worktree, in_main)]

    assert [r.status for r in ended] == [1, 1]
    assert [r.out for r in ended] == ["", ""]
    assert [git_dir in r.err and "start the wait again" in r.err for r in ended] == [True, True]

    g.repair_worktrees(moved)
    again = [redline(repo.worktree, "wait", "-s", version, "-t", "1"), redline(moved, "wait", "-r", "1", "-s", version, "-t", "1")]

    assert [(r.status, r.err) for r in again] == [(1, f"no news on review 1 since {version}\n")] * 2


def test_pull_names_the_edits_the_taken_one_replaced(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))

    def edit(path: str, text: str, **fields) -> str:
        return server.act_ok(repo.name, 1, "direct", "edit", path=path, commit=g.head(repo.worktree), text=text, **fields).json["edit"]

    first = edit("doc.md", FIRST)
    second = edit("doc.md", SECOND)
    alone = edit("calc.py", CALC_NOTED)
    both = edit("doc.md", BOTH, replaces=[second, first])

    pulled = redline(repo.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert pulled.out.splitlines() == [
        f"took edit {alone} of calc.py by {REVIEWER} into the worktree and its index",
        f"took edit {both} of doc.md by {REVIEWER} into the worktree and its index; it replaces edits {first} and {second}",
    ]
    assert (repo.worktree / "doc.md").read_text() == BOTH
    edits = g.read_review(repo.root, 1).edits
    assert {eid: edits[eid]["state"] for eid in (first, second, alone, both)} == {first: "withdrawn", second: "withdrawn", alone: "taken", both: "taken"}

    g.commit_staged(repo.worktree, f"[{REVIEWER}] Take the first edits")
    started = edit("notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    went_on = edit("notes.txt", g.NOTES_ON_BRANCH + "epsilon\nzeta\n", replaces=[started])
    ended = edit("notes.txt", g.NOTES_ON_BRANCH + "epsilon\nzeta\neta\n", replaces=[went_on])
    summed = edit("calc.py", CALC_NOTED.replace("return a + b", "return b + a"))
    resummed = edit("calc.py", CALC_NOTED.replace("return a + b", "return sum((a, b))"), replaces=[summed])
    g.commit_files(repo.worktree, {"calc.py": CALC_NOTED.replace("return a + b", "return a+b")}, "Tighten the sum")

    clashed = redline(repo.worktree, "pull")

    assert clashed.status == 1
    assert clashed.out.splitlines() == [f"took edit {ended} of notes.txt by {REVIEWER} into the worktree and its index; it replaces edits {started} and {went_on}"]
    assert clashed.err.splitlines() == [f"edit {resummed} of calc.py by {REVIEWER} clashes with the branch: resolve the conflict markers in calc.py; the edit counts as taken; it replaces edit {summed}"]
    edits = g.read_review(repo.root, 1).edits
    assert [edits[eid]["state"] for eid in (started, went_on, ended, summed, resummed)] == ["withdrawn", "withdrawn", "taken", "withdrawn", "taken"]
