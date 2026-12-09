"""Rules 415, 416 and 418: the pinned projects, the pinned views and the stars live in the pins ref of the state
repository, refs/coduck/pins/home, whose tree holds pins.json alone in the formats CoDuck reads and writes; the ref is
pushed, fetched and taken in with the other refs and bundled by the backup, so that a pin made on one instance shows
on another after a fetch and comes back with a restore. Each pin, unpin, pin of a view, rename, unpin of a view, star
and its removal is an entry of the log of actions and one commit on the ref, judged again on a replay: pins and stars
made on two instances stand in the order they landed, a view pinned under one name on both holds the second back, and
so does a rename over a view renamed meanwhile, each with words its writer can act on. The watch's pins digest is the
version of the ref."""

import json
from pathlib import Path
from urllib.parse import quote

import pytest
from jsonschema import Draft202012Validator

import gitfixtures as g
import joinfixtures as jf
import logfixtures as lf
import pinsfixtures as pins
import pinsmigrationfixtures as pm
import statefixtures as sf
import synccasefixtures as sc
import syncfixtures as sync
from conftest import REVIEWER
from syncfixtures import Instance

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = {form: ROOT / "src" / "coduck" / "stored" / "pins" / str(form) / "pins.schema.json" for form in (1, 2, 3)}
PROJECT, OTHER, THIRD = sync.PROJECT, "2-pins-on-every-machine", "3-stars-on-every-machine"
ISSUE, SECOND = sync.ISSUE, "20-star-on-two-machines"
FILES = sync.FILES | {
    f"projects/{OTHER}.md": sf.project("Pins on every machine"),
    f"projects/{THIRD}.md": sf.project("Stars on every machine"),
    f"issues/{SECOND}.md": sf.issue("Star on two machines", state="todo"),
}
CORE = {"name": "Core issues", "page": "issues", "query": "label=core"}
PAUSED = {"name": "Paused", "page": "issues", "query": "q=pause"}
BUGS = {"name": "Open bugs", "page": "issues", "query": "label=bug"}
DOCS = {"name": "Docs", "page": "reviews", "query": "label=docs"}
NO_STARS = {"issues": [], "reviews": []}
# Pins in format 3 that this version cannot read: their stars lack the reviews.
BROKEN = '{"format": 3, "projects": [], "views": [], "stars": {"issues": []}}'


@pytest.fixture
def pair(isolated, repo, coduck, start_server, tmp_path) -> tuple[Instance, Instance, Path]:
    """Two instances of one state repository on one remote, both serving, at rest with each other."""
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path, FILES)
    first.serve()
    second.serve()
    sync.both_at_rest(first, second, remote)
    return first, second, remote


def at(name: str) -> str:
    """The address of a pinned view, its name one segment."""
    return f"/api/pins/views/{quote(name, safe='')}"


def stored(view: dict) -> tuple[str, str, str]:
    return view["name"], view["page"], view["query"]


def valid(found: dict) -> bool:
    """Whether the schema of the format the pins name takes them."""
    return not list(Draft202012Validator(json.loads(SCHEMAS[found["format"]].read_text())).iter_errors(found))


def views_of(*instances: Instance) -> list[list[dict]]:
    return [pins.read(instance.served())["views"] for instance in instances]


# ==== the pins ref, rule 415


def test_the_pins_live_in_their_ref_and_travel_to_another_instance(pair):
    first, second, remote = pair
    here, there = first.served(), second.served()
    before = pins.read(there)

    here.put(f"/api/pins/{PROJECT}", {}).expect_ok()
    here.post("/api/pins/views", CORE).expect_ok()
    here.put(f"/api/pins/stars/issues/{ISSUE}", {}).expect_ok()
    sync.both_at_rest(first, second, remote)
    taken = pins.read(there)
    tips = [pins.tip(first.store), pins.tip(second.store), pins.tip(remote)]

    there.delete(f"/api/pins/stars/issues/{ISSUE}").expect_ok()
    there.put(f"/api/pins/{OTHER}", {}).expect_ok()
    sync.both_at_rest(first, second, remote)
    back = pins.read(here)
    watched = [instance.served().get("/api/state/watch").expect_ok().json["pins"] for instance in (first, second)]

    assert before == {"pins": [], "views": [], "stars": NO_STARS}
    assert taken == {"pins": [PROJECT], "views": [CORE], "stars": {"issues": [ISSUE], "reviews": []}}
    assert tips[0] is not None and len(set(tips)) == 1
    assert back == {"pins": [PROJECT, OTHER], "views": [CORE], "stars": NO_STARS}
    assert len({pins.tip(first.store), pins.tip(second.store), pins.tip(remote)}) == 1
    assert pins.held(remote) == sf.pins_of([PROJECT, OTHER], [stored(CORE)])
    assert watched == [g.version_of(remote, pins.REF)] * 2
    assert [(instance.folder / pins.FILE).exists() for instance in (first, second)] == [False, False]


