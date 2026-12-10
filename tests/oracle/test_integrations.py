"""Rules 547 to 551: an integration is a command group at the top of the tree named after its program, gh or herdr,
whose code is the one module of that name, the only one that runs the program, using the standard library and
CoDuck's own modules alone; a command that runs its program refuses without it before anything else, and one that
runs none needs none; a command of an integration that reads no state repository finishes nothing of the log of
actions and reads no screen name; and the help says what each integration runs."""

import ast
import importlib
import os
import select
import signal
import socket
import sys
import time
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

import commandcases as cc
import ghfixtures as gh
import logfixtures as lf
import statefixtures as sf
from conftest import CLIUSER, WEBUSER, git_config

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "src" / "coduck"
PROGRAMS = ("gh", "herdr")
GROUPS = (("gh",), ("gh", "pr"), ("herdr",), ("herdr", "marks"))
# The calls that start a program or look one up on the PATH, by the name of their function.
STARTERS = {"run", "Popen", "call", "check_call", "check_output", "which", "bounded", "execv", "execvp", "execvpe", "spawnv", "spawnvp", "create_subprocess_exec"}
NO_GH = "runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login"
NO_HERDR = "runs herdr, the terminal workspace for coding agents, which HERDR_BIN_PATH does not name and the PATH does not hold; install it from https://herdr.dev"
EQUAL_NAMES = git_config({CLIUSER: "Eva", WEBUSER: "eva"})
SESSION = "author-session"
REPOSITORY, HEAD = "owner/lantern", "owner:split-height"
DESCRIPTIONS = {
    ("gh",): "Commands that run gh, GitHub's command line program, with the credentials you gave it: the pull requests of repositories on github.com. gh must be on the PATH.",
    ("herdr",): "Commands that work with herdr, the terminal workspace for coding agents: the marks of each session's open reviews in herdr's sidebar and under its chat, and the discussion of one thread of a review in a new tab. herdr must be on the PATH or named by HERDR_BIN_PATH.",
}
ONE_LINES = {
    (): {"gh": "work with pull requests on GitHub through gh", "herdr": "show reviews in herdr and discuss a thread in a new tab"},
    ("gh", "pr"): {"checkout": "check out a pull request with gh and open its review", "link": "print the address that opens a pull request filled in", "watch": "say how a branch's pull request stands, or wait for news on it"},
    ("herdr",): {"discuss": "discuss one thread in a new tab of herdr"},
    ("herdr", "marks"): {"watch": "keep the marks of the reviews in herdr current", "once": "set the marks once", "line": "print the reviews of a session for its status line"},
}
# A herdr that notes each start and refuses it, so that a command that runs herdr gets past its check and on.
HERDR = """#!{python} -sS
import sys
with open({log!r}, "a") as log:
    log.write(" ".join(sys.argv[1:]) + "\\n")
sys.stderr.write("the stand-in for herdr refuses everything\\n")
sys.exit(1)
"""


def without_herdr() -> dict[str, str | None]:
    """The environment overrides that take every variable herdr sets in its panes away, so that no herdr of the
    machine the tests run on is ever reached."""
    return dict.fromkeys((name for name in os.environ if name.startswith("HERDR_")), None)


@pytest.fixture
def dead_port() -> Iterator[int]:
    """A port of 127.0.0.1 that a socket holds without listening, so that a request there is refused at once and no
    server of the machine answers it."""
    held = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    held.bind(("127.0.0.1", 0))
    try:
        yield held.getsockname()[1]
    finally:
        held.close()


def herdr_stand_in(folder: Path) -> Path:
    """Writes a herdr into the folder, which it makes, that notes its starts in starts.txt beside it; answers the
    folder."""
    folder.mkdir(parents=True)
    program = folder / "herdr"
    program.write_text(HERDR.format(python=sys.executable, log=str(folder / "starts.txt")))
    program.chmod(0o755)
    return folder


def imported_from_outside(path: Path) -> set[str]:
    """The top level packages a module imports that are neither of the standard library nor CoDuck's."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return {name for name in found if name not in sys.stdlib_module_names and name != "coduck"}


def programs_run(path: Path) -> set[str]:
    """The programs of PROGRAMS a module runs or looks for: one whose name is the first element of a list given to any
    call, or the first argument of a call of STARTERS, alone or first in a list or a tuple; and herdr where the module
    names the variable HERDR_BIN_PATH. A tuple of words given to another call, as a row of the tree, runs nothing."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Constant) and node.value == "HERDR_BIN_PATH":
            found.add("herdr")
        if not isinstance(node, ast.Call) or not node.args:
            continue
        first = node.args[0]
        function = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
        head = first.elts[0] if isinstance(first, ast.List | ast.Tuple) and first.elts else first
        if isinstance(head, ast.Constant) and isinstance(head.value, str) and head.value in PROGRAMS and (isinstance(first, ast.List) or function in STARTERS):
            found.add(head.value)
    return found


