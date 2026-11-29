"""Rules 46 and 47: a review says which format it is in, older ones are migrated and not read differently, and the
stored form of a review has a schema."""

import json
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import gitfixtures as g
from conftest import (
    AGENT,
    CLIUSER,
    REVIEWER,
    SCHEMAS,
    VERSION,
    WEBUSER,
    commit_problems,
    environment,
    git_config,
    kinds_of,
    review_problems,
    validators,
)

FORMAT = 5
HOUR = 3600
ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src"
TROUBLESHOOTING = (21, 22)


def older(repo, number: int) -> str:
    """Review number as redline wrote it before reviews recorded their format."""
    return g.as_format_1(repo.root, number)


def migrated_since(repo_root, number: int, tip: str) -> list[str]:
    """The commits of review number after tip, oldest first."""
    chain = g.history(repo_root, f"refs/redline/{number}")
    return chain[: chain.index(tip)][::-1]


def refused_as_older(repo, number: int = 1, form: int = 1) -> str:
    return f"review {number} of {repo.name} is in format {form}; run redline migrate"


def listed(server, repo, number: int = 1) -> dict:
    (found,) = [r for r in server.reviews()["reviews"] if (r["repo"], r["number"]) == (repo.name, number)]
    return found


def iso(when: int) -> str:
    return datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/redline/{number}")


def through_trailers(repo, numbers) -> list[str]:
    """The Through trailers that any commit of the numbered reviews carries."""
    return [line for n in numbers for sha in g.history(repo.root, f"refs/redline/{n}") for line in g.trailers(repo.root, sha) if line.startswith("Through:")]


def test_a_new_review_is_in_the_current_format(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opening = g.read_review(repo.root, 1).review
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="A first look.")

    assert (opening["format"], opening["reviewers"]) == (FORMAT, [])
    assert g.read_review(repo.root, 1).review == opening
    assert json.loads(redline.ok(repo.worktree, "show", "-j").out)["review"]["format"] == FORMAT


