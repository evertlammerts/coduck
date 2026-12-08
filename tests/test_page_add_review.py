"""Rules 212 and 213: the list behind Add review, on an issue and on a project. The open reviews come first, the
newest latest activity at the top, then a line Finished and the finished ones, newest first; typing narrows both
parts by title, id, product and branch and keeps them; the panel shows a title of sixty characters whole at a window of 1400
pixels, and at a narrow window stays inside it, the title alone cut."""

import time

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
import storedfixtures as st
from pagefixtures import cd

expect.set_options(timeout=10_000)

ISSUE = "4-name-a-review"
PROJECT = "2-the-review-page"
FILES = {
    f"issues/{ISSUE}.md": sf.issue("Name a review from its issue", state="todo"),
    f"projects/{PROJECT}.md": sf.project("The review page"),
}
# Sixty characters, the title rule 213 shows whole at a window of 1400 pixels.
SIXTY = "Teach the parser to read the header that spans several lines"
PARTS = "(found) => found.map((el) => el.matches('[data-cd=pick-part]') ? `line ${el.dataset.part} ${el.textContent}` : el.dataset.value)"
FITS = """(el) => [...el.querySelectorAll('.tk-mi > *')].map((part) => [part.className.baseVal === undefined ? part.className : 'svg', part.scrollWidth <= part.clientWidth + 1])"""


def reviews(repo, coduck, note, server, isolated) -> dict[str, str]:
    """Three open reviews and two finished ones, each with a commit on its branch at an hour of its own from now, so
    that its latest activity is that hour: by name, open-a (1 hour), open-b (3, of CoDuck's server), open-c (2),
    done-a (4) and done-b (5). Answers the review of each key."""
    assert len(SIXTY) == 60
    rp.seeded(isolated, FILES)
    now = int(time.time())
    plan = [
        ("open-a", "Read the old tokens of 5 kinds again", 1, None, False),
        ("open-b", SIXTY, 3, rp.SERVER_PRODUCT, False),
        ("open-c", "Fold the long tables", 2, None, False),
        ("done-a", "Fold the old tables", 4, None, True),
        ("done-b", "Keep the tokens in one place", 5, None, True),
    ]
    made = {}
    for key, title, hours, product, finished in plan:
        name, worktree = rp.branch_review(repo, coduck, note, key, title, *(["-p", product] if product else []))
        g.commit_files(worktree, {f"{key}.later.txt": f"{title}, later\n"}, f"Change {key} later", when=now + hours * 3600)
        if finished:
            # Done keeps the span the review recorded, so the later commit is recorded first, rules 354 and 359.
            st.record_head(server, name).expect_ok()
            server.done(name).expect_ok()
        made[key] = name
    return made


def opened(tab, server):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    tab.locator(cd("side", side="reviews")).locator(cd("add-review")).click()
    picker = pf.menu(tab, "review")
    expect(picker).to_be_visible()
    return picker


def parts(picker) -> list[str]:
    return picker.locator(f"{cd('ck-choice')}, {cd('pick-part')}").evaluate_all(PARTS)


def expect_parts(picker, expected: list[str], timeout: float = 10) -> None:
    """Waits until the list holds these choices and lines, in this order."""
    deadline = time.monotonic() + timeout
    while (last := parts(picker)) != expected:
        if time.monotonic() > deadline:
            raise AssertionError(f"the list is {last}, not {expected}")
        time.sleep(0.05)


def test_open_reviews_come_first_then_a_line_and_the_finished_ones(repo, coduck, note, server, isolated, tab):
    r = reviews(repo, coduck, note, server, isolated)

    picker = opened(tab, server)

    expect_parts(picker, [r["open-b"], r["open-c"], r["open-a"], "line finished Finished", r["done-b"], r["done-a"]])

    tab.goto(server.url(f"/projects/{PROJECT}?tab=reviews"))
    tab.locator(cd("reviews-section", section="named")).locator(cd("add-review")).click()
    expect_parts(pf.menu(tab, "review"), [r["open-b"], r["open-c"], r["open-a"], "line finished Finished", r["done-b"], r["done-a"]])


def test_typing_narrows_both_parts_and_keeps_them(repo, coduck, note, server, isolated, tab):
    r = reviews(repo, coduck, note, server, isolated)
    picker = opened(tab, server)
    find = picker.locator(cd("ck-find"))

    find.fill("tables")
    expect_parts(picker, [r["open-c"], "line finished Finished", r["done-a"]])

    find.fill("tokens")
    expect_parts(picker, [r["open-a"], "line finished Finished", r["done-b"]])

    find.fill(r["done-a"].partition(":")[2])
    expect_parts(picker, ["line finished Finished", r["done-a"]])

    find.fill(r["done-b"].partition(":")[2])
    expect_parts(picker, ["line finished Finished", r["done-b"]])

    find.fill("server")
    expect_parts(picker, [r["open-b"]])

    find.fill("done-b")
    expect_parts(picker, ["line finished Finished", r["done-b"]])


def test_a_title_of_sixty_characters_shows_whole_at_1400_and_is_cut_alone_at_a_narrow_window(repo, coduck, note, server, isolated, tab):
    r = reviews(repo, coduck, note, server, isolated)
    tab.set_viewport_size({"width": 1400, "height": 900})
    picker = opened(tab, server)
    row = pf.choice(picker, r["open-b"])
    expect(row).to_be_visible()

    assert all(whole for _, whole in row.evaluate(FITS)), row.evaluate(FITS)
    assert picker.evaluate("(el) => el.getBoundingClientRect().right") <= 1400

    tab.set_viewport_size({"width": 520, "height": 900})
    picker = opened(tab, server)
    row = pf.choice(picker, r["open-b"])
    expect(row).to_be_visible()
    box = picker.evaluate("(el) => { const b = el.getBoundingClientRect(); return [b.left, b.right]; }")

    assert box[0] >= 0 and box[1] <= 520, box
    fits = dict(row.evaluate(FITS))
    assert fits["t"] is False, fits
    assert all(whole for cls, whole in fits.items() if cls != "t"), fits
