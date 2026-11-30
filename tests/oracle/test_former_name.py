"""Formats 1 to 5 were written when CoDuck had another name: a review was kept under another ref, its commits named
the version in another trailer, and the state folder had another name. Such a review is in an older format, refused
until migrated as rule 46 has it, and a migration moves it to where reviews are kept now."""

import shutil

import pytest

import gitfixtures as g
from conftest import AGENT, CLIUSER, VERSION, WEBUSER, git_config, review_problems

FORMAT = 7
# The formats written while CoDuck had another name.
FORMER_FORMATS = range(1, 6)
TROUBLESHOOTING = (21, 22)


def kept(repo, number: int = 1) -> tuple[str, str]:
    return f"{g.FORMER_REFS}{number}", f"refs/coduck/{number}"


def refused_as_older(repo, form: int, number: int = 1) -> str:
    return f"review {number} of {repo.name} is in format {form}; run coduck migrate"


def listed(server, repo, number: int = 1) -> dict:
    (found,) = [r for r in server.reviews()["reviews"] if (r["repo"], r["number"]) == (repo.name, number)]
    return {k: v for k, v in found.items() if k not in ("version", "id")}


@pytest.mark.parametrize("form", FORMER_FORMATS)
def test_a_review_kept_under_the_former_name_is_refused_until_migrated(repo, coduck, server, note, form):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    listed_before = listed(server, repo)
    former, current = kept(repo)
    tip = g.as_kept_before(repo.root, 1, form)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    refs_before = g.refs(repo.root)
    path = f"/api/reviews/{repo.name}/1"
    refused = refused_as_older(repo, form)

    commands = [
        coduck(repo.worktree, "show"),
        coduck(repo.worktree, "reply", tid, note("Status 1.")),
        coduck(repo.worktree, "wait", "-r", "1", "-t", "1"),
        coduck(repo.worktree, "pull"),
        coduck(repo.worktree, "done", "-r", "1"),
        coduck(second, "open", note("# Add second\n")),
    ]
    answers = [
        server.get(path),
        server.get(f"{path}/version"),
        server.act(repo.name, 1, "direct", "reply", thread=tid, body="Still there?"),
        server.done(repo.name, 1),
    ]

    assert former in refs_before and current not in refs_before
    assert [(r.status, r.out, r.err) for r in commands] == [(1, "", f"coduck: {refused}\n")] * len(commands)
    assert [(a.status, a.json["error"]) for a in answers] == [(409, refused)] * len(answers)
    assert server.reviews() == {"repos": [{"name": repo.name, "missing": False, "refused": refused}], "reviews": []}
    assert g.refs(repo.root) == refs_before
    assert review_problems(repo.git_dir) == []

    migrated = coduck(repo.worktree, "migrate")


    assert (migrated.status, migrated.out, migrated.err) == (0, f"migrated 1 review of {repo.name}\n", "")
    refs_after = g.refs(repo.root)
    assert former not in refs_after
    assert {name: sha for name, sha in refs_after.items() if name != current} == {name: sha for name, sha in refs_before.items() if name != former}
    chain = g.history(repo.root, current)
    added = chain[: chain.index(tip)][::-1]
    assert chain[len(added) :] == g.history(repo.root, tip)
    assert len(added) == FORMAT - form
    assert [g.read_review(repo.root, 1, sha).review["format"] for sha in added] == list(range(form + 1, FORMAT + 1))
    for sha in added:
        commit = g.commit_info(repo.root, sha)
        assert (commit.author_name, commit.message.split("\n")[0]) == ("coduck", "migrate by coduck")
        assert g.trailers(repo.root, sha)[-1] == f"Coduck: {VERSION}"
    assert review_problems(repo.git_dir) == []
    assert listed(server, repo) == listed_before
    assert coduck(repo.worktree, "show").status == 0
    coduck.ok(repo.worktree, "reply", tid, note("Status 1."))
    coduck.ok(repo.worktree, "pull")
    coduck.ok(second, "open", note("# Add second\n"))
    assert sorted(name for name in g.refs(repo.root) if name.startswith(("refs/coduck/", g.FORMER_REFS))) == ["refs/coduck/1", "refs/coduck/2"]


def test_migrate_moves_every_review_once(repo, coduck, server, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))
    server.done(repo.name, 2).expect_ok()
    coduck.ok(other.worktree, "open", note("# Change the other repo\n"))
    g.as_kept_before(repo.root, 1, 5)
    g.as_kept_before(repo.root, 2, 3)

    first = coduck(tmp_path, "migrate")
    refs_after = {r.name: g.refs(r.root) for r in (repo, other)}
    again = coduck(tmp_path, "migrate")

    assert (first.status, first.out, first.err) == (0, f"migrated 2 reviews of {repo.name}\nmigrated 0 reviews of other\n", "")
    assert (again.status, again.out, again.err) == (0, f"migrated 0 reviews of {repo.name}\nmigrated 0 reviews of other\n", "")
    assert {r.name: g.refs(r.root) for r in (repo, other)} == refs_after
    assert [name for name in refs_after[repo.name] if name.startswith(g.FORMER_REFS)] == []
    assert sorted((r["repo"], r["number"], r["state"]) for r in server.reviews()["reviews"]) == [(repo.name, 1, "open"), (repo.name, 2, "done"), ("other", 1, "open")]
    assert [g.read_review(repo.root, n).review["format"] for n in (1, 2)] == [FORMAT, FORMAT]


