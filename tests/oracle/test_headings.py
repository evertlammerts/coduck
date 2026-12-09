"""Rule 67: a change on the page is headed by its function, by the rules git ships for the file's language, which
change no line of any diff, give way to a repo's own attributes and stay out of every command that writes a
worktree."""

import re

import pytest

import gitfixtures as g
from conftest import NAMES, git_config

PAGE = """class ReviewPage:
    def __init__(self, rows):
        self.rows = rows

    def render(self):
        frame = self.rows
        first = 1
        second = 2
        third = 3
        return frame
"""

# A method whose change git's diff of the plain rules and its patience diff split into different lines.
STEPS = "baca}}}}ba}a", "baca}}a}}ab}a"
STEP_LINES = {"a": "        first()\n", "b": "        second()\n", "c": "        third()\n", "}": "        pass\n"}
# A method whose line 5 git's default diff keeps and its patience diff rewrites, and whose patience diff counts eight
# added and nine removed lines where the default counts one and two.
MOVED = "}}cc}a}aabcaca", "b}cc}a}aacaca"

CALC_CPP = """#include <vector>

int scale(int value, int factor) {
    int result = value;
    int unused = 0;
    int more = 1;
    int most = 2;
    result *= factor;
    unused += 1;
    return result;
}
"""

CALC_JAVA = """package calc;

public class Calc {
    private final int factor = 2;

    public int scale(int value) {
        int result = value;
        int unused = 0;
        int more = 1;
        int most = 2;
        result *= factor;
        unused += 1;
        return result;
    }
}
"""

LIB_RS = """pub struct Calc {
    factor: i64,
}

impl Calc {
    pub fn scale(&self, value: i64) -> i64 {
        let result = value;
        let unused = 0;
        let more = 1;
        let most = 2;
        let scaled = result * self.factor;
        let _ = (unused, more, most);
        scaled
    }
}
"""

CALC_GO = """package calc

type Calc struct {
\tfactor int
}

func (c Calc) Scale(value int) int {
\tresult := value
\tunused := 0
\tmore := 1
\tmost := 2
\tresult *= c.factor
\t_ = unused + more + most
\treturn result
}
"""

GUIDE = """# Guide

Read this first.

## Install

Run the installer.
Then check the version.
Then run the tool.
And read what it prints.
"""

def rewritten(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new)


def stepped(steps: str) -> str:
    return "class Relation:\n    def method(self):\n" + "".join(STEP_LINES[c] for c in steps)


# Each file in a language git has rules for: its text on main, its text on the branch, and the heading that git's
# rules for the language give the change.
LANGUAGES = {
    "page.py": (PAGE, rewritten(PAGE, "third = 3", "third = 33"), "def render(self):"),
    "steps.py": (stepped(STEPS[0]), stepped(STEPS[1]), "def method(self):"),
    "calc.cpp": (CALC_CPP, rewritten(CALC_CPP, "result *= factor;", "result *= factor + 0;"), "int scale(int value, int factor) {"),
    "Calc.java": (CALC_JAVA, rewritten(CALC_JAVA, "result *= factor;", "result *= factor + 0;"), "public int scale(int value) {"),
    "lib.rs": (LIB_RS, rewritten(LIB_RS, "result * self.factor", "result * self.factor * 1"), "pub fn scale(&self, value: i64) -> i64 {"),
    "calc.go": (CALC_GO, rewritten(CALC_GO, "result *= c.factor", "result *= c.factor * 1"), "func (c Calc) Scale(value int) int {"),
    "guide.md": (GUIDE, rewritten(GUIDE, "Then run the tool.", "Then run the tool once."), "## Install"),
}


def review_of(repo, coduck, note, paths) -> str:
    """The name of a review of a branch that changes each of the files, which main holds as they were."""
    g.commit_on_main(repo, {path: LANGUAGES[path][0] for path in paths}, "Add files in several languages")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {path: LANGUAGES[path][1] for path in paths}, "Change a line of each")
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


def shown(server, name: str, path: str) -> list[dict]:
    """The hunks of the file as the page reads them."""
    return server.get(f"/api/reviews/{name}/file?path={path}").expect_ok().json["hunks"]


def plain(repo, path: str) -> list[dict]:
    """The hunks of git's text diff of the file with no attributes, in the form the page reads."""
    patch = g.text_diff(repo.root, g.merge_base(repo.root, "main", "feature"), g.head(repo.worktree), path)
    hunks: list[dict] = []
    for line in patch.split("\n"):
        found = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$", line)
        if found:
            old, old_lines, new, new_lines, header = found.groups()
            hunks.append({"oldStart": int(old), "oldLines": int(old_lines or 1), "newStart": int(new), "newLines": int(new_lines or 1), "header": header, "lines": []})
        elif hunks and line[:1] in (" ", "+", "-"):
            hunks[-1]["lines"].append(line)
    return hunks