def test_the_bundle_of_a_backup_holds_the_pins_ref_and_a_restore_brings_the_pins_back(server, isolated, coduck, start_server, tmp_path):
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    server.put(f"/api/pins/{PROJECT}", {}).expect_ok()
    server.post("/api/pins/views", CORE).expect_ok()
    server.put(f"/api/pins/stars/issues/{ISSUE}", {}).expect_ok()
    server.settled()
    dest = tmp_path / "backup"

    coduck.ok(tmp_path, "state", "backup", str(dest))
    bundled = {ref: sha for sha, ref in (line.split(" ", 1) for line in g.git(store, "bundle", "list-heads", str(dest / "state.bundle")).splitlines() if line)}
    restored = pins.restored(dest / "state.bundle", tmp_path / "restoring")
    again = start_server({"XDG_STATE_HOME": str(tmp_path / "restoring" / ".local" / "state")})

    assert bundled.get(pins.REF) == pins.tip(store) is not None
    assert not (dest / pins.FILE).exists()
    assert pins.tip(restored) == pins.tip(store)
    assert pins.read(again) == pins.read(server) == {"pins": [PROJECT], "views": [CORE], "stars": {"issues": [ISSUE], "reviews": []}}


def test_the_pins_ref_holds_pins_json_alone(server, isolated):
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    others = g.refs(store, (sf.MAIN, "refs/coduck/"))
    work = CORE | {"name": "Core work"}
    writes = [
        lambda: server.put(f"/api/pins/{PROJECT}", {}),
        lambda: server.put(f"/api/pins/{PROJECT}", {}),
        lambda: server.post("/api/pins/views", CORE),
        lambda: server.put(at(CORE["name"]), {"name": work["name"]}),
        lambda: server.put(f"/api/pins/stars/issues/{ISSUE}", {}),
        lambda: server.put(f"/api/pins/stars/issues/{ISSUE}", {}),
        lambda: server.delete(f"/api/pins/stars/issues/{ISSUE}"),
        lambda: server.delete(at(work["name"])),
        lambda: server.delete(f"/api/pins/{PROJECT}"),
    ]
    answered = []
    for write in writes:
        answer = write().expect_ok()
        answered.append((answer.json["version"], g.version_of(store, pins.REF)))
    refused = server.delete(f"/api/pins/{PROJECT}")
    commits = pins.chain(store)
    texts = [pins.text(store, commit) for commit in commits]

    assert pins.subjects(store) == [
        f"pin project {PROJECT}",
        f"pin view {CORE['name']}",
        f"rename view {CORE['name']} to {work['name']}",
        f"star issue {ISSUE}",
        f"unstar issue {ISSUE}",
        f"unpin view {work['name']}",
        f"unpin project {PROJECT}",
    ]
    assert [sf.files_at(store, commit) for commit in commits] == [{pins.FILE: text} for text in texts]
    assert [json.loads(text) for text in texts if text is not None] == [
        sf.pins_of([PROJECT]),
        sf.pins_of([PROJECT], [stored(CORE)]),
        sf.pins_of([PROJECT], [stored(work)]),
        sf.pins_of([PROJECT], [stored(work)], stars=([ISSUE], [])),
        sf.pins_of([PROJECT], [stored(work)]),
        sf.pins_of([PROJECT]),
        sf.pins_of([]),
    ]
    assert [valid(json.loads(text)) for text in texts if text is not None] == [True] * len(commits)
    # Each write answers the version of the ref once it wrote, and a write that changes nothing the version it has.
    assert [mine == now for mine, now in answered] == [True] * len(writes)
    assert [answered[n][0] == answered[n - 1][0] for n in (1, 5)] == [True, True]
    assert [g.version_of(store, commit) for commit in commits] == list(dict.fromkeys(mine for mine, _ in answered))
    assert (refused.status, refused.json, pins.chain(store)) == (404, {"error": f"{PROJECT} is not pinned"}, commits)
    assert g.refs(store, (sf.MAIN, "refs/coduck/")) == others | {pins.REF: commits[-1]}
    assert not (isolated.state / "coduck" / pins.FILE).exists()


