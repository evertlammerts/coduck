"""What the page tests of a review kept in the state repository share, from 1.0.0: the products they seed, reviews
opened by the command on branches of the repos the tests make, the hooks of a review's head, its sidebar, its cards and
the Reviews list, the requests the page sends, and what the page has drawn over time."""

from __future__ import annotations

import re
import shutil
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from playwright.sync_api import FloatRect, Locator, Page, expect

import gitfixtures as g
import linkcases as lc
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


# ==== the whole tree of the branch, from 1.1.0

GUIDE = "# Guide\n\nThe first paragraph.\n\nThe second paragraph.\n"
# Folders of main beside the demo repo's three files: a folder the branch empties (legacy), one where it adds, changes
# and deletes beside a file it keeps (src/coduck), one it leaves alone below that (src/coduck/page), and folders it
# never touches (docs, tests).
TREE_MAIN = {
    "README.md": "# Demo\n\nA small repository of the tests.\n",
    "docs/guide.md": GUIDE,
    "legacy/one.py": "one = 1\n",
    "src/coduck/cli.py": numbered(30),
    "src/coduck/old.py": "old = True\n",
    "src/coduck/review.py": numbered(8),
    "src/coduck/page/app.js": "const app = 1;\n",
    "tests/test_cli.py": numbered(3),
    "tests/test_review.py": numbered(4),
}
TREE_BRANCH = {"src/coduck/review.py": numbered(9), "src/coduck/tree.py": "tree = True\n", "src/coduck/old.py": None, "legacy/one.py": None}
TREE_CHANGED = ["legacy/one.py", "src/coduck/old.py", "src/coduck/review.py", "src/coduck/tree.py"]
# The rows of the tree of that review while All files is off, as 1.0.0 draws them: the files with a card, a folder
# that holds one folder alone joined with it.
TREE_OFF = ["legacy/", "legacy/one.py", "src/coduck/", "src/coduck/old.py", "src/coduck/review.py", "src/coduck/tree.py"]
# And with All files on, after its first draw: every folder a row of its own, folders first and each group by code
# point, a folder that holds a file with a card open and every other one closed.
TREE_ON = [
    "docs/",
    "legacy/",
    "legacy/one.py",
    "src/",
    "src/coduck/",
    "src/coduck/page/",
    "src/coduck/cli.py",
    "src/coduck/old.py",
    "src/coduck/review.py",
    "src/coduck/tree.py",
    "tests/",
    "README.md",
    "calc.py",
    "doc.md",
    "notes.txt",
]


def tree_review(repo: g.Repo, coduck, note) -> tuple[str, Path]:
    """Lays out TREE_MAIN on main and opens a review of a branch from it that makes the changes of TREE_BRANCH;
    answers its name and the branch's worktree."""
    g.commit_on_main(repo, TREE_MAIN, "Lay out the folders")
    return branch_review(repo, coduck, note, "whole-tree", "Show the whole tree of the branch", files=TREE_BRANCH)


def with_entries(repo: g.Repo, entries: Mapping[str, tuple[str, str]], message: str) -> str:
    """Adds entries at the top of main by plumbing, as another program would, each by its name as its mode and
    object: 120000 and the blob of its target for a link, 160000 and a commit for a submodule; answers main's commit."""
    old = g.commit_of(repo.root, "main")
    kinds = {"120000": "blob", "160000": "commit"}
    lines = [*g.git(repo.root, "ls-tree", old).splitlines(), *(f"{mode} {kinds[mode]} {sha}\t{name}" for name, (mode, sha) in entries.items())]
    tree = g.git(repo.root, "mktree", input="".join(f"{line}\n" for line in lines)).strip()
    commit = g.git(repo.root, "commit-tree", tree, "-p", old, "-m", message).strip()
    g.git(repo.root, "update-ref", "refs/heads/main", commit, old)
    return commit


def files_tab(page: Page, server, name: str, direct_mode: bool = False) -> None:
    """Opens the review on Files changed, in Direct mode when asked, once its tree is drawn."""
    page.goto(address(server, name))
    if direct_mode:
        direct(page)
    tab_button(page, "files").click()
    expect(tab_button(page, "files")).to_have_class(re.compile(ON))
    expect(page.locator("#tree .tree-head")).to_be_visible()


def tree(page: Page) -> Locator:
    return page.locator("#tree")


def all_files(page: Page) -> Locator:
    return tree(page).locator(f".tree-head {cd('tree-all')}")


def tree_dir(page: Page, path: str) -> Locator:
    """The row of a folder, by its path with a closing slash."""
    return tree(page).locator(cd("tree-dir", dir=path))


def tree_file(page: Page, path: str) -> Locator:
    return tree(page).locator(cd("tree-file", path=path))


def all_files_on(page: Page) -> None:
    """Turns All files on and waits until the top of the head is drawn."""
    expect(all_files(page)).to_have_attribute("aria-pressed", "false")
    all_files(page).click()
    expect(all_files(page)).to_have_attribute("aria-pressed", "true")