def test_every_review_commit_names_the_version_that_wrote_it(repo, redline, server, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="A first look.")
    redline.ok(repo.worktree, "reply", "conversation", note("An answer."))

    assert [g.trailers(repo.root, sha)[-1] for sha in g.history(repo.root, "refs/redline/1")] == [f"Redline: {VERSION}"] * 3

    # The interpreter the virtual environment was made from has no redline installed, so it runs the source alone.
    python = Path(sys.base_prefix) / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}"
    answer = note("An answer from the source.")
    from_source = subprocess.run([python, "-m", "redline", "reply", "conversation", answer], cwd=repo.worktree, env=environment({"PYTHONPATH": str(SOURCE)}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)

    assert from_source.returncode == 0, from_source.stderr
    assert g.trailers(repo.root, "refs/redline/1")[-1] == "Role: agent"
    assert not any(line.startswith("Redline:") for line in g.trailers(repo.root, "refs/redline/1"))


@pytest.mark.parametrize("form", range(1, FORMAT))
def test_a_review_in_an_older_format_is_refused_until_migrated(repo, redline, server, note, form):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    {1: g.as_format_1, 2: g.as_format_2, 3: g.as_format_3, 4: g.as_format_4}[form](repo.root, 1)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    refs_before = g.refs(repo.root)
    status_before = g.status(repo.worktree)
    path = f"/api/reviews/{repo.name}/1"
    refused = refused_as_older(repo, 1, form)

    commands = [
        redline(repo.worktree, "show"),
        redline(repo.worktree, "show", "-r", "1", "-u"),
        redline(repo.worktree, "reply", tid, note("Status 1.")),
        redline(repo.worktree, "-n", "fork-session", "reply", "-w", tid, note("Status 1, as we agreed.")),
        redline(repo.worktree, "wait", "-r", "1", "-t", "1"),
        redline(repo.worktree, "pull"),
        redline(repo.worktree, "describe", note(g.DESCRIPTION)),
        redline(repo.worktree, "done", "-r", "1"),
        redline(second, "open", note("# Add second\n")),
    ]
    answers = [
        server.get(path),
        server.get(f"{path}/version"),
        server.get(f"{path}/news"),
        server.get(f"{path}/tasks"),
        server.act(repo.name, 1, "direct", "reply", thread=tid, body="Still there?"),
        server.act(repo.name, 1, "scratch", "reply", thread=tid, body="A draft."),
        server.done(repo.name, 1),
    ]

    assert [(r.status, r.out, r.err) for r in commands] == [(1, "", f"redline: {refused}\n")] * len(commands)
    assert [(a.status, a.json["error"]) for a in answers] == [(409, refused)] * len(answers)
    assert server.reviews() == {"repos": [{"name": repo.name, "missing": False, "refused": refused}], "reviews": []}
    assert g.refs(repo.root) == refs_before
    assert g.status(repo.worktree) == status_before

    migrated = redline(repo.worktree, "migrate")

    assert (migrated.status, migrated.out, migrated.err) == (0, f"migrated 1 review of {repo.name}\n", "")
    assert redline(repo.worktree, "show").status == 0
    assert server.get(path).status == 200
    redline.ok(repo.worktree, "reply", tid, note("Status 1."))
    redline.ok(repo.worktree, "pull")
    redline.ok(second, "open", note("# Add second\n"))


def test_a_review_in_a_newer_format_is_refused(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.rewrite_review(repo.root, 1, g.read_review(repo.root, 1).review | {"format": FORMAT + 1})
    refs_before = g.refs(repo.root)
    newer = f"review 1 of {repo.name} is in format {FORMAT + 1}, written by a newer redline"

    shown = redline(repo.worktree, "show")
    replied = redline(repo.worktree, "reply", "-r", "1", "conversation", note("Hello?"))
    read = server.get(f"/api/reviews/{repo.name}/1")
    migrated = redline(repo.worktree, "migrate")

    assert [(r.status, r.err) for r in (shown, replied)] == [(1, f"redline: {newer}\n")] * 2
    assert (read.status, read.json["error"]) == (409, newer)
    assert (migrated.status, migrated.out) == (1, "")
    assert migrated.err == f"redline: cannot migrate the reviews of {repo.name}: {newer}\n"
    assert g.refs(repo.root) == refs_before


def test_the_list_names_a_repo_that_needs_migration(repo, redline, server, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second, "open", note("# Add second\n"))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    older(repo, 2)

    listing = server.reviews()
    printed = redline(tmp_path, "list")
    registered = redline(repo.worktree, "register")

    assert listing["repos"] == [
        {"name": repo.name, "missing": False, "refused": refused_as_older(repo, 2)},
        {"name": "other", "missing": False, "refused": None},
    ]
    assert [(r["repo"], r["number"]) for r in listing["reviews"]] == [("other", 1)]
    assert printed.status == 0, printed.err
    assert f"{repo.name}: {refused_as_older(repo, 2)}" in printed.out.splitlines()
    assert g.TITLE not in printed.out
    assert "Change the other repo" in printed.out
    assert registered.status == 0, registered.err
    assert registered.out.splitlines()[-1] == refused_as_older(repo, 2)

    redline.ok(tmp_path, "migrate")

    assert {r["name"]: r["refused"] for r in server.reviews()["repos"]} == {repo.name: None, "other": None}
    assert len(server.reviews()["reviews"]) == 3


def test_migrate_brings_every_review_of_every_repo_to_the_current_format(repo, redline, server, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    current = g.make_repo(tmp_path / "currents", "current")
    gone = g.make_repo(tmp_path / "gones", "gone")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second, "open", note("# Add second\n"))
    server.done(repo.name, 2).expect_ok()
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    other_second = g.branch_worktree(other, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(other_second, "open", note("# Add the other second\n"))
    redline.ok(current.worktree, "open", note("# Change the current repo\n"))
    redline.ok(gone.worktree, "open", note("# A repo that goes away\n"))
    tips = {(repo.name, n): older(repo, n) for n in (1, 2)} | {("other", 1): older(other, 1), ("other", 2): g.as_format_2(other.root, 2)}
    steps = {(repo.name, 1): FORMAT - 1, (repo.name, 2): FORMAT - 1, ("other", 1): FORMAT - 1, ("other", 2): FORMAT - 2}
    current_tip = version(current)
    older(gone, 1)
    shutil.rmtree(tmp_path / "gones")

    migrated = redline(tmp_path, "migrate")

    assert (migrated.status, migrated.err) == (0, "")
    assert migrated.out == f"migrated 2 reviews of {repo.name}\nmigrated 2 reviews of other\nmigrated 0 reviews of current\n"
    for (name, number), tip in tips.items():
        root = repo.root if name == repo.name else other.root
        added = migrated_since(root, number, tip)
        assert len(added) == steps[(name, number)], (name, number)
        assert g.commit_info(root, added[0]).parents == [tip]
        for sha in added:
            commit = g.commit_info(root, sha)
            assert (commit.author_name, commit.author_email, commit.committer_name) == ("redline", "", "redline")
            assert commit.message.split("\n")[0] == "migrate by redline"
            assert g.trailers(root, sha)[-1] == f"Redline: {VERSION}"
            assert not any(line.startswith("Role:") for line in g.trailers(root, sha))
        assert [g.read_review(root, number, sha).review["format"] for sha in added] == list(range(FORMAT - len(added) + 1, FORMAT + 1))
    assert version(current) == current_tip


def test_migrate_pins_the_reviewer_and_what_older_reviews_lack(repo, redline, server, note):
    names = ["merged", "closed", "spanless", "branchless", "done", "open"]
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for n, name in enumerate(names[1:], start=2)}
    for n, path in worktrees.items():
        redline.ok(path, "open", note(f"# Review {n}\n"))
    server.done(repo.name, 5).expect_ok()
    for n in worktrees:
        older(repo, n)
    start = g.commit_of(repo.root, "main")
    heads = {n: g.head(path) for n, path in worktrees.items()}
    records = {n: g.read_review(repo.root, n).review for n in worktrees}
    finished = {n: int(time.time()) - (10 - n) * HOUR for n in worktrees}
    landed = g.land(repo, "feature")
    # As 0.1.0 and 0.2.0 merged and closed reviews: with no time of finishing and no span of a closed one.
    g.rewrite_review(repo.root, 1, records[1] | {"state": "merged", "mergeCommit": landed, "mergedBase": start, "mergedHead": heads[1]}, when=finished[1])
    g.rewrite_review(repo.root, 2, records[2] | {"state": "closed"}, when=finished[2])
    # A change of project after the review closed, so that the commit that closed it is not the newest.
    g.rewrite_review(repo.root, 2, records[2] | {"state": "closed", "project": "late-label"}, when=finished[2] + 600)
    # As 0.3.0 to 0.5.0 closed reviews: with the time of finishing and no span.
    g.rewrite_review(repo.root, 3, records[3] | {"state": "closed", "finished": iso(finished[3])}, when=finished[3])
    g.rewrite_review(repo.root, 4, records[4] | {"state": "closed", "finished": iso(finished[4])}, when=finished[4])
    g.remove_worktree(repo, worktrees[4])
    g.delete_branch(repo.root, "branchless")
    before = {n: g.read_review(repo.root, n) for n in worktrees}

    redline.ok(repo.worktree, "migrate")

    after = {n: g.read_review(repo.root, n) for n in worktrees}
    pinned = {"format": FORMAT, "reviewers": [REVIEWER]}
    assert {n: a.review for n, a in after.items()} == {
        1: before[1].review | pinned | {"finished": iso(finished[1])},
        2: before[2].review | pinned | {"finished": iso(finished[2]), "closedBase": start, "closedHead": heads[2]},
        3: before[3].review | pinned | {"closedBase": start, "closedHead": heads[3]},
        4: before[4].review | pinned | {"closedBase": None, "closedHead": None},
        5: before[5].review | pinned,
        6: before[6].review | pinned,
    }
    assert [list(a.review)[:2] for a in after.values()] == [["format", "reviewers"]] * len(after)
    assert {n: {p: t for p, t in a.files.items() if p != "review.json"} for n, a in after.items()} == {n: {p: t for p, t in b.files.items() if p != "review.json"} for n, b in before.items()}

    g.commit_files(worktrees[2], {"closed.txt": "moved on\n"}, "Go on after it closed")

    assert (server.review(repo.name, 2)["head"], server.review(repo.name, 2)["mergeBase"]) == (heads[2], start)
    assert listed(server, repo, 1)["finished"] == iso(finished[1])


def test_migrate_changes_nothing_in_a_current_review(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second, "open", note("# Add second\n"))
    server.done(repo.name, 2).expect_ok()
    refs_before = g.refs(repo.root)

    migrated = redline(repo.worktree, "migrate")

    assert (migrated.status, migrated.out, migrated.err) == (0, f"migrated 0 reviews of {repo.name}\n", "")
    assert g.refs(repo.root) == refs_before

    older(repo, 1)
    redline.ok(repo.worktree, "migrate")
    migrated_once = g.refs(repo.root)
    again = redline(repo.worktree, "migrate")

    assert (again.status, again.out) == (0, f"migrated 0 reviews of {repo.name}\n")
    assert g.refs(repo.root) == migrated_once


def test_a_migrate_commit_is_no_news_and_no_action(repo, redline, server, note):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    redline.ok(repo.worktree, "reply", tid, note("It exits with 1."))
    replied = iso(g.committer_time(repo.root, "refs/redline/1"))
    active = listed(server, repo)["activity"]
    tip = older(repo, 1)
    head = g.head(repo.worktree)
    g.wait_past(g.committer_time(repo.root, tip))

    redline.ok(repo.worktree, "migrate")

    assert version(repo) != tip
    waited = [redline(repo.worktree, "wait", "-s", tip, "-t", "2"), redline(repo.worktree, "wait", "-t", "2")]
    news = server.get(f"/api/reviews/{repo.name}/1/news?seenVersion={tip}&seenHead={head}").json
    view = server.get(f"/api/reviews/{repo.name}/1?seenVersion={tip}&seenHead={head}").json
    entry = listed(server, repo)

    assert len(migrated_since(repo.root, 1, tip)) == FORMAT - 1
    assert [w.status for w in waited] == [1, 1], [w.out for w in waited]
    assert news == {"commits": 0, "actions": 0}
    assert [t["newEvents"] for t in view["threads"]] == [0]
    assert (entry["status"], entry["new"], entry["newSince"]) == ("needs-input", ["messages"], replied)
    assert entry["activity"] == active

    server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="Thanks.")

    assert listed(server, repo)["new"] == []


def test_migrate_refuses_a_repo_without_a_reviewers_name_and_goes_on(repo, redline, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.forget_identity(other.root)
    names_of_the_repos = git_config({CLIUSER: AGENT})
    redline.ok(other.worktree, "open", note("# Change the other repo\n"), env=names_of_the_repos)
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=names_of_the_repos)
    other_tip = older(other, 1)
    older(repo, 1)

    migrated = redline(tmp_path, "migrate", env=names_of_the_repos)

    assert migrated.status == 1
    assert migrated.out == f"migrated 1 review of {repo.name}\n"
    assert migrated.err.startswith("redline: cannot migrate the reviews of other: ")
    assert WEBUSER in migrated.err
    assert version(other) == other_tip
    assert g.read_review(repo.root, 1).review["reviewers"] == [g.OWNER_NAME]


def test_a_migrated_review_reads_the_same_after_the_webuser_changes(repo, redline, repos_names_server, note):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.git(repo.root, "config", WEBUSER, REVIEWER)
    server = repos_names_server()
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    redline.ok(repo.worktree, "reply", tid, note("It exits with 1."))
    older(repo, 1)
    redline.ok(repo.worktree, "migrate")

    def read() -> tuple:
        entry = listed(server, repo)
        roles = [(e["author"], e["role"]) for e in server.thread(repo.name, 1, tid)["events"]]
        return (entry["status"], entry["new"]), server.get(f"/api/reviews/{repo.name}/1/news").json, roles

    as_migrated = read()
    g.git(repo.root, "config", WEBUSER, "Ada")
    renamed = read()

    assert as_migrated == renamed
    assert as_migrated == (("needs-input", ["messages"]), {"commits": 1, "actions": 2}, [(REVIEWER, "reviewer"), (REVIEWER, "reviewer"), (AGENT, "agent")])

    server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="Ada takes over the review.")

    assert (listed(server, repo)["new"], server.thread(repo.name, 1, tid)["events"][-1]["role"]) == ([], "reviewer")


