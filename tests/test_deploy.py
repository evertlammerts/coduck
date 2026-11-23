"""The deployment drafts under deploy/: the lines for the hourly backup, run inside the helpers of the backup script,
and rule 14's check applied to them with the exceptions the plan states. Also the package as it is installed."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import gitfixtures as g

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
DOUBLE = "-" * 2
LONG_OPTION = re.compile(r"(?<!\S)" + DOUBLE + r"[a-z][a-z-]*")

# The helpers of agent-data-backup that the lines use, with the upload replaced by a copy into a local folder.
HARNESS = """set -euo pipefail
log=$1
bucket=$2
work=$(mktemp -d)
failed=0
say() { printf '%s\\n' "$*" >> "$log"; }
put_file() {
    mkdir -p "$bucket/$2"
    cp "$1" "$bucket/$2/" && say "put $2/${1##*/}"
}
source "$3"
say "failed=$failed"
rm -rf "$work"
"""


def executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def backup(isolated, tmp_path: Path, stubs: Path | None = None, before: str = "") -> tuple[subprocess.Popen[str], Path, Path]:
    """Starts the backup lines with the isolated home's redline, which first runs before, and with the commands in
    stubs ahead of the others; returns the run, its log and its bucket."""
    executable(isolated.home / ".local" / "bin" / "redline", f'#!/bin/sh\n{before}\nexec {sys.executable} -m redline "$@"\n')
    script = tmp_path / "harness.sh"
    script.write_text(HARNESS)
    log, bucket = tmp_path / "backup.log", tmp_path / "bucket"
    env = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"} if stubs else None
    proc = subprocess.Popen(["bash", str(script), str(log), str(bucket), str(DEPLOY / "backup.sh")], stdin=subprocess.DEVNULL, text=True, env=env)
    return proc, log, bucket


def test_backup_lines_bundle_every_registered_repo_and_skip_a_missing_one(repo, redline, note, isolated, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    with isolated.repos_file.open("a") as listed:
        listed.write(f"{tmp_path / 'gone' / '.git'}\n")

    proc, log, bucket = backup(isolated, tmp_path)

    assert proc.wait(timeout=60) == 0
    lines = log.read_text().splitlines()
    assert f"skip redline/gone.bundle: {tmp_path / 'gone' / '.git'} is missing" in lines
    assert "put redline/demo.bundle" in lines
    assert lines[-1] == "failed=0"
    restored = g.init_repo(tmp_path / "restored")
    g.fetch_bundle(restored, bucket / "redline" / "demo.bundle")
    assert g.refs(restored, "refs/redline/") == g.refs(repo.root, "refs/redline/")


def test_backup_lines_read_the_repo_list_under_its_shared_lock_and_let_it_go_before_bundling(repo, redline, note, isolated, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    real = shutil.which("flock")
    calls, held = tmp_path / "flock-calls", tmp_path / "held-while-bundling"
    executable(tmp_path / "stubs" / "flock", f'#!/bin/sh\nprintf "%s\\n" "$*" >> {calls}\nexec {real} "$@"\n')
    repos = isolated.repos_file

    proc, _, bucket = backup(isolated, tmp_path, tmp_path / "stubs", f"{real} -n -x {repos} true || touch {held}")

    assert proc.wait(timeout=60) == 0
    assert calls.read_text() == f"-s {repos} cat {repos}\n"
    assert not held.exists()
    assert (bucket / "redline" / "demo.bundle").is_file()


def fenced(lines: list[str]) -> dict[int, int]:
    """Each line inside a fenced block of a Markdown file, with the line of the fence that opens its block."""
    inside: dict[int, int] = {}
    opened = None
    for n, line in enumerate(lines):
        if line.strip().startswith("```"):
            opened = n if opened is None else None
        elif opened is not None:
            inside[n] = opened
    return inside


def reason_before(lines: list[str], n: int, comment: bool) -> str:
    """The paragraph just above line n, or for a shell line the comment lines just above it."""
    found: list[str] = []
    n -= 1
    while n >= 0 and not lines[n].strip() and not comment:
        n -= 1
    while n >= 0 and lines[n].strip() and (not comment or lines[n].lstrip().startswith("#")):
        found.insert(0, lines[n])
        n -= 1
    return " ".join(" ".join(found).split())


def violations(path: Path) -> list[str]:
    lines = path.read_text().splitlines()
    inside = fenced(lines) if path.suffix == ".md" else {}
    found = []
    for n, line in enumerate(lines):
        if DOUBLE not in line:
            continue
        command = n in inside if path.suffix == ".md" else not line.lstrip().startswith("#")
        options_only = LONG_OPTION.sub("", line).count(DOUBLE) == 0
        reason = reason_before(lines, inside[n], False) if n in inside else reason_before(lines, n, True)
        if not (command and options_only and "long option" in reason):
            found.append(f"{path.relative_to(ROOT)}:{n + 1}")
    return found


def test_deploy_files_keep_double_hyphens_to_the_stated_exceptions():
    files = sorted(path for path in DEPLOY.rglob("*") if path.is_file())
    assert {path.name for path in files} >= {"redline.service", "install.md", "backup.sh"}

    assert [hit for path in files for hit in violations(path)] == []


def test_the_installed_command_prints_the_skill(tmp_path):
    uv = shutil.which("uv")
    assert uv, "the check builds and installs the package with uv"
    # A source tree on the import path would stand in for the installed package.
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    built = subprocess.run([uv, "build", "-q", f"{DOUBLE}wheel", f"{DOUBLE}offline", "-o", str(tmp_path / "dist"), str(ROOT)], env=env, capture_output=True, text=True, timeout=30, check=False)
    assert built.returncode == 0, built.stderr
    (wheel,) = (tmp_path / "dist").glob("*.whl")
    isolated_run = [uv, "run", "-q", f"{DOUBLE}offline", f"{DOUBLE}no-project", f"{DOUBLE}isolated", f"{DOUBLE}python", sys.executable, f"{DOUBLE}with", str(wheel)]

    located = subprocess.run([*isolated_run, "python", "-c", "import redline; print(redline.__file__)"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    printed = subprocess.run([*isolated_run, "redline", "skill"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)

    assert located.returncode == 0, located.stderr
    assert not Path(located.stdout.strip()).resolve().is_relative_to(ROOT)
    assert printed.returncode == 0, printed.stderr.decode()
    assert printed.stdout == (ROOT / "src" / "redline" / "SKILL.md").read_bytes()
