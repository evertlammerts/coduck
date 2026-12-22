"""The side of GitHub of the GitHub sync, rules 685 to 698 and 850 to 853: every request it sends, built and
parsed here and run through gh.api, so that gh carries each one with the login the user gave it and CoDuck holds
no credential. It reads the login, a repository with its issue statuses, how many issues it has and its labels, the
issues that changed since a time and that a selection passes, the update times of issues by their node ids, one
issue by its number, its comments, and a GitHub Project with its items, all of them or those that a query selects
(rules 860 and 861), and of issues by their node ids the update time and the items of each (rule 862), the direct
sub-issues of an issue and the parent that an issue has (rule 874), which the read of an issue by its number names
too (rule 890), the parent of each issue of node ids (rule 904), and the issues that block each of them, with
their parents or alone (rule 915); and it creates an issue, updates one, sets its
issue status, adds and removes labels and assignees,
posts a comment, puts an item into a GitHub Project, archives it and brings it back, links an issue under a
parent issue and unlinks it (rule 875), and adds a blocker to an issue and removes one (rule 916). It sends no
request that deletes an issue, a comment or an item, none that
transfers an issue, and none that takes an issue from the parent it has.

An issue is read into the values of its sync attributes on GitHub: `title` and `text`, the body, each a string;
`state`, the node id of its issue status, or a word of syncvalues.PLAIN for an issue without one; `labels` and
`assignees`, each a frozenset; and `milestone`, the title or None. GitHub's REST API names an issue status by a
number and a name, and its GraphQL API by a node id and a name and by no number: its type of an issue status has
no field for one, and a query that names it is refused. So the class keeps the issue statuses of every repository
it met, reads those of a repository with one request the first time an issue of it names one, finds the issue
status of an issue in that list by its name, and reads the list once more where an issue names one that it lacks,
as one that was renamed, rules 679 and 813.

GitHub reads the owner and the name of a repository without regard to case, so two addresses that differ in case
alone are one issue. An answer that holds an issue at another place than the one asked for is a twin that moved
for a read, and a refusal for a write, which wrote nothing then.

A list comes in pages, and GitHub says where the next one is, rule 691: the first request of a list names no
page, and each one after it carries the query of the address that the answer before it named as the next page.
For the list of a repository's issues that is a cursor, and a page number deep into a long list is refused there.

A request that fails raises Passing where the failure goes away by itself and Refusal where it stays; a request
whose answer is one its method reads, as a 304 or the 404 of a login that cannot be assigned, raises neither."""

from __future__ import annotations

import contextlib
import json
import re
import time
import urllib.parse
from collections.abc import Callable, Collection, Generator, Mapping, Sequence
from dataclasses import dataclass

from coduck import gh
from coduck.gh import ApiAnswer
from coduck.syncplan import Remote
from coduck.syncvalues import PLAIN, Status

# An issue's address, OWNER/NAME#N, a GitHub Project as a sync config names one, and the place of an issue in an
# address of GitHub's API.
ADDRESS = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]*)")
PROJECT = re.compile(r"(orgs|users)/([A-Za-z0-9_.-]+)/projects/([1-9][0-9]*)")
PLACE = re.compile(r"/repos/([^/]+/[^/]+)/issues/([0-9]+)")
# One address of the header that names the pages around an answer, with what the header says of it.
LINKED = re.compile(r"<([^>]*)>([^<]*)")
# Rule 893: the addresses of GitHub's REST API that name one thing which a check of a registration reads: the login,
# a repository, and an issue by its number. An address with a query names a list or a search.
NAMED = re.compile(r"user|repos/[^/?]+/[^/?]+(?:/issues/[0-9]+)?")
# The address that gives the login of gh, with the scopes of that login in the headers of its answer.
ACCOUNT = "user"
PER_PAGE = 100
# The node ids that one query for the update times of issues carries at most, which is what GitHub takes.
NODES = 100
# How often a list of issues is read where its pages moved while it was read, before the look fails for now.
READS = 3
# Rule 861: a label and a login as a qualifier of a query of items may name one. GitHub answers a qualifier that it
# does not know with no item and no error, so a name in a form that was not tried on GitHub is never sent: a label
# that holds a double quote, which ends the quotes around it, or a comma, which stands between two labels, and a
# login of other letters than GitHub gives one.
QUOTABLE = re.compile(r'[^",]+')
LOGIN = re.compile(r"[A-Za-z0-9_-]+")
# The fields an update of an issue may carry: labels and assignees go as additions and removals, rule 695, and an
# issue status by a request of its own, rule 696.
UPDATED = frozenset({"title", "body", "state", "state_reason", "milestone"})
# What an item of a GitHub Project stands for, by its type in GitHub's schema.
ITEM_KINDS = {"ISSUE": "issue", "PULL_REQUEST": "pull request", "DRAFT_ISSUE": "draft"}
# The HTTP status a refusal of GitHub's GraphQL API stands for, by the type of its error; any other stands for 422.
REFUSED = {"NOT_FOUND": 404, "FORBIDDEN": 403, "INSUFFICIENT_SCOPES": 403}
STATUSES = "query SyncStatuses($owner: String!, $name: String!) { repository(owner: $owner, name: $name) { planningStatuses(first: 50) { nodes { id name category { key state stateReason } } } } }"
SET_STATUS = "mutation SyncSetStatus($issue: ID!, $status: ID!) { updateIssue(input: {id: $issue, statusId: $status}) { issue { id state stateReason } } }"
ORG_PROJECT = "query SyncOrgProject($owner: String!, $number: Int!) { organization(login: $owner) { projectV2(number: $number) { id title viewerCanUpdate } } }"
USER_PROJECT = "query SyncUserProject($owner: String!, $number: Int!) { user(login: $owner) { projectV2(number: $number) { id title viewerCanUpdate } } }"
ITEM = "pageInfo { hasNextPage endCursor } nodes { id isArchived type content { ... on Issue { id number updatedAt repository { nameWithOwner } } } }"
ITEMS = f"query SyncItems($project: ID!, $after: String) {{ node(id: $project) {{ ... on ProjectV2 {{ items(first: 100, after: $after) {{ {ITEM} }} }} }} }}"
# Rule 860: the list of the items that a query selects, which GitHub reads in the words of a filter of a project view.
ITEMS_SELECTED = f"query SyncItems($project: ID!, $after: String, $query: String!) {{ node(id: $project) {{ ... on ProjectV2 {{ items(first: 100, after: $after, query: $query) {{ {ITEM} }} }} }} }}"
ISSUE_ITEMS = "query SyncIssueItems($issue: ID!) { node(id: $issue) { ... on Issue { projectItems(first: 50, includeArchived: true) { nodes { id isArchived project { id } } } } } }"
UPDATE_TIMES = "query SyncUpdateTimes($ids: [ID!]!) { nodes(ids: $ids) { ... on Issue { id number updatedAt repository { nameWithOwner } } } }"
MEMBERSHIPS = "query SyncMemberships($ids: [ID!]!) { nodes(ids: $ids) { ... on Issue { id number updatedAt repository { nameWithOwner } projectItems(first: 50, includeArchived: true) { nodes { id isArchived project { id } } } } } }"
ADD_ITEM = "mutation SyncAddItem($project: ID!, $content: ID!) { addProjectV2ItemById(input: {projectId: $project, contentId: $content}) { item { id } } }"
ARCHIVE_ITEM = "mutation SyncArchiveItem($project: ID!, $item: ID!) { archiveProjectV2Item(input: {projectId: $project, itemId: $item}) { item { id } } }"
UNARCHIVE_ITEM = "mutation SyncUnarchiveItem($project: ID!, $item: ID!) { unarchiveProjectV2Item(input: {projectId: $project, itemId: $item}) { item { id } } }"
# Rules 874 and 875: the parent that an issue has, and the two writes that link an issue under a parent and unlink
# it, each by the node ids of the two and answered with the parent the sub-issue has after. GitHub has a field that
# takes an issue from the parent it has, and no request here names it.
PARENT = "query SyncParent($issue: ID!) { node(id: $issue) { ... on Issue { parent { id number repository { nameWithOwner } } } } }"
# Rule 904: the parent of each issue of node ids, which a look of a sync config that syncs the children of an issue
# asks for: linking and unlinking move no update time, so no list shows a changed relation.
PARENTS = "query SyncParents($ids: [ID!]!) { nodes(ids: $ids) { ... on Issue { id parent { id number repository { nameWithOwner } } } } }"
ADD_SUB_ISSUE = "mutation SyncAddSubIssue($parent: ID!, $child: ID!) { addSubIssue(input: {issueId: $parent, subIssueId: $child}) { issue { id } subIssue { id parent { id } } } }"
REMOVE_SUB_ISSUE = "mutation SyncRemoveSubIssue($parent: ID!, $child: ID!) { removeSubIssue(input: {issueId: $parent, subIssueId: $child}) { issue { id } subIssue { id parent { id } } } }"
# Rule 915: the issues that block each issue of node ids, the first `BLOCKERS` of each with whether there are more:
# in the request that asks for the parent of each, for a sync config that syncs the children too, or in one of that
# kind that asks for nothing else. Adding a blocker moves no update time, so no list shows it. An issue that more
# issues block is asked about by itself, in pages after a cursor.
BLOCKERS = 50
BLOCKED_BY_FIELD = f"blockedBy(first: {BLOCKERS}) {{ nodes {{ id number repository {{ nameWithOwner }} }} pageInfo {{ hasNextPage }} }}"
PARENTS_AND_BLOCKERS = f"query SyncParents($ids: [ID!]!) {{ nodes(ids: $ids) {{ ... on Issue {{ id parent {{ id number repository {{ nameWithOwner }} }} {BLOCKED_BY_FIELD} }} }} }}"
BLOCKERS_ALONE = f"query SyncBlockedBy($ids: [ID!]!) {{ nodes(ids: $ids) {{ ... on Issue {{ id {BLOCKED_BY_FIELD} }} }} }}"
BLOCKERS_OF = "query SyncBlockedByOf($issue: ID!, $after: String) { node(id: $issue) { ... on Issue { blockedBy(first: 100, after: $after) { nodes { id number repository { nameWithOwner } } pageInfo { hasNextPage endCursor } } } } }"
# Rule 916: the two writes that add a blocker to an issue and remove one, each by the node ids of the two issues.
ADD_BLOCKER = "mutation SyncAddBlockedBy($issue: ID!, $blocker: ID!) { addBlockedBy(input: {issueId: $issue, blockingIssueId: $blocker}) { issue { id } blockingIssue { id } } }"
REMOVE_BLOCKER = "mutation SyncRemoveBlockedBy($issue: ID!, $blocker: ID!) { removeBlockedBy(input: {issueId: $issue, blockingIssueId: $blocker}) { issue { id } blockingIssue { id } } }"
# Rule 916: the words by which GitHub's refusal of a blocker says that the issue has that blocker already.
TAKEN_ALREADY = "has already been taken"


