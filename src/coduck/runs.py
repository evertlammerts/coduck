"""Running the code blocks of a review, rules 72 to 76 and 79: what a block can run on, the key that every request
about runs carries, and the runs the server keeps in its memory while they prepare, run and end.

A run is started only by an explicit request that carries the key. Of CoDuck's own doing only its preparing
reaches the network, through uv; what the script does there is the script's. It runs in a folder of its own inside the server's folder of runs, under the state folder's runs/, which
a lock file beside it marks as the server's for as long as the server lives, so that the next server to start
removes what a killed one left. A run holds a thread of its own; requests read its state under its lock, and a stop
is a flag that its thread acts on.
"""

from __future__ import annotations

import csv
import errno
import fcntl
import functools
import hmac
import json
import logging
import os
import re
import resource
import secrets
import selectors
import shutil
import signal
import stat
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from coduck import common, git, review

LOG = logging.getLogger("coduck")
LONG = "-" * 2
KINDS = ("sql", "python")
SOURCES = {"sql": {"installed": {"version"}, "release": {"version"}, "build": {"build"}}, "python": {"venv": set(), "spec": {"spec"}}}
# The versions of DuckDB's command line program on PyPI, as the package duckdb-cli, from 1.5.0 on.
RELEASES = ("1.5.0", "1.5.1", "1.5.2", "1.5.3", "1.5.4", "1.5.5", "1.5.6", "2.0.0", "2.0.1")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
FILE_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
KEY_HEADER = "X-Coduck-Key"
KEY = re.compile(r"[0-9a-f]{64}")
SECONDS_SETTING = "coduck.runseconds"
MEMORY_SETTING = "coduck.runmemory"
DISK_SETTING = "coduck.rundisk"
DEFAULT_SECONDS = 60
DEFAULT_MEMORY = "4G"
DEFAULT_DISK = "4G"
MOST_SECONDS = 86_400
SIZE = re.compile(r"([0-9]{1,12})([KMGT]?)B?", re.IGNORECASE)
DISK_EVERY = 0.5
TASKS = 256
MOST_RUNS = 2
KEEP_RUNS = 20
MOST_PARTS = 100
MOST_CODE = 1024 * 1024
KEPT = 64 * 1024
CONTROL_LINE = 16 * 1024
GRACE = 5
BUILD_GRACE = 30
PROBE_SECONDS = 30
# What measuring may take once a Cancel came, so that a stop stays short.
MEASURE_AFTER_CANCEL = 5
SYSTEMCTL_SECONDS = 10
# After the last kill, how long a run still reads what processes outside its group may hold open.
DRAIN = 2
# A scope's CPU quota, from which DuckDB takes its number of threads as it takes its memory from the memory limit.
CPUS = 4
DRIVER = Path(__file__).with_name("driver.py")
BLOCK = "block.py"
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
MEASURE = """.mode csv
.headers off
select 'coduck-version', library_version, source_id from pragma_version();
select 'coduck-extension', extension_name, extension_version from duckdb_extensions() where loaded and install_mode <> 'STATICALLY_LINKED' order by extension_name;
"""
PYTHON_VERSION = "import platform; print(platform.python_version())"
# The key and the folder of runs are read once, when the server starts, so a fix of either takes effect then.
LOOKS_AGAIN = "The server looks again only when it starts again."
# How a limit names itself in the part it stopped, and in the parts after it.
LATER = {"time": "the time limit stopped", "cancel": "cancelled in", "memory": "the memory limit stopped", "disk": "the disk limit stopped"}


class Failed(common.Refused):
    """A run that could not be prepared, started or watched; the message says why."""


class Stopped(Exception):
    """A run stopped while it prepared."""


class Locked(common.Refused):
    """A request about runs without the key, rule 79."""


