"""Rules 370, 371 and 481 in the page: Post all with Approve sends the four values the page showed of the review, as
its view gave them, and a describe sends the description as it stood when its editor opened, so that a change made
meanwhile is merged and not overwritten."""

from playwright.sync_api import expect

import gitfixtures as g
import landingcases as lc
import reviewpage as rp
from conftest import showed_of
from pagefixtures import until

expect.set_options(timeout=10_000)


def sent(page, ending: str) -> list[dict]:
    """The bodies of the POST requests the page sends to an address that ends so, as they are sent."""
    found: list[dict] = []
    page.on("request", lambda request: found.append(request.post_data_json) if request.method == "POST" and request.url.endswith(ending) else None)
    return found


def test_approve_sends_the_four_values_the_page_showed(repo, coduck, server, note, tab):
    name = rp.opened(coduck, repo.worktree, note)
    server.act_ok(name, "direct", "reply", thread="conversation", body="One more look first.", needsInput=True)
    view = server.review(name)
    posted = sent(tab, "/post")
    tab.goto(server.url(f"/reviews/{name}"))

    tab.locator("[data-cd=post-all]").click()
    tab.locator("[data-cd=verdict][data-verdict=approve]").click()
    tab.locator("[data-cd=post-confirm]").click()

    until(lambda: server.review(name)["status"] == "approved", what="the approval")
    assert [(body["verdict"], body["showed"]) for body in posted] == [("approve", showed_of(view))]
    assert showed_of(view) == {"description": lc.blob(g.DESCRIPTION), "head": g.head(repo.worktree), "base": "main", "marks": 1}


def test_a_describe_sends_the_text_it_started_from(repo, coduck, server, note, tab, isolated):
    name = rp.opened(coduck, repo.worktree, note, lc.DESCRIPTION)
    posted = sent(tab, "/actions")
    tab.goto(server.url(f"/reviews/{name}"))
    tab.locator("[data-cd=mode] [data-mode=direct]").click()
    tab.locator("[data-cd=edit-description]").click()
    tab.locator("[data-cd=editor] textarea").fill(lc.OTHER_DESCRIPTION)

    coduck.ok(repo.worktree, "review", "text", note(lc.NEW_DESCRIPTION))
    expect(rp.head(tab).locator("[data-cd=top-title]")).to_contain_text("from its ref, once.")
    tab.locator("[data-cd=editor-save]").click()

    until(lambda: rp.kept(isolated, name).description == lc.MERGED_DESCRIPTION, what="the merged description")
    assert [(body["kind"], body["text"], body.get("over")) for body in posted if body.get("kind") == "describe"] == [("describe", lc.OTHER_DESCRIPTION, lc.DESCRIPTION)]
