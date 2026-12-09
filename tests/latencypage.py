"""What the page tests of the poll and of the draw of a write share, rules 487 to 490: the tab hidden and shown again
as a browser hides it, the page's own clock paused and moved on while the requests it sends run, what the page asks
of the server counted by path with what still waits for its answer, a watch kept from answering, the next answer of
a read, and what the page draws and toasts as it draws it."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from playwright.sync_api import Page, Request, Route

import pagefixtures as pf

WATCH = "/api/state/watch"
LISTING = "/api/version"

# Put in before the page loads: document.hidden and visibilityState read the tab's state from window.hiddenForTest,
# which hide sets, as a browser's own read the tab's.
VISIBILITY = """
window.hiddenForTest = false;
Object.defineProperty(document, "hidden", { configurable: true, get: () => window.hiddenForTest });
Object.defineProperty(document, "visibilityState", { configurable: true, get: () => (window.hiddenForTest ? "hidden" : "visible") });
"""
HIDE = "(hidden) => { window.hiddenForTest = hidden; document.dispatchEvent(new Event('visibilitychange')); }"


def hide(page: Page, hidden: bool = True) -> None:
    """Hides the tab, or shows it again, as a browser does when another tab is chosen; the page needs VISIBILITY."""
    page.evaluate(HIDE, hidden)


def is_get(path: str) -> Callable[[str, str], bool]:
    """A matcher of pagefixtures' hold, fail and late for a read of exactly the path."""
    return lambda method, url: method == "GET" and urlsplit(url).path == path


@dataclass
class Asked:
    """Every read of the routes the page sent since asked began, by path in the order sent, the paths of those
    answered in the order answered, and those that wait for their answer still."""

    sent: list[str] = field(default_factory=list)
    answered: list[str] = field(default_factory=list)
    waiting: list[Request] = field(default_factory=list)

    def count(self, path: str) -> int:
        return self.sent.count(path)

    def answers(self, path: str) -> int:
        return self.answered.count(path)


def asked(page: Page) -> Asked:
    """From now on, notes every GET of a route of the server the page sends and when each ends, answered or failed."""
    found = Asked()

    def sent(request: Request) -> None:
        path = urlsplit(request.url).path
        if request.method == "GET" and path.startswith("/api/"):
            found.sent.append(path)
            found.waiting.append(request)

    def ended(request: Request, answered: bool) -> None:
        if request in found.waiting:
            found.waiting.remove(request)
            if answered:
                found.answered.append(urlsplit(request.url).path)

    page.on("request", sent)
    page.on("requestfinished", lambda request: ended(request, True))
    page.on("requestfailed", lambda request: ended(request, False))
    return found


def settle(page: Page, found: Asked, holding: int = 0, timeout: float = 15) -> None:
    """Waits until at most holding of the page's reads wait for their answer, and a moment more, in which the page
    takes in the answers it got: the events of a request reach the test a little after the page sent it."""
    page.wait_for_timeout(40)
    pf.until(lambda: page.evaluate("true") and len(found.waiting) <= holding, timeout=timeout, what="every read of the page answered")
    page.wait_for_timeout(40)


def pause(page: Page, found: Asked) -> None:
    """Stops the page's clock, installed before the page loaded, a second after the time it stands at, and waits until
    the page has its answers: from here on its timers run only as step moves its clock."""
    page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 1)
    settle(page, found)


def step(page: Page, found: Asked, ms: int = 500, holding: int = 0) -> None:
    """Moves the page's paused clock on by ms and waits until what the page asked meanwhile has its answer, but for
    holding reads a test holds."""
    page.clock.run_for(ms)
    settle(page, found, holding)


def steps(page: Page, found: Asked, count: int, ms: int = 500, holding: int = 0) -> None:
    for _ in range(count):
        step(page, found, ms, holding)


def next_answer(page: Page, path: str, timeout: float = 15) -> None:
    """Waits until the page's next read of the path, sent from now on, has its answer."""
    with page.expect_response(lambda answer: answer.request.method == "GET" and urlsplit(answer.url).path == path, timeout=timeout * 1000):
        pass


