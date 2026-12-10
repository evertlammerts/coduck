"""Rule 512: the changelog ships in the package, one section for each version from 1.5.0 on, newest first, each under
a heading of its version and its date; `coduck changes` prints the section of the installed version, with -s every
section newer than a version, newest first, and with -j each as its version, date and text; and the section of 1.6.0
holds the table of what each command of 1.5.0 became, as `tests/commandcases.py` holds it, and the section of 1.7.0
the table of what became of the commands of 1.6.0 that went, rule 526."""

import datetime
import json
import re
import shutil
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest

import commandcases as cc

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "coduck"
CHANGELOG = PACKAGE / "CHANGELOG.md"
PYPROJECT = ROOT / "pyproject.toml"
HEADING = re.compile(r"## (\d+\.\d+\.\d+), (\d{4}-\d{2}-\d{2})")
FIRST = "1.5.0"
NO_VERSION = ["1.5", "1.5.0.1", "v1.5.0", "1.x.0", "latest", ""]
TABLE_RULE = re.compile(r"\|?(?:\s*:?-+:?\s*\|)+\s*:?-*:?\s*")
# What an agent of 1.5.0 types now in its loop on a review and on an issue.
LOOPS = [
    ("coduck", "-n", "NAME", "review", "show", "-u"),
    ("coduck", "-n", "NAME", "review", "wait", "-s", "VERSION"),
    ("coduck", "-n", "NAME", "issue", "show", "-u"),
    ("coduck", "-n", "NAME", "issue", "wait", "-s", "VERSION"),
]


class Section(NamedTuple):
    version: str
    date: str
    text: str


SAMPLE = [
    Section("1.6.10", "2027-03-02", "`coduck review comments` prints the threads of a review alone.\n\n### Refused now\n\n- `coduck review show -x`, which no version took."),
    Section("1.6.9", "2027-02-20", "`coduck state problems -j` names the line of each problem.\n\nNothing is refused that was taken before."),
    Section("1.6.2", "2027-01-15", "`coduck issue show -u ISSUE` leaves out a thread the caller resolved."),
    Section("1.6.0", "2026-12-09", "Every command names its thing first:\n\n- `coduck review new` where you typed `coduck open`;\n- `coduck server run` for the server."),
    Section("1.5.1", "2026-12-04", "`coduck held` lists a held action with the review it belongs to."),
    Section(FIRST, "2026-12-01", "One user runs CoDuck on several machines against one state repository."),
]
SAMPLE_VERSION = SAMPLE[0].version


def number(version: str) -> tuple[int, ...]:
    return tuple(map(int, version.split(".")))


def sections(text: str) -> tuple[list[Section], list[str]]:
    """The sections of a changelog in their order, each with the text below its heading, blank lines at its ends
    left out; and every heading of level two that is not of a version and a date."""
    found: list[Section] = []
    malformed: list[str] = []
    body: list[str] | None = None
    for line in [*text.split("\n"), "## end"]:
        if line.startswith("## "):
            if body is not None:
                found[-1] = found[-1]._replace(text="\n".join(body).strip("\n"))
            heading = HEADING.fullmatch(line)
            if heading is None and line != "## end":
                malformed.append(line)
            body = None if heading is None else []
            if heading is not None:
                found.append(Section(heading[1], heading[2], ""))
        elif body is not None:
            body.append(line)
    return found, malformed


def changelog() -> list[Section]:
    found, malformed = sections(CHANGELOG.read_text())
    assert malformed == [], "every heading of level two is a version and its date"
    return found


def installed_version() -> str:
    return tomllib.loads(PYPROJECT.read_text())["project"]["version"]


def rendered(kept: list[Section]) -> str:
    return "# What changed in the command\n\nFor someone who runs `coduck`, newest first.\n\n" + "".join(f"## {s.version}, {s.date}\n\n{s.text}\n\n" for s in kept)


def lines_of(kept: list[Section]) -> list[str]:
    return [line for s in kept for line in (f"## {s.version}, {s.date}", *s.text.split("\n")) if line.strip()]


def printed_lines(out: str) -> list[str]:
    return [line.rstrip() for line in out.split("\n") if line.strip()]


def as_json(kept: list[Section]) -> list[dict[str, str]]:
    return [{"version": s.version, "date": s.date, "text": s.text.strip()} for s in kept]


def loaded(out: str) -> list[dict[str, str]]:
    return [entry | {"text": entry["text"].strip()} if isinstance(entry.get("text"), str) else entry for entry in json.loads(out)]


def newer(kept: list[Section], version: str) -> list[Section]:
    return [s for s in kept if number(s.version) > number(version)]


def one_line_more(printed: list[str], expected: list[str]) -> str | None:
    """The one line the printed lines hold before or after the expected ones, or None where they hold no such line."""
    if printed[1:] == expected:
        return printed[0]
    if printed[:-1] == expected:
        return printed[-1]
    return None


