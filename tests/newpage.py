"""What the page tests of the top bar of 1.7.0 and of New for you on the Reviews list share: the count on the Reviews
tab, a tab of the bar by its id, a listing of many reviews new for you made from one real review, and a mark that a
page was not loaded again."""

from __future__ import annotations

import json
from collections.abc import Sequence
from urllib.parse import urlsplit

from playwright.sync_api import Locator, Page, Route

import pagefixtures as pf
from pagefixtures import cd

LISTING = "/api/reviews"
TOOLTIP_TAIL = "Opens the Reviews list at New for you"
# A mark set in the page's window, which a load of another page takes away.
MARK = "window.coduckStayed = true"
STAYED = "() => window.coduckStayed === true"


def new_count(page: Page) -> Locator:
    """The count of what is new for you on the Reviews tab, rule 1.4."""
    return pf.app_bar(page).locator(cd("new-count"))


def app_tab(page: Page, which: str) -> Locator:
    """The link of a tab's word: reviews, projects, issues or products."""
    return pf.app_bar(page).locator(cd("app-tab", tab=which))


def tooltip(n: int) -> str:
    """The tooltip of the count, rule 1.6."""
    said = "1 review has" if n == 1 else f"{n} reviews have"
    return f"{said} something new for you. {TOOLTIP_TAIL}"


def made_up(real: dict, n: int) -> dict:
    """A review of the listing made from a real one, under a name, an opening, a title and a branch of its own."""
    return real | {"name": f"{real['product']['name']}:made-up-{n}", "opening": f"made-up-{n}", "title": f"Made up review number {n}", "branch": f"made-up-{n}"}


def many_new(page: Page, count: int, refused: Sequence[str] = ()) -> None:
    """Answers every read of the listing with count reviews new for you, each made from the first review the server
    lists, and a review CoDuck cannot read for each name in refused, in the form the server gives one."""

    def handle(route: Route) -> None:
        answer = route.fetch()
        real = answer.json()["reviews"][0]
        reviews = [made_up(real, n) for n in range(1, count + 1)] + [{"name": name, "refused": f"review {name} cannot be read"} for name in refused]
        route.fulfill(response=answer, body=json.dumps({"reviews": reviews}), content_type="application/json")

    page.route(lambda url: urlsplit(url).path == LISTING, handle)


def stayed(page: Page) -> bool:
    """Whether the page still holds the MARK set in it, so that it was not loaded again."""
    return page.evaluate(STAYED)
