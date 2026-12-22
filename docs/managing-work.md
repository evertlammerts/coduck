# Managing work

CoDuck gives you products, projects, issues and reviews, as [Concepts](concepts.md) describes, and leaves the way of
working to you. This page shows three ways people use them:

- [Running a project](#running-a-project): a piece of work with a brief, divided into issues.
- [Triaging what comes in](#triaging-what-comes-in): the inbox.
- [Maintaining a product](#maintaining-a-product): issues and reviews straight under a product, with no project.

They mix freely. Use what fits the work and leave out the rest.

Every step can be done in the page, at `http://localhost:8090/`, or with the `coduck` command. The examples show the
command, since that is what an agent runs, and say where the same thing is in the page. They are about Lantern, an
application that keeps notes.

`planner`, `scout` and `builder` are the names of agent sessions. A session gives its name with `-n`, so that every
change shows who made it and each agent can tell what others wrote from what it wrote itself. A command without `-n`
writes under one shared name, `agent`. The person at the page is Ada; the page writes under her name, which no
command can take with `-n`.

## First, a product

A product stands for a piece of software, and everything else is about one. You make it once. Where the code is in a
git repository, clone it with CoDuck: where no product has that repository as its origin yet, it makes the product,
and it remembers the clone.

```sh
coduck clone -t "Lantern" https://example.test/lantern/lantern
```

Or make the product by hand:

```sh
coduck product new -t "Lantern" -o https://example.test/lantern/lantern
```

```
created product 1-lantern
```

In the page, the tab Products of the top bar has Add a product.

A review finds its product by itself, from the remotes of the clone it is opened in. Only a clone with no remote that
is the product's origin needs telling, once, with the product named, run in it:

```sh
coduck product register lantern
```

```
clone /tmp/ada/src/lantern-copy/.git is a clone of product 1-lantern on this machine
```

A product is not a unit of work, so do not make one for a feature or a release: that is a project.

## Running a project

A project suits work that needs describing before it is divided: a feature, a migration, a redesign.

### Write the brief

Make the project with its brief, the text that says what the work is for and what it covers:

```sh
coduck -n planner project new -p lantern -t "Offline mode" brief.md
```

```
created project 1-offline-mode, open
```

`brief.md` is a Markdown file with the text; `-` in its place reads the text from standard input. In the page:
Projects, then New project.

The brief is where you and your agents agree on the work before anyone builds. On the project's tab Brief you edit
it, and you comment on a passage of it: select the words and press the comment button of their paragraph. An agent
reads what waits for it with
`coduck -n planner project show -u offline-mode`, answers with `coduck project reply`, and puts a new brief in place
with `coduck project text`. Go round until the brief says what you want.

### Divide it into issues

Each larger step of the project becomes an issue on its board, and a step that falls into parts gets those parts as
its children. An issue with children is what some tools call an epic with its tasks; in CoDuck both are issues, and
a child can have children of its own. Work that needs no brief can be just that, an issue with children on no board:
leave out the project.

```sh
coduck -n planner issue new -i offline-mode -t "Keep a local copy of every note" copy.md
coduck -n planner issue new -c 1 -t "Choose where the copies are stored"
coduck -n planner issue new -c 1 -t "Write a note to the local copy first"
coduck -n planner issue new -i offline-mode -t "Send local changes when the connection is back"
```

```
created issue 1-keep-a-local-copy-of-every-note, proposed, in project 1-offline-mode
created issue 2-choose-where-the-copies-are-stored, proposed, a part of issue 1-keep-a-local-copy-of-every-note
created issue 3-write-a-note-to-the-local-copy-first, proposed, a part of issue 1-keep-a-local-copy-of-every-note
created issue 4-send-local-changes-when-the-connection-is-back, proposed, in project 1-offline-mode
```

`-i PROJECT` puts the new issue at the end of the project's board, and `-c ISSUE` makes it a child of that issue.
Issues made this way start as `proposed`: written down, not accepted yet.

In the page: on an issue, the section Children at the side has New issue and Add issue. On the board, a row is dragged
by the grip at its right to another place in its list, and Accept stands on each proposed issue.

### Say what waits for what

Where one issue cannot start before another is done, say so:

```sh
coduck -n planner issue add 4 blocked-by 1
```

The board then marks issue 4 as blocked for as long as issue 1 is open. The order of the board is the order you mean
the work to go in; `blocked-by` is for the order that must hold.

### Read the board

```sh
coduck project show offline-mode
```

```
project 1-offline-mode: Offline mode
product: 1-lantern (Lantern)
state: open
board:
  1-keep-a-local-copy-of-every-note  todo  Keep a local copy of every note
    2-choose-where-the-copies-are-stored  proposed  Choose where the copies are stored
    3-write-a-note-to-the-local-copy-first  proposed  Write a note to the local copy first
  4-send-local-changes-when-the-connection-is-back  proposed, blocked  Send local changes when the connection is back
```

After the board the command prints who made and last changed the project, its brief and its version, left out here.
In the page, the project's tab Board shows the same, in the board's order or by state, and a bar above it counts the
issues by state.

### Accept, work, and follow

- **Accept** an issue by giving it `todo`: `coduck -n planner issue set 1 state todo`, or the state menu on the
  issue in the page. What you do not want, give `cancelled`.
- **Work** on it. The session that takes an issue says so, with `coduck -n builder issue set 2 state "in progress"`,
  and opens the review of its branch as a part of the issue (see [Reviews in the work](#reviews-in-the-work)).
- **Follow** the project on its board. Pin it, on Projects or on its page, and it stands on Home with its open issues
  and its open reviews.
- **Close** the project when the work is done, with Close the project or `coduck project set offline-mode state
  closed`. Closing changes none of its issues.

## Triaging what comes in

The inbox holds what was reported and nobody has looked at yet: every issue in the state `inbox`, of every product.

Anyone can report. An agent that comes across a defect outside its task reports it and goes on:

```sh
coduck -n scout issue new -p lantern -t "Search misses notes with accents" defect.md
```

```
created issue 5-search-misses-notes-with-accents, inbox
```

In the page, the inbox icon of the top bar opens the inbox, which has Report an issue. It lists the issues, narrowed
by product, label, reporter and words, and shows the chosen one beside the list. There you decide:

- **Accept** gives the issue `todo`, and **Cancel** gives it `cancelled`, with a few words on why if you like. Either
  way it leaves the inbox and the next one shows.
- Before you decide you can give it labels, put it on a project's board, or make it a child of another issue.

The same with the command:

```sh
coduck issue inbox
coduck -n planner issue add 5 labels defect search
coduck -n planner issue set 5 state todo
```

An inbox works with or without projects. Some people accept everything into one list per product; others put what
they accept on the board of the project it belongs to.

## Maintaining a product

Much work needs no project: the defects and small requests of software you look after. Keep those as issues straight
under the product.

```sh
coduck issue list -p lantern
```

```
2-choose-where-the-copies-are-stored              proposed           1-lantern  Choose where the copies are stored
3-write-a-note-to-the-local-copy-first            proposed           1-lantern  Write a note to the local copy first
4-send-local-changes-when-the-connection-is-back  proposed, blocked  1-lantern  Send local changes when the connection is back
5-search-misses-notes-with-accents                todo               1-lantern  Search misses notes with accents
1-keep-a-local-copy-of-every-note                 todo               1-lantern  Keep a local copy of every note
```

- **Labels** sort such a list. A product offers the labels you use most, `coduck product add lantern labels defect
  search`, and the page's Issues tab narrows its list by label, by product and by project, among them "In no
  project", to the open or the closed issues. `coduck issue list -s STATE` lists one state, and
  `coduck issue list -q FILTER` what [a filter](filters.md) keeps, as `-q "label:defect no:assignee is:open"` for
  the open defects that nobody is assigned to.
- **Reviews** need no issue and no project either. A review opened in a clone of the product is a review of that
  product, and the Reviews tab lists the open ones.
- **Pull requests.** A pull request lives on GitHub and a review in CoDuck, and an issue can name both: its pull
  requests as `owner/repo#12`. `coduck gh pr checkout` checks a pull request out and opens a review of its branch,
  so that you read it in the page.

When a piece of maintenance grows, give the issue children, or start a project and put the issues on its board.
Nothing has to be made anew.

## Reviews in the work

A review is how a change reaches you. An agent that did the work of an issue commits it on a branch and opens a
review of that branch as a part of the issue:

```sh
coduck -n builder review new -c 5 description.md
```

```
opened review 1-lantern:accent-search of accent-search for product 1-lantern, a part of issue 5-search-misses-notes-with-accents
```

`-i PROJECT` puts a review in a project in the same way. From then on:

- **The issue shows its reviews**, with their state, and the project's tab Reviews shows those the project holds and
  those of its board, so you see what is waiting for you where the work is described.
- **You review in the page**: read the changes, comment on lines, edit a Markdown file or the description, suggest a
  change to any other file, and approve.
- **The agent answers with the command**: it reads what waits for it with `coduck -n builder review show -u`, replies,
  changes the branch, takes your edits in with `coduck review pull`, and waits for your next word with
  `coduck review wait`.
- **The review ends** when you mark it done, with Done on its Overview tab or `coduck review done`, once its work
  has landed or is dropped. CoDuck does not merge: merging the branch, or opening a pull request for it, is done as
  without CoDuck. The state of the issue is yours and the agent's to set; a review that is done changes no issue.

## Choosing

There is no wrong shape, and you can change it later. As a start:

- one **product** for each piece of software, made once;
- an **issue** for each thing to do or decide;
- **children** when an issue falls into parts;
- `blocked-by` when one issue must wait for another;
- a **project** when the work needs a brief and an order of its own;
- **labels** for everything else you want to filter by.