@dataclass(frozen=True)
class Read:
    """One issue read by its number. `kind` is ok, same where the answer was not modified, moved with where the
    issue went in `moved_to`, gone, or unreadable, with the HTTP status and the words of GitHub's answer in
    `status` and `answer`, or, for a pull request, words that say so. A moved issue is given as it is at its new
    place, None where it cannot be read there. Rule 890: `parent` is the parent that the answer names for the
    issue, by its address, None for an issue that is a sub-issue of none and for an answer that holds no issue, as
    one that was not modified. `title` is the title of a pull request that was asked for as an issue. Rule 947:
    `sub_issues` is how many sub-issues the answer says the issue holds, None for an answer that holds no issue or
    no such count."""

    kind: str
    issue: Remote | None
    etag: str | None
    moved_to: str | None
    status: int | None = None
    answer: str | None = None
    parent: str | None = None
    title: str | None = None
    sub_issues: int | None = None


@dataclass(frozen=True)
class Blocker:
    """Rule 915: an issue that blocks another, as GitHub names it now: its node id, which stays where the issue is
    moved to another repository, and its address."""

    node_id: str
    address: str


@dataclass(frozen=True)
class Selection:
    """Rule 850: what one list of the issues of a repository asks for beside a time, in the parameters that
    GitHub's list takes: the labels of which an issue holds every one, the number of its milestone, one login that
    is assigned to it, the login that created it, and its state, open, closed or all. GitHub reads a label and a
    login without regard to case. One that names nothing but every state asks for the whole list."""

    labels: tuple[str, ...] = ()
    milestone: int | None = None
    assignee: str | None = None
    creator: str | None = None
    state: str = "all"

    def query(self) -> dict[str, str]:
        """The parameters of the list that this selection gives, each one it names."""
        named = {"labels": ",".join(self.labels), "milestone": None if self.milestone is None else str(self.milestone), "assignee": self.assignee, "creator": self.creator}
        return {"state": self.state} | {key: value for key, value in named.items() if value}


@dataclass(frozen=True)
class Listing:
    """The issues of a repository that changed since a time: whether the answer was not modified, the issues, the
    tag to send with the first page of the next look, and the time of the newest change. The tag is None where
    the first page was full: a later change then shows on another page, and the next look must read them all. The
    direct sub-issues of an issue are given so too (rule 874), with no time."""

    same: bool
    issues: tuple[Remote, ...]
    etag: str | None
    newest: str | None


@dataclass(frozen=True)
class Comment:
    """A comment on an issue on GitHub. `address` is the address of its page."""

    id: int
    address: str
    author: str
    created: str
    updated: str
    body: str


@dataclass(frozen=True)
class Item:
    """An item of a GitHub Project. `kind` is issue, pull request or draft, and `address`, `node_id` and `updated`
    are the address, the node id and the update time of its issue, None for any other kind."""

    id: str
    archived: bool
    kind: str
    address: str | None
    node_id: str | None
    updated: str | None


@dataclass(frozen=True)
class Membership:
    """Rule 862: an issue that was asked about by its node id: its address now, its update time, and its item in
    each GitHub Project that holds one, archived ones too, by the node id of the project."""

    address: str
    updated: str
    items: Mapping[str, Item]


@dataclass(frozen=True)
class Repository:
    """A repository on GitHub as the login of gh sees it: whether it is private, whether the login may push to it
    and triage its issues, and whether it has issues."""

    name: str
    private: bool
    push: bool
    triage: bool
    has_issues: bool


# The selection that asks for the whole list of a repository's issues.
WHOLE = Selection()


