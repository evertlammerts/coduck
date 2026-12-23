# The GitHub sync

The GitHub sync keeps a set of local issues equal to a set of issues on GitHub, in both directions. The local
issues are those of a product in CoDuck, those on the board of a project there, or Markdown files in a folder of
your own; the issues on GitHub are those of a repository, those in a GitHub Project, or the sub-issues of one
issue, the parent issue. What says which issues are synced with which, and how, is a sync config, a file that you
register under a name. The commands are those of `coduck gh sync`.

The sync runs inside the `coduck` command, on one machine. Every request to GitHub is one that gh, GitHub's command
line program, carries with the login you gave it (`gh auth login`), so CoDuck holds no credential. CoDuck's server
has no part in it.

Some words this page uses:

- **Twin.** The issue on the other side that an issue is kept equal to. A local issue names its twin in the field
  `twin` of its header, as `acme/work#12`, and that field is what pairs the two. A project has a `twin` field too,
  which names what a project sync keeps it equal to: a parent issue, or a GitHub Project.
- **Pair.** A local issue and its twin, taken together. A project and the parent issue it is synced with are a
  pair as well.
- **Sync attribute.** A value of an issue that the sync keeps equal within a pair: `title`, `text`, `state`,
  `labels`, `assignees`, `milestone`, `projects` and `comments`; and, in a sync config that syncs the children of
  an issue, `parent`, the issue that the pair is a part of.
- **Local issue store.** Where the local issues are kept: a state repository of CoDuck, or the files that a
  pattern of paths matches.

## A sync config

A sync config is a TOML file. It holds:

