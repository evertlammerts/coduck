"""Rules 460 to 462, 464, 481 and 488 in the page, beyond the oracle: a branch here whose recorded head this machine
lacks reads as not the recorded head, with its own sentence and no Record this head, in the first line and in the
lists, and a branch here of a review that records no head yet reads as a head not recorded yet; Record this head
names the head the server recorded; and a Post all refused while it is read again lets no other Post all go until
that read is drawn, so that one summary is posted once."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import landingcases as lc
import pagefixtures as pf
import relationpage as rel
import reviewpage as rp
import storedfixtures as st
from pagefixtures import cd


def missing_head(repo, coduck, note, server) -> tuple[str, str, str]:
    """A review whose recorded head this machine lost while it keeps the branch, one commit behind it, so that the
    branch shows a diff beside a recorded head no clone of it holds. Answers its name, the branch's head and the
    recorded head."""
    name = rp.opened(coduck, repo.worktree, note)
    later = g.commit_files(repo.worktree, rel.FIFTH, "Add a fifth note")
    st.record_head(server, name).expect_ok()
    here = g.drop_last_commit(repo.worktree)
    g.prune_unreachable(repo.root)
    return name, here, later


def test_a_branch_here_whose_recorded_head_is_not_on_this_machine_is_not_the_recorded_head(repo, coduck, note, server, tab):
    name, here, later = missing_head(repo, coduck, note, server)
    view = server.review(name)
    assert (view["relation"], view["head"], view["recorded"]["head"]) == ("none", here, later)
    mark = rel.mark(tab)
    said = f"The branch here is at {here[:7]}. The recorded head {later[:7]} is not on this machine: fetch the branch to read what the review records."

    tab.goto(rp.address(server, name))

    expect(mark).to_have_attribute("data-relation", "none")
    pf.until(lambda: rel.shown_words(mark) == "Not the recorded head", what="the words of the mark")
    expect(mark).to_have_attribute("title", said)
    expect(rel.sentence(tab)).to_have_text(said)
    expect(rel.record_button(tab)).to_have_count(0)
    expect(rp.facts(tab)).not_to_contain_text("shows no changes")

    tab.goto(server.url("/reviews"))

    shown = rel.relation_marks(rp.row(tab, name))
    expect(shown).to_have_attribute("data-relation", "none")
    expect(shown).to_have_text("not the recorded head")


def test_a_branch_here_of_a_review_that_records_no_head_yet_is_a_head_not_recorded_yet(repo, coduck, note, start_server, isolated, tab):
    server = rel.started("unrecorded", start_server)
    review = rel.arranged("unrecorded", repo, coduck, note, server, isolated)
    view = server.review(review.name)
    assert (view["relation"], view["head"], view["recorded"]["head"]) == ("none", review.shown, None)
    mark = rel.mark(tab)

    tab.goto(rp.address(server, review.name))

    expect(mark).to_have_attribute("data-relation", "none")
    pf.until(lambda: rel.shown_words(mark) == "Head not recorded yet", what="the words of the mark")
    expect(rel.sentence(tab)).to_have_text(rel.sentence_of("unrecorded", review.shown, None))
    expect(rel.record_button(tab)).to_have_count(0)

    tab.goto(server.url("/reviews"))

    shown = rel.relation_marks(rp.row(tab, review.name))
    expect(shown).to_have_attribute("data-relation", "none")
    expect(shown).to_have_text("head not recorded yet")


def test_record_this_head_names_the_head_the_server_recorded(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file")
    held = rp.held(tab, "POST", f"/api/reviews/{name}/head")
    tab.goto(rp.address(server, name))
    rel.record_button(tab).click()
    rp.pumped(tab, lambda: held.seen >= 1, what="the head sent")

    moved = g.replace_last_commit(repo.worktree, {"extra.txt": "more\n"}, "Add more")
    held.release()

    expect(rp.say(tab, f"The review reads {moved[:7]} now.")).to_be_visible()
    assert server.review(name)["recorded"]["head"] == moved


def test_a_post_all_refused_lets_no_other_go_until_its_read_is_drawn(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    path = f"/api/reviews/{name}"
    told: list[bool] = []
    posts: list[str] = []

    def meanwhile(route) -> None:
        if route.request.method == "POST" and not told:
            told.append(True)
            coduck.ok(repo.worktree, "review", "text", note(g.DESCRIPTION + "\nThe guide also gains an index.\n"))
        route.fallback()

    tab.route(lambda url: url.endswith(f"{path}/post"), meanwhile)
    tab.on("request", lambda request: posts.append(request.url) if request.method == "POST" and request.url.endswith("/post") else None)
    held = pf.hold(tab, lambda method, url: bool(told) and method == "GET" and urlsplit(url).path == path)
    tab.goto(rp.address(server, name))
    dialog = rel.open_post(tab)
    rel.summary(tab).fill("Approved once.")
    rel.verdict(tab, "approve").click()
    confirm = dialog.locator(cd("post-confirm"))

    confirm.click()
    rp.pumped(tab, lambda: held.seen >= 1, what="the review read again after the refusal")
    rel.verdict(tab, "comment").click()
    rel.verdict(tab, "approve").click()

    expect(confirm).to_be_disabled()
    confirm.click(force=True)
    tab.wait_for_timeout(300)
    assert len(posts) == 1

    held.release()

    expect(dialog.locator(cd("post-error"))).to_contain_text(lc.CHANGED_SINCE.replace(lc.NAME, name))
    expect(confirm).to_be_enabled()
    confirm.click()
    confirm.click(force=True)

    expect(dialog).to_have_count(0)
    rp.pumped(tab, lambda: len([e for e in rp.kept(isolated, name).threads.get("conversation", []) if e["type"] == "verdict"]) == 1, what="the approval posted")
    tab.wait_for_timeout(500)
    assert len(posts) == 2
    assert [e.get("summary") for e in rp.kept(isolated, name).threads.get("conversation", []) if e["type"] == "verdict"] == ["Approved once."]
