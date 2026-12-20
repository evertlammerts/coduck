"""Rules 17 and 18, the listing version of rule 19 and the API side of rule 20: the projects that name a review, when
things happened, what changed, and what is new since the reviewer last looked."""

import json
import os
import shutil
import time
from datetime import UTC, datetime

import gitfixtures as g
import gitstarts as gs
import statefixtures as sf
from coduck import cli, common
from conftest import AGENT, PRODUCT, REVIEWER, WEBUSER, Result, git_config

TROUBLESHOOTING = (21, 22)
HOUR = 3600
PROJECT = "1-review-list"


def make_project(isolated) -> None:
    """Makes the project review-list in the state repository, for open -i to name a review in."""
    sf.hand_commit(sf.state_path(isolated), {f"projects/{PROJECT}.md": sf.project("Review list", product=PRODUCT)})


def open_early(repo, coduck, note, *options: str) -> str:
    """Opens the review of the fixture's branch after making its one commit an hour old, so that no branch commit is
    at or after a write of the reviewer's unless the test makes one, and answers its name."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    return coduck.opened(coduck(repo.worktree, "review", "new", *options, note(g.DESCRIPTION)))


def moment(text: str) -> datetime:
    return datetime.fromisoformat(text)


def second(when: int) -> datetime:
    return datetime.fromtimestamp(when, UTC)


def acted(store, name: str) -> int:
    """The committer time of the review ref's newest commit."""
    return g.committer_time(store, g.review_ref(name))


def version(store, name: str) -> str:
    return g.commit_of(store, g.review_ref(name))


def news(server, name: str, **seen: str):
    query = "&".join(f"{key}={value}" for key, value in seen.items())
    return server.get(f"/api/reviews/{name}/news" + (f"?{query}" if query else ""))


def test_open_records_the_project(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    make_project(isolated)
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")

    with_project = coduck(repo.worktree, "review", "new", "-i", "review-list", note(g.DESCRIPTION))
    without = coduck(second_branch, "review", "new", note("# Rewrite the notes\n"))

    assert (with_project.status, without.status) == (0, 0), [with_project.err, without.err]
    first_name, second_name = coduck.opened(with_project), coduck.opened(without)
    first = g.read_review(store, first_name)
    assert "project" not in first.review
    assert set(first.files) == {"review.json", "PR.md"}
    assert g.commit_info(store, g.review_ref(first_name)).parents == []
    assert "project" not in g.read_review(store, second_name).review

    shown = coduck.ok(repo.worktree, "review", "show")
    as_json = coduck.ok(repo.worktree, "review", "show", "-j")
    in_the_list = coduck.ok(repo.worktree, "review", "list").out.splitlines()

    assert f"projects: {PROJECT}" in shown.out.splitlines()
    assert json.loads(as_json.out)["projects"] == [PROJECT]
    assert [("review-list" in line) for line in in_the_list if g.TITLE in line] == [True]
    assert [("review-list" in line) for line in in_the_list if "Rewrite the notes" in line] == [False]
    assert [(r["name"], r["projects"]) for r in server.reviews()["reviews"]] == [(first_name, [PROJECT]), (second_name, [])]


def test_a_branch_reviewed_again_at_once_gets_a_review_of_its_own(repo, coduck, server, isolated, note, monkeypatch, capsys):
    store = sf.state_path(isolated)
    monkeypatch.chdir(repo.worktree)
    # Both opens happen in one second by construction: the clock CoDuck reads and git's commit date stand still.
    moment = int(time.time())
    monkeypatch.setattr(common, "now", lambda: common.iso(moment))
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{moment} +0000")

    def opened() -> str:
        assert cli.main(["review", "new", str(note(g.DESCRIPTION))]) == 0
        return coduck.opened(Result(0, capsys.readouterr().out, ""))

    first = opened()
    server.done(first).expect_ok()
    pair = (first, opened())
    openings = [g.history(store, g.review_ref(n))[-1] for n in pair]
    landed = [(g.read_review(store, n).review["opened"], g.committer_time(store, sha)) for n, sha in zip(pair, openings, strict=True)]
    assert landed[0] == landed[1]
    server.act_ok(pair[1], "scratch", "reply", thread="conversation", body="A drafted reply.")

    entries = [server.entry(n) for n in pair]

    assert entries[0]["opening"] != entries[1]["opening"]
    assert [e["drafts"] for e in entries] == [0, 1]
    assert server.review(pair[0])["drafts"] == []


def test_done_records_when_it_finished(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    branches = [g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for name in ("second", "third")]
    names = [coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))]
    for path in branches:
        names.append(coduck.opened(coduck(path, "review", "new", note(f"# Add {path.name}\n"))))
    start = int(time.time())

    server.done(names[0]).expect_ok()
    coduck.ok(branches[0], "review", "done")

    end = time.time()
    records = [g.read_review(store, n).review for n in names]
    assert [start <= moment(r["finished"]).timestamp() <= end for r in records[:2]] == [True, True]
    assert "finished" not in records[2]
    entries = [server.entry(n) for n in names]
    assert [moment(e["finished"]) for e in entries[:2]] == [moment(r["finished"]) for r in records[:2]]
    assert entries[2]["finished"] is None

    # As 0.1.0 and 0.2.0 closed a review: with no time of finishing, which the migration takes from that commit.
    g.as_format_7(store, names[2], repo.root, 3)
    g.as_format_1(repo.root, 3)
    closed_at = int(time.time()) - HOUR
    g.rewrite_review(repo.root, 3, g.read_review(repo.root, 3).review | {"state": "closed"}, when=closed_at)
    coduck.ok(repo.worktree, "state", "migrate")
    finished_before_the_field = server.entry(f"{repo.name}3-add-{branches[1].name}")

    assert moment(finished_before_the_field["finished"]) == second(closed_at)


