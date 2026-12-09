"""Rules 460 to 464 and 481 in the page, from 1.5.0: wherever a review's state stands, so does how the code here stands
to the head that state reads. The first line of an open review holds, after the state's pill, a mark that says the
relation of the branch here to the recorded head, or of the remote branch where that keeps an approval from being
made, with its sentence as its title, and gives way after the word Comments; a finished review has none. The branch
line says the same in a sentence that names the commits, with Record this head where the branch here parted from the
recorded head, which records it over the span the page showed and is refused where another head was recorded
meanwhile. Approve and Done say why they are refused before they are tried, and follow every read. The lists mark a
review whose code here is not the recorded head in the pill of its state. An approval refused because the review
changed keeps its dialog and reads the review again, and Post all says Sending until the review is drawn (rule 488).
Driven through the data-cd hooks."""

import re

import pytest
from playwright.sync_api import Page, expect

import gitfixtures as g
import landingcases as lc
import pagefixtures as pf
import relationpage as rel
import reviewpage as rp
import statefixtures as sf
import storedfixtures as st
import syncfixtures as sync
from pagefixtures import cd

RELATIONS = ["ahead", "behind", "diverged", "none"]
RECORD_TITLE = "Record the branch's head here as the review's head: the review then reads it, which ends an approval of another head"
CONVERSATION = '[data-cd=thread][data-thread="conversation"]'
# The width of n characters of the element's own font, which is what nch means.
CH = """(el, n) => {
  const probe = document.createElement("span");
  probe.style.cssText = `display: inline-block; width: ${n}ch`;
  el.append(probe);
  const width = probe.getBoundingClientRect().width;
  probe.remove();
  return width;
}"""
FOLLOWS = "([first, then]) => Boolean(first.compareDocumentPosition(then) & Node.DOCUMENT_POSITION_FOLLOWING)"


def head_path(name: str) -> str:
    return f"/api/reviews/{name}/head"


def summaries(isolated, name: str) -> list[str]:
    """The summaries of the verdicts the review's conversation holds."""
    return [event["summary"] for event in rp.kept(isolated, name).threads.get("conversation", []) if event["type"] == "verdict" and "summary" in event]


def expect_shown_words(locator, words: str) -> None:
    pf.until(lambda: rel.shown_words(locator) == words, what=f"the words {words!r} shown")


# ==== rule 460: the mark in the first line


@pytest.mark.parametrize("case", RELATIONS)
def test_the_first_line_marks_a_branch_here_that_is_not_the_recorded_head(case, repo, coduck, note, start_server, isolated, tab):
    server = rel.started(case, start_server)
    review = rel.arranged(case, repo, coduck, note, server, isolated)
    view = server.review(review.name)
    assert (view["relation"], view["branch"]["relation"]) == (case, "ahead")
    mark, pill = rel.mark(tab), rp.state_pill(tab)

    tab.goto(rp.address(server, review.name))

    expect(mark).to_have_attribute("data-relation", case)
    expect(mark).to_have_attribute("data-branch", "ahead")
    expect(mark).to_have_attribute("title", rel.sentence_of(case, review.shown, review.recorded))
    expect_shown_words(mark, rel.WORDS[case])
    expect(mark).to_have_count(1)
    expect(pill.locator(cd("relation-mark"))).to_have_count(0)
    state, placed, title = rp.box(pill), rp.box(mark), rp.box(rp.head(tab).locator(cd("top-title")))
    assert state["x"] + state["width"] <= placed["x"] + 0.5 and placed["x"] + placed["width"] <= title["x"] + 0.5
    assert max(state["y"], placed["y"], title["y"]) < min(b["y"] + b["height"] for b in (state, placed, title))


@pytest.mark.parametrize("relation", [2, 4])
def test_the_first_line_marks_a_remote_branch_that_is_ahead_or_parted(relation, repo, coduck, note, server, tab):
    branch, words = {2: ("behind", lc.BEHIND_WORDS), 4: ("diverged", lc.DIVERGED_WORDS)}[relation]
    sync.tracking(repo)
    name = rp.opened(coduck, repo.worktree, note)
    rel.remote_branch_at(repo.root, g.head(repo.worktree), relation)
    view = server.review(name)
    assert (view["relation"], view["branch"], view["refusals"]["approve"]) == ("same", {"relation": branch, "remote": f"origin/{g.BRANCH}"}, words)
    mark = rel.mark(tab)

    tab.goto(rp.address(server, name))

    expect(mark).to_have_attribute("data-relation", "same")
    expect(mark).to_have_attribute("data-branch", branch)
    expect(mark).to_have_attribute("title", rel.refusal(words))
    expect_shown_words(mark, rel.BRANCH_WORDS[branch])