def flat(text: str) -> str:
    return " ".join(text.split())


# Rule 547.


def test_each_integration_is_a_group_named_after_its_program(coduck, tmp_path):
    """gh and herdr stand at the top of the tree, every command of each starts with its program's name, each part of
    them that holds verbs is a group of the command with a help of its own, and each has its one module, named after
    the program, which imports nothing but the standard library and CoDuck, so that the package adds no dependency."""
    cli = importlib.import_module("coduck.cli")
    commands = {program: [one.words for one in cc.TREE if one.words[0] == program] for program in PROGRAMS}

    helped = {group: coduck(tmp_path, *group, "-h", env=without_herdr()) for group in GROUPS}

    assert [program for program in PROGRAMS if program not in cc.TOP] == []
    assert [group for group in GROUPS if group not in cli.GROUPS] == []
    assert [words for words in (*commands["gh"], *commands["herdr"]) if words not in cli.ROWS] == []
    assert {group: (ran.status, ran.err) for group, ran in helped.items()} == dict.fromkeys(GROUPS, (0, ""))
    assert [program for program in PROGRAMS if not (MODULES / f"{program}.py").is_file()] == []
    assert {program: sorted(imported_from_outside(MODULES / f"{program}.py")) for program in PROGRAMS} == {program: [] for program in PROGRAMS}
    assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"] == []


def test_only_the_module_of_an_integration_runs_its_program():
    """No module of CoDuck but gh.py names gh as a program to run or to look for, and none but herdr.py herdr; each of
    the two names its own."""
    found = {path.name: programs for path in sorted(MODULES.glob("*.py")) if (programs := programs_run(path))}

    assert found == {"gh.py": {"gh"}, "herdr.py": {"herdr"}}


# Rule 549.


def test_a_command_that_runs_its_program_refuses_without_it_before_anything_else(coduck, isolated, dead_port, tmp_path):
    """Each of the five commands that run gh or herdr, on a PATH of git alone and with no variable of herdr, is refused
    with exit 1 in the words that name the program and where to install it, before anything else: before the screen
    names, which are equal here, before a product or an address that would be refused, and before the state folder is
    made."""
    alone = str(gh.only_git(tmp_path / "git-alone"))
    asked = {
        ("gh", "pr", "checkout"): ("-p", "nothing", "12"),
        ("gh", "pr", "watch"): ("-R", REPOSITORY, "-H", HEAD),
        ("herdr", "discuss"): ("nowhere",),
        ("herdr", "marks", "watch"): ("-p", str(dead_port)),
        ("herdr", "marks", "once"): ("-p", str(dead_port)),
    }

    refused = {words: coduck(tmp_path, *words, *args, env={"PATH": alone, **EQUAL_NAMES, **without_herdr()}, timeout=20) for words, args in asked.items()}

    said = {words: f"coduck: coduck {' '.join(words)} {NO_GH if words[0] == 'gh' else NO_HERDR}\n" for words in asked}
    assert {words: (ran.status, ran.out, ran.err) for words, ran in refused.items()} == {words: (1, "", said[words]) for words in asked}
    assert not isolated.state.exists()


def test_a_command_that_runs_no_program_needs_none(coduck, note, tmp_path):
    """gh pr link makes its address without gh, and herdr marks line its line without herdr."""
    alone = {"PATH": str(gh.only_git(tmp_path / "git-alone")), **without_herdr()}
    description = note("Splits the height of the pane.\n")

    linked = coduck(tmp_path, "gh", "pr", "link", "-R", REPOSITORY, "-b", "main", "-H", HEAD, "-t", "Split the height", description, env=alone)
    lined = coduck(tmp_path, "herdr", "marks", "line", SESSION, "120", "0", env=alone)

    assert (linked.status, linked.err) == (0, "")
    assert linked.out.startswith(f"https://github.com/{REPOSITORY}/compare/main...{HEAD}?") and linked.out.count("\n") == 1
    assert (lined.status, lined.out, lined.err) == (0, "", "")


