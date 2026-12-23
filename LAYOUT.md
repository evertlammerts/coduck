# CoDuck layout

Where things are: each module of `src/coduck/`, each file of the page, the documentation and the deployment files, and
the tests with what their fixtures hold. `AGENTS.md` says which part to read for which change, and `INVARIANTS.md`
holds the rules each part must keep. Keep an entry true when you change what it describes, and give a new module,
page file or fixtures file an entry of its own.

## The modules of `src/coduck/`

- `src/coduck/git.py`: the only module that runs git. `git.passed` and `git.clone_passed` run git as the user typed
  it, for the wrapper commands alone, with none of the options of `git.run`, `git.worktrees` lists the worktrees of
  a repo, which they read before and after it, and `git.own_repository` says whether a folder is the top of a
  repository of its own, as the clone `coduck clone` registers must be. It keeps one `git cat-file` open in its batch
  command mode for
  each repository a process reads (`Batch`, rule 426), which every reader of objects shares; the facts a process
  remembers while a command or the server runs (`remembering`, rule 425), each beside a stat of its folder, of the
  file HEAD there and of its configuration file, and asked of git again when one of them differs: the variables that
  name a repository, the shared git directory of a folder, where a repository is and that the state repository is
  bare; and what one operation, a command or one request of the server, reads once (`operation`, rule 427): the refs
  of each repository and the configuration of each git directory.
- `src/coduck/common.py`: what every module shares: the refusals, the state folder of the machine (`state_dir`),
  found once as a command starts where the variable `CODUCK_STATE_HOME` or CoDuck's config file names it
  (`state_place`, `config_path`, `tool_config`),
  its state repositories (`repositories`, `is_repository`), the current one, read once as a command starts
  (`current`, `chosen`, `make_current`), the folder of each (`repository_dir`, `located`) and the path of the state
  repository in it, the signal of a change there, written and read (`signal`, `signalled`), the settings, read there
  alone (`settings`), the screen names and the writer with its side,
  times, the version of the package, the tries of a compare and swap, and a commit's message: the action id that
  names a write, the one line of what it was made over and the trailers; the letter of this instance as its state
  repository's folder holds it (`letter_of`), and a file written anew durably (`durably_written`). It
  imports `git` alone, and the other modules take these names from it, never from `review.py`, so that `review.py`
  can import `state` without a circle: a module imports only those before it in the order
  `git`, `common`, `names`, `model`, `filters`, `tasks`, `actions`, `state`, `clones`, `assets`, `pins`, `issues`,
  `review`,
  `links`,
  `comments`,
  `watch`, `remote`, `migrations`, `runs`, `server`, `wrappers`, `gh`, `syncconfig`, `syncvalues`, `syncplan`,
  `syncdb`, `syncstores`, `syncgithub`, `syncrun`, `synccommands`, `syncsetup`, `herdr`, `upgrade`, `cli`.
- `src/coduck/names.py`: the names of reviews named by their branch, `PRODUCT:BRANCH` for the first round and
  `PRODUCT:BRANCH:N` for a later one: a name made and read back (`name_for`, `parts`), git's rules for a branch name,
  held here with no git run (`is_branch`), whether a text is a review's name of either form (`is_review_name`), the
  ref of such a name under `refs/coduck/branches/` and the name of such a ref (`ref_of`, `name_of`), the round a new
  review of a branch takes (`next_round`), what a short form of a name stands for (`in_full`, `by_branch`), and the
  branch name of a base given as a full ref (`base_name`), which the migration reads. It imports no other module of
  CoDuck, so that nothing it loads runs git, and so holds the rule of a name of before 1.5.0 itself, the rule of
  `issues.NAME`, which `tests/test_names_rule_more.py` keeps the same.
- `src/coduck/model.py`: the model of what a write does when several instances share one state repository, as
  functions of values: how two commits stand to each other (`relation`), what the sync does next for one ref of the
  state repository (`sync_step`, on the table `SYNC`), whether one part of a write lands where it would apply
  (`lands`, on the table `RULES`, a review's rows on a `Review` and those of a comments ref on `Comments`, and
  `merged` for a text merged by lines), what a request checks before a write is
  made at all (`approval_request`, `done_request`, `ready_remote`), and the state of a review, read from its own
  record and history by walking the history through the table `TRANSITIONS` (`review_state`), with every word they
  give the user in `WORDS`. The model runs no git and reads no file, no clock and no setting: it imports `common`
  alone, and none of the names of `common` that run git, which `tests/test_seam.py` checks, and the code that reads
  git builds its inputs and acts on its answers.
- `src/coduck/filters.py`: the filter language, one line of text that says which things of a kind a list shows,
  rules 958 to 963: the parse of a text into a tree, which knows no attribute (`parsed`, with the limits `LENGTH`
  and `DEPTH`, and `NESTED`, the deepest that the nodes of a filter stand); the four kinds of node (`And`, `Or`,
  `Not`, `Condition`), which refuse what is no tree as they are made, the two that join any number of nodes
  (`all_of`, `any_of`) and the conditions of a tree in the order of its text (`conditions`); the JSON form of a
  tree, written and read (`as_json`, `tree_of`); the one text a tree is written back as (`written`); the table of
  the attributes of a kind of thing, each with one of six types (`Table`, `Attribute`, `TYPES`), and the check of a
  tree against one (`checked`); the refusal with its place in the text (`Invalid`, a `common.Malformed`); and the
  walk, which answers a checked tree for one thing from a function that reads one attribute of it (`matches`), with
  the one function that folds a value (`folded`), the start of a day (`day_start`) and the id of a name (`id_of`,
  by `ID`, which repeats `issues.LEADING_ID`). It holds no table of attributes itself: that of an issue is in
  `issues.py`. It is pure as `model.py` is:
  it runs no git and reads no file, no clock and no setting, and of CoDuck's modules it imports `common` alone, of
  which it names `Malformed` and `CONTROL` and nothing else, which `tests/oracle/test_filters.py` checks.
- `src/coduck/actions.py`: the log of actions, rules 380 to 385: its records read and checked (`read`, `parsed`),
  the write lock with recovery first (`locked`), an entry appended (`append`) and the mark (`applied`), how a
  part's commit is made (`APPLY`, by the family of its ref) and what a step building refs has built so far
  (`built`), the readers (`pending`, `held`, `held_items`, `counts`), the one maker of an entry (`entry`), what
  each family does once recovery finished an entry or a way back to drafts, or a replay held an entry back
  (`FINISHED`, `RESTORE`, `HELD`), and the records of later steps: a push the remote took (`accepted`), a taking in
  of what the remote holds (`take_in`), a replay on it (`replay`), a try again (`retry`), the first step of a way
  back to drafts (`back`) and a drop (`drop`); and what the sync reads of the log (`ref_states`,
  `remote_problems`). It imports `git`, `common` and `names` alone, and none of the modules whose parts it builds,
  so that `state.py`, which comes after it, writes through it. A process that lives reads at each hold only what
  was appended to the log since it last read it, where the file is the one it read, only grew and still holds its
  last record where it read it (`actions.SEEN`), and else the whole file.
- `src/coduck/clones.py`: the registry of clones of this machine, `clones.json` in the state folder: the clones of
  a product (`of`) and the products of a clone (`products_of`), adding one under the lock (`add`, and `added` for a
  holder of the lock) and taking one out (`drop`), read and written whole, a file this version cannot read being
  empty for a reader (`read`) and refused for a write (`writable`).
- `src/coduck/review.py`: a review in the state repository: its place, its ref, this machine's clone of it
  (`clone_of`, by the order of `chosen`, which the listing takes from each clone's branches read once in a
  `Registry`), finding it by a name, an id, words or a branch (`found`), as the open review of a branch of a clone's
  product (`here`), and the clone a command reads its code in (`command_clone`); the products of a clone
  (`clone_products`) and the product of an open (`product_for_open`); opening one, named by its product, branch and
  round, under the lock; its product and its labels (`change_product`, `change_labels`); the registry's writes of a
  command (`register_clone`, `unregister_clone`); the remote the ready signal checks (`remotes_holding`, with
  `model.ready_remote`); the versions of its ref, by action
  id or commit (`version_of`, `in_chain`, `check_version`); events, anchors in their three forms and
  how they move, threads in the order they were opened (`opened_threads`), edits, notes, drafts, the listing and its
  version, the state of a review and what is new for the reviewer, the state as the ref records it, which the
  watch reads (`recorded_status`), the resolved threads answered after a caller's last write (`answered`), and the
  views the command and the server show, one level of the tree of a head (`tree_view`) among them.
- `src/coduck/links.py`: links to files of other repositories on a forge: the table of forges (`FORGES`, whose one
  entry is github.com) and the rules its templates keep (`broken`), the shape of such an address (`github_file`), the
  clones that reviews name whose remotes name its repository (`known`), the ref and the path a clone reads it as
  (`resolved`), the view of the file the page shows (`linked_view`), the repository of a remote's URL
  (`remote_repository`), and the address that `coduck link` prints (`address`).
- `src/coduck/migrations.py`: the steps of formats 1 to 7, which run in a clone, the step to format 8 (`to_8`), the step
  to format 9 inside the state repository (`in_store`, with `taken_in` for what the remote holds further than this
  state repository, `to_9` for a review's record and `pinned` for the pins file
  of before 1.5.0), and `coduck state migrate`: the clones of the list of registered repos of before 1.0.0, the map
  file, the plan, the reader of epic and task files, the build and the one transaction in the state repository, its
  checks, and taking the reviews out of the clones; and the names of before, the ref and state folder of formats 1 to 5
  and that list.
- `src/coduck/schema/<format>/`: the JSON Schemas of `review.json`, of one event of a thread's log, of an
  edit's record and, from format 3, of a note, for each format, 9 the current one. CoDuck itself validates nothing
  with them; the tests do. This folder holds the formats of a review and nothing else.
- `src/coduck/stored/<what>/<format>/`: the JSON Schemas of what CoDuck stores besides reviews, as
  `stored/pins/1/pins.schema.json`, `stored/pins/2/pins.schema.json` and `stored/pins/3/pins.schema.json` for the
  three formats of `pins.json` in the pins ref, `stored/syncconfig/1/syncconfig.schema.json` for a sync config of the
  GitHub sync in format 1, and
  `stored/comments/1/`, `stored/comments/2/` and `stored/comments/3/`, each with `comments.schema.json` and
  `event.schema.json`, for the `comments.json` of a comments ref and one event of a thread's log there in the three
  formats of comments, 3 the current one. The package
  ships them as it ships the review formats, and again only the tests validate with them.
  `stored/issuefile/1/` holds the two files of data of the Issue File Header Specification: `header.schema.json`,
  the schema of the fields of an issue file, and `cases.json`, the cases of a header as read, from which
  `tests/statecases.py` reads `HEADERS`.
  `stored/filter/1/cases.json` holds the cases of the filter language, rule 964: for each a name and a text, with
  either the tree, in its JSON form, and the text that the tree is written back as, or the error with its place and
  its words; `tests/oracle/test_filters.py` holds the parse, the writer and the JSON form to each. The file is an
  object of named parts and so is each case. Beside `cases` stands `world`, rule 969, the products, the project and
  the fourteen issues that the filters are answered for, and a case with a tree holds after its `canonical` either
  `issues`, the issues of that world that its filter keeps, or `refused`, the place and the words of the check's
  refusal of a text that parses; `tests/oracle/test_issue_filters.py` holds `issues.matching` and `coduck issue
  list -q` to each. Every case names the attributes of an issue alone.
