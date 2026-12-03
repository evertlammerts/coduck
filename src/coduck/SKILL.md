---
name: coduck
description: Work with local code reviews in CoDuck, which keeps each review of a branch in a git ref of its repo and shows it to the reviewer in a web page served on localhost. Use when you are asked for a review of a branch in CoDuck, or your instructions say an effort's work is reviewed there; covers the name you write under, opening the review and writing its description, the loop of reading what waits on you, answering and waiting, posting a message for the reviewer when they tell you to, taking in the reviewer's edits with coduck pull and committing them, changing the base and the project, writing and checking epic and task files, the states of a review, when a message carries the mark needs input, what an approval means and the ready signal you give after it, notes, how a review ends with Done, and what you never do. Also covers issues: reporting what you find to the inbox, reading the inbox and an issue, saying the state of your issue, scoping a project with issues, and the comments on an issue: reading what waits on you, replying, commenting and waiting.
---

# Work with a CoDuck review

CoDuck keeps a review of a branch in the branch's repo, under its own ref, and the reviewer reads it in the page
that CoDuck's server serves at `http://localhost:PORT/r/REPO/N`: PORT is the server's port, 8090 unless you are
told otherwise, REPO the repo's name and N the review's number. The reviewer comments on lines, edits Markdown files
and the description, applies suggestions and approves, all in the page, and marks the review done once its work has
landed or is dropped; CoDuck does not merge. You, the author, open the review, answer the reviewer and take their
edits in, all with the `coduck` command, run in the worktree that has the branch checked out; `-r N` names review N
of the repo the command runs in, since each repo numbers its reviews from 1. From another folder, start the command
as `coduck -n NAME -C DIR COMMAND`, which runs it as if it was started in DIR, or name the review as `-r REPO/N`,
the form `coduck list` prints. `pull` takes edits into the worktree it runs in, so from elsewhere point it at that
worktree with `-C`. Every command has `-h`.

## The name you write under

Pass `-n NAME` on every coduck command that works on a review, before the command's name, with the name under
which the user, the person who directs your session and may be the reviewer too, and other sessions find your
session: `coduck -n NAME show -u`. Use the same name throughout a review, since `wait` and `show -u` tell your own
writes from news by it. The reviewer sees the name on your messages and on the other events you add to the threads
and the conversation; a description you replace still shows the name the review was opened under, and so does the
review's row in the list. Leave `-n` out when your session has no such name: every command then writes under the
git setting `coduck.cliuser`, `agent` unless set, which other sessions may share. Do not set `coduck.cliuser` to
your session's name: the setting belongs to the repo, the user or the machine, and every session that passes no
`-n` writes under it. The page writes under the reviewer's name, the git setting `coduck.webuser`, and a command
refuses that name with `-n`. Where an example shows `-n NAME`, put your session's name in its place.

## Opening a review

Open a review when you are asked for a review of a branch in CoDuck, or when your instructions say the effort's
work is reviewed there. Commit the work first, as your rules for commits allow, then write the description to a file
and open the review:

```sh
coduck -n NAME open description.md
```

It prints `opened review N of BRANCH in REPO`. Tell the reviewer the review is open, with the address of its page,
`http://localhost:PORT/r/REPO/N`. A branch has one open review at a time; once that review is done, a new one gets a
new number.

When your instructions give the effort a name, pass it as the review's project with `-p`, so that the reviewer finds
the review in the project's view of the list, beside the effort's reviews in other repos:

```sh
coduck -n NAME open -p coduck-list description.md
```

A project name is lowercase letters and digits in words joined by single hyphens, at most 64 characters.

The review is against the branch origin's `HEAD` names when that names an existing branch (a `HEAD` that names none
counts as no `HEAD`), otherwise `main`, otherwise `master`. Name another base with `-b`: a local branch
(`-b feature-x`) or a remote tracking branch (`-b origin/main`). A branch stacked on another branch under review is
opened against that branch.

The description is Markdown. Its first line that is not empty, without its leading `#` marks, is the review's title:
start the file with `# <title>`, a few words in the imperative that name the change, at most 60 characters. Write
the rest for a reviewer who has a minute: what the branch changes and why, and what to look at first. The file is
plain Markdown, with no outer fence. The reviewer may edit the description in the page, so read it with `coduck -n
NAME show` before you replace it with `coduck -n NAME describe FILE`.

## The loop

