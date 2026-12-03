# Working on CoDuck

CoDuck is a local code review tool: the author of a branch, usually an agent, opens a review with the `coduck`
command, and the reviewer reads and answers it in a web page served on localhost. Each review lives in the repo of
its branch as the git ref `refs/coduck/<number>`. `README.md` is the user documentation; read it first for what
CoDuck does and the words it uses.

## Keep the documentation current

A change to how CoDuck behaves is not done until all of these say what CoDuck now does:

- **`README.md`**, the user documentation: the quickstart and the description of every feature.
- **The help output**, `coduck -h` and `coduck COMMAND -h`: the summaries, descriptions and argument help in
  `parser()` of `src/coduck/cli.py`.
- **`src/coduck/SKILL.md`**, the instructions for agents that use CoDuck, printed by `coduck skill`.
- **`deploy/install.md`**, when the change touches installing, upgrading, the settings, the backup or the archive.

Check them for every change of a command, an option, an exit code, a default, a page control or label, a file
format or a setting, and after the change run `uv run coduck -h` and the `-h` of each command you touched and
read the output against `README.md`. A new command also goes into `COMMANDS` in `tests/oracle/test_source.py`.

## What must stay true

- A review lives only in git, under its own numbered ref, and changes only by a new commit on that ref. In git,
  the server writes nothing but review refs, commits on `main` of the state repository, commits on its comments
  refs and, in the state repository's own configuration, the one key `remote.origin.url`: it never merges,
  pushes, fetches or moves a branch of a repo it reviews. `coduck pull` writes the worktree it runs in and its
  index, and marks the edits taken in the review; it commits nothing.
- Every function of `review.py` that took a git directory and a review's number works on the review's place,
  `review.Place`: the store, the git directory that holds the review's ref, and the clone, the git directory that
  holds its branch. A read or write of the review ref, its commits, trees and blobs goes to the store; a read of the
  branch, the base, a merge base, a head or the code goes to the clone. The name the server writes a review under,
  and the reviewer's name the page shows, are read in the store; the limits of a run in the clone. An edit is made
  in the store, and the server writes no object into a clone; the one write of a review into a clone's objects is
  `coduck pull`'s, which writes the base blob of each edit it applies before git's three way merge. Until reviews
  move, these still work on one git directory, the repo of the branch: opening a review and finding the open review
  of a branch, the numbers and records of a repo, the listing and its version, `register`, `bundle`, `push` and the
  steps of a migration. Today store and clone are both that repo (`review.place_of`), and `tests/test_seam.py` keeps
  them apart, so that a call sent to the wrong one fails: rule 111.
- Products, projects and issues live only in the state repository, the bare git repository `state.git` in the state
  folder, as Markdown files on its branch `main`. CoDuck reads them from the commit `main` points at, never from a
  worktree, and changes them only by a new commit on `main`, on the condition of the branch's old value, made again
  on a clash, so that no write is lost when the server and commands write at once. Reads write nothing; the first
  change makes the repository.
- CoDuck never deletes, renames or moves a file of the state repository. A commit it makes changes only the files
  its action names, and in a file only the field, the title or the text it names: every other byte, a field it does
  not know among them, stays as it was.
- The state repository has a format, the number in its file `format`, 1 today. A CoDuck that finds another number,
  or none, reads and writes nothing there. A change to what a valid state repository is makes a new format, with a
  step in `src/coduck/migrations.py`.
- A file of the state repository that CoDuck cannot read is a problem of that file alone: CoDuck lists it, shows it
  as it is, offers no change of its header and goes on with the rest. What CoDuck writes is valid; it repairs
  nothing it did not set out to change and removes no name that leads nowhere.
- The comments on an issue or a project live only in the state repository, in a ref of the thing's own,
  `refs/coduck/comments/issues/NAME` or `refs/coduck/comments/projects/NAME`, and nothing of them is written on
  `main`: a comment moves no version of `main` and no activity of its thing. The tree of a comments ref holds
  `comments.json` and `threads/ID.jsonl` and nothing else, and a thread's log only grows. Every write is one commit
  on the ref, made by compare and swap through `review.swapped`, the loop that `review.update` runs too: on a clash
  the write reads the ref again and makes its commit again, and refuses a ref that another hand replaced meanwhile,
  one that is gone or no longer holds the commit an earlier try read. A comment needs the thing's file in `main`,
  whether it can be read or not; the ref of a thing whose file is gone stays and shows nowhere. A thread on lines
  counts them over the whole file, its header included, and follows them through `main` as a review's thread
  follows its branch. A comments ref this version cannot read, by what its newest commit holds, is refused as a
  whole, by every read, every write and `wait` at each poll, and left out of the summary; nothing repairs it.
