"""Rule 4: scratch mode holds back everything and direct mode nothing; and the defaults decided without asking."""

import re
import threading
from pathlib import Path

import gitfixtures as g
from conftest import AGENT, CLIUSER, NAMES, REVIEWER, WEBUSER, Server, git_config

TROUBLESHOOTING = (21, 22)
SUGGESTION = "Guard the empty list:\n\n```suggestion\n    return sum(values) / max(len(values), 1)\n```"


def registered(repos_file: Path) -> list[Path]:
    return [Path(line).resolve() for line in repos_file.read_text().splitlines() if line.strip()]


def test_drafts_are_not_in_git(repo, redline, server, note, isolated):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    to_reply = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    to_reopen = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?")
    server.act_ok(repo.name, 1, "direct", "resolve", thread=to_reopen)
    refs_before = g.refs(repo.root)
    review_before = server.review(repo.name, 1)
    actions = [
        {"kind": "thread", "anchor": Server.anchor("calc.py", "new", (13, 13), head), "body": SUGGESTION},
        {"kind": "reply", "thread": to_reply, "body": "Draft reply."},
        {"kind": "reply", "thread": "conversation", "body": "Draft conversation message."},
        {"kind": "resolve", "thread": to_reply},
        {"kind": "reopen", "thread": to_reopen},
        {"kind": "edit", "path": "notes.txt", "commit": head, "text": g.NOTES_ON_BRANCH + "epsilon\n"},
        {"kind": "describe", "text": g.DESCRIPTION + "\nA drafted paragraph.\n"},
    ]

    responses = [server.act(repo.name, 1, "scratch", **action) for action in actions]

    assert [r.status for r in responses if not r.ok] == []
    assert [r.json["kind"] for r in responses] == [a["kind"] for a in actions]
    assert g.refs(repo.root) == refs_before
    review = server.review(repo.name, 1)
    assert sorted(d["id"] for d in review["drafts"]) == sorted(r.json["id"] for r in responses)
    assert review["threads"] == review_before["threads"]
    assert review["edits"] == []
    assert review["description"] == g.DESCRIPTION
    assert [r["drafts"] for r in server.reviews()["reviews"]] == [len(actions)]
    assert any(path.is_file() for path in isolated.drafts_dir.iterdir())
    shown = redline(repo.worktree, "show")
    assert shown.status == 0, shown.err
    for drafted in ("max(len(values), 1)", "Draft reply.", "Draft conversation message.", "A drafted paragraph.", "epsilon"):
        assert drafted not in shown.out


