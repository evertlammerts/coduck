"""Files attached to products, projects, issues and reviews, rules 260 to 297: a plain file on main of the state
repository at assets/FOLDER/NAME/FILE, which its path alone ties to its thing. A product, a project and an issue take
files while their file is on main, read or not, and a review while its ref is there, read or not. An attach is one
commit on main that adds one file under a name made from the one given, and nothing else; CoDuck never changes,
renames, moves or deletes such a file, and bytes the thing's folder holds already attach nothing."""

from __future__ import annotations

import base64
import re
import unicodedata
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.parse import quote

from coduck import common, git, names
from coduck import state as store

ROOT = "assets"
# The kind of thing each folder of the routes holds the files of, rule 260, and the folder of each kind.
OWNERS = {"products": "product", "projects": "project", "issues": "issue", "reviews": "review"}
FOLDER_OF = {kind: folder for folder, kind in OWNERS.items()}
# The files of a review named by its branch are under this folder, at the path of its ref after names.PREFIX, so
# that no folder of one review is a file of another, rule 347.
BRANCHES = "branches"
# The kind of thing each folder under ROOT holds the files of.
FOLDERS = OWNERS | {BRANCHES: "review"}
# The most bytes a file attached holds, rule 268.
LIMIT = 5 * 2**20
STORED = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")
LONGEST = 100
STEM = 80
SUFFIX = 10
# The suffixes of the files that the page shows as images and the server serves as one, by the type it serves,
# rules 277 and 294; every other file is served to download, an SVG among them, rule 295.
IMAGES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
# The suffix a file given without a name takes from its type, rule 289.
TYPED = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp"}
EMPTY = "the file is empty, so there is nothing to attach"


def too_large(size: int, what: str = "this one") -> str:
    """Rule 268: the words that refuse a file of more bytes than LIMIT, what being the file as its sender names it."""
    return f"a file attached holds at most {LIMIT:,} bytes (5 MB), and {what} holds {size:,}"


def checked(data: bytes, what: str = "this one") -> bytes:
    """Rule 268: the bytes of a file to attach, refused when there are none or more than LIMIT."""
    if not data:
        raise common.Malformed(EMPTY)
    if len(data) > LIMIT:
        raise common.Refused(too_large(len(data), what))
    return data


def is_stored(name: str) -> bool:
    """Rule 264: whether a name is one that an attach stores."""
    return len(name) <= LONGEST and STORED.fullmatch(name) is not None


def plain(text: str) -> str:
    """Rule 265: the text in lower case without its accents, by its compatibility decomposition with the combining
    marks dropped."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def made_name(given: str | None, kind_of: str | None = None) -> str:
    """Rule 265: the name a given name is made into, a name of rule 264: what follows its last slash or backslash,
    split at its last dot that has a character before it into a stem and a suffix, both in lower case without
    accents; in the stem each run of other characters than a to z and 0 to 9 one hyphen, but a lone dot, its ends
    trimmed of dots and hyphens, cut to STEM characters and trimmed again; the suffix of its a to z and 0 to 9 alone,
    at most SUFFIX. An empty stem is file, or pasted for an empty name or none, which takes the suffix of kind_of,
    its type, where that is an image type of TYPED."""
    if not given:
        suffix = TYPED.get((kind_of or "").partition(";")[0].strip().lower(), "")
        return "pasted" + (f".{suffix}" if suffix else "")
    base = re.split(r"[/\\]", given)[-1]
    dot = base.rfind(".")
    stem, suffix = (base[:dot], base[dot + 1 :]) if dot > 0 else (base, "")
    stem = re.sub(r"[^a-z0-9]+", lambda run: "." if run.group() == "." else "-", plain(stem)).strip(".-")
    stem = stem[:STEM].strip(".-") or "file"
    suffix = re.sub(r"[^a-z0-9]", "", plain(suffix))[:SUFFIX]
    return stem + (f".{suffix}" if suffix else "")


def numbered(name: str, held: set[str]) -> str:
    """Rule 266: the name, or where a name the folder holds is it in any case, STEM-2.SUFFIX, then 3 and on, the first
    that the folder holds in no case."""
    taken = {found.casefold() for found in held}
    if name.casefold() not in taken:
        return name
    stem, dot, suffix = name.rpartition(".") if "." in name else (name, "", "")
    count = 2
    while f"{stem}-{count}{dot}{suffix}".casefold() in taken:
        count += 1
    return f"{stem}-{count}{dot}{suffix}"


def image_type(name: str) -> str | None:
    """Rules 277 and 294: the image type a file is served as and shown as, by its suffix in any case, None for a file
    served to download."""
    stem, dot, suffix = name.rpartition(".")
    return IMAGES.get(suffix.lower()) if dot and stem else None


def folder_of(kind: str, name: str) -> str:
    """Rule 347: the folder under ROOT of the files of the thing of the kind named in full."""
    return BRANCHES if kind == "review" and names.parts(name) is not None else FOLDER_OF[kind]


def here_of(folder: str, name: str) -> str:
    """Rules 260 and 347: the path of the folder of a thing's files, assets/FOLDER/NAME, and for a review named by
    its branch assets/branches/ and the path of its ref after names.PREFIX."""
    return f"{ROOT}/{folder}/{names.ref_of(name).removeprefix(names.PREFIX) if folder == BRANCHES else name}"


def address(folder: str, name: str, file: str) -> str:
    """Rules 275 and 347: the link to a file attached, from the root of the state repository: its path, each segment
    percent-encoded with no character kept, so that a branch that holds # or %2F keeps its meaning."""
    return "".join(f"/{quote(part, safe='')}" for part in f"{here_of(folder, name)}/{file}".split("/"))


