"""Fixtures for the CoDuck tests: an isolated environment, the command runner and a running server."""

from __future__ import annotations

import functools
import http.client
import itertools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.protocols import Validator

import gitfixtures
import statefixtures

# The browser, the page and the seeded states of the tests of the pages for products, projects and issues.
pytest_plugins = ["pagefixtures"]

# How long a test waits for a server to end before it kills it: past the longest a server takes to stop its runs.
STOPPING = 75
# What systemd-run needs to reach the user's own service manager, read before the tests remove it from their
# environment.
USER_MANAGER = {name: os.environ[name] for name in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if name in os.environ}
AGENT = "oracle-agent"
REVIEWER = "Eva"
CLIUSER = "coduck.cliuser"
WEBUSER = "coduck.webuser"
NAMES = {CLIUSER: AGENT, WEBUSER: REVIEWER}


def git_config(settings: Mapping[str, str]) -> dict[str, str]:
    """The environment through which git takes exactly these settings as its own, above every configuration file,
    in place of the ones the tests set."""
    env = {"GIT_CONFIG_COUNT": str(len(settings))}
    for n, (key, value) in enumerate(settings.items()):
        env |= {f"GIT_CONFIG_KEY_{n}": key, f"GIT_CONFIG_VALUE_{n}": value}
    return env


# Playwright finds its browsers through HOME, which the isolated environment replaces.
BROWSERS = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(Path.home() / ".cache" / "ms-playwright")


@dataclass(frozen=True)
class Isolation:
    home: Path
    state: Path

    @property
    def repos_file(self) -> Path:
        return self.state / "coduck" / "repos"

    @property
    def drafts_dir(self) -> Path:
        return self.state / "coduck" / "drafts"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Isolation:
    home = tmp_path / "home"
    home.mkdir()
    state = tmp_path / "state"
    for name in list(os.environ):
        # A forwarded ssh agent can hold git's ssh signing until someone on another machine approves it.
        if name.startswith(("GIT_", "XDG_")) or name in ("SSH_AUTH_SOCK", "SSH_AGENT_PID"):
            monkeypatch.delenv(name)
    for name, value in git_config(NAMES).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", BROWSERS)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Oracle Agent")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "agent@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Oracle Agent")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "agent@example.invalid")
    return Isolation(home=home, state=state)


VERSION = metadata.version("coduck")


def side_trailers(role: str) -> list[str]:
    """The trailers that follow Head and Merge-Base on a review ref commit this package writes: the side that wrote
    it, and the version of the package."""
    return [f"Role: {role}", f"Coduck: {VERSION}"]


SCHEMAS = Path(__file__).resolve().parents[1] / "src" / "coduck" / "schema"
KINDS = ("review", "event", "edit")
# Each kind of stored record that a later format brought, with the format it came with.
LATER_KINDS = {"note": 3, "spec": 5}
# The folder each later kind of record is kept in, one file per record.
FOLDERS = {"notes/": "note", "specs/": "spec"}
# Tests that leave a review in a form no schema allows, to see CoDuck refuse it or pass it over.
INVALID_ON_PURPOSE = {
    "test_a_review_in_a_newer_format_is_refused",
    "test_push_refuses_a_numbered_ref_that_is_no_review",
    "test_push_refuses_a_numbered_ref_whose_record_holds_no_time_or_title",
    "test_push_never_forces_and_lands_the_others",
    "test_migrate_passes_over_a_ref_that_is_no_review",
    "test_a_numbered_ref_under_the_former_name_that_is_no_review_is_passed_over",
    "test_migrate_refuses_a_review_that_states_no_format_it_knows",
}


@functools.cache
def validators(form: int) -> dict[str, Validator] | None:
    """The validators of a format's schemas, or None for a format that has none."""
    folder = SCHEMAS / str(form)
    if not folder.is_dir():
        return None
    return {kind: Draft202012Validator(json.loads((folder / f"{kind}.schema.json").read_text())) for kind in kinds_of(form)}


def kinds_of(form: int) -> tuple[str, ...]:
    """The kinds of stored record that a format has a schema for."""
    return KINDS + tuple(kind for kind, since in LATER_KINDS.items() if form >= since)