@pytest.fixture
def package(tmp_path) -> Callable[[str, str], dict[str, str]]:
    """A copy of the package ahead of the installed one on the import path, with the changelog and the version given,
    so that what `changes` prints can only come from the changelog beside its own code."""

    def made(version: str, text: str) -> dict[str, str]:
        root = tmp_path / f"installed-{version}"
        shutil.copytree(PACKAGE, root / "coduck", ignore=shutil.ignore_patterns("__pycache__"))
        (root / "coduck" / "CHANGELOG.md").write_text(text)
        metadata = root / f"coduck-{version}.dist-info"
        metadata.mkdir()
        (metadata / "METADATA").write_text(f"Metadata-Version: 2.1\nName: coduck\nVersion: {version}\n")
        return {"PYTHONPATH": str(root)}

    return made


def test_the_version_of_the_package_has_a_section():
    """The changelog holds the section of the version pyproject.toml gives, so that no release goes out without one;
    its sections run from the newest to 1.5.0, each with a text and a date no later than the one above it."""
    kept = changelog()
    versions = [s.version for s in kept]
    dates = [datetime.date.fromisoformat(s.date) for s in kept]

    assert installed_version() in versions
    assert versions[-1:] == [FIRST]
    assert sorted(versions, key=number, reverse=True) == versions
    assert len(set(versions)) == len(versions)
    assert sorted(dates, reverse=True) == dates
    assert [s.version for s in kept if not s.text.strip()] == []


def test_changes_prints_the_section_of_this_version(coduck, tmp_path, package):
    this = next(s for s in changelog() if s.version == installed_version())
    sample = package(SAMPLE_VERSION, rendered(SAMPLE))
    older = package(SAMPLE[2].version, rendered(SAMPLE))

    assert coduck(tmp_path, "version", env=sample).out == f"coduck {SAMPLE_VERSION}\n", "the copy of the package stands before the installed one"

    printed = coduck(tmp_path, "changes")
    printed_by_the_copy = coduck(tmp_path, "changes", env=sample)
    printed_for_an_older_version = coduck(tmp_path, "changes", env=older)

    assert (printed.status, printed.err) == (0, "")
    assert printed_lines(printed.out) == lines_of([this])
    assert (printed_by_the_copy.status, printed_by_the_copy.err) == (0, "")
    assert printed_lines(printed_by_the_copy.out) == lines_of(SAMPLE[:1])
    assert printed_lines(printed_for_an_older_version.out) == lines_of(SAMPLE[2:3])


def test_changes_since_a_version_prints_every_newer_section(coduck, tmp_path, package):
    """Newer is by the numbers of a version, so 1.6.10 is newer than 1.6.9 and 1.10.0 newer than every section; a
    version the changelog has no section of counts as well as one it has."""
    sample = package(SAMPLE_VERSION, rendered(SAMPLE))
    since = ["1.6.9", "1.6.1", FIRST, SAMPLE_VERSION, "1.10.0"]

    printed = {version: coduck(tmp_path, "changes", "-s", version, env=sample) for version in since}
    since_first = coduck(tmp_path, "changes", "-s", FIRST)

    assert {version: (r.status, r.err) for version, r in printed.items()} == dict.fromkeys(since, (0, ""))
    assert {version: printed_lines(r.out) for version, r in printed.items() if version not in (SAMPLE_VERSION, "1.10.0")} == {
        "1.6.9": lines_of(SAMPLE[:1]),
        "1.6.1": lines_of(SAMPLE[:3]),
        FIRST: lines_of(SAMPLE[:-1]),
    }
    assert [version for version in (SAMPLE_VERSION, "1.10.0") if HEADING.search(printed[version].out)] == []
    assert (since_first.status, since_first.err) == (0, "")
    assert newer(changelog(), FIRST), "the changelog holds a version after 1.5.0"
    assert printed_lines(since_first.out) == lines_of(newer(changelog(), FIRST))


def test_changes_since_a_version_older_than_the_changelog_prints_all_of_it_and_says_where_it_starts(coduck, tmp_path, package):
    sample = package(SAMPLE_VERSION, rendered(SAMPLE))

    printed = {version: coduck(tmp_path, "changes", "-s", version, env=sample) for version in ("1.4.9", "0.9.0")}
    from_the_package = coduck(tmp_path, "changes", "-s", "1.4.0")
    told = {version: one_line_more(printed_lines(r.out), lines_of(SAMPLE)) for version, r in printed.items()}
    told_by_the_package = one_line_more(printed_lines(from_the_package.out), lines_of(changelog()))

    assert {version: (r.status, r.err) for version, r in printed.items()} == dict.fromkeys(printed, (0, ""))
    assert (from_the_package.status, from_the_package.err) == (0, "")
    assert None not in [*told.values(), told_by_the_package], "all the sections and one line more"
    assert [line for line in [*told.values(), told_by_the_package] if line is None or FIRST not in line or line.startswith("#")] == []