def markdown(folder: str, name: str, file: str) -> str:
    """Rule 280: the line that puts a file attached into a text: an image for one of IMAGES, a link otherwise."""
    link = f"[{file}]({address(folder, name, file)})"
    return "!" + link if image_type(file) else link


def held_in(snapshot: store.Snapshot, here: str) -> tuple[dict[str, store.Entry], set[str]]:
    """The entries directly in the folder here of the snapshot by their names, and every name held there, a folder's
    among them."""
    entries = {path.removeprefix(here): entry for path, entry in snapshot.entries.items() if path.startswith(here) and "/" not in path.removeprefix(here)}
    folders = {path.removeprefix(here) for path in snapshot.folders if path.startswith(here) and "/" not in path.removeprefix(here)}
    return entries, set(entries) | folders


def attach(by: common.Writer, kind: str, name: str, given: str | None, data: bytes, kind_of: str | None = None) -> dict:
    """Rules 261 and 264 to 270: the file of the bytes attached to the thing of the kind named in full, under the name
    made of the one given, numbered past every name its folder holds in any case, by one commit on main through
    state.write_many that adds that file alone, as attach_change makes it. Answers the version of main, the file's
    path, its link, its line of Markdown, its name, whether it shows as an image, and whether the attach wrote."""
    checked(data)
    found = store.write_many(by, [attach_change(kind, name, made_name(given, kind_of), base64.b64encode(data).decode())])
    return {"version": found["version"]} | found["results"][0]


def attach_change(kind: str, name: str, made: str, data: str, file: str | None = None) -> store.Change:
    """Rules 261, 264 to 270 and 391: the change that adds the bytes, given in base64 as an entry of the log holds
    them by value, to the folder of the thing of the kind named in full. Made now, it takes the name made numbered
    past every name the folder holds in any case, and bytes that a file of the folder holds already under a name of
    rule 264 attach nothing and answer that file. On a replay the file the entry chose governs, since the write
    handed out its address: it lands where no name of the folder is it in any case, the same bytes under another
    name among them, is nothing where a file of exactly that name holds the same bytes, and is held back otherwise.
    Refused where the thing is not there, as a file on main for a product, a project or an issue, read or not, and
    as a ref for a review, read or not."""
    folder = folder_of(kind, name)
    here = f"{here_of(folder, name)}/"
    content = base64.b64decode(data)
    sha = git.blob_id(store.path(), content)

    def answer(chosen: str) -> dict:
        return {"path": here + chosen, "link": address(folder, name, chosen), "markdown": markdown(folder, name, chosen), "name": chosen, "image": image_type(chosen) is not None}

    def change(snapshot: store.Snapshot) -> store.Made:
        there = name in snapshot.reviews if kind == "review" else f"{folder}/{name}.md" in snapshot.entries
        if not there:
            raise common.NotFound(f"there is no {kind} {name}")
        entries, held = held_in(snapshot, here)
        if file is not None:
            found = entries.get(file)
            if found is not None and found.mode in git.PLAIN_MODES and found.sha == sha:
                return store.Made(f"attach {file} to {kind} {name}", {}, answer(file))
            if numbered(file, held) != file:
                raise common.Refused(f"{kind} {name} holds another file named {file} already")
        else:
            same = sorted(found for found, entry in entries.items() if entry.mode in git.PLAIN_MODES and entry.sha == sha and is_stored(found))
            if same:
                return store.Made(f"attach {same[0]} to {kind} {name}", {}, answer(same[0]))
        chosen = numbered(made, held) if file is None else file
        entry = {"maker": "attach", "args": {"kind": kind, "name": name, "made": made, "data": data, "file": chosen}}
        return store.Made(f"attach {chosen} to {kind} {name}", {here + chosen: content}, answer(chosen), data=entry)

    return change


