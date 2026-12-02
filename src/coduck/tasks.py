"""The header of a Markdown file, read and written, the fields of epic and task files, and what is wrong with them.

The page reads the same files with its own code (`page/core.js` and `page/tasks.js`); `tests/taskcases.py` holds the
cases both are tested on. Which list items of an epic are its tasks is for the page alone to say: it reads the epic
as Markdown, which this module does not.
"""

from __future__ import annotations

import errno
import os
import re
import stat
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from coduck import git

FENCE = "-" * 3
EPIC, TASK = ".epic.md", ".task.md"
SUFFIXES = (EPIC, TASK)
STATES = ("todo", "in progress", "paused", "complete", "cancelled")
# Only the space and the tab are space in a header, in the command and in the page alike.
BLANK = " \t"
KEY = re.compile(r"([A-Za-z][A-Za-z0-9-]*):(?: (.*))?", re.DOTALL)
ITEM = re.compile(r" {2}- ([^ \t].*)", re.DOTALL)
PULL_REQUEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+#[0-9]+")
PROJECT = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


@dataclass(frozen=True)
class Field:
    """One field of a header: its key, the line it is on, counted from 1, and its value or, for a list, its items."""

    key: str
    line: int
    value: str | None = None
    items: tuple[str, ...] | None = None
    block: bool = False

    def values(self) -> list[tuple[int, str]]:
        """Each value with the line it is on: the items of a list, or the one value when it is not empty."""
        if self.items is None:
            return [(self.line, self.value)] if self.value else []
        return [(self.line + 1 + i if self.block else self.line, item) for i, item in enumerate(self.items)]


@dataclass(frozen=True)
class Header:
    """The header of a file, rule 24. A file has one when its first line is three hyphens and a later line is too;
    end is that later line, counted from 0. A first line of three hyphens with no later one is an unclosed header,
    and one that ends in a carriage return opens a file with Windows line endings: neither is a header."""

    present: bool = False
    unclosed: bool = False
    crlf: bool = False
    end: int = -1
    fields: tuple[Field, ...] = ()
    problems: tuple[tuple[int, str], ...] = ()

    @property
    def ok(self) -> bool:
        return self.present and not self.problems

    @property
    def body(self) -> int:
        """The first line after the header, counted from 0."""
        return self.end + 1 if self.present else 0

    def get(self, key: str) -> Field | None:
        return next((f for f in self.fields if f.key == key), None) if self.ok else None


def unquoted(value: str) -> str:
    text = value.strip(BLANK)
    return text[1:-1] if len(text) >= 2 and text[0] in "\"'" and text[-1] == text[0] else text


def why_unreadable(line: str) -> str:
    if not line.strip(BLANK):
        return "an empty line inside the header"
    if line.lstrip(BLANK).startswith("#"):
        return "a comment, which the header does not take"
    if line[0] in BLANK:
        return "an indented line that is no list item"
    return "not a field in the form key: value"


def parse_header(text: str) -> Header:
    lines = text.split("\n")
    if lines[0] != FENCE:
        return Header(crlf=lines[0] == FENCE + "\r")
    if FENCE not in lines[1:]:
        return Header(unclosed=True)
    end = lines.index(FENCE, 1)
    fields: list[Field] = []
    problems: list[tuple[int, str]] = []
    seen: set[str] = set()
    at = 1
    while at < end:
        match = KEY.fullmatch(lines[at])
        if match is None:
            problems.append((at + 1, why_unreadable(lines[at])))
            at += 1
            continue
        key, rest = match[1], (match[2] or "").strip(BLANK)
        if key in seen:
            problems.append((at + 1, f"the field {key} appears twice"))
        seen.add(key)
        if not rest:
            items = []
            while at + 1 + len(items) < end and (item := ITEM.fullmatch(lines[at + 1 + len(items)])):
                items.append(unquoted(item[1]))
            fields.append(Field(key, at + 1, items=tuple(items), block=True))
            at += 1 + len(items)
        elif rest.startswith("["):
            if not rest.endswith("]"):
                problems.append((at + 1, "a list that opens with [ and never closes"))
            inside = rest.removeprefix("[").removesuffix("]").strip(BLANK)
            fields.append(Field(key, at + 1, items=tuple(unquoted(item) for item in inside.split(",")) if inside else ()))
            at += 1
        else:
            fields.append(Field(key, at + 1, value=unquoted(rest)))
            at += 1
    return Header(True, False, False, end, tuple(fields), tuple(problems))


