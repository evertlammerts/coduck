"""Stand-ins and helpers for the tests of running code blocks, rules 72 to 76.

The tests run in a home folder of their own, so they see no DuckDB of the machine's. The stand-ins play the parts
of DuckDB's command line program and of uv for the mechanics of a run: what is started, with which environment, in
which folder, within which limits, and how it is stopped. The real DuckDB programs of the machine are found under
the home folder the tests started with, and the tests that use them are skipped when they are not there.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import USER_MANAGER

DOUBLE = "-" * 2
# Read before the tests replace the home folder with one of their own.
REAL_HOME = Path(os.environ.get("HOME", "/nonexistent"))
REAL_VERSIONS = {"1.5.6": "069cc9f9b5", "2.0.1": "8d78114e90"}
# What every real DuckDB a test starts is held to, on this shared machine.
SMALL_SQL = "SET memory_limit='1GB'; SET threads=2;"
SMALL_CONFIG = "config={'memory_limit': '1GB', 'threads': 2}"


def real_duckdb(version: str) -> Path:
    """The installed DuckDB program of a version, or a skip of the test that needs it."""
    path = REAL_HOME / ".duckdb" / "cli" / version / "duckdb"
    if not os.access(path, os.X_OK):
        pytest.skip(f"no DuckDB {version} is installed as {path}")
    return path


def uv_dirs() -> dict[str, str] | None:
    """The uv cache and Python folders of the machine, through which a test runs uv offline on what they hold, or
    None when uv is not on the path."""
    uv = shutil.which("uv")
    if uv is None:
        return None
    found = {}
    for name, args in (("UV_CACHE_DIR", ["cache", "dir"]), ("UV_PYTHON_INSTALL_DIR", ["python", "dir"])):
        proc = subprocess.run([uv, *args], capture_output=True, text=True, env=dict(os.environ, UV_OFFLINE="1"), timeout=30, check=False)
        if proc.returncode != 0:
            return None
        found[name] = proc.stdout.strip()
    return found


REAL_UV = uv_dirs()


def user_scopes() -> dict[str, str]:
    """The environment through which a server reaches the user's service manager for scopes, or a skip of the test
    that needs one."""
    systemd_run = shutil.which("systemd-run")
    if systemd_run is None or "XDG_RUNTIME_DIR" not in USER_MANAGER:
        pytest.skip("no systemd user manager to make scopes in")
    probe = subprocess.run([systemd_run, DOUBLE + "user", DOUBLE + "scope", "-q", DOUBLE + "collect", "true"], env=dict(os.environ, **USER_MANAGER), capture_output=True, timeout=30, check=False)
    if probe.returncode != 0:
        pytest.skip(f"systemd-run cannot make a user scope here: {probe.stderr.decode().strip()}")
    return USER_MANAGER

STANDIN_DUCKDB = """#!{python}
import json
import os
import signal
import subprocess
import sys
import time

VERSION = {version!r}
KNOWS_NO_AGENT = {no_agent!r}
LOG = {log!r}
EXTENSIONS = {extensions!r}
HANG = {hang!r}
SLOW_VERSION = {slow_version!r}
STUBBORN = "import os, signal, sys, time\\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\\nopen(sys.argv[1], 'w').write(str(os.getpid()))\\ntime.sleep(300)"

args = sys.argv[1:]
with open(LOG, "a") as log:
    log.write(json.dumps({{"argv": args, "env": dict(os.environ), "cwd": os.getcwd(), "pid": os.getpid()}}) + "\\n")
if "-help" in args and HANG:
    child = subprocess.Popen(["sleep", "300"])
    with open(HANG, "w") as out:
        out.write(str(child.pid))
    time.sleep(300)
if "-help" in args:
    print("usage: duckdb [OPTIONS] FILENAME [SQL]")
    if KNOWS_NO_AGENT:
        print("  -no-agent   never render output for an AI coding agent")
    sys.exit(0)
if "-no-agent" in args and not KNOWS_NO_AGENT:
    print("Error: unknown option: -no-agent", file=sys.stderr)
    sys.exit(1)
if "-version" in args and SLOW_VERSION:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(300)
if "-version" in args:
    print(f"v{{VERSION}} (Standin) standin")
    sys.exit(0)
