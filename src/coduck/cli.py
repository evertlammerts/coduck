"""The coduck command."""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import shutil
import sys
import time
from collections.abc import Callable
from datetime import datetime
from importlib import metadata
from pathlib import Path

from coduck import (
    actions,
    assets,
    comments,
    common,
    git,
    issues,
    links,
    migrations,
    remote,
    review,
    runs,
    server,
    state,
    watch,
    wrappers,
)

SKILL = Path(__file__).resolve().parent / "SKILL.md"
POLL_SECONDS = 2
# Seconds between two reads of the signal of a change by wait, rule 423.
LOOK_SECONDS = 0.25
STATE_COMMANDS = ("products", "projects", "issues", "problems")
KEPT = "Products, projects and issues are Markdown files in CoDuck's state repository, state.git in its state folder, which the first change makes."
AS_JSON = "print JSON, as the server answers it"
ORDERED_ONLY = "-b places an item among children, issues or reviews, whose order a board shows"
NEW_USAGE = "(-t TITLE [FILE] | FILE)"
# How the command line gives right what a change refused, by the case of the refusal, after the model's words.
ENDINGS = {
    "no title": "; give the title with -t",
    "header": "; give the fields with the options, and the title and text in {source}",
    "two titles": "; give the title with -t or in {source}, not both",
    "title in text": "; change the title with set",
    "no product": "; name the product with -p, or make the issue a part of one that has one",
}
REVIEW_HELP = "the review, in full, by its branch, or by its branch and round, or one opened before 1.5.0 by its id or its words, in the place of the open review of the branch checked out here"


class Parser(argparse.ArgumentParser):
    """A parser whose help is the short option alone."""

    def __init__(self, **kwargs) -> None:
        super().__init__(add_help=False, allow_abbrev=False, **kwargs)
        self.add_argument("-h", action="help", help="show this help and exit")


def port(value: str) -> int:
    if not value.isascii() or not value.isdigit() or int(value) > 65535:
        raise argparse.ArgumentTypeError(f"not a port number: {value}")
    return int(value)


def seconds(value: str) -> int:
    if not value.isascii() or not value.isdigit():
        raise argparse.ArgumentTypeError(f"not a number of seconds: {value}")
    return int(value)


def moment(value: str) -> int:
    """Rule 209: a time as a line of the watch gives it, with its offset from UTC, in seconds since the epoch."""
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        found = None
    if found is None or found.tzinfo is None:
        raise argparse.ArgumentTypeError(f"not a time in the form of the at of a line of watch, with its offset from UTC, as 2026-12-04T09:12:00+00:00: {value}")
    return int(found.timestamp())


