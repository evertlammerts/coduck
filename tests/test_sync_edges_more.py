"""Where the sync, the watch, the migration and the restore of the backup meet a case the oracle does not reach: the
refusal of a migration whose fetch failed says no credential of the remote's URL (rule 361); a watch that starts while
a write is pending tells it no second time though a replay made it again and the remote took it between the listing
of the refs and the seeding (rules 209 and 394); the restore of deploy/install.md over an instance leaves the place
holding what the backup holds alone (rule 412); and a change of any local ref, taken in or built again, clears the
outcome of every ref's last push, so that a ref the remote's own rule declined goes again with it (rule 388)."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import logfixtures as lf
import remotefixtures as rf
import statefixtures as sf
import syncfixtures as sync
from coduck import actions, common, git, migrations, watch
from syncfixtures import ISSUE, MAIN

ROOT = Path(__file__).resolve().parents[1]


# ==== the migration's fetch, rule 361

SECRET_URL = "https://ada:synthetic-token@example.test/state.git?key=synthetic-query"


def test_the_refusal_of_a_migration_whose_fetch_failed_names_no_credential_of_the_url(isolated, tmp_path, monkeypatch):
    where = g.init_bare(tmp_path / "state.git")
    g.git(where, "config", rf.KEY, SECRET_URL)

    def failing(*args: object, **kwargs: object) -> None:
        raise git.GitError(f"fatal: unable to access '{SECRET_URL}/': The requested URL returned error: 403")

    monkeypatch.setattr(git, "fetch_refs", failing)

    with pytest.raises(common.Refused) as refused:
        migrations.at_remote(where)

    said = str(refused.value)
    assert "example.test/state.git" in said
    assert [secret for secret in ("synthetic-token", "synthetic-query") if secret in said] == []


# ==== the watch's seeding, rules 209 and 394

OTHER = "another-session"
NOTED = {"author": OTHER, "role": "agent", "at": "2026-12-08T09:00:00+00:00", "text": "Seen on another machine.", "seq": 1}


@dataclass
class Log:
    """The stand in of the log of actions: the ids of the entries it holds now, which every read answers."""

    ids: list[str]
    broken: str | None = None

    def live(self) -> dict[str, None]:
        return dict.fromkeys(self.ids)


def made_again(store: Path, commit: str, parent: str) -> str:
    """The commit a replay makes of the commit's entry on parent: the files the commit changed set on the parent's
    tree, with the commit's message, author and time, its action id among them."""
    files, before = g.tree_files(store, commit), g.tree_files(store, f"{commit}^")
    tree = g.tree_files(store, parent) | {path: blob for path, blob in files.items() if before.get(path) != blob}
    info = g.commit_info(store, commit)
    identity = {"GIT_AUTHOR_NAME": info.author_name, "GIT_AUTHOR_EMAIL": "", "GIT_COMMITTER_NAME": info.author_name, "GIT_COMMITTER_EMAIL": ""} | g.dated(g.author_time(store, commit))
    return g.git(store, "commit-tree", g.nested_tree(store, tree), "-p", parent, input=info.message, env=identity).strip()


@pytest.mark.parametrize("later", [False, True], ids=["from now", "from a time after the reply"])
def test_a_reply_made_again_and_taken_between_the_listing_and_the_seeding_is_told_no_second_time(later, isolated, repo, coduck, note, monkeypatch):
    sf.seed(isolated, sf.REVIEWED)
    store = sf.state_path(isolated)
    ref = g.review_ref(coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION))))
    opened = g.commit_of(store, ref)
    coduck.ok(repo.worktree, "reply", "conversation", note("Written while this machine was offline."))
    replied = g.commit_of(store, ref)
    g.git(store, "update-ref", actions.copy_of(ref), opened)
    log = Log([g.version_of(store, replied)])
    monkeypatch.setattr(actions, "read", lambda: log)
    seen = watch.Seen()

    seen.look()
    held = watch.tips(store)
    # A replay makes the reply again on a note of another instance, and the remote takes it, before the watch seeds.
    noted = lf.instance_commit(store, opened, {"notes/0f0f0f0f.json": json.dumps(NOTED) + "\n"}, f"note by {OTHER}", OTHER, "agent")
    again = made_again(store, replied, noted)
    for name in (ref, actions.copy_of(ref), actions.incoming_of(ref)):
        g.git(store, "update-ref", name, again)
    log.ids = []
    printed = watch.unseen(watch.since(store, g.author_time(store, replied) + 1, held), seen) if later else []
    seen.seed(store, held)
    seen.look()
    printed += watch.unseen(watch.changes(store, held, watch.tips(store)), seen)

    assert g.version_of(store, again) == g.version_of(store, replied)
    assert [commit.sha for commit in printed] == [noted]


# ==== the restore of the backup over an instance, rule 412

RESTORING = "## Restoring the state repository from the backup"
# What of a state repository's folder the backup holds and the restore puts back, beside the state repository.
KEPT = ("actions.log", "clones.json", "pins.json", "letter", "drafts")
ASIDE = "before-restore"


