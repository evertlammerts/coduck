"""Rule 112: the state repository pushes itself to its remote. The remote is the key remote.origin.url of the state
repository's own configuration, the one key CoDuck writes there: coduck state remote set and the routes set it only
after a test push to the URL went through, and coduck state remote remove and the routes take it away. A URL is
refused when it is no single line or the origin of a
product; CoDuck owns no credentials and checks nothing else, and git refuses or takes the rest. The server pushes main, the review refs and the comments refs with git push origin, so that the user's git configuration
applies, never forcing, once when it starts and soon after every change, one push for all that changed. A failed
push is said with git's words and tried again for no reason of its own: by the next change, by Try again, by a new
URL or by a new start; one refused because the remote moved fetches and replays at once, rule 388. Only the server's
sync fetches, into refs/incoming/, rule 386. Every remote is a bare repository or a folder in the test's own
folder, git reaches nothing but paths of this machine, and a git on the path stands in for a remote that hangs."""

import re
import shutil
import time

import pytest

import gitfixtures as g
import remotefixtures as rf
import runfixtures
import statefixtures as sf
import syncfixtures as sync
from remotefixtures import ISSUE, KEY, MAIN, NOT_SET, PROJECT, SLACK, SOON

ISSUE_REF, PROJECT_REF = rf.ISSUE_REF, rf.PROJECT_REF

ORIGIN_WORDS = "an origin is one line without white space or control characters: {!r}"
PRODUCT_WORDS = "{} is the origin of product {}, and nothing of CoDuck's state goes to a product's repository"
DECLINED = "pre-receive hook declined"
NO_REPOSITORY = "does not appear to be a git repository"
MALFORMED = ["x y", "x\ty", "x\ny", "", "x\x07y"]
PRODUCT_ORIGIN = "https://example.test/ada/coduck"
PRODUCT = "3-coducks-own-code"
LOCAL_PRODUCT = "4-a-local-tool"
LONG = "-" * 2
FORCING = {"-f", "-d", LONG + "force", LONG + "mirror", LONG + "all", LONG + "prune", LONG + "delete", LONG + "tags"}
REFSPEC = re.compile(r"[0-9a-f]{40}:refs/(heads/main|coduck/comments/(issues|projects)/[^:]+)")
FETCHING = {"fetch", "pull", "clone", "fetch-pack"}


def unset(store) -> bool:
    return KEY not in rf.config_of(store)


def tried(git: rf.Git) -> list[str]:
    """The git commands that reached for a remote, in their order."""
    return [entry["sub"] for entry in git.calls() if entry["sub"] in ("push", "ls-remote") and entry.get("event", "start") == "start"]


def until_pushes(git: rf.Git, count: int, timeout: float, what: str) -> None:
    rf.until(lambda: len(git.pushes()) >= count, timeout=timeout, what=what)


def serving(coduck, start_server, isolated, tmp_path, note=None, soon: int = 1, **limits):
    """A state repository with its remote set, a git that notes every call, and a server whose first push went
    through: the store, the remote, the git and the server."""
    store = rf.seeded(isolated)
    if note is not None:
        coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Goes with main."))
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=rf.configured())
    git = rf.logging_git(tmp_path)
    server = start_server(git.env, argv=rf.quick(soon=soon, **limits))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    return store, remote, git, server


# ==== the setting


def test_remote_sets_shows_and_takes_away_the_url(coduck, isolated, note, tmp_path):
    store = rf.seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Goes with main."))
    seeded, before = sf.main(store), rf.config_of(store)
    remote, other = rf.bare(tmp_path), rf.bare(tmp_path, "other.git")

    assert sf.outcome(coduck(tmp_path, "state", "remote", "show")) == (0, "no remote\n", "")

    assert sf.outcome(coduck(tmp_path, "state", "remote", "set", remote)) == (0, f"the state repository pushes to {remote}\n", "")
    assert rf.config_of(store) == before | {KEY: str(remote)}
    assert g.git(store, "remote", "-v") == f"origin\t{remote} (fetch)\norigin\t{remote} (push)\n"
    assert rf.refs_of(remote) == rf.pushable(store)
    assert sf.outcome(coduck(tmp_path, "state", "remote", "show")) == (0, f"remote: {remote}\n", "")

    assert sf.outcome(coduck(tmp_path, "state", "remote", "set", other)) == (0, f"the state repository pushes to {other}\n", "")
    assert rf.config_of(store) == before | {KEY: str(other)}
    assert rf.refs_of(other) == rf.pushable(store)

    assert sf.outcome(coduck(tmp_path, "state", "remote", "remove")) == (0, "the state repository has no remote\n", "")
    assert rf.config_of(store) == before
    assert sf.outcome(coduck(tmp_path, "state", "remote", "remove")) == (0, "the state repository has no remote\n", "")
    assert sf.outcome(coduck(tmp_path, "state", "remote", "show")) == (0, "no remote\n", "")
    assert rf.config_of(store) == before
    assert sf.main(store) == seeded


@pytest.mark.parametrize("given", ["remove and a url", "two urls"])
def test_remote_set_takes_one_url_and_remove_none(given, coduck, isolated, tmp_path):
    args = ["remove", tmp_path / "state.git"] if given == "remove and a url" else ["set", tmp_path / "one.git", tmp_path / "two.git"]

    refused = coduck(tmp_path, "state", "remote", *args)

    assert "invalid choice" not in refused.err
    assert (refused.status, refused.out) == (2, "")
    assert refused.err.startswith("usage: coduck")
    assert not sf.state_path(isolated).exists()


