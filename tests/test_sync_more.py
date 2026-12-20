"""What the sync's own code holds beyond the oracle of rules 386 to 389. The replay chooses its refs: where the
incoming tip of a ref with pending parts moved, every ref with pending parts is built again in the same step, so that
a comment made offline on a passage of an issue's text this instance changed reads main as the replay merged it, and
its anchor follows its lines into the merged text, also where its comments ref did not move at the remote or is not
there yet. A head the server recorded that does not land on what came in is dropped, never held back (rule 354). A
taking in stopped between its record and its mark is finished by the next holder of the lock, also on a ref that
holds a part held back (rules 383 and 387)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time

import pytest

import gitfixtures as g
import gitstarts as gs
import joinfixtures as jf
import logfixtures as lf
import pinsfixtures as pf
import remotefixtures as rf
import statefixtures as sf
import syncfixtures as sync
from conftest import environment
from syncfixtures import ISSUE, SLACK

PATH = f"issues/{ISSUE}.md"
TEXT = "The state goes to its remote soon after a change.\n\nA push that fails is said.\n\nNothing is forced.\n"
CHANGED = TEXT.replace("Nothing is forced.", "Nothing is forced, ever.")
LONGER = f"Seen on the slow runner.\n\n{TEXT}"
MERGED = LONGER.replace("Nothing is forced.", "Nothing is forced, ever.")
FILES = sync.FILES | {PATH: sf.issue("Push the state", state="todo", text=TEXT)}


def line_of(text: str, line: str) -> int:
    """The number of the line in the whole text, its first line 1."""
    return text.split("\n").index(line) + 1


def blob_of(store, text: str) -> str:
    return g.git(store, "hash-object", "-" * 2 + "stdin", input=text).strip()


@pytest.mark.parametrize("before", [False, True], ids=["a comments ref the remote lacks", "a comments ref the remote holds unmoved"])
def test_a_comment_made_offline_follows_its_lines_into_a_text_the_replay_merged(before, isolated, repo, coduck, start_server, note, tmp_path):
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path, files=FILES)
    first.serve()
    there = second.serve()
    if before:
        first.served().new_comment("issues", ISSUE, "A first word on the issue.")
    sync.both_at_rest(first, second, remote)
    second.offline()
    second.ok("issue", "text", ISSUE, note(CHANGED))
    file = sf.file_at(second.store, PATH)
    at = line_of(file, "Nothing is forced, ever.")
    tid = there.new_comment("issues", ISSUE, "Is never too strong?", anchor={"startLine": at, "endLine": at, "blob": there.comments("issues", ISSUE)["blob"]})
    first.ok("issue", "text", ISSUE, note(LONGER))
    sync.at_rest(first, remote)

    second.online()
    sync.both_at_rest(first, second, remote)
    merged = sf.file_at(second.store, PATH)
    moved = line_of(merged, "Nothing is forced, ever.")
    event = sf.comment_threads(second.store, "issues", ISSUE)[tid][0]
    views = [{thread["id"]: thread for thread in instance.served().comments("issues", ISSUE)["threads"]}[tid] for instance in (first, second)]

    assert merged == file.replace(TEXT.replace("Nothing is forced.", "Nothing is forced, ever."), MERGED)
    assert sf.file_at(first.store, PATH) == merged
    assert moved == at + 2
    assert (event["anchor"]["startLine"], event["anchor"]["endLine"], event["anchor"]["blob"]) == (moved, moved, blob_of(second.store, merged))
    assert [(view["position"], view["outdated"]) for view in views] == [({"startLine": moved, "endLine": moved}, False)] * 2
    assert second.held() == []
    sync.reads_alike(first, second, comments=[("issues", ISSUE)])


MINE = g.DESCRIPTION.replace("calculator a mean.", "calculator a mean, as written here.")
THEIRS = g.DESCRIPTION.replace("calculator a mean.", "calculator a mean, as written there.")
# A fetch and a taking in of the instance's state repository, with every module of the command loaded, stopped as by a
# loss of power once the record of the taking in is durable and before any ref moved.
STOPPED = (
    "import os\n"
    "from coduck import cli, common, git, remote\n"
    "with common.chosen():\n"
    "    remote.fetch(30)\n"
    "    git.transaction = lambda *args, **kwargs: os._exit(3)\n"
    "    remote.take_in()\n"
)


def opened(instance: sync.Instance, note) -> str:
    return sync.CoDuck.opened(instance.run("review", "new", note(g.DESCRIPTION)))


def test_a_head_the_server_recorded_that_does_not_land_is_dropped_and_not_held(isolated, repo, coduck, start_server, note, tmp_path):
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    first.serve()
    second.serve()
    name = opened(first, note)
    sync.both_at_rest(first, second, remote)
    second.offline()
    here = g.commit_files(second.repo.worktree, {"notes.md": "Written on the second machine.\n"}, "Add a note here")
    sync.until(lambda: g.read_review(second.store, name).review["head"] == here, what="the head the second server records offline")
    made = [entry for entry in second.entries() if entry["kind"] == "head"][-1]
    there = g.commit_files(first.repo.worktree, {"notes.md": "Written on the first machine.\n"}, "Add a note there")
    sync.until(lambda: g.read_review(first.store, name).review["head"] == there, what="the head the first server records")
    sync.at_rest(first, remote)

    second.online()
    sync.both_at_rest(first, second, remote)
    dropped = [record for record in second.records() if record.kind == "replayed" and made["id"] in record.payload.get("dropped", [])]

    assert (made["by"], made.get("unasked")) == ({"name": "coduck", "role": None, "through": None}, True)
    assert len(dropped) == 1
    assert second.held() == []
    assert second.view()["held"] == 0
    assert [g.read_review(instance.store, name).review["head"] for instance in (first, second)] == [there, there]
    sync.reads_alike(first, second, reviews=[name])


def test_a_taking_in_stopped_before_its_mark_is_finished_by_the_next_command(isolated, repo, coduck, start_server, note, tmp_path):
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.both_at_rest(first, second, remote)
    second.offline()
    second.ok("review", "text", "-r", name, note(MINE))
    first.ok("review", "text", "-r", name, note(THEIRS))
    sync.at_rest(first, remote)
    second.online()
    sync.both_at_rest(first, second, remote)
    held = [item["id"] for item in second.held()]
    second.served().stop()
    first.ok("review", "reply", "conversation", note("One more word from the first machine."))
    sync.at_rest(first, remote)
    before = second.tip(ref)

    stopped = subprocess.run([sys.executable, "-c", STOPPED], cwd=second.repo.root, env=environment(second.env), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    unfinished = [record.kind for record in second.records()][-1], second.tip(ref)
    second.ok("review", "list")
    tips = [second.tip(each) for each in (ref, lf.copy_of(ref), lf.incoming_of(ref))]

    assert stopped.returncode == 3, stopped.stderr
    assert len(held) == 1
    assert unfinished == ("taken", before)
    assert tips == [sync.remote_refs(remote)[ref]] * 3
    assert [record.kind for record in second.records()][-1] == "applied"
    second.serve()
    sync.at_rest(second, remote)
    assert [item["id"] for item in second.held()] == held
    sync.reads_alike(first, second, reviews=[name])


def stopped_at_its_transaction(instance: sync.Instance) -> list[str]:
    """Runs STOPPED for the instance, its server stopped, and answers the kinds of the records its log ends with."""
    stopped = subprocess.run([sys.executable, "-c", STOPPED], cwd=instance.repo.root, env=environment(instance.env), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    assert stopped.returncode == 3, stopped.stderr
    return [record.kind for record in instance.records()]


def test_a_replay_stopped_before_its_refs_moved_drops_the_servers_head_on_recovery(isolated, repo, coduck, start_server, note, tmp_path):
    """Rules 354, 383 and 384, item 8: recovery of a replay that dropped a head nobody asked for leaves the review's
    ref at what the uninterrupted replay put it at, its copy, though no live part is on it any more."""
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.both_at_rest(first, second, remote)
    second.offline()
    here = g.commit_files(second.repo.worktree, {"notes.md": "Written on the second machine.\n"}, "Add a note here")
    sync.until(lambda: g.read_review(second.store, name).review["head"] == here, what="the head the second server records offline")
    second.served().stop()
    there = g.commit_files(first.repo.worktree, {"notes.md": "Written on the first machine.\n"}, "Add a note there")
    sync.until(lambda: g.read_review(first.store, name).review["head"] == there, what="the head the first server records")
    sync.at_rest(first, remote)
    second.online()

    kinds = stopped_at_its_transaction(second)
    second.ok("review", "list")

    assert kinds[-1] == "replayed"
    assert [second.tip(each) for each in (ref, lf.copy_of(ref))] == [sync.remote_refs(remote)[ref]] * 2
    assert g.read_review(second.store, name).review["head"] == there
    second.serve()
    sync.at_rest(second, remote)
    assert second.held() == []
    sync.reads_alike(first, second, reviews=[name])


@pytest.mark.parametrize("before", [False, True], ids=["a comments ref the remote lacks", "a comments ref the remote holds unmoved"])
def test_a_replay_stopped_before_its_refs_moved_moves_a_comments_anchor_on_recovery(before, isolated, repo, coduck, start_server, note, tmp_path):
    """Rules 353, 383, 384, item 8, and 389: recovery of a replay that merged an issue's text builds the comment made
    on that text again on main as the replay built it, as the uninterrupted replay does, though its commit carries
    its action id already."""
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path, files=FILES)
    first.serve()
    there = second.serve()
    if before:
        first.served().new_comment("issues", ISSUE, "A first word on the issue.")
    sync.both_at_rest(first, second, remote)
    second.offline()
    second.ok("issue", "text", ISSUE, note(CHANGED))
    at = line_of(sf.file_at(second.store, PATH), "Nothing is forced, ever.")
    tid = there.new_comment("issues", ISSUE, "Is never too strong?", anchor={"startLine": at, "endLine": at, "blob": there.comments("issues", ISSUE)["blob"]})
    second.served().stop()
    first.ok("issue", "text", ISSUE, note(LONGER))
    sync.at_rest(first, remote)
    second.online()

    kinds = stopped_at_its_transaction(second)
    second.ok("review", "list")
    merged = sf.file_at(second.store, PATH)
    moved = line_of(merged, "Nothing is forced, ever.")
    event = sf.comment_threads(second.store, "issues", ISSUE)[tid][0]

    assert kinds[-1] == "replayed"
    assert moved == at + 2
    assert (event["anchor"]["startLine"], event["anchor"]["blob"]) == (moved, blob_of(second.store, merged))
    second.serve()
    sync.both_at_rest(first, second, remote)
    views = [{thread["id"]: thread for thread in instance.served().comments("issues", ISSUE)["threads"]}[tid] for instance in (first, second)]
    assert [(view["position"], view["outdated"]) for view in views] == [({"startLine": moved, "endLine": moved}, False)] * 2
    sync.reads_alike(first, second, comments=[("issues", ISSUE)])


@pytest.mark.parametrize("trigger", ["a broken record of the log", "a main of a later format taken in"])
def test_a_pusher_that_may_not_write_keeps_its_pace_once_a_fetch_is_due(trigger, coduck, start_server, isolated, tmp_path):
    """Rules 398 and 430: where the log stops every write, or main came in from another instance in a format this
    version does not read, a turn neither fetches nor pushes, and the next comes at its pace, also once the fetch it
    skipped is due, rather than at once again and again."""
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    git = rf.logging_git(tmp_path)
    assert rf.command(tmp_path, "state", "remote", "set", remote, env=git.env).status == 0
    server = start_server(git.env, argv=sync.Pace(soon=1, fetch_shown=1, fetch_idle=1).argv())
    rf.until_view(server, lambda found: found["fetched"] is not None and rf.went(found), SLACK, "the first fetch and push")
    if trigger == "a broken record of the log":
        with lf.log_file(isolated.state / "coduck").open("ab") as log:
            log.write(lf.framed(b"no record"))
    else:
        later = jf.by_hand_at(remote, {"format": "2\n"})
        sync.until(lambda: g.rev_parse(store, sf.MAIN) == later, what="the main of a later format taken in")
    rf.until_view(server, rf.failed, SLACK, "the turn that says it cannot run")
    time.sleep(2)
    before = len(git.calls())
    time.sleep(3)

    assert len(git.calls()) - before <= 40, f"{len(git.calls()) - before} git calls in 3 seconds"


# Runs the command line after the counter's folder and the limit, the first LIMIT times it is run.
COUNTED = (
    "import subprocess\n"
    "import sys\n"
    "from pathlib import Path\n"
    "count, limit, *argv = sys.argv[1:]\n"
    "done = int(Path(count).read_text()) if Path(count).exists() else 0\n"
    "if done < int(limit):\n"
    "    Path(count).write_text(str(done + 1))\n"
    "    sys.exit(subprocess.run(argv).returncode)\n"
)


def test_a_turn_that_ran_out_of_rounds_is_followed_by_one_that_fetches_and_goes_on(isolated, repo, coduck, start_server, note, tmp_path):
    """Rule 397: a remote that moves before each of the three pushes of one turn ends that turn; the next turn, after
    the pause a turn has, fetches and replays and pushes, with no Try again and no fetch due by the pace."""
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    first.serve()
    second.serve(sync.Pace(soon=1, fetch_shown=600, fetch_idle=600, attempts=3))
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    second.net.before("push", [sys.executable, "-c", COUNTED, str(tmp_path / "moves"), "3", *sync.moving(remote, ref)])
    pushes = len(second.net.pushes())

    second.ok("review", "note", "add", note("Pushed once the remote stops moving."))
    noted = [entry for entry in second.entries() if entry["kind"] == "note"][-1]["id"]
    sync.until(lambda: noted in g.git(remote, "log", ref), timeout=2 * SLACK, what="the note at the remote with no Try again")

    assert (tmp_path / "moves").read_text() == "3"
    assert [push.ok for push in second.net.pushes()[pushes:]][:4] == [False, False, False, True]


PASSWORD_GIT = """#!/bin/sh
for arg do
    case $arg in
        fetch|push) echo "fatal: unable to access '{url}/': The requested URL returned error: 403" >&2; exit 128 ;;
    esac