# ==== pins and stars as entries of the log, rule 416


def test_pins_and_stars_made_on_two_instances_all_land_in_the_order_they_landed(pair):
    first, second, remote = pair
    here, there = first.served(), second.served()
    here.put(f"/api/pins/{PROJECT}", {}).expect_ok()
    here.post("/api/pins/views", CORE).expect_ok()
    here.post("/api/pins/views", PAUSED).expect_ok()
    sync.both_at_rest(first, second, remote)
    start = pins.tip(remote)
    second.offline()
    before = sc.known(second)
    # Made first, offline, so that the order they were made in is not the order they land in.
    there.put(f"/api/pins/{THIRD}", {}).expect_ok()
    there.put(f"/api/pins/stars/issues/{SECOND}", {}).expect_ok()
    there.put(f"/api/pins/stars/issues/{ISSUE}", {}).expect_ok()
    there.post("/api/pins/views", DOCS).expect_ok()
    there.delete(at(PAUSED["name"])).expect_ok()
    there.delete(f"/api/pins/{PROJECT}").expect_ok()
    made = sc.made_since(second, before)
    here.put(f"/api/pins/{OTHER}", {}).expect_ok()
    here.put(f"/api/pins/stars/issues/{ISSUE}", {}).expect_ok()
    here.post("/api/pins/views", BUGS).expect_ok()
    here.delete(at(PAUSED["name"])).expect_ok()
    here.delete(f"/api/pins/{PROJECT}").expect_ok()
    sync.at_rest(first, remote)
    landed_first = [action for _, action in lf.carried(remote, g.commit_of(remote, pins.REF), start)]

    second.online()
    sc.promised(first, second, remote, made, {})

    read = [pins.read(instance.served()) for instance in (first, second)]
    assert [entry["kind"] for entry in made] == ["pin", "star", "star", "pin", "unpin", "unpin"]
    assert [part["ref"] for entry in made for part in entry["parts"]] == [pins.REF] * len(made)
    assert read == [{"pins": [OTHER, THIRD], "views": [CORE, BUGS, DOCS], "stars": {"issues": [ISSUE, SECOND], "reviews": []}}] * 2
    assert len(landed_first) == 5
    assert [action for _, action in lf.carried(remote, g.commit_of(remote, pins.REF), start)] == landed_first + [entry["id"] for entry in made]
    assert pins.held(remote) == sf.pins_of([OTHER, THIRD], [stored(CORE), stored(BUGS), stored(DOCS)], stars=([ISSUE, SECOND], []))


def test_a_view_pinned_under_one_name_on_two_instances_holds_the_second_back(pair):
    first, second, remote = pair
    here, there = first.served(), second.served()
    mine_there = {"name": "Mine", "page": "issues", "query": "label=bug"}
    mine_here = {"name": "Mine", "page": "issues", "query": "label=page"}
    twin_there = {"name": "Twin", "page": "reviews", "query": "q=parser"}
    twin_here = {"name": "Other", "page": "reviews", "query": "q=parser"}
    reason = "a view named Mine is pinned already"
    second.offline()
    before = sc.known(second)
    for view in (mine_there, CORE, twin_there):
        there.post("/api/pins/views", view).expect_ok()
    made = sc.made_since(second, before)
    for view in (mine_here, CORE, twin_here):
        here.post("/api/pins/views", view).expect_ok()
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {made[0]["id"]: [reason]})
    (item,) = second.held()
    listed = second.ok("held", "list").out
    met = views_of(first, second)
    # The writer acts on the reason: the view that holds the name takes another, and the pin tried again lands.
    there.put(at("Mine"), {"name": "Mine on the page"}).expect_ok()
    there.post(f"/api/held/{made[0]['id']}").expect_ok()
    sync.both_at_rest(first, second, remote)

    assert [entry["kind"] for entry in made] == ["pin"] * 3
    assert (item["id"], item["kind"], item["thing"], item["ref"], item["reasons"]) == (made[0]["id"], "pin", None, pins.REF, [reason])
    assert listed.startswith(f"held {made[0]['id']}: pin on the pins, made by {REVIEWER} at {made[0]['at']}\n  {reason}\n")
    # The same view on both, and a view of the page and query pinned under another name, change nothing.
    assert met == [[mine_here, CORE, twin_here]] * 2
    assert views_of(first, second) == [[mine_here | {"name": "Mine on the page"}, CORE, twin_here, mine_there]] * 2
    assert [second.held(), first.held()] == [[], []]


