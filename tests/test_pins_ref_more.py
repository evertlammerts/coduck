"""Rules 112, 361, 383, 387, 415 and 416, the paths of the pins ref the oracle leaves: a pins ref the remote alone
holds when a state repository of 1.4.1 migrates, a pin replayed over a pins ref this version cannot read, the test
push of a new remote, the writes of the pins made now that change nothing, the same rename made on two instances, and
the landing rule of a rename in each state of the views."""

import json
from pathlib import Path
from urllib.parse import quote

import pytest

import gitfixtures as g
import logfixtures as lf
import pinsfixtures as pf
import statefixtures as sf
import synccasefixtures as sc
import syncfixtures as sync
from coduck import model
from syncfixtures import Instance

PROJECT, OTHER = sync.PROJECT, "2-pins-on-every-machine"
FILES = sync.FILES | {f"projects/{OTHER}.md": sf.project("Pins on every machine")}
CORE = {"name": "Core issues", "page": "issues", "query": "label=core"}
# Pins in format 3 that this version cannot read: their stars lack the reviews.
BROKEN = '{"format": 3, "projects": [], "views": [], "stars": {"issues": []}}'


def at(name: str) -> str:
    return f"/api/pins/views/{quote(name, safe='')}"


@pytest.fixture
def pair(isolated, repo, coduck, start_server, tmp_path) -> tuple[Instance, Instance, Path]:
    """Two instances of one state repository on one remote, both serving, at rest with each other."""
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path, FILES)
    first.serve()
    second.serve()
    sync.both_at_rest(first, second, remote)
    return first, second, remote


def test_a_pins_ref_the_remote_alone_holds_gets_no_copy_from_the_migration_and_is_taken_in(repo, coduck, note, isolated, start_server, tmp_path):
    """Rules 361, 383 and 387: a state repository of 1.4.1 that migrates while its remote holds a pins ref it lacks,
    which another instance made first, keeps no copy of that ref, so that its server takes the pins in as a ref new at
    the remote and names no problem; a copy beside no ref reads as a ref a hand took away here."""
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    g.as_format_8(store, coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))), repo.root)
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    g.git(store, "config", "remote.origin.url", str(remote))
    g.git(store, "push", "-q", str(remote), f"{sf.MAIN}:{sf.MAIN}", "refs/coduck/*:refs/coduck/*")
    theirs = pf.written(remote, json.dumps(sf.pins_of([PROJECT]), indent=2) + "\n")

    migrated = coduck(tmp_path, "state", "migrate", timeout=120)
    copy = g.rev_parse(store, lf.copy_of(pf.REF))
    server = start_server()
    sync.until(lambda: pf.tip(store) == theirs, what="the pins ref of the remote taken in")
    server.settled()

    assert migrated.status == 0, migrated.err
    assert copy is None
    assert pf.read(server) == {"pins": [PROJECT], "views": [], "stars": {"issues": [], "reviews": []}}
    assert server.get("/api/remote").expect_ok().json["problems"] == []


def test_a_pin_replayed_over_pins_this_version_cannot_read_is_held_and_overwrites_nothing(pair):
    """Rules 389 and 416: a pin made offline whose replay meets, at the remote, a pins ref this version cannot read is
    held back in the words of that refusal, and the remote's ref stays as it is."""
    first, second, remote = pair
    here, there = first.served(), second.served()
    here.put(f"/api/pins/{PROJECT}", {}).expect_ok()
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    there.put(f"/api/pins/{OTHER}", {}).expect_ok()
    made = sc.made_since(second, before)
    broken = pf.written(first.store, BROKEN)
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {made[0]["id"]: [pf.UNREADABLE_WORDS]})

    assert [entry["kind"] for entry in made] == ["pin"]
    assert (pf.tip(remote), pf.text(remote)) == (broken, BROKEN)
    assert [instance.served().get("/api/pins").status for instance in (first, second)] == [409, 409]