def test_the_package_ships_the_schemas_of_every_format(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post(f"/api/reviews/{repo.name}/1/notes", {"text": "Waits for review demo/2."}).expect_ok()
    sid = server.post(f"/api/reviews/{repo.name}/1/specs", {"name": "pandas", "python": "3.12", "requirements": ["duckdb", "pandas"]}).expect_ok().json["spec"]
    server.put(f"/api/reviews/{repo.name}/1/specs/{sid}", {"name": "pandas", "python": "3.12", "requirements": ["duckdb==2.0.1", "pandas"]}).expect_ok()
    current = g.read_review(repo.root, 1)
    (note_path,) = [path for path in current.files if path.startswith("notes/")]
    samples = {"review": current.review, "event": next(iter(current.threads.values()))[0], "edit": next(iter(current.edits.values())), "note": json.loads(current.files[note_path]), "spec": json.loads(current.files[f"specs/{sid}.json"])}

    assert sorted(p.name for p in SCHEMAS.iterdir()) == [str(f) for f in range(1, FORMAT + 1)]
    assert [kinds_of(form) for form in range(1, FORMAT + 1)] == [("review", "event", "edit")] * 2 + [("review", "event", "edit", "note")] * 2 + [("review", "event", "edit", "note", "spec")]
    for form in range(1, FORMAT + 1):
        assert sorted(p.name for p in (SCHEMAS / str(form)).iterdir()) == sorted(f"{kind}.schema.json" for kind in kinds_of(form))
        for kind in kinds_of(form):
            schema = json.loads((SCHEMAS / str(form) / f"{kind}.schema.json").read_text())
            assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
            Draft202012Validator.check_schema(schema)
    strict = validators(FORMAT)
    assert strict is not None
    for kind, sample in samples.items():
        assert list(strict[kind].iter_errors(sample)) == [], kind
        assert list(strict[kind].iter_errors(sample | {"unnamed": 1})) != [], kind
    without_format = {k: v for k, v in samples["review"].items() if k not in ("format", "reviewers")}
    assert list(strict["review"].iter_errors(without_format)) != []
    first = validators(1)
    assert first is not None
    assert list(first["review"].iter_errors(without_format)) == []
    assert list(first["review"].iter_errors(samples["review"])) != []
    assert list(first["event"].iter_errors(samples["event"])) != []


def test_migration_takes_valid_format_1_reviews_through_every_step(repo, redline, server, note):
    kinds = ["before projects", "merged before it was timed", "merged", "closed with its span", "closed without", "done", "replaced edits"]
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, f"b{n}", {f"b{n}.txt": f"b{n}\n"}, f"Add b{n}") for n in range(2, len(kinds) + 1)}
    for n, path in worktrees.items():
        redline.ok(path, "open", *(("-p", "redline-format") if n > 1 else ()), note(f"# Review {n}\n"))
        tid = server.new_thread(repo.name, n, path="doc.md" if n == 1 else f"b{n}.txt", side="new", lines=(1, 1), commit=g.head(path), body="Still needed?")
        redline.ok(path, "reply", tid, note("Yes,\u2028and it says so on a line of its own."))
    server.post_all(repo.name, 6, "approve", "Fine.").expect_ok()
    server.done(repo.name, 6).expect_ok()
    head = g.head(worktrees[7])
    first = server.act_ok(repo.name, 7, "direct", "edit", path="b7.txt", commit=head, text="b7\nmore\n").json["edit"]
    server.act_ok(repo.name, 7, "direct", "edit", path="b7.txt", commit=head, text="b7\nmore\nstill more\n", replaces=[first])
    redline.ok(worktrees[7], "pull")
    redline.ok(repo.worktree, "-n", "fork-session", "reply", "-w", "conversation", note("Posted for the reviewer."))
    start = g.commit_of(repo.root, "main")
    for n in worktrees:
        older(repo, n)
    assert [e for events in g.read_review(repo.root, 1).threads.values() for e in events if "through" in e] == []
    assert through_trailers(repo, worktrees) == []
    record = {n: g.read_review(repo.root, n).review for n in worktrees}
    g.rewrite_review(repo.root, 2, record[2] | {"state": "merged", "mergeCommit": start, "mergedBase": start, "mergedHead": g.head(worktrees[2])})
    g.rewrite_review(repo.root, 3, record[3] | {"state": "merged", "mergeCommit": start, "mergedBase": start, "mergedHead": g.head(worktrees[3]), "finished": iso(int(time.time()))})
    g.rewrite_review(repo.root, 4, record[4] | {"state": "closed", "finished": iso(int(time.time())), "closedBase": start, "closedHead": g.head(worktrees[4])})
    g.rewrite_review(repo.root, 5, record[5] | {"state": "closed"})
    tips = {n: version(repo, n) for n in worktrees}

    assert [g.read_review(repo.root, n).review.get("format", 1) for n in worktrees] == [1] * len(kinds)
    assert review_problems(repo.git_dir) == []

    redline.ok(repo.worktree, "migrate")

    steps = {n: migrated_since(repo.root, n, tip) for n, tip in tips.items()}
    assert {n: [g.read_review(repo.root, n, sha).review["format"] for sha in added] for n, added in steps.items()} == {n: list(range(2, FORMAT + 1)) for n in worktrees}
    assert [problem for n, added in steps.items() for form, sha in enumerate(added, start=2) for problem in commit_problems(repo.git_dir, f"review {n} in format {form}", sha)] == []
    assert review_problems(repo.git_dir) == []