- `src/coduck/tasks.py`: the header of a Markdown file, read and written, what is wrong with one, and why a file's
  bytes are no text, which the files of the state repository are read and written with.
- `src/coduck/state.py`: the state repository: where it is, making it, its format, reading the commit on `main`
  with the tips and records of the review refs (`Snapshot.reviews`, `Snapshot.records`), or of a commit a replay
  built (`snapshot_at`), writing one commit as an entry of the log of actions under the write lock, and the history
  of each file (`history`, from a log read by `stamps_of`). `write_many` makes many changes into one commit, each in
  its order on what the ones before it made, and `write` is a batch of one; `applied` and `committed` build such a
  commit without setting `main`, for a transaction that sets it with other refs, as an open does, `part_of` the
  part on `main` of its entry and `entry_commit` the commit of that part from the entry alone. A batch changes files
  that `main` holds and no other: creating a thing is a write of its own. It is the one place the writes of `main`
  and of the comments refs reach the log through (`locked`, `entry`, which `actions.entry` makes, `logged`,
  `unlogged`, `marked`, `applier`, `built_tip`), holds the makers of changes by name (`MAKERS`, filled by
  `issues.py` and `assets.py` as they load, and `change_of`, which makes a change of an entry back) and the applier
  of `main` (`replayed`, which reads every review a change names at its ref as the replay built it,
  `reviews_named` and `with_reviews`).