class Refusal(Exception):
    """A request that GitHub refused, with the HTTP status and the words of its answer: a failure that stays until
    something changes. Rule 924: `stated` says whether its words name that status. GitHub answers a request of
    its GraphQL API that it refuses with 200 and an error, and the status of such a refusal is the one its type
    stands for (`REFUSED`), by which the sync judges it as it judges any other: GitHub never gave it, so the
    words of that one refusal name no status, and `GitHub.asked` alone makes it. Every other names its status:
    the one that GitHub gave, and for a refusal that the sync makes itself, of an answer that does not hold what
    was asked for or what was sent, or of a write that it never sends, the one by which the sync judges it."""

    status: int
    answer: str
    stated: bool

    def __init__(self, status: int, answer: str, stated: bool = True) -> None:
        self.status = status
        self.answer = answer
        self.stated = stated
        super().__init__(self.said())

    def said(self, who: str = "GitHub", then: str = ":") -> str:
        """Rule 924: the refusal in words, after who refused: `answered`, the status and what was answered, with
        `then` between the two, and for the refusal of a request that GitHub answered with 200 and an error
        `refused:` and what GitHub said."""
        return f"{who} answered {self.status}{then} {self.answer}" if self.stated else f"{who} refused: {self.answer}"


class Passing(Exception):
    """A request that failed in a way that goes away: gh did not reach GitHub, or GitHub answered a status of 500
    or more, 429 or a rate limit."""

    answer: str

    def __init__(self, answer: str) -> None:
        super().__init__(answer)
        self.answer = answer


def words(answer: ApiAnswer) -> str:
    """What GitHub said in an answer that is no success, in one line: its message, then what each of its errors
    names, its own message or its field and its code."""
    body = answer.body
    if isinstance(body, str) and body.strip():
        return " ".join(body.split())[:500]
    if not isinstance(body, dict):
        return f"HTTP {answer.status}"
    errors = body.get("errors")
    named = []
    for error in errors if isinstance(errors, list) else []:
        if isinstance(error, dict):
            named.append(str(error.get("message") or " ".join(str(error[key]) for key in ("field", "code") if key in error)))
        elif isinstance(error, str):
            named.append(error)
    said = [str(body["message"])] if body.get("message") else []
    told = ", ".join(one for one in named if one)
    return " ".join(": ".join([*said, *([told] if told else [])]).split())[:500] or f"HTTP {answer.status}"


def failure(answer: ApiAnswer) -> Refusal | Passing:
    """The failure an answer stands for: one that goes away for a status of 500 or more, 429, and a 403 that names
    a rate limit; one that stays for any other."""
    said = words(answer)
    if answer.status >= 500 or answer.status == 429 or (answer.status == 403 and "rate limit" in said.lower()):
        return Passing(f"GitHub answered {answer.status}: {said}")
    return Refusal(answer.status, said)


def writes(method: str, path: str, body: object) -> bool:
    """Whether a request writes to GitHub: any but a GET and a query of GraphQL."""
    asked = body.get("query") if isinstance(body, dict) else None
    return method != "GET" and not (path == "graphql" and isinstance(asked, str) and asked.lstrip().startswith("query"))


def paced(call: Callable[..., ApiAnswer], pause: Callable[[], float]) -> Callable[..., ApiAnswer]:
    """Rule 694: the call, which after each request that writes to GitHub, answered or not, waits the seconds that
    pause gives then, so that the next request starts no sooner."""

    def waited(method: str, path: str, body: object | None = None, headers: Mapping[str, str] | None = None) -> ApiAnswer:
        try:
            return call(method, path, body, headers)
        finally:
            if writes(method, path, body):
                time.sleep(pause())

    return waited


def names_one_thing(method: str, path: str, body: object) -> bool:
    """Rule 893: whether a request reads one thing by its name, as each check of a registration does: the login,
    a repository, an issue by its number, the issue statuses of a repository, or a GitHub Project. A list, a
    search and a count are none: whoever asks for one wants what is there now."""
    if method == "GET":
        return NAMED.fullmatch(path) is not None
    return method == "POST" and path == "graphql" and isinstance(body, dict) and body.get("query") in (STATUSES, ORG_PROJECT, USER_PROJECT)


def reads(method: str, path: str, body: object) -> bool:
    """Whether a request reads and writes nothing: a GET, and a query of GitHub's GraphQL API, which is no
    mutation."""
    if method == "GET":
        return True
    return method == "POST" and path == "graphql" and isinstance(body, dict) and str(body.get("query", "")).lstrip().startswith("query")


class Remembered:
    """Rule 893: gh.api, or the call given, as a call that sends the request of a check once: a request that reads
    one thing by its name (`names_one_thing`) and carries no tag is answered from what GitHub answered an earlier
    one with the same address and body, where that was a success: a status below 300 and, since GitHub answers a
    query of GraphQL that failed with 200 too, a body that holds no errors. Every other request is sent: one that
    writes, a list, a search, a read with a tag, and one that failed before. What it remembers is what GitHub held
    when it was asked, which may be another thing by now: so one is shared by the checks of a command that follow
    each other, checks that are there to find what changed take a new one, and `forget` empties it, or forgets the
    answers that a caller names alone, as those that one read used (`noting`). Rule 931: with `every`, it answers
    so every request that reads and carries no tag, a list, a search and a count among them, which is for coduck
    gh sync setup before its yes, where nothing is read twice."""

    def __init__(self, call: Callable[..., ApiAnswer] = gh.api, every: bool = False) -> None:
        self.call = call
        self.every = every
        self.answers: dict[str, ApiAnswer] = {}
        self.noted: set[str] | None = None

    def __call__(self, method: str, path: str, body: object | None = None, headers: Mapping[str, str] | None = None) -> ApiAnswer:
        if headers or not (names_one_thing(method, path, body) or (self.every and reads(method, path, body))):
            return self.call(method, path, body, headers)
        asked = self.key(path, body)
        if self.noted is not None:
            self.noted.add(asked)
        if asked not in self.answers:
            answer = self.call(method, path, body, headers)
            if answer.status >= 300 or (isinstance(answer.body, dict) and answer.body.get("errors")):
                return answer
            self.answers[asked] = answer
        return self.answers[asked]

    @staticmethod
    def key(path: str, body: object | None = None) -> str:
        """The key of `answers` under which the answer to a request of that address and body is kept."""
        return json.dumps([path, body], sort_keys=True)

    def forget(self, asked: Collection[str] | None = None) -> None:
        """Forgets every answer, so that each request is sent once more; or, of the answers it holds, those alone
        that the caller names by their keys in `answers`, so that nothing else is sent a second time."""
        for one in list(self.answers) if asked is None else asked:
            self.answers.pop(one, None)

    @contextlib.contextmanager
    def noting(self) -> Generator[set[str]]:
        """The keys in `answers` of what the requests inside the block ask for, each whether it is answered from
        what is held or sent: a caller that cannot use what the block read forgets those, and so also an answer
        that was held before the block began."""
        outer = self.noted
        noted: set[str] = set()
        self.noted = noted
        try:
            yield noted
        finally:
            self.noted = outer
            if outer is not None:
                outer |= noted


@contextlib.contextmanager
def reading(status: int = 200) -> Generator[None]:
    """An answer of another shape than GitHub documents is a refusal, in place of the error of the read."""
    try:
        yield
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        raise Refusal(status, f"the answer of GitHub cannot be read: {type(error).__name__}: {error}") from None


