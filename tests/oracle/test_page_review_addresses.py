"""Rules 58, 116 and 127 in the page from 1.0.0: a review's addresses are /reviews/NAME, /reviews/NAME/thread/ID with
/K for one comment, and /reviews/NAME/blob/PATH, which the server answers with the page; an id or the words alone open
the review under its full name, keeping the rest of the address; words that fit two reviews list both, and a name of
nothing says so with the name it may mean; a thread's address in a message shows short with the review's id, or with
what follows the product of a review named by its branch (rule 478); the addresses of before, /r/REPO/N and its
forms, serve nothing. Driven through the data-cd hooks."""

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

ON = re.compile(rp.ON)
ADDRESSED = re.compile(r"\baddressed\b")
WORDS = rp.NAME.split("-", 1)[1]


def path_and_query(url: str) -> str:
    parts = urlsplit(url)
    return parts.path + (f"?{parts.query}" if parts.query else "")


def with_a_thread(repo, coduck, note, server) -> tuple[str, str]:
    """The review of the demo repo with a thread on the calculator of two messages, and a message in the
    conversation; answers the review's name and the thread's id."""
    name = rp.opened(coduck, repo.worktree, note)
    tid = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=g.head(repo.worktree), body="Refuse an empty list?")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It raises now."))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for a look."))
    return name, tid


def message(page, tid: str, number: int):
    return page.locator(cd("thread", thread=tid)).locator(f'[data-cd=message][data-number="{number}"]')


def test_the_addresses_of_a_review_serve_the_page(repo, coduck, note, server):
    name, tid = with_a_thread(repo, coduck, note, server)
    the_page = server.get("/")
    served = [
        f"/reviews/{name}",
        f"/reviews/{name}/thread/{tid}",
        f"/reviews/{name}/thread/{tid}/2",
        f"/reviews/{name}/thread/{tid}/%32",
        f"/reviews/{name}/thread/conversation",
        f"/reviews/{name}/thread/0000aaaa/123456",
        f"/reviews/{name}/blob/doc.md",
        f"/reviews/{name}/blob/docs/guide.md",
        "/reviews/1",
        f"/reviews/{WORDS}",
        "/reviews/99-no-review-of-this-name",
    ]
    not_served = [
        f"/reviews/{name}/",
        f"/reviews/{name}/thread",
        f"/reviews/{name}/thread/",
        f"/reviews/{name}/thread/{tid}/",
        f"/reviews/{name}/thread/{tid}/two",
        f"/reviews/{name}/thread/{tid}/2/3",
        f"/reviews/{name}/thread/{tid}/1234567",
        f"/reviews/{name}/blob",
        f"/reviews/{name}/more",
    ]

    answers = {path: server.get(path) for path in served + not_served}

    assert (the_page.status, the_page.headers.get("Content-Type", "").split(";")[0]) == (200, "text/html")
    assert {path: (answers[path].status, answers[path].body) for path in served} == {path: (200, the_page.body) for path in served}
    assert {path: (answers[path].status, answers[path].json) for path in not_served} == {path: (404, {"error": f"nothing at GET {path}"}) for path in not_served}


def test_a_review_opens_at_its_name(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)

    tab.goto(rp.address(server, name))

    expect(rp.head(tab)).to_have_attribute("data-name", name)
    expect(rp.head(tab).locator(cd("top-title"))).to_have_text(g.TITLE)
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    assert path_and_query(tab.url) == f"/reviews/{name}"


def test_a_thread_address_opens_the_thread_and_one_more_number_the_comment(repo, coduck, note, server, tab):
    name, tid = with_a_thread(repo, coduck, note, server)
    shown = tab.locator(cd("thread", thread=tid))

    tab.goto(rp.address(server, name, f"/thread/{tid}"))

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(shown).to_have_class(ADDRESSED)
    expect(shown).to_be_in_viewport()
    expect(tab.locator(".addressed")).to_have_count(1)

    tab.goto(rp.address(server, name, f"/thread/{tid}/2"))

    expect(message(tab, tid, 2)).to_have_class(ADDRESSED)
    expect(message(tab, tid, 2)).to_contain_text("It raises now.")

    tab.goto(rp.address(server, name, "/thread/conversation/1"))

    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    expect(message(tab, "conversation", 1)).to_have_class(ADDRESSED)
    expect(message(tab, "conversation", 1)).to_contain_text("Ready for a look.")

    tab.goto(rp.address(server, name, "/thread/0000aaaa"))

    expect(rp.head(tab)).to_have_attribute("data-name", name)
    expect(tab.locator(cd("address-missing"))).to_have_text("This review holds no thread 0000aaaa.")