- `src/coduck/assets.py`: the files attached to things: the name made of a given one (`made_name`, `numbered`), the
  limit, the one commit of an attach through `state.write_many` (`attach`, of the change `attach_change`, whose data
  holds the file's bytes in base64 and the name it chose), the stamps of the newest attach of each
  thing along a commit of `main` (`attached`, `attached_at`, from a log read by `attaches_in`), which the server's
  catalog keeps with its commit, and what the download serves (`served`, `read_served`, `download_headers`, `GUARDS`).
- `src/coduck/issues.py`: products, projects and issues: names, ids and words, titles and texts, the fields of each
  kind, the twin of an issue and of a project among them (`TWIN`, `GITHUB_PROJECT`, `is_twin`), references, `reviews`
  among them, the board, what blocks an issue, the problems, the views the command and the server show, and every
  change, each made by a maker (`set_value_change`, `create_issue_change`, `add_items_change` and the like) that the
  command, the single routes and `POST /api/changes` all run, each giving its data, the maker's name and the arguments
  that make it again over what it read, which `change_of` makes back,
  and a text merged by lines (`merged_text`), with the catalog a change reads, which a batch
  keeps up to date between its changes by reading again only the files written (`change_catalog`). The catalog
  knows the reviews too: their records read, the refs that are no review this version reads, who names each review
  and the projects it belongs to, and `lookup` names a review as it names a thing. It holds the one comparison of
  addresses (`origin_key`, `one_repository`, `products_for`), `REVIEW_FORMAT`, and the reading of a review's record
  that the catalog and `review.py` share, since `issues.py` comes before `review.py`; also what only the page asks
  for: the search, `GET /api/feed`, the watch, the loops, and the memo of the catalog (`current()`), made from the one
  before after a move (`followed`). It holds the table of the attributes of an issue that a filter names, rule 966,
  each beside what reads it (`FILTERED`, from which `ISSUE_ATTRIBUTES` and `READS` are made, and `attribute`), the
  tree of a filter of issues (`issue_filter`) and the names of the issues that a checked tree keeps (`matching`,
  rule 967), which `coduck issue list -q` lists. The rows and views of issues and projects carry their latest activity, from the
  stamps of the comments refs that `commented` reads with the refs of each request, and an issue's row its projects,
  those whose board holds it, also through its parents.
- `src/coduck/comments.py`: the comments on issues and projects: their refs in the state repository, reading one and
  the refusal of one this version cannot read, the view the command and the server show, the actions, each judged
  (`judged`) and an entry of the log, and the one commit each writes (`built`), which the applier of the comments
  refs builds again (`replayed`), the summary that the page's rows count from, and what the `wait` of issues and
  projects reads.
- `src/coduck/remote.py`: the remote of the state repository: its URL, checked, tested, set and taken away, each ref a
  push or a test took recorded accepted in the log of actions; the fetch (`fetch`) and the taking in with the replay
  (`take_in`), which a join calls too; and the pusher, the server's thread whose turn is the sync, with Try again, the
  view the page reads and the digest of the watch; and `coduck state join` (`join`), the folder of a state repository
  built from its remote and the letter this instance takes there (rules 401 and 408).
- `src/coduck/pins.py`: the reviewer's pins in the pins ref of the state repository: what a commit of it holds
  (`content`), the projects and the views pinned and the issues and reviews starred at its tip, each change of them
  an entry of the log of actions (`entry_of`, made under the lock by `write`), pinned, renamed, unpinned, starred
  and its star taken away, its commit (`built`), built again by the applier of the pins (`replayed`), and the
  watch's digest of the ref (`digest`).
- `src/coduck/watch.py`: `coduck watch`: the refs it watches (`tips`), the commits of those that moved (`changes`)
  or since a time (`since`), the line of a change (`line`) with the fields of its issue, project or review, the
  filters, and the loop (`run`), whose pause between two reads of the signal, `PAUSE`, and the seconds after which it
  looks at the refs though the signal held, `FALLBACK`, are read from the module at each turn. It also holds what
  every command shares of an output whose reader went (rule 910): the stream that takes a write to it and keeps that
  the reader went (`Quiet`), whether a stream is closed (`closed`), a closed one turned to the null device
  (`silenced`), the stream of a command that ended written (`finished`), and the answer to a question, which is
  none where nobody reads the output that holds the question (`answer`, rule 918).
- `src/coduck/wrappers.py`: the two commands that run git as the user typed it and then open a review or register a
  clone, `worktree add` and `clone`: finding the new worktree or clone and the product a clone makes; and what an open
  after git or gh shares, which `gh.py` uses too. No module of the server imports it (rule 468).
- `src/coduck/gh.py`: the integration with gh (rule 547), the one module that runs gh. `coduck gh pr checkout`, gh
  run as the user typed it and the review of its branch opened (rules 450 to 455), with the split of CoDuck's options
  after `checkout` from gh's words (rule 525), `gh_on_path`, `pull_base` and `viewed`; `coduck gh pr link`, the address
  of GitHub's form for a new pull request, which runs no gh (rule 527); and `coduck gh pr watch`, which at each look
  runs plain gh twice, `pr list` and `pr view`, each stopped with its group after `GH_SECONDS`, and looks every
  `LOOK_SECONDS`, both read from the module at each turn (rule 528), with the one reader of the JSON of `gh pr list`
  and `gh pr view`, `parsed` (rule 911), and the entries of an answer read one by one, `entries_of` (rule 912); and
  `api`, one request to GitHub's API that
  `gh api` carries, stopped after `API_SECONDS`, which answers what GitHub answered whatever gh exits with
  (`ApiAnswer`) and fails as `Unreached`, a failure that goes away, where gh got no answer, but as `NoLogin`, a
  refusal that names the login, where gh ended with 4 because it has none for GitHub (rule 827). The GitHub sync
  sends every request through it (rule 580). No module of the server imports it (rule 548).
- `src/coduck/syncconfig.py`: the sync config of the GitHub sync, `coduck gh sync`, in format 1: the parse of its TOML
  (`parsed`), the checks that need neither side, written by hand to agree with the schema
  `stored/syncconfig/1/syncconfig.schema.json` (`checked`, `Invalid`), the config as a sync run reads it (`Config`, with
  `Row`, `Choice` and `Filter`), its digest, the check that two configs of one local issue store map no value
  differently (`clash`), the key of a local issue store (`store_key`), and the paths of a config for files (`glob_root`,
  `selects`, `in_archive`, `new_path`). A project sync names a GitHub Project or a parent issue (`GITHUB_PROJECT`,
  `PARENT`, whose forms `PROJECT_FORM` and `ISSUE_FORM` are those of the twin of a project in `issues.py`), and
  `Config.github_root` is the one it names. The format holds three more keys (rules 938 to 940), and a sync run acts
  on each: `create_with` of a side (`CREATE_WITH`, `labels_of_create_with`, `Config.create_with`), the labels that
  every issue the sync creates there gets, with the check that of two sync configs of one store neither gives such a
  label of the other a counterpart (`label_at_odds`, which also says what of the new one holds the label, and
  `label_clash` for its words alone); `select`, on which side issues are selected for the sync
  (`SELECTS`, `Config.select`), which `syncplan.sets` acts on; and a parent issue that a project sync creates
  (`PARENT_TO_CREATE`, `one_thing_on_github`, `Config.create_parent_under`, `Config.create_parent_in`, and
  `Config.pairs_with_issue`, whether a sync config pairs its project with an issue), which a sync run creates.
  `ATTRIBUTES` are the sync attributes, `MAPPED` those a config can map the values of, and
  `BUILT` those this version syncs; `RELATIONS` are the relations between issues that `sync.relations` can name
  (`Config.relations`), `PART_OF` the sync attribute `parent` that `children` adds to each pair, and `BLOCKED_BY` the
  sync attribute `blocked-by` that the relation of that name adds. `folded` is what a value is compared by, a label and
  a login without regard to case (`CASELESS`), for this module and the two after it. It is pure (rule 582): it runs no
  git and reads no file, no clock, no setting and no database, and of CoDuck's modules it imports `common`, without its
  names that run git or read outside, `model` and `tasks` alone.
- `src/coduck/syncvalues.py`: the values of the sync attributes of the GitHub sync: the built-in table of states
  (`STATES`, which repeats `issues.ISSUE_STATES`, `STATUSES`, `BUILT_IN`, and `PLAIN` for a repository without issue
  statuses), the attribute value mapping of one sync attribute (`ValueMap`, made by `value_map`), the form in which
  two values are compared (`form`) and printed (`described`), whether an answer of GitHub to a write is the value
  that was sent, a label and a login without regard to case (`as_sent`),
  the sync base with its two halves (`Base`), and the merge of one sync attribute of one pair (`merge`, which
  answers a `Merged`). A text is merged by lines through a `Merger` passed in, so the module runs no git. It is
  pure as `syncconfig.py` is, which it may import.
- `src/coduck/syncplan.py`: the plan of a sync run of the GitHub sync, as functions of values: the pairs read from
  the twin fields and the pairs cache (`read_pairs`, a `Reading`, and `read_world`, the reading of a World, in
  which a twin that moved is the issue at the address it has now), the five sets of a sync config (`sets`, a
  `Sets`, by the issues that pass its filters on each side, `passes_locally` and `selected_on_github`, with what
  `select` of the sync config makes of them: whether a local issue is in the sync set, `selected_locally`, and
  the issues that are not selected, `Sets.unselected`), the
  steps of a sync run in their order with the cap on creates (`plan`, of a `World`, and `pair_steps` for one pair
  merged anew, with `merges`, the merge of each of its sync attributes), what finishing an open step of the sync log
  does (`recovery`), the membership of the project of a project sync (`membership`, with its steps,
  `membership_steps`), the key of the pair of a project and its parent issue (`project_key`, `is_project`,
  `own_project`) and the step that writes the twin field of a project (`record_steps`, `RECORD`), the steps of a
  parent issue that the sync creates, its create and its link, which stand before every other create
  (`parent_steps`, with whether a sync config has that issue still to create, `awaits_parent`, and whether the
  issue is still to be linked, `awaits_link`), the parent of
  each pair of a sync config that syncs the children of an issue (`kinship`, a `Kin` for each pair, with the pairs
  whose parent a plan merges, `kin_pairs`, the local parent that is merged,
  `local_parent`, the key of its sync base, `parent_key`, whether that sync base still names a pair, `standing`,
  its steps, `kin_steps` and `KIN`, the words of a link that an issue outside the pairs stops, `stopped` and
  `UNDER_ANOTHER`, and the local parents that are left alone, `local_parents`), the issues that block each pair
  of a sync config that syncs `blocked-by` (`blocking`, a `Blocked` for each pair, with the key of its sync base,
  `blocked_key`, the blockers of that sync base that stand, `held_blockers`, the failure of one blocker as it was
  kept and the name it is kept under, `Refused` and `refused_key`, its steps, `blocking_steps` and `BLOCKING`, and
  the pairs whose twins a look asks about for a relation, `related_pairs`), the sets of
  comments of a mirrored thread, and
  the JSON of a plan, of a report and of the open items (`plan_json`, `report_json`, `status_json`), with the lines
  a plan and a report are printed as (`plan_lines`, `report_lines`, and `summary_lines` for the last lines of a
  plan, the labels of `create_with` that each new issue gets among them, and the keys that the links of a plan
  hold where the list at the local link can differ from what a sync run would create twins from, two for issues
  shown too many and one for issues of the inbox that it does not show, `LINK_CAVEATS`),
  the blocker or the parent that a failed step of a relation names (`named_beside`, `related_words`), the
  open items as `status` lists them, that of `blocked-by` once for each blocker that failed (`by_blocker`) and
  that of a failure of `parent` with the parent that the pair was to get (`by_parent`, and `parents_named` for
  those of a plan), and
  as the documents of a plan and of a report hold them, that of `blocked-by` with its blockers and that of
  `parent` with its parent (`open_items_of`), with the
  lines of one (`item_lines`), whether a report says that something is
  left (`left_over`), the lines of the file `STATUS` of the folder of open items (`status_lines`) and the four
  texts of a pair whose text is open (`text_sides`). It is pure as the two before it are, which it may import.
- `src/coduck/syncdb.py`: what the GitHub sync keeps on a machine, in `gh-sync/` of the state folder (`home`),
  outside every state repository: the database `sync.db` (`Db`, sqlite3, which raises its own schema), with the
  registered sync configs, the pairs cache, the issues read on GitHub, the issue statuses, the sync log, which only
  grows, the choices and failures that wait, and in the table `reads`, by sync config and source, the time up to
  which a source was read and what else `syncrun.py` keeps of GitHub with a time, as that a login can be assigned
  and the milestones of a repository; beside it the sync configs as registered, the lock of a sync run
  (`lock`, `Busy`) and the folder of open items (`open_folder`, `write_open_folder`). It runs no git and no gh.
- `src/coduck/syncstores.py`: the two local issue stores, each a `Store` (`store_of`): CoDuck's (`CoduckStore`),
  which writes through the makers of `issues.py` and the actions of `comments.py` under the name `WRITER`, and that
  of files (`FilesStore`), which reads headers with `tasks.parse_header`, writes them with `tasks.with_field` and
  skips a write where the file changed (`Skipped`); the local issues of CoDuck's store of a catalog that the caller
  read (`CoduckStore.read_of`), for a look, which keeps that catalog; what puts an issue into the project of a
  project sync and takes
  it out (`put`), onto the board and off it, or for a file into the archive and back; what makes an issue of CoDuck
  a child of another and takes it out (`CoduckStore.nest`, which shares `listed` with `put`), and what has one
  blocked by another or not any more (`CoduckStore.block`); for a project sync with a
  parent issue, one that it names or one that it creates, the project itself as the local side of a pair
  (`CoduckStore.project_local`, `thing_of`, and `twin_of_project` for its twin), and for
  every project sync the twin field of its project (`project_twin`, `pair_project`), with that of every project
  of the state repository (`twins_of_projects`); and a text merged by lines
  through `git.py` (`merge_texts`).
- `src/coduck/syncgithub.py`: the side of GitHub (`GitHub`): every request the GitHub sync sends, built and parsed
  here and run through `gh.api`, with what it reads (`Read`, `Listing`, `Comment`, `Item`, `Membership`,
  `Repository`), the query that a list of the items of a GitHub Project is asked with (`item_query`), and how a
  request fails, for good (`Refusal`, whose words `said` gives, without a status where GitHub gave none) or in a
  way that goes away (`Passing`); what a list of issues is asked with
  beside a time (`Selection`, and `WHOLE` for the whole list); the update times of issues by their node ids
  (`update_times`, `NODES` in a request), the number of issues of a repository (`count`) and its labels
  (`labels`); the direct sub-issues of an issue (`sub_issues`), the parent an issue has (`parent_of`), which the
  read of an issue by its number names too (`Read.parent`, `parent_named`), as it names how many sub-issues the
  issue holds (`Read.sub_issues`, `sub_issues_counted`), the parent of each issue of node ids
  (`parents`), the issues that block each issue of node ids, with their parents or alone (`related`, the first
  `BLOCKERS` of each, each a `Blocker` with its node id and its address), and those of one issue in pages
  (`blockers_of`), and the two
  writes that link an issue under a parent and unlink it (`add_sub_issue`, `remove_sub_issue`), with the two that
  add a blocker to an issue and remove one (`add_blocker`, `remove_blocker`, and `TAKEN_ALREADY`, the words of
  GitHub's refusal of a blocker that the issue has); the issue statuses
  of each repository
  it met (`known`, `listed`); how often a list whose pages moved while it was read is read again (`READS`); the
  call that waits after each write (`paced`); and the call that sends the request of a check once (`Remembered`,
  `names_one_thing`).
- `src/coduck/syncrun.py`: a sync run (`run`, a `Run`): the lock, finishing the open steps, the look at both sides
  (`looked`, a `Look`, through the `Sides` of a sync config, with what a look of a product sync asks the list of
  its repository with, `selections`, `asked_of` and `sent_since`, the source its time is kept under,
  `source_of`, and the issues of the database that it takes and asks about, `kept_issues`, and with the items of
  each GitHub Project the sync config names, `read_items`, the queries that a project sync asks the list of its
  items with, `item_queries`, and the issues it asks about where that list lacks them, `known_to`, and for a
  project sync with a parent issue that issue and the list of its sub-issues, `read_children`, with the parent
  issue as the twin of its project, `as_twin_of_project`, why an issue can be no parent issue, `no_parent`, what
  its sync runs linked or unlinked lately, `linked_under` and `linked_lately`, the parent of each twin that it
  read by its number, `parents_beside`, with what the failure of a link keeps of it and whether it stays, `under`
  and `as_it_failed`, what the database keeps of these as JSON, read as nothing where it is in another form,
  `kept_json`, `sub_issues_kept` and `parents_kept`, for a sync config that syncs the children of an issue the
  parent of each twin of its pairs, `read_parents`, kept under `PARENTS_READ` and `PARENTS_WRITTEN`, for one
  that syncs `blocked-by` the issues that block each of those twins, asked in the same request or in one of its
  kind, `read_relations`, and kept under `BLOCKERS_READ`, `blockers_read`, the failures of one blocker that the
  database keeps for the sync config, `refusals` and `refused_blocker`, what a
  sync config that takes the place of another is handed of the parents and of the blockers, `handed_over` and
  `renamed`, the twins of
  the pairs that were in
  the project, which a look reads also outside the sync sets, `standing_in`, the failure of a create that a sync
  config which does not select its local issue leaves to another, `left_to_another`, the projects that other sync
  configs of the store pair with an issue, `paired_projects` and `as_read`, and the pairs a sync config reads,
  `own_pairs`), whether the twin field of a project is to be written or refuses the command (`record_of`, which
  names the sync config that pairs the project otherwise, `pairing`), for a sync config that creates its parent
  issue the reading of it with the issue that the twin field of its project names (`with_parent`, which a look
  and the create of that issue say to `Sides.read_with`, and `as_last_paired` for a command that reads no state
  repository, with what `coduck gh sync list` then names, `listed_side`), why no parent issue can be created under
  an issue (`no_issue_above`, `SUB_ISSUES`), the create of
  that issue and its pair (`Run.create_twin`, `Run.commit`), its link (`Run.hang`, and `Run.hung` for one that an
  earlier sync run left open), and what a refusal of a look names while there is none (`read_side`), the plan
  (`plan_of`, with its links, `links_of`, the local one the Issues list of the page with the filter of the local
  issues that a sync run would create twins from, a tree of the filter language made of the sync config,
  `without_twin`, with the states that its filters pass, `states_passed`, the issues that a filter cannot leave out,
  `A_PART`, `OTHER_CASE` and `ONLY_SAID`, and the state that the list leaves out, `INBOX`, each number beside the
  links counted on the catalog of main that the look read, `Look.catalog`, and the page on GitHub among them,
  `page_of`, whose search names a label
  and a milestone of the filter of both sides as GitHub has them, `there_of`, `label_words` and
  `milestone_words`, which the address of `setup` shares), the
  agreement (`Asked`), the rounds, the execution of the steps with their entries in the sync log, those of what
  blocks a pair among them (`Run.blockers`, `Run.blocker`, `Run.set_blocker`, and `blocker_made` for an open one),
  and the report;
  what GitHub can take of the assignees and the milestone of an issue, asked before either is sent (`Checks`),
  kept in the database between looks under two sources (`assignable_in`, `milestones_of`, read through `kept_json`
  as well), asked again before a plan that sends one is carried out (`sends`, `Checks.again`) and dropped where a
  write was refused (`Checks.drop`);
  the labels of `create_with` (rule 938): those that a new issue of each side is created with (`sending`,
  `arriving`), those that are out of the merge of labels for a local issue store (`labels_of`, `out_of_merge`,
  `Sides.out_of_merge`), and the attribute value mapping in which they have no counterpart
  (`without_counterparts`, through `maps_of`), the one by which a sync run, a look and `coduck gh sync list` map
  the labels of a store, and the check of a registration that two sync configs of a store are not at odds over one
  (`labels_alike`, `HOLDS_LABEL`);
  also the registration of a sync config (`register`, with its checks, `registration`, a `Registration`), the
  side of GitHub of a sync config in a line (`github_side`), the loop of `coduck gh sync watch`
  (`watch`), with what starts a sync run of it (`heard`), its one sync run (`turn`), the database that prints each
  entry of the sync log as it is written (`Told`), the output it prints to, which keeps that it was closed
  (`Output`), and the lines of an entry and of an open item (`entry_line`, `item_line`), the issue that a command
  names (`located`, and `found` with its pair), what `coduck gh sync diff` shows of a pair (`differences`, with
  `kin_differences` for its parent and `blocker_differences` for what blocks it, and `not_read_yet` for the words
  of a relation that no sync run has read), the blockers whose failure the database keeps, for `status`
  (`refused_blockers`), the parent of each failure of `parent` that it keeps (`failed_parents`), and the
  recording of a choice or a try again for an open item (`take`, `retry`), with what a sync run does with them and
  the folder of open items it leaves.
  `MAX_ROUNDS`, `CREATES_PER_HOUR`, `WRITE_PAUSE`, `DOUBT_SECONDS`, `ANSWER_SECONDS`, `MARGIN_SECONDS`, `SPLIT`,
  `ORIGIN` and `POLL_SECONDS` are read from the module at each use.
- `src/coduck/synccommands.py`: the commands of `coduck gh sync` but `setup`: for each, the function that adds its
  arguments and the one that runs it, with its texts and what it prints as JSON; the sync attributes that `diff`,
  `take` and `retry` take (`attributes`); and the write of the database of the GitHub sync by a command, refused
  in words where another process holds it (`writing`). `cli.py` holds only their rows.
- `src/coduck/syncsetup.py`: `coduck gh sync setup`, the guided way to a sync config (rules 805 to 809 and 927 to
  937): its arguments and the function that runs it (`arguments`, `command`); what an answer names on GitHub
  (`named`, `Thing`), and the new issue that the sync creates from a project, which no address names; the
  questions, where it lands, the summary of seven numbered lines with what the first sync run would create, what
  each line opens, the three keys of rules 938 to 940 among it, at lines 1, 3 and 4, the checks before and after
  the yes, what is made and saved after it,
  and the offer of the first sync run (`Setup`); the text of a sync config as a function of its data (`toml_of`);
  and the one part that prints the lines of the wizard and reads the answers, in its two forms, between which
  `chosen` decides: the plain form (`Plain`), and the drawn form of a terminal (`Drawn`), with its two sets of
  characters (`Signs`, `UTF8`, `ASCII`), its line of progress, which a thread turns, and the keys of a list
  (`pressed`), for which alone it changes the settings of the terminal; the rows of a list as both forms print
  them, a row that would pass 80 columns broken at a blank (`numbered`), and the report of a first sync run that
  left something to settle, whose wide lines the drawn form breaks (`Plain.report`, `Drawn.report`). `WIDTH`, `TEXT`, `LARGE`, `SHOWN`, `CUT`,
  `TICK` and `ESCAPE` are read from the module at each use. None of the
  nine modules of the GitHub sync starts a program of its own: git they run through `git.py`, as every module does,
  and gh through `gh.api` alone (rule 580). No module of the server imports one of them (rule 581).
- `src/coduck/herdr.py`: the integration with herdr (rule 547), the one module that runs herdr, the program
  `HERDR_BIN_PATH` names, else `herdr` on the PATH (rule 530): the marks of the open reviews in herdr's sidebar, one
  round (`herdr marks once`, rules 532 to 534) and the loop that renews them (`herdr marks watch`, rule 535, its
  `POLL_SECONDS` and `RENEW_SECONDS` read from the module at each turn); the review part of a session's status line
  (`herdr marks line`, rule 536), which reads `marks.json` and the session's discussion file alone and runs no herdr;
  and `herdr discuss`, the discussion of one thread in a fork of the review's session or a fresh session of a kind,
  its steps, its names and its opening prompt (rules 539 to 544, `SHELL_SECONDS`). It keeps its files in `herdr/` of
  the state folder (rule 531). No module of the server imports it (rule 548).
- `src/coduck/cli.py`: the command, also run as `python -m coduck`: the table of the commands, `COMMANDS`, the
  things and groups of verbs, `GROUPS`, and the groups of the help, `SECTIONS`, from which the parser is built, with
  a function that adds the arguments of each command and one that runs it. A command of an integration is a row of
  `COMMANDS` under the group named after its program, whose `first` refuses it without that program (rule 549), after
  its usage errors. The usage check of `coduck issue list` (`filter_usage`, rule 968) refuses a second `-q`, `-q`
  beside another option that narrows and a filter that is refused, and keeps the tree of one that is taken for the
  run; before the parse, `with_what_follows` joins `-q` to the argument after it, so that a filter may start with a
  minus, for the one option that a row names as `follows`. The rows of
  `coduck gh sync` name the functions of `synccommands.py`, and that of `setup` those
  of `syncsetup.py`. `main` runs the command
  (`carried_out`) with a `watch.Quiet` in the place of its standard output and of its standard error, so that a
  reader that closed either ends nothing, is told of by no word and changes no exit status (rule 910).
- `src/coduck/server.py`: the HTTP server and its routes, with what the watch keeps (`Watch`), the answer of a
  write (`written`), and the route that answers a filter with the names of the issues that it keeps, rule 972
  (`filter_query`, `matching_issues`), whose refusal holds the place of the mistake (`told`).
- `src/coduck/upgrade.py`: `coduck upgrade` (rules 560 to 574 and 920): the two roles (`upgrade`, `handed_over`),
  where a distribution came from (`source_of`), the service found by its file (`service_of`, `servers_agents`) and
  its port (`port_in`), the question to that port, written by hand over a socket, with one deadline, a bound on its
  answer and the status line it takes (`served`, `left`, `ANSWERED`), one upgrade at a time (`alone`), the
  migration's empty folder (`empty_folder`), the checks before anything changes and the steps in their order
  (`driven`, `Run`, `steps`), the lines of the steps (`Said`), and `STOPPED_SECONDS`, `CONFIRM_SECONDS`,
  `ASK_SECONDS` and `ASK_BYTES`, read at each use. It passes uv, git, systemctl and launchctl their own long
  options. No module of the server imports it (rule 576).
- `src/coduck/runs.py`: what a block can run on, the key, the limits, read from the settings, the folders of runs,
  and the runs themselves: SQL through DuckDB's command line program, Python through the driver.
- `src/coduck/driver.py`: the program that runs a Python script's parts inside the interpreter of the run. It
  uses the standard library alone, is started as a file and is never imported by CoDuck.

## The page

How the page is put together, its views, its controls, its keys and the order its files load in, is in
`INVARIANTS.md` under "The page: structure".

- `src/coduck/page/`: the page, plain JavaScript modules that the browser loads as they are, with no build step.
  `index.html` links the stylesheets and loads `app.js`, which imports the rest; each file names at its top what
  it takes from the others and what it offers them. `index.html` also names every module in a `modulepreload`
  link, so that the browser fetches them in one round: a new file gets a line there. The mark, a C around a
  ring with an orange bill, is drawn twice: in `state.js` for the top bar, in the page's text colour with no box,
  and in `favicon.svg` for the browser's tab, white on a dark tile.
  - `core.js` holds logic without page state (the table of forges, `FORGES`, diff rows, highlighting, Markdown and
    its links, those to a file of a forge among them, read by `githubFile` and marked `gh-link`, with the env field
    `hosted` for the relative
    links of a linked file, those to a file attached, read by `assetOf` under the env field `assets`, and those to the
    address of the page of a product, a project or an issue, read by `thingPage` before the path and marked
    `thing-link`, which open in a tab of their own from a review's text, headers and
    checkboxes, aligned scrolling, copies of drawn diagrams, the reviewer's
    waiting changes laid over the files of the head, the short form of a name, `idOf`, the id of a name or, for a
    review named by its branch, what follows its product, and `conflicts`, the reader of git's markers in a text,
    which gives each conflict its two sides) and offers it as one object, `CoDuck`, also `window.CoDuck`.
    `blocks.js` holds runnable blocks and the `output v1` block, DuckDB's drawn table read into cells and the
    comparison of outputs, reached through `CoDuck`.
  - The page itself: `state.js` (the state, icons, small helpers, requests, the toast, and the addresses of a review by
    its name, `reviewUrl`, `apiUrl`, `threadUrl` and `blobUrl`, which write the name by `nameSegment` as one segment,
    its slashes `%2F` and its colons as they are, and `linkedUrl`, the view of a file of github.com), `list.js` (the
    Reviews list at `/reviews`, on the list pattern of `listbar.js` with the states New for you, Open, Done and All, the
    facets Product, Project and Labels, Pin this view, and the sections Starred and Everything else with the stars of
    their rows and their labels that add themselves to the filters, and `keptBy`; how many reviews are new for you
    (`newCount`), which the count on the Reviews tab shows and New for you keeps with no other filter, the one test of
    what is new for you that both read, New for you shown in place by a plain click on that count (`showNew`), and the
    keys of the list), `review.js` (reading and writing a review, its first line with its star and the mark of the
    relation and no id, the tab row with its steps and the words of the last one, its head of two lines: where the
    review belongs, the product and the entries of what names it (`whereEntries`), the first two and "+N", and where it
    lands, the repository, the branch and the base, with who opened it and the commits, each line fitted to its width in
    the order of its rules, the titles cut by widths it sets (`fitWhere`, `fitLands`), the focus on a control of the
    head or of Part of kept through a redraw and a fit, or given to the next control (`holdFocus`); the sentence of the
    relation on a
    line of its own with Record this head, the line of no clone here, the words beside Done while the view says it would
    be refused, a change of the description held back, on its card, the line of its own held actions, read from
    `S.held`, every held entry as the page read it last, read again when the watch's `held` moves, and the notice of
    drafts on a review done elsewhere, the order of the files, the tree's (`treeOrder`), which the cards and Overview's
    list follow, the Overview and its column, whose sections each carry `data-sec` in the order notes, yours, labels,
    about, files, threads, commits, with the labels there alone and About this review, which never folds: Part of, Code
    here, Change base, Change the product and Copy name; the notes, the dialogs, the redraw that keeps the reader's
    place), `files.js` (Files changed: cards, tree, diff, folds, rendered and split views, diagrams, and Comment on the
    file; the bars of the cards, which give way as room runs out (`fitBars`, again whenever the files column changes
    width), Viewed and the marks of files viewed, kept in the browser's local storage as `coduck.viewed.OPENING` by the
    two sides of each file, and the file in view, which the tree marks and `v` acts on (`inView`); and All files, the
    tree over the head's listings, read one folder at a time and kept by head in the page's memory alone, whose files
    open as cards with every line; and `blobHtml`, the body of a file read only, which `linked.js` draws with too),
    `threads.js` (threads, those on a file as a whole among them, composers, drafts, Post all, and the pieces that
    `comments.js` draws with too: the shell of a message and its time, the line of a resolve or a reopen, the lines an
    outdated thread was written on, the numbers of a thread's messages and the head of a thread that folds, `foldHead`),
    `edits.js` (edits, what waits on a file and the editor of a whole text, which becomes the mending editor of the
    description where a save met another change of the same lines, with git's markers in its text, each conflict's two
    sides in its preview and Save off while a marker line remains, and mends a held change of the description,
    `mendHeld`), `runs.js` and `picker.js` (running blocks: the runs; what a block runs on and its dialogs),
    `actions.js` (what each control does), `app.js` (the events, the one listener on every page that opens the view of a
    linked file, those on every page of a paste, a dragover and a drop in a box of a text of the state repository, the
    keys of a review and moving through its changes, threads and files, the poll, the start, and which view an address
    starts).
  - The top bar and the pages of products, projects and issues: `things.js` (the requests to the routes of the state
    repository, their answers kept until `main`, the reviews, the comments or the pins move, the writes, `changes`, many
    changes as one commit, `attach`, the upload of a file, which is no write, so that the watch goes on while the file
    is sent, the watch that polls `/api/state/watch` twice a second while the tab is shown and every three seconds while
    it is hidden or the watch is lost, one request at a time, and tells the views what moved, the watchers of the signal
    (`watchSignal`) that the signal moved, and those of a lost watch (`watchLost`) that it has not answered for five
    seconds and that it answers again, the reads and writes of the remote, which follow the watch's `remote` alone and
    make no view read again, the held actions, which no read keeps, with their writes (`held`, `retryHeld`, `dropHeld`,
    `heldToDrafts`), a read of them or of the state repository that failed being read again at the next answer of the
    watch, the pinned views of Issues and of the Reviews list and the stars of issues and reviews (`stars` and `star`),
    which follow the pins, `matching`, the names of the issues that the filter of a text keeps, kept as every read
    is, a refusal of the text among it, and an answer that holds no names being a read that the page missed,
    and `viewHref`, the address a view opens, `drawn`, which resolves once every view has drawn
    what the page read after the last write, and the addresses of things; a review is a kind there, whose rows are the
    listing, each read of the reviews numbered as it is sent, so that one sent before a read kept already is dropped
    and an older listing never replaces a newer one (`listing`, `listed`), and whose product and labels are written as
    a thing's fields are), `router.js` (the table of addresses, `/`
    Home, `/reviews` the Reviews list (and `/` with a query of 1.2.0, which it replaces with `/reviews` and that query),
    `/reviews/NAME` and its threads and files and `/linked` among them, and a name given by its id or its words turned
    into the full name, or the notice that none or several fit), `shell.js` (the top bar with the mark, the tabs
    Reviews, Projects, Issues and Products, the count of what is new for you on the Reviews tab, a link of its own drawn
    and changed in place from the listing (`drawNewCount`), and the counts of the inbox and of the settings from `GET
    /api/feed`, the settings menu with the row of the remote, which names the state repository, and the row Held back,
    the notice under the bar, one at a time, that of held actions before those of the remote, and the remote's dialog
    with the state repository's name and the lines of the last push, the last fetch, what waits, what is held and the
    size of the log, which follow the sync while it is open (`syncLines`), the mark of a lost watch left of the search
    (`drawLost`), the search, the keyboard shortcuts dialog with `?`, the keys of the page shown, and Escape, which
    closes the shell's own popovers first and leaves a key that an input method composes to it), `way.js` (the way back:
    `record` and `opens`, the origin a view keeps when one of its rows opens a thing, `drawWay`, the line of an issue's
    and a review's page with N of M, or the thing's own place alone where the origin's rows do not hold it or there is
    none, a review's own place following the first of what names it (`firstEntry`), an origin of a shape this version
    does not read counted as none, `taken`, the return that the view at its address takes once, with the label of the
    line it left, to bring its row back in that list, and `here`, the thing the page shows), `ui.js` (every piece the
    views share, as pills, chips, heads, rows, the problem box and the labels editor, the row of one line of Issues
    and Home (`issueLine`, and `lineMain`, the title with its id and then the parts, the marks, which no short line
    cuts, and the time, which Home's row of a review shares), whose chips and marks carry what a narrow list shows in
    their place and what a row cuts (`cut` of a chip and of a label, `all` of the labels, the words of a mark in a
    span of their own), the pill of a review's state with
    the mark of how the code here stands to the recorded head (`pill.review` and `RELATION_WORDS`, the words the
    review's first line shares), an open review's small link `chip.reviewLink`, and every shared behaviour: menus, a
    menu under a rectangle of the window in the place of its control (`menu` with `o.at`), finders and pickers, the
    picker of reviews among them, a finder that swallows the second press of a double click on the choice it closed,
    dialogs, toasts, the editors of a title and of a text, the button Attach of every box of a text of the state
    repository, the review's among them, and the files it attaches (`attachButton`, `attachFiles`, `pickFiles`), `swap`,
    which puts text into a box so that the box's state follows, `keepPlace`, which keeps the reader's place through a
    redraw, and `keepScrolls`, which keeps what scrolls on its own, a table sideways and a zoomed text, Preview and Zoom
    (`previewButton`, `zoomButton`, `zoom`, `zoomedElement`), the `data-do` dispatcher, `commit`, the one writer of many
    changes as one commit with its message and its Undo, and `inTurn`, the one turn such writes share, which ends when
    the page has drawn the write), `issuefinder.js`
    (the finder of issues that `#` opens at the caret of every box of a text of the state repository, which every page
    loads through one import of `app.js`: `BOXES`, the boxes it works in, `queryAt`, where typing opens it, `ranked`,
    its rows, `caretRect`, where it stands, and its listeners on the document), `listbar.js` (the list pattern: the
    search field, which for a view that says so takes a filter, rule 973: `filtered`, what the server answers for a
    text, the names it keeps or its refusal, the field's ask at every change of its text (`typed`), the note of a
    refusal under the field with the place marked in a copy of the text (`note`, `noteHtml`, `echoHtml`), the mark
    of an ask that waits, the line of the count, Enter and Escape in the field (`back`), the panel behind the
    question mark (`openPanel`, with its lines, `LINES`, and the names of the attributes, `NAMED`), `filterRefused`,
    whether the note says a refusal, an ask that failed (`unasked`), which `filtered` gives as an answer of its
    own and fails no read with, `filterKept`, by which such a failure takes the place of no answer that a view
    holds for its text, on Issues, in the inbox and on Home, `whoseRows`, the sentence of the note on the rows
    that the list shows, which says that CoDuck asks again but where the page keeps the failure as an answer
    (`KEPT`), `filterAgain`, which asks again a text typed
    that could not be asked where a later ask can pass, `filterRead`, by which a view tells its field after each
    read, so that the note of a refused address, and of one whose ask failed, comes and goes with the draw of
    that read, and for the inbox, rule 974, `filterEmpty`, the
    field emptied by its view, the keys of a field that Enter and Escape leave, Enter before the answer among them
    (`parting`), and `filterCopy`, the copy of a refused text, which Home draws too, all styled in `lists.css`; the
    bar with its
    states, toggles, filter menus and sort, the facets in a panel at the left that folds
    (`listFacets`), the sections Starred and Everything else with their pagers (`listSections` and `pageOf`), the
    filters read from the address or from a view's query and written to the address, `queryOf`, the query of the address
    that a pinned view keeps, the bar's `tail`, Pin this view at its end for Issues and the Reviews list (`pinnedViews`,
    which keeps the views read before while a read fails, `viewsOff`, why the controls of a view are off then,
    `pinnedOf`, which finds the view whose filters are those shown, `viewPin`, which is off for a refused text and
    for a query longer than the pins hold (`PIN_QUERY`) where it reads Pin this view and never off for a text
    where it reads Pinned, and `viewPinClicked`, whose dialog shows
    the text of a list that takes a filter as written, and which puts the focus in the search field where the
    control is off after an unpin), the unpin of a view
    with its Undo (`viewUnpin`), the pencil of a view and the dialog that renames it (`viewPencil` and
    `viewRenameClicked`), which Home and the head of a list at a pinned view share, the counts, the cursor of `j` and
    `k`, the rows checked of each bar, Select all and the action menus, and `selectAll`, the one place that draws an
    open action panel again from the rows checked now, or closes it), `board.js` (a project's board in its two layouts,
    its filters, Accept, Accept all, Add issue, the drags of rows and cards, Shift+J and Shift+K, and each issue's open
    reviews from the listing, on its line and its card), `comments.js` (the comments on an issue or a project wherever a
    view shows that thing, on the page of an issue, on the tab Brief of a project and in the preview of the inbox: the
    section of the comments, the threads and composers under the blocks of the text, the fold of a resolved thread, kept
    for the page's life in `unfolded`, and of an open thread, in `folded`, and of a long text, the thread an address
    names, the words not sent, and the marks of open and waiting threads on rows and cards), and one module per view:
    `home.js` (Home at `/`, with
    `home.css`: the pinned projects as cards, a list for each pinned view, whose head unpins and renames it, and the
    other open items, each starred first and five at a time; a view's list is what `keptBy` of `issues.js` or of
    `list.js` keeps, the code by which each list keeps its own rows, so that the two cannot differ, for a view of
    Issues by the names that the server answers for its text, asked once for each view in the one read of Home
    (`reads`, `asked`, rule 974), a view whose text the server refuses says so in the place of its count and of
    its rows (`refusedHtml`), and a view whose ask failed keeps what Home read for its text before, or says that
    it was not read (`failedCount`, `failedHtml`)), `issues.js` (every
    issue outside the inbox, on the list pattern as the Reviews list is, its search field a filter field, rule 973:
    the names that the text of the list keeps, read with the rows (`held`), what the field needs of the list
    (`FIELD`), among it the name of the pinned view that the address is (`view`), which the note of a refused
    address names, the words of a section that a text leaves empty, or
    that shows no row since its text is refused or could not be asked about (`noneOf`), and what Home reads a
    view of Issues by,
    rule 974: `viewAsked`, what the server answers for the text of a view, and `keptBy`, the rows that the tests of
    the list keep of it; each issue in a row of one line, which
    takes a second line when its parts do not fit beside its title, by `issueLine` of `ui.js` with
    its star, `star` of `ui.js`, whose clicks every view that draws one hands to `starClicked`, and its labels that add
    themselves to the filters), `issue.js` (with its column, the labels first, its Reviews and its star, the origin a
    row of its sections records and the row the way back marks there), `inbox.js` (with `inbox.css`: its search field
    a filter field as that of Issues, rule 974: what the field needs of the list (`FIELD`), the names that the text
    keeps, read with the rows (`held`), the chip of the text and the words of an empty list (`noneHtml`)),
    `projects.js` (with the pins),
    `project.js` (with its tab Reviews and the issues on the board that name each review), `products.js` (the list and
    one product, with the counts of their open reviews from the listing, by the product the Product filter of the
    Reviews list keeps a review under), `problems.js` (with the reviews CoDuck cannot read), `held.js` (the actions
    written here that did not land, at `/held`, a card each with Try again, Drop and its question, and Back to drafts,
    styled in `problems.css`; a page, so that nothing on it closes by accident) and `linked.js` (the view of a linked
    file at `/linked`, which reads once, when it opens, and goes on to a review's file or to github.com in its own place
    in the history).

## The skill, the documentation and the deployment files

- `src/coduck/SKILL.md`: the skill for agents, shipped in the package.
- `docs/`: the pages of the documentation, one Markdown file each, `index.md` among them, which stay at the root so
  that GitHub Pages publishes them from the branch. Each starts with `# TITLE`; a link between pages names the other
  page's file, a link to the README or to `deploy/install.md` names its path in the repository, as
  `../README.md#quickstart`, and no page holds an address of the repository on github.com, since the pages ship in
  the package, where `tests/oracle/test_names.py` refuses the account it names; a picture, in `docs/pictures/`, says
  in its alt text what it shows, since it does not ship (rules 521 to 523).
- `src/coduck/docs/`: for each page of `docs/`, the file link `NAME.md` to `../../../docs/NAME.md`, which the build
  follows into the wheel and the sdist and `coduck docs` reads, and nothing else; `tests/test_docs.py` holds every page
  to its link and every link to its page, and `tests/test_deploy.py` the installed package to each page's text.
- `deploy/`: the user services of the server and of the marks in herdr (`coduck.service`,
  `coduck-herdr-marks.service`), the launch agent of the server, the install and upgrade steps, and the backup script,
  which backs up every state
  repository of the machine by `coduck state backup DIR NAME`, `default` into `FOLDER/state/` and each other one into
  `FOLDER/state/repositories/NAME/`, as the state folder holds them, whichever is current.

## The tests

What each fixtures file holds, and what a test must do so that it does not fail only under load.

- `tests/oracle/`: the tests that state the behavior CoDuck must have, one file per group of rules.
- `tests/`: tests of the implementation.
- `tests/gitfixtures.py` builds the temporary repos.
- `tests/statecases.py` is the table of names, words, titles, headers as read, header writes, lookups, boards and the
  broken set;
- `tests/statefixtures.py` builds state repositories.
- `tests/storedfixtures.py` reads the message of a commit CoDuck writes without the line of what its action was made
  over and without its `Action` trailer, checking the form of both, so that a test pins the rest of a message, and
  records a review's head by the explicit action of the server.
- `tests/reviewcases.py` is the table of the names of reviews: the names titles give, the letters of migrated ids,
  lookups, the next id and records of format 7 with the records of format 8 that `to_8` makes of them.
- `tests/namecases.py` is the table of the names of reviews by their branch: names with their product, branch and round,
  the names of before and texts that are no names, the branches git takes and those it refuses, which
  `tests/test_names_more.py` holds to `git check-ref-format` itself, the refs of names and the refs no name maps to, and
  the round a new review takes.
- `tests/migrationcases.py` holds the forms of epic and task files, links, map files and the remotes that fit a
  product's origin, which the tests of the migration read, and `tests/filecases.py` the cases of a thread on a file as a
  whole following its path.
- `tests/pagefixtures.py` holds what the tests of the pages of products, projects and issues share: a Chromium of each
  test's own and a tab that fails the test on any error the page raises, the example state, the state of 500 issues,
  the helpers that find the `data-cd` hooks, and the keys that put the caret at the end and at the start of its line
  (`END`, `HOME`), which a test presses in the place of End and Home, since on macOS those scroll what can scroll
  and move the caret only where nothing can.
- `tests/listcases.py` is the table of the list bar on Issues, and `tests/boardcases.py` the table of a project's board
  in its two layouts.
- `tests/oracle/test_page_row_widths.py` holds the rows of the page's lists to their rule, a row keeps its title: for
  Issues, Home (the lists of the other open items and the two lists of a project's card), the Reviews list, the list
  of projects, a board In order and the inbox it draws the worst row the list can hold and a plain one, gives the box
  of the list each of 1400, 1100, 900, 700 and 480 px by a style rule, which a redraw of the list keeps (`sized`), in
  a window that stays wide, and measures the title, the right edge, the height and what the list says under 860 px
  (`keeps_its_title`, `boxes`). Beside those two it draws the rows a list seldom holds: one with every part at once
  behind two labels of forty letters, whose marks must show whole (`hidden`, the px of a part that a box clips or a
  line fades), a report under a name of 45 letters, proposed issues three levels deep, a closed project with an id of
  three digits and a project CoDuck cannot read; it holds the step of each list at 860 and 859 px; and on a page whose
  clock is 23 minutes ahead (`tight_page`), so that a time reads its widest words, it holds the rows that leave the
  parts of a narrow line the least room. It reads a row through `read`, which waits out a redraw: a row that a redraw
  took out of the page answers nothing.
- `tests/oracle/test_filters.py` holds the filter language to rules 958 to 965, with no repository but for the two
  tests that run the command: every case of `stored/filter/1/cases.json` through the parse, the writer and the JSON
  form, and the shape of a case (`shaped`), whatever a case holds of the world, which
  `tests/oracle/test_issue_filters.py` reads; the limits, of a text and of a tree; texts and trees made from the
  pieces of the language by a seeded choice, each of which must parse or be refused with a place, and read back;
  what is no tree (`NO_TREES`); the check, on a table of the test's own, of a book (`TABLE`), for each refusal
  (`UNCHECKED`); the walk over four books made in the test (`BOOKS`, `WALKS`), of a thing that has nothing, for
  each type and operator (`EACH`), and of a tree that was not checked (`UNANSWERED`); that the module is pure; and
  the page `docs/filters.md`, which must show the grammar (`GRAMMAR`), the examples and the words of every refusal
  (`PARSE_REFUSALS`, `CHECK_REFUSALS`).
- `tests/filtercases.py` reads the cases of the filter language as the package ships them and the world of issues
  that they are answered for, rule 969: the issues of the world by name and by the number of their id (`ISSUES`,
  `NAMES`, `named`, `others`), the cases that keep issues and those that the check refuses (`KEPT`, `REFUSED`), and
  `seed`, which makes a state repository of the world: the products and the project in the first commit, then the
  file of each issue added by a commit of its author at its time created, for an issue whose latest activity is
  later a commit at that time that gives its file a text, and last a merge that brings in the issue that the world
  gives no author and no time (`merged_in`, which a test also calls for an issue of its own). A test of another
  reader of filters, as a route or a page, seeds the same world.
- `tests/oracle/test_issue_filters.py` holds the issues that a filter keeps to rules 966 to 969: the world of the
  cases and the shape of what each case holds of it; every case that keeps issues through `issues.matching`, in one
  test over the state repository of the world, and through `coduck issue list -q TEXT -j`, a test for each case;
  every refusal of the check through `issues.issue_filter` and through the command; the table of an issue and what
  reads each attribute; and beyond the file each attribute with a value, with `has:` and with `no:` (`EACH`), a
  value that is not there (`MISSING`), an issue that a merge alone brought in (`UNSTAMPED`), a project through a
  parent, a blocker that is open and one that is closed, the edges of a day (`DAYS`), a comment and an attach as
  the latest activity, a thing in full and by its id, a name that leads nowhere and what an issue that cannot be
  read names, an issue with two values of an attribute, in a state repository of the test's own, the order of
  names, an issue that cannot be read, what is read once, `-q` beside each other option and twice, a filter that
  starts with a minus (`AS_OPTIONS`), a filter refused before anything is read, the command without `-q`, and what
  the page, the reference and the skill say of it. One test holds the file to those tables: every row of them is
  a case of the file with the same issues.
- `tests/filterqueries.py` holds a filter of issues as one query on a database, rule 970, for a backend that keeps
  issues in tables, which CoDuck does not have: the tables of an issue (`SCHEMA`); `load`, which fills a SQLite
  database in memory from a world in the form of the world of the cases and stops a query that runs too long
  (`STEPS`); where the schema holds each attribute (`PLACES`, `TIMES`, `PROPERTIES`) and the one recursive query
  over the parents (`ABOVE`); `query`, the text of one SELECT and its parameters for a checked tree, made of
  `condition` and `where`; `kept`, the names it answers in the order of names; and `truth`, what its condition is of
  each issue.
- `tests/oracle/test_filter_queries.py` holds that translation to rule 970: the tables, the types of their columns
  and what the loader writes into them (`TABLES`, `NUMBERS`); that the loader stops a query that runs too long
  (`COUNTED`); the place of every attribute of the table of an issue; the SQL of each kind of condition
  (`SHAPES`); that no value stands in the text of a query and that the database folds nothing; every case of the
  file that keeps issues by the case, by the query and by `issues.matching` over the state repository of the world,
  and the negation of each; a condition on every attribute with every operator that its type takes, with the values
  of the world (`conditions_on`, `words_of`), each attribute of a type that the test knows (`TRIED`); a value that
  is not there; a filter at the limits (`AT_THE_LIMITS`); what the cases lack, over a world of the test's own with
  its state repository (`OTHER_WORLD`, `BEYOND`, `seed_other`); and the part of the page on a filter as a query.
- `tests/oracle/test_matching_route.py` holds the route `GET /api/matching/issues` to rule 972, on the state
  repository of the world: the names of every case of the file that keeps issues, the words and the place of every
  refusal of the parse and of the check, the place counted in the text as it was sent, an empty filter, the one
  `q` the route takes, a request line too long for the server, a state repository that cannot be read, that an
  answer follows `main` and the comments, and what an answer starts of git, counted by the stand-in of
  `tests/gitstarts.py`.
- `tests/oracle/test_page_filter_field.py` holds the search field of Issues to rule 973, on the world of the
  cases, with the page's clock held (`tests/latencypage.py`) where a test counts the times of the field and asks
  held or failed by the fixtures of the page (`is_ask`): what tells that the field takes a filter, the lists that
  take none, each change of the text asked once, the rows of a handful of the cases (`HANDFUL`) beside the state
  and the facets, an address of words alone, the letters that the server folds and the page did not, a change by
  anyone, the names of a read that began under another text, for which the page's clock is held and moved on
  until every read that a change starts has begun before the field takes its text (`reads_begun`, on
  `stepped_until`, which the tests of the inbox and of Home use too), the line of the count, a text on its way to
  a filter, the note with its times, its copy and its mark, which stands on the colon of a word, a colon and a
  blank, Enter and Escape, Escape before the note shows, an ask
  that waits with its pulse and what reduced motion makes of it, one that a later text overtook, one whose answer
  comes after the field was emptied or the text put back, one that failed and marks nothing, under a state
  repository that the test sets aside so that the server cannot read it (`unreadable`), each other failure that
  can pass, a server that is away (`unanswered`) and one that fails, which are asked again, a failure that the
  text causes, as a request line too long for the server, which is asked once, the words of an empty list, a page
  opened at a refused address, an ask that fails at a read of the list, with the route answered 500 by the test:
  at a refresh, which keeps the rows, the counts and a checked row, and at the address of the page, which is
  drawn whole with the note of the failure, asked again once for a read with the page's clock held, emptied by
  Escape, typed over with a refused text, whose note follows the rows once the ask is answered, answered later
  with rows or with a refusal, too long for a request, turned down with a 403, which is asked again and says so,
  answered without names, as by what stands before the server (`answered_without_names`), which is an ask that
  failed, and that of a pinned view, the way
  back, the keys, the panel behind the question mark with its examples
  (`EXAMPLES`) held to the server, the panel in a narrow window (`OUTSIDE`), and the contrast of the marks of a
  refusal.
- `tests/oracle/test_page_filter_views.py` holds the filter in pinned views, on Home and in the inbox to rule 974,
  on the world of the cases and with the helpers of `tests/oracle/test_page_filter_field.py`, which it imports: the
  dialog of Pin this view with the text as written, and that of the Reviews list as it was; no view pinned while
  the text is refused, nor at a refused address while the note speaks of another text whose ask failed, and
  Pinned on over a refused text; views pinned with a handful of the cases, each with its
  state (`VIEWS`), whose lists on
  Home hold the rows of Issues at their address (`expect_kept`, which presses Show more), also after an issue
  entered or left the filter; a view of words alone; the asks of Home counted at its load, at rest and after a
  change of `main`, a comment and a pin, with the page's clock held; an ask of a view that fails, at the load of
  Home, where the view says "not read" and every other list is drawn, the asks counted against the reads of the
  rows and the polls, and at
  a refresh, which keeps its rows, also for a second view of that text pinned meanwhile; a view whose text is
  refused, the two steps that mend it under its name, unpin
  and pin, with the focus after each, and the way that mends it under another name; a view too long to pin, on
  Issues, by a filter whose query has a length to the character (`long_filter`), and on the Reviews list; a
  failed read of the views, which gives its reason before a refused text; and
  the field of the inbox,
  over an inbox that holds the open issues of the world (`inboxed`): what tells that it takes a filter and that
  its bar is as high as its one row while no note shows (`expect_bar_of_one_row`), a handful of the cases that
  name no state (`INBOX_HANDFUL`), the facets and a change by anyone, the names read with the rows, for which
  the page's clock is held and moved on until every read that a change starts has begun before the field takes
  its text (`reads_begun` of that file), the line of the count over a folded group, the note with its times and its
  place under the row of the field and its chips, Enter and Escape, Enter before the answer, the words of an empty
  list, an address whose text is refused with its counts and a facet, an ask that fails at a refresh, which keeps
  the rows, an address whose ask fails, the chip of the text and Clear all, an ask
  that fails, the panel, and the place of the panel on Issues and in the inbox; and what the documents say of
  the three. The sentences of the page that the section of 1.12.1 of the changelog quotes stand in this file and
  in `tests/oracle/test_page_filter_field.py` as constants and as helpers that take a name or a number (as
  `NO_ROW_UNTIL`, `MEND`, `view_refused`), but for the first words of the sentence of an empty list, and
  `tests/oracle/test_changes.py` imports both files to hold the section to them.
- `tests/machinecases.py` holds the tables of the model's machines, which its tests read with no repository: the
  relations of two commits, the next step of the sync of one ref with its transitions, and reviews made write by
  write, each with the state the review machine must read after each of its commits.
- `tests/landingcases.py` is the table of the landing rules of the model: for each kind of write of a review, a part and
  the review as it is where the part would apply, with what its rule answers; the sixteen combinations of the
  branch relation and the state relation for an approval and for a done; the merges of a description; the refusals
  of the requests; and a replay after a done, each part judged as it was made and as the replay built the review.
- `tests/entrycases.py` is the table of the same writes made with the commands and the routes on one machine: each case
  names the row of `tests/landingcases.py` it stands for, whose verdict and words `tests/oracle/test_review_entries.py`
  holds the write and the entry it leaves in the log to.
- The tests' client approves as the page does: `Server.post_all` with the verdict approve sends as `showed` the values
  the view of the review gives (`showed_of` in `tests/conftest.py`), read just before it, `Server.approve` sends the
  values a test chooses, or none, and `storedfixtures.approval_over` gives what an approval made in the test's own
  process with `review.post_all` is made over.
- `rival_git` in `tests/conftest.py` lets a rival command run just before a write's first ref update; since the writer
  holds the one write lock, the rival moves the refs as a hand does, through a state folder of its own with its own lock
  and log, and a test that holds the lock itself takes it as every writer does, `actions.locked()`.
- A test that compares the state folder or every ref before and after a read first waits with `Server.settled()` until
  the pusher has nothing left to record, since an accepted push writes the log, the signal and the copies after the
  write was answered; and a fixture that makes the state repository anew takes its log away with it
  (`statefixtures.started_over`), as a person who starts over does, under the one write lock, so that no step of a
  server of the test writes the log of the repository taken away beside the one made next.
- A test that reads the outcome of Try again in the view of the remote first waits until the view is no longer
  pending: a turn of the pusher already under way when Try again was asked, past its read of whether to push every
  ref and before its read of the outcomes Try again clears, may push first, so the view says a push went through while
  the turn of Try again, which fetches and pushes every ref, is still due and keeps it pending.
- `tests/readycases.py` is the table of the remote branch a ready signal checks, rules 456 to 458: what the caller read
  in the clone (the remote `-o` names, the remote the record names, the branch's upstream and the remotes whose branch
  holds the approved commit), with the remote `model.ready_remote` chooses and whether the record follows it, or the
  words of the refusal. A test that gives the ready signal first sets the clone's record of the remote branch with
  `gitfixtures.pushed`, as a plain push leaves it, since the signal is refused until a remote branch holds the approved
  commit and CoDuck never pushes.
- `tests/system.py` also holds the pseudo terminal of a test: one of a size (`terminal`), the lines of Python by
  which a child takes it as the terminal that controls it, so that the key of an interrupt reaches the child as its
  signal (`OWN_TERMINAL`), and a locale of UTF-8 that the machine has (`utf8_locale`). The tests of the drawn form of
  `coduck gh sync setup`, `tests/oracle/test_gh_sync_setup_look.py`, run the command at such a terminal as its
  standard input, output and error (`Terminal`), wait for a question to stand on it before they type, and read
  what the terminal shows of what was written to it (`shown`), which fails on a sequence that the drawn form does
  not use. A test that sends the key of an interrupt or ends the input reads what the terminal shows without
  those keys (`unkeyed`), since each system shows them in its own way.
- `tests/gitstarts.py` is the one stand-in for git of the tests: first on the path of a command or a server under test,
  it notes each start of git with its process id, its parent's and its arguments and then becomes git as that same
  process, as it was asked, or refuses the one git command a test names (`Starts.refuse`); and it counts the starts of
  one process in one operation, which `tests/oracle/test_git_starts.py` holds to the bounds of rule 429; it counts a
  server's starts on a server whose pusher's thread does not run, so that they are the route's alone.
- `tests/ghfixtures.py` is the stand-in for gh, the only gh a test runs (rule 455): an executable `gh` in a folder of
  the test that notes each start with its arguments, its folder, its variables of gh and what it could read of its
  standard input; refuses an option `gh pr checkout` does not take, as gh does, and prints gh's help for its `-h`;
  answers `pr checkout` and `pr view` of the branch from a scenario by running git alone on the test's folders, and `pr
  list` and `pr view` of a number from files it reads at each start, so that a test changes them while `coduck gh pr
  watch` waits (rule 529); and ends with 64 for anything else. Behind it the PATH of the command holds a folder with a
  link to git and nothing else, and `isolated` in `tests/conftest.py` takes gh's tokens out of every test's environment
  and points `GH_CONFIG_DIR` into its home. A test of the wait of `coduck gh pr watch` starts the command in a child
  Python that sets `gh.LOOK_SECONDS` to 1 first (`ghfixtures.watching`); the package holds no variable of the
  environment for it. For `gh api` the stand-in runs `tests/ghapi.py`, and `ghfixtures.GitHub` is the side of the
  test of the GitHub that file holds: it makes repositories, issues, comments and GitHub Projects, edits them as a
  colleague does, reads the requests that came, and refuses or cuts off a request a test names. After every test,
  `github_requests` in `tests/conftest.py` holds each request that came to a `GitHub` the test made to those the
  GitHub sync may send (`ghfixtures.checked`, rules 686, 687 and 697), which a start of `gh api` that the stand-in
  could not take and a request it failed on are not; a test that sends another on purpose sets
  `on_purpose` on its `GitHub`. A test of a command of the GitHub sync runs it in the child Python of
  `ghfixtures.syncing`, which sets the pauses of `coduck.syncrun` to 0 first, and after them the constants of that
  module that the test gives, as the seconds between two polls of a watch.
- `tests/ghapi.py` is the stand-in for GitHub behind `gh api`, the only GitHub a test of the GitHub sync reaches:
  GitHub as plain functions over one dict, kept in `github.json` beside the stand-in for gh under a lock, which
  answers the requests the GitHub sync sends and no other, in the form `gh api -i` prints, refuses what GitHub
  refuses, knows a label and a login without regard to case as GitHub does (`spelled`, `labels_of`, `logins_of`),
  applies the parameters of the list of a repository's issues as GitHub does (`selected`), counts its issues for a
  search (`counted`) and answers the query for the update times of issues (`update_times`),
  filters the items of a GitHub Project by the query of their list as GitHub was seen to (`queried`),
  holds sub-issues as GitHub was seen to, an issue with one parent, the count of its sub-issues in its answer and
  the list of a parent's sub-issues in the order added (`link`, `unlink`, `sub_issues`), with a lag of that list
  after a link for a test that asks for one,
  answers the query for the parents of issues by their node ids (`parents`),
  and fails on an unlink of an issue that has another parent, which the GitHub sync never sends,
  holds what blocks an issue as GitHub was seen to (`block`, `unblock`, `blockers`), answers it for the issues of
  node ids, with their parents or alone, and for one issue in pages (`blocked_by`), and refuses a blocker that the
  issue has already and one that the issue itself blocks, in GitHub's words, while it takes one that closes a
  longer cycle, as GitHub was seen to, and holds in the answer of an issue the count of what blocks it and of
  what it blocks (`blocking`), so that the list of a repository's issues is answered anew after a blocker changed,
  gives an issue that is transferred a new node id, as GitHub was seen to (`transfer`),
  and notes each request in `requests.jsonl`, with why under `failed` for a start that is no request as
  the GitHub sync makes one and for a request it failed on. It is run by its path and imports nothing of the tests.
- `tests/ghsyncfixtures.py` holds what the tests of the GitHub sync share: a state repository with a product and
  issues, a sync config written and registered, and a command run in a child Python that sets the pauses of
  `coduck.syncrun` to 0 first.
- `tests/oracle/test_gh_sync_parent.py` and `tests/oracle/test_gh_sync_parent_pair.py` are the oracle tests of a
  project sync with a parent issue: the first holds the requests of sub-issues, the plan of the board, the look,
  with what it sends beside its two conditional reads, and the board end to end, the failure of a link and when it
  is tried again, a step that sent nothing, a pair in no sync set and what `coduck gh sync list` reads, with the
  helpers the two share, a state repository whose project names the parent issue of the stand-in; the second the
  twin field of a project as the record of the pairing, in both modes, the pair of the project and the parent
  issue, that pair beside the other sync configs of its state repository, and `setup` with a parent issue, for
  which it starts the `Setup` of `tests/oracle/test_gh_sync_setup.py`. A pair in no sync set of a project sync with
  a GitHub Project is in `tests/oracle/test_gh_sync_project.py` and `tests/oracle/test_gh_sync_project_looks.py`.
- `tests/oracle/test_gh_sync_created_parent.py` is the oracle test of a project sync that creates its parent
  issue (rules 940 to 949), end to end against the stand-in for GitHub, with the helpers of
  `tests/oracle/test_gh_sync_parent.py`: the first plan and the first sync run, with the create of the parent
  issue, its link and the board under it, a closed project, an empty brief, `since` and a filter, the cap of an
  hour, a watch before the agreement and a create that GitHub refuses; the link, made once, refused, with an
  open item that names the issue above, under an
  issue that is gone or moved by then, and tried again; a create and a link that were cut off; the sync config
  once the twin field names the issue, a field set by hand, one that names a GitHub Project, one that changes
  while a command goes, and a parent issue that is gone or moved; what `new` checks and what `list` shows; the
  sync config beside others and in the place of another; and where a parent issue to create meets the two other
  keys of rules 938 and 939: the labels of `create_with` that the parent issue gets, and its create under every
  value of `select`. Its state repository holds a project that
  names no twin. The format of the keys is in the tables of `tests/syncconfigcases.py`.
- `tests/oracle/test_gh_sync_children.py`, `tests/oracle/test_gh_sync_children_plan.py` and
  `tests/oracle/test_gh_sync_children_projects.py` are the oracle tests of the children of an issue, synced with
  the sub-issues of its twin: the first holds the sync config, the request of the look and a product sync end to
  end, each direction of a change, the first merge, a conflict with `diff` and `take`, several local parents, a
  parent that leaves the pairs, a sync config that takes the place of another, a twin under an issue outside the
  pairs, the open item of a link that failed, which names the parent, a loop, a step that was cut off and the
  seconds for which the sync takes its own link as made; the second
  the plan, with Worlds made by hand, and the documents of a plan and of a report; the third a project sync with
  a GitHub Project and one with a parent issue, a product sync beside such a project, and a project sync that
  names no relation.
- `tests/oracle/test_gh_sync_blocked.py`, `tests/oracle/test_gh_sync_blocked_plan.py` and
  `tests/oracle/test_gh_sync_blocked_projects.py` are the oracle tests of what blocks an issue, synced with the
  issues that block its twin: the first holds the sync config, the question of `setup`, the requests of the side of
  GitHub and the answers of GitHub that it refuses, what a look asks with each of the relations, a product sync
  end to end, each direction of a change, the first merge, a blocker added on each side, a blocker that is no pair,
  one that is no pair for a while, one whose twin was transferred or deleted, the sync base that takes what both
  sides agree on, a sync config that takes the place of another, a blocker that GitHub refuses, which is a failure
  of that one blocker, and `retry`, a step whose answer was lost, one that got no answer at all and one that was
  cut off, and `diff`; the second the plan, with Worlds made by hand, and the documents of a plan and of a report;
  the third a project sync with a GitHub Project and one with a parent issue, a sync base for each sync config,
  and a project sync that does not name `blocked-by`, in both of its modes, with no relation and with the children
  alone.
- `tests/oracle/test_gh_sync_create_with.py` holds the oracle tests of what the sync does with `create_with`
  (rule 938): first the functions by their values, the mapping of labels, what a new issue is given, the labels
  of a local issue store, the check of two sync configs of one store as a table, and the lines and the document of
  a plan; then the commands end to end, a create on each side, in CoDuck and as a file, with and without `labels`
  synced, an issue that the sync did not create, a create that was cut off and whose twin was labelled since, a
  label that is carried in neither direction, the sync base of a new pair, a label that was taken off, a pair with
  no sync base, the plan, the sync log and `diff` with its help, two sync configs of one store in either order,
  the one of them that names no label on each path of the merge, a look and `coduck gh sync list` by the one
  mapping of the store, for a product sync and a project sync beside a sync config registered by hand, the
  refusals of `coduck gh sync new`, a sync config that takes the place of another, a filter by the label and a
  project sync.
- `tests/oracle/test_gh_sync_select.py` is the oracle test of `select`, on which side issues are selected for the
  sync (rule 939): the sets and the plan with Worlds made by hand, the side that selects nothing, what is not
  selected and what is counted, the filters of that side, of the other and of both sides, the lines and the
  document of a plan, and a project sync with a parent issue and with a GitHub Project; then the commands against
  the stand-in for GitHub: an issue that is not selected in a sync run, a plan and `list`, a pair synced both
  ways with its comments, the failure of a create beside a sync config that does not select its issue, whatever
  its `select`, where no sync config selects it, and once its local issue cannot be read, what a look asks about
  assignees, two sync configs of one product in either order, a sync config that takes the place of another, a
  relation between two pairs, a project sync with a parent issue, the refusal of a public repository and which
  repository it is about, what starts a sync run of a watch, `create_with` of the side on which a sync config
  creates nothing, and what the documents and the help say. It takes its helpers for the comments, the children,
  a parent issue, a GitHub Project and an issue kept as last read from the test files of those.
- `tests/oracle/test_gh_sync_links.py` is the oracle test of the link of a plan to CoDuck's page (rule 733): the
  filter of each kind of sync config as a table of the sync config, the text of its tree and the issues that a filter
  cannot leave out (`FILTERS`), each read back by the language as the same tree and taken by the table of an issue,
  and the sync configs that have none (`UNSAID`), with no repository; then the commands against the stand-in for
  GitHub: for a product sync with and without filters, a project sync with a GitHub Project and with a parent issue,
  `select` of each value, and a filter whose values an attribute value mapping gives other names on GitHub
  (`MAPPED`), that the issues which `issues.matching` keeps for the filter of the link are the local issues that the
  plan has a create for, before a sync run and after one that created some (`shows_what_it_creates_from`); a sync
  config for files, one that selects on GitHub alone and one whose filter cannot be written, which have no link; the
  three counts of what the list shows too many, for a part of an issue on a board, an issue commented from the day
  of `since` on and a milestone in another case, with the line of the plan; the count of the issues of the inbox
  that the list does not show, with its line, and a part in the inbox, which is not counted as shown; a plan made
  while main moves, in the test's own process, whose numbers are of the commit that its look read; the two lines
  of documents made by hand, with one, two and three kinds of issue that a filter cannot leave out; and the Issues
  list of the page at the link, which shows a row for each create of the plan, and none for one in the inbox. It
  takes its helpers for a GitHub Project, a parent issue, one that the sync creates and a command with a constant
  set from the test files of those.
- `tests/syncconfigcases.py`, `tests/syncvaluecases.py`, `tests/syncmergecases.py` and `tests/syncpaircases.py` are
  the tables of the pure modules of the GitHub sync, which their tests read with no repository, no database and no
  GitHub: sync configs that are taken and refused, with the words of each refusal; attribute value mappings and
  the values they map, with values sent to GitHub beside what it answered; the merges of one sync attribute of
  one pair; and the readings of the pairs from twin
  fields and a pairs cache, beside which `tests/syncpaircases.py` holds what the tests of the plan share: a sync
  config, local issues, issues on GitHub and a World, each made by hand.
- `tests/herdrfixtures.py` is the stand-in for herdr in the same form (rule 546), the only herdr a test runs: an
  executable `herdr` in a folder of the test that notes each start with its arguments and what it read on standard
  input, answers `pane list`, `agent list`, `tab create`, `agent start`, `agent prompt` and the reports of a pane's or a
  workspace's metadata from files the test changes, refuses or answers any step as a test asks and ends with 64 for
  anything else, with git alone behind it on the PATH; beside it a stand-in for the server's listing, `/api/reviews` and
  `/api/version` on 127.0.0.1 at a free port, the readers of what the marks reported and of the pieces of a status line,
  and `watching`, which starts a command in a child Python that sets the constants of `coduck.herdr` first, as a test of
  a loop needs. `isolated` takes every `HERDR_` variable out of every test's environment, so that a run inside herdr
  never reaches the real one.
- `tests/latencyfixtures.py` holds what the tests of latency and of the batch of cat-file share besides it: when a
  process has read git and waits for its next look (`settled`, from the log of `tests/gitstarts.py`), and the signal of
  a change as the state folder holds it.
- `tests/latencypage.py` holds what the page tests of the poll and of the draw of a write share, rules 487 to 490: the
  tab hidden and shown again as a browser hides it, the page's own clock paused and moved on while its requests run,
  what the page asks of the server counted by path with what waits for its answer, a watch kept from answering, and what
  the page draws and toasts as it draws it.
- `tests/heldpage.py` holds what the page tests of held back actions and of the remote's sync share, rules 466 to 472
  and 483 to 486: a review that the first of two instances on one remote opened and both hold (`served`); writes the
  second makes while it is cut off from the remote over what the first changes meanwhile, so that its replay holds them
  back for real (`held_back`, and with it `notes_held` and `resolve_held`); one instance alone on a remote it can be cut
  off from (`alone`), and a Try again of its server whose fetch alone cannot reach the remote (`fetch_failed_alone`);
  and the hooks of the notices under the app bar, the settings, the page `/held` and the remote's dialog.
- `tests/newpage.py` holds what the page tests of the top bar of 1.7.0 and of New for you share: the count on the
  Reviews tab and a tab of the bar by its hook, the count's tooltip, a listing of many reviews new for you, and some
  that cannot be read, made from the first review the server lists, and a mark that a page was not loaded again.
- `tests/entryfixtures.py` holds what the tests of the entries of `main` and of the comments refs share: a state
  repository whose remote no push reaches, so that every write stays pending in the log of actions, its copy of `main`
  at its first commit; a commit of `main` another instance made, brought in under `refs/incoming/`; another instance in
  a state folder of its own, whose comments ref comes in the same way; and the replay and the entries held back, read
  through `tests/logfixtures.py`.
- `tests/logfixtures.py` holds what the tests of the log of actions share: the log's records read, written and damaged
  as rule 384 frames them; the copy and the incoming ref of a ref, which a test moves by hand as a fetch would, with the
  commits another instance made; the replay run in a process of its own with every module of the command loaded, so that
  each family of refs has its applier; the check that every local ref is its copy with the pending parts applied, rule
  383; and a stand-in for git on the path of a process under test that notes each ref it moves, with a copy of the log
  as the move starts, and stops that process by a kill just before or just after a ref move, or holds it there, so that
  a test reaches every place between a record and its mark.
- `tests/syncfixtures.py` holds what the tests of the sync share, rules 386 to 398 and 430: two instances of one state
  repository on one remote, a bare repository of the test's folder (`pair`), each with a state folder of its own, a
  clone of the reviewed repository and a git first on its path that notes each fetch, push and ref update and cuts the
  instance off from the remote while its URL stays set (`offline`, `online`), and a server where a test starts one,
  whose limits, the pace of the fetch among them, are set on the modules before it reads them (`Pace`); the wait until
  an instance has nothing left to do with the remote, every ref its copy, its incoming ref and the remote's alike
  (`at_rest`, and `turned`, which asks for a turn by Try again first); and what two instances read of a review, of
  `main` and of a comments ref (`reads_alike`). Since a turn of the server records a head that moved ahead (rule 354), a
  test that commits on a review's branch and then approves it or marks it done with no write of the author's between
  records the head first (`syncfixtures.head_first`), and one that reads a review's record after such a commit while a
  server runs moves the branch as no turn records it, behind its recorded head or rewritten, or starts its server with
  `syncfixtures.ASKED`, whose turns come only when something asks for one. Every write of the server asks for one, and
  on a slow machine that turn can come after the test's commit, so a test that writes through the server before it
  commits starts a server whose sync takes no turn (`gitstarts.quiet_server`, as `relationpage.quiet` does); that server
  pushes nothing, so such a test does not wait with `Server.settled()`.
- `tests/synccasefixtures.py` holds what the cases of two instances that meet share beside it: the entries an instance
  made since a moment, by their action ids, which a rewrite of its log does not lose (`known`, `made_since`); the action
  ids each ref of the remote carries; the promise of the sync, that every write landed once or is held back with exactly
  its words, that nothing waits, and that both instances read alike (`promised`); and the stopper of
  `tests/logfixtures.py` put in front of an instance's own git (`stopper_of`, `stopped_server`), so that its server can
  be held at a ref move while it reaches the remote only through the git that can cut it off.
- `tests/joinfixtures.py` holds what the tests of joining a state repository and of the letters of its instances share:
  another machine, a state folder of its own that `coduck state join` and the commands of the test run in, read for the
  folder, the letter and `current` that a join leaves there; the first instance, the test's own state folder, whose
  state `coduck state remote set` pushed to a bare repository of the test's folder; a remote made by plumbing; and the
  commits that take a letter, `make instance LETTER`. A test of a stop of the join kills it with the stand-in for git of
  `tests/logfixtures.py`, which watches its fetch, its push and its ref moves there.
- `tests/repositoryfixtures.py` holds what the tests of the state repositories of a machine share: the folder of each in
  the test's own state folder, the state folder itself for `default` and `repositories/NAME/` for every other; a second
  state repository made there by the layout of rule 405, with its remote's URL and its letter where given; what
  `current` holds; every file of a folder with its bytes and its times, so that a test tells that a command wrote
  nothing there; and the lines `coduck state list` and `coduck state switch` print. A test that makes another state
  repository current makes it in its own state folder and runs `coduck state switch` there alone.
- `tests/pinsfixtures.py` holds what the tests of the pins share, rules 415 to 419: what the pins ref holds, read from
  it, with the text and the subject of each of its commits; a commit made on it by hand, its tree `pins.json` alone or
  one given, and the ref taken away by hand, each moving the signal as another CoDuck process would; the words of pins
  this version cannot read and the digest the watch gives them; a restore from a backup's bundle as `deploy/install.md`
  says; and what a server answers of the pins, the views and the stars. A test that needs pins of a version before
  1.5.0, or pins a hand left, writes them there with `written`, since this version reads no pins file but in its
  migration.
- The helpers of `tests/gitfixtures.py`, `tests/statefixtures.py` and `tests/remotefixtures.py` that move a ref of the
  state repository by hand stand for another CoDuck process, and move the signal of a change as it would
  (`gitfixtures.move_signal`, `update_ref`); a test of the fallbacks that find a move by hand makes its moves within
  `gitfixtures.by_hand`, and a move a test makes with git itself moves no signal.
- `gitfixtures.refs` with no prefix lists every ref but those of the remote's side, `refs/fetched/` and
  `refs/incoming/`, which move whenever a push is accepted; a test that means them names a prefix, as `refs/`.
