"""The files under deploy/: the backup script, run as a timer runs it, the unit as the install guide shows it, and
rule 14's check applied to them with the exceptions the plan states. Also the package as it is installed."""

import os
import re
import shutil
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

import pytest

import gitfixtures as g
import remotefixtures as rf
import statefixtures as sf

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
DOUBLE = "-" * 2
LONG_OPTION = re.compile(r"(?<!\S)" + DOUBLE + r"[a-z][a-z-]*")


def executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def run_script(*args: Path | str, cwd: Path | None = None, stubs: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}" if stubs else os.environ["PATH"]}
    return subprocess.run(["bash", str(DEPLOY / "backup.sh"), *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, cwd=cwd, timeout=60, check=False)


def backup(isolated, *args: Path | str, cwd: Path | None = None, stubs: Path | None = None, before: str = "") -> subprocess.CompletedProcess[str]:
    """Runs the backup script on the folder of bundles, and the archive when one is given, with the isolated home's
    CoDuck, which first runs before, and with the commands in stubs ahead of the others."""
    executable(isolated.home / ".local" / "bin" / "coduck", f'#!/bin/sh\n{before}\nexec {sys.executable} -m coduck "$@"\n')
    return run_script(*args, cwd=cwd, stubs=stubs)


def failures(ran: subprocess.CompletedProcess[str]) -> list[str]:
    return [line for line in ran.stderr.splitlines() if line.startswith("FAILED")]


def test_backup_script_bundles_and_pushes_every_registered_repo_and_skips_a_missing_one(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    with isolated.repos_file.open("a") as listed:
        listed.write(f"{tmp_path / 'gone' / '.git'}\n")
    archive, bundles = g.init_bare(tmp_path / "archive.git"), tmp_path / "bundles"

    ran = backup(isolated, bundles, archive)

    assert (ran.returncode, ran.stderr) == (0, "")
    assert ran.stdout.splitlines() == [
        f"wrote 1 review ref of demo to {bundles / 'demo.bundle'}",
        f"sent 1 review of demo to {archive}, 0 already there",
        f"skip gone: {tmp_path / 'gone' / '.git'} is missing",
    ]
    assert [path.name for path in bundles.iterdir()] == ["demo.bundle"]
    restored = g.init_repo(tmp_path / "restored")
    g.fetch_bundle(restored, bundles / "demo.bundle")
    assert g.refs(restored, "refs/coduck/") == g.refs(repo.root, "refs/coduck/")
    (pushed,) = g.refs(archive).items()
    assert pushed[0].startswith("refs/coduck/demo/") and pushed[1] == g.commit_of(repo.root, "refs/coduck/1")


def test_backup_script_without_an_archive_writes_the_bundles_alone(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    calls = tmp_path / "timeout-calls"
    executable(tmp_path / "stubs" / "timeout", f'#!/bin/sh\nprintf "%s\\n" "$*" >> {calls}\nexit 124\n')

    ran = backup(isolated, tmp_path / "bundles", stubs=tmp_path / "stubs")

    assert (ran.returncode, ran.stdout, ran.stderr) == (0, f"wrote 1 review ref of demo to {tmp_path / 'bundles' / 'demo.bundle'}\n", "")
    assert not calls.exists()


def test_backup_script_says_a_failed_push_goes_on_and_exits_1(repo, coduck, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    for path in (repo.worktree, other.worktree):
        coduck.ok(path, "open", note(g.DESCRIPTION))
    missing, bundles = tmp_path / "nowhere.git", tmp_path / "bundles"

    ran = backup(isolated, bundles, missing)

    assert ran.returncode == 1
    assert failures(ran) == [f"FAILED push of demo to {missing}", f"FAILED push of other to {missing}"]
    assert {path.name for path in bundles.iterdir()} == {"demo.bundle", "other.bundle"}
    assert not missing.exists()


def test_backup_script_says_a_failed_bundle_goes_on_and_exits_1(repo, coduck, note, isolated, tmp_path):
    empty = g.make_repo(tmp_path / "others", "empty")
    coduck.ok(empty.worktree, "register")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    archive, bundles = g.init_bare(tmp_path / "archive.git"), tmp_path / "bundles"

    ran = backup(isolated, bundles, archive)

    assert ran.returncode == 1
    assert failures(ran) == ["FAILED bundle of empty", f"FAILED push of empty to {archive}"]
    assert [path.name for path in bundles.iterdir()] == ["demo.bundle"]
    assert f"sent 1 review of demo to {archive}, 0 already there" in ran.stdout.splitlines()


def test_backup_script_gives_each_push_a_time_limit_and_says_one_that_runs_out(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    calls = tmp_path / "timeout-calls"
    # A stand in for a push that ran out of time: timeout's own exit status, with nothing run.
    executable(tmp_path / "stubs" / "timeout", f'#!/bin/sh\nprintf "%s\\n" "$*" >> {calls}\nexit 124\n')
    archive = g.init_bare(tmp_path / "archive.git")

    ran = backup(isolated, tmp_path / "bundles", archive, stubs=tmp_path / "stubs")

    assert ran.returncode == 1
    coduck_command = isolated.home / ".local" / "bin" / "coduck"
    assert calls.read_text() == f"-k 30 300 {coduck_command} push {archive}\n"
    assert failures(ran) == [f"FAILED push of demo to {archive}"]
    assert g.refs(archive) == {}


def test_backup_script_reads_the_repo_list_under_its_shared_lock_and_lets_it_go_before_bundling(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    real = shutil.which("flock")
    calls, held = tmp_path / "flock-calls", tmp_path / "held-while-bundling"
    executable(tmp_path / "stubs" / "flock", f'#!/bin/sh\nprintf "%s\\n" "$*" >> {calls}\nexec {real} "$@"\n')
    repos = isolated.repos_file

    ran = backup(isolated, tmp_path / "bundles", stubs=tmp_path / "stubs", before=f"{real} -n -x {repos} true || touch {held}")

    assert ran.returncode == 0, ran.stderr
    assert calls.read_text() == f"-s {repos} cat {repos}\n"
    assert not held.exists()
    assert (tmp_path / "bundles" / "demo.bundle").is_file()


def test_backup_script_reads_relative_paths_from_the_folder_it_starts_in(repo, coduck, note, isolated, tmp_path, monkeypatch):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    start = tmp_path / "start here"
    archive = g.init_bare(start / "archive.git")
    # A folder a plain cd would look up elsewhere, or take for an option.
    (tmp_path / "elsewhere" / "-bundles").mkdir(parents=True)
    monkeypatch.setenv("CDPATH", str(tmp_path / "elsewhere"))

    ran = backup(isolated, "-bundles", "archive.git", cwd=start)

    assert (ran.returncode, ran.stderr) == (0, "")
    assert ran.stdout.splitlines() == [
        f"wrote 1 review ref of demo to {start / '-bundles' / 'demo.bundle'}",
        f"sent 1 review of demo to {archive}, 0 already there",
    ]
    assert list((tmp_path / "elsewhere" / "-bundles").iterdir()) == []


def test_backup_script_goes_on_after_a_command_that_reads_standard_input(repo, coduck, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    for path in (repo.worktree, other.worktree):
        coduck.ok(path, "open", note(g.DESCRIPTION))
    archive, bundles = g.init_bare(tmp_path / "archive.git"), tmp_path / "bundles"

    ran = backup(isolated, bundles, archive, before="cat > /dev/null")

    assert (ran.returncode, ran.stderr) == (0, "")
    assert {path.name for path in bundles.iterdir()} == {"demo.bundle", "other.bundle"}
    assert len(g.refs(archive)) == 2


def test_backup_script_with_no_repo_registered_and_no_state_repository_has_nothing_to_do(isolated, tmp_path):
    ran = backup(isolated, tmp_path / "bundles")

    state = isolated.state / "coduck" / "state.git"
    assert (ran.returncode, ran.stdout, ran.stderr) == (0, f"nothing to back up: no repo is registered in {isolated.repos_file}, and there is no state repository at {state}\n", "")
    assert not isolated.repos_file.exists()
    assert not state.exists()


def test_backup_script_bundles_main_of_the_state_repository_with_or_without_a_registered_repo(repo, coduck, note, isolated, tmp_path):
    coduck.ok(tmp_path, "products", "new", "-t", "CoDuck")
    alone = backup(isolated, tmp_path / "alone")
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(tmp_path, "issues", "new", "-p", "1", "-t", "Reported")
    bundles = tmp_path / "bundles"

    both = backup(isolated, bundles)
    restored = g.init_bare(tmp_path / "restored.git")
    g.git(restored, "fetch", "-q", str(bundles / "state" / "state.bundle"), "refs/heads/main:refs/heads/main")

    state = isolated.state / "coduck" / "state.git"
    assert (alone.returncode, alone.stdout, alone.stderr) == (0, f"wrote main of the state repository to {tmp_path / 'alone' / 'state' / 'state.bundle'}\n", "")
    assert (both.returncode, both.stderr) == (0, "")
    assert both.stdout.splitlines() == [f"wrote main of the state repository to {bundles / 'state' / 'state.bundle'}", f"wrote 1 review ref of demo to {bundles / 'demo.bundle'}"]
    assert g.bundle_heads(restored, bundles / "state" / "state.bundle") == ["refs/heads/main"]
    assert g.commit_of(restored, "refs/heads/main") == g.commit_of(state, "refs/heads/main")


def test_backup_script_bundles_the_comments_refs_beside_main(coduck, note, isolated, tmp_path):
    coduck.ok(tmp_path, "products", "new", "-t", "CoDuck")
    coduck.ok(tmp_path, "issues", "new", "-p", "1", "-t", "Reported")
    coduck.ok(tmp_path, "projects", "new", "-p", "1", "-t", "Planned")
    coduck.ok(tmp_path, "issues", "comment", "1", note("Is this reported twice?"))
    coduck.ok(tmp_path, "projects", "comment", "1", note("Which issues does it take?"))
    state = isolated.state / "coduck" / "state.git"
    bundle = tmp_path / "bundles" / "state" / "state.bundle"

    ran = backup(isolated, tmp_path / "bundles")
    restored = g.init_bare(tmp_path / "restored.git")
    g.git(restored, "fetch", "-q", str(bundle), "refs/heads/main:refs/heads/main", "refs/coduck/comments/*:refs/coduck/comments/*")

    assert (ran.returncode, ran.stderr) == (0, "")
    assert sorted(g.bundle_heads(restored, bundle)) == ["refs/coduck/comments/issues/1-reported", "refs/coduck/comments/projects/1-planned", "refs/heads/main"]
    assert g.refs(restored) == g.refs(state)


def test_backup_script_keeps_the_state_repository_apart_from_a_repo_named_state(coduck, note, isolated, tmp_path):
    named_state = g.make_repo(tmp_path / "others", "state")
    coduck.ok(named_state.worktree, "open", note(g.DESCRIPTION))
    coduck.ok(tmp_path, "products", "new", "-t", "CoDuck")
    bundles = tmp_path / "bundles"

    ran = backup(isolated, bundles)
    reviews = g.init_repo(tmp_path / "restored-reviews")
    g.fetch_bundle(reviews, bundles / "state.bundle")
    main = g.init_bare(tmp_path / "restored-state.git")
    g.git(main, "fetch", "-q", str(bundles / "state" / "state.bundle"), "refs/heads/main:refs/heads/main")

    assert (ran.returncode, ran.stderr) == (0, "")
    assert ran.stdout.splitlines() == [f"wrote main of the state repository to {bundles / 'state' / 'state.bundle'}", f"wrote 1 review ref of state to {bundles / 'state.bundle'}"]
    assert g.refs(reviews, "refs/coduck/") == g.refs(named_state.root, "refs/coduck/")
    assert g.commit_of(main, "refs/heads/main") == g.commit_of(isolated.state / "coduck" / "state.git", "refs/heads/main")


def test_backup_script_says_a_state_repository_it_cannot_bundle_and_goes_on(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    # The state folder in a repo of its own, as in a home kept in git: that repo's main is no state repository.
    folder = isolated.state / "coduck"
    g.git(folder, "init", "-q", "-b", "main")
    g.git(folder, "update-ref", "refs/heads/main", g.lone_commit(folder, "Keep the home in git"))
    state = folder / "state.git"
    state.mkdir()
    (state / "notes.txt").write_text("Mine.\n")
    bundles = tmp_path / "bundles"

    ran = backup(isolated, bundles)

    assert ran.returncode == 1
    assert failures(ran) == [f"FAILED bundle of the state repository {state}"]
    assert sorted(path.name for path in bundles.iterdir()) == ["demo.bundle", "state"]
    assert list((bundles / "state").iterdir()) == []
    assert f"wrote 1 review ref of demo to {bundles / 'demo.bundle'}" in ran.stdout.splitlines()


def test_backup_script_without_the_coduck_command_fails_at_once(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))

    ran = run_script(tmp_path / "bundles")

    assert (ran.returncode, ran.stdout) == (1, "")
    assert failures(ran) == [f"FAILED: there is no coduck command at {isolated.home / '.local' / 'bin' / 'coduck'}"]


@pytest.mark.parametrize("args", [(), ("bundles", "archive.git", "more")])
def test_backup_script_given_no_folder_or_too_much_says_its_usage(isolated, tmp_path, args):
    ran = run_script(*args, cwd=tmp_path)

    assert (ran.returncode, ran.stdout, ran.stderr) == (2, "", "usage: backup.sh FOLDER [ARCHIVE]\n")
    assert not (tmp_path / "bundles").exists()


def test_install_guide_shows_the_unit_of_the_service_as_deploy_holds_it():
    lines = (DEPLOY / "install.md").read_text().splitlines()
    blocks: dict[int, list[str]] = {}
    for n, opened in fenced(lines).items():
        blocks.setdefault(opened, []).append(lines[n])
    shown = [textwrap.dedent("\n".join(block) + "\n") for block in blocks.values()]

    assert (DEPLOY / "coduck.service").read_text() in shown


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


RESTORING = "## Restoring the state repository from"


def restore_recipes() -> dict[str, str]:
    """The commands of the first fenced block of each section of the install guide that restores the state
    repository, by the word that stands in it for its source: BUNDLE for a bundle of the backup, REMOTE for the
    remote."""
    lines = (DEPLOY / "install.md").read_text().splitlines()
    inside = fenced(lines)
    blocks: dict[str, tuple[int, list[str]]] = {}
    section = None
    for n, line in enumerate(lines):
        if line.startswith("## "):
            section = line if line.startswith(RESTORING) else None
        elif section is not None and n in inside:
            opened, kept = blocks.setdefault(section, (inside[n], []))
            if inside[n] == opened:
                kept.append(line)
    found = {}
    for _, kept in blocks.values():
        text = "\n".join(kept) + "\n"
        found["BUNDLE" if "BUNDLE" in text else "REMOTE"] = text
    return found


def restored(isolated, tmp_path, word: str, source: Path) -> subprocess.CompletedProcess[str]:
    """Runs the recipe of the source as a person pastes it into a shell, which runs every line whether the one before
    failed or not, with this checkout's command as coduck and the state folder under the test's home."""
    executable(tmp_path / "recipe-bin" / "coduck", f'#!/bin/sh\nexec {sys.executable} -m coduck "$@"\n')
    env = {key: value for key, value in os.environ.items() if key != "XDG_STATE_HOME"}
    env |= {"HOME": str(isolated.home), "PATH": f"{tmp_path / 'recipe-bin'}:{os.environ['PATH']}", "GIT_ALLOW_PROTOCOL": "file"}
    script = restore_recipes()[word].replace(word, str(source))
    return subprocess.run(["bash", "-c", script], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)


def restore_source(isolated, coduck, note, tmp_path, word: str) -> tuple[dict[str, str], Path]:
    """A state repository with a comment, and its bundle or a remote that holds it: the refs a restore brings back,
    and the source."""
    store = rf.seeded(isolated)
    coduck.ok(tmp_path, "issues", "comment", rf.ISSUE, note("Restored with main."))
    refs = rf.pushable(store)
    if word == "BUNDLE":
        source = tmp_path / "backup" / "state.bundle"
        source.parent.mkdir()
        g.git(store, "bundle", "create", "-q", str(source), *refs)
    else:
        source = rf.bare(tmp_path)
        g.git(store, "push", "-q", str(source), *(f"{ref}:{ref}" for ref in refs))
    return refs, source


@pytest.mark.parametrize("word", ["BUNDLE", "REMOTE"])
def test_the_restore_of_the_state_repository_brings_back_main_and_the_comments(word, coduck, note, isolated, tmp_path):
    refs, source = restore_source(isolated, coduck, note, tmp_path, word)
    target = isolated.home / ".local" / "state" / "coduck" / "state.git"

    ran = restored(isolated, tmp_path, word, source)

    assert ran.returncode == 0, ran.stderr
    assert rf.pushable(target) == refs
    if word == "REMOTE":
        assert rf.config_of(target)[rf.KEY] == str(source)


@pytest.mark.parametrize("word", ["BUNDLE", "REMOTE"])
def test_a_restore_replaces_no_newer_comment_without_saying_so(word, coduck, note, isolated, tmp_path):
    refs, source = restore_source(isolated, coduck, note, tmp_path, word)
    target = g.init_bare(isolated.home / ".local" / "state" / "coduck" / "state.git")
    g.git(target, "fetch", "-q", str(sf.state_path(isolated)), *(f"+{ref}:{ref}" for ref in refs))
    older = refs[rf.ISSUE_REF]
    tree = g.git(target, "rev-parse", f"{older}^{{tree}}").strip()
    newer = sf.make_commit(target, tree, [older], "comment written after the backup\n", sf.HAND, sf.T2)
    g.git(target, "update-ref", rf.ISSUE_REF, newer, older)

    ran = restored(isolated, tmp_path, word, source)

    assert g.refs(target, rf.ISSUE_REF)[rf.ISSUE_REF] == newer or ran.returncode != 0, ran.stdout + ran.stderr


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
