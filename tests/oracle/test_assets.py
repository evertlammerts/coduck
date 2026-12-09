"""Rules 260 to 282 and 288 to 297: a file attached to a product, a project, an issue or a review is a plain file on
main of the state repository at assets/FOLDER/NAME/FILE, added by one commit and never changed by CoDuck; its name
is made from the name given, its size is at most 5,242,880 bytes, and it is the latest activity of its thing. The
server takes it as the bytes of an upload, refusing a length over the limit before the body comes, and serves it at
the same address, as an image for four suffixes and to download for every other; `coduck THING attach` writes it from a
file and prints the Markdown that links it. The format of the state repository stays 1."""

import http.client
import json
import socket
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

from test_watch import Watch, group_left, line

import assetcases as ac
import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, REVIEWER, VERSION, Response, answered, rival_git
from statecases import F, Link, Submodule

ISSUE = ac.ISSUE
OTHER = "13-the-pager-skips-a-page"
THIRD = "14-the-cards-flicker"
PROJECT = "1-the-feed"
PRODUCT = sf.REVIEWED_PRODUCT
NO_STATE = f"{F}\nproduct: {PRODUCT}\n{F}\n# No state\n"
FILES = sf.REVIEWED | {
    f"projects/{PROJECT}.md": sf.project("The feed", issues=[ISSUE]),
    f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo"),
    f"issues/{OTHER}.md": sf.issue("The pager skips a page", state="todo"),
    f"issues/{THIRD}.md": sf.issue("The cards flicker", state="todo"),
}
# Bytes as a picture holds them, line ends and a NUL among them, which CoDuck stores and serves as they are.
PICTURE = b"\x89PNG\r\n\x1a\n\x00an invented picture of the board\r\n"
NOTES = b"Notes on the feed.\n"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>\n'
SESSION = "board-session"
WATCHER = "backlog-session"
TOO_BIG = "a file attached holds at most 5,242,880 bytes (5 MB), and {} holds {:,}"
EMPTY = "the file is empty, so there is nothing to attach"
NO_LENGTH = "an upload carries its length in Content-Length"
SHORTER = "the request body is shorter than its Content-Length"
SERVED = ("content-type", "content-disposition", "x-content-type-options", "content-security-policy", "cross-origin-resource-policy", "cache-control")


def upload(server, folder: str, name: str, data: bytes, given: str | None = "crash.png", kind: str | None = None, write_header: bool = True, host: str | None = None) -> Response:
    """Posts the bytes as they are to the upload route of the thing, with the name given in the query, none for None,
    and the Content-Type given."""
    path = f"/api/{folder}/{name}/assets" + ("" if given is None else f"?name={quote(given, safe='')}")
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=30)
    try:
        conn.putrequest("POST", path, skip_host=True, skip_accept_encoding=True)
        conn.putheader("Host", host or f"127.0.0.1:{server.port}")
        if write_header:
            conn.putheader("X-Coduck", "1")
        if kind is not None:
            conn.putheader("Content-Type", kind)
        conn.putheader("Content-Length", str(len(data)))
        conn.endheaders(data)
        answer = conn.getresponse()
        return answered("POST", answer.status, answer.read(), dict(answer.getheaders()))
    finally:
        conn.close()


def head(server, path: str, length: int | None) -> bytes:
    lines = [f"POST {path} HTTP/1.1", f"Host: 127.0.0.1:{server.port}", "X-Coduck: 1", *([] if length is None else [f"Content-Length: {length}"])]
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


def raw(server, sent: bytes, close: bool = False, timeout: float = 10) -> tuple[int, dict]:
    """Sends the bytes over a socket of its own, closing its side when close says so, and answers the status and the
    JSON of the answer, which the server ends by closing the connection."""
    with socket.create_connection(("127.0.0.1", server.port), timeout=timeout) as conn:
        conn.sendall(sent)
        if close:
            conn.shutdown(socket.SHUT_WR)
        got = b""
        while chunk := conn.recv(65536):
            got += chunk
    status_line, _, rest = got.partition(b"\r\n")
    body = rest.partition(b"\r\n\r\n")[2]
    return int(status_line.split()[1]), json.loads(body) if body else {}


def blob(store: Path, path: str) -> bytes:
    return sf.git_bytes(store, "cat-file", "blob", f"{sf.MAIN}:{path}")


def assets_of(store: Path, folder: str, name: str) -> dict[str, bytes]:
    """The files of a thing's folder of assets on main, by name, with their bytes."""
    prefix = ac.path_of(folder, name, "")
    return {path.removeprefix(prefix): blob(store, path) for path in sf.entries_at(store) if path.startswith(prefix)}


def rows(server, folder: str) -> dict[str, dict]:
    return {row["name"]: row for row in server.get(f"/api/{folder}").expect_ok().json[folder]}


def opened(repo, coduck, note) -> str:
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


def answer(folder: str, name: str, file: str, version: str | None, wrote: bool = True) -> dict:
    """What an upload answers, rule 291."""
    image = "." in file and file.rpartition(".")[2] in ac.IMAGES
    return {
        "version": version,
        "path": f"assets/{folder}/{name}/{file}",
        "link": f"/assets/{folder}/{name}/{file}",
        "markdown": ac.markdown(folder, name, file),
        "name": file,
        "image": image,
        "wrote": wrote,
    }


