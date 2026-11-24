---
name: redline
description: Work with Evert's local code reviews in redline, which keeps each review of a branch in a git ref of its repo and shows it to him in a page on the box. Use when Evert asks for his review of a branch in redline, or an effort's instructions say its work is reviewed there; covers opening the review and writing its description, the loop of reading what waits on you, answering and waiting in the background, committing on the branch, taking in his edits with redline pull and committing them, changing the base, writing and checking epic and task files, what an approval means, how a review ends with Done, and what you never do.
---

# Work with a redline review

redline keeps a review of a branch in the branch's repo, under its own ref, and Evert reads it at
`http://localhost:8090/r/<repo>/<number>`. He comments on lines, edits Markdown files and the description, applies
suggestions and approves, all in the page, and marks the review done once its work has landed or is dropped; redline
does not merge. You open the review, answer him and take his edits in, all with the `redline` command, run in the
worktree that has the branch checked out; `-r N` names review N of the repo the command runs in, since each repo
numbers its reviews from 1. From another folder, start the command as `redline -C DIR COMMAND`, which runs it as if
it was started in DIR, or name the review as `-r REPO/N`, the form `redline list` prints. `pull` takes edits into the
worktree it runs in, so from elsewhere point it at that worktree with `-C`. Every command has `-h`.

## Who you are

Every command writes as one name that all agents share, `agent`, and tells your words from Evert's by it. Set
nothing: the name is the git setting `redline.cliuser`, which the box leaves at its default, and the server writes
as Evert's name, the git setting `redline.webuser`.

## Opening a review

Open a review when Evert asks for his review of a branch in redline, or when the effort's instructions say its
work is reviewed there. Commit the work first, as your usual rules allow, then write the description to a file and
open the review:

```sh
redline open description.md
```

It prints the review's number. Tell Evert the review is open, with its link. A branch has one open review at a
time; once that review is done, a new one gets a new number.

When your effort has a project folder in `evertlammerts/projects`, pass its name with `-p`, so that Evert finds the
review in the project's view of his list beside the effort's reviews in other repos:

```sh
redline open -p redline-list description.md
```

The name is the folder's name exactly: lowercase letters and digits in words joined by single hyphens.

The review is against the branch origin's `HEAD` names when that names an existing branch (a `HEAD` that names none
counts as no `HEAD`), otherwise `main`, otherwise `master`. Name another base with `-b`: a local branch
(`-b feature-x`) or a remote tracking branch (`-b origin/main`). A branch stacked on another branch under review is
opened against that branch.

The description is Markdown. Its first line that is not empty, without its leading `#` marks, is the review's
title: start the file with `# <title>`, imperative, six to twelve words, naming the part and the behavior. For the text, follow the
pr-description skill's sections "The reader", "The shape" and "Words", and its caps as a guide. Its "Output"
section does not apply: the file is plain Markdown, with no outer fence. Evert may edit the description himself, so
read it with `redline show` before you replace it with `redline describe FILE`.

## The loop

1. `redline show -u` prints only what waits on you: every thread that is open, the conversation among them, whose
   last word is someone else's (a message, a reopen, an applied suggestion or a verdict; a change of base or of
   project is no one's word), and the pending edits. A resolved thread is not open. Its last line is
   `version: <id>`; keep that id. Without `-u`, `show` prints the review's title, branches and state, its
   description, every thread and the pending edits; `-j` prints JSON with the version as a field.
2. Act on each item: answer every thread that waits on you, change what was asked, and take pending edits in with
   `redline pull` (below).
3. Wait in the background with the version from step 1, not a later one:

   ```sh
   redline wait -s <id>
   ```

   Run it as a background command, so that you are woken when it ends. It never reads standard input. It returns
   as soon as anyone not writing as `agent` has added something after that version (a message, a resolve, an
   edit, a new description, a change of base, or Done with its note), prints what arrived, and exits 0. Because it
   counts from the version `show` printed, nothing that arrived while you acted is missed. Then go back to step 1.