def review_problems(git_dir: Path, ref_names: list[str] | None = None) -> list[str]:
    """What makes the review refs of the repo, or the ones named, invalid in their format's schemas, each read at its
    tip. A ref of comments on an issue or a project is no review, and is left to comments_problems."""
    tips = {name: sha for name, sha in (gitfixtures.refs(git_dir, "refs/coduck/") | gitfixtures.refs(git_dir, gitfixtures.FORMER_REFS)).items() if not name.startswith(COMMENTS)}
    return [problem for name in (tips if ref_names is None else ref_names) for problem in commit_problems(git_dir, name, tips[name])]


COMMENTS = "refs/coduck/comments/"
STORED = Path(__file__).resolve().parents[1] / "src" / "coduck" / "stored"
# The kind of thing that each folder of comments refs holds the comments of, as comments.json names it.
COMMENTED = {"issues": "issue", "projects": "project"}
THREAD_FILE = re.compile(r"threads/[0-9a-f]{8}\.jsonl")


@functools.cache
def comment_validators(form: int) -> dict[str, Validator] | None:
    """The validators of the schemas of comments in a format, of comments.json and of one event of a thread's log,
    or None for a format that has none."""
    folder = STORED / "comments" / str(form)
    if not folder.is_dir():
        return None
    return {kind: Draft202012Validator(json.loads((folder / f"{kind}.schema.json").read_text())) for kind in ("comments", "event")}


def comments_problems(git_dir: Path) -> list[str]:
    """What makes the comments refs of the repo invalid, each read at its tip."""
    return [problem for name, tip in gitfixtures.refs(git_dir, COMMENTS).items() for problem in comment_problems(git_dir, name, tip)]


def comment_problems(git_dir: Path, name: str, commit: str) -> list[str]:
    """What makes one commit of the comments ref named name invalid: a file other than comments.json and the logs of
    threads, a comments.json that names another thing than the ref does, and what the schemas of its format refuse
    in comments.json and in every line of every thread's log."""
    files = gitfixtures.tree_files(git_dir, commit)
    if "comments.json" not in files:
        return [f"{name} holds no comments.json"]
    texts = dict(zip(files, gitfixtures.blobs(git_dir, list(files.values())), strict=True))
    record = json.loads(texts["comments.json"])
    form = record.get("format") if isinstance(record, dict) else None
    found = comment_validators(form) if type(form) is int else None
    if found is None:
        return [f"{name} is in format {form}, which has no schemas of comments"]
    folder, _, thing = name.removeprefix(COMMENTS).partition("/")
    problems = [f"{name} holds {path}, which no comments ref holds" for path in files if path != "comments.json" and not THREAD_FILE.fullmatch(path)]
    if (COMMENTED.get(folder), thing) != (record.get("kind"), record.get("name")):
        problems.append(f"{name} holds the comments.json of {record.get('kind')} {record.get('name')}")
    problems += [f"{name} comments.json: {error.message}" for error in found["comments"].iter_errors(record)]
    for path, text in texts.items():
        if THREAD_FILE.fullmatch(path):
            events = [(n, json.loads(line)) for n, line in enumerate(text.split("\n"), start=1) if line.strip()]
            problems += [f"{name} {path} line {n}: {error.message}" for n, event in events for error in found["event"].iter_errors(event)]
    return problems


def commit_problems(git_dir: Path, name: str, commit: str) -> list[str]:
    """What makes one commit of a review, named name in the problems, invalid in its format's schemas: its
    review.json, every line of every thread's log, every edit record, every note and every run specification, each
    read in the format review.json names."""
    files = gitfixtures.tree_files(git_dir, commit)
    if "review.json" not in files:
        return [f"{name} holds no review.json"]
    paths = ["review.json", *(p for p in files if p.startswith(("threads/", *FOLDERS)) or (p.startswith("edits/") and p.endswith(".json")))]
    texts = dict(zip(paths, gitfixtures.blobs(git_dir, [files[p] for p in paths]), strict=True))
    record = json.loads(texts["review.json"])
    form = record.get("format", 1)
    found = validators(form)
    if found is None:
        return [f"{name} is in format {form}, which has no schemas"]
    items = [("review", "review.json", record)]
    for path, text in texts.items():
        if path.startswith("threads/"):
            items += [("event", f"{path} line {n}", json.loads(line)) for n, line in enumerate(text.split("\n"), start=1) if line.strip()]
        elif path.startswith("edits/"):
            items.append(("edit", path, json.loads(text)))
        elif path.startswith(tuple(FOLDERS)):
            items.append((FOLDERS[path[: path.index("/") + 1]], path, json.loads(text)))
    missing = [f"{name} {where} is a {kind}, which format {form} has no schema for" for kind, where, _ in items if kind not in found]
    return missing + [f"{name} {where}: {error.message}" for kind, where, item in items if kind in found for error in found[kind].iter_errors(item)]


