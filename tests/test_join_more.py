"""Rules 401, 403 and 408 and rules 465 and 466 of the commands: what the oracle of joining leaves open. A URL that
holds a user and a password, a query or a fragment is said without them in every line a join prints, in each of its
refusals, git's words among them, also where the folder keeps the URL with other credentials, and in the refusal of a
create while the letter is pending, and kept as given in the state repository's configuration; the line of a server
started before is printed by a run that made another state repository current alone; a join takes away what earlier
joins of its name left beside its place where no process runs them any more; a join run again on a remote that holds
another state repository, or one of a later format, by then takes nothing in and no letter there; a join goes on where
current names no state repository; a letter whose push the last round allowed goes through is taken; and a letter file
that holds neither a letter nor a pending join refuses every create with what it holds, while switch lists its state
repository with those words."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

import gitfixtures as g
import joinfixtures as jf
import remotefixtures as rf
import statefixtures as sf
from coduck import common, git
from coduck import remote as coducks_remote
from joinfixtures import NAME

GIVEN = "https://ada:not-a-real-token@example.test/team/state.git"
SHOWN = "https://example.test/team/state.git"
TOKEN = "not-a-real-token"


def said(*results) -> str:
    return "".join(result.out + result.err for result in results)


def test_a_join_says_its_url_without_credentials_and_keeps_it_as_given(coduck, isolated, tmp_path):
    """git's own configuration rewrites the URL to the remote's path here, so nothing reaches the network; the remote
    declines the letter's push first, and takes it on the second run."""
    remote = jf.shared(coduck, isolated, tmp_path)
    rf.declining(remote)
    second = jf.machine(coduck, tmp_path)
    env = rf.configured({f"url.{remote}.insteadOf": GIVEN})

    stopped = second.join(GIVEN, env=env)
    pending = second.run("issue", "new", "-p", "1", "-t", "Count the rows", env=env)
    rf.accepting(remote)
    finished = second.join(GIVEN, env=env)
    again = second.join(GIVEN, env=env)

    assert (stopped.status, stopped.out) == (1, "")
    assert stopped.err.endswith(f"; {jf.again(NAME, SHOWN)}\n"), stopped.err
    assert sf.outcome(pending) == (1, "", f"coduck: this instance has not taken its letter yet; run coduck state join {NAME} {SHOWN} again\n")
    assert sf.outcome(finished) == (0, jf.first_line(NAME, SHOWN, "b"), "")
    assert sf.outcome(again) == (1, "", f"coduck: {NAME} is joined already from {SHOWN}, as instance b; coduck state switch {NAME} makes it current\n")
    assert TOKEN not in said(stopped, pending, finished, again)
    assert rf.config_of(second.store())["remote.origin.url"] == GIVEN


def test_a_refusal_of_join_names_no_credentials_also_where_git_names_the_url(coduck, isolated, tmp_path):
    """A URL that git cannot fetch, with a token in its query, which git repeats in its words, and one of the wrong
    form, with a user and a password, which the check of the form repeats."""
    second = jf.machine(coduck, tmp_path)
    gone = tmp_path / "remotes" / "gone.git"
    queried = f"file://{gone}?key={TOKEN}"
    spaced = "https://ada:not-a-real-token@example.test/team/state .git"

    fetched = second.join(queried)
    formed = second.join(spaced)

    assert (fetched.status, fetched.out) == (1, "")
    assert fetched.err.startswith(f"coduck: nothing was joined: git could not fetch file://{gone}: "), fetched.err
    assert str(gone) in fetched.err.partition(": git could not fetch ")[2].partition(": ")[2]
    assert (formed.status, formed.out) == (1, "")
    assert TOKEN not in said(fetched, formed)
    assert second.installed() == []


def test_a_second_run_says_what_a_server_serves_only_where_it_made_another_one_current(coduck, isolated, tmp_path):
    """Two machines whose first runs stop at their letter's push with team current. Run again so, the first makes
    nothing current and prints no line of a server; on the other, default is made current again first, so its run
    makes team current and says that a server started before serves default."""
    remote = jf.shared(coduck, isolated, tmp_path)
    rf.declining(remote)
    second, third = jf.machine(coduck, tmp_path), jf.machine(coduck, tmp_path, "third")
    stopped = [second.join(remote), second.join(remote), third.join(remote)]
    third.ok("state", "switch", "default")
    rf.accepting(remote)

    current = second.join(remote)
    switched = third.join(remote)

    assert [result.status for result in stopped] == [1, 1, 1]
    assert sf.outcome(current) == (0, jf.first_line(NAME, remote, "b"), "")
    assert sf.outcome(switched) == (0, jf.joined(NAME, remote, "c"), "")
    assert (second.current(), third.current()) == (f"{NAME}\n", f"{NAME}\n")