def held(answer: ApiAnswer) -> dict:
    """The object that the body of an answer holds."""
    if not isinstance(answer.body, dict):
        raise Refusal(answer.status, "the answer of GitHub cannot be read: its body is no object")
    return answer.body


def entries(answer: ApiAnswer) -> list:
    """The list that the body of an answer holds."""
    if not isinstance(answer.body, list):
        raise Refusal(answer.status, "the answer of GitHub cannot be read: its body is no list")
    return answer.body


def issue_path(address: str) -> str:
    found = ADDRESS.fullmatch(address)
    if found is None:
        raise ValueError(f"no address of an issue on GitHub: {address}")
    return f"repos/{found[1]}/issues/{found[2]}"


def place_of(found: Mapping[str, object]) -> str:
    """The address of the issue that an answer holds."""
    return f"{str(found['repository_url']).rpartition('/repos/')[2]}#{found['number']}"


def same_place(one: str, other: str) -> bool:
    """Whether two addresses name one issue: GitHub reads an owner and a repository without regard to case."""
    return one.casefold() == other.casefold()


def named(nodes: Sequence[Mapping]) -> tuple[Blocker, ...]:
    """Rule 915: the issues that GraphQL lists as blocking an issue, each with its node id and its address."""
    return tuple(Blocker(str(one["id"]), f"{one['repository']['nameWithOwner']}#{one['number']}") for one in nodes)


def parent_named(found: Mapping[str, object]) -> str | None:
    """Rule 890: the parent that the answer for an issue names, by its address: GitHub's REST API gives an issue
    that is a sub-issue the address of its parent in its API, under `parent_issue_url`, and an issue that is a
    sub-issue of none no such key."""
    place = PLACE.search(str(found.get("parent_issue_url") or ""))
    return None if place is None else f"{place[1]}#{place[2]}"


def sub_issues_counted(found: Mapping[str, object]) -> int | None:
    """Rule 947: how many sub-issues the answer for an issue says it holds: GitHub's REST API gives the count
    under `sub_issues_summary`, as `total`; None for an answer that holds none."""
    summary = found.get("sub_issues_summary")
    total = summary.get("total") if isinstance(summary, Mapping) else None
    return total if isinstance(total, int) and not isinstance(total, bool) else None


def written(address: str, found: dict) -> dict:
    """The issue that answers a write to the address. GitHub answers a write to a transferred issue with 301, and
    a gh that follows that answer with a read gives the issue at its new place, where nothing was written: that
    is refused as the 301 itself is."""
    there = place_of(found)
    if not same_place(there, address):
        raise Refusal(301, f"the issue moved to {there}")
    return found


def plain(found: Mapping[str, object]) -> str:
    """The state of an issue without an issue status: open, or closed with its reason, completed where it has
    none."""
    if found.get("state") != "closed":
        return PLAIN[0]
    reason = found.get("state_reason")
    return f"closed:{reason}" if f"closed:{reason}" in PLAIN else PLAIN[1]


def next_page(answer: ApiAnswer) -> str | None:
    """Rule 691: the query of the address that the header of a list's answer names as the page after it, as GitHub
    wrote it, None where the header names none."""
    return next((urllib.parse.urlsplit(address).query for address, said in LINKED.findall(answer.headers.get("link", "")) if 'rel="next"' in said), None)


def item_query(labels: Sequence[Sequence[str]] = (), state: str = "all", assignees: Sequence[Sequence[str]] = (), milestones: Sequence[str] = ()) -> str | None:
    """Rules 860 and 861: the query of a list of the items of a GitHub Project that selects the items which hold a
    label of each group of labels, are in the state, open or closed, where it is not all, are assigned to a login
    of each group of logins, and are in one of the milestones: one `label:` for each group, with its names in
    quotes and commas between them, then `is:open` or `is:closed`, then one `assignee:` for each group, with its
    logins and commas between them, then one `milestone:` with the titles in quotes and commas between them. These
    are the qualifiers that were tried on GitHub, and no other is ever sent, since GitHub answers one that it does
    not know with no item and no error. None where nothing is given, which asks for the whole list, and ValueError
    for a label or a title that cannot be named (`QUOTABLE`), a login that cannot be (`LOGIN`), an empty group and
    a state that is none of the three."""
    quoted, logins = [*labels, *([milestones] if milestones else [])], assignees
    if state not in ("open", "closed", "all") or not all(group and all(QUOTABLE.fullmatch(name) for name in group) for group in quoted) or not all(group and all(LOGIN.fullmatch(login) for login in group) for group in logins):
        raise ValueError(f"no labels, state, assignees and milestones that a query of items can name: {labels!r}, {state!r}, {assignees!r}, {milestones!r}")
    words = [
        *("label:" + ",".join(f'"{name}"' for name in group) for group in labels),
        *([] if state == "all" else [f"is:{state}"]),
        *("assignee:" + ",".join(group) for group in assignees),
        *(["milestone:" + ",".join(f'"{title}"' for title in milestones)] if milestones else []),
    ]
    return " ".join(words) or None