@pytest.mark.parametrize("twin", ["the review", "no review"])
def test_migrate_refuses_a_number_kept_under_both_names_and_moves_nothing(repo, coduck, server, note, tmp_path, twin):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))
    tips = {number: g.as_kept_before(repo.root, number, 5) for number in (1, 2)}
    former, current = kept(repo, 2)
    g.git(repo.root, "update-ref", current, tips[2] if twin == "the review" else g.head(repo.worktree), "")
    refs_before = g.refs(repo.root)
    twice = f"review 2 of {repo.name} is kept twice, under {former} and under {current}: delete the ref that is not the review, then migrate again"

    migrated = coduck(repo.worktree, "migrate")
    shown = coduck(repo.worktree, "show", "-r", "1")
    pushed = coduck(repo.worktree, "push", str(tmp_path / "archive.git"))

    assert (migrated.status, migrated.out) == (1, "")
    assert migrated.err == f"coduck: cannot migrate the reviews of {repo.name}: {twice}\n"
    assert (shown.status, shown.err) == (1, f"coduck: {refused_as_older(repo, 5)}\n")
    assert (pushed.status, pushed.err) == (1, f"coduck: {twice}\n")
    assert g.refs(repo.root) == refs_before

    g.git(repo.root, "update-ref", "-d", current)
    again = coduck(repo.worktree, "migrate")

    assert (again.status, again.out, again.err) == (0, f"migrated 2 reviews of {repo.name}\n", "")