def test_scratch_resolve_and_edit_wait_for_post_all(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    ref_before = g.rev_parse(repo.root, "refs/redline/1")
    edited = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")

    resolve = server.act(repo.name, 1, "scratch", "resolve", thread=tid)
    edit = server.act(repo.name, 1, "scratch", "edit", path="doc.md", commit=head, text=edited)

    assert resolve.ok and edit.ok
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert server.thread(repo.name, 1, tid)["state"] == "open"
    assert server.review(repo.name, 1)["edits"] == []

    posted = server.post_all(repo.name, 1, "comment")

    assert posted.ok, posted.body
    assert g.commit_info(repo.root, "refs/redline/1").parents == [ref_before]
    assert server.thread(repo.name, 1, tid)["state"] == "resolved"
    edits = server.review(repo.name, 1)["edits"]
    assert [(e["path"], e["state"], e["author"]) for e in edits] == [("doc.md", "pending", REVIEWER)]
    assert g.apply_patch(repo.root, head, edits[0]["patch"], "doc.md") == edited


def test_post_all_writes_drafts_summary_and_verdict_in_one_commit(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    to_reply = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    to_resolve = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?")
    edited = g.CALC_ON_BRANCH.replace("return a + b", "return sum((a, b))")
    described = g.DESCRIPTION + "\nThe description as Evert wrote it.\n"
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=Server.anchor("calc.py", "new", (13, 13), head), body=SUGGESTION)
    server.act_ok(repo.name, 1, "scratch", "reply", thread=to_reply, body="Status 1 would do.")
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Nearly there.")
    server.act_ok(repo.name, 1, "scratch", "resolve", thread=to_resolve)
    server.act_ok(repo.name, 1, "scratch", "edit", path="calc.py", commit=head, text=edited)
    server.act_ok(repo.name, 1, "scratch", "describe", text=described)
    before = g.read_review(repo.root, 1)

    posted = server.post_all(repo.name, 1, "approve", summary="Approved once the two threads are in.")

    assert posted.ok, posted.body
    assert g.commit_info(repo.root, "refs/redline/1").parents == [before.commit]
    after = g.read_review(repo.root, 1)
    new_threads = set(after.threads) - set(before.threads) - {"conversation"}
    assert len(new_threads) == 1
    (new_thread,) = new_threads
    assert [(e["type"], e["author"]) for e in after.threads[new_thread]] == [("open", REVIEWER), ("message", REVIEWER)]
    assert after.messages(new_thread) == [SUGGESTION]
    assert after.threads[to_reply][-1]["type"] == "message"
    assert after.threads[to_reply][-1]["body"] == "Status 1 would do."
    assert after.threads[to_resolve][-1]["type"] == "resolve"
    conversation = after.threads["conversation"]
    assert "Nearly there." in after.messages("conversation")
    verdicts = [e for e in conversation if e["type"] == "verdict"]
    assert [(e["verdict"], e["summary"], e["author"]) for e in verdicts] == [
        ("approve", "Approved once the two threads are in.", REVIEWER)
    ]
    assert [(e["path"], e["state"], e["commit"]) for e in after.edits.values()] == [("calc.py", "pending", head)]
    (patch,) = after.patches.values()
    assert g.apply_patch(repo.root, head, patch, "calc.py") == edited
    assert after.description == described
    assert server.drafts(repo.name, 1) == []


def test_post_all_empties_the_drafts(repo, redline, server, note, isolated):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="First drafted words.")
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, head), body="Second drafted words.")

    posted = server.post_all(repo.name, 1, "comment")

    assert posted.ok, posted.body
    assert server.drafts(repo.name, 1) == []
    assert [r["drafts"] for r in server.reviews()["reviews"]] == [0]
    for path in isolated.drafts_dir.rglob("*"):
        if path.is_file():
            assert "drafted words" not in path.read_text()
    review = g.read_review(repo.root, 1)
    assert "First drafted words." in review.messages("conversation")
    review.thread_with("Second drafted words.")


def test_wait_wakes_once_for_post_all(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="First drafted words.")
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, head), body="Second drafted words.")
    before = redline.version(repo.worktree)
    waiting = redline.spawn(repo.worktree, "wait", "-s", before, "-t", "30")

    posted = server.post_all(repo.name, 1, "comment", summary="Third, the summary.")
    woke = redline.finish(waiting, timeout=20)

    assert posted.ok, posted.body
    assert woke.status == 0, woke.err
    for text in ("First drafted words.", "Second drafted words.", "Third, the summary."):
        assert text in woke.out
    assert g.commit_info(repo.root, "refs/redline/1").parents == [before]