echoing = False
for line in sys.stdin:
    line = line.rstrip("\\n")
    if echoing:
        print(line, flush=True)
    if line == ".print":
        print(flush=True)
    elif line == "echo on":
        echoing = True
    elif line.startswith(".print "):
        print(line[len(".print "):], flush=True)
    elif "pragma_version()" in line:
        print(f"redline-version,v{{VERSION}},standin", flush=True)
    elif "duckdb_extensions()" in line:
        for name, version in EXTENSIONS:
            print(f"redline-extension,{{name}},{{version}}", flush=True)
    elif line.startswith("echo "):
        print(line[len("echo "):], flush=True)
    elif line.startswith("complain "):
        print(line[len("complain "):], file=sys.stderr, flush=True)
    elif line.startswith("sleep "):
        time.sleep(float(line[len("sleep "):]))
    elif line.startswith("touch "):
        open(line[len("touch "):], "w").close()
    elif line.startswith("wait for "):
        while not os.path.exists(line[len("wait for "):]):
            time.sleep(0.02)
    elif line.startswith("bytes "):
        sys.stdout.write("x" * int(line[len("bytes "):]))
        sys.stdout.flush()
    elif line == "environment":
        print(json.dumps(dict(os.environ), sort_keys=True), flush=True)
    elif line == "where":
        print(os.getcwd(), flush=True)
    elif line.startswith("spawn "):
        child = subprocess.Popen(["sleep", "300"])
        with open(line[len("spawn "):], "w") as out:
            out.write(str(child.pid))
    elif line.startswith("escape "):
        child = subprocess.Popen(["sleep", "300"], start_new_session=True)
        with open(line[len("escape "):], "w") as out:
            out.write(str(child.pid))
    elif line.startswith("quit "):
        sys.exit(int(line[len("quit "):]))
    elif line.startswith("stubborn "):
        subprocess.Popen([sys.executable, "-c", STUBBORN, line[len("stubborn "):]], start_new_session=True)
    elif line == "close outputs":
        os.close(1)
        os.close(2)
        time.sleep(300)
    elif line == "swallow":
        for rest in sys.stdin:
            pass
    elif line.startswith("swallow until "):
        for rest in sys.stdin:
            if rest.rstrip("\\n") == line[len("swallow until "):]:
                break
"""

STANDIN_UV = """#!{python}
import json
import os
import sys
import time

LOG = {log!r}
PYTHONS = {pythons!r}
RELEASE = {release!r}
INTERPRETER = {interpreter!r}
HOLD = {hold!r}
DOUBLE = "-" * 2

args = sys.argv[1:]
entry = {{"argv": args, "offline": os.environ.get("UV_OFFLINE"), "cwd": os.getcwd()}}
if DOUBLE + "script" in args:
    with open(args[args.index(DOUBLE + "script") + 1]) as script:
        entry["script"] = script.read()
with open(LOG, "a") as log:
    log.write(json.dumps(entry) + "\\n")


def fetch(what):
    print(f"Downloading {{what}}", file=sys.stderr, flush=True)
    while HOLD and not os.path.exists(HOLD):
        time.sleep(0.02)


if args[:2] == ["python", "list"]:
    print(json.dumps([{{"version": v, "implementation": "cpython", "path": f"/opt/python{{v}}/bin/python3"}} for v in PYTHONS]))
elif args[:1] == ["run"] and DOUBLE + "script" in args:
    fetch("the script's packages")
    print(INTERPRETER)
elif args[:1] == ["run"] and DOUBLE + "with" in args:
    fetch("duckdb-cli")
    print(RELEASE)
else:
    print(f"the stand-in uv does not know {{args}}", file=sys.stderr)
    sys.exit(2)
"""

STANDIN_MODULE = '''"""A stand-in for the duckdb package, which says what version it is and starts nothing."""

__version__ = {version!r}
__git_revision__ = "standin"


class _Result:
    def fetchone(self):
        return ("v" + __version__, "standin")


class _Connection:
    def execute(self, query):
        return _Result()

    def close(self):
        pass


def connect(*args, **kwargs):
    return _Connection()
'''


def executable(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


def standin_duckdb(path: Path, version: str = "9.9.9", *, no_agent: bool = True, extensions: tuple = (), hang: Path | None = None, slow_version: bool = False) -> Path:
    """A stand-in DuckDB program at path that reports version, knows -no-agent or not, and logs every start to the
    file named path.log. With hang, asked for its help it starts a child, writes the child's pid to hang and waits;
    with slow_version, asked for its version it waits and does not end when asked to."""
    text = STANDIN_DUCKDB.format(python=sys.executable, version=version, no_agent=no_agent, log=str(path) + ".log", extensions=list(extensions), hang=str(hang or ""), slow_version=slow_version)
    return executable(path, text)


def starts(program: Path) -> list[dict]:
    """Every start of a stand-in program, oldest first."""
    log = Path(str(program) + ".log")
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def standin_uv(folder: Path, *, pythons: tuple[str, ...] = ("3.13.1", "3.12.8"), release: Path | None = None, interpreter: Path | None = None, hold: Path | None = None) -> Path:
    """A folder holding a stand-in uv, which logs each call to uv.log beside it. Its fetch names the release program
    or the interpreter given, after waiting for the file hold, when one is given, to exist."""
    text = STANDIN_UV.format(python=sys.executable, log=str(folder / "uv.log"), pythons=list(pythons), release=str(release or ""), interpreter=str(interpreter or ""), hold=str(hold or ""))
    executable(folder / "uv", text)
    return folder


def uv_calls(folder: Path) -> list[dict]:
    log = folder / "uv.log"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def make_venv(path: Path, *, duckdb: str | None = None, packages: dict[str, str] | None = None, before: str = "") -> Path:
    """A virtual environment at path without pip, made from the interpreter the tests run in, with a stand-in duckdb
    package of the version given, whose import first runs the code before, and tiny packages of the names and
    versions given, each with its metadata."""
    subprocess.run([sys.executable, "-m", "venv", DOUBLE + "without-pip", str(path)], check=True, capture_output=True, timeout=60)
    (site,) = path.glob("lib/python*/site-packages")
    if duckdb is not None:
        (site / "duckdb").mkdir()
        (site / "duckdb" / "__init__.py").write_text(before + STANDIN_MODULE.format(version=duckdb))
        dist_info(site, "duckdb", duckdb, "duckdb")
    for name, version in (packages or {}).items():
        (site / name).mkdir()
        (site / name / "__init__.py").write_text(f"__version__ = {version!r}\n")
        dist_info(site, name, version, name)
    return path


def dist_info(site: Path, name: str, version: str, module: str) -> None:
    info = site / f"{name}-{version}.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n")
    (info / "top_level.txt").write_text(f"{module}\n")
    (info / "RECORD").write_text(f"{module}/__init__.py,,\n{info.name}/METADATA,,\n")


def bin_with(folder: Path, *names: str) -> Path:
    """A folder holding links to the machine's programs of the names given, for a path that holds only those."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        found = shutil.which(name)
        assert found, f"{name} is not on the path"
        (folder / name).symlink_to(found)
    return folder