def test_a_given_name_is_made_into_one_that_follows_the_rule(server, coduck, isolated, tmp_path):
    by_route = {f"{n}-route-{n}": case for n, case in enumerate(ac.NAMES, start=1)}
    # The command takes the base name of a file, so a name with a slash, or none, is the route's alone.
    by_command = {f"{n}-command-{n}": case for n, case in enumerate([case for case in ac.NAMES if case[1] and "/" not in case[1]], start=1)}
    sf.seed(isolated, sf.REVIEWED | {f"issues/{name}.md": sf.issue(name, state="todo") for name in by_route} | {f"projects/{name}.md": sf.project(name) for name in by_command})
    uploaded = {name: upload(server, "issues", name, f"the bytes of {name}".encode(), given=given) for name, (_, given, _) in by_route.items()}
    attached = {}
    for name, (_, given, _) in by_command.items():
        folder = tmp_path / "given" / name
        folder.mkdir(parents=True)
        (folder / str(given)).write_bytes(f"the bytes of {name}".encode())
        attached[name] = coduck(folder, "project", "attach", name, str(given))

    assert {name: (found.status, (found.json or {}).get("name")) for name, found in uploaded.items()} == {name: (200, made) for name, (_, _, made) in by_route.items()}
    assert {name: (found.status, found.out, found.err) for name, found in attached.items()} == {name: (0, ac.markdown("projects", name, made) + "\n", "") for name, (_, _, made) in by_command.items()}
    assert [made for _, _, made in ac.NAMES if not ac.STORED.fullmatch(made) or len(made) > ac.LONGEST] == []


def test_a_name_held_in_any_case_with_other_bytes_takes_the_next_number(server, isolated):
    cases = {f"{n}-held-{n}": case for n, case in enumerate(ac.NUMBERED, start=1)}
    sf.seed(isolated, FILES | {f"issues/{name}.md": sf.issue(name, state="todo") for name in cases})
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"assets/issues/{name}/{held}": f"held by hand in {name}\n" for name, (_, names, _, _) in cases.items() for held in names})
    before = sf.entries_at(store)

    answers = {name: upload(server, "issues", name, f"other bytes for {name}".encode(), given=made) for name, (_, _, made, _) in cases.items()}
    # Replacing an asset is a new file and a changed link: every file before it stays as it is.
    replaced = [upload(server, "issues", ISSUE, data, given="crash.png").json["name"] for data in (b"the first shot", b"the second shot", b"the third shot")]
    after = sf.entries_at(store)

    assert {name: (found.status, found.json["name"], found.json["wrote"]) for name, found in answers.items()} == {name: (200, stored, True) for name, (_, _, _, stored) in cases.items()}
    assert replaced == ["crash.png", "crash-2.png", "crash-3.png"]
    assert assets_of(store, "issues", ISSUE) == {"crash.png": b"the first shot", "crash-2.png": b"the second shot", "crash-3.png": b"the third shot"}
    assert {path: entry for path, entry in after.items() if path in before} == before