def test_direct_mode_writes_each_action_at_once(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    edited = g.NOTES_ON_BRANCH + "epsilon\n"
    described = g.DESCRIPTION + "\nThe description as Evert wrote it.\n"

    def one_commit(kind: str, **fields) -> g.ReviewTree:
        before = g.rev_parse(repo.root, "refs/redline/1")
        resp = server.act(repo.name, 1, "direct", kind, **fields)
        assert resp.ok, (kind, resp.body)
        assert g.commit_info(repo.root, "refs/redline/1").parents == [before], kind
        return g.read_review(repo.root, 1)

    after_thread = one_commit("thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, head), body="A direct thread.")
    tid = after_thread.thread_with("A direct thread.")
    after_reply = one_commit("reply", thread=tid, body="A direct reply.")
    after_conversation = one_commit("reply", thread="conversation", body="A direct conversation message.")
    after_resolve = one_commit("resolve", thread=tid)
    after_reopen = one_commit("reopen", thread=tid)
    after_edit = one_commit("edit", path="notes.txt", commit=head, text=edited)
    after_describe = one_commit("describe", text=described)

    assert after_reply.messages(tid) == ["A direct thread.", "A direct reply."]
    assert after_conversation.messages("conversation") == ["A direct conversation message."]
    assert after_resolve.threads[tid][-1]["type"] == "resolve"
    assert after_reopen.threads[tid][-1]["type"] == "reopen"
    assert [(e["path"], e["state"]) for e in after_edit.edits.values()] == [("notes.txt", "pending")]
    assert after_describe.description == described
    assert server.drafts(repo.name, 1) == []


def test_drafts_survive_a_server_restart(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, head), body="Kept across a restart.")
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Also kept.")
    server.act_ok(repo.name, 1, "scratch", "describe", text=g.DESCRIPTION + "\nKept as well.\n")
    drafts_before = server.drafts(repo.name, 1)

    server.restart()

    assert server.drafts(repo.name, 1) == drafts_before
    posted = server.post_all(repo.name, 1, "comment")
    assert posted.ok, posted.body
    review = g.read_review(repo.root, 1)
    review.thread_with("Kept across a restart.")
    assert "Also kept." in review.messages("conversation")
    assert review.description == g.DESCRIPTION + "\nKept as well.\n"


def test_draft_file_is_never_half_written(repo, redline, server, note, isolated):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))

    def body(n: int) -> str:
        return f"BEGIN-{n} " + "x" * 400_000 + f" END-{n}"

    draft = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body=body(0)).json["id"]
    (path,) = [p for p in isolated.drafts_dir.iterdir() if p.is_file()]
    problems: list[str] = []
    reads = [0]
    done = threading.Event()

    def watch() -> None:
        while not done.is_set():
            try:
                text = path.read_text()
            except FileNotFoundError:
                problems.append("missing")
                continue
            reads[0] += 1
            begins = re.findall(r"BEGIN-(\d+)", text)
            if len(begins) != 1 or begins != re.findall(r"END-(\d+)", text):
                problems.append(f"half written, {len(text)} characters")

    watcher = threading.Thread(target=watch)
    watcher.start()
    try:
        responses = [
            server.put(f"/api/reviews/{repo.name}/1/drafts/{draft}", {"kind": "reply", "thread": "conversation", "body": body(n)})
            for n in range(1, 31)
        ]
    finally:
        done.set()
        watcher.join()

    assert all(r.ok for r in responses), [r.status for r in responses]
    assert problems == []
    assert reads[0] > 0
    assert [p for p in isolated.drafts_dir.iterdir()] == [path]
    assert [d["body"] for d in server.drafts(repo.name, 1)] == [body(30)]