def parser() -> argparse.ArgumentParser:
    top = Parser(prog="coduck", description="Code reviews of branches, and products, projects and issues, all kept in a git repository of CoDuck's own, the state repository.")
    top.add_argument("-C", dest="directory", metavar="DIR", help="run as if CoDuck was started in DIR")
    top.add_argument("-n", dest="caller", metavar="NAME", help="write under NAME, or with -w on reply and comment as the reviewer through NAME, and count what NAME wrote or posted as the caller's own for wait, show -u, comments -u and watch (default: the git setting coduck.cliuser)")
    commands = top.add_subparsers(dest="command", required=True, metavar="COMMAND", parser_class=Parser)

    def command(name: str, summary: str, description: str, *, named: bool = True) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=summary, description=description)
        if named:
            sub.add_argument("-r", dest="review", metavar="REVIEW", help=REVIEW_HELP)
        return sub

    opening = command(
        "open",
        "open a review of the current branch",
        "Open a review of the current branch, in the state repository, for a product: the one -p names, or the one this clone was named for on this machine, or the one whose origin is a remote of this clone. FILE is the description, and with none the title is the branch's name until describe gives one. It prints the review's name, the branch and the product.",
        named=False,
    )
    opening.add_argument("-b", dest="base", metavar="BASE", help="the local or remote tracking branch to review against, by its short or full name (default origin's HEAD, else main, else master)")
    opening.add_argument("-p", dest="product", metavar="PRODUCT", help="the product the review is for, in full, by its id or by its words, needed once where no product fits this clone, or more than one")
    opening.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label of the review, once per label")
    opening.add_argument("-i", dest="projects", action="append", metavar="PROJECT", help="name the review in PROJECT's reviews, at their end, once per project")
    opening.add_argument("-c", dest="parents", action="append", metavar="ISSUE", help="name the review in ISSUE's reviews, at their end, once per issue")
    opening.add_argument("file", nargs="?", metavar="FILE", help="the description, or - for standard input")

    facts = "It changes no state, is new for no one and wakes no waiting caller."
    producing = command("product", "change the product", f"Change the product of a review opened before 1.5.0, and print it; a review named by its product keeps it. {facts}")
    producing.add_argument("product", metavar="PRODUCT", help="the product, in full, by its id or by its words")

    labelling = command("label", "add or take out labels", f"Add labels to the review, or take them out with -d, and print its labels. A label is any one line, whether or not the review's product offers it; a backport is a label. {facts}")
    labelling.add_argument("-d", dest="remove", action="store_true", help="take the labels out")
    labelling.add_argument("labels", nargs="+", metavar="LABEL", help="a label")

    basing = command("base", "change the base", "Change the branch the review is against, a local or remote tracking branch of the clone the command reads the review's code in, by its short or full name, and print the branch's name, which the review records.")
    basing.add_argument("base", metavar="BASE", help="the new base")

    describing = command("describe", "replace the description", "Replace the description, and with it the title; the name of the review stays.")
    describing.add_argument("file", metavar="FILE", help="the description, or - for standard input")

    showing = command(
        "show",
        "show the description, notes, threads and pending edits",
        "Show the review: its title; its name, product and author; its branch, base and state, needs-input, approved or ready while it is open; the clone this machine reads its code in, or no clone on this machine; its labels, its projects and the head and merge base it compares, and, where that head is not the head the review recorded, the recorded head and how the head here stands to it. The last line is its version. The notes come before the threads, the oldest first, each with its id. Each thread says where its lines are now, or that it is outdated, with the lines it sits on now when the diff that outdated it put its lines somewhere; a thread on a file as a whole says so.",
    )
    showing.add_argument("-u", dest="unanswered", action="store_true", help="only what waits on the caller: the open threads whose last word is another name's, a message the caller posted for the reviewer being the caller's own word, the resolved threads another name answered in after the caller's last write to the review, and the pending edits")
    showing.add_argument("-j", dest="json", action="store_true", help="print JSON, in which review is the record, each thread carries position, its lines while it is current, and place, the lines it sits on, notes holds the notes and specs the run specifications")

    for_reviewer = "Only a message can be posted for the reviewer, and only where git names the reviewer for the state repository, by coduck.webuser or else user.name."
    marking = "With -i, the message carries the mark needs input, recorded in the conversation: it ends the approval of an approved or ready review, and the ready signal with it, and changes the state of no other open review; a finished review refuses it. A message without the mark ends no approval."
    mark_help = "mark the message needs input, for one that asks something of the reviewer or reports what needs their action; it ends an approval"
    replying = command("reply", "add a message to a thread", f"Add a message to a thread, or to the conversation. With -w, post it for the reviewer: it is the reviewer's message, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {for_reviewer} {marking}")
    replying.add_argument("-w", dest="for_reviewer", action="store_true", help="post the message for the reviewer, through the caller's name")
    replying.add_argument("-i", dest="needs_input", action="store_true", help=mark_help)
    replying.add_argument("thread", metavar="THREAD", help="a thread id, or conversation")
    replying.add_argument("file", metavar="FILE", help="the message, or - for standard input")

    for name, verb in (("resolve", "Resolve"), ("reopen", "Reopen")):
        sub = command(name, f"{name} a thread", f"{verb} a thread.")
        sub.add_argument("thread", metavar="THREAD", help="a thread id")

    commenting = command(
        "comment",
        "start a thread on lines or a file of the branch",
        f"Start a thread on lines N to M of a file of the branch head, or with old of the merge base; or, with PATH alone, on the file as a whole, which with old is a file the branch deletes. A PATH whose part after its last colon is digits, or digits, a hyphen and digits, is read as a path with lines. With -w, start it for the reviewer: it is the reviewer's thread, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {for_reviewer} {marking}",
    )
    commenting.usage = "coduck comment [-h] [-r REVIEW] [-w] [-i] PATH[:N[-M]] [old] FILE"
    commenting.add_argument("-w", dest="for_reviewer", action="store_true", help="start the thread for the reviewer, through the caller's name")
    commenting.add_argument("-i", dest="needs_input", action="store_true", help=mark_help)
    commenting.add_argument("where", metavar="PATH[:N[-M]]", help="the file and its lines N to M, or the file alone for the file as a whole")
    commenting.add_argument("rest", nargs="+", metavar="[old] FILE", help="old for the merge base; the message, or - for standard input")
    commenting.set_defaults(usage=commenting)

    command("pull", "take in the pending edits", "Apply the review's pending edits to the worktree and its index, oldest first, and mark them taken; committing them is yours. It runs in a worktree of a clone of the review's product that has the review's branch checked out, also with -r, and prints a line per edit; the line of an edit that replaced earlier ones ends with the edits it replaces, oldest first.")
    readying = command(
        "ready",
        "say that nothing more is in flight",
        "Give the ready signal on an approved review: say that nothing more is in flight and that the approved commit is at a remote. Given on a review that is approved and whose approved commit a remote branch of this clone holds, as the last push or fetch left it, and refused on any other: CoDuck never pushes or fetches, so push the branch first. It checks the remote -o names, else the one the review names, else the branch's upstream where that is the branch of its own name on a remote, else the one remote whose branch of that name holds the approved commit, and the review names that remote from then on. On a review that is ready already it writes nothing, but with -o it records that remote where its branch holds the approved commit. Another head recorded for the branch, a new description or base, or a message with the mark needs input (reply -i, comment -i) after it takes the review back to needs input; a message without the mark does not.",
    )
    readying.add_argument("-o", dest="remote", metavar="REMOTE", help="the remote of this clone the ready signal checks, and the review names from then on")
    command(
        "head",
        "record the head of the branch",
        "Record the head of the review's branch, as the clone this command reads the review's code in has it, with its merge base, as the head the review recorded, whatever the branch holds: a rebase, a reset or a head behind the recorded one. The server records a branch that moved ahead within seconds, and the next write of the author's side a rebased one; a branch reset to an earlier commit is recorded by head alone. On the recorded head it writes nothing; a finished review refuses it. It is news for no one.",
    )
    noting = command("note", "add, change or remove a note", "Add a note to the review: a fact about it that nobody needs to answer, such as where its pull request is, in Markdown of at most 10000 characters. With -e, change note ID; with -d, remove it. A review of any state takes notes. A note changes no state, is new for no one and wakes no waiting caller.")
    noting.usage = "coduck note [-h] [-r REVIEW] (FILE | -e ID FILE | -d ID)"
    noting.add_argument("-e", dest="change", metavar="ID", help="change note ID to the Markdown of FILE")
    noting.add_argument("-d", dest="remove", metavar="ID", help="remove note ID")
    noting.add_argument("file", nargs="?", metavar="FILE", help="the note's Markdown, or - for standard input")
    noting.set_defaults(usage=noting)
    command("done", "end the review", "End the review, once its work has landed or is dropped. Done takes no note: say where the work landed in a note.")

    waiting = command("wait", "wait for news on the review", "Return once the review holds news for the caller, what a name other than the caller's wrote, a message the caller posted for the reviewer counting as the caller's own, or a Done by anyone; a migration, a note, a run specification, a change of the product or the labels, and a head or a remote that the review records are no news. Exit 0 on news; exit 1 when the time that -t gives runs out.")
    waiting.add_argument("-s", dest="since", metavar="VERSION", help="count news after this version, as show printed it")
    waiting.add_argument("-t", dest="timeout", type=seconds, metavar="SECONDS", help="give up after this many seconds (default: no limit)")

    registering = command(
        "register",
        "put this clone in the registry of a product",
        "Put the clone this command runs in in the registry of this machine, for the product -p names or the one whose origin is a remote of it, or take it out with -d. A command run in a clone of a product finds its reviews there. It commits nothing.",
        named=False,
    )
    registering.add_argument("-p", dest="product", metavar="PRODUCT", help="the product, in full, by its id or by its words (default: the one whose origin is a remote of this clone; with -d, every product)")
    registering.add_argument("-d", dest="remove", action="store_true", help="take the clone out of the registry")

    listing = command("list", "list the reviews", "List the open reviews, and with -a the finished ones too, by id: the name, the state, the product, branch into base, its first project and the title. A review this version cannot read is listed after them, with why.", named=False)
    listing.add_argument("-j", dest="json", action="store_true", help=AS_JSON)
    listing.add_argument("-a", dest="all", action="store_true", help="the finished reviews too")
    listing.add_argument("-p", dest="product", metavar="PRODUCT", help="only those of PRODUCT, in full, by its id or by its words")
    linking = command(
        "link",
        "print the address on github.com of a file",
        "Print the address on github.com of the file at PATH, read from the folder this command runs in, on the current branch as the remote holds it, with HEADING after a # as given. Write it in a text of an issue, a project or a review to link a file of a repository: the page shows the file from a clone a review names, and anyone else reads it on github.com. Never link a file of another repository by a relative path or a path of this machine. It fetches nothing: a branch the remote lacks as this clone knows it is refused, so push it first, or name another ref with -a.",
        named=False,
    )
    linking.usage = "coduck link [-h] [-a REF] [-o REMOTE] PATH[#HEADING]"
    linking.add_argument("-a", dest="at", metavar="REF", help="a branch, a tag, HEAD or a full commit id of the remote instead of the current branch")
    linking.add_argument("-o", dest="remote", metavar="REMOTE", help="the remote on github.com (default: the upstream remote of the branch the address names, else origin)")
    linking.add_argument("where", metavar="PATH[#HEADING]", help="the file, from the folder this command runs in, and the heading the address opens at")
    migrating = command(
        "migrate",
        "bring the reviews of the clones into the state repository",
        "Bring every review that a clone still keeps into the state repository: those of every repo of the list that versions before 1.0.0 kept, and of the clone this command runs in, a review that a version before format 6 kept under refs/redline/ among them, after the list and the drafts of the state folder of those versions are taken over. FILE maps a project name of those reviews to a product, one PROJECT PRODUCT per line, * for the reviews no line and no remote of their clone gives a product. It writes everything into the state repository in one step, checks it, and only then removes the reviews from the clones. Then it brings every review and every ref of comments of the state repository in an older format to the format this version reads, with every server of it stopped: where the state repository has a remote, it first fetches it and refuses while the remote holds one of those refs at another commit. Last, while nothing but the migration wrote the pins, it brings in the pinned projects, the pinned views and the stars of the pins file pins.json of a version before 1.5.0, where it can be read, each as a pin made now; it leaves the file as it was, and once a person pinned, unpinned, starred or renamed anything it reads the file no more. Run again, it does what is left. Exit 1 when it refused anything.",
        named=False,
    )
    migrating.add_argument("-m", dest="map", metavar="FILE", help="the map of project names to products")

    serving = command("serve", "run the review server", "Run the review server on 127.0.0.1. It runs a code block of a review only when someone asks for it in the page, within the limits that coduck.runseconds, coduck.runmemory and coduck.rundisk set for the state repository, and stops the runs still going when it stops.", named=False)
    serving.add_argument("-p", dest="port", type=port, default=8090, metavar="PORT", help="the port (default 8090; 0 picks a free one)")

    command("skill", "print the skill for agents", "Print the skill that tells agents how to work with this version of CoDuck, for the folder an agent reads its skills from.", named=False)
    command("version", "print the version", "Print the version of CoDuck that is installed.", named=False)
    command("key", "print the key that running code needs", "Print the key that the page asks for the first time someone runs a code block in a browser, and sends with every request about runs. The server makes it in the state folder when it first starts, readable by the user alone. It is the reviewer's: an agent never runs this command.", named=False)
    state_parsers(command)
    wrapper_parsers(command)
    attaching = command(
        "attach",
        "attach a file to a product, project, issue or review",
        f"Attach FILE to the product, project, issue or review NAME, as a file on main of the state repository at assets/FOLDER/NAME/FILE, by one commit, and print the line of Markdown that puts it into a text: an image for a .png, .jpg, .jpeg, .gif or .webp file, a link otherwise. The name stored is made from the name of FILE in a to z, 0 to 9 and single dots and hyphens, with -2, -3 and on where the thing's folder holds that name already in any case; bytes that a file of the folder holds already under such a name attach nothing and print the line of that file. A file holds 1 to {assets.LIMIT:,} bytes (5 MB). Nothing attached is ever changed or deleted: it stays in the history of main, on the remote and in every backup for good, so attach no secret and no large data.",
        named=False,
    )
    attaching.add_argument("kind", choices=tuple(assets.FOLDER_OF), metavar="KIND", help="product, project, issue or review")
    attaching.add_argument("name", metavar="NAME", help="the thing, in full, by its id or by its words")
    attaching.add_argument("file", metavar="FILE", help="the file to attach")
    watching = command(
        "watch",
        "print each change of issues and reviews",
        "Print one line of JSON for each change of an issue or a review that the filters keep, as it happens, and run until stopped: exit 130 on an interrupt, 0 once its output is closed, and 1 when it cannot read the state repository. It looks at main, the comments refs of issues and the review refs within a quarter of a second of a change CoDuck made and within three seconds of one made by hand, reads the state repository alone and writes nothing. A line holds at, the time of the change's commit; kind, issue or review; name, the thing's full name; event; by, the name the change was made under, as wait reads it; role, reviewer, agent or null; commit, the commit's id; subject, the first line of its message; and for an issue its state, product and labels, for a review its status, as its ref records it, product and labels, as the thing is when the line is printed, also for a line -s prints of an older change, null where it cannot be read. The filters are judged on the thing as it is then too. The events of an issue are file, a commit on main that changed its file, one line for each issue it changed, a merge by what it changed against its first parent and the commits it merged not at all, with action, the first word of a commit CoDuck made and null for one made by hand; comment, reply, resolve and reopen, with thread; and attach, a file a commit on main added to its folder of attached files, one line for each file, with asset, its address. Those of a review are open and the word of each action that wait counts as news, with thread where the action is on one, and attach as for an issue. The lines of one commit share its commit, so a line is known by its commit, its name, its event and, for an attach, its asset together. Changes made under the caller's name are left out.",
        named=False,
    )
    watching.add_argument("-k", dest="kinds", action="append", choices=tuple(watch.KINDS), metavar="KIND", help="watch issues or reviews alone, once per kind (default: both)")
    watching.add_argument("-p", dest="products", action="append", metavar="PRODUCT", help="keep what is of PRODUCT, in full, by its id or by its words, once per product, any of them")
    watching.add_argument("-i", dest="projects", action="append", metavar="PROJECT", help="keep what is in PROJECT, in full, by its id or by its words, once per project, any of them: an issue its board holds, also through the issues it is a part of, and a review it names or an issue on its board names")
    watching.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="keep what carries LABEL, once per label, every one of them")
    watching.add_argument("-s", dest="since", type=moment, metavar="TIME", help="first print every change at TIME or later, oldest first, TIME as a line's at gives it; after a restart, give the at of the last line read and drop the lines whose commit, name, event and asset were read")
    watching.add_argument("-a", dest="all", action="store_true", help="print the changes made under the caller's name too")
    remoting = command(
        "remote",
        "show, set or take away the remote of the state repository",
        "Show the remote of the state repository, set it to URL, or take it away with -d. The remote is the key remote.origin.url of the state repository's own configuration, an ordinary git remote: git's own means, as an ssh key or a credential helper, let it push there. Setting it first pushes what there is to URL as a test, within 15 seconds, and sets nothing when the test fails, which says git's words. The origin of a product is refused. The server then pushes main, the comments refs and the review refs there within seconds of every change, never forcing, and fetches what other instances pushed there, every 10 seconds while a page is open and every 2 minutes otherwise.",
        named=False,
    )
    remoting.usage = "coduck remote [-h] [-d | URL]"
    remoting.add_argument("-d", dest="drop", action="store_true", help="take the remote away")
    remoting.add_argument("url", nargs="?", metavar="URL", help="the remote, as git takes it: an address, or the path of a bare repository on this machine")
    remoting.set_defaults(usage=remoting)
    holding = command(
        "held",
        "list, try again or drop the actions held back",
        "List every action of this machine that the remote of the state repository has not taken in and that could not land on what came in, newest first, each with why and, for a change of main or of the pins, what it asked for; try one again with -t, or drop one with -d. A dropped action is gone for good.",
        named=False,
    )
    holding.usage = "coduck held [-h] [-j] [-t ID | -d ID]"
    choosing = holding.add_mutually_exclusive_group()
    choosing.add_argument("-j", dest="json", action="store_true", help="print the held actions as JSON, as the server gives them")
    choosing.add_argument("-t", dest="retry", metavar="ID", help="try the held action ID again now")
    choosing.add_argument("-d", dest="drop", metavar="ID", help="drop the held action ID for good")
    backing = command(
        "backup",
        "back up the state repository into a folder",
        "Back up the state repository NAME, by default the current one, as one moment's state into DIR: a git bundle of main, every ref under refs/coduck/, the pins among them, and the copies of the remote's refs, as state.bundle; the log of actions, the drafts, the registry of clones and the letter of this machine, where each is, copied whole under their own names, and each the state repository lacks taken out of DIR, so that nothing an earlier backup wrote there stays; and the URL of the remote, in remote, empty where there is none. It holds the lock every write takes for its whole run, so no write lands between the bundle and the files. Without a state repository it writes nothing.",
        named=False,
    )
    backing.add_argument("folder", metavar="DIR", help="the folder to write the backup into, made where it is missing")
    backing.add_argument("name", nargs="?", metavar="NAME", help="the state repository to back up, as coduck switch lists them (default: the current one)")
    switching = command(
        "switch",
        "show or change the current state repository",
        "Without NAME, list the state repositories on this machine, the current one marked; with NAME, make it the current one, which every command works on from then on. A server started before keeps serving the one it started on.",
        named=False,
    )
    switching.add_argument("name", nargs="?", metavar="NAME", help="the state repository to make current")
    joining = command(
        "join",
        "join a state repository from its remote",
        "Make the state repository NAME on this machine from the remote at URL, as another instance of it: fetch everything, make NAME the current state repository, and take a letter for the ids this instance makes. A join that stopped is finished by running it again. A server started before keeps serving the one it started on.",
        named=False,
    )
    joining.add_argument("name", metavar="NAME", help="the name of the state repository on this machine: a to z, digits and single hyphens, at most 40 characters, and not default")
    joining.add_argument("url", metavar="URL", help="the remote, as git takes it: an address, or the path of a bare repository on this machine")
    return top


def verb(verbs: argparse._SubParsersAction, name: str, summary: str, description: str, usage: str | None = None) -> argparse.ArgumentParser:
    sub = verbs.add_parser(name, help=summary, description=description)
    if usage is not None:
        sub.usage = usage
    sub.set_defaults(verb_usage=sub)
    return sub


