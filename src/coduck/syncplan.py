"""The plan of a sync run of the GitHub sync, rules 655 to 669, as functions of values: the reading of the pairs
from the twin fields of the local issues and the pairs cache, the sets that follow from the two sync sets of a sync
config, the steps of a sync run and their order, the cap on creates, what finishing an open step of the sync log
does, the membership of the project of a project sync, the parent of each pair of a sync config that syncs the
children of an issue, the issues that block each pair of one that syncs `blocked-by`, the sets of comments of a
mirrored thread, and the JSON of a plan, of the report of a sync run
and of the open items. It is pure, rule 582: it reads no file, no clock and no
database, and of CoDuck's modules it imports common, without its names that run git or read outside, model, tasks,
syncconfig and syncvalues alone. The sync run that reads both sides builds its inputs, the time among them, and
acts on its answers.

A plan is a function of its World alone (`plan`): the local issues of one local issue store, the issues on GitHub
that a look read, the pairs of that store in the pairs cache, the attribute value mappings of each repository, the
choices of the user, the failures that stay and what the open steps of other sync configs name. What it holds:

- The pairs (`read_pairs`, a `Reading`, and `read_world` for a World, whose twins may have moved). A sync run
  reads, judges and writes its own local issue store alone (rule 655). The twin field is the truth (rule 657): a
  local issue and an issue on GitHub are a pair exactly when the field of the local issue names the issue on
  GitHub, and the pairs cache makes no pair and keeps none that no field names, but for a file that is there and
  is no issue file. Two or more local issues that name one twin are in no set, with that twin, and each is an open
  item (rule 656): a twin is one issue on GitHub, whether a field names it by the address it had or by the one it
  moved to, and a file whose pair the pairs cache keeps names the twin of that pair. Nothing of the pairs cache
  changes for a pair that holds such a twin with a local issue that names it or that is not there, and every other
  pair that no field names is dropped, so that the pairs cache never holds a local issue or a twin in two pairs. A
  file that was renamed keeps its pair and its sync base (rule 658). The pair of a local issue that is gone is
  dropped, and its twin gets a new local issue while it is in the sync set (rule 659). An emptied twin field leaves
  two issues without a counterpart, and each gets a new one where it is in a sync set (rule 660). A pair the sync
  has not seen is taken without a sync base, so that every sync attribute in which its issues differ is a conflict
  (rule 661).
- The sets (`sets`, a `Sets`). The two sync sets hold the issues of each side that pass the filter of both sides and
  the filter of their own side (rule 667): the filter of both sides is written with local values and is translated
  for GitHub through the attribute value mappings, the GitHub filter is compared with the values an issue read on
  GitHub holds, so the World holds its `state` as ids of issue statuses or words of `syncvalues.PLAIN`, and where
  the local filter of a sync config for CoDuck names no state, an issue in `inbox` or `proposed` is not in the sync
  set (rule 664). Every filter names a label and a login, of an assignee or of the author of an issue, without
  regard to case, as the merge compares them (rules 810 and 811), and every other value as it is written. A pair
  is merged where one of its two issues is in a sync set, whatever product the local issue has and whatever
  repository its twin is in (rule 663). Only a local issue whose twin field is empty gets a twin,
  and only an issue on GitHub that no local issue of the store names, and that is not the twin of a file there that
  is no issue file, gets a local issue (rule 662). An issue without a counterpart that was last changed before
  `since` gets none (rule 665). Sync configs have no order: each is planned by itself, and once a sync run of one
  created a counterpart, the next finds a pair (rule 666). An issue that an open step of another sync config names
  gets no create (rule 669). Rule 939: `select` of the sync config says on which side issues are selected. On the
  side that selects nothing, the local side with `github` and the side of GitHub with `local`, the sync set holds
  only issues that have a counterpart, so no issue of that side gets one, while every pair is merged as with
  `both`; the issues of that side that pass the filters and have no counterpart are not selected
  (`Sets.unselected`), which a plan counts and nothing else reads.
- The steps, in the order a sync run takes them (rule 668): the edits of the pairs cache, `drop`, `renamed` and
  `found`; the creates on GitHub, `create-github`, in the order of the local keys, as many as the World allows; the
  creates of local issues, `create-local`, in the order of the addresses; then pair by pair, in the order of the
  local keys, `follow` where the twin moved, the writes to GitHub, `write-github`, and the local ones,
  `write-local`, each sync attribute by sync attribute in the order of `syncconfig.ATTRIBUTES`; then the steps of
  the project of a project sync, `put-in`, `take-out` and `move`, pair by pair in the order of the local keys; then
  those of the parent of a pair, `unlink`, `link`, `remove-child` and `add-child`; then those of what blocks a pair,
  `block`, `unblock`, `add-blocker` and `remove-blocker`; and last those of the comments.
- The membership of the project of a project sync (`membership`, rules 765 to 770). Whether an issue is in the
  project is the sync attribute `projects` of its pair, for the one project of the sync config: a local issue is in
  where it stands on the board of the project in CoDuck, or for files where its path is under the pattern and not
  in the archive, and its twin is in where it is an item of the GitHub Project. It is merged as every sync
  attribute is, each side against its own half of the sync base, so that what one side changed reaches the other;
  a pair whose sync base says nothing of it, with one issue in and the other out, is put in on the side that is
  out. A product sync has no such step, and neither has a project sync that leaves `projects` out of what it syncs.
  The side of GitHub of a project sync is a GitHub Project or a parent issue (rule 873), and the two are one here:
  a twin is in where the name of that side, `Config.github_root`, stands among its `projects`, which for a parent
  issue the look gives each of its direct sub-issues. A pair that was in on both sides is merged so also where it
  is in no sync set, as far as the World holds its twin (rule 881).
- The parent of a pair (`kinship`, rules 901 to 909). A sync config that syncs the children of an issue,
  `relations = ["children"]`, merges one more sync attribute for each of its pairs, `parent`: which issue the pair
  is a part of. Locally that is the issue whose list of children names the local issue, among the local issues
  that the sync config pairs, and where several do, the one whose twin is the parent on GitHub, or else the one
  that the sync base holds, or else the first by the order of names; on GitHub it is the parent of the twin where
  that parent is the twin of a pair, and none for any other, which is outside. It is merged as every sync
  attribute is, against a sync base that the pairs cache keeps for the sync config (`parent_key`); a pair with no
  such sync base whose one side holds a parent and the other none gets the relation on the side that lacks it. A
  relation never brings an issue into a sync set. A pair in no sync set whose local issue the plan takes off the
  board of a project is merged in that plan too, the last that reads its two issues (`kin_pairs`). A link that the
  look knows GitHub will not take, since the twin is a sub-issue of an issue outside the pairs, is no step: it is
  an open item, the failure that a sync run would make, with its words (`Plan.answers`).
- What blocks a pair (`blocking`, rules 913 to 917). A sync config that names `blocked-by` among its `relations`
  merges one more sync attribute for each of its pairs, `blocked-by`: the set of issues that block the pair, among
  the issues that the sync config pairs. Locally those are the issues that the field `blocked-by` of the local
  issue names, and on GitHub the issues that block the twin; a member of the one equals a member of the other
  where they are the two issues of one pair, and a blocker that is no pair is in neither value. It is merged as a
  set is (`syncvalues.merged_set`), with the pairs in the place of an attribute value mapping, against a sync base
  that the pairs cache keeps for the sync config (`blocked_key`); a pair with no such sync base gets the union of
  the two sides. Nothing of it is a conflict. The sync base keeps a blocker that is no pair of a look, for which
  nothing is merged in that look, and takes what the two sides agree on before any step (`Blocked.base`). A step
  that failed for good is a failure of its one blocker, which is left out of the merge while it stays
  (`Refused`), and the other blockers of its pair are merged.
- The pair of the project (rules 876 to 880). In a project sync with a parent issue, the project itself and the
  parent issue are a pair, merged as every pair is: the World holds the project as a local issue under the key
  `project:NAME` (`project_key`), with the parent issue as its twin and its title, its brief and whether it is open
  as `title`, `text` and `state`, and the parent issue with the same three. That pair is always merged, whatever the
  filters say, by no attribute value mapping; it is in no sync set, gets no create, and has no step of the project
  and none of the comments. `pair-project` is the step that writes what the sync config names on GitHub into the
  twin field of the project, where the World says that the field is empty (`World.record`). The issue that a
  project is paired with is taken for every other sync config of the store too (`World.projects`): it is in none
  of their sets, gets no local issue, and a local issue that names it is named twice with the project.
- A parent issue to create (`parent_steps`, rules 940 to 944). A sync config can name, in the place of a parent
  issue, one that the sync creates, and its parent issue is then the issue that the twin field of its project
  names: the World holds the sync config with that issue as `parent`, and everything above holds for it. While the
  field names no issue (`awaits_parent`), the sync config is rooted in nothing on GitHub: the World holds the
  project with no twin, no issue on GitHub is in its sync set, and no step of the project is planned. The plan
  then holds, as the first of its creates, `create-github` for the pair of the project, where the sync config
  names an issue to create it under the `link` of that pair after it, and then the creates of the board, which a
  sync run links under the new issue. Once the field names the issue, the link that was not made is the one step
  of this kind (`awaits_link`).
- The open items, each a dict of `kind`, `local`, `github`, `attribute` and `since`, which is None here: a
  `conflict`, a merged text that `waits`, a `failure` that stays, a twin that is `gone`, a paired file that is a
  `not-issue-file`, and a twin that is `named-twice`.

What a step holds, by its word: `drop` the local issue and the twin of the pair, with why in `after`, `unpaired` or
`gone`; `renamed` the file by its new path and its twin, with the path it had in `before` and the new one in
`after`; `found` the local issue and its twin; `pair-project` the project by its key and, as its twin, what the sync config
names on GitHub, with `twin` in the place of a sync attribute, none in `before` and that name in `after`;
`create-github` the local issue, and in `where` the repository of the
new twin; `create-local` the issue on GitHub, and in `where` the product of the new local issue, or for files the
path of the sync config with its `{number}` and `{slug}`, which the sync run fills in; `follow` the local issue, with
the address its twin field names in `github` and in `before` and the address the twin moved to in `after`;
`write-github` and `write-local` the local issue, the twin at the address it has now, the sync attribute, in `before`
the value of the side written in its compared form, in `after` the value to write, and in `base` the sync base once
the writes read back as sent; `put-in` and `take-out` the local issue, its twin, the sync attribute `projects`,
whether the side written is in the project in `before` and whether it is to be in `after`, and in `where` the
project that changes, the GitHub Project as the sync config names it or the project in CoDuck; `move` the same for a
file, with the path it is moved to in `where`, which for a file that the pairs cache holds no path of is the path of
the sync config with its `{number}` and `{slug}`, which the sync run fills in as for a new file; `link` and `unlink`
the local issue, its twin, the sync attribute `parent`, the parent that the twin has in `before` and the one it is to
have in `after`, each an issue on GitHub by its address or none, and in `where` the issue it is linked under or
unlinked from, and the `link` of a parent issue that the sync creates the same for the pair of the project, with no
twin while the plan creates that issue; `add-child` and `remove-child` the same for the local issue, each parent a
local issue by its key;
`block` and `unblock` the local issue, its twin, the sync attribute `blocked-by`, the one blocker that the step adds
in `after` or the one that it removes in `before`, an issue on GitHub by its address, that blocker in `where`, and
in `base` the two issues of the blocker, its local issue and its twin, which the sync base of the pair gains or
loses with the step; `add-blocker` and `remove-blocker` the same for the local issue, the blocker a local issue by
its key. A
create holds no
values: the sync run takes them from the side it reads just before it creates. The steps of the comments, rules 792
to 800, hold the local issue, the twin at the address it has now and the sync attribute `comments`, and no text:
`post` the id of the message to post in `before`, `receive` the address of the comment to bring in in `before`, and
`edit-message` the id of the message in `before` and the address of its comment in `after`."""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from coduck import common, syncconfig, syncvalues
from coduck.syncconfig import (
    ATTRIBUTES,
    BLOCKED_BY,
    PART_OF,
    Choice,
    Config,
    Filter,
    Row,
)
from coduck.syncvalues import Base, Merged, Merger, Taken, ValueMap

DIGITS = re.compile(r"(\d+)")
# The end of the address of a comment on GitHub, which holds the number of the comment.
COMMENT_NUMBER = re.compile(r"#issuecomment-(\d+)\Z")
# The sync attributes that hold one value on each side, in which a pair is merged.
VALUED = tuple(attribute for attribute in ATTRIBUTES if attribute not in ("projects", "comments"))
# CoDuck means these two as the states of an issue that its user has not taken on yet.
NOT_TAKEN_ON = ("inbox", "proposed")
# The outcomes of a merge that write nothing and wait for the user, each the kind of its open item.
OPEN = ("conflict", "waits")
# The outcomes of a merge that write to GitHub, and those that write locally. The value written can be None, as a
# milestone taken away.
TO_GITHUB, TO_LOCAL = ("push", "merged"), ("pull", "merged")
# The steps that put an issue into the project of a project sync or take it out, on either side.
MEMBERSHIP = ("put-in", "take-out", "move")
# Rule 905: the steps that carry the parent of a pair to the other side, in the order a sync run takes those of one
# pair: on GitHub the twin is unlinked from the parent it has and linked under another, and locally the issue is
# taken out of one list of children and added to another.
KIN = ("unlink", "link", "remove-child", "add-child")
# Rule 905: those of them that write to GitHub.
KIN_ON_GITHUB = ("unlink", "link")
# Rule 916: the steps that carry what blocks a pair to the other side, each of one blocker, in the order a sync run
# takes those of one pair: on GitHub the twin gets a blocker or loses one, and locally the issue does.
BLOCKING = ("block", "unblock", "add-blocker", "remove-blocker")
# Rule 916: those of them that write to GitHub.
BLOCKING_ON_GITHUB = ("block", "unblock")
# Rule 879: what the key of the pair of a project starts with, before the full name of the project. No name of an
# issue and no path of a file holds a colon there, so the key is apart from every issue.
PROJECT = "project:"
# Rule 876: the step that writes what a project sync names on GitHub into the twin field of its project.
RECORD = "pair-project"
# Rule 733: what the links of a plan hold beside the two links, each only for a sync config whose list at the local
# link can differ from what a sync run would create twins from. Where the filter of that link keeps issues that a
# sync run would not create: how many of them the list shows, and which issues a filter cannot leave out. Where the
# filters pass the state inbox, which the list leaves out: how many issues of the inbox a sync run would create a
# twin from.
LINK_CAVEATS = ("shown_too_many", "cannot_leave_out", "not_shown")


@dataclass(frozen=True)
class Local:
    """A local issue as its store gives it. `key` is its name in CoDuck or the absolute path of its file, `twin`
    its twin field as read, and `values` its sync attributes, None where it is no issue file or one CoDuck cannot
    read, with what is wrong in `problem`. `changed` is when it was last changed, in seconds since the epoch.
    Rule 901: `parents` holds the local issues whose list of children names it, by their keys in the order of names,
    for a sync config that syncs the children of an issue, and none for any other. Rule 914: `blockers` holds the
    issues that its field `blocked-by` names, by their keys in the order of that field, for a sync config that syncs
    what blocks an issue, and none for any other."""

    key: str
    twin: str | None
    values: Mapping[str, object] | None
    problem: str | None
    changed: float
    product: str | None
    boards: frozenset[str]
    archived: bool
    parents: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()


@dataclass(frozen=True)
class Remote:
    """An issue on GitHub as a look read it: its address, OWNER/NAME#N, and its sync attributes in the values of
    GitHub."""

    address: str
    values: Mapping[str, object]
    node_id: str
    author: str
    updated: str
    projects: frozenset[str]


@dataclass(frozen=True)
class Cached:
    """A pair as the pairs cache holds it: its local issue, its twin, its sync base by sync attribute, and for a
    file that a sync run moved into the archive the path it had before."""

    local: str
    twin: str
    base: Mapping[str, Base]
    archived_from: str | None