def test_listing_carries_the_times_and_counts(repo, coduck, server, isolated, note):
    make_project(isolated)
    store = sf.state_path(isolated)
    name = open_early(repo, coduck, note, "-i", "review-list")
    record = g.read_review(store, name).review
    head = g.head(repo.worktree)

    fresh = server.entry(name)

    assert {k: fresh[k] for k in ("projects", "finished", "pendingEdits", "author")} == {
        "projects": [PROJECT],
        "finished": None,
        "pendingEdits": 0,
        "author": AGENT,
    }
    assert moment(fresh["opened"]) == moment(record["opened"])
    assert moment(fresh["activity"]) == second(acted(store, name))

    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(name, "direct", "edit", path="calc.py", commit=head, text=g.CALC_ON_BRANCH.replace("return a + b", "return b + a"))
    edited = server.entry(name)

    assert edited["pendingEdits"] == 2
    assert moment(edited["activity"]) == second(acted(store, name))

    drafted = server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    with_a_draft = server.entry(name)

    assert moment(with_a_draft["activity"]) == max(second(acted(store, name)), moment(drafted["at"]))

    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH + "\nA closing line.\n"}, "Close the guide", when=acted(store, name) + 100)
    committed = server.entry(name)

    assert moment(committed["activity"]) == second(acted(store, name) + 100)

    withdrawn = [e["id"] for e in server.review(name)["edits"] if e["path"] == "calc.py"]
    server.act_ok(name, "direct", "withdraw", edit=withdrawn[0])
    after_the_withdraw = server.entry(name)
    coduck.ok(repo.worktree, "review", "pull")
    after_the_pull = server.entry(name)

    assert (after_the_withdraw["pendingEdits"], after_the_pull["pendingEdits"]) == (1, 0)