def new_file_arguments(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("-t", dest="title", metavar="TITLE", help="the title, when FILE holds no heading of level one or there is no FILE")
    sub.add_argument("file", nargs="?", metavar="FILE", help="the Markdown, or - for standard input: its first heading of level one is the title and the rest the text, or with -t it is the text alone")


def state_parsers(command) -> None:
    """Rule 95: the commands of products, projects and issues, each with its verbs, and problems."""
    noun = {"product": "PRODUCT", "project": "PROJECT", "issue": "ISSUE"}
    kinds = {
        "product": ("make, read and change the products of the state repository", f"{KEPT} A product is a piece of software that projects and issues are about. Name a product in full (1-coduck), by its id (1) or by the words of its name (coduck) when no other product has them."),
        "project": ("make, read and change projects", f"{KEPT} A project is a unit of work with a brief; it names its issues in the order of its board. Name one in full, by its id or by its words."),
        "issue": ("report, read and change issues", f"{KEPT} An issue is something to do or decide about a product. Name one in full (19-wait-never-returns), by its id (19) or by its words when no other issue has them."),
    }
    for kind, (summary, description) in kinds.items():
        folder, thing = issues.FOLDERS[kind], noun[kind]
        verbs = command(folder, summary, description, named=False).add_subparsers(dest="verb", required=True, metavar="VERB", parser_class=Parser)
        prog = f"coduck {folder}"

        listing = verb(verbs, "list", f"list the {'products' if kind == 'product' else f'open {folder}'}", list_description(kind))
        listing.add_argument("-j", dest="json", action="store_true", help=AS_JSON)
        if kind != "product":
            listing.add_argument("-p", dest="products", action="append", metavar="PRODUCT", help="only those of PRODUCT, once per product")
        if kind == "issue":
            listing.add_argument("-s", dest="states", action="append", metavar="STATE", help="only those in STATE, once per state; a closed state needs no -a")
            listing.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="only those with LABEL, once per label: an issue needs them all")
        if kind != "product":
            listing.add_argument("-a", dest="all", action="store_true", help=f"closed {folder} too")
        if kind == "issue":
            inbox = verb(verbs, "inbox", "list the inbox, across products", "List the issues in the state inbox, those reported that nobody has triaged yet, of every product, in the columns of list.")
            inbox.add_argument("-j", dest="json", action="store_true", help=AS_JSON)
            inbox.add_argument("-p", dest="products", action="append", metavar="PRODUCT", help="only those of PRODUCT, once per product")

        shows = {"product": "a product, its labels and its text", "project": "a project, its brief and its board", "issue": "an issue"}
        showing = verb(verbs, "show", f"show {shows[kind]}", show_description(kind))
        showing.add_argument("-j", dest="json", action="store_true", help=AS_JSON)
        showing.add_argument("name", metavar=thing, help=f"the {kind}, in full, by its id or by its words")

        if kind == "product":
            making = verb(verbs, "new", "make a product", "Make a product, with a header only when it has an origin or labels, and print its name.", f"{prog} new [-h] [-o ORIGIN] [-l LABEL] {NEW_USAGE}")
            making.add_argument("-o", dest="origin", metavar="ORIGIN", help="the URL of the repository that holds its code")
            making.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label it offers, once per label")
        elif kind == "project":
            making = verb(verbs, "new", "make a project, open", "Make a project in the state open, about a product, and print its name.", f"{prog} new [-h] -p PRODUCT [-l LABEL] {NEW_USAGE}")
            making.add_argument("-p", dest="product", required=True, metavar="PRODUCT", help="the product it is about")
            making.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label of the project, once per label")
        else:
            making = verb(
                verbs,
                "new",
                "report or write an issue",
                "Report or write an issue and print its name and state. A reported issue, such as a defect you found, goes to the inbox. One made with -i or -c while work is scoped is proposed. -s gives another state. Without -p the product is that of the project or parent.",
                f"{prog} new [-h] [-p PRODUCT] [-s STATE] [-l LABEL] [-i PROJECT] [-c ISSUE] {NEW_USAGE}",
            )
            making.add_argument("-p", dest="product", metavar="PRODUCT", help="the product it is about")
            making.add_argument("-s", dest="state", metavar="STATE", help="its state: inbox, proposed, todo, in progress, paused, complete or cancelled")
            making.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label of the issue, once per label")
            making.add_argument("-i", dest="projects", action="append", metavar="PROJECT", help="make it an issue of PROJECT, at the end of its board, once per project")
            making.add_argument("-c", dest="parents", action="append", metavar="ISSUE", help="make it a part of ISSUE, at the end of its children, once per issue")
        new_file_arguments(making)

        fields = issues.SET[kind]
        if kind == "product":
            setting = verb(verbs, "set", "change the title or the origin", "Change the title or the origin of a product, or drop the origin with -d, and print the value.", f"{prog} set [-h] [-d] {thing} FIELD [VALUE ...]")
            setting.add_argument("-d", dest="drop", action="store_true", help="drop the origin")
        else:
            states = "open, closed" if kind == "project" else "inbox, proposed, todo, in progress, paused, complete, cancelled"
            setting = verb(verbs, "set", "change the title, state or product", f"Change the title, the state ({states}) or the product of {issues.ARTICLE[kind]}, and print the value.")
        setting.add_argument("name", metavar=thing, help=f"the {kind}")
        setting.add_argument("field", choices=fields, metavar="FIELD", help=f"{', '.join(fields[:-1])} or {fields[-1]}")
        setting.add_argument("value", nargs="*" if kind == "product" else "+", metavar="VALUE", help="the value, its words joined by single spaces")

        lists = issues.LISTS[kind]
        ordered = [field for field in lists if field in issues.ORDERED]
        named = ", ".join(lists[:-1]) + f" or {lists[-1]}" if len(lists) > 1 else lists[0]
        adds = {
            "product": ("offer labels", "stop offering labels"),
            "project": ("name issues, labels or reviews", "take issues, labels or reviews out"),
            "issue": ("add labels, children, blocked-by, pull-requests or reviews", "take labels, children, blocked-by, pull-requests or reviews out"),
        }[kind]
        among = issues.joined(ordered, "or") if ordered else ""
        placed = f", or with -b before an item it holds among {among}" if ordered else ""
        adding = verb(verbs, "add", adds[0], f"Add items to a list of {issues.ARTICLE[kind]}, at its end{placed}, and print the whole list. An item the list holds already stays where it is.{names_help(kind, False)}")
        if ordered:
            adding.add_argument("-b", dest="before", metavar="ITEM", help=f"place the items before ITEM (default: at the end), with {among} only")
        adding.add_argument("name", metavar=thing, help=f"the {kind}")
        adding.add_argument("field", choices=lists, metavar="FIELD", help=named)
        adding.add_argument("items", nargs="+", metavar="ITEM", help="an item to add")
        removing = verb(verbs, "remove", adds[1], f"Take items out of a list of {issues.ARTICLE[kind]}, and print the whole list.{names_help(kind, True)}")
        removing.add_argument("name", metavar=thing, help=f"the {kind}")
        removing.add_argument("field", choices=lists, metavar="FIELD", help=named)
        removing.add_argument("items", nargs="+", metavar="ITEM", help="an item to take out")
        if ordered:
            what = "an issue on the board or a review" if kind == "project" else "a child or a review"
            moves = "an issue on the board of a project before another of its issues" if kind == "project" else "a child of an issue before another of its children"
            moving = verb(
                verbs,
                "move",
                f"move {what}",
                f"Move {moves}, or a review before another of its reviews, or to the end, and print the whole list. Both are named as the list holds them, or else in full, by their id or by their words.",
                f"{prog} move [-h] [-b ITEM] {thing} FIELD ITEM",
            )
            moving.add_argument("-b", dest="before", metavar="ITEM", help="place it before ITEM (default: at the end)")
            moving.add_argument("name", metavar=thing, help=f"the {kind}")
            moving.add_argument("field", choices=ordered, metavar="FIELD", help=among)
            moving.add_argument("item", metavar="ITEM", help="the item to move")

        below = "brief" if kind == "project" else "text"
        texting = verb(verbs, "text", f"replace the {below} below the title", f"Replace everything below the title of {issues.ARTICLE[kind]} with the Markdown of FILE, which opens with no heading of level one: the title changes with set.")
        texting.add_argument("name", metavar=thing, help=f"the {kind}")
        texting.add_argument("file", metavar="FILE", help=f"the new {below}, or - for standard input")
        if kind != "product":
            comment_parsers(verbs, kind, thing, prog)

    problems = command("problems", "list what does not fit in the state repository", "Print every file of the state repository that breaks the format, every name that leads nowhere, and every review ref this version cannot read, one per line as path:line: problem, without the line where there is none: exit 0 when nothing is wrong, 1 when something is. It writes nothing.", named=False)
    problems.add_argument("-j", dest="json", action="store_true", help=AS_JSON)


def comment_parsers(verbs: argparse._SubParsersAction, kind: str, thing: str, prog: str) -> None:
    """The verbs of the comments on an issue or a project: its threads, each on the whole thing or on lines of its
    file, kept in the state repository beside main."""
    named = f"the {kind}, in full, by its id or by its words"
    posted = f"Only a message can be posted for the reviewer, and only where git names the reviewer for the state repository, by {common.WEBUSER} or else user.name."
    showing = verb(
        verbs,
        "comments",
        "show the comments",
        f"Show the threads on {issues.ARTICLE[kind]}, in the order of their ids, each with its messages: on the whole {kind}, or on the lines of its file it was written on, and then whether it is open or resolved and, for a thread on lines, where they are on main now, or that it is outdated, with the lines it sits on now when the diff that outdated it put them somewhere. The last line is the version of the comments, none before the first.",
    )
    showing.add_argument("-u", dest="unanswered", action="store_true", help="only what waits on the caller: the open threads whose last word is another name's, a message the caller posted for the reviewer being the caller's own word, and the resolved threads another name answered in after the caller's last write to the comments")
    showing.add_argument("-j", dest="json", action="store_true", help="print JSON, as the server answers it, in which each thread carries position, its lines while it is current, and place, the lines it sits on")
    showing.add_argument("name", metavar=thing, help=named)
    lines_help = "Lines count the whole file, its header included, as coduck problems counts them."
    commenting = verb(
        verbs,
        "comment",
        "start a thread",
        f"Start a thread with the message of FILE, and print its id: on the whole {kind}, or with -l on lines of its file as main holds it now, which the thread follows as main changes. {lines_help} With -w, start it for the reviewer: it is the reviewer's thread, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {posted}",
        f"{prog} comment [-h] [-w] [-l N[-M]] {thing} FILE",
    )
    commenting.add_argument("-w", dest="for_reviewer", action="store_true", help="start the thread for the reviewer, through the caller's name")
    commenting.add_argument("-l", dest="lines", type=line_span, metavar="N[-M]", help="line N, or lines N to M, of the file")
    commenting.add_argument("name", metavar=thing, help=named)
    commenting.add_argument("file", metavar="FILE", help="the message, or - for standard input")
    replying = verb(
        verbs,
        "reply",
        "answer a thread",
        f"Add the message of FILE to a thread. With -w, post it for the reviewer: it is the reviewer's message, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {posted}",
    )
    replying.add_argument("-w", dest="for_reviewer", action="store_true", help="post the message for the reviewer, through the caller's name")
    replying.add_argument("name", metavar=thing, help=named)
    replying.add_argument("thread", metavar="THREAD", help="the thread's id")
    replying.add_argument("file", metavar="FILE", help="the message, or - for standard input")
    for name, word in (("resolve", "Resolve"), ("reopen", "Reopen")):
        acting = verb(verbs, name, f"{name} a thread", f"{word} a thread.")
        acting.add_argument("name", metavar=thing, help=named)
        acting.add_argument("thread", metavar="THREAD", help="the thread's id")
    waiting = verb(
        verbs,
        "wait",
        "wait for a comment by another name",
        f"Return once the comments on the {kind} hold news for the caller: what a name other than the caller's wrote, a message the caller posted for the reviewer counting as the caller's own. A change of the {kind}'s file is no news. Without -s it counts from the caller's own last write, or else from the first comment, which may be still to come. Exit 0 on news; exit 1 when the time that -t gives runs out.",
    )
    waiting.add_argument("-s", dest="since", metavar="VERSION", help="count news after this version, as comments printed it")
    waiting.add_argument("-t", dest="timeout", type=seconds, metavar="SECONDS", help="give up after this many seconds (default: no limit)")
    waiting.add_argument("name", metavar=thing, help=named)


