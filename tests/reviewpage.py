"""What the page tests of a review kept in the state repository share, from 1.0.0: the products they seed, reviews
opened by the command on branches of the repos the tests make, the hooks of a review's head, its sidebar, its cards and
the Reviews list, the requests the page sends, and what the page has drawn over time."""

from __future__ import annotations

import shutil
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import FloatRect, Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

AGENT = pf.AGENT
REVIEWER = pf.REVIEWER
# The product the repos of the tests find by their remote origin, and one that no clone of the tests finds.
PRODUCT = "1-coduck"
SERVER_PRODUCT = "2-coducks-server"
PRODUCTS = {
    f"products/{PRODUCT}.md": sf.product("CoDuck", origin=g.ORIGIN, labels=["core", "page", "docs"]),
    f"products/{SERVER_PRODUCT}.md": sf.product("CoDuck's server", origin="https://example.test/coduck-server", labels=["server"]),
}
# The name the command gives the first review opened in the demo repo: id 1 and the words of its title.
NAME = "1-edit-the-guide-the-calculator-and-the-notes"
SEEDED = "Bring in the products, projects and issues of the review page\n"
ON = r"\bon\b"


# ==== the state repository and the reviews in it


def seeded(isolated, files: Mapping[str, str] | None = None) -> pf.State:
    """The state repository with the two products and the files given, in one commit made by hand, in the place of the
    one the product fixture made; seed before the first review opens."""
    commit = sf.seed(isolated, PRODUCTS | dict(files or {}), message=SEEDED)
    return pf.State(sf.state_path(isolated), [commit])


def opened(coduck, worktree: Path, note, description: str = g.DESCRIPTION, *options: str) -> str:
    """Opens a review of the worktree's branch with the options given, and answers its name."""
    return coduck.opened(coduck(worktree, "open", *options, note(description)))


def branch_review(repo: g.Repo, coduck, note, branch: str, title: str, *options: str, files: Mapping[str, str | bytes | None] | None = None) -> tuple[str, Path]:
    """Opens a review of a new branch from main of the repo, which adds one file of its own or changes the files
    given, under the title given; answers its name and the branch's worktree."""
    worktree = g.branch_worktree(repo, branch, files if files is not None else {f"{branch}.txt": f"{title}\n"}, title)
    return opened(coduck, worktree, note, f"# {title}\n\nWhat the branch does, in a sentence.\n", *options), worktree


def store(isolated) -> Path:
    return sf.state_path(isolated)


def kept(isolated, name: str) -> g.ReviewTree:
    """The review as its ref in the state repository holds it now."""
    return g.read_review(store(isolated), name)


def tip(isolated, name: str) -> str:
    return g.commit_of(store(isolated), g.review_ref(name))


def main_of(state: pf.State) -> str:
    """The commit main of the state repository points at now, whoever wrote it."""
    return g.commit_of(state.path, sf.MAIN)


def labels_of(isolated, name: str) -> list[str]:
    return kept(isolated, name).review.get("labels", [])


def untimed(events: Sequence[dict]) -> list[dict]:
    return [{key: value for key, value in event.items() if key != "at"} for event in events]


def events_of(isolated, name: str, kind: str) -> list[dict]:
    """The events of the type kind in the review's conversation, without their times."""
    return untimed([event for event in kept(isolated, name).threads["conversation"] if event["type"] == kind])


def subject(isolated, name: str) -> str:
    """The first line of the message of the commit the review's ref points at."""
    return g.commit_info(store(isolated), g.review_ref(name)).message.split("\n", 1)[0]


def whole(path: str, side: str, commit: str) -> dict:
    """The anchor of a thread on a file as a whole, rule 122."""
    return {"path": path, "side": side, "commit": commit}


def numbered(count: int) -> str:
    return "".join(f"Line {n}.\n" for n in range(1, count + 1))


def kept_on_both(repo: g.Repo, files: Mapping[str, str], worktree: Path | None = None) -> str:
    """Commits the files on main and merges main into the review's branch, so that the review does not change them;
    answers the branch head."""
    g.commit_on_main(repo, files, "Add files both sides keep")
    return g.merge_into_branch(worktree or repo.worktree, "main")


