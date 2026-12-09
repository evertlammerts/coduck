"""Formats 1 to 5 were written when CoDuck had another name: a review was kept under another ref, its commits named
the version in another trailer, and the state folder had another name. Such a review is one a clone still keeps from
before 1.0.0, which the commands of its branch say to migrate, and a migration brings it to format 7 where versions
before 1.0.0 kept reviews and then into the state repository."""

import shutil

import pytest

import gitfixtures as g
import statefixtures as sf
from conftest import (
    AGENT,
    CLIUSER,
    PRODUCT,
    VERSION,
    WEBUSER,
    git_config,
    review_problems,
)
from reviewcases import NAMED_HOW, kept_in_the_clone

FORMAT = 9
# The formats written while CoDuck had another name.
FORMER_FORMATS = range(1, 6)
TROUBLESHOOTING = (21, 22)
WORDS = "edit-the-guide-the-calculator-and-the-notes"
NOTHING_LEFT = "every review of the clones is in the state repository\n"
# The lines of the step to format 9 inside the state repository, rule 361, words the design leaves to the build.
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads\n"
# The fields of a listing's entry that a migration changes: the name, the opening commit, the version and where the
# review was made from.
RENAMED = ("name", "opening", "version", "formerly")


def kept(number: int = 1) -> tuple[str, str]:
    return f"{g.FORMER_REFS}{number}", f"refs/coduck/{number}"


def kept_before(store, name: str, repo, number: int, form: int) -> str:
    """The review named name as a version before format 6 kept it: review number of the repo under the former name, in
    the format given, made from the store's review, which is gone from the store after. Answers its tip in the repo."""
    g.as_format_7(store, name, repo.root, number)
    return g.as_kept_before(repo.root, number, form)


def refused_kept(number: int = 1) -> str:
    """How a command without -r in the branch's worktree refuses while the clone keeps review number under the former
    name."""
    return f"coduck: {kept_in_the_clone(g.BRANCH, f'{g.FORMER_REFS}{number}')}\n"


def moved_line(repo, number: int, name: str) -> str:
    """The line the migration prints for a review it brought into the state repository."""
    return f"{repo.name}/{number}: review {name}, product {PRODUCT}"


def counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def summary(reviews: int, clones: int) -> str:
    return f"moved {counted(reviews, 'review')} of {counted(clones, 'clone')} into the state repository; made 0 projects and 0 issues"


def to_9(reviews: int) -> str:
    return f"brought {counted(reviews, 'review')} to format 9 in the state repository"


def list_clones(isolated, *git_dirs) -> None:
    """The list of registered repos that versions before 1.0.0 kept in the state folder, which the migration reads to
    find the clones."""
    isolated.repos_file.parent.mkdir(parents=True, exist_ok=True)
    isolated.repos_file.write_text("".join(f"{path}\n" for path in git_dirs))


def without(found: dict, *names: str) -> dict:
    return {k: v for k, v in found.items() if k not in names}