@pytest.mark.parametrize("pushed", [True, False], ids=["remote-branch-holds-it", "no-remote-branch"])
def test_a_review_whose_code_here_is_the_recorded_head_shows_no_mark(pushed, repo, coduck, note, server, tab):
    if pushed:
        sync.tracking(repo)
    name = rp.opened(coduck, repo.worktree, note)
    # Rewritten, which no turn of the sync records, so that the mark shows before the head is recorded.
    rebased = g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file")
    if pushed:
        g.pushed(repo.worktree)
    mark = rel.mark(tab)
    tab.goto(rp.address(server, name))
    expect(mark).to_have_attribute("data-relation", "diverged")
    expect(rel.sentence(tab)).to_have_count(1)

    st.record_head(server, name).expect_ok()

    expect(rel.mark(tab)).to_have_count(0)
    view = server.review(name)
    assert (view["relation"], view["recorded"]["head"], view["branch"]["relation"]) == ("same", rebased, "same" if pushed else "ahead")
    expect(rel.sentence(tab)).to_have_count(0)
    expect(rel.record_button(tab)).to_have_count(0)
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "needs-input")


def test_a_finished_review_shows_no_mark(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file")
    mark = rel.mark(tab)
    tab.goto(rp.address(server, name))
    expect(mark).to_have_attribute("data-relation", "diverged")

    server.done(name).expect_ok()

    expect(rp.state_pill(tab)).to_have_attribute("data-state", "done")
    expect(mark).to_have_count(0)
    expect(rel.sentence(tab)).to_have_count(0)
    expect(rel.record_button(tab)).to_have_count(0)

    tab.reload()

    expect(rp.state_pill(tab)).to_have_attribute("data-state", "done")
    expect(mark).to_have_count(0)


# A review whose first line, at 900 wide, has room for its title at 12 characters beside the mark's icon but not
# beside its words: a branch name of 14 characters, its id, and an approval, whose pill is as wide as any.
NARROW_BRANCH = "relation-marks"
NARROW_TITLE = "Mark how the code here stands to the head the state of the review reads"


def test_the_mark_gives_way_after_comments_and_before_the_title(repo, coduck, note, server, tab):
    worktree = g.branch_worktree(repo, NARROW_BRANCH, {"marks.txt": "marks\n"}, "Add the marks")
    name = rp.opened(coduck, worktree, note, f"# {NARROW_TITLE}\n\nWhat the branch does, in a sentence.\n")
    first = g.head(worktree)
    server.post_all(name, "approve").expect_ok()
    rebased = g.replace_last_commit(worktree, {"extra.txt": "extra\n"}, "Add a file")
    said = rel.sentence_of("diverged", rebased, first)
    bar, mark = rp.head(tab), rel.mark(tab)
    title, comments = bar.locator(cd("top-title")), bar.locator(cd("mode")).get_by_text("Comments", exact=True)
    tab.goto(rp.address(server, name))
    expect(mark).to_have_attribute("data-relation", "diverged")
    expect_shown_words(mark, "Not the recorded head")
    expect(comments).to_be_visible()

    tab.set_viewport_size({"width": 900, "height": 900})

    expect_shown_words(mark, "")
    expect(mark).to_be_visible()
    assert rp.box(mark)["width"] > 0
    expect(mark).to_have_attribute("title", re.compile(re.escape("Not the recorded head")))
    expect(mark).to_have_attribute("title", re.compile(re.escape(said)))
    expect(comments).to_be_hidden()
    floor = title.evaluate(f"(el) => Math.min(({CH})(el, 12), el.scrollWidth)")
    assert rp.box(title)["width"] >= floor - 0.5, "the title gave way before the mark's words"
    expect(title).to_have_attribute("title", NARROW_TITLE)

    tab.set_viewport_size({"width": 1400, "height": 900})

    expect_shown_words(mark, "Not the recorded head")
    expect(mark).to_have_attribute("title", said)
    expect(comments).to_be_visible()


# ==== rule 461: the branch line


@pytest.mark.parametrize("case", [*RELATIONS, "unrecorded"])
def test_the_branch_line_says_how_the_branch_here_stands_to_the_recorded_head(case, repo, coduck, note, start_server, isolated, tab):
    server = rel.started(case, start_server)
    review = rel.arranged(case, repo, coduck, note, server, isolated)
    relation = "none" if case == "unrecorded" else case
    assert (server.review(review.name)["relation"], server.review(review.name)["recorded"]["head"]) == (relation, review.recorded)
    said, line = rel.sentence(tab), rp.facts(tab).locator(cd("review-branch"))

    tab.goto(rp.address(server, review.name))

    expect(said).to_have_attribute("data-relation", relation)
    expect(said).to_contain_text(rel.sentence_of(case, review.shown, review.recorded))
    expect(line).to_contain_text(re.compile(rf"{rel.LOST if case == 'none' else g.BRANCH}\s*into\s*main"))
    assert tab.evaluate(FOLLOWS, [line.locator(cd("base")).element_handle(), said.element_handle()]), "the sentence stands before the base"
    expect(rel.mark(tab)).to_have_attribute("data-relation", relation)


def test_the_branch_line_gives_the_refusal_when_the_remote_branch_is_ahead(repo, coduck, note, server, tab):
    sync.tracking(repo)
    name = rp.opened(coduck, repo.worktree, note)
    rel.remote_branch_at(repo.root, g.head(repo.worktree), 2)
    assert server.review(name)["refusals"]["approve"] == lc.BEHIND_WORDS

    tab.goto(rp.address(server, name))

    expect(rel.sentence(tab)).to_contain_text(rel.refusal(lc.BEHIND_WORDS))
    expect(rel.record_button(tab)).to_have_count(0)


# ==== rule 462: Record this head


def test_record_this_head_records_a_rebased_head_and_ends_the_approval(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    server.post_all(name, "approve").expect_ok()
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    rebased = g.rebase(repo.worktree)
    start = g.merge_base(repo.root, "main", g.BRANCH)
    view = server.review(name)
    assert (view["status"], view["relation"]) == ("approved", "diverged")
    sent, seen = rel.sent(tab, "POST", "/head"), rel.exchanges(tab)
    button = rel.record_button(tab)
    tab.goto(rp.address(server, name))
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "approved")
    expect(button).to_have_text("Record this head")
    expect(button).to_have_attribute("title", RECORD_TITLE)
    expect(rel.sentence(tab).locator(cd("record-head"))).to_have_count(1)

    button.click()

    expect(rp.say(tab, f"The review reads {rel.short(rebased)} now.")).to_be_visible()
    expect(rel.mark(tab)).to_have_count(0)
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "needs-input")
    record = rp.kept(isolated, name).review
    assert (record["head"], record["mergeBase"]) == (rebased, start)
    assert sent == [{"over": st.head_over(view)}]
    answered = seen.index(("answered", "POST", head_path(name)))
    assert ("asked", "GET", f"/api/reviews/{name}") in seen[answered:]
    assert server.review(name)["status"] == "needs-input"


