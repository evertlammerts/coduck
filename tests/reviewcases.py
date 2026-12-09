"""The names of reviews kept in the state repository: what a title gives at opening, the id a review of a clone gets
when the migration brings it in, how a name given on the command line or in an address is found, which id a new
review takes, the record of format 8 that the migration makes of one of format 7, and the record of format 9 that
its step inside the state repository makes of that one, rule 361. Data alone."""

from statecases import Refused

# How the command and the routes say that a text names no review.
NAMED_HOW = "a review is named in full, by its branch, or by its branch and round, and one opened before 1.5.0 by its id or by its words, as coduck review list prints them"


def nothing(given: str) -> Refused:
    return Refused(f"there is no review {given}: {NAMED_HOW}", not_found=True)


def stored_older(name: str, form: int) -> str:
    """How a review of the state repository in a format below 8 is refused: migrate reads clones, so it is no advice
    here."""
    return f"review {name} is in format {form}, which this version of CoDuck does not read"


def kept_in_the_clone(branch: str, ref: str, product: str = "1-coduck") -> str:
    """How a command without -r refuses where the store holds no open review of the branch in the product of the clone
    and the clone still keeps one, under ref, as versions before 1.0.0 kept it."""
    return f"branch {branch} has no open review of product {product}, which this clone still keeps {ref} from before 1.0.0; run coduck state migrate"


# a repo's name, the letters its reviews' ids take in the migration: the name casefolded and without anything outside
# a to z, or r when nothing is left
MIGRATED = [
    ("coduck", "coduck"),
    ("example-tool", "exampletool"),
    ("2-step", "step"),
    ("42", "r"),
    ("Ünïcode", "ncode"),
    ("Page.Split_Two", "pagesplittwo"),
]

# name, the names of the reviews of the state repository, the text given, the name it gives or how it is refused
LOOKUPS = [
    ("the exact name before an id", ["7", "7-other-words"], "7", "7"),
    ("an id", ["19-x"], "19", "19-x"),
    ("a full name", ["19", "19-x"], "19-x", "19-x"),
    ("the words", ["19-x", "20-y"], "x", "19-x"),
    ("an id of letters and a number, as a migrated review has", ["coduck4-x"], "coduck4", "coduck4-x"),
    ("the words of a migrated review", ["coduck4-fix-the-split"], "fix-the-split", "coduck4-fix-the-split"),
    ("an id before the words of another", ["5-x", "6-5"], "5", "5-x"),
    ("an address of before names nothing", ["coduck4-x"], "coduck/4", nothing("coduck/4")),
    ("the number of a review of before names nothing", ["coduck4-x"], "4", nothing("4")),
    ("an id held by two", ["7-a", "7-b"], "7", Refused("review 7 is the id of 7-a and 7-b; name the review in full")),
    ("words held by two", ["1-split", "2-split"], "split", Refused("split is the words of 1-split and 2-split; name the review in full")),
    ("an id in capitals", ["coduck4-x"], "Coduck4", nothing("Coduck4")),
    ("a part of the words", ["19-wait-never-returns"], "wait", nothing("wait")),
    ("no review at all", [], "1", nothing("1")),
]

# the names of the reviews of the state repository, the id the next review opened takes: one more than the highest id
# of digits alone, ids with letters never counting
NEXT = [
    ([], "1"),
    (["coduck4-x"], "1"),
    (["coduck4-x", "1-a", "2-b"], "3"),
    (["9", "10-x"], "11"),
    (["7-a", "7-b", "tool12-y"], "8"),
]

# Placeholders the test fills in: the clone's git directory, and the merge base and head of the review's branch.
CLONE, BASE, HEAD = "<clone>", "<base>", "<head>"
# The clones the cases of RECORDS are kept in, each with the URL of its remote origin, none for the second, and the
# products of the state repository and the map file the migration of those cases reads.
RECORD_CLONES = {"tool": "https://example.test/tool", "pages": None}
RECORD_PRODUCTS = {"1-the-tool": "https://example.test/tool", "2-pages": None}
RECORD_MAP = "* 2-pages\n"
OPENED = "2026-11-20T10:00:00+00:00"
FINISHED = "2026-11-21T09:30:00+00:00"

