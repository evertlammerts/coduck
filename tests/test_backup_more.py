"""Rule 412 with the state repositories of rules 405 to 408: the backup script backs up every state repository of the
machine, default into FOLDER/state as before and each named one into FOLDER/state/repositories/NAME/, as the state
folder holds them; coduck state backup into a folder that holds an earlier backup leaves there only what its own state
repository holds; and the restore of deploy/install.md brings back a joined instance's letter."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import gitfixtures as g
import joinfixtures as jf
import statefixtures as sf
from joinfixtures import NAME

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
RESTORING = "## Restoring the state repository from the backup"
PLACE = "place=~/.local/state/coduck &&"


def command_in(home: Path) -> None:
    """This checkout's CoDuck where an install leaves it in the home, which the script runs before one on the path."""
    found = home / ".local" / "bin" / "coduck"
    found.parent.mkdir(parents=True, exist_ok=True)
    found.write_text(f'#!/bin/sh\nexec {sys.executable} -m coduck "$@"\n')
    found.chmod(0o755)


def environment(machine: jf.Machine) -> dict[str, str]:
    return {key: value for key, value in (os.environ | machine.env).items() if value is not None}


def backed_up(isolated, machine: jf.Machine, folder: Path) -> subprocess.CompletedProcess[str]:
    """The backup script run for the machine, as its timer runs it."""
    command_in(isolated.home)
    return subprocess.run(["bash", str(DEPLOY / "backup.sh"), str(folder)], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=environment(machine), timeout=120, check=False)


def files_in(folder: Path) -> dict[str, bytes]:
    return {str(path.relative_to(folder)): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def main_in(cwd: Path, bundle: Path) -> str:
    """The commit of main that the bundle holds."""
    heads = (line.split(" ", 1) for line in g.git(cwd, "bundle", "list-heads", str(bundle)).splitlines())
    return next(sha for sha, ref in heads if ref == sf.MAIN)


def test_the_script_backs_up_a_machine_whose_one_state_repository_was_joined(coduck, isolated, tmp_path):
    """No state repository default here: the joined one, with a write the remote has not taken, goes into
    repositories/team/ of the backup, with its log and its letter."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    second.ok("state", "join", NAME, remote)
    second.ok("issue", "new", "-p", "1", "-t", "Count the rows")
    folder = tmp_path / "bundles"

    ran = backed_up(isolated, second, folder)

    kept = folder / "state" / "repositories" / NAME
    assert (ran.returncode, ran.stderr) == (0, ""), ran.stdout
    assert ran.stdout == f"wrote main of the state repository {NAME} to {kept / 'state.bundle'}\n"
    assert sorted(files_in(folder / "state")) == [f"repositories/{NAME}/{name}" for name in ("actions.log", "letter", "remote", "state.bundle")]
    assert files_in(kept)["letter"] == b"b\n"
    assert main_in(tmp_path, kept / "state.bundle") == sf.main(second.store())


def test_the_script_backs_up_default_and_each_named_one_whichever_is_current(coduck, isolated, tmp_path):
    """The machine has a state repository default of its own and joined team, which is current: default goes into
    FOLDER/state as before, and team beside it, each bundle of its own main."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    sf.seed(second, {"products/1-a-tool.md": sf.product("A tool")}, remote=False)
    second.ok("state", "join", NAME, remote)
    folder = tmp_path / "bundles"

    ran = backed_up(isolated, second, folder)

    state = folder / "state"
    assert (ran.returncode, ran.stderr) == (0, ""), ran.stdout
    assert ran.stdout == f"wrote main of the state repository to {state / 'state.bundle'}\nwrote main of the state repository {NAME} to {state / 'repositories' / NAME / 'state.bundle'}\n"
    mains = {name: main_in(tmp_path, bundle) for name, bundle in (("default", state / "state.bundle"), (NAME, state / "repositories" / NAME / "state.bundle"))}
    assert mains == {"default": sf.main(second.store("default")), NAME: sf.main(second.store())}
    assert "letter" not in files_in(state)


def test_a_backup_into_a_folder_of_an_earlier_backup_holds_only_what_its_own_state_repository_holds(coduck, isolated, tmp_path):
    """team holds a letter, a log, a registry and drafts, default none of them, and team a pins file a version before
    1.5.0 left, which no backup copies, since the pins are in the bundle: backed up after team into the same folder,
    default leaves there none of team's."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    sf.seed(second, {"products/1-a-tool.md": sf.product("A tool")}, remote=False)
    second.ok("state", "join", NAME, remote)
    team = second.repository()
    (team / "clones.json").write_text('{"format": 1, "clones": {}}\n')
    (team / "pins.json").write_text('{"format": 1, "projects": []}\n')
    (team / "drafts").mkdir()
    (team / "drafts" / "0f0f.json").write_text("[]\n")
    folder = tmp_path / "backup"

    second.ok("state", "backup", folder, NAME)
    of_team = sorted(files_in(folder))
    second.ok("state", "backup", folder, "default")

    assert of_team == ["actions.log", "clones.json", "drafts/0f0f.json", "letter", "remote", "state.bundle"]
    assert sorted(files_in(folder)) == ["remote", "state.bundle"]
    assert (folder / "remote").read_text() == ""


def test_the_restore_brings_back_a_joined_state_repository_with_its_letter(coduck, isolated, tmp_path):
    """The backup of team restored on a fresh machine by the lines of deploy/install.md, with the first line naming
    the folder of team, as the guide says for a named state repository: the restored instance makes ids of b."""
    remote = jf.shared(coduck, isolated, tmp_path)
    second = jf.machine(coduck, tmp_path)
    second.ok("state", "join", NAME, remote)
    folder = tmp_path / "backup"
    second.ok("state", "backup", folder, NAME)
    fresh = tmp_path / "fresh-home"
    fresh.mkdir()
    recipe = first_block(RESTORING)
    assert PLACE in recipe
    script = recipe.replace(PLACE, f"place=~/.local/state/coduck/repositories/{NAME} &&").replace("BUNDLE", str(folder / "state.bundle"))
    env = {key: value for key, value in environment(second).items() if key != "XDG_STATE_HOME"} | {"HOME": str(fresh)}

    ran = subprocess.run(["bash", "-c", script], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    switched = coduck(tmp_path, "state", "switch", NAME, env={"HOME": str(fresh), "XDG_STATE_HOME": None})
    made = coduck(tmp_path, "issue", "new", "-p", "1", "-t", "Count the rows", env={"HOME": str(fresh), "XDG_STATE_HOME": None})

    restored = fresh / ".local" / "state" / "coduck" / "repositories" / NAME
    assert ran.returncode == 0, ran.stderr
    assert (restored / "letter").read_text() == "b\n"
    assert switched.status == 0, switched.err
    assert sf.outcome(made) == (0, "created issue b1-count-the-rows, inbox\n", "")


def first_block(heading: str) -> str:
    """The lines of the first fenced block of the section of the install guide that starts with the heading."""
    lines = (DEPLOY / "install.md").read_text().splitlines()
    start = lines.index(next(line for line in lines if line.startswith(heading)))
    opened = next(n for n in range(start, len(lines)) if lines[n].startswith("```"))
    closed = next(n for n in range(opened + 1, len(lines)) if lines[n].startswith("```"))
    return "\n".join(lines[opened + 1 : closed]) + "\n"
