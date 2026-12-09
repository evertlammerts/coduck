"""What the tests of joining a state repository and of the letters of its instances share, rules 400 to 404, 408 and
465: another machine, a state folder of its own that coduck state join and the commands of the test run in, read for the
folder, the letter and current a join leaves there; the first instance, whose state goes to a bare repository of the
test's folder by coduck state remote set; a remote made by plumbing with the files given; the commits that take a
letter; and the words of the join. No remote is ever reached but by a path of this machine."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import gitfixtures as g
import logfixtures as lf
import remotefixtures as rf
import statefixtures as sf
from conftest import CoDuck, Result

NAME = "team"
DEFAULT = "default"
LETTER = "letter"
CURRENT = "current"
REPOSITORIES = "repositories"
MAIN = sf.MAIN
# The forms of the file letter, rule 403: a letter taken, or a join that has not taken one yet with its instance's id.
TAKEN = re.compile(r"([b-z])\n")
PENDING = re.compile(r"pending ([0-9a-f]{32})\n")
# What instances/LETTER on main holds, rule 401: the id of the instance that took the letter and when.
HELD = re.compile(r"id: ([0-9a-f]{32})\nat: (\S+)\n")
MAKE = "make instance "
# Rule 406: the names of state repositories, of a to z, digits and single hyphens, at most 40 characters.
NAMED = re.compile(r"(?=[a-z0-9-]{1,40}\Z)[a-z0-9]+(?:-[a-z0-9]+)*")
LETTERS = "bcdefghijklmnopqrstuvwxyz"
# The products, an issue and a project that holds it, of the first instance, with the product of the repos of the
# tests.
FILES = lf.FILES
ISSUE = lf.ISSUE


def joined(name: str, url: object, letter: str, old: str = DEFAULT) -> str:
    """Rule 465: what a join that took its letter prints."""
    return f"joined {name} from {url} as instance {letter}; it is the current state repository now\na server started before serves {old} until it is started again\n"


def first_line(name: str, url: object, letter: str) -> str:
    """Rule 465: what a join prints that took its letter and found NAME current already."""
    return f"joined {name} from {url} as instance {letter}; it is the current state repository now\n"


def again(name: str, url: object) -> str:
    """Rule 465: how the words of a join that did not finish end."""
    return f"run coduck state join {name} {url} again to finish it"


@dataclass
class Machine:
    """Another machine: a state folder of its own, in XDG_STATE_HOME, that every command it runs works in, with git
    reaching nothing but paths of this machine."""

    coduck: CoDuck
    state: Path
    cwd: Path

    @property
    def env(self) -> dict[str, str | None]:
        return rf.configured() | {"XDG_STATE_HOME": str(self.state)}

    @property
    def folder(self) -> Path:
        """The state folder of the machine, rule 405."""
        return self.state / "coduck"

    def repository(self, name: str = NAME) -> Path:
        """The folder of the state repository NAME, rule 405: the state folder for default, repositories/NAME/ else."""
        return self.folder if name == DEFAULT else self.folder / REPOSITORIES / name

    def store(self, name: str = NAME) -> Path:
        return self.repository(name) / sf.FOLDER

    def letter(self, name: str = NAME) -> str | None:
        """What the file letter of the state repository holds, None where there is none."""
        found = self.repository(name) / LETTER
        return found.read_text() if found.exists() else None

    def pending_id(self, name: str = NAME) -> str:
        """The instance id of a join that has not taken its letter yet, as its file letter holds it."""
        text = self.letter(name)
        found = PENDING.fullmatch(text or "")
        assert found is not None, f"the letter of {name} holds {text!r}, which is no pending letter"
        return found[1]

    def current(self) -> str | None:
        """What the file current of the machine holds, None where there is none."""
        found = self.folder / CURRENT
        return found.read_text() if found.exists() else None

    def installed(self) -> list[str]:
        """Every entry of the folder repositories/ of the machine, those that are no state repository among them."""
        found = self.folder / REPOSITORIES
        return sorted(entry.name for entry in found.iterdir()) if found.is_dir() else []

    def named(self) -> list[str]:
        """The folders of repositories/ whose names rule 406 takes, the state repositories other than default."""
        return [name for name in self.installed() if NAMED.fullmatch(name) and (self.folder / REPOSITORIES / name).is_dir()]

    def kept(self, joined: bool = False) -> dict[str, bytes]:
        """Every file of the state folder of the machine, by its path there, with its bytes; with joined, only current
        and those of repositories/."""
        if not self.folder.is_dir():
            return {}
        found = {str(path.relative_to(self.folder)): path.read_bytes() for path in sorted(self.folder.rglob("*")) if path.is_file()}
        return {path: data for path, data in found.items() if path == CURRENT or path.startswith(f"{REPOSITORIES}/")} if joined else found

    def run(self, *args: object, env: Mapping[str, str | None] | None = None, cwd: Path | None = None, timeout: float = 60) -> Result:
        return self.coduck(cwd or self.cwd, *args, env=self.env | dict(env or {}), timeout=timeout)

    def ok(self, *args: object, env: Mapping[str, str | None] | None = None, cwd: Path | None = None) -> Result:
        result = self.run(*args, env=env, cwd=cwd)
        assert result.status == 0, f"coduck {' '.join(map(str, args))} exited with {result.status}: {result.err.strip()}"
        return result

    def join(self, url: object, name: str = NAME, env: Mapping[str, str | None] | None = None) -> Result:
        return self.run("state", "join", name, url, env=env)

    def spawn_join(self, url: object, name: str = NAME, env: Mapping[str, str | None] | None = None) -> subprocess.Popen[str]:
        return self.coduck.spawn(self.cwd, "state", "join", name, url, env=self.env | dict(env or {}))

    def stopper(self, name: str = NAME) -> lf.Stopper:
        """The stand-in for git of logfixtures, in a folder of the machine's own, which watches the fetch, the push
        and every ref move of a join."""
        return lf.Stopper(self.state.parent / f"{self.state.name}-git", self.repository(name) / lf.LOG, watched=("fetch", "push", "update-ref"))


def machine(coduck: CoDuck, tmp_path: Path, label: str = "second") -> Machine:
    """A machine of the test, its state folder still empty, and a folder of its own to run in, inside no repository."""
    cwd = tmp_path / f"{label}-work"
    cwd.mkdir(parents=True)
    return Machine(coduck, tmp_path / f"{label}-state", cwd)


def here(coduck: CoDuck, isolated: sf.Isolated, tmp_path: Path) -> Machine:
    """The machine of the test's own state folder, which the first instance is."""
    return Machine(coduck, isolated.state, tmp_path)


