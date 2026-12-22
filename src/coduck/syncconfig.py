"""The sync configs of the GitHub sync, rules 620 to 627. A sync config is a TOML file of format 1, registered under a
name, that says which local issues are synced with which issues on GitHub, and how: it is rooted in a product or in a
project, names its local issue store, a state repository of CoDuck or a folder of files, and holds the sync
attributes it syncs, its attribute value mappings and its filters. Here are the parse of its text (`parsed`), the
checks that need neither side (`checked`), of which the first is the schema
`stored/syncconfig/1/syncconfig.schema.json` written by hand (`shaped`), the config as a sync run reads it
(`Config`), its digest, the built-in table of states (`STATE_ROWS`), the check that two configs of one store map no
value differently (`clash`), the key of a local issue store, and the paths of a config for files. `BUILT` is the set
of sync attributes this version syncs, and a config that names another is refused. `RELATIONS` are the relations
between issues that a sync config can turn on under `sync.relations` (rules 900 and 913), each without the other:
`children` gives each pair one more sync attribute, `PART_OF`, and `blocked-by` one, `BLOCKED_BY`, neither of which
a `fields` names. Rules 938 to 940: the format holds three more keys and stays 1, and a sync run acts on each:
`create_with` of a side, the labels that every issue the sync creates there gets and that no merge carries
(`Config.create_with`), with what two sync configs of one store may not say of such a label (`label_clash`);
`select` under `[sync]`, on which side issues are selected for the sync (`SELECTS`, `Config.select`), which the sets
of a plan follow (`syncplan.sets`); and a parent issue that a project sync creates, which `create_parent_under`,
`create_parent_in` or both name on its side of GitHub (`PARENT_TO_CREATE`, `Config.create_parent_under`,
`Config.create_parent_in`, `Config.pairs_with_issue`), and which a sync run creates (rules 941 to 949). `folded` is
what a value is compared by, the name of a label and a login without regard to case (rules 810 and 811), here and in
the modules after this one. A refusal names its key (`Invalid`): the path of a value in the TOML, as
product.github.repo, with a row of a mapping and a value of a list by its number from 1. The module is pure, rule
582: it runs no git and reads no file, no clock and no setting, so the home folder that a path is expanded against is
passed in, and of CoDuck's modules it imports common, without its names that run git or read outside, model and
tasks alone."""

from __future__ import annotations

import datetime
import fnmatch
import hashlib
import json
import re
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from coduck import common

FORMAT = 1
ATTRIBUTES = ("title", "text", "state", "labels", "assignees", "milestone", "projects", "comments")
# The sync attributes a sync config can hold an attribute value mapping of.
MAPPED = ("state", "labels", "assignees", "milestone")
# What holds names that GitHub knows without regard to the case of their letters: the names of labels, and logins,
# which the assignees of an issue and the author that a filter names are.
CASELESS = ("labels", "assignees", "author")
BUILT: frozenset[str] = frozenset({"title", "text", "state", "labels", "assignees", "milestone", "projects", "comments"})
# Rule 900: the relations between issues that `sync.relations` can name, and the sync attribute that `children` adds
# to each pair, which issue the pair is a part of. It is no sync attribute of `fields`, a filter or a mapping.
# Rule 913: neither is the one that `blocked-by` adds, the set of issues that block the pair, under the same word.
RELATIONS = ("children", "blocked-by")
PART_OF = "parent"
BLOCKED_BY = "blocked-by"
POLL_INTERVAL = 300
LEAST_POLL_INTERVAL = 60
TEXT_MERGES = ("auto", "confirm")
# Rule 939: on which side issues are selected for the sync, the first where a sync config names none: on both
# sides, on the local side alone, or on the side of GitHub alone.
SELECTS = ("both", "local", "github")
# Rule 940: the keys by which the side of GitHub of a project sync names a parent issue to create, and the keys of
# which that side names one thing, a parent issue to create being one thing under either key or both.
PARENT_TO_CREATE = ("create_parent_under", "create_parent_in")
ROOTS = ("project", "parent", *PARENT_TO_CREATE)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
WILDCARD = re.compile(r"[*?\[]")
AT_LINE = re.compile(r" \(at line (\d+), column \d+\)$")
AT_END = " (at end of document)"
# What a path of create_in is checked with: the number of an issue on GitHub, of one digit and of several, and the
# words of a title in the three forms a caller makes them in, each with the words for the title that gives it.
NUMBERS = (1, 1234567)
SLUGS = {"words": "", "": " for a title with no letter of a to z and no digit", "2026": " for a title of digits alone"}


@dataclass(frozen=True)
class Row:
    """One row of an attribute value mapping: the local values and the values on GitHub that mean the same. The first
    value of each side is the one a sync run writes."""

    local: tuple[str, ...]
    github: tuple[str, ...]


@dataclass(frozen=True)
class Choice:
    """The values a filter names for a set of an issue, as its labels: the issue must hold every one of them, `all`
    in the sync config, where `every` holds, and else at least one, `any`."""

    every: bool
    values: tuple[str, ...]