`wait` has no time limit: leave it running for as long as Evert takes, and do not poll `show` in a loop instead.
When it exits 1, it was refused, and its message says why. If your session has to stop while the review is open,
say in your last message that review N waits on Evert.

## Answering

- `redline reply THREAD FILE` adds a message to a thread; `-` reads it from standard input, so a heredoc works.
  The general conversation is the thread `conversation`. Answer each thread that waits on you, also when the answer
  is only what you changed and in which commit.
- `redline comment PATH:N-M FILE`, or `PATH:N` for one line, starts a thread on those lines of the branch head,
  for a question to Evert; the word `old` before FILE puts it on the lines of the merge base.
- A question to Evert about this branch goes into its review, not into the questions store: on the lines it
  concerns with `redline comment`, or in the conversation when it concerns no line. He reads it with the code beside
  it, and his answer wakes your `wait`. Write it as any question to him: what is to decide, the options with what
  each costs, and your recommendation. A question that blocks all your work, or is about no branch, goes where your
  instructions for questions say.
- Leave resolving to Evert unless he asks you to resolve a thread (`redline resolve THREAD`, and
  `redline reopen THREAD`).
- A suggestion in his message is his to apply in the page. Once applied, it reaches you as a pending edit.

## Commits on the branch under review

Evert gave standing permission: while your own branch has an open review, commit on it locally with
plain `git commit`, as the review loop needs, the edits `redline pull` applies included; on this box git signs it as
Evert with the box key. Stage with `git add -u` or explicit paths, then `git commit -m "<headline>"`. Never push without his go; the permission covers local
commits only.

## Taking in Evert's edits

Evert's edits of files wait in the review as pending edits; he never moves your branch. `redline pull` applies them
to your worktree and its index, in the order he made them, and marks them taken; it commits nothing. It prints each
edit with the name of its author after `by`, which is Evert's name in the page. It needs the review's branch checked
out in your worktree, no uncommitted change to a tracked file (untracked files are fine, staged ones are not), and
no merge, cherry pick, revert or rebase in progress.

Then commit what it applied with `git commit`, in a message that starts with that name in square brackets, for
example `[Evert] Shorter troubleshooting paragraph`. Commit at once: an edit counts as taken as soon as pull applies
it, but only the commit puts it on the branch. Until the commit, the page also takes no further change from Evert
to a file whose edit you pulled.

- An edit can add a file or remove one, and pull stages it as such. Evert's changes on the review's Tasks tab
  arrive this way: a new task is a new file and a line more in its epic.
- A later edit of a file that Evert made on top of an earlier pending one replaces it: the earlier one is withdrawn
  and never applied, and pull applies the later one. Its line ends with `; it replaces edit <id>`, or with
  `; it replaces edits <id> and <id>` when it replaced more, oldest first, also those that the edits it replaced
  had replaced in turn; the line of an edit that clashes ends the same way.
- An edit that clashes with the branch leaves git's conflict markers in the file, counts as taken and ends the
  pull. Resolve the markers, stage the file and commit as above, then pull again for the edits after it.
- An edit git cannot apply at all stays pending, and pull says why. Tell Evert in the thread or the conversation.
- Pull exits 1 in both cases, and 0 when every edit was taken.
- A pull that stops halfway leaves its edit staged and still pending. Committing the staged change and pulling
  again marks the edit taken; discarding it and pulling again applies it again.

Take edits in soon after they arrive: an edit still pending when the review is marked done is never taken in.
Before you tell Evert a review is ready again, run `redline pull` and commit what it applied, so that no edit of his
still waits.

## Epic and task files

An epic is a Markdown file whose name ends in `.epic.md`, and a task one whose name ends in `.task.md`, in any
folder of any repo. Evert reads and changes them on the Tasks tab of a review, where each change becomes a pending
edit for you to take in, so write them in the form the page reads:

