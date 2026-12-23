"""Rules 805 to 809 and 927 to 932: coduck gh sync setup, the guided way to a sync config.

setup asks what to sync as one address on GitHub, an issue, a repository or a GitHub Project, then where it lands in
CoDuck, and shows one summary of seven numbered lines that ends with what the first sync run would create. A number
changes a line, several numbers several lines, and the word file prints the sync config. Nothing is written before
the yes, but for what GitHub answered about the assignees and the milestones it can take (rule 895). After the yes
the checks of new run once more, a product and a project that the user asked for are made, the sync config is
saved, and the first sync run is offered. Nothing in the way ends setup: an answer that it cannot use gets one line
and the prompt again, and setup ends only by a no, by an interrupt or by the end of its input. Input that is no
terminal is read line by line, and an argument answers its question. Rule 931: before the yes nothing is read from
GitHub twice. Rule 918: a question that nobody can read counts as answered with no.

The tests drive the plain form, which setup takes wherever its output is no terminal; those of the drawn form are
in test_gh_sync_setup_look.py. Most run the command with its answers on a pipe, which setup
echoes, so that a test holds the whole text as a terminal shows it; a test that changes GitHub or CoDuck between two
answers runs it at a pseudo terminal, in the child Python of ghfixtures.syncing or in one that syncs every sync
attribute, reads each question before it answers, and gives up, killing the child, where a question does not come
in time. GitHub is the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no test
reaches GitHub."""

from __future__ import annotations

import difflib
import json
import os
import pty
import re
import select
import shlex
import signal
import subprocess
import sys
import termios
import time
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import repositoryfixtures as rp
import statefixtures as sf
import syncconfigcases as cases
from coduck import syncconfig, syncdb, syncsetup, syncvalues
from conftest import CLIUSER, REVIEWER, WEBUSER, Result, environment, git_config

PRODUCT, REPO, LOGIN = gs.PRODUCT, gs.REPO, gh.LOGIN
DOCS = "acme/docs"
BOARD = "orgs/acme/projects/7"
PROMPT = "> "
# Seconds a question may take to come, and the command to end.
LIMIT = 90
# The child Python of a test of setup as a version that syncs every sync attribute: the command as cli.main runs it.
EVERY = "import sys\nfrom coduck import cli, syncconfig, syncrun\nsyncconfig.BUILT = frozenset(syncconfig.ATTRIBUTES)\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\nsys.exit(cli.main(sys.argv[1:]))\n"
# The child Python of a test of setup whose database waits a fifth of a second for another process that writes it.
HURRIED = "import sys\nfrom coduck import cli, syncdb, syncrun\nsyncdb.TIMEOUT = 0.2\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\nsys.exit(cli.main(sys.argv[1:]))\n"
# The child Python of a test of setup that asks which issues above three selected issues of a repository.
SMALL = "import sys\nfrom coduck import cli, syncrun, syncsetup\nsyncsetup.LARGE = 3\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\nsys.exit(cli.main(sys.argv[1:]))\n"
# The child Python of a test of setup in which the making of a project is refused, as where it fails after the
# product it is about was made.
NO_PROJECT = (
    "import sys\nfrom coduck import cli, common, issues, syncrun\n\n\ndef refused(*args, **named):\n    raise common.Refused('no project is made now')\n\n\n"
    "issues.create_project_change = refused\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\nsys.exit(cli.main(sys.argv[1:]))\n"
)
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of", "update-times")
STOPPED = "coduck: gh sync setup was stopped before your yes, so nothing was written\n"
NOTHING = "  Nothing was set up, and nothing was written.\n"
FIRST = (
    "What do you want to sync? Paste its address on GitHub:\n"
    "    an issue (an epic)  becomes a project in CoDuck, its sub-issues the board\n"
    "    a repository        its issues go to a product in CoDuck; add label:NAME\n"
    "                        after it for only the issues that carry that label\n"
    "    a GitHub Project    its issues become the board of a project in CoDuck\n"
    "  Or press Enter to start from what is on this machine.\n"
)
UNDER = "  Nothing is written yet. A number changes that line (several: 3 5); file\n  shows the sync config, the small file that holds all of this.\n"
CHANGED = "  * changed. Nothing is written yet. A number changes that line (several:\n  3 5); file shows the sync config, the small file that holds all of this.\n"
# What the second part of the summary says where issues are on both sides already: the first sync run reads their
# comments, and setup does not.
ALSO_COMMENTS = "  It would also bring the comments of the issues that are on both sides.\n"
# What the summary says in the place of what the first sync run would do, while the checks refuse the sync config:
# where the refusal names a line of the summary, and where it names none.
UNTIL_TAKEN = "  The first sync run cannot be planned until the lines above are taken.\n"
UNTIL_MENDED = "  The first sync run cannot be planned until what is not taken above the\n  summary is mended.\n"
SET_UP = "Set it up? [Y/n]\n"
RUN_NOW = "Run it now? [Y/n]\n"
# What new refuses a sync config with whose label row maps bug to flaw, beside the sync config other, which maps it
# to defect.
LABEL_CLASH = (
    'the sync config other is of the same local issue store and maps a value differently: labels: the local value "bug" maps to "flaw" on GitHub, and to "defect" in the other sync config; '
    "two sync configs of one local issue store map every value alike"
)
STATUSES = "Draft, Backlog, Todo, In progress, In review, Done, Not planned and Duplicate"
NO_ISSUE_FILES = "none: files in this state are no issue files, and the sync leaves them out"

# The world of the dialogues of the design: three products, two open projects, and on GitHub the team's private
# repository with an issue that has twelve sub-issues.
ENGINE, CLIENT, MANUAL = "1-engine", "2-python-client", "3-docs"
REWRITE, SITE = "4-parser-rewrite", "6-docs-site"
EPIC = f"{REPO}#128"
EPIC_PAGE = f"https://github.com/{REPO}/issues/128"


def listed(root: str, name: str, more: str = "") -> str:
    """Rule 733: the address of CoDuck's page under See them first: the Issues list with the filter of a sync
    config of the product or the project named that asks for no state, and with the terms given after it."""
    return f"http://localhost:8090/issues?q=no%3Atwin+{root}%3A{name}+-state%3Ainbox%2Cproposed{more}&state=all"
TITLE = "The split view"
BRIEF = "Two panes, side by side."
MADE = "7-the-split-view"
NAME = "the-split-view"
SUB_ISSUES = 12
CLIENT_ISSUES = {
    "1-fold-accents": sf.issue("Fold accents", product=CLIENT, state="todo", labels=["search"]),
    "2-sort-by-date": sf.issue("Sort by date", product=CLIENT, state="in progress", labels=["search"]),
    "3-crash-on-paste": sf.issue("Crash on paste", product=CLIENT, state="inbox", labels=["bug"]),
    "4-dark-mode": sf.issue("Dark mode", product=CLIENT, state="proposed"),
}
OTHER_ISSUES = {
    "5-parse-faster": sf.issue("Parse faster", product=ENGINE, state="todo"),
    "6-say-how-to-install": sf.issue("Say how to install", product=MANUAL, state="todo"),
}
PROJECTS = {
    REWRITE: sf.project("Parser rewrite", product=CLIENT, issues=["1-fold-accents", "2-sort-by-date", "4-dark-mode"]),
    SITE: sf.project("Docs site", product=MANUAL, issues=["6-say-how-to-install"]),
}
WHERE = (
    "Where does it go in CoDuck?  (a number)\n"
    f"    1  a new project, about {ENGINE}\n"
    f"    2  a new project, about {CLIENT}\n"
    f"    3  a new project, about {MANUAL}\n"
    f"    4  the project {REWRITE}    3 issues on its board\n"
    f"    5  the project {SITE}         1 issue on its board\n"
    "    6  a new project, about a new product\n"
)
ON_THIS_MACHINE = (
    "What on this machine?  (a number)\n"
    f"    1  the product {ENGINE}            1 issue\n"
    f"    2  the product {CLIENT}     4 issues\n"
    f"    3  the product {MANUAL}              1 issue\n"
    f"    4  the project {REWRITE}    3 issues on its board\n"
    f"    5  the project {SITE}         1 issue on its board\n"
    "    6  a folder of Markdown files\n"
)
KEPT_EQUAL = "  5  Kept equal    title, text, state, labels, assignees, milestone,\n"
OF_THE_PROJECT = "                   comments; of the project and #128 the title, the text\n                   and open or closed; no relations between issues\n"
NO_RELATIONS = "                   comments; no relations between issues\n"
OTHER = f"  7  Other         GitHub is asked every 5 minutes; {REVIEWER} is {LOGIN} there\n"


class Setup:
    """coduck gh sync setup at a pseudo terminal: its standard input is the terminal, which does not echo, and what
    it prints comes through pipes, so that a test reads the questions alone."""

    def __init__(self, sync: gs.Sync, cwd: Path, args: Sequence[object] = (), every: bool = False, env: dict[str, str | None] | None = None, code: str | None = None) -> None:
        self.master, slave = pty.openpty()
        quiet = termios.tcgetattr(slave)
        quiet[3] &= ~termios.ECHO
        termios.tcsetattr(slave, termios.TCSANOW, quiet)
        words = ["gh", "sync", "setup", *map(str, args)]
        command = [sys.executable, "-c", code or EVERY, *words] if every or code else gh.syncing(*words)
        self.proc = subprocess.Popen(command, cwd=cwd, env=environment({**sync.stand_in.env(), **(env or {})}), stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        os.close(slave)
        assert self.proc.stdout is not None
        self.reads = self.proc.stdout.fileno()
        self.out = ""
        self.read = 0
        self.open = True

    def fail(self, why: str) -> AssertionError:
        self.proc.kill()
        return AssertionError(f"{why}; setup printed:\n{self.out}\nand on standard error:\n{self.closed().err}")

    def asked(self) -> str | None:
        """What setup printed since the last answer, up to its next prompt, which is left out; None where it printed
        to its end instead."""
        deadline = time.monotonic() + LIMIT
        while self.open and not self.out.endswith(PROMPT):
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self.reads], [], [], left)[0]:
                raise self.fail(f"no question came within {LIMIT} seconds")
            data = os.read(self.reads, 65536)
            self.open = bool(data)
            self.out += data.decode()
        if not self.out.endswith(PROMPT):
            return None
        block, self.read = self.out[self.read : -len(PROMPT)], len(self.out)
        self.out += "\n"
        self.read += 1
        return block

    def type(self, text: str) -> None:
        os.write(self.master, f"{text}\n".encode())

    def answers(self, *script: tuple[str, str]) -> list[str]:
        """Answers each question of the script, which names how its line starts, and nothing for the prompt that
        comes again after an answer that was not taken; gives what setup printed before each answer."""
        blocks = []
        for starts, answer in script:
            block = self.asked()
            if block is None or not question(block).startswith(starts) or (not starts and question(block)):
                raise self.fail(f"the question {starts!r} did not come")
            blocks.append(block)
            self.type(answer)
        return blocks

    def unread(self) -> None:
        """Closes the reader of what setup prints, as a program does that stopped reading it."""
        assert self.proc.stdout is not None
        self.proc.stdout.close()
        self.open = False

    def stopped(self, asked: bool = False) -> Result:
        """Ends the input at the next question, or at the one that was read already, and gives how setup ended."""
        if not asked:
            self.asked()
        os.write(self.master, b"\x04")
        return self.closed()

    def closed(self) -> Result:
        """How setup ended, with everything it printed; a setup that does not end is killed."""
        try:
            out, err = self.proc.communicate(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            out, err = self.proc.communicate()
            raise AssertionError(f"setup did not end within {LIMIT} seconds; it printed:\n{self.out}{out.decode()}") from None
        finally:
            if self.master >= 0:
                os.close(self.master)
                self.master = -1
        self.out += out.decode()
        return Result(self.proc.returncode, self.out, err.decode())


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


@pytest.fixture
def every(monkeypatch) -> None:
    """The test's own process as a version that syncs every sync attribute, for a sync config that the test registers
    by hand and that names one."""
    monkeypatch.setattr(syncconfig, "BUILT", frozenset(syncconfig.ATTRIBUTES))


@pytest.fixture
def started(sync: gs.Sync, tmp_path: Path) -> Iterator:
    """Starts setup at a pseudo terminal with the arguments given, in the folder of the test, or in the one given,
    in the child Python of the code where one is given; after the test every child has ended."""
    made: list[Setup] = []

    def start(*args: object, cwd: Path | None = None, every: bool = False, env: dict[str, str | None] | None = None, code: str | None = None) -> Setup:
        made.append(Setup(sync, tmp_path if cwd is None else cwd, args, every, env, code))
        return made[-1]

    yield start
    for one in made:
        if one.proc.poll() is None:
            one.proc.kill()
            one.proc.wait()
        if one.master >= 0:
            os.close(one.master)


def piped(sync: gs.Sync, cwd: Path, answers: Sequence[str], *args: object, code: str | None = None, env: Mapping[str, str | None] | None = None) -> Result:
    """Runs setup with the arguments given and its answers on a pipe, a line each, after which its input ends; gives
    how it ended, with everything it printed, the answers among it, which setup echoes."""
    words = ["gh", "sync", "setup", *map(str, args)]
    command = [sys.executable, "-c", code, *words] if code else gh.syncing(*words)
    proc = subprocess.run(command, cwd=cwd, env=environment({**sync.stand_in.env(), **(env or {})}), input="".join(f"{answer}\n" for answer in answers), capture_output=True, text=True, timeout=LIMIT, check=False)
    return Result(proc.returncode, proc.stdout, proc.stderr)


def same(printed: str, expected: str) -> None:
    """Holds what setup printed to its whole text, and where the two differ fails with the lines that do, since a
    dialogue is longer than a failure shows."""
    if printed != expected:
        raise AssertionError("setup printed another text than expected (-), namely (+):\n" + "\n".join(difflib.unified_diff(expected.splitlines(), printed.splitlines(), lineterm="", n=2)))


def question(block: str) -> str:
    """The line of the question a block ends with: its last line that is not indented, nothing where it has none,
    as after an answer that was not taken, where the prompt comes again alone."""
    return next((line for line in reversed(block.splitlines()) if line and not line.startswith(" ")), "")


def rows(block: str) -> list[str]:
    """The rows of the list a block ends with, each without its number, with one blank for each run; a row that
    setup broke at a blank is given whole, with the lines that follow its first one under its words."""
    found: list[str] = []
    whole = False
    for line in block.splitlines():
        if re.match(r" +\d+  ", line):
            found.append(" ".join(line.split()[1:]))
            whole = True
        elif whole and line.startswith(" " * 7):
            found[-1] += " " + " ".join(line.split())
        else:
            whole = False
    return found


def numbered(block: str, words: str) -> str:
    """The number of the row of a block that holds the words."""
    found = re.search(rf"^ +(\d+)  .*{re.escape(words)}", block, re.MULTILINE)
    assert found is not None, f"no row holds {words!r} in:\n{block}"
    return found[1]


def line_of(out: str, number: int) -> str:
    """The text of one line of the last summary that setup printed, with one blank for each run."""
    summary = out.rpartition("  What would be set up:\n")[2]
    found = re.search(rf"^  {number}[ *] \S.*?(?=^  \d[ *] |^  \S|\Z)", summary, re.MULTILINE | re.DOTALL)
    assert found is not None, f"the summary has no line {number} in:\n{summary}"
    return " ".join(found[0].split()[3 if number in (1, 2, 3, 4, 5) else 2 :])


def config_in(out: str) -> str:
    """The sync config that setup printed last on the word file, as the text of its file: the indented lines from
    the one that names the format on, without their indent, up to the question that comes again."""
    lines = []
    for line in out[out.rindex("  format = ") :].split("\n"):
        if line and not line.startswith("  "):
            break
        lines.append(line[2:])
    return "\n".join(lines).strip("\n") + "\n"


def registered() -> dict[str, dict]:
    """Every sync config the database of the test holds, by its name."""
    return {row["name"]: row for row in syncdb.Db().configs()}


def kept(name: str) -> str:
    """The sync config that the database of the test holds under the name, as the text of its file."""
    db = syncdb.Db()
    return db.file_of(name).read_text()


def writes(github: gh.GitHub) -> list[str]:
    """The requests that came to the stand-in and are no reads: any but a GET and a query of GraphQL."""
    return [f"{request.method} {request.path} ({request.op})" for request in github.requests() if request.method != "GET" and request.op not in QUERIES]


def sent_twice(requests: list[gh.Request]) -> list[str]:
    """What the stand-in took each of the requests for that came a second time: one with the method, the address,
    the query, the body and the tag of a request before it."""
    seen: set[str] = set()
    twice = []
    for one in requests:
        asked = json.dumps([one.method, one.path, one.query, one.body, one.headers.get("if-none-match")], sort_keys=True)
        if asked in seen:
            twice.append(one.op)
        seen.add(asked)
    return twice


def everything(isolated, sync: gs.Sync, tmp_path: Path) -> tuple:
    """What a setup that wrote nothing leaves as it was: the state folder but for what the GitHub sync keeps, what
    the stand-in for GitHub holds, the sync configs of the database, and the files of the folder setup ran in."""
    return (rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,)), sync.github.holds(), registered(), sorted(path.name for path in tmp_path.glob("*.toml")))


def epic(sync: gs.Sync, repo: str = REPO, children: int = SUB_ISSUES, private: bool = True, text: str = BRIEF) -> str:
    """Makes the repository on GitHub with the issue 128 of the design, The split view, and its sub-issues, each an
    issue of the repository; answers the address of the issue."""
    sync.github.repo(repo, private=private)
    with sync.github.changing() as hub:
        hub["repos"][repo]["next"] = 128
    parent = sync.github.issue(repo, TITLE, body=text)
    for at in range(1, children + 1):
        sync.github.sub_issue(parent, sync.github.issue(repo, f"Pane {at}"))
    return parent


def design(isolated, sync: gs.Sync, projects: dict[str, str] | None = None, issues: dict[str, str] | None = None) -> Path:
    """The world of the dialogues of the design: a state repository with three products, the issues of each and two
    open projects, and on GitHub the issue The split view of acme/work with its twelve sub-issues; answers the
    state repository."""
    products = {ENGINE: sf.product("Engine"), CLIENT: sf.product("Python client"), MANUAL: sf.product("Docs")}
    files = gs.state_files(CLIENT_ISSUES | OTHER_ISSUES if issues is None else issues, products)
    sf.seed(isolated, files | {f"projects/{name}.md": text for name, text in (PROJECTS if projects is None else projects).items()})
    epic(sync)
    return sf.state_path(isolated)


def summary(*lines: str, run: str, under: str = UNDER) -> str:
    """A summary as the plain form prints it: its heading, its lines, what the first sync run would do, and the
    lines below it."""
    return "  What would be set up:\n" + "".join(lines) + run + under


def from_here(name: str, ran: bool, watch: bool = True) -> str:
    """The lines that setup ends with: the commands that come next."""
    run, watching = f"coduck gh sync run {name}", f"coduck gh sync watch {name}"
    width = max(len(run), len(watching)) if watch else len(run)
    first = [(watching, "keeps both sides equal while it runs"), (run, "one sync run, when you want one")] if ran else [(run, "the first sync run: shows its plan"), (watching, "after that, keeps both sides equal")]
    return "\n  From here:\n" + "".join(f"    {command.ljust(width)}   {words}\n" for command, words in first if watch or command == run)


EPIC_LINES = (
    f'  1  On GitHub     the issue {EPIC} "{TITLE}"\n',
    f'  2  In CoDuck     a new project "{TITLE}", about {CLIENT}\n',
    "  3  Which issues  all 12 sub-issues of #128\n",
    f"  4  New issues    created on both sides; one you put on the board goes to\n                   {REPO}, under #128, once it is in todo or further\n",
    KEPT_EQUAL + OF_THE_PROJECT,
    f"  6  Name          {NAME}\n",
    OTHER,
)
CREATED = f"  ok: created the project {MADE}, with the title and the text of\n  #128\n"
EPIC_CONFIG = f'format = 1\n\n[project.coduck]\nproject = "{MADE}"\n\n[project.github]\nparent = "{EPIC}"\n'


# The dialogues of the design, each as its whole text in the plain form, with the sync config it saves.


def test_an_epic_goes_into_a_new_project(sync, isolated, tmp_path):
    """Dialogue a of the design: the address of the page of an issue says what to sync and what it becomes, one list
    says where it lands, and the summary of seven lines ends with what the first sync run would create. After the
    yes the project is made, with the title and the text of the issue, and the sync config is saved, with no file
    in the folder setup runs in; the first sync run creates nothing on GitHub, so the return key runs it, and setup
    says in one line what it created and names the commands that come next."""
    store = design(isolated, sync)

    ran = piped(sync, tmp_path, [EPIC_PAGE, "2", "", ""])

    assert ran.err == ""
    same(
        ran.out,
        FIRST
        + f"> {EPIC_PAGE}\n"
        + f"  Reading {EPIC} as {LOGIN} ...\n"
        + f'  ok: {EPIC} "{TITLE}", open, 12 sub-issues\n'
        + WHERE
        + "> 2\n"
        + f'  ok: a new project "{TITLE}", about {CLIENT}\n'
        + summary(*EPIC_LINES, run=f"  The first sync run would create 12 issues in CoDuck and none on GitHub.\n  See them first:\n    {EPIC_PAGE}\n")
        + SET_UP
        + "> \n"
        + CREATED
        + f"  ok: saved the sync config {NAME}\n"
        + "  The first sync run creates 12 issues in CoDuck and none on GitHub.\n"
        + RUN_NOW
        + "> \n"
        + f"  Running the first sync run of {NAME} ...\n"
        + f"  ok: created 12 issues in CoDuck, on the board of {MADE}\n"
        + from_here(NAME, True),
    )
    assert (ran.status, kept(NAME), sorted(path.name for path in tmp_path.glob("*.toml"))) == (0, EPIC_CONFIG, [])
    made = sf.file_at(store, f"projects/{MADE}.md")
    assert made.startswith(sf.project(TITLE, product=CLIENT, twin=EPIC, issues=[f"{at + 6}-pane-{at}" for at in range(1, 13)]).partition("# ")[0]) and made.endswith(f"# {TITLE}\n\n{BRIEF}\n")
    assert writes(sync.github) == []


def test_the_same_with_two_answers_given_as_arguments(sync, isolated, tmp_path):
    """Dialogue a with the address and the product given as arguments: the first question and the list are not
    asked, the rest is the same text, and after a no to the first sync run the commands that come next start with
    the one that makes it."""
    design(isolated, sync)

    ran = piped(sync, tmp_path, ["", "n"], EPIC, "-p", CLIENT)

    assert ran.err == ""
    same(
        ran.out,
        f"  Reading {EPIC} as {LOGIN} ...\n"
        + f'  ok: {EPIC} "{TITLE}", open, 12 sub-issues\n'
        + f'  ok: a new project "{TITLE}", about {CLIENT}\n'
        + summary(*EPIC_LINES, run=f"  The first sync run would create 12 issues in CoDuck and none on GitHub.\n  See them first:\n    {EPIC_PAGE}\n")
        + SET_UP
        + "> \n"
        + CREATED
        + f"  ok: saved the sync config {NAME}\n"
        + "  The first sync run creates 12 issues in CoDuck and none on GitHub.\n"
        + RUN_NOW
        + "> n\n"
        + "  Not run: no issue is synced yet.\n"
        + from_here(NAME, False),
    )
    assert (ran.status, kept(NAME)) == (0, EPIC_CONFIG)


THE_VIEW = "4-the-split-view"
VIEW_ISSUES = CLIENT_ISSUES | OTHER_ISSUES | {"7-split-panes": sf.issue("Split panes", product=CLIENT, state="todo"), "8-drag-the-bar": sf.issue("Drag the bar", product=CLIENT, state="proposed")}
VIEW_PROJECTS = {THE_VIEW: sf.project(TITLE, product=CLIENT, text="Another text.", issues=["1-fold-accents", "2-sort-by-date", "3-crash-on-paste", "7-split-panes", "8-drag-the-bar"]), SITE: PROJECTS[SITE]}


def test_an_epic_goes_into_a_project_that_exists(sync, isolated, tmp_path):
    """Dialogue b of the design: the row of a project that has the title of the issue says so. Line 3 counts both
    sides: of the five issues on the board the three in todo or further, with the two that stay behind. The first
    sync run would create issues on GitHub, so its question has the capital N, and the return key runs nothing;
    the text of the project and that of the issue differ, which the run would leave to settle."""
    store = design(isolated, sync, VIEW_PROJECTS, VIEW_ISSUES)
    before = sf.main(store)

    ran = piped(sync, tmp_path, [EPIC, "4", "", ""])

    assert ran.err == ""
    same(
        ran.out,
        FIRST
        + f"> {EPIC}\n"
        + f"  Reading {EPIC} as {LOGIN} ...\n"
        + f'  ok: {EPIC} "{TITLE}", open, 12 sub-issues\n'
        + "Where does it go in CoDuck?  (a number)\n"
        + f"    1  a new project, about {ENGINE}\n"
        + f"    2  a new project, about {CLIENT}\n"
        + f"    3  a new project, about {MANUAL}\n"
        + f"    4  the project {THE_VIEW}    5 issues on its board, same title\n"
        + f"    5  the project {SITE}         1 issue on its board\n"
        + "    6  a new project, about a new product\n"
        + "> 4\n"
        + f"  ok: the project {THE_VIEW}, about {CLIENT}\n"
        + summary(
            EPIC_LINES[0],
            f"  2  In CoDuck     the project {THE_VIEW}, 5 issues on its board\n",
            "  3  Which issues  all 12 sub-issues of #128; of the 5 on the board the 3\n                   in todo or further (2 in inbox or proposed stay behind)\n",
            *EPIC_LINES[3:],
            run="  The first sync run would create 12 issues in CoDuck and 3 on GitHub.\n"
            "  The text of the project and that of #128 differ: the run overwrites neither\n  and leaves them for you to settle.\n"
            f"  See them first:\n    {EPIC_PAGE}\n    {listed('project', THE_VIEW)}\n",
        )
        + SET_UP
        + "> \n"
        + f"  ok: saved the sync config {NAME}\n"
        + "  The first sync run creates 12 issues in CoDuck and 3 on GitHub.\n"
        + "Run it now? [y/N]\n"
        + "> \n"
        + "  Not run: no issue is synced yet.\n"
        + from_here(NAME, False),
    )
    assert (ran.status, kept(NAME), sf.main(store), writes(sync.github)) == (0, EPIC_CONFIG.replace(MADE, THE_VIEW), before, [])


PUBLIC = "acme/client"
# The line that ends the header of a file of the state repository.
RULE = "-" * 3
CONFIRMED = f'format = 1\n\n[product.coduck]\nproduct = "{CLIENT}"\n\n[product.github]\nrepo = "{PUBLIC}"\n\n[product.github.filters]\nlabels = {{ any = ["confirmed"] }}\n\n[sync]\nselect = "github"\n'
PRODUCTS = (
    "Where do its issues go in CoDuck?  (a number)\n"
    f"    1  the product {ENGINE}           1 issue\n"
    f"    2  the product {CLIENT}    4 issues\n"
    f"    3  the product {MANUAL}             1 issue\n"
    "    4  a new product\n"
    "    5  a folder of Markdown files, outside CoDuck\n"
)


def public_repository(sync: gs.Sync) -> None:
    """The public repository of the software on GitHub, with five issues: two that are the first two issues of the
    product as they are in CoDuck, and three that carry the label confirmed."""
    sync.github.repo(PUBLIC, private=False)
    sync.github.issue(PUBLIC, "Fold accents", labels=("search",), status="Todo")
    sync.github.issue(PUBLIC, "Sort by date", labels=("search",), status="In progress")
    for at in range(1, 4):
        sync.github.issue(PUBLIC, f"Report {at}", labels=("confirmed",))


def test_a_repository_with_a_label_goes_into_a_product(sync, isolated, tmp_path):
    """Dialogue c of the design: the address is the page of a label, the repository is public, which a warning says
    when it is read and above the last question, whose capital is then N. A public repository starts as picked on
    GitHub alone, select = "github": line 3 says that no issue of the product goes out, line 4 that issues are
    created only in CoDuck, with the reason, and the first sync run would create none on GitHub, so the return key
    runs it. The label of the address is written as the filter on GitHub, and as nothing is created there, no new
    issue gets it. After the run the issues of the product that are nowhere on GitHub have no twin, and nothing was
    written to GitHub."""
    store = design(isolated, sync)
    public_repository(sync)

    ran = piped(sync, tmp_path, [f"https://github.com/{PUBLIC}/labels/confirmed", "2", "y", ""])

    assert ran.err == ""
    same(
        ran.out,
        FIRST
        + f"> https://github.com/{PUBLIC}/labels/confirmed\n"
        + f"  Reading {PUBLIC} as {LOGIN} ...\n"
        + f"  ok: {PUBLIC}, public: 3 of its 5 issues carry the label confirmed\n"
        + f"  warning: {PUBLIC} is public: anyone can read what a sync writes there.\n"
        + PRODUCTS
        + "> 2\n"
        + f"  ok: the product {CLIENT}\n"
        + f"  Reading the issues of {PUBLIC} ...\n"
        + summary(
            f"  1  On GitHub     the repository {PUBLIC}, public, 5 issues\n",
            f"  2  In CoDuck     the product {CLIENT}, 4 issues\n",
            f"  3  Which issues  of {PUBLIC} the 3 with the label confirmed, closed\n                   ones too; of {CLIENT} none: an issue that is\n                   nowhere on GitHub stays in CoDuck\n",
            f"  4  New issues    only in CoDuck, since {PUBLIC} is public: issues\n                   come in from GitHub and none is created there; those on\n                   both sides stay equal both ways\n",
            KEPT_EQUAL + NO_RELATIONS,
            "  6  Name          client-confirmed\n",
            OTHER,
            run=f"  The first sync run would create 3 issues in CoDuck and none on GitHub.\n  See them first:\n    https://github.com/{PUBLIC}/issues?q=is%3Aissue+label%3A%22confirmed%22\n",
        )
        + "  warning: Public: what you change in such an issue, a comment too, anyone can\n  read.\n"
        + "Set it up? [y/N]\n"
        + "> y\n"
        + "  ok: saved the sync config client-confirmed\n"
        + "  The first sync run creates 3 issues in CoDuck and none on GitHub.\n"
        + RUN_NOW
        + "> \n"
        + "  Running the first sync run of client-confirmed ...\n"
        + f"  ok: created 3 issues in CoDuck, in {CLIENT}\n"
        + from_here("client-confirmed", True),
    )
    assert (ran.status, kept("client-confirmed"), writes(sync.github)) == (0, CONFIRMED, [])
    assert [name for name in sf.files_at(store) if name.startswith("issues/") and "twin: " in sf.file_at(store, name)] == [f"issues/{at}-report-{at - 6}.md" for at in (7, 8, 9)]


# The second sync config of the product of dialogue d: the label of its address is the filter on GitHub and what each
# new issue on GitHub gets, which line 5 says is carried to the other side by no sync config of the state repository.
NOT_PYTHON = "                   comments; not the label Python, which each new issue on\n                   GitHub gets: no sync of this CoDuck carries it to the\n                   other side; no relations between issues\n"
WORK_PYTHON = f'format = 1\n\n[product.coduck]\nproduct = "{CLIENT}"\n\n[product.github]\nrepo = "{REPO}"\ncreate_with = {{ labels = ["Python"] }}\n\n[product.github.filters]\nlabels = {{ any = ["Python"] }}\n'


def test_a_second_sync_config_of_a_product_names_the_first(sync, isolated, tmp_path):
    """Dialogue d of the design: the address is given with the command, with a label after it. The row of the
    product that is synced already says with what, the line of the pick names that sync config, and line 2 names
    the other sync; that one picks issues on GitHub alone, so the two do not both create issues on GitHub, and no
    warning says so. The label of the address is what each new issue on GitHub gets, create_with, which line 4
    says; line 5 says what follows from it, that no sync of this CoDuck carries that label to the other side.
    Line 3 counts the local issues that are nowhere on GitHub yet, which are fewer than those in todo or
    further once some came in through the first sync config, and the second part of the summary says that the
    first sync run also brings the comments of those two. After a yes to the first sync run, which creates issues
    on both sides, one line says what it created, and the issue that it created on GitHub carries the label; the
    issues that came in by the label hold it in CoDuck no more than the local issue that went out does."""
    twins = {name: text.replace(f"{RULE}\n# ", f"twin: {PUBLIC}#{at}\n{RULE}\n# ") for at, (name, text) in enumerate(list(CLIENT_ISSUES.items())[:2], start=1)}
    store = design(isolated, sync, issues=CLIENT_ISSUES | OTHER_ISSUES | twins | {"7-split-panes": sf.issue("Split panes", product=CLIENT, state="todo")})
    public_repository(sync)
    for at in range(1, 4):
        sync.github.issue(REPO, f"Port {at}", labels=("Python",))
    gs.kept("client-confirmed", CONFIRMED, "default")

    ran = piped(sync, tmp_path, ["2", "", "y"], REPO, "label:Python")

    assert ran.err == ""
    same(
        ran.out,
        f"  Reading {REPO} as {LOGIN} ...\n"
        + f"  ok: {REPO}, private: 3 of its 16 issues carry the label Python\n"
        + "Where do its issues go in CoDuck?  (a number)\n"
        + f"    1  the product {ENGINE}           1 issue\n"
        + f"    2  the product {CLIENT}    5 issues, synced with {PUBLIC}\n"
        + f"    3  the product {MANUAL}             1 issue\n"
        + "    4  a new product\n"
        + "    5  a folder of Markdown files, outside CoDuck\n"
        + "> 2\n"
        + f"  ok: the product {CLIENT}, which client-confirmed syncs with\n  {PUBLIC}\n"
        + f"  Reading the issues of {REPO} ...\n"
        + summary(
            f"  1  On GitHub     the repository {REPO}, private, 16 issues\n",
            f"  2  In CoDuck     the product {CLIENT}, 5 issues; also synced with\n                   {PUBLIC}, by client-confirmed\n",
            f"  3  Which issues  of {REPO} the 3 with the label Python, closed ones\n                   too; of {CLIENT} the 1 in todo or further that\n                   is nowhere on GitHub yet\n",
            f"  4  New issues    created on both sides: in CoDuck in {CLIENT}; on\n                   GitHub in {REPO}, each with the label Python\n",
            KEPT_EQUAL + NOT_PYTHON,
            "  6  Name          work-python\n",
            OTHER,
            run="  The first sync run would create 3 issues in CoDuck and 1 on GitHub.\n"
            + ALSO_COMMENTS
            + f"  See them first:\n    https://github.com/{REPO}/issues?q=is%3Aissue+label%3A%22Python%22\n    {listed('product', CLIENT)}\n",
        )
        + SET_UP
        + "> \n"
        + "  ok: saved the sync config work-python\n"
        + "  The first sync run creates 3 issues in CoDuck and 1 on GitHub.\n"
        + "Run it now? [y/N]\n"
        + "> y\n"
        + "  Running the first sync run of work-python ...\n"
        + f"  ok: created 3 issues in CoDuck, in {CLIENT}, and 1 on GitHub, in\n  {REPO}, each with the label Python\n"
        + from_here("work-python", True),
    )
    assert (ran.status, kept("work-python")) == (0, WORK_PYTHON)
    assert [sorted(issue["labels"]) for issue in sync.github.holds()["issues"].values() if issue["title"] == "Split panes"] == [["Python"]]
    came_in = {name: sf.file_at(store, name) for name in sf.files_at(store) if name.startswith("issues/") and "-port-" in name}
    assert (len(came_in), [name for name, text in came_in.items() if "Python" in text], "Python" in sf.file_at(store, "issues/7-split-panes.md")) == (3, [], False)