@dataclass(frozen=True)
class Filter:
    """One filter of a sync config, that of both sides, the local one or the one of GitHub. A field that is None
    filters nothing; `state`, `milestone` and `author` each hold the values of which an issue must hold one."""

    state: tuple[str, ...] | None = None
    milestone: tuple[str, ...] | None = None
    labels: Choice | None = None
    assignees: Choice | None = None
    projects: Choice | None = None
    author: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Config:
    """A sync config as a sync run reads it. `data` is the TOML as read. `root` is product or project, and `store` is
    coduck or files. For CoDuck it names `product` or `project`, and in `create_product` the product a new local
    issue gets; for files `glob`, `create_path` and `archive`, each with its `~` expanded. On GitHub it names `repo`,
    or for a project sync one of `github_project` and `parent`, the parent issue whose direct sub-issues are the
    board (rule 873), and in `create_repo` the repository a new twin is made in, which is `repo`, or the repository
    of the parent issue, where the config names no other. `fields` holds the sync attributes that are synced, `rows`
    the rows of each attribute value mapping by its sync attribute, and `both`, `local` and `github` the three
    filters. `text_merge` is auto or confirm. `relations` holds the relations between issues that are synced (rules
    900 and 913), none where the sync config names none.

    Three more things came with rules 938 to 940. `create_with` (rule 938) holds, for each side,
    `github` and `local`, the labels that every issue the sync creates on that side gets, in the order of the file:
    a new twin those of `github`, a new local issue or a new file those of `local`, and none for a side that names
    no `create_with`. `checked` has made sure that each is one line that an issue holds as written, that it stands
    in its list once in every case, that no row of `rows["labels"]` names it on that side, and that no value of the
    filter of both sides stands for it on that side: the value itself locally, and on GitHub what `counterpart`
    gives for the value. So a sync run takes such a label as one with no counterpart on the other side, out of the
    merge of labels, and it is so for every sync config of the local issue store (`label_clash`). The
    filter of both sides can still hold a value that is spelled as a label of `create_with` of the side of GitHub,
    where a row carries that value to another label there, and the filter of a side can name any of them.
    `select` (rule 939) is on which side issues are selected for the sync, one of `SELECTS`: `both`, which a
    sync config that names none has, `local`, or `github`, the side of GitHub; on the side that selects nothing
    a sync set holds only issues that have a counterpart (`syncplan.sets`).

    For a project sync that creates its parent issue (rule 940), `create_parent_in` is the repository in which that
    issue is created, the one the sync config names or else the repository of `create_parent_under`, and
    `create_parent_under` is the issue under which it is created, as a sub-issue of it, None where it is created
    under no issue. Both are None for every other sync config. The file of such a sync config names neither
    `github_project` nor `parent`, and its `create_repo` is `create_in`, or else `create_parent_in`. Its parent
    issue is the issue that the twin field of its project names: what reads the sync config for a command gives it
    that issue as `parent`, from where it is a project sync with a parent issue, and leaves `parent` None while the
    field names no issue, which is while the sync has that issue still to create."""

    data: dict
    root: str
    store: str
    product: str | None
    project: str | None
    create_product: str | None
    glob: str | None
    create_path: str | None
    archive: str | None
    repo: str | None
    github_project: str | None
    create_repo: str
    username: str | None
    poll_interval: int
    fields: frozenset[str]
    rows: Mapping[str, tuple[Row, ...]]
    both: Filter
    local: Filter
    github: Filter
    since: datetime.date | None
    text_merge: str
    parent: str | None = None
    relations: frozenset[str] = frozenset()
    create_with: Mapping[str, tuple[str, ...]] = field(default_factory=lambda: {"github": (), "local": ()})
    select: str = SELECTS[0]
    create_parent_under: str | None = None
    create_parent_in: str | None = None

    @property
    def github_root(self) -> str | None:
        """Rule 873: what a project sync is rooted in on GitHub, as the sync config names it: its GitHub Project, or
        its parent issue. An issue on GitHub is in the project where this name stands among its `projects`, and the
        pairs cache, a failure and a step of the project name the side of GitHub by it. None for a product sync,
        and for a project sync that creates its parent issue (rule 940) while it has none: its file names no issue,
        and it is rooted in the issue that the twin field of its project names once it is read with that issue as
        `parent`."""
        return self.github_project or self.parent

    @property
    def pairs_with_issue(self) -> bool:
        """Rule 940: whether the sync config pairs its project with an issue on GitHub, the parent issue of rule
        873: true where it names that issue, `parent`, and where it names one to create, `create_parent_in`, whose
        issue is the one that the field `twin` of the project names once a sync run created it. What must know,
        before a local issue store is read, whether the project of a sync config has a pair of its own asks this,
        and not whether `parent` is set, which a parent issue to create leaves None."""
        return self.parent is not None or self.create_parent_in is not None


# The built-in table of states: the states of an issue in CoDuck and the issue statuses that GitHub's API names.
STATE_ROWS = (
    Row(("inbox",), ("Backlog",)),
    Row(("proposed",), ("Draft",)),
    Row(("todo", "paused"), ("Todo",)),
    Row(("in progress",), ("In progress", "In review")),
    Row(("complete",), ("Done",)),
    Row(("cancelled",), ("Not planned", "Duplicate")),
)


def folded(attribute: str, value: str) -> str:
    """Rules 810 and 811: what a value of a sync attribute, or the author that a filter names, is compared by: the
    name of a label and a login without regard to the case of their letters, as GitHub knows them, and every other
    value as it is written, a milestone and a state among them."""
    return value.casefold() if attribute in CASELESS else value