def test_a_rename_over_a_view_renamed_meanwhile_is_held_back(pair):
    first, second, remote = pair
    here, there = first.served(), second.served()
    waiting = {"name": "Waiting", "page": "issues", "query": "label=waiting"}
    for view in (CORE, PAUSED, DOCS):
        here.post("/api/pins/views", view).expect_ok()
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    there.put(at(CORE["name"]), {"name": "Core work"}).expect_ok()
    there.put(at(PAUSED["name"]), {"name": waiting["name"]}).expect_ok()
    there.put(at(DOCS["name"]), {"name": "Guides"}).expect_ok()
    made = sc.made_since(second, before)
    here.put(at(CORE["name"]), {"name": "Core on the box"}).expect_ok()
    here.post("/api/pins/views", waiting).expect_ok()
    sync.at_rest(first, remote)
    reasons = {made[0]["id"]: [f"no view named {CORE['name']} is pinned"], made[1]["id"]: [f"a view named {waiting['name']} is pinned already"]}

    second.online()
    sc.promised(first, second, remote, made, reasons)

    assert [entry["kind"] for entry in made] == ["rename"] * 3
    # A rename made over a name that is still pinned lands after the two held before it.
    assert views_of(first, second) == [[CORE | {"name": "Core on the box"}, PAUSED, DOCS | {"name": "Guides"}, waiting]] * 2
    assert [item["kind"] for item in second.held()] == ["rename", "rename"]


# ==== what the page's poll reads, rule 418


def test_the_watch_digest_of_the_pins_follows_the_pins_ref(server, isolated):
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)

    def watched() -> str | None:
        return server.get("/api/state/watch").expect_ok().json["pins"]

    found = {"before any pin": watched()}
    pinned = server.put(f"/api/pins/{PROJECT}", {}).expect_ok().json["version"]
    found["a pin"] = watched()
    again = server.put(f"/api/pins/{PROJECT}", {}).expect_ok().json["version"]
    found["the same pin again"] = watched()
    starred = server.put(f"/api/pins/stars/issues/{ISSUE}", {}).expect_ok().json["version"]
    found["a star"] = watched()
    by_hand = pins.written(store, json.dumps(sf.pins_of([PROJECT, OTHER]), indent=2) + "\n")
    found["a commit by hand"] = watched()
    hand_read = server.get("/api/pins").json
    broken = pins.written(store, BROKEN)
    found["pins it cannot read"] = watched()
    refused = server.put(f"/api/pins/{OTHER}", {})
    feed = server.get("/api/feed").expect_ok().json
    kept = pins.tip(store)
    pins.taken_away(store)
    found["no ref"] = watched()

    assert pinned == g.version_of(store, f"{by_hand}~1~1")
    assert starred == g.version_of(store, f"{by_hand}~1")
    assert found == {
        "before any pin": None,
        "a pin": pinned,
        "the same pin again": pinned,
        "a star": starred,
        "a commit by hand": by_hand,
        "pins it cannot read": pins.UNREADABLE,
        "no ref": None,
    }
    assert again == pinned
    assert hand_read == {"pins": [PROJECT, OTHER]}
    assert (refused.status, refused.json) == (409, {"error": pins.UNREADABLE_WORDS})
    assert (feed["pins"], feed["pinsProblem"]) == ([], pins.UNREADABLE_WORDS)
    assert kept == broken