1. `coduck -n NAME show -u` prints only what waits on you: every thread that is open, the conversation among them,
   whose last word is another name's (a message, a reopen, an applied suggestion or a verdict; a change of base or
   of project and a mark needs input are no one's word), and the pending edits. A resolved thread is not open. Its
   last line is `version: <id>`; keep that id. Without `-u`, `show` prints the review's title, branches and state, its
   description, every thread and the pending edits; `-j` prints JSON with the version as a field.
2. Act on each item: answer every thread that waits on you, change what was asked, and take pending edits in with
   `coduck -n NAME pull` (below).
3. Wait with the version from step 1, not a later one:

   ```sh
   coduck -n NAME wait -s <id>
   ```

   Run it so that you are told when it ends, for example as a background command. Where nothing can tell you, give
   it a time limit with `-t SECONDS`, and when it ends without news, go back to step 1 and wait again. It never
   reads standard input. It returns as soon as someone writing under a name other than yours, the reviewer or
   another session, has added something after that version (a message, a resolve, an edit, a new description, a
   change of base or of project, the ready signal), or anyone has marked the review done, prints what arrived, and
   exits 0. A note, a run specification and a migration of the review are no news. Because it counts from the
   version `show` printed,
   nothing that arrived while you acted is missed. Then go back to step 1.

Without `-t`, `wait` has no time limit: leave it running for as long as the reviewer takes, and do not poll `show`
in a loop instead. It exits 1 when the time that `-t` gives runs out, or when it was refused, with a message that
says why. If your session has to stop while the review is open, say in your last message the state of review N, as
`coduck list` or `show` prints it, and what you leave unfinished on it.

What another session writes on your review, under another name, is news for you as the reviewer's is, a note
and a run specification left out: `wait` wakes on it, and `show -u` lists a thread where it has the last word. Answer what is asked of you, and leave what is asked
of someone else.

## Answering

- `coduck -n NAME reply THREAD FILE` adds a message to a thread; `-` reads it from standard input, so a heredoc
  works. The general conversation is the thread `conversation`. Answer each thread that waits on you, also when the
  answer is only what you changed and in which commit.
- A thread whose lines changed after it was written is outdated: `show` prints `outdated` and the lines it was
  written on, and, where git's diff from that commit to the head put those lines, their place, as
  `outdated, placed at lines 18 to 19`. The place is where those lines went: on the lines that replaced them, or,
  when they were removed, on the line before them, or on line 1 when nothing is before them; so it can be wider or
  narrower than the thread was. The reviewer sees the thread there too. An outdated thread stays open until it is
  resolved: answer it as any other, saying what became of its lines.
- `coduck -n NAME comment PATH:N-M FILE`, or `PATH:N` for one line, starts a thread on those lines of the branch
  head, for a question to the reviewer; the word `old` before FILE puts it on the lines of the merge base. Any file
  of the head takes one, also a file the review does not change: the reviewer sees the thread on its lines, in a
  card of that file.
- A question for the reviewer about this branch goes into its review: on the lines it concerns with
  `coduck -n NAME comment`, or in the conversation when it concerns no line. The reviewer reads it with the code
  beside it, and the answer wakes your `wait`. Say what is to decide, the options with what each costs, and your
  recommendation. A question that blocks all your work, or is about no branch, goes where your instructions for
  questions say.
- A thread is named by its review, `REPO/N`, and its id, and a comment by its number in the thread, counted from
  1; the reviewer's page has an address for each, `/r/REPO/N/thread/ID` and `/r/REPO/N/thread/ID/K`, which you can
  give to the reviewer or to another session.
- `coduck -n NAME reply -w THREAD FILE` and `coduck -n NAME comment -w PATH:N FILE` post a message for the
  reviewer: it is the reviewer's message, under the reviewer's name and on their side, and it records your name as
  the one it came through. Post for the reviewer only when the reviewer told you to, in your own session, and only
  what they confirmed: it is their word in the review, under your name as its carrier. It is news for every other
  name and none for yours, so post for the reviewer under a name of your own, never under the name of a session
  that waits on the review, which would then not wake. Only messages can be posted so: `-w` exists on `reply` and
  `comment` alone.