def test_the_test_push_of_a_new_remote_takes_the_pins_ref(server, isolated, coduck, tmp_path):
    """Rules 112 and 415: setting a remote pushes every ref of the record of the state repository as its test, the
    pins ref among them, which the remote then holds and whose copy the push accepted puts at it."""
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    server.put(f"/api/pins/{PROJECT}", {}).expect_ok()
    server.settled()
    server.stop()
    remote = g.init_bare(tmp_path / "remotes" / "state.git")

    coduck.ok(tmp_path, "state", "remote", "set", str(remote))

    assert pf.tip(remote) == pf.tip(store) is not None
    assert g.rev_parse(store, lf.copy_of(pf.REF)) == pf.tip(store)


def test_the_same_view_pinned_again_and_a_rename_to_its_own_name_write_nothing(server, isolated):
    """Rules 369 and 416: a pin of a view pinned already, its name, page and query alike, and a rename of a view to the
    name it has change nothing, each answering the views and the version the pins ref has, with no commit; a view of
    that page and query under another name is refused as before, and so is its name over another page and query."""
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    pinned = server.post("/api/pins/views", CORE).expect_ok()
    chain = pf.chain(store)

    answers = [
        server.post("/api/pins/views", CORE),
        server.put(at(CORE["name"]), {"name": CORE["name"]}),
        server.post("/api/pins/views", CORE | {"name": "Core again"}),
        server.post("/api/pins/views", CORE | {"query": "label=page"}),
    ]

    assert [(a.status, a.json) for a in answers] == [
        (200, {"views": [CORE], "version": pinned.json["version"]}),
        (200, {"views": [CORE], "version": pinned.json["version"]}),
        (409, {"error": f"this view is pinned already, as {CORE['name']}"}),
        (409, {"error": f"a view named {CORE['name']} is pinned already"}),
    ]
    assert pf.chain(store) == chain


def test_a_held_pin_of_a_view_and_a_held_rename_say_what_they_asked(pair):
    """Rule 390: a pin of a view and a rename held back on a replay show what they asked for, as a change of main
    does, in the list of held actions of the server and of the command: the rename its new name, the view its page
    and its query beside its name, so that the writer can tell whether to try it again or drop it."""
    first, second, remote = pair
    here, there = first.served(), second.served()
    here.post("/api/pins/views", CORE).expect_ok()
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    there.put(at(CORE["name"]), {"name": "Core work"}).expect_ok()
    there.post("/api/pins/views", {"name": "Mine", "page": "issues", "query": "label=bug"}).expect_ok()
    made = sc.made_since(second, before)
    here.put(at(CORE["name"]), {"name": "Core here"}).expect_ok()
    here.post("/api/pins/views", {"name": "Mine", "page": "reviews", "query": ""}).expect_ok()
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {made[0]["id"]: [f"no view named {CORE['name']} is pinned"], made[1]["id"]: ["a view named Mine is pinned already"]})
    shows = {item["id"]: item["shows"] for item in second.held()}
    listed = second.ok("held", "list").out

    words = [f"rename view {CORE['name']} to Core work", "pin view Mine, of issues at ?label=bug"]
    assert shows == {entry["id"]: {"words": said} for entry, said in zip(made, words, strict=True)}
    assert [f"\n  {said}\n" in listed for said in words] == [True, True]


def test_a_backup_into_the_folder_of_a_backup_of_before_takes_its_pins_file_out(server, isolated, coduck, tmp_path):
    """Rule 412: the pins file a backup of a version before 1.5.0 left in the folder is taken out by the next backup
    there, which holds the pins in its bundle, so that the folder holds one state repository of one moment."""
    sf.seed(isolated, FILES, remote=False)
    server.put(f"/api/pins/{PROJECT}", {}).expect_ok()
    server.settled()
    folder = tmp_path / "backup"
    folder.mkdir()
    (folder / pf.FILE).write_text(json.dumps(sf.pins_of([OTHER])) + "\n")

    coduck.ok(tmp_path, "state", "backup", str(folder))

    assert not (folder / pf.FILE).exists()
    assert (folder / "state.bundle").is_file()


