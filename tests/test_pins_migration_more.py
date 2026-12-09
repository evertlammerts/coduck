"""Rule 417 beyond what tests/oracle/test_pins_ref.py pins: every pinned project, pinned view and star of the pins file
one entry of the log in the file's order, a name that is no project brought in as it stands, the line of the pins after
those of the step to format 9, a later run that reads no pins file once a person changed the pins and so brings back
nothing taken away since, a run stopped after its first item finished by the next while nothing but the migration
wrote the pins, an item of the file that does not land named while the rest are brought in, a broken log
that stops the pins before any is written, a pins file this version cannot read named and left, and two copies of one
state that each bring their own pins file in and meet with each pin once. Every text invented."""

import json
import shutil
from pathlib import Path
from urllib.parse import quote

import pytest

import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
import syncfixtures as sy
from coduck import common, migrations, pins

PINS_REF = "refs/coduck/pins/home"
NOTHING_LEFT = "every review of the clones is in the state repository"
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads"
ISSUE = "1-keep-the-notes-short"
FILES = sf.REVIEWED | {
    "projects/1-the-feed.md": sf.project("The feed"),
    "projects/2-the-pins.md": sf.project("The pins"),
    "projects/3-the-stars.md": sf.project("The stars"),
    f"issues/{ISSUE}.md": sf.issue("Keep the notes short"),
}


def counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def brought(path: Path, projects: int, views: int, stars: int) -> str:
    """The line of the pins of a file the migration read, words the design leaves to the build."""
    return f"brought {counted(projects, 'pinned project')}, {counted(views, 'pinned view')} and {counted(stars, 'star')} of {path} into the state repository; the file is left as it was"


def in_already(path: Path) -> str:
    """The line of a run that finds pins a person wrote and reads no pins file, words the design leaves to the build."""
    return f"the pins are in the state repository already, so the pins file {path} is left as it was and not read"


def not_brought(path: Path, item: str, reason: str) -> str:
    """The line of an item of the pins file that does not land, words the design leaves to the build."""
    return f"the {item} of {path} is not brought in: {reason}"


def unreadable(path: Path) -> str:
    """The line of a pins file this version cannot read, words the design leaves to the build."""
    return f"the pins file {path} holds what this version cannot read, so no pin or star of it is brought into the state repository; it is left as it was"


def kept(path: Path, pins: dict) -> bytes:
    """Writes a pins file as 1.4.0 wrote it and answers its bytes."""
    data = (json.dumps(pins, indent=2) + "\n").encode()
    path.write_bytes(data)
    return data


def held_in_ref(store: Path) -> dict | None:
    text = g.read_blob(store, PINS_REF, "pins.json") if g.rev_parse(store, PINS_REF) else None
    return None if text is None else json.loads(text)


def subjects(store: Path) -> list[str]:
    """The subjects of the commits of the pins ref, the oldest first."""
    return g.git(store, "log", "-" * 2 + "reverse", "-" * 2 + "format=%s", PINS_REF).splitlines()


def migrate(coduck, cwd: Path, env: dict | None = None):
    return coduck(cwd, "state", "migrate", env=env, timeout=120)


def test_each_pin_view_and_star_of_the_file_is_one_entry_in_the_files_order(coduck, isolated, start_server, tmp_path):
    sf.seed(isolated, FILES, remote=False)
    store, path = sf.state_path(isolated), sf.pins_file(isolated)
    # A name that is no project and a star on no issue stay, as they stood in the file.
    content = sf.pins_of(["2-the-pins", "9-gone", "1-the-feed"], [("Open work", "issues", "state=open"), ("Mine", "reviews", "author=oracle-agent")], ([ISSUE, "7-gone"], ["4-fix-the-parser"]))
    before = kept(path, content)

    result = migrate(coduck, tmp_path)

    assert sf.outcome(result) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n{brought(path, 3, 2, 3)}\n", "")
    assert held_in_ref(store) == content
    assert subjects(store) == [
        "pin project 2-the-pins",
        "pin project 9-gone",
        "pin project 1-the-feed",
        "pin view Open work",
        "pin view Mine",
        f"star issue {ISSUE}",
        "star issue 7-gone",
        "star review 4-fix-the-parser",
    ]
    assert path.read_bytes() == before
    server = start_server()
    read = [server.get(route).expect_ok().json for route in ("/api/pins", "/api/pins/views", "/api/pins/stars")]
    assert read == [{"pins": content["projects"]}, {"views": content["views"]}, {"stars": content["stars"]}]


