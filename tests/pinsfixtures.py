"""What the tests of the pins share, rules 415 to 419: the pins ref of the state repository, whose tree holds pins.json
alone; what it holds, read from the ref, and the text and the subject of each of its commits; a commit made on it by
hand, as a person or another program writes one, and the ref taken away by hand; the words of a pins ref this version
cannot read and the digest the watch gives it; a restore from a backup's bundle as deploy/install.md says; and what a
server answers of the pins, the views and the stars."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
from pathlib import Path

import gitfixtures as g
import statefixtures as sf

ROOT = Path(__file__).resolve().parents[1]
RESTORING = "## Restoring the state repository from the backup"
REF = "refs/coduck/pins/home"
FILE = "pins.json"
UNREADABLE_WORDS = f"the pins ref {REF} holds what this version cannot read: upgrade CoDuck if a newer version wrote it, else mend it by hand"
# The watch's digest of a pins ref it cannot read, rule 418.
UNREADABLE = "0" * 16
HAND = "Change the pins by hand\n"
LONG = "-" * 2


def tip(store: Path) -> str | None:
    """The commit the pins ref points at, None while there is none."""
    return g.rev_parse(store, REF) if store.is_dir() else None


def data(store: Path, rev: str = REF) -> bytes | None:
    """The bytes of pins.json in the commit rev names, the pins ref's tip by default; None where the ref or the file
    is not there."""
    if not store.is_dir() or g.rev_parse(store, rev) is None:
        return None
    proc = subprocess.run(["git", "cat-file", "blob", f"{rev}:{FILE}"], cwd=store, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    return proc.stdout if proc.returncode == 0 else None


def text(store: Path, rev: str = REF) -> str | None:
    """The text of pins.json in the commit rev names, as data reads it."""
    found = data(store, rev)
    return None if found is None else found.decode()


def held(store: Path) -> dict | None:
    """What the pins ref holds, the object of its pins.json, None while there is no ref."""
    found = text(store)
    return None if found is None else json.loads(found)


def held_in(isolated) -> dict | None:
    """What the pins ref of the test's own state repository holds, None while there is none."""
    return held(sf.state_path(isolated))


def written(store: Path, content: str | bytes, message: str = HAND) -> str:
    """A commit made by hand on the pins ref, after its tip where it has one, whose tree is pins.json alone with the
    text or the bytes given, and the ref set to it, moving the signal where the store is the test's own; answers the
    commit."""
    given = content.encode() if isinstance(content, str) else content
    blob = subprocess.run(["git", "hash-object", "-w", f"{LONG}stdin"], cwd=store, input=given, capture_output=True, check=True).stdout.decode().strip()
    return committed(store, f"100644 blob {blob}\t{FILE}\n", message)


def committed(store: Path, listing: str, message: str = HAND) -> str:
    """A commit made by hand on the pins ref, after its tip where it has one, whose tree git mktree makes of the
    listing given, and the ref set to it, moving the signal where the store is the test's own; answers the commit."""
    old = tip(store)
    tree = g.git(store, "mktree", input=listing).strip()
    commit = g.git(store, "commit-tree", tree, *(["-p", old] if old else []), "-m", message).strip()
    g.update_ref(store, REF, commit, old or "")
    return commit


def a_folder(store: Path) -> str:
    """The listing of a tree whose pins.json is a folder that holds nothing, for committed."""
    empty = g.git(store, "mktree", input="").strip()
    return f"040000 tree {empty}\t{FILE}\n"


def written_in(isolated, content: str | bytes, message: str = HAND) -> str:
    """written, on the pins ref of the test's own state repository, which is made where the test has none yet."""
    store = sf.state_path(isolated)
    assert store.is_dir(), "the test's state repository is there"
    return written(store, content, message)


def taken_away(store: Path) -> None:
    """The pins ref deleted by hand, moving the signal where the store is the test's own."""
    old = tip(store)
    assert old is not None, "the pins ref is there"
    g.update_ref(store, "-d", REF, old)


def chain(store: Path, rev: str = REF) -> list[str]:
    """The commits of the pins ref's first parent chain, oldest first; none while there is no ref."""
    return [] if tip(store) is None else list(reversed(g.history(store, rev)))


def subject(store: Path, commit: str) -> str:
    return g.git(store, "log", "-1", f"{LONG}format=%s", commit).strip()


def subjects(store: Path) -> list[str]:
    """The subject of each commit of the pins ref, oldest first."""
    return [subject(store, commit) for commit in chain(store)]


def restored(bundle: Path, home: Path) -> Path:
    """Runs the lines that deploy/install.md gives for restoring the state repository from a bundle, in a home of
    their own, as the tests of the backup run them; answers the state repository they made there."""
    lines = (ROOT / "deploy" / "install.md").read_text().splitlines()
    after = lines[lines.index(RESTORING) + 1 :]
    opening = next(n for n, line in enumerate(after) if line.startswith("```"))
    closing = next(n for n in range(opening + 1, len(after)) if after[n].startswith("```"))
    script = "\n".join(after[opening + 1 : closing]).replace("BUNDLE", shlex.quote(str(bundle)))
    home.mkdir(parents=True)
    ran = subprocess.run(["bash", "-e", "-c", script], cwd=home, env={**os.environ, "HOME": str(home)}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    assert ran.returncode == 0, ran.stderr
    return home / ".local" / "state" / "coduck" / sf.FOLDER


def read(server) -> dict:
    """What the server answers of the pins: the projects pinned, the views pinned and the stars."""
    found = {}
    for key, path in (("pins", "/api/pins"), ("views", "/api/pins/views"), ("stars", "/api/pins/stars")):
        answer = server.get(path)
        assert answer.status == 200, answer.body
        found[key] = answer.json[key]
    return found