def git_dirs(folder: Path) -> list[Path]:
    """Every git directory below the folder, of a repo with a worktree or a bare one."""
    found = []
    for top, dirs, files in os.walk(folder, onerror=lambda error: None):
        here = Path(top)
        if "HEAD" in files and "objects" in dirs and "refs" in dirs:
            found.append(here)
            dirs.clear()
    return found


@pytest.fixture(autouse=True)
def reviews_are_valid(request: pytest.FixtureRequest, tmp_path: Path, isolated: Isolation) -> Iterator[None]:
    """After every test, every review ref left in a repo the test made is valid in its format's schemas, and every ref
    of comments on an issue or a project in the schemas of comments."""
    yield
    if request.node.originalname in INVALID_ON_PURPOSE:
        return
    # The seeded remote holds copies of the state repository's refs, among them one a test damaged by hand and removed.
    checked = [git_dir for git_dir in git_dirs(tmp_path) if git_dir != tmp_path / statefixtures.SEEDED_REMOTE]
    problems = [problem for git_dir in checked for problem in review_problems(git_dir) + comments_problems(git_dir)]
    assert problems == []


def environment(overrides: dict[str, str | None] | None = None) -> dict[str, str]:
    """The current environment with overrides applied; a value of None removes the variable."""
    env = dict(os.environ)
    for name, value in (overrides or {}).items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return env


@pytest.fixture
def repo(tmp_path: Path) -> gitfixtures.Repo:
    return gitfixtures.make_repo(tmp_path / "repos")


@dataclass(frozen=True)
class Apart:
    """A review kept apart from its code: its ref in the store, a bare repository that holds that ref alone, and its
    branch in the repo, the clone, which holds no ref and no object of the review; clone is the clone's resolved git
    directory."""

    repo: gitfixtures.Repo
    store: Path
    clone: Path
    ref: str


@pytest.fixture
def apart(repo: gitfixtures.Repo, coduck: CoDuck, note, tmp_path: Path) -> Apart:
    """Review 1 of the repo's branch, opened by the command and then moved with its objects into a store of its own."""
    coduck.ok(repo.worktree, "open", note(gitfixtures.DESCRIPTION))
    ref = "refs/coduck/1"
    store = gitfixtures.keep_apart(repo.root, tmp_path / "stores" / "reviews.git", ref)
    return Apart(repo, store.resolve(), repo.git_dir.resolve(), ref)


@pytest.fixture
def note(tmp_path: Path):
    """Writes a text to a new file outside every worktree and returns its path."""
    folder = tmp_path / "notes"
    folder.mkdir()
    counter = itertools.count(1)

    def write(text: str) -> Path:
        path = folder / f"note-{next(counter)}.md"
        path.write_text(text)
        return path

    return write


@dataclass(frozen=True)
class Result:
    status: int
    out: str
    err: str


