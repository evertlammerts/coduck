"""Rule 8: agents learn of news from git, and miss none."""

import json
import os

import gitfixtures as g
import statefixtures as sf

TROUBLESHOOTING = (21, 22)


def test_wait_returns_at_once_on_news_after_the_given_version(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    before = coduck.version(repo.worktree)
    shown = coduck(repo.worktree, "review", "show", "-j")
    assert before == g.version_of(store, g.review_ref(name))
    server.act_ok(name, "direct", "reply", thread="conversation", body="Eva answered before the agent waited.")

    news = coduck(repo.worktree, "review", "wait", "-s", before, "-t", "1")

    assert json.loads(shown.out)["version"] == before
    assert news.status == 0, news.err
    assert "Eva answered before the agent waited." in news.out

    after = coduck.version(repo.worktree)
    nothing_new = coduck(repo.worktree, "review", "wait", "-s", after, "-t", "1")
    from_own_last = coduck(repo.worktree, "review", "wait", "-t", "1")

    assert after == g.version_of(store, g.review_ref(name)) != before
    assert nothing_new.status == 1, nothing_new.err
    assert from_own_last.status == 0, from_own_last.err
    assert "Eva answered before the agent waited." in from_own_last.out


def test_wait_returns_on_the_reviewers_reply(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    version = coduck.version(repo.worktree)
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", version, "-t", "30")

    server.act_ok(name, "direct", "reply", thread="conversation", body="Eva has a question.")
    woke = coduck.finish(waiting, timeout=20)

    assert woke.status == 0, woke.err
    assert "Eva has a question." in woke.out


def test_wait_returns_on_a_pending_edit(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    waiting_for_edit = coduck.spawn(repo.worktree, "review", "wait", "-s", coduck.version(repo.worktree), "-t", "30")

    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    edit_news = coduck.finish(waiting_for_edit, timeout=20)

    assert edit_news.status == 0, edit_news.err
    assert "notes.txt" in edit_news.out


def test_wait_ignores_own_events(repo, coduck, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    before = coduck.version(repo.worktree)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("The agent talks to itself."))
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("And asks itself a question."))

    from_version = coduck(repo.worktree, "review", "wait", "-s", before, "-t", "3")
    from_own_last = coduck(repo.worktree, "review", "wait", "-t", "3")

    assert g.version_of(store, g.review_ref(name)) != before
    assert from_version.status == 1, from_version.err
    assert from_own_last.status == 1, from_own_last.err
    assert "talks to itself" not in from_version.out + from_own_last.out


def test_wait_never_reads_stdin(repo, coduck, note):
    coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    read_end, write_end = os.pipe()
    os.write(write_end, b"left for nobody\n")
    try:
        waiting = coduck.spawn(repo.worktree, "review", "wait", "-t", "3", stdin=read_end)
        result = coduck.finish(waiting, timeout=30)
        os.set_blocking(read_end, False)
        try:
            unread = os.read(read_end, 100)
        except BlockingIOError:
            unread = b""
    finally:
        os.close(read_end)
        os.close(write_end)

    assert result.status == 1, result.err
    assert unread == b"left for nobody\n"


def test_page_and_wait_see_the_same_state_after_a_server_restart(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Before the restart.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("The agent answers before the restart."))
    version = coduck.version(repo.worktree)
    before = server.review(name)
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", version, "-t", "30")

    server.restart()

    assert server.review(name) == before
    assert before["version"] == version
    assert waiting.poll() is None

    server.act_ok(name, "direct", "reply", thread=tid, body="After the restart.")
    woke = coduck.finish(waiting, timeout=20)

    assert woke.status == 0, woke.err
    assert "After the restart." in woke.out
    after = server.review(name)
    assert after["version"] == g.version_of(store, g.review_ref(name)) == coduck.version(repo.worktree)
    events = next(t for t in after["threads"] if t["id"] == tid)["events"]
    assert [e["body"] for e in events if e["type"] == "message"] == [
        "Before the restart.",
        "The agent answers before the restart.",
        "After the restart.",
    ]