@dataclass(frozen=True)
class Message:
    """A message of a mirrored thread: its id, the text it has now, the address of its comment on GitHub, None while
    it holds none, the name it was written under, and its time."""

    id: str
    body: str
    comment: str | None
    author: str
    at: str


@dataclass(frozen=True)
class Thread:
    """The mirrored thread of an issue in CoDuck: its id and its messages, in the order of the thread."""

    id: str
    messages: tuple[Message, ...]


class Comment(Protocol):
    """A comment of an issue on GitHub as a plan reads one, which syncgithub.Comment is: its number, the address of
    its page, the login of its author, when it was made and last edited, as GitHub writes a time, and its text."""

    @property
    def id(self) -> int: ...

    @property
    def address(self) -> str: ...

    @property
    def author(self) -> str: ...

    @property
    def created(self) -> str: ...

    @property
    def updated(self) -> str: ...

    @property
    def body(self) -> str: ...


@dataclass(frozen=True)
class CommentSets:
    """The three sets of a mirrored thread and the comments of its twin, rules 792 to 797: the messages that hold
    the address of a comment, those that hold none, and the comments that no message holds the address of."""

    paired: tuple[Message, ...]
    to_post: tuple[Message, ...]
    to_bring_in: tuple[Comment, ...]


@dataclass(frozen=True)
class Reading:
    """The pairs of a local issue store, read from the twin fields of its issues set against the pairs cache: the
    twins that two or more local issues name, each by the address it has now, with those issues; the pairs the pairs
    cache knows; the files that were renamed, each from the path the pairs cache holds to the path it has now; the
    pairs no sync run has seen; and the pairs of the pairs cache whose local issue names its twin no more, whose
    local issue is gone, and whose local issue is there and is no issue file any more."""

    named_twice: Mapping[str, tuple[str, ...]]
    known: Mapping[str, Cached]
    renamed: Mapping[str, str]
    unseen: Mapping[str, str]
    unpaired: tuple[Cached, ...]
    gone: tuple[Cached, ...]
    broken: tuple[Cached, ...]


@dataclass(frozen=True)
class Sets:
    """The five sets of a sync config: its two sync sets, the issues on GitHub and the local issues that pass its
    filters; the local issues a sync run merges with their twins, each with its twin; the local issues that get a
    twin; and the issues on GitHub that get a local issue. Rule 939: beside them, `unselected` holds the issues
    that are not selected, in the order of their keys or addresses: for a sync config that selects on one side
    alone, the issues of the other side that pass the filters, have no counterpart and were last changed on or
    after `since`, local issues with `github` and issues on GitHub with `local`. They are in none of the five."""

    gh: frozenset[str]
    local: frozenset[str]
    paired: Mapping[str, str]
    missing_remote: tuple[str, ...]
    missing_local: tuple[str, ...]
    unselected: tuple[str, ...] = ()


@dataclass(frozen=True)
class Refused:
    """Rule 917: the failure of a step of one blocker of a pair, as it was kept: the address that the twin of the
    blocker had, whether the local issue was blocked by the blocker, and whether its twin was blocked by that twin.
    The two differed, and the failure stays while each is so still."""

    twin: str
    local: bool
    github: bool


@dataclass(frozen=True)
class World:
    """All that a plan is made from. `config` holds the state of its GitHub filter in the values an issue read on
    GitHub holds, the ids of issue statuses or the words of `syncvalues.PLAIN`, since a plan knows no issue status
    by its name; `remotes` holds the issues on GitHub by their addresses, a twin that moved under the address its
    twin field names; `maps` the attribute value mappings by repository and sync attribute; `taken` the choices of
    the user and `failed` the failures that stay, each by local issue and sync attribute, a twin that cannot be read
    under the attribute `twin`, with `gone` for one that was deleted and else GitHub's answer; `held` the locals and
    twins that an open step of another sync config names, and those of the creates and the posts of this one that
    are open; `creates_allowed` how many twins a sync run may still create. `threads` holds the mirrored thread of
    each local issue that has one, and `comments` the comments of each twin whose comments the look read, under the
    address its twin field names: a twin that it lacks was not read, which is another thing than a twin without
    comments. `comments_since` holds, for each twin whose comments the sync config read before, the update time of
    the twin at that read, as GitHub writes a time. `record` says that the twin field of the project of a project
    sync for CoDuck is empty, so that a sync run writes into it what the sync config names on GitHub (rule 876).
    `projects` holds each project of the store that is paired with an issue on GitHub and that the sync config does
    not pair itself, by the key of its pair (`project_key`), with that issue (rule 879): such an issue is taken, so
    the sync config gives it no local issue and counts it in no sync set. `parents` holds, for a sync config that
    syncs the children of an issue, the parent that the look read for the twin of each of its pairs, under the
    address the twin field names: the address of that parent, None for a twin that is a sub-issue of none (rule
    904), an issue that the look holds in the spelling by which it holds it, since a plan compares two addresses as
    they are written. A twin that it lacks was not asked about or could not be resolved, and its parent is not
    merged. `blockers` holds, for a sync config that syncs what blocks an issue, the issues that the look read as
    blocking the twin of each of its pairs, under the address the twin field names: their addresses, in the order
    GitHub gives them, each by the address under which the look holds that issue, which it knows by its node id
    (rule 915). A twin that it lacks was not asked about or could not be resolved: what blocks it is not merged,
    and it is no blocker of that look. `refused` holds the failures of `blocked-by` that the sync config keeps, by
    local issue and by the blocker of each, as they were kept (rule 917)."""

    config: Config
    name: str
    store: str
    locals: tuple[Local, ...]
    remotes: Mapping[str, Remote]
    cached: tuple[Cached, ...]
    maps: Mapping[str, Mapping[str, ValueMap]]
    taken: Mapping[tuple[str, str], Taken]
    failed: Mapping[tuple[str, str], str]
    held: frozenset[str]
    now: float
    creates_allowed: int
    merger: Merger
    threads: Mapping[str, Thread] = field(default_factory=dict)
    comments: Mapping[str, Sequence[Comment]] = field(default_factory=dict)
    comments_since: Mapping[str, str] = field(default_factory=dict)
    record: bool = False
    projects: Mapping[str, str] = field(default_factory=dict)
    parents: Mapping[str, str | None] = field(default_factory=dict)
    blockers: Mapping[str, Sequence[str]] = field(default_factory=dict)
    refused: Mapping[str, Mapping[str, Refused]] = field(default_factory=dict)


@dataclass(frozen=True)
class Step:
    """One step of a sync run: its word, the local issue and the twin it is about, the sync attribute it writes
    with the value before and after, where it creates, and the sync base it leaves."""

    step: str
    local: str | None
    github: str | None
    attribute: str | None
    before: object
    after: object
    where: str | None
    base: Base | None
    merged_text: str | None = None
    clashes: bool = False


@dataclass(frozen=True)
class Plan:
    """The plan of a sync run: what it was made from, the reading of the pairs, the sets, the steps in their order,
    the open items, how many creates on GitHub it leaves for a later sync run because the World allows no more, the
    files that are no issue files, and the local parents that the sync leaves alone (rule 903), each a dict of
    `local`, the child, `github`, its twin, and `parent`. Rule 905: `answers` holds the words of each failure among
    the open items that no sync run made yet and that a sync run of this plan would make, by local issue and sync
    attribute: that of a link which is not planned since the twin is a sub-issue of an issue outside the pairs.
    Rule 922: `refused` holds the blockers of each open item of `blocked-by`, by its local issue: those whose
    failure stays, each with `local` and `github`, in the order of their names. Rule 950: `parents` holds the
    parent that each open item of a failure of `parent` names, by its local issue, with `local` and `github`."""

    world: World
    reading: Reading
    sets: Sets
    steps: tuple[Step, ...]
    open_items: tuple[dict, ...]
    creates_left: int
    not_issue_files: tuple[dict, ...]
    local_parents: tuple[dict, ...] = ()
    answers: Mapping[tuple[str, str], str] = field(default_factory=dict)
    refused: Mapping[str, tuple[Mapping[str, str | None], ...]] = field(default_factory=dict)
    parents: Mapping[str, Mapping[str, str | None]] = field(default_factory=dict)


@dataclass(frozen=True)
class Pair:
    """A pair as a sync run merges it: the local issue, its twin as GitHub holds it now, and the sync base of each
    sync attribute, which a pair not seen has none of."""

    local: Local
    values: Mapping[str, object]
    remote: Remote
    base: Mapping[str, Base]


def order(key: str) -> tuple[tuple[str | int, ...], str]:
    """The place of a local key or of an address among others: a run of digits counts as its number, so that the
    issues of CoDuck come by their ids, and the issue 9 of a repository before its issue 10. Two keys that differ in
    the zeros before a number alone come by their text, so that no two keys share a place and the order of a plan
    never follows the order its World holds them in."""
    return tuple(int(part) if at % 2 else part for at, part in enumerate(DIGITS.split(key))), key


def repository(address: str) -> str:
    return address.rpartition("#")[0]


def project_key(name: str) -> str:
    """Rule 879: the local key of the pair of a project and the parent issue it is synced with: `project:` and the
    full name of the project."""
    return f"{PROJECT}{name}"


def is_project(key: str | None) -> bool:
    """Rule 879: whether a local key is that of the pair of a project."""
    return key is not None and key.startswith(PROJECT)


def own_project(config: Config, key: str) -> bool:
    """Rule 878: whether a local key is that of the pair of the project of the sync config with its parent issue,
    which a sync run of that sync config always merges. Rule 940: so is that of a sync config that creates its
    parent issue, also while its project names no issue yet (`Config.pairs_with_issue`)."""
    return config.pairs_with_issue and config.project is not None and key == project_key(config.project)


def awaits_parent(config: Config) -> bool:
    """Rule 941: whether a sync config creates its parent issue and has none yet, since the twin field of its
    project names no issue: its side of GitHub is rooted in nothing, so no issue on GitHub is in its sync set, no
    step of the project is planned, and the twins of the board are created only in a plan that creates the parent
    issue first."""
    return config.create_parent_in is not None and config.parent is None


def awaits_link(config: Config, name: str, pair: Cached | None) -> bool:
    """Rule 944: whether the parent issue that the sync config NAME created is still to be linked under the issue
    that the sync config names: it names one, and the pair of its project holds, under the name of the sync config
    (`parent_key`), that the issue has no parent on either side, as the create of the issue leaves it. A pair that
    holds nothing under that name is that of an issue which the sync did not create, and one that holds an issue
    there was linked: neither is linked, whatever parent the issue has now."""
    return config.create_parent_under is not None and pair is not None and pair.base.get(parent_key(name)) == Base(None, None)


def another_project(config: Config, key: str | None) -> bool:
    """Rule 879: whether a local key is that of the pair of a project which the sync config does not pair itself.
    Such a pair is another sync config's: its failures, its choices and what the user asked to try again for it are
    left to that one."""
    return is_project(key) and not own_project(config, str(key))


def place(world: World, twin: str) -> str:
    """The address an issue on GitHub has now. A twin that moved is read under the address its twin field names, and
    holds the address it moved to."""
    found = world.remotes.get(twin)
    return twin if found is None else found.address


def item(kind: str, local: str | None, github: str | None, attribute: str | None = None) -> dict:
    """An open item. The sync run fills in since when it waits."""
    return {"kind": kind, "local": local, "github": github, "attribute": attribute, "since": None}


def read_pairs(locals: Sequence[Local], cached: Sequence[Cached]) -> Reading:
    """Rules 656 to 661: the pairs of one local issue store, read from the twin fields of its local issues and set
    against its pairs of the pairs cache. The rows of the table of the design are tried in their order, and the first
    that fits holds. A twin that two or more local issues name is named twice, with every local issue that names it:
    by its twin field, or, for a local issue that is there, is no issue file and has no twin field that can be read,
    by the pair the pairs cache keeps for it. Nothing of the pairs cache changes for a pair that holds such a twin
    with a local issue that names it or that is not there. Every other field that names a twin is a pair: one the
    pairs cache knows, where it holds that same pair; a file renamed, where the pairs cache holds the twin with a
    file that is not at its path any more and holds no pair of the file that names it now; and else a pair not seen,
    which has no sync base. Every other pair of the pairs cache is dropped, where its local issue is there and names
    its twin no more or is not there at all, or kept, where its local issue is there, is no issue file and has no
    twin field that can be read. So no local issue and no twin stands in two pairs once the pairs cache dropped
    these and took the pairs not seen. A file is known by its absolute path and an issue in CoDuck by its name,
    which never changes, so only a file is ever renamed."""
    return read_where(locals, cached, {})


def read_world(world: World) -> Reading:
    """Rules 656 to 661: the pairs of the local issue store of a World, as `read_pairs` reads them, with each twin
    that moved known as the issue at the address it has now."""
    return read_where(world.locals, world.cached, {twin: remote.address for twin, remote in world.remotes.items() if remote.address != twin}, world.projects)


def no_field(local: Local | None) -> bool:
    """Whether a local issue is there, is no issue file and has no twin field that can be read: the local issue of
    a pair that the pairs cache keeps."""
    return local is not None and local.values is None and local.twin is None


def read_where(locals: Sequence[Local], cached: Sequence[Cached], now: Mapping[str, str], projects: Mapping[str, str] | None = None) -> Reading:
    """The reading of `read_pairs`, where `now` holds the address each twin that moved has now, by the address a
    twin field names. Rule 656: a twin is one issue on GitHub, so local issues that name it by the address it had
    and by the one it moved to name one twin, which the reading names by the address it has now. Rule 879:
    `projects` holds the projects of the store that another sync config pairs, each with the issue it is paired
    with (`World.projects`). A local issue whose twin field names such an issue names the twin of that project,
    and the two are named twice, so that the pairs cache gets no second pair of that twin."""
    there = {local.key: local for local in locals}
    fields = [(local.key, local.twin) for local in locals if local.twin is not None]
    naming: dict[str, list[str]] = {}
    for key, twin in (*fields, *((pair.local, pair.twin) for pair in cached if no_field(there.get(pair.local)))):
        naming.setdefault(now.get(twin, twin), []).append(key)
    for key, twin in (projects or {}).items():
        if now.get(twin, twin) in naming:
            naming[now.get(twin, twin)].append(key)
    named_twice = {twin: tuple(sorted(naming[twin], key=order)) for twin in sorted(naming, key=order) if len(naming[twin]) > 1}
    twice = {key for keys in named_twice.values() for key in keys}
    by_local = {pair.local: pair for pair in cached}
    by_twin = {pair.twin: pair for pair in cached}
    known: dict[str, Cached] = {}
    renamed: dict[str, str] = {}
    unseen: dict[str, str] = {}
    for key, twin in sorted(fields, key=lambda field: order(field[0])):
        if key in twice:
            continue
        pair, held = by_local.get(key), by_twin.get(twin)
        if pair is not None and pair.twin == twin:
            known[key] = pair
        elif Path(key).is_absolute() and held is not None and held.local not in there and pair is None:
            renamed[held.local] = key
        else:
            unseen[key] = twin
    unpaired: list[Cached] = []
    gone: list[Cached] = []
    broken: list[Cached] = []
    for pair in sorted(cached, key=lambda pair: order(pair.local)):
        if pair.local in known or pair.local in renamed:
            continue
        local, names = there.get(pair.local), named_twice.get(now.get(pair.twin, pair.twin))
        if no_field(local):
            broken.append(pair)
        elif names is not None and (local is None or pair.local in names):
            continue
        elif local is None:
            gone.append(pair)
        else:
            unpaired.append(pair)
    return Reading(named_twice, known, {old: renamed[old] for old in sorted(renamed, key=order)}, unseen, tuple(unpaired), tuple(gone), tuple(broken))