TEAM = "acme/python-client-work"
TEAM_CONFIG = f'format = 1\n\n[product.coduck]\nproduct = "{CLIENT}"\n\n[product.github]\nrepo = "{TEAM}"\n'
TEAM_LINES = (
    f"  1  On GitHub     the repository {TEAM}, private, no\n                   issues yet\n",
    f"  2  In CoDuck     the product {CLIENT}, 4 issues\n",
    f"  3  Which issues  of {CLIENT} the 2 in todo or further (2 in inbox\n                   or proposed stay behind); of GitHub every issue\n",
    f"  4  New issues    created on both sides: in CoDuck in {CLIENT}, on\n                   GitHub in {TEAM}\n",
    KEPT_EQUAL + NO_RELATIONS,
    "  6  Name          python-client-work\n",
    OTHER,
)
TEAM_RUN = f"  The first sync run would create 2 issues on GitHub and none in CoDuck.\n  See them first:\n    {listed('product', CLIENT)}\n"
FROM_THE_PRODUCT = (
    FIRST
    + "> \n"
    + ON_THIS_MACHINE
    + "> 2\n"
    + f"  ok: the product {CLIENT}, 4 issues\n"
    + "Where on GitHub do its issues go? Paste the address of a repository.\n"
    + f"> {TEAM}\n"
    + f"  Reading {TEAM} as {LOGIN} ...\n"
    + f"  ok: {TEAM}, private, no issues yet\n"
    + f"  Reading the issues of {TEAM} ...\n"
    + summary(*TEAM_LINES, run=TEAM_RUN)
    + SET_UP
)


# Rule 929: where a project of CoDuck goes on GitHub, a list that takes an address and has a row for a new issue.
GOES_TO = "Where on GitHub does it go?  (a number, or an address)\n    1  to an issue that is there (its epic) or a GitHub Project: paste it\n    2  to a new issue, which the sync creates from the project\n"
ISSUE_ABOVE = "Under which issue is the new one created? Paste its address; Enter for none.\n"
# The issue of the team's repository under which the sync creates the issue of a project, the next one of the
# repository of the design after the issue 128 and its twelve sub-issues, and the issue that the sync creates.
ABOVE, NEW_EPIC = f"{REPO}#141", f"{REPO}#144"
OF_ITS_ISSUE = "                   comments; of the project and its issue the title, the\n                   text and open or closed; no relations between issues\n"
REWRITE_PAGE = listed("project", REWRITE)


def above(sync: gs.Sync, repo: str = REPO, children: int = 2) -> str:
    """Makes the issue Python client in the repository, with its sub-issues; answers its address."""
    parent = sync.github.issue(repo, "Python client")
    for at in range(1, children + 1):
        sync.github.sub_issue(parent, sync.github.issue(repo, f"Client {at}"))
    return parent


def test_a_project_that_exists_goes_to_a_new_issue_on_github_under_a_named_issue(sync, isolated, tmp_path):
    """Dialogue e of the design: the return key at the first question starts from this machine, whose list holds
    the products, the open projects and a folder of files. For a project whose twin field is empty, where on
    GitHub it goes is a list that takes an address and has a row for a new issue, which the sync creates from the
    project. The issue under which it is created is asked for and read as any issue. Line 1 says what the first
    sync run creates and where, line 3 counts the board alone, line 4 says that an issue of the board goes under
    the new issue, and the first sync run would create the issue of the project and two sub-issues of it. The
    sync config that is saved names the issue above, create_parent_under, and no issue of its own. The first sync
    run creates issues on GitHub, so its capital is N; after a yes one line names the issue that it created."""
    store = design(isolated, sync)
    assert above(sync) == ABOVE

    ran = piped(sync, tmp_path, ["", "4", "2", f"https://github.com/{REPO}/issues/141", "", "y"])

    assert ran.err == ""
    same(
        ran.out,
        FIRST
        + "> \n"
        + ON_THIS_MACHINE
        + "> 4\n"
        + f"  ok: the project {REWRITE}, about {CLIENT}\n"
        + GOES_TO
        + "> 2\n"
        + ISSUE_ABOVE
        + f"> https://github.com/{REPO}/issues/141\n"
        + f"  Reading {ABOVE} as {LOGIN} ...\n"
        + f'  ok: {ABOVE} "Python client", open, 2 sub-issues\n'
        + summary(
            f'  1  On GitHub     a new issue "Parser rewrite", which the first sync run\n                   creates in {REPO} under #141, with the brief as text\n',
            f"  2  In CoDuck     the project {REWRITE}, 3 issues on its board\n",
            "  3  Which issues  of the 3 on the board the 2 in todo or further (1 in\n                   proposed stays behind)\n",
            f"  4  New issues    created on both sides; one you put on the board goes to\n                   {REPO}, under the new issue, once it is in todo or\n                   further\n",
            KEPT_EQUAL + OF_ITS_ISSUE,
            "  6  Name          parser-rewrite\n",
            OTHER,
            run='  The first sync run would create 3 issues on GitHub, "Parser rewrite" under\n  #141 and 2 sub-issues of it, and none in CoDuck.\n'
            f"  See them first:\n    {REWRITE_PAGE}\n",
        )
        + SET_UP
        + "> \n"
        + "  ok: saved the sync config parser-rewrite\n"
        + "  The first sync run creates 3 issues on GitHub and none in CoDuck.\n"
        + "Run it now? [y/N]\n"
        + "> y\n"
        + "  Running the first sync run of parser-rewrite ...\n"
        + f'  ok: created {NEW_EPIC} "Parser rewrite" under #141, and 2 sub-issues of\n  it\n'
        + from_here("parser-rewrite", True),
    )
    assert (ran.status, kept("parser-rewrite")) == (0, f'format = 1\n\n[project.coduck]\nproject = "{REWRITE}"\n\n[project.github]\ncreate_parent_under = "{ABOVE}"\n')
    assert (sync.github.sub_issues(ABOVE)[2:], sync.github.sub_issues(NEW_EPIC), f"twin: {NEW_EPIC}\n" in sf.file_at(store, f"projects/{REWRITE}.md")) == ([NEW_EPIC], [f"{REPO}#145", f"{REPO}#146"], True)


def test_the_issues_of_a_product_go_to_a_repository(sync, isolated, tmp_path):
    """Dialogue f of the design: from this machine a product goes to a repository, which is asked for as an
    address. The sync config that is saved is the smallest one, and the first sync run creates issues on GitHub
    alone, so its question has the capital N."""
    design(isolated, sync)
    sync.github.repo(TEAM)

    ran = piped(sync, tmp_path, ["", "2", TEAM, "", ""])

    assert ran.err == ""
    same(
        ran.out,
        FROM_THE_PRODUCT
        + "> \n"
        + "  ok: saved the sync config python-client-work\n"
        + "  The first sync run creates 2 issues on GitHub and none in CoDuck.\n"
        + "Run it now? [y/N]\n"
        + "> \n"
        + "  Not run: no issue is synced yet.\n"
        + from_here("python-client-work", False),
    )
    assert (ran.status, kept("python-client-work"), writes(sync.github)) == (0, TEAM_CONFIG, [])


def test_two_numbers_change_two_lines_of_the_summary(sync, isolated, tmp_path):
    """Dialogue g of the design: at the summary of f the user types two numbers and no yes. Line 3 opens on which
    side issues are picked for the sync, which the return key leaves on both sides, and then the rules
    for which issues, each written as one of the three filters by the side it is asked for; line 5 opens the
    values that are kept equal, those that are left out, the relations between issues and the other names of a
    value. The summary comes again with a star at each changed line, and the word file prints the sync config,
    which the yes then saves."""
    design(isolated, sync)
    sync.github.repo(TEAM)
    with sync.github.changing() as hub:
        hub["repos"][TEAM]["labels"] = ["bug", "documentation"]
    config = TEAM_CONFIG + '\n[sync]\nexcluded_fields = ["milestone"]\nrelations = ["children"]\n\n[sync.filters]\nlabels = { any = ["search"] }\n'

    ran = piped(sync, tmp_path, ["", "2", TEAM, "3 5", "", "3", "search", "", "", "", "milestone", "children", "", "file", "", "n"])

    assert ran.err == ""
    same(
        ran.out,
        FROM_THE_PRODUCT
        + "> 3 5\n"
        + "3 Where are issues picked for the sync?  (a number, or Enter for 1)\n"
        + "    1  on both sides\n"
        + f"    2  on GitHub alone: its issues come in, and none of {CLIENT} goes out\n"
        + f"    3  in CoDuck alone: its issues go out, and none of {TEAM}\n       comes in\n"
        + "> \n"
        + "Which issues? Now: every issue.  (a number, or Enter for 1)\n"
        + "    1  leave it so\n    2  only the open ones on GitHub\n    3  only those with a label\n    4  only those in a milestone\n    5  only those assigned to someone\n"
        + "    6  only those in a state\n    7  only those opened by someone on GitHub\n    8  only those in a project or a GitHub Project\n    9  only those changed since a date\n"
        + "> 3\n"
        + f"  Reading the labels of {TEAM} ...\n"
        + "Which label? With commas for several: an issue passes with any one of them, or\n  with every one where you start with all:\n"
        + "    in CoDuck  search (2), bug (1)\n"
        + "    on GitHub  bug, documentation\n"
        + "> search\n"
        + "Where must an issue carry it?  (a number, or Enter for 1)\n"
        + "    1  on both sides\n"
        + f"    2  on GitHub: of {TEAM} only those come in\n"
        + f"    3  in CoDuck: of {CLIENT} only those go out\n"
        + "> \n"
        + "  ok: on both sides: 2 of the 4 issues in CoDuck carry search, none on GitHub\n"
        + "Another rule for which issues? [y/N]\n"
        + "> \n"
        + "5 Which values are kept equal? Enter keeps all seven: title, text, state,\n  labels, assignees, milestone, comments.\n"
        + "> \n"
        + "Leave any of them out? With commas for several; Enter for none.\n"
        + "> milestone\n"
        + "Keep relations between issues equal as well? One, or both with a comma; Enter\n  for none.\n"
        + "    children    the children of an issue, as its sub-issues on GitHub\n"
        + "    blocked-by  the issues that block an issue\n"
        + "> children\n"
        + "Has a label, assignee, milestone or state another name on GitHub? [y/N]\n"
        + "> \n"
        + f"  Reading the issues of {TEAM} ...\n"
        + summary(
            *TEAM_LINES[:2],
            "  3* Which issues  on both sides those with the label search: 2 in CoDuck,\n                   2 of them in todo or further; none on GitHub yet\n",
            TEAM_LINES[3],
            "  5* Kept equal    title, text, state, labels, assignees, comments, and\n                   the children of an issue; not milestone\n",
            *TEAM_LINES[5:],
            run=f"  The first sync run would create 2 issues on GitHub and none in CoDuck.\n  See them first:\n    {listed('product', CLIENT, '+label%3Asearch')}\n",
            under=CHANGED,
        )
        + SET_UP
        + "> file\n\n"
        + "".join(f"  {line}\n" if line else "\n" for line in config.splitlines())
        + "\n"
        + SET_UP
        + "> \n"
        + "  ok: saved the sync config python-client-work\n"
        + "  The first sync run creates 2 issues on GitHub and none in CoDuck.\n"
        + "Run it now? [y/N]\n"
        + "> n\n"
        + "  Not run: no issue is synced yet.\n"
        + from_here("python-client-work", False),
    )
    assert (ran.status, kept("python-client-work"), config_in(ran.out)) == (0, config, config)


def test_a_first_user_without_a_product_gets_one_after_the_yes(sync, isolated, tmp_path):
    """Dialogue h of the design, the first obstacle: CoDuck holds no product. A warning says what a product is, its
    title is the one thing asked, with no default for an issue, and after the yes the product is made, as coduck
    product new makes one, before the project that is about it."""
    sf.seed(isolated, {})
    store = sf.state_path(isolated)
    epic(sync)

    ran = piped(sync, tmp_path, [EPIC, "", "Python client", "", "n"])

    assert ran.err == ""
    same(
        ran.out,
        FIRST
        + f"> {EPIC}\n"
        + f"  Reading {EPIC} as {LOGIN} ...\n"
        + f'  ok: {EPIC} "{TITLE}", open, 12 sub-issues\n'
        + "  warning: CoDuck holds no product yet. A product is one piece of software,\n  whose issues and projects CoDuck keeps together. Setup makes it after your\n  yes.\n"
        + "What is that software called?\n"
        + "> \n"
        + "  not taken: Type what the software is called.\n"
        + "> Python client\n"
        + f'  ok: a new project "{TITLE}", about a new product "Python client"\n'
        + summary(
            EPIC_LINES[0],
            f'  2  In CoDuck     a new project "{TITLE}", about a new product\n                   "Python client"\n',
            *EPIC_LINES[2:],
            run=f"  The first sync run would create 12 issues in CoDuck and none on GitHub.\n  See them first:\n    {EPIC_PAGE}\n",
        )
        + SET_UP
        + "> \n"
        + "  ok: created the product 1-python-client\n"
        + "  ok: created the project 1-the-split-view, with the title and the text of\n  #128\n"
        + f"  ok: saved the sync config {NAME}\n"
        + "  The first sync run creates 12 issues in CoDuck and none on GitHub.\n"
        + RUN_NOW
        + "> n\n"
        + "  Not run: no issue is synced yet.\n"
        + from_here(NAME, False),
    )
    assert (ran.status, kept(NAME)) == (0, EPIC_CONFIG.replace(MADE, "1-the-split-view"))
    assert sf.file_at(store, "products/1-python-client.md") == sf.product("Python client")
    assert sf.file_at(store, "projects/1-the-split-view.md") == sf.project(TITLE, product="1-python-client", text=BRIEF)
    assert sf.subjects(store)[:3] == ["set text of project 1-the-split-view", "create project 1-the-split-view", "create product 1-python-client"]


def test_an_address_that_is_no_issue_and_no_repository_gets_one_line_and_the_prompt_again(sync, isolated, tmp_path):
    """Dialogue h of the design, the second obstacle: a pull request, an owner and a repository that GitHub does
    not know are not taken. Each gets one line that says what it is and what to do, and the prompt again, without
    the question; after a read that GitHub refused, the return key reads the same address again. The page of an
    issue with what a browser added to it is taken."""
    design(isolated, sync)
    request = sync.github.pull_request(REPO, "Fold accents")

    ran = piped(sync, tmp_path, [f"https://github.com/{REPO}/pull/{request.rpartition('#')[2]}", "https://github.com/acme", "acme/wrok", "", f"{EPIC_PAGE}#issuecomment-99"])

    assert (ran.status, ran.err) == (1, STOPPED)
    same(
        ran.out,
        FIRST
        + f"> https://github.com/{REPO}/pull/141\n"
        + f"  Reading {request} as {LOGIN} ...\n"
        + f'  not taken: That is a pull request, {request} "Fold accents". Paste an\n  issue, a repository or a GitHub Project.\n'
        + "> https://github.com/acme\n"
        + "  not taken: That is acme, a user or an organization. Paste one of its\n  repositories, as acme/NAME.\n"
        + "> acme/wrok\n"
        + f"  Reading acme/wrok as {LOGIN} ...\n"
        + f"  not taken: {LOGIN} cannot read acme/wrok: GitHub knows no such repository.\n  Check the name, or the login of gh with gh auth status; Enter reads it\n  again.\n"
        + "> \n"
        + f"  Reading acme/wrok as {LOGIN} ...\n"
        + f"  not taken: {LOGIN} cannot read acme/wrok: GitHub knows no such repository.\n  Check the name, or the login of gh with gh auth status; Enter reads it\n  again.\n"
        + f"> {EPIC_PAGE}#issuecomment-99\n"
        + f"  Reading {EPIC} as {LOGIN} ...\n"
        + f'  ok: {EPIC} "{TITLE}", open, 12 sub-issues\n'
        + WHERE
        + "> \n",
    )
    assert [one.op for one in sync.github.requests() if one.op == "repository"] == ["repository"] * 3


def test_a_project_that_is_paired_with_something_else_is_refused_when_it_is_picked(sync, started, isolated):
    """Dialogue h of the design, the third obstacle: the row of a project whose twin field names another thing than
    the issue that was pasted says what it is paired with, before it is picked. Picked, it is not taken, in a line
    that names the sync config that pairs it and the two commands that free it, and the list stays: once the user
    freed the project in another terminal, the same row is taken."""
    paired = sf.project("Parser rewrite", product=CLIENT, twin="acme/notes#9", issues=["1-fold-accents"])
    store = design(isolated, sync, {REWRITE: paired})
    gs.kept("notes", EPIC_CONFIG.replace(MADE, REWRITE).replace(EPIC, "acme/notes#9"), "default")
    setup = started()

    said = setup.answers(("What do you want to sync?", EPIC), ("Where does it go in CoDuck?", "4"))
    block = setup.asked() or ""
    freed = sync.run(store.parent, "project", "unset", REWRITE, "twin")
    setup.type("4")
    after = setup.asked() or ""
    setup.stopped(True)

    assert rows(said[1])[3] == f"the project {REWRITE} paired with acme/notes#9"
    assert block == (
        f"  not taken: {REWRITE} is paired with acme/notes#9 by the sync config\n"
        f"  notes. To free it, in another terminal: coduck gh sync retire notes, then\n  coduck project unset {REWRITE} twin. Then pick it again here.\n"
    )
    assert (freed.status, after.startswith(f"  ok: the project {REWRITE}, about {CLIENT}\n"), question(after)) == (0, True, SET_UP.strip())


# The world of most other tests: one product with four issues, two of them in todo or further, and one repository.

WORK_CONFIG = gs.coduck_config()
FROM_THIS_MACHINE = (("What do you want to sync?", ""), ("What on this machine?", "1"), ("Where on GitHub do its issues go?", REPO))
FROM_GITHUB = (("What do you want to sync?", REPO), ("Where do its issues go in CoDuck?", ""))
LAST = ("Set it up? [Y/n]", "")
# Rule 929: the first question of line 3, on which side issues are picked for the sync, and the questions of line 4
# for what each new issue gets on a side, each answered with the return key, which keeps what holds.
PICKED = ("3 Where are issues picked for the sync?", "")
GITHUB_GETS = ("What does each new issue on GitHub get?", "")
CODUCK_GETS = ("What does each new issue in CoDuck get?", "")
WORK_LINES = (
    f"  1  On GitHub     the repository {REPO}, private, no issues yet\n",
    f"  2  In CoDuck     the product {PRODUCT}, 4 issues\n",
    f"  3  Which issues  of {PRODUCT} the 2 in todo or further (2 in inbox or\n                   proposed stay behind); of GitHub every issue\n",
    f"  4  New issues    created on both sides: in CoDuck in {PRODUCT}, on GitHub\n                   in {REPO}\n",
    KEPT_EQUAL + NO_RELATIONS,
    "  6  Name          work\n",
    OTHER,
)
WORK_RUN = f"  The first sync run would create 2 issues on GitHub and none in CoDuck.\n  See them first:\n    {listed('product', PRODUCT)}\n"
# The project that the next project of the state repository of boards becomes, whose projects have the ids 12 and 14.
B_REWRITE, B_SITE, B_MADE = "12-parser-rewrite", "14-docs-site", "15-parser-rewrite"
REWRITE_CONFIG = f'format = 1\n\n[project.coduck]\nproject = "{B_REWRITE}"\n\n[project.github]\nproject = "{BOARD}"\ncreate_in = "{REPO}"\n'


def boards(isolated, sync: gs.Sync) -> Path:
    """A state repository with two open projects, and on GitHub a GitHub Project with three issues of one repository
    and one of another, a pull request and a draft; answers the state repository."""
    files = gs.state_files() | {
        f"projects/{B_REWRITE}.md": sf.project("Parser rewrite", product=PRODUCT, issues=["1-fold-accents", "2-sort-by-date", "3-crash-on-paste"]),
        f"projects/{B_SITE}.md": sf.project("Docs site", product=PRODUCT, issues=["4-dark-mode"]),
    }
    sf.seed(isolated, files)
    sync.github.repo(REPO)
    sync.github.repo(DOCS)
    sync.github.project(BOARD, "Parser rewrite")
    for repo, title in ((REPO, "Search is slow"), (REPO, "Export to PDF"), (REPO, "Tabs in code"), (DOCS, "Say how to install")):
        sync.github.item(BOARD, sync.github.issue(repo, title))
    sync.github.item(BOARD, sync.github.pull_request(REPO))
    sync.github.draft(BOARD)
    return sf.state_path(isolated)


def at_the_summary(setup: Setup, script: Sequence[tuple[str, str]] = FROM_THIS_MACHINE) -> str:
    """Answers the questions of the script, and gives what setup printed up to its last question, which it reads
    and does not answer; a setup that ended before that question fails the test, with what it printed."""
    setup.answers(*script)
    block = setup.asked()
    if block is not None and question(block).startswith("Set it up?"):
        return block
    ran = setup.closed() if block is None else setup.fail("the last question did not come")
    raise AssertionError(f"setup ended before its last question with {ran}")


# Rule 805: setup reads an input that is no terminal, takes arguments, and its help is short.


def test_an_input_that_ends_before_the_yes_ends_setup_with_1_and_nothing_written(sync, isolated, tmp_path):
    """Input that is no terminal is read line by line, as the dialogues above are. Where it ends before the yes, at
    the first question with no input at all or at the last one, setup ends with 1 and one line that says that
    nothing was written; with no input it asked GitHub nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    before = everything(isolated, sync, tmp_path)

    nothing = sync.run(tmp_path, "gh", "sync", "setup")
    asked = sync.github.requests()
    piped_to = piped(sync, tmp_path, ["", "1", REPO])

    assert sf.outcome(nothing) == (1, FIRST + "> \n", STOPPED)
    assert asked == []
    assert (piped_to.status, piped_to.err, piped_to.out.endswith(SET_UP + "> \n")) == (1, STOPPED, True)
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []


def test_setup_is_refused_without_gh_before_anything_else(sync, isolated, tmp_path):
    """On a PATH of git alone setup is refused in the words that name gh, before the screen names, which are equal
    here, and before its input is looked at."""
    alone = {"PATH": str(gh.only_git(tmp_path / "git-alone")), **git_config({CLIUSER: "Eva", WEBUSER: "eva"})}

    ran = sync.run(tmp_path, "gh", "sync", "setup", env=alone)

    assert sf.outcome(ran) == (1, "", "coduck: coduck gh sync setup runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login\n")


def test_the_help_of_setup_is_a_few_lines_with_one_example_and_its_arguments(sync, tmp_path):
    """The help of setup says in a few lines what it asks, gives one example, and names each argument."""
    helped = sync.run(tmp_path, "gh", "sync", "setup", "-h")

    said = " ".join(helped.out.split())
    assert (helped.status, helped.err) == (0, "")
    assert "usage: coduck gh sync setup [-h] [-p PRODUCT | -t TITLE | -i PROJECT | -f FOLDER] [-u ISSUE] [-a NAME] [-y] [ADDRESS] [label:NAME ...]" in said
    assert f"Example: coduck gh sync setup {EPIC} -p {CLIENT}." in said and "Nothing is written before your yes" in said
    assert len(helped.out.partition("positional arguments:")[0].partition("\n\n")[2].strip().splitlines()) <= 9


# Rule 932: an argument answers its question, and what is left is asked.


def test_an_address_a_product_and_the_yes_leave_no_question_at_all(sync, isolated, tmp_path):
    """With the address, the product and -y, setup asks nothing and reads no input: it prints what it read, the
    summary, what it made and saved, and the commands that come next, the first sync run first, since with -y no
    sync run is offered. No question follows the summary, so the two lines that say that nothing is written yet
    and how to change a line are left out. The yes holds for a public repository as well, which the warnings
    still name."""
    store = design(isolated, sync)
    public_repository(sync)

    ran = sync.run(tmp_path, "gh", "sync", "setup", EPIC, "-p", CLIENT, "-y")
    public = sync.run(tmp_path, "gh", "sync", "setup", PUBLIC, "label:confirmed", "-p", CLIENT, "-y")

    assert ran.err == ""
    same(
        ran.out,
        f"  Reading {EPIC} as {LOGIN} ...\n"
        + f'  ok: {EPIC} "{TITLE}", open, 12 sub-issues\n'
        + f'  ok: a new project "{TITLE}", about {CLIENT}\n'
        + summary(*EPIC_LINES, run=f"  The first sync run would create 12 issues in CoDuck and none on GitHub.\n  See them first:\n    {EPIC_PAGE}\n", under="")
        + CREATED
        + f"  ok: saved the sync config {NAME}\n"
        + from_here(NAME, False),
    )
    assert (ran.status, kept(NAME), f"projects/{MADE}.md" in sf.files_at(store)) == (0, EPIC_CONFIG, True)
    assert (public.status, public.err, kept("client-confirmed")) == (0, "", CONFIRMED)
    assert "  warning: Public: what you change in such an issue" in public.out and "Set it up?" not in public.out
    assert writes(sync.github) == []


@pytest.mark.parametrize(
    ("args", "answers", "asked", "saved"),
    [
        ((EPIC, "-i", REWRITE), [""], ["Set it up? [Y/n]"], EPIC_CONFIG.replace(MADE, REWRITE)),
        ((EPIC,), ["2", ""], ["Where does it go in CoDuck?  (a number)", "Set it up? [Y/n]"], EPIC_CONFIG),
        (("-p", CLIENT), ["", TEAM, ""], ["What do you want to sync? Paste its address on GitHub:", "Where on GitHub do its issues go? Paste the address of a repository.", "Set it up? [Y/n]"], TEAM_CONFIG),
        ((TEAM, "-t", "Team work"), [""], ["Set it up? [Y/n]"], TEAM_CONFIG.replace(CLIENT, "4-team-work")),
        ((EPIC, "-t", "Team work"), [""], ["Set it up? [Y/n]"], EPIC_CONFIG),
        ((TEAM, "-p", CLIENT, "-a", "team"), [""], ["Set it up? [Y/n]"], TEAM_CONFIG),
    ],
    ids=["a project that exists", "the address alone", "the product alone", "the title of a new product", "the title of a new product, for an issue", "the name"],
)
def test_an_argument_answers_its_question_and_what_is_left_is_asked(sync, isolated, tmp_path, args, answers, asked, saved):
    """Each argument answers the one question it is for, whenever that question comes: the address the first one,
    -p, -i and -t where it lands in CoDuck, or what on this machine where the first question was answered with the
    return key, and -a the name. Every other question is asked, and the sync config that is saved is the one the
    answers and the arguments give together. The title of a new product answers the list for an issue too, which
    then becomes a new project about that product."""
    store = design(isolated, sync)
    sync.github.repo(TEAM)

    ran = piped(sync, tmp_path, [*answers, "n"], *args)

    name = "team" if "-a" in args else NAME if EPIC in args and "-i" not in args else "parser-rewrite" if "-i" in args else "python-client-work"
    assert (ran.status, ran.err) == (0, "")
    assert [line for line in ran.out.splitlines() if line and not line.startswith((" ", ">"))] == [*asked, "Run it now? [Y/n]" if "-t" in args or ("-i" not in args and EPIC in args) else "Run it now? [y/N]"]
    assert kept(name) == saved
    assert ("products/4-team-work.md" in sf.files_at(store)) == ("-t" in args)
    if "-t" in args and EPIC in args:
        assert sf.file_at(store, f"projects/{MADE}.md") == sf.project(TITLE, product="4-team-work", text=BRIEF)


def board_files_config(folder: Path) -> str:
    """The sync config of the files of the folder with the GitHub Project of boards, a project sync, with the
    archive that setup gives it and the repository that holds most of its issues."""
    return f'format = 1\n\n[project.files]\nglob = "{folder}/*.md"\ncreate_in = "{folder}/{{number}}-{{slug}}.md"\narchive = "{folder}/archive"\n\n[project.github]\nproject = "{BOARD}"\ncreate_in = "{REPO}"\n'


@pytest.mark.parametrize("what", ["a repository", "a GitHub Project", "this machine"])
def test_a_folder_given_as_an_argument_answers_where_it_lands_and_which_folder(sync, isolated, tmp_path, what):
    """-f FOLDER answers where the issues of a repository and of a GitHub Project land, and what on this machine
    where the first question was answered with the return key: neither list is asked, nor which folder, and the
    sync config that is saved is the one of the files of that folder."""
    boards(isolated, sync)
    folder = folder_of_files(tmp_path)
    args, answers = {"a repository": ((REPO,), [""]), "a GitHub Project": ((BOARD,), [""]), "this machine": ((), ["", REPO, ""])}[what]

    ran = piped(sync, tmp_path, [*answers, "n"], *args, "-f", folder)

    asked = [FIRST.partition("\n")[0], "Where on GitHub do its issues go? Paste the address of a repository or of a"] if what == "this machine" else []
    assert (ran.status, ran.err) == (0, "")
    assert [line for line in ran.out.splitlines() if line and not line.startswith((" ", ">"))] == [*asked, "Set it up? [Y/n]", "Run it now? [y/N]"]
    assert f"ok: {folder}/*.md: 3 files, 2 of them issue files" in " ".join(ran.out.split())
    assert registered().keys() == {"parser-rewrite" if what == "a GitHub Project" else "work"}
    assert kept("parser-rewrite" if what == "a GitHub Project" else "work") == (board_files_config(folder) if what == "a GitHub Project" else gs.files_config(folder))


def test_an_argument_that_cannot_be_used_gets_one_line_and_its_question(sync, isolated, tmp_path):
    """An argument that setup cannot use is not taken, in one line, and the question it was for is asked: an
    address that names no repository GitHub knows, a product that is not there, a name that is taken, and a name of
    another form. Two arguments for where it lands are refused as a usage error, with nothing asked."""
    design(isolated, sync)
    sync.github.repo(TEAM)
    gs.kept("team", TEAM_CONFIG, "default")

    ran = piped(sync, tmp_path, [TEAM, "2", "n"], "acme/wrok", "-p", "9-nowhere", "-a", "team")
    formed = piped(sync, tmp_path, [], TEAM, "-p", CLIENT, "-a", "Team")
    both = sync.run(tmp_path, "gh", "sync", "setup", TEAM, "-p", CLIENT, "-i", REWRITE)

    assert (ran.status, ran.err) == (0, "")
    same(
        ran.out.partition("  Reading the issues")[0],
        f"  Reading acme/wrok as {LOGIN} ...\n"
        + f"  not taken: {LOGIN} cannot read acme/wrok: GitHub knows no such repository.\n  Check the name, or the login of gh with gh auth status; Enter reads it\n  again.\n"
        + FIRST
        + f"> {TEAM}\n"
        + f"  Reading {TEAM} as {LOGIN} ...\n"
        + f"  ok: {TEAM}, private, no issues yet\n"
        + "  not taken: there is no product 9-nowhere\n"
        + PRODUCTS.replace("4 issues", f"4 issues, synced with\n{' ' * 38}{TEAM}").replace("(a number)", "(a number, or Enter for 2)")
        + "> 2\n"
        + f"  ok: the product {CLIENT}, which team syncs with\n  {TEAM}\n"
        + f"  warning: team and this sync both create issues on GitHub: a new issue of\n  {CLIENT} goes to whichever of them runs first.\n"
        + "  not taken: There is a sync config team already, and a sync config never\n  changes.\n",
    )
    assert "  6  Name          python-client-work\n" in ran.out and ran.out.endswith(SET_UP + "> n\n" + NOTHING)
    assert "  not taken: Team is no name of a sync config: a to z, digits and single\n  hyphens, at most 40 characters.\n" in formed.out
    assert (both.status, both.out, "not allowed with argument" in both.err) == (2, "", True)


def test_an_argument_that_names_no_row_of_its_list_gets_one_line_and_the_list(sync, isolated, tmp_path):
    """An argument for where it lands that names nothing its list holds is not taken, in one line that says why,
    and the list is asked: a project for the issues of a repository, which go to a product; a folder of files
    for an issue, which becomes a project in CoDuck; and the title of a new product where the first question was
    answered with the return key, since a new product holds no issue to start from."""
    design(isolated, sync)
    sync.github.repo(TEAM)
    folder = folder_of_files(tmp_path)

    project = piped(sync, tmp_path, ["2", "n"], TEAM, "-i", REWRITE)
    files = piped(sync, tmp_path, ["2", "n"], EPIC, "-f", folder)
    title = piped(sync, tmp_path, ["", "2", TEAM, "n"], "-t", "Team work")

    assert [(ran.status, ran.err, ran.out.endswith(SET_UP + "> n\n" + NOTHING)) for ran in (project, files, title)] == [(0, "", True)] * 3
    assert f"  ok: {TEAM}, private, no issues yet\n  not taken: The project {REWRITE} is none of these.\n" + PRODUCTS + "> 2\n" in project.out
    assert f"sub-issues not taken: -f names a folder of Markdown files, and an issue becomes a project in CoDuck: {folder} is not used. Where does it go in CoDuck? (a number)" in " ".join(files.out.split())
    assert FIRST + "> \n  not taken: -t names a new product, which holds no issue to start from: Team\n  work is not used.\n" + ON_THIS_MACHINE + "> 2\n" in title.out
    assert registered() == {} and "products/4-team-work.md" not in sf.files_at(sf.state_path(isolated))


def test_an_argument_for_where_it_lands_is_not_taken_where_a_fact_settles_it(sync, isolated, tmp_path):
    """Where a project that names the issue already settles where it lands, the list is not asked, so an argument
    for it answers nothing: it is not taken, in one line that says what settled it, above the summary. The yes
    that was given with it still holds, and saves the sync config of that project."""
    paired = sf.project("Parser rewrite", product=CLIENT, twin=EPIC, issues=["1-fold-accents"])
    design(isolated, sync, {REWRITE: paired})

    ran = sync.run(tmp_path, "gh", "sync", "setup", EPIC, "-p", ENGINE, "-y")

    assert (ran.status, ran.err) == (0, "")
    assert " ".join(ran.out.partition("  What would be set up:")[0].split()) == (
        f'Reading {EPIC} as {LOGIN} ... ok: {EPIC} "{TITLE}", open, 12 sub-issues '
        f"ok: the project {REWRITE}, about {CLIENT}, which is paired with {EPIC} already "
        f"not taken: -p names a product, and the project {REWRITE} settles where {EPIC} goes: {ENGINE} is not used."
    )
    assert (line_of(ran.out, 2), kept("parser-rewrite")) == (f"the project {REWRITE}, 1 issue on its board", EPIC_CONFIG.replace(MADE, REWRITE))


def test_an_argument_for_where_it_lands_is_not_taken_where_its_list_does_not_come(sync, isolated, tmp_path):
    """Where no list of where it lands comes, an argument for it is not taken, in one line that says why, and
    setup goes on with the question that comes: a project for an issue on a machine without a product, where
    the title of the product is asked; a product from this machine where it holds none, and the title of a new
    product for a repository where CoDuck cannot be read, where the folder of the files is asked."""
    sf.seed(isolated, {})
    epic(sync)
    folder = folder_of_files(tmp_path)
    same_names = git_config({CLIUSER: "Eva", WEBUSER: "eva"})

    no_product = piped(sync, tmp_path, ["Python client", "n"], EPIC, "-i", REWRITE)
    from_this_machine = piped(sync, tmp_path, ["", str(folder), REPO, "n"], "-p", ENGINE)
    unreadable = piped(sync, tmp_path, [str(folder), "n"], REPO, "-t", "Team work", env=same_names)

    assert [(ran.status, ran.err, ran.out.endswith(SET_UP + "> n\n" + NOTHING)) for ran in (no_product, from_this_machine, unreadable)] == [(0, "", True)] * 3
    assert f"yes. not taken: -i names a project in CoDuck, and CoDuck holds no product yet: {REWRITE} is not used. What is that software called? > Python client" in " ".join(no_product.out.split())
    assert f"folder of Markdown files. not taken: -p names a product, and what is on this machine is a folder of Markdown files: {ENGINE} is not used. Which folder?" in " ".join(from_this_machine.out.split())
    assert "folder of Markdown files. not taken: -t names a new product, and CoDuck cannot be read here: Team work is not used. Which folder?" in " ".join(unreadable.out.split())


def test_the_yes_that_was_given_beforehand_holds_only_where_the_checks_refuse_nothing(sync, isolated, tmp_path):
    """With -y the yes is given where the checks of new hold. Where they refuse the sync config, here since
    another sync config of the product has the reviewer's name stand for another login, the refusal stands above
    the summary with the number of its line, the summary says in one line, in the place of what the first sync
    run would create and of its links, that the run cannot be planned until the lines above are taken, the last
    question is asked, and at the end of the input setup ends with 1 and nothing written."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    gs.kept("other", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{DOCS}"\nusername = "ada"\n', "default")
    before = everything(isolated, sync, tmp_path)

    ran = sync.run(tmp_path, "gh", "sync", "setup", REPO, "-p", PRODUCT, "-y")

    clash = f'the sync config other is of the same local issue store and maps a value differently: assignees: the reviewer\'s name "{REVIEWER}" stands for the login "{LOGIN}" on GitHub, and for "ada" in the other sync config; two sync configs of one local issue store map every value alike'
    assert (ran.status, ran.err) == (1, STOPPED)
    assert f"not taken: line 7: {clash} What would be set up:" in " ".join(ran.out.split())
    assert ran.out.endswith(OTHER + UNTIL_TAKEN + UNDER + SET_UP + "> \n")
    assert (ran.out.count("The first sync run"), "would create" in ran.out, "See them first" in ran.out) == (1, False, False)
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []


