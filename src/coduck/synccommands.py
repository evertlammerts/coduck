"""The commands of the GitHub sync, coduck gh sync: for each of new, list, show, plan, run, watch, status, diff,
take, retry, log and retire, the function that adds its arguments and the one that runs it, with the texts of its
help and what it prints, as text and as JSON. cli.py holds only the rows of these commands, and syncsetup.py holds
setup."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from pathlib import Path

from coduck import (
    common,
    issues,
    syncconfig,
    syncdb,
    syncplan,
    syncrun,
    syncvalues,
)
from coduck.syncconfig import Config

# The version of the form of every JSON document a command of the GitHub sync prints.
FORMAT = 1
READS_ONLY = "It asks GitHub nothing, needs no gh, and works while a sync run goes."


def printed(document: dict) -> None:
    """Section 4.7 of the design: the one JSON document a command prints in the place of its text."""
    print(json.dumps(document, indent=2, ensure_ascii=False))


def columns(rows: list[tuple[str, ...]]) -> None:
    """Prints rows as coduck review list does, every column but the last padded to its widest cell, two spaces
    between, and no blanks at the end of a line."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)] if rows else []
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False)), row[-1]]).rstrip())


@contextmanager
def writing(then: str = "nothing was written, so run this command again") -> Generator[None]:
    """Rule 726: a write of the database of the GitHub sync by a command. Where another process holds a write of it
    open for longer than the database waits, the command is refused in words, with nothing written to the database,
    since the write of a command is one transaction that had not begun. `then` is what the refusal ends with: what
    the command left and what to type, for a command that wrote something else before, as setup made a project."""
    try:
        yield
    except sqlite3.OperationalError as error:
        if error.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise
        raise common.Refused(f"another process is writing the database of the GitHub sync, as a sync run does, and did not end its write within {syncdb.TIMEOUT:g} seconds; {then}") from None


def as_kept(db: syncdb.Db, row: dict) -> tuple[bytes | None, str]:
    """Rule 627: the bytes of the file that a sync config was registered from, as it is kept beside the database,
    read once; or None, with why in a few words, where that file is gone, cannot be read or no longer has the digest
    it was registered with."""
    try:
        raw = db.file_of(row["name"]).read_bytes()
    except FileNotFoundError:
        return None, "its file is gone"
    except OSError as error:
        return None, f"its file cannot be read: {error.strerror or error}"
    if syncconfig.digest(raw) != row["digest"]:
        return None, "its file changed since it was registered"
    return raw, ""


# The functions of the commands of coduck gh sync, in the order of its help.

def new_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Register the sync config in FILE, a TOML file of format 1, under NAME, and write nothing to either side: no issue, no file and nothing on GitHub. "
        "After the line of the registration it prints what a first sync run would do, as coduck gh sync plan does; where that plan cannot be made just then, as where gh does not reach GitHub, it says so in a line and ends with 0 all the same, since the sync config is registered. "
        "It is refused where a check fails: the file fits the format; no sync config has the name, retired or not; the product it names, and the one a new local issue gets, are products of the current state repository, "
        "or the project it names is a project there, or for files the folder that the pattern starts from exists; no other sync config of the same local issue store, not retired, maps a value of the same sync attribute to another value, "
        "and of the two neither gives a counterpart to a label that the other names under create_with, by a row of sync.value_mappings.labels that names it on that side or by its filter of both sides, since such a label is out of the merge of labels for every sync config of the store; "
        "gh reads the repository it names and the one in which it creates twins, each has issues, and the login of gh may push there or triage its issues; "
        "for a sync config rooted in a project, gh has the scope project, reads the GitHub Project, and its login may change it, or, where it names a parent issue, gh reads that issue, which is there and is no pull request; "
        "the twin field of the project it names is empty or names that GitHub Project or that parent issue; "
        "for one that creates its parent issue, with create_parent_under or create_parent_in, the twin field of the project is empty or names an issue, which is then its parent issue and is checked as one, "
        "and while it is empty gh reads the issue to create the parent issue under, which is there, did not move to another repository, is no pull request and holds fewer than a hundred sub-issues, the most GitHub takes, "
        "and the login of gh may write issues in the repository in which the parent issue is created and in that of the issue to create it under; nothing is created; "
        "gh reads each GitHub Project that the GitHub filter names; "
        "and every issue status that a row names is one of the repository, and so is every state that the GitHub filter names, which is open or closed where the repository has no issue statuses. "
        "Where the repository in which it creates twins is public, it is refused without -y; a sync config that selects issues on GitHub alone, select = \"github\" under [sync], creates no twin, so for it that is the repository whose issues it syncs, repo of a product sync also where create_in names another, and the refusal names it as the repository whose issues it writes. "
        "It is refused without -y also where the repository in which it creates its parent issue, or the one of the issue to create it under, is public, whatever select says. "
        "It checks select against no other sync config: two of one product can select on different sides. "
        "The sync of a project with a GitHub Project has not been run against GitHub yet. "
        "A sync config never changes once it is registered: to change one, register a new one with -r OLD, which is refused while OLD has an open step, as coduck gh sync retire OLD is. "
        "One for CoDuck belongs to the state repository that is current now, and one for files reads and writes no state repository. "
        "It needs gh, GitHub's command line program, on the PATH, with a login for GitHub: without one it is refused in words that name gh auth login."
    )
    sub.add_argument("-r", dest="replaces", metavar="OLD", help="the sync config that NAME takes the place of: OLD is retired, and NAME goes on from the time up to which OLD read GitHub, and where both sync the children of an issue from what OLD kept of the parent of each pair, where both sync blocked-by from what OLD kept of the issues that block each pair, where NAME syncs the comments from the last read of the comments of each twin by a sync run of OLD, and where NAME creates its parent issue from what OLD kept of the link of that issue")
    sub.add_argument("-y", dest="public", action="store_true", help="register it though the repository in which it creates twins, or whose issues it writes where it selects issues on GitHub alone, is public, where anyone can read everything that is synced, or the one in which it creates its parent issue, or the one of the issue to create it under")
    sub.add_argument("name", metavar="NAME", help="the name of the sync config: a to z, digits and single hyphens, at most 40 characters")
    sub.add_argument("file", metavar="FILE", help="the sync config, a TOML file")