def chosen(choice: Choice | None, holds: Callable[[str], bool]) -> bool:
    """Whether an issue passes a filter on a set of its values: it holds every value the filter names, or at least
    one of them."""
    if choice is None:
        return True
    return all(map(holds, choice.values)) if choice.every else any(map(holds, choice.values))


def passes(found: Filter, values: Mapping[str, object], projects: AbstractSet[str], author: str | None, same: Callable[[str, str, object], bool]) -> bool:
    """Rule 667: whether an issue with these values passes a filter. `same` says whether a value the filter names
    for a sync attribute is a value the issue holds. The author of an issue is a login, which is compared without
    regard to case (rule 811)."""

    def holds(attribute: str) -> Callable[[str], bool]:
        held = values.get(attribute)
        among = held if isinstance(held, AbstractSet) else () if held is None else (held,)
        return lambda wanted: any(same(attribute, wanted, value) for value in among)

    return (
        (found.state is None or any(map(holds("state"), found.state)))
        and (found.milestone is None or any(map(holds("milestone"), found.milestone)))
        and chosen(found.labels, holds("labels"))
        and chosen(found.assignees, holds("assignees"))
        and chosen(found.projects, projects.__contains__)
        and (found.author is None or any(plainly("author", wanted, author) for wanted in found.author))
    )


def plainly(attribute: str, wanted: str, held: object) -> bool:
    """Whether a value that a filter names is a value an issue holds, with no attribute value mapping between the
    two. Rules 810 and 811: a label and a login are the same in every case, so that the two issues of a pair that
    spell a label differently pass the same filter; every other value is compared as it is written."""
    return isinstance(held, str) and syncconfig.folded(attribute, wanted) == syncconfig.folded(attribute, held)


def inside(config: Config, local: Local) -> bool:
    """Whether a local issue is in what a sync config for files or a project sync is rooted in on the local side: a
    file whose path the pattern matches and that is not in the archive, whatever the pattern says, or an issue that
    stands on the board of the project in CoDuck, which one that is only a part of an issue on the board does not."""
    if config.store == "files":
        return syncconfig.selects(config, Path(local.key))
    return config.project in local.boards


def projects_key(config: Config) -> str:
    """The name under which the pairs cache keeps the sync base of `projects` of a pair for a project sync: the
    two projects that the sync config pairs. A pair has one sync base of every other sync attribute, which every
    sync config of its local issue store shares, while whether its issues are in a project is a value of each two
    projects that a project sync pairs: under one name, a second project sync of the same state repository would
    read what the first knows of its own projects as said of the other two."""
    return " ".join(["projects", *([] if config.project is None else [config.project]), str(config.github_root)])


def member(config: Config, remote: Remote | None) -> bool:
    """Whether an issue on GitHub is an item of the GitHub Project of a project sync, or a direct sub-issue of its
    parent issue (rule 873). One that the look did not read is none: a look reads every item of the GitHub Project
    that the filters can pass, and asks GitHub about each issue it knows as one of the GitHub Project and that its
    lists lack (rule 862); and it reads every sub-issue of a parent issue (rule 874)."""
    return remote is not None and config.github_root in remote.projects


def passes_locally(config: Config, local: Local) -> bool:
    """Rules 664 and 667: whether a local issue passes for the local sync set of the sync config: an issue of its
    product or on the board of its project in CoDuck, or an issue file under its pattern and outside its archive,
    that passes the filter of both sides and the local filter. Where the local filter for CoDuck names no state, it
    passes every state but those of `NOT_TAKEN_ON`; the local filter for files has no such default."""
    if local.values is None:
        return False
    rooted = inside(config, local) if config.root == "project" or config.store == "files" else local.product == config.product
    taken_on = config.store != "coduck" or config.local.state is not None or local.values.get("state") not in NOT_TAKEN_ON
    return rooted and taken_on and passes(config.both, local.values, local.boards, None, plainly) and passes(config.local, local.values, local.boards, None, plainly)


def selected_locally(config: Config, local: Local) -> bool:
    """Rules 664, 667 and 939: whether a local issue is in the sync set of the sync config: it passes for it
    (`passes_locally`), and where the sync config selects issues on GitHub alone, `select = "github"`, its twin
    field names an issue, since the side that selects nothing holds only issues that have a counterpart."""
    return passes_locally(config, local) and (config.select != "github" or local.twin is not None)


def selected_on_github(world: World, remote: Remote) -> bool:
    """Rule 667: whether an issue on GitHub passes for the sync set of the sync config: an issue of its repository,
    or an item of its GitHub Project, by the address it has now, that passes the filter of both sides and the
    GitHub filter. The sync set holds each such issue, but that for a sync config which selects local issues alone
    it holds only those that a twin field of the store names (rule 939, `sets`); what must know with no local
    issue store at hand which issues of GitHub a sync config reads asks this.
    The filter of both sides holds local values: the issue passes where it holds a value that the attribute value
    mapping of its repository counts as the same, so that a filter on one of several local values that map to one
    value on GitHub selects the twins of all of them; where the repository has no mapping for a sync attribute, the
    issue passes by the value itself. The GitHub filter holds the values of GitHub as an issue read there holds
    them, and the default of the local filter for CoDuck does not apply here."""
    config = world.config
    maps = world.maps.get(repository(remote.address), {})

    def mapped(attribute: str, wanted: str, held: object) -> bool:
        found = maps.get(attribute)
        return plainly(attribute, wanted, held) if found is None else isinstance(held, str) and found.same(wanted, held)

    rooted = config.github_root in remote.projects if config.root == "project" else repository(remote.address) == config.repo
    return rooted and passes(config.both, remote.values, remote.projects, remote.author, mapped) and passes(config.github, remote.values, remote.projects, remote.author, plainly)


def sets(world: World, reading: Reading) -> Sets:
    """Rules 662 to 664 and 667: the five sets of a sync config, of the reading of its World (`read_world`). GH and
    LOCAL are its two sync sets, an issue on GitHub by the address it has now. PAIRED holds every issue of LOCAL
    whose twin field names an issue, and every other local issue of the store whose twin is in GH, each with its
    twin as its field names it, so a pair is merged where only one of its issues is in a sync set. MISSING_REMOTE is
    LOCAL without PAIRED. MISSING_LOCAL is GH without every issue that a twin field of the store names, and without
    the twin of a file that is no issue file where the pairs cache holds its pair. The local issues that name one
    twin together, and that twin, are in no set. Rule 878: the pair of a project is in PAIRED whatever the filters
    say, and in no other set, since a project is no issue. Rule 879: the twin field of a project is a twin field of
    the store, so the issue that a project of another sync config is paired with (`World.projects`) is in no set
    either, and gets no local issue; and the key of the pair of such a project is in no set, whatever the World
    holds of it. Rule 939: on the side that selects nothing, the sync set holds only issues that have a counterpart:
    with `github` LOCAL holds, of the local issues that pass, those whose twin field names an issue
    (`selected_locally`), and with `local` GH holds, of the issues that pass, those that a twin field of the store
    names, and the twin of a file that is no issue file where the pairs cache holds its pair. Every other set
    follows from the two as ever: PAIRED is what it is with `both`, since an issue of a pair is in its sync set
    under every value, MISSING_REMOTE is empty with `github` and MISSING_LOCAL with `local`. The issues of that
    side that pass, have no counterpart and were last changed on or after `since` (rule 665) are not selected
    (`Sets.unselected`): the ones that `both` would give a counterpart, also where the cap on creates, a failure
    or an open step of another sync config would hold that create back."""
    config = world.config
    twice = {key for keys in reading.named_twice.values() for key in keys}
    taken = {place(world, twin) for twin in world.projects.values()}
    named = {place(world, local.twin) for local in world.locals if local.twin is not None} | {place(world, pair.twin) for pair in reading.broken}
    passing = frozenset(remote.address for remote in world.remotes.values() if selected_on_github(world, remote)) - {place(world, twin) for twin in reading.named_twice} - taken
    gh = passing & named if config.select == "local" else passing
    local = frozenset(found.key for found in world.locals if found.key not in twice and selected_locally(config, found))
    issues = sorted((found for found in world.locals if found.values is not None and found.key not in twice), key=lambda found: order(found.key))
    paired = {found.key: found.twin for found in issues if found.twin is not None and (own_project(config, found.key) if is_project(found.key) else found.key in local or place(world, found.twin) in gh)}
    since = since_of(config)
    unselected: list[str] = []
    if config.select == "github":
        unselected = [found.key for found in world.locals if found.key not in twice and found.twin is None and passes_locally(config, found) and (since is None or found.changed >= since)]
    elif config.select == "local":
        updated = {remote.address: remote.updated for remote in world.remotes.values()}
        unselected = [address for address in passing - named if since is None or common.seconds(updated[address]) >= since]
    return Sets(gh, local, paired, tuple(sorted(local - set(paired), key=order)), tuple(sorted(gh - named, key=order)), tuple(sorted(unselected, key=order)))


def cache_steps(world: World, reading: Reading) -> tuple[Step, ...]:
    """Rules 657 to 659: the steps that bring the pairs cache in line with the twin fields. The drops come first, then
    the new paths, then the pairs not seen, so that the pairs cache never holds a local issue or a twin twice: a
    pair the reading leaves as it is shares neither with a pair these steps make."""
    twins = {local.key: local.twin for local in world.locals}
    drops = sorted([(pair, "unpaired") for pair in reading.unpaired] + [(pair, "gone") for pair in reading.gone], key=lambda dropped: order(dropped[0].local))
    return (
        *(Step("drop", pair.local, pair.twin, None, None, why, None, None) for pair, why in drops),
        *(Step("renamed", new, twins[new], None, old, new, None, None) for old, new in reading.renamed.items()),
        *(Step("found", key, twin, None, None, None, None, None) for key, twin in reading.unseen.items()),
    )


def since_of(config: Config) -> float | None:
    """Rule 665: the start of the day that `since` names, at midnight UTC, in seconds since the epoch; None where
    the sync config names none."""
    return None if config.since is None else datetime.datetime.combine(config.since, datetime.time(), datetime.UTC).timestamp()


def parent_steps(world: World, reading: Reading) -> tuple[Step, ...]:
    """Rules 941 and 944: the steps of the parent issue of a sync config that creates one, which stand before
    every other create; none for any other sync config. While the twin field of the project names no issue
    (`awaits_parent`): `create-github` for the pair of the project, in the repository in which the parent issue is
    created, and after it, where the sync config names an issue to create it under, `link`, with the sync
    attribute `parent`, no twin yet, and that issue as the value after and in `where`. The project gets no create
    while an open step names it, as that of another sync config which creates the parent issue of the same project
    (rule 669), while the World holds a failure of its create that stays, and where its file cannot be read. Once
    the field names an issue, the one step left is the link that was not made (`awaits_link`), for the parent
    issue at the address it has now: where the sync run that created the issue stopped before its link, and once
    the user asked to try a link again that GitHub refused, whose failure keeps it out of the plan while it stays
    (rule 945). The sync base that the link leaves holds the issue on both sides."""
    config = world.config
    if config.create_parent_in is None or config.project is None:
        return ()
    key, above = project_key(config.project), config.create_parent_under
    local = next((local for local in world.locals if local.key == key), None)
    if local is None:
        return ()
    if awaits_parent(config):
        if local.twin is not None or key in world.held or (key, None) in world.failed:
            return ()
        create = Step("create-github", key, None, None, None, None, config.create_parent_in, None)
        return (create,) if above is None else (create, Step("link", key, None, PART_OF, None, above, above, Base(above, above)))
    if above is None or local.twin is None or (key, PART_OF) in world.failed or not awaits_link(config, world.name, reading.known.get(key)):
        return ()
    return (Step("link", key, place(world, local.twin), PART_OF, None, above, above, Base(above, above)),)


def create_steps(world: World, found: Sets, of_parent: tuple[Step, ...] = ()) -> tuple[tuple[Step, ...], int]:
    """Rules 662, 665 and 669: the creates, and how many creates on GitHub are left for a later sync run. Every
    local issue of MISSING_REMOTE gets a twin in the repository the sync config creates in, and every issue of
    MISSING_LOCAL a local issue, but for one that was last changed before `since`, one that an open step of another
    sync config names, and a local issue of which the World holds a failure that stays, as a create that GitHub
    refused. The twins are created in the order of the local keys, as many as the World allows. Rule 941:
    `of_parent` holds the steps of the parent issue of a sync config that creates one (`parent_steps`), which
    stand before the others: the create of the parent issue is the first of the creates and one of those that the
    World allows, so that with none allowed neither it nor its link is planned, and it is left for a later sync
    run with the twins of the board. While such a sync config has no parent issue (`awaits_parent`), the board
    gets its twins only in a plan that holds the create of the parent issue, under which the sync run links each
    twin that it creates."""
    config, since = world.config, since_of(world.config)
    changed = {local.key: local.changed for local in world.locals}
    updated = {remote.address: remote.updated for remote in world.remotes.values()}
    failed = {key for key, _ in world.failed}
    first = [step.local for step in of_parent if step.step == "create-github"]
    waits = awaits_parent(config) and not first
    twins = [] if waits else [key for key in found.missing_remote if key not in world.held and key not in failed and (since is None or changed[key] >= since)]
    issues = [address for address in found.missing_local if address not in world.held and (since is None or common.seconds(updated[address]) >= since)]
    allowed = [*first, *twins][: max(world.creates_allowed, 0)]
    where = config.create_path if config.store == "files" else config.create_product or config.product
    return (
        *(of_parent if not first or allowed else ()),
        *(Step("create-github", key, None, None, None, None, config.create_repo, None) for key in allowed[len(first) :]),
        *(Step("create-local", None, address, None, None, None, where, None) for address in issues),
    ), len(first) + len(twins) - len(allowed)


def pairs_of(world: World, reading: Reading, keys: Iterable[str]) -> list[Pair]:
    """The pairs of these local issues as a sync run merges them, in their order. It merges none of a local issue
    that is not there, is no issue file, names no twin or one that is named twice, or whose twin could not be read
    or was not read. A known pair has the sync base of the pairs cache, a renamed file that of the path it had, and
    a pair not seen none."""
    there = {local.key: local for local in world.locals}
    twice = {key for keys in reading.named_twice.values() for key in keys}
    held = {pair.local: pair.base for pair in world.cached}
    bases = {key: pair.base for key, pair in reading.known.items()} | {new: held[old] for old, new in reading.renamed.items()}
    found: list[Pair] = []
    for key in keys:
        local = there.get(key)
        if local is None or local.values is None or local.twin is None or key in twice or (key, "twin") in world.failed:
            continue
        remote = world.remotes.get(local.twin)
        if remote is not None:
            found.append(Pair(local, local.values, remote, bases.get(key, {})))
    return found


def merged(world: World, pair: Pair) -> dict[str, Merged]:
    """Rules 661 and 663: the merge of each sync attribute of a pair that the sync config syncs and both of its
    issues hold a value of, in the order of `VALUED`, with the attribute value mappings of the repository the twin
    is in and the choice of the user where there is one. A sync attribute whose write failed for good is left out
    until the sync run tries it again. Rule 877: the pair of a project is merged by no attribute value mapping, in
    the three sync attributes that both of its sides hold."""
    config, key = world.config, pair.local.key
    maps = {} if is_project(key) else world.maps.get(repository(pair.remote.address), {})
    return {
        attribute: syncvalues.merge(attribute, pair.values[attribute], pair.remote.values[attribute], pair.base.get(attribute), maps.get(attribute), confirm=config.text_merge == "confirm", merger=world.merger, taken=world.taken.get((key, attribute)))
        for attribute in VALUED
        if attribute in config.fields and (key, attribute) not in world.failed and attribute in pair.values and attribute in pair.remote.values
    }


