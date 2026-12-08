"""What every module of CoDuck shares: the refusals, the state folder and the state repository's path in it, the
settings, read there alone, the screen names and the writer with its side, times, the version of the package, the
tries of a compare and swap, and the trailers of a commit's message."""

from __future__ import annotations

import json
import os
import random
import re
import secrets
import time
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from importlib import metadata
from pathlib import Path

from coduck import git

WEBUSER = "coduck.webuser"
CLIUSER = "coduck.cliuser"
DEFAULT_CLIUSER = "agent"
# What git drops from either end of a name it stores as a commit's author or committer, as git 2.50 does: control
# characters, the space and ,:;"'\ besides < and >, which it drops anywhere.
TRIMMED = "".join(map(chr, range(1, 33))) + ",:;\"'\\<>"
ATTEMPTS = 50
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
SCREEN_NAME = re.compile(f"(?![{re.escape(TRIMMED)}])[^\n\r<>]+(?<![{re.escape(TRIMMED)}])")
# The action id that names a write and the commit it becomes, rules 351 and 380.
ACTION_ID = re.compile(r"[0-9a-f]{32}")
# A version of a ref, rule 352: the action id of its newest commit, or the commit's id where it carries none.
VERSION = re.compile(r"[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}")
# Each trailer review.commit_change and state.message write, and the one form of its value that is read back.
TRAILERS = {"Head": COMMIT, "Merge-Base": COMMIT, "Action": ACTION_ID, "Role": re.compile("reviewer|agent"), "Through": SCREEN_NAME, "Coduck": re.compile(r"\S+")}
REVIEWER = "reviewer"
AGENT = "agent"
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
# The signal of a change, rule 422, in the state folder beside the state repository.
SIGNAL = "changed"


class Refused(Exception):
    """A command or request that CoDuck refuses; the message says why."""


class NotFound(Refused):
    """A repo, review, thread, draft or file that does not exist."""


class Malformed(Refused):
    """A request whose content is not what its action takes."""


@dataclass(frozen=True)
class Names:
    """The screen names of the settings: the web user, whom the server writes as, or None when neither
    coduck.webuser nor user.name is set, and the command user, whom a command writes as when -n gives no name."""

    web: str | None
    cli: str


def screen_name(setting: str, name: str) -> str:
    """The name, which must be one line that git stores as a commit's author exactly as given, since wait tells the
    caller's own commits by it."""
    if not SCREEN_NAME.fullmatch(name):
        raise Refused(f"{setting} must be one line that git stores as given: not empty, no < or >, and no white space, control character or one of ,:;\"'\\ at either end: {name!r}")
    return name


@dataclass(frozen=True)
class Writer:
    """Who writes to a review: the screen name, and the side, the reviewer's for the server and an agent's for a
    command, which the write records; a migration writes for neither side. A command that posts a message for the
    reviewer writes as the reviewer, through the name it runs under, which the write records too, rule 59."""

    name: str
    role: str | None
    through: str | None = None


def caller_name(names: Names, given: str | None) -> str:
    """The name a command writes under and counts as its caller's: the one -n gives, a screen name that is not the
    web user's in any case, or else the command user."""
    if given is None:
        return names.cli
    screen_name("the name that -n gives", given)
    if names.web is not None and given.casefold() == names.web.casefold():
        raise Refused(f"the name that -n gives, {given}, is the name of {WEBUSER}, {names.web}, ignoring case: the server writes as {WEBUSER}, so a command writes under another name")
    return given


def state_repository() -> Path:
    """Where the state repository is, in the state folder, whether or not anything is there yet."""
    return state_dir() / "state.git"


def settings(keys: list[str]) -> dict[str, str]:
    """The one place CoDuck reads its settings, coduck.webuser, coduck.cliuser, coduck.runseconds, coduck.runmemory and
    coduck.rundisk, and git's user.name: the git configuration of the state repository, with git's own layers, its own
    configuration, then the user's global one and the system's. The configuration of a clone, or of the folder a command
    runs in, is never read. Before the state repository exists git reads through its path, a git directory that names
    nothing yet, the global and system layers alone, so a read makes nothing. Rule 425: within one operation, a command
    or one request of the server, git reads the configuration once, so that a change of any layer reaches the next
    command and the next request."""
    return git.settings(keys, git_dir=state_repository())


