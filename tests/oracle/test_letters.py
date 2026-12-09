"""Rules 400 to 404: the ids that instances of one state repository make. The instance a state repository starts on
makes its ids of digits alone; every instance that joins it takes a letter at the end of its join, the first of b to z
that no file instances/LETTER on main and no id of a product, project or issue there holds, by a commit of its own
pushed straight to the remote, made again on what came in when another instance took that letter first, and found
again by the instance's id after a stop; and it makes the ids of what it creates of that letter and a number, one more
than the highest of exactly that letter, each kind on its own. A folder with no file letter makes ids of digits, and
one whose join has not taken its letter creates nothing. An id is made once, in its entry, and a replay writes it as it
was. The first instance is the test's own state folder, whose remote, a bare repository of the test's folder, is set
by coduck state remote set; an instance that joins is a state folder of its own, which coduck state join makes where the
join is what a test reads, and which syncfixtures makes as a join leaves it where the test reads two instances that
write."""

from __future__ import annotations

import re
import signal

import pytest

import gitfixtures as g
import joinfixtures as jf
import logfixtures as lf
import remotefixtures as rf
import statecases as cases
import statefixtures as sf
import syncfixtures as sync
from joinfixtures import NAME

MAIN = sf.MAIN
PROJECT = rf.PROJECT
CREATED = re.compile(r"created issue (\S+), ")
# The pushed refspec of a join's commit, which names the commit it sends to the remote's main.
SENT = re.compile(r"([0-9a-f]{40}):(?:refs/heads/)?main")

# The names of a kind, a letter, the next id of that letter: ids of another letter never count, also where their
# letters hold it, and neither does a name that follows no rule.
LETTERED = [
    ([], "b", "b1"),
    (["b1-a", "b2-b"], "b", "b3"),
    (["1-a", "2-b", "9"], "b", "b1"),
    (["b9", "b10-x"], "b", "b11"),
    (["ab5-x", "bc7", "cb3", "c4"], "b", "b1"),
    (["b0"], "b", "b1"),
    (["b05", "b1x", "b-1"], "b", "b1"),
    (["b1-a", "c4-x", "c5", "1"], "c", "c6"),
    (["e427-x", "e12", "b3-y", "88-z"], "e", "e428"),
    (["b3-x", "1-a", "2-b"], "", "3"),
]


def made_name(result) -> str:
    assert result.status == 0, result.err
    found = CREATED.match(result.out)
    assert found is not None, result.out
    return found[1]


# ==== the first instance and the ones that join it


def test_the_first_instance_numbers_with_digits_and_a_joined_one_with_its_letter(repo, coduck, isolated, start_server, tmp_path):
    """Rule 400: the first instance makes 20 after 19, and the joined one, whose letter is b, b1 and b2, each kind with
    its own number."""
    one, second, _ = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    first_store, second_store = one.store, second.store

    first = [
        one.run("issue", "new", "-p", "1", "-t", "Count the rows"),
        one.run("product", "new", "-t", "A pond"),
        one.run("project", "new", "-p", "1", "-t", "Rows"),
    ]
    joined = [
        second.run("issue", "new", "-p", "1", "-t", "Count the columns"),
        second.run("issue", "new", "-p", "1", "-t", "Count the cells"),
        second.run("product", "new", "-t", "A lake"),
        second.run("project", "new", "-p", "1", "-t", "Columns"),
    ]

    assert [sf.outcome(result) for result in first] == [
        (0, "created issue 20-count-the-rows, inbox\n", ""),
        (0, "created product 3-a-pond\n", ""),
        (0, "created project 2-rows, open\n", ""),
    ]
    assert [sf.outcome(result) for result in joined] == [
        (0, "created issue b1-count-the-columns, inbox\n", ""),
        (0, "created issue b2-count-the-cells, inbox\n", ""),
        (0, "created product b1-a-lake\n", ""),
        (0, "created project b1-columns, open\n", ""),
    ]
    assert {"issues/20-count-the-rows.md", "products/3-a-pond.md", "projects/2-rows.md"} <= set(sf.files_at(first_store))
    made_there = {"issues/b1-count-the-columns.md", "issues/b2-count-the-cells.md", "products/b1-a-lake.md", "projects/b1-columns.md"}
    assert made_there <= set(sf.files_at(second_store))
    assert [name for name in sf.files_at(second_store) if name.startswith(("issues/2", "products/3", "projects/2"))] == []


