"""What the page tests of held back actions and of the remote's sync share, rules 466 to 472 and 483 to 486: two
instances of one state repository on one remote, as tests/syncfixtures.py makes them, a review the first opened that
both hold, and writes the second makes while it is cut off from the remote over what the first changes meanwhile, so
that its replay holds them back; one instance alone on a remote it can be cut off from; and the hooks of the notices
under the app bar, the settings, the page of held back actions and the remote's dialog."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import statefixtures as sf
import synccasefixtures as sc
import syncfixtures as sync
from conftest import CoDuck, Server
from pagefixtures import cd
from syncfixtures import Instance, Pace

CONVERSATION = "conversation"
QUESTION = "Is the guide's title right?"
# What a note says as the first instance writes it, as the second changes it while cut off, and as the first changes
# it meanwhile.
ONCE = "Measured once."
TWICE = "Measured twice."
THRICE = "Measured three times."
# Long enough, in milliseconds, for the second instance to take a turn of its sync and for the page to poll after it.
FOLLOWS = 20_000
# The pace of syncfixtures, which fetches every second.
SHOWN = Pace()

type Pair = tuple[Instance, Instance, Path]


# ==== the instances


def served(pair: Pair, note, description: str = g.DESCRIPTION, pace: Pace = SHOWN) -> str:
    """Both servers started, the second at the pace given; the review opened on the first by its command, pushed, and
    taken in by the second at a turn asked for; answers its name."""
    first, second, remote = pair
    first.serve()
    second.serve(pace)
    name = CoDuck.opened(first.run("review", "new", note(description)))
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    return name


def held_back(pair: Pair, there: Callable[[Server], object], here: Callable[[], object]) -> list[dict]:
    """The second instance, cut off from the remote, writes what there writes through its server; the first writes
    what here writes and pushes it; then the second reaches the remote again and takes a turn of its sync, by Try
    again, which fetches, replays its writes on what came in and holds back those that cannot land, and leaves its
    last push said as one that went through. Answers the entries the second wrote meanwhile, in their order."""
    first, second, remote = pair
    second.offline()
    before = sc.known(second)
    there(second.served())
    made = sc.made_since(second, before)
    here()
    sync.at_rest(first, remote)
    second.online()
    sync.turned(second, remote)
    sync.both_at_rest(first, second, remote)
    return made


def noted(server: Server, name: str, text: str) -> str:
    """Adds a note to the review through the server; answers its id."""
    return server.post(f"{server.at(name)}/notes", {"text": text}).expect_ok().json["note"]


def renoted(server: Server, name: str, note: str, text: str) -> None:
    server.put(f"{server.at(name)}/notes/{note}", {"text": text}).expect_ok()


def notes_held(pair: Pair, name: str, count: int = 1) -> tuple[list[str], list[dict]]:
    """Count notes the first instance adds to the review, each of which the second changes while cut off and the first
    changes meanwhile, so that each change of the second is held back with the words that the note changed. Answers
    the notes and the entries held, oldest first."""
    first, second, remote = pair
    notes = [noted(first.served(), name, ONCE if count == 1 else f"{ONCE} Note {n + 1}.") for n in range(count)]
    sync.at_rest(first, remote)
    sync.turned(second, remote)

    def there(server: Server) -> None:
        for nid in notes:
            renoted(server, name, nid, TWICE)

    def here() -> None:
        for nid in notes:
            renoted(first.served(), name, nid, THRICE)

    return notes, held_back(pair, there, here)


def questioned(pair: Pair, name: str) -> str:
    """A thread of the first instance on doc.md as a whole, which the second takes in; answers its id."""
    first, second, remote = pair
    thread = first.served().new_thread(name, path="doc.md", side="new", lines=None, commit=g.head(first.repo.worktree), body=QUESTION)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    return thread


def resolve_held(pair: Pair, name: str) -> tuple[str, dict]:
    """A resolve the second instance makes while cut off, of a thread the first instance replies on meanwhile, held
    back with the words that a message came in; answers the thread and the entry."""
    first = pair[0]
    thread = questioned(pair, name)
    (made,) = held_back(pair, lambda server: server.act_ok(name, "direct", "resolve", thread=thread), lambda: first.served().act_ok(name, "direct", "reply", thread=thread, body="The title changes once more."))
    return thread, made


def alone(isolated, repo: g.Repo, coduck: CoDuck, start_server: Callable[..., Server], tmp_path: Path) -> tuple[Instance, Path]:
    """One instance of the state repository of syncfixtures' FILES, in the test's own state folder with the repo of
    the test as its clone, on a remote that is a bare repository in the test's folder, set by coduck state remote set,
    whose test push it takes; its git can cut it off from the remote. It has no server yet. Answers it and the
    remote."""
    sf.seed(isolated, dict(sync.FILES), remote=False)
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    instance = Instance("first", isolated.state, repo, sync.net(tmp_path / "first-git", remote), coduck, start_server)
    instance.ok("state", "remote", "set", remote, cwd=tmp_path)
    return instance, remote


def until_view(instance: Instance, check: Callable[[dict], object], what: str, timeout: float = sync.SETTLE) -> dict:
    """Asks the instance's server for the remote's view until check holds of it; answers that view."""
    found: dict = {}

    def holds() -> bool:
        nonlocal found
        found = instance.view()
        return bool(check(found))

    sync.until(holds, timeout, what)
    return found


def fetch_failed_alone(instance: Instance) -> dict:
    """A Try again of the instance's server whose fetch alone cannot reach the remote: the fetch begins while the
    instance is cut off and waits until it is back, so that the push after it goes through. Answers the remote's view
    once both ended."""
    begun = len(instance.net.fetches())
    instance.net.hold("fetch")
    instance.offline()
    instance.served().post("/api/remote/push", {}).expect_ok()
    sync.until(lambda: len(instance.net.fetches()) > begun, what="the fetch of Try again begun")
    instance.online()
    instance.net.release("fetch")
    until_view(instance, lambda found: found["fetched"] is not None and not found["fetched"]["ok"], "the fetch that could not reach the remote")
    sync.quiet(instance.net, 0.5)
    return until_view(instance, lambda found: not found["pending"], "the push after it")


# ==== the hooks


def flat(text: str) -> str:
    """The text with each run of white space one space, as a page shows it."""
    return " ".join(text.split())


def said(scope: Locator) -> str:
    """The text of every element of the locator, each flattened, joined by a space."""
    return " ".join(flat(text) for text in scope.evaluate_all("(found) => found.map((el) => el.textContent)"))


def times_in(scope: Locator) -> list[str]:
    """The moments the times in scope stand for, in their order."""
    return scope.locator(cd("time")).evaluate_all("(found) => found.map((el) => el.getAttribute('datetime'))")


def held_notice(page: Page) -> Locator:
    return page.locator(cd("held-notice"))


def remote_notice(page: Page) -> Locator:
    return page.locator(cd("remote-notice"))


def notices(page: Page) -> Locator:
    """Every notice the slot under the app bar shows."""
    return page.locator("#ck-notices [data-cd$=-notice]")


def cog(page: Page) -> Locator:
    return pf.app_bar(page).locator(cd("settings"))


def cog_count(page: Page) -> Locator:
    return pf.app_bar(page).locator(cd("settings-count"))


def open_settings(page: Page) -> Locator:
    cog(page).click()
    menu = page.locator(cd("settings-menu"))
    expect(menu).to_be_visible()
    return menu


def close_settings(page: Page) -> None:
    page.keyboard.press("Escape")
    expect(page.locator(cd("settings-menu"))).to_have_count(0)


def settings_row(page: Page, item: str) -> Locator:
    return page.locator(cd("settings-menu")).locator(cd("settings-item", item=item))


def held_list(page: Page) -> Locator:
    return page.locator(cd("held-list"))


def cards(page: Page) -> Locator:
    return page.locator(cd("held-entry"))


def card(page: Page, eid: str) -> Locator:
    return page.locator(cd("held-entry", id=eid))


def controls(scope: Locator) -> list[str]:
    """The controls of a card of the page of held back actions, by their hooks, in their order."""
    hooks = ", ".join(cd(hook) for hook in ("held-drafts", "held-retry", "held-drop"))
    return scope.locator(hooks).evaluate_all("(found) => found.map((el) => el.dataset.cd)")


def sent(page: Page) -> list[tuple[str, str, object]]:
    """Every request but a read that the page sends from now on, as its method, its path and its body read as JSON,
    None for one with none, in the order sent."""
    found: list[tuple[str, str, object]] = []

    def seen(request) -> None:
        if request.method != "GET":
            body = request.post_data
            found.append((request.method, urlsplit(request.url).path, json.loads(body) if body else None))

    page.on("request", seen)
    return found


def remote_dialog(page: Page) -> Locator:
    return pf.dialog(page, "remote")


def open_remote(page: Page) -> Locator:
    """Opens the remote's dialog from the row Remote of the settings."""
    open_settings(page)
    settings_row(page, "remote").click()
    box = remote_dialog(page)
    expect(box).to_be_visible()
    return box
