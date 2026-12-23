"""Rule 512: the changelog ships in the package, one section for each version from 1.5.0 on, newest first, each under
a heading of its version and its date; `coduck changes` prints the section of the installed version, with -s every
section newer than a version, newest first, and with -j each as its version, date and text; and the section of 1.6.0
holds the table of what each command of 1.5.0 became, as `tests/commandcases.py` holds it, and the section of 1.7.0
the table of what became of the commands of 1.6.0 that went, rule 526. The section of 1.12.0 is held to the code
where it quotes it: the texts that it gives as refused and as taken to the filter of an issue, and the keys of
`links` that it names to the document of a plan. So is the section of 1.12.1: the refusals whose words or place it
gives as changed, each with the place that it gives that text now and the place that it gives it for the version
before, those it gives as kept and the texts it gives as taken to the filter of an issue; the line of a refused
summary to `coduck gh sync setup`; and the sentences of the page that it quotes to the words that the tests of the
page hold the page to, which this file takes from those tests."""

import datetime
import json
import re
import shutil
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest
import test_page_filter_field as ff
import test_page_filter_views as fv

import commandcases as cc
from coduck import filters, issues, syncplan, syncrun, syncsetup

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


# What the section of 1.12.0 shows of the filter language. Each text that it gives as refused, with the words of the
# refusal where the section quotes them, cut off by ... where it quotes their start alone.
REFUSED_IN_1_12_0 = (
    ("label:", 'a value is missing at 7, after "label:"'),
    ("lable:bug", '"lable" at 1 is no attribute of an issue: a filter names assignee, author, ...'),
    ("state:open", None),
    ("fix:this", None),
    ("fix: the bar", 'a value is missing at 5, after "fix:"'),
    ('a"b', None),
    ('""', None),
    ("x)", None),
    ("f(x)", None),
    ("()", None),
    ("a - b", None),
    ("OR", None),
    ("fold AND", None),
    ("NOT", None),
)
# The text whose refusal changed its words in the version after 1.12.0, so that the words the section quotes for it
# are held to the section alone, and the text is still held to be refused.
REWORDED_AFTER_1_12_0 = "fix: the bar"
# The words of a refusal that the section quotes without its text, as the note under the field says them.
WORDS_ALONE_IN_1_12_0 = (("label:core OR", "OR at 12 has no term after it"),)
# Each text that it gives as a filter that the language takes.
TAKEN_IN_1_12_0 = (
    "label:core no:twin is:open",
    "label:core no:twin",
    "label:core",
    "label:core,p1",
    "label:core label:p1",
    "is:open",
    "is:closed",
    "is:blocked",
    "parent:412",
    "-milestone:1.12.0",
    'state:todo,"in progress"',
    "fold list",
    "no:twin is:open -state:inbox,proposed",
    "(label:core OR label:page) is:open",
    "project:3 no:assignee",
    "updated:2026-12-01..2026-12-21 -label:core",
    "product:1 state:todo label:core",
    "-label:core",
    "-label:core no:twin",
    "-h",
    "-fold",
    "fold OR bar",
    "strasse",
    "ß",
    "no:twin product:2-client -state:inbox,proposed label:shared",
)
# Each text that it gives as searched for as it is written, with the characters that are searched for.
AS_WRITTEN_IN_1_12_0 = (
    ("10:30", "10:30"),
    ("don't", "don't"),
    ("and", "and"),
    ('"list bar"', "list bar"),
    ('"fix:this"', "fix:this"),
    ('"-fold"', "-fold"),
    ('"f(x)"', "f(x)"),
    ('"OR"', "OR"),
    ('"fix: the bar"', "fix: the bar"),
)
# Each text with a word of the language in capitals whose meaning it gives, and the same filter without that word.
IN_CAPITALS_IN_1_12_0 = (("fold AND bar", "fold bar"), ("NOT fold", "-fold"))
# The line of the error of the command as the section shows it, and the filter that it is the refusal of.
ERROR_LINE_IN_1_12_0 = ("lable:bug", 'coduck issue list: error: -q: "lable" at 1 is no attribute of an issue: a filter names assignee, author, ...')