ROWS = """(tree) => [...tree.querySelectorAll("[data-cd=tree-dir], [data-cd=tree-file]")]
  .map((el) => (el.dataset.cd === "tree-dir" ? el.dataset.dir : el.dataset.path))"""


def tree_rows(page: Page) -> list[str]:
    """Every row of the tree in its order: a folder as its path with a closing slash, a file as its path."""
    return tree(page).evaluate(ROWS)


def expect_rows(page: Page, expected: Sequence[str], timeout: float = 10) -> None:
    """Waits until the tree shows exactly these rows, in this order."""
    last: list[str] = []
    deadline = time.monotonic() + timeout
    while (last := tree_rows(page)) != list(expected):
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows of the tree are {last}, not {list(expected)}")
        time.sleep(0.05)


def tree_reads(page: Page, name: str) -> list[tuple[str, str | None]]:
    """Every read of the tree route of the review the page sends from now on, as the folder it names, "" for the top,
    and the head it names, None for none."""
    route = f"/api/reviews/{name}/tree"
    found: list[tuple[str, str | None]] = []

    def seen(request) -> None:
        parts = urlsplit(request.url)
        if request.method == "GET" and parts.path == route:
            query = parse_qs(parts.query)
            found.append((query.get("path", [""])[0], query.get("head", [None])[0]))

    page.on("request", seen)
    return found


def is_tree_read(name: str, folder: str | None = None):
    """A matcher of pf.hold and pf.fail for a read of the review's tree, of one folder when it is named."""
    route = f"/api/reviews/{name}/tree"

    def matches(method: str, url: str) -> bool:
        parts = urlsplit(url)
        return method == "GET" and parts.path == route and (folder is None or parse_qs(parts.query).get("path", [""])[0] == folder)

    return matches


SCROLLED = """(tree) => {
  const box = [tree, ...tree.querySelectorAll(".tree-list")].find((el) => el.scrollHeight > el.clientHeight + 1);
  return box ? box.scrollTop : null;
}"""


def tree_scroll(page: Page) -> float | None:
    """How far the tree is scrolled, None while nothing of it scrolls."""
    return tree(page).evaluate(SCROLLED)


def focused_row(page: Page) -> str | None:
    """The row of the tree that has the focus, as tree_rows names it, None when no row has it."""
    return page.evaluate("() => { const el = document.activeElement; return el && el.closest('#tree') ? (el.dataset.dir || el.dataset.path || null) : null; }")


def new_lines(scope: Locator) -> Locator:
    """The numbers of the lines of a card on the side of the head."""
    return scope.locator("[data-cd=line][data-side=new]")


# ==== links to files of other repositories, from 1.1.0

# The remote of the demo repo that names the repository of linkcases on github.com, with a tracking branch and a HEAD,
# as a fetch would have left them; nothing is ever fetched.
HOSTED_REMOTE = "upstream"
LINKED_USAGE = (
    "# Usage\n\nRun it once.\n\n"
    + "".join(f"Paragraph {n} of the usage, long enough that the view must scroll to its options.\n\n" for n in range(1, 61))
    + "## Options\n\nSee [the guide](guide.md#setup), [the notes](../notes.txt), [the options](#options) and [outside](../../elsewhere.md).\n"
)
LINKED_GUIDE = "# Guide\n\n## Setup\n\nInstall it once.\n"
LINKED_BINARY = b"\x00\x01\x02 no text\n"


def hosted_repo(repo: g.Repo) -> str:
    """Writes docs, a binary file, a link and a submodule on main of the demo repo, and gives it the remote
    HOSTED_REMOTE, which names the repository of linkcases, with main as its tracking branch and its HEAD; answers
    main's commit."""
    g.commit_on_main(repo, {"docs/usage.md": LINKED_USAGE, "docs/guide.md": LINKED_GUIDE, "docs/logo.bin": LINKED_BINARY}, "Write the docs")
    main = with_entries(repo, {"latest.txt": ("120000", g.hash_text(repo.root, "notes.txt")), "vendored": ("160000", g.commit_of(repo.root, "main"))}, "Add a link and a submodule")
    g.add_setting(repo.root, f"remote.{HOSTED_REMOTE}.url", f"{lc.BASE}.git")
    g.fetched(repo.root, f"{HOSTED_REMOTE}/main", main)
    g.set_remote_head(repo.root, HOSTED_REMOTE, "main")
    return main


def linked_address(address: str) -> str:
    """The address of CoDuck's view of a linked file, the GitHub address encoded whole."""
    return f"/linked?url={quote(address, safe='')}"


def linked_url(url: str) -> str | None:
    """The GitHub address an address of the view names, None for an address of another page."""
    parts = urlsplit(url)
    return parse_qs(parts.query).get("url", [None])[0] if parts.path == "/linked" else None


def linked(page: Page) -> Locator:
    return page.locator(cd("linked"))


def gh_links(scope: Locator, address: str) -> Locator:
    """The links of rendered Markdown in scope that CoDuck marks as a file on github.com, to the address."""
    return scope.locator(f'a[data-cd="gh-link"][href="{address}"]')
