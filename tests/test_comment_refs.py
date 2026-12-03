"""The comments refs of the state repository where the oracle tests do not reach them: no command and no route of
comments runs the code of reviews that numbers or bundles reviews on the state repository, where it would take the
refs of comments for reviews."""

from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from coduck import cli, review, server
from conftest import Server

ISSUE = "1-a-thread-on-an-issue"
PROJECT = "1-a-thread-on-a-project"
FILES = sf.PRODUCTS | {
    f"issues/{ISSUE}.md": sf.issue("A thread on an issue", state="todo", text="One line.\nAnother line."),
    f"projects/{PROJECT}.md": sf.project("A thread on a project", issues=[ISSUE]),
}
FORK = "fork-session"


def command(*argv: object) -> int:
    """Runs the command in this process, and answers its exit status."""
    try:
        return cli.main([str(arg) for arg in argv])
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 1


def test_comments_never_number_or_bundle_the_state_repository(repo, isolated, note, monkeypatch, tmp_path):
    sf.seed(isolated, FILES)
    state = sf.state_path(isolated).resolve()
    calls: list[tuple[str, Path]] = []

    def recording(name: str):
        real = getattr(review, name)

        def recorded(git_dir, *args, **kwargs):
            calls.append((name, Path(git_dir).resolve()))
            return real(git_dir, *args, **kwargs)

        return recorded

    for name in ("numbers", "numbers_by_place", "bundle"):
        monkeypatch.setattr(review, name, recording(name))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    client = Server(tmp_path / "in-process")
    client.port = httpd.server_port
    try:
        monkeypatch.chdir(repo.worktree)
        opened = command("open", note(g.DESCRIPTION))
        monkeypatch.chdir(tmp_path)
        commented = command("issues", "comment", "-l", "7-8", ISSUE, note("On two lines."))
        tid = sf.thread_with(sf.comment_threads(state, "issues", ISSUE), "On two lines.") if commented == 0 else "0badc0de"
        statuses = {
            "comment": commented,
            "comment on the whole": command("issues", "comment", ISSUE, note("On the whole issue.")),
            "comment for the reviewer": command("-n", FORK, "issues", "comment", "-w", ISSUE, note("For the reviewer.")),
            "reply": command("issues", "reply", ISSUE, tid, note("A reply.")),
            "reply for the reviewer": command("-n", FORK, "issues", "reply", "-w", ISSUE, tid, note("For the reviewer.")),
            "resolve": command("issues", "resolve", ISSUE, tid),
            "reopen": command("issues", "reopen", ISSUE, tid),
            "comments": command("issues", "comments", ISSUE),
            "comments waiting": command("issues", "comments", "-u", ISSUE),
            "comments as JSON": command("issues", "comments", "-j", ISSUE),
            "comment on the project": command("projects", "comment", PROJECT, note("On the project.")),
            "comments of the project": command("projects", "comments", PROJECT),
        }
        issue_tip = sf.comment_tip(state, "issues", ISSUE) or "0" * 40
        project_tip = sf.comment_tip(state, "projects", PROJECT) or "0" * 40
        waits = [command("issues", "wait", "-s", issue_tip, "-t", "0", ISSUE), command("projects", "wait", "-s", project_tip, "-t", "0", PROJECT)]
        answers = {
            "view": client.get(f"/api/issues/{ISSUE}/comments").status,
            "thread": client.comment("issues", ISSUE, "thread", body="From the page.").status,
            "reply": client.comment("issues", ISSUE, "reply", thread=tid, body="A reply from the page.").status,
            "resolve": client.comment("issues", ISSUE, "resolve", thread=tid).status,
            "reopen": client.comment("issues", ISSUE, "reopen", thread=tid).status,
            "project view": client.get(f"/api/projects/{PROJECT}/comments").status,
            "project thread": client.comment("projects", PROJECT, "thread", body="From the page.").status,
            "summary": client.get("/api/comments").status,
            "watch": client.get("/api/state/watch").status,
            "reviews": client.get("/api/reviews").status,
        }
        monkeypatch.chdir(repo.worktree)
        bundled = command("bundle", tmp_path / "reviews.bundle")
    finally:
        httpd.shutdown()
        httpd.server_close()

    assert (opened, bundled) == (0, 0)
    assert statuses == dict.fromkeys(statuses, 0)
    assert waits == [1, 1]
    assert answers == dict.fromkeys(answers, 200)
    assert [call for call in calls if call[1] == state] == []
    assert {call for call in calls if call[1] == repo.git_dir.resolve()} >= {("numbers", repo.git_dir.resolve()), ("bundle", repo.git_dir.resolve())}
