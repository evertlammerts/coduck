"""How a thread on a file as a whole follows its path, rule 122. On the side new it is current while the branch head
holds an entry at its path that is no folder, whatever the file holds; on the side old, on a file the branch deletes,
while the merge base is the commit it was written on and the head holds nothing at its path. Data alone.

A step changes the repo after the thread is written: ("branch", files) commits the files on the review's branch, a
text, bytes, or None for a file that goes; ("rename", old, new) renames a file on the branch; ("main", files) commits
the files on main; ("rebase",) rebases the branch onto main."""

# The files of the review's branch that the cases start from, a branch of its own made from main: it changes NEW_PATH,
# deletes OLD_PATH, which main holds, and leaves UNCHANGED as main has it, which takes a thread as a whole all the same.
NEW_PATH = "notes.txt"
OLD_PATH = "gone.txt"
UNCHANGED = "calc.py"
# What the branch of the side old deletes, which main holds.
OLD_TEXT = "a file the branch deletes\n"
BINARY = b"\x00\x01\x02 no text\n"

# name, the side, the path, the steps, whether the thread is current after them
FOLLOWS = [
    ("an edit of the file keeps it", "new", NEW_PATH, [("branch", {NEW_PATH: "alpha\nbeta\ngamma\ndelta\nepsilon\n"})], True),
    ("emptying the file keeps it", "new", NEW_PATH, [("branch", {NEW_PATH: ""})], True),
    ("its removal outdates it", "new", NEW_PATH, [("branch", {NEW_PATH: None})], False),
    ("a rename outdates it", "new", NEW_PATH, [("rename", NEW_PATH, "list.txt")], False),
    ("a rebase that keeps the file keeps it", "new", NEW_PATH, [("main", {"other.txt": "other\n"}), ("rebase",)], True),
    ("the file becoming binary keeps it", "new", NEW_PATH, [("branch", {NEW_PATH: BINARY})], True),
    ("the file becoming a folder outdates it", "new", NEW_PATH, [("branch", {NEW_PATH: None}), ("branch", {f"{NEW_PATH}/inner.txt": "inner\n"})], False),
    ("a removal and a return keep it", "new", NEW_PATH, [("branch", {NEW_PATH: None}), ("branch", {NEW_PATH: "back\n"})], True),
    ("a file the branch never changes keeps it through a commit elsewhere", "new", UNCHANGED, [("branch", {"other.txt": "other\n"})], True),
    ("a commit elsewhere on the branch keeps one on a deleted file", "old", OLD_PATH, [("branch", {"other.txt": "other\n"})], True),
    ("the base moving outdates one on a deleted file", "old", OLD_PATH, [("main", {"other.txt": "other\n"}), ("rebase",)], False),
    ("the file coming back at the head outdates one on a deleted file", "old", OLD_PATH, [("branch", {OLD_PATH: "back again\n"})], False),
]