def said_by(version: str) -> tuple[str, list[str]]:
    """The section of a version with each run of blanks and line ends as one blank, and its code spans."""
    (section,) = [s for s in changelog() if s.version == version]
    said = " ".join(section.text.split())
    return said, re.findall(r"`([^`]+)`", said)


def said_by_1_12_0() -> tuple[str, list[str]]:
    return said_by("1.12.0")


def filters_shown(spans: list[str]) -> set[str]:
    """The texts that code spans show as a filter: a span as it is, and the argument after -q of a span that shows
    the command, without the quotes that the shell takes from around it."""
    arguments = [span.partition("-q ")[2] for span in spans if "-q " in span]
    return {*spans, *(one[1:-1] if len(one) > 1 and one[0] == one[-1] == '"' else one for one in arguments)}


def read(text: str) -> dict | str:
    """What the filter of an issue makes of a text: its tree in the JSON form, or the words of its refusal."""
    try:
        return filters.as_json(issues.issue_filter(text))
    except filters.Invalid as refused:
        return refused.words


def quoted_truly(made: dict | str, quoted: str) -> bool:
    """Whether a text is refused with the words quoted, or with words that start as they do where ... cuts them."""
    return isinstance(made, str) and (made.startswith(quoted.removesuffix(cc.REST)) if quoted.endswith(cc.REST) else made == quoted)


def test_the_changelog_of_1_12_0_gives_as_refused_and_as_taken_what_the_language_refuses_and_takes(coduck, tmp_path):
    """The section of 1.12.0 shows each text of the tables above, as a code span or as the argument after -q of a
    command in one, and the filter of an issue does with each what the section says: it refuses those given as
    refused, with the words that the section quotes, but for the one text whose refusal changed its words since
    (`REWORDED_AFTER_1_12_0`); it takes those given as taken; a text given as searched for as
    it is written is one word of those characters; `AND` between two terms and `NOT` before one mean what a blank
    and a minus mean; and the command refuses with the line that the section shows, exit 2. So the notice of the
    release and the language cannot part."""
    said, spans = said_by_1_12_0()
    shown = filters_shown(spans)
    refused = {text: read(text) for text, _ in REFUSED_IN_1_12_0}
    quoted = [(text, words) for text, words in (*REFUSED_IN_1_12_0, *WORDS_ALONE_IN_1_12_0) if words is not None]
    given = [*refused, *TAKEN_IN_1_12_0, *(text for text, _ in (*AS_WRITTEN_IN_1_12_0, *IN_CAPITALS_IN_1_12_0))]
    text, line = ERROR_LINE_IN_1_12_0

    at_the_command = coduck(tmp_path, "issue", "list", "-q", text)

    assert [text for text in given if text not in shown] == []
    assert [text for text, made in refused.items() if not isinstance(made, str)] == []
    assert [(text, words) for text, words in quoted if words.removesuffix(cc.REST) not in said or (text != REWORDED_AFTER_1_12_0 and not quoted_truly(read(text), words))] == []
    assert [text for text in TAKEN_IN_1_12_0 if isinstance(read(text), str)] == []
    assert [text for text, characters in AS_WRITTEN_IN_1_12_0 if read(text) != {"attribute": filters.TEXT, "op": "holds", "values": [characters]}] == []
    assert [text for text, same in IN_CAPITALS_IN_1_12_0 if isinstance(read(text), str) or read(text) != read(same)] == []
    assert line in spans
    assert (at_the_command.status, at_the_command.out) == (2, "")
    assert at_the_command.err.rstrip("\n").rsplit("\n", 1)[-1].startswith(line.removesuffix(cc.REST))


def test_the_changelog_of_1_12_0_names_the_keys_of_the_links_of_a_plan():
    """The section of 1.12.0 names, for a script that reads `coduck gh sync plan -j`, each key that the links of a
    plan hold, the two links and the keys that stand beside them only where the list can differ from the plan
    (`syncplan.LINK_CAVEATS`), and no other; and it quotes the words that say which issues a filter cannot leave
    out as the plan says them."""
    _, spans = said_by_1_12_0()
    named = {span.removeprefix("links.") for span in spans if span.startswith("links.")}

    assert named == {"local", "github", *syncplan.LINK_CAVEATS}
    assert [words for words in (syncrun.A_PART, syncrun.OTHER_CASE, syncrun.ONLY_SAID) if words not in spans] == []


