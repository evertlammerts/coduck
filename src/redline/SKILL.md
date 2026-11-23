---
name: redline
description: Work with Evert's local code reviews in redline, which keeps each review of a branch in a git ref of its repo and shows it to him in a page on the box. Use when Evert asks for his review of a branch in redline, or an effort's instructions say its work is reviewed there; covers opening the review and writing its description, the loop of reading what waits on you, answering and waiting in the background, committing on the branch, taking in his edits with redline pull and committing them, changing the base, and what you never do (merge, push).
---

# Work with a redline review

redline keeps a review of a branch in the branch's repo, under its own ref, and Evert reads it at
`http://localhost:8090/r/<repo>/<number>`. He comments on lines, edits Markdown files and the description, applies
suggestions, approves and merges, all in the page. You open the review, answer him and take his edits in, all with
the `redline` command, run in the worktree that has the branch checked out (or with `-r N` to name review N). Every
command has `-h`.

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
time; once that review is merged or closed, a new one gets a new number.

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
title, and when Evert merges, the title is the whole message of the merge commit: start the file with
`# <title>`, imperative, six to twelve words, naming the part and the behavior. For the text, follow the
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
   edit, a new description, a change of base, a merge or a close), prints what arrived, and exits 0. Because it counts from the
   version `show` printed, nothing that arrived while you acted is missed. Then go back to step 1.

When `wait` exits 1 and says `no news on review N since <id>`, its 30 minutes ran out and nothing arrived: start
the same `wait -s <id>` again. Do not poll `show` in a loop instead. Any other message with exit 1 is a refusal,
which says why. If your session has to stop while the review is open, say in your last message that review N waits
on Evert.

## Answering

- `redline reply THREAD FILE` adds a message to a thread; `-` reads it from standard input, so a heredoc works.
  The general conversation is the thread `conversation`. Answer each thread that waits on you, also when the answer
  is only what you changed and in which commit.
- `redline comment PATH:N-M FILE`, or `PATH:N` for one line, starts a thread on those lines of the branch head,
  for a question to Evert; the word `old` before FILE puts it on the lines of the merge base.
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
it, so Evert can merge, and a merge takes only what is committed on the branch.

- An edit that clashes with the branch leaves git's conflict markers in the file, counts as taken and ends the
  pull. Resolve the markers, stage the file and commit as above, then pull again for the edits after it.
- An edit git cannot apply at all stays pending, and pull says why. Tell Evert in the thread or the conversation.
- Pull exits 1 in both cases, and 0 when every edit was taken.
- A pull that stops halfway leaves its edit staged and still pending. Committing the staged change and pulling
  again marks the edit taken; discarding it and pulling again applies it again.

Take edits in soon after they arrive: Evert cannot merge while one is pending, and the page tells him why. Before
you tell Evert a review is ready again, run `redline pull` and commit what it applied, so that no edit of his still
waits.

## Changing the base

When the branch your review is stacked on lands, for example once Evert merges it into `main`, point your review
at the new base with `redline base main`, and merge or rebase `main` into your branch as your rules allow. The
change is one more commit on the review, which Evert sees in the conversation; threads on your lines follow them
through a rebase. A review whose base is gone shows only its description until its base is changed. Evert can
change the base in the page too.

## Changing the project

`redline project NAME` puts the review in another project, and `redline project -d` takes it out of its project;
naming the project it has already changes nothing. Use it when you opened the review without `-p`, or when Evert
asks. He can change the project in the page too. A change of project is no news for you: when `wait` wakes on one
from Evert, `show -u` finds nothing that waits on you, and you wait again.

## What you never do

- Merge. Merging is Evert's, in the page. Never merge the branch into its base yourself, and never push the base.
  The page cannot merge into a remote tracking branch such as `origin/main`; that review ends upstream.
- Close the review, unless Evert asks you to (`redline close`).

When `wait` reports the review merged, the branch is left for you to clean up as after any merged work. A merged or
closed review takes messages only, in its threads and its conversation; it refuses every other change.

## Other commands

`redline list` shows the open reviews of every repo on the box. `redline bundle FILE` writes a repo's review refs
to a git bundle, and `redline register` lists a repo whose review refs came back from one; the hourly backup and a
restore use them, and you do not need to.
