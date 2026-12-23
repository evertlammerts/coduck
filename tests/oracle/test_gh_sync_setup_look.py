"""Rules 933 to 937: the two forms of coduck gh sync setup, the plain form and the drawn form.

Where its standard input and its standard output are both a terminal, TERM is not dumb and the terminal has 40
columns or more, setup takes the drawn form: a banner, a marker in column 1 before a question, a result, a warning
and a refusal, the summary between rules, one line of progress that turns while GitHub is read and then becomes
the line that follows, and a list whose mark the arrow keys move in place. Everywhere else it takes the plain form.
The drawn form changes no question, no answer and nothing that is written: it prints the lines that the wizard
hands it, in the characters of UTF-8 where the locale is UTF-8 and in those of ASCII where it is not, with colour
and weight that say nothing a marker or a word does not say too.

The first tests hold the lines of each element, in both sets of characters, and need no terminal. The others run
the command at a pseudo terminal of 80 by 24 that is its standard input, its standard output and its standard
error, as a shell starts it, type at it as a person does, and read what that terminal shows: `shown` takes what
was written to it for the lines of a screen, and fails on a sequence that the drawn form does not use. GitHub is
the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no test reaches GitHub."""

from __future__ import annotations

import io
import os
import re
import select
import signal
import subprocess
import sys
import termios
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest
import test_gh_sync_setup as su

import ghsyncfixtures as gs
import statefixtures as sf
import system
from coduck import common, syncsetup
from conftest import REVIEWER, environment

REPO, LOGIN, PRODUCT = su.REPO, su.LOGIN, su.PRODUCT
EPIC, EPIC_PAGE, TITLE, CLIENT, NAME, MADE = su.EPIC, su.EPIC_PAGE, su.TITLE, su.CLIENT, su.NAME, su.MADE
# Seconds a question may take to come, and the command to end.
LIMIT = 90
ESC = "\x1b"
# The codes of a colour and a weight, and the sequences that the drawn form uses beside them: the cursor up by a
# number of lines, and the rest of a line erased.
CODES = re.compile(r"\x1b\[[0-9;]*m")
SEQUENCE = re.compile(r"\x1b\[([0-9]*)([AK])")
RED, GREEN, YELLOW, CYAN, BOLD, DIM, OFF = (f"{ESC}[{code}m" for code in ("31", "32", "33", "36", "1", "2", "0"))
UP, DOWN, ERASE, INTERRUPT, END = f"{ESC}[A", f"{ESC}[B", "\x7f", "\x03", "\x04"
STOPPED = su.STOPPED
VERSION = common.package_version()
LEAVES = "Ctrl-C leaves at any moment, and nothing is written before your yes."
BANNER = f"   _\n >(.)__   CoDuck {VERSION}   sync setup\n  (___/   {LEAVES}\n\n"
FIRST = "? " + su.FIRST
READ = f'acme/work#128 "{TITLE}", open, 12 sub-issues'
PICKED = f'a new project "{TITLE}", about {CLIENT}'
# The child Python of a test at a pseudo terminal: it takes that terminal as its own, as a shell gives a command
# one, and runs the command as cli.main runs it, with the seconds between two frames of the line of progress that
# the test gives.
CHILD = system.OWN_TERMINAL + "import sys\nfrom coduck import cli, syncrun, syncsetup\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\nsyncsetup.TICK = {tick}\nsys.exit(cli.main(sys.argv[1:]))\n"
# What holds the lock of a sync run until a line comes on its standard input.
HOLDER = "import sys\nfrom coduck import syncdb\nwith syncdb.lock(False):\n    print('held', flush=True)\n    sys.stdin.readline()\n"


@dataclass(frozen=True)
class Look:
    """One set of characters as the design names it: the set of the package, where the user types, read or done,
    not taken, the cut of a title, the keys of a list as its question names them, the frames of the line of
    progress, and of the summary the three corners, the line of a rule and the gutter."""

    signs: syncsetup.Signs
    prompt: str
    done: str
    no: str
    cut: str
    keys: str
    frames: str
    top: str
    tee: str
    bottom: str
    line: str
    gutter: str

    def of(self, drawn: str) -> str:
        """A text that is drawn in the characters of UTF-8, in the characters of this set."""
        for ours, theirs in zip(UTF8.all(), self.all(), strict=True):
            drawn = drawn.replace(ours, theirs)
        return drawn

    def all(self) -> tuple[str, ...]:
        return (self.prompt, self.done, self.no, self.cut, self.keys, self.top, self.tee, self.bottom, self.line, self.gutter)


UTF8 = Look(syncsetup.UTF8, "›", "✓", "✗", "…", "↑ ↓", "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", "┌", "├", "└", "─", "│")
ASCII = Look(syncsetup.ASCII, ">", "+", "x", "...", "up, down", "|/-\\", "+", "+", "+", "=", "|")
BOTH = pytest.mark.parametrize("look", [UTF8, ASCII], ids=["UTF-8", "ASCII"])
# The list of dialogue a, with no row marked, and the same with the mark at one row.
WHERE = (
    "? Where does it go in CoDuck?  (↑ ↓ and Enter, or a number)\n"
    "    1  a new project, about 1-engine\n"
    "    2  a new project, about 2-python-client\n"
    "    3  a new project, about 3-docs\n"
    "    4  the project 4-parser-rewrite    3 issues on its board\n"
    "    5  the project 6-docs-site         1 issue on its board\n"
    "    6  a new project, about a new product\n"
)
# Dialogue a of the design, drawn in the characters of UTF-8, as the terminal of the test shows it: with the names
# of the test's world, and with the version that runs.
DIALOGUE_A = (
    BANNER
    + FIRST
    + f"› {EPIC_PAGE}\n"
    + f"✓ {READ}\n"
    + WHERE
    + "› 2\n"
    + f"✓ {PICKED}\n"
    + "\n"
    + "┌─ What would be set up ──────────────────────────────────────────────────────\n"
    + f'│ 1  On GitHub     the issue acme/work#128 "{TITLE}"\n'
    + f'│ 2  In CoDuck     a new project "{TITLE}", about {CLIENT}\n'
    + "│ 3  Which issues  all 12 sub-issues of #128\n"
    + "│ 4  New issues    created on both sides; one you put on the board goes to\n"
    + "│                  acme/work, under #128, once it is in todo or further\n"
    + "│ 5  Kept equal    title, text, state, labels, assignees, milestone,\n"
    + "│                  comments; of the project and #128 the title, the text\n"
    + "│                  and open or closed; no relations between issues\n"
    + f"│ 6  Name          {NAME}\n"
    + f"│ 7  Other         GitHub is asked every 5 minutes; {REVIEWER} is {LOGIN} there\n"
    + "├─ The first sync run ────────────────────────────────────────────────────────\n"
    + "│ would create 12 issues in CoDuck and none on GitHub.\n"
    + "│ See them first:\n"
    + f"│   {EPIC_PAGE}\n"
    + "└─────────────────────────────────────────────────────────────────────────────\n"
    + "  Nothing is written yet. A number changes that line (several: 3 5); file\n"
    + "  shows the sync config, the small file that holds all of this.\n"
    + "? Set it up? [Y/n]\n"
    + f"✓ created the project {MADE}, with the title and the text of #128\n"
    + f"✓ saved the sync config {NAME}\n"
    + "  The first sync run creates 12 issues in CoDuck and none on GitHub.\n"
    + "? Run it now? [Y/n]\n"
    + f"✓ created 12 issues in CoDuck, on the board of {MADE}\n"
    + "\n"
    + "  From here:\n"
    + f"    coduck gh sync watch {NAME}   keeps both sides equal while it runs\n"
    + f"    coduck gh sync run {NAME}     one sync run, when you want one\n"
)


def shown(written: str, columns: int = 80) -> str:
    """What a terminal of that many columns shows of what was written to it, its lines without the blanks at their
    ends and without colour: a character stands where the cursor is and moves it on, to the next line once the
    line is full; a return puts the cursor at the start of its line, a backspace one column back and a new line
    on the next line; and of the sequences a terminal takes, those the drawn form uses are followed, the cursor
    kept and put back, the cursor up and the rest of a line erased, and any other fails the test."""
    rows: list[list[str]] = [[]]
    row = column = 0
    kept = (0, 0)
    at = 0
    while at < len(written):
        char = written[at]
        if char == ESC:
            if written[at + 1 : at + 2] in ("7", "8"):
                if written[at + 1] == "7":
                    kept = (row, column)
                else:
                    row, column = kept
                at += 2
                continue
            found = CODES.match(written, at) or SEQUENCE.match(written, at)
            assert found is not None, f"a sequence that the drawn form does not use: {written[at : at + 8]!r}"
            if found[0].endswith("A"):
                row = max(0, row - int(found[1] or 1))
            elif found[0].endswith("K"):
                del rows[row][column:]
            at = found.end()
            continue
        at += 1
        if char in "\r\b":
            column = 0 if char == "\r" else max(0, column - 1)
            continue
        if char == "\n" or column == columns:
            row, column = row + 1, column if char == "\n" else 0
            rows.extend([] for _ in range(row + 1 - len(rows)))
            if char == "\n":
                continue
        line = rows[row]
        line.extend(" " * (column + 1 - len(line)))
        line[column] = char
        column += 1
    return "\n".join("".join(line).rstrip() for line in rows)


@dataclass(frozen=True)
class Ended:
    """How setup ended at its terminal: its exit status, what the terminal shows, and what was written to it."""

    status: int
    screen: str
    written: str


