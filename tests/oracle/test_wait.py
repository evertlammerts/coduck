"""Rule 8: agents learn of news from git, and miss none."""

import json
import os
import time

import gitfixtures as g

TROUBLESHOOTING = (21, 22)


def test_wait_returns_at_once_on_news_after_the_given_version(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    before = redline.version(repo.worktree)
    shown = redline(repo.worktree, "show", "-j")
    assert before == g.rev_parse(repo.root, "refs/redline/1")
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Evert answered before the agent waited.")

    news = redline(repo.worktree, "wait", "-s", before, "-t", "1")

    assert json.loads(shown.out)["version"] == before
    assert news.status == 0, news.err
    assert "Evert answered before the agent waited." in news.out

    after = redline.version(repo.worktree)
    nothing_new = redline(repo.worktree, "wait", "-s", after, "-t", "1")
    from_own_last = redline(repo.worktree, "wait", "-t", "1")

    assert after == g.rev_parse(repo.root, "refs/redline/1") != before
    assert nothing_new.status == 1, nothing_new.err
    assert from_own_last.status == 0, from_own_last.err
    assert "Evert answered before the agent waited." in from_own_last.out


def test_wait_returns_on_evert_reply(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    version = redline.version(repo.worktree)
    waiting = redline.spawn(repo.worktree, "wait", "-s", version, "-t", "30")

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Evert has a question.")
    woke = redline.finish(waiting, timeout=20)

    assert woke.status == 0, woke.err
    assert "Evert has a question." in woke.out


def test_wait_returns_on_pending_edit_and_on_merge(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    waiting_for_edit = redline.spawn(repo.worktree, "wait", "-s", redline.version(repo.worktree), "-t", "30")

    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    edit_news = redline.finish(waiting_for_edit, timeout=20)

    assert edit_news.status == 0, edit_news.err
    assert "notes.txt" in edit_news.out

    redline.ok(repo.worktree, "pull")
    g.commit_staged(repo.worktree, "[Evert] Add a fifth note")
    waiting_for_merge = redline.spawn(repo.worktree, "wait", "-r", "1", "-s", redline.version(repo.worktree), "-t", "30")

    server.merge(repo.name, 1).expect_ok()
    merge_news = redline.finish(waiting_for_merge, timeout=20)

    assert merge_news.status == 0, merge_news.err
    assert "merged" in merge_news.out.lower()


def test_wait_returns_on_close(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    waiting = redline.spawn(repo.worktree, "wait", "-r", "1", "-s", redline.version(repo.worktree), "-t", "30")

    server.close(repo.name, 1).expect_ok()
    woke = redline.finish(waiting, timeout=20)

    assert woke.status == 0, woke.err
    assert "closed" in woke.out.lower()


def test_wait_ignores_own_events(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    before = redline.version(repo.worktree)
    redline.ok(repo.worktree, "reply", "conversation", note("The agent talks to itself."))
    redline.ok(repo.worktree, "comment", "calc.py:13", note("And asks itself a question."))

    from_version = redline(repo.worktree, "wait", "-s", before, "-t", "3")
    from_own_last = redline(repo.worktree, "wait", "-t", "3")

    assert g.rev_parse(repo.root, "refs/redline/1") != before
    assert from_version.status == 1, from_version.err
    assert from_own_last.status == 1, from_own_last.err
    assert "talks to itself" not in from_version.out + from_own_last.out


def test_wait_times_out_with_exit_1(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    started = time.monotonic()

    result = redline(repo.worktree, "wait", "-t", "3", timeout=30)

    elapsed = time.monotonic() - started
    assert result.status == 1, result.err
    assert 3 <= elapsed < 20


def test_wait_never_reads_stdin(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    read_end, write_end = os.pipe()
    os.write(write_end, b"left for nobody\n")
    try:
        waiting = redline.spawn(repo.worktree, "wait", "-t", "3", stdin=read_end)
        result = redline.finish(waiting, timeout=30)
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


def test_page_and_wait_see_the_same_state_after_a_server_restart(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Before the restart.")
    redline.ok(repo.worktree, "reply", tid, note("The agent answers before the restart."))
    version = redline.version(repo.worktree)
    before = server.review(repo.name, 1)
    waiting = redline.spawn(repo.worktree, "wait", "-s", version, "-t", "30")

    server.restart()

    assert server.review(repo.name, 1) == before
    assert before["version"] == version
    assert waiting.poll() is None

    server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="After the restart.")
    woke = redline.finish(waiting, timeout=20)

    assert woke.status == 0, woke.err
    assert "After the restart." in woke.out
    after = server.review(repo.name, 1)
    assert after["version"] == g.rev_parse(repo.root, "refs/redline/1") == redline.version(repo.worktree)
    events = next(t for t in after["threads"] if t["id"] == tid)["events"]
    assert [e["body"] for e in events if e["type"] == "message"] == [
        "Before the restart.",
        "The agent answers before the restart.",
        "After the restart.",
    ]