@pytest.mark.parametrize("form", FORMER_FORMATS)
def test_a_review_kept_under_the_former_name_is_refused_until_migrated(repo, coduck, server, note, isolated, form):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    listed_before = without(server.entry(name), *RENAMED)
    former, current = kept()
    tip = kept_before(store, name, repo, 1, form)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    refs_before, stored_before = g.refs(repo.root), g.refs(store)

    commands = [
        coduck(repo.worktree, "review", "show"),
        coduck(repo.worktree, "review", "reply", tid, note("Status 1.")),
        coduck(repo.worktree, "review", "wait", "-t", "1"),
        coduck(repo.worktree, "review", "pull"),
        coduck(repo.worktree, "review", "done"),
    ]
    by_number = coduck(repo.worktree, "review", "show", "-r", "1")
    answers = [
        server.get(f"/api/reviews/{name}"),
        server.get(f"/api/reviews/{name}/version"),
        server.act(name, "direct", "reply", thread=tid, body="Still there?"),
        server.done(name),
    ]

    assert former in refs_before and current not in refs_before
    assert [(r.status, r.out, r.err) for r in commands] == [(1, "", refused_kept())] * len(commands)
    assert (by_number.status, by_number.err) == (1, f"coduck: there is no review 1: {NAMED_HOW}\n")
    assert [(a.status, a.json["error"]) for a in answers] == [(404, f"there is no review {name}")] * len(answers)
    assert server.reviews() == {"reviews": []}
    assert (g.refs(repo.root), g.refs(store)) == (refs_before, stored_before)
    assert review_problems(repo.git_dir) == []

    migrated = coduck(repo.worktree, "state", "migrate")
    moved = f"{repo.name}1-{WORDS}"

    assert (migrated.status, migrated.out, migrated.err) == (0, f"{moved_line(repo, 1, moved)}\n{summary(1, 1)}\n{to_9(1)}\n", "")
    refs_after = g.refs(repo.root)
    assert former not in refs_after and current not in refs_after
    assert refs_after == {name: sha for name, sha in refs_before.items() if name != former}
    chain = g.history(store, g.review_ref(moved))
    added = chain[: chain.index(tip)][::-1]
    assert chain[len(added) :] == g.history(repo.root, tip)
    assert len(added) == FORMAT - form
    assert [g.read_review(store, moved, sha).review["format"] for sha in added] == list(range(form + 1, FORMAT + 1))
    for sha in added:
        commit = g.commit_info(store, sha)
        assert (commit.author_name, commit.message.split("\n")[0]) == ("coduck", "migrate by coduck")
    # The step to format 9 names no version, so that two copies that migrate make the same commit, rule 361.
    assert [g.trailers(store, sha)[-1] for sha in added[:-1]] == [f"Coduck: {VERSION}"] * (len(added) - 1)
    assert g.trailers(store, added[-1])[-1].startswith("Action: ")
    assert review_problems(repo.git_dir) == review_problems(store) == []
    assert without(server.entry(moved), *RENAMED) == listed_before
    assert coduck(repo.worktree, "review", "show").status == 0
    coduck.ok(repo.worktree, "review", "reply", tid, note("Status 1."))
    coduck.ok(repo.worktree, "review", "pull")
    opened = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    assert sorted(g.stored(store)) == sorted([moved, opened])
    assert [name for name in g.refs(repo.root) if name.startswith(("refs/coduck/", g.FORMER_REFS))] == []


def test_migrate_moves_every_review_once(repo, coduck, server, note, isolated, tmp_path):
    store = sf.state_path(isolated)
    other = g.make_repo(tmp_path / "others", "other")
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    server.done(second_name).expect_ok()
    kept_before(store, first, repo, 1, 5)
    kept_before(store, second_name, repo, 2, 3)
    # Opened once the review of the branch feature of the product left the store, rule 344.
    other_name = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n")))
    list_clones(isolated, repo.git_dir, other.git_dir)

    once = coduck(tmp_path, "state", "migrate")
    refs_after = {r.name: g.refs(r.root) for r in (repo, other)} | {"store": g.refs(store)}
    again = coduck(tmp_path, "state", "migrate")
    moved = [f"{repo.name}1-{WORDS}", f"{repo.name}2-add-second"]

    assert (once.status, once.out, once.err) == (0, f"{moved_line(repo, 1, moved[0])}\n{moved_line(repo, 2, moved[1])}\n{summary(2, 1)}\n{to_9(2)}\n", "")
    assert (again.status, again.out, again.err) == (0, NOTHING_LEFT + IN_FORMAT, "")
    assert {r.name: g.refs(r.root) for r in (repo, other)} | {"store": g.refs(store)} == refs_after
    assert [name for name in refs_after[repo.name] if name.startswith(("refs/coduck/", g.FORMER_REFS))] == []
    assert sorted((r["name"], r["state"]) for r in server.reviews()["reviews"]) == sorted([(moved[0], "open"), (moved[1], "done"), (other_name, "open")])
    assert [g.read_review(store, n).review["format"] for n in moved] == [FORMAT, FORMAT]