def test_record_this_head_is_refused_when_another_head_was_recorded_meanwhile(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    rebased = g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file")
    elsewhere: list[str] = []

    def meanwhile(route) -> None:
        # Another head recorded between the page's read and its request, as another machine records one, and the
        # branch here back where the page read it.
        if route.request.method == "POST" and not elsewhere:
            elsewhere.append(g.replace_last_commit(repo.worktree, {"extra.txt": "more\n"}, "Add more"))
            st.record_head(server, name).expect_ok()
            g.git(repo.worktree, "reset", "-q", sync.LONG + "hard", rebased)
        route.fallback()

    tab.route(lambda url: url.endswith(head_path(name)), meanwhile)
    seen = rel.exchanges(tab)
    tab.goto(rp.address(server, name))
    expect(rel.record_button(tab)).to_be_visible()

    rel.record_button(tab).click()

    expect(rp.say(tab, lc.HEAD_MOVED.replace(lc.NAME, name))).to_be_visible()
    (other,) = elsewhere
    expect(rel.sentence(tab)).to_contain_text(rel.sentence_of("diverged", rebased, other))
    assert rp.kept(isolated, name).review["head"] == other
    answered = seen.index(("answered", "POST", head_path(name)))
    assert ("asked", "GET", f"/api/reviews/{name}") in seen[answered:]
    expect(rel.record_button(tab)).to_be_visible()


def test_record_this_head_shows_only_where_the_branch_here_parted_from_the_recorded_head(repo, coduck, note, start_server, tab):
    server = rel.quiet(start_server)
    name = rp.opened(coduck, repo.worktree, note)
    lost, _ = rel.lost_review(repo, coduck, note)
    mark, button = rel.mark(tab), rel.record_button(tab)
    tab.goto(rp.address(server, name))
    expect(rp.head(tab).locator(cd("top-title"))).to_have_text(g.TITLE)
    expect(mark).to_have_count(0)
    expect(button).to_have_count(0)

    later = g.commit_files(repo.worktree, rel.FIFTH, "Add a fifth note")

    expect(mark).to_have_attribute("data-relation", "ahead", timeout=15_000)
    expect(button).to_have_count(0)

    st.record_head(server, name).expect_ok()
    g.drop_last_commit(repo.worktree)

    expect(mark).to_have_attribute("data-relation", "behind", timeout=15_000)
    expect(button).to_have_count(0)
    assert server.review(name)["recorded"]["head"] == later

    g.commit_files(repo.worktree, rel.OTHER_FIFTH, "Add another note")

    expect(mark).to_have_attribute("data-relation", "diverged", timeout=15_000)
    expect(button).to_have_count(1)

    tab.goto(rp.address(server, lost))

    expect(mark).to_have_attribute("data-relation", "none")
    expect(button).to_have_count(0)


# ==== rule 463: Approve and Done say why they are refused


# Each case of a refused approval: the branch relation the clone's record of the remote branch is set to, none for a
# branch here rewritten past the recorded head, and the words of rule 373.
APPROVALS = {
    "remote-branch-ahead": (2, lc.BEHIND_WORDS),
    "remote-branch-parted": (4, lc.DIVERGED_WORDS),
    "another-head-here": (None, lc.OTHER_HEAD_WORDS),
}


@pytest.mark.parametrize("case", sorted(APPROVALS))
def test_approve_says_why_it_is_refused_before_it_is_tried(case, repo, coduck, note, server, isolated, tab):
    relation, words = APPROVALS[case]
    if relation is not None:
        sync.tracking(repo)
    name = rp.opened(coduck, repo.worktree, note)
    if relation is None:
        g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file")
    else:
        rel.remote_branch_at(repo.root, g.head(repo.worktree), relation)
    assert server.review(name)["refusals"]["approve"] == words
    posted = rel.sent(tab, "POST", "/post")
    tab.goto(rp.address(server, name))
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "needs-input")
    dialog = rel.open_post(tab)
    approve, comment = rel.verdict(tab, "approve"), rel.verdict(tab, "comment")
    refused = dialog.locator(cd("verdict-refused"))

    expect(approve).to_have_attribute("aria-disabled", "true")
    expect(refused).to_contain_text(rel.refusal(words))
    assert rp.box(refused)["y"] >= rp.box(approve)["y"] + rp.box(approve)["height"] - 0.5, "the words stand above the verdicts"

    approve.click(force=True)

    expect(approve).to_have_attribute("aria-checked", "false")
    expect(comment).to_have_attribute("aria-checked", "true")
    expect(dialog.locator(cd("post-confirm"))).to_have_text("Post review")

    rel.summary(tab).fill("Fetch the branch first.")
    dialog.locator(cd("post-confirm")).click()

    expect(dialog).to_have_count(0)
    rp.pumped(tab, lambda: summaries(isolated, name) == ["Fetch the branch first."], what="the summary posted with Comment")
    assert [body["verdict"] for body in posted] == ["comment"]
    assert server.review(name)["status"] == "needs-input"


