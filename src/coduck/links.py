"""Links to files of other repositories, rules 155 to 168: an address of a file on github.com, read from a clone that a
review names, a known repository, as CoDuck's view of the file shows it, and the address that coduck link makes of a
file of the clone it runs in. Reading fetches nothing, writes nothing, reads only objects and configuration of clones
that reviews name, and names a remote by its name alone, rule 165."""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from coduck import clones, common, git, issues, review
from coduck import state as store

HOST = "github.com"
NOT_A_FILE = "not the address of a file on github.com: CoDuck reads https://github.com/OWNER/REPO/blob/REF/PATH, with no user, password or port"
# A candidate ref holding what git takes in no ref name is never asked of git, rule 158.
NO_REF = re.compile(r"[:^~?*\[\\\s\x00-\x1f\x7f]|\.\.|@\{")
KINDS = {"040000": "folder", "120000": "link", "160000": "submodule"}


@dataclass(frozen=True)
class Address:
    """What an address of a file on github.com names, rule 155: its owner and repository as written, and the segments
    after blob, each decoded, which the clone that reads it splits into the ref and the path."""

    owner: str
    repo: str
    segments: tuple[str, ...]


def github_file(address: str) -> Address | None:
    """Rule 155: the owner, the repository and the segments of an address https://github.com/OWNER/REPO/blob/REF/PATH,
    the host in any case, with any query and # part and no user, password or port; its path split at the slashes
    before each segment is decoded, as the server splits an address, so that %2F stays inside its segment. None for
    any other address, one with an empty, . or .. segment, or with a segment that holds a NUL or another control
    character once decoded, among them, so that an address never names more than the objects it is read as.
    githubFile in the page's core.js reads the same shape, so the two change together."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return None
    if parts.scheme != "https" or parts.netloc.casefold() != HOST:
        return None
    raw = parts.path.split("/")[1:]
    if len(raw) < 5 or raw[2] != "blob" or not all(raw):
        return None
    decoded = [unquote(segment) for segment in raw]
    # A NUL decoded from a segment would end a name of git's batch reads and start another.
    if any(segment in ("", ".", "..") or common.CONTROL.search(segment) for segment in decoded):
        return None
    return Address(decoded[0], decoded[1], tuple(decoded[3:]))


def records() -> dict[str, dict | str]:
    """The record of every review ref of the state repository, read in one batch, or why one is no review."""
    held = review.tips()
    return review.records_of(store.path(), held) if held else {}


def fits(url: str, owner: str, repo: str) -> bool:
    """Whether a remote's URL names the repository OWNER/REPO of github.com, by issues.one_repository; a URL that is a
    path of this machine names none, and is not resolved, so that no other repository is read, rule 165."""
    return issues.local_path(url) is None and issues.one_repository(url, f"https://{HOST}/{owner}/{repo}")


def known(owner: str, repo: str) -> list[tuple[Path, str]]:
    """Rules 157 and 360: each pair of a clone and a remote that names the repository, the clones being those the
    registry names, of every product, where git reads a repository on this machine, by path, and their remotes as
    their configuration holds them now, in their order. No other clone is read."""
    held = [clone for clone in sorted({Path(path) for paths in clones.read().values() for path in paths}) if git.is_repository(clone)]
    return [(clone, remote) for clone in held for remote in dict.fromkeys(name for name, url in review.remotes_of(clone) if fits(url, owner, repo))]


@dataclass(frozen=True)
class Resolved:
    """What a clone holds of an address, rules 158 and 163: the ref as the address writes it, the ref read, None for a
    commit, the commit, the path, and what is at the path there, file or link, or else the words of why it is none."""

    ref: str
    read: str | None
    commit: str
    path: str
    kind: str | None
    why: str | None = None


def candidates(remote: str, segments: Sequence[str]) -> list[tuple[int, str, str, str | None]]:
    """Rule 158: each way the leading segments may name a ref, longest first, and at each length the tracking branch
    of the remote, then a tag, then a local branch; HEAD the remote's and a full commit id that commit, at the first
    segment alone. Each as the number of segments it takes, a segment that holds an encoded slash being one, the ref
    the address writes, the name asked of git and the ref read."""
    found = []
    for length in range(len(segments) - 1, 0, -1):
        name = "/".join(segments[:length])
        if length == 1 and name == "HEAD":
            found.append((length, name, f"refs/remotes/{remote}/HEAD", f"refs/remotes/{remote}/HEAD"))
        elif length == 1 and common.COMMIT.fullmatch(name):
            found.append((length, name, name, None))
        elif not NO_REF.search(name):
            found += [(length, name, ref, ref) for ref in (f"refs/remotes/{remote}/{name}", f"refs/tags/{name}", f"refs/heads/{name}")]
    return found


def at_path(clone: Path, commit: str, path: str) -> tuple[str | None, str | None]:
    """What the commit holds at the path: file or link with no words, or none with the words of what is there
    instead, read from its folder's one tree object."""
    folder, _, entry = path.rpartition("/")
    (listing,) = git.tree_modes(clone, [f"{commit}:{folder}"])
    mode = None if listing is None or entry not in listing else listing[entry][0]
    kind = None if mode is None else KINDS.get(mode, "file")
    if kind in ("file", "link"):
        return kind, None
    return None, {None: "nothing is there", "folder": "it is a folder", "submodule": "it is a submodule"}[kind]


