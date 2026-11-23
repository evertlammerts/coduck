"""Every git command redline runs, and the only file of the package where git's long options appear.

Commands that take a git directory work on the repo's shared git directory with plumbing only,
so they never touch a worktree or an index, and a branch only through update_refs. Commands that take
a worktree are pull's, which takes edits in where the agent runs it.
"""

from __future__ import annotations

import functools
import os
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

OBJECT_TYPES = {"blob", "tree", "commit", "tag"}


class GitError(Exception):
    """A git command failed; the message is git's own error output."""


@functools.cache
def ignored_variables() -> frozenset[str]:
    """The environment variables git reads as naming a repo, by git's own list, and those that change its diff output.

    A git hook runs with the first set for the hook's repo, and a redline command it starts must work on the repo
    of its working directory or of its named git directory instead. Git's list also holds GIT_CONFIG_COUNT and
    GIT_CONFIG_PARAMETERS, the settings of git's environment and of git -c, which name no repo but add settings, as
    a configuration file does, and stay: redline's settings may come from them, and redline's own -c settings still
    win, since git reads them last.
    """
    out = subprocess.run(["git", "rev-parse", "--local-env-vars"], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
    return (frozenset(out.stdout.split()) - {"GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"}) | {"GIT_DIFF_OPTS", "GIT_EXTERNAL_DIFF"}


def run(
    args: list[str],
    *,
    cwd: Path | None = None,
    git_dir: Path | None = None,
    input: bytes | None = None,
    env: Mapping[str, str] | None = None,
    unset: frozenset[str] = frozenset(),
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    # Neither the repo's hooks, its replacement objects, its diff settings nor its encodings may steer what redline
    # writes or reads; the authors of review ref commits are screen names, so they must come back as they were written.
    command = [
        "git",
        "--literal-pathspecs",
        "--no-replace-objects",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "diff.suppressBlankEmpty=false",
        "-c",
        "i18n.logOutputEncoding=UTF-8",
        "-c",
        "i18n.commitEncoding=UTF-8",
    ]
    if git_dir is not None:
        command.append(f"--git-dir={git_dir}")
    proc = subprocess.run(
        [*command, *args],
        cwd=cwd,
        input=input,
        stdin=subprocess.DEVNULL if input is None else None,
        capture_output=True,
        env={**{name: value for name, value in os.environ.items() if name not in ignored_variables() | unset}, **(env or {})},
        check=False,
    )
    if check and proc.returncode != 0:
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git {args[0]} exited with {proc.returncode}")
    return proc


def text(proc: subprocess.CompletedProcess[bytes]) -> str:
    return proc.stdout.decode(errors="surrogateescape")


def common_dir(cwd: Path) -> Path:
    """The shared git directory of the repo that cwd is in."""
    return Path(text(run(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=cwd)).removesuffix("\n")).resolve()


def current_branch(cwd: Path) -> str | None:
    """The branch checked out in cwd's worktree, or None when its HEAD is detached."""
    proc = run(["symbolic-ref", "--quiet", "HEAD"], cwd=cwd, check=False)
    if proc.returncode == 1:
        return None
    if proc.returncode != 0:
        raise GitError(proc.stderr.decode(errors="replace").strip())
    name = text(proc).removesuffix("\n")
    return name.removeprefix("refs/heads/") if name.startswith("refs/heads/") else None


def is_repository(git_dir: Path) -> bool:
    return run(["rev-parse", "--git-dir"], git_dir=git_dir, check=False).returncode == 0


def configured(keys: list[str], *, cwd: Path | None = None, git_dir: Path | None = None) -> list[tuple[str, str]]:
    """Every value git's configuration gives the keys, with its key, in the order git reads them, where git runs, in
    cwd or in the named git directory, from every layer but the one of a single worktree."""
    pattern = "^(" + "|".join(re.escape(key) for key in keys) + ")$"
    proc = run(["config", "-z", "--show-scope", "--get-regexp", pattern], cwd=cwd, git_dir=git_dir, check=False)
    if proc.returncode == 1:
        return []
    if proc.returncode != 0:
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git config exited with {proc.returncode}")
    fields = text(proc).split("\0")
    found = []
    for scope, entry in zip(fields[0::2], fields[1::2], strict=False):
        if scope != "worktree":
            key, _, value = entry.partition("\n")
            found.append((key, value))
    return found


def settings(keys: list[str], *, cwd: Path | None = None, git_dir: Path | None = None) -> dict[str, str]:
    """The value git's configuration gives each key that is set, read as configured reads it: of a key set more than
    once, the value git itself would take, the last one."""
    return dict(configured(keys, cwd=cwd, git_dir=git_dir))


def remotes(git_dir: Path) -> set[str]:
    """The name of each remote the repo configures, whole, as git remote lists one per line, with those of the remotes
    and branches folders, which git still reads and git remote does not list."""
    folders = [git_dir / folder for folder in ("remotes", "branches")]
    legacy = {path.name for folder in folders if folder.is_dir() for path in folder.iterdir() if path.is_file()}
    return {name for name in text(run(["remote"], git_dir=git_dir)).split("\n") if name} | legacy


def is_ref_name(name: str) -> bool:
    """Whether git takes the full name as the name of a ref."""
    return run(["check-ref-format", name], check=False).returncode == 0


def symbolic_target(git_dir: Path, ref: str) -> str | None:
    """The ref that the full ref name points at when it is a symbolic ref, followed to its end, or None."""
    proc = run(["symbolic-ref", "--quiet", ref], git_dir=git_dir, check=False)
    return text(proc).strip() if proc.returncode == 0 else None


def refs(git_dir: Path, *prefixes: str) -> dict[str, str]:
    """Every ref under the prefixes, with the object it points at."""
    out = text(run(["for-each-ref", "--format=%(refname)%00%(objectname)", *prefixes], git_dir=git_dir))
    return dict(line.split("\0", 1) for line in out.split("\n") if line)


def ref_commit(git_dir: Path, ref: str) -> str | None:
    """What the full ref name points at, or None when there is no such ref; no other revision syntax is read."""
    proc = run(["show-ref", "--verify", "--hash", ref], git_dir=git_dir, check=False)
    return text(proc).strip() if proc.returncode == 0 else None


def read_objects(git_dir: Path, names: list[str]) -> list[tuple[str, bytes] | None]:
    """The type and content of each named object, as an object id or as <commit>:<path>; None for a name that names
    no object."""
    if not names:
        return []
    out = run(["cat-file", "--batch", "-Z"], git_dir=git_dir, input=b"".join(name.encode(errors="surrogateescape") + b"\0" for name in names)).stdout
    found: list[tuple[str, bytes] | None] = []
    at = 0
    for _ in names:
        end = out.index(b"\0", at)
        header = out[at:end].decode(errors="surrogateescape").rsplit(" ", 2)
        at = end + 1
        if len(header) == 3 and header[1] in OBJECT_TYPES and header[2].isdigit():
            size = int(header[2])
            found.append((header[1], out[at : at + size]))
            at += size + 1
        else:
            found.append(None)
    return found


def read_blobs(git_dir: Path, names: list[str]) -> list[bytes | None]:
    """The content of each named blob, as an object id or as <commit>:<path>; None for a name that is no blob."""
    return [found[1] if found is not None and found[0] == "blob" else None for found in read_objects(git_dir, names)]


def tree_entries(git_dir: Path, names: list[str]) -> list[dict[str, str] | None]:
    """The entries of each named tree, as <commit>:<path> with the commit's full id, by name with their object ids;
    None for a name that is no tree. The commit id's length is the length of the ids inside the trees."""
    found: list[dict[str, str] | None] = []
    for name, tree in zip(names, read_objects(git_dir, names), strict=True):
        if tree is None or tree[0] != "tree":
            found.append(None)
            continue
        size, data, entries, at = len(name.partition(":")[0]) // 2, tree[1], {}, 0
        while at < len(data):
            end = data.index(b"\0", at)
            entries[data[at:end].partition(b" ")[2].decode(errors="surrogateescape")] = data[end + 1 : end + 1 + size].hex()
            at = end + 1 + size
        found.append(entries)
    return found


def commit_times(git_dir: Path, commits: list[str]) -> dict[str, int]:
    """The committer time of each named commit that exists, in seconds since the epoch."""
    found = {}
    for sha, commit in zip(commits, read_objects(git_dir, commits), strict=True):
        if commit is not None and commit[0] == "commit":
            for line in commit[1].partition(b"\n\n")[0].split(b"\n"):
                if line.startswith(b"committer "):
                    found[sha] = int(line.rsplit(b" ", 2)[1])
    return found


def list_tree(git_dir: Path, commit: str) -> dict[str, str]:
    """Every file of the commit's tree, by path, as its blob id."""
    out = text(run(["ls-tree", "-r", "-z", "--full-tree", commit], git_dir=git_dir))
    files = {}
    for entry in out.split("\0"):
        if entry:
            meta, _, path = entry.partition("\t")
            files[path] = meta.split()[2]
    return files


def tree_entry(git_dir: Path, commit: str, path: str) -> tuple[str, str, str] | None:
    """The mode, type and object id of the exact path in the commit's tree, or None when it holds no such path."""
    out = text(run(["ls-tree", "-z", "--full-tree", commit, "--", path], git_dir=git_dir))
    for entry in out.split("\0"):
        meta, _, found = entry.partition("\t")
        if found == path:
            mode, kind, sha = meta.split()
            return mode, kind, sha
    return None


PLAIN_MODES = ("100644", "100755")


def plain_files(git_dir: Path, commit: str) -> dict[str, str]:
    """Every plain file of the commit's tree, by path, as its blob id: no link and no submodule."""
    out = text(run(["ls-tree", "-r", "-z", "--full-tree", commit], git_dir=git_dir))
    files = {}
    for entry in out.split("\0"):
        meta, _, path = entry.partition("\t")
        if entry and meta.split()[0] in PLAIN_MODES:
            files[path] = meta.split()[2]
    return files


def files_at(git_dir: Path, commit: str | None, paths: list[str]) -> dict[str, bytes | bool | None]:
    """What the commit holds at each path: the bytes of a plain file; None where it holds nothing and a file could
    be added; False for anything else, which is a folder, a link, a submodule, a path below a file, or any path when
    there is no commit."""
    if commit is None or not paths:
        return dict.fromkeys(paths, False)
    above = {path: ["/".join(path.split("/")[:depth]) for depth in range(1, path.count("/") + 1)] for path in paths}
    asked = sorted({*paths, *(folder for folders in above.values() for folder in folders)})
    # With -t git also lists a folder it goes into for another asked path, which it leaves out otherwise.
    out = text(run(["ls-tree", "-t", "-z", "--full-tree", commit, "--", *asked], git_dir=git_dir))
    entries = {}
    for entry in out.split("\0"):
        meta, _, path = entry.partition("\t")
        if entry:
            entries[path] = meta.split()
    plain = [path for path in paths if path in entries and entries[path][0] in PLAIN_MODES]
    contents = dict(zip(plain, read_blobs(git_dir, [entries[path][2] for path in plain]), strict=True))
    found: dict[str, bytes | bool | None] = {}
    for path in paths:
        if path in entries:
            found[path] = contents[path] if path in contents and contents[path] is not None else False
        else:
            found[path] = False if any(folder in entries and entries[folder][1] != "tree" for folder in above[path]) else None
    return found


def object_type(git_dir: Path, sha: str) -> str | None:
    proc = run(["cat-file", "-t", sha], git_dir=git_dir, check=False)
    return text(proc).strip() if proc.returncode == 0 else None


def hash_blob(git_dir: Path, data: bytes) -> str:
    return text(run(["hash-object", "-w", "--stdin"], git_dir=git_dir, input=data)).strip()


def write_tree(git_dir: Path, files: Mapping[str, str], mode: str = "100644") -> str:
    """A tree holding each path's blob id with the given file mode, and the folders the paths need."""
    entries: list[str] = []
    folders: dict[str, dict[str, str]] = {}
    for path, blob in files.items():
        head, _, rest = path.partition("/")
        if rest:
            folders.setdefault(head, {})[rest] = blob
        else:
            entries.append(f"{mode} blob {blob}\t{path}")
    for name, inside in folders.items():
        entries.append(f"040000 tree {write_tree(git_dir, inside, mode)}\t{name}")
    listing = "".join(f"{entry}\0" for entry in entries).encode(errors="surrogateescape")
    return text(run(["mktree", "-z"], git_dir=git_dir, input=listing)).strip()


def commit_tree(git_dir: Path, tree: str, parents: list[str], message: str, name: str) -> str:
    """A review ref commit whose author and committer are the screen name, with an empty email."""
    args = ["commit-tree", tree]
    for parent in parents:
        args += ["-p", parent]
    identity = {"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": "", "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": ""}
    return text(run(args, git_dir=git_dir, input=message.encode(), env=identity)).strip()


# The merge commit, an ordinary commit of redline's, has the user.name and user.email of git's configuration and
# nothing else: git's identity variables in the environment would win over them.
IDENTITY_VARIABLES = frozenset({"GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"})


def identity_problem(git_dir: Path) -> str | None:
    """Why git's configuration gives no identity to make an ordinary commit of redline's with, or None when it
    gives one; an identity git would guess from the system does not count."""
    for who in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        proc = run(["-c", "user.useConfigOnly=true", "var", who], git_dir=git_dir, unset=IDENTITY_VARIABLES, check=False)
        if proc.returncode != 0:
            lines = proc.stderr.decode(errors="replace").strip().split("\n")
            return lines[-1].removeprefix("fatal: ") if lines[-1] else f"git var {who} exited with {proc.returncode}"
    return None


def signs_commits(git_dir: Path) -> bool:
    proc = run(["config", "--type=bool", "commit.gpgsign"], git_dir=git_dir, check=False)
    return text(proc).strip() == "true"


def merge_commit(git_dir: Path, tree: str, parents: list[str], message: str) -> str:
    """An ordinary commit of the tree with the configured identity, signed when the repo's configuration says so,
    which commit-tree, unlike commit, does not read by itself."""
    args = ["commit-tree", *(["-S"] if signs_commits(git_dir) else []), tree]
    for parent in parents:
        args += ["-p", parent]
    return text(run(args, git_dir=git_dir, input=message.encode(), unset=IDENTITY_VARIABLES)).strip()


def update_ref(git_dir: Path, ref: str, new: str, old: str | None) -> None:
    """Points ref itself, never a ref it names, at new only while it still points at old, or while it does not exist when old is None."""
    run(["update-ref", "--no-deref", ref, new, old or ""], git_dir=git_dir)


def update_refs(git_dir: Path, updates: list[tuple[str, str, str]], verified: Mapping[str, str]) -> None:
    """Points each ref itself at its new commit, all in one transaction that fails as a whole unless every updated
    ref still points at its old one and every verified ref at the commit given for it."""
    lines = [f"update {ref}\0{new}\0{old}\0" for ref, new, old in updates] + [f"verify {ref}\0{sha}\0" for ref, sha in verified.items()]
    run(["update-ref", "--no-deref", "--stdin", "-z"], git_dir=git_dir, input="".join(lines).encode(errors="surrogateescape"))


def bundle(git_dir: Path, file: Path, refs: list[str]) -> None:
    """Writes a bundle of the refs and every object they reach to file, which git replaces whole through a lock file.

    The refs go on standard input, where git reads them as refs only, so a worktree file named like one cannot make
    them ambiguous.
    """
    run(["bundle", "create", "--quiet", str(file), "--stdin"], git_dir=git_dir, input="".join(f"{ref}\n" for ref in refs).encode(errors="surrogateescape"))


def push(git_dir: Path, repository: str, updates: Mapping[str, str]) -> dict[str, tuple[str, str]]:
    """Pushes each commit to the full ref name given for it in the repository at the URL or path, and says what
    became of each ref by git's flag and summary: * new, a space fast forwarded, = up to date, ! refused. None of the
    refspecs forces or deletes, no tag follows the commits and no submodule is pushed, whatever the configuration
    says. Raises when git fails other than by refusing refs, as when the repository cannot be reached, and when it
    reports nothing of a ref; refuses to run without refs, since git would then push what the configuration says."""
    if not updates:
        raise ValueError("git push runs only with the refs to send named")
    refspecs = [f"{sha}:{name}" for name, sha in updates.items()]
    args = ["push", "--porcelain", "--no-follow-tags", "--recurse-submodules=no", "--", repository, *refspecs]
    proc = run(args, git_dir=git_dir, check=False)
    found = {}
    for line in text(proc).split("\n"):
        fields = line.split("\t")
        if len(fields) == 3:
            found[fields[1].partition(":")[2]] = (fields[0], fields[2])
    if proc.returncode != 0 and not any(flag == "!" for flag, _ in found.values()):
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git push exited with {proc.returncode}")
    unreported = [name for name in updates if name not in found]
    if unreported:
        raise GitError(f"git push reported nothing of {', '.join(unreported)}")
    return found


def checked_out(git_dir: Path) -> set[str]:
    """The full name of each branch that a worktree of the repo has checked out."""
    out = text(run(["worktree", "list", "--porcelain", "-z"], git_dir=git_dir))
    return {field.removeprefix("branch ") for field in out.split("\0") if field.startswith("branch ")}


def merge_tree(git_dir: Path, ours: str, theirs: str) -> str | None:
    """The tree of a merge of the two commits made without a worktree, or None when they clash."""
    proc = run(["merge-tree", "--write-tree", "--no-messages", ours, theirs], git_dir=git_dir, check=False)
    if proc.returncode == 1 and proc.stdout.strip():
        return None
    if proc.returncode != 0:
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git merge-tree exited with {proc.returncode}")
    return text(proc).split("\n")[0]


def parents(git_dir: Path, commit: str) -> list[str]:
    return text(run(["rev-list", "--parents", "-n", "1", commit], git_dir=git_dir)).split()[1:]


def root_commit(git_dir: Path, commit: str) -> str:
    """The first commit of a chain whose commits each have one parent."""
    return text(run(["rev-list", "--max-parents=0", commit], git_dir=git_dir)).split("\n")[0]


def authored(git_dir: Path, head: str, start: str | None = None) -> list[tuple[str, str, str]]:
    """The commits after start up to head, or all of head's when start is None, oldest first, as (id, author's
    name, subject)."""
    span = head if start is None else f"{start}..{head}"
    out = text(run(["rev-list", "--reverse", "--no-commit-header", "--format=%H%x00%an%x00%s", span], git_dir=git_dir))
    return [(sha, author, subject) for sha, author, subject in (line.split("\0", 2) for line in out.split("\n") if line)]


def chains(git_dir: Path, tips: list[str]) -> dict[str, tuple[str | None, str, int, str]]:
    """Each commit reachable from the tips, whose commits have one parent at most, as review ref commits do: its
    parent, its author's name, its committer time in seconds since the epoch, and its subject."""
    if not tips:
        return {}
    out = text(run(["rev-list", "--no-commit-header", "--format=%H%x00%P%x00%an%x00%ct%x00%s", *tips], git_dir=git_dir))
    found = {}
    for line in out.split("\n"):
        if line:
            sha, parent, author, at, subject = line.split("\0", 4)
            found[sha] = (parent or None, author, int(at), subject)
    return found


def committer_times(git_dir: Path, start: str, head: str) -> list[int]:
    """The committer time of each commit after start up to head, in seconds since the epoch."""
    out = text(run(["rev-list", "--no-commit-header", "--format=%ct", f"{start}..{head}"], git_dir=git_dir))
    return [int(line) for line in out.split("\n") if line]


def unseen(git_dir: Path, start: str, head: str, seen: str | None) -> set[str]:
    """The commits after start up to head that the commit seen does not reach, or all of them without seen."""
    out = text(run(["rev-list", head, f"^{start}", *([f"^{seen}"] if seen else [])], git_dir=git_dir))
    return set(out.split())


def merge_base(git_dir: Path, one: str, other: str) -> str | None:
    proc = run(["merge-base", one, other], git_dir=git_dir, check=False)
    return text(proc).strip() if proc.returncode == 0 else None


def is_ancestor(git_dir: Path, ancestor: str, descendant: str) -> bool:
    """Whether ancestor is descendant or one of its ancestors."""
    return run(["merge-base", "--is-ancestor", ancestor, descendant], git_dir=git_dir, check=False).returncode == 0


def commits(git_dir: Path, start: str, head: str) -> list[tuple[str, str, str, str]]:
    """The commits after start up to head, oldest first, as (id, subject, author, author date)."""
    out = text(run(["rev-list", "--reverse", "--no-commit-header", "--format=%H%x00%s%x00%an%x00%aI", f"{start}..{head}"], git_dir=git_dir))
    found = []
    for line in out.split("\n"):
        if not line:
            continue
        sha, subject, author, at = line.split("\0")
        found.append((sha, subject, author, at))
    return found


def pathspec(path: str | None) -> list[str]:
    return [] if path is None else ["--", path]


def changed_paths(git_dir: Path, old: str, new: str, path: str | None = None) -> list[tuple[str, str]]:
    """The paths that differ between two commits, as (status letter, path), with no rename detection."""
    fields = text(run(["diff-tree", "-r", "-z", "--no-renames", "--name-status", old, new, *pathspec(path)], git_dir=git_dir)).split("\0")
    return [(fields[i], fields[i + 1]) for i in range(0, len(fields) - 1, 2)]


def patch_sections(git_dir: Path, old: str, new: str, path: str | None = None) -> list[str]:
    """Git's text diff between two commits, one section per file and two for a file whose type changed, in the
    order of changed_paths."""
    args = ["diff-tree", "-p", "-r", "--no-renames", "--no-color", "--text", "--src-prefix=a/", "--dst-prefix=b/", "-U0", old, new, *pathspec(path)]
    sections: list[str] = []
    for line in run(args, git_dir=git_dir).stdout.decode(errors="replace").split("\n"):
        if line.startswith("diff --git ") or not sections:
            sections.append("")
        sections[-1] += line + "\n"
    return sections


def patch(git_dir: Path, old: str, new: str, path: str, context: int = 3) -> str:
    """Git's line diff of one path between two commits, with the given lines of context.

    It is a text diff whatever the repo's attributes or the file's bytes say, so that a file git would call binary
    still shows which of its lines changed.
    """
    args = ["diff-tree", "-p", "-r", "--no-renames", "--no-color", "--text", "--src-prefix=a/", "--dst-prefix=b/", f"-U{context}", old, new, *pathspec(path)]
    proc = run(args, git_dir=git_dir)
    return proc.stdout.decode(errors="replace")


def edit_patch(git_dir: Path, path: str, mode: str, old_blob: str | None, new_blob: str | None) -> bytes:
    """A patch that turns the path's old blob into its new one, applicable to any tree holding the old blob there;
    an old blob of None adds the file and a new one of None removes it.

    It names full blob ids so that git's three way fallback finds the old blob, and it is a text patch whatever
    the repo's attributes say.
    """
    old, new = (write_tree(git_dir, {} if blob is None else {path: blob}, mode) for blob in (old_blob, new_blob))
    args = ["diff-tree", "-p", "-r", "--no-renames", "--no-color", "--full-index", "--text", "--src-prefix=a/", "--dst-prefix=b/", "-U3", old, new, *pathspec(path)]
    return run(args, git_dir=git_dir).stdout



def toplevel(cwd: Path) -> Path:
    """The top folder of the worktree that cwd is in."""
    return Path(text(run(["rev-parse", "--show-toplevel"], cwd=cwd)).removesuffix("\n"))


def worktree_files(worktree: Path) -> list[str]:
    """Every file below the folder that git tracks or would add, by its path from that folder."""
    out = text(run(["ls-files", "-z", "-c", "-o", "--exclude-standard"], cwd=worktree))
    return [path for path in out.split("\0") if path]


def tracked(worktree: Path, path: str) -> bool:
    """Whether the worktree's index holds a file at exactly the path."""
    return path in text(run(["ls-files", "-z", *pathspec(path)], cwd=worktree)).split("\0")


def has_tracked_changes(worktree: Path) -> bool:
    """Whether the worktree or its index differs from its HEAD in a file git tracks; untracked files do not count."""
    return bool(run(["status", "--porcelain=v1", "-z", "--untracked-files=no"], cwd=worktree).stdout)


def apply_three_way(worktree: Path, patch: bytes) -> subprocess.CompletedProcess[bytes]:
    """Applies the patch to the worktree and its index, merging with the blob the patch names as its old side when
    it does not apply as it is, and leaving conflict markers where the merge clashes; whitespace is taken as it is."""
    return run(
        ["-c", "apply.whitespace=nowarn", "-c", "apply.ignoreWhitespace=no", "apply", "--3way", "--whitespace=nowarn"],
        cwd=worktree,
        input=patch,
        check=False,
    )


def has_unmerged(worktree: Path) -> bool:
    return bool(run(["ls-files", "--unmerged", "-z"], cwd=worktree).stdout)


# The files and folders git keeps in a worktree's git directory while a merge, cherry pick, revert, rebase or a
# sequence of them waits to be finished.
OPERATIONS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer")


def operation_in_progress(worktree: Path) -> str | None:
    """The name of what git keeps for an operation in progress in the worktree, or None when there is none."""
    own = Path(text(run(["rev-parse", "--absolute-git-dir"], cwd=worktree)).removesuffix("\n"))
    return next((name for name in OPERATIONS if (own / name).exists()), None)