# name, the clone, the review's number, its record in format 7, the record in format 8 the migration gives it
RECORDS = [
    (
        "an open review with a project and an origin, its product found from that remote",
        "tool",
        1,
        {"format": 7, "reviewers": [], "repo": "tool", "branch": "split", "base": "refs/heads/main", "title": "Keep the split as tall as its column", "author": "page-session", "opened": OPENED, "state": "open", "project": "split-view", "origin": "https://example.test/tool"},
        {
            "format": 8,
            "reviewers": [],
            "product": "1-the-tool",
            "clone": CLONE,
            "origin": "https://example.test/tool",
            "found": {"remote": "origin", "url": "https://example.test/tool"},
            "formerly": "tool/1",
            "branch": "split",
            "base": "refs/heads/main",
            "title": "Keep the split as tall as its column",
            "author": "page-session",
            "opened": OPENED,
            "state": "open",
        },
    ),
    (
        "a done review whose reviewer an older migration pinned, its product found from the remote too",
        "tool",
        2,
        {"format": 7, "reviewers": ["Eva"], "repo": "tool", "branch": "split", "base": "refs/heads/main", "title": "Draw the split again", "author": "page-session", "opened": OPENED, "state": "done", "project": "split-view", "origin": "https://example.test/tool", "finished": FINISHED, "doneBase": BASE, "doneHead": HEAD},
        {
            "format": 8,
            "reviewers": ["Eva"],
            "product": "1-the-tool",
            "clone": CLONE,
            "origin": "https://example.test/tool",
            "found": {"remote": "origin", "url": "https://example.test/tool"},
            "formerly": "tool/2",
            "branch": "split",
            "base": "refs/heads/main",
            "title": "Draw the split again",
            "author": "page-session",
            "opened": OPENED,
            "state": "done",
            "finished": FINISHED,
            "doneBase": BASE,
            "doneHead": HEAD,
        },
    ),
    (
        "an open review of a clone without a remote and without a project, its product from the map's star",
        "pages",
        1,
        {"format": 7, "reviewers": [], "repo": "pages", "branch": "split", "base": "refs/heads/main", "title": "Move the pages", "author": "pages-session", "opened": OPENED, "state": "open"},
        {"format": 8, "reviewers": [], "product": "2-pages", "clone": CLONE, "formerly": "pages/1", "branch": "split", "base": "refs/heads/main", "title": "Move the pages", "author": "pages-session", "opened": OPENED, "state": "open"},
    ),
    (
        "a review an old version merged, with its merge commit",
        "pages",
        2,
        {"format": 7, "reviewers": ["Eva"], "repo": "pages", "branch": "split", "base": "refs/heads/main", "title": "Merge the pages", "author": "pages-session", "opened": OPENED, "state": "merged", "finished": FINISHED, "mergeCommit": HEAD, "mergedBase": BASE, "mergedHead": HEAD},
        {"format": 8, "reviewers": ["Eva"], "product": "2-pages", "clone": CLONE, "formerly": "pages/2", "branch": "split", "base": "refs/heads/main", "title": "Merge the pages", "author": "pages-session", "opened": OPENED, "state": "merged", "finished": FINISHED, "mergeCommit": HEAD, "mergedBase": BASE, "mergedHead": HEAD},
    ),
    (
        "a review an old version closed without a span",
        "pages",
        3,
        {"format": 7, "reviewers": ["Eva"], "repo": "pages", "branch": "split", "base": "refs/heads/main", "title": "Close the pages", "author": "pages-session", "opened": OPENED, "state": "closed", "project": "pages-move", "finished": FINISHED, "closedBase": None, "closedHead": None},
        {"format": 8, "reviewers": ["Eva"], "product": "2-pages", "clone": CLONE, "formerly": "pages/3", "branch": "split", "base": "refs/heads/main", "title": "Close the pages", "author": "pages-session", "opened": OPENED, "state": "closed", "finished": FINISHED, "closedBase": None, "closedHead": None},
    ),
    (
        "an open review against the branch of the remote that found its product",
        "tool",
        3,
        {"format": 7, "reviewers": [], "repo": "tool", "branch": "split", "base": "refs/remotes/origin/main", "title": "Follow the remote", "author": "page-session", "opened": OPENED, "state": "open", "origin": "https://example.test/tool"},
        {"format": 8, "reviewers": [], "product": "1-the-tool", "clone": CLONE, "origin": "https://example.test/tool", "found": {"remote": "origin", "url": "https://example.test/tool"}, "formerly": "tool/3", "branch": "split", "base": "refs/remotes/origin/main", "title": "Follow the remote", "author": "page-session", "opened": OPENED, "state": "open"},
    ),
    (
        "an open review against the branch of another remote",
        "tool",
        4,
        {"format": 7, "reviewers": [], "repo": "tool", "branch": "split", "base": "refs/remotes/upstream/release/1.5", "title": "Follow another remote", "author": "page-session", "opened": OPENED, "state": "open", "origin": "https://example.test/tool"},
        {"format": 8, "reviewers": [], "product": "1-the-tool", "clone": CLONE, "origin": "https://example.test/tool", "found": {"remote": "origin", "url": "https://example.test/tool"}, "formerly": "tool/4", "branch": "split", "base": "refs/remotes/upstream/release/1.5", "title": "Follow another remote", "author": "page-session", "opened": OPENED, "state": "open"},
    ),
]
# The remote tracking branches the cases of RECORDS name as their bases, which their clones hold at main.
RECORD_TRACKED = ("origin/main", "upstream/release/1.5")