- `-i` on `reply` and `comment` posts the message with the mark needs input, also together with `-w`: on an
  approved or ready review it ends the approval, and the ready signal with it, so the review needs the reviewer
  again. Use it when your message asks something of the reviewer or reports something that needs an action of
  theirs, such as a question you cannot go on without, a check that failed upstream, or a change you made after the
  approval that they must look at. Never use it for an acknowledgement ("done", "thanks", "merged it"), and never
  for a report that needs nothing of them. A message without `-i` takes no review out of approved or ready. With
  `-w`, use `-i` only when the reviewer told you to mark their message so.
- Leave resolving to the reviewer unless you are asked to resolve a thread (`coduck -n NAME resolve THREAD`, and
  `coduck -n NAME reopen THREAD`).
- A suggestion in a message of the reviewer's is theirs to apply in the page. Once applied, it reaches you as a
  pending edit.

## Taking in the reviewer's edits

The reviewer's edits of files wait in the review as pending edits; the page never moves your branch.
`coduck -n NAME pull` applies them to your worktree and its index, in the order they were made, and marks them
taken; it commits nothing. It prints each edit with the name of its author after `by`, which is the reviewer's name
in the page. It needs the review's branch checked out in your worktree, no uncommitted change to a tracked file
(untracked files are fine, staged ones are not), and no merge, cherry pick, revert or rebase in progress.

Then commit what it applied with `git commit`, as your rules for commits allow, in a message that starts with that
name in square brackets: for a reviewer called Ada, `[Ada] Shorter troubleshooting paragraph`. Commit at once: an
edit counts as taken as soon as pull applies it, but only the commit puts it on the branch. Until the commit, the
page also takes no further change from the reviewer to a file whose edit you pulled. When your rules do not let you
commit what pull applied, say so in the conversation, since the reviewer cannot change that file again until the
change is committed.

- An edit can add a file or remove one, and pull stages it as such. The reviewer's changes on the review's Tasks
  tab arrive this way: a new task is a new file and a line more in its epic.
- A later edit of a file that the reviewer made on top of an earlier pending one replaces it. An edit is the whole
  text of the file, so the later one holds the earlier one's change: the earlier one is withdrawn and never
  applied, and pull applies the later one. Its line ends with `; it replaces edit <id>`, or with
  `; it replaces edits <id> and <id>` when it replaced more, oldest first, also those that the edits it replaced
  had replaced in turn; the line of an edit that clashes ends the same way.
- An edit that clashes with the branch leaves git's conflict markers in the file, counts as taken and ends the
  pull. Resolve the markers, stage the file and commit as above, then pull again for the edits after it.
- An edit git cannot apply at all stays pending, and pull says why. Tell the reviewer in the thread or the
  conversation.
- Pull exits 1 in both cases, and 0 when every edit was taken.
- A pull that stops halfway leaves its edit staged and still pending. Committing the staged change and pulling
  again marks the edit taken; discarding it and pulling again applies it again.

Take edits in soon after they arrive: an edit still pending when the review is marked done is never taken in.
Before you give the ready signal, or tell the reviewer the branch is worth another look, run `coduck -n NAME pull`
and commit what it applied, so that no edit of theirs still waits.

## Code and what it printed

To show Python or SQL together with what it printed, in a comment, the description, a note or a Markdown file, write
a runnable block and an output block after it. You run the code yourself, in your shell; the page runs nothing for
you, and the output block records what the code printed and what it ran on.

- **The block.** Open its fence with `sql run` or `python run`. Blocks of one kind in one text that carry the same
  file name after `run`, as `python run invoice.py`, are the parts of one script, run in order as one file; a
  `sql run` and a `python run` block of one name are two scripts. Name only blocks that share state, and run them
  together as one script. A name holds letters a to z in either case, digits, dots, hyphens and underscores, at
  most 64 characters, and names no folder: `.` and `..` are no names.
- **The output.** Right after the block, with a blank line between, one fenced block per configuration you ran it
  on: `output v1`, the header lines, one empty line, and the text as it was printed, errors included. You may edit
  an output as you may edit the code; CoDuck reads it as you leave it.

  ````markdown
  ```output v1
  duckdb: 2.0.1 (8d78114e90)

  the text as printed
  ```
  ````

- **The header lines.** Every line is optional: write those that say something, and with none the block starts with
  the empty line. `duckdb`: the version and source id, as `duckdb -version` prints them (`v2.0.1 (Cyanoptera)
  8d78114e90` will do as it is). `python`: the interpreter's version. `packages`: the packages the code loaded
  besides duckdb, as `pandas 2.2.3, numpy 2.1.0`. `extensions`: the DuckDB extensions it loaded, those built in
  left out. `exit`: the exit status, when it is not 0. `stopped`: why the run ended before the code did, as
  `time limit 60 s`, or why the later parts of a script did not run.
