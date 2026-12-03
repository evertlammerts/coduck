"""The header of a Markdown file, read and written, what is wrong with one, and why a file's bytes are no text.

The page reads headers with its own code (`page/core.js`); `tests/statecases.py` holds the cases both are tested on.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

FENCE = "-" * 3
# Only the space and the tab are space in a header, in the command and in the page alike.
BLANK = " \t"
KEY = re.compile(r"([A-Za-z][A-Za-z0-9-]*):(?: (.*))?", re.DOTALL)
ITEM = re.compile(r" {2}- ([^ \t].*)", re.DOTALL)
PULL_REQUEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+#[0-9]+")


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


def header_problems(header: Header, what: str) -> list[tuple[int, str]]:
    if header.unclosed:
        return [(1, "the header that opens here is never closed by a second line of three hyphens")]
    if header.crlf:
        return [(1, "the file has Windows line endings, and a header needs lines that end in a line feed alone")]
    if not header.present:
        return [(1, f"{what} opens with a header: its fields between two lines of three hyphens")]
    return list(header.problems)


def why_no_text(data: bytes) -> str | None:
    if b"\0" in data:
        return "it holds a NUL byte"
    try:
        data.decode()
    except UnicodeDecodeError:
        return "it is not UTF-8"
    return None