# What the section of 1.12.1 shows of the filter language. Each text whose refusal ends with how a quote is written
# as a character, with its place and the words that it had before, which the section quotes, and the clause that
# stands after them now.
WITH_THE_CLAUSE_IN_1_12_1 = (
    ('Say "hello', 5, "the quote at 5 is never closed"),
    ('5" screen', 2, "the quote at 2 opens in the middle of a word: text in quotes starts a term or a value"),
    ('"Say "hello" on start"', 7, "the character at 7 goes on right after text in quotes, which ends a term or a value"),
)
CLAUSE_IN_1_12_1 = '; a quote meant as a character stands inside quotes as \\"'
# Each text that it gives as refused at its colon, with the place of that colon and the text of the table below
# as which the version before refused it, so at the place of that one; and what the words say after the place.
AT_THE_COLON_IN_1_12_1 = (("fix: the bar", 4, "fix:"), ("Fix: the bar", 4, "Fix:the bar"), ("label: core", 6, "label:"), ("no: label", 3, "no:"))
# The one of them that the opening names too: the case of the file of cases that changed its place.
MOVED_IN_THE_CASES_IN_1_12_1 = "label: core"
COLON_AT_IN_1_12_1 = "the colon at "
AFTER_THE_COLON_IN_1_12_1 = "is followed by a blank: a condition goes on right after its colon, and a word with a colon stands in quotes"
# The group of its points that gives the refusals, where a text stands before the place of its colon.
REFUSALS_IN_1_12_1 = "The refusals of a filter"
# Each text that it gives as refused as before, with the words that it quotes, cut off by ... where it quotes their
# start alone: the words with which the version before refused the four texts above.
AS_BEFORE_IN_1_12_1 = (
    ("fix:", 5, 'a value is missing at 5, after "fix:"'),
    ("label:", 7, 'a value is missing at 7, after "label:"'),
    ("no:", 4, 'the name of an attribute is missing at 4, after "no:"'),
    ("Fix:the bar", 1, '"Fix" at 1 is no name of an attribute, ...'),
)
# Each text that it gives as searched for as it is written, with the characters that are searched for, and the
# text that it gives as two words, with the two.
AS_WRITTEN_IN_1_12_1 = (('"Say \\"hello"', 'Say "hello'), ('"fix: the bar"', "fix: the bar"))
TWO_WORDS_IN_1_12_1 = ("10: 30", ("10:", "30"))
# The two filters that the section names for the line of the error of the command.
AT_THE_COMMAND_IN_1_12_1 = ("fix: the bar", 'Say "hello')
# The two groups of its points that are about the page, where a sentence of the page stands in double quotes. Each
# sentence that they give as what the page says now, in the words that the tests of the page hold the page to: TEXT,
# NAME and N stand where the page puts a text, the name of a view and a number, and ... where it puts the words of
# a failure.
ON_THE_PAGE_IN_1_12_1 = ("A filter that the server could not be asked about", "The search field and the pinned views")
SAID_BY_THE_PAGE_IN_1_12_1 = (
    fv.NOT_READ,
    f"{fv.VIEW_NOT_ASKED}: ...",
    fv.ASKS_AGAIN,
    f"{ff.NOT_ASKED}...",
    ff.NO_ROW_UNTIL,
    ff.NO_ROW_SINCE,
    ff.NOT_ASKED_YET,
    ff.TOO_LONG,
    ff.NO_NAMES,
    ff.QUOTES,
    f"No issue here is kept by TEXT {ff.KEEPS_NOTHING}",
    f"No issue in the inbox is kept by TEXT {ff.KEEPS_NOTHING}".partition(". ")[0] + ".",
    fv.pinned_refused("NAME"),
    fv.view_refused("NAME"),
    fv.MEND,
    fv.too_long("N"),
)
# Each sentence that they give as what the page of the version before said, which is held to the section alone.
SAID_BY_THE_PAGE_BEFORE_1_12_1 = (
    "CoDuck could not read the state repository: ...",
    "CoDuck could not read the state repository: ... The page shows what it read before, and reads again on the next poll.",
    "No issue here is kept by TEXT. A word, a label or a name that no issue holds is no mistake, so check how it is written.",
    "Open the view, mend the text and pin it again; then unpin this one.",
)
GROUP = re.compile(r"\*\*(.+):\*\*")


