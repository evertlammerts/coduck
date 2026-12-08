"""The stand-in for gh of the tests of coduck pr checkout, rule 455: an executable gh in a folder of the test, a Python
script beside a scenario file, which notes each start with its arguments and its folder as a line of JSON in a log
beside it, answers pr checkout and pr view from the scenario by running git alone on the test's folders, and ends with
64 for anything else; and a folder that holds a link to git and nothing else, so that the PATH of a command under test
leads to no other gh, nor to anything but git.

The one test file besides gitfixtures.py where long options may appear, and only in the arguments of gh and git.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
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

# The stand-in runs Python without its site, so that it starts fast and imports nothing of the tests' packages.
STANDIN = """#!{python} -sS
import json
import os
import subprocess
import sys

args = sys.argv[1:]
with open({log!r}, "a") as log:
    log.write(json.dumps({{"args": args, "cwd": os.getcwd()}}) + "\\n")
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
class Start:
    """One start of the stand-in: the arguments gh was given and the folder it ran in, resolved."""

    args: list[str]
    cwd: Path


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

    def starts(self) -> list[Start]:
        """Every start of the stand-in, in the order they came."""
        if not self.log.exists():
            return []
        return [Start(found["args"], Path(found["cwd"]).resolve()) for found in map(json.loads, self.log.read_text().splitlines())]


def stand_in(folder: Path, checkout: Checkout | None = None, view: View | None = None) -> Gh:
    """Writes the stand-in for gh into the folder, which it makes, beside its scenario, and a folder that holds git
    alone beside it; answers the two."""
    folder.mkdir(parents=True)
    made = Gh(folder, only_git(folder.with_name(f"{folder.name}-git")))
    made.play(checkout, view)
    made.program.write_text(STANDIN.format(python=sys.executable, log=str(made.log), scenario=str(made.scenario), git=real_git(), worktree=WORKTREE, json_option=JSON, detach=DETACH, unknown=UNKNOWN))
    made.program.chmod(0o755)
    return made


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
