# Installing redline on the box

redline runs on the box as one user service, installed from a tagged commit, so that the server never runs code
that is still changing in the checkout. These are the steps for the first install and for an upgrade. They start
after the reviewed tree is committed.

## First install

1. Tag the reviewed commit, in `~/projects/redline`. Tags are signed here, and a signed tag needs a message:

   ```sh
   git tag -m "redline 0.15.0" v0.15.0
   ```

2. Install the command from the tag. uv builds it from the tagged commit, not from the files in the checkout, and
   links it as `~/.local/bin/redline`:

   ```sh
   uv tool install -p 3.12 "git+file://$HOME/projects/redline@v0.15.0"
   ```

   `redline -h` then lists the commands, `bundle` among them.

3. Check that lingering is on for your user, so that the server runs with no session open:

   ```sh
   loginctl show-user "$USER" -p Linger
   ```

   It prints `Linger=yes` where bootstrap.sh has run. If it prints `Linger=no`, turn lingering on with
   `sudo loginctl enable-linger "$USER"`.

4. Make the folder for user units, put the unit there, enable it and start it. The systemctl lines pass a long
   option, which has no short form, to reach your own service manager instead of the system's:

   ```sh
   mkdir -p ~/.config/systemd/user
   cp ~/projects/redline/deploy/redline.service ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable redline.service
   systemctl --user start redline.service
   ```

   The server's journal starts with `listening on http://127.0.0.1:8090/`, and the server restarts by itself when
   it fails.

5. On each laptop, add the forward to the `Host box` block of `~/.ssh/config`:

   ```
   LocalForward 8090 localhost:8090
   ```

   The port is the same on both ends because the server refuses a request whose `Host` header names another
   port. While `ssh box` is open, `http://localhost:8090/` lists the reviews.

## Upgrade

1. Set `version` in `pyproject.toml` to the new version and commit that, then tag the commit, for example
   `git tag -m "redline X.Y.Z" vX.Y.Z`, with the new version in place of `X.Y.Z`.
2. Stop the server, so that no server of the older version writes into a review of the new format while the
   reviews are migrated. The systemctl line passes the same long option as in the first install:

   ```sh
   systemctl --user stop redline.service
   ```

3. Install from the new tag; uv replaces the installed tool:

   ```sh
   uv tool install -p 3.12 "git+file://$HOME/projects/redline@vX.Y.Z"
   ```

4. Bring the reviews of every registered repo to the format of the new version. Until this has run, the new
   version refuses every review in an older format, and the list shows its repo as one line that says so:

   ```sh
   redline migrate
   ```

   It prints per repo how many reviews it migrated, and names a repo it could not migrate with the reason. The
   step to format 2 takes the reviewer's name from `redline.webuser` as it is set when it runs, so run it with the
   setting the reviews were written under.

5. Start the server again. When `deploy/redline.service` changed, as it did for 0.15.0, copy it and reload the
   user manager first, as under "Running code blocks" below. The systemctl line passes the same long option as in
   the first install:

   ```sh
   systemctl --user start redline.service
   ```

6. Write the skill of the new version where agents read it, as under "The other two pieces", and commit it there.

The reviews live in the refs of each repo, and the drafts and the list of registered repos in
`~/.local/state/redline/`, so an upgrade or a restart loses none of them.

From 0.14.3 on, every diff redline makes uses git's default algorithm whatever git's settings say. An earlier
version followed an algorithm that a user's settings name for one of git's rule sets, on files that the attributes
assign that rule set, so for such a user threads may now sit elsewhere than before; `diff.algorithm` alone never
reached redline's diffs.

## Names and identities