def new_command(args: argparse.Namespace) -> int:
    """Rules 715 to 721: registers the sync config in FILE under NAME."""
    with writing():
        return syncrun.register(args.name, Path(args.file), args.replaces, args.public, sys.stdout)


def list_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print every sync config of this machine, by name, a line each: whether it is a product sync or a project sync, its local side, for CoDuck with the state repository it belongs to, "
        "its side of GitHub, which for a project sync that creates its parent issue is the issue that a sync run last paired its project with, and while none did the words the issue that its project names, or else a new issue in OWNER/NAME under OWNER/NAME#N, "
        "the time its last sync run ended, how many open items it has, and whether it is retired. "
        "A sync config whose file beside the database is gone or changed since it was registered is listed too, with what is wrong in the place of its two sides. "
        "With ISSUE, print only the sync configs that have that issue in one of their sets, each with the names of those sets: local, paired or missing_remote for a local issue, and gh or missing_local for an issue on GitHub. "
        "An issue that a sync config does not select, since it selects issues on the other side alone and the issue has no counterpart, is in none of its sets. "
        "The local side is read as it is and GitHub as a sync run last read it. A sync config that is retired, or whose file cannot be read, has no sets, "
        "and a sync config for CoDuck is asked only where it belongs to the current state repository. An ISSUE that names no issue is refused. "
        f"{READS_ONLY} Without ISSUE it reads no screen name and no state repository; with ISSUE it reads both where a sync config is for the current state repository."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, and configs, each with name, kind (product or project), store (coduck or files), local (the product, the project or the pattern), github (the repository, the GitHub Project or the parent issue, or for a sync config that creates its parent issue and whose project no sync run paired with one yet, the words that the line holds), "
        "both null where its file cannot be read, retired, registered, last_run, a time or null, open_items, a number, and with ISSUE sets, the names of its sets that hold the issue",
    )
    sub.add_argument(
        "issue",
        nargs="?",
        metavar="ISSUE",
        help="an issue, to print only the sync configs that have it in one of their sets, with those sets: an issue on GitHub as OWNER/NAME#N, or a local issue, for CoDuck by its name, its id or its words and for files by its path",
    )


def entry_of(db: syncdb.Db, row: dict, config: Config | None) -> dict:
    """Rule 722: one sync config as list -j gives it, its two sides null where its file cannot be read. Rule 948:
    the side of GitHub of a sync config that creates its parent issue is that issue once the pairs cache pairs
    its project with one, and before that words that name the issue which its project names, or else the new
    issue that a sync run creates (`syncrun.listed_side`); no state repository is read for it."""
    last = syncrun.last_run(db, row["name"])
    return {
        "name": row["name"],
        "kind": row["kind"],
        "store": row["store"],
        "local": None if config is None else config.glob if config.store == "files" else config.product if config.root == "product" else config.project,
        "github": None if config is None else syncrun.listed_side(db, str(row["store_key"]), config),
        "retired": row["retired"] is not None,
        "registered": row["registered"],
        "last_run": None if last is None else last["at"],
        "open_items": len(db.open_items(row["name"])),
    }


def line_of(entry: dict, local: str) -> tuple[str, ...]:
    """Rule 722: the cells of the line of one sync config, with its sets where list was given an issue. `local` is
    its local side, or what is wrong with its file."""
    items = entry["open_items"]
    return (
        entry["name"],
        f"{entry['kind']} sync",
        local,
        entry["github"] or "",
        "never run" if entry["last_run"] is None else f"last run {entry['last_run']}",
        "no open items" if items == 0 else "1 open item" if items == 1 else f"{items} open items",
        *(["in " + ", ".join(entry["sets"])] if "sets" in entry else []),
        "retired" if entry["retired"] else "",
    )


def list_command(args: argparse.Namespace) -> int:
    """Rule 722: every sync config of the machine, by name, and with ISSUE those that have it in one of their sets,
    each with the names of those sets. A sync config whose file cannot be read as it was registered is a problem of
    that sync config alone: it is listed with what is wrong, and the others are listed as ever."""
    db = syncdb.Db()
    held = None if args.issue is None else syncrun.holding(args.issue)
    entries, lines = [], []
    for row in db.configs():
        if held is not None and row["name"] not in held:
            continue
        raw, wrong = as_kept(db, row)
        config = None
        if raw is not None:
            try:
                config = syncconfig.checked(syncconfig.parsed(raw.decode()), Path.home())
            except common.Refused:
                wrong = "its file is no sync config that this version reads"
        entry = entry_of(db, row, config) | ({} if held is None else {"sets": held[row["name"]]})
        entries.append(entry)
        lines.append(line_of(entry, wrong if config is None else syncrun.local_side(config, row["repository"])))
    if args.json:
        printed({"format": FORMAT, "configs": entries})
    else:
        columns(lines)
    return 0


def show_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print the sync config NAME as it was registered: its digest, the time it was registered, for CoDuck the state repository it belongs to, the sync config it took the place of, whether it is retired, "
        "its last sync run with the exit status it ended with, and after an empty line the file it was registered from, byte for byte. "
        f"It is refused for a name that is not registered, and where that file is gone or changed since. {READS_ONLY} It reads no screen name."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, name, digest, registered, retired, replaces, the sync config it took the place of or null, config, the sync config as data, and last_run, null or its at and its status, the exit status it ended with",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def show_command(args: argparse.Namespace) -> int:
    """Rule 723: one sync config as it was registered, with its digest, when it was registered and its last sync
    run. The bytes of its file are read once, held to the digest, and printed as they are."""
    db = syncdb.Db()
    row = syncrun.registered(db, args.name)
    raw, wrong = as_kept(db, row)
    if raw is None:
        mend = "" if row["retired"] is not None else f"; coduck gh sync new -r {args.name} NAME FILE registers its file again, under a new name in its place"
        raise common.Refused(f"the sync config {args.name} cannot be shown as it was registered: {wrong} ({db.file_of(args.name)}){mend}")
    last = syncrun.last_run(db, args.name)
    if args.json:
        printed({"format": FORMAT, "name": args.name, "digest": row["digest"], "registered": row["registered"], "retired": row["retired"] is not None, "replaces": row["replaces"], "config": syncconfig.parsed(raw.decode()), "last_run": last})
        return 0
    lines = [
        f"sync config {args.name}",
        f"digest: {row['digest']}",
        f"registered: {row['registered']}",
        *([] if row["repository"] is None else [f"state repository: {row['repository']}"]),
        *([] if row["replaces"] is None else [f"replaces: {row['replaces']}"]),
        *([] if row["retired"] is None else ["retired"]),
        "last run: never" if last is None else f"last run: {last['at']}, exit {last['status']}",
        "",
    ]
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()
    sys.stdout.buffer.write(raw)
    return 0


