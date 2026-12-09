"""Rules 46, 47, 85 and 117: a review says which format it is in, older ones are migrated and not read differently,
the stored form of a review has a schema, and the state of a review is read by this version's rule whatever format
its past was written in. From format 8 a review is kept in the state repository, and a migration brings the reviews
that a clone keeps in an older format there, each named by its repo's letters and its number, then brings every review
there to format 9, rule 361."""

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
import statefixtures as sf
from conftest import (
    AGENT,
    CLIUSER,
    PRODUCT,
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
from reviewcases import NAMED_HOW, kept_in_the_clone, stored_older

FORMAT = 9
SEVEN = 7
HOUR = 3600
ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src"
TROUBLESHOOTING = (21, 22)
WORDS = "edit-the-guide-the-calculator-and-the-notes"
NOTHING_LEFT = "every review of the clones is in the state repository\n"
# The lines of the step to format 9 inside the state repository, rule 361, words the design leaves to the build.
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads\n"


def to_9(reviews: int) -> str:
    return f"brought {reviews} {'review' if reviews == 1 else 'reviews'} to format 9 in the state repository"


# What a review's record holds from format 8 on, and no record of a clone held before; format 9 holds no clone.
STORE_ONLY = ("product", "labels", "clone", "found", "formerly")
# The fields of a listing's entry that a migration changes: the name, the opening commit, the version and where the
# review was made from.
RENAMED = ("name", "opening", "version", "formerly")


def store_of(isolated) -> Path:
    return sf.state_path(isolated)


def opened(coduck, cwd: Path, note, text: str, *args: str, env: dict | None = None) -> str:
    """Opens a review of the branch checked out in cwd with the description text, and answers its name."""
    return coduck.opened(coduck(cwd, "review", "new", *args, note(text), env=env))


def older(store: Path, name: str, repo, number: int, form: int = 1, project: str | None = None) -> str:
    """The review named name as a version before 1.0.0 kept it: review number of the repo, in format form, made from
    the store's review, which is gone from the store after. Answers its tip in the repo."""
    tip = g.as_format_7(store, name, repo.root, number, project)
    return tip if form == SEVEN else g.AS_FORMAT[form](repo.root, number)


def list_clones(isolated, *git_dirs: Path) -> None:
    """The list of registered repos that versions before 1.0.0 kept, which the migration reads to find the clones."""
    isolated.repos_file.parent.mkdir(parents=True, exist_ok=True)
    isolated.repos_file.write_text("".join(f"{path}\n" for path in git_dirs))


def git_dir_of(repo) -> Path:
    return repo.git_dir.resolve()


def migrated_since(store: Path, name: str, tip: str) -> list[str]:
    """The commits of the review named name in the store after tip, oldest first."""
    chain = g.history(store, g.review_ref(name))
    return chain[: chain.index(tip)][::-1]


def moved_line(repo, number: int, name: str) -> str:
    """The line the migration prints for a review it brought into the state repository."""
    return f"{repo.name}/{number}: review {name}, product {PRODUCT}"


def as_stored(record: dict, formerly: str, span: tuple[str | None, str | None]) -> dict:
    """What the record of a review of a clone becomes in the state repository, in format 9: without its format of
    before, its repo and its project, with the product its clone's origin fits, the URL it was found by and its address
    of before, its base by its branch name and the span it records, its head and its merge base, rule 361."""
    kept = {key: value for key, value in record.items() if key not in ("format", "repo", "project")}
    named = {"base": record["base"].removeprefix("refs/heads/"), "head": span[0], "mergeBase": span[1]}
    return kept | {"format": FORMAT, "product": PRODUCT, "found": {"url": g.ORIGIN}, "formerly": formerly} | named


def seven_of(record: dict, repo: str) -> dict:
    """The record of format 9 as format 7 held it: with the repo's name, without what formats 8 and 9 added, and its
    base a full ref."""
    made: dict = {}
    for key, value in record.items():
        if key not in STORE_ONLY + g.OF_FORMAT_9:
            made[key] = SEVEN if key == "format" else g.full_ref(value) if key == "base" else value
        if key == "reviewers":
            made["repo"] = repo
    return made


def refused_as_older(name: str, form: int = 1) -> str:
    return stored_older(name, form)


def iso(when: int) -> str:
    return datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/coduck/{number}")


def without(found: dict, *names: str) -> dict:
    return {k: v for k, v in found.items() if k not in names}


def through_trailers(git_dir: Path, refs: list[str]) -> list[str]:
    """The Through trailers that any commit of the refs carries."""
    return [line for ref in refs for sha in g.history(git_dir, ref) for line in g.trailers(git_dir, sha) if line.startswith("Through:")]


def test_a_new_review_is_in_the_current_format(repo, coduck, server, note, isolated):
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    store = store_of(isolated)
    opening = g.read_review(store, name).review
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")

    assert (opening["format"], opening["reviewers"], opening["product"]) == (FORMAT, [], PRODUCT)
    assert [key for key in ("repo", "project", "clone") if key in opening] == []
    assert g.read_review(store, name).review == opening
    assert json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)["review"]["format"] == FORMAT
    assert g.refs(repo.root, "refs/coduck/") == {}