def steps_of(pair: Pair, found: Mapping[str, Merged]) -> tuple[Step, ...]:
    """Rule 668: the steps of one pair: `follow` where its twin moved, then its writes to GitHub, then its local
    ones, each in the order of the sync attributes. A text merged by lines is written to both sides, each write
    with the merge. A conflict and a text that waits write nothing, and neither does a sync attribute that is equal
    or whose sync base alone moves."""
    key, twin, address = pair.local.key, pair.local.twin, pair.remote.address
    return (
        *((Step("follow", key, twin, None, twin, address, None, None),) if twin != address else ()),
        *(Step("write-github", key, address, attribute, syncvalues.form(attribute, pair.remote.values[attribute]), one.github, None, one.base, one.merged_text, one.clashes) for attribute, one in found.items() if one.outcome in TO_GITHUB),
        *(Step("write-local", key, address, attribute, syncvalues.form(attribute, pair.values[attribute]), one.local, None, one.base, one.merged_text, one.clashes) for attribute, one in found.items() if one.outcome in TO_LOCAL),
    )


def merge_steps(world: World, reading: Reading, found: Sets) -> tuple[tuple[Step, ...], list[dict]]:
    """Rules 661, 663 and 668: the steps of every pair of PAIRED, pair by pair in the order of the local keys, with
    the open items their merges leave: a conflict, and a merged text that waits for the user."""
    steps: list[Step] = []
    items: list[dict] = []
    for pair in pairs_of(world, reading, sorted(found.paired, key=order)):
        of_pair = merged(world, pair)
        steps += steps_of(pair, of_pair)
        items += [item(one.outcome, pair.local.key, pair.remote.address, attribute) for attribute, one in of_pair.items() if one.outcome in OPEN]
    return tuple(steps), items


def archived_from(config: Config, pair: Cached, path: str) -> str | None:
    """The path that the pairs cache keeps for a file as the one it had outside the archive, once the file of the
    pair is at the path given: none for a file that is out of the archive; for one in it the path the pair held
    already, and else the path the pair was under, where that is outside the archive, since the user moved the
    file from there."""
    if not syncconfig.in_archive(config, Path(path)):
        return None
    return pair.archived_from or (None if syncconfig.in_archive(config, Path(pair.local)) else pair.local)


def path_had(world: World, reading: Reading, key: str) -> str | None:
    """The path that a file in the archive had before it was moved there, as the pairs cache holds it; for a file
    that the plan finds renamed into the archive, the path the pairs cache holds its pair under. None where the
    pairs cache holds none."""
    known = reading.known.get(key)
    if known is not None:
        return archived_from(world.config, known, key)
    old = next((old for old, new in reading.renamed.items() if new == key), None)
    return None if old is None else archived_from(world.config, next(pair for pair in world.cached if pair.local == old), key)


def membership(world: World, reading: Reading, found: Sets) -> dict[str, Merged]:
    """Rules 765 to 770: the merge of the sync attribute `projects` of each pair of a project sync that syncs it,
    by local issue, in the order of the local keys: whether the local issue is in the project against whether its
    twin is an item of the GitHub Project, each compared with its own half of the sync base. What one side changed
    is written to the other (rule 765). A pair whose sync base says nothing of it, since the sync config merges it
    for the first time, with one issue in and the other out, is put in on the side that is out (rule 770). A merge
    that writes nothing can still move the sync base: where both are in and the sync base does not say so, and for
    a pair of the pairs cache that is in no sync set because both of its issues left the project, so that an issue
    put back later is put back on the other side too. Rule 941: a sync config that creates its parent issue and
    has none yet merges none either, since there is no issue to link a twin under: once the issue is created, the
    next look merges the board. A product sync merges no `projects` (rule 768), and neither
    does a project sync that leaves it out of what it syncs (rule 769). A pair whose step failed for good is left
    out until the sync run tries it again. The pairs cache keeps this sync base under the two projects of the sync
    config (`projects_key`), apart from that of every other project sync of the local issue store.

    Rule 881: a pair of the pairs cache that is in no sync set, as one whose local issue the local filter does not
    pass, is merged in the same way where its sync base of `projects` says that an issue of it was in, and the
    World holds its twin: a look gives the twin of every such pair, read by its number where its lists lack it, so
    a twin that is no item and no sub-issue any more takes its local issue off the board, and one whose local issue
    left the board is taken out. A twin that the World lacks, as one that is gone or cannot be read, changes
    nothing but the sync base of a pair whose local issue left too. A pair in no sync set whose sync base says
    nothing of `projects`, or that both were out, is not merged, so that nothing is taken on that was not in."""
    config = world.config
    if config.root != "project" or "projects" not in config.fields or awaits_parent(config):
        return {}
    merges: dict[str, Merged] = {}
    slot = projects_key(config)

    def merged_as(here: bool, there: bool, base: Base | None) -> Merged:
        one = syncvalues.merge("projects", here, there, base, None, confirm=False, merger=world.merger)
        if one.outcome == "conflict":
            return Merged("push", True, None, Base(True, True)) if here else Merged("pull", None, True, Base(True, True))
        return one

    for pair in pairs_of(world, reading, sorted(found.paired, key=order)):
        key = pair.local.key
        if (key, "projects") in world.failed or is_project(key):
            continue
        merges[key] = merged_as(inside(config, pair.local), member(config, pair.remote), pair.base.get(slot))
    out = Base(False, False)
    there = {local.key: local for local in world.locals}
    held = {pair.local: pair for pair in world.cached}
    kept = {key: pair.base for key, pair in reading.known.items()} | {new: held[old].base for old, new in reading.renamed.items()}
    for key in sorted(kept, key=order):
        local, base = there[key], kept[key].get(slot)
        if key in found.paired or local.values is None or local.twin is None or base in (None, out) or (key, "twin") in world.failed or (key, "projects") in world.failed:
            continue
        remote, here = world.remotes.get(local.twin), inside(config, local)
        if not here and not member(config, remote):
            merges[key] = Merged("both", None, None, out)
        elif remote is not None:
            merges[key] = merged_as(here, member(config, remote), base)
    return merges


def membership_steps(world: World, reading: Reading, found: Sets) -> tuple[tuple[Step, ...], list[dict]]:
    """Rules 765 to 770: the steps that keep an issue in or out of the project of a project sync on both sides,
    pair by pair in the order of the local keys, with the open items they leave, which are none: `put-in` and
    `take-out` for the twin, in the GitHub Project, and for an issue in CoDuck, on the board of the project; and
    `move` for a file, into the archive under its own name (rule 766), or back to the path it had, and where the
    pairs cache holds none, to the path the sync config creates files at, which the sync run fills in. A product
    sync has none, since it writes no `projects` (rule 768)."""
    config = world.config
    twins = {local.key: local.twin for local in world.locals}
    steps: list[Step] = []
    for key, one in membership(world, reading, found).items():
        address = place(world, str(twins[key]))
        if one.outcome in TO_GITHUB:
            steps.append(Step("put-in" if one.github else "take-out", key, address, "projects", not one.github, bool(one.github), config.github_root, one.base))
        if one.outcome in TO_LOCAL and config.store == "files":
            to = (path_had(world, reading, key) or config.create_path) if one.local else str(Path(str(config.archive)) / Path(key).name)
            steps.append(Step("move", key, address, "projects", not one.local, bool(one.local), to, one.base))
        elif one.outcome in TO_LOCAL:
            steps.append(Step("put-in" if one.local else "take-out", key, address, "projects", not one.local, bool(one.local), config.project, one.base))
    return tuple(steps), []


@dataclass(frozen=True)
class Kin:
    """Rules 901 to 903: the sync attribute `parent` of one pair as a plan reads it. `local` is the local parent
    that is merged, by its key, and `others` the further local parents among the pairs, which are left alone;
    `above` is the parent that the twin has on GitHub, by its address, and `github` that parent where it is the twin
    of a pair, by the address that twin has now, each None for none. `merged` is the merge of the two, None where
    the parent of the pair is not merged: while a failure of it stays (rule 906), for an issue of the board of a
    project synced with a parent issue whose merge would link its twin under another issue or leave a conflict
    (rule 907), and for a link that GitHub will not take, since the twin is a sub-issue of an issue outside the
    pairs: `blocked` then holds that issue, by its address (rule 905)."""

    local: str | None
    github: str | None
    above: str | None
    others: tuple[str, ...]
    merged: Merged | None
    blocked: str | None = None


# Rule 905: what the link of a twin that is a sub-issue of another issue is refused with: that issue twice, and the
# second way out, which for the parent of a pair is `OUT_OF_THE_CHILDREN` with the child and its local parent.
UNDER_ANOTHER = "its twin is a sub-issue of {other} on GitHub, which gives an issue one parent, and the GitHub sync never takes an issue from another parent: unlink it from {other} there, or {way_out}"
OUT_OF_THE_CHILDREN = "take {child} out of the children of {parent}"


def parent_key(name: str) -> str:
    """Rule 902: the name under which the pairs cache keeps the sync base of `parent` of a pair for the sync config
    NAME, and the database a failure of it. Which issues are pairs differs between the sync configs of a local
    issue store, so whether an issue is a part of another is a value of each sync config: under the one name
    `parent`, a second sync config of the store would read what the first knows of its own pairs."""
    return f"{PART_OF} {name}"


def syncs_children(config: Config) -> bool:
    """Rule 900: whether a sync config syncs the children of an issue."""
    return "children" in config.relations


def local_parent(parents: Sequence[str], twins: Mapping[str, str], above: str | None, child: str, held: str | None = None) -> tuple[str | None, tuple[str, ...]]:
    """Rules 901 and 903: the local parent of a local issue that is merged, and the others, which are left alone.
    `parents` are the local issues whose list of children names it, `twins` the address that the twin of each local
    issue of a pair has now, by the key of that local issue, `above` the parent that its own twin has on GitHub,
    None for none, and `held` the local parent that the sync base holds, None for none. Only a local issue of a
    pair is a parent here. Where several are, the one whose twin is the parent on GitHub is merged; or else the
    one that the sync base holds, so that a change which GitHub alone made is read as one, whatever the names of
    the parents are and whichever pair came since; or else the first by the order of names. Rule 909: while the
    local issue is still a child of the parent that the sync base holds and that parent is no pair, none of the
    others is merged in its place."""
    among = sorted({parent for parent in parents if parent in twins and parent != child}, key=order)
    there = next((parent for parent in among if twins[parent] == above), None)
    if there is not None or held in among:
        chosen = there if there is not None else held
    else:
        chosen = None if held is not None and held in parents else among[0] if among else None
    return chosen, tuple(parent for parent in among if parent != chosen)


def standing(world: World, base: Base | None) -> Base | None:
    """Rule 909: the sync base of `parent` of a pair as a plan merges with it: the one given while the two parents
    that it names are a pair of the store still, by the twin field of that local issue, and None, as for a pair
    that has none, once they are not: the local parent is gone or names another twin, as one that was deleted and
    whose twin got a new local issue. A sync base of no parent names none and holds."""
    if base is None or base.local is None:
        return base
    twin = next((local.twin for local in world.locals if local.key == base.local), None)
    return base if twin is not None and base.github in (twin, place(world, twin)) else None


def kin_pairs(world: World, reading: Reading, found: Sets) -> list[Pair]:
    """Rule 901: the pairs whose parent a plan merges, in the order of their local issues, without the pair of a
    project: the pairs that a sync run merges, and each pair in no sync set whose local issue this plan takes off
    the board, since its twin is no item and no direct sub-issue any more (rule 881), as the pair of an issue in
    the inbox. Such a pair left the sync sets with its twin, and no later plan reads the two, so the parent that
    its twin has now is merged in this one: a twin that was moved from the parent issue under the twin of another
    pair makes its local issue a child of that pair as it leaves the board, as it does for an issue of the local
    sync set, whose pair a sync run merges while it stands on the board. A look asks for the parent of the twin of
    each of these pairs."""
    leaving = [key for key, one in membership(world, reading, found).items() if key not in found.paired and one.outcome in TO_LOCAL and not one.local]
    return [pair for pair in pairs_of(world, reading, sorted({*found.paired, *leaving}, key=order)) if not is_project(pair.local.key)]


def kinship(world: World, reading: Reading, found: Sets) -> dict[str, Kin]:
    """Rules 901 to 903, 907 and 909: the sync attribute `parent` of each pair that a sync run of a sync config
    which syncs the children of an issue merges, and of each pair that its plan takes off the board (`kin_pairs`),
    by local issue, in the order of the local keys; none for any other sync config (rule 900). The pair of a
    project is none of them, and a pair whose twin the World holds no parent of is left out (rule 904).

    The local value is the local parent among the pairs (`local_parent`), and the value on GitHub the parent of
    the twin where that is the twin of a pair. A parent that is no such twin is outside: it equals none in the
    merge, so a relation whose other end is no pair is synced on neither side and brings no issue into a sync set.
    The two mean the same where the one is the local issue of the pair whose twin is the other. The merge is that
    of every sync attribute (`syncvalues.merge`), each side against its own half of the sync base that the pairs
    cache keeps for the sync config (`parent_key`), with the choice of the user for a conflict. A pair with no such
    sync base whose one side holds a parent and the other none gets the relation on the side that lacks it (rule
    902). A pair whose step failed for good is not merged until the sync run tries it again (rule 906).

    Rule 909: the sync base names a relation between two pairs, and holds while those two are a pair of the store
    (`standing`). While the parent that it names is no pair of this look, as one that left the sync sets or whose
    twin was not read, each side is read by the relation itself: the local side is unchanged while the local issue
    is a child of that local parent, and GitHub's side while the twin has that parent. While either is so and
    neither side holds a parent among the pairs, nothing is merged: the sync base stays and no step names that
    parent, so that what the other side changed meanwhile is carried once the parent is a pair again, and nothing
    is taken for new that the sync made itself. What the sides hold among the pairs of this look is merged as for
    a pair with no sync base, also once neither side holds the relation, so that a twin which the user unlinked
    from that parent by hand, as the failure of its link says, is linked under the twin of its local parent.

    Rule 905: a link that the merge asks for is not planned where the look read the twin under an issue outside
    the pairs: GitHub gives an issue one parent and the sync takes none from another, so the pair is not merged
    and `Kin.blocked` names that issue.

    Rule 907: the twin of an issue of the board of a project synced with a parent issue is a direct sub-issue of
    the parent issue, or is made one by the steps of the project. Such an issue is one that stands on the board
    of a project of the store which is paired with an issue, one whose twin is a sub-issue of such an issue, and
    for the project sync itself one whose twin the look gives as a direct sub-issue: so also an issue that this
    plan puts onto the board, and the pair of any other sync config of the store. Where its merge would link the
    twin under another issue, or leaves a conflict, nothing is merged: GitHub's side holds, the local relation
    stays local and is named among the local parents that are left alone (`local_parents`)."""
    config = world.config
    if not syncs_children(config):
        return {}
    pairs = kin_pairs(world, reading, found)
    twins = {pair.local.key: pair.remote.address for pair in pairs}
    by_twin = {address: key for key, address in twins.items()}
    vmap = ValueMap(PART_OF, tuple(Row((key,), (address,)) for key, address in twins.items()), False)
    slot = parent_key(world.name)
    own = config.parent is not None and config.project is not None
    parent_issues = {place(world, twin) for twin in world.projects.values()} | ({place(world, str(config.parent))} if own else set())
    boards = {key.removeprefix(PROJECT) for key in world.projects} | ({str(config.project)} if own else set())
    kin: dict[str, Kin] = {}
    for pair in pairs:
        key, twin = pair.local.key, str(pair.local.twin)
        if twin not in world.parents:
            continue
        above = world.parents[twin]
        base = standing(world, pair.base.get(slot))
        held = base.local if base is not None and isinstance(base.local, str) else None
        local, others = local_parent(pair.local.parents, twins, above, key, held)
        there = None if above is None else by_twin.get(above)
        github = None if there is None else twins[there]
        if (key, PART_OF) in world.failed:
            kin[key] = Kin(local, github, above, others, None)
            continue
        # Rule 909: whether the parent that the sync base names is no pair of this look, and a side still holds it.
        away = base is not None and held is not None and held not in twins
        still = away and base is not None and (held in pair.local.parents or above == base.github)
        first = base is None or away
        if still and local is None and github is None:
            one = Merged("equal", None, None, None)
        elif first and local is not None and github is None:
            one = Merged("push", twins[local], None, Base(local, twins[local]))
        elif first and local is None and github is not None:
            one = Merged("pull", None, there, Base(there, github))
        else:
            one = syncvalues.merge(PART_OF, local, github, None if first else base, vmap, confirm=False, merger=world.merger, taken=world.taken.get((key, PART_OF)))
        links = one.outcome in TO_GITHUB and one.github is not None
        on_board = above in parent_issues or not boards.isdisjoint(pair.local.boards) or (config.parent is not None and member(config, pair.remote))
        if on_board and (links or one.outcome == "conflict"):
            kin[key] = Kin(local, github, above, others, None)
        elif links and above is not None and github is None:
            kin[key] = Kin(local, github, above, others, None, above)
        else:
            kin[key] = Kin(local, github, above, others, one)
    return kin