def test_bytes_the_folder_holds_already_attach_nothing_and_answer_that_file(server, coduck, isolated, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    first = upload(server, "issues", ISSUE, PICTURE, given="crash.png").expect_ok().json
    held = sf.head(store)
    by_route = upload(server, "issues", ISSUE, PICTURE, given="Another name.png")
    (tmp_path / "again.png").write_bytes(PICTURE)
    by_command = coduck(tmp_path, "issue", "attach", "12", "again.png")
    unchanged = sf.main(store)
    # Other bytes under that name are a new file, and so are those bytes in another thing's folder.
    elsewhere = upload(server, "issues", OTHER, PICTURE, given="crash.png")
    # Bytes held under a name of no rule, as a hand may put there, are no file of rule 264 and attach as any other.
    sf.hand_commit(store, {f"assets/issues/{THIRD}/Shot.PNG": PICTURE})
    beside_a_hand = upload(server, "issues", THIRD, PICTURE, given="shot.png")

    assert first == answer("issues", ISSUE, "crash.png", g.version_of(store, held))
    assert (by_route.status, by_route.json) == (200, answer("issues", ISSUE, "crash.png", g.version_of(store, held), wrote=False))
    assert (by_command.status, by_command.out, by_command.err) == (0, ac.markdown("issues", ISSUE, "crash.png") + "\n", "")
    assert unchanged == held
    assert assets_of(store, "issues", ISSUE) == {"crash.png": PICTURE}
    assert (elsewhere.json["name"], elsewhere.json["wrote"]) == ("crash.png", True)
    assert (beside_a_hand.json["name"], beside_a_hand.json["wrote"]) == ("shot-2.png", True)


def test_exactly_the_limit_is_taken_and_one_byte_more_or_an_empty_file_is_refused(server, coduck, isolated, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    at_the_limit = upload(server, "issues", ISSUE, b"a" * ac.LIMIT, given="full.bin")
    before = sf.main(store)
    one_more = upload(server, "issues", ISSUE, b"b" * (ac.LIMIT + 1), given="over.bin")
    empty = upload(server, "issues", ISSUE, b"", given="empty.bin")
    files = {"full.bin": b"c" * ac.LIMIT, "over.bin": b"d" * (ac.LIMIT + 1), "empty.bin": b""}
    for file, data in files.items():
        (tmp_path / file).write_bytes(data)
    by_command = {file: coduck(tmp_path, "issue", "attach", OTHER, file) for file in files}

    assert (at_the_limit.status, at_the_limit.json["name"]) == (200, "full.bin")
    assert len(blob(store, f"assets/issues/{ISSUE}/full.bin")) == ac.LIMIT
    assert [(one_more.status, one_more.json), (empty.status, empty.json)] == [(413, {"error": TOO_BIG.format("this one", ac.LIMIT + 1)}), (400, {"error": EMPTY})]
    assert {file: (found.status, found.out, found.err) for file, found in by_command.items()} == {
        "full.bin": (0, ac.markdown("issues", OTHER, "full.bin") + "\n", ""),
        "over.bin": (1, "", f"coduck: {TOO_BIG.format('over.bin', ac.LIMIT + 1)}\n"),
        "empty.bin": (1, "", f"coduck: {EMPTY}\n"),
    }
    assert set(assets_of(store, "issues", ISSUE)) == {"full.bin"}
    assert g.commit_info(store, sf.MAIN).parents == [before]


def test_an_attach_is_one_commit_that_adds_one_file_with_its_subject_author_and_side(server, coduck, isolated, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    (tmp_path / "crash.png").write_bytes(PICTURE)
    (tmp_path / "plan.pdf").write_bytes(b"%PDF an invented plan\n")
    steps = [
        (lambda: coduck.ok(tmp_path, "issue", "attach", "12", "crash.png"), f"assets/issues/{ISSUE}/crash.png", PICTURE, AGENT, "agent", f"attach crash.png to issue {ISSUE}"),
        (lambda: upload(server, "projects", PROJECT, NOTES, given="Notes.TXT").expect_ok(), f"assets/projects/{PROJECT}/notes.txt", NOTES, REVIEWER, "reviewer", f"attach notes.txt to project {PROJECT}"),
        (lambda: coduck.ok(tmp_path, "-n", SESSION, "product", "attach", "1", "plan.pdf"), f"assets/products/{PRODUCT}/plan.pdf", b"%PDF an invented plan\n", SESSION, "agent", f"attach plan.pdf to product {PRODUCT}"),
    ]
    seen, wanted = [], []

    for act, path, data, by, role, subject in steps:
        before, old = sf.entries_at(store), sf.main(store)
        act()
        commit = g.commit_info(store, sf.MAIN)
        after = sf.entries_at(store)
        kept = {entry: found for entry, found in after.items() if entry in before} == before
        seen.append((commit.parents, commit.author_name, commit.committer_name, st.without_action(commit.message), set(after) - set(before), kept, after[path][:2], blob(store, path)))
        wanted.append(([old], by, by, f"{subject}\n\nRole: {role}\nCoduck: {VERSION}\n", {path}, True, ("100644", "blob"), data))

    assert seen == wanted
    assert blob(store, "format") == b"1\n"


def test_a_thing_takes_assets_while_its_file_or_its_ref_is_there_read_or_not(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, FILES | {"issues/i1-no-state.md": NO_STATE, "issues/notes.md": sf.issue("Notes"), "issues/15-taken-away.md": sf.issue("Taken away", state="todo")})
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    older = "9-an-older-review"
    g.git(store, "update-ref", g.review_ref(older), g.commit_of(store, g.review_ref(name)), "")
    record = g.read_review(store, name).review
    g.rewrite_review(store, older, {k: v for k, v in record.items() if k not in g.OF_THE_STORE + g.OF_FORMAT_9} | {"format": 7, "repo": repo.name, "base": g.full_ref(record["base"])})
    gone = coduck.opened(coduck(g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file"), "review", "new", note("# Add an unrelated file\n")))
    kept = upload(server, "reviews", gone, PICTURE, given="kept.png").expect_ok().json["link"]
    g.git(store, "update-ref", "-d", g.review_ref(gone), g.commit_of(store, g.review_ref(gone)))
    sf.hand_commit(store, {"issues/15-taken-away.md": None})
    (tmp_path / "flame.svg").write_bytes(SVG)

    taken = {(folder, thing): upload(server, folder, thing, f"{folder} {thing}".encode(), given="notes.txt") for folder, thing in [("products", PRODUCT), ("projects", PROJECT), ("issues", ISSUE), ("issues", "i1-no-state"), ("reviews", name), ("reviews", older)]}
    refused = {
        ("issues", "15-taken-away"): "there is no issue 15-taken-away",
        ("issues", "notes"): "there is no issue notes",
        ("issues", "12"): "there is no issue 12",
        ("projects", "9-nothing"): "there is no project 9-nothing",
        ("products", "9-nothing"): "there is no product 9-nothing",
        ("reviews", gone): f"there is no review {gone}",
        ("reviews", "99-nothing"): "there is no review 99-nothing",
    }
    answers = {key: upload(server, *key, PICTURE, given="crash.png") for key in refused}
    other_folder = upload(server, "notes", ISSUE, PICTURE, given="crash.png")
    by_command = coduck(tmp_path, "review", "attach", "-r", gone, "flame.svg")
    served = server.get(kept)

    assert {key: (found.status, found.json["name"]) for key, found in taken.items()} == dict.fromkeys(taken, (200, "notes.txt"))
    assert {key: (found.status, found.json) for key, found in answers.items()} == {key: (404, {"error": words}) for key, words in refused.items()}
    assert (other_folder.status, other_folder.json) == (404, {"error": f"nothing at POST /api/notes/{ISSUE}/assets"})
    assert (by_command.status, by_command.out, by_command.err) == (1, "", f"coduck: there is no review {gone}: a review is named in full, by its branch, or by its branch and round, and one opened before 1.5.0 by its id or by its words, as coduck review list prints them\n")
    # The folder of a review whose ref a hand deleted stays, and its files are served where a text links them.
    assert (served.status, served.body) == (200, PICTURE)


BOARD = sf.REVIEWED | {
    "projects/1-the-board.md": sf.project("The board", issues=["1-draw-the-board"]),
    "projects/2-the-pager.md": sf.project("The pager", issues=["3-page-the-rows"]),
    "issues/1-draw-the-board.md": sf.issue("Draw the board", state="todo", children=["2-draw-the-cards"]),
    "issues/2-draw-the-cards.md": sf.issue("Draw the cards", state="todo"),
    "issues/3-page-the-rows.md": sf.issue("Page the rows", state="todo"),
}


def test_attaching_is_activity_of_its_issue_its_projects_and_its_review_and_a_changed_file_is_none(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, BOARD)
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    products = rows(server, "products")
    t0 = sf.stamp(sf.T0)

    upload(server, "issues", "2-draw-the-cards", PICTURE).expect_ok()
    on_child = sf.stamp(g.author_time(store, sf.MAIN), REVIEWER, "reviewer")
    issues, projects = rows(server, "issues"), rows(server, "projects")
    g.wait_past(g.author_time(store, sf.MAIN))
    (tmp_path / "plan.pdf").write_bytes(b"%PDF the plan of the pager\n")
    coduck.ok(tmp_path, "project", "attach", "2", "plan.pdf")
    on_pager = sf.stamp(g.author_time(store, sf.MAIN), AGENT, "agent")
    pager = rows(server, "projects")["2-the-pager"]
    g.wait_past(g.author_time(store, sf.MAIN))
    upload(server, "reviews", name, SVG, given="flame.svg").expect_ok()
    on_review = datetime.fromtimestamp(g.author_time(store, sf.MAIN), UTC)
    review_activity = datetime.fromisoformat(server.entry(name)["activity"])
    upload(server, "products", PRODUCT, NOTES, given="notes.txt").expect_ok()
    products_after = rows(server, "products")
    # A change by hand of an attached file moves nothing, while a file a hand adds is an attach as any other.
    later = int(time.time()) + 3600
    sf.hand_commit(store, {"assets/issues/2-draw-the-cards/crash.png": b"changed by hand"}, when=later)
    after_a_change = rows(server, "issues")["2-draw-the-cards"]
    sf.hand_commit(store, {"assets/issues/3-page-the-rows/by-hand.txt": "Added by hand.\n"}, when=later + 60)
    after_an_add = rows(server, "issues")["3-page-the-rows"], rows(server, "projects")["2-the-pager"]

    assert {n: (row["changed"], row["activity"]) for n, row in issues.items()} == {"1-draw-the-board": (t0, t0), "2-draw-the-cards": (t0, on_child), "3-page-the-rows": (t0, t0)}
    assert {n: (row["active"], row["activity"]) for n, row in projects.items()} == {"1-the-board": (t0, on_child), "2-the-pager": (t0, t0)}
    assert (pager["changed"], pager["activity"]) == (t0, on_pager)
    assert review_activity == on_review
    assert products_after == products
    assert (after_a_change["changed"], after_a_change["activity"]) == (t0, on_child)
    assert [row["activity"] for row in after_an_add] == [sf.stamp(later + 60), sf.stamp(later + 60)]


def test_the_watch_prints_an_attach_to_an_issue_and_to_a_review_and_nothing_for_a_changed_file(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    # The watch starts at the second of the first attach, which the open of the review must not share.
    g.wait_past(g.author_time(store, g.review_ref(name)))
    first = upload(server, "issues", ISSUE, PICTURE).expect_ok().json
    running = Watch(coduck.command("-n", WATCHER, "watch", "-s", sf.iso(g.author_time(store, sf.MAIN))), tmp_path, None)
    try:
        seen = [(running.next(), line(store, sf.MAIN, "issue", ISSUE, "attach", REVIEWER, "reviewer", asset=first["link"], state="todo", product=PRODUCT, labels=[]))]
        # An attach to a project or a product and a change by hand of an attached file print nothing, so the next
        # line is the review's.
        upload(server, "projects", PROJECT, NOTES, given="notes.txt").expect_ok()
        upload(server, "products", PRODUCT, NOTES, given="notes.txt").expect_ok()
        sf.hand_commit(store, {f"assets/issues/{ISSUE}/crash.png": b"changed by hand"}, when=None)
        (tmp_path / "flame.svg").write_bytes(SVG)
        coduck.ok(tmp_path, "review", "attach", "-r", name, "flame.svg")
        link = ac.address_of("reviews", name, "flame.svg")
        seen.append((running.next(), line(store, sf.MAIN, "review", name, "attach", AGENT, "agent", asset=link, status="needs-input", product=PRODUCT, labels=[])))
        sf.hand_commit(store, {f"assets/issues/{ISSUE}/by-hand.txt": "Added by hand.\n"}, when=None)
        link = f"/assets/issues/{ISSUE}/by-hand.txt"
        seen.append((running.next(), line(store, sf.MAIN, "issue", ISSUE, "attach", sf.HAND, None, asset=link, state="todo", product=PRODUCT, labels=[])))
        ended = running.interrupt()
    finally:
        running.stop()

    assert [shown for shown, _ in seen] == [wanted for _, wanted in seen]
    assert (ended.status, ended.rest, group_left(running.proc.pid)) == (130, [], [])


def test_an_attach_is_no_news_for_wait_and_ends_no_approval(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, sf.REVIEWED)
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    server.post_all(name, "approve").expect_ok()
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    tip = g.commit_of(store, g.review_ref(name))
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", tip, "-t", "4")
    (tmp_path / "flame.svg").write_bytes(SVG)

    upload(server, "reviews", name, PICTURE).expect_ok()
    coduck.ok(tmp_path, "review", "attach", "-r", name, "flame.svg")
    woke = coduck.finish(waiting, timeout=20)

    assert (woke.status, woke.out) == (1, "")
    assert g.commit_of(store, g.review_ref(name)) == tip
    assert server.entry(name)["status"] == "ready"
    assert set(assets_of(store, "reviews", name)) == {"crash.png", "flame.svg"}


def test_the_command_prints_the_markdown_and_refuses_in_words(repo, coduck, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    shot = "Screenshot 2026-12-04 at 10.15.32.png"
    files = {shot: PICTURE, "flame.svg": SVG, "empty.txt": b"", "copy.png": PICTURE}
    for file, data in files.items():
        (tmp_path / file).write_bytes(data)
    with (tmp_path / "dump.parquet").open("wb") as dump:
        dump.truncate(9_437_184)
    made = "screenshot-2026-12-04-at-10.15.32.png"

    printed = {
        "an image, the issue by its id": coduck(tmp_path, "issue", "attach", "12", shot),
        "under another name, the review by its id": coduck(tmp_path, "-n", SESSION, "review", "attach", "-r", g.BRANCH, "flame.svg"),
        "the same bytes, the issue by its words": coduck(tmp_path, "issue", "attach", "the-board-forgets-its-filter", "copy.png"),
    }
    after = sf.main(store)
    refused = {
        "too big": coduck(tmp_path, "issue", "attach", "12", "dump.parquet"),
        "empty": coduck(tmp_path, "issue", "attach", "12", "empty.txt"),
        "no such issue": coduck(tmp_path, "issue", "attach", "99", shot),
    }
    no_file = coduck(tmp_path, "issue", "attach", "12", "gone.png")
    wrong = {
        "a kind of no thing": coduck(tmp_path, "thing", "attach", "12", shot),
        "no file": coduck(tmp_path, "issue", "attach", "12"),
        "an option of its own": coduck(tmp_path, "issue", "attach", "-w", "12", shot),
    }

    assert {what: (found.status, found.out, found.err) for what, found in printed.items()} == {
        "an image, the issue by its id": (0, f"![{made}](/assets/issues/{ISSUE}/{made})\n", ""),
        "under another name, the review by its id": (0, f"[flame.svg]({ac.address_of('reviews', name, 'flame.svg')})\n", ""),
        "the same bytes, the issue by its words": (0, f"![{made}](/assets/issues/{ISSUE}/{made})\n", ""),
    }
    assert [g.commit_info(store, rev).message.partition("\n")[0] for rev in (f"{sf.MAIN}~1", sf.MAIN)] == [f"attach {made} to issue {ISSUE}", f"attach flame.svg to review {name}"]
    assert g.commit_info(store, sf.MAIN).author_name == SESSION
    assert {what: (found.status, found.out, found.err) for what, found in refused.items()} == {
        "too big": (1, "", f"coduck: {TOO_BIG.format('dump.parquet', 9_437_184)}\n"),
        "empty": (1, "", f"coduck: {EMPTY}\n"),
        "no such issue": (1, "", "coduck: there is no issue 99\n"),
    }
    # The words of a file it cannot read are the system's.
    assert (no_file.status, no_file.out, no_file.err.startswith("coduck: "), "gone.png" in no_file.err) == (1, "", True, True)
    assert {what: (found.status, found.out) for what, found in wrong.items()} == dict.fromkeys(wrong, (2, ""))
    assert sf.main(store) == after


def branch_review(repo, coduck, note, branch: str) -> str:
    """A review of a branch of its own, opened in its own worktree."""
    worktree = g.branch_worktree(repo, branch, {"extra.txt": "extra\n"}, "Add an unrelated file")
    return coduck.opened(coduck(worktree, "review", "new", note("# Add an unrelated file\n")))


def files_under(store: Path, folder: str) -> dict[str, bytes]:
    """The files of a folder of assets on main, by the rest of their paths, with their bytes."""
    return {path.removeprefix(f"{folder}/"): blob(store, path) for path in sf.entries_at(store) if path.startswith(f"{folder}/")}


def test_a_file_attached_to_a_review_named_by_its_branch_lives_under_the_path_of_its_ref(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    name = branch_review(repo, coduck, note, "fix/null-arrays")
    shorter = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    old = g.named_before(store, branch_review(repo, coduck, note, "second"))
    folder = f"assets/branches/{PRODUCT}/fix/null-arrays/@1"
    link = f"/assets/branches/{PRODUCT}/fix/null-arrays/%401"
    g.wait_past(g.author_time(store, g.review_ref(old)))
    (tmp_path / "flame.svg").write_bytes(SVG)

    uploaded = upload(server, "reviews", quote(name, safe=""), PICTURE, given="shot.png")
    attached = coduck(tmp_path, "review", "attach", "-r", "fix/null-arrays", "flame.svg")
    on_review = datetime.fromtimestamp(g.author_time(store, sf.MAIN), UTC)
    subject = g.commit_info(store, sf.MAIN).message.partition("\n")[0]
    beside = [upload(server, "reviews", thing, NOTES, given="notes.txt") for thing in (shorter, old)]
    served = server.get(f"{link}/shot.png")

    assert {key: value for key, value in uploaded.json.items() if key != "version"} == {
        "path": f"{folder}/shot.png",
        "link": f"{link}/shot.png",
        "markdown": f"![shot.png]({link}/shot.png)",
        "name": "shot.png",
        "image": True,
        "wrote": True,
    }
    assert (sf.outcome(attached), subject) == ((0, f"[flame.svg]({link}/flame.svg)\n", ""), f"attach flame.svg to review {name}")
    assert [(answer.status, answer.json["path"]) for answer in beside] == [(200, f"assets/branches/{PRODUCT}/{g.BRANCH}/@1/notes.txt"), (200, f"assets/reviews/{old}/notes.txt")]
    assert files_under(store, folder) == {"shot.png": PICTURE, "flame.svg": SVG}
    assert files_under(store, f"assets/branches/{PRODUCT}/{g.BRANCH}/@1") == {"notes.txt": NOTES}
    assert (served.status, served.body) == (200, PICTURE)
    # An attach to another review moves nothing of this one's activity.
    assert datetime.fromisoformat(server.entry(name)["activity"]) == on_review


def test_a_file_attached_to_a_branch_with_a_hash_downloads_by_its_address(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    hashed, escaped = branch_review(repo, coduck, note, "fix#1"), branch_review(repo, coduck, note, "a%2Fb")
    g.wait_past(g.author_time(store, g.review_ref(escaped)))

    made = {name: upload(server, "reviews", quote(name, safe=""), PICTURE, given="shot.png").expect_ok().json for name in (hashed, escaped)}
    on_review = datetime.fromtimestamp(g.author_time(store, sf.MAIN), UTC)
    links = {hashed: f"/assets/branches/{PRODUCT}/fix%231/%401/shot.png", escaped: f"/assets/branches/{PRODUCT}/a%252Fb/%401/shot.png"}
    served = {name: server.get(link) for name, link in links.items()}
    # Unencoded, the hash starts a fragment and the %2F stands for a slash, and neither address is the file's.
    unencoded = [server.get(f"/assets/branches/{PRODUCT}/fix#1/%401/shot.png"), server.get(f"/assets/branches/{PRODUCT}/a%2Fb/%401/shot.png")]

    assert {name: (found["path"], found["link"]) for name, found in made.items()} == {
        hashed: (f"assets/branches/{PRODUCT}/fix#1/@1/shot.png", links[hashed]),
        escaped: (f"assets/branches/{PRODUCT}/a%2Fb/@1/shot.png", links[escaped]),
    }
    assert {name: (answer.status, answer.body) for name, answer in served.items()} == dict.fromkeys(links, (200, PICTURE))
    assert [answer.status for answer in unencoded] == [404, 404]
    assert datetime.fromisoformat(server.entry(escaped)["activity"]) == on_review


def test_the_upload_refuses_a_length_over_the_limit_before_the_body_comes(server, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    before = sf.main(store)
    path = f"/api/issues/{ISSUE}/assets?name=big.bin"
    lengths = (ac.LIMIT + 1, 9_437_184, 64 * 2**20 + 1)
    answers, took = {}, {}

    for length in lengths:
        started = time.monotonic()
        # The headers alone: a server that waited for the body would never answer before the socket's timeout.
        answers[length] = raw(server, head(server, path, length), timeout=5)
        took[length] = time.monotonic() - started

    assert answers == {length: (413, {"error": TOO_BIG.format("this one", length)}) for length in lengths}
    assert [length for length, seconds in took.items() if seconds > 3] == []
    assert sf.main(store) == before


def test_the_upload_needs_x_coduck_and_a_content_length(server, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    before = sf.main(store)
    path = f"/api/issues/{ISSUE}/assets?name=crash.png"

    answers = {
        "no X-Coduck": upload(server, "issues", ISSUE, PICTURE, write_header=False),
        "another Host": upload(server, "issues", ISSUE, PICTURE, host="example.test"),
        "an empty file": upload(server, "issues", ISSUE, b""),
    }
    no_length = raw(server, head(server, path, None), close=True)
    unwritten = sf.main(store)
    sf.hand_commit(store, {"assets": "A file where the folder of assets goes.\n"})
    no_folder = upload(server, "issues", ISSUE, PICTURE)
    sf.hand_commit(store, {"assets": None, "format": "2\n"})
    unreadable = [upload(server, "issues", ISSUE, PICTURE), server.get(f"/assets/issues/{ISSUE}/crash.png")]

    assert {what: (found.status, found.json) for what, found in answers.items()} == {
        "no X-Coduck": (403, {"error": "a write must carry the header X-Coduck: 1"}),
        "another Host": (403, {"error": "the Host header must name this server"}),
        "an empty file": (400, {"error": EMPTY}),
    }
    assert no_length == (411, {"error": NO_LENGTH})
    assert unwritten == before
    assert (no_folder.status, no_folder.json) == (409, {"error": f"assets/issues/{ISSUE}/crash.png is not written: assets is no folder"})
    words = f"the state repository {store} is in format 2, written by a newer CoDuck; this version reads and writes format 1 alone"
    assert [(found.status, found.json) for found in unreadable] == [(409, {"error": words})] * 2


def test_the_upload_answers_the_link_and_the_markdown(server, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    sent = [("issues", ISSUE, PICTURE, "crash.png"), ("projects", PROJECT, NOTES, "notes.txt"), ("products", PRODUCT, SVG, "Flame.SVG")]
    answers, versions = [], []

    for folder, name, data, given in sent:
        found = upload(server, folder, name, data, given=given)
        answers.append((found.status, found.json))
        versions.append(g.version_of(store, sf.MAIN))
    served = [server.get(found["link"]).body for _, found in answers]

    assert answers == [
        (200, answer("issues", ISSUE, "crash.png", versions[0])),
        (200, answer("projects", PROJECT, "notes.txt", versions[1])),
        (200, answer("products", PRODUCT, "flame.svg", versions[2])),
    ]
    assert served == [data for _, _, data, _ in sent]


def test_a_nameless_upload_is_named_pasted_with_the_suffix_of_its_image_type(server, isolated):
    things = {f"{n}-pasted-{n}": case for n, case in enumerate(ac.NAMELESS, start=1)}
    sf.seed(isolated, FILES | {f"issues/{name}.md": sf.issue(name, state="todo") for name in things})

    nameless = {name: upload(server, "issues", name, f"pasted into {name}".encode(), given=None, kind=kind) for name, (kind, _) in things.items()}
    # The type names a suffix only for a file without a name.
    named = upload(server, "issues", ISSUE, PICTURE, given="shot", kind="image/png")

    assert {name: (found.status, found.json["name"], found.json["image"]) for name, found in nameless.items()} == {name: (200, made, made != "pasted") for name, (_, made) in things.items()}
    assert (named.status, named.json["name"], named.json["image"], named.json["markdown"]) == (200, "shot", False, f"[shot](/assets/issues/{ISSUE}/shot)")


def test_two_uploads_of_one_name_at_once_take_two_names(coduck, start_server, isolated, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    for folder, data in (("other", b"the rival's picture"), ("same", PICTURE)):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "crash.png").write_bytes(data)
    # Each rival attaches just before the server's first update of main, so the server's upload is made again.
    other_env, other_ran = rival_git(tmp_path / "other", tmp_path, "issue", "attach", ISSUE, tmp_path / "other" / "crash.png")
    same_env, same_ran = rival_git(tmp_path / "same", tmp_path, "issue", "attach", OTHER, tmp_path / "same" / "crash.png")

    other_bytes = upload(start_server(other_env), "issues", ISSUE, PICTURE)
    same_bytes = upload(start_server(same_env), "issues", OTHER, PICTURE)
    after_the_same = sf.head(store)
    server = start_server()
    found: dict[bytes, Response] = {}
    together = threading.Barrier(2)

    def send(data: bytes) -> None:
        together.wait(timeout=30)
        found[data] = upload(server, "issues", THIRD, data)

    racing = [threading.Thread(target=send, args=(data,)) for data in (b"one picture", b"another picture")]
    for thread in racing:
        thread.start()
    for thread in racing:
        thread.join(timeout=30)

    assert (other_ran.exists(), same_ran.exists()) == (True, True)
    assert (other_bytes.status, other_bytes.json["name"], other_bytes.json["wrote"]) == (200, "crash-2.png", True)
    assert assets_of(store, "issues", ISSUE) == {"crash.png": b"the rival's picture", "crash-2.png": PICTURE}
    # The same bytes, found on the new main, answer the rival's file and write nothing.
    assert (same_bytes.status, same_bytes.json) == (200, answer("issues", OTHER, "crash.png", g.version_of(store, after_the_same), wrote=False))
    assert g.commit_info(store, after_the_same).author_name == "rival-agent"
    assert assets_of(store, "issues", OTHER) == {"crash.png": PICTURE}
    assert [thread.is_alive() for thread in racing] == [False, False]
    assert sorted(both.json["name"] for both in found.values()) == ["crash-2.png", "crash.png"]
    assert assets_of(store, "issues", THIRD) == {both.json["name"]: data for data, both in found.items()}


def test_an_upload_while_another_writer_moves_main_loses_neither(start_server, isolated, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    env, ran = rival_git(tmp_path, tmp_path, "issue", "set", ISSUE, "state", "paused")

    found = upload(start_server(env), "issues", ISSUE, PICTURE)
    attach = g.commit_info(store, sf.MAIN)

    assert (ran.exists(), found.status, found.json.get("name"), found.json.get("version")) == (True, 200, "crash.png", g.version_of(store, attach.sha))
    rival = g.commit_info(store, attach.parents[0])
    assert (rival.author_name, rival.message.partition("\n")[0]) == ("rival-agent", f"set state of issue {ISSUE} to paused")
    assert g.changed_paths(store, attach.sha) == {f"assets/issues/{ISSUE}/crash.png"}
    assert sf.files_at(store)[f"issues/{ISSUE}.md"] == sf.issue("The board forgets its filter", state="paused")


def test_a_length_shorter_than_the_body_attaches_only_those_bytes(server, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)

    shorter = raw(server, head(server, f"/api/issues/{ISSUE}/assets?name=crash.png", 5) + b"FIRST and the bytes behind them")
    before = sf.main(store)
    # A length longer than the bytes that come, from a client that then closes its side, writes nothing.
    longer = raw(server, head(server, f"/api/issues/{ISSUE}/assets?name=more.png", 100) + b"ten bytes!", close=True)

    assert (shorter[0], shorter[1]["name"], shorter[1]["wrote"]) == (200, "crash.png", True)
    assert assets_of(store, "issues", ISSUE) == {"crash.png": b"FIRST"}
    assert longer == (400, {"error": SHORTER})
    assert sf.main(store) == before


def served(kind: str | None, name: str) -> dict[str, str | None]:
    """The headers of a download, rules 294 and 295, by their names in lower case."""
    return {
        "content-type": kind or "application/octet-stream",
        "content-disposition": None if kind else f"attachment; filename*=UTF-8''{quote(name, safe='')}",
        "x-content-type-options": "nosniff",
        "content-security-policy": "sandbox",
        "cross-origin-resource-policy": "same-origin",
        "cache-control": "no-cache",
    }


def headers_of(found: Response) -> dict[str, str | None]:
    lowered = {key.lower(): value for key, value in found.headers.items()}
    return {key: lowered.get(key) for key in SERVED}


def test_the_download_shows_four_image_types_and_downloads_every_other_file_and_an_svg(server, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    kinds = dict(ac.SUFFIXES) | {"Résumé notes.txt": None}
    files = {name: f"the bytes of {name}\n".encode() for name in kinds} | {"flame.svg": SVG}
    sf.hand_commit(store, {f"assets/issues/{ISSUE}/{name}": data for name, data in files.items()})

    got = {name: server.get(f"/assets/issues/{ISSUE}/{quote(name)}") for name in files}

    assert {name: (found.status, found.body, headers_of(found)) for name, found in got.items()} == {name: (200, files[name], served(kind, name)) for name, kind in kinds.items()}


def test_the_download_serves_only_a_plain_file_at_exactly_that_path_of_main(server, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    base = f"assets/issues/{ISSUE}"
    sf.hand_commit(
        store,
        {
            f"{base}/crash.png": PICTURE,
            f"{base}/My Shot.PNG": b"named by hand",
            f"{base}/empty.txt": b"",
            f"{base}/big.bin": b"x" * (ac.LIMIT + 1),
            f"{base}/link.png": Link("crash.png"),
            f"{base}/module.png": Submodule(),
            f"{base}/shots/inner.png": b"in a folder inside",
            f"{base}/taken.png": b"taken away later",
            "assets/issues/99-gone/kept.png": b"of an issue that is gone",
            "assets/notes/1-x/stray.png": b"under no folder of things",
            "assets/stray.png": b"directly in assets",
        },
    )
    sf.hand_commit(store, {f"{base}/taken.png": None})
    side = sf.make_commit(store, sf.tree_of(store, sf.with_files(store, sf.entries_at(store), {f"{base}/side.png": b"on another branch"})), [sf.head(store)], "Off main\n", sf.HAND, None)
    g.git(store, "update-ref", "refs/heads/side", side, "")
    whole = {
        f"/{base}/crash.png": PICTURE,
        f"/{base}/My%20Shot.PNG": b"named by hand",
        f"/{base}/empty.txt": b"",
        f"/{base}/big.bin": b"x" * (ac.LIMIT + 1),
        "/assets/issues/99-gone/kept.png": b"of an issue that is gone",
    }
    no_file = ["link.png", "module.png", "shots", "taken.png", "side.png", "CRASH.png", "cr*.png", "crash.pn%3F"]
    nothing_there = [
        f"/{base}/shots/inner.png",
        "/assets/notes/1-x/stray.png",
        "/assets/stray.png",
        f"/{base}/%2E%2E",
        f"/assets/issues/%2E%2E/{ISSUE}.md",
        f"/assets/%2E%2E/issues/{ISSUE}.md",
        f"/{base}/crash.png/",
        "/assets/issues//crash.png",
        f"/assets/issues/{ISSUE}%2Fcrash.png",
        f"/{base}/crash.png%00",
        f"/{base}/%0Acrash.png",
    ]

    shown = {address: server.get(address) for address in whole}
    missing = {file: server.get(f"/{base}/{file}") for file in no_file}
    refused = {address: server.get(address) for address in nothing_there}

    assert {address: (found.status, found.body) for address, found in shown.items()} == {address: (200, data) for address, data in whole.items()}
    assert headers_of(shown[f"/{base}/My%20Shot.PNG"])["content-type"] == "image/png"
    named = {"cr*.png": "cr*.png", "crash.pn%3F": "crash.pn?"}
    assert {file: (found.status, found.json) for file, found in missing.items()} == {file: (404, {"error": f"no file {base}/{named.get(file, file)} on main"}) for file in no_file}
    assert {address: (found.status, sorted(found.json or {})) for address, found in refused.items()} == dict.fromkeys(nothing_there, (404, ["error"]))


def test_a_state_repository_with_assets_stays_in_format_1(server, coduck, isolated, tmp_path):
    made = coduck(tmp_path, "product", "new", "-t", "CoDuck")
    store = sf.state_path(isolated)
    readme = blob(store, "README.md")
    coduck.ok(tmp_path, "issue", "new", "-p", "1", "-t", "The board forgets its filter")
    (tmp_path / "crash.png").write_bytes(PICTURE)
    coduck.ok(tmp_path, "issue", "attach", "1", "crash.png")
    top = sorted(path.partition("/")[0] for path in sf.entries_at(store))
    folders = sorted({path.split("/")[1] for path in sf.entries_at(store) if path.startswith("assets/")})
    problems = coduck(tmp_path, "state", "problems")
    # What a hand puts under assets is that hand's: it is no problem of CoDuck's, nor is a file in the place of assets.
    sf.hand_commit(store, {"assets/stray.png": b"directly in assets", "assets/notes/1-x/stray.png": b"under no folder of things", "assets/issues/1-the-board-forgets-its-filter/My Shot.PNG": b"", "assets/issues/99-gone/kept.png": b"of an issue that is gone"})
    with_strays = [coduck(tmp_path, "state", "problems"), server.get("/api/problems").expect_ok().json["problems"]]
    sf.hand_commit(store, {path: None for path in sf.entries_at(store) if path.startswith("assets/")} | {"assets": "A file where the folder goes.\n"})
    with_a_file = [coduck(tmp_path, "state", "problems"), server.get("/api/problems").expect_ok().json["problems"]]

    assert made.status == 0
    assert (blob(store, "format"), blob(store, "README.md")) == (b"1\n", readme)
    assert (sorted(set(top)), folders) == (["README.md", "assets", "format", "issues", "products"], ["issues"])
    assert [(found.status, found.out) for found in (with_strays[0], with_a_file[0])] == [(problems.status, problems.out)] * 2
    assert (with_strays[1], with_a_file[1]) == ([], [])
