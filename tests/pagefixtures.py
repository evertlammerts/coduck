"""The browser and the state repositories of the tests of the page for products, projects and issues: a Chromium of
each test's own and a page that fails the test on any error it raises, the example state, the state of 500 issues,
helpers that find the page's data-cd hooks, and those that check rows, pick their actions, drag, and read what the
page sends; and from 1.2.0 the sections, pagers, facets and stars of the two lists, with a state of many issues to
page through."""

from __future__ import annotations

import html
import json
import time
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urldefrag, urlsplit

import pytest
from playwright.sync_api import (
    APIResponse,
    Browser,
    Locator,
    Page,
    Route,
    ViewportSize,
    expect,
    sync_playwright,
)

import statefixtures as sf
from statecases import F

expect.set_options(timeout=10_000)

AGENT = "oracle-agent"
REVIEWER = "Eva"
SESSION = "page-session"
HOUR = 3600
# The first commit of every state these fixtures make; each later commit is an hour after the one before.
START = sf.T0
VIEWPORT: ViewportSize = {"width": 1400, "height": 900}

type Files = Mapping[str, str | None]


@dataclass(frozen=True)
class Commit:
    """One commit of a seeded history: the files it writes, None taking one away, by whom, and its subject."""

    files: Files
    by: str = sf.HAND
    message: str = "Change the files by hand\n"


def seed_history(isolated, commits: Sequence[Commit], start: int = START) -> list[str]:
    """Makes the state repository as another program would, one commit per entry, an hour apart from start, each by
    plumbing; answers the commits, oldest first."""
    first, *rest = commits
    made = [sf.seed(isolated, {path: text for path, text in first.files.items() if text is not None}, author=first.by, when=start, message=first.message)]
    path = sf.state_path(isolated)
    for n, commit in enumerate(rest, start=1):
        made.append(sf.hand_commit(path, commit.files, message=commit.message, author=commit.by, when=start + n * HOUR))
    return made


def at(n: int, start: int = START) -> str:
    """The time of the nth commit of a seeded history, as the server answers it."""
    return sf.iso(start + n * HOUR)


@dataclass
class State:
    """A seeded state repository: where it is and the commits of its history, oldest first."""

    path: Path
    commits: list[str]

    @property
    def version(self) -> str:
        return self.commits[-1]

    def commit(self, files: Files, by: str = sf.HAND, when: int | None = None, message: str = "Change the files by hand\n") -> str:
        """Adds a commit by hand on main, as another program or a person would, an hour after the last by default."""
        made = sf.hand_commit(self.path, files, message=message, author=by, when=START + len(self.commits) * HOUR if when is None else when)
        self.commits.append(made)
        return made


# ==== the example state

PRODUCTS = {
    "1-coduck": sf.product("CoDuck", origin="https://example.test/coduck", labels=["core", "page", "docs"], text="Code reviews kept in git, and the page that shows them."),
    "2-coduck": sf.product("CoDuck's server", origin="https://example.test/coduck-server", labels=["server"], text="The server behind the page."),
    "3-duckling": "# Duckling\n\nA small example product whose code has no repository yet.\n",
}
NO_STATE_PROJECT = f"{F}\nproduct: 1-coduck\nissues:\n  - 19-move-the-cog\n{F}\n# A project without a state\n\nIts header names no state.\n"
NO_STATE_ISSUE = f"{F}\nproduct: 1-coduck\nlabels:\n  - core\n{F}\n# An issue without a state\n\nIts header names no state.\n"
LINKS_TEXT = (
    "Links of every kind:\n\n"
    "- [the feed](../projects/1-the-feed.md)\n"
    "- [the folding](12-fold-the-feed-sections.md)\n"
    "- [the server](../products/2-coduck.md)\n"
    "- [a plan](../notes/plan.md)\n"
    "- [the web](https://example.test/page)\n"
)
PROJECTS = {
    "1-the-feed": sf.project(
        "The feed",
        labels=["page"],
        issues=["9-pin-from-the-keyboard", "12-fold-the-feed-sections", "22-draw-the-board", "26-keys-for-the-board", "33-the-feed-button"],
        text="Pins, reviews and the inbox in one panel.\n\nIt follows [the search](3-the-search.md).",
    ),
    "2-pins-on-the-box": sf.project("Pins on the box", issues=["2-a-pin-of-a-closed-project", "10-a-tile-for-a-pin-of-no-project", "14-keep-the-pins-in-a-file", "16-a-lock-for-the-pins-file", "36-drag-the-pins"], text="Pins kept by the server."),
    "3-the-search": sf.project("The search", product="2-coduck", issues=["15-search-titles-and-names"], reviews=["5-a-review-in-another-copy", "6-the-search-route"], text="Find things by the words of their title."),
    "4-old-work": sf.project("Old work", state="closed", issues=["29-the-first-page", "30-the-review-list", "31-the-command", "38-the-old-badge"], text="What the first versions did."),
    "5-an-empty-plan": sf.project("An empty plan", product="3-duckling", text="Nothing planned yet."),
    "6-no-state": NO_STATE_PROJECT,
}