def line_span(value: str) -> tuple[int, int]:
    """Line N or lines N to M, as -l gives them, counted from 1 with N at most M."""
    first, dash, last = value.partition("-")
    numbers = [first, last] if dash else [first]
    if not all(n.isascii() and n.isdigit() and len(n) <= 9 and int(n) >= 1 for n in numbers) or int(numbers[0]) > int(numbers[-1]):
        raise argparse.ArgumentTypeError(f"not line N or lines N-M, counted from 1 with N at most M: {value}")
    return int(first), int(numbers[-1])


def list_description(kind: str) -> str:
    if kind == "product":
        return "List every product: its name, its origin or no origin, and its title."
    if kind == "project":
        return "List the open projects, and with -a the closed ones too: the name, the state, the product, how many issues of the board are open and closed, and the title, newest first. A project that cannot be read is listed last."
    return "List the open issues, and with -a or -s closed ones too: the name, the state, followed by blocked while an issue that blocks it is open, the product and the title, by state, then newest first. An issue that cannot be read is listed last."


def show_description(kind: str) -> str:
    known = {
        "product": "its origin, the labels it offers and those in use, how many of its issues and projects are open",
        "project": "its product, its state, its labels, its board, its reviews, each with its state or not here",
        "issue": "its product, its state, its labels, what it is a part of, its children, what blocks it and what it blocks, its pull requests and its reviews, each with its state or not here",
    }[kind]
    return f"Show {issues.ARTICLE[kind]}: {known}, its other fields, who created and changed it, its problems and its text; the last line is the version of the state repository. One that cannot be read shows its problems and its file as it is."


def names_help(kind: str, removing: bool) -> str:
    """What the help of add and remove says of how their items are named."""
    if kind == "product":
        return " A label is taken as written."
    literal = "labels are taken as written" if kind == "project" else "labels and pull requests, as owner/repo#N, are taken as written"
    named = "named as the list holds it, so that a name that leads nowhere can be taken out, or else" if removing else "named"
    return f" An issue or a review is {named} in full, by its id or by its words; {literal}."


def read_text(file: str) -> str:
    try:
        return sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise common.Refused(f"{'standard input' if file == '-' else file} is not UTF-8 text: {error}") from None


def read_as_it_is(file: str) -> str:
    """Rule 92: the text of FILE, or of standard input for -, with every line end as it stands, since a file of the
    state repository keeps the bytes a text was given in."""
    try:
        return (sys.stdin.buffer.read() if file == "-" else Path(file).read_bytes()).decode("utf-8")
    except UnicodeDecodeError as error:
        raise common.Refused(f"{source_of(file)} is not UTF-8 text: {error}") from None


def target(given: str | None, cat: issues.Catalog | None = None) -> review.Place:
    """Rules 116, 433 and 434: the review that -r names, in full, by its branch, by its branch and round, or one opened
    before 1.5.0 by its id or by its words, or without -r the open review of the current branch for a product of the
    clone the command runs in, refused with the ref of the branch's review that the clone still keeps under a prefix
    of before, where the migration would find one; its code read in the clone the command runs in where that has it."""
    cwd = Path.cwd()
    return review.here(cwd, (migrations.CLONE_REFS, migrations.FORMER_REF_PREFIX), cat) if given is None else review.found(given, cat, cwd)


def writer_of(names: common.Names, name: str, for_reviewer: bool) -> common.Writer:
    """Who a command writes as: the caller's name on the agent's side, or with -w the reviewer through that name,
    refused where the settings name no web user."""
    return common.for_reviewer(names, name) if for_reviewer else common.Writer(name, common.AGENT)


def run(args: argparse.Namespace) -> int:
    if args.directory is not None:
        try:
            os.chdir(args.directory)
        except OSError:
            raise common.Refused(f"cannot run in {args.directory}, which is no directory CoDuck can enter") from None
    if args.command in STATE_COMMANDS:
        return state_command(args)
    if args.command == "attach":
        return attach_command(args)
    if args.command == "remote":
        return remote_command(args)
    if args.command == "held":
        return held_command(args)
    if args.command == "backup":
        return backup_command(Path(args.folder))
    if args.command == "switch":
        return switch_command(args.name)
    if args.command == "join":
        return join_command(args.name, args.url)
    if args.command == "comment" and (len(args.rest) > 2 or (len(args.rest) == 2 and args.rest[0] != "old")):
        args.usage.error("give the message FILE, after the word old for the merge base")
    if args.command == "note":
        removing = args.remove is not None
        if (args.file is None) != removing or (removing and args.change is not None):
            args.usage.error("give a FILE to add a note, -e ID FILE to change one, or -d ID to remove one")
    if args.command == "skill":
        sys.stdout.buffer.write(SKILL.read_bytes())
        return 0
    if args.command == "key":
        print(runs.read_key(runs.key_file()))
        return 0
    if args.command == "version":
        try:
            version = metadata.version("coduck")
        except metadata.PackageNotFoundError:
            raise common.Refused("CoDuck runs from its source here, not from an installed package, so it has no version to print") from None
        print(f"coduck {version}")
        return 0
    if args.command == "list":
        return list_reviews(args)
    if args.command == "migrate":
        return migrate(args.map)
    if args.command == "link":
        print(links.address(Path.cwd(), args.where, args.at, args.remote))
        return 0
    names = common.screen_names()
    name = common.caller_name(names, args.caller)
    writer = writer_of(names, name, getattr(args, "for_reviewer", False))
    if args.command == "serve":
        if names.web is None:
            raise common.Refused(f"git has neither {common.WEBUSER} nor user.name set, and the server needs a name to write as; set {common.WEBUSER} for your user in git, as the Quickstart shows")
        server.serve(args.port)
        return 0
    if args.command == "watch":
        return watch_command(args, name)
    if args.command == "open":
        return open_review(args, writer)
    if args.command in WRAPPERS:
        return wrapper_command(args, writer)
    if args.command == "register":
        return register(args)
    if args.command == "show":
        cat = issues.catalog(state.read(), stamps=False)
        place = target(args.review, cat)
        view = review.state_view(place, review.load(place), cat)
        caller = name if args.unanswered else None
        show(view, caller, args.json, set() if caller is None else review.answered(place.store, place.ref, view["version"], view["threads"], caller))
        return 0
    place = target(args.review)
    if args.command == "wait":
        return wait(place, name, args.since, args.timeout)
    return review_change(place, writer, args)


def attach_command(args: argparse.Namespace) -> int:
    """Rules 268, 280 and 297: attaches FILE to the thing that KIND and NAME name, under the name -n gives or else
    coduck.cliuser, on the agent's side, and prints the line of Markdown that puts it into a text."""
    by = state.writer(args.caller)
    cat = issues.catalog(state.read(), stamps=False)
    name = issues.lookup(cat, args.kind, args.name)
    print(assets.attach(by, args.kind, name, args.file, attached_bytes(args.file))["markdown"])
    return 0


def attached_bytes(file: str) -> bytes:
    """Rule 297: the bytes of FILE, refused by its size before they are read where it holds more than a file attached
    may, and read to one byte past that limit at most."""
    with open(file, "rb") as found:
        size = os.fstat(found.fileno()).st_size
        if size > assets.LIMIT:
            raise common.Refused(assets.too_large(size, file))
        data = found.read(assets.LIMIT + 1)
    if len(data) > assets.LIMIT:
        raise common.Refused(assets.too_large(len(data), file))
    return data


def watch_command(args: argparse.Namespace, caller: str) -> int:
    """Rules 203, 204 and 208: the watch, with the products and the projects that -p and -i name looked up before it
    starts, a name that fits none or several refused, and the caller's own changes left out unless -a."""
    try:
        cat = issues.current()
        filters = watch.Filters(
            kinds=frozenset(watch.KINDS[kind] for kind in args.kinds or watch.KINDS),
            products=frozenset(issues.lookup(cat, "product", given) for given in args.products or ()),
            projects=frozenset(issues.lookup(cat, "project", given) for given in args.projects or ()),
            labels=frozenset(args.labels or ()),
            caller=None if args.all else caller,
            since=args.since,
        )
        return watch.run(filters, sys.stdout)
    except KeyboardInterrupt:
        return watch.INTERRUPTED


def review_change(place: review.Place, writer: common.Writer, args: argparse.Namespace) -> int:
    """A command that writes to a review the command names, rule 116, and says in its output which one."""
    if args.command == "pull":
        return pull(place, writer)
    if args.command == "ready":
        review.ready(place, writer, args.remote)
        print(f"{place.shown} is ready")
        return 0
    if args.command == "head":
        before = review.load(place).review
        made = review.record_head(place, writer)
        kept = (made["head"], made["mergeBase"]) == (before["head"], before["mergeBase"])
        print(f"{place.shown} has head {made['head']} recorded already" if kept else f"{place.shown} records head {made['head']}")
        return 0
    if args.command == "done":
        review.done(place, writer)
        print(f"{place.shown} is done")
        return 0
    if args.command == "note":
        return note(place, writer, args)
    if args.command == "product":
        cat = issues.catalog(state.read(), stamps=False)
        print(f"product of {place.shown}: {review.change_product(place, writer, issues.lookup(cat, 'product', args.product), cat)['product']}")
        return 0
    if args.command == "label":
        made = review.change_labels(place, writer, remove=args.labels) if args.remove else review.change_labels(place, writer, add=args.labels)
        print(f"labels of {place.shown}: {', '.join(made['labels']) or 'none'}")
        return 0
    if args.command == "base":
        print(f"{place.shown} is against {review.change_base(place, writer, args.base)['base']}")
        return 0
    if args.command == "describe":
        action = {"kind": "describe", "text": read_text(args.file)}
    elif args.command == "reply":
        action = {"kind": "reply", "thread": args.thread, "body": read_text(args.file)}
    elif args.command in ("resolve", "reopen"):
        action = {"kind": args.command, "thread": args.thread}
    else:
        old, file = len(args.rest) == 2, args.rest[-1]
        record = review.load(place).review
        action = {"kind": "thread", "anchor": review.agent_anchor(place, record, args.where, old), "body": read_text(file)}
    made = review.act(place, writer, args.command, review.action_of(action), getattr(args, "needs_input", False))
    thread = made.get("thread", args.thread if args.command == "reply" else None)
    print(f"{args.command}: {place.shown}" + ("" if thread is None else f", thread {thread}"))
    return 0


def register(args: argparse.Namespace) -> int:
    """Rule 436: puts the clone the command runs in in the registry, for the product -p names or the one whose origin
    is a remote of it, or with -d takes it out, of the product -p names or of every one, and prints a line for each
    product; it commits nothing and refuses outside a clone with git's words."""
    clone = git.common_dir(Path.cwd())
    cat = issues.catalog(state.read(), stamps=False)
    product = None if args.product is None else issues.lookup(cat, "product", args.product)
    if args.remove:
        dropped = review.unregister_clone(clone, product)
        print("\n".join(f"clone {clone} is no longer a clone of product {name} on this machine" for name in dropped) or (f"clone {clone} is in the registry for no product" if product is None else f"clone {clone} is not in the registry for product {product}"))
        return 0
    print("\n".join(f"clone {clone} is a clone of product {name} on this machine" for name in review.register_clone(clone, product, cat)))
    return 0


