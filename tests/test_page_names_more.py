"""Reviews named by their branch, in the page, where the oracle's tests leave off: core.js reads the review's name from
the path of a file attached as names.name_of reads it from the review's ref, on every ref of the tables of namecases
and on segments encoded beyond them, and the server serves exactly the files the page reads as attached, at the
address as written and at the one the page links (rule 347); and a name whose branch holds a character that an
address holds otherwise, an @, a # or a %, is one segment of every address on the way through the page: its row, a
reload, a thread's link and Back, its star and a pinned view (rule 477)."""

import re
from urllib.parse import quote, urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import namecases as nc
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from coduck import names
from pagefixtures import cd

expect.set_options(timeout=10_000)

ISSUE = "12-the-board-forgets-its-filter"
FILES = {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text="The board forgets its filter after a reload.")}
READ = "(all) => all.map((a) => { const x = window.CoDuck.assetOf(a, null); return x && [x.folder, x.name, x.file, x.address, x.image]; })"
FILE = "shot.png"


def address(path: str) -> str:
    return "/assets/branches/" + "/".join(quote(part, safe="") for part in path.split("/")) + f"/{FILE}"


# Paths after assets/branches/ written by hand: a slash, a colon and a control character encoded inside a segment,
# an @ and a # encoded, and a segment that decodes to two dots.
MORE = [
    "/assets/branches/2-pond/feature%2Ffix-null-arrays/@2/shot.png",
    "/assets/branches/1-coduck/a%3Ab/@1/shot.png",
    "/assets/branches/1-coduck/a%00b/@1/shot.png",
    "/assets/branches/1-coduck/fix%231/%401/shot.png",
    "/assets/branches/1-coduck/%2e%2e/@1/shot.png",
    "/assets/branches/1-coduck/instances/@1/",
    "/assets/branches/1-coduck/instances/@1/shot.png?v=2#top",
]


def test_core_reads_the_name_of_every_ref_as_names_does_and_the_server_serves_those_alone(server, isolated, tab):
    state = rp.seeded(isolated, FILES)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(tab.locator(cd("text-body")).first).to_be_visible()
    refs = [ref for _, ref in nc.REFS] + nc.REFS_OF_NO_NAME
    paths = [ref.removeprefix(nc.PREFIX) for ref in refs]
    addresses = [address(path) for path in paths] + MORE

    read = tab.evaluate(READ, addresses)

    expected = [None if (name := names.name_of(ref)) is None else ["branches", name, FILE, address(path), True] for ref, path in zip(refs, paths, strict=True)]
    assert read[: len(refs)] == expected
    assert read[len(refs) :] == [None, None, None, ["branches", "1-coduck:fix#1", FILE, address("1-coduck/fix#1/@1"), True], None, None, ["branches", "1-coduck:instances", FILE, address("1-coduck/instances/@1"), True]]
    # A file stands at every path, a review's or not, so that only the reader decides what is served.
    files = {f"assets/branches/{path}/{FILE}": f"bytes of {path}\n".encode() for path in paths}
    sf.hand_commit(state.path, files)
    for path, r in zip(paths, read[: len(refs)], strict=True):
        answer = server.get(address(path))
        if r is None:
            assert answer.status == 404, (path, answer.status)
            continue
        assert (answer.status, answer.body) == (200, files[f"assets/branches/{path}/{FILE}"]), path
        assert server.get(r[3]).body == answer.body, r[3]


# A branch that holds a character an address holds otherwise, and its review's name as one segment of an address:
# each slash and every other such character percent-encoded, the colons as they are.
HARD = [
    ("user@host/fix", "1-coduck:user%40host%2Ffix"),
    ("fix#12", "1-coduck:fix%2312"),
    ("fix%2Fnulls", "1-coduck:fix%252Fnulls"),
]
NULLS = "nulls.txt"
VIEW = "Page reviews"


def path_and_query(url: str) -> str:
    parts = urlsplit(url)
    return parts.path + (f"?{parts.query}" if parts.query else "")


@pytest.mark.parametrize(("branch", "segment"), HARD, ids=["at", "hash", "percent"])
def test_a_name_hard_in_an_address_is_one_segment_on_every_way_through_the_page(branch, segment, repo, coduck, note, server, isolated, tab):
    assert names.is_branch(branch)
    rp.seeded(isolated)
    name, worktree = rp.branch_review(repo, coduck, note, branch, "Fix the null arrays", "-l", "page", files={NULLS: "Fix the null arrays.\n"})
    assert name == f"1-coduck:{branch}"
    review = f"/reviews/{segment}"
    tid = server.new_thread(name, path=NULLS, side="new", lines=(1, 1), commit=g.head(worktree), body="Which arrays are null?")
    coduck.ok(worktree, "review", "reply", "conversation", note(f"See {server.url(f'{review}/thread/{tid}')} first."))
    asked = rp.requests(tab)
    tab.goto(server.url("/reviews"))

    rp.row(tab, name).locator("a.r-t").click()

    expect(rp.head(tab)).to_have_attribute("data-name", name)
    pf.until(lambda: path_and_query(tab.url) == review, what=f"the address {review}")

    tab.reload()

    expect(rp.head(tab)).to_have_attribute("data-name", name)
    assert path_and_query(tab.url) == review
    rp.conversation(tab).locator(cd("message")).last.get_by_role("link", name=f"review {branch} thread {tid}", exact=True).click()

    pf.until(lambda: path_and_query(tab.url) == f"{review}/thread/{tid}", what="the address of the thread")
    expect(tab.locator(cd("thread", thread=tid))).to_have_class(re.compile(r"\baddressed\b"))

    tab.go_back()

    pf.until(lambda: path_and_query(tab.url) == review, what="the address of the review again")
    expect(rp.head(tab)).to_have_attribute("data-name", name)
    star = rp.head(tab).locator(cd("star", kind="review", name=name))
    star.click()
    expect(star).to_have_attribute("aria-pressed", "true")
    assert pf.stars_of(server) == {"issues": [], "reviews": [name]}

    tab.goto(server.url(f"/reviews?product={rp.PRODUCT}&label=page"))

    rp.expect_shown(rp.section(tab, "starred"), [name])
    pf.view_pin(tab, "reviews").click()
    dialog = pf.dialog(tab, "view-pin")
    dialog.locator(cd("field", field="name")).fill(VIEW)
    dialog.locator(cd("dialog-ok")).click()
    expect(pf.view_pin(tab, "reviews")).to_have_text("Pinned")
    tab.goto(server.url("/"))
    tab.locator(cd("home-list", name=VIEW)).locator(cd("list-open")).click()

    rp.expect_shown(rp.section(tab, "starred"), [name])
    rp.row(tab, name).locator("a.r-t").click()

    expect(rp.head(tab)).to_have_attribute("data-name", name)
    assert path_and_query(tab.url) == review
    of_review = [path for path in asked if path.startswith("/api/reviews/")]
    assert of_review
    assert [path for path in of_review if path.split("/")[3] != segment] == []
