"""Rules 405 to 412, and rules 465 and 466 of the commands: the state repositories of one machine. The state folder is
the machine's, and holds the key of runs, current and the state repositories; the state repository named default is
the state folder itself, so that nothing of before moves, and every other is repositories/NAME/ in it, named at its
join; each holds its own log of actions, lock, drafts, registry, letter and signal. Every command works on the current
one alone, coduck state list lists them and makes another current, and a server serves the one it started on."""

import os

import pytest

import gitfixtures as g
import gitstarts as gs
import joinfixtures as jf
import logfixtures as lf
import remotefixtures as rf
import repositoryfixtures as rp
import statefixtures as sf
from pagefixtures import until

TEAM_URL = "https://example.test/team/state.git"
ADA_URL = "https://example.test/ada/state.git"
DIGITS = "ids of digits"
# Rule 406: names a join takes, of a to z, digits and single hyphens, the longest of 40 characters.
FORTY = "names-of-forty-characters-take-digits-40"
NOT_NAMES = ["default", "Team", "team_b", "team.b", "team" + "-" * 2 + "b", FORTY + "x"]


def no_name(name: str) -> str:
    """Rule 465 of the commands: the refusal of a join for a name that rule 406 does not take."""
    return f"coduck: {name} is no name of a state repository: a to z, digits and single hyphens, at most 40 characters, and not default\n"


# The folders of the state repositories of a machine and switching between them, rules 405 to 407 and 409 to 412.


def test_the_state_folder_of_today_is_the_state_repository_named_default(repo, coduck, start_server, isolated, note, tmp_path):
    home = rp.state_folder(isolated)
    store = sf.state_path(isolated)

    listing = coduck(tmp_path, "state", "list")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = start_server(None, gs.quiet_server())
    state = server.get("/api/state").expect_ok().json
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft kept for later.")
    opening = server.review(name)["opening"]

    assert sf.outcome(listing) == (0, rp.listed([("default", str(sf.seeded_remote(isolated)), DIGITS)], "default"), "")
    assert (state["name"], state["path"]) == ("default", str(store))
    assert g.review_ref(name) in g.refs(store)
    assert [entry["kind"] for entry in lf.entries(home / lf.LOG)] == ["open"]
    assert [path for path in ("write.lock", "clones.json", "changed", f"drafts/{opening}.json") if not (home / path).is_file()] == []
    assert [path for path in (rp.REPOSITORIES, rp.CURRENT) if (home / path).exists()] == []


def test_drafts_log_registry_and_letter_live_with_their_state_repository(repo, coduck, start_server, isolated, note, tmp_path):
    home = rp.state_folder(isolated)
    default = sf.state_path(isolated)
    team = rp.made(isolated, "team", sf.REVIEWED, letter="b")
    folder = team.parent
    # What a write of the state repository team may leave in the state folder: current, the key and the folders of
    # runs, the machine's, and the folder of team.
    machines = (rp.REPOSITORIES, rp.CURRENT, "key", "runs")
    before, refs = rp.kept(home, machines), g.refs(default, "refs/")

    coduck.ok(tmp_path, "state", "switch", "team")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = start_server(None, gs.quiet_server())
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft on the review of the team.")
    opening = server.review(name)["opening"]
    server.stop()
    on_team = coduck(tmp_path, "issue", "new", "-p", sf.REVIEWED_PRODUCT, "-t", "Kept with the team")
    left = (rp.kept(home, machines), g.refs(default, "refs/"))
    team_files, team_refs = rp.own_files(folder), g.refs(team, "refs/")
    coduck.ok(tmp_path, "state", "switch", "default")
    at_home = coduck(tmp_path, "issue", "new", "-p", sf.REVIEWED_PRODUCT, "-t", "Kept at home")

    assert (on_team.status, at_home.status) == (0, 0), on_team.err + at_home.err
    assert sorted(team_files) == ["actions.log", "changed", "clones.json", f"drafts/{opening}.json", "letter", "write.lock"]
    assert lf.records(folder / lf.LOG)[0].kind == "header"
    assert g.review_ref(name) in team_refs
    assert "issues/b1-kept-with-the-team.md" in sf.files_at(team)
    assert left == (before, refs)
    assert "issues/1-kept-at-home.md" in sf.files_at(default)
    assert (rp.own_files(folder), g.refs(team, "refs/")) == (team_files, team_refs)
    assert (home / lf.LOG).is_file()