class Invalid(common.Refused):
    """A sync config that is refused, in words that name its key, as product.github.repo, or the line of an error in
    its TOML. `key` is that key, or the word line and the number of that line; it is empty for the sync config as a
    whole."""

    def __init__(self, words: str, key: str = "") -> None:
        super().__init__(words)
        self.key = key


# A check of the value at a key, which raises Invalid where the value does not fit.
Check = Callable[[str, object], None]


def parsed(text: str) -> dict:
    """Rule 620: the data of the TOML text of a sync config. A text that is no TOML is refused with the line of its
    error, the last line for a text that ends too early."""
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        said = str(error)
        found = AT_LINE.search(said)
        line = int(found[1]) if found else max(len(text.splitlines()), 1)
        why = said[: found.start()] if found else said.removesuffix(AT_END)
        raise Invalid(f"the sync config is no TOML, line {line}: {why}", f"line {line}") from None


def shown(value: object) -> str:
    """A value as a refusal shows it, in the form TOML writes it."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict | list):
        return "a table" if isinstance(value, dict) else "a list"
    return str(value)


def listed(names: tuple[str, ...] | list[str]) -> str:
    return ", ".join(names[:-1]) + " and " + names[-1]


def under(key: str, name: object) -> str:
    return f"{key}.{name}" if key else str(name)


def string(key: str, value: object) -> None:
    if not isinstance(value, str) or not value:
        raise Invalid(f"{key} must be a string that is not empty", key)


def fitting(pattern: str, what: str) -> Check:
    """The check of a string by a pattern of the schema. JSON Schema reads a pattern by ECMA 262, where its end is
    the end of the string, so the whole string must fit, a line ending at its end included."""
    whole = re.compile(pattern)

    def check(key: str, value: object) -> None:
        if not isinstance(value, str) or not whole.fullmatch(value):
            raise Invalid(f"{key} must be {what}: {shown(value)}", key)

    return check


def format_one(key: str, value: object) -> None:
    if isinstance(value, bool) or value != FORMAT:
        raise Invalid(f"{key} must be {FORMAT}, the one format this version reads: {shown(value)}", key)


def interval(key: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int | float) or (isinstance(value, float) and not value.is_integer()) or value < LEAST_POLL_INTERVAL:
        raise Invalid(f"{key} must be a whole number of seconds, {LEAST_POLL_INTERVAL} or more: {shown(value)}", key)


def day(value: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


def since(key: str, value: object) -> None:
    if not isinstance(value, str) or not DATE.fullmatch(value) or day(value) is None:
        raise Invalid(f'{key} must be a date in quotes, as "2026-01-31": {shown(value)}', key)


def text_merge(key: str, value: object) -> None:
    if not isinstance(value, str) or value not in TEXT_MERGES:
        raise Invalid(f"{key} must be {' or '.join(map(shown, TEXT_MERGES))}: {shown(value)}", key)


def select(key: str, value: object) -> None:
    """Rule 939: on which side issues are selected for the sync, one of `SELECTS`."""
    if not isinstance(value, str) or value not in SELECTS:
        raise Invalid(f"{key} must be {', '.join(map(shown, SELECTS[:-1]))} or {shown(SELECTS[-1])}: {shown(value)}", key)


def none_twice(key: str, items: list) -> None:
    for at, item in enumerate(items):
        if item in items[:at]:
            raise Invalid(f"{key} names {shown(item)} twice", key)


def attributes(key: str, value: object) -> None:
    if not isinstance(value, list):
        raise Invalid(f"{key} must be a list of sync attributes", key)
    for number, item in enumerate(value, start=1):
        if not isinstance(item, str) or item not in ATTRIBUTES:
            raise Invalid(f"{under(key, number)} must be a sync attribute, one of {listed(ATTRIBUTES)}: {shown(item)}", under(key, number))
    none_twice(key, value)


def relations(key: str, value: object) -> None:
    """Rules 900 and 913: the relations between issues that a sync config syncs: a list of those of `RELATIONS`,
    none of them twice."""
    if not isinstance(value, list):
        raise Invalid(f"{key} must be a list of relations", key)
    for number, item in enumerate(value, start=1):
        if not isinstance(item, str) or item not in RELATIONS:
            raise Invalid(f"{under(key, number)} must be a relation between issues that this version syncs, which is {' or '.join(RELATIONS)}: {shown(item)}", under(key, number))
    none_twice(key, value)


def values(key: str, value: object) -> None:
    if not isinstance(value, list):
        raise Invalid(f"{key} must be a list of values", key)
    for number, item in enumerate(value, start=1):
        string(under(key, number), item)
    if not value:
        raise Invalid(f"{key} must hold at least one value", key)
    none_twice(key, value)


def side(key: str, value: object) -> None:
    if isinstance(value, list):
        fits = bool(value) and all(isinstance(item, str) and item for item in value) and len(set(value)) == len(value)
    else:
        fits = isinstance(value, str) and value != ""
    if not fits:
        raise Invalid(f"{key} must be a value or a list of values, none of them empty and none twice", key)


def table(required: tuple[str, ...], checks: Mapping[str, Check], one: tuple[str, str] | None = None, with_it: tuple[str, str] | None = None, one_thing: Check | None = None) -> Check:
    """The check of a table of the schema, in the order the schema checks it: it holds the keys it must, it holds no
    key the schema does not name, it holds exactly one of two keys where the schema asks for that, or names one
    thing by the check `one_thing` where the schema asks for one of more than two, where it holds the first key of
    `with_it` it holds the second too, and each value it holds fits the check of its key, in the order the schema
    names the keys."""

    def check(key: str, value: object) -> None:
        if not isinstance(value, dict):
            raise Invalid(f"{key or 'a sync config'} must be a table", key)
        for name in required:
            if name not in value:
                raise Invalid(f"{under(key, name)} is missing", under(key, name))
        for name in value:
            if name not in checks:
                raise Invalid(f"{under(key, name)} is no key of a sync config of format {FORMAT}", under(key, name))
        if one is not None and len(held := [name for name in one if name in value]) != 1:
            raise Invalid(f"{key or 'a sync config'} holds one of {one[0]} and {one[1]}, and this one holds {'both' if held else 'neither'}", key)
        if one_thing is not None:
            one_thing(key, value)
        if with_it is not None and with_it[0] in value and with_it[1] not in value:
            raise Invalid(f"{under(key, with_it[1])} is missing", under(key, with_it[1]))
        for name, check_of in checks.items():
            if name in value:
                check_of(under(key, name), value[name])

    return check


def one_thing_on_github(key: str, value: object) -> None:
    """Rule 940: the side of GitHub of a project sync names one thing: a GitHub Project, a parent issue, or a parent
    issue to create, which `create_parent_under`, `create_parent_in` or both name. One that holds none of the four
    keys, or `project` or `parent` beside another of them, is refused, in words that list the keys it holds."""
    held = [name for name in ROOTS if isinstance(value, dict) and name in value]
    if len({PARENT_TO_CREATE if name in PARENT_TO_CREATE else name for name in held}) != 1:
        raise Invalid(f"{key} names one thing on GitHub, project, parent, or a parent issue to create with {' or '.join(PARENT_TO_CREATE)}, and this one names {listed(held) if held else 'none'}", key)


def rows(key: str, value: object) -> None:
    if not isinstance(value, list):
        raise Invalid(f"{key} must be a list of rows", key)
    for number, row in enumerate(value, start=1):
        ROW(under(key, number), row)


# The form of a GitHub Project and of an issue on GitHub as a sync config names them, which are the forms that the
# twin of a project takes (rule 870): issues.py, which stands before this module, holds the same two patterns.
PROJECT_FORM = r"(orgs|users)/[^/\s]+/projects/[1-9][0-9]*"
ISSUE_FORM = r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+#[1-9][0-9]*"
REPO = fitting(r"[^/\s]+/[^/\s]+", "a repository as OWNER/NAME")
GITHUB_PROJECT = fitting(PROJECT_FORM, "a GitHub Project as orgs/NAME/projects/NUMBER or users/NAME/projects/NUMBER")
PARENT = fitting(ISSUE_FORM, "an issue on GitHub as OWNER/NAME#NUMBER")
ROW = table(("local", "github"), {"local": side, "github": side})
ALL_OR_ANY = table((), {"all": values, "any": values}, one=("all", "any"))
FILTERS_BOTH: dict[str, Check] = {"state": values, "milestone": values, "labels": ALL_OR_ANY, "assignees": ALL_OR_ANY}
FILTERS_CODUCK = table((), FILTERS_BOTH | {"projects": ALL_OR_ANY})
FILTERS_GITHUB = table((), FILTERS_BOTH | {"projects": ALL_OR_ANY, "author": values})
# Rule 938: what every issue that the sync creates on a side gets, of which the format takes labels alone.
CREATE_WITH = table(("labels",), {"labels": values})
# The schema of format 1 as checks, each table with its keys in the order the schema names them.
SHAPE = table(
    ("format",),
    {
        "format": format_one,
        "product": table(
            ("github",),
            {
                "github": table(("repo",), {"repo": REPO, "create_in": REPO, "username": string, "poll_interval": interval, "filters": FILTERS_GITHUB, "create_with": CREATE_WITH}),
                "coduck": table(("product",), {"product": string, "create_in": string, "filters": FILTERS_CODUCK, "create_with": CREATE_WITH}),
                "files": table(("glob", "create_in"), {"glob": string, "create_in": string, "filters": table((), FILTERS_BOTH), "create_with": CREATE_WITH}),
            },
            one=("coduck", "files"),
        ),
        "project": table(
            ("github",),
            {
                "github": table(
                    (),
                    {
                        "project": GITHUB_PROJECT,
                        "parent": PARENT,
                        "create_parent_under": PARENT,
                        "create_parent_in": REPO,
                        "create_in": REPO,
                        "username": string,
                        "poll_interval": interval,
                        "filters": FILTERS_GITHUB,
                        "create_with": CREATE_WITH,
                    },
                    with_it=("project", "create_in"),
                    one_thing=one_thing_on_github,
                ),
                "coduck": table(("project",), {"project": string, "filters": FILTERS_CODUCK, "create_with": CREATE_WITH}),
                "files": table(("glob", "create_in", "archive"), {"glob": string, "create_in": string, "archive": string, "filters": table((), FILTERS_BOTH), "create_with": CREATE_WITH}),
            },
            one=("coduck", "files"),
        ),
        "sync": table(
            (),
            {
                "fields": attributes,
                "excluded_fields": attributes,
                "relations": relations,
                "value_mappings": table((), dict.fromkeys(MAPPED, rows)),
                "filters": table((), FILTERS_BOTH),
                "since": since,
                "text_merge": text_merge,
                "select": select,
            },
        ),
    },
    one=("product", "project"),
)


def shaped(data: dict) -> None:
    """Rule 620: the schema of format 1, written by hand. Data that the schema does not take is refused with the key
    of the first thing that does not fit, in the order jsonschema walks the schema: the path of the value, and after
    it the key that is missing, or the first key in the order of the file that the schema does not name."""
    SHAPE("", data)


def sided(value: str | list[str]) -> tuple[str, ...]:
    return (value,) if isinstance(value, str) else tuple(value)


def once_on_each_side(found: Mapping[str, tuple[Row, ...]]) -> None:
    """Rule 621: within one attribute value mapping, a value stands in one row only, on each side. Rules 810 and
    811: a label and an assignee that two rows name in two cases are one value in two rows, and the refusal names
    the other spelling."""
    for attribute, mapping in found.items():
        for where in ("local", "github"):
            seen: dict[str, tuple[int, str]] = {}
            for number, row in enumerate(mapping, start=1):
                for value in getattr(row, where):
                    if (held := seen.get(folded(attribute, value))) is not None:
                        key = f"sync.value_mappings.{attribute}.{number}.{where}"
                        other = "" if held[1] == value else f", as {shown(held[1])}, which is the same value without regard to case"
                        raise Invalid(f"{key}: {shown(value)} stands in row {held[0]} as well{other}, and a value stands in one row only on each side", key)
                seen.update({folded(attribute, value): (number, value) for value in getattr(row, where)})


def states_of_coduck(mapping: tuple[Row, ...]) -> None:
    """Rule 622: for CoDuck, a local value of a row of the attribute value mapping of state is one of the seven
    states."""
    states = [value for row in STATE_ROWS for value in row.local]
    for number, row in enumerate(mapping, start=1):
        for value in row.local:
            if value not in states:
                key = f"sync.value_mappings.state.{number}.local"
                raise Invalid(f"{key}: {shown(value)} is no state of an issue in CoDuck, whose states are {listed(states)}", key)


def labels_of_create_with(root: str, store: str, create_with: Mapping[str, tuple[str, ...]], mapping: tuple[Row, ...], both: Mapping[str, dict]) -> None:
    """Rule 938: a label that `create_with` of a side names has no counterpart on the other side, so the sync config
    says nothing else of it. Each side in turn, GitHub first, and each label in the order of its list: it stands in
    the list once in every case (rules 810 and 811); it is one line without control characters and without a blank
    at its ends, which is how an issue holds a label (`issues.line_value`), so that an issue gets the label as the
    sync config writes it; and no row of the attribute value mapping of labels names it on that side, in any case,
    since a row would give it a counterpart. Then each value of the filter of both sides, in the order of the
    file, for GitHub first and then for the local side: it stands for no label of `create_with` of that side,
    where on GitHub it stands for the label that a sync run writes there for it (`counterpart`) and on the local
    side for itself, since the filter would pass no issue of the other side by such a label; the refusal names the
    filter of that side alone, which compares a label as it is written. A value that a row carries to another
    label on GitHub than the one of `create_with` stands for none there, and is taken. `create_with` holds the
    labels by `github` and `local`, `mapping` the rows of the labels and `both` the filter of both sides as the
    file has it."""
    tables = {"github": f"{root}.github", "local": f"{root}.{store}"}
    for where, labels in create_with.items():
        seen: dict[str, str] = {}
        for number, label in enumerate(labels, start=1):
            key = f"{tables[where]}.create_with.labels.{number}"
            if (other := seen.get(folded("labels", label))) is not None:
                raise Invalid(f"{key}: {shown(label)} stands in the list as {shown(other)} as well, which is the same value without regard to case", key)
            seen[folded("labels", label)] = label
            if common.CONTROL.search(label) or label != label.strip():
                raise Invalid(f"{key} must be one line without control characters and without a blank at its ends: {shown(label)}", key)
            for at, row in enumerate(mapping, start=1):
                if folded("labels", label) in {folded("labels", name) for name in getattr(row, where)}:
                    raise Invalid(f"{key}: {shown(label)} stands in row {at} of sync.value_mappings.labels as well, and a label of create_with is out of the merge of labels, so no row gives it a counterpart", key)
    held = {where: {folded("labels", label) for label in labels} for where, labels in create_with.items()}
    for word, chosen in both.get("labels", {}).items():
        for number, value in enumerate(chosen, start=1):
            for where, written in (("github", counterpart(mapping, "labels", "local", value)), ("local", value)):
                if written is not None and folded("labels", written) in held[where]:
                    key = f"sync.filters.labels.{word}.{number}"
                    raise Invalid(f"{key}: {shown(value)} is a label of {tables[where]}.create_with, which no merge carries, so the filter of both sides passes no issue by it; name it under {tables[where]}.filters", key)


def expanded(path: str, home: Path) -> str:
    """A path of a sync config for files in the one form its text gives it: a `~` that starts it is the home folder,
    and a slash written twice, a slash at its end and a folder written as one dot are left out, so that two sync
    configs that write one folder in those ways name one local issue store. A folder written as two dots and a link
    stay as written, since only the file system tells what they name."""
    return str(home / path[2:].lstrip("/") if path.startswith("~/") else home if path == "~" else Path(path))


def rooted(key: str, written: str, path: str) -> None:
    """A path of a sync config for files starts at the root folder once its `~` is the home folder. A registered
    sync config is read wherever a command runs, so a path from the folder a command runs in would name another
    local issue store there, under one key."""
    if not Path(path).is_absolute():
        raise Invalid(f"{key} must start with / or with ~/, so that it names one folder wherever a command runs: {shown(written)}", key)


def made(create_path: str, number: int, slug: str) -> Path:
    return Path(create_path.replace("{number}", str(number)).replace("{slug}", slug))


def matches(glob: str, path: Path) -> bool:
    """Whether a pattern matches a path, segment by segment, as glob.glob reads a pattern that is not recursive: a
    star, a question mark and a set of characters stand within one segment, and a name that starts with a dot is
    matched only by a segment that starts with one."""
    wanted = Path(glob).parts
    return len(wanted) == len(path.parts) and all(fnmatch.fnmatchcase(part, segment) and (not part.startswith(".") or segment.startswith(".")) for segment, part in zip(wanted, path.parts, strict=True))


def new_files_are_selected(files: str, paths: Mapping[str, str]) -> None:
    """Rule 623: create_in holds {number}, since the words of a title can be empty and two titles can give the same
    words, and every path that create_in makes matches glob and lies outside archive. The number of an issue on
    GitHub has one digit or several, and the words of a title are letters, nothing or digits alone, so a path is
    made of each such number with each such words, and the first that does not fit is named. `files` is the key of
    the table of the files, and the paths have their `~` expanded."""
    key = f"{files}.create_in"
    if "{number}" not in paths["create_in"]:
        raise Invalid(f"{key} must hold {{number}}, the number of the issue on GitHub, since without it two issues can get one path", key)
    for number in NUMBERS:
        for slug, title in SLUGS.items():
            path = made(paths["create_in"], number, slug)
            if not matches(paths["glob"], path):
                raise Invalid(f"{key} makes a path as {path}{title}, which {files}.glob does not match", key)
            if "archive" in paths and Path(paths["archive"]) in path.parents:
                raise Invalid(f"{key} makes a path as {path}{title}, which lies in {files}.archive", key)


def a_parent_is_of_coduck(root: str, store: str, github: Mapping[str, object]) -> None:
    """Rule 873: a project sync whose side of GitHub is a parent issue has a project of CoDuck as its local side:
    the project itself is paired with the parent issue, and a folder of files has no title, no brief and no state
    of its own to pair with one. Rule 940: nor has it any to create a parent issue from, so a parent issue to
    create is refused in the same words, with the first of its keys that the sync config holds."""
    named = next((name for name in ("parent", *PARENT_TO_CREATE) if name in github), None)
    if store == "files" and named is not None:
        key = f"{root}.github.{named}"
        raise Invalid(f"{key}: a parent issue needs a project of CoDuck, whose title, brief and state are synced with it, and this sync config is for a folder of files; name the project under {root}.coduck, or a GitHub Project under {root}.github.project", key)


def relations_are_of_coduck(root: str, store: str, sync: Mapping[str, object]) -> None:
    """Rules 900 and 913: a sync config that names `relations` has issues of CoDuck as its local side: an issue of
    CoDuck names its children and the issues that block it in its file, and nothing says which file of a folder is
    a part of which or blocks which. The key is refused for a folder of files whatever it holds, a list of no
    relation among it."""
    if store == "files" and "relations" in sync:
        key = "sync.relations"
        raise Invalid(f"{key}: a relation between issues is synced for issues in CoDuck, which name their children and what blocks them, and this sync config is for a folder of files; leave {key} out, or name a product or a project of CoDuck under {root}.coduck", key)


def names_what_is_synced(store: str, fields: list[str], filters: Mapping[str, dict], mappings: dict) -> None:
    """Rules 624 and 625: a sync config for files names no comments in fields, since a file has no threads; and
    fields, the filters, each by the key of its table, and the attribute value mappings name no sync attribute that
    this version does not build. The author of a filter is no sync attribute."""
    if store == "files" and "comments" in fields:
        key = f"sync.fields.{fields.index('comments') + 1}"
        raise Invalid(f"{key}: comments are not synced for files, since a file has no threads", key)
    names = [(f"sync.fields.{number}", attribute) for number, attribute in enumerate(fields, start=1)]
    names += [(f"{key}.{attribute}", attribute) for key, held in filters.items() for attribute in held if attribute in ATTRIBUTES]
    names += [(f"sync.value_mappings.{attribute}", attribute) for attribute in mappings]
    for key, attribute in names:
        if attribute not in BUILT:
            raise Invalid(f"{key}: this version of CoDuck does not sync {attribute} yet", key)


def filter_of(found: dict) -> Filter:
    listings = {name: tuple(found[name]) for name in ("state", "milestone", "author") if name in found}
    choices = {name: Choice("all" in found[name], tuple(value for chosen in found[name].values() for value in chosen)) for name in ("labels", "assignees", "projects") if name in found}
    return Filter(listings.get("state"), listings.get("milestone"), choices.get("labels"), choices.get("assignees"), choices.get("projects"), listings.get("author"))


def checked(data: dict, home: Path) -> Config:
    """Rules 620 to 625: the sync config of the data of its TOML, with each `~` that starts a path of a sync config
    for files as the home folder given. It is refused where it does not fit the schema (620); where a value stands
    in two rows of one side of an attribute value mapping (621); for CoDuck, where a local value of a state row is
    none of the seven states (622); where a label of `create_with` stands in its list in two cases, is none that
    an issue holds as written, is named by a row of the labels on its side, or is what a value of the filter of
    both sides stands for on its side (938, `labels_of_create_with`); for files, where a path does not start at
    the root folder once its `~` is expanded, where create_in holds no {number} or a path that it makes does not
    match glob or lies in archive (623), or where fields names comments (624); where a parent issue, or one to
    create, is named for a folder of files (873 and 940); where
    a relation between issues is named for a folder of files (900); and where fields, a filter or an attribute value
    mapping names a sync attribute that this version does not build (625), in that order. What is synced is fields
    without
    excluded_fields; fields left out are what this version builds, without comments for files, and a product sync
    never syncs projects."""
    shaped(data)
    root = "product" if "product" in data else "project"
    store = "coduck" if "coduck" in data[root] else "files"
    local, github, sync = data[root][store], data[root]["github"], data.get("sync", {})
    mappings = sync.get("value_mappings", {})
    found = {attribute: tuple(Row(sided(row["local"]), sided(row["github"])) for row in mappings.get(attribute, ())) for attribute in MAPPED}
    once_on_each_side(found)
    if store == "coduck":
        states_of_coduck(found["state"])
    create_with = {where: tuple(held.get("create_with", {}).get("labels", ())) for where, held in (("github", github), ("local", local))}
    labels_of_create_with(root, store, create_with, found["labels"], sync.get("filters", {}))
    paths = {name: expanded(local[name], home) for name in ("glob", "create_in", "archive") if name in local} if store == "files" else {}
    if store == "files":
        for name, path in paths.items():
            rooted(f"{root}.files.{name}", local[name], path)
        new_files_are_selected(f"{root}.files", paths)
    a_parent_is_of_coduck(root, store, github)
    relations_are_of_coduck(root, store, sync)
    filters = {"sync.filters": sync.get("filters", {}), f"{root}.{store}.filters": local.get("filters", {}), f"{root}.github.filters": github.get("filters", {})}
    names_what_is_synced(store, sync.get("fields", []), filters, mappings)
    named = sync.get("fields", BUILT - ({"comments"} if store == "files" else set()))
    under = github.get("create_parent_under")
    created_in = github.get("create_parent_in") or (None if under is None else str(under).rpartition("#")[0])
    return Config(
        data=data,
        root=root,
        store=store,
        product=local.get("product") if store == "coduck" else None,
        project=local.get("project") if store == "coduck" else None,
        create_product=local.get("create_in", local["product"]) if (root, store) == ("product", "coduck") else None,
        glob=paths.get("glob"),
        create_path=paths.get("create_in"),
        archive=paths.get("archive"),
        repo=github.get("repo"),
        github_project=github.get("project"),
        create_repo=github.get("create_in", github.get("repo") or created_in or str(github.get("parent", "")).rpartition("#")[0]),
        username=github.get("username"),
        poll_interval=int(github.get("poll_interval", POLL_INTERVAL)),
        fields=frozenset(named) - frozenset(sync.get("excluded_fields", ())) - ({"projects"} if root == "product" else set()),
        rows=found,
        both=filter_of(filters["sync.filters"]),
        local=filter_of(local.get("filters", {})),
        github=filter_of(github.get("filters", {})),
        since=datetime.date.fromisoformat(sync["since"]) if "since" in sync else None,
        text_merge=sync.get("text_merge", TEXT_MERGES[0]),
        parent=github.get("parent"),
        relations=frozenset(sync.get("relations", ())),
        create_with=create_with,
        select=sync.get("select", SELECTS[0]),
        create_parent_under=under,
        create_parent_in=created_in,
    )


def digest(raw: bytes) -> str:
    """Rule 627: what a registered sync config is known by beside its name, the SHA-256 of the bytes of its file, in
    hex."""
    return hashlib.sha256(raw).hexdigest()


def counterpart(mapping: tuple[Row, ...], attribute: str, where: str, value: str) -> str | None:
    """What a sync run writes to the other side for a value of one side, local or github, under the rows of one sync
    config, None where the value has no counterpart: the first value of the other side of the row that names it;
    else, for state, the first value that the rows have left on the other side of the built-in row that names it;
    else the value itself, unless a row names that string on the other side, since the default counts as a built-in
    row for each value. Rules 810 and 811: a row names a label and an assignee in any case."""
    other = "github" if where == "local" else "local"
    for row in mapping:
        if folded(attribute, value) in {folded(attribute, name) for name in getattr(row, where)}:
            return getattr(row, other)[0]
    taken = {folded(attribute, name) for row in mapping for name in getattr(row, other)}
    if attribute != "state":
        return None if folded(attribute, value) in taken else value
    for row in STATE_ROWS:
        if value in getattr(row, where):
            return next((name for name in getattr(row, other) if name not in taken), None)
    return None


def clash(new: Config, other: Config) -> str | None:
    """Rule 626: the words of the first value that two sync configs of one local issue store map differently, None
    where they map every value alike. For each sync attribute that can have an attribute value mapping, in their
    order, it compares every local value and then every value of GitHub that a row of either names, and for state
    the built-in table names, each side in sorted order, by what a sync run writes to the other side for it. Rules
    810 and 811: a label and an assignee are one value in every case, and the two sync configs map one alike where
    what they write for it differs in case alone, which a sync run writes nowhere. The login that the reviewer's
    name stands for in CoDuck, username or the login that gh runs as, is no row and is not compared here, since
    gh's login is known to the caller alone."""
    for attribute in MAPPED:
        both = (new.rows.get(attribute, ()), other.rows.get(attribute, ()))
        for where, written in (("local", "the local value {} maps to {} on GitHub"), ("github", "the value {} on GitHub maps to {} locally")):
            built_in = STATE_ROWS if attribute == "state" else ()
            for value in sorted({name for mapping in (*both, built_in) for row in mapping for name in getattr(row, where)}):
                found = [counterpart(mapping, attribute, where, value) for mapping in both]
                if len({None if one is None else folded(attribute, one) for one in found}) > 1:
                    mapped = ["no value" if one is None else shown(one) for one in found]
                    return f"{attribute}: {written.format(shown(value), mapped[0])}, and to {mapped[1]} in the other sync config"
    return None