class GitHub:
    """GitHub as the GitHub sync reaches it: one method per request, each sent through the call given, gh.api
    unless a caller wraps it, as paced does. It keeps the login, and the issue statuses of each repository it met."""

    def __init__(self, call: Callable[..., ApiAnswer] = gh.api) -> None:
        self.call = call
        self.account: tuple[str, frozenset[str] | None] | None = None
        self.lists: dict[str, tuple[Status, ...] | None] = {}
        self.anew: dict[str, tuple[Status, ...] | None] = {}
        # The issue statuses that an issue named and that the list of its repository, read after that, lacked.
        self.lacked: set[tuple[str, object]] = set()

    def sent(self, method: str, path: str, body: object | None = None, headers: Mapping[str, str] | None = None, taken: Sequence[int] = ()) -> ApiAnswer:
        """Rule 685: one request through gh, answered with a status below 300 or one of those the caller takes; any
        other answer, and a gh that got none, is a failure. A gh that has no login for GitHub is neither kind of
        failure: gh.NoLogin refuses the command as it is, and no caller here takes it (rule 827)."""
        try:
            answer = self.call(method, path, body, headers)
        except gh.Unreached as error:
            raise Passing(str(error)) from None
        if answer.status < 300 or answer.status in taken:
            return answer
        raise failure(answer)

    def asked(self, query: str, variables: Mapping[str, object], taken: Sequence[str] = ()) -> dict:
        """One operation of GitHub's GraphQL API: its data, or the failure its errors stand for, but for an error
        of a type that the caller takes, beside which GitHub gives the data of the rest. Rule 924: such a refusal
        came with 200, so it holds the status that its type stands for as one that GitHub did not give."""
        answer = self.sent("POST", "graphql", {"query": query, "variables": dict(variables)})
        body = held(answer)
        errors = [error for error in body.get("errors") or [] if isinstance(error, dict) and str(error.get("type")) not in taken]
        if errors:
            said = "; ".join(str(error.get("message") or error.get("type") or "an error") for error in errors)
            kinds = [str(error.get("type")) for error in errors]
            if "RATE_LIMITED" in kinds:
                raise Passing(f"GitHub answered: {said}")
            raise Refusal(next((REFUSED[kind] for kind in kinds if kind in REFUSED), 422), said, stated=False)
        if not isinstance(body.get("data"), dict):
            raise Refusal(answer.status, "the answer of GitHub cannot be read: it holds no data")
        return body["data"]

    def answers(self, path: str, query: Mapping[str, str], headers: Mapping[str, str] | None = None, taken: Sequence[int] = ()) -> Generator[ApiAnswer]:
        """Rule 691: the answers to a list, page by page, for as long as one names a page after it. The first
        request carries the query and the headers given and names no page. Each one after it carries the query of
        the address that the answer before it named as the next page, with the same path: GitHub names the next
        page of some lists by a cursor and refuses a page number deep into a long one, so no page is counted
        here. An answer that names as the next page a request already sent for this list is refused, since nothing
        else would end the read."""
        asked: str | None = urllib.parse.urlencode(query)
        before: set[str] = set()
        while asked is not None:
            answer = self.sent("GET", f"{path}?{asked}", None, headers, taken)
            yield answer
            before.add(asked)
            asked, headers = next_page(answer), None
            if asked in before:
                raise Refusal(answer.status, "the answer of GitHub cannot be read: it names as the next page one that was asked for already")

    def pages(self, path: str, query: Mapping[str, str]) -> list:
        """Every entry of a list, page by page."""
        return [entry for answer in self.answers(path, query) for entry in entries(answer)]

    def login(self) -> str:
        """The login gh runs as, asked once."""
        if self.account is None:
            answer = self.sent("GET", ACCOUNT)
            scopes = answer.headers.get("x-oauth-scopes")
            with reading(answer.status):
                self.account = (str(held(answer)["login"]), None if scopes is None else frozenset(scope.strip() for scope in scopes.split(",") if scope.strip()))
        return self.account[0]

    def scopes(self) -> frozenset[str] | None:
        """The scopes of the login of gh, as the answer that gave the login named them, None where it named none."""
        self.login()
        assert self.account is not None
        return self.account[1]

    def repository(self, repo: str) -> Repository:
        answer = self.sent("GET", f"repos/{repo}")
        with reading(answer.status):
            found = held(answer)
            rights = found.get("permissions") or {}
            return Repository(str(found["full_name"]), bool(found["private"]), bool(rights.get("push")), bool(rights.get("triage")), bool(found.get("has_issues", True)))

    def statuses(self, repo: str) -> tuple[Status, ...] | None:
        """Rules 679 and 813: the issue statuses of a repository, read anew with one request, None where it has
        none. GitHub's GraphQL type of an issue status has no number, so the request asks for none and an issue
        status that was read holds none."""
        owner, _, name = repo.partition("/")
        data = self.asked(STATUSES, {"owner": owner, "name": name})
        with reading():
            nodes = ((data["repository"] or {}).get("planningStatuses") or {}).get("nodes") or []
            found = tuple(Status(str(node["id"]), None, str(node["name"]), str((node.get("category") or {}).get("key") or "")) for node in nodes)
        self.lists[repo] = self.anew[repo] = found or None
        return found or None

    def known(self, repo: str, found: tuple[Status, ...] | None) -> None:
        """Gives the issue statuses of a repository as a caller kept them, so that they are not read again before
        an issue names one that they lack."""
        self.lists[repo] = found

    def listed(self) -> Mapping[str, tuple[Status, ...] | None]:
        """The issue statuses of each repository that were read anew since this object was made."""
        return dict(self.anew)

    def status_id(self, repo: str, status: Mapping[str, object]) -> str | None:
        """Rule 813: the node id of the issue status that the answer for an issue of the repository names, found
        by its name, which is all that the answer and the list of the repository share: the answer names a number
        of GitHub's REST API beside it, and the list a node id. The list is read where the repository is new, and
        once more for each issue status that it lacks, as one renamed since it was read; None for one that it
        lacks still. Until the list is read again, a new issue status that took the name of a renamed one is
        taken for that one."""
        name = status.get("name")
        named = (repo, name)
        fresh = repo not in self.lists
        if fresh:
            self.statuses(repo)
        while True:
            for one in self.lists[repo] or ():
                if one.name == name:
                    return one.id
            if fresh or named in self.lacked:
                self.lacked.add(named)
                return None
            fresh = True
            self.statuses(repo)

    def state(self, repo: str, found: Mapping[str, object]) -> str:
        status = found.get("status")
        return (self.status_id(repo, status) if isinstance(status, dict) else None) or plain(found)

    def remote(self, found: dict) -> Remote:
        """An issue of an answer of GitHub's REST API, in the values of its sync attributes on GitHub."""
        address = place_of(found)
        repo = address.rpartition("#")[0]
        values = {
            "title": str(found["title"]),
            "text": str(found.get("body") or ""),
            "state": self.state(repo, found),
            "labels": frozenset(str(label["name"]) if isinstance(label, dict) else str(label) for label in found.get("labels") or []),
            "assignees": frozenset(str(one["login"]) for one in found.get("assignees") or []),
            "milestone": None if found.get("milestone") is None else str(found["milestone"]["title"]),
        }
        return Remote(address, values, str(found["node_id"]), str((found.get("user") or {}).get("login") or ""), str(found["updated_at"]), frozenset())

    def count(self, repo: str, labels: Sequence[str] = (), every: bool = True) -> int:
        """Rule 853: how many issues a repository has, open and closed, without its pull requests: what GitHub's
        search counts for it, asked for with one entry, so that no list of issues is read for the number. Rule 928:
        with labels, how many of them carry every one of the labels, or with `every` off any one of them."""
        named = [f'"{label}"' for label in labels]
        words = [f"label:{name}" for name in named] if every else [f"label:{','.join(named)}"] if named else []
        answer = self.sent("GET", f"search/issues?{urllib.parse.urlencode({'q': ' '.join([f'repo:{repo} is:issue', *words]), 'per_page': '1'})}")
        with reading(answer.status):
            return int(held(answer)["total_count"])

    def labels(self, repo: str) -> tuple[tuple[str, ...], bool]:
        """Rule 853: the labels of a repository that the first page of their list holds, by their names, and
        whether the list goes on after that page."""
        answer = self.sent("GET", f"repos/{repo}/labels?{urllib.parse.urlencode({'per_page': str(PER_PAGE)})}")
        with reading(answer.status):
            return tuple(str(label["name"]) for label in entries(answer)), next_page(answer) is not None

    def nodes(self, query: str, node_ids: Sequence[str]) -> dict[str, dict | None]:
        """What a query of GraphQL answers for each of the node ids, asked for with one request for each `NODES` of
        them. None for an id that names no issue any more: one that GitHub cannot resolve, for which it gives null
        and an error of the type NOT_FOUND beside the data of the others, and one that names something else, of
        which the answer holds no field."""
        found: dict[str, dict | None] = {}
        for start in range(0, len(node_ids), NODES):
            asked = list(node_ids[start : start + NODES])
            nodes = self.asked(query, {"ids": asked}, ("NOT_FOUND",)).get("nodes")
            if not isinstance(nodes, list) or len(nodes) != len(asked):
                raise Refusal(200, "the answer of GitHub cannot be read: it holds no node for each id asked for")
            found.update({node_id: node or None for node_id, node in zip(asked, nodes, strict=True)})
        return found

    def update_times(self, node_ids: Sequence[str]) -> dict[str, tuple[str, str] | None]:
        """Rule 852: where each issue of the node ids is now and when it last changed, by its node id: its address
        and its update time, asked for with one query of GraphQL for each `NODES` of them, which reads no issue.
        None for an id that names no issue any more: one that GitHub cannot resolve, for which it gives null and
        an error of the type NOT_FOUND beside the data of the others, and one that names something else."""
        with reading():
            return {node_id: (f"{node['repository']['nameWithOwner']}#{node['number']}", str(node["updatedAt"])) if node else None for node_id, node in self.nodes(UPDATE_TIMES, node_ids).items()}

    def memberships(self, node_ids: Sequence[str]) -> dict[str, Membership | None]:
        """Rule 862: where each issue of the node ids is now, when it last changed and which GitHub Projects hold
        an item of it, archived or not, by its node id, asked for with one query of GraphQL for each `NODES` of
        them, which reads no issue and no list of items. None for an id that names no issue any more, as
        `update_times` gives it."""
        found: dict[str, Membership | None] = {}
        with reading():
            for node_id, node in self.nodes(MEMBERSHIPS, node_ids).items():
                items = {} if node is None else {str(item["project"]["id"]): Item(str(item["id"]), bool(item["isArchived"]), "issue", None, node_id, None) for item in node["projectItems"]["nodes"]}
                found[node_id] = None if node is None else Membership(f"{node['repository']['nameWithOwner']}#{node['number']}", str(node["updatedAt"]), items)
        return found

    def parents(self, node_ids: Sequence[str]) -> dict[str, str | None]:
        """Rule 904: the parent that each issue of the node ids has now, by the node id of the issue: the address
        of that parent, None for an issue that is a sub-issue of none, asked for with one query of GraphQL for each
        `NODES` of them, which reads no issue and no list. An id that names no issue any more, as `update_times`
        tells one, is in no answer."""
        found: dict[str, str | None] = {}
        with reading():
            for node_id, node in self.nodes(PARENTS, node_ids).items():
                if node is not None:
                    above = node.get("parent")
                    found[node_id] = None if above is None else f"{above['repository']['nameWithOwner']}#{above['number']}"
        return found

    def related(self, node_ids: Sequence[str], parents: bool) -> tuple[dict[str, str | None], dict[str, tuple[Blocker, ...]]]:
        """Rule 915: the issues that block each issue of the node ids now, by the node id of the issue: each with
        its own node id and its address, in the order GitHub gives them, asked for with one query of GraphQL for
        each `NODES` of the ids, which reads no issue and no list. With `parents` that query is the one that asks
        for the parent of each issue, and the parents are answered too, as `parents` gives them; without, it asks
        for the blockers alone and no parent is answered. The query asks for the first `BLOCKERS` of each issue and
        whether there are more: an issue that more issues block is asked about by itself (`blockers_of`). An id
        that names no issue any more is in neither answer, and so is one that named an issue in the query and none
        when it was asked about by itself."""
        above: dict[str, str | None] = {}
        blockers: dict[str, tuple[Blocker, ...]] = {}
        with reading():
            for node_id, node in self.nodes(PARENTS_AND_BLOCKERS if parents else BLOCKERS_ALONE, node_ids).items():
                if node is None:
                    continue
                listed = node["blockedBy"]
                every = self.blockers_of(node_id) if listed["pageInfo"]["hasNextPage"] else named(listed["nodes"])
                if every is None:
                    continue
                if parents:
                    held = node.get("parent")
                    above[node_id] = None if held is None else f"{held['repository']['nameWithOwner']}#{held['number']}"
                blockers[node_id] = every
        return above, blockers

    def blockers_of(self, node_id: str) -> tuple[Blocker, ...] | None:
        """Rule 915: every issue that blocks the issue of the node id now, in the order GitHub gives them, page by
        page, each page after the first by the cursor that the answer before it named. None for an id that names no
        issue any more, as `nodes` gives it: one that GitHub cannot resolve and one that names something else. An
        answer that names a cursor already sent is refused, since nothing else would end the read."""
        found: list[Blocker] = []
        after: str | None = None
        sent: set[str | None] = set()
        while after not in sent:
            sent.add(after)
            node = self.asked(BLOCKERS_OF, {"issue": node_id, "after": after}, ("NOT_FOUND",)).get("node")
            if not node:
                return None
            with reading():
                listed = node["blockedBy"]
                found += named(listed["nodes"])
                if not listed["pageInfo"]["hasNextPage"]:
                    return tuple(found)
                after = str(listed["pageInfo"]["endCursor"])
        raise Refusal(200, "the answer of GitHub cannot be read: it names a page of blockers that was read already")

    def add_blocker(self, node_id: str, blocker_id: str) -> None:
        """Rule 916: has the issue of the node id blocked by the other issue. GitHub refuses a blocker that the
        issue has already, in words that hold `TAKEN_ALREADY`, and one that the issue itself blocks."""
        self.blocked(ADD_BLOCKER, "addBlockedBy", node_id, blocker_id)

    def remove_blocker(self, node_id: str, blocker_id: str) -> None:
        """Rule 916: takes the other issue out of those that block the issue of the node id, which GitHub answers
        as done also for an issue that this one does not block."""
        self.blocked(REMOVE_BLOCKER, "removeBlockedBy", node_id, blocker_id)

    def blocked(self, mutation: str, root: str, node_id: str, blocker_id: str) -> None:
        """One write of a blocker, whose answer names the two issues that were sent: an answer that names others
        is a write that failed."""
        data = self.asked(mutation, {"issue": node_id, "blocker": blocker_id})
        with reading():
            named = (str(data[root]["issue"]["id"]), str(data[root]["blockingIssue"]["id"]))
        if named != (node_id, blocker_id):
            raise Refusal(422, "GitHub answered the write of a blocker with other issues than were sent")

    def sub_issues(self, address: str, etag: str | None) -> Listing:
        """Rule 874: the direct sub-issues of an issue, each as the whole issue that the list holds, in the order in
        which they were added, page by page, each page after the first by the address that GitHub named for it
        (rule 691). The first page carries the tag given, and an answer of 304 is the same list as the tag's:
        GitHub was seen to move the tag of this list with every change of the list and of an issue in it. The list
        takes no filter, so none is sent. Pull requests among the sub-issues are left out. The listing names a tag
        only where its first page held fewer entries than a page takes, as for the list of the issues that
        changed: a sub-issue added to a full first page shows on the next page, and whether the tag of the first
        page moves then was not seen."""
        found: list[dict] = []
        tag: str | None = None
        for at, answer in enumerate(self.answers(f"{issue_path(address)}/sub_issues", {"per_page": str(PER_PAGE)}, {"If-None-Match": etag} if etag else None, (304,))):
            if answer.status == 304:
                return Listing(True, (), etag, None)
            more = entries(answer)
            if at == 0 and len(more) < PER_PAGE:
                tag = answer.headers.get("etag")
            found += more
        with reading():
            return Listing(False, tuple(self.remote(entry) for entry in found if "pull_request" not in entry), tag, None)

    def parent_of(self, node_id: str) -> tuple[str, str] | None:
        """Rule 875: the parent that the issue of the node id has now, as its node id and its address; None for an
        issue that is a sub-issue of none."""
        found = self.asked(PARENT, {"issue": node_id}).get("node")
        if not isinstance(found, dict):
            raise Refusal(404, f"GitHub knows no issue of the id {node_id}")
        with reading():
            above = found.get("parent")
            return None if above is None else (str(above["id"]), f"{above['repository']['nameWithOwner']}#{above['number']}")

    def add_sub_issue(self, parent_id: str, node_id: str) -> str | None:
        """Rule 875: links the issue of the node id under the parent issue, at the end of its sub-issues; answers
        the node id of the parent that the issue has after, as GitHub's answer names it. GitHub refuses the link of
        an issue that has a parent, this one or another, and nothing here asks it to take the issue from that
        parent."""
        return self.linked(ADD_SUB_ISSUE, "addSubIssue", parent_id, node_id)

    def remove_sub_issue(self, parent_id: str, node_id: str) -> str | None:
        """Rule 875: takes the issue of the node id out of the sub-issues of the parent issue, which GitHub answers
        as done also for an issue that is no sub-issue of it; answers the node id of the parent that the issue has
        after, None for none."""
        return self.linked(REMOVE_SUB_ISSUE, "removeSubIssue", parent_id, node_id)

    def linked(self, mutation: str, root: str, parent_id: str, node_id: str) -> str | None:
        data = self.asked(mutation, {"parent": parent_id, "child": node_id})
        with reading():
            above = data[root]["subIssue"]["parent"]
            return None if above is None else str(above["id"])

    def changed(self, repo: str, since: str | None, etag: str | None, selection: Selection = WHOLE) -> Listing:
        """Rules 691 to 693 and 850: the issues of a repository that changed since a time and that the selection
        passes, which by default is every issue in every state; the whole list of them for None, each page after
        the first by the cursor that GitHub named for it. The first page carries the tag given, and an answer of
        304 is the same list as the tag's. Pull requests are left out, but count for the time of the newest change.

        The oldest change comes first, so a change puts its issue at the end of the list. A first page that is
        full therefore stays as it is whatever changes after it, and its tag would be answered 304 for a list that
        changed: the listing then has no tag. And an issue of a page already read that changes before the last
        page is read goes to the end of the list, after the cursor of that page: it comes twice then, and the list
        is read again from its first page, READS times at most."""
        query = selection.query() | {"per_page": str(PER_PAGE), "sort": "updated", "direction": "asc"} | ({} if since is None else {"since": since})
        for _ in range(READS):
            found: list[dict] = []
            tag: str | None = None
            for at, answer in enumerate(self.answers(f"repos/{repo}/issues", query, {"If-None-Match": etag} if etag else None, (304,))):
                if answer.status == 304:
                    return Listing(True, (), etag, None)
                more = entries(answer)
                if at == 0 and len(more) < PER_PAGE:
                    tag = answer.headers.get("etag")
                found += more
            with reading():
                if len({entry["number"] for entry in found}) == len(found):
                    issues = tuple(self.remote(entry) for entry in found if "pull_request" not in entry)
                    return Listing(False, issues, tag, max((str(entry["updated_at"]) for entry in found), default=None))
            etag = None
        raise Passing(f"the issues of {repo} changed on GitHub while their list was read, {READS} times in a row")

    def issue(self, address: str, etag: str | None) -> Read:
        """Rules 688 to 690: one issue by its number, with the tag of its last read where the caller has one. A
        transferred issue shows as an answer of 301, or as an issue of another repository than the one asked for,
        which is what gh gives after it followed GitHub; either way it is read at its new place. A pull request,
        which GitHub answers where an issue is asked for by its number, is unreadable: the GitHub sync reads and
        writes none. Rule 890: the read names the parent that the answer gives the issue. On GitHub a link under a
        parent and an unlink were each seen to give the issue a new tag, and the answer after an unlink names no
        parent: so an answer of not modified says that the issue has the parent it had at the read whose tag was
        sent."""
        return self.read(address, etag, True)

    def read(self, address: str, etag: str | None, follow: bool) -> Read:
        """One issue by its number, read at the place that an answer of 301 names where follow says so, and there
        no further: an issue that moved on from that place is named with where it went, unread."""
        answer = self.sent("GET", issue_path(address), None, {"If-None-Match": etag} if etag else None, (301, 304, 403, 404, 410))
        if answer.status == 304:
            return Read("same", None, etag, None)
        if answer.status == 410:
            return Read("gone", None, None, None)
        if answer.status in (403, 404):
            failed = failure(answer)
            if isinstance(failed, Passing):
                raise failed
            return Read("unreadable", None, None, None, answer.status, failed.answer)
        if answer.status == 301:
            body = answer.body if isinstance(answer.body, dict) else {}
            place = PLACE.search(f"{answer.headers.get('location', '')} {body.get('url', '')}")
            if place is None:
                raise Refusal(301, "the issue moved, and the answer of GitHub does not say where to")
            moved = f"{place[1]}#{place[2]}"
            there = self.read(moved, None, False) if follow else None
            return Read("moved", None, None, moved) if there is None else Read("moved", there.issue, there.etag, there.moved_to or moved, parent=there.parent, sub_issues=there.sub_issues)
        with reading(answer.status):
            body = held(answer)
            if "pull_request" in body:
                return Read("unreadable", None, None, None, answer.status, f"{address} is a pull request, not an issue", title=str(body.get("title") or ""))
            found, above, held_under = self.remote(body), parent_named(body), sub_issues_counted(body)
        tag = answer.headers.get("etag")
        return Read("ok", found, tag, None, parent=above, sub_issues=held_under) if same_place(found.address, address) else Read("moved", found, tag, found.address, parent=above, sub_issues=held_under)

    def created_by(self, repo: str, login: str, since: str) -> tuple[Remote, ...]:
        """The issues of a repository that the login created and that changed since the time, newest first: where
        a create that got no answer is looked up."""
        query = {"state": "all", "creator": login, "since": since, "sort": "created", "direction": "desc", "per_page": str(PER_PAGE)}
        with reading():
            return tuple(self.remote(entry) for entry in self.pages(f"repos/{repo}/issues", query) if "pull_request" not in entry)

    def create(self, repo: str, title: str, body: str, labels: Sequence[str], assignees: Sequence[str], milestone: int | None) -> Remote:
        """Rule 696: a new issue, which GitHub makes open; it never names an issue status or a state."""
        given = {"title": title, "body": body, "labels": list(labels), "assignees": list(assignees)} | ({} if milestone is None else {"milestone": milestone})
        answer = self.sent("POST", f"repos/{repo}/issues", given)
        with reading(answer.status):
            return self.remote(held(answer))

    def update(self, address: str, changes: Mapping[str, object]) -> Remote:
        """Rules 695 and 696: an update of the title, the body, the state with its reason, or the milestone by its
        number, None for none, and of nothing that the changes do not name."""
        if not changes or not set(changes) <= UPDATED:
            raise ValueError(f"an update of an issue carries some of {sorted(UPDATED)}, not {sorted(changes)}")
        answer = self.sent("PATCH", issue_path(address), dict(changes))
        with reading(answer.status):
            return self.remote(written(address, held(answer)))

    def set_status(self, node_id: str, status_id: str) -> None:
        """Rule 696: gives the issue of the node id the issue status of the id, one of a repository whose issue
        statuses were read or given with known. One whose category is duplicate is refused here and never sent,
        since it needs the issue that this one duplicates; and so is one that no list names, whose category is
        not known."""
        status = next((one for found in self.lists.values() for one in found or () if one.id == status_id), None)
        if status is None:
            raise Refusal(422, f"the issue status {status_id} is none of a repository whose issue statuses the GitHub sync read, so it is not written")
        if status.category == "duplicate":
            raise Refusal(422, "the issue status needs the issue that this one duplicates, which the GitHub sync does not know, so it is never written")
        self.asked(SET_STATUS, {"issue": node_id, "status": status_id})

    def add_labels(self, address: str, names: Sequence[str]) -> frozenset[str]:
        """Rule 695: adds the labels to the issue in one request; answers the labels it has then."""
        answer = self.sent("POST", f"{issue_path(address)}/labels", {"labels": list(names)})
        with reading(answer.status):
            return frozenset(str(label["name"]) for label in entries(answer))

    def remove_label(self, address: str, name: str) -> frozenset[str]:
        """Rule 695: takes one label off the issue; answers the labels it has then."""
        answer = self.sent("DELETE", f"{issue_path(address)}/labels/{urllib.parse.quote(name, safe='')}")
        with reading(answer.status):
            return frozenset(str(label["name"]) for label in entries(answer))

    def add_assignees(self, address: str, logins: Sequence[str]) -> frozenset[str]:
        """Rule 695: assigns the logins in one request; answers the assignees the issue has then, which lack a
        login that GitHub left out."""
        answer = self.sent("POST", f"{issue_path(address)}/assignees", {"assignees": list(logins)})
        with reading(answer.status):
            return frozenset(str(one["login"]) for one in written(address, held(answer))["assignees"])

    def remove_assignees(self, address: str, logins: Sequence[str]) -> frozenset[str]:
        """Rule 695: takes the logins off the issue in one request; answers the assignees it has then."""
        answer = self.sent("DELETE", f"{issue_path(address)}/assignees", {"assignees": list(logins)})
        with reading(answer.status):
            return frozenset(str(one["login"]) for one in written(address, held(answer))["assignees"])

    def assignable(self, repo: str, login: str) -> bool:
        """Whether GitHub says the login can be assigned to an issue of the repository. Rule 841: GitHub answers
        this exactly in case, so it says no to a login written in another case than its account."""
        return self.sent("GET", f"repos/{repo}/assignees/{urllib.parse.quote(login, safe='')}", None, None, (404,)).status != 404

    def assignees(self, repo: str) -> tuple[str, ...]:
        """Rule 841: the logins that can be assigned to the issues of a repository, each as its account spells it."""
        with reading():
            return tuple(str(one["login"]) for one in self.pages(f"repos/{repo}/assignees", {"per_page": str(PER_PAGE)}))

    def milestones(self, repo: str) -> Mapping[str, int]:
        """The milestones of a repository, open and closed: the number of each by its title."""
        with reading():
            return {str(one["title"]): int(one["number"]) for one in self.pages(f"repos/{repo}/milestones", {"state": "all", "per_page": str(PER_PAGE)})}

    def comments(self, address: str) -> tuple[Comment, ...]:
        """Rule 698: the comments of an issue, in the order GitHub gives them."""
        with reading():
            return tuple(comment(one) for one in self.pages(f"{issue_path(address)}/comments", {"per_page": str(PER_PAGE)}))

    def post(self, address: str, body: str) -> Comment:
        answer = self.sent("POST", f"{issue_path(address)}/comments", {"body": body})
        with reading(answer.status):
            return comment(held(answer))

    def project(self, spec: str) -> tuple[str, str, bool]:
        """A GitHub Project as a sync config names it, orgs/NAME/projects/N or users/NAME/projects/N: its node id,
        its title, and whether the login of gh may change it."""
        named = PROJECT.fullmatch(spec)
        if named is None:
            raise ValueError(f"no GitHub Project as a sync config names one: {spec}")
        org = named[1] == "orgs"
        data = self.asked(ORG_PROJECT if org else USER_PROJECT, {"owner": named[2], "number": int(named[3])})
        found = (data.get("organization" if org else "user") or {}).get("projectV2")
        if not isinstance(found, dict):
            raise Refusal(404, f"GitHub knows no project {spec}")
        with reading():
            return str(found["id"]), str(found["title"]), bool(found["viewerCanUpdate"])

    def items(self, project_id: str, query: str | None = None) -> tuple[Item, ...]:
        """The items of a GitHub Project that are not archived, page by page: issues with their address, node id
        and update time, and pull requests and drafts, which have none. Rule 860: with a query, the items that it
        selects, which GitHub reads in the words of a filter of a project view (`item_query`); every page is
        asked for with it. Without one the request is the one that asks for the whole list, and names no query."""
        found: list[Item] = []
        after: str | None = None
        while True:
            asked = (ITEMS, {"project": project_id, "after": after}) if query is None else (ITEMS_SELECTED, {"project": project_id, "after": after, "query": query})
            listed = (self.asked(*asked).get("node") or {}).get("items")
            if not isinstance(listed, dict):
                raise Refusal(404, f"GitHub knows no project of the id {project_id}")
            with reading():
                for node in listed["nodes"]:
                    content = node.get("content") or {}
                    kind = ITEM_KINDS.get(node["type"], str(node["type"]).lower().replace("_", " "))
                    address = f"{content['repository']['nameWithOwner']}#{content['number']}" if kind == "issue" and content else None
                    found.append(Item(str(node["id"]), bool(node["isArchived"]), kind, address, content.get("id") if address else None, content.get("updatedAt") if address else None))
                if not listed["pageInfo"]["hasNextPage"]:
                    return tuple(found)
                after = listed["pageInfo"]["endCursor"]

    def items_of(self, node_id: str) -> Mapping[str, Item]:
        """The item of an issue in each GitHub Project that holds one, archived ones too, by the node id of the
        project."""
        found = (self.asked(ISSUE_ITEMS, {"issue": node_id}).get("node") or {}).get("projectItems")
        if not isinstance(found, dict):
            raise Refusal(404, f"GitHub knows no issue of the id {node_id}")
        with reading():
            return {str(node["project"]["id"]): Item(str(node["id"]), bool(node["isArchived"]), "issue", None, node_id, None) for node in found["nodes"]}

    def add_item(self, project_id: str, node_id: str) -> str:
        """Puts the issue of the node id into the GitHub Project; answers the id of its item."""
        data = self.asked(ADD_ITEM, {"project": project_id, "content": node_id})
        with reading():
            return str(data["addProjectV2ItemById"]["item"]["id"])

    def archive_item(self, project_id: str, item_id: str) -> None:
        """Takes an item out of the GitHub Project by archiving it, which keeps what the project holds about it."""
        self.asked(ARCHIVE_ITEM, {"project": project_id, "item": item_id})

    def unarchive_item(self, project_id: str, item_id: str) -> None:
        self.asked(UNARCHIVE_ITEM, {"project": project_id, "item": item_id})


def comment(found: dict) -> Comment:
    return Comment(int(found["id"]), str(found["html_url"]), str((found.get("user") or {}).get("login") or ""), str(found["created_at"]), str(found["updated_at"]), str(found.get("body") or ""))