# Rule 806: nothing is written before the yes, and no file after it.


def test_nothing_is_written_before_the_yes_and_no_file_after_it(sync, started, isolated, tmp_path):
    """From this machine a product goes to a repository. At the last question nothing was written anywhere: the
    state repository, GitHub, the sync configs and the folder setup runs in are as they were. After the yes the
    sync config is saved, with the bytes that the word file printed, the folder still holds no file, since CoDuck
    keeps the sync config beside its database, and no request wrote to GitHub."""
    store = gs.seeded(isolated)
    sync.github.repo(REPO)
    before = everything(isolated, sync, tmp_path)
    setup = started()

    block = at_the_summary(setup)
    at_the_question = everything(isolated, sync, tmp_path)
    setup.type("file")
    printed = setup.asked() or ""
    setup.type("")
    setup.answers(("Run it now? [y/N]", ""))
    ran = setup.closed()

    assert block.endswith(summary(*WORK_LINES, run=WORK_RUN) + SET_UP)
    assert at_the_question == before
    assert (ran.status, ran.err, config_in(printed), kept("work")) == (0, "", WORK_CONFIG, WORK_CONFIG)
    row = registered()["work"]
    assert (row["kind"], row["store"], row["repository"], row["digest"]) == ("product", "coduck", "default", syncconfig.digest(WORK_CONFIG.encode()))
    assert (rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,)), sync.github.holds(), sorted(tmp_path.glob("*.toml"))) == (*before[:2], [])
    assert sf.main(store) is not None and writes(sync.github) == []


@pytest.mark.parametrize("how", ["no", "the end of the input", "an interrupt"])
def test_setup_writes_nothing_where_it_is_stopped_at_its_last_question(sync, started, isolated, tmp_path, how):
    """A no at the last question ends setup with 0 and the line that nothing was written, and an end of the input
    or an interrupt there with 1 and one line on standard error. Either way the stand-in for GitHub got no write,
    the state repository is as it was, the database holds no sync config, and no file was written."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    before = everything(isolated, sync, tmp_path)
    setup = started()
    at_the_summary(setup)

    if how == "no":
        setup.type("no")
    elif how == "the end of the input":
        os.write(setup.master, b"\x04")
    else:
        setup.proc.send_signal(signal.SIGINT)
    ran = setup.closed()

    assert (ran.status, ran.err) == ((0, "") if how == "no" else (1, STOPPED))
    assert ran.out.endswith(NOTHING) == (how == "no")
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []


@pytest.mark.parametrize("answered", [2, 0], ids=["the last question", "a list"])
def test_a_question_of_setup_that_nobody_can_read_is_answered_with_no(sync, started, isolated, tmp_path, answered):
    """Rule 918: setup prints its questions on standard output. Where the reader of that output went before a
    question, as a program that the output is piped to and that stopped reading, nobody can read the question: it
    counts as answered with no, and no answer is awaited. At the last question setup ends as after a no there,
    with 0 and no word on standard error; at an earlier one it ends so too, since no later question can be read
    either. Either way the stand-in for GitHub got no write, the state repository is as it was, the database holds
    no sync config, and no file was written."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    before = everything(isolated, sync, tmp_path)
    script = (*FROM_THIS_MACHINE, LAST)
    setup = started()
    setup.answers(*script[:answered])
    block = setup.asked() or ""

    setup.unread()
    setup.type(script[answered][1])
    ran = setup.closed()

    assert question(block).startswith(script[answered][0])
    assert (ran.status, ran.err) == (0, "")
    assert [one.op for one in sync.github.requests()] == (["user", "repository", "statuses", "count", "issues"] if answered == 2 else [])
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []


@pytest.mark.parametrize("how", ["the end of the input", "an interrupt"])
def test_setup_ends_with_1_where_it_is_stopped_at_its_first_question(sync, started, isolated, tmp_path, how):
    """An end of the input and an interrupt end setup with 1 at any question, the first among them, before it
    asked GitHub anything."""
    gs.seeded(isolated)
    before = everything(isolated, sync, tmp_path)
    setup = started()
    assert question(setup.asked() or "") == "What do you want to sync? Paste its address on GitHub:"

    if how == "the end of the input":
        os.write(setup.master, b"\x04")
    else:
        setup.proc.send_signal(signal.SIGINT)
    ran = setup.closed()

    assert (ran.status, ran.err) == (1, STOPPED)
    assert everything(isolated, sync, tmp_path) == before and sync.github.requests() == []


