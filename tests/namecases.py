"""The cases that a review named by its product, its branch and its round is read and written by (`coduck/names.py`):
names with their product, branch and round, the names of before, texts that are no names, the branches git takes and
those it refuses, the refs of names and the refs no name maps to, branches whose refs stand side by side, the round
a new review takes, and the base a full ref of a clone is recorded as. Rules 340 to 342, 344 and 356."""

from __future__ import annotations

from statecases import INVALID_NAMES, VALID_NAMES

PREFIX = "refs/coduck/branches/"

# name, its product, its branch, its round
NAMES = [
    ("1-coduck:instances", "1-coduck", "instances", 1),
    ("2-pond:feature/fix-null-arrays:2", "2-pond", "feature/fix-null-arrays", 2),
    ("b3-reeds:Release/v1.5.0_rc", "b3-reeds", "Release/v1.5.0_rc", 1),
    ("1-coduck:user@host/x", "1-coduck", "user@host/x", 1),
    ("1-coduck:a:2", "1-coduck", "a", 2),
    ("1-coduck:a:10", "1-coduck", "a", 10),
    ("1-coduck:1", "1-coduck", "1", 1),
    ("1-coduck:1:2", "1-coduck", "1", 2),
    ("1-coduck:2", "1-coduck", "2", 1),
    ("1-coduck:a/@1", "1-coduck", "a/@1", 1),
    ("1-coduck:@1:3", "1-coduck", "@1", 3),
    ("1-coduck:a/@", "1-coduck", "a/@", 1),
    ("1-coduck:@", "1-coduck", "@", 1),
    ("1-coduck:@:2", "1-coduck", "@", 2),
    ("1-coduck:a@@b:2", "1-coduck", "a@@b", 2),
    ("1-coduck:a.b/c_d/E-F", "1-coduck", "a.b/c_d/E-F", 1),
    ("1-coduck:a./b", "1-coduck", "a./b", 1),
    ("1-coduck:café/日本", "1-coduck", "café/日本", 1),
    ("1-coduck-tool:main", "1-coduck-tool", "main", 1),
    ("1:main", "1", "main", 1),
    ("0:main:2", "0", "main", 2),
    # A branch and a round of rule 346 whose branch follows the rule of a product is a name in full: the first colon
    # ends the product.
    ("12-fix:2", "12-fix", "2", 1),
    ("v2:3", "v2", "3", 1),
]

# names of before 1.5.0, which hold no product, branch or round
OLD_NAMES = ["12-fix-the-parser", "coduck4-move-the-tree", *VALID_NAMES]

# texts that are no names, of before or by branch
NO_NAMES = [
    "1-coduck:a:1",
    "1-coduck:a b",
    "1-coduck::2",
    "Coduck:a",
    ":a",
    ":",
    "::",
    "1-coduck:",
    "1-coduck:a:",
    "1-coduck:a:0",
    "1-coduck:a:01",
    "1-coduck:a:02",
    "1-coduck:a:2.0",
    "1-coduck:a:b",
    "1-coduck:a:2:3",
    # Rounds that Python's int reads as a number, which a round written in ASCII digits alone is not.
    "1-coduck:a:-2",
    "1-coduck:a:+2",
    "1-coduck:a: 2",
    "1-coduck:a:2 ",
    "1-coduck:a:1_0",
    "1-coduck:a:\u0662",
    # Products that follow no rule of a name.
    "coduck:a",
    "007:a",
    "1-Coduck:a",
    "1_coduck:a",
    "1-coduck-:a",
    "1-coduck/x:a",
    " 1-coduck:a",
    "1-coduck :a",
    # A line end or a NUL after a name, which a pattern that ends in $ lets through.
    "1-coduck:a\n",
    "1-coduck:a:2\n",
    "12-fix\n",
    "1-coduck:a\x00",
    # The short forms of rule 346 that no name in full has: a branch alone, and a branch and a round where the branch
    # follows no rule of a product.
    "instances",
    "feature/fix-null-arrays",
    "Release/v1.5.0_rc",
    "feature/fix-null-arrays:2",
    "instances:2",
    *INVALID_NAMES,
]