def resolved(clone: Path, remote: str, segments: Sequence[str]) -> Resolved | str:
    """Rules 158 and 163: the longest ref of the clone that the address's leading segments name, by one batch of
    reads, and what is at the rest of them, the path, at its commit; or the words of why the clone holds no such ref,
    which name the clone and the remote and never its URL."""
    asked = candidates(remote, segments)
    ids = git.object_ids(clone, [f"{name}^{{commit}}" for _, _, name, _ in asked])
    for (length, ref, _, read), found in zip(asked, ids, strict=True):
        if found is not None and found[1] == "commit":
            path = "/".join(segments[length:])
            kind, why = at_path(clone, found[0], path)
            return Resolved(ref, read, found[0], path, kind, None if why is None else f"{path} is no file at {ref} ({found[0][:7]}) in the clone {clone}: {why}")
    if segments[0] == "HEAD":
        return f"the clone {clone} does not know which branch is HEAD of remote {remote}; git remote set-head {remote} BRANCH says it"
    return f"the clone {clone} holds no branch, tag or commit of remote {remote} that {'/'.join(segments)} starts with; it may not have fetched it"


def branch_of(resolved: Resolved, remote: str) -> str | None:
    """The branch a resolved ref is, a tracking branch of the remote or a local branch, None for HEAD, a tag or a
    commit."""
    for prefix in (f"refs/remotes/{remote}/", "refs/heads/"):
        if resolved.read is not None and resolved.read.startswith(prefix) and resolved.read != f"refs/remotes/{remote}/HEAD":
            return resolved.read.removeprefix(prefix)
    return None


def linked_view(address: str, cat: issues.Catalog | None = None) -> dict:
    """Rules 157 to 165: what CoDuck shows of a file that an address on github.com names. A repository no clone of a
    review knows answers known false. Where the ref is a branch with an open review of a product of a clone that
    knows it, the review a command run in that clone takes, the review and the path, rule 159; else the file of the
    first clone by path that holds the ref and a file at the path, with the ref read, its commit, the clone and the
    remote, and its text, none for a binary file, rule 160. Refused with a sentence for each clone that holds no such
    ref or file, rule 163, and refused without repeating it for an address of another shape, rule 155. The catalog
    the products of the clones are read with is the one given, as the server keeps it, or else one read when first
    needed, once for every clone."""
    named = github_file(address)
    if named is None:
        raise common.Malformed(NOT_A_FILE)
    found = records()
    pairs = known(named.owner, named.repo)
    if not pairs:
        return {"known": False}
    tried = [(clone, remote, resolved(clone, remote, named.segments)) for clone, remote in pairs]
    for clone, remote, result in tried:
        branch = None if isinstance(result, str) else branch_of(result, remote)
        if branch is None or not isinstance(result, Resolved):
            continue
        cat = review.catalog_of(cat)
        under = review.open_in(found, branch, review.clone_products(clone, cat)[0])
        if len(under) == 1:
            return {"review": under[0], "path": result.path}
    for clone, remote, result in tried:
        if isinstance(result, Resolved) and result.kind is not None:
            (data,) = git.read_blobs(clone, [f"{result.commit}:{result.path}"])
            text = None if data is None or review.is_binary(data) else data.decode(errors="replace")
            return {"ref": result.ref, "read": result.read, "commit": result.commit, "clone": str(clone), "remote": remote, "path": result.path, "kind": result.kind, "language": review.language_of(result.path), "text": text}
    raise common.NotFound(". ".join(result if isinstance(result, str) else str(result.why) for _, _, result in tried))