def test_migration_takes_valid_format_2_reviews_through_every_step(repo, redline, server, note):
    kinds = ["approved with a pending edit", "done", "replaced edits"]
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, f"b{n}", {f"b{n}.txt": f"b{n}\n"}, f"Add b{n}") for n in range(2, len(kinds) + 1)}
    for n, path in worktrees.items():
        redline.ok(path, "open", "-p", "redline-format", note(f"# Review {n}\n"))
        tid = server.new_thread(repo.name, n, path="doc.md" if n == 1 else f"b{n}.txt", side="new", lines=(1, 1), commit=g.head(path), body="Still needed?")
        redline.ok(path, "reply", tid, note("Yes."))
    server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post_all(repo.name, 1, "approve", "Fine.").expect_ok()
    server.done(repo.name, 2).expect_ok()
    head = g.head(worktrees[3])
    first = server.act_ok(repo.name, 3, "direct", "edit", path="b3.txt", commit=head, text="b3\nmore\n").json["edit"]
    server.act_ok(repo.name, 3, "direct", "edit", path="b3.txt", commit=head, text="b3\nmore\nstill more\n", replaces=[first])
    redline.ok(worktrees[3], "pull")
    redline.ok(worktrees[3], "-n", "fork-session", "reply", "-w", "conversation", note("Posted for the reviewer."))
    listed_before = {n: {k: v for k, v in listed(server, repo, n).items() if k not in ("version", "id")} for n in worktrees}
    tips = {n: g.as_format_2(repo.root, n) for n in worktrees}
    before = {n: g.read_review(repo.root, n) for n in worktrees}

    assert [b.review["format"] for b in before.values()] == [2] * len(kinds)
    assert review_problems(repo.git_dir) == []
    assert through_trailers(repo, worktrees) == []

    redline.ok(repo.worktree, "migrate")

    after = {n: g.read_review(repo.root, n) for n in worktrees}
    steps = {n: migrated_since(repo.root, n, tip) for n, tip in tips.items()}
    assert {n: [g.read_review(repo.root, n, sha).review["format"] for sha in added] for n, added in steps.items()} == {n: list(range(3, FORMAT + 1)) for n in worktrees}
    assert {n: g.read_review(repo.root, n, added[0]).review for n, added in steps.items()} == {n: b.review | {"format": 3} for n, b in before.items()}
    assert [problem for n, added in steps.items() for problem in commit_problems(repo.git_dir, f"review {n} in format 3", added[0])] == []
    assert {n: a.review for n, a in after.items()} == {n: b.review | {"format": FORMAT} for n, b in before.items()}
    assert {n: {p: t for p, t in a.files.items() if p != "review.json"} for n, a in after.items()} == {n: {p: t for p, t in b.files.items() if p != "review.json"} for n, b in before.items()}
    assert {n: {k: v for k, v in listed(server, repo, n).items() if k not in ("version", "id")} for n in worktrees} == listed_before
    assert listed_before[1]["status"] == "approved"
    assert review_problems(repo.git_dir) == []

    signal = {"type": "ready", "author": AGENT, "role": "agent", "at": before[1].threads["conversation"][-1]["at"]}
    second_format, third_format = validators(2), validators(3)
    assert second_format is not None and third_format is not None
    assert list(second_format["event"].iter_errors(signal)) != []
    assert list(third_format["event"].iter_errors(signal)) == []
    assert [list(third_format["event"].iter_errors(signal | change)) != [] for change in ({"role": "reviewer"}, {"body": "Ready."})] == [True, True]
    assert list(third_format["event"].iter_errors({k: v for k, v in signal.items() if k != "role"})) != []