def open_review(args: argparse.Namespace, by: common.Writer) -> int:
    """Rules 114, 118, 119, 121 and 438 to 441: opens a review of the branch checked out where the command runs, with
    the description of FILE or none, for the product that -p names, or else the product of the clone, with the labels
    of -l, named in the reviews of the projects of -i and the issues of -c, and prints its name, its product and what
    names it."""
    cwd = Path.cwd()
    branch = git.current_branch(cwd)
    if branch is None:
        raise common.Refused("HEAD is detached; check out the branch to review")
    clone = git.common_dir(cwd)
    base, base_remote = review.base_of(clone, args.base)
    text = None if args.file is None else read_text(args.file)
    cat = issues.catalog(state.read(), stamps=False)
    product, found = review.product_for_open(clone, cat, args.product)
    projects = issues.unique(issues.lookup(cat, "project", given) for given in args.projects or ())
    parents = issues.unique(issues.lookup(cat, "issue", given) for given in args.parents or ())
    holders = [("project", held) for held in projects] + [("issue", held) for held in parents]
    name = review.open_review(clone, branch, base, text, by, product, args.labels or (), found, holders, base_remote)
    print(f"opened review {name} of {branch} for product {product}" + "".join(f", in project {p}" for p in projects) + "".join(f", a part of issue {p}" for p in parents))
    return 0


def note(place: review.Place, writer: common.Writer, args: argparse.Namespace) -> int:
    """Rule 56: adds a note, changes one with -e, or removes one with -d."""
    if args.remove is not None:
        review.remove_note(place, writer, args.remove)
        print(f"removed note {args.remove} from {place.shown}")
        return 0
    text = review.note_text(read_text(args.file))
    if args.change is not None:
        review.change_note(place, writer, args.change, text)
        print(f"changed note {args.change} of {place.shown}")
        return 0
    print(f"added note {review.add_note(place, writer, text)['note']} to {place.shown}")
    return 0


def replacing(ids: list[str]) -> str:
    """The end of the line of an edit that counts as taken: the edits it replaced, or nothing when it replaced none."""
    if not ids:
        return ""
    return f"; it replaces edit {ids[0]}" if len(ids) == 1 else f"; it replaces edits {', '.join(ids[:-1])} and {ids[-1]}"


def pull(place: review.Place, writer: common.Writer) -> int:
    """Rule 5: exits 1 when an edit clashed or could not be applied at all. The line of an edit that counts as taken
    names the edits it replaced, oldest first."""
    outcomes = review.pull(place, Path.cwd(), writer)
    if not outcomes:
        print(f"{place.shown} has no pending edits")
    for edit in outcomes:
        what = f"edit {edit['id']} of {edit['path']} by {edit['author']}"
        if edit["outcome"] == "taken":
            print(f"took {what} into the worktree and its index{replacing(edit['replaced'])}")
        elif edit["outcome"] == "clash":
            print(f"{what} clashes with the branch: resolve the conflict markers in {edit['path']}; the edit counts as taken{replacing(edit['replaced'])}", file=sys.stderr)
        else:
            print(f"{what} was not taken in, so it stays pending: {edit['reason']}", file=sys.stderr)
        if edit.get("state") == "withdrawn":
            print(f"{what} was withdrawn while it was taken in; undo its change if the withdrawal stands", file=sys.stderr)
    return 0 if all(edit["outcome"] == "taken" and edit["state"] == "taken" for edit in outcomes) else 1


def lines_words(start: int, end: int) -> str:
    return f"line {start}" if start == end else f"lines {start} to {end}"


def where(anchor: dict | None) -> str:
    if anchor is None:
        return "conversation"
    if review.is_whole(anchor):
        return f"{anchor['path']} as a whole"
    place = anchor.get("path", "the description")
    side = "old " if anchor["side"] == "old" else ""
    return f"{place}, {side}{lines_words(anchor['startLine'], anchor['endLine'])}"


def indented(text: str, by: str) -> list[str]:
    return [f"{by}{line}" if line else "" for line in text.rstrip("\n").split("\n")]


def event_lines(item: dict) -> list[str]:
    kind, at = item["type"], item["at"]
    who = item["author"] + (f" (through {item['through']})" if "through" in item else "")
    if kind == "message":
        return [f"  {who} at {at}:", *indented(item["body"], "    ")]
    if kind == "verdict":
        said = "approved" if item["verdict"] == "approve" else "reviewed"
        return [f"  {who} {said} at {at}" + (":" if item.get("summary") else ""), *indented(item.get("summary", ""), "    ")]
    if kind == "open":
        if "anchor" not in item:
            return []
        quoted = indented("\n".join(item["lines"]), "  | ") if "lines" in item else []
        return [f"  on {where(item['anchor'])} at {item['anchor'].get('commit') or item['anchor']['blob']}:", *quoted]
    if kind == "apply":
        return [f"  {who} applied the suggestion of message {item['message']} at {at}"]
    if kind == "base":
        return [f"  {who} changed the base from {review.short_ref(item['from'])} to {review.short_ref(item['to'])} at {at}"]
    if kind == review.PRODUCT:
        return [f"  {who} changed the product from {item['from']} to {item['to']} at {at}"]
    if kind == review.LABELS:
        said = [f"{verb} the labels {', '.join(item[key])}" for key, verb in (("added", "added"), ("removed", "took out")) if item.get(key)]
        return [f"  {who} {' and '.join(said)} at {at}"]
    if kind == "project":
        return [f"  {who} changed the project from {item.get('from', 'none')} to {item.get('to', 'none')} at {at}"]
    if kind == review.READY:
        return [f"  {who} gave the ready signal at {at}"]
    if kind == review.NEEDS_INPUT:
        return [f"  {who} marked the review as needing input at {at}"]
    return [f"  {who} {'resolved' if kind == 'resolve' else 'reopened'} it at {at}"]


def heading(thread: dict) -> str:
    return "conversation" if thread["id"] == review.CONVERSATION else f"thread {thread['id']} on {where(thread['anchor'])}"


def comment_heading(kind: str) -> Callable[[dict], str]:
    """How a thread on an issue or a project is headed: on the whole thing, or on the lines of its file it was
    written on."""

    def head(thread: dict) -> str:
        anchor = thread["anchor"]
        return f"thread {thread['id']} on " + (f"the {kind}" if anchor is None else lines_words(anchor["startLine"], anchor["endLine"]))

    return head


def thread_lines(thread: dict, head: Callable[[dict], str] = heading) -> list[str]:
    """A thread as show prints it: its heading, with its state and where its lines are now or that it is outdated,
    and a thread on a file as a whole, rule 122, with whether it is on a file the branch deletes and is outdated; then
    its events."""
    said = head(thread)
    if thread["id"] != review.CONVERSATION:
        said += f", {thread['state']}"
        anchor, position, place = thread["anchor"], thread["position"], thread["place"]
        if anchor is not None and review.is_whole(anchor):
            said += (", deleted by the branch" if anchor["side"] == "old" else "") + (", outdated" if position is None else "")
        elif position is not None:
            said += f", now {lines_words(position['startLine'], position['endLine'])}"
        elif anchor is not None:
            said += ", outdated" + ("" if place is None else f", placed at {lines_words(place['startLine'], place['endLine'])}")
        if thread.get("answered"):
            said += ", shown for the answer after your last write"
    return [said, *[line for item in thread["events"] for line in event_lines(item)]]


def note_lines(note: dict) -> list[str]:
    changed = f", changed by {note['changedBy']} at {note['changedAt']}" if "changedAt" in note else ""
    return [f"note {note['id']} by {note['author']} at {note['at']}{changed}", *indented(note["text"], "  ")]


def edit_lines(edit: dict) -> list[str]:
    head = f"edit {edit['id']} of {edit['path']} by {edit['author']} at {edit['at']}, {edit['state']}"
    return [head, *(indented(edit["patch"], "  ") if edit.get("patch") else [])]


def waits_on(thread: dict, caller: str) -> bool:
    """Whether the thread is open and its last word is another name's than caller's; a message that caller posted for
    the reviewer is its own word, rule 59."""
    said = review.words(thread["events"])
    return thread["state"] == "open" and bool(said) and said[-1].get("through", said[-1]["author"]) != caller


def recorded_line(view: dict) -> list[str]:
    """Rule 463: where the head shown is not the head the review recorded, the line of the recorded span and how the
    head here stands to it, by the relation of the view, or that no head is recorded; nothing where the two agree."""
    recorded = view["recorded"]
    if view["head"] == recorded["head"]:
        return []
    if recorded["head"] is None:
        return ["no head recorded"]
    stands = {"behind": "is behind it", "ahead": "is ahead of it", "diverged": "has diverged from it"}.get(view["relation"], "cannot be compared with it here")
    return [f"recorded head {recorded['head']}, merge base {recorded['mergeBase'] or 'none'}; the head here {stands}"]


def head_lines(view: dict) -> list[str]:
    """Rules 118 to 121 and 463: the head of a review as show prints it: the title; the name, the product with its
    title, or no such product where its file is gone, and who opened it when; the branch into the base, the state and
    the status; the clone this machine reads its code in, or none; the labels, the projects, those through an issue
    with the issues, and the address of before of a migrated review, each where there is one; the head and the merge
    base shown, and the recorded span where the head shown is another."""
    record, product = view["review"], view["product"]
    title = "no such product" if product["title"] is None else product["title"]
    through = {entry["project"]: entry["issues"] for entry in view["through"]}

    def projected(name: str) -> str:
        issued = through.get(name)
        return name if not issued else f"{name} (through {'issue' if len(issued) == 1 else 'issues'} {issues.joined(issued)})"

    return [
        record["title"],
        f"{view['name']}, product {product['name']} ({title}), opened by {record['author']} at {record['opened']}",
        f"{record['branch']} into {review.short_ref(record['base'])}, {record['state']}" + (f", {view['status']}" if view["status"] else ""),
        f"clone {view['clone']['path']}" if view["clone"] else "no clone on this machine",
        *([f"labels: {', '.join(view['labels'])}"] if view["labels"] else []),
        *([f"projects: {', '.join(map(projected, view['projects']))}"] if view["projects"] else []),
        *([f"formerly {view['formerly']}"] if "formerly" in view else []),
        f"head {view['head'] or 'gone'}, merge base {view['mergeBase'] or 'none'}",
        *recorded_line(view),
    ]


def waiting_threads(threads: list[dict], caller: str, answered: set[str]) -> list[dict]:
    """Rules 152 to 154: what waits on the caller among the threads, in their order: those waits_on passes, and the
    resolved ones that review.answered gives, each marked answered."""
    return [thread | {"answered": True} if thread["id"] in answered else thread for thread in threads if waits_on(thread, caller) or thread["id"] in answered]


def show(view: dict, caller: str | None, as_json: bool, answered: set[str]) -> None:
    """The review as show prints it, or with a caller, as -u gives one, what waits on that caller alone: the threads
    of waiting_threads, among them those answered, and the pending edits."""
    threads = view["threads"] if caller is None else waiting_threads(view["threads"], caller, answered)
    edits = [e for e in view["edits"] if e["state"] == "pending"]
    if as_json:
        found = {"review": view["review"], "threads": threads, "edits": edits, "version": view["version"]}
        print(json.dumps(found if caller else view | found, indent=2, ensure_ascii=False))
        return
    out = [] if caller is not None else [*head_lines(view), "", "description", *indented(view["description"], "  ")]
    notes = view["notes"] if caller is None else []
    for block in [note_lines(n) for n in notes] + [thread_lines(t) for t in threads] + [edit_lines(e) for e in edits]:
        out += ["", *block] if out else block
    print("\n".join([*out, "", f"version: {view['version']}"] if out else [f"version: {view['version']}"]))


def news_lines(item: dict, head: Callable[[dict], str] = heading) -> list[str]:
    out = [item["subject"]]
    for thread in item["threads"]:
        out += [f"  {head(thread)}", *[f"  {line}" for e in thread["events"] for line in event_lines(e)]]
    for edit in item["edits"]:
        out += [f"  {line}" for line in edit_lines(edit)]
    if item["description"] is not None:
        out += ["  the description now reads:", *indented(item["description"], "    ")]
    if item["state"] is not None:
        out += [f"  the review is {item['state']} now"]
    return out