- **Tables.** Run SQL in DuckDB's command line program with its default output, so that the page reads its tables
  into cells; with DuckDB 2.0 or later pass `-no-agent`, since in an agent's shell it prints another form otherwise.
- A text that holds a line of three backticks needs a longer fence around its output block, four or more.
- An output belongs to the block right above it. When you change the code, run it again and replace its outputs,
  or remove them: CoDuck does not tell an output that is out of date from one that is not.

## Epic and task files

An epic is a Markdown file whose name ends in `.epic.md`, and a task one whose name ends in `.task.md`, in any
folder of any repo. The reviewer reads and changes them on the Tasks tab of a review, where each change becomes a
pending edit for you to take in, so write them in the form the page reads:

- **The header.** A task file opens with a header: a line of three hyphens, its fields, and a second line of three
  hyphens. A field is `key: value`, or `key:` followed by lines `  - item`, or `key: [item, item]`. Every value is
  text. The header takes no comment, no empty line and no value inside a value.
- **A task's fields.** `state`, which every task has: `todo`, `in progress`, `paused`, `complete` or `cancelled`.
  `waits-for`, the task files it waits for, each as a plain path from the task's own folder. `pull-requests`, each as
  `owner/repo#N`, never a bare `#N`. Any other field is kept and shown as written.
- **A task's title** is its first level one heading.
- **An epic's tasks.** A list item of the epic whose first line is a marker and then a link to a task file, as
  `- [Title](tasks/name.task.md)`, is one of its tasks, in the order of the text. What the item holds after its first
  paragraph, indented under it, is the task's summary in the epic. A link to a task file anywhere else is only a
  mention.
- **An epic's header** is optional. Its `project` field is the project name that reviews carry (the `-p` of
  `coduck -n NAME open`), and the page lists the project's other open reviews beside the epic.

Before you commit a change to an epic or a task file, run `coduck check` in the worktree. It reads every such file
below the current folder that git tracks or would add, or the files and folders you name, and prints each problem as
`path:line: problem`: a header it cannot read, a missing or unknown state, a path in `waits-for` that names no task
file, tasks that wait for each other in a circle, a pull request in another form, a project that is no project name.
It reads headers, not an epic's list: that every task item's file exists is for you to see to, and the Tasks tab
shows where one does not. It exits 0 when there is no problem, 1 when there is one, and 2 for a path it cannot check;
it needs no review and writes nothing.

## Changing the base

When the branch your review is stacked on lands, for example once it is merged into `main`, point your review at the
new base with `coduck -n NAME base main`, and merge or rebase `main` into your branch as your rules allow. The
change is one more commit on the review, which the reviewer sees in the conversation; threads on your lines follow
them through a rebase. A review whose base is gone shows no changes until its base is changed. The
reviewer can change the base in the page too.

## Changing the project

`coduck -n NAME project PROJECT` puts the review in another project, and `coduck -n NAME project -d` takes it out
of its project; naming the project it has already changes nothing. Use it when you opened the review without `-p`,
or when you are asked to. The reviewer can change the project in the page too. When `wait` wakes on a change of
project, it added nothing for you to answer: act on what `show -u` shows, and wait again when that is nothing.

## The state of the review