def local_parents(world: World, kin: Mapping[str, Kin]) -> tuple[dict, ...]:
    """Rules 903 and 907: the local parents that the sync leaves alone, each with its child and the twin of that
    child at the address it has now, in the order of the children and then of the parents: every local parent among
    the pairs beside the one that is merged, since GitHub gives an issue one parent, and the local parent of an
    issue of the board of a project synced with a parent issue, whose twin stays a direct sub-issue of that issue:
    one that is not merged while no failure of it stays and no issue outside the pairs stops its link. A report
    names them at every sync run, so that nobody takes them for synced."""
    twins = {local.key: local.twin for local in world.locals}
    left: list[dict] = []
    for key, one in kin.items():
        on_board = one.merged is None and one.blocked is None and one.local is not None and (key, PART_OF) not in world.failed
        alone = (*((one.local,) if on_board else ()), *one.others)
        left += [{"local": key, "github": place(world, str(twins[key])), "parent": parent} for parent in sorted(alone, key=lambda parent: order(str(parent)))]
    return tuple(left)


def stopped(key: str, one: Kin) -> str:
    """Rule 905: the words of the failure of a link that is not sent since the look read the twin under an issue
    outside the pairs (`Kin.blocked`), which are those a step is refused with that finds the twin there."""
    return UNDER_ANOTHER.format(other=one.blocked, way_out=OUT_OF_THE_CHILDREN.format(child=key, parent=one.local))


def kin_steps(world: World, kin: Mapping[str, Kin]) -> tuple[tuple[Step, ...], list[dict], dict[tuple[str, str], str]]:
    """Rule 905: the steps that carry the parent of a pair to the other side, pair by pair in the order of the
    local keys, with the open items the merges leave, and the words of those of them that are failures. To GitHub:
    `unlink` from the parent that the twin has, where it has one among the pairs, and `link` under the twin of the
    new parent, where there is one. Locally: `remove-child` from the children of the local parent, and `add-child`
    at the end of the children of the new one. A move is the two steps of its side, in that order. The step that
    takes a relation away leaves a sync base of no parent, and the one that makes a relation the sync base of that
    relation, so that a move which stopped between its two steps is carried on by the next merge. No step takes a
    twin from a parent outside the pairs: such a parent equals none, so no unlink names it. A conflict is an open
    item, and so is a link that an issue outside the pairs stops (`Kin.blocked`): no step is planned for it, and
    its open item is the failure that a sync run makes of it, with the words of that failure (`stopped`)."""
    twins = {local.key: local.twin for local in world.locals}
    steps: list[Step] = []
    items: list[dict] = []
    answers: dict[tuple[str, str], str] = {}
    none = Base(None, None)
    for key, one in kin.items():
        merged, address = one.merged, place(world, str(twins[key]))
        if one.blocked is not None:
            items.append(item("failure", key, address, PART_OF))
            answers[(key, PART_OF)] = stopped(key, one)
        if merged is None:
            continue
        if merged.outcome in OPEN:
            items.append(item(merged.outcome, key, address, PART_OF))
        elif merged.outcome in TO_GITHUB:
            if one.github is not None:
                steps.append(Step("unlink", key, address, PART_OF, one.github, None, one.github, none))
            if merged.github is not None:
                steps.append(Step("link", key, address, PART_OF, None, merged.github, str(merged.github), merged.base))
        elif merged.outcome in TO_LOCAL:
            if one.local is not None:
                steps.append(Step("remove-child", key, address, PART_OF, one.local, None, one.local, none))
            if merged.local is not None:
                steps.append(Step("add-child", key, address, PART_OF, None, merged.local, str(merged.local), merged.base))
    return tuple(steps), items, answers


def parents_named(world: World, kin: Mapping[str, Kin], items: Iterable[Mapping]) -> dict[str, dict[str, str | None]]:
    """Rule 950: the parent that each open item of a failure of `parent` names, by its local issue, with `local`
    and `github`: the parent that the pair was to get, which is the local parent that the plan merges for it
    (`Kin.local`), with the twin of that parent at the address it has now. A failure that stays was kept with
    that local parent, and one that a look found stopped by an issue outside the pairs is that of its link. For
    the pair of a project whose parent issue the sync created, it is the issue that the sync config names to
    create it under, the twin of no local issue: `local` is None. An open item of a pair that has no local
    parent, as after an unlink that GitHub refused, names none."""
    twins = {local.key: local.twin for local in world.locals}
    above = world.config.create_parent_under
    named: dict[str, dict[str, str | None]] = {}
    for one in items:
        key = one["local"]
        if (one["kind"], one["attribute"]) != ("failure", PART_OF) or key is None:
            continue
        if is_project(key):
            if own_project(world.config, key) and above is not None:
                named[key] = {"local": None, "github": above}
            continue
        parent = kin[key].local if key in kin else None
        twin = None if parent is None else twins.get(parent)
        if parent is not None and twin is not None:
            named[key] = {"local": parent, "github": place(world, twin)}
    return named


@dataclass(frozen=True)
class Blocked:
    """Rules 914 and 917: the sync attribute `blocked-by` of one pair as a plan reads it. `local` holds the issues
    that block the local issue, by their keys, and `github` those that block its twin, by the address each has now,
    both among the pairs whose twins the look read the blockers of. `refused` holds the blockers, by their keys,
    whose failure stays: nothing is merged for one of them. `merged` is the merge of the two sets without those.
    `base` is the sync base that the pair has before any of its steps: the one that the pairs cache holds, without
    each blocker that is no local issue any more or names another twin; with each blocker that is no pair of this
    look and each whose failure stays as the sync base held it; and of every other blocker what both sides hold
    now, where they agree, and else what the sync base held, which the step of that blocker moves."""

    local: frozenset[str]
    github: frozenset[str]
    refused: frozenset[str]
    merged: Merged
    base: Base


def blocked_key(name: str) -> str:
    """Rule 914: the name under which the pairs cache keeps the sync base of `blocked-by` of a pair for the sync
    config NAME: which issues are pairs differs between the sync configs of a local issue store, as for
    `parent_key`."""
    return f"{BLOCKED_BY} {name}"


def refused_key(name: str, blocker: str) -> str:
    """Rule 917: the name under which the database keeps, for the sync config NAME, the failure of a step of one
    blocker of a pair: that of the sync base and the local issue of the blocker. A failure of `blocked-by` is that
    of one blocker, so a pair keeps one for each blocker that failed, each with its own answer. Neither the name of
    a sync config nor that of an issue in CoDuck holds a blank, so the name reads back."""
    return f"{blocked_key(name)} {blocker}"


def syncs_blockers(config: Config) -> bool:
    """Rule 913: whether a sync config syncs what blocks an issue."""
    return BLOCKED_BY in config.relations


def related_pairs(world: World, reading: Reading, found: Sets) -> list[Pair]:
    """Rules 904 and 915: the pairs whose twins a look asks GitHub about for a relation, in the order of their local
    issues, without the pair of a project: for a sync config that syncs the children of an issue those whose parent
    a plan merges (`kin_pairs`), for one that syncs `blocked-by` alone the pairs that a sync run merges, and none
    for any other."""
    if syncs_children(world.config):
        return kin_pairs(world, reading, found)
    if not syncs_blockers(world.config):
        return []
    return [pair for pair in pairs_of(world, reading, sorted(found.paired, key=order)) if not is_project(pair.local.key)]


def held_blockers(world: World, base: Base | None, fields: Mapping[str, str | None]) -> dict[str, str]:
    """Rule 914: the blockers that a sync base of `blocked-by` holds and that stand, by local issue, each with the
    address under which the half of GitHub holds its twin; `fields` holds the twin field of each local issue. A
    sync base names a relation between two pairs, so a blocker stands while its local issue is there and names,
    in its twin field, the twin that the sync base holds: one whose local issue is gone, and one that names no
    twin or another, leaves the sync base."""
    if base is None:
        return {}
    there = syncvalues.set_form(base.github)
    held: dict[str, str] = {}
    for key in syncvalues.set_form(base.local):
        twin = fields.get(key)
        address = None if twin is None else next((one for one in (place(world, twin), twin) if one in there), None)
        if address is not None:
            held[key] = address
    return held


def blocking(world: World, reading: Reading, found: Sets) -> dict[str, Blocked]:
    """Rules 913, 914 and 917: the sync attribute `blocked-by` of each pair that a sync run of a sync config which
    syncs it merges, by local issue, in the order of the local keys; none for any other sync config. The pair of a
    project is none of them, and a pair whose twin the World holds no blockers of is left out (rule 915): it is not
    merged, and it is no blocker of this look either.

    The local value is the set of local issues that the field `blocked-by` of the local issue names, and the value
    on GitHub the set of issues that block the twin, each among the issues of these pairs: a blocker that is no
    pair is in neither value, so no step names it, the merge never removes it, and a relation brings no issue into
    a sync set. A member of the one means the same as a member of the other where the two are the issues of one
    pair, which the merge is told by an attribute value mapping of one row for each pair. The merge is that of a
    set (`syncvalues.merged_set`), by its members: what a side added since the sync base is added on the other and
    what it removed is removed there, so nothing is a conflict and no choice of the user is read. The sync base is
    the one that the pairs cache keeps for the sync config (`blocked_key`), of the blockers that stand
    (`held_blockers`). A pair with none is merged against a sync base of no blocker, which gives each side what
    either holds.

    A blocker that the sync base holds and that is no pair of this look, as one that left the sync sets or whose
    twin was not read, is set aside: nothing is merged for it, and the sync base keeps it, so that what a side
    removed meanwhile is removed on the other once the blocker is a pair again, and does not come back. Rule 917: so
    is a blocker whose failure stays, which is one that the World holds a failure of (`World.refused`) while its
    twin is the one it was, the local issue is blocked by it as it was, and the twin of the pair by its twin as it
    was. The other blockers of the pair are merged.

    The sync base that the pair has before its steps (`Blocked.base`) holds what was set aside and, of every other
    blocker, what the two sides hold now where they agree: a step that fails, or that is never taken, then leaves
    a sync base that knows what the two sides agreed on, so that a blocker which one side removes later is removed
    on the other."""
    if not syncs_blockers(world.config):
        return {}
    pairs = [pair for pair in pairs_of(world, reading, sorted(found.paired, key=order)) if not is_project(pair.local.key) and str(pair.local.twin) in world.blockers]
    twins = {pair.local.key: pair.remote.address for pair in pairs}
    by_twin = {address: key for key, address in twins.items()}
    vmap = ValueMap(BLOCKED_BY, tuple(Row((key,), (address,)) for key, address in twins.items()), False)
    slot = blocked_key(world.name)
    fields = {local.key: local.twin for local in world.locals}
    blocked: dict[str, Blocked] = {}
    for pair in pairs:
        key = pair.local.key
        local = frozenset(name for name in pair.local.blockers if name in twins)
        github = frozenset(address for address in world.blockers[str(pair.local.twin)] if address in by_twin)
        kept = world.refused.get(key, {})
        refused = frozenset(name for name, one in kept.items() if twins.get(name) == one.twin and (name in local) == one.local and (one.twin in github) == one.github)
        held = held_blockers(world, pair.base.get(slot), fields)
        aside = {name: address for name, address in held.items() if name not in twins or name in refused}
        was = frozenset(name for name in held if name not in aside)
        ours, theirs = local - refused, frozenset(address for address in github if by_twin[address] not in refused)
        one = syncvalues.merged_set(ours, theirs, (was, frozenset(twins[name] for name in was)), vmap, None)
        agreed = frozenset(name for name in ours | was | {by_twin[address] for address in theirs} if (name in was if (name in ours) != (twins[name] in theirs) else name in ours))
        blocked[key] = Blocked(local, github, refused, one, Base(agreed | frozenset(aside), frozenset(twins[name] for name in agreed) | frozenset(aside.values())))
    return blocked


def blocking_steps(world: World, blocked: Mapping[str, Blocked]) -> tuple[Step, ...]:
    """Rule 916: the steps that carry what blocks a pair to the other side, pair by pair in the order of the local
    keys, each of one blocker. To GitHub: `block` for each issue that the twin is to be blocked by and is not, and
    `unblock` for each that it is blocked by and is not to be. Locally: `add-blocker` and `remove-blocker`, the
    same for the field of the local issue. Those of one pair stand in that order, the blockers of each word in the
    order of their names. A step holds its blocker, by the address of an issue on GitHub or the key of a local
    issue, in `where` and as the value after an addition or before a removal, and as the sync base it leaves the
    two issues of that blocker: the member that the sync base of the pair gains or loses once the step is done.
    They leave no open item: nothing of a set is a conflict. Rule 917: no step names a blocker whose failure
    stays."""
    twins = {local.key: local.twin for local in world.locals}
    by_twin = {place(world, twin): key for key, twin in twins.items() if twin is not None}
    steps: list[Step] = []
    for key, one in blocked.items():
        merged, address = one.merged, place(world, str(twins[key]))
        to_github = merged.github if merged.outcome in TO_GITHUB and isinstance(merged.github, frozenset) else None
        to_local = merged.local if merged.outcome in TO_LOCAL and isinstance(merged.local, frozenset) else None
        ours = one.local - one.refused
        theirs = frozenset(blocker for blocker in one.github if by_twin[blocker] not in one.refused)
        if to_github is not None:
            for blocker in sorted(to_github - theirs, key=order):
                steps.append(Step("block", key, address, BLOCKED_BY, None, blocker, blocker, Base(by_twin[blocker], blocker)))
            for blocker in sorted(theirs - to_github, key=order):
                steps.append(Step("unblock", key, address, BLOCKED_BY, blocker, None, blocker, Base(by_twin[blocker], blocker)))
        if to_local is not None:
            for blocker in sorted(to_local - ours, key=order):
                steps.append(Step("add-blocker", key, address, BLOCKED_BY, None, blocker, blocker, Base(blocker, place(world, str(twins[blocker])))))
            for blocker in sorted(ours - to_local, key=order):
                steps.append(Step("remove-blocker", key, address, BLOCKED_BY, blocker, None, blocker, Base(blocker, place(world, str(twins[blocker])))))
    return tuple(steps)


def comment_number(address: object) -> int | None:
    """The number of the comment that an address names, which is what pairs a message with its comment: the digits
    at the end of the address of its page. A transfer of its issue keeps the number of a comment and changes the
    rest of that address. None for no address and for a text that names no comment."""
    found = COMMENT_NUMBER.search(address) if isinstance(address, str) else None
    return None if found is None else int(found[1])