- Git is the only record and the only signal. The server keeps no database, log, queue or change feed; the page
  and `coduck wait` read the review refs, the `wait` of issues and projects reads the comments refs, and the page
  reads `main` of the state repository, its comments refs, the bytes of the pins file and the server's digest of the
  remote to know when a page of products, projects and issues must read again. The only state the server keeps
  outside git is the reviewer's drafts, the reviewer's pins, the list of registered repos, the key that guards runs,
  and the folders of runs while they go, under `~/.local/state/coduck/` (`XDG_STATE_HOME` moves it). A run lives in
  the server's memory: nothing of it is written to git, its folder is removed when it ends, and what the server
  remembers of finished runs (the last twenty, for the page to read) is gone when the server stops. So is the
  outcome of the last push to the remote, which a new server learns again with its first push. The browser
  keeps the key, the authors whose code the reader agreed to run, and the reader's private results, none of which
  the server stores.
- The pins are the reviewer's and live outside git: `pins.json` in the state folder holds
  `{"format": 1, "projects": [...]}`, the names in the order they were pinned, readable by the user alone.
  `src/coduck/pins.py` changes it only under an `fcntl` lock on `pins.lock` beside it, and replaces it at once, by a
  temporary file, `fsync` and a rename, so that a reader finds the old pins or the new ones and two writes at once
  lose no pin. It reads exactly what the schema of the file allows and refuses anything else as a whole, whatever
  keeps it from being read (a slip in a hand edit, a folder in its place, no permission), repairing nothing; a name
  that is no project stays until it is unpinned. A pin commits nothing and moves no version. The pins stop nothing
  else: the routes of pins refuse such a file, but the feed answers its refusal as `pinsProblem` with no pins, the
  watch gives it a fixed digest, and Projects and a project's page draw without the pins.
- A change of a title, a text, a state or a list may name the value or the list it was made over (`over`), and is
  refused when the thing holds another by then, for a list another sequence of items where the change would change
  it. The compare runs inside the change that `state.write` or `state.write_many` makes, so that the compare and the
  commit are one step under its compare and swap, and a retry after another writer compares again; in a batch a
  change is compared with what the changes before it made. A change without `over`, as every command makes, is made
  over whatever is there.
- The server holds the catalog of the state repository, with the stamps of its history, for the last commit of
  `main` it read (`issues.current()`, under a lock). It is a cache of a pure function of that commit, not state: it
  is keyed by the state folder and the commit, and the first read after a commit on `main`, by anyone, builds it
  anew. What is derived from it when first asked for, as its problems and who names whom, is part of it, and nothing
  else writes into it. Hang nothing on it that the commit does not decide.
- A thread's log only grows, and no write is lost: every write is a ref update on the condition of the ref's old
  value, tried again on a clash.
- The server listens on 127.0.0.1 only. It runs code from a review in one case alone: a run that a person asked
  for in the page, where it starts DuckDB or a Python interpreter on what the page sent. Only for such a run does
  CoDuck itself reach the network, through `uv`, which may fetch a release or the packages of a run specification
  while the run prepares; what the script then does on the network is the script's own business. To say what a
  block can run on, the server asks `uv` which Pythons are installed, offline, and systemd whether it can make a
  scope: neither runs anything of a review. Reading a review runs none of its code and fetches nothing, and
  neither does any command. Besides a run, CoDuck reaches the network only through git: when the server pushes the
  state repository to its remote, and when `coduck remote URL` or the server tests a new remote. `coduck push`
  pushes review refs to an archive, the server pushes the state repository, and setting a remote pushes it once as
  its test; nothing else pushes.
- The state repository's remote is an ordinary git remote: the key `remote.origin.url` of its own configuration,
  which `coduck remote` and the routes of the remote write and take away, changing no other key. CoDuck reads no
  other setting of the remote and owns no credentials: what git's configuration and environment hold, credentials,
  push addresses and rewrites of addresses among them, is the user's, used as it is, and git's words are shown as
  git gave them. A URL is checked for two things alone: one line without white space or control characters, and not
  the origin of a product, by host and path without regard to case (`remote.one_repository`). Setting a remote first
  pushes what there is to the URL within `TEST` seconds, or runs `git ls-remote` while the state repository holds
  nothing to push, and writes the key only when that went through; otherwise it is refused with git's words and
  nothing changes.
