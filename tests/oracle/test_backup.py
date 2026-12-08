"""Rule 126: the backup of CoDuck's state, deploy/backup.sh, writes one git bundle of the state repository, its main
and every ref under refs/coduck/, reviews and comments alike, and no bundle of a clone; a fetch from it into a state
repository made as deploy/install.md says brings back the reviews, the comments and the files."""

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from conftest import PRODUCT

ROOT = Path(__file__).resolve().parents[2]
TROUBLESHOOTING = (21, 22)
RESTORING = "## Restoring the state repository from the backup"


def backup(isolated, folder: Path) -> subprocess.CompletedProcess[str]:
    """Runs the backup script on the folder of bundles as a timer runs it, with the isolated home's CoDuck."""
    command = isolated.home / ".local" / "bin" / "coduck"
    command.parent.mkdir(parents=True, exist_ok=True)
    command.write_text(f'#!/bin/sh\nexec {sys.executable} -m coduck "$@"\n')
    command.chmod(0o755)
    return subprocess.run(["bash", str(ROOT / "deploy" / "backup.sh"), str(folder)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)


def restored_as_install_says(bundle: Path, home: Path) -> Path:
    """Runs the lines that deploy/install.md gives for restoring the state repository from a bundle, in a home of
    their own, and answers the state repository they made there."""
    lines = (ROOT / "deploy" / "install.md").read_text().splitlines()
    after = lines[lines.index(RESTORING) + 1 :]
    opening = next(n for n, line in enumerate(after) if line.startswith("```"))
    closing = next(n for n in range(opening + 1, len(after)) if after[n].startswith("```"))
    script = "\n".join(after[opening + 1 : closing]).replace("BUNDLE", shlex.quote(str(bundle)))
    home.mkdir(parents=True)
    ran = subprocess.run(["bash", "-e", "-c", script], cwd=home, env={**os.environ, "HOME": str(home)}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    assert ran.returncode == 0, ran.stderr
    return home / ".local" / "state" / "coduck" / "state.git"


def reviewed(repo, coduck, server, note, tmp_path) -> tuple[str, str]:
    """A review with a thread, a reply, a pending edit and a note, a second one with only its description and Done,
    and an issue with a comment."""
    first = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    second_tree = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    second = coduck.opened(coduck(second_tree, "open", note("# Add an unrelated file\n")))
    head = g.head(repo.worktree)
    tid = server.new_thread(first, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    coduck.ok(repo.worktree, "reply", tid, note("Status 1, as the code says."))
    server.act_ok(first, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    coduck.ok(repo.worktree, "note", note("Waits for the second review."))
    server.done(second).expect_ok()
    coduck.ok(tmp_path, "issues", "new", "-p", PRODUCT, "-t", "Reported")
    coduck.ok(tmp_path, "issues", "comment", "1", note("Is this reported twice?"))
    return first, second


def test_the_bundle_of_the_state_repository_brings_back_every_review_comment_and_file(repo, coduck, server, note, isolated, tmp_path):
    first, second = reviewed(repo, coduck, server, note, tmp_path)
    store = sf.state_path(isolated)
    bundles = tmp_path / "bundles"
    shown_before = coduck(tmp_path, "show", "-r", first)
    comments_before = coduck(tmp_path, "issues", "comments", "1")

    ran = backup(isolated, bundles)
    home = tmp_path / "restoring"
    restored = restored_as_install_says(bundles / "state" / "state.bundle", home)
    there = {"XDG_STATE_HOME": str(home / ".local" / "state")}
    # The registry of clones is this machine's and no part of the bundle, rule 360; the restore is on this machine.
    shutil.copy(isolated.state / "coduck" / "clones.json", home / ".local" / "state" / "coduck" / "clones.json")
    shown_after = coduck(tmp_path, "show", "-r", first, env=there)
    comments_after = coduck(tmp_path, "issues", "comments", "1", env=there)

    assert (ran.returncode, ran.stderr) == (0, "")
    assert ran.stdout == f"wrote main of the state repository, its 2 reviews and its 1 ref of comments to {bundles / 'state' / 'state.bundle'}\n"
    assert g.refs(restored) == g.refs(store)
    assert {name: g.read_review(restored, name) for name in (first, second)} == {name: g.read_review(store, name) for name in (first, second)}
    first_review = g.read_review(restored, first)
    tid = first_review.thread_with("Say which status.")
    assert first_review.messages(tid) == ["Say which status.", "Status 1, as the code says."]
    assert [(e["path"], e["state"]) for e in first_review.edits.values()] == [("notes.txt", "pending")]
    assert sf.files_at(restored) == sf.files_at(store)
    assert sf.comment_files(restored, "issues", "1-reported") == sf.comment_files(store, "issues", "1-reported")
    assert (shown_after.status, shown_after.out, shown_after.err) == (shown_before.status, shown_before.out, shown_before.err)
    assert shown_before.status == 0, shown_before.err
    assert (comments_after.status, comments_after.out) == (comments_before.status, comments_before.out)


def test_the_bundle_holds_the_refs_of_the_state_repository_and_nothing_of_a_clone(repo, coduck, server, note, isolated, tmp_path):
    reviewed(repo, coduck, server, note, tmp_path)
    store = sf.state_path(isolated)
    bundle = tmp_path / "bundles" / "state" / "state.bundle"

    ran = backup(isolated, tmp_path / "bundles")
    fetched = g.init_bare(tmp_path / "fetched.git")
    g.git(fetched, "fetch", "-q", str(bundle), "refs/heads/main:refs/heads/main", "refs/coduck/*:refs/coduck/*")

    assert ran.returncode == 0, ran.stderr
    assert sorted(g.bundle_heads(fetched, bundle)) == sorted(g.refs(store))
    assert [name for name in g.refs(store) if not name.startswith(("refs/heads/main", "refs/coduck/reviews/", "refs/coduck/branches/", "refs/coduck/comments/"))] == []
    for branch in ("main", "feature", "second"):
        assert not g.has_object(fetched, g.commit_of(repo.root, branch)), branch


def test_no_clone_is_bundled_not_even_one_that_still_keeps_reviews(repo, coduck, note, isolated, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    # A clone of before 1.0.0 that still keeps a review, named as the bundle of the state repository's folder is.
    kept = g.make_repo(tmp_path / "others", "state")
    record = {"format": 7, "reviewers": [], "repo": "state", "branch": "feature", "base": "refs/heads/main", "title": "Kept in its clone", "author": "old-session", "opened": "2026-11-20T10:00:00+00:00", "state": "open"}
    g.review_7(kept.root, 1, record, "# Kept in its clone\n")
    gone = tmp_path / "gone" / ".git"
    isolated.repos_file.parent.mkdir(parents=True, exist_ok=True)
    isolated.repos_file.write_text(f"{repo.git_dir.resolve()}\n{kept.git_dir.resolve()}\n{gone}\n")
    listed = isolated.repos_file.read_bytes()
    bundles = tmp_path / "bundles"
    bundle = bundles / "state" / "state.bundle"

    ran = backup(isolated, bundles)
    fetched = g.init_bare(tmp_path / "fetched.git")

    assert (ran.returncode, ran.stderr) == (0, "")
    assert ran.stdout == f"wrote main of the state repository and its 1 review to {bundle}\n"
    assert sorted(path.relative_to(bundles).as_posix() for path in bundles.rglob("*")) == ["state", "state/state.bundle"]
    assert sorted(g.bundle_heads(fetched, bundle)) == sorted(["refs/heads/main", g.review_ref(name)])
    assert isolated.repos_file.read_bytes() == listed


def test_the_bundle_brings_back_the_attached_files(coduck, start_server, isolated, tmp_path):
    """Rule 288: the files attached are on main, so the bundle holds them and a restore serves them again."""
    issue = "12-the-board-forgets-its-filter"
    sf.seed(isolated, {"products/1-coduck.md": "# CoDuck\n", f"issues/{issue}.md": sf.issue("The board forgets its filter", state="todo")})
    store = sf.state_path(isolated)
    files = {"crash.png": b"\x89PNG\r\n\x1a\n\x00an invented picture of the board\r\n", "plan.pdf": b"%PDF an invented plan\n"}
    for file, data in files.items():
        (tmp_path / file).write_bytes(data)
        coduck.ok(tmp_path, "attach", "issue", "12", file)
    bundles = tmp_path / "bundles"

    ran = backup(isolated, bundles)
    home = tmp_path / "restoring"
    restored = restored_as_install_says(bundles / "state" / "state.bundle", home)
    there = start_server({"XDG_STATE_HOME": str(home / ".local" / "state")})
    served = {file: there.get(f"/assets/issues/{issue}/{file}") for file in files}

    assert (ran.returncode, ran.stderr, ran.stdout) == (0, "", f"wrote main of the state repository to {bundles / 'state' / 'state.bundle'}\n")
    assert sf.entries_at(restored) == sf.entries_at(store)
    assert {file: (found.status, found.body) for file, found in served.items()} == {file: (200, data) for file, data in files.items()}