# the name of a case of RECORDS, the record of format 9 that the step inside the state repository makes of its record
# of format 8, rule 361: no clone, which goes into the registry; found by its URL alone; the base by its branch name,
# with the URL of the remote that found the product where it is that remote's branch, rule 356; and the span, an open
# review's from the trailers of its newest commit that name two commits, a finished one's from the span it recorded
RECORDS_9 = {
    "an open review with a project and an origin, its product found from that remote": {
        "format": 9,
        "reviewers": [],
        "product": "1-the-tool",
        "origin": "https://example.test/tool",
        "found": {"url": "https://example.test/tool"},
        "formerly": "tool/1",
        "branch": "split",
        "base": "main",
        "head": HEAD,
        "mergeBase": BASE,
        "title": "Keep the split as tall as its column",
        "author": "page-session",
        "opened": OPENED,
        "state": "open",
    },
    "a done review whose reviewer an older migration pinned, its product found from the remote too": {
        "format": 9,
        "reviewers": ["Eva"],
        "product": "1-the-tool",
        "origin": "https://example.test/tool",
        "found": {"url": "https://example.test/tool"},
        "formerly": "tool/2",
        "branch": "split",
        "base": "main",
        "head": HEAD,
        "mergeBase": BASE,
        "title": "Draw the split again",
        "author": "page-session",
        "opened": OPENED,
        "state": "done",
        "finished": FINISHED,
        "doneBase": BASE,
        "doneHead": HEAD,
    },
    "an open review of a clone without a remote and without a project, its product from the map's star": {"format": 9, "reviewers": [], "product": "2-pages", "formerly": "pages/1", "branch": "split", "base": "main", "head": HEAD, "mergeBase": BASE, "title": "Move the pages", "author": "pages-session", "opened": OPENED, "state": "open"},
    "a review an old version merged, with its merge commit": {"format": 9, "reviewers": ["Eva"], "product": "2-pages", "formerly": "pages/2", "branch": "split", "base": "main", "head": HEAD, "mergeBase": BASE, "title": "Merge the pages", "author": "pages-session", "opened": OPENED, "state": "merged", "finished": FINISHED, "mergeCommit": HEAD, "mergedBase": BASE, "mergedHead": HEAD},
    "a review an old version closed without a span": {"format": 9, "reviewers": ["Eva"], "product": "2-pages", "formerly": "pages/3", "branch": "split", "base": "main", "head": None, "mergeBase": None, "title": "Close the pages", "author": "pages-session", "opened": OPENED, "state": "closed", "finished": FINISHED, "closedBase": None, "closedHead": None},
    "an open review against the branch of the remote that found its product": {
        "format": 9,
        "reviewers": [],
        "product": "1-the-tool",
        "origin": "https://example.test/tool",
        "found": {"url": "https://example.test/tool"},
        "formerly": "tool/3",
        "branch": "split",
        "base": "main",
        "baseRemote": "https://example.test/tool",
        "head": HEAD,
        "mergeBase": BASE,
        "title": "Follow the remote",
        "author": "page-session",
        "opened": OPENED,
        "state": "open",
    },
    "an open review against the branch of another remote": {
        "format": 9,
        "reviewers": [],
        "product": "1-the-tool",
        "origin": "https://example.test/tool",
        "found": {"url": "https://example.test/tool"},
        "formerly": "tool/4",
        "branch": "split",
        "base": "release/1.5",
        "head": HEAD,
        "mergeBase": BASE,
        "title": "Follow another remote",
        "author": "page-session",
        "opened": OPENED,
        "state": "open",
    },
}