def screen_names() -> Names:
    """The two screen names as the settings give them, so that every command and the server read the same names.
    Refused when they are equal in any case, so that no command writes as the web user and wait never takes the web
    user's words for the command user's own."""
    found = settings([WEBUSER, CLIUSER, "user.name"])
    web_setting = WEBUSER if WEBUSER in found else "user.name"
    web = found.get(web_setting)
    names = Names(None if web is None else screen_name(web_setting, web), screen_name(CLIUSER, found.get(CLIUSER, DEFAULT_CLIUSER)))
    if names.web is not None and names.web.casefold() == names.cli.casefold():
        raise Refused(f"{CLIUSER} is {names.cli}, the same name as {WEBUSER}, {names.web}: a command writes as {CLIUSER} and the server as {WEBUSER}, so the two must differ")
    return names


def webuser() -> str:
    """The name the server writes as and the page shows for the reviewer, as the settings give it."""
    name = screen_names().web
    if name is None:
        raise Refused(f"git has neither {WEBUSER} nor user.name set for {state_repository()}")
    return name


def reviewer() -> Writer:
    """The server, writing as the web user, on the reviewer's side."""
    return Writer(webuser(), REVIEWER)


def for_reviewer(names: Names, caller: str) -> Writer:
    """A command that posts a message for the reviewer, rule 59: it writes as the web user on the reviewer's side,
    through caller, the name it runs under. Refused, as the server is, where the settings name no web user."""
    if names.web is None:
        raise Refused(f"-w posts the message as the reviewer, under the name that {WEBUSER} or else user.name gives, and git sets neither for the state repository")
    return Writer(names.web, REVIEWER, caller)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def iso(when: int) -> str:
    return datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")


def seconds(when: str) -> int:
    return int(datetime.fromisoformat(when).timestamp())


def state_dir(name: str = "coduck") -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / name


def signal() -> None:
    """Rule 422: writes the signal of a change anew, the file changed beside the state repository, as one line of
    sixteen hex digits drawn at random, once a ref of the state repository or a file of the reviewer's moved. It is
    written in place with no fsync, since a reader that finds it half written reads a change, which costs one read
    too many; where it cannot be written it stays as it was, since the write it follows is made already and the
    fallbacks of its readers find that write, rule 423."""
    with suppress(OSError):
        (state_dir() / SIGNAL).write_text(f"{secrets.token_hex(8)}\n", encoding="ascii")


def signalled() -> str | None:
    """Rule 423: what the signal of a change holds, one read of a small file and no git, None where there is none or
    it cannot be read, so that a reader only compares it with what it read before and never fails for it."""
    try:
        return (state_dir() / SIGNAL).read_text(encoding="ascii", errors="replace").strip()
    except OSError:
        return None


@cache
def package_version() -> str | None:
    """The version of the installed package, or None when CoDuck runs from its source without one."""
    try:
        return metadata.version("coduck")
    except metadata.PackageNotFoundError:
        return None


def pause() -> None:
    time.sleep(random.uniform(0, 0.02))


def trailers(message: str) -> dict[str, str]:
    """The Head, Merge-Base, Action, Role, Through and Coduck lines that review.commit_change and state.message write
    in the last paragraph of a commit's message, read back in the form they write them, so that no trailer setting of
    the repo changes what is read."""
    last = message.rstrip("\n").rpartition("\n\n")[2]
    found = {}
    for line in last.split("\n"):
        name, separator, value = line.partition(": ")
        if separator and name in TRAILERS and TRAILERS[name].fullmatch(value):
            found[name] = value
    return found


def action_id() -> str:
    """Rule 380: a new action id, 32 lowercase hex digits drawn at random, made once for a write and kept by every
    commit made again for it."""
    return secrets.token_hex(16)


def commit_message(subject: str, over: Mapping[str, object], named: Sequence[tuple[str, str | None]]) -> str:
    """Rule 351: the message of a commit CoDuck writes: the subject; one paragraph of one line of JSON, what the
    action was made over, for a reader of the history, which nothing reads back; and the trailers named that have a
    value, in their order."""
    trailers = "".join(f"{name}: {value}\n" for name, value in named if value)
    return f"{subject}\n\n{json.dumps({'over': dict(over)}, ensure_ascii=False)}\n" + (f"\n{trailers}" if trailers else "")
