"""Rule 9: the server is local only; rule 110: it has no route that reads epic and task files; and rule 127: from
1.0.0 it has no route of registered repos or of the project of a review, and the addresses of reviews by repo and
number serve nothing."""

from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from conftest import NO_HOST

LISTEN = "0A"
LOOPBACK = "0100007F"
F = "-" * 3


def listening(port: int) -> list[tuple[str, str]]:
    """The sockets listening on port, as (protocol, address in /proc/net hex)."""
    found = []
    for protocol in ("tcp", "tcp6"):
        for line in Path(f"/proc/net/{protocol}").read_text().splitlines()[1:]:
            fields = line.split()
            address, _, hex_port = fields[1].partition(":")
            if int(hex_port, 16) == port and fields[3] == LISTEN:
                found.append((protocol, address))
    return found


def test_server_binds_localhost_only(server):
    sockets = listening(server.port)

    assert server.first_line == f"listening on http://127.0.0.1:{server.port}/"
    assert sockets == [("tcp", LOOPBACK)]
    assert server.get("/api/reviews").status == 200


def test_foreign_host_header_refused(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    ref_before = g.rev_parse(store, g.review_ref(name))
    port = server.port
    foreign = [
        "evil.example",
        f"evil.example:{port}",
        f"127.0.0.2:{port}",
        f"localhost:{port + 1}",
        f"127.0.0.1:{port + 1}",
        "localhost",
        "127.0.0.1",
        NO_HOST,
    ]
    pages = ["/api/reviews", f"/api/reviews/{name}", "/", f"/reviews/{name}"]

    answers = {(str(host), page): server.get(page, host=host).status for host in foreign for page in pages}
    writes = {
        str(host): server.post(
            f"/api/reviews/{name}/actions",
            {"mode": "direct", "kind": "reply", "thread": "conversation", "body": "From another site."},
            host=host,
        ).status
        for host in foreign
    }

    assert {key: status for key, status in answers.items() if status != 403} == {}
    assert {host: status for host, status in writes.items() if status != 403} == {}
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    for host in (f"localhost:{port}", f"127.0.0.1:{port}"):
        for page in pages:
            assert server.get(page, host=host).status == 200, (host, page)


def test_write_without_header_refused(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    draft = server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft.").json["id"]
    nid = server.post(f"/api/reviews/{name}/notes", {"text": "A note."}).expect_ok().json["note"]
    refs_before = (g.refs(repo.root), g.refs(store))
    drafts_before = server.drafts(name)
    base = f"/api/reviews/{name}"
    writes = [
        ("POST", f"{base}/actions", {"mode": "direct", "kind": "reply", "thread": "conversation", "body": "No header."}),
        ("POST", f"{base}/actions", {"mode": "scratch", "kind": "reply", "thread": "conversation", "body": "No header."}),
        ("PUT", f"{base}/drafts/{draft}", {"kind": "reply", "thread": "conversation", "body": "No header."}),
        ("DELETE", f"{base}/drafts/{draft}", None),
        ("POST", f"{base}/post", {"verdict": "approve"}),
        ("POST", f"{base}/done", {}),
        ("POST", f"{base}/notes", {"text": "No header."}),
        ("PUT", f"{base}/notes/{nid}", {"text": "No header."}),
        ("DELETE", f"{base}/notes/{nid}", None),
    ]

    answers = {(method, path): server.request(method, path, body, write_header=False).status for method, path, body in writes}

    assert {key: status for key, status in answers.items() if status != 403} == {}
    assert (g.refs(repo.root), g.refs(store)) == refs_before
    assert server.drafts(name) == drafts_before

    with_header = server.act(name, "direct", "reply", thread="conversation", body="With the header.")

    assert with_header.ok, with_header.body
    assert g.read_review(store, name).messages("conversation") == ["With the header."]


def test_there_is_no_route_of_tasks(repo, coduck, server, note):
    g.commit_files(repo.worktree, {"plan/coduck.epic.md": "# CoDuck\n\n- [One](tasks/one.task.md)\n", "plan/tasks/one.task.md": f"{F}\nstate: todo\n{F}\n\n# One\n"}, "Add an epic and a task")
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    paths = [f"/api/reviews/{name}/tasks", "/api/reviews/9-not-here/tasks", f"/api/reviews/{name}/nothing-here"]

    answers = {path: server.get(path) for path in paths}

    assert {path: (a.status, a.json) for path, a in answers.items()} == {path: (404, {"error": f"nothing at GET {path}"}) for path in paths}


def test_the_routes_of_registered_repos_and_projects_of_reviews_are_gone(repo, coduck, server, note, isolated):
    name = coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    refs_before = g.refs(store)
    writes = [("DELETE", f"/api/repos/{repo.name}", None), ("POST", f"/api/reviews/{name}/project", {"project": "split-view"}), ("POST", f"/api/reviews/{name}/project", {"project": None})]
    pages = [f"/r/{repo.name}/1", f"/r/{repo.name}/1/blob/doc.md", f"/r/{repo.name}/1/thread/1a2b3c4d", f"/r/{repo.name}/1/thread/1a2b3c4d/1"]

    written = [server.request(method, path, body) for method, path, body in writes]
    read = [server.get(page) for page in pages]
    unknown = server.get(f"/nothing-here/{repo.name}/1")

    assert [(a.status, a.json) for a in written] == [(404, {"error": f"nothing at {method} {path}"}) for method, path, _ in writes]
    assert [(a.status, a.json, "Location" in a.headers) for a in read] == [(404, {"error": f"nothing at GET {page}"}, False) for page in pages]
    assert (unknown.status, unknown.json) == (404, {"error": f"nothing at GET /nothing-here/{repo.name}/1"})
    assert g.refs(store) == refs_before
    assert "project" not in g.read_review(store, name).review
    assert server.get(f"/api/reviews/{name}").status == 200