def shared(coduck: CoDuck, isolated: sf.Isolated, tmp_path: Path, files: Mapping[str, sf.File] = FILES, name: str = "shared.git") -> Path:
    """The first instance: the default state repository of the test's own state folder with the files given, which
    coduck state remote set then pushes to a bare repository of the test's folder; answers that remote."""
    sf.seed(isolated, files, remote=False)
    return lf.remote_set(coduck, tmp_path, tmp_path, name)


def remote_of(tmp_path: Path, files: Mapping[str, sf.File] | None, name: str) -> Path:
    """A bare repository of the test's folder, its main one commit of the files given made by plumbing, or empty with
    None; answers its path."""
    path = g.init_bare(tmp_path / "remotes" / name)
    if files is not None:
        commit = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, {}, files)), [], "Bring in the files\n", sf.HAND, sf.T0)
        g.git(path, "update-ref", MAIN, commit, "")
    return path


def by_hand_at(remote: Path, files: Mapping[str, sf.File | None]) -> str:
    """A commit of main at the remote made by hand, the files given on its tree, None taking one away."""
    old = g.commit_of(remote, MAIN)
    made = lf.main_commit(remote, old, files)
    g.git(remote, "update-ref", MAIN, made, old)
    return made


def field(text: str, key: str) -> str | list[str] | None:
    """The value of the field of a file's header, or its items for a list, None where the header has no such field."""
    found = [f for f in sf.coduck_module("tasks").parse_header(text).fields if f.key == key]
    return None if not found else found[0].value if found[0].items is None else list(found[0].items)


def instance_file(instance: str, at: str = "2026-12-08T09:00:00+00:00") -> str:
    """The file instances/LETTER of an instance that took that letter, as a join writes it."""
    return f"id: {instance}\nat: {at}\n"


def held_by(remote: Path, letter: str) -> str:
    """The instance id that instances/LETTER on the remote's main names."""
    text = sf.file_at(remote, f"instances/{letter}")
    found = HELD.fullmatch(text)
    assert found is not None, f"instances/{letter} holds {text!r}"
    return found[1]


def made_instances(path: Path) -> list[str]:
    """Every commit that takes a letter which any ref of the repository at path reaches, the copies and the incoming
    refs among them, oldest first."""
    tips = sorted(set(g.refs(path, "refs/").values()))
    if not tips:
        return []
    out = g.git(path, "log", lf.LONG + "format=%H %s", lf.LONG + "reverse", *tips)
    found = [line.partition(" ") for line in out.splitlines()]
    return [sha for sha, _, subject in found if subject.startswith(MAKE)]


def since(path: Path, base: str) -> list[str]:
    """The subjects of the commits of main at path after base, oldest first."""
    return g.git(path, "log", lf.LONG + "format=%s", lf.LONG + "reverse", f"{base}..{MAIN}").splitlines()