# The characters of ASCII besides letters and digits, each as the one character between a and b of a branch: those
# that git refuses anywhere in a branch, and the rest, which it takes there.
REFUSED_BETWEEN = " *:?[\\^~"
TAKEN_BETWEEN = "!\"#$%&'()+,-./;<=>@]_`{|}"

# branches git takes
TAKEN = [
    "main",
    "instances",
    "feature/fix-null-arrays",
    "Release/v1.5.0_rc",
    "user@host/x",
    "a/@1",
    "@1",
    "a/@",
    "@",
    "@@",
    "a@",
    "a@}",
    "{a",
    "HEAD/a",
    "a/HEAD",
    "head",
    "a-",
    "a/-b",
    "a./b",
    "lock",
    "a.lockx",
    "a.lock.b",
    "a.LOCK",
    "1",
    "007",
    "v2",
    "café",
    "日本/語",
    "a\u00a0b",
    "a\u0085b",
    "a" * 300,
    *(f"a{character}b" for character in TAKEN_BETWEEN),
]

# branches git refuses
REFUSED = [
    "",
    "HEAD",
    "-",
    "-a",
    "-a/b",
    "a..b",
    "..",
    "a...b",
    "a/../b",
    ".",
    ".a",
    "a/.b",
    "a/./b",
    "a/.",
    ".lock",
    "a.lock",
    "a/b.lock",
    "a.lock/b",
    "a.lock.lock",
    "a.",
    "a/b.",
    "/",
    "/a",
    "a/",
    "a//b",
    "@{",
    "a@{",
    "a@{b",
    "a@{1}",
    "@{-1}",
    " a",
    "a ",
    "a\n",
    *(f"a{character}b" for character in REFUSED_BETWEEN),
    *(f"a{chr(code)}b" for code in [*range(1, 32), 127]),
]

# name, its ref
REFS = [
    ("1-coduck:instances", f"{PREFIX}1-coduck/instances/@1"),
    ("2-pond:feature/fix-null-arrays:2", f"{PREFIX}2-pond/feature/fix-null-arrays/@2"),
    ("b3-reeds:Release/v1.5.0_rc", f"{PREFIX}b3-reeds/Release/v1.5.0_rc/@1"),
    ("1-coduck:user@host/x", f"{PREFIX}1-coduck/user@@host/x/@1"),
    ("1-coduck:a:10", f"{PREFIX}1-coduck/a/@10"),
    ("1-coduck:a/@1", f"{PREFIX}1-coduck/a/@@1/@1"),
    ("1-coduck:a/@2:2", f"{PREFIX}1-coduck/a/@@2/@2"),
    ("1-coduck:@1:3", f"{PREFIX}1-coduck/@@1/@3"),
    ("1-coduck:a/@", f"{PREFIX}1-coduck/a/@@/@1"),
    ("1-coduck:@", f"{PREFIX}1-coduck/@@/@1"),
    ("1-coduck:@:2", f"{PREFIX}1-coduck/@@/@2"),
    ("1-coduck:a@", f"{PREFIX}1-coduck/a@@/@1"),
    ("1-coduck:a@@b:2", f"{PREFIX}1-coduck/a@@@@b/@2"),
    ("1-coduck:1", f"{PREFIX}1-coduck/1/@1"),
    ("1-coduck:1:2", f"{PREFIX}1-coduck/1/@2"),
    ("1-coduck:café/日本", f"{PREFIX}1-coduck/café/日本/@1"),
    ("12-fix:2", f"{PREFIX}12-fix/2/@1"),
]

# refs under the prefix that no name maps to
REFS_OF_NO_NAME = [
    PREFIX.removesuffix("/"),
    PREFIX + "1-coduck",
    PREFIX + "12-fix-the-parser",
    PREFIX + "@1",
    PREFIX + "1-coduck/@1",
    PREFIX + "1-coduck/a",
    PREFIX + "1-coduck/a/@",
    PREFIX + "1-coduck/@/@1",
    PREFIX + "1-coduck/a/@0",
    PREFIX + "1-coduck/a/@01",
    PREFIX + "1-coduck/a/@x",
    PREFIX + "1-coduck/a/@+2",
    PREFIX + "1-coduck/a/@1_0",
    PREFIX + "1-coduck/a/@\u0662",
    PREFIX + "1-coduck/a/@@1",
    PREFIX + "1-coduck/a/@1/@1",
    PREFIX + "1-coduck/a@b/@1",
    PREFIX + "1-coduck/a@@@b/@1",
    PREFIX + "1-coduck/HEAD/@1",
    PREFIX + "1-coduck/-a/@1",
    PREFIX + "Coduck/a/@1",
    PREFIX + "coduck/a/@1",
    PREFIX + "007/a/@1",
]