class CoDuck:
    """Runs `python -m coduck` in a directory."""

    def __init__(self) -> None:
        self.spawned: list[subprocess.Popen[str]] = []

    def command(self, *args: object) -> list[str]:
        return [sys.executable, "-m", "coduck", *map(str, args)]

    def __call__(
        self,
        cwd: Path,
        *args: object,
        env: dict[str, str | None] | None = None,
        input: str | None = None,
        timeout: float = 60,
    ) -> Result:
        proc = subprocess.run(
            self.command(*args),
            cwd=cwd,
            env=environment(env),
            input=input,
            stdin=None if input is not None else subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return Result(proc.returncode, proc.stdout, proc.stderr)

    def ok(self, cwd: Path, *args: object, **kwargs) -> Result:
        """Runs an arrange step that must succeed."""
        result = self(cwd, *args, **kwargs)
        assert result.status == 0, f"coduck {' '.join(map(str, args))} exited with {result.status}: {result.err.strip()}"
        return result

    def version(self, cwd: Path, *args: object) -> str:
        """The review's version, which `show` prints on its last line as `version: <sha>`."""
        last = self.ok(cwd, "show", *args).out.rstrip("\n").rsplit("\n", 1)[-1]
        assert last.startswith("version: "), f"show ends with {last!r}, not with the review's version"
        return last.removeprefix("version: ")

    def spawn(self, cwd: Path, *args: object, env: dict[str, str | None] | None = None, stdin=subprocess.DEVNULL) -> subprocess.Popen[str]:
        proc = subprocess.Popen(
            self.command(*args),
            cwd=cwd,
            env=environment(env),
            stdin=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.spawned.append(proc)
        return proc

    def finish(self, proc: subprocess.Popen[str], timeout: float) -> Result:
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
            raise AssertionError(f"CoDuck did not finish within {timeout} seconds: {err.strip()}") from None
        return Result(proc.returncode, out, err)

    def stop_all(self) -> None:
        for proc in self.spawned:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()


@pytest.fixture
def coduck() -> Iterator[CoDuck]:
    runner = CoDuck()
    yield runner
    runner.stop_all()


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes
    headers: dict[str, str]

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def refused(self) -> bool:
        return 400 <= self.status < 500

    @property
    def json(self):
        return json.loads(self.body) if self.body else None

    def expect_ok(self) -> Response:
        """Checks an arrange step that must succeed."""
        if not self.ok:
            raise AssertionError(f"the server answered {self.status}: {self.body!r}")
        return self


NO_HOST = object()


SERVE = [sys.executable, "-m", "coduck", "serve", "-p", "0"]


class Server:
    """A `coduck serve -p 0` process, or another command line that serves as it does, and a small JSON client for
    it."""

    def __init__(self, folder: Path, env: dict[str, str | None] | None = None, argv: list[str] | None = None) -> None:
        self.folder = folder
        self.env = env
        self.argv = SERVE if argv is None else argv
        self.proc: subprocess.Popen[bytes] | None = None
        self.port = 0
        self.first_line = ""
        self.starts = 0
        self.pids: list[int] = []

    def start(self) -> None:
        self.starts += 1
        self.folder.mkdir(parents=True, exist_ok=True)
        out_path = self.folder / f"serve-{self.starts}.out"
        err_path = self.folder / f"serve-{self.starts}.err"
        with out_path.open("wb") as out, err_path.open("wb") as err:
            self.proc = subprocess.Popen(
                self.argv,
                cwd=self.folder,
                env=environment(self.env),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
            )
        deadline = time.monotonic() + 20
        while "\n" not in out_path.read_text():
            if self.proc.poll() is not None:
                raise RuntimeError(f"coduck serve exited with {self.proc.returncode}: {err_path.read_text().strip()}")
            if time.monotonic() > deadline:
                raise RuntimeError("coduck serve printed no first line within 20 seconds")
            time.sleep(0.05)
        self.first_line = out_path.read_text().split("\n", 1)[0]
        match = re.fullmatch(r"listening on http://127\.0\.0\.1:(\d+)/", self.first_line)
        if match is None:
            raise RuntimeError(f"unexpected first line from coduck serve: {self.first_line!r}")
        self.port = int(match.group(1))

    def stop(self) -> None:
        """Asks the server to end, and kills it when it has not ended after a while longer than it may take to stop
        its runs, each with the longest grace period a run has."""
        if self.proc is None or self.proc.poll() is not None:
            return
        self.pids.append(self.proc.pid)
        os.killpg(self.proc.pid, signal.SIGTERM)
        try:
            self.proc.wait(timeout=STOPPING)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()

    def restart(self) -> None:
        self.stop()
        self.start()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def request(
        self,
        method: str,
        path: str,
        body: object = None,
        *,
        host: object = None,
        write_header: bool = True,
        headers: Mapping[str, str] | None = None,
    ) -> Response:
        """Sends one request with the headers given besides its own; host replaces the Host header, NO_HOST leaves it
        out."""
        data = b"" if body is None else json.dumps(body).encode()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            if host is not NO_HOST:
                conn.putheader("Host", f"127.0.0.1:{self.port}" if host is None else str(host))
            if write_header:
                conn.putheader("X-Coduck", "1")
            for name, value in (headers or {}).items():
                conn.putheader(name, value)
            if body is not None:
                conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(len(data)))
            conn.endheaders(data)
            resp = conn.getresponse()
            return Response(resp.status, resp.read(), dict(resp.getheaders()))
        finally:
            conn.close()

    def get(self, path: str, **kwargs) -> Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, body: object = None, **kwargs) -> Response:
        return self.request("POST", path, {} if body is None else body, **kwargs)

    def put(self, path: str, body: object, **kwargs) -> Response:
        return self.request("PUT", path, body, **kwargs)

    def delete(self, path: str, **kwargs) -> Response:
        return self.request("DELETE", path, **kwargs)

    @staticmethod
    def anchor(path: str | None, side: str, lines: tuple[int, int], commit: str) -> dict:
        """An anchor as the API takes it; a path of None anchors on the description."""
        anchor = {"side": side, "startLine": lines[0], "endLine": lines[1], "commit": commit}
        return anchor if path is None else {"path": path, **anchor}

    def reviews(self) -> dict:
        resp = self.get("/api/reviews")
        assert resp.status == 200, resp.body
        return resp.json

    def review(self, repo: str, number: int = 1) -> dict:
        resp = self.get(f"/api/reviews/{repo}/{number}")
        assert resp.status == 200, resp.body
        return resp.json

    def thread(self, repo: str, number: int, thread: str) -> dict:
        found = [t for t in self.review(repo, number)["threads"] if t["id"] == thread]
        assert len(found) == 1, f"thread {thread} is not in review {repo}/{number}"
        return found[0]

    def drafts(self, repo: str, number: int = 1) -> list[dict]:
        return self.review(repo, number)["drafts"]

    def act(self, repo: str, number: int, mode: str, kind: str, **fields) -> Response:
        return self.post(f"/api/reviews/{repo}/{number}/actions", {"mode": mode, "kind": kind, **fields})

    def act_ok(self, repo: str, number: int, mode: str, kind: str, **fields) -> Response:
        """Runs an arrange step that must succeed."""
        return self.act(repo, number, mode, kind, **fields).expect_ok()

    def new_thread(self, repo: str, number: int, *, path: str | None, side: str, lines: tuple[int, int], commit: str, body: str) -> str:
        """Starts a thread in direct mode and returns its id."""
        self.act_ok(repo, number, "direct", "thread", anchor=self.anchor(path, side, lines, commit), body=body)
        found = [
            t["id"]
            for t in self.review(repo, number)["threads"]
            if any(e.get("type") == "message" and e.get("body") == body for e in t["events"])
        ]
        assert len(found) == 1, f"no single thread holds {body!r}"
        return found[0]

    def comments(self, folder: str, name: str) -> dict:
        """The comments on the issue or the project of the name, folder issues or projects, as the server answers
        them."""
        resp = self.get(f"/api/{folder}/{name}/comments")
        assert resp.status == 200, resp.body
        return resp.json

    def comment(self, folder: str, name: str, kind: str, **fields) -> Response:
        """Posts one action on the comments of the issue or the project: a thread, a reply, resolve or reopen."""
        return self.post(f"/api/{folder}/{name}/comments", {"kind": kind, **fields})

    def new_comment(self, folder: str, name: str, body: str, **fields) -> str:
        """Starts a thread on the issue or the project, on lines of its file when the fields hold an anchor, and
        returns its id."""
        return self.comment(folder, name, "thread", body=body, **fields).expect_ok().json["thread"]

    def changes(self, changes: list, **kwargs) -> Response:
        """Posts one change of many things, the changes given in their order, made as one commit or not at all."""
        return self.post("/api/changes", {"changes": changes}, **kwargs)

    def post_all(self, repo: str, number: int, verdict: str, summary: str | None = None, *, needs_input: bool = False) -> Response:
        body: dict = {"verdict": verdict}
        if summary is not None:
            body["summary"] = summary
        if needs_input:
            body["needsInput"] = True
        return self.post(f"/api/reviews/{repo}/{number}/post", body)

    def done(self, repo: str, number: int = 1) -> Response:
        return self.post(f"/api/reviews/{repo}/{number}/done", {})