def test_a_join_takes_away_what_earlier_joins_of_its_name_left_where_no_process_runs_them(coduck, isolated, tmp_path):
    """Folders beside the place of team as a join builds them: one of a process that ended, one of this test's own
    process, which runs, and one of a join of another name; the join of team takes away the first alone."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    ended = subprocess.Popen(["true"])
    ended.wait()
    beside = second.folder / jf.REPOSITORIES
    left = {
        "ended": beside / f".join.{NAME}.{ended.pid}.a1b2c3",
        "running": beside / f".join.{NAME}.{os.getpid()}.d4e5f6",
        "other": beside / f".join.other.{ended.pid}.g7h8i9",
    }
    for folder in left.values():
        (folder / "state.git").mkdir(parents=True)
        (folder / jf.LETTER).write_text(f"pending {'0f' * 16}\n")

    joined = second.join(remote)

    assert sf.outcome(joined) == (0, jf.joined(NAME, remote, "b"), "")
    assert {key: folder.exists() for key, folder in left.items()} == {"ended": False, "running": True, "other": True}
    assert second.installed() == sorted([NAME, left["running"].name, left["other"].name])


def test_a_join_run_again_on_a_remote_that_holds_another_state_repository_takes_no_letter_there(coduck, isolated, tmp_path):
    """The first run stops at its letter's push; meanwhile the remote's folder is replaced by another state repository,
    whose main starts at another first commit. The second run fetches it and stops before it builds a letter on it."""
    remote = jf.shared(coduck, isolated, tmp_path)
    rf.declining(remote)
    second = jf.machine(coduck, tmp_path)
    stopped = second.join(remote)
    main_here = sf.main(second.store())
    other = jf.remote_of(tmp_path, jf.FILES | {"format": "1\n", "README.md": "Another state repository.\n"}, "other.git")
    shutil.rmtree(remote)
    shutil.copytree(other, remote)
    before = g.commit_of(remote, sf.MAIN)

    again = second.join(remote)

    assert stopped.status == 1, stopped.err
    words = f"coduck: the join of {NAME} stopped before it took its letter: {remote} holds another state repository than the one {NAME} was joined from; {jf.again(NAME, remote)}\n"
    assert sf.outcome(again) == (1, "", words)
    assert (g.commit_of(remote, sf.MAIN), sf.main(second.store())) == (before, main_here)
    assert jf.PENDING.fullmatch(second.letter() or "")


def test_a_join_run_again_on_another_state_repository_takes_in_none_of_its_refs(coduck, isolated, tmp_path):
    """As above, with a comments ref in the other state repository that the one joined lacks: the second run takes
    in nothing of it, no ref and no copy, before it stops."""
    remote = jf.shared(coduck, isolated, tmp_path)
    rf.declining(remote)
    second = jf.machine(coduck, tmp_path)
    second.join(remote)
    other = jf.remote_of(tmp_path, jf.FILES | {"format": "1\n", "README.md": "Another state repository.\n"}, "other.git")
    comments = {"comments.json": json.dumps({"format": 2, "kind": "issue", "name": jf.ISSUE})}
    g.git(other, "update-ref", sf.comments_ref("issues", jf.ISSUE), g.lone_commit(other, "comment on another state", comments))
    shutil.rmtree(remote)
    shutil.copytree(other, remote)
    kept = {ref: sha for ref, sha in g.refs(second.store(), "refs/").items() if not ref.startswith("refs/incoming/")}

    again = second.join(remote)

    assert again.status == 1 and "holds another state repository" in again.err, again.err
    assert {ref: sha for ref, sha in g.refs(second.store(), "refs/").items() if not ref.startswith("refs/incoming/")} == kept


def test_a_join_run_again_on_a_remote_of_a_later_format_takes_no_letter_and_nothing_in(coduck, isolated, tmp_path):
    """The first run is killed once the remote took its letter; then the remote's main moves to format 2, keeping the
    file of that letter. The second run stops in the words of a remote this version cannot read, takes nothing in,
    and leaves the letter pending."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    stopper = second.stopper()
    stopper.arm("after", sub="push")
    second.join(remote, env=stopper.env)
    stopper.disarm()
    later = jf.by_hand_at(remote, {"format": "2\n"})
    main_here = sf.main(second.store())

    again = second.join(remote)

    reads = f"{remote} holds no state repository this version reads: its main is in format 2, and this version reads format 1 alone"
    assert sf.outcome(again) == (1, "", f"coduck: the join of {NAME} stopped before it took its letter: {reads}; {jf.again(NAME, remote)}\n")
    assert jf.held_by(remote, "b") == second.pending_id()
    assert (g.commit_of(remote, sf.MAIN), sf.main(second.store())) == (later, main_here)