# ==== bringing the pins file in, rule 417


def test_migrate_brings_the_pins_file_in_as_pins_and_leaves_the_file(coduck, isolated, start_server, tmp_path):
    """Rule 417: coduck state migrate writes what a pins file of 1.4.0 holds as entries of the log, one for each pinned
    project, pinned view and star, in the file's order, each one commit on the pins ref as a pin made now makes it;
    the file stays as it was and no reader takes it after; a second run adds nothing twice; and a state repository
    that joins the remote starts with those pins."""
    remote = jf.shared(coduck, isolated, tmp_path)
    store = sf.state_path(isolated)
    path = pm.left_by_1_4_0(store.parent, pm.TEXT)
    before = pm.kept(path)

    first = pm.migrate(coduck, tmp_path)

    made = pm.chain(store)
    assert sf.outcome(first) == pm.outcome(pm.NOTHING_LEFT, pm.IN_FORMAT, pm.brought(path, 2, 2, 2))
    assert [(step.subject, step.files, step.content) for step in made] == [(subject, {pm.FILE}, content) for subject, content in pm.STEPS]
    assert [step.parents for step in made] == [[], *([step.sha] for step in made[:-1])]
    assert (lf.pending_ids(pm.REF), lf.ref_problems(store)) == ([step.action for step in made], [])
    assert (list(g.refs(store, pm.PREFIX)), pm.kept(path)) == ([pm.REF], before)

    settled, pending = g.refs(store, "refs/"), lf.pending_ids(pm.REF)
    again = pm.migrate(coduck, tmp_path)

    assert sf.outcome(again) == pm.outcome(pm.NOTHING_LEFT, pm.IN_FORMAT, pm.in_already(path))
    assert (g.refs(store, "refs/"), lf.pending_ids(pm.REF), pm.kept(path)) == (settled, pending, before)

    pm.left_by_1_4_0(store.parent, pm.BY_HAND)
    here = start_server()
    read_here = pm.read_pins(here)
    here.settled()
    second = jf.machine(coduck, tmp_path)
    joined = second.join(remote)
    read_there = pm.read_pins(start_server(second.env))

    assert joined.status == 0, joined.err
    assert read_here == read_there == pm.as_read(pm.PINNED)
    assert g.refs(remote, pm.PREFIX) == g.refs(second.store(), pm.PREFIX) == {pm.REF: made[-1].sha}
    assert pm.kept(second.repository() / pm.FILE) is None


@pytest.mark.parametrize("text", [None, pm.UNREADABLE], ids=["no pins file", "a pins file this version cannot read"])
def test_a_first_pin_makes_the_ref(text, coduck, isolated, start_server, tmp_path):
    """Rule 417: a state repository with no pins file, or with one this version cannot read, which coduck state migrate
    names and leaves, has no pins ref after the migration; its first pin makes the ref, one commit with no parent
    whose tree holds pins.json alone, and the file stays as it was."""
    sf.seed(isolated, jf.FILES, remote=False)
    store = sf.state_path(isolated)
    path = store.parent / pm.FILE
    if text is not None:
        pm.left_by_1_4_0(store.parent, text)
    before, refs = pm.kept(path), g.refs(store, "refs/")

    result = pm.migrate(coduck, tmp_path)

    assert sf.outcome(result) == pm.outcome(pm.NOTHING_LEFT, pm.IN_FORMAT, *[pm.unreadable(path)] * (text is not None))
    assert (g.refs(store, "refs/"), pm.kept(path)) == (refs, before)

    server = start_server()
    pinned = server.put(f"/api/pins/{pm.PROJECT}", {})
    made = pm.chain(store)

    assert (pinned.status, pinned.json["pins"]) == (200, [pm.PROJECT])
    assert [(step.parents, step.subject, step.files, step.content) for step in made] == [([], subject, {pm.FILE}, content) for subject, content in pm.STEPS[:1]]
    assert (list(g.refs(store, pm.PREFIX)), pm.read_pins(server), pm.kept(path)) == ([pm.REF], pm.as_read(pm.STEPS[0][1]), before)