def plan_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print what a sync run of the sync config NAME would do, and write nothing: not to GitHub, not locally, and not to the database of the GitHub sync or its sync log, "
        "but for what GitHub answered about the assignees and the milestones it can take, which the database keeps for an hour. "
        "It reads both sides, the local issues as they are and of GitHub what changed since the sync config last read it, and prints the sizes of the sets of the sync config and every step a sync run would take, in the order it would take them: "
        "the pairs it would take into the pairs cache or drop from it, each issue it would create, with the repository of a new twin and the product or the path of a new local issue, each sync attribute it would write to either side, with its value before and after, "
        "for a sync config rooted in a project the twin field of the project where a sync run would write it, each issue it would put into the project or take out of it on either side, and each file it would move into the archive or back, "
        "where the project is the GitHub Project or the sub-issues of the parent issue; for a parent issue what it would write of the title, the brief and the state of the project and of that issue, the pair of the two under the key project: and the name of the project; "
        "for a sync config that creates its parent issue, while its project names no issue, the create of that issue, create on GitHub project:NAME in REPOSITORY, as the first of the creates, "
        "then link under OWNER/NAME#N project:NAME where it names an issue to create it under, and then the creates of the board, whose twins a sync run links under the new issue; "
        "for a sync config that syncs the children of an issue, relations = [\"children\"] under [sync], each twin it would link under the twin of another pair or unlink from it, and each local issue it would add to the children of another or take out of them, with the sync attribute parent; "
        "for one that syncs what blocks an issue, relations = [\"blocked-by\"], each twin it would have blocked by the twin of another pair or not blocked by it any more, and each local issue it would do the same for, with the sync attribute blocked-by; "
        "and for issues in CoDuck each message of a mirrored thread it would post and each comment of a twin it would bring in. "
        "After the steps it says how many issues a sync run would create on each side, where it would create an issue on a side for which the sync config names labels under create_with which labels each new issue gets there, where it holds a step of a relation between issues how many relations a sync run would change on GitHub and how many locally, and how many messages it would post and how many comments it would bring in. "
        "For a sync config that selects issues on one side alone, select under [sync], a line after those of the creates and of create_with counts the issues of the other side that it does not select, those that pass the filters, have no counterpart and were last changed on or after since: "
        "how many local issues stay without a twin, or how many issues on GitHub stay without a local issue. Such an issue is in no step and is no open item. "
        "Then it lists the open items a sync run would leave, as a conflict or a merged text that waits, each in the line the report of a sync run prints for it, a failure of blocked-by with a line for each blocker that GitHub refused and a failure of parent with the parent that the pair was to get after the sync attribute, and it ends with 0 also where it lists one. "
        "A link that GitHub would refuse, since the twin is a sub-issue of an issue outside the pairs, is no step: it is listed there as the failure that a sync run would make of it, with the words of that failure after its line. "
        "Where it would create issues, it prints a link for each side to look at them first: for issues in CoDuck the Issues list of CoDuck's page at http://localhost:8090 with a filter in its search field, as no:twin product:NAME -state:inbox,proposed, "
        "which keeps the local issues that the sync config selects and that have no twin, so that the list shows the issues a sync run would create twins from, and coduck issue list -q with that filter lists them; "
        "a filter keeps for a project also an issue that is only a part of an issue on the board, reads the day of since of the latest activity of an issue, which a comment moves too, and compares a milestone without regard to case, "
        "so for a sync config that holds one of those a line under the link says how many issues the list shows that a sync run would not create, where there are any, and why; "
        "the Issues list leaves out the inbox whatever its filter keeps, so for a sync config whose filters pass the state inbox a line under the link says how many issues of the inbox, which a sync run would create a twin from, the list does not show, where there are any, and coduck issue list -q lists those too; "
        "for issues on GitHub the list of the repository's issues with a search text of the filters. For files there is no link, and the paths are printed. "
        "Neither is there a link to CoDuck's page for a sync config whose filter would be longer than a filter may be, 1000 characters, or would hold a value that no filter holds, as one with a line end: its plan creates twins and prints no line for that side. "
        "The steps it prints are the exact ones, but for the state of a twin that a sync run creates, which it writes right after the create, since GitHub creates every issue open, and in a repository with issue statuses in Backlog; the links are for looking. It is refused as coduck gh sync run is, but that it takes no lock: it also works while a sync run goes. It needs gh, GitHub's command line program, on the PATH, with a login for GitHub: without one it is refused in words that name gh auth login."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, config, sets, with gh, local, paired, missing_remote and missing_local, each a list of issues, a local issue as local and an issue on GitHub as github; steps, each with step, local, github, attribute, from, to and where, an issue status in from and to by its name; "
        "links, with local and github, each an address or null, and, only where the filter of local cannot leave out every issue that a sync run would not create, shown_too_many, how many such issues the list there shows, and cannot_leave_out, which issues those can be, in words, and, only where the filters of the sync config pass the state inbox, not_shown, how many issues of the inbox a sync run would create a twin from, which the list at local leaves out; not_issue_files, each with path, problem and github; open_items, each with kind, local, github, attribute and since, which is null, for a failure that a sync run would make and none made yet answer, its words, for a failure of blocked-by blockers, a list with local and github for each blocker whose failure stays, and for a failure of parent other, with local and github, the parent that the pair was to get; creates_left; "
        "only where the sync config names labels under create_with, create_with, with github and local, each the list of the labels of that side; and for a sync config whose select is not both, not_selected, the issues that it does not select, each with local or with github",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def plan_command(args: argparse.Namespace) -> int:
    """Rule 733: prints the plan of a sync run of the sync config NAME, and writes nothing."""
    document, names = syncrun.plan_document(args.name)
    if args.json:
        printed(document)
    else:
        sys.stdout.write("".join(f"{line}\n" for line in syncplan.plan_lines(document, names)))
    return 0