@dataclass(frozen=True)
class Example:
    """One issue of the example state: its name, the file and who wrote it first."""

    name: str
    file: str
    by: str = AGENT


def ex(name: str, title: str, by: str = AGENT, **fields) -> Example:
    return Example(name, sf.issue(title, **fields), by)


ISSUES = [
    # In the inbox, the oldest first.
    ex("1-the-feed-forgets-its-scroll", "The feed forgets where it was scrolled", labels=["page"], text="Open the feed, scroll, close it: it opens at the top."),
    ex("2-a-pin-of-a-closed-project", "A pin of a closed project stays bold", REVIEWER, labels=["page", "p1"]),
    ex("3-search-misses-capitals", "Search misses words in capitals", product="2-coduck", labels=["server"]),
    ex("4-the-cog-counts-twice", "The cog counts a problem twice", SESSION),
    ex("5-duckling-needs-a-readme", "Duckling needs a readme", REVIEWER, product="3-duckling", labels=["docs"]),
    ex("6-an-issue-of-a-product-that-is-gone", "An issue of a product that is gone", product="9-gone"),
    ex("7-the-toast-hides-the-undo", "The toast hides the undo button", SESSION, labels=["page", "urgent"]),
    ex("8-names-in-addresses-ignore-case", "Names in addresses ignore case", product="2-coduck", labels=["server"]),
    # Proposed.
    ex("9-pin-from-the-keyboard", "Pin from the keyboard", state="proposed", labels=["page"]),
    ex("10-a-tile-for-a-pin-of-no-project", "A tile for a pin of no project", state="proposed"),
    ex("11-split-the-search-route", "Split the search route by kind", state="proposed", product="2-coduck", labels=["server"]),
    # Todo.
    ex("12-fold-the-feed-sections", "Fold the sections of the feed", REVIEWER, state="todo", labels=["page"], children=["13-count-the-folded-rows", "99-never-written"]),
    ex("13-count-the-folded-rows", "Count the folded rows", state="todo", labels=["page"], reviews=["12-render-the-profile"]),
    ex("14-keep-the-pins-in-a-file", "Keep the pins in a file of the state folder", state="todo", labels=["core"], blocked_by=["16-a-lock-for-the-pins-file"], text="One file, written under a lock."),
    ex("15-search-titles-and-names", "Search titles and names", state="todo", product="2-coduck", labels=["server"], children=["11-split-the-search-route", "34-a-search-index"]),
    ex("16-a-lock-for-the-pins-file", "A lock for the pins file", state="in progress", labels=["core"]),
    ex("17-write-the-readme-of-duckling", "Write the readme of Duckling", state="todo", product="3-duckling", labels=["docs"]),
    ex("18-a-label-nobody-offers", "A label that nobody offers", state="todo", labels=["p1"]),
    ex("19-move-the-cog", "Move the cog to the right", state="todo", pull_requests=["example/coduck#19"]),
    # In progress, and a loop of blocked-by.
    ex("20-loop-a", "Loop A waits for loop B", state="in progress", blocked_by=["21-loop-b"]),
    ex("21-loop-b", "Loop B waits for loop A", state="in progress", blocked_by=["20-loop-a"]),
    ex("22-draw-the-board", "Draw the board", state="in progress", labels=["page"]),
    ex("23-the-server-answers-the-feed", "The server answers the feed", state="in progress", product="2-coduck", labels=["server", "urgent"]),
    ex("24-show-the-names-of-reviews", "Show the names of reviews", state="in progress", reviews=["7-a-review-of-the-page"]),
    # Paused, and a loop of children.
    ex("25-a-dark-theme", "A dark theme", state="paused", labels=["page"]),
    ex("26-keys-for-the-board", "Keys for the board", state="paused"),
    ex("27-children-loop-a", "Children loop A", state="paused", children=["28-children-loop-b"]),
    ex("28-children-loop-b", "Children loop B", state="todo", children=["27-children-loop-a"]),
    # Complete.
    ex("29-the-first-page", "The first page", state="complete"),
    ex("30-the-review-list", "The review list", state="complete", labels=["page"]),
    ex("31-the-command", "The command", state="complete", product="2-coduck"),
    ex("32-a-readme-for-coduck", "A readme for CoDuck", state="complete", labels=["docs"]),
    ex("33-the-feed-button", "The feed button", state="complete", labels=["page"]),
    ex("34-a-search-index", "A search index", state="complete", product="2-coduck"),
    # Cancelled.
    ex("35-keep-a-database", "Keep a database", state="cancelled", product="2-coduck"),
    ex("36-drag-the-pins", "Drag the pins", state="cancelled", labels=["page"]),
    ex("37-a-second-cog", "A second cog", state="cancelled"),
    ex("38-the-old-badge", "The old badge", state="cancelled", labels=["page"]),
    # Links, and an issue CoDuck cannot read.
    ex("39-links-in-the-text", "Links in the text", state="todo", text=LINKS_TEXT),
    Example("i1-no-state", NO_STATE_ISSUE),
]
ISSUE_NAMES = [issue.name for issue in ISSUES]
INBOX = ISSUE_NAMES[:8]
# The inbox, the newest reported first.
INBOX_NEWEST = list(reversed(INBOX))
# Changes by hand after every file was written: (issue, the file it becomes, by whom).
LATER = [
    ("39-links-in-the-text", sf.issue("Links in the text", state="todo", text=LINKS_TEXT + "\nChanged later.\n"), REVIEWER),
    ("17-write-the-readme-of-duckling", sf.issue("Write the readme of Duckling", state="todo", product="3-duckling", labels=["docs"], text="Say what it is."), SESSION),
    ("22-draw-the-board", sf.issue("Draw the board", state="in progress", labels=["page"], text="Rows, folds and columns."), REVIEWER),
]
# The commit of each issue is the one after the products and projects, in the order of ISSUES.
FIRST_ISSUE = 1