redline has four settings, all git configuration keys, read with git's own layering: a setting of one repo wins
over the user's, and the user's over the machine's, and a setting given with `git -c` or in git's environment wins
over all of them. The configuration of a single worktree is not read, so that a repo's commands and its server
always read the same names. Two of them are names, below; the other two, `redline.runseconds` and
`redline.runmemory`, are the limits of a run, under "Running code blocks". `redline.webuser` is the name the server writes as, the name of whoever acts in the page; it
defaults to git's `user.name`, and the server refuses to start when neither is set. `redline.cliuser` is the name
a `redline` command writes as when its `-n NAME` gives none; it defaults to `agent`, and the sessions that pass no
name share it. A name is one line that git stores as a commit's author exactly as given: no `<` or `>`, and no
white space, control character or one of `,:;"'\` at either end, the characters git trims from a name (it keeps a
`.`). The server and every command but `skill`, `check`, `version`, `key`, `list` and `migrate`, which read no names,
refuse to run when the two names are equal, ignoring case, so `agent` and `AGENT` clash; a command refuses the
same way a name from `-n` that is the web user's. redline reads no environment variables of its own.

On the box neither needs setting for the agents, which pass their session's name with `-n`. To show Evert in the
page as `Evert` rather than as his `user.name`, set `redline.webuser`, for example for every user of the machine,
for your own user, or in one repo, run inside it. `git config` names the first two layers with a long option,
which has no short form:

```sh
sudo git config --system redline.webuser Evert
git config --global redline.webuser Evert
git config redline.webuser Evert
```

The server reads `redline.webuser` from each repo's own configuration whenever it writes to that repo, and a
command that reads names reads both settings from the configuration of the repo it runs in, or of the repo that
`-r REPO/N` names, and compares a name from `-n` with that repo's `redline.webuser`. Settings in git's
environment, `GIT_CONFIG_COUNT` with `GIT_CONFIG_KEY_0`, `GIT_CONFIG_VALUE_0` and so on, win over every file; the
tests set the names that way.

Every write records its side, the server's the reviewer's, a message that a command posts for the reviewer with
`-w` the reviewer's too, and every other write of a command an agent's, so a change of `redline.webuser` changes
nothing in the reviews that exist; what the page, and a command with `-w`, writes from then on carries the new name.

The commits on a review ref are not signed: their author and committer are the screen name of whoever acted, with
an empty email.

## Running code blocks

From 0.15.0 the server runs a `sql run` or `python run` block when someone presses Run on it in the page, and
never otherwise. A run has the permissions of the user the service runs as, and the network as it is. redline
itself reaches the network only through uv, which fetches what a run needs while it prepares; what a block's script
does on the network, as a SQL block's `INSTALL` of an extension, is the script's own. What it needs on the machine:

- DuckDB's command line programs installed as `~/.duckdb/cli/VERSION/duckdb`, as DuckDB's install script puts
  them. They run at once.
- `uv` on the service's path, for the released versions that are not installed and for run specifications. uv
  fetches what its cache lacks on the first run that needs it, from the indexes of the user's own uv settings.
- The user's systemd manager, which a user service has, for the scope that holds a run's memory limit and ends
  every process of it. Without one the time and output limits still hold, and DuckDB's own memory setting is the
  limit.
- For a duckdb-python branch, its worktree's `.venv`: a run imports duckdb there once before the script, which
  rebuilds an editable install with the service's own environment and path.

The unit sets the service's path, since the user manager's own lacks `~/.local/bin`, where uv lives and, on the
box, the ninja that joins the machine's pool of build slots. An upgrade from an older version copies the unit
again, as in the first install, and reloads the user manager; the systemctl line passes the long option of the
first install:

```sh
cp ~/projects/redline/deploy/redline.service ~/.config/systemd/user/
systemctl --user daemon-reload
```

Two settings, git configuration keys read from the repo of the review whose block runs, at each run, bound a run:
`redline.runseconds`, the seconds its script may run, 60 by default, and `redline.runmemory`, the memory it may
take, `4G` by default: a number of bytes, or a number followed by `K`, `M`, `G` or `T` (powers of 1024), with a `B`
after either if you like and the letters small or capital, as `512m` or `2048KB`. Preparing, a fetch or a build, is
outside both. To give
every repo of your user other limits, `git config` names that layer with a long option, which has no short form:

```sh
git config --global redline.runseconds 120
git config --global redline.runmemory 8G
```

Every request about runs carries a key, which the server makes at its first start as `key` in the state folder,
`~/.local/state/redline/key`, readable by you alone. Print it with `redline key` and give it to the page the first
time you run a block in a browser; the page keeps it there. Never put it in a file another account can read, and
do not let an agent run `redline key`: whoever holds the key can run code as you through the server.

A run's folder is in the state folder, under `~/.local/state/redline/runs/`, which the server makes for you alone,
and not in `/tmp`, which on the box lives in memory and which other accounts share. A run may write 4 GB there,
what DuckDB puts aside when a query does not fit in memory. A server that was killed leaves its runs' folders, and
the next one to start removes them. When that folder, or the key, is not yours alone (a link, another kind of file,
another owner, or open to other users), runs are off and the page says why, while the review server serves as
before: remove or fix what the reason names and restart the server.

## The other two pieces

- The hourly backup: add the lines of `deploy/backup.sh` to
  `~/projects/agent-setup/work/clouddesktop/backup/agent-data-backup`, before its last line. They upload one git
  bundle of review refs per registered repo to `s3://elammert-agent-data/redline/`, and push each repo's reviews
  to the archive (below). The new store is registered with the system-manager session, which runs the backup's
  timer.