# Rule 550.


def watched_until_it_speaks(coduck, cwd: Path, words: tuple[str, ...], env: dict[str, str | None], started: Path) -> str:
    """Starts a loop that runs until it is stopped, waits until it says something on standard error or starts herdr,
    either of which comes after the recovery of the log a command runs as it starts, then interrupts it; answers what
    it said."""
    proc = coduck.spawn(cwd, *words, env=env)
    assert proc.stderr is not None
    said = ""
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not said and not started.exists() and proc.poll() is None:
        if select.select([proc.stderr], [], [], 0.1)[0]:
            said = proc.stderr.readline()
    waited = bool(said) or started.exists() or proc.poll() is not None
    proc.send_signal(signal.SIGINT)
    ended = coduck.finish(proc, timeout=20)
    assert waited, "the watch neither said anything nor started herdr within 20 seconds"
    return said + ended.err


def test_a_command_that_reads_no_state_repository_takes_no_lock_of_the_log(coduck, isolated, note, dead_port, tmp_path):
    """gh pr link, gh pr watch, herdr marks watch, herdr marks once and herdr marks line run no recovery of the log of
    actions, so a log that ends in a record cut short, which any other command cuts back, stays as it is after each;
    and none reads the screen names, which are equal here. Each gets past its check of its program: gh and herdr are
    stand-ins that refuse what they are asked."""
    sf.seed(isolated, lf.FILES)
    coduck.ok(tmp_path, "issue", "comment", lf.ISSUE, note("Pending in the log."))
    log = lf.log_file()
    frame = lf.framed({"kind": "entry", "format": lf.FORMAT, "entry": lf.entries(log)[-1] | {"id": "f" * 32}})
    log.write_bytes(log.read_bytes() + frame[: len(frame) - 1])
    torn = log.read_bytes()
    gh_in = gh.stand_in(tmp_path / "gh")
    herdr_in = herdr_stand_in(tmp_path / "herdr")
    env = {"PATH": os.pathsep.join(map(str, (herdr_in, gh_in.folder, gh_in.git_folder))), **EQUAL_NAMES, **without_herdr()}
    port = ("-p", str(dead_port))
    once = {
        ("gh", "pr", "link"): ("-R", REPOSITORY, "-b", "main", "-H", HEAD, "-t", "Split the height", note("Splits the height.\n")),
        ("gh", "pr", "watch"): ("-R", REPOSITORY, "-H", HEAD),
        ("herdr", "marks", "once"): port,
        ("herdr", "marks", "line"): (SESSION, "120", "0"),
    }

    errors, logs = {}, {}
    for words, args in once.items():
        errors[words] = coduck(tmp_path, *words, *args, env=env, timeout=30).err
        logs[words] = log.read_bytes() == torn
    errors[("herdr", "marks", "watch")] = watched_until_it_speaks(coduck, tmp_path, ("herdr", "marks", "watch", *port), env, herdr_in / "starts.txt")
    logs[("herdr", "marks", "watch")] = log.read_bytes() == torn
    recovered = coduck(tmp_path, "issue", "list")

    assert logs == dict.fromkeys(logs, True)
    assert gh_in.starts() != [], "gh pr watch ran gh"
    assert {words: NO_GH in err or NO_HERDR in err for words, err in errors.items()} == dict.fromkeys(errors, False)
    assert {words: CLIUSER in err for words, err in errors.items()} == dict.fromkeys(errors, False)
    assert recovered.status == 0, recovered.err
    assert log.read_bytes() != torn, "the log was one that recovery cuts back"


# Rule 551.


def test_the_help_of_an_integration_says_what_it_runs(coduck, tmp_path):
    """coduck gh -h and coduck herdr -h say which program their commands run and that it must be found, and each
    integration and each of its commands has its one line where the help lists it."""
    described = {group: coduck(tmp_path, *group, "-h", env=without_herdr()) for group in DESCRIPTIONS}
    listing = {group: coduck(tmp_path, *group, "-h", env=without_herdr()) for group in ONE_LINES}

    assert {group: flat(text) in flat(described[group].out) for group, text in DESCRIPTIONS.items()} == dict.fromkeys(DESCRIPTIONS, True)
    assert {(group, word): f"{word} {line}" in flat(listing[group].out) for group, lines in ONE_LINES.items() for word, line in lines.items()} == {(group, word): True for group, lines in ONE_LINES.items() for word in lines}