def move_away(repo: g.Repo, tmp_path: Path) -> Path:
    """Moves the repo's folder elsewhere, as a person who moves a checkout does, so that its git directory is gone from
    the path its reviews recorded; answers the new folder."""
    moved = tmp_path / "moved" / repo.name
    moved.parent.mkdir(parents=True)
    shutil.move(repo.root, moved)
    return moved


def clone_of(repo: g.Repo) -> str:
    """The path of the repo's git directory as a review records its clone."""
    return str(repo.git_dir.resolve())


# ==== the page of a review


def address(server, name: str, tail: str = "") -> str:
    return server.url(f"/reviews/{name}{tail}")


def head(page: Page) -> Locator:
    """The first line of the review: its state, title, id, Scratch and Direct, and Post all."""
    return page.locator(cd("review-head"))


def facts(page: Page) -> Locator:
    """The facts under the first line: the product, the author, the counts, the branch and labels, the name."""
    return page.locator(cd("review-facts"))


def state_pill(page: Page) -> Locator:
    return head(page).locator(cd("review-state"))


def product(page: Page) -> Locator:
    return page.locator(cd("review-product"))


def labels(page: Page) -> Locator:
    return page.locator(cd("review-labels"))


def label(page: Page, value: str) -> Locator:
    return labels(page).locator(cd("label", label=value))


def part_of(page: Page) -> Locator:
    return page.locator(cd("part-of"))


def holder(page: Page, kind: str, name: str) -> Locator:
    """An issue or a project that names the review, or a project that holds such an issue, in Part of."""
    return part_of(page).locator(cd("holder", kind=kind, name=name))


def conversation(page: Page) -> Locator:
    return page.locator('[data-cd=thread][data-thread="conversation"]')


def tab_button(page: Page, which: str) -> Locator:
    return page.locator(cd("tab", tab=which))


def direct(page: Page) -> None:
    """Puts the review's comments in Direct mode, where every write posts at once."""
    page.locator("[data-cd=mode] [data-mode=direct]").click()


def card(page: Page, path: str) -> Locator:
    return page.locator(cd("file", path=path))


def thread(scope: Locator, tid: str) -> Locator:
    return scope.locator(cd("thread", thread=tid))


def whole_threads(scope: Locator) -> Locator:
    return scope.locator('[data-cd=thread][data-whole="true"]')


def tree_entry(page: Page, path: str) -> Locator:
    return page.locator(f'.tfile[data-path="{path}"]')


def say(page: Page, words: str) -> Locator:
    """Where the page says the words, the toast of the review or of the other pages among the places."""
    return page.get_by_text(words).first


# The parts of a card in the order they stand: each thread and draft on its own, each composer, and a run of line
# numbers as one "line"; what stands inside a thread, a draft or a composer is part of it.
LAYOUT = """(card) => [...card.querySelectorAll("[data-cd=thread], [data-cd=draft], [data-cd=composer], [data-cd=line]")]
  .filter((el) => !el.parentElement.closest("[data-cd=thread], [data-cd=draft], [data-cd=composer]"))
  .map((el) => (el.dataset.cd === "thread" ? `thread ${el.dataset.thread}` : el.dataset.cd === "draft" ? `draft ${el.dataset.draft}` : el.dataset.cd))
  .filter((part, at, all) => part !== "line" || all[at - 1] !== "line")"""


def layout(scope: Locator) -> list[str]:
    return scope.evaluate(LAYOUT)


def box(locator: Locator) -> FloatRect:
    found = locator.bounding_box()
    assert found is not None, "the element is not drawn"
    return found


def copied(page: Page, text: str) -> None:
    """Waits until the clipboard holds the text."""
    found = None

    def holds() -> bool:
        nonlocal found
        found = page.evaluate("() => navigator.clipboard.readText()")
        return found == text

    deadline = time.monotonic() + 10
    while not holds():
        if time.monotonic() > deadline:
            raise AssertionError(f"the clipboard holds {found!r}, not {text!r}")
        page.wait_for_timeout(100)


def help_of(page: Page, scope: Locator) -> Locator:
    """Opens the question mark of scope and answers the panel it shows."""
    scope.locator(cd("help")).first.click()
    panel = page.locator(cd("ck-help"))
    expect(panel).to_be_visible()
    return panel


