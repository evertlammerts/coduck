"""Rules 465, 477 to 480 and 482 in the page, and the base of rule 356: a review named by its product, its branch and
its round is one segment of every address the page makes, its slashes written %2F and its colons as they are, and a
short form in the address opens it under its full name; the page shows it short by its branch and round; a picture
attached to it, under assets/branches/, shows in its texts; it offers no Change of its product, while a review named
before keeps Change; a review with no clone on this machine says so; what the browser keeps of a review is kept by its
opening version and read back in the form of an action; a comment on a passage of an issue names the blob of the text
it was written on; and the base shows as this machine's clone resolves it. Driven through the data-cd hooks."""

import json
import re
import struct
import zlib
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from coduck import names
from pagefixtures import cd

ADDRESSED = re.compile(r"\baddressed\b")
ON = re.compile(rp.ON)
# The action id that names a commit CoDuck writes from 1.5.0, rule 351, and so a version and an opening, rule 352.
ACTION = re.compile(r"[0-9a-f]{32}")
# The author or the committer line of a commit object, after its key.
IDENTITY = re.compile(r"(?P<name>.*) <(?P<mail>.*)> (?P<when>\d+ [+-]\d{4})")

# A branch whose name holds a slash, its two rounds, and each name as one segment of an address.
BRANCH = "fix/null-arrays"
FIRST = "1-coduck:fix/null-arrays"
SECOND = "1-coduck:fix/null-arrays:2"
FIRST_AT = "1-coduck:fix%2Fnull-arrays"
SECOND_AT = "1-coduck:fix%2Fnull-arrays:2"
# The review of the demo repo's own branch, whose name holds no slash.
DEFAULT = "1-coduck:feature"
TITLE = "Fix the null arrays"
NULLS = "nulls.txt"
DESCRIPTION = f"# {TITLE}\n\nThe arrays, and [the calculator](calc.py) they go through.\n"

KEEPS = "The review is named by its product, which it keeps; a review of the branch for another product is opened with the command."
ROUNDS = "Named by its product, its branch and its round; the first round has no number."
NO_CLONE = "No clone of this machine holds the branch {branch} or the review's recorded head, so the review shows no changes."

ISSUE = "3-say-which-arrays"
BOARD = "4-the-null-arrays"
BOARD_FILES = {
    f"issues/{ISSUE}.md": sf.issue("Say which arrays are null", state="todo"),
    f"projects/{BOARD}.md": sf.project("The null arrays", issues=[ISSUE]),
}
PASSAGE = "5-the-feed-misses-a-reply"
PASSAGE_PATH = f"issues/{PASSAGE}.md"
PASSAGE_TEXT = "The feed counts the reviews that wait on the reviewer."
WATCH = "/api/state/watch"