def example_commits() -> list[Commit]:
    commits = [Commit({"format": "1\n"} | {f"products/{name}.md": text for name, text in PRODUCTS.items()} | {f"projects/{name}.md": text for name, text in PROJECTS.items()}, message="Bring in the products and projects\n")]
    commits += [Commit({f"issues/{issue.name}.md": issue.file}, by=issue.by, message=f"Write issue {issue.name}\n") for issue in ISSUES]
    commits += [Commit({f"issues/{name}.md": file}, by=by, message=f"Change issue {name}\n") for name, file, by in LATER]
    return commits


def created_at(name: str) -> str:
    """When the example state's issue was written, as the server answers it."""
    return at(FIRST_ISSUE + ISSUE_NAMES.index(name))


@pytest.fixture
def example_state(isolated) -> State:
    """The example state, seeded: three products, one without a header; six projects, one closed, one empty, one
    that cannot be read; forty issues over every state, an hour apart, with labels offered and not offered, children,
    a loop of blocked-by and one of children, a name that leads nowhere, names of reviews, links, an issue of a product
    that is gone and one that cannot be read; then three changes by hand."""
    return State(sf.state_path(isolated), seed_history(isolated, example_commits()))


# ==== a state of 500 issues

BIG = 500
BIG_STATES = ("inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled")


def big_files(count: int = BIG) -> dict[str, str]:
    """Two products, ten projects of twenty issues each, and count issues over every state with labels, of which
    those of no project and not in the inbox fill the Issues page."""
    files = {"products/1-coduck.md": sf.product("CoDuck", labels=["core", "page", "docs"]), "products/2-coduck.md": sf.product("CoDuck's server", labels=["server"])}
    names = [f"{n}-generated-issue-number-{n}" for n in range(1, count + 1)]
    for n, name in enumerate(names, start=1):
        files[f"issues/{name}.md"] = sf.issue(
            f"Generated issue number {n} about {['folds', 'pins', 'search', 'keys', 'labels'][n % 5]}",
            product="1-coduck" if n % 3 else "2-coduck",
            state=BIG_STATES[n % 7],
            labels=[["core"], ["page"], ["page", "core"], [], ["docs"]][n % 5],
            blocked_by=[names[n - 2]] if n % 9 == 0 else None,
        )
    for k in range(1, 11):
        files[f"projects/{k}-generated-project-{k}.md"] = sf.project(f"Generated project {k}", issues=names[(k - 1) * 20 : k * 20])
    return files