def home_programs() -> Path:
    return Path.home() / ".duckdb" / "cli"


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def is_program(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def human(size: int) -> str:
    """A size in the largest power of 1024 that divides it, as the settings write it."""
    for unit, power in (("TB", 4), ("GB", 3), ("MB", 2), ("KB", 1)):
        if size % 1024**power == 0:
            return f"{size // 1024**power} {unit}"
    return f"{size} B"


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


def runtimes(name: str) -> dict:
    """What a block of the review named in full can run on, rule 72, found without starting any program that fetches:
    uv is asked only which Pythons it has, with the network off. off says why runs are off, or is null. While the
    review's clone is missing, rule 120, the branch is checked out in no worktree."""
    place = review.place_of(name)
    current = review.load(place)
    worktree = None if place.clone is None else git.worktree_of(place.clone, current.review["branch"])
    uv = shutil.which("uv")
    RUNS.begin()
    return {
        "off": RUNS.off,
        "home": str(Path.home()),
        "worktree": None if worktree is None else str(worktree),
        "uv": uv is not None,
        "sql": {"installed": installed(), "releases": list(RELEASES), "builds": builds(worktree)},
        "python": {"venv": venv_of(worktree), "pythons": pythons(uv), "specs": review.specs_of(place, current.files)},
    }


def unshared(info: os.stat_result, path: Path, what: str) -> None:
    """Refuses a file or folder, as lstat found it, that is no plain one of its kind, belongs to another user, or that
    another user can read or enter."""
    kind = stat.S_ISDIR if what == "folder" else stat.S_ISREG
    if stat.S_ISLNK(info.st_mode):
        raise common.Refused(f"{path} is a link, and it must be a {what} of its own: remove it, and the server makes a new one when it starts")
    if not kind(info.st_mode):
        raise common.Refused(f"{path} is no {what}: remove it, and the server makes one when it starts")
    if info.st_uid != os.getuid():
        raise common.Refused(f"{path} belongs to another user")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise common.Refused(f"other users can {'enter' if what == 'folder' else 'read'} {path}: make it yours alone with chmod {'700' if what == 'folder' else '600'} {path}")


def key_file() -> Path:
    return common.state_dir() / "key"


def read_key(path: Path) -> str:
    """The key in the file, rule 79, refused when there is none yet, or when the file is a link, no plain file, not
    the user's, readable by another or holds no key. Opening it does not wait, as it would on a named pipe."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        raise common.Refused(f"there is no key in {path} yet: the server makes it when it first starts (coduck server run)") from None
    except OSError as error:
        if error.errno == errno.ELOOP:
            unshared(os.lstat(path), path, "file")
        raise common.Refused(f"cannot read the key {path}: {error.strerror}") from None
    with os.fdopen(fd, "rb") as file:
        unshared(os.fstat(file.fileno()), path, "file")
        text = file.read(256).decode("ascii", "replace").strip()
    if not KEY.fullmatch(text):
        raise common.Refused(f"{path} holds no key: remove it, and the server makes a new one when it starts")
    return text


def made_key(path: Path) -> str:
    """The key in the file, made of 32 random bytes and readable by the user alone when there is none yet. A new key
    is written whole to a file of its own and put in place by a link that fails when another server put its key
    there first, so that no reader ever sees a key half written."""
    if not os.path.lexists(path):
        key = secrets.token_hex(32)
        draft = path.with_name(f".key-{os.getpid()}-{secrets.token_hex(4)}")
        fd = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="ascii") as file:
                file.write(key + "\n")
                file.flush()
                os.fsync(file.fileno())
            os.link(draft, path)
        except FileExistsError:
            pass
        finally:
            draft.unlink(missing_ok=True)
    return read_key(path)


def private_folder(path: Path) -> None:
    """Makes the folder for the user alone when it is not there, and refuses one that is not: a link, no folder, or
    a folder of another user or that another can enter, rule 75."""
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    except OSError as error:
        raise common.Refused(f"the folder of runs {path} cannot be made: {error.strerror}") from None
    unshared(os.lstat(path), path, "folder")


def opened(folder: Path) -> None:
    """Gives the user back every folder below folder, the folder included, which a script may have closed to them
    (as with mode 000), so that it can be removed; a link is not followed."""
    below = [folder]
    while below:
        here = below.pop()
        try:
            if not stat.S_ISDIR(os.lstat(here).st_mode):
                continue
            os.chmod(here, 0o700)
            with os.scandir(here) as entries:
                below += [Path(entry.path) for entry in entries if entry.is_dir(follow_symlinks=False)]
        except OSError:
            continue


def removed(path: Path) -> None:
    """Removes a file, link or folder without following a link, whatever the modes of the folders inside it."""
    try:
        if path.is_dir() and not path.is_symlink():
            opened(path)
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


def sweep(root: Path, own: str) -> None:
    """Removes what servers that no longer live left in the folder of runs: a server's folder whose lock no one
    holds, a folder without a lock, which no living server has since each makes its lock first, and any link. The
    caller holds the folder's own lock, so that no server is between making its lock and taking it."""
    for entry in sorted(root.iterdir()):
        name = entry.name
        if name.startswith((".", own)):
            continue
        if entry.is_symlink():
            removed(entry)
        elif name.endswith(".lock"):
            try:
                fd = os.open(entry, os.O_RDWR | os.O_NOFOLLOW)
            except OSError:
                continue
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(fd)
                continue
            removed(root / name.removesuffix(".lock"))
            removed(entry)
            os.close(fd)
        elif entry.is_dir() and not (root / f"{name}.lock").exists():
            removed(entry)


def claimed(root: Path) -> tuple[Path, int]:
    """The server's own folder of runs in root, with the descriptor of the lock it holds on it while it lives, made
    after sweeping, all under root's own lock, which two servers that start at once take in turn."""
    gate = os.open(root / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(gate, fcntl.LOCK_EX)
        name = f"server-{os.getpid()}-{secrets.token_hex(4)}"
        held = os.open(root / f"{name}.lock", os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        fcntl.flock(held, fcntl.LOCK_EX)
        sweep(root, name)
        (root / name).mkdir(mode=0o700)
    finally:
        os.close(gate)
    return root / name, held


@dataclass(frozen=True)
class Limits:
    """What holds a run, rule 75: the seconds of its running phase, its memory as the setting gives it and in bytes,
    whether a scope of the user's own holds them, and the bytes it may write into its folder."""

    seconds: int
    memory: str
    bytes: int
    scope: bool
    disk: int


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


def size_of(setting: str, value: str) -> int:
    """The bytes that the value of a size setting names; refused when it names none."""
    size = SIZE.fullmatch(value)
    if size is None or int(size[1]) == 0:
        raise common.Refused(f"{setting} is {value!r}, and it must be a size such as 4G, 512M or 2048K")
    return int(size[1]) * 1024 ** " KMGT".index(size[2].upper() or " ")


def limits_of() -> Limits:
    """The limits that the settings coduck.runseconds, coduck.runmemory and coduck.rundisk give a run, as
    common.settings reads them, the same for every review; refused when a setting holds no such value."""
    found = common.settings([SECONDS_SETTING, MEMORY_SETTING, DISK_SETTING])
    seconds = found.get(SECONDS_SETTING, str(DEFAULT_SECONDS))
    if not (seconds.isascii() and seconds.isdigit() and 0 < int(seconds) <= MOST_SECONDS):
        raise common.Refused(f"{SECONDS_SETTING} is {seconds!r}, and it must be a whole number of seconds from 1 to {MOST_SECONDS}")
    memory = found.get(MEMORY_SETTING, DEFAULT_MEMORY)
    disk = found.get(DISK_SETTING, DEFAULT_DISK)
    return Limits(int(seconds), memory, size_of(MEMORY_SETTING, memory), scopes(), size_of(DISK_SETTING, disk))


@dataclass(frozen=True)
class Target:
    """What a run runs on: its kind and source, the program to start, None for a release or a specification that uv
    must fetch first, the version to fetch, and the specification."""

    kind: str
    source: str
    program: Path | None
    version: str | None = None
    spec: dict | None = None


def request_of(data: dict) -> tuple[str, str | None, list[str], dict]:
    """The kind, the file's name, the parts and what to run on that a request for a run gives, rule 74."""
    if set(data) != {"kind", "file", "parts", "on"}:
        raise common.Malformed("a run takes its kind, sql or python, its file's name or null, its parts and what it runs on")
    kind, file, parts, on = data["kind"], data["file"], data["parts"], data["on"]
    if kind not in KINDS:
        raise common.Malformed("a run's kind is sql or python")
    if file is not None and (not isinstance(file, str) or not FILE_NAME.fullmatch(file) or file in (".", "..")):
        raise common.Malformed("a run's file is null or a name of letters, digits, dots, hyphens and underscores, at most 64 characters")
    if not isinstance(parts, list) or not 0 < len(parts) <= MOST_PARTS or not all(isinstance(part, str) and "\0" not in part and review.is_unicode(part) for part in parts) or sum(map(len, parts)) > MOST_CODE:
        raise common.Malformed(f"a run's parts are 1 to {MOST_PARTS} texts without NUL, of at most {MOST_CODE} characters together")
    if not isinstance(on, dict):
        raise common.Malformed("a run names what it runs on as an object with its source")
    return kind, file, parts, on


def target_of(place: review.Place, clone: Path, current: review.Snapshot, kind: str, on: dict) -> Target:
    """What on names for a run of the kind, found where rule 72 finds it, a build or a .venv in a worktree of the
    review's clone; refused when it is not there."""
    source = on.get("source")
    if not isinstance(source, str) or source not in SOURCES[kind] or set(on) != {"source", *SOURCES[kind][source]}:
        choices = "; ".join(f"{name} with {', '.join(sorted(taken)) or 'nothing more'}" for name, taken in SOURCES[kind].items())
        raise common.Malformed(f"a {kind} run runs on one of these sources: {choices}")
    branch = current.review["branch"]
    if source in ("installed", "release"):
        version = on["version"]
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise common.Malformed("a DuckDB version is MAJOR.MINOR.PATCH, such as 1.5.6")
        if source == "release":
            if shutil.which("uv") is None:
                raise common.Refused(f"DuckDB {version} is fetched through uv, which is not on the server's path")
            return Target(kind, source, None, version=version)
        program = home_programs() / version / "duckdb"
        if not is_program(program):
            raise common.NotFound(f"no DuckDB {version} is installed as {program}")
        return Target(kind, source, program)
    if source == "spec":
        sid = on["spec"]
        if not isinstance(sid, str) or not review.ID.fullmatch(sid):
            raise common.Malformed("a run specification is named by its id")
        spec = review.spec_record(place, current.files, sid)
        if shutil.which("uv") is None:
            raise common.Refused("a run specification runs through uv, which is not on the server's path")
        return Target(kind, source, None, spec=spec)
    worktree = git.worktree_of(clone, branch)
    if source == "build":
        name = on["build"]
        if not isinstance(name, str) or not name.strip(".") or "/" in name or "\0" in name:
            raise common.Malformed("a build is named by its folder under build/")
        program = None if worktree is None else worktree / "build" / name / "duckdb"
        if program is None or not is_program(program):
            raise common.NotFound(f"the worktree of branch {branch} has no DuckDB built in build/{name}")
        return Target(kind, source, program)
    program = None if worktree is None else worktree / ".venv" / "bin" / "python"
    if program is None or not is_program(program):
        raise common.NotFound(f"branch {branch} is checked out in no worktree with a .venv")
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


def written(folder: Path) -> int:
    """The blocks allocated to what the folder holds, in bytes, links not followed: DuckDB puts there what does not fit
    in its memory."""
    total = 0
    for top, folders, files in os.walk(folder):
        for name in folders + files:
            try:
                total += os.lstat(os.path.join(top, name)).st_blocks * 512
            except OSError:
                pass
    return total


def group_gone(proc: subprocess.Popen) -> bool:
    try:
        os.killpg(proc.pid, 0)
    except (ProcessLookupError, PermissionError):
        return True
    return False


def signal_group(proc: subprocess.Popen, number: int) -> None:
    try:
        os.killpg(proc.pid, number)
    except (ProcessLookupError, PermissionError):
        pass


def feed_input(stdin, data: bytes) -> None:
    """Writes a program's whole input and closes it; a program that ended before it read it all takes no more."""
    try:
        stdin.write(data)
        stdin.close()
    except OSError:
        pass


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


class Head:
    """The first 64 KiB of what a stream gives."""

    def __init__(self) -> None:
        self.data = bytearray()

    def add(self, data: bytes) -> None:
        self.data += data[: KEPT - len(self.data)]

    def text(self) -> str:
        return whole(bytes(self.data)).decode("utf-8", "replace")


class Run:
    """One run of a script, from its request to its end, rule 74. Its thread changes it and requests read it, each
    under its lock."""

    def __init__(self, rid: str, where: str, kind: str, file: str | None, parts: list[str], on: dict, target: Target, limits: Limits, ended: Callable[[Run], None]) -> None:
        self.id = rid
        self.where = where
        self.kind = kind
        self.file = file
        self.code = [code if code.endswith("\n") else code + "\n" for code in parts]
        self.on = on
        self.target = target
        self.limits = limits
        self.on_end = ended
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

    def take_back_line_break(self, n: int) -> None:
        """Takes back the line break that CoDuck had the program print before the line that ends part n."""
        with self.lock:
            part = self.parts[n]
            if part.dropped:
                part.dropped -= 1
            elif part.kept.endswith(b"\n"):
                del part.kept[-1:]

    def mark(self, n: int, **fields: object) -> None:
        with self.lock:
            for name, value in fields.items():
                setattr(self.parts[n], name, value)

    def systemctl(self, *args: str) -> str:
        """What systemctl printed for the user's own manager, or nothing when it failed or took too long: ending a
        run must not stop at a scope that does not answer."""
        try:
            proc = subprocess.run([shutil.which("systemctl") or "systemctl", LONG + "user", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=SYSTEMCTL_SECONDS, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return proc.stdout

    def signal_scope(self, name: str) -> None:
        if self.unit is not None:
            self.systemctl("kill", "-s", name, f"{self.unit}.scope")

    def scope_state(self) -> dict[str, str]:
        said = self.systemctl("show", "-p", "ActiveState", "-p", "Result", f"{self.unit}.scope")
        return dict(line.partition("=")[::2] for line in said.splitlines() if "=" in line)

    def killed_for_memory(self) -> bool:
        """Whether the scope says the kernel killed the run for its memory, once systemd has seen the scope end."""
        deadline = time.monotonic() + DRAIN
        while True:
            found = self.scope_state()
            if found.get("ActiveState") not in ("active", "activating", "deactivating") or time.monotonic() > deadline:
                return found.get("Result") == "oom-kill"
            time.sleep(0.05)

    def end_scope(self) -> None:
        """Kills whatever is left in the run's scope, also what ignores being asked to end, and unloads the scope."""
        if self.unit is None:
            return
        self.signal_scope("SIGKILL")
        deadline = time.monotonic() + DRAIN
        while self.scope_state().get("ActiveState") in ("active", "activating", "deactivating") and time.monotonic() < deadline:
            time.sleep(0.05)
        self.systemctl("stop", LONG + "no-block", f"{self.unit}.scope")
        self.systemctl("reset-failed", f"{self.unit}.scope")

    def start(self, argv: list[str], *, cwd: Path, limited: bool, **streams) -> subprocess.Popen:
        """Starts a program in a process group of its own: a script with the small environment and, where systemd can,
        in a scope of the user's own that holds the limits; a step of preparing with the server's own environment, so
        that uv and a build find their settings."""
        env = dict(os.environ)
        if limited:
            env = small_environment()
            if self.limits.scope:
                self.unit = f"coduck-run-{os.getpid()}-{self.id}"
                properties = [f"MemoryMax={self.limits.bytes}", "MemorySwapMax=0", f"CPUQuota={CPUS * 100}%", f"TasksMax={TASKS}", f"RuntimeMaxSec={self.limits.seconds + 2 * BUILD_GRACE}"]
                scope = [shutil.which("systemd-run") or "systemd-run", LONG + "user", LONG + "scope", "-q", "-u", self.unit]
                argv = [*scope, *(item for name in properties for item in ("-p", name)), shutil.which("env") or "/usr/bin/env", "-i", *(f"{k}={v}" for k, v in env.items()), *argv]
                env = dict(os.environ)
        return subprocess.Popen(argv, cwd=cwd, env=env, start_new_session=True, **streams)

    def watch(self, proc: subprocess.Popen, readers: dict[int, Callable[[bytes], None]], *, deadline: float | None, folder: Path | None = None, stoppable: bool = True, records: bool = True, after_cancel: float | None = None) -> str | None:
        """Reads the process's streams as they come until the process has ended and its streams have, and says why it
        stopped the process: cancel when the run was asked to stop, time when the deadline passed, disk when the
        folder holds more than the disk limit, None when it ended by itself. A watch that a cancel does not stop has,
        with after_cancel, at most that many seconds from the cancel, or from its start when the cancel came before,
        and its group is killed when they are over, grace period included. Asked to end, the whole process group and
        the scope have the grace period, which holds until the last process of the group has ended, before they are
        killed. What is left of the group when the process ended by itself is asked to end the same way. Only a watch
        that records it marks when the run was stopped, the time a cancel names. A reader that fails kills the group
        before the failure goes on."""
        chooser = selectors.DefaultSelector()
        for fd, reader in readers.items():
            os.set_blocking(fd, False)
            chooser.register(fd, selectors.EVENT_READ, reader)

        def drain(timeout: float) -> None:
            if not chooser.get_map():
                time.sleep(timeout)
                return
            for key, _ in chooser.select(timeout):
                try:
                    data = os.read(key.fd, 65536)
                except BlockingIOError:
                    continue
                if data:
                    key.data(data)
                else:
                    chooser.unregister(key.fd)

        why, asked_at, killed_at, looked, cut = None, None, None, 0.0, None
        try:
            while True:
                drain(0.1)
                now = time.monotonic()
                ended = proc.poll() is not None
                if after_cancel is not None and self.asked.is_set():
                    cut = now + after_cancel
                    deadline = cut if deadline is None else min(deadline, cut)
                    after_cancel = None
                if why is None and not ended:
                    if stoppable and self.asked.is_set():
                        why = "cancel"
                    elif deadline is not None and now >= deadline:
                        why = "time"
                    elif folder is not None and now >= looked + DISK_EVERY:
                        looked = now
                        why = "disk" if written(folder) > self.limits.disk else None
                    if why is not None and records:
                        self.halted = now
                if asked_at is None and (why is not None or ended):
                    asked_at = now
                    if not (ended and group_gone(proc)):
                        signal_group(proc, signal.SIGTERM)
                        self.signal_scope("SIGTERM")
                if killed_at is None and asked_at is not None and ((ended and group_gone(proc)) or now >= asked_at + self.grace or (cut is not None and now >= cut)):
                    if not group_gone(proc) or not ended:
                        signal_group(proc, signal.SIGKILL)
                        self.signal_scope("SIGKILL")
                    killed_at = now
                if killed_at is not None and ended and (not chooser.get_map() or now >= killed_at + DRAIN):
                    break
        except BaseException:
            signal_group(proc, signal.SIGKILL)
            self.signal_scope("SIGKILL")
            proc.wait()
            raise
        finally:
            chooser.close()
        proc.wait()
        return why

    def ask(self, argv: list[str], folder: Path, *, after: bool = False) -> str | None:
        """Asks a program a short question before or after its run, its help or its version, with the small
        environment, outside the limits and the scope, but watched as the run is: the time a question may take ends
        its whole group, and so does Cancel before the run, while a question after it measures what a cancelled run
        ran on as for one a limit stopped, within five seconds of the cancel, and leaves the time and reason of the
        stop as they were. Returns the first 64 KiB of what it printed, or None when it was stopped,
        ended with another status than 0 or could not start."""
        if self.asked.is_set() and not after:
            return None
        try:
            proc = subprocess.Popen(argv, cwd=folder / "work", env=small_environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        except OSError:
            return None
        assert proc.stdout is not None
        said = Head()
        try:
            why = self.watch(proc, {proc.stdout.fileno(): said.add}, deadline=time.monotonic() + PROBE_SECONDS, stoppable=not after, records=False, after_cancel=MEASURE_AFTER_CANCEL if after else None)
        finally:
            proc.stdout.close()
        return said.text() if why is None and proc.returncode == 0 else None

    def prepare_step(self, argv: list[str], *, cwd: Path, what: str | None, grace: int = GRACE, answer: bool = False) -> str:
        """Runs one step of preparing, showing what it prints as it comes, and returns the last 64 KiB of its standard
        output when answer holds, which is then not shown; Stopped when the run was asked to stop, Failed when the
        step failed."""
        with self.lock:
            self.preparing, self.grace = what, grace
        try:
            proc = self.start(argv, cwd=cwd, limited=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as error:
            raise Failed(f"{argv[0]} could not start: {error}") from None
        said = bytearray()

        def keep(data: bytes) -> None:
            said.extend(data)
            del said[:-KEPT]

        assert proc.stdout is not None and proc.stderr is not None
        try:
            why = self.watch(proc, {proc.stdout.fileno(): keep if answer else self.show_prepared, proc.stderr.fileno(): self.show_prepared}, deadline=None)
        finally:
            proc.stdout.close()
            proc.stderr.close()
        if why is not None:
            raise Stopped()
        if proc.returncode != 0:
            raise Failed(f"{Path(argv[0]).name} exited with {exit_text(proc.returncode)} while preparing")
        return whole(bytes(said)).decode("utf-8", "replace")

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

    def judged(self, why: str | None, status: int) -> str | None:
        """Why the run stopped: as the watch said, or the memory limit when the scope says the kernel killed it for
        its memory."""
        if why is None and status < 0 and self.unit is not None and self.killed_for_memory():
            return "memory"
        return why

    def stopped_by(self, why: str) -> str:
        if why == "time":
            return f"time limit {self.limits.seconds} s"
        if why == "cancel":
            assert self.began is not None and self.halted is not None
            return f"cancelled at {int(self.halted - self.began)} s"
        if why == "memory":
            return f"memory limit {human(self.limits.bytes)}"
        return f"disk limit {human(self.limits.disk)}"

    def run_sql(self, folder: Path, program: Path) -> str | None:
        """Rule 76: one process of the DuckDB program, the parts fed to it at once in order as one input, each
        followed by a line that ends a statement it left open and a line the program prints to tell the outputs apart,
        and the configuration measured after the last. Which part each output is, and how a part ended, comes from
        those lines alone. Says why CoDuck stopped it, if it did."""
        flags = ["-no-agent"] if self.knows_no_agent(program, folder) else []
        if self.asked.is_set():
            raise Stopped()
        token = f"coduck-{secrets.token_hex(12)}"
        script = "".join(f"{code};\n.print\n.print {token} {n}\n" for n, code in enumerate(self.code, start=1))
        script += f".output\n.print {token} measure\n{MEASURE}.print {token} end\n"
        stream = SqlStream(self, token)
        proc = self.running([str(program), *flags], folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert proc.stdin is not None and proc.stdout is not None
        threading.Thread(target=feed_input, args=(proc.stdin, script.encode()), name="feed", daemon=True).start()
        try:
            why = self.watch(proc, {proc.stdout.fileno(): stream.feed}, deadline=self.deadline(), folder=folder)
        finally:
            proc.stdout.close()
        stream.close()
        why = self.judged(why, proc.returncode)
        found = stream.measured()
        if stream.measuring and "duckdb" not in found:
            self.failed_measuring("DuckDB printed no version where CoDuck measured it")
        version = {} if "duckdb" in found else self.version_of(program, folder)
        self.measured(found | version)
        self.settle(why, proc.returncode, stream.current - 1)
        return why

    def run_python(self, folder: Path, python: Path) -> str | None:
        """Rule 76: the driver runs the parts in the interpreter as one file, written into the run's folder under its
        name, each part's output on a pipe of its own, and reports how each part ended, and what it measured, on a
        pipe of its own. What the interpreter prints before the first part, as when the driver cannot start, is the
        first part's. Says why CoDuck stopped it, if it did."""
        name = self.file or BLOCK
        (folder / "work" / name).write_text("".join(self.code), encoding="utf-8")
        job = folder / "job.json"
        job.write_text(json.dumps({"file": name, "parts": self.code}), encoding="utf-8")
        ends: dict[int, dict] = {}
        lines = bytearray()

        def control(data: bytes) -> None:
            lines.extend(data)
            while b"\n" in lines:
                line, _, rest = bytes(lines).partition(b"\n")
                lines[:] = rest
                self.reported(line, ends)
            if len(lines) > CONTROL_LINE:
                raise Failed(f"the driver reported a line of more than {CONTROL_LINE // 1024} KiB, which it never writes: something in the run wrote to the driver's own pipe")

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
            why = self.watch(proc, readers, deadline=self.deadline(), folder=folder)
        finally:
            for fd in readers:
                os.close(fd)
        why = self.judged(why, proc.returncode)
        if "python" not in self.configuration:
            self.measured(self.python_of(python, folder))
        stop = next((n for n in sorted(ends) if ends[n]["end"] != "ok"), None)
        if stop is None:
            self.settle(why, proc.returncode, next((n for n in range(len(self.code)) if n not in ends), None))
            return why
        reasons = {"raised": f"part {stop + 1} raised {ends[stop].get('error')}", "compile": f"part {stop + 1} does not compile", "exit": f"the program ended in part {stop + 1}"}
        for n in range(len(self.code)):
            if n not in ends:
                self.mark(n, stopped=f"not run, {reasons[ends[stop]['end']]}")
        if why is not None:
            self.mark(stop, stopped=self.stopped_by(why))
        elif proc.returncode != 0:
            self.mark(stop, exit=exit_text(proc.returncode))
        return why

    def reported(self, line: bytes, ends: dict[int, dict]) -> None:
        """What one line the driver reported says: how a part ended, what the run measured, or that measuring
        failed. A line that is none of these is passed over."""
        try:
            message = json.loads(line)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        part = message.get("part")
        if isinstance(message.get("measured"), dict):
            self.measured({k: v for k, v in message["measured"].items() if k in HEADER and isinstance(v, str)})
        elif isinstance(message.get("measuring"), str):
            self.failed_measuring(message["measuring"])
        elif type(part) is int and 0 < part <= len(self.code) and message.get("end") in ENDS:
            ends[part - 1] = message
            self.mark(part - 1, done=True, ran=True)

    def failed_measuring(self, why: str) -> None:
        with self.lock:
            self.error = f"measuring what the run ran on failed: {why}"

    def knows_no_agent(self, program: Path, folder: Path) -> bool:
        """Whether the DuckDB program takes -no-agent, which 2.0 needs and 1.x refuses, read from its help."""
        said = self.ask([str(program), "-help"], folder)
        return said is not None and "-no-agent" in said

    def version_of(self, program: Path, folder: Path) -> dict[str, str]:
        """The version and source id the DuckDB program says it is, when its run could not measure them."""
        words = (self.ask([str(program), "-version"], folder, after=True) or "").split()
        return {"duckdb": f"{words[0].removeprefix('v')} ({words[-1]})"} if len(words) >= 2 else {}

    def python_of(self, python: Path, folder: Path) -> dict[str, str]:
        """The interpreter's version, when its run could not measure it."""
        said = (self.ask([str(python), "-I", "-c", PYTHON_VERSION], folder, after=True) or "").strip()
        return {"python": said} if said else {}

    def settle(self, why: str | None, status: int, current: int | None) -> None:
        """How the parts from current on ended, current being the last part whose beginning the run reached when the
        program ended or was stopped, None when every part ended: stopped by a limit or a cancel, the last part
        saying so when it came after every part, or ended by the program, whose exit status the part carries. A part
        after current was not run; a part whose line did not come but a later one did was joined to an earlier
        part before."""
        count = len(self.code)
        if current is None or current >= count:
            if why is not None:
                self.mark(count - 1, stopped=self.stopped_by(why))
            elif status != 0:
                self.mark(count - 1, exit=exit_text(status))
            return
        self.mark(current, ran=True)
        if why is None:
            if status != 0:
                self.mark(current, exit=exit_text(status))
            later = f"not run, the program ended in part {current + 1}"
        else:
            self.mark(current, stopped=self.stopped_by(why))
            later = f"not run, {LATER[why]} part {current + 1}"
        for n in range(current + 1, count):
            self.mark(n, stopped=later)

    def work(self, folder: Path) -> None:
        """The run's thread: prepare, run and end. However it went, the scope is ended, the folder removed and the
        run done."""
        try:
            (folder / "work").mkdir(parents=True, mode=0o700)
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
            for step in (self.end_scope, lambda: removed(folder)):
                try:
                    step()
                except Exception:
                    LOG.exception("ending run %s failed", self.id)
            with self.lock:
                self.phase = "done"
                self.ended = time.monotonic()
            try:
                self.on_end(self)
            except Exception:
                LOG.exception("ending run %s failed", self.id)

    def finish(self, outcome: str, error: str | None = None) -> None:
        with self.lock:
            self.outcome = outcome
            self.error = error or self.error


def spec_script(spec: dict) -> str:
    """A script whose header names the specification's Python version and requirements, PEP 723, and which prints
    the interpreter of the environment uv makes for it."""
    python = spec["python"]
    pinned = f"=={python}.*" if python.count(".") == 1 else f"=={python}"
    requirements = "".join(f"#     {json.dumps(item)},\n" for item in spec["requirements"])
    return f"# /// script\n# requires-python = {json.dumps(pinned)}\n# dependencies = [\n{requirements}# ]\n# ///\nimport sys\n\nprint(sys.executable)\n"


class SqlStream:
    """The output of a SQL run as it comes, given to the part it belongs to by the lines CoDuck has the program
    print after each part, rule 76. Only a whole line that is exactly one of them ends a part, and the line break
    before it is CoDuck's own, taken back from the part when the line comes; when a part swallowed the lines of the
    parts after it, what comes until the next line found is the first part's. After the parts come the lines that
    measure the configuration, which are never a part's, and what the program prints after them is the last
    part's."""

    def __init__(self, run: Run, token: str) -> None:
        self.run = run
        self.token = token.encode()
        self.count = len(run.code)
        self.current = 1
        self.pending = bytearray()
        # Whether what comes goes on with a line whose start was already given out, and so is no line of CoDuck's.
        self.inside = False
        self.measuring = False
        self.after = False
        self.measurement = bytearray()

    def feed(self, data: bytes) -> None:
        self.pending += data
        while (end := self.pending.find(b"\n")) >= 0:
            line = bytes(self.pending[:end])
            del self.pending[: end + 1]
            if self.inside:
                self.text(line + b"\n")
                self.inside = False
            else:
                self.line(line)
        # A line longer than any line CoDuck prints is the program's, whole or not.
        if len(self.pending) > 4 * (len(self.token) + 16):
            self.text(bytes(self.pending))
            self.pending.clear()
            self.inside = True

    def marker(self, body: bytes) -> int | str | None:
        """Which of CoDuck's lines the whole line is: a part's number, measure, end, or None."""
        if not body.startswith(self.token + b" "):
            return None
        word = body[len(self.token) + 1 :].decode("ascii", "replace")
        if word in ("measure", "end"):
            return word
        return int(word) if len(word) <= 3 and word.isascii() and word.isdigit() and 1 <= int(word) <= self.count else None

    def line(self, line: bytes) -> None:
        body = line.removesuffix(b"\r")
        which = self.marker(body)
        if which is None and body.startswith(b".print ") and self.marker(body[len(b".print ") :]) is not None:
            # The program echoes CoDuck's own command, as .echo on has it do.
            return
        if which is None:
            self.text(body + b"\n")
        elif isinstance(which, int):
            if self.current <= which:
                self.run.take_back_line_break(self.current - 1)
            self.reached(which)
        else:
            if which == "measure":
                self.reached(self.count + 1)
                self.measuring = True
            else:
                self.after = True

    def reached(self, n: int) -> None:
        if n < self.current:
            return
        if self.current <= self.count:
            self.run.mark(self.current - 1, done=True, ran=True)
            for later in range(self.current + 1, min(n, self.count) + 1):
                self.run.mark(later - 1, joined=self.current, done=True, ran=True)
        self.current = n + 1

    def text(self, data: bytes) -> None:
        if not data:
            return
        if self.after:
            self.run.output(self.count - 1, data)
        elif self.current <= self.count:
            self.run.output(self.current - 1, data)
        else:
            self.measurement += data[: KEPT - len(self.measurement)]

    def close(self) -> None:
        self.text(bytes(self.pending))
        self.pending.clear()
        self.current = min(self.current, self.count + 1)

    def measured(self) -> dict[str, str]:
        """The configuration that the lines after the last part measured: the version and source id, and the
        extensions loaded beyond the built in ones; nothing when the measuring line was not seen."""
        if not self.measuring:
            return {}
        found: dict[str, str] = {}
        extensions = []
        for row in csv.reader(self.measurement.decode("utf-8", "replace").splitlines()):
            if row[:1] == ["coduck-version"] and len(row) == 3:
                found["duckdb"] = f"{row[1].removeprefix('v')} ({row[2]})"
            elif row[:1] == ["coduck-extension"] and len(row) >= 2:
                extensions.append(" ".join(item for item in row[1:3] if item))
        if extensions:
            found["extensions"] = ", ".join(extensions)
        return found


class Runs:
    """The runs the server keeps in its memory, under a lock, the key, and the folder its runs are made in."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.items: dict[str, Run] = {}
        self.folder: Path | None = None
        self.holder: int | None = None
        self.key: str | None = None
        self.off: str | None = None
        self.begun = False
        self.closing = False

    def begin(self) -> None:
        """Once: makes the key, rule 79, and the server's folder of runs under the state folder, marked as its own by
        a lock it holds while it lives, after removing what servers that no longer live left, rule 75. When either
        cannot be had, runs are off and off says why; the server serves all the same. A crash of a run's program
        then dumps no core."""
        with self.lock:
            if self.begun:
                return
            self.begun = True
            resource.setrlimit(resource.RLIMIT_CORE, (0, resource.getrlimit(resource.RLIMIT_CORE)[1]))
            try:
                folder = common.state_dir()
                folder.mkdir(parents=True, exist_ok=True)
                self.key = made_key(folder / "key")
                private_folder(folder / "runs")
                self.folder, self.holder = claimed(folder / "runs")
            except common.Refused as error:
                self.off = f"runs are off: {error}. {LOOKS_AGAIN}"
            except OSError as error:
                self.off = f"runs are off: {error.filename or ''} {error.strerror}. {LOOKS_AGAIN}".replace("  ", " ")

    def admit(self, given: list[str] | None) -> None:
        """Refuses a request about runs without the key, rule 79, and then one while runs are off. While the key
        itself cannot be had, any key is taken for the key, and the request is refused as runs are off."""
        self.begin()
        found = given[0] if given and len(given) == 1 else ""
        if not KEY.fullmatch(found) or (self.key is not None and not hmac.compare_digest(found.encode(), self.key.encode())):
            raise Locked(f"a request about runs carries the key in the header {KEY_HEADER}: run coduck server key in a terminal and give the page what it prints")
        if self.off is not None:
            raise common.Refused(self.off)

    def add(self, make: Callable[[str, Callable[[Run], None]], Run]) -> Run:
        """Takes a run and starts its thread, refused while two runs go, while runs are off and once the server is
        stopping."""
        with self.lock:
            if self.closing or self.folder is None:
                raise common.Refused(self.off or "the server is stopping, and starts no run")
            if sum(1 for run in self.items.values() if run.going()) >= MOST_RUNS:
                raise common.Refused("two runs go at once at most: wait for one to end, or stop one")
            run = make(secrets.token_hex(8), self.ended)
            self.items[run.id] = run
            run.thread = threading.Thread(target=run.work, args=(self.folder / f"run-{run.id}",), name=f"run-{run.id}", daemon=True)
            run.thread.start()
        return run

    def ended(self, run: Run) -> None:
        """Forgets the runs that ended beyond the twenty that ended last, rule 74, by when they ended and not by when
        they started, so that a long run is not forgotten as it ends."""
        with self.lock:
            done = sorted((found for found in self.items.values() if found.ended is not None), key=lambda found: found.ended or 0.0)
            for found in done[:-KEEP_RUNS]:
                del self.items[found.id]

    def going_for(self, where: str) -> tuple[list[Run], int]:
        """The runs that go for the review named in full, oldest first, and how many go on the server."""
        with self.lock:
            going = [run for run in self.items.values() if run.going()]
        return [run for run in going if run.where == where], len(going)

    def get(self, rid: str) -> Run:
        with self.lock:
            found = self.items.get(rid)
        if found is None:
            raise common.NotFound(f"there is no run {rid}")
        return found

    def end(self) -> None:
        """Takes no more runs, stops every run and waits for each to end, then removes the server's folder of runs
        and its lock."""
        with self.lock:
            self.closing = True
            going = [run for run in self.items.values() if run.going()]
        for run in going:
            run.asked.set()
        for run in going:
            if run.thread is not None:
                run.thread.join(BUILD_GRACE + PROBE_SECONDS + 3 * SYSTEMCTL_SECONDS)
        if self.folder is not None and self.holder is not None:
            removed(self.folder)
            Path(f"{self.folder}.lock").unlink(missing_ok=True)
            os.close(self.holder)
            self.folder = self.holder = None


RUNS = Runs()


def start(name: str, data: dict) -> dict:
    """Takes a request for a run of the review named in full, rule 74, and answers at once with the run's id; the
    request was admitted with its key. A run of a review whose clone is missing is refused, rule 120."""
    kind, file, parts, on = request_of(data)
    place = review.place_of(name)
    current = review.load(place)
    clone = review.code_of(place, current.review)
    target = target_of(place, clone, current, kind, on)
    limits = limits_of()
    run = RUNS.add(lambda rid, ended: Run(rid, name, kind, file, parts, on, target, limits, ended))
    return {"run": run.id}


def listed(name: str) -> dict:
    """The runs that go for the review named in full, so that a page that did not start one, as after a reload or in
    another tab, can show it and stop it; how many go on the server, of the most it takes; and the limits a run has,
    null while their settings are wrong. The request was admitted with its key."""
    review.load(review.place_of(name))
    going, count = RUNS.going_for(name)
    try:
        found = limits_of()
        limits = {"seconds": found.seconds, "memory": found.memory, "scope": found.scope}
    except common.Refused:
        limits = None
    runs = []
    for run in going:
        with run.lock:
            runs.append({"id": run.id, "kind": run.kind, "file": run.file, "on": run.on, "phase": run.phase})
    return {"runs": runs, "going": count, "most": MOST_RUNS, "limits": limits}