def test_every_review_commit_names_the_version_that_wrote_it(repo, coduck, server, note, isolated):
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    store = store_of(isolated)
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("An answer."))

    assert [g.trailers(store, sha)[-1] for sha in g.history(store, g.review_ref(name))] == [f"Coduck: {VERSION}"] * 3

    # The interpreter the virtual environment was made from has no CoDuck installed, so it runs the source alone.
    python = Path(sys.base_prefix) / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}"
    answer = note("An answer from the source.")
    from_source = subprocess.run([python, "-m", "coduck", "review", "reply", "conversation", answer], cwd=repo.worktree, env=environment({"PYTHONPATH": str(SOURCE)}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)

    assert from_source.returncode == 0, from_source.stderr
    assert g.trailers(store, g.review_ref(name))[-1] == "Role: agent"
    assert not any(line.startswith("Coduck:") for line in g.trailers(store, g.review_ref(name)))


@pytest.mark.parametrize("form", range(1, SEVEN + 1))
def test_a_review_a_clone_keeps_in_an_older_format_is_read_once_migrated(repo, coduck, server, note, isolated, form):
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    store = store_of(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    older(store, name, repo, 1, form)
    kept = f"coduck: {kept_in_the_clone(g.BRANCH, 'refs/coduck/1')}\n"
    plain = g.branch_worktree(repo, "plain", {"plain.txt": "plain\n"}, "Add a plain file")
    refs_before = g.refs(repo.root)
    status_before = g.status(repo.worktree)

    commands = [
        coduck(repo.worktree, "review", "show"),
        coduck(repo.worktree, "review", "show", "-u"),
        coduck(repo.worktree, "review", "reply", tid, note("Status 1.")),
        coduck(repo.worktree, "review", "wait", "-t", "1"),
        coduck(repo.worktree, "review", "pull"),
        coduck(repo.worktree, "review", "text", note(g.DESCRIPTION)),
        coduck(repo.worktree, "review", "done"),
    ]
    by_number = coduck(repo.worktree, "review", "show", "-r", "1")
    of_another_branch = coduck(plain, "review", "show")

    assert [(r.status, r.out, r.err) for r in commands] == [(1, "", kept)] * len(commands)
    assert sf.outcome(of_another_branch) == (1, "", f"coduck: branch plain has no open review of product {PRODUCT}\n")
    assert (by_number.status, by_number.err) == (1, f"coduck: there is no review 1: {NAMED_HOW}\n")
    assert server.get(f"/api/reviews/{name}").status == 404
    assert server.reviews() == {"reviews": []}
    assert g.refs(repo.root) == refs_before
    assert g.status(repo.worktree) == status_before

    migrated = coduck(repo.worktree, "state", "migrate")
    moved = f"demo1-{WORDS}"

    assert (migrated.status, migrated.err) == (0, "")
    assert migrated.out.splitlines()[0] == moved_line(repo, 1, moved)
    assert g.refs(repo.root, "refs/coduck/") == {}
    assert coduck(repo.worktree, "review", "show").status == 0
    assert server.get(f"/api/reviews/{moved}").status == 200
    coduck.ok(repo.worktree, "review", "reply", tid, note("Status 1."))
    coduck.ok(repo.worktree, "review", "pull")


def test_a_review_in_a_newer_format_is_refused(repo, coduck, server, note, isolated):
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    store = store_of(isolated)
    g.rewrite_review(store, name, g.read_review(store, name).review | {"format": FORMAT + 1})
    refs_before = g.refs(store)
    newer = f"review {name} is in format {FORMAT + 1}, written by a newer CoDuck"

    shown = coduck(repo.worktree, "review", "show", "-r", name)
    replied = coduck(repo.worktree, "review", "reply", "-r", name, "conversation", note("Hello?"))
    read = server.get(f"/api/reviews/{name}")
    migrated = coduck(repo.worktree, "state", "migrate")

    assert [(r.status, r.err) for r in (shown, replied)] == [(1, f"coduck: {newer}\n")] * 2
    assert (read.status, read.json["error"]) == (409, newer)
    assert (migrated.status, migrated.out, migrated.err) == (0, NOTHING_LEFT + IN_FORMAT, "")
    assert g.refs(store) == refs_before


def test_a_review_in_format_7_in_the_store_is_refused_as_one_this_version_does_not_read(repo, coduck, server, note, isolated, tmp_path):
    first = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    second_tree = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second = opened(coduck, second_tree, note, "# Add second\n")
    store = store_of(isolated)
    g.rewrite_review(store, second, seven_of(g.read_review(store, second).review, repo.name))
    refs_before = g.refs(store)
    refused = refused_as_older(second, SEVEN)
    path = f"/api/reviews/{second}"

    commands = [
        coduck(tmp_path, "review", "show", "-r", second),
        coduck(tmp_path, "review", "show", "-r", second, "-u"),
        coduck(tmp_path, "review", "reply", "-r", second, "conversation", note("Still there?")),
        coduck(tmp_path, "review", "note", "add", "-r", second, note("A fact.")),
        coduck(tmp_path, "review", "wait", "-r", second, "-t", "1"),
        coduck(tmp_path, "review", "done", "-r", second),
    ]
    answers = [
        server.get(path),
        server.get(f"{path}/version"),
        server.get(f"{path}/news"),
        server.act(second, "direct", "reply", thread="conversation", body="Still there?"),
        server.act(second, "scratch", "reply", thread="conversation", body="A draft."),
        server.done(second),
    ]
    entries = server.reviews()["reviews"]
    printed = coduck(tmp_path, "review", "list")
    problems = coduck(tmp_path, "state", "problems")

    assert [(r.status, r.out, r.err) for r in commands] == [(1, "", f"coduck: {refused}\n")] * len(commands)
    assert [(a.status, a.json["error"]) for a in answers] == [(409, refused)] * len(answers)
    assert [e for e in entries if e["name"] == second] == [{"name": second, "refused": refused}]
    assert server.entry(first)["status"] == "needs-input"
    assert printed.status == 0, printed.err
    assert printed.out.splitlines()[-1] == f"{second}: {refused}"
    assert first in printed.out
    assert problems.status == 1
    assert second in problems.out
    assert g.refs(store) == refs_before


def test_migrate_brings_every_review_of_every_clone_into_the_store(repo, coduck, server, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    current = g.make_repo(tmp_path / "currents", "current")
    gone = g.make_repo(tmp_path / "gones", "gone")
    store = store_of(isolated)
    # Each review of the branch feature of the product leaves the store before the next is opened, rule 344.
    first = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    first_tip = older(store, first, repo, 1)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    added = opened(coduck, second, note, "# Add second\n")
    server.done(added).expect_ok()
    changed = opened(coduck, other.worktree, note, "# Change the other repo\n")
    changed_tip = older(store, changed, other, 1)
    other_second = g.branch_worktree(other, "second", {"second.txt": "second\n"}, "Add second")
    other_added = opened(coduck, other_second, note, "# Add the other second\n")
    lost = opened(coduck, gone.worktree, note, "# A repo that goes away\n")
    older(store, lost, gone, 1)
    kept = opened(coduck, current.worktree, note, "# Change the current repo\n")
    tips = {
        (repo, 1, f"demo1-{WORDS}"): first_tip,
        (repo, 2, "demo2-add-second"): older(store, added, repo, 2),
        (other, 1, "other1-change-the-other-repo"): changed_tip,
        (other, 2, "other2-add-the-other-second"): older(store, other_added, other, 2, form=2),
    }
    steps = {f"demo1-{WORDS}": FORMAT - 1, "demo2-add-second": FORMAT - 1, "other1-change-the-other-repo": FORMAT - 1, "other2-add-the-other-second": FORMAT - 2}
    kept_tip = sf.reviews(store)[kept]
    gone_dir = git_dir_of(gone)
    list_clones(isolated, git_dir_of(repo), git_dir_of(other), git_dir_of(current), gone_dir)
    shutil.rmtree(tmp_path / "gones")

    migrated = coduck(tmp_path, "state", "migrate")
    lines = migrated.out.splitlines()

    assert (migrated.status, migrated.err) == (0, "")
    assert [moved_line(made, number, name) for made, number, name in tips if moved_line(made, number, name) not in lines] == []
    assert [line for line in lines if str(gone_dir) in line] != []
    assert lines[-2].startswith("moved 4 reviews of 2 clones into the state repository")
    assert lines[-1] == to_9(4)
    for (made, number, name), tip in tips.items():
        added_commits = migrated_since(store, name, tip)
        assert len(added_commits) == steps[name], name
        assert g.commit_info(store, added_commits[0]).parents == [tip]
        for sha in added_commits:
            commit = g.commit_info(store, sha)
            assert (commit.author_name, commit.author_email, commit.committer_name) == ("coduck", "", "coduck")
            assert commit.message.split("\n")[0] == "migrate by coduck"
            assert not any(line.startswith("Role:") for line in g.trailers(store, sha))
        # The step to format 9 names no version, so that two copies that migrate make the same commit, rule 361.
        assert [g.trailers(store, sha)[-1] for sha in added_commits[:-1]] == [f"Coduck: {VERSION}"] * (len(added_commits) - 1)
        assert g.trailers(store, added_commits[-1])[-1].startswith("Action: ")
        assert not any(line.startswith("Coduck:") for line in g.trailers(store, added_commits[-1]))
        assert [g.read_review(store, name, sha).review["format"] for sha in added_commits] == list(range(FORMAT - len(added_commits) + 1, FORMAT + 1))
    assert sf.reviews(store)[kept] == kept_tip
    assert [g.refs(made.root, "refs/coduck/") for made in (repo, other)] == [{}, {}]


def test_migrate_pins_the_reviewer_and_what_older_reviews_lack(repo, coduck, server, note, isolated):
    names = ["merged", "closed", "spanless", "branchless", "done", "open"]
    store = store_of(isolated)
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for n, name in enumerate(names[1:], start=2)}
    stored = {n: opened(coduck, path, note, f"# Review {n}\n") for n, path in worktrees.items()}
    server.done(stored[5]).expect_ok()
    for n in worktrees:
        older(store, stored[n], repo, n)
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

    coduck.ok(repo.worktree, "state", "migrate")

    moved = {n: f"demo{n}-review-{n}" for n in worktrees}
    after = {n: g.read_review(store, moved[n]) for n in worktrees}
    pinned = {"reviewers": [REVIEWER]}
    done = (before[5].review["doneHead"], before[5].review["doneBase"])
    assert {n: a.review for n, a in after.items()} == {
        1: as_stored(before[1].review | pinned | {"finished": iso(finished[1])}, "demo/1", (heads[1], start)),
        2: as_stored(before[2].review | pinned | {"finished": iso(finished[2]), "closedBase": start, "closedHead": heads[2]}, "demo/2", (heads[2], start)),
        3: as_stored(before[3].review | pinned | {"closedBase": start, "closedHead": heads[3]}, "demo/3", (heads[3], start)),
        4: as_stored(before[4].review | pinned | {"closedBase": None, "closedHead": None}, "demo/4", (None, None)),
        5: as_stored(before[5].review | pinned, "demo/5", done),
        6: as_stored(before[6].review | pinned, "demo/6", (heads[6], start)),
    }
    assert [list(a.review)[:2] for a in after.values()] == [["format", "reviewers"]] * len(after)
    assert {n: without(a.files, "review.json") for n, a in after.items()} == {n: without(b.files, "review.json") for n, b in before.items()}

    g.commit_files(worktrees[2], {"closed.txt": "moved on\n"}, "Go on after it closed")

    assert (server.review(moved[2])["head"], server.review(moved[2])["mergeBase"]) == (heads[2], start)
    assert server.entry(moved[1])["finished"] == iso(finished[1])


def test_migrate_changes_nothing_in_a_current_review(repo, coduck, server, note, isolated):
    store = store_of(isolated)
    first = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    server.done(opened(coduck, second, note, "# Add second\n")).expect_ok()
    refs_before = g.refs(store)

    migrated = coduck(repo.worktree, "state", "migrate")

    assert (migrated.status, migrated.out, migrated.err) == (0, NOTHING_LEFT + IN_FORMAT, "")
    assert g.refs(store) == refs_before

    older(store, first, repo, 1)
    coduck.ok(repo.worktree, "state", "migrate")
    migrated_once, clone_once = g.refs(store), g.refs(repo.root)
    again = coduck(repo.worktree, "state", "migrate")

    assert (again.status, again.out, again.err) == (0, NOTHING_LEFT + IN_FORMAT, "")
    assert (g.refs(store), g.refs(repo.root)) == (migrated_once, clone_once)


def test_a_migrate_commit_is_no_news_and_no_action(repo, coduck, server, note, isolated):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    store = store_of(isolated)
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It exits with 1."))
    replied = iso(g.committer_time(store, g.review_ref(name)))
    active = server.entry(name)["activity"]
    tip = older(store, name, repo, 1)
    head = g.head(repo.worktree)
    g.wait_past(g.committer_time(repo.root, tip))

    coduck.ok(repo.worktree, "state", "migrate")

    moved = f"demo1-{WORDS}"
    assert g.commit_of(store, g.review_ref(moved)) != tip
    waited = [coduck(repo.worktree, "review", "wait", "-s", tip, "-t", "2"), coduck(repo.worktree, "review", "wait", "-t", "2")]
    news = server.get(f"/api/reviews/{moved}/news?seenVersion={tip}&seenHead={head}").json
    view = server.get(f"/api/reviews/{moved}?seenVersion={tip}&seenHead={head}").json
    entry = server.entry(moved)

    assert len(migrated_since(store, moved, tip)) == FORMAT - 1
    assert [w.status for w in waited] == [1, 1], [w.out for w in waited]
    assert news == {"commits": 0, "actions": 0}
    assert [t["newEvents"] for t in view["threads"]] == [0]
    assert (entry["status"], entry["new"], entry["newSince"]) == ("needs-input", ["messages"], replied)
    assert entry["activity"] == active

    server.act_ok(moved, "direct", "reply", thread=tid, body="Thanks.")

    assert server.entry(moved)["new"] == []


def test_migrate_takes_the_reviewers_name_from_the_state_repository_and_moves_nothing_without_one(repo, coduck, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.forget_identity(other.root)
    store = store_of(isolated)
    names_of_the_repos = git_config({CLIUSER: AGENT})
    # The review of the branch feature of the product leaves the store before the next is opened, rule 344.
    on_other = opened(coduck, other.worktree, note, "# Change the other repo\n", env=names_of_the_repos)
    other_tip = older(store, on_other, other, 1)
    on_demo = opened(coduck, repo.worktree, note, g.DESCRIPTION, env=names_of_the_repos)
    tips = {"demo": older(store, on_demo, repo, 1), "other": other_tip}
    list_clones(isolated, git_dir_of(repo), git_dir_of(other))
    # A clone's own configuration names no reviewer any more, its user.name of the fixture neither.
    g.git(repo.root, "config", WEBUSER, "Clone Reviewer")

    refused = coduck(tmp_path, "state", "migrate", env=names_of_the_repos)

    assert refused.status == 1
    assert [line.split(": ", 2)[1] for line in refused.err.splitlines()] == ["cannot migrate the reviews of demo", "cannot migrate the reviews of other"]
    assert all(WEBUSER in line for line in refused.err.splitlines())
    assert sf.reviews(store) == {}
    assert (version(repo), version(other)) == (tips["demo"], tips["other"])

    g.git(store, "config", WEBUSER, "Store Reviewer")
    migrated = coduck(tmp_path, "state", "migrate", env=names_of_the_repos)

    assert (migrated.status, migrated.err) == (0, "")
    assert [g.read_review(store, name).review["reviewers"] for name in sorted(sf.reviews(store))] == [["Store Reviewer"]] * 2


def test_a_migrated_review_reads_the_same_after_the_webuser_changes(repo, coduck, repos_names_server, note, isolated):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    store = store_of(isolated)
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    g.git(store, "config", WEBUSER, REVIEWER)
    # Were the clone's own name read, the server would write under it.
    g.git(repo.root, "config", WEBUSER, "Clone Reviewer")
    server = repos_names_server()
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It exits with 1."))
    older(store, name, repo, 1)
    coduck.ok(repo.worktree, "state", "migrate")
    moved = f"demo1-{WORDS}"

    def read() -> tuple:
        entry = server.entry(moved)
        roles = [(e["author"], e["role"]) for e in server.thread(moved, tid)["events"]]
        return (entry["status"], entry["new"]), server.get(f"/api/reviews/{moved}/news").json, roles

    as_migrated = read()
    g.git(store, "config", WEBUSER, "Ada")
    renamed = read()

    assert as_migrated == renamed
    assert as_migrated == (("needs-input", ["messages"]), {"commits": 1, "actions": 2}, [(REVIEWER, "reviewer"), (REVIEWER, "reviewer"), (AGENT, "agent")])

    server.act_ok(moved, "direct", "reply", thread=tid, body="Ada takes over the review.")

    assert (server.entry(moved)["new"], server.thread(moved, tid)["events"][-1]["role"]) == ([], "reviewer")


def test_the_package_ships_the_schemas_of_every_format(repo, coduck, server, note, isolated):
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    store = store_of(isolated)
    server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post(f"/api/reviews/{name}/notes", {"text": "Waits for review 2."}).expect_ok()
    sid = server.post(f"/api/reviews/{name}/specs", {"name": "pandas", "python": "3.12", "requirements": ["duckdb", "pandas"]}).expect_ok().json["spec"]
    server.put(f"/api/reviews/{name}/specs/{sid}", {"name": "pandas", "python": "3.12", "requirements": ["duckdb==2.0.1", "pandas"]}).expect_ok()
    current = g.read_review(store, name)
    (note_path,) = [path for path in current.files if path.startswith("notes/")]
    samples = {"review": current.review, "event": next(iter(current.threads.values()))[0], "edit": next(iter(current.edits.values())), "note": json.loads(current.files[note_path]), "spec": json.loads(current.files[f"specs/{sid}.json"])}

    assert sorted(p.name for p in SCHEMAS.iterdir()) == [str(f) for f in range(1, FORMAT + 1)]
    assert [kinds_of(form) for form in range(1, FORMAT + 1)] == [("review", "event", "edit")] * 2 + [("review", "event", "edit", "note")] * 2 + [("review", "event", "edit", "note", "spec")] * 5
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
    without_format = without(seven_of(samples["review"], repo.name), "format", "reviewers")
    assert list(strict["review"].iter_errors(without_format)) != []
    first = validators(1)
    assert first is not None
    assert list(first["review"].iter_errors(without_format)) == []
    assert list(first["review"].iter_errors(samples["review"])) != []
    assert list(first["event"].iter_errors(samples["event"])) != []


def test_migration_takes_valid_format_1_reviews_through_every_step(repo, coduck, server, note, isolated):
    kinds = ["before projects", "merged before it was timed", "merged", "closed with its span", "closed without", "done", "replaced edits"]
    store = store_of(isolated)
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, f"b{n}", {f"b{n}.txt": f"b{n}\n"}, f"Add b{n}") for n in range(2, len(kinds) + 1)}
    stored = {}
    for n, path in worktrees.items():
        stored[n] = opened(coduck, path, note, f"# Review {n}\n")
        tid = server.new_thread(stored[n], path="doc.md" if n == 1 else f"b{n}.txt", side="new", lines=(1, 1), commit=g.head(path), body="Still needed?")
        coduck.ok(path, "review", "reply", tid, note("Yes,\u2028and it says so on a line of its own."))
    server.post_all(stored[6], "approve", "Fine.").expect_ok()
    server.done(stored[6]).expect_ok()
    head = g.head(worktrees[7])
    first = server.act_ok(stored[7], "direct", "edit", path="b7.txt", commit=head, text="b7\nmore\n").json["edit"]
    server.act_ok(stored[7], "direct", "edit", path="b7.txt", commit=head, text="b7\nmore\nstill more\n", replaces=[first])
    coduck.ok(worktrees[7], "review", "pull")
    coduck.ok(repo.worktree, "-n", "fork-session", "review", "reply", "-w", "conversation", note("Posted for the reviewer."))
    start = g.commit_of(repo.root, "main")
    for n in worktrees:
        older(store, stored[n], repo, n, project="coduck-format" if n > 1 else None)
    assert [e for events in g.read_review(repo.root, 1).threads.values() for e in events if "through" in e] == []
    assert through_trailers(repo.root, [f"refs/coduck/{n}" for n in worktrees]) == []
    record = {n: g.read_review(repo.root, n).review for n in worktrees}
    g.rewrite_review(repo.root, 2, record[2] | {"state": "merged", "mergeCommit": start, "mergedBase": start, "mergedHead": g.head(worktrees[2])})
    g.rewrite_review(repo.root, 3, record[3] | {"state": "merged", "mergeCommit": start, "mergedBase": start, "mergedHead": g.head(worktrees[3]), "finished": iso(int(time.time()))})
    g.rewrite_review(repo.root, 4, record[4] | {"state": "closed", "finished": iso(int(time.time())), "closedBase": start, "closedHead": g.head(worktrees[4])})
    g.rewrite_review(repo.root, 5, record[5] | {"state": "closed"})
    tips = {n: version(repo, n) for n in worktrees}

    assert [g.read_review(repo.root, n).review.get("format", 1) for n in worktrees] == [1] * len(kinds)
    assert review_problems(repo.git_dir) == []

    coduck.ok(repo.worktree, "state", "migrate")

    steps = {n: migrated_since(store, f"demo{n}-review-{n}", tip) for n, tip in tips.items()}
    assert {n: [g.read_review(store, f"demo{n}-review-{n}", sha).review["format"] for sha in added] for n, added in steps.items()} == {n: list(range(2, FORMAT + 1)) for n in worktrees}
    assert [problem for n, added in steps.items() for form, sha in enumerate(added, start=2) for problem in commit_problems(store, f"review demo{n} in format {form}", sha)] == []
    assert review_problems(store) == []
    assert g.refs(repo.root, "refs/coduck/") == {}


def test_migration_takes_valid_format_2_reviews_through_every_step(repo, coduck, server, note, isolated):
    kinds = ["approved with a pending edit", "done", "replaced edits"]
    store = store_of(isolated)
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, f"b{n}", {f"b{n}.txt": f"b{n}\n"}, f"Add b{n}") for n in range(2, len(kinds) + 1)}
    stored = {}
    for n, path in worktrees.items():
        stored[n] = opened(coduck, path, note, f"# Review {n}\n")
        tid = server.new_thread(stored[n], path="doc.md" if n == 1 else f"b{n}.txt", side="new", lines=(1, 1), commit=g.head(path), body="Still needed?")
        coduck.ok(path, "review", "reply", tid, note("Yes."))
    server.act_ok(stored[1], "scratch", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post_all(stored[1], "approve", "Fine.").expect_ok()
    server.done(stored[2]).expect_ok()
    start = g.merge_base(repo.root, "main", g.BRANCH)
    head = g.head(worktrees[3])
    first = server.act_ok(stored[3], "direct", "edit", path="b3.txt", commit=head, text="b3\nmore\n").json["edit"]
    server.act_ok(stored[3], "direct", "edit", path="b3.txt", commit=head, text="b3\nmore\nstill more\n", replaces=[first])
    coduck.ok(worktrees[3], "review", "pull")
    coduck.ok(worktrees[3], "-n", "fork-session", "review", "reply", "-w", "conversation", note("Posted for the reviewer."))
    listed_before = {n: without(server.entry(stored[n]), *RENAMED) for n in worktrees}
    tips = {n: older(store, stored[n], repo, n, form=2) for n in worktrees}
    before = {n: g.read_review(repo.root, n) for n in worktrees}

    assert [b.review["format"] for b in before.values()] == [2] * len(kinds)
    assert review_problems(repo.git_dir) == []
    assert through_trailers(repo.root, [f"refs/coduck/{n}" for n in worktrees]) == []

    coduck.ok(repo.worktree, "state", "migrate")

    moved = {n: f"demo{n}-review-{n}" for n in worktrees}
    after = {n: g.read_review(store, moved[n]) for n in worktrees}
    steps = {n: migrated_since(store, moved[n], tip) for n, tip in tips.items()}
    spans = {1: (g.head(repo.worktree), start), 2: (before[2].review["doneHead"], before[2].review["doneBase"]), 3: (g.head(worktrees[3]), start)}
    assert {n: [g.read_review(store, moved[n], sha).review["format"] for sha in added] for n, added in steps.items()} == {n: list(range(3, FORMAT + 1)) for n in worktrees}
    assert {n: g.read_review(store, moved[n], added[0]).review for n, added in steps.items()} == {n: b.review | {"format": 3} for n, b in before.items()}
    assert [problem for n, added in steps.items() for problem in commit_problems(store, f"review {moved[n]} in format 3", added[0])] == []
    assert {n: a.review for n, a in after.items()} == {n: as_stored(b.review, f"demo/{n}", spans[n]) for n, b in before.items()}
    assert {n: without(a.files, "review.json") for n, a in after.items()} == {n: without(b.files, "review.json") for n, b in before.items()}
    assert {n: without(server.entry(moved[n]), *RENAMED) for n in worktrees} == listed_before
    assert listed_before[1]["status"] == "approved"
    assert review_problems(store) == []

    signal = {"type": "ready", "author": AGENT, "role": "agent", "at": before[1].threads["conversation"][-1]["at"]}
    second_format, third_format = validators(2), validators(3)
    assert second_format is not None and third_format is not None
    assert list(second_format["event"].iter_errors(signal)) != []
    assert list(third_format["event"].iter_errors(signal)) == []
    assert [list(third_format["event"].iter_errors(signal | change)) != [] for change in ({"role": "reviewer"}, {"body": "Ready."})] == [True, True]
    assert list(third_format["event"].iter_errors({k: v for k, v in signal.items() if k != "role"})) != []


def test_a_migration_takes_no_news_from_an_agent_named_coduck(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "-n", "coduck", "review", "new", note(g.DESCRIPTION)))
    server.act_ok(name, "direct", "reply", thread="conversation", body="Over to you.")
    older(store_of(isolated), name, repo, 1)
    coduck.ok(repo.worktree, "state", "migrate")

    waited = coduck(repo.worktree, "-n", "coduck", "review", "wait", "-t", "0")

    assert waited.status == 0, waited.err
    assert "Over to you." in waited.out