def test_drafts_can_be_changed_and_dropped(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    anchor = Server.anchor("doc.md", "new", TROUBLESHOOTING, head)
    kept = server.act_ok(repo.name, 1, "scratch", "thread", anchor=anchor, body="The first wording.").json["id"]
    dropped = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Never posted.").json["id"]
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    changed = server.put(f"/api/reviews/{repo.name}/1/drafts/{kept}", {"kind": "thread", "anchor": anchor, "body": "The second wording."})
    removed = server.delete(f"/api/reviews/{repo.name}/1/drafts/{dropped}")

    assert changed.ok and removed.ok
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert [(d["id"], d["body"]) for d in server.drafts(repo.name, 1)] == [(kept, "The second wording.")]

    posted = server.post_all(repo.name, 1, "comment")

    assert posted.ok, posted.body
    review = g.read_review(repo.root, 1)
    review.thread_with("The second wording.")
    texts = "".join(review.files.values())
    assert "The first wording." not in texts
    assert "Never posted." not in texts


def test_merge_and_close_refused_while_drafts_exist(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    draft = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Not posted yet.").json["id"]
    main_before = g.rev_parse(repo.root, "main")
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    merge = server.merge(repo.name, 1)
    close = server.close(repo.name, 1)

    assert merge.status == 409, merge.status
    assert close.status == 409, close.status
    assert g.rev_parse(repo.root, "main") == main_before
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert [d["id"] for d in server.drafts(repo.name, 1)] == [draft]

    server.delete(f"/api/reviews/{repo.name}/1/drafts/{draft}").expect_ok()
    closed = server.close(repo.name, 1)

    assert closed.ok, closed.body
    assert g.read_review(repo.root, 1).review["state"] == "closed"


def test_webuser_defaults_to_user_name_and_follows_git_config(repo, redline, start_server, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    without_a_name = redline(tmp_path, "serve", "-p", "0", env=git_config({CLIUSER: AGENT}), timeout=20)
    user = tmp_path / "user.gitconfig"
    user.write_text("[user]\n\tname = Global Name\n")
    by_user_name = start_server({"GIT_CONFIG_GLOBAL": str(user)} | git_config({CLIUSER: AGENT}))
    by_setting = start_server(git_config(NAMES))

    from_user_name = by_user_name.act(repo.name, 1, "direct", "reply", thread="conversation", body="As the repo's user.name.")
    from_user_name_commit = g.commit_info(repo.root, "refs/redline/1")
    g.git(repo.root, "config", WEBUSER, "Ada Reviewer")
    from_repo_setting = by_user_name.act(repo.name, 1, "direct", "reply", thread="conversation", body="As the repo's setting.")
    from_repo_setting_commit = g.commit_info(repo.root, "refs/redline/1")
    from_environment = by_setting.act(repo.name, 1, "direct", "reply", thread="conversation", body="As the setting of the environment.")
    from_environment_commit = g.commit_info(repo.root, "refs/redline/1")

    assert without_a_name.status == 1
    assert WEBUSER in without_a_name.err
    assert from_user_name.ok and from_repo_setting.ok and from_environment.ok
    events = g.read_review(repo.root, 1).threads["conversation"]
    assert [(e["author"], e["body"]) for e in events if e["type"] == "message"] == [
        (g.OWNER_NAME, "As the repo's user.name."),
        ("Ada Reviewer", "As the repo's setting."),
        (REVIEWER, "As the setting of the environment."),
    ]
    commits = (from_user_name_commit, from_repo_setting_commit, from_environment_commit)
    assert [(c.author_name, c.author_email, c.committer_name) for c in commits] == [
        (g.OWNER_NAME, "", g.OWNER_NAME),
        ("Ada Reviewer", "", "Ada Reviewer"),
        (REVIEWER, "", REVIEWER),
    ]


def test_cliuser_follows_git_config(repo, redline, note, tmp_path):
    user = tmp_path / "user.gitconfig"
    user.write_text("[redline]\n\tcliuser = global-agent\n")
    from_files = {"GIT_CONFIG_GLOBAL": str(user)} | git_config({WEBUSER: REVIEWER})
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=from_files)
    redline.ok(repo.worktree, "reply", "conversation", note("As the user's setting."), env=from_files)
    g.git(repo.root, "config", CLIUSER, "repo-agent")
    redline.ok(repo.worktree, "reply", "conversation", note("As the repo's setting."), env=from_files)
    redline.ok(repo.worktree, "reply", "conversation", note("As the setting of the environment."), env={"GIT_CONFIG_GLOBAL": str(user)} | git_config(NAMES))

    review = g.read_review(repo.root, 1)
    assert review.review["author"] == "global-agent"
    assert [(e["author"], e["body"]) for e in review.threads["conversation"] if e["type"] == "message"] == [
        ("global-agent", "As the user's setting."),
        ("repo-agent", "As the repo's setting."),
        (AGENT, "As the setting of the environment."),
    ]
    authors = [g.commit_info(repo.root, sha).author_name for sha in g.history(repo.root, "refs/redline/1")]
    assert authors == [AGENT, "repo-agent", "global-agent", "global-agent"]


def test_state_dir_follows_xdg_state_home(repo, redline, start_server, note, isolated, tmp_path):
    other_home = tmp_path / "other-home"
    other_home.mkdir()
    other = g.make_repo(tmp_path / "elsewhere", name="other")

    with_xdg = redline(repo.worktree, "open", note(g.DESCRIPTION))
    without_xdg = redline(other.worktree, "open", note(g.DESCRIPTION), env={"XDG_STATE_HOME": None, "HOME": str(other_home)})

    assert with_xdg.status == 0, with_xdg.err
    assert without_xdg.status == 0, without_xdg.err
    assert registered(isolated.repos_file) == [repo.git_dir.resolve()]
    assert registered(other_home / ".local" / "state" / "redline" / "repos") == [other.git_dir.resolve()]
    assert not (isolated.home / ".local").exists()

    server = start_server()
    drafted = server.act(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft kept apart.")

    assert drafted.ok, drafted.body
    assert any("A draft kept apart." in p.read_text() for p in isolated.drafts_dir.iterdir() if p.is_file())
    assert not (isolated.home / ".local").exists()
