"""Where 1.5.0 names a text by its blob and a message by its id and a page of before named a commit and a place, in
the page, where the oracle's tests leave off: a comment on a passage typed and kept by a page of before is posted on
the text shown, by its blob (rule 482); and the line of an applied suggestion gives the number of its message in the
thread, for an apply that names the message by its id and for one of before that names it by its place (rule 358)."""

import json

from playwright.sync_api import Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

expect.set_options(timeout=10_000)

PASSAGE = "5-the-feed-misses-a-reply"
PASSAGE_PATH = f"issues/{PASSAGE}.md"
PASSAGE_TEXT = "The feed counts the reviews that wait on the reviewer."
WORDS = "Which reviews does it count?"
KEY = f"coduck.comment issue {PASSAGE}|passage 1-1"


def bodies(page: Page, path: str) -> list[dict | None]:
    """The body of every POST the page sends to exactly the path from now on."""
    found: list[dict | None] = []
    page.on("request", lambda request: found.append(request.post_data_json) if request.method == "POST" and request.url.split("?")[0].endswith(path) else None)
    return found


def kept(page: Page) -> dict | None:
    text = page.evaluate("(key) => sessionStorage.getItem(key)", KEY)
    return None if text is None else json.loads(text)


def test_a_passage_comment_kept_by_a_page_of_before_posts_on_the_text_shown(server, isolated, tab):
    state = rp.seeded(isolated, {PASSAGE_PATH: sf.issue("The feed misses a reply", state="todo", text=PASSAGE_TEXT)})
    read_at = sf.main(state.path)
    blob = g.git(state.path, "rev-parse", f"{read_at}:{PASSAGE_PATH}").strip()
    first = server.comments("issues", PASSAGE)["textLine"]
    # What a page of 1.4.1 kept of a comment typed on the passage and not sent: the commit of main, and no blob, here
    # from a time when the file's header was a line shorter than the one the page shows now.
    before = {"text": WORDS, "lines": [1, 1], "quote": PASSAGE_TEXT, "commit": read_at, "textLine": first - 1}
    tab.goto(server.url(f"/issues/{PASSAGE}"))
    tab.evaluate("([key, value]) => sessionStorage.setItem(key, value)", [KEY, json.dumps(before)])
    posted = bodies(tab, f"/api/issues/{PASSAGE}/comments")
    composer = tab.locator(cd("passage")).locator(cd("composer", thread=""))

    tab.reload()

    expect(composer.locator(cd("cmp-text"))).to_have_value(WORDS)
    pf.until(lambda: kept(tab) == {"text": WORDS, "lines": [1, 1], "quote": PASSAGE_TEXT, "blob": blob, "textLine": first}, what="the kept words on the text shown, by its blob")

    composer.locator(cd("cmp-submit")).click()

    thread = tab.locator(cd("thread"), has_text=WORDS)
    expect(thread).to_have_count(1)
    assert [(body or {}).get("anchor") for body in posted] == [{"startLine": first, "endLine": first, "blob": blob}]
    tid = thread.get_attribute("data-thread") or ""
    anchor = sf.comment_threads(state.path, "issues", PASSAGE)[tid][0]["anchor"]
    assert (anchor.get("blob"), "commit" in anchor) == (blob, False)
    assert {t["id"]: t["position"] for t in server.comments("issues", PASSAGE)["threads"]}[tid] == {"startLine": first, "endLine": first}
    assert kept(tab) is None


def test_the_line_of_an_applied_suggestion_gives_its_messages_number_by_id_and_by_place(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    by_id = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=head, body="Shorter:\n\n```suggestion\nIt fails loudly.\n```")
    by_place = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="```suggestion\nreturn 0\n```")
    store = rp.store(isolated)
    # The thread as a page of before wrote it, its message with no id, so that an apply names the message by its place.
    events = [{k: v for k, v in e.items() if not (e["type"] == "message" and k == "id")} for e in g.read_review(store, name).threads[by_place]]
    g.rewrite_files(store, name, {f"threads/{by_place}.jsonl": "".join(json.dumps(e) + "\n" for e in events)})
    server.act_ok(name, "direct", "apply", thread=by_id, message=0)
    server.act_ok(name, "direct", "apply", thread=by_place, message=0)
    threads = g.read_review(store, name).threads
    assert isinstance(threads[by_id][-1]["message"], str) and threads[by_place][-1]["message"] == 0

    rp.files_tab(tab, server, name)

    for tid in (by_id, by_place):
        shown = tab.locator(cd("thread", thread=tid))
        expect(shown).to_be_visible()
        if shown.locator("[data-act=toggle-thread]").get_attribute("aria-expanded") == "false":
            shown.locator("[data-act=toggle-thread]").click()
        expect(shown.locator(".th-event")).to_contain_text("applied the suggestion of message 1 as a pending edit")