@pytest.fixture
def big_state(isolated) -> State:
    """A state of 500 issues in one commit."""
    files = big_files()
    return State(sf.state_path(isolated), [sf.seed(isolated, files)])


# ==== the browser

@pytest.fixture
def chromium() -> Iterator[Browser]:
    """A Chromium of the test's own, started and stopped with it: a Playwright that outlived its test would refuse
    every later test that starts one of its own, as the older page tests do."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def tab(chromium: Browser) -> Iterator[Page]:
    """A page in a context of its own, which shares nothing with another test's; the test fails when the page raises
    an error."""
    context = chromium.new_context(viewport=VIEWPORT)
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        yield page
    finally:
        context.close()
    assert errors == []


def other_tab(chromium: Browser) -> tuple[Page, list[str]]:
    """A second page in a context of its own, as another browser, with the errors it raises; the caller closes its
    context."""
    page = chromium.new_context(viewport=VIEWPORT).new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    return page, errors


# ==== requests held or failed, for the tests of races and of failed reads

@dataclass
class Held:
    """The requests a route held, each waiting until release lets it go on; seen counts every request it matched. A
    request let go falls back to the routes set before, and then to the server."""

    routes: list[Route] = field(default_factory=list)
    seen: int = 0
    holding: bool = True

    def release(self) -> None:
        """Lets every held request go on, and every later one through at once."""
        self.holding = False
        for route in self.routes:
            route.fallback()
        self.routes.clear()


def hold(page: Page, matches: Callable[[str, str], bool], count: int = 1) -> Held:
    """Holds the first count requests whose method and address match, until release; the others go on."""
    held = Held()

    def handle(route: Route) -> None:
        if not matches(route.request.method, route.request.url):
            route.fallback()
            return
        held.seen += 1
        if held.holding and held.seen <= count:
            held.routes.append(route)
        else:
            route.fallback()

    page.route("**/*", handle)
    return held


def fail(page: Page, matches: Callable[[str, str], bool], count: int = 1, status: int = 503, error: str = "the state repository could not be read") -> list[str]:
    """Answers the first count requests whose method and address match with the status and an error in the server's
    form, and lets every later one through; answers the addresses it failed."""
    failed: list[str] = []

    def handle(route: Route) -> None:
        if matches(route.request.method, route.request.url) and len(failed) < count:
            failed.append(route.request.url)
            route.fulfill(status=status, content_type="application/json", body='{"error": "' + error + '"}')
        else:
            route.fallback()

    page.route("**/*", handle)
    return failed


@dataclass
class Failing:
    """While on is true, every request a route matched is answered with a failure; failed holds the addresses."""

    on: bool = True
    failed: list[str] = field(default_factory=list)


def failing(page: Page, matches: Callable[[str, str], bool], status: int = 503, error: str = "the state repository could not be read") -> Failing:
    """Answers every request whose method and address match with the status and an error in the server's form while
    the answer's on is true, and lets them through while it is false."""
    told = Failing()

    def handle(route: Route) -> None:
        if told.on and matches(route.request.method, route.request.url):
            told.failed.append(route.request.url)
            route.fulfill(status=status, content_type="application/json", body='{"error": "' + error + '"}')
        else:
            route.fallback()

    page.route("**/*", handle)
    return told


@dataclass
class Late:
    """The requests a route sent to the server at once, each with the answer it got then, held from the page until
    deliver; seen counts every request it matched, from before its answer came back, so a test that needs the answer
    of a moment waits for held."""

    held: list[tuple[Route, APIResponse]] = field(default_factory=list)
    seen: int = 0
    holding: bool = True

    def paths(self) -> list[str]:
        return [urlsplit(route.request.url).path for route, _ in self.held]

    def deliver(self) -> None:
        """Gives the page every answer held, as the server gave it when it was asked, and lets every later request
        through."""
        self.holding = False
        for route, response in self.held:
            route.fulfill(response=response)
        self.held.clear()


def late(page: Page, matches: Callable[[str, str], bool], count: int = 1_000) -> Late:
    """Asks the server at once for the first count requests whose method and address match, and holds each answer
    from the page until deliver: an answer of the moment it was asked, given later."""
    told = Late()

    def handle(route: Route) -> None:
        if not matches(route.request.method, route.request.url):
            route.fallback()
            return
        told.seen += 1
        if told.holding and told.seen <= count:
            told.held.append((route, route.fetch()))
        else:
            route.fallback()

    page.route("**/*", handle)
    return told


