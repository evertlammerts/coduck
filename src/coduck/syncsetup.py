"""coduck gh sync setup, the guided way to a sync config (rules 805 to 809 and 927 to 937): the function that adds
its arguments and the one that runs it, the questions (`Setup`), the address on GitHub that an answer names
(`named`), the summary of seven numbered lines with what the first sync run would create, what each line opens,
what follows the yes, and the one part that prints the lines and reads the answers, in its two forms. `Plain` is
the plain form: a question starts in column 1, all else is indented, an answer is a line at the prompt, and the
markers are the words ok, warning and not taken. `Drawn` is the drawn form, which setup takes at a terminal
(`chosen`): a banner, a marker in column 1, the summary between rules, one line of progress that a thread turns,
and a list whose mark the arrow keys move in place, in one of two sets of characters (`Signs`). The wizard hands
that part its lines, a question, a list with its rows and its marked row, a result, a warning, a refusal, the
summary and a step of progress, and decides nothing by how they look. `LARGE`, `SHOWN`, `CUT`, `TICK` and `ESCAPE`
are read from the module at each use."""

from __future__ import annotations

import argparse
import codecs
import io
import json
import locale
import os
import re
import select
import shlex
import shutil
import sys
import termios
import textwrap
import threading
import tomllib
import tty
import unicodedata
import urllib.parse
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import zip_longest
from pathlib import Path
from typing import Any

from coduck import (
    actions,
    common,
    gh,
    git,
    issues,
    links,
    state,
    synccommands,
    syncconfig,
    syncdb,
    syncgithub,
    syncplan,
    syncrun,
    syncstores,
    syncvalues,
    tasks,
)
from coduck import watch as watching
from coduck.syncconfig import Config

# What setup ends with where it is stopped before its yes, behind the name of the command that every refusal
# starts with, and what it says after a no.
STOPPED = "gh sync setup was stopped before your yes, so nothing was written"
NOTHING = "Nothing was set up, and nothing was written."
PROMPT = "> "
# Rule 927: no line of the plain form is wider than this, and the text of a line of the summary no wider than `TEXT`.
WIDTH = 78
TEXT = 55
# Rule 933: a terminal of fewer columns than this gets the plain form, and the drawn form draws nothing wider than
# `WIDE` columns.
NARROW = 40
WIDE = 80
# Rule 935: the seconds between two frames of the line of progress.
TICK = 0.1
# Rule 936: the seconds a list waits for the rest of a key that starts with an escape.
ESCAPE = 0.05
# The headings of the two parts of the summary.
SUMMARY = "What would be set up"
FIRST_RUN = "The first sync run"
# Rule 934: the banner of the drawn form: the duck, and the line beside its foot.
DUCK = ("   _", " >(.)__", "  (___/")
LEAVES = "Ctrl-C leaves at any moment, and nothing is written before your yes."
# Rule 937: the codes of the colours and the weights, and the sequence of a terminal that holds such codes.
RED, GREEN, YELLOW, CYAN, BOLD, DIM = "31", "32", "33", "36", "1", "2"
STYLE = re.compile(r"\x1b\[[0-9;]*m")
# Rule 937: a number of the first sync run, as 12 and 2,140, which is no part of a name or an address.
COUNT = re.compile(r"(?<![^\s(])\d+(?:,\d{3})*(?=[\s.,;:)]|$)")
# Rule 936: the keys of a list that are no character, and the two forms a terminal sends an arrow key in.
UP, DOWN, ENTER, ERASE, KILL, END = "up", "down", "enter", "erase", "kill", "end"
ARROWS = {b"[A": UP, b"OA": UP, b"[B": DOWN, b"OB": DOWN}
NO_BREAK = "\xa0"
# Rule 929: above this many selected issues of a repository, setup asks which issues before it reads them.
LARGE = 1000
# How many labels, milestones and files that are no issue files setup shows before it counts the rest.
SHOWN = 10
# How many characters of a title setup shows.
CUT = 40
# A repository as a user types one, in the letters GitHub gives a name.
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
AN_ISSUE = re.compile(syncconfig.ISSUE_FORM)
PASTE = "Paste an issue, a repository or a GitHub Project."
# Rule 928: what a text gets that is none of the things that can be pasted, with the forms that can.
NO_ADDRESS = "That is no address on GitHub that setup knows. Paste an issue as OWNER/NAME#N, a repository as OWNER/NAME, a GitHub Project as orgs/NAME/projects/N, or the address of the page of one."
# The first question, with what can be pasted and what each becomes in CoDuck.
FIRST = "What do you want to sync? Paste its address on GitHub:"
FIRST_ROWS = (
    "    an issue (an epic)  becomes a project in CoDuck, its sub-issues the board",
    "    a repository        its issues go to a product in CoDuck; add label:NAME",
    "                        after it for only the issues that carry that label",
    "    a GitHub Project    its issues become the board of a project in CoDuck",
    "  Or press Enter to start from what is on this machine.",
)
NEW_FILE = "{number} stands for the number of the issue on GitHub and {slug} for the words of its title."
NO_PRODUCT = "CoDuck holds no product yet. A product is one piece of software, whose issues and projects CoDuck keeps together. Setup makes it after your yes."
SOFTWARE = "What is that software called?"
FILES = "a folder of Markdown files"
FILES_OUTSIDE = f"{FILES}, outside CoDuck"
# Rule 931: the step of progress of the plan of an issue, whose sub-issues were read at its address.
READING_THE_REST = "Reading what the first sync run needs from GitHub"
UNDER_THE_SUMMARY = "Nothing is written yet. A number changes that line (several: 3\xa05); file shows the sync config, the small file that holds all of this."
PUBLIC = "Public: what you change in such an issue, a comment too, anyone can read."
# Rule 931: what the second part of the summary says where issues are on both sides already and the sync config
# syncs their comments, which no read before the yes asks for.
ALSO_COMMENTS = "It would also bring the comments of the issues that are on both sides."
# Rule 929: what the summary says of the first sync run while the checks refuse the sync config of the answers:
# where the refusal names a line of the summary, and where it names none, since no line then holds what was refused.
UNTIL_TAKEN = "The first sync run cannot be planned until the lines above are taken."
UNTIL_MENDED = "The first sync run cannot be planned until what is not taken above the summary is mended."
# The keys of each table of a sync config in the order setup writes them, which is that of the schema, the plain
# values of a table before its tables.
LOCAL_KEYS = ("product", "project", "glob", "create_in", "archive", "create_with")
GITHUB_KEYS = ("repo", "project", "parent", "create_parent_under", "create_parent_in", "create_in", "username", "poll_interval", "create_with")
SYNC_KEYS = ("fields", "excluded_fields", "relations", "since", "text_merge", "select")
FILTER_KEYS = ("state", "milestone", "labels", "assignees", "projects", "author")
# The sync attributes a filter names with all or any of their values.
CHOICES = ("labels", "assignees", "projects")
# Rule 929: the rules of line 3, each one narrowing of which issues are synced, in the order of their list.
RULES = (
    ("open", "only the open ones on GitHub"),
    ("labels", "only those with a label"),
    ("milestone", "only those in a milestone"),
    ("assignees", "only those assigned to someone"),
    ("state", "only those in a state"),
    ("author", "only those opened by someone on GitHub"),
    ("projects", "only those in a GitHub Project"),
    ("since", "only those changed since a date"),
)
IN_A_PROJECT = "only those in a project or a GitHub Project"
# Rules 900 and 913: the relations between issues that line 5 asks about, each with what it is.
RELATIONS = (("children", "the children of an issue, as its sub-issues on GitHub"), ("blocked-by", "the issues that block an issue"))
RELATED = {"children": "the children of an issue", "blocked-by": "what blocks an issue"}
ONE_OF = {"state": "state", "labels": "label", "assignees": "assignee", "milestone": "milestone"}
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
# A state word of the files that no row names is no state the sync config knows, so its files are no issue files.
NO_ISSUE_FILES = "none: files in this state are no issue files, and the sync leaves them out"
# What an issue is in a repository without issue statuses, by the word of syncvalues.PLAIN that is written there.
PLAINLY = {syncvalues.OPEN: "open", syncvalues.COMPLETED: "closed as completed", syncvalues.NOT_PLANNED: "closed as not planned"}
# Rule 929: the first question of line 3, on which side issues are picked for the sync, with the value of `select`
# that each of its rows is written as, and what line 4 says of the issues that are on both sides whatever is picked.
PICKED = "Where are issues picked for the sync?"
PICKS = ("both", "github", "local")
STAY_EQUAL = "those on both sides stay equal both ways"
# Rule 929: what line 4 says of a new issue on GitHub that does not get a label by which issues are picked there.
STAYS_SYNCED = "; a new issue stays synced without {}"
# Rule 929: what line 4 asks for each side on which the sync config creates issues, which is written as `create_with`.
EACH_GETS = "What does each new {what} get? A label, or several with commas; none for nothing."
# Rule 929: where a project of CoDuck goes on GitHub: the two rows of its list, and the questions of a new issue.
GOES_TO = "Where on GitHub does it go?"
THERE = "to an issue that is there (its epic) or a GitHub Project: paste it"
NEW_ISSUE = "to a new issue, which the sync creates from the project"
EPIC = "Paste the address of an issue (its epic) or of a GitHub Project."
UNDER = "Under which issue is the new one created? Paste its address"
CREATED_IN = "In which repository is it created? Paste its address."
AN_ISSUE_ABOVE = "Paste the address of an issue, as OWNER/NAME#N."
# Rule 808: what setup says where it goes on as the replacement of a sync config, with what that one does.
REPLACES = "Setup goes on as the replacement of {other}, which {does}: after your yes {other} is retired, and the new sync config goes on from where it read GitHub."
# Rule 929: the line of the summary that holds what a check of a registration is about (`syncrun.about`).
LINE_OF = {"github": 1, "local": 2, "filter": 3, "new": 4, "values": 5, "name": 6, "login": 7}
# Rule 932: the arguments that say where it lands, each with its option and with what it names.
ARGUMENTS = (("product", "-p", "a product"), ("title", "-t", "a new product"), ("project", "-i", "a project in CoDuck"), ("folder", "-f", FILES))


class Again(Exception):
    """Rule 930: an answer that setup does not take: the words it says before it gives the prompt again. `reread`
    says that a read of GitHub was in the way, which the return key makes again."""

    def __init__(self, words: str, reread: bool = False) -> None:
        super().__init__(words)
        self.reread = reread


class Left(Exception):
    """Rule 930: the user left the question that a read of GitHub was for, after GitHub refused that read."""


class Unread(Exception):
    """Rule 918: a question of setup that nobody can read, since the reader of standard output went."""


def number(found: int) -> str:
    return f"{found:,}"


def counted(found: int, one: str, many: str | None = None, none: str = "") -> str:
    """A number with what it counts, as 1 issue and 2,140 issues, and for nothing `no` and what `none` adds."""
    return f"{number(found) if found else 'no'} {one if found == 1 else many or f'{one}s'}{'' if found else none}"


def joined(names: Sequence[str], word: str = "and") -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"


def labelled(labels: Sequence[str]) -> str:
    """Labels as a part of a sentence, as the label Python and the labels bug and ui."""
    return f"the label{'s' if len(labels) > 1 else ''} {joined(list(labels))}"


def cut(title: str, sign: str = "...") -> str:
    """Rules 927 and 934: a title as setup shows it, cut after `CUT` characters, with the sign of a cut behind
    it; an address is never cut."""
    return title if len(title) <= CUT else f"{title[:CUT].rstrip()}{sign}"


def wrapped(text: str, width: int, first: str = "", rest: str = "") -> list[str]:
    """The lines of a text no wider than the width, broken between words alone; a no-break blank holds two words
    on one line and is printed as a blank."""
    lines = textwrap.wrap(text, width, initial_indent=first, subsequent_indent=rest, break_long_words=False, break_on_hyphens=False)
    return [line.replace("\xa0", " ") for line in lines] or [first.rstrip()]


def sided(side: str | list[str]) -> list[str]:
    return [side] if isinstance(side, str) else side


def as_side(values: Sequence[str]) -> str | list[str]:
    """One side of a row as setup writes it: one value as it is, several as a list."""
    return values[0] if len(values) == 1 else list(values)


def values_typed(answer: str) -> str | list[str]:
    """The values a user typed: one value as it is, several with commas between them as a list, and a list or a
    string in the form of TOML as what it holds, for a value that holds a comma and for a list of nothing."""
    if not answer:
        raise Again("Type a value.")
    if answer.startswith(("[", '"')):
        try:
            found = tomllib.loads(f"values = {answer}")["values"]
        except tomllib.TOMLDecodeError:
            raise Again('That is no list and no string as TOML writes one, as ["a, b", "c"].') from None
        if not isinstance(found, str) and not (isinstance(found, list) and all(isinstance(one, str) for one in found)):
            raise Again('That is no list and no string as TOML writes one, as ["a, b", "c"].')
        return found
    parts = [part.strip() for part in answer.split(",")]
    return parts if len(parts) > 1 else parts[0]


def listed_values(answer: str) -> list[str]:
    found = values_typed(answer)
    return [found] if isinstance(found, str) else found


def in_words(refused: common.Refused) -> str:
    """Rule 930: a refusal in the words of a question: one of a sync config without the key of its file, which a
    user of setup never saw."""
    words = str(refused)
    key = refused.key if isinstance(refused, syncconfig.Invalid) else ""
    if key and words.startswith(key):
        rest = words[len(key) :]
        return rest[2:] if rest.startswith(": ") else f"That{rest}"
    return words