def files_in(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def restored(home: Path, bundle: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Runs the first block of the restore from the backup in deploy/install.md for default, with the bundle given, in
    the home given, as a person pastes it into a shell."""
    lines = (ROOT / "deploy" / "install.md").read_text().splitlines()
    start = lines.index(RESTORING)
    opened = next(n for n in range(start, len(lines)) if lines[n].startswith("```"))
    closed = next(n for n in range(opened + 1, len(lines)) if lines[n].startswith("```"))
    script = "\n".join(lines[opened + 1 : closed]).replace("BUNDLE", shlex.quote(str(bundle)))
    env = {key: value for key, value in os.environ.items() if key != "XDG_STATE_HOME"} | {"HOME": str(home)}
    return subprocess.run(["bash", "-c", script], cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)


def test_a_restore_over_an_instance_leaves_the_place_holding_what_the_backup_holds_alone(coduck, isolated, tmp_path):
    """The backup of a state repository of ids of digits, restored over the place of an instance that holds a letter,
    a log, a registry, pins and drafts of its own: the place holds of them exactly what the backup holds, the
    instance's own moved aside whole beside the state repository, and the restored state repository makes ids of
    digits; a second restore stops at that folder and changes nothing."""
    rf.seeded(isolated)
    coduck.ok(tmp_path, "issues", "new", "-p", "1-coduck", "-t", "Written before the backup")
    backup = tmp_path / "backup"
    coduck.ok(tmp_path, "backup", str(backup))
    home = tmp_path / "machine"
    place = home / ".local" / "state" / "coduck"
    g.init_bare(place / "state.git")
    for path, text in {"letter": "b\n", "actions.log": "the log of the instance replaced\n", "clones.json": '{"format": 1, "clones": {}}\n', "pins.json": '{"format": 1, "projects": []}\n', "drafts/0f0f.json": "[]\n"}.items():
        (place / path).parent.mkdir(parents=True, exist_ok=True)
        (place / path).write_text(text)
    before = files_in(place)

    ran = restored(home, backup / "state.bundle", tmp_path)
    after = files_in(place)
    again = restored(home, backup / "state.bundle", tmp_path)
    left = files_in(place)
    making = coduck(tmp_path, "issues", "new", "-p", "1-coduck", "-t", "Count the rows", env={"HOME": str(home), "XDG_STATE_HOME": None})

    assert ran.returncode == 0, ran.stderr
    assert {path: data for path, data in after.items() if path.split("/")[0] in KEPT} == {path: data for path, data in files_in(backup).items() if path.split("/")[0] in KEPT}
    assert files_in(place / ASIDE) == before
    assert again.returncode != 0
    assert ASIDE in again.stderr
    assert left == after
    assert making.status == 0, making.err
    assert re.fullmatch(r"created issue [0-9]+-count-the-rows, inbox\n", making.out), making.out


# ==== the outcomes of a push after a taking in or a replay, rule 388

# Run before each push of the instance: the first time alone, a commit on the remote's main by hand, as another
# instance's push there, so that the push finds main moved. It writes no two hyphens.
MOVED_ONCE = """
import os
import subprocess
import sys

git, remote, mark = sys.argv[1:]
if not os.path.exists(mark):
    open(mark, "w").close()
    env = dict(os.environ, GIT_AUTHOR_NAME="Hand Writer", GIT_AUTHOR_EMAIL="", GIT_COMMITTER_NAME="Hand Writer", GIT_COMMITTER_EMAIL="")

    def run(*args):
        return subprocess.run([git, *args], cwd=remote, env=env, capture_output=True, text=True, check=True).stdout.strip()

    tip = run("rev-parse", "refs/heads/main")
    run("update-ref", "refs/heads/main", run("commit-tree", tip + "^{tree}", "-p", tip, "-m", "Change main at the remote by hand"), tip)
"""


def alone(isolated, repo: g.Repo, coduck, start_server, tmp_path: Path) -> tuple[sync.Instance, Path]:
    """One instance of the state repository of syncfixtures on a bare repository of the test's folder, which coduck
    remote set, with a git of its own on its path and no server yet; answers it and the remote."""
    sf.seed(isolated, dict(sync.FILES), remote=False)
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    instance = sync.Instance("first", isolated.state, repo, sync.net(tmp_path / "first-git", remote), coduck, start_server)
    instance.ok("remote", remote, cwd=tmp_path)
    return instance, remote


def declining_under(remote: Path, prefix: str) -> None:
    """An update hook in the bare repository that refuses each ref under the prefix and takes every other one."""
    hook = remote / "hooks" / "update"
    hook.write_text(f'#!/bin/sh\ncase "$1" in\n    {prefix}*) echo "this remote takes no reviews" >&2; exit 1 ;;\nesac\nexit 0\n')
    hook.chmod(0o755)


def test_a_replay_that_moves_main_sends_again_the_review_the_remotes_rule_declined(isolated, repo, coduck, start_server, note, tmp_path):
    instance, remote = alone(isolated, repo, coduck, start_server, tmp_path)
    instance.serve(sync.NO_FETCH_BY_PACE)
    ref = g.review_ref(sync.CoDuck.opened(instance.run("open", note(g.DESCRIPTION))))
    sync.at_rest(instance, remote)
    instance.served().stop()
    declining_under(remote, g.BRANCHES)
    instance.ok("reply", "conversation", note("Pending on the review, which the remote declines."))
    instance.ok("issues", "set", ISSUE, "state", "in progress")
    real = shutil.which("git")
    assert real is not None
    instance.net.before("push", [sys.executable, "-c", MOVED_ONCE, real, str(remote), str(tmp_path / "moved")])
    pushes = len(instance.net.pushes())

    instance.serve(sync.NO_FETCH_BY_PACE)
    sync.until(lambda: sync.remote_refs(remote).get(MAIN) == instance.tip(MAIN) == instance.tip(actions.copy_of(MAIN)), what="main made again at the remote")
    sync.quiet(instance.net, 2)
    sent = [sorted(push.refs()) for push in instance.net.pushes()[pushes:]]

    assert (tmp_path / "moved").exists()
    assert {MAIN, ref} <= set(sent[0])
    assert sent[1:] == [sorted([MAIN, ref])]
    assert [refused for refused, _ in instance.view()["last"]["refused"]] == [ref]
