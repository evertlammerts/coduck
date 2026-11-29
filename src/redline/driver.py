"""Runs the parts of one Python file for redline's server, rule 76, in the interpreter of whatever the file runs on.

Started as `python -I driver.py JOB CONTROL PART...`: JOB is a JSON file that holds the file's name and the code of
each part, CONTROL the descriptor the driver reports on, one JSON object per line, and each PART the descriptor that
the standard output and error of that part go to, so that the server never has to tell parts apart in one stream.
The parts run in one namespace as one file: line numbers count through the file, tracebacks name the file, a part
that does not compile keeps the file from running, and an exception that is not caught ends it. After the parts it
measures what the run ran on. It uses the standard library alone and runs on every Python 3 from 3.9.
"""

from __future__ import annotations

import builtins
import io
import json
import linecache
import os
import platform
import sys
import traceback
from typing import Any

DRIVER = os.path.abspath(__file__)
SOURCE_QUERY = "select library_version, source_id from pragma_version()"


def flush() -> None:
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        import ctypes

        # A loaded library can print through C's buffers, which Python's flush does not reach.
        ctypes.CDLL(None).fflush(None)
    except (ImportError, OSError, AttributeError):
        pass


def write_to(fd: int) -> None:
    flush()
    os.dup2(fd, 1)
    os.dup2(fd, 2)


def users_traceback(error: BaseException) -> str:
    """The traceback of an error the file raised, without the driver's own frames."""
    tb = error.__traceback__
    while tb is not None and tb.tb_frame.f_code.co_filename == DRIVER:
        tb = tb.tb_next
    return "".join(traceback.format_exception(type(error), error, tb))


def exit_status(error: SystemExit) -> int:
    """The status Python exits with for the SystemExit, printing its message as Python does."""
    if error.code is None:
        return 0
    if isinstance(error.code, int):
        return error.code
    print(error.code, file=sys.stderr)
    return 1


def duckdb_of(module: Any) -> str:
    """The version and source id of the loaded duckdb, as PRAGMA version gives them, from a connection of its own that
    takes one thread and little memory."""
    failures = (getattr(module, "Error", RuntimeError), AttributeError, TypeError, ValueError, RuntimeError)
    try:
        connection = module.connect(":memory:", config={"threads": 1, "memory_limit": "64MB"})
        version, source = connection.execute(SOURCE_QUERY).fetchone()
        connection.close()
    except failures:
        version, source = getattr(module, "__version__", "unknown"), getattr(module, "__git_revision__", "unknown")
    return f"{str(version).removeprefix('v')} ({source})"


def packages() -> list[str]:
    """Each distribution the run loaded a module of, apart from duckdb and Python's own, with its version."""
    try:
        from importlib.metadata import (
            PackageNotFoundError,
            packages_distributions,
            version,
        )
    except ImportError:
        return []
    own = set(getattr(sys, "stdlib_module_names", ())) | set(sys.builtin_module_names)
    tops = {name.partition(".")[0] for name in list(sys.modules)} - own
    found = set()
    for names in (packages_distributions().get(top, []) for top in tops):
        found.update(name for name in names if name.lower().replace("_", "-") != "duckdb")
    listed = []
    for name in sorted(found, key=str.lower):
        try:
            listed.append(f"{name} {version(name)}")
        except PackageNotFoundError:
            listed.append(name)
    return listed


def measured() -> dict:
    found = {"python": platform.python_version()}
    if "duckdb" in sys.modules:
        found["duckdb"] = duckdb_of(sys.modules["duckdb"])
    loaded = packages()
    if loaded:
        found["packages"] = ", ".join(loaded)
    return found


def main(argv: list[str]) -> int:
    job_path, control_fd, *part_fds = argv[1:]
    with open(job_path, encoding="utf-8") as file:
        job = json.load(file)
    control = os.fdopen(int(control_fd), "w", encoding="utf-8")
    fds = [int(fd) for fd in part_fds]
    name = job["file"] or "<block>"
    parts = [code if code.endswith("\n") else code + "\n" for code in job["parts"]]

    def report(**fields: object) -> None:
        control.write(json.dumps(fields) + "\n")
        control.flush()

    linecache.cache[name] = (sum(map(len, parts)), None, "".join(parts).splitlines(True), name)
    sys.argv = [name]
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(line_buffering=True)
    status, compiled, offset = 0, [], 0
    for n, code in enumerate(parts, start=1):
        try:
            compiled.append(compile("\n" * offset + code, name, "exec", dont_inherit=True))
        except (SyntaxError, ValueError) as error:
            write_to(fds[n - 1])
            sys.stderr.write("".join(traceback.format_exception_only(type(error), error)))
            flush()
            report(part=n, end="compile", error=type(error).__name__)
            compiled, status = [], 1
            break
        offset += code.count("\n")
    namespace = {"__name__": "__main__", "__builtins__": builtins}
    for n, code in enumerate(compiled, start=1):
        write_to(fds[n - 1])
        os.close(fds[n - 1])
        # A part may open a file under the number the closed descriptor had, which the driver must not close later.
        fds[n - 1] = -1
        try:
            exec(code, namespace)  # noqa: S102
        except SystemExit as error:
            status = exit_status(error)
            flush()
            report(part=n, end="exit", status=status)
            break
        except BaseException as error:  # noqa: BLE001
            sys.stderr.write(users_traceback(error))
            flush()
            report(part=n, end="raised", error=type(error).__name__)
            status = 1
            break
        flush()
        report(part=n, end="ok")
    with open(os.devnull, "w") as quiet:
        write_to(quiet.fileno())
    for fd in fds:
        if fd >= 0:
            os.close(fd)
    report(measured=measured())
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv))
