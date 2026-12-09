"""Rules 430 and 432 where the oracle tests do not decide them: a command run in a clone that finds its review there
adds the clone to the registry, a write, so where clones.json cannot be read it refuses in the words of every write
of the registry, while the same command run outside every clone reads the registry as empty and works."""

import re

import gitfixtures as g
import statefixtures as sf


def test_a_command_in_a_clone_refuses_an_unreadable_registry_and_one_outside_every_clone_works(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    file = isolated.state / "coduck" / "clones.json"
    file.write_text("{\"format\": 2, \"clones\": {}}\n")
    before = g.commit_of(store, g.review_ref(name))

    inside = [coduck(repo.worktree, "review", "show"), coduck(repo.worktree, "review", "reply", "conversation", note("From the clone.\n"))]
    unchanged = g.commit_of(store, g.review_ref(name))
    shown = coduck(tmp_path, "review", "show", "-r", name)
    replied = coduck(tmp_path, "review", "reply", "-r", name, "conversation", note("From elsewhere.\n"))

    refused = re.compile(rf"coduck: the registry of clones {re.escape(str(file))} cannot be read: it is in format 2, and this version reads format 1; mend it or take it away\n")
    assert [(r.status, r.out, refused.fullmatch(r.err) is not None) for r in inside] == [(1, "", True)] * 2, [r.err for r in inside]
    assert unchanged == before
    assert (shown.status, "no clone on this machine" in shown.out.split("\n")) == (0, True), shown.err
    assert sf.outcome(replied) == (0, f"reply: review {name}, thread conversation\n", "")
    assert file.read_text() == "{\"format\": 2, \"clones\": {}}\n"