def refusal(text: str) -> tuple[int, str] | None:
    """The place and the words with which the filter of an issue refuses a text, or None where it takes it."""
    try:
        issues.issue_filter(text)
    except filters.Invalid as refused:
        return refused.place, refused.words
    return None


def groups_of(version: str) -> dict[str, str]:
    """The groups of the points of a section by their headings, the lines in bold that end with a colon: the text
    of each with each run of blanks and line ends as one blank."""
    (section,) = [s for s in changelog() if s.version == version]
    found: dict[str, str] = {}
    heading = None
    for line in section.text.split("\n"):
        named = GROUP.fullmatch(line)
        if named is not None:
            heading = named[1]
            found[heading] = ""
        elif heading is not None:
            found[heading] += f" {line}"
    return {heading: " ".join(text.split()) for heading, text in found.items()}


def following(spans: list[str], text: str) -> list[str]:
    """The code spans after the one that first shows a text, or none where no span shows it."""
    return spans[spans.index(text) + 1 :] if text in spans else []


def in_quotes(text: str) -> list[str]:
    """What a text gives in double quotes, its code spans left out, since a span may hold a quote of its own."""
    return re.findall(r'"([^"]+)"', re.sub(r"`[^`]+`", "", text))


def alone(number: int) -> str:
    """The pattern of a number that stands by itself: after a blank or at the start, and with no digit after it,
    nor a point and a digit. So a digit set before or after it, which makes another number, is no match."""
    return rf"(?<!\S){number}(?!\d|\.\d)"


