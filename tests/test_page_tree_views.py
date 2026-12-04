"""The page of 1.1.0 where its first tests missed: a folder's answer for a head the branch has left is never drawn; a
file opened from the tree waits, unread, while the review has no span or no clone, and comes back with the span; a top
of the tree that failed is read again when All files is turned on again, and not on every poll; a double click on a
control that unpins a view unpins it once, and so does a second click before the page shows the unpin; the bar of the
Reviews list follows a pin made elsewhere and a pins file it cannot read; and in the feed a review whose product is
gone stays a row, as the Product filter counts it under no product."""

from urllib.parse import quote, urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import listcases as cases
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

expect.set_options(timeout=10_000)

CLI = "src/coduck/cli.py"
CORE = "Core issues"
PAUSED = "Paused work"
GROUPS = "[data-cd=menu-project-group]"
UNREADABLE = '{"format": 2, "projects": [], "views": [{"name": "Page reviews", "page": "inbox", "query": "label=page"}]}'


def settled(tab) -> None:
    """Gives the page a few turns to act on what it was last answered."""
    tab.evaluate("() => new Promise((done) => setTimeout(done, 300))")


def test_a_folders_answer_for_a_head_the_branch_left_is_never_drawn(repo, coduck, note, server, tab):
    name, worktree = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    rp.expect_rows(tab, rp.TREE_ON)
    reads = rp.tree_reads(tab, name)
    old = pf.hold(tab, rp.is_tree_read(name, "tests"))
    rp.tree_dir(tab, "tests/").click()
    expect(rp.tree(tab).locator(cd("tree-loading"))).to_be_visible()
    rp.watch_drawn(tab, "[data-cd=tree-file]", "path")

    g.commit_on_main(repo, {"tests/test_cli.py": None}, "Drop a test")
    moved = g.rebase(worktree)

    expect(rp.tree_file(tab, "tests/test_review.py")).to_be_visible()
    assert ("tests", moved) in reads
    with tab.expect_request_finished(lambda request: rp.is_tree_read(name, "tests")(request.method, request.url) and moved not in request.url):
        old.release()
    settled(tab)

    expect(rp.tree_file(tab, "tests/test_review.py")).to_be_visible()
    shown = rp.drawn(tab)
    assert any("tests/test_review.py" in paths for paths in shown)
    assert all("tests/test_cli.py" not in paths for paths in shown)