def test_done_says_why_it_is_refused(repo, coduck, note, server, isolated, tab):
    sync.tracking(repo)
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    g.pushed(repo.worktree)
    finish = tab.locator(cd("finish"))
    done = finish.locator(cd("done"))
    dialog = tab.locator('[role=dialog][aria-label="Mark the review done"]')
    confirm = dialog.locator(cd("done-confirm"))
    tab.goto(rp.address(server, name))
    expect(done).to_be_enabled()
    expect(tab.locator(cd("done-refused"))).to_have_count(0)
    done.click()
    expect(confirm).to_be_enabled()

    later = rel.remote_branch_at(repo.root, head, 2)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Pushed one more commit from another clone."))

    assert server.review(name)["refusals"]["done"] == lc.DONE_BEHIND_WORDS
    expect(rp.conversation(tab)).to_contain_text("Pushed one more commit from another clone.")
    expect(confirm).to_be_disabled()
    expect(dialog.locator(cd("done-refused"))).to_contain_text(rel.refusal(lc.DONE_BEHIND_WORDS))
    expect(done).to_be_disabled()
    expect(finish.locator(cd("done-refused"))).to_contain_text(rel.refusal(lc.DONE_BEHIND_WORDS))

    # The reader fetches the branch: the branch here comes to the remote branch's commit.
    g.git(repo.worktree, "merge", "-q", sync.LONG + "ff-only", f"origin/{g.BRANCH}")

    expect(confirm).to_be_enabled(timeout=15_000)
    expect(dialog.locator(cd("done-refused"))).to_have_count(0)
    assert server.review(name)["refusals"]["done"] is None
    assert g.head(repo.worktree) == later

    confirm.click()

    expect(rp.state_pill(tab)).to_have_attribute("data-state", "done")
    assert rp.kept(isolated, name).review["state"] == "done"


