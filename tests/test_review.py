"""Review refs under rival writers, numbering, their base, their backup bundle, the push to an archive, and the
server's reading of reviews and page files."""

import re
import shutil
import socket
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import gitfixtures as g
from coduck import git as coduck_git
from coduck import review
from coduck import server as serving
from coduck.review import drafts_digest
from conftest import AGENT, CLIUSER, NAMES, REVIEWER, WEBUSER, git_config, rival_git


def test_describe_is_made_again_on_top_of_a_rival_commit(repo, coduck, note, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opened = g.rev_parse(repo.root, "refs/coduck/1")
    env, marker = rival_git(tmp_path, repo.worktree, "describe", "-r", "1", note("# The rival's title\n"))

    result = coduck(repo.worktree, "describe", note("# The agent's title\n"), env=env)

    assert result.status == 0, result.err
    assert marker.exists()
    own, rival, first = g.history(repo.root, "refs/coduck/1")
    assert first == opened
    assert g.commit_info(repo.root, own).parents == [rival]
    assert "rival-agent" in g.commit_info(repo.root, rival).message
    assert AGENT in g.commit_info(repo.root, own).message
    review = g.read_review(repo.root, 1)
    assert review.description == "# The agent's title\n"
    assert review.review["title"] == "The agent's title"


def test_open_takes_the_next_number_when_a_rival_opens_first(repo, coduck, note, tmp_path):
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    env, marker = rival_git(tmp_path, second, "open", note("# Rewrite the notes\n"))

    result = coduck(repo.worktree, "open", note(g.DESCRIPTION), env=env)

    assert result.status == 0, result.err
    assert marker.exists()
    assert set(g.refs(repo.root, "refs/coduck/")) == {"refs/coduck/1", "refs/coduck/2"}
    assert g.read_review(repo.root, 1).review["branch"] == "second"
    assert g.read_review(repo.root, 2).review["branch"] == "feature"
    assert g.read_review(repo.root, 2).description == g.DESCRIPTION


def test_open_is_refused_when_a_rival_opens_the_same_branch_first(repo, coduck, note, tmp_path):
    env, marker = rival_git(tmp_path, repo.worktree, "open", note("# The rival's review\n"))

    result = coduck(repo.worktree, "open", note(g.DESCRIPTION), env=env)

    assert result.status == 1
    assert "open review" in result.err
    assert marker.exists()
    assert set(g.refs(repo.root, "refs/coduck/")) == {"refs/coduck/1"}
    assert g.read_review(repo.root, 1).description == "# The rival's review\n"


def test_numbers_count_on_past_nine_and_ignore_other_refs(repo, coduck, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first = g.commit_of(repo.root, "refs/coduck/1")
    for name in [*(f"refs/coduck/{n}" for n in range(2, 11)), "refs/coduck/07", "refs/coduck/notes"]:
        g.git(repo.root, "update-ref", name, first)
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")

    result = coduck(second, "open", note("# Rewrite the notes\n"))

    assert result.status == 0, result.err
    assert g.read_review(repo.root, 11).review["branch"] == "second"


def test_bundle_runs_as_the_backup_runs_it_from_the_shared_git_directory_without_an_author(repo, coduck, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))

    result = coduck(repo.git_dir, "bundle", "reviews.bundle", env=git_config({WEBUSER: REVIEWER}))

    assert result.status == 0, result.err
    assert g.bundle_heads(repo.root, repo.git_dir / "reviews.bundle") == ["refs/coduck/1"]


def test_bundle_is_not_confused_by_a_worktree_file_named_like_a_review_ref(repo, coduck, note, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    (repo.worktree / "refs" / "coduck").mkdir(parents=True)
    (repo.worktree / "refs" / "coduck" / "1").write_text("not a ref\n")

    result = coduck(repo.worktree, "bundle", tmp_path / "reviews.bundle")

    assert result.status == 0, result.err
    assert g.bundle_heads(repo.root, tmp_path / "reviews.bundle") == ["refs/coduck/1"]


def test_bundle_of_a_repo_without_reviews_is_refused_and_writes_nothing(repo, coduck, tmp_path):
    result = coduck(repo.worktree, "bundle", tmp_path / "reviews.bundle")

    assert result.status == 1
    assert "no reviews" in result.err
    assert not (tmp_path / "reviews.bundle").exists()


def test_register_lists_a_repo_whose_reviews_came_back_from_a_bundle(repo, coduck, server, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(repo.worktree, "bundle", tmp_path / "reviews.bundle")
    restored = g.init_repo(tmp_path / "restored" / "copy")
    g.fetch_bundle(restored, tmp_path / "reviews.bundle")
    assert "copy" not in [r["name"] for r in server.reviews()["repos"]]

    first = coduck(restored, "register", env=git_config({WEBUSER: REVIEWER}))
    second = coduck(restored, "register")

    assert (first.status, second.status) == (0, 0), first.err + second.err
    listing = server.reviews()
    assert [r for r in listing["repos"] if r["name"] == "copy"] == [{"name": "copy", "missing": False, "refused": None}]
    assert [(r["number"], r["title"]) for r in listing["reviews"] if r["repo"] == "copy"] == [(1, g.read_review(repo.root, 1).review["title"])]
    assert isolated.repos_file.read_text().split("\n").count(str(restored / ".git")) == 1
    clash = coduck(g.init_repo(tmp_path / "elsewhere" / "copy"), "register")
    assert clash.status == 1
    assert "another repo is registered under the name copy" in clash.err


def test_open_refuses_a_description_without_a_title(repo, coduck, note):
    for text in ("", "\n  \n", "###\n\nNo heading text above.\n"):
        result = coduck(repo.worktree, "open", note(text))

        assert result.status == 1, text
        assert result.err.strip(), text
    assert g.refs(repo.root, "refs/coduck/") == {}


def test_open_refuses_a_base_that_is_no_branch(repo, coduck, note):
    for base in ("nowhere", "main^", "HEAD"):
        result = coduck(repo.worktree, "open", "-b", base, note(g.DESCRIPTION))

        assert result.status == 1, base
        assert base in result.err, base
    assert g.refs(repo.root, "refs/coduck/") == {}


def test_a_symbolic_ref_as_the_base_names_the_branch_it_points_at(repo, coduck, note):
    g.fetched(repo.root, "origin/trunk", g.commit_of(repo.root, "main"))
    g.set_remote_head(repo.root, "origin", "trunk")
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    third = g.branch_worktree(repo, "third", {"other.txt": "other\n"}, "Add another file")

    named = coduck(repo.worktree, "open", "-b", "origin/HEAD", note(g.DESCRIPTION))
    g.git(repo.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/gone")
    dangling = coduck(second, "open", "-b", "origin/HEAD", note("# Add an unrelated file\n"))
    by_default = coduck(third, "open", note("# Add another file\n"))
    onto_itself = coduck(third, "base", "-r", "2", "refs/heads/third")

    assert (named.status, dangling.status, by_default.status, onto_itself.status) == (0, 1, 0, 1), named.err + dangling.err + by_default.err
    assert [g.read_review(repo.root, n).review["base"] for n in (1, 2)] == ["refs/remotes/origin/trunk", "refs/heads/main"]


def test_the_base_changes_through_the_api_as_it_does_by_command(repo, coduck, server, note):
    followup = g.branch_worktree(repo, "followup", {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", start="feature")
    coduck.ok(followup, "open", note("# Add a fifth note\n"))
    version = coduck.version(followup)
    path = f"/api/reviews/{repo.name}/1/base"
    ref_before = g.rev_parse(repo.root, "refs/coduck/1")

    refused = {body if isinstance(body, str) else repr(body): server.post(path, {"base": body} if isinstance(body, str) else body).status for body in ("", "nowhere", "followup", "a\0b", {}, {"base": 1}, {"base": "main", "to": "main"})}
    unknown = server.post(f"/api/reviews/{repo.name}/9/base", {"base": "main"}).status

    assert set(refused.values()) == {400}, refused
    assert unknown == 404
    assert g.rev_parse(repo.root, "refs/coduck/1") == ref_before

    changed = server.post(path, {"base": "feature"})
    same = server.post(path, {"base": "refs/heads/feature"})
    news = coduck(followup, "wait", "-s", version, "-t", "5")
    shown = coduck(followup, "show")

    assert changed.ok, changed.body
    assert changed.json == {"version": g.rev_parse(repo.root, "refs/coduck/1"), "base": "refs/heads/feature"}
    assert same.json == changed.json
    assert news.status == 0, news.err
    assert f"{REVIEWER} changed the base from main to feature" in news.out
    assert "followup into feature, open" in shown.out
    assert f"{REVIEWER} changed the base from main to feature" in shown.out


def test_a_finished_review_keeps_its_base(repo, coduck, server, note):
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(second, "open", note("# Add an unrelated file\n"))
    g.create_branch(repo.root, "other", "main")
    server.done(repo.name, 1).expect_ok()
    coduck.ok(second, "done")
    refs_before = g.refs(repo.root, "refs/coduck/")

    by_page = [server.post(f"/api/reviews/{repo.name}/{n}/base", {"base": "other"}).status for n in (1, 2)]
    by_command = [coduck(path, "base", "-r", n, "other") for n, path in ((1, repo.worktree), (2, second))]

    assert by_page == [409, 409]
    assert [(r.status, bool(r.err.strip())) for r in by_command] == [(1, True), (1, True)]
    assert g.refs(repo.root, "refs/coduck/") == refs_before


def test_file_view_of_added_deleted_and_binary_files(repo, coduck, server, note):
    binary = bytes(range(256))
    (repo.worktree / "image.bin").write_bytes(binary)
    g.git(repo.worktree, "add", "image.bin")
    g.commit_files(repo.worktree, {"calc.py": None, "added.txt": "first\nsecond\n"}, "Add, drop and add a binary")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    base = f"/api/reviews/{repo.name}/1"

    files = {f["path"]: f for f in server.review(repo.name)["files"]}
    added = server.get(f"{base}/file?path=added.txt").json
    deleted = server.get(f"{base}/file?path=calc.py").json
    image = server.get(f"{base}/file?path=image.bin").json
    unchanged = server.get(f"{base}/file?path=README.md")

    assert {path: (f["status"], f["additions"], f["deletions"], f["binary"]) for path, f in files.items()} == {
        "added.txt": ("A", 2, 0, False),
        "calc.py": ("D", 0, len(g.CALC.splitlines()), False),
        "doc.md": ("M", 6, 1, False),
        "image.bin": ("A", 0, 0, True),
        "notes.txt": ("M", 1, 0, False),
    }
    assert (added["oldText"], added["newText"]) == (None, "first\nsecond\n")
    assert added["hunks"] == [
        {
            "oldStart": 0,
            "oldLines": 0,
            "newStart": 1,
            "newLines": 2,
            "header": "",
            "lines": [{"type": "+", "text": "first", "newNo": 1}, {"type": "+", "text": "second", "newNo": 2}],
        }
    ]
    assert (deleted["oldText"], deleted["newText"]) == (g.CALC, None)
    assert [line["oldNo"] for line in deleted["hunks"][0]["lines"]] == list(range(1, len(g.CALC.splitlines()) + 1))
    assert (image["binary"], image["oldText"], image["newText"], image["hunks"]) == (True, None, None, [])
    assert unchanged.status == 404


def test_review_without_its_branch_still_shows_its_description(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.detach(repo.worktree)
    g.git(repo.root, "branch", "-D", "feature")

    review = server.get(f"/api/reviews/{repo.name}/1")

    assert review.status == 200, review.body
    assert review.json["description"] == g.DESCRIPTION
    assert (review.json["head"], review.json["mergeBase"], review.json["commits"], review.json["files"]) == (None, None, [], [])
    assert server.get(f"/api/reviews/{repo.name}/1/version").json == {
        "id": g.history(repo.root, "refs/coduck/1")[-1],
        "version": g.rev_parse(repo.root, "refs/coduck/1"),
        "head": None,
        "mergeBase": None,
        "drafts": drafts_digest([]),
    }


@pytest.mark.parametrize(
    "path",
    ["/static/../review.py", "/static/%2e%2e/server.py", "/static/vendor/../../cli.py", "/static//etc/passwd", "/static/", "/static/nothing.js"],
)
def test_static_serves_only_page_files(server, path):
    assert server.get(path).status == 404


def test_static_serves_the_page_scripts(server):
    script = server.get("/static/core.js")
    vendored = server.get("/static/vendor/markdown-it.min.js")

    assert script.status == 200
    assert script.headers["Content-Type"] == "text/javascript; charset=utf-8"
    assert b"window.CoDuck" in script.body
    assert vendored.status == 200


def test_every_stylesheet_of_the_page_is_linked():
    """The page's rules are one cascade over several files, in the order index.html links them: a stylesheet that
    is in the folder and not linked would drop its rules without a word."""
    page = Path(serving.__file__).parent / "page"
    linked = re.findall(r'<link rel="stylesheet" href="/static/([^"]+)">', (page / "index.html").read_text())
    own = [name for name in linked if not name.startswith("vendor/")]

    assert sorted(own) == sorted(path.name for path in page.glob("*.css"))
    assert own == [
        *("style.css", "files.css", "threads.css", "dialogs.css", "list.css", "tasks.css", "runs.css"),
        *("shell.css", "ui.css", "lists.css", "board.css", "issue.css", "inbox.css", "projects.css", "products.css", "problems.css", "comments.css"),
    ]


def test_every_module_of_the_page_is_fetched_in_the_first_round():
    """The browser learns of a module only from the file that imports it, a round of requests later, unless the
    document names it: over a forwarded port each round costs a round trip, so index.html names them all."""
    page = Path(serving.__file__).parent / "page"
    named = re.findall(r'<link rel="modulepreload" href="/static/([^"]+)">', (page / "index.html").read_text())

    assert sorted(named) == sorted(path.name for path in page.glob("*.js"))
    assert len(named) == len(set(named))


def test_unknown_review_and_repo_are_not_found(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))

    assert server.get(f"/api/reviews/{repo.name}/2").status == 404
    assert server.get("/api/reviews/elsewhere/1").status == 404
    assert server.get(f"/api/reviews/{repo.name}/one").status == 404
    assert server.delete("/api/repos/elsewhere").status == 404


def test_a_repo_that_is_present_is_not_removed(repo, coduck, server, note, isolated):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    before = isolated.repos_file.read_text()

    removed = server.delete(f"/api/repos/{repo.name}")

    assert removed.status == 409
    assert isolated.repos_file.read_text() == before


def test_a_submodule_is_named_after_its_worktree(coduck, note, isolated, tmp_path):
    library = g.make_repo(tmp_path / "sources", name="library")
    host = g.make_repo(tmp_path / "hosts", name="host")
    g.git(host.worktree, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(library.root), "vendor/lib")
    inside = host.worktree / "vendor" / "lib"
    g.git(inside, "switch", "-q", "-c", "patch")
    g.commit_files(inside, {"notes.txt": "changed\n"}, "Change the notes")

    result = coduck(inside, "open", note("# Change the library's notes\n"))

    assert result.status == 0, result.err
    (registered,) = isolated.repos_file.read_text().splitlines()
    assert Path(registered).parts[-3:] == ("modules", "vendor", "lib")
    assert g.read_review(inside, 1).review["repo"] == "lib"


def test_title_drops_only_the_leading_heading_marks(repo, coduck, note):
    coduck.ok(repo.worktree, "open", note("\n  ## #42 Fix the parser #\n\nBody.\n"))

    assert g.read_review(repo.root, 1).review["title"] == "#42 Fix the parser #"


def test_command_refuses_the_reviewer_name_in_any_case_and_a_description_that_is_not_utf8(repo, coduck, note, tmp_path):
    latin = tmp_path / "latin.md"
    latin.write_bytes("# Café\n".encode("latin-1"))

    as_reviewer = coduck(repo.worktree, "open", note(g.DESCRIPTION), env=git_config(NAMES | {CLIUSER: "eva"}))
    not_utf8 = coduck(repo.worktree, "open", latin)

    assert (as_reviewer.status, not_utf8.status) == (1, 1)
    assert as_reviewer.err.startswith("coduck: ")
    assert not_utf8.err.startswith("coduck: ") and "Traceback" not in not_utf8.err
    assert g.refs(repo.root, "refs/coduck/") == {}


def test_file_view_reads_the_span_the_page_was_given(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    read = server.review(repo.name)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES}, "Drop the fourth note again")
    base = f"/api/reviews/{repo.name}/1/file?path=notes.txt"

    pinned = server.get(f"{base}&mergeBase={read['mergeBase']}&head={read['head']}")
    now = server.get(base)
    half = server.get(f"{base}&head={read['head']}")
    malformed = server.get(f"{base}&mergeBase=main&head={read['head']}")

    assert pinned.status == 200, pinned.body
    assert pinned.json["newText"] == g.NOTES_ON_BRANCH
    assert (now.json["status"], now.json["newText"], now.json["hunks"]) == (None, g.NOTES, [])
    assert (half.status, malformed.status) == (400, 400)


def test_commands_ignore_the_git_variables_a_hook_runs_with(repo, coduck, note, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    hook = {
        "GIT_DIR": str(other.git_dir),
        "GIT_WORK_TREE": str(other.root),
        "GIT_INDEX_FILE": str(other.git_dir / "index"),
        "GIT_COMMON_DIR": str(other.git_dir),
        "GIT_PREFIX": "sub/",
    }

    opened = coduck(repo.worktree, "open", note(g.DESCRIPTION), env=hook)
    described = coduck(repo.worktree, "describe", note("# Described from a hook\n"), env=hook)

    assert (opened.status, described.status) == (0, 0), opened.err + described.err
    assert g.read_review(repo.root, 1).review["branch"] == "feature"
    assert g.read_review(repo.root, 1).description == "# Described from a hook\n"
    assert g.refs(other.root, "refs/coduck/") == {}
    assert g.status(repo.worktree) == ""


def test_open_never_writes_through_a_symbolic_review_ref(repo, coduck, note):
    g.git(repo.root, "symbolic-ref", "refs/coduck/1", "refs/heads/unrelated")

    result = coduck(repo.worktree, "open", note(g.DESCRIPTION))

    assert result.status == 0, result.err
    assert g.rev_parse(repo.root, "refs/heads/unrelated") is None
    assert g.git_run(repo.root, "symbolic-ref", "-q", "refs/coduck/1").returncode == 1
    assert g.read_review(repo.root, 1).review["branch"] == "feature"


def test_review_writes_run_no_hooks(repo, coduck, note, tmp_path):
    marker = tmp_path / "hook-ran"
    hook = repo.git_dir / "hooks" / "reference-transaction"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
    hook.chmod(0o755)

    opened = coduck(repo.worktree, "open", note(g.DESCRIPTION))
    described = coduck(repo.worktree, "describe", note("# Described\n"))

    assert (opened.status, described.status) == (0, 0), opened.err + described.err
    assert not marker.exists()


def test_replacement_objects_change_nothing_a_review_reads_or_writes(repo, coduck, server, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(repo.worktree, "describe", note("# Described once\n"))
    current = g.commit_of(repo.root, "refs/coduck/1")
    g.git(repo.root, "replace", current, f"{current}^")

    read = server.review(repo.name)
    coduck.ok(repo.worktree, "describe", note("# Described twice\n"))

    assert (read["version"], read["description"]) == (current, "# Described once\n")
    assert g.git(repo.root, "cat-file", "commit", "refs/coduck/1").count(f"parent {current}") == 1


def test_file_view_names_one_file_exactly(repo, coduck, server, note):
    g.commit_files(repo.worktree, {"src/a.py": "a = 1\n", "src/b.py": "b = 2\n"}, "Add two modules")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))

    assert server.get(f"/api/reviews/{repo.name}/1/file?path=src").status == 404
    assert server.get(f"/api/reviews/{repo.name}/1/file?path=src/a.py").json["newText"] == "a = 1\n"


def test_file_view_numbers_empty_context_lines_under_any_diff_setting(repo, coduck, server, note):
    g.git(repo.root, "config", "diff.suppressBlankEmpty", "true")
    g.commit_on_main(repo, {"blank.txt": "one\n\nthree\nfour\n"}, "Add a file with an empty line")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {"blank.txt": "ONE\n\nthree\nFOUR\n"}, "Shout the ends")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))

    read = server.review(repo.name)
    (hunk,) = server.get(f"/api/reviews/{repo.name}/1/file?path=blank.txt").json["hunks"]

    assert "\n \n three\n" in coduck_git.patch(repo.git_dir, read["mergeBase"], read["head"], "blank.txt")
    assert [(line["type"], line["text"], line.get("oldNo"), line.get("newNo")) for line in hunk["lines"]] == [
        ("-", "one", 1, None),
        ("+", "ONE", None, 1),
        (" ", "", 2, 2),
        (" ", "three", 3, 3),
        ("-", "four", 4, None),
        ("+", "FOUR", None, 4),
    ]


def test_an_empty_line_inside_a_hunk_is_context_and_the_final_newline_is_no_line():
    (hunk,) = review.parse_hunks("diff header\n@@ -1,2 +1,2 @@\n-a\n+A\n\n")

    assert [(line["type"], line["text"], line.get("oldNo"), line.get("newNo")) for line in hunk["lines"]] == [
        ("-", "a", 1, None),
        ("+", "A", None, 1),
        (" ", "", 2, 2),
    ]


def test_a_commit_subject_with_a_unicode_line_separator_is_one_commit(repo, coduck, server, note):
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Fix\u2028guide")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))

    read = server.get(f"/api/reviews/{repo.name}/1")

    assert read.status == 200, read.body
    assert [c["subject"] for c in read.json["commits"]][-1] == "Fix\u2028guide"


@pytest.mark.parametrize("query", ["path=%00", "path=", "path=doc.md&mergeBase=&head=", "path=doc.md&head="])
def test_file_view_refuses_an_empty_or_nul_query_value(repo, coduck, server, note, query):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))

    assert server.get(f"/api/reviews/{repo.name}/1/file?{query}").status == 400


