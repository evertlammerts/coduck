"""Rule 14's one exception for the long options of other programs, in deploy/ and in the pages of docs/ (rule 575): a
long option may stand in a line of a fenced sh block of a Markdown file when the paragraph just above the block holds
the words "long option" and says why, and in a line of a shell file that is no comment when the comment just above it
does. Any other double hyphen there is a violation."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOUBLE = "-" * 2
LONG_OPTION = re.compile(r"(?<!\S)" + DOUBLE + r"[a-z][a-z-]*")
FENCE = "`" * 3


def fenced(lines: list[str]) -> dict[int, int]:
    """Each line inside a fenced block of a Markdown file, with the line of the fence that opens its block."""
    inside: dict[int, int] = {}
    opened = None
    for n, line in enumerate(lines):
        if line.strip().startswith(FENCE):
            opened = n if opened is None else None
        elif opened is not None:
            inside[n] = opened
    return inside


def reason_before(lines: list[str], n: int, comment: bool) -> str:
    """The paragraph just above line n, or for a shell line the comment lines just above it."""
    found: list[str] = []
    n -= 1
    while n >= 0 and not lines[n].strip() and not comment:
        n -= 1
    while n >= 0 and lines[n].strip() and (not comment or lines[n].lstrip().startswith("#")):
        found.insert(0, lines[n])
        n -= 1
    return " ".join(" ".join(found).split())


def refused(lines: list[str], markdown: bool) -> list[int]:
    """The index of each line, of a Markdown file or else of a shell file, that holds a double hyphen the exception
    does not let stand."""
    inside = fenced(lines) if markdown else {}
    found = []
    for n, line in enumerate(lines):
        if DOUBLE not in line:
            continue
        command = lines[inside[n]].strip().lstrip("`").split()[:1] == ["sh"] if n in inside else not markdown and not line.lstrip().startswith("#")
        options_only = LONG_OPTION.sub("", line).count(DOUBLE) == 0
        reason = reason_before(lines, inside[n], False) if n in inside else reason_before(lines, n, True)
        if not (command and options_only and "long option" in reason):
            found.append(n)
    return found


def violations(path: Path) -> list[str]:
    """Each line of the file, as PATH:LINE, that holds a double hyphen the exception does not let stand."""
    return [f"{path.relative_to(ROOT)}:{n + 1}" for n in refused(path.read_text().splitlines(), path.suffix == ".md")]