def rested(page: Page, found: Asked, path: str, seconds: float = 3.5, timeout: float = 30) -> None:
    """Waits until the page has asked nothing of the path and has nothing waiting for the seconds given, longer than
    any pace of its polls, so that it has read and drawn the last change there is."""
    deadline = time.monotonic() + timeout
    while True:
        count = found.count(path)
        page.wait_for_timeout(seconds * 1000)
        if found.count(path) == count and not found.waiting:
            return
        assert time.monotonic() < deadline, f"the page went on reading {path} for {timeout} seconds"


def seconds_until(page: Page, check: Callable[[], bool], since: float, timeout: float = 15, what: str = "the check") -> float:
    """The seconds from since, a time of time.monotonic, until check holds while the page runs."""
    pf.until(lambda: page.evaluate("true") and check(), timeout=timeout, what=what)
    return time.monotonic() - since


@dataclass
class Away:
    """While on is true, every read of the watch fails as one sent to a server that is not there; failed counts
    them."""

    on: bool = True
    failed: int = 0


def away(page: Page) -> Away:
    """Keeps the watch from answering, as a server that went away does, while the answer's on is true."""
    told = Away()

    def handle(route: Route) -> None:
        if told.on and route.request.method == "GET" and urlsplit(route.request.url).path == WATCH:
            told.failed += 1
            route.abort("connectionrefused")
        else:
            route.fallback()

    page.route("**/*", handle)
    return told


# Notes, from now on, whether an element that matches the selector stood in the page, however briefly.
SEEN = """(selector) => {
  window.cdSeen = false;
  const look = () => {
    if (document.querySelector(selector)) window.cdSeen = true;
  };
  look();
  new MutationObserver(look).observe(document.documentElement, { subtree: true, childList: true, attributes: true });
}"""


def watch_for(page: Page, selector: str) -> None:
    page.evaluate(SEEN, selector)


def was_seen(page: Page) -> bool:
    return page.evaluate("() => window.cdSeen")


# Notes, from now on, every change of what the view under the app bar shows: its kind, the hook or the class of the
# element changed, and the attribute. A toast, which goes by its own timer, is no draw of the view.
DRAWS = """() => {
  window.cdDraws = [];
  const named = (node) => {
    const el = node.nodeType === 1 ? node : node.parentElement;
    return el ? el.dataset.cd || el.id || el.className || el.tagName : "";
  };
  const toast = (node) => {
    const el = node.nodeType === 1 ? node : node.parentElement;
    return !!(el && el.closest("#toast, #ck-toast"));
  };
  new MutationObserver((records) => {
    for (const r of records) if (!toast(r.target)) window.cdDraws.push(`${r.type} ${named(r.target)}${r.attributeName ? ` ${r.attributeName}` : ""}`);
  }).observe(document.getElementById("app"), { subtree: true, childList: true, attributes: true, characterData: true });
}"""


def count_draws(page: Page) -> None:
    page.evaluate(DRAWS)


def draws(page: Page) -> list[str]:
    """Each change noted since count_draws."""
    return page.evaluate("() => window.cdDraws")


# Notes the words of each toast as it is given, with whether an element that matches the selector and holds the words
# given stood in the page then: the review's toast is #toast, which takes its words, and that of the other pages
# #ck-toast, which takes an element of them.
TOLD = """([selector, words]) => {
  window.cdTold = [];
  const drawn = () => [...document.querySelectorAll(selector)].some((el) => el.textContent.includes(words));
  for (const id of ["toast", "ck-toast"]) {
    const t = document.getElementById(id);
    if (t) new MutationObserver(() => t.textContent && window.cdTold.push([t.textContent, drawn()])).observe(t, { subtree: true, childList: true, characterData: true });
  }
}"""


def watch_toasts(page: Page, selector: str, words: str) -> None:
    page.evaluate(TOLD, [selector, words])


def told(page: Page) -> list[tuple[str, bool]]:
    """Each toast noted since watch_toasts, with whether what it watched for stood in the page then."""
    return [(words, drawn) for words, drawn in page.evaluate("() => window.cdTold")]