def test_the_changelog_of_1_12_1_gives_each_refusal_as_the_language_says_it_now(coduck, tmp_path):
    """The section of 1.12.1 shows each text of the tables above as a code span, and the filter of an issue does
    with each what the section says. A text whose refusal got the clause on a quote is refused at the place it
    had, in the words that the section quotes for the version before and the clause after them. A word, a colon
    and a blank are refused at the colon, in the words that the section quotes, and the section gives each such
    text its own place twice: in the group on the refusals the first code span that names a colon after the one
    that first shows the text names its colon, and the sentence on the place that the route answers gives the
    text that place and, as the place it had, the one of the text as which the version before refused it. The
    opening gives the same two places to the one of them that is the case of the file of cases which changed its
    place. In those two sentences a place is a number that stands by itself (`alone`), so that a number with a
    digit more, before or after, is not taken for it. A text given as refused as before is refused in the words
    quoted, at their place; a text given as searched for as it is written is one word of those characters; and
    `10: 30` is two words, the two that the section shows right after it. The command refuses with those words
    after `-q:` in the last line of its error, exit 2. So the notice of the release and the language cannot
    part."""
    said, spans = said_by("1.12.1")
    shown = filters_shown(spans)
    of_refusals = re.findall(r"`([^`]+)`", groups_of("1.12.1")[REFUSALS_IN_1_12_1])
    given = [text for table in (WITH_THE_CLAUSE_IN_1_12_1, AT_THE_COLON_IN_1_12_1, AS_BEFORE_IN_1_12_1, AS_WRITTEN_IN_1_12_1) for text, *_ in table]
    colon = {text: next((span for span in following(of_refusals, text) if span.startswith(COLON_AT_IN_1_12_1)), None) for text, *_ in AT_THE_COLON_IN_1_12_1}
    had = {text: place for text, place, _ in AS_BEFORE_IN_1_12_1}
    places = [(text, alone(place), alone(had[as_before])) for text, place, as_before in AT_THE_COLON_IN_1_12_1]
    word = {"attribute": filters.TEXT, "op": "holds"}

    at_the_command = {text: coduck(tmp_path, "issue", "list", "-q", text) for text in AT_THE_COMMAND_IN_1_12_1}

    assert [text for text in (*given, TWO_WORDS_IN_1_12_1[0]) if text not in shown] == []
    assert [text for text, place, before in WITH_THE_CLAUSE_IN_1_12_1 if before not in spans or refusal(text) != (place, before + CLAUSE_IN_1_12_1)] == []
    assert CLAUSE_IN_1_12_1 in spans and WITH_THE_CLAUSE_IN_1_12_1[0][2] + CLAUSE_IN_1_12_1 in spans
    assert [text for text, place, _ in AT_THE_COLON_IN_1_12_1 if refusal(text) != (place, f"{COLON_AT_IN_1_12_1}{place} {AFTER_THE_COLON_IN_1_12_1}")] == []
    assert [(text, colon[text]) for text, place, _ in AT_THE_COLON_IN_1_12_1 if colon[text] not in (f"{COLON_AT_IN_1_12_1}{place}", f"{COLON_AT_IN_1_12_1}{place} {AFTER_THE_COLON_IN_1_12_1}")] == []
    assert [text for text, now, before in places if re.search(rf"{now} for `{re.escape(text)}`, where it was {before}", said) is None] == []
    assert [text for text, now, before in places if re.search(rf"`{re.escape(text)}` is refused at {now}, its colon, where it was refused at {before}", said)] == [MOVED_IN_THE_CASES_IN_1_12_1]
    assert f"{COLON_AT_IN_1_12_1}4 {AFTER_THE_COLON_IN_1_12_1}" in spans
    assert [text for text, place, words in AS_BEFORE_IN_1_12_1 if words not in spans or (refusal(text) or (0, ""))[0] != place or not quoted_truly(read(text), words)] == []
    assert [text for text, characters in AS_WRITTEN_IN_1_12_1 if read(text) != word | {"values": [characters]}] == []
    assert read(TWO_WORDS_IN_1_12_1[0]) == {"and": [word | {"values": [one]} for one in TWO_WORDS_IN_1_12_1[1]]}
    assert following(of_refusals, TWO_WORDS_IN_1_12_1[0])[:2] == list(TWO_WORDS_IN_1_12_1[1])
    assert {text: (r.status, r.out) for text, r in at_the_command.items()} == dict.fromkeys(AT_THE_COMMAND_IN_1_12_1, (2, ""))
    assert {text: r.err.rstrip("\n").rsplit("\n", 1)[-1] for text, r in at_the_command.items()} == {text: f"coduck issue list: error: -q: {read(text)}" for text in AT_THE_COMMAND_IN_1_12_1}


def test_the_changelog_of_1_12_1_quotes_the_line_of_a_refused_summary_as_setup_says_it():
    """The section of 1.12.1 quotes the line that the summary of `coduck gh sync setup` holds while the checks
    refuse the sync config, where the refusal names a line of the summary and where it names none, each as setup
    says it."""
    _, spans = said_by("1.12.1")

    assert [line for line in (syncsetup.UNTIL_TAKEN, syncsetup.UNTIL_MENDED) if line not in spans] == []


def test_the_changelog_of_1_12_1_quotes_the_page_in_the_words_that_the_tests_of_the_page_hold_it_to():
    """The two groups of the section of 1.12.1 that are about the page give each sentence of the page in double
    quotes. Each of them is a sentence that the tests of the page hold the page to, or one of those that the
    section gives as what the version before said, and the section quotes every one of both. So the notice of the
    release cannot part from the words of the page: a word of the page that changes fails the tests of the page,
    and the words that mend those fail this test."""
    by_group = groups_of("1.12.1")
    quoted = {sentence for group in ON_THE_PAGE_IN_1_12_1 for sentence in in_quotes(by_group[group])}
    held = {*SAID_BY_THE_PAGE_IN_1_12_1, *SAID_BY_THE_PAGE_BEFORE_1_12_1}

    assert sorted(quoted - held) == []
    assert sorted(held - quoted) == []