@pytest.mark.parametrize("value", MALFORMED)
def test_a_url_with_white_space_or_a_control_character_is_refused(value, coduck, start_server, isolated, tmp_path):
    words = ORIGIN_WORDS.format(value)
    git = rf.logging_git(tmp_path)

    refused = coduck(tmp_path, "state", "remote", "set", value, env=git.env)
    answer = start_server(git.env).put("/api/remote", {"url": value})

    assert sf.outcome(refused) == (1, "", f"coduck: {words}\n")
    assert (answer.status, answer.json) == (400, {"error": words})
    assert not sf.state_path(isolated).exists()
    assert tried(git) == []


def product_forms(tmp_path) -> dict[str, tuple[str, str]]:
    """Each form of a product's origin with the product whose origin it is: of a URL, and of a path of this
    machine."""
    tool = g.init_repo(tmp_path / "origins" / "tool")
    link = tmp_path / "origins" / "tool-link"
    if not link.exists():
        link.symlink_to(tool)
    return {
        "the host in another case": ("https://EXAMPLE.test/ada/coduck", PRODUCT),
        "a closing .git": (f"{PRODUCT_ORIGIN}.git", PRODUCT),
        "a closing slash": (f"{PRODUCT_ORIGIN}/", PRODUCT),
        "a user name": ("https://git@example.test/ada/coduck", PRODUCT),
        "the ssh short form": ("git@example.test:ada/coduck.git", PRODUCT),
        "an ssh address with a port": ("ssh://git@example.test:22/ada/coduck", PRODUCT),
        "the owner and the repository in another case": ("https://example.test/Ada/CoDuck", PRODUCT),
        "the path": (str(tool), LOCAL_PRODUCT),
        "the path with a closing slash": (f"{tool}/", LOCAL_PRODUCT),
        "the path of its git folder": (f"{tool}/.git", LOCAL_PRODUCT),
        "a file address": (f"file://{tool}", LOCAL_PRODUCT),
        "a link to it": (str(link), LOCAL_PRODUCT),
    }


@pytest.mark.parametrize("form", ["the host in another case", "a closing .git", "a closing slash", "a user name", "the ssh short form", "an ssh address with a port", "the owner and the repository in another case", "the path", "the path with a closing slash", "the path of its git folder", "a file address", "a link to it"])
def test_a_remote_that_is_a_products_origin_is_refused(form, coduck, start_server, isolated, tmp_path):
    url, product = product_forms(tmp_path)[form]
    origins = {f"products/{PRODUCT}.md": sf.product("CoDuck's own code", origin=PRODUCT_ORIGIN), f"products/{LOCAL_PRODUCT}.md": sf.product("A local tool", origin=str(tmp_path / "origins" / "tool"))}
    store = rf.seeded(isolated, origins)
    before = rf.config_of(store)
    git = rf.logging_git(tmp_path)
    words = PRODUCT_WORDS.format(url, product)

    refused = coduck(tmp_path, "state", "remote", "set", url, env=git.env)
    answer = start_server(git.env).put("/api/remote", {"url": url})

    assert sf.outcome(refused) == (1, "", f"coduck: {words}\n")
    assert (answer.status, answer.json) == (409, {"error": words})
    assert rf.config_of(store) == before
    assert tried(git) == []


def test_coduck_checks_nothing_else_and_leaves_the_rest_to_git(coduck, isolated, tmp_path):
    store = rf.seeded(isolated, {f"products/{PRODUCT}.md": sf.product("CoDuck's own code", origin=PRODUCT_ORIGIN)})
    work = tmp_path / "work"
    work.mkdir()
    beside = ["https://example.test/ada/coduck-state.git", "https://example.test/eva/coduck", "git@example.test:ada/coduck-state.git", "../no-such-backup.git"]

    refused = [coduck(work, "state", "remote", "set", url, env=rf.configured()) for url in beside]

    assert [(found.status, found.out, found.err.startswith(f"coduck: {NOT_SET}")) for found in refused] == [(1, "", True)] * len(beside)
    assert [found.err for found in refused if "is the origin of product" in found.err or "relative" in found.err] == []
    assert unset(store)


def test_a_store_of_another_format_takes_no_remote(coduck, isolated, tmp_path):
    store = rf.seeded(isolated, format="2\n")
    remote = rf.bare(tmp_path)
    words = f"coduck: the state repository {store} is in format 2, written by a newer CoDuck; this version reads and writes format 1 alone\n"

    refused = [coduck(tmp_path, "state", "remote", "set", remote), coduck(tmp_path, "state", "remote", "show"), coduck(tmp_path, "state", "remote", "remove")]

    assert [sf.outcome(found) for found in refused] == [(1, "", words)] * 3
    assert unset(store)
    assert rf.refs_of(remote) == {}