def quoted(text: str, one_value: bool) -> str:
    """A value or an item as the header holds it, rule 92: in quotes where parse_header would otherwise read it as
    something else, when an end is blank, when it starts and ends with one quote character, or when the value of a
    one value field opens a bracket. The quote is the one that does not stand at either end."""
    if text and text[0] not in BLANK and text[-1] not in BLANK and not (len(text) >= 2 and text[0] in "\"'" and text[-1] == text[0]) and not (one_value and text.startswith("[")):
        return text
    mark = "'" if text.startswith('"') or text.endswith('"') else '"'
    return f"{mark}{text}{mark}"


def writable(text: str) -> bool:
    """Whether a value or an item fits the one line that the header writer gives it."""
    return "\n" not in text and "\r" not in text


def field_lines(key: str, value: str | Sequence[str] | None) -> list[str]:
    """The lines of a field as CoDuck writes it, rule 92: key: value for a value, the key and one line per item for a
    list, and none for None or a list with no items."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", key) or not all(writable(text) for text in ([value] if isinstance(value, str) else value or [])):
        raise ValueError(f"a field is a key of letters, digits and hyphens with values of one line each: {key!r}, {value!r}")
    if isinstance(value, str):
        return [f"{key}: {quoted(value, True)}"]
    return [f"{key}:", *(f"  - {quoted(item, False)}" for item in value)] if value else []


def with_field(text: str, key: str, value: str | Sequence[str] | None) -> str:
    """The text with one field of its header written, rule 92, and every other byte as it was. A field that is there
    has its line, and the lines of its items, replaced where they stand; a new one goes before the closing line; a
    file without a header gains one, and a header left with no field goes, unless a line of three hyphens would then
    stand first and open a header the text never had: then the empty header stays. Raises ValueError for a header
    that parse_header cannot read, which CoDuck never rewrites."""
    header = parse_header(text)
    if header.unclosed or header.crlf or header.problems:
        raise ValueError("a field is written only into a header that can be read, or into a file without one")
    lines = field_lines(key, value)
    if not header.present:
        return "".join(f"{line}\n" for line in [FENCE, *lines, FENCE]) + text if lines else text
    rows = text.split("\n")
    old = header.get(key)
    start = header.end if old is None else old.line - 1
    end = start if old is None else start + 1 + (len(old.items or ()) if old.block else 0)
    rows[start:end] = lines
    if old is not None and not lines and len(header.fields) == 1 and rows[2:3] != [FENCE] and rows[2:3] != [FENCE + "\r"]:
        del rows[0:2]
    return "\n".join(rows)


def repo_path(doc: str, target: str) -> str | None:
    """The path from the repo's root that target names from the file doc, or None when it leaves the repo; a leading
    slash starts at the root."""
    parts = [] if target.startswith("/") else doc.split("/")[:-1]
    for part in target.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part and part != ".":
            parts.append(part)
    return "/".join(parts)


class Unknown(Exception):
    """A name given to check that names no epic or task file and no folder of the worktree."""


def header_problems(header: Header, what: str) -> list[tuple[int, str]]:
    if header.unclosed:
        return [(1, "the header that opens here is never closed by a second line of three hyphens")]
    if header.crlf:
        return [(1, "the file has Windows line endings, and a header needs lines that end in a line feed alone")]
    if not header.present:
        return [(1, f"{what} opens with a header: its fields between two lines of three hyphens")]
    return list(header.problems)


def waits_for(files: Mapping[str, str], path: str) -> list[tuple[int, str, str | None]]:
    """What a task waits for: each entry's line, its text and the task file it names, None when it names none. An
    entry is a path as written, from the task's folder or, with a leading slash, from the repo's root."""
    waits = parse_header(files[path]).get("waits-for")
    found = []
    for line, raw in waits.values() if waits else []:
        target = repo_path(path, raw)
        found.append((line, raw, target if target is not None and target.endswith(TASK) and target in files else None))
    return found


def waits_in_a_circle(files: Mapping[str, str], path: str) -> bool:
    seen: set[str] = set()
    stack = [target for _, _, target in waits_for(files, path) if target]
    while stack:
        task = stack.pop()
        if task == path:
            return True
        if task not in seen:
            seen.add(task)
            stack.extend(target for _, _, target in waits_for(files, task) if target)
    return False


def task_problems(files: Mapping[str, str], path: str) -> list[tuple[int, str]]:
    """What is wrong with a task file, rule 25; files holds every epic and task file by its path in the repo."""
    header = parse_header(files[path])
    if not header.ok:
        return header_problems(header, "a task file")
    problems: list[tuple[int, str]] = []
    state = header.get("state")
    if state is None or not state.values():
        problems.append((1, "the header has no state"))
    elif state.items is not None:
        problems.append((state.line, "state takes one value"))
    elif state.value not in STATES:
        problems.append((state.line, f'"{state.value}" is no state; a state is one of {", ".join(STATES)}'))
    for line, raw, target in waits_for(files, path):
        if target is None:
            problems.append((line, f"it waits for {raw}, which is no task file"))
    waits = header.get("waits-for")
    if waits and waits_in_a_circle(files, path):
        problems.append((waits.line, "it waits for itself through the tasks it waits for"))
    requests = header.get("pull-requests")
    for line, raw in requests.values() if requests else []:
        if not PULL_REQUEST.fullmatch(raw):
            problems.append((line, f'"{raw}" is no pull request in the form owner/repo#N'))
    return sorted(problems)


def epic_problems(files: Mapping[str, str], path: str) -> list[tuple[int, str]]:
    """What is wrong with an epic file's header, rule 25. An epic needs no header."""
    header = parse_header(files[path])
    problems = header_problems(header, "an epic file") if header.unclosed or header.crlf or header.problems else []
    project = header.get("project")
    if project is not None and (project.items is not None or not PROJECT.fullmatch(project.value or "") or len(project.value or "") > 64):
        shown = project.value if project.items is None else ", ".join(project.items)
        problems.append((project.line, f'"{shown}" is no project name: lowercase letters and digits in words joined by single hyphens'))
    return sorted(problems)


