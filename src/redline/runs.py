"""Running the code blocks of a review, rules 72 to 76: what a block can run on, and the runs the server keeps in its
memory while they prepare, run and end.

A run is started only by an explicit request, and only its preparing reaches the network, through uv. It runs in a
folder of its own under the server's folder of runs, which a lock file beside it marks as the server's for as long
as the server lives, so that the next server to start removes what a killed one left. A run holds a thread of its
own; requests read its state under its lock, and a stop is a flag that its thread acts on.
"""

from __future__ import annotations

import csv
import fcntl
import functools
import json
import logging
import os
import re
import resource
import secrets
import selectors
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

from redline import git, review

LOG = logging.getLogger("redline")
LONG = "-" * 2
KINDS = ("sql", "python")
SOURCES = {"sql": {"installed": {"version"}, "release": {"version"}, "build": {"build"}}, "python": {"venv": set(), "spec": {"spec"}}}
# The versions of DuckDB's command line program on PyPI, as the package duckdb-cli, from 1.5.0 on.
RELEASES = ("1.5.0", "1.5.1", "1.5.2", "1.5.3", "1.5.4", "1.5.5", "1.5.6", "2.0.0", "2.0.1")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
FILE_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
SECONDS_SETTING = "redline.runseconds"
MEMORY_SETTING = "redline.runmemory"
DEFAULT_SECONDS = 60
DEFAULT_MEMORY = "4G"
MOST_SECONDS = 86_400
MEMORY = re.compile(r"([0-9]{1,12})([KMGT]?)B?", re.IGNORECASE)
MOST_RUNS = 2
MOST_PARTS = 100
MOST_CODE = 1024 * 1024
KEPT = 64 * 1024
GRACE = 5
BUILD_GRACE = 30
# After the last kill, how long a run still reads what processes outside its group may hold open.
DRAIN = 2
# A scope's CPU quota, from which DuckDB takes its number of threads as it takes its memory from the memory limit.
CPUS = 4
# How long the view of a run that ended stays for the page to read.
KEEP = 600
DRIVER = Path(__file__).with_name("driver.py")
# What the driver measures, and how it says a part ended.
HEADER = ("python", "duckdb", "packages")
ENDS = ("ok", "raised", "compile", "exit")
CLEAN = {"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
FINDER = """import importlib.metadata as metadata
for item in metadata.distribution("duckdb-cli").files or []:
    path = item.locate().resolve()
    # From 1.5.0 the package's bin/duckdb is a Python launcher around the program itself.
    if item.name == "duckdb" and path.is_file() and path.open("rb").read(2) != b"#!":
        print(path)
        break
"""
IMPORT_FIRST = "import importlib.util\nif importlib.util.find_spec('duckdb') is not None:\n    import duckdb\n"
MEASURE = """.output
.mode csv
.headers off
select 'redline-version', library_version, source_id from pragma_version();
select 'redline-extension', extension_name, extension_version from duckdb_extensions() where loaded and install_mode <> 'STATICALLY_LINKED' order by extension_name;
"""
PYTHON_VERSION = "import platform; print(platform.python_version())"


class Failed(review.Refused):
    """A run that could not be prepared or started; the message says why."""


class Stopped(Exception):
    """A run stopped while it prepared."""


def home_programs() -> Path:
    return Path.home() / ".duckdb" / "cli"


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def is_program(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def installed() -> list[dict]:
    """Every DuckDB program installed as ~/.duckdb/cli/VERSION/duckdb, the oldest first."""
    folder = home_programs()
    found = [entry.name for entry in folder.iterdir() if VERSION.fullmatch(entry.name) and is_program(entry / "duckdb")] if folder.is_dir() else []
    return [{"version": version, "path": str(folder / version / "duckdb")} for version in sorted(found, key=version_key)]


def builds(worktree: Path | None) -> list[dict]:
    """Every DuckDB program built in a folder of the worktree's build folder, by the folder's name."""
    if worktree is None:
        return []
    return [{"build": path.parent.name, "path": str(path)} for path in sorted((worktree / "build").glob("*/duckdb")) if is_program(path)]


def venv_of(worktree: Path | None) -> dict | None:
    """The worktree's .venv, when it has an interpreter: its Python's version and the duckdb it holds, read from
    their files without starting either, and whether that duckdb is an editable install, whose import may build."""
    if worktree is None or not is_program(worktree / ".venv" / "bin" / "python"):
        return None
    folder = worktree / ".venv"
    try:
        lines = (folder / "pyvenv.cfg").read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    config = {key.strip(): value.strip() for key, _, value in (line.partition("=") for line in lines)}
    found: dict = {"path": str(folder), "python": config.get("version_info") or config.get("version"), "duckdb": None, "editable": False}
    for info in sorted(folder.glob("lib/python*/site-packages/duckdb-*.dist-info")):
        try:
            metadata = (info / "METADATA").read_text(encoding="utf-8", errors="replace")
            found["duckdb"] = next((line.partition(":")[2].strip() for line in metadata.splitlines() if line.startswith("Version:")), None)
            found["editable"] = bool(json.loads((info / "direct_url.json").read_text(encoding="utf-8")).get("dir_info", {}).get("editable")) if (info / "direct_url.json").exists() else False
        except (OSError, ValueError, AttributeError):
            pass
    return found


def pythons(uv: str | None) -> list[dict]:
    """The Python versions uv has on the machine, asked of uv with the network off, each version and
    implementation once."""
    if uv is None:
        return []
    try:
        proc = subprocess.run([uv, "python", "list", LONG + "only-installed", LONG + "output-format", "json"], env=os.environ | {"UV_OFFLINE": "1"}, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)
        listed = json.loads(proc.stdout) if proc.returncode == 0 else []
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return []
    found: list[dict] = []
    for entry in listed if isinstance(listed, list) else []:
        item = {"version": entry.get("version"), "implementation": entry.get("implementation")} if isinstance(entry, dict) else None
        if item is not None and all(isinstance(value, str) for value in item.values()) and item not in found:
            found.append(item)
    return found


def runtimes(name: str, number: int) -> dict:
    """What a block of review number can run on, rule 72, found without starting any program that fetches: uv is
    asked only which Pythons it has, with the network off."""
    git_dir = review.find_repo(name)
    current = review.load(git_dir, number)
    worktree = git.worktree_of(git_dir, current.review["branch"])
    uv = shutil.which("uv")
    return {
        "worktree": None if worktree is None else str(worktree),
        "uv": uv is not None,
        "sql": {"installed": installed(), "releases": list(RELEASES), "builds": builds(worktree)},
        "python": {"venv": venv_of(worktree), "pythons": pythons(uv), "specs": review.specs_of(git_dir, number, current.files)},
    }


@dataclass(frozen=True)
class Limits:
    """What holds a run, rule 75: the seconds of its running phase, its memory as the setting gives it and in bytes,
    and whether a scope of the user's own holds them."""

    seconds: int
    memory: str
    bytes: int
    scope: bool


@functools.cache
def scopes() -> bool:
    """Whether systemd-run can make a scope of the user's own here, asked once."""
    systemd_run = shutil.which("systemd-run")
    if systemd_run is None:
        return False
    try:
        proc = subprocess.run([systemd_run, LONG + "user", LONG + "scope", "-q", LONG + "collect", "true"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def limits_of(git_dir: Path) -> Limits:
    """The limits that the settings redline.runseconds and redline.runmemory give a run in the repo, refused when a
    setting holds no such value."""
    found = git.settings([SECONDS_SETTING, MEMORY_SETTING], git_dir=git_dir)
    seconds = found.get(SECONDS_SETTING, str(DEFAULT_SECONDS))
    if not (seconds.isascii() and seconds.isdigit() and 0 < int(seconds) <= MOST_SECONDS):
        raise review.Refused(f"{SECONDS_SETTING} is {seconds!r}, and it must be a whole number of seconds from 1 to {MOST_SECONDS}")
    memory = found.get(MEMORY_SETTING, DEFAULT_MEMORY)
    size = MEMORY.fullmatch(memory)
    if size is None or int(size[1]) == 0:
        raise review.Refused(f"{MEMORY_SETTING} is {memory!r}, and it must be a size such as 4G, 512M or 2048K")
    return Limits(int(seconds), memory, int(size[1]) * 1024 ** " KMGT".index(size[2].upper() or " "), scopes())


@dataclass(frozen=True)
class Target:
    """What a run runs on: its kind and source, the program to start, None for a release or a specification that uv
    must fetch first, the version to fetch, the specification, and the worktree of the review's branch."""

    kind: str
    source: str
    program: Path | None
    version: str | None = None
    spec: dict | None = None


def request_of(data: dict) -> tuple[str, str | None, list[str], dict]:
    """The kind, the file's name, the parts and what to run on that a request for a run gives, rule 74."""
    if set(data) != {"kind", "file", "parts", "on"}:
        raise review.Malformed("a run takes its kind, sql or python, its file's name or null, its parts and what it runs on")
    kind, file, parts, on = data["kind"], data["file"], data["parts"], data["on"]
    if kind not in KINDS:
        raise review.Malformed("a run's kind is sql or python")
    if file is not None and (not isinstance(file, str) or not FILE_NAME.fullmatch(file) or not file.strip(".")):
        raise review.Malformed("a run's file is null or a name of letters, digits, dots, hyphens and underscores, at most 64 characters")
    if not isinstance(parts, list) or not 0 < len(parts) <= MOST_PARTS or not all(isinstance(part, str) and "\0" not in part for part in parts) or sum(map(len, parts)) > MOST_CODE:
        raise review.Malformed(f"a run's parts are 1 to {MOST_PARTS} texts without NUL, of at most {MOST_CODE} characters together")
    if not isinstance(on, dict):
        raise review.Malformed("a run names what it runs on as an object with its source")
    return kind, file, parts, on


def target_of(git_dir: Path, number: int, current: review.Snapshot, kind: str, on: dict) -> Target:
    """What on names for a run of the kind, found where rule 72 finds it; refused when it is not there."""
    source = on.get("source")
    if not isinstance(source, str) or source not in SOURCES[kind] or set(on) != {"source", *SOURCES[kind][source]}:
        choices = "; ".join(f"{name} with {', '.join(sorted(taken)) or 'nothing more'}" for name, taken in SOURCES[kind].items())
        raise review.Malformed(f"a {kind} run runs on one of these sources: {choices}")
    branch = current.review["branch"]
    if source in ("installed", "release"):
        version = on["version"]
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise review.Malformed("a DuckDB version is MAJOR.MINOR.PATCH, such as 1.5.6")
        if source == "release":
            if shutil.which("uv") is None:
                raise review.Refused(f"DuckDB {version} is fetched through uv, which is not on the server's path")
            return Target(kind, source, None, version=version)
        program = home_programs() / version / "duckdb"
        if not is_program(program):
            raise review.NotFound(f"no DuckDB {version} is installed as {program}")
        return Target(kind, source, program)
    if source == "spec":
        sid = on["spec"]
        if not isinstance(sid, str) or not review.ID.fullmatch(sid):
            raise review.Malformed("a run specification is named by its id")
        spec = review.spec_record(git_dir, number, current.files, sid)
        if shutil.which("uv") is None:
            raise review.Refused("a run specification runs through uv, which is not on the server's path")
        return Target(kind, source, None, spec=spec)
    worktree = git.worktree_of(git_dir, branch)
    if source == "build":
        name = on["build"]
        if not isinstance(name, str) or not name.strip(".") or "/" in name or "\0" in name:
            raise review.Malformed("a build is named by its folder under build/")
        program = None if worktree is None else worktree / "build" / name / "duckdb"
        if program is None or not is_program(program):
            raise review.NotFound(f"the worktree of branch {branch} has no DuckDB built in build/{name}")
        return Target(kind, source, program)
    program = None if worktree is None else worktree / ".venv" / "bin" / "python"
    if program is None or not is_program(program):
        raise review.NotFound(f"branch {branch} is checked out in no worktree with a .venv")
    return Target(kind, source, program)


def small_environment() -> dict[str, str]:
    """The environment of a script, rule 75: the home folder, the path and a UTF-8 locale, so that nothing of the
    server's surroundings changes what a program prints."""
    return {"HOME": str(Path.home()), "PATH": os.environ.get("PATH", os.defpath)} | CLEAN


def exit_text(status: int) -> str:
    if status >= 0:
        return str(status)
    try:
        return f"killed by {signal.Signals(-status).name}"
    except ValueError:
        return f"killed by signal {-status}"


def whole(data: bytes) -> bytes:
    """The bytes without a UTF-8 character that the end cuts in two."""
    for back in range(1, min(4, len(data)) + 1):
        byte = data[-back]
        if byte < 0x80:
            return data
        if byte >= 0xC0:
            width = 2 if byte < 0xE0 else 3 if byte < 0xF0 else 4
            return data if back >= width else data[:-back]
    return data


@dataclass
class Part:
    """What one part of a run printed, the first 64 KiB kept and the rest counted, and how it ended."""

    kept: bytearray = field(default_factory=bytearray)
    dropped: int = 0
    done: bool = False
    ran: bool = False
    joined: int | None = None
    exit: str | None = None
    stopped: str | None = None

    def add(self, data: bytes) -> None:
        room = max(0, KEPT - len(self.kept))
        self.kept += data[:room]
        self.dropped += max(0, len(data) - room)

    def shown(self, ended: bool) -> tuple[str, int]:
        """The part's text and how many bytes it dropped; at the end, the text says so of dropped bytes, and of a
        part whose output is under an earlier part's."""
        if self.joined is not None:
            return f"[its output could not be told apart from that of part {self.joined}, where it is shown]\n", 0
        kept = whole(bytes(self.kept)) if self.dropped else bytes(self.kept)
        dropped = self.dropped + len(self.kept) - len(kept)
        text = kept.decode("utf-8", "replace")
        if ended and dropped:
            text += ("\n" if text and not text.endswith("\n") else "") + f"[{dropped} more bytes were dropped: a part keeps {KEPT // 1024} KiB of output]\n"
        return text, dropped


class Run:
    """One run of a script, from its request to its end, rule 74. Its thread changes it and requests read it, each
    under its lock."""

    def __init__(self, rid: str, where: dict, kind: str, file: str | None, parts: list[str], on: dict, target: Target, limits: Limits) -> None:
        self.id = rid
        self.where = where
        self.kind = kind
        self.file = file
        self.code = parts
        self.on = on
        self.target = target
        self.limits = limits
        self.lock = threading.Lock()
        self.asked = threading.Event()
        self.phase = "preparing"
        self.preparing: str | None = None
        self.prepared = bytearray()
        self.parts = [Part() for _ in parts]
        self.began: float | None = None
        self.halted: float | None = None
        self.ended: float | None = None
        self.outcome: str | None = None
        self.error: str | None = None
        self.configuration: dict[str, str] = {}
        self.grace = GRACE
        self.unit: str | None = None
        self.thread: threading.Thread | None = None

    def going(self) -> bool:
        return self.phase != "done"

    def view(self) -> dict:
        with self.lock:
            ended = self.phase == "done"
            parts = []
            for part in self.parts:
                text, dropped = part.shown(ended)
                parts.append({"text": text, "dropped": dropped, "done": part.done or ended, "ran": part.ran, "joined": part.joined, "header": self.header(part) if ended else None})
            seconds = None if self.began is None else round((self.ended or time.monotonic()) - self.began, 1)
            return {
                "id": self.id,
                "review": self.where,
                "kind": self.kind,
                "file": self.file,
                "on": self.on,
                "phase": self.phase,
                "preparing": self.preparing,
                "prepareText": whole(bytes(self.prepared)).decode("utf-8", "replace"),
                "stopping": self.asked.is_set() and not ended,
                "seconds": seconds,
                "outcome": self.outcome,
                "error": self.error,
                "configuration": dict(self.configuration),
                "limits": {"seconds": self.limits.seconds, "memory": self.limits.memory, "scope": self.limits.scope},
                "parts": parts,
            }

    def header(self, part: Part) -> dict[str, str]:
        """The header fields of rule 71 for the part's output: what the run measured, then how the part ended."""
        return dict(self.configuration) | ({"exit": part.exit} if part.exit else {}) | ({"stopped": part.stopped} if part.stopped else {})

    def stop(self) -> dict:
        self.asked.set()
        return self.view()

    def measured(self, found: dict[str, str]) -> None:
        with self.lock:
            self.configuration |= found

    def show_prepared(self, data: bytes) -> None:
        with self.lock:
            self.prepared = (self.prepared + data)[-KEPT:]

    def output(self, n: int, data: bytes) -> None:
        with self.lock:
            self.parts[n].add(data)
            self.parts[n].ran = True

    def start(self, argv: list[str], *, cwd: Path, limited: bool, **streams) -> subprocess.Popen:
        """Starts a program in a process group of its own: a script with the small environment and, where systemd can,
        in a scope of the user's own that holds the limits; a step of preparing with the server's own environment, so
        that uv and a build find their settings."""
        env = dict(os.environ)
        if limited:
            env = small_environment()
            if self.limits.scope:
                self.unit = f"redline-run-{self.id}"
                properties = [f"MemoryMax={self.limits.bytes}", "MemorySwapMax=0", f"CPUQuota={CPUS * 100}%", f"RuntimeMaxSec={self.limits.seconds + 2 * BUILD_GRACE}"]
                scope = [shutil.which("systemd-run") or "systemd-run", LONG + "user", LONG + "scope", "-q", LONG + "collect", "-u", self.unit]
                argv = [*scope, *(item for name in properties for item in ("-p", name)), shutil.which("env") or "/usr/bin/env", "-i", *(f"{k}={v}" for k, v in env.items()), *argv]
                env = dict(os.environ)
        return subprocess.Popen(argv, cwd=cwd, env=env, start_new_session=True, **streams)

    def pump(self, proc: subprocess.Popen, readers: dict[int, Callable[[bytes], None]], deadline: float | None) -> str | None:
        """Reads the process's streams as they come until each ends, and says why it stopped the process: cancel when
        the run was asked to stop, time when the deadline passed, None when it ended by itself. Asked to end, the
        whole process group has the grace period before it is killed; once the process itself is gone, what is left
        of its group is killed at once, and its scope stopped. A reader that fails kills the group before the failure
        goes on."""
        chooser = selectors.DefaultSelector()
        for fd, reader in readers.items():
            os.set_blocking(fd, False)
            chooser.register(fd, selectors.EVENT_READ, reader)
        why, asked_at, killed_at = None, None, None
        try:
            while chooser.get_map():
                for key, _ in chooser.select(0.1):
                    try:
                        data = os.read(key.fd, 65536)
                    except BlockingIOError:
                        continue
                    if data:
                        key.data(data)
                    else:
                        chooser.unregister(key.fd)
                now = time.monotonic()
                if why is None and (self.asked.is_set() or (deadline is not None and now >= deadline)):
                    why = "cancel" if self.asked.is_set() else "time"
                    signal_group(proc, signal.SIGTERM)
                    asked_at = self.halted = now
                if killed_at is None and (proc.poll() is not None or (asked_at is not None and now >= asked_at + self.grace)):
                    signal_group(proc, signal.SIGKILL)
                    self.end_scope()
                    killed_at = now
                if killed_at is not None and now >= killed_at + DRAIN:
                    break
        except BaseException:
            signal_group(proc, signal.SIGKILL)
            self.end_scope()
            raise
        finally:
            chooser.close()
        proc.wait()
        return why

    def end_scope(self) -> None:
        if self.unit is not None:
            subprocess.run([shutil.which("systemctl") or "systemctl", LONG + "user", "stop", f"{self.unit}.scope"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)

    def prepare_step(self, argv: list[str], *, cwd: Path, what: str | None, grace: int = GRACE, answer: bool = False) -> str:
        """Runs one step of preparing, showing what it prints as it comes, and returns its standard output when answer
        holds, which is then not shown; Stopped when the run was asked to stop, Failed when the step failed."""
        with self.lock:
            self.preparing, self.grace = what, grace
        try:
            proc = self.start(argv, cwd=cwd, limited=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as error:
            raise Failed(f"{argv[0]} could not start: {error}") from None
        said = bytearray()
        assert proc.stdout is not None and proc.stderr is not None
        out = said.extend if answer else self.show_prepared
        why = self.pump(proc, {proc.stdout.fileno(): out, proc.stderr.fileno(): self.show_prepared}, None)
        proc.stdout.close()
        proc.stderr.close()
        if why is not None:
            raise Stopped()
        if proc.returncode != 0:
            raise Failed(f"{Path(argv[0]).name} exited with {exit_text(proc.returncode)} while preparing")
        return said.decode("utf-8", "replace")

    def fetched(self, folder: Path, argv: list[str], what: str) -> Path:
        """The program that a uv step fetched and named on its last line of output."""
        said = self.prepare_step(argv, cwd=folder / "work", what="fetching", answer=True).strip().splitlines()
        program = Path(said[-1]) if said else None
        if program is None or not program.is_absolute() or not is_program(program):
            raise Failed(f"uv named no program for {what}")
        return program

    def prepared_program(self, folder: Path) -> Path:
        """The program the script runs in, after the fetch, build or check it needs, rule 75."""
        target, uv = self.target, shutil.which("uv") or "uv"
        if target.kind == "sql":
            if target.program is not None:
                return target.program
            return self.fetched(folder, [uv, "run", LONG + "no-project", LONG + "with", f"duckdb-cli=={target.version}.*", "python", "-I", "-c", FINDER], f"DuckDB {target.version}")
        if target.spec is not None:
            script = folder / "specification.py"
            script.write_text(spec_script(target.spec), encoding="utf-8")
            return self.fetched(folder, [uv, "run", LONG + "script", str(script)], "the run specification")
        assert target.program is not None
        self.prepare_step([str(target.program), "-c", IMPORT_FIRST], cwd=folder / "work", what="building", grace=BUILD_GRACE)
        return target.program

    def knows_no_agent(self, program: Path, folder: Path) -> bool:
        """Whether the DuckDB program takes -no-agent, which 2.0 needs and 1.x refuses, read from its help."""
        try:
            proc = subprocess.run([str(program), "-help"], cwd=folder / "work", env=small_environment(), stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return b"-no-agent" in proc.stdout + proc.stderr

    def mark(self, n: int, **fields: object) -> None:
        with self.lock:
            for name, value in fields.items():
                setattr(self.parts[n], name, value)

    def run_sql(self, folder: Path, program: Path) -> str | None:
        """Rule 76: one process of the DuckDB program, the parts fed to it as one input with a line printed after
        each to tell their outputs apart, and the configuration measured after the last. Says why redline stopped
        it, if it did."""
        token = f"redline-{secrets.token_hex(12)}"
        feed = "".join(f"{code}\n;\n.print {token} {n}\n" for n, code in enumerate(self.code, start=1)) + MEASURE + f".print {token} end\n"
        argv = [str(program), *(["-no-agent"] if self.knows_no_agent(program, folder) else [])]
        stream = SqlStream(self, token)
        proc = self.running(argv, folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert proc.stdin is not None and proc.stdout is not None
        threading.Thread(target=feed_input, args=(proc.stdin, feed.encode()), daemon=True).start()
        try:
            why = self.pump(proc, {proc.stdout.fileno(): stream.feed}, self.deadline())
        finally:
            proc.stdout.close()
        stream.close()
        found = stream.measured()
        self.measured(found if "duckdb" in found else found | version_of(program, folder))
        self.settle(why, proc.returncode, stream.current - 1, ended_by_itself=proc.returncode >= 0)
        return why

    def run_python(self, folder: Path, python: Path) -> str | None:
        """Rule 76: the driver runs the parts in the interpreter as one file, each part's output on a pipe of its
        own, and reports how each part ended, and what it measured, on a pipe of its own. What the interpreter
        prints before the first part, as when the driver cannot start, is the first part's. Says why redline
        stopped it, if it did."""
        job = folder / "job.json"
        job.write_text(json.dumps({"file": self.file, "parts": self.code}), encoding="utf-8")
        ends: dict[int, dict] = {}
        lines = bytearray()

        def control(data: bytes) -> None:
            lines.extend(data)
            while b"\n" in lines:
                line, _, rest = bytes(lines).partition(b"\n")
                lines[:] = rest
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                part = message.get("part") if isinstance(message, dict) else None
                if isinstance(message, dict) and isinstance(message.get("measured"), dict):
                    self.measured({k: v for k, v in message["measured"].items() if k in HEADER and isinstance(v, str)})
                elif type(part) is int and 0 < part <= len(self.code) and message.get("end") in ENDS:
                    ends[part - 1] = message
                    self.mark(part - 1, done=True, ran=True)

        (control_out, control_in), (start_out, start_in) = os.pipe(), os.pipe()
        pipes = [os.pipe() for _ in self.code]
        readers: dict[int, Callable[[bytes], None]] = {control_out: control, start_out: functools.partial(self.output, 0)}
        readers |= {out: functools.partial(self.output, n) for n, (out, _) in enumerate(pipes)}
        writing = [control_in, *(fd for _, fd in pipes)]
        try:
            try:
                argv = [str(python), "-I", str(DRIVER), str(job), str(control_in), *(str(fd) for fd in writing[1:])]
                proc = self.running(argv, folder, stdin=subprocess.DEVNULL, stdout=start_in, stderr=start_in, pass_fds=tuple(writing))
            finally:
                for fd in (start_in, *writing):
                    os.close(fd)
            why = self.pump(proc, readers, self.deadline())
        finally:
            for fd in readers:
                os.close(fd)
        if "python" not in self.configuration:
            self.measured(python_of(python, folder))
        stop = next((n for n in sorted(ends) if ends[n]["end"] != "ok"), None)
        if stop is None:
            self.settle(why, proc.returncode, next((n for n in range(len(self.code)) if n not in ends), None), ended_by_itself=False)
            return why
        reasons = {"raised": f"part {stop + 1} raised {ends[stop].get('error')}", "compile": f"part {stop + 1} does not compile", "exit": f"the program ended in part {stop + 1}"}
        for n in range(len(self.code)):
            if n not in ends:
                self.mark(n, stopped=f"not run, {reasons[ends[stop]['end']]}")
        if why is None and proc.returncode != 0:
            self.mark(stop, exit=exit_text(proc.returncode))
        return why

    def running(self, argv: list[str], folder: Path, **streams) -> subprocess.Popen:
        with self.lock:
            self.phase, self.preparing, self.grace = "running", None, GRACE
            self.began = time.monotonic()
        try:
            return self.start(argv, cwd=folder / "work", limited=True, **streams)
        except OSError as error:
            raise Failed(f"{argv[0]} could not start: {error}") from None

    def deadline(self) -> float:
        assert self.began is not None
        return self.began + self.limits.seconds

    def settle(self, why: str | None, status: int, current: int | None, *, ended_by_itself: bool) -> None:
        """How the parts from current on ended, current being the part that ran when the program ended or was stopped,
        None when every part ended: stopped by the time limit or a cancel, or ended by the program, whose exit status
        the part carries. Of a SQL program that ended by itself before every line was seen, the parts after current
        ran, and what they printed is under current."""
        count = len(self.code)
        if current is None or current >= count:
            if why is None and status != 0:
                self.mark(count - 1, exit=exit_text(status))
            return
        self.mark(current, ran=True)
        if why == "time":
            self.mark(current, stopped=f"time limit {self.limits.seconds} s")
            later = f"not run, the time limit stopped part {current + 1}"
        elif why == "cancel":
            assert self.began is not None and self.halted is not None
            self.mark(current, stopped=f"cancelled at {int(self.halted - self.began)} s")
            later = f"not run, cancelled in part {current + 1}"
        else:
            if status != 0:
                self.mark(current, exit=exit_text(status))
            later = f"not run, the program ended in part {current + 1}"
        for n in range(current + 1, count):
            if ended_by_itself and why is None:
                self.mark(n, joined=current + 1, ran=True, done=True)
            else:
                self.mark(n, stopped=later)

    def work(self, folder: Path) -> None:
        """The run's thread: prepare, run and end, and remove the run's folder."""
        try:
            (folder / "work").mkdir(parents=True)
            program = self.prepared_program(folder)
            if self.asked.is_set():
                raise Stopped()
            why = self.run_sql(folder, program) if self.kind == "sql" else self.run_python(folder, program)
            self.finish("finished" if why is None else "stopped")
        except Stopped:
            for n in range(len(self.parts)):
                self.mark(n, stopped="not run, cancelled while preparing")
            self.finish("stopped")
        except Failed as failure:
            self.finish("failed", str(failure))
        except Exception as failure:
            LOG.exception("run %s failed", self.id)
            self.finish("failed", f"the run failed: {failure}")
        finally:
            self.end_scope()
            shutil.rmtree(folder, ignore_errors=True)
            with self.lock:
                self.phase = "done"
                self.ended = time.monotonic()

    def finish(self, outcome: str, error: str | None = None) -> None:
        with self.lock:
            self.outcome, self.error = outcome, error


def signal_group(proc: subprocess.Popen, number: int) -> None:
    try:
        os.killpg(proc.pid, number)
    except (ProcessLookupError, PermissionError):
        pass


def feed_input(stdin: IO[bytes], data: bytes) -> None:
    try:
        stdin.write(data)
        stdin.close()
    except (BrokenPipeError, OSError):
        pass


def spec_script(spec: dict) -> str:
    """A script whose header names the specification's Python version and requirements, PEP 723, and which prints
    the interpreter of the environment uv makes for it."""
    python = spec["python"]
    pinned = f"=={python}.*" if python.count(".") == 1 else f"=={python}"
    requirements = "".join(f"#     {json.dumps(item)},\n" for item in spec["requirements"])
    return f"# /// script\n# requires-python = {json.dumps(pinned)}\n# dependencies = [\n{requirements}# ]\n# ///\nimport sys\n\nprint(sys.executable)\n"


def version_of(program: Path, folder: Path) -> dict[str, str]:
    """The version and source id the DuckDB program says it is, when its run could not measure them."""
    try:
        proc = subprocess.run([str(program), "-version"], cwd=folder / "work", env=small_environment(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    words = proc.stdout.split()
    return {"duckdb": f"{words[0].removeprefix('v')} ({words[-1]})"} if proc.returncode == 0 and len(words) >= 2 else {}


def python_of(python: Path, folder: Path) -> dict[str, str]:
    """The interpreter's version, when its run could not measure it."""
    try:
        proc = subprocess.run([str(python), "-I", "-c", PYTHON_VERSION], cwd=folder / "work", env=small_environment(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    return {"python": proc.stdout.strip()} if proc.returncode == 0 and proc.stdout.strip() else {}


class SqlStream:
    """The output of a SQL run as it comes, given to the part it belongs to by the lines redline has the program
    print after each part, rule 76. A line that ends with one of them ends that part; when a part swallowed the
    lines of the parts after it, what comes until the next line found is the first part's. After the last part come
    the lines that measure the configuration."""

    def __init__(self, run: Run, token: str) -> None:
        self.run = run
        self.marker = token.encode()
        self.count = len(run.code)
        self.current = 1
        self.pending = bytearray()
        self.measurement = bytearray()

    def feed(self, data: bytes) -> None:
        self.pending += data
        while (end := self.pending.find(b"\n")) >= 0:
            line = bytes(self.pending[: end + 1])
            del self.pending[: end + 1]
            self.line(line)
        # A long line without its end yet holds no marker but in its last bytes.
        keep = len(self.marker) + 32
        if len(self.pending) > 4 * keep:
            self.out(bytes(self.pending[:-keep]))
            del self.pending[:-keep]

    def line(self, line: bytes) -> None:
        body = line.rstrip(b"\r\n")
        at = body.rfind(self.marker)
        rest = body[at + len(self.marker) :] if at >= 0 else b""
        which = rest[1:].decode("ascii", "replace")
        if at >= 0 and rest[:1] == b" " and (which == "end" or (which.isdigit() and 1 <= int(which) <= self.count)):
            self.out(body[:at])
            self.reached(self.count + 1 if which == "end" else int(which))
            return
        self.out(line)

    def reached(self, n: int) -> None:
        if n < self.current:
            return
        if self.current <= self.count:
            self.run.mark(self.current - 1, done=True, ran=True)
            for later in range(self.current + 1, min(n, self.count) + 1):
                self.run.mark(later - 1, joined=self.current, done=True, ran=True)
        self.current = n + 1

    def out(self, data: bytes) -> None:
        if not data:
            return
        if self.current <= self.count:
            self.run.output(self.current - 1, data)
        elif self.current == self.count + 1:
            self.measurement += data[: KEPT - len(self.measurement)]

    def close(self) -> None:
        self.out(bytes(self.pending))
        self.pending.clear()
        self.current = min(self.current, self.count + 1)

    def measured(self) -> dict[str, str]:
        """The configuration that the lines after the last part measured: the version and source id, and the
        extensions loaded beyond the built in ones; nothing when the end line was not seen."""
        if self.current <= self.count:
            return {}
        found: dict[str, str] = {}
        extensions = []
        for row in csv.reader(self.measurement.decode("utf-8", "replace").splitlines()):
            if row[:1] == ["redline-version"] and len(row) == 3:
                found["duckdb"] = f"{row[1].removeprefix('v')} ({row[2]})"
            elif row[:1] == ["redline-extension"] and len(row) >= 2:
                extensions.append(" ".join(item for item in row[1:3] if item))
        if extensions:
            found["extensions"] = ", ".join(extensions)
        return found


class Runs:
    """The runs the server keeps in its memory, under a lock, and the folder its runs are made in."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.items: dict[str, Run] = {}
        self.folder: Path | None = None
        self.holder: IO[str] | None = None

    def begin(self) -> None:
        """Makes the server's folder of runs, marked as its own by a lock it holds while it lives, after removing
        what servers that no longer live left, rule 75. A crash of a run's program then dumps no core."""
        resource.setrlimit(resource.RLIMIT_CORE, (0, resource.getrlimit(resource.RLIMIT_CORE)[1]))
        root = Path(tempfile.gettempdir()) / f"redline-runs-{os.getuid()}"
        root.mkdir(mode=0o700, exist_ok=True)
        if root.stat().st_uid != os.getuid():
            raise review.Refused(f"{root} belongs to another user")
        name = f"server-{os.getpid()}-{secrets.token_hex(4)}"
        holder = (root / f"{name}.lock").open("a")
        fcntl.flock(holder, fcntl.LOCK_EX)
        sweep(root, name)
        (root / name).mkdir(mode=0o700)
        self.folder, self.holder = root / name, holder

    def add(self, make: Callable[[str], Run]) -> Run:
        if self.folder is None:
            self.begin()
        with self.lock:
            self.forget()
            if sum(1 for run in self.items.values() if run.going()) >= MOST_RUNS:
                raise review.Refused("two runs go at once at most: wait for one to end, or stop one")
            run = make(secrets.token_hex(8))
            self.items[run.id] = run
        assert self.folder is not None
        run.thread = threading.Thread(target=run.work, args=(self.folder / f"run-{run.id}",), name=f"run-{run.id}", daemon=True)
        run.thread.start()
        return run

    def get(self, rid: str) -> Run:
        with self.lock:
            self.forget()
            found = self.items.get(rid)
        if found is None:
            raise review.NotFound(f"there is no run {rid}")
        return found

    def forget(self) -> None:
        now = time.monotonic()
        for rid in [rid for rid, run in self.items.items() if run.ended is not None and now - run.ended > KEEP]:
            del self.items[rid]

    def end(self) -> None:
        """Stops every run and waits for each to end, then removes the server's folder of runs and its lock."""
        with self.lock:
            going = [run for run in self.items.values() if run.going()]
        for run in going:
            run.asked.set()
        for run in going:
            if run.thread is not None:
                run.thread.join(BUILD_GRACE + 2 * DRAIN)
        if self.folder is not None and self.holder is not None:
            shutil.rmtree(self.folder, ignore_errors=True)
            Path(f"{self.folder}.lock").unlink(missing_ok=True)
            self.holder.close()
            self.folder = self.holder = None


def sweep(root: Path, own: str) -> None:
    """Removes the folders of runs whose server no longer lives: those whose lock no one holds, and those without
    a lock, which a server makes before its folder."""
    for entry in sorted(root.iterdir()):
        if entry.name.startswith(own):
            continue
        if entry.name.endswith(".lock") and entry.is_file():
            with entry.open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                shutil.rmtree(root / entry.name.removesuffix(".lock"), ignore_errors=True)
                entry.unlink(missing_ok=True)
        elif entry.is_dir() and not (root / f"{entry.name}.lock").exists():
            shutil.rmtree(entry, ignore_errors=True)


RUNS = Runs()


def start(name: str, number: int, data: dict) -> dict:
    """Takes a request for a run of review number, rule 74, and answers at once with the run's id."""
    kind, file, parts, on = request_of(data)
    git_dir = review.find_repo(name)
    current = review.load(git_dir, number)
    target = target_of(git_dir, number, current, kind, on)
    limits = limits_of(git_dir)
    run = RUNS.add(lambda rid: Run(rid, {"repo": name, "number": number}, kind, file, parts, on, target, limits))
    return {"run": run.id}
