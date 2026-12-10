"""The stand-in for gh of the tests of coduck gh pr checkout, rule 455, and of coduck gh pr watch, rule 529: an
executable gh in a folder of the test, a Python script beside a scenario file, which notes each start with its
arguments, its folder, the variables of gh in its environment and what it could read of its standard input as a line
of JSON in a log beside it; refuses an option that gh pr checkout does not take, as gh does, and prints gh's help for
its -h; answers pr checkout and pr view of the branch from the scenario by running git alone on the test's folders,
and pr list and pr view of a pull request by its number from files it reads at each start, so that a test changes
them while a watch waits; and ends with 64 for anything else. Beside it: a folder that holds a link to git and
nothing else, so that the PATH of a command under test leads to no other gh, nor to anything but git; and the child
Python in which a test of the wait runs the command.

The one test file besides gitfixtures.py where long options may appear, and only in the arguments of gh and git.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

# What the stand-in ends with for anything it does not answer, as a program ends on a wrong use.
UNKNOWN = 64
# The fields of a pull request that coduck pr checkout asks gh pr view for, rule 451.
FIELDS = ("url", "title", "body", "baseRefName", "headRefOid")
# The option of gh pr checkout that puts the pull request into a new worktree at the path it takes, and the one of
# gh pr view that asks for fields as JSON.
WORKTREE = "--worktree"
JSON = "--json"
# The option of gh pr checkout that checks the pull request's head out with a detached HEAD, making no branch.
DETACH = "--detach"
DOUBLE = "-" * 2
# The options gh pr checkout takes, by their long names and their letters, and those of them that take a value; gh
# refuses any other before it does anything, ending with FLAG_ERROR.
CHECKOUT_NAMES = ("branch", "detach", "force", "help", "recurse-submodules", "repo", "worktree")
CHECKOUT_VALUED_NAMES = ("branch", "repo", "worktree")
CHECKOUT_LETTERS = ("R", "b", "f", "h")
CHECKOUT_VALUED_LETTERS = ("R", "b")
FLAG_ERROR = 1
# What gh pr checkout prints on standard output for its -h, ending with 0.
CHECKOUT_HELP = "Check out a pull request in git\n\nUSAGE\n  gh pr checkout [<number> | <url> | <branch>] [flags]\n"
# The child Python of a test of the wait, rule 529: the command as cli.main runs it, with one second between two looks.
WATCHING = "import sys\nfrom coduck import cli, gh\ngh.LOOK_SECONDS = 1\nsys.exit(cli.main(sys.argv[1:]))\n"

# The stand-in runs Python without its site, so that it starts fast and imports nothing of the tests' packages.
STANDIN = """#!{python} -sS
import json
import os
import select
import subprocess
import sys


def unread():
    try:
        ready = select.select([0], [], [], 0)[0]
        return os.read(0, 65536).decode(errors="replace") if ready else None
    except (OSError, ValueError):
        return None


args = sys.argv[1:]
named = {{name: value for name, value in os.environ.items() if name.startswith(("GH_", "GITHUB_"))}}
with open({log!r}, "a") as log:
    log.write(json.dumps({{"args": args, "cwd": os.getcwd(), "env": named, "stdin": unread()}}) + "\\n")
with open({scenario!r}) as kept:
    scenario = json.load(kept)


