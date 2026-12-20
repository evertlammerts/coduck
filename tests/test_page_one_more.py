"""The page of 1.0.0 where its first tests missed: a thread on a file as a whole is drawn in one place, the read only
view of the file while that is open, so that a field opened in it takes the keys there; the words of an editor of a
drafted thread on a whole file that was posted elsewhere stay in a composer; the Reviews rows of an issue and the
picker of Add review follow how far a review is when only its branch moved; and the news of a listing asks no more
for an issue that is gone."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
import storedfixtures as st
from pagefixtures import cd

expect.set_options(timeout=10_000)

OTHER = "# Other\n\nA file the review does not change.\n"
FIELDS = """() => Array.from(document.querySelectorAll('textarea[data-key]'), (t) => ({key: t.dataset.key, value: t.value, inView: !!t.closest('[data-cd=blob]'), focused: document.activeElement === t}))"""


def fields(tab) -> list[dict]:
    return tab.evaluate(FIELDS)


def view_of_other(repo, coduck, note, server, tab, mode: str):
    """The review's Files changed in the mode given, with the read only view of other.md, a file the review does not
    change, opened from a link in a thread; answers the review's name and the view."""
    name = rp.opened(coduck, repo.worktree, note)
    rp.kept_on_both(repo, {"other.md": OTHER})
    server.new_thread(name, path="doc.md", side="new", lines=(21, 21), commit=g.head(repo.worktree), body="Compare [the other file](other.md).")
    tab.goto(rp.address(server, name))
    if mode == "direct":
        rp.direct(tab)
    rp.tab_button(tab, "files").click()
    tab.locator("a", has_text="the other file").first.click()
    view = tab.locator(cd("blob", path="other.md"))
    expect(view).to_be_visible()
    return name, view


def comment_in(view, tab, body: str) -> None:
    view.locator(cd("file-comment")).click()
    area = view.locator("textarea[data-key]")
    expect(area).to_be_focused()
    area.fill(body)
    tab.keyboard.press("Control+Enter")


def test_a_thread_begun_in_the_view_is_drawn_there_alone_and_a_reply_types_there(repo, coduck, note, server, tab):
    _, view = view_of_other(repo, coduck, note, server, tab, "direct")
    comment_in(view, tab, "On the whole other file.")
    posted = tab.locator(cd("thread")).filter(has_text="On the whole other file.")
    expect(view.locator(cd("thread")).filter(has_text="On the whole other file.")).to_have_count(1)
    expect(rp.card(tab, "other.md")).to_have_count(1)
    expect(posted).to_have_count(1)

    posted.locator("[data-act=open-reply]").click()
    tab.keyboard.type("my reply")

    replies = [f for f in fields(tab) if f["key"].startswith("reply:")]
    assert replies == [{"key": replies[0]["key"], "value": "my reply", "inView": True, "focused": True}], replies

    tab.locator("[data-cd=blob] [data-act=modal-close]").click()

    expect(rp.card(tab, "other.md").locator(cd("thread")).filter(has_text="On the whole other file.")).to_have_count(1)


def test_a_drafts_edit_in_the_view_opens_its_field_there(repo, coduck, note, server, tab):
    _, view = view_of_other(repo, coduck, note, server, tab, "scratch")
    comment_in(view, tab, "Drafted on the whole other file.")
    drafted = tab.locator(cd("draft")).filter(has_text="Drafted on the whole other file.")
    expect(view.locator(cd("draft"))).to_have_count(1)
    expect(drafted).to_have_count(1)

    drafted.locator("[data-act=draft-edit]").click()
    tab.keyboard.press(pf.END)
    tab.keyboard.type(" More.")

    editors = [f for f in fields(tab) if f["key"].startswith("draft:")]
    assert [(f["value"], f["inView"], f["focused"]) for f in editors] == [("Drafted on the whole other file. More.", True, True)], editors


def test_with_no_cards_the_view_draws_a_whole_thread_alone_and_a_reply_types_there(repo, coduck, note, server, tab, tmp_path):
    name = rp.opened(coduck, repo.worktree, note)
    tid = server.new_thread(name, path="doc.md", side="new", lines=None, commit=g.head(repo.worktree), body="See [the guide](doc.md) as a whole.")
    rp.move_away(repo, tmp_path)
    tab.goto(rp.address(server, name))
    rp.tab_button(tab, "files").click()
    thread = tab.locator(cd("thread", thread=tid))
    expect(thread).to_have_count(1)
    thread.locator("a", has_text="the guide").click()
    view = tab.locator(cd("blob", path="doc.md"))
    expect(view).to_be_visible()

    expect(view.locator(cd("thread", thread=tid))).to_have_count(1)
    expect(thread).to_have_count(1)

    thread.locator("[data-act=open-reply]").click()
    tab.keyboard.type("typed into the reply")

    assert [(f["value"], f["inView"], f["focused"]) for f in fields(tab) if f["key"].startswith("reply:")] == [("typed into the reply", True, True)]