def png(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + b"\x20\x40\x80" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


SHOT = png(5, 2)


# ==== the reviews, and what the state repository holds of them


def first_round(repo: g.Repo, coduck, note, *options: str) -> tuple[str, Path]:
    """Opens the first review of BRANCH, a new branch from main that adds NULLS, with the options given; answers its
    name and the branch's worktree."""
    worktree = g.branch_worktree(repo, BRANCH, {NULLS: "Fix the null arrays.\nKeep the rest.\n"}, TITLE)
    return rp.opened(coduck, worktree, note, DESCRIPTION, *options), worktree


def rounds(repo: g.Repo, coduck, note, server, *options: str) -> Path:
    """Opens the first review of BRANCH, marks it done and opens its second round with the options given; answers the
    branch's worktree."""
    first, worktree = first_round(repo, coduck, note)
    server.done(first).expect_ok()
    second = rp.opened(coduck, worktree, note, DESCRIPTION, *options)
    assert (first, second) == (FIRST, SECOND)
    return worktree


def named_before(isolated, name: str, old: str) -> str:
    """Moves the review named by its branch to the ref of a name of before 1.5.0, where a review the migration brought
    along stays; answers that name."""
    store, ref = rp.store(isolated), names.ref_of(name)
    tip = g.commit_of(store, ref)
    g.git(store, "update-ref", g.review_ref(old), tip)
    g.git(store, "update-ref", "-d", ref, tip)
    return old


def action_of(store: Path, commit: str) -> str:
    """The action id the commit's Action trailer names, rule 351."""
    found = [line.removeprefix("Action: ") for line in g.trailers(store, commit) if line.startswith("Action: ")]
    assert len(found) == 1, f"commit {commit} names {len(found)} actions"
    return found[0]


def built_again(store: Path, ref: str) -> None:
    """Makes every commit of the ref again, oldest first, each with its tree, its names, its dates and its message, and
    so its action, the first with a committer time one second later, as a chain made anew; every commit gets another
    id and every version stays."""
    old = g.commit_of(store, ref)
    parent: str | None = None
    for at, commit in enumerate(reversed(g.history(store, ref))):
        header, message = g.git(store, "cat-file", "commit", commit).split("\n\n", 1)
        fields: dict[str, str] = {}
        for line in header.split("\n"):
            key, _, value = line.partition(" ")
            if key:
                fields[key] = value
        author, committer = IDENTITY.fullmatch(fields["author"]), IDENTITY.fullmatch(fields["committer"])
        assert author is not None and committer is not None, header
        seconds, zone = committer["when"].split()
        env = {
            "GIT_AUTHOR_NAME": author["name"],
            "GIT_AUTHOR_EMAIL": author["mail"],
            "GIT_AUTHOR_DATE": f"@{author['when']}",
            "GIT_COMMITTER_NAME": committer["name"],
            "GIT_COMMITTER_EMAIL": committer["mail"],
            "GIT_COMMITTER_DATE": f"@{int(seconds) + (1 if at == 0 else 0)} {zone}",
        }
        parent = g.git(store, "commit-tree", fields["tree"], *(["-p", parent] if parent else []), input=message, env=env).strip()
    assert parent is not None
    g.git(store, "update-ref", ref, parent, old)


# ==== the page


def path_and_query(url: str) -> str:
    parts = urlsplit(url)
    return parts.path + (f"?{parts.query}" if parts.query else "")


def expect_address(page: Page, address: str) -> None:
    """Waits until the address bar holds the path and query given."""
    pf.until(lambda: path_and_query(page.url) == address, what=f"the address {address}")


def address_of(server, at: str, tail: str = "") -> str:
    """The address of the review whose name, as one segment of an address, is at."""
    return server.url(f"/reviews/{at}{tail}")


def sent(page: Page) -> list[str]:
    """The address of every request the page sends from now on, as sent."""
    found: list[str] = []
    page.on("request", lambda request: found.append(request.url))
    return found


def queries(found: list[str], path: str) -> list[dict[str, list[str]]]:
    """The queries of the requests sent to exactly the path."""
    return [parse_qs(urlsplit(url).query) for url in found if urlsplit(url).path == path]


def bodies(page: Page, path: str) -> list[dict | None]:
    """The body of every POST the page sends to exactly the path from now on."""
    found: list[dict | None] = []
    page.on("request", lambda request: found.append(request.post_data_json) if request.method == "POST" and urlsplit(request.url).path == path else None)
    return found


def stored(page: Page, key: str) -> object:
    text = page.evaluate("(key) => localStorage.getItem(key)", key)
    return None if text is None else json.loads(text)


def kept_keys(page: Page) -> list[str]:
    """The keys of what the browser keeps of reviews, the seen marks and the viewed files, sorted."""
    return page.evaluate("() => Object.keys(localStorage).filter((key) => key.startsWith('coduck.seen.') || key.startsWith('coduck.viewed.')).sort()")


def loaded_width(image: Locator) -> int | None:
    """The natural width of the image once it is loaded or failed, None while it loads."""
    return image.evaluate("(img) => (img.complete ? img.naturalWidth : null)")


def expect_loaded(image: Locator, width: int) -> None:
    expect(image).to_be_visible()
    pf.until(lambda: loaded_width(image) == width, what="the picture loaded from the address the page gives it")


def viewed(page: Page, path: str) -> Locator:
    return rp.card(page, path).locator(cd("file-viewed"))


def base_of(page: Page) -> Locator:
    """The base in the branch line of the review's facts."""
    return rp.facts(page).locator(cd("review-branch")).locator(cd("base"))


# ==== rule 477: the name as one segment of every address


def test_a_name_with_a_slash_is_one_segment_of_every_address_and_keeps_its_colons(repo, coduck, note, server, tab):
    worktree = rounds(repo, coduck, note, server)
    tid = server.new_thread(SECOND, path=NULLS, side="new", lines=(1, 1), commit=g.head(worktree), body="Which arrays are null?")
    tab.context.grant_permissions(["clipboard-read", "clipboard-write"])
    asked = rp.requests(tab)
    review = f"/reviews/{SECOND_AT}"

    tab.goto(server.url("/reviews"))

    expect(rp.row(tab, SECOND).locator(f'a[href="{review}"]').first).to_be_visible()

    tab.goto(address_of(server, FIRST_AT))
    expect(rp.head(tab)).to_have_attribute("data-name", FIRST)
    tab.goto(server.url("/reviews"))
    rp.row(tab, SECOND).locator(f'a[href="{review}"]').first.click()

    expect(rp.head(tab)).to_have_attribute("data-name", SECOND)
    expect_address(tab, review)
    link = tab.locator(".desc-card .desc-inner").locator(f'a[href="{review}/blob/calc.py"]')
    expect(link).to_have_count(1)
    rp.tab_button(tab, "files").click()
    shown = rp.card(tab, NULLS).locator(cd("thread", thread=tid))
    expect(shown).to_be_visible()

    shown.locator(cd("copy-thread-link")).click()

    rp.copied(tab, server.url(f"{review}/thread/{tid}"))

    tab.goto(server.url(f"{review}/thread/{tid}"))

    expect(rp.head(tab)).to_have_attribute("data-name", SECOND)
    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(shown).to_have_class(ADDRESSED)
    assert path_and_query(tab.url) == f"{review}/thread/{tid}"

    tab.goto(server.url(f"{review}/blob/calc.py"))

    expect(tab.locator(cd("blob", path="calc.py"))).to_be_visible()
    assert path_and_query(tab.url) == f"{review}/blob/calc.py"
    of_reviews = [path for path in asked if path.startswith("/api/reviews/")]
    assert of_reviews
    assert [path for path in of_reviews if path.split("/")[3] not in (FIRST_AT, SECOND_AT)] == []


def test_a_short_form_in_the_address_is_replaced_by_the_full_name(repo, coduck, note, server, tab):
    rounds(repo, coduck, note, server)
    replaced = {
        "/reviews/fix%2Fnull-arrays:2": f"/reviews/{SECOND_AT}",
        "/reviews/fix%2Fnull-arrays": f"/reviews/{SECOND_AT}",
        "/reviews/fix%2Fnull-arrays:1": f"/reviews/{FIRST_AT}",
        f"/reviews/{FIRST_AT}:1": f"/reviews/{FIRST_AT}",
        "/reviews/fix%2Fnull-arrays:2/thread/conversation": f"/reviews/{SECOND_AT}/thread/conversation",
    }

    for given, full in replaced.items():
        tab.goto(server.url(given))

        expect(rp.head(tab)).to_have_attribute("data-name", SECOND if SECOND_AT in full else FIRST)
        expect_address(tab, full)
        if full.endswith("/thread/conversation"):
            expect(tab.locator(".addressed")).to_have_count(1)

    for nowhere in ("/reviews/fix/null-arrays:2", "/reviews/1-coduck:fix/null-arrays:2"):
        answer = server.get(nowhere)

        shown = tab.goto(server.url(nowhere))

        assert (answer.status, answer.json) == (404, {"error": f"nothing at GET {nowhere}"})
        assert shown is not None
        assert shown.status == 404
        expect(rp.head(tab)).to_have_count(0)


def test_a_picture_attached_to_a_review_named_by_its_branch_shows_in_its_text(repo, coduck, note, server, tab, tmp_path):
    by_hand = "/assets/branches/1-coduck/fix/null-arrays/@1/shot.png"
    worktree = g.branch_worktree(repo, BRANCH, {NULLS: "Fix the null arrays.\n"}, TITLE)
    name = rp.opened(coduck, worktree, note, f"# {TITLE}\n\nThe screen, linked by hand:\n\n![by hand]({by_hand})\n")
    (tmp_path / "shot.png").write_bytes(SHOT)
    line = coduck.ok(worktree, "review", "attach", "-r", name, tmp_path / "shot.png").out.strip()
    assert line == "![shot.png](/assets/branches/1-coduck/fix/null-arrays/%401/shot.png)"
    coduck.ok(worktree, "review", "reply", "conversation", note(f"The screen as attached:\n\n{line}"))

    tab.goto(address_of(server, FIRST_AT))

    expect(rp.head(tab)).to_have_attribute("data-name", FIRST)
    expect_loaded(tab.locator(".desc-card .desc-inner").locator(f'{cd("asset-image")} img.cd-asset'), 5)
    expect_loaded(rp.conversation(tab).locator(cd("message")).last.locator(f'{cd("asset-image")} img.cd-asset'), 5)


# ==== rule 478: the short form


def test_the_short_form_of_a_review_named_by_its_branch_is_its_branch_and_round(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, BOARD_FILES)
    default = rp.opened(coduck, repo.worktree, note)
    rounds(repo, coduck, note, server, "-c", ISSUE)
    to_second = server.url(f"/reviews/{SECOND_AT}/thread/conversation")
    to_default = server.url(f"/reviews/{DEFAULT}/thread/conversation")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"See {to_second} and {to_default}."))
    assert default == DEFAULT

    tab.goto(address_of(server, SECOND_AT))

    # From 1.7.0 the review's bar holds no id, of any review.
    expect(rp.head(tab)).to_have_attribute("data-name", SECOND)
    expect(rp.head(tab).locator(cd("num"))).to_have_count(0)

    tab.goto(address_of(server, FIRST_AT))

    expect(rp.head(tab)).to_have_attribute("data-name", FIRST)
    expect(rp.head(tab).locator(cd("num"))).to_have_count(0)

    tab.goto(rp.address(server, DEFAULT))

    expect(rp.head(tab)).to_have_attribute("data-name", DEFAULT)
    expect(rp.head(tab).locator(cd("num"))).to_have_count(0)
    said = rp.conversation(tab).locator(cd("message")).last
    expect(said.get_by_role("link", name=f"review {BRANCH}:2 thread conversation", exact=True)).to_have_attribute("href", to_second)
    expect(said.get_by_role("link", name="review feature thread conversation", exact=True)).to_have_attribute("href", to_default)

    tab.goto(server.url("/reviews"))

    expect(rp.row(tab, SECOND).locator(cd("num"))).to_have_text(f"{BRANCH}:2")
    expect(rp.row(tab, DEFAULT).locator(cd("num"))).to_have_text("feature")

    tab.goto(server.url(f"/issues/{ISSUE}"))

    expect(tab.locator(cd("side", side="reviews")).locator(cd("side-row", name=SECOND)).locator(cd("num"))).to_have_text(f"{BRANCH}:2")

    tab.goto(server.url(f"/projects/{BOARD}"))

    small = tab.locator(cd("board-row", name=ISSUE)).locator(cd("review-link", name=SECOND))
    expect(small.locator("code")).to_have_text(f"{BRANCH}:2")