def test_list_and_migrate_read_no_names_where_they_start(repo, coduck, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    store = store_of(isolated)
    names_of_the_repos = git_config({CLIUSER: AGENT})
    # The review of the branch feature of the product leaves the store before the next is opened, rule 344.
    on_demo = opened(coduck, repo.worktree, note, g.DESCRIPTION, env=names_of_the_repos)
    older(store, on_demo, repo, 1)
    on_other = opened(coduck, other.worktree, note, "# Change the other repo\n", env=names_of_the_repos)
    older(store, on_other, other, 1)
    list_clones(isolated, git_dir_of(repo), git_dir_of(other))
    # Neither the name -n gives nor one of the clone the command starts in is read, valid or not.
    g.git(repo.root, "config", WEBUSER, "an <agent>")
    g.git(store, "config", WEBUSER, REVIEWER)
    unchecked = ("-n", "a <name>")

    migrated = coduck(repo.worktree, *unchecked, "state", "migrate", env=names_of_the_repos)
    listed_here = coduck(repo.worktree, *unchecked, "review", "list", env=names_of_the_repos)

    assert (migrated.status, migrated.err) == (0, "")
    assert [g.read_review(store, name).review["reviewers"] for name in sorted(sf.reviews(store))] == [[REVIEWER]] * 2
    assert (listed_here.status, listed_here.err) == (0, "")


def test_migrate_passes_over_a_ref_that_is_no_review(repo, coduck, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    store = store_of(isolated)
    older(store, opened(coduck, repo.worktree, note, g.DESCRIPTION), repo, 1)
    older(store, opened(coduck, other.worktree, note, "# Change the other repo\n"), other, 1)
    stray = g.lone_commit(repo.root, "No review")
    g.git(repo.root, "update-ref", "refs/coduck/2", stray)
    list_clones(isolated, git_dir_of(repo), git_dir_of(other))

    migrated = coduck(tmp_path, "state", "migrate")

    assert (migrated.status, migrated.err) == (0, "")
    assert migrated.out.splitlines()[:2] == [moved_line(repo, 1, f"demo1-{WORDS}"), moved_line(other, 1, "other1-change-the-other-repo")]
    assert [g.read_review(store, name).review["format"] for name in (f"demo1-{WORDS}", "other1-change-the-other-repo")] == [FORMAT, FORMAT]
    assert g.refs(repo.root, "refs/coduck/") == {"refs/coduck/2": stray}


def test_migrate_refuses_a_review_that_states_no_format_it_knows(coduck, note, isolated, tmp_path):
    store = store_of(isolated)
    sf.seed(isolated, sf.REVIEWED)
    repos = {name: g.make_repo(tmp_path / f"{name}s", name) for name in ("one", "zero", "text", "garbled", "plain")}
    for name, made in repos.items():
        older(store, opened(coduck, made.worktree, note, f"# Review of {name}\n"), made, 1)
    record = {name: g.read_review(made.root, 1).review for name, made in repos.items()}
    g.rewrite_review(repos["one"].root, 1, record["one"] | {"format": 1})
    g.rewrite_review(repos["zero"].root, 1, record["zero"] | {"format": 0})
    g.rewrite_review(repos["text"].root, 1, record["text"] | {"format": "2"})
    g.rewrite_review(repos["garbled"].root, 1, "{not json\n")
    tips = {name: version(made) for name, made in repos.items()}
    list_clones(isolated, *(git_dir_of(made) for made in repos.values()))
    no_format = "which is no format: a format is a whole number from 1 up"
    reasons = {
        "zero": f"review 1 of zero states the format 0, {no_format}",
        "text": f"review 1 of text states the format '2', {no_format}",
        "garbled": "review 1 of garbled holds a review.json that is no JSON object",
    }

    migrated = coduck(tmp_path, "state", "migrate", timeout=30)

    assert migrated.status == 1
    assert migrated.err.splitlines() == [f"coduck: cannot migrate the reviews of {name}: {reason}" for name, reason in reasons.items()]
    assert sf.reviews(store) == {}
    assert [g.read_review(repos[name].root, 1).review["format"] for name in ("one", "plain")] == [SEVEN, SEVEN]
    assert {name: version(repos[name]) for name in reasons} == {name: tips[name] for name in reasons}


def test_the_schemas_say_what_coduck_writes_and_nothing_else(repo, coduck, server, note, isolated):
    g.git(repo.root, "config", "remote.origin.url", "")
    store = store_of(isolated)
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", PRODUCT)
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    server.new_thread(name, path="doc.md", side="old", lines=(removed, removed), commit=g.merge_base(repo.root, "main", "feature"), body="Was this needed?")
    server.done(name).expect_ok()
    current = g.read_review(store, name)
    record = current.review
    (opening,) = [events[0] for events in current.threads.values() if events[0]["type"] == "open"]
    strict = validators(FORMAT)
    first = validators(1)
    assert strict is not None and first is not None
    older_record = without(seven_of(record, repo.name), "format", "reviewers")
    older_opening = without(opening, "role")
    without_path = without(opening["anchor"], "path")

    assert (record["origin"], "found" in record) == ("", False)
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
    assert list(second["review"].iter_errors(older_record | {"format": 2, "reviewers": [], "note": "Dropped."})) == []


def test_format_9_records_validate(repo, coduck, server, note, isolated, tmp_path):
    store = store_of(isolated)
    # A review named before 1.5.0 changes its product, rule 345.
    name = g.named_before(store, opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page"))
    head = g.head(repo.worktree)
    coduck.ok(tmp_path, "product", "new", "-t", "CoDuck's page")
    coduck.ok(repo.worktree, "review", "set", "product", "2-coducks-page")
    coduck.ok(repo.worktree, "review", "add", "labels", "bug")
    coduck.ok(repo.worktree, "review", "remove", "labels", "page")
    whole = server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body="Is the list needed?")
    current = g.read_review(store, name)
    record = current.review
    conversation = current.threads["conversation"]
    (changed,) = [e for e in conversation if e["type"] == "product"]
    labelled = [e for e in conversation if e["type"] == "labels"]
    opening = current.threads[whole][0]
    strict, seven = validators(FORMAT), validators(SEVEN)
    assert strict is not None and seven is not None

    assert (record["product"], record["labels"], record["found"], "clone" in record) == ("2-coducks-page", ["bug"], {"url": g.ORIGIN}, False)
    assert sf.untimed([changed]) == [{"type": "product", "author": AGENT, "role": "agent", "from": PRODUCT, "to": "2-coducks-page"}]
    assert sf.untimed(labelled) == [{"type": "labels", "author": AGENT, "role": "agent", "added": ["bug"]}, {"type": "labels", "author": AGENT, "role": "agent", "removed": ["page"]}]
    assert (opening["anchor"], "lines" in opening) == ({"path": "notes.txt", "side": "new", "commit": head}, False)
    valid = {
        "the record": ("review", record),
        "a record made from a review of before": ("review", record | {"formerly": "demo/1"}),
        "a record without labels or found": ("review", without(record, "labels", "found")),
        "a change of product": ("event", changed),
        "a change of labels": ("event", labelled[0]),
        "a thread on a file as a whole": ("event", opening),
        "a change of project of before": ("event", {"type": "project", "author": AGENT, "role": "agent", "at": changed["at"], "to": "late-label"}),
    }
    invalid = {
        "a repo": ("review", record | {"repo": "demo"}),
        "a project": ("review", record | {"project": "split-view"}),
        "no product": ("review", without(record, "product")),
        "a clone": ("review", record | {"clone": str(git_dir_of(repo))}),
        "a product that is no name": ("review", record | {"product": "CoDuck's page"}),
        "labels that are empty": ("review", record | {"labels": []}),
        "a label twice": ("review", record | {"labels": ["bug", "bug"]}),
        "found without its url": ("review", record | {"found": {"remote": "origin"}}),
        "found with the remote's name": ("review", record | {"found": record["found"] | {"remote": "origin"}}),
        "found with more": ("review", record | {"found": record["found"] | {"how": "by hand"}}),
        "formerly that is no REPO/N": ("review", record | {"formerly": "demo"}),
        "the format before": ("review", record | {"format": SEVEN}),
        "a change of product without its new product": ("event", without(changed, "to")),
        "a change of labels that changes none": ("event", without(labelled[0], "added") | {"added": [], "removed": []}),
        "a change of labels without labels": ("event", without(labelled[0], "added")),
        "a thread on a file as a whole with lines": ("event", opening | {"lines": ["alpha"]}),
        "a thread on a file as a whole with a first line": ("event", opening | {"anchor": opening["anchor"] | {"startLine": 1}}),
        "a thread as a whole on no file": ("event", opening | {"anchor": without(opening["anchor"], "path")}),
    }

    assert {what: list(strict[kind].iter_errors(item)) for what, (kind, item) in valid.items()} == {what: [] for what in valid}
    assert {what: list(strict[kind].iter_errors(item)) != [] for what, (kind, item) in invalid.items()} == dict.fromkeys(invalid, True)
    assert [list(seven["event"].iter_errors(event)) != [] for event in (changed, labelled[0], opening)] == [True, True, True]
    for kind in ("edit", "note", "spec"):
        assert without(schema_of(FORMAT, kind), "title") == without(schema_of(SEVEN, kind), "title"), kind
    assert schema_of(FORMAT, "review")["properties"]["format"] == {"const": FORMAT}


def test_migrate_refuses_a_review_whose_history_holds_a_record_that_is_no_json(coduck, note, isolated, tmp_path):
    store = store_of(isolated)
    sf.seed(isolated, sf.REVIEWED)
    broken, plain = (g.make_repo(tmp_path / f"{name}s", name) for name in ("broken", "plain"))
    for made in (broken, plain):
        older(store, opened(coduck, made.worktree, note, f"# Review of {made.name}\n"), made, 1)
    record = g.read_review(broken.root, 1).review
    g.rewrite_review(broken.root, 1, "{not json\n")
    # Closed as 0.1.0 and 0.2.0 closed a review, so that the migration reads the history for when it finished.
    g.rewrite_review(broken.root, 1, record | {"state": "closed"})
    tip = version(broken)
    list_clones(isolated, git_dir_of(broken), git_dir_of(plain))

    migrated = coduck(tmp_path, "state", "migrate")

    assert migrated.status == 1
    assert migrated.err == "coduck: cannot migrate the reviews of broken: review 1 of broken holds a review.json that is no JSON object\n"
    assert sf.reviews(store) == {}
    assert version(broken) == tip
    assert g.read_review(plain.root, 1).review["format"] == SEVEN


def schema_of(form: int, kind: str) -> dict:
    return json.loads((SCHEMAS / str(form) / f"{kind}.schema.json").read_text())


def test_the_steps_to_formats_7_8_and_9_change_nothing_but_the_record(repo, coduck, server, note, isolated):
    store = store_of(isolated)
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    head = g.head(repo.worktree)
    server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post(f"/api/reviews/{name}/notes", {"text": "Waits for review 2."}).expect_ok()
    server.post(f"/api/reviews/{name}/specs", {"name": "pandas", "python": "3.12", "requirements": ["duckdb", "pandas"]}).expect_ok()
    coduck.ok(repo.worktree, "-n", "fork-session", "review", "reply", "-w", "conversation", note("Posted for the reviewer."))
    server.post_all(name, "approve").expect_ok()
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    listed_before = without(server.entry(name), *RENAMED)
    tip = older(store, name, repo, 1, form=6)
    before = g.read_review(repo.root, 1)

    assert before.review["format"] == 6
    assert review_problems(repo.git_dir) == []

    coduck.ok(repo.worktree, "state", "migrate")

    moved = f"demo1-{WORDS}"
    after = g.read_review(store, moved)
    steps = migrated_since(store, moved, tip)
    assert len(steps) == 3
    assert g.read_review(store, moved, steps[0]).review == before.review | {"format": SEVEN}
    assert g.changed_paths(store, steps[0]) == g.changed_paths(store, steps[1]) == g.changed_paths(store, steps[2]) == {"review.json"}
    assert after.review == as_stored(before.review, "demo/1", (head, g.merge_base(repo.root, "main", g.BRANCH)))
    assert without(after.files, "review.json") == without(before.files, "review.json")
    assert without(server.entry(moved), *RENAMED) == listed_before
    assert listed_before["status"] == "ready"


def test_the_schemas_of_format_7_take_the_mark_and_are_as_strict_as_format_6s(repo, coduck, server, note, isolated):
    name = opened(coduck, repo.worktree, note, g.DESCRIPTION)
    server.post_all(name, "approve").expect_ok()
    coduck.ok(repo.worktree, "review", "reply", "-i", "conversation", note("A check failed upstream."))
    coduck.ok(repo.worktree, "-n", "fork-session", "review", "reply", "-w", "-i", "conversation", note("Not yet, as we agreed."))
    current = g.read_review(store_of(isolated), name)
    by_the_author, through_a_session = [e for e in current.threads["conversation"] if e["type"] == "needs-input"]
    strict, previous = validators(SEVEN), validators(SEVEN - 1)
    assert strict is not None and previous is not None
    invalid = {
        "without a role": without(by_the_author, "role"),
        "through beside the role agent": by_the_author | {"through": "fork-session"},
        "with a body": by_the_author | {"body": "Not yet."},
        "on no side": by_the_author | {"role": "coduck"},
        "without a time": without(by_the_author, "at"),
        "by no name": by_the_author | {"author": "a <name>"},
    }

    assert (by_the_author["role"], through_a_session["role"], through_a_session["through"]) == ("agent", "reviewer", "fork-session")
    assert [list(strict["event"].iter_errors(mark)) for mark in (by_the_author, through_a_session)] == [[], []]
    assert [list(previous["event"].iter_errors(mark)) != [] for mark in (by_the_author, through_a_session)] == [True, True]
    assert {what: list(strict["event"].iter_errors(mark)) != [] for what, mark in invalid.items()} == dict.fromkeys(invalid, True)
    assert list(strict["review"].iter_errors(seven_of(current.review, repo.name) | {"format": SEVEN - 1})) != []
    for kind in ("edit", "note", "spec"):
        assert without(schema_of(SEVEN, kind), "title") == without(schema_of(SEVEN - 1, kind), "title"), kind
    review_schema = schema_of(SEVEN, "review")
    assert review_schema["properties"]["format"] == {"const": SEVEN}
    assert without(review_schema, "title") | {"properties": review_schema["properties"] | {"format": {"const": SEVEN - 1}}} == without(schema_of(SEVEN - 1, "review"), "title")
    event_schema, earlier = schema_of(SEVEN, "event"), schema_of(SEVEN - 1, "event")
    assert event_schema["oneOf"][:-1] == earlier["oneOf"]
    assert without(event_schema, "title", "description", "oneOf") == without(earlier, "title", "description", "oneOf")


def test_a_review_approved_before_the_upgrade_is_approved_again_after_it(repo, coduck, server, note, isolated):
    store = store_of(isolated)
    names = {2: "ready", 3: "described", 4: "older"}
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for n, name in names.items()}
    stored = {n: opened(coduck, path, note, f"# Review {n}\n") for n, path in worktrees.items()}
    tid = server.new_thread(stored[1], path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(stored[1], "direct", "resolve", thread=tid)
    for n in worktrees:
        server.post_all(stored[n], "approve").expect_ok()
    g.pushed(worktrees[2])
    coduck.ok(worktrees[2], "review", "ready")
    for n, path in worktrees.items():
        coduck.ok(path, "review", "reply", "conversation", note("Pushed upstream."))
        server.act_ok(stored[n], "direct", "reply", thread="conversation", body="Thanks.")
    coduck.ok(repo.worktree, "review", "reopen", tid)
    server.post_all(stored[1], "comment", "One more thought.").expect_ok()
    coduck.ok(worktrees[2], "-n", "fork-session", "review", "reply", "-w", "conversation", note("As we agreed."))
    coduck.ok(worktrees[3], "review", "text", note("# Review 3\n\nOne more paragraph.\n"))
    for n in (1, 2, 3):
        older(store, stored[n], repo, n, form=6)
    older(store, stored[4], repo, 4)

    assert server.reviews()["reviews"] == []

    coduck.ok(repo.worktree, "state", "migrate")

    assert {n: server.entry(f"demo{n}-review-{n}")["status"] for n in worktrees} == {1: "approved", 2: "ready", 3: "needs-input", 4: "approved"}