def test_a_url_with_a_user_name_and_a_password_is_taken_as_git_takes_it(coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    rewritten = rf.configured({f"url.{remote}.insteadOf": rf.PASSWORD_URL})

    set_it = coduck(tmp_path, "state", "remote", "set", rf.PASSWORD_URL, env=rewritten)

    assert sf.outcome(set_it) == (0, f"the state repository pushes to {rf.PASSWORD_URL}\n", "")
    assert rf.config_of(store)[KEY] == rf.PASSWORD_URL
    assert rf.refs_of(remote) == rf.pushable(store)
    assert sf.outcome(coduck(tmp_path, "state", "remote", "show", env=rewritten)) == (0, f"remote: {rf.PASSWORD_URL}\n", "")
    server = start_server(rewritten, argv=rf.quick())
    assert rf.until_view(server, rf.went, SLACK, "the push at the start")["url"] == rf.PASSWORD_URL
    holders = [path for path in isolated.state.rglob("*") if path.is_file() and rf.PASSWORD.encode() in path.read_bytes()]
    assert holders == [store / "config"]


# ==== the test that setting a remote runs


def test_setting_a_remote_pushes_to_it_first_and_writes_the_key_after(coduck, start_server, isolated, note, tmp_path):
    store = rf.seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Goes with main."))
    remote, other = rf.bare(tmp_path), rf.bare(tmp_path, "other.git")
    git = rf.logging_git(tmp_path)

    set_it = coduck(tmp_path, "state", "remote", "set", remote, env=git.env)

    assert sf.outcome(set_it) == (0, f"the state repository pushes to {remote}\n", "")
    assert [(push.repository, sorted(push.refspecs)) for push in git.pushes()] == [(str(remote), sorted(f"{sha}:{ref}" for ref, sha in rf.pushable(store).items()))]
    assert rf.refs_of(remote) == rf.pushable(store)
    server = start_server(git.env, argv=rf.quick(soon=1))
    put = server.put("/api/remote", {"url": str(other)})
    assert put.status == 200, put.body
    assert set(put.json) == {"url", "last", "pending", "fetched", "waiting", "held", "log", "problems"}
    assert (put.json["url"], put.json["pending"]) == (str(other), False)
    assert {key: put.json["last"][key] for key in ("ok", "sent", "refused", "error")} == {"ok": True, "sent": 2, "refused": [], "error": None}
    assert rf.TIME.fullmatch(put.json["last"]["at"])
    assert rf.refs_of(other) == rf.pushable(store)
    assert rf.config_of(store)[KEY] == str(other)


FAILING = ["declines", "gone", "no repository", "hangs"]
GIT_SAYS = {"declines": DECLINED, "gone": NO_REPOSITORY, "no repository": NO_REPOSITORY, "hangs": "within 2 seconds"}


def failing_remote(tmp_path, kind: str):
    path = tmp_path / "remotes" / "failing.git"
    if kind == "declines":
        rf.declining(path)
    elif kind == "no repository":
        path.mkdir(parents=True)
    elif kind == "hangs":
        g.init_bare(path)
    return path


@pytest.mark.parametrize("kind", FAILING)
def test_a_remote_whose_test_fails_is_not_set_and_the_one_before_stays(kind, coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    before = rf.bare(tmp_path, "before.git")
    coduck.ok(tmp_path, "state", "remote", "set", before, env=rf.configured())
    target = failing_remote(tmp_path, kind)
    git = rf.logging_git(tmp_path)
    server = start_server(git.env, argv=rf.quick(soon=1, test=2))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    if kind == "hangs":
        git.hang()

    refused = rf.command(tmp_path, "state", "remote", "set", target, test=2, env=git.env)

    assert (refused.status, refused.out) == (1, "")
    assert refused.err.startswith(f"coduck: {NOT_SET}")
    assert GIT_SAYS[kind] in refused.err
    assert rf.config_of(store)[KEY] == str(before)
    assert rf.refs_of(target) == {}
    answer = server.put("/api/remote", {"url": str(target)})
    assert answer.status == 409, answer.body
    assert answer.json["error"].startswith(NOT_SET) and GIT_SAYS[kind] in answer.json["error"]
    assert rf.config_of(store)[KEY] == str(before)
    assert rf.view(server)["url"] == str(before)
    assert [runfixtures.gone(pid) for pid in git.hung()] == [True] * len(git.hung())


def test_a_state_repository_with_nothing_to_push_is_tested_with_a_look_at_the_remote(coduck, isolated, tmp_path):
    store = sf.state_path(isolated)
    remote, gone = rf.bare(tmp_path), tmp_path / "remotes" / "gone.git"
    git = rf.logging_git(tmp_path)

    refused = coduck(tmp_path, "state", "remote", "set", gone, env=git.env)
    assert (refused.status, refused.err.startswith(f"coduck: {NOT_SET}"), NO_REPOSITORY in refused.err) == (1, True, True)
    assert not store.exists()
    set_it = coduck(tmp_path, "state", "remote", "set", remote, env=git.env)

    assert sf.outcome(set_it) == (0, f"the state repository pushes to {remote}\n", "")
    assert tried(git) == ["ls-remote", "ls-remote"]
    assert rf.config_of(store)[KEY] == str(remote)
    assert rf.refs_of(remote) == {}


def test_setting_the_url_that_is_set_runs_the_test_again(coduck, isolated, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    git = rf.logging_git(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=git.env)
    shutil.rmtree(remote)

    again = coduck(tmp_path, "state", "remote", "set", remote, env=git.env)

    assert (again.status, again.err.startswith(f"coduck: {NOT_SET}"), NO_REPOSITORY in again.err) == (1, True, True)
    assert len(git.pushes()) == 2
    assert rf.config_of(store)[KEY] == str(remote)


# ==== the routes


def test_the_remote_view(coduck, start_server, isolated, note, tmp_path):
    server = start_server(argv=rf.quick(soon=1))
    nothing = server.get("/api/remote")
    assert (nothing.status, rf.of_the_remote(nothing.json)) == (200, rf.NOTHING)
    assert not sf.state_path(isolated).exists()
    store = rf.seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Goes with main."))
    remote = rf.bare(tmp_path)
    files = rf.state_files(isolated)

    put = server.put("/api/remote", {"url": str(remote)})

    assert put.status == 200, put.body
    assert (put.json["url"], put.json["last"]["ok"], put.json["last"]["sent"]) == (str(remote), True, 2)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "One write after the first push")
    one = rf.until_view(server, lambda found: rf.went(found) and found["last"]["sent"] == 1 and not found["pending"], 1 + SLACK, "the push of one write")
    assert set(one) == {"url", "last", "pending", "fetched", "waiting", "held", "log", "problems"}
    assert set(one["last"]) == {"at", "ok", "sent", "refused", "error", "seconds"}
    assert (one["url"], one["last"]["refused"], one["last"]["error"]) == (str(remote), [], None)
    assert rf.refs_of(remote) == rf.pushable(store)

    server.restart()
    again = rf.until_view(server, lambda found: found["last"] is not None, 1 + SLACK, "the push at the start")
    assert {key: again["last"][key] for key in ("ok", "sent", "refused", "error")} == {"ok": True, "sent": 0, "refused": [], "error": None}

    deleted = server.delete("/api/remote")
    assert (deleted.status, rf.of_the_remote(deleted.json)) == (200, rf.NOTHING)
    assert unset(store)
    assert rf.of_the_remote(rf.view(server)) == rf.NOTHING
    assert (server.delete("/api/remote").status, rf.of_the_remote(rf.view(server))) == (200, rf.NOTHING)
    assert rf.state_files(isolated) == files


def test_the_routes_of_the_remote_write_only_with_the_header(start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    remote, other = rf.bare(tmp_path), rf.bare(tmp_path, "other.git")
    server = start_server(argv=rf.quick(soon=1))

    assert server.put("/api/remote", {"url": str(remote)}).status == 200
    refused = [
        server.put("/api/remote", {"url": str(other)}, write_header=False),
        server.delete("/api/remote", write_header=False),
        server.post("/api/remote/push", {}, write_header=False),
    ]

    assert [answer.status for answer in refused] == [403, 403, 403]
    assert rf.config_of(store)[KEY] == str(remote)
    assert rf.refs_of(other) == {}


@pytest.mark.parametrize("given", ["nothing", "a number", "null", "another field", "a list"])
def test_a_remote_is_set_with_a_url_alone(given, server, isolated, tmp_path):
    url = str(tmp_path / "remotes" / "state.git")
    body = {"nothing": {}, "a number": {"url": 5}, "null": {"url": None}, "another field": {"url": url, "branch": "main"}, "a list": [url]}[given]

    answer = server.put("/api/remote", body)

    assert answer.status == 400
    assert set(answer.json) == {"error"}
    assert not sf.state_path(isolated).exists()


def test_try_again_pushes_at_once_without_a_change(coduck, start_server, isolated, tmp_path):
    store, remote, git, server = serving(coduck, start_server, isolated, tmp_path)
    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes")
    rf.until_view(server, rf.failed, 1 + SLACK, "the failed push")
    rf.accepting(remote)
    pushed = len(git.pushes())
    git.hold()

    asked = time.monotonic()
    answer = server.post("/api/remote/push", {})
    took = time.monotonic() - asked

    assert answer.status == 200, answer.body
    assert took < 2
    assert answer.json["pending"] is True
    until_pushes(git, pushed + 1, SLACK, "the push Try again asked for")
    git.release()
    rf.landed(remote, store, SLACK, "the push Try again asked for")
    assert rf.until_view(server, rf.went, SLACK, "its outcome")["pending"] is False


def test_try_again_without_a_remote_is_refused(server, isolated):
    rf.seeded(isolated)

    answer = server.post("/api/remote/push", {})

    assert (answer.status, answer.json) == (409, {"error": "the state repository has no remote to push to"})


# ==== what is pushed, and when


def test_the_server_pushes_main_and_comments_refs_soon_after_a_write(coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    server = start_server()

    server.post("/api/issues", {"title": "Pushed soon after it is written", "product": "1-coduck"}).expect_ok()
    server.new_comment("issues", ISSUE, "Pushed beside main.")

    rf.landed(remote, store, SOON + SLACK, "the push after the server's writes")
    assert set(rf.refs_of(remote)) == {MAIN, ISSUE_REF}


def test_a_write_of_a_command_is_pushed_too(coduck, start_server, isolated, note, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    start_server()

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written by a command")
    coduck.ok(tmp_path, "project", "comment", PROJECT, note("Written by a command too."))
    written = time.monotonic()

    rf.landed(remote, store, SOON + SLACK, "the push of the command's writes")
    assert time.monotonic() - written <= SOON + SLACK
    assert set(rf.refs_of(remote)) == {MAIN, PROJECT_REF}


def test_a_write_of_the_server_is_pushed_at_once(coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    server = start_server(argv=rf.quick(soon=60))
    rf.until_view(server, rf.went, SLACK, "the push at the start")

    server.new_comment("projects", PROJECT, "A write of the server asks for a push.")

    rf.landed(remote, store, SLACK, "the push the write asked for")


def test_only_the_server_pushes_and_the_next_server_pushes_what_came(coduck, start_server, isolated, note, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    git = rf.logging_git(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=git.env)
    set_up = rf.refs_of(remote)

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while no server runs", env=git.env)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Written while no server runs."), env=git.env)

    assert len(git.pushes()) == 1
    assert rf.refs_of(remote) == set_up
    start_server()
    rf.landed(remote, store, SOON + SLACK, "the push of the next server")


def test_a_burst_of_writes_is_one_push(coduck, start_server, isolated, note, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    git = rf.logging_git(tmp_path)
    git.hold()
    started = sf.head(store)
    server = start_server(git.env, argv=rf.quick(soon=1, timeout=30))
    until_pushes(git, 1, SLACK, "the push at the start, held")

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "The first of a burst")
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("The second of a burst."))
    server.new_comment("projects", PROJECT, "The third of a burst, by the server.")
    assert rf.view(server)["pending"] is True
    time.sleep(3)
    assert len(git.pushes()) == 1
    burst = rf.pushable(store)
    git.release()

    rf.landed(remote, store, 1 + SLACK, "the push of the burst")
    time.sleep(3)
    pushes = git.pushes()
    assert len(pushes) == 2
    assert pushes[0].refspecs == [f"{started}:{MAIN}"]
    assert sorted(pushes[1].refspecs) == sorted(f"{sha}:{ref}" for ref, sha in burst.items())
    after = rf.view(server)
    assert (after["pending"], after["last"]["ok"], after["last"]["sent"]) == (False, True, 3)


@pytest.mark.parametrize("setting", ["a push address", "a rewrite"])
def test_the_server_pushes_to_origin_where_git_sends_it(setting, coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    named, elsewhere = rf.bare(tmp_path, "named.git"), rf.bare(tmp_path, "elsewhere.git")
    url = str(named) if setting == "a push address" else "https://example.test/ada/coduck-state.git"
    settings = {"remote.origin.pushurl": str(elsewhere)} if setting == "a push address" else {f"url.{elsewhere}.insteadOf": url}
    git = rf.logging_git(tmp_path, settings)
    coduck.ok(tmp_path, "state", "remote", "set", url, env=git.env)
    set_up = len(git.pushes())

    server = start_server(git.env, argv=rf.quick(soon=1))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    server.new_comment("issues", ISSUE, "Goes where git sends it.")

    rf.landed(elsewhere, store, SLACK, "the push of the comment")
    assert [push.repository for push in git.pushes()[set_up:]] == ["origin"] * (len(git.pushes()) - set_up)
    if setting == "a push address":
        assert ISSUE_REF not in rf.refs_of(named)


def test_no_other_ref_of_the_store_is_pushed(coduck, start_server, isolated, note, tmp_path):
    store = rf.seeded(isolated)
    first = sf.head(store)
    g.git(store, "update-ref", "refs/heads/scratch", g.lone_commit(store, "A branch made by hand"))
    g.git(store, "update-ref", "refs/tags/v1", first)
    g.git(store, "update-ref", "refs/remotes/elsewhere/main", first)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Goes beside main."))
    remote = rf.bare(tmp_path)

    coduck.ok(tmp_path, "state", "remote", "set", remote)
    server = start_server(argv=rf.quick(soon=1))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    server.new_comment("projects", PROJECT, "Goes beside main too.")

    rf.landed(remote, store, SLACK, "the push of the comment")
    assert set(rf.refs_of(remote)) == {MAIN, ISSUE_REF, PROJECT_REF}


# Where versions before 1.0.0 archived a review on the remote with coduck push, which no version writes any more.
ARCHIVED = "refs/coduck/demo/20261201T101500Z-1-words"


def test_the_archives_refs_on_the_remote_are_left_alone(repo, coduck, start_server, isolated, note, tmp_path):
    remote = rf.bare(tmp_path)
    store = rf.seeded(isolated, sf.REVIEWED)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    record = {"format": 7, "reviewers": [], "repo": "demo", "branch": g.BRANCH, "base": "refs/heads/main", "title": "Words", "author": "old-session", "opened": "2026-12-01T10:15:00+00:00", "state": "open"}
    archived = g.review_7(remote, 1, record, "# Words\n")[-1]
    g.git(remote, "update-ref", ARCHIVED, archived, "")
    g.git(remote, "update-ref", "-d", "refs/coduck/1", archived)
    g.git(remote, "update-ref", "refs/heads/elsewhere", g.lone_commit(remote, "A branch of the remote's own"))
    kept = rf.refs_of(remote)

    coduck.ok(tmp_path, "state", "remote", "set", remote)
    server = start_server(argv=rf.quick(soon=1))
    server.new_comment("issues", ISSUE, "Pushed beside the archive.")
    rf.until(lambda: rf.holds(remote, rf.pushable(store)), timeout=SLACK, what="the push of the comment")

    assert set(kept) == {ARCHIVED, "refs/heads/elsewhere"}
    assert g.review_ref(name) in rf.pushable(store)
    assert rf.refs_of(remote) == kept | rf.pushable(store)


# ==== what a failure does


DEAD = ["gone", "no repository", "declines"]


def break_remote(path, kind: str) -> None:
    if kind == "declines":
        rf.declining(path)
        return
    shutil.rmtree(path)
    if kind == "no repository":
        path.mkdir()


def mend_remote(path, kind: str) -> None:
    if kind == "declines":
        rf.accepting(path)
    else:
        if path.exists():
            shutil.rmtree(path)
        g.init_bare(path)


@pytest.mark.parametrize("kind", DEAD)
def test_a_failed_push_is_said_and_the_next_change_pushes_again(kind, coduck, start_server, isolated, note, tmp_path):
    store, remote, git, server = serving(coduck, start_server, isolated, tmp_path)
    break_remote(remote, kind)

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote is away")
    told = rf.until_view(server, rf.failed, 1 + SLACK, "the failed push")
    kept = rf.pushable(store)
    pushed = len(git.pushes())
    time.sleep(4)

    assert (told["url"], told["pending"], told["last"]["sent"]) == (str(remote), False, 0)
    if kind == "declines":
        assert told["last"]["error"] is None
        assert sorted(ref for ref, _ in told["last"]["refused"]) == [MAIN]
        assert [words for _, words in told["last"]["refused"]] == [f"[remote rejected] ({DECLINED})"]
    else:
        assert told["last"]["refused"] == []
        assert NO_REPOSITORY in told["last"]["error"]
    assert len(git.pushes()) == pushed
    assert rf.pushable(store) == kept
    assert rf.view(server) == told

    mend_remote(remote, kind)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Written after the remote came back."))

    rf.landed(remote, store, 1 + SLACK, "the next change, with what the failed push did not bring")
    mended = rf.until_view(server, rf.went, SLACK, "the push that went through")
    assert (mended["pending"], mended["last"]["refused"], mended["last"]["error"]) == (False, [], None)


# An update hook that refuses main alone, as a remote's own rule for one ref does.
DECLINING_MAIN = "#!/bin/sh\nif [ \"$1\" = refs/heads/main ]; then echo 'main takes no pushes here' >&2; exit 1; fi\nexit 0\n"
DECLINED_MAIN = "[remote rejected] (hook declined)"


def pushed_refs(git: rf.Git, since: int) -> list[str]:
    """The refs every push since the one numbered since sent, in their order."""
    return [spec.partition(":")[2] for push in git.pushes()[since:] for spec in push.refspecs]


def never_forced(git: rf.Git) -> None:
    for push in git.pushes():
        assert push.repository == "origin"
        assert [spec for spec in push.refspecs if not REFSPEC.fullmatch(spec)] == []
        assert [arg for arg in push.args if arg in FORCING or arg.startswith(LONG + "force")] == []


def test_nothing_is_forced_and_a_refused_ref_is_named_while_the_others_go(coduck, start_server, isolated, note, tmp_path):
    """Rule 388: a ref the remote's own rule refuses is said with git's words, while the others go, and is sent again
    with the next change, never forced."""
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=rf.configured())
    first = sf.head(store)
    git = rf.logging_git(tmp_path)
    hook = remote / "hooks" / "update"
    hook.write_text(DECLINING_MAIN)
    hook.chmod(0o755)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written before the server started")
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Goes while main is refused."))
    server = start_server(git.env, argv=rf.quick(soon=30))
    told = rf.until_view(server, lambda found: rf.failed(found) and found["last"]["refused"] != [], SLACK, "the refusal")
    ours = g.refs(store)

    assert told["last"]["refused"] == [[MAIN, DECLINED_MAIN]]
    assert (told["last"]["sent"], told["last"]["error"]) == (1, None)
    assert rf.refs_of(remote) == {MAIN: first, ISSUE_REF: ours[ISSUE_REF]}

    server.new_comment("projects", PROJECT, "Goes too, while main is still refused.")
    again = rf.until_view(server, lambda found: rf.failed(found) and found["last"]["sent"] == 1 and PROJECT_REF in rf.refs_of(remote), SLACK, "the next change")

    assert again["last"]["refused"] == [[MAIN, DECLINED_MAIN]]
    assert rf.refs_of(remote)[MAIN] == first
    assert {ref: g.refs(store)[ref] for ref in ours} == ours
    never_forced(git)


def test_a_ref_written_over_here_by_hand_is_named_a_problem_and_never_sent_while_the_others_go(coduck, start_server, isolated, note, tmp_path):
    """Rules 368 and 388: a local ref that a hand wrote over, so that it no longer descends from what the remote holds,
    is a problem the remote's view names; it is never built again or sent, and the others go."""
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=rf.configured())
    first = sf.head(store)
    git = rf.logging_git(tmp_path)
    server = start_server(git.env, argv=rf.quick(soon=30))
    server.post("/api/issues", {"title": "Pushed, then written over by hand", "product": "1-coduck"}).expect_ok()
    rf.landed(remote, store, SLACK, "the push of the issue")
    theirs = sf.head(store)
    pushes = len(git.pushes())
    with g.by_hand():
        rf.commit_on(store, first, "Main written over by hand")

    server.new_comment("issues", ISSUE, "Goes while main is a problem.")
    rf.until_view(server, lambda found: MAIN in [problem["ref"] for problem in found["problems"]] and ISSUE_REF in rf.refs_of(remote), SLACK, "the problem and the comment")
    ours = g.refs(store)
    server.new_comment("projects", PROJECT, "Goes too.")
    rf.until(lambda: PROJECT_REF in rf.refs_of(remote), timeout=SLACK, what="the next change")
    time.sleep(2)

    assert MAIN not in pushed_refs(git, pushes)
    assert (rf.refs_of(remote)[MAIN], g.refs(store)[MAIN]) == (theirs, ours[MAIN])
    assert MAIN in [problem["ref"] for problem in rf.view(server)["problems"]]
    never_forced(git)


def test_a_push_refused_because_the_remote_moved_fetches_replays_and_goes(coduck, start_server, isolated, note, tmp_path):
    """Rule 388: a ref the remote refuses because another hand moved it there is fetched and built again on what the
    remote holds, and goes then, never forced."""
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=rf.configured())
    git = rf.logging_git(tmp_path)
    server = start_server(git.env, argv=rf.quick(soon=30))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    theirs = rf.commit_on(remote, sf.head(store), "Pushed to the remote by hand")

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written after the remote moved on")
    server.new_comment("issues", ISSUE, "Goes beside main.")
    rf.until(lambda: g.is_ancestor(remote, theirs, rf.refs_of(remote)[MAIN]) and rf.refs_of(remote)[MAIN] != theirs and rf.holds(remote, rf.pushable(store)), timeout=SLACK, what="main built again on the remote's and pushed")

    assert [push.code for push in git.pushes() if any(spec.endswith(":" + MAIN) for spec in push.refspecs)][-1] == 0
    assert g.is_ancestor(store, theirs, sf.head(store))
    never_forced(git)


def test_only_the_servers_sync_fetches_and_into_refs_incoming_alone(coduck, start_server, isolated, note, tmp_path):
    """Rule 386: the server's sync fetches origin by the refspecs on its command line into refs/incoming/, where a
    branch of the remote's own stays, never prunes, whatever the settings say, and writes no setting and no
    FETCH_HEAD."""
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    git = rf.logging_git(tmp_path, {"fetch.prune": "true", "remote.origin.prune": "true"})
    server = start_server(git.env, argv=rf.quick(soon=1))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    theirs = rf.commit_on(remote, sf.head(store), "Pushed to the remote by hand")
    g.git(remote, "update-ref", "refs/heads/elsewhere", theirs)

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written after the remote moved on")
    server.new_comment("issues", ISSUE, "Fetched back, built again and pushed.")
    rf.until(lambda: rf.holds(remote, rf.pushable(store)) and g.is_ancestor(store, theirs, sf.head(store)), timeout=SLACK, what="the push after the fetch")
    server.post("/api/remote/push", {}).expect_ok()
    rf.until_view(server, lambda found: found["fetched"] is not None and found["fetched"]["ok"] and not found["pending"], SLACK, "the fetch of Try again")

    calls = git.calls()
    fetches = [call["args"] for call in calls if call["sub"] == "fetch"]
    assert fetches != []
    assert sorted({call["sub"] for call in calls} & FETCHING) == ["fetch"]
    assert [args for args in fetches if args[args.index(LONG) + 1 :] != ["origin", *sync.REFSPECS]] == []
    assert [call["args"] for call in calls if call["sub"] == "remote" and {"update", "prune"} & set(call["args"])] == []
    assert set(g.refs(store)) == {MAIN, ISSUE_REF}
    assert g.refs(store, "refs/incoming/heads/") == {"refs/incoming/heads/main": rf.refs_of(remote)[MAIN], "refs/incoming/heads/elsewhere": theirs}
    assert not (store / "FETCH_HEAD").exists()
    assert [key for key in rf.config_of(store) if key.startswith("remote.")] == [KEY]


def test_a_push_that_hangs_is_stopped_and_not_tried_again_for_its_own_sake(coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    git = rf.logging_git(tmp_path)
    git.hang()
    server = start_server(git.env, argv=rf.quick(soon=1, timeout=3))
    rf.until(lambda: len(git.hung()) >= 2, timeout=SLACK, what="the push hanging with its child")
    hung = git.hung()[:2]

    asked = time.monotonic()
    meanwhile = rf.view(server)
    assert time.monotonic() - asked < 2
    assert (meanwhile["last"], meanwhile["pending"]) == (None, True)
    told = rf.until_view(server, rf.failed, 3 + 10, "the push stopped")
    git.unhang()
    pushed = len(git.pushes())

    assert rf.seconds(told["last"]["at"]) - git.pushes()[0].start >= 3 - 1
    assert (told["last"]["refused"], "did not end within 3 seconds" in told["last"]["error"]) == ([], True)
    assert [runfixtures.gone(pid) for pid in hung] == [True, True]
    time.sleep(3)
    assert len(git.pushes()) == pushed
    server.post("/api/remote/push", {}).expect_ok()
    assert rf.until_view(server, rf.went, SLACK, "the push of Try again")["url"] == str(remote)
    assert len(git.pushes()) == pushed + 1
    assert rf.refs_of(remote) == rf.pushable(store)


def test_the_server_stops_a_push_in_flight_when_it_stops(coduck, start_server, isolated, tmp_path):
    rf.seeded(isolated)
    coduck.ok(tmp_path, "state", "remote", "set", rf.bare(tmp_path))
    git = rf.logging_git(tmp_path)
    git.hang()
    server = start_server(git.env, argv=rf.quick(soon=1, timeout=300))
    rf.until(lambda: len(git.hung()) >= 2, timeout=SLACK, what="the push hanging with its child")
    hung = git.hung()[:2]

    begun = time.monotonic()
    server.stop()

    assert time.monotonic() - begun < 20
    assert [runfixtures.gone(pid) for pid in hung] == [True, True]


def test_nothing_of_a_push_is_left_running_once_its_git_has_ended(coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    git = rf.logging_git(tmp_path)
    git.linger()

    coduck.ok(tmp_path, "state", "remote", "set", remote, env=git.env)
    assert [runfixtures.gone(pid) for pid in git.lingered()] == [True]
    server = start_server(git.env, argv=rf.quick(soon=1))
    rf.until_view(server, rf.went, SLACK, "the push at the start")

    assert len(git.lingered()) == 2
    assert [runfixtures.gone(pid) for pid in git.lingered()] == [True, True]
    assert rf.refs_of(remote) == rf.pushable(store)


def test_a_push_leaves_nothing_in_a_temporary_folder(coduck, start_server, isolated, tmp_path):
    rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    temporary = tmp_path / "server-tmp"
    temporary.mkdir()
    server = start_server(rf.configured() | {"TMPDIR": str(temporary)}, argv=rf.quick(soon=1))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    rf.declining(remote)

    server.new_comment("issues", ISSUE, "Pushed to a remote that takes no pushes.")
    rf.until_view(server, rf.failed, SLACK, "the failed push")

    assert sorted(temporary.iterdir()) == []


def test_a_restart_pushes_again_after_a_failed_push(coduck, start_server, isolated, tmp_path):
    store, remote, _git, server = serving(coduck, start_server, isolated, tmp_path)
    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes")
    rf.until_view(server, rf.failed, 1 + SLACK, "the failed push")
    rf.accepting(remote)

    server.restart()

    rf.landed(remote, store, 1 + SLACK, "the push at the start of the next server")
    fresh = rf.until_view(server, rf.went, SLACK, "the view of the new server")
    assert fresh["pending"] is False


def test_a_new_url_never_shows_the_outcome_of_the_one_before(coduck, start_server, isolated, tmp_path):
    store, remote, git, server = serving(coduck, start_server, isolated, tmp_path)
    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes")
    rf.until_view(server, rf.failed, 1 + SLACK, "the failed push")
    other = rf.bare(tmp_path, "other.git")
    pushed = len(git.pushes())
    git.hold()

    coduck.ok(tmp_path, "state", "remote", "set", other, env=rf.configured())
    until_pushes(git, pushed + 1, 1 + SLACK, "the push of the server to the new URL, held")
    held = [rf.view(server) for _ in range(5)]
    git.release()

    assert [(found["url"], found["last"]) for found in held] == [(str(other), None)] * 5
    told = rf.until_view(server, rf.went, SLACK, "the push to the new URL")
    assert (told["url"], told["pending"]) == (str(other), False)
    assert rf.refs_of(other) == rf.pushable(store)


def test_a_remote_taken_away_is_pushed_to_no_more(coduck, start_server, isolated, tmp_path):
    _store, remote, git, server = serving(coduck, start_server, isolated, tmp_path)

    coduck.ok(tmp_path, "state", "remote", "remove")
    rf.until_view(server, lambda found: rf.of_the_remote(found) == rf.NOTHING, 1 + SLACK, "the view without a remote")
    pushed, kept = len(git.pushes()), rf.refs_of(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written after the remote was taken away")
    server.new_comment("issues", ISSUE, "Goes nowhere.")
    time.sleep(3)

    assert len(git.pushes()) == pushed
    assert rf.refs_of(remote) == kept


def test_a_removal_while_the_pusher_looks_leads_to_no_push(coduck, start_server, isolated, tmp_path):
    _store, remote, git, server = serving(coduck, start_server, isolated, tmp_path)
    git.hold("for-each-ref")
    held = git.held("for-each-ref")

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written just before the remote was taken away")
    rf.until(lambda: git.held("for-each-ref") > held, timeout=1 + SLACK, what="the look of the pusher, held")
    kept = rf.refs_of(remote)
    coduck.ok(tmp_path, "state", "remote", "remove")
    git.release("for-each-ref")
    time.sleep(3)

    assert rf.refs_of(remote) == kept
    assert rf.of_the_remote(rf.view(server)) == rf.NOTHING


def test_a_state_repository_that_cannot_be_read_makes_no_busy_loop(coduck, start_server, isolated, tmp_path):
    store, remote, git, server = serving(coduck, start_server, isolated, tmp_path)
    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes")
    rf.until_view(server, rf.failed, 1 + SLACK, "the failed push")
    sf.hand_commit(store, {"format": "2\n"})
    time.sleep(2)

    before, errors = len(git.calls()), sum(path.stat().st_size for path in server.folder.glob("serve-*.err"))
    time.sleep(4)
    calls = len(git.calls()) - before
    logged = sum(path.stat().st_size for path in server.folder.glob("serve-*.err")) - errors

    assert calls <= 40, f"{calls} git calls in 4 seconds"
    assert logged <= 64 * 1024, f"{logged} bytes of errors in 4 seconds"


def test_the_watch_digests_the_remote(coduck, start_server, isolated, tmp_path):
    git = rf.logging_git(tmp_path)
    server = start_server(git.env, argv=rf.quick(soon=1))
    assert rf.watched(server) is None
    store = rf.seeded(isolated)
    assert rf.watched(server) is None
    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote, env=rf.configured())
    git.hold()

    rf.until(lambda: len(git.pushes()) >= 1, timeout=1 + SLACK, what="the push of the server to the URL, held")
    set_up = rf.watched(server)
    assert rf.HEX16.fullmatch(set_up or "")
    time.sleep(2)
    assert rf.watched(server) == set_up

    git.release()
    rf.until(lambda: rf.watched(server) != set_up, timeout=SLACK, what="the digest after the push ended")
    pushed = rf.watched(server)
    time.sleep(2)
    assert rf.watched(server) == pushed

    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Written while the remote takes no pushes")
    rf.until(lambda: rf.watched(server) not in (set_up, pushed), timeout=1 + SLACK, what="the digest after the push failed")
    failing = rf.watched(server)
    time.sleep(1.2)
    server.post("/api/remote/push", {}).expect_ok()
    rf.until(lambda: rf.watched(server) != failing, timeout=SLACK, what="the digest after Try again failed too")

    coduck.ok(tmp_path, "state", "remote", "remove")
    rf.until(lambda: rf.watched(server) is None, timeout=1 + SLACK, what="the digest without a remote")
    assert store.exists()


def test_the_limits_are_those_of_the_design():
    remote = sf.coduck_module("remote")
    state = sf.coduck_module("state")

    assert (remote.KEY, remote.SOON, remote.TIMEOUT, remote.TEST) == (rf.KEY, rf.SOON, rf.TIMEOUT, rf.TEST)
    assert not hasattr(remote, "PAUSES")
    assert remote.PUSHED[0] == state.MAIN
    assert rf.COMMENTS in remote.PUSHED