def github_repository(url: str) -> tuple[str, str] | None:
    """Rule 168: OWNER and REPO of a remote's URL on github.com, as written, its user and password never read: an
    address with a scheme or git's short form for ssh, without a closing .git; None for any other host, a host that
    is a name of the ssh configuration among them, and for a path of this machine."""
    if issues.local_path(url) is not None:
        return None
    found = issues.SCHEMED.fullmatch(url) or issues.SCP_LIKE.fullmatch(url)
    if found is None or issues.PORT.sub("", found[1]).casefold() != HOST:
        return None
    parts = found[2].split("?", 1)[0].split("#", 1)[0].strip("/").removesuffix(".git").split("/")
    return (parts[0], parts[1]) if len(parts) == 2 and all(parts) else None


def address(cwd: Path, where: str, at: str | None, remote: str | None) -> str:
    """Rules 166 to 168: the address on github.com of the file at PATH of where, read from cwd, with the heading after
    its first # as given: on the current branch, or the branch, tag, HEAD or full commit at names, of the remote
    given, by default the upstream remote of the branch the address names, else origin. Refused, in words that say
    what to do, outside a worktree, for a detached HEAD without at, a remote that is not there or not on github.com,
    a branch the remote lacks as the clone knows it, a ref the clone lacks, a path outside the worktree, and a path
    that is no file at the commit the address names. It fetches nothing and writes nothing."""
    clone = git.worktree_repo(cwd)
    if clone is None:
        raise common.Refused("coduck link runs in a worktree of a clone")
    given, hashed, heading = where.partition("#")
    top = git.toplevel(cwd)
    inside = Path(os.path.normpath(cwd / given))
    if inside != top and not inside.is_relative_to(top):
        raise common.Refused(f"{given} is outside this worktree")
    path = inside.relative_to(top).as_posix()
    ref = at if at is not None else git.current_branch(cwd)
    if ref is None:
        raise common.Refused("HEAD is detached; name a ref with -a")
    name = remote if remote is not None else git.settings([f"branch.{ref}.remote"], git_dir=clone).get(f"branch.{ref}.remote", "origin")
    urls = [url for found, url in review.remotes_of(clone) if found == name]
    if not urls:
        raise common.Refused(f"there is no remote {name} in this clone")
    repository = github_repository(urls[0])
    if repository is None:
        raise common.Refused(f"remote {name} is not on github.com, the one host whose addresses CoDuck makes: {issues.without_secrets(urls[0])}")
    commit, said = named_commit(clone, name, ref, at is None)
    kind, why = at_path(clone, commit, path) if path != "." else (None, "it is a folder")
    if kind is None:
        raise common.Refused(f"{path} is no file at {said}: {why}")
    owner, repo = repository
    return f"https://{HOST}/{owner}/{repo}/blob/{quote(ref)}/{quote(path)}" + (f"#{heading}" if hashed else "")


def named_commit(clone: Path, remote: str, ref: str, current: bool) -> tuple[str, str]:
    """Rules 166 and 167: the commit the address of a ref names, and the words that name it with its short id: the
    remote's tracking branch, its HEAD, the tag or the commit, read in the clone; a branch the remote lacks and a ref
    the clone lacks refused. The current branch is read as a branch alone."""
    if ref == "HEAD":
        asked = [("HEAD", f"refs/remotes/{remote}/HEAD", f"HEAD of remote {remote}")]
    elif common.COMMIT.fullmatch(ref):
        asked = [("commit", ref, "the commit")]
    elif NO_REF.search(ref):
        asked = []
    else:
        asked = [("branch", f"refs/remotes/{remote}/{ref}", f"the branch {ref}")] + ([] if current else [("tag", f"refs/tags/{ref}", f"the tag {ref}")]) + [("local", f"refs/heads/{ref}", "")]
    ids = git.object_ids(clone, [f"{name}^{{commit}}" for _, name, _ in asked])
    for (what, _, said), found in zip(asked, ids, strict=True):
        if found is not None and found[1] == "commit":
            if what == "local":
                raise common.Refused(f"branch {ref} is not on remote {remote} as this clone knows it; push it, or name another ref with -a")
            return found[0], f"{said} {found[0][:7]}" if what == "commit" else f"{said} ({found[0][:7]})"
    if ref == "HEAD":
        raise common.Refused(f"this clone does not know which branch is HEAD of remote {remote}; git remote set-head {remote} BRANCH says it")
    raise common.Refused(f"there is no branch, tag or commit {ref} of remote {remote} in this clone")