def test_a_migration_takes_no_news_from_an_agent_named_redline(repo, redline, server, note):
    redline.ok(repo.worktree, "-n", "redline", "open", note(g.DESCRIPTION))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Over to you.")
    older(repo, 1)
    redline.ok(repo.worktree, "migrate")

    waited = redline(repo.worktree, "-n", "redline", "wait", "-t", "0")

    assert waited.status == 0, waited.err
    assert "Over to you." in waited.out


def test_list_and_migrate_read_no_names_where_they_start(repo, redline, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    names_of_the_repos = git_config({CLIUSER: AGENT})
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=names_of_the_repos)
    redline.ok(other.worktree, "open", note("# Change the other repo\n"), env=names_of_the_repos)
    older(repo, 1)
    older(other, 1)
    g.git(repo.root, "config", WEBUSER, "an <agent>")
    unchecked = ("-n", "a <name>")

    migrated = redline(repo.worktree, *unchecked, "migrate", env=names_of_the_repos)
    listed_here = redline(repo.worktree, *unchecked, "list", env=names_of_the_repos)

    assert migrated.status == 1
    assert migrated.out == "migrated 1 review of other\n"
    assert migrated.err.startswith(f"redline: cannot migrate the reviews of {repo.name}: ")
    assert WEBUSER in migrated.err
    assert listed_here.status == 0, listed_here.err
    assert "Change the other repo" in listed_here.out
    assert f"{repo.name}: {refused_as_older(repo)}" in listed_here.out.splitlines()