def wait(place: review.Place, caller: str, since: str | None, timeout: int | None) -> int:
    """Returns 0 once the review holds news for caller after since, checking as waited does, and 1 once the
    timeout runs out, when there is one. It reads the state repository alone, so a clone that moves meanwhile ends
    no wait; it finds the clone it runs in first, which then enters the registry where it finds its review there, as
    every command does, rule 432."""
    review.clone_found(place)
    deadline = math.inf if timeout is None else time.monotonic() + timeout
    review.load(place)
    if since is None:
        start = review.own_last(place, caller)
        since = state.version_at(place.store, start)
    else:
        start = review.check_version(place, since)

    def news() -> tuple[str | None, list[dict]]:
        head = review.head_of(place)
        found = review.news(place, start, caller, head)
        return (state.version_at(place.store, head) if found else head), found

    if waited(news, deadline):
        return 0
    print(f"no news on {place.shown} since {since}", file=sys.stderr)
    return 1


def waited(news: Callable[[], tuple[str | None, list[dict]]], deadline: float, head: Callable[[dict], str] = heading) -> bool:
    """Prints the news that news finds with the version it answers, each thread headed by head, and answers True as
    soon as there is any; answers False once the deadline, a time.monotonic(), passes. Rule 423: it asks news again
    when the signal of a change moved, which it reads every LOOK_SECONDS, every POLL_SECONDS for a ref moved by hand,
    and once more at the deadline where it slept since it last asked, so that news the signal did not tell of is never
    answered as none."""
    while True:
        # Read before the news, so that a write this value misses moved its ref after news read it.
        moved, asked = common.signalled(), time.monotonic()
        version, found = news()
        if found:
            print("\n".join([line for item in found for line in news_lines(item, head)] + [f"version: {version}"]))
            return True
        slept = False
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                if slept:
                    break
                return False
            time.sleep(min(LOOK_SECONDS, left))
            slept = True
            if time.monotonic() - asked >= POLL_SECONDS or common.signalled() != moved:
                break


def list_reviews(args: argparse.Namespace) -> int:
    """Rules 115, 117 and 118: the open reviews, and with -a the finished ones too, of the product -p names when it
    names one, as rows by id, a column that no row fills left out, then each review ref this version cannot read, in
    the order of the listing, unless -p names a product; or with -j the listing's entries those filters keep, as the
    server answers them. It reads no screen name."""
    cat = issues.catalog(state.read(), stamps=False)
    product = None if args.product is None else issues.lookup(cat, "product", args.product)
    entries = [
        entry
        for entry in review.listing(cat)["reviews"]
        if ("refused" in entry and product is None) or ("refused" not in entry and (args.all or entry["state"] == "open") and (product is None or entry["product"]["name"] == product))
    ]
    if args.json:
        print_json({"reviews": entries})
        return 0
    read = sorted((entry for entry in entries if "refused" not in entry), key=lambda entry: issues.order(entry["name"]))
    rows = [
        (entry["name"], entry["status"] or entry["state"], entry["product"]["name"], f"{entry['branch']} into {review.short_ref(entry['base'])}", (entry["projects"] or [""])[0], entry["title"])
        for entry in read
    ]
    widths = [max((len(row[i]) for row in rows), default=0) for i in range(5)]
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False) if width), row[-1]]))
    for entry in entries:
        if "refused" in entry:
            print(f"{entry['name']}: {entry['refused']}")
    return 0


def migrate(map_file: str | None) -> int:
    """Rule 123: brings the reviews the clones keep into the state repository, with the products of the map file when
    one is given, prints what the migration did and, on standard error, what it refused, and exits 1 when it refused
    anything. It reads no screen name."""
    report = migrations.migrate(None if map_file is None else Path(map_file))
    for line in report.lines:
        print(line)
    for words in report.refusals:
        print(f"coduck: {words}", file=sys.stderr)
    return 1 if report.refused else 0


def state_command(args: argparse.Namespace) -> int:
    """Rule 95: a command of products, projects or issues, or problems. The names it writes under are read in the
    state repository, never in the repo it runs in, and a command that writes nothing leaves -n unread. A text or a
    title the model refuses is said in the model's words, and then how to give it right on the command line."""
    if args.command == "problems":
        return problems(args.json)
    kind = issues.KIND_OF[args.command]
    if args.verb in ("list", "inbox"):
        return state_list(kind, args)
    if args.verb == "show":
        return state_show(kind, args)
    if args.verb in COMMENT_VERBS:
        return comment_command(kind, args)
    try:
        return state_change(kind, args)
    except issues.Unfit as unfit:
        raise common.Malformed(f"{unfit}{ENDINGS[unfit.case].format(source=unfit.source)}") from None


def remote_command(args: argparse.Namespace) -> int:
    """Rule 112: shows the remote of the state repository, sets it once a test push to it went through, or takes it
    away with -d; it reads no name."""
    if args.drop and args.url is not None:
        args.usage.error("give a URL to set the remote, or -d to take it away, not both")
    if args.drop:
        remote.set_url(None)
        print("the state repository has no remote")
    elif args.url is not None:
        print(f"the state repository pushes to {remote.set_url(args.url)}")
    else:
        found = remote.url()
        print("no remote" if found is None else f"remote: {found}")
    return 0


def held_words(entry: dict) -> str:
    """Rule 464 of the commands: KIND on THING of a held entry, its held parts' things joined."""
    things = []
    for part in entry["parts"]:
        thing = actions.thing_of(part["ref"])
        things.append("main" if part["ref"] == actions.MAIN else "the pins" if part["ref"].startswith(actions.PINS) else part["ref"] if thing is None else f"{thing['kind']} {thing['name']}")
    return f"{entry['kind']} on {' and '.join(dict.fromkeys(things))}"


def drafts_of(shows: dict, entry: dict) -> int:
    """How many drafts a held Post all consumed: those it shows, else the ids its entry names of them."""
    if isinstance(shows.get("drafts"), list):
        return len(shows["drafts"])
    drafts = entry.get("drafts")
    return len(drafts.get("ids") or []) if isinstance(drafts, dict) else len(drafts or [])


def held_command(args: argparse.Namespace) -> int:
    """Rules 390 and 464: lists the held actions of this machine, newest first, with -j as GET /api/held gives them,
    tries one again with -t, as its own writer, or drops one with -d; it reads no name."""
    if args.retry is not None:
        entry = actions.held_entry(args.retry).entry
        try:
            actions.retry(args.retry)
        except actions.HeldAgain as again:
            raise common.Refused(f"{args.retry} is held back again: {again}") from None
        print(f"{args.retry} landed: {held_words(entry)}")
        return 0
    if args.drop is not None:
        print(f"dropped {args.drop}: {held_words(actions.drop(args.drop))}")
        return 0
    view = actions.held_view()
    if args.json:
        print(json.dumps(view, indent=2, ensure_ascii=False))
        return 0
    blocks = []
    for item in view["held"]:
        entry = actions.held_entry(item["id"]).entry
        lines = [f"held {item['id']}: {held_words({'kind': item['kind'], 'parts': item['parts']})}, made by {entry['by'].get('name')} at {item['at']}"]
        lines += [f"  {line}" for reason in item["reasons"] for line in reason.split("\n")]
        shows = item["shows"]
        if item["kind"] == "post":
            lines.append(f"  a Post all of {drafts_of(shows, entry)} drafts, verdict {shows.get('verdict')}")
        elif isinstance(shows.get("words"), str):
            lines.append(f"  {shows['words']}")
        blocks.append("\n".join(lines))
    found = actions.counts()
    print("\n\n".join([*blocks]) + ("\n" if blocks else "") + f"pending: {found['pending']}, held back: {found['held']}, log: {found['bytes']} bytes")
    return 0


def backup_command(folder: Path) -> int:
    """Rule 412: backs up the state repository the command works on, the one NAME names or else the current one, as
    one moment's state, under the write lock for the whole run: a bundle of main, every ref under refs/coduck/ and the
    copies under refs/fetched/, the files of its folder that git does not hold, each copied whole by a new file and a
    rename, and the remote's URL. Each of those files the state repository lacks is taken out of the folder, where an
    earlier backup, of it or of another state repository, left one, so that the folder holds one state repository of
    one moment."""
    where = state.repository()
    if where is None:
        print(f"nothing to back up: there is no state repository at {state.path()}")
        return 0
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    home = common.repository_dir()
    with actions.locked():
        refs = [ref for ref in (actions.MAIN, *sorted(git.listing(where, ["refs/coduck/", actions.FETCHED]))) if ref == actions.MAIN or ref.startswith(("refs/coduck/", actions.FETCHED))]
        git.bundle(where, folder / "state.bundle", refs)
        actions.copied_to(folder / actions.FILE)
        if not actions.path().is_file():
            (folder / actions.FILE).unlink(missing_ok=True)
        for file in ("clones.json", "letter"):
            if (home / file).is_file():
                copied(home / file, folder / file)
            else:
                (folder / file).unlink(missing_ok=True)
        # A backup of a version before 1.5.0 copied the pins file, whose pins this one holds in the bundle.
        (folder / "pins.json").unlink(missing_ok=True)
        if (home / "drafts").is_dir():
            kept = folder / ".drafts.new"
            shutil.rmtree(kept, ignore_errors=True)
            shutil.copytree(home / "drafts", kept)
            shutil.rmtree(folder / "drafts", ignore_errors=True)
            os.replace(kept, folder / "drafts")
        else:
            shutil.rmtree(folder / "drafts", ignore_errors=True)
        url = git.own_config(where, remote.KEY)
        (folder / ".remote.new").write_text("" if url is None else f"{url}\n", encoding="utf-8")
        os.replace(folder / ".remote.new", folder / "remote")
    print(f"backed up the state repository {where} into {folder}")
    return 0


def copied(source: Path, target: Path) -> None:
    new = target.with_name(f".{target.name}.new")
    shutil.copyfile(source, new)
    os.replace(new, target)


def switch_command(name: str | None) -> int:
    """Rules 407, 409 and 410, and rule 466 of the commands: without NAME, a line for each state repository of this
    machine, default first and the others by name, the current one marked, with its remote and its ids; with NAME,
    makes it current, by a new file and a rename of current, and says what a server started before serves. It reads
    no screen name."""
    try:
        was = common.current()
    except common.Refused:
        was = None
    if name is None:
        columns([(f"{'*' if each == was else ' '} {each}", *repository_line(each)) for each in common.repositories()])
        return 0
    if not common.is_repository(name):
        raise common.Refused(common.no_repository(name))
    if name == was:
        print(f"the current state repository is {name} already")
        return 0
    common.make_current(name)
    print(f"the current state repository is {name}")
    if was is not None:
        print(f"a server started before serves {was} until it is started again")
    return 0


def repository_line(name: str) -> tuple[str, str]:
    """Rule 466 of the commands: the remote's URL of the state repository NAME, without its credentials, or no
    remote, and its ids as its letter reads, rule 403."""
    folder = common.repository_dir(name)
    store = folder / "state.git"
    try:
        url = git.own_config(store, remote.KEY) if os.path.lexists(store) else None
    except git.GitError as error:
        url, shown = None, f"no remote read: {error}"
    else:
        url = None if url is None else issues.without_secrets(url)
        shown = "no remote" if url is None else url
    try:
        found = common.letter_of(folder)
    except common.Refused as refusal:
        return shown, str(refusal)
    if found.letter is None:
        return shown, f"letter pending: run coduck join {name} {url or 'URL'} again"
    return shown, f"instance {found.letter}" if found.letter else "ids of digits"


def join_command(name: str, url: str) -> int:
    """Rules 401 and 408, and rule 465 of the commands: makes the state repository NAME on this machine from the
    remote at URL, makes it current and takes its letter, or finishes a join that stopped, and, where it made another
    state repository current than the one that was, says that a server started before serves that one. It reads no
    screen name, and names the URL without its credentials."""
    letter, was = remote.join(name, url)
    print(f"joined {name} from {issues.without_secrets(url)} as instance {letter}; it is the current state repository now")
    if was is not None:
        print(f"a server started before serves {was} until it is started again")
    return 0