@pytest.mark.parametrize("twin", ["the review", "no review"])
def test_migrate_refuses_a_number_kept_under_both_names_and_moves_nothing(repo, coduck, server, note, isolated, tmp_path, twin):
    store = sf.state_path(isolated)
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    tips = {number: kept_before(store, name, repo, number, 5) for number, name in ((1, first), (2, second_name))}
    former, current = kept(2)
    g.git(repo.root, "update-ref", current, tips[2] if twin == "the review" else g.head(repo.worktree), "")
    refs_before = (g.refs(repo.root), g.refs(store))
    twice = f"review 2 of {repo.name} is kept twice, under {former} and under {current}: delete the ref that is not the review, then migrate again"

    migrated = coduck(repo.worktree, "state", "migrate")
    shown = coduck(repo.worktree, "review", "show")

    assert (migrated.status, migrated.out) == (1, "")
    assert migrated.err == f"coduck: cannot migrate the reviews of {repo.name}: {twice}\n"
    assert (shown.status, shown.err) == (1, refused_kept())
    assert (g.refs(repo.root), g.refs(store)) == refs_before

    g.git(repo.root, "update-ref", "-d", current)
    again = coduck(repo.worktree, "state", "migrate")

    assert (again.status, again.out, again.err) == (0, f"{moved_line(repo, 1, f'{repo.name}1-{WORDS}')}\n{moved_line(repo, 2, f'{repo.name}2-add-second')}\n{summary(2, 1)}\n{to_9(2)}\n", "")


def test_a_step_that_refuses_moves_no_review_of_the_repo(coduck, note, isolated, tmp_path):
    sf.seed(isolated, sf.REVIEWED, message=sf.MADE_FOR_REVIEWS)
    store = sf.state_path(isolated)
    # The clone names its owner, whose name is no setting of CoDuck's, and the state repository names no web user.
    other = g.make_repo(tmp_path / "others", "other")
    names_of_the_repos = git_config({CLIUSER: AGENT})
    first = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n"), env=names_of_the_repos))
    second = g.branch_worktree(other, "second", {"second.txt": "second\n"}, "Add second")
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n"), env=names_of_the_repos))
    kept_before(store, first, other, 1, 5)
    kept_before(store, second_name, other, 2, 1)
    list_clones(isolated, other.git_dir)
    refs_before = (g.refs(other.root), g.refs(store))

    migrated = coduck(tmp_path, "state", "migrate", env=names_of_the_repos)

    assert (migrated.status, migrated.out) == (1, "")
    assert migrated.err.startswith("coduck: cannot migrate the reviews of other: ") and WEBUSER in migrated.err
    assert (g.refs(other.root), g.refs(store)) == refs_before


