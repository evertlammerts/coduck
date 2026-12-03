"""The state repository's remote, rules 112 and 113: its URL, the key remote.origin.url of the state repository's own
configuration, which the command and the server set, once a test push went through, and take away; and the server's
pushes there, as git push origin with the refs named, so that the user's git configuration decides how the remote is
reached, credentials included. CoDuck owns no credentials and checks nothing of a URL but its form and the origins of
products. Only the server pushes, besides the test of a setting, never forcing,
and nothing is ever fetched. A failed push is said, and no push is tried again for its own sake. SOON, TIMEOUT and
TEST are read from this module each time they are used, so that whoever starts a server may set them on it first."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from coduck import common, git, issues, state

LOG = logging.getLogger("coduck")
KEY = "remote.origin.url"
REMOTE = "origin"
# The refs that are the record of the state repository; every other ref of it, a branch or a tag made by hand among
# them, stays on this machine.
PUSHED = (state.MAIN, issues.COMMENTS)
# Seconds after a change, by anyone, within which a push starts.
SOON = 5
# Seconds after which a push still going is stopped and counts as failed.
TIMEOUT = 300
# Seconds the test push of a new setting may take.
TEST = 15
SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
# The flags of git push for a ref it sent.
SENT = ("*", " ")
STOPPED = "the remote was not set: the server stopped before its test ended"


def local_path(url: str) -> Path | None:
    """The path of this machine that git reads the URL as, or None for an address of another host: a path, absolute
    or from the folder git runs in, or a file address; a URL with no scheme is a host's when it has a colon before any
    slash, the short form of an ssh address."""
    if url.lower().startswith("file://"):
        parts = urlsplit(url)
        return Path(unquote(parts.path)) if parts.netloc in ("", "localhost") and parts.path else None
    if SCHEME.match(url):
        return None
    colon = url.find(":")
    return Path(url) if colon < 0 or "/" in url[:colon] else None


def repository_of(path: Path) -> Path:
    """A local path as the one repository it names, resolved, without a closing /.git or .git, so that two spellings
    of one repository compare equal."""
    found = path.resolve()
    if found.name == ".git":
        found = found.parent
    return found.with_name(found.name.removesuffix(".git")) if found.name.endswith(".git") else found


def checked(url: str) -> str:
    """Rule 112: the URL, refused when it is not one line without white space or control characters."""
    return issues.origin_value(url)


def one_repository(url: str, origin: str) -> bool:
    """Whether the URL and a product's origin name one repository: two local paths when they name one, resolved;
    two addresses of a host when their hosts and their paths agree, as Products compares origins (issues.origin_key),
    without regard to case, as the hosts take them."""
    mine, theirs = local_path(url), local_path(origin)
    if mine is not None or theirs is not None:
        return mine is not None and theirs is not None and repository_of(mine) == repository_of(theirs)
    one, other = issues.origin_key(url), issues.origin_key(origin)
    return one is not None and other is not None and one.casefold() == other.casefold()


def no_product_has(url: str, cat: issues.Catalog) -> None:
    """Rule 112: refuses a URL that names the origin of a product: nothing of CoDuck's state goes to a product's
    repository."""
    for thing in issues.by_name(cat.things["product"]):
        origin = thing.value("origin")
        if origin is not None and one_repository(url, origin):
            raise common.Refused(f"{url} is the origin of product {thing.name}, and nothing of CoDuck's state goes to a product's repository")


def url() -> str | None:
    """Rule 112: the remote's URL as the state repository's own configuration holds it, or None, also while there is
    no state repository; refused as a read is for one that CoDuck cannot read."""
    if state.version() is None:
        return None
    return git.own_config(state.path(), KEY)


def configured() -> str | None:
    """The URL the state repository's configuration holds, with no check of its format, or None."""
    where = state.repository()
    return None if where is None else git.own_config(where, KEY)


def written() -> tuple[int, int, int] | None:
    """What tells one writing of the state repository's configuration file from another, so that a remote set again
    to the URL it had is seen as set again."""
    try:
        found = os.stat(state.path() / "config")
    except OSError:
        return None
    return found.st_ino, found.st_mtime_ns, found.st_size


@dataclass(frozen=True)
class Outcome:
    """How a push ended: when, in ISO form; whether every ref reached the remote; how many it sent that the remote
    lacked; each ref the remote refused, with git's words for why; and git's words for a push that failed as a
    whole, None otherwise."""

    at: str
    ok: bool
    sent: int
    refused: list[tuple[str, str]]
    error: str | None

    def as_dict(self) -> dict:
        return {"at": self.at, "ok": self.ok, "sent": self.sent, "refused": [list(item) for item in self.refused], "error": self.error}

    def words(self) -> str:
        return self.error or "; ".join(f"{ref}: {why}" for ref, why in self.refused)