def lines_of(hunks: list[dict]) -> list:
    """Which lines each hunk holds, without its heading."""
    return [
        (h["oldStart"], h["oldLines"], h["newStart"], h["newLines"], [line if isinstance(line, str) else line["type"] + line["text"] for line in h["lines"]])
        for h in hunks
    ]


def headings(hunks: list[dict]) -> list[str]:
    return [h["header"] for h in hunks]


def test_a_python_change_is_headed_by_its_method(repo, coduck, server, note):
    name = review_of(repo, coduck, note, ["page.py"])

    hunks = shown(server, name, "page.py")

    assert headings(hunks) == ["def render(self):"]
    assert headings(plain(repo, "page.py")) == ["class ReviewPage:"]


def test_the_heading_rules_change_no_hunk(repo, coduck, note, start_server):
    name = review_of(repo, coduck, note, list(LANGUAGES))
    # A user's own setting of an algorithm for git's python rules would change which lines the diff holds.
    server = start_server(git_config(NAMES | {"diff.python.algorithm": "patience"}))

    for path, (_, _, heading) in LANGUAGES.items():
        hunks = shown(server, name, path)
        assert lines_of(hunks) == lines_of(plain(repo, path)), path
        assert headings(hunks) == [heading] * len(hunks), path


@pytest.mark.parametrize(("attributes", "heading"), [("*.py diff=tex\n", ""), ("*.py !diff\n", "class ReviewPage:"), ("*.py -diff\n", "class ReviewPage:")])
def test_a_repos_own_attributes_win(repo, coduck, server, note, attributes, heading):
    g.commit_on_main(repo, {".gitattributes": attributes}, "Say how python files are diffed")
    # Git reads a repo's .gitattributes from what its main worktree has checked out.
    g.git(repo.root, "checkout", "-q", "main")
    g.detach(repo.root)
    name = review_of(repo, coduck, note, ["page.py"])

    hunks = shown(server, name, "page.py")

    assert headings(hunks) == [heading]
    assert lines_of(hunks) == lines_of(plain(repo, "page.py"))


def test_only_the_shown_diff_uses_the_shipped_attributes(repo, coduck, server, note, isolated):
    name = review_of(repo, coduck, note, ["page.py"])
    head = g.head(repo.worktree)
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    attributes = isolated.home / ".config" / "git" / "attributes"
    attributes.parent.mkdir(parents=True, exist_ok=True)
    attributes.write_text("*.txt text eol=crlf\n")

    assert headings(shown(server, name, "page.py")) == ["def render(self):"]
    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert (repo.worktree / "notes.txt").read_bytes() == (g.NOTES_ON_BRANCH + "epsilon\n").replace("\n", "\r\n").encode()


def test_the_folder_the_server_runs_in_plays_no_part(repo, coduck, note, start_server, tmp_path):
    name = review_of(repo, coduck, note, ["page.py"])
    folder = tmp_path / "server-1"
    folder.mkdir()
    (folder / ".gitattributes").write_text("*.py diff=tex\n")

    server = start_server()

    assert server.folder == folder
    hunks = shown(server, name, "page.py")
    assert headings(hunks) == ["def render(self):"]


# A setting that names another diff algorithm, and the attributes the repo needs for it to reach a diff.
ALGORITHMS = {
    "for every diff": ({"diff.algorithm": "patience"}, None),
    "for a rule set": ({"diff.python.algorithm": "patience"}, "*.py diff=python\n"),
}


@pytest.mark.parametrize("setting", ALGORITHMS)
def test_no_algorithm_setting_moves_a_thread_or_a_count(repo, coduck, note, start_server, setting):
    settings, attributes = ALGORITHMS[setting]
    g.commit_on_main(repo, {"moved.py": stepped(MOVED[0])} | ({".gitattributes": attributes} if attributes else {}), "Add a method")
    if attributes:
        g.git(repo.root, "checkout", "-q", "main")
        g.detach(repo.root)
    g.merge_into_branch(repo.worktree, "main")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    plain_server, set_server = start_server(), start_server(git_config(NAMES | settings))
    tid = plain_server.new_thread(name, path="moved.py", side="new", lines=(5, 5), commit=g.head(repo.worktree), body="On the third step.")
    g.commit_files(repo.worktree, {"moved.py": stepped(MOVED[1])}, "Rework the method")

    def where(server) -> dict:
        thread = server.thread(name, tid)
        return {key: thread[key] for key in ("outdated", "position", "place")}

    def counts(server) -> list:
        return [(f["additions"], f["deletions"]) for f in server.review(name)["files"] if f["path"] == "moved.py"]

    assert where(plain_server) == {"outdated": False, "position": {"startLine": 5, "endLine": 5}, "place": {"startLine": 5, "endLine": 5}}
    assert where(set_server) == where(plain_server)
    assert counts(plain_server) == [(1, 2)]
    assert counts(set_server) == counts(plain_server)