@pytest.mark.parametrize("how", ["the end of the input", "an interrupt"])
def test_the_line_of_a_setup_that_is_stopped_at_a_prompt_starts_on_a_line_of_its_own(sync, isolated, tmp_path, how):
    """Rule 927: where setup is stopped at a prompt, by the end of its input or by an interrupt, its one line starts
    on a line of its own, below the line of the prompt, also where its standard output and its standard error
    are one pipe, as in a log. The line names the command once and fits 80 columns."""
    gs.seeded(isolated)
    proc = subprocess.Popen(gh.syncing("gh", "sync", "setup"), cwd=tmp_path, env=environment(sync.stand_in.env()), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    assert proc.stdin is not None and proc.stdout is not None
    printed = b""
    try:
        deadline = time.monotonic() + LIMIT
        while not printed.endswith(PROMPT.encode()):
            assert select.select([proc.stdout], [], [], max(0.0, deadline - time.monotonic()))[0], f"no prompt came within {LIMIT} seconds, after: {printed!r}"
            data = os.read(proc.stdout.fileno(), 65536)
            assert data, f"setup ended before its prompt, after: {printed!r}"
            printed += data
        if how == "the end of the input":
            proc.stdin.close()
        else:
            proc.send_signal(signal.SIGINT)
        printed += proc.stdout.read()
        status = proc.wait(timeout=LIMIT)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdout.close()
        if not proc.stdin.closed:
            proc.stdin.close()

    assert (status, printed.decode()) == (1, FIRST + "> \n" + STOPPED)
    assert STOPPED.count("coduck") == 1 and len(STOPPED.rstrip("\n")) <= 80


def test_setup_and_new_ask_github_afresh_what_it_can_take_and_keep_the_answers(sync, started, isolated, tmp_path):
    """Rule 895: the look that setup makes for its summary, and the look of the plan that new prints, take no
    answer that the database kept about what GitHub can take. Each asks whether the login of a local issue can be
    assigned and reads the milestones of the repository, also where a setup of the same name asked the same a
    moment before and saved nothing. Each keeps what it got under the name of its sync config: the plan of the
    sync config that new registered asks neither."""
    gs.seeded(isolated, {"1-fold-accents": sf.issue("Fold accents", product=PRODUCT, state="todo", assignees=["ada"], milestone="1.8.0")}, {PRODUCT: sf.product("Work"), "2-notes": sf.product("Notes")})
    sync.github.repo(REPO, assignable=(LOGIN, "ada"), milestones=("1.8.0",))
    asked = []

    def looked(mark: int) -> None:
        asked.append(sorted((one.op, one.path.rpartition("/")[2]) for one in sync.github.requests()[mark:] if one.op in ("assignable", "milestones")))

    for _ in range(2):
        mark = len(sync.github.requests())
        ran = piped(sync, tmp_path, ["", "1", REPO, "no"])
        assert (ran.status, ran.err, ran.out.endswith(NOTHING)) == (0, "", True)
        looked(mark)
    mark = len(sync.github.requests())
    sync.registered("work", WORK_CONFIG)
    looked(mark)
    mark = len(sync.github.requests())
    planned = sync.run(tmp_path, "gh", "sync", "plan", "work")
    looked(mark)

    assert (planned.status, planned.err) == (0, "")
    assert asked == [[("assignable", "ada"), ("milestones", "milestones")]] * 3 + [[]]
    assert (list(registered()), writes(sync.github)) == (["work"], [])


BOARD_SCRIPT = (("What do you want to sync?", BOARD), ("Where does it go in CoDuck?", "1"))


def test_setup_makes_no_project_before_the_yes_and_the_one_asked_for_after_it(sync, started, isolated, tmp_path):
    """A GitHub Project lands in a new project, which takes the title of the GitHub Project. The sync config names
    the project by the name it will get, the checks of new take it as there, and the first sync run is counted
    from the issues that were read, since no look can read the board of a project that is not there. At the last
    question the project is not made; after the yes it is, open, about the product the user picked, under the name
    of the command user, and the sync config that names it is saved."""
    store = boards(isolated, sync)
    before = everything(isolated, sync, tmp_path)
    setup = started()

    block = at_the_summary(setup, BOARD_SCRIPT)
    at_the_question = (everything(isolated, sync, tmp_path), sf.files_at(store))
    setup.type("yes")
    setup.answers(("Run it now? [Y/n]", "n"))
    ran = setup.closed()

    assert (ran.status, ran.err) == (0, "")
    assert f'  ok: {BOARD} "Parser rewrite", 4 issues; 1 pull request and 1\n  draft are left out\n' in ran.out
    assert f'  ok: a new project "Parser rewrite", about {PRODUCT}\n' in block
    assert line_of(block, 3) == "all 4 issues of the GitHub Project" and line_of(block, 4) == f"created on both sides; one you put on the board goes to {REPO}, into the GitHub Project, once it is in todo or further"
    assert "  The first sync run would create 4 issues in CoDuck and none on GitHub.\n" in block
    assert at_the_question[0] == before and f"projects/{B_MADE}.md" not in at_the_question[1]
    assert sf.file_at(store, f"projects/{B_MADE}.md") == sf.project("Parser rewrite", product=PRODUCT)
    assert sf.subjects(store)[0] == f"create project {B_MADE}"
    assert f"  ok: created the project {B_MADE}, with the title of the GitHub\n  Project\n" in ran.out
    assert kept("parser-rewrite") == REWRITE_CONFIG.replace(B_REWRITE, B_MADE)


def clashing(setup: Setup, script: Sequence[tuple[str, str]]) -> str:
    """Answers the script, then gives the labels another name on GitHub through line 5 of the summary, the name
    flaw for bug; answers what setup printed up to its last question after that."""
    at_the_summary(setup, script)
    setup.type("5")
    setup.answers(
        ("5 Which values are kept equal?", ""),
        ("Leave any of them out?", ""),
        ("Keep relations between issues equal as well?", ""),
        ("Has a label, assignee, milestone or state another name on GitHub?", "y"),
        ("Which kind of value?", "label"),
        ("Its name in CoDuck?", "bug"),
        ("Its name on GitHub?", "flaw"),
        ("Another name?", ""),
    )
    return setup.asked() or ""


@pytest.mark.parametrize("local", ["a product", "a project that is not made yet"])
def test_a_sync_config_that_new_refuses_goes_back_to_the_summary(sync, started, every, isolated, tmp_path, local):
    """The checks of new run for the summary, and a sync config that they refuse ends nothing: the refusal stands
    above the summary, in the words of new, with the number of the line that holds what was refused, and where
    the summary says what the first sync run would create, with its links, one line says that the run cannot be
    planned until the lines above are taken. A yes while the refusal stands writes nothing and makes the summary
    anew, with the refusal above it and that line in it still, and a no writes nothing:
    the project that the user asked for is not made. Here a label has another name on GitHub than a sync config of
    the same state repository gives it."""
    store = boards(isolated, sync)
    gs.kept("other", gs.coduck_config(more='[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n'), "default")
    before = everything(isolated, sync, tmp_path)
    setup = started(every=True)

    block = clashing(setup, FROM_THIS_MACHINE if local == "a product" else BOARD_SCRIPT)
    setup.type("y")
    again = setup.asked() or ""
    setup.type("file")
    printed = setup.asked() or ""
    setup.type("n")
    ran = setup.closed()

    said = " ".join(block.split())
    assert f"not taken: line 5: {LABEL_CLASH} What would be set up:" in said and "the label bug is flaw on GitHub" in said
    assert " ".join(again.split()).startswith(f"not taken: line 5: {LABEL_CLASH} What would be set up:")
    assert [one.endswith(UNTIL_TAKEN + CHANGED + SET_UP) for one in (block, again)] == [True, True]
    assert [(one.count("The first sync run"), "would create" in one, "See them first" in one) for one in (block, again)] == [(1, False, False)] * 2
    assert '[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "flaw"\n' in config_in(printed)
    assert (ran.status, ran.err, ran.out.endswith(NOTHING)) == (0, "", True)
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []
    assert f"projects/{B_MADE}.md" not in sf.files_at(store)


def test_the_return_key_is_a_no_where_the_repository_is_public(sync, started, isolated, tmp_path):
    """A public repository gets no question of its own: a warning says so when it is read and above the last
    question, whose capital is then N, so that the return key writes nothing; a typed yes saves the sync
    config."""
    gs.seeded(isolated)
    sync.github.repo(REPO, private=False)
    before = everything(isolated, sync, tmp_path)

    declined = started()
    block = at_the_summary(declined, [("What do you want to sync?", REPO), ("Where do its issues go in CoDuck?", ""), ("Set it up? [y/N]", "")][:2])
    declined.type("")
    stopped = declined.closed()
    after_the_no = everything(isolated, sync, tmp_path)
    agreed = piped(sync, tmp_path, [REPO, "", "y", "n"])

    assert f"  ok: {REPO}, public, no issues yet\n  warning: {REPO} is public: anyone can read what a sync writes there.\n" in stopped.out
    assert block.endswith("  warning: Public: what you change in such an issue, a comment too, anyone can\n  read.\nSet it up? [y/N]\n")
    assert (stopped.status, stopped.err, stopped.out.endswith(NOTHING), after_the_no) == (0, "", True, before)
    assert (agreed.status, agreed.err, sorted(registered())) == (0, "", ["work"])
    assert writes(sync.github) == []


# Rule 806: after the yes the checks run once more, before anything is made.


def test_a_sync_config_that_the_checks_refuse_after_the_yes_goes_back_to_the_summary(sync, started, isolated, tmp_path):
    """After the yes setup runs the checks of new once more, on what both sides hold then, before it makes
    anything. Where they refuse the sync config then, as for a repository that gh can no longer read, nothing is
    written: the refusal stands above the summary with the number of its line, the summary says in one line that
    the first sync run cannot be planned until the lines above are taken, and the last question comes again.
    Once the repository is there again, a yes saves the sync config."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    before = everything(isolated, sync, tmp_path)
    setup = started()
    at_the_summary(setup)

    sync.github.hide(REPO)
    setup.type("yes")
    block = setup.asked() or ""
    setup.type("yes")
    still = setup.asked() or ""
    at_the_refusal = everything(isolated, sync, tmp_path)
    with sync.github.changing() as hub:
        hub["repos"][REPO]["hidden"] = False
    setup.type("yes")
    mended = setup.asked() or ""
    setup.type("yes")
    setup.answers(("Run it now?", "n"))
    ran = setup.closed()

    refusal = f"not taken: line 1: gh cannot read the repository {REPO} as {LOGIN}: GitHub answered 404, Not Found; the GitHub sync makes no repository"
    assert [" ".join(one.partition("  What would be set up:")[0].split()) for one in (block, still)] == [refusal] * 2
    assert [one.endswith(UNTIL_TAKEN + UNDER + SET_UP) for one in (block, still)] == [True, True]
    assert [(one.count("The first sync run"), "would create" in one, "See them first" in one) for one in (block, still)] == [(1, False, False)] * 2
    assert mended.endswith(summary(*WORK_LINES, run=WORK_RUN) + SET_UP) and "not taken" not in mended
    assert (at_the_refusal[0], at_the_refusal[2:]) == (before[0], before[2:])
    assert (ran.status, ran.err, kept("work"), writes(sync.github)) == (0, "", WORK_CONFIG, [])


@pytest.mark.parametrize(
    ("picked", "new_in", "line", "turned"),
    [("on both sides", REPO, 4, REPO), ("on GitHub alone", REPO, 1, REPO), ("on both sides", DOCS, 4, DOCS), ("on GitHub alone", DOCS, 1, REPO)],
)
def test_a_repository_that_turned_public_after_the_summary_is_not_set_up_by_that_yes(sync, started, isolated, tmp_path, picked, new_in, line, turned):
    """The warning of a public repository and the capital N are for a repository that is public when the summary is
    made. Where the repository that the agreement is about turned public after that, the user never agreed to
    it: the checks that run again after the yes find it, nothing is written, one line above the summary names
    that repository with the number of the line that holds it, and the last question comes again with the
    warning and the capital N. That is line 4 for the repository in which the sync creates issues, also where
    that is another one than the repository of line 1, and line 1 where issues are picked on GitHub alone, so
    that none is created there and the repository is the one whose issues are synced, also where the sync
    config names another one for a new issue."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(DOCS)
    before = everything(isolated, sync, tmp_path)
    setup = started()
    at_the_summary(setup)
    if new_in != REPO:
        setup.type("4")
        at_the_summary(setup, [("4 In which repository is a new issue on GitHub created?", new_in), GITHUB_GETS, ("Which product does a new issue in CoDuck get?", ""), CODUCK_GETS])
    if picked == "on GitHub alone":
        setup.type("3")
        at_the_summary(setup, [("3 Where are issues picked for the sync?", "2"), ("Which issues? Now: every issue.", "")])
    setup.type("file")
    printed = config_in(setup.asked() or "")

    with sync.github.changing() as hub:
        hub["repos"][turned]["private"] = False
    after = sync.github.holds()
    setup.type("yes")
    block = setup.asked() or ""
    setup.type("")
    ran = setup.closed()

    assert ((f'create_in = "{DOCS}"\n' in printed), ('select = "github"\n' in printed)) == (new_in == DOCS, picked == "on GitHub alone")
    assert block.startswith(f"  not taken: line {line}: {turned} is public now: anyone can read what a sync\n  writes there\n")
    assert f"  1  On GitHub     the repository {REPO}, {'public' if turned == REPO else 'private'}, no issues yet\n" in block
    assert block.endswith("  warning: Public: what you change in such an issue, a comment too, anyone can\n  read.\nSet it up? [y/N]\n")
    assert (ran.status, ran.err, ran.out.endswith(NOTHING)) == (0, "", True)
    assert everything(isolated, sync, tmp_path) == (before[0], after, *before[2:])


def test_a_project_made_meanwhile_gives_the_new_project_another_name_before_anything_is_made(sync, started, isolated, tmp_path):
    """The sync config names a project that setup makes after the yes by the name it will get, the next one that
    is free when its row is picked. Where another command made a project since, that name is taken: after the
    yes setup gives the new project the name that is free then, makes nothing, and goes back to the summary with
    one line at line 2. The next yes makes the product and the project and saves the sync config with that name."""
    store = design(isolated, sync)
    setup = started()
    at_the_summary(setup, [("What do you want to sync?", EPIC), ("Where does it go in CoDuck?", "6"), ("What is that software called?", "Project tools")])
    elsewhere = sync.run(store.parent, "project", "new", "-p", CLIENT, "-t", "Elsewhere")
    before = (sf.files_at(store), registered())

    setup.type("yes")
    block = setup.asked() or ""
    at_the_refusal = (sf.files_at(store), registered())
    setup.type("file")
    printed = setup.asked() or ""
    setup.type("yes")
    setup.answers(("Run it now?", "n"))
    ran = setup.closed()

    renamed = MADE.replace("7-", "8-")
    assert (elsewhere.status, "projects/7-elsewhere.md" in before[0]) == (0, True)
    assert block.startswith(f"  not taken: line 2: a project was made in CoDuck meanwhile, so the new\n  project becomes {renamed}\n  What would be set up:\n")
    assert (at_the_refusal, question(block), config_in(printed)) == (before, SET_UP.strip(), EPIC_CONFIG.replace(MADE, renamed))
    assert (ran.status, ran.err, kept(NAME)) == (0, "", EPIC_CONFIG.replace(MADE, renamed))
    assert f"  ok: created the product 4-project-tools\n  ok: created the project {renamed}, with the title and the text of\n  #128\n" in ran.out
    assert sf.file_at(store, f"projects/{renamed}.md") == sf.project(TITLE, product="4-project-tools", text=BRIEF)


@pytest.mark.parametrize(
    ("what", "line"),
    [("the project of line 2", 2), ("a rule of line 3", 3), ("the repository of line 4", 4), ("the name of line 6", 6), ("the login of line 7", 7)],
)
def test_a_refusal_of_the_checks_names_the_line_that_holds_what_was_refused(sync, started, isolated, tmp_path, what, line):
    """A refusal of the checks of new stands above the summary with the number of the line that holds what the
    check is about: line 2 for the project in CoDuck, whose twin field came to name another issue; line 3 for a
    rule that names a GitHub Project that GitHub does not know; line 4 for the repository of a new issue, which gh
    can no longer read; line 6 for the name, which another sync config took; and line 7 for the login that the
    reviewer's name stands for, which another sync config of the product gives another login. What came to be
    after the summary is found by the checks after the yes. Nothing is written, and the last question comes
    again."""
    store = boards(isolated, sync)
    if line == 7:
        gs.kept("other", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{DOCS}"\nusername = "ada"\n', "default")
    setup = started()
    block = at_the_summary(setup, [("What do you want to sync?", ""), ("What on this machine?", "2"), ("Where on GitHub does it go?", BOARD)] if line == 2 else FROM_THIS_MACHINE)
    answers = ["yes"]
    if line == 2:
        assert sync.run(store.parent, "project", "set", B_REWRITE, "twin", "acme/notes#9").status == 0
        words = f"the project {B_REWRITE} names acme/notes#9 as its twin, and the sync config parser-rewrite names {BOARD}"
    elif line == 3:
        answers = ["3", "", "8", "1", "orgs/acme/projects/99", ""]
        words = "gh cannot read the GitHub Project orgs/acme/projects/99: GitHub refused: Could not resolve to a ProjectV2 with the number 99."
    elif line == 4:
        setup.type("4")
        setup.answers(("4 In which repository is a new issue on GitHub created?", DOCS), GITHUB_GETS, ("Which product does a new issue in CoDuck get?", ""), CODUCK_GETS)
        at_the_summary(setup, [])
        sync.github.hide(DOCS)
        words = f"gh cannot read the repository {DOCS} as {LOGIN}: GitHub answered 404"
    elif line == 6:
        gs.kept("work", gs.coduck_config(repo=DOCS), "default")
        words = "there is a sync config work already, and a sync config never changes"
    else:
        answers = []
        words = "the sync config other is of the same local issue store and maps a value differently: assignees: the reviewer's name"
    before = registered()
    for answer in answers:
        setup.type(answer)
        block = setup.asked() or ""
    setup.type("n")
    ran = setup.closed()

    assert " ".join(block.partition("  not taken: ")[2].split()).startswith(f"line {line}: {words}")
    assert (question(block), ran.status, ran.err, ran.out.endswith(NOTHING), registered()) == (SET_UP.strip(), 0, "", True, before)


def test_a_copy_of_the_sync_config_is_written_only_where_it_is_asked_for_and_over_no_file(sync, started, isolated, tmp_path):
    """Line 6 takes a path for a copy of the sync config, which is refused at once where a file is there or its
    folder is not. The copy is written after the yes, and never over a file: where a file came to be at the path
    since, the checks after the yes find it, nothing is written, and the last question comes again; once the path
    is free, the yes saves the sync config and writes the copy, with the bytes that were saved."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    (tmp_path / "kept.toml").write_text("kept\n")
    before = everything(isolated, sync, tmp_path)
    copy = tmp_path / "copy.toml"
    setup = started()
    at_the_summary(setup)

    setup.type("6")
    said = setup.answers(("6 Which name? [work]", ""), ("A copy of the sync config in a file?", "kept.toml"), ("", "nowhere/copy.toml"), ("", "copy.toml"))
    block = setup.asked() or ""
    copy.write_text("came to be\n")
    setup.type("y")
    refused = setup.asked() or ""
    at_the_refusal = (registered(), copy.read_text())
    copy.unlink()
    setup.type("y")
    setup.answers(("Run it now?", "n"))
    ran = setup.closed()

    assert question(said[1]) == "A copy of the sync config in a file? Type its path; Enter for none."
    assert " ".join(said[2].split()) == f"not taken: {tmp_path / 'kept.toml'} is there already, and setup writes over no file."
    assert " ".join(said[3].split()) == f"not taken: The folder {tmp_path / 'nowhere'} does not exist."
    assert line_of(block, 6) == f"work, with a copy in {copy}" and "  6* Name " in block
    assert " ".join(refused.partition("  What would be set up:")[0].split()) == f"not taken: line 6: {copy} is there now, and setup writes over no file Reading the issues of {REPO} ..."
    assert at_the_refusal == (before[2], "came to be\n")
    assert f"ok: saved the sync config work ok: wrote a copy to {copy} The first sync run creates" in " ".join(ran.out.split())
    assert (ran.status, ran.err, copy.read_text(), kept("work"), (tmp_path / "kept.toml").read_text()) == (0, "", WORK_CONFIG, WORK_CONFIG, "kept\n")


def test_a_database_that_another_process_writes_after_the_yes_ends_setup_with_what_was_made(sync, started, isolated, tmp_path):
    """Saving the sync config after the yes is one write of the database of the GitHub sync. Where another process
    holds a write of it open for longer than the database waits, setup ends with 1 in words that say that the sync
    config is not saved. For a product that is there nothing was written, and the same command works again; for
    a project that setup made by then, the words name it and the command that sets the sync up with it."""
    store = boards(isolated, sync)
    plain, making = started(code=HURRIED), started(code=HURRIED)
    at_the_summary(plain)
    at_the_summary(making, BOARD_SCRIPT)

    with syncdb.Db().transaction():
        plain.type("yes")
        first = plain.closed()
        making.type("yes")
        second = making.closed()
        meanwhile = registered()
    again = piped(sync, tmp_path, ["", "n"], BOARD, "-i", B_MADE)

    busy = "coduck: another process is writing the database of the GitHub sync, as a sync run does, and did not end its write within 0.2 seconds; the sync config is not saved; "
    assert (first.status, first.err) == (1, busy + "nothing was written, so run this command again\n")
    assert (second.status, second.err) == (1, busy + f"setup created the project {B_MADE} and saved no sync config, and coduck gh sync setup {BOARD} -i {B_MADE} sets it up with what was created\n")
    assert (meanwhile, f"projects/{B_MADE}.md" in sf.files_at(store)) == ({}, True)
    assert (again.status, again.err, kept("parser-rewrite")) == (0, "", REWRITE_CONFIG.replace(B_REWRITE, B_MADE))


def test_setup_goes_on_where_the_plan_of_a_first_sync_run_cannot_be_made(sync, started, isolated, tmp_path):
    """Where the checks of new held and the plan of a first sync run cannot be made just then, as where GitHub
    answers the list of the issues with an error, the summary says so in a line that names the command that prints
    the plan, and setup goes on to its last question: the answers of the user are not lost. The first sync run
    then has the capital N, since setup does not know that it creates nothing on GitHub."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started()
    setup.answers(*FROM_THIS_MACHINE[:2])
    sync.github.refuse("issues", 500, "Server Error", times=3)

    said = setup.answers(FROM_THIS_MACHINE[2], LAST, ("Run it now? [y/N]", ""))
    ran = setup.closed()

    assert " ".join(said[1].split()).endswith(
        "The first sync run cannot be planned now: gh cannot reach GitHub: GitHub answered 500: Server Error; once the sync config is saved, coduck gh sync plan work prints its plan. "
        "Nothing is written yet. A number changes that line (several: 3 5); file shows the sync config, the small file that holds all of this. Set it up? [Y/n]"
    )
    assert said[2].endswith("  The first sync run shows its plan before it writes.\nRun it now? [y/N]\n")
    assert (ran.status, ran.err, sorted(registered())) == (0, "", ["work"])


# Rule 927: the first sync run, and how setup ends after the yes.


def test_the_first_sync_run_of_setup_is_the_sync_run_of_run_with_the_agreement_recorded(sync, isolated, tmp_path):
    """The first sync run that setup makes is the sync run of coduck gh sync run NAME -y: it writes to both sides,
    and the agreement to the first creates is recorded as that command records it, so that a watch creates
    issues after it. A sync run that setup did not make leaves no such agreement."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow")

    ran = piped(sync, tmp_path, ["", "1", REPO, "", "y"])
    declined = piped(sync, tmp_path, ["", "1", REPO, "", "n"], "-a", "second")

    assert (ran.status, ran.err) == (0, "")
    assert ran.out.endswith(
        "  The first sync run creates 1 issue in CoDuck and 2 on GitHub.\nRun it now? [y/N]\n> y\n  Running the first sync run of work ...\n"
        f"  ok: created 1 issue in CoDuck, in {PRODUCT}, and 2 on GitHub, in {REPO}\n" + from_here("work", True)
    )
    assert [row["agreed"] is not None for row in (registered()["work"], registered()["second"])] == [True, False]
    assert (declined.status, len(sync.github.holds()["issues"]), len([one for one in writes(sync.github) if "(create)" in one])) == (0, 3, 2)


def test_the_lines_from_here_put_the_words_below_a_command_where_a_line_would_pass_80_columns(sync, isolated, tmp_path):
    """Rule 927: the last lines name each command with what it does beside it. Where such a line would pass 80
    columns, as with a long name of the sync config, the words of every command stand on the line below it,
    indented, so that no line but an address is wider than 80 columns; a line of exactly 80 columns stays as it
    is."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    fits, wide = "work-of-the-client", "work-of-the-clients"

    one_line = piped(sync, tmp_path, ["", ""], REPO, "-p", PRODUCT, "-a", fits)
    below = piped(sync, tmp_path, ["", "", ""], REPO, "-p", PRODUCT, "-a", wide)

    assert [(ran.status, ran.err) for ran in (one_line, below)] == [(0, "")] * 2
    assert one_line.out.endswith(from_here(fits, False)) and [len(line) for line in from_here(fits, False).splitlines()[2:]] == [80, 80]
    assert below.out.endswith(
        "\n  From here:\n"
        f"    coduck gh sync run {wide}\n"
        "      the first sync run: shows its plan\n"
        f"    coduck gh sync watch {wide}\n"
        "      after that, keeps both sides equal\n"
    )
    assert max(len(line) for ran in (one_line, below) for line in ran.out.splitlines() if "://" not in line) <= 80


def test_a_first_sync_run_that_leaves_something_prints_its_report_and_ends_with_its_status(sync, isolated, tmp_path):
    """Where the first sync run left open items, setup prints the report of the run as coduck gh sync run prints
    it, and ends with the exit status of that run: here the title and the text of a project and of its issue
    differ, which the run leaves as conflicts, so setup ends with 3."""
    design(isolated, sync)

    ran = piped(sync, tmp_path, ["", "4", EPIC, "", "y"])

    report = ran.out.partition("  Running the first sync run of parser-rewrite ...\n")[2]
    again = sync.run(tmp_path, "gh", "sync", "status", "parser-rewrite")
    assert (ran.status, ran.err, again.status) == (3, "", 3)
    assert f"project:{REWRITE}" in report and EPIC in report and "  ok: created" not in report
    assert "From here" not in report and sorted(registered()) == ["parser-rewrite"]


@pytest.mark.parametrize("how", ["the end of the input", "an interrupt", "a question that nobody can read"])
def test_setup_that_is_stopped_after_the_yes_says_what_was_made_and_the_command_that_finishes(sync, started, isolated, tmp_path, how):
    """After the yes the project is made and the sync config is saved before the first sync run is offered. An end
    of the input or an interrupt at that offer ends setup with 1 and one line that says what was made and names
    the command that makes the first sync run; a question that nobody can read is a no, with 0. Either way the
    project and the sync config stay."""
    store = boards(isolated, sync)
    setup = started()
    at_the_summary(setup, BOARD_SCRIPT)
    if how == "a question that nobody can read":
        setup.unread()
        setup.type("yes")
    else:
        setup.type("yes")
        assert question(setup.asked() or "") == RUN_NOW.strip()
        if how == "the end of the input":
            os.write(setup.master, b"\x04")
        else:
            setup.proc.send_signal(signal.SIGINT)
    ran = setup.closed()

    stopped = f"coduck: gh sync setup was stopped after your yes: setup created the project {B_MADE} and saved the sync config parser-rewrite, and coduck gh sync run parser-rewrite makes the first sync run\n"
    assert (ran.status, ran.err) == ((0, "") if how == "a question that nobody can read" else (1, stopped))
    assert (sorted(registered()), f"projects/{B_MADE}.md" in sf.files_at(store), writes(sync.github)) == (["parser-rewrite"], True, [])


def finishing(err: str) -> list[str]:
    """The arguments of the command that the last line of a setup names as the one that sets the sync up with
    what was created, as a shell reads them."""
    return shlex.split(err.partition("and coduck gh sync setup ")[2].partition(" sets it up with what was created")[0])


def test_the_command_that_finishes_names_what_was_made_and_what_the_user_gave(sync, started, isolated, tmp_path):
    """Where setup ends after the yes before the sync config is saved, its line names setup again with what it
    made by then and with what the user gave it: the address with its labels as they were typed, of which an
    issue carries any one; the product where no project was made, also where the name of that product holds the
    word project, and where the making of the project was refused after the product was made; and the name that
    the user gave the sync config. Each command that is named sets the sync up with what was created."""
    store = design(isolated, sync)
    sync.github.repo(TEAM)
    named = started(TEAM, "label:bug,search", "-t", "Project tools", "-a", "tools", code=HURRIED)
    at_the_summary(named, [])

    with syncdb.Db().transaction():
        named.type("yes")
        unsaved = named.closed()
    refused = piped(sync, tmp_path, [""], EPIC, "-t", "Project kit", code=NO_PROJECT)
    made = sorted(name for name in sf.files_at(store) if name.startswith(("products/", "projects/")) and "project-" in name)
    again = [piped(sync, tmp_path, ["", "n"], *finishing(ran.err)) for ran in (unsaved, refused)]

    assert (unsaved.status, refused.status, made) == (1, 1, ["products/4-project-tools.md", "products/5-project-kit.md"])
    assert unsaved.err.endswith(f"setup created the product 4-project-tools and saved no sync config, and coduck gh sync setup {TEAM} label:bug,search -p 4-project-tools -a tools sets it up with what was created\n")
    assert refused.err == f"coduck: no project is made now; setup created the product 5-project-kit and saved no sync config, and coduck gh sync setup '{EPIC}' -p 5-project-kit sets it up with what was created\n"
    assert [(ran.status, ran.err) for ran in again] == [(0, "")] * 2
    assert kept("tools") == TEAM_CONFIG.replace(CLIENT, "4-project-tools") + '\n[product.github.filters]\nlabels = { any = ["bug", "search"] }\n'
    assert (kept(NAME), sf.file_at(store, f"projects/{MADE}.md")) == (EPIC_CONFIG, sf.project(TITLE, product="5-project-kit", text=BRIEF))


# Rules 807 and 809: both ways in give the same sync config, and every sync config that the schema takes can be
# built, through the lines of the summary.


def typed(values: str | list[str]) -> str:
    """The values of a rule or of one side of a name as a user types them: one value as it is, several with commas
    between, and as TOML where that would read as something else."""
    plain = [values] if isinstance(values, str) else values
    if not plain or any("," in value or value != value.strip() or value.startswith(("[", '"')) or value == "none" or value.casefold().startswith("all:") for value in plain) or (isinstance(values, list) and len(values) == 1):
        return json.dumps(values, ensure_ascii=False)
    return ", ".join(plain)


# The words that the row of each rule of line 3 holds; the rule of a project by those that its row has for issues
# in CoDuck and for files alike.
RULE_WORDS = {"labels": "only those with a label", "milestone": "only those in a milestone", "assignees": "only those assigned to someone", "state": "only those in a state", "author": "only those opened by someone on GitHub", "projects": "a GitHub Project"}
SIDE_WORDS = {"sync": "on both sides", "github": "on GitHub:", "local": "only those go out"}


class Robot:
    """A user who wants the sync config of the data, starts from GitHub or from this machine, pastes its address,
    picks where it lands, types the numbers of the lines of the summary that the sync config sets, answers each of
    their questions with what the data holds, with the return key where it holds nothing, and reads the result
    with the word file. A project whose issue the sync creates has no address to paste, so its user starts from
    this machine. A row of a list that the user names is written also where it is the one that holds, so a user
    who wants `select = "both"` written out types its number."""

    def __init__(self, data: dict, way: str, name: str = "built") -> None:
        self.name = name
        self.root = "product" if "product" in data else "project"
        self.store = "coduck" if "coduck" in data[self.root] else "files"
        self.local, self.github, self.sync = data[self.root][self.store], data[self.root]["github"], data.get("sync", {})
        self.creates = any(key in self.github for key in syncconfig.PARENT_TO_CREATE)
        self.way = "local" if self.creates else way
        self.select = self.sync.get("select")
        found = {"sync": self.sync.get("filters"), "local": self.local.get("filters"), "github": self.github.get("filters")}
        self.rules: list[tuple[str, str, object]] = [(side, key, value) for side, held in found.items() for key, value in (held or {}).items()]
        self.rule: tuple[str, str, object] = ("", "", None)
        self.since = self.sync.get("since")
        self.rows = [(attribute, row) for attribute, rows in self.sync.get("value_mappings", {}).items() for row in rows]
        self.row: dict = {}
        # What the user types at the last question, in turn: the lines to change, and then the word file.
        self.turns = [self.lines(), "file"]

    def lines(self) -> str:
        """The numbers of the lines that the sync config sets, and line 6 for its name: line 1 where it names both
        the issue above a new issue and its repository, and line 5 before line 4, since a label that each new issue
        gets can need the row that gives it another name on the other side."""
        found = [1] if all(key in self.github for key in syncconfig.PARENT_TO_CREATE) else []
        found += [3] if self.rules or self.since or self.select else []
        found += [5] if any(key in self.sync for key in ("fields", "excluded_fields", "relations", "value_mappings")) else []
        found += [4] if self.store == "files" or any(key in side for side in (self.github, self.local) for key in ("create_in", "create_with")) else []
        found += [6]
        found += [7] if any(key in self.github for key in ("poll_interval", "username")) or "text_merge" in self.sync else []
        return " ".join(map(str, found))

    def gets(self, side: dict) -> str:
        """What each new issue of a side gets, as a user types it."""
        return typed(side["create_with"]["labels"]) if "create_with" in side else ""

    def listed(self, key: str) -> str:
        held = self.sync.get(key)
        return "" if held is None else typed(held)

    def answer(self, block: str) -> str:
        asked = question(block)
        address = self.github.get("repo") or self.github.get("project") or self.github.get("parent")
        if asked.startswith("What do you want to sync?"):
            return address if self.way == "github" else ""
        if asked.startswith(("Where do its issues go in CoDuck?", "Where does it go in CoDuck?", "What on this machine?")):
            return numbered(block, "a folder of Markdown files" if self.store == "files" else f"the {self.root} {self.local[self.root]}")
        if asked.startswith("Which folder?"):
            return self.local["glob"]
        if asked.startswith(("Where on GitHub does it go?", "1 Where on GitHub does it go?")) and self.creates:
            return "2"
        if asked.startswith("Where on GitHub"):
            return address
        if asked.startswith("Under which issue is the new one created?"):
            return self.github.get("create_parent_under", "")
        if asked.startswith("In which repository is it created?"):
            return self.github.get("create_parent_in", "")
        if asked.startswith("3 Where are issues picked for the sync?"):
            alone = "in CoDuck alone" if self.store == "coduck" else "in the files alone"
            return numbered(block, {"both": "on both sides", "github": "on GitHub alone", "local": alone}[self.select]) if self.select else ""
        if asked.startswith(("What does each new issue on GitHub get?", "4 What does each new issue on GitHub get?")):
            return self.gets(self.github)
        if asked.startswith(("What does each new issue in CoDuck get?", "4 What does each new issue in CoDuck get?", "What does each new file get?")):
            return self.gets(self.local)
        if asked.startswith(("In which repository is a new issue on GitHub created?", "4 In which repository is a new issue on GitHub created?")):
            return self.github.get("create_in", "")
        if asked.startswith("Which issues?"):
            if self.rules:
                self.rule = self.rules.pop(0)
                return numbered(block, RULE_WORDS[self.rule[1]])
            if self.since:
                return numbered(block, "only those changed since a date")
            return ""
        if asked.startswith("Changed since which date?"):
            since, self.since = self.since, None
            return str(since)
        if asked.startswith("Where must an issue carry it?"):
            return numbered(block, SIDE_WORDS[self.rule[0]])
        if asked.startswith(("Which label?", "Which milestone?", "Assigned to whom?", "Opened by whom on GitHub?", "In which GitHub Project?", "In which project in CoDuck?", "Which state?", "Which status on GitHub?")):
            held = self.rule[2]
            if isinstance(held, dict):
                return ("all: " if "all" in held else "") + typed(next(iter(held.values())))
            assert isinstance(held, list)
            return typed(held)
        if asked.startswith("Another rule for which issues?"):
            return "y" if self.rules or self.since else ""
        if asked.startswith(("Which product does a new issue in CoDuck get?", "4 Which product does a new issue in CoDuck get?")):
            return self.local.get("create_in", "")
        if asked.startswith(("Where is the file of a new issue made?", "4 Where is the file of a new issue made?")):
            return self.local["create_in"]
        if asked.startswith(("Into which folder does a file move", "4 Into which folder does a file move")):
            return self.local["archive"]
        if asked.startswith("5 Which values are kept equal?"):
            return self.listed("fields")
        if asked.startswith("Leave any of them out?"):
            return self.listed("excluded_fields")
        if asked.startswith("Keep relations between issues equal as well?"):
            return self.listed("relations")
        if asked.startswith("The status "):
            return ""
        if asked.startswith(("Has a ", "Another name?")):
            return "y" if self.rows else ""
        if asked.startswith("Which kind of value?"):
            attribute, self.row = self.rows.pop(0)
            return attribute
        if asked.startswith("Its name in CoDuck?"):
            return typed(self.row["local"])
        if asked.startswith("Its name on GitHub?"):
            return typed(self.row["github"])
        if asked.startswith("6 Which name?"):
            return self.name
        if asked.startswith("A copy of the sync config in a file?"):
            return ""
        if asked.startswith("7 How many seconds"):
            return str(int(self.github["poll_interval"])) if "poll_interval" in self.github else ""
        if asked.startswith("Which login on GitHub is"):
            return self.github.get("username", "")
        if asked.startswith("A text changed on both sides"):
            return self.sync.get("text_merge", "")
        if asked.startswith("Set it up?"):
            return self.turns.pop(0)
        raise AssertionError(f"the robot has no answer to the question: {asked}")


def built_by(setup: Setup, robot: Robot, register: bool = False) -> str:
    """The sync config that setup prints on the word file for a user who answers as the robot does. The user then
    says no, or with register yes, and no to the first sync run."""
    while (block := setup.asked()) is not None:
        if not robot.turns and question(block).startswith("Set it up?"):
            setup.type("yes" if register else "no")
            if register:
                setup.answers(("Run it now?", "n"))
            ran = setup.closed()
            assert ran.status == 0, f"setup ended with {ran.status}: {ran.err}\n{ran.out}"
            return config_in(block)
        setup.type(robot.answer(block))
    raise AssertionError(f"setup ended before the robot read its sync config: {setup.closed()}")


def valid() -> dict[str, str]:
    """Every sync config that tests/syncconfigcases.py holds as one the schema and the checks beyond it take, by
    the name of its first case there."""
    found = [(case.name, case.text) for case in (*cases.EXAMPLES, *cases.TAKEN, *cases.TAKEN_ALL_THE_SAME)]
    found += [(case.name, case.text) for case in cases.BEYOND if case.key is None]
    found += [(case.name, case.text) for case in cases.MEANINGS]
    found += [(f"{case.name}, the {which} one", text) for case in cases.CLASHES for which, text in (("new", case.new), ("other", case.other))]
    texts: dict[str, str] = {}
    for name, text in found:
        if text not in texts.values():
            texts[name] = text
    return texts


VALID = valid()


def said(data: object) -> object:
    """The data of a sync config without what says nothing: a table that holds nothing, and an attribute value
    mapping without rows."""
    if not isinstance(data, dict):
        return data
    held = {key: said(value) for key, value in data.items()}
    return {key: value for key, value in held.items() if value != {} and not (key in syncconfig.MAPPED and value == [])}


def creating(data: dict) -> dict:
    """The data of a sync config without what each new issue gets on a side on which the sync config creates no
    issue, which does nothing, so that setup asks no question for it: create_with of the side of GitHub where
    issues are selected on GitHub alone, and of the local side where they are selected locally alone. A parent
    issue to create is created on GitHub whatever is selected, with those labels, so there they stay."""
    root = "product" if "product" in data else "project"
    idle = {"github": "github", "local": "coduck" if "coduck" in data[root] else "files"}.get(data.get("sync", {}).get("select"))
    if idle == "github" and any(key in data[root]["github"] for key in syncconfig.PARENT_TO_CREATE):
        return data
    sides = {name: {key: value for key, value in side.items() if not (name == idle and key == "create_with")} for name, side in data[root].items()}
    return data | {root: sides}


def world_of(data: dict, isolated, sync: gs.Sync) -> None:
    """Makes what a sync config names on both sides: the products or the project in CoDuck, with the projects that
    its filter of CoDuck names, or the folder that the pattern of its files starts from, and on GitHub its
    repositories and its GitHub Project, or its parent issue, which has the title of the project in CoDuck, or
    the issue under which the sync creates one."""
    root = "product" if "product" in data else "project"
    sides = data[root]
    products = {PRODUCT: sf.product("Work")}
    projects = {}
    if "coduck" in sides and root == "product":
        products = {name: sf.product(name) for name in {sides["coduck"]["product"], sides["coduck"].get("create_in", sides["coduck"]["product"])}}
    elif "coduck" in sides:
        projects = {sides["coduck"]["project"]: sf.project("Launch", product=PRODUCT)}
    if "coduck" in sides:
        named = next(iter(sides["coduck"].get("filters", {}).get("projects", {}).values()), [])
        projects |= {name: sf.project(name, product=next(iter(products))) for name in named if name not in projects}
    if "coduck" not in sides:
        syncconfig.glob_root(syncconfig.expanded(sides["files"]["glob"], isolated.home)).mkdir(parents=True, exist_ok=True)
    sf.seed(isolated, {f"products/{name}.md": text for name, text in products.items()} | {f"projects/{name}.md": text for name, text in projects.items()})
    parent, above = sides["github"].get("parent"), sides["github"].get("create_parent_under")
    issue = parent or above
    for repo in {sides["github"].get("repo"), sides["github"].get("create_in"), sides["github"].get("create_parent_in"), issue and issue.rpartition("#")[0]} - {None}:
        sync.github.repo(repo)
    if issue is not None:
        with sync.github.changing() as hub:
            hub["repos"][issue.rpartition("#")[0]]["next"] = int(issue.rpartition("#")[2])
        assert sync.github.issue(issue.rpartition("#")[0], "Launch" if parent else "Roadmap") == issue
    elif "project" in sides["github"]:
        sync.github.project(sides["github"]["project"], "Launch")


@pytest.mark.parametrize("name", VALID)
def test_setup_builds_every_sync_config_that_the_schema_takes(sync, started, isolated, tmp_path, name):
    """For each sync config of tests/syncconfigcases.py that is taken, a user who pastes its address, picks where
    it lands and types the numbers of the lines that it sets gets a sync config with exactly its data, read with
    the word file: every key of a sync config is reached through a line of the summary, select, create_with and
    a parent issue to create among them. A table that holds nothing and a mapping without rows are not written,
    nor is what each new issue gets on a side on which the sync config creates none. The paths of the table lie
    in the home folder and the folder of the test. Each second sync config is built from GitHub, the others from
    this machine, and the other way in gives the same bytes; a project whose issue the sync creates has no
    address, so it is built from this machine both times."""
    text = VALID[name].replace(f"{cases.HOME}/", f"{isolated.home}/").replace("/srv/", f"{tmp_path}/srv/")
    data = tomllib.loads(text)
    world_of(data, isolated, sync)
    way = ("github", "local")[list(VALID).index(name) % 2]

    built = built_by(started(every=True), Robot(data, way))

    assert tomllib.loads(built) == said(creating(data))
    assert built == built_by(started(every=True), Robot(tomllib.loads(built), "local" if way == "github" else "github"))


# Rule 928: the forms of an address.

ISSUE, A_REPOSITORY, CARRIES = ("issue", EPIC, (), False, ()), ("repository", REPO, (), False, ()), ("repository", PUBLIC, ("confirmed",), False, ())
ADDRESSES = {
    EPIC: ISSUE,
    EPIC_PAGE: ISSUE,
    f"{EPIC_PAGE}#issuecomment-99": ISSUE,
    f"{EPIC_PAGE}?notification_referrer_id=NT_kw": ISSUE,
    f"github.com/{REPO}/issues/128/": ISSUE,
    REPO: A_REPOSITORY,
    f"https://github.com/{REPO}": A_REPOSITORY,
    f"https://github.com/{REPO}/": A_REPOSITORY,
    f"https://github.com/{REPO}/issues": A_REPOSITORY,
    f"https://github.com/{REPO}/issues?q=is%3Aissue": A_REPOSITORY,
    f"https://github.com/{PUBLIC}/labels/confirmed": CARRIES,
    f"https://github.com/{PUBLIC}/issues?q=is%3Aissue+label%3A%22confirmed%22": CARRIES,
    f"{PUBLIC} label:confirmed": CARRIES,
    f"https://github.com/{PUBLIC}/labels/help%20wanted": ("repository", PUBLIC, ("help wanted",), False, ()),
    f"https://github.com/{PUBLIC}/issues?q=is%3Aissue+is%3Aopen+label%3Abug+label%3Asearch+author%3Aada": ("repository", PUBLIC, ("bug", "search"), True, ("is:open", "author:ada")),
    f"https://github.com/{PUBLIC}/issues?q=label%3Abug%2Csearch": ("repository", PUBLIC, ("bug", "search"), False, ()),
    f'{PUBLIC} label:"help wanted" label:bug': ("repository", PUBLIC, ("help wanted", "bug"), True, ()),
    BOARD: ("project", BOARD, (), False, ()),
    "users/ada/projects/2": ("project", "users/ada/projects/2", (), False, ()),
    f"https://github.com/{BOARD}/views/1?layout=board": ("project", BOARD, (), False, ()),
    f"https://github.com/{REPO}/pull/131": ("pull", f"{REPO}#131", (), False, ()),
    "https://github.com/acme": ("owner", "acme", (), False, ()),
    "https://github.com/orgs/acme": ("owner", "acme", (), False, ()),
    "github.com/acme": ("owner", "acme", (), False, ()),
    "acme/": ("owner", "acme", (), False, ()),
}
# What setup says of a text that is none of the things that can be pasted, with the forms that can.
NO_ADDRESS = "That is no address on GitHub that setup knows. Paste an issue as OWNER/NAME#N, a repository as OWNER/NAME, a GitHub Project as orgs/NAME/projects/N, or the address of the page of one."
NO_ADDRESSES = {
    f"https://github.com/{REPO}/wiki": f"That is a page of the repository {REPO} that names no issues. Paste {REPO} itself, or one of its issues.",
    f"https://example.com/{REPO}": NO_ADDRESS,
    "hello": NO_ADDRESS,
    "acme": NO_ADDRESS,
    "the split view": NO_ADDRESS,
    "hello world": NO_ADDRESS,
    f"{REPO} now": "After an address only label:NAME is taken, and now is none.",
    f"{EPIC_PAGE} label:bug now": "After an address only label:NAME is taken, and now is none.",
    f"{EPIC} label:bug": "label:NAME narrows the issues of a repository, and that is none.",
    "https://github.com/": "That is GitHub itself. Paste an issue, a repository or a GitHub Project.",
}


@pytest.mark.parametrize("answer", ADDRESSES)
def test_an_address_says_what_to_sync(answer):
    """An issue is named as OWNER/NAME#N or by the address of its page, with whatever a browser adds; a repository
    as OWNER/NAME, by its page, by the page of a label, by a search of its issues, of which the labels are taken
    and the other words are named, or with label:NAME after it; a GitHub Project as orgs/NAME/projects/N or by its
    page. Labels that each stand in a word of their own are all asked for, as GitHub reads a search, and several
    in one word with commas any one. A pull request and an owner are read as what they are, which setup then
    says; an owner is named by its page or by its name with a slash after it."""
    found = syncsetup.named(answer)

    assert (found.kind, found.address, found.labels, found.every, found.left_out) == ADDRESSES[answer]


@pytest.mark.parametrize("answer", NO_ADDRESSES)
def test_a_text_that_is_no_address_gets_a_line_that_says_what_it_is(answer):
    """Anything that names no issue, no repository and no GitHub Project is not taken, in one line. A word alone,
    as hello, is no address and names no account: it gets the line for what is none of the things that can be
    pasted, which names the forms that can, and so do several words whose first is no address. The line for the
    words after an address is for words after what is one."""
    with pytest.raises(syncsetup.Again) as refused:
        syncsetup.named(answer)

    assert str(refused.value) == NO_ADDRESSES[answer]


def test_a_word_is_no_address_and_only_an_account_is_called_a_user_or_an_organization(sync, isolated, tmp_path):
    """A word that is no address, as hello, gets the line for what is none of the things that can be pasted, with
    the forms that can, and GitHub is asked nothing about it. That it is a user or an organization is said only
    of what names an account: its page, or its name with a slash after it."""
    design(isolated, sync)

    ran = piped(sync, tmp_path, ["hello", "acme/", "https://github.com/acme"])

    assert (ran.status, ran.err) == (1, STOPPED)
    same(
        ran.out,
        FIRST
        + "> hello\n"
        + "  not taken: That is no address on GitHub that setup knows. Paste an issue as\n  OWNER/NAME#N, a repository as OWNER/NAME, a GitHub Project as\n  orgs/NAME/projects/N, or the address of the page of one.\n"
        + "> acme/\n"
        + "  not taken: That is acme, a user or an organization. Paste one of its\n  repositories, as acme/NAME.\n"
        + "> https://github.com/acme\n"
        + "  not taken: That is acme, a user or an organization. Paste one of its\n  repositories, as acme/NAME.\n"
        + "> \n",
    )
    assert [one.op for one in sync.github.requests()] == ["user"]


def test_of_a_search_the_labels_are_taken_and_the_other_words_are_named(sync, isolated, tmp_path):
    """The address of a search of a repository's issues gives the repository and the labels of the search, each of
    which an issue must carry, and setup names the other words of the search, which it leaves out. The labels are
    written as the filter on GitHub, and one more search counts the issues that carry them."""
    design(isolated, sync)
    public_repository(sync)
    sync.github.issue(PUBLIC, "Both", labels=("confirmed", "search"))

    ran = piped(sync, tmp_path, [f"https://github.com/{PUBLIC}/issues?q=is%3Aissue+is%3Aopen+label%3Aconfirmed+label%3Asearch", "2", "file"])

    assert " ".join(ran.out.partition("Where do")[0].rpartition("> ")[2].split()) == (
        f"https://github.com/{PUBLIC}/issues?q=is%3Aissue+is%3Aopen+label%3Aconfirmed+label%3Asearch "
        f"Reading {PUBLIC} as {LOGIN} ... "
        f"ok: {PUBLIC}, public: 1 of its 6 issues carries the labels confirmed and search "
        "warning: Of that search only its labels are taken: is:open is left out. "
        f"warning: {PUBLIC} is public: anyone can read what a sync writes there."
    )
    assert config_in(ran.out) == CONFIRMED.replace('any = ["confirmed"]', 'all = ["confirmed", "search"]')
    assert [(one.op, one.query.get("q")) for one in sync.github.requests() if one.op == "count"] == [("count", f"repo:{PUBLIC} is:issue"), ("count", f'repo:{PUBLIC} is:issue label:"confirmed" label:"search"')]


# Rule 808: where it lands, and the return key.


def test_the_return_key_takes_the_marked_row_and_the_capital(sync, isolated, tmp_path):
    """A user who pastes a repository and then presses the return key alone gets what the tool holds: the only
    product, which the list names as the row that the return key takes, the summary as it stands, a yes at the
    last question, the name of the repository as the name, and no first sync run where that would create issues
    on GitHub. The sync config that is saved is the smallest one."""
    gs.seeded(isolated)
    sync.github.repo(REPO)

    ran = piped(sync, tmp_path, [REPO, "", "", ""])

    assert (ran.status, ran.err, kept("work")) == (0, "", WORK_CONFIG)
    assert f"Where do its issues go in CoDuck?  (a number, or Enter for 1)\n    1  the product {PRODUCT}    4 issues\n    2  a new product\n    3  a folder of Markdown files, outside CoDuck\n> \n  ok: the product {PRODUCT}\n" in ran.out
    assert line_of(ran.out, 3) == f"of GitHub every issue; of {PRODUCT} the 2 in todo or further (2 in inbox or proposed stay behind)"
    assert ran.out.endswith("Run it now? [y/N]\n> \n  Not run: no issue is synced yet.\n" + from_here("work", False))


def test_a_machine_without_products_is_offered_a_new_product(sync, isolated, tmp_path):
    """Where CoDuck holds no product, the issues of a repository can go to a new product or to a folder of files,
    and no row is marked. The new product is called as the repository by default, is made after the yes, as coduck
    product new makes one, and the first sync run, which is planned for a product that is not there yet, creates
    its issues there."""
    sf.seed(isolated, {})
    store = sf.state_path(isolated)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow")

    ran = piped(sync, tmp_path, [REPO, "1", "", "", ""])

    assert (ran.status, ran.err) == (0, "")
    assert "Where do its issues go in CoDuck?  (a number)\n    1  a new product\n    2  a folder of Markdown files, outside CoDuck\n> 1\nWhat is that software called? [work]\n> \n  ok: a new product \"work\"\n" in ran.out
    assert (line_of(ran.out, 2), line_of(ran.out, 3)) == ('a new product "work"', f"the 1 issue of {REPO}")
    assert "  The first sync run would create 1 issue in CoDuck and none on GitHub.\n" in ran.out
    assert ran.out.endswith(f"  ok: created the product {PRODUCT}\n  ok: saved the sync config work\n  The first sync run creates 1 issue in CoDuck and none on GitHub.\n" + RUN_NOW + f"> \n  Running the first sync run of work ...\n  ok: created 1 issue in CoDuck, in {PRODUCT}\n" + from_here("work", True))
    assert (kept("work"), sf.file_at(store, f"products/{PRODUCT}.md")) == (WORK_CONFIG, sf.product("work"))


def issue_file(title: str, state: str = "todo", labels: tuple[str, ...] = ()) -> str:
    """An issue file with its state and its labels in its header."""
    return sf.thing([("state", state), ("labels", list(labels))], title, None)


def folder_of_files(tmp_path: Path) -> Path:
    """A folder with two issue files and a file that is none."""
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold-accents.md").write_text(issue_file("Fold accents", labels=("search",)))
    (folder / "2-sort-by-date.md").write_text(issue_file("Sort by date", "in progress"))
    (folder / "README.md").write_text("# Read me\n")
    return folder


def test_a_state_repository_that_cannot_be_read_leaves_files_alone(sync, isolated, tmp_path):
    """Where the state repository cannot be read, as while the two screen names are equal, setup says why and goes
    on to a folder of files, which needs no state repository, from GitHub and from this machine alike. An issue,
    which becomes a project in CoDuck, is not taken then."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow")
    folder = folder_of_files(tmp_path)
    same_names = git_config({CLIUSER: "Eva", WEBUSER: "eva"})

    from_github = piped(sync, tmp_path, [f"{REPO}#1", REPO, str(folder), "n"], env=same_names)
    from_this_machine = piped(sync, tmp_path, ["", str(folder), REPO, "n"], env=same_names)

    assert (from_github.status, from_this_machine.status) == (0, 0)
    said = " ".join(from_github.out.split())
    assert "not taken: An issue becomes a project in CoDuck, and CoDuck cannot be read here (coduck.cliuser is Eva, the same name as coduck.webuser, eva: " in said
    assert "warning: CoDuck cannot be read here (coduck.cliuser is Eva, the same name as coduck.webuser, eva: " in said and "so the issues go to a folder of Markdown files. Which folder? Type its path, or a pattern as ~/work/issues/*.md." in said
    assert "so what is on this machine is a folder of Markdown files. Which folder?" in " ".join(from_this_machine.out.split())
    assert [line_of(ran.out, 2) for ran in (from_github, from_this_machine)] == [f"the files {folder}/*.md, 2 issue files"] * 2


# What setup shows of both sides, and the answers it does not take.


def test_setup_shows_the_files_of_a_folder_and_what_is_wrong_with_those_that_are_no_issue_files(sync, isolated, tmp_path):
    """For a folder of files setup shows how many files the pattern matches, how many of them are issue files, and
    each that is none with what is wrong with it. A folder that is not there is not taken, and the prompt comes
    again. The summary names the files as line 2, the path of a new file in line 4, and no comments among what is
    kept equal, since a file has no threads; a sync config for files is saved with the path of a new file."""
    sync.github.repo(REPO)
    folder = folder_of_files(tmp_path)

    ran = piped(sync, tmp_path, ["", str(tmp_path / "nowhere"), str(folder), REPO, "", "n"])

    assert (ran.status, ran.err) == (0, "")
    said = " ".join(ran.out.split())
    assert "warning: CoDuck holds no product yet, so what is on this machine is a folder of Markdown files. Which folder? Type its path, or a pattern as ~/work/issues/*.md." in said
    assert f"not taken: The folder that {tmp_path / 'nowhere'}/*.md starts from, {tmp_path / 'nowhere'}, does not exist, and a sync makes no folder." in said
    assert f"ok: {folder}/*.md: 3 files, 2 of them issue files No issue file: {folder / 'README.md'}: line 1: an issue file opens with a header: its fields between two lines of three hyphens Where on GitHub do its issues go? Paste the address of a repository or of a GitHub Project." in said
    assert line_of(ran.out, 3) == "all 2 issue files; of GitHub every issue"
    assert line_of(ran.out, 4) == f"created on both sides: a file as {folder}/{{number}}-{{slug}}.md for a new issue on GitHub, and on GitHub in {REPO} for a new file"
    assert line_of(ran.out, 5) == "title, text, state, labels, assignees, milestone" and line_of(ran.out, 7) == "GitHub is asked every 5 minutes"
    assert kept("work") == gs.files_config(folder) and ran.out.endswith(from_here("work", False, watch=False))


def test_setup_counts_the_issues_of_a_repository_and_reads_no_list_for_it(sync, started, isolated):
    """Rule 853: for a repository setup shows whether it is private and how many issues it holds, a pull request
    being none. The number comes from one search: at the question of where it lands setup read the login, the
    repository, its issue statuses and that number, and no list of issues."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow", labels=("bug", "search"))
    sync.github.issue(REPO, "Export to PDF", labels=("bug",))
    sync.github.pull_request(REPO)
    setup = started()

    said = setup.answers(("What do you want to sync?", REPO))
    block = setup.asked() or ""
    setup.stopped(True)

    assert said == [FIRST] and block.startswith(f"  Reading {REPO} as {LOGIN} ...\n  ok: {REPO}, private, 2 issues\n")
    assert [one.op for one in sync.github.requests()] == ["user", "repository", "statuses", "count"]


def test_the_lists_that_setup_reads_carry_the_rules(sync, started, isolated, tmp_path):
    """Rules 853 and 931: on a repository of more issues than a page takes, the first question sends the search
    for the number of its issues and no list of issues. The labels of the repository are read when the rule of a
    label is opened, of which setup shows ten and says how many more there are. The numbers of line 3 come from the
    plan of a first sync run, whose lists carry what the rules can pass: every list of issues that setup asks for
    carries the labels and the author of the rules, and none is sent twice."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    held = {3: (["search"], "ada"), 60: (["search"], LOGIN), 90: (["ui"], "ada"), 100: ([], "ada")} | {number: ([f"label-{number}"], LOGIN) for number in range(101, 113)}
    for number in range(1, 131):
        labels, author = held.get(number, ([], LOGIN))
        sync.github.issue(REPO, f"Issue {number}", labels=labels, author=author)
    sync.github.pull_request(REPO)
    setup = started(every=True)
    rules = [
        PICKED,
        ("Which issues? Now: every issue.", "3"),
        ("Which label?", "search, ui"),
        ("Where must an issue carry it?", "1"),
        ("Another rule for which issues?", "y"),
        ("Which issues? Now: on both sides those with the label search or ui.", "7"),
        ("Opened by whom on GitHub?", "ada"),
        ("Another rule for which issues?", ""),
    ]

    first = at_the_summary(setup)
    before = sync.github.requests()
    setup.type("3")
    said = setup.answers(*rules)
    block = setup.asked() or ""
    setup.type("n")
    ran = setup.closed()

    shown = ", ".join(["search", "ui", *(f"label-{number}" for number in range(101, 109))])
    assert f"  ok: {REPO}, private, 130 issues\n" in ran.out and line_of(first, 3) == f"of {PRODUCT} the 2 in todo or further (2 in inbox or proposed stay behind); all 130 issues of {REPO}, closed ones too"
    assert [one.op for one in before] == ["user", "repository", "statuses", "count", "issues", "issues"]
    assert f"in CoDuck search (1) on GitHub {shown}, and 4 more" in " ".join(said[2].split())
    assert " ".join(said[7].split()).startswith(f"ok: on GitHub: of {REPO} only those opened by ada come in")
    assert line_of(block, 3) == "on both sides those with the label search or ui: 1 in CoDuck, 1 of them in todo or further; 2 on GitHub; on GitHub only those opened by ada"
    assert "  The first sync run would create 1 issue on GitHub and 2 in CoDuck.\n" in block or "  The first sync run would create 2 issues in CoDuck and 1 on GitHub.\n" in block
    lists = [one for one in sync.github.requests()[len(before) :] if one.op == "issues"]
    assert [(one.query["labels"], one.query["creator"], "since" in one.query) for one in lists] == [("search", "ada", False), ("ui", "ada", False)]
    assert (ran.status, sent_twice(sync.github.requests()), len([one for one in sync.github.requests() if one.op == "count"])) == (0, [], 1)


def test_setup_gives_the_prompt_again_for_an_answer_it_cannot_read(sync, started, isolated, tmp_path):
    """An answer that setup cannot read gets one line of why and the prompt again, without the question: a number
    that is no row, no value where one is needed, a value in the form of TOML that does not read, a value named
    twice, which the checks of a sync config refuse, an answer to a question of yes or no that is neither, and at
    the last question a word that is no yes, no number of a line and not the word file. A no then writes
    nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    before = everything(isolated, sync, tmp_path)
    setup = started()
    at_the_summary(setup)
    setup.type("maybe")

    said = setup.answers(
        ("", "9"),
        ("", "3"),
        PICKED,
        ("Which issues?", "12"),
        ("", "3"),
        ("Which label?", ""),
        ("", '["search'),
        ("", "search, search"),
        ("", "search"),
        ("Where must an issue carry it?", ""),
        ("Another rule for which issues?", "perhaps"),
        ("", ""),
        ("Set it up? [Y/n]", "n"),
    )
    ran = setup.closed()

    refused = {0: "Answer yes or no, the number of a line from 1 to 7, or file.", 1: "Answer yes or no, the number of a line from 1 to 7, or file.", 4: "Type a number from 1 to 9."}
    refused |= {6: "Type a value, or none to take the rule out.", 7: 'That is no list and no string as TOML writes one, as ["a, b", "c"].', 8: 'That names "search" twice', 11: "Answer yes or no."}
    assert {at: " ".join(said[at].split()) for at in refused} == {at: f"not taken: {words}" for at, words in refused.items()}
    assert (ran.status, ran.err, ran.out.endswith(NOTHING)) == (0, "", True)
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []


def test_a_name_that_is_taken_gets_a_number_and_line_6_takes_another(sync, started, isolated, tmp_path):
    """The name is line 6 of the summary and no question: the name of the repository, with a number after it where
    a sync config has that name, retired or not. Line 6 takes another name: one that a sync config has and one of
    another form are not taken, with why, and the prompt comes again."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    gs.kept("work", WORK_CONFIG, "default")
    setup = started()

    first = at_the_summary(setup)
    setup.type("6")
    said = setup.answers(("6 Which name? [work-2]", "work"), ("", "Second"), ("", "second"), ("A copy of the sync config in a file?", ""), ("Set it up? [Y/n]", ""), ("Run it now?", "n"))
    ran = setup.closed()

    assert line_of(first, 6) == "work-2" and "  6* Name          second\n" in said[4]
    assert " ".join(said[1].split()) == "not taken: There is a sync config work already, and a sync config never changes."
    assert " ".join(said[2].split()) == "not taken: Second is no name of a sync config: a to z, digits and single hyphens, at most 40 characters."
    assert (ran.status, ran.err, sorted(registered())) == (0, "", ["second", "work"])


# The states: a status that no state stands for, and a state word of the files.

LINE_5 = (("5 Which values are kept equal?", ""), ("Leave any of them out?", ""), ("Keep relations between issues equal as well?", ""))
NO_OTHER_NAME = ("Has a label, assignee, milestone or state another name on GitHub?", "")
STANDS_FOR = "The status {} on GitHub stands for no state in CoDuck."


def test_a_status_that_no_state_stands_for_is_named_in_line_5_and_asked_about_there(sync, started, isolated, tmp_path):
    """A status that the owner of the repository made has no state in the built-in table. Line 5 of the summary
    names it from the start, and asks about it where it is opened: the seven states and none, which the return
    key takes. Setup writes a row for the state the user chose, and says what that row changed: paused, which the
    built-in table writes as Todo, is written as the status from then on. The line then names the row, and the
    status that got none still."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.add_status(REPO, "Blocked", "started")
    sync.github.add_status(REPO, "On hold", "started")
    setup = started(every=True)

    first = at_the_summary(setup)
    setup.type("5")
    said = setup.answers(*LINE_5, (STANDS_FOR.format("Blocked"), "paused"), (STANDS_FOR.format("On hold"), ""), NO_OTHER_NAME, LAST, ("Run it now?", "n"))
    ran = setup.closed()

    assert line_of(first, 5) == "title, text, state, labels, assignees, milestone, comments; no relations between issues; the status Blocked on GitHub stands for no state; the status On hold on GitHub stands for no state"
    assert "Which state means the same? (a number, or Enter for 8)" in " ".join(said[3].split()) and rows(said[3]) == ["inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled", "none: it stays without a state"]
    assert " ".join(said[4].split()).startswith('ok: the state "paused" is written as the status "Blocked" and the status "Blocked" arrives as the state "paused" The status On hold')
    assert not said[5].startswith("  ok:")
    assert line_of(said[6], 5) == "title, text, state, labels, assignees, milestone, comments; no relations between issues; the state paused is Blocked on GitHub; the status On hold on GitHub stands for no state"
    assert (ran.status, ran.err) == (0, "")
    assert kept("work") == gs.coduck_config(more='[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\n')


# How the built-in table of states carries each state and each issue status, by their names.
WRITTEN_AS = {"inbox": "Backlog", "proposed": "Draft", "todo": "Todo", "in progress": "In progress", "paused": "Todo", "complete": "Done", "cancelled": "Not planned"}
ARRIVES_AS = {"Draft": "proposed", "Backlog": "inbox", "Todo": "todo", "In progress": "in progress", "In review": "in progress", "Done": "complete", "Not planned": "cancelled", "Duplicate": "cancelled"}
ARRIVES = 'the status "{}" arrives as the state "{}"'
# For the answers to the questions about the statuses Blocked and On hold: the rows setup writes, the lines it says
# after each answer, and what is carried otherwise than the built-in table carries it.
STATUS_ROWS = {
    ("todo", ""): (
        ['local = ["todo", "paused"]\ngithub = ["Todo", "Blocked"]'],
        [ARRIVES.format("Blocked", "todo"), None],
        {},
        {"Blocked": "todo"},
    ),
    ("paused", "todo"): (
        ['local = "paused"\ngithub = "Blocked"', 'local = "todo"\ngithub = ["Todo", "On hold"]'],
        ['the state "paused" is written as the status "Blocked" and ' + ARRIVES.format("Blocked", "paused"), ARRIVES.format("On hold", "todo")],
        {"paused": "Blocked"},
        {"Blocked": "paused", "On hold": "todo"},
    ),
    ("todo", "paused"): (
        ['local = "todo"\ngithub = ["Todo", "Blocked"]', 'local = "paused"\ngithub = "On hold"'],
        [ARRIVES.format("Blocked", "todo"), 'the state "paused" is written as the status "On hold" and ' + ARRIVES.format("On hold", "paused")],
        {"paused": "On hold"},
        {"Blocked": "todo", "On hold": "paused"},
    ),
    ("in progress", "in progress"): (
        ['local = "in progress"\ngithub = ["In progress", "In review", "Blocked", "On hold"]'],
        [ARRIVES.format("Blocked", "in progress"), ARRIVES.format("On hold", "in progress")],
        {},
        {"Blocked": "in progress", "On hold": "in progress"},
    ),
    ("cancelled", "inbox"): (
        ['local = "cancelled"\ngithub = ["Not planned", "Duplicate", "Blocked"]', 'local = "inbox"\ngithub = ["Backlog", "On hold"]'],
        [ARRIVES.format("Blocked", "cancelled"), ARRIVES.format("On hold", "inbox")],
        {},
        {"Blocked": "cancelled", "On hold": "inbox"},
    ),
}


def carried(text: str) -> tuple[dict[str, str | None], dict[str, str | None]]:
    """How the sync config of the text carries a state in a repository with the eight issue statuses, Blocked and On
    hold, by their names: what each state is written as, and what each issue status arrives as."""
    names = [*syncvalues.STATUSES, "Blocked", "On hold"]
    found = syncvalues.value_map("state", syncconfig.checked(tomllib.loads(text), Path.home()).rows["state"], statuses=[syncvalues.Status(name, None, name, "") for name in names])
    return {state: found.github_of(state) for state in syncvalues.STATES}, {name: found.local_of(name) for name in names}


@pytest.mark.parametrize("answers", STATUS_ROWS)
def test_a_row_for_a_status_changes_how_no_other_value_is_carried(sync, started, isolated, tmp_path, answers):
    """A user who says which state a status of the owner means the same as gets a row by which that status arrives
    as that state, and by which every other value is carried as before: a state that is the first of its row of
    the built-in table keeps what it is written as, and so do the other values of that row. paused alone, which
    stands behind todo in its row, is written as the status from then on. setup says after each answer what the
    row changed, and nothing after an answer of none."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.add_status(REPO, "Blocked", "started")
    sync.github.add_status(REPO, "On hold", "started")
    written, told, writes_as, arrives = STATUS_ROWS[answers]
    setup = started()

    at_the_summary(setup)
    setup.type("5")
    said = setup.answers(*LINE_5, (STANDS_FOR.format("Blocked"), answers[0]), (STANDS_FOR.format("On hold"), answers[1]), NO_OTHER_NAME, LAST, ("Run it now?", "n"))
    ran = setup.closed()

    assert (ran.status, ran.err) == (0, "")
    text = kept("work")
    assert text == gs.coduck_config(more="\n\n".join(f"[[sync.value_mappings.state]]\n{row}" for row in written) + "\n")
    lines = [" ".join(block.partition("The status")[0].partition("Has a label")[0].split()) for block in said[4:6]]
    assert lines == ["" if line is None else f"ok: {line}" for line in told]
    assert carried(text) == (WRITTEN_AS | writes_as, ARRIVES_AS | {"Blocked": None, "On hold": None} | arrives)


def test_a_row_for_a_status_names_no_status_that_the_repository_lacks(sync, started, isolated, tmp_path):
    """The row that setup writes for a state that is the first of its row of the built-in table holds, of that row,
    the statuses that the repository has, since the checks of new refuse a row that names one it lacks."""
    gs.seeded(isolated)
    sync.github.repo(REPO, statuses=["Todo", "In review", "Done"])
    sync.github.add_status(REPO, "Blocked", "started")
    setup = started()

    at_the_summary(setup)
    setup.type("5")
    said = setup.answers(*LINE_5, (STANDS_FOR.format("Blocked"), "in progress"), NO_OTHER_NAME, LAST, ("Run it now?", "n"))
    ran = setup.closed()

    assert (ran.status, ran.err, "not taken" in said[5]) == (0, "", False)
    assert kept("work") == gs.coduck_config(more='[[sync.value_mappings.state]]\nlocal = "in progress"\ngithub = ["In review", "Blocked"]\n')


def words_of_files(tmp_path: Path, *states: str) -> tuple[Path, list[tuple[str, str]]]:
    """A folder with one issue file in each of the states; answers it with the answers of a user who starts from
    this machine, up to the address of the repository."""
    folder = tmp_path / "issues"
    folder.mkdir()
    for at, state in enumerate(states, 1):
        (folder / f"{at}-issue.md").write_text(issue_file(f"Issue {at}", state))
    return folder, [("What do you want to sync?", ""), ("Which folder?", str(folder)), ("Where on GitHub do its issues go?", REPO)]


HOLD = 'Your files hold the state "{}", which no status on GitHub stands for.'
STATE_ROWS = '[[sync.value_mappings.state]]\nlocal = "doing"\ngithub = "In progress"\n\n[[sync.value_mappings.state]]\nlocal = "done"\ngithub = "Done"\n'


def test_setup_asks_which_status_a_state_word_of_the_files_means(sync, started, isolated, tmp_path):
    """A state word of a folder of files that is none of the seven states is one that no status on GitHub stands
    for. setup asks about each before the summary, offers the statuses of the repository, writes a row for each
    that the user gave one, as a user writes it by hand, and says what that row changed, the states of the
    built-in table among it; a file with such a word counts as an issue file."""
    sync.github.repo(REPO)
    folder, start = words_of_files(tmp_path, "doing", "done")
    setup = started(every=True)

    said = setup.answers(*start, (HOLD.format("doing"), "In progress"), (HOLD.format("done"), "6"), LAST, ("Run it now?", "n"))
    ran = setup.closed()

    assert f"ok: {folder}/*.md: 2 files, 2 of them issue files Where on GitHub" in " ".join(said[2].split())
    assert rows(said[3]) == ["Draft", "Backlog", "Todo", "In progress", "In review", "Done", "Not planned", "Duplicate", NO_ISSUE_FILES] and "Which status means the same? (a number)" in " ".join(said[3].split())
    assert " ".join(said[4].split()).startswith('ok: the state "doing" is written as the status "In progress", the state "in progress" is written as the status "In review" and the status "In progress" arrives as the state "doing" Your files hold')
    assert " ".join(said[5].split()).startswith('ok: the state "done" is written as the status "Done", the state "complete" has no counterpart on GitHub and the status "Done" arrives as the state "done"')
    assert "the state doing is In progress on GitHub; the state done is Done on GitHub" in line_of(said[5], 5)
    assert (ran.status, ran.err, kept("work")) == (0, "", gs.files_config(folder, more=STATE_ROWS))


def test_a_state_word_of_the_files_is_asked_about_in_a_repository_without_statuses(sync, started, isolated, tmp_path):
    """A repository without issue statuses reads a row by what its status stands for there, so setup asks about
    each state word of the files there too: it offers the statuses of the built-in table, each with what an issue
    is in such a repository, and writes a row for the one chosen. The files in those states are then issue files
    of the sync config, for which the first sync run would create issues on GitHub."""
    sync.github.repo(REPO, statuses=False)
    folder, start = words_of_files(tmp_path, "doing", "done")
    setup = started()

    said = setup.answers(*start, (HOLD.format("doing"), "In progress"), (HOLD.format("done"), "Done"), LAST, ("Run it now?", "n"))
    ran = setup.closed()

    assert "Which status means the same? The repository has no statuses, so each stands for an issue that is open or closed. (a number)" in " ".join(said[3].split())
    assert rows(said[3]) == ["Draft open", "Backlog open", "Todo open", "In progress open", "In review open", "Done closed as completed", "Not planned closed as not planned", "Duplicate closed as not planned", NO_ISSUE_FILES]
    assert "\n    1  Draft          open\n" in said[3] and "\n    7  Not planned    closed as not planned\n" in said[3] and f"\n    9  {NO_ISSUE_FILES.removesuffix(' out')}\n       out\n" in said[3]
    assert " ".join(said[4].split()).startswith('ok: the state "doing" is written as an issue that is open Your files hold')
    assert " ".join(said[5].split()).startswith('ok: the state "done" is written as an issue that is closed as completed, the state "complete" has no counterpart on GitHub and an issue that is closed as completed arrives as the state "done"')
    assert "  The first sync run would create 2 issues on GitHub and none as files.\n" in said[5] and "not an issue file" not in said[5]
    assert (ran.status, ran.err, kept("work")) == (0, "", gs.files_config(folder, more=STATE_ROWS))


def test_a_state_word_of_the_files_has_no_default_and_none_leaves_its_files_out(sync, started, isolated, tmp_path):
    """The question about a state word of the files has no default, so the return key is not taken: without a row
    the word is no state the sync config knows, and the files in that state are no issue files. The row that
    writes none says so, and after it the summary names each such file below what the first sync run would
    create."""
    sync.github.repo(REPO)
    folder, start = words_of_files(tmp_path, "doing", "todo")
    setup = started()

    said = setup.answers(*start, (HOLD.format("doing"), ""), ("", "9"))
    last = setup.asked() or ""
    setup.type("file")
    printed = setup.asked() or ""
    setup.stopped(True)

    assert rows(said[3])[-1] == NO_ISSUE_FILES and "Enter" not in said[3]
    assert said[4] == "  not taken: Type a number from 1 to 9.\n"
    assert "  The first sync run would create 1 issue on GitHub and none as files.\n" in last
    assert f'\n  not an issue file: {folder / "1-issue.md"}: line 2: "doing" is no state the sync config knows; ' in last.replace("\n  the sync", " the sync") or f'not an issue file: {folder / "1-issue.md"}: line 2: "doing" is no state the sync config knows; ' in " ".join(last.split())
    assert question(last) == LAST[0] and config_in(printed) == gs.files_config(folder)


@pytest.mark.parametrize("statuses", [True, False])
def test_the_state_of_a_rule_on_github_is_asked_for_as_statuses(sync, started, isolated, tmp_path, statuses):
    """A rule of a state that is asked for on GitHub holds statuses, and a state of CoDuck named there would pass
    no issue on GitHub. So setup asks for the side first, names the statuses of the repository, or, for a
    repository without them, the words open and closed and the names of the built-in table; a name that is none
    of them, as a state of CoDuck, is not taken, and the prompt comes again. The summary counts the issues of the
    repository that pass."""
    gs.seeded(isolated)
    sync.github.repo(REPO, statuses=statuses)
    sync.github.issue(REPO, "Search is slow")
    sync.github.issue(REPO, "Export to PDF", status="Todo" if statuses else None, state="open" if statuses else "closed")
    sync.github.issue(REPO, "Tabs in code", status="Done" if statuses else None, state="closed")
    names = STATUSES.replace(" and ", " or ") if statuses else "open, closed, Draft, Backlog, Todo, In progress, In review, Done, Not planned or Duplicate"
    setup = started()

    at_the_summary(setup)
    setup.type("3")
    said = setup.answers(PICKED, ("Which issues?", "6"), ("Where must an issue carry it?", "2"), ("Which status on GitHub?", "todo"), ("", "Done"), ("Another rule for which issues?", ""))[1:]
    block = setup.asked() or ""
    setup.type("file")
    printed = setup.asked() or ""
    setup.stopped(True)

    assert " ".join(said[2].split()).endswith(f"Which status on GitHub? With commas for several: an issue passes with any one of them. {names}")
    assert " ".join(said[3].split()) == f'not taken: "todo" is none of {names.replace(" or ", " and ")}.'
    assert line_of(block, 3) == f"of {PRODUCT} the 2 in todo or further (2 in inbox or proposed stay behind); of {REPO} the {1 if statuses else 2} in the status Done"
    assert config_in(printed) == f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\n\n[product.github.filters]\nstate = ["Done"]\n'


def test_setup_gives_the_prompt_again_for_a_value_that_a_sync_config_cannot_hold(sync, started, isolated, tmp_path):
    """What is kept equal, a setting and another name of a value enter the sync config only where the checks of a
    sync config take them: a word that is no value a sync keeps equal, a relation that this version does not
    sync, a date that is none, a number of seconds below the least, a product that is not there, and a name of a
    state that is no state of CoDuck are not taken, each in a line in the words of its question, with no key of
    the file. The sync config holds what was taken alone."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started(every=True)

    at_the_summary(setup)
    setup.type("5 3 7 4")
    said = setup.answers(
        ("5 Which values are kept equal?", "title, author"),
        ("", "title, text"),
        ("Leave any of them out?", ""),
        ("Keep relations between issues equal as well?", "parents"),
        ("", ""),
        ("Has a label, assignee, milestone or state another name on GitHub?", "y"),
        ("Which kind of value?", "title"),
        ("", "state"),
        ("Its name in CoDuck?", "doing"),
        ("Its name on GitHub?", "In progress"),
        ("Another name?", ""),
        PICKED,
        ("Which issues?", "9"),
        ("Changed since which date?", "yesterday"),
        ("", "2026-01-31"),
        ("Another rule for which issues?", ""),
        ("7 How many seconds pass between two requests to GitHub for changes? [300]", "soon"),
        ("", "59"),
        ("", "60"),
        (f"Which login on GitHub is {REVIEWER}? [{LOGIN}, the login of gh]", ""),
        ("A text changed on both sides that merges by lines", "ask"),
        ("", ""),
        ("4 In which repository is a new issue on GitHub created?", ""),
        ("What does each new issue on GitHub get?", "bug, Bug"),
        ("", ""),
        ("Which product does a new issue in CoDuck get?", "9-nowhere"),
        ("", ""),
        CODUCK_GETS,
    )
    block = setup.asked() or ""
    setup.type("file")
    printed = setup.asked() or ""
    setup.stopped(True)

    refused = {1: '"author" is no value that a sync keeps equal: name any of title, text, state, labels, assignees, milestone, projects and comments.', 4: '"parents" is no relation between issues: name any of children and blocked-by.'}
    refused |= {7: "Name one of state, labels, assignees and milestone.", 10: '"doing" is no state of an issue in CoDuck, whose states are inbox, proposed, todo, paused, in progress, complete and cancelled', 14: 'That must be a date in quotes, as "2026-01-31": "yesterday"'}
    refused |= {17: "Type a whole number of seconds, 60 or more.", 18: "Type a whole number of seconds, 60 or more.", 21: "Answer auto or confirm.", 26: "there is no product 9-nowhere"}
    refused |= {24: f'"Bug" stands in the list as "bug" as well, {cases.SAME_VALUE}'}
    assert {at: " ".join(said[at].split()).partition(" Another name?")[0] for at in refused} == {at: f"not taken: {words}" for at, words in refused.items()}
    assert line_of(block, 3).endswith("; none that is on one side alone and was last changed before 2026-01-31") and line_of(block, 7).startswith("GitHub is asked every minute;")
    assert config_in(printed) == f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\npoll_interval = 60\n\n[sync]\nfields = ["title", "text"]\nsince = "2026-01-31"\n'


# Rule 929: a large selection, a second sync of the same thing, and the lines that open a side again.


def test_above_a_thousand_selected_issues_setup_asks_which_before_it_reads_them(sync, started, isolated, tmp_path):
    """Above the number of issues that setup reads without asking, a thousand, here three, which issues is asked
    before they are read: the rules of line 3, and all of them as the last row, with no row marked. Up to that
    answer setup read no list of issues; after a rule, the list that it reads carries the rule."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    for at in range(1, 6):
        sync.github.issue(REPO, f"Issue {at}", labels=("search",) if at == 1 else ())
    setup = started(code=SMALL)

    said = setup.answers(*FROM_GITHUB, (f"Which issues? {REPO} holds 5 that would be synced, and a sync reads each of", "2"), ("Which label?", "search"), ("Where must an issue carry it?", "2"))
    before = [one.op for one in sync.github.requests()]
    setup.answers(("Another rule for which issues?", ""))
    block = setup.asked() or ""
    setup.stopped(True)

    assert rows(said[2]) == ["only the open ones on GitHub", "only those with a label", "only those in a milestone", "only those assigned to someone", "only those in a state", "only those opened by someone on GitHub", "only those in a project or a GitHub Project", "only those changed since a date", "all 5"]
    assert "them. (a number)" in said[2] and before == ["user", "repository", "statuses", "count", "labels"]
    assert line_of(block, 3) == f"of {REPO} the 1 with the label search, closed ones too; of {PRODUCT} the 2 in todo or further (2 in inbox or proposed stay behind)"
    assert [one.query.get("labels") for one in sync.github.requests() if one.op == "issues"] == ["search"]


def test_a_sync_of_the_same_issue_is_named_and_setup_goes_on_as_its_replacement(sync, isolated, tmp_path):
    """Where a sync config syncs the issue that was pasted already, its project settles where the issue lands, in
    one line that names that sync config, and a warning says that setup goes on as its replacement. The name gets
    a number, line 6 says whose place it takes, and after the yes the sync config is saved in the place of the
    first one, which is retired, as coduck gh sync new -r does it."""
    design(isolated, sync)
    first = sync.run(tmp_path, "gh", "sync", "setup", EPIC, "-p", CLIENT, "-y")

    ran = piped(sync, tmp_path, [EPIC, "", "n"])

    assert (first.status, ran.status, ran.err) == (0, 0, "")
    assert " ".join(ran.out.partition("  What would be set up:")[0].rpartition("sub-issues\n")[2].split()) == (
        f"ok: the project {MADE}, about {CLIENT}, which {NAME} syncs with {EPIC} "
        f"warning: Setup goes on as the replacement of {NAME}: after your yes {NAME} is retired, and the new sync config goes on from where it read GitHub."
    )
    assert "Where does it go in CoDuck?" not in ran.out and line_of(ran.out, 6) == f"{NAME}-2, in the place of {NAME}"
    assert f"ok: saved the sync config {NAME}-2, in the place of {NAME}, which is retired The first sync run" in " ".join(ran.out.split())
    assert [(name, row["retired"] is not None, row["replaces"]) for name, row in sorted(registered().items())] == [(NAME, True, None), (f"{NAME}-2", False, NAME)]


@pytest.mark.parametrize("ran_first", [False, True], ids=["before its first sync run", "after its first sync run"])
def test_a_sync_that_creates_the_issue_of_the_same_project_is_named_and_setup_goes_on_as_its_replacement(sync, isolated, tmp_path, ran_first):
    """A sync config that creates the issue of a project syncs that project already, also while it names no issue:
    setup reads it as every command does, with the issue that the twin field of its project names. Before its
    first sync run, a new issue for the same project is the same thing, and setup goes on as the replacement of
    the sync config that creates one. After that run the project names the issue that was created: from this
    machine it goes there, and from GitHub the address of that issue settles where it lands, each as the
    replacement of that sync config. Line 1 judges it anew: an issue that is there is another thing, and a new
    issue after it the same thing again. After the yes the first one is retired, and no two sync configs pair
    the project."""
    design(isolated, sync)
    assert above(sync) == ABOVE
    first = sync.run(tmp_path, "gh", "sync", "setup", "-i", REWRITE, "-u", ABOVE, "-y")
    replaced = "warning: Setup goes on as the replacement of parser-rewrite, which {}: after your yes parser-rewrite is retired, and the new sync config goes on from where it read GitHub."

    if ran_first:
        assert sync.run(tmp_path, "gh", "sync", "run", "parser-rewrite", "-y").status == 0
        from_github = piped(sync, tmp_path, [NEW_EPIC, "n"])
        ran = piped(sync, tmp_path, ["", "4", "y", "n"])
        words = f"{REWRITE} is paired with {NEW_EPIC} already, so that is where it goes."
        said = replaced.format("syncs the two already")
    else:
        from_github = None
        at_line_1 = piped(sync, tmp_path, ["", "4", EPIC, "1", "2", ABOVE, "n"])
        ran = piped(sync, tmp_path, ["", "4", "2", ABOVE, "y", "n"])
        words = f'ok: {ABOVE} "Python client", open, 2 sub-issues'
        said = replaced.format(f"creates a new issue for {REWRITE} already")
        assert [line_of(part, 6) for part in at_line_1.out.split("> 1\n")] == ["parser-rewrite-2", "parser-rewrite-2, in the place of parser-rewrite"] and said in " ".join(at_line_1.out.split())

    before_the_summary = " ".join(ran.out.partition("  What would be set up:")[0].split())
    assert (first.status, ran.status, ran.err) == (0, 0, "")
    assert words in before_the_summary and said in before_the_summary.partition(words)[0 if not ran_first else 2]
    assert line_of(ran.out, 6) == "parser-rewrite-2, in the place of parser-rewrite"
    assert [(name, row["retired"] is not None, row["replaces"]) for name, row in sorted(registered().items())] == [("parser-rewrite", True, None), ("parser-rewrite-2", False, "parser-rewrite")]
    if from_github is not None:
        settled = f"ok: the project {REWRITE}, about {CLIENT}, which parser-rewrite syncs with {NEW_EPIC} warning: Setup goes on as the replacement of parser-rewrite: after your yes"
        assert (from_github.status, settled in " ".join(from_github.out.split()), "Where does it go in CoDuck?" in from_github.out) == (0, True, False)
        assert line_of(from_github.out, 6) == "parser-rewrite-2, in the place of parser-rewrite"


def test_a_refusal_that_names_no_line_stands_without_one_and_the_summary_sends_to_no_line(sync, isolated, tmp_path):
    """Rules 825 and 929: a refusal of the checks that is about no part of the sync config names no line of the
    summary. Here setup goes on as the replacement of a sync config whose sync run was cut before its create, so
    that it has an open step and is not retired while it has one: the refusal stands above the summary with no
    number of a line, and where what the first sync run would create stands else, with its links, one line says
    that the run cannot be planned until what is not taken above the summary is mended, and nothing of the lines
    above, since no line there holds what was refused. A yes while the refusal stands writes nothing and makes
    the summary anew, which says the same, and a no writes nothing."""
    design(isolated, sync)
    assert above(sync) == ABOVE
    first = sync.run(tmp_path, "gh", "sync", "setup", "-i", REWRITE, "-u", ABOVE, "-y")
    sync.github.cut("create", "before")
    cut = sync.run(tmp_path, "gh", "sync", "run", "parser-rewrite", "-y")
    before = everything(isolated, sync, tmp_path)

    ran = piped(sync, tmp_path, ["y", "n"], "-i", REWRITE, "-u", ABOVE, "-y")

    open_step = (
        "the sync config parser-rewrite has an open step, step 1, create-github of project:4-parser-rewrite, and is not retired while it has one: "
        "a sync run finishes it, and the open step of a retired sync config would hold its issue back from every other sync config for good; run coduck gh sync run parser-rewrite first"
    )
    block, again = ran.out.split(SET_UP + "> y\n")
    assert (first.status, cut.status, ran.status, ran.err) == (0, -signal.SIGKILL, 0, "")
    assert [f"not taken: {open_step} What would be set up:" in " ".join(one.split()) for one in (block, again)] == [True, True]
    assert block.endswith(OTHER + UNTIL_MENDED + UNDER) and again.endswith(OTHER + UNTIL_MENDED + UNDER + SET_UP + "> n\n" + NOTHING)
    assert (ran.out.count("not taken: line"), ran.out.count("the lines above"), ran.out.count("The first sync run"), "would create" in ran.out, "See them first" in ran.out) == (0, 0, 2, False, False)
    assert line_of(block, 6) == "parser-rewrite-2, in the place of parser-rewrite"
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []


def test_lines_1_and_2_open_the_two_sides_again_and_the_other_lines_keep_what_still_fits(sync, started, isolated, tmp_path):
    """Line 1 of the summary opens the question for the address again, where the return key keeps what it holds,
    and line 2 the list of where it lands. A rule of line 3 that both sides can still hold stays, the name follows
    the new repository, and what the first sync run would create is counted anew."""
    gs.seeded(isolated, products={PRODUCT: sf.product("Work"), "2-notes": sf.product("Notes")})
    sync.github.repo(REPO)
    sync.github.repo(DOCS)
    sync.github.issue(DOCS, "Say how to install", labels=("search",))
    setup = started()

    at_the_summary(setup, [("What do you want to sync?", REPO), ("Where do its issues go in CoDuck?", "1")])
    setup.type("3 1")
    said = setup.answers(
        PICKED,
        ("Which issues?", "3"),
        ("Which label?", "search"),
        ("Where must an issue carry it?", ""),
        ("Another rule for which issues?", ""),
        ("1 What do you want to sync? Paste its address on GitHub; Enter keeps", ""),
        ("Set it up? [Y/n]", "1 2"),
        ("1 What do you want to sync? Paste its address on GitHub; Enter keeps", DOCS),
        ("Where do its issues go in CoDuck?", "2"),
    )
    block = setup.asked() or ""
    setup.type("file")
    printed = setup.asked() or ""
    setup.stopped(True)

    assert line_of(said[6], 1) == f"the repository {REPO}, private, no issues yet" and "  1  On GitHub " in said[6] and "  3* Which issues " in said[6]
    assert rows(said[8]) == [f"the product {PRODUCT} 4 issues", "the product 2-notes no issues", "a new product", "a folder of Markdown files, outside CoDuck"]
    assert [line_of(block, at) for at in (1, 2, 6)] == [f"the repository {DOCS}, private, 1 issue", "the product 2-notes, no issues", "docs"]
    assert line_of(block, 3) == "on both sides those with the label search: none in CoDuck; 1 on GitHub"
    assert "  The first sync run would create 1 issue in CoDuck and none on GitHub.\n" in block
    assert config_in(printed) == f'format = 1\n\n[product.coduck]\nproduct = "2-notes"\n\n[product.github]\nrepo = "{DOCS}"\n\n[sync.filters]\nlabels = {{ any = ["search"] }}\n'


def test_another_address_at_line_1_keeps_the_rules_on_github_and_the_repository_of_line_4(sync, isolated, tmp_path):
    """After a change of line 1 the side of GitHub keeps what the user gave it at a line: a rule of line 3 that is
    asked for on GitHub and the repository of a new issue of line 4. Of its filter only the label that the
    address before carried goes, and the label of the new address is written in its place; what each new issue on
    GitHub gets follows it, since the user said nothing else at line 4."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(DOCS)
    rule = ["3", "", "7", "ada", ""]

    ran = piped(sync, tmp_path, [f"{REPO} label:search", "", *rule, "4", DOCS, "", "", "", "file", "1", f"{DOCS} label:bug", "file", "1", REPO, "file"])

    printed = [config_in(part) for part in ran.out.split("> file\n")[1:]]
    start = f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\n'
    assert (ran.status, ran.err) == (1, STOPPED)
    assert printed == [
        start + f'repo = "{REPO}"\ncreate_in = "{DOCS}"\ncreate_with = {{ labels = ["search"] }}\n\n[product.github.filters]\nlabels = {{ any = ["search"] }}\nauthor = ["ada"]\n',
        start + f'repo = "{DOCS}"\ncreate_in = "{DOCS}"\ncreate_with = {{ labels = ["bug"] }}\n\n[product.github.filters]\nlabels = {{ any = ["bug"] }}\nauthor = ["ada"]\n',
        start + f'repo = "{REPO}"\ncreate_in = "{DOCS}"\n\n[product.github.filters]\nauthor = ["ada"]\n',
    ]


def test_from_this_machine_line_1_takes_a_repository_or_a_github_project_for_the_same_files(sync, isolated, tmp_path):
    """From this machine with a folder of files, line 1 takes a repository and a GitHub Project alike, and neither
    ends setup: with a GitHub Project the files become those of a project sync, with the folder that a file moves
    to and the repository that holds most of its issues, and with a repository again those of a product sync,
    without that folder. The name follows the address, and the word file prints each sync config."""
    boards(isolated, sync)
    folder = folder_of_files(tmp_path)

    ran = piped(sync, tmp_path, ["", "4", str(folder), REPO, "1", BOARD, "file", "1", DOCS, "file"])

    printed = [config_in(part) for part in ran.out.split("> file\n")[1:]]
    assert (ran.status, ran.err) == (1, STOPPED)
    assert printed == [board_files_config(folder), gs.files_config(folder, DOCS)]
    assert [line_of(part, 6) for part in ran.out.split("> file\n")[:2]] == ["parser-rewrite", "docs"]
    assert ran.out.count("  What would be set up:\n") == 3 and "not taken" not in ran.out


def test_the_rule_of_a_project_asks_for_a_project_of_coduck_on_the_side_of_coduck(sync, isolated, tmp_path):
    """The rule of a project is asked for a side first, since the side says what it names: on GitHub a GitHub
    Project, and in CoDuck a project that CoDuck holds, whose open ones stand below the question. An address of
    a GitHub Project is no project of CoDuck and is not taken there; the words of a project name it. The line
    of the rule and line 3 of the summary count the issues on the board of that project, and the rule is written
    as the filter of CoDuck."""
    boards(isolated, sync)

    ran = piped(sync, tmp_path, ["", "1", REPO, "3", "", "8", "2", BOARD, "parser-rewrite", "", "file"])

    asked = ran.out.partition("> 8\n")[2].partition("Another rule")[0]
    assert (ran.status, ran.err) == (1, STOPPED)
    assert asked == (
        "Where must an issue carry it?  (a number, or Enter for 1)\n"
        f"    1  on GitHub: of {REPO} only those come in\n"
        f"    2  in CoDuck: of {PRODUCT} only those go out\n"
        "> 2\n"
        "In which project in CoDuck? With commas for several: an issue passes with any\n  one of them, or with every one where you start with all:\n"
        f"    {B_REWRITE} or {B_SITE}\n"
        f"> {BOARD}\n"
        f"  not taken: there is no project {BOARD}\n"
        "> parser-rewrite\n"
        f"  ok: in CoDuck: 3 of the 4 issues are in the project {B_REWRITE}, and\n  only those go out\n"
    )
    assert line_of(ran.out, 3) == f"of {PRODUCT} the 2 in the project {B_REWRITE} in todo or further (1 in inbox stays behind); all 3 issues of {REPO}, closed ones too"
    assert config_in(ran.out) == f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.coduck.filters]\nprojects = {{ any = ["{B_REWRITE}"] }}\n\n[product.github]\nrepo = "{REPO}"\n'