COMMENT_VERBS = ("comments", "comment", "reply", "resolve", "reopen", "wait")


def comment_command(kind: str, args: argparse.Namespace) -> int:
    """A verb of the comments on an issue or a project. The names it writes under are read in the state repository;
    a write's name first, then the thing, named in full, by its id or by its words; comments without -u leaves -n
    unread."""
    if args.verb in ("comments", "wait"):
        return comment_read(kind, args)
    by = comment_writer(args)
    cat = issues.catalog(state.read(), stamps=False)
    name = issues.lookup(cat, kind, args.name)
    if args.verb == "comment":
        at = {} if args.lines is None else {"anchor": {"startLine": args.lines[0], "endLine": args.lines[1], "blob": comments.text_blob(cat, issues.found_thing(cat, kind, name))}}
        made = comments.act(by, kind, name, comments.action_of({"kind": "thread", "body": read_text(args.file)} | at), cat)
        print(f"thread {made['thread']} on {kind} {name}" + ("" if args.lines is None else f", {lines_words(*args.lines)}"))
        return 0
    body = {"body": read_text(args.file)} if args.verb == "reply" else {}
    comments.act(by, kind, name, comments.action_of({"kind": args.verb, "thread": args.thread} | body), cat)
    said = {"reply": f"reply in thread {args.thread} of {kind} {name}", "resolve": f"thread {args.thread} of {kind} {name}: resolved", "reopen": f"thread {args.thread} of {kind} {name}: open"}
    print(said[args.verb])
    return 0


def comment_read(kind: str, args: argparse.Namespace) -> int:
    """comments, which prints the threads, those that wait on the caller with -u, or the server's view with -j, and
    wait; the caller's name is read only where it counts."""
    deadline = math.inf if getattr(args, "timeout", None) is None else time.monotonic() + args.timeout
    caller = state.writer(args.caller).name if args.verb == "wait" or args.unanswered else None
    cat = issues.catalog(state.read(), stamps=False)
    name = issues.lookup(cat, kind, args.name)
    if caller is not None and args.verb == "wait":
        return comment_wait(kind, name, caller, args.since, deadline)
    view = comments.view(kind, name, cat)
    answered = set() if caller is None or view["version"] is None else review.answered(state.path(), comments.ref(kind, name), view["version"], view["threads"], caller)
    shown = view if caller is None else view | {"threads": waiting_threads(view["threads"], caller, answered)}
    if args.json:
        print_json(shown)
        return 0
    threads = [line for thread in shown["threads"] for line in thread_lines(thread, comment_heading(kind))]
    print("\n".join([f"{kind} {name}: {cat.things[kind][name].title}", *threads, f"version: {view['version'] or 'none'}"]))
    return 0


def comment_writer(args: argparse.Namespace) -> common.Writer:
    """The writer of a comment: the caller on the agent's side, or with -w the reviewer through the caller, by the
    names of the settings."""
    names = state.names()
    return writer_of(names, common.caller_name(names, args.caller), getattr(args, "for_reviewer", False))


def comment_wait(kind: str, name: str, caller: str, since: str | None, deadline: float) -> int:
    """Returns 0 once the comments on the thing hold news for caller after since, or else after the caller's own last
    write, or from the first comment when the caller made none, checking as waited does; 1 once the deadline
    passes."""
    if since is None:
        start = comments.own_last(kind, name, caller)
        since = None if start is None else state.version_at(state.path(), start)
    else:
        start = comments.check_version(kind, name, since)
    if waited(lambda: comments.news(kind, name, start, caller), deadline, comment_heading(kind)):
        return 0
    print(f"no news on {kind} {name}" + ("" if since is None else f" since {since}"), file=sys.stderr)
    return 1


def counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def problems(json_wanted: bool) -> int:
    """Rule 93: every problem of the state repository, or how much it holds when there is none; exits 1 when there is
    one."""
    cat = issues.catalog(state.read(), stamps=False)
    found = [*cat.problems, *issues.log_problems()]
    if json_wanted:
        print_json(issues.problems_view(cat))
    elif found:
        print("\n".join(problem.shown() for problem in found))
    else:
        things = [counted(len(cat.things[kind]), kind) for kind in ("product", "project", "issue")]
        print(f"no problems in {things[0]}, {things[1]} and {things[2]}")
    return 1 if found else 0


def columns(rows: list[tuple[str, ...]]) -> None:
    """Prints rows as list_reviews does: every column but the last padded to its widest cell, two spaces between."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)] if rows else []
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False)), row[-1]]))


def state_words(row: dict) -> str:
    if row.get("unreadable"):
        return "cannot be read"
    return row["state"] + (", blocked" if row.get("blocked") else "")


def product_name(row: dict) -> str:
    return row["product"]["name"] if row["product"] and row["product"]["title"] is not None else "no product"


def kept(kind: str, row: dict, args: argparse.Namespace, products: set[str], states: list[str]) -> bool:
    """Rule 95: whether a row is listed: of a product -p names, in a state -s names or else open or unreadable unless
    -a lists them all, and with every label -l names."""
    if products and (row["product"] is None or row["product"]["name"] not in products):
        return False
    if states:
        if row["state"] not in states:
            return False
    elif not getattr(args, "all", False) and not row["unreadable"] and row["state"] not in (issues.OPEN if kind == "issue" else ("open",)):
        return False
    return all(label in row["labels"] for label in getattr(args, "labels", None) or ())


def state_list(kind: str, args: argparse.Namespace) -> int:
    """Rule 95: the rows of a kind that the filters keep, in the listing's order, as columns or as the server's JSON."""
    cat = issues.catalog(state.read())
    products = {issues.lookup(cat, "product", given) for given in getattr(args, "products", None) or ()}
    states = ["inbox"] if args.verb == "inbox" else [issues.state_value("issue", given) for given in getattr(args, "states", None) or ()]
    found = issues.listing(kind, cat)
    plural = issues.FOLDERS[kind]
    rows = found[plural] if kind == "product" else [row for row in found[plural] if kept(kind, row, args, products, states)]
    if args.json:
        print_json({"version": found["version"], plural: rows})
    elif kind == "issue":
        columns([(row["name"], "unreadable" if row["unreadable"] else state_words(row), product_name(row), row["title"]) for row in rows])
    elif kind == "project":
        columns([(row["name"], "unreadable" if row["unreadable"] else row["state"], product_name(row), opened_and_closed(row["counts"]), row["title"]) for row in rows])
    else:
        columns([(row["name"], row["origin"] or "no origin", row["title"]) for row in rows])
    return 0


def opened_and_closed(counts: dict[str, int]) -> str:
    opened = sum(counts[state] for state in issues.OPEN)
    return f"{opened} open, {counts['complete'] + counts['cancelled']} closed"


def problem_text(problem: dict) -> str:
    return f"{problem['path']}: {problem['words']}" if problem["line"] is None else f"{problem['path']}:{problem['line']}: {problem['words']}"


def board_lines(rows: list[dict]) -> list[str]:
    """Rule 94: a board as show prints it, one row a line, each level of children two spaces deeper."""
    out = []
    work = [(row, 1) for row in reversed(rows)]
    while work:
        row, depth = work.pop()
        pad = "  " * depth
        if row["missing"]:
            out.append(f"{pad}{row['name']}  not found")
            continue
        mark = " (loop)" if row["loop"] else " (shown above)" if row["repeat"] else ""
        out.append(f"{pad}{row['name']}  {state_words(row)}  {row['title']}{mark}")
        work += [(child, depth + 1) for child in reversed(row["children"])]
    return out


def field_text(field: dict) -> str:
    return field["value"] if "value" in field else ", ".join(field["items"])


def product_line(view: dict) -> str:
    if view["product"] is not None and view["product"]["title"] is not None:
        return f"product: {view['product']['name']} ({view['product']['title']})"
    named = next((field_text(field) for field in view["fields"] if field["key"] == "product"), None)
    return f"product: none, {named} names no product" if named else "product: none"


def label_use(use: dict) -> str:
    said = [counted(use[key], word) for key, word in (("issues", "issue"), ("projects", "project")) if use[key]]
    return f"{use['label']} ({', '.join([*said, *([] if use['offered'] else ['not offered'])])})"


def issue_lines(view: dict) -> list[str]:
    lines = [product_line(view), f"state: {state_words(view)}"]
    if view["labels"]:
        lines.append(f"labels: {', '.join(view['labels'])}")
    holders = [f"project {p['name']} ({p['title']})" for p in view["partOf"]["projects"]] + [f"issue {p['name']} ({p['title']})" for p in view["partOf"]["issues"]]
    if holders:
        lines.append(f"part of: {', '.join(holders)}")
    if view["board"]:
        lines += ["children:", *board_lines(view["board"])]
    if view["blockedBy"]:
        lines.append("blocked by:")
        for blocker in view["blockedBy"]:
            lines.append(f"  {blocker['name']}  not found" if blocker["missing"] else f"  {blocker['name']}  {state_words(blocker)}  {blocker['title']}")
    if view["blocks"]:
        lines.append(f"blocks: {', '.join(view['blocks'])}")
    if view["pullRequests"]:
        lines.append(f"pull requests: {', '.join(view['pullRequests'])}")
    return lines


def project_lines(view: dict) -> list[str]:
    lines = [product_line(view), f"state: {view['state']}"]
    if view["labels"]:
        lines.append(f"labels: {', '.join(view['labels'])}")
    if view["board"]:
        lines += ["board:", *board_lines(view["board"])]
    return lines


def product_lines(view: dict) -> list[str]:
    lines = []
    if view["origin"]:
        lines.append(f"origin: {view['origin']}")
    if view["labels"]:
        lines.append(f"labels offered: {', '.join(view['labels'])}")
    if view["labelsInUse"]:
        lines.append(f"labels in use: {', '.join(label_use(use) for use in view['labelsInUse'])}")
    return [*lines, *(f"{kind}: {view[kind]['open']} open, {view[kind]['closed']} closed" for kind in ("issues", "projects"))]


def thing_lines(kind: str, view: dict) -> list[str]:
    """Rules 95 and 121: what show prints of a thing above its version: the title line, then for one that cannot be
    read its problems and its file as it is, and for any other the lines of its kind, its reviews, each with its state
    or not here, the fields that kind gives no meaning, who created and changed it, its problems, and its text. A line
    without a value is left out."""
    head = f"{kind} {view['name']}: {view['title']}"
    problems = [f"  {problem_text(problem)}" for problem in view["problems"]]
    if view["unreadable"]:
        return [head, "cannot be read:", *problems, *(["", *indented(view["raw"], "  ")] if view["raw"] else [])]
    lines = [head, *{"issue": issue_lines, "project": project_lines, "product": product_lines}[kind](view)]
    if view.get("reviews"):
        lines.append("reviews: " + ", ".join(f"{found['name']} ({found['state'] if found['here'] else 'not here'})" for found in view["reviews"]))
    other = [field for field in view["fields"] if field["key"] not in issues.KNOWN[kind]]
    if other:
        lines += ["other fields:", *(f"  {field['key']}: {field_text(field)}".rstrip(" ") for field in other)]
    for key in ("created", "changed"):
        if view[key] is not None:
            lines.append(f"{key} by {view[key]['by']} at {view[key]['at']}")
    if problems:
        lines += ["problems:", *problems]
    if view["text"]:
        lines += ["", *indented(view["text"], "  ")]
    return lines


def state_show(kind: str, args: argparse.Namespace) -> int:
    """Rule 95: one thing, named in full, by its id or by its words, as lines or as the server's JSON."""
    cat = issues.catalog(state.read())
    found = issues.one(kind, issues.lookup(cat, kind, args.name), cat)
    if args.json:
        try:
            shown = json.dumps(found, indent=2, ensure_ascii=False)
        except RecursionError:
            name = found[kind]["name"]
            raise common.Refused(f"the board of {kind} {name} nests deeper than the command prints as JSON; the server may answer it at /api/{issues.FOLDERS[kind]}/{name}") from None
        print(shown)
        return 0
    print("\n".join([*thing_lines(kind, found[kind]), "", f"version: {found['version']}"]))
    return 0