def pick(page: Page, which: str, value: str, words: str | None = None) -> None:
    """Chooses value in the open picker of that name, after typing words into its search, the value when none."""
    picker = pf.menu(page, which)
    expect(picker).to_be_visible()
    picker.locator(cd("ck-find")).fill(value if words is None else words)
    pf.choice(picker, value).click()


CHOICES = "(found) => found.map((el) => [el.dataset.value, el.dataset.n == null ? null : Number(el.dataset.n)])"


def expect_choices(menu: Locator, expected: Sequence[tuple[str, int | None]], timeout: float = 10) -> None:
    """Waits until the open menu offers exactly these choices, each with its count, in their order."""
    last: list = []
    deadline = time.monotonic() + timeout
    while True:
        last = [(value, n) for value, n in menu.locator(cd("ck-choice")).evaluate_all(CHOICES)]
        if last == list(expected):
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"the choices are {last}, not {list(expected)}")
        time.sleep(0.05)


def values(menu: Locator) -> list[str]:
    return menu.locator(cd("ck-choice")).evaluate_all("(found) => found.map((el) => el.dataset.value)")


# ==== the Reviews list


def row(page: Page, name: str) -> Locator:
    return page.locator(cd("row", name=name))


def section(page: Page, which: str) -> Locator:
    return page.locator(f'[data-cd=section][data-section="{which}"]')


def group(page: Page, which: str, project: str) -> Locator:
    """The group of the reviews whose first project is the one named, in a section of the list."""
    return section(page, which).locator(f'[data-cd=project-group][data-project="{project}"]')


def shown(scope: Locator) -> list[str]:
    """The names of the rows the scope shows, sorted."""
    return sorted(scope.locator(cd("row")).evaluate_all(pf.NAMES))


def expect_shown(scope: Locator, expected: Sequence[str], timeout: float = 10) -> None:
    """Waits until the scope shows a row for exactly these reviews, in any order."""
    want = sorted(expected)
    last: list[str] = []
    deadline = time.monotonic() + timeout
    while (last := shown(scope)) != want:
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows are {last}, not {want}")
        time.sleep(0.05)


def bar_menu(page: Page, which: str) -> Locator:
    return pf.bar(page, "reviews").locator(cd("bar-menu", menu=which))


# ==== what the page sends and what it draws


def writes(page: Page) -> list[tuple[str, str]]:
    """Every request but a read that the page sends from now on, as its method and path, in the order sent."""
    found: list[tuple[str, str]] = []
    page.on("request", lambda request: found.append((request.method, urlsplit(request.url).path)) if request.method != "GET" else None)
    return found


def requests(page: Page) -> list[str]:
    """The path of every request the page sends from now on."""
    found: list[str] = []
    page.on("request", lambda request: found.append(urlsplit(request.url).path))
    return found


def held(page: Page, method: str, *paths: str, count: int = 1) -> pf.Held:
    """Holds the first count requests of the method to one of the paths until release."""
    return pf.hold(page, lambda asked, url: asked == method and urlsplit(url).path in paths, count)


def failed(page: Page, method: str, *paths: str, error: str) -> list[str]:
    """Answers the first request of the method to one of the paths with a failure that says error."""
    return pf.fail(page, lambda asked, url: asked == method and urlsplit(url).path in paths, error=error)


def pumped(page: Page, check, timeout: float = 10, what: str = "the check") -> None:
    """Waits until check holds while the page runs, so that the routes that hold or fail its requests act."""
    pf.until(lambda: page.evaluate("true") and check(), timeout=timeout, what=what)


DRAWN = """([selector, key]) => {
  const read = () => [...document.querySelectorAll(selector)].map((el) => el.dataset[key]);
  const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
  window.coduckDrawn = [read()];
  new MutationObserver(() => {
    const now = read();
    if (!same(now, window.coduckDrawn[window.coduckDrawn.length - 1])) window.coduckDrawn.push(now);
  }).observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
}"""


def watch_drawn(page: Page, selector: str, key: str) -> None:
    """From now on, notes each new list of the data attribute key of the elements that match the selector, as the page
    draws them."""
    page.evaluate(DRAWN, [selector, key])


def drawn(page: Page) -> list[list[str]]:
    """Every list watch_drawn noted, oldest first."""
    return page.evaluate("() => window.coduckDrawn")