@pytest.mark.parametrize(
    ("title", "name"),
    [("Fold accents and other marks when searched", "fold-accents-and-other"), ("Supercalifragilisticexpialidocious rocks", "supercalifragilisticexpi")],
    ids=["cut at the last whole word", "a first word that is longer"],
)
def test_the_name_of_a_project_sync_is_the_words_of_its_title_within_24_characters(sync, isolated, tmp_path, title, name):
    """The name of a project sync is the words of the title of its project, cut at the last whole word within 24
    characters: the next word would make it longer. Where the first word alone is longer, the name is the first
    24 characters of that word. The sync config is saved under that name."""
    design(isolated, sync)
    sync.github.repo(TEAM)
    issue = sync.github.issue(TEAM, title)

    ran = sync.run(tmp_path, "gh", "sync", "setup", issue, "-p", CLIENT, "-y")

    assert (ran.status, ran.err) == (0, "")
    assert (line_of(ran.out, 6), sorted(registered())) == (name, [name])


def test_an_issue_without_sub_issues_becomes_a_project_with_an_empty_board(sync, isolated, tmp_path):
    """An issue without sub-issues is taken as any issue: it becomes a project with an empty board, whose new
    issues become its sub-issues. The line of what was read and line 3 say that it has none yet, the first sync
    run would create no issue on either side, which no link shows, and after the yes the project is made, the
    sync config is saved, and the first sync run, which the return key makes, says that it created none. An
    issue with one sub-issue says so in line 3."""
    store = design(isolated, sync)
    sync.github.repo(TEAM)
    alone, parent, child = (sync.github.issue(TEAM, title, body=BRIEF) for title in (TITLE, "Docs site", "Say how to install"))
    sync.github.sub_issue(parent, child)

    ran = piped(sync, tmp_path, ["2", "", ""], alone)
    one = piped(sync, tmp_path, ["n"], parent, "-p", CLIENT)

    short = f"#{alone.rpartition('#')[2]}"
    assert ran.err == ""
    same(
        ran.out,
        f"  Reading {alone} as {LOGIN} ...\n"
        + f'  ok: {alone} "{TITLE}", open, no sub-issues yet\n'
        + WHERE
        + "> 2\n"
        + f'  ok: a new project "{TITLE}", about {CLIENT}\n'
        + summary(
            f'  1  On GitHub     the issue {alone} "{TITLE}"\n',
            EPIC_LINES[1],
            f"  3  Which issues  the sub-issues of {short}, none yet\n",
            f"  4  New issues    created on both sides; one you put on the board goes to\n                   {TEAM}, under {short}, once it is in todo\n                   or further\n",
            KEPT_EQUAL + OF_THE_PROJECT.replace("#128 the title, the text\n                   and open or closed", f"{short} the title, the text and\n                   open or closed"),
            *EPIC_LINES[5:],
            run="  The first sync run would create no issue on either side.\n",
        )
        + SET_UP
        + "> \n"
        + f"  ok: created the project {MADE}, with the title and the text of {short}\n"
        + f"  ok: saved the sync config {NAME}\n"
        + "  The first sync run creates no issue on either side.\n"
        + RUN_NOW
        + "> \n"
        + f"  Running the first sync run of {NAME} ...\n"
        + "  ok: the first sync run created no issue: both sides were equal already\n"
        + from_here(NAME, True),
    )
    assert (ran.status, kept(NAME)) == (0, EPIC_CONFIG.replace(EPIC, alone))
    assert sf.file_at(store, f"projects/{MADE}.md") == sf.project(TITLE, product=CLIENT, twin=alone, text=BRIEF)
    assert (one.status, line_of(one.out, 3)) == (0, f"the sub-issues of #{parent.rpartition('#')[2]}, 1 so far")
    assert "  The first sync run would create 1 issue in CoDuck and none on GitHub.\n" in one.out and writes(sync.github) == []


