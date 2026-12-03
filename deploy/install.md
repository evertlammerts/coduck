# Installing and upgrading CoDuck

CoDuck runs on a Linux machine as one user service of systemd: the review server, which the reviewer reaches in a
browser, beside the `coduck` command that the authors and agents run in their repos. These are the steps for the
first install, for an upgrade, for the upgrade from the version named redline, and for the backup and restore of
reviews and of the state repository of products, projects and issues and of the comments on them, with its
remote. `README.md` describes what CoDuck does.

## What it needs

- Linux with systemd, which runs a service manager for each user who is logged in, and for a user with lingering
  on (below) also while nobody is.
- git, Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/), which installs the command.
- For running code blocks in the page, what [Running code blocks](#running-code-blocks) below names: for SQL a
  DuckDB command line program, installed or built in the branch's worktree, or `uv`; for Python the branch's
  `.venv` or `uv`.

## First install

1. Install the command, from PyPI or from a release tag of a clone of CoDuck's repository. uv links it as
   `~/.local/bin/coduck`, and the service and the backup script below run it from there. Where `UV_TOOL_BIN_DIR`,
   `XDG_BIN_HOME` or `XDG_DATA_HOME` is set, uv links it elsewhere: then put that path in the unit's `ExecStart`
   line and in the script's `coduck=` line. `-p 3.12` picks the Python CoDuck is tested with.

   ```sh
   uv tool install -p 3.12 coduck
   ```

   From a clone, install from a tag, never from the working files, so that the server never runs code that is
   still changing. uv builds the command from the tagged commit, here with the newest tag in place of `v0.22.0`:

   ```sh
   git clone <the URL of CoDuck's repository> coduck
   uv tool install -p 3.12 "git+file://$PWD/coduck@v0.22.0"
   ```

   `coduck version` then prints the version installed.

2. Check that lingering is on for your user, so that the server runs with no session open:

   ```sh
   loginctl show-user "$USER" -p Linger
   ```

   If it prints `Linger=no`, turn lingering on with `sudo loginctl enable-linger "$USER"`.

3. Write the unit of the service as `~/.config/systemd/user/coduck.service`, after `mkdir -p ~/.config/systemd/user`
   where that folder is not there yet. These are the lines of `deploy/coduck.service` in CoDuck's repository; from
   a clone, copy that file:

   ```ini
   [Unit]
   Description=coduck review server on 127.0.0.1:8090

   [Service]
   ExecStart=%h/.local/bin/coduck serve
   # The user manager's own path lacks ~/.local/bin, where uv lives, which runs of code blocks use.
   Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
   Restart=on-failure
   RestartSec=5

   [Install]
   WantedBy=default.target
   ```

   The server listens on port 8090; for another, add `-p PORT` to the `ExecStart` line. It writes as the reviewer's
   name, `coduck.webuser` or else git's `user.name`, and refuses to start when git has neither in the folder it
   starts in. The service starts in your home folder, so set one of them for your user or for the machine, as under
   "Names and settings" below.

4. Reload the user manager, enable the service and start it. The systemctl and journalctl lines pass a long
   option, which has no short form, to reach your own service manager and its journal instead of the system's:

   ```sh
   systemctl --user daemon-reload
   systemctl --user enable coduck.service
   systemctl --user start coduck.service
   journalctl --user -u coduck.service
   ```

   The server's journal starts with `listening on http://127.0.0.1:8090/`, and the server restarts by itself when
   it fails. `http://localhost:8090/` then lists the reviews in a browser on the same machine.

5. Write the skill for agents where they read it, as under "The skill for agents" below.

6. Give the state repository a remote, as under "The remote of the state repository" below, so that what CoDuck
   keeps there is not on this machine alone; making git able to push there, with an ssh key or a credential helper,
   is yours. Until you do, every page says so under its bar.

## Reaching the page from another machine

The server listens on 127.0.0.1 only. To read the reviews in a browser on another machine, forward a port of that
machine to the server over ssh, with the same port number on both ends: the server refuses a request whose `Host`
header names another port. Connect from the other machine with the forward, the server's machine in place of
`HOST`:

```sh
ssh -L 8090:localhost:8090 HOST
```

or add `LocalForward 8090 localhost:8090` to the block of that machine in the other machine's `~/.ssh/config`, so
that every connection forwards it. While the connection is open, `http://localhost:8090/` on the other machine lists
the reviews.

## Upgrading

1. Stop the server, so that no server of the older version writes into a review of the new format while the
   reviews are migrated. The systemctl lines of this section pass the same long option as in the first install:

   ```sh
   systemctl --user stop coduck.service
   ```

2. Install the new version, with its number in place of `X.Y.Z`; uv replaces the installed command. From PyPI:

   ```sh
   uv tool install -p 3.12 coduck==X.Y.Z
   ```

   Or from the new tag, once a fetch in your clone brought it, with the clone's full path in place of `CLONE`:

   ```sh
   uv tool install -p 3.12 "git+file://CLONE@vX.Y.Z"
   ```

3. Bring the reviews of every registered repo to the format of the new version. Until this has run, the new
   version refuses every review in an older format, and the list shows its repo as one line that says so:

   ```sh
   coduck migrate
   ```

   It prints per repo how many reviews it migrated, and names a repo it could not migrate with the reason. The
   step to format 2 takes the reviewer's name from `coduck.webuser` as it is set when it runs, so run it with the
   setting the reviews were written under.

4. When the new version's `deploy/coduck.service` differs from your unit, write the unit again as in step 3 of the
   first install and reload the user manager. Then start the server again. The systemctl lines pass the same long
   option as in the first install:

   ```sh
   systemctl --user daemon-reload
   systemctl --user start coduck.service
   ```

5. Write the skill of the new version where agents read it, as under "The skill for agents".

The reviews live in the refs of each repo, and the drafts, the pins, the list of registered repos and the state
repository in `~/.local/state/coduck/`, so an upgrade or a restart loses none of them.

The upgrade to 0.17 needs no step of its own. 0.17 keeps products, projects and issues in the state repository,
`~/.local/state/coduck/state.git`, a bare git repository readable by its user alone, which the first change makes,
as the first `coduck products new`; until then nothing is made. To browse it, clone it, and pull in the clone for
what came later:

```sh
git clone ~/.local/state/coduck/state.git ~/coduck-state
```

CoDuck writes products, projects and issues there only by commits on `main`, and the state repository refuses a push
that does not fast forward or that deletes `main`. Back it up with a remote and with the backup script, below.

The upgrade to 0.18 needs no step of its own either. 0.18 shows products, projects and issues in the page, and keeps
the projects the reviewer pins there in `~/.local/state/coduck/pins.json`, a file outside git and readable by its
user alone, which the first pin makes. The backup script does not take it, nor the drafts: they are the reviewer's
own, and a lost pins file loses no more than the pins. A pins file CoDuck cannot read, as after a slip in a hand
edit, stops only the pins: the page says why where the pinned projects would be, until the file is mended or moved
away.

The upgrade to 0.19 has one step of its own: replace your copy of the backup script with the one of 0.19, as under
"Backing up reviews" below. 0.19 keeps the comments on issues and projects in the state repository, beside `main`,
one ref for each issue or project that has them, `refs/coduck/comments/issues/NAME` or
`refs/coduck/comments/projects/NAME`, which the first comment makes. The script of 0.19 bundles them with `main`;
that of an older version bundles `main` alone, and a restore from its bundle would lose every comment.

The upgrade to 0.23 needs no step of its own. 0.23 lets the state repository have a remote, which the server pushes
to within seconds of every change; until it has one, every page says so under its bar. Set one up after the upgrade,
as under "The remote of the state repository" below. When you pushed the state repository somewhere by hand before,
that repository can be the remote: the server's first push then sends only what came since.

## Upgrading from redline

Through 0.14.3 CoDuck was named redline: its command, its service, its settings, its state folder and the refs of
its reviews carried that name. The first upgrade to a version named CoDuck is the upgrade above with these
differences, in this order. A registered repo whose folder you rename, such as a clone named after redline, needs
`git worktree repair` for its worktrees, the removal of its old entry, which the review list shows as missing, with
its Remove button, and `coduck register` run in it.

1. Tell every session that waits on a review before you start. A `redline wait` that is still running ends when the
   migration has moved its review, with `there is no review N`, which a session may take for a deleted review;
   each session starts `coduck wait` again after the upgrade, with the skill of the new version.
2. Write a bundle of every registered repo's reviews with the old command, `redline bundle FILE`, to a folder that
   outlives the upgrade. A fetch from such a bundle brings the reviews back under `refs/redline/`.
3. Stop the old service and take it out of the user manager, and remove the old command. The systemctl lines pass
   the same long option as in the first install:

   ```sh
   systemctl --user stop redline.service
   systemctl --user disable redline.service
   rm ~/.config/systemd/user/redline.service
   uv tool uninstall redline
   ```

4. Install the new command, as in step 1 of the first install.
5. Where `redline.webuser` or `redline.cliuser` is set in git's configuration, set `coduck.webuser` and
   `coduck.cliuser` to the same values, before the migration: the step to format 2 reads the first of them.
6. Run `coduck migrate`. It first takes over `~/.local/state/redline/`, the registered repos and the drafts, and
   removes that folder; then it moves every review of every registered repo from `refs/redline/<number>` to
   `refs/coduck/<number>`, all of a repo's in one git transaction after the commits of their steps. A repo it
   refuses is named with the reason, and its reviews stay where they were.
7. Put the new unit in place and start it, as in steps 3 and 4 of the first install.
8. Write the skill where agents read it, under its new name, and remove the old one there.
9. Change a backup that runs `redline bundle` or `redline push` to run the backup script below, or the same
   commands of `coduck`.
10. In the browser, paste the key that `coduck key` prints when the page asks for it. Every review shows as unread
    once, because the page kept what you had seen under the old name.

CoDuck pushes to an archive under `refs/coduck/`. What redline pushed to one stays there under `refs/redline/` and
takes no more; the first push to an archive, the same one or a new one, adds every review under its new name.

From 0.14.3 on, every diff CoDuck makes uses git's default algorithm whatever git's settings say. An earlier
version followed an algorithm that a user's settings name for one of git's rule sets, on files that the attributes
assign that rule set, so for such a user threads may now sit elsewhere than before; `diff.algorithm` alone never
reached CoDuck's diffs.

## Names and settings

CoDuck has four settings, all git configuration keys, read with git's own layering: a setting of one repo wins
over the user's, and the user's over the machine's, and a setting given with `git -c` or in git's environment wins
over all of them. The configuration of a single worktree is not read, so that a repo's commands and its server
always read the same names. Two of them are names, below; the other two, `coduck.runseconds` and
`coduck.runmemory`, are the limits of a run, under "Running code blocks". `coduck.webuser` is the name the server
writes as, the name of whoever acts in the page; it defaults to git's `user.name`, and the server refuses to start
when neither is set. `coduck.cliuser` is the name a `coduck` command writes as when its `-n NAME` gives none; it
defaults to `agent`, and the sessions that pass no name share it. A name is one line that git stores as a commit's
author exactly as given: no `<` or `>`, and no white space, control character or one of `,:;"'\` at either end, the
characters git trims from a name (it keeps a `.`). The server and every command but `skill`, `version`, `key`,
`list`, `migrate`, `problems`, `remote`, the verbs `list`, `inbox` and `show` of products, projects and issues, and
`comments` without `-u`, which read no names (`migrate` reads them for a review in format 1 alone), refuse to run when the two
names are equal, ignoring case, so `agent` and `AGENT` clash; a command refuses the same way a name from `-n` that
is the web user's. CoDuck reads no environment variables of its own.

Agents that pass their session's name with `-n` need no `coduck.cliuser`. To show the reviewer in the page as `Ada`
rather than as their `user.name`, set `coduck.webuser`, for example for every user of the machine, for your own
user, or in one repo, run inside it. `git config` names the first two layers with a long option, which has no short
form:

```sh
sudo git config --system coduck.webuser Ada
git config --global coduck.webuser Ada
git config coduck.webuser Ada
```

The server reads `coduck.webuser` from each repo's own configuration whenever it writes to that repo, and a
command that reads names reads both settings from the configuration of the repo it runs in, or of the repo that
`-r REPO/N` names, and compares a name from `-n` with that repo's `coduck.webuser`. Settings in git's
environment, `GIT_CONFIG_COUNT` with `GIT_CONFIG_KEY_0`, `GIT_CONFIG_VALUE_0` and so on, win over every file; the
tests set the names that way.

Every write records its side, the server's the reviewer's, a message that a command posts for the reviewer with
`-w` the reviewer's too, and every other write of a command an agent's, so a change of `coduck.webuser` changes
nothing in the reviews that exist; what the page, and a command with `-w`, writes from then on carries the new name.

The same two names write to the state repository: the server as `coduck.webuser`, or else `user.name`, on the
reviewer's side, and a command of products, projects and issues under its `-n NAME`, or else `coduck.cliuser`, on
an agent's. For the state repository both are read from the machine's, the user's and the state repository's own
configuration, never from the repo a command runs in; to give it names of its own, set them there:

```sh
git -C ~/.local/state/coduck/state.git config coduck.webuser Ada
```

The commits on a review ref are not signed: their author and committer are the screen name of whoever acted, with
an empty email.

## Running code blocks

The server runs a `sql run` or `python run` block when someone presses Run on it in the page, and never otherwise.
A run has the permissions of the user the service runs as, and the network as it is. CoDuck itself reaches the
network only through uv, which fetches what a run needs while it prepares; what a block's script does on the
network, as a SQL block's `INSTALL` of an extension, is the script's own. What it needs on the machine, each for
what it runs (README's "What a block runs on" has the whole list):

- DuckDB's command line programs installed as `~/.duckdb/cli/VERSION/duckdb`, as DuckDB's install script puts
  them. They run at once.
- `uv` on the service's path, for the released versions that are not installed and for run specifications. uv
  fetches what its cache lacks on the first run that needs it, from the indexes of the user's own uv settings.
- The user's systemd manager, which a user service has, for the scope that holds a run's memory limit and ends
  every process of it. Without one the time and output limits still hold, and DuckDB's own memory setting is the
  limit.
- For a duckdb-python branch, its worktree's `.venv`: a run imports duckdb there once before the script, which
  rebuilds an editable install with the service's own environment and path.

The unit sets the service's path, since the user manager's own lacks `~/.local/bin`, where uv lives. A run's
script, and what a run starts while it prepares, as the build of an editable install, find programs on that path
alone: add the folder of any other program they need to the unit's `Environment=PATH=` line, then reload the user
manager and restart the service.

Two settings, git configuration keys read from the repo of the review whose block runs, at each run, bound a run:
`coduck.runseconds`, the seconds its script may run, 60 by default, and `coduck.runmemory`, the memory it may
take, `4G` by default: a number of bytes, or a number followed by `K`, `M`, `G` or `T` (powers of 1024), with a `B`
after either if you like and the letters small or capital, as `512m` or `2048KB`. Preparing, a fetch or a build, is
outside both. To give every repo of your user other limits, `git config` names that layer with a long option,
which has no short form:

```sh
git config --global coduck.runseconds 120
git config --global coduck.runmemory 8G
```

Every request about runs carries a key, which the server makes at its first start as `key` in the state folder,
`~/.local/state/coduck/key`, readable by you alone. Print it with `coduck key` and give it to the page the first
time you run a block in a browser; the page keeps it there. Never put it in a file another account can read, and
do not let an agent run `coduck key`: whoever holds the key can run code as you through the server.

A run's folder is in the state folder, under `~/.local/state/coduck/runs/`, which the server makes for you alone,
and not in `/tmp`, which other accounts share and which on some machines lives in memory. A run may write 4 GB
there, what DuckDB puts aside when a query does not fit in memory. A server that was killed leaves its runs'
folders, and the next one to start removes them. When that folder, or the key, is not yours alone (a link, another
kind of file, another owner, or open to other users), runs are off and the page says why, while the review server
serves as before: remove or fix what the reason names and restart the server.

## The skill for agents

The skill for agents ships with the command: `coduck skill` prints the one of the installed version. After the
first install and after every upgrade, write it where your agents read their skills from, a folder named after
the skill in their skills folder, in place of `SKILLS` here:

```sh
mkdir -p SKILLS/coduck
coduck skill > SKILLS/coduck/SKILL.md
```

## The remote of the state repository

The server pushes the state repository, its `main` and its comments refs, to a remote of its own within seconds of
every change, never forcing, and never fetches from it. The remote is an ordinary git remote of yours elsewhere,
private unless you decide otherwise: an empty private repository at a git host, or a bare repository on another
disk. Never use the repository of a product's code, which CoDuck refuses. Set it with the command, an address of the
example host in place of yours, or in the page, with the cog's Remote:

```sh
coduck remote git@example.test:you/coduck-state.git
```

The setting is the key `remote.origin.url` of the state repository's own configuration, which the command and the
page write and nothing else; `coduck remote` prints it and `coduck remote -d` takes it away. Before it writes the
key, the command, or the server for the page, pushes what there is to the address as a test, within 15 seconds,
and sets nothing when that fails: it says git's words, as `coduck: the remote was not set: WORDS`. Once it is set,
the server pushes with `git push origin`, and the page's settings and its notice say whether each push went
through, and if not, git's words.

Making the push work is yours, through git's own means: CoDuck owns no credentials, keeps no password and asks for
none. The service pushes with git in its own environment, which names no ssh agent unless you gave it one, and with
nobody there to answer a question: an ssh address needs a key that ssh can use without an agent and without a
passphrase, and an https address a credential helper of git that answers by itself. A push that waits for an answer
is stopped at its time limit. The test of `coduck remote URL` runs in the environment of your shell, which may hold
an ssh agent that the service lacks; setting the remote in the page tests it in the service's own. Whatever your git
configuration says of the remote, as a push address or a rewrite of addresses, git applies. A push by hand from the state repository
shows that git can reach the remote, its URL in place of `URL`:

```sh
git -C ~/.local/state/coduck/state.git push URL main
```

A failed push loses nothing: the state repository is the record. CoDuck shows git's error and does not try the push
again by itself: the next change, by anyone, is pushed as any change is and takes along what the failed push did not
bring, and Try again, in the page's notice or the remote's dialog, pushes at once. While pushes fail, what was
written since the last push that went through is on this machine alone, and the bundles of the backup script are
the only other copy. A ref the remote holds commits of that the state repository lacks, as after a push there from
somewhere else, is refused by git on every push while the other refs go; settle it with git.

Two machines on one remote are not supported. Each pushes its own `main` and comments refs: once their histories
part, git refuses every push of `main` from the one that pushes second, and of each comments ref that both changed,
while comments refs that only one of them has land beside the other's. Nothing local changes, and that machine's
page says on every failed push what git refused.

## Backing up reviews

`deploy/backup.sh` in CoDuck's repository backs up the reviews of every registered repo, and the state repository,
and is made for a timer to run. The package does not hold it: take it from the repository, which the package's page
on PyPI links to, at the tag of the version you installed, put it in a place of your own, such as
`~/.local/bin/coduck-backup`, and make it executable. It runs `~/.local/bin/coduck` and git, and needs bash, `flock`
and `timeout`. It takes the folder of the bundles and, when you have one, the URL or path of an archive (below):

```sh
coduck-backup FOLDER [ARCHIVE]
```

- When the state repository exists, it first writes `FOLDER/state/state.bundle`, a git bundle of its branch
  `main` and of its refs of comments, under `refs/coduck/comments/`, and says so, as `wrote main of the state
  repository and its 2 refs of comments to FOLDER/state/state.bundle`, or `wrote main of the state repository to
  FOLDER/state/state.bundle` while there is no comment; a state repository it cannot bundle is a failure. The
  bundle has a folder of its own, so that no bundle of a registered repo takes its place. It is a copy beside the
  remote, as the state repository was at the hour it ran, also of what a failing push has not sent.
- For each registered repo it writes `FOLDER/<repo>.bundle` with `coduck bundle`, a git bundle of the repo's
  review refs. git replaces the file only once the new bundle is whole, so a bundle that fails leaves the one
  before it.
- With an archive, it then runs `coduck push ARCHIVE` in the repo, with git's own credentials, and stops a push
  that has not ended after five minutes.
- It skips a repo whose folder is gone, as after a move, and says so; that repo's last bundle stays in the folder
  and its reviews in the archive.
- It says each failure on standard error and goes on with the next repo, and exits 1 at the end when a bundle or a
  push failed. It exits 1 at once when there is no command at `~/.local/bin/coduck`. While no repo is registered
  and there is no state repository, as before the first review and the first issue, it says that there is nothing
  to back up and exits 0. `coduck bundle` and
  `coduck push` refuse a repo that has no reviews, so a repo registered by hand before its first review counts as
  a failure.
- A relative path for the folder, or for an archive that is a folder, is read from the folder it starts in.
- It takes nothing else of `~/.local/state/coduck/`: not the drafts, the pins file `pins.json`, the key or the list
  of registered repos, which it reads only to find the repos.

To run it every hour, give it a service and a timer of your user's manager, with your folder and archive in place
of the example ones in the `ExecStart` line. The service, as `~/.config/systemd/user/coduck-backup.service`:

```ini
[Unit]
Description=back up the coduck reviews

[Service]
Type=oneshot
ExecStart=%h/.local/bin/coduck-backup %h/coduck-bundles git@example.com:you/coduck-reviews.git
```

The timer, as `~/.config/systemd/user/coduck-backup.timer`:

```ini
[Unit]
Description=back up the coduck reviews every hour

[Timer]
OnCalendar=hourly
Persistent=true

[Install]
WantedBy=timers.target
```

Then reload the user manager, enable the timer and start it; the systemctl lines pass the long option of the first
install, and journalctl shows what the last runs said:

```sh
systemctl --user daemon-reload
systemctl --user enable coduck-backup.timer
systemctl --user start coduck-backup.timer
journalctl --user -u coduck-backup.service
```

A push from the timer has the user manager's environment, which names no ssh agent unless you gave it one, so an
archive reached over ssh needs a key that ssh can use without an agent. To keep the bundles off the machine, copy
the folder onward after each backup, as with `rsync` to another disk or with your object storage's own client.

## The review archive

An archive is a git repository of your own, on another machine or at a git host and private when your reviews are,
that keeps the history of every review of every registered repo. It holds each review's ref, with its
descriptions, threads and edits, under `refs/coduck/<repo>/<opened>-<number>-<title>`, a name taken from the
review's opening that never changes, and the commit ids of the reviewed branches, never their commits.
`coduck push REPOSITORY`, run in a repo, sends its reviews to the repository at that URL or path; it only fast
forwards and never deletes, and it refuses the name of a remote, whose own settings would take part in the push. It
pushes with git's own credentials. The backup script runs it for every registered repo after the bundle when it is
given the archive. Restoring goes through the bundles, below: the archive's names are not the local numbers.

Never configure a fetch that writes into `refs/coduck/` in a clone that opens reviews: with pruning on, as git's
`fetch.prune` setting turns it on, such a fetch deletes every review the remote lacks.

## Restoring reviews from the backup

When the repo comes back at a new path, first remove its old entry, which the review list shows as missing, with
its Remove button: `coduck register` refuses a name that another entry holds.

In a repo with no review refs, a fresh clone or the repo itself once its review refs are gone, copy its bundle from
where you keep the bundles to a folder outside the worktree, fetch the review refs from it, the bundle's path in
place of `BUNDLE`, and register the repo, so that the server lists its reviews again:

```sh
git fetch BUNDLE "refs/coduck/*:refs/coduck/*"
coduck register
```

Every review comes back with its description, its threads and its pending edits. A bundle made before the reviews'
format changed holds them in the older format: run `coduck migrate` after `coduck register`, and the server reads
them again. A bundle made before format 6 holds its reviews under `refs/redline/`: fetch them to the same names,
`"refs/redline/*:refs/redline/*"`, and the migration moves them.

A bundle can be older than the archive. Then the next write to a restored review makes it differ from the
archive's copy, and every later push refuses that review. Before writing to it, fetch that one review from the
archive onto its number, without a `+`, so that the fetch only fast forwards and brings the newer events back:

```sh
git fetch <the archive's URL> "refs/coduck/<repo>/<opened>-<number>-<title>:refs/coduck/<number>"
```

## Restoring the state repository from the backup

Stop the server, and move away what is at `~/.local/state/coduck/state.git`, if anything: the lines below restore
into an empty place alone, and their first `mkdir` stops them when something is there, since a fetch of the comments
refs would put the bundle's older comments in the place of newer ones without a word: each line ends in `&&`, so
that the lines are one command, which ends at the first that fails. Then they make a bare
repository there, readable by its user alone with `main` as its branch, fetch `main` and the refs of comments from
the bundle, which the backup script writes as `FOLDER/state/state.bundle`, its path in place of `BUNDLE`, and give it
the three settings CoDuck gives a state repository it makes. Fetch both: a fetch of `main` alone leaves out every
comment. A bundle made before 0.19 holds no comments, and the same lines restore its `main`. `git init` names a
bare repository and its permissions with long options, which have no short form:

```sh
mkdir -p ~/.local/state/coduck &&
mkdir -m 700 ~/.local/state/coduck/state.git &&
git init -q --bare -b main --shared=0600 ~/.local/state/coduck/state.git &&
cd ~/.local/state/coduck/state.git &&
git fetch -q BUNDLE main:main "refs/coduck/comments/*:refs/coduck/comments/*" &&
git config receive.denyNonFastForwards true &&
git config receive.denyDeletes true &&
git config core.logAllRefUpdates true
```

Start the server again; `coduck issues list -a`, `coduck problems` and `coduck issues comments ISSUE` show what came
back. What was written after the bundle was made is lost.

## Restoring the state repository from its remote

The remote holds what the last push that went through sent, often newer than the last bundle. Stop the server, move
away what is at `~/.local/state/coduck/state.git`, if anything, and restore from the remote as from a bundle, with
its URL in place of `REMOTE`: into an empty place alone, as there, the first `mkdir` stopping the lines when
something is in the way. Then give the state repository its remote again, whose test push finds the remote up to
date. The fetch names its refs, so that it brings `main` and the comments refs and nothing else, and you run it
once, by hand: CoDuck itself never fetches. `git init` names a bare repository and its permissions with long
options, which have no short form:

```sh
mkdir -p ~/.local/state/coduck &&
mkdir -m 700 ~/.local/state/coduck/state.git &&
git init -q --bare -b main --shared=0600 ~/.local/state/coduck/state.git &&
cd ~/.local/state/coduck/state.git &&
git fetch -q REMOTE main:main "refs/coduck/comments/*:refs/coduck/comments/*" &&
git config receive.denyNonFastForwards true &&
git config receive.denyDeletes true &&
git config core.logAllRefUpdates true &&
coduck remote REMOTE
```

Then start the server again. What was written after the last push that went through is not on the remote. A bundle
of the backup script made later may hold it, but never fetch the comments refs from it onto their own names: git
moves a ref outside `refs/heads/` to what the bundle holds also when that is older, and a newer comment would be
gone without a word. Take a bundle's refs in one by one instead, with the server stopped: fetch them beside the
others, under `refs/bundle/`, and list them, the bundle's path in place of `BUNDLE`:

```sh
git fetch -q BUNDLE "main:refs/bundle/heads/main" "refs/coduck/comments/*:refs/bundle/coduck/comments/*"
git for-each-ref refs/bundle/
```

For each ref the bundle holds, compare its commit, `NEW`, with the commit the ref of the same name holds, `OLD`, the
ref's full name in place of `REF`. When `OLD` is an ancestor of `NEW`, the bundle's is newer: move the ref to it, on
the condition that it still holds `OLD`. When neither is an ancestor of the other, each holds writes the other lacks:
keep the restored one. `git merge-base` asks it with a long option, which has no short form:

```sh
git merge-base --is-ancestor OLD NEW && git update-ref REF NEW OLD
```

Then take the bundle's refs away again, each with `git update-ref -d` and its name under `refs/bundle/`, and start the
server.
