"""Attached files where the oracle tests do not reach them: a refused upload whose body comes after its headers, a
query the upload does not take, a folder by hand that holds a name, the order of the lines of one commit in the
watch, the stamps of attaches read in one log, and a download that a dot or an encoded slash cannot lead outside its
folder."""

from __future__ import annotations

import socket

import pytest

import gitfixtures as g
import statefixtures as sf
from coduck import assets, common, watch
from coduck import git as coduck_git
from coduck import state as store

ISSUE = "12-the-board-forgets-its-filter"
FILES = sf.REVIEWED | {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", product=sf.REVIEWED_PRODUCT), "issues/13-the-pager.md": sf.issue("The pager", state="todo", product=sf.REVIEWED_PRODUCT)}
AGENT = common.Writer("ada", common.AGENT)


def sent(server, head: bytes, body: bytes = b"") -> tuple[int, bytes]:
    """The status and the whole answer of a request sent as the bytes given, the body after the headers, read to the
    end of the connection."""
    with socket.create_connection(("127.0.0.1", server.port), timeout=20) as conn:
        conn.sendall(head + body)
        got = b""
        while chunk := conn.recv(65536):
            got += chunk
    return int(got.split(b" ", 2)[1]), got


def test_a_refused_upload_whose_body_comes_after_its_headers_is_answered_and_its_body_taken_off(server, isolated):
    sf.seed(isolated, FILES)
    before = sf.main(sf.state_path(isolated))
    length = assets.LIMIT + 1
    head = f"POST /api/issues/{ISSUE}/assets?name=big.bin HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\nX-Coduck: 1\r\nContent-Length: {length}\r\n\r\n".encode()

    status, answer = sent(server, head, b"x" * length)
    after = server.get("/api/state/version").expect_ok().json["version"]

    assert (status, answer.rpartition(b"\r\n\r\n")[2]) == (413, f'{{"error": "{assets.too_large(length)}"}}'.encode())
    assert after == before


@pytest.mark.parametrize("query", ["?name=a.png&name=b.png", "?file=a.png", "?name=a.png&kind=png"])
def test_an_upload_takes_one_name_and_nothing_else_in_its_query(server, isolated, query):
    sf.seed(isolated, FILES)
    before = sf.main(sf.state_path(isolated))

    found = server.request("POST", f"/api/issues/{ISSUE}/assets{query}", "the bytes")

    assert (found.status, found.json) == (400, {"error": "an upload names its file with name, at most once, and takes nothing else in its query"})
    assert sf.main(sf.state_path(isolated)) == before


def test_a_folder_put_by_hand_under_the_name_makes_the_attach_take_the_next_number(isolated):
    sf.seed(isolated, FILES)
    sf.hand_commit(sf.state_path(isolated), {f"assets/issues/{ISSUE}/Shot.png/inside.txt": "a folder by hand\n"})

    made = assets.attach(AGENT, "issue", ISSUE, "shot.png", b"the picture")

    assert (made["name"], made["wrote"]) == ("shot-2.png", True)


def test_the_watch_tells_a_commits_file_lines_first_and_then_its_attaches_by_path(isolated):
    sf.seed(isolated, FILES)
    path = sf.state_path(isolated)
    where = store.repository()
    assert where is not None
    before = watch.tips(where)
    files = {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter, by hand", state="todo", product=sf.REVIEWED_PRODUCT), f"assets/issues/{ISSUE}/b.txt": "b\n", "assets/issues/13-the-pager/a.txt": "a\n", f"assets/issues/{ISSUE}/sub/deep.txt": "no file attached\n", "assets/notes.txt": "none either\n"}
    sf.hand_commit(path, files, message="Add files by hand\n")

    found = [(line["name"], line["event"], line.get("asset")) for line in watch.lines(where, watch.changes(where, before, watch.tips(where)), watch.Filters())]

    assert found == [(ISSUE, "file", None), (ISSUE, "attach", f"/assets/issues/{ISSUE}/b.txt"), ("13-the-pager", "attach", "/assets/issues/13-the-pager/a.txt")]


def test_the_stamps_of_attaches_are_read_in_one_log_and_a_changed_file_moves_none(isolated, monkeypatch):
    sf.seed(isolated, FILES)
    path = sf.state_path(isolated)
    sf.hand_commit(path, {f"assets/issues/{ISSUE}/a.txt": "a\n"}, when=sf.T1)
    sf.hand_commit(path, {f"assets/issues/{ISSUE}/a.txt": "changed\n", "assets/products/1-coduck/logo.png": "logo\n"}, when=sf.T2)
    calls = []
    running = coduck_git.run

    def counted(args, **kwargs):
        calls.append(args)
        return running(args, **kwargs)

    monkeypatch.setattr(coduck_git, "run", counted)

    found = assets.attached(path)

    assert found == {f"issues/{ISSUE}": store.Stamp(sf.iso(sf.T1), sf.HAND, None), "products/1-coduck": store.Stamp(sf.iso(sf.T2), sf.HAND, None)}
    assert [args for args in calls if "log" in args] == [next(args for args in calls if "log" in args)]


@pytest.mark.parametrize(
    "address",
    [
        f"/assets/issues/{ISSUE}/..%2F13-the-pager.md",
        f"/assets/issues/{ISSUE}/%2E%2E",
        f"/assets/issues/%2E%2E/{ISSUE}.md",
        "/assets/issues/./a.txt",
        f"/assets/issues/{ISSUE}/a.txt%00",
        f"/assets/issues/{ISSUE}/a.txt/",
        f"/assets/issues/{ISSUE}",
        "/assets/../issues/12-the-board-forgets-its-filter.md",
    ],
)
def test_a_download_leads_nowhere_outside_its_folder(server, isolated, address):
    sf.seed(isolated, FILES)
    sf.hand_commit(sf.state_path(isolated), {f"assets/issues/{ISSUE}/a.txt": "a\n"})

    found = server.get(address)

    assert found.status == 404
    assert found.headers.get("X-Content-Type-Options") == "nosniff"
    assert g.git(sf.state_path(isolated), "cat-file", "-t", f"{sf.MAIN}:issues/{ISSUE}.md").strip() == "blob"


@pytest.mark.parametrize("address", [f"/%61ssets/issues/{ISSUE}/", f"/assets/%69ssues/{ISSUE}/", f"/%61ssets/issues/{ISSUE.replace('-', '%2D')}/"])
def test_a_download_written_in_any_encoding_carries_every_guard(server, isolated, address):
    sf.seed(isolated, FILES)
    sf.hand_commit(sf.state_path(isolated), {f"assets/issues/{ISSUE}/a.png": b"\x89PNG a picture"})

    served = server.get(address + "%61.png")
    refused = server.get(address + "nope.png")

    assert (served.status, served.body, served.headers.get("Content-Type")) == (200, b"\x89PNG a picture", "image/png")
    assert {name: served.headers.get(name) for name in assets.GUARDS} == dict(assets.GUARDS)
    assert (refused.status, {name: refused.headers.get(name) for name in assets.GUARDS}) == (404, dict(assets.GUARDS))


@pytest.mark.parametrize("path", [f"/api/issues/{ISSUE}/%61ssets", f"/api/%69ssues/{ISSUE}/assets", f"/%61pi/issues/{ISSUE}/assets"])
def test_an_upload_written_in_any_encoding_is_refused_by_its_length_before_its_body_comes(server, isolated, path):
    sf.seed(isolated, FILES)
    before = sf.main(sf.state_path(isolated))
    length = assets.LIMIT + 1
    head = f"POST {path}?name=big.bin HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\nX-Coduck: 1\r\nContent-Length: {length}\r\n\r\n".encode()

    status, answer = sent(server, head)
    missing, _ = sent(server, f"POST {path}?name=big.bin HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\nX-Coduck: 1\r\n\r\n".encode())

    assert (status, answer.rpartition(b"\r\n\r\n")[2]) == (413, f'{{"error": "{assets.too_large(length)}"}}'.encode())
    assert missing == 411
    assert sf.main(sf.state_path(isolated)) == before
