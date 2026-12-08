"""The watch and the commits of a comments ref that are no news, where the oracle tests do not reach them: the commit
a migration adds on a comments ref is left out, as wait leaves it out and as review.NO_NEWS names it, while a comment
after it is told."""

import gitfixtures as g
import statefixtures as sf
from coduck import comments, common, watch
from coduck import state as store

AGENT = common.Writer("ada", common.AGENT)


def lines_since(before: dict[str, str]) -> list[dict]:
    where = store.repository()
    assert where is not None
    return list(watch.lines(where, watch.changes(where, before, watch.tips(where)), watch.Filters()))


def test_the_migrate_commit_of_a_comments_ref_is_no_line_of_the_watch(isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A")})
    path = sf.state_path(isolated)
    ref = sf.comments_ref("issues", "1-a")
    comments.act(AGENT, "issue", "1-a", {"kind": "thread", "body": "Is this still so?"})
    before = watch.tips(store.repository())

    tip = g.git(path, "rev-parse", ref).strip()
    migrated = g.git(path, "commit-tree", f"{tip}^{{tree}}", "-p", tip, "-m", "migrate by coduck").strip()
    g.git(path, "update-ref", ref, migrated, tip)
    after_migration = lines_since(before)
    comments.act(AGENT, "issue", "1-a", {"kind": "thread", "body": "And now?"})
    after_comment = lines_since(before)

    assert after_migration == []
    assert [(line["name"], line["event"], line["subject"]) for line in after_comment] == [("1-a", "comment", "comment on issue 1-a")]