def run_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Make one sync run of the sync config NAME. It first finishes what an earlier sync run of NAME began and did not complete, which writes a twin field and commits a pair, or writes the address of its comment into a message of a mirrored thread, and nothing else, "
        "but that for a sync config rooted in a project it also puts a new twin into the GitHub Project, or links it under the parent issue, and takes a step of the project that was begun and not made; then it reads both sides and works out its plan, as coduck gh sync plan prints it. "
        "For a sync config that creates its parent issue, the first sync run creates that issue from the project, with its title and its brief, writes the twin field of the project, links the issue once under the issue that the sync config names, "
        "and creates the twins of the board under it, all in one round; a link that fails, as one that GitHub refuses or one under an issue that is gone by then, leaves the new issue as the parent issue and is a failure of the sync attribute parent of project: and the project, which stays until coduck gh sync retry. "
        "Without -y it prints the plan and asks Write this? [y/N], and writes after y or yes alone, what the plan showed and no more: an issue that changed on either side after the plan was made is skipped and named, and the next sync run shows it. "
        "An interrupt at that question ends it with 130 and one line on standard error, with nothing of the plan written. "
        "A question that nobody can read, since the reader of the output it is printed on went before it, as a program that the output is piped to and that stopped reading, counts as answered with no. "
        "A plan that holds no write to either side is carried out without a question. Where standard input is no terminal, as for an agent, a script or a timer, it prints the plan, writes nothing and ends with 3 where the plan holds a write. "
        "With -y it prints no plan, asks nothing, and goes round, reading both sides again after it wrote, until a round writes nothing, three rounds at most. A sync run given -y, as one whose question was answered with yes, is kept as the agreement to what the sync config creates, also where its plan held nothing to write. "
        "It writes one request at a time, with a second after each write to GitHub, and creates 400 issues on GitHub in an hour at most; the creates beyond that are left for a later sync run. "
        "An issue that it creates gets the labels that the sync config names under create_with for that side, in its create; nothing else gets them, and no sync config of the local issue store carries such a label to the other side or puts it back. "
        "A conflict or a failure does not stop it: every other sync attribute and pair is merged. It then prints its report: what it wrote to each side, what it created, the messages of mirrored threads it posted, the comments it brought in and the edits of comments it took into their messages, "
        "what stays local because GitHub cannot take it, for a sync config that syncs the children of an issue the local parents that it leaves on the local side alone, since GitHub gives an issue one parent, "
        "the pairs it found, dropped or followed to another repository, what it skipped, what failed, the open items it left, and the folder of open items, which it wrote. "
        "Exit 0 where nothing is left, and 3 where something is: an open item, a plan that holds a write and was not carried out, a step that failed or stayed open, an issue that was skipped, or creates left for a later sync run. "
        "It is refused, exit 1, while another sync run goes on this machine, where gh cannot reach GitHub, the repository, the GitHub Project or the parent issue, where the product or the project that the sync config names is gone, "
        "where the twin field of that project names another thing than the sync config names on GitHub, for files where the folder that the pattern starts from is gone, "
        "for a sync config for CoDuck while another state repository is the current one, and for a sync config that is retired. "
        "It ends with 1 as well, after a report that names the step, where it could not finish a step that an earlier sync run left open since its lookup on GitHub failed, as a create without an answer where gh cannot list the issues its login created, to see whether GitHub made the twin; it plans nothing over such a create. "
        "A post without an answer whose comment gh cannot look up, and a step of a project whose lookup gets no answer and that the plan does not finish either, end it with 1 as well, after its plan was carried out. It needs gh, GitHub's command line program, on the PATH, with a login for GitHub: without one it is refused in words that name gh auth login."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON, one document: where the sync run printed its plan and wrote nothing, that of coduck gh sync plan -j; else its report, with format, config, run, status, pushed and pulled, each with local, github, attribute, from and to, an issue status by its name, "
        "created, with local and github, each a list with local, github and where, edited, the edits of comments taken into their messages, posted and received, each with local, github, comment and message, conflicts, stays_local, with local, github, attribute and value, left, local_parents, the local parents left alone, each with local, github and parent, edits, moved, renamed, dropped, skipped, not_issue_files, "
        "open_items, that of a failure of blocked-by with blockers, a list with local and github for each blocker that GitHub refused, and that of a failure of parent with other, with local and github, the parent that the pair was to get, "
        "failures, each with local, github, attribute, step and answer, for a post that failed message, the id of its message, and for a step of what blocks a pair or of the parent of a pair other, the blocker or the parent, with local and github, its local issue and its twin, creates_left and folder. "
        "At a terminal the plan and the question then go to standard error",
    )
    sub.add_argument("-y", dest="yes", action="store_true", help="write without asking, and go round until nothing is left to write")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def run_command(args: argparse.Namespace) -> int:
    """Rules 730 to 732: one sync run of the sync config NAME, which asks at a terminal, writes without asking with
    -y, and prints its plan and writes nothing where nobody can answer."""
    asked = syncrun.Asked("yes" if args.yes else "terminal" if sys.stdin.isatty() else "none")
    return syncrun.run(args.name, asked, args.json, sys.stdout)