def comment_sets(thread: Thread | None, comments: Sequence[Comment] | None) -> CommentSets:
    """Rules 792, 793 and 797: the three sets of the mirrored thread of an issue, None where it has none, and the
    comments of its twin, None where the look did not read them. A message that holds the address of a comment is
    paired, whatever issue that comment is on, and counts as posted; every other message is to post, in the order
    of the thread; and every comment that no message holds the address of is to bring in, in the order GitHub gives
    them. The address a message holds is the truth: nothing else says which comment a message is. It names its
    comment by the number of the comment, so a comment of a twin that was transferred is still the comment of its
    message."""
    messages = () if thread is None else thread.messages
    held = {comment_number(message.comment) for message in messages}
    return CommentSets(
        tuple(message for message in messages if message.comment is not None),
        tuple(message for message in messages if message.comment is None),
        tuple(comment for comment in comments or () if comment.id not in held),
    )


def edited_comments(paired: Sequence[Message], comments: Sequence[Comment] | None, since: str | None) -> tuple[tuple[Message, Comment], ...]:
    """Rule 795: the paired messages that take the text of their comment, each with its comment: the comment is
    among those read, was made or edited at or after `since`, the update time of the twin at which its comments were
    last read, None where they never were, and holds another text than the message has now. A comment that is not
    among them, as one that was deleted or one on another issue, leaves its message as it is."""
    by_number: dict[int | None, Comment] = {comment.id: comment for comment in comments or ()}
    found = ((message, by_number.get(comment_number(message.comment))) for message in paired)
    newer = None if since is None else common.seconds(since)
    return tuple((message, comment) for message, comment in found if comment is not None and comment.body != message.body and (newer is None or common.seconds(comment.updated) >= newer))


def comment_steps(world: World, reading: Reading, found: Sets) -> tuple[tuple[Step, ...], list[dict]]:
    """Rules 792 to 800: the steps of the comments, for the mirrored thread of each pair that a sync run merges,
    pair by pair in the order of the local keys: `post` for each message that holds no address, in the order of the
    thread; `receive` for each comment of the twin that no message holds the address of, which starts the mirrored
    thread where the issue has none; and `edit-message` for each message whose comment holds another text since the
    comments of the twin were last read, as after an edit on GitHub. A step holds no text: the sync run takes the
    text of a message from the thread and that of a comment from the comments it read. Comments are synced for
    CoDuck alone, and only where the sync config syncs them (rule 800). While the World holds a failure of the
    comments of a local issue, as a post that GitHub refused, nothing of its thread is posted (rule 796); the open
    item of that failure is among the failures of the World. And the thread of a pair whose local issue or twin the
    World holds back gets no step at all (rule 794): an open post of it may have made a comment that no message
    holds the address of yet, which must not be brought in as a message of its own."""
    if world.config.store != "coduck" or "comments" not in world.config.fields:
        return (), []
    steps: list[Step] = []
    for pair in pairs_of(world, reading, sorted(found.paired, key=order)):
        key, twin, address = pair.local.key, str(pair.local.twin), pair.remote.address
        if key in world.held or twin in world.held or address in world.held or is_project(key):
            continue
        read = world.comments.get(twin)
        of_thread = comment_sets(world.threads.get(key), read)
        if (key, "comments") not in world.failed:
            steps += [Step("post", key, address, "comments", message.id, None, None, None) for message in of_thread.to_post]
        steps += [Step("receive", key, address, "comments", comment.address, None, None, None) for comment in of_thread.to_bring_in]
        steps += [Step("edit-message", key, address, "comments", message.id, comment.address, None, None) for message, comment in edited_comments(of_thread.paired, read, world.comments_since.get(twin))]
    return tuple(steps), []


def failures(world: World) -> list[dict]:
    """The open items of the failures that stay, which the World holds by local issue and sync attribute. A twin
    that cannot be read is held under the attribute `twin`, with its twin as the field names it: one that was
    deleted is a twin that is gone, and any other, as one the login of gh may not read, a failure. A failure of a
    sync attribute names the twin at the address it has now."""
    twins = {local.key: local.twin for local in world.locals}
    found: list[dict] = []
    for (key, attribute), answer in world.failed.items():
        if key in twins:
            twin = twins[key]
            if attribute == "twin":
                found.append(item("gone" if answer == "gone" else "failure", key, twin))
            else:
                found.append(item("failure", key, None if twin is None else place(world, twin), attribute))
    return found


def no_issue_files(world: World, reading: Reading) -> tuple[tuple[dict, ...], list[dict]]:
    """The local issues that are no issue files, each with its path, what is wrong with it and its twin, where its
    twin field can be read or the pairs cache holds its pair, and the open item of each that has a twin. For files
    they are the files of the store that are no issue files; for CoDuck the issues that CoDuck cannot read and that
    have a twin."""
    kept = {pair.local: pair.twin for pair in reading.broken}
    files = [{"path": local.key, "problem": local.problem, "github": local.twin or kept.get(local.key)} for local in sorted(world.locals, key=lambda local: order(local.key)) if local.values is None]
    named = tuple(file for file in files if world.config.store == "files" or file["github"] is not None)
    return named, [item("not-issue-file", file["path"], file["github"]) for file in named if file["github"] is not None]


def record_steps(world: World) -> tuple[Step, ...]:
    """Rule 876: the step that writes what a project sync for CoDuck names on GitHub, its parent issue or its GitHub
    Project, into the twin field of its project, where the World says that the field is empty: the project by its
    key, what the field is to name as its twin, and `twin` as what it writes, from none to that name. It is the
    first step of a plan, since the pair of a project with a parent issue is found by that field."""
    config = world.config
    if not world.record or config.project is None or config.github_root is None:
        return ()
    return (Step(RECORD, project_key(config.project), config.github_root, "twin", None, config.github_root, None, None),)


def plan(world: World) -> Plan:
    """Rules 655 to 669: the plan of a sync run, a function of the World alone: the reading of the pairs, the sets,
    every step a sync run would take, in the order it takes them (rule 668), the open items it would leave, in the
    order of their local issues and sync attributes, how many creates on GitHub it leaves for a later sync run, and
    the files that are no issue files. It reads nothing and writes nothing. Rule 876: where the twin field of the
    project of a project sync is empty, the step that writes it comes before every other. Rule 905: the steps of
    the parent of a pair stand after those of the project and before those of the comments, and the open item of a
    parent after those of every sync attribute of its pair; the plan holds the words of each such open item that
    is a failure which a sync run would make (`Plan.answers`). Rule 941: the steps of a parent issue that the
    sync config creates stand before every other create (`parent_steps`). Rule 916: the steps of what blocks a
    pair stand
    after those of the parent of a pair and before those of the comments, and the open item of a failure of it
    after that of a parent. Rule 922: the plan holds the blockers of each such open item, those whose failure
    stays by the merge of this plan (`Plan.refused`). Rule 950: it holds the parent that each open item of a
    failure of `parent` names (`Plan.parents`, `parents_named`)."""
    reading = read_world(world)
    found = sets(world, reading)
    creates, left = create_steps(world, found, parent_steps(world, reading))
    writes, of_writes = merge_steps(world, reading, found)
    members, of_members = membership_steps(world, reading, found)
    kin = kinship(world, reading, found)
    parents, of_parents, answers = kin_steps(world, kin)
    blocked = blocking(world, reading, found)
    blockers = blocking_steps(world, blocked)
    refused = {key: tuple({"local": name, "github": world.refused[key][name].twin} for name in sorted(one.refused, key=order)) for key, one in blocked.items() if one.refused}
    comments, of_comments = comment_steps(world, reading, found)
    files, of_files = no_issue_files(world, reading)
    twice = [item("named-twice", key, twin) for twin, keys in reading.named_twice.items() for key in keys]
    places = {attribute: at for at, attribute in enumerate((None, *ATTRIBUTES, PART_OF, BLOCKED_BY))}
    open_items = sorted([*twice, *of_files, *failures(world), *of_writes, *of_members, *of_parents, *of_comments], key=lambda one: (order(one["local"] or ""), places.get(one["attribute"], len(places)), one["kind"]))
    return Plan(world, reading, found, (*record_steps(world), *cache_steps(world, reading), *creates, *writes, *members, *parents, *blockers, *comments), tuple(open_items), left, files, local_parents(world, kin), answers, refused, parents_named(world, kin, open_items))


def merges(world: World, local: str) -> dict[str, Merged]:
    """The merge of each sync attribute of the pair of a local issue, as `pair_steps` makes its steps from them, by
    sync attribute: with the sync bases that move without a write, the conflicts and the texts that wait, which are
    no steps; none where a sync run merges no such pair."""
    found = pairs_of(world, read_world(world), [local])
    return merged(world, found[0]) if found else {}


def pair_steps(world: World, local: str) -> tuple[Step, ...]:
    """The steps of one pair merged anew, as after its twin was read again before a write: those the plan of this
    World holds for the pair of the local issue, whatever the sets say."""
    found = pairs_of(world, read_world(world), [local])
    return steps_of(found[0], merged(world, found[0])) if found else ()


# What finishing an open step of the sync log does, and the documents of a plan and of the report of a sync run.

# The format of every document the GitHub sync prints with -j.
DOCUMENT = 1
# The steps of a plan that write to GitHub or to the local issue store. The others change the pairs cache alone, and
# a plan that holds none of these needs no agreement.
WRITES = frozenset({RECORD, "create-github", "create-local", "follow", "write-github", "write-local", "put-in", "take-out", "move", *KIN, *BLOCKING, "post", "receive", "edit-message"})
# What the last entry of a step says once the step is over.
ENDED = ("done", "failed")


def recovery(entries: Sequence[dict], twin_now: str | None, item_now: bool | None, now: float, doubt: float) -> str:
    """Rules 739 to 743: what the next sync run of a sync config does with a step that an earlier one left open, by
    the table of the design: the entries of the step in the order they were written, the twin field of its local
    issue as it reads now, and the time now with the seconds a new issue may be missing from a list of GitHub, which
    the caller gives at each call, since this module reads no constant of the sync run.

    A twin to create, `create-github`: `commit` where the twin field names the twin that the step's second entry
    holds, since the field was written and the pair was not committed; `adopt` where the field is empty and the
    second entry holds the twin, whose field is then written; and where the step has no second entry the create is
    in doubt, `await` until its first entry is `doubt` seconds old, and then `create`, which looks the issue up
    among those the login created since and creates it only where there is none. A field that names another issue
    than the step made was written by someone else, and the step is `done`: the plan finds that pair.

    A local issue to create, `create-local`, for which `twin_now` is the local issue whose twin field names the
    issue on GitHub now, None for none: `commit` where there is one, and else `create`.

    A sync attribute to write, `write-github` and `write-local`: `remerge`, since both sides are read and merged
    again, and the sync base moves where both hold the value. So is a step of the parent of a pair, one of `KIN`
    (rule 905), and one of what blocks a pair, one of `BLOCKING` (rule 916).

    A step of the project of a project sync, `put-in`, `take-out` and `move` (rule 776), for which `item_now` says
    whether the issue is in the project now on the side the step writes, the twin as an item of the GitHub Project,
    the local issue on the board, or the file out of the archive: `done` where that is as the first entry of the
    step says it is to be, and else `redo`, which takes the step.

    A message to post, `post`, rule 794: `adopt` where the step holds the address of the comment that GitHub made,
    which is then written into the message; and else the post is in doubt, `create`, which looks the comment up
    among those the login wrote on the twin since the step began and posts the message only where none has its
    text. A comment to bring in and an edit to follow, `receive` and `edit-message`: `redo`, since each is made
    again from the comments of the twin, read again, and writes nothing where it was made.

    Any other step is `done` here."""
    first, last = entries[0], entries[-1]
    if last["result"] in ENDED:
        return "done"
    if first["step"] == "create-github":
        made = last["github"]
        if twin_now is not None:
            return "commit" if twin_now == made else "done"
        if made is not None:
            return "adopt"
        return "await" if now - common.seconds(first["at"]) < doubt else "create"
    if first["step"] == "create-local":
        return "create" if twin_now is None else "commit"
    if first["step"] in MEMBERSHIP:
        return "done" if item_now is not None and item_now == bool(first["after"]) else "redo"
    if first["step"] == "post":
        return "create" if last["after"] is None else "adopt"
    if first["step"] in ("receive", "edit-message"):
        return "redo"
    return "remerge" if first["step"] in ("write-github", "write-local", *KIN, *BLOCKING) else "done"


def shown(attribute: str | None, value: object) -> object:
    """A value before or after a step as a document holds it: that of a sync attribute as syncvalues.described gives
    it, a text as the number of its lines and its digest and a set as a sorted list; any other as it is."""
    return value if attribute is None else syncvalues.described(attribute, value)


def status_name(names: Mapping[str, Mapping[str, str]], github: str, value: object) -> object:
    """Rule 820: the state of an issue on GitHub as a document gives it, which every command that prints one with
    -j calls. The sync knows an issue status by its id, which says nothing to a reader: the id is the name that the
    list of the repository of the issue gives it, as the lines of the commands print it. `names` holds, for each
    repository, the name of each of its issue statuses by its id. A word of `syncvalues.PLAIN`, an id that the list
    does not hold and a value that is no text stay as they are."""
    return names.get(repository(github), {}).get(value, value) if isinstance(value, str) else value


def named(entry: Mapping[str, object], names: Mapping[str, Mapping[str, str]]) -> dict:
    """Rule 820: a write to GitHub as a document holds it, a step of a plan, a write of a report or an entry of the
    sync log, with an issue status by its name: where the sync attribute is `state`, the id in `from` and in `to`
    is the name of that issue status (`status_name`)."""
    if entry.get("attribute") != "state" or entry.get("github") is None:
        return dict(entry)
    return {**entry, **{side: status_name(names, str(entry["github"]), entry[side]) for side in ("from", "to") if side in entry}}


def in_names(document: Mapping, names: Mapping[str, Mapping[str, str]]) -> dict:
    """Rule 820: a document of a plan or of the report of a sync run with each issue status by its name (`named`):
    in the steps of a plan that write to GitHub, and in what a report pushed. A local write holds local states,
    which stay. An entry of the sync log is given so by `syncrun.entry_shown`."""
    found = dict(document)
    if "steps" in found:
        found["steps"] = [named(one, names) if one["step"] == "write-github" else one for one in found["steps"]]
    if "pushed" in found:
        found["pushed"] = [named(one, names) for one in found["pushed"]]
    return found


def plan_json(plan: Plan, links: Mapping[str, object]) -> dict:
    """Rule 734: the document of coduck gh sync plan -j: the sync config, its five sets, each a list of issues, a
    local issue by its key and an issue on GitHub by its address; every step of the plan in its order, with where a
    create creates; the links to look at the issues a sync run would create, `local` and `github`, and with them,
    for a sync config whose local link cannot leave out every issue that a sync run would not create,
    `shown_too_many`, how many such issues it shows, and `cannot_leave_out`, which issues those can be, and for
    one whose filters pass the state inbox `not_shown`, how many issues of the inbox a sync run would create a
    twin from, which the list at the local link leaves out, where the links of any other sync config have no
    such keys (`LINK_CAVEATS`); the files that are no issue files; and how
    many creates on GitHub the plan leaves for a later sync run. Rule 823: it holds the open items that a sync run
    would leave as well, each as
    the report of a sync run gives one, with since null, since a plan keeps nothing: a conflict and a text that
    waits are no steps, and a plan of the steps alone would say of them that a sync run writes nothing. Rule 905:
    the open item of a failure that no sync run made yet, as that of a link which an issue outside the pairs stops,
    holds the words of that failure too, in `answer`, since no report and no sync log holds them yet. Rule 922:
    the open item of a failure of `blocked-by` names the blockers whose failure stays, and rule 950: that of a
    failure of `parent` the parent that the pair was to get (`open_items_of`). Rule 938:
    where the sync config names labels under create_with, the document holds `create_with`, the labels of each
    side, `github` and `local`, as lists in the order of the file; that of any other sync config has no such key.
    Rule 939: for a sync config that selects on one side alone, it holds `not_selected` as well, after every other
    key: the issues that are not selected (`Sets.unselected`), a local issue as `local` and an issue on GitHub as
    `github`, an empty list where there is none; the document of a sync config that selects on both sides has no
    such key."""
    found, labels, select = plan.sets, plan.world.config.create_with, plan.world.config.select
    side = "local" if select == "github" else "github"
    return {
        "format": DOCUMENT,
        "config": plan.world.name,
        "sets": {
            "gh": [{"github": address} for address in sorted(found.gh, key=order)],
            "local": [{"local": key} for key in sorted(found.local, key=order)],
            "paired": [{"local": key, "github": found.paired[key]} for key in sorted(found.paired, key=order)],
            "missing_remote": [{"local": key} for key in found.missing_remote],
            "missing_local": [{"github": address} for address in found.missing_local],
        },
        "steps": [{"step": step.step, "local": step.local, "github": step.github, "attribute": step.attribute, "from": shown(step.attribute, step.before), "to": shown(step.attribute, step.after), "where": step.where} for step in plan.steps],
        "links": {"local": links.get("local"), "github": links.get("github")} | {key: links[key] for key in LINK_CAVEATS if key in links},
        "not_issue_files": [dict(file) for file in plan.not_issue_files],
        "open_items": [one | ({"answer": plan.answers[(one["local"], one["attribute"])]} if one["kind"] == "failure" and (one["local"], one["attribute"]) in plan.answers else {}) for one in open_items_of(plan)],
        "creates_left": plan.creates_left,
        **({"create_with": {where: list(labels[where]) for where in ("github", "local")}} if any(labels.values()) else {}),
        **({} if select == syncconfig.SELECTS[0] else {"not_selected": [{side: one} for one in found.unselected]}),
    }