def problems_of(files: Mapping[str, str], path: str) -> list[tuple[int, str]]:
    return task_problems(files, path) if path.endswith(TASK) else epic_problems(files, path)


def is_plain(file: Path) -> bool:
    """Whether the path, given whole from a folder that is no link, names a file with no link on the way: no link
    is followed, so nothing outside the worktree is read. A file that cannot be looked at counts as one, and check
    says so where it reads it."""
    try:
        mode = os.lstat(file).st_mode
    except PermissionError:
        return True
    except OSError:
        return False
    return stat.S_ISREG(mode) and os.path.realpath(file) == str(file)


def read_plain(file: Path) -> bytes:
    """The bytes of a plain file. What is opened is looked at again, since the path can name something else by now:
    a link is not followed, and a pipe is not waited for."""
    fd = os.open(file, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(errno.EINVAL, "It is no plain file")
        with os.fdopen(fd, "rb", closefd=False) as opened:
            return opened.read()
    finally:
        os.close(fd)


def why_no_text(data: bytes) -> str | None:
    if b"\0" in data:
        return "it holds a NUL byte"
    try:
        data.decode()
    except UnicodeDecodeError:
        return "it is not UTF-8"
    return None


class Worktree(Mapping[str, str]):
    """The task files of a worktree, as a task can wait for them, by their paths from its top folder: every plain
    file there with such a name that holds text, ignored by git or not, each read when it is first asked for. A file
    that cannot be read counts, and stands as an empty one for the tasks that wait for it: that it cannot be read
    is a problem of its own."""

    def __init__(self, top: Path) -> None:
        self.top = top
        self.loaded: dict[str, bytes | OSError] = {}

    def holds(self, path: str) -> bool:
        """Whether the path names an epic or task file that check reads: a plain file with such a name."""
        return path.endswith(SUFFIXES) and is_plain(self.top / path)

    def load(self, path: str) -> bytes | OSError:
        if path not in self.loaded:
            try:
                self.loaded[path] = read_plain(self.top / path)
            except OSError as error:
                self.loaded[path] = error
        return self.loaded[path]

    def __contains__(self, path: object) -> bool:
        if not isinstance(path, str) or not self.holds(path):
            return False
        data = self.load(path)
        return isinstance(data, OSError) or why_no_text(data) is None

    def __getitem__(self, path: str) -> str:
        data = self.load(path)
        return "" if isinstance(data, OSError) else data.decode("utf-8", errors="replace")

    def __iter__(self):
        return iter(self.loaded)

    def __len__(self) -> int:
        return len(self.loaded)


def file_problems(files: Worktree, path: str) -> list[tuple[int, str]]:
    """What check reports for one file: that it cannot be read, that it is no text, or what is wrong in it."""
    data = files.load(path)
    if isinstance(data, OSError):
        return [(1, f"the file cannot be read: {data.strerror}")]
    if why := why_no_text(data):
        return [(1, f"the file is no text: {why}")]
    return problems_of(files, path)


def is_there(path: Path) -> bool:
    """Whether something is at the path, also when it cannot be looked at."""
    try:
        os.lstat(path)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def is_folder(path: Path) -> bool:
    """Whether the path is a folder. One that cannot be looked at is taken for a folder unless it is named as an
    epic or a task file is, so that what lies below a folder that cannot be entered is still asked for."""
    try:
        return stat.S_ISDIR(os.stat(path).st_mode)
    except PermissionError:
        return not path.name.endswith(SUFFIXES)
    except OSError:
        return False


def named(here: Path, top: Path, name: str) -> Path:
    """The file or folder a name of check stands for, looked at part by part as the name is given: every part
    exists, every part before another is a folder, and none inside the worktree is a link."""
    if not name:
        raise Unknown("a name is empty")
    at = Path("/") if name.startswith("/") else here
    for part in name.strip("/").split("/") if name.strip("/") else []:
        if not is_folder(at):
            raise Unknown(f"there is no file or folder {name}")
        if part in ("", "."):
            continue
        at = at.parent if part == ".." else at / part
        if os.path.islink(at):
            if at.is_relative_to(top):
                raise Unknown(f"{name} is reached through a link, and check follows none")
            at = at.resolve()
        if not is_there(at):
            raise Unknown(f"there is no file or folder {name}")
    if name.endswith("/") and not is_folder(at):
        raise Unknown(f"there is no file or folder {name}")
    return at


def check(cwd: Path, names: list[str]) -> tuple[list[str], list[str]]:
    """Reads the epic and task files the names cover in the worktree of cwd, and answers the files it read and their
    problems as lines `path:line: problem`, paths as given from cwd: rule 30. A name is an epic or task file, or a
    folder, which stands for the files below it that git tracks or would add; no name is the current folder. Every
    name is looked at as it is given, before any file is read."""
    try:
        top = git.toplevel(cwd).resolve()
    except git.GitError:
        raise Unknown("check reads the epic and task files of a git worktree, and this folder is in none") from None
    here = cwd.resolve()
    files = Worktree(top)
    wanted: list[str] = []
    listed: list[str] | None = None
    for name in names or ["."]:
        target = named(here, top, name)
        if not target.is_relative_to(top):
            raise Unknown(f"{name} is outside this worktree")
        inside = target.relative_to(top).as_posix()
        if is_folder(target):
            if listed is None:
                listed = sorted(git.worktree_files(top))
            wanted.extend(path for path in listed if (inside == "." or path.startswith(inside + "/")) and files.holds(path))
        elif not files.holds(inside):
            raise Unknown(f"{name} is no epic or task file: a file whose name ends in {EPIC} or {TASK}")
        else:
            wanted.append(inside)
    read = list(dict.fromkeys(wanted))
    shown = {path: (top / path).relative_to(here, walk_up=True).as_posix() for path in read}
    return [shown[path] for path in read], [f"{shown[path]}:{line}: {problem}" for path in read for line, problem in file_problems(files, path)]