def test_a_numbered_ref_under_the_former_name_that_is_no_review_is_passed_over(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    stray = f"{g.FORMER_REFS}7"
    g.git(repo.root, "update-ref", stray, g.head(repo.worktree), "")
    refs_before = (g.refs(repo.root), g.refs(store))

    shown = coduck(repo.worktree, "review", "show")
    missing = coduck(repo.worktree, "review", "show", "-r", "7")
    migrated = coduck(repo.worktree, "state", "migrate")

    assert shown.status == 0, shown.err
    assert (missing.status, missing.err) == (1, f"coduck: there is no review 7: {NAMED_HOW}\n")
    assert (migrated.status, migrated.out, migrated.err) == (0, NOTHING_LEFT + IN_FORMAT, "")
    assert (g.refs(repo.root), g.refs(store)) == refs_before
    assert [r["name"] for r in server.reviews()["reviews"]] == [name]


def test_reviews_fetched_from_a_bundle_of_an_older_version_are_migrated(repo, coduck, server, note, isolated, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    listed_before = without(server.entry(name), *RENAMED)
    tip = kept_before(store, name, repo, 1, 5)
    bundle = tmp_path / "demo.bundle"
    g.git(repo.root, "bundle", "create", "-q", str(bundle), f"{g.FORMER_REFS}1")
    g.git(repo.root, "update-ref", "-d", f"{g.FORMER_REFS}1", tip)

    assert server.reviews() == {"reviews": []}

    g.git(repo.root, "fetch", "-q", str(bundle), f"{g.FORMER_REFS}*:{g.FORMER_REFS}*")
    refused = coduck(repo.worktree, "review", "show")
    coduck.ok(repo.worktree, "state", "migrate")
    moved = f"{repo.name}1-{WORDS}"

    assert (refused.status, refused.err) == (1, refused_kept())
    assert without(server.entry(moved), *RENAMED) == listed_before
    assert g.read_review(store, moved).messages(tid) == ["Say which status."]


def test_migrate_takes_over_the_former_state_folder(repo, coduck, server, note, isolated, tmp_path):
    store = sf.state_path(isolated)
    other = g.make_repo(tmp_path / "others", "other")
    late = g.make_repo(tmp_path / "lates", "late")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(name, "scratch", "reply", thread=tid, body="A draft from before.")
    kept_before(store, name, repo, 1, 5)
    # Opened once the review of the branch feature of the product left the store, rule 344.
    other_name = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n")))
    kept_before(store, other_name, other, 1, 5)
    current, former = isolated.state / "coduck", isolated.state / g.FORMER_STATE
    # What the versions under the former name kept in their state folder: the registered repos, the drafts and the key.
    former.mkdir()
    shutil.move(current / "drafts", former / "drafts")
    (former / "repos").write_text(f"{repo.git_dir}\n{other.git_dir}\n")
    (former / "key").write_text("0" * 64 + "\n")
    key = (current / "key").read_text() if (current / "key").exists() else None
    # Drafts are filed under the review's first commit, which the fixture made anew.
    (drafted,) = (former / "drafts").glob("*.json")
    drafted.rename(drafted.with_name(f"{g.history(repo.root, kept()[0])[-1]}.json"))
    drafts_before = {file.name: file.read_text() for file in (former / "drafts").iterdir()}
    list_clones(isolated, late.git_dir)
    (current / "drafts").mkdir()
    (current / "drafts" / "held.json").write_text("{}\n")

    migrated = coduck(tmp_path, "state", "migrate")
    moved = (f"{repo.name}1-{WORDS}", "other1-change-the-other-repo")

    assert (migrated.status, migrated.err) == (0, "")
    assert migrated.out == f"took over the registered repos and the drafts of {former}\n{moved_line(repo, 1, moved[0])}\n{moved_line(other, 1, moved[1])}\n{summary(2, 2)}\n{to_9(2)}\n"
    assert not former.exists()
    assert {file.name: file.read_text() for file in (current / "drafts").iterdir()} == drafts_before | {"held.json": "{}\n"}
    assert ((current / "key").read_text() if (current / "key").exists() else None) == key
    assert isolated.repos_file.read_text() == f"{late.git_dir}\n{repo.git_dir}\n{other.git_dir}\n"
    assert [d["body"] for d in server.drafts(moved[0])] == ["A draft from before."]

    again = coduck(tmp_path, "state", "migrate")

    assert (again.status, again.out, again.err) == (0, NOTHING_LEFT + IN_FORMAT, "")


def test_the_former_state_folder_gives_way_to_what_the_current_one_holds(repo, coduck, note, isolated, tmp_path):
    twin = g.make_repo(tmp_path / "twins", repo.name)
    list_clones(isolated, repo.git_dir)
    current, former = isolated.state / "coduck", isolated.state / g.FORMER_STATE
    (former / "drafts").mkdir(parents=True)
    (former / "repos").write_text(f"{twin.git_dir}\n")
    (former / "drafts" / "same.json").write_text('{"former": true}\n')
    (current / "drafts").mkdir()
    (current / "drafts" / "same.json").write_text('{"current": true}\n')

    migrated = coduck(tmp_path, "state", "migrate")

    assert (migrated.status, migrated.err) == (0, "")
    assert migrated.out.splitlines()[:3] == [
        f"took over the registered repos and the drafts of {former}",
        f"left behind: the repo {twin.git_dir}, whose name another registered repo holds",
        "left behind: the drafts in same.json, which the new folder holds already",
    ]
    assert (current / "repos").read_text() == f"{repo.git_dir}\n"
    assert (current / "drafts" / "same.json").read_text() == '{"current": true}\n'
    assert not former.exists()


def test_migrate_finds_the_clones_of_the_former_folder_where_the_current_one_lists_none(repo, coduck, note, isolated, tmp_path):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    current, former = isolated.state / "coduck", isolated.state / g.FORMER_STATE
    kept_before(store, name, repo, 1, 5)
    former.mkdir()
    (former / "repos").write_text(f"{repo.git_dir}\n")

    migrated = coduck(tmp_path, "state", "migrate")

    assert (migrated.status, migrated.out, migrated.err) == (0, f"took over the registered repos and the drafts of {former}\n{moved_line(repo, 1, f'{repo.name}1-{WORDS}')}\n{summary(1, 1)}\n{to_9(1)}\n", "")
    assert (current / "repos").read_text() == f"{repo.git_dir}\n"
    assert not former.exists()