def failure(words: str) -> Outcome:
    return Outcome(common.now(), False, 0, [], words)


def pushed(where: Path, repository: str, updates: dict[str, str], timeout: float, stop: threading.Event | None, what: str) -> tuple[Outcome, dict[str, str]] | None:
    """One push of the updates to the repository, a remote's name or a URL, never forcing: its outcome and the refs
    the remote holds now as pushed; None for a push stopped on purpose."""
    try:
        found = git.push(where, repository, updates, timeout=timeout, stop=stop)
    except git.Stopped as stopped:
        if stopped.seconds is None:
            return None
        return failure(f"{what} did not end within {stopped.seconds:g} seconds, so it was stopped"), {}
    except (git.GitError, OSError) as error:
        return failure(str(error)), {}
    refused = [(ref, summary) for ref, (flag, summary) in found.items() if flag == "!"]
    sent = sum(1 for flag, _ in found.values() if flag in SENT)
    taken = {ref: updates[ref] for ref, (flag, _) in found.items() if flag != "!" and ref in updates}
    return Outcome(common.now(), not refused, sent, refused, None), taken


def tested(value: str, stop: threading.Event | None = None) -> tuple[Outcome, dict[str, str]]:
    """Rule 112: the test of a URL before it is set: a push of every ref of PUSHED to it within TEST seconds, or, while
    the state repository holds none, git ls-remote; refused with git's words when it fails, and when stop is set
    before it ended, as the server does when it ends. Answers the test's outcome and the refs the remote holds now as
    pushed."""
    checked(value)
    no_product_has(value, issues.catalog(state.read(), stamps=False))
    where = state.repository()
    refs = {} if where is None else git.refs(where, *PUSHED)
    if where is None or not refs:
        try:
            git.ls_remote(value, TEST, stop)
        except git.Stopped as stopped:
            if stopped.seconds is None:
                raise common.Refused(STOPPED) from None
            raise common.Refused(f"the remote was not set: git ls-remote did not end within {TEST:g} seconds, so it was stopped") from None
        except git.GitError as error:
            raise common.Refused(f"the remote was not set: {error}") from None
        return Outcome(common.now(), True, 0, [], None), {}
    found = pushed(where, value, refs, TEST, stop, "the test push")
    if found is None:
        raise common.Refused(STOPPED)
    if not found[0].ok:
        raise common.Refused(f"the remote was not set: {found[0].words()}")
    return found


def write(value: str | None) -> None:
    """Writes the URL into the key, making the state repository when there is none, or takes the key away with None,
    which makes nothing; no other key changes."""
    if value is None:
        if state.version() is not None:
            git.unset_config(state.path(), KEY)
        return
    git.set_config(state.make(), KEY, value)


def set_url(value: str | None) -> str | None:
    """Rule 112: sets the remote to the URL once its test went through, or takes it away with None. Answers the
    value."""
    if value is not None:
        tested(value)
    write(value)
    return value