- Besides that test, only the server pushes, from the pusher in `src/coduck/remote.py`: `git push origin` with
  `main` and each comments ref named as `SHA:REF`, never forcing, deleting or sending tags, once when it starts and
  within `SOON` seconds of a change by anyone, all that changed in one push, one push at a time; a test of a new
  setting runs beside it, and two settings at once run two tests, which harm nothing since none forces. Nothing ever
  fetches from the remote. A failed push is said, with git's words, and no push is tried again for its own sake: the
  next change, Try again, a new setting or a start pushes, and takes along what an earlier push did not bring. The
  pusher reads the configuration and decides to push under its lock, so that no push starts for a remote taken away
  meanwhile. A push is stopped with its process group after `TIMEOUT`, when the server ends and when the server sets
  the remote anew, and a test of a new setting after `TEST` and when the server ends; nothing of their groups is
  left running once they have ended, and no wait on their processes is without a bound. `SOON`, `TIMEOUT` and
  `TEST` are read from the module each time they are used and copied nowhere while it loads, as a default argument
  would copy them, and `remote.py` imports neither `server.py` nor `cli.py`: the tests set the three on the module
  before a server starts.
- A run has the permissions of the user the server runs as and is no sandbox against that user's own files. What
  must hold is narrower: only a program of the kinds rule 72 names can be started (an installed or built DuckDB,
  a released version by its number, the branch's `.venv`, a run specification), every request about runs carries
  the key (`key` in the state folder, readable by the user alone, printed by `coduck key`), a run stays within
  its limits, and a run can always be stopped, with every process of it.
- The server side uses the Python standard library alone. The page is plain JavaScript with no build step; the
  files in `src/coduck/page/vendor/` are copied unchanged from their projects, each library with its licence
  beside it, which `pyproject.toml` names so that the package carries them.
- CoDuck's settings are the git configuration keys `coduck.webuser`, `coduck.cliuser`, `coduck.runseconds`
  and `coduck.runmemory`. It has no environment variables of its own. The remote of the state repository is git's
  own key `remote.origin.url`, in the state repository's own configuration alone.
- Every write records its side: the `role` of each event, the `Role` trailer of each review ref commit and the
  `Role` trailer of each commit on `main` of the state repository, `reviewer` for the server and for a message that
  a command posts for the reviewer with `-w`, and `agent` for every other write of a command; a migration, and the
  commit that makes the state repository, write for neither side and record none. A message posted for the
  reviewer also records the name the command runs under, `through` on its events and the trailer `Through` on its
  commit, and `wait` and `show -u` count it as that name's own.
  Whatever tells the two sides apart reads that side and compares no name with a setting. The one reading by name
  is of a write from before sides were recorded: it is the reviewer's when its author is among the `reviewers` that
  the review's migration pinned.
- A review's stored form has a format, the `format` of `review.json`. Any change to what a valid stored review is
  makes a new format, with a step in `src/coduck/migrations.py` and the schemas of the new format under
  `src/coduck/schema/<format>/`. Readers know the current format only and hold no fallback for an older one;
  `coduck migrate` brings older reviews to it.
- Through format 5 CoDuck was named redline: a review was the ref `refs/redline/<number>`, its commits named the
  version in the trailer `Redline`, and the state folder was `~/.local/state/redline/`. A review still under that
  ref is in an older format and is refused like one; only a migration reads it, and moves it, and a backup
  copies it as it is. The old name stands
  in `review.py` (the former ref and state folder), in the help of `migrate` in `cli.py`, in
  `tests/gitfixtures.py`, in the schemas of formats 1 to 5, and where `README.md`, the skill and
  `deploy/install.md` tell how to move. A test names those files and
  counts the lines in the code.

## Layout

- `src/coduck/git.py`: the only module that runs git.
- `src/coduck/common.py`: what every module shares: the refusals, the screen names and the writer with its side,
  the state folder, times, the version of the package, the tries of a compare and swap and the trailers of a
  commit's message. It imports `git` alone, and the other modules take these names from it, never from `review.py`,
  so that `review.py` can import `state` without a circle: a module imports only those before it in the order
  `git`, `common`, `tasks`, `state`, `pins`, `issues`, `review`, `comments`, `remote`, `migrations`, `runs`,
  `server`, `cli`.
- `src/coduck/review.py`: the place of a review, review refs, events, numbering, anchors and how they move, edits,
  notes, drafts, the listing, the state of a review and what is new for the reviewer, bundle and push.
- `src/coduck/migrations.py`: one step per format, and what `coduck migrate` runs.
- `src/coduck/schema/<format>/`: the JSON Schemas of `review.json`, of one event of a thread's log, of an
  edit's record and, from format 3, of a note, for each format. CoDuck itself validates nothing with them; the
  tests do. This folder holds the formats of a review and nothing else.
- `src/coduck/stored/<what>/<format>/`: the JSON Schemas of what CoDuck stores besides reviews, as
  `stored/pins/1/pins.schema.json` for the pins file, and `stored/comments/1/`, with `comments.schema.json` and
  `event.schema.json`, for the `comments.json` of a comments ref and one event of a thread's log there. The package
  ships them as it ships the review formats, and again only the tests validate with them.
- `src/coduck/tasks.py`: the header of a Markdown file, read and written, what is wrong with one, and why a file's
  bytes are no text, which the files of the state repository are read and written with.
- `src/coduck/state.py`: the state repository: where it is, making it, its format, reading the commit on `main`,
  writing one commit by compare and swap, and the history of each file. `write_many` makes many changes into one
  commit, each in its order on what the ones before it made, by the same compare and swap, and `write` is a batch of
  one. A batch changes files that `main` holds and no other: creating a thing is a write of its own.
- `src/coduck/issues.py`: products, projects and issues: names, ids and words, titles and texts, the fields of each
  kind, references, the board, what blocks an issue, the problems, the views the command and the server show, and
  every change, each made by a maker (`set_value_change`, `add_items_change` and the like) that the command, the
  single routes and `POST /api/changes` all run, with the catalog a change reads, which a batch keeps up to date
  between its changes by reading again only the files written (`change_catalog`); also what only the page asks
  for: the search, the feed, the watch, the loops, and the memo of the catalog (`current()`).
- `src/coduck/comments.py`: the comments on issues and projects: their refs in the state repository, reading one and
  the refusal of one this version cannot read, the view the command and the server show, the actions and the one
  commit each writes, the summary that the page's rows count from, and what the `wait` of issues and projects reads.
- `src/coduck/remote.py`: the remote of the state repository: its URL, checked, tested, set and taken away, and the
  pusher, the server's thread that pushes `main` and the comments refs there, with Try again, the view the page reads
  and the digest of the watch.
- `src/coduck/pins.py`: the reviewer's pins, the file `pins.json` in the state folder, read, written under its
  lock, pinned and unpinned.
- `src/coduck/cli.py`: the command, also run as `python -m coduck`.
- `src/coduck/server.py`: the HTTP server and its routes.
- `src/coduck/runs.py`: what a block can run on, the key, the limits, the folders of runs, and the runs
  themselves: SQL through DuckDB's command line program, Python through the driver.
- `src/coduck/driver.py`: the program that runs a Python script's parts inside the interpreter of the run. It
  uses the standard library alone, is started as a file and is never imported by CoDuck.
- `src/coduck/page/`: the page, plain JavaScript modules that the browser loads as they are, with no build step.
  `index.html` links the stylesheets and loads `app.js`, which imports the rest; each file names at its top what
  it takes from the others and what it offers them. `index.html` also names every module in a `modulepreload`
  link, so that the browser fetches them in one round: a new file gets a line there. The mark, a C around a
  ring with an orange bill, is drawn twice: in `state.js` for the top bar, in the page's text colour with no box,
  and in `favicon.svg` for the browser's tab, white on a dark tile.
  - Every address is a load of the page of its own: `app.js` asks `router.js` which view the address shows, draws
    the top bar and starts that one view, and nothing goes from one view to another without a load. The top bar is
    `header#appbar.appbar` in `index.html`, outside `#app`, and `shell.js` draws it on every page. The review list
    and a review draw `#app` as they always did, and a review keeps its own bar, `.topbar` in `#chrome`, as a
    second row under the top bar; every other view draws into `main#ck-main` inside `#app`.
  - `core.js` holds logic without page state (diff rows, highlighting, Markdown and its links, headers and
    checkboxes, aligned scrolling, copies of drawn diagrams, the reviewer's waiting changes laid over the files of
    the head) and offers it as one object, `CoDuck`, also `window.CoDuck`. `blocks.js` holds runnable blocks and the
    `output v1` block, DuckDB's drawn table read into cells and the comparison of outputs, reached through `CoDuck`.
  - The page itself: `state.js` (the state, icons, small helpers, requests, the toast), `list.js` (the review list,
    the reviews of the feed, the count of what is new on the feed button, and the keys of the list), `review.js`
    (reading and writing a review, the review bar and header, the Overview and notes, the dialogs, the redraw that
    keeps the reader's place), `files.js` (Files changed: cards, tree, diff, folds, rendered and split views,
    diagrams), `threads.js` (threads, composers, drafts, Post all, and the pieces that `comments.js` draws with too:
    the shell of a message and its time, the line of a resolve or a reopen, the lines an outdated thread was written
    on and the numbers of a thread's messages), `edits.js` (edits, what waits on a file
    and the editor of a whole text), `runs.js` and `picker.js` (running blocks: the runs; what a block runs on and its
    dialogs), `actions.js` (what each control does), `app.js` (the events, moving through the review, the
    poll, the start, and which view an address starts).
  - The top bar and the pages of products, projects and issues: `things.js` (the requests to the routes of the
    state repository, their answers kept until `main`, the comments or the pins move, the writes, `changes`, many
    changes as one commit, the watch that polls `/api/state/watch`, the reads and writes of the remote, which follow
    the watch's `remote` alone and make no view read again, `drawn`, which resolves once every view has
    drawn what the page read after the last write, and the addresses of things), `router.js` (the table of
    addresses, and a name given by its id or its words turned into the full name, or the notice that none or several
    fit), `shell.js` (the top bar,
    the feed, the settings menu with the row of the remote, the notice under the bar and the remote's dialog, the
    search, the keyboard shortcuts dialog with `?`, the keys of the page shown, and
    Escape, which closes the shell's own popovers first), `ui.js` (every piece the views share, as pills, chips,
    heads, rows, the problem box and the labels editor, and every shared behaviour: menus, finders and pickers,
    dialogs, toasts, the editors of a title and of a text, `keepPlace`, which keeps the reader's place through a
    redraw, the `data-do` dispatcher, `commit`, the one writer of many changes as one commit with its message and
    its Undo, and `inTurn`, the one turn such writes share, which ends when the page has drawn the write),
    `listbar.js` (the list pattern: the search field, the bar with its states, toggles, filter menus and sort, groups
    that fold, the filters read from and written to the address, the counts, the cursor of `j` and `k`, the rows
    checked of each bar, Select all and the action menus, and `selectAll`, the one place that draws an open action
    panel again from the rows checked now, or closes it), `board.js` (a project's board in its two layouts, its
    filters, Accept, Accept all, Add issue, the drags of rows and cards, and Shift+J and Shift+K), `comments.js` (the
    comments on an issue or a project wherever a view shows that thing, on the page of an issue, on the tab Brief of a
    project and in the preview of the inbox: the section of the comments, the threads and composers under the blocks
    of the text, the fold of a long text, the thread an address names, the words not sent, and the marks of open and
    waiting threads on rows and cards), and one module per view: `issues.js`, `issue.js`, `inbox.js`, `projects.js`
    (with the pins), `project.js`, `products.js` (the list and one product) and `problems.js`.
  - A view offers `mount(root, params)`, `refresh(change)` and `keys`, the literal table of its keys for the
    shortcuts dialog, and may offer `key(event)`, which gets the keys no field, menu or dialog took. `app.js`
    mounts the one view of the address and calls its `refresh` after every change the watch hears of, by anyone,
    and after a read that answered another version of `main` than the watch last told, or got no answer; the view
    draws again in place with `keepPlace`, which keeps the focused control and the open editors, and never
    reloads. A read that fails once the view has drawn leaves it as it is, with one toast for a run of failures
    (`failedRead` in `ui.js`). Every request of `things.js` fails after 20 seconds without an answer.
  - Controls of the review page carry `data-act`, which `app.js` dispatches to `ACT` in `actions.js` from its
    listeners on the document. Controls of the other pages carry `data-do`, which `ui.js` dispatches through
    `on(name, fn)` from the listener that `listen(root)` puts on the view's root, and the top bar's are handled by
    `shell.js` on the bar itself. The two stand side by side, and neither handles the other's controls. A `data-do`
    control whose handler gives a promise ignores another click or Enter until it ends, and a control is known
    across a redraw by `controlOf`: its tag and its `data-` attributes but the count it shows.
  - Keys: the shell stops no key event and changes nothing of the keys of a review or of the review list, which act
    as they always did. On the other pages a key held down reaches the view once, but for `j`, `k` and the arrows,
    and Enter on a focused control is that control's.
  - A name a file imports is read only there, so a variable lives in the file whose code changes it.
  - The files load in one order, which follows from the imports starting at `app.js`: `blocks.js`, `core.js`,
    `state.js`, then the rest, `app.js` last. Functions may call across files freely, since a call
    happens after everything has loaded. A value that is built while a file loads (a top level `const` that reads
    another file's name) may read only files that loaded before it: today such values in the files of the review
    page read `blocks.js`, `core.js` and `state.js` and nothing else, `app.js`, which loads last, holds the table
    of the views, and the modules of the top bar and of the other pages may hold none (see "Things that are easy to
    get wrong"). `core.js` and `blocks.js` import each other: `core.js` puts
    `blocks.js`'s functions into `CoDuck` while it loads, which works because `app.js` is the one way in. Load
    nothing of the page from another starting point, and add no such value that reads a file later in the order.
  - The stylesheets, joined in the order `index.html` links them, are one cascade: `style.css`, `files.css`,
    `threads.css`, `dialogs.css`, `list.css`, `runs.css`, then those of the top bar and the other
    pages, which come last: `shell.css`, `ui.css`, `lists.css`, `board.css`, `issue.css`, `inbox.css`,
    `projects.css`, `products.css`, `problems.css`, `comments.css`. `style.css` makes `body` the column that holds
    the top bar above `#app`. A new stylesheet must be linked, and where it stands in that order decides which rule
    wins.
- `src/coduck/SKILL.md`: the skill for agents, shipped in the package.
- `deploy/`: the user service, the install and upgrade steps, and the backup script.
- `tests/oracle/`: the tests that state the behavior CoDuck must have, one file per group of rules. `tests/`:
  tests of the implementation. `tests/gitfixtures.py` builds the temporary repos. `tests/statecases.py` is the table
  of names, words, titles, headers as read, header writes, lookups, boards and the broken set;
  `tests/statefixtures.py` builds state repositories. `tests/migrationcases.py` holds the forms of epic and task
  files, data that no test reads yet, kept for the migration that will make issues of them. `tests/pagefixtures.py`
  holds what the tests of the pages of products, projects and issues share: a Chromium of each test's own and a tab
  that fails the test on any error the page raises, the example state, the state of 500 issues, and the helpers
  that find the `data-cd` hooks. `tests/listcases.py` is the table of the list bar on Issues, and
  `tests/boardcases.py` the table of a project's board in its two layouts.

## The specification

The tests in `tests/oracle/` are the specification. Changing what one of them expects is a change of design:
propose it to the maintainer, and do not make it to get a test to pass. When the work meets a case that no test
decides, stop and bring it to the maintainer with a recommendation.

Docstrings cite rules by number, such as "Rule 5". The rules are in `plan.md`, the maintainer's untracked notes on
the design, present in some checkouts; when it is there, read the rule and the tests it names before you change the
code under it. `plan.md` also holds the history of the design, and parts of it no longer hold: CoDuck no longer
merges, for one. Where it differs from the code and the tests in `tests/oracle/`, the code and the tests hold, and
the difference goes to the maintainer.

## Checks

```sh
uv run pytest -q -n 12
uv run ty check
uvx ruff check
```

All three must be clean before a change is ready. The suite takes about three minutes with twelve workers and
about half an hour one test at a time (`uv run pytest -q`); every test has a home folder, a repo and a server of
its own, so they run side by side. A test that fails only when run in parallel is run alone before it is called
flaky: a failure that depends on load is worth knowing. The page tests drive Chromium through Playwright; where it is
missing, `uv run playwright install chromium` fetches it. Each change of code gets a test that fails without it.

The tests of runs use stand-in programs for DuckDB and `uv` (`tests/runfixtures.py`); the ones that need the real
thing run when the machine has it and are skipped with a reason otherwise: DuckDB 1.5.6 and 2.0.1 under
`~/.duckdb/cli/` in the real home, and for a run specification what `uv` holds in its cache. No test fetches or
builds anything, and after every test nothing of a run may be left: no process, no scope, no folder.

After every test, every review ref the test left in a repo must be valid in the schemas of its format, and every
comments ref in the schemas of comments, under `src/coduck/stored/comments/`. A test that writes an invalid review
or comments ref on purpose opts out by name, in `INVALID_ON_PURPOSE` in `tests/conftest.py`.

The tests run in a home and a state folder of their own. When you try CoDuck by hand, do the same: set
`XDG_STATE_HOME` to a scratch folder, work in a scratch repo, and run the checkout's own command there by its full
path, `<checkout>/.venv/bin/coduck`, which `uv sync` makes; start the server with its `serve -p 0`. A bare
`coduck` is the installed release, not this checkout, and so is a server that runs as the service. Without the
scratch state folder, a command registers its repo with that server's list.

## Rules on text and form

Tests enforce these, except where a line says otherwise.

- **No double hyphen** anywhere in `src/` and `tests/`, in code, comments, CSS, JavaScript or text. The exceptions:
  string literals that are no docstrings in `src/coduck/git.py` and `tests/gitfixtures.py`, which hold the
  arguments passed to git; the two lines of three hyphens around the front matter of `SKILL.md`; and the vendored
  libraries. In `deploy/`, another tool's long option may stand in a command line inside a fenced block, or in a
  line of a shell file that is no comment, when the paragraph just above the block, or the comment just above the
  line, holds the words "long option" and says why. Build such a string in a test as `"-" * 3`.
- **`README.md` and this file** are read by no test: hold them to the same rule by hand. Write Markdown lists where
  a table would need a row of hyphens, and describe a header's lines of three hyphens in words.
- **The command has no long options.** Options are single letters or plain words, and help is `-h` only.
- **The page's test hooks** are `data-cd` attributes. Keep them when you change the page, and give a new control
  one.
- **Headers are read twice**, by `tasks.py` for the command and by `core.js` for the page, and both are tested on
  the table `HEADERS` in `tests/statecases.py`. Change the two readers together, with a case in the table.

## Things that are easy to get wrong

- Every git call goes through `git.py`, which runs git with hooks and replacement objects off and a pinned diff
  format, so that a repo's own configuration cannot change what a review reads or writes. Do not call git from
  another module.
- A command writes under the name its `-n` gives, or else under `coduck.cliuser`, and the server as
  `coduck.webuser`; with `-w`, `reply` and `comment` write as `coduck.webuser` through the command's name, those of
  issues and projects as the web user of the state repository. News for a waiting caller is every commit on the
  review ref by another name, a commit's name being its `Through` trailer when it has one beside `Role: reviewer`
  and its author otherwise, plus a Done by anyone, and never a migration or a note; for the `wait` of issues and
  projects it is every commit on the comments ref by another name, read the same way, and never a change of the
  thing's file on `main`. The state of a review and what is new for the reviewer come from the side each write
  recorded and from the word that names each commit's action in its message, so the names of the actions are part
  of the behavior: `NO_WRITE`, `NO_NEWS` and `NO_ACTIVITY` in `review.py` list those words, and a new action
  goes into them on purpose. A run specification (`spec`) is in the last three: it changes no state, is news for no
  one and does not move the review's last activity. A message the reviewer posted through a session answers the author's messages and is no look at the
  review: what else is new for the reviewer counts from their last write of their own.
- A review has no turn. Its state (needs input, approved, ready) says how far it is, and three things end an
  approval: another head of the branch than the one the approval recorded, a description or base other than the
  approval's, and a message with the mark needs input, an event `needs-input` in the conversation written in the
  message's commit. A message without the mark, a later Post all with Comment and a reopened thread end nothing.
  Heads are compared, not times, so a reset and a rebase end it too. A note is a fact about the review: it changes
  no state and is new for no one, and it moves the time of the review's last activity. The ready signal is marked
  for the reviewer until either side writes again, an author's note included.
- A thread follows its lines by git's plain line diff from the commit it was written on to the head. There is no
  matching by likeness, no diff that ignores white space and no rename detection, on purpose. An outdated thread
  sits where that same diff put its lines, its `place`, while its `position` stays empty: what needs exact lines,
  a suggestion for one, reads `position` only.
- Reviews written by older versions are migrated, not read differently. What an older version wrote and the
  current format still allows stays as it is: the states `merged` and `closed`, events without a `role`, edits
  without a `change` field, drafts without a time. A migration adds a commit; it rewrites nothing in a thread's log
  or in the ref's history. The step to format 3 turned the note of a done review into a note. The step to format
  6 moved the refs: the commit of each review, then one transaction for all the reviews of a repo that creates
  each ref under the new name and deletes the old one. A commit written before it keeps its `Redline` trailer, which
  nothing reads: no version trailer is read back.
- The form of a runnable block and of an output block is read by the page alone (`blocks.js`), on the table of cases
  in `tests/outputcases.py`; the server never reads Markdown for it. It returns the fields of an output's header
  and the text, and the page writes the block. Change the form with a case in the table.
- An output stands alone and proves nothing: CoDuck never marks one as stale or as verified, and anyone may write
  one by hand. Do not add a check that ties an output to its code.
- A run is stopped by its process group and its scope, asked first and killed after a grace period. Never wait on
  a process, a pipe or `systemctl` without a bound, and never let the end of a run skip its bookkeeping: a run
  that reads as going for good holds one of the two places.
- Never configure a fetch that writes into `refs/coduck/` in a clone that opens reviews: with pruning on it
  deletes every review the remote lacks.
- Build a state tree with `git.tree_with`, never `write_tree`, which writes every file with one mode and would turn
  a link or a submodule that a hand commit added into a plain file.
- The first word of the subject of every commit CoDuck writes on `main` of the state repository names its action,
  one of `state.ACTIONS`; a commit made by hand may say anything. A change of many things has one action, so the
  joined subjects of its changes start with that word too. The first word of a commit on a comments ref is
  `comment`, `reply`, `resolve` or `reopen`, and no such commit is ever made on `main`.
- The page writes no header of a state file: the server does, through `tasks.with_field`.
- The commands of the state repository read the screen names in the state repository, never in the repo they run
  in, and those that write nothing leave `-n` unread.
- No top level value of a view, or of any module of the top bar and the other pages, reads another module: their
  tables are literals, and `IC`, the lists of states and the like are read inside functions. `app.js` imports
  every view, so every view module loads on every page, in an order the imports decide.
- A view registers its `data-do` handlers with `on()` in its `mount`, never while the module loads. `on` keeps one
  table for the whole page, so a handler registered at load would take a name over on every page, and the last
  module to load would win; registered in `mount`, a view replaces a shared default of `ui.js`, as `title-edit`,
  on its own page alone.
- The top bar is `.appbar`, `#appbar`, never `.topbar`: `.topbar` is the review bar, which `fitTopbar` narrows and
  tests find by that class.
- New rows never carry `data-cd=row`: on a plain click anywhere in such a row, the document handler of `app.js`
  goes to its `data-href`, as a row of the review list does. A row of the other pages has a hook of its own, as
  `issue-row` or `board-row`, and its controls use `data-do`, so that `ACT` and the document handlers of the
  review page stay as they are.
- A composer of comments belongs to one thing, and in it to one place: a new comment, a reply to a thread, or the
  lines of a passage. Its identity holds the thing: its element, field and buttons carry `data-thing` (`KIND NAME`)
  and `data-key`, its field's `data-keep` is `cmp KIND NAME KEY`, and its field is looked up by that identity, so
  that the press-once rule, `keepPlace` and a post on one issue never take the composer of another for its own,
  also where the inbox's preview moves from one issue to the next.
- What is typed in a composer and not sent is kept for the tab in session storage, one entry per composer,
  `coduck.comment KIND NAME|KEY`, until it is posted or cancelled; a redraw, a reload, a link and the inbox moving
  on all read it back from there. A refused why of the inbox's Cancel goes there too, as the text of a new comment.
- The text and the comments a page shows are of one commit of `main`: `passage-comment` is offered only while the
  comments' `main` is the version the text was read at, and when the two differ both are read again. A passage is
  posted on the lines, the `main` and the `textLine` of the comments it was opened with.
- A comment on a passage is judged on the innermost block that holds the selected words, by that block's own
  words: its rendered text outside the blocks nested in it, and its own lines, from its first line to its last line
  of own words before the first nested block. While the own words hold as many line breaks as the own lines hold
  line endings, the comment is on the lines of the selected words, a word's line being the block's first line plus
  the breaks before it. Where they hold fewer, as where a code span or a link's title crosses a line ending and
  CommonMark makes a space of it, the comment is on the block's own lines, never on those of the blocks nested in
  it. The quote is the selected words either way. `lineAt` in `comments.js` is the code. A change to the rendering
  of Markdown that swallows or adds a line break moves a block from one case to the other.
- A thread of comments has the same form as one of a review: the shell of a message and its time, the line of a
  resolve or a reopen and the lines an outdated thread was written on are those of `threads.js`, which both draw
  with. Change them there, once, and keep no second copy in `comments.js`.
- A new action on many things goes through `commit` in `ui.js` and `POST /api/changes`, one change per row: one
  commit, its message, its Undo and its turn. Never write many things by a loop of single writes.
- An Undo, and every inverse change, is built from the answer of the write, the results' `wrote`, `was` and `items`
  and the `over` the forward change carried, never from a read: a read can be of another commit than the one the
  write made. It inverts only the changes that wrote, in the reverse order, each over what the write left.
- A lock on a control, and the turn of a pick or a move, ends when the page shows the result (`drawn()`), not when
  the server answers: a second pick before the rows are drawn again would act on rows as they were.
- A page test waits for what a request brings before it reads the page: a view draws once its reads have come
  back, and the counts of the top bar once the feed has. Read a row, a count or a notice through `expect`, which
  waits, never at once after `goto` or a click.

## Releasing

The live server runs a release installed from a tag, never this checkout. A release sets `version` in
`pyproject.toml`, tags that commit with a message (`git tag -m "coduck 0.23.0" v0.23.0`; where git signs tags, a tag
without a message fails), stops the service, installs from the tag, runs `coduck migrate`, starts the service, and
refreshes the copy of the skill that agents read with `coduck skill`. The service is stopped first so that no
server of the older version writes into a review of the new format. The steps are in `deploy/install.md`; update the
version numbers in its examples and in the quickstart of `README.md`. Committing, tagging, pushing and installing
each need the maintainer's word.

Pushing a release tag publishes: the workflow `.github/workflows/publish.yml` builds the package from a pushed tag
`vX.Y.Z` and uploads it to PyPI as `coduck`, by trusted publishing, with no token stored anywhere. It refuses a tag
that is not the version in `pyproject.toml`. A version on PyPI can never be uploaded again or taken back, only
yanked, so a tag is pushed only when the release is meant for everyone. The same workflow can be run by hand for a
tag that is already there.