def test_a_later_run_reads_no_pins_file_once_a_person_changed_the_pins(repo, coduck, note, isolated, start_server, tmp_path):
    sf.seed(isolated, FILES, remote=False)
    store, path = sf.state_path(isolated), sf.pins_file(isolated)
    old = g.as_format_8(store, coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))), repo.root)
    kept(path, sf.pins_of(["1-the-feed", "2-the-pins"], [("Open work", "issues", "state=open")], ([ISSUE], [])))

    first = migrate(coduck, tmp_path)
    server = start_server()
    server.delete("/api/pins/1-the-feed").expect_ok()
    server.delete(f"/api/pins/views/{quote('Open work', safe='')}").expect_ok()
    server.delete(f"/api/pins/stars/issues/{ISSUE}").expect_ok()
    server.put("/api/pins/3-the-stars", {}).expect_ok()
    server.stop()
    tip, left = g.commit_of(store, PINS_REF), held_in_ref(store)
    # Content no reader takes, so that a run which read the file would say so.
    path.write_bytes(b'{"format": 1, "projects": [\n')
    again = migrate(coduck, tmp_path)
    path.unlink()
    last = migrate(coduck, tmp_path)

    assert g.read_review(store, old).review["format"] == 9
    assert sf.outcome(first) == (0, f"{NOTHING_LEFT}\nbrought 1 review to format 9 in the state repository\n{brought(path, 2, 1, 1)}\n", "")
    assert left == sf.pins_of(["2-the-pins", "3-the-stars"])
    assert sf.outcome(again) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n{in_already(path)}\n", "")
    assert sf.outcome(last) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n", "")
    assert (g.commit_of(store, PINS_REF), held_in_ref(store)) == (tip, left)


class Stopped(BaseException):
    """A stop of the process between two items, which nothing of CoDuck catches."""


def test_a_run_stopped_after_its_first_item_is_finished_by_the_next_and_a_whole_one_changes_nothing(isolated, tmp_path, monkeypatch):
    sf.seed(isolated, FILES, remote=False)
    store, path = sf.state_path(isolated), sf.pins_file(isolated)
    kept(path, sf.pins_of(["1-the-feed", "2-the-pins"], stars=([ISSUE], [])))
    real = pins.write

    def stops_after_it(by, verb, inputs, over=None, check=None):
        real(by, verb, inputs, over, check)
        raise Stopped

    with monkeypatch.context() as patched:
        patched.setattr(pins, "write", stops_after_it)
        with pytest.raises(Stopped):
            migrations.migrate(None, tmp_path)
    between = held_in_ref(store)
    finished = migrations.migrate(None, tmp_path)
    tip = g.commit_of(store, PINS_REF)
    again = migrations.migrate(None, tmp_path)

    assert between == sf.pins_of(["1-the-feed"])
    assert (finished.lines, finished.refusals) == ([NOTHING_LEFT, IN_FORMAT, brought(path, 1, 0, 1)], [])
    assert subjects(store) == ["pin project 1-the-feed", "pin project 2-the-pins", f"star issue {ISSUE}"]
    assert (again.lines, again.refusals) == ([NOTHING_LEFT, IN_FORMAT, brought(path, 0, 0, 0)], [])
    assert (g.commit_of(store, PINS_REF), held_in_ref(store)) == (tip, sf.pins_of(["1-the-feed", "2-the-pins"], stars=([ISSUE], [])))


def test_an_item_of_the_file_that_does_not_land_is_named_and_the_rest_are_brought_in(isolated, tmp_path, monkeypatch):
    sf.seed(isolated, FILES, remote=False)
    store, path = sf.state_path(isolated), sf.pins_file(isolated)
    kept(path, sf.pins_of(["1-the-feed"], [("Open work", "issues", "state=open"), ("Mine", "reviews", "author=oracle-agent")], ([ISSUE], [])))
    reason = "a view named Open work is pinned already"
    real = pins.write

    # No pins ref the step reads holds a view of the file back, so the refusal of the landing rule is stood in for.
    def held_back(by, verb, inputs, over=None, check=None):
        if inputs.get("view") == "Open work":
            raise common.Refused(reason)
        return real(by, verb, inputs, over, check)

    monkeypatch.setattr(pins, "write", held_back)

    report = migrations.migrate(None, tmp_path)

    assert (report.lines, report.refusals) == ([NOTHING_LEFT, IN_FORMAT, not_brought(path, "pinned view Open work", reason), brought(path, 1, 1, 1)], [])
    assert held_in_ref(store) == sf.pins_of(["1-the-feed"], [("Mine", "reviews", "author=oracle-agent")], ([ISSUE], []))