def test_migrate_passes_over_a_ref_that_is_no_review(repo, redline, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    older(repo, 1)
    older(other, 1)
    stray = g.lone_commit(repo.root, "No review")
    g.git(repo.root, "update-ref", "refs/redline/2", stray)

    migrated = redline(tmp_path, "migrate")

    assert (migrated.status, migrated.err) == (0, "")
    assert migrated.out == f"migrated 1 review of {repo.name}\nmigrated 1 review of other\n"
    assert [g.read_review(r.root, 1).review["format"] for r in (repo, other)] == [FORMAT, FORMAT]
    assert g.rev_parse(repo.root, "refs/redline/2") == stray


def test_migrate_refuses_a_review_that_states_no_format_it_knows(redline, note, tmp_path):
    repos = {name: g.make_repo(tmp_path / f"{name}s", name) for name in ("one", "zero", "text", "garbled", "plain")}
    for name, made in repos.items():
        redline.ok(made.worktree, "open", note(f"# Review of {name}\n"))
        older(made, 1)
    record = {name: g.read_review(made.root, 1).review for name, made in repos.items()}
    g.rewrite_review(repos["one"].root, 1, record["one"] | {"format": 1})
    g.rewrite_review(repos["zero"].root, 1, record["zero"] | {"format": 0})
    g.rewrite_review(repos["text"].root, 1, record["text"] | {"format": "2"})
    g.rewrite_review(repos["garbled"].root, 1, "{not json\n")
    tips = {name: version(made) for name, made in repos.items()}
    no_format = "which is no format: a format is a whole number from 1 up"
    reasons = {
        "zero": f"review 1 of zero states the format 0, {no_format}",
        "text": f"review 1 of text states the format '2', {no_format}",
        "garbled": "review 1 of garbled holds a review.json that is no JSON object",
    }

    migrated = redline(tmp_path, "migrate", timeout=30)
    shown = {name: redline(repos[name].worktree, "show") for name in reasons}

    assert migrated.status == 1
    assert migrated.out == "migrated 1 review of one\nmigrated 1 review of plain\n"
    assert migrated.err.splitlines() == [f"redline: cannot migrate the reviews of {name}: {reason}" for name, reason in reasons.items()]
    assert [len(migrated_since(repos[name].root, 1, tips[name])) for name in ("one", "plain")] == [FORMAT - 1, FORMAT - 1]
    assert g.read_review(repos["one"].root, 1).review["format"] == FORMAT
    assert {name: version(repos[name]) for name in reasons} == {name: tips[name] for name in reasons}
    assert {name: (r.status, r.err) for name, r in shown.items()} == {name: (1, f"redline: {reason}\n") for name, reason in reasons.items()}


def test_the_schemas_say_what_redline_writes_and_nothing_else(repo, redline, server, note):
    g.git(repo.root, "config", "remote.origin.url", "")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed, removed), commit=g.merge_base(repo.root, "main", "feature"), body="Was this needed?")
    server.done(repo.name, 1).expect_ok()
    current = g.read_review(repo.root, 1)
    record = current.review
    (opening,) = [events[0] for events in current.threads.values() if events[0]["type"] == "open"]
    strict = validators(FORMAT)
    first = validators(1)
    assert strict is not None and first is not None
    older_record = {k: v for k, v in record.items() if k not in ("format", "reviewers")}
    older_opening = {k: v for k, v in opening.items() if k != "role"}
    without_path = {k: v for k, v in opening["anchor"].items() if k != "path"}

    assert record["origin"] == ""
    for checked, review_json, event in ((strict, record, opening), (first, older_record, older_opening)):
        assert list(checked["review"].iter_errors(review_json)) == []
        assert list(checked["event"].iter_errors(event)) == []
        assert list(checked["event"].iter_errors(event | {"anchor": without_path})) != []
        assert list(checked["event"].iter_errors(event | {"anchor": without_path | {"side": "new"}})) == []
        for field in ("title", "author"):
            assert list(checked["review"].iter_errors(review_json | {field: review_json[field] + "\n"})) != [], field
    second = validators(2)
    assert second is not None
    assert list(strict["review"].iter_errors(record | {"note": "Dropped."})) != []
    assert list(second["review"].iter_errors(record | {"format": 2, "note": "Dropped."})) == []


def test_migrate_refuses_a_review_whose_history_holds_a_record_that_is_no_json(redline, note, tmp_path):
    broken, plain = (g.make_repo(tmp_path / f"{name}s", name) for name in ("broken", "plain"))
    for made in (broken, plain):
        redline.ok(made.worktree, "open", note(f"# Review of {made.name}\n"))
        older(made, 1)
    record = g.read_review(broken.root, 1).review
    g.rewrite_review(broken.root, 1, "{not json\n")
    # Closed as 0.1.0 and 0.2.0 closed a review, so that the migration reads the history for when it finished.
    g.rewrite_review(broken.root, 1, record | {"state": "closed"})
    tip = version(broken)

    migrated = redline(tmp_path, "migrate")

    assert migrated.status == 1
    assert migrated.out == "migrated 1 review of plain\n"
    assert migrated.err == "redline: cannot migrate the reviews of broken: review 1 of broken holds a review.json that is no JSON object\n"
    assert version(broken) == tip
    assert g.read_review(plain.root, 1).review["format"] == FORMAT