def quoted(value: object) -> str:
    """A value as TOML writes it: a string in double quotes, a whole number, a list and an inline table."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
    if isinstance(value, list):
        return f"[{', '.join(map(quoted, value))}]"
    if isinstance(value, dict):
        return f"{{ {', '.join(f'{key} = {quoted(held)}' for key, held in value.items())} }}"
    return str(value)


def table(name: str, held: Mapping[str, object], keys: Sequence[str]) -> list[str]:
    return [f"[{name}]", *(f"{key} = {quoted(held[key])}" for key in keys if key in held)]


def toml_of(data: Mapping[str, Any]) -> str:
    """Rule 807: the text of a sync config, a function of its data alone: the format, the root with its local side
    and then its side of GitHub, each with its filter, then what is synced, the rows of the attribute value mappings
    and the filter of both sides, every key in the order the schema names it."""
    root = "product" if "product" in data else "project"
    store = "coduck" if "coduck" in data[root] else "files"
    blocks = [[f"format = {data['format']}"]]
    for side, keys in ((store, LOCAL_KEYS), ("github", GITHUB_KEYS)):
        blocks.append(table(f"{root}.{side}", data[root][side], keys))
        if "filters" in data[root][side]:
            blocks.append(table(f"{root}.{side}.filters", data[root][side]["filters"], FILTER_KEYS))
    sync = data.get("sync", {})
    if any(key in sync for key in SYNC_KEYS):
        blocks.append(table("sync", sync, SYNC_KEYS))
    for attribute in syncconfig.MAPPED:
        blocks += [table(f"[sync.value_mappings.{attribute}]", row, ("local", "github")) for row in sync.get("value_mappings", {}).get(attribute, ())]
    if "filters" in sync:
        blocks.append(table("sync.filters", sync["filters"], FILTER_KEYS))
    return "\n\n".join("\n".join(block) for block in blocks) + "\n"


def files_of(glob: str, archive: str | None) -> Config:
    """A sync config that holds no more than the pattern and the archive of its files, for the store of files to
    read them before the sync config is built."""
    none = syncconfig.Filter()
    return Config({}, "product", "files", None, None, None, glob, None, archive, None, None, "", None, syncconfig.POLL_INTERVAL, frozenset(), {}, none, none, none, None, syncconfig.TEXT_MERGES[0])


def folder_in(pattern: str) -> str:
    """The folder of a pattern as the user typed it, with its slash: the path before the first segment that holds a
    wildcard, and nothing for a pattern of the folder setup runs in."""
    found = syncconfig.WILDCARD.search(pattern)
    start = pattern[: found.start()] if found else pattern
    return start[: start.rfind("/") + 1]


def rule_words(held: Mapping[str, Any], on_github: bool) -> list[str]:
    """Rule 929: what the rules of one filter ask of an issue, in the words of line 3."""
    words = []
    for key in FILTER_KEYS:
        if key not in held:
            continue
        value = held[key]
        every = isinstance(value, dict) and "all" in value
        names = list(value["all" if every else "any"]) if isinstance(value, dict) else list(value)
        if not names:
            continue
        listed = joined(names, "and" if every else "or")
        words.append(
            {
                "labels": f"with the label{'s' if every and len(names) > 1 else ''} {listed}",
                "milestone": f"in the milestone {listed}",
                "assignees": f"assigned to {listed}",
                "state": f"in the {'status' if on_github else 'state'} {listed}",
                "author": f"opened by {listed}",
                "projects": f"in the {'GitHub Project' if on_github else 'project'} {listed}",
            }[key]
        )
    return words


# ==== the address on GitHub that an answer names


@dataclass
class Thing:
    """Rule 928: what an address names on GitHub, and what setup read of it: its kind, an issue, a repository or a
    GitHub Project, or a pull request or an owner, which setup takes neither; its address, as OWNER/NAME#N, OWNER/NAME
    or orgs/NAME/projects/N; the labels that the address carried, whether an issue must carry every one of them,
    and the other words of a search, which are left out; and once it was read its title, its text, whether it is
    closed, how many issues it holds, the sub-issues of an issue and the issues of a GitHub Project, how many of a
    repository carry the labels, its issues by repository, and the sub-issues of an issue as they were read.
    Rule 929: the kind `new` is an issue that no address names, since the sync creates it from a project of CoDuck:
    its address is the repository in which it is created, its title that of the project, `under` the issue under
    which it is created, nothing for none, `under_closed` whether that issue was closed when it was read, and
    `stated` whether the user named that repository, which is then written beside the issue."""

    kind: str
    address: str
    labels: tuple[str, ...] = ()
    every: bool = False
    left_out: tuple[str, ...] = ()
    title: str = ""
    text: str = ""
    closed: bool = False
    total: int = 0
    carrying: int | None = None
    board: dict[str, int] = field(default_factory=dict)
    children: tuple[syncplan.Remote, ...] = ()
    under: str = ""
    stated: bool = False
    under_closed: bool = False

    @property
    def repo(self) -> str:
        return self.address.rpartition("#")[0] if self.kind in ("issue", "pull") else self.address

    @property
    def called(self) -> str:
        """What a sentence calls the thing: its address, and for an issue that the sync creates the new issue."""
        return "the new issue" if self.kind == "new" else self.address

    @property
    def short(self) -> str:
        """The issue of a project sync in a few words: its number, and the new issue for one that the sync creates."""
        return self.called if self.kind == "new" else f"#{self.address.rpartition('#')[2]}"

    @property
    def above(self) -> str:
        """Rule 929: the issue under which a new issue is created, as a part of a sentence: by its number where the
        new issue is created in its repository, by its address where it is not, and nothing for none."""
        if not self.under:
            return ""
        return f" under {f'#{self.under.rpartition('#')[2]}' if syncplan.repository(self.under).casefold() == self.address.casefold() else self.under}"

    @property
    def names(self) -> dict[str, str]:
        """What the side of GitHub of the sync config names for the thing: the parent issue, the repository or the
        GitHub Project, and for a new issue the issue to create it under, the repository to create it in, or both."""
        if self.kind == "new":
            return ({"create_parent_under": self.under} if self.under else {}) | ({"create_parent_in": self.address} if self.stated or not self.under else {})
        return {{"issue": "parent", "repository": "repo", "project": "project"}[self.kind]: self.address}

    @property
    def carried(self) -> dict[str, list[str]]:
        """The labels of the address as the rule of the filter on GitHub that they are written as."""
        return {"all" if self.every else "any": list(self.labels)}

    @property
    def typed(self) -> list[str]:
        """The words of a command line that name the address and its labels as `named` reads them back: a word
        for each label that an issue must carry, and one word with commas for those of which it carries any."""
        labels = [f'"{label}"' if "," in label else label for label in self.labels]
        return [self.address, *([f"label:{label}" for label in labels] if self.every or len(labels) < 2 else [f"label:{','.join(labels)}"])]


def labels_of(words: Sequence[str]) -> tuple[tuple[str, ...], bool, tuple[str, ...]]:
    """Rule 928: the labels that the words of a search name, whether an issue must carry every one of them, and the
    words that name no label, without is:issue, which every search of issues holds. Words that each name one label
    ask for all of them, as GitHub reads them, and one word that names several with commas for any one."""
    groups, others = [], []
    for word in words:
        if word.casefold().startswith("label:") and word[6:]:
            groups.append([name.strip('"') for name in re.findall(r'"[^"]*"|[^,]+', word[6:]) if name.strip('"')])
        elif word.casefold() not in ("is:issue", "type:issue"):
            others.append(word)
    if len(groups) == 1 and len(groups[0]) > 1:
        return tuple(groups[0]), False, tuple(others)
    taken = [group[0] for group in groups if len(group) == 1]
    others += [f"label:{','.join(group)}" for group in groups if len(group) != 1]
    return tuple(dict.fromkeys(taken)), len(taken) > 1, tuple(others)


def named(answer: str) -> Thing:
    """Rule 928: what an answer names on GitHub: an issue as OWNER/NAME#N or by its page, with whatever a browser
    adds; a repository as OWNER/NAME, by its page, by the page of a label, by a search of its issues, of which the
    labels are taken, or with label:NAME after it; a GitHub Project as orgs/NAME/projects/N or by its page; and a
    pull request, or an owner, by its page or as NAME/, which the caller says is none of these. Any other text,
    a word alone among it, names no account and is not taken, in a line that says what it is, and for what is
    none of the things that can be pasted names the forms that can: the first word is judged first, so several
    words whose first is no address get that line, and not the one for the words after an address."""
    try:
        words = shlex.split(answer)
    except ValueError:
        words = answer.split()
    if not words:
        raise Again(PASTE)
    first, rest = words[0], words[1:]
    labels, every, _ = labels_of(rest)
    web = links.default_forge().issue.partition("{owner}")[0]
    host = web.partition("://")[2]
    page = first.partition("://")[2] if "://" in first else first
    if not page.startswith(host):
        if AN_ISSUE.fullmatch(first):
            found = Thing("issue", first)
        elif syncgithub.PROJECT.fullmatch(first):
            found = Thing("project", first)
        elif REPOSITORY.fullmatch(first):
            found = Thing("repository", first)
        elif first.endswith("/") and OWNER.fullmatch(first[:-1]):
            found = Thing("owner", first[:-1])
        else:
            raise Again(NO_ADDRESS)
    else:
        split = urllib.parse.urlsplit(f"https://{page}")
        parts = [urllib.parse.unquote(part) for part in split.path.split("/") if part]
        if not parts:
            raise Again(f"That is GitHub itself. {PASTE}")
        if parts[0] in ("orgs", "users") and len(parts) >= 4 and parts[2] == "projects" and syncgithub.PROJECT.fullmatch("/".join(parts[:4])):
            found = Thing("project", "/".join(parts[:4]))
        elif parts[0] in ("orgs", "users") and len(parts) >= 2:
            found = Thing("owner", parts[1])
        elif len(parts) == 1:
            found = Thing("owner", parts[0])
        else:
            repo, more = "/".join(parts[:2]), parts[2:]
            if not REPOSITORY.fullmatch(repo):
                raise Again(NO_ADDRESS)
            if len(more) >= 2 and more[0] in ("issues", "pull") and more[1].isascii() and more[1].isdigit() and int(more[1]) > 0:
                found = Thing("issue" if more[0] == "issues" else "pull", f"{repo}#{int(more[1])}")
            elif more in ([], ["issues"], ["labels"]):
                searched = urllib.parse.parse_qs(split.query).get("q", [""])[0]
                try:
                    asked = shlex.split(searched)
                except ValueError:
                    asked = searched.split()
                found = Thing("repository", repo, *labels_of(asked))
            elif len(more) == 2 and more[0] == "labels":
                found = Thing("repository", repo, (more[1],))
            else:
                raise Again(f"That is a page of the repository {repo} that names no issues. Paste {repo} itself, or one of its issues.")
    unknown = [word for word in rest if not (word.casefold().startswith("label:") and word[6:])]
    if unknown:
        raise Again(f"After an address only label:NAME is taken, and {unknown[0]} is none.")
    if labels and found.kind != "repository":
        raise Again("label:NAME narrows the issues of a repository, and that is none.")
    if labels and found.labels:
        found.labels = tuple(dict.fromkeys([*found.labels, *labels]))
        found.every = len(found.labels) > 1
    elif labels:
        found.labels, found.every = labels, every
    return found


# ==== the one part that prints the lines of setup and reads the answers, in its two forms


def numbered(rows: Sequence[tuple[str, str]], width: int = WIDE) -> list[list[str]]:
    """Rules 927 and 934: the rows of a list as both forms print them, each as its lines: numbered from 1, with
    what stands beside it in one column, after the widest row that has something beside it. A row that would pass
    the width, `WIDE` columns or those of a narrower terminal, is broken at a blank: what stands beside it goes
    on under where that starts, and a row with nothing beside it under its words. Where a row would pass the
    width in that column, or take more lines than without it, as on a narrow terminal and beside a long name, the
    row has no column: what stands beside it follows its words after four blanks, and the row goes on under its
    words."""
    across = max((len(label) for label, beside in rows if beside), default=0)
    digits = len(str(len(rows)))
    found = []
    for at, (label, beside) in enumerate(rows, start=1):
        first = f"    {at:>{digits}}  "
        lines = wrapped(f"{label}    {beside}" if beside else label, width, first, " " * len(first))
        if beside:
            column = f"{first}{label.ljust(across)}    "
            beside_it = wrapped(beside, width, column, " " * len(column))
            if len(beside_it) <= len(lines) and all(len(line) <= width for line in beside_it):
                lines = beside_it
        found.append(lines)
    return found


def hinted(marked: int | None, also: str = "") -> str:
    """What the question of a list says of its answer where no key moves a mark: a number, what else it takes, as
    an address, and the row that the return key takes."""
    if marked is None:
        return f"(a number{f', or {also}' if also else ''})"
    return f"(a number, {f'{also}, ' if also else ''}or Enter for {marked + 1})"


def cells(text: str) -> int:
    """How many columns of a terminal a text takes: two for a wide character, and none for one that joins the
    character before it."""
    return sum(0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)


def pressed(number: int, decoder: codecs.IncrementalDecoder) -> str:
    """Rule 936: one key of a list, read from the terminal as it is typed: a character, `UP` or `DOWN` for an
    arrow key, and nothing for any other key that starts with an escape and for a character that is not whole
    yet. One byte is read at a time, so that what is typed after the list stays with the terminal. An input that
    ended is EOFError."""
    byte = os.read(number, 1)
    if not byte:
        raise EOFError
    if byte != b"\x1b":
        return decoder.decode(byte)
    sent = b""
    while select.select([number], [], [], ESCAPE)[0]:
        byte = os.read(number, 1)
        if not byte:
            raise EOFError
        sent += byte
        # A terminal ends such a key with a byte from @ to ~, and one of two bytes with any byte but [ and O.
        if (len(sent) == 1 and byte not in b"[O") or (len(sent) > 1 and 0x40 <= byte[0] <= 0x7E):
            break
    return ARROWS.get(sent, "")


@dataclass(frozen=True)
class Signs:
    """Rule 934: one set of the characters of the drawn form: where the user types and the mark of a list, the
    markers of what was read or done and of what was not taken, the frames of the line of progress, the cut of a
    title, the three corners of the rules of the summary, the character a rule is made of and the gutter, and
    the arrow keys as the question of a list names them."""

    prompt: str
    done: str
    refused: str
    frames: str
    cut: str
    corners: str
    rule: str
    gutter: str
    keys: str


UTF8 = Signs("›", "✓", "✗", "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", "…", "┌├└", "─", "│", "↑ ↓")
ASCII = Signs(">", "+", "x", "|/-\\", "...", "+++", "=", "|", "up, down")


class Plain:
    """Rule 927: the plain form of setup, the one part that prints and that reads an answer. A question starts in
    column 1, all else is indented, the answer is a line at the prompt, and the markers are words. It prints to
    standard output as it is at each line, and echoes an answer that came from an input that is no terminal, so
    that what it printed reads as a terminal shows it."""

    def opened(self) -> None:
        """What a form prints before the first question, which is nothing in the plain form."""

    def cut(self, title: str) -> str:
        return cut(title)

    def left(self) -> None:
        """Ends the line of the prompt at which setup was stopped, and hands it over at once, so that the line
        that follows on standard error starts on a line of its own, also where both go to one pipe."""
        print(flush=True)

    def still(self) -> None:
        """Ends what a form still draws by itself, which is nothing in the plain form."""

    def lines(self, text: str, first: str = "  ", rest: str = "  ") -> None:
        print("\n".join(wrapped(text, WIDTH, first, rest)))

    def said(self, text: str) -> None:
        self.lines(text)

    def shown(self, lines: Sequence[str]) -> None:
        """Lines as they are, each of which holds its own indent, as the rows of a question and an address."""
        for line in lines:
            print(line)

    def result(self, text: str) -> None:
        self.lines(f"ok: {text}")

    def warning(self, text: str) -> None:
        self.lines(f"warning: {text}")

    def refusal(self, text: str) -> None:
        self.lines(f"not taken: {text}")

    def report(self, lines: Sequence[str]) -> None:
        """Rule 927: the report of the first sync run, as coduck gh sync run prints it."""
        self.shown(lines)

    def progress(self, text: str) -> None:
        self.lines(f"{text} ...")
        sys.stdout.flush()

    def question(self, text: str, below: Sequence[str] = ()) -> None:
        self.lines(text, "", "  ")
        self.shown(below)

    def listing(self, text: str, rows: Sequence[tuple[str, str]], marked: int | None, also: str = "") -> None:
        """A question with its rows, each numbered from 1 with what stands beside it in one column, after the widest
        row that has something beside it, and broken at a blank where it would pass `WIDE` columns (`numbered`).
        The plain form draws no mark, so the question names the marked row. `also` is what the list takes beside
        a row, as an address."""
        hint = hinted(marked, also)
        self.lines(f"{text}  {hint}" if len(text) + len(hint) + 2 <= WIDTH else f"{text} {hint}", "", "  ")
        self.shown([line for row in numbered(rows) for line in row])

    def summary(self, lines: Sequence[tuple[int, str, str, bool]], run: Sequence[str], below: str) -> None:
        """Rule 929: the summary: its numbered lines, each with a star after its number where it was changed, then
        what the first sync run would do, of which a line that is indented is printed as it is, and the line below,
        where there is one."""
        print(f"  {SUMMARY}:")
        for at, label, text, changed in lines:
            head = f"  {at}{'*' if changed else ' '} {label:<12}  "
            print("\n".join(wrapped(text, len(head) + TEXT, head, " " * len(head))))
        for line in run:
            if line.startswith(" "):
                print(f"  {line}")
            else:
                self.lines(line)
        if below:
            self.lines(below)

    def answer(self) -> str:
        """The line a user types at the prompt, without the blanks at its ends. The end of the input is no answer,
        and a prompt that nobody can read gets none, which is `Unread` (rule 918)."""
        sys.stdout.write(PROMPT)
        line = watching.answer(sys.stdout)
        if line is None:
            raise Unread
        if not line:
            raise EOFError
        if not sys.stdin.isatty():
            print(line.rstrip("\n"))
        return line.strip()

    def again(self) -> bool:
        """Rule 930: the prompt alone, which belongs to no question: whether the return key was the answer."""
        return not self.answer()


class Drawn(Plain):
    """Rules 933 to 937: the drawn form of setup, which prints the lines that the wizard hands it as a terminal
    can show them: a banner, a marker in column 1 and all else indented, the summary between rules, one line of
    progress that a thread turns, and a list whose mark the arrow keys move in place. It asks and writes nothing
    that the plain form does not. `half` says that the cursor stands behind a question or a prompt, not at the
    start of a line; `listed` holds the rows of the list that is asked, each as its lines, `mark` the place of
    its marked row, `start` the place that the mark had when the list was drawn, and `below` how many lines of
    the terminal were printed under it; `turns` says that the line of progress is on the terminal, and `turning`
    is the thread that draws its frames. The size of the terminal is asked at each use, unless one was given."""

    def __init__(self, signs: Signs = UTF8, colour: bool = True, size: tuple[int, int] | None = None) -> None:
        self.signs, self.colour, self.fixed = signs, colour, size
        self.half = False
        self.listed: list[list[str]] = []
        self.mark: int | None = None
        self.start: int | None = None
        self.below = 0
        self.turns = False
        self.turning: threading.Thread | None = None
        self.stop = threading.Event()

    def size(self) -> tuple[int, int]:
        """The columns and the lines of the terminal."""
        if self.fixed is not None:
            return self.fixed
        found = shutil.get_terminal_size()
        return found.columns, found.lines

    def width(self) -> int:
        """Rule 934: how wide a rule and a text are: 78 columns on a terminal of 80 or more, and two fewer than
        a narrower terminal has."""
        return max(NARROW, min(WIDE, self.size()[0])) - 2

    def tall(self, lines: Sequence[str]) -> int:
        """How many lines of the terminal the lines take: one each, and one more each time the terminal breaks
        one."""
        columns = self.size()[0]
        return sum(max(1, -(-cells(STYLE.sub("", line)) // columns)) for line in lines)

    def rows_tall(self, rows: Sequence[Sequence[str]]) -> int:
        """How many lines of the terminal the rows of a list take, each with every line of it."""
        return self.tall([line for row in rows for line in row])

    def styled(self, text: str, *codes: str) -> str:
        """Rule 937: a text in a colour or a weight, where the form has colour."""
        return f"\x1b[{';'.join(codes)}m{text}\x1b[0m" if self.colour and text else text

    def put(self, text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()

    def printed(self, lines: Sequence[str]) -> None:
        """Prints whole lines, after the line of progress went and the line that the cursor stood in ended, and
        counts the lines of the terminal that they take under a list."""
        self.still()
        ended, self.half = "\n" if self.half else "", False
        self.below += self.tall(lines)
        self.put(ended + "".join(f"{line}\n" for line in lines))

    def marked(self, sign: str, colour: str, text: str) -> None:
        """Rule 934: a text behind its marker in column 1, the lines after its first indented."""
        first, *rest = wrapped(text, self.width() - 2)
        self.printed([f"{self.styled(sign, colour)} {first}", *(f"  {line}" for line in rest)])

    def opened(self) -> None:
        """Rule 934: the banner: the duck, beside it CoDuck with the version that runs and what this is, and the
        line that says how to leave."""
        version = common.package_version()
        texts = ["", f"CoDuck {version}   sync setup" if version else "CoDuck   sync setup", *wrapped(LEAVES, self.width() - 10)]
        lines = [f"{self.styled(duck, YELLOW)}{' ' * (10 - len(duck))}{self.styled(text, DIM) if at > 1 else text}".rstrip() for at, (duck, text) in enumerate(zip_longest(DUCK, texts, fillvalue=""))]
        self.printed([*lines, ""])

    def cut(self, title: str) -> str:
        return cut(title, self.signs.cut)

    def left(self) -> None:
        """Rule 936: where setup was stopped, the line of progress goes and the line that the cursor stood in
        ends, so that what follows starts at the start of a line."""
        self.printed([])

    def still(self) -> None:
        """Rule 935: ends the line of progress: the thread that draws it ends first, and then the line is erased
        from its start, so that the next line stands in its place."""
        if not self.turns:
            return
        self.stop.set()
        if self.turning is not None:
            self.turning.join()
            self.turning = None
        self.put("\r\x1b[K")
        self.turns = False

    def said(self, text: str) -> None:
        self.printed(wrapped(text, self.width(), "  ", "  "))

    def shown(self, lines: Sequence[str]) -> None:
        self.printed(lines)

    def report(self, lines: Sequence[str]) -> None:
        """Rule 927: the report of the first sync run, as coduck gh sync run prints it, but that a line which is
        wider than the terminal is broken at a blank, with what follows set in four columns further than the
        line, so that the terminal cuts no word. The blanks between the columns of a line stay, and a word that
        is wider than the terminal by itself, as a path, stays whole."""
        columns = self.size()[0]
        broken: list[str] = []
        for line in lines:
            indent = line[: len(line) - len(line.lstrip(" "))]
            if cells(line) <= columns:
                broken.append(line)
            else:
                broken += textwrap.wrap(line.strip(" "), columns, initial_indent=indent, subsequent_indent=f"{indent}    ", break_long_words=False, break_on_hyphens=False)
        self.printed(broken)

    def result(self, text: str) -> None:
        self.marked(self.signs.done, GREEN, text)

    def warning(self, text: str) -> None:
        self.marked("!", YELLOW, text)

    def refusal(self, text: str) -> None:
        self.marked(self.signs.refused, RED, text)

    def progress(self, text: str) -> None:
        """Rule 935: one line of progress, a frame of the spinner before what is read, which a thread draws anew
        every `TICK` seconds until anything else is printed. A text that would not fit the line is cut, since a
        line that the terminal breaks cannot be drawn over."""
        self.printed([])
        room = self.width() - 2
        said = text if len(text) <= room else f"{text[: room - len(self.signs.cut)].rstrip()}{self.signs.cut}"
        self.stop, self.turns = threading.Event(), True
        self.put(f"{self.signs.frames[0]} {said}")
        self.turning = threading.Thread(target=self.turn, args=(said, self.stop, sys.stdout), daemon=True)
        self.turning.start()

    def turn(self, said: str, stop: threading.Event, out: Any) -> None:
        """Rule 935: draws the next frame over the line of progress every `TICK` seconds until it is told to
        stop, or until the terminal went."""
        frames = self.signs.frames
        at = 0
        while not stop.wait(TICK):
            at += 1
            try:
                out.write(f"\r{frames[at % len(frames)]} {said}")
                out.flush()
            except (OSError, ValueError):
                return

    def question(self, text: str, below: Sequence[str] = ()) -> None:
        """Rule 934: a question behind its marker, with its rows below it. A short answer is typed on the line
        of its question: the question takes one line, has no rows and ends with a question mark or with what
        the return key takes. Any other is typed below the question, where the user types."""
        first, *rest = wrapped(text, self.width() - 2)
        lines = [f"{self.styled('?', CYAN)} {self.styled(first, BOLD)}", *(f"  {self.styled(line, BOLD)}" for line in rest), *below]
        self.listed = []
        if below or rest or not text.endswith(("?", "]")):
            self.printed(lines)
            return
        self.printed([])
        self.put(f"{lines[0]} ")
        self.half = True

    def row(self, at: int) -> list[str]:
        """Rule 934: the lines of a row of the list that is asked: where it is the marked row, with the mark in
        the place of a blank of its first line, and every line of it in the colour of the mark."""
        lines = self.listed[at]
        if at != self.mark:
            return lines
        return [self.styled(f"  {self.signs.prompt} {lines[0][4:]}", CYAN), *(self.styled(line, CYAN) for line in lines[1:])]

    def listing(self, text: str, rows: Sequence[tuple[str, str]], marked: int | None, also: str = "") -> None:
        """Rules 934 and 936: a question with its rows, the marked row with the mark, and a row that would pass
        `WIDE` columns, or those of a narrower terminal, broken at a blank (`numbered`). The question names the
        keys of a list, and what the list takes beside a row, as an address, unless the terminal has too few
        lines to show the list whole above the line where the user types: the mark cannot move then, and the
        question says what the plain form says."""
        self.listed, self.mark, self.start = numbered(rows, self.width() + 2), marked, marked
        hint = f"({self.signs.keys} and Enter, {f'a number, or {also}' if also else 'or a number'})" if self.rows_tall(self.listed) < self.size()[1] else hinted(marked, also)
        width = self.width() - 2
        asked = wrapped(f"{text}{'  ' if len(text) + len(hint) + 2 <= width else ' '}{hint.replace(' ', NO_BREAK)}", width)
        words = asked[-1][: len(asked[-1]) - len(hint)]
        asked = [*(self.styled(line, BOLD) for line in asked[:-1]), f"{self.styled(words.rstrip(), BOLD)}{words[len(words.rstrip()) :]}{self.styled(hint, DIM)}"]
        self.printed([f"{self.styled('?', CYAN)} {asked[0]}", *(f"  {line}" for line in asked[1:]), *(line for at in range(len(self.listed)) for line in self.row(at))])
        self.below = 0

    def ruled(self, at: int, heading: str) -> str:
        """Rule 934: a rule of the summary that holds a heading, as wide as a text may be."""
        signs = self.signs
        return f"{self.styled(signs.corners[at] + signs.rule, DIM)} {self.styled(heading, BOLD)} {self.styled(signs.rule * (self.width() - len(heading) - 4), DIM)}"

    def summary(self, lines: Sequence[tuple[int, str, str, bool]], run: Sequence[str], below: str) -> None:
        """Rules 929 and 934: the summary after an empty line, between rules and behind a gutter, with no border
        on the right: its numbered lines, each with a star after its number where it was changed, then under a
        rule of its own what the first sync run would do, whose first line leaves out the words that the rule
        holds and of which a line that is indented is printed as it is, and below the last rule the line that
        says what a number and the word file do, where there is one."""
        signs, width = self.signs, self.width()
        gutter = self.styled(signs.gutter, DIM)
        drawn = ["", self.ruled(0, SUMMARY)]
        for at, label, text, changed in lines:
            first, *rest = wrapped(text, min(TEXT, width - 19))
            drawn.append(f"{gutter} {at}{'*' if changed else ' '} {self.styled(label, BOLD)}{' ' * max(2, 14 - len(label))}{first}")
            drawn += [f"{gutter} {' ' * 17}{line}" for line in rest]
        if run:
            drawn.append(self.ruled(1, FIRST_RUN))
        for line in [run[0].removeprefix(f"{FIRST_RUN} "), *run[1:]] if run else []:
            drawn += [f"{gutter} {line}"] if line.startswith(" ") else [f"{gutter} {COUNT.sub(lambda found: self.styled(found[0], BOLD), part)}" for part in wrapped(line, width - 2)]
        drawn.append(self.styled(f"{signs.corners[2]}{signs.rule * (width - 1)}", DIM))
        self.printed([*drawn, *(f"  {self.styled(line, DIM)}" for line in (wrapped(below, width - 2) if below else ()))])

    def answer(self) -> str:
        """Rules 934 and 936: the answer to the question that was printed last. That of a list is read key by
        key while the terminal shows the list whole above the cursor. Any other is a line that the terminal
        itself reads and shows, with its own editing, behind the question where the cursor waits there and
        else where the user types; of a list the return key alone then takes the marked row, whose number is
        written where the user types, as `keyed` shows it, so that no prompt stays alone under the list, and
        which is handed over as `keyed` hands it over."""
        self.still()
        if self.listed and self.below + self.rows_tall(self.listed) < self.size()[1]:
            return self.keyed()
        prompt = f"{self.styled(self.signs.prompt, CYAN)} "
        if not self.half:
            self.put(prompt)
            self.half = True
        line = watching.answer(sys.stdout)
        if line is None:
            raise Unread
        if not line:
            raise EOFError
        self.half = not line.endswith("\n")
        typed = line.strip()
        if typed or not self.listed or self.mark is None:
            return typed
        taken = str(self.mark + 1)
        # The terminal put the cursor below the line of the prompt only where it showed the return key.
        self.put(f"{'' if self.half else '\x1b[A'}\r{prompt}{taken}\x1b[K\n")
        self.half = False
        return "" if self.mark == self.start else taken

    def again(self) -> bool:
        """Rule 930: the prompt alone is a line, also below a list, whose keys and whose marked row it has not."""
        self.listed = []
        return not self.answer()

    def keyed(self) -> str:
        """Rule 936: the answer of a list, read key by key: an arrow key moves the mark, a character is typed
        where the user types, the keys of the terminal that erase a character and the line do so, and the return
        key takes what was typed, a number, a name or an address, whole, or else the marked row,
        by its number, which is then shown where the user types, so that no prompt stays alone under a list
        whose row was taken. The wizard gets the return key on the row that was marked when the list was drawn
        as the plain form hands it over, as no answer, so that it tells the row that the user left as it was from
        one that the user named; a row that the mark was moved to is handed over by its number. The key that
        ends the input ends it where nothing is typed. The settings of the
        terminal are changed here alone, to hand over each key at once and to show none, and are put back in one
        place, whatever ends the list; the prompt is printed after the change, so that no key typed at it is
        shown twice. What was typed is drawn anew at each key, which a line that the terminal breaks cannot be:
        so of a text that is wider than the line, as an address that was pasted, the end is shown, where the
        user types, with the cut of the set before it, and the text is taken whole."""
        sys.stdout.flush()
        if watching.closed(sys.stdout):
            raise Unread
        prompt = f"{self.styled(self.signs.prompt, CYAN)} "
        room = self.size()[0] - 3
        typed = ""
        number = sys.stdin.fileno()
        before = termios.tcgetattr(number)
        keys = {"\b": ERASE, "\x7f": ERASE, "\n": ENTER, "\r": ENTER}
        for at, key in ((termios.VERASE, ERASE), (termios.VKILL, KILL), (termios.VEOF, END)):
            held = before[6][at]
            # A key that the terminal has turned off is held as the byte 0 or 255, which no key sends.
            if isinstance(held, bytes) and b"\x00" < held < b" ":
                keys[held.decode("latin-1")] = key
        decoder = codecs.getincrementaldecoder(sys.stdin.encoding or "utf-8")("replace")
        try:
            tty.setcbreak(number, termios.TCSADRAIN)
            self.put(prompt)
            self.half = True
            while True:
                key = pressed(number, decoder)
                key, was = keys.get(key, key), typed
                if key == ENTER:
                    break
                if key in (UP, DOWN):
                    self.marks(key)
                elif key == END and not typed:
                    raise EOFError
                elif key in (ERASE, KILL):
                    typed = typed[:-1] if key == ERASE else ""
                elif len(key) == 1 and key.isprintable():
                    typed += key
                if typed != was:
                    self.put(f"\r{prompt}{self.fitting(typed, room)}\x1b[K")
        finally:
            try:
                termios.tcsetattr(number, termios.TCSADRAIN, before)
            except termios.error:
                pass
        taken = typed.strip() or ("" if self.mark is None else str(self.mark + 1))
        self.put("\n" if typed.strip() or not taken else f"\r{prompt}{taken}\x1b[K\n")
        self.half = False
        self.below += 1
        return "" if not typed.strip() and self.mark == self.start else taken

    def fitting(self, text: str, room: int) -> str:
        """Rule 936: a text as a line of that many columns shows it: whole where it fits, and else its end, where
        the user types and erases, with the cut of the set before it. It measures no more of the text than the
        line shows, so that what a key costs does not grow with what was typed before it."""

        def end(columns: int) -> int:
            """Where the end of the text starts that takes no more than that many columns."""
            at, width = len(text), 0
            while at:
                width += cells(text[at - 1])
                if width > columns:
                    break
                at -= 1
            return at

        if not end(room):
            return text
        at = end(room - len(self.signs.cut))
        # A character that joins the one before it does not start the end, where it would join the cut.
        while at < len(text) and unicodedata.combining(text[at]):
            at += 1
        return f"{self.signs.cut}{text[at:]}"

    def marks(self, key: str) -> None:
        """Rule 936: moves the mark of the list one row up or down, from no row to the last or to the first, and
        leaves it where it is at either end. The row it left and the row it came to are drawn again where they
        stand, each line of a row that takes several, and the cursor comes back to where it was."""
        last = len(self.listed) - 1
        if key == UP:
            to = last if self.mark is None else max(0, self.mark - 1)
        else:
            to = 0 if self.mark is None else min(last, self.mark + 1)
        if to == self.mark:
            return
        was, self.mark = self.mark, to
        drawn = ""
        for at in (was, to):
            if at is None:
                continue
            up = self.below + self.rows_tall(self.listed[at:])
            for line in self.row(at):
                drawn += f"\x1b7\r\x1b[{up}A{line}\x1b8"
                up -= self.tall([line])
        self.put(drawn)


def chosen() -> Plain:
    """Rule 933: the form that setup takes: the drawn form where its standard input and its standard output are
    both a terminal, TERM is not dumb and the terminal has `NARROW` columns or more, in the characters of UTF-8
    where the locale is UTF-8 and in those of ASCII where it is not, with colour unless NO_COLOR is set and not
    empty; and the plain form everywhere else."""
    try:
        terminal = all(stream is not None and stream.isatty() for stream in (sys.stdin, sys.stdout))
    except ValueError:
        terminal = False
    if not terminal or os.environ.get("TERM") == "dumb" or shutil.get_terminal_size().columns < NARROW:
        return Plain()
    try:
        utf8 = codecs.lookup(locale.getencoding()).name == "utf-8"
    except LookupError:
        utf8 = False
    return Drawn(UTF8 if utf8 else ASCII, not os.environ.get("NO_COLOR"))


# ==== the questions, the summary and what follows the yes


class Setup:
    """Rules 805 to 809 and 927 to 932: the questions of coduck gh sync setup, the summary and what follows the
    yes. It reads both sides to show what is there and writes nothing before the yes: `local`, `remote` and `sync`
    grow into the three tables of the sync config, `new_product` and `new_project` hold the title of a product and
    of a project that are made only after the yes, and `given` holds the arguments, each of which answers its
    question once. `picked_side` says that the user said at line 3 on which side issues are picked, and `gets`
    holds what the user said at line 4 that each new issue of a side gets, by `github` and `local`."""

    def __init__(self, given: Mapping[str, Any] | None = None, caller: str | None = None, form: Plain | None = None) -> None:
        self.form = Plain() if form is None else form
        self.given = {key: value for key, value in (given or {}).items() if value}
        self.caller = caller
        # Rule 931: what GitHub answered each read before the yes, so that nothing is read twice.
        self.once = syncgithub.Remembered(self.reaching, every=True)
        self.github = syncgithub.GitHub(self.once)
        self.announce: str | None = None
        self.way = "github"
        self.thing: Thing | None = None
        # The thing that the side of GitHub of the sync config was last written for.
        self.written_for: Thing | None = None
        # Whether the user named the repository of a new issue on GitHub, which then stays with another address.
        self.repo_typed = False
        self.picked_side = False
        self.gets: dict[str, list[str]] = {}
        self.root = ""
        self.store = ""
        self.local: dict[str, Any] = {}
        self.remote: dict[str, Any] = {}
        self.sync: dict[str, Any] = {}
        self.new_product: str | None = None
        self.new_project: str | None = None
        self.catalog: issues.Catalog | None = None
        self.seen: dict[str, syncgithub.Repository] = {}
        self.statuses: dict[str, tuple[syncvalues.Status, ...] | None] = {}
        self.words: list[str] = []
        self.name = ""
        self.typed_name = False
        self.copy: Path | None = None
        self.replaces: str | None = None
        # The sync config that setup said it goes on as the replacement of when the row of a new issue was picked.
        self.said_replacing: str | None = None
        self.changed: set[int] = set()
        self.refused: tuple[int | None, str] | None = None
        self.notice: tuple[int | None, str] | None = None
        self.found: syncrun.Registration | None = None
        self.plan: dict | None = None
        self.unplanned: str | None = None
        self.planned_for: tuple | None = None
        self.read_locals: tuple[str, list[syncplan.Local]] | None = None
        # What setup made after the yes, in words, and the product and the project among it by their names.
        self.made: list[str] = []
        self.made_as: dict[str, str] = {}
        self.saved = False
        # The product that a new project is about, which may be one that is made after the yes too.
        self.local_product = ""
        self.unasked = False
        self.asked_large: str | None = None

    # What both sides hold.

    def reaching(self, method: str, path: str, body: object | None = None, headers: Mapping[str, str] | None = None) -> gh.ApiAnswer:
        """Rule 931: one request to GitHub, before which the step of progress that waits is said, once: a read
        that is answered from what setup holds says nothing."""
        if self.announce is not None:
            self.form.progress(self.announce)
            self.announce = None
        return gh.api(method, path, body, headers)

    def forgotten(self) -> None:
        """Rules 806 and 930: forgets what GitHub answered so far, the login and its scopes among it, after a yes
        that the checks did not take, so that the summary is made anew from what GitHub holds then."""
        self.once.forget()
        self.github.account = None

    def data(self) -> dict[str, Any]:
        """The data of the sync config as the answers so far give it."""
        return {"format": syncconfig.FORMAT, self.root: {self.store: self.local, "github": self.remote}} | ({"sync": self.sync} if self.sync else {})

    def config(self) -> Config:
        """The sync config of the answers so far, refused where a check that needs neither side refuses it."""
        return syncconfig.checked(self.data(), Path.home())

    def kept(self, held: dict[str, Any], key: str, value: object) -> None:
        """Puts a value into a table of the sync config, or with None takes its key out, and leaves the table as it
        was where the sync config is then refused."""
        before = dict(held)
        if value is None:
            held.pop(key, None)
        else:
            held[key] = value
        try:
            self.config()
        except syncconfig.Invalid:
            held.clear()
            held.update(before)
            raise

    def coduck(self) -> issues.Catalog:
        """The catalog of the current state repository, read once, as a registration reads it: with two screen names
        that differ, and after the recovery of its log of actions."""
        if self.catalog is None:
            common.screen_names()
            actions.started()
            self.catalog = issues.catalog(state.read(), stamps=False)
        return self.catalog

    def readable(self) -> str | None:
        """Why CoDuck cannot be read here, None where it can."""
        try:
            self.coduck()
        except (common.Refused, git.GitError, OSError) as error:
            return str(error)
        return None

    def login(self) -> str:
        return self.read("the login of gh", self.github.login)

    def read[T](self, what: str, call: Callable[[], T], kind: str = "", unfit: Callable[[T], str | None] | None = None) -> T:
        """Rules 930 and 931: what GitHub answered a read of setup. Where it refused the read or could not be
        reached, and where `unfit` says why setup cannot use what it answered, the answer is not taken, in a line
        that says what was read and what to do, and the return key reads it again. Setup then forgets the answers
        that this read used and that it could not use, and no other, so that nothing else is sent a second time:
        a request that GitHub refused left no answer behind."""
        held = set(self.once.answers)
        with self.once.noting() as used:
            try:
                found = call()
            except syncgithub.Refusal as refusal:
                if refusal.status < 300:
                    self.unlearned(used, held)
                who = self.github.account[0] if self.github.account is not None else "gh"
                if refusal.status == 404 and kind:
                    raise Again(f"{who} cannot read {what}: GitHub knows no such {kind}. Check the name, or the login of gh with gh auth status; Enter reads it again.", True) from None
                raise Again(f"{who} cannot read {what}: {refusal.said(then=',')}. Enter reads it again.", True) from None
            except syncgithub.Passing as passing:
                raise Again(f"gh cannot read {what} now: {passing.answer}. Enter reads it again.", True) from None
            why = None if unfit is None else unfit(found)
            if why is not None:
                self.unlearned(used, held)
                raise Again(f"{why} Enter reads it again.", True)
            return found

    def unlearned(self, used: set[str], held: set[str]) -> None:
        """Rule 930: forgets the answers of GitHub that one read used and that setup cannot use, so that the return
        key sends their requests again. Where setup held one of them before that read, the checks of the summary
        read it, as after a yes that they did not take: the summary was made with it, so it is checked anew, on
        what is read next."""
        self.once.forget(used)
        if used & held:
            self.planned_for = None

    def reread[T](self, call: Callable[[], T], stays: bool = False) -> T:
        """Rule 930: what a read of GitHub gives that no answer asked for, as one for the rows below a question.
        Where GitHub refused it, a line says so, and at the prompt alone the return key makes the read again.
        Any other answer leaves the question that the read was for (`Left`), unless that question must be
        answered (`stays`), where it makes the read again too."""
        while True:
            try:
                return call()
            except Again as again:
                if not again.reread:
                    raise
                self.form.refusal(str(again))
                if not self.form.again() and not stays:
                    raise Left from None

    def repository(self, repo: str) -> syncgithub.Repository:
        """Reads a repository with its issue statuses; not taken where gh cannot read it, where it has no issues
        and where the login of gh may not write issues there."""
        login = self.login()

        def unfit(found: syncgithub.Repository) -> str | None:
            if not found.has_issues:
                return f"{repo} has no issues: they are turned off in its settings on GitHub."
            if not found.push and not found.triage:
                return f"{login} may not write issues in {repo}: a sync needs the right to push there or to triage its issues."
            return None

        found = self.read(repo, lambda: self.github.repository(repo), "repository", unfit)
        self.seen[repo] = found
        if repo not in self.statuses:
            self.statuses[repo] = self.read(f"the issue statuses of {repo}", lambda: self.github.statuses(repo))
        return found

    def taken(self, thing: Thing, paste: str = PASTE) -> None:
        """Rule 931: reads what an address names, at one step of progress, and says what is there in one line: an
        issue with its repository, its issue statuses and its sub-issues; a repository with its issue statuses,
        the number of its issues and how many of them carry the labels of the address; a GitHub Project with its
        items. Rule 843: a GitHub Project is not read where the answers of GitHub name the scopes of the login and
        project is none of them. `paste` says what the question takes, for what is no issue."""
        login = self.login()
        if thing.kind == "owner":
            raise Again(f"That is {thing.address}, a user or an organization. Paste one of its repositories, as {thing.address}/NAME.")
        self.announce = f"Reading {thing.address} as {login}"
        try:
            if thing.kind in ("issue", "pull"):
                self.issue(thing, paste)
            elif thing.kind == "repository":
                self.counted_repository(thing)
            else:
                self.github_project(thing, login)
        finally:
            self.announce = None

    def issue(self, thing: Thing, paste: str = PASTE) -> None:
        address = thing.address
        read = self.read(address, lambda: self.github.issue(address, None))
        if read.title is not None or thing.kind == "pull":
            raise Again(f"That is a pull request, {address}{f' "{self.form.cut(read.title)}"' if read.title else ''}. {paste}")
        if read.kind == "moved":
            raise Again(f"{address} moved to {read.moved_to} on GitHub. Paste it where it is now.")
        if read.kind == "gone":
            raise Again(f"{address} is gone: it was deleted on GitHub. {paste}")
        if read.kind != "ok" or read.issue is None:
            if read.status == 404:
                raise Again(f"{self.login()} cannot read {address}: GitHub knows no such issue. Check its number, or the login of gh with gh auth status; Enter reads it again.", True)
            raise Again(f"{self.login()} cannot read {address}: GitHub answered {read.status}, {read.answer}. Enter reads it again.", True)
        repo = thing.repo
        self.repository(repo)
        listing = self.read(f"the sub-issues of {address}", lambda: self.github.sub_issues(address, None))
        found = syncrun.as_twin_of_project(read.issue, self.statuses.get(repo)).values
        thing.title, thing.text, thing.closed = str(found["title"]), str(found["text"]), found["state"] == issues.PROJECT_STATES[1]
        held = Counter(syncplan.repository(issue.address) for issue in listing.issues)
        thing.total, thing.board, thing.children = held.total(), dict(sorted(held.items(), key=lambda one: (-one[1], one[0]))), listing.issues
        self.form.result(f'{address} "{self.form.cut(thing.title)}", {"closed" if thing.closed else "open"}, {counted(thing.total, "sub-issue", none=" yet")}')

    def counted_repository(self, thing: Thing) -> None:
        """Rule 853: a repository is shown with the number of its issues, which one search gives, and with how many
        of them carry the labels of the address, which one more gives: no list of issues is read for either."""
        repo = thing.address
        found = self.repository(repo)
        thing.total = self.read(f"the number of issues of {repo}", lambda: self.github.count(repo))
        kind = "private" if found.private else "public"
        if thing.labels:
            thing.carrying = self.read(f"the number of issues of {repo}", lambda: self.github.count(repo, thing.labels, thing.every)) if thing.total else 0
            which = f"the label{'s' if thing.every else ''} {joined(thing.labels, 'and' if thing.every else 'or')}"
            carry = "carries" if thing.carrying == 1 else "carry"
            self.form.result(f"{repo}, {kind}: {number(thing.carrying) if thing.carrying else 'none'} of its {counted(thing.total, 'issue')} {carry} {which}" if thing.total else f"{repo}, {kind}, no issues yet, so none with {which}")
        else:
            self.form.result(f"{repo}, {kind}, {counted(thing.total, 'issue', none=' yet')}")
        if thing.left_out:
            self.form.warning(f"Of that search only its labels are taken: {joined(thing.left_out)} {'is' if len(thing.left_out) == 1 else 'are'} left out.")

    def github_project(self, thing: Thing, login: str) -> None:
        spec = thing.address
        scopes = self.github.scopes()
        if scopes is not None and "project" not in scopes:
            # The scopes came with the login, so the return key asks for the login again, and for nothing else.
            self.once.forget({self.once.key(syncgithub.ACCOUNT)})
            self.github.account = None
            raise Again(f"{syncrun.NO_SCOPE.format(login=login, project=spec)}; Enter reads it again.", True)
        ident, title, _ = self.read(spec, lambda: self.github.project(spec), "GitHub Project", lambda found: None if found[2] else f"{login} may not change the GitHub Project {spec}, which a sync of it needs.")
        items = self.read(f"the items of {spec}", lambda: self.github.items(ident))
        held = Counter(syncplan.repository(item.address) for item in items if item.kind == "issue" and item.address is not None)
        thing.title, thing.total, thing.board = title, held.total(), dict(sorted(held.items(), key=lambda found: (-found[1], found[0])))
        kinds = Counter(item.kind if item.kind in ("pull request", "draft") else "hidden" for item in items if item.kind != "issue" or item.address is None)
        out = [counted(kinds["pull request"], "pull request"), counted(kinds["draft"], "draft"), f"{counted(kinds['hidden'], 'item')} that {login} may not see"]
        left = [words for words, kind in zip(out, ("pull request", "draft", "hidden"), strict=True) if kinds[kind]]
        self.form.result(f'{spec} "{self.form.cut(title)}", {counted(thing.total, "issue", none=" yet")}' + (f"; {joined(left)} {'is' if kinds.total() == 1 else 'are'} left out" if left else ""))

    def public(self) -> bool:
        """Whether a repository that the agreement of a registration is about is public, as it was last read
        (`syncrun.Registration.public`): the one in which the sync creates issues, or, where issues are picked on
        GitHub alone, so that none is created there, the one whose issues are synced; and for a new issue that the
        sync creates from a project, the repository in which it is created and that of the issue above it."""
        thing = self.thing
        try:
            config = self.config()
        except syncconfig.Invalid:
            return False
        repos = [(config.repo or config.create_repo) if config.select == "github" else config.create_repo]
        if thing is not None and thing.kind == "new":
            repos += [thing.address, *([syncplan.repository(thing.under)] if thing.under else [])]
        return any(found is not None and not found.private for found in map(self.seen.get, repos))

    def others(self) -> list[tuple[str, Config]]:
        """The sync configs for CoDuck of the current state repository that are not retired, each with its name,
        read as every command reads one (rule 940): one that creates its parent issue has the issue that the twin
        field of its project names as its parent issue, and none while that field is empty."""
        found = []
        db = syncdb.Db()
        projects = self.coduck().things["project"]
        for row in db.configs():
            if row["retired"] is not None or row["store"] != "coduck" or row["repository"] != common.current():
                continue
            try:
                config = db.config(row["name"])[1]
            except common.Refused:
                continue
            held = projects.get(str(config.project))
            found.append((str(row["name"]), syncrun.with_parent(config, None if held is None else held.value("twin"))))
        return found

    # The questions.

    def asked[T](self, show: Callable[[], None], taken: Callable[[str], T], given: str | None = None) -> T:
        """Rules 930 and 932: one question of setup and what `taken` makes of its answer. An argument answers it
        where one was given. An answer that setup does not take, or that a check of a sync config refuses, gets
        one line of why, and the prompt again. After an answer that a read of GitHub refused, the return key
        gives the same answer again, so that what was mended on GitHub meanwhile is read."""
        answer, again, shown = given, None, given is None
        if shown:
            show()
        while True:
            if answer is None:
                typed = self.form.answer()
                answer = again if again is not None and not typed else typed
            try:
                return taken(answer)
            except Again as refused:
                self.form.refusal(str(refused))
                again = answer if refused.reread and answer else None
            except common.Refused as refused:
                self.form.refusal(in_words(refused))
                again = None
            answer = None
            if not shown:
                show()
                shown = True

    def question[T](self, text: str, taken: Callable[[str], T], below: Sequence[str] = (), given: str | None = None) -> T:
        return self.asked(lambda: self.form.question(text, below), taken, given)

    def picked(
        self, text: str, rows: Sequence[tuple[str, str]], marked: int | None = None, name: Callable[[str], int | None] | None = None, check: Callable[[int], None] | None = None, given: str | None = None, also: str = ""
    ) -> int:
        """A question with numbered rows: the place of the row the user chose (`named_row`)."""
        return self.named_row(text, rows, marked, name, check, given, also)[0]

    def named_row(
        self, text: str, rows: Sequence[tuple[str, str]], marked: int | None = None, name: Callable[[str], int | None] | None = None, check: Callable[[int], None] | None = None, given: str | None = None, also: str = ""
    ) -> tuple[int, bool]:
        """A question with numbered rows: the place of the row the user chose, by its number, by its text, by a
        text that `name` reads as one, or with the return key the marked row, and whether the user named the
        row, which the return key does not: a list of a line keeps what holds with the return key and writes a
        row that is named, also where it is the marked one (rule 809). `check` refuses a row that cannot be
        taken, and the list stays. `also` is what the list takes beside a row, as an address, which `name`
        reads and which the question names."""

        def taken(answer: str) -> tuple[int, bool]:
            at: int | None = None
            if not answer:
                if marked is None:
                    raise Again(f"Type a number from 1 to {len(rows)}{f', or {also}' if also else ''}.")
                at = marked
            elif answer.isascii() and answer.isdigit():
                if not 1 <= int(answer) <= len(rows):
                    raise Again(f"Type a number from 1 to {len(rows)}.")
                at = int(answer) - 1
            else:
                labels = [label.casefold() for label, _ in rows]
                at = labels.index(answer.casefold()) if answer.casefold() in labels else None if name is None else name(answer)
            if at is None:
                raise Again(f"Type a number from 1 to {len(rows)}.")
            if check is not None:
                check(at)
            return at, bool(answer)

        return self.asked(lambda: self.form.listing(text, rows, marked, also), taken, given)

    def agreed(self, text: str, default: bool) -> bool:
        """A question of yes or no, where the return key takes the capital."""

        def taken(answer: str) -> bool:
            if answer.casefold() not in ("", "y", "yes", "n", "no"):
                raise Again("Answer yes or no.")
            return default if not answer else answer.casefold() in ("y", "yes")

        return self.question(f"{text} [{'Y/n' if default else 'y/N'}]", taken)

    def start(self) -> None:
        """Rules 808 and 928: the first question, what to sync, as one address on GitHub, and then where it lands in
        CoDuck; or, with the return key, what on this machine, and then where on GitHub it goes. Rule 932: -u names
        the issue above a new issue, which no address names, so without an address it answers the first question
        as the return key does; where no new issue is asked for, it is not taken, in one line. Beside an argument
        that names no project, no new issue can be asked for: it is not taken at once, and answers nothing."""

        def taken(answer: str) -> bool:
            if not answer:
                return False
            self.address(answer, ("issue", "repository", "project"), PASTE)
            return True

        given = self.given.pop("address", None)
        for key, option, what in ARGUMENTS:
            if key != "project" and key in self.given and "under" in self.given:
                self.form.refusal(f"-u names the issue under which the sync creates a new issue for a project in CoDuck, and {option} names {what}: {self.given.pop('under')} is not used.")
        if self.question(FIRST, taken, FIRST_ROWS, "" if given is None and "under" in self.given else given):
            self.lands()
        else:
            self.way = "local"
            self.on_this_machine()
        if "under" in self.given:
            self.form.refusal(f"-u names the issue under which the sync creates a new issue for a project in CoDuck, and no such issue is asked for here: {self.given.pop('under')} is not used.")
        self.settled()

    def unused(self, why: str, *keys: str) -> None:
        """Rule 932: an argument for where it lands whose question does not come answers nothing: it is not taken,
        in one line that says why: each of the arguments named, or of all four."""
        for key, option, what in ARGUMENTS:
            if key in self.given and (not keys or key in keys):
                self.form.refusal(f"{option} names {what}, and {why}: {self.given.pop(key)} is not used.")

    def address(self, answer: str, kinds: Sequence[str], paste: str) -> None:
        """Rules 928 and 930: takes the address of an answer as the side of GitHub: it is one of the kinds that the
        question allows, and gh reads it."""
        if not answer:
            raise Again(paste)
        thing = named(answer)
        if thing.kind == "issue" and self.store == "files":
            raise Again(f"That is an issue, which becomes a project in CoDuck, and these issues are files. {paste}")
        if thing.kind in ("issue", "repository", "project") and thing.kind not in kinds:
            what = {"issue": "an issue", "repository": "a repository", "project": "a GitHub Project"}[thing.kind]
            raise Again(f"That is {what}. {paste}")
        if thing.kind == "issue" and self.store != "coduck":
            why = self.readable()
            if why is not None:
                raise Again(f"An issue becomes a project in CoDuck, and CoDuck cannot be read here ({why}). Paste a repository or a GitHub Project, whose issues can go to {FILES}.")
        self.taken(thing)
        self.thing = thing
        self.starts(thing)
        if thing.kind != "project" and not self.seen[thing.repo].private:
            self.form.warning(f"{thing.repo} is public: anyone can read what a sync writes there.")

    def starts(self, thing: Thing) -> None:
        """Rule 929: on which side issues are picked for the sync until the user says so at line 3: on GitHub alone
        for a repository that is public, so that the sync creates no issue there, and else on both sides, with the
        key left out."""
        if self.picked_side:
            return
        self.sync.pop("select", None)
        if thing.kind == "repository" and not self.seen[thing.repo].private:
            self.sync["select"] = "github"

    def creating_on(self) -> tuple[bool, bool]:
        """Rule 929: whether the sync config creates issues on GitHub, and whether it creates them locally: on both
        sides, but for the side on which issues are picked alone. A new issue that the sync creates from a project
        is one on GitHub whatever is picked."""
        thing = self.thing
        select = self.sync.get("select", syncconfig.SELECTS[0])
        return select != "github" or (thing is not None and thing.kind == "new"), select != "local"

    def given_labels(self) -> None:
        """Rule 929: writes what each new issue gets, `create_with`, for each side on which the sync config creates
        issues: what the user said at line 4, and else, on GitHub, the labels that the address carried and that
        every issue it selects carries: its one label, or the labels of which an issue must carry all, while the
        filter on GitHub holds them as the address wrote them. Where an issue passes with any one of several,
        none of them is every new issue's, and none is given. A side on which nothing is created holds none, and
        neither does one whose labels the sync config does not take. What setup gives without a question is given
        only where nothing is in its way: not a label that a row gives another name or that a rule of both sides
        names, and not one by which the checks would hold this sync config against another one of its local issue
        store (`at_odds`)."""
        thing = self.thing
        assert thing is not None
        as_written = self.remote.get("filters", {}).get("labels") == thing.carried
        carried = list(thing.labels) if as_written and (thing.every or len(thing.labels) == 1) else []
        for side, held, creates in zip(("github", "local"), (self.remote, self.local), self.creating_on(), strict=True):
            said = side in self.gets
            labels = self.gets[side] if said else carried if side == "github" else []
            held.pop("create_with", None)
            if not creates or not labels:
                continue
            try:
                self.kept(held, "create_with", {"labels": list(labels)})
            except syncconfig.Invalid:
                self.gets.pop(side, None)
                continue
            if not said and self.at_odds(held):
                del held["create_with"]

    def of_the_store(self) -> dict[str, Config]:
        """Rule 938: the other sync configs of the local issue store of this one that are not retired, by their
        names, but for the one that setup takes the place of: those that a registration holds this one against,
        and whose labels of `create_with` are out of the merge of labels for this one too."""
        config = self.config()
        key = syncconfig.store_key(config, common.current() if config.store == "coduck" else None)
        db = syncdb.Db()
        found = {}
        for row in db.configs():
            if row["retired"] is None and row["store_key"] == key and row["name"] != self.replaces:
                try:
                    found[str(row["name"])] = db.config(row["name"])[1]
                except (common.Refused, OSError):
                    continue
        return found

    def at_odds(self, held: dict[str, Any]) -> bool:
        """Rule 938: whether what a side gives each new issue sets this sync config at odds with another one of
        its local issue store, which gives one of those labels a counterpart, so that the checks refuse the two
        (`syncconfig.label_clash`): what they say with it is not what they say without it."""
        others = self.of_the_store().values()
        with_it = [syncconfig.label_clash(self.config(), other) for other in others]
        given = held.pop("create_with")
        without = [syncconfig.label_clash(self.config(), other) for other in others]
        held["create_with"] = given
        return with_it != without

    def both_create(self, product: str) -> list[str]:
        """Rule 929: the other sync configs that sync the product with a repository and create issues on GitHub,
        where this one creates them there too: a new issue of the product goes to whichever of them runs first."""
        if self.sync.get("select") == "github":
            return []
        return [name for name, other in self.others() if other.root == "product" and other.product == product and other.repo is not None and other.select != "github" and name != self.replaces]

    def issue_counts(self) -> Counter[str]:
        return Counter(str(thing.value("product")) for thing in self.coduck().things["issue"].values() if thing.usable)

    def open_projects(self) -> list[str]:
        held = self.coduck().things["project"]
        return [name for name in sorted(held, key=issues.order) if held[name].usable and held[name].value("state") == "open"]

    def on_board(self, project: str) -> list[issues.Thing]:
        cat = self.coduck()
        return [cat.things["issue"][name] for name in cat.things["project"][project].items("issues") if name in cat.things["issue"] and cat.things["issue"][name].usable]

    def synced_with(self, product: str) -> list[tuple[str, str]]:
        """Rule 929: the sync configs that sync a product with a repository already, each with that repository."""
        return [(name, str(other.repo)) for name, other in self.others() if other.root == "product" and other.product == product and other.repo is not None]

    def next_name(self, kind: str, title: str) -> str:
        """The name that the next product or project of the state repository gets, by which the sync config names
        one that is made after the yes."""
        return issues.name_for(issues.next_id(self.coduck().taken[kind], issues.instance_letter()), issues.words(title))

    def paired(self, project: str) -> None:
        """Rule 930: a project that is paired with another thing on GitHub than the one pasted is refused when it
        is picked, in words that say what frees it, and the list stays."""
        thing = self.thing
        assert thing is not None
        self.catalog = None
        twin = self.coduck().things["project"][project].value("twin")
        if twin is None or syncgithub.same_place(twin, thing.address):
            return
        other = syncrun.pairing(syncdb.Db(), f"coduck:{common.current()}", project, twin, "")
        by = f" by the sync config {other}" if other is not None else ""
        retire = f"coduck gh sync retire {other}, then " if other is not None else ""
        raise Again(f"{project} is paired with {twin}{by}. To free it, in another terminal: {retire}coduck project unset {project} twin. Then pick it again here.")

    def lands(self, again: bool = False) -> None:
        """Rule 808: where what was pasted lands in CoDuck, one list that is always shown: for an issue and for a
        GitHub Project a new project about each product, each open project, and a new project about a new product;
        for a repository each product, a new product and a folder of Markdown files, which a GitHub Project can go
        to as well. The marked row is the product already synced with the same repository, else the only product,
        else none. A project that names the issue already settles it in one line, and so does the project of a
        sync config that syncs the same thing, which setup then goes on as the replacement of; where line 2 of the
        summary opens the list again, nothing settles it, and the list is shown."""
        thing = self.thing
        assert thing is not None
        if thing.kind == "issue":
            self.unused("an issue becomes a project in CoDuck", "folder")
        why = self.readable()
        if why is not None:
            self.form.warning(f"CoDuck cannot be read here ({why}), so the issues go to {FILES}.")
            self.unused("CoDuck cannot be read here", "product", "title", "project")
            return self.folder()
        cat = self.coduck()
        products = sorted(cat.things["product"], key=issues.order)
        counts = self.issue_counts()
        rows: list[tuple[tuple[str, str], tuple[str, str]]] = []
        if thing.kind == "repository":
            for product in products:
                synced = ", ".join(repo for _, repo in self.synced_with(product))
                rows.append((("product", product), (f"the product {product}", counted(counts[product], "issue") + (f", synced with {synced}" if synced else ""))))
            rows += [(("new product", ""), ("a new product", "")), (("files", ""), (FILES_OUTSIDE, ""))]
        else:
            if not again and self.settles(cat):
                return self.unused(f"the project {self.local['project']} settles where {thing.address} goes")
            rows += [(("new project", product), (f"a new project, about {product}", "")) for product in products]
            for project in self.open_projects():
                twin = cat.things["project"][project].value("twin")
                beside = counted(len(self.on_board(project)), "issue") + " on its board"
                if twin is not None and not syncgithub.same_place(twin, thing.address):
                    beside = f"paired with {twin}"
                elif cat.things["project"][project].title == thing.title:
                    beside += ", same title"
                rows.append((("project", project), (f"the project {project}", beside)))
            rows.append((("new product", ""), ("a new project, about a new product", "")))
            if thing.kind == "project":
                rows.append((("files", ""), (FILES_OUTSIDE, "")))
        if thing.kind == "issue" and not products:
            self.form.warning(NO_PRODUCT)
            self.unused("CoDuck holds no product yet", "product", "project")
            return self.take_row(("new product", ""))
        keys = [key for key, _ in rows]
        same = [product for product in products if any(syncgithub.same_place(repo, thing.repo) for _, repo in self.synced_with(product))] if thing.kind != "project" else []
        first = same[0] if same else products[0] if len(products) == 1 else ""
        mark = ("product" if thing.kind == "repository" else "new project", first)
        marked = keys.index(mark) if mark in keys else None

        def name(answer: str) -> int | None:
            for kind in ("product", "project"):
                try:
                    found = issues.lookup(cat, kind, answer)
                except common.Refused:
                    continue
                for key in ((kind, found), ("new project", found)):
                    if key in keys:
                        return keys.index(key)
            return None

        def check(at: int) -> None:
            if keys[at][0] == "project":
                self.paired(keys[at][1])

        given = None
        for option in ("product", "project"):
            if option in self.given:
                wanted = self.given.pop(option)
                try:
                    found = issues.lookup(cat, option, wanted)
                except common.Refused as refused:
                    self.form.refusal(str(refused))
                    continue
                at = next((keys.index(key) for key in ((option, found), ("new project", found)) if key in keys), None)
                if at is None:
                    self.form.refusal(f"The {option} {found} is none of these.")
                else:
                    given = str(at + 1)
        for option, wanted in (("folder", "files"), ("title", "new product")):
            if option in self.given and (wanted, "") in keys:
                given = str(keys.index((wanted, "")) + 1)
        where = "Where do its issues go in CoDuck?" if thing.kind == "repository" else "Where does it go in CoDuck?"
        return self.take_row(keys[self.picked(where, [row for _, row in rows], marked, name, check, given)])

    def settles(self, cat: issues.Catalog) -> bool:
        """Rule 929: for an issue and a GitHub Project, the project that settles where it lands: the project of a
        sync config that syncs the same thing, which setup goes on as the replacement of, and else a project whose
        twin field names the issue already."""
        thing = self.thing
        assert thing is not None
        for name, other in self.others():
            if other.github_root is not None and other.project in cat.things["project"] and syncgithub.same_place(str(other.github_root), thing.address):
                self.root, self.store, self.local["project"], self.replaces = "project", "coduck", other.project, name
                self.form.result(f"the project {other.project}, about {cat.things['project'][str(other.project)].value('product')}, which {name} syncs with {thing.address}")
                self.form.warning(f"Setup goes on as the replacement of {name}: after your yes {name} is retired, and the new sync config goes on from where it read GitHub.")
                return True
        for project in self.open_projects():
            twin = cat.things["project"][project].value("twin")
            if twin is not None and syncgithub.same_place(twin, thing.address):
                self.root, self.store, self.local["project"] = "project", "coduck", project
                self.form.result(f"the project {project}, about {cat.things['project'][project].value('product')}, which is paired with {thing.address} already")
                return True
        return False

    def take_row(self, key: tuple[str, str]) -> None:
        """Takes the row of where it lands that was picked, and says in one line what it is."""
        thing = self.thing
        assert thing is not None
        kind, name = key
        cat = self.coduck()
        if kind == "files":
            return self.folder()
        self.store = "coduck"
        if kind == "product":
            self.root, self.local["product"] = "product", name
            synced = self.synced_with(name)
            self.form.result(f"the product {name}" + (f", which {joined([f'{other} syncs with {repo}' for other, repo in synced])}" if synced else ""))
            self.warned_of_two(name)
            return None
        if kind == "project":
            self.root, self.local["project"] = "project", name
            self.form.result(f"the project {name}, about {cat.things['project'][name].value('product')}")
            return None
        if kind == "new product":
            default = issues.words(thing.repo.rpartition("/")[2]) if thing.kind == "repository" else ""

            def titled(answer: str) -> str:
                if not answer and not default:
                    raise Again("Type what the software is called.")
                return issues.title_value(answer or default)

            self.new_product = self.question(f"{SOFTWARE}{f' [{default}]' if default else ''}", titled, given=self.given.pop("title", None))
            name = self.next_name("product", self.new_product)
        if thing.kind == "repository":
            self.root, self.local["product"] = "product", name
            self.form.result(f'a new product "{self.new_product}"')
            return None
        self.new_project = issues.title_value(thing.title)
        self.root, self.local["project"] = "project", self.next_name("project", self.new_project)
        self.local_product = name
        self.form.result(f'a new project "{self.form.cut(self.new_project)}", about {f'a new product "{self.new_product}"' if self.new_product else name}')
        return None

    def warned_of_two(self, product: str) -> None:
        """Rule 929: the warning of a second sync config of a product where both create issues on GitHub."""
        others = self.both_create(product)
        if others:
            self.form.warning(f"{joined(others)} and this sync both create issues on GitHub: a new issue of {product} goes to whichever of them runs first.")

    def folder(self) -> None:
        """Which folder of Markdown files, by its path or a pattern: setup shows how many files the pattern matches,
        how many of them are issue files, and those that are none with what is wrong with each."""

        def taken(answer: str) -> None:
            if not answer:
                raise Again("Type a folder or a pattern.")
            pattern = answer if syncconfig.WILDCARD.search(answer) or answer.endswith(".md") else f"{answer.rstrip('/')}/*.md"
            start = syncconfig.glob_root(syncconfig.expanded(pattern, Path.home()))
            if not start.is_dir():
                raise Again(f"The folder that {pattern} starts from, {start}, does not exist, and a sync makes no folder.")
            self.local["glob"] = pattern

        self.question("Which folder? Type its path, or a pattern as ~/work/issues/*.md.", taken, given=self.given.pop("folder", None))
        self.store = "files"
        found = self.files_read()
        held = [local.values for local in found if local.values is not None]
        self.form.result(f"{self.local['glob']}: {counted(len(found), 'file')}{f', {len(held)} of them issue files' if found else ' yet'}")
        others = [local for local in found if local.values is None]
        for local in others[:SHOWN]:
            self.form.shown([f"  No issue file: {local.key}: {local.problem}"])
        if len(others) > SHOWN:
            self.form.said(f"And {len(others) - SHOWN} more are no issue files.")
        self.words = [word for word in sorted({str(values["state"]) for values in held}) if word not in syncvalues.STATES]

    def files_read(self) -> list[syncplan.Local]:
        """The files of the pattern as local issues, read as a sync run reads them, which takes every state word in
        use for one the sync config knows, since the rows that name them come later."""
        expanded = {key: syncconfig.expanded(self.local[key], Path.home()) for key in ("glob", "archive") if key in self.local}
        bare = files_of(expanded["glob"], expanded.get("archive"))
        words = set()
        for path in syncstores.FilesStore(bare, frozenset()).paths():
            try:
                data = Path(path).read_bytes()
            except OSError:
                continue
            if tasks.why_no_text(data) is None:
                words.add(syncstores.value_in(tasks.parse_header(data.decode()), "state"))
        return syncstores.FilesStore(bare, frozenset(syncvalues.STATES).union(word for word in words if word)).read()

    def on_this_machine(self) -> None:
        """Rule 808: what on this machine, a product, an open project or a folder of Markdown files, and then where
        on GitHub it goes: a question for the address of a repository for a product, and of a repository or a
        GitHub Project for files; for a project a list, which takes the address of an issue or of a GitHub Project
        and has a row for a new issue that the sync creates from the project (`goes_to`). A project whose twin
        field names an issue or a GitHub Project goes there, which setup says and does not ask. The row of a
        project that a sync config syncs names that sync config: one that pairs it with an issue or a GitHub
        Project, and one that is to create its issue."""
        why = self.readable()
        rows: list[tuple[tuple[str, str], tuple[str, str]]] = []
        if why is None:
            counts = self.issue_counts()
            rows += [(("product", product), (f"the product {product}", counted(counts[product], "issue"))) for product in sorted(self.coduck().things["product"], key=issues.order)]
            others = self.others()
            for project in self.open_projects():
                synced = [name for name, other in others if other.root == "project" and other.project == project]
                rows.append((("project", project), (f"the project {project}", counted(len(self.on_board(project)), "issue") + " on its board" + (f", synced by {joined(synced)}" if synced else ""))))
        rows.append((("files", ""), (FILES, "")))
        keys = [key for key, _ in rows]
        if len(rows) == 1:
            self.form.warning(f"CoDuck {'holds no product yet' if why is None else f'cannot be read here ({why})'}, so what is on this machine is {FILES}.")
            self.unused(f"what is on this machine is {FILES}", "product", "title", "project")
            kind, name = keys[0]
        else:

            def name_of(answer: str) -> int | None:
                for kind in ("product", "project"):
                    try:
                        found = issues.lookup(self.coduck(), kind, answer)
                    except common.Refused:
                        continue
                    if (kind, found) in keys:
                        return keys.index((kind, found))
                return None

            given = self.given.pop("product", None) or self.given.pop("project", None) or (str(len(rows)) if "folder" in self.given else None)
            if "title" in self.given:
                self.form.refusal(f"-t names a new product, which holds no issue to start from: {self.given.pop('title')} is not used.")
            kind, name = keys[self.picked("What on this machine?", [row for _, row in rows], None, name_of, None, given)]
        twin = None
        if kind == "files":
            self.folder()
            paste = "Paste the address of a repository or of a GitHub Project."
            ask, kinds = f"Where on GitHub do its issues go? {paste}", ("repository", "project")
        elif kind == "product":
            self.root, self.store, self.local["product"] = "product", "coduck", name
            self.form.result(f"the product {name}, {counted(self.issue_counts()[name], 'issue')}")
            paste = "Paste the address of a repository."
            ask, kinds = f"Where on GitHub do its issues go? {paste}", ("repository",)
        else:
            self.root, self.store, self.local["project"] = "project", "coduck", name
            held = self.coduck().things["project"][name]
            self.form.result(f"the project {name}, about {held.value('product')}")
            twin = held.value("twin")
            paste = EPIC
            ask, kinds = f"{GOES_TO} {paste}", ("issue", "project")
        if twin is not None:
            self.form.said(f"{name} is paired with {twin} already, so that is where it goes.")
        if kind == "project" and twin is None:
            self.goes_to(name)
        else:
            self.question(ask, lambda answer: self.address(answer, kinds, paste), given=twin)
        if kind == "project":
            self.takes_the_place(name)

    def replaced(self, project: str, new: bool) -> tuple[str, str] | None:
        """Rule 808: from this machine, the sync config that syncs the project with the same thing already, with
        what it does: for a new issue one that creates the issue of the project, which has none yet, and else one
        that pairs it with the issue or the GitHub Project of the address. None where there is none."""
        thing = self.thing
        for other, config in self.others():
            if config.project != project:
                continue
            if new:
                same, does = syncplan.awaits_parent(config), f"creates a new issue for {project} already"
            else:
                same, does = thing is not None and config.github_root is not None and syncgithub.same_place(str(config.github_root), thing.address), "syncs the two already"
            if same:
                return other, does
        return None

    def takes_the_place(self, project: str) -> None:
        """Rule 808: from this machine, once the side of GitHub is known, setup goes on as the replacement of the
        sync config that syncs the project with the same thing already (`replaced`), which a warning says, unless
        it said so when the row of a new issue was picked (`goes_to`)."""
        thing = self.thing
        assert thing is not None
        found = self.replaced(project, thing.kind == "new")
        said, self.said_replacing = self.said_replacing, None
        if found is not None:
            self.replaces = found[0]
            if found[0] != said:
                self.form.warning(REPLACES.format(other=found[0], does=found[1]))

    def goes_to(self, project: str, again: bool = False) -> bool:
        """Rule 929: where on GitHub a project of CoDuck goes whose twin field is empty, one list: to an issue that
        is there or to a GitHub Project, whose address the list takes, or to a new issue, which the sync creates
        from the project. Line 1 asks it again, with what the line holds as the marked row, which the return key
        keeps. Where a sync config creates the issue of the project and has none yet, a new issue is the same
        thing, so the warning that setup goes on as its replacement comes once that row is picked, before the
        questions of the new issue. Whether the side of GitHub changed."""
        was = self.thing
        kinds = ("issue", "project")
        pasted: list[str] = []

        def address(answer: str) -> int:
            self.address(answer, kinds, EPIC)
            pasted.append(answer)
            return 0

        marked = None if was is None else int(was.kind == "new")
        at = self.picked(f"{'1 ' if again else ''}{GOES_TO}", [(THERE, ""), (NEW_ISSUE, "")], marked, address, given="2" if "under" in self.given else None, also="an address")
        if at == 1:
            found = self.replaced(project, True)
            if found is not None and found[0] != self.replaces:
                self.said_replacing = found[0]
                self.form.warning(REPLACES.format(other=found[0], does=found[1]))
            return self.new_issue(project) or self.said_replacing is not None
        if pasted:
            return True
        if was is not None and was.kind != "new":
            return False
        self.question(f"Which one? {EPIC}", lambda answer: self.address(answer, kinds, EPIC))
        return True

    def new_issue(self, project: str) -> bool:
        """Rule 929: a new issue that the sync creates from the project: the issue under which it is created, the
        return key for none, and after none the repository in which it is created, which is else that of the issue
        above it. Line 1 asks both with what they hold: the return key keeps it, none takes the issue above it
        away, and a repository that is typed is written beside the issue. -u answers the first of the two. An
        issue above that is closed is taken, with a warning that says so. Where the repository is asked for
        under no issue, its default is the one in which the other sync configs of the product create twins
        (`creates_in`); the return key takes it without naming it, so that an issue above which line 1 names
        later gives its own repository. Whether the side of GitHub changed."""
        was = self.thing if self.thing is not None and self.thing.kind == "new" else None
        title = self.coduck().things["project"][project].title
        closed: dict[str, bool] = {}

        def above(answer: str) -> str | None:
            if not answer:
                return None
            if answer == "none":
                return ""
            thing = named(answer)
            if thing.kind not in ("issue", "pull"):
                raise Again(AN_ISSUE_ABOVE)
            self.taken(thing, AN_ISSUE_ABOVE)
            closed[thing.address] = thing.closed
            if thing.closed:
                self.form.warning(f"{thing.address} is closed: the new issue is created under it all the same.")
            if not self.seen[thing.repo].private:
                self.form.warning(f"{thing.repo} is public: anyone can read what a sync writes there.")
            return thing.address

        ask = f"{UNDER}; Enter for none." if was is None else f"{UNDER}; Enter keeps {was.under or 'none'}, and none creates it under no issue."
        found = self.question(ask, above, given=self.given.pop("under", None))
        under = (was.under if was is not None else "") if found is None else found
        shut = (was is not None and was.under_closed) if found is None else closed.get(found, False)
        home = syncplan.repository(under) if under else ""
        if was is None and under:
            repo, stated = home, False
        elif was is None:
            default = self.creates_in(project)
            repo, stated = self.question(f"{CREATED_IN}{f' [{default}]' if default else ''}", lambda answer: (self.another_repository(answer or default), bool(answer)))
        else:
            held, keeps = (was.address, True) if was.stated or not under else (home, False)

            def created_in(answer: str) -> tuple[str, bool]:
                if not answer:
                    return held, keeps
                if answer == "none" and under:
                    return home, False
                if answer == "none":
                    raise Again("A new issue under no issue is created in the repository that you name. Paste its address.")
                return self.another_repository(answer), True

            repo, stated = self.question(f"{CREATED_IN} [{held}]", created_in)
        thing = Thing("new", repo, title=title, under=under, stated=stated, under_closed=shut)
        if was is not None and thing.names == was.names:
            was.under_closed = shut
            return False
        self.thing = thing
        self.starts(thing)
        return True

    def creates_in(self, project: str) -> str:
        """Rule 929: the repository in which the other sync configs of the product that a project is about create
        twins, where they name one: the product syncs of that product and the project syncs of its projects, but
        for one that selects issues on GitHub alone, which creates no twin. Nothing where there is none, and
        where they name several."""
        held = self.coduck().things["project"]
        product = held[project].value("product")

        def about(other: Config) -> object:
            if other.root == "product":
                return other.product
            found = held.get(str(other.project))
            return None if found is None or not found.usable else found.value("product")

        repos = {other.create_repo.casefold(): other.create_repo for _, other in self.others() if other.select != "github" and about(other) == product}
        return next(iter(repos.values())) if len(repos) == 1 else ""

    def settled(self) -> None:
        """Both sides are known: the side of GitHub enters the sync config with the labels of the address as its
        filter, and the keys that the sync config must hold get what the tool holds for them: for files the path
        of a new file and, for a GitHub Project, the folder that a file moves to; for a GitHub Project the
        repository of a new issue, the one that holds most of its issues, which is asked for where it holds none.
        Rule 929: with another address the side of GitHub keeps what the user gave it at a line of the summary,
        the rules of line 3 and the repository of line 4: only the labels that the address before carried go,
        and a repository of a new issue that setup took from the board of a GitHub Project. What each new issue
        gets is written last, for the sides on which the sync config creates issues (`given_labels`): after the
        questions that come before the summary, whose rules it follows."""
        thing = self.thing
        assert thing is not None
        if not self.root:
            self.root = "product" if thing.kind == "repository" else "project"
        if self.written_for is not thing:
            before, self.written_for = self.written_for, thing
            rules = dict(self.remote.get("filters", {}))
            if before is not None and before.labels and rules.get("labels") == before.carried:
                del rules["labels"]
            if thing.labels:
                rules["labels"] = thing.carried
            stay = ("username", "poll_interval", *(("create_in",) if self.repo_typed else ()))
            self.remote = {name: value for name, value in self.remote.items() if name in stay} | thing.names | ({"filters": rules} if rules else {})
        if self.store == "files":
            start = folder_in(self.local["glob"])
            if self.root == "project":
                self.local.setdefault("archive", f"{start}archive")
            else:
                self.local.pop("archive", None)
            if "create_in" not in self.local:
                try:
                    self.new_file(f"{start}{{number}}-{{slug}}.md")
                except syncconfig.Invalid:
                    self.question(f"Where is the file of a new issue made? {NEW_FILE} A file in {start or 'this folder'} would not be one of {self.local['glob']}.", self.new_file)
        if thing.kind == "project" and "create_in" not in self.remote:
            most = next(iter(thing.board), None)
            self.remote["create_in"] = self.question("In which repository is a new issue on GitHub created? Paste its address.", lambda answer: self.another_repository(answer, False), given=most)
            self.repo_typed = self.remote["create_in"] != most
        self.fitted()
        self.state_words()
        self.large()
        self.given_labels()
        if "name" in self.given:
            try:
                self.name, self.typed_name = self.free_name(self.given.pop("name")), True
            except Again as again:
                self.form.refusal(str(again))
        if not self.typed_name:
            self.name = self.default_name()

    def new_file(self, answer: str) -> None:
        """Takes the path of the file of a new issue, where every path it makes is one of the files of the pattern
        and lies outside the archive."""
        if not answer:
            raise Again("Type a path that holds {number}.")
        paths = {name: self.local[name] for name in ("glob", "archive") if name in self.local} | {"create_in": answer}
        syncconfig.new_files_are_selected(f"{self.root}.files", {name: syncconfig.expanded(one, Path.home()) for name, one in paths.items()})
        self.local["create_in"] = answer

    def fitted(self) -> None:
        """Rule 929: after a change of line 1 or of line 2 the other lines keep what still fits: what the sync
        config cannot hold with the new side is taken out, the newest answers first, and before them what each
        new issue gets, which is written anew after it (`given_labels`)."""
        for held, key in (
            (self.remote, "create_with"),
            (self.local, "create_with"),
            (self.sync, "relations"),
            (self.local, "filters"),
            (self.sync, "filters"),
            (self.sync, "value_mappings"),
            (self.sync, "fields"),
            (self.sync, "excluded_fields"),
            (self.local, "create_in"),
        ):
            try:
                self.config()
                return
            except syncconfig.Invalid:
                held.pop(key, None)
        self.config()

    def another_repository(self, answer: str, shown: bool = True) -> str:
        """A repository that an answer names, read as every repository is, and shown in one line."""
        thing = named(answer) if answer else None
        if thing is None or thing.kind != "repository" or thing.labels:
            raise Again("Paste the address of a repository, as OWNER/NAME.")
        self.announce = f"Reading {thing.address} as {self.login()}"
        try:
            found = self.repository(thing.address)
        finally:
            self.announce = None
        if shown:
            self.form.result(f"{thing.address}, {'private' if found.private else 'public'}")
        if not found.private:
            self.form.warning(f"{thing.address} is public: anyone can read what a sync writes there.")
        return thing.address

    def status_repo(self) -> str:
        """The repository whose issue statuses the sync config knows: the one of a product sync, and for a project
        sync the one in which it creates issues."""
        return str(self.remote.get("repo") or self.config().create_repo)

    def named_statuses(self) -> list[str]:
        repo = self.status_repo()
        if repo not in self.statuses:
            self.repository(repo)
        return [status.name for status in self.statuses[repo] or ()]

    def state_words(self) -> None:
        """A state word of the files that is none of the seven states is no state the sync config knows, and its
        files are no issue files: setup asks about each before the summary, with no default, offers the issue
        statuses of the repository, in a repository without them those of the built-in table with what an issue is
        there for each, writes a row for the one chosen, and says what that row changed."""
        if not self.words or "state" not in self.config().fields:
            return
        names = self.reread(self.named_statuses, True)
        theirs = [(name, "") for name in names] or [(name, PLAINLY[syncvalues.plain_of((name,))[0]]) for name in syncvalues.STATUSES]
        for word in self.words:
            if any(word in sided(row["local"]) for row in self.sync.get("value_mappings", {}).get("state", ())):
                continue
            none = "" if names else " The repository has no statuses, so each stands for an issue that is open or closed."
            at = self.picked(f'Your files hold the state "{word}", which no status on GitHub stands for. Which status means the same?{none}', [*theirs, (NO_ISSUE_FILES, "")])
            if at < len(theirs):
                before = self.carried(names)
                self.word_row(word, theirs[at][0])
                self.told(before, names)

    def large(self) -> None:
        """Rule 929: above `LARGE` selected issues of a repository, which issues is asked before they are read: the
        rules of line 3, with all of them last. Rule 930: it is asked until it is answered, so a rule that the
        user left after a read that GitHub refused brings the question again."""
        thing = self.thing
        assert thing is not None
        selected = thing.total if thing.carrying is None else thing.carrying
        if thing.kind != "repository" or selected <= LARGE or self.asked_large == thing.address:
            return
        rules = self.rules_offered()
        rows = [(words, "") for _, words in rules] + [(f"all {number(selected)}", "")]
        while True:
            at = self.picked(f"Which issues? {thing.address} holds {number(selected)} that would be synced, and a sync reads each of them.", rows)
            try:
                if at < len(rules):
                    self.rule(rules[at][0])
                break
            except Left:
                continue
        self.asked_large = thing.address
        while at < len(rules) and self.agreed("Another rule for which issues?", False):
            try:
                self.rule(rules[self.picked("Which issues?", [(words, "") for _, words in rules])][0])
            except Left:
                continue

    def default_name(self) -> str:
        """Rule 929: the name of the sync config, which is no question: for a project the words of its title, cut at
        the last whole word within 24 characters, and where its first word alone is longer, the first 24
        characters of that word; for a product the name of the repository, then the labels of the address; the
        word sync for a title that holds no word; and a number after it where a sync config has that name,
        retired or not."""
        thing = self.thing
        assert thing is not None
        if self.root == "project":
            title = self.new_project or (self.coduck().things["project"][self.local["project"]].title if self.store == "coduck" else thing.title)
            first, *rest = issues.words(title).split("-")
            found = [first[:24]]
            for word in rest:
                if len("-".join([*found, word])) > 24:
                    break
                found.append(word)
            words = "-".join(found)
        else:
            words = "-".join(part for part in (issues.words(thing.repo.rpartition("/")[2]), *(issues.words(label) for label in thing.labels)) if part)[:40].strip("-")
        words = words if common.REPOSITORY_NAME.fullmatch(words) else "sync"
        taken = {row["name"] for row in syncdb.Db().configs()}
        return next(name for name in (words, *(f"{words[: 40 - len(str(at)) - 1].rstrip('-')}-{at}" for at in range(2, 1000))) if name not in taken)

    def free_name(self, name: str) -> str:
        rows = {row["name"]: row for row in syncdb.Db().configs()}
        if common.REPOSITORY_NAME.fullmatch(name) is None:
            raise Again(f"{name} is no name of a sync config: a to z, digits and single hyphens, at most 40 characters.")
        if name in rows:
            raise Again(f"There was a sync config {name}, which is retired, and its name stays taken." if rows[name]["retired"] is not None else f"There is a sync config {name} already, and a sync config never changes.")
        return name

    # The rows of the attribute value mapping of states.

    def state_rows(self) -> list[dict[str, Any]]:
        return self.sync.setdefault("value_mappings", {}).setdefault("state", [])

    def status_row(self, local: str, status: str, named_there: Sequence[str]) -> None:
        """The row for an issue status that the owner of a repository made and that means the same as a local state:
        the issue status arrives as that state, and no other value is carried otherwise than before where a row can
        say so. A state that is the first of its row, of the built-in table or of setup's own, keeps that row with
        the issue status after its own, so the state is written as it was. A state that is not, as paused behind
        todo, gets a row of its own and is written as that issue status from then on. Of a row of the built-in table
        the row keeps the issue statuses that the repository has, since a registration refuses a row that names
        another."""
        rows = self.state_rows()
        held = next((row for row in rows if local in sided(row["local"])), None)
        if held is not None and sided(held["local"])[0] != local:
            held["local"] = as_side([value for value in sided(held["local"]) if value != local])
            held = None
        if held is None:
            left = syncvalues.taken_over("state", self.config().rows["state"], syncvalues.BUILT_IN)[len(rows) :]
            first = next((row for row in left if row.local[:1] == (local,)), None)
            held = {"local": local, "github": []} if first is None else {"local": as_side(first.local), "github": [name for name in first.github if name in named_there]}
            rows.append(held)
        held["github"] = as_side([*sided(held["github"]), status])

    def word_row(self, word: str, status: str) -> None:
        """The row for a state word of the files that means the same as an issue status: the word is written as
        that issue status, which arrives as the word, as a row written by hand says it. A word joins the row that
        setup wrote for that issue status, since a value stands in one row only on each side."""
        rows = self.state_rows()
        held = next((row for row in rows if status in sided(row["github"])), None)
        if held is None:
            rows.append({"local": word, "github": status})
        else:
            held["local"] = [*sided(held["local"]), word]

    def carried(self, names: Sequence[str]) -> dict[tuple[str, str], str]:
        """How the rows so far and the built-in table carry a state, in words: for each local state what it is
        written as on GitHub, and for each issue status named what it arrives as; without a name, for a repository
        without issue statuses, what an issue that is open or closed arrives as."""
        found = syncvalues.value_map("state", self.config().rows["state"], statuses=[syncvalues.Status(name, None, name, "") for name in names] or None)
        there = {name: f'the status "{name}"' for name in names} or {word: f"an issue that is {words}" for word, words in PLAINLY.items()}
        said = {}
        for local in (*self.words, *syncvalues.STATES):
            written = found.github_of(local)
            said["local", local] = f'the state "{local}" has no counterpart on GitHub' if written is None else f'the state "{local}" is written as {there[written]}'
        for value, words in there.items():
            arrives = found.local_of(value)
            said["github", value] = f"{words} has no counterpart in CoDuck" if arrives is None else f'{words} arrives as the state "{arrives}"'
        return said

    def told(self, before: Mapping[tuple[str, str], str], names: Sequence[str]) -> None:
        """Says in a line what the row just written changed: what is written as what, and what arrives as what."""
        changed = [words for key, words in self.carried(names).items() if before[key] != words]
        if changed:
            self.form.result(joined(changed))

    def made_statuses(self) -> list[str]:
        """The issue statuses that the owner of the repository made and that no state stands for: those that
        neither the built-in table nor a row of the sync config names."""
        try:
            names = self.named_statuses()
        except Again:
            return []
        rows = self.sync.get("value_mappings", {}).get("state", ())
        return [name for name in names if not any(name in row.github for row in syncvalues.BUILT_IN) and not any(name in sided(row["github"]) for row in rows)]

    # The summary.

    def making(self) -> list[str]:
        """The product and the project that are made after the yes, by the names that the sync config gives them."""
        return [*([self.local_product] if self.new_product is not None and self.root == "project" else []), *([self.local[self.root]] if self.new_product is not None and self.root == "product" else []), *([self.local["project"]] if self.new_project is not None else [])]

    def rooted(self, config: Config) -> list[syncplan.Local]:
        """The local issues that the sync config is rooted in: those of its product, those on the board of its
        project, or the issue files of its pattern; none for a product and a project that are not made yet."""
        if self.making():
            return []
        key = f"{self.store} {self.root} {self.local.get(self.root) or self.local.get('glob')} {self.local.get('archive')}"
        if self.read_locals is None or self.read_locals[0] != key:
            if self.store == "files":
                found = [local for local in self.files_read() if local.values is not None]
            else:
                found = [local for local in syncstores.CoduckStore(common.current(), config).read() if local.values is not None and not syncplan.is_project(local.key)]
            self.read_locals = (key, found)
        if self.store == "files":
            return [local for local in self.read_locals[1] if syncconfig.selects(config, Path(local.key))]
        return [local for local in self.read_locals[1] if (config.project in local.boards if self.root == "project" else local.product == config.product)]

    def summarized(self, given: bool = False) -> None:
        """Rules 806 and 931: runs the checks of new on the sync config of the answers and makes the plan of a first
        sync run, where either changed since the summary before. That plan is made without the comments, which
        a look reads with a request for each issue that is on both sides: the first sync run reads them, and
        the summary says so. A refusal of the checks stands above the summary with the number of its line, the
        summary says that the first sync run cannot be planned until its lines are taken, and nothing ends; a
        refusal that is about no part of the sync config, as the open step of the sync config that setup
        replaces (`syncrun.retirable`), stands there with no number, and the summary then names no line. What
        the checks after a yes refused, and the checks for this summary take, is said once above it. Rule
        932: `given` says that the yes was given beforehand: where the checks then refuse nothing, no question
        follows the summary, so the lines that say how to answer it are left out."""
        text = toml_of(self.data())
        key = (text, self.name, self.replaces, tuple(self.making()))
        notice, self.notice = self.notice, None
        if key != self.planned_for:
            thing = self.thing
            assert thing is not None
            self.refused = self.found = self.plan = self.unplanned = None
            try:
                self.found = syncrun.registration(self.name, text.encode(), self.replaces, self.making(), self.once)
            except common.Refused as refused:
                self.refused = (LINE_OF.get(refused.part), str(refused))
            if self.refused is None and notice is not None:
                self.form.refusal(f"{f'line {notice[0]}: ' if notice[0] else ''}{notice[1]}")
            if self.found is not None:
                # The sub-issues of an issue were read at its address, so its plan asks for what else it needs.
                self.announce = READING_THE_REST if thing.kind in ("issue", "new") else f"Reading the issues of {thing.address}"
                try:
                    uncommented = replace(self.found, config=replace(self.found.config, fields=self.found.config.fields - {"comments"}))
                    self.plan = self.plan_of_a_new_project(self.found) if self.new_project is not None else syncrun.first_plan(uncommented, self.once)
                except common.Refused as refused:
                    self.unplanned = str(refused)
                finally:
                    self.announce = None
            self.planned_for = key
        if self.refused is not None:
            self.form.refusal(f"{f'line {self.refused[0]}: ' if self.refused[0] else ''}{self.refused[1]}")
        below = "" if given and self.refused is None else f"{'* changed. ' if self.changed else ''}{UNDER_THE_SUMMARY}"
        self.form.summary(self.lines(), self.first_run_lines(), below)
        if self.public():
            self.form.warning(PUBLIC)

    def plan_of_a_new_project(self, found: syncrun.Registration) -> dict:
        """Rule 929: what the first sync run would do for a project that is not made yet, whose board no look can
        read, in the form of the document of a plan: an issue in CoDuck for each sub-issue that was read at the
        address and that the rules of both sides and of GitHub pass, and none on GitHub. The items of a GitHub
        Project are read without their values, so no rule is counted on them: `each` then says that the number is
        that of all its issues. Rule 939: where issues are picked locally alone, none comes in, since a project
        that is not made holds no issue with a counterpart. The labels that are out of the merge of labels are
        those of the local issue store, as for every reader of the mapping (rule 938)."""
        thing = self.thing
        assert thing is not None
        config, repo = found.config, found.repo
        root = str(config.github_root)
        if thing.kind == "issue":
            held = syncrun.as_github_holds(config, found.statuses, None)
            maps = {repo: syncrun.maps_of(config, found.statuses, None, None, syncrun.out_of_merge(syncdb.Db(), found.store_key, config))}
            world = syncplan.World(config=held, name="", store="", locals=(), remotes={}, cached=(), maps=maps, taken={}, failed={}, held=frozenset(), now=0.0, creates_allowed=0, merger=syncstores.merge_texts)
            arriving = [remote.address for remote in thing.children if syncplan.selected_on_github(world, replace(remote, projects=frozenset({root})))]
        else:
            arriving = [f"{root} {at}" for at in range(thing.total)]
        if config.select == "local":
            arriving = []
        return {
            "sets": {"gh": [{"github": address} for address in arriving]},
            "steps": [{"step": "create-local", "github": address} for address in arriving],
            "links": {"local": None, "github": syncrun.page_of(config) if arriving else None},
            "not_issue_files": [],
            "open_items": [],
            "creates_left": 0,
            "each": thing.kind == "project" and bool(self.sync.get("filters") or self.remote.get("filters")),
        }

    def lines(self) -> list[tuple[int, str, str, bool]]:
        """Rule 929: the seven lines of the summary, in the order of the user's concern."""
        config = self.config()
        texts = (
            ("On GitHub", self.on_github()),
            ("In CoDuck" if self.store == "coduck" else "In files", self.in_coduck(config)),
            ("Which issues", self.which_issues(config)),
            ("New issues", self.new_issues(config)),
            ("Kept equal", self.kept_equal(config)),
            ("Name", self.name + (f", in the place of {self.replaces}" if self.replaces else "") + (f", with a copy in {self.copy}" if self.copy else "")),
            ("Other", self.other(config)),
        )
        return [(at, label, text, at in self.changed) for at, (label, text) in enumerate(texts, start=1)]

    def on_github(self) -> str:
        thing = self.thing
        assert thing is not None
        if thing.kind == "issue":
            return f'the issue {thing.address} "{self.form.cut(thing.title)}"'
        if thing.kind == "project":
            return f'the GitHub Project {thing.address} "{self.form.cut(thing.title)}"'
        if thing.kind == "new":
            config = self.config()
            labels = config.create_with["github"]
            words = f"the label{'s' if len(labels) > 1 else ''} {joined(list(labels))}" if labels else ""
            gets = f"with the brief as text{f' and {words}' if words else ''}" if "text" in config.fields else f"without a text{f', with {words}' if words else ''}"
            closed = ", which is closed" if thing.under and thing.under_closed else ""
            return f'a new issue "{self.form.cut(thing.title)}", which the first sync run creates in {thing.address}{thing.above or ", under no issue"}{closed}, {gets}'
        return f"the repository {thing.address}, {'private' if self.seen[thing.address].private else 'public'}, {counted(thing.total, 'issue', none=' yet')}"

    def in_coduck(self, config: Config) -> str:
        if self.store == "files":
            return f"the files {self.local['glob']}, {counted(len(self.rooted(config)), 'issue file')}"
        if self.root == "product":
            name = self.local["product"]
            if self.new_product is not None:
                return f'a new product "{self.new_product}"'
            also = [f"{repo}, by {other}" for other, repo in self.synced_with(name) if other != self.replaces]
            return f"the product {name}, {counted(len(self.rooted(config)), 'issue')}" + (f"; also synced with {joined(also)}" if also else "")
        if self.new_project is not None:
            return f'a new project "{self.form.cut(self.new_project)}", about {f'a new product "{self.new_product}"' if self.new_product else self.local_product}'
        return f"the project {self.local['project']}, {counted(len(self.rooted(config)), 'issue')} on its board"

    def open_statuses(self) -> list[str]:
        """Rule 929: what the rule of the open ones on GitHub is written as: the statuses of the repository whose
        issues are open, and the word open in a repository without statuses."""
        return [status.name for status in self.statuses.get(self.status_repo()) or () if status.category in syncrun.OPEN] or ["open"]

    def there_words(self, there: Mapping[str, Any]) -> tuple[str, str]:
        """Rule 929: the rules of the filter on GitHub in the words of line 3: those of every rule but that of the
        open ones, and that of the open ones, with the statuses it is written as in brackets after it, which is
        nothing where the filter holds no such rule. A state that names exactly the statuses whose issues are
        open is that rule, however it was asked for."""
        names = self.open_statuses()
        only_open = "state" in there and set(there["state"]) == set(names)
        rules = ", ".join(rule_words({key: value for key, value in there.items() if key != "state" or not only_open}, True))
        return rules, (f"only the open ones{'' if names == ['open'] else f' ({joined(names, 'or')})'}" if only_open else "")

    def only_there(self, there: Mapping[str, Any], only: bool) -> str:
        """Rule 929: what the filter on GitHub asks of an issue, as a part of a sentence: those of its rules, and
        after them only the open ones."""
        rules, only_open = self.there_words(there)
        return ", ".join(part for part in (f"{'only ' if only else ''}those {rules}" if rules else "", only_open) if part)

    def which_issues(self, config: Config) -> str:
        """Line 3: of each side the issues that are synced, with their number: of GitHub as the plan of a first sync
        run counted them, and of CoDuck those in todo or further, with how many in inbox or proposed stay behind.
        Where issues are picked on one side alone, that side stands first, and of the other the line says that
        none of its issues gets a counterpart (`none_of`)."""
        both, here, there = (dict(held.get("filters", {})) for held in (self.sync, self.local, self.remote))
        on_github = None if self.plan is None else len(self.plan["sets"]["gh"])
        picked = config.select
        found = self.rooted(config)
        selected = [local for local in found if syncplan.selected_locally(config, local)]
        default = self.store == "coduck" and "state" not in here
        where = "CoDuck" if self.store == "coduck" else "the files"
        if both:
            sides = []
            if not self.making():
                passing = [local for local in found if local.values is not None and all(syncplan.passes(one, local.values, local.boards, None, syncplan.plainly) for one in (config.both, config.local))]
                sides.append(f"{number(len(passing)) if passing else 'none'} in {where}" + (f", {number(len(selected))} of them in todo or further" if default and passing else ""))
            if on_github is not None:
                sides.append(f"{number(on_github)} on GitHub" if on_github else "none on GitHub yet")
            parts = [f"on both sides those {', '.join(rule_words(both, False))}{': ' if sides else ''}{'; '.join(sides)}"]
            parts += [f"on GitHub {self.only_there(there, True)}"] if there else []
            parts += [f"in {where} only those {', '.join(rule_words(here, False))}"] if here else []
            parts += [self.none_of(picked)] if picked != syncconfig.SELECTS[0] else []
        elif picked == "github":
            parts = [self.of_github(there, on_github), self.none_of(picked)]
        elif picked == "local":
            parts = [self.of_this_machine(config, here, found, selected, default), self.none_of(picked)]
        else:
            sides = [self.of_github(there, on_github), self.of_this_machine(config, here, found, selected, default)]
            parts = sides if self.way == "github" else sides[::-1]
        if "since" in self.sync:
            parts.append(f"none that is on one side alone and was last changed before {self.sync['since']}")
        return "; ".join(part for part in parts if part)

    def none_of(self, picked: str) -> str:
        """Rule 929: what line 3 says of the side on which no issue is picked for the sync: none of its issues gets
        a counterpart, and each stays where it is."""
        thing = self.thing
        assert thing is not None
        where = "CoDuck" if self.store == "coduck" else "the files"
        if picked == "github":
            ours = "the files" if self.store == "files" else "the board" if self.root == "project" else self.local["product"]
            return f"of {ours} none: an issue that is nowhere on GitHub stays in {where}"
        theirs = {"repository": thing.address, "project": "the issues of the GitHub Project"}.get(thing.kind, f"the sub-issues of {thing.short}")
        return f"of {theirs} none: an issue that is not in {where} stays on GitHub"

    def of_github(self, there: Mapping[str, Any], selected: int | None) -> str:
        thing = self.thing
        assert thing is not None
        rules, only_open = self.there_words(there)
        chosen = "those" if selected is None else f"the {number(selected)}"
        if thing.kind == "new":
            return ""
        if thing.kind == "issue":
            short = thing.short
            if not rules and not only_open:
                return f"all {number(thing.total)} sub-issues of {short}" if thing.total > 1 else f"the sub-issues of {short}, {'1 so far' if thing.total else 'none yet'}"
            whose = f"of the {counted(thing.total, 'sub-issue')} of {short}"
        elif thing.kind == "project":
            if not rules and not only_open:
                return f"all {number(thing.total)} issues of the GitHub Project" if thing.total > 1 else f"the issues of the GitHub Project, {'1 so far' if thing.total else 'none yet'}"
            whose = f"of the {counted(thing.total, 'issue')} of the GitHub Project"
        else:
            if not rules and not only_open:
                return f"all {number(thing.total)} issues of {thing.address}, closed ones too" if thing.total > 1 else f"the 1 issue of {thing.address}" if thing.total else "of GitHub every issue"
            whose = f"of {thing.address}"
        if not rules:
            return f"{whose} {only_open}{'' if selected is None else f', {number(selected)} of them' if selected else ', none yet'}"
        if thing.kind == "repository" and selected == 0:
            return f"{whose} those {rules}{f', {only_open}' if only_open else ''}, none yet"
        return f"{whose} {chosen} {rules}{f', {only_open}' if only_open else ', closed ones too' if thing.kind == 'repository' and 'state' not in there else ''}"

    def of_this_machine(self, config: Config, here: Mapping[str, Any], found: Sequence[syncplan.Local], selected: Sequence[syncplan.Local], default: bool) -> str:
        if self.making():
            return ""
        whose = f"the {number(len(found))} on the board" if self.root == "project" and self.store == "coduck" else f"the {counted(len(found), 'issue file')}" if self.store == "files" else str(config.product)
        if not found:
            return "no issue file yet" if self.store == "files" else "the board holds no issue yet" if self.root == "project" else f"{config.product} holds no issue yet"
        rules = " ".join(part for part in (", ".join(rule_words(here, False)), "in todo or further" if default else "") if part)
        if not rules:
            return f"all {counted(len(found), 'issue file')}"
        without = [local for local in selected if local.twin is None]
        if not without and selected:
            return f"of {whose} none: the {number(len(selected))} {rules} {'is' if len(selected) == 1 else 'are'} on GitHub already"
        if len(without) < len(selected):
            return f"of {whose} the {number(len(without))} {rules} that {'is' if len(without) == 1 else 'are'} nowhere on GitHub yet"
        behind = [str(local.values["state"]) for local in found if local.values is not None and local.values.get("state") in syncplan.NOT_TAKEN_ON and all(syncplan.passes(one, local.values, local.boards, None, syncplan.plainly) for one in (config.both, config.local))] if default else []
        states = [name for name in syncplan.NOT_TAKEN_ON if name in behind]
        stay = f" ({number(len(behind))} in {joined(states, 'or')} stay{'s' if len(behind) == 1 else ''} behind)" if behind else ""
        return f"of {whose} the {number(len(selected))} {rules}{stay}"

    def new_issues(self, config: Config) -> str:
        """Line 4: where a new issue is created on each side, and what each gets there, the labels of `create_with`.
        Where issues are picked on one side alone, the line says that issues are created on the other side only,
        for a public repository with that as the reason, and that those on both sides stay equal both ways; a new
        issue that the sync creates from a project is created on GitHub all the same, which the line says. Where
        issues are created on both sides and a new issue on GitHub gets no label, the line says of the labels that
        the GitHub filter names what is true of a new issue there: it carries the labels that its issue has on this
        side, and those of the filter are not added to it; where the labels are not kept equal, it comes without
        any. Where issues are created on both sides and a new issue there does not get a label that the GitHub
        filter asks for (`unpicked`), with no label or with others, one clause says that it stays synced without
        that label, and names the label where the line did not yet; where issues are picked in CoDuck alone the
        line has no such clause, since no issue is picked by a label there."""
        thing = self.thing
        assert thing is not None
        files, picked = self.store == "files", config.select
        each = labelled

        there, here = (f", each with {each(config.create_with[side])}" if config.create_with[side] else "" for side in ("github", "local"))
        moves = f"; a file whose issue leaves the GitHub Project moves to {self.local['archive']}" if "archive" in self.local else ""
        under = "" if self.root == "product" else f", under {thing.short}" if thing.kind in ("issue", "new") else ", into the GitHub Project"
        if picked == "github":
            ours = f"as a file as {self.local['create_in']}" if files else "in CoDuck" + (f", in {config.create_product}" if "create_in" in self.local else "")
            since = f", since {thing.repo} is public" if thing.kind == "repository" and not self.seen[thing.repo].private else ""
            but = " but the new issue" if thing.kind == "new" else ""
            return f"only {ours}{since}{here}: issues come in from GitHub and none is created there{but}; {STAY_EQUAL}{moves}"
        if picked == "local":
            return f"only on GitHub, in {config.create_repo}{under}{there}: issues go out from {'the files' if files else 'CoDuck'} and none is created here; {STAY_EQUAL}{moves}"
        lacking = self.unpicked(config)
        if lacking and there:
            there += STAYS_SYNCED.format(f"{each(lacking)}, by which issues are picked there")
        elif lacking:
            without = f", with the labels it has in {'its file' if files else 'CoDuck'}; {joined(lacking)} {'is' if len(lacking) == 1 else 'are'} not added" if "labels" in config.fields else f", without {each(lacking)}"
            there = without + STAYS_SYNCED.format("it" if len(lacking) == 1 else "them")
        given = bool(config.create_with["github"] or config.create_with["local"])
        if files:
            return f"created on both sides: a file as {self.local['create_in']} for a new issue on GitHub{here}{';' if given else ', and'} on GitHub in {config.create_repo} for a new file{there}{moves}"
        if self.root == "product":
            return f"created on both sides: in CoDuck in {config.create_product}{here}{';' if given else ','} on GitHub in {config.create_repo}{there}"
        once = "" if "state" in self.local.get("filters", {}) else ", once it is in todo or further"
        comes = f"; one that comes in from GitHub gets {each(config.create_with['local'])}" if here else ""
        return f"created on both sides; one you put on the board goes to {config.create_repo}{under}{once}{there}{comes}"

    def unpicked(self, config: Config) -> list[str]:
        """Rule 929: the labels that the GitHub filter asks for and that a new issue on GitHub does not get from
        the sync config (`create_with`): of labels of which an issue must carry all, those that it does not get,
        and of labels of which it must carry any one, all of them where it gets none. An issue that the sync
        creates there without them stays synced as a pair, and a search for those labels does not show it. None
        where the sync config creates no issue on GitHub."""
        choice = config.github.labels
        if choice is None or not self.creating_on()[0]:
            return []
        given = {syncconfig.folded("labels", label) for label in config.create_with["github"]}
        missing = [label for label in choice.values if syncconfig.folded("labels", label) not in given]
        return missing if choice.every or len(missing) == len(choice.values) else []

    def possible(self) -> list[str]:
        """The values that a sync of these two sides can keep equal: every sync attribute this version syncs, without
        the comments for files, which have no threads, and without the projects for a product sync."""
        return [name for name in syncconfig.ATTRIBUTES if name in syncconfig.BUILT and not (name == "comments" and self.store == "files") and not (name == "projects" and self.root == "product")]

    def kept_equal(self, config: Config) -> str:
        """Line 5: the values that are kept equal, the relations between issues, the values that are left out, for
        a project with an issue what is kept equal of the two, the other names of a value on GitHub, and each
        status on GitHub that no state stands for."""
        thing = self.thing
        assert thing is not None
        fields = [name for name in syncconfig.ATTRIBUTES if name in config.fields and name != "projects"]
        relations = [RELATED[name] for name in syncconfig.RELATIONS if name in config.relations]
        parts = [(", ".join(fields) or "no value") + (f", and {' and '.join(relations)}" if relations else "")]
        out = [name for name in self.possible() if name not in config.fields]
        parts += [f"not {', '.join(out)}"] if out else []
        parts += [self.not_carried(config)]
        if thing.kind in ("issue", "new") and self.store == "coduck":
            parts.append(f"of the project and {'its issue' if thing.kind == 'new' else thing.short} the title, the text and open or closed")
        if not relations and self.store == "coduck":
            parts.append("no relations between issues")
        for attribute in syncconfig.MAPPED:
            for row in self.sync.get("value_mappings", {}).get(attribute, ()):
                parts.append(f"the {ONE_OF[attribute]} {joined(sided(row['local']), 'or')} is {joined(sided(row['github']), 'or')} on GitHub")
        parts += [f"the status {name} on GitHub stands for no state" for name in (self.made_statuses() if "state" in config.fields else ())]
        return "; ".join(part for part in parts if part)

    def not_carried(self, config: Config) -> str:
        """Rule 938: what line 5 says of the labels that are out of the merge of labels, which they are for every
        sync config of the local issue store, of another product too: those that this sync config gives each new
        issue of a side, and, where it keeps the labels equal, those that another sync config of its store gives,
        which is named. Nothing where there is none."""
        new = {"github": "issue on GitHub", "local": "issue in CoDuck" if self.store == "coduck" else "file"}
        named: set[str] = set()
        parts = []

        def said(labels: Sequence[str], gets: str) -> None:
            fresh = [label for label in labels if syncconfig.folded("labels", label) not in named]
            if fresh:
                named.update(syncconfig.folded("labels", label) for label in fresh)
                parts.append(f"the label{'s' if len(fresh) > 1 else ''} {joined(fresh)}, which {gets}")

        for side, what in new.items():
            said(config.create_with[side], f"each new {what} gets")
        others = self.of_the_store() if "labels" in config.fields else {}
        for name, other in others.items():
            for side, what in new.items():
                said(other.create_with[side], f"{name} gives each new {what}")
        if not parts:
            return ""
        return f"not {', nor '.join(parts)}: no sync of {'this CoDuck' if self.store == 'coduck' else 'these files'} carries {'it' if len(named) == 1 else 'them'} to the other side"

    def other(self, config: Config) -> str:
        seconds = config.poll_interval
        every = "minute" if seconds == 60 else f"{seconds // 60} minutes" if seconds % 60 == 0 else f"{seconds} seconds"
        parts = [f"GitHub is asked every {every}"]
        reviewer = common.screen_names().web if self.store == "coduck" else None
        if reviewer is not None:
            try:
                login = config.username or self.login()
            except Again:
                login = "the login of gh"
            parts.append(f"{reviewer} is {login} there")
        if config.text_merge != syncconfig.TEXT_MERGES[0]:
            parts.append("a text changed on both sides waits for you")
        return "; ".join(parts)

    def creates(self) -> tuple[int, int] | None:
        """How many issues the first sync run creates in CoDuck and on GitHub, None where its plan is not known."""
        if self.plan is None:
            return None
        return (len([step for step in self.plan["steps"] if step["step"] == "create-local"]), len([step for step in self.plan["steps"] if step["step"] == "create-github"]))

    def creating(self, would: bool) -> str:
        """What the first sync run creates on each side, the side that gets issues first. Rule 929: where it
        creates the issue of the project, the summary names that issue among those it would create on GitHub,
        with the issue above it, and counts the others as its sub-issues."""
        thing = self.thing
        assert thing is not None
        found = self.creates()
        local = "in CoDuck" if self.store == "coduck" else "as files"
        verb = "would create" if would else "creates"
        if found is None:
            return f"The first sync run {'would show' if would else 'shows'} its plan before it writes."
        if would and self.plan is not None and any(step["step"] == "create-github" and syncplan.is_project(step["local"]) for step in self.plan["steps"]):
            rest = f" and {counted(found[1] - 1, 'sub-issue')} of it" if found[1] > 1 else ""
            return f'The first sync run would create {counted(found[1], "issue")} on GitHub, "{self.form.cut(thing.title)}"{thing.above}{rest}, and {counted(found[0], "issue") if found[0] else "none"} {local}.'
        if self.plan is not None and self.plan.get("each"):
            return f"The first sync run {verb} an issue in CoDuck for each of the {counted(found[0], 'issue')} of the GitHub Project that the rules pass, and none on GitHub."
        if not any(found):
            return f"The first sync run {verb} no issue on either side."
        sides = [(found[0], local), (found[1], "on GitHub")]
        (first, where), (second, there) = sides if found[0] else sides[::-1]
        return f"The first sync run {verb} {counted(first, 'issue')} {where} and {number(second) if second else 'none'} {there}."

    def first_run_lines(self) -> list[str]:
        """Rule 929: below the lines of the summary, what the first sync run would create and leave to settle, with
        the links of a plan: the page on GitHub first, then the list of CoDuck's page, which holds the filter
        of the sync config (`syncrun.without_twin`). Where that page is a search for a label that a new issue
        on GitHub does not get (`unpicked`), a line below it says that it does not show the issues that the
        sync creates there without the label. Where the links count issues that the list of CoDuck's page shows
        and that the run would not create, a line below its address says how many, and which issues a filter
        cannot leave out; where they count issues of the inbox that the run would create a twin from, a line
        says how many the list does not show, and what lists them. A line that starts with a blank is printed
        as it is. While the checks refuse the sync config there is no plan to count and no link, and one line
        says so in their place: `UNTIL_TAKEN` where the refusal names a line of the summary, and `UNTIL_MENDED`
        where it names none, since no line then holds what was refused."""
        thing = self.thing
        assert thing is not None
        if self.refused is not None:
            return [UNTIL_TAKEN if self.refused[0] else UNTIL_MENDED]
        if self.plan is None:
            return [f"The first sync run cannot be planned now: {self.unplanned}; once the sync config is saved, coduck gh sync plan {self.name} prints its plan."]
        document = self.plan
        lines = [self.creating(True)]
        on_both = any(not syncplan.is_project(str(pair["local"])) for pair in document["sets"].get("paired", ()))
        if on_both and "comments" in self.config().fields:
            lines.append(ALSO_COMMENTS)
        ours = syncplan.project_key(str(self.local.get("project"))) if self.root == "project" and self.store == "coduck" else None
        differ = [str(item["attribute"]) for item in document["open_items"] if item["local"] == ours and item["kind"] == "conflict"]
        rest = [item for item in document["open_items"] if not (item["local"] == ours and item["kind"] == "conflict")]
        if differ:
            short = thing.short
            what = joined([{"state": "state, open or closed,"}.get(name, name) for name in differ], "and the")
            lines.append(f"The {what} of the project and {'that' if len(differ) == 1 else 'those'} of {short} differ: the run overwrites neither and leaves them for you to settle.")
        if rest:
            lines.append(f"It would leave {counted(len(rest), 'more thing' if differ else 'thing')} for you to settle, which coduck gh sync status {self.name} lists after it.")
        lines += [f"not an issue file: {file['path']}: {file['problem']}" for file in document["not_issue_files"]]
        if document["creates_left"]:
            lines.append(f"{counted(document['creates_left'], 'create')} on GitHub {'is' if document['creates_left'] == 1 else 'are'} left for a later sync run.")
        found = document["links"]
        if found["github"] or found["local"]:
            lines.append("See them first:")
        if found["github"]:
            address, unsaid = self.page(str(found["github"]))
            config = self.config()
            lines.append(f"  {address}")
            first = "the first" if found["local"] else "it"
            if unsaid:
                lines += wrapped(f"({first} also shows issues left out by the rule{'s' if len(unsaid) > 1 else ''} for {joined(unsaid)})", WIDTH - 2, "  ", "   ")
            lacking = self.unpicked(config) if config.repo is not None else []
            if lacking:
                lines += wrapped(f"({first} does not show the issues that the sync creates there without {labelled(lacking)})", WIDTH - 2, "  ", "   ")
        if found["local"]:
            lines.append(f"  {found['local']}")
            which = "the second" if found["github"] else "it"
            if found.get("shown_too_many"):
                lines += wrapped(f"({which} also shows {counted(found['shown_too_many'], 'issue')} that the run would not create: a filter cannot leave out {joined(found['cannot_leave_out'], 'or')})", WIDTH - 2, "  ", "   ")
            if found.get("not_shown"):
                twins, them = ("a twin", "it") if found["not_shown"] == 1 else ("twins", "them")
                lines += wrapped(f"({which} does not show {counted(found['not_shown'], 'issue')} in the inbox that the run would create {twins} from: coduck issue list -q with this filter lists {them})", WIDTH - 2, "  ", "   ")
        return lines

    def page(self, link: str) -> tuple[str, list[str]]:
        """Rule 929: the address on GitHub under See them first, and the rules of line 3 that select issues on
        GitHub and that it cannot say. For a repository the link of the plan is a search of its issues, and
        setup writes the words of that search anew, in what GitHub's search has for those rules: a label, one
        author, one milestone, the open ones, and an assignee, one or every one of several. A rule of both
        sides holds names of CoDuck, and the search names what each stands for on GitHub (`Setup.there_of`),
        as an issue there passes that rule: a label by every name it has there, of which the search takes any
        one, and a milestone and an assignee where they have one name there. A state that is not the open
        ones, a GitHub Project, a date, one of several milestones, assignees or authors, and a value of both
        sides that has no name on GitHub are not said, and the page of an issue and that of a GitHub Project
        say no rule at all."""
        config = self.config()
        both, there = config.both, config.github
        search = config.repo is not None
        words, unsaid = ["is:issue"], []

        def said(what: str, found: Sequence[str] | None) -> None:
            if search and found is not None:
                words.extend(found)
            else:
                unsaid.append(what)

        def groups(attribute: str, values: Sequence[str], every: bool, ours: bool) -> list[tuple[str, ...]]:
            """For each value that an issue on GitHub must hold, the names with any one of which it holds it."""
            names = [self.there_of(config, attribute, value) if ours else (value,) for value in values]
            return names if every else [tuple(dict.fromkeys(name for found in names for name in found))]

        for choice, ours in ((both.labels, True), (there.labels, False)):
            if choice is not None:
                said("a label", syncrun.label_words(config, choice, ours))
        if there.author is not None:
            said("an author", [f"author:{there.author[0]}"] if len(there.author) == 1 else None)
        for titles, ours in ((both.milestone, True), (there.milestone, False)):
            if titles is not None:
                said("a milestone", syncrun.milestone_words(config, titles, ours))
        if there.state is not None:
            said("a state", ["is:open"] if self.there_words(dict(self.remote.get("filters", {})))[1] else None)
        if both.state is not None:
            said("a state", None)
        for choice, ours in ((both.assignees, True), (there.assignees, False)):
            if choice is not None:
                found = groups("assignees", choice.values, choice.every, ours)
                said("an assignee", [f"assignee:{group[0]}" for group in found] if all(len(group) == 1 for group in found) else None)
        if both.projects is not None or there.projects is not None:
            said("a GitHub Project", None)
        if config.since is not None:
            said("a date", None)
        address = f"{link.partition('?')[0]}?{urllib.parse.urlencode({'q': ' '.join(words)})}" if search else link
        return address, list(dict.fromkeys(unsaid))

    def there_of(self, config: Config, attribute: str, name: str) -> tuple[str, ...]:
        """The values on GitHub that mean the same as a value that the filter of both sides names, as the
        attribute value mapping of the sync config counts them for an issue on GitHub
        (`syncplan.selected_on_github`): the value itself where the sync config does not sync the attribute,
        and none where the value has no counterpart there, or where the login of gh, which the reviewer's name
        stands for, cannot be read now."""
        if attribute not in config.fields:
            return (name,)
        try:
            me = syncrun.stands_for(config, syncrun.reviewer_of(config), self.login()) if attribute == "assignees" else None
        except Again:
            return ()
        return syncrun.there_of(config, attribute, name, me)

    def last_question(self) -> tuple[str, list[int]]:
        """Rule 929: the last question, whose capital is a no where the repository in which the sync creates issues
        is public: a yes, a no, the numbers of the lines to change, or the word file, which prints the sync
        config."""
        capital = "y/N" if self.public() else "Y/n"

        def taken(answer: str) -> tuple[str, list[int]]:
            word = answer.casefold() or capital.strip("yn/").casefold()
            if word in ("y", "yes"):
                return "yes", []
            if word in ("n", "no"):
                return "no", []
            if word == "file":
                return "file", []
            parts = word.split()
            if parts and all(part.isascii() and part.isdigit() and 1 <= int(part) <= 7 for part in parts):
                return "lines", list(dict.fromkeys(int(part) for part in parts))
            raise Again("Answer yes or no, the number of a line from 1 to 7, or file.")

        return self.question(f"Set it up? [{capital}]", taken)

    def agreed_to(self) -> bool:
        """Rules 806, 929 and 932: the summary and the last question, until a yes that the checks hold for, or a
        no. With -y the yes is given, a public repository included, where the checks refuse nothing. A yes while
        a refusal of the checks stands writes nothing: both sides are read again, and the summary is made anew.
        After a yes the checks of new run once more, on what both sides hold then: a refusal there goes back to
        the summary, with nothing written."""
        yes = bool(self.given.pop("yes", False))
        self.unasked = yes
        show = True
        while True:
            if show:
                self.summarized(yes)
            if yes and self.refused is None:
                answer, numbers = "yes", []
            else:
                answer, numbers = self.last_question()
            yes, show = False, answer != "file"
            if answer == "no":
                return False
            if answer == "file":
                self.form.shown(["", *(f"  {line}" if line else "" for line in toml_of(self.data()).splitlines()), ""])
            elif answer == "yes" and self.refused is not None:
                # Rule 930: what was in the way may be mended elsewhere by now, so a yes reads both sides again.
                self.forgotten()
                self.planned_for, self.catalog, self.read_locals = None, None, None
            elif answer == "lines":
                before = {at: text for at, _, text, _ in self.lines()}
                for at in numbers:
                    try:
                        self.opened(at)
                    except Left:
                        continue
                    except Again as again:
                        self.form.refusal(str(again))
                self.changed |= {at for at, _, text, _ in self.lines() if before[at] != text}
            elif self.confirmed():
                return True

    def named_anew(self) -> list[str]:
        """Rule 806: gives the product and the project that are made after the yes the names that are free now,
        and says of each that got another name than the one it had since it was picked what it is called now."""
        self.catalog = None
        said = []
        if self.new_product is not None:
            name = self.next_name("product", self.new_product)
            if self.root == "project":
                before, self.local_product = self.local_product, name
            else:
                before, self.local["product"] = self.local["product"], name
            said += [f"a product was made in CoDuck meanwhile, so the new product becomes {name}"] if name != before else []
        if self.new_project is not None:
            name = self.next_name("project", self.new_project)
            before, self.local["project"] = self.local["project"], name
            said += [f"a project was made in CoDuck meanwhile, so the new project becomes {name}"] if name != before else []
        return said

    def confirmed(self) -> bool:
        """Rule 806: the checks after the yes, before anything is made. A product and a project that are made
        after the yes take the names that are free then: where one changed since the summary, the sync config
        holds the new name, and setup goes back to the summary, which says so at line 2. Then the checks of new
        run, through a call of their own, so that GitHub is asked anew, each thing once: they find a repository
        that is out of reach or turned public since, which is one that the agreement of a registration is about
        (`public`), and a file that came to be at the path of the copy. A repository that turned public is
        refused with the number of the line that holds it: line 4 for the one in which the sync creates issues,
        and line 1 for the one whose issues are synced, where issues are picked on GitHub alone, and for another
        one in which the sync writes for a new issue of a project, as that of the issue above it
        (`Registration.open_to_all`). Where they refuse, setup forgets what it read, so that the summary is made
        anew from what both sides hold now."""
        renamed = self.named_anew()
        if renamed:
            self.notice = (LINE_OF["local"], joined(renamed))
            return False
        try:
            again = syncrun.registration(self.name, toml_of(self.data()).encode(), self.replaces, self.making(), syncgithub.Remembered())
            with syncrun.about("github" if again.open_to_all or again.config.select == "github" else "new"):
                if again.public and not self.public():
                    turned = again.repo if again.config.select == "github" else again.config.create_repo
                    raise common.Refused(again.open_to_all or f"{turned} is public now: anyone can read what a sync writes there")
            with syncrun.about("name"):
                if self.copy is not None and (self.copy.exists() or self.copy.is_symlink()):
                    raise common.Refused(f"{self.copy} is there now, and setup writes over no file")
        except common.Refused as refused:
            self.notice = (LINE_OF.get(refused.part), str(refused))
            self.forgotten()
            self.planned_for, self.catalog, self.read_locals = None, None, None
            for repo in list(self.seen):
                try:
                    self.seen[repo] = self.github.repository(repo)
                except (syncgithub.Refusal, syncgithub.Passing):
                    continue
            return False
        self.found = again
        return True

    # What each line opens.

    def opened(self, at: int) -> None:
        """Rule 929: the questions of one line, each with what the line holds as its default: the return key keeps
        a value, a typed value is written also where it says what holds without it, and none takes it out. What
        setup gave a new issue on GitHub without a question gives way to what the user says: it is out of the
        sync config while a line is asked, but for line 4, which asks for it, and is given anew after the line,
        where nothing is in its way then (`given_labels`)."""
        if at != 4 and "github" not in self.gets:
            self.remote.pop("create_with", None)
        try:
            {1: self.line_1, 2: self.line_2, 3: self.line_3, 4: self.line_4, 5: self.line_5, 6: self.line_6, 7: self.line_7}[at]()
        except (Left, Again):
            self.given_labels()
            raise
        self.given_labels()

    def line_1(self) -> None:
        """Line 1 opens the question for the side of GitHub again, and the return key keeps what it holds. Another
        kind of thing lands elsewhere in CoDuck, which is asked then; from this machine, where the files stay
        what they are, a repository makes them those of a product sync and a GitHub Project those of a project
        sync; and for a project of CoDuck whose twin field is empty, line 1 opens the list of where on GitHub it
        goes again, with its row for a new issue (`goes_to`)."""
        thing = self.thing
        assert thing is not None
        if self.way == "local" and self.root == "project" and self.store == "coduck":
            self.catalog = None
            if self.coduck().things["project"][self.local["project"]].value("twin") is None:
                if self.goes_to(self.local["project"], True):
                    self.replaces = None
                    self.takes_the_place(self.local["project"])
                    self.settled()
                return
        kinds, paste = ("issue", "repository", "project"), PASTE
        if self.way == "local":
            kinds = ("repository", "project") if self.store == "files" else ("repository",) if self.root == "product" else ("issue", "project")
            paste = f"Paste {joined([{'issue': 'an issue', 'repository': 'a repository', 'project': 'a GitHub Project'}[kind] for kind in kinds], 'or')}."

        def taken(answer: str) -> bool:
            if not answer:
                return False
            self.address(answer, kinds, paste)
            return True

        if not self.question(f"1 What do you want to sync? Paste its address on GitHub; Enter keeps {thing.address}.", taken):
            return
        now = self.thing
        assert now is not None
        self.replaces = None
        if self.way == "github" and (now.kind != thing.kind or self.new_project is not None):
            self.forget_local()
            self.lands()
        elif self.store == "files" and now.kind != thing.kind:
            self.root = ""
        self.settled()

    def forget_local(self) -> None:
        self.root, self.store, self.local, self.new_product, self.new_project, self.words, self.read_locals = "", "", {}, None, None, [], None

    def line_2(self) -> None:
        """Line 2 opens the list of where it lands again."""
        self.forget_local()
        self.catalog, self.replaces = None, None
        self.lands(True)
        self.settled()

    def rules_now(self) -> str:
        both, here, there = (dict(held.get("filters", {})) for held in (self.sync, self.local, self.remote))
        where = "CoDuck" if self.store == "coduck" else "the files"
        parts = [f"on both sides those {', '.join(rule_words(both, False))}"] if both else []
        parts += [f"on GitHub {self.only_there(there, False)}"] if there else []
        parts += [f"in {where} those {', '.join(rule_words(here, False))}"] if here else []
        parts += [f"none on one side alone that was last changed before {self.sync['since']}"] if "since" in self.sync else []
        return "; ".join(parts) or "every issue"

    def rules_offered(self) -> list[tuple[str, str]]:
        """Rule 929: the rules of line 3 that this version can write, each with the words of its row. For issues
        in CoDuck the rule of a project names both things it can be asked for: a project of CoDuck and a GitHub
        Project."""
        found = [(key, words) for key, words in RULES if key in ("open", "since") or key in syncconfig.BUILT or key == "author"]
        return [(key, IN_A_PROJECT if key == "projects" and self.store == "coduck" else words) for key, words in found]

    def line_3(self) -> None:
        """Line 3 opens on which side issues are picked for the sync, and then the rules for which issues are
        synced, one narrowing at a time, each written as one of the three filters by the side it is asked for: on
        both sides, on GitHub or in CoDuck."""
        self.side_picked()
        rules = self.rules_offered()
        while True:
            at = self.picked(f"Which issues? Now: {self.rules_now()}.", [("leave it so", ""), *((words, "") for _, words in rules)], 0)
            if at == 0:
                return
            self.rule(rules[at - 1][0])
            if not self.agreed("Another rule for which issues?", False):
                return

    def side_picked(self) -> None:
        """Rule 929: the first question of line 3, on which side issues are picked for the sync, which is written
        as `select`: on both sides, on GitHub alone, so that its issues come in and none goes out, or locally
        alone. The marked row is what holds, which the return key keeps; a row that the user names is written,
        also where it is the one that holds, on both sides too, and stays with another address. What each new
        issue gets follows the sides on which issues are then created, and a second sync config of the product
        that creates issues on GitHub as well is named."""
        thing = self.thing
        assert thing is not None
        ours = self.local.get(self.root) or self.local.get("glob")
        local = "in CoDuck alone: its issues" if self.store == "coduck" else "in the files alone: their issues"
        rows = [("on both sides", ""), (f"on GitHub alone: its issues come in, and none of {ours} goes out", ""), (f"{local} go out, and none of {thing.called} comes in", "")]
        at, named_it = self.named_row(f"3 {PICKED}", rows, PICKS.index(self.sync.get("select", PICKS[0])))
        if not named_it:
            return
        created = self.creating_on()[0]
        self.kept(self.sync, "select", PICKS[at])
        self.picked_side = True
        if not created and self.root == "product" and self.store == "coduck" and self.new_product is None:
            self.warned_of_two(self.local["product"])

    def in_use(self, attribute: str) -> Counter[str]:
        """The values of a sync attribute that the local issues hold, each with the number of its issues."""
        found: Counter[str] = Counter()
        for local in self.rooted(self.config()):
            held = (local.values or {}).get(attribute)
            found.update(sorted(syncvalues.set_form(held)) if isinstance(held, (frozenset, set)) else [] if held is None else [str(held)])
        return found

    def listed_in_use(self, attribute: str) -> list[str]:
        """The rows under a question for a value, of what each side holds: in CoDuck the values in use with the
        number of their issues, those of most issues first, and on GitHub the labels and the milestones of the
        repository, which are read when their line is opened."""
        thing = self.thing
        assert thing is not None
        rows = []
        held = self.in_use(attribute)
        order = sorted(held, key=lambda name: (-held[name], name))
        where = "in CoDuck" if self.store == "coduck" else "in files "
        if order:
            more = f", and {len(order) - SHOWN} more" if len(order) > SHOWN else ""
            rows.append(f"{where}  {', '.join(f'{name} ({held[name]})' for name in order[:SHOWN])}{more}")
        repo = self.status_repo()
        names: Sequence[str] = ()
        goes_on = False
        self.announce = f"Reading the {attribute if attribute == 'labels' else 'milestones'} of {repo}"
        try:
            if attribute == "labels":
                names, goes_on = self.read(f"the labels of {repo}", lambda: self.github.labels(repo))
            elif attribute == "milestone":
                names = list(self.read(f"the milestones of {repo}", lambda: self.github.milestones(repo)))
        finally:
            self.announce = None
        if names:
            more = ", and more" if goes_on else f", and {len(names) - SHOWN} more" if len(names) > SHOWN else ""
            rows.append(f"on GitHub  {', '.join(names[:SHOWN])}{more}")
        return [line for row in rows for line in wrapped(row, WIDTH, "    ", "               ")]

    def rule(self, key: str) -> None:
        """One rule for which issues are synced: its values, then the side it is asked for where it can be asked for
        more than one, and a line of how many issues in CoDuck pass it. The side comes first where it says what
        the values are: a state is a status on GitHub, and a project is a GitHub Project there and a project of
        CoDuck here, which is one that CoDuck holds."""
        thing = self.thing
        assert thing is not None
        if key == "open":
            self.rule_kept("github", "state", self.open_statuses(), False)
            self.form.result(f"on GitHub: of {thing.called} only the open ones come in")
            return
        if key == "since":

            def dated(answer: str) -> None:
                if answer:
                    self.kept(self.sync, "since", None if answer == "none" else answer)

            self.question(f"Changed since which date? As 2026-01-31; an issue that is on one side alone and was last changed before it is left out.{self.default_words(self.sync.get('since'))}", dated)
            return
        sides = {"labels": ("sync", "github", "local"), "milestone": ("sync", "github", "local"), "assignees": ("sync", "github", "local"), "state": ("sync", "github", "local"), "author": ("github",), "projects": ("github", "local") if self.store == "coduck" else ("github",)}[key]
        side = self.side_asked(sides) if key in ("state", "projects") and len(sides) > 1 else None
        ask = {
            "labels": "Which label?",
            "milestone": "Which milestone?",
            "assignees": "Assigned to whom?",
            "author": "Opened by whom on GitHub? Type a login.",
            "projects": "In which project in CoDuck?" if side == "local" else "In which GitHub Project? As orgs/NAME/projects/N.",
            "state": "Which state?" if side != "github" else "Which status on GitHub?",
        }[key]
        several = " With commas for several: an issue passes with any one of them" + (", or with every one where you start with all:" if key in CHOICES else ".")
        below = self.reread(lambda: self.listed_in_use(key)) if key in ("labels", "milestone", "assignees") else []
        if key == "state":
            names = self.reread(self.named_statuses) if side == "github" else list(syncvalues.STATES)
            below = wrapped(joined(names or [*syncrun.PLAINLY, *syncvalues.STATUSES], "or"), WIDTH, "    ", "    ")
        if key == "projects" and side == "local" and self.open_projects():
            below = wrapped(joined(self.open_projects(), "or"), WIDTH, "    ", "    ")

        def valued(answer: str) -> tuple[list[str], bool] | None:
            if not answer:
                raise Again("Type a value, or none to take the rule out.")
            if answer == "none":
                return None
            every = key in CHOICES and answer.casefold().startswith("all:")
            found = listed_values(answer[4:].strip() if every else answer)
            if key == "state" and side == "github":
                known = self.named_statuses() or [*syncrun.PLAINLY, *syncvalues.STATUSES]
                for value in found:
                    if value not in known:
                        raise Again(f'"{value}" is none of {joined(known)}.')
            if key == "projects" and side == "local":
                found = [issues.lookup(self.coduck(), "project", value) for value in found]
            if side is not None:
                self.rule_kept(side, key, found, every)
            else:
                held = {"sync": self.sync, "local": self.local, "github": self.remote}[sides[0]]
                before = dict(held)
                self.rule_kept(sides[0], key, found, every)
                held.clear()
                held.update(before)
            return found, every

        typed = self.question(f"{ask}{several}", valued, below)
        if typed is None:
            for one in sides:
                self.rule_kept(one, key, None, False)
            self.form.result(f"no rule for {key} any more")
            return
        found, every = typed
        if side is None:
            side = sides[0] if len(sides) == 1 else self.side_asked(sides, lambda one: self.rule_kept(one, key, found, every))
            if len(sides) == 1:
                self.rule_kept(side, key, found, every)
        self.rule_said(side, key)

    def side_names(self) -> dict[str, str]:
        thing = self.thing
        assert thing is not None
        local = self.local.get(self.root) or self.local.get("glob")
        where = "CoDuck" if self.store == "coduck" else "the files"
        return {"sync": "on both sides", "github": f"on GitHub: of {thing.called} only those come in", "local": f"in {where}: of {local} only those go out"}

    def side_asked(self, sides: Sequence[str], keep: Callable[[str], None] | None = None) -> str:
        """Where an issue must carry what a rule names: the side, which says which of the three filters the rule is
        written as. `keep` writes the rule for the side, and refuses a side that cannot hold it."""
        names = self.side_names()

        def check(at: int) -> None:
            if keep is not None:
                keep(sides[at])

        return sides[self.picked("Where must an issue carry it?", [(names[side], "") for side in sides], 0, check=check)]

    def rule_kept(self, side: str, key: str, values: Sequence[str] | None, every: bool) -> None:
        """Writes one rule into the filter of its side, or with no values takes it out; a filter that holds nothing
        is not written."""
        held = {"sync": self.sync, "local": self.local, "github": self.remote}[side]
        before = dict(held.get("filters", {}))
        filters = dict(before)
        if values is None:
            filters.pop(key, None)
        else:
            filters[key] = {"all" if every else "any": list(values)} if key in CHOICES else list(values)
        self.kept(held, "filters", filters or None)

    def rule_said(self, side: str, key: str) -> None:
        """Says what a rule does on the side it was written for: of the local issues how many pass it, and for
        GitHub that only those come in, whose number the summary counts."""
        thing = self.thing
        assert thing is not None
        config = self.config()
        one = {"sync": config.both, "local": config.local, "github": config.github}[side]
        alone = syncconfig.Filter(**{key: getattr(one, key)})
        raw = {"sync": self.sync, "local": self.local, "github": self.remote}[side]["filters"]
        words = ", ".join(rule_words({key: raw[key]}, side == "github"))
        where = "in CoDuck" if self.store == "coduck" else "in the files"
        found = self.rooted(config)
        passing = [local for local in found if local.values is not None and syncplan.passes(alone, local.values, local.boards, None, syncplan.plainly)]
        one_passes = len(passing) == 1
        listed = joined(list(raw[key]["all" if "all" in raw[key] else "any"]) if isinstance(raw[key], dict) else list(raw[key]), "and" if isinstance(raw[key], dict) and "all" in raw[key] else "or")
        does = f"{'carries' if one_passes else 'carry'} {listed}" if key == "labels" else f"{'is' if one_passes else 'are'} {words}"
        here = f"{number(len(passing)) if passing else 'none'} of the {counted(len(found), 'issue')}{'' if side == 'local' else f' {where}'} {does}" if found else ""
        if side == "github":
            self.form.result(f"on GitHub: of {thing.called} only those {words} come in")
        elif side == "local":
            self.form.result(f"{where}: {here}, and only those go out" if here else f"{where}: only those {words} go out")
        else:
            there = ", none on GitHub" if thing.kind == "repository" and not thing.total else ""
            self.form.result(f"on both sides: {here}{there}" if here else f"on both sides: only those {words}")

    def default_words(self, held: object) -> str:
        return "" if held is None else f" Enter keeps {held}; none takes it out."

    def line_4(self) -> None:
        """Line 4 opens where a new issue is created and what each gets, for each side on which the sync config
        creates issues: on GitHub the repository and the labels; locally, for a product in CoDuck, the product,
        for files the path of a new file, and the labels. Where issues are picked on GitHub alone and the sync
        creates the issue of a project there, that issue is the one new issue on GitHub, whose repository line 1
        holds, so line 4 asks for its labels alone. For the files of a project sync it asks for the folder that
        a file moves to when its issue leaves the GitHub Project, whatever is created."""
        config = self.config()
        on_github, locally = self.creating_on()
        number = ["4 "]

        def first() -> str:
            return number.pop() if number else ""

        def repository(answer: str) -> None:
            if answer:
                self.kept(self.remote, "create_in", None if answer == "none" else self.another_repository(answer))
                self.repo_typed = answer != "none"

        if config.select != "github":
            self.question(f"{first()}In which repository is a new issue on GitHub created? Paste its address. [{config.create_repo}]", repository)
        if on_github:
            self.gets_asked(first(), "github", "issue on GitHub")
        if locally and self.store == "coduck" and self.root == "product":

            def product(answer: str) -> None:
                if answer:
                    self.kept(self.local, "create_in", None if answer == "none" else issues.lookup(self.coduck(), "product", answer))

            self.question(f"{first()}Which product does a new issue in CoDuck get? [{config.create_product}]", product)
        home = Path.home()

        def path(key: str) -> Callable[[str], None]:
            def taken(answer: str) -> None:
                if not answer:
                    return
                paths = {name: self.local[name] for name in ("glob", "create_in", "archive") if name in self.local} | {key: answer}
                syncconfig.new_files_are_selected(f"{self.root}.files", {name: syncconfig.expanded(one, home) for name, one in paths.items()})
                self.kept(self.local, key, answer)

            return taken

        if locally and self.store == "files":
            self.question(f"{first()}Where is the file of a new issue made? {NEW_FILE} [{self.local['create_in']}]", path("create_in"))
        if locally:
            self.gets_asked(first(), "local", "issue in CoDuck" if self.store == "coduck" else "file")
        if self.store == "files" and self.root == "project":
            self.question(f"{first()}Into which folder does a file move when its issue leaves the GitHub Project? [{self.local['archive']}]", path("archive"))

    def gets_asked(self, first: str, side: str, what: str) -> None:
        """Rule 929: what each new issue of a side gets, which is written as `create_with` of that side: a label,
        or several with commas. The return key keeps what holds, as a label of the address on GitHub, and none
        gives a new issue nothing."""
        held = self.remote if side == "github" else self.local
        now = list(held.get("create_with", {}).get("labels", ()))

        def taken(answer: str) -> None:
            if not answer:
                return
            labels = [] if answer == "none" else listed_values(answer)
            self.kept(held, "create_with", {"labels": labels} if labels else None)
            self.gets[side] = labels

        self.question(f"{first}{EACH_GETS.format(what=what)}{f' [{', '.join(now)}]' if now else ''}", taken)

    def line_5(self) -> None:
        """Line 5 opens what is kept equal: the values, those that are left out, for issues in CoDuck the relations
        between issues (rules 900 and 913), each status on GitHub that no state stands for, by default without
        one, and the other names of a value on GitHub, three questions for each. The first question names the
        values that the line names, and their number: the board of a project is none of them."""
        possible = [name for name in self.possible() if name != "projects"]
        built = [name for name in syncconfig.ATTRIBUTES if name in syncconfig.BUILT]

        def listed(key: str, known: Sequence[str], what: str) -> Callable[[str], None]:
            def taken(answer: str) -> None:
                if not answer:
                    return
                found = None if answer == "none" else listed_values(answer)
                for value in found or ():
                    if value not in known:
                        raise Again(f'"{value}" is no {what}: name any of {joined(known)}.')
                self.kept(self.sync, key, found)

            return taken

        fields = self.sync.get("fields")
        keeps = f"Enter keeps all {NUMBERS[len(possible)] if len(possible) < len(NUMBERS) else len(possible)}: {', '.join(possible)}." if fields is None else f"Enter keeps {', '.join(fields) or 'no value'}; none takes that choice out."
        self.question(f"5 Which values are kept equal? {keeps}", listed("fields", built, "value that a sync keeps equal"))
        out = self.sync.get("excluded_fields")
        self.question(f"Leave any of them out? With commas for several; {'Enter for none.' if out is None else f'Enter keeps {", ".join(out) or "none"} out, and none takes that choice out.'}", listed("excluded_fields", built, "value that a sync keeps equal"))
        if self.store == "coduck":
            relations = self.sync.get("relations")
            rows = [f"    {name:<10}  {words}" for name, words in RELATIONS]
            keeps = "Enter for none." if relations is None else f"Enter keeps {joined(relations) if relations else 'none'}; none takes that choice out."
            self.question(f"Keep relations between issues equal as well? One, or both with a comma; {keeps}", listed("relations", [name for name, _ in RELATIONS], "relation between issues"), rows)
        if "state" in self.config().fields:
            names = self.reread(self.named_statuses)
            ours = [*syncvalues.STATES, *self.words]
            for name in self.made_statuses():
                at = self.picked(f"The status {name} on GitHub stands for no state in CoDuck. Which state means the same?", [*((one, "") for one in ours), ("none: it stays without a state", "")], len(ours))
                if at < len(ours):
                    before = self.carried(names)
                    self.status_row(ours[at], name, names)
                    self.told(before, names)
        self.other_names()

    def other_names(self) -> None:
        """The rows of an attribute value mapping, asked for as another name on GitHub: the kind of value, its name
        in CoDuck and its name on GitHub. A row that the sync config cannot hold is not written."""
        kinds = [attribute for attribute in syncconfig.MAPPED if attribute in syncconfig.BUILT]
        held = sum(len(rows) for rows in self.sync.get("value_mappings", {}).values())
        named_kinds = joined([ONE_OF[kind] for kind in ("labels", "assignees", "milestone", "state") if kind in kinds], "or")

        def another(answer: str) -> str:
            if answer.casefold() not in ("", "y", "yes", "n", "no", "none"):
                raise Again("Answer yes or no.")
            return {"y": "yes", "yes": "yes", "none": "none"}.get(answer.casefold(), "no")

        holds = f" Setup holds {counted(held, 'such name')}, which none takes out." if held else ""
        has = self.question(f"Has a {named_kinds} another name on GitHub? [y/N]{holds}", another) if kinds else "no"
        if has == "none":
            self.sync.pop("value_mappings", None)
        while has == "yes":

            def kind_of(answer: str) -> str:
                found = next((kind for kind in kinds if answer.casefold() in (kind, ONE_OF[kind])), None)
                if found is None:
                    raise Again(f"Name one of {joined(kinds)}.")
                return found

            attribute = self.question(f"Which kind of value? One of {joined(kinds)}.", kind_of)
            local = self.question("Its name in CoDuck? With commas for several that mean the same; the first is the one written.", values_typed)
            github = self.question("Its name on GitHub? With commas for several that mean the same; the first is the one written.", values_typed)
            rows = self.sync.setdefault("value_mappings", {}).setdefault(attribute, [])
            rows.append({"local": local, "github": github})
            try:
                self.config()
            except syncconfig.Invalid as invalid:
                rows.pop()
                self.form.refusal(in_words(invalid))
            has = "yes" if self.agreed("Another name?", False) else "no"
        mappings = {attribute: rows for attribute, rows in self.sync.get("value_mappings", {}).items() if rows}
        self.sync.pop("value_mappings", None)
        if mappings:
            self.sync["value_mappings"] = mappings

    def line_6(self) -> None:
        """Line 6 opens the name, and a path for a copy of the sync config, which is written after the yes and
        never over a file."""

        def renamed(answer: str) -> None:
            if answer and answer != self.name:
                self.name, self.typed_name = self.free_name(answer), True

        self.question(f"6 Which name? [{self.name}]", renamed)

        def copied(answer: str) -> None:
            if not answer:
                return
            if answer == "none":
                self.copy = None
                return
            path = Path(os.path.abspath(Path(answer).expanduser()))
            if path.exists() or path.is_symlink():
                raise Again(f"{path} is there already, and setup writes over no file.")
            if not path.parent.is_dir():
                raise Again(f"The folder {path.parent} does not exist.")
            self.copy = path

        self.question(f"A copy of the sync config in a file? Type its path; {'Enter for none.' if self.copy is None else f'Enter keeps {self.copy}, and none takes it out.'}", copied)

    def line_7(self) -> None:
        """Line 7 opens the seconds between two requests to GitHub for changes, for CoDuck the login that the
        user's name stands for, and whether a text changed on both sides is merged or waits."""
        config = self.config()

        def seconds(answer: str) -> None:
            if not answer:
                return
            if answer != "none" and not (answer.isascii() and answer.isdigit() and int(answer) >= syncconfig.LEAST_POLL_INTERVAL):
                raise Again(f"Type a whole number of seconds, {syncconfig.LEAST_POLL_INTERVAL} or more.")
            self.kept(self.remote, "poll_interval", None if answer == "none" else int(answer))

        self.question(f"7 How many seconds pass between two requests to GitHub for changes? [{config.poll_interval}]", seconds)
        if self.store == "coduck":
            reviewer = common.screen_names().web

            def login(answer: str) -> None:
                if answer:
                    self.kept(self.remote, "username", None if answer == "none" else answer)

            self.question(f"Which login on GitHub is {reviewer or 'your name in CoDuck'}? [{config.username or f'{self.reread(self.login)}, the login of gh'}]", login)

        def merged(answer: str) -> None:
            if not answer:
                return
            if answer not in (*syncconfig.TEXT_MERGES, "none"):
                raise Again(f"Answer {joined(syncconfig.TEXT_MERGES, 'or')}.")
            self.kept(self.sync, "text_merge", None if answer == "none" else answer)

        self.question(f"A text changed on both sides that merges by lines: auto writes the merge, confirm waits for you. [{config.text_merge}]", merged)

    # What follows the yes.

    def left(self) -> str:
        """Rule 927: what setup made by the time it stopped after the yes, and the command that finishes: the first
        sync run once the sync config is saved, and else setup again, with the address and its labels as they
        were given, with the project that was made, or the product where no project was, and with the name that
        the user gave the sync config."""
        if self.saved:
            return f"setup {joined(self.made)}, and coduck gh sync run {self.name} makes the first sync run"
        if not self.made:
            return "nothing was written, so run this command again"
        thing = self.thing
        assert thing is not None
        where = ["-i", self.made_as["project"]] if "project" in self.made_as else ["-p", self.made_as["product"]]
        name = ["-a", self.name] if self.typed_name else []
        return f"setup {joined(self.made)} and saved no sync config, and coduck gh sync setup {' '.join(map(shlex.quote, [*thing.typed, *where, *name]))} sets it up with what was created"

    def make(self) -> None:
        """Rules 806 and 880: after the yes, once the checks held again: the product that the user asked for, made
        as coduck product new makes one, with its title alone; the project, made as coduck project new makes one,
        for an issue with the title of that issue, its text as the brief and its state; then the sync config, saved
        by the one write of a registration; then the copy that was asked for, which is written over no file."""
        thing, found = self.thing, self.found
        assert thing is not None and found is not None
        by = state.writer(self.caller)
        if self.new_product is not None:
            name = self.local_product if self.root == "project" else self.local["product"]
            made = state.write(by, issues.create_product_change(self.new_product, "", name=name))
            self.made_as["product"] = made["name"]
            self.made.append(f"created the product {made['name']}")
            self.form.result(self.made[-1])
        if self.new_project is not None:
            made = state.write(by, issues.create_project_change(self.local_product, self.new_project, "", name=self.local["project"]))
            short = f"#{thing.address.rpartition('#')[2]}" if thing.kind == "issue" else "the GitHub Project"
            after = [issues.set_text_change("project", made["name"], thing.text, headed=True)] if thing.text and thing.kind == "issue" else []
            after += [issues.set_value_change("project", made["name"], "state", issues.PROJECT_STATES[1])] if thing.closed and thing.kind == "issue" else []
            self.made_as["project"] = made["name"]
            self.made.append(f"created the project {made['name']}")
            if after:
                state.write_many(by, after)
            what = "the title and the text" if thing.text and thing.kind == "issue" else "the title"
            self.form.result(f"{self.made[-1]}, with {what} of {short}{f', and closed as {short} is' if thing.closed and thing.kind == 'issue' else ''}")
        with synccommands.writing("the sync config is not saved"):
            syncrun.kept(found, io.StringIO())
        self.saved = True
        self.made.append(f"saved the sync config {self.name}")
        self.form.result(self.made[-1] + (f", in the place of {self.replaces}, which is retired" if self.replaces else ""))
        if self.copy is not None:
            try:
                with open(self.copy, "xb") as written:
                    written.write(found.raw)
                self.form.result(f"wrote a copy to {self.copy}")
            except OSError as error:
                self.form.warning(f"No copy was written to {self.copy}: {error.strerror or error}. coduck gh sync show {self.name} prints the sync config.")

    def from_here(self, ran: bool) -> None:
        """Rule 927: the commands that come next, the one that the user needs first on top, each with what it
        does beside it; where such a line would pass `WIDE` columns, as with a long name, the words of every
        command stand on the line below it, indented."""
        name = self.name
        run, watch = f"coduck gh sync run {name}", f"coduck gh sync watch {name}"
        if ran:
            rows = [(watch, "keeps both sides equal while it runs"), (run, "one sync run, when you want one")]
        else:
            rows = [(run, "the first sync run: shows its plan"), (watch, "after that, keeps both sides equal")]
        rows = [row for row in rows if self.store == "coduck" or row[0] == run]
        width = max(len(command) for command, _ in rows)
        lines = [f"    {command.ljust(width)}   {words}" for command, words in rows]
        if max(map(len, lines)) > WIDE:
            lines = [line for command, words in rows for line in (f"    {command}", f"      {words}")]
        self.form.shown(["", "  From here:", *lines])

    def first_run(self) -> int:
        """Rule 927: the offer of the first sync run, whose capital is a yes where it creates nothing on GitHub and
        a no where it does, so that the return key never creates an issue there; with -y it is not offered. The
        run is the sync run of coduck gh sync run NAME -y, with the agreement recorded as that command records it.
        Where it left nothing to settle, setup says in one line what it created; where it failed or left open
        items, it prints the report of the run, which the form breaks where a terminal would cut a line
        (`Plain.report`), and ends with its exit status."""
        if self.unasked:
            self.from_here(False)
            return 0
        self.form.said(self.creating(False))
        found = self.creates()
        try:
            runs = self.agreed("Run it now?", found is not None and found[1] == 0)
        except Unread:
            runs = False
        if not runs:
            self.form.said("Not run: no issue is synced yet.")
            self.from_here(False)
            return 0
        self.form.progress(f"Running the first sync run of {self.name}")
        out = io.StringIO()
        status = syncrun.run(self.name, syncrun.Asked("yes"), True, out)
        report = json.loads(out.getvalue())
        if status != 0:
            self.form.report(syncplan.report_lines(report, syncrun.status_names()))
            return status
        self.form.result(self.created(report))
        self.from_here(True)
        return 0

    def created(self, report: Mapping[str, Any]) -> str:
        """What the first sync run created, in one line: how many issues on each side, where, and what each got
        (`create_with`); and where it created the issue of the project, that issue by its address, with the
        issue above it and the number of its sub-issues."""
        thing = self.thing
        assert thing is not None
        config = self.config()
        local, github = len(report["created"]["local"]), len(report["created"]["github"])
        made = next((str(one["github"]) for one in report["created"]["github"] if syncplan.is_project(str(one["local"]))), None)
        if made is not None and not local:
            return f'created {made} "{self.form.cut(thing.title)}"{thing.above}' + (f", and {counted(github - 1, 'sub-issue')} of it" if github > 1 else "")
        where = f"in {config.product}" if self.root == "product" and self.store == "coduck" else f"on the board of {config.project}" if self.store == "coduck" else f"as files of {self.local['glob']}"
        here, there = (f", each with the label{'s' if len(labels) > 1 else ''} {joined(list(labels))}" if labels else "" for labels in (config.create_with["local"], config.create_with["github"]))
        parts = [f"{counted(local, 'issue')} {'in CoDuck, ' if self.store == 'coduck' else ''}{where}{here}"] if local else []
        parts += [f"{counted(github, 'issue') if not local else number(github)} on GitHub, in {config.create_repo}{there}"] if github else []
        return f"created {', and '.join(parts)}" if parts else "the first sync run created no issue: both sides were equal already"

    def run(self) -> int:
        """Rules 805, 806, 918 and 927: what the form opens with, the questions, the summary and what follows the
        yes. A no at the last question ends setup with 0 and the line that nothing was written, and so does a
        question that nobody can read. An interrupt and the end of the input end it with 1 and one line, which
        the form lets start at the start of a line: before the yes that nothing was written, after it what was
        made and the command that finishes."""
        try:
            self.form.opened()
            self.start()
            if not self.agreed_to():
                self.form.said(NOTHING)
                return 0
        except Unread:
            self.form.said(NOTHING)
            return 0
        except (EOFError, KeyboardInterrupt):
            self.form.left()
            raise common.Refused(STOPPED) from None
        except Again as again:
            raise common.Refused(f"{again} Nothing was written.") from None
        try:
            self.make()
            return self.first_run()
        except (EOFError, KeyboardInterrupt):
            self.form.left()
            raise common.Refused(f"gh sync setup was stopped after your yes: {self.left()}") from None
        except common.Refused as refused:
            raise common.Refused(f"{refused}; {self.left()}") from None


def arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Set up a sync between GitHub and CoDuck by a few questions. Paste the address of an issue, which becomes a project with its sub-issues as the board, "
        "of a repository, whose issues go to a product, or of a GitHub Project, and say where it lands in CoDuck. "
        "A summary of seven numbered lines shows what would be set up and what the first sync run would create: a number changes that line, and file prints the sync config. "
        "Nothing is written before your yes. Example: coduck gh sync setup acme/work#128 -p 2-python-client. "
        "An argument answers its question, and what is left is asked; input that is no terminal is read line by line. It needs gh on the PATH."
    )
    where = sub.add_mutually_exclusive_group()
    where.add_argument("-p", dest="product", metavar="PRODUCT", help="the product in CoDuck: the one that the issues of a repository go to, or the one that a new project for an issue is about")
    where.add_argument("-t", dest="title", metavar="TITLE", help="the title of a new product, which is made after the yes")
    where.add_argument("-i", dest="project", metavar="PROJECT", help="a project in CoDuck that exists: for an issue, for a GitHub Project, or with -u for a new issue that the sync creates from it")
    where.add_argument("-f", dest="folder", metavar="FOLDER", help="a folder of Markdown files, outside CoDuck, or a pattern of their paths")
    sub.add_argument("-u", dest="under", metavar="ISSUE", help="with -i and no ADDRESS: the issue under which the sync creates a new issue from that project, which has none on GitHub yet; not taken beside -p, -t or -f")
    sub.add_argument("-a", dest="name", metavar="NAME", help="the name of the sync config: a to z, digits and single hyphens, at most 40 characters")
    sub.add_argument("-y", dest="yes", action="store_true", help="the yes to the summary, also for a public repository; no first sync run is offered then")
    sub.add_argument("address", nargs="?", metavar="ADDRESS", help="what to sync: an issue as OWNER/NAME#N, a repository as OWNER/NAME, a GitHub Project as orgs/NAME/projects/N, or the address of the page of one")
    sub.add_argument("labels", nargs="*", metavar="label:NAME", help="after a repository: only its issues that carry the label NAME")


def command(args: argparse.Namespace) -> int:
    """Rules 805 to 809 and 927 to 937: coduck gh sync setup, in the form that its terminal can show, whose line
    of progress has gone however setup ends."""
    address = " ".join(shlex.quote(word) for word in ([args.address] if args.address else []) + list(args.labels))
    given = {"address": address, "product": args.product, "title": args.title, "project": args.project, "folder": args.folder, "under": args.under, "name": args.name, "yes": args.yes}
    form = chosen()
    try:
        return Setup(given, args.caller, form).run()
    finally:
        form.still()