- **The header.** A task file opens with a header: a line of three hyphens, its fields, and a second line of three
  hyphens. A field is `key: value`, or `key:` followed by lines `  - item`, or `key: [item, item]`. Every value is
  text. The header takes no comment, no empty line and no value inside a value.
- **A task's fields.** `state`, which every task has: `todo`, `in progress`, `paused`, `complete` or `cancelled`.
  `waits-for`, the task files it waits for, each as a plain path from the task's own folder. `pull-requests`, each as
  `owner/repo#N`, never a bare `#N`. Any other field is kept and shown as written.
- **A task's title** is its first level one heading.
- **An epic's tasks.** A list item of the epic whose first line is a marker and then a link to a task file, as
  `- [Title](tasks/name.task.md)`, is one of its tasks, in the order of the text. What the item holds after its first paragraph, indented under it, is the task's
  summary in the epic. A link to a task file anywhere else is only a mention.
- **An epic's header** is optional. Its `project` field is the project name that reviews carry (`redline open -p`),
  and the page lists the project's other open reviews beside the epic.

Before you commit a change to an epic or a task file, run `redline check` in the worktree. It reads every such file
below the current folder that git tracks or would add, or the files and folders you name, and prints each problem as
`path:line: problem`: a
header it cannot read, a missing or unknown state, a path in `waits-for` that names no task file, tasks that wait
for each other in a circle, a pull request in another form, a project that is no project name. It reads headers,
not an epic's list: that every task item's file exists is for you to see to, and the Tasks tab shows where one does
not. It exits 0 when there is no problem, 1 when there is one, and 2 for a path it cannot check; it needs no review
and writes nothing.

## Changing the base

When the branch your review is stacked on lands, for example once it is merged into `main`, point your review
at the new base with `redline base main`, and merge or rebase `main` into your branch as your rules allow. The
change is one more commit on the review, which Evert sees in the conversation; threads on your lines follow them
through a rebase. A review whose base is gone shows only its description until its base is changed. Evert can
change the base in the page too.

## Changing the project

`redline project NAME` puts the review in another project, and `redline project -d` takes it out of its project;
naming the project it has already changes nothing. Use it when you opened the review without `-p`, or when Evert
asks. He can change the project in the page too. A change of project is no news for you: when `wait` wakes on one
from Evert, `show -u` finds nothing that waits on you, and you wait again.

## When Evert approves

An approval means Evert is satisfied with the branch as it stands. Go on with what your effort's instructions say
comes after a review, and say in the conversation what you did. An approval is no permission to push, merge or
commit elsewhere, which keep their own rules. Keep waiting: the review is still open, so that later changes, such as
a fix for a check that fails upstream, come back to him in the same review.

## When the review is done

Done ends a review, once its work has landed or is dropped, with an optional note of one line that says which. `wait`
reports it with the note; stop waiting then, and clean up as after any finished work. A done review takes messages,
in its threads and its conversation, and a change of project, and refuses every other change, as do reviews that an
older redline merged or closed. Its branch is free for a new review. Run `redline done` only when Evert asks, with
the note in a file (`redline done FILE`, or `-` for standard input); `show` prints the note.

## What you never do

- redline does not merge: merging a branch into its base or another branch is ordinary git work under your own
  rules for commits and pushes, which redline neither does nor stands in the way of. After a branch landed, the
  review is marked done with the commit in its note, when Evert asks.
- Mark the review done, unless Evert asks you to.
- Run `redline push`, which sends a repo's reviews to their archive, unless Evert asks: the hourly backup runs it.

## Other commands

`redline list` shows the open reviews of every repo on the box. `redline version` prints the version of redline
that is installed, as `redline X.Y.Z`, for a report about redline. `redline bundle FILE` writes a repo's review refs
to a git bundle, and `redline register` lists a repo whose review refs came back from one; the hourly backup and a
restore use them, and you do not need to.
