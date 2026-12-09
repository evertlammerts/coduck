"""What the tests of the state repositories of a machine share, rules 405 to 412 and 466: the folders of the state
folder of the test, the state folder itself for the state repository default and repositories/NAME/ for every other;
another state repository made there by the layout rule 405 gives, as a join leaves it, with its remote's URL and its
letter where given; what current holds; every file of a folder with its bytes and its times, to tell that a command
wrote nothing; and the lines coduck state list and coduck state switch print."""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from pathlib import Path

import gitfixtures as g
import statefixtures as sf

DEFAULT = "default"
REPOSITORIES = "repositories"
CURRENT = "current"
LETTER = "letter"
# The files of a state repository that git does not hold, rule 405, beside state.git in its folder.
OWN_FILES = ("actions.log", "write.lock", "clones.json", "letter", "changed")


def state_folder(isolated: sf.Isolated) -> Path:
    """The state folder of the machine, rule 405."""
    return isolated.state / "coduck"


def folder_of(isolated: sf.Isolated, name: str = DEFAULT) -> Path:
    """The folder of the state repository NAME: the state folder for default, repositories/NAME/ in it else."""
    home = state_folder(isolated)
    return home if name == DEFAULT else home / REPOSITORIES / name


def store_of(isolated: sf.Isolated, name: str = DEFAULT) -> Path:
    return folder_of(isolated, name) / sf.FOLDER


def first_main(path: Path, files: Mapping[str, sf.File]) -> str:
    """Makes the repository at path bare, HEAD on main, and main one commit made by plumbing with the files given in
    the state repository's format 1; answers the commit."""
    g.init_bare(path)
    g.point_head(path, "main")
    commit = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, {}, dict(files) | {"format": "1\n"})), [], "Bring in the files\n", sf.HAND, sf.T0)
    g.git(path, "update-ref", sf.MAIN, commit, "")
    return commit


def remote_state(tmp_path: Path, name: str, files: Mapping[str, sf.File]) -> Path:
    """A bare repository of the test's folder that holds a state repository with the files given on its main, as the
    instance that made it pushed it there; answers its path."""
    path = tmp_path / "remotes" / name
    first_main(path, files)
    return path


def made(isolated: sf.Isolated, name: str, files: Mapping[str, sf.File], url: str | Path | None = None, letter: str | None = None) -> Path:
    """The state repository NAME made in the state folder of the test as rule 405 lays it out and a join that took
    its letter leaves it: repositories/NAME/ holding a bare state.git with the files given on its main; its remote's
    URL where given, and its file letter where given, one line. Answers the path of its state.git."""
    store = store_of(isolated, name)
    first_main(store, files)
    if url is not None:
        g.git(store, "config", "remote.origin.url", str(url))
    if letter is not None:
        (store.parent / LETTER).write_text(f"{letter}\n")
    return store


def current(isolated: sf.Isolated) -> str | None:
    """What the file current of the machine holds, None where there is none."""
    found = state_folder(isolated) / CURRENT
    return found.read_text() if found.exists() else None


def kept(folder: Path, leave_out: Sequence[str] = ()) -> dict[str, tuple[bytes, int, int]]:
    """Every file below the folder but those under the names given at its top, by its path there, with its bytes, its
    inode and the time it was last changed, so that a command that wrote nothing there leaves it equal."""
    found = {}
    for top, dirs, files in os.walk(folder):
        here = Path(top)
        if here == folder:
            dirs[:] = [d for d in dirs if d not in leave_out]
        for name in files:
            path = here / name
            relative = path.relative_to(folder).as_posix()
            if here == folder and name in leave_out:
                continue
            info = path.stat()
            found[relative] = (path.read_bytes(), info.st_ino, info.st_mtime_ns)
    return found


def own_files(folder: Path) -> dict[str, bytes]:
    """The bytes of every file of the folder of a state repository that git does not hold, by its path there: those of
    OWN_FILES and the drafts."""
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file() and (path.parent == folder and path.name in OWN_FILES or path.parent == folder / "drafts")}


def bundled(cwd: Path, bundle: Path) -> dict[str, str]:
    """Every ref the bundle holds, with its commit."""
    return {ref: sha for sha, ref in (line.split(" ", 1) for line in g.git(cwd, "bundle", "list-heads", str(bundle)).splitlines() if line)}


def listed(rows: Sequence[tuple[str, str, str]], current: str) -> str:
    """Rule 466 of the commands: what coduck state list prints for the rows given, each a state repository's
    name, its remote's URL or no remote, and its ids, in the order given: a star for the current one and a space for
    every other, a space, then the three columns as coduck review list pads them."""
    return sf.aligned([(f"{'*' if name == current else ' '} {name}", url, ids) for name, url, ids in rows])


def switched(name: str, old: str) -> str:
    """Rules 409 and 410, and rule 466 of the commands: what coduck state switch NAME prints once it made NAME
    current."""
    return f"the current state repository is {name}\na server started before serves {old} until it is started again\n"


def unknown(name: str) -> str:
    """Rule 466 of the commands: the refusal of coduck state switch for a name that is no state repository here."""
    return f"coduck: there is no state repository {name} on this machine; coduck state list lists them\n"
