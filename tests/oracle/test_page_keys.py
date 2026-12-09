"""Rule 64: the hint beside the tabs pairs each arrow with the key that does it, down first."""

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g

expect.set_options(timeout=10_000)

# What a group of the hint holds, left to right: its label, then each control as its direction, tooltip and the key after it.
GROUP = """(el) => {
  const steps = Array.from(el.querySelectorAll("[data-act=nav]"), (b) => [Number(b.dataset.dir), b.title, b.nextElementSibling.tagName, b.nextElementSibling.textContent]);
  return [el.firstElementChild.textContent, steps];
}"""


@pytest.fixture
def name(repo, coduck, note) -> str:
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def page(name):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield page
            assert errors == []
        finally:
            browser.close()


def test_the_key_hint_pairs_each_arrow_with_its_key_down_first(name, server, page):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()
    groups = page.locator("[data-cd=nav-group]")
    expect(groups).to_have_count(2)

    assert groups.nth(0).evaluate(GROUP) == ["Change", [[1, "Next change (n)", "KBD", "n"], [-1, "Previous change (p)", "KBD", "p"]]]
    assert groups.nth(1).evaluate(GROUP) == ["Thread", [[1, "Next thread (j)", "KBD", "j"], [-1, "Previous thread (k)", "KBD", "k"]]]
    boxes = [box["x"] for box in groups.nth(0).locator("[data-act=nav], kbd").evaluate_all("(els) => els.map((el) => el.getBoundingClientRect().toJSON())")]
    assert boxes == sorted(boxes) and len(boxes) == 4

    page.locator("[data-cd=tab][data-tab=overview]").click()
    expect(groups).to_have_count(2)
    assert groups.nth(0).evaluate(GROUP) == ["Change", [[1, "Next change (n)", "KBD", "n"], [-1, "Previous change (p)", "KBD", "p"]]]
    assert groups.nth(1).evaluate(GROUP) == ["Thread", [[1, "Next thread (j)", "KBD", "j"], [-1, "Previous thread (k)", "KBD", "k"]]]