def test_the_key_of_runs_is_one_for_the_machine(coduck, start_server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    rp.made(isolated, "team", sf.PRODUCTS)
    first = start_server(None, gs.quiet_server())
    key = coduck.ok(tmp_path, "server", "key").out
    first.stop()

    coduck.ok(tmp_path, "state", "switch", "team")
    on_team = coduck(tmp_path, "server", "key")
    second = start_server(None, gs.quiet_server())
    served = second.get("/api/state").expect_ok().json["name"]
    after = coduck(tmp_path, "server", "key")

    assert served == "team"
    assert [(result.status, result.out) for result in (on_team, after)] == [(0, key)] * 2
    assert (rp.state_folder(isolated) / "key").read_text().strip() == key.strip()
    assert not (rp.folder_of(isolated, "team") / "key").exists()


def test_a_state_repository_is_named_at_its_join(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    names = ["team", FORTY, "b2-c4"]
    remotes = {name: rp.remote_state(tmp_path, f"{n}.git", sf.PRODUCTS) for n, name in enumerate(names)}

    joined = [coduck(tmp_path, "state", "join", name, str(url)) for name, url in remotes.items()]
    kept = (rp.current(isolated), sorted(os.listdir(rp.state_folder(isolated) / rp.REPOSITORIES)))
    refused = {name: coduck(tmp_path, "state", "join", name, str(remotes["team"])) for name in NOT_NAMES}
    listing = coduck(tmp_path, "state", "list")

    assert [result.status for result in joined] == [0] * len(names), [result.err for result in joined]
    assert kept == ("b2-c4\n", sorted(names))
    assert {name: sf.outcome(result) for name, result in refused.items()} == {name: (1, "", no_name(name)) for name in NOT_NAMES}
    assert (rp.current(isolated), sorted(os.listdir(rp.state_folder(isolated) / rp.REPOSITORIES))) == kept
    rows = [("default", "no remote", DIGITS)] + [(name, str(remotes[name]), "instance b") for name in sorted(names)]
    assert sf.outcome(listing) == (0, rp.listed(rows, "b2-c4"), "")


def test_a_command_works_on_the_current_state_repository_alone(repo, coduck, isolated, note, tmp_path):
    default = sf.state_path(isolated)
    team = rp.made(isolated, "team", sf.REVIEWED | {"issues/7-only-on-the-team.md": sf.issue("Only on the team")}, url=TEAM_URL)
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_tree = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    refs = g.refs(default, "refs/")

    coduck.ok(tmp_path, "state", "switch", "team")
    listed_on_team = coduck(tmp_path, "review", "list")
    shown_on_team = coduck(tmp_path, "review", "show", "-r", first)
    issues_on_team = coduck(tmp_path, "issue", "list")
    remote_on_team = coduck(tmp_path, "state", "remote", "show")
    second = coduck.opened(coduck(second_tree, "review", "new", note("# Add an unrelated file\n")))
    refs_while_on_team = g.refs(default, "refs/")
    coduck.ok(tmp_path, "state", "switch", "default")
    listed_at_home = coduck(tmp_path, "review", "list")
    issues_at_home = coduck(tmp_path, "issue", "list")
    remote_at_home = coduck(tmp_path, "state", "remote", "show")

    assert sf.outcome(listed_on_team) == (0, "", "")
    assert (shown_on_team.status, shown_on_team.out, first in shown_on_team.err) == (1, "", True)
    assert ("7-only-on-the-team" in issues_on_team.out, "7-only-on-the-team" in issues_at_home.out) == (True, False)
    assert [sf.outcome(result) for result in (remote_on_team, remote_at_home)] == [(0, f"remote: {TEAM_URL}\n", ""), (0, f"remote: {sf.seeded_remote(isolated)}\n", "")]
    assert (g.review_ref(second) in g.refs(team), refs_while_on_team) == (True, refs)
    assert (first in listed_at_home.out, second in listed_at_home.out) == (True, False)


def test_switch_without_a_name_lists_them_and_marks_the_current_one(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    rp.made(isolated, "team", sf.PRODUCTS)
    rp.made(isolated, "alpha", sf.PRODUCTS)
    # A folder whose name rule 406 does not take, as a join builds its folder in before it renames it, is none.
    (rp.state_folder(isolated) / rp.REPOSITORIES / ".joining-beta").mkdir()

    at_first = coduck(tmp_path, "state", "list")
    coduck.ok(tmp_path, "state", "switch", "team")
    after = coduck(tmp_path, "state", "list")

    rows = [("default", "no remote", DIGITS), ("alpha", "no remote", DIGITS), ("team", "no remote", DIGITS)]
    assert sf.outcome(at_first) == (0, rp.listed(rows, "default"), "")
    assert sf.outcome(after) == (0, rp.listed(rows, "team"), "")


def test_switch_lists_them_with_the_current_one_marked_its_remote_and_its_letter(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    g.git(sf.state_path(isolated), "config", "remote.origin.url", ADA_URL)
    rp.made(isolated, "team", sf.PRODUCTS, url=TEAM_URL, letter="b")
    rp.made(isolated, "solo", sf.PRODUCTS)
    # A join whose remote refuses the push of its letter stops with its letter pending, rule 401.
    later = rf.declining(rp.remote_state(tmp_path, "later.git", sf.PRODUCTS))
    stopped = coduck(tmp_path, "state", "join", "later", str(later))

    listing = coduck(tmp_path, "state", "list")

    assert stopped.status == 1, stopped.out
    rows = [("default", ADA_URL, DIGITS), ("later", str(later), f"letter pending: run coduck state join later {later} again"), ("solo", "no remote", DIGITS), ("team", TEAM_URL, "instance b")]
    assert sf.outcome(listing) == (0, rp.listed(rows, "later"), "")


def test_switch_makes_another_state_repository_current_and_back(repo, coduck, isolated, note, tmp_path):
    home = rp.state_folder(isolated)
    default = sf.state_path(isolated)
    team = rp.made(isolated, "team", sf.REVIEWED)

    entries = set(os.listdir(home))

    to_team = coduck(tmp_path, "state", "switch", "team")
    on_team, made = rp.current(isolated), set(os.listdir(home)) - entries
    listing = coduck(tmp_path, "state", "list")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    entries = set(os.listdir(home))
    back = coduck(tmp_path, "state", "switch", "default")
    at_home, left = rp.current(isolated), set(os.listdir(home))
    listed = coduck(tmp_path, "review", "list")

    assert sf.outcome(to_team) == (0, rp.switched("team", "default"), "")
    # A switch leaves current alone beside what was there, no file it wrote first and renamed.
    assert (on_team, made, left) == ("team\n", {rp.CURRENT}, entries)
    assert listing.out == rp.listed([("default", str(sf.seeded_remote(isolated)), DIGITS), ("team", "no remote", DIGITS)], "team")
    assert (g.review_ref(name) in g.refs(team), g.review_ref(name) in g.refs(default)) == (True, False)
    assert sf.outcome(back) == (0, rp.switched("default", "team"), "")
    assert at_home == "default\n"
    assert sf.outcome(listed) == (0, "", "")


def test_switch_to_the_current_one_writes_nothing(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    rp.made(isolated, "team", sf.PRODUCTS)
    home = rp.state_folder(isolated)
    before = rp.kept(home)

    at_home = coduck(tmp_path, "state", "switch", "default")
    untouched = (rp.kept(home), rp.current(isolated))
    coduck.ok(tmp_path, "state", "switch", "team")
    on_team = rp.kept(home)
    again = coduck(tmp_path, "state", "switch", "team")

    assert sf.outcome(at_home) == (0, "the current state repository is default already\n", "")
    assert untouched == (before, None)
    assert sf.outcome(again) == (0, "the current state repository is team already\n", "")
    assert rp.kept(home) == on_team


def test_switch_to_an_unknown_name_is_refused(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    rp.made(isolated, "team", sf.PRODUCTS)
    (rp.state_folder(isolated) / rp.REPOSITORIES / ".joining-beta").mkdir()
    home = rp.state_folder(isolated)
    unknown = ["elsewhere", "Team", ".joining-beta", "repositories"]
    before = rp.kept(home)

    refused = {name: coduck(tmp_path, "state", "switch", name) for name in unknown}
    two = coduck(tmp_path, "state", "switch", "team", "default")

    assert {name: sf.outcome(result) for name, result in refused.items()} == {name: (1, "", rp.unknown(name)) for name in unknown}
    assert (two.status, two.out) == (2, "")
    assert (rp.kept(home), rp.current(isolated)) == (before, None)


def test_a_server_keeps_its_state_repository_through_a_switch(repo, coduck, start_server, isolated, note, tmp_path):
    default = sf.state_path(isolated)
    bare = lf.remote_set(coduck, tmp_path, tmp_path)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    ref = g.review_ref(name)
    team_remote = g.init_bare(tmp_path / "remotes" / "team.git")
    team = rp.made(isolated, "team", sf.REVIEWED, url=team_remote)
    second_tree = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    server = start_server(None, rf.quick(soon=1))
    until(lambda: rf.refs_of(bare).get(ref) == g.commit_of(default, ref), timeout=30, what="the push of the review")

    switched = coduck(tmp_path, "state", "switch", "team")
    state = server.get("/api/state").expect_ok().json
    replied = server.act(name, "direct", "reply", thread="conversation", body="Read after the switch.")
    until(lambda: rf.refs_of(bare).get(ref) == g.commit_of(default, ref), timeout=30, what="the push of the reply")
    second = coduck.opened(coduck(second_tree, "review", "new", note("# Add an unrelated file\n")))
    listed = [entry["name"] for entry in server.reviews()["reviews"]]
    pushed_to_team = rf.refs_of(team_remote)
    server.restart()
    restarted = server.get("/api/state").expect_ok().json
    listed_after = [entry["name"] for entry in server.reviews()["reviews"]]

    assert sf.outcome(switched) == (0, rp.switched("team", "default"), "")
    assert (state["name"], state["path"]) == ("default", str(default))
    assert replied.status == 200, replied.body
    assert g.read_review(default, name).messages("conversation")[-1] == "Read after the switch."
    assert (ref in g.refs(team), g.review_ref(second) in g.refs(team), g.review_ref(second) in g.refs(default)) == (False, True, False)
    assert (listed, pushed_to_team) == ([name], {})
    assert (restarted["name"], restarted["path"]) == ("team", str(team))
    assert listed_after == [second]


def test_a_state_folder_of_1_4_0_reads_as_the_state_repository_default(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    home = rp.state_folder(isolated)
    store = sf.state_path(isolated)
    # The files 1.4.0 kept beside its state repository, of which the locks and the list of repos are no longer used.
    old = {"reviews.lock": b"", "pins.lock": b"", "drafts.lock": b"", "repos": b"", "pins.json": b'{"format": 1, "projects": []}\n', f"drafts/{'c' * 40}.json": b"[]"}
    for path, data in old.items():
        (home / path).parent.mkdir(parents=True, exist_ok=True)
        (home / path).write_bytes(data)

    listing = coduck(tmp_path, "state", "list")
    made = coduck(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Made after the upgrade")

    assert sf.outcome(listing) == (0, rp.listed([("default", "no remote", DIGITS)], "default"), "")
    assert made.status == 0, made.err
    assert "issues/1-made-after-the-upgrade.md" in sf.files_at(store)
    assert (lf.records(home / lf.LOG)[0].kind, (home / "write.lock").is_file()) == ("header", True)
    assert {path: (home / path).read_bytes() for path in old} == old
    assert [path for path in (rp.REPOSITORIES, rp.CURRENT) if (home / path).exists()] == []


def test_the_backup_of_a_state_repository_by_its_name_holds_that_one_alone(repo, coduck, start_server, isolated, note, tmp_path):
    """Rule 412: coduck state backup DIR NAME backs up the state repository NAME, whichever is current: the bundle of
    its main, its refs under refs/coduck/ and its copies under refs/fetched/, its own log, drafts, registry and letter,
    and its remote's URL; without NAME it backs up the current one."""
    default = sf.state_path(isolated)
    team_remote = g.init_bare(tmp_path / "remotes" / "team.git")
    team = rp.made(isolated, "team", sf.REVIEWED, letter="b")
    folder = team.parent
    coduck.ok(tmp_path, "state", "switch", "team")
    coduck.ok(tmp_path, "state", "remote", "set", str(team_remote))
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = start_server(None, gs.quiet_server())
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft kept for later.")
    server.stop()
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Pending until a push."))
    coduck.ok(tmp_path, "state", "switch", "default")
    coduck.ok(tmp_path, "issue", "new", "-p", sf.REVIEWED_PRODUCT, "-t", "Kept at home")
    named, current = tmp_path / "named", tmp_path / "current"

    by_name = coduck(tmp_path, "state", "backup", str(named), "team")
    by_default = coduck(tmp_path, "state", "backup", str(current))

    assert [(ran.status, ran.err) for ran in (by_name, by_default)] == [(0, "")] * 2
    heads = rp.bundled(tmp_path, named / "state.bundle")
    assert heads == {ref: sha for ref, sha in g.refs(team, "refs/").items() if ref.startswith((sf.MAIN, "refs/coduck/", lf.FETCHED))}
    assert (g.review_ref(name) in heads, lf.copy_of(sf.MAIN) in heads) == (True, True)
    assert rp.own_files(named) == {path: data for path, data in rp.own_files(folder).items() if path in ("actions.log", "clones.json", "letter") or path.startswith("drafts/")}
    assert [path for path in rp.own_files(named) if path.startswith("drafts/")] != []
    assert (named / "remote").read_text() == f"{team_remote}\n"
    at_home = rp.bundled(tmp_path, current / "state.bundle")
    assert (at_home[sf.MAIN], g.review_ref(name) in at_home) == (g.commit_of(default, sf.MAIN), False)
    assert (current / lf.LOG).read_bytes() == (rp.state_folder(isolated) / lf.LOG).read_bytes()
    assert not (current / "letter").exists()


# Joining a state repository, rule 408, in the words of coduck join, rule 465 of the commands. The first instance is
# the test's own state folder, whose remote coduck remote set; the one that joins has a state folder of its own.

JOIN_NAME = jf.NAME
DECLINED = "pre-receive hook declined"
NO_REPOSITORY = "does not appear to be a git repository"
CODE = "3-coducks-own-code"
CODE_ORIGIN = "https://example.test/ada/coduck"
# Remotes that hold no state repository this version reads: no main, a main of code, a main of a later format.
NO_STATE = {
    "an empty remote": None,
    "a repository of code": {"README.md": "# A tool\n", "tool.py": "print('a tool')\n"},
    "a state of a later format": jf.FILES | {"format": "2\n"},
}


def joined_already(url) -> str:
    return f"coduck: {JOIN_NAME} is joined already from {url}, as instance b; coduck state switch {JOIN_NAME} makes it current\n"


def test_join_fetches_everything_takes_a_letter_and_makes_it_current(repo, coduck, isolated, note, tmp_path):
    sf.seed(isolated, jf.FILES, remote=False)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(tmp_path, "issue", "comment", jf.ISSUE, note("Goes with the state."))
    remote = lf.remote_set(coduck, tmp_path, tmp_path, "shared.git")
    before = rf.refs_of(remote)
    second = jf.machine(coduck, tmp_path)

    joined = second.join(remote)

    store, after = second.store(), rf.refs_of(remote)
    letter_commit = g.commit_info(remote, sf.MAIN)
    held = jf.HELD.fullmatch(sf.file_at(remote, "instances/b"))
    config = rf.config_of(store)
    assert sf.outcome(joined) == (0, jf.joined(JOIN_NAME, remote, "b"), "")
    assert (g.review_ref(name) in before, any(ref.startswith(sf.COMMENTS) for ref in before)) == (True, True)
    assert {ref: sha for ref, sha in after.items() if ref != sf.MAIN} == {ref: sha for ref, sha in before.items() if ref != sf.MAIN}
    assert (letter_commit.parents, letter_commit.message.split("\n", 1)[0], letter_commit.author_name) == ([before[sf.MAIN]], "make instance b", "coduck")
    assert [line for line in g.trailers(remote, sf.MAIN) if line.startswith("Role:")] == []
    assert sf.changes(remote, letter_commit.sha) == {"instances/b": "A"}
    assert held is not None and rf.TIME.fullmatch(held[2])
    assert g.is_bare(store)
    assert g.refs(store) == after
    assert {ref.removeprefix(lf.FETCHED): sha for ref, sha in g.refs(store, lf.FETCHED).items()} == {ref.removeprefix("refs/"): sha for ref, sha in after.items()}
    assert {key: value for key, value in config.items() if key.startswith("remote.")} == {"remote.origin.url": str(remote)}
    assert config.items() >= {key.lower(): value for key, value in sf.coduck_module("state").SETTINGS.items()}.items()
    assert (second.letter(), second.current(), second.named()) == ("b\n", f"{JOIN_NAME}\n", [JOIN_NAME])
    assert name in second.ok("review", "list").out
    assert "Goes with the state." in second.ok("issue", "comments", jf.ISSUE).out
    assert sf.main(sf.state_path(isolated)) == before[sf.MAIN]


@pytest.mark.parametrize("stop", ["before the fetch", "before the push"])
def test_a_join_stopped_before_its_letter_is_finished_by_a_second_run(stop, coduck, isolated, tmp_path):
    """A kill of the join before git fetches into the folder it builds, with nothing renamed into place and nothing
    current yet; or before it pushes its letter, with the folder made, renamed and current and the letter pending but
    not pushed. The second run removes the temporary folder a dead run left, goes on and takes the letter, under the
    instance id the first gave the folder where it was renamed into place, and says a server started before serves
    default only where it made the folder current itself."""
    remote = jf.shared(coduck, isolated, tmp_path)
    before = g.commit_of(remote, sf.MAIN)
    second = jf.machine(coduck, tmp_path)
    stopper = second.stopper()
    stopper.arm("before", sub={"before the fetch": "fetch", "before the push": "push"}[stop])

    stopped = second.join(remote, env=stopper.env)
    killed_at = stopper.stopped()
    at_the_stop = (second.named(), second.current(), rf.refs_of(remote))
    left = [entry for entry in second.installed() if entry != JOIN_NAME]
    instance = second.pending_id() if stop == "before the push" else None
    main_at_the_stop = sf.main(second.store())
    finished = second.join(remote)

    assert stopped.status < 0 and killed_at is not None and killed_at.trigger == "before"
    if stop == "before the fetch":
        assert at_the_stop == ([], None, {sf.MAIN: before})
        assert len(left) == 1 and left[0].startswith(f".join.{JOIN_NAME}.")
        assert sf.outcome(finished) == (0, jf.joined(JOIN_NAME, remote, "b"), "")
    else:
        assert at_the_stop == ([JOIN_NAME], f"{JOIN_NAME}\n", {sf.MAIN: before})
        assert main_at_the_stop == before
        assert sf.outcome(finished) == (0, jf.first_line(JOIN_NAME, remote, "b"), "")
        assert jf.held_by(remote, "b") == instance
    assert jf.since(remote, before) == ["make instance b"]
    assert (second.letter(), second.current(), second.installed()) == ("b\n", f"{JOIN_NAME}\n", [JOIN_NAME])
    assert sf.main(second.store()) == g.commit_of(remote, sf.MAIN)


@pytest.mark.parametrize("kind", list(NO_STATE))
def test_a_join_of_a_remote_with_no_state_is_refused(kind, coduck, isolated, tmp_path):
    remote = jf.remote_of(tmp_path, NO_STATE[kind], "nothing.git")
    before = rf.refs_of(remote)
    second = jf.machine(coduck, tmp_path)

    refused = second.join(remote)

    assert (refused.status, refused.out) == (1, "")
    assert refused.err.startswith(f"coduck: nothing was joined: {remote} holds no state repository this version reads: ")
    assert (second.kept(), second.installed(), rf.refs_of(remote)) == ({}, [], before)


def test_two_joins_of_one_name_at_once_install_one_folder(coduck, isolated, tmp_path):
    """Both joins are held as they fetch into the folders they build, so both looked for a folder of the name before
    either renamed its own into place; the rename installs one, which takes the letter, and refuses the other before
    it asks for one, which leaves nothing of its own."""
    remote = jf.shared(coduck, isolated, tmp_path)
    before = g.commit_of(remote, sf.MAIN)
    second = jf.machine(coduck, tmp_path)
    stopper = second.stopper()
    stopper.arm("hold", sub="fetch")

    running = [second.spawn_join(remote, env=stopper.env) for _ in range(2)]
    until(lambda: len(stopper.holding("fetch")) == 2, timeout=30, what="the fetch of both joins")
    stopper.release()
    ended = sorted((coduck.finish(proc, timeout=60) for proc in running), key=lambda result: result.status)
    stopper.disarm()

    other = f"coduck: nothing was joined: another join made {JOIN_NAME} meanwhile; {jf.again(JOIN_NAME, remote)}\n"
    assert [sf.outcome(result) for result in ended] == [(0, jf.joined(JOIN_NAME, remote, "b"), ""), (1, "", other)]
    assert second.installed() == [JOIN_NAME]
    assert jf.since(remote, before) == ["make instance b"]
    assert (second.letter(), second.current()) == ("b\n", f"{JOIN_NAME}\n")


def test_join_prints_its_letter_and_the_line_of_a_running_server(coduck, isolated, start_server, tmp_path):
    """The machine that joins has a state repository default of its own, which a server serves: the join says the
    server serves default until it is started again, and so it does; a run again once the letter is taken says so and
    writes nothing; a join of another name then names team, which was current before it."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    sf.seed(second, {"products/1-a-tool.md": sf.product("A tool"), "issues/7-kept-here.md": sf.issue("Kept here", product="1-a-tool")}, remote=False)
    server = start_server(second.env)

    joined = second.join(remote)
    kept = second.kept(joined=True)
    again = second.join(remote)
    state = server.get("/api/state").expect_ok().json
    answers = [server.get("/api/issues/7-kept-here").status, server.get(f"/api/issues/{jf.ISSUE}").status]

    assert sf.outcome(joined) == (0, jf.joined(JOIN_NAME, remote, "b", "default"), "")
    assert sf.outcome(again) == (1, "", joined_already(remote))
    assert second.kept(joined=True) == kept
    assert (state["name"], state["path"]) == ("default", str(second.store("default")))
    assert answers == [200, 404]
    assert jf.ISSUE in second.ok("issue", "list").out
    pond = jf.remote_of(tmp_path, jf.FILES | {"format": "1\n"}, "pond.git")
    assert sf.outcome(second.join(pond, name="pond")) == (0, jf.joined("pond", pond, "b", JOIN_NAME), "")


@pytest.mark.parametrize("case", ["names of another form", "a state repository of the name from another remote", "the origin of a product", "a remote git cannot fetch"])
def test_each_refusal_of_join_before_its_folder_says_why_and_leaves_nothing(case, coduck, isolated, tmp_path):
    remote = jf.shared(coduck, isolated, tmp_path, jf.FILES | {f"products/{CODE}.md": sf.product("CoDuck's own code", origin=CODE_ORIGIN)})
    first = jf.here(coduck, isolated, tmp_path)
    other = jf.remote_of(tmp_path, jf.FILES | {"format": "1\n"}, "other.git")
    if case == "a state repository of the name from another remote":
        first.ok("state", "join", JOIN_NAME, other)
    kept, named, refs, other_refs = first.kept(), first.installed(), rf.refs_of(remote), rf.refs_of(other)
    gone = tmp_path / "remotes" / "gone.git"
    malformed = ["default", "Team", "team_b", "team" + "-" * 2 + "b", "a" * 41]

    if case == "names of another form":
        refused = {name: first.join(remote, name=name) for name in malformed}
        words = {name: (1, "", f"coduck: {name} is no name of a state repository: a to z, digits and single hyphens, at most 40 characters, and not default\n") for name in malformed}
        assert {name: sf.outcome(result) for name, result in refused.items()} == words
    elif case == "a state repository of the name from another remote":
        assert sf.outcome(first.join(remote)) == (1, "", f"coduck: there is a state repository {JOIN_NAME} on this machine already, from {other}\n")
    elif case == "the origin of a product":
        url = f"{CODE_ORIGIN}.git"
        assert sf.outcome(first.join(url)) == (1, "", f"coduck: {url} is the origin of product {CODE}, which holds code, and no state repository\n")
    else:
        refused = first.join(gone)
        assert (refused.status, refused.out) == (1, "")
        assert refused.err.startswith(f"coduck: nothing was joined: git could not fetch {gone}: ")
        assert NO_REPOSITORY in refused.err
    assert (first.kept(), first.installed(), rf.refs_of(remote), rf.refs_of(other)) == (kept, named, refs, other_refs)


@pytest.mark.parametrize("why", ["the remote declines the push", "every letter is taken"])
def test_a_join_stopped_before_its_letter_says_to_run_it_again_and_the_second_run_finishes_it(why, coduck, isolated, tmp_path):
    """The folder is made and current when the letter cannot be taken: the remote declines the push of the letter, or
    main holds instances/LETTER for every letter from b to z. Once the remote takes pushes again, or a person took the
    file of m away there, the second run takes the letter."""
    every = why == "every letter is taken"
    taken = {f"instances/{letter}": jf.instance_file(f"{n:032x}") for n, letter in enumerate(jf.LETTERS, start=1)} if every else {}
    remote = jf.shared(coduck, isolated, tmp_path, jf.FILES | taken)
    if not every:
        rf.declining(remote)
    before = g.commit_of(remote, sf.MAIN)
    second = jf.machine(coduck, tmp_path)

    stopped = second.join(remote)
    at_the_stop = (second.named(), second.current(), sf.main(second.store()), rf.refs_of(remote))
    instance = second.pending_id()
    if every:
        jf.by_hand_at(remote, {"instances/m": None})
    else:
        rf.accepting(remote)
    moved = g.commit_of(remote, sf.MAIN)
    finished = second.join(remote)

    prefix, suffix = f"coduck: the join of {JOIN_NAME} stopped before it took its letter: ", f"; {jf.again(JOIN_NAME, remote)}\n"
    assert (stopped.status, stopped.out) == (1, "")
    assert stopped.err.startswith(prefix) and stopped.err.endswith(suffix), stopped.err
    said = stopped.err.removeprefix(prefix).removesuffix(suffix)
    if every:
        assert said == f"every letter from b to z is taken at {remote}"
    else:
        assert DECLINED in said
    assert at_the_stop == ([JOIN_NAME], f"{JOIN_NAME}\n", before, {sf.MAIN: before})
    letter = "m" if every else "b"
    assert sf.outcome(finished) == (0, jf.first_line(JOIN_NAME, remote, letter), "")
    assert jf.since(remote, moved) == [f"make instance {letter}"]
    assert jf.held_by(remote, letter) == instance
    assert second.letter() == f"{letter}\n"


def test_no_line_a_join_prints_names_the_credentials_of_its_url(coduck, isolated, tmp_path):
    """Rule 465: a URL with a token before its host, which git's configuration of the test rewrites to the remote, is
    named without it in what a join prints and in each of its refusals: a stop before the letter, a create while the
    letter is pending, the join that finishes, a run again, another URL for the same name and a URL git cannot
    fetch."""
    token = "not-a-real-token-7e3f"
    url, shown = f"https://{token}@example.test/team/state.git", "https://example.test/team/state.git"
    remote = jf.shared(coduck, isolated, tmp_path)
    rewritten = rf.configured({f"url.{remote}.insteadOf": url})
    second = jf.machine(coduck, tmp_path)
    rf.declining(remote)

    said = {"stopped": second.join(url, env=rewritten), "pending": second.run("issue", "new", "-p", "1", "-t", "Count the rows", env=rewritten)}
    rf.accepting(remote)
    said |= {"finished": second.join(url, env=rewritten), "again": second.join(url, env=rewritten)}
    said |= {"another": second.join(f"https://{token}@example.test/team/other.git"), "unfetched": second.join(url, name="pond")}

    assert {case: token in result.out + result.err for case, result in said.items()} == dict.fromkeys(said, False)
    assert {case: result.status for case, result in said.items()} == {"stopped": 1, "pending": 1, "finished": 0, "again": 1, "another": 1, "unfetched": 1}
    assert said["stopped"].err.endswith(f"; run coduck state join {JOIN_NAME} {shown} again to finish it\n")
    assert sf.outcome(said["pending"]) == (1, "", f"coduck: this instance has not taken its letter yet; run coduck state join {JOIN_NAME} {shown} again\n")
    assert sf.outcome(said["finished"]) == (0, jf.first_line(JOIN_NAME, shown, "b"), "")
    assert sf.outcome(said["again"]) == (1, "", joined_already(shown))
    assert sf.outcome(said["another"]) == (1, "", f"coduck: there is a state repository {JOIN_NAME} on this machine already, from {shown}\n")
    assert said["unfetched"].err.startswith(f"coduck: nothing was joined: git could not fetch {shown}: ")