# ==== taking a letter


def test_two_instances_joining_at_once_take_two_letters_and_leave_no_stray_commit(coduck, isolated, tmp_path):
    """Rule 401: two joins that built their letter on one main, one of them held at its push until the other was
    accepted. The one held is refused because main moved, throws its commit away, takes in what came and builds again
    with the next letter; no ref of either instance or of the remote reaches the commit thrown away, and the local
    main never held it."""
    remote = jf.shared(coduck, isolated, tmp_path)
    before = g.commit_of(remote, MAIN)
    one, two = jf.machine(coduck, tmp_path, "one"), jf.machine(coduck, tmp_path, "two")
    stopper = one.stopper()
    stopper.arm("hold", sub="push")

    held = one.spawn_join(remote, env=stopper.env)
    stopper.wait_held("push")
    instance, main_while_held = one.pending_id(), sf.main(one.store())
    first = two.join(remote)
    stopper.release()
    second = coduck.finish(held, timeout=60)
    stopper.disarm()

    assert sf.outcome(first) == (0, jf.joined(NAME, remote, "b"), "")
    assert sf.outcome(second) == (0, jf.joined(NAME, remote, "c"), "")
    assert jf.since(remote, before) == ["make instance b", "make instance c"]
    assert (two.letter(), one.letter()) == ("b\n", "c\n")
    assert jf.held_by(remote, "c") == instance
    assert jf.held_by(remote, "b") != instance
    landed = jf.made_instances(remote)
    assert [jf.made_instances(path) for path in (one.store(), two.store())] == [landed, landed[:1]]
    assert (sf.main(one.store()), sf.main(two.store())) == (g.commit_of(remote, MAIN), landed[0])
    sent = [found[1] for call in stopper.calls() if call.sub == "push" for arg in call.args if (found := SENT.fullmatch(arg))]
    assert len(sent) == 2 and sent[1] == landed[1]
    assert sent[0] not in landed
    assert g.commit_info(one.store(), sent[0]).parents == [before]
    assert main_while_held == before


def test_a_letter_that_ids_on_main_use_is_passed_over(coduck, isolated, tmp_path):
    """Rule 401: b is held by an instance, c, d and e are the letters of an issue, a project and a product; fg is no
    letter of the alphabet's order, so f is taken."""
    other = "0f" * 16
    lettered = {
        "instances/b": jf.instance_file(other),
        "issues/c3-a-lettered-issue.md": sf.issue("A lettered issue"),
        "projects/d1-a-lettered-project.md": sf.project("A lettered project"),
        "products/e2-a-lettered-product.md": sf.product("A lettered product"),
        "issues/fg1-two-letters.md": sf.issue("Two letters"),
    }
    remote = jf.shared(coduck, isolated, tmp_path, jf.FILES | lettered)
    before = g.commit_of(remote, MAIN)
    second = jf.machine(coduck, tmp_path)

    joined = second.join(remote)
    made = second.run("issue", "new", "-p", "1", "-t", "Count the rows")

    assert sf.outcome(joined) == (0, jf.joined(NAME, remote, "f"), "")
    assert sf.outcome(made) == (0, "created issue f1-count-the-rows, inbox\n", "")
    assert jf.since(remote, before) == ["make instance f"]
    assert sf.changes(remote, g.commit_of(remote, MAIN)) == {"instances/f": "A"}
    assert jf.held_by(remote, "b") == other
    assert second.letter() == "f\n"