- `format`, the version of the format it is written in, 1;
- `[product]` or `[project]`, exactly one of the two, which says what the sync config is rooted in. Each holds the
  side of GitHub, `github`, and one local side, `coduck` or `files`. A sync config rooted in a product is a product
  sync, and one rooted in a project a project sync, which [A project sync](#a-project-sync) below describes;
- `[sync]`, which is optional and says what is synced and how.

The package ships the JSON Schema that says exactly what a sync config may hold, as
`stored/syncconfig/1/syncconfig.schema.json` among its files. Keys are spelled with underscores. You write the file
by hand, as this page shows, or have `coduck gh sync setup` build it from your answers
([Setting a sync up by questions](#setting-a-sync-up-by-questions)).

**A product sync.**

- `[product.github]` holds `repo`, the repository whose issues are synced, as `OWNER/NAME`, and can hold
  `create_in`, the repository in which a new twin is made where that is another.
- `[product.coduck]` holds `product`, by its full name, and can hold `create_in`, the product that a new local
  issue gets where that is another.
- `[product.files]` holds `glob`, the pattern of the paths of the files that are synced, and `create_in`, the path
  of a file that the sync creates, which holds `{number}`, the number of the issue on GitHub, and `{slug}`, the words
  of its title. That path must match `glob`.

Under `github` a sync config can also hold `username`, the login on GitHub that your name in CoDuck stands for, and
`poll_interval`, the seconds between two requests to GitHub for changes: 300 where it is left out, and at least 60.

**The filters.** A sync config can hold three, each named `filters`: the filter of both sides, in `[sync.filters]`,
written with local values; the local filter, under `coduck` or `files`; and the GitHub filter, under `github`. Each
can name `state` and `milestone`, with a list of values of which an issue must hold one, and `labels` and
`assignees`, with `{ all = [...] }` or `{ any = [...] }`. The local filter for CoDuck can also name `projects`,
and the GitHub filter `projects` and `author`. Where the local filter for CoDuck names no `state`, it passes every
state but `inbox` and `proposed`. A `state` of the GitHub filter names issue statuses by their names: any that the
repository has, also one that no row of `sync.value_mappings.state` and no row of the built-in table names, as one
that its owner made. Where the repository has no issue statuses, a name stands for open or closed as it does in a
row, and the plain words `open` and `closed` are the values: `closed` passes an issue that is closed, whatever the
reason. A value that the repository does not have is refused when the sync config is registered.

**What is synced, and how.** `[sync]` can hold `fields`, the sync attributes that are synced, and
`excluded_fields`, those that are not; `value_mappings`, rows that say which local values and which values on
GitHub mean the same, for `state`, `labels`, `assignees` and `milestone`; `filters`; `since`, a date as
`"2026-01-01"`; `text_merge`, which is `"auto"` or `"confirm"`; `relations`, the relations between issues that
are synced, of which this version takes `"children"`
([The children of an issue](#the-children-of-an-issue)) and `"blocked-by"`
([What blocks an issue](#what-blocks-an-issue)); and `select`, on which side issues are selected for the sync:
`"both"`, which it is where it is left out, `"local"`, or `"github"`, the side of GitHub.

**On which side issues are selected.** With `select = "both"` an issue of either side that passes the filters
and has no counterpart gets one. With `select = "github"` issues are selected on GitHub alone: an issue of the
repository gets a local issue, and a local issue that has no twin gets none. With `select = "local"` it is the
other way round: a local issue gets a twin, and an issue on GitHub that no local issue names gets no local
issue. A pair is synced as ever under every value, in both directions, its comments among it: `select` says
which issues come into the sync, and nothing of the ones that are in it. An issue that is not selected is no
failure and no open item, and a plan counts it in a line of its own ([A sync run](#a-sync-run)). `coduck gh sync setup`
asks for it at line 3 of its summary, as where issues are picked for the sync, and starts a repository that is public
with `github`.

So `github` suits the public repository of a piece of software, from which issues come in and where the sync
creates nothing, beside the repository of your team, which a second sync config of the same product syncs both
ways:

```toml
format = 1

[product.coduck]
product = "5-work"

[product.github]
repo = "acme/client"

[sync]
select = "github"
```

Each of the two merges every pair of the product that has an issue in one of its sync sets, whichever of them
made the pair. So the sync config of the team also writes the twins in the public repository, those of the
issues that came in from there and are in `todo` or further, though it was registered with no `-y`, and the
public one writes the twins in the repository of the team. Where the comments are synced, a message of a mirrored
thread reaches a twin in the public repository through either.

The filters of the side that selects nothing still hold: they say which paired issues of that side keep their
pair in the sync. With `github` and no `state` in the local filter, an issue that came in and that you have not
taken on, in `inbox` or `proposed`, keeps its pair while its twin passes the GitHub filter. `create_in` of the
other side, on which nothing is created, is taken and not used: with `github` that of `[product.github]`, the
repository of a new twin, and with `local` that of the local side. `create_in` of the side that selects nothing
says as ever where an issue that comes over is created: with `github`, the product or the path of each issue
that comes in. `create_with` of the other side, below, is taken as well and gives its labels to no issue, while
they stay out of the merge of labels.

**What a new issue gets.** Each side, `github`, `coduck` and `files`, can hold `create_with`, a table with the one
key `labels`: the labels that every issue the sync creates on that side gets, as `create_with = { labels =
["Python"] }` under `[product.github]` for every new twin. It names at least one label, and each stands in the
list once, whatever the case of its letters, and is one line without a blank at its ends, as an issue holds a
label. Such a label has no counterpart on the other side, so no row of `sync.value_mappings.labels` names it on
that side, and no label of `[sync.filters]`, the filter of both sides, stands for it on that side: the filter of
its own side can name it, as `[product.github.filters]`. A label of the filter of both sides is a local value: it
stands for itself on the local side, and on GitHub for the label that means the same there, which is the label
itself unless a row of `sync.value_mappings.labels` carries it to another. So with such a row the filter of both
sides can hold a label that is spelled as one of `create_with` under `[product.github]`.

The labels are given at a create and nowhere else. A new twin is created with them, in the one request that makes
it, beside the labels that its local issue carries to GitHub; a new local issue, in CoDuck or as a file, is made
with those of its side beside the labels that arrive. They are given also where `labels` is left out of what is
synced, since they are no sync attribute. An issue that the sync did not create gets none, as the two issues of
a pair that it found in a `twin` field. And a create that an earlier sync run began and did not complete is
finished with what its request held: the sync run that takes it up sends no label.

Such a label is out of the merge of labels. It is never carried to the other side, and neither is a label of that
name, in any case, that a person gives to the other issue of a pair; where a person takes it off, it stays off,
and no sync run puts it back; and it is no conflict and nothing that waits for you, also in a pair that the sync
finds with the label on it. That holds for every sync config of the same local issue store, since they share the
pairs: a label that one of them names under `create_with` is carried by none of them, whichever makes its sync run
first. Only a sync config that is retired, or whose file cannot be read as it was registered, names no label any
more: no sync run is made for it, and the others carry its labels as any label. `coduck gh sync diff` lists no
difference for a label of `create_with`.

The filter of a side compares a label as it is written, so one by the label selects what the sync created:

```toml
[product.github]
repo = "acme/work"
create_with = { labels = ["Python"] }
filters = { labels = { any = ["Python"] } }
```

Every twin that this sync config creates in `acme/work` carries the label Python, and its GitHub filter selects
the issues there that carry it, the twins among them, with no labelling by hand. A twin that a person takes the
label off leaves that selection; its pair is synced on while its local issue is selected, and else it leaves, as
any pair does. A plan says what a new issue gets, in a line after the count of the creates:
`Each issue created on GitHub gets the label Python.` The sync does not ask whether the repository has the label,
as it asks of no label that it sends. GitHub was seen to take a create with a label that the repository lacks, and
to make that label, grey and with no description. It matches a label without regard to case, in the filter of a
list and at a create, and gives the twin the label as the repository spells it: so a twin can carry another
spelling than `create_with` writes, and the line of the plan names the spelling of the sync config.
`coduck gh sync setup` asks at line 4 of its summary what each new issue gets, for
each side on which the sync config creates issues, and gives a new issue on GitHub the label of the address that you
pasted until you say otherwise there; line 5 of its summary names each label that is so out of the merge of labels.

**A parent issue that the sync creates.** A project sync can name, in the place of a parent issue that is there,
one that the sync creates from the project: `create_parent_under = "acme/work#40"` under `[project.github]` names
the issue under which the new one is created, and `create_parent_in = "acme/work"` the repository for one that is
created under no issue. [A parent issue that the sync creates](#a-parent-issue-that-the-sync-creates) says what a
sync run does with them, and `coduck gh sync setup` offers it for a project that has no issue on GitHub yet.

The smallest sync config, a product sync for issues in CoDuck:

```toml
format = 1

[product.coduck]
product = "5-work"

[product.github]
repo = "acme/work"
```

A product sync for issues in a folder of files, whose state words are `doing` and `done`:

```toml
format = 1

[product.files]
glob = "~/work/issues/*.md"
create_in = "~/work/issues/{number}-{slug}.md"

[product.github]
repo = "acme/work"

[[sync.value_mappings.state]]
local = "doing"
github = "In progress"

[[sync.value_mappings.state]]
local = "done"
github = "Done"
```

A sync config with each of the three filters written out. It syncs the issues that carry the label `python`, on
either side; of the local issues those in `todo` or `in progress` alone; and of the issues of the repository
those alone that `ada` or `octocat` opened:

```toml
format = 1

[product.coduck]
product = "5-work"

[product.coduck.filters]
state = ["todo", "in progress"]

[product.github]
repo = "acme/work"

[product.github.filters]
author = ["ada", "octocat"]

[sync.filters]
labels = { any = ["python"] }
```

The local filter stands under `coduck`, or under `files` for a folder of files, the GitHub filter under `github`,
and the filter of both sides under `sync`.

A sync config is registered under a name and never changes after that: it is known by its name and by a digest of
the bytes of its file. To change what is synced, you write a new file and register it in the place of the old one.
The file you registered from is yours to keep where you keep such things: on a new machine, registering it again
brings the sync config back.

## The smallest workflows

**Bring the issues of a repository to this machine.** The repository `acme/work` holds issues, and you want them in
CoDuck. Make a product for them, `coduck product new -t Work`, which CoDuck names `5-work`, write the smallest sync
config above into a file `work.toml`, register it, and make a sync run:

```sh
coduck gh sync new work work.toml
coduck gh sync run work
```

`new` prints what a first sync run would do: how many issues it would create locally. `run` prints that plan and
asks, and after your yes it makes a local issue for every issue of the repository, open and closed: with its title,
its text, its labels, its assignees and its milestone, with the state that its issue status maps to, and with the
issue on GitHub in `twin`. An issue that nobody looked at yet is in Backlog on GitHub and arrives as `inbox`. From
then on `coduck gh sync watch work` keeps both sides equal for as long as it runs, or you type `coduck gh sync run
work` when it suits: what a colleague changes on GitHub arrives in the issue, and what you change reaches GitHub.

**Publish the issues of a product.** The repository must exist, and the login of gh must be allowed to write
issues in it: the sync creates no repository. The sync config is again the smallest one, with that product and that
repository, and `coduck gh sync new client client.toml` registers it. Where the repository is public, anyone can
read everything that is synced there, so the command asks for `-y`. `coduck gh sync run client` then prints its
plan and asks, and after your yes it creates a twin for each issue of the product, one at a time, under the login
of gh. The issues in `inbox` and `proposed` get none: they stay local until you take them on. An issue that is
`complete` or `cancelled` is created and then closed.

**Pair issues that exist on both sides.** Write the issue on GitHub into `twin` of the local issue, with `coduck
issue set ISSUE twin OWNER/NAME#N`. The first sync run then overwrites nothing: it leaves a conflict for each sync
attribute in which the two differ, each settled with `coduck gh sync take ISSUE ATTRIBUTE local`, or `github`, and
from then on the sync carries what either side changes.

**A folder of Markdown files.** With the second sync config above, `coduck gh sync run NAME` creates a twin for
every issue file under the pattern and a file for every issue of the repository, and writes `twin` into each
header. A file under the pattern that is no issue file, as a README, is named in every plan and every report, and
skipped.

**Change what is synced.** A sync config never changes. Write a new one and register it in the place of the old
one:

```sh
coduck gh sync new -r work work2 work2.toml
```

The pairs stay, so nothing is created twice, and `work2` goes on from where `work` stopped.

## Registering a sync config

`coduck gh sync new [-r OLD] [-y] NAME FILE` registers the sync config in FILE under NAME. NAME is of the letters
a to z, digits and single hyphens, at most 40 characters. The command writes nothing to either side: no issue, no
file and nothing on GitHub. It is refused, with exit 1 and nothing registered, where one of these does not hold:

- the file is a sync config: TOML that fits the schema. In it a value stands in one row of a mapping only, on each
  side; for CoDuck every local value of a `state` row is one of the seven states; a label of `create_with` stands
  in its list once in every case, is one line without a blank at its ends, and is named by no row of
  `sync.value_mappings.labels` on its side, and no label of the filter of both sides stands for one on its side,
  where such a label stands for itself locally and on GitHub for the label that means the same there; a path that
  `create_in` makes matches `glob`; a sync config for files does not name `comments` in `fields`, and neither a
  parent issue nor one to create; and it names no sync attribute that this version does not sync. The refusal
  names the key at fault, as `product.github.repo`;
- no sync config has the name, retired or not. A name is used once;
- the product it names, and the one a new local issue gets, are products of the current state repository, or the
  project it names is a project there. For files, the folder that the pattern starts from exists: the path of
  `glob` up to its first wildcard. So a folder that is absent as a whole, as on a disk that is not mounted, is
  never taken for files that are gone;
- no other sync config of the same local issue store, not retired, maps a value of the same sync attribute to
  another value. Two sync configs of one store share its pairs, and would otherwise write against each other;
  the built-in table of states, and the same string for a label, an assignee and a milestone, count as a part of
  the mapping of every sync config in that check. So a sync config with no row for `paused`, which the built-in
  table maps to Todo, is refused beside one whose row maps `paused` to In review, and one that leaves the label
  `bug` as it is beside one whose row maps it to `defect`;
- of two sync configs of the same local issue store, not retired, neither gives a counterpart to a label that the
  other names under `create_with`: no row of its `sync.value_mappings.labels` names that label on that side, in
  any case, and no label of its filter of both sides stands for it there. Such a label is out of the merge for
  both, and the refusal names it with its side, as `labels: "Python" on GitHub is a label of create_with in one
  of the two, which no merge carries, and a row of sync.value_mappings.labels of the other names it`. Two that
  name the same label under `create_with` are taken, and so is one whose filter of one side names it;
- for CoDuck, where the sync config syncs assignees: in no other sync config of the same state repository that
  syncs them, not retired, your own name stands for another login, by its `username` or by the login gh runs as
  where it names none;
- gh can read the repository it names and the one in which it creates twins, each has issues, and the login of gh
  may push there or triage its issues;
- for a project sync, gh can read the GitHub Project and the login of gh may change it, as [A project
  sync](#a-project-sync) says, or gh can read the parent issue, as [A project synced with a parent
  issue](#a-project-synced-with-a-parent-issue) says; the `twin` field of the project in CoDuck is empty or names
  that GitHub Project or that parent issue; and gh can read each GitHub Project that the GitHub filter names;
- for a project sync that creates its parent issue, the `twin` field of the project is empty or names an issue,
  which is then its parent issue and is checked as one. While the field is empty, gh can read the issue of
  `create_parent_under`, which is there, is no pull request, did not move, and holds fewer than a hundred
  sub-issues, the most GitHub takes; and the login of gh may write issues in the repository in which the parent
  issue is created and in that of the issue to create it under
  ([A parent issue that the sync creates](#a-parent-issue-that-the-sync-creates));
- every issue status that a row of `sync.value_mappings.state` names is one of the repository, which for a project
  sync is the one it creates twins in. The sync finds the id of each issue status it knows by name then, and keeps
  it, so that a rename on GitHub breaks no row;
- every value that a `state` of the GitHub filter names is an issue status of the repository. The refusal names
  the value and lists the issue statuses the repository has. Where it has none, the value is `open` or `closed`,
  or the name of an issue status of the built-in table;
- where the repository in which it creates twins is public, you gave `-y`. A sync config with `select =
  "github"` creates no twin, and what it writes on GitHub are the issues of its pairs: for it the repository is
  the one whose issues it syncs, `repo`, also where `create_in` names another, and the refusal names it as the
  one `whose issues the sync config writes`. A public repository of `create_in`, in which such a sync config
  creates nothing, needs no `-y`. A project sync names no `repo`, so for it the repository stays the one of
  `create_in`, or of its parent issue. And so, whatever `select` says, for a sync config that creates its parent
  issue, where the repository in which that issue is created, or the one of the issue to create it under, is
  public.

Neither the command nor the sync creates a product, a project, a repository or a GitHub Project.

`select` is checked against no other sync config. Two sync configs of one product can select on different sides,
in any order: a local issue gets its twin through the one that selects it, and an issue that came in through one
of them has a twin, so the other gives it no second one.

With `-r OLD`, NAME takes the place of the sync config OLD: OLD is retired, and NAME goes on from the time up to
which OLD had read GitHub, where its filters ask GitHub for the same issues as those of OLD; where they ask for
others, its first look reads all that they can pass. Where both sync the children of an issue, NAME also goes on
from what OLD kept of the parent of each pair, its sync base and its failures
([The children of an issue](#the-children-of-an-issue)), and where both sync `blocked-by`, from what OLD kept of
the issues that block each pair ([What blocks an issue](#what-blocks-an-issue)). Where NAME syncs the comments, it
goes on from OLD's last read of the comments of each twin too ([Comments](#comments)). Where NAME creates its
parent issue, it goes on from what OLD kept of the link of that issue
([A parent issue that the sync creates](#a-parent-issue-that-the-sync-creates)). Nothing is handed over for
`create_with`: a label that OLD carried to both sides stays on both and is synced no more once NAME names it,
and one that NAME names no more is merged as any label from its next change on. It is refused while OLD has an
open step, as `coduck gh sync retire OLD` is, and for the same reason. Nothing is handed over for `select`
either: the pairs are those of the local issue store and stay, and what OLD would have created and NAME does not
select is counted in the plan of NAME.

A sync config for CoDuck belongs to the state repository that is current when it is registered (`coduck state
list` shows which). A sync config for files reads and writes no state repository, whichever one is current, and can
be registered on a machine that has none.

After the line of the registration, the command prints what a first sync run would do, as `coduck gh sync plan`
does, with the same links:

```
$ coduck gh sync new work work.toml
registered sync config work: product 5-work in default with acme/work
sync config work: 2 issues on GitHub and 0 local issues in its sync sets, 0 pairs
  create locally  acme/work#1  in 5-work
  create locally  acme/work#2  in 5-work
A sync run would create 0 issues on GitHub and 2 issues locally.
To look at them first:
  on GitHub        https://github.com/acme/work/issues?q=is%3Aissue
```

The registration itself never reads the list of the repository's issues, and that plan does. Where the plan
cannot be made just then, as where gh does not reach GitHub at that moment, the command prints one line that says
so, and that `coduck gh sync plan NAME` prints the plan, and ends with 0 all the same: the sync config is
registered.

The command needs gh on the PATH, and without it says so before anything else.

## Listing and reading sync configs

`coduck gh sync list [-j] [ISSUE]` prints every sync config of the machine, by name, a line each: whether it is a
product sync or a project sync, its local side, for CoDuck with the state repository it belongs to, its side of
GitHub, the time its last sync run ended, how many open items it has, and whether it is retired.

```
$ coduck gh sync list
notes  product sync  files /home/ada/work/issues/*.md  acme/notes  never run  no open items
work   product sync  product 5-work in default         acme/work   never run  no open items  retired
work2  product sync  product 5-work in default         acme/work   never run  no open items
```

With `-j` it prints one JSON document: `format`, 1, and `configs`, a list with for each sync config its `name`, its
`kind` (`product` or `project`), its `store` (`coduck` or `files`), `local` (the product, the project or the
pattern), `github` (the repository, the GitHub Project or the parent issue), `retired`, `registered`, `last_run`, a
time or null, and `open_items`, a number. For a project sync that creates its parent issue, `github` and the line
hold the issue that a sync run last paired the project with. `list` reads no state repository, so while no sync
run paired the project it does not know what the `twin` field of the project names, and says both: `the issue
that its project names, or else a new issue in OWNER/NAME under OWNER/NAME#N`, with the repository in which the
new issue is created and, where the sync config names one, the issue it is created under.

A sync config whose file in `configs/` is gone, or changed since it was registered, is listed all the same, with
what is wrong in the place of its two sides, as `its file changed since it was registered`, and with `-j` with
`local` and `github` null. The other sync configs are listed as ever. `coduck gh sync show NAME` names the file, and
no sync run is made for such a sync config until you register its file again, with `-r NAME`.

**Which sync configs hold an issue.** With ISSUE, the command prints only the sync configs that have that issue in
one of their sets, each with the names of those sets, so that you can ask which sync configs select an issue before
you change it or its `twin`. A sync config has five sets, which a sync run works with:

- `local` and `gh`, its two sync sets: the local issues and the issues on GitHub that pass its filters;
- `paired`, the local issues that a sync run merges with their twins: those that name a twin, where the local
  issue or the twin is in a sync set;
- `missing_remote`, the issues of `local` that have no twin, which get one;
- `missing_local`, the issues of `gh` that no local issue names as its twin, which get a local issue.

On the side on which a sync config selects nothing, its sync set holds only issues that have a counterpart: with
`select = "github"`, `local` holds the local issues that pass the filters and name a twin, and with `select =
"local"`, `gh` holds the issues that pass and that a local issue names. So an issue that such a sync config does
not select is in none of its sets, and the command names no set of that sync config for it.

ISSUE is an issue on GitHub where it is written as `OWNER/NAME#N`, which can be in `gh` and `missing_local`.
Anything else is a local issue, which can be in `local`, `paired` and `missing_remote`: for CoDuck its name, its id
or its words, as `coduck issue` takes one, and for files its path.

```
$ coduck gh sync list 12-fold-accents
work2  product sync  product 5-work in default  acme/work  never run  no open items  in local, missing_remote
$ coduck gh sync list acme/work#7
work2  product sync  product 5-work in default  acme/work  never run  no open items  in gh, missing_local
```

With `-j` each sync config also has `sets`, the names of its sets that hold the issue. The command sends no
request: it reads the local side as it is, and takes GitHub as a sync run last read it, so an issue on GitHub that
no sync run has read yet is in no set. A sync config that is retired has no sets, since no sync run is made for it,
and neither has one whose file cannot be read. A sync config for CoDuck is asked where it belongs to the current
state repository, whose issues the command reads; the command then reads the two screen names too, since your name
in CoDuck stands for the login that `username` names. An ISSUE that names no issue is refused: one that is no
`OWNER/NAME#N`, no file, and no issue of the current state repository.

`coduck gh sync show [-j] NAME` prints one sync config as it was registered: its digest, the time it was
registered, for CoDuck the state repository it belongs to, the sync config it took the place of, whether it is
retired, its last sync run with the exit status it ended with, and after an empty line the file it was registered
from, byte for byte.

```
$ coduck gh sync show work2
sync config work2
digest: 0ba1132830e68ccd151485d87e4d407773517947718d5cfcf99a0261b4c6022d
registered: 2026-12-18T09:12:00+00:00
state repository: default
replaces: work
last run: never

format = 1

[product.coduck]
product = "5-work"

[product.github]
repo = "acme/work"
```

With `-j`: `format`, `name`, `digest`, `registered`, `retired`, `replaces` (the sync config it took the place of,
or null), `config` (the sync config as data), and `last_run`, null or its `at` and its `status`. Where the file in
`configs/` is gone or is no longer the bytes of that digest, the command is refused and names the file.

Both ask GitHub nothing and need no gh, and both work while a sync run goes.

## Retiring a sync config

`coduck gh sync retire NAME` ends a sync config: no sync run is made for it any more. Its pairs stay, each `twin`
field stays in its issue, and its sync log stays. Nothing is closed or deleted on either side, and the name stays
taken. It prints `retired sync config NAME`, and is refused for a name that is not registered and for a sync config
that is retired already.

It is refused as well while the sync config has an open step, one that a sync run began and did not complete: the
refusal names the step, and `coduck gh sync run NAME` finishes it. Only a sync run of its own sync config finishes
an open step, and a retired sync config gets none, so that step would hold its issue back from every other sync
config for good. `coduck gh sync new -r NAME` retires NAME too, and is refused in the same words.

A sync config whose file beside the database is gone or changed gets no sync run, so nothing can finish its open
step. Such a sync config is retired all the same, by `retire` and by `new -r`, which is the way on from it. Its
open step then stays in the sync log, and no sync config creates a counterpart for the issue that the step names.

`retire` and `new` write the database of the sync. While another process holds a write of it open, as a sync run
does at each of its steps, they wait, and where that write does not end within 30 seconds they are refused, with
nothing written: run the command again.

## What the sync keeps on this machine

The sync keeps its own files in the folder `gh-sync` of CoDuck's [state folder](reference.md#where-the-state-folder-is), by default
`~/.local/state/coduck/gh-sync/`:

- `sync.db`, one SQLite database for every sync config and every local issue store of the machine. It holds the
  registered sync configs, the pairs with what both issues of each held when they were last equal, what the sync
  last read of GitHub, the issue statuses of each repository, and the sync log, which only grows;
- `configs/NAME.toml`, each sync config as it was registered;
- `lock`, which one sync run holds at a time. A command that only reads, as `coduck gh sync list` and
  `coduck gh sync show`, takes no lock;
- `open/NAME/`, the folder of open items of each sync config, written anew after every sync run of it
  ([What waits for you](#what-waits-for-you)).

The folder is no part of a state repository: a machine that syncs files alone may have none, and a sync config runs
on one machine, so it must not travel to the others on the remote. Nothing backs it up: `coduck state backup`, the
backup script and `coduck upgrade` take a state repository and leave this folder alone. The sync brings its
database to a newer format itself, when one of its commands first opens it, and a database that a newer version
wrote is refused and left as it is.

Losing the folder is accepted. What has to outlast the machine is the file each sync config was registered from,
and the `twin` fields, which travel with the issues: the pairs come back from them. What is lost with the folder is
the sync log, what both issues of each pair held when they were last equal, and the time up to which each sync
config had read GitHub; [the installation guide](../deploy/install.md) says what that costs, under its backup.

## A sync run

`coduck gh sync run [-j] [-y] NAME` makes one sync run of the sync config NAME: it reads both sides, works out what
each side changed, writes that to the other side, and prints a report. `coduck gh sync plan [-j] NAME` prints what a
sync run would do and writes nothing. `coduck gh sync log [-j] [-s TIME] NAME` prints what the sync runs of NAME
did. This version syncs the title, the text, the state, the labels, the assignees and the milestone of an issue,
for a project sync whether an issue is in the project, for a project sync with a parent issue the title, the brief
and the state of the project itself, for issues in CoDuck its comments, which "Comments" below explains, and,
where the sync config says so, the children of an issue
([The children of an issue](#the-children-of-an-issue)) and what blocks an issue
([What blocks an issue](#what-blocks-an-issue)).

**What a sync run does**, in this order:

1. It takes the lock. One sync run goes at a time on a machine, whatever its sync config, and a second one is
   refused while the first goes.
2. It finishes what an earlier sync run of NAME began and did not complete (see "A sync run that was cut off").
3. It reads both sides: the local issues with their `twin` fields, and of GitHub the issues of the repository that
   the filters of the sync config can pass and that changed since its last look. Its first look reads all that
   they can pass, open and closed, which for a sync config without a filter is every issue of the repository (see
   "What a look of a product sync costs"). A twin that these lists cannot hold, as one in another repository or
   one that the GitHub filter does not pass, is read by its number. A twin that was transferred to another
   repository is followed by that read: GitHub answers the address it left with the issue where it is now, and
   the `twin` field takes the new address. An issue that was transferred into the repository is in that list
   under a new address, and GitHub gives a transferred issue a new id of its own, its node id, so nothing in
   that list says which issue it was. The twin of a local issue in a sync set is followed all the same, by the
   read of its old address. The twin of a local issue in no sync set, as one in `inbox`, is read by no look: the
   issue at its new address reads as one without a local issue, and gets a second local issue where it passes
   the filters. Once a look does read the old address by its number, as when that local issue comes into a sync
   set, the two local issues name one twin, which the sync reports as a twin that is named twice. A project sync
   reads the items of its GitHub Project in the place of that list (see "A project sync"), or the sub-issues of
   its parent issue (see "A project synced with a parent issue").
4. It works out its plan. The pairs come from the `twin` fields. A local issue of the sync config without a twin
   gets one, and an issue of the repository that no local issue names gets a local issue, each on the side on
   which the sync config selects issues (`select`). For each pair and each
   sync attribute, what one side changed since the two were last equal is written to the other; what both changed
   to different values is a conflict, which is written nowhere.
5. It asks whether to write, or goes ahead (see below).
6. It carries the plan out, one request to GitHub at a time, with a second after each write: first, for a project
   sync whose project names no twin yet, it writes the `twin` field of the project; then the pairs cache
   is brought in line with the `twin` fields, then the twins are created, then the local issues, then pair by pair
   the writes to GitHub and the local ones, then, for a project sync, what puts an issue into the project or takes
   it out, then, where the children of an issue are synced, what links a twin under another or unlinks it and
   what makes a local issue a child of another or takes it out, then, where what blocks an issue is synced, what
   adds a blocker to a twin or to a local issue or takes one away, and last the comments.
7. It prints its report, and ends with 0 where nothing is left and with 3 where something is.

**What a look of a product sync costs.** The cost of a look follows the sync set, not the size of the repository
and not how much changes in it. Every look, the first and every later one, asks GitHub for the issues of the
repository with what the GitHub filter and the filter of both sides can pass, as far as GitHub's list of issues
takes it: labels, a milestone, an assignee, an author, open or closed issues, and a time, which is the later of
the time up to which the sync config read the repository and the start of the day `since` in UTC. The sync applies
the filters itself to what comes back, so what it asks for may pass more than the filters do, and never less.

- GitHub gives the issues that hold every label it is asked for. So `{ all = [...] }` of labels is one list, and
  `{ any = [...] }` a list for each label. A label of the filter of both sides, which is a local value, goes as
  the one label on GitHub that means the same; where its attribute value mapping names several for it, or none,
  the labels of that filter are not sent.
- GitHub takes one milestone, one assignee and one author with a list. Several milestones, several authors and
  `any` of several assignees are a list for each, and of `all` of several assignees one is sent. A milestone that
  the repository lacks passes no issue, and the reviewer's name goes as the login it stands for.
- Where every state that the filters pass is one of an open issue, the lists hold open issues alone, and where
  every one is one of a closed issue, closed ones alone.
- Only one of labels, milestone, assignees and author is split into several lists: the first of them, in that
  order, that names several values, and ten at most. Another one that would need several lists is not sent, and
  the sync filters by it after it read.
- The local filter, a filter on `projects`, and a state that the filters pass for open and for closed issues
  alike ask GitHub for nothing.

An issue that passes what the sync asked for no more, as a twin that lost its label or was closed, is in none of
these lists. So every such look also asks GitHub when the issues that its sync can act on last changed, a hundred
of them in one request, and reads by its number each one that changed, was deleted or was transferred since, and
that its lists lack. Those are the twins that the local issues and the pairs cache of the local issue store name,
and the issues that passed the filters when the sync last read them and wait for their local issue; a sync
config with `select = "local"` gives them none, and asks about them all the same, so that its plan counts them.
The sync asks about no other issue, whatever else it once read of the repository, as where another sync config
read the whole repository: such an issue is no twin and did not pass the filters, and once it changes on GitHub
so that it passes them, it is in a list.

A sync config with `since` is the exception. Its lists start at that day, so an issue that came to pass the
filters before it is in none of them; it gets no local issue, and counts among the issues on GitHub of the sync
set once the sync read it. So such a sync config also asks about every issue of the repository that the sync
last read with an update time before that day. Where another sync config read the whole repository, that can be
most of its issues, a request for each hundred at every look.

A sync config whose filters ask GitHub for nothing but a time reads the whole repository at its first look, a
hundred issues and pull requests at a request, and what changed since at each later one. On a repository of tens
of thousands of issues, give the sync config a filter that GitHub can take.

A sync config that syncs assignees or the milestone also asks GitHub what it can take of them, at most once in an
hour while GitHub can take them; "What these questions cost" under
[Assignees and milestone](#assignees-and-milestone) says when it asks.

**The plan and the question.** A sync run writes nothing before you agreed, but for what an earlier sync run
began.

- Without `-y`, at a terminal, it prints its plan, as `plan` does, and asks `Write this? [y/N]`. After `y` or `yes`
  it writes what the plan showed, and no more, in one round. An issue that changed on either side after the plan
  was made is skipped and named, and the next sync run shows it. After any other answer it writes nothing. An
  interrupt at the question, Ctrl-C, ends it with 130 and one line that says nothing of the plan was written. A
  question that nobody can read counts as answered with no: where the reader of the output that holds the plan
  went before the question, as `head` in `coduck gh sync run NAME | head -1` once it took its line of a long
  plan, the sync run waits for no answer, writes nothing and ends with 3.
- Where standard input is no terminal, as for an agent, a script or a timer, it does not ask: it prints the plan,
  writes nothing, and ends with 3.
- A plan that holds no write to either side needs no yes: the sync run brings the pairs cache in line with the
  `twin` fields and ends.
- With `-y` it prints no plan and asks nothing. It then goes round: after a round that wrote, it reads both sides
  again and carries out what is left, so that what changed while it wrote is taken up, for three rounds at most.
- A sync run that you gave `-y`, as one whose question you answered with yes, is kept as your agreement to what
  the sync config creates, also where its plan held nothing to write. A sync run without `-y` whose plan holds no
  write asks nothing, and is no agreement.

```
$ coduck gh sync run client
sync config client: 0 issues on GitHub and 2 local issues in its sync sets, 0 pairs
  create on GitHub  1-fold-accents  in acme/client-work
  create on GitHub  2-sort-by-date  in acme/client-work
A sync run would create 2 issues on GitHub and 0 issues locally.
To look at them first:
  on this machine  http://localhost:8090/issues?q=no%3Atwin+product%3A2-client+-state%3Ainbox%2Cproposed&state=all
Write this? [y/N] y
sync run 4 of client
  created on GitHub  1-fold-accents  acme/client-work#1  in acme/client-work
  created on GitHub  2-sort-by-date  acme/client-work#2  in acme/client-work
  pushed             1-fold-accents  acme/client-work#1  state: Backlog to Todo
  pushed             2-sort-by-date  acme/client-work#2  state: Backlog to In progress
folder: /home/ada/.local/state/coduck/gh-sync/open/client
Nothing is left.
```

The number of a sync run counts for the machine: sync runs, and the steps of the sync log, are numbered over all
sync configs of the machine. So the first sync run of `client` is `sync run 4` here, after three sync runs of other
sync configs, and a first sync run has number 1 only where no sync config made one before it.

**The plan.** `plan` prints the sizes of the sets of the sync config and every step a sync run would take, in the
order it would take them: for a project sync the `twin` field of the project where it would write it, the pairs it
would take into the pairs cache or drop from it, each issue it would create,
with the repository of a new twin and the product or the path of a new local issue, each sync attribute it would
write, with its value before and after, for a project sync each issue it would put into the project or take out of
it, and for issues in CoDuck each message it would post and each comment it would bring in. It writes nothing: not
to GitHub, not locally, and not to the database of the sync or its log, but for what GitHub answered about the
assignees and the milestones it can take, which the database keeps for an hour
("What these questions cost" under [Assignees and milestone](#assignees-and-milestone)). It takes no lock, so it
also works while a sync run goes.

The first line counts the issues of the two sync sets and the pairs, as `sync config client: 6 issues on GitHub and
2 local issues in its sync sets, 6 pairs`. A pair is merged where one of its issues is in a sync set, so there can
be more pairs than local issues: an issue that came in from GitHub and stands in `inbox` is in no local sync set,
since a local filter that names no state takes on no issue in `inbox` or `proposed`, and its pair counts for its
twin. An issue that a sync config does not select (`select`) is in no sync set and in neither number: it is
counted in the line of its own, below.

After the steps, `plan` lists the open items that a sync run would leave, each in the line that the report of a
sync run prints for it: a mark, the local issue, the twin and the sync attribute. The mark is `C` for a conflict,
`W` for a merged text that waits for you, `F` for a write that failed for good, `G` for a twin that is gone, `H` for
a paired file that is no issue file, and `T` for a twin that two local issues name. A conflict is no step, so a pair
with a conflict and nothing to write shows here, under `A sync run would write nothing to either side.` One open
item with `F` is a failure that no sync run made yet and that a sync run would make: a twin that is to be linked
under the twin of its parent and that the look found as a sub-issue of an issue outside the pairs
([The children of an issue](#the-children-of-an-issue)). The plan holds no link for it, and prints the words of
that failure after its line. The open item of a failure of `parent` names the parent that the pair was to get
after the sync attribute, by its local issue and its twin, as `F 3-the-height acme/work#43 parent 1-the-list
acme/work#41`, and for a parent issue that the sync created the issue that it is to be linked under. A failure of
`blocked-by` is one open item of its pair and has a line for each
blocker that GitHub refused, which names that blocker after the sync attribute, as `status` lists it
([What blocks an issue](#what-blocks-an-issue)). `plan` ends with 0 also where it lists open items: only `run`
ends with 3 for them.

Between the steps and the open items the plan counts what a sync run would do. Its first line says how many issues
it would create on each side, `A sync run would create 0 issues on GitHub and 2 issues locally.`, or `A sync run
would write nothing to either side.` Where it would create an issue on a side for which the sync config names
labels under `create_with`, the next line says which labels each new issue gets there, for GitHub and then for the
local side: `Each issue created on GitHub gets the label Python.`, or `Each issue created locally gets the labels
from-github and triage.` Where the plan holds a step of a relation between issues, of the parent of a
pair or of what blocks one, a line after these says how many relations it would change on GitHub and how many
locally, each such step being one: `It would change 2 relations on GitHub and 1 relation locally.` So a plan whose
only steps are links or blockers does not read as one that changes nothing. The last of these lines counts the
messages it would post and the comments it would bring in, where there are any.

A sync config that selects issues on one side alone has a line after the count of the creates and the lines of
`create_with`, and before that of the relations, that counts the issues it does not select, where there are any: those of the other side that pass the filters, have no counterpart and were
last changed on or after `since`. With `select = "github"` they are local issues, and with `select = "local"`
issues on GitHub:

```
$ coduck gh sync plan client
sync config client: 2 issues on GitHub and 1 local issue in its sync sets, 1 pair
  create locally  acme/client#2  in 5-work
A sync run would create 0 issues on GitHub and 1 issue locally.
3 local issues stay without a twin: this sync config selects issues on GitHub alone.
To look at them first:
  on GitHub        https://github.com/acme/client/issues?q=is%3Aissue
```

The other line is `1 issue on GitHub stays without a local issue: this sync config selects local issues alone.`
Such an issue is in no step, leaves no open item and changes no exit status, and the report of a sync run has no
line for it.

Where a sync run would create issues, `plan` prints a link for each side that they would be created from, to look at
those issues first. For issues in CoDuck that is the Issues list of CoDuck's page, at `http://localhost:8090`, with
a filter in its search field (see [The filter language](filters.md)) and every state: the filter of the local issues
that the sync config selects and that have no twin, which are the ones a sync run creates twins from. It says
`no:twin`, then the product or the project of the sync config, the states that its filter of both sides and its
local filter pass, which is `-state:inbox,proposed` where neither names a state, and then their labels, assignees
and milestones, each by the name it has in CoDuck, also where an attribute value mapping gives it another on GitHub,
the projects of the local filter and the day of `since`:

```
no:twin product:2-client -state:inbox,proposed label:shared
```

So the list shows the issues that the plan has a `create on GitHub` for, and no line counts what it shows too many.
An issue whose create is left for a later sync run, or that a failure or an open step holds back, is selected and
has no twin, so the list shows it too. Typed after `coduck issue list -q`, the same filter lists those issues at the
command.

Three rules of a sync config a filter says more widely than the sync reads them. For a project it also keeps an
issue that is only a part of an issue on the board, where the sync takes the issues on the board alone. `since`
becomes `updated:>=DAY`, the latest activity of an issue, which a comment and an attached file move as well, where
the sync reads the last change of the issue itself. And it compares a milestone without regard to case, where the
sync compares it as it is written. For a sync config that holds one of these, `plan` counts the issues that the list
shows and that a sync run would not create, and where there are any, the line under the link says how many and why:

```
To look at them first:
  on this machine  http://localhost:8090/issues?q=no%3Atwin+project%3A4-the-split-view+-state%3Ainbox%2Cproposed&state=all
                   (also shows 2 issues that a sync run would not create: a filter cannot leave out an issue that is only a part of an issue on a board)
```

The Issues list leaves out the inbox, whatever its filter keeps. Where the filters of a sync config pass the state
`inbox`, the issues of the inbox that a sync run would create a twin from stand in the inbox of the page and not in
that list. For such a sync config `plan` counts them, and where there are any, a line under the link says how many
the list does not show; `coduck issue list -q` with the filter of the link lists them with the others:

```
To look at them first:
  on this machine  http://localhost:8090/issues?q=no%3Atwin+product%3A2-client+state%3Ainbox%2Ctodo&state=all
                   (does not show 1 issue in the inbox that a sync run would create a twin from: coduck issue list -q with this filter lists it)
```

Some sync configs have no link to CoDuck's page. One that selects issues on GitHub alone, or whose filters pass no
state together, selects no local issue: its plan creates no twin, and there is nothing to look at first on this
machine. One whose filter would be longer than a filter may be, 1000 characters, or would hold a value that no
filter holds, as one with a line end, has none either: its plan creates twins and prints no line for this machine.

For issues on GitHub the link is the list of the repository's issues, with a search text of the labels, the author
and the milestone of the filters. A label and a milestone of the filter of both sides are names of CoDuck: where an
attribute value mapping gives one another name on GitHub, the search names it as GitHub has it, a label by every
name it has there, of which the search takes any one, and a milestone where it has one name there, so that the
search lists the issues that the plan counts. For files there is no link: the plan prints the paths. The steps that
`plan` prints are the exact ones, and the links are for looking. One write of a sync run is no step of a plan:
GitHub creates every issue open, and in a repository with issue statuses in Backlog, so a sync run writes the state
of a twin right after it created it, as it moves the twin of an issue in `todo` from Backlog to Todo and closes the
parent issue that it creates for a closed project, and the plan shows the create alone.

With `-j`, `plan` prints one JSON document: `format`, 1; `config`; `sets`, with `gh`, `local`, `paired`,
`missing_remote` and `missing_local`, each a list of issues, a local issue as `local` and an issue on GitHub as
`github`; `steps`, a list with for each step its `step` (`pair-project`, `found`, `renamed`, `drop`, `follow`,
`create-github`, `create-local`, `write-github`, `write-local`, `put-in`, `take-out`, `move`, `unlink`, `link`,
`remove-child`, `add-child`, `block`, `unblock`, `add-blocker`, `remove-blocker`, `post`, `receive` or
`edit-message`),
`local`, `github`, `attribute`, `from`, `to`, and `where`, for a create, for a step of a project, for a step of
a parent and for one of a blocker; `links`, with
`local` and `github`, each an address or null, and, only where `local` is an address whose filter cannot leave out
every issue that a sync run would not create, which is so for a project sync, for a sync config whose filters name
a project or a milestone, and for one that names `since`, also `shown_too_many`, how many such issues the list at
`local` shows, and `cannot_leave_out`, a list of words for which issues those can be, and, only where `local` is an
address and the filters of the sync config pass the state `inbox`, `not_shown`, how many issues of the inbox a sync
run would create a twin from, which the list at `local` leaves out; `not_issue_files`, the files under the pattern
that are no issue files, each with `path`, `problem` and `github`; `open_items`, the open items a sync run would
leave, each with `kind`, `local`, `github`, `attribute` and `since`, as in the report, with `since` null, since a
plan keeps nothing, for a failure that a sync run would make and none made yet also `answer`, the words of
that failure, for a failure of `blocked-by` also `blockers`, a list with `local` and `github` for each blocker
whose failure stays, and for a failure of `parent` also `other`, with `local` and `github`, the parent that the
pair was to get; `creates_left`; only where the sync config names labels under `create_with`, `create_with`,
the labels of each side as `{"github": ["Python"], "local": []}`; and, for a sync config whose `select` is not
`both`, `not_selected`, the issues that it does not select, a list with `local` for each local issue or `github`
for each issue on GitHub, empty where there is none. A text in `from` and `to` is the number of its lines and its
digest,
`{"lines": 2, "digest": "..."}`, never the text, and a set of labels is a sorted list. An issue status is its name,
as `Todo`, in every document that `plan`, `run`, `log`, `watch` and `diff` print, as in their lines: the id by
which the sync knows an issue status stays inside the sync.

**What is written, and how.**

- A twin is created in the repository that the sync config creates in, and a twin that exists is written where it
  is, by its number, also in a repository that the sync config does not name.
- A twin is created open, with its title, its text, its labels, the labels that the sync config names under
  `create_with` for GitHub, and the assignees and the milestone that GitHub
  can take there (see "Assignees and milestone"). A new local issue is made with the labels of `create_with` of
  its side in the same way. Where the repository has issue statuses, the state of the local
  issue is then written as an issue status, by a request of its own: so the twin of an issue that is `complete` is
  created and then closed.
- Just before it writes to a twin, the sync run reads that twin again by its number. Where it changed since the
  look, the pair is merged again before anything is written; where it moved to another repository, the `twin` field
  follows it; where it was deleted, the pair is left alone and is an open item. After a yes at a terminal it reads
  the twin of every pair that the plan holds a step of, also of one that it writes locally alone, and skips the
  pair where the twin changed. A twin that moves between that read and the write is not written: the step fails,
  nothing is kept to wait for, and the next sync run follows the twin. An issue status is the one write that
  reaches such a twin. It is written by GitHub's own id of the issue, which is another after a transfer, so
  GitHub refuses the write: the step then reads the address the twin left, which GitHub answers with the issue
  where it is now, and writes the issue status there. Its step is done where the twin holds the issue status at
  its new place, and the twin is followed all the same, with `-y` by the next round.
- Every answer of GitHub is compared with what was sent, and so is what the local issue reads back after a write.
  Where a side holds another value after, the step has failed, but for a post, which [Comments](#comments) says
  more of.
- The names of labels and the logins of assignees are compared without regard to case, as GitHub knows them: in
  the merge, in the filters, and where an answer of GitHub is compared with what was sent. A local label
  `Kind-Docs` and the label `kind-docs` of the repository are one label: GitHub attaches its own for the one that
  was sent, the step is done, nothing is written for a difference of case alone, and each side keeps its own
  spelling.
- A text that both sides changed is merged by lines and written to each side that holds another text. The sync log
  marks such a text once it is written (`merged`), whether the merge went to both sides or to one.
- A request that fails in a way that goes away, as a network error or an answer of 500, is sent three times at
  most; a write that still got no answer is left open. A later round takes it up where it writes the same value
  still, and else writes by a step of its own, and the next sync run ends the step that stayed open. A write that
  GitHub refuses has failed for good: it is not sent again until either side changes, or until you ask for it with
  `coduck gh sync retry` (see "What waits for you").
- A local issue that cannot be created, as where the path of its file is taken, has failed in that sync run alone:
  the next sync run plans it again.
- The `twin` field is read again just before each pair is merged and each twin is created. An issue whose field
  changed while the sync run went is skipped and named, and the next sync run takes it up.
- No more than 400 issues are created on GitHub in an hour, over all sync configs of the machine. The creates
  beyond that are left for a later sync run, and the report says how many.
- A conflict or a failure does not stop a sync run: every other sync attribute and every other pair is carried.

**The report.** A sync run prints what it did: what it created on each side and where, what it wrote to GitHub
(`pushed`) and locally (`pulled`), the messages it posted, the comments it brought in and the edits of comments
that it took into their messages, the conflicts it found, the assignees and the milestones that stay local because
GitHub cannot take them, the local parents that it leaves on the local side alone
([The children of an issue](#the-children-of-an-issue)), the pairs it found in a `twin` field and had not seen, the
twins it followed to another
repository, the files it found under a new path, the pairs it dropped from the pairs cache, the pairs that are in
no sync set any more, the issues it skipped, the steps that failed or stayed open, the files that are no issue
files, the open items it left, the folder of open items, and how many creates are left. The report is made from
the sync log, so it holds what the log holds: a text as the number of its lines and its digest. A step that an
earlier sync run began and this one finished is in the report of this one, as a twin that was created, a write
that GitHub had taken or a message that was posted. One that this sync run found had never happened is no failure:
its plan takes up anew what is left of it. And a step that had nothing to write is in none of these lists: for a
project synced with a parent issue, one that found the twin linked already, or no sub-issue any more (see [A
project synced with a parent issue](#a-project-synced-with-a-parent-issue)), for the children of an issue a
link that found the twin under the wanted parent already, or an unlink that found it with no parent, and for what
blocks an issue a blocker that the twin had already.

A step that failed has a line `failed`: the step, the local issue, its twin, the sync attribute, and after a colon
why. For a step of a relation between issues the line names the other issue of that relation after the sync
attribute, by its local issue and its twin: the blocker of a `block`, an `unblock`, an `add-blocker` or a
`remove-blocker`, and the parent of a `link`, an `unlink`, an `add-child` or a `remove-child`.

```
  failed             block  14-add-y  acme/work#43  blocked-by  12-fix-x  acme/work#41: GitHub refused: Validation failed: this dependency would create a cycle where the target is already blocked by the source
  failed             link  12-fix-x  acme/work#41  parent  14-add-y  acme/work#43: GitHub refused: Failed to add sub-issue #41 to parent #43. Sub issue may not create a circular dependency
  failed             write-github  13-read-once  acme/work#42  title: GitHub answered 422: Validation Failed
```

What GitHub said stands in one of two forms. `GitHub refused: WORDS` is a request that GitHub answered with 200
and an error in its body, as it answers a link, a blocker, an issue status and a GitHub Project that it refuses:
the words are GitHub's, and the line names no status, since GitHub gave none. `GitHub answered STATUS: WORDS` is
every other refusal. Most came with that status, as every refusal of a request that reads or writes an issue by
its number does. A few the sync makes itself, with the status by which it judges them and words of its own:
where GitHub answered 200 and its answer does not hold what was sent, as a twin that is no sub-issue of its
parent after the request that linked it, and where the sync does not send a write at all, as a milestone that
the repository lacks. The sync treats both forms alike.

With `-j`, `run` prints one JSON document. Where it printed its plan and wrote nothing, that is the document of `plan
-j`. Else it is the report: `format`, `config`, `run`, the number of the sync run, `status`, the exit status, `pushed`
and `pulled`, each a list with `local`, `github`, `attribute`, `from` and `to`; `created`, with `local` and `github`,
each a list with `local`, `github` and `where`; `posted`, `received` and `edited`, the edits of comments taken into
their messages, each a list with `local`, `github`, `comment` and `message`; `conflicts`, with `local`, `github` and
`attribute`, the conflicts that arose in this sync run; `stays_local`, with `local`, `github`, `attribute` and
`value`, what this sync run found that GitHub cannot take, a list of names for `assignees` and the title for
`milestone`; `left`, with `local` and `github`; `local_parents`, with `local`, `github` and `parent`, the local
parents that the sync leaves alone, which every report of a sync config that syncs the children names; `edits`, with
`local` and `github`; `moved`, with `local`, `from` and `to`; `renamed`, with `from`, `to` and `github`; `dropped`,
with `local`, `github` and `why`, which is `unpaired` or `gone`; `skipped`, with `local` and `why`; `not_issue_files`;
`open_items`, every open item that waits, each with `kind`, `local`, `github`, `attribute` and `since`, for a
failure of `blocked-by` also `blockers`, a list with `local` and `github` for each blocker that GitHub refused, and
for a failure of `parent` also `other`, with `local` and `github`, the parent that the pair was to get;
`failures`, with `local`, `github`, `attribute`, `step` and `answer`, for a post that failed `message`, the id of its
message, and for a step of a relation between issues `other`, the other issue of that relation, the blocker of a step
of what blocks a pair or the parent of a step of the parent of a pair, with `local` and `github`, its local issue and
its twin, null for one that the sync config holds no pair of; `creates_left`; and `folder`, the folder of the open
items of the sync config. At a terminal the plan and the question then go to standard error, so that standard output
holds the one document.

**The exit status.** `run` ends with 0 where nothing is left: nothing more to write, and no open item. It ends with
3 where something is left: an open item, also while there is nothing to write; a plan that holds a write and was
not carried out; a step that failed or stayed open; an issue that was skipped; or creates that are left for a later
sync run. It is refused, with 1 and nothing written: while another sync run goes on this machine; without gh, or
where gh cannot reach GitHub, the repository, the GitHub Project or the parent issue; where the product or the
project that the sync config names is gone; where the `twin` field of that project names another thing than the
sync config does; for files, where the folder that the pattern starts from is gone; for a sync config for
CoDuck while another state repository is the current one; and for a sync config that is retired. `plan` is refused
for the same, but for the lock.

Where gh has no login for GitHub, `run`, `plan` and `new` are refused in words that name it: `gh is not logged in
to GitHub, so it asked GitHub nothing: log in with gh auth login, and run this command again`. That is no failure
that goes away, as a GitHub that gh did not reach is: no request is sent again for it, a watch does not wait it
out and ends with 1 in those words, and a sync run that loses
the login while it writes ends there, with its step open for the next sync run. It is refused as any command is,
so it prints no report, with `-j` no document either: what it wrote until then is in the sync log, which `coduck
gh sync log NAME` prints, and `list` and `show` still give the sync run before it as the last one.

`run` ends with 1 as well, after its report, where it could not finish a step that an earlier sync run left open,
since its lookup on GitHub failed: as a create without an answer, where gh cannot list the issues its login created,
to see whether GitHub made the twin. The report names that step among the steps that failed, with what GitHub
answered, and its last line says so; it never says that nothing is left. Over such a create the sync run plans
nothing, and the next sync run looks the step up again: the open items stay as they were, with their texts in the
folder of open items, and so do the choices you made with `take`. The sync log gets one entry for each cause: a sync
run that fails as the one before it did names the step in its report and adds no entry. The same holds for the post of
a message without an answer, where gh cannot read the comments of the twin to see whether GitHub made the comment, and
for a step of the project of a project sync whose lookup gets no answer: the sync run carries out its plan, which
leaves the thread of that post alone, and ends with 1 while the step is open still.

**The sync log.** Every step of every sync run of a sync config is in the sync log, in the database of the sync,
and no entry of it is ever changed or removed. `coduck gh sync log NAME` prints it, a line for each entry, in the
order the entries were written, and with `-s TIME` the entries written at that time or later.

```
$ coduck gh sync log client
2026-12-18T09:30:02+00:00  run 4  step 8  create-github  begun  1-fold-accents
2026-12-18T09:30:03+00:00  run 4  step 8  create-github  answered  1-fold-accents  acme/client-work#1
2026-12-18T09:30:03+00:00  run 4  step 8  create-github  done  1-fold-accents  acme/client-work#1
2026-12-18T09:30:03+00:00  run 4  step 9  write-github  begun  1-fold-accents  acme/client-work#1  state: Backlog to Todo
2026-12-18T09:30:04+00:00  run 4  step 9  write-github  done  1-fold-accents  acme/client-work#1  state: Backlog to Todo
```

A step is one entry or several that share its number. Before a write to GitHub or to a local issue, the sync run
commits the first entry, `begun`, which says what it is about to do. For a create, `answered` follows once GitHub
made the twin, with its number, and for a post once GitHub made the comment, with its address. The last entry says
`done`, or `failed` with what GitHub answered; the `done` of a step that had nothing to write, for a project synced
with a parent issue, for the children of an issue or for what blocks an issue, says what it found. A step that
changes neither side is one entry, which says `done`: a
pair found (`found`) or dropped (`drop`), a file under a new path (`renamed`), a conflict (`conflict`), a twin that
is gone (`gone`), an issue skipped (`skip`), a text that both sides changed and that was merged by lines and
written, to each side that held another text (`merged`), an assignee or a milestone that GitHub cannot take and
that stays local (`stays-local`), a choice of yours that the sync run took up (`take`), a failure it tried again
because you asked (`retry`), and a pair that left every sync set of the sync config (`left`) or came into one
(`back`): one that had left, and one that the sync config did not make, as a pair made by hand, the first time it
merges it. A step whose last entry says neither `done` nor `failed` is open. Each entry holds the sync run that
wrote it, so the entries of a step that one sync run began and the next finished name both. A step that stays open
can hold `begun` or `answered` more than once: a write that got no answer adds an entry that repeats what the step
said last, with why at the end of its line, and so does a later sync run that could not finish the step, once for
each cause: where the step says the same already, as after a sync run that failed alike, nothing is added. The line
of a write ends with the sync attribute and its value before and after. A step that writes nothing, as a conflict
and the mark of a merged text, holds no value: its line ends with the sync attribute alone, as `title`, and with
`-j` its `from` and its `to` are null.

With `-j`, `log` prints `format`, `config`, and `entries`, a list with for each entry `at`, `run`, `digest`, the
digest of the sync config, `step`, `step_id`, which the entries of one step share, `local`, `github`, `attribute`,
`from`, `to`, `login`, the login a write to GitHub was made under, `result` (`begun`, `answered`, `done` or
`failed`) and `answer`, which says why the step failed, as what GitHub answered, or why the entry left it open.
`log` asks GitHub nothing, needs no gh, and works while a sync run goes and for a sync
config that is retired. The log is on this machine alone, and nothing backs it up.

**A sync run that was cut off.** A write to GitHub cannot be undone, so a sync run does not commit at its end
alone: it commits step by step, and the log says how far it came. The next sync run of the same sync config
finishes the open steps before it plans, also where it then writes nothing more because nobody could agree to its
plan. Finishing a create writes the `twin` field and commits the pair, and no more: what the twin differs in from
its local issue, as the state, which a create cannot give, is a write of the plan, shown and agreed to as every
write. For a project sync, finishing also puts a new twin into the GitHub Project and takes a step of the project
that was begun and not made (see "A project sync"), and a post that was cut off is finished as "Comments" says. A
sync run of another sync config leaves the open steps alone: it creates no counterpart for an issue that such a
step names, and takes no step on the mirrored thread of one.

- **A create.** GitHub has no way to make a create safe to repeat. So the first entry of a create is committed
  before the request, and creates go one at a time. Where the step holds the number of the twin, the next sync run
  writes the `twin` field and commits the pair. Where it does not, the create is in doubt: the next sync run waits
  until the first entry is 15 seconds old, since a list of GitHub shows a new issue only some seconds after it was
  made, lists the issues that its login created in that repository since the step began, and takes the one with the
  title of the step as the twin. Where there is none, the create never happened, and the twin is created as usual.
  So no create is made twice. Where gh cannot list those issues, nobody knows whether GitHub made the twin, and
  the sync run ends before it plans anything, since its plan would hold a local issue for that twin: its report
  names the step, and it ends with 1. A create that gets no answer while a sync run goes, and cannot be looked up
  either, ends the creates and the rounds of that sync run, which ends with 3. The twin is taken as GitHub holds it
  now: one that moved since at its new place. Where the twin cannot be read, or the local issue cannot, the step
  stays open and the sync run ends with 3; a twin that was deleted ends the step.
- **The twin field.** For a new pair the sync run writes the `twin` field of the local issue first, and only then
  commits the pair with what both issues held. A stop between the two loses neither: the next sync run finds the
  field and the step, and commits the pair.
- **A write.** The next sync run reads both sides and merges the pair again. What both sides held when they were
  last equal moves only once both hold the new value, read back from GitHub's answer or from the local issue: so a
  write that GitHub took before the stop is not sent again, and one that it did not take is. The step ends with an
  entry of the sync run that finished it: `done` where the side holds the value, which that sync run reports as
  written, and `failed` where the write never happened, which is no failure of that sync run.

## What waits for you

A sync run finishes the merge of every pair before it asks anything of you, as git finishes the merge of every
file. It writes what needs no choice, and it leaves an **open item** for what does, so one conflict never keeps the
other issues from syncing. An open item is always something that you can settle. There are six kinds, each with the
mark that the sync prints for it:

- `C`, **a conflict**: a sync attribute that both sides changed to different values, or that differs in a pair
  that has no sync base yet, as one you paired by writing its `twin` field. Nothing is written for it. You settle it
  by taking one side: `coduck gh sync take ISSUE ATTRIBUTE local`, or `github`, and for a text also a file of your
  own. A local issue that is a child of one pair while its twin is a sub-issue of the twin of another is a conflict
  of `parent`.
- `W`, **a merged text that waits**: a text that both sides changed and that merged by lines, in a sync config
  with `text_merge = "confirm"` under `[sync]`. You settle it with `coduck gh sync take ISSUE text merged`, with
  `local` or `github`, or with a file of your own.
- `F`, **a failure that stays**: a write that GitHub or the local issue store refused, a twin that GitHub refused
  to create, a message of a mirrored thread that GitHub refused to take, a twin that could not be linked under the
  twin of its parent, as one that is a sub-issue of another issue, or a twin that the login of gh may not
  read. A write that was refused is not sent again until one of the two sides changes, and a message that was
  refused not before you ask. A failure stays: take its cause away. The link of a twin that is a sub-issue of
  another issue is then tried again by itself: the next sync run after the twin was unlinked there links it. A
  blocker that GitHub refused goes by itself too, once you take it out of the local issue or GitHub holds it
  ([What blocks an issue](#what-blocks-an-issue)). For every other failure, and for a blocker that GitHub can
  take by now, `coduck gh sync retry ISSUE` makes the next sync run try again. So for the link of a parent issue
  that the sync created, a failure of `parent` of the pair of the project, whatever the link failed for: it stays
  until `coduck gh sync retry project:NAME parent`, which the line of `coduck gh sync status` says
  ([A parent issue that the sync creates](#a-parent-issue-that-the-sync-creates)). A failure goes with its
  pair: the sync run that drops a pair from the pairs cache, as after you emptied the `twin` field, takes the
  failures kept for it out, and leaves no open item of them. A pair that only left the sync sets keeps them.
  A twin that GitHub refused to create is a failure of its local issue, which every sync config of the local
  issue store reads. A sync config that does not select that issue, as one with `select = "github"` or one whose
  filters do not pass it, holds no open item for the failure and takes no `retry` of it: it leaves both to a
  sync config that selects the issue. While none does, as after a sync config with `select = "github"` took the
  place of the one that tried the create, the failure is kept and is an open item of no sync config that still
  runs, so its `status` and its line of `list` show nothing of it, and a `retry` waits; the retired one keeps the
  open item that its last sync run left, and the plan of a sync config with `select = "github"` counts the issue
  among those that stay without a twin. A sync config that selects the issue later takes the failure
  up as it was kept: an `F` while the local issue is as it was when the create failed, and a create once the
  issue changed or after a `retry`. The failure is of the local issue and not of a repository, so a sync config
  that creates twins in another repository holds it as well.
- `G`, **a twin that is gone**: a twin that was deleted on GitHub. Empty the `twin` field of the local issue to
  get a new twin, or write another issue into it.
- `H`, **a paired file that is no issue file any more**: a file that has a twin and whose header does not comply
  any more, or an issue in CoDuck with a twin that CoDuck cannot read. Mend the header.
- `T`, **a twin that is named twice**: an issue on GitHub that the `twin` fields of two or more local issues name.
  Change or empty the fields until one local issue names it.

`coduck gh sync run` and `coduck gh sync status` end with 3 while an open item remains.

Some things are reported and are no open item. A text that merged by lines with `text_merge = "auto"`, the default,
is written to each side that holds another text, and the sync run marks it `M` all the same, so that you can read
what the merge made of it. A file under the pattern that is no issue file and has no twin, as a README, is named in
the plan and in the report of every sync run, with what is wrong with it, and skipped; it changes no exit status.

**The folder of open items.** After every sync run the sync writes a folder among its own files,
`gh-sync/open/NAME/` in CoDuck's state folder, and `run` and `status` print its path, in a line `folder: PATH`:
`run` after every sync run that wrote it, also where no open item is left, and `status` once a sync run wrote one.
It is written anew as a whole each time, so it holds what the last sync run left and nothing older; a sync run
that only printed its plan and wrote nothing leaves it as it was. It holds:

- a file `STATUS`, with a line for each open item and for each thing the sync run did: the mark, the local issue,
  its twin and the sync attribute, each after a blank, with a hyphen where there is none. A blocker that GitHub
  refused has a line of its own, as in `status`, which names it after the sync attribute, by its local issue and
  its twin: `F 14-add-y acme/work#43 blocked-by 12-fix-x acme/work#41`. The line of a link that failed names
  the parent that the pair was to get in that place: `F 3-the-height acme/work#43 parent 1-the-list
  acme/work#41`. Besides the six marks
  above, `M` is a text that merged by lines and was written, to both sides or to the one that held another text,
  `>` a sync attribute written to GitHub, `<` one written locally, and `+` an issue created. A text of a file of
  your own that the sync run wrote for a choice is no merge by lines: it shows as its writes, `>` and `<`. An issue
  that a project sync put into its project or took out is a write of `projects`: `>` for the GitHub Project, and
  `<` for the board or the move of a file. A twin that was linked under another or unlinked is a write of
  `parent`, `>`, and a local issue that became a child of another or ceased to be one is `<`. A blocker that a
  twin gained or lost is a write of `blocked-by`, `>`, and one that a local issue gained or lost is `<`. A step of
  the board of a project synced with a parent issue, of `parent` or of `blocked-by`, that sent nothing, since it
  found the twin as it was to leave it, did nothing and has no line, as the report lists it nowhere;
- for each pair with a `C`, a `W` or an `M` on its text, a folder with four files: `local.md`, the local text,
  `github.md`, the text on GitHub, `base.md`, the text of the sync base, and `merged.md`, the merge by lines of the
  two, with the marks of git where they clash. A pair that has no sync base has an empty `base.md`. The folder of an
  issue in CoDuck has its name, and that of a file the name of the file without `.md`, a hyphen and eight
  characters made from its path.

To settle a text with one you make of the two, mend a copy of `merged.md` and give that copy to `take`: the
next sync run writes the folder anew, and what you changed inside it goes with that.

**`coduck gh sync status [-j] NAME`** prints the open items that the last sync run of NAME left, a line each with
since when it waits, then the folder, or that there is none where no sync run wrote one yet, and how each kind
among them is settled. It ends with 3 while there is one, and with 0 otherwise. With `-j` it prints `format`,
`config`, `folder`, which is null where there is none, and `open_items`, each with its `kind` (`conflict`, `waits`,
`failure`, `gone`, `not-issue-file` or `named-twice`), `local`, `github`, `attribute` and `since`. The line of a
post that GitHub refused also names its message, as `message 5be07d21`, which `-j` gives as `message`.

A failure of `blocked-by` is that of one blocker, so `status` lists and counts it for each blocker that failed.
Its line names the blocker after the sync attribute, by its local issue and its twin, and the time is the one at
which that blocker failed. With `-j` each holds `blocker`, with `local` and `github`, and `answer`, the words it
failed with:

```
$ coduck gh sync status work
sync config work: 2 open items
F  14-add-y  acme/work#43  blocked-by  12-fix-x  acme/work#41      since 2026-12-18T09:30:00+00:00
F  14-add-y  acme/work#43  blocked-by  13-read-once  acme/work#42  since 2026-12-18T09:30:00+00:00
```

The pair is one open item all the same, and `coduck gh sync list` and the report of a sync run count it once: a
pair with two blockers that GitHub refused is `2 open items` in `status` and `1 open item` in `list` and in the
report. The plan and the report name the blockers too, in a line for each under that count, and with `-j` in
`blockers` of the one open item:

```
1 open item:
  F 14-add-y acme/work#43 blocked-by 12-fix-x acme/work#41
  F 14-add-y acme/work#43 blocked-by 13-read-once acme/work#42
```

The line of `status` that says how a failure is settled says of this one that it goes once its blocker is taken
out of the local issue or GitHub takes it, with no `retry`. A sync config that took the place of another with
`coduck gh sync new -r OLD` keeps each failure with the time at which it failed, and OLD, which keeps them no
more, lists such a pair in one line that names no blocker.

A failure of `parent` names the parent that the pair was to get, after the sync attribute, by its local issue and
its twin: the local parent that the failure was kept with, as that of a link which GitHub refused or which an issue
outside the pairs stopped. For the link of a parent issue that the sync created it names the issue that the sync
config creates it under, the twin of no local issue, by its address alone. `status`, the file `STATUS`, the plan
and the report of a sync run all name it so, and with `-j` the open item holds it as `other`, with `local` and
`github`, as a failure of a report names the other issue of its relation, `local` null for that issue above. A
failure that was kept with no local parent, as an unlink that GitHub refused once the local issue had left its
parent, names none.

```
$ coduck gh sync status work
sync config work: 1 open item
F  3-the-height  acme/work#43  parent  1-the-list  acme/work#41  since 2026-12-18T09:30:00+00:00
```

**`coduck gh sync diff [-j] ISSUE [ATTRIBUTE]`** prints, for one pair, the local value, the value on GitHub and the
sync base of each sync attribute in which the two differ, or of the one you name. For a text it prints the merge by
lines. It reads the local issue as it is now and its twin as the sync last read it, so it asks GitHub nothing.
With `-j` it prints the values in full, an issue status by its name, as the text does. A label that a sync config
of the store names under `create_with` is no difference: `labels` is listed only where the two issues differ in
another label, and named as ATTRIBUTE it prints both sets as they are. For `parent` it prints
the local issue that the local issue is a child of and the issue that its twin was a sub-issue of when the sync
last read it, by its address. For `blocked-by` it prints the issues that block the local issue and those that
blocked its twin when the sync last read it, each among the issues that the sync config pairs. Where a sync config
syncs `parent` or `blocked-by` and no sync run of it has read it from GitHub for the pair yet, as right after
`coduck gh sync new`, the command is refused in words that say so and that name the sync config whose sync run
reads it. Without ATTRIBUTE it is not refused: it compares what it can, and ends with a line in those same words
for the relations that it could not compare, so that `no sync attribute differs` never stands alone for such a
pair. With `-j` the document then names them in `not_read`, as `["parent", "blocked-by"]`, which it holds only
then.

```
$ coduck gh sync diff 14
14-add-y and acme/work#43: no sync attribute differs
the GitHub sync holds no parent and no blocked-by of both 14-add-y and acme/work#43 yet: the sync config work2 syncs them, and no sync run of it has read them from GitHub for the two; a sync run of work2 reads them, where the two are a pair that it merges
```

**`coduck gh sync take ISSUE ATTRIBUTE SIDE`** settles a conflict or a merged text that waits. SIDE is `local` or
`github` for the value of that side, `merged` for the merge of a text that waits, or the path of a file that holds
the text you made of the two. It records the choice, and the next sync run writes it to both sides. `merged` is
the merge by lines as that sync run makes it, of the two texts as they are then. The text of a file is read when
you type the command, and written as it is, so the file may go after. A choice whose write is refused stays, with
the failure, and so does a choice of `local` for a milestone that the repository lacks, until the repository has
it. A choice that has nothing left to settle by the end of a sync run, as where the two sides came to hold the same
or the pair left the sync sets, is dropped: it never settles a later conflict that you did not see. `take` settles
no failure: where `status` lists an `F` for that sync attribute of the pair and no conflict, `take` is refused in
words that say so, `the pair of ISSUE holds a failure of its ATTRIBUTE, which take does not settle`, and that name
what does: its cause taken away, and `coduck gh sync retry ISSUE` where the next sync run does not try again by
itself. ATTRIBUTE is no `blocked-by`: what blocks an issue is merged blocker by blocker and leaves no conflict.

**`coduck gh sync retry ISSUE [ATTRIBUTE]`** makes the next sync run try again what failed for good for that pair,
or for one sync attribute of it. A choice of `take` for that sync attribute stays, so a choice whose write was
refused is written by that try. A twin that GitHub refused to create is tried again by the next sync run of a sync
config that selects its local issue, and the try waits while no sync config does, as where the only one selects
issues on GitHub alone.

ISSUE names the local issue of the pair: an issue in CoDuck as `coduck issue` names one, in full, by its id or by
its words, in the current state repository; a file by its path, absolute or from the folder you are in; and, for
the pair of a project and its parent issue, `project:` and the project, in full, by its id or by its words, as
`project:4-the-split-view` or `project:4`. A bare id names an issue. Where you
reached that folder through a symbolic link, a path from it is read under the link first, as your shell names the
folder, and then under the folder the link leads to: the pattern of a sync config may name its files with either.
`status` and `diff` only read, and `take` and `retry` only record: none of the four needs gh, and all work while a
sync run goes. `take` and `retry` write the database of the sync, so they wait for a write of another process and
are refused where it does not end, as `retire` and `new` are.

**Settle a conflict, and approve a merged text.** A colleague renamed an issue on GitHub while you renamed it
locally, and both of you edited the text of another, in a sync config with `text_merge = "confirm"`. The sync run
carries everything else, leaves the two open items and ends with 3:

```
$ coduck gh sync status work
sync config work: 2 open items
C  12-fix-x  acme/work#41  title  since 2026-12-18T09:30:00+00:00
W  14-add-y  acme/work#43  text   since 2026-12-18T09:30:00+00:00
folder: /home/ada/.local/state/coduck/gh-sync/open/work
C: a conflict. coduck gh sync diff ISSUE ATTRIBUTE prints both values and the sync base, and coduck gh sync take ISSUE ATTRIBUTE local, or github, takes one of them; for a text, a file of your own can take their place.
W: a merged text that waits. coduck gh sync take ISSUE text merged takes the merge, and local, github or a file of your own takes another text.
$ coduck gh sync diff 12 title
12-fix-x and acme/work#41
title
  local   Fix x and y
  github  Fix x, please
  base    Fix x
$ coduck gh sync take 12 title local
the next sync run writes the local title of 12-fix-x to acme/work#41
```

The merge of the text is in `14-add-y/merged.md` of the folder. Read it, and take it as it is with `coduck gh sync
take 14 text merged`. To change it first, mend a copy and give the copy, by its path from the folder you are in:

```
$ cp /home/ada/.local/state/coduck/gh-sync/open/work/14-add-y/merged.md add-y.md
$ coduck gh sync take 14 text add-y.md
the next sync run writes the text of add-y.md to the text of 14-add-y and of acme/work#43
```

The next sync run writes both choices to both sides, and ends with 0 once nothing else is left.

## A project sync

A project sync pairs the issues of one project with the issues in one GitHub Project, whatever repository each of
those is in. Its local side is the board of one project in CoDuck, or the Markdown files that a pattern matches,
with a folder `archive` for the files that are out of the project. Its side of GitHub can also be one issue, whose
sub-issues are then the board: [A project synced with a parent issue](#a-project-synced-with-a-parent-issue)
describes that mode, and what this section says of a GitHub Project holds there for the sub-issues of the parent
issue, but where that section says otherwise.

The sync of a project with a GitHub Project has not been run against GitHub yet. It is built against GitHub's
published schema for a GitHub Project and tested against a stand-in that follows that schema, so try it first on a
project you can afford to mend by hand.

**The sync config.**

- `[project.github]` names exactly one thing: `project`, `parent`, or a parent issue to create. `project` is the
  GitHub Project, as `orgs/NAME/projects/NUMBER` or `users/NAME/projects/NUMBER`, and with it `create_in`, the
  repository in which a new twin is made, as `OWNER/NAME`. It must name one: GitHub makes no issue without a
  repository, and a GitHub Project names none for new issues. `parent` is the parent issue of the other mode, as
  `OWNER/NAME#N`. A parent issue to create is named by `create_parent_under`, the issue under which it is created,
  as `OWNER/NAME#N`, by `create_parent_in`, the repository in which it is created, as `OWNER/NAME`, or by both:
  without `create_parent_in` it is created in the repository of `create_parent_under`. `create_in` can be left out
  beside them and is then the repository in which the parent issue is created. The first sync run creates that
  issue from the project ([A parent issue that the sync creates](#a-parent-issue-that-the-sync-creates)). Its
  local side is a project in CoDuck, as for `parent`: with `[project.files]` it is refused, with the first of its
  two keys. A side that
  names none of the four keys, or `project` or `parent` beside another of them, is refused with the key
  `project.github`, in words that list the keys it names.
- `[project.coduck]` holds `project`, the project in CoDuck, by its full name.
- `[project.files]` holds `glob` and `create_in`, as a product sync for files has them, and `archive`, the folder
  to which the sync moves a file whose twin is taken out of the GitHub Project. A path that `create_in` makes
  matches `glob` and does not lie in `archive`.

The smallest project sync, for a project in CoDuck:

```toml
format = 1

[project.coduck]
project = "12-parser-rewrite"

[project.github]
project = "orgs/acme/projects/7"
create_in = "acme/work"
```

A project sync for issues in a folder of files:

```toml
format = 1

[project.files]
glob = "~/work/rewrite/*.md"
create_in = "~/work/rewrite/{number}-{slug}.md"
archive = "~/work/rewrite/archive"

[project.github]
project = "users/ada/projects/3"
create_in = "ada/work"
```

**The project names its counterpart.** For a project in CoDuck, what the sync config names on GitHub, the GitHub
Project or the parent issue, is the twin of the project, and the field `twin` of the project's header is the record
of that pairing. Where the field is empty, the first sync run writes it, as one step that the plan prints and the
sync log keeps:

```
$ coduck gh sync plan rewrite
sync config rewrite: 0 issues on GitHub and 0 local issues in its sync sets, 0 pairs
  pair the project  project:12-parser-rewrite  orgs/acme/projects/7
A sync run would create 0 issues on GitHub and 0 issues locally.
```

A sync config that was registered before 1.9.0 gets the field so at its next sync run, and nothing else changes for
it. Where the field names what the sync config names, nothing happens. Where it names anything else, another issue
or another GitHub Project, `coduck gh sync new`, `plan`, `run` and `watch` are refused, in
words that name the project, both names and the two ways out: empty the field with `coduck project unset PROJECT
twin`, so that the sync run writes it, or retire the sync config that is not to sync the project. Where a sync
config of the state repository is registered for what the field names, the refusal ends with the command that
retires that one, `coduck gh sync retire NAME`. `coduck gh sync setup` says in the row of such a project what it is
paired with, and does not take it where you pick it. So a project has one counterpart on GitHub. `coduck gh sync retire`
leaves the field as it is, as it leaves the `twin` of every issue. With a GitHub Project the field is this record
and nothing else: nothing of the project itself is synced.

A version before 1.9.0 registered two project syncs of one project, each with a GitHub Project of its own. From
1.9.0 the first of the two to make a sync run writes its GitHub Project into the field, and the other is refused
from then on. Where you have two such sync configs, say which one stays before either makes a sync run: set the
field with `coduck project set PROJECT twin VALUE` to what that one names, and retire the other.

**Registering one.** Both projects must exist: neither `coduck gh sync new` nor a sync run makes one, and
`coduck gh sync setup` makes only a local project that you ask it for, and the product it is about where CoDuck
holds none, after your yes. Beside what
it checks for every sync config, `new` refuses a project sync where the project in CoDuck is not there or its file
cannot be read; where the answers of GitHub name the scopes of the login of gh and `project` is none of them, which
`gh auth refresh -s project` gives; where gh cannot read the GitHub Project; and where GitHub says that the login may
not change it. The repository of `create_in` is checked as the repository of a product sync is.

**What is in the project.** In CoDuck an issue is in the project where it stands on the board, which is the list
`issues` of the project's file. An issue that is on the board only through an issue it is a part of is not in the
sync set, and gets no twin. A file is in the project where the pattern matches its path and it does not lie in
`archive`, whatever the pattern says, so `archive` can lie under the pattern. On GitHub an issue is in the project
where it is an item of the GitHub Project that is not archived. Pull requests and drafts among the items are left
out, and no plan or report names them.

**The first sync run.** Every issue on the board that passes the filters, so by default every one that is not in
`inbox` or `proposed`, gets a twin in the repository of `create_in`, whatever its product, and that twin is then put
into the GitHub Project by a request of its own. Every issue in the GitHub Project, whatever its repository, gets a
local issue: in CoDuck with the product of the project, on its board, at the end; for files at the path that
`create_in` gives. An issue that has a twin or a local issue already gets no second one: the one it has is put
into the project.

`select` holds for a project sync as for a product sync, for the issues without a counterpart alone. With
`select = "github"` an issue that you put onto the board and that has no twin stays on the board, without one,
and the plan counts it; one that has a twin is a pair, so its twin is put into the GitHub Project, or linked
under the parent issue. With `select = "local"` an item of the GitHub Project, or a sub-issue of the parent
issue, that no local issue names stays as it is and is counted, and the twin of a local issue brings that issue
onto the board. The project and its parent issue are a pair whatever `select` says.

**In and out, from then on.** The sync keeps `projects` equal for its one project: an issue stands on the board
exactly when its twin is an item of the GitHub Project, and a file is out of `archive` exactly when its twin is.

- An issue that you take off the board has its twin taken out of the GitHub Project, and one that you put back has
  it put back. For files, moving a file into `archive` and back out of it does the same.
- A twin that a colleague takes out of the GitHub Project, by archiving or deleting its item, has its issue taken
  off the board, and one that is put back has its issue put back, at the end of the board. For files, the file is
  moved into `archive`, under its own name, and back to the path it had; where the sync does not know that path, to
  the path that `create_in` gives for its twin. Two files of one name, as `a/todo.md` and `b/todo.md` under a
  pattern with a wildcard for a folder, cannot both lie in `archive`: the sync writes over no file, so the move of
  the second is refused and is a failure that stays, an open item, until you give that file another name.
- A pair that the project sync meets for the first time with one of its two issues in the project and the other
  out, as one you made by writing `twin`, is put in on the side that is out.
- Once both are out, the pair is in no sync set of the project sync, and sync runs leave it alone until one of the
  two is put back.
- A pair that was in the project on both sides is kept equal also where the filters leave it out of the sync sets,
  as an issue in `inbox`, which the default filter does not pass: a twin that a colleague takes out of the GitHub
  Project takes such an issue off the board, and an issue that you take off the board has its twin taken out. The
  look reads the twin of such a pair by its number where its lists lack it, and where the twin is gone or cannot be
  read, nothing changes. Nothing is taken on that way: an issue on the board that the filters leave out, and that
  the sync never had in the project, is not put into the GitHub Project.
- A twin that is transferred to another repository stays an item of the GitHub Project, under its new address,
  and GitHub gives it a new id of its own, its node id, so nothing among the items says which issue it was. The
  sync follows it where a look reads the address that the `twin` field names by its number, which GitHub answers
  with the issue where it is now: the twin of an issue on the board, and that of a pair that was in the project
  and is in no sync set, as a proposed issue on the board. The `twin` field then takes the new address, and the
  twin gets no second local issue. The twin of a pair that left the project is read by no look. Where its item
  is restored after the transfer, so that the issue would be put back onto the board, the item reads as an issue
  without a local issue and gets a second one. Once a look does read the old address by its number, as when the
  first local issue comes into a sync set, the two local issues name one twin, which the sync reports as a twin
  that is named twice. That the issue keeps its item when it is transferred is what the sync takes GitHub to do:
  nothing that was seen of it on GitHub is written down here.

A plan shows such a step as `put into`, `take out of` or `move to`, with the project or the path, and a report
lists it under `pushed`, for the GitHub Project, or `pulled`, for the board or the file, with the sync attribute
`projects`. After a yes at the terminal, an issue that was put onto the board or taken off it since the plan was
shown is skipped and named, as an issue that changed is.

A project sync whose `fields` leave `projects` out, or whose `excluded_fields` name it, still pairs the issues of
its two projects and still puts a new twin into the GitHub Project and a new local issue onto the board. It
carries no taking out, and puts no issue in that exists on both sides already.

**What a project sync never does.** It deletes no item: taking a twin out archives its item, which keeps what the
GitHub Project holds about it, and putting it back restores that same item. It changes no other project of either
issue: not another board that holds the local issue, and not another GitHub Project that holds its twin. It moves a
file only into `archive` and back, writes over no file there, and renames none. It closes and deletes no issue when
one leaves the project, and with a GitHub Project it syncs nothing of the project itself: not its title, its brief
or the order of its board. It writes the `twin` field of the project in CoDuck, once.

**What a look costs.** The cost of a look follows the sync set, not the size of the GitHub Project. Every look
asks GitHub for the list of the items of the GitHub Project, a hundred at a request, and sends with it what the
filters of the sync config can select, so that GitHub leaves the other items out:

- the labels of a filter: with `{ all = [...] }` the items that hold each of them, with `{ any = [...] }` those
  that hold one of them;
- open or closed, where every state that `[project.github.filters]` names is one of an open issue, or one of a
  closed issue;
- the assignees of a filter: with `{ any = [...] }` the items that are assigned to one of the logins, with
  `{ all = [...] }` those that are assigned to each;
- the milestones of a filter: the items that are in one of them.

All of it goes in one request for the list. The filter of GitHub is sent in its own names. A label, an assignee and
a milestone of `[sync.filters]` are sent as the name on GitHub that the value mapping gives them, where that is one
name. The look then reads by its number each issue of
the list whose update time is not the one the sync last read it with. So a first look reads one issue for each
item that the filters can pass, and a look after which nothing changed sends the request for the list and reads no
issue. The sync still applies every filter itself: what it sends only keeps GitHub from listing what no filter
passes.

An issue that the sync knows and that the list holds no more is asked about itself, a hundred in one request:
whether it changed, and whether it is an item of the GitHub Project still. That is the twin of a local issue of the
sync set, and an issue that the sync read as an item before and that passed its filters then. So a twin that lost
its label is read once more and stays in the project, and a twin that a colleague took out is known as taken out.
The sync never takes an issue for taken out because a list that was asked with a filter lacks it.

Not sent are an author, the states of `[sync.filters]`, and a label and a milestone whose name holds a double
quote or a comma. GitHub answers a word of a filter that it does not know with an empty list and no error, so the
sync sends only the words that were tried on GitHub: labels, open or closed, assignees and milestones. And which
issue statuses a local state stands for depends on the repository, while the items of a GitHub Project are of any
repository. A sync config whose filters name nothing that is sent, as one with no filter or with an author alone,
reads the whole list of items at every look, and at its first look every
issue of it: on a GitHub Project of 7,575 items that is 76 requests at every look and about 7,600 at the first.

**A product sync and GitHub Projects.** A product sync writes no `projects`. Its GitHub filter can name
`projects`, each as `orgs/NAME/projects/NUMBER` or `users/NAME/projects/NUMBER`, with `{ all = [...] }` or
`{ any = [...] }`: every look then reads the list of the items of each of them, and only the issues of the
repository that are items as the filter asks are in its sync set. `new` refuses such a sync config where gh cannot
read one of those GitHub Projects. The local filter for CoDuck can name `projects` too, the projects in CoDuck
whose boards hold the issue.

**A sync run that was cut off.** Before a sync run puts a twin into the GitHub Project or takes it out, changes a
board or moves a file, it writes into the sync log what it is about to do. The next sync run of the sync config
reads whether the twin is an item, whether the issue stands on the board, or whether the file is still at its old
path, and takes the step only where that is not yet as the log says. Each entry that finishes the step holds the
sync run that wrote it: the report of that sync run lists the step under `pushed` or `pulled`, and names as a
failure a step that got no answer again and so stays open, with which it ends with 1, as for every step that an
earlier sync run left open and that it could not finish. It takes no such step for a local issue that is gone or
whose `twin` field names the twin no more: that step ends as `failed`, which is no failure of that sync run, as a
write that never happened is none. A new twin that was created and not yet put into the GitHub Project is put in
by the next sync run, where the GitHub Project holds no item of it. An item that a colleague archived meanwhile is
left archived, also that of an issue on GitHub whose new local issue was not committed yet: the sync run then takes
the local issue off the board, as for any twin that was taken out. A move that stopped once the file stood at its
new path and before it left the old one is finished, whether the file there is a second name of the file or a copy
of it.

## A project synced with a parent issue

Many teams keep a unit of work on GitHub as one issue with sub-issues: a parent issue, often called an epic, whose
sub-issues are the work. A project in CoDuck is the same thing locally: a title, a brief, and a board of issues. A
project sync whose sync config names a parent issue keeps the two equal: the board is the list of the direct
sub-issues of the parent issue, and the project itself is paired with that issue.

**The sync config.** `[project.github]` holds `parent`, an issue that exists, as `OWNER/NAME#N`, in the place of
`project`, or the keys of a parent issue that the sync creates
([below](#a-parent-issue-that-the-sync-creates)). `create_in` can be left out: a new twin is then made in the repository of the parent issue. The local
side is a project in CoDuck: a sync config with `parent` and `[project.files]` is refused, with the key
`project.github.parent`, since a folder of files has no title, no brief and no state to pair with an issue.

```toml
format = 1

[project.coduck]
project = "4-the-split-view"

[project.github]
parent = "acme/work#128"
```

`coduck gh sync new` refuses such a sync config where gh cannot read the parent issue, where that issue was
deleted, moved to another repository or is a pull request, and where the login of gh may not write issues in its
repository. With `parent`, neither `new` nor a sync run makes a parent issue. A look refuses in the same words
once the parent issue is gone, moved or out of reach.

**The board is the sub-issues.** An issue stands on the board of the project exactly when its twin is a direct
sub-issue of the parent issue, by what [A project sync](#a-project-sync) says of the items of a GitHub Project:

- a sub-issue that has no local issue gets one, with the product of the project, on the board, at its end, and an
  issue on the board that has no twin gets one once the local filter passes it, in the repository of `create_in`,
  which is then linked under the parent issue. With no state in `[project.coduck.filters]`, an issue in `inbox` or
  `proposed` is not taken on, as in every sync config, and the plan has no line for it: `coduck issue new -i
  PROJECT` makes an issue in `proposed`, which gets its twin once you take it on, as with `coduck issue set ISSUE
  state todo`;
- an issue that you put onto the board has its twin linked under the parent issue, and one that you take off has
  it unlinked. The twin stays an issue as it is: nothing is archived, closed or deleted;
- a twin that a colleague links under the parent issue has its issue put onto the board, at its end, and one that
  is unlinked there has its issue taken off. That holds for an issue that the filters leave out too, as a
  sub-issue that arrived in `inbox`: a pair that was in on both sides is kept equal whatever the filters say;
- a pair that the sync meets for the first time with one of its two issues in and the other out is put in on the
  side that is out.

Only direct sub-issues count: a sub-issue of a sub-issue is no issue of the board. A pull request among the
sub-issues is left out, and no plan or report names it. The filters of the sync config apply to the sub-issues as
they apply to the items of a GitHub Project; a filter on `projects` still names GitHub Projects.

**An issue is never taken from another parent.** GitHub gives an issue one parent. Before it links a twin, the
sync asks GitHub for the parent that the twin has now. With none, it links the twin. Where the twin is a sub-issue
of the parent issue already, it writes nothing. And where the twin is a sub-issue of another issue, it stays there:
the step fails for good, in words that name that other parent, as a failure of `projects` of the pair, an open item
`F` that `coduck gh sync status` names at every sync run while the twin has that parent. To mend it, unlink the
twin from the other parent on GitHub, or take the local issue off the board: the next sync run then links the
twin, or drops the failure, and you need no `coduck gh sync retry`. A twin that was moved under a third issue is
tried again too, and fails anew, in the words for that issue. GitHub can be told to take a sub-issue from the
parent it has, and the sync never tells it so. A link that GitHub refuses for another reason, as its limits of a
hundred sub-issues of one issue and of eight levels, is the same failure, with what GitHub answered: it stays while
the twin has no parent, so take the cause away and say `coduck gh sync retry ISSUE`. Before it unlinks a twin the
sync asks for its parent too, and sends the unlink only for a twin that is a sub-issue of the parent issue: one
that has no parent by then, or that a colleague moved under another issue, is left where it is, and the step is
done.

The sync learns that a twin was freed with the requests it sends anyway. A twin of an issue on the board that is
no sub-issue of the parent issue is read by its number at every look, with the tag of its last answer; GitHub's
answer for an issue names its parent, and on GitHub a link under a parent and an unlink were each seen to give the
issue a new tag, the answer after the unlink naming no parent any more. So an
answer of not modified, which costs nothing, says that the twin has the parent it had, and a new answer says which
one it has now. The sync keeps that parent with the tag. The twin of a failure is read with its tag only while the
sync holds the parent of the very read that the tag is of, and once with no tag where it does not, a read that
counts as one request against the limit: after another sync config of the same store read the twin, and at the
first sync run after a failure where the sync had not read the parent before. A failure that CoDuck 1.9.0 kept
names no parent, and 1.9.0 kept no parent beside it: the first sync run of this version reads its twin with no tag
and tries the step again, once. It links a twin that was freed, also one that you unlinked while 1.9.0 ran, and a
twin that has a parent fails anew, from then on as a failure that names that parent.

A step that found the twin as it was to leave it wrote nothing, so the report lists it under no heading, neither
as `pushed` nor anywhere else, in its lines and with `-j` alike: a link whose twin was a sub-issue of the parent
issue already, and an unlink whose twin was no sub-issue of it any more. The sync base moves as after a write, and
`coduck gh sync log` says what the step found, as `the twin was no sub-issue of the parent issue any more but one
of acme/work#131, so nothing was sent`. That holds for a step whose own requests cannot have made it so. A step
whose link or unlink got no answer, in this sync run or in one that stopped, is tried again, and where it then
finds the twin as it was to leave it, GitHub may have taken its first request: the report lists that step as
`pushed`, and its entry says nothing more.

**The project and the parent issue are a pair.** The sync merges them as it merges every pair: with a sync base
for each sync attribute, a change of one side written to the other, a change of both a conflict that waits for
you, and every write in the sync log.

- Its sync attributes are `title`, `text` and `state`, each only where the sync config syncs that sync attribute
  (`fields`, `excluded_fields`). The title is the title of the project and of the issue. The text is the brief of
  the project, the text below its title, and the text of the issue; `text_merge` holds for it. The state is `open`
  or `closed`: a parent issue that is closed, whatever the reason and whatever its issue status, closes the
  project, and one that is open opens it. Written to GitHub, `closed` closes the issue as completed and `open`
  reopens it; no issue status is set, and the rows of `sync.value_mappings.state` and the built-in table of states
  take no part. Where the repository has issue statuses, GitHub itself then gives the issue one that fits: Done
  for an issue that the sync closed, and Backlog for one that it reopened.
- The labels, the assignees, the milestone and the comments of the parent issue are not synced, and the project
  has no mirrored thread.
- The filters and `since` of the sync config do not apply to this pair: it is always in the sync. It is never
  created, never dropped while the project names the issue, and never put in or taken out, and it counts as no
  issue: the sizes of the sync sets that a plan prints are those of the issues. The number of pairs in that line
  holds this pair with the pairs of issues, so a project sync with a parent issue and an empty board says `0 issues
  on GitHub and 0 local issues in its sync sets, 1 pair`.
- The parent issue is taken by the project, for every sync config of the state repository, from the moment the
  sync config is registered: a product sync of its repository, and a project sync that finds it among the
  sub-issues of its own parent issue, as with an epic inside an epic, counts it in no sync set and gives it no
  local issue. A failure of this pair, and what you asked to try again for it, are left to the sync config that
  pairs the project. Once that sync config is retired and you emptied the `twin` of the project, the issue is an
  issue as any other again: the next sync run of any sync config of the state repository drops the pair.
- The first sync run has no sync base, as for a pair you made by writing `twin`: what is equal on both sides
  becomes the sync base, and what differs is a conflict to settle, with nothing overwritten.
- The pair is known by the local key `project:` and the full name of the project, as `project:4-the-split-view`,
  apart from every issue, since an issue and a project may share an id. `plan`, `run`, `status` and `log` print
  it so, and `diff`, `take` and `retry` take it, or `project:` and the id or the words of the project, where they
  take ISSUE.
- A local issue whose `twin` names the parent issue names the twin of the project: the two are an open item `T`
  each, as two local issues that name one twin are.

```
$ coduck gh sync status epic
sync config epic: 1 open item
C  project:4-the-split-view  acme/work#128  title  since 2026-12-20T09:30:00+00:00
folder: /home/ada/.local/state/coduck/gh-sync/open/epic
C: a conflict. coduck gh sync diff ISSUE ATTRIBUTE prints both values and the sync base, and coduck gh sync take ISSUE ATTRIBUTE local, or github, takes one of them; for a text, a file of your own can take their place.
$ coduck gh sync take project:4 title github
the next sync run writes the title of acme/work#128 to project:4-the-split-view
```

**What is not synced.** Sub-issues below the first level and the order of the sub-issues; and what blocks an
issue, unless `relations` names `blocked-by` ([What blocks an issue](#what-blocks-an-issue)).
With `parent` the sync creates no parent issue: the sync config names one that exists. With `relations =
["children"]` an issue
on the board stays a direct sub-issue of the parent issue all the same, whatever it is a child of locally
([The children of an issue](#the-children-of-an-issue)).

**What a look costs.** While nothing changes on GitHub, a look sends two reads, after the request for the login that
every command of the sync starts with: the parent issue by its number, and the list of its sub-issues, a hundred at a
request. Each carries the tag of its last answer, and GitHub answers each as not modified, which costs nothing
against the limit of requests. A sync config that syncs the children of an issue also asks, at every look, for the
parent of each twin of its pairs, a request that counts ([The children of an issue](#the-children-of-an-issue)),
and one that syncs `blocked-by` for the issues that block each, in that request or in one of its kind
([What blocks an issue](#what-blocks-an-issue)). On
GitHub the tag of that list was seen to move with every change of the list and of an issue in it: a sub-issue added
or taken out, a title, a label, a comment. The list holds each sub-issue as a whole issue, so a look that finds the
tag moved reads the list anew and no issue by its number. The tag of the parent issue was seen to move as well,
some seconds after a sub-issue was linked under it, while its update time stays; whether it moves after a
sub-issue is unlinked from it was not seen. After a parent issue was itself unlinked from the issue above it, its
tag and the tag of the list of its sub-issues were both seen to move: the next sync run read both anew, and the one
after it got both as not modified. Where a tag moved, the next sync run reads the parent issue anew, a request that
counts, and keeps the
new tag. A plan keeps no tag, so each plan before that sync run reads the parent issue anew too. The list takes
no filter, so nothing of the filters is
sent, and the sync applies them to what the list holds. A twin that the list lacks is read by its number: that of a
local issue of the sync set, and that of an issue which was on the board with its twin linked and which the filters
leave out, so that an unlink on GitHub is seen for it too. GitHub takes a hundred sub-issues of one issue at most,
and the sync keeps no tag of a list whose first page is full: a parent issue with a hundred sub-issues has its list
read anew at every look, which is one request that counts. A list of GitHub shows a write only some seconds later, so
a sync run takes what it linked or unlinked itself as done, whatever the list of its next look says, and so does a
sync run that starts within 15 seconds of that write, but not for a write that the database holds with a time ahead
of the clock. What the database holds for a parent issue, the sub-issues as last listed, those writes and the parents
of the twins beside the list, is read as nothing where it is in another form than this version writes, as a later
version may leave it: the list is then read anew, and the next sync run keeps it in the form of this version. Each of
these requests was tried on GitHub by itself; a whole sync run with a parent issue was made against the stand-in for
GitHub alone, so try it first on an issue you can afford to mend by hand.

## A parent issue that the sync creates

Where the unit of work starts as a project in CoDuck, there is no issue on GitHub to name as its parent issue yet.
A project sync can then name one that the sync creates from the project, and from then on it is a project synced
with a parent issue, by everything the section above says.

**The sync config.** `[project.github]` holds, in the place of `parent`, `create_parent_under`, the issue under
which the new one is created, as `OWNER/NAME#N`; or `create_parent_in`, the repository for one that is created
under no issue, as `OWNER/NAME`; or both, for an issue of one repository under an issue of another. Without
`create_parent_in` the new issue is created in the repository of `create_parent_under`. `create_in` can be left
out and is then the repository of the new issue. The local side is a project in CoDuck.

```toml
format = 1

[project.coduck]
project = "4-the-split-view"

[project.github]
create_parent_under = "acme/work#40"
```

**The parent issue is the issue that the project names.** The file names no issue, so the parent issue of such a
sync config is the one that the `twin` field of its project names. While that field is empty, the sync has the
issue still to create. Once it names an issue, that issue is the parent issue, whoever wrote the field: a field
that you set by hand names the parent issue too, and then nothing is created and nothing is linked, since who
names the issue by hand hangs it by hand. A field that names a GitHub Project names no issue, and refuses `new`,
a plan and a sync run of the sync config, in the words of a project that names another thing than its sync
config. Once a sync run paired the project with an issue, those words name that issue and the command that writes
it into the field again, `coduck project set PROJECT twin ADDRESS`. Do not empty the field then: a field that you
empty has the next sync run create a new parent issue, whether the issue that it named is still there or not.

**The first plan and the first sync run.** While the field is empty, the plan holds the create of the parent
issue, as the first of its creates, then its link, and then the creates of the board:

```
$ coduck gh sync new epic epic.toml
registered sync config epic: project 4-the-split-view in default with a new issue in acme/work under acme/work#40
sync config epic: 0 issues on GitHub and 2 local issues in its sync sets, 0 pairs
  create on GitHub  project:4-the-split-view  in acme/work
  link under acme/work#40  project:4-the-split-view
  create on GitHub  12-fold-accents  in acme/work
  create on GitHub  13-sort-by-date  in acme/work
A sync run would create 3 issues on GitHub and 0 issues locally.
It would change 1 relation on GitHub and 0 relations locally.
To look at them first:
  on this machine  http://localhost:8090/issues?q=no%3Atwin+project%3A4-the-split-view+-state%3Ainbox%2Cproposed&state=all
```

The last lines count the parent issue among the issues created on GitHub and the link as one relation changed
there. The plan holds no step that pairs the project: the create writes the field. One round of a sync run makes
all of it, in that order:

- the parent issue is created as every twin is: with the title of the project, its brief as the text where the
  sync config syncs `text`, the labels of `create_with` under `[project.github]` and no other label, no assignee,
  and open, as GitHub makes every issue. The `twin` field of
  the project is then written, by a commit `set twin of project NAME to ADDRESS`, and the pair of the project is
  kept with its sync base. The create is one of the creates of an hour, and a watch makes neither it nor its link
  before a sync run was agreed to;
- the issue of a closed project is closed as completed by a write of its own in that sync run, where the sync
  config syncs `state`, and the report lists that write as `pushed`. A project with an empty brief gets an issue
  with an empty text;
- the new issue is linked under the issue of `create_parent_under`, a step of its own, which the report lists as
  `pushed`, with the sync attribute `parent`;
- each twin of the board that the sync run creates next is linked under the new parent issue. An issue of the
  board that had a twin already gets no step in that plan: the next round, or the next sync run, links its twin,
  as a pair that the sync meets with one issue in and the other out is put in on the side that is out.

```
$ coduck gh sync run -y epic
sync run 12 of epic
  created on GitHub  project:4-the-split-view  acme/work#57  in acme/work
  created on GitHub  12-fold-accents  acme/work#58  in acme/work
  created on GitHub  13-sort-by-date  acme/work#59  in acme/work
  pushed             12-fold-accents  acme/work#58  state: Backlog to Todo
  pushed             13-sort-by-date  acme/work#59  state: Backlog to Todo
  pushed             project:4-the-split-view  acme/work#57  parent: none to acme/work#40
folder: /home/ada/.local/state/coduck/gh-sync/open/epic
Nothing is left.
```

Where the plan holds edits of the pairs cache, as a pair it takes or drops, they stand before the creates, as in
every plan. Where no create is allowed in that hour, the parent issue and the twins of the board are all left for
a later sync run: the board gets no twin before the parent issue is there.

The labels of `create_with` under `[project.github]` go to the parent issue as to every twin. For
`create_with = { labels = ["Epic"] }`, a plan that creates the parent issue alone says so in its line
`Each issue created on GitHub gets the label Epic.`, and the labels are out of the merge: one that you take off
the parent issue stays off. The parent issue is created whatever `select` says, since `select` is about the
issues of the board that have no counterpart: with `select = "github"` an issue that you put onto the board stays
without a twin, and the plan counts it, and with `select = "local"` a sub-issue that someone adds under the new
parent issue on GitHub stays without a local issue, and the plan counts it.

**The link is made once.** Before it links, the sync reads the issue to link under by its number and asks GitHub
for the parent that the new issue has: with none it links, and where the issue is under the named issue already
it writes nothing, which `coduck gh sync log` says. Once the link is made, the sync never makes it again: a
parent issue that you unlink later, or move under another issue, stays where you put it, and so does one that
the sync did not create. After such an unlink GitHub was seen to move the tag of the parent issue and the tag of
the list of its sub-issues, so the next sync run reads both anew, and writes nothing.

A link that GitHub refuses, as for its limit of a hundred sub-issues of one issue, leaves the created issue as
the parent issue: the `twin` field stays written and the board is synced under it. The step failed with what
GitHub answered, and it is a failure of `parent` of the pair of the project, an open item `F` with which a sync
run ends with 3, and which names the issue that the parent issue is to be linked under after the sync attribute.
It stays, with nothing sent for it, until you say `coduck gh sync retry project:NAME parent`: the
next sync run then takes the link again, and finds it made where you made it by hand meanwhile. So does a link
whose issue to link under was deleted or moved to another repository since the sync config was registered: the
step fails in words that say so, as `the issue acme/work#40, under which the parent issue is created, is gone:
GitHub answered 410, the issue was deleted`, and no link is sent.

```
$ coduck gh sync status epic
sync config epic: 1 open item
F  project:4-the-split-view  acme/work#57  parent  acme/work#40  since 2026-12-22T09:30:00+00:00
folder: /home/ada/.local/state/coduck/gh-sync/open/epic
F: a failure that stays. Take its cause away: the link of a twin that is a sub-issue of another issue is then tried again by itself, while the link of a parent issue that the sync created waits for coduck gh sync retry project:NAME parent, and a failure of blocked-by goes once its blocker is taken out of the local issue or GitHub takes it, which coduck gh sync retry ISSUE blocked-by has the next sync run ask again. For every other failure coduck gh sync retry ISSUE makes the next sync run try again.
$ coduck gh sync retry project:4 parent
the next sync run tries again what failed for project:4-the-split-view: parent
```

The sync never takes an issue from another parent, so a new parent issue that you linked under another issue
before the sync made its link is not linked: the step fails in words that name that issue and the ways out, and
that failure stays until `retry` as well. Unlink the issue there, or register a sync config in the place of this
one that names that issue under `create_parent_under`, and after either say `coduck gh sync retry project:NAME
parent`: the next sync run then makes the link, or finds it made. A sync config in its place that names no issue
to create under, `create_parent_in` alone, ends the failure by itself. The sync makes no check of a link across
two repositories or two owners, and of GitHub's limit of eight levels of sub-issues: where GitHub refuses such a
link, it is this failure.

**Nothing is created twice.** The create goes through the sync log as every create does. A create that got no
answer is in doubt: the sync run makes no link, creates no twin of the board and makes no further round, and the
next sync run looks the issue up among the issues that the login of gh created in that repository since, by the
title of the project, before it creates anything. A create that GitHub answered, and whose `twin` field or pair
was not written when the sync run stopped, is finished from its step. A link that got no answer is ended by
asking for the parent of the issue, and is taken again where it was not made.

**Beside other sync configs.** Once the `twin` field names the new issue, that issue is taken by the project for
every other sync config of the state repository, as every parent issue is: a product sync of its repository
gives it no local issue. Between GitHub's answer and the write of the field, the open step of the create holds
the issue back from them. Of two sync configs that create the parent issue of one project, the first to run
creates it, and the other takes that issue as its parent issue and creates and links nothing.

**Registering it.** `coduck gh sync new` creates nothing. While the `twin` field of the project is empty, it reads
the issue of `create_parent_under` by its number and refuses a sync config whose issue is not there, was deleted,
moved to another repository or is a pull request, in words that name it as the issue under which the parent
issue is created, and one whose issue holds a hundred sub-issues already, the most GitHub takes: `acme/work#40
holds 100 sub-issues, the most GitHub takes, so no issue can be linked under it`. The login of gh may write issues
in the repository of the new issue, in `create_in` and in that of the issue to create it under, and a public one
among them needs `-y`. Where the field names an issue, `new` checks that issue as a parent issue, and the line of
the registration names it. With `-r OLD`:

- a sync config that creates its parent issue takes the place of one with `parent`: the field names the issue,
  so the new one takes it, creates nothing and links nothing;
- back, a sync config with `parent` is taken where it names the issue of the field, and refused where it names
  another;
- between two that create, the new one is handed what the old one kept of the link, with its failure: a link
  that was not made is made, once you say `retry` where it had failed, under the issue that the new one names,
  and where the new one names no issue to create under, the failure is over.

The line of the registration names the side of GitHub as `a new issue in acme/work under acme/work#40` while the
`twin` field of the project is empty, and as the issue that the field names where it names one. `coduck gh sync
list` reads no state repository: it names the issue that a sync run last paired the project with, and until one
did it says `the issue that its project names, or else a new issue in acme/work under acme/work#40`.

**A parent issue that is gone or moved.** A parent issue that was deleted or moved to another repository refuses
the look, as for every project synced with a parent issue, and the sync creates no second one by itself. The
words give the way out. For one that is gone: `coduck project unset PROJECT twin`, after which the next sync run
creates a new parent issue, links it as the first one was linked, and then asks GitHub to link each twin of the
board under it, as it puts in every twin that is no sub-issue of the parent issue. What GitHub does with the
sub-issues of an issue that was deleted was not seen: where it refuses such a link, that is a failure of
`projects` of the issue, which `coduck gh sync status` lists. For one that moved: `coduck project set PROJECT twin
ADDRESS`, with the address it has now.

A sync run that creates a parent issue under an issue of the same repository, with its board, was made against
GitHub. A link under an issue of another repository or of another owner, and a parent issue in a public repository,
were not tried there, so try those first on a project and a repository you can afford to mend by hand.

## The children of an issue

An issue in CoDuck that falls into parts has children, and an issue on GitHub has sub-issues. A sync config can
keep the two equal for its pairs: where a local issue is a child of another and both have a twin, the twin of the
child is a sub-issue of the twin of the parent, and the other way round. It is off unless the sync config turns it
on, with `relations` under `[sync]`:

```toml
[sync]
relations = ["children"]
```

A sync config that does not name it syncs no relation, so one that exists does not start linking issues on GitHub
because CoDuck was upgraded. To turn it on for a sync config that exists, register its file with `relations` under a
new name in its place, `coduck gh sync new -r OLD NAME FILE`. OLD kept nothing of the children, so the first sync run
of NAME merges each relation for the first time, as below: a relation that only one side holds is then made on the
other. Where OLD synced the children too, NAME goes on from the sync base and the failures of `parent` that OLD kept
for each pair, so that a relation which one side removed while OLD synced it is removed on the other and does not
come back. `children` is one of the two relations this version takes, beside `blocked-by`
([What blocks an issue](#what-blocks-an-issue)), the format of a sync config stays 1, and the local side
is a product or a project in CoDuck: with a folder of files `relations` is refused, since nothing says which file is
a part of which. `relations` is no sync attribute, so `fields` and `excluded_fields` do not name it.

**What is synced.** For each pair, which issue it is a part of: the sync attribute `parent` of the pair of the
child.

- Locally the parent is the issue whose `children` name the local issue, among the local issues that the sync
  config pairs. On GitHub it is the issue that the twin is a sub-issue of, where that issue is the twin of a pair
  of the sync config. The two are equal where the one is the local issue of the pair whose twin is the other, or
  where neither side holds such a parent.
- A child that is added to an issue on one side is added on the other: the twin is linked under the twin of the
  parent, or the local issue is added at the end of the children of the local parent. A child that is removed on
  one side is removed on the other, and one that is moved from one parent to another, both of them pairs, is
  moved: on GitHub by an unlink and a link, locally out of the one list of children and into the other.
- The first sync run with `relations` finds pairs with no sync base of it. Where both sides say the same, that is
  the sync base. Where one side holds a parent and the other none, the relation is made on the side that lacks
  it. Where the two hold different parents, it is a conflict.
- A relation that both sides changed, to two different parents, is a conflict too. It waits as an open item of
  `parent`: `coduck gh sync diff ISSUE parent` prints the local parent, the parent on GitHub and the sync base, and
  `coduck gh sync take ISSUE parent local`, or `github`, settles it.
- A parent can leave the pairs while its child stays one: it left the sync sets, as one that lost the label of a
  filter, or its twin could not be read. That is no change of the relation. While the local issue is still a child
  of that parent, or the twin still a sub-issue of its twin, the sync base of the child stays, and nothing is
  written that names that parent: what the other side changed meanwhile is carried once the parent is a pair
  again, so a sub-issue that a colleague unlinked then leaves the children of the local parent, and is not linked
  again. What a side came to hold among the pairs meanwhile is merged as at a first sync run: a twin that was moved
  under the twin of a pair makes the local issue a child of that pair as well. A local issue that you move to
  another parent meanwhile is not moved on GitHub while the old parent is away, since nothing is written that names
  it: the link under the new parent is a failure, as for any twin under an issue outside the pairs (below). Once
  the old parent is a pair again that failure goes, and the next sync run moves the twin, with an unlink and a
  link. A parent that was deleted locally, or that names another twin by now, is that parent no more: its children
  are merged as with no sync base, so the new local issue that its twin gets has the sub-issues of that twin as its
  children.

```
$ coduck gh sync diff 14 parent
14-add-y and acme/work#43
parent
  local   12-fix-x
  github  acme/work#40
  base    none: the pair has no sync base for it
$ coduck gh sync take 14 parent github
the next sync run writes the parent of acme/work#43 to 14-add-y
```

**What is not synced.**

- **A relation whose other end is no pair of the sync config.** A relation never brings an issue into a sync
  set. A child of a local issue that the sync config does not pair stays a child locally, and that issue gets no
  twin for it; a twin that is a sub-issue of an issue which is no twin of a pair stays where it is, and that issue
  gets no local issue for it. In a project sync the pairs are the issues on the board, so a child of a board issue
  that does not stand on the board itself is not reached.
- **The board of a project synced with a parent issue.** An issue on the board is a direct sub-issue of the
  parent issue, and stays one: where it is locally also a child of another board issue, its twin is not linked
  under the twin of that issue, and the local relation stays local. That holds for an issue that the sync run
  itself puts onto the board, since its twin became a sub-issue of the parent issue, and for every sync config of
  the state repository: a product sync that syncs the children leaves the twin of a board issue under the parent
  issue too, and names the local relation as left alone. For such an issue two different parents are no conflict
  to settle, since GitHub's side holds: no open item is left, and the local relation is left alone and named. An
  issue that you take off the board has its twin unlinked from the parent issue, and that twin is not linked under
  the twin of its local parent by the project sync, whose pair it is no more.
  A twin that a colleague moved on GitHub from the parent issue under the twin of another board issue leaves the
  board, as every twin that is no direct sub-issue any more does, and its local issue becomes a child of that
  issue, unless it is a child of another board issue locally, which is left alone and named. The issue is then on
  no board, so it is outside the sync sets of that project sync, and its pair is synced no more by it until it
  stands on the board again.
- **The order of the children**, on either side. A child that arrives is added at the end.

**One parent on GitHub, several in CoDuck.** GitHub gives an issue one parent, and an issue in CoDuck can be a child
of several. The sync then merges the relation with one of the local parents: the one whose twin is the parent on
GitHub, or else the one that the sync base holds, or else the first of them by the order of names. So a change that
GitHub alone made is read as one, whatever the names of the parents are and whichever issue became a pair since. The
other local relations stay as they are, on the local side alone, while the twin has a parent: once a colleague
unlinks the twin on GitHub, the local issue leaves the children of the parent that was merged, and the next round
links the twin under the twin of a local parent that is left. The twin is free once it was unlinked on GitHub for
each local parent, or once you took the local issue out of their children. Every report names them, in lines `parent
left local CHILD TWIN PARENT` and with `-j` in `local_parents`, each with `local`, `github` and `parent`, so that
nobody takes them for synced; so is the local relation of an issue on the board of a project synced with a parent
issue. They are no open item and no failure, and change no exit status.

**An issue is never taken from another parent.** Before it links or unlinks a twin, the sync run asks GitHub
which parent the twin has now.

- A link is sent only for a twin that has no parent. Where the twin is under the wanted parent already, nothing is
  sent, and the step is in no list of the report. Where it is a sub-issue of another issue, as one outside the
  pairs, it stays there: the link is a failure of `parent` of that pair, in words that name that issue, `its
  twin is a sub-issue of OTHER on GitHub, which gives an issue one parent, and the GitHub sync never takes an issue
  from another parent: unlink it from OTHER there, or take CHILD out of the children of PARENT`. The look reads
  that parent already, so `plan` shows no link for such a pair: it names it among the open items that a sync run
  would leave, with the local parent and its twin after the sync attribute and with those words, and a sync run
  records the failure and sends no request for the link. Only a twin
  that came under another issue between the look and the step is found there by the step itself. The failure stays
  only while the twin has that parent and the local issue that local parent: once the twin is freed, the next sync
  run links it, with no `retry`, and once the local relation is removed nothing is left to link. It also goes once
  the issue that the twin is under is the twin of a pair, as one that came into the sync sets: the relation of the
  twin to it is then one that the sync merges. Where the sync base of the pair holds that parent, as one that left
  the pairs for a while, the next sync run moves the twin to the parent that you gave the local issue; else the two
  sides hold different parents, a conflict that `coduck gh sync take ISSUE parent local`, or `github`, settles.
- An unlink is sent only for a twin that is under the parent which the look read it under: the one that the sync
  base holds, which the sync linked it under or last saw it under, unless you took `local` for a conflict, after
  which it is the parent that the twin has on GitHub. Where the twin has no parent by the time of the step, as one
  that a colleague unlinked since the look, it is as the step was to leave it: nothing is sent, the step is done,
  and it is in no list of the report; a move then goes on with its link under the new parent. Where the twin has
  another parent by then, GitHub changed since the look: nothing is sent, the step fails with no failure kept, and
  the next sync run merges the relation anew.
- No request ever asks GitHub to replace a parent.
- What GitHub itself refuses is a failure with GitHub's words, which stays until the local relation changes or
  you say `coduck gh sync retry ISSUE parent`: a link that would close a loop, and what its documentation names as
  limits, a hundred sub-issues of one issue and eight levels. A loop among the local issues is carried to GitHub
  link by link until GitHub refuses the link that would close it; the Problems page of CoDuck lists the loops among
  your issues, and `coduck issue show` marks one with `(loop)`.

**When the steps are taken.** In a plan they are `unlink` and `link`, for the twin, and `remove-child` and
`add-child`, for the local issue, each with the sync attribute `parent` and the parent it unlinks from or links
under. They stand after the creates, after the writes of every pair and after the steps of a project, so that both
twins exist and stand where the board puts them. A move is two steps, and a sync run that stopped between them, or
at the first, is carried on by the next one: it finds the relation taken away on the side that was written, and
makes it on the other parent. A local issue and its child that both get their twin in one sync
run are linked in its next round, which `run -y` and `watch` make; `run` at a terminal makes one round, and the
next sync run links them.

**What a look costs.** Linking and unlinking move no update time on GitHub, so no list of a look shows a changed
relation. A look of a sync config that syncs the children therefore asks GitHub for the parent of each twin of its
pairs, by their ids, a hundred twins in one request, at every look. The sync takes its own link or unlink as made,
whatever GitHub answers: in the sync run that made it, and for 15 seconds in every later look. The request was
tried on GitHub by itself, where it counted one point for a hundred issues, and sync runs that sync the children
were tried against a repository on GitHub, for a product sync and for a project synced with a parent issue. A
project sync with a GitHub Project that syncs the children ran against the stand-in for GitHub alone.

## What blocks an issue

An issue in CoDuck can name the issues that block it, in its field `blocked-by`, and GitHub lets an issue be blocked
by others. A sync config keeps the two equal for its pairs where its `relations` name `blocked-by`:

```toml
[sync]
relations = ["blocked-by"]
```

It is named beside `children` or without it, as `relations = ["children", "blocked-by"]`, and each of the two is
synced without the other. A sync config that does not name it syncs nothing of what blocks an issue and asks GitHub
nothing of it, so one that exists does not start writing blockers because CoDuck was upgraded. To turn it on for a
sync config that exists, register its file with `blocked-by` among its `relations` under a new name in its place,
`coduck gh sync new -r OLD NAME FILE`. Where OLD synced `blocked-by` too, NAME goes on from the sync base and the
failures of `blocked-by` that OLD kept for each pair, so that a blocker which one side removed while OLD synced it
is removed on the other and does not come back; after an OLD that did not, the first sync run of NAME merges each
set for the first time, as below. The local side is a product or a project in CoDuck: with a folder of files
`relations` is refused, as for the children. `relations` is no sync attribute, so `fields` and `excluded_fields` do
not name it.

**What is synced.** For each pair, the set of issues that block it, among the issues that the sync config pairs:
the sync attribute `blocked-by` of the pair.

- Locally the set holds the issues that the field `blocked-by` of the local issue names, and on GitHub the issues
  that block the twin. A blocker on the one side is the same as one on the other where the two are the local issue
  and the twin of one pair.
- The set is merged by its members, as the labels of an issue are. A blocker that is added on one side is added on
  the other, and one that is removed is removed there. A blocker that you added locally and another that a
  colleague added on GitHub since the last sync run both stay. Nothing is a conflict, so nothing waits for `coduck
  gh sync take`, which does not take `blocked-by`.
- The first sync run with `blocked-by` finds pairs with no sync base of it, and makes each side hold what either
  held: a blocker that one side alone holds is added on the other, and nothing is removed.
- The sync base of a pair takes every blocker on which the two sides agree before a step of the pair is taken, and
  each step that is done moves it by its one blocker. So where a step fails or is cut off, a blocker that both
  sides held and that one of them removes later is removed on the other, and does not come back.
- `coduck gh sync diff ISSUE blocked-by` prints the two sets and the sync base: the issues that block the local
  issue now and those that blocked its twin when the GitHub sync last read it, each among the issues that the sync
  config pairs. It sends no request.

```
$ coduck gh sync diff 14 blocked-by
14-add-y and acme/work#43
blocked-by
  local   12-fix-x, 13-read-once
  github  acme/work#40
  base    12-fix-x locally, acme/work#40 on GitHub
```

**What is not synced.** A blocker that is no pair of the sync config, on either side. A local issue that the sync
config does not pair, as one in the inbox or one of another product, stays in the field `blocked-by` and gets no
twin for it; an issue on GitHub that blocks a twin and is the twin of no pair, as one in another repository, goes
on blocking it and gets no local issue. Neither is ever removed: such a blocker is in neither of the two sets, and
a relation never brings an issue into a sync set. In a project sync the pairs are the issues on the board, with a
GitHub Project and with a parent issue alike, so a blocker that does not stand on the board is not reached.

**A blocker that is no pair for a while.** A blocker can leave the pairs and come back, as one that lost the label
of a filter and got it again. While it is no pair, nothing is merged for it, and the sync base keeps it. Once it is
a pair again, what a side changed meanwhile is carried: a blocker that a colleague removed from the twin while it
was no pair is taken out of the local issue, and does not come back from the local side. A blocker whose local
issue is gone, or whose twin field names another twin, leaves the sync base. A twin that was moved to another
repository is the blocker it was, since the sync knows a blocker on GitHub by its id and not by its address. A
twin that was deleted on GitHub is one that GitHub cannot give any more: it is no blocker of that look, so its
local issue goes on blocking the local issues that name it, and nothing is removed for it.

**What GitHub refuses** is a failure of `blocked-by` of that pair, an open item with GitHub's words. GitHub was
seen to refuse a blocker of an issue that the blocker is itself blocked by, two issues that block each other, and
to take a blocker that closes a longer cycle. CoDuck lets both stand among your issues, and the Problems page of
CoDuck lists the loops among them.

- The failure is that of one blocker. It is kept with that blocker, and stays while the local issue is blocked by
  it and the twin is not, whatever else changes of what blocks the pair: no later sync run sends that blocker
  again, and no round of the sync run in which it failed does.
- The other blockers of the pair are merged as ever, and so is every other pair: each blocker is carried by a step
  of its own.
- It goes once you take that blocker out of the local issue, once the twin is blocked by it on GitHub, or once you
  say `coduck gh sync retry ISSUE blocked-by`, which tries every blocker of the pair again that GitHub refused.
  Another change on GitHub does not end it, as where a colleague takes away the blocker that made the cycle
  there: say `retry` then.
- Two blockers of one pair that GitHub refuses are two failures, each with GitHub's answer, and one open item of
  the sync run. The report of that sync run names each blocker in the line of its step that failed, by its local
  issue and its twin, and the sync log in the entry of that step. `coduck gh sync status` and the file `STATUS`
  list the open item once for each of the two, with the blocker, and `status -j` gives GitHub's words for each.
  A plan and the report of a later sync run count the pair once and name the two under that count.
- The failure of a blocker that is no pair any more goes with it; once the blocker is a pair again and the local
  issue still names it, it is sent once more.

**The steps.** In a plan they are `block` and `unblock`, for the twin, and `add-blocker` and `remove-blocker`, for
the local issue, each with the sync attribute `blocked-by` and one blocker. They stand with the steps of the
children: after the creates, the writes of every pair, the steps of a project and those of a parent, and before
the comments. A local issue and its blocker that both get their twin in one sync run are carried in its next
round, which `run -y` and `watch` make; `run` at a terminal makes one round, and the next sync run carries them.

- `block` and `unblock` name the twin and the twin of the blocker by their ids, in one request each, and ask
  GitHub nothing first. The two local steps go through the makers of `coduck issue add ISSUE blocked-by OTHER` and
  `coduck issue remove`, under the name `gh-sync`; a blocker that arrives is added at the end of the field.
- A report lists a `block` and an `unblock` under `pushed` and the two local steps under `pulled`, each with the
  sync attribute `blocked-by` and its blocker: from none for one that was added, and to none for one that was
  removed.
- GitHub refuses a blocker that the issue has already, and answers the removal of one that it does not have as
  done. So a `block` whose answer was lost is sent again, and the refusal that follows is the step done, listed as
  pushed. Where a colleague added that very blocker between the look and the step, the step is done too and is in
  no list of the report: its last entry in the sync log says `the twin was blocked by ADDRESS already, so nothing
  was sent`.
- A sync run that stopped at such a request is carried on by the next one, which reads both sides and adds or
  removes the blocker once.

**What a look costs.** Adding and removing a blocker move no update time on GitHub, so no list of a look shows it.
A look of a sync config that syncs `blocked-by` therefore asks GitHub, at every look, for the issues that block
each twin of its pairs: in the request that asks for the parent of each twin, where the sync config syncs the
children too, and else in one request of that kind, a hundred twins in each. The request names the first fifty
issues that block each twin, and a twin that more issues block is asked about by itself, a hundred of them in a
request. A twin that GitHub cannot give in that request, as one that was deleted, has no answer: what blocks it is
not merged in that look, and it is no blocker in it.

The update time of an issue stays where one of its blockers changes, so no list names the issue as changed. But
GitHub was seen to answer the list of the issues of a repository anew, and not as not modified, after a blocker
changed, since each entry of that list holds a count of what blocks its issue and of what it blocks: a look that
reads that list after such a change costs one request for it.

The sync keeps nothing of the blockers that it wrote itself: GitHub was seen to answer the request of the look with
a blocker right after it was added, and without it right after it was removed.

The request for the twins and the two writes were tried on GitHub by hand, where the request counted one point for
a hundred issues with their parents beside it. Sync runs that sync `blocked-by` were tried against a repository on
GitHub for a product sync, with both relations and with `blocked-by` alone. A project sync that syncs `blocked-by`
and the request for one issue in pages ran against the stand-in for GitHub alone.

## Assignees and milestone

`assignees` and `milestone` are sync attributes as `labels` and `state` are: a sync config syncs them unless its
`fields` leave them out or its `excluded_fields` name them.

**Assignees.** Locally an assignee is a line of text, in the field `assignees` of the header of an issue, and on
GitHub it is a login. The sync carries it as the text it is, in both directions: the local assignee `ada` is the
login `ada`. Two things change that.

- In CoDuck, your own name, the name the page writes under (`coduck.webuser`, else git's `user.name`), stands for a
  login: the one that `username` names under `github` in the sync config, or the login gh runs as where the sync
  config names none. So an issue that is assigned to you in CoDuck is assigned to that login on GitHub, and one
  that is assigned to that login on GitHub is assigned to you in CoDuck. That login, written as a local assignee
  in any case of its letters, is you as well: it reaches the twin as the login, and where the twin holds the
  login, a local issue that names the login or your name holds it already, so nothing is written and nobody is
  named twice. A folder of files has no such name: `username` does nothing there, and an assignee of a file is
  copied as the text it is.
- A row under `sync.value_mappings.assignees` maps another local name to a login:

  ```toml
  [[sync.value_mappings.assignees]]
  local = "Grace Hopper"
  github = "grace"
  ```

  A row that names your own name takes it over: it then stands for the login of that row, and the login it stood
  for has no counterpart any more, so that login written as a local assignee is not sent to the twin. A row that
  names your login for another name takes the login over, on both sides.

The assignees of a pair are merged one at a time: one that either side added is added on the other, and one that
either side took away is taken away there. They go to GitHub as additions and removals, never as a whole list.

Two sync configs of one state repository share its issues. So `coduck gh sync new` refuses a sync config that
syncs assignees where another one of the same state repository does and your name stands for another login there.

**Milestone.** Locally a milestone is one line of text, in the field `milestone`, and on GitHub it is a milestone
of the repository, which the sync knows by its title. The same title means the same on both sides, unless a row
under `sync.value_mappings.milestone` maps a local milestone to another title. A milestone that one side changed
is changed on the other, and one that one side took away is taken away there. No command of CoDuck sets the
milestone of an issue: it is written by hand, in the file, or by the sync.
[Writing a milestone by hand](issue.md#twin-assignees-and-milestone) says where: for an issue in CoDuck in its
file, in a clone of the state repository, and for a folder of files in the header of the file.

**What stays local.** GitHub refuses a whole request that names a login it cannot assign or a milestone the
repository does not have: the issue is not created, and nothing of the update is written. So the sync sends
neither.

- Before it sends a login, the sync asks GitHub whether that login can be assigned to the issues of the repository
  of the twin, once in a sync run for each login. GitHub answers that question exactly in case, though it assigns
  a login written in any case. So where it says no, the sync reads the list of the logins that can be assigned
  there, once in a sync run and only then, and a login that the list holds in another case is sent as the list
  spells it. The local issue keeps its own spelling.
- It reads the milestones of that repository, once in a sync run, and sends a milestone by the number GitHub gave
  it. It creates no milestone.

**What these questions cost.** Each of them is a request that counts against GitHub's limit of requests in an
hour, so the sync keeps what GitHub can take, for each sync config and with the time of the answer: that a login
can be assigned in a repository, and the milestones of a repository. A look within an hour of that answer asks
about no such login and reads no milestones, so a look with nothing changed, as each poll of
`coduck gh sync watch`, sends none of these requests. After the hour the look asks again and keeps the new answer.

- What GitHub cannot take is not kept. Every look asks again about a login that cannot be assigned, and reads the
  milestones again where a local issue holds one that the kept list lacks. So a login that was given access, and
  a milestone that was made on GitHub, are sent by the next sync run, as before.
- A look reads the milestones as well where a filter of the sync config names one, since it asks GitHub for the
  issues by the number of that milestone.
- A sync run sends nothing by a kept answer. Where its plan sends an assignee or a milestone, in a new twin or
  to one that exists, it asks GitHub again first about what it took from the kept answers, and plans by what
  GitHub says now. So a login that lost its access within the hour, and a milestone that was deleted there, stay
  local as any other. `coduck gh sync plan` does not ask again: within that hour its plan can show a write of
  such a login or milestone, which the sync run then does not make.
- A write of an assignee or of a milestone that GitHub refuses all the same fails as any write does, and the
  sync drops what it kept about the assignees or the milestones of that repository, so the next look asks again.
- `coduck gh sync new` and `coduck gh sync setup` always ask, for the plan they show, and keep what they get.

The answers are kept in the database of the sync, which stays in the format that 1.9.0 made: an older version
opens it as before and asks at every look.

A local assignee that GitHub cannot assign, and a local milestone that the repository lacks, is not sent. It
stays in the local issue, the twin is created and written without it, and everything else of the issue is synced
as usual. The sync run that first finds it says so in its report, in a line `stays local`, and with `-j` in
`stays_local`:

```
  stays local        1-fold-accents  acme/work#1  milestone: 2.0
```

It also says so in the sync log, in an entry `stays-local` with the local issue, its twin, the sync attribute and
the values, which `coduck gh sync log` prints. A later sync run says it again only once the value changed:

```
2026-12-18T09:30:05+00:00  run 1  step 4  stays-local  done  1-fold-accents  acme/work#1  milestone: 2.0 stays local
```

It is no open item, and a sync run ends with 0 all the same. Once GitHub can take the value, because the login was
given access or the milestone was created there, the next sync run writes it. A twin in another repository than
the one the sync config names is asked about in its own repository.

Only what the sync would send stays local. A login or a milestone that the twin holds already is read as any
other, so what GitHub does with it arrives: a milestone that is renamed on GitHub gets its new title in the local
issue, one that is deleted there is taken out of the local issue, and an assignee that GitHub took off the twin is
taken off the local issue. And where a colleague gives the twin another milestone while yours stays local, both
sides changed: that is a conflict, which writes nothing, also once the repository has your milestone. You settle it
with `coduck gh sync take ISSUE milestone local`, or `github`; a choice of `local` waits while the repository lacks
your milestone, and is written once it has it.

A pair of which the sync does not know what its two issues last shared is no exception: one you made by writing
`twin` yourself, and every pair on another machine or after the folder of the sync was lost. A milestone that the
repository lacks stays local there too, whatever the twin holds, and is no conflict. Once the repository has it,
the two issues of such a pair hold milestones that differ, which is a conflict, as everything else is in which
they differ.

Should GitHub leave a login out of an addition all the same, the answer holds other assignees than the sync sent:
that step has failed, as any step whose answer differs from what was sent.

**In a filter.** The filters can name `assignees` and `milestone`. The filter of both sides is written with local
values, so there your own name stands for its login, and a local milestone for the title a row maps it to. The
local filter names the values as the local issues hold them, and the GitHub filter logins and titles.

**An assignment can move an issue status.** GitHub's documentation says that GitHub itself moves an issue with no
issue status, or in Backlog, to Todo when a person is assigned to it. The sync does nothing of its own for that:
where GitHub makes such a move, also after an assignee that the sync wrote, it arrives as a change made on GitHub,
and with the built-in table of states an issue in `inbox` then becomes `todo` in the next sync run.

## Watching for changes

`coduck gh sync watch [-j] NAME` runs until it is stopped, and makes a sync run of the sync config NAME whenever
something changed, so that the two sides stay equal without anyone typing `run`. It is for issues in CoDuck alone.

**What starts a sync run.** The watch makes one sync run as it starts, and from then on:

- one for each change of a local issue that the sync config syncs: an issue that its last sync run had in its
  sync set or merged with its twin, or that is in its sync set after the change. A change of any other issue starts
  none, as one of an issue that only another sync config syncs, and one of a local issue without a twin for a
  sync config with `select = "github"`. The watch hears of a change as `coduck watch` does,
  within a quarter of a second of one that CoDuck made and within three seconds of one made by hand;
- for a project sync, one for each change of the board of its project, as when an issue is put onto the board or
  taken off it;
- one at every poll of GitHub: `poll_interval` seconds after its last sync run ended, 300 where the sync config
  names none. What a colleague changes on GitHub arrives then;
- one at once when you settle an open item of one of those issues from another terminal, with `take` or `retry`,
  which only record your choice.

What the sync itself writes starts no sync run. It writes into CoDuck under the name `gh-sync`, and the watch leaves
the changes made under that name out, as `coduck watch` leaves out those of its caller. A comment that the sync
brings in is the one thing it writes under another name, the login of its author: the watch hears it as anyone's
change and makes one more sync run, which finds nothing to write.

**It writes without asking**, and goes round as `run -y` does. **It never makes the first creates** of a sync
config. Until one `coduck gh sync run NAME` was agreed to, at its question or with `-y`, the watch creates no issue
on either side, says so once on standard error, and writes only what needs no create, as the pairs that `twin`
fields make. A sync run that you gave `-y` is that agreement also where its plan held nothing to write; one
without `-y` whose plan held nothing to write asked nothing and is none. A sync run of the watch that held a
create back ends with 3, as one that leaves
creates for a later sync run, so `coduck gh sync show NAME` says that something is left. Once a sync run was agreed
to, also while the watch goes, the watch creates by itself: a twin for a local issue that comes into the sync set,
a local issue for an issue that a colleague opens, and the creates that the limit of an hour left over.

**What it prints.** For each step that a sync run takes, the watch prints one line once the step ended, the line
that `coduck gh sync log` prints for the entry that ended it. For each open item it prints one line when the open
item arises and none while it waits: `open item`, its kind (`conflict`, `waits`, `failure`, `gone`,
`not-issue-file` or `named-twice`), the local issue, the twin and the sync attribute. A sync run that had nothing to
do prints nothing.

```
$ coduck gh sync watch work
2026-12-18T09:41:07+00:00  run 3  step 5  write-github  done  2-sort-by-date  acme/work#2  state: Todo to In progress
2026-12-18T09:52:31+00:00  run 4  step 6  conflict  done  1-fold-accents  acme/work#1  title
open item  conflict  1-fold-accents  acme/work#1  title
2026-12-18T10:03:44+00:00  run 5  step 7  write-github  done  2-sort-by-date  acme/work#2  labels: none to search
2026-12-18T10:03:45+00:00  run 5  step 8  write-local  done  2-sort-by-date  acme/work#2  text: 1 line to 1 line
```

With `-j` it prints each entry of the sync log that its sync runs write, as it is written, one JSON object on a
line: `config`, the sync config, and then the fields of an entry of `log -j`, `at`, `run`, `digest`, `step`,
`step_id`, `local`, `github`, `attribute`, `from`, `to`, `login`, `result` and `answer`. It then prints nothing
else on standard output.

**An open item does not stop the watch.** It prints the open item and goes on with everything else. Settle it from
another terminal while the watch runs, and the watch makes a sync run for your choice at once. A watch that runs out
of sight, as a service, shows its open items in what it prints, in `status`, in `coduck gh sync list`, which
counts them, and to an agent that follows the lines of `watch -j`. There a conflict, a merged text that waits and a
twin that is gone each are an entry of their own, and a failure that stays is a step whose last entry says
`failed`. Not every such step is an open item: a step that an earlier sync run left open, and that the sync run
takes up again, says `failed` as well. A twin that is named twice and a paired issue that is no issue file are in
no entry of the sync log. So an agent that follows `watch -j` reads `coduck gh sync list` to tell whether an open
item waits. CoDuck's page does not show them.

**One sync run at a time.** While another sync run goes on this machine the watch is not refused: it waits for its
turn. It holds the lock only while it makes a sync run, so `coduck gh sync run` works beside a watch, between two
of its sync runs.

**How it ends.** Stop the watch with an interrupt, Ctrl-C at a terminal, which ends it with 130. It ends by itself
with 1, and the reason on standard error, once it can no longer work: gh is no longer on the PATH; gh has no
login for GitHub, which the watch says in the words that name `gh auth login`, as `run` does; GitHub refuses gh the
repository or the GitHub Project of the sync config; the product or the project that the sync config names is
gone; the sync config was retired, also while the watch waited for its turn; or its output was closed, as when the
program that read it is gone. Where the output is closed while a sync run goes, the watch carries that sync run to
its end first. A gh that got no answer from GitHub, as one that is off the network, is no reason to end: the watch
says so in one line on standard error, with what gh said, starts no sync run before its next poll, whatever
changes meanwhile, and goes on then. The same holds where an earlier sync run left
a create without an answer and gh gets no answer when it lists the issues that its login created: the watch waits
for a poll at which the list comes, and its sync run then finishes that create. It ends with 1 only where GitHub
refuses that list.

The watch works on the state repository that was current when it started, whatever `coduck state switch` makes
current later.

**Files.** For a sync config for files `watch` is refused. Run `coduck gh sync run NAME` at an interval, as from a
timer, or from a watcher of the files; `poll_interval` does nothing for files.

## Comments

For issues in CoDuck, the sync keeps one thread of an issue and the comments of its twin as one conversation: the
mirrored thread, which [Comments](comments.md) shows on the page. Its messages are the comments of the twin, and
the comments of the twin are its messages. Every other thread of the issue stays local, so talk among agents never
reaches GitHub. A sync config for CoDuck syncs the comments unless `fields` leaves `comments` out or
`excluded_fields` names them. A file has no threads, so no comments are synced for files: the comments on the twin
of a file stay on GitHub, and a sync config for files that names `comments` in `fields` is refused.

**How a mirrored thread starts.** You start it on the page of an issue that has a twin: with "Mirror this thread"
under the field of a new comment, or with Mirror in the foot of an open thread on the whole issue, which sends that
whole thread. A comment that arrives from the twin starts it where the issue has none. No command starts one, so an
agent cannot. An issue has one mirrored thread.

**What a sync run does**, for each pair that it merges, after everything else:

- It posts every message of the mirrored thread that holds no address of a comment, in the order of the thread,
  one request at a time, under the login of gh. The text goes as it is: the sync puts nothing in front of it,
  whoever wrote the message, so tell an agent to say who it is where that matters. Once GitHub took the post, the
  message holds the address of its comment, and the page no longer says "not synced". GitHub says that a comment
  holds no more than 65536 characters, so CoDuck refuses a longer message where it is written into a mirrored
  thread, by `coduck issue reply` and on the page alike, and Mirror on a thread that holds one; every other thread
  takes a message of any length. On GitHub a comment of 66,040 plain letters was taken and one of 270,044 was
  refused, as `Body is too long (maximum is 65536 characters)`, each seen once: the limit that GitHub holds is not
  the one it names, and CoDuck holds to the one it names.
- It brings in every comment of the twin whose address no message holds, as a message under the GitHub login of
  its author, at the time of the comment. The thread shows its messages by time. A comment that arrives is never
  refused for its length. Its time is written in the form that every other message has, as
  `2026-12-18T06:19:48+00:00`, whatever form GitHub gave it in.
- It follows an edit: where a comment that was made or edited since the comments of the twin were last read holds
  another text than its message, the message takes that text, and the page shows the earlier ones. That is an edit
  on GitHub, and also a text that GitHub keeps otherwise than the sync sent it. A comment that was deleted on
  GitHub keeps its message. A message is not edited locally.

The address that a message holds is what pairs it with its comment, as the `twin` field pairs two issues. It is
kept with the message, in the state repository, and travels with it to every machine. The sync reads the number of
the comment from it, the digits at its end: GitHub keeps that number when it transfers the issue to another
repository, and changes the rest of the address, so the comments of a twin that moved do not arrive a second time.
The database of the sync decides no pairing: nothing is posted twice and nothing arrives twice, also after that
database was lost. A message that holds an address counts as posted for good. After the issue got another twin it
is not posted there again, and the comments of the new twin arrive after it. Where the `twin` field is emptied, the
thread keeps its messages and the sync leaves it alone.

The sync reads the comments of a twin where a look found that the twin changed since its comments were last read,
as a new comment does, and for every twin at the first look. When they were last read is kept for a sync config,
by its sync runs alone: a plan keeps nothing, so every plan of a sync config that made no sync run yet reads the
comments of each twin of its pairs, one request for each. A sync config that took the place of another, `coduck
gh sync new -r OLD NAME FILE`, goes on from what OLD kept, and reads the comments of a twin only where it changed
since a sync run of OLD read them. So an edit of a comment is followed once the update
time of its issue moves. On GitHub an edit of a comment and a deletion of one both moved that time, to the time of
the edit or the deletion, and the list of changed issues, which a look reads, showed the issue 6 to 11 seconds
later: so a sync run made within those seconds does not see the edit, and the next one follows it. The list of an
issue's comments showed a new comment at once, less than a second after it was made. Each was seen on GitHub and
measured once, and is no promise of GitHub. A twin whose comments cannot
be read is an open item of that sync run, which then takes no step on its thread.

**The plan, the report and the log.** `plan` names each step: `post` with the id of the message, `receive` with
the address of the comment, and `edit-message` with both. The report of a sync run holds `posted` and `received`,
each with `local`, `github`, `comment`, the address of the comment, and `message`, the id of the message, and
names each edit of a comment that it took into its message the same way, in `edited`:

```
sync run 4 of client
  posted             1-fold-accents  acme/client-work#1  message 5be07d21 as https://github.com/acme/client-work/issues/1#issuecomment-31
  received           1-fold-accents  acme/client-work#1  https://github.com/acme/client-work/issues/1#issuecomment-30 as message 9c1f0a2e
  edit taken         1-fold-accents  acme/client-work#1  https://github.com/acme/client-work/issues/1#issuecomment-12 into message 41d0c7be
folder: /home/ada/.local/state/coduck/gh-sync/open/client
Nothing is left.
```

The sync log holds a step for each, and never the text of a message: a `post` as `begun`, `answered` with the
address that GitHub gave, and `done`; a `receive` as `begun` and `done`, which names the message; and an
`edit-message` as `begun` and `done`.

**A post that was cut off, and one that fails.** GitHub has no way to make a post safe to repeat. So the first
entry of a post is committed before the request, posts go one at a time, and a post that got no answer is not sent
again by the same sync run: its step stays open. While a post of a thread is open, no sync run takes a step on that
thread, in a later round or a later sync run, whichever sync config began the post: nothing more of it is posted,
and no comment of its twin is brought in, since the post may have made a comment that no message holds the address
of yet. The next sync run of the sync config that began the post, before it plans, waits until the first entry of
the step is 15 seconds old, as for a create in doubt, and reads the comments that its own login wrote on the twin
since the step began. Where one of them has the text of the message and is the comment of no other message, that is
its comment, and its address is written into the message; where none has, the message is posted as usual; and where
the comments cannot be read, the post stays open, and the sync run names it in its report and ends with 1, as for a
create that it cannot look up, once it carried out its plan. So no message is posted twice. The wait stays, though
the list of comments showed a new comment at once the one time that was measured. A comment that was brought in
and whose step was cut off is brought in again, which writes nothing where its message is there, and an edit whose
step was cut off is followed again where its message does not have the text of its comment.

The answer of a post is compared with the text that was sent, as every answer is. Where GitHub keeps another text,
the post is done all the same, since its comment is there and a step that failed would have the message posted
again: the last entry of the step says that GitHub keeps another text, and the message takes that text as an edit
once the comments of the twin are read.

A post that GitHub refuses has failed for good: it is an open item of the kind `failure`, and the sync run ends
with 3. The line of the failure names the message, as `message 5be07d21`, in the report of the sync run, in
`status` and in `log`, and with `-j` the failure of the report and the open item of `status` hold its id as
`message`. The messages behind it in the thread wait, so that the comments keep the order of the thread, while
comments still arrive. `retry` of the issue makes the next sync run post it again. A twin that was transferred
between the look of a sync run and its post is another matter: GitHub answers with where the issue went and makes
no comment, so that step has failed and the sync run ends with 3, but no failure stays, and the next sync run
follows the twin and posts the message there.

## Setting a sync up by questions

`coduck gh sync setup` sets a sync up by a few questions: it builds the sync config from your answers, shows what
would be set up, and after your yes saves it and offers the first sync run. You paste one address on GitHub, say
where it lands in CoDuck, and read one summary. Nothing is written before your yes.

**What you paste says what is synced, and what it becomes in CoDuck.**

- An issue, as `acme/work#128` or the address of its page with whatever a browser added to it, becomes a project in
  CoDuck, and its sub-issues the board of that project. An issue without sub-issues is taken as any other: its
  project starts with an empty board.
- A repository, as `acme/work` or the address of its page, feeds a product: its issues become the issues of that
  product. With `label:NAME` after it, with the page of a label, or with the address of a search of its issues,
  only the issues that carry the label come in; of a search the labels are taken, and `setup` names the other words,
  which it leaves out.
- A GitHub Project, as `orgs/acme/projects/7` or the address of its page, becomes a project in CoDuck too.

Anything else, as a pull request or the page of an organization, gets one line that says what it is, and the prompt
again; a text that is no address, as `hello` or `hello world`, gets the forms that can be pasted. The return key at the
first question starts from this machine instead: `setup` lists the products, the open
projects and a folder of Markdown files, and then asks where on GitHub it goes: an address, or for a project whose
twin field is empty one list, below.

**A project that has no issue on GitHub yet** can get one from the sync. From this machine, for a project whose
twin field is empty, where on GitHub it goes is a list: you paste the address of an issue that is there, its epic,
or of a GitHub Project, or you take the row `to a new issue, which the sync creates from the project`. `setup`
then asks under which issue the new one is created, with the return key for none, and after none in which
repository it is created. An issue above that is closed is taken as an open one is: a warning says, where it is
read, that it is closed and that the new issue is created under it all the same, and line 1 of the summary says
`which is closed` after it. The question for the repository shows as its default the one in which the other sync
configs of the product that the project is about create twins, where they name one, and no default otherwise. The
sync config then names no issue of its own: it holds `create_parent_under`,
`create_parent_in` or both ([A parent issue that the sync creates](#a-parent-issue-that-the-sync-creates)), and
the first sync run creates the issue from the project and the issues of the board under it.

**Where it lands** is one list, which is always shown. For an issue and a GitHub Project it holds a new project
about each product, each open project, and a new project about a new product; for a repository each product, a new
product, and a folder of Markdown files, outside CoDuck, which a GitHub Project can go to as well. The list marks
the row that the return key takes, or names it in the plain form: the product that is synced with the same
repository already, else the only product.
The row of a product that is synced already says with which repository, and the row of a project that is paired
with another thing on GitHub says with what: such a project is not taken when you pick it, in a line that names the
commands that free it, and the list stays. A project whose twin field names the issue already settles it in one
line, without the list, and so does the project of a sync config that syncs the same issue or GitHub Project:
`setup` then goes on as the replacement of that sync config, which is retired after your yes, as `coduck gh sync new
-r` does it. A sync config that creates the issue of a project syncs that project as well: `setup` goes on as its
replacement for the issue that it created, pasted or named by the project, and before its first sync run where you
take the row of a new issue for the same project, so that no two sync configs create one: the warning that says so
comes once you picked that row, before the question for the issue above. From this machine, the row of a project
that a sync config syncs names that sync config, as `3 issues on its board, synced by parser-rewrite`: one that
pairs the project with an issue or a GitHub Project, and one that is to create its issue. Where CoDuck holds no
product, `setup` asks what the software is called and makes the product after
your yes, as `coduck product new` makes one; a new project takes the title of its issue or GitHub Project.

**The summary** has seven numbered lines, and below them what the first sync run would create:

1. On GitHub: what you pasted, or the new issue that the first sync run creates from your project, with the
   repository it is created in and the issue it is created under, with `which is closed` after an issue that is.
2. In CoDuck: where it lands, with the other sync config of a product that has one.
3. Which issues: of GitHub and of CoDuck, each with its number. Of CoDuck these are the issues in `todo` or further,
   with how many in `inbox` or `proposed` stay behind. Closed issues of a repository come along, unless a rule says
   `only the open ones`, which the line then says, with the statuses that the rule is saved as in brackets. Where issues
   are picked on one side alone (`select`), that side stands first, and of the other the line says that none of its
   issues gets a counterpart, as `of 2-python-client none: an issue that is nowhere on GitHub stays in CoDuck`.
4. New issues: where an issue that starts on one side is created on the other, and what each new issue gets there, its
   labels (`create_with`), as `created on both sides: in CoDuck in 2-python-client; on GitHub in acme/work, each with
   the label Python`. Where issues are picked on one side alone, it says `only in CoDuck` or `only on GitHub`, and that
   the issues on both sides stay equal both ways. For a repository that you gave with
   a label, each new issue on GitHub gets that label, unless you say otherwise at this line; where it gets none, the
   line says that a new issue on GitHub carries the labels it has in CoDuck, and that the label of the
   address is not added to it. What `setup` gives so, without a question, gives way to what you say: it is given
   while the filter on GitHub holds the label as the address wrote it, and no more once a rule of line 3 gives that
   filter another label or names the label on both sides, once a row of line 5 gives it another name, or where another
   sync config of the same local issue store gives it a counterpart, which the checks would refuse. Where issues
   are created on both sides and a new issue on GitHub does not get a label that the filter on GitHub asks for,
   since it gets another label or none,
   such an issue stays synced as a pair and is not among the issues that the sync picks there: the line says so in
   one clause, `a new issue stays synced without it`, which names the label where the line did not yet, as `a new
   issue stays synced without the label bug, by which issues are picked there`.
5. Kept equal: the values that the sync keeps equal on both sides, the relations between issues, and the names
   that differ on GitHub. A status that the owner of the repository made and that no state stands for is named here,
   and so is each label that a new issue gets, from this sync config or from another one of the same local issue
   store, as `not the label Python, which each new issue on GitHub gets: no sync of this CoDuck carries it to the
   other side`: such a label is out of the merge of labels for every sync config of the store, of another product too.
6. Name: the name of the sync config, which `setup` makes: for a project the words of its title, cut at the last
   whole word within 24 characters, for a product the name of the repository and then the label of the address,
   with a number after it where the name is taken.
7. Other: how often GitHub is asked, which login your name in CoDuck stands for, and a text that waits.

Under `See them first:` stand the addresses of the issues that the first sync run would create from. The one on
GitHub follows the rules of line 3 where GitHub's search can say them: a label, the open ones, a milestone, an
assignee and an author, each by the name it has on GitHub, also where a rule asks for it on both sides and line 5
gives it another name there. Where a rule cannot be said there, as a state or a date, a line below the address says
that it also shows issues left out by that rule. Where the address searches for a label that a new issue on GitHub
does not get, a line below it says that it does not show the issues that the sync creates there without that
label. The address of CoDuck's page is the link of a plan: the Issues list with the filter of the sync config, which
shows the issues that the run would create from. A line below it counts issues that it shows and that the run
would not create only where a filter cannot leave them out, as an issue that is only a part of an issue on the
board of a project, and only where there is one, and a line says how many issues of the inbox it does not show
where a rule of line 3 takes the state `inbox` in CoDuck and the run would create a twin from one (see [A sync
run](#a-sync-run)). While the checks refuse the sync config, with a line `not taken: line N:` above the summary,
`setup` has no plan to count and no address to show, and says so in their place: `The first sync run cannot be
planned until the lines above are taken.` A refusal that is about no line of the summary stands above it without
`line N:`, as the one for a sync config that `setup` would replace and that has an open step, which a sync run of
that sync config finishes. No line holds what was refused then, so the summary says `The first sync run cannot be
planned until what is not taken above the summary is mended.`

**A public repository starts as picked on GitHub alone.** What a sync creates where anyone can read it cannot be
taken back, so for a repository that is public `setup` starts with `select = "github"`: its issues come in, none of
yours goes out, and line 4 reads `only in CoDuck, since acme/client is public`. Line 3 changes that. Every other
thing starts as picked on both sides, with no `select` in the sync config.

At `Set it up?` the return key takes the capital, which is a no where a repository is public that `coduck gh sync new`
would ask your agreement for: the one in which the sync creates issues, or, where
issues are picked on GitHub alone, the one whose issues it syncs. A line above the question says so. A number opens the
questions of that line, and several numbers,
as `3 5`, those of several lines; the summary then comes again, with a star at each line that changed. In those
questions the return key keeps a value, a typed value is written also where it says what holds without it, and
`none` takes it out. The word `file` prints the sync config.

- Line 1 asks for the address again, and line 2 shows the list again; the other lines keep what still fits. With
  another address, a rule of line 3 that you asked for on GitHub and the repository of line 4 stay, and only the
  label that the address before carried goes. From this machine with a folder of files, line 1 takes a repository
  and a GitHub Project alike, and the files follow: a product sync for a repository, a project sync for a GitHub
  Project. For a project whose twin field is empty, line 1 shows the list of where it goes on GitHub again, and for a
  new issue it asks for the issue above it and for its repository, each with what it holds: a repository that you type
  there is written beside the issue, and `none` takes either out.
- Line 3 first asks where issues are picked for the sync: on both sides, on GitHub alone, so that its issues come
  in and none of yours goes out, or in CoDuck alone, so that yours go out and none comes in. The marked row is what
  holds, which the return key keeps; a row that you name is written as `select`, also where it is the one that holds,
  and stays with another address at line 1. Issues that are on both sides already stay equal both ways
  whatever you pick.
  Then it opens the rules for which issues are synced: only the open ones on GitHub, only those with a label, in a
  milestone, assigned to someone, in a state, opened by someone on GitHub, in a project or a GitHub Project, or
  changed since a date. A rule that both sides can carry asks where an issue must carry it: on both sides, on
  GitHub or in CoDuck, which says which of the three filters it is written as. For a state and for a project that
  comes first, since the side says what you name: a status on GitHub and a state in CoDuck, a GitHub Project on
  GitHub and a project of CoDuck here. Several values are typed with commas, and an issue passes with any one of
  them; `all:` before them asks for every one. A value that holds a comma is typed as TOML writes a string or a
  list, as `["a, b", "c"]`.
- Line 4 opens, for each side on which the sync creates issues, where a new issue is created and what it gets: on GitHub
  the repository and `What does each new issue on GitHub get?`, in CoDuck the product of a product sync and the same
  question for CoDuck, and for files the path of a new file and what each new file gets. The answer is a label, or
  several with commas, which is written as `create_with` of that side; the return key keeps what holds, as the label of
  the address on GitHub, and `none` gives a new issue nothing. A label that each new issue gets is out of the merge of
  labels, as `create_with` makes it: the issues that come in by the label of the address hold it on GitHub alone, and a
  label of that name in CoDuck is not written to GitHub. That holds for every sync config of the same local issue
  store, which for CoDuck is the whole state repository, so also for the sync of another product; line 5 says so.
  Where issues are picked on one side alone, nothing is created
  on that side, so line 4 asks nothing for it and no `create_with` is written there. For the files of a project sync it
  also opens the folder that a file moves to when its issue leaves the GitHub Project.
- Line 5 opens the values that are kept equal and those that are left out, for issues in CoDuck the relations
  between issues, `children` and `blocked-by`, each status that no state stands for, with the states to choose
  from, and the other names: for each, the kind of value, its name in CoDuck and its name on GitHub.
- Line 6 opens the name, and a path for a copy of the sync config. Without one no file is written: CoDuck keeps the
  sync config beside its database, and `coduck gh sync show NAME` prints it.
- Line 7 opens the seconds between two requests to GitHub, the login, and whether a text that both sides changed is
  merged or waits.

A few things are asked before the summary, since the tool holds no default for them: which status a state word of
your files means that is none of the seven states; above a thousand issues of a repository that would be synced,
which issues, before they are read; for a GitHub Project that holds no issue, the repository of a new issue; and
the path of a new file, where one in the folder of your pattern would not match the pattern.

**After the yes** the checks of `coduck gh sync new` run once more, on what both sides hold then, before anything
is made: where they refuse the sync config, as for a repository that turned public or went out of reach, nothing is
written, the refusal stands above the summary with the number of its line, and `Set it up?` comes again. The same
holds for a sync config that the checks refuse before the summary, and where a product or a project was made in
CoDuck meanwhile, so that the one `setup` is about to make gets another name: a line at line 2 says the new name,
and nothing is made before your next yes. Then `setup` makes the product and the project
that you asked for, saves the sync config, writes the copy that you asked for, and offers the first sync run:
`Run it now?` has the capital Y where the run creates nothing on GitHub and the capital N where it does, so that
the return key never creates an issue there. The run is the one of `coduck gh sync run NAME -y`. Where it left
nothing to settle, one line says what it created; where it left open items or failed, `setup` prints its report
and ends with its exit status. At a terminal each line of that report that is wider than the terminal is broken at
a blank and set in, so that the terminal cuts no word. The last lines name the commands that come next, each with
what it does beside
it, or on the line below it where the name of the sync config is long.

**Nothing in the way ends it.** An answer that `setup` cannot use gets one line that says what it is and what to
do, and the prompt again, without the question. After a read that GitHub refused, as for a login that lacks a scope
or a right, the return key reads the same thing again, once you mended it, at whichever question: the same
address, the same repository of line 4, or the labels that a rule of line 3 shows. Where no question waits for
that read, the prompt comes alone, and any other answer than the return key leaves the line as it was. `setup`
forgets only the answer that it could not use, so nothing else is read a second time. It ends only by a no, which ends
it with 0 and nothing written; by an interrupt or the end of its input, which end it with 1 and one line that says
that nothing was written, `coduck: gh sync setup was stopped before your yes, so nothing was written`, or, after
the yes, what was made and the command that finishes; and by its last line. A
question that nobody can read, since the reader of what `setup` prints went before it, counts as answered with no.

**Arguments** answer the questions beforehand, each its own: `coduck gh sync setup [-p PRODUCT | -t TITLE |
-i PROJECT | -f FOLDER] [-u ISSUE] [-a NAME] [-y] [ADDRESS] [label:NAME ...]`. The address is the paste, with
`label:NAME` after a repository; `-p` is the product,
for an issue the one that a new project is about; `-t` the title of a new product; `-i` a project that exists; `-f`
a folder of files; `-u` the issue under which the sync creates a new issue for the project of `-i`, with no address,
since none names a new issue, so that it also answers the first question as the return key does; `-a` the name; and
`-y` the yes, also for a public repository, after which no first sync
run is offered and the summary ends without the two lines that say how to answer its question. What is left is asked,
and an argument that cannot be used gets its line and its question. One whose
question does not come, as `-f` with an issue, `-p` where a project that names the issue already settles where
it lands, or `-u` where no new issue is asked for, gets a line that says why it is not used, and `setup` goes on;
beside `-p`, `-t` or `-f`, which name no project, `-u` gets that line at once and answers no question. Input
that is
no terminal is read line by line, and each answer is printed after its prompt; at its end `setup` ends with 1. So
`coduck gh sync setup acme/work#128 -p 2-python-client -y` asks nothing at all, and neither does `coduck gh sync setup
-i 4-parser-rewrite -u acme/work#40 -y`. A line of the summary has no
argument: answer it on standard input, or write the sync config as a file and register it with `coduck gh sync new`.

Before the yes `setup` reads nothing from GitHub twice. At the address it reads the login and the thing: an issue
with its repository, its issue statuses and its sub-issues; a repository with its issue statuses and the number of
its issues, which one search gives, and one more search for those that carry a label; a GitHub Project with its
items. For the summary it reads the issues that would be synced, a request for each hundred, with the rules that
GitHub's list can carry, and again only after a change of line 1 or of line 3. It reads no comments: the first
sync run reads those of the issues that are on both sides, and where some are already, as in a product that
another sync config pairs, the summary says `It would also bring the comments of the issues that are on both
sides.` The labels and the milestones of a
repository are read when the rule that names them is opened. Each read that asks GitHub says so in a line. After
the yes the checks ask GitHub anew, each thing once; where they refuse, both sides are read anew for the summary
that follows.

**At a terminal `setup` draws.** Where its standard input and its standard output are both a terminal, `TERM` is
not `dumb` and the terminal has 40 columns or more, `setup` opens with a banner and puts a marker in column 1: `?`
before a question, `›` where you type, `✓` before what was read or done, `!` before a warning and `✗` before an
answer that was not taken. A short answer, as a yes, a title or the number of a line, is typed on the line of its
question, and an address or a row at `›` below it. In a list `↑` and `↓` move the mark and the return key takes the
marked row, whose number then stands at `›`; a number or a name and the return key take that row, and where a list takes
an address, as the one of where a project goes on GitHub, you paste it there. A row that would pass 80 columns,
or the width of a narrower terminal, is broken at a blank, with the mark at its first line. While GitHub is
read one line turns, and the line
of what was read then stands in its place. The summary stands between rules. Colour and weight go with a marker or
a word and say nothing alone, and `NO_COLOR`, set and not empty, takes them away. Where the locale is not UTF-8,
`>`, `+` and `x` stand for `›`, `✓` and `✗`, and the rules are of `+`, `=` and `|`. Ctrl-C leaves at any question.

Everywhere else, as in a pipe, for an agent or a script, with `TERM=dumb` and on a terminal of fewer than 40
columns, `setup` takes the plain form, which asks and writes the same without the banner, the drawing and the keys:
a question starts in column 1 and everything else is indented, the answer is a line at `> `, and the markers are
the words `ok:`, `warning:` and `not taken:`. A row of a list that would pass 80 columns is broken at a blank
there too: what stands beside a row goes on in its column while it has room there, and else the row goes on under
its words. [The reference](reference.md#coduck-gh-sync-setup) describes both forms.

A whole run at a terminal, where `VERSION` stands for the version that runs, the user pasted the address, typed
`2`, and pressed the return key twice:

```
$ coduck gh sync setup
   _
 >(.)__   CoDuck VERSION   sync setup
  (___/   Ctrl-C leaves at any moment, and nothing is written before your yes.

? What do you want to sync? Paste its address on GitHub:
    an issue (an epic)  becomes a project in CoDuck, its sub-issues the board
    a repository        its issues go to a product in CoDuck; add label:NAME
                        after it for only the issues that carry that label
    a GitHub Project    its issues become the board of a project in CoDuck
  Or press Enter to start from what is on this machine.
› https://github.com/acme/work/issues/128
✓ acme/work#128 "The split view", open, 12 sub-issues
? Where does it go in CoDuck?  (↑ ↓ and Enter, or a number)
    1  a new project, about 1-engine
    2  a new project, about 2-python-client
    3  a new project, about 3-docs
    4  the project 4-parser-rewrite    3 issues on its board
    5  the project 6-docs-site         1 issue on its board
    6  a new project, about a new product
› 2
✓ a new project "The split view", about 2-python-client

┌─ What would be set up ──────────────────────────────────────────────────────
│ 1  On GitHub     the issue acme/work#128 "The split view"
│ 2  In CoDuck     a new project "The split view", about 2-python-client
│ 3  Which issues  all 12 sub-issues of #128
│ 4  New issues    created on both sides; one you put on the board goes to
│                  acme/work, under #128, once it is in todo or further
│ 5  Kept equal    title, text, state, labels, assignees, milestone,
│                  comments; of the project and #128 the title, the text
│                  and open or closed; no relations between issues
│ 6  Name          the-split-view
│ 7  Other         GitHub is asked every 5 minutes; Ada is octocat there
├─ The first sync run ────────────────────────────────────────────────────────
│ would create 12 issues in CoDuck and none on GitHub.
│ See them first:
│   https://github.com/acme/work/issues/128
└─────────────────────────────────────────────────────────────────────────────
  Nothing is written yet. A number changes that line (several: 3 5); file
  shows the sync config, the small file that holds all of this.
? Set it up? [Y/n]
✓ created the project 7-the-split-view, with the title and the text of #128
✓ saved the sync config the-split-view
  The first sync run creates 12 issues in CoDuck and none on GitHub.
? Run it now? [Y/n]
✓ created 12 issues in CoDuck, on the board of 7-the-split-view

  From here:
    coduck gh sync watch the-split-view   keeps both sides equal while it runs
    coduck gh sync run the-split-view     one sync run, when you want one
```

The start of the same run in the plain form, as a pipe holds it:

```
$ coduck gh sync setup | cat
What do you want to sync? Paste its address on GitHub:
    an issue (an epic)  becomes a project in CoDuck, its sub-issues the board
    a repository        its issues go to a product in CoDuck; add label:NAME
                        after it for only the issues that carry that label
    a GitHub Project    its issues become the board of a project in CoDuck
  Or press Enter to start from what is on this machine.
> https://github.com/acme/work/issues/128
  Reading acme/work#128 as octocat ...
  ok: acme/work#128 "The split view", open, 12 sub-issues
Where does it go in CoDuck?  (a number)
    1  a new project, about 1-engine
```