An open review needs input, is approved, or is ready; `coduck list` and `coduck -n NAME show` print the state. It
is approved from the reviewer's approval until one of these ends it: another head of the branch than the one the
approval saw (a new commit, and also a reset, a rebase or a deleted branch), a new description or base, or a message
with the mark needs input, by either side (yours with `-i`; the reviewer's from the page). The end of an approval
takes an approved or ready review back to needs input. A message without the mark ends nothing, whoever writes it:
a reply, a new thread, a message in the conversation, a review the reviewer posts with the verdict Comment. Nor does a
resolve or a reopen, a note, a run specification, `pull`, a change of project or the ready signal. The conversation
shows each mark as a line, `NAME marked the review as needing input at TIME`.

## When the reviewer approves

An approval means the reviewer is satisfied with the branch as it stands. An approval is no permission to push,
merge or commit elsewhere, which keep their own rules. Go on with what your instructions say comes after a review.
After an approval, finish what you have in flight, add the notes the reviewer needs for the next step (such as a
link that opens the pull request), then say `coduck -n NAME ready` last. A message without `-i` after that leaves
the review ready, so answer and report as usual. A commit, a new description or base, or a message with `-i` takes
the review back to needs input: when you need the reviewer again, as for a check that fails upstream, say so in a
message with `-i`, in plain words of what happened and why, for a reader who did not see what you saw. `ready` is
given on a review that is approved and refused on any other, so also after a mark until the reviewer approves again,
and changes nothing on a review that is ready already. The reviewer sees the ready signal as new until they write
or you write again; once the next step has happened (the pull request exists, the branch was merged), write the note
that says where the work went, which also takes that mark away. Keep waiting: the review is still open, so that later changes, such as a fix
for a check that fails upstream, come back to the reviewer in the same review.

## Notes

A note is a fact about the review that nobody needs to answer, such as where its pull request is or which review
it waits for. Use notes sparingly. A note is no log of what happened, and what needs the reviewer's attention is a
message: a failed check is a message or a commit, never a note. A note changes no state and wakes nobody.

- `coduck -n NAME note FILE` adds a note, the Markdown of FILE or `-` for standard input, and prints its id.
- `coduck -n NAME note -e ID FILE` changes note ID, and `coduck -n NAME note -d ID` removes it.

Change or remove only notes you added. `show` lists the notes with their ids and who wrote them.

## When the review is done

Done ends a review, once its work has landed or is dropped. `wait` reports it, also when you marked it done
yourself; stop waiting then, and clean up as after any finished work. A done review takes messages, in its threads
and its conversation, notes, run specifications, which only the page writes, and a change of project, and refuses
every other change, as do reviews that an older
CoDuck merged or closed. Its branch is free for a new review. Run `coduck -n NAME done` only when the reviewer
asks. Done takes no note: where the work landed goes into a note, in which the page shows a pull request written as
`owner/repo#N`, and an `http://` or `https://` address, as a link.

## Issues

Besides reviews, CoDuck keeps products, projects and issues, each a Markdown file in its state repository, which
the commands `coduck products`, `coduck projects` and `coduck issues` read and change from any folder. A product is
a piece of software, such as CoDuck; a project is a unit of work on one, with a board of issues; an issue is
something to do or decide about a product. Pass `-n NAME` on every command that changes something, as on a review.

**Names.** Every product, project and issue has a name, an id and the words of its first title, as
`447-a-diff-of-1e5-lines-or-more-hangs-the-page`. On the command line, name a thing by its id, `447`: that is short and
never changes. Its words, or the full name, work too. When an id or words fit several things, the command refuses and
lists them; name the thing in full then.

**Report what you find that is not your task**, such as a defect you came across, as an issue of the product it is
about. Write the report to a Markdown file whose first heading of level one, `# The title`, is its title, with
what you saw below it, how to reproduce it and what you expected:

```sh
coduck -n NAME issues new -p PRODUCT -l LABEL report.md
```

It prints `created issue 447-a-diff-of-1e5-lines-or-more-hangs-the-page, inbox`: the issue lands in the inbox, where
the user triages it; the page shows it to them at once, in the inbox and under its own address, `/issues/447`. Do
not give it another state with `-s`, unless the user decided its state. `-l` gives a label, once per
label; `coduck products show PRODUCT` lists the labels the product offers. `coduck products list` lists the
products; ask the user which product to report to when none fits. Report one thing per issue, and do not report
again what an issue already says: look first with `coduck issues list -p PRODUCT -a`.

**Read** the inbox with `coduck issues inbox`, the open issues of a product with `coduck issues list -p PRODUCT`,
narrowed with `-s STATE` and `-l LABEL`, closed ones too with `-a`, and an issue with `coduck issues show 447`, which
prints its fields, its children, what blocks it and its text. `-j` prints any of these as JSON. The word `blocked`
after a state says that an issue it is blocked by is open.

**Say the state of the issue you work on**: `coduck -n NAME issues set 447 state "in progress"` when you start, and
`coduck -n NAME issues set 447 state complete` when the work has landed. Add a pull request to it with
`coduck -n NAME issues add 447 pull-requests owner/repo#N`. Change the text below the title with
`coduck -n NAME issues text 447 FILE`, and the title with `issues set 447 title The new title`.

**Scope a project with issues** when the user asks you to divide work: make the project, then its issues, which are
proposed until the user accepts them by giving them `todo`. An issue made with `-i PROJECT` goes at the end of the
project's board, one made with `-c ISSUE` at the end of that issue's children, and its product is that of the
project or issue unless `-p` gives one:

```sh
coduck -n NAME projects new -p PRODUCT -t "Threads follow their lines"
coduck -n NAME issues new -i 18 -t "Keep the anchor of each thread"
coduck -n NAME issues new -c 448 -t "A test that rebases the branch mid review"
coduck -n NAME issues new -i 18 -t "Document how a thread moves"
coduck -n NAME issues add 450 blocked-by 448
coduck projects show 18
```

`projects add 18 issues 447 -b 448` puts an issue that exists on the board before another, `projects move` and
`issues move` change the order, and `issues add 448 children 451` makes one a part of another. Every change prints
what the thing holds after it.

`coduck problems` lists what does not fit in the state repository, such as a name that leads nowhere; it changes
nothing. A command that refuses a file that cannot be read names the problem: tell the user, and do not mend the
file yourself.

## Comments on issues

An issue has threads of comments, as a review has, which the reviewer reads and answers on the issue's page; they
are kept beside its file in the state repository, never in it. `projects` in place of `issues` works the same way
on the comments on a project. Pass `-n NAME` on each of these commands, the reading ones too.

1. `coduck -n NAME issues comments -u 447` prints what waits on you: the open threads whose last word is another
   name's. Its last line is `version: <id>`, or `version: none` before the first comment; keep it. Without `-u` it
   prints every thread.
2. Answer each thread that waits on you with `coduck -n NAME issues reply 447 THREAD FILE`, also when the answer is
   only what you changed. Start a thread with `coduck -n NAME issues comment 447 FILE` only for what no thread is
   about, such as a question to the reviewer on the issue; `-l N` or `-l N-M` puts it on those lines of the issue's
   file, counted over the whole file with its header. A new defect is a new issue, and what the issue holds for
   good, as what was decided, goes into its text with `issues text`.
3. Wait with that version, run so that you are told when it ends, as on a review:
   `coduck -n NAME issues wait -s <id> 447`. It wakes on a comment, a reply, a resolve or a reopen under another
   name, and never on a change of the issue's file: a new state or text is no news. Without `-s` it counts from
   your own last write there, and before the first comment it waits for one. Then go back to step 1.

`-w` on `comment` and `reply` posts for the reviewer, as on a review: only when the reviewer told you to, and only
what they confirmed. Leave resolving to the reviewer unless you are asked (`coduck -n NAME issues resolve 447
THREAD`, and `reopen`). The page's address of a thread is `/issues/NAME/thread/ID`, NAME being the issue's full
name.

## What you never do

- CoDuck does not merge: merging a branch into its base or another branch is ordinary git work under your own
  rules for commits and pushes, which CoDuck neither does nor stands in the way of. After a branch landed, a note
  says where it went, and the review is marked done when the reviewer asks.
- Mark the review done, unless the reviewer asks you to.
- Run `coduck push`, which sends a repo's reviews to an archive, unless you are asked to.
- Run `coduck key`, or start, read or stop a run of a code block. The key it prints lets whoever holds it run code
  as the user, and it is the reviewer's, for the page alone. A run happens only when the reviewer presses Run in the
  page.
- Edit, rename, move or delete a file of the state repository by hand, in a clone or anywhere else, or push to it:
  change products, projects and issues with the commands alone.
- Give a reported issue a state other than `inbox`, close or cancel an issue that is not yours, or move an issue to
  another product, unless the user asks.

## Other commands

`coduck list` shows the open reviews of every registered repo, each with its state, a registered repo being one on
the server's list, to which `coduck open` adds its repo. `coduck problems` lists what does not fit in the state
repository of products, projects and issues, and exits 1 when something does not. `coduck version` prints the version of CoDuck
that is installed, as `coduck X.Y.Z`, for a report about CoDuck. `coduck bundle FILE` writes a repo's review refs
to a git bundle, and `coduck register` lists a repo whose review refs came back from one; a backup and a restore
use them, and you do not need to. Reviews that come back from a bundle made before their format changed need
`coduck migrate` after `register`. `coduck migrate` brings the reviews of every registered repo to the format the
installed CoDuck reads. When a command refuses a review as being in an older format, tell the user so, and run
`coduck migrate` only when asked, since it changes every review in an older format, in every registered repo.
A review that a version named redline wrote is in an older format too: it sits under `refs/redline/<number>` until
the migration moves it to `refs/coduck/<number>`.