def test_a_double_click_on_a_control_that_unpins_a_view_unpins_it_once(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", CORE, "label=core")
    pf.pin_view(server, "issues", PAUSED, "q=pause")
    tab.goto(server.url("/issues?label=core"))
    pin = pf.view_pin(tab)
    expect(pin).to_have_text("Pinned")
    unpins = pf.hold(tab, lambda method, url: method == "DELETE" and "/api/pins/views/" in url, count=2)

    pin.dblclick()

    rp.pumped(tab, lambda: unpins.seen >= 1, what="the unpin sent")
    settled(tab)
    assert unpins.seen == 1
    unpins.release()
    expect(pf.toast(tab)).to_have_text(f"Unpinned the view {CORE}.")
    expect(pin).to_have_text("Pin this view")

    unpins = pf.hold(tab, lambda method, url: method == "DELETE" and "/api/pins/views/" in url, count=2)
    pf.feed_view(pf.open_feed(tab), PAUSED).locator(cd("view-unpin")).dblclick()

    rp.pumped(tab, lambda: unpins.seen >= 1, what="the unpin sent")
    settled(tab)
    assert unpins.seen == 1
    unpins.release()
    expect(pf.toast(tab)).to_have_text(f"Unpinned the view {PAUSED}.")
    assert pf.views_of(server) == []


def test_the_reviews_bar_follows_a_pin_made_elsewhere_and_a_pins_file_it_cannot_read(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page")
    pin = pf.view_pin(tab, "reviews")
    tab.goto(server.url("/reviews?label=page"))
    rp.expect_shown(rp.section(tab, "rest"), [first])
    expect(pin).to_have_text("Pin this view")

    pf.pin_view(server, "reviews", "Page reviews", "label=page")

    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("data-name", "Page reviews")

    path = pf.pins_path(isolated)
    path.write_text(UNREADABLE)

    expect(pin).to_be_disabled()
    expect(pin).to_have_text("Pin this view")
    expect(pin).to_have_attribute("title", f"the pins file {path} holds what this version cannot read; move it away")
    rp.expect_shown(rp.section(tab, "rest"), [first])


def test_a_review_whose_product_is_gone_stays_a_row_of_the_feed(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    gone = [rp.branch_review(repo, coduck, note, branch, f"Add {branch}")[0] for branch in ("first", "second")]
    kept = [rp.branch_review(repo, coduck, note, branch, f"Add {branch}", "-p", rp.SERVER_PRODUCT)[0] for branch in ("server-one", "server-two")]
    sf.hand_commit(sf.state_path(isolated), {f"products/{rp.PRODUCT}.md": None})
    tab.goto(server.url("/reviews"))
    rp.expect_shown(rp.section(tab, "rest"), [*gone, *kept])

    panel = pf.open_feed(tab)

    groups = panel.locator(cd("menu-group", group="open")).locator(GROUPS)
    expect(groups).to_have_count(1)
    expect(groups).to_have_attribute("data-product", rp.SERVER_PRODUCT)
    expect(groups.locator(cd("menu-project-heading"))).to_have_text("CoDuck's server")
    assert sorted(groups.locator(cd("menu-row")).evaluate_all("(found) => found.map((el) => el.dataset.name)")) == sorted(kept)
    for name in gone:
        row = panel.locator(cd("menu-row", name=name))
        expect(row).to_be_visible()
        assert row.evaluate(f"(el) => !el.closest('{GROUPS}')")


def reads_of(tab, path: str, query: str = "") -> list[str]:
    """Every GET of the path the page sends from now on, of those whose query holds the text given."""
    found: list[str] = []
    tab.on("request", lambda request: found.append(request.url) if request.method == "GET" and urlsplit(request.url).path == path and query in urlsplit(request.url).query else None)
    return found


def two_polls(tab, name: str) -> None:
    """Waits until the review's poll has asked for its version twice more."""
    polls = reads_of(tab, f"/api/reviews/{name}/version")
    rp.pumped(tab, lambda: len(polls) >= 2, what="two more polls of the review")


def opened_cli(repo, coduck, note, server, tab) -> tuple[str, object]:
    name, worktree = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    rp.tree_file(tab, CLI).click()
    expect(rp.card(tab, CLI).locator(".card-head")).to_be_visible()
    return name, worktree


def test_a_tree_card_waits_unread_while_the_span_is_gone_and_comes_back_with_it(repo, coduck, note, server, tab):
    name, _ = opened_cli(repo, coduck, note, server, tab)
    files = reads_of(tab, f"/api/reviews/{name}/file", quote(CLI, safe=""))
    reviews = reads_of(tab, f"/api/reviews/{name}")
    g.create_branch(repo.root, "to-delete", "main")
    server.post(f"/api/reviews/{name}/base", {"base": "to-delete"}).expect_ok()
    g.delete_branch(repo.root, "to-delete")

    expect(tab.locator(cd("no-span"))).to_contain_text("No changes to show")
    expect(rp.card(tab, CLI)).to_have_count(0)
    expect(tab.locator(cd("no-changes"))).to_have_count(0)
    before = (len(files), len(reviews))
    two_polls(tab, name)
    assert (len(files), len(reviews)) == before

    server.post(f"/api/reviews/{name}/base", {"base": "main"}).expect_ok()

    expect(rp.card(tab, CLI).locator(".card-head")).to_be_visible()
    expect(tab.locator(cd("no-span"))).to_have_count(0)


def test_a_tree_card_waits_unread_while_the_clone_is_missing(repo, coduck, note, server, tab, tmp_path):
    name, _ = opened_cli(repo, coduck, note, server, tab)
    files = reads_of(tab, f"/api/reviews/{name}/file", quote(CLI, safe=""))

    rp.move_away(repo, tmp_path)

    expect(tab.locator(cd("no-span"))).to_contain_text("while the clone is missing")
    expect(rp.card(tab, CLI)).to_have_count(0)
    expect(tab.locator(cd("no-changes"))).to_have_count(0)
    two_polls(tab, name)
    assert files == []


def test_a_failed_top_of_the_tree_is_read_again_when_all_files_is_turned_on_again(repo, coduck, note, server, tab):
    name, _ = rp.tree_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    reads = rp.tree_reads(tab, name)
    pf.fail(tab, rp.is_tree_read(name, ""), status=500, error="a git call failed")
    failure = rp.tree(tab).locator(cd("tree-failed"))
    rp.all_files(tab).click()
    expect(failure).to_have_text("The folder did not load: a git call failed")
    two_polls(tab, name)
    assert len(reads) == 1

    rp.all_files(tab).click()
    rp.all_files_on(tab)

    rp.expect_rows(tab, rp.TREE_ON)
    expect(failure).to_have_count(0)
    assert [folder for folder, _ in reads].count("") == 2


def test_an_unpin_ends_when_the_page_shows_it(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", CORE, "state=closed")
    pf.pin_view(server, "issues", PAUSED, "q=pause")
    tab.goto(server.url("/issues?state=closed"))
    pin = pf.view_pin(tab)
    expect(pin).to_have_text("Pinned")
    deletes: list[str] = []
    tab.on("request", lambda request: deletes.append(request.url) if request.method == "DELETE" else None)
    reread = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/pins/views", count=20)

    pin.click()
    pf.until(lambda: tab.evaluate("true") and pf.views_of(server) == [{"name": PAUSED, "page": "issues", "query": "q=pause"}], what="the unpin answered")
    pin.click()
    settled(tab)

    assert len(deletes) == 1
    reread.release()
    expect(pf.toast(tab)).to_have_text(f"Unpinned the view {CORE}.")
    expect(pin).to_have_text("Pin this view")

    panel = pf.open_feed(tab)
    reread = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/pins/views", count=20)
    unpin = pf.feed_view(panel, PAUSED).locator(cd("view-unpin"))
    unpin.click()
    pf.until(lambda: tab.evaluate("true") and pf.views_of(server) == [], what="the second unpin answered")
    unpin.click()
    settled(tab)

    assert len(deletes) == 2
    reread.release()
    expect(pf.toast(tab)).to_have_text(f"Unpinned the view {PAUSED}.")