def watch_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Run until stopped, and make a sync run of the sync config NAME, one for issues in CoDuck, whenever something changed: one as it starts; "
        "one for each change of a local issue that the sync config syncs, an issue that its last sync run had in its sync set or merged with its twin, or that is in its sync set after the change, "
        "made under another name than gh-sync, under which the sync itself writes; "
        "for a project sync, one for each change of the board of its project; one at every poll of GitHub, the poll_interval of the sync config in seconds after its last sync run ended; "
        "and one at once when a choice for an open item of such an issue is recorded from another terminal, as take and retry of coduck gh sync record one. "
        "A change of any other issue starts none, as one of an issue that only another sync config syncs. "
        "Each sync run writes without asking and goes round as coduck gh sync run -y does, and waits while another sync run goes on this machine, where coduck gh sync run is refused. "
        "It never makes the first creates of a sync config: until one coduck gh sync run NAME was agreed to, at its question or with -y, it creates no issue on either side and says so once, on standard error, "
        "and a sync run of it that held a create back ends with 3, as coduck gh sync show says of the last sync run. A sync run that was given -y is that agreement also where its plan held nothing to write; one without -y whose plan held nothing to write asked nothing and is none. "
        "It prints one line for each step of a sync run once the step ended, the line that coduck gh sync log prints for the entry that says done or failed, "
        "and one line for each open item when it arises: open item, its kind, the local issue, the twin and the sync attribute. A sync run that had nothing to do prints nothing. "
        "An open item does not stop it: settle it from another terminal. Exit 130 on an interrupt, and 1, with the reason on standard error, once it can no longer work: gh is no longer on the PATH, or has no login for GitHub, which is said in words that name gh auth login; "
        "GitHub refuses gh the repository, the GitHub Project or the parent issue, or the list of the issues its login created where an earlier sync run left a create without an answer; "
        "the product or the project that the sync config names is gone; the sync config was retired; or its output was closed, "
        "where a sync run that goes then is carried to its end first. A gh that got no answer from GitHub, as one that is off the network, is waited out, "
        "also where it is that list which got no answer: one line on standard error, and no sync run before the next poll. "
        "It works on the state repository that was current when it started. It is refused for a sync config for files: run coduck gh sync run NAME at an interval, as from a timer, or from a watcher of the files. "
        "It needs gh, GitHub's command line program, on the PATH."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print each entry of the sync log that a sync run writes, as it is written, one JSON object on a line: config, the sync config, and the fields of an entry of coduck gh sync log -j, "
        "at, run, digest, step, step_id, local, github, attribute, from, to, login, result and answer; and nothing else: no line for an open item, "
        "of which a conflict, a merged text that waits and a twin that is gone each are an entry, and which coduck gh sync list counts",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def watch_command(args: argparse.Namespace) -> int:
    """Rules 785 to 790: the watch of the sync config NAME. Before each sync run it checks again what the row of
    the command checks before anything else, that gh is on the PATH: no module of the GitHub sync looks a program
    up, so the check comes from the row."""
    command = args.command

    def present() -> None:
        if command.first is not None:
            command.first(command.words)

    return syncrun.watch(args.name, args.json, sys.stdout, present)


# What waits for the user: status, diff, take and retry.

RECORDS_ONLY = (
    "It only records the choice: it writes neither side, asks GitHub nothing, needs no gh, reads no screen name and takes no lock, so it also works while a sync run goes. "
    "It writes the database, so while a sync run has a write of it open it waits, and is refused where that write does not end."
)
ISSUE = (
    "the local issue of the pair: an issue of the current state repository as coduck issue names one, in full, by its id or by its words, or a file by its path, absolute or from this folder; "
    "or, for the pair of a project and the parent issue it is synced with, project: and the project, in full, by its id or by its words, as project:4-the-split-view or project:4"
)
# How each kind of open item is settled, after its mark.
SETTLES = {
    "conflict": "a conflict. coduck gh sync diff ISSUE ATTRIBUTE prints both values and the sync base, and coduck gh sync take ISSUE ATTRIBUTE local, or github, takes one of them; for a text, a file of your own can take their place.",
    "waits": "a merged text that waits. coduck gh sync take ISSUE text merged takes the merge, and local, github or a file of your own takes another text.",
    "failure": "a failure that stays. Take its cause away: the link of a twin that is a sub-issue of another issue is then tried again by itself, "
    "while the link of a parent issue that the sync created waits for coduck gh sync retry project:NAME parent, "
    "and a failure of blocked-by goes once its blocker is taken out of the local issue or GitHub takes it, which coduck gh sync retry ISSUE blocked-by has the next sync run ask again. "
    "For every other failure coduck gh sync retry ISSUE makes the next sync run try again.",
    "gone": "a twin that is gone. Empty the twin field of the local issue to get a new twin, or write another issue into it.",
    "not-issue-file": "a paired file that is no issue file any more, or an issue with a twin that CoDuck cannot read. Mend its header.",
    "named-twice": "a twin that is named twice. Change or empty the twin fields until one local issue names it.",
}


def attributes(valued: bool, settled: bool = False) -> list[str]:
    """The sync attributes this version syncs, in their order: those in which a pair holds a value on each side, or
    all of them; after them `parent`, which a sync config that syncs the children of an issue merges for each
    of its pairs (rule 901); and last `blocked-by`, which one that syncs what blocks an issue merges (rule 914),
    but among those that coduck gh sync take settles, `settled`: a set is merged by its members and leaves no
    conflict to settle."""
    built = [attribute for attribute in (syncplan.VALUED if valued else syncconfig.ATTRIBUTES) if attribute in syncconfig.BUILT]
    return [*built, syncconfig.PART_OF, *(() if settled else (syncconfig.BLOCKED_BY,))]


