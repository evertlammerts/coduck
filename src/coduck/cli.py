"""The coduck command."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from coduck import git, migrations, review, runs, server, tasks

SKILL = Path(__file__).resolve().parent / "SKILL.md"
POLL_SECONDS = 2


class Parser(argparse.ArgumentParser):
    """A parser whose help is the short option alone."""

    def __init__(self, **kwargs) -> None:
        super().__init__(add_help=False, allow_abbrev=False, **kwargs)
        self.add_argument("-h", action="help", help="show this help and exit")


@dataclass(frozen=True)
class Named:
    """The review that -r names: review number of the repo the command runs in, or, with a repo name, of the repo
    registered under that name."""

    repo: str | None
    number: int


def named_review(value: str) -> Named:
    repo, slash, number = value.rpartition("/")
    if (slash and not repo) or "/" in repo or not number.isascii() or not number.isdigit() or int(number) < 1:
        raise argparse.ArgumentTypeError(f"not a review N or REPO/N: {value}")
    return Named(repo or None, int(number))


def port(value: str) -> int:
    if not value.isascii() or not value.isdigit() or int(value) > 65535:
        raise argparse.ArgumentTypeError(f"not a port number: {value}")
    return int(value)


def seconds(value: str) -> int:
    if not value.isascii() or not value.isdigit():
        raise argparse.ArgumentTypeError(f"not a number of seconds: {value}")
    return int(value)


def project(value: str) -> str:
    try:
        return review.project_name(value)
    except review.Malformed as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def parser() -> argparse.ArgumentParser:
    top = Parser(prog="coduck", description="Code reviews kept in git refs.")
    top.add_argument("-C", dest="directory", metavar="DIR", help="run as if CoDuck was started in DIR")
    top.add_argument("-n", dest="caller", metavar="NAME", help="write under NAME, or with -w on reply and comment as the reviewer through NAME, and count what NAME wrote or posted as the caller's own for wait and show -u (default: the git setting coduck.cliuser)")
    commands = top.add_subparsers(dest="command", required=True, metavar="COMMAND", parser_class=Parser)

    def command(name: str, summary: str, description: str, *, numbered: bool = True) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=summary, description=description)
        if numbered:
            sub.add_argument("-r", dest="review", type=named_review, metavar="[REPO/]N", help="review N of the repo the command runs in, or of the registered repo REPO, instead of the current branch's open review")
        return sub

    opening = command("open", "open a review of the current branch", "Open a review of the current branch.", numbered=False)
    opening.add_argument("-b", dest="base", metavar="BASE", help="the local or remote tracking branch to review against, by its short or full name (default origin's HEAD, else main, else master)")
    opening.add_argument("-p", dest="project", type=project, metavar="PROJECT", help="the project of the review: the name of an effort that can span repos, lowercase letters and digits in words joined by single hyphens")
    opening.add_argument("file", metavar="FILE", help="the description, or - for standard input")

    projecting = command("project", "set or drop the project", "Set the project of the review, the name of an effort that can span repos, or drop it with -d.")
    projecting.usage = "coduck project [-h] [-r [REPO/]N] (PROJECT | -d)"
    projecting.add_argument("-d", dest="drop", action="store_true", help="drop the project")
    projecting.add_argument("name", nargs="?", type=project, metavar="PROJECT", help="the project")
    projecting.set_defaults(usage=projecting)

    basing = command("base", "change the base", "Change the branch the review is against, a local or remote tracking branch, by its short or full name.")
    basing.add_argument("base", metavar="BASE", help="the new base")

    describing = command("describe", "replace the description", "Replace the description, and with it the title.")
    describing.add_argument("file", metavar="FILE", help="the description, or - for standard input")

    showing = command("show", "show the description, notes, threads and pending edits", "Show the review and its state, needs-input, approved or ready while it is open; the last line is its version. The notes come before the threads, the oldest first, each with its id. Each thread says where its lines are now, or that it is outdated, with the lines it sits on now when the diff that outdated it put its lines somewhere.")
    showing.add_argument("-u", dest="unanswered", action="store_true", help="only what waits on the caller: the open threads whose last word is another name's, a message the caller posted for the reviewer being the caller's own word, and the pending edits")
    showing.add_argument("-j", dest="json", action="store_true", help="print JSON, in which each thread carries position, its lines while it is current, and place, the lines it sits on, notes holds the notes and specs the run specifications")

    for_reviewer = "Only a message can be posted for the reviewer, and only where git names the reviewer, by coduck.webuser or else user.name."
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

    commenting = command("comment", "start a thread on lines of the branch", f"Start a thread on lines of the branch head, or with old of the merge base. With -w, start it for the reviewer: it is the reviewer's thread, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {for_reviewer} {marking}")
    commenting.usage = "coduck comment [-h] [-r [REPO/]N] [-w] [-i] PATH:N[-M] [old] FILE"
    commenting.add_argument("-w", dest="for_reviewer", action="store_true", help="start the thread for the reviewer, through the caller's name")
    commenting.add_argument("-i", dest="needs_input", action="store_true", help=mark_help)
    commenting.add_argument("where", metavar="PATH:N[-M]", help="the file and its lines N to M")
    commenting.add_argument("rest", nargs="+", metavar="[old] FILE", help="old for the merge base's lines; the message, or - for standard input")
    commenting.set_defaults(usage=commenting)

    command("pull", "take in the pending edits", "Apply the review's pending edits to the worktree and its index, oldest first, and mark them taken; committing them is yours. It runs in the worktree of the review's repo that has the review's branch checked out, also with -r REPO/N, and prints a line per edit; the line of an edit that replaced earlier ones ends with the edits it replaces, oldest first.")
    command("ready", "say that nothing more is in flight", "Give the ready signal on an approved review: say that nothing more is in flight. Given on a review that is approved, and refused on any other; on a review that is ready already it writes nothing. Another head of the branch, a new description or base, or a message with the mark needs input (reply -i, comment -i) after it takes the review back to needs input; a message without the mark does not.")
    noting = command("note", "add, change or remove a note", "Add a note to the review: a fact about it that nobody needs to answer, such as where its pull request is, in Markdown of at most 10000 characters. With -e, change note ID; with -d, remove it. A review of any state takes notes. A note changes no state, is new for no one and wakes no waiting caller.")
    noting.usage = "coduck note [-h] [-r [REPO/]N] (FILE | -e ID FILE | -d ID)"
    noting.add_argument("-e", dest="change", metavar="ID", help="change note ID to the Markdown of FILE")
    noting.add_argument("-d", dest="remove", metavar="ID", help="remove note ID")
    noting.add_argument("file", nargs="?", metavar="FILE", help="the note's Markdown, or - for standard input")
    noting.set_defaults(usage=noting)
    command("done", "end the review", "End the review, once its work has landed or is dropped. Done takes no note: say where the work landed in a note.")

    waiting = command("wait", "wait for news on the review", "Return once the review holds news for the caller, what a name other than the caller's wrote, a message the caller posted for the reviewer counting as the caller's own, or a Done by anyone; a migration, a note or a run specification is no news. Exit 0 on news; exit 1 when the time that -t gives runs out, or when the repo is gone from its path, as after its folder was moved, so that the wait must start again where the repo is now.")
    waiting.add_argument("-s", dest="since", metavar="VERSION", help="count news after this version, as show printed it")
    waiting.add_argument("-t", dest="timeout", type=seconds, metavar="SECONDS", help="give up after this many seconds (default: no limit)")

    bundling = command("bundle", "write a git bundle of the repo's reviews", "Write every review ref of the current repo to a git bundle, for the backup.", numbered=False)
    bundling.add_argument("file", metavar="FILE", help="the bundle file to write, replaced whole")

    pushing = command("push", "push the repo's reviews to an archive", "Push every review of the current repo to an archive repository, each under a name of its own, only ever fast forwarding.", numbered=False)
    pushing.add_argument("repository", metavar="REPOSITORY", help="the archive's URL or path; the name of a remote is refused")

    command("register", "add the current repo to the server's list", "Add the current repo to the list the server shows, without opening a review, as after restoring its reviews from a bundle.", numbered=False)

    checking = command("check", "check the epic and task files of the worktree", "Read epic and task files, whose names end in .epic.md and .task.md, from the worktree, and print what is wrong with the header of each as path:line: problem: exit 0 when nothing is, 1 when something is, 2 for a path it cannot check. It needs no review and writes nothing.", numbered=False)
    checking.add_argument("paths", nargs="*", metavar="PATH", help="an epic or task file, or a folder, which stands for the files below it that git tracks or would add (default: the current folder)")

    command("list", "list the open reviews of every registered repo", "List the open reviews of every registered repo, each with its state: needs-input, approved or ready; and a line for each repo that is missing or holds reviews this version cannot read.", numbered=False)
    command("migrate", "bring every review to this version's format", "Bring every review of every registered repo that is present to the format this version of CoDuck reads, with one commit per step on each review that needs it, and print per repo how many reviews it migrated. A review that a version before format 6 kept under refs/redline/ is moved to refs/coduck/, and the repos and drafts of the state folder of those versions are taken over first, which a first line says, with a line for each repo or file of drafts left behind because the new folder holds one of its name. A repo it cannot migrate is named with the reason, and the others are migrated still: exit 1 when it refused one.", numbered=False)

    serving = command("serve", "run the review server", "Run the review server on 127.0.0.1. It runs a code block of a review only when someone asks for it in the page, within the limits that coduck.runseconds and coduck.runmemory set, and stops the runs still going when it stops.", numbered=False)
    serving.add_argument("-p", dest="port", type=port, default=8090, metavar="PORT", help="the port (default 8090; 0 picks a free one)")

    command("skill", "print the skill for agents", "Print the skill that tells agents how to work with this version of CoDuck, for the folder an agent reads its skills from.", numbered=False)
    command("version", "print the version", "Print the version of CoDuck that is installed.", numbered=False)
    command("key", "print the key that running code needs", "Print the key that the page asks for the first time someone runs a code block in a browser, and sends with every request about runs. The server makes it in the state folder when it first starts, readable by the user alone. It is the reviewer's: an agent never runs this command.", numbered=False)
    return top


def read_text(file: str) -> str:
    try:
        return sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise review.Refused(f"{'standard input' if file == '-' else file} is not UTF-8 text: {error}") from None


def target(git_dir: Path, named: Named | None) -> int:
    if named is not None:
        return named.number
    branch = git.current_branch(Path.cwd())
    if branch is None:
        raise review.Refused("HEAD is detached; name a review with -r N")
    return review.open_review_of(git_dir, branch)


def run(args: argparse.Namespace) -> int:
    if args.directory is not None:
        try:
            os.chdir(args.directory)
        except OSError:
            raise review.Refused(f"cannot run in {args.directory}, which is no directory CoDuck can enter") from None
    if args.command == "comment" and (len(args.rest) > 2 or (len(args.rest) == 2 and args.rest[0] != "old")):
        args.usage.error("give the message FILE, after the word old for lines of the merge base")
    if args.command == "project" and args.drop == (args.name is not None):
        args.usage.error("name a project, or drop the project with -d")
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
            raise review.Refused("CoDuck runs from its source here, not from an installed package, so it has no version to print") from None
        print(f"coduck {version}")
        return 0
    if args.command == "check":
        return check(args.paths)
    if args.command == "list":
        list_reviews()
        return 0
    if args.command == "migrate":
        return migrate()
    named: Named | None = getattr(args, "review", None)
    registered = None if named is None or named.repo is None else review.find_repo(named.repo)
    names = review.screen_names(cwd=Path.cwd(), git_dir=registered)
    name = review.caller_name(names, args.caller)
    writer = review.for_reviewer(names, name) if getattr(args, "for_reviewer", False) else review.Writer(name, review.AGENT)
    if args.command == "serve":
        if names.web is None:
            raise review.Refused(f"git has neither {review.WEBUSER} nor user.name set, and the server needs a name to write as")
        server.serve(args.port)
        return 0
    git_dir = git.common_dir(Path.cwd()) if registered is None else registered
    if args.command == "register":
        repo = review.repo_name(git_dir)
        print(f"registered {repo} at {git_dir}" if review.register(git_dir) else f"{repo} at {git_dir} is registered already")
        try:
            review.check_formats(git_dir)
        except review.Refused as error:
            print(error)
        return 0
    if args.command == "bundle":
        count = review.bundle(git_dir, Path(args.file).absolute())
        print(f"wrote {count} review {'ref' if count == 1 else 'refs'} of {review.repo_name(git_dir)} to {args.file}")
        return 0
    if args.command == "push":
        return push(git_dir, args.repository)
    if args.command == "open":
        branch = git.current_branch(Path.cwd())
        if branch is None:
            raise review.Refused("HEAD is detached; check out the branch to review")
        number = review.open_review(git_dir, branch, review.base_of(git_dir, args.base), read_text(args.file), writer, args.project)
        print(f"opened review {number} of {branch} in {review.repo_name(git_dir)}")
        return 0
    if args.command == "show":
        caller = name if args.unanswered else None
        number = target(git_dir, named)
        show(review.state_view(git_dir, number, review.load(git_dir, number)), caller, args.json)
        return 0
    if args.command == "wait":
        return wait(git_dir, target(git_dir, named), name, args.since, args.timeout)
    number = target(git_dir, named)
    if args.command == "pull":
        return pull(git_dir, number, writer)
    if args.command == "ready":
        review.ready(git_dir, number, writer)
        print(f"review {number} is ready")
        return 0
    if args.command == "done":
        review.done(git_dir, number, writer)
        print(f"review {number} is done")
        return 0
    if args.command == "note":
        return note(git_dir, number, writer, args)
    if args.command == "project":
        made = review.change_project(git_dir, number, writer, None if args.drop else args.name)
        print(f"review {number} is in project {made['project']}" if made["project"] else f"review {number} is in no project")
        return 0
    if args.command == "base":
        print(f"review {number} is against {review.short_ref(review.change_base(git_dir, number, writer, args.base)['base'])}")
        return 0
    if args.command == "describe":
        action = {"kind": "describe", "text": read_text(args.file)}
    elif args.command == "reply":
        action = {"kind": "reply", "thread": args.thread, "body": read_text(args.file)}
    elif args.command in ("resolve", "reopen"):
        action = {"kind": args.command, "thread": args.thread}
    else:
        old, file = len(args.rest) == 2, args.rest[-1]
        record = review.load(git_dir, number).review
        action = {"kind": "thread", "anchor": review.agent_anchor(git_dir, record, args.where, old), "body": read_text(file)}
    made = review.act(git_dir, number, writer, args.command, review.action_of(action), getattr(args, "needs_input", False))
    print(f"{args.command}: review {number}" + (f", thread {made['thread']}" if "thread" in made else ""))
    return 0


def check(paths: list[str]) -> int:
    """Rule 30: exits 1 when a file has a problem, and 2 for a path that names nothing to check."""
    try:
        read, problems = tasks.check(Path.cwd(), paths)
    except tasks.Unknown as error:
        print(f"coduck: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(problem)
    if not problems:
        print(f"{len(read)} epic and task {'file' if len(read) == 1 else 'files'}, no problems" if read else "no epic or task files here")
    return 1 if problems else 0


def note(git_dir: Path, number: int, writer: review.Writer, args: argparse.Namespace) -> int:
    """Rule 56: adds a note, changes one with -e, or removes one with -d."""
    if args.remove is not None:
        review.remove_note(git_dir, number, writer, args.remove)
        print(f"removed note {args.remove} from review {number}")
        return 0
    text = review.note_text(read_text(args.file))
    if args.change is not None:
        review.change_note(git_dir, number, writer, args.change, text)
        print(f"changed note {args.change} of review {number}")
        return 0
    print(f"added note {review.add_note(git_dir, number, writer, text)['note']} to review {number}")
    return 0


def replacing(ids: list[str]) -> str:
    """The end of the line of an edit that counts as taken: the edits it replaced, or nothing when it replaced none."""
    if not ids:
        return ""
    return f"; it replaces edit {ids[0]}" if len(ids) == 1 else f"; it replaces edits {', '.join(ids[:-1])} and {ids[-1]}"


def pull(git_dir: Path, number: int, writer: review.Writer) -> int:
    """Rule 5: exits 1 when an edit clashed or could not be applied at all. The line of an edit that counts as taken
    names the edits it replaced, oldest first."""
    outcomes = review.pull(git_dir, Path.cwd(), number, writer)
    if not outcomes:
        print(f"review {number} has no pending edits")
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


def push(git_dir: Path, repository: str) -> int:
    """Prints how many reviews went to the archive and each one it refused; exits 1 when it refused one."""
    outcomes = review.push(git_dir, repository)
    sent, there = (sum(1 for o in outcomes if o["outcome"] == kind) for kind in ("sent", "there"))
    print(f"sent {sent} {'review' if sent == 1 else 'reviews'} of {review.repo_name(git_dir)} to {repository}, {there} already there")
    refused = [o for o in outcomes if o["outcome"] == "refused"]
    for o in refused:
        print(f"review {o['number']} was refused as {o['name']}: {o['reason']}", file=sys.stderr)
    return 1 if refused else 0


def lines_words(start: int, end: int) -> str:
    return f"line {start}" if start == end else f"lines {start} to {end}"


def where(anchor: dict | None) -> str:
    if anchor is None:
        return "conversation"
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
        return [f"  on {where(item['anchor'])} at {item['anchor']['commit']}:", *indented("\n".join(item["lines"]), "  | ")]
    if kind == "apply":
        return [f"  {who} applied the suggestion of message {item['message']} at {at}"]
    if kind == "base":
        return [f"  {who} changed the base from {review.short_ref(item['from'])} to {review.short_ref(item['to'])} at {at}"]
    if kind == "project":
        return [f"  {who} changed the project from {item.get('from', 'none')} to {item.get('to', 'none')} at {at}"]
    if kind == review.READY:
        return [f"  {who} gave the ready signal at {at}"]
    if kind == review.NEEDS_INPUT:
        return [f"  {who} marked the review as needing input at {at}"]
    return [f"  {who} {'resolved' if kind == 'resolve' else 'reopened'} it at {at}"]


def heading(thread: dict) -> str:
    return "conversation" if thread["id"] == review.CONVERSATION else f"thread {thread['id']} on {where(thread['anchor'])}"


def thread_lines(thread: dict) -> list[str]:
    head = heading(thread)
    if thread["id"] != review.CONVERSATION:
        position, place = thread["position"], thread["place"]
        if position is not None:
            head += f", {thread['state']}, now {lines_words(position['startLine'], position['endLine'])}"
        else:
            head += f", {thread['state']}, outdated" + ("" if place is None else f", placed at {lines_words(place['startLine'], place['endLine'])}")
    return [head, *[line for item in thread["events"] for line in event_lines(item)]]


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


def show(view: dict, caller: str | None, as_json: bool) -> None:
    threads = view["threads"] if caller is None else [t for t in view["threads"] if waits_on(t, caller)]
    edits = [e for e in view["edits"] if e["state"] == "pending"]
    if as_json:
        found = {"review": view["review"], "threads": threads, "edits": edits, "version": view["version"]}
        print(json.dumps(found if caller else view | found, indent=2, ensure_ascii=False))
        return
    record = view["review"]
    out = []
    if caller is None:
        out += [
            f"{record['title']}",
            f"{record['branch']} into {review.short_ref(record['base'])}, {record['state']}{f', {view['status']}' if view['status'] else ''}, opened by {record['author']} at {record['opened']}",
            *([f"project {record['project']}"] if record.get("project") else []),
            f"head {view['head'] or 'gone'}, merge base {view['mergeBase'] or 'none'}",
            "",
            "description",
            *indented(view["description"], "  "),
        ]
    notes = view["notes"] if caller is None else []
    for block in [note_lines(n) for n in notes] + [thread_lines(t) for t in threads] + [edit_lines(e) for e in edits]:
        out += ["", *block] if out else block
    print("\n".join([*out, "", f"version: {view['version']}"] if out else [f"version: {view['version']}"]))


def news_lines(item: dict) -> list[str]:
    out = [item["subject"]]
    for thread in item["threads"]:
        out += [f"  {heading(thread)}", *[f"  {line}" for e in thread["events"] for line in event_lines(e)]]
    for edit in item["edits"]:
        out += [f"  {line}" for line in edit_lines(edit)]
    if item["description"] is not None:
        out += ["  the description now reads:", *indented(item["description"], "    ")]
    if item["state"] is not None:
        out += [f"  the review is {item['state']} now"]
    return out


def wait(git_dir: Path, number: int, caller: str, since: str | None, timeout: int | None) -> int:
    """Returns 0 once the review holds news for caller after since, checking every two seconds, and 1 once the
    timeout runs out, when there is one. Refused, naming the path, when the repo's git directory is gone from it, as
    after its folder was moved; any other failure keeps its own message."""
    deadline = math.inf if timeout is None else time.monotonic() + timeout
    try:
        review.load(git_dir, number)
        if since is None:
            since = review.own_last(git_dir, number, caller)
        else:
            review.check_version(git_dir, number, since)
        while True:
            head, found = review.news(git_dir, number, since, caller)
            if found:
                print("\n".join([line for item in found for line in news_lines(item)] + [f"version: {head}"]))
                return 0
            left = deadline - time.monotonic()
            if left <= 0:
                print(f"no news on review {number} since {since}", file=sys.stderr)
                return 1
            time.sleep(min(POLL_SECONDS, left))
    except (review.Refused, git.GitError):
        if git_dir.exists():
            raise
        raise review.Refused(f"the repo of review {number} is gone from {git_dir}, as after its folder was moved: start the wait again where the repo is now") from None


def list_reviews() -> None:
    found = review.listing()
    rows = [(f"{r['repo']}/{r['number']}", r["status"], f"{r['branch']} into {review.short_ref(r['base'])}", r["project"] or "", r["title"]) for r in found["reviews"] if r["state"] == "open"]
    widths = [max((len(row[i]) for row in rows), default=0) for i in range(4)]
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False) if width), row[4]]))
    for repo in found["repos"]:
        if repo["missing"]:
            print(f"{repo['name']}: missing")
        elif repo["refused"]:
            print(f"{repo['name']}: {repo['refused']}")


def migrate() -> int:
    """Rule 46: migrates every registered repo that is present, and exits 1 when it refused one. The repos and
    drafts that the versions before format 6 kept in a state folder of another name are taken over first."""
    left = migrations.move_state()
    if left is not None:
        print(f"took over the registered repos and the drafts of {review.former_state_dir()}")
        for what in left:
            print(f"left behind: {what}")
    refused = False
    for git_dir in review.registered():
        if not git.is_repository(git_dir):
            continue
        repo = review.repo_name(git_dir)
        try:
            count = migrations.migrate(git_dir)
        except (review.Refused, git.GitError) as error:
            print(f"coduck: cannot migrate the reviews of {repo}: {error}", file=sys.stderr)
            refused = True
            continue
        print(f"migrated {count} {'review' if count == 1 else 'reviews'} of {repo}")
    return 1 if refused else 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return run(args)
    except (review.Refused, git.GitError, OSError) as error:
        print(f"coduck: {error}", file=sys.stderr)
        return 1