def test_the_words_of_an_editor_of_a_whole_file_draft_posted_elsewhere_stay_at_the_top_of_its_card(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("doc.md", "new", None, g.head(repo.worktree)), body="Drafted on doc.md")
    tab.goto(rp.address(server, name))
    rp.tab_button(tab, "files").click()
    doc = rp.card(tab, "doc.md")
    draft = doc.locator(cd("draft")).first
    draft.locator("[data-act=draft-edit]").click()
    area = draft.locator("textarea[data-key]")
    area.press(pf.END)
    area.type(" and one more sentence")

    server.post_all(name, "comment").expect_ok()

    expect(doc.locator(cd("thread")).filter(has_text="Drafted on doc.md")).to_have_count(1)
    kept = doc.locator(cd("whole-items")).locator("textarea[data-key^='kept:']")
    expect(kept).to_have_value("Drafted on doc.md and one more sentence")
    assert rp.layout(doc)[1] == "composer"


ISSUE = "3-show-the-reviews"


def test_an_issues_reviews_and_the_review_picker_follow_a_push_to_a_branch(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated, {f"issues/{ISSUE}.md": sf.issue("Show the reviews", state="todo")})
    name = rp.opened(coduck, repo.worktree, note)
    other, worktree = rp.branch_review(repo, coduck, note, "server-rows", "Answer the rows from the server")
    state.commit({f"issues/{ISSUE}.md": sf.issue("Show the reviews", state="todo", reviews=[name])})
    for review in (name, other):
        server.post_all(review, "approve").expect_ok()
    tab.goto(server.url(f"/issues/{ISSUE}"))
    pill = tab.locator(cd("side", side="reviews")).locator(cd("side-row", name=name)).locator(cd("review-state"))
    expect(pill).to_have_attribute("data-state", "approved")

    g.commit_files(repo.worktree, {"later.txt": "a later commit\n"}, "A later commit")
    g.commit_files(worktree, {"later.txt": "a later commit\n"}, "A later commit")
    for review in (name, other):
        st.record_head(server, review).expect_ok()
    assert [server.entry(r)["status"] for r in (name, other)] == ["needs-input", "needs-input"]

    expect(pill).to_have_attribute("data-state", "needs-input")

    tab.locator(cd("add-review")).click()
    picker = pf.menu(tab, "review")
    expect(pf.choice(picker, other).locator(cd("review-state"))).to_have_attribute("data-state", "needs-input")


def test_the_first_listing_tells_an_issue_that_drew_its_reviews_before_it(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated, {f"issues/{ISSUE}.md": sf.issue("Show the reviews", state="todo")})
    name = rp.opened(coduck, repo.worktree, note)
    state.commit({f"issues/{ISSUE}.md": sf.issue("Show the reviews", state="todo", reviews=[name])})
    server.post_all(name, "approve").expect_ok()
    held = rp.held(tab, "GET", "/api/version")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    pill = tab.locator(cd("side", side="reviews")).locator(cd("side-row", name=name)).locator(cd("review-state"))
    expect(pill).to_have_attribute("data-state", "approved")
    rp.pumped(tab, lambda: held.seen >= 1, what="the first read of the listing's version held")

    g.commit_files(repo.worktree, {"later.txt": "a later commit\n"}, "A later commit")
    st.record_head(server, name).expect_ok()
    assert server.entry(name)["status"] == "needs-input"
    held.release()

    expect(pill).to_have_attribute("data-state", "needs-input")


def test_the_news_of_a_listing_asks_no_more_for_an_issue_that_is_gone(server, example_state, tab):
    gone = "19-move-the-cog"
    tab.goto(server.url(f"/issues/{gone}"))
    expect(tab.locator(cd("head", kind="issue", name=gone))).to_be_visible()
    asked: list[str] = []
    tab.on("request", lambda request: asked.append(request.url) if request.method == "GET" and urlsplit(request.url).path == f"/api/issues/{gone}" else None)
    listing = rp.held(tab, "GET", "/api/version")
    rp.pumped(tab, lambda: listing.seen >= 1, what="a read of the listing's version held")

    example_state.commit({f"issues/{gone}.md": None})
    expect(tab.locator(cd("not-found"))).to_be_visible()
    first = len(asked)
    listing.release()
    rp.pumped(tab, lambda: listing.seen >= 2, what="the poll of the listing after the one let go")
    tab.evaluate("() => new Promise((done) => setTimeout(done, 300))")

    assert len(asked) == first