def status_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print what waits for you in the sync config NAME: each open item that its last sync run left, a line each, with its mark, the local issue, its twin, the sync attribute, or a hyphen, for a post that GitHub refused the id of its message, and since when it waits; "
        "a failure of blocked-by is that of one blocker, so it is listed and counted once for each blocker that failed, with the local issue of that blocker and its twin after the sync attribute and the time at which that blocker failed, where coduck gh sync list and the report of a sync run count its pair once; "
        "a failure of parent names after the sync attribute the parent that the pair was to get, by its local issue and its twin, and for a parent issue that the sync created the issue that it is to be linked under; "
        "then the folder of open items, which that sync run wrote, or that there is none where no sync run wrote one, and how each kind among them is settled. "
        "The marks: C, a conflict, a sync attribute that both sides changed to different values or that differs in a pair with no sync base; W, a text that merged by lines and waits, with text_merge = \"confirm\"; "
        "F, a failure that stays, a write that GitHub or the local issue store refused, a message of a mirrored thread that GitHub refused to take, or a twin that gh may not read; G, a twin that is gone; "
        "H, a paired file that is no issue file any more, or an issue with a twin that CoDuck cannot read; and T, a twin that two or more local issues name. "
        "The folder holds the file STATUS, a line for each open item and for each thing that sync run wrote or created, and for each pair whose text is open a folder with local.md, github.md, base.md and merged.md. "
        f"Exit 3 while an open item remains, and 0 otherwise. {READS_ONLY}"
    )
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: format, config, folder, the path of the folder of open items, or null where no sync run wrote one, and open_items, each with kind (conflict, waits, failure, gone, not-issue-file or named-twice), local, github, attribute and since, the time it arose, for a post that GitHub refused message, the id of its message, for a failure of blocked-by, one for each blocker that failed, blocker, with local and github, the local issue of the blocker and its twin, and answer, the words it failed with, and for a failure of parent other, with local and github, the parent that the pair was to get, local null for the issue that a parent issue which the sync created is to be linked under")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def status_command(args: argparse.Namespace) -> int:
    """Rules 755, 757 and 833: prints the open items that the last sync run of the sync config NAME left, that of
    a post which GitHub refused with the id of its message, and ends with 3 while one remains. It names the folder of open items only where one is there: a sync run writes it once it
    carried a plan out, so a sync config that never ran has none. Rule 922: the open item of `blocked-by` of a pair
    is listed and counted once for each blocker whose failure the database keeps, with that blocker, and with -j
    also with the words it failed with (`syncrun.refused_blockers`, `syncplan.by_blocker`). Rule 950: the open
    item of a failure of `parent` names the parent that the failure was kept with, after the sync attribute, and
    with -j as `other` (`syncrun.failed_parents`, `syncplan.by_parent`)."""
    db = syncdb.Db()
    row = next((row for row in db.configs() if row["name"] == args.name), None)
    if row is None:
        raise common.Refused(syncdb.unknown(args.name))
    refused = syncrun.refused_messages(db, row["store_key"])
    items = [item | ({"message": refused[item["local"]]} if (item["kind"], item["attribute"]) == ("failure", "comments") and item["local"] in refused else {}) for item in db.open_items(args.name)]
    items = syncplan.by_blocker(items, syncrun.refused_blockers(db, args.name, row["store_key"]))
    items = syncplan.by_parent(items, syncrun.failed_parents(db, args.name, row["store_key"]))
    written = syncdb.open_folder(args.name)
    folder = str(written) if written.is_dir() else None
    if args.json:
        printed(syncplan.status_json(args.name, folder, items))
        return 3 if items else 0
    print(f"sync config {args.name}: {'no open items' if not items else '1 open item' if len(items) == 1 else f'{len(items)} open items'}")
    columns([(syncplan.MARKS[item["kind"]], item["local"] or "-", item["github"] or "-", (item["attribute"] or "-") + syncplan.related_words(item.get("blocker") or item.get("other")) + syncplan.message_words(item), f"since {item['since']}") for item in items])
    print(f"folder: {folder}" if folder is not None else f"folder: none: no sync run of {args.name} has written one")
    for kind, mark in syncplan.MARKS.items():
        if any(item["kind"] == kind for item in items):
            print(f"{mark}: {SETTLES[kind]}")
    return 3 if items else 0


def diff_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print, for the pair of ISSUE, the local value, the value on GitHub and the sync base of each sync attribute in which the two differ, or of ATTRIBUTE alone, whether it differs or not. "
        "The sync base is what each side held when the two were last equal, and a pair that the GitHub sync found in a twin field has none yet. An issue status is printed by its name. "
        "For a text it prints the number of lines of each and the merge by lines of the two over the sync base, with the marks of git where the two sides clash. "
        "A label that a sync config of the local issue store, not retired, names under create_with has no counterpart, so two sets of labels that differ in such labels alone do not differ; with labels as ATTRIBUTE both sets are printed as they are. "
        "The local issue is read as it is now, and its twin as the GitHub sync last read it. It is refused for an issue that the GitHub sync holds no pair of. "
        "For a project that is synced with a parent issue, project: and the project names the pair of the two, whose sync attributes are title, text, the brief, and state, open or closed. "
        "For a sync config that syncs the children of an issue, the sync attribute parent is which issue the pair is a part of: locally the local issue of a pair whose children name the local issue, the one that is merged where several do, "
        "and on GitHub the issue that the twin was a sub-issue of when the GitHub sync last read it, by its address, also where that is the twin of no pair, which the merge reads as none. "
        "For a sync config that syncs what blocks an issue, the sync attribute blocked-by is the set of issues that block the pair, among the issues that the sync config pairs: "
        "locally the local issues that the field blocked-by of the local issue names, and on GitHub the issues that blocked the twin when the GitHub sync last read it, by their addresses. "
        "With parent or blocked-by as ATTRIBUTE it is refused until a sync run of a sync config that syncs it has read it from GitHub for the pair, in words that name that sync config. "
        "Without ATTRIBUTE such a relation is not compared, and the last line says so in those words, one line for the relations that the same sync configs sync: where it stands, no sync attribute differs says nothing of them. "
        f"{READS_ONLY}"
    )
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: format, local, github, and attributes, each with attribute, local, github and base, null or its local and its github, the values in full, a set as a sorted list, an issue status by its name, a parent as a local issue or an address, or null, and what blocks the pair as a sorted list of local issues or of addresses; a text also with merged, the merge by lines, and clashes; and where no ATTRIBUTE is named and a relation was not compared since no sync run has read it yet, not_read, the list of those relations, parent, blocked-by or both")
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", nargs="?", metavar="ATTRIBUTE", choices=attributes(True), help=f"the sync attribute to print, one of {', '.join(attributes(True))}")