def test_lines_4_and_7_open_where_a_new_issue_is_created_and_the_other_settings(sync, started, isolated, tmp_path):
    """Line 4 opens the repository of a new issue on GitHub, which is read and shown when it is typed, and the
    product of a new issue in CoDuck; line 7 the seconds between two requests, the login that the user's name
    stands for, and whether a text changed on both sides is merged or waits. The return key keeps a value, a typed
    value is written also where it says what holds without it, and none takes it out again."""
    gs.seeded(isolated, products={PRODUCT: sf.product("Work"), "2-notes": sf.product("Notes")})
    sync.github.repo(REPO)
    sync.github.repo(DOCS, private=False)
    setup = started()

    at_the_summary(setup)
    setup.type("4 7")
    said = setup.answers(
        ("4 In which repository is a new issue on GitHub created? Paste its address.", DOCS),
        GITHUB_GETS,
        (f"Which product does a new issue in CoDuck get? [{PRODUCT}]", "notes"),
        CODUCK_GETS,
        ("7 How many seconds pass between two requests to GitHub for changes? [300]", "300"),
        (f"Which login on GitHub is {REVIEWER}? [{LOGIN}, the login of gh]", "ada"),
        ("A text changed on both sides that merges by lines: auto writes the merge,", "confirm"),
    )
    block = setup.asked() or ""
    setup.type("file")
    printed = setup.asked() or ""
    setup.type("7")
    setup.answers(("7 How many seconds pass between two requests to GitHub for changes? [300]", "none"), (f"Which login on GitHub is {REVIEWER}? [ada]", ""), ("A text changed on both sides that merges by lines: auto writes the merge,", "none"))
    after = setup.asked() or ""
    setup.type("file")
    again = setup.asked() or ""
    setup.stopped(True)

    assert said[1].startswith(f"  Reading {DOCS} as {LOGIN} ...\n  ok: {DOCS}, public\n  warning: {DOCS} is public: anyone can read what a sync writes there.\n")
    assert line_of(block, 4) == f"created on both sides: in CoDuck in 2-notes, on GitHub in {DOCS}"
    assert line_of(block, 7) == f"GitHub is asked every 5 minutes; {REVIEWER} is ada there; a text changed on both sides waits for you"
    assert question(block) == "Set it up? [y/N]" and "  4* New issues " in block and "  7* Other " in block
    config = f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\ncreate_in = "2-notes"\n\n[product.github]\nrepo = "{REPO}"\ncreate_in = "{DOCS}"\nusername = "ada"\npoll_interval = 300\n\n[sync]\ntext_merge = "confirm"\n'
    assert config_in(printed) == config
    assert line_of(after, 7) == f"GitHub is asked every 5 minutes; {REVIEWER} is ada there"
    assert config_in(again) == config.replace("poll_interval = 300\n", "").replace('\n[sync]\ntext_merge = "confirm"\n', "")


# Rule 929: on which side issues are picked for the sync, what each new issue gets, and a new issue that the sync
# creates from a project: the three things that lines 1, 3 and 4 of the summary say and ask.

SIDES = (
    "3 Where are issues picked for the sync?  (a number, or Enter for {})\n"
    "    1  on both sides\n"
    f"    2  on GitHub alone: its issues come in, and none of {PRODUCT} goes out\n"
    f"    3  in CoDuck alone: its issues go out, and none of {REPO} comes in\n"
)
STAY_EQUAL = "those on both sides stay equal both ways"
ON_BOTH = f"created on both sides: in CoDuck in {PRODUCT}, on GitHub in {REPO}"
ONLY_IN_CODUCK = f"issues come in from GitHub and none is created there; {STAY_EQUAL}"
ONLY_ON_GITHUB = f"issues go out from CoDuck and none is created here; {STAY_EQUAL}"
OF_THE_PRODUCT = f"of {PRODUCT} the 2 in todo or further (2 in inbox or proposed stay behind)"
NONE_GOES_OUT = f"of {PRODUCT} none: an issue that is nowhere on GitHub stays in CoDuck"
NONE_COMES_IN = f"of {REPO} none: an issue that is not in CoDuck stays on GitHub"
PUBLIC_WARNING = "  warning: Public: what you change in such an issue, a comment too, anyone can\n  read.\n"
BOTH_CREATE = f"  warning: other and this sync both create issues on GitHub: a new issue of\n  {PRODUCT} goes to whichever of them runs first.\n"
EACH_GETS = "What does each new {} get? A label, or several with commas; none for nothing."
# Rule 929: what line 4 says of a new issue on GitHub that does not get a label by which issues are picked there.
STAYS_SYNCED = "; a new issue stays synced without {}"


def picks(setup: Setup, row: str) -> tuple[str, str, str]:
    """Opens line 3 of the summary, answers on which side issues are picked with the row and leaves the rules as
    they are; gives the question as it was asked, the summary that follows and the sync config that the word file
    prints then."""
    setup.type("3")
    asked = setup.answers(("3 Where are issues picked for the sync?", row), ("Which issues? Now: every issue.", ""))[0]
    block = setup.asked() or ""
    setup.type("file")
    return asked, block, config_in(setup.asked() or "")


@pytest.mark.parametrize("way", ["from a repository", "from this machine"])
def test_line_3_asks_on_which_side_issues_are_picked_and_lines_3_and_4_say_what_follows(sync, started, isolated, tmp_path, way):
    """The first question of line 3 is where issues are picked for the sync, with three rows and what holds as the
    marked row, which the return key keeps. A private repository starts on both sides, with no key. Picked on
    GitHub alone, select = "github": line 3 says that no issue of the product goes out, line 4 that issues are
    created only in CoDuck, and the first sync run would create none on GitHub. Picked in CoDuck alone, select =
    "local": line 3 names the local side first and says that no issue of the repository comes in, line 4 that
    issues are created only on GitHub, and the run would create none in CoDuck. The return key keeps what holds
    and writes nothing; a row that is named is written, also where it is the one that holds, so the number of
    both sides writes select = "both", which says what holds without it. Both ways in say and save the same."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow")
    setup = started()
    first = at_the_summary(setup, FROM_GITHUB if way == "from a repository" else FROM_THIS_MACHINE)
    setup.type("file")
    started_as = config_in(setup.asked() or "")

    unsaid, named = picks(setup, ""), picks(setup, "1")
    on_github, in_coduck, on_both, kept_so = picks(setup, "2"), picks(setup, "3"), picks(setup, "1"), picks(setup, "")
    setup.stopped(True)

    of_github = f"the 1 issue of {REPO}"
    assert (line_of(first, 3), line_of(first, 4), started_as) == (f"{of_github}; {OF_THE_PRODUCT}" if way == "from a repository" else f"{OF_THE_PRODUCT}; {of_github}", ON_BOTH, WORK_CONFIG)
    assert [(asked, found) for asked, _, found in (unsaid, named)] == [(SIDES.format(1), WORK_CONFIG), (SIDES.format(1), WORK_CONFIG + '\n[sync]\nselect = "both"\n')]
    assert [asked for asked, _, _ in (on_github, in_coduck, on_both, kept_so)] == [SIDES.format(at) for at in (1, 2, 3, 1)]
    assert (line_of(on_github[1], 3), line_of(on_github[1], 4)) == (f"{of_github}; {NONE_GOES_OUT}", f"only in CoDuck: {ONLY_IN_CODUCK}")
    assert "  The first sync run would create 1 issue in CoDuck and none on GitHub.\n" in on_github[1] and "  3* Which issues " in on_github[1] and "  4* New issues " in on_github[1]
    assert (line_of(in_coduck[1], 3), line_of(in_coduck[1], 4)) == (f"{OF_THE_PRODUCT}; {NONE_COMES_IN}", f"only on GitHub, in {REPO}: {ONLY_ON_GITHUB}")
    assert "  The first sync run would create 2 issues on GitHub and none in CoDuck.\n" in in_coduck[1]
    assert (line_of(on_both[1], 3), line_of(on_both[1], 4)) == (line_of(first, 3), ON_BOTH)
    assert [found for _, _, found in (on_github, in_coduck, on_both, kept_so)] == [WORK_CONFIG + f'\n[sync]\nselect = "{value}"\n' for value in ("github", "local", "both", "both")]


def test_no_issue_comes_into_a_new_project_whose_issues_are_picked_in_coduck_alone(sync, isolated, tmp_path):
    """For a project that is not made yet, setup counts what the first sync run would bring in from the
    sub-issues that it read at the address, since no look can read a board that is not there. Where issues are
    picked in CoDuck alone, none of them comes in: line 3 says so of the sub-issues, and the first sync run
    would create no issue on either side, where on both sides it would create one in CoDuck for each."""
    design(isolated, sync)

    ran = piped(sync, tmp_path, [EPIC, "2", "3", "3", "", "n"])

    first, _, picked = ran.out.partition("> 3\n")
    assert (ran.status, ran.err) == (0, "")
    assert (line_of(first, 3), "  The first sync run would create 12 issues in CoDuck and none on GitHub.\n" in first) == ("all 12 sub-issues of #128", True)
    assert line_of(picked, 3) == "of the sub-issues of #128 none: an issue that is not in CoDuck stays on GitHub"
    assert line_of(picked, 4) == f"only on GitHub, in {REPO}, under #128: issues go out from CoDuck and none is created here; {STAY_EQUAL}"
    assert "  The first sync run would create no issue on either side.\n" in picked and "12 issues" not in picked.partition("  What would be set up:")[2]


@pytest.mark.parametrize("way", ["from a repository", "from this machine"])
def test_a_public_repository_starts_as_picked_on_github_alone(sync, started, isolated, tmp_path, way):
    """A repository that is public starts as picked on GitHub alone, so that the sync creates no issue where
    anyone can read it: the sync config holds select = "github", line 4 says only in CoDuck with the reason, and
    the first sync run would create none on GitHub. The warning of a public repository and the capital N stay,
    since what the sync writes in its issues can be read by anyone. Line 3 marks that row, and a user who picks
    both sides there gets issues created on both, with the key written. Both ways in start the same."""
    gs.seeded(isolated)
    sync.github.repo(REPO, private=False)
    sync.github.issue(REPO, "Search is slow")
    setup = started()
    first = at_the_summary(setup, FROM_GITHUB if way == "from a repository" else FROM_THIS_MACHINE)
    setup.type("file")
    started_as = config_in(setup.asked() or "")

    asked, both, written = picks(setup, "1")
    setup.stopped(True)

    assert (line_of(first, 3), line_of(first, 4)) == (f"the 1 issue of {REPO}; {NONE_GOES_OUT}", f"only in CoDuck, since {REPO} is public: {ONLY_IN_CODUCK}")
    assert "  The first sync run would create 1 issue in CoDuck and none on GitHub.\n" in first and first.endswith(PUBLIC_WARNING + "Set it up? [y/N]\n")
    assert (started_as, asked, written) == (WORK_CONFIG + '\n[sync]\nselect = "github"\n', SIDES.format(2), WORK_CONFIG + '\n[sync]\nselect = "both"\n')
    assert line_of(both, 4) == ON_BOTH and "  The first sync run would create 1 issue in CoDuck and 2 on GitHub.\n" in both and both.endswith(PUBLIC_WARNING + "Set it up? [y/N]\n")


def test_an_issue_of_a_public_repository_starts_as_picked_on_both_sides(sync, isolated, tmp_path):
    """Only a repository that is pasted starts as picked on GitHub alone where it is public. An issue of a public
    repository becomes a project whose issues are picked on both sides, with no key: the warnings and the capital
    N say that the repository is public."""
    design(isolated, sync)
    sync.github.repo(PUBLIC, private=False)
    issue = sync.github.issue(PUBLIC, TITLE, body=BRIEF)

    ran = piped(sync, tmp_path, ["y", "n"], issue, "-i", REWRITE)

    assert (ran.status, ran.err, kept("parser-rewrite")) == (0, "", EPIC_CONFIG.replace(MADE, REWRITE).replace(EPIC, issue))
    assert f"  warning: {PUBLIC} is public: anyone can read what a sync writes there.\n" in ran.out and PUBLIC_WARNING + "Set it up? [y/N]\n> y\n" in ran.out
    assert line_of(ran.out, 4) == f"created on both sides; one you put on the board goes to {PUBLIC}, under #1, once it is in todo or further"


@pytest.mark.parametrize(("other", "public", "warned"), [("both", False, True), ("github", False, False), ("both", True, False)], ids=["both create issues on GitHub", "the other picks on GitHub alone", "this one starts on GitHub alone"])
def test_the_warning_of_a_second_sync_config_follows_where_issues_are_picked(sync, started, isolated, tmp_path, other, public, warned):
    """Two sync configs of a product that both create issues on GitHub send a new issue of the product to
    whichever runs first, which a warning says where the product is picked. It follows where issues are picked: it
    is not said where the other sync config picks issues on GitHub alone, nor where this one starts so, as for a
    public repository; there it comes once the user picks a side at line 3 on which this one creates issues on
    GitHub too."""
    gs.seeded(isolated)
    sync.github.repo(REPO, private=not public)
    sync.github.repo(DOCS)
    gs.kept("other", gs.coduck_config(repo=DOCS, more="" if other == "both" else '[sync]\nselect = "github"\n'), "default")
    setup = started()

    block = at_the_summary(setup, FROM_GITHUB)
    setup.type("3")
    said = setup.answers(("3 Where are issues picked for the sync?", "1" if public else "2"), ("Which issues? Now: every issue.", ""))
    setup.stopped()

    assert f"  ok: the product {PRODUCT}, which other syncs with {DOCS}\n" in block and (BOTH_CREATE in block) == warned
    assert (said[1].startswith(BOTH_CREATE), said[1].startswith("Which issues? Now: every issue.")) == (public, not public)


def test_the_warning_of_a_public_repository_follows_what_new_asks_agreement_for(sync, started, isolated, tmp_path):
    """The warning above the last question and its capital N are for the repository that coduck gh sync new asks
    the agreement for: the one in which the sync creates issues, and where issues are picked on GitHub alone, so
    that none is created there, the one whose issues are synced. So a public repository whose new issues go to a
    private one has neither, and has both again once issues are picked on GitHub alone."""
    gs.seeded(isolated)
    sync.github.repo(REPO, private=False)
    sync.github.repo(DOCS)
    setup = started()

    first = at_the_summary(setup, FROM_GITHUB)
    setup.type("3 4")
    setup.answers(("3 Where are issues picked for the sync?", "1"), ("Which issues? Now: every issue.", ""), ("4 In which repository is a new issue on GitHub created?", DOCS), GITHUB_GETS, ("Which product does a new issue in CoDuck get?", ""), CODUCK_GETS)
    elsewhere = setup.asked() or ""
    setup.type("3")
    setup.answers(("3 Where are issues picked for the sync?", "2"), ("Which issues? Now: every issue.", ""))
    again = setup.asked() or ""
    setup.stopped(True)

    assert first.endswith(PUBLIC_WARNING + "Set it up? [y/N]\n") and again.endswith(PUBLIC_WARNING + "Set it up? [y/N]\n")
    assert (question(elsewhere), "warning: Public" in elsewhere, line_of(elsewhere, 4)) == (SET_UP.strip(), False, f"created on both sides: in CoDuck in {PRODUCT}, on GitHub in {DOCS}")


def test_a_label_of_the_address_is_what_each_new_issue_on_github_gets(sync, started, isolated, tmp_path):
    """For a repository given with a label, that label is what each new issue on GitHub gets, create_with, which
    line 4 says and which its question holds as what the return key keeps; labels of which an issue must carry
    all are all given. Other labels are typed in its place, and none takes it out: then a new issue on GitHub
    carries the labels that its issue in CoDuck has, and line 4 says that the label of the address is not added
    to it, or, where the labels are not kept equal, that it comes without it. Where an issue passes with any one
    of several labels, none of them is every new issue's, and none is given. The first sync run creates the
    issues as line 4 said: each with the label of the address beside the labels of its issue in CoDuck."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started(REPO, "label:bug", "-p", PRODUCT)
    where = ("4 In which repository is a new issue on GitHub created?", "")
    product = ("Which product does a new issue in CoDuck get?", "")

    first = at_the_summary(setup, [])
    setup.type("4")
    asked = setup.answers(where, ("What does each new issue on GitHub get?", "triage, bug"), product, CODUCK_GETS)
    other = setup.asked() or ""
    setup.type("file")
    printed = setup.asked() or ""
    setup.type("4")
    again = setup.answers(where, ("What does each new issue on GitHub get?", "none"), product, CODUCK_GETS)
    without = setup.asked() or ""
    setup.type("file")
    taken_out = setup.asked() or ""
    setup.type("5")
    setup.answers(("5 Which values are kept equal?", ""), ("Leave any of them out?", "labels"), ("Keep relations between issues equal as well?", ""), NO_OTHER_NAME)
    left_out = setup.asked() or ""
    setup.stopped(True)
    several = piped(sync, tmp_path, ["n"], REPO, "label:bug", "label:ui", "-p", PRODUCT)
    any_one = piped(sync, tmp_path, ["file"], REPO, "label:bug,ui", "-p", PRODUCT)
    ran = piped(sync, tmp_path, ["", "y"], REPO, "label:bug", "-p", PRODUCT)

    each = f"created on both sides: in CoDuck in {PRODUCT}; on GitHub in {REPO}, each with the"
    start = f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\n'
    labels = '\n[product.github.filters]\nlabels = {{ {} = ["bug"{}] }}\n'
    assert line_of(first, 4) == f"{each} label bug"
    assert [" ".join(one[1].split()) for one in (asked, again)] == [f"{EACH_GETS.format('issue on GitHub')} [{held}]" for held in ("bug", "triage, bug")]
    assert (line_of(other, 4), config_in(printed)) == (f"{each} labels triage and bug", start + 'create_with = { labels = ["triage", "bug"] }\n' + labels.format("any", ""))
    assert (line_of(without, 4), config_in(taken_out)) == (f"{ON_BOTH}, with the labels it has in CoDuck; bug is not added{STAYS_SYNCED.format('it')}", start + labels.format("any", ""))
    assert line_of(left_out, 4) == f"{ON_BOTH}, without the label bug{STAYS_SYNCED.format('it')}"
    assert line_of(several.out, 4) == f"{each} labels bug and ui"
    assert (line_of(any_one.out, 4), config_in(any_one.out)) == (f"{ON_BOTH}, with the labels it has in CoDuck; bug and ui are not added{STAYS_SYNCED.format('them')}", start + labels.format("any", ', "ui"'))
    assert (ran.status, ran.err, f"  ok: created 2 issues on GitHub, in {REPO}, each with the label bug\n" in ran.out) == (0, "", True)
    assert sorted((issue["title"], sorted(issue["labels"])) for issue in sync.github.holds()["issues"].values()) == [("Fold accents", ["bug"]), ("Sort by date", ["bug", "search"])]


def test_line_4_and_the_address_say_that_a_new_issue_on_github_lacks_a_label_that_issues_are_picked_by(sync, isolated, tmp_path):
    """Rule 929: where the filter on GitHub asks for a label that a new issue on GitHub does not get, since line 4
    gives it another label or none, such an issue stays synced as a pair and is not among the issues that the
    address under the summary shows. Line 4 says so in one clause, which names the label where the line did not
    name it yet, and a line under that address says that it does not show the issues that the sync creates there
    without the label. Neither is said where each new issue gets the label. Of labels of which an issue must carry
    all, those that a new issue does not get are named."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow", labels=["bug", "ui"])

    ran = piped(sync, tmp_path, ["file", "4", "", "triage", "", "", "file", "4", "", "none", "", "", "file"], REPO, "label:bug", "-p", PRODUCT)
    all_of = piped(sync, tmp_path, ["4", "", "bug", "", "", "n"], REPO, "label:bug", "label:ui", "-p", PRODUCT)

    given, other, none = ran.out.split("> file\n")[:3]
    each = f"created on both sides: in CoDuck in {PRODUCT}; on GitHub in {REPO}, each with the label"
    search = f"https://github.com/{REPO}/issues?q=is%3Aissue+label%3A%22bug%22"
    page = listed("product", PRODUCT)
    not_shown = "(the first does not show the issues that the sync creates there without {})"
    assert (ran.status, ran.err, all_of.status, all_of.err) == (1, STOPPED, 0, "")
    assert (line_of(given, 4), links_of(given)) == (f"{each} bug", [search, page])
    assert line_of(other, 4) == f"{each} triage{STAYS_SYNCED.format('the label bug, by which issues are picked there')}"
    assert " ".join(links_of(other)) == " ".join([search, not_shown.format("the label bug"), page])
    assert line_of(none, 4) == f"{ON_BOTH}, with the labels it has in CoDuck; bug is not added{STAYS_SYNCED.format('it')}"
    assert " ".join(links_of(none)) == " ".join([search, not_shown.format("the label bug"), page])
    assert line_of(all_of.out, 4) == f"{each} bug{STAYS_SYNCED.format('the label ui, by which issues are picked there')}"
    assert " ".join(links_of(all_of.out)) == " ".join([f"{search}+label%3A%22ui%22", not_shown.format("the label ui"), page])
    assert max(len(line) for one in (ran, all_of) for line in one.out.splitlines() if "://" not in line) <= 78


def test_the_label_of_the_address_is_given_only_while_the_filter_on_github_holds_it_as_the_address_wrote_it(sync, isolated, tmp_path):
    """The label of the address is what each new issue on GitHub gets because every issue that the address selects
    carries it. Once line 3 gives the filter on GitHub another label, or takes its rule of labels out, that reason
    is gone: no new issue gets the label of the address, the sync config holds no create_with, and line 4 says of
    the label that the filter names now that it is not added. A rule on GitHub that names the label of the address
    again brings it back. What setup gave without a question stands in the way of nothing that the user says: a
    rule of both sides for the label of the address is taken, and the label is given no more."""
    gs.seeded(isolated)
    sync.github.repo(REPO)

    def rule(value: str, side: str) -> list[str]:
        return ["3", "", "3", value, side, ""]

    ran = piped(sync, tmp_path, ["file", *rule("ui", "2"), "file", "3", "", "3", "none", "", "file", *rule("bug", "2"), "file", *rule("bug", "1"), "file"], REPO, "label:bug", "-p", PRODUCT)

    parts = ran.out.split("> file\n")
    start = f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\n'
    on_github = '\n[product.github.filters]\nlabels = {{ any = ["{}"] }}\n'
    given = start + 'create_with = { labels = ["bug"] }\n' + on_github.format("bug")
    each = f"created on both sides: in CoDuck in {PRODUCT}; on GitHub in {REPO}, each with the label bug"
    not_added = f"{ON_BOTH}, with the labels it has in CoDuck; {{}} is not added{STAYS_SYNCED.format('it')}"
    assert (ran.status, ran.err, "not taken" in ran.out) == (1, STOPPED, False)
    assert [line_of(part, 4) for part in parts[:-1]] == [each, not_added.format("ui"), ON_BOTH, each, not_added.format("bug")]
    assert [config_in(part) for part in parts[1:]] == [given, start + on_github.format("ui"), start, given, start + on_github.format("bug") + '\n[sync.filters]\nlabels = { any = ["bug"] }\n']
    assert ["  4* New issues " in part for part in parts[1:-1]] == [True] * 4


AT_ODDS = 'the sync config other is of the same local issue store and maps a value differently: labels: "{}" on GitHub is a label of create_with in one of the two, which no merge carries, and {} of the other names it; two sync configs of one local issue store map every value alike'


def test_a_label_of_the_address_that_another_sync_config_gives_a_counterpart_is_not_given(sync, isolated, tmp_path):
    """A label of create_with is out of the merge of labels for every sync config of the local issue store, so the
    checks refuse a sync config that names one to which another sync config of the store gives a counterpart, as
    by its filter of both sides. Setup gives no label without a question that the checks would refuse: the label
    of the address is then not given, no refusal stands above the summary, and line 4 says that the label is not
    added. A user who types it at line 4 all the same gets the refusal of the checks with the number of line 4,
    which holds what was refused."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    gs.kept("other", gs.coduck_config(repo=DOCS, more='[sync.filters]\nlabels = { any = ["Python"] }\n'), "default")

    ran = piped(sync, tmp_path, ["file", "4", "", "Python", "", "", "file"], REPO, "label:Python", "-p", PRODUCT)

    first, typed_it, _ = ran.out.split("> file\n")
    start = f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\n'
    rule = '\n[product.github.filters]\nlabels = { any = ["Python"] }\n'
    assert (ran.status, ran.err, "not taken" in first) == (1, STOPPED, False)
    assert (line_of(first, 4), config_in(typed_it)) == (f"{ON_BOTH}, with the labels it has in CoDuck; Python is not added{STAYS_SYNCED.format('it')}", start + rule)
    assert f"not taken: line 4: {AT_ODDS.format('Python', 'the filter of both sides')} What would be set up:" in " ".join(typed_it.split())
    assert config_in(ran.out) == start + 'create_with = { labels = ["Python"] }\n' + rule


@pytest.mark.parametrize(("what", "line"), [("a rule of both sides", 3), ("a row of the labels", 5)])
def test_a_refusal_for_a_label_that_another_sync_config_gives_each_new_issue_names_the_line_that_holds_it(sync, isolated, tmp_path, what, line):
    """Where another sync config of the local issue store gives each new issue a label, this one may give that
    label no counterpart. The refusal of the checks stands above the summary with the number of the line that
    holds what this sync config says of the label: line 3 for a rule of both sides that names it, and line 5 for
    a row of the labels that names it on that side, here one that maps no value otherwise than the other sync
    config does, since it gives the label its own name in another case."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    gs.kept("other", gs.coduck_config(repo=DOCS) + 'create_with = { labels = ["bug"] }\n', "default")
    answers = {3: ["3", "", "3", "bug", "1", ""], 5: ["5", "", "", "", "y", "label", "Bug", "bug", ""]}[line]
    how = {3: "the filter of both sides", 5: "a row of sync.value_mappings.labels"}[line]

    ran = piped(sync, tmp_path, [*answers, "n"], REPO, "-p", PRODUCT)

    first, _, changed = ran.out.partition(f"> {line}\n")
    assert (ran.status, ran.err, "not taken" in first) == (0, "", False)
    assert f"not taken: line {line}: {AT_ODDS.format('bug', how)} What would be set up:" in " ".join(changed.split())


def test_line_5_names_the_labels_that_no_sync_of_the_store_carries_to_the_other_side(sync, isolated, tmp_path):
    """A label that a sync config gives each new issue is out of the merge of labels for every sync config of its
    local issue store, whatever product each is of. Line 5, which names the labels among what is kept equal,
    says so of each such label: of one that this sync config gives, and of one that another sync config of the
    store gives, by the name of that sync config. What it says is what a sync run does: after setup gave each new
    issue of one product the label Python, a sync run of the sync config of another product no longer brings a
    label Python in from GitHub."""
    store = design(isolated, sync)
    engine = "acme/engine"
    sync.github.repo(engine)
    sync.github.repo(DOCS)
    sync.registered("engine", gs.coduck_config(product=ENGINE, repo=engine))
    assert sync.run(tmp_path, "gh", "sync", "run", "engine", "-y").status == 0
    twin = f"{engine}#1"
    sync.github.edit(twin, labels=["perf"])
    assert sync.run(tmp_path, "gh", "sync", "run", "engine", "-y").status == 0
    before = sf.file_at(store, "issues/5-parse-faster.md")

    own = piped(sync, tmp_path, ["y", "n"], REPO, "label:Python", "-p", CLIENT)
    other = piped(sync, tmp_path, ["n"], DOCS, "-p", MANUAL)
    sync.github.edit(twin, labels=["perf", "Python"])
    ran = sync.run(tmp_path, "gh", "sync", "run", "engine", "-y")

    kept_equal = "title, text, state, labels, assignees, milestone, comments; not the label Python, which {}: no sync of this CoDuck carries it to the other side; no relations between issues"
    assert (own.status, other.status, ran.status, f"twin: {twin}\n" in before, "labels:\n  - perf\n" in before) == (0, 0, 0, True, True)
    assert (line_of(own.out, 5), line_of(other.out, 5)) == (kept_equal.format("each new issue on GitHub gets"), kept_equal.format("work-python gives each new issue on GitHub"))
    assert sf.file_at(store, "issues/5-parse-faster.md") == before


@pytest.mark.parametrize("what", ["a product", "a project", "files"])
def test_line_4_asks_what_each_new_issue_gets_on_each_side(sync, isolated, tmp_path, what):
    """Line 4 asks what each new issue gets for each side on which the sync config creates issues, after where it
    is created there: on GitHub, and in CoDuck or for a new file. A label that is typed is written as create_with
    of that side, and line 4 says it of each side; line 5 says of both that no sync of the local issue store
    carries them to the other side."""
    design(isolated, sync)
    folder = folder_of_files(tmp_path)
    args = {"a product": (REPO, "-p", CLIENT), "a project": (EPIC, "-i", REWRITE), "files": (REPO, "-f", folder)}[what]
    local = {"a product": ["Which product does a new issue in CoDuck get", "What does each new issue in CoDuck get"], "a project": ["What does each new issue in CoDuck get"], "files": ["Where is the file of a new issue made", "What does each new file get"]}[what]

    ran = piped(sync, tmp_path, ["4", "", "Python", *[""] * (len(local) - 1), "from-github", "file"], *args)

    asked = [line.partition("?")[0] for line in ran.out.rpartition("> 4\n")[2].splitlines() if line and not line.startswith((" ", ">"))]
    said = {
        "a product": f"created on both sides: in CoDuck in {CLIENT}, each with the label from-github; on GitHub in {REPO}, each with the label Python",
        "a project": f"created on both sides; one you put on the board goes to {REPO}, under #128, once it is in todo or further, each with the label Python; one that comes in from GitHub gets the label from-github",
        "files": f"created on both sides: a file as {folder}/{{number}}-{{slug}}.md for a new issue on GitHub, each with the label from-github; on GitHub in {REPO} for a new file, each with the label Python",
    }[what]
    found = syncconfig.checked(syncconfig.parsed(config_in(ran.out)), isolated.home)
    assert (ran.status, ran.err) == (1, STOPPED)
    assert asked == ["4 In which repository is a new issue on GitHub created", "What does each new issue on GitHub get", *local, "Set it up", "Set it up"]
    assert (line_of(ran.out, 4), dict(found.create_with)) == (said, {"github": ("Python",), "local": ("from-github",)})
    here, store = ("file", "these files") if what == "files" else ("issue in CoDuck", "this CoDuck")
    assert f"; not the label Python, which each new issue on GitHub gets, nor the label from-github, which each new {here} gets: no sync of {store} carries them to the other side" in line_of(ran.out, 5)
    assert 'create_with = { labels = ["from-github"] }\n\n[' in config_in(ran.out) and config_in(ran.out).endswith('create_with = { labels = ["Python"] }\n')


def test_line_4_asks_nothing_for_a_side_on_which_the_sync_creates_no_issue(sync, started, isolated, tmp_path):
    """Where issues are picked on one side alone, the sync config creates no issue on that side: line 4 asks
    nothing for it, neither where a new issue is created nor what it gets, and no create_with is written there,
    the label of the address among it. Line 4 says what each new issue of the other side gets. Once issues are
    picked on both sides again, each side holds what it was given: on GitHub the label of the address, and in
    CoDuck the label that the user typed."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started(REPO, "label:bug", "-p", PRODUCT)
    rules = ("Which issues? Now: on GitHub those with the label bug.", "")

    at_the_summary(setup, [])
    setup.type("3 4")
    setup.answers(("3 Where are issues picked for the sync?", "2"), rules, (f"4 Which product does a new issue in CoDuck get? [{PRODUCT}]", ""), ("What does each new issue in CoDuck get?", "from-github"))
    on_github = setup.asked() or ""
    setup.type("file")
    first = config_in(setup.asked() or "")
    setup.type("3 4")
    asked = setup.answers(("3 Where are issues picked for the sync?", "3"), rules, ("4 In which repository is a new issue on GitHub created? Paste its address.", ""), ("What does each new issue on GitHub get?", ""))
    in_coduck = setup.asked() or ""
    setup.type("file")
    second = config_in(setup.asked() or "")
    third = picks_with_rules(setup, "1", rules)
    setup.stopped(True)

    local, github = f'[product.coduck]\nproduct = "{PRODUCT}"\n', f'[product.github]\nrepo = "{REPO}"\n'
    gets, rule = 'create_with = {{ labels = ["{}"] }}\n', '\n[product.github.filters]\nlabels = { any = ["bug"] }\n'
    assert line_of(on_github, 4) == f"only in CoDuck, each with the label from-github: {ONLY_IN_CODUCK}"
    assert first == f"format = 1\n\n{local}{gets.format('from-github')}\n{github}{rule}" + '\n[sync]\nselect = "github"\n'
    assert " ".join(asked[3].split()) == f"{EACH_GETS.format('issue on GitHub')} [bug]" and question(in_coduck) == SET_UP.strip()
    assert line_of(in_coduck, 4) == f"only on GitHub, in {REPO}, each with the label bug: {ONLY_ON_GITHUB}"
    assert second == f"format = 1\n\n{local}\n{github}{gets.format('bug')}{rule}" + '\n[sync]\nselect = "local"\n'
    assert third == f"format = 1\n\n{local}{gets.format('from-github')}\n{github}{gets.format('bug')}{rule}" + '\n[sync]\nselect = "both"\n'