def raw_request(port: int, head: str, body: bytes = b"", *, half_close: bool = False, timeout: float = 10) -> bytes:
    """Sends a hand made request and returns what the server answers until it closes the connection."""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as conn:
        conn.sendall(head.replace("\n", "\r\n").encode() + b"\r\n" + body)
        if half_close:
            conn.shutdown(socket.SHUT_WR)
        answer = b""
        while chunk := conn.recv(65536):
            answer += chunk
        return answer


def test_a_body_shorter_than_its_length_is_refused_before_the_action(repo, coduck, server, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(other.worktree, "open", note(g.DESCRIPTION))
    shutil.rmtree(other.worktree)
    shutil.rmtree(other.root)
    before = isolated.repos_file.read_text()
    head = f"DELETE /api/repos/other HTTP/1.1\nHost: 127.0.0.1:{server.port}\nX-Coduck: 1\nContent-Length: 10\n"

    answer = raw_request(server.port, head, b"x", half_close=True)

    assert answer.startswith(b"HTTP/1.0 400 ")
    assert isolated.repos_file.read_text() == before


@pytest.mark.parametrize("lengths", [["Content-Length: "], ["Content-Length: 0", "Content-Length: 10"]])
def test_an_empty_or_repeated_content_length_is_refused_before_the_action(repo, coduck, server, note, isolated, tmp_path, lengths):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(other.worktree, "open", note(g.DESCRIPTION))
    shutil.rmtree(other.worktree)
    shutil.rmtree(other.root)
    before = isolated.repos_file.read_text()
    head = "\n".join([f"DELETE /api/repos/other HTTP/1.1\nHost: 127.0.0.1:{server.port}\nX-Coduck: 1", *lengths]) + "\n"

    answer = raw_request(server.port, head, half_close=True)

    assert answer.startswith(b"HTTP/1.0 400 ")
    assert isolated.repos_file.read_text() == before


def test_a_body_over_the_cap_is_refused_without_waiting_for_it(server):
    foreign = "GET /api/reviews HTTP/1.1\nHost: evil.example\nContent-Length: 1000000000\n"
    oversized = f"POST /api/reviews/demo/1/actions HTTP/1.1\nHost: 127.0.0.1:{server.port}\nX-Coduck: 1\nContent-Length: {64 * 1024 * 1024 + 1}\n"

    assert raw_request(server.port, foreign, timeout=5).startswith(b"HTTP/1.0 403 ")
    assert raw_request(server.port, oversized, timeout=5).startswith(b"HTTP/1.0 413 ")


def test_an_idle_connection_is_closed(monkeypatch):
    assert serving.Handler.timeout == 30
    monkeypatch.setattr(serving.Handler, "timeout", 0.5)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serving.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        head = f"DELETE /api/repos/other HTTP/1.1\nHost: 127.0.0.1:{httpd.server_port}\nX-Coduck: 1\nContent-Length: 10\n"
        started = time.monotonic()

        answer = raw_request(httpd.server_port, head, b"x", timeout=10)

        assert answer == b""
        assert time.monotonic() - started < 5
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.parametrize("port", ["65536", "x"])
def test_serve_refuses_a_port_outside_the_range_as_a_usage_error(coduck, tmp_path, port):
    result = coduck(tmp_path, "serve", "-p", port)

    assert result.status == 2
    assert "Traceback" not in result.err


def test_drafts_belong_to_the_review_that_opened_them_not_to_its_name(coduck, server, note, isolated, tmp_path):
    first = g.make_repo(tmp_path / "a")
    coduck.ok(first.worktree, "open", note(g.DESCRIPTION))
    opening = g.history(first.root, "refs/coduck/1")[-1]
    coduck.ok(first.worktree, "describe", note("# A later description\n"))
    isolated.drafts_dir.mkdir(parents=True)
    (isolated.drafts_dir / f"{opening}.json").write_text('[{"id": "d1", "kind": "reply"}, {"id": "d2", "kind": "reply"}]')

    kept = server.reviews()["reviews"]
    shutil.rmtree(first.worktree)
    shutil.rmtree(first.root)
    server.delete(f"/api/repos/{first.name}").expect_ok()
    second = g.make_repo(tmp_path / "b")
    coduck.ok(second.worktree, "open", note("# The second repo's own review\n"))

    assert [(r["repo"], r["number"], r["drafts"]) for r in kept] == [("demo", 1, 2)]
    assert [(r["repo"], r["number"], r["drafts"]) for r in server.reviews()["reviews"]] == [("demo", 1, 0)]


def test_git_push_runs_only_with_the_refs_to_send_named(repo, monkeypatch, tmp_path):
    archive = g.init_bare(tmp_path / "archive.git")
    ran: list[list[str]] = []
    monkeypatch.setattr(coduck_git, "run", lambda args, **_: ran.append(args))

    with pytest.raises(ValueError, match="refs to send named"):
        coduck_git.push(repo.git_dir, str(archive), {})

    assert ran == []


def test_git_push_takes_a_ref_it_reports_nothing_of_for_a_failure(repo, monkeypatch, tmp_path):
    name = "refs/coduck/demo/20261123T090807Z-1-fix-the-guide"
    reported = subprocess.CompletedProcess(["git", "push"], 0, f"To {tmp_path}\nDone\n".encode(), b"")
    monkeypatch.setattr(coduck_git, "run", lambda args, **_: reported)

    with pytest.raises(coduck_git.GitError, match=f"reported nothing of {name}"):
        coduck_git.push(repo.git_dir, str(tmp_path), {name: g.commit_of(repo.root, "main")})