def open_items_of(plan: Plan) -> list[dict]:
    """Rule 922: the open items of a plan as its document and the report of a sync run hold them. The pair is one
    open item of `blocked-by`, however many of its blockers failed (rule 917), and that one names them: it holds
    `blockers`, a list with `local` and `github` for each blocker whose failure stays, as the plan holds them
    (`Plan.refused`). No other open item holds that key, nor does one of `blocked-by` of which the plan holds no
    blocker. Rule 950: the open item of a failure of `parent` names the parent that the pair was to get, as the
    plan holds it (`Plan.parents`): it holds `other`, with `local` and `github`, the key by which a failure of a
    report names the other issue of its relation (rule 921). The key is not `parent`, which a report holds in
    `local_parents` as the name of a local issue. No other open item holds it, nor one of `parent` of which the
    plan holds no parent."""
    found = []
    for item in plan.open_items:
        failed = item["attribute"] if item["kind"] == "failure" else None
        blockers = plan.refused.get(item["local"]) if failed == BLOCKED_BY else None
        parent = plan.parents.get(item["local"]) if failed == PART_OF else None
        found.append(dict(item) | ({"blockers": [dict(one) for one in blockers]} if blockers else {}) | ({"other": dict(parent)} if parent else {}))
    return found


def named_beside(world: World, entry: Mapping[str, object]) -> dict:
    """Rule 921: the other issue of the relation that an entry of a step of a relation between issues names, as a
    report holds it, under `other`: the blocker of a step of what blocks a pair, or the parent of a step of the
    parent of a pair, with its local issue and its twin. The entry holds one of the two in `where`, the twin for
    a step that writes GitHub and the local issue for one that writes locally, and the World gives the other,
    None where it holds no local issue with that twin. Nothing for an entry of any other step, and for one that
    names no such issue."""
    step, named = str(entry["step"]), entry.get("where")
    if step not in (*KIN, *BLOCKING) or not isinstance(named, str):
        return {}
    twins = {local.key: place(world, local.twin) for local in world.locals if local.twin is not None}
    if step not in (*KIN_ON_GITHUB, *BLOCKING_ON_GITHUB):
        return {"other": {"local": named, "github": twins.get(named)}}
    return {"other": {"local": next((key for key, twin in twins.items() if twin == named), None), "github": named}}


def steps_logged(entries: Sequence[dict]) -> list[list[dict]]:
    """The entries of the sync log given, step by step in the order the steps began, each step as its entries in
    the order they were written."""
    steps: dict[int, list[dict]] = {}
    for entry in entries:
        steps.setdefault(entry["step_id"], []).append(entry)
    return list(steps.values())


def report_json(name: str, run: int, status: int, entries: Sequence[dict], plan: Plan, folder: str) -> dict:
    """Rules 734, 751 and 799: the report of a sync run, the document of coduck gh sync run -j where the sync run
    wrote, made from the entries of the sync log that the sync run wrote: what became of each step is read from its
    last entry, a value is as the log keeps it, a text as the number of its lines and its digest, and a step that
    failed or stayed open is a failure, and that of a post names its message (rule 833). A step that an earlier
    sync run began holds here only the entries that this
    one finished it with: it is reported where they say done, as a twin that was created or a message that was
    posted, and is a failure where they leave it open; where they say that it never happened, it is none, since the
    plan takes up anew what is left of it. A step that put an issue into the project of a project sync or took it
    out is among what was written, with the sync attribute projects: to GitHub where its entry holds the login it
    was made under, as every write to GitHub does, and else locally, a file that was moved by its new path. Rule
    891: such a step that found its side as it was to leave it wrote nothing, which its last entry says in its
    answer, and is in no list of the report: a step that is done and wrote holds no answer. Rule 905: so is a step
    of the parent of a pair, with the sync attribute parent, a link and an unlink to GitHub and the two local steps
    locally. Rule 916: so is a step of what blocks a pair, with the sync attribute blocked-by, a `block` and an
    `unblock` to GitHub and the two local steps locally, after the steps of a parent, in the order they were taken.
    Rule 921: a failure of a step of a relation between issues names the other issue of that relation beside its
    pair, which the entry holds in `where`: under `other`, the blocker of a step of what blocks a pair and the
    parent of a step of the parent of a pair, with `local` and `github`, the local issue and its twin as the plan
    pairs them, null for one that the plan holds no pair of (`named_beside`). Rule 922: an open item of
    `blocked-by` names the blockers whose failure the sync run left, and rule 950: one of a failure of `parent`
    the parent that the pair was to get (`open_items_of`).
    Rule 903: `local_parents` holds the local parents that the sync leaves alone, as the plan gives them. A
    message posted and a comment brought in are each named with the local issue, its twin, the address of the
    comment and the id of the message. Rule 832: so is an edit of a comment that was taken into its message, in
    `edited`, a list of its own: `edits` holds the pairs found alone. Rule 876: the twin field of a project that the
    sync run wrote is among what was written locally, with `twin` in the place of a sync attribute. Rule 638: a value that stays local, which the
    sync log names in an entry `stays-local`, is in the report of the sync run that wrote the entry, whatever its
    sync attribute. The plan gives what the log does not hold: the files that are no issue files, the open items
    the sync run left, and how many creates it leaves for a later one."""
    done: dict[str, list[dict]] = {}
    failed: list[dict] = []
    for step in steps_logged(entries):
        last = step[-1]
        if last["result"] == "done":
            done.setdefault(last["step"], []).append(last)
        elif step[0]["result"] == "begun" or last["result"] != "failed":
            failed.append({"local": last["local"], "github": last["github"], "attribute": last["attribute"], "step": last["step"], "answer": last["answer"]} | named_beside(plan.world, last) | ({"message": last["before"]} if last["step"] == "post" else {}))

    def listed(word: str, **fields: str) -> list[dict]:
        return [{field: entry[column] for field, column in fields.items()} for entry in done.get(word, ())]

    pair = {"local": "local", "github": "github"}
    written = pair | {"attribute": "attribute", "from": "before", "to": "after"}
    members = sorted((entry for word in MEMBERSHIP for entry in done.get(word, ()) if entry["answer"] is None), key=lambda entry: entry["step_id"])
    put = {to_github: [{field: entry[column] for field, column in written.items()} for entry in members if (entry["login"] is not None) == to_github] for to_github in (True, False)}
    related = sorted((entry for word in (*KIN, *BLOCKING) for entry in done.get(word, ()) if entry["answer"] is None), key=lambda entry: entry["step_id"])
    kin = {to_github: [{field: entry[column] for field, column in written.items()} for entry in related if (entry["step"] in (*KIN_ON_GITHUB, *BLOCKING_ON_GITHUB)) == to_github] for to_github in (True, False)}
    return {
        "format": DOCUMENT,
        "config": name,
        "run": run,
        "status": status,
        "pushed": [*listed("write-github", **written), *put[True], *kin[True]],
        "pulled": [*listed(RECORD, **written), *listed("write-local", **written), *put[False], *kin[False]],
        "created": {"local": listed("create-local", **pair, where="where"), "github": listed("create-github", **pair, where="where")},
        "posted": listed("post", **pair, comment="after", message="before"),
        "received": listed("receive", **pair, comment="before", message="after"),
        "edited": listed("edit-message", **pair, comment="after", message="before"),
        "conflicts": listed("conflict", **pair, attribute="attribute"),
        "stays_local": listed("stays-local", **pair, attribute="attribute", value="before"),
        "left": listed("left", **pair),
        "local_parents": [dict(one) for one in plan.local_parents],
        "edits": listed("found", **pair),
        "moved": listed("follow", local="local", **{"from": "before", "to": "after"}),
        "renamed": listed("renamed", **{"from": "before", "to": "after"}, github="github"),
        "dropped": listed("drop", **pair, why="after"),
        "skipped": listed("skip", local="local", why="after"),
        "not_issue_files": [dict(file) for file in plan.not_issue_files],
        "open_items": open_items_of(plan),
        "failures": failed,
        "creates_left": plan.creates_left,
        "folder": folder,
    }


def left_over(report: Mapping[str, object]) -> bool:
    """Rule 730: whether a report says that something is left after its sync run: an open item, a step that failed
    or stayed open, an issue that was skipped, or creates for a later sync run."""
    return bool(report["open_items"] or report["failures"] or report["skipped"] or report["creates_left"])


def value_words(attribute: str | None, value: object, names: Mapping[str, str]) -> str:
    """A value of a document in words: a text by the number of its lines, a set by its values, a title in quotes,
    and an issue status by its name where `names` holds its id."""
    if isinstance(value, Mapping) and "lines" in value:
        return f"{value['lines']} line{'' if value['lines'] == 1 else 's'}"
    if isinstance(value, bool):
        return "in" if value else "out"
    if isinstance(value, Mapping) and "side" in value:
        return str(value["side"])
    if isinstance(value, list):
        return ", ".join(str(one) for one in value) or "none"
    if value is None:
        return "none"
    return f'"{value}"' if attribute == "title" else names.get(str(value), str(value))


def change_words(entry: Mapping[str, object], names: Mapping[str, str]) -> str:
    """The sync attribute of a step with its value before and after, in words. Rule 821: a step that writes
    nothing, as a conflict and the mark of a text that was merged by lines, holds no value before or after, and
    names its sync attribute alone."""
    attribute = entry["attribute"]
    if entry["from"] is None and entry["to"] is None:
        return str(attribute)
    return f"{attribute}: {value_words(str(attribute), entry['from'], names)} to {value_words(str(attribute), entry['to'], names)}"