def overtaken(page: Page, state: State, path: str, address: str) -> None:
    """Opens the address with its first read of the route path held, commits by hand so that the watch makes the
    page read the path again, fails that read and every later one, and then lets the first read answer: a first read
    overtaken by a refresh that fails."""
    first = hold(page, lambda method, url: method == "GET" and urlsplit(url).path == path)
    again = fail(page, lambda method, url: first.seen >= 1 and method == "GET" and urlsplit(url).path == path, count=1_000)
    watched: list[str] = []
    page.on("response", lambda answer: watched.append(answer.url) if urlsplit(answer.url).path == "/api/state/watch" else None)
    page.goto(address)
    until(lambda: page.evaluate("true") and first.seen == 1 and len(watched) > 0, what="the first read held and the first watch answered")
    state.commit({"issues/40-written-while-the-first-read-waited.md": sf.issue("Written while the first read waited", state="todo")})
    until(lambda: page.evaluate("true") and len(again) > 0, timeout=15, what="the refresh after the commit failing")
    first.release()


# ==== finding the hooks

def cd(hook: str, **attrs: str) -> str:
    """The selector of a hook, with data attributes given by keyword, a keyword's underscores read as hyphens:
    cd("issue-row", name="1-a") is [data-cd="issue-row"][data-name="1-a"]."""
    return f'[data-cd="{hook}"]' + "".join(f'[data-{key.replace("_", "-")}="{value}"]' for key, value in attrs.items())


NAMES = "(found) => found.map((el) => el.dataset.name)"
TEXTS = "(found) => found.map((el) => el.textContent.trim().replace(/\\s+/g, ' '))"
ATTR = "(found, name) => found.map((el) => el.getAttribute(name))"