def full(value: object, twin: str | None = None, names: Mapping[str, Mapping[str, str]] | None = None) -> object:
    """A value as diff -j gives it, in full: a set as a sorted list, and with the twin and the names of the issue
    statuses the state of that twin by the name of its issue status, as every document names one
    (`syncplan.status_name`)."""
    if isinstance(value, frozenset):
        return sorted(value)
    return value if twin is None or names is None else syncplan.status_name(names, twin, value)


def words(attribute: str, value: object, names: Mapping[str, str]) -> str:
    """A value as diff prints it: a text by the number of its lines, a set by its values, an issue status by its
    name, and none for none."""
    if attribute == "text":
        text = syncvalues.text_form(value)
        lines = text.count("\n") + 1 if text else 0
        return f"{lines} line{'' if lines == 1 else 's'}"
    if isinstance(value, frozenset):
        return ", ".join(sorted(value)) or "none"
    return "none" if value is None else names.get(str(value), str(value))


def diff_command(args: argparse.Namespace) -> int:
    """Rule 758: prints the two values and the sync base of the pair that ISSUE names, for each sync attribute that
    differs or for the one named. Rule 923: with no sync attribute named, it ends with a line for the relations
    between issues that a sync config syncs and that no sync run has read from GitHub for the pair, which it
    could not compare, and with -j it names them in `not_read`, which the document holds only then."""
    local, twin, found, not_read = syncrun.differences(args.issue, args.attribute)
    names = syncrun.status_names()
    if args.json:
        document = []
        by_repository = syncrun.names_by_repository()
        for one in found:
            there = (twin, by_repository) if one.attribute == "state" else ()
            base = None if one.base is None else {"local": full(one.base.local), "github": full(one.base.github, *there)}
            document.append({"attribute": one.attribute, "local": full(one.local), "github": full(one.github, *there), "base": base} | ({} if one.merged is None else {"merged": one.merged, "clashes": one.clashes}))
        printed({"format": FORMAT, "local": local, "github": twin, "attributes": document} | ({"not_read": [relation for relations, _ in not_read for relation in relations]} if not_read else {}))
        return 0
    print(f"{local} and {twin}" if found else f"{local} and {twin}: no sync attribute differs")
    for one in found:
        halves = None if one.base is None else (words(one.attribute, one.base.local, names), words(one.attribute, one.base.github, names))
        print(one.attribute)
        print(f"  local   {words(one.attribute, one.local, names)}")
        print(f"  github  {words(one.attribute, one.github, names)}")
        print(f"  base    {'none: the pair has no sync base for it' if halves is None else halves[0] if halves[0] == halves[1] else f'{halves[0]} locally, {halves[1]} on GitHub'}")
        if one.merged is not None:
            print(f"  merged  by lines, {'with the marks of git where the two sides clash' if one.clashes else 'and the two sides do not clash'}:")
            for line in one.merged.split("\n") if one.merged else []:
                print(f"    {line}" if line else "")
    for _, said in not_read:
        print(said)
    return 0


def take_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Settle an open item of one sync attribute of the pair of ISSUE, which for a project synced with a parent issue is project: and the project: a conflict, or a text that merged by lines and waits. SIDE says which value the next sync run writes to both sides: "
        "local or github for the value of that side, which for the sync attribute parent moves the twin under the twin of the local parent, or the local issue under the local issue of the parent on GitHub; for a text also merged, the merge by lines of a text that waits, as the next sync run makes it of the two texts as they are then, "
        "or the path of a file that holds the text you made of the two, as a copy of the merged.md of the pair in the folder of open items that you mended; a sync run writes that folder anew, so mend a copy. "
        "The text of the file is read now, as UTF-8, and kept with the choice as it is, so the file may be removed after. "
        "A later choice for the same sync attribute takes the place of the first, and a choice that has nothing left to settle by the end of a sync run is dropped. "
        "What blocks an issue is merged blocker by blocker and leaves no conflict, so blocked-by is no ATTRIBUTE here. "
        "It is refused where the last sync run left no conflict and no merged text that waits for ATTRIBUTE of the pair, "
        "for the merge of two texts that clash, and for merged or a file where ATTRIBUTE is no text. "
        f"A failure of ATTRIBUTE is an open item that take does not settle: the refusal then says so, and names coduck gh sync retry. {RECORDS_ONLY}"
    )
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", metavar="ATTRIBUTE", choices=attributes(True, True), help=f"the sync attribute of the open item, one of {', '.join(attributes(True, True))}")
    sub.add_argument("side", metavar="SIDE", help="local, github, or for a text merged or the path of a file; a file named as one of the three words is given with its folder, as ./merged")


def take_command(args: argparse.Namespace) -> int:
    """Rule 759: records the side taken for an open item, which the next sync run writes to both sides."""
    _, local, twin = syncrun.found(args.issue)
    with writing():
        syncrun.take(args.issue, args.attribute, args.side)
    if args.side == "local":
        print(f"the next sync run writes the local {args.attribute} of {local} to {twin}")
    elif args.side == "github":
        print(f"the next sync run writes the {args.attribute} of {twin} to {local}")
    else:
        print(f"the next sync run writes the {'merge by lines' if args.side == 'merged' else f'text of {args.side}'} to the text of {local} and of {twin}")
    return 0