done
exec {git} "$@"
"""


def test_the_words_of_a_failed_fetch_and_push_hold_no_credential_of_the_url(coduck, start_server, isolated, tmp_path):
    """The words git gives for a fetch and a push that failed reach the remote's view, the server's log and the test
    of a new setting without the user and password of the URL, as everything CoDuck says of a URL."""
    rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    settings = {f"url.{remote}.insteadOf": rf.PASSWORD_URL}
    assert rf.command(tmp_path, "state", "remote", "set", rf.PASSWORD_URL, env=rf.configured(settings)).status == 0
    folder = tmp_path / "failing-git"
    folder.mkdir()
    (folder / "git").write_text(PASSWORD_GIT.format(url=rf.PASSWORD_URL, git=shutil.which("git")))
    (folder / "git").chmod(0o755)
    env = rf.configured(settings) | {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}
    server = start_server(env, argv=rf.quick(soon=1))

    told = rf.until_view(server, lambda found: found["fetched"] is not None and not found["fetched"]["ok"] and rf.failed(found), SLACK, "the failed fetch and push")
    refused = rf.command(tmp_path, "state", "remote", "set", rf.PASSWORD_URL, env=env)
    logged = "".join(path.read_text() for path in server.folder.glob("serve-*.err"))

    assert "example.test" in told["fetched"]["error"] and "example.test" in told["last"]["error"]
    assert rf.PASSWORD not in json.dumps([told["fetched"], told["last"]])
    assert (refused.status, "example.test" in refused.err, rf.PASSWORD in refused.err) == (1, True, False)
    assert rf.PASSWORD not in logged


def test_an_acceptance_never_moves_what_the_remote_holds_back_past_a_fetch(isolated, coduck, note, tmp_path):
    """Rules 386 and 388: an acceptance puts the copy at the commit the remote took, and what the remote was seen to
    hold there only where that comes after it, never back past what a fetch brought meanwhile, outside the lock."""
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=rf.configured())
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while no server runs")
    taken = g.commit_of(store, sf.MAIN)
    later = rf.commit_on(store, taken, "Pushed on top by another instance")
    g.git(store, "update-ref", sf.MAIN, taken, later)
    g.git(store, "update-ref", lf.incoming_of(sf.MAIN), later)
    script = "import sys\nfrom coduck import actions, cli, common\nwith common.chosen():\n    actions.accepted({sys.argv[1]: sys.argv[2]})\n"

    accepted = subprocess.run([sys.executable, "-c", script, sf.MAIN, taken], cwd=tmp_path, env=environment(rf.configured()), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)

    assert accepted.returncode == 0, accepted.stderr
    assert [g.rev_parse(store, each) for each in (sf.MAIN, lf.copy_of(sf.MAIN), lf.incoming_of(sf.MAIN))] == [taken, taken, later]


# A git that applies the first line of a transaction of update-ref on its own and waits while the file hold is there,
# as git, which moves the refs of a transaction one by one in the order given, shows them to a reader between two moves.
BETWEEN_MOVES_GIT = """#!/bin/sh
case " $* " in
    *" update-ref "*stdin*) ;;
    *) exec {git} "$@" ;;