# ==== rule 464: the lists


ISSUE = "3-mark-the-reviews"
PROJECT = "2-the-relation"


def listed(state: pf.State, names: list[str]) -> None:
    """Adds an issue and a project that name the reviews given."""
    state.commit({f"issues/{ISSUE}.md": sf.issue("Mark the reviews whose code is elsewhere", state="todo", reviews=names), f"projects/{PROJECT}.md": sf.project("The relation", reviews=names)})


def places(page: Page, server):
    """Each list that draws a review's state, with a way to open it and the row of a review in it: the Reviews list,
    the feed, Home, an issue's Reviews and a project's tab Reviews."""

    def feed() -> None:
        page.goto(server.url("/reviews"))
        pf.app_bar(page).locator(cd("menu")).click()

    return {
        "reviews": (lambda: page.goto(server.url("/reviews")), lambda n: rp.row(page, n)),
        "feed": (feed, lambda n: page.locator(cd("menu-panel")).locator(cd("menu-row", review=n))),
        "home": (lambda: page.goto(server.url("/")), lambda n: page.locator(cd("review-line", name=n))),
        "issue": (lambda: page.goto(server.url(f"/issues/{ISSUE}")), lambda n: page.locator(cd("side", side="reviews")).locator(cd("side-row", name=n))),
        "project": (lambda: page.goto(server.url(f"/projects/{PROJECT}?tab=reviews")), lambda n: page.locator(cd("review-row", name=n))),
    }