class Terminal:
    """coduck gh sync setup at a pseudo terminal that is its standard input, its standard output and its standard
    error, as a shell starts it: the terminal shows what is typed where the settings of the terminal say so, and
    an interrupt is the key typed at it."""

    def __init__(self, sync: gs.Sync, cwd: Path, args: tuple[object, ...], env: Mapping[str, str | None], columns: int, lines: int, tick: float) -> None:
        self.columns = columns
        self.screen, self.own = system.terminal(columns, lines)
        self.before = termios.tcgetattr(self.own)
        command = [sys.executable, "-c", CHILD.format(tick=tick), "gh", "sync", "setup", *map(str, args)]
        self.proc = subprocess.Popen(command, cwd=cwd, env=environment({**sync.stand_in.env(), **env}), stdin=self.own, stdout=self.own, stderr=self.own, start_new_session=True)
        self.raw = b""
        self.answered = 0

    def written(self) -> str:
        return self.raw.decode(errors="replace")

    def reads(self, seconds: float) -> bool:
        """Takes in what setup wrote to the terminal, waiting no longer than the seconds; whether anything came."""
        if not select.select([self.screen], [], [], seconds)[0]:
            return False
        self.raw += os.read(self.screen, 65536)
        return True

    def fail(self, why: str) -> AssertionError:
        self.proc.kill()
        return AssertionError(f"{why}; the terminal shows:\n{shown(self.written(), self.columns)}")

    def until(self, there: Callable[[], bool], what: str) -> None:
        """Reads what setup writes until the terminal holds what the test waits for."""
        deadline = time.monotonic() + LIMIT
        while not there():
            if time.monotonic() > deadline:
                raise self.fail(f"{what} did not come within {LIMIT} seconds")
            if not self.reads(0.2) and self.proc.poll() is not None and not self.reads(0):
                raise self.fail(f"setup ended with {self.proc.returncode} before {what} came")

    def asked(self, ends: str, holds: str = "") -> str:
        """Waits for the next question: what setup wrote since the last answer, without colour and with a new
        line as a program writes one, holds the text and ends with the question or the prompt behind which the
        cursor waits. Gives what it wrote since."""

        def since() -> str:
            return CODES.sub("", self.raw[self.answered :].decode(errors="replace")).replace("\r\n", "\n")

        self.until(lambda: holds in since() and since().endswith(ends), f"the question {holds or ends!r}")
        return since()

    def type(self, keys: str) -> None:
        self.answered = len(self.raw)
        os.write(self.screen, keys.encode())

    def shows(self, text: str) -> None:
        """Waits until the terminal shows the text."""
        self.until(lambda: text in shown(self.written(), self.columns), f"{text!r}")

    def settings(self) -> list:
        return termios.tcgetattr(self.own)

    def ended(self, columns: int | None = None) -> Ended:
        """How setup ended, with what the terminal shows then, at the width given where the test reads the lines
        as they were written; a setup that does not end is killed."""
        try:
            status = self.proc.wait(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            raise self.fail(f"setup did not end within {LIMIT} seconds") from None
        while self.reads(0):
            pass
        return Ended(status, shown(self.written(), columns or self.columns), self.written())

    def closed(self) -> None:
        if self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except OSError:
                pass
            self.proc.wait()
        for handle in (self.screen, self.own):
            os.close(handle)


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


@pytest.fixture
def terminal(sync: gs.Sync, tmp_path: Path) -> Iterator:
    """Starts setup at a pseudo terminal of 80 by 24, or of the size given, with the arguments given, in a locale
    of UTF-8, with a TERM that is a terminal's and with colour, each of which a test changes by the variables it
    gives; after the test every child has ended and the terminal is closed."""
    locale = system.utf8_locale()
    if locale is None:
        pytest.skip("this machine has no locale of UTF-8")
    made: list[Terminal] = []

    def start(*args: object, env: Mapping[str, str | None] | None = None, columns: int = 80, lines: int = 24, tick: float = 0.1) -> Terminal:
        variables = {"TERM": "xterm-256color", "LC_ALL": locale, "LANG": locale, "NO_COLOR": None, "COLUMNS": None, "LINES": None, **(env or {})}
        made.append(Terminal(sync, tmp_path, args, variables, columns, lines, tick))
        return made[-1]

    yield start
    for one in made:
        one.closed()


class Written:
    """A standard output that keeps what is written to it, whichever thread writes."""

    def __init__(self) -> None:
        self.parts: list[str] = []

    def write(self, text: str) -> int:
        self.parts.append(text)
        return len(text)

    def flush(self) -> None:
        return None

    def text(self) -> str:
        return "".join(self.parts)


def unkeyed(screen: str) -> str:
    """What a terminal shows, without the key of an interrupt and the key that ends the input where the terminal
    showed them behind a question, which each system does in its own way."""
    return re.sub(r" *\^[CD]$", "", screen, flags=re.MULTILINE)


def drawn(look: Look = UTF8, colour: bool = False, columns: int = 80, lines: int = 24) -> syncsetup.Drawn:
    """The drawn form in a set of characters, without colour, for a terminal of the size given."""
    return syncsetup.Drawn(look.signs, colour, (columns, lines))


def typing(monkeypatch, *answers: str) -> None:
    """Gives the test's own process the answers as the lines of its standard input."""
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(f"{answer}\n" for answer in answers)))


# Rule 934: the lines of each element, in both sets of characters.


def test_the_banner_is_the_duck_the_version_and_the_line_about_ctrl_c(capsys):
    """The drawn form opens with three lines and an empty one: the duck, beside it CoDuck with the version that
    runs and what this is, and the line that says how to leave and that nothing is written before the yes. The
    duck is of ASCII, so both sets print the same. The plain form opens with nothing."""
    drawn(UTF8).opened()
    utf8 = capsys.readouterr().out
    drawn(ASCII).opened()
    ascii_set = capsys.readouterr().out
    syncsetup.Plain().opened()
    plain = capsys.readouterr().out

    assert utf8 == BANNER
    assert (ascii_set, plain) == (BANNER, "")


@BOTH
def test_a_question_starts_with_its_marker_and_says_where_its_answer_is_typed(capsys, monkeypatch, look):
    """A question starts with ? in column 1, and what follows its first line is indented. A short answer is typed
    on the line of its question: the question takes one line, has no rows below it and ends with a question mark
    or with what the return key takes. Any other answer, an address or a row, is typed below the question, where
    the user types. After an answer that was not taken the prompt comes again, on a line of its own."""
    typing(monkeypatch, "maybe", "y", "Python client", "acme/work#40", "search")
    form = drawn(look)

    form.question("Set it up? [Y/n]")
    first = form.answer()
    form.refusal("Answer yes or no.")
    again = form.answer()
    form.question("What is that software called?")
    title = form.answer()
    form.question("Under which issue is the new one created? Paste its address.")
    address = form.answer()
    form.question("Which label? With commas for several: an issue passes with any one of them, or with every one where you start with all:", ["    in CoDuck  bug (31), docs (12), search (9)"])
    label = form.answer()

    assert (first, again, title, address, label) == ("maybe", "y", "Python client", "acme/work#40", "search")
    assert capsys.readouterr().out == look.of(
        "? Set it up? [Y/n] "
        "✗ Answer yes or no.\n"
        "› "
        "? What is that software called? "
        "? Under which issue is the new one created? Paste its address.\n"
        "› "
        "? Which label? With commas for several: an issue passes with any one of them,\n"
        "  or with every one where you start with all:\n"
        "    in CoDuck  bug (31), docs (12), search (9)\n"
        "› "
    )


@BOTH
def test_a_list_names_its_keys_and_draws_the_mark_at_the_marked_row(capsys, look):
    """A list is a question that names its keys, and its rows, each with its number and with what stands beside
    it in one column. The marked row has the mark where the others have a blank; with no row marked none has it."""
    form = drawn(look)

    form.listing("Where does it go in CoDuck?", [("a new project, about 1-engine", ""), ("the project 4-parser-rewrite", "3 issues on its board"), ("the project 6-docs-site", "1 issue on its board")], None)
    unmarked = capsys.readouterr().out
    form.listing("3 Which issues? Now: every issue.", [("leave it so", ""), ("only the open ones on GitHub", ""), ("only those with a label", "")], 1)
    marked = capsys.readouterr().out

    assert unmarked == look.of(
        "? Where does it go in CoDuck?  (↑ ↓ and Enter, or a number)\n"
        "    1  a new project, about 1-engine\n"
        "    2  the project 4-parser-rewrite    3 issues on its board\n"
        "    3  the project 6-docs-site         1 issue on its board\n"
    )
    assert marked == look.of(
        "? 3 Which issues? Now: every issue.  (↑ ↓ and Enter, or a number)\n"
        "    1  leave it so\n"
        "  › 2  only the open ones on GitHub\n"
        "    3  only those with a label\n"
    )


def test_a_list_that_the_terminal_cannot_show_whole_names_no_keys(capsys):
    """The mark moves in place, so the keys are those of a list whose rows the terminal shows whole above the
    line where the user types. A list with as many rows as the terminal has lines, or more, is answered by a
    number or a name, as in the plain form, and its question says so in the words of the plain form; its marked
    row is drawn with the mark all the same."""
    rows = [(f"the product {at}-engine", "") for at in range(1, 7)]

    drawn(UTF8, lines=6).listing("Where do its issues go in CoDuck?", rows, 2)
    tall = capsys.readouterr().out
    drawn(UTF8, lines=7).listing("Where do its issues go in CoDuck?", rows, 2)
    whole = capsys.readouterr().out

    assert tall.splitlines()[0] == "? Where do its issues go in CoDuck?  (a number, or Enter for 3)"
    assert whole.splitlines()[0] == "? Where do its issues go in CoDuck?  (↑ ↓ and Enter, or a number)"
    assert tall.splitlines()[1:] == whole.splitlines()[1:] and whole.splitlines()[3] == "  › 3  the product 3-engine"


@BOTH
def test_a_list_that_takes_an_address_says_so_in_its_question(capsys, look):
    """A list that takes something beside a row, as the list of where a project goes on GitHub takes an address,
    names it in its question: after the keys and the number in the drawn form, and after the number in the words
    of the plain form, which a list that the terminal cannot show whole has too, with the row that the return key
    takes last."""
    rows = [("to an issue that is there (its epic) or a GitHub Project: paste it", ""), ("to a new issue, which the sync creates from the project", "")]

    drawn(look).listing("Where on GitHub does it go?", rows, None, "an address")
    keys = capsys.readouterr().out
    drawn(look, lines=2).listing("1 Where on GitHub does it go?", rows, 1, "an address")
    tall = capsys.readouterr().out
    syncsetup.Plain().listing("Where on GitHub does it go?", rows, None, "an address")
    plain = capsys.readouterr().out

    assert keys.splitlines()[0] == look.of("? Where on GitHub does it go?  (↑ ↓ and Enter, a number, or an address)")
    assert tall.splitlines()[0] == "? 1 Where on GitHub does it go?  (a number, an address, or Enter for 2)"
    assert plain.splitlines()[0] == "Where on GitHub does it go?  (a number, or an address)"
    assert keys.splitlines()[1:] == plain.splitlines()[1:] == ["    1  to an issue that is there (its epic) or a GitHub Project: paste it", "    2  to a new issue, which the sync creates from the project"]