def retry_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Make the next sync run try again what failed for good for the pair of ISSUE, which for a project synced with a parent issue is project: and the project, or with ATTRIBUTE for that sync attribute alone: a write that GitHub or the local issue store refused, a twin that GitHub refused to create, a message of a mirrored thread that GitHub refused to take, which is a failure of the sync attribute comments, a link of a twin under the twin of its parent that failed, which is a failure of the sync attribute parent, as is the link of a parent issue that the sync created under the issue it is created under, which is tried again only so, a blocker that GitHub refused, as one of an issue that the blocker is itself blocked by, which is a failure of the sync attribute blocked-by for that one blocker, and a twin that gh could not read. "
        "A failure that stays is otherwise tried again only once one of the two sides changes, and a message that was refused not before it is tried again. Take the cause of the failure away first, as a right the login of gh lacks. "
        "A twin that GitHub refused to create is tried again by the next sync run of a sync config that selects its local issue, and the try waits while no sync config does, as where the only one selects issues on GitHub alone. "
        "A choice of coduck gh sync take for the same sync attribute stays, so a choice whose write was refused is sent again. "
        f"It is refused where nothing failed for good for the pair, or for ATTRIBUTE. {RECORDS_ONLY}"
    )
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", nargs="?", metavar="ATTRIBUTE", choices=attributes(False), help=f"the sync attribute to try again, one of {', '.join(attributes(False))}; without it, everything that failed for the pair")


def retry_command(args: argparse.Namespace) -> int:
    """Rule 760: records that the next sync run tries again what failed for the pair that ISSUE names."""
    _, local, failed = syncrun.failed_for(args.issue, args.attribute)
    with writing():
        syncrun.retry(args.issue, args.attribute)
    named = [one for one in failed if one is not None]
    print(f"the next sync run tries again what failed for {local}" + (f": {issues.joined(named)}" if named else ""))
    return 0


def log_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print the sync log of the sync config NAME, every entry in the order it was written, or with -s those written at TIME or later. The sync log holds every step of every sync run of a sync config, and no entry of it is ever changed or removed. "
        "A step is one entry or several that share its number: the first, begun, is written before a write to GitHub or to a local issue and says what the sync run is about to do; answered follows where GitHub made a new twin, with its number, or a comment that a post made, with its address; "
        "and the last says done or failed, with what GitHub answered where it failed, and for a step of a project synced with a parent issue, of the children of an issue or of what blocks an issue that had nothing to write, what it found. A step that changes neither side, as a pair found or dropped, a conflict, an issue skipped or the mark of a text that both sides changed and that was merged by lines, is one entry, which says done. "
        "A step whose last entry says neither done nor failed is open, and the next sync run of the sync config finishes it first, with entries that hold that sync run. Sync runs and steps are numbered over all sync configs of the machine. "
        "An entry that leaves its step open repeats begun or answered, with why at its end: a write that got no answer adds one, and so does a later sync run that could not finish the step, once for each cause, so that sync runs which fail alike add one between them. "
        "A line holds the time, the sync run, the number of the step, the step, what its entry says of it, the local issue, the twin, the sync attribute with its value before and after, a text as the number of its lines, "
        "and for a step that puts an issue into the project of a sync config rooted in a project or takes it out, the project it changes or the path a file is moved to; a step that writes nothing, as a conflict, holds the sync attribute alone. "
        "A step of the parent of a pair, link, unlink, add-child or remove-child, holds the sync attribute parent with the parent before and after, an issue on GitHub by its address or a local issue by its name. "
        "A step of what blocks a pair, block, unblock, add-blocker or remove-blocker, holds the sync attribute blocked-by with the one blocker that it adds, from none, or removes, to none, an issue on GitHub by its address or a local issue by its name. "
        "The line of stays-local holds, in the place of a change, the assignees or the milestone of the local issue that GitHub cannot take and that stay local. "
        "An entry of a post names its message in the place of the sync attribute, as message ID, with the address of its comment once GitHub made it. "
        f"The log is on this machine, in the database of the GitHub sync, and nothing backs it up. It is printed for a retired sync config as well. {READS_ONLY}"
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, config, and entries, each with at, run, digest, the digest of the sync config, step, step_id, which the entries of one step share, local, github, attribute, from, to, a text as its lines and its digest and an issue status as its name, "
        "login, the login a write to GitHub was made under, result, begun, answered, done or failed, and answer",
    )
    sub.add_argument("-s", dest="since", metavar="TIME", help="print the entries written at this time or later, a time as 2026-12-15T16:03:35+00:00; one without an offset is read in UTC")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def log_command(args: argparse.Namespace) -> int:
    """Rule 744: prints the entries of the sync log of the sync config NAME, from the time -s gives on."""
    db = syncdb.Db()
    if all(row["name"] != args.name for row in db.configs()):
        raise common.Refused(syncdb.unknown(args.name))
    found = db.log(args.name, args.since)
    names = syncrun.names_by_repository(db=db)
    if args.json:
        printed({"format": FORMAT, "config": args.name, "entries": [syncrun.entry_shown(entry, names) for entry in found]})
        return 0
    for entry in found:
        print(syncrun.entry_line(entry, names))
    return 0


def retire_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "End the sync config NAME: no sync run is made for it any more. Its pairs stay in the pairs cache, each twin field stays in its issue, and its sync log stays; nothing is closed or deleted on either side, and the name stays taken. "
        "It is refused for a name that is not registered, for a sync config that is retired already, and while the sync config has an open step, a step that a sync run began and did not complete: the refusal names the step, and coduck gh sync run NAME finishes it. "
        "A sync config whose file is gone or changed gets no sync run, so it is retired over such a step, which then keeps every sync config from creating a counterpart for the issue it names. It asks GitHub nothing, needs no gh and reads no screen name. "
        "It writes the database, so while a sync run has a write of it open it waits, and is refused where that write does not end."
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def retire_command(args: argparse.Namespace) -> int:
    """Rule 724: retires the sync config NAME, whose pairs and sync log stay. Rule 825: it is refused while the
    sync config has an open step that a sync run can finish (`syncrun.retirable`), as coduck gh sync new -r is. The
    steps are read in the transaction that retires, so that no sync run begins one between the two."""
    db = syncdb.Db()
    if syncrun.registered(db, args.name)["retired"] is not None:
        raise common.Refused(f"the sync config {args.name} is retired already")
    with writing(), db.transaction():
        syncrun.retirable(db, args.name)
        db.retire(args.name)
    print(f"retired sync config {args.name}")
    return 0