def test_a_broken_log_stops_the_pins_before_any_is_written_and_a_run_after_the_mend_brings_them_in(coduck, isolated, start_server, tmp_path):
    sf.seed(isolated, FILES, remote=False)
    store, path = sf.state_path(isolated), sf.pins_file(isolated)
    server = start_server()
    server.new_comment("issues", ISSUE, "Is the limit a hundred words?")
    server.stop()
    log = lf.log_file()
    whole = log.read_bytes()
    lf.damaged(log, 1, "digest")
    kept(path, sf.pins_of(["1-the-feed"], stars=([ISSUE], [])))

    broken = migrate(coduck, tmp_path)
    refs = g.refs(store, "refs/coduck/pins/")
    log.write_bytes(whole)
    mended = migrate(coduck, tmp_path)

    assert (broken.status, broken.out, "is broken at record 1" in broken.err, broken.err.count("\n")) == (1, f"{NOTHING_LEFT}\n{IN_FORMAT}\n", True, 1), broken.err
    assert refs == {}
    assert sf.outcome(mended) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n{brought(path, 1, 0, 1)}\n", "")


@pytest.mark.parametrize(
    "written",
    [
        pytest.param(b'{"format": 4, "projects": ["1-the-feed"]}\n', id="a-later-format"),
        pytest.param(b'{"format": 1, "projects": ["1-the-feed"]\n', id="a-slip-of-a-hand-edit"),
        pytest.param(None, id="a-folder-in-its-place"),
    ],
)
def test_a_pins_file_this_version_cannot_read_is_named_in_the_lines_and_left(coduck, isolated, tmp_path, written):
    sf.seed(isolated, FILES, remote=False)
    store, path = sf.state_path(isolated), sf.pins_file(isolated)
    if written is None:
        path.mkdir()
    else:
        path.write_bytes(written)

    result = migrate(coduck, tmp_path)

    assert sf.outcome(result) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n{unreadable(path)}\n", "")
    assert g.refs(store, "refs/coduck/pins/") == {}
    assert path.is_dir() if written is None else path.read_bytes() == written


def test_two_copies_that_each_bring_their_pins_file_in_meet_with_each_pin_once(repo, coduck, isolated, start_server, tmp_path):
    sf.seed(isolated, FILES, remote=True)
    remote = sf.seeded_remote(isolated)
    kept(sf.pins_file(isolated), sf.pins_of(["1-the-feed", "2-the-pins"], [("Open work", "issues", "state=open")], ([ISSUE], [])))
    copy = tmp_path / "copy" / "state"
    shutil.copytree(isolated.state, copy, symlinks=True)
    # The other copy pinned one project more, and starred another issue, before it was migrated.
    kept(copy / "coduck" / "pins.json", sf.pins_of(["2-the-pins", "3-the-stars", "1-the-feed"], [("Open work", "issues", "state=open")], ([ISSUE, "7-gone"], [])))
    here = sy.Instance("first", isolated.state, repo, sy.net(tmp_path / "first-git", remote), coduck, start_server)
    there = sy.Instance("second", copy, repo, sy.net(tmp_path / "second-git", remote), coduck, start_server)

    assert [here.ok("state", "migrate", cwd=tmp_path).status, there.ok("state", "migrate", cwd=tmp_path).status] == [0, 0]
    here.serve()
    sy.at_rest(here, remote)
    there.serve()
    sy.both_at_rest(here, there, remote)

    expected = sf.pins_of(["1-the-feed", "2-the-pins", "3-the-stars"], [("Open work", "issues", "state=open")], ([ISSUE, "7-gone"], []))
    assert json.loads(g.read_blob(remote, PINS_REF, "pins.json") or "{}") == expected
    assert [held_in_ref(instance.store) for instance in (here, there)] == [expected] * 2
    assert [instance.held() for instance in (here, there)] == [[], []]