def test_the_lists_mark_a_review_whose_code_here_is_not_the_recorded_head(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    parted = rp.opened(coduck, repo.worktree, note)
    behind, worktree = rp.branch_review(repo, coduck, note, "behind-here", "Read the review behind")
    g.commit_files(worktree, {"behind-here.txt": "Read the review behind\nOne more line.\n"}, "Add a line")
    sync.head_first(server, behind)
    for name in (parted, behind):
        server.post_all(name, "approve").expect_ok()
    # Moved so that no turn of the sync records them: one rewritten, one taken back a commit.
    g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file")
    g.drop_last_commit(worktree)
    listed(state, [parted, behind])
    marks = {parted: ("diverged", "not the recorded head"), behind: ("behind", "behind the recorded head")}
    assert {n: (server.entry(n)["status"], server.entry(n)["relation"]) for n in marks} == {n: ("approved", relation) for n, (relation, _) in marks.items()}

    for where, (go, row) in places(tab, server).items():
        go()

        for name, (relation, words) in marks.items():
            shown = rel.relation_marks(row(name))
            expect(shown, f"the mark of {name} in {where}").to_have_attribute("data-relation", relation)
            expect(shown, f"the words of {name} in {where}").to_contain_text(words)
            expect(row(name).locator(cd("review-state")), f"the state of {name} in {where}").to_contain_text("Approved")


def test_a_list_marks_nothing_where_the_code_here_is_the_recorded_head(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    sync.tracking(repo)
    remote_ahead = rp.opened(coduck, repo.worktree, note)
    same, _ = rp.branch_review(repo, coduck, note, "same-here", "Read the review as recorded")
    parted, worktree = rp.branch_review(repo, coduck, note, "parted-here", "Read the review that parted")
    for name in (remote_ahead, same, parted):
        server.post_all(name, "approve").expect_ok()
    rel.remote_branch_at(repo.root, g.head(repo.worktree), 2)
    g.replace_last_commit(worktree, {"extra.txt": "extra\n"}, "Add a file")
    listed(state, [remote_ahead, same, parted])
    assert [server.entry(n)["relation"] for n in (remote_ahead, same, parted)] == ["same", "same", "diverged"]
    assert server.review(remote_ahead)["branch"]["relation"] == "behind"

    for where, (go, row) in places(tab, server).items():
        go()

        expect(rel.relation_marks(row(parted)), f"the mark of {parted} in {where}").to_have_attribute("data-relation", "diverged")
        for name in (remote_ahead, same):
            expect(row(name).locator(cd("review-state")), f"the state of {name} in {where}").to_contain_text("Approved")
            expect(rel.relation_marks(row(name)), f"a mark of {name} in {where}").to_have_count(0)


# ==== rule 481: an approval refused because the review changed


def test_an_approval_refused_because_the_review_changed_keeps_the_dialog_and_reads_again(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    changed = g.DESCRIPTION + "\nThe guide also gains an index.\n"
    told: list[bool] = []

    def meanwhile(route) -> None:
        # The author changes the description between the page's read and its approval.
        if route.request.method == "POST" and not told:
            told.append(True)
            coduck.ok(repo.worktree, "review", "text", note(changed))
        route.fallback()

    tab.route(lambda url: url.endswith(f"/api/reviews/{name}/post"), meanwhile)
    seen = rel.exchanges(tab)
    tab.goto(rp.address(server, name))
    expect(rel.drawn_description(tab)).not_to_contain_text("an index")
    dialog = rel.open_post(tab)
    rel.verdict(tab, "approve").click()

    dialog.locator(cd("post-confirm")).click()

    expect(dialog.locator(cd("post-error"))).to_contain_text(lc.CHANGED_SINCE.replace(lc.NAME, name))
    expect(dialog).to_be_visible()
    expect(rel.drawn_description(tab)).to_contain_text("The guide also gains an index.")
    answered = seen.index(("answered", "POST", f"/api/reviews/{name}/post"))
    assert ("asked", "GET", f"/api/reviews/{name}") in seen[answered:]
    assert server.review(name)["status"] == "needs-input"

    if rel.verdict(tab, "approve").get_attribute("aria-checked") != "true":
        rel.verdict(tab, "approve").click()
    dialog.locator(cd("post-confirm")).click()

    expect(dialog).to_have_count(0)
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "approved")
    assert server.review(name)["status"] == "approved"


# ==== rule 488: Post all says Sending until the review is drawn


def test_post_all_says_sending_until_the_review_is_drawn(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    words = "Read it once more after the guide."
    tab.goto(rp.address(server, name))
    dialog = rel.open_post(tab)
    rel.summary(tab).fill(words)
    confirm = dialog.locator(cd("post-confirm"))
    held = rp.held(tab, "POST", f"/api/reviews/{name}/post")
    rel.watch_toast(tab, CONVERSATION, words)

    confirm.click()
    rp.pumped(tab, lambda: held.seen >= 1, what="the post sent")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply while the post goes."))
    tab.wait_for_timeout(2000)

    expect(confirm).to_have_text("Sending")
    expect(confirm).to_be_disabled()
    assert rel.sending(dialog, "composer", "post-confirm"), "nothing of the dialog says it is sending"
    expect(rel.summary(tab)).to_be_editable()

    held.release()

    expect(dialog).to_have_count(0)
    expect(rp.conversation(tab)).to_contain_text(words)
    expect(rp.say(tab, "Review posted.")).to_be_visible()
    assert summaries(isolated, name) == [words]
    said = rel.toasts(tab)
    assert said and all(drawn for _, drawn in said), f"the toast said its words before the summary was drawn: {said}"
