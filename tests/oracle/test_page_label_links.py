"""Rules 238 and 239: labels as links. On the page of an issue each label leads to Issues at that label alone, on the
page of a review to the Reviews list; on a row of Issues and of the Reviews list a label adds itself to the filters
shown, in place on a plain click and in another tab with a modifier or the middle button, while a label chosen
already, "+N" and the labels of every other page stay plain; through the page's data-cd hooks, on the table of
listcases."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import listcases as cases
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

H, G, F_, B, A, C = cases.H, cases.G, cases.F_, cases.B, cases.A, cases.C
# Every click and auxclick that reaches the window, as the page left it, then kept from going anywhere: a tab that a
# modifier or the middle button opens never reaches a test.
CLICKS = """() => {
  window.clicksSeen = [];
  for (const type of ["click", "auxclick"]) {
    window.addEventListener(type, (e) => {
      const link = e.target.closest("a");
      window.clicksSeen.push([e.type, e.button, e.ctrlKey || e.metaKey, e.defaultPrevented, link ? link.getAttribute("href") : null]);
      e.preventDefault();
    });
  }
  window.stayed = true;
}"""


def seeded(isolated) -> pf.State:
    """The table of listcases with H carrying three labels, so that its row shows two and "+1", and then, an hour
    later, the project P and F_ on its board with a label each."""
    state = pf.State(sf.state_path(isolated), [cases.seed(isolated)])
    state.commit({f"issues/{H}.md": sf.issue(cases.TITLES[H], state="paused", labels=["p1", "core", "page"])}, when=sf.T0 + 9 * pf.HOUR)
    state.commit(
        {
            f"projects/{cases.PROJECT}.md": sf.project("P", labels=["page"], issues=[F_]),
            f"issues/{F_}.md": sf.issue(cases.TITLES[F_], state="todo", labels=["core"], children=[G]),
        },
        when=sf.T0 + 10 * pf.HOUR,
    )
    return state


def label(scope, value: str):
    return scope.locator(cd("label", label=value))


def link(scope, value: str):
    return label(scope, value).locator(cd("label-link"))


def issue_row(page, name: str):
    return page.locator(cd("issue-row", name=name))


def path_and_query(url: str) -> str:
    parts = urlsplit(url)
    return parts.path + (f"?{parts.query}" if parts.query else "")


def test_a_label_on_an_issue_and_on_a_review_opens_its_list_at_that_label(repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    review = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", cases.P1, "-l", "page", "-l", "flaky")
    column = tab.locator(cd("side", side="labels"))
    tab.goto(server.url(f"/issues/{B}"))

    for value in ("core", "p1"):
        expect(link(column, value)).to_have_attribute("href", f"/issues?label={value}")
        expect(link(column, value)).to_have_text(value)
        expect(label(column, value).locator(cd("label-remove"))).to_have_count(1)
    expect(column.locator(cd("label-add"))).to_have_text("Add label")

    link(column, "core").click()

    tab.wait_for_url(server.url("/issues?label=core"))
    pf.expect_sections(tab, [], [F_, H, B, A])
    expect(pf.bar(tab, "issues").locator(cd("bar-state", value="open"))).to_have_attribute("aria-pressed", "true")

    tab.goto(server.url(f"/issues/{C}"))
    link(column, "page").click()

    tab.wait_for_url(server.url("/issues?label=page"))
    expect(pf.bar(tab, "issues").locator(cd("bar-state", value="open"))).to_have_attribute("aria-pressed", "true")
    pf.expect_sections(tab, [], [H])

    tab.goto(rp.address(server, review))
    for value in ("page", "flaky"):
        expect(link(rp.labels(tab), value)).to_have_attribute("href", f"/reviews?label={value}")
        expect(rp.label(tab, value).locator(cd("label-remove"))).to_have_count(1)
    expect(rp.labels(tab).locator(cd("label-add"))).to_have_text("Add label")

    rp.label(tab, "flaky").locator(cd("label-remove")).click()

    expect(rp.label(tab, "flaky")).to_have_count(0)
    rp.pumped(tab, lambda: rp.labels_of(isolated, review) == ["page"], what="the record without flaky")
    expect(tab).to_have_url(rp.address(server, review))

    link(rp.labels(tab), "page").click()

    tab.wait_for_url(server.url("/reviews?label=page"))
    rp.expect_shown(pf.section(tab, pf.REST), [review])


def test_a_label_on_a_row_adds_itself_to_the_filters_in_place(repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    review = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", cases.P1, "-l", "page", "-l", "flaky")
    tab.goto(server.url("/issues?q=label&spage=2&page=2"))
    pf.expect_sections(tab, [], [H, B])
    row = issue_row(tab, B)

    for value in ("core", "p1"):
        expect(link(row, value)).to_have_attribute("href", f"/issues?q=label&label={value}")
        expect(link(row, value)).to_have_attribute("data-label", value)
        expect(link(row, value)).to_have_attribute("data-do", "label-filter")
    tab.evaluate(CLICKS)
    before = path_and_query(tab.url)

    link(row, "core").click(modifiers=["ControlOrMeta"])
    link(row, "p1").click(button="middle")

    rp.pumped(tab, lambda: len(tab.evaluate("() => window.clicksSeen")) >= 2, what="the two clicks reaching the window")
    seen = tab.evaluate("() => window.clicksSeen")
    assert seen == [
        ["click", 0, True, False, "/issues?q=label&label=core"],
        ["auxclick", 1, False, False, "/issues?q=label&label=p1"],
    ]
    assert path_and_query(tab.url) == before
    pf.expect_sections(tab, [], [H, B])

    tab.goto(server.url("/issues?q=label"))
    pf.expect_sections(tab, [], [H, B])
    tab.evaluate("() => { window.stayed = true; }")

    link(issue_row(tab, B), "core").click()

    expect(tab).to_have_url(server.url("/issues?q=label&label=core"))
    pf.expect_sections(tab, [], [H, B])
    assert pf.chosen(tab, "label") == ["core"]
    assert tab.evaluate("() => window.stayed") is True

    link(issue_row(tab, B), "p1").click()

    expect(tab).to_have_url(server.url("/issues?q=label&label=core&label=p1"))
    pf.expect_sections(tab, [], [H, B])
    assert pf.chosen(tab, "label") == ["core", "p1"]
    assert tab.evaluate("() => window.stayed") is True

    tab.goto(server.url("/reviews?q=edit"))
    line = rp.row(tab, review)
    expect(line).to_be_visible()
    for value in ("page", "flaky"):
        expect(link(line, value)).to_have_attribute("href", f"/reviews?q=edit&label={value}")
    tab.evaluate("() => { window.stayed = true; }")

    link(line, "flaky").click()

    expect(tab).to_have_url(server.url("/reviews?q=edit&label=flaky"))
    rp.expect_shown(pf.section(tab, pf.REST), [review])
    assert pf.chosen(tab, "label") == ["flaky"]
    assert tab.evaluate("() => window.stayed") is True
    expect(link(rp.row(tab, review), "flaky")).to_have_count(0)
    expect(link(rp.row(tab, review), "page")).to_have_attribute("href", "/reviews?q=edit&label=flaky&label=page")


def test_a_chosen_label_and_the_more_count_are_no_links(repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    pf.star(server, "issues", H)
    server.put(f"/api/pins/{cases.PROJECT}", {}).expect_ok()
    tab.goto(server.url("/issues?label=p1"))
    pf.expect_sections(tab, [H], [B])

    for name in (H, B):
        expect(label(issue_row(tab, name), "p1")).to_be_visible()
        expect(link(issue_row(tab, name), "p1")).to_have_count(0)
    expect(link(issue_row(tab, B), "core")).to_have_attribute("href", "/issues?label=p1&label=core")
    expect(issue_row(tab, H)).to_contain_text("+1")
    expect(issue_row(tab, H).locator(cd("label"))).to_have_count(2)
    assert issue_row(tab, H).evaluate("(row) => [...row.querySelectorAll('a')].filter((a) => a.textContent.trim().startsWith('+')).length") == 0

    # A label of the project in its head, of its board, of Projects, of the inbox and of Home is no link.
    tab.goto(server.url(f"/projects/{cases.PROJECT}"))
    expect(tab.locator(cd("board-row", name=F_))).to_be_visible()
    expect(tab.locator(cd("label-link"))).to_have_count(0)
    for address, shows in (
        ("/projects", cd("project-row", name=cases.PROJECT)),
        ("/inbox", cd("inbox-row", name=cases.E)),
        ("/", cd("issue-row", name=H)),
    ):
        tab.goto(server.url(address))

        expect(tab.locator(shows).first).to_be_visible()
        expect(tab.locator(cd("label")).first).to_be_visible()
        expect(tab.locator(cd("label-link"))).to_have_count(0)
    panel = pf.open_feed(tab)
    expect(panel.locator(cd("label-link"))).to_have_count(0)
