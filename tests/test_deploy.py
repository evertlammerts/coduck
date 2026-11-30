"""The deployment drafts under deploy/: the lines for the hourly backup, run inside the helpers of the backup script,
and rule 14's check applied to them with the exceptions the plan states. Also the package as it is installed."""

import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import gitfixtures as g

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
DOUBLE = "-" * 2
LONG_OPTION = re.compile(r"(?<!\S)" + DOUBLE + r"[a-z][a-z-]*")
ARCHIVE = "git@example.com:you/coduck-reviews.git"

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


def backup(isolated, tmp_path: Path, stubs: Path | None = None, before: str = "", archive: Path | None = None) -> tuple[subprocess.Popen[str], Path, Path, Path]:
    """Starts the backup lines with the isolated home's CoDuck, which first runs before, with the commands in stubs
    ahead of the others, and with the archive's URL replaced by a local bare repo, archive or a new one; returns the
    run, its log, its bucket and the archive."""
    executable(isolated.home / ".local" / "bin" / "coduck", f'#!/bin/sh\n{before}\nexec {sys.executable} -m coduck "$@"\n')
    script = tmp_path / "harness.sh"
    script.write_text(HARNESS)
    archive = archive or g.init_bare(tmp_path / "archive.git")
    lines = (DEPLOY / "backup.sh").read_text()
    assert lines.count(f"\ncoduck_archive={ARCHIVE}\n") == 1, "the run must not reach an archive outside the test"
    local_lines = tmp_path / "backup-lines.sh"
    local_lines.write_text(lines.replace(f"\ncoduck_archive={ARCHIVE}\n", f"\ncoduck_archive={archive}\n"))
    log, bucket = tmp_path / "backup.log", tmp_path / "bucket"
    # An ssh transport fails at once, so a URL the replacement missed never leaves the machine.
    env = {**os.environ, "GIT_SSH_COMMAND": "false", "PATH": f"{stubs}:{os.environ['PATH']}" if stubs else os.environ["PATH"]}
    proc = subprocess.Popen(["bash", str(script), str(log), str(bucket), str(local_lines)], stdin=subprocess.DEVNULL, text=True, env=env)
    return proc, log, bucket, archive