class Pusher:
    """Rule 112: the server's pushes of the state repository to its remote, from a thread of their own. It looks every
    SOON seconds, and at once when poked after a write of the server, and pushes when the refs of PUSHED changed since
    its last push, or once for a new setting, for Try again and when the server starts: in one push, never two at
    once, every ref the remote has not taken. A failed push is said and not tried again for its own sake: the next
    change brings what it did not. The configuration is read, and acted on, under the lock, so that no push starts
    for a remote taken away meanwhile; the view and the digest read it each time too. A push still going after
    TIMEOUT seconds, when the server ends, or when the server sets the remote anew is stopped with its process group.
    What it knows is kept in memory alone."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.ending = False
        # Set when the server ends, which stops a test of a new setting in flight, and how many tests go.
        self.closing = threading.Event()
        self.testing = 0
        # The round of the push in flight, None while there is none.
        self.pushing: int | None = None
        self.url: str | None = None
        self.seen: tuple[int, int, int] | None = None
        # Moves with every new setting, so that the outcome of a push for the setting before is dropped.
        self.round = 0
        self.fresh = True
        self.taken: dict[str, str] = {}
        self.tried: dict[str, str] | None = None
        self.last: Outcome | None = None

    def begin(self) -> None:
        """Starts the thread that pushes, once."""
        with self.lock:
            if self.thread is not None or self.ending:
                return
            self.thread = threading.Thread(target=self.work, name="pusher", daemon=True)
            self.thread.start()

    def end(self) -> None:
        """Stops a push in flight and a test of a new setting by their process groups, and the thread, waiting for them
        within a bound."""
        with self.lock:
            self.ending = True
            thread = self.thread
        self.stop.set()
        self.closing.set()
        self.wake.set()
        deadline = time.monotonic() + 3 * git.GRACE + SOON
        if thread is not None:
            thread.join(3 * git.GRACE + SOON)
        while time.monotonic() < deadline:
            with self.lock:
                if not self.testing:
                    return
            time.sleep(git.STEP)

    def poke(self) -> None:
        """After a write of the server: look now."""
        self.wake.set()

    def set(self, value: str) -> dict:
        """Rule 112: sets the remote to the URL once its test went through, and answers the view, whose last push is the
        test."""
        with self.lock:
            if self.ending:
                raise common.Refused(STOPPED)
            self.testing += 1
        try:
            outcome, taken = tested(value, self.closing)
        finally:
            with self.lock:
                self.testing -= 1
        with self.lock:
            write(value)
            self.start_over(value)
            self.last, self.taken, self.fresh = outcome, taken, False
            self.tried = dict(taken)
            return self.told()

    def remove(self) -> dict:
        """Rule 112: takes the remote away, and answers the view."""
        with self.lock:
            write(None)
            self.start_over(None)
            return self.told()

    def again(self) -> dict:
        """Try again: a push now, whatever came before; answers the view at once."""
        with self.lock:
            self.follow()
            if self.url is None:
                raise common.Refused("the state repository has no remote to push to")
            self.fresh = True
            self.wake.set()
            return self.told()

    def follow(self) -> None:
        """Under the lock: takes the URL from the configuration, where the command may have set it since, and starts
        over for a new setting, also of the URL it had."""
        found, now = configured(), written()
        if found != self.url or (now != self.seen and found is not None):
            self.start_over(found)
        self.seen = now

    def start_over(self, url: str | None) -> None:
        """Under the lock: forgets what it knew of the setting before, stops a push for it in flight, and has the next
        look push at once."""
        self.url = url
        self.seen = written()
        self.round += 1
        self.fresh = True
        self.taken = {}
        self.tried = None
        self.last = None
        if self.pushing is not None:
            self.stop.set()
        self.wake.set()

    def told(self) -> dict:
        """Under the lock: the view, whose pending holds while a push goes, one is due, or the refs changed since the
        last push."""
        pending = self.url is not None and (self.pushing == self.round or self.fresh or self.tried is None or git.refs(state.path(), *PUSHED) != self.tried)
        return {"url": self.url, "last": None if self.last is None else self.last.as_dict(), "pending": pending}

    def view(self) -> dict:
        """Rule 112: the URL the configuration holds now, the outcome of the last push for it, None before the first,
        and whether a push goes or is about to start."""
        with self.lock:
            self.follow()
            return self.told()

    def digest(self) -> str | None:
        """Sixteen hex digits that move with the URL the configuration holds and the outcome of the last push, None
        while there is no remote."""
        with self.lock:
            self.follow()
            if self.url is None:
                return None
            told = json.dumps([self.url, None if self.last is None else self.last.as_dict()])
        return hashlib.sha256(told.encode(errors="surrogateescape")).hexdigest()[:16]

    def work(self) -> None:
        while True:
            self.wake.clear()
            if self.ending:
                return
            try:
                self.look()
            except Exception:
                LOG.exception("the pusher could not look at the state repository")
                # Waits SOON whatever woke it meanwhile, so that a look that keeps failing never loops.
                self.wake.clear()
            self.wake.wait(SOON)

    def look(self) -> None:
        """One look: under the lock, reads the setting and the refs, and starts a push when the refs changed since the
        last push, or one is due for a new setting, Try again or the start; the push itself runs outside the lock."""
        with self.lock:
            self.follow()
            if self.url is None or self.ending:
                return
            current = git.refs(state.path(), *PUSHED)
            if not (self.fresh or current != self.tried):
                return
            updates = {ref: sha for ref, sha in current.items() if self.taken.get(ref) != sha} or current
            at = self.round
            self.fresh = False
            self.tried = current
            self.pushing = at
            self.stop.clear()
        try:
            state.version()
            found = pushed(state.path(), REMOTE, updates, TIMEOUT, self.stop, "the push") if updates else (Outcome(common.now(), True, 0, [], None), {})
        except (common.Refused, git.GitError) as refusal:
            found = failure(str(refusal)), {}
        finally:
            with self.lock:
                self.pushing = None
        if found is None:
            return
        with self.lock:
            if at == self.round:
                self.last = found[0]
                self.taken |= found[1]


PUSHER = Pusher()