- The skill for agents ships with the command. After the first install and after every upgrade, write it where
  agents read their skills from, then commit that file there:

  ```sh
  redline skill > ~/projects/agent-setup/skills/redline/SKILL.md
  ```

  The command exists from version 0.4.0 on; an older redline fails here and leaves the file empty. The file is
  tracked there, so `git diff` shows what changed before you commit.

bootstrap.sh writes the box's other user units; writing this unit and running the install from the tag there too
would keep a rebuilt box the same as this one.

## The review archive

The private repo `evertlammerts/redline-reviews` on GitHub keeps the history of every review of every registered
repo: each review's ref, with its descriptions, threads and edits, under
`refs/redline/<repo>/<opened>-<number>-<title>`, a name taken from the review's opening that never changes. It
holds the commit ids of the reviewed branches, never their commits. `redline push REPOSITORY`, run in a repo,
sends its reviews to the repository at that URL or path; it only fast forwards and never deletes, and it refuses
the name of a remote, whose own settings would take part in the push. The hourly backup runs it for every
registered repo after the bundle, with the archive's URL at the top of its lines and five minutes for each push,
and logs a failure; it pushes with git's own credentials, on the box the bot's. Restoring goes through the
bundles, below: the archive's names are not the local numbers.

Never configure a fetch that writes into `refs/redline/` in a clone that opens reviews: with pruning on, as in your
git configuration, such a fetch deletes every review the remote lacks.

## Restoring reviews from the backup

When the repo comes back at a new path, first remove its old entry, which the review list shows as missing, with
its Remove button: `redline register` refuses a name that another entry holds.

In a repo with no review refs, a fresh clone or the repo itself once its review refs are gone, copy its bundle
from the bucket to a scratch folder outside the worktree, fetch the review refs from it, and register the repo, so
that the server lists its reviews again:

```sh
mkdir -p ~/scratch/redline-restore
aws s3 cp s3://elammert-agent-data/redline/<repo>.bundle ~/scratch/redline-restore/
git fetch ~/scratch/redline-restore/<repo>.bundle "refs/redline/*:refs/redline/*"
redline register
```

Every review comes back with its description, its threads and its pending edits. A bundle made before the reviews'
format changed holds them in the older format: run `redline migrate` after `redline register`, and the server reads
them again.

A bundle can be older than the archive. Then the next write to a restored review makes it differ from the
archive's copy, and every later push refuses that review. Before writing to it, fetch that one review from the
archive onto its number, without a `+`, so that the fetch only fast forwards and brings the newer events back:

```sh
git fetch git@github.com:evertlammerts/redline-reviews.git "refs/redline/<repo>/<opened>-<number>-<title>:refs/redline/<number>"
```