@BOTH
def test_a_row_that_would_pass_the_width_of_the_form_is_broken_at_a_blank(capsys, look):
    """Rule 934: a row of a list that would pass 80 columns is broken at a blank. A row with nothing beside it
    goes on under its words, and of a row with something beside it that part goes on under where it starts. The
    mark stands at the first line of the marked row, and a row that fits stays one line. On a narrower terminal
    a row is broken within the columns of that terminal. The plain form breaks a row as the drawn form does on
    a terminal of 80 columns."""
    picks = [("on both sides", ""), ("on GitHub alone: its issues come in, and none of 1-work goes out", ""), (f"in CoDuck alone: its issues go out, and none of {su.LONG_REPO} comes in", "")]
    beside = [("the product 1-work", "4 issues"), ("the project 4-parser-rewrite", "3 issues on its board, synced by parser-rewrite")]

    drawn(look).listing("3 Where are issues picked for the sync?", picks, 2)
    wide = capsys.readouterr().out
    drawn(look).listing("What on this machine?", beside, None)
    two_columns = capsys.readouterr().out
    drawn(look, columns=60).listing("3 Where are issues picked for the sync?", picks, 1)
    narrow = capsys.readouterr().out
    syncsetup.Plain().listing("3 Where are issues picked for the sync?", picks, 2)
    plain = capsys.readouterr().out

    broken = ["    3  in CoDuck alone: its issues go out, and none of", f"       {su.LONG_REPO} comes in"]
    assert wide.splitlines()[1:] == ["    1  on both sides", "    2  on GitHub alone: its issues come in, and none of 1-work goes out", look.of("  › 3  in CoDuck alone: its issues go out, and none of"), broken[1]]
    assert two_columns.splitlines()[1:] == ["    1  the product 1-work              4 issues", "    2  the project 4-parser-rewrite    3 issues on its board, synced by", "                                       parser-rewrite"]
    assert narrow.splitlines()[-6:] == [
        "    1  on both sides",
        look.of("  › 2  on GitHub alone: its issues come in, and none of"),
        "       1-work goes out",
        "    3  in CoDuck alone: its issues go out, and none of",
        f"       {su.LONG_REPO}",
        "       comes in",
    ]
    assert plain.splitlines()[1:] == ["    1  on both sides", "    2  on GitHub alone: its issues come in, and none of 1-work goes out", *broken]
    assert max(len(line) for line in (wide + two_columns + plain).splitlines()) <= 80 and max(len(line) for line in narrow.splitlines()) <= 60


@BOTH
def test_what_stands_beside_a_row_leaves_its_column_where_the_column_has_no_room_for_it(capsys, look):
    """Rule 934: what stands beside a row goes on in its column only where the row then stays within the width
    and takes no more lines than it takes without the column. Where it does not, as on a narrow terminal and
    beside a long name, the row has no column: what stands beside it follows its words after four blanks, and the
    row goes on under its words, so that no word passes the width and no row is one word to a line. A row of the
    same list that fits its column keeps it, and a list whose widest name passes the width by itself has no
    column in any row. Where a row takes as many lines either way, the width alone decides: a row whose second
    line would pass the width in its column by one leaves the column, and keeps it on a terminal that is one
    column wider. The plain form breaks such a list as the drawn form does on a terminal of 80 columns."""
    synced = [
        ("the product 1-work", "4 issues"),
        ("the project 4-parser-rewrite", "3 issues on its board, synced by parser-rewrite"),
        ("the project 6-docs-site", "1 issue on its board, synced by the-site-of-the-documents"),
        (syncsetup.FILES, ""),
    ]
    long_name = "9-rewrite-the-parser-so-that-it-reads-every-dialect-there-is"
    named = [("the product 1-work", "4 issues"), (f"the project {long_name}", "3 issues on its board, synced by parser-rewrite"), (syncsetup.FILES, "")]
    tied = [("the product 12-a-product-with-a-long-name", "12 issues"), ("the project 4-parser-rewrite", "3 issues on its board, synced by parser-rewrite"), (syncsetup.FILES, "")]

    drawn(look, columns=60).listing("What on this machine?", synced, 1)
    at_60 = capsys.readouterr().out
    drawn(look, columns=57).listing("What on this machine?", tied, None)
    at_57 = capsys.readouterr().out
    drawn(look, columns=58).listing("What on this machine?", tied, None)
    at_58 = capsys.readouterr().out
    drawn(look, columns=44).listing("What on this machine?", synced, None)
    at_44 = capsys.readouterr().out
    drawn(look).listing("What on this machine?", named, 0)
    at_80 = capsys.readouterr().out
    syncsetup.Plain().listing("What on this machine?", named, None)
    plain = capsys.readouterr().out

    assert at_60.splitlines()[-6:] == [
        "    1  the product 1-work              4 issues",
        look.of("  › 2  the project 4-parser-rewrite    3 issues on its"),
        "       board, synced by parser-rewrite",
        "    3  the project 6-docs-site    1 issue on its board,",
        "       synced by the-site-of-the-documents",
        "    4  a folder of Markdown files",
    ]
    assert at_44.splitlines()[-8:] == [
        "    1  the product 1-work    4 issues",
        "    2  the project 4-parser-rewrite    3",
        "       issues on its board, synced by",
        "       parser-rewrite",
        "    3  the project 6-docs-site    1 issue on",
        "       its board, synced by",
        "       the-site-of-the-documents",
        "    4  a folder of Markdown files",
    ]
    below = [f"    2  the project {long_name}", "       3 issues on its board, synced by parser-rewrite", "    3  a folder of Markdown files"]
    assert at_80.splitlines()[1:] == [look.of("  › 1  the product 1-work    4 issues"), *below]
    assert plain.splitlines()[1:] == ["    1  the product 1-work    4 issues", *below]
    rest = ["    2  the project 4-parser-rewrite    3 issues on its", "       board, synced by parser-rewrite", "    3  a folder of Markdown files"]
    assert at_57.splitlines()[-5:] == ["    1  the product 12-a-product-with-a-long-name    12", "       issues", *rest]
    assert at_58.splitlines()[-5:] == ["    1  the product 12-a-product-with-a-long-name    12", f"{' ' * 52}issues", *rest]
    sizes = ((at_60, 60), (at_57, 57), (at_58, 58), (at_44, 44), (at_80, 80), (plain, 80))
    assert [max(len(line) for line in out.splitlines()) <= width for out, width in sizes] == [True] * 6


