# Running code

A block of SQL or Python in a review can run from the page: in the description, a comment, a note or a Markdown file
of the branch. What it printed is kept under it, with what it ran on, so that a review can show a result and not only
claim it, and a question about DuckDB can be answered on two versions of it side by side. This page shows how; the
reference's [Runnable blocks and their outputs](reference.md#runnable-blocks-and-their-outputs) and
[Running code blocks](reference.md#running-code-blocks) say exactly what each part does.

Nothing runs unless a person asks for it: a block runs only when you press Run on it in the page. Reading a review
runs nothing, in the page or with a command, and no command runs a block.

## Marking a block

A fenced block runs when its first line says `sql run` or `python run`:

    ```sql run
    SELECT title, strip_accents(lower(title)) AS folded
    FROM (VALUES ('Café au lait'), ('Crème brûlée'), ('Plain notes')) notes(title);
    ```

A block marked `sql` or `python` alone is only coloured, so code that only shows something never runs. A third word
names a file, as `python run fold.py`: the blocks of one text and one kind that carry the same name are the parts of
one script, run in the order they stand, so that a later part sees what an earlier one made.

In a comment you are writing, the buttons SQL and Python beside "Code that runs" put an empty block of that kind at
the caret, and Shift with Enter runs the block the caret is in. In a comment on the lines of such a block in a Markdown
file or the description, Run this code copies the block into your comment, to run it there and change it as you like.
The file does not change.

Blocks run in the texts of a review alone. In the text of an issue, a project or a product, a block shows with its
outputs, Run and the control beside it, but a click on either does nothing.

## The output block

What a run printed is kept right after its block, in a block of its own that opens with `output v1`:

    ```output v1
    duckdb: 2.0.1 (8d78114e90)

    ┌──────────────┬──────────────┐
    │    title     │    folded    │
    │   varchar    │   varchar    │
    ├──────────────┼──────────────┤
    │ Café au lait │ cafe au lait │
    │ Crème brûlée │ creme brulee │
    │ Plain notes  │ plain notes  │
    └──────────────┴──────────────┘
    ```

Its first lines say what the code ran on, `duckdb` with its version and source id, `python`, `packages` and
`extensions`, and how it ended, `exit` and `stopped`, where there is something to say; an empty line; then the text
exactly as printed. One output block follows for each version or environment the code ran on. Both blocks are plain
Markdown, so you can write an output by hand for code you ran in a shell, as an agent does for code it ran in its
own terminal. CoDuck never marks an output as current or stale: an output says what one run printed,
nothing more.

## What the page shows

A block has a head: its kind; its file name, with "part 2 of 3" and arrows to the other parts where the script has
several; the versions its outputs ran on; and Run, named for what it will run on, with the picker beside it. Its outputs
follow it. DuckDB's tables show as tables, NULL set apart and numbers to the right, and Text shows the output as it was
printed. Two outputs or more are compared with the first: a line says whether they are the same, and they stand Side by
side, One under another, or as a Diff of their lines, with what differs marked.

![A block of SQL, rendered, with the chips 1.5.6 and 2.0.1 and Run on 2; under it the
line "The same output on 1.5.6 and 2.0.1", and the two outputs side by side as tables of the columns title and
folded.](pictures/sql-block-with-two-outputs.png)

## SQL on a chosen version of DuckDB

The picker, the arrow beside Run, opens the dialog Run on, which lists what the block can run on here:

- **On this machine**, each DuckDB program installed as `~/.duckdb/cli/VERSION/duckdb`, which runs at once;
- **This branch**, each `duckdb` built in `build/` of the worktree that has the review's branch checked out, as
  `build/release/duckdb`, so that a change to DuckDB itself can be tried on the branch;
- **Released**, the releases of DuckDB from 1.5.0 on, which uv fetches the first time, and Another version, for a
  version typed by hand.

![The dialog Run on of a SQL block: DuckDB 1.5.6 and 2.0.1 on this machine, both checked and ready; under This
branch, that no DuckDB program is built in build/ of the clone; the released versions 2.0.0 down to 1.5.0 to check;
a field Another version; and the buttons Look again, Cancel and Run on 2.](pictures/run-picker.png)

Check two or more to compare their outputs. Until you choose, a SQL block runs on the versions its outputs say they
ran on, where they can run here, so that Run checks a result again where it was made.

## Python on a run specification or the branch's environment

A Python block runs in one of two kinds of environment:

- **The branch's own**, the `.venv` of the worktree that has the review's branch checked out, as the code's own
  tests would run;
- **A run specification**: a name, a Python version and a list of packages as pip reads them, kept in the review for
  everyone in it. uv makes the environment the first time it is used and keeps it in its cache.

New run specification from this block, in the picker of a Python block, opens the dialog with the newest Python
uv has, DuckDB pinned to its newest release, and the packages the block imports. Save keeps it in the review, and
Save and run also runs the block on it. Change, beside a specification in the picker, changes it or removes it.

![The dialog New run specification: the name duckdb 2.0.1, the Python version 3.15, and under Packages, one per
line, as for pip, the line duckdb==2.0.1, from the block's imports; with Cancel, Save and Save and
run.](pictures/run-specification.png)

## Where the outputs go

When the runs of one Run have ended, each part of the script gets one output for each run, in the order of the
picker. Where they go depends on where the block stands:

- **In a text you are writing**, a comment, a reply, the summary of Post all, the description or a note in its
  editor: into the text, after the block, in place of the outputs that stood there. Posting the text posts them.
- **On a posted comment, a draft, the description or a note**: to you alone, under the block, with Discard, until
  you reload. Under a comment, Post as a reply writes a reply that holds the script and your outputs.
- **In a rendered Markdown file**: to you alone, with Keep as a suggested edit, which makes an edit of the file with
  your outputs after the block, for the agent to take in.

An output of yours that ran on what a stored output ran on says whether it is the same as that one.

## Asking first, and the key

Before the first run of a block that someone else wrote, an agent's comment or note, a file of the branch or the
description, the page asks: it shows the code and says that it runs on this machine as you, with your own
permissions. Your answer holds for that author in that review.

The first run in a browser also asks for the key that `coduck server key` prints, and keeps it in the browser. Every
request about runs carries it, so that another account on the machine, or an agent that reaches the server but not
your files, cannot make it run code.
The key is yours: an agent never runs that command, and never starts a run.

## The limits

A run has the permissions of the user the server runs as, and reaches the network as any program of yours does. The
limits guard against an accident, not against a block written to do harm:

- 60 seconds of time, 4 GB of memory and 4 GB written to its folder, set by the settings `coduck.runseconds`,
  `coduck.runmemory` and `coduck.rundisk` (see [Settings](reference.md#settings));
- at most 256 processes and threads, and 64 KiB of output kept for each part;
- at most two runs at once, of all reviews; a third waits for its turn.

The limits of memory and of processes hold where systemd runs a manager for the user, which puts each run in a scope
of its own. Elsewhere DuckDB's own memory setting is the limit of its memory, and the picker says so.

While a block runs it shows what it is doing, how long it has taken and the last lines printed, with Cancel, which
stops the run with every process of it. A run that a limit stopped says which one, as `stopped: time limit 60 s`.
Nothing of a run is kept but its outputs: its folder is removed when it ends.