def git(*given):
    done = subprocess.run([{git!r}, *given], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode != 0:
        sys.stderr.write(done.stderr)
        sys.exit(done.returncode)


def worktree(given):
    for at, arg in enumerate(given):
        if arg == {worktree!r} and at + 1 < len(given):
            return given[at + 1]
        if arg.startswith({worktree!r} + "="):
            return arg.partition("=")[2]
    return None


def fields(given):
    if len(given) == 2 and given[0] == {json_option!r}:
        return given[1].split(",")
    if len(given) == 1 and given[0].startswith({json_option!r} + "="):
        return given[0].partition("=")[2].split(",")
    return None


def wanted(given):
    for at, arg in enumerate(given):
        if arg == {json_option!r} and at + 1 < len(given):
            return given[at + 1].split(",")
        if arg.startswith({json_option!r} + "="):
            return arg.partition("=")[2].split(",")
    return None


def refused_option(given):
    at = 0
    while at < len(given):
        arg, at = given[at], at + 1
        if arg == {double!r}:
            return None
        if arg.startswith({double!r}):
            name = arg[2:].partition("=")[0]
            if name not in {names!r}:
                return "unknown flag: " + {double!r} + name
            at += name in {valued_names!r} and "=" not in arg
        elif arg.startswith("-") and arg != "-":
            for place, letter in enumerate(arg[1:], 2):
                if letter not in {letters!r}:
                    return "unknown shorthand flag: " + repr(letter) + " in " + arg
                if letter in {valued_letters!r}:
                    at += place == len(arg)
                    break
    return None


def helped(given):
    before = given[: given.index({double!r})] if {double!r} in given else given
    return "-h" in before or {double!r} + "help" in before


def cut(answer, asked):
    if isinstance(answer, dict):
        return {{key: value for key, value in answer.items() if key in asked}}
    if isinstance(answer, list):
        return [cut(one, asked) if isinstance(one, dict) else one for one in answer]
    return answer


def reply(path, asked):
    if asked is None or not os.path.exists(path):
        return
    with open(path) as kept:
        given = json.load(kept)
    if given["code"] == 0:
        answer = given["answer"]
        sys.stdout.write(answer if isinstance(answer, str) else json.dumps(cut(answer, asked)) + "\\n")
    sys.stderr.write(given["words"])
    sys.exit(given["code"])


if args[:2] == ["pr", "checkout"]:
    wrong = refused_option(args[2:])
    if wrong is not None:
        sys.stderr.write(wrong + "\\n")
        sys.exit({flag_error})
    if helped(args[2:]):
        sys.stdout.write({checkout_help!r})
        sys.exit(0)
checkout, view = scenario["checkout"], scenario["view"]
if args[:2] == ["pr", "checkout"] and checkout is not None:
    if checkout["code"] != 0:
        sys.stderr.write(checkout["words"])
        sys.exit(checkout["code"])
    branch, path = checkout["branch"], worktree(args[2:])
    detached = {detach!r} in args[2:]
    made = [{detach!r}] if detached else ["-b", branch]
    if path is None:
        git("checkout", "-q", *made, checkout["commit"])
    else:
        git("worktree", "add", "-q", *made, path, checkout["commit"])
    if detached:
        sys.exit(0)
    for key in ("remote", "merge"):
        if checkout[key] is not None:
            git("config", "branch." + branch + "." + key, checkout[key])
    sys.stderr.write("Switched to a new branch '" + branch + "'\\n")
    sys.exit(0)
asked = fields(args[2:]) if args[:2] == ["pr", "view"] else None
if asked is not None and view is not None:
    if view["code"] == 0:
        pull = view["pull"]
        print(json.dumps({{key: value for key, value in pull.items() if key in asked}} if isinstance(pull, dict) else pull))
    sys.stderr.write(view["words"])
    sys.exit(view["code"])
if args[:2] == ["pr", "list"]:
    reply({listed!r}, wanted(args[2:]))
if args[:2] == ["pr", "view"] and args[2:3] and args[2].isdigit():
    reply(os.path.join({folder!r}, "view-" + args[2] + ".json"), wanted(args[3:]))
sys.stderr.write("the stand-in for gh does not know: " + " ".join(args) + "\\n")
sys.exit({unknown})
"""


@dataclass(frozen=True)
class Checkout:
    """What the stand-in's gh pr checkout does: it makes the branch at the commit, in the folder it runs in, or in a new
    worktree at the path that the option worktree among its arguments gives, sets the branch's remote and merge where
    they are given, as gh sets the branch's upstream, and says that it switched; with the option detach among its
    arguments it checks the commit out with a detached HEAD instead, making no branch and saying nothing; with a code
    other than 0 it does nothing but write the words, and ends with the code."""

    branch: str
    commit: str
    remote: str | None = None
    merge: str | None = None
    code: int = 0
    words: str = ""


@dataclass(frozen=True)
class View:
    """What the stand-in's gh pr view answers when it is asked for fields as JSON: with code 0, the fields asked of the
    pull request where it is a JSON object, or else the pull request as it is; with another code nothing on standard
    output; the words on standard error either way; and then it ends with the code."""

    pull: object
    code: int = 0
    words: str = ""


@dataclass(frozen=True)
class Reply:
    """What the stand-in's pr list, or its pr view of a pull request by its number, answers when it is asked for
    fields as JSON: with code 0, the JSON of the answer, each pull request in it cut to the fields asked, or a string
    as it is, which need be no JSON; with another code nothing on standard output; the words on standard error either
    way; and then it ends with the code."""

    answer: object
    code: int = 0
    words: str = ""


@dataclass(frozen=True)
class Start:
    """One start of the stand-in: the arguments gh was given, the folder it ran in, resolved, the variables of its
    environment whose names start with GH_ or GITHUB_, and what it read of its standard input without waiting, None
    where reading would have waited or there was none to read."""

    args: list[str]
    cwd: Path
    env: dict[str, str] = field(default_factory=dict)
    stdin: str | None = None


def real_git() -> str:
    """The git of the tests' own PATH, which the stand-in runs by its full path."""
    found = shutil.which("git")
    assert found is not None, "the tests need git on their PATH"
    return str(Path(found).resolve())


def only_git(folder: Path) -> Path:
    """A folder that holds a link to git and nothing else, the PATH of a command that must find no gh; answers it."""
    folder.mkdir(parents=True)
    (folder / "git").symlink_to(real_git())
    return folder


@dataclass(frozen=True)
class Gh:
    """The stand-in in its folder, and the folder that holds git alone, which follows it on the PATH."""

    folder: Path
    git_folder: Path

    @property
    def program(self) -> Path:
        return self.folder / "gh"

    @property
    def scenario(self) -> Path:
        return self.folder / "scenario.json"

    @property
    def log(self) -> Path:
        return self.folder / "starts.jsonl"

    def env(self) -> dict[str, str]:
        """The environment overrides of a command under test: a PATH of the stand-in first, then git alone."""
        return {"PATH": f"{self.folder}{os.pathsep}{self.git_folder}"}

    def play(self, checkout: Checkout | None = None, view: View | None = None) -> None:
        """Gives the stand-in the scenario it answers from: pr checkout and pr view, each answered by nothing where it
        is None, so that it ends as it does for anything it does not know."""
        self.scenario.write_text(json.dumps({"checkout": None if checkout is None else asdict(checkout), "view": None if view is None else asdict(view)}))

    @property
    def listed(self) -> Path:
        return self.folder / "list.json"

    def viewed(self, number: int) -> Path:
        return self.folder / f"view-{number}.json"

    def lists(self, reply: Reply) -> None:
        """Gives what the stand-in's pr list answers from its next start on, for any repository and branch."""
        written(self.listed, reply)

    def views(self, number: int, reply: Reply) -> None:
        """Gives what the stand-in's pr view of the pull request of the number answers from its next start on."""
        written(self.viewed(number), reply)

    def starts(self) -> list[Start]:
        """Every start of the stand-in, in the order they came."""
        if not self.log.exists():
            return []
        return [Start(found["args"], Path(found["cwd"]).resolve(), found.get("env", {}), found.get("stdin")) for found in map(json.loads, self.log.read_text().splitlines())]


def written(path: Path, reply: Reply) -> None:
    """Writes the reply whole in one step, since a watch may start gh while a test changes what it answers."""
    staged = path.with_name(f"{path.name}.new")
    staged.write_text(json.dumps(asdict(reply)))
    staged.replace(path)


def stand_in(folder: Path, checkout: Checkout | None = None, view: View | None = None) -> Gh:
    """Writes the stand-in for gh into the folder, which it makes, beside its scenario, and a folder that holds git
    alone beside it; answers the two."""
    folder.mkdir(parents=True)
    made = Gh(folder, only_git(folder.with_name(f"{folder.name}-git")))
    made.play(checkout, view)
    made.program.write_text(
        STANDIN.format(
            python=sys.executable,
            log=str(made.log),
            scenario=str(made.scenario),
            git=real_git(),
            worktree=WORKTREE,
            json_option=JSON,
            detach=DETACH,
            unknown=UNKNOWN,
            double=DOUBLE,
            names=CHECKOUT_NAMES,
            valued_names=CHECKOUT_VALUED_NAMES,
            letters=CHECKOUT_LETTERS,
            valued_letters=CHECKOUT_VALUED_LETTERS,
            flag_error=FLAG_ERROR,
            checkout_help=CHECKOUT_HELP,
            listed=str(made.listed),
            folder=str(made.folder),
        )
    )
    made.program.chmod(0o755)
    return made


def watching(*args: object) -> list[str]:
    """The command line of the child Python in which a test of the wait runs coduck with the arguments given, looking
    every second, rule 529."""
    return [sys.executable, "-c", WATCHING, *map(str, args)]


def pull_request(number: int, title: str, body: str, base: str, head: str, branch: str, repository: str = "https://example.test/coduck") -> dict:
    """A pull request of the repository given, by default the product's on example.test, as gh pr view gives its
    fields, with some that coduck does not ask for."""
    return {"number": number, "url": f"{repository}/pull/{number}", "title": title, "body": body, "baseRefName": base, "headRefOid": head, "headRefName": branch, "state": "OPEN"}


def asked_fields(args: list[str]) -> list[str] | None:
    """The fields a start of gh pr view with the option json alone asks for, None for any other start."""
    if args[:2] != ["pr", "view"]:
        return None
    given = args[2:]
    if len(given) == 2 and given[0] == JSON:
        return given[1].split(",")
    if len(given) == 1 and given[0].startswith(f"{JSON}="):
        return given[0].partition("=")[2].split(",")
    return None