def state_change(kind: str, args: argparse.Namespace) -> int:
    """Rule 95: a change of a thing: its usage errors first, then the writer's name, then every short form resolved
    against main as it is before the change, which checks each name again as it writes."""
    usage = args.verb_usage
    if args.verb == "new" and args.title is None and args.file is None:
        usage.error("give the title with -t, or a FILE whose first heading of level one is the title")
    if getattr(args, "before", None) is not None and args.field not in issues.ORDERED:
        usage.error(ORDERED_ONLY)
    if args.verb == "set" and getattr(args, "drop", False) and args.field != "origin":
        usage.error("-d drops the origin, and no other field")
    if args.verb == "set" and getattr(args, "drop", False) == bool(args.value):
        usage.error("give the VALUE, or drop the origin with -d and no VALUE")
    by = state.writer(args.caller)
    if args.verb == "new":
        return state_new(kind, by, args)
    cat = issues.catalog(state.read(), stamps=False)
    name = issues.lookup(cat, kind, args.name)
    if args.verb == "text":
        issues.set_text(by, kind, name, read_as_it_is(args.file), source_of(args.file))
        print(f"{kind} {name} has a new text")
        return 0
    if args.verb == "set":
        value = None if getattr(args, "drop", False) else " ".join(args.value)
        if args.field == "product" and value is not None:
            value = issues.lookup(cat, "product", value)
        made = issues.set_value(by, kind, name, args.field, value)
        print(f"{args.field} of {kind} {name}: {'none' if made['value'] is None else made['value']}")
        return 0
    target = issues.REFERENCES[kind].get(args.field)
    held = cat.things[kind][name].items(args.field)

    def item(given: str, as_written: bool = True) -> str:
        """Rule 95: an item as the list holds it, or a short form of the name of what the field names."""
        if target is None or (as_written and given in held):
            return given
        return issues.lookup(cat, target, given)

    before = None if getattr(args, "before", None) is None else item(args.before)
    if args.verb == "add":
        made = issues.add_items(by, kind, name, args.field, [item(given, False) for given in args.items], before)
    elif args.verb == "remove":
        made = issues.remove_items(by, kind, name, args.field, [item(given) for given in args.items])
    else:
        made = issues.move_item(by, kind, name, args.field, item(args.item), before)
    print(f"{args.field} of {kind} {name}: {', '.join(made['items']) or 'none'}")
    return 0


def source_of(file: str) -> str:
    return "standard input" if file == "-" else file


def state_new(kind: str, by: common.Writer, args: argparse.Namespace) -> int:
    """Rules 91 and 95: a new product, project or issue, its title from -t or from FILE's first heading, its product,
    projects and parents named by their short forms."""
    text = "" if args.file is None else read_as_it_is(args.file)
    source = issues.DEFAULT_SOURCE if args.file is None else source_of(args.file)
    labels = args.labels or ()
    if kind == "product":
        made = issues.create_product(by, args.title, text, args.origin, labels, source)
        print(f"created product {made['name']}")
        return 0
    cat = issues.catalog(state.read(), stamps=False)
    if kind == "project":
        made = issues.create_project(by, issues.lookup(cat, "product", args.product), args.title, text, labels, source)
        print(f"created project {made['name']}, open")
        return 0
    product = None if args.product is None else issues.lookup(cat, "product", args.product)
    projects = issues.unique(issues.lookup(cat, "project", given) for given in args.projects or ())
    parents = issues.unique(issues.lookup(cat, "issue", given) for given in args.parents or ())
    made = issues.create_issue(by, args.title, text, product, args.state, labels, projects, parents, source)
    print(f"created issue {made['name']}, {made['state']}" + "".join(f", in project {p}" for p in projects) + "".join(f", a part of issue {p}" for p in parents))
    return 0


# Rules 442 and 450: the commands that run git or gh as the user typed them, and of two of them the word after which
# every argument is the program's, with the program's command it is passed to.
WRAPPERS = ("worktree", "clone", "pr")
PASSING = {"worktree": ("add", "git worktree add"), "pr": ("checkout", "gh pr checkout")}
# The options that take a value, as the next argument or joined to the letter, of the command and of worktree and pr
# before their word, which wrapper_parsers gives them.
TOP_VALUED = ("-C", "-n")
VALUED = {"worktree": ("-b", "-p", "-l", "-i", "-c"), "pr": ("-p", "-l", "-i", "-c")}


def wrapper_parsers(command) -> None:
    """Rules 442, 446 and 450: the parsers of the three commands that run git or gh as the user typed them. Of
    worktree and pr, argparse reads CoDuck's options and the word add or checkout alone: split_wrapped keeps what
    follows that word from it."""
    adding = command(
        "worktree",
        "make a worktree with git and open a review of its branch",
        "Run git worktree add with every ARGUMENT after add, as given and in its order, git's options among them, and open a review of the new worktree's branch, as open does without FILE. CoDuck's options stand before add; everything after it is git's, which CoDuck reads none of, so coduck worktree add -h prints git's own help. The product, the base, the projects and the issues are found, the labels checked and the registry of clones found writable before git runs, so a wrong option makes no worktree, and the new worktree is the one git worktree list names after git and not before. When git fails nothing is opened and the command exits with git's code; a branch with an open review already gets its worktree and no second review. CoDuck never takes away what git made.",
        named=False,
    )
    adding.usage = "coduck worktree [-h] [-b BASE] [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] add ARGUMENT ..."
    adding.add_argument("-b", dest="base", metavar="BASE", help="the local or remote tracking branch to review against, by its short or full name (default origin's HEAD, else main, else master)")
    checking = command(
        "pr",
        "check out a pull request with gh and open its review",
        "Run gh pr checkout with every ARGUMENT after checkout, as given and in its order, then gh pr view of the branch gh checked out, and open its review: against the pull request's base, the branch of the remote of this clone that is the pull request's repository as the clone last fetched it, never a local branch, with its title and text as the description and its address as a note; the remote it names for the ready signal is the upstream gh set, where that is the branch of its own name. CoDuck's options stand before checkout; everything after it is gh's, which CoDuck reads none of. It needs gh, GitHub's command line program, on the PATH, and refuses before anything else without it. When gh fails nothing is opened and the command exits with gh's code; a branch with an open review already is only checked out.",
        named=False,
    )
    checking.usage = "coduck pr [-h] [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] checkout ARGUMENT ..."
    for sub, (verb, program) in ((adding, PASSING["worktree"]), (checking, PASSING["pr"])):
        sub.add_argument("-p", dest="product", metavar="PRODUCT", help="the product the review is for, in full, by its id or by its words, needed once where no product fits this clone, or more than one")
        sub.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label of the review, once per label")
        sub.add_argument("-i", dest="projects", action="append", metavar="PROJECT", help="name the review in PROJECT's reviews, at their end, once per project")
        sub.add_argument("-c", dest="parents", action="append", metavar="ISSUE", help="name the review in ISSUE's reviews, at their end, once per issue")
        sub.add_argument("wrapped", nargs="?", metavar=verb, help=f"the word {verb}, after which every ARGUMENT is passed to {program} as given")
        sub.set_defaults(wrapping=sub)
    cloning = command(
        "clone",
        "clone a repository with git and put the clone in the registry",
        "Run git clone with URL, and DIR where given, and put the new clone in the registry of clones of this machine: for the product -p names, else for the one product whose origin is the clone's remote; where no product has that origin, it makes the product first, with the title -t gives or else the last segment of URL, and the remote's URL as its origin; where several have it, it puts the clone in the list of none. No other argument reaches git: clone with git's own options by hand, and run coduck register in the clone. When git fails nothing is made and the command exits with git's code.",
        named=False,
    )
    cloning.usage = "coduck clone [-h] [-p PRODUCT | -t TITLE] URL [DIR]"
    cloning.add_argument("-p", dest="product", metavar="PRODUCT", help="the product the clone is of, in full, by its id or by its words, as for the clone of a fork (default: the one product whose origin is the clone's remote, made where none has it)")
    cloning.add_argument("-t", dest="title", metavar="TITLE", help="the title of the product made where no product has the clone's remote as its origin (default: the last segment of URL)")
    cloning.add_argument("url", metavar="URL", help="the repository, as git clone takes it")
    cloning.add_argument("folder", nargs="?", metavar="DIR", help="the folder to clone into (default: the one git makes)")
    cloning.set_defaults(wrapping=cloning)


def split_wrapped(argv: list[str]) -> tuple[list[str], list[str] | None]:
    """Rule 442: the arguments argparse reads, and those passed to git or gh as given, which never pass through
    argparse, so that git's end of options marker among them reaches git. The command's word is the first argument
    that is neither an option of the command nor the value of -C or -n; of worktree and pr, argparse reads up to and
    with the first add or checkout after it that is no value of one of CoDuck's options, and the rest is passed. Of
    every other command, and where no such word follows, argparse reads them all and None is passed."""
    at = 0
    while at < len(argv) and argv[at].startswith("-"):
        at += 2 if argv[at] in TOP_VALUED else 1
    if at >= len(argv) or argv[at] not in PASSING:
        return argv, None
    command, verb = argv[at], PASSING[argv[at]][0]
    at += 1
    while at < len(argv):
        if argv[at] == verb:
            return argv[: at + 1], argv[at + 1 :]
        at += 2 if argv[at] in VALUED[command] else 1
    return argv, None


def wrapper_usage(args: argparse.Namespace, passed: list[str] | None) -> None:
    """Rules 442, 446 and 450: the wrong uses of the wrapper commands, refused with exit 2 before anything is read,
    worktree and pr without their word and clone with both -p and -t; and the arguments after the word, kept in
    args.passed."""
    if args.command in PASSING:
        verb, program = PASSING[args.command]
        if passed is None:
            args.wrapping.error(f"coduck {args.command} takes {verb}, then the arguments of {program}")
        args.passed = passed
    if args.command == "clone" and args.product is not None and args.title is not None:
        args.wrapping.error("-p names a product that exists and -t the title of one to make: give one of them")


def wrapper_command(args: argparse.Namespace, writer: common.Writer) -> int:
    """Rules 442 to 455: worktree add, clone and pr checkout, which run git or gh as the user typed them, under the
    name the command writes as."""
    if args.command == "worktree":
        return wrappers.worktree_add(args.passed, writer, args.product, args.base, args.labels or (), args.projects or (), args.parents or ())
    if args.command == "pr":
        return wrappers.pr_checkout(args.passed, writer, args.product, args.labels or (), args.projects or (), args.parents or ())
    return wrappers.clone(args.url, args.folder, writer, args.product, args.title)


def main(argv: list[str] | None = None) -> int:
    given, passed = split_wrapped(sys.argv[1:] if argv is None else argv)
    args = parser().parse_args(given)
    wrapper_usage(args, passed)
    try:
        with common.chosen(args.name if args.command == "backup" else None), git.remembering(), contextlib.nullcontext() if is_loop(args) else git.operation():
            if args.command == "pr":
                wrappers.gh_on_path()
            # A join writes nothing of the state repository that is current as it starts, its recovery among them.
            if args.command != "join":
                actions.started()
            return run(args)
    except (common.Refused, git.GitError, OSError) as error:
        print(f"coduck: {error}", file=sys.stderr)
        return 1
    finally:
        git.end_batches()


def is_loop(args: argparse.Namespace) -> bool:
    """Rule 427: whether the command reads again and again, as the server, wait and watch do, or reads refs again to
    check what it wrote, as the migration does, or what each fetch brought, as a join does, so that it reads its refs
    and settings anew each time and is no one operation."""
    return args.command in ("serve", "wait", "watch", "migrate", "join") or getattr(args, "verb", None) == "wait"