RIVAL_GIT = """#!{python}
import os
import subprocess
import sys

args = sys.argv[1:]
if "update-ref" in args and not os.path.exists({marker!r}):
    open({marker!r}, "x").close()
    count = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
    rival_name = {{"GIT_CONFIG_COUNT": str(count + 1), f"GIT_CONFIG_KEY_{{count}}": "coduck.cliuser", f"GIT_CONFIG_VALUE_{{count}}": "rival-agent"}}
    env = dict(os.environ, PATH={path!r}, **rival_name)
    subprocess.run([{python!r}, "-m", "coduck", *{rival!r}], cwd={cwd!r}, env=env, stdin=subprocess.DEVNULL, check=True)
os.execv({git!r}, [{git!r}, *args])
"""


def rival_git(tmp_path: Path, cwd: Path, *rival: object) -> tuple[dict[str, str], Path]:
    """A PATH whose git lets a rival coduck command run with the real git just before the first ref update."""
    real = next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
    marker = tmp_path / "rival-ran"
    folder = tmp_path / "rival-bin"
    folder.mkdir()
    wrapper = folder / "git"
    wrapper.write_text(
        RIVAL_GIT.format(
            python=sys.executable,
            marker=str(marker),
            path=os.environ["PATH"],
            rival=[str(arg) for arg in rival],
            cwd=str(cwd),
            git=str(real),
        )
    )
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, marker