esac
body=$(grep -v -x -e start -e prepare -e commit)
first=$(printf '%s\\n' "$body" | head -n 1)
rest=$(printf '%s\\n' "$body" | tail -n +2)
printf 'start\\n%s\\nprepare\\ncommit\\n' "$first" | {git} "$@" || exit $?
printf '%s\\n' "$first" > {folder}/held
waited=0
while [ -e {folder}/hold ] && [ $waited -lt 600 ]; do sleep 0.05; waited=$((waited + 1)); done
[ -z "$rest" ] || printf 'start\\n%s\\nprepare\\ncommit\\n' "$rest" | {git} "$@"
"""


def test_a_read_between_the_ref_moves_of_an_acceptance_names_no_ref_rewritten_at_the_remote(isolated, coduck, start_server, tmp_path):
    """Rules 368 and 388: an acceptance moves what the remote is seen to hold before the copy, so that a read of the
    problems between its ref moves, which a request of the server and coduck state problems make with no lock, never
    finds a copy ahead of what the remote holds, which names a ref rewritten by hand at the remote."""
    store = rf.seeded(isolated)
    coduck.ok(tmp_path, "state", "remote", "set", rf.bare(tmp_path), env=rf.configured())
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Taken by the remote")
    taken = g.commit_of(store, sf.MAIN)
    server = start_server(argv=gs.quiet_server())
    folder = tmp_path / "between-moves-git"
    folder.mkdir()
    (folder / "git").write_text(BETWEEN_MOVES_GIT.format(git=shutil.which("git"), folder=folder))
    (folder / "git").chmod(0o755)
    (folder / "hold").touch()
    script = "import sys\nfrom coduck import actions, cli, common\nwith common.chosen():\n    actions.accepted({sys.argv[1]: sys.argv[2]})\n"
    env = environment(rf.configured()) | {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}
    accepting = subprocess.Popen([sys.executable, "-c", script, sf.MAIN, taken], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        rf.until(lambda: (folder / "held").exists(), timeout=SLACK, what="the acceptance between its ref moves")
        problems = server.get("/api/problems").expect_ok().json["problems"]
    finally:
        (folder / "hold").unlink()
        _, err = accepting.communicate(timeout=60)

    assert accepting.returncode == 0, err
    assert [found["words"] for found in problems if found["path"] == sf.MAIN] == []
    assert [g.rev_parse(store, each) for each in (sf.MAIN, lf.copy_of(sf.MAIN), lf.incoming_of(sf.MAIN))] == [taken] * 3


def test_a_head_the_server_records_moves_no_activity_and_one_a_person_records_does(repo, coduck, start_server, isolated, note):
    """Rule 354 as amended: the head the server records by itself, for neither side, moves no review's activity, so
    that every instance reads the same one, the commit time of the branch's head counting already; a head a person
    records moves it as before."""
    sf.seed(isolated, sf.REVIEWED)
    store = sf.state_path(isolated)
    now = int(time.time())
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env={"GIT_COMMITTER_DATE": f"@{now - 3 * 3600} +0000"}))
    server = start_server(argv=sync.Pace().argv())
    later = g.commit_files(repo.worktree, {"more.txt": "more\n"}, "Add more", when=now - 90 * 60)
    sync.until(lambda: g.read_review(store, name).review["head"] == later, what="the head the server records")
    by_the_server = rf.seconds(server.entry(name)["activity"])
    server.stop()
    quiet = start_server(argv=gs.quiet_server())
    g.commit_files(repo.worktree, {"more.txt": "more and more\n"}, "Add more again", when=now - 80 * 60)
    coduck.ok(repo.worktree, "review", "head")
    by_a_person = rf.seconds(quiet.entry(name)["activity"])

    assert g.commit_info(store, g.history(store, g.review_ref(name))[1]).message.split("\n", 1)[0] == "head by coduck"
    assert by_the_server == now - 90 * 60
    assert by_a_person >= now - 60


def test_a_clone_git_cannot_list_costs_its_own_heads_alone_and_is_said_once(isolated, repo, coduck, start_server, note, tmp_path):
    """Rule 354, its second bullet: a registered clone whose refs git cannot list keeps the server from recording the
    heads of its reviews alone: the turn goes on, fetches and pushes, and the server's log says why once."""
    first, _second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    opened(first, note)
    server = first.serve(sync.Pace(soon=1, fetch_shown=1, fetch_idle=1))
    sync.at_rest(first, remote)
    g.pack_refs(repo.root)
    packed = repo.root / ".git" / "packed-refs"
    packed.chmod(0)
    try:
        first.ok("issue", "set", ISSUE, "state", "in progress", cwd=tmp_path)
        sync.until(lambda: sync.remote_refs(remote)[sf.MAIN] == first.tip(sf.MAIN), timeout=2 * SLACK, what="the push of main while the clone cannot be read")
        time.sleep(3)
        said = [line for path in server.folder.glob("serve-*.err") for line in path.read_text().splitlines() if "packed-refs" in line]
    finally:
        packed.chmod(0o644)

    assert len(said) == 1, said