def counted(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"


# The words of each step of a plan, before its local issue, its twin and what it changes.
STEP_WORDS = {
    RECORD: "pair the project",
    "drop": "drop the pair",
    "renamed": "take the new path",
    "found": "take the pair",
    "follow": "follow the twin",
    "create-github": "create on GitHub",
    "create-local": "create locally",
    "write-github": "write to GitHub",
    "write-local": "write locally",
    "put-in": "put into",
    "take-out": "take out of",
    "move": "move to",
    "unlink": "unlink from",
    "link": "link under",
    "remove-child": "take out of the children of",
    "add-child": "add to the children of",
    "block": "block on GitHub by",
    "unblock": "unblock on GitHub from",
    "add-blocker": "block locally by",
    "remove-blocker": "unblock locally from",
    "post": "post to GitHub",
    "receive": "bring in",
    "edit-message": "take the edit",
}


def step_words(step: Mapping[str, object], names: Mapping[str, str]) -> str:
    """One step of the document of a plan as a line of text."""
    word, local, github = str(step["step"]), step["local"], step["github"]
    said = [STEP_WORDS.get(word, word), *(str(one) for one in (local, github) if one is not None)]
    if word in ("create-github", "create-local"):
        said.append(f"in {step['where']}")
    elif word in ("write-github", "write-local"):
        said.append(change_words(step, names))
    elif word == "follow":
        said = [STEP_WORDS[word], str(local), f"from {step['from']} to {step['to']}"]
    elif word == "renamed":
        said = [STEP_WORDS[word], f"from {step['from']} to {step['to']}", str(github)]
    elif word == "drop":
        said.append(f"({step['to']})")
    elif word in MEMBERSHIP or word in KIN or word in BLOCKING:
        said = [f"{STEP_WORDS[word]} {step['where']}", *said[1:]]
    elif word == "post":
        said.append(f"message {step['from']}")
    elif word == "receive":
        said.append(str(step["from"]))
    elif word == "edit-message":
        said.append(f"message {step['from']} as {step['to']}")
    return "  ".join(said)


def plan_lines(document: Mapping, names: Mapping[str, str]) -> list[str]:
    """Rule 733: the document of a plan as the lines coduck gh sync plan prints: the sets by their sizes, every step,
    where a sync run would create, how many messages it would post and how many comments it would bring in, the
    links to look at the issues it would create first, the files that are no issue files, and the open items a sync
    run would leave, each in the line that the report of a sync run prints for it (rule 823)."""
    sets, steps = document["sets"], document["steps"]
    return [
        f"sync config {document['config']}: {counted(len(sets['gh']), 'issue')} on GitHub and {counted(len(sets['local']), 'local issue')} in its sync sets, {counted(len(sets['paired']), 'pair')}",
        *(f"  {step_words(step, names)}" for step in steps),
        *summary_lines(document),
    ]


def summary_lines(document: Mapping) -> list[str]:
    """Rule 733: the lines the plan of a sync run ends with: how many issues a sync run would create on each side,
    how many messages it would post and how many comments it would bring in, the links to look at the issues it
    would create first, and under the local one, where its links count issues that a sync run would not create
    (`LINK_CAVEATS`), a line with that number and with the issues that a filter cannot leave out, and where they
    count issues of the inbox that a sync run would create a twin from, a line with that number, which says that
    the list does not show them and what lists them, the files that
    are no issue files, the open items a sync run would leave, each in the line
    that the report of a sync run prints for it (rule 823), with the words of a failure that a sync run would make
    after it (rule 905), that of `blocked-by` once for each blocker it names (rule 922, `item_lines`), that of
    a failure of `parent` with the parent it names (rule 950), and the
    creates that are left for a later sync run. Rule 938: where the plan creates an issue on a side for which its
    document holds labels of create_with, a line after the one of the creates says which labels each new issue
    gets there, for GitHub and then for the local side. Rule 925: where the plan holds a step
    of a relation between issues, of the parent of a pair or of what blocks one, a line after the one of the
    creates says how many relations a sync run would change on GitHub and how many locally, each such step being
    one, after the lines of create_with and of what is not selected; a plan of such steps alone would else read as
    one that changes nothing. Rule 939: where the document names issues that are not selected (`not_selected`), a
    line after those of create_with and before the one of the relations counts them: the local issues that stay
    without a twin, for a sync config that selects issues on GitHub alone, or the issues on GitHub that stay
    without a local issue, for one that selects local issues alone. A report has no such line."""
    steps, links = document["steps"], document["links"]
    twins = [step for step in steps if step["step"] == "create-github"]
    arriving = [step for step in steps if step["step"] == "create-local"]
    posts, comments = ([step for step in steps if step["step"] == word] for word in ("post", "receive"))
    relations = [step["step"] in (*KIN_ON_GITHUB, *BLOCKING_ON_GITHUB) for step in steps if step["step"] in (*KIN, *BLOCKING)]
    lines = []
    if not any(step["step"] in WRITES for step in steps):
        lines.append("A sync run would write nothing to either side.")
    else:
        lines.append(f"A sync run would create {counted(len(twins), 'issue')} on GitHub and {counted(len(arriving), 'issue')} locally.")
    for where, created, said in (("github", twins, "on GitHub"), ("local", arriving, "locally")):
        labels = document.get("create_with", {}).get(where)
        if created and labels:
            lines.append(f"Each issue created {said} gets the label{' ' + labels[0] if len(labels) == 1 else 's ' + syncconfig.listed(labels)}.")
    unselected = document.get("not_selected") or ()
    if unselected:
        stay = "stays" if len(unselected) == 1 else "stay"
        if "local" in unselected[0]:
            lines.append(f"{counted(len(unselected), 'local issue')} {stay} without a twin: this sync config selects issues on GitHub alone.")
        else:
            lines.append(f"{counted(len(unselected), 'issue')} on GitHub {stay} without a local issue: this sync config selects local issues alone.")
    if relations:
        lines.append(f"It would change {counted(relations.count(True), 'relation')} on GitHub and {counted(relations.count(False), 'relation')} locally.")
    if posts or comments:
        lines.append(f"It would post {counted(len(posts), 'message')} to GitHub and bring in {counted(len(comments), 'comment')}.")
    if links["local"] or links["github"]:
        lines.append("To look at them first:")
        if links["local"]:
            lines.append(f"  on this machine  {links['local']}")
            if links.get("shown_too_many"):
                kept = links["cannot_leave_out"]
                which = " or ".join(part for part in (", ".join(kept[:-1]), kept[-1]) if part)
                lines.append(f"                   (also shows {counted(links['shown_too_many'], 'issue')} that a sync run would not create: a filter cannot leave out {which})")
            if links.get("not_shown"):
                twins, them = ("a twin", "it") if links["not_shown"] == 1 else ("twins", "them")
                lines.append(f"                   (does not show {counted(links['not_shown'], 'issue')} in the inbox that a sync run would create {twins} from: coduck issue list -q with this filter lists {them})")
        if links["github"]:
            lines.append(f"  on GitHub        {links['github']}")
    lines += [f"not an issue file: {file['path']}: {file['problem']}" for file in document["not_issue_files"]]
    if document["open_items"]:
        lines.append(f"A sync run would leave {counted(len(document['open_items']), 'open item')}:")
        lines += [f"  {line}{': ' + item['answer'] if item.get('answer') else ''}" for item in document["open_items"] for line in item_lines(item)]
    if document["creates_left"]:
        lines.append(f"{counted(document['creates_left'], 'create')} on GitHub {'is' if document['creates_left'] == 1 else 'are'} left for a later sync run.")
    return lines


# The last line of the report of a sync run that ends with 1, rule 824.
UNFINISHED = "A step that an earlier sync run left open could not be finished: this sync run ends with 1."


def message_words(named: Mapping) -> str:
    """Rule 833: the message that a failure of a post or the open item of one names, as a line holds it after the
    sync attribute; nothing for one that names none."""
    return f"  message {named['message']}" if named.get("message") else ""


def related(other: Mapping | None) -> tuple[str, ...]:
    """Rule 921: the other issue of a relation, a blocker or a parent, by the names a line holds it with: its
    local issue and its twin, each where there is one; none for no such issue."""
    return () if not other else tuple(str(one) for one in (other["local"], other["github"]) if one is not None)


def related_words(other: Mapping | None) -> str:
    """Rule 921: the other issue of a relation as the line of a failed step and a line of status hold it after the
    sync attribute; nothing for none."""
    return "".join(f"  {one}" for one in related(other))


def report_lines(report: Mapping, names: Mapping[str, str]) -> list[str]:
    """Rules 751, 756, 799 and 832: the report of a sync run as the lines coduck gh sync run prints: what it wrote
    to each side, what it created, the messages it posted, the comments it brought in and the edits of comments it
    took into their messages, the conflicts that arose, what stays local, the local parents that the sync leaves
    alone (rule 903), the changes of the pairs cache, what it
    skipped, what failed, the open items it left under their count, and the folder of open items, which the sync
    run wrote, in a line of its own as status prints it: also where no open item is left, since the folder alone
    holds the mark and the texts of a text that merged by lines and was written. Rule 921: the line of a step of a
    relation that failed names the blocker or the parent of that step after the sync attribute, by its local issue
    and its twin (`related_words`). Rule 922: the open item of `blocked-by` of a pair is counted once and has a
    line for each blocker it names (`item_lines`). Rule 950: the open item of a failure of `parent` names its
    parent in its line."""

    def pair(entry: Mapping) -> str:
        return "  ".join(str(one) for one in (entry.get("local"), entry.get("github")) if one is not None)

    lines = [f"sync run {report['run']} of {report['config']}"]
    lines += [f"  created on GitHub  {pair(one)}  in {one['where']}" for one in report["created"]["github"]]
    lines += [f"  created locally    {pair(one)}  in {one['where']}" for one in report["created"]["local"]]
    lines += [f"  pushed             {pair(one)}  {change_words(one, names)}" for one in report["pushed"]]
    lines += [f"  pulled             {pair(one)}  {change_words(one, names)}" for one in report["pulled"]]
    lines += [f"  posted             {pair(one)}  message {one['message']} as {one['comment']}" for one in report["posted"]]
    lines += [f"  received           {pair(one)}  {one['comment']} as message {one['message']}" for one in report["received"]]
    lines += [f"  edit taken         {pair(one)}  {one['comment']} into message {one['message']}" for one in report["edited"]]
    lines += [f"  conflict           {pair(one)}  {one['attribute']}" for one in report["conflicts"]]
    lines += [f"  stays local        {pair(one)}  {one['attribute']}: {value_words(one['attribute'], one['value'], names)}" for one in report["stays_local"]]
    lines += [f"  parent left local  {pair(one)}  {one['parent']}" for one in report["local_parents"]]
    lines += [f"  pair found         {pair(one)}" for one in report["edits"]]
    lines += [f"  twin moved         {one['local']}  from {one['from']} to {one['to']}" for one in report["moved"]]
    lines += [f"  renamed            from {one['from']} to {one['to']}  {one['github']}" for one in report["renamed"]]
    lines += [f"  pair dropped       {pair(one)}  ({one['why']})" for one in report["dropped"]]
    lines += [f"  left its sync sets {pair(one)}" for one in report["left"]]
    lines += [f"  skipped            {one['local']}: {one['why']}" for one in report["skipped"]]
    lines += [f"  failed             {one['step']}  {pair(one)}{'' if one['attribute'] is None else '  ' + str(one['attribute'])}{related_words(one.get('other'))}{message_words(one)}: {one['answer'] or 'the step stayed open'}" for one in report["failures"]]
    lines += [f"not an issue file: {file['path']}: {file['problem']}" for file in report["not_issue_files"]]
    if len(lines) == 1:
        lines.append("  nothing to write")
    if report["open_items"]:
        lines.append(f"{counted(len(report['open_items']), 'open item')}:")
        lines += [f"  {line}" for item in report["open_items"] for line in item_lines(item)]
    lines.append(f"folder: {report['folder']}")
    if report["creates_left"]:
        lines.append(f"{counted(report['creates_left'], 'create')} on GitHub {'is' if report['creates_left'] == 1 else 'are'} left for a later sync run.")
    lines.append(UNFINISHED if report["status"] == 1 else "Something is left: this sync run ends with 3." if report["status"] else "Nothing is left.")
    return lines


# The open items: the lines of the file STATUS, the texts of a pair whose text is open, and the document of status.

# The mark of each kind of open item, as the file STATUS of the folder of open items holds it.
MARKS = {"conflict": "C", "waits": "W", "failure": "F", "gone": "G", "not-issue-file": "H", "named-twice": "T"}
# The mark of what a sync run did, by the step of the sync log that says so: a text that merged by lines and was
# written, to both sides or to one, a sync attribute written to GitHub, one written locally, an issue created, and
# the twin field of a project written, which is a local write (rule 876).
DID = {"merged": "M", "write-github": ">", "write-local": "<", "create-github": "+", "create-local": "+", RECORD: "<"}
MARK_ORDER = (*MARKS.values(), "M", ">", "<", "+")
# What an open item holds, in the order the document of status gives it.
ITEM = ("kind", "local", "github", "attribute", "since")


def status_line(mark: str, local: str | None, github: str | None, attribute: str | None, *more: str) -> str:
    """Rule 756: one line of the file STATUS: the mark, the local issue, its twin and the sync attribute, each
    after a blank, with a hyphen where there is none. Rule 922: after them the blocker of a failure of `blocked-by`
    that names one, its local issue and its twin. Rule 950: or the parent that a failure of `parent` names."""
    return " ".join((mark, local or "-", github or "-", attribute or "-", *more))


def item_lines(item: Mapping) -> list[str]:
    """Rules 756 and 922: the lines of an open item of the document of a plan or of a report, as the file STATUS
    holds them: one, and for a failure of `blocked-by` that names its blockers one for each, with that blocker
    after the sync attribute, as `status` lists it. Rule 950: the line of a failure of `parent` that names its
    parent holds that parent after the sync attribute."""
    mark = MARKS.get(item["kind"], "?")
    return [status_line(mark, item["local"], item["github"], item["attribute"], *related(other)) for other in item.get("blockers") or (item.get("other"),)]


def by_name(refused: Sequence[Mapping]) -> list[Mapping]:
    """Rule 922: the failures of the blockers of one pair, each with its `blocker`, in the order of the names of
    the blockers."""
    return sorted(refused, key=lambda one: order(str(one["blocker"]["local"])))


def by_blocker(items: Sequence[Mapping], refused: Mapping[str, Sequence[Mapping]]) -> list[dict]:
    """Rule 922: the open items as coduck gh sync status and the file STATUS list them. The pair is one open item
    of `blocked-by`, however many of its blockers failed (rule 917), and it is listed once for each blocker whose
    failure is kept: `refused` holds those, by local issue, each with `blocker`, the local issue of the blocker and
    the twin it failed with, `answer`, the words it failed with, and `since`, the time it failed at, and each is
    the open item with those three, in the order of the names of the blockers. Every other open item, and one of
    `blocked-by` of which no failure is kept, stands as it is."""
    listed: list[dict] = []
    for item in items:
        kept = refused.get(str(item["local"]), ()) if (item["kind"], item["attribute"]) == ("failure", BLOCKED_BY) else ()
        listed += [dict(item) | dict(one) for one in by_name(kept)] or [dict(item)]
    return listed


def by_parent(items: Sequence[Mapping], parents: Mapping[str, Mapping[str, str | None]]) -> list[dict]:
    """Rule 950: the open items as coduck gh sync status and the file STATUS list them, each failure of `parent`
    with the parent that it names: `parents` holds those, by the local issue of the pair, each with `local` and
    `github`, and the open item of such a pair holds its one as `other`. Every other open item stands as it
    is."""
    return [dict(item) | ({"other": dict(parents[str(item["local"])])} if (item["kind"], item["attribute"]) == ("failure", PART_OF) and str(item["local"]) in parents else {}) for item in items]


def did_mark(entry: Mapping) -> str | None:
    """Rules 756 and 765: the mark of what a step of the sync log did, None for a step that has none: that of `DID`,
    and for a step of the project of a project sync that of a write of `projects`, to GitHub where its entry holds
    the login it was made under and else locally, as the report lists such a step (`report_json`). Rule 905: a
    step of the parent of a pair has the mark of a write of its side. Rule 916: so has a step of what blocks a
    pair. Rule 891: a step of any of the three that found its side as it was to leave it wrote nothing, which its
    last entry says in its answer, and has no mark, as it is in no list of a report."""
    if entry["step"] in MEMBERSHIP:
        return None if entry["answer"] is not None else ">" if entry["login"] is not None else "<"
    if entry["step"] in KIN or entry["step"] in BLOCKING:
        return None if entry["answer"] is not None else ">" if entry["step"] in (*KIN_ON_GITHUB, *BLOCKING_ON_GITHUB) else "<"
    return DID.get(entry["step"])


def status_lines(items: Sequence[Mapping], entries: Sequence[Mapping]) -> list[str]:
    """Rule 756: the lines of the file STATUS after a sync run: one for each open item it left, with the mark of its
    kind, and one for each thing it did, read from the entries of the sync log that it wrote, a step by its last
    entry and only where that says done: M for a text that merged by lines and was written, to both sides or to the
    one that held another text, which has no line of its writes, > for a sync attribute written to GitHub, < for one
    written locally, a step of the project of a project sync among them (`did_mark`), and + for an issue created.
    The lines stand pair by pair in the order of the local issues, and those of one pair by sync attribute and then
    by mark. Rule 922: an open item that names a blocker, as `by_blocker` gives the failure of one, has a line for
    that blocker, which names it after the sync attribute, and those of one pair stand in the order of the names
    of their blockers. Rule 950: an open item that names a parent, as `by_parent` gives the failure of one, names
    it after the sync attribute too."""

    def blocker(item: Mapping) -> tuple[str | None, str | None]:
        named = item.get("blocker") or item.get("other")
        return (named["local"], named["github"]) if named else (None, None)

    last = {entry["step_id"]: entry for entry in entries}
    did = [(mark, entry["local"], entry["github"], entry["attribute"], None, None) for entry in last.values() if entry["result"] == "done" and (mark := did_mark(entry)) is not None]
    merged = {(local, attribute) for mark, local, _, attribute, _, _ in did if mark == "M"}
    found = {(MARKS[item["kind"]], item["local"], item["github"], item["attribute"], *blocker(item)) for item in items}
    found |= {one for one in did if one[0] == "M" or (one[1], one[3]) not in merged}
    places = {attribute: at for at, attribute in enumerate((None, *ATTRIBUTES, PART_OF, BLOCKED_BY))}
    ordered = sorted(found, key=lambda one: (order(one[1] or ""), places.get(one[3], len(places)), MARK_ORDER.index(one[0]), one[2] or "", order(one[4] or "")))
    return [status_line(*one[:4], *(name for name in one[4:] if name is not None)) for one in ordered]


def text_sides(local: object, github: object, base: Base | None, merger: Merger) -> tuple[dict[str, str], bool]:
    """Rules 756 and 758: the four texts of a pair whose text is open, each in its form, and whether the two sides
    clash: the local text, the text on GitHub, the text of the sync base, and the merge by lines of the two over
    that base, with git's markers around each clash. A pair that has no sync base has an empty one, over which two
    texts that differ clash as a whole."""
    ours, theirs = syncvalues.text_form(local), syncvalues.text_form(github)
    was = "" if base is None else syncvalues.text_form(base.local)
    lines, clashes = merger(was, ours, theirs)
    return {"local": ours, "github": theirs, "base": was, "merged": syncvalues.text_form(lines)}, clashes > 0


def status_json(name: str, folder: str | None, items: Sequence[Mapping]) -> dict:
    """Rule 757: the document of coduck gh sync status -j: the sync config, its folder of open items, None where no
    sync run wrote one, and the open items that its last sync run left, each with its kind, its local issue, its
    twin, its sync attribute and since when it waits. Rule 833: the open item of a post that GitHub refused also
    holds the id of its message, where the item given holds one. Rule 922: the failure of one blocker, as
    `by_blocker` gives it, also holds that blocker, with its local issue and its twin, and the words it failed
    with, as `answer`. Rule 950: a failure of `parent` that names its parent, as `by_parent` gives it, also holds
    that parent, as `other`, with its local issue and its twin."""

    def more(item: Mapping) -> dict:
        blocker = {"blocker": dict(item["blocker"]), "answer": item.get("answer")} if item.get("blocker") else {}
        return ({"message": item["message"]} if item.get("message") else {}) | blocker | ({"other": dict(item["other"])} if item.get("other") else {})

    return {"format": DOCUMENT, "config": name, "folder": folder, "open_items": [{key: item[key] for key in ITEM} | more(item) for item in items]}