@BOTH
def test_of_what_is_typed_at_a_list_the_end_is_shown_where_it_is_wider_than_the_line(look):
    """What is typed at a list is shown whole while it fits the line. Of a wider text the end is shown, where the
    user types and erases, with the cut of the set before it, in no more columns than the line has: so the number
    of an issue at the end of an address stays in sight, and each character that the erase key takes is one that
    was shown. A character of two columns counts as two, and one that joins the character before it does not
    start what is shown."""
    form = drawn(look)
    room = 77
    address = "https://github.com/acme/a-repository-whose-name-is-wider-than-others/issues/12"
    kept = room - len(look.cut)

    assert (len(address), form.fitting(address[:room], room), form.fitting("", room)) == (78, address[:room], "")
    assert [form.fitting(address[:length], room) for length in (78, 77, 76)] == [look.cut + address[78 - kept :], address[:77], address[:76]]
    assert form.fitting("漢" * 60, room) == look.cut + "漢" * (kept // 2)
    assert form.fitting("xxxxxe\u0301" + "a" * kept, room) == look.cut + "a" * kept
    assert all(syncsetup.cells(form.fitting(address + "9" * more, room)) == room for more in range(40))


def test_what_a_key_costs_at_a_list_does_not_grow_with_what_was_typed(monkeypatch):
    """What is typed at a list is drawn anew at each key, so the form measures the text at each key: no more of
    it than the line shows, whatever was typed before. A paste of four hundred characters, a key at a time, so
    measures fewer characters than twice the line for each key, where measuring the whole text at each key
    would measure a hundred times as many."""
    form = drawn()
    room = 77
    measured = []
    cells = syncsetup.cells

    def counted(text: str) -> int:
        measured.append(len(text))
        return cells(text)

    monkeypatch.setattr(syncsetup, "cells", counted)
    pasted = "https://github.com/acme/work/issues?q=" + "+".join(f"label%3A%22area-{at}%22" for at in range(20))
    shown_last = [form.fitting(pasted[:length], room) for length in range(1, 401)][-1]

    assert (len(pasted) >= 400, shown_last) == (True, "…" + pasted[400 - room + 1 : 400])
    assert sum(measured) <= 400 * 2 * (room + 1)


def test_the_return_key_at_a_list_that_is_answered_by_a_line_is_handed_over_as_no_answer(capsys, monkeypatch):
    """The return key alone at a list takes the marked row. The wizard gets it as the plain form hands the return
    key over, as no answer, and so tells the row that the user left as it was from one that the user named: a
    number that is typed is handed over as that number, also where it is that of the marked row."""
    rows = [(f"the product {at}-engine", "") for at in range(1, 4)]
    form = drawn(UTF8, lines=3)

    typing(monkeypatch, "", "2", "3")
    form.listing("Where do its issues go in CoDuck?", rows, 1)
    answers = [form.answer(), form.answer(), form.answer()]
    typing(monkeypatch, "", "2")
    plain = syncsetup.Plain()
    plain.listing("Where do its issues go in CoDuck?", rows, 1)

    assert answers == ["", "2", "3"] == [plain.answer(), plain.answer(), "3"]


@BOTH
def test_the_prompt_alone_is_answered_by_a_line_below_a_list_too(capsys, monkeypatch, look):
    """Where GitHub refused a read that no answer asked for, the prompt comes alone, below the line that says so,
    and the return key reads again. Its answer is a line, also below a list whose row was taken before: the
    return key there is the return key and not the marked row of that list, and any other answer is none."""
    typing(monkeypatch, "", "no")
    form = drawn(look)

    form.listing("3 Which issues? Now: every issue.", [("leave it so", ""), ("only those with a label", "")], 0)
    capsys.readouterr()
    form.refusal("gh cannot read the labels of acme/work now. Enter reads it again.")
    answers = [form.again(), form.again()]
    typing(monkeypatch, "", "no")
    plain = [syncsetup.Plain().again(), syncsetup.Plain().again()]

    assert (answers, plain) == ([True, False], [True, False])
    assert capsys.readouterr().out == look.of("✗ gh cannot read the labels of acme/work now. Enter reads it again.\n› › ") + "> \n> no\n"


@BOTH
def test_a_result_a_warning_and_a_refusal_start_with_their_markers(capsys, look):
    """A result starts with the marker of what was read or done, a warning with !, and an answer that was not
    taken with its marker, each in column 1; the lines that follow the first are indented, as every other line
    is, and no line is wider than 78 columns."""
    form = drawn(look)

    form.result("created 343 issues in CoDuck, in 2-python-client, and 21 on GitHub, in acme/work, each with the label Python")
    form.warning("CoDuck holds no product yet. A product is one piece of software, whose issues and projects CoDuck keeps together. Setup makes it after your yes.")
    form.refusal('That is a pull request, acme/work#131 "Fold accents". Paste an issue, a repository or a GitHub Project.')
    form.said("The first sync run creates 12 issues in CoDuck and none on GitHub.")
    form.shown(["", "  From here:", "    coduck gh sync run the-split-view     one sync run, when you want one"])

    assert capsys.readouterr().out == look.of(
        "✓ created 343 issues in CoDuck, in 2-python-client, and 21 on GitHub, in\n"
        "  acme/work, each with the label Python\n"
        "! CoDuck holds no product yet. A product is one piece of software, whose\n"
        "  issues and projects CoDuck keeps together. Setup makes it after your yes.\n"
        '✗ That is a pull request, acme/work#131 "Fold accents". Paste an issue, a\n'
        "  repository or a GitHub Project.\n"
        "  The first sync run creates 12 issues in CoDuck and none on GitHub.\n"
        "\n"
        "  From here:\n"
        "    coduck gh sync run the-split-view     one sync run, when you want one\n"
    )


@BOTH
def test_a_line_of_the_report_of_the_first_sync_run_that_is_wider_than_the_terminal_is_broken_at_a_blank(capsys, look):
    """Rule 927: where the first sync run left something to settle, setup prints its report as coduck gh sync run
    prints it. The drawn form breaks each line of it that is wider than the terminal at a blank and sets what
    follows in under it, four columns further than the line, so that the terminal cuts no word; the blanks
    between the columns of a line stay. A line that fits stays as it is, and so does a word that is wider than
    the terminal, as the path of a folder. The plain form prints every line as it is."""
    folder = "/home/ada/.local/state/coduck/gh-sync/open/a-sync-config-with-a-name-that-is-rather-long"
    lines = [
        "sync run 4 of parser-rewrite",
        "  pushed             1-fold-accents  acme/work#141  state: Backlog to Todo",
        "  pushed             2-sort-by-date  acme/work#142  state: Backlog to In progress",
        "  pulled             project:4-parser-rewrite  acme/work#128  twin: none to acme/work#128",
        "2 open items:",
        f"folder: {folder}",
        "Something is left: this sync run ends with 3.",
    ]

    drawn(look).report(lines)
    at_80 = capsys.readouterr().out
    drawn(look, columns=60).report(lines[:2])
    at_60 = capsys.readouterr().out
    drawn(look, columns=200).report(lines)
    at_200 = capsys.readouterr().out
    syncsetup.Plain().report(lines)
    plain = capsys.readouterr().out

    assert at_80.splitlines() == [
        *lines[:2],
        "  pushed             2-sort-by-date  acme/work#142  state: Backlog to In",
        "      progress",
        "  pulled             project:4-parser-rewrite  acme/work#128  twin: none to",
        "      acme/work#128",
        "2 open items:",
        "folder:",
        f"    {folder}",
        "Something is left: this sync run ends with 3.",
    ]
    assert at_60.splitlines() == [lines[0], "  pushed             1-fold-accents  acme/work#141  state:", "      Backlog to Todo"]
    assert (at_200.splitlines(), plain.splitlines()) == (lines, lines)


WIDE = "acme/a-repository-whose-name-is-wider-than-the-text-of-a-line-of-the-summary"
WIDE_LINK = "https://github.com/acme/client/issues?q=is%3Aissue+label%3A%22confirmed%22+label%3A%22python%22"
# The address of CoDuck's page under See them first, wider than the form, and the two lines that the wizard makes of
# each line under it (`Setup.first_run_lines`).
WIDE_PAGE = "http://localhost:8090/issues?q=no%3Atwin+project%3A4-parser-rewrite+state%3Ainbox%2Ctodo&state=all"
ALSO_SHOWN = ["  (the second also shows 93 issues that the run would not create: a filter", "   cannot leave out an issue that is only a part of an issue on a board)"]
NOT_SHOWN = ["  (the second does not show 2 issues in the inbox that the run would create", "   twins from: coduck issue list -q with this filter lists them)"]


@BOTH
def test_the_summary_stands_between_rules_with_a_star_at_a_changed_line(capsys, look):
    """The summary starts after an empty line, between three rules of 78 columns, each line behind a gutter and
    with no border on the right: the first rule names what would be set up, the second the first sync run, whose
    words the first line below it then leaves out. A changed line has a star after its number. The text of a
    line is broken between words within 55 columns, under its first word, and an address that is wider than
    that, as a link below the second rule, is printed whole and breaks no border, since there is none. The lines
    under the address of CoDuck's page, which the wizard hands over broken and set in, each stand behind the
    gutter as they are, within 80 columns."""
    lines = [
        (1, "On GitHub", f"the repository {WIDE}, private, 2,140 issues", False),
        (3, "Which issues", "on both sides those with the label search: 9 in CoDuck, 3 of them in todo or further; none on GitHub yet", True),
        (6, "Name", "the-split-view", False),
    ]
    run = ["The first sync run would create 3 issues on GitHub and none in CoDuck.", "See them first:", f"  {WIDE_LINK}", f"  {WIDE_PAGE}", *ALSO_SHOWN, *NOT_SHOWN]

    drawn(look).summary(lines, run, "* changed. Nothing is written yet. A number changes that line (several: 3\xa05); file shows the sync config, the small file that holds all of this.")

    assert capsys.readouterr().out == look.of(
        "\n"
        "┌─ What would be set up ──────────────────────────────────────────────────────\n"
        "│ 1  On GitHub     the repository\n"
        f"│                  {WIDE},\n"
        "│                  private, 2,140 issues\n"
        "│ 3* Which issues  on both sides those with the label search: 9 in CoDuck,\n"
        "│                  3 of them in todo or further; none on GitHub yet\n"
        "│ 6  Name          the-split-view\n"
        "├─ The first sync run ────────────────────────────────────────────────────────\n"
        "│ would create 3 issues on GitHub and none in CoDuck.\n"
        "│ See them first:\n"
        f"│   {WIDE_LINK}\n"
        f"│   {WIDE_PAGE}\n"
        "│   (the second also shows 93 issues that the run would not create: a filter\n"
        "│    cannot leave out an issue that is only a part of an issue on a board)\n"
        "│   (the second does not show 2 issues in the inbox that the run would create\n"
        "│    twins from: coduck issue list -q with this filter lists them)\n"
        "└─────────────────────────────────────────────────────────────────────────────\n"
        "  * changed. Nothing is written yet. A number changes that line (several:\n"
        "  3 5); file shows the sync config, the small file that holds all of this.\n"
    )


@BOTH
def test_a_summary_with_nothing_about_the_first_sync_run_is_its_lines_between_two_rules(capsys, look):
    """Where the summary is handed nothing about the first sync run, it is its lines between two rules, with no
    rule for the run."""
    drawn(look).summary([(6, "Name", "the-split-view", False)], [], "Nothing is written yet.")

    assert capsys.readouterr().out == look.of(
        "\n"
        "┌─ What would be set up ──────────────────────────────────────────────────────\n"
        "│ 6  Name          the-split-view\n"
        "└─────────────────────────────────────────────────────────────────────────────\n"
        "  Nothing is written yet.\n"
    )


@BOTH
def test_a_summary_that_the_checks_refuse_says_that_the_first_sync_run_cannot_be_planned(capsys, look):
    """Rule 929: while a refusal of the checks stands, the wizard hands the summary one line where what the first
    sync run would create stands else, with its links: that the run cannot be planned until the lines above are
    taken. The drawn form sets it under the rule of the first sync run, without the words that the rule holds,
    and breaks it within the width of a narrower terminal; the plain form prints it whole below the last line
    of the summary. No line of either form is wider than the form."""
    lines = [(6, "Name", "the-split-view", False)]
    run = [syncsetup.UNTIL_TAKEN]

    drawn(look).summary(lines, run, "Nothing is written yet.")
    wide = capsys.readouterr().out
    drawn(look, columns=44).summary(lines, run, "Nothing is written yet.")
    narrow = capsys.readouterr().out
    syncsetup.Plain().summary(lines, run, "Nothing is written yet.")
    plain = capsys.readouterr().out

    assert run == ["The first sync run cannot be planned until the lines above are taken."]
    assert wide == look.of(
        "\n"
        "┌─ What would be set up ──────────────────────────────────────────────────────\n"
        "│ 6  Name          the-split-view\n"
        "├─ The first sync run ────────────────────────────────────────────────────────\n"
        "│ cannot be planned until the lines above are taken.\n"
        "└─────────────────────────────────────────────────────────────────────────────\n"
        "  Nothing is written yet.\n"
    )
    assert narrow == look.of(
        "\n"
        "┌─ What would be set up ──────────────────\n"
        "│ 6  Name          the-split-view\n"
        "├─ The first sync run ────────────────────\n"
        "│ cannot be planned until the lines above\n"
        "│ are taken.\n"
        "└─────────────────────────────────────────\n"
        "  Nothing is written yet.\n"
    )
    assert plain == "  What would be set up:\n  6  Name          the-split-view\n  The first sync run cannot be planned until the lines above are taken.\n  Nothing is written yet.\n"
    assert [max(len(line) for line in printed.splitlines()) for printed in (wide, narrow, plain)] == [78, 42, 71]
    assert syncsetup.WIDTH == 78


@BOTH
def test_a_summary_under_a_refusal_that_names_no_line_says_what_is_to_be_mended(capsys, look):
    """Rule 929: where the refusal of the checks names no line of the summary, the wizard hands the summary a line
    that names none either: the first sync run cannot be planned until what is not taken above the summary is
    mended. The drawn form sets it under the rule of the first sync run, without the words that the rule holds,
    and breaks it within the width of a narrower terminal; the plain form breaks it within its 78 columns. No
    line of either form is wider than the form."""
    lines = [(6, "Name", "the-split-view", False)]
    run = [syncsetup.UNTIL_MENDED]

    drawn(look).summary(lines, run, "Nothing is written yet.")
    wide = capsys.readouterr().out
    drawn(look, columns=44).summary(lines, run, "Nothing is written yet.")
    narrow = capsys.readouterr().out
    syncsetup.Plain().summary(lines, run, "Nothing is written yet.")
    plain = capsys.readouterr().out

    assert run == ["The first sync run cannot be planned until what is not taken above the summary is mended."]
    assert wide == look.of(
        "\n"
        "┌─ What would be set up ──────────────────────────────────────────────────────\n"
        "│ 6  Name          the-split-view\n"
        "├─ The first sync run ────────────────────────────────────────────────────────\n"
        "│ cannot be planned until what is not taken above the summary is mended.\n"
        "└─────────────────────────────────────────────────────────────────────────────\n"
        "  Nothing is written yet.\n"
    )
    assert narrow == look.of(
        "\n"
        "┌─ What would be set up ──────────────────\n"
        "│ 6  Name          the-split-view\n"
        "├─ The first sync run ────────────────────\n"
        "│ cannot be planned until what is not\n"
        "│ taken above the summary is mended.\n"
        "└─────────────────────────────────────────\n"
        "  Nothing is written yet.\n"
    )
    assert plain == "  What would be set up:\n  6  Name          the-split-view\n  The first sync run cannot be planned until what is not taken above the\n  summary is mended.\n  Nothing is written yet.\n"
    assert [max(len(line) for line in printed.splitlines()) for printed in (wide, narrow, plain)] == [78, 42, 72]


@BOTH
def test_a_summary_that_no_question_follows_has_no_line_below_it(capsys, look):
    """Where the yes was given beforehand, no question follows the summary, and the wizard hands it no line that
    says how to answer one: the drawn summary ends with its last rule, the plain one with the last line of
    what the first sync run would do, and neither with an empty line."""
    lines = [(6, "Name", "the-split-view", False)]
    run = ["The first sync run would create 12 issues in CoDuck and none on GitHub."]

    drawn(look).summary(lines, run, "")
    as_drawn = capsys.readouterr().out
    syncsetup.Plain().summary(lines, run, "")
    plain = capsys.readouterr().out

    assert as_drawn == look.of(
        "\n"
        "┌─ What would be set up ──────────────────────────────────────────────────────\n"
        "│ 6  Name          the-split-view\n"
        "├─ The first sync run ────────────────────────────────────────────────────────\n"
        "│ would create 12 issues in CoDuck and none on GitHub.\n"
        "└─────────────────────────────────────────────────────────────────────────────\n"
    )
    assert plain == "  What would be set up:\n  6  Name          the-split-view\n  The first sync run would create 12 issues in CoDuck and none on GitHub.\n"


@BOTH
def test_the_line_of_progress_turns_and_becomes_the_line_that_follows(monkeypatch, look):
    """While GitHub is read the drawn form shows one line, a frame of the spinner before what is read, and draws
    the next frame over it ten times a second: ten frames in the characters of UTF-8, four in those of ASCII. A
    thread draws them, and it has ended before anything else is printed: the line of progress is erased from
    its start, the line that follows stands in its place, and nothing is written after that. Where setup is
    stopped while the line turns, the line goes the same way and leaves the cursor at the start of its line."""
    out = Written()
    monkeypatch.setattr(sys, "stdout", out)
    before = threading.active_count()
    seconds = syncsetup.TICK
    monkeypatch.setattr(syncsetup, "TICK", 0.01)
    form = drawn(look)

    form.progress("Reading acme/work#128 as octocat")
    turning = threading.active_count()
    deadline = time.monotonic() + LIMIT
    while out.text().count("\r") < 12 and time.monotonic() < deadline:
        time.sleep(0.01)
    form.result(READ)
    after = threading.active_count()
    written = out.text()
    time.sleep(0.1)
    late = out.text()
    out.parts.clear()
    form.progress("Reading the issues of acme/work")
    form.left()
    stopped = (out.text(), threading.active_count())
    time.sleep(0.1)

    frames, erased, result = written.partition(f"\r{ESC}[K")
    assert (seconds, look.signs.frames) == (0.1, look.frames)
    assert frames.split("\r")[:13] == [f"{look.frames[at % len(look.frames)]} Reading acme/work#128 as octocat" for at in range(13)]
    assert (erased, result) == (f"\r{ESC}[K", f"{look.done} {READ}\n")
    assert (turning, after, late) == (before + 1, before, written)
    assert stopped[0].startswith(f"{look.frames[0]} Reading the issues of acme/work") and stopped[0].endswith(f"\r{ESC}[K")
    assert (stopped[1], out.text()) == (before, stopped[0])


@BOTH
def test_a_title_is_cut_with_the_cut_of_the_set(look):
    """A title of more than 40 characters is shown cut, with the one character of a cut in UTF-8 and with three
    full stops in ASCII, as the plain form cuts it; a shorter one is shown whole."""
    long = "Fold accents and other marks when a note is searched by its words"

    assert drawn(look).cut(long) == f"Fold accents and other marks when a note{look.cut}"
    assert drawn(look).cut(TITLE) == TITLE
    assert (syncsetup.Plain().cut(long), syncsetup.Plain().cut(TITLE)) == ("Fold accents and other marks when a note...", TITLE)


# Rule 937: colour and weight.


def test_colour_and_weight_go_with_a_marker_or_a_word_and_stand_for_nothing_alone(capsys, monkeypatch):
    """With colour, the duck and ! are yellow, the marker of what was read or done green, that of what was not
    taken red, and ?, where the user types and the marked row cyan; the questions, the labels of the summary,
    the headings of its rules and the numbers of the first sync run are bold; the hints, the rules and the
    gutter are dim. Each code is closed where its text ends, and without the codes the text is what the drawn
    form prints without colour, so no colour says what a marker or a word does not."""
    lines = [(6, "Name", "the-split-view", False)]
    run = ["The first sync run would create 1,204 issues in CoDuck and 3 on GitHub.", "See them first:", f"  {EPIC_PAGE}"]
    rows = [("on both sides", ""), ("on GitHub: of acme/work only those come in", "")]
    printed = []
    for colour in (True, False):
        typing(monkeypatch, "acme/work#128")
        form = drawn(UTF8, colour)
        form.opened()
        form.question("Under which issue is the new one created? Paste its address.")
        form.answer()
        form.result("saved the sync config the-split-view")
        form.warning("acme/client is public: anyone can read what a sync writes there.")
        form.refusal("Answer yes or no.")
        form.listing("Where must an issue carry it?", rows, 0)
        form.summary(lines, run, "Nothing is written yet.")
        form.question("Run it now? [Y/n]")
        printed.append(capsys.readouterr().out)

    assert printed[0] == (
        f"{YELLOW}   _{OFF}\n"
        f"{YELLOW} >(.)__{OFF}   CoDuck {VERSION}   sync setup\n"
        f"{YELLOW}  (___/{OFF}   {DIM}{LEAVES}{OFF}\n"
        "\n"
        f"{CYAN}?{OFF} {BOLD}Under which issue is the new one created? Paste its address.{OFF}\n"
        f"{CYAN}›{OFF} "
        f"{GREEN}✓{OFF} saved the sync config the-split-view\n"
        f"{YELLOW}!{OFF} acme/client is public: anyone can read what a sync writes there.\n"
        f"{RED}✗{OFF} Answer yes or no.\n"
        f"{CYAN}?{OFF} {BOLD}Where must an issue carry it?{OFF}  {DIM}(↑ ↓ and Enter, or a number){OFF}\n"
        f"{CYAN}  › 1  on both sides{OFF}\n"
        "    2  on GitHub: of acme/work only those come in\n"
        "\n"
        f"{DIM}┌─{OFF} {BOLD}What would be set up{OFF} {DIM}{'─' * 54}{OFF}\n"
        f"{DIM}│{OFF} 6  {BOLD}Name{OFF}          the-split-view\n"
        f"{DIM}├─{OFF} {BOLD}The first sync run{OFF} {DIM}{'─' * 56}{OFF}\n"
        f"{DIM}│{OFF} would create {BOLD}1,204{OFF} issues in CoDuck and {BOLD}3{OFF} on GitHub.\n"
        f"{DIM}│{OFF} See them first:\n"
        f"{DIM}│{OFF}   {EPIC_PAGE}\n"
        f"{DIM}└{'─' * 77}{OFF}\n"
        f"  {DIM}Nothing is written yet.{OFF}\n"
        f"{CYAN}?{OFF} {BOLD}Run it now? [Y/n]{OFF} "
    )
    assert CODES.sub("", printed[0]) == printed[1] and ESC not in printed[1]


# Rule 934: nothing is drawn wider than 80 columns, and a narrower terminal gives its width.


def test_on_a_narrower_terminal_the_rules_and_the_texts_take_its_width(monkeypatch):
    """On a terminal of 60 columns the rules are 58 wide, as they are 78 on one of 80, and a text is broken
    between words within 58: the line of the banner, a result, the text of a line of the summary, which stays
    under its first word, and the lines below the summary. The line of progress is cut where it would not fit
    its line, since a line that the terminal breaks could not be drawn over. On a terminal of 200 columns
    nothing is wider than on one of 80."""
    monkeypatch.setattr(sys, "stdout", out := Written())
    lines = [(4, "New issues", "created on both sides; one you put on the board goes to acme/work, under #128, once it is in todo or further", False)]
    run = ["The first sync run would create 12 issues in CoDuck and none on GitHub."]
    below = "Nothing is written yet. A number changes that line (several: 3\xa05); file shows the sync config, the small file that holds all of this."
    form = drawn(UTF8, columns=60)

    form.opened()
    form.result(f"created the project {MADE}, with the title and the text of #128")
    form.summary(lines, run, below)
    form.progress(f"Reading the issues of {WIDE}")
    form.said("Not run: no issue is synced yet.")
    narrow = out.text()
    out.parts.clear()
    form = drawn(UTF8, columns=200)
    form.opened()
    form.summary(lines, run, below)
    wide = out.text()

    assert narrow.partition("⠋")[0] == (
        "   _\n"
        f" >(.)__   CoDuck {VERSION}   sync setup\n"
        "  (___/   Ctrl-C leaves at any moment, and nothing is\n"
        "          written before your yes.\n"
        "\n"
        f"✓ created the project {MADE}, with the title and\n"
        "  the text of #128\n"
        "\n"
        "┌─ What would be set up ──────────────────────────────────\n"
        "│ 4  New issues    created on both sides; one you put on\n"
        "│                  the board goes to acme/work, under\n"
        "│                  #128, once it is in todo or further\n"
        "├─ The first sync run ────────────────────────────────────\n"
        "│ would create 12 issues in CoDuck and none on GitHub.\n"
        "└─────────────────────────────────────────────────────────\n"
        "  Nothing is written yet. A number changes that line\n"
        "  (several: 3 5); file shows the sync config, the small\n"
        "  file that holds all of this.\n"
    )
    assert narrow.partition("⠋")[2].partition("\r")[0] == " Reading the issues of acme/a-repository-whose-name-is-w…"
    assert narrow.endswith(f"\r{ESC}[K  Not run: no issue is synced yet.\n")
    assert wide.startswith(BANNER) and max(len(line) for line in wide.splitlines()) == 78


# Rules 933 to 937, at a terminal.


def dialogue_a(setup: Terminal, look: Look) -> Ended:
    """Answers dialogue a of the design as a person does, each answer once its question stands on the terminal:
    the page of the issue, the second row of the list, and the return key twice."""
    setup.asked(f"{look.prompt} ", "What do you want to sync?")
    setup.type(f"{EPIC_PAGE}\n")
    setup.asked(f"{look.prompt} ", "Where does it go in CoDuck?")
    setup.type("2\n")
    setup.asked("? Set it up? [Y/n] ")
    setup.type("\n")
    setup.asked("? Run it now? [Y/n] ")
    setup.type("\n")
    return setup.ended()


def test_an_epic_goes_into_a_new_project_at_a_terminal(sync, isolated, terminal):
    """Dialogue a of the design, drawn, as its whole text: the banner, the first question with the address typed
    where the user types, the line of what was read, which stands where the line of progress stood, the list
    with the number typed below it, the summary between its rules, and the two questions of yes or no, each
    answered on its line. What is saved and made is what the plain form saves and makes. The terminal has
    colour, and what was written to it holds the codes of each colour and weight around what they mark."""
    store = su.design(isolated, sync)

    ran = dialogue_a(terminal(), UTF8)

    su.same(ran.screen, DIALOGUE_A)
    assert (ran.status, su.kept(NAME)) == (0, su.EPIC_CONFIG)
    assert sf.file_at(store, f"projects/{MADE}.md").endswith(f"# {TITLE}\n\n{su.BRIEF}\n") and su.writes(sync.github) == []
    for coded in (
        f"{YELLOW} >(.)__{OFF}   CoDuck {VERSION}   sync setup",
        f"{YELLOW}  (___/{OFF}   {DIM}{LEAVES}{OFF}",
        f"{CYAN}?{OFF} {BOLD}What do you want to sync? Paste its address on GitHub:{OFF}",
        f"{CYAN}›{OFF} {EPIC_PAGE}",
        f"{GREEN}✓{OFF} {READ}",
        f"{CYAN}?{OFF} {BOLD}Where does it go in CoDuck?{OFF}  {DIM}(↑ ↓ and Enter, or a number){OFF}",
        f"{DIM}┌─{OFF} {BOLD}What would be set up{OFF} {DIM}{'─' * 54}{OFF}",
        f"{DIM}│{OFF} 1  {BOLD}On GitHub{OFF}     the issue",
        f"{DIM}│{OFF} would create {BOLD}12{OFF} issues in CoDuck and none on GitHub.",
        f"{DIM}└{'─' * 77}{OFF}",
        f"  {DIM}Nothing is written yet. A number changes that line (several: 3 5); file{OFF}",
        f"{CYAN}?{OFF} {BOLD}Set it up? [Y/n]{OFF} ",
    ):
        assert coded in ran.written


def test_a_locale_that_is_not_utf8_gives_the_characters_of_ascii(sync, isolated, terminal):
    """At a terminal whose locale is not UTF-8 the drawn form takes the characters of ASCII: the same dialogue,
    with > where the user types, + for what was read or done, the keys of a list in words, and rules of +, =
    and |. Nothing that was written to the terminal is outside ASCII."""
    su.design(isolated, sync)

    ran = dialogue_a(terminal(env={"LC_ALL": "C", "LANG": "C"}), ASCII)

    su.same(ran.screen, ASCII.of(DIALOGUE_A))
    assert (ran.status, ran.written.isascii(), su.kept(NAME)) == (0, True, su.EPIC_CONFIG)


def test_the_arrow_keys_move_the_mark_of_a_list_in_place_and_the_return_key_takes_its_row(sync, isolated, terminal):
    """With no default the mark starts on no row, and the return key alone asks again. The up key then puts the
    mark on the last row and the down key on the first; past either end the mark stays where it is. The list
    is drawn once: each move draws the row that the mark left and the row it came to where they stand, also
    below a line of an answer that was not taken, and the cursor comes back to where the user types. The return
    key takes the marked row, which is cyan, and its number then stands where the user types, so that no prompt
    stays alone under the list."""
    su.design(isolated, sync)
    setup = terminal(EPIC)
    rows = WHERE.splitlines()[1:]

    setup.asked("› ", "Where does it go in CoDuck?")
    unmarked = shown(setup.written())
    setup.type("\n")
    setup.asked("› ", "Type a number from 1 to 6.")
    setup.type(UP)
    setup.shows("  › 6  a new project, about a new product")
    setup.type(DOWN + UP)
    setup.shows("  › 5  the project 6-docs-site         1 issue on its board")
    at_the_fifth = shown(setup.written())
    setup.type(UP * 6 + DOWN)
    setup.shows("  › 2  a new project, about 2-python-client")
    at_the_second = shown(setup.written())
    setup.type("\n")
    setup.asked("? Set it up? [Y/n] ")
    setup.type(END)
    ran = setup.ended()

    listed = WHERE.replace("    2  a", "  › 2  a") + "›\n✗ Type a number from 1 to 6.\n›"
    assert unmarked.endswith(f"✓ {READ}\n" + WHERE + "›")
    assert at_the_fifth.endswith(WHERE.replace("    5  the", "  › 5  the") + "›\n✗ Type a number from 1 to 6.\n›")
    assert at_the_second.endswith(listed)
    assert ran.screen.startswith(BANNER + f"✓ {READ}\n" + listed + f" 2\n✓ {PICKED}\n\n┌─ What would be set up ")
    assert (ran.status, unkeyed(ran.screen).endswith("? Set it up? [Y/n]\n" + STOPPED)) == (1, True)
    assert CODES.sub("", ran.written).count("Where does it go in CoDuck?") == 1
    assert f"{CYAN}{rows[1].replace('    2', '  › 2')}{OFF}" in ran.written


@pytest.mark.parametrize(
    ("keys", "mark", "typed", "then", "waits"),
    [
        ("\n", 1, " 1", f"✓ the product {PRODUCT}\n", "? Set it up? [Y/n] "),
        (f"3{ERASE}2\n", 1, " 2", "? What is that software called? [work]", "] "),
        (f"{DOWN}{DOWN}{UP}7\x15{PRODUCT}\n", 2, f" {PRODUCT}", f"✓ the product {PRODUCT}\n", "? Set it up? [Y/n] "),
        (f"{DOWN}{DOWN}\n", 3, " 3", "? Which folder? Type its path, or a pattern as ~/work/issues/*.md.\n›", "› "),
    ],
    ids=["the return key", "a number", "a name", "the keys"],
)
def test_a_list_takes_the_marked_row_or_the_number_or_the_name_that_is_typed(sync, isolated, terminal, keys, mark, typed, then, waits):
    """A list with a default starts with the mark on that row, which the return key takes. A row that the return
    key takes, the default or the one that the arrow keys marked, is shown where the user types as its number,
    as a number that was typed is, so no prompt stays alone under the list. A number or a name that is typed
    where the user types is shown there, can be mended with the key that erases a character and with the one
    that erases the line, and wins over the mark at the return key, wherever the keys moved the mark to. The
    answer of a title is typed on the line of its question, and the path of a folder below its question."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = terminal(REPO)

    setup.asked("› ", "Where do its issues go in CoDuck?")
    setup.type(keys)
    setup.asked(waits, then.removesuffix("›"))
    setup.type(INTERRUPT)
    ran = setup.ended()

    rows = [f"the product {PRODUCT}    4 issues", "a new product", "a folder of Markdown files, outside CoDuck"]
    listed = "".join(f"  {'›' if at == mark else ' '} {at}  {row}\n" for at, row in enumerate(rows, start=1))
    assert ran.status == 1
    assert f"✓ {REPO}, private, no issues yet\n? Where do its issues go in CoDuck?  (↑ ↓ and Enter, or a number)\n{listed}›{typed}\n{then}" in ran.screen


def test_the_return_key_keeps_the_row_of_a_line_that_holds_and_a_row_that_is_named_is_written(sync, isolated, terminal):
    """At the list of a line of the summary the marked row is what holds. The return key on it keeps what holds
    and writes nothing, also after the arrow keys moved the mark away and back. A row that the user names is
    written, by its number, also where it is the number of the row that holds, or by the mark that the arrow
    keys moved to it: so line 3 writes select = "both" for a typed 1 where issues are picked on both sides, and
    not for the return key."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = terminal(REPO, "-p", PRODUCT)

    def picks(keys: str) -> str:
        setup.asked("? Set it up? [Y/n] ")
        setup.type("3\n")
        setup.asked("› ", "Where are issues picked for the sync?")
        setup.type(keys)
        setup.asked("› ", "Which issues? Now:")
        setup.type("\n")
        setup.asked("? Set it up? [Y/n] ", "What would be set up")
        setup.type("file\n")
        return setup.asked("? Set it up? [Y/n] ", "format = 1")

    printed = [picks("\n"), picks(f"{DOWN}{UP}\n"), picks("1\n"), picks(f"{DOWN}\n")]
    setup.type(INTERRUPT)
    ran = setup.ended()

    assert [one.partition("select = ")[2].partition("\n")[0] for one in printed] == ["", "", '"both"', '"github"']
    assert ran.status == 1 and ran.screen.count("› 1\n? Which issues? Now: every issue.") == 3


def test_the_mark_moves_over_a_row_of_several_lines_and_stands_at_its_first_line(sync, isolated, terminal):
    """Rules 934 and 936: a row that the form broke takes several lines of the terminal, and the mark stands at
    its first line. The arrow keys move the mark onto such a row and away from it in place: each row is drawn
    where it stands, with every line of the marked row in its colour, and the cursor comes back to where the
    user types. The return key takes the row."""
    gs.seeded(isolated)
    sync.github.repo(su.LONG_REPO)
    setup = terminal(su.LONG_REPO, "-p", PRODUCT)
    rows = [
        "    1  on both sides",
        f"    2  on GitHub alone: its issues come in, and none of {PRODUCT} goes out",
        "    3  in CoDuck alone: its issues go out, and none of",
        f"       {su.LONG_REPO} comes in",
    ]

    def listed(mark: int) -> str:
        return "? 3 Where are issues picked for the sync?  (↑ ↓ and Enter, or a number)\n" + "".join(f"{f'  › {row[4:]}' if at == mark else row}\n" for at, row in enumerate(rows)) + "›"

    setup.asked("? Set it up? [Y/n] ")
    setup.type("3\n")
    setup.asked("› ", "Where are issues picked for the sync?")
    at_the_first = shown(setup.written())
    setup.type(DOWN + DOWN)
    setup.shows("  › 3  in CoDuck alone: its issues go out, and none of")
    at_the_third = shown(setup.written())
    setup.type(DOWN + UP)
    setup.shows(f"  › 2  on GitHub alone: its issues come in, and none of {PRODUCT} goes out")
    at_the_second = shown(setup.written())
    setup.type(DOWN + "\n")
    setup.asked("› ", "Which issues? Now:")
    setup.type(INTERRUPT)
    ran = setup.ended()

    assert [at_the_first.endswith(listed(0)), at_the_third.endswith(listed(2)), at_the_second.endswith(listed(1))] == [True, True, True]
    assert ran.status == 1 and listed(2) + " 3\n? Which issues? Now:" in ran.screen
    assert f"{CYAN}  › {rows[2][4:]}{OFF}" in ran.written and f"{CYAN}{rows[3]}{OFF}" in ran.written
    assert CODES.sub("", ran.written).count("Where are issues picked for the sync?") == 1


def test_an_address_that_is_wider_than_the_line_is_taken_whole_at_a_list(sync, isolated, terminal):
    """The list of where a project goes on GitHub takes an address, which a person pastes. What is typed at a list
    is drawn anew at each key, which a line that the terminal breaks cannot be: of an address that is wider than
    the line the end is shown, which names the issue, with the cut of the set before it, and the address is taken
    whole, so that setup reads the issue that was pasted and not one whose address is a part of it."""
    su.design(isolated, sync)
    wide = "acme/a-repository-whose-name-is-wider-than-others"
    sync.github.repo(wide)
    numbers = [sync.github.issue(wide, title).rpartition("#")[2] for title in ("Wrong one", *(f"Issue {at}" for at in range(2, 12)), "Roadmap")]
    address = f"https://github.com/{wide}/issues/12"
    setup = terminal()

    setup.asked("› ", "What do you want to sync?")
    setup.type("\n")
    setup.asked("› ", "What on this machine?")
    setup.type("4\n")
    setup.asked("› ", "Where on GitHub does it go?")
    setup.type(f"{address}\n")
    setup.asked("? Set it up? [Y/n] ", "What would be set up")
    setup.type(INTERRUPT)
    ran = setup.ended(200)

    assert (len(address), numbers[0], numbers[-1], ran.status) == (78, "1", "12", 1)
    assert "? Where on GitHub does it go?  (↑ ↓ and Enter, a number, or an address)\n" in ran.screen
    assert f'› …{address[-76:]}\n✓ {wide}#12 "Roadmap", open, no\n  sub-issues yet\n' in ran.screen and "Wrong one" not in ran.screen


@pytest.mark.parametrize(
    ("keys", "typed", "then"),
    [("\n", " 1", f"✓ the product {PRODUCT}\n"), ("2\n", " 2", "? What is that software called? [work]"), (f" {END}{END}", " 1", f"✓ the product {PRODUCT}\n")],
    ids=["the return key", "a number", "a blank and the end of the line"],
)
def test_a_list_that_is_answered_by_a_line_shows_the_number_of_the_row_that_the_return_key_takes(sync, isolated, terminal, keys, typed, then):
    """A list that the terminal cannot show whole, here on a terminal of three lines, is answered by a line that
    the terminal itself reads and shows, in the settings it has. The return key alone takes the marked row there
    too, and its number then stands where the user types, on the line of the prompt, as a number that was typed
    stands there: no prompt stays alone under the list. A line that holds blanks alone and that the key for the
    end of the input hands over is the same answer; the cursor then still stands in the line of the prompt, and
    the number is written there."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = terminal(REPO, lines=3)

    setup.asked("› ", "Where do its issues go in CoDuck?")
    at_the_list = setup.settings()
    setup.type(keys)
    setup.asked("] ", then)
    setup.type(INTERRUPT)
    ran = setup.ended()

    rows = f"  › 1  the product {PRODUCT}    4 issues\n    2  a new product\n    3  a folder of Markdown files, outside CoDuck\n"
    assert (ran.status, at_the_list) == (1, setup.before)
    assert f"? Where do its issues go in CoDuck?  (a number, or Enter for 1)\n{rows}›{typed}\n{then}" in ran.screen


def test_the_report_of_a_first_sync_run_that_leaves_something_is_broken_at_blanks_at_a_terminal(sync, isolated, terminal):
    """Rule 927: at a terminal, where the first sync run left open items and setup prints its report, each line of
    the report that is wider than the terminal is broken at a blank and set in, so that the terminal cuts no
    word: but for a word that is wider than the terminal by itself, as the path of the folder of open items, the
    terminal shows what a much wider one would. So does it for each line of the summary before it, but for an
    address, which is printed whole behind the gutter. Setup ends with the exit status of the run."""
    su.design(isolated, sync)
    setup = terminal()

    setup.asked("› ", "What do you want to sync?")
    setup.type("\n")
    setup.asked("› ", "What on this machine?")
    setup.type("4\n")
    setup.asked("› ", "Where on GitHub does it go?")
    setup.type(f"{EPIC}\n")
    setup.asked("? Set it up? [Y/n] ")
    setup.type("\n")
    setup.asked("? Run it now? [y/N] ")
    setup.type("y\n")
    ran = setup.ended()

    report = ran.screen.partition("sync run ")[2]
    wider = [line for line in shown(ran.written, 1000).partition("sync run ")[2].splitlines() if len(line) > 80 and "://" not in line]
    assert ran.status == 3 and report.rstrip().endswith("Something is left: this sync run ends with 3.")
    assert "  pushed             2-sort-by-date  acme/work#142  state: Backlog to In\n      progress\n" in report
    assert "  pulled             project:4-parser-rewrite  acme/work#128  twin: none to\n      acme/work#128\n" in report
    assert "  pushed             1-fold-accents  acme/work#141  state: Backlog to Todo\n  pushed " in report
    assert [line.strip().count(" ") for line in wider] == [0] * len(wider)


def test_the_line_of_progress_becomes_the_line_of_what_was_read_and_leaves_no_frame(sync, isolated, terminal):
    """While GitHub is read the terminal shows one line of progress, whose frames follow each other in the order
    of the spinner, each drawn from the start of the same line. Once the address is read, that line is erased
    and the line of what was read stands in its place, right below the address that was typed: the terminal
    shows no frame and no word of the line of progress."""
    su.design(isolated, sync)
    setup = terminal(tick=0.002)
    reading = f" Reading {EPIC} as {LOGIN}"

    setup.asked("› ", "What do you want to sync?")
    setup.type(f"{EPIC_PAGE}\n")
    setup.asked("› ", "Where does it go in CoDuck?")
    setup.type(END)
    ran = setup.ended()

    drawn_frames = re.findall(rf"(\r?)(.){re.escape(reading)}", CODES.sub("", ran.written))
    assert len(drawn_frames) >= 3 and [frame for _, frame in drawn_frames] == [UTF8.frames[at % 10] for at in range(len(drawn_frames))]
    assert [start for start, _ in drawn_frames] == ["", *["\r"] * (len(drawn_frames) - 1)]
    assert f"{reading}\r{ESC}[K{GREEN}✓{OFF} {READ}" in ran.written
    assert f"› {EPIC_PAGE}\n✓ {READ}\n? Where does it go in CoDuck?" in ran.screen
    assert "Reading" not in ran.screen and not set(UTF8.frames) & set(ran.screen)


def test_an_interrupt_while_github_is_read_leaves_no_line_of_progress_behind(sync, isolated, terminal, tmp_path):
    """Where the key of an interrupt is typed while the line of progress turns, here before a gh that takes a
    second and a half for each answer, setup leaves with 1 and its one line, which starts at the start of the
    line where the line of progress stood: the terminal shows no frame and no word of it."""
    su.design(isolated, sync)
    slow = tmp_path / "slow"
    slow.mkdir()
    program = slow / "gh"
    program.write_text(f"#!{sys.executable}\nimport os, sys, time\ntime.sleep(1.5)\nos.execv({str(sync.stand_in.program)!r}, sys.argv)\n")
    program.chmod(0o755)
    setup = terminal(env={"PATH": f"{slow}{os.pathsep}{sync.stand_in.env()['PATH']}"})

    setup.asked("› ", "What do you want to sync?")
    setup.type(f"{EPIC_PAGE}\n")
    setup.shows(f"Reading {EPIC} as {LOGIN}")
    setup.type(INTERRUPT)
    ran = setup.ended()

    assert ran.status == 1
    assert ran.screen.endswith(f"› {EPIC_PAGE}\n" + STOPPED)
    assert "Reading" not in ran.screen and not set(UTF8.frames) & set(ran.screen)


def test_a_refusal_while_the_line_of_progress_turns_leaves_no_frame_before_its_line(sync, isolated, terminal):
    """However setup ends, its line of progress has gone first. Where the first sync run is refused while that
    line turns, here since another process holds the lock of a sync run, setup ends with 1 and the line of the
    refusal, which starts at the start of a line and names what was made: the terminal shows no frame and no
    word of the line of progress."""
    su.design(isolated, sync)
    setup = terminal(EPIC, "-p", CLIENT)
    holder = subprocess.Popen([sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        setup.asked("? Set it up? [Y/n] ")
        setup.type("\n")
        setup.asked("? Run it now? [Y/n] ")
        setup.type("\n")
        ran = setup.ended()
    finally:
        holder.communicate("\n", timeout=LIMIT)

    refused = (
        "coduck: another sync run goes on this machine, and one goes at a time; run this one once it has ended; "
        f"setup created the project {MADE} and saved the sync config {NAME}, and coduck gh sync run {NAME} makes the first sync run"
    )
    broken = "".join(f"{refused[at : at + 80].rstrip()}\n" for at in range(0, len(refused), 80))
    assert (ran.status, sorted(su.registered())) == (1, [NAME])
    assert ran.screen.endswith("? Run it now? [Y/n]\n" + broken)
    assert "Running" not in ran.screen and not set(UTF8.frames) & set(ran.screen)


def test_a_key_typed_before_a_list_is_asked_takes_its_row(sync, isolated, terminal):
    """The settings of the terminal change for a list without a loss of what was typed before: the number of a
    row that is typed together with the address, while the list is not on the terminal yet, takes that row once
    the list is asked, and is shown where the user types."""
    su.design(isolated, sync)
    setup = terminal()

    setup.asked("› ", "What do you want to sync?")
    setup.type(f"{EPIC_PAGE}\n2\n")
    setup.asked("? Set it up? [Y/n] ", f"{UTF8.done} {PICKED}")
    setup.type(END)
    ran = setup.ended()

    assert ran.status == 1
    assert WHERE + f"› 2\n✓ {PICKED}\n" in ran.screen


@pytest.mark.parametrize("how", ["an answer", "an interrupt", "the end of the input"])
def test_the_settings_of_the_terminal_are_changed_for_a_list_alone_and_put_back(sync, isolated, terminal, how):
    """A text answer is a line that the terminal itself reads, so at such a question its settings are as they
    were. For a list alone setup reads keys: the terminal then hands over each key at once and shows none.
    Whatever ends the list, an answer, the key of an interrupt or the end of the input, the settings are as
    they were again, and where setup was stopped it leaves with 1 and its one line, which starts at the start
    of a line: the cursor stands below the line of the prompt."""
    su.design(isolated, sync)
    setup = terminal()
    keys = termios.ICANON | termios.ECHO

    setup.asked("› ", "What do you want to sync?")
    at_a_line = setup.settings()
    setup.type(f"{EPIC_PAGE}\n")
    setup.asked("› ", "Where does it go in CoDuck?")
    at_a_list = setup.settings()
    if how == "an answer":
        setup.type("2\n")
        setup.asked("? Set it up? [Y/n] ")
        after = setup.settings()
        setup.type(INTERRUPT)
    else:
        setup.type(INTERRUPT if how == "an interrupt" else END)
        after = None
    ran = setup.ended()

    assert at_a_line == setup.before and at_a_line[3] & keys == keys
    assert at_a_list[3] & keys == 0 and at_a_list[3] & termios.ISIG
    assert after in (None, setup.before) and setup.settings() == setup.before
    assert ran.status == 1
    assert unkeyed(ran.screen).endswith(("? Set it up? [Y/n]\n" if how == "an answer" else WHERE + "›\n") + STOPPED)
    assert su.registered() == {} and su.writes(sync.github) == []


@pytest.mark.parametrize(("value", "coloured"), [("1", False), ("", True)], ids=["set", "empty"])
def test_no_color_takes_the_colour_and_the_weight_away_and_nothing_else(sync, isolated, terminal, value, coloured):
    """Where NO_COLOR is set and not empty, nothing that setup writes holds the code of a colour or of a weight,
    and the terminal shows the same text; an empty NO_COLOR is none."""
    su.design(isolated, sync)
    setup = terminal(EPIC, env={"NO_COLOR": value})

    setup.asked("› ", "Where does it go in CoDuck?")
    setup.type(END)
    ran = setup.ended()

    assert ran.screen == BANNER + f"✓ {READ}\n" + WHERE + "›\n" + STOPPED
    assert (CODES.search(ran.written) is not None, f"{GREEN}✓{OFF}" in ran.written) == (coloured, coloured)


@pytest.mark.parametrize(
    ("env", "columns"),
    [({"TERM": "dumb", "LC_ALL": "C", "LANG": "C"}, 80), ({"TERM": "dumb"}, 80), ({}, 39)],
    ids=["TERM is dumb and the locale is not UTF-8", "TERM is dumb", "a terminal of 39 columns"],
)
def test_setup_takes_the_plain_form_at_a_terminal_that_cannot_draw(sync, isolated, terminal, env, columns):
    """Where TERM is dumb, whatever the locale, and on a terminal of fewer than 40 columns, setup takes the plain
    form though its input and its output are a terminal: no banner, the question in column 1, the prompt of
    the plain form, and no sequence of a terminal in what it writes."""
    su.design(isolated, sync)
    setup = terminal(env=env, columns=columns)

    setup.asked("> ", "What do you want to sync?")
    setup.type(f"{EPIC_PAGE}\n")
    setup.asked("> ", "Where does it go in CoDuck?")
    setup.type(END)
    ran = setup.ended(columns=80)

    assert unkeyed(ran.screen) == su.FIRST + f"> {EPIC_PAGE}\n  Reading {EPIC} as {LOGIN} ...\n  ok: {READ}\n" + su.WHERE + ">\n" + STOPPED
    assert (ran.status, ESC in ran.written) == (1, False)


@pytest.mark.parametrize("columns", [80, 44])
def test_a_summary_that_the_checks_refuse_says_so_under_the_rule_of_the_first_sync_run_at_a_terminal(sync, isolated, terminal, tmp_path, columns):
    """Rule 929, drawn: at a terminal, where another sync config of the product has the reviewer's name stand for
    another login, the refusal stands above the summary behind its marker, and under the rule of the first sync
    run, where what the run would create stands else, with its links, one line says that the run cannot be
    planned until the lines above are taken. On a terminal of 44 columns that line is broken at a blank, and at
    either width nothing that setup drew is wider than the form. The last question follows, and a no writes
    nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    gs.kept("other", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{su.DOCS}"\nusername = "ada"\n', "default")
    before = su.everything(isolated, sync, tmp_path)
    width = columns - 2
    setup = terminal(REPO, "-p", PRODUCT, "-y", columns=columns)

    setup.asked("? Set it up? [Y/n] ")
    setup.type("n\n")
    ran = setup.ended()

    said = ["│ cannot be planned until the lines above are taken."] if columns == 80 else ["│ cannot be planned until the lines above", "│ are taken."]
    part = [f"├─ The first sync run {'─' * (width - 22)}", *said, f"└{'─' * (width - 1)}"]
    lines = ran.screen.splitlines()
    assert ran.status == 0 and " ".join(ran.screen.split()).endswith("? Set it up? [Y/n] n Nothing was set up, and nothing was written.")
    assert [line for line in lines if line.startswith("├")] == part[:1] and lines[lines.index(part[0]) :][: len(part)] == part
    assert "✗ line 7: the sync config other is of the same local issue store and maps a value differently: assignees: " in " ".join(ran.screen.split())
    assert (ran.screen.count("The first sync run"), "would create" in ran.screen, "See them first" in ran.screen) == (1, False, False)
    assert max(len(line) for line in lines) <= width, ran.screen
    assert su.everything(isolated, sync, tmp_path) == before and su.writes(sync.github) == []


@pytest.mark.parametrize("columns", [80, 44])
def test_a_refusal_that_names_no_line_says_what_is_to_be_mended_under_the_rule_of_the_first_sync_run_at_a_terminal(sync, isolated, terminal, tmp_path, columns):
    """Rules 825 and 929, drawn: at a terminal, where setup goes on as the replacement of a sync config whose
    sync run was cut before its create, the refusal of its open step stands above the summary behind its marker
    with no number of a line, and under the rule of the first sync run one line says that the run cannot be
    planned until what is not taken above the summary is mended, and nothing of the lines above. On a terminal
    of 44 columns that line is broken at a blank, and at either width nothing that setup drew is wider than the
    form. The last question follows, and a no writes nothing."""
    su.design(isolated, sync)
    assert su.above(sync) == su.ABOVE
    first = sync.run(tmp_path, "gh", "sync", "setup", "-i", su.REWRITE, "-u", su.ABOVE, "-y")
    sync.github.cut("create", "before")
    cut = sync.run(tmp_path, "gh", "sync", "run", "parser-rewrite", "-y")
    before = su.everything(isolated, sync, tmp_path)
    width = columns - 2
    setup = terminal("-i", su.REWRITE, "-u", su.ABOVE, "-y", columns=columns)

    setup.asked("? Set it up? [Y/n] ")
    setup.type("n\n")
    ran = setup.ended()

    said = ["│ cannot be planned until what is not taken above the summary is mended."] if columns == 80 else ["│ cannot be planned until what is not", "│ taken above the summary is mended."]
    part = [f"├─ The first sync run {'─' * (width - 22)}", *said, f"└{'─' * (width - 1)}"]
    lines = ran.screen.splitlines()
    screen = " ".join(ran.screen.split())
    assert (first.status, cut.status, ran.status) == (0, -signal.SIGKILL, 0) and screen.endswith("? Set it up? [Y/n] n Nothing was set up, and nothing was written.")
    assert [line for line in lines if line.startswith("├")] == part[:1] and lines[lines.index(part[0]) :][: len(part)] == part
    assert "✗ the sync config parser-rewrite has an open step, step 1, create-github of project:4-parser-rewrite, and is not retired while it has one: " in screen
    assert (screen.count("✗ line"), screen.count("the lines above"), ran.screen.count("The first sync run"), "would create" in ran.screen, "See them first" in ran.screen) == (0, 0, 1, False, False)
    assert max(len(line) for line in lines) <= width, ran.screen
    assert su.everything(isolated, sync, tmp_path) == before and su.writes(sync.github) == []


def test_a_terminal_of_60_columns_is_drawn_at_its_width(sync, isolated, terminal):
    """At a terminal of 60 columns setup draws: the banner, the results and the summary are broken within 58
    columns and the rules are 58 wide, so that the terminal itself breaks no line of them."""
    su.design(isolated, sync)
    setup = terminal(EPIC, "-p", CLIENT, columns=60)

    setup.asked("? Set it up? [Y/n] ")
    setup.type("n\n")
    ran = setup.ended()

    assert ran.status == 0
    su.same(
        ran.screen,
        "   _\n"
        f" >(.)__   CoDuck {VERSION}   sync setup\n"
        "  (___/   Ctrl-C leaves at any moment, and nothing is\n"
        "          written before your yes.\n"
        "\n"
        f"✓ {READ}\n"
        f"✓ {PICKED}\n"
        "\n"
        "┌─ What would be set up ──────────────────────────────────\n"
        "│ 1  On GitHub     the issue acme/work#128 \"The split\n"
        "│                  view\"\n"
        f'│ 2  In CoDuck     a new project "{TITLE}", about\n'
        f"│                  {CLIENT}\n"
        "│ 3  Which issues  all 12 sub-issues of #128\n"
        "│ 4  New issues    created on both sides; one you put on\n"
        "│                  the board goes to acme/work, under\n"
        "│                  #128, once it is in todo or further\n"
        "│ 5  Kept equal    title, text, state, labels, assignees,\n"
        "│                  milestone, comments; of the project and\n"
        "│                  #128 the title, the text and open or\n"
        "│                  closed; no relations between issues\n"
        f"│ 6  Name          {NAME}\n"
        f"│ 7  Other         GitHub is asked every 5 minutes; {REVIEWER} is\n"
        f"│                  {LOGIN} there\n"
        "├─ The first sync run ────────────────────────────────────\n"
        "│ would create 12 issues in CoDuck and none on GitHub.\n"
        "│ See them first:\n"
        f"│   {EPIC_PAGE}\n"
        "└─────────────────────────────────────────────────────────\n"
        "  Nothing is written yet. A number changes that line\n"
        "  (several: 3 5); file shows the sync config, the small\n"
        "  file that holds all of this.\n"
        "? Set it up? [Y/n] n\n"
        "  Nothing was set up, and nothing was written.\n",
    )
