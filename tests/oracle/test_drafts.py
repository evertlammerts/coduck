"""Rule 4: scratch mode holds back everything and direct mode nothing; and the defaults decided without asking."""

import re
import threading

import gitfixtures as g
import statefixtures as sf
from conftest import (
    AGENT,
    CLIUSER,
    NAMES,
    REVIEWER,
    WEBUSER,
    Isolation,
    Server,
    git_config,
)

TROUBLESHOOTING = (21, 22)
SUGGESTION = "Guard the empty list:\n\n```suggestion\n    return sum(values) / max(len(values), 1)\n```"


def test_drafts_are_not_in_git(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    to_reply = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    to_reopen = server.new_thread(name, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?")
    server.act_ok(name, "direct", "resolve", thread=to_reopen)
    refs_before = (g.refs(repo.root), g.refs(store))
    review_before = server.review(name)
    actions = [
        {"kind": "thread", "anchor": Server.anchor("calc.py", "new", (13, 13), head), "body": SUGGESTION},
        {"kind": "reply", "thread": to_reply, "body": "Draft reply."},
        {"kind": "reply", "thread": "conversation", "body": "Draft conversation message."},
        {"kind": "resolve", "thread": to_reply},
        {"kind": "reopen", "thread": to_reopen},
        {"kind": "edit", "path": "notes.txt", "commit": head, "text": g.NOTES_ON_BRANCH + "epsilon\n"},
        {"kind": "describe", "text": g.DESCRIPTION + "\nA drafted paragraph.\n"},
    ]

    responses = [server.post(f"/api/reviews/{name}/actions", {"mode": "scratch", **action}) for action in actions]

    assert [r.status for r in responses if not r.ok] == []
    assert [r.json["kind"] for r in responses] == [a["kind"] for a in actions]
    assert (g.refs(repo.root), g.refs(store)) == refs_before
    review = server.review(name)
    assert sorted(d["id"] for d in review["drafts"]) == sorted(r.json["id"] for r in responses)
    assert review["threads"] == review_before["threads"]
    assert review["edits"] == []
    assert review["description"] == g.DESCRIPTION
    assert [r["drafts"] for r in server.reviews()["reviews"]] == [len(actions)]
    assert any(path.is_file() for path in isolated.drafts_dir.iterdir())
    shown = coduck(repo.worktree, "review", "show")
    assert shown.status == 0, shown.err
    for drafted in ("max(len(values), 1)", "Draft reply.", "Draft conversation message.", "A drafted paragraph.", "epsilon"):
        assert drafted not in shown.out


def test_scratch_resolve_and_edit_wait_for_post_all(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    ref_before = g.rev_parse(store, g.review_ref(name))
    edited = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")

    resolve = server.act(name, "scratch", "resolve", thread=tid)
    edit = server.act(name, "scratch", "edit", path="doc.md", commit=head, text=edited)

    assert resolve.ok and edit.ok
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert server.thread(name, tid)["state"] == "open"
    assert server.review(name)["edits"] == []

    posted = server.post_all(name, "comment")

    assert posted.ok, posted.body
    assert g.commit_info(store, g.review_ref(name)).parents == [ref_before]
    assert server.thread(name, tid)["state"] == "resolved"
    edits = server.review(name)["edits"]
    assert [(e["path"], e["state"], e["author"]) for e in edits] == [("doc.md", "pending", REVIEWER)]
    assert g.apply_patch(repo.root, head, edits[0]["patch"], "doc.md") == edited


def test_post_all_writes_drafts_summary_and_verdict_in_one_commit(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    to_reply = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    to_resolve = server.new_thread(name, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?")
    edited = g.CALC_ON_BRANCH.replace("return a + b", "return sum((a, b))")
    described = g.DESCRIPTION + "\nThe description as Eva wrote it.\n"
    server.act_ok(name, "scratch", "thread", anchor=Server.anchor("calc.py", "new", (13, 13), head), body=SUGGESTION)
    server.act_ok(name, "scratch", "reply", thread=to_reply, body="Status 1 would do.")
    server.act_ok(name, "scratch", "reply", thread="conversation", body="Nearly there.")
    server.act_ok(name, "scratch", "resolve", thread=to_resolve)
    server.act_ok(name, "scratch", "edit", path="calc.py", commit=head, text=edited)
    server.act_ok(name, "scratch", "describe", text=described)
    before = g.read_review(store, name)

    posted = server.post_all(name, "approve", summary="Approved once the two threads are in.")

    assert posted.ok, posted.body
    assert g.commit_info(store, g.review_ref(name)).parents == [before.commit]
    after = g.read_review(store, name)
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
    assert server.drafts(name) == []


def test_post_all_empties_the_drafts(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "reply", thread="conversation", body="First drafted words.")
    server.act_ok(name, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, head), body="Second drafted words.")

    posted = server.post_all(name, "comment")

    assert posted.ok, posted.body
    assert server.drafts(name) == []
    assert [r["drafts"] for r in server.reviews()["reviews"]] == [0]
    for path in isolated.drafts_dir.rglob("*"):
        if path.is_file():
            assert "drafted words" not in path.read_text()
    review = g.read_review(store, name)
    assert "First drafted words." in review.messages("conversation")
    review.thread_with("Second drafted words.")


def test_wait_wakes_once_for_post_all(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "reply", thread="conversation", body="First drafted words.")
    server.act_ok(name, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, head), body="Second drafted words.")
    before = coduck.version(repo.worktree)
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", before, "-t", "30")

    posted = server.post_all(name, "comment", summary="Third, the summary.")
    woke = coduck.finish(waiting, timeout=20)

    assert posted.ok, posted.body
    assert woke.status == 0, woke.err
    for text in ("First drafted words.", "Second drafted words.", "Third, the summary."):
        assert text in woke.out
    assert g.commit_info(store, g.review_ref(name)).parents == [g.commit_of_version(store, g.review_ref(name), before)]


def test_direct_mode_writes_each_action_at_once(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    edited = g.NOTES_ON_BRANCH + "epsilon\n"
    described = g.DESCRIPTION + "\nThe description as Eva wrote it.\n"

    def one_commit(kind: str, **fields) -> g.ReviewTree:
        before = g.rev_parse(store, g.review_ref(name))
        resp = server.act(name, "direct", kind, **fields)
        assert resp.ok, (kind, resp.body)
        assert g.commit_info(store, g.review_ref(name)).parents == [before], kind
        return g.read_review(store, name)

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
    assert server.drafts(name) == []


def test_drafts_survive_a_server_restart(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, head), body="Kept across a restart.")
    server.act_ok(name, "scratch", "reply", thread="conversation", body="Also kept.")
    server.act_ok(name, "scratch", "describe", text=g.DESCRIPTION + "\nKept as well.\n")
    drafts_before = server.drafts(name)

    server.restart()

    assert server.drafts(name) == drafts_before
    posted = server.post_all(name, "comment")
    assert posted.ok, posted.body
    review = g.read_review(store, name)
    review.thread_with("Kept across a restart.")
    assert "Also kept." in review.messages("conversation")
    assert review.description == g.DESCRIPTION + "\nKept as well.\n"


def test_draft_file_is_never_half_written(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    def body(n: int) -> str:
        return f"BEGIN-{n} " + "x" * 400_000 + f" END-{n}"

    draft = server.act_ok(name, "scratch", "reply", thread="conversation", body=body(0)).json["id"]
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
            server.put(f"/api/reviews/{name}/drafts/{draft}", {"kind": "reply", "thread": "conversation", "body": body(n)})
            for n in range(1, 31)
        ]
    finally:
        done.set()
        watcher.join()

    assert all(r.ok for r in responses), [r.status for r in responses]
    assert problems == []
    assert reads[0] > 0
    assert [p for p in isolated.drafts_dir.iterdir()] == [path]
    assert [d["body"] for d in server.drafts(name)] == [body(30)]


def test_drafts_can_be_changed_and_dropped(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    anchor = Server.anchor("doc.md", "new", TROUBLESHOOTING, head)
    kept = server.act_ok(name, "scratch", "thread", anchor=anchor, body="The first wording.").json["id"]
    dropped = server.act_ok(name, "scratch", "reply", thread="conversation", body="Never posted.").json["id"]
    ref_before = g.rev_parse(store, g.review_ref(name))

    changed = server.put(f"/api/reviews/{name}/drafts/{kept}", {"kind": "thread", "anchor": anchor, "body": "The second wording."})
    removed = server.delete(f"/api/reviews/{name}/drafts/{dropped}")

    assert changed.ok and removed.ok
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert [(d["id"], d["body"]) for d in server.drafts(name)] == [(kept, "The second wording.")]

    posted = server.post_all(name, "comment")

    assert posted.ok, posted.body
    review = g.read_review(store, name)
    review.thread_with("The second wording.")
    texts = "".join(review.files.values())
    assert "The first wording." not in texts
    assert "Never posted." not in texts


def test_webuser_defaults_to_user_name_and_follows_git_config(repo, coduck, start_server, note, isolated, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    without_a_name = coduck(tmp_path, "server", "run", "-p", "0", env=git_config({CLIUSER: AGENT}), timeout=20)
    user = tmp_path / "user.gitconfig"
    user.write_text("[user]\n\tname = Global Name\n")
    by_user_name = start_server({"GIT_CONFIG_GLOBAL": str(user)} | git_config({CLIUSER: AGENT}))
    by_setting = start_server(git_config(NAMES))

    # The clone's own user.name, which every repo of the tests has, is no reviewer's name.
    from_user_name = by_user_name.act(name, "direct", "reply", thread="conversation", body="As the global user.name.")
    from_user_name_commit = g.commit_info(store, g.review_ref(name))
    g.git(store, "config", WEBUSER, "Ada Reviewer")
    from_store_setting = by_user_name.act(name, "direct", "reply", thread="conversation", body="As the state repository's setting.")
    from_store_setting_commit = g.commit_info(store, g.review_ref(name))
    from_environment = by_setting.act(name, "direct", "reply", thread="conversation", body="As the setting of the environment.")
    from_environment_commit = g.commit_info(store, g.review_ref(name))

    assert without_a_name.status == 1
    assert WEBUSER in without_a_name.err
    assert from_user_name.ok and from_store_setting.ok and from_environment.ok
    assert g.git(repo.root, "config", "user.name").strip() == g.OWNER_NAME
    events = g.read_review(store, name).threads["conversation"]
    assert [(e["author"], e["body"]) for e in events if e["type"] == "message"] == [
        ("Global Name", "As the global user.name."),
        ("Ada Reviewer", "As the state repository's setting."),
        (REVIEWER, "As the setting of the environment."),
    ]
    commits = (from_user_name_commit, from_store_setting_commit, from_environment_commit)
    assert [(c.author_name, c.author_email, c.committer_name) for c in commits] == [
        ("Global Name", "", "Global Name"),
        ("Ada Reviewer", "", "Ada Reviewer"),
        (REVIEWER, "", REVIEWER),
    ]


def test_cliuser_follows_git_config(repo, coduck, note, isolated, tmp_path):
    store = sf.state_path(isolated)
    user = tmp_path / "user.gitconfig"
    user.write_text("[coduck]\n\tcliuser = global-agent\n")
    from_files = {"GIT_CONFIG_GLOBAL": str(user)} | git_config({WEBUSER: REVIEWER})
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env=from_files))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("As the user's setting."), env=from_files)
    g.git(store, "config", CLIUSER, "store-agent")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("As the state repository's setting."), env=from_files)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("As the setting of the environment."), env={"GIT_CONFIG_GLOBAL": str(user)} | git_config(NAMES))

    review = g.read_review(store, name)
    assert review.review["author"] == "global-agent"
    assert [(e["author"], e["body"]) for e in review.threads["conversation"] if e["type"] == "message"] == [
        ("global-agent", "As the user's setting."),
        ("store-agent", "As the state repository's setting."),
        (AGENT, "As the setting of the environment."),
    ]
    authors = [g.commit_info(store, sha).author_name for sha in g.history(store, g.review_ref(name))]
    assert authors == [AGENT, "store-agent", "global-agent", "global-agent"]


def test_state_dir_follows_xdg_state_home(repo, coduck, start_server, note, isolated, tmp_path):
    other_home = tmp_path / "other-home"
    other_home.mkdir()
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    in_the_home = Isolation(home=other_home, state=other_home / ".local" / "state")
    sf.seed(in_the_home, sf.REVIEWED, message=sf.MADE_FOR_REVIEWS)

    with_xdg = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))
    without_xdg = coduck(other.worktree, "review", "new", note(g.DESCRIPTION), env={"XDG_STATE_HOME": None, "HOME": str(other_home)})

    name, other_name = coduck.opened(with_xdg), coduck.opened(without_xdg)
    assert list(g.stored(sf.state_path(isolated))) == [name]
    assert list(g.stored(sf.state_path(in_the_home))) == [other_name]
    assert not (isolated.home / ".local").exists()

    server = start_server()
    drafted = server.act(name, "scratch", "reply", thread="conversation", body="A draft kept apart.")

    assert drafted.ok, drafted.body
    assert any("A draft kept apart." in p.read_text() for p in isolated.drafts_dir.iterdir() if p.is_file())
    assert not (isolated.home / ".local").exists()