def test_what_was_picked_at_line_3_and_said_at_line_4_stays_with_another_address(sync, isolated, tmp_path):
    """On which side issues are picked and what each new issue gets are the user's once they were said at lines 3
    and 4: with another address at line 1 they stay, where the label of the address before goes from the filter
    on GitHub. A side is said by naming its row, also where it is the row that holds: a user who types the number
    of GitHub alone for a public repository, which starts so, keeps it with a private repository at line 1. Until
    then they follow the address: a private repository that takes the place of a public one is picked on both
    sides, with no select, and its label is what each new issue on GitHub gets; the return key at line 3 says
    nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO, private=False)
    sync.github.repo(DOCS)
    another = ["1", f"{DOCS} label:ui", "file"]

    said = piped(sync, tmp_path, [f"{REPO} label:bug", "", "3 4", "1", "", "", "triage", "", "", "file", *another])
    unsaid = piped(sync, tmp_path, [f"{REPO} label:bug", "", "file", *another])
    named_as_it_was = piped(sync, tmp_path, [f"{REPO} label:bug", "", "3", "2", "", "file", *another])
    kept_as_it_was = piped(sync, tmp_path, [f"{REPO} label:bug", "", "3", "", "", "file", *another])

    config = 'format = 1\n\n[product.coduck]\nproduct = "' + PRODUCT + '"\n\n[product.github]\nrepo = "{}"\n{}\n[product.github.filters]\nlabels = {{ any = ["{}"] }}\n{}'
    triage, both, on_github = 'create_with = { labels = ["triage"] }\n', '\n[sync]\nselect = "both"\n', '\n[sync]\nselect = "github"\n'
    assert [(ran.status, ran.err) for ran in (said, unsaid, named_as_it_was, kept_as_it_was)] == [(1, STOPPED)] * 4
    assert [config_in(part) for part in said.out.split("> file\n")[1:]] == [config.format(REPO, triage, "bug", both), config.format(DOCS, triage, "ui", both)]
    followed = [config.format(REPO, "", "bug", on_github), config.format(DOCS, 'create_with = { labels = ["ui"] }\n', "ui", "")]
    assert [config_in(part) for part in unsaid.out.split("> file\n")[1:]] == followed == [config_in(part) for part in kept_as_it_was.out.split("> file\n")[1:]]
    assert [config_in(part) for part in named_as_it_was.out.split("> file\n")[1:]] == [config.format(REPO, "", "bug", on_github), config.format(DOCS, "", "ui", on_github)]


def test_a_label_that_a_row_gives_another_name_on_github_is_not_what_a_new_issue_gets(sync, isolated, tmp_path):
    """A label that each new issue on GitHub gets has no counterpart, and a row of line 5 that names it on GitHub
    would give it one. What setup gave without a question gives way to what the user says: where the row was
    there first, the label of an address that comes after it is not given to a new issue, and where the label
    was given first, a row that names it is taken and the label is given no more; line 4 then says that it is not
    added. A label that the user typed at line 4 stays: there such a row is not taken, in the words of the
    check."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    row = ["5", "", "", "", "y", "label", "defect", "bug", ""]

    row_first = piped(sync, tmp_path, [REPO, "", *row, "1", f"{REPO} label:bug", "file"])
    label_first = piped(sync, tmp_path, [f"{REPO} label:bug", "", *row, "file"])
    typed_first = piped(sync, tmp_path, [f"{REPO} label:bug", "", "4", "", "bug", "", "", *row, "file"])

    start = f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\n'
    rule = '\n[product.github.filters]\nlabels = { any = ["bug"] }\n'
    named = '\n[[sync.value_mappings.labels]]\nlocal = "defect"\ngithub = "bug"\n'
    assert [(ran.status, ran.err) for ran in (row_first, label_first, typed_first)] == [(1, STOPPED)] * 3
    assert [(line_of(ran.out, 4), config_in(ran.out)) for ran in (row_first, label_first)] == [(f"{ON_BOTH}, with the labels it has in CoDuck; bug is not added{STAYS_SYNCED.format('it')}", start + rule + named)] * 2
    assert ["not taken" in ran.out for ran in (row_first, label_first)] == [False, False] and "  4* New issues " in label_first.out
    assert f'not taken: "bug" stands in row 1 of sync.value_mappings.labels as well, {cases.NO_COUNTERPART} Another name?' in " ".join(typed_first.out.split())
    assert (line_of(typed_first.out, 4), config_in(typed_first.out)) == (f"created on both sides: in CoDuck in {PRODUCT}; on GitHub in {REPO}, each with the label bug", start + 'create_with = { labels = ["bug"] }\n' + rule)


def picks_with_rules(setup: Setup, row: str, rules: tuple[str, str]) -> str:
    """Opens line 3 of the summary, answers on which side issues are picked with the row and leaves the rules
    that it holds as they are; gives the sync config that the word file prints then."""
    setup.type("3")
    setup.answers(("3 Where are issues picked for the sync?", row), rules)
    setup.asked()
    setup.type("file")
    return config_in(setup.asked() or "")


# Rule 929: a new issue that the sync creates from a project of CoDuck.

CREATING = 'format = 1\n\n[project.coduck]\nproject = "' + REWRITE + '"\n\n[project.github]\n{}'
THE_PROJECT = (("What do you want to sync?", ""), ("What on this machine?", "4"))
NEW_ISSUE = 'a new issue "Parser rewrite", which the first sync run creates in {}, with the brief as text'


def test_a_new_issue_is_created_in_a_repository_under_no_issue_and_line_1_asks_it_again(sync, started, isolated, tmp_path):
    """With the return key at the issue above it, a new issue is created under none, and setup asks for the
    repository, which is written as create_parent_in; line 1 and the first sync run say so. Line 1 opens the
    list again, with the row that holds as the one that the return key takes, and asks both with what they hold:
    an issue that is typed is written as create_parent_under, a repository that is typed is written beside it,
    also where it is the repository of that issue, and none takes it out again. An address that is typed at the
    list is the issue that is there, and the sync config names it as its parent issue."""
    design(isolated, sync)
    sync.github.repo(DOCS)
    assert above(sync) == ABOVE
    setup = started()
    again = ("1 Where on GitHub does it go?", "")

    said = setup.answers(*THE_PROJECT, ("Where on GitHub does it go?", "2"), ("Under which issue is the new one created? Paste its address; Enter for none.", ""), ("In which repository is it created? Paste its address.", REPO))
    alone = at_the_summary(setup, [])
    setup.type("file")
    printed = [config_in(setup.asked() or "")]
    setup.type("1")
    asked = setup.answers(again, ("Under which issue is the new one created? Paste its address; Enter keeps none,", ABOVE), (f"In which repository is it created? Paste its address. [{REPO}]", DOCS))
    apart = at_the_summary(setup, [])
    setup.type("file")
    printed.append(config_in(setup.asked() or ""))
    setup.type("1")
    kept_above = setup.answers(again, ("Under which issue is the new one created? Paste its address; Enter keeps", ""), (f"In which repository is it created? Paste its address. [{DOCS}]", "none"))
    under = at_the_summary(setup, [])
    setup.type("file")
    printed.append(config_in(setup.asked() or ""))
    setup.type("1")
    setup.answers(("1 Where on GitHub does it go?", EPIC))
    there = at_the_summary(setup, [])
    setup.type("file")
    printed.append(config_in(setup.asked() or ""))
    setup.stopped(True)

    assert said[2] == f"  ok: the project {REWRITE}, about {CLIENT}\n" + GOES_TO and asked[0] == "1 " + GOES_TO.replace("(a number, or an address)", "(a number, an address, or Enter for 2)")
    assert said[4] == "In which repository is it created? Paste its address.\n"
    assert [" ".join(block.split()) for block in (asked[1], kept_above[1])] == [f"Under which issue is the new one created? Paste its address; Enter keeps {held}, and none creates it under no issue." for held in ("none", ABOVE)]
    assert [line_of(block, 1) for block in (alone, apart, under)] == [NEW_ISSUE.format(where) for where in (f"{REPO}, under no issue", f"{DOCS} under {ABOVE}", f"{REPO} under #141")]
    assert '  The first sync run would create 3 issues on GitHub, "Parser rewrite" and 2\n  sub-issues of it, and none in CoDuck.\n' in alone
    assert f'  The first sync run would create 3 issues on GitHub, "Parser rewrite" under\n  {ABOVE} and 2 sub-issues of it, and none in CoDuck.\n' in apart
    assert printed[:3] == [CREATING.format(keys) for keys in (f'create_parent_in = "{REPO}"\n', f'create_parent_under = "{ABOVE}"\ncreate_parent_in = "{DOCS}"\n', f'create_parent_under = "{ABOVE}"\n')]
    assert (line_of(there, 1), printed[3]) == (f'the issue {EPIC} "{TITLE}"', EPIC_CONFIG.replace(MADE, REWRITE))


def test_a_new_issue_is_created_whatever_side_issues_are_picked_on(sync, isolated, tmp_path):
    """Where issues are picked on GitHub alone, no issue of the board goes out, and the issue of the project is
    created all the same, with the labels that each new issue on GitHub gets: line 4 asks for those labels and
    not for the repository of a new issue, which line 1 holds, line 1 names them, line 4 says that none but the
    new issue is created on GitHub, and the first sync run would create that issue alone."""
    design(isolated, sync)
    assert above(sync) == ABOVE

    ran = piped(sync, tmp_path, ["", "4", "2", ABOVE, "3 4", "2", "", "epic", "", "file"])

    asked = [line.partition("?")[0] for line in ran.out.rpartition("> 3 4\n")[2].splitlines() if line and not line.startswith((" ", ">"))]
    assert (ran.status, ran.err) == (1, STOPPED)
    assert asked == ["3 Where are issues picked for the sync", "Which issues", "4 What does each new issue on GitHub get", "What does each new issue in CoDuck get", "Set it up", "Set it up"]
    assert line_of(ran.out, 1) == NEW_ISSUE.format(f"{REPO} under #141") + " and the label epic"
    assert line_of(ran.out, 3) == "of the board none: an issue that is nowhere on GitHub stays in CoDuck"
    assert line_of(ran.out, 4) == f"only in CoDuck: issues come in from GitHub and none is created there but the new issue; {STAY_EQUAL}"
    assert '  The first sync run would create 1 issue on GitHub, "Parser rewrite" under\n  #141, and none in CoDuck.\n' in ran.out
    assert config_in(ran.out) == CREATING.format(f'create_parent_under = "{ABOVE}"\ncreate_with = {{ labels = ["epic"] }}\n') + '\n[sync]\nselect = "github"\n'


def test_the_row_of_an_issue_that_is_there_takes_its_address_at_the_list_or_after_its_number(sync, isolated, tmp_path):
    """The first row of where a project goes on GitHub is for an issue that is there or a GitHub Project: its
    address is typed at the list, or, after the number of the row, at a question of its own. Either way the sync
    config names the issue as its parent issue. No row is marked, so the return key alone is not taken, in a line
    that names the number and the address. A project whose twin field names an issue goes there, as before:
    setup says so, and offers no list and no new issue."""
    store = design(isolated, sync)
    config = EPIC_CONFIG.replace(MADE, REWRITE)

    at_the_list = piped(sync, tmp_path, ["", "4", EPIC, "file"])
    by_number = piped(sync, tmp_path, ["", "4", "", "1", EPIC, "file"])
    assert sync.run(store.parent, "project", "set", REWRITE, "twin", EPIC).status == 0
    paired = piped(sync, tmp_path, ["", "4", "file"])

    assert [config_in(ran.out) for ran in (at_the_list, by_number, paired)] == [config] * 3
    assert GOES_TO + f"> {EPIC}\n  Reading {EPIC} as {LOGIN} ...\n" in at_the_list.out
    assert GOES_TO + "> \n  not taken: Type a number from 1 to 2, or an address.\n" + f"> 1\nWhich one? Paste the address of an issue (its epic) or of a GitHub Project.\n> {EPIC}\n  Reading {EPIC} as {LOGIN} ...\n" in by_number.out
    assert f"ok: the project {REWRITE}, about {CLIENT} {REWRITE} is paired with {EPIC} already, so that is where it goes. Reading {EPIC} as {LOGIN} ..." in " ".join(paired.out.split())
    assert "Where on GitHub does it go?" not in paired.out and "a new issue" not in paired.out


def test_u_names_the_issue_above_a_new_issue_and_leaves_no_question_with_a_project_and_the_yes(sync, isolated, tmp_path):
    """-u ISSUE names the issue under which the sync creates a new issue for a project: with -i PROJECT and -y,
    setup asks nothing at all, since no address names a new issue, so -u answers the first question as the return
    key does, the list of where the project goes and the question of the issue above. One that is no issue is not
    taken, in one line, and its question is asked. Where no new issue is asked for, as with an address or for a
    project that names an issue already, -u is not used, which one line says, and setup goes on."""
    store = design(isolated, sync)
    assert above(sync) == ABOVE
    unused = f"not taken: -u names the issue under which the sync creates a new issue for a project in CoDuck, and no such issue is asked for here: {ABOVE} is not used."

    no_issue = piped(sync, tmp_path, ["", REPO, "n"], "-i", REWRITE, "-u", REPO)
    with_an_address = piped(sync, tmp_path, ["n"], EPIC, "-i", REWRITE, "-u", ABOVE)
    ran = sync.run(tmp_path, "gh", "sync", "setup", "-i", REWRITE, "-u", ABOVE, "-y")
    assert sync.run(store.parent, "project", "set", REWRITE, "twin", EPIC).status == 0
    paired = piped(sync, tmp_path, ["n"], "-i", REWRITE, "-u", ABOVE)

    assert (ran.status, ran.err, [line for line in ran.out.splitlines() if line and not line.startswith(" ")]) == (0, "", [])
    assert ran.out.startswith(f'  ok: the project {REWRITE}, about {CLIENT}\n  Reading {ABOVE} as {LOGIN} ...\n  ok: {ABOVE} "Python client", open, 2 sub-issues\n')
    assert (kept("parser-rewrite"), line_of(ran.out, 1), writes(sync.github)) == (CREATING.format(f'create_parent_under = "{ABOVE}"\n'), NEW_ISSUE.format(f"{REPO} under #141"), [])
    assert no_issue.out.startswith(f"  ok: the project {REWRITE}, about {CLIENT}\n  not taken: Paste the address of an issue, as OWNER/NAME#N.\n" + ISSUE_ABOVE + "> \nIn which repository is it created? Paste its address.\n" + f"> {REPO}\n")
    assert [(one.status, one.err, unused in " ".join(one.out.split()), one.out.endswith(SET_UP + "> n\n" + NOTHING)) for one in (with_an_address, paired)] == [(0, "", True, True)] * 2


@pytest.mark.parametrize(("option", "what"), [("-p", "a product"), ("-t", "a new product"), ("-f", "a folder of Markdown files")])
def test_u_is_not_taken_beside_an_argument_that_names_no_project(sync, isolated, tmp_path, option, what):
    """-u names the issue above a new issue for a project of CoDuck, which -i names. Beside -p, -t or -f, which
    name no project, no new issue is asked for: -u is not taken at once, in one line that says why, it answers
    no question, and the first question is asked as without it. The other argument then answers its own
    question, where it lands."""
    design(isolated, sync)
    assert above(sync) == ABOVE
    value = {"-p": CLIENT, "-t": "Brand new", "-f": folder_of_files(tmp_path)}[option]

    ran = piped(sync, tmp_path, [REPO, "n"], option, value, "-u", ABOVE)

    unused = f"  not taken: -u names the issue under which the sync creates a new issue for a\n  project in CoDuck, and {option} names {what}: {ABOVE}"
    landed = {"-p": f"ok: the product {CLIENT} ", "-t": 'ok: a new product "Brand new" ', "-f": "/*.md: 3 files, 2 of them issue files "}[option]
    assert (ran.status, ran.err, ran.out.endswith(NOTHING)) == (0, "", True)
    assert ran.out.startswith(unused) and " ".join(ran.out.partition(FIRST)[0].split()).endswith(f"{ABOVE} is not used.")
    assert FIRST + f"> {REPO}\n" in ran.out and landed in " ".join(ran.out.split()) and ran.out.count("not taken") == 1


def test_what_new_checks_for_a_new_issue_stands_above_the_summary_with_the_number_of_line_1(sync, started, isolated, tmp_path):
    """What coduck gh sync new checks for a sync config that creates the issue of its project is checked before
    the summary, and a refusal stands above it as every refusal of the checks does, with the number of line 1,
    and the summary says of the first sync run that it cannot be planned until the lines above are taken: here
    the issue above holds a hundred sub-issues, the most GitHub takes. Line 1 takes another issue, and the
    summary comes without the refusal, with what the run would create."""
    design(isolated, sync)
    full = above(sync, children=100)
    roadmap = sync.github.issue(REPO, "Roadmap")
    setup = started("-i", REWRITE, "-u", full)

    block = at_the_summary(setup, [])
    setup.type("1")
    setup.answers(("1 Where on GitHub does it go?", ""), ("Under which issue is the new one created?", roadmap), (f"In which repository is it created? Paste its address. [{REPO}]", ""))
    mended = at_the_summary(setup, [])
    setup.type("n")
    ran = setup.closed()

    assert f'  ok: {full} "Python client", open, 100 sub-issues\n' in block
    assert " ".join(block.partition("  What would be set up:")[0].rpartition("sub-issues\n")[2].split()) == f"not taken: line 1: {full} holds 100 sub-issues, the most GitHub takes, so no issue can be linked under it"
    assert (UNTIL_TAKEN in block, block.count("The first sync run"), "would create" in block) == (True, 1, False)
    assert ("not taken" in mended, UNTIL_TAKEN in mended, "  The first sync run would create 3 issues on GitHub" in mended) == (False, False, True)
    assert (ran.status, ran.err, ran.out.endswith(NOTHING), registered()) == (0, "", True, {})


def test_a_new_issue_in_a_public_repository_gets_the_warnings_and_the_capital_n(sync, isolated, tmp_path):
    """A new issue that the sync creates in a public repository is one that anyone can read, which coduck gh sync
    new refuses without its agreement. Setup says so when it reads the issue above it, and above the last
    question, whose capital is then N, so that the return key writes nothing; -y is the yes for it too."""
    design(isolated, sync)
    sync.github.repo(PUBLIC, private=False)
    roadmap = sync.github.issue(PUBLIC, "Roadmap")

    declined = piped(sync, tmp_path, [""], "-i", REWRITE, "-u", roadmap)
    before = registered()
    agreed = sync.run(tmp_path, "gh", "sync", "setup", "-i", REWRITE, "-u", roadmap, "-y")

    assert (declined.status, declined.err, before) == (0, "", {})
    assert f'  ok: {roadmap} "Roadmap", open, no sub-issues yet\n  warning: {PUBLIC} is public: anyone can read what a sync writes there.\n' in declined.out
    assert declined.out.endswith(PUBLIC_WARNING + "Set it up? [y/N]\n> \n" + NOTHING)
    assert (agreed.status, agreed.err, kept("parser-rewrite"), PUBLIC_WARNING in agreed.out) == (0, "", CREATING.format(f'create_parent_under = "{roadmap}"\n'), True)


def test_a_new_issue_under_an_issue_of_a_public_repository_gets_the_warnings_and_the_capital_n(sync, isolated, tmp_path):
    """The agreement of coduck gh sync new for a new issue is about the repository in which it is created and
    about the repository of the issue above it, where anyone can read that the new issue is linked. So a new
    issue that is created in a private repository under an issue of a public one, with the repository typed at
    line 1, keeps the warning above the last question and its capital N, and a yes saves the sync config."""
    design(isolated, sync)
    sync.github.repo(PUBLIC, private=False)
    roadmap = sync.github.issue(PUBLIC, "Roadmap")

    ran = piped(sync, tmp_path, ["", "4", "2", roadmap, "1", "", "", REPO, "y", "n"])

    assert (ran.status, ran.err) == (0, "")
    assert f'  ok: {roadmap} "Roadmap", open, no sub-issues yet\n  warning: {PUBLIC} is public: anyone can read what a sync writes there.\n' in ran.out
    assert line_of(ran.out, 1) == NEW_ISSUE.format(f"{REPO} under {roadmap}") and ran.out.count(PUBLIC_WARNING + "Set it up? [y/N]\n") == 2
    assert PUBLIC_WARNING + "Set it up? [y/N]\n> y\n  ok: saved the sync config parser-rewrite\n" in ran.out
    assert kept("parser-rewrite") == CREATING.format(f'create_parent_under = "{roadmap}"\ncreate_parent_in = "{REPO}"\n')


def test_the_repository_of_the_issue_above_a_new_issue_that_turned_public_is_refused_at_line_1(sync, started, isolated, tmp_path):
    """Where the repository of the issue above a new issue turned public after the summary, the user never agreed
    to it: the checks after the yes refuse it in the words of coduck gh sync new, with the number of line 1,
    which holds that issue, nothing is written, and the last question comes again with the warning and the
    capital N."""
    design(isolated, sync)
    sync.github.repo(DOCS)
    roadmap = sync.github.issue(DOCS, "Roadmap")
    setup = started()
    setup.answers(*THE_PROJECT, ("Where on GitHub does it go?", "2"), ("Under which issue is the new one created?", roadmap))
    at_the_summary(setup, [])
    setup.type("1")
    setup.answers(("1 Where on GitHub does it go?", ""), ("Under which issue is the new one created?", ""), (f"In which repository is it created? Paste its address. [{DOCS}]", REPO))
    first = at_the_summary(setup, [])

    with sync.github.changing() as hub:
        hub["repos"][DOCS]["private"] = False
    setup.type("yes")
    block = setup.asked() or ""
    setup.type("")
    ran = setup.closed()

    words = f"the repository {DOCS}, which holds the issue under which the sync config creates its parent issue, is public, so anyone can read that the parent issue is linked there"
    assert (question(first), "warning: Public" in first) == (SET_UP.strip(), False)
    assert " ".join(block.partition("  What would be set up:")[0].split()) == f"not taken: line 1: {words}"
    assert block.endswith(PUBLIC_WARNING + "Set it up? [y/N]\n")
    assert (ran.status, ran.err, ran.out.endswith(NOTHING), registered()) == (0, "", True, {})


def test_a_closed_issue_above_a_new_issue_is_taken_with_a_warning_and_line_1_says_that_it_is_closed(sync, isolated, tmp_path):
    """Rule 929: an issue that is closed is taken as the issue above a new issue, as an open one is. Where it is
    read, a warning says that it is closed and that the new issue is created under it all the same, and line 1 of
    the summary says after it that it is closed. Line 1 keeps both with the return key, which reads nothing and
    warns of nothing anew, and an open issue that is typed there takes the words away. An issue that -u names is
    read as one that is typed at the question: the warning and the words of line 1 come with it, with -y too,
    which saves the sync config."""
    design(isolated, sync)
    assert above(sync) == ABOVE
    sync.github.edit(ABOVE, state="closed")
    roadmap = sync.github.issue(REPO, "Roadmap")

    ran = piped(sync, tmp_path, ["", "4", "2", ABOVE, "1", "", "", "", "1", "", roadmap, "", "n"])
    as_an_argument = piped(sync, tmp_path, ["n"], "-i", REWRITE, "-u", ABOVE)
    with_the_yes = sync.run(tmp_path, "gh", "sync", "setup", "-i", REWRITE, "-u", ABOVE, "-y")

    read = f'  ok: {ABOVE} "Python client", closed, 2 sub-issues\n  warning: {ABOVE} is closed: the new issue is created under it all the\n  same.\n'
    summaries = ["  What would be set up:\n" + part for part in ran.out.split("  What would be set up:\n")[1:]]
    under_closed = NEW_ISSUE.format(f"{REPO} under #141, which is closed")
    assert (ran.status, ran.err, ran.out.endswith(NOTHING)) == (0, "", True)
    assert ISSUE_ABOVE + f"> {ABOVE}\n  Reading {ABOVE} as {LOGIN} ...\n" + read + "  What would be set up:\n" in ran.out
    assert [line_of(part, 1) for part in summaries] == [under_closed, under_closed, NEW_ISSUE.format(f"{REPO} under #{roadmap.rpartition('#')[2]}")]
    assert (ran.out.count("is closed: the new issue is created under it all the"), "  1* On GitHub" in summaries[1], "  1* On GitHub" in summaries[2]) == (1, False, True)
    assert '  The first sync run would create 3 issues on GitHub, "Parser rewrite" under\n  #141 and 2 sub-issues of it, and none in CoDuck.\n' in summaries[0]
    assert [(one.status, one.err, f"  Reading {ABOVE} as {LOGIN} ...\n" + read + "  What would be set up:\n" in one.out, line_of(one.out, 1)) for one in (as_an_argument, with_the_yes)] == [(0, "", True, under_closed)] * 2
    assert (as_an_argument.out.count(ISSUE_ABOVE), as_an_argument.out.endswith(NOTHING), kept("parser-rewrite")) == (0, True, CREATING.format(f'create_parent_under = "{ABOVE}"\n'))


SYNCED_BY = f"    4  the project {REWRITE}    3 issues on its board, synced by\n                                       parser-rewrite\n"
TAKES_THE_PLACE = (
    "  warning: Setup goes on as the replacement of parser-rewrite, which creates a\n"
    f"  new issue for {REWRITE} already: after your yes parser-rewrite is\n"
    "  retired, and the new sync config goes on from where it read GitHub.\n"
)


def test_the_row_of_a_project_names_the_sync_config_that_syncs_it_and_the_pick_of_a_new_issue_says_whose_place_setup_takes(sync, isolated, tmp_path):
    """Rule 808: from this machine, the row of a project that a sync config syncs names that sync config, as the
    row of a product says what it is synced with: one whose issue a sync config is to create, and, after the
    first sync run of that sync config, the project that it pairs with the issue. Where a sync config creates the
    issue of the project and has none yet, a new issue for it is the same thing: the warning that setup goes on as
    the replacement of that sync config comes once the row of a new issue is picked, before the question for the
    issue above, and it comes once. A project that no sync config syncs has its row as before."""
    design(isolated, sync)
    assert above(sync) == ABOVE
    first = sync.run(tmp_path, "gh", "sync", "setup", "-i", REWRITE, "-u", ABOVE, "-y")

    ran = piped(sync, tmp_path, ["", "4", "2", "", REPO, "n"])
    assert sync.run(tmp_path, "gh", "sync", "run", "parser-rewrite", "-y").status == 0
    paired = piped(sync, tmp_path, ["", "4", "n"])

    rows = ON_THIS_MACHINE.replace(f"    4  the project {REWRITE}    3 issues on its board\n", SYNCED_BY)
    assert (first.status, ran.status, ran.err, paired.status, paired.err) == (0, 0, "", 0, "")
    assert FIRST + "> \n" + rows + "> 4\n" + f"  ok: the project {REWRITE}, about {CLIENT}\n" + GOES_TO + "> 2\n" + TAKES_THE_PLACE + ISSUE_ABOVE + "> \n" in ran.out
    assert (ran.out.count("Setup goes on as the replacement of"), line_of(ran.out, 6)) == (1, "parser-rewrite-2, in the place of parser-rewrite")
    assert FIRST + "> \n" + rows + "> 4\n" in paired.out and f"    5  the project {SITE}         1 issue on its board\n" in rows
    assert (" ".join(paired.out.split()).count("Setup goes on as the replacement of parser-rewrite, which syncs the two already"), line_of(paired.out, 6)) == (1, "parser-rewrite-2, in the place of parser-rewrite")


LONG_REPO = "acme/a-repository-whose-name-is-wider-than-others"


def test_a_row_of_a_list_that_would_pass_the_width_of_the_form_is_broken_at_a_blank(sync, isolated, tmp_path):
    """Rule 927: a row of a list that would pass 80 columns is broken at a blank, and its further lines are set in
    under its words, so that no line of a list is wider than that: here the row of line 3 that names a repository
    with a long name. A row that fits stays one line. An address under the summary is printed whole."""
    gs.seeded(isolated)
    sync.github.repo(LONG_REPO)

    ran = piped(sync, tmp_path, ["3", "", "", "n"], LONG_REPO, "-p", PRODUCT)

    assert (ran.status, ran.err) == (0, "")
    assert (
        "3 Where are issues picked for the sync?  (a number, or Enter for 1)\n"
        "    1  on both sides\n"
        f"    2  on GitHub alone: its issues come in, and none of {PRODUCT} goes out\n"
        "    3  in CoDuck alone: its issues go out, and none of\n"
        f"       {LONG_REPO} comes in\n"
        "> \n"
    ) in ran.out
    assert max(len(line) for line in ran.out.splitlines() if "://" not in line) <= syncsetup.WIDE


def test_the_repository_of_a_new_issue_under_no_issue_has_the_one_of_the_other_sync_configs_of_the_product_as_its_default(sync, isolated, tmp_path):
    """Rule 929: the question for the repository in which a new issue is created shows the same default wherever
    it is asked: the repository of the issue above, where one is named, else the repository in which the other
    sync configs of the product that the project is about create twins, and else none. So after the return key at
    the issue above, the return key at the repository takes the one that a product sync of that product creates
    twins in, which is then read and written as create_parent_in. A sync config that selects issues on GitHub
    alone creates no twin, so its repository is no default, and neither is one of two that differ. A default that
    the return key took is no repository that the user named: where line 1 then names an issue above of another
    repository, the question shows the repository of that issue, and the return key there creates the new issue
    in it, with create_parent_under alone."""
    design(isolated, sync, projects=PROJECTS | {"8-engine-room": sf.project("Engine room", product=ENGINE, issues=["5-parse-faster"])})
    sync.github.repo(DOCS)
    gs.kept("client", gs.coduck_config(product=CLIENT), "default")
    gs.kept("engine", gs.coduck_config(product=ENGINE, more='[sync]\nselect = "github"\n'), "default")
    question_of = "In which repository is it created? Paste its address."
    unanswered = ISSUE_ABOVE + "> \n" + f"{question_of}\n" + "> \n  not taken: Paste the address of a repository, as OWNER/NAME.\n> \n"

    roadmap = sync.github.issue(DOCS, "Roadmap")

    ran = piped(sync, tmp_path, ["", "4", "2", "", "", "file"])
    then_under = piped(sync, tmp_path, ["", "4", "2", "", "", "1", "", roadmap, "", "file"])
    of_a_product_that_only_takes_in = piped(sync, tmp_path, ["", "6", "2", "", ""])
    gs.kept("second", gs.coduck_config(product=CLIENT, repo=DOCS), "default")
    of_two_that_differ = piped(sync, tmp_path, ["", "4", "2", "", ""])

    assert (ran.status, ran.err, "    6  the project 8-engine-room       1 issue on its board\n" in ran.out) == (1, STOPPED, True)
    assert ISSUE_ABOVE + "> \n" + f"{question_of} [{REPO}]\n" + f"> \n  Reading {REPO} as {LOGIN} ...\n  ok: {REPO}, private\n" in ran.out
    assert (line_of(ran.out, 1), config_in(ran.out)) == (NEW_ISSUE.format(f"{REPO}, under no issue"), CREATING.format(f'create_parent_in = "{REPO}"\n'))
    assert (then_under.out.count(f"{question_of} [{REPO}]\n> \n"), f"{question_of} [{DOCS}]\n> \n  What would be set up:\n" in then_under.out) == (1, True)
    assert (line_of(then_under.out, 1), config_in(then_under.out)) == (NEW_ISSUE.format(f"{DOCS} under #1"), CREATING.format(f'create_parent_under = "{roadmap}"\n'))
    assert [(one.status, one.out.endswith(unanswered)) for one in (of_a_product_that_only_takes_in, of_two_that_differ)] == [(1, True)] * 2


def test_the_default_of_the_repository_of_a_new_issue_counts_the_project_syncs_of_the_same_product(sync, isolated, tmp_path):
    """Rule 929: the other sync configs of the product that give the default of the repository of a new issue are
    its product syncs and the project syncs of its projects. So a project sync of another project of the same
    product, here one that is to create the issue of that project under an issue, gives the repository in which
    it creates twins as the default, with no product sync of that product. A project sync of a project that is
    about another product gives none: the question has no default there, and the return key is no answer."""
    design(isolated, sync, projects=PROJECTS | {"8-client-docs": sf.project("Client docs", product=CLIENT, issues=["3-crash-on-paste"])})
    assert above(sync) == ABOVE
    first = sync.run(tmp_path, "gh", "sync", "setup", "-i", "8-client-docs", "-u", ABOVE, "-y")
    question_of = "In which repository is it created? Paste its address."

    of_the_same_product = piped(sync, tmp_path, ["", "4", "2", "", "", "file"])
    of_another_product = piped(sync, tmp_path, ["", "5", "2", "", ""])

    assert (first.status, kept("client-docs")) == (0, f'format = 1\n\n[project.coduck]\nproject = "8-client-docs"\n\n[project.github]\ncreate_parent_under = "{ABOVE}"\n')
    assert ISSUE_ABOVE + "> \n" + f"{question_of} [{REPO}]\n" + f"> \n  Reading {REPO} as {LOGIN} ...\n" in of_the_same_product.out
    assert (line_of(of_the_same_product.out, 1), config_in(of_the_same_product.out)) == (NEW_ISSUE.format(f"{REPO}, under no issue"), CREATING.format(f'create_parent_in = "{REPO}"\n'))
    assert (of_another_product.status, f"  ok: the project {SITE}, about {MANUAL}\n" in of_another_product.out) == (1, True)
    assert of_another_product.out.endswith(ISSUE_ABOVE + "> \n" + f"{question_of}\n" + "> \n  not taken: Paste the address of a repository, as OWNER/NAME.\n> \n")


@pytest.mark.parametrize("what", ["a product", "a project", "files"])
def test_line_5_asks_about_the_values_that_it_shows(sync, isolated, tmp_path, what):
    """Rule 929: the first question of line 5 names the values that line 5 of the summary names, and their
    number: seven for issues in CoDuck, for a product and for a project alike, since the board of a project is
    none of them, and six for files, which have no comments."""
    design(isolated, sync)
    args = {"a product": (REPO, "-p", CLIENT), "a project": (EPIC, "-p", CLIENT), "files": (REPO, "-f", folder_of_files(tmp_path))}[what]

    ran = piped(sync, tmp_path, ["5"], *args)

    values = "title, text, state, labels, assignees, milestone" + ("" if what == "files" else ", comments")
    asked = " ".join(ran.out.rpartition("> 5\n")[2].rpartition("\n> ")[0].split())
    assert asked == f"5 Which values are kept equal? Enter keeps all {'six' if what == 'files' else 'seven'}: {values}."
    assert line_of(ran.out, 5).partition(";")[0] == values