def test_a_backup_of_before_restored_by_the_guide_brings_its_pins_back_through_migrate(server, isolated, coduck, start_server, tmp_path):
    """Rules 412 and 417: a backup made before 1.5.0 holds the pins in pins.json beside its bundle, which holds no pins
    ref; the restore of deploy/install.md puts that file back, and coduck state migrate then brings it in as pins."""
    sf.seed(isolated, FILES, remote=False)
    folder = tmp_path / "backup"
    coduck.ok(tmp_path, "state", "backup", str(folder))
    pinned = sf.pins_of([PROJECT], [(CORE["name"], CORE["page"], CORE["query"])])
    (folder / pf.FILE).write_text(json.dumps(pinned, indent=2) + "\n")
    home = tmp_path / "restoring"

    store = pf.restored(folder / "state.bundle", home)
    kept = (store.parent / pf.FILE).read_text() if (store.parent / pf.FILE).is_file() else None
    migrated = coduck(tmp_path, "state", "migrate", env={"HOME": str(home), "XDG_STATE_HOME": None}, timeout=120)
    again = start_server({"XDG_STATE_HOME": str(home / ".local" / "state")})

    assert kept == (folder / pf.FILE).read_text()
    assert migrated.status == 0, migrated.err
    assert pf.read(again) == {"pins": [PROJECT], "views": [CORE], "stars": {"issues": [], "reviews": []}}
    assert pf.held(store) == pinned


def test_the_same_rename_made_on_two_instances_holds_nothing_back(pair):
    """Rule 416: a rename replayed where no view holds the name it was made over while a view holds its new name asked
    for what stands, so the second of two alike lands as nothing and is not held back."""
    first, second, remote = pair
    here, there = first.served(), second.served()
    here.post("/api/pins/views", CORE).expect_ok()
    sync.both_at_rest(first, second, remote)
    second.offline()
    there.put(at(CORE["name"]), {"name": "Core work"}).expect_ok()
    here.put(at(CORE["name"]), {"name": "Core work"}).expect_ok()
    sync.at_rest(first, remote)

    second.online()
    sync.turned(second, remote)
    sync.both_at_rest(first, second, remote)

    assert [second.held(), first.held()] == [[], []]
    assert [pf.read(server)["views"] for server in (here, there)] == [[CORE | {"name": NEW}]] * 2


NEW = "Core work"
RENAMED = CORE | {"name": NEW}
TWIN = {"name": NEW, "page": "reviews", "query": "label=core"}


@pytest.mark.parametrize(
    ("old", "views", "verdict", "reason"),
    [
        pytest.param(CORE["name"], [CORE], model.LANDS, None, id="its-view-pinned-and-its-new-name-free"),
        pytest.param(CORE["name"], [RENAMED], model.NOTHING, None, id="renamed-so-already"),
        pytest.param(CORE["name"], [TWIN], model.NOTHING, None, id="its-view-gone-and-its-new-name-held"),
        pytest.param(CORE["name"], [], model.HELD, f"no view named {CORE['name']} is pinned", id="its-view-gone-and-its-new-name-free"),
        pytest.param(CORE["name"], [CORE, TWIN], model.HELD, f"a view named {NEW} is pinned already", id="its-new-name-held-by-another"),
        pytest.param(NEW, [RENAMED], model.NOTHING, None, id="to-the-name-it-has"),
        pytest.param(NEW, [], model.HELD, f"no view named {NEW} is pinned", id="to-the-name-it-had-and-gone"),
    ],
)
def test_the_landing_rule_of_a_rename(old, views, verdict, reason):
    """Rule 416: a rename lands while the view it was made over is pinned and no other holds its new name; it is
    NOTHING where a view holds its new name and none the old one, as where it renames a view to the name it has; it
    is held back where the view is gone and its new name free, or where another view holds its new name."""
    part = model.Part("rename", {"name": NEW}, {"view": old}, {})

    landing = model.lands(part, model.Pins(True, (), views, {}))

    assert (landing.verdict, landing.reason) == (verdict, reason)