@pytest.fixture
def start_server(tmp_path: Path):
    """Starts a server with environment overrides, and the command line given in place of `coduck serve -p 0`;
    every server it starts is stopped after the test."""
    servers: list[Server] = []

    def start(env: dict[str, str | None] | None = None, argv: list[str] | None = None) -> Server:
        server = Server(tmp_path / f"server-{len(servers) + 1}", env, argv)
        servers.append(server)
        server.start()
        return server

    yield start
    for server in servers:
        server.stop()
    left_behind(tmp_path, [pid for server in servers for pid in server.pids])


def left_behind(folder: Path, servers: list[int]) -> None:
    """Ends what a test's servers and their runs left, as when a test failed before a run ended: every process whose
    working folder is in the test's folder, with its process group unless that is the tests' own, and the scopes the
    servers made for their runs."""
    own = os.getpgid(0)
    for entry in Path("/proc").iterdir():
        try:
            pid = int(entry.name)
            working = Path(os.readlink(entry / "cwd"))
        except (ValueError, OSError):
            continue
        if pid != os.getpid() and working.is_relative_to(folder):
            try:
                group = os.getpgid(pid)
                os.killpg(group, signal.SIGKILL) if group != own else os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    systemctl = shutil.which("systemctl")
    if systemctl and servers and "XDG_RUNTIME_DIR" in USER_MANAGER:
        units = [f"coduck-run-{pid}-*" for pid in servers]
        for action in (["kill", "-s", "SIGKILL"], ["reset-failed"]):
            subprocess.run([systemctl, "-" * 2 + "user", *action, *units], env=os.environ | USER_MANAGER, capture_output=True, timeout=30, check=False)


@pytest.fixture
def server(start_server) -> Server:
    return start_server()


@pytest.fixture
def large_store(isolated: Isolation) -> dict[str, str]:
    """A store of the size of a real one, generated the same each time, as the one commit on main of the test's own
    state repository."""
    files = statefixtures.large_store()
    statefixtures.seed(isolated, files)
    return files


@pytest.fixture
def repos_names_server(start_server, tmp_path: Path):
    """Starts a server that reads the web user's name from each repo's own settings; a global user.name that no repo
    of the tests uses lets it start."""

    def start() -> Server:
        user = tmp_path / "server-user.gitconfig"
        user.write_text("[user]\n\tname = Global Name\n")
        return start_server({"GIT_CONFIG_GLOBAL": str(user)} | git_config({CLIUSER: AGENT}))

    return start