store.MAKERS["attach"] = attach_change


def attached(where: Path | None) -> dict[str, store.Stamp]:
    """Rules 271 and 347: the stamps of the newest attaches along the commit main points at, as attached_at reads
    them; none while there is no state repository or no main."""
    main = None if where is None else git.ref_commit(where, store.MAIN)
    return {} if where is None or main is None else attached_at(where, main)


def attached_at(where: Path, commit: str) -> dict[str, store.Stamp]:
    """Rules 271 and 347: by FOLDER/NAME, FOLDER the one OWNERS names for the thing's kind, so reviews for a review of
    either family, the stamp of the newest commit along the commit of main that added a file to the folder of that
    thing, from one log of its history under ROOT, merges left out as the history of a thing's file leaves them out;
    a file changed after it was added moves nothing. A function of that commit alone, so the server's catalog keeps
    it with the commit, rule 428."""
    return attaches_in(git.file_log(where, commit, [ROOT]))


def attaches_in(log: Sequence[tuple[str, str, int, str, Sequence[tuple[str, str]]]]) -> dict[str, store.Stamp]:
    """By FOLDER/NAME, the stamp of the newest commit of the log, given newest first as git.file_log gives it, that
    added a file to the folder of that thing; every other path of the log is passed over."""
    found: dict[str, store.Stamp] = {}
    for _, author, when, message, changes in log:
        for status, path in changes:
            owner = owner_of(path) if status == "A" else None
            if owner is not None:
                found.setdefault(f"{FOLDER_OF[FOLDERS[owner[0]]]}/{owner[1]}", store.stamped(author, when, message))
    return found


def owner_of(path: str) -> tuple[str, str, str] | None:
    """Rules 260 and 347: the folder, the thing's name and the file of a path that is a file attached,
    assets/FOLDER/NAME/FILE with FOLDER one of OWNERS, or assets/branches/, the path of a review's ref after
    names.PREFIX and FILE; None for any other path."""
    parts = path.split("/")
    if len(parts) < 4 or parts[0] != ROOT or not all(parts[1:]):
        return None
    if parts[1] == BRANCHES:
        name = names.name_of(names.PREFIX + "/".join(parts[2:-1]))
        return None if name is None else (BRANCHES, name, parts[-1])
    if len(parts) != 4 or parts[1] not in OWNERS:
        return None
    return parts[1], parts[2], parts[3]


def served(segments: list[str]) -> str | None:
    """Rules 296 and 347: the path on main that a download asks for by the decoded segments after assets in its
    address, or None where they are not a folder of OWNERS, a name and a file, or branches, the path of a review's ref
    after names.PREFIX and a file, or where one of them is empty, . or .., or holds a slash or a control character;
    compared exactly, never as a pattern."""
    if any(not part or part in (".", "..") or "/" in part or common.CONTROL.search(part) for part in segments):
        return None
    path = "/".join([ROOT, *segments])
    if segments[:1] == [BRANCHES]:
        return path if owner_of(path) is not None else None
    return path if len(segments) == 3 and segments[0] in OWNERS else None


def read_served(path: str) -> bytes | None:
    """Rules 293 and 296: the bytes of the plain file at exactly the path on main as it is now, None where main holds
    no plain file there, a link, a submodule and a folder among them; refused as a read is for a state repository
    CoDuck cannot read."""
    where = store.repository()
    if where is None:
        return None
    main = store.version()
    if main is None:
        return None
    found = git.tree_entry(where, main, path)
    if found is None or found[0] not in git.PLAIN_MODES or found[1] != "blob":
        return None
    (data,) = git.read_blobs(where, [found[2]])
    return data


def download_headers(file: str) -> dict[str, str]:
    """Rule 294: how a file attached is served: as one of the four image types by its suffix, which a browser shows,
    or as bytes to download under its name."""
    shown = image_type(file)
    if shown is not None:
        return {"Content-Type": shown}
    return {"Content-Type": "application/octet-stream", "Content-Disposition": f"attachment; filename*=UTF-8''{quoted(file)}"}


def quoted(name: str) -> str:
    """A name as the extended form of a header's parameter writes it, RFC 8187: UTF-8, each byte outside its
    characters percent-encoded."""
    return quote(name, safe="!#$&+^`|")


# What every answer of a download carries, rule 294: no browser guesses another type, a file opened whole runs no
# script with CoDuck's origin, and no page of another site shows or probes the files.
GUARDS: Mapping[str, str] = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox", "Cross-Origin-Resource-Policy": "same-origin"}
