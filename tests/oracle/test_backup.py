"""Rules 126 and 412: the backup of CoDuck's state, deploy/backup.sh, runs coduck state backup, which writes one git
bundle of the state repository, its main, every ref under refs/coduck/, reviews and comments alike, and the copies of
what its remote holds, and no bundle of a clone, and copies beside it the files of the state folder that git does not
hold and the remote's URL, all of one moment under the write lock; a fetch from it into a state repository made as
deploy/install.md says brings back the reviews, the comments and the files, and its next turn pushes what was
pending."""

import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import gitfixtures as g
import gitstarts as gs
import logfixtures as lf
import remotefixtures as rf
import statefixtures as sf
from conftest import PRODUCT
from pagefixtures import until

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
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_tree = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    second = coduck.opened(coduck(second_tree, "review", "new", note("# Add an unrelated file\n")))
    head = g.head(repo.worktree)
    tid = server.new_thread(first, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("Status 1, as the code says."))
    server.act_ok(first, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    coduck.ok(repo.worktree, "review", "note", "add", note("Waits for the second review."))
    server.done(second).expect_ok()
    coduck.ok(tmp_path, "issue", "new", "-p", PRODUCT, "-t", "Reported")
    coduck.ok(tmp_path, "issue", "comment", "1", note("Is this reported twice?"))
    return first, second


def test_the_bundle_of_the_state_repository_brings_back_every_review_comment_and_file(repo, coduck, server, note, isolated, tmp_path):
    first, second = reviewed(repo, coduck, server, note, tmp_path)
    store = sf.state_path(isolated)
    bundles = tmp_path / "bundles"
    shown_before = coduck(tmp_path, "review", "show", "-r", first)
    comments_before = coduck(tmp_path, "issue", "comments", "1")

    ran = backup(isolated, bundles)
    home = tmp_path / "restoring"
    restored = restored_as_install_says(bundles / "state" / "state.bundle", home)
    there = {"XDG_STATE_HOME": str(home / ".local" / "state")}
    # The registry of clones is this machine's and no part of the bundle, rule 360; the restore is on this machine.
    shutil.copy(isolated.state / "coduck" / "clones.json", home / ".local" / "state" / "coduck" / "clones.json")
    shown_after = coduck(tmp_path, "review", "show", "-r", first, env=there)
    comments_after = coduck(tmp_path, "issue", "comments", "1", env=there)

    assert (ran.returncode, ran.stderr) == (0, "")
    assert ran.stdout == f"wrote main of the state repository, its 2 reviews and its 1 ref of comments to {bundles / 'state' / 'state.bundle'}\n"
    assert g.refs(restored, "refs/") == {name: sha for name, sha in g.refs(store, "refs/").items() if not name.startswith(lf.INCOMING)}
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
    server.settled()

    ran = backup(isolated, tmp_path / "bundles")
    fetched = g.init_bare(tmp_path / "fetched.git")
    g.git(fetched, "fetch", "-q", str(bundle), "refs/heads/main:refs/heads/main", "refs/coduck/*:refs/coduck/*")

    assert ran.returncode == 0, ran.stderr
    assert sorted(g.bundle_heads(fetched, bundle)) == sorted(name for name in g.refs(store, "refs/") if not name.startswith(lf.INCOMING))
    assert [name for name in g.refs(store, "refs/") if not name.startswith(("refs/heads/main", "refs/coduck/reviews/", "refs/coduck/branches/", "refs/coduck/comments/", lf.FETCHED, lf.INCOMING))] == []
    for branch in ("main", "feature", "second"):
        assert not g.has_object(fetched, g.commit_of(repo.root, branch)), branch


def test_no_clone_is_bundled_not_even_one_that_still_keeps_reviews(repo, coduck, note, isolated, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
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
    assert sorted(path.relative_to(bundles).as_posix() for path in bundles.rglob("*")) == ["state", "state/actions.log", "state/clones.json", "state/remote", "state/state.bundle"]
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
        coduck.ok(tmp_path, "issue", "attach", "12", file)
    bundles = tmp_path / "bundles"

    ran = backup(isolated, bundles)
    home = tmp_path / "restoring"
    restored = restored_as_install_says(bundles / "state" / "state.bundle", home)
    there = start_server({"XDG_STATE_HOME": str(home / ".local" / "state")})
    served = {file: there.get(f"/assets/issues/{issue}/{file}") for file in files}

    assert (ran.returncode, ran.stderr, ran.stdout) == (0, "", f"wrote main of the state repository to {bundles / 'state' / 'state.bundle'}\n")
    assert sf.entries_at(restored) == sf.entries_at(store)
    assert {file: (found.status, found.body) for file, found in served.items()} == {file: (200, data) for file, data in files.items()}


def bundled(cwd: Path, bundle: Path) -> dict[str, str]:
    """Every ref the bundle holds, with its commit."""
    return {ref: sha for sha, ref in (line.split(" ", 1) for line in g.git(cwd, "bundle", "list-heads", str(bundle)).splitlines() if line)}


def files_under(folder: Path) -> dict[str, bytes]:
    """The bytes of every file below the folder, by its path from there."""
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def test_the_backup_of_a_named_state_repository_holds_its_log_its_drafts_and_its_remote(repo, coduck, start_server, note, isolated, tmp_path):
    """Rule 412: coduck state backup DIR default backs up the state repository named default, the one the state folder
    holds and the current one, as coduck state backup DIR does: a bundle of main, every ref under refs/coduck/ and the
    copies under refs/fetched/, and no ref under refs/incoming/; whole copies of the log of actions, the reviewer's
    drafts and the registry of clones; and the remote's URL in DIR/remote. Nothing else of the state folder goes into
    it, and a name that is no state repository here is refused, writing nothing."""
    bare = lf.remote_set(coduck, tmp_path, tmp_path)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = start_server(None, gs.quiet_server())
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft kept for later.")
    server.stop()
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Pending until a push."))
    folder = isolated.state / "coduck"
    store = folder / "state.git"
    g.git(store, "update-ref", lf.incoming_of(sf.MAIN), g.commit_of(store, sf.MAIN))
    named, current, unknown = tmp_path / "named", tmp_path / "current", tmp_path / "unknown"

    by_name = coduck(tmp_path, "state", "backup", str(named), "default")
    by_default = coduck(tmp_path, "state", "backup", str(current))
    refused = coduck(tmp_path, "state", "backup", str(unknown), "elsewhere")

    assert [(ran.status, ran.err) for ran in (by_name, by_default)] == [(0, "")] * 2
    for made in (named, current):
        heads = bundled(tmp_path, made / "state.bundle")
        assert heads == {ref: sha for ref, sha in g.refs(store, "refs/").items() if ref.startswith((sf.MAIN, "refs/coduck/", lf.FETCHED))}
        assert lf.copy_of(sf.MAIN) in heads
        assert [ref for ref in heads if ref.startswith(lf.INCOMING)] == []
        kept = files_under(made)
        assert {path: data for path, data in kept.items() if path not in ("state.bundle", "remote")} == {path: data for path, data in files_under(folder).items() if path in ("actions.log", "clones.json") or path.startswith("drafts/")}
        assert any(path.startswith("drafts/") for path in kept)
        assert kept["remote"].decode().rstrip("\n") == str(bare)
    assert refused.status == 1
    assert not unknown.exists() or list(unknown.iterdir()) == []


def test_a_backup_taken_while_writes_go_on_is_one_moments_state(repo, coduck, note, isolated, tmp_path):
    """Rule 412: the backup holds the write lock for its whole run, so a write that comes while it bundles waits for it,
    and the bundle and the copied log are of one moment: neither holds the write that waited, and every entry the
    copied log holds pending on the review is a commit of the bundled review over its copy."""
    lf.remote_set(coduck, tmp_path, tmp_path)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Pending before the backup."))
    store = sf.state_path(isolated)
    ref = g.review_ref(name)
    before = g.commit_of(store, ref)
    stopper = lf.Stopper(tmp_path, lf.log_file(), watched=("update-ref", "bundle"))
    stopper.arm("hold", sub="bundle")
    dest = tmp_path / "backup"

    backing = coduck.spawn(tmp_path, "state", "backup", str(dest), env=stopper.env)
    stopper.wait_held("bundle")
    writing = coduck.spawn(repo.worktree, "review", "reply", "conversation", note("Written while the backup bundles."))
    time.sleep(1)
    waited = (writing.poll() is None, g.commit_of(store, ref))
    stopper.release()
    backed = coduck.finish(backing, 60)
    written = coduck.finish(writing, 60)

    assert waited == (True, before)
    assert [(ran.status, ran.err) for ran in (backed, written)] == [(0, "")] * 2
    after = g.commit_of(store, ref)
    late = lf.action_of(store, after)
    heads = bundled(tmp_path, dest / "state.bundle")
    assert heads[ref] == before
    copied = dest / "actions.log"
    assert late not in lf.entry_ids(copied)
    over = [action for _, action in lf.carried(store, before, heads.get(lf.copy_of(ref)))]
    assert [entry["id"] for entry in lf.entries(copied) if any(part["ref"] == ref for part in entry["parts"])] == over


def test_a_restore_with_a_pending_entry_pushes_it_at_the_next_turn(repo, coduck, start_server, note, isolated, tmp_path, monkeypatch):
    """Rule 412: restored as deploy/install.md says, from the bundle and the files beside it, the state repository has
    its remote again and its log, with the entries the remote had not taken; the first turn of a server there pushes
    them, and once the remote took them nothing is pending."""
    bare = lf.remote_set(coduck, tmp_path, tmp_path)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Pending at the backup."))
    store = sf.state_path(isolated)
    ref = g.review_ref(name)
    tip = g.commit_of(store, ref)
    pending = lf.pending_ids(ref)
    dest = tmp_path / "backup"
    coduck.ok(tmp_path, "state", "backup", str(dest))
    home = tmp_path / "restoring"

    restored = restored_as_install_says(dest / "state.bundle", home)
    there = home / ".local" / "state"
    monkeypatch.setenv("XDG_STATE_HOME", str(there))
    kept = (g.git(restored, "config", "remote.origin.url").strip(), lf.pending_ids(ref))
    server = start_server(None, rf.quick(soon=1))
    # The entries leave the log just before the transaction that moves the copy, so the copy is waited for too.
    until(
        lambda: rf.refs_of(bare).get(ref) == tip and lf.pending_ids(ref) == [] and g.refs(restored, lf.copy_of(ref)).get(lf.copy_of(ref)) == tip,
        timeout=30,
        what="the push of the restored review, the entries leaving the log and the copy at the pushed commit",
    )
    server.stop()

    assert len(pending) == 2
    assert kept == (str(bare), pending)
    assert g.commit_of(restored, ref) == tip
    assert g.commit_of(restored, lf.copy_of(ref)) == tip
    assert lf.ref_problems(restored) == []