def run_environment(tmp_path: Path, *, path: tuple[Path, ...] = (), settings: dict[str, str] | None = None, **extra: str | None) -> dict[str, str | None]:
    """The environment overrides of a server that runs code: a temporary folder of the test's own, the folders given
    ahead of the path, and git settings above every configuration file."""
    temporary = tmp_path / "tmp"
    temporary.mkdir(exist_ok=True)
    found: dict[str, str | None] = {"TMPDIR": str(temporary)}
    if path:
        found["PATH"] = os.pathsep.join([*map(str, path), os.environ["PATH"]])
    if settings:
        count = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
        found["GIT_CONFIG_COUNT"] = str(count + len(settings))
        for n, (key, value) in enumerate(settings.items(), start=count):
            found[f"GIT_CONFIG_KEY_{n}"] = key
            found[f"GIT_CONFIG_VALUE_{n}"] = value
    return found | extra


def state() -> Path:
    """The state folder of the test's servers, which the isolated environment names."""
    return Path(os.environ["XDG_STATE_HOME"]) / "redline"


def runs_root() -> Path:
    """The folder under which the test's servers keep the folders of their runs."""
    return state() / "runs"


def keyed() -> dict[str, str]:
    """The header that every request about runs carries: the key the first server made."""
    return {"X-Redline-Key": (state() / "key").read_text().strip()}


def start_run(server, repo, kind: str, parts: list[str], on: dict, *, file: str | None = None, number: int = 1):
    return server.post(f"/api/reviews/{repo.name}/{number}/runs", {"kind": kind, "file": file, "parts": parts, "on": on}, headers=keyed())


def stop(server, run: str):
    return server.delete(f"/api/runs/{run}", headers=keyed())


def started(server, repo, kind: str, parts: list[str], on: dict, *, file: str | None = None, number: int = 1) -> str:
    """The id of a run that the server took."""
    return start_run(server, repo, kind, parts, on, file=file, number=number).expect_ok().json["run"]


def view(server, run: str) -> dict:
    found = server.get(f"/api/runs/{run}", headers=keyed())
    assert found.status == 200, found.body
    return found.json


def until(server, run: str, check, timeout: float = 30) -> dict:
    """The run's view once check holds for it."""
    deadline = time.monotonic() + timeout
    while True:
        found = view(server, run)
        if check(found):
            return found
        if time.monotonic() > deadline:
            raise AssertionError(f"run {run} did not get there within {timeout} seconds: {found}")
        time.sleep(0.05)


def finished(server, run: str, timeout: float = 30) -> dict:
    return until(server, run, lambda found: found["phase"] == "done", timeout)


def ran(server, repo, kind: str, parts: list[str], on: dict, *, file: str | None = None, number: int = 1, timeout: float = 30) -> dict:
    """The final view of a run that the server took and ended."""
    return finished(server, started(server, repo, kind, parts, on, file=file, number=number), timeout)


def texts(found: dict) -> list[str]:
    return [part["text"] for part in found["parts"]]


def headers(found: dict) -> list[dict]:
    return [part["header"] for part in found["parts"]]


def alive(pid: int) -> bool:
    """Whether a process of the pid runs, a zombie that waits for its parent counting as gone."""
    try:
        status = Path(f"/proc/{pid}/stat").read_text()
    except FileNotFoundError:
        return False
    return status.rpartition(")")[2].split()[0] != "Z"


def gone(pid: int, timeout: float = 10) -> bool:
    deadline = time.monotonic() + timeout
    while alive(pid):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True