def test_backup_lines_bundle_and_push_every_registered_repo_and_skip_a_missing_one(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    with isolated.repos_file.open("a") as listed:
        listed.write(f"{tmp_path / 'gone' / '.git'}\n")

    proc, log, bucket, archive = backup(isolated, tmp_path)

    assert proc.wait(timeout=60) == 0
    lines = log.read_text().splitlines()
    assert f"skip coduck/gone.bundle: {tmp_path / 'gone' / '.git'} is missing" in lines
    assert "put coduck/demo.bundle" in lines
    assert f"sent 1 review of demo to {archive}, 0 already there" in lines
    assert lines[-1] == "failed=0"
    restored = g.init_repo(tmp_path / "restored")
    g.fetch_bundle(restored, bucket / "coduck" / "demo.bundle")
    assert g.refs(restored, "refs/coduck/") == g.refs(repo.root, "refs/coduck/")
    (pushed,) = g.refs(archive).items()
    assert pushed[0].startswith("refs/coduck/demo/") and pushed[1] == g.commit_of(repo.root, "refs/coduck/1")


def test_backup_lines_log_a_failed_push_and_go_on(repo, coduck, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    for path in (repo.worktree, other.worktree):
        coduck.ok(path, "open", note(g.DESCRIPTION))
    missing = tmp_path / "nowhere.git"

    proc, log, bucket, _ = backup(isolated, tmp_path, archive=missing)

    assert proc.wait(timeout=60) == 0
    lines = log.read_text().splitlines()
    assert [line for line in lines if line.startswith(("put ", "FAILED ", "failed="))] == [
        "put coduck/demo.bundle",
        f"FAILED coduck push of demo to {missing}",
        "put coduck/other.bundle",
        f"FAILED coduck push of other to {missing}",
        "failed=1",
    ]
    assert {path.name for path in (bucket / "coduck").iterdir()} == {"demo.bundle", "other.bundle"}
    assert not missing.exists()


def test_backup_lines_give_each_push_a_time_limit_and_log_one_that_runs_out(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    calls = tmp_path / "timeout-calls"
    # A stand in for a push that ran out of time: timeout's own exit status, with nothing run.
    executable(tmp_path / "stubs" / "timeout", f'#!/bin/sh\nprintf "%s\\n" "$*" >> {calls}\nexit 124\n')

    proc, log, _, archive = backup(isolated, tmp_path, tmp_path / "stubs")

    assert proc.wait(timeout=60) == 0
    coduck_command = isolated.home / ".local" / "bin" / "coduck"
    assert calls.read_text() == f"-k 30 300 {coduck_command} push {archive}\n"
    lines = log.read_text().splitlines()
    assert [line for line in lines if line.startswith(("put ", "FAILED ", "failed="))] == ["put coduck/demo.bundle", f"FAILED coduck push of demo to {archive}", "failed=1"]
    assert g.refs(archive) == {}


def test_backup_lines_read_the_repo_list_under_its_shared_lock_and_let_it_go_before_bundling(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    real = shutil.which("flock")
    calls, held = tmp_path / "flock-calls", tmp_path / "held-while-bundling"
    executable(tmp_path / "stubs" / "flock", f'#!/bin/sh\nprintf "%s\\n" "$*" >> {calls}\nexec {real} "$@"\n')
    repos = isolated.repos_file

    proc, _, bucket, _ = backup(isolated, tmp_path, tmp_path / "stubs", f"{real} -n -x {repos} true || touch {held}")

    assert proc.wait(timeout=60) == 0
    assert calls.read_text() == f"-s {repos} cat {repos}\n"
    assert not held.exists()
    assert (bucket / "coduck" / "demo.bundle").is_file()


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
    assert {path.name for path in files} >= {"coduck.service", "install.md", "backup.sh"}

    assert [hit for path in files for hit in violations(path)] == []


def test_the_installed_command_prints_the_skill(tmp_path):
    uv = shutil.which("uv")
    assert uv, "the check builds and installs the package with uv"
    # The package is built from a copy whose version no constant in the source can hold, so that the version the
    # installed command prints can only come from the package's metadata.
    source = tmp_path / "source"
    shutil.copytree(ROOT / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__"))
    for named_by_the_metadata in ("LICENSE", "README.md"):
        shutil.copy(ROOT / named_by_the_metadata, source / named_by_the_metadata)
    pyproject = (ROOT / "pyproject.toml").read_text()
    released, unreleased = tomllib.loads(pyproject)["project"]["version"], "99.98.97"
    (source / "pyproject.toml").write_text(pyproject.replace(f'version = "{released}"', f'version = "{unreleased}"', 1))
    assert tomllib.loads((source / "pyproject.toml").read_text())["project"]["version"] == unreleased
    # A source tree on the import path would stand in for the installed package.
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    built = subprocess.run([uv, "build", "-q", f"{DOUBLE}wheel", f"{DOUBLE}offline", "-o", str(tmp_path / "dist"), str(source)], env=env, capture_output=True, text=True, timeout=30, check=False)
    assert built.returncode == 0, built.stderr
    (wheel,) = (tmp_path / "dist").glob("*.whl")
    isolated_run = [uv, "run", "-q", f"{DOUBLE}offline", f"{DOUBLE}no-project", f"{DOUBLE}isolated", f"{DOUBLE}python", sys.executable, f"{DOUBLE}with", str(wheel)]

    located = subprocess.run([*isolated_run, "python", "-c", "import coduck; print(coduck.__file__)"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    printed = subprocess.run([*isolated_run, "coduck", "skill"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)
    versioned = subprocess.run([*isolated_run, "coduck", "version"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)

    assert located.returncode == 0, located.stderr
    assert not Path(located.stdout.strip()).resolve().is_relative_to(ROOT)
    assert printed.returncode == 0, printed.stderr.decode()
    assert printed.stdout == (ROOT / "src" / "coduck" / "SKILL.md").read_bytes()
    assert versioned.returncode == 0, versioned.stderr
    assert versioned.stdout == f"coduck {unreleased}\n"
    shipped, source_schemas = Path(located.stdout.strip()).parent / "schema", ROOT / "src" / "coduck" / "schema"
    schemas = sorted(p.relative_to(source_schemas) for p in source_schemas.rglob("*.schema.json"))
    assert schemas, "the source holds the schemas of every format"
    assert sorted(p.relative_to(shipped) for p in shipped.rglob("*.schema.json")) == schemas
    assert [(shipped / p).read_bytes() for p in schemas] == [(source_schemas / p).read_bytes() for p in schemas]
    # The driver of Python runs is started as a file of the installed package, never imported.
    assert (shipped.parent / "driver.py").read_bytes() == (ROOT / "src" / "coduck" / "driver.py").read_bytes()
    # Each vendored library ships with its licence beside it, and the package's metadata carries them with its own.
    vendored = ["highlight.js.LICENSE", "markdown-it.LICENSE", "mermaid.LICENSE"]
    assert sorted(p.name for p in (shipped.parent / "page" / "vendor").glob("*.LICENSE")) == vendored
    (info,) = shipped.parent.parent.glob("coduck-*.dist-info")
    assert (info / "licenses" / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    assert sorted(p.name for p in (info / "licenses").rglob("*.LICENSE")) == vendored
    assert "License-Expression: MIT\n" in (info / "METADATA").read_text()