def test_a_letter_file_that_holds_no_letter_refuses_every_create_with_what_it_holds(coduck, isolated, tmp_path):
    """The first instance stands for a, so a file that holds a is no letter of an instance, as are words and a pending
    join without its id."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    second.ok("state", "join", NAME, remote)
    letter = second.repository() / jf.LETTER
    held = ["a\n", "bc\n", "pending\n"]

    refused = []
    for text in held:
        letter.write_text(text)
        refused.append(sf.outcome(second.run("product", "new", "-t", "A lake")))

    words = "which is neither a letter from b to z nor pending and an instance id of 32 hex digits"
    assert refused == [(1, "", f"coduck: {letter} holds {text.strip()!r}, {words}\n") for text in held]
    assert [name for name in sf.files_at(second.store()) if name.startswith("products/") and "lake" in name] == []


def test_switch_lists_every_state_repository_and_the_words_of_a_letter_it_cannot_read(coduck, isolated, tmp_path):
    """The letter of team holds no letter: the list names default and team all the same, and of team what its letter
    file is refused with."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    second.ok("state", "join", NAME, remote)
    letter = second.repository() / jf.LETTER
    letter.write_text("zz\n")

    listed = second.run("state", "list")

    lines = listed.out.splitlines()
    assert (listed.status, listed.err, len(lines)) == (0, "", 2), listed.err
    assert lines[0].split()[:1] == ["default"]
    assert lines[1].startswith(f"* {NAME} ") and f" {remote} " in lines[1]
    assert lines[1].endswith(f"{letter} holds 'zz', which is neither a letter from b to z nor pending and an instance id of 32 hex digits")


def test_a_join_goes_on_where_current_names_no_state_repository(coduck, isolated, tmp_path):
    """current names one this machine lacks, so there are no products to check the URL against: the join makes team,
    makes it current, and names no state repository a server serves."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    second.folder.mkdir(parents=True)
    (second.folder / jf.CURRENT).write_text("gone\n")

    joined = second.join(remote)

    assert sf.outcome(joined) == (0, jf.first_line(NAME, remote, "b"), "")
    assert (second.current(), second.letter()) == (f"{NAME}\n", "b\n")


def test_a_letter_whose_push_is_accepted_in_the_last_round_is_taken(coduck, isolated, tmp_path):
    """With one round allowed, the one push of the letter goes through: the join takes it in and takes the letter."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    one_round = "import sys\nfrom coduck import cli, common\ncommon.ATTEMPTS = 1\nsys.exit(cli.main(sys.argv[1:]))\n"
    env = {key: value for key, value in (os.environ | second.env).items() if value is not None}

    ran = subprocess.run([sys.executable, "-c", one_round, "state", "join", NAME, str(remote)], cwd=second.cwd, env=env, capture_output=True, text=True, timeout=120, check=False)

    assert (ran.returncode, ran.stdout, ran.stderr) == (0, jf.joined(NAME, remote, "b"), "")
    assert (second.letter(), jf.held_by(remote, "b")) == ("b\n", jf.held_by(remote, "b"))
    assert sf.main(second.store()) == g.commit_of(remote, sf.MAIN)


def test_a_second_run_with_other_credentials_prints_those_of_neither_url(coduck, isolated, tmp_path, monkeypatch):
    """The first run, from a URL with one token, stops at the remote's refusal of its letter; the second, from the same
    repository with another token, meets a fetch whose words name the URL the folder keeps. No token of either is
    said. The fetch is made to fail in the process itself, so that nothing reaches the network."""
    remote = jf.shared(coduck, isolated, tmp_path)
    rf.declining(remote)
    second = jf.machine(coduck, tmp_path)
    old, new = (f"https://ada:{token}@example.test/team/state.git" for token in ("old-token", "new-token"))
    second.join(old, env=rf.configured({f"url.{remote}.insteadOf": old}))
    monkeypatch.setenv("XDG_STATE_HOME", str(second.state))

    def failing(timeout: float | None = None, stop: object = None) -> None:
        raise git.GitError(f"fatal: unable to access '{old}/': Could not resolve host: example.test")

    monkeypatch.setattr(coducks_remote, "fetch", failing)
    try:
        coducks_remote.join(NAME, new)
    except common.Refused as refusal:
        said = str(refusal)
    else:
        said = "the join went on"

    assert said.startswith(f"the join of {NAME} stopped before it took its letter: fatal: unable to access 'https://example.test/team/state.git/'"), said
    assert ("old-token" in said, "new-token" in said) == (False, False)