def label_at_odds(new: Config, other: Config) -> tuple[str, str] | None:
    """Rule 938: the first label that one of two sync configs of one local issue store names under `create_with`
    and that the other gives a counterpart, None where there is none: what of the new sync config holds the
    label, and the words of it. Such a label is out of the merge of labels on its side for every sync config of
    the store, since they share the pairs and the sync base, so the two are at odds where the other says
    otherwise, as one sync config is with itself (`labels_of_create_with`): a row of its labels names the label on
    that side, in any case, or a value of its filter of both sides stands for the label there, the value itself
    locally and on GitHub what its rows write for the value (`counterpart`). The labels of the new sync config are
    judged first, the side of GitHub before the local one, each label by the rows and then by the filter, and the
    words are the same whichever of the two names the label. A row that names it on the other side, the filter of
    one side and a second `create_with` that names it are no such thing. The new sync config holds the label as
    `create_with` where it names it there, and where the other one does, as `rows` or as `filter`, by which the
    new one gives it a counterpart."""
    for naming, carrying in ((new, other), (other, new)):
        mapping = carrying.rows.get("labels", ())
        both = () if carrying.both.labels is None else carrying.both.labels.values
        for where, said in (("github", "on GitHub"), ("local", "locally")):
            for label in naming.create_with[where]:
                held = folded("labels", label)
                words = f"labels: {shown(label)} {said} is a label of create_with in one of the two, which no merge carries, and"
                if any(held == folded("labels", name) for row in mapping for name in getattr(row, where)):
                    return "create_with" if naming is new else "rows", f"{words} a row of sync.value_mappings.labels of the other names it"
                written = (counterpart(mapping, "labels", "local", value) if where == "github" else value for value in both)
                if any(one is not None and held == folded("labels", one) for one in written):
                    return "create_with" if naming is new else "filter", f"{words} the filter of both sides of the other names it"
    return None