def test_changes_refuses_a_version_that_is_no_version(coduck, tmp_path, package):
    sample = package(SAMPLE_VERSION, rendered(SAMPLE))

    refused = {value: coduck(tmp_path, "changes", "-s", value, env=sample) for value in NO_VERSION}
    taken = coduck(tmp_path, "changes", "-s", "1.6.1", env=sample)

    assert (taken.status, taken.err) == (0, ""), "a version is taken, so what is refused is the value"
    assert {value: (r.status in (1, 2), r.out, "Traceback" in r.err) for value, r in refused.items()} == dict.fromkeys(NO_VERSION, (True, "", False))
    assert [value for value, r in refused.items() if value and repr(value) not in r.err and value not in r.err] == []


def test_changes_j_prints_each_section_as_its_version_date_and_text(coduck, tmp_path, package):
    sample = package(SAMPLE_VERSION, rendered(SAMPLE))
    asked = {(): SAMPLE[:1], ("-s", "1.6.1"): SAMPLE[:3], ("-s", "1.4.9"): SAMPLE, ("-s", SAMPLE_VERSION): []}

    printed = {args: coduck(tmp_path, "changes", "-j", *args, env=sample) for args in asked}
    from_the_package = coduck(tmp_path, "changes", "-j")

    assert {args: (r.status, r.err) for args, r in printed.items()} == dict.fromkeys(asked, (0, ""))
    assert {args: loaded(r.out) for args, r in printed.items()} == {args: as_json(kept) for args, kept in asked.items()}
    assert from_the_package.status == 0, from_the_package.err
    assert loaded(from_the_package.out) == as_json([s for s in changelog() if s.version == installed_version()])


def spelling(cell: str) -> tuple[str, ...] | None:
    """The words of the one code span of a cell of the table, without `coduck` before them and without the ... of
    GONE; None where the cell holds no code span or more than one."""
    spans = re.findall(r"`([^`]+)`", cell)
    if len(spans) != 1:
        return None
    words = tuple(word for word in spans[0].split() if word != cc.REST)
    return words[1:] if words[:1] == ("coduck",) else words


def table(text: str) -> tuple[list[tuple[tuple[str, ...] | None, tuple[str, ...] | None]], int]:
    """The rows of the Markdown table of a text, each as its first two cells, and the number of the line of the text
    where the table starts."""
    lines = text.split("\n")
    starts = [n for n in range(1, len(lines)) if lines[n - 1].lstrip().startswith("|") and TABLE_RULE.fullmatch(lines[n].strip())]
    assert len(starts) == 1, "the section holds one table"
    rows = []
    for line in lines[starts[0] + 1 :]:
        if not line.lstrip().startswith("|"):
            break
        cells = line.strip().strip("|").split("|")
        rows.append((spelling(cells[0]), spelling(cells[1]) if len(cells) > 1 else None))
    return rows, starts[0] - 1


def without_rest(words: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(word for word in words if word != cc.REST)


def gone_since(version: str) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """The rows of GONE whose spelling went in the version, each as the table writes it, sorted."""
    return sorted(((without_rest(one.old), without_rest(one.new)) for one in cc.GONE if one.since == version), key=repr)


def test_the_changelog_of_1_6_0_holds_every_command_that_changed():
    """The table of the section of 1.6.0 holds a row for each spelling of GONE that went in 1.6.0, the spelling of
    1.5.0 in its first cell and what it became in its second, and no other row: so the changelog and the tests cannot
    part."""
    (section,) = [s for s in changelog() if s.version == "1.6.0"]

    rows, _ = table(section.text)

    assert sorted(rows, key=repr) == gone_since("1.6.0")


def test_the_changelog_of_1_7_0_holds_every_command_that_changed():
    """Rule 526: the table of the section of 1.7.0 holds a row for each spelling of GONE that went in 1.7.0, coduck
    pr checkout among them, the spelling of 1.6.0 in its first cell and what it became in its second, and no other
    row; every row of GONE went in one of the two versions."""
    found = [s for s in changelog() if s.version == "1.7.0"]

    assert len(found) == 1, "the changelog has a section of 1.7.0"
    rows, _ = table(found[0].text)

    assert (("pr", "checkout"), ("gh", "pr", "checkout")) in gone_since("1.7.0")
    assert sorted(rows, key=repr) == gone_since("1.7.0")
    assert {one.since for one in cc.GONE} == {"1.6.0", "1.7.0"}


def test_the_changelog_of_1_6_0_says_the_loop_of_a_review_and_of_an_issue_before_its_table():
    (section,) = [s for s in changelog() if s.version == "1.6.0"]
    _, start = table(section.text)
    above = "\n".join(section.text.split("\n")[:start])

    spans = [tuple(span.split()) for span in re.findall(r"`([^`]+)`", " ".join(above.split()))]

    assert [loop for loop in LOOPS if not any(span[: len(loop)] == loop for span in spans)] == []