def test_a_blob_address_opens_the_read_only_view_of_a_file(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    rp.kept_on_both(repo, {"other.md": "# Other\n\nA file the review does not change.\n"})
    view = tab.locator(cd("blob", path="other.md"))

    tab.goto(rp.address(server, name, "/blob/other.md"))

    expect(view).to_be_visible()
    expect(view).to_contain_text("A file the review does not change.")
    assert path_and_query(tab.url) == f"/reviews/{name}/blob/other.md"

    tab.goto(rp.address(server, name, "/blob/doc.md"))

    expect(rp.card(tab, "doc.md").locator(".card-head")).to_be_in_viewport()
    expect(tab.locator(cd("blob"))).to_have_count(0)


TAILS = ["", "/thread/{tid}", "/thread/{tid}/2", "/blob/other.md"]


@pytest.mark.parametrize("given", ["1", WORDS], ids=["id", "words"])
@pytest.mark.parametrize("tail", TAILS, ids=["review", "thread", "comment", "blob"])
def test_an_id_or_the_words_alone_open_under_the_full_name(given, tail, repo, coduck, note, server, isolated, tab):
    name, tid = with_a_thread(repo, coduck, note, server)
    # Named before 1.5.0, since only a name of before has an id and words, rule 346.
    name = g.named_before(rp.store(isolated), name)
    rp.kept_on_both(repo, {"other.md": "# Other\n\nA file the review does not change.\n"})
    rest = tail.format(tid=tid)

    tab.goto(server.url(f"/reviews/{given}{rest}"))

    expect(rp.head(tab)).to_have_attribute("data-name", name)
    pf.until(lambda: path_and_query(tab.url) == f"/reviews/{name}{rest}", what=f"the address naming {name} in full")
    if rest.startswith("/thread/"):
        expect(tab.locator(".addressed")).to_have_count(1)
    if rest.startswith("/blob/"):
        expect(tab.locator(cd("blob", path="other.md"))).to_be_visible()
    tab.go_back()
    assert path_and_query(tab.url) != f"/reviews/{given}{rest}"


def test_words_that_fit_two_reviews_list_both(repo, coduck, note, server, isolated, tab):
    # Named before 1.5.0, since only a name of before has words, rule 346.
    one = g.named_before(rp.store(isolated), rp.branch_review(repo, coduck, note, "notes-one", "Add the notes")[0])
    two = g.named_before(rp.store(isolated), rp.branch_review(repo, coduck, note, "notes-two", "Add the notes")[0])
    assert (one, two) == ("1-add-the-notes", "2-add-the-notes")
    notice = tab.locator(cd("name-notice"))
    choices = notice.locator(cd("name-choice"))

    tab.goto(server.url("/reviews/add-the-notes"))

    expect(notice).to_contain_text("More than one review fits add-the-notes")
    expect(notice).to_contain_text("add-the-notes is the words of 1-add-the-notes and 2-add-the-notes; name the review in full")
    pf.expect_names(choices, [one, two])
    expect(choices.first).to_have_attribute("href", f"/reviews/{one}")
    expect(choices.last).to_have_attribute("href", f"/reviews/{two}")
    expect(rp.head(tab)).to_have_count(0)
    assert path_and_query(tab.url) == "/reviews/add-the-notes"

    choices.last.click()

    tab.wait_for_url(rp.address(server, two))
    expect(rp.head(tab)).to_have_attribute("data-name", two)


def test_a_name_of_nothing_says_so_with_the_name_it_may_mean(repo, coduck, note, server, isolated, tab):
    # Named before 1.5.0, since only a name of before has an id that a name of nothing may share, rule 346.
    name = g.named_before(rp.store(isolated), rp.opened(coduck, repo.worktree, note))
    shown = tab.locator(cd("not-found"))

    tab.goto(server.url("/reviews/1-wrong-words"))

    expect(shown).to_contain_text("No such review")
    expect(shown).to_contain_text("there is no review 1-wrong-words")
    expect(shown).to_contain_text(f"It may mean {name}")
    expect(shown.locator(cd("name-choice", name=name))).to_have_attribute("href", f"/reviews/{name}")
    expect(rp.head(tab)).to_have_count(0)
    assert path_and_query(tab.url) == "/reviews/1-wrong-words"

    tab.goto(server.url("/reviews/99"))

    expect(shown).to_contain_text("there is no review 99")
    expect(shown.locator(cd("name-choice"))).to_have_count(0)


def test_a_thread_address_in_a_message_shows_short_with_the_reviews_id(repo, coduck, note, server, tab):
    name, tid = with_a_thread(repo, coduck, note, server)
    to_comment = server.url(f"/reviews/{name}/thread/{tid}/2")
    to_thread = server.url(f"/reviews/{name}/thread/{tid}")
    elsewhere = server.url("/reviews/2-another-review/thread/conversation")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"See {to_comment}, {to_thread} and {elsewhere}."))
    tab.goto(rp.address(server, name))
    said = rp.conversation(tab).locator(cd("message")).last
    short = said.get_by_role("link", name=f"review feature thread {tid}, comment 2", exact=True)

    expect(short).to_have_attribute("href", to_comment)
    expect(short).not_to_have_attribute("target", "_blank")
    expect(said.get_by_role("link", name=f"review feature thread {tid}", exact=True)).to_have_attribute("href", to_thread)
    expect(said.get_by_role("link", name="review 2 thread conversation", exact=True)).to_have_attribute("target", "_blank")
    tab.evaluate("() => { window.stayed = true; }")

    short.click()

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(message(tab, tid, 2)).to_have_class(ADDRESSED)
    assert path_and_query(tab.url) == f"/reviews/{name}/thread/{tid}/2"
    assert tab.evaluate("() => window.stayed") is True


@pytest.mark.parametrize("address", ["/r/demo/1", "/r/demo/1/blob/doc.md", "/r/demo/1/thread/conversation", "/r/demo/1/thread/conversation/1"])
def test_an_address_of_before_says_nothing_is_there(address, server, tab):
    answer = server.get(address)

    shown = tab.goto(server.url(address))

    assert (answer.status, "Location" in answer.headers) == (404, False)
    assert answer.json == {"error": f"nothing at GET {address}"}
    assert shown is not None
    assert shown.status == 404
    expect(tab.locator("body")).to_contain_text(f"nothing at GET {address}")