def label_clash(new: Config, other: Config) -> str | None:
    """Rule 938: the words of the first label by which two sync configs of one local issue store are at odds
    (`label_at_odds`), None where there is none."""
    found = label_at_odds(new, other)
    return None if found is None else found[1]


def store_key(config: Config, repository: str | None) -> str:
    """The key of the local issue store of a sync config: for CoDuck the state repository given, by its name, and
    for files the pattern and the archive, since the files of a pattern in and out of an archive are one store."""
    if config.store == "files":
        return f"files:{config.glob}|{config.archive or ''}"
    if repository is None:
        raise ValueError("the local issue store of a sync config for CoDuck is a state repository, and none is named")
    return f"coduck:{repository}"


def glob_root(glob: str) -> Path:
    """The folder a pattern starts from: its path up to the first segment that holds a wildcard, and for a pattern
    without one the folder of its file."""
    parts = Path(glob).parts
    first = next((at for at, part in enumerate(parts) if WILDCARD.search(part)), len(parts) - 1)
    return Path(*parts[:first])


def in_archive(config: Config, path: Path) -> bool:
    """Whether a path lies in the archive of a sync config for files, at any depth."""
    return config.archive is not None and Path(config.archive) in path.parents


def selects(config: Config, path: Path) -> bool:
    """Whether a path is one of the files of a sync config: its pattern matches it and it does not lie in its
    archive, whatever the pattern says."""
    return config.glob is not None and matches(config.glob, path) and not in_archive(config, path)


def new_path(config: Config, number: int, slug: str) -> Path:
    """The path of the file a sync config for files creates for an issue on GitHub: that of create_in, with the
    number of the issue for each {number} and the words of its title, which the caller made, for each {slug}."""
    if config.create_path is None:
        raise ValueError("a sync config for CoDuck makes no path of a file")
    return made(config.create_path, number, slug)
