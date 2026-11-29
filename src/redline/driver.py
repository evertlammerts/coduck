"""Runs the parts of one Python file for redline's server, rule 76, in the interpreter of whatever the file runs on.

Started as `python -I driver.py JOB CONTROL PART...` in the run's folder, which holds the file under its name: JOB is
a JSON file that holds that name and the code of each part, CONTROL the descriptor the driver reports on, one JSON
object per line, and each PART the descriptor that the standard output and error of that part go to, so that the
server never has to tell parts apart in one stream. The file is parsed once as a whole, so a syntax error anywhere
keeps it from running; each part then runs the statements that start in it, compiled with the file's own compiler
flags, in the namespace of the module __main__, as `python FILE` would run them, and an exception that is not caught
ends the file. What prints after the last part that ran, at exit included, goes with that part. After the parts it
measures what the run ran on. It uses the standard library alone and runs on every Python 3 from 3.9.
"""

from __future__ import annotations
import __future__

import ast
import bisect
import builtins
import io
import json
import linecache
import os
import platform
import sys
import traceback
import types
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
    tops = {name.partition(".")[0] for name in list(sys.modules) if isinstance(name, str)} - own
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


def future_flags(tree: ast.Module) -> int:
    """The compiler flags of the file's own __future__ imports, which a part compiled alone would not have."""
    flags = 0
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            for alias in node.names:
                flags |= getattr(__future__, alias.name).compiler_flag
    return flags


def no_later_docstrings(groups: list[list[ast.stmt]]) -> list[list[ast.stmt]]:
    """The parts' statements, a pass put before a string that opens any part but the one the file's first statement
    is in, since a part compiled as a module of its own would take that string for the file's docstring."""
    first = next((n for n, body in enumerate(groups) if body), None)
    for n, body in enumerate(groups):
        lead = body[0] if body else None
        if n != first and isinstance(lead, ast.Expr) and isinstance(lead.value, ast.Constant) and isinstance(lead.value.value, str):
            body.insert(0, ast.copy_location(ast.Pass(), lead))
    return groups


def first_line(node: ast.stmt) -> int:
    return min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])


def main(argv: list[str]) -> int:
    job_path, control_fd, *part_fds = argv[1:]
    with open(job_path, encoding="utf-8") as file:
        job = json.load(file)
    control = os.fdopen(int(control_fd), "w", encoding="utf-8")
    fds = [int(fd) for fd in part_fds]
    name, parts = job["file"], job["parts"]
    source = "".join(parts)
    starts = [1]
    for code in parts[:-1]:
        starts.append(starts[-1] + code.count("\n"))

    def part_of(line: int) -> int:
        return max(0, min(len(parts) - 1, bisect.bisect_right(starts, line) - 1))

    def report(**fields: object) -> None:
        control.write(json.dumps(fields) + "\n")
        control.flush()

    # Kept for tracebacks also when the file's folder is no longer the working folder.
    linecache.cache[name] = (len(source), None, source.splitlines(True), name)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(line_buffering=True)
    status, groups, flags = 0, [], 0
    try:
        tree = ast.parse(source, name)
        # What only compiling finds, such as a return outside a function, keeps the whole file from running too.
        compile(tree, name, "exec", dont_inherit=True)
        flags = future_flags(tree)
        groups = [[] for _ in parts]
        for node in tree.body:
            groups[part_of(first_line(node))].append(node)
        groups = no_later_docstrings(groups)
    except (SyntaxError, ValueError) as error:
        n = part_of(getattr(error, "lineno", None) or 1)
        write_to(fds[n])
        sys.stderr.write("".join(traceback.format_exception_only(type(error), error)))
        flush()
        report(part=n + 1, end="compile", error=type(error).__name__)
        status = 1
    main_module = types.ModuleType("__main__")
    main_module.__file__ = os.path.abspath(name)
    main_module.__dict__["__builtins__"] = builtins
    sys.modules["__main__"] = main_module
    sys.argv = [name]
    sys.path.insert(0, os.getcwd())
    for n, body in enumerate(groups):
        write_to(fds[n])
        os.close(fds[n])
        # A part may open a file under the number the closed descriptor had, which the driver must not close later.
        fds[n] = -1
        try:
            exec(compile(ast.Module(body=body, type_ignores=[]), name, "exec", flags=flags, dont_inherit=True), main_module.__dict__)  # noqa: S102
        except SystemExit as error:
            status = exit_status(error)
            flush()
            report(part=n + 1, end="exit", status=status)
            break
        except BaseException as error:  # noqa: BLE001
            sys.stderr.write(users_traceback(error))
            flush()
            report(part=n + 1, end="raised", error=type(error).__name__)
            status = 1
            break
        flush()
        report(part=n + 1, end="ok")
    for fd in fds:
        if fd >= 0:
            os.close(fd)
    try:
        found = measured()
    except Exception as error:  # noqa: BLE001
        report(measuring=f"{type(error).__name__}: {error}"[:2000])
    else:
        report(measured=found)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv))