def test_listing_version_changes_with_every_input(repo, coduck, start_server, note, isolated, tmp_path):
    # The server takes the command user's name from the state repository's configuration, so that a change of it can
    # be seen.
    server = start_server(git_config({WEBUSER: REVIEWER}))
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    coduck.opened(coduck(other.worktree, "review", "new", note("# Edit the other repo\n")))
    drafted: list[dict] = []
    drafts = f"/api/reviews/{name}/drafts"

    def draft() -> None:
        drafted.append(server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.").json)

    def rewrite_drafts() -> None:
        file = isolated.drafts_dir / f"{g.version_of(store, g.history(store, g.review_ref(name))[-1])}.json"
        file.write_bytes(file.read_bytes())
        os.utime(file, (1_000_000_000, 1_000_000_000))

    steps = {
        "a review ref commit": lambda: coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for review.")),
        "a branch commit": lambda: g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note"),
        "a base commit": lambda: g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file"),
        "a remote tracking branch": lambda: g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main")),
        "a draft added": draft,
        "a draft changed": lambda: server.put(f"{drafts}/{drafted[0]['id']}", {"kind": "reply", "thread": "conversation", "body": "A reworded reply."}).expect_ok(),
        "a drafts file written again with the same bytes": rewrite_drafts,
        "a draft dropped": lambda: server.delete(f"{drafts}/{drafted[0]['id']}").expect_ok(),
        "a screen name change": lambda: g.git(store, "config", "coduck.cliuser", "another-agent"),
        "a clone gone from its path": lambda: shutil.rmtree(tmp_path / "elsewhere"),
    }
    first = server.get("/api/version")
    again = server.get("/api/version")

    assert first.status == 200, first.body
    assert set(first.json) == {"version"}
    assert again.json == first.json

    moved = {}
    before = first.json["version"]
    for what, step in steps.items():
        step()
        after = server.get("/api/version").json["version"]
        moved[what] = after != before
        before = after

    assert moved == dict.fromkeys(steps, True)


def test_a_draft_without_a_time_counts_from_its_file(repo, coduck, server, note, isolated):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.")
    file = isolated.drafts_dir / f"{g.version_of(store, g.history(store, g.review_ref(name))[-1])}.json"
    file.write_text(json.dumps([{k: v for k, v in d.items() if k != "at"} for d in json.loads(file.read_text())]))
    written = acted(store, name) + 50
    os.utime(file, (written, written))
    before = server.get("/api/version").json

    legacy = server.entry(name)

    assert legacy["new"] == ["drafts"]
    assert moment(legacy["newSince"]) == moment(legacy["activity"]) == second(written)

    file.write_bytes(file.read_bytes())
    os.utime(file, (written + 10, written + 10))
    rewritten = server.entry(name)

    assert server.get("/api/version").json != before
    assert moment(rewritten["newSince"]) == moment(rewritten["activity"]) == second(written + 10)


def waiting_threads(coduck, repo) -> list[str]:
    return [t["id"] for t in json.loads(coduck.ok(repo.worktree, "review", "show", "-u", "-j").out)["threads"]]


def test_base_events_do_not_wait_on_anyone(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    g.create_branch(repo.root, "stable", "main")

    server.act_ok(name, "direct", "reply", thread="conversation", body="Please say which status.")

    assert waiting_threads(coduck, repo) == ["conversation"]

    coduck.ok(repo.worktree, "review", "set", "base", "stable")

    assert waiting_threads(coduck, repo) == ["conversation"]

    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    question = g.read_review(sf.state_path(isolated), name).thread_with("Should mean refuse an empty list?")
    server.act_ok(name, "direct", "resolve", thread=question)
    server.act_ok(name, "direct", "reopen", thread=question)

    assert sorted(waiting_threads(coduck, repo)) == sorted(["conversation", question])


def written(repo, isolated) -> dict:
    """Everything a request could write: the files of the repo's git directory with their times, and the files of
    CoDuck's state with their contents and times."""
    git_files = {str(p.relative_to(repo.git_dir)): p.stat().st_mtime_ns for p in repo.git_dir.rglob("*") if p.is_file()}
    state = {str(p.relative_to(isolated.state)): (p.read_bytes(), p.stat().st_mtime_ns) for p in isolated.state.rglob("*") if p.is_file()}
    return {"git": git_files, "state": state}


def test_news_writes_nothing(repo, coduck, start_server, note, isolated):
    # A server whose sync takes no turn, so that it pushes nothing and records no head the branch moved to, rule 354.
    server = start_server(argv=gs.quiet_server())
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    seen = server.entry(name)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for review."))
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    before = written(repo, isolated)

    asked = [
        news(server, name, seenVersion=seen["version"], seenHead=seen["head"]),
        news(server, name),
        server.get(f"/api/reviews/{name}?seenVersion={seen['version']}&seenHead={seen['head']}"),
    ]

    assert [r.status for r in asked] == [200, 200, 200], [r.body for r in asked]
    assert written(repo, isolated) == before


def test_unread_counts_new_commits_and_agent_actions(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    seen = server.entry(name)

    assert (seen["opening"], seen["version"], seen["head"]) == (g.version_of(store, g.history(store, g.review_ref(name))[-1]), g.version_of(store, g.review_ref(name)), g.head(repo.worktree))

    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It exits with 1."))
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    server.act_ok(name, "direct", "reply", thread="conversation", body="What Eva writes is never new to her.")
    coduck.ok(repo.worktree, "review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n"))

    since_seen = news(server, name, seenVersion=seen["version"], seenHead=seen["head"])

    assert since_seen.status == 200, since_seen.body
    assert since_seen.json == {"commits": 2, "actions": 3}

    now = server.entry(name)
    g.replace_last_commit(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\neta\n"}, "Add a sixth note, reworded")
    amended = news(server, name, seenVersion=now["version"], seenHead=now["head"]).json
    g.prune_unreachable(repo.root)
    assert not g.has_object(repo.root, now["head"])
    gone = news(server, name, seenVersion=now["version"], seenHead=now["head"]).json
    unknown = news(server, name, seenVersion=now["version"], seenHead="ab" * 20).json

    assert amended == {"commits": 1, "actions": 0}
    assert gone == {"commits": 3, "actions": 0}
    assert unknown == {"commits": 3, "actions": 0}


def test_never_seen_review_counts_everything_the_agent_did(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    other = coduck.opened(coduck(second_branch, "review", "new", note("# Rewrite the notes\n")))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for review."))
    server.act_ok(name, "direct", "reply", thread="conversation", body="Eva answers.")
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    coduck.ok(repo.worktree, "review", "pull")
    head = g.commit_staged(repo.worktree, "[Eva] Add a fifth note")
    current = version(store, name)

    never = news(server, name)
    not_versions = [news(server, name, seenVersion=v, seenHead=head).json for v in (version(store, other), head, "ab" * 20)]
    no_seen_head = news(server, name, seenVersion=current).json

    assert never.status == 200, never.body
    assert never.json == {"commits": 2, "actions": 4}
    assert not_versions == [{"commits": 0, "actions": 4}] * 3
    assert no_seen_head == {"commits": 2, "actions": 0}

    malformed = [news(server, name, seenVersion="zzz").status, news(server, name, seenHead="main").status]
    missing = [news(server, "9-not-here").status, server.get(f"/api/reviews/{repo.name}/1/news").status]

    assert malformed == [400, 400]
    assert missing == [404, 404]


def test_review_view_marks_new_events_and_commits(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    first = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=first, body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It exits with 1."))
    seen = version(store, name)
    pushed = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    coduck.ok(repo.worktree, "review", "reply", tid, note("And with 2 on a usage error."))
    coduck.ok(repo.worktree, "review", "reply", tid, note("The guide says so now."))
    server.act_ok(name, "direct", "reply", thread=tid, body="Thanks.")
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    question = g.read_review(store, name).thread_with("Should mean refuse an empty list?")
    path = f"/api/reviews/{name}"

    marked = server.get(f"{path}?seenVersion={seen}&seenHead={first}")

    assert marked.status == 200, marked.body
    assert marked.json["opening"] == server.get(f"{path}/version").json["opening"] == g.version_of(store, g.history(store, g.review_ref(name))[-1])
    assert {t["id"]: t["newEvents"] for t in marked.json["threads"]} == {tid: 3, question: 2}
    assert [(c["sha"], c["new"]) for c in marked.json["commits"]] == [(first, False), (pushed, True)]

    never = server.get(path).json
    not_a_version = server.get(f"{path}?seenVersion={first}&seenHead={pushed}").json
    head_gone = server.get(f"{path}?seenVersion={seen}&seenHead={'ab' * 20}").json

    assert {t["id"]: t["newEvents"] for t in never["threads"]} == {tid: 6, question: 2}
    assert [c["new"] for c in never["commits"]] == [True, True]
    assert {t["id"]: t["newEvents"] for t in not_a_version["threads"]} == {tid: 6, question: 2}
    assert [c["new"] for c in not_a_version["commits"]] == [False, False]
    assert [c["new"] for c in head_gone["commits"]] == [True, True]
    assert server.get(f"{path}?seenVersion=zzz").status == 400