@pytest.mark.parametrize("stop", ["after the push", "after taking it in"])
def test_a_join_stopped_after_its_letter_was_pushed_finds_it_again(stop, coduck, isolated, tmp_path):
    """Rule 401: a kill of the join once the remote took its letter, with the folder made, renamed and current, the
    letter pushed, and after taking it in also main moved to it here, but the letter not written: the second run
    finds on main the file instances/b that holds its own id, and takes b, pushing nothing more; it finds NAME current
    already, so it says nothing of a server started before."""
    remote = jf.shared(coduck, isolated, tmp_path)
    before = g.commit_of(remote, MAIN)
    second = jf.machine(coduck, tmp_path)
    stopper = second.stopper()
    if stop == "after the push":
        stopper.arm("after", sub="push")
        stopped = second.join(remote, env=stopper.env)
    else:
        stopper.arm("hold", sub="push")
        running = second.spawn_join(remote, env=stopper.env)
        stopper.wait_held("push")
        stopper.arm("after", sub="update-ref")
        stopper.release()
        stopped = coduck.finish(running, timeout=60)
    killed_at = stopper.stopped()
    instance, main_at_the_stop, current_at_the_stop = second.pending_id(), sf.main(second.store()), second.current()
    took = g.commit_of(remote, MAIN)

    finished = second.join(remote)

    assert stopped.status == -signal.SIGKILL
    assert killed_at is not None and killed_at.sub == {"after the push": "push", "after taking it in": "update-ref"}[stop]
    assert (main_at_the_stop, current_at_the_stop) == ({"after the push": before, "after taking it in": took}[stop], f"{NAME}\n")
    assert jf.held_by(remote, "b") == instance
    assert sf.outcome(finished) == (0, jf.first_line(NAME, remote, "b"), "")
    assert jf.since(remote, before) == ["make instance b"]
    assert g.commit_of(remote, MAIN) == took == sf.main(second.store())
    assert second.letter() == "b\n"


# ==== the next number within a letter


@pytest.mark.parametrize(("names", "letter", "expected"), LETTERED, ids=[f"lettered-{n}" for n in range(len(LETTERED))])
def test_the_next_id_of_a_letter_counts_only_that_letter(names, letter, expected):
    """Rule 402."""
    assert sf.coduck_module("issues").next_id(names, letter) == expected


@pytest.mark.parametrize(("names", "expected"), cases.NEXT_IDS, ids=[f"next-{n}" for n in range(len(cases.NEXT_IDS))])
def test_the_next_id_of_the_empty_letter_is_of_digits_alone(names, expected):
    """Rule 402: the cases of the next id stand with the empty letter."""
    assert sf.coduck_module("issues").next_id(names, "") == expected


# ==== where the letter is kept


def test_an_instance_without_a_letter_file_makes_ids_of_digits(repo, coduck, isolated, start_server, tmp_path):
    """Rule 403: the first instance has no file letter; a joined one whose file was deleted makes digits too, here the
    same id the first instance made, which is the user's to mind."""
    one, second, _ = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    lettered = second.run("issue", "new", "-p", "1", "-t", "Count the columns")
    (second.folder / jf.LETTER).unlink()

    first = one.run("issue", "new", "-p", "1", "-t", "Count the rows")
    unlettered = second.run("issue", "new", "-p", "1", "-t", "Count the cells")

    assert not (one.folder / jf.LETTER).exists()
    assert sf.outcome(first) == (0, "created issue 20-count-the-rows, inbox\n", "")
    assert sf.outcome(lettered) == (0, "created issue b1-count-the-columns, inbox\n", "")
    assert sf.outcome(unlettered) == (0, "created issue 20-count-the-cells, inbox\n", "")
    assert {"issues/b1-count-the-columns.md", "issues/20-count-the-cells.md"} <= set(sf.files_at(second.store))