def until(check: Callable[[], object], timeout: float = 10, what: str = "the check") -> None:
    """Waits until check holds, polling; fails with what when it does not within the time."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} did not hold within {timeout} seconds")
        time.sleep(0.05)


def expect_names(scope: Locator, expected: Sequence[str], timeout: float = 10) -> None:
    """Waits until the elements of the locator carry exactly these data-name values, in this order."""
    last: list[str] = []

    def holds() -> bool:
        nonlocal last
        last = scope.evaluate_all(NAMES)
        return last == list(expected)

    deadline = time.monotonic() + timeout
    while not holds():
        if time.monotonic() > deadline:
            raise AssertionError(f"the names are {last}, not {list(expected)}")
        time.sleep(0.05)


def expect_attrs(scope: Locator, name: str, expected: Sequence[str | None], timeout: float = 10) -> None:
    """Waits until the elements of the locator carry exactly these values of the attribute, in this order."""
    last: list[str | None] = []

    def holds() -> bool:
        nonlocal last
        last = scope.evaluate_all(ATTR, name)
        return last == list(expected)

    deadline = time.monotonic() + timeout
    while not holds():
        if time.monotonic() > deadline:
            raise AssertionError(f"the values of {name} are {last}, not {list(expected)}")
        time.sleep(0.05)


def texts(scope: Locator) -> list[str]:
    """The text of each element of the locator, its white space made single spaces."""
    return scope.evaluate_all(TEXTS)


def menu(page: Page, which: str) -> Locator:
    """The open popover of that name: a state menu, a picker or a menu of a list bar."""
    return page.locator(cd("ck-menu", menu=which))


def choice(scope: Locator, value: str) -> Locator:
    return scope.locator(cd("ck-choice", value=value))


def toast(page: Page) -> Locator:
    return page.locator(cd("ck-toast"))


def dialog(page: Page, which: str) -> Locator:
    return page.locator(cd("ck-dialog", dialog=which))


def bar(page: Page, which: str) -> Locator:
    return page.locator(cd("list-bar", bar=which))


def app_bar(page: Page) -> Locator:
    return page.locator("#appbar")


def file_at(state: State, name: str) -> str:
    """The text of a file on main of the state repository, by its path."""
    return sf.file_at(state.path, name)


def subjects_since(state: State, commit: str) -> list[str]:
    """The subjects of the commits on main after the commit given, newest first."""
    return [subject for subject in sf.subjects(state.path, f"{commit}..{sf.MAIN}")]


# ==== selection, the actions on many rows, Undo, and what the page sends

KINDS = {"issues": "issue", "projects": "project", "products": "product"}
# A commit of many changes names this many in its subject and counts the rest.
NAMED = 10


def sent_changes(page: Page) -> list[list[dict]]:
    """Every write the page sends from now on, in the order it sends them, each as the changes it asks for: the
    changes of a POST /api/changes, or the one change of a single write to /api/KINDS/NAME/FIELD in the form a change
    of many things takes it, so that either way of writing one change reads the same; any other write as its method
    and path."""
    found: list[list[dict]] = []

    def seen(request) -> None:
        if request.method == "GET":
            return
        path = urlsplit(request.url).path
        parts = path.split("/")
        if path == "/api/changes":
            found.append(request.post_data_json["changes"])
        elif len(parts) == 5 and parts[1] == "api" and parts[2] in KINDS:
            thing = {"kind": KINDS[parts[2]], "name": unquote(parts[3])}
            found.append([thing | ({"set": parts[4]} if request.method == "PUT" else {"field": parts[4]}) | request.post_data_json])
        else:
            found.append([{"method": request.method, "path": path}])

    page.on("request", seen)
    return found


def said(change: Mapping) -> str:
    """The subject of the commit that the single write of one change makes, as the server writes it."""
    thing = f"{change['kind']} {change['name']}"
    if "set" in change:
        field_ = change["set"]
        return f"set {field_} of {thing}" if field_ in ("title", "text") else f"set {field_} of {thing} to {change['value']}"
    field_ = change["field"]
    if "add" in change:
        return f"add {', '.join(change['add'])} to {field_} of {thing}"
    if "remove" in change:
        return f"remove {', '.join(change['remove'])} from {field_} of {thing}"
    return f"move {change['move']} in {field_} of {thing}"


def subject(changes: Sequence[Mapping]) -> str:
    """The subject of the one commit of changes that all wrote."""
    rest = len(changes) - NAMED
    return "; ".join(said(change) for change in changes[:NAMED]) + (f"; and {rest} more" if rest > 0 else "")


def landed(page: Page, path: Path, before: str | None) -> str:
    """Waits until main of the state repository at path has moved from before, the page's events heard meanwhile;
    answers the commit main points at."""
    until(lambda: page.evaluate("true") and sf.main(path) != before, what="a commit on main")
    made = sf.main(path)
    assert made is not None
    return made


def row_check(page: Page, name: str) -> Locator:
    """The select box of the row or the card of that name."""
    return page.locator(cd("row-check", name=name))


def click_box(page: Page, name: str, shift: bool = False) -> None:
    """Clicks the select box of the row or the card of that name once it shows; with shift, as a click that holds
    Shift."""
    box = row_check(page, name)
    expect(box).to_be_visible()
    box.click(modifiers=["Shift"] if shift else None)


def expect_checked(page: Page, checked: Sequence[str], unchecked: Sequence[str] = ()) -> None:
    """Waits until the select boxes of these rows are checked and those of the others are not."""
    for name in checked:
        expect(row_check(page, name)).to_be_checked()
    for name in unchecked:
        expect(row_check(page, name)).not_to_be_checked()


def select_all(page: Page, which: str) -> Locator:
    """The box of a bar that checks every row the filters show."""
    return page.locator(cd("select-all", bar=which))


def selected(page: Page, which: str) -> Locator:
    """The words "N of M selected" of a bar while a row is checked."""
    return bar(page, which).locator(cd("bar-selected"))


def action(page: Page, which: str, name: str) -> Locator:
    """The button of an action menu of a bar, shown while a row is checked: state, labels, projects or issue."""
    return bar(page, which).locator(cd("bar-action", action=name))


def open_action(page: Page, which: str, name: str) -> Locator:
    """Opens the action menu of the bar, unless it is open already; answers its panel."""
    panel = menu(page, f"action-{name}")
    if not panel.is_visible():
        button = action(page, which, name)
        expect(button).to_be_visible()
        button.click()
    expect(panel).to_be_visible()
    return panel


def expect_committed(page: Page, files: Collection[str]) -> None:
    """Waits until the toast says what the commit wrote, the path of its one file or how many files it changed, and
    offers Undo."""
    told = toast(page)
    if len(files) == 1:
        expect(told).to_contain_text(next(iter(files)))
    else:
        expect(told).to_contain_text(f"{len(files)} files")
    expect(told.locator(cd("toast-undo"))).to_be_visible()


def drag(page: Page, source: Locator, target: Locator, at: float = 0.5) -> None:
    """Drags as a person does with a mouse: presses on the middle of source, moves in steps to the middle of target at
    the fraction at of its height from its top, and lets go there."""
    expect(source).to_be_visible()
    expect(target).to_be_visible()
    source.scroll_into_view_if_needed()
    start = source.bounding_box()
    end = target.bounding_box()
    assert start is not None and end is not None
    page.mouse.move(start["x"] + start["width"] / 2, start["y"] + start["height"] / 2)
    page.mouse.down()
    page.mouse.move(end["x"] + end["width"] / 2, end["y"] + end["height"] * at, steps=12)
    page.mouse.up()


# ==== pinned views of Issues, from 1.1.0


def pins_path(isolated) -> Path:
    """The reviewer's pins file in the test's own state folder."""
    return isolated.state / "coduck" / "pins.json"


def pins_held(isolated) -> dict | None:
    """What the pins file holds, None while there is none."""
    path = pins_path(isolated)
    return json.loads(path.read_text()) if path.exists() else None


def pin_view(server, page: str, name: str, query: str) -> None:
    """Pins a view of a page, issues or reviews, through the route, as another tab would."""
    server.post("/api/pins/views", {"name": name, "page": page, "query": query}).expect_ok()


def views_of(server) -> list[dict]:
    """The pinned views as the server answers them, in the order pinned."""
    answer = server.get("/api/pins/views").expect_ok()
    return answer.json["views"]


def view_pin(page: Page, which: str = "issues") -> Locator:
    """Pin this view, or Pinned, at the right end of the bar of Issues, or of the Reviews list for reviews."""
    return bar(page, which).locator(cd("view-pin"))


def open_feed(page: Page) -> Locator:
    """Opens the feed of the app bar and answers its panel once it has drawn what its read brought."""
    app_bar(page).locator(cd("menu")).click()
    panel = page.locator(cd("menu-panel"))
    expect(panel.locator(cd("feed-issues"))).to_be_visible()
    expect(panel).not_to_contain_text("Loading")
    return panel


def feed_view(panel: Locator, name: str) -> Locator:
    return panel.locator(cd("feed-views")).locator(cd("feed-view", name=name))


# ==== the two lists from 1.2.0: Starred and Everything else, their pagers, the facets and the stars

STARRED = "starred"
REST = "rest"
# The labels of many_issues, each carried by three issues more than the one before it.
TREES = ("ash", "birch", "cedar", "elm", "fir", "hazel", "larch", "maple", "oak", "pine", "rowan", "willow", "yew")
MANY = 40
FACET_VALUES = "(found) => found.map((el) => [el.dataset.value, Number(el.dataset.n)])"
PRESSED = "(found) => found.filter((el) => el.getAttribute('aria-pressed') === 'true').map((el) => el.dataset.value)"


def many_name(n: int) -> str:
    return f"{n}-issue-number-{n}"


def many_issues(isolated, count: int = MANY) -> State:
    """A product and count open issues of it, issue n written by hand in a commit n hours after the product's, so that
    the last is the newest; issue n carries TREES[k] for every k with n at most 3 * (k + 1), so that ash counts three
    issues, birch six and yew thirty nine, and issue 40 none."""
    state = State(sf.state_path(isolated), [sf.seed(isolated, {"products/1-coduck.md": sf.product("CoDuck", labels=list(TREES))})])
    for n in range(1, count + 1):
        labels = [tree for k, tree in enumerate(TREES) if n <= 3 * (k + 1)]
        state.commit({f"issues/{many_name(n)}.md": sf.issue(f"Issue number {n}", state="todo", labels=labels or None)}, message=f"Write issue {many_name(n)}\n")
    return state


def star(server, kind: str, name: str) -> None:
    """Stars the issue or the review of that name through the route, as another tab would; kind is issues or
    reviews."""
    server.put(f"/api/pins/stars/{kind}/{name}", {}).expect_ok()


def unstar(server, kind: str, name: str) -> None:
    server.delete(f"/api/pins/stars/{kind}/{name}").expect_ok()


def stars_of(server) -> dict[str, list[str]]:
    """The names starred, by kind, issues and reviews, as the server answers them, in the order starred."""
    return server.get("/api/pins/stars").expect_ok().json["stars"]


def section(page: Page, which: str) -> Locator:
    """Starred or Everything else, by STARRED or REST, of Issues or of the Reviews list."""
    return page.locator(cd("section", section=which))


def expect_sections(page: Page, starred: Sequence[str], rest: Sequence[str], hook: str = "issue-row", timeout: float = 10) -> None:
    """Waits until the page shown of Starred holds exactly these rows and that of Everything else these, each in its
    order; hook is issue-row on Issues and row on the Reviews list."""
    want = [list(starred), list(rest)]
    last: list[list[str]] = []
    deadline = time.monotonic() + timeout
    while True:
        last = [section(page, which).locator(cd(hook)).evaluate_all(NAMES) for which in (STARRED, REST)]
        if last == want:
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"Starred shows {last[0]} and Everything else {last[1]}, not {want[0]} and {want[1]}")
        time.sleep(0.05)


def pager(page: Page, which: str) -> Locator:
    return section(page, which).locator(cd("pager"))


def expect_pager(page: Page, which: str, shown: int, pages: int, words: str) -> None:
    """Waits until the pager of the section shows page shown of pages and says words, "F to T of N" or "none", with
    the page before off on the first page and the next page off on the last."""
    found = pager(page, which)
    expect(found).to_have_attribute("data-page", str(shown))
    expect(found).to_have_attribute("data-pages", str(pages))
    expect(found).to_have_text(words)
    for hook, off in (("page-prev", shown <= 1), ("page-next", shown >= pages)):
        if off:
            expect(found.locator(cd(hook))).to_be_disabled()
        else:
            expect(found.locator(cd(hook))).to_be_enabled()


def turn(page: Page, which: str, hook: str) -> None:
    """Clicks the page before, page-prev, or the next page, page-next, of the section."""
    button = pager(page, which).locator(cd(hook))
    expect(button).to_be_enabled()
    button.click()


def facets(page: Page) -> Locator:
    """The panel of the facets at the left of Issues or of the Reviews list."""
    return page.locator(cd("facets"))


def facet_value(page: Page, facet: str, value: str) -> Locator:
    """A value of the facet product, project or label; none is Under no product, or the rows in no project."""
    return facets(page).locator(cd("facet-value", facet=facet, value=value))


def expect_facet(page: Page, facet: str, expected: Sequence[tuple[str, int]], timeout: float = 10) -> None:
    """Waits until the facet offers exactly these values, each with its count, in their order."""
    last: list[tuple[str, int]] = []
    deadline = time.monotonic() + timeout
    while True:
        last = [(value, n) for value, n in facets(page).locator(cd("facet-value", facet=facet)).evaluate_all(FACET_VALUES)]
        if last == list(expected):
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"the facet {facet} offers {last}, not {list(expected)}")
        time.sleep(0.05)


def chosen(page: Page, facet: str) -> list[str]:
    """The values of the facet that are chosen, in their order."""
    return facets(page).locator(cd("facet-value", facet=facet)).evaluate_all(PRESSED)


# ==== github.com, stubbed, from 1.1.0

# The page a stubbed address of github.com answers with; data-stub holds the address asked.
STUB = '<!doctype html><title>github.com, as the tests stub it</title><p data-stub="{}">A stub of github.com</p>'


@dataclass
class Hosted:
    """The requests of a tab's context that left the test's server: those to an address of github.com the test
    stubbed, answered with STUB in their order, and every other one, refused, which fails the test."""

    stubbed: set[str] = field(default_factory=set)
    asked: list[str] = field(default_factory=list)
    strays: list[str] = field(default_factory=list)

    def stub(self, *addresses: str) -> None:
        """Lets a request of each address, its # part left out as a request leaves it, be answered by the stub."""
        self.stubbed.update(urldefrag(address).url for address in addresses)


@pytest.fixture
def github(tab: Page) -> Iterator[Hosted]:
    """Routes every request of the tab's context, its new tabs among them, so that no test reaches the network: a
    request to the test's server goes on, one to an address of github.com the test stubbed gets the stub page, and
    any other is refused and fails the test."""
    hosted = Hosted()

    def handle(route: Route) -> None:
        url = route.request.url
        host = (urlsplit(url).hostname or "").lower()
        if host == "127.0.0.1":
            route.fallback()
        elif host == "github.com" and url in hosted.stubbed:
            hosted.asked.append(url)
            route.fulfill(status=200, content_type="text/html", body=STUB.format(html.escape(url)))
        else:
            hosted.strays.append(url)
            route.abort()

    tab.context.route("**/*", handle)
    yield hosted
    assert hosted.strays == [], f"requests that left the test's server and no stub answered: {hosted.strays}"