# Branches of the product 1-coduck, each with a round, whose refs all stand in one repository: a branch that is the
# start of another, and branch components that are @ and a round's digits beside the rounds of a shorter branch.
SIDE_BY_SIDE = [
    ("a", 1),
    ("a", 2),
    ("a/1", 1),
    ("a/@1", 1),
    ("a/@2", 1),
    ("a/@2", 2),
    ("a/b", 1),
    ("a/b/c", 1),
    ("ab", 1),
    ("a@", 1),
    ("a/@", 1),
    ("@1", 1),
    ("@", 1),
]

# The names of the reviews of the state repository, as the listing gives them, a product and a branch, and the round
# a new review of them takes: one more than the highest round among the names of that product and branch, 1 where
# there is none, nothing else counting.
ROUNDS = [
    ([], "1-coduck", "a", 1),
    (["1-coduck:a"], "1-coduck", "a", 2),
    (["1-coduck:a", "1-coduck:a:2"], "1-coduck", "a", 3),
    (["1-coduck:a:2"], "1-coduck", "a", 3),
    (["1-coduck:a", "1-coduck:a:3"], "1-coduck", "a", 4),
    (["1-coduck:a:10", "1-coduck:a:9", "1-coduck:a"], "1-coduck", "a", 11),
    (["1-coduck:feature/x", "1-coduck:feature/x:2"], "1-coduck", "feature/x", 3),
    (["2-pond:a", "11-coduck:a", "1-coduck-x:a:4"], "1-coduck", "a", 1),
    (["1-coduck:a/b", "1-coduck:ab", "1-coduck:x/a", "1-coduck:A:3", "1-coduck:a/@1"], "1-coduck", "a", 1),
    (["1-coduck:a:5"], "1-coduck", "a/b", 1),
    (["1-coduck:a:2"], "1-coduck", "2", 1),
    (["1-coduck:2"], "1-coduck", "2", 2),
    (["1-coduck", "1-coduck-a", "12-a", "a1"], "1-coduck", "a", 1),
    (["12-feature", "coduck4-feature"], "1-coduck", "feature", 1),
    (["1-coduck:a:1", "1-coduck:a:02", f"{PREFIX}1-coduck/a/@01", f"{PREFIX}1-coduck/a/@0"], "1-coduck", "a", 1),
    (["1-coduck:a", "2-pond:a:5", "1-coduck:b:7", "12-a", "1-coduck:a:3"], "1-coduck", "a", 4),
]

# A full ref or a short name of a base, the remote of the clone it was read in or None where none is given, and the
# base's name: a local branch's name, a remote branch's name after its remote, else after the first component of what
# follows refs/remotes/, and a short name as it is.
BASES = [
    ("refs/heads/main", None, "main"),
    ("refs/heads/release/1.5", None, "release/1.5"),
    ("refs/heads/main", "origin", "main"),
    ("refs/remotes/origin/main", "origin", "main"),
    ("refs/remotes/origin/main", None, "main"),
    ("refs/remotes/origin/release/1.5", "origin", "release/1.5"),
    ("refs/remotes/origin/release/1.5", None, "release/1.5"),
    ("refs/remotes/origin/main", "fork", "main"),
    ("refs/remotes/origin/main", "orig", "main"),
    ("refs/remotes/team/upstream/main", "team/upstream", "main"),
    ("refs/remotes/team/upstream/main", None, "upstream/main"),
    ("refs/remotes/team/upstream/main", "team", "upstream/main"),
    ("main", None, "main"),
    ("release/1.5", None, "release/1.5"),
    ("main", "origin", "main"),
    ("origin/main", "origin", "origin/main"),
]