@pytest.mark.parametrize("statuses", [True, False])
def test_line_3_says_only_the_open_ones_with_the_statuses_that_the_rule_is_saved_as(sync, started, isolated, tmp_path, statuses):
    """Rule 929: the rule of the open ones on GitHub is saved as the statuses of the repository whose issues are
    open, and line 3 says only the open ones, with those statuses in brackets after it, and how many they are;
    beside another rule on GitHub it stands after that rule. In a repository without statuses it is saved as the
    word open, and line 3 names no status. The question of line 3 says the same of what holds now."""
    gs.seeded(isolated)
    sync.github.repo(REPO, statuses=statuses)
    sync.github.issue(REPO, "Search is slow", labels=("search",))
    sync.github.issue(REPO, "Export to PDF", status="Todo" if statuses else None)
    sync.github.issue(REPO, "Tabs in code", labels=("search",), status="Done" if statuses else None, state="closed")
    names = " (Draft, Backlog, Todo, In progress or In review)" if statuses else ""
    setup = started()

    at_the_summary(setup, FROM_GITHUB)
    setup.type("3")
    setup.answers(PICKED, ("Which issues? Now: every issue.", "2"), ("Another rule for which issues?", ""))
    alone = setup.asked() or ""
    setup.type("file")
    printed = setup.asked() or ""
    setup.type("3")
    said = setup.answers(PICKED, ("Which issues? Now: on GitHub only the open ones", "3"), ("Which label?", "search"), ("Where must an issue carry it?", "2"), ("Another rule for which issues?", ""))[1:]
    beside = setup.asked() or ""
    setup.type("3")
    setup.answers(PICKED)
    again = setup.asked() or ""
    setup.stopped(True)

    of_coduck = f"of {PRODUCT} the 2 in todo or further (2 in inbox or proposed stay behind)"
    saved = '["Draft", "Backlog", "Todo", "In progress", "In review"]' if statuses else '["open"]'
    assert line_of(alone, 3) == f"of {REPO} only the open ones{names}, 2 of them; {of_coduck}"
    assert config_in(printed) == WORK_CONFIG + f"\n[product.github.filters]\nstate = {saved}\n"
    assert " ".join(said[0].split()).startswith(f"Which issues? Now: on GitHub only the open ones{names}. (a number, or Enter for 1)")
    assert line_of(beside, 3) == f"of {REPO} the 1 with the label search, only the open ones{names}; {of_coduck}"
    assert " ".join(again.split()).startswith(f"Which issues? Now: on GitHub those with the label search, only the open ones{names}. (a number, or Enter for 1)")


def links_of(block: str) -> list[str]:
    """The lines under See them first of the last summary of a block, each without its indent."""
    lines = block.rpartition("  See them first:\n")[2].splitlines()
    return [line.strip() for line in lines[: next(at for at, line in enumerate(lines) if not line.startswith("    "))]]


def test_the_address_under_see_them_first_follows_the_rules_of_line_3(sync, started, isolated, tmp_path):
    """Rule 929: the address on GitHub under See them first is a search of the issues of the repository that
    follows the rules of line 3 where GitHub's search can say them: a label, the open ones, a milestone, an
    assignee and an author. Where a rule cannot be said there, as a state that is not the open ones or a date, the
    address leaves it out, and a line below it says that it also shows issues that the rule leaves out. The
    address of CoDuck's page holds the filter of the sync config, which keeps no issue in the inbox and no proposed
    one, so no line below it counts issues that the run would not create; a date becomes a term of that filter."""
    gs.seeded(isolated)
    sync.github.repo(REPO, assignable=(LOGIN, "ada"), milestones=("1.8.0",))
    sync.github.issue(REPO, "Search is slow", labels=("search",), assignees=("ada",), milestone="1.8.0", author="mallard")
    sync.github.issue(REPO, "Export to PDF", labels=("search",), assignees=("ada",), milestone="1.8.0", author="mallard", status="Done", state="closed")
    setup = started(REPO, "label:search", "-p", PRODUCT)
    more, no_more = ("Another rule for which issues?", "y"), ("Another rule for which issues?", "")
    on_github = ("Where must an issue carry it?", "2")

    first = at_the_summary(setup, [])
    setup.type("3")
    setup.answers(PICKED, ("Which issues?", "2"), more, ("Which issues?", "5"), ("Assigned to whom?", "ada"), on_github, more, ("Which issues?", "7"), ("Opened by whom on GitHub?", "mallard"), more, ("Which issues?", "4"), ("Which milestone?", "1.8.0"), on_github, no_more)
    said = setup.asked() or ""
    setup.type("3")
    setup.answers(PICKED, ("Which issues?", "6"), on_github, ("Which status on GitHub?", "Todo, Done"), more, ("Which issues?", "9"), ("Changed since which date?", "2020-01-31"), no_more)
    unsaid = setup.asked() or ""
    setup.stopped(True)

    search = f"https://github.com/{REPO}/issues?q=is%3Aissue+label%3A%22search%22"
    page = listed("product", PRODUCT)
    assert links_of(first) == [search, page]
    assert links_of(said) == [f"{search}+author%3Amallard+milestone%3A%221.8.0%22+is%3Aopen+assignee%3Aada", page]
    assert links_of(unsaid) == [f"{search}+author%3Amallard+milestone%3A%221.8.0%22+assignee%3Aada", "(the first also shows issues left out by the rules for a state and a date)", listed("product", PRODUCT, "+updated%3A%3E%3D2020-01-31")]
    assert max(len(line) for line in unsaid.splitlines() if "://" not in line) <= 78


def test_the_address_of_the_page_of_a_project_counts_the_parts_of_an_issue_on_its_board(sync, isolated, tmp_path):
    """Rules 733 and 929: the address of CoDuck's page under See them first holds the filter of the sync config.
    For a project a filter keeps also an issue that is only a part of an issue on its board, which the run would
    not create. So a line below that address says how many such issues the list shows and that a filter cannot
    leave them out, broken between words as every line of the summary; where the list shows none, as for the same
    project without such a part, the line is not there."""
    parts = {"1-fold-accents": sf.issue("Fold accents", product=CLIENT, state="todo", children=["9-fold-the-umlaut"]), "9-fold-the-umlaut": sf.issue("Fold the umlaut", product=CLIENT, state="todo")}
    design(isolated, sync, VIEW_PROJECTS, VIEW_ISSUES | parts)

    ran = piped(sync, tmp_path, [EPIC, "4", "", ""])

    assert (ran.status, ran.err) == (0, "")
    assert "  The first sync run would create 12 issues in CoDuck and 3 on GitHub.\n" in ran.out
    assert links_of(ran.out) == [EPIC_PAGE, listed("project", THE_VIEW), "(the second also shows 1 issue that the run would not create: a filter", "cannot leave out an issue that is only a part of an issue on a board)"]
    assert max(len(line) for line in ran.out.splitlines() if "://" not in line) <= 78


def test_the_address_of_the_page_counts_the_issues_of_the_inbox_that_its_list_does_not_show(sync, started, isolated, tmp_path):
    """Rules 733 and 929: the Issues list of CoDuck's page leaves out the inbox whatever its filter keeps. Where
    a rule of line 3 takes the state inbox in CoDuck, the run would create a twin from an issue of the inbox,
    which the filter of the address keeps and the list does not show. So a line below that address says how many
    such issues the list does not show and what lists them, broken between words as every line of the summary;
    without such a rule the line is not there."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started(REPO, "-p", PRODUCT)

    first = at_the_summary(setup, [])
    setup.type("3")
    setup.answers(PICKED, ("Which issues?", "6"), ("Where must an issue carry it?", "3"), ("Which state?", "inbox, todo"), ("Another rule for which issues?", ""))
    taken = setup.asked() or ""
    setup.stopped(True)

    page = f"http://localhost:8090/issues?q=no%3Atwin+product%3A{PRODUCT}+state%3Ainbox%2Ctodo&state=all"
    assert links_of(first) == [listed("product", PRODUCT)]
    assert "  The first sync run would create 2 issues on GitHub and none in CoDuck.\n" in taken
    assert links_of(taken) == [page, "(it does not show 1 issue in the inbox that the run would create a twin", "from: coduck issue list -q with this filter lists it)"]
    assert max(len(line) for line in taken.splitlines() if "://" not in line) <= 78


def test_the_address_names_an_assignee_of_both_sides_by_the_login_on_github(sync, isolated, tmp_path):
    """Rule 929: an assignee that a rule asks for on both sides is a name in CoDuck, and the address under See
    them first names the login that it stands for on GitHub, as the reviewer's name stands for the login of gh;
    an issue passes with any one of several assignees, which GitHub's search cannot say, so a line below the
    address says that it also shows issues that the rule leaves out. The page of an issue says no rule either."""
    design(isolated, sync)
    sync.github.repo(TEAM, assignable=(LOGIN, "ada"))
    sync.github.issue(TEAM, "Search is slow", assignees=(LOGIN,))
    sync.github.edit(f"{REPO}#129", labels=("search",))
    one = ["3", "", "5", REVIEWER, "1", ""]

    named = piped(sync, tmp_path, [*one, "3", "", "5", f"{REVIEWER}, ada", "1", ""], TEAM, "-p", CLIENT)
    issue = piped(sync, tmp_path, ["3", "", "3", "search", "2", ""], EPIC, "-i", REWRITE)

    by_login, any_one = (links_of(part)[:2] for part in named.out.split("> 3\n")[1:])
    assert by_login[0] == f"https://github.com/{TEAM}/issues?q=is%3Aissue+assignee%3A{LOGIN}"
    assert any_one == [f"https://github.com/{TEAM}/issues?q=is%3Aissue", "(it also shows issues left out by the rule for an assignee)"]
    assert links_of(issue.out)[:2] == [EPIC_PAGE, "(the first also shows issues left out by the rule for a label)"]


@pytest.mark.parametrize(
    ("rule", "words", "unsaid"),
    [
        (["5", "all: ada, mallard", "2"], "+assignee%3Aada+assignee%3Amallard", None),
        (["8", "1", BOARD], "", "a GitHub Project"),
        (["4", "1.8.0, 1.9.0", "2"], "", "a milestone"),
        (["7", "mallard, teal"], "", "an author"),
        (["6", "1", "todo"], "", "a state"),
    ],
    ids=["every one of two assignees", "a GitHub Project", "one of two milestones", "one of two authors", "a state on both sides"],
)
def test_the_address_says_every_one_of_several_assignees_and_names_each_rule_that_it_cannot_say(sync, isolated, tmp_path, rule, words, unsaid):
    """Rule 929: beside one assignee the address under See them first says every one of several, a word for each,
    as GitHub's search asks for all of them. A GitHub Project, one of several milestones, one of several authors
    and a state that is asked for on both sides have no word there: the address leaves the rule out, and the line
    below it names the rule."""
    gs.seeded(isolated)
    sync.github.repo(REPO, assignable=(LOGIN, "ada", "mallard"), milestones=("1.8.0", "1.9.0"))
    sync.github.project(BOARD, "Parser rewrite")
    sync.github.item(BOARD, sync.github.issue(REPO, "Search is slow", assignees=("ada", "mallard"), milestone="1.8.0", author="mallard", status="Todo"))

    ran = piped(sync, tmp_path, ["3", "", *rule, ""], REPO, "-p", PRODUCT)

    below = [] if unsaid is None else [f"(the first also shows issues left out by the rule for {unsaid})"]
    assert links_of(ran.out)[: 1 + len(below)] == [f"https://github.com/{REPO}/issues?q=is%3Aissue{words}", *below]


ANOTHER_NAME = ("Has a label, assignee, milestone or state another name on GitHub?", "y")


@pytest.mark.parametrize(
    ("kind", "local", "github", "rule", "words", "unsaid"),
    [
        ("labels", "search", "find", ["3", "search", "1"], "+label%3A%22find%22", None),
        ("labels", "search", "find", ["3", "search, bug", "1"], "+label%3A%22find%22%2C%22bug%22", None),
        ("labels", "search", "find, lookup", ["3", "all: search, bug", "1"], "+label%3A%22find%22%2C%22lookup%22+label%3A%22bug%22", None),
        ("milestone", "1.8.0", "v1.8", ["4", "1.8.0", "1"], "+milestone%3A%22v1.8%22", None),
        ("milestone", "1.8.0", "v1.8, v1.8.0", ["4", "1.8.0", "1"], "", "(it also shows issues left out by the rule for a milestone)"),
        ("assignees", "ada", "ada-l, countess", ["5", "ada", "1"], "", "(it also shows issues left out by the rule for an assignee)"),
    ],
    ids=["a label", "any one of two labels", "every one of two labels", "a milestone", "a milestone with two names", "an assignee with two logins"],
)
def test_the_address_names_a_value_of_both_sides_by_its_name_on_github(sync, started, isolated, tmp_path, kind, local, github, rule, words, unsaid):
    """Rule 929: a label, a milestone and an assignee that a rule asks for on both sides are names in CoDuck, and
    an issue on GitHub passes the rule with a value that line 5 counts as the same. So the address under See
    them first names each by its name on GitHub: a label that has another name there by that name, and one that
    stands for several by all of them with commas, of which GitHub's search takes any one. A milestone and an
    assignee that stand for several names have no word there, and the line below the address names the rule.
    The address then lists the issue that line 3 counts, and not the one that carries the name of CoDuck."""
    gs.seeded(isolated)
    first = github.partition(",")[0]
    sync.github.repo(REPO, assignable=(LOGIN, "ada", "ada-l", "countess"), milestones=("1.8.0", "v1.8", "v1.8.0"))
    sync.github.issue(REPO, "Search is slow", labels=("find", "bug"), milestone="v1.8", assignees=("ada-l",))
    sync.github.issue(REPO, "Export to PDF", labels=("search",), milestone="1.8.0", assignees=("ada",))
    setup = started(REPO, "-p", PRODUCT)

    at_the_summary(setup, [])
    setup.type("5")
    setup.answers(("5 Which values are kept equal?", ""), ("Leave any of them out?", ""), ("Keep relations between issues equal as well?", ""), ANOTHER_NAME, ("Which kind of value?", kind), ("Its name in CoDuck?", local), ("Its name on GitHub?", github), ("Another name?", ""))
    setup.asked()
    setup.type("3")
    at, value, side = rule
    which = {"labels": "Which label?", "milestone": "Which milestone?", "assignees": "Assigned to whom?"}[kind]
    setup.answers(PICKED, ("Which issues?", at), (which, value), ("Where must an issue carry it?", side), ("Another rule for which issues?", ""))
    narrowed = setup.asked() or ""
    setup.stopped(True)

    below = [] if unsaid is None else [unsaid]
    assert line_of(narrowed, 3).endswith("1 on GitHub") and first in line_of(narrowed, 5)
    assert links_of(narrowed)[: 1 + len(below)] == [f"https://github.com/{REPO}/issues?q=is%3Aissue{words}", *below]


# Rule 931: what is read from GitHub, and when: nothing is read twice before the yes.


def asked_of_github(sync: gs.Sync, setup: Setup, script: Sequence[tuple[str, str]]) -> tuple[list[gh.Request], list[gh.Request]]:
    """Answers the questions of the script, and the last question with yes, and declines the first sync run, after
    which setup ends with 0. Gives the requests that came up to the last question, which are those of the
    questions, of the checks of new and of the plan of a first sync run, and those that came after the yes, which
    are those of the checks that setup runs once more."""
    at_the_summary(setup, script)
    before = sync.github.requests()
    setup.type("yes")
    setup.answers(("Run it now?", "n"))
    ran = setup.closed()
    assert (ran.status, ran.err) == (0, "")
    return before, sync.github.requests()[len(before) :]


def test_setup_reads_each_thing_of_a_product_sync_once(sync, started, isolated, tmp_path):
    """Rules 893 and 931: for a repository the first question reads the login, the repository, its issue statuses
    and the number of its issues, and with a label of the address the number of those that carry it. The checks of
    new, which ask for the first three again, send nothing, and the plan of a first sync run sends the list of the
    issues alone, with the label. After a change of line 7, which changes neither side, the summary is made anew
    and nothing is sent. After the yes the checks run once more, on what both sides hold then (rule 806), and each
    of their requests is sent once again."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow", labels=("search",))
    setup = started()
    script = [("What do you want to sync?", f"{REPO} label:search"), ("Where do its issues go in CoDuck?", ""), ("Set it up? [Y/n]", "7"), ("7 How many seconds", "120"), ("Which login", ""), ("A text changed", "")]

    before, after = asked_of_github(sync, setup, script)

    assert [one.op for one in before] == ["user", "repository", "statuses", "count", "count", "issues"]
    assert [one.query.get("labels") for one in before if one.op == "issues"] == ["search"]
    assert [one.op for one in after] == ["user", "repository", "statuses"]
    assert (sent_twice(before), sent_twice(after), sorted(registered())) == ([], [], ["work-search"])


def test_setup_reads_each_thing_of_a_project_sync_with_a_github_project_once(sync, started, isolated, tmp_path):
    """Rules 893 and 931: for a GitHub Project the first question reads the login, the GitHub Project and its
    items, and setup then reads the repository in which a new issue is created, the one that holds most of the
    items, with its issue statuses. The checks of new send nothing, and the plan of a first sync run sends what
    nothing asked for yet: each issue among the items by its number, and the issue statuses of the other
    repository. No request comes twice before the yes. After it the checks send each of theirs once more."""
    boards(isolated, sync)

    before, after = asked_of_github(sync, started(), [("What do you want to sync?", BOARD), ("Where does it go in CoDuck?", "2")])

    assert [one.op for one in before] == ["user", "project", "items", "repository", "statuses", "issue", "issue", "issue", "issue", "statuses"]
    assert [one.op for one in after] == ["user", "project", "repository", "statuses"]
    assert (sent_twice(before), sent_twice(after), sorted(registered())) == ([], [], ["parser-rewrite"])


@pytest.mark.parametrize("root", ["product", "project"])
def test_the_plan_of_the_summary_reads_no_comments_of_the_issues_that_are_on_both_sides(sync, started, isolated, tmp_path, root):
    """Rule 931: for a product that another sync config pairs already, the plan of the summary reads each issue on
    GitHub that is on both sides by its number, and for a project whose board holds issues that are paired with
    sub-issues of its issue it reads those with the list of the sub-issues. It reads no comments: no request for
    comments goes out before the yes, also not where the summary is made again after a line was changed. The
    second part of the summary says in one line that the first sync run also brings the comments of the issues
    that are on both sides; where the sync config leaves the comments out, the line is not there. That run then
    reads them, of the two that were paired and of each issue that it creates, and the comment that stands on
    GitHub is in the thread of its issue in CoDuck."""
    repo, at = (PUBLIC, 1) if root == "product" else (REPO, 129)
    commented = f"{repo}#{at}"
    twins = {name: text.replace(f"{RULE}\n# ", f"twin: {repo}#{number}\n{RULE}\n# ") for number, (name, text) in enumerate(list(CLIENT_ISSUES.items())[:2], start=at)}
    projects = {THE_VIEW: sf.project(TITLE, product=CLIENT, text=BRIEF, issues=["1-fold-accents", "2-sort-by-date"])}
    store = design(isolated, sync, projects=None if root == "product" else projects, issues=CLIENT_ISSUES | OTHER_ISSUES | twins)
    if root == "product":
        public_repository(sync)
        gs.kept("client-confirmed", CONFIRMED, "default")
        sync.github.repo(TEAM)
        sync.github.issue(TEAM, "Search is slow")
        setup = started(TEAM, "-p", CLIENT)
        read = [("user", None), ("repository", None), ("statuses", None), ("count", None), ("issues", None), ("issue", f"{PUBLIC}#1"), ("statuses", None), ("issue", f"{PUBLIC}#2")]
        created = [f"{TEAM}#1"]
    else:
        sync.github.edit(f"{REPO}#129", title="Fold accents", labels=("search",), status="Todo")
        sync.github.edit(f"{REPO}#130", title="Sort by date", labels=("search",), status="In progress")
        setup = started(EPIC, "-i", THE_VIEW)
        read = [("user", None), ("issue", EPIC), ("statuses", None), ("repository", None), ("sub-issues", EPIC)]
        created = [f"{REPO}#{number}" for number in range(131, 141)]
    sync.github.comment(commented, "Seen in the web client too.")

    first = at_the_summary(setup, [])
    before = sync.github.requests()
    setup.type("5")
    setup.answers(("5 Which values are kept equal?", ""), ("Leave any of them out?", "comments"), ("Keep relations between issues equal as well?", ""), NO_OTHER_NAME)
    left_out = setup.asked() or ""
    setup.type("5")
    setup.answers(("5 Which values are kept equal?", ""), ("Leave any of them out?", "none"), ("Keep relations between issues equal as well?", ""), NO_OTHER_NAME)
    setup.asked()
    changed = sync.github.requests()
    setup.type("yes")
    setup.answers(("Run it now? [Y/n]", ""))
    ran = setup.closed()

    brings = f"  The first sync run would create {len(created)} issue{'s' if len(created) > 1 else ''} in CoDuck and none on GitHub.\n" + ALSO_COMMENTS + "  See them first:\n"
    assert brings in first and "comments of the" not in left_out and "It would post" not in ran.out
    assert [(one.op, one.address) for one in before] == read
    assert [one.op for one in changed if one.op == "comments"] == []
    assert sorted(one.address for one in sync.github.requests()[len(changed) :] if one.op == "comments") == sorted([commented, f"{repo}#{at + 1}", *created])
    assert (ran.status, ran.err, sent_twice(changed)) == (0, "", [])
    assert sf.thread_with(sf.comment_threads(store, "issues", "1-fold-accents"), "Seen in the web client too.")


def test_setup_reads_a_thing_anew_that_it_did_not_take_before(sync, started, isolated):
    """Rule 930: where setup does not take what it read of GitHub, it forgets that answer, and no other: the user
    may mend there what was in the way, and the return key reads the same address again. A repository in which
    the login could not write issues is taken once the login can, and a GitHub Project that the login could not
    change once it can; the login itself is asked for once."""
    boards(isolated, sync)
    sync.github.repo("acme/read-only", permission="read")
    locked = "orgs/acme/projects/8"
    sync.github.project(locked, "Locked", can_update=False)
    setup = started()

    setup.answers(("What do you want to sync?", "acme/read-only"))
    first = setup.asked() or ""
    sync.github.repo("acme/read-only")
    setup.type("")
    setup.answers(("Where do its issues go in CoDuck?", ""), ("Set it up? [Y/n]", "1"), ("1 What do you want to sync?", locked))
    second = setup.asked() or ""
    with sync.github.changing() as held:
        held["projects"][locked]["can_update"] = True
    setup.type("")
    taken = setup.asked() or ""
    setup.stopped(True)

    assert " ".join(first.split()) == f"Reading acme/read-only as {LOGIN} ... not taken: {LOGIN} may not write issues in acme/read-only: a sync needs the right to push there or to triage its issues. Enter reads it again."
    assert " ".join(second.split()) == f"Reading {locked} as {LOGIN} ... not taken: {LOGIN} may not change the GitHub Project {locked}, which a sync of it needs. Enter reads it again."
    assert taken.startswith(f'  Reading {locked} as {LOGIN} ...\n  ok: {locked} "Locked", no issues yet\n')
    assert [[one.op for one in sync.github.requests() if one.op == op] for op in ("user", "repository", "project")] == [["user"], ["repository"] * 2, ["project"] * 2]


def test_an_answer_that_github_refused_sends_nothing_else_a_second_time(sync, started, isolated, tmp_path):
    """Rules 930 and 931: where GitHub refuses a read, as for a repository that it does not know, setup keeps
    every answer that it holds: the summary that follows asks for the login, the first repository, its issue
    statuses and the list of its issues again, and none of them is sent a second time. The repository that is
    typed next is read as any other."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(DOCS)
    sync.github.issue(REPO, "Search is slow")
    setup = started()

    at_the_summary(setup)
    setup.type("4")
    said = setup.answers(("4 In which repository is a new issue on GitHub created?", "acme/wrok"), ("", DOCS), GITHUB_GETS, ("Which product does a new issue in CoDuck get?", ""), CODUCK_GETS)
    block = at_the_summary(setup, [])
    before = sync.github.requests()
    setup.type("n")
    ran = setup.closed()

    assert " ".join(said[1].split()) == f"Reading acme/wrok as {LOGIN} ... not taken: {LOGIN} cannot read acme/wrok: GitHub knows no such repository. Check the name, or the login of gh with gh auth status; Enter reads it again."
    assert line_of(block, 4) == f"created on both sides: in CoDuck in {PRODUCT}, on GitHub in {DOCS}"
    assert [(one.op, one.path.partition("?")[0]) for one in before if one.op == "repository"] == [("repository", f"repos/{REPO}"), ("repository", "repos/acme/wrok"), ("repository", f"repos/{DOCS}")]
    assert (sent_twice(before), [one.op for one in before].count("issues"), ran.status) == ([], 1, 0)


def test_the_return_key_reads_again_what_github_refused_at_any_question(sync, started, isolated, tmp_path):
    """Rule 930: after a read that GitHub refused, the return key makes that read again, wherever it was made,
    and takes nothing else: no line is kept as it stood and nothing is saved by it. At a line whose question
    asked for the repository, the return key reads the same repository again. Where the read was for the rows of
    a question, as the labels of the repository, the prompt comes alone: the return key reads them again, and
    then the question comes; any other answer leaves the line as it was, and the summary comes again."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo("acme/read-only", permission="read")
    setup = started()
    at_the_summary(setup)

    setup.type("4")
    setup.answers(("4 In which repository is a new issue on GitHub created?", "acme/read-only"))
    refused = setup.asked() or ""
    sync.github.repo("acme/read-only")
    setup.type("")
    setup.answers(GITHUB_GETS, ("Which product does a new issue in CoDuck get?", ""), CODUCK_GETS)
    after_line_4 = at_the_summary(setup, [])
    sync.github.refuse("labels", 500, "Server Error", times=2)
    setup.type("3")
    setup.answers(PICKED, ("Which issues?", "3"))
    unread = [setup.asked() or ""]
    setup.type("")
    unread.append(setup.asked() or "")
    setup.type("")
    setup.answers(("Which label?", "search"), ("Where must an issue carry it?", ""), ("Another rule for which issues?", ""))
    with_the_rule = at_the_summary(setup, [])
    sync.github.refuse("milestones", 500, "Server Error")
    setup.type("3")
    setup.answers(PICKED, ("Which issues?", "4"))
    left = setup.asked() or ""
    setup.type("no")
    last = at_the_summary(setup, [])
    setup.type("n")
    ran = setup.closed()

    reading = f"Reading the labels of {REPO} ... not taken: gh cannot read the labels of {REPO} now: GitHub answered 500: Server Error. Enter reads it again."
    assert " ".join(refused.split()).endswith(f"not taken: {LOGIN} may not write issues in acme/read-only: a sync needs the right to push there or to triage its issues. Enter reads it again.")
    assert line_of(after_line_4, 4) == f"created on both sides: in CoDuck in {PRODUCT}, on GitHub in acme/read-only"
    assert [" ".join(block.split()) for block in unread] == [reading] * 2
    assert line_of(with_the_rule, 3).startswith("on both sides those with the label search:")
    assert " ".join(left.split()) == f"Reading the milestones of {REPO} ... not taken: gh cannot read the milestones of {REPO} now: GitHub answered 500: Server Error. Enter reads it again."
    assert (question(last), line_of(last, 3)) == (SET_UP.strip(), line_of(with_the_rule, 3))
    assert [one.op for one in sync.github.requests()].count("labels") == 3
    assert (ran.status, ran.err, ran.out.endswith(NOTHING), registered()) == (0, "", True, {})


@pytest.mark.parametrize("what", ["the repository of line 4", "the GitHub Project of line 1"])
def test_the_return_key_reads_again_an_answer_that_setup_held_before_it_was_typed(sync, started, isolated, tmp_path, what):
    """Rule 930: `Enter reads it again` is true also of an answer of GitHub that setup held before the user typed
    what asks for it. After a yes that the checks did not take, setup holds what GitHub answered then, as a
    repository in which the login may not write issues, or a GitHub Project that the login may not change. Once
    that is mended on GitHub, the same address typed at its line is not taken, from what setup holds and with no
    request; the return key then sends that one request again, and nothing else a second time, and the address
    is taken. The summary that follows is checked anew, since it was made with the answer that setup forgot: it
    holds no refusal, and the next yes saves the sync config."""
    boards(isolated, sync)
    setup = started()
    if what == "the repository of line 4":
        at_the_summary(setup)
        setup.type("4")
        setup.answers(("4 In which repository is a new issue on GitHub created?", DOCS), GITHUB_GETS, ("Which product does a new issue in CoDuck get?", ""), CODUCK_GETS)
        at_the_summary(setup, [])
        thing, right, lost, op, name = ("repos", DOCS), "permission", "read", "repository", "work"
        line, typed, rest = "4", ("4 In which repository is a new issue on GitHub created?", DOCS), [GITHUB_GETS, ("Which product does a new issue in CoDuck get?", ""), CODUCK_GETS]
        by_the_checks = f"line 4: {LOGIN}, the login of gh, may not write issues in the repository {DOCS}"
        unfit = f"not taken: {LOGIN} may not write issues in {DOCS}: a sync needs the right to push there or to triage its issues. Enter reads it again."
    else:
        at_the_summary(setup, [("What do you want to sync?", BOARD), ("Where does it go in CoDuck?", "2")])
        thing, right, lost, op, name = ("projects", BOARD), "can_update", False, "project", "parser-rewrite"
        line, typed, rest = "1", ("1 What do you want to sync?", BOARD), []
        by_the_checks = f"line 1: {LOGIN}, the login of gh, may not change the GitHub Project {BOARD}"
        unfit = f"not taken: {LOGIN} may not change the GitHub Project {BOARD}, which a sync of it needs. Enter reads it again."
    with sync.github.changing() as hub:
        had = hub[thing[0]][thing[1]][right]
        hub[thing[0]][thing[1]][right] = lost

    setup.type("yes")
    refused = setup.asked() or ""
    with sync.github.changing() as hub:
        hub[thing[0]][thing[1]][right] = had
    by_then = len(sync.github.requests())
    setup.type(line)
    setup.answers(typed)
    held = setup.asked() or ""
    unsent = sync.github.requests()[by_then:]
    setup.type("")
    setup.answers(*rest)
    checked = at_the_summary(setup, [])
    since = sync.github.requests()[by_then:]
    setup.type("yes")
    setup.answers(("Run it now?", "n"))
    ran = setup.closed()

    assert " ".join(refused.partition("  not taken: ")[2].split()).startswith(by_the_checks) and question(refused) == SET_UP.strip()
    assert (" ".join(held.split()), unsent) == (unfit, [])
    assert ([one.op for one in since].count(op), sent_twice(since)) == (1, [])
    assert ("not taken" in checked, "The first sync run would create" in checked, question(checked)) == (False, True, SET_UP.strip())
    assert (ran.status, ran.err, sorted(registered())) == (0, "", [name])


def test_which_issues_is_asked_again_where_its_rule_was_left_after_a_refused_read(sync, started, isolated, tmp_path):
    """Rules 929 and 930: above the number of issues that setup reads without asking, which issues is asked until
    it is answered. Where GitHub refused the read of the labels for a rule, and the user left that rule, the
    question comes again, and setup read no list of issues by then; the list that it reads after the rule
    carries the rule."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    for at in range(1, 6):
        sync.github.issue(REPO, f"Issue {at}", labels=("search",) if at == 1 else ())
    sync.github.refuse("labels", 500, "Server Error")
    setup = started(code=SMALL)
    which = f"Which issues? {REPO} holds 5 that would be synced, and a sync reads each of"

    setup.answers(*FROM_GITHUB, (which, "2"))
    refused = setup.asked() or ""
    setup.type("not now")
    said = setup.answers((which, "2"), ("Which label?", "search"), ("Where must an issue carry it?", "2"))
    before = [one.op for one in sync.github.requests()]
    setup.answers(("Another rule for which issues?", ""))
    block = setup.asked() or ""
    setup.stopped(True)

    assert " ".join(refused.split()) == f"Reading the labels of {REPO} ... not taken: gh cannot read the labels of {REPO} now: GitHub answered 500: Server Error. Enter reads it again."
    assert question(said[0]).startswith(which) and "issues" not in before
    assert line_of(block, 3).startswith(f"of {REPO} the 1 with the label search, closed ones too")
    assert [one.query.get("labels") for one in sync.github.requests() if one.op == "issues"] == ["search"]


def test_a_state_word_of_the_files_is_asked_about_once_the_statuses_are_read(sync, started, isolated, tmp_path):
    """Rules 930 and 931: where GitHub refuses the read of the issue statuses of a repository, its address is not
    taken, and the return key reads it again: the repository, which was read, is not sent a second time, and the
    statuses are. Then the state word of the files that no status stands for is asked about, which has no
    default and cannot be passed over."""
    sync.github.repo(REPO)
    _, start = words_of_files(tmp_path, "doing")
    sync.github.refuse("statuses", 500, "Server Error")
    setup = started()

    setup.answers(*start)
    refused = setup.asked() or ""
    setup.type("")
    asked = setup.asked() or ""
    setup.stopped(True)

    assert " ".join(refused.split()) == f"Reading {REPO} as {LOGIN} ... not taken: gh cannot read the issue statuses of {REPO} now: GitHub answered 500: Server Error. Enter reads it again."
    assert question(asked).startswith(HOLD.format("doing"))
    assert [one.op for one in sync.github.requests()] == ["user", "repository", "statuses", "statuses", "count"]


def test_the_plan_of_an_issue_says_in_one_step_that_it_reads_github(sync, isolated, tmp_path):
    """Rule 931: a read that sends a request says so in one step of progress. The sub-issues of an issue were read
    at its address, so the plan of a first sync run for it asks GitHub only for what else it needs, here whether
    the assignee of an issue on the board can be assigned, and says so before the summary, once."""
    assigned = {"1-fold-accents": sf.issue("Fold accents", product=CLIENT, state="todo", labels=["search"], assignees=["ada"])}
    design(isolated, sync, issues=CLIENT_ISSUES | OTHER_ISSUES | assigned)
    with sync.github.changing() as hub:
        hub["repos"][REPO]["assignable"] = [LOGIN, "ada"]

    ran = piped(sync, tmp_path, ["", "4", EPIC, "n"])

    assert (ran.status, ran.err) == (0, "")
    assert f'  ok: {EPIC} "{TITLE}", open, 12 sub-issues\n  Reading what the first sync run needs from GitHub ...\n  What would be set up:\n' in ran.out
    assert (ran.out.count("Reading what the first sync run needs"), [one.op for one in sync.github.requests()].count("assignable")) == (1, 1)


def pairing(name: str, isolated, sync: gs.Sync, tmp_path: Path) -> str:
    """Makes both sides of one pairing; answers the sync config that pairs them."""
    boards(isolated, sync)
    if name in ("a repository with a product", "a GitHub Project with a project"):
        return WORK_CONFIG if name == "a repository with a product" else REWRITE_CONFIG
    folder = folder_of_files(tmp_path)
    return gs.files_config(folder) if name == "a repository with files" else board_files_config(folder)


@pytest.mark.parametrize("name", ["a repository with a product", "a repository with files", "a GitHub Project with a project", "a GitHub Project with files"])
def test_both_ways_in_give_the_same_sync_config(sync, started, isolated, tmp_path, name):
    """Rule 807: for each pairing, a user who pastes the address on GitHub and one who starts from this machine
    name the same two sides in another order, and the word file prints the same sync config for both, byte for
    byte: the one a user would write by hand. The one that the yes saves holds those bytes."""
    text = pairing(name, isolated, sync, tmp_path)
    data = tomllib.loads(text)

    built = {way: built_by(started(), Robot(data, way, way), register=way == "local") for way in ("github", "local")}

    assert built == {"github": text, "local": text}
    assert (sorted(registered()), kept("local")) == (["local"], text)