def test_a_step_that_refuses_moves_no_review_of_the_repo(coduck, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.forget_identity(other.root)
    names_of_the_repos = git_config({CLIUSER: AGENT})
    coduck.ok(other.worktree, "open", note("# Change the other repo\n"), env=names_of_the_repos)
    second = g.branch_worktree(other, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"), env=names_of_the_repos)
    g.as_kept_before(other.root, 1, 5)
    g.as_kept_before(other.root, 2, 1)
    refs_before = g.refs(other.root)

    migrated = coduck(tmp_path, "migrate", env=names_of_the_repos)

    assert (migrated.status, migrated.out) == (1, "")
    assert migrated.err.startswith("coduck: cannot migrate the reviews of other: ") and WEBUSER in migrated.err
    assert g.refs(other.root) == refs_before


def test_a_backup_copies_reviews_kept_under_the_former_name_as_they_are(repo, coduck, note, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))
    tip = g.as_kept_before(repo.root, 2, 5)
    archive = g.init_bare(tmp_path / "archive.git")
    bundle = tmp_path / "demo.bundle"

    bundled = coduck(repo.worktree, "bundle", str(bundle))
    pushed = coduck(repo.worktree, "push", str(archive))

    assert (bundled.status, bundled.out, bundled.err) == (0, f"wrote 2 review refs of {repo.name} to {bundle}\n", "")
    assert sorted(g.bundle_heads(repo.root, bundle)) == ["refs/coduck/1", f"{g.FORMER_REFS}2"]
    assert pushed.status == 0, pushed.err
    archived = g.refs(archive, f"refs/coduck/{repo.name}/")
    assert sorted(archived.values()) == sorted([g.commit_of(repo.root, "refs/coduck/1"), tip])

    coduck.ok(repo.worktree, "migrate")
    after = coduck(repo.worktree, "push", str(archive))

    assert after.status == 0, after.err
    assert sorted(g.refs(archive, f"refs/coduck/{repo.name}/").values()) == sorted(g.commit_of(repo.root, f"refs/coduck/{n}") for n in (1, 2))


def test_a_numbered_ref_under_the_former_name_that_is_no_review_is_passed_over(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    stray = f"{g.FORMER_REFS}7"
    listing_before = server.get("/api/version").json
    g.git(repo.root, "update-ref", stray, g.head(repo.worktree), "")
    refs_before = g.refs(repo.root)

    shown = coduck(repo.worktree, "show")
    missing = coduck(repo.worktree, "show", "-r", "7")
    migrated = coduck(repo.worktree, "migrate")

    assert shown.status == 0, shown.err
    assert (missing.status, missing.err) == (1, "coduck: there is no review 7\n")
    assert (migrated.status, migrated.out, migrated.err) == (0, f"migrated 0 reviews of {repo.name}\n", "")
    assert g.refs(repo.root) == refs_before
    assert [(r["repo"], r["number"]) for r in server.reviews()["reviews"]] == [(repo.name, 1)]
    assert server.get("/api/version").json != listing_before


def test_reviews_fetched_from_a_bundle_of_an_older_version_are_migrated(repo, coduck, server, note, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    listed_before = listed(server, repo)
    tip = g.as_kept_before(repo.root, 1, 5)
    bundle = tmp_path / "demo.bundle"
    g.git(repo.root, "bundle", "create", "-q", str(bundle), f"{g.FORMER_REFS}1")
    g.git(repo.root, "update-ref", "-d", f"{g.FORMER_REFS}1", tip)

    assert server.reviews() == {"repos": [{"name": repo.name, "missing": False, "refused": None}], "reviews": []}

    g.git(repo.root, "fetch", "-q", str(bundle), f"{g.FORMER_REFS}*:{g.FORMER_REFS}*")
    refused = coduck(repo.worktree, "show")
    coduck.ok(repo.worktree, "migrate")

    assert (refused.status, refused.err) == (1, f"coduck: {refused_as_older(repo, 5)}\n")
    assert listed(server, repo) == listed_before
    assert g.read_review(repo.root, 1).messages(tid) == ["Say which status."]


def test_migrate_takes_over_the_former_state_folder(repo, coduck, server, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    late = g.make_repo(tmp_path / "lates", "late")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(other.worktree, "open", note("# Change the other repo\n"))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(repo.name, 1, "scratch", "reply", thread=tid, body="A draft from before.")
    current, former = isolated.state / "coduck", isolated.state / g.FORMER_STATE
    shutil.move(current, former)
    (former / "key").write_text("0" * 64 + "\n")
    for kept_before in (repo, other):
        g.as_kept_before(kept_before.root, 1, 5)
    # Drafts are filed under the review's first commit, which the fixture made anew.
    (drafted,) = (former / "drafts").glob("*.json")
    drafted.rename(drafted.with_name(f"{g.history(repo.root, kept(repo)[0])[-1]}.json"))
    drafts_before = {file.name: file.read_text() for file in (former / "drafts").iterdir()}
    coduck.ok(late.worktree, "register")
    (current / "drafts").mkdir()
    (current / "drafts" / "held.json").write_text("{}\n")

    migrated = coduck(tmp_path, "migrate")

    assert (migrated.status, migrated.err) == (0, "")
    assert migrated.out == f"took over the registered repos and the drafts of {former}\nmigrated 0 reviews of late\nmigrated 1 review of {repo.name}\nmigrated 1 review of other\n"
    assert not former.exists()
    assert {file.name: file.read_text() for file in (current / "drafts").iterdir()} == drafts_before | {"held.json": "{}\n"}
    assert not (current / "key").exists()
    assert [r["name"] for r in server.reviews()["repos"]] == ["late", repo.name, "other"]
    assert [d["body"] for d in server.get(f"/api/reviews/{repo.name}/1").json["drafts"]] == ["A draft from before."]

    again = coduck(tmp_path, "migrate")

    assert (again.status, again.out, again.err) == (0, f"migrated 0 reviews of late\nmigrated 0 reviews of {repo.name}\nmigrated 0 reviews of other\n", "")


def test_the_former_state_folder_gives_way_to_what_the_current_one_holds(repo, coduck, note, isolated, tmp_path):
    twin = g.make_repo(tmp_path / "twins", repo.name)
    coduck.ok(repo.worktree, "register")
    current, former = isolated.state / "coduck", isolated.state / g.FORMER_STATE
    (former / "drafts").mkdir(parents=True)
    (former / "repos").write_text(f"{twin.git_dir}\n")
    (former / "drafts" / "same.json").write_text('{"former": true}\n')
    (current / "drafts").mkdir()
    (current / "drafts" / "same.json").write_text('{"current": true}\n')

    migrated = coduck(tmp_path, "migrate")

    assert (migrated.status, migrated.err) == (0, "")
    assert migrated.out.splitlines()[:3] == [
        f"took over the registered repos and the drafts of {former}",
        f"left behind: the repo {twin.git_dir}, whose name another registered repo holds",
        "left behind: the drafts in same.json, which the new folder holds already",
    ]
    assert (current / "repos").read_text() == f"{repo.git_dir}\n"
    assert (current / "drafts" / "same.json").read_text() == '{"current": true}\n'
    assert not former.exists()


def test_migrate_makes_the_state_folder_when_only_the_former_one_is_there(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    current, former = isolated.state / "coduck", isolated.state / g.FORMER_STATE
    shutil.move(current, former)
    g.as_kept_before(repo.root, 1, 5)

    migrated = coduck(tmp_path, "migrate")

    assert (migrated.status, migrated.out, migrated.err) == (0, f"took over the registered repos and the drafts of {former}\nmigrated 1 review of {repo.name}\n", "")
    assert (current / "repos").read_text() == f"{repo.git_dir}\n"
    assert not former.exists()