# ==== rule 479: the product and the name of a review named by its branch


def test_a_review_named_by_its_product_offers_no_change_of_product(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    tab.context.grant_permissions(["clipboard-read", "clipboard-write"])
    # From 1.7.0 the product stands in the head with no control, and the name is Copy name in About this review, whose
    # question mark says that the review keeps its product.
    shown, box = rp.product(tab), tab.locator(cd("review-about")).locator(cd("about-name"))

    tab.goto(rp.address(server, name))

    expect(shown.locator(cd("product-pill"))).to_have_text("CoDuck")
    expect(tab.locator(cd("product-change"))).to_have_count(0)
    expect(box.locator(cd("name-copy"))).to_have_attribute("title", DEFAULT)

    box.locator(cd("name-copy")).click()

    rp.copied(tab, DEFAULT)
    told = rp.help_of(tab, box)
    expect(told).to_contain_text(ROUNDS)
    expect(told).to_contain_text(KEEPS)


def test_a_review_named_before_keeps_change(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = named_before(isolated, rp.opened(coduck, repo.worktree, note), rp.NAME)
    # From 1.7.0 Change the product and the name stand in About this review, and the bar holds no id.
    about = tab.locator(cd("review-about"))
    shown, change, box = rp.product(tab), about.locator(cd("about-product")), about.locator(cd("about-name"))

    tab.goto(rp.address(server, name))

    expect(rp.head(tab)).to_have_attribute("data-name", name)
    expect(rp.head(tab).locator(cd("num"))).to_have_count(0)
    expect(change.locator(cd("product-change"))).to_have_count(1)
    expect(rp.help_of(tab, change)).not_to_contain_text(KEEPS)
    tab.keyboard.press("Escape")
    expect(rp.help_of(tab, box)).not_to_contain_text(ROUNDS)
    tab.keyboard.press("Escape")

    change.locator(cd("product-change")).click()
    pf.choice(pf.menu(tab, "product"), rp.SERVER_PRODUCT).click()

    expect(shown.locator(cd("product-pill"))).to_have_text("CoDuck's server")
    rp.pumped(tab, lambda: rp.kept(isolated, name).review["product"] == rp.SERVER_PRODUCT, what="the record naming the new product")


# ==== rule 465: no clone on this machine


def test_a_review_with_no_clone_on_this_machine_says_so(repo, coduck, note, server, tab, tmp_path):
    first_round(repo, coduck, note, "-p", rp.PRODUCT)
    clone = rp.clone_of(repo)
    rp.move_away(repo, tmp_path)
    assert server.review(FIRST)["clone"] is None
    missing = rp.facts(tab).locator(cd("clone-missing"))

    tab.goto(address_of(server, FIRST_AT))

    expect(rp.head(tab)).to_have_attribute("data-name", FIRST)
    expect(missing).to_contain_text(NO_CLONE.format(branch=BRANCH))
    expect(missing).to_contain_text("coduck product register")
    expect(missing).not_to_contain_text(clone)
    # From 1.7.0 Code here in About this review names the clone, where the product's and the branch's question marks
    # did.
    here = tab.locator(cd("review-about")).locator(cd("code-here"))
    expect(here).to_contain_text("No clone of this machine")
    expect(here).not_to_contain_text(clone)
    expect(rp.facts(tab)).not_to_contain_text(clone)

    tab.goto(server.url("/reviews"))

    expect(rp.row(tab, FIRST).locator(cd("clone-missing"))).to_contain_text(NO_CLONE.format(branch=BRANCH))


# ==== rule 480: what the browser keeps of a review


def test_a_seen_mark_with_an_action_id_reads_back(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A first word from the agent."))
    view = server.review(name)
    assert ACTION.fullmatch(view["version"]) and ACTION.fullmatch(view["opening"])
    key = f"coduck.seen.{view['opening']}"
    news = f"/api/reviews/{name}/news"
    unread = rp.row(tab, name).locator(cd("unread"))
    tab.goto(rp.address(server, name))
    expect(rp.conversation(tab)).to_contain_text("A first word from the agent.")
    pf.until(lambda: stored(tab, key) == {"version": view["version"], "head": view["head"]}, what="the review marked seen at its version")
    asked = sent(tab)

    tab.goto(server.url("/reviews"))

    rp.expect_shown(rp.section(tab, "rest"), [name])
    tab.wait_for_timeout(1000)
    expect(unread).to_have_count(0)
    assert queries(asked, news) == []

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A second word from the agent."))

    expect(unread).to_contain_text("1 new")
    assert {"seenVersion": [view["version"]], "seenHead": [view["head"]]} in queries(asked, news)

    tab.goto(rp.address(server, name))

    expect(rp.conversation(tab)).to_contain_text("A second word from the agent.")
    assert {"seenVersion": [view["version"]], "seenHead": [view["head"]]} in queries(asked, f"/api/reviews/{name}")


def test_the_marks_of_a_review_are_kept_by_its_opening_version(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    store, ref = rp.store(isolated), names.ref_of(name)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A word after the open."))
    opened = g.history(store, ref)[-1]
    opening = action_of(store, opened)
    assert server.review(name)["opening"] == opening != opened
    keys = [f"coduck.seen.{opening}", f"coduck.viewed.{opening}"]
    rp.files_tab(tab, server, name)
    expect(viewed(tab, "calc.py")).to_have_attribute("aria-pressed", "false")

    viewed(tab, "calc.py").click()

    expect(viewed(tab, "calc.py")).to_have_attribute("aria-pressed", "true")
    pf.until(lambda: kept_keys(tab) == keys, what=f"the marks kept under {keys}")
    seen = stored(tab, keys[0])

    built_again(store, ref)

    assert g.history(store, ref)[-1] != opened
    assert server.review(name)["opening"] == opening
    rp.files_tab(tab, server, name)
    expect(viewed(tab, "calc.py")).to_have_attribute("aria-pressed", "true")
    tab.goto(server.url("/reviews"))
    rp.expect_shown(rp.section(tab, "rest"), [name])
    tab.wait_for_timeout(1000)
    expect(rp.row(tab, name).locator(cd("unread"))).to_have_count(0)
    assert kept_keys(tab) == keys
    assert stored(tab, keys[0]) == seen


# ==== rule 482: a comment on a passage


def test_a_comment_on_a_passage_names_the_blob_of_the_text_it_was_written_on(server, isolated, tab):
    state = rp.seeded(isolated, {PASSAGE_PATH: sf.issue("The feed misses a reply", state="todo", text=PASSAGE_TEXT)})
    read_at = sf.main(state.path)
    blob = g.git(state.path, "rev-parse", f"{read_at}:{PASSAGE_PATH}").strip()
    paragraph = tab.locator(cd("text-body")).locator("p", has_text=PASSAGE_TEXT)
    composer = tab.locator(cd("passage")).locator(cd("composer", thread=""))
    posted = bodies(tab, f"/api/issues/{PASSAGE}/comments")
    tab.goto(server.url(f"/issues/{PASSAGE}"))
    expect(paragraph.locator(cd("passage-comment"))).to_have_count(1)
    polls = pf.hold(tab, lambda method, url: WATCH in url, count=1_000)
    paragraph.locator(cd("passage-comment")).click()
    composer.locator(cd("cmp-text")).fill("Which reviews does it count?")
    state.commit({PASSAGE_PATH: sf.issue("The feed misses a reply", state="todo", text=f"A line written above the rest.\n{PASSAGE_TEXT}")})

    composer.locator(cd("cmp-submit")).click()
    polls.release()

    thread = tab.locator(cd("thread"), has_text="Which reviews does it count?")
    expect(thread).to_have_count(1)
    assert [(body or {}).get("anchor") for body in posted] == [{"startLine": 7, "endLine": 7, "blob": blob}]
    tid = thread.get_attribute("data-thread") or ""
    anchor = sf.comment_threads(state.path, "issues", PASSAGE)[tid][0]["anchor"]
    assert (anchor.get("blob"), "commit" in anchor, anchor["startLine"], anchor["endLine"]) == (blob, False, 7, 7)
    assert {t["id"]: t["position"] for t in server.comments("issues", PASSAGE)["threads"]}[tid] == {"startLine": 8, "endLine": 8}


# ==== rule 356: the base as this machine resolves it


# How a review was opened, and what this machine's clone then holds, for each case of the base: its record's name and
# remote, the ref the clone resolves it to, and the words, the title and the mark of a remote branch the page shows.
BASES = {
    "remote": (("-b", "origin/main"), None, ("main", g.ORIGIN, "refs/remotes/origin/main"), ("origin/main", "origin/main: a remote tracking branch, as the last fetch left it", "true")),
    "local": (("-b", "main"), None, ("main", None, "refs/heads/main"), ("main", "main", "false")),
    "remote-elsewhere": (("-b", "origin/main"), "elsewhere", ("main", g.ORIGIN, None), ("main", "main", "false")),
    "local-gone": (("-b", "release"), "gone", ("release", None, None), ("release", "release", "false")),
}
# From 1.7.0 the head of a review shows the base by the record's name, its repository and how the clone reads it in
# its tooltip; the rows of the lists show it as before.
HEAD_BASES = {
    "remote": ("main", "main of coduck, read here as origin/main"),
    "local": ("main", "main, a local branch of the clone here"),
    "remote-elsewhere": ("main", "main of coduck, which no remote of the clone here holds"),
    "local-gone": ("release", "release, a local branch the clone here does not hold"),
}


@pytest.mark.parametrize("case", sorted(BASES))
def test_the_base_shows_as_this_machine_resolves_it(case, repo, coduck, note, server, tab):
    options, then, (recorded, from_remote, ref), (words, title, remote) = BASES[case]
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    g.create_branch(repo.root, "release", "main")
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, *options)
    if then == "elsewhere":
        g.git(repo.root, "remote", "set-url", "origin", "https://example.test/elsewhere")
    if then == "gone":
        g.delete_branch(repo.root, "release")
    view = server.review(name)
    assert (view["review"]["base"], view["review"].get("baseRemote"), view["baseRef"]) == (recorded, from_remote, ref)

    tab.goto(rp.address(server, name))

    head_words, head_title = HEAD_BASES[case]
    expect(base_of(tab)).to_have_text(head_words)
    expect(base_of(tab)).to_have_attribute("data-remote", remote)
    expect(base_of(tab)).to_have_attribute("title", head_title)
    assert server.entry(name)["baseRef"] == ref

    tab.goto(server.url("/reviews"))

    in_row = rp.row(tab, name).locator(cd("base"))
    expect(in_row).to_have_text(words)
    expect(in_row).to_have_attribute("data-remote", remote)
    expect(in_row).to_have_attribute("title", title)