def test_a_pins_ref_taken_in_from_the_remote_is_no_problem(isolated, repo, coduck, start_server, note, tmp_path):
    """Rules 386 and 387: the pins ref the fetch takes and the sync takes in reads as what it is, at its copy and at
    what the remote holds, and no command or view names it a problem."""
    _first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    theirs = pf.written(remote, json.dumps(sf.pins_of([sync.PROJECT]), indent=2) + "\n")
    second.serve()
    sync.turned(second, remote)

    problems = second.run("state", "problems", cwd=tmp_path)

    assert second.tip(pf.REF) == theirs
    assert pf.read(second.served())["pins"] == [sync.PROJECT]
    assert (problems.status, "pins" in problems.out + problems.err) == (0, False), problems.out + problems.err
    assert second.view()["problems"] == []


# The pusher of a server started on the state repository default, whose turns note the folder they work on; the
# hold of the server on default then ends, as when it stops, and current names another state repository while the
# thread still turns.
KEPT_ON = (
    "import json\n"
    "import sys\n"
    "import time\n"
    "from coduck import cli, common, remote\n"
    "seen = []\n"
    "real = remote.unwritable\n"
    "def noted():\n"
    "    seen.append(str(common.repository_dir()))\n"
    "    return real()\n"
    "remote.unwritable = noted\n"
    "remote.SOON = 0.2\n"
    "pusher = remote.Pusher()\n"
    "with common.chosen():\n"
    "    pusher.begin()\n"
    "    time.sleep(1)\n"
    "common.make_current(sys.argv[1])\n"
    "time.sleep(1)\n"
    "pusher.end()\n"
    "print(json.dumps(seen))\n"
)


def test_the_pushers_thread_keeps_the_state_repository_it_started_on_until_it_ends(isolated, tmp_path):
    """Rule 410: the turns of a server's pusher work on the state repository the server started on, also those that
    still run once the server's own hold of it ended, after current named another one."""
    rf.seeded(isolated)
    other = isolated.state / "coduck" / "repositories" / "other"
    other.mkdir(parents=True)

    ran = subprocess.run([sys.executable, "-c", KEPT_ON, "other"], cwd=tmp_path, env=environment(rf.configured()), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    seen = json.loads(ran.stdout.strip().splitlines()[-1]) if ran.returncode == 0 else None

    assert ran.returncode == 0, ran.stderr
    assert seen and set(seen) == {str(isolated.state / "coduck")}, seen