def test_an_instance_whose_join_did_not_finish_creates_nothing_until_it_does(coduck, isolated, start_server, tmp_path):
    """Rule 403: a join whose letter's push the remote declined leaves its letter pending; no command and no route
    creates a product, a project or an issue, in rule 403's words, and nothing enters the log, until a second run
    takes the letter."""
    remote = jf.shared(coduck, isolated, tmp_path)
    rf.declining(remote)
    second = jf.machine(coduck, tmp_path)
    stopped = second.join(remote)
    store, log = second.store(), second.repository() / lf.LOG
    main_before = sf.main(store)
    words = f"this instance has not taken its letter yet; run coduck state join {NAME} {remote} again"

    commands = [
        second.run("issue", "new", "-p", "1", "-t", "Count the rows"),
        second.run("product", "new", "-t", "A lake"),
        second.run("project", "new", "-p", "1", "-t", "Columns"),
    ]
    server = start_server(second.env)
    routes = [
        server.post("/api/issues", {"title": "From the page", "product": "1-coduck"}),
        server.post("/api/products", {"title": "A lake"}),
        server.post("/api/projects", {"title": "Columns", "product": "1-coduck"}),
    ]
    server.stop()
    pending, main_while_pending = second.letter(), sf.main(store)
    logged_while_pending = lf.entries(log) if log.exists() else []
    rf.accepting(remote)
    finished = second.join(remote)
    made = second.run("issue", "new", "-p", "1", "-t", "Count the rows")

    assert stopped.status == 1, stopped.err
    assert jf.PENDING.fullmatch(pending or "")
    assert [sf.outcome(result) for result in commands] == [(1, "", f"coduck: {words}\n")] * 3
    assert [(answer.refused, (answer.json or {}).get("error")) for answer in routes] == [(True, words)] * 3
    assert (main_while_pending, logged_while_pending) == (main_before, [])
    assert finished.status == 0, finished.err
    assert sf.outcome(made) == (0, "created issue b1-count-the-rows, inbox\n", "")


# ==== ids are final


def test_an_issue_made_offline_keeps_its_id_after_a_replay(repo, coduck, isolated, start_server, tmp_path):
    """Rule 404: the joined instance makes two issues while no server of its own runs, one on a project's board and
    one a part of the first; meanwhile the first instance's issue reached the remote, and so did an issue of the letter
    b made there by hand, after which an id made again would be another. The joined instance's server, once it starts,
    replays both on the main that came as they were made, the board and the parent still naming them, and pushes them;
    the first instance reads them so after its next turn."""
    one, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    one.serve()
    elsewhere = made_name(one.run("issue", "new", "-p", "1", "-t", "Made on the first"))
    sync.at_rest(one, remote)
    came = jf.by_hand_at(remote, {"issues/b5-made-by-hand.md": sf.issue("Made by hand")})
    made = [made_name(second.run("issue", "new", "-p", "1", "-i", PROJECT, "-t", "Count the rows"))]
    made.append(made_name(second.run("issue", "new", "-c", made[0], "-t", "Count the empty rows")))
    entries = [entry["id"] for entry in lf.entries(second.log)]

    second.serve()
    sync.at_rest(second, remote)
    sync.turned(one, remote)

    files = sf.files_at(remote)
    assert (elsewhere, made) == ("20-made-on-the-first", ["b1-count-the-rows", "b2-count-the-empty-rows"])
    assert [action for _, action in lf.carried(remote, g.commit_of(remote, MAIN), came)] == entries
    assert len(entries) == 2
    issues = sorted(name for name in files if name.startswith("issues/"))
    assert issues == ["issues/19-push-the-state.md", "issues/20-made-on-the-first.md", "issues/b1-count-the-rows.md", "issues/b2-count-the-empty-rows.md", "issues/b5-made-by-hand.md"]
    assert jf.field(files[f"projects/{PROJECT}.md"], "issues") == [jf.ISSUE, "b1-count-the-rows"]
    assert jf.field(files["issues/b1-count-the-rows.md"], "children") == ["b2-count-the-empty-rows"]
    assert second.held() == []
    sync.reads_alike(one, second)
