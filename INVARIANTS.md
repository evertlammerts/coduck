# CoDuck invariants

What must stay true of CoDuck, and what is easy to get wrong, by subject. `AGENTS.md` says which part to read for
which change, and `LAYOUT.md` where each module, page file and test is. The specification is `tests/oracle/`, and
the rules by number are in `plan.md`: where this file differs from the code and the oracle tests, those hold, and
the difference goes to the maintainer. Keep the part you touch true when you change what it says.

## Reviews: where they live, their clone and their name

- A review lives only in the state repository, as the ref `refs/coduck/branches/PRODUCT/BRANCH/@N` (rule 342), or
  `refs/coduck/reviews/NAME` for one opened before 1.5.0, and changes only by the commit of an entry of the log of
  actions, one new commit on that ref for each entry, set under the one write lock by compare and swap
  (`review.written`), which on a clash by hand cuts the unanswered entry out of the log (`actions.withdrawn`) and makes
  the write again from a new read, judged anew, as a new entry; the migration's commits alone are no entries
  (`review.update`). Nothing of a review is in a clone: no ref, no object, no file; the review names the commits of its
  branch as text alone, in its trailers and anchors. In git, the server writes nothing but review refs, commits on
  `main` of the state repository, commits on its comments refs and on its pins ref, the copies of the remote's refs
  and what the remote was last seen to hold (`refs/fetched/`, `refs/incoming/`), the refs it takes in from the
  remote and, in the state
  repository's own configuration, the one key `remote.origin.url`: it never merges, pushes, fetches or moves a branch of
  a repo it reviews. Three commands, and no route of the server, make something in a clone, and only by running git or
  gh as the user typed them: `coduck worktree add`, `coduck clone` and `coduck gh pr checkout` (`src/coduck/wrappers.py`
  and `src/coduck/gh.py`).
  `coduck review pull` writes the worktree it runs in and its index, and marks the edits taken in the review; it commits
  nothing.
- Every function of `review.py` works on the review's place, `review.Place`: the store, always the state repository, the
  ref, and the clone, the git directory that holds the branch, which `review.clone_of` finds in this machine's registry
  of clones (rule 360). A read or write of the review ref, its commits, trees and blobs goes to the store; a read of the
  branch, the base, a merge base, a head or the code goes to the clone. An edit is made in the store, and the server
  writes no object into a clone; the one write of a review into a clone's objects is `coduck review pull`'s, which
  writes the base blob of each edit it applies before git's three way merge. `tests/test_seam.py` keeps store and clone
  apart, so that a call sent to the wrong one fails: rule 111.
- A review's clone is a fact of the machine, never of its record: the registry of clones, `clones.json` of the state
  repository's folder, `{"format": 1, "clones": {"PRODUCT": [GIT_DIR, ...]}}`, names each product's clones by their
  shared git directories, and `src/coduck/clones.py` alone reads and writes it, replaced by a temporary file, `fsync`
  and a rename under the write lock, `write.lock`, each write moving the signal of a change. A clone enters it by an
  open, by a command that finds its review there, `review wait` among them, which reads no code and asks for the clone
  all the same (`review.clone_found`), by `coduck product register`, by `coduck clone` and by the migration, and a gone
  one, whose folder holds no file `HEAD`, is passed over and left out at the next write; a file this version cannot read
  is an empty registry for every reader and refused by every write (`clones.writable`), repaired by nothing (rule 430),
  so a command run in a clone that finds its review there, which adds the clone, refuses too, while one run outside
  every clone reads on. The products of a clone are those the registry names, else those whose origin is one of its
  remotes (`review.clone_products`). A command reads its review's code in the clone it runs in where that has its branch
  and is one of its product's, or fits no product of the review and holds its recorded head, as `review.here` found the
  review from it, a clone that enters no registry (`review.command_clone`), else in `review.clone_of`'s, as the server
  does: of the clones of its product that have its branch as a local branch, the first whose branch holds its recorded
  head, else the first of them; where none has the branch, the first that holds its recorded head, else the first clone
  of any other product that holds its recorded head. That order is held in one place, `review.chosen`, which `clone_of`
  takes for one review and the listing and its version for all of them, from each clone's branches read once
  (`review.Registry`), so the two never choose apart. With none, `Place.clone` is None and the review reads as one whose
  branch is gone: an open one shows no code, its span empty, and gives its recorded span beside it (`recorded`, rule
  355), and a finished one shows the span it recorded, unchecked. Where no clone of the machine has the branch, what
  needs code refuses with the words of `review.code_of`, which name the product and the branch, and what needs none
  works. `product register` puts the clone it runs in in the registry and commits nothing; which clone a user registers
  for a product is the user's.
- A review is named by its product, its branch and its round, `PRODUCT:BRANCH` for the first and `PRODUCT:BRANCH:N`
  from 2 (`names.py`, rule 340). An open takes FILE or no description, its title then the branch's name, and its
  product from `-p` or from the products of its clone (`review.product_for_open`); it never makes a product. It
  takes the next round under the write lock, `write.lock` in the state folder, and creates the ref in a
  transaction on the condition that it does not exist; it is refused while a review of that product and branch is
  open, one named before 1.5.0 among them, whichever clone opened it, so of two opens at once one makes the review.
  The holders that `-i` and `-c` name gain the review in the same transaction, by one commit on `main` made with
  `state.applied` and `state.committed`. A name never changes; a review named before 1.5.0 keeps its name, and no
  review is named so any more (rules 114, 344).
- A review is named in full, by its branch, or by its branch and round, and one opened before 1.5.0 by its id or its
  words, through `issues.lookup` on the review refs of both families whose names follow a rule, read or not:
  `PRODUCT:BRANCH:1` as `PRODUCT:BRANCH`, a branch alone or `BRANCH:N` in the one product that has it (rule 346);
  `REPO/N` names nothing, in words that say how a review is named. Without `-r`, a command takes the open review of
  the current branch for its clone's product, so every clone of a product, and every worktree of each, shares the
  review of a branch; `review.open_in` is the one expression of those reviews, which the view of a linked file takes
  too. Where none of the clone's products has one, it takes the one open review of that branch, of any
  product, whose recorded head the clone holds (rules 344, 360, 433 and 434). Every reader of review refs reads both
  families: `state.REVIEW_PREFIXES`, `state.named_reviews` and `state.review_ref` (rule 343).
- The tree route, `GET /api/reviews/NAME/tree`, reads one tree object of the head it names, in the clone, without
  asking whether the review had that head, as `/file` reads the span it is given, and writes nothing. It reads no
  blob, so it cannot tell a binary file; the card a file opened from the tree gets is a card of rule 88.

## Writes of a review and its state

- An approval and a done check the request before they are made (rule 373), under the lock, on the review as the
  write read it, in this machine's clone of the review, the command's own for a command: `review.approval_refused`,
  through `review.refusals_of`, the one source of the view's `refusals` too, so that the two never disagree, refuses
  an approval in the words of `model.approval_request`, and `review.done_refused` a done on an open review in those
  of `model.done_request`, by the branch relation alone.
- Every write records its side: the `role` of each event, the `Role` trailer of each review ref commit and the `Role`
  trailer of each commit on `main` of the state repository, `reviewer` for the server and for a message that a command
  posts for the reviewer with `-w`, and `agent` for every other write of a command; a migration, the commit that makes
  the state repository and the one that takes a letter, write for neither side and record none. A message posted for the
  reviewer also records the name the command runs under, `through` on its events and the trailer `Through` on its
  commit, and `review wait` and `review show -u` count it as that name's own. Whatever tells the two sides apart reads
  that side and compares no name with a setting. The one reading by name is of a write from before sides were recorded:
  it is the reviewer's when its author is among the `reviewers` that the review's migration pinned.
- A write of a review is an entry of the log of actions before it is a commit (rules 369, 380 and 381), in
  `review.written`: under the one lock, a maker reads the review and answers its part, what the write was given and
  copied by value, what it was made over and the ids it made; the part's landing rule judges it (`model.lands`, on
  the review as `review.now_of` reads it) before the checks of the write that copy anything, so that a write on a
  finished review is refused in the rule's words for its kind, and a write that changes nothing appends no entry,
  makes no commit and answers as the write that set the value did, the version as it is; then the entry is appended,
  durable, its commit set and the mark written. The commit comes of the entry alone, through `review.applied` and
  the function of its kind in `review.CHANGES`: its ids, its times, its writer, the lines and files it copied, both
  its dates the entry's and its `Coduck` trailer the entry's version, so that `actions.APPLY["review"]`
  (`review.applied_part`) makes the same commit again from the same entry and parent, whichever CoDuck runs it, as
  recovery and the replay do, which `tests/test_review_entries_more.py` holds for every kind. A new kind of write of
  a review gets a maker, a row in `CHANGES` and a row of the landing rules, and its function in `CHANGES` reads no
  clock, clone or setting. What a write reads to make its part, as the span `record_head` records, it reads of the
  record it is made on, under the lock, never of an earlier read.
- A describe is made over the text it started from, which the page sends as `over` and a drafted describe keeps;
  where the description is another text by then, the two are merged by lines with `git.merge_file`, outside the model,
  and a merge with conflicts is refused with 409, `conflict` (git's merged text with its markers) and `value` (the
  description now), and for a drafted describe of a Post all its `draft` (rule 371); a clean merge is judged again,
  so that one that gives the description as it is writes nothing. A replay that holds such a describe keeps the same
  two in its held entry's `shows`, `conflict` and `value` (`review.Conflict.shows`), and the page's mending of it is
  made over that `value`, never over the description it shows by then, so that a change made since on another
  instance is merged in and not undone (rule 475). An approval carries `showed`,
  the four values the page showed (the description's blob, the recorded head, the base, with `baseRemote` for a
  remote's branch, and the number of marks needs input), which the route requires and nothing fills in (rules 370 and
  373). A drafted resolve or reopen keeps the number of messages its thread held when it was drafted, and Post all
  judges it over that (rule 370). A Post all's entry names the drafts it consumes and keeps them whole; they leave
  the drafts file only once the review's ref holds the post's commit, before the mark, and where that fails the
  entry stays for the next holder's recovery, which takes them out (`actions.FINISHED["review"]`, `review.consumed`),
  so that no draft is lost and none is posted twice. A held one goes back to drafts in one step that recovery
  finishes: the record `back` first, then the drafts put back by their ids, then the drop (`review.drafts_back`,
  `actions.RESTORE["review"]`, `review.restored`, rules 390 and 395), among the drafts of the review its ref holds
  then (`review.restored_under`), whichever came first of the return and the join below. An open a replay holds back
  because its ref
  holds a review of another opening version, opened on another instance, brings the drafts kept under its version
  to that review's, after them in their order, and its drafts file goes, in the same step under the lock, also at
  recovery (`actions.HELD["review"]`, `review.joined`, rule 395).
- A command writes under the name its `-n` gives, or else under `coduck.cliuser`, and the server as `coduck.webuser`;
  with `-w`, `review reply` and `review comment` write as `coduck.webuser` through the command's name, those of issues
  and projects as the web user of the state repository. News for a waiting caller is every commit on the review ref by
  another name, a commit's name being its `Through` trailer when it has one beside `Role: reviewer` and its author
  otherwise, plus a Done by anyone, and never a migration, a note or a commit of an entry that changed nothing; where a
  replay built the ref again after the version waited from, the news are the commits after the two part but those whose
  action ids the chain up to that version holds (`review.news`, rule 394); for the `wait` of issues and projects it is
  every commit on the comments ref by another name, read the same way, and never a change of the thing's file on `main`.
  The state of a review and what is new for the reviewer come from the side each write recorded and from the word that
  names each commit's action in its message, so the names of the actions are part of the behavior: `NO_WRITE`, `NO_NEWS`
  and `NO_ACTIVITY` in `review.py` list those words, and a new action goes into them on purpose. A run specification
  (`spec`) is in the last three: it changes no state, is news for no one and does not move the review's last activity.
  The facts of a review, `FACTS`, a change of its product, of its labels, of its clone (`register`, which commits of
  before 1.5.0 name) and of the remote it names for the ready signal (`remote`), are in the first two, and `register`
  and `remote` in the third too: they change no state, are news for no one, end no approval and no mark of the ready
  signal, and are no look of the reviewer's. The recorded head (`head`) is in the first two and in no other: it is news
  for no one and no look of the reviewer's, but it ends an approval and, where a person recorded it, moves the review's
  last activity; one the server recorded by itself, for neither side (rule 354), does not, since the commit time of the
  branch's head counts already (`review.acted_at`), so that every instance reads the same activity. A message the
  reviewer posted through a session answers the author's messages and is no look at the review: what else is new for the
  reviewer counts from their last write of their own.
- A review has no turn. Its state (needs input, approved, ready) says how far it is, read by the review machine,
  `model.review_state`, from the review's record and history alone, never from a clone, so that every machine that
  holds the same commits reads the same state; and three things end an approval: another recorded head (`head` in
  `review.json`) than the one the approval saw, a description or base other than the approval's, and a message with
  the mark needs input, an event `needs-input` in the conversation written in the message's commit. A message
  without the mark, a later Post all with Comment and a reopened thread end nothing. Heads are compared, not times,
  so a reset and a rebase end it too once their head is recorded: a write of the author's side records the head its
  branch moved to first, in an entry and a commit `head` of its own, which stays when the write is then refused, and
  every commit names the recorded span in its `Head` and
  `Merge-Base` trailers, read from the record and never from a clone. A note is a fact about the review: it changes
  no state and is new for no one, and it moves the time of the review's last activity. The ready signal is marked
  for the reviewer until either side writes again, an author's note included.
- A ready is refused until a remote branch that the clone of the command knows, `refs/remotes/R/B` as the last push
  or fetch left it, holds the approved commit: CoDuck never pushes or fetches for it, so a plain `git push R B` is
  enough. Which remote it checks is chosen in one place, `model.ready_remote`, from what `review.chosen_remote` reads
  in the clone: `-o`, the record's remote, the branch's upstream of its own name, the one remote that holds it. A
  URL of the record, or an upstream given as a URL, that no remote of the clone is ends the choice with a refusal,
  whether the upstream was set before the open or after, since no remote branch of the clone can show a push there.
  The remote it checked is recorded by an entry `remote` just before the `ready`, the two judged together before
  either enters the log (the first maker of `review.written`), and a refused ready records none, so a ready records
  no remote of the upstream first as the other writes of the author's side do; a head it recorded first stays.
- What a command stores never comes from the word typed. The five writes to a review that go through `review.act`,
  `review text`, `review comment`, `review reply`, `review resolve` and `review reopen`, store the word that `stores`
  of their row in `cli.COMMANDS` gives, the word 1.5.0 stored (`review text` stores `describe`), and every other write
  of a review stores the word its own function in `review.py` names; a verb of an issue, a project or a product takes
  its kind from its row; and the folders of the state repository stay `issues`, `projects` and `products`, so that a
  review written by one version reads the same on the other.
## Threads and anchors

- A thread's log only grows, and no write is lost: every write is a ref update on the condition of the ref's old
  value, tried again on a clash.
- A thread follows its lines by git's plain line diff from the commit it was written on to the head, and a thread on
  a text of the state repository, the description or a thing's file, from the blob of the text it was written on,
  where that blob is a text of the ref's history, to the text now (rule 353). Where a thread's part is applied on a
  ref whose history lacks the text it was written on, as after a replay that merged it, its anchor is written moved
  by that diff to the text there, naming that text's blob, or as written where its lines are gone
  (`review.anchor_where_applied`, `comments.anchor_on_main`, `review.moved_on_text`). There is no
  matching by likeness, no diff that ignores white space and no rename detection, on purpose. An outdated thread
  sits where that same diff put its lines, its `place`, while its `position` stays empty: what needs exact lines,
  a suggestion for one, reads `position` only. A thread on a file as a whole follows its path and no lines: its
  `position` is `{}` while it is current and null when it is outdated, its `place` is always null, and no
  suggestion applies to it (rule 122).
- `review show -u`, and `show -u` of an issue or a project, also list a resolved thread whose last message is another
  name's and came after the caller's last write to the review or the comments ref, marked `"answered": true` and in its
  heading; a caller who never wrote there is shown none, and `wait` is unchanged. `review.answered` resolves the version
  it is given to its commit among the ref's history, compares commits by that history, reading each such thread's log at
  the caller's last write, never by times.
- Threads are given in the order they were opened, by the commit that added each one's log (`review.opened_threads`,
  one `git log` of the review ref), those that one commit adds, as a Post all does, in the order of their ids, which
  are random. `review show` and the page read that order and keep it; never sort threads by their ids or their times.
- A message of a thread on a file as a whole shows a suggestion block as code (`renderBody` with `asCode`), with no
  Apply, and the server refuses to apply one: the thread has no lines to replace.

## Products, projects, issues and `main`

- Products, projects and issues live only in the state repository, the bare git repository `state.git` in the state
  folder, as Markdown files on its branch `main`. CoDuck reads them from the commit `main` points at, never from a
  worktree, and changes them only by a new commit on `main`, each the commit of an entry of the log of actions whose
  one part holds its changes as data (rule 391): the name of each change's maker and its arguments, from which
  `state.change_of` makes the change back, every maker being in `state.MAKERS`, the name of a thing it creates and
  the bytes of a file it attaches, and the subject of its commit. The write is judged, logged, applied and marked
  under the one write lock, and its compare and swap on the branch's old value meets only a hand: then the entry,
  never answered, leaves the log and the write is made again from its changes with a new entry. Only a replay and
  recovery build a commit from an entry's data (`state.replayed`, the applier of `main`), each change made over what
  it was made over, a batch as one commit and held back as a whole, every review a change names (a list of `reviews`,
  an attach to a review) read at its ref as the replay built it. The commit of an entry, made now or built again
  (`state.entry_commit`), takes from the entry alone its action id, its writer, its time and the version of CoDuck
  that made it, and from its part the line of what it was made over, so that the same entry on the same parent is
  the same commit whichever version builds it and whatever its changes write then. Reads write nothing; the first
  change makes the repository.
- CoDuck never deletes, renames or moves a file of the state repository. A commit it makes changes only the files
  its action names, and in a file only the field, the title or the text it names: every other byte, a field it does
  not know among them, stays as it was. Once a file is on `main` under `assets/`, CoDuck never changes, renames,
  moves or deletes it either: every attach adds one new file in one commit, under a name no file of the thing's
  folder holds in any case, and bytes that a file of the folder holds already under a stored name attach nothing.
- A file of the state repository that CoDuck cannot read is a problem of that file alone: CoDuck lists it, shows it
  as it is, offers no change of its header and goes on with the rest. What CoDuck writes is valid; it repairs
  nothing it did not set out to change and removes no name that leads nowhere.
- The header of an issue may hold three fields that it may also leave out (rules 585 to 589, which
  `tests/oracle/test_issue_fields.py` pins): `twin`, one value, the issue on GitHub that the issue is paired with,
  as `owner/repo#N` with N of 1 or more (`issues.TWIN`, stricter in its number than `tasks.PULL_REQUEST`);
  `milestone`, one value; and `assignees`, a list of texts. They made no new format: a version that does not name
  them keeps them as written, and the state repository stays in format 1. The tables of `issues.py` hold them,
  `SET`, `LISTS`, `KNOWN` and `ONE_VALUE`, with `OPTIONAL` for the values a file may leave out and `EMPTIED` for
  those a change may take away with None, the origin of a product, the twin of a project (rule 871) and the twin
  and the milestone of an issue. A file
  whose twin has another form, whose twin or milestone holds two values or a value in brackets, or whose milestone holds blanks
  alone is unusable, a problem of the group `field` as a state of no kind is one of the group `state`
  (`issues.file_problems`), so that no reader takes an issue for paired by a twin it cannot read. The twin and the
  milestone are read as every field of one value is (rule 93, `issues.held`): a list on lines of one item gives that
  item as the value, and an empty value, in quotes too, is none, as a field left out is. An assignee is checked as a
  label is, when it is added and not when it is read. `issue set` takes the twin and `issue unset` empties it, and
  no command takes the milestone (`cli.NO_COMMAND`), though the routes of the server do, since they take whatever
  `issues.SETS` holds. What can be taken away is said in two tables beside each other: `issues.EMPTIED`, which the
  change (`set_value_change`) reads, and of those `issues.EMPTIED_BY_USERS`, which the choices of `unset` and the
  routes (`server.value_of`) read, so that null takes the twin away in a route as it takes the origin, and takes no
  other value away. The milestone is in the first alone: the GitHub sync takes it away through the maker, and no
  command and no route does. The view of an issue (`issues.issue_view`) holds
  `twin`, `milestone` and `assignees` only where the issue holds them, so that the view of an issue without them,
  and what `issue show -j` prints of it, is what it was before 1.8.0: an upgrade keeps what every read printed (rule
  578, `tests/oracle/test_upgrade.py`), and a key that every view gained would be a change of every such read. The
  page's own table of the fields it knows, `KNOWN` in `page/issue.js`, does not name the three: the page shows them
  as it shows every field it does not know, as written.
- The header of a project may hold `twin`, one value, which it may also leave out (rules 870 to 872, which
  `tests/oracle/test_projects.py` pins): what the project is kept equal to on GitHub, an issue as `owner/repo#N`,
  the form of the twin of an issue (`issues.TWIN`), or a GitHub Project as `orgs/NAME/projects/N` or
  `users/NAME/projects/N` (`issues.GITHUB_PROJECT`). `issues.is_twin` says which forms the twin of each kind takes,
  and the twin of an issue still takes an issue alone. The form of a GitHub Project is the one a sync config names
  one in: `issues.py` stands before `syncconfig.py` in the order of the modules and `syncconfig.py` is pure, so
  each holds the two patterns, `syncconfig.ISSUE_FORM` and `syncconfig.PROJECT_FORM` being the same texts, which
  `tests/test_seam.py` holds. The field made no new format: a version before 1.9.0 keeps it as written and shows it
  among the fields it does not name, and the state repository stays in format 1. The tables of `issues.py` hold it
  for a project as they hold the twin of an issue, `SET`, `KNOWN`, `ONE_VALUE`, `OPTIONAL`, `EMPTIED` and
  `EMPTIED_BY_USERS`: a project whose twin has another form, or holds two values or a value in brackets, is
  unusable, a problem of the group `field` (rule 870); `project set` takes the twin and prints it, and `project
  unset`, a command of its own, empties it and takes no other field (rule 871); and the view of a project
  (`issues.project_view`), what `project show -j` prints and what the page reads, holds `twin` only where the
  project holds one, as that of an issue does, `project show` prints it in a line `twin: VALUE` after the board,
  and the routes take it as they take the twin of an issue, null taking it away (rule 872). The page shows nothing
  new: the field stands among the fields of the header, as written. No thread of a project is mirrored, whatever
  its twin names (`comments.has_twin`). The core reads and writes the field with no module of the GitHub sync, and
  what it names is checked by its form alone.
- A change of a value (a title, a state, a product, an origin, a twin or a milestone), a text or a list may name the
  value or the list it was made over (`over`), and is refused when the thing holds another by then, for a list
  another sequence of items where the change would change it; a text over another text is merged by lines with it
  (`git.merge_file`, the sides
  labelled by `model.WORDS`), written where the merge is clean and refused with `conflict`, the merged text with
  git's markers, where it is not (rules 371 and 391). The compare runs inside the change that `state.write` or
  `state.write_many` makes, so that the compare and the commit are one step under the lock; in a batch a change is
  compared with what the changes before it made. A change without `over`, as every command makes, is made over
  whatever is there, and its data records the value it read as its `over`, which a replay compares; a change of a
  list made over none is made over none in its data too, since adding always lands. On a replay a create lands while
  no thing of its kind holds the id of the name it made, and an attach under the name its write handed out alone:
  it lands while no name of its folder is that name in any case, the same bytes under another name among them, is
  NOTHING where a file of exactly that name holds the same bytes, and is held where one holds other bytes; a part
  held back gives the words the same write is refused with when it is made now, a batch's after the kind and the
  name of the change's thing, and a text whose merge conflicts its merged text after them and as the refusal's
  `conflict` (`state.Conflicted`), which the list of held actions shows. The line of what a commit on `main` was made
  over is `{"over": {"changes": [...]}}`, what each change of its entry was made over, a text by the id git gives it
  as a blob (`git.blob_named`, the one reckoning of it, with no git).
- The first word of the subject of every commit CoDuck writes on `main` of the state repository names its action,
  one of `state.ACTIONS`; a commit made by hand may say anything. A change of many things has one action, so the
  joined subjects of its changes start with that word too. The first word of a commit on a comments ref is
  `comment`, `reply`, `resolve`, `reopen`, `mirror`, `receive` or `edit`, or `migrate` for the migration's step to
  format 2 or to format 3, and no such commit is ever made on `main`; `watch.COMMENT_EVENTS` holds the seven, and
  `state.ACTIONS`, the first words on `main`, none of them. The first word of a commit on the pins ref is `pin`,
  `unpin`, `rename`, `star` or `unstar`, the kind of its entry, the migration's included, which brings a pins file
  of before in as pins.

## Comments on issues and projects

- The comments on an issue or a project live only in the state repository, in a ref of the thing's own,
  `refs/coduck/comments/issues/NAME` or `refs/coduck/comments/projects/NAME`, and nothing of them is written on
  `main`: a comment moves no version of `main` and changes no review. It is its thing's latest activity, by the
  newest commit of its ref, which `issues.commented` reads with the refs of each request and never keeps in the
  catalog, so a ref this version cannot read counts by its newest commit too. The tree of a comments ref holds
  `comments.json`, in format 3, and `threads/ID.jsonl` and nothing else, and a thread's log only grows. Every write is
  one commit on the ref, the commit of an entry of the log of actions (rule 392), judged by the landing rules of
  `model.Comments`, those of a review's threads: a new thread while the thing's file is on `main` and its id is free,
  a reply while its thread exists, a resolve or a reopen while the thread holds the number of messages it was made
  over, and NOTHING, which writes nothing, where the thread is in the state it sets already. Its compare and swap
  meets only a hand under the lock: then the entry leaves the log and the write reads the ref again and is made
  again, and refuses a ref that another hand replaced meanwhile, one that is gone or no longer holds the commit an
  earlier try read. The events of a commit made of an entry take the entry's time, and `comments.replayed`, the
  applier of the comments refs, builds the same commit again from the same entry on the same parent. A comment needs
  the thing's file in `main`,
  whether it can be read or not; the ref of a thing whose file is gone stays and shows nowhere. A thread on lines
  counts them over the whole file, its header included, names the text it was written on by its blob, and follows
  its lines from that blob, a text the file held along `main`, to the file's text at the `main` read (rule 353). A
  comments ref this version cannot read, by what its newest commit holds, is refused as a
  whole, by every read, every write and `wait` at each poll, and left out of the summary; nothing repairs it. A ref
  of format 1 or 2 is such a ref until `coduck state migrate` brought it to format 3 (rule 600).
- From format 3 a message holds an id, eight hex digits that no message of the comments has, made with its entry
  (`made.message`), and a message written before is named `#N` by its place among the messages of its thread,
  counted from 1 (rule 601). An `edit` event names its message by that id and changes its body, gives it `comment`,
  the address of its comment, or both: the log of a thread still only grows, and `comments.events_read` gives the
  body a message has now with its earlier ones, which the view shows as `versions`, and each edit with `of`, the
  name and the time of its message, and `was`, the body it replaced (rule 602). The command names an edited message
  by that name and time, which the line of the message shows, and prints each text of a message once: in a listing
  the message's line holds the text it has now and the edit's the text it replaced, and in the news of `wait`, which
  holds the edit alone, the edit's line holds the text it gave. The address is a
  text that CoDuck keeps as it is given and never takes apart, and nothing of the stored form, neither the mark of
  a thread nor a message's address, names a forge or reaches one: `comments.py` talks to no twin, and the actions
  `receive` and `edit`, which bring in what a twin holds, are for the code that does (rule 607).
- One thread of an issue that has a twin carries the mark of the mirrored thread, a `mirror` event in its log,
  since `comments.json` never changes after its first commit. Whether the issue has a twin is read from its file at
  the commit of `main` a write is judged on (`comments.has_twin`: a `twin` in a header that reads, one value that
  `issues.twin_value` takes, so that the form of a twin is that of rule 586 alone), which on a replay is `main` as
  the replay built it; a project has none. The landing rules are rows
  of `model.RULES` as every write's (rule 612), so a replay judges each as when it was made: the mark, on a thread
  or with a new one, lands only on an open thread on the whole issue while no other thread carries it, and is
  NOTHING on the thread that carries it (rule 603); a resolve of a mirrored thread is held (rule 604); a message in
  it is held while the issue has no twin, the thread keeping its mark and its messages (rule 605); a comment that
  arrives (`receive`) is a message in the mirrored thread, the one it names or else the one the comments hold, under
  the name and at the time it was written under and on the agent's side, whatever the entry's writer and time, opens
  that thread where the issue has none, and is NOTHING where a message of the thread holds its address; an address
  is one message's, so an `edit` gives its message none that another message of the thread holds
  (`model.address_held`), changes the body alone where it gives one beside such an address, and is NOTHING where it
  changes nothing (rule 608); an `edit` needs its thread and its message alone. Where a replay writes a comment
  that had opened a thread here into the mirrored thread another instance marked, the thread it had opened is not
  built, and a later part that names it is held as every part whose thread did not land (rule 392); no message
  lands in another thread than the one its part names but that comment, which holds its address, so none is left
  to be posted twice. `comments.act` refuses the mark from every writer but the reviewer's own,
  one on the reviewer's side with no `through`, and the route refuses `receive` and `edit`, so that no command
  starts a mirrored thread and no request brings anything in (rule 606). The view gives the messages of the
  mirrored thread in the order of their times, every other event at its place in the log (rule 609). That order is
  the reader's alone: each message of the view holds `number`, its place among the messages of the log, by which
  the page's address of a message names it and `comments.logged` gives the log's order back, and who a thread
  waits on, in the view's `waiting`, in the summary's counts and in `show -u`, is who did not write the message that
  came in last, read from the log. The mark and an edit are no one's word in a thread. The news of `wait`
  (`comments.news`) says of each thread whether it is the mirrored one, read from its whole log at the commit of
  the news, so that its heading says so as that of a listing does (rule 610).
- A message over the limit that GitHub names for a comment is refused where it is written, since what stands in
  the mirrored thread is posted to the twin as it is and GitHub says that a comment holds no more than 65536
  characters, `comments.COMMENT_LENGTH`, the one place that names the limit. It is what GitHub says where it
  refuses a comment, `Body is too long (maximum is 65536 characters)`, and not what it holds: it took a comment
  of 66,040 plain letters the one time that was measured.
  A write that is made now (`comments.judged`, which the command and the route both
  go through) refuses a reply in the mirrored thread and the message of a new thread that starts as the mirrored
  one where it holds more, in words that name the limit and say that the thread is mirrored, and the mark on a
  thread that holds such a message without the address of a comment (`comments.unpostable`). It is no landing
  rule: a replay judges no length, so a message that was written before stays where it is; a comment that
  arrives and an edit hold what the twin holds and are never refused for their length; and every other thread
  takes a message of any length (rule 830).

## Pins and stars

- The pins are the reviewer's and live in the state repository, in the ref `refs/coduck/pins/home` (`pins.REF`, rule
  415), whose tree holds `pins.json` alone: `{"format": 1, "projects": [...]}`, the names in the order they were pinned;
  while a view is pinned, `{"format": 2, "projects": [...], "views": [{"name", "page", "query"}, ...]}`, the views of
  Issues and of the Reviews list in the order they were pinned, no two of one name and no two of one page of one query;
  and while a star is set, `{"format": 3, "projects": [...], "views": [...], "stars": {"issues": [...], "reviews":
  [...]}}`, the full names starred of each kind, each once, in the order starred. It is written in format 3 while a star
  is set, else in format 2 while a view is pinned, else in format 1, so pins no star touched stay what 1.1.0 reads and
  pins no view touched what 1.0.0 reads, and `pins_in` reads the three formats and nothing else. A view's query is the
  text after the `?` of its page's address, which the server keeps without reading it. Every pin, unpin, pin of a view,
  rename and unpin of a view, star and removal of a star is an entry of the log of actions and one commit on the pins
  ref, whose subject names it (`pin project NAME`, `pin view NAME`, `rename view OLD to NEW`, `unpin view NAME`, `star
  review NAME`, `unstar issue NAME`), made by `pins.write` under the write lock on the pins at the ref's tip and judged
  by the landing rules of `model.Pins` when it is made and on a replay (rule 416), whose applier, `pins.replayed`,
  builds the same commit again from the same entry and parent: a pin and a star always land, and so do an unpin and the
  removal of a star, each NOTHING where it is set or gone already; a pin of a view is held back where a view holds its
  name by then, and is NOTHING where a view holds its page and query, under any name; a rename is made over the old name
  and lands while a view of that name is pinned and no other holds the new one, is NOTHING where a view holds the new
  name and none the old one, as after the same rename made on another instance, and else is held back, in the words its
  write is refused with when it is made now. Made now, a write that changes nothing writes nothing and answers the
  version the ref has, but an unpin or a removal of what is not set, and a pin of a view whose page and query another
  view holds under another name, are refused in the words they had. A pin or a star moves no version of `main`, of a
  review or of a comments ref; the watch's pins digest, the version of the pins ref (rule 418), moves, and every write
  of the pins answers that version. It reads only what the schema of `pins.json` allows, and of that not two views of
  one name or two views of one page with one query, which the schema cannot say, and refuses anything else as a whole, a
  tree with anything but `pins.json` as a plain file among it, in the words `pins.UNREADABLE_WORDS`, repairing nothing;
  a name that is no project stays until it is unpinned, and a star on a name the listing lacks until its star is taken
  away. The pins stop nothing else: the routes of pins, views and stars refuse such a ref, but `GET /api/feed` answers
  its refusal as `pinsProblem` with no pins, the watch gives it the digest `pins.UNREADABLE`, and Projects and a
  project's page draw without the pins; a replay holds an entry of the pins back on such a ref, in those words, so that
  nothing overwrites it. An entry of the pins shows, as a change of `main` does, its words (`pins.words_of`): its
  subject and, for a pin of a view, the view's page and query, which `GET /api/held`, `coduck held list` and the page
  give, so that the writer of a held one can tell what it asked for. A `pins.json` in the state folder, left by a
  version before 1.5.0, is read by the migration's step alone, and only while nothing but the migration wrote the pins
  (rule 417).

## Attached files

- A file attached to a thing is a plain file on `main` at `assets/FOLDER/NAME/FILE`, or, for a review named by its
  branch, at `assets/branches/`, the path of its ref after `refs/coduck/branches/` and FILE, whose address encodes
  each segment (rule 347), which its path alone ties to its thing, of 1 to 5,242,880 bytes; the state repository stays
  in format 1. The upload, `POST
  /api/FOLDER/NAME/assets`, is known by `respond` before its body is read: one without `Content-Length` is refused
  with 411 and one above the limit with 413 at once, its body then taken off the connection in pieces, never held
  whole. The download, `GET /assets/FOLDER/NAME/FILE`, serves only the plain file at exactly that path of `main`,
  refuses a segment that is empty, `.` or `..`, or holds a slash or a control character once decoded, follows no
  link, never guesses a type, serves the four image types of `assets.IMAGES` alone as images and every other file,
  an SVG among them, to download, and carries `assets.GUARDS` on every answer. An attach is no commit on a review's
  ref and no news for `wait`.
- The address of a file attached is read in two places, `assets.served` behind the download and `assetOf` in the
  page's `core.js`, and the suffixes shown as pictures are kept twice, `assets.IMAGES` and `IMAGE_SUFFIXES` in
  `core.js`: change them together. `tests/test_page_assets_more.py` holds the two to every row of the tables of
  `tests/assetcases.py`. A review named by its branch has its files under `assets/branches/` at the path of its ref,
  whose name both read as `names.name_of` reads the ref, `branchNamed` and `isBranch` in `core.js`;
  `tests/test_page_names_more.py` holds the two to every ref of `tests/namecases.py`. The address is split at its
  slashes before each segment is decoded, as the server decodes it, and its query and fragment are not read, since
  the server reads neither. A text of the state repository is
  rendered with the env field `assets`, and a thing's text and its comments with `things` and the thing's file,
  from whose folder a relative path resolves; a Markdown file of a branch, the linked view and the editor of a file
  of the branch get neither.

## The log of actions and recovery

- The log of actions, `actions.log` in the state folder, is a write ahead log (rules 380 to 385), and
  `src/coduck/actions.py` alone reads or writes it. Every write of the server and of every command is an entry there
  first, appended and made durable (an `fsync` of the file, and of the folder where the file is new) before any ref it
  names moves, under the one write lock, an `fcntl` lock on `write.lock` beside it, which every write, every write of
  the drafts, of the registry and of the pins, the pusher's acceptance, a replay and recovery take (`actions.locked()`,
  taken once by a thread however often it nests); the write then moves its refs, through `git.update_ref` or
  `git.transaction` alone, and writes the mark `applied`. Each record is one line: the length of its payload in hex, its
  SHA-256, and the payload, JSON that names its kind and the log's format, 1; the first record is the header, which
  names the state repository by the first commit of its `main`. Recovery runs first for every holder of the lock: it
  cuts a torn tail, a last record with no newline, and finishes a step whose last record is not the mark, building its
  refs again from their copies and the log (`actions.APPLY`, which `state.py`, `review.py`, `comments.py` and `pins.py`
  fill as they load, makes a part's commit on a parent, the same commit from the same entry and parent). A whole record
  that cannot be read, or a log of another state repository or another format, stops every record being written, with
  words that name the file and the record, and reads go on; nothing after it is ever dropped. The local ref of anything
  is its copy under `refs/fetched/`, what the remote took, with the parts pending on it applied in the log's order (rule
  383); an entry leaves the log once the remote is seen to hold a commit with its action id, or, where no remote is set,
  once its mark is written. A ref with a commit no entry made between its copy and its tip is never built again, and
  `coduck state problems` names it. The records of one step are one unit (rule 384 (a)): the records one call of
  `actions.written` appends go into the file as one frame, a record `step` that holds them, which the reader reads back
  as the records it holds, so that a stop inside the append leaves a torn tail; a log of the older form, a step's
  records each in a frame of its own, is read as it stands, every whole record a record of the step, since recovery
  finishes a step from any part of it. An acceptance is one record `accepted` that names every part it accepts, read
  from the whole chain between the copy and the commit the remote took; it sets the copy and `refs/incoming/` of each
  ref in one transaction, and so does recovery after a stopped acceptance, which also accepts every pending entry that
  commit holds, so the ref reads as the remote's either way; a copy is put only at a commit the state repository holds,
  and moves only forward (e). What the remote is seen to hold, `refs/incoming/`, a fetch moves outside every lock, so no
  step under the lock fails because a fetch moved it: an acceptance and recovery move it on to the commit the remote
  took only where that comes after it, never back past what a fetch brought, each move on the condition of the tip just
  read, and the transaction is made again on what a fetch moved meanwhile (`actions.forwarded`); the migration empties
  it by deletes that name no tip. Git moves the refs of a transaction one by one in the order given, and a reader with
  no lock, as `coduck state problems` and a request of the server, lists the copies before `refs/incoming/` in one
  `for-each-ref`, so that transaction moves `refs/incoming/` before the copies: no reader finds a copy ahead of what the
  remote is seen to hold, which names the ref rewritten by hand at the remote. A mark that cannot be appended refuses
  nothing: the write stands, and the next holder's recovery writes it (b). Once a step's records may be in the file, as
  after a rename of the log or an fsync
  that failed, a failure cuts them back out, durable, and refuses the write; where the cut fails too, the process says
  that the log may hold a write it refused and writes or recovers no more there (`actions.POISONED`, (c)); so does a
  holder whose withdrawal of its unmarked entry fails, in the place of its own refusal. A ref is durable before its mark
  (f): `git.settled` makes durable the folder of each loose ref git moved and every folder git made on its way to it,
  and a folder whose fsync fails fails the step with `git.NotDurable`, which no compare and swap retries, its entry left
  for recovery, which makes durable before it marks the folders of every ref its step moved, the copies and
  `refs/incoming/` among them. A replay moves no ref whose rebuilt tip is the tip it has, puts no copy at a commit that
  is no descendant of it, and checks before its record that every ref it judged is its incoming tip with the parts that
  landed applied (g); it builds again in the same step every ref with parts pending, also one whose incoming tip did not
  move or that the remote lacks, on its copy, so that a part that reads another ref, as a comment's anchor reads `main`,
  reads it as the replay built it (rule 389). Its record names the refs it judged, by their copies, and the other refs
  it built again (`others`), and recovery of a stopped replay finishes it as it would have ended: every ref it judged
  built on the copy its record names and every other one built again on its copy with every part pending on it, also a
  ref no live part is on any more, as one whose head of the server's it dropped, and one whose commits carry their ids
  already, as a comment whose anchor reads the text of `main` that the replay merged. Taking in (`actions.take_in`, rule
  387) is a step of its own: one record `taken`, durable, that names the incoming tip it puts each copy and each local
  ref at and the pending parts that tip carries, which it accepts, then one transaction, then the mark; it takes in only
  a ref whose incoming tip descends from its copy and from its local tip, or that is new here, and whose incoming chain
  carries every part pending on it, and the first taking in of a state repository with no log, as a join's, writes the
  log, whose header names the first commit of the incoming `main`. An entry nobody asked for, the head the server
  records (rule 354), carries `actions.UNASKED`, and a replay or recovery where it does not land drops it, in the record
  `replayed`'s `dropped` or a record `dropped`, rather than hold it back. The log is rewritten only by
  `actions.log.new`, `fsync`, a rename and an `fsync` of the folder, between two steps and never inside one (d): once it
  holds no live entry, by the next append, and past 1,000 records only where it holds more dead records than live ones;
  one whose header names another state repository is written anew so while it holds nothing to apply, and otherwise
  stops every write. Every command and the server read the log as they start, with no lock, and take the lock for
  recovery only where it ends in a torn tail or a step with no mark. An entry that does not land on what the remote
  holds is held back, with what its refusal carried beyond its words (a refusal's `shows`, else its `conflict`, git's
  merged text, which `GET /api/held` gives as `shows.conflict`), listed by `GET /api/held` and `coduck held list`, with
  the watch's digest `held`, tried again (`retried`) or dropped (`dropped`) by the user alone; a held Post all goes back
  to drafts by a record `back` first (`actions.back`), then its drafts, then its drop, a stop between them finished by
  recovery through `actions.RESTORE`. Recovery runs `actions.FINISHED` of each entry of the step it finishes, after its
  refs moved and before its mark, as the drafts a Post all consumed taken out. Every entry is made by `actions.entry`,
  its time the committer date of git's environment where it is set, read as git reads it, a form the reader does not
  know asked of git (`git.committer_seconds`) and one git refuses refused, else the clock (rule 358). A write whose
  compare and swap met a move by hand withdraws its entry (`actions.withdrawn`) and appends a new one in the same hold.

## Git as the record: the server's memory, the signal, the catalog and `coduck watch`

- Git is the only record of the state; the log of actions holds only what the remote has not taken yet. The server keeps
  no database, queue or change feed; the page and `coduck review wait` read the review refs, the `wait` of issues and
  projects reads the comments refs, `coduck watch` reads `main`, the comments refs of issues and the review refs that
  moved, and the page polls the server's watch twice a second while its tab is shown and every three seconds while it is
  hidden, which answers the signal of a change and the digests of `main`, the comments refs, the review refs, the pins
  ref, the remote and the held actions, to know when a page must read again; the page reads the version of the review it
  shows and the listing's version when the signal moved, and every three seconds while its tab is shown, for a branch
  moved in a clone, which moves no signal. The only state the server keeps outside git is the reviewer's drafts, keyed
  by a review's opening version, the registry of clones, the key that guards runs, and the folders of runs while they
  go, under `~/.local/state/coduck/` (`CODUCK_STATE_HOME`, the key `folder` of `[state]` in `config.toml` and
  `XDG_STATE_HOME` move it, in that order), beside `write.lock`, which holds nothing, the log of
  actions, `repos`, the list of registered repos of the versions before 1.0.0, which nothing writes and only the
  migration reads, and `changed`, the signal of a change, which is no record. That folder is the machine's
  (`common.state_dir`): the key, the folders of runs, `repos`, the folder of the GitHub sync, `gh-sync/` (rule 675),
  and `current`, one line that names the current state repository, `default` where there is none, are its own and of
  no state repository, and every other file is of a state repository: of `default` in
  the folder itself, so that nothing of before moves, and of every other in `repositories/NAME/`
  (`common.repository_dir`, rules 405 to 407), from which every path of a state repository is taken, so that the log,
  the lock, the signal, the drafts, the registry and the letter of one are never read for another. Every command and the
  server read `current` once as they start (`common.chosen`, which `cli.main` enters) and work on that one alone, a
  server for its life, whatever `coduck state switch` writes meanwhile, and they find the state folder then, once
  (`common.state_place`), whatever the config file says meanwhile; `state backup DIR NAME` works on NAME, and
  leaves in DIR of the files of a state repository's folder only those NAME holds, taking out the `pins.json` a backup
  of a version before 1.5.0 copied, so that DIR holds one state repository of one moment whatever an earlier backup
  wrote there, and a join that builds a folder before it renames it into place points every path at it
  (`common.located`). A `current` that names no state repository here refuses what needs one, and `state switch` mends
  it. A run lives in the server's memory: nothing of it is written to git, its folder is removed when it ends, and what
  the server remembers of finished runs (the last twenty, for the page to read) is gone when the server stops. So is the
  outcome of the last push to the remote, which a new server learns again with its first push. The browser keeps the
  key, the authors whose code the reader agreed to run, the reader's private results, whether the editors
  show their preview (Preview, as `coduck.preview`) and the files the reader marked viewed, in local storage as
  `coduck.viewed.OPENING`, none of which the server stores.
- The signal of a change, rule 422, is a hint and never a record: `changed` in the state folder, one line of 16 hex
  digits drawn at random, which `common.signal` writes anew in place, with no `fsync`, once a ref of the state
  repository, the drafts or the registry moved: by every holder of the write lock that wrote, as it releases
  it, after the mark of the log of actions (`actions.locked`), which every write of a ref holds, and also in
  `review.swapped`, in `review.save_drafts` and in `clones.save`; `coduck state migrate` and the first commit
  of `state.make` move refs and write none, and the fallbacks find them. It never fails the write it follows: one that
  cannot be written is left as it is. `common.signalled` reads it, None where it cannot, and a reader only compares it
  with the value it read before. Each reader reads it before what it guards, so that a write it misses moved its ref
  after that was read, and has a fallback for a ref moved by hand, which moves no signal (rule 423): the server's watch
  (`server.Watch`) answers from memory for `server.FALLBACK` seconds at most, while two keys hold: the signal, and
  `remote.Pusher.stamp`, what the remote's digest is made of, read with no git (the stat of the state repository's
  configuration, the URL, the last outcomes of a push and of a fetch and the problems the pusher holds, and the stamp of
  the log of actions, whose counts the digest gives), since a setting of the remote and the end of a push or a fetch
  change that digest and move no signal, and a signal for them would wake every `wait` a second time after each write.
  `remote.Pusher.digest` answers the digest with the stamp it was made from, in one step under the pusher's lock, so
  that its own read of the configuration costs no second read of git. The memory holds only what costs a git start, the
  versions and digests read from refs; what is read from a file of the state folder with no git, as the digest of the
  entries held back, is read at every poll and never kept, so that a file written by hand, which moves no signal,
  shows at once. `wait` reads
  it every `cli.LOOK_SECONDS` and asks git again every `cli.POLL_SECONDS`, and once more at its time limit where it
  slept since it last asked, so that news the signal did not tell of is never answered as none; `coduck watch` reads it
  every `watch.PAUSE` and looks at the refs every `watch.FALLBACK`; the pusher reads it every `remote.LOOK` and looks
  every `SOON` seconds. Every write route of a review, the drafts, `main`, the comments, the pins, the views and the
  stars, and the upload, answers `signal` beside what it answers, through `server.written` (rule 421); the routes of the
  remote and of runs do not.
- `coduck watch` writes nothing and reads the state repository alone: it lists the refs it watches when the signal of a
  change moved and every three seconds, reads the new commits of those that moved with git (`old..new`), and builds its
  lines from the catalog. Of `main` it reads the commits that changed a file of an issue, a file of a project or an
  attached file (`watch.log_of`), and a commit gives the lines of the issues it changed, then of the projects it
  changed, then of the files it attached, each in the order of names or of paths (rule 595), so that the lines of
  issues and of attached files stand in the order they had before a project had lines; the comments of a project are
  watched by no kind, and a line is known by its commit, kind, name, event and asset together. A commit a replay made
  again keeps its action id, so the watch reads each ref and action id
  once, a commit of an entry that changed nothing not at all, one made by hand as ever, and forgets an id only from the
  look after the one whose read of the log of actions no longer held its entry, the log being read before the refs are
  listed, since only then the refs it holds hold that commit as the remote took it (`watch.Seen`, rule 394). As it
  starts, after what `-s` prints, it counts as read the action id of every commit that a listed ref holds at its
  listed tip and its copy, read then, lacks, whatever the log holds by then, so that a write made before it started is
  told no second time when a replay makes it again, also where the remote took the write made again before the watch
  counted (`Seen.seed`, rule 209); the next look keeps those ids, as ids the log held. It names a
  change's author as `wait` does (`review.poster`) and leaves out the actions of `review.NO_NEWS`, as `wait` does; no
  other reader of those exists. It ends on an interrupt with 130 and on a closed output with 0, and leaves no process
  behind: beside the batch of `cat-file` it reads objects through (`git.Batch`), it runs one git at a time; an interrupt
  ends the git that runs, and the batch ends as every command's does, from `cli.main` and from `atexit`.
- A reader that closed the standard output or the standard error of a command is no failure and ends nothing (rule
  910, `tests/oracle/test_command_line.py`): the command does what it does, says nothing of the reader, and ends
  with the exit status it would have ended with, so that the status says what the command did, never who read it or
  how much it printed. A write that finds its stream closed raises `BrokenPipeError`, and a command that ended there
  would leave undone what it had still to do and lose its own exit status: an upgrade would stop between two steps
  with its service down, and a list of problems longer than a pipe holds would end with 0. So `cli.main` puts a
  `watch.Quiet` in the place of both streams while the command runs: its `write` and its `flush`, and those of the
  bytes under it (`buffer`), take that error, turn the stream to the null device (`watch.silenced`), where what it
  still buffers and every later write are dropped, count as made, and keep that the reader went (`gone`). That is
  the one place where a write to a reader that went is taken: no command catches `BrokenPipeError` for what it
  prints, and one that reaches `cli.carried_out` is of a pipe to another program, which fails as every failure
  does. The interpreter writes what both streams still hold on its way out and, where that fails, says so in words
  of its own and ends with 120; so `cli.main` writes it first (`watch.finished`), however the command ended, a
  usage error and a help among them, and the exit status stays. A silenced stream stands on the null device, which
  the system never calls closed, so `watch.closed` answers by `gone` first, and a command that must end once
  nobody reads its lines asks it: `coduck watch`, which ends with 0 at the line that found the reader gone
  (`watch.told`), and `coduck gh sync watch`, which ends with 1 once its sync run is over (`syncrun.Output`, under
  "The GitHub sync"). No other command ends on it: a server serves, a wait waits, and a program that a command
  passes the terminal to gets the descriptors as they are, the null device once a write of CoDuck's found the
  reader gone. A defect, an exception that no handler takes, is none of this: it ends with its traceback and an
  exit status that is not 0, whichever reader went.
- A question that nobody can read is answered with no (rule 918). A command asks on an output, and once the reader
  of that output went, the user cannot see that a question waits: a command that waited for its answer then would
  wait for a line that nobody knows to type. So an answer is read in one place, `watch.answer`: it writes the
  question out and asks `watch.closed` of the output that holds it, which a write that found the reader gone
  answers, and the system for a reader that went before any write. Where that output is closed there is no answer,
  and no line of standard input is taken for one. `syncrun.Run.agreed` takes that as a no: the sync run writes
  nothing and ends with 3, as after a no at a terminal, and with `-j`, where the question goes to standard error,
  its plan is the document on standard output. `syncsetup.Plain.answer` raises `Unread` for it, at whichever
  question of `coduck gh sync setup`, a question of yes or no or any other, and `Setup.run` ends as after a no to
  its last question: it prints that nothing was set up and nothing was written, saves nothing, makes nothing and
  ends with 0; at the offer of the first sync run, after the yes, it is a no to that run, and setup ends with 0
  with what it made and saved. Only the output that holds the question counts: with `-j` a sync run asks on standard error
  whoever reads standard output. The output is looked at once, as the question is written: where its reader goes
  while the question waits, the command waits on. A new question of a command reads its answer through
  `watch.answer` (`tests/oracle/test_gh_sync_run.py`, `tests/oracle/test_gh_sync_setup.py`,
  `tests/test_watch_more.py`).
- The server holds the catalog of the state repository, with the stamps of its history, for the last commit of
  `main` it read (`issues.current()`, under a lock), with the reviews it knows: their names, summaries and the refs it
  cannot read. It is a cache of a pure function of that commit and of the review refs, not state: it is keyed by the
  state folder, the commit and the digest of the review refs, and the first read after a commit on `main` or a write
  to a review, by anyone, makes the next one from it (`issues.followed`, rule 428): the things of the files the move
  changed read again from the trees of the two commits, their stamps and the attaches from one log of the new
  commits, and the records of the review refs that moved, so that it holds what a catalog read anew holds. A move of
  `main` that is no line of commits each the one parent of the next, as a merge or a move back, or that touches
  anything in a kind's folder but a thing's file, at its end or at any commit on the way, as a file made a folder and
  a file again between two reads, is read anew, since only a whole read can say what it changed.
  What is derived from it when first asked for, as its problems, who names whom and the newest attach of a file to
  each thing along its commit (`attached`), is part of it, and nothing else writes into it. Hang nothing on it that
  those do not decide: the comments refs move no version of `main`, so `issues.commented` reads them with the refs
  of each request and keeps only the stamp of each newest commit it read, by the commit's id, which no write makes
  stale, so that every answer is the one a fresh read gives, a ref moved by hand among them; `issues.said_of` joins
  the two. The projects of an issue through its parents (`boards_of`) are part of it.

## The sync, the remote, instances and their ids

- The id of a product, a project or an issue is made once, in the entry of its create, under the write lock, and no
  replay changes it (rule 404). The instance a state repository started on makes ids of digits alone, and every instance
  that joined it later its letter and a number, `b1`, one more than the highest of exactly that letter
  (`issues.next_id`), so that two instances never make one id (rules 400 and 402). The letter is the file `letter` of
  the state repository's folder, which `common.letter_of` reads: none for digits, a letter from `b` to `z`, or `pending`
  and the instance's id while a join has not taken it, and then nothing is created (rule 403). On `main`,
  `instances/LETTER` names by its id the instance that took each letter; no older version reads it. `coduck state join
  NAME URL` (`remote.join`, rule 408) builds the folder of NAME whole beside its place, the remote fetched and taken in
  and the letter pending, makes it durable and renames it into place, makes NAME current, and takes the letter last
  (rule 401): the first free one, by one commit `make instance LETTER` pushed straight to the remote's `main` outside
  the log and moving no ref here, made again on what came in where `main` moved, and found again by the instance's id
  after a stop. So a second run of the same join finishes one that stopped anywhere, a race lost leaves no ref at a
  commit no entry made, and no letter is held by two instances or by none. Its folder beside the place of NAME is named
  `.join.NAME.PID.` and what `tempfile` draws, and a join of NAME first takes away each such folder whose process runs
  no more, never one of a join at work. A join writes nothing of another state repository of the machine; each of its
  rounds checks what the fetch brought before it takes any of it in, and takes in nothing and takes no letter from a
  remote whose `main` this version does not read or starts at another first commit than the one taken in; it confirms a
  push of its letter by the next fetch, the last round's too; it checks the URL against the origins of the products of
  the current state repository where one can be read, and with none goes on; and it prints a URL, git's words about it
  among them, without the user, password, query and fragment of the URL given or of the one the folder keeps.
- The state repository's remote is an ordinary git remote: the key `remote.origin.url` of its own configuration, which
  `coduck state remote set`, `coduck state remote remove` and the routes of the remote write and take away, changing no
  other key. CoDuck reads no other setting of the remote and owns no credentials: what git's configuration and
  environment hold, credentials, push addresses and rewrites of addresses among them, is the user's, used as it is, and
  git's words are shown as git gave them. A URL is checked for two things alone: one line without white space or control
  characters, and not the origin of a product, by host and path without regard to case (`issues.one_repository`).
  Setting a remote first pushes what there is to the URL within `TEST` seconds, or runs `git ls-remote` while the state
  repository holds nothing to push, and writes the key only when that went through; otherwise it is refused with git's
  words and nothing changes.
- Besides that test, only the server pushes, from the sync, the turn of the pusher's thread in `src/coduck/remote.py`
  (`Pusher.look`, rules 386 to 389, 397 and 398): `git push origin` with `main`, each comments ref, each review ref and
  the pins ref named as `SHA:REF`, never forcing, deleting or sending tags, at a turn that runs once when it starts, at
  once after a write of the server, within `LOOK` seconds of a move of the signal of a change, within `SOON` seconds of
  the turn before and when a fetch is due, one turn at a time; a test of a new setting runs beside it, and two settings
  at once run two tests, which harm nothing since none forces. A turn records first the heads that moved ahead in this
  machine's clones (`review.recorded_heads`, rule 354), with or without a remote; where one is set, it fetches
  (`remote.fetch`, rule 386): `git fetch origin` with the refspecs of `remote.REFSPECS` on its command line, into
  `refs/incoming/` alone, with no setting, tag, `FETCH_HEAD`, prune or maintenance, every `FETCH_SHOWN` seconds while
  the server answered a page within `SHOWN` seconds, every `FETCH_IDLE` seconds otherwise, at once when it starts and on
  Try again (`Pusher.due`, and `Pusher.look` for a start and Try again; the docstrings of `remote.py` and the tests
  of the sync give this pace the number 430, which in this file is that of the registry of clones alone); then,
  under the write lock and with no network, it reads each ref's step, `model.sync_step` of the local tip against
  the incoming tip, takes in and replays (`remote.take_in`, through `actions.take_in` and `actions.replay`), and
  outside both locks pushes every ref whose step is to push, all in one push, every ref at a start, Try again or a
  new setting. Each ref of a push ends by git's porcelain words (`remote.outcome_of`): taken, recorded accepted;
  refused because the remote moved, which fetches and replays at once, at most `common.ATTEMPTS` rounds in one
  turn, after which the next turn, `SOON` seconds later, fetches and goes on (rule 397); refused by the remote's
  own rule, said with git's words and pushed again only after the next change of any local ref, written here or
  taken in (a taking in or a replay that moves a ref clears every ref's outcome, `remote.take_in`), Try again, a new
  setting or a start; a push that fails as a whole, pushed again also after the next fetch that reaches the remote. A
  fetch that cannot reach the remote ends no turn: the push says for itself whether the remote is there. A turn that
  cannot run, where the state repository is in another format or the log stops every write, says why and waits `SOON`
  seconds for the next, never a fetch that came due meanwhile; a clone git cannot read costs the heads of its own
  reviews alone, and the server's log says each such failure once (`Pusher.say`). The words of a failed fetch or push
  reach the view, the page, a command and the log without the user, password, query and fragment of any URL in them
  (`remote.unsecret`). The pusher's thread takes every path of a state repository from the folder of the one its server
  started on (`common.located`) until it has ended, also once the server's own hold of it ended before a turn did. A
  turn with nothing to take in or replay reads the steps without the write lock, and the write lock is never held across
  the network. A ref a hand rewrote at the remote, one that holds a commit no entry made while the remote moved on, and
  one a hand took away here that has a copy, is never taken in, since the sync undoes no move of a hand, and the view
  and `coduck state problems` name it (`actions.remote_problems`). The view, `GET /api/remote`, gives the URL, the last
  push and the last fetch with how long each took, `pending`, true while a push goes or is about to start, the counts of
  the log, and those problems. Besides the sync, two commands fetch and no other: `coduck state migrate` fetches into
  `refs/incoming/` before the step to format 9, takes in what the remote holds further by `actions.take_in`, with no
  replay and no push, and compares what is left (rule 361), and `coduck state join` fetches the remote it joins. The
  pusher reads the configuration and decides to start a turn under its lock, so that no turn starts for a remote taken
  away meanwhile. A fetch or a push is stopped with its process group after `TIMEOUT`, when the server ends and when the
  server sets the remote anew, and a test of a new setting after `TEST` and when the server ends; nothing of their
  groups is left running once they have ended, and no wait on their processes is without a bound. `SOON`, `LOOK`,
  `TIMEOUT`, `TEST`, `FETCH_SHOWN`, `FETCH_IDLE` and `SHOWN` are read from the module each time they are used and copied
  nowhere while it loads, as a default argument would copy them, and `remote.py` imports neither `server.py` nor
  `cli.py`: the tests set them on the module before a server starts.
- Never configure a fetch that writes into `refs/coduck/` of the state repository: with pruning on it deletes every
  review and comments ref the remote lacks. CoDuck itself never fetches into it. The migration's fetch from a
  clone's path stores no ref and turns pruning off by its option, since a user's `fetch.prune` would apply; its
  fetch of the state repository's remote (`git.fetch_refs`) names its refspecs on the command line, into
  `refs/incoming/`, with the same options and with git's option that sets aside every refspec of the
  configuration.

## Formats and migration

- The state repository has a format, the number in its file `format`, 1 today. A CoDuck that finds another number,
  or none, reads and writes nothing there. A change to what a valid state repository is makes a new format, with a
  step in `src/coduck/migrations.py`.
- A review's stored form has a format, the `format` of `review.json`, 9 today. Any change to what a valid stored
  review is makes a new format, with a step in `src/coduck/migrations.py` and the schemas of the new format under
  `src/coduck/schema/<format>/`. Readers know the current format only and hold no fallback for an older one: a review
  ref of the state repository in another format is no review this version reads, and is refused with its reason,
  listed with its refusal and named by `coduck state problems`, while every other review reads as ever.
- Formats 1 to 7 were kept in the clone of each review's branch, as `refs/coduck/N`. `coduck state migrate` brings them
  into the state repository in this order, and in no other: it brings each clone's reviews to format 7 in place;
  plans, by reading alone, every refusal before anything is written; builds the objects; writes the state
  repository in one `git.transaction`, every review ref and the chain on `main` of its projects and issues, made
  again when `main` or a review ref moved meanwhile; checks what it wrote, and touches no clone when anything does
  not hold; and last deletes the clones' refs, one transaction per clone, each delete on the condition that the ref
  still holds the commit it copied. Moving in never pushes, and never fetches from a remote: its one fetch takes
  objects from a clone's path, stores no ref and turns pruning off (rule 123). Only the epic files that a review's
  branch adds, against its merge base, become issues. Then, unless anything was refused, `migrations.in_store` takes
  the step to format 9 inside the state repository (rule 361): it plans by reading alone every review of format 8
  and every comments ref of format 1 or 2, which it brings to format 3 by a commit that changes `comments.json`
  alone (rule 600), and with none writes nothing; where a remote is set, it fetches the remote's
  refs into `refs/incoming/`, emptied first; takes in, as a turn of the sync does, what the remote holds further
  (`migrations.taken_in`): each ref this state repository holds whose step, by `remote.steps_of`, is to take in,
  `main` and every other ref of the sync beside those it would rewrite, set with its copy to the remote's commit by
  `actions.take_in` under the write lock, the one implementation of a taking in, so that a machine which migrates
  after another machine of its remote did holds what that one pushed, one commit further on each ref and in the
  newer format; a ref new at the remote it leaves to the server's first turn, with no copy, so that the pins file is
  read as before while this state repository has no pins ref; it replays nothing there,
  since a replay would apply this version's appliers to a ref of an older format, and pushes nothing; it says what
  it took in one line, `took main, 1 review and 83 refs of comments in from the remote of the state repository`,
  the pins named last, and no line where no ref moved, and plans again; it refuses, rewriting nothing, while the
  remote still holds one of the refs it would rewrite at another commit, in the words of how the two stand
  (`migrations.DIFFERS`): this state repository holds commits the remote lacks, which the server of the version that
  wrote them pushes, each holds commits the other lacks, or the remote holds commits that could not be taken in; and
  it keeps the remote's commits under `refs/fetched/`; it builds one
  commit `migrate by coduck` on each ref, a function of the state repository, so that two copies of one state
  make the same commits (author and committer `coduck`, both dates its parent's, its action id made of its parent's
  id, no `Coduck` trailer, and a span taken from the record or the trailers, never from a clone); the one fact it may
  read in a clone is the URL of the remote a base under `refs/remotes/R/` names, `found.url` where R is
  `found.remote`, else the remote R of the record's clone where that clone is on this machine, else none, the base
  then read as a local branch and named in the output for `coduck review set base` to mend; it puts the clone
  of each record into this machine's registry; it writes every ref in one transaction, each on the condition of the
  commit the plan read; and it checks what it wrote. It rewrites nothing of a history and never pushes. Run again,
  it does what is left. Last, unless it refused anything, it brings the pins file in (`pinned`, rule 417), only
  while nothing but the migration wrote the pins, the pins ref absent or each of its commits by `MIGRATOR`, which
  `pins_by_migration` reads in one `git.authored`: where `pins.json` beside the state repository can be read, one
  entry of the log for each pinned project, pinned view and star, in the file's order, each made by `pins.write` as
  a pin of the page is, so a run after one that stopped goes on where it stopped; an item its landing rule refuses is
  named in a line of its own and the rest go on, while a broken log stops them all; a file this version cannot read
  it names in its lines. Once a person wrote the pins, here or on another instance, a run reads no pins file and
  says so where one is there, so an upgrade brings back nothing unpinned since. The file stays as it was, and
  nothing but this step reads it.
- Through format 5 CoDuck was named redline: a review was the ref `refs/redline/<number>`, its commits named the
  version in the trailer `Redline`, and the state folder was `~/.local/state/redline/`. A review still under that
  ref is in an older format; only a migration reads it, and moves it. The old name stands in `migrations.py` (the
  former ref and state folder), in the help of `state migrate` in `cli.py`, in `tests/gitfixtures.py`, in the schemas of
  formats 1 to 5, and where `docs/reference.md` and `deploy/install.md` tell how to move. A test names those files and
  counts the lines in the code.
- Reviews written by older versions are migrated, not read differently. What an older version wrote and the
  current format still allows stays as it is: the states `merged` and `closed`, events without a `role`, edits
  without a `change` field, drafts without a time, the event `project`. A migration adds a commit; it rewrites
  nothing in a thread's log or in the ref's history, and the move into the state repository copies the chain whole,
  so its opening commit, by which the drafts and the page's marks of what was seen are kept, stays. The step to
  format 3 turned the note of a done review into a note. The step to format 6 moved the refs: the commit of each
  review, then one transaction for all the reviews of a repo that creates each ref under the new name and deletes
  the old one. A commit written before it keeps its `Redline` trailer, which nothing reads: no version trailer is
  read back.

## Git

- The batch of a repository (`git.Batch`, rule 426) is given an object's full id, with a path after a colon or none, and
  never a ref's name, which a git of its own reads, so that no reader sees a ref the batch holds an old copy of. It
  answers for the repository as it is: it is ended and started anew when its folder was replaced or a pack it may have
  opened is gone, as after a gc that pruned, since git keeps a pack it opened, while a pack added restarts nothing; a
  request waits on it `git.READ_SECONDS` at most, by `git.CLOCK`, taken as the module loads, and then fails as a git
  that timed out (`Stopped`); and a batch retired by the cap of `git.LIVE` starts no more, its reader asking `git.batch`
  anew. It reads git's answers `missing`, `ambiguous` and `submodule` as no object, the last being what git 2.51 and
  later say of a submodule entry whose commit the repository lacks, and takes any other answer it cannot read for a
  batch that died. A command's batches end when it ends, refused or failed, from `cli.main` and from `atexit`, and the
  server's when it stops; ending them never waits on a stalled one, which is killed after `GRACE`. A new reader of
  objects, trees and blobs reads through `read_objects`, `object_ids` or the readers built on them, and a write writes
  its blobs in one `hash_blobs` and its trees in one `built_tree`, so that a commit costs four starts (rule 427).
  Neither needs the system's temporary folder: the batch keeps no file, its git's words coming through a pipe, and the
  files of a write's blobs stand in a folder of CoDuck's own in the git directory they are written to, removed after,
  also when the write fails.
- Within an operation (`git.operation`, which `cli.main` enters for every command and `server.py` for every request) the
  refs under `git.KNOWN` are listed once and followed by the operation's own writes through `update_ref` and
  `transaction`; a write that fails forgets them, so that a compare and swap reads them again, and so does the write
  lock when it is taken where any CoDuck process wrote since they were listed (`git.forget_written`), which it knows
  with no git from the stat of the log of actions, taken just before the refs were listed (`git.STAMP`,
  `actions.stamp`): every write appends to the log, a holder that moved a ref with no record sets the log's times as it
  releases the lock, and a ref moved by hand fails the compare and swap, which forgets. git and gh run as the user typed
  them forget the refs and the configuration of every repository (`git.forget_all`), since they may have changed any of
  them. A write that must see what another process wrote meanwhile reads its refs with `git.read_anew`, as
  `comments.write` reads main and the comments ref at each try. A command that reads again and again, as `server run`,
  `review wait`, `watch` and the `wait` of issues and projects do, or that reads refs again to check what it wrote, as
  `state migrate` does, is no one operation (`loop` of its row in `cli.COMMANDS`); a new one of those kinds is marked
  so there. A review's
  clone is found when it is first asked for (`review.Found`), so that what needs no code reads no clone.
- Build a state tree with `git.tree_with`, never `write_tree`, which writes every file with one mode and would turn
  a link or a submodule that a hand commit added into a plain file. `tree_with` writes a path at any depth, keeps
  every other entry, and refuses, writing nothing, a folder on the way that is no folder and a path that holds
  anything but a plain file.

## Settings, screen names and addresses

- CoDuck's settings are the git configuration keys `coduck.webuser`, `coduck.cliuser`, `coduck.runseconds`,
  `coduck.runmemory`, `coduck.rundisk` and `coduck.skillpath`, which may repeat and which `coduck upgrade` alone
  reads, with git's `user.name` for the reviewer's name where `coduck.webuser` is not set. They are read in one place,
  `common.settings`: the git configuration of the state repository, with git's own
  layers (its own configuration, the user's, the machine's, and git's environment over all of them), never the
  configuration of a clone or of the folder a command runs in, by the server, the commands and the runs alike. Within
  one operation, a command or one request of the server, git reads that configuration once, so that a change of any
  of its layers reaches the next command and the next request (rule 425). Its one environment variable,
  `CODUCK_STATE_HOME`, and its config file, `config.toml`, are no settings: they say where the state folder is and
  nothing that is written into the data, and are read in one place, `common.state_place`. The remote of the state
  repository is git's own key `remote.origin.url`, in the state repository's own configuration alone.
- Addresses are compared in one place: `issues.origin_key` reads an address of a host as its host and path, without
  regard to case and without the scheme, a user, a password, a port, the query and the fragment of a URL with a
  scheme, the slashes at either end and a closing `.git`, so that an address and what `issues.without_secrets` keeps
  of it compare as one, and a local path as the repository it resolves to, and `issues.one_repository` compares two.
  Finding a review's
  product from its clone's remotes (`issues.products_for`) and refusing a remote that is a product's origin both
  call it, so the two can never disagree. The registry of clones takes precedence over the remotes: where it names a
  product for a clone, the remotes are not read. An origin or a URL that CoDuck copies into a review's record is stored
  without its credentials (`issues.without_secrets`), since the record is pushed; so is the URL a product that
  `coduck clone` makes takes its origin and its title from, and every URL a message of `coduck clone` names, its
  query and its fragment left out with them, where a token can sit.
- The repository the page names for a review's branch (`review.branch_repository`) comes from the record first, its
  `remote.url`, its `origin` and its `found.url`, and only where the record names none of them from the clone's
  configuration, the remote of the branch's upstream whatever branch it tracks there (`review.upstream_remote`, where
  the ready signal's `upstream_of` takes only a branch of the same name) and then its remote `origin`, else the
  clone's folder. That configuration is read once in the operation, so the view of such a review starts at most
  one more git than a review whose record names an address, and it keeps nothing between requests. A URL of the
  clone is given without its credentials; those of the record were stored so.
- The forges whose addresses CoDuck reads and makes, github.com alone, are one table kept twice, each a literal in the
  code, `links.FORGES` and `FORGES` in the page's `core.js`: a host and four templates, of a file, an issue, a pull
  request and the repository a remote names, each variable in braces a whole path segment and `{rest}`, the ref and the
  path, last of the file template. No reader or builder of these addresses names a host of its own, but the integration
  with gh (`gh.py`), which speaks to GitHub alone and holds GitHub's own shapes; the page imports no file and asks no
  route for the table, so that it loads in every browser and no table that cannot be read stops the command or the page.
  `tests/test_forges_more.py` holds the two tables equal, checks every forge with `links.broken` rather than at import,
  and reads the addresses of an invented second forge on both sides alike; change the two tables together. A repository
  named without a host, as in `owner/repo#N` and an issue's pull requests, is on the first forge, `links.default_forge`
  and `defaultForge`. The refusals that name the hosts and the shape are built from the table, and say what they said
  before it only while it has one entry.
- An address of a file on a forge is read in two places, `links.github_file` and `githubFile` in the page's
  `core.js`, by the file templates of the table. Its path is split at its slashes before each segment is decoded, so
  that `%2F` stays inside its segment, and which leading segments are the ref is the clone's to say, the longest ref it
  holds winning. A repository is known only through the remotes of the clones of the registry, read as their
  configuration holds them at each read; nothing caches them, and a remote that is a path of this machine names no
  repository there.
- Every command reads the screen names, and the server and the runs every setting, through `common.settings`,
  never in the clone or the folder they run in; the commands of the state repository that write nothing leave `-n`
  unread. Whether a command reads the screen names at all, and so refuses to run while they are equal, is `names` of
  its row in `cli.COMMANDS`: `docs/reference.md` and `deploy/install.md` name the commands that read none, and
  `tests/test_command_line_more.py` holds both lists and the commands themselves to the rows.

## The filter language

- A filter is one line of text that says which things of a kind a list shows, as `label:core no:twin is:open`, and
  `filters.py` is the one place that reads one (rule 958). The module is pure, as `model.py` is: it runs no git and
  reads no file, no clock and no setting, and of CoDuck's modules it imports `common` alone, of which it names
  `Malformed` and `CONTROL` and nothing else. So every reader of a filter that comes after it, a command, the
  server, or a backend that answers a filter with a query, starts from its tree, and the module holds nothing that
  only one of them could use. The one table of attributes in the package is that of an issue, in `issues.py` (rule
  966), and a filter is read in two places, both through `issues.issue_filter`: by `coduck issue list -q` (rule
  968) and by the route `GET /api/matching/issues` (rule 972), through which the search field of Issues asks (rule
  973), and with it the field of the inbox and Home, for its pinned views of Issues (rule 974). The page holds no
  parser and no rule of the language.
  `filters.parsed` makes a tree of a text by the grammar that `docs/filters.md` gives line for line, and knows no
  attribute. Terms side by side are "and", `OR` joins what "and" made, and a minus directly before a term,
  or `NOT` before it, negates that one term: the negation binds first, then "and", then `OR`. `AND`, `OR` and `NOT`
  are words of the language only in capitals. A bare term that starts with a letter and holds a colon is a
  condition, and what stands before its first colon must be a name, a lowercase letter and then lowercase letters,
  digits, hyphens and dots, so that `Label:core` and `blocked_by:1` are refused and never searched for as words;
  any other bare term is a word, colons and all. `filters._names` is that one test of what is a condition, which
  the parse and the writer share. A condition goes on right after its colon: such a term whose one colon is its
  last character, with a blank after it, is refused at that colon before its name is looked at, whatever stands
  before the colon, so that `Fix: the bar`, `fix: the bar`, `label: core` and `no: label` are one refusal; at the
  end of the text, where a value is on its way, and where the term goes on after its colon, the refusals are
  those of the name and of what is missing. No text is taken for it that was refused, and none refused that was
  taken. A comma has its meaning after the colon of a condition alone: anywhere else it is
  a character of a word, so that a title with a comma is searched for as it is written, `fix, the bar` being three
  words, and `fold,x:y` is a condition whose name is none. `has:NAME` and `no:NAME` take one name, without quotes.
  After the colon of any other name stand values with commas between, or one of `>=`, `<=`, `>` and `<` with one
  value, or two values with `..` between, and nothing else: a bare value neither starts with `<` or `>` nor holds
  two dots in a row, a comma has a value on each side of it, and three dots in a row are refused, since `a...b`
  reads in two ways. Two terms stand apart by a blank: only a parenthesis that opens and a minus stand directly
  before what follows them, and only a parenthesis that closes directly after what it follows. A term is negated
  once. In quotes `\"` is a quote and `\\` a backslash, and a backslash before anything else is refused. A quote
  is a character there alone: one that is never closed, one that opens in the middle of a word and text that goes
  on right after a closing quote are refused, as `Say "hello`, `5" screen` and `"Say "hello" on start"`. Where a
  text could be read in two ways the parse refuses it, on purpose: what is refused today can be given a meaning
  later, and what is read today cannot be given another. The limits are `filters.LENGTH`, 1000 characters,
  `filters.DEPTH`, parentheses 8 deep, and one line: a line feed or a carriage return is refused wherever it
  stands, before the length is looked at, and so is every other character of `common.CONTROL` but the tab, in
  quotes too, since no name, label or title of CoDuck holds one and a later backend may not take one as a value of
  a query. The tab is a blank, and so is every white space that is no control character. An empty filter is the
  `and` of no node and keeps all.
- A tree is one of four kinds of node (rule 959): `And` and `Or` of two nodes or more, `Not` of one node, and a
  `Condition` of an attribute, an operator and its values. The operators are `=`, which is true of one of its
  values and holds one or more; `has`, which holds none; `holds`, the search of the text, with one value on the
  attribute `text`, which no filter names; and `<`, `<=`, `>` and `>=`, with one value. Nothing of the text has a
  node of its own: `no:x` is `Not` of `has`, `a..b` is the `And` of `>=` and `<=`, a word is a condition on `text`,
  and `is:open` a condition on `is`. The `And` of no node is the whole tree of an empty filter and no part of
  another tree. The nodes refuse what is none of this as they are made, with a `filters.Invalid` at the place 0, so
  that every tree there is has a text: for the same reason `has` and `no` name no attribute in a tree, and a value
  is not empty and holds no control character but the tab. `filters.all_of` and `filters.any_of` join any number of
  nodes and give the node itself for one, which is how code makes a tree of a list. The JSON form is
  `{"and": [...]}`, `{"or": [...]}`, `{"not": {...}}` and `{"attribute", "op", "values"}`, without `values` where
  the operator is `has`: `as_json` writes it and `tree_of` reads it and refuses anything else, a key too many among
  it. The limits of a filter hold for a tree as for a text: `tree_of` refuses a tree whose text would be longer
  than `LENGTH` or hold parentheses deeper than `DEPTH`, as no tree, with the place 0, and so does the check of
  every tree (rule 961), one that code joined of the trees of two texts among them, so that a tree that was read or
  checked has a text that the parse reads back. `tree_of` reads no JSON nested deeper than `filters.NESTED`, 29,
  the deepest that the nodes of a filter stand: an `Or`, an `And` and a `Not` stand inside each other with no
  parenthesis, each parenthesis lets three more, and a range or a `no:` under the last `Not` is two; so no JSON
  value makes it fail in another way than with a `filters.Invalid`. The nodes themselves do not look at the limits
  as code makes them. A condition read from a text knows where the text names its attribute and where each of its
  values starts (`at`, `places`), for the words of the check; the places are no part of the tree, so two trees are
  equal whatever their places, and the JSON form holds none.
- `filters.written` writes a tree back as text in one form (rule 960): one blank between the terms of an `And`,
  ` OR ` between those of an `Or`, a minus for `Not` and `no:` for `Not` of `has`, `a..b` for the `And` of `>=` and
  `<=` on one attribute, in that order, parentheses only where the tree has an `And` in an `And`, an `Or` in an
  `Or` or an `And`, or more than one term under a `Not`, and quotes only around what the parse would read
  otherwise: a blank, a parenthesis or a quote; a word that starts with a minus, is one of `AND`, `OR` and `NOT`,
  or starts with a letter and holds a colon; a value that holds a comma, starts with `<` or `>` or holds two dots
  in a row; the first value of a range that ends with a dot and the last that starts with one, which would make
  three dots in a row; and a value that starts with `=` after `<` or `>`. The parse reads that text back as the
  same tree, for every tree whose text keeps the limits, and the text of a tree that was parsed is never longer and
  never deeper than the text it was parsed from, so text, tree, text and tree again agree for every filter that
  parses. That last half is why the parse refuses two terms with no blank between and a lone backslash in quotes:
  each would be written back longer than it was read. The parse and the writer are two halves of one rule: change
  them together, with a case, and `tests/oracle/test_filters.py` holds them to each other on texts and trees made
  from the pieces of the language.
- The attributes are no part of the language. A `filters.Table` names, for one kind of thing, each attribute with
  its type (rule 961): `CHOICE`, one value of a fixed list, as a state; `ONE`, one value; `SET`, several values in
  no order; `THING`, one thing or several, each named in full or by its id; `DAY`, a time, which a filter compares
  with a day; and `PROPERTIES`, the words that `is:` takes, each true or false of a thing. An attribute also says
  whether a thing can be without it (`empty`), and the table names the kind with its article, as `an issue`, for
  the words of a refusal. `text`, `has` and `no` are no names of a table, each name stands once, and a fixed list
  of values belongs to a `CHOICE` and to the `PROPERTIES` and to nothing else; a table that is none is a mistake of
  the code that made it and fails as a `ValueError`. `filters.checked` holds a tree to a table and answers the tree
  as it was given. It refuses an attribute that the table lacks, `text` named as one among them, with the
  attributes of the table in the order of their names; `has:` and `no:` of an attribute that is never empty; a
  comparison or a range of an attribute that is no `DAY`; a value that a fixed list lacks, compared folded, with
  the list, each of its values as a filter writes it, so that one with a blank stands in quotes and can be typed
  as it is read; and a value of a `DAY` that is no day, `2026-12-01` being the one form. Of several things wrong
  it refuses the first in the order of the text. Before it looks at a condition, the check refuses every tree
  whose text written back would break a limit of a filter, as no tree, with the place 0, and no place of a text
  that nobody typed: the tree of a text keeps the limits, and one that code built, or joined of the trees of two
  texts that each keep them, may not. A tree of which a condition has no place is checked as its text written back,
  and the refusal names the places of that text. A tree that code joined of the trees of two texts keeps the places
  of each, so its refusal names the place in the text that was typed, and the tree does not say which text that
  is: code that shows the place checks each text before it joins them.
- Every refusal of a filter is a `filters.Invalid` (rule 962), which is a `common.Malformed`, so that the server
  answers it with 400 and its words, and a command can refuse it as a usage error before it reads anything. It
  holds the `place` of what is wrong, counted from 1 in the characters of the text, and the `words`, which name
  that place and read as the refusal itself; the place is 0 where a tree is refused that is no text. Of several
  things wrong in a text the parse refuses the one that a read from the left meets first, since it reads a token
  only as it asks for it and refuses a token before it reads the one after it, so `OR "x` is refused for its `OR`
  and not for its quote, and inside a term it refuses what stands first, so `has:Twin"x"` is refused for `Twin`,
  which is no name, and not for the quote after it; that a parenthesis is never closed shows only at the end of
  the text. Before that read, a line break or a control character is refused wherever it stands, and then a text
  that is too long. The words of a refusal name what stands at its place: the second of two negations is named as
  the minus or the `NOT` it is. Two mistakes are refused in words that say what to type: the words of the three
  refusals that a quote meant as a character causes end with `; a quote meant as a character stands inside quotes
  as \"` (`filters.AS_A_CHARACTER`), in a word and in a value alike, and no other refusal does; and a word that
  starts with a letter, its colon and a blank are refused with `the colon at N is followed by a blank: a condition
  goes on right after its colon, and a word with a colon stands in quotes`, N being the place of the colon, which
  a page marks. A name that nothing holds, as a label no
  thing carries, is no error. The words of
  each refusal of the parse are pinned twice, by the cases of the file and by the list `PARSE_REFUSALS` of the
  test; those of the check by the list `CHECK_REFUSALS` on the table of the test, and against the table of an issue
  by the cases that hold them under `refused` (rule 969), each of which `coduck issue list -q` must say. The page
  must show both lists: change the words in the module, the cases and the page together.
- `filters.matches` answers a checked tree for one thing (rule 963), given a function that reads one attribute of
  that thing: one text, several, a time in seconds since the epoch, or None where the thing has none, and for
  `text` the texts that a word is searched in, as a name and a title. It reads an attribute only as it reaches a
  condition on it and stops where an `And` or an `Or` is decided. A condition is true or false, never unknown: on
  a value that is not there it is false, so its negation is true, which a later translation to a query must keep,
  since SQL does otherwise by default. Every value is compared by `filters.folded`, Python's `casefold`, the one
  place of the module that changes the case of a letter. `=` is true where one of the thing's values is one of the
  condition's; a `THING` also where the id of its name is, the id being what `filters.id_of` reads, by the form
  `filters.ID`, which repeats `issues.LEADING_ID` since `issues` stands after this module. A word is held by one
  of the texts, never by two of them joined, and words in quotes are held together. A day is a day in UTC
  (`filters.day_start`): a day alone is true from its start to before the start of the next, `>=` from its start
  on, `>` from the start of the next day on, `<` before its start, and `<=` before the start of the next day, so a
  range runs from the start of its first day to the end of its last. The id of a name stands for it where the
  attribute is a `THING` and for no other type. The walk answers a checked tree: where it reaches a condition that
  the check refuses and that has no answer, on an attribute that the table lacks, a comparison of what is no `DAY`
  or a day that is none, it fails with a `ValueError`, for each of the three alike, as a mistake of the code that
  walked a tree it did not check.
- The cases ship with the package as `src/coduck/stored/filter/1/cases.json` (rule 964), as the cases of a header
  do: an object with `format`, the number 1, and `cases`, each a `name`, a `text` and either the `tree`, in its
  JSON form, with `canonical`, the text it is written back as, or the `error` with its `place` and its `words`.
  `error` means one thing to every reader, that the parse refuses the text. They hold the twenty examples of the
  page under their numbers and at least one case of every refusal of the parse, and they name the attributes of an
  issue alone. Three parts say what the table of an issue makes of the cases (rule 969): `world`, beside `cases`,
  the things that the filters are answered for; in a case after its `canonical`, `issues`, the names of the issues
  of the world that the filter keeps, in the order of their names; and in the place of `issues`, `refused`, the
  `place` and the `words` with which the check refuses a text that parses, so that such a case keeps its `tree` and
  its `canonical`. The test holds every case to that shape (`shaped`) and reads every case with a `tree` through
  the parse and the writer, whatever stands after its `canonical`. No case holds two hyphens in a row; the test
  makes that one filter itself.
- `docs/filters.md` is the specification of the language (rule 965), which `coduck docs filters` prints: what a
  filter means in words, the grammar, the twenty examples, the attributes of an issue, what is taken from GitHub
  and where it differs, the words of every refusal, the limits, the tree with its JSON form, the file of cases with
  its world, and what a query on a database keeps of the walk (rule 970). The index of the pages, the README and
  the reference lead to it. Its part on the attributes of an
  issue holds one item for each attribute of `issues.ISSUE_ATTRIBUTES`, in the order of the table: the name, the
  type in the page's words for it, in parentheses, that it is never empty where it is, and an example that the
  table takes; a new attribute gets its item with it. The page says in its first paragraph what takes a filter,
  the command `coduck issue list -q FILTER`, the search field of the Issues list and the field of the inbox, and
  that the other lists of the page take none: the change that makes another list take one changes that sentence.
  Its part on the errors says what the route answers and, under a heading of its own, what the search field shows
  for a mistake, what a pinned view holds of it, what Home shows of such a view and what differs in the inbox (rule
  974). The page keeps its parts: what is said of the search field stands inside them.
- The attributes of an issue are one table, `issues.FILTERED` (rule 966): each a `filters.Attribute` beside the
  function that reads it of one usable issue, from which the `filters.Table` of `an issue`, `issues.ISSUE_ATTRIBUTES`,
  and the readers by name, `issues.READS`, are both made, so that no attribute is in the table without its reader.
  `issues.attribute` reads one attribute of one issue from what CoDuck holds for a commit of `main`: the catalog, its
  stamps, and for `updated` the stamps of the comments and of the attached files (`issues.said_of`). `state` is a
  `CHOICE` of the seven states, read from the header, and never empty. `product` is a `THING`, the product as the
  header names it, and never empty, since an issue without one cannot be read. `project` is a `THING`, each usable
  project whose board holds the issue, itself or through the usable issues it is a part of, a part of a part among
  them (`Catalog.boards_of`, rule 178), which is what the Project filter of the Issues list and `coduck watch -i`
  mean, and not what blocks it or what it blocks. `label` and `assignee` are `SET`s and `milestone` and `twin` `ONE`
  value, as the header holds them. `author` is `ONE` value, the author of the commit that added the file, and
  `created` a `DAY`, the time of that commit; `updated` is a `DAY`, the latest activity, `activity` of a row, which a
  row of the Issues list shows under the sort Latest activity and not under Created (`issues.issue_activity`, rules
  200, 201 and 271): the newest of the last change of the file, the newest commit of its comments ref, a comment, a
  reply, a resolve or a reopen, and the newest attach. An issue that a merge alone brought in has no author and no
  time created, and no activity until a comment or an attach gives it one, a change of its file giving it none, so all
  three can be empty. `parent` is a `THING`, each usable issue that names it among its children, and `child` each
  issue that it names there; `blocked-by` is a `THING`, each issue that it names as blocking it, open or closed, and
  `blocks` each usable issue that names it so. A name of the header that leads nowhere still counts for `child` and
  `blocked-by`, in full and by its id, since a condition compares names and reads no other issue; in a query that is a
  comparison of the target of a relation and of the id that the target starts with, and no join to the issues. An
  issue that cannot be read makes no `parent` and no `blocks`, since none of its fields is used. `review` and
  `pull-request` are `SET`s of what the header names, each compared whole: a review named by its branch, as
  `1-lantern:fold-the-list`, starts with the id of its product and has none of its own, so a `THING` would take every
  review of a product for the one with that id. `is` holds the `PROPERTIES` `open`, for one of `issues.OPEN`, `closed`
  for the other two states, and `blocked`, while a usable issue that it names in `blocked-by` is open
  (`issues.blocked`, rule 94), whatever its own state. A word is searched in the name and in the title, each by
  itself, and in nothing else: no label, no product and no text below the title. Every attribute that an issue can be
  without takes `has:` and `no:`, which is every one but `state`, `product` and `is`. `issues.issue_filter` makes the
  tree of a text and holds it to the table, and refuses what either refuses, with no issue read. Each condition is one
  that a query over tables of issues, of the labels and assignees by issue, of the relations between issues and of the
  issues of each board answers, with one closure over the parents for `project`: nothing here reads the text of an
  issue, a thread of comments, a place on a board or anything that holds on one machine alone, and a new attribute
  keeps to that, which the test of rule 970 holds it to.
- `issues.matching` answers a checked tree with the names of the issues of a catalog that it keeps, in the order of
  names (rule 967), by `filters.matches` over each usable issue. An issue that CoDuck cannot read is kept by no
  filter, not by the empty one, not by a negation and not by `no:`, since none of its fields is used and a filter
  that kept it would say something of fields nobody read. What a filter needs is read once and not once for each
  issue: the stamps of the comments and of the attached files once for a tree, and only for one that names
  `updated` (`issues.ACTIVE`), and the boards, the parents and what each issue blocks once for the catalog, where
  it derives them. So a filter over a thousand issues costs a walk of them and no read of git but, for `updated`,
  the stamps of the newest commits of the comments refs, from the one listing of the refs, and once for the catalog
  one log of the attaches. A tree that was not checked fails where the walk reaches what has no answer, as
  `filters.matches` does (rule 963).
- `coduck issue list -q FILTER` lists exactly the issues that the filter keeps (rule 968): of every state, the
  inbox and the closed ones among them, as the rows of the list in its order, by the seven states and each newest
  first, as columns or with `-j` as the JSON of the list, and nothing where the filter keeps none. `-q` is an
  option of `issue list` alone: the inbox and the lists of projects and products have none. Beside `-p`, `-s`, `-l`
  or `-a` it is a usage error that says the filter says all of it (`cli.FILTER_ALONE`), whichever stands first,
  a filter that the parse or the table of an issue refuses is a usage error in the words of the refusal after
  `-q: `; a second `-q` is a usage error that says to write two filters as one (`cli.FILTER_ONCE`), since the
  second would else take the place of the first without a word. All three are found by the usage check of the
  command's row (`cli.filter_usage`), a second `-q` first and then `-q` beside another option, so each ends with
  exit 2 before anything is read, a state repository that cannot be read among it. The words of
  `cli.FILTER_ALONE` say what to write in the filter and do not say that `product:` and `label:` read a value as
  `-p` and `-l` do: `product:` takes a product in full or by its id and not by its words, and `label:` folds the
  case. The filter is the argument after `-q`, whatever it starts with: an argument that starts with a minus is an
  option to the parser, so before the parse `cli.with_what_follows` joins each `-q` that stands by itself after the
  command's words to the argument after it by an equals sign, the form in which the parser takes an option with its
  value, and `-q -label:core` and `-q "-label:core no:twin"` are read as typed. It does so for the one option that
  the row of a command names as `follows`, which is `-q` of `issue list` and no other, so no other option and no
  other command reads its arguments otherwise than before. What it changes of the command line: after `-q` no
  argument is an option, so `-q -h` and `-q -j` are the filters `-h` and `-j`, and `-q -q X` is the filter `-q` with
  an argument too many; `-q` as the last argument is the parser's usage error, as it was, and `-q=FILTER` and
  `-qFILTER`, which the parser reads itself, are as they were. Without `-q` the command is as it was: the open
  issues and those that cannot be read, narrowed by `-p`, `-s` and `-l` and widened by `-a`.
- The file of cases holds the world that its filters are answered for and what each case keeps of it (rule 969).
  `world` is an object of `products`, each a `name` and a `title`, `projects`, each with its `name`, `title`,
  `product`, `state` and `issues`, and `issues`, each with its `name`, `title`, `product` and `state`, then the fields
  of its header that it holds, under their names there, and last its `author` and the times `created` and `updated`,
  in UTC; what a filter reads and the world does not say, the parents, what an issue blocks, its projects and whether
  it is open or blocked, follows from it. An issue holds its `author`, `created` and `updated` all three or not at
  all, and one without them has no author, no time created and no activity. It holds two products, one project and
  fourteen issues, with a twin on two, assignees, two milestones, a child of a child on the board, a blocker that is
  open and one that is closed, an issue whose child and whose blocker lead nowhere, one without an author, a time
  created and an activity, labels that differ only in case, every state, and issues made and last active in the first
  and the last second of a day. Every case with a `tree` holds `issues` or `refused` and never both, no two cases have
  one name or one text, and the cases hold each refusal of the check against the table of an issue.
  `tests/filtercases.py` reads the file, and its `seed` makes a state repository of the world: the products and the
  project in the first commit, then the file of each issue added by a commit of its author at its time created, and
  for an issue whose latest activity is later a commit at that time that gives its file a text, in the order of their
  times, and last a merge that brings in the issue without an author, which so has no stamp. Every case that keeps
  issues is held to that state repository twice, by `issues.matching` and by `coduck issue list -q TEXT -j`, and every
  refusal by `issues.issue_filter` and by the command. A change of the world changes the `issues` of its cases with
  it, and another reader of the language, as one that answers a filter with a query, loads the same world and must
  keep the same issues. So the cases, and not only the tests beside them, hold what such a reader can get wrong: each
  attribute with a value, with `has:` and with `no:`; a condition on a value that is not there and its negation, which
  a query answers with neither unless it is written for it, the author and the two days among them; every comparison
  of a day at its edges; a thing in full and by its id, and what names nothing; a value in other case; a name that
  leads nowhere; and a word held by no label, no product, no author and not by the name and the title joined.
  `tests/oracle/test_issue_filters.py` holds the file to the tables of the test, so that a case taken out of the file
  is missed. What the cases do not hold, and a reader is tested on apart: a milestone in other case, since those of
  the world hold no letter; that a label, a milestone, a twin and a pull request which starts with an id and a hyphen
  is still compared whole, since none of the world does; an issue that cannot be read; and an issue with two projects,
  two parents, two reviews or two pull requests, which the test holds beyond the file.
- A filter of issues translates to one query on a database (rule 970), and `tests/oracle/test_filter_queries.py` is
  the standing proof of it, in the tests alone: CoDuck has no backend that keeps issues in a database, and no code
  of the package is a part of the translation. `tests/filterqueries.py` holds the tables of an issue (`SCHEMA`:
  `issues`, `labels`, `assignees`, `relations` and `boards`), `load`, which fills them from a world in the form of
  the world of the file of cases and reads no state repository, and `query`, which makes of a checked tree the text
  of one SELECT and its parameters; SQLite, through `sqlite3` of the standard library, stands for the database.
  Every attribute of `issues.ISSUE_ATTRIBUTES`, every type that one of them has and every operator of
  `filters.OPERATORS` has its translation there, so whoever adds one adds its SQL: the place of the attribute in the
  schema (`PLACES`, `TIMES` or `PROPERTIES`), a column or a table where it needs one, with what the loader writes
  there, and its form in `SHAPES` of the test. The test fails until then: it holds the places to the table of an
  issue, answers a condition on every attribute with every operator that its type takes, and asks that the
  conditions it tries name every attribute and every operator, and that every attribute has a type whose operators
  and values it knows (`TRIED`). A type of `filters.TYPES` that no attribute of an issue has, as one of another kind
  of thing, needs no SQL of an issue and fails nothing. An attribute that no query over tables can say does not
  belong to the language (rule 966): the test is not bent to pass, and the case that shows it is marked as an
  expected failure, with the reason, until the maintainer decides. The test answers every case of the file that
  keeps issues three times, by the issues that the case names, by the query and by `issues.matching` over the state
  repository of the world, and the three are one list. So are the negation of every case; a condition on each
  attribute with each value that the world holds, as written, in other case, in part, by its id and held by none; a
  filter at the limits of rule 958, which is a query of up to a thousand parameters; and, over a world of the test's
  own, what the cases lack (rule 969): two parents, two boards, two reviews and two pull requests, children that
  name each other, values that start with an id and a hyphen, a milestone in other case, a product that is none and
  starts with no id, a letter that folds to two, a percent sign and an underscore in a word, and a child and a
  blocker whose names start with no id. What a query keeps of the walk (rule 963), since SQL does not keep it by
  itself: a condition is 1 or 0 of every issue and never NULL, so that `AND`, `OR` and `NOT` are right as they are.
  A comparison of a column of the row of the issue that can be NULL is guarded by `IS NOT NULL`, the id of a product
  among them. Several values are an `EXISTS` over their rows, which is 1 or 0 whatever the rows hold, so a
  comparison inside it has no guard: a row of which it is NULL is not taken, as a child or a blocker whose name
  starts with no id, compared with an id. No value stands in the text of a query: each is a parameter, the kind of a
  relation and the open states among them, and the text follows from the shape of the tree alone. The database folds
  nothing and reads no id out of a name: beside each value that is compared stands the value folded by
  `filters.folded`, in a column named `_f`, and beside each name of a thing the id that `filters.id_of` reads of the
  folded name; a state stands once, each of the seven being its own fold. A `THING` is compared by its folded name
  and by its id, and no other type by an id, so a review and a pull request have none in the table. `child` and
  `blocked-by` compare the target of a relation as the header holds it, with no join to the issues, so that a name
  that leads nowhere counts; `parent` and `blocks` are the relations that name the issue, joined to the issue that
  holds each; `is:blocked` joins the blockers of the issue to the issues, for their state. `project` is one
  recursive query at the head of the query, of each issue with itself and everything that it is a part of, joined to
  the boards; its `UNION` ends it where children name each other, and the loader stops a query that runs too long
  (`STEPS`), so that a closure that never ends fails, which the test holds by a count of that many rows and then by
  the closure with `UNION ALL`. A day is compared as seconds since the epoch with the start of the day or of the day
  after, as the walk compares it; the two times are `BIGINT`, since an `INTEGER`, 64 bits in SQLite, is 32 in
  PostgreSQL and in DuckDB and holds no day after 2038. A word is `instr` of the folded name or of the folded title,
  the characters as they are, and not `LIKE`, whose pattern would read a percent sign and an underscore of the word
  as any text and any character, and which SQLite answers with no regard to the case of a letter of ASCII. The empty
  filter is a query with no WHERE. A query says which issues and no order: `kept` puts the names in the order of
  names. What the test does not hold: that a backend exists, which would have to keep the folded values, the ids and
  `updated_at`, the latest activity, current while issues change; that another database than SQLite takes the
  queries and answers them alike, which asks of it that it compares texts by their characters, with no collation
  that disregards case or accents, that it holds a time in 64 bits, and that `instr` and the mark of a parameter are
  written as it names them; how fast one is, and which condition an index answers; and an issue that cannot be read,
  which has no row.
- `GET /api/matching/issues?q=TEXT` is the route by which a page asks which issues a filter keeps (rule 972). It
  answers `{"version", "names"}`: the names that `issues.matching` gives for the tree of `issues.issue_filter`, in
  the order of names, of every state, the inbox among them, and the commit of `main` they were read at. The text
  is parsed and held to the table of an issue before anything is read (`server.matching_issues`), so a filter that
  is refused starts no git; it is answered as every malformed request is, with 400 and its words as `error`, and
  with `place`, the place of the mistake, which `server.told` adds for a `filters.Invalid`. The place counts in
  the text as it was sent, the blanks before the filter among it, which is why a page sends the text of its field
  as it stands. The query is one `q` and nothing else (`server.filter_query`); an empty `q`, and one of blanks
  alone, is the empty filter, which keeps every issue that can be read. While the state repository cannot be read
  (rule 90) a filter that the language takes is refused with 409 and the words of that refusal, as every read is
  then, the listing of the issues and the watch among them, and one that the language refuses with 400 as ever: a
  409 of the route is a failure of the state and of no text, and it passes. The names are read from the catalog that
  the server holds for the commit of `main` (`issues.current()`), so an answer costs one walk over the issues and
  no start of git beyond what a read of the state repository as a whole starts, the one listing of its refs; the
  first filter that names `updated:` starts two more, one for the newest commits of the comments refs that the
  server has not read and one log of the attaches, which the catalog keeps (rule 967), and the next none. On a
  state repository of a thousand issues an answer to a filter of a few terms took 5 to 14 milliseconds, where the
  read of the state as a whole took 2 and the listing of the issues 25, and a refusal less than one. The walk
  grows with the terms times the issues, and the limit of a filter, 1000 characters, is its one bound: over a
  thousand issues one word took 5 milliseconds, 4 words 6, 50 words 25 and 500 words, the most that a filter
  holds, 200, with the parse under 3 in each. What it folds does not grow with the terms times what an issue
  holds: one walk folds the name and the title of an issue once, and once each value of an attribute that the
  filter compares, however many terms compare them (`filters.matches`, rule 963), which the tests of the walk
  and of `issues.matching` count. What it compares does: each term looks at every text that the issue holds of
  its attribute, the name and the title for a word. And a term folds its own value once for each issue, which
  the same tests hold to no more than once. The server computes every ask to its end, also one whose answer
  the page drops, and the page asks at every change of its text with nothing that bounds the asks that are out
  (rule 973): the asks of a long text that is typed fast are computed side by side, and the last answer comes
  after all of them. Nothing bounds that here.
  A request whose line is longer than 65536 bytes never reaches the route: the server answers it with 414 and no
  JSON before any route sees it (`BaseHTTPRequestHandler`), which is every text whose percent encoded form is
  longer than about 65500 bytes, each far past the limit of a filter. The server keeps no answer: a page
  keeps what it read until `main`, the comments or the pins move (`matching` of `things.js`), which is when an
  answer can change, and an answer of another commit of `main` than the watch told is read again as every such
  read is. There is one such route, of issues: another kind gets its own with its table of attributes.
  `tests/oracle/test_matching_route.py` holds the route to every case of the file.
- The search field of Issues takes a filter, and the page knows of a text only what the route answered: the names,
  or the words and the place (rule 973). A text is taken when the server answers names and refused when it answers
  words; the text of the list is the text taken last, `f.q` of the view, which the address holds without the
  blanks around it. `listSearch` of `listbar.js` builds the field as a filter field for a view that gives it
  `filter`, which Issues does, and the inbox (rule 974), and its look is in `lists.css`; the Reviews list and
  Projects give none and keep their search of words, and ask the route nothing. What must hold:
  - The field asks at every change of its text, with no pause, the text as the field holds it (`typed`), and
    nothing for a text of blanks alone, which is taken at once and keeps every row. A later text is asked while
    an earlier ask is still out, so that a server that is slow to answer one text holds no later one back, and
    nothing bounds the asks that are out (what an ask costs is in rule 972). Only the answer of the text that the
    field holds is drawn: the asker is a `newest` of `things.js`, and an answer that a later text overtook is
    dropped unseen, as is one that comes after the field was emptied or the text of the list was put back.
  - Words alone are compared as the server compares every value, by `filters.folded` (rule 963), where the page
    lowered both sides before the field took a filter. The two differ for a few letters: the sharp s and `ss`,
    the long s and `s`, the final sigma and `σ`, the micro sign and `μ`, and a ligature and its letters now find
    each other, so that such a text keeps more rows than it kept and never fewer. A text is split into words at
    the server's white space, which U+FEFF is not and was to the page.
  - A text that is taken becomes the list's (`take` of the view): its names (`held`) and `f.q` change in one
    step, at the first page of each section. The test of `q` is "no text, or the row is among the names", so the
    states, the facets and their counts go through the text as through every other test, and the list keeps what
    the text and every click keep. The address takes the text then, by replacing, and never a refused one: the
    rows and the address are those of one text that the server took, or of none, and so are a reload, a link, the
    way back and a pinned view.
  - A text that is refused draws nothing at first. Its note shows once the text stood unchanged for `STILL_MS`,
    1000 milliseconds, or at Enter, or, where the answer comes later than either, as it comes; while a note shows,
    each refusal takes the place of the one before as it comes; and the note goes only when a text is taken or the
    text of the list is put back. The note, `filter-note`, is a status under the field that is drawn by itself and
    draws no row: the server's words as they came (`filter-words`), a copy of the text that was asked with the
    character at the place marked (`filter-echo`, `filter-at`), 30 characters before it and 20 after, a character
    counted once as the server counts it, whose rows the list shows (`filter-shows`), and the actions
    (`filter-back`, `filter-how`). While it shows, the field is described by it; while it says a refusal, the
    field is also `aria-invalid`, its box carries `filter-refused`, and Pin this view is off with its title why
    (`viewPin`, `filterRefused`): the view draws its bar again and no row (`marked`). Only Pin this view is off
    for a text: where the control reads Pinned it stays on (rule 974). A refusal is said only of
    the text that the field holds: neither the still second nor Enter shows that of an earlier text while a later
    one is being asked, and Enter shows no refusal of a text typed after it.
  - An ask fails when the server answers it with neither names nor a refusal of the text: with a status of 500
    or more, with the 409 of a state repository that cannot be read, with a 414, or not at all. So does one
    that is answered with the status 200 and no names, as by what stands between the browser and the server, a
    page in the place of the server's JSON: `matching` of `things.js` takes it as a read that the page missed,
    keeps it for no later read and fails it in words of its own, "the server's answer could not be read", so
    that no such answer is taken for a text that keeps nothing. A failure is no
    answer and never takes the place of one, and it fails no read: `filtered` gives it as a refusal is given,
    with no name kept and a refusal that says `failed` (`unasked`), and `filterKept` decides what a view holds
    for a text after a read. Where the view holds what the server answered for that very text at an earlier
    read, its names or its refusal, it keeps that, with its rows, its counts and its checks, and says nothing;
    the failure brings the next read within one poll, as every read that fails does (`miss` of
    `things.js`), and that read asks again. So one failed ask moves no row. The field does the same for the text
    of the list typed anew (`answer`). Where the view holds no answer, as at its load, the text of its list is
    in the failed state that the item below on the names read with the rows describes.
  - An ask of a text typed that fails shows by the same times as a refusal, with the words of the failure and no
    copy (`unasked`).
    Such a note says nothing of the text, so it marks nothing and says nothing of how a filter is written: the
    field is not invalid and keeps its magnifier and its border, Pin this view stays on, the rows and the address
    being those of the text of the list, and the note has neither the sentence on quotes nor `filter-how`. Only
    at an address whose own text is refused is Pin this view off under such a note too, since the rows there are
    those of no text that the server took (rule 974). The
    view asks the text again at its next read (`filterAgain`) only where a later ask can pass: a failure without
    a status, as a server that is away, the limit of a request or an answer that holds no names, a status of 500
    or more, and the 409 with which
    the server refuses every read while the state repository cannot be read (rule 972). No text causes that 409,
    and the read of the rows fails with it, so the view asks again only once the state can be read. Every other
    failure the request itself causes, and it is asked once. Of those, the 414 of a request line too long for the
    server (rule 972) is kept as an answer of the route (`matching` of `things.js`), so that it is no read that
    the page missed, and the note says of it `it is too long for a request`. Asked again, such a text would fail
    at every read and each failure would make the page read everything again, twice a second for as long as the
    text stood. `filterAgain` never asks the text of the list, which the view asks with its rows at every read,
    so that a text is asked once for a read.
  - From `ASKING_MS`, 300 milliseconds, without an answer the box of the field carries `data-state="asking"` and
    the region of the rows `aria-busy`, both until the answer, and the magnifier pulses (the keyframes `ck-asking`),
    or stands at half strength under `prefers-reduced-motion: reduce`. Until the answer nothing else changes.
  - The view reads the names of the text of its list with its rows, in the one read of its `load`, at the load of
    the page and at every refresh, and takes them only while that text is still the list's, so that the rows and
    the names drawn are of one text. A list whose own text the server refuses, as an address written by hand,
    shows no row and every count 0, both sections saying why, and its note with the first draw; the address keeps
    its `q` until a text is taken. A list whose own text could not be asked about, and that holds no answer for
    it, is drawn whole in the same way, since that ask alone failed: no row, every count 0, both sections saying
    "Nothing shows until CoDuck can ask about the text.", the address keeping its `q`, and the note with the
    first draw, which says the words of the failure, then "No row shows until CoDuck can ask about it; it asks
    again by itself.", or "No row shows, since CoDuck cannot ask about it." where the page keeps the failure as
    the route's answer and so asks the text no more until `main`, the comments or the pins move: the 414 of a
    text too long for a request, and a 404 (`KEPT` of `listbar.js`, which repeats what `matching` of `things.js`
    keeps beside a refusal). The sentence says what the page does: every other failure of the text of the list
    is asked again with the rows at every read, also one that a text typed is asked only once for, as a 403. The
    note offers to empty the field, as Escape does; where the note is about another text, typed since, the
    sentence names the text of the list in the place of "it" (`whoseRows`). Nothing marks the field, and Pin this view
    stays on. The view tells the field after each read (`filterRead`), so that the note comes and goes with the
    draw of that read: while the field holds the text of the list, the note says what the read answered for it,
    its refusal or its failure, and goes once the server took the text; while the field holds another text, the
    note stays the field's own and is drawn again, since it says whose rows the list shows.
  - In the field, Enter shows the refusal of its text at once, also one that is answered after the key. Escape is
    the page's own there, in every browser: while the text of the field is refused or could not be asked, whether
    its note shows yet or not, and while a note shows, over a list that has a text, it puts that text back, with
    the rows and their pages as they are, and else it empties the field (`back`). So on a text that was answered
    Escape does the same in the second before the note as after it; on a text whose answer has not come it
    empties the field. The shell has closed a popover first where one was open. `/` and `?` are characters in the
    field.
  - The question mark (`filter-help`) opens its panel (`filter-panel`) at a click or at Enter and never on hover,
    since the panel holds buttons: a popover of `menu` with the role of a dialog. Its lines, how a quote is
    written inside quotes among them, its framed examples
    (`filter-example`) and the names it lists (`filter-attribute`) are words for a reader and no rule that the
    page applies; the test holds each example to the server and the names to the table of an issue, so a new
    attribute is named there with it. In a window narrower than 560 pixels what a line keeps stands under what to
    type, so that nothing of the panel stands out of it or out of the window.
  - A line that no eye sees (`filter-count`, a status) says how many rows the list shows one second after the
    last change of the text. No mark of a refusal rests on colour alone: a sign, words and an underline; the
    warning tone `#8a4b08` is 6.8 to 1 on the page and 6.0 to 1 on the tint of the marked character.
  - Where a text leaves both sections empty, Everything else says that the text keeps no issue here now, and
    what to check for whoever expected some, in words that are as true of a filter that rightly keeps nothing as
    of a name written otherwise, so that nobody is told to check what they did not write, or how many it keeps
    that the state or the facets drop (`noneOf` of `issues.js`); a section that is
    empty beside one that is not, and a list without a text, keep the words they had.
  `tests/oracle/test_page_filter_field.py` holds the field to each of these on the world of the cases.
- The text of the search field goes where a list of issues goes: into a pinned view, onto Home and into the inbox
  (rule 974). Everywhere the server alone reads it, through the route of rule 972, and the page knows the names,
  or the words and the place. What must hold:
  - A view of Issues is pinned with the text of its list as the address holds it, `q` of the view's query, so the
    pins keep their formats (rule 415) and the server still keeps a query without reading it. The dialog of Pin
    this view shows the address, which holds the text percent encoded, and under it the text as written
    (`view-text`), which the view gives `viewPinClicked` with its query: Issues gives it, and the Reviews list,
    whose field takes no filter, gives none and keeps the dialog it had. No view is pinned while the note says
    that the text of the field is no filter, or while the list's own text is none: Pin this view is off then
    (rule 973), at a refused address also while the note speaks of another text, one typed since whose ask
    failed, since a press would pin the refused `q` of the address.
    Nothing but that control keeps a refused text out of the pins: the route pins any query, and a view pinned
    before the field took a filter may hold words that are no filter now.
  - Pinned is never off for a text. It unpins the view whose filters the rows show (`pinnedOf`), which a text
    in the field does not change, so it stays on while the text of the field is refused or could not be asked
    about, and while the list's own text is: a view whose text is refused, or whose ask fails, is unpinned at
    its address. Such a refused view is mended in two steps, unpin and then pin, so that it keeps its name and
    nothing of it is written or remembered meanwhile; the pins have no entry that changes the query of a view.
    At its address the title of Pinned says "Pinned as NAME, whose text is no filter; a click unpins it", and
    the note names the view and the steps in their order (`view` of the field's `filter`, `whoseRows`): "No row
    shows: the view NAME holds a text that is no filter. Unpin it with Pinned, then mend the text and pin it
    again." After the unpin the note says what it says at any refused address, the control reads Pin this view
    and is off, and the focus is in the field, its caret at the end, since an off control takes no focus; where
    the control is on after an unpin the focus stays on it, and after Undo it is on the control again
    (`viewPinClicked`).
  - A view too long to pin is off before the dialog. The pins hold a query of at most 2000 characters (rule 147,
    `pins.QUERY_LENGTH`), and a filter of up to 1000 characters can make a longer one, since an address writes a
    quote, a colon or a comma as three. `viewPin` gets the query that the dialog would send, and where it reads
    Pin this view it is off, its title saying why and how long the query is, from the draw whose query is longer
    than `PIN_QUERY` of `listbar.js`, which repeats the limit of the pins. The control is off, in this order,
    for a pins file that cannot be read, for a failed read of the views, for a refused text and for the length,
    so a refused text gives its own reason first. It is one rule of the control, so it holds on the Reviews list
    too, with its long words; the pins keep their formats, and the refusal of the server stays as the last guard.
  - Home shows for a view of Issues the rows that the list at the view's address shows, by the list's own code:
    `viewAsked` of `issues.js` asks for the text that Issues reads from the view's query (`readView`), through
    `filtered`, as the list asks for the text of its address at its load, and `keptBy` keeps the issue rows by the
    tests of the list, that of the text being the list's own (`among`: no text, or the row is among the names).
    So Home holds no rule of its own on a text, and the two can differ only in the commit they were read at,
    which the watch mends as for every read. A view of words alone keeps on Home what it kept when Home read
    its words itself, and for the few letters that the server folds and the page did not (rule 973) the rows
    that the list keeps, which are more and never fewer. A view of the Reviews list is read as before, its `q`
    as words by `keptBy` of `list.js`, and asks nothing.
  - Home asks in its one read (`reads` of `home.js`), beside the rows, the pins and the stars, so that a draw is
    of the rows and the names of one read: once for each view of Issues that has a text, and nothing for a view
    without a text or with one of blanks alone, nothing for a view of the Reviews list and nothing for a row.
    The asks are kept as every read is (`matching` of `things.js`): two views of one text are one request, and
    until something moves a refresh asks nothing again. Home reads at its load and after every change that
    empties what the page read, of `main`, of the comments, of the pins, of the review refs and of the held
    actions, and after a read that it missed; each time it asks each text once. A refresh that follows the
    listing of the reviews alone reads what is kept and asks nothing. Each ask costs what rule 972 says, one walk
    over the issues.
  - A view whose text the server refuses holds no issue: `keptBy` answers the refusal and no row, as the list at
    that address shows none. Home says "filter refused" in the place of the count of the view (`refused-count`),
    with the sign and in the tone of a warning, and in the place of its rows stands `view-refused`: "The text of
    this view is no filter: " and the server's words (`view-words`), the copy of the text with the character at
    the place marked (`view-echo`, by `filterCopy` of `listbar.js`, which the note of a field draws its copy
    with), and how to mend the view (`view-mend`), in the two steps of the item above: open it, unpin it there
    with Pinned, then mend the text and pin it again. Its
    `home-list` has `data-n="0"`, its issues stand under Other open issues, and its pin, its pencil and Open the
    view act as ever.
  - An ask of a view that fails fails that ask alone and no read of Home (rule 973): `viewAsked` never rejects,
    and `load` of `home.js` holds for each view what `filterKept` gives. A view for whose text Home holds what
    the server answered at an earlier read keeps it, with its rows and its count, and Home says nothing; the
    answer is held for the text, whichever view it was read for, so a second view of a text, as one of every
    state beside one of the open issues, pinned while the ask of that text fails, shows its rows too. A view for
    whose text it holds none, as at its load or a view of another text pinned since, is a third state beside
    taken and refused: its head
    keeps its pin, its name, its pencil and Open the view, which act as ever, and says "not read" in the place of
    its count (`failed-count`), in the grey of a count and with no sign, since nothing is known to be wrong with
    its text, its title saying what could not be asked; in the place of its rows stands `view-failed`, with the
    words of the failure in the tone of a warning (`view-words`) and that Home asks again by itself
    (`view-again`). Its `home-list` has `data-n="0"`, and it holds no issue, so its issues stand under Other open
    issues. Every other list is drawn and follows every change, and no view shows every issue or none for a
    failure. The failure brings the next read within one poll, which asks again, once for a read, and the draw
    after an ask that is answered shows the view taken or refused.
  - The field of the inbox is the field of Issues: `inbox.js` gives `listSearch` its `filter` (`FIELD`), reads the
    names of the text of its list with its rows and takes them only while that text is still the list's, and its
    test of `q` is "no text, or the row is among the names", so the facets and their counts go through the text.
    Every item of rule 973 holds there but what follows. The placeholder is shorter, for a field of 300 pixels,
    and the words for a screen reader name the inbox. The field is drawn before the first read, so the view
    tells the field once it read the names, and after each later read (`filterRead`), and the note of an address
    whose text is refused, or could not be asked about, shows then, with the first rows; after every later read
    the view asks again a text typed that could not be asked
    (`filterAgain`). The field says `leaves`: Escape does what it does on Issues and then leaves the field, and
    Enter leaves the field on a text that was taken, so that the keys of triage act on its rows. On a text whose
    answer has not come Enter leaves nothing at the key, since a key of triage typed then would be meant for
    the field: the field is left when the answer takes that text (`parting`, `taken`), and it is not where the
    reader changed the text or left the field meanwhile, or where the answer refuses the text or fails, which
    shows the note at once. On a text that is refused or could not be asked Enter stays in the field, also once
    that text is asked again and taken. The note stands under the row of the field and of the chips
    (`inbox.css`): the bar wraps, the note takes a line of its own after the chips, and while it is empty it
    takes no room, so that the bar is as high as its one row. The panel of the question mark stands with its
    right edge at the right edge of its field where it stands inside the window so, as on Issues; under the
    field of the inbox, which is narrower than the panel and stands at the left of the page, its left edge
    stands at the left edge of the field, as far as the window has room (`openPanel`, over `menu`). The chip of
    the text says the text of the list as written, with no quotes around it, also while the field holds a text
    that is refused; a click on it, and Clear all, empty the field through the field (`filterEmpty`), which takes
    the empty text and with it the note, in one draw. The inbox pins no view, so nothing follows the note there.
    The line of the count says how many issues the head of the list counts, those of a folded group among them.
    An empty list (`noneHtml`) says "Nothing shows while the text is refused." at an address whose text is
    refused, "Nothing shows until CoDuck can ask about the text." at one whose ask failed, where the inbox is
    drawn whole as Issues is, "No issue in the inbox is kept by TEXT now." and what to check for whoever expected
    some, in the words of Issues, where the text keeps no issue
    of the inbox, and else the words it had, as where the facets drop what the text keeps; Clear all filters
    stands under each.
  `tests/oracle/test_page_filter_views.py` holds the three to each of these on the world of the cases, the asks of
  Home counted with the page's clock held.

## The server, the network and runs

- The server listens on 127.0.0.1 only. It runs code from a review in one case alone: a run that a person asked for in
  the page, where it starts DuckDB or a Python interpreter on what the page sent. Only for such a run does CoDuck itself
  reach the network, through `uv`, which may fetch a release or the packages of a run specification while the run
  prepares; what the script then does on the network is the script's own business. To say what a block can run on, the
  server asks `uv` which Pythons are installed, offline, and systemd whether it can make a scope: neither runs anything
  of a review. Reading a review runs none of its code and fetches nothing, and neither does any command but the three
  that run git or gh as the user typed them and `coduck gh pr watch`, which runs plain gh to read a pull request,
  whose git and gh reach the network as the user asked; in a partial clone,
  one made with a filter, git itself fetches what the clone lacks when it is read, which is the user's choice of clone
  and not CoDuck's doing. The view of a file that a text links on github.com (`links.linked_view`) reads only the
  objects and the configuration of the clones of the registry, writes nothing, and names a remote by its name: no answer
  or refusal holds a remote's URL or repeats the address (rule 165). Besides a run, CoDuck reaches the network only
  through git: when the server pushes the state repository to its remote and fetches from it, when `coduck state remote
  set URL` or the server tests a new remote, when `coduck state migrate` fetches that remote to compare it with the
  state repository before the step to format 9, and when `coduck state join` fetches the remote it joins and pushes the
  commit that takes its letter. The server pushes the state repository, setting a remote pushes it once as its test, and
  a join pushes that one commit; nothing else pushes.
- A run has the permissions of the user the server runs as and is no sandbox against that user's own files. What
  must hold is narrower: only a program of the kinds rule 72 names can be started (an installed or built DuckDB,
  a released version by its number, the branch's `.venv`, a run specification), every request about runs carries
  the key (`key` in the state folder, readable by the user alone, printed by `coduck server key`), a run stays within
  its limits, and a run can always be stopped, with every process of it.
- The form of a runnable block and of an output block is read by the page alone (`blocks.js`), on the table of cases
  in `tests/outputcases.py`; the server never reads Markdown for it. It returns the fields of an output's header
  and the text, and the page writes the block. Change the form with a case in the table.
- An output stands alone and proves nothing: CoDuck never marks one as stale or as verified, and anyone may write
  one by hand. Do not add a check that ties an output to its code.
- A run is stopped by its process group and its scope, asked first and killed after a grace period. Never wait on
  a process, a pipe or `systemctl` without a bound, and never let the end of a run skip its bookkeeping: a run
  that reads as going for good holds one of the two places.

## Integrations: gh and herdr

- CoDuck needs no program but git. An integration is a command group named after its program, `gh` and `herdr`
  (rule 547), whose program one module named after it runs, `src/coduck/gh.py` and `src/coduck/herdr.py`, and no
  other module, with the standard library and CoDuck's own modules and no dependency: it runs its program
  for the user and reads CoDuck as the page and the command do, so nothing the server, the stored state or any other
  command does depends on whether that program is installed. An integration may have more modules beside that one,
  as the GitHub sync has beside `gh.py`: they take no dependency either, start no program of their own, and reach
  the integration's program through the module named after it alone (rule 580, under "The GitHub sync"), for gh
  through `gh.api`, one request to GitHub's API that `gh api` carries, read from what gh printed whatever gh ends
  with. No module the server imports reaches either, or a module of the GitHub sync (rules 548 and 581,
  `tests/test_seam.py`). A command that runs its program refuses without it, exit 1, after its own usage errors,
  exit 2, and before anything else (rule 549); `gh pr link` and `herdr marks line` run none and need none.
  `gh pr link`, `gh pr watch` and the three commands
  of `herdr marks` read no state repository and no screen name and run with `recovers=False`, so that a status line
  that runs `herdr marks line` at each refresh never takes the lock of the log (rule 550). What the integration with
  herdr keeps lives in `herdr/` of the state folder (`marks.json`, `discussions/FORK.json`, `owners.json`, rule 531),
  of no state repository, backup or migration; the shape of `marks.json`, a non empty list under `sessions` for a
  session with reviews, and the file `discussions/NAME.json` of a session that discusses a thread are a contract with
  the user's status line from 1.7.0 on, which reads them to call `herdr marks line` only where something shows (rule
  537), so they change only as a change of the command does.
- What `coduck gh pr watch` and `coduck gh pr checkout` read of gh is the JSON of `gh pr list` and `gh pr view`,
  through one reader, `gh.parsed` (rule 911): JSON nested deeper than Python's reader goes raises `RecursionError`,
  which is no `ValueError`, so the reader makes it one, as `herdr.parsed` does for herdr, and no answer of gh ends
  a command with a traceback. A look of the watch fails on it as on an answer that is no JSON (`gh.Unread`, exit 2
  and the tries of `-s`, rule 528), and the checkout says that the view printed no JSON object. A new read of that
  JSON goes through `gh.parsed`. A look reads its answer down to each pull request, each check and each review
  (`gh.entries_of`), and an entry of another kind fails it, since passing the entry over would drop what it says. So
  does an entry that says nothing of how it stands (rule 912): a review that holds no text as its `state`, which
  would be left out, and a check that holds none as its `status`, its `conclusion` or its `state`
  (`gh.CHECK_STANDS`), which would count as running at every look; a field that is null counts as missing, in the
  entry and in what the check came to (`gh.outcome`, `gh.completed`), so that a check whose status and conclusion
  are null is read by its state. A review
  whose state is none of `gh.REVIEWED`, as one that is pending, says how it stands and is left out as before
  (`tests/oracle/test_gh.py`, `tests/test_gh_built_more.py`).
- A check of a pull request counts as failed where what it came to is a result that GitHub changes no more and that
  is no success (`gh.FAILED`, rule 919), a run that GitHub marked stale among them: `STALE` is a conclusion, which
  GitHub alone sets, on a check run that completed, and a new result comes only with a new run of the check, which
  is then the one the check counts by (`gh.latest`). Such a check is named among the failed ones and does not count
  as running, so that the checks of its pull request are finished once nothing else runs, and a watch that waits
  for that ends. What is in neither `gh.FAILED` nor `gh.PASSED` counts as running: of the states of a status
  context `PENDING` and `EXPECTED`, which GitHub still changes, and a value CoDuck does not know, until a rule says
  how it counts (`tests/oracle/test_gh.py`).
- `coduck herdr marks line` runs at every refresh of a status line: it reads `marks.json` and the session's file of
  `discussions/` alone, runs neither git nor herdr, and its row runs no recovery of the log and reads no screen names
  (rule 550), so that it never takes the lock of the log. A round of the marks that cannot read the server's listing,
  no answer and an answer of another shape alike, asks nothing of herdr and leaves `marks.json` as it is (rule 534).
  The label of a review in the line is its short form as the page's `idOf` gives it (`herdr.id_of`): the branch with
  its round for a name by its branch, the id for a name of before 1.5.0.

## The GitHub sync

- The GitHub sync, `coduck gh sync`, is a part of the integration with gh, and its code is nine modules of its own
  beside `gh.py`: `syncconfig.py`, `syncvalues.py`, `syncplan.py`, `syncdb.py`, `syncstores.py`, `syncgithub.py`,
  `syncrun.py`, `synccommands.py` and `syncsetup.py`. The documentation, the docstrings and the tests call it the GitHub sync, never
  the sync alone, which is that of a state repository with its remote. `gh.py` stays the one module that runs gh
  (rule 580): the modules of the GitHub sync start no process of their own, look no program up and open no
  connection. Git they run through `git.py`, as every module does, and gh through `gh.api` alone, the one function
  they name of those of `gh.py` that start a program or look one up, so that every request to GitHub is one that
  `gh api` carries with the login the user gave gh. The GitHub sync holds no credential: none of its modules names a
  variable that gh reads a token from, or the header `Authorization`. And they import nothing but the standard
  library and CoDuck's own modules. No module of the server imports a module of the GitHub sync, itself or through
  another, and the server has no route for it (rule 581, `tests/test_seam.py`). `syncconfig.py`, `syncvalues.py` and
  `syncplan.py` are pure, as `model.py` is (rule 582): functions of the values they are given, which run no git and
  read no file, no clock, no setting and no database, so that their tests read tables with no repository, no
  database and no GitHub. What one of them needs of the outside, as the home folder, the time or the merger of a
  text, its caller passes in. Their test holds what a search of their source can tell: of CoDuck's modules each
  imports `common`, `model`, `tasks` and those of the three that stand before it alone; of `common` it names nothing
  that runs git or that reads the clock, the environment or a file, as `settings`, `now` and `state_dir` do; and of
  the standard library it imports no module that reads or writes outside the process, as `os`, `time` and `sqlite3`,
  and it names no `open`. What a path that such a module is given would read, no search tells. Since none of the
  three may import `issues`, `syncvalues.STATES` repeats `issues.ISSUE_STATES`, and `tests/test_seam.py` holds the
  two equal.
- What pairs a local issue with an issue on GitHub stands in the issue's own header, the field `twin`, and so do its
  `assignees` and its `milestone` (rules 585 to 589, under "Products, projects, issues and `main`"). The core reads,
  checks, shows and writes the three with no module of the GitHub sync, and none of them names GitHub: a twin holds
  an address. The modules of the GitHub sync read them through the catalog (`Thing.value`, `Thing.items`) and write
  them through the makers of `issues.py` alone, `set_value_change`, where None empties the twin or the milestone,
  `add_items_change` and `remove_items_change`, each over what it read. An issue whose twin cannot be read is
  unusable, so the GitHub sync never meets a twin in another form than `owner/repo#N`. No command sets the
  milestone of an issue, so where it is written by hand is said once, in `docs/issue.md` under "Twin, assignees
  and milestone": in the file of the issue, in a clone of the state repository, and for a folder of files in the
  header of the file; `docs/sync.md` and `docs/reference.md` point there (rule 846).
- The form of a header is a specification of its own, the Issue File Header Specification, version 1 (rules 590 to
  593), since the files of a user's own that the GitHub sync takes follow it: the page `docs/headers.md`, which
  `coduck docs headers` prints, and two files of data that the package ships under `stored/issuefile/1/`.
  `header.schema.json` is the JSON Schema of the fields of an issue file, which the page shows as the file holds
  it; it is given the fields as one object, a field with one value as a string and a list as an array of strings,
  and a file without a header that reads has none. `cases.json` is `{"format": 1, "cases": [...], "files": [...]}`:
  a case is `{name, text, header}`, the header what a reader gives of the text (`present`, `unclosed`, `crlf`,
  `ok`, `fields`, `problems`), with the fields as read also where the header has an error, and a file is
  `{name, base64, why}`, bytes that are no text with the words of `tasks.why_no_text`. The cases stand there alone:
  `tests/statecases.py` reads `HEADERS` from the file, so a change of a reader comes with a case in `cases.json`,
  and a change of what a header is changes the page, the cases and both readers together. No file of `src/` holds
  two hyphens in a row, so every second hyphen of a run in that file is written as its JSON escape. CoDuck itself
  reads neither file: the tests do, and so may another program.
- The watch of a sync of a project hears that an issue was put onto the board or taken off it from `coduck watch`,
  which prints a line for each commit on `main` that changed a project's file (rules 595 and 596): `kind` is
  `project` and `event` is `file`, with the keys of an issue's `file` line, `action` among them, and the project's
  `state`, `product` and `labels` as its file holds them when the line is printed, also for an older change that
  `-s` prints, null where the file is gone or cannot be read (`watch.project_fields`). `-k project` selects these
  lines, `-p` and `-l` hold for them, judged on the project as it is then too, `-i` keeps the lines of the project
  it names, a project being in itself, and the changes made under the caller's name are left out, so that what the
  GitHub sync writes under its own name starts nothing. `watch.KINDS` holds `project`, and `watch.Filters`,
  `watch.tips`, `watch.changes`, `watch.lines` and `watch.run` keep their signatures, since the watch of the GitHub
  sync may drive them itself.
- The comments that the GitHub sync mirrors are the mirrored thread of an issue, kept by the core in format 3 of
  the comments ref (rules 600 to 612, under "Comments on issues and projects"): the mark of the thread, the id of
  each message, the address of its comment that a message holds, and the edit event are the core's, and the GitHub
  sync reaches them through `comments.view`, with `comments.summary` to know which issues have comments at all, and
  through the actions `receive` and `edit` of `comments.act` alone, all in the store of CoDuck
  (`CoduckStore.threads`, `receive`, `posted`, `edited`). The address a message holds is the truth of the pairing:
  a message without one has not been posted, and no database of the GitHub sync decides which comment a message is.
- A sync config is plain data: the TOML of its file as `syncconfig.parsed` reads it, which `syncconfig.checked`
  checks with no repository, no database and no GitHub and reads into a `Config` (rules 620 to 625). The command
  validates nothing with a schema, so the first of those checks, `syncconfig.shaped`, is the schema
  `stored/syncconfig/1/syncconfig.schema.json` written by hand: the two take and refuse the same sync configs, and a
  refusal names the key of the first error that jsonschema finds, which `tests/oracle/test_gh_sync_config.py` holds
  for every case of `tests/syncconfigcases.py`. Change the schema, the checks and the table together. A pattern of
  the schema is read as JSON Schema reads it, the whole string, so a repository with a line ending after it fits
  none, where Python's own reading of the pattern's end lets it pass. Beyond the schema, a sync config is refused
  where a value stands in two rows of one side of an attribute value mapping, a label and an assignee in any case,
  so that two rows that name `bug` and `Bug` on one side name one value twice and the refusal names both
  spellings, while a milestone and a state are compared as written and one row may name a label in two cases
  (rules 810 and 811), where for CoDuck a local value of a state row is none of the seven states, where a path of
  a sync config for files starts with neither a slash nor
  `~/`, where `create_in` holds no `{number}`, the number of the issue on GitHub, without which two issues can get
  one path, since the words of a title can be empty and two titles can give the same words (`{slug}` it may leave
  out), where a path that `create_in` makes is not matched by `glob` or lies in `archive`, where `fields` names
  `comments` for files, and where `fields`, a filter or a mapping names a sync attribute outside
  `syncconfig.BUILT`, the sync attributes this version syncs; `BUILT` is read from the module at each check, and a
  sync attribute enters it with the change that builds it. A registered sync config is read wherever a command
  runs, so a path from the folder a command runs in would name another local issue store there under one key of
  `syncconfig.store_key`, and is refused. Beyond its start a path is compared as written, without a slash written
  twice, a slash at its end and a folder written as one dot: a folder written as two dots and a link stay what the
  text says, since only the file system tells what they name. `create_in` makes a path for every issue, so its
  check (rule 623) makes one of each number of `syncconfig.NUMBERS`, of one digit and of several, with each of the
  words of `syncconfig.SLUGS`, the three forms in which `issues.words` gives the words of a title: letters, nothing
  and digits alone, which the test holds; each must match `glob` and lie outside `archive`. `syncconfig.STATE_ROWS`
  is the built-in table of states, held there because `syncconfig.py` stands before `syncvalues.py` in the order of
  the modules, and `syncvalues.BUILT_IN` is the same table, which the test holds. A registered sync config never
  changes (rule 627): it is known by its name and by `syncconfig.digest`, the SHA-256 of the bytes of its file, so
  what keeps a registered sync config keeps those bytes and reads no others under that name. Two sync configs of
  one local issue store, which `syncconfig.store_key` names, map no value of a sync attribute differently (rule
  626): `syncconfig.clash` gives the first value they do, by what a sync run writes to the other side for it under
  each. A label and an assignee are one value there in every case, and the two sync configs map it alike where what
  they write for it differs in case alone, which a sync run writes nowhere; a milestone and a state are compared as
  written (rules 810 and 811). It compares the rows and the built-in table of states alone: the login that the
  reviewer's name stands for in CoDuck, `username` or the login that gh runs as, is no row, and gh's login is known
  to the caller of `clash` alone, so `clash` does not compare it. The page `docs/sync.md` shows one whole sync
  config with each of the three filters written out (rule 845), which is `THREE_FILTERS` of
  `tests/syncconfigcases.py` byte for byte, a sync config the table holds as taken: change the two together.
- The format of a sync config holds three more keys, and stays 1 (rules 938 to 940), so that a version before them
  refuses a file that holds one, by that key, when it is registered and each time it is read. The schema,
  `syncconfig.SHAPE`, the checks beyond the schema and the tables of `tests/syncconfigcases.py` hold them, and
  `Config` holds what they read as. A sync run acts on all three: on `create_with` and on `select` as rules 938 and
  939 say below, and on a parent issue to create by creating it (rules 941 to 949, under "A project sync can
  create its parent issue" below). `coduck gh sync setup` asks for all three, at lines 1, 3 and 4 of its summary (rule
  929), and its test that builds every sync config of the tables builds those that hold them (rule 809).
  Rule 938: each of the six sides, `github`, `coduck` and `files` of a product sync and of a project sync, can hold
  `create_with`, a table with `labels` alone (`$defs/create-with`, `syncconfig.CREATE_WITH`), a list that `values`
  checks; `[sync]` cannot. Beyond the schema, after the checks of the mappings and before those of the paths
  (`syncconfig.labels_of_create_with`), a label is refused with its own key, as
  `product.github.create_with.labels.2`: where it stands in its list in another case as well; where it is no line
  that an issue holds as written, which is what `issues.line_value` refuses, and a blank at an end, which that
  function would strip (the module is pure and may not import `issues`, so it holds the check itself, with
  `common.CONTROL`); and where a row of `sync.value_mappings.labels` names it on its side, in any case, `github`
  of a row for the side of GitHub and `local` for the local side, since such a label is to be out of the merge of
  labels there and a row would give it a counterpart. A row may name it on the other side. A label of the filter
  of both sides is refused with the key of that value, as `sync.filters.labels.any.1`, where `create_with` leaves
  it without a counterpart: the label itself among those of the local side, or what `syncconfig.counterpart`
  gives for it among those of GitHub. So the filter of both sides is not refused for every value that is spelled
  as a label of `create_with`: one that a row carries to another label on GitHub stands for none of GitHub's side,
  and is taken. The filter of one side may name such a label, which is how a sync config selects what the sync
  created. Where a sync config is at fault twice, the side of GitHub is judged before the local side, a label in
  all three ways before the next, every label of both sides before the filter of both sides, and the values of
  that filter in the order of the file, each for the side of GitHub first; a case of `BEYOND` holds each of
  these, and one each that the check comes after rule 622 and before the paths. `Config.create_with` holds the
  labels by `github` and `local`, none for a side that names no `create_with`. They are no sync attribute:
  `syncconfig.BUILT` does not judge them, and a sync config whose `fields` leave `labels` out names them all the
  same.
  What the sync does with them is the same rule, and `tests/oracle/test_gh_sync_create_with.py` holds it. The
  labels are given at a create and nowhere else: `syncrun.sending` adds those of `github` to what a new twin is
  created with, in the one request of its create, and `syncrun.arriving` those of `local` to what a new local
  issue is made with, in CoDuck and for files, both also where the sync config does not sync `labels`. The first
  entry of the create in the sync log holds them, and the failure of a create stays by the form that holds them.
  A pair that the sync found gets none, and `Run.adopt`, which finishes a create that an earlier sync run began,
  sends nothing. Such a label has no counterpart: the attribute value mapping of labels holds a row of that label
  alone, with nothing on the other side, before every other row (`syncrun.without_counterparts`, as
  `syncrun.without` makes one for an assignee that GitHub cannot take), so that by rules 637, 638 and 641 a label
  of that name, in any case, is carried in neither direction, removed from neither side and no difference
  between two sets of labels; `syncvalues.py` knows nothing of the key. The sync base of labels so holds the
  label in the half of its own side while its issue holds it, and never in the other half: a new pair has that
  sync base from the transaction of its create, since two sets that differ only in values without a counterpart
  are equal; where a person takes the label off, that half moves and nothing is written, so no sync run puts it
  back; and it is no conflict, no open item and no line `stays local`, also in a pair with no sync base. Nor does
  it keep the other labels of its issue from being merged: where a sync run finishes a create that an earlier one
  began and the twin holds another label since, the sync base of what the twin was made with (`syncrun.as_made`)
  holds the label of `create_with` in the half of GitHub alone and the counterparts of the other labels in the
  local half, so that the local labels read as changed and are written, as they are without the key.
  The labels that are out of the merge are those of the local issue store, not of one sync config, since every
  sync config of a store merges the same pairs by one sync base (rule 626): `syncrun.out_of_merge` gives, for
  each side, the labels that the sync config itself and every registered sync config of its store name under
  `create_with`, but for one that is retired and one whose file does not read as registered, for which no sync
  run is made. A local issue store has that one mapping of labels, whatever reads it for one of its sync configs:
  `Sides.maps`, by which a sync run and its plan merge a pair and create an issue; the lists of a look
  (`asked_of`, `item_queries`) and what a look takes from the database (`kept_issues`, `kept_items`), which read
  the labels once for a command (`Sides.out_of_merge`); the sets of `coduck gh sync list` (`sets_as_last_read`),
  for which `holding` reads them once for each store; and `syncrun.differences`, by which `coduck gh sync diff`
  compares a pair. So a label reaches the other side or not by no order in which sync configs run, and a look
  and `list` select as the plan does. `syncrun.maps_of` has no default for these labels and takes none from the sync
  config by itself: every caller names those of the store, setup among them, where it counts what the first sync run of
  a project
  that is not made yet would bring in (`Setup.plan_of_a_new_project`), for a sync config that is not registered.
  `syncrun.registration` checks two sync configs of a store against each
  other with `syncconfig.label_at_odds`, through `syncrun.labels_alike` and in the words of `alike`, after
  `syncconfig.clash` and before GitHub is asked: of
  two sync configs of a store that are not retired, neither gives a counterpart to a label that the other names
  under `create_with`, by a row of its labels that names the label on that side, in any case, or by a value of
  its filter of both sides that stands for it there, which is what `labels_of_create_with` holds one sync config
  to; the words name the label with its side and are the same whichever of the two names it
  (`syncconfig.label_clash`), and two that name
  one label are not at odds. `label_at_odds` also says what of the new sync config holds the label, its
  `create_with`, its filter of both sides or a row of its labels, and the refusal holds the part of the sync config
  for it (`syncrun.HOLDS_LABEL`, rule 929): where a new issue is created, a filter, or its values. A sync config that
  takes the place
  of another is handed nothing for the key (`handed_over`): the sync base of labels is the store's, and a retired
  sync config gives no label. A plan says what a new issue gets: `syncplan.plan_json` holds `create_with`, the
  labels of each side as lists in the order of the file, only where the sync config names labels, so that the
  document of every other sync config has the keys it had, and `syncplan.summary_lines` prints, after the line
  of the creates and before that of the relations, one line for each side on which the plan creates an issue and
  for which the document holds labels, GitHub first. The filter of a side compares a label as it is written
  (`syncplan.plainly`), so one by such a label selects what the sync created there, and a twin that lost the
  label leaves that sync set as any twin does. Nothing asks GitHub whether a repository has the label, as for any
  label that the sync sends.
  Rule 939: `[sync]` can hold `select`, one of `syncconfig.SELECTS`: `both`, `local`, or `github`, the side of
  GitHub, by the word that every other key and every command names it with. Another value is refused with the
  key `sync.select`, in the form of `text_merge`, and so is `remote`, a word that the documents keep for the
  remote of a state repository. `Config.select` holds it, `both` where the key is left out.
  What the sync does with it is one thing, said in `syncplan.sets`: on the side that selects nothing, the local side
  with `github` and the side of GitHub with `local`, the sync set holds only issues that have a counterpart. With
  `github` the local sync set holds, of the local issues that pass the filters (`syncplan.passes_locally`), those whose
  twin field names an issue, which `syncplan.selected_locally` says for one local issue; with `local` the sync set of
  GitHub holds, of the issues that pass (`syncplan.selected_on_github`, which stays the test of the filters alone, since
  what reads the database with no local issue store at hand asks it), those that a twin field of the store names, the
  twin of a file that is no issue file and whose pair the pairs cache keeps among them. Every other set and every step
  of a plan follow from the two sync sets as they did, with no branch for `select`. The pairs that a sync run merges are
  those of `both`, since an issue of a pair has a counterpart and so is in its sync set under every value: a pair is
  synced in both directions, its comments, its place in a project and its relations among it, while one of its issues is
  in a sync set, and leaves once neither is, so the filters of the side that selects nothing say which paired issues of
  that side keep their pair, the default of the local filter for `inbox` and `proposed` among them. No issue of that
  side is left to get a counterpart, so no plan holds a create for one, whatever `since`, the cap on creates and a try
  again say. Nothing is then created on the other side, the one that selects, so `create_in` of that other side is taken
  and not used: that of `[product.github]` with `github`, and that of the local side with `local`; `create_in` of the
  side that selects nothing says as ever where an issue that comes over is created. `create_with` of that other side
  is taken too, with no branch for it: its labels go to no issue, not even to one created on the side that selects
  nothing, and are out of the merge of labels as ever (rule 938). A relation between issues brings no
  issue into a sync set, as before. In a project sync the two sync sets are the board and the items or sub-issues, so
  `select` governs the issues without a counterpart there too, and the pair of the project, which is in no sync set, is
  merged whatever it says.
  The issues of that side that pass, have no counterpart and were last changed on or after `since` are not
  selected: `Sets.unselected` holds them, in none of the five sets, and nothing but the document and the lines of
  a plan reads it. Such an issue is in no step and no open item, is not skipped, and changes no exit status.
  `syncplan.plan_json` names them under `not_selected`, a local issue as `local` and an issue on GitHub as
  `github`, after every other key, exactly where `select` is not `both`, an empty list where there is none, so
  that the keys of the document of a sync config that names no `select` are what they were; and
  `syncplan.summary_lines` counts them in a line of its own after the line of the creates and those of
  `create_with` and before the line of the relations, `N local issues stay without a twin: this sync config selects
  issues on GitHub alone.` or `N
  issues on GitHub stay without a local issue: this sync config selects local issues alone.`, and prints none
  for none. A report holds neither. `coduck gh sync list ISSUE` reads the sets, so it names no set of a sync
  config for an issue that it does not select.
  A look keeps to that. What it asks GitHub about the assignees and the milestones of local issues
  (`syncrun.may_send`) and what starts a sync run of a watch (`syncrun.heard`) go by `selected_locally`, so
  neither is done for the sake of a local issue without a twin under `github`. With `local` a look reads its
  lists as with `both` and takes from the database every issue that passes the filters
  (`syncrun.kept_issues`), though none of them gets a local issue: the count of a plan is then that of every
  such issue at each look, and not of those that changed since the last. The failure of a create, which the
  store keeps for the local issue under no sync attribute and which every sync config of the store reads, is
  none of the World of a sync config that does not have that issue in its local sync set, and neither is a try
  again of it (`syncrun.left_to_another`, in `looked`): both are left to a sync config that selects the issue, as
  those of the pair of a project are left to the sync config that pairs it (rule 879). The rule asks
  `selected_locally` and not the value of `select`: it holds for a sync config with `github`, which selects no
  issue without a twin, and as much for one of any value whose product, board or filters do not hold the issue.
  Else such a sync config would hold an open item for an issue that it never gives a twin, and its sync run would
  take the try again away from the one that creates it. Where no sync config of the store selects the issue, as
  after one with `github` took the place of the one that tried the create, the failure and a try again of it
  stay in the database and are in no World: no sync run makes an open item of it or ends with another exit
  status for it, the retired sync config keeps the open item that its last sync run left, and `coduck gh sync
  retry` takes the issue and its choice waits. The sync config that selects the issue later
  judges the failure as one it kept itself: it stays while what would be sent is what was sent, and a try again
  that waits has the twin created. The failure of a local issue that cannot be read is left to none, and stays
  no more, as before. The pair of a project is no issue and in no local sync set (rule 878), so the rule does not
  hold for it: the failure of the create of a parent issue that the sync creates (rule 941), and a try again of
  it, are of the sync config that pairs the project under every value of `select`.
  `coduck gh sync new` checks `select` against no other sync config of the store: sync configs have no order
  (rule 666), and two that select on different sides give no issue two counterparts, since a local issue without
  a twin is in the local sync set of the one that selects it alone, an issue that came in holds its twin from the
  commit that made it (rule 662), and an open create of one holds the issue back from the other (rule 669).
  `coduck gh sync new -r OLD` hands nothing over for it: the pairs are the store's, and an open create of the
  sync config that is replaced refuses the replacement as ever (rule 825). Its checks are those of every sync
  config, that the login may write issues in the repository of `create_in` among them, but for the agreement to
  a public repository, `-y`, which is about what the sync config writes on GitHub. With `github`, which creates
  no twin, that is the repository whose issues it syncs (`Registration.repo`: `repo` of a product sync, also
  where `create_in` names another, and for a project sync, which names none, the repository of `create_in` as
  ever), and the refusal names it as the one `whose issues the sync config writes`; otherwise it is the
  repository of `create_in`, `in which the sync config creates twins`.
  `tests/oracle/test_gh_sync_select.py` holds all of this.
  Rule 940: the side of GitHub of a project sync names one thing: a GitHub Project, a parent issue (rule 873), or a
  parent issue to create, which `create_parent_under`, an issue in the form of `parent`, `create_parent_in`, a
  repository, or both name (`syncconfig.PARENT_TO_CREATE`). The schema says so with `oneOf` over `project`,
  `parent` and an `anyOf` of those two keys, and the checks by hand with `syncconfig.one_thing_on_github`, which
  `syncconfig.table` runs where it checks `one`, so that the two name the same key: a side that holds none of the
  four keys, or `project` or `parent` beside another of them, is refused with the key `project.github`, in words
  that list the keys it holds, where the words were `holds one of project and parent` before. `create_in` can be
  left out beside a parent issue to create. `Config.create_parent_in` is the repository in which the issue is
  created, the key of that name or else the repository of `create_parent_under`; `Config.create_parent_under` is
  the issue under which it is created, None where the sync config names none; and `Config.create_repo` is
  `create_in`, or else that repository. With `[project.files]` it is refused as `parent` is, with the first of
  its keys (`syncconfig.a_parent_is_of_coduck`). `Config.pairs_with_issue` is the one property that says whether a
  sync config pairs its project with an issue, true for `parent` and for a parent issue to create: what must know
  that before a store is read asks it there, as `syncplan.own_project`, `CoduckStore.project_local`,
  `syncrun.own_pairs`, `paired_projects`, `holding` and `differences` do, and never whether `parent` is set.
  The file of a sync config that names a parent issue to create names no issue, so its parent issue is the issue that
  the twin field of its project names, and `Config.github_root` is None while that field names none.
  `syncrun.with_parent` is the one reading: it gives such a sync config the issue of the field as `Config.parent`, and
  none for a field that is empty or names no issue, and gives every other sync config as it is. Every command reads the
  sync config so: `at_home` for a plan, a sync run and a turn of a watch; `registration` for the checks of `new`;
  `holding`, with the twin of the project as the store read it, for `coduck gh sync list ISSUE`; `pairing` for the
  refusal of rule 876, since such a sync config pairs its project with whatever issue the field names; `looked` at every
  look, with the field as it reads it then, from where the command holds the sync config so (`Sides.read_with`), so that
  a field which was written or emptied since the command started holds; `as_last_paired` for `coduck gh sync list`,
  which reads no state repository, with the issue that the pairs cache pairs the project with; and `Setup.others` for
  the sync configs that `coduck gh sync setup` holds a new one against, with the field as its catalog reads it. From
  there the sync
  config is a project sync with a parent issue, and rules 873 to 895 hold with no second code path: the functions of
  those rules, which act on a parent issue that is there, read `Config.parent` and `Config.github_root` alone and never
  `create_parent_in` or `create_parent_under`. The functions that read those two are the ones that decide which issue
  the parent issue is, or what to do and to say while there is none: `with_parent`, `as_last_paired`, `record_of`,
  `no_parent`, `registration`, `handed_over`, `github_side` for its words, `CoduckStore.twin_of_project`,
  `syncplan.parent_steps`, `syncplan.awaits_link` and `syncplan.awaits_parent`; and `listed_side`, `read_side`,
  `syncplan.create_steps`, `syncplan.membership`, `Run.carry` and `Setup.takes_the_place` ask `awaits_parent` whether
  there is none. Add a
  function that must know of the key to that list, and keep the key out of every other.
  `CoduckStore.twin_of_project` gives
  the project of such a sync config the twin that its field names and nothing else, whatever issue the sync config was
  read with. `record_of` writes no field for it: it takes an empty field, which the create of the parent issue writes,
  and a field that names an issue, whoever wrote it, so that a field set by hand names the parent issue and nothing is
  created or linked; and it refuses a field that names anything else, as a GitHub Project, in `ANOTHER_TWIN`, with the
  words of `github_side` for what the sync config names. Once the pairs cache pairs the project with an issue, that
  refusal is `PAIRED_BEFORE`, which names the issue and `coduck project set PROJECT twin ADDRESS` in the place of the
  command that empties the field: a sync run after an emptied field creates a new parent issue, and no refusal sends
  the user there while one is paired.
- One sync attribute of one pair is merged by `syncvalues.merge`, a function of its own values alone (rules 643 to
  653): the local value, the value on GitHub and the sync base. The base keeps both halves (`Base`), the value each
  side held when the two were last equal, and each side is compared with its own half, so nothing is ever translated
  back: where several local values map to one value on GitHub, as `todo` and `paused` to Todo, the base says which
  of them the local issue held, a change among them writes nothing and moves the local half alone, and a write takes
  the first value of its row. Which values mean the same is said in one place, the `ValueMap` that
  `syncvalues.value_map` makes of the rows of the sync config (rules 635 to 642): those rows come before the built-in
  rows, each built-in row without the values a row of the sync config names, and the same string on both sides
  counts as a built-in row for each label, assignee and milestone. A value left with no counterpart takes no part in
  the merge: it is never written to the other side, never removed from its own, also not by a value written over
  it, and it is named once, in `Merged.unmapped`, by the merge that takes it into the base. Only the half of its own
  side takes it. The half of the other side stays, so what that side changed while the value stands, which was written
  nowhere, is no part of the base and stays a change: once the value with no counterpart goes it is equal to what
  comes after it or a conflict with it, and nothing is written over it without the user's choice. A pair with no base
  has no half to keep, and its base takes both values. On GitHub a state is the id of an issue status, which a row is
  bound to by the id its name had when the list of the repository was first read, or one of the words of
  `syncvalues.PLAIN`, open or closed with a reason, where the repository or the issue has no issue status, a
  repository whose list holds none among them; a state is written as an id wherever the repository has issue statuses,
  and never as a duplicate. A value is compared, kept as the base and written in one form, `syncvalues.form`: a text
  with its line endings made equal and no blank lines at its two ends, the blanks at the end of a line kept, and a
  title with each run of blanks made one, a blank being a space or a tab and no other white space. The outcome of a
  `Merged` says which sides are written, since a value written can be None, a milestone taken away: `push`, `pull`,
  and `merged` for both, whatever was merged. Of the merges that write nothing, `both`, `moved` and `equal` say that
  both halves of the base move, one or none, and `equal` is also the merge of a change that waits behind a value with
  no counterpart. `Merged.merged_text` is the merge by lines and nothing else, so a text was merged by lines and
  written exactly where an outcome that writes has it. A conflict and a merged text that waits write nothing and leave
  the base as it is until the user's choice (`Taken`) settles them, and a choice is read only where the merge would
  leave such an open item; labels and assignees merge as sets, one value at a time, and never conflict in a pair that
  has a base. The module runs no git: a text is merged by lines through the `Merger` passed in, asked only where both
  sides changed the text of a pair that has a base.
- GitHub knows a label and a login without regard to the case of their letters, so the names of labels and the
  logins of assignees are compared that way, by `str.casefold`, in one place, `syncconfig.folded`, and every other
  value as it is written, a milestone and a state among them, since nothing is known of how GitHub compares the
  title of a milestone (rules 810 and 811). `syncconfig.CASELESS` names what is compared so: `labels`, `assignees`
  and the `author` of a filter, a login too. The function stands in the first of the three pure modules, so the
  checks of a sync config, the attribute value mappings, the merge and the filters all call it, and no other
  function of the three changes the case of a letter, which the test holds: a change of how a name is compared is
  made there alone. A local label and a label on GitHub that differ in case alone are the
  same label, and so are an assignee and a login, the reviewer's name among them. A `ValueMap` of `labels` or of
  `assignees` counts them as the same, a row holds for every spelling of the values it names, and a value that no
  row names is written to the other side in the spelling it has. The merge of a set writes nothing for a
  difference of case alone: a side added a name where its half of the sync base holds that name in no case and
  removed one where it holds the name in no case itself, each side keeps its own spelling, which the half of its
  side takes, and what one side removes is removed on the other in the spelling it has there. So the label that
  GitHub attached in its own spelling after a write is no change made on GitHub. Two local labels that differ in
  case alone are one label for GitHub: it is written there once, in the spelling that sorts first, taking one of
  them away locally removes nothing while the other stands, and removing the label on GitHub takes both away. The
  local side holds each spelling it is given, so nothing is made one there. A merge given no map for labels or
  assignees compares them so all the same, by the map of no rows, as for a twin in a repository of which the World
  holds no attribute value mapping. An answer of GitHub to a write is
  compared with what was sent by `syncvalues.as_sent` (rule 812): each in its form, labels and assignees as the
  same names without regard to case, every other value as it is written. A sync run compares an answer with what
  it sent through that function alone, so that the label GitHub attached in its own spelling fails no step: in
  `Run.write`, which then keeps the twin in the spelling of GitHub, and in `syncrun.holds`, by which the next sync
  run finds the write of labels or assignees that an earlier one left open made. What a local issue store reads
  back is compared in its form, as written.
- The plan of a sync run is a function of its World alone (`syncplan.plan`, rules 655 to 669): the local issues of
  one local issue store, the issues on GitHub that a look read, the pairs of that store in the pairs cache, the
  attribute value mappings of each repository, the choices of the user, the failures that stay and what the open
  steps of other sync configs name. It reads nothing and writes nothing, so that `plan` shows what `run` would do,
  and the sync run that builds the World takes the steps in the order the plan gives them (rule 668): the edits of
  the pairs cache, the creates on GitHub, the creates of local issues, then each pair by itself, then the project
  of a project sync, then the parent of each pair of a sync config that syncs the children of an issue (rule
  905), then the comments. The twin fields are the truth (rule 657): a local issue and an issue on
  GitHub are a pair exactly when the field of the local issue names the issue on GitHub, which `syncplan.read_pairs`
  reads by the seven rows of the design, the first that fits holding, as the table of `tests/syncpaircases.py`
  gives them. The pairs cache makes no pair and keeps none that no field names, but for a file that is there, is no
  issue file and has no twin field that can be read; it adds the sync base and where each local issue was, by which
  a renamed file keeps its pair. A sync run plans for its own local issue store alone (rule 655). Local issues
  that name one twin are in no set, with that twin (rule 656). A twin is one issue on GitHub, so it is named twice
  also where one field names it by the address it had and another by the one it moved to, which the reading of a
  World knows (`syncplan.read_world`), and where a field names the twin of a pair that the pairs cache keeps for a
  file that is no issue file. Nothing of the pairs cache changes for a pair that holds such a twin with a local
  issue that names it or that is not there; every other pair that no field names is dropped, also where it holds
  that twin or one of those local issues. So the edits and the creates of a plan never leave a local issue or a
  twin in two pairs, which `tests/oracle/test_gh_sync_pairs.py` holds for every case of the table. An issue gets a
  counterpart only while it has none (rule 662), a pair is merged where one of its two issues is in a sync set
  (rule 663), and a pair without a sync base writes nothing where its issues differ (rule 661). An issue on GitHub
  is in the sync set by the address it has now and by the attribute value mappings of the repository it is in: the
  filter of both sides passes it where it holds a value that the mapping counts as the same as a local value the
  filter names (rule 667), while the GitHub filter is compared with the values an issue read on GitHub holds.
  Every filter, that of both sides, the local one and the one of GitHub, names a label and a login, of an assignee
  or of the author of an issue, without regard to case, as the merge compares them and through the same
  `syncconfig.folded` (rules 810 and 811): a local issue labelled `bug` and its twin labelled `Bug` pass the same
  filter, so the two issues of a pair never fall into different sets over the case of a letter, also where the
  World holds no attribute value mapping of the twin's repository. A state, a milestone and a project a filter
  names as they are written. A
  plan knows no issue status by its name, so the sync run that builds the World gives the `state` of that filter
  in those values, the ids of issue statuses or the words of `syncvalues.PLAIN`, and a filter that still held the
  names would pass no issue. The local keys and the addresses have one order, a run of digits read as its number
  and two keys that tie by it taken by their text, so that a plan never follows the order in which its World holds
  its issues. A step of a create holds where it creates and no values, which the sync run takes from the side it
  reads just before it creates. Each kind of step is a part of its own that `plan` calls, as `membership_steps`
  and `comment_steps` are, and the words `conflict`, `waits` and `merged` stand in the sync log alone: a plan
  holds the first two as open items, and what moves a sync base without a write is no step either, which
  `syncplan.merges` gives, so the sync run takes those sync bases from it.
- What the GitHub sync keeps on a machine lives in `gh-sync/` of the state folder (`syncdb.home`), the machine's as
  the folders of runs are and of no state repository, whichever is current and whether there is one (rule 675): one
  SQLite database, `sync.db`, for every sync config and every local issue store, which `syncdb.Db` alone opens, and
  beside it the sync configs as registered, `configs/NAME.toml`, the lock of a sync run, `lock`, and the folder of
  open items, `open/NAME/`. `syncdb.py` runs no program, reads no state repository and loads no module that reads one,
  so that a user who syncs files needs neither a state repository nor git for it. No backup, upgrade or migration
  takes or touches that folder (rule 676): `coduck state backup`, the backup that `coduck upgrade` takes, which is the
  same function, and `deploy/backup.sh` copy named files of the folder of a state repository alone, and nothing backs
  the database up. Losing it is accepted and costs the sync log, the sync bases, the choices not written yet with the
  time up to which each sync config read GitHub, and the pair of a file whose twin field cannot be read;
  `deploy/install.md` says so. The database has a format, its `user_version`, `syncdb.FORMAT`, 1 today: opening it
  brings an older one to this format step by step in one transaction (`syncdb.STEPS`), with no command of the user's,
  and refuses a newer one, which it leaves as it is. A change to what the database holds is a new step and a new
  format, never a change of a step that was released, and a new format of a sync config brings the registered ones
  along as such a step does, since nothing else migrates what the GitHub sync keeps. Whoever makes or raises the
  database holds an `fcntl` lock on its folder meanwhile, since SQLite fails the change to a write ahead log at once
  where two processes make it; a database that stands takes no lock. It keeps a write ahead log, so that a writer
  never keeps a reader out. The sync log, its table `log`, only grows (rule 677): triggers refuse every UPDATE and
  DELETE on it and every INSERT that would take the place of an entry, as an INSERT OR REPLACE, for which SQLite
  fires no trigger of a DELETE, for any connection; a step is the entries that share its `step_id`, the largest so far
  plus one; `begin` writes the first entry and `note` each next one, which repeats what the last one held but for what
  it is given, a value after of None among it, which is a value, as where no milestone is left; an entry says of its
  step one of `syncdb.RESULTS`, and any other word is refused; and what became of a step is read from its last entry
  alone, a step being open while that says neither `done` nor `failed`, whatever an earlier entry says. Since no entry
  ever leaves the log, it holds no text: `begin` and `note` keep a value of the sync
  attribute `text` as the number of its lines and its digest, as `syncvalues.described` gives them. Writes of several
  tables that must hold together, as the entry that says a step is done and the pair it leaves, are made inside one
  `Db.transaction()`, of which every writing method called inside is a part. An interrupt that arrives as an outermost
  transaction ends can leave the block with the transaction neither committed nor undone, since Python raises it
  before the block is resumed: the transaction is then undone when the database is closed, as SQLite undoes what was
  not committed, so the database holds what was committed before it and nothing of it, and the next sync run finishes
  a step that it left open. Python throws such a block away later, and after `Db.close` the block touches the
  connection no more (`Db.closed`), so that nothing is printed on standard error: in a watch, whose `Told` ends its
  transaction through this one and closes its database after every sync run, and in every other command. One sync run
  goes at a time on a machine (rule 678), through `syncdb.lock`, an `fcntl` lock on `lock`, which holds nothing and
  which the thread that holds it takes again; a command that only reads takes no lock and reads what was committed,
  also while a sync run has a transaction open. The issue statuses of each repository are kept as they were last
  listed, with id, number, name and category (rule 679), and a sync config stays bound, in `config_statuses`, to the id
  that the name of a status had when it was first read: at registration for the repository it names, and through `bind`
  for another one when a sync run first meets it, which never replaces a binding that exists. A registered sync config
  never changes (rule 627):
  `register` refuses a name that exists, retired or not, and one that differs from a registered name only in the case
  or the form of its letters (`syncdb.folded`), on every machine alike, since a file system that ignores those, as
  that of macOS, would keep the two in one file; it writes the file before the row, inside the row's transaction, so
  that a stop leaves no row without its file, and `config` refuses a sync config whose file is gone or no longer has
  the digest it was registered with.
- Every request of the GitHub sync is one call of `gh.api` (rule 685): `gh api` with its option `-i`, the method,
  each header and the body as JSON on standard input, run as the user's own gh with the user's environment and
  stopped with its group after `API_SECONDS`. It answers what GitHub answered, the status of the status line, the
  headers and the body, whatever gh ends with, since gh ends with 1 for an answer of 304 and for one of 400 or more
  and prints the answer all the same; only a gh that could not run, ran out of its time or printed no status line
  got no answer (`Unreached`), but for one that ended with 4, which has no login (`NoLogin`, rule 827).
  `syncgithub.GitHub` builds every request and reads every answer, and sends nothing
  but the requests its methods name (rule 697). None deletes an issue, a comment or an item of a GitHub Project,
  the only removals being those of a label and of assignees of an issue, and none transfers an issue (rules 686 and
  687). None takes a sub-issue from the parent it has: no request names `replaceParent` or `replace_parent` (rule
  875), which the stand-in takes for no request of the GitHub sync and the check after every test names. Labels and
  assignees go as additions and removals and never in an update (rule 695). A create names no issue status and no state,
  and an issue status is written by its node id in a request of its own, which
  `set_status` sends only for one that the issue statuses it read or was given with `known` name: one of the
  category duplicate, and one that no list names, whose category it cannot tell, are refused before they are sent
  (rule 696). That list of requests is kept twice, built in `syncgithub.py` and answered in `tests/ghapi.py`,
  which answers anything else 400 and notes it as unknown, and notes as well a start of `gh api` whose arguments
  it does not take and a request it fails on, which the side of GitHub would read as a failure that goes away;
  after every test, each request that came to a stand-in for GitHub must be one the GitHub sync may send, and
  none of those two (`ghfixtures.checked`). Change the two together, and give a new request its place in both.
  The stand-in knows a label and a login without regard to case, as GitHub does (rule 814): a label added to an
  issue, in an add or a create, in another case than the repository has it in is the repository's label, one
  that the repository has in no case is created with the spelling given, a label is taken off an issue by its
  name in any case, and a login is assigned, taken away and listed in any case and answered as its
  account spells it. Of these the trial on GitHub saw two: an add of `Kind-Docs` attached the repository's
  `kind-docs`, and a read of the label by the name `Kind-Docs` answered `kind-docs`. A later trial saw two more: a
  create with a label that the repository lacked was taken, and GitHub made that label, and a list of issues
  asked for a label in another case held the issues that carry it. That a label is taken off an
  issue by its name in another case follows from that read and was not seen; the GitHub sync does not rest on it,
  since the merge removes a label in the spelling that GitHub holds. Of a login in another case two things were
  seen on GitHub since (rule 841): an add of assignees with a login in capitals assigned the account, and the
  question whether the login in capitals can be assigned, `GET repos/OWNER/NAME/assignees/LOGIN`, answered 404
  where the login as its account spells it answered 204. So the
  stand-in answers that one question exactly in case, and gives the list of the logins that can be assigned,
  `GET repos/OWNER/NAME/assignees`, each as its account spells it, by pages. What a test makes or changes there
  as a colleague would goes by the same rule, so the stand-in never holds a label in two cases.
- A request that fails is `Passing` where the failure goes away by itself, a gh that got no answer, a status of
  500 or more, 429, and a 403 or an error of GraphQL that names a rate limit, and a `Refusal` with the status and
  GitHub's words for any other. What GitHub refused with 200 and an error is said without a status, which GitHub
  never gave (rule 924). GitHub answers so a request of its GraphQL API that it refuses, and the status of such a
  `Refusal` is the one that the type of its error stands for (`syncgithub.REFUSED`, 422 for any other), by which
  the sync judges it as it judges every refusal: it is not `stated`, and its words are `GitHub refused:` and what
  GitHub said, with no number. `GitHub.asked` alone makes it, for an answer that `sent` passed, so one below 300.
  Every other refusal is `GitHub answered STATUS:` and its words. That is one that came with its status: every
  one of the REST API, and a request of the GraphQL API that GitHub refused with a status of its own, as 401 or
  403. And it is one that the sync makes itself, with the status by which it judges it and words of its own: of
  an answer of 200 that does not hold what was asked for or what was sent (`GitHub.blocked`, `parent_of`,
  `project`, `items`, `items_of`, and the read back after a step of a project or of a parent in `Run`), and of a
  write that is never sent (`GitHub.set_status` for an issue status that no list names or that needs the issue
  it duplicates, `Run.send` for a sync attribute that this version does not write, and a milestone that the
  repository lacks). Those keep the words they had: GitHub refused nothing there, and gave no such status
  either. `Refusal.said` gives either form, and every place that words a refusal takes it from there: the answer
  of a step that failed, in the report and the sync log, and the refusal of a command that could not read or
  reach what the sync config names. Which refusals stay, which pass and which are tried again is as it was. An
  answer that a method reads is neither: the 304 of a tag (`changed`, `issue`),
  the 301, 403, 404 and 410 of a read by number, which `issue` answers as `moved`, `unreadable` and `gone` (rules
  688 to 690), and the 404 of a login that cannot be assigned. A transfer shows as a 301 or, since gh follows
  GitHub, as an issue of another repository than the one asked for; two addresses that differ in case alone are
  one issue, since GitHub reads an owner and a repository without regard to case. A write whose answer is the
  issue at another place wrote nothing and is a `Refusal` of 301, as GitHub's own 301 for a write is; whether gh
  follows that answer for a write as it does for a read was never seen. A pull request, which GitHub answers
  where an issue is asked for by its number, is `unreadable`: the GitHub sync reads and writes none. The state of
  an issue on GitHub is the node id
  of its issue status, which GitHub's GraphQL API names, while the answer for an issue names it by a number of
  GitHub's REST API and by its name: `GitHub` keeps the issue statuses of each repository, which `known` seeds,
  reads them with one request the first time an issue names one and once more for each one the list lacks, and
  gives what it read anew with `listed` (rule 679). GitHub's GraphQL type of an issue status has no number, its
  field `databaseId` being one that GitHub refuses a query for as a whole, so the request asks for none, a
  `Status` that was read holds none, and the issue status of an issue is found in the list by its name, the one
  thing the two answers share (rule 813). A rename breaks no row of an attribute value mapping, since the list
  that lacks the new name is read again and the node id stays; until it is read again, a new issue status that
  took the name of a renamed one is taken for that one. The stand-in refuses a query that names the field as
  GitHub does. An issue without an issue status has a word of `syncvalues.PLAIN`. `paced` wraps the call so that
  the request after a write starts no sooner than the pause, a query of GraphQL being no write (rule 694);
  `syncgithub.py` stands before `syncrun.py` in the order, so the pause comes as a function and no constant is
  imported.
- A list on GitHub is read page by page, and the address of each page after the first is GitHub's to give
  (`GitHub.answers`, `next_page`, rule 691). The first request of a list carries its query and names no page, and
  each one after it carries the query of the address that the `Link` header of the answer before it marks
  `rel="next"`, as GitHub wrote it, with the path of the first request, since the address names the repository by
  its number. `syncgithub.py` counts no pages and builds no cursor, so only that address moves a read on: an answer
  whose next address holds a query already sent in the same read of the list, as a cursor that does not move, is
  a `Refusal`, where it would otherwise be asked for without end. That holds for every list it reads: the issues
  that changed, the issues a login created, the milestones, the logins that can be assigned and the comments of an
  issue. GitHub names the next page of the list of a repository's issues by a cursor, `after`, and writes a page
  number beside it that it counts on from the request: `page=2` in the first answer, the number after the
  request's in an answer to a request that named one, and none in an answer to a request with a cursor alone.
  After the next page such an answer names the page before, under `before`, and the answer for the last page
  names that one alone. A cursor gives the same page whatever page number stands beside it, and a page number
  with no cursor deep into a long list is answered 422, `Pagination with the page parameter is not supported for
  large datasets, please use cursor based pagination (after/before)`. All of that was seen on a repository of
  26,000 issues and pull requests, where page 250 was refused so, one cursor gave its page with `page=250`
  beside it, with `page=3` and with no page number alike, and `answers` read the whole list in 265 requests, each
  issue and pull request once. A cursor of GitHub holds the update time and the id of an issue, for `after` those of the last issue of
  the page before, so the page after it holds what comes after that issue when the request comes; that follows
  from what the cursor holds and was not seen on a list that changed between two requests. The stand-in pages
  that list in this way, for the issues that changed and for those a login created, with cursors that hold the
  time the list is sorted by and the number of an issue, and answers every page number above 1 that comes with no
  cursor with that 422, whatever the length of the list; its other lists name the next page by its number, and
  how GitHub names theirs was not seen. It takes a request for a list only as the GitHub sync sends one:
  with no page number, or with what an answer named as the next page, a number above 1 and, for the list of
  issues, a cursor.
- The list of the issues that changed comes oldest change first, so a change puts its issue at the end of the
  list, and `changed` holds the two things that follow from that (rules 691 and 692), for the whole list and for
  one that is asked with a selection alike (rule 850). A first page that is full
  stays as it is whatever changes after it, and its tag would be answered 304 for a list that changed: a `Listing`
  names a tag only where its first page held fewer issues than a page takes, and the look after a longer list
  sends none and reads every page. And an issue of a page already read that changes before the last page is read
  goes to the end of the list, after the cursor of every page read, and so comes twice: the list is then read
  again from its first page with no tag, `READS` times at most, after which the look is `Passing`. A cursor
  keeps its place by the issue it holds, so a change, a deletion or a transfer between two pages puts no other
  issue out of reach, as it did under a page number, where it moved the first issue of the next page into a page
  that was not read again. The time a look read up to is one minute before the newest change
  that it listed (rule 693), kept for what its lists were asked with (rule 851). Where a look read several lists,
  which it reads one after another, the seconds that reading them all took, rounded up, come off that time too
  (`looked`): the newest change of a later list can be later than the moment an earlier list was read, and an
  issue that entered that earlier list in between is in no list of the look.
- The cost of a look of a product sync follows its sync set, never the size of the repository or how much changes
  in it (rules 850 to 853). Every look, the first and every later one, asks the list of the repository's issues
  with what the sync config can select (rule 850): `syncrun.selections` builds a `syncgithub.Selection` for each
  list from the GitHub filter and the filter of both sides, in the parameters that GitHub's list takes, `labels`,
  `milestone`, `assignee`, `creator` and `state`, and `changed` sends it beside the time, which is the later of the
  time the sync config read up to and the start of the day `since` of the sync config (`sent_since`). The one law:
  together the lists never lack an issue that changed since that time and that `syncplan.selected_on_github`
  passes. The plan applies the filters itself, as before, so a selection may pass more than the filters and never
  less, and a field that cannot keep the law is not sent: the labels of the filter of both sides where a local
  name has no single counterpart on GitHub (`syncvalues.ValueMap.githubs_of`, which names exactly the values that
  `same` counts as the same, `syncrun.counterparts`), a choice of labels with a name that holds a comma, and a
  state while the sync holds no issue statuses of the repository or cannot tell from their categories whether
  the issues that pass are open (`openness`). The selection is built from the attribute value mappings as the
  sync config has them before GitHub is asked what it can take (`asked_of`): those that a plan is made with
  (`Checks.fitted`) mean the same, since a value that GitHub cannot take keeps its row. A look asks for no issue
  statuses to build it, and reads the milestones of the repository only where a filter names one.
  At most one field is split into several lists (rule 851): the first of labels, milestone, assignees and author
  that names several values, and `SPLIT` of them at most; any other that names several is not sent, a field that
  passes no issue, as a milestone the repository lacks, gives no list at all, and a sync config that can send
  nothing asks for the whole list (`syncgithub.WHOLE`), as every look did before. The lists of a look are united,
  an issue once, and the tag of rule 692 is sent and kept only where the look reads one list. The time a sync
  config read up to holds for what its lists were asked with, so the database keeps it under the repository with
  those parameters after it, and under the repository alone for the whole list (`source_of`): a selection that
  became another, as with another login for the reviewer's name, a milestone the repository has since, or the
  sync config that takes the place of one with other filters, starts from no time and reads everything it asks
  for, and `syncrun.kept` hands over to a sync config that replaces another each time of the repository under the
  source it was kept under.
  A list that is asked with more than a time lacks an issue that passes it no more, as a twin that lost its
  label or was closed (rule 852). So such a look asks GitHub for the update time of each issue of the repository
  that its sync can act on and that its lists lack, by their node ids, `syncgithub.NODES` in one query of GraphQL
  (`GitHub.update_times`), which GitHub counts as one point whatever the number of ids, and reads by its number
  each one whose update time is another than the database holds, that resolves to nothing, or that is in another
  repository now, as the look reads a twin: with the tag of its last read, and with what that read does for an
  issue that moved, was deleted or cannot be read. An id that GitHub cannot resolve comes as null with an error of
  the type NOT_FOUND beside the data of the others, for which gh ends with 1 and prints the answer; `update_times`
  takes that one error and no other. A twin that a local issue of the sync set names and that neither the
  database nor a list holds is read by its number, as before. A look that reads the whole list sends no such
  query. The database holds every issue that a list of any sync config of the repository held, as each issue of a
  repository that a sync config without a filter read whole. So a look takes from the database, and asks about,
  only the issues of the repository that its sync can act on (`syncrun.kept_issues`), whatever list it reads. They
  are the twins: each issue that a local issue of the store names in its twin field, and the twin of each pair of
  the pairs cache of the store, whatever sync config made the pair. And they are the issues that wait for their
  local issue: each one that is in the sync set of GitHub by the values the database holds of it
  (`syncplan.selected_on_github`, with the attribute value mappings and the issue statuses that the database
  holds, and no request). And for a sync config that names `since`, in a look that asks for update times, they
  are the issues from before that day: each one whose update time the database holds is before its start
  (`syncplan.since_of`). Any other issue that the database holds is neither taken into the look nor asked about,
  and stays in the database as it is. The plan of a look is the plan that every issue of the database gave: such
  an issue is no twin and passed the filters no more when it was last read, so no plan names it, and where it
  changes on GitHub so that it passes them, the lists of the look hold it, since they are asked with what the
  filters can pass, from the later of the day `since` and the time the sync config read up to. Three things
  belong to that. A twin is one issue on GitHub (rule 656): one that was transferred into the repository and that
  no plan followed yet is taken at the address the database holds it under now, by the node id that the database
  keeps for the address its twin field names, so that `known_again` knows it with no request (rule 826) and
  nothing is asked of the address it left, where GitHub keeps the node id of an issue that is transferred, which a
  check on GitHub contradicts: it showed a new node id (the bullet of rule 826). The GitHub Projects that the
  GitHub filter names are left out of the
  question whether an issue passes, since a look takes the GitHub Projects of an issue from the lists of their
  items alone (rule 775). And the lists lack an issue that came to pass the filters before the day `since`. Such
  an issue gets no local issue (rule 665) and is in the sync set of GitHub all the same, which `plan` counts, and
  a sync config that takes the place of this one with an earlier day goes on from its time (rule 851) and plans a
  local issue for it from what the database holds. So the issues from before that day are taken and asked about
  as every look did before, and a sync run keeps what it reads of them; an issue that the database holds with an
  update time of that day or later changed after it, and after every look that the time read up to was kept
  from, each of which listed it, asked about it, or was made before the database held it. A look at the whole
  list asks about no issue, so it takes none of them: it takes an issue as the database holds it, and one that
  does not pass by those values is in no set. So what a look asks about, and what its plan is made over, follows
  the sync set and the pairs, and for a sync config that names `since` also what the database holds of the
  repository from before that day.
  `setup` reads no list of issues for what it shows of a repository (rule 853): the number of its issues is the
  `total_count` of one search that asks for one entry (`GitHub.count`), and so is the number of those that carry
  the labels of the address, which the same search counts with those labels. Its labels are those of the first page
  of their list (`GitHub.labels`), read when the rule of a label is opened, of which it shows `syncsetup.SHOWN` and
  says how many more there are, with no count of their use. The number of issues of GitHub that line 3 of its
  summary names is that of the sync set of the plan of a first sync run, which goes through `looked`, whose lists
  carry what the rules can pass (`syncrun.selections`). The stand-in for GitHub applies the parameters of the list as
  GitHub does, answers the search and the list of labels, and answers the query for update times as GitHub was
  seen to; a list with a parameter that the GitHub sync does not send is unknown to it, as before.
- A sync run reads and writes local issues through a local issue store alone (`syncstores.py`, rules 705 to 712). The
  store of CoDuck works while the state repository it was given is the current one, and changes `main` only through
  the makers of `issues.py`, those of `issue new`, `set`, `text`, `add` and `remove`, and for the board of a
  project sync those of `project add` and `project remove`, as `gh-sync` (`syncstores.WRITER`) on the agent's side. Each
  change is made inside the write of `state.write_many`, under the
  write lock, over the value the issue holds then, and is skipped (`Skipped`) where that is another value than the
  sync read, both in their one form; a text that is another by then goes to its maker over the text the sync read, so
  that CoDuck merges the two by lines and the write is skipped only where they clash. A text that opens with a heading
  of level one of its own goes below the title, as a file takes it: the store passes `headed` to the makers of
  `issue text` and `issue new`, which lets such a text stand below a title the file holds or is given, and which their
  entries keep where it is set, so that a replay makes the same commit; the commands and the routes never pass it and
  refuse such a text as before (rule 92). Any other refusal of a maker stays the refusal it is, as that of a text with
  such a heading for an issue whose file has no title line (`issues.Unfit`). A write of the value an issue holds
  already, in its one form, changes nothing in either store, however its file writes that value. A new issue takes its
  assignees, its milestone and its twin as `fields` of `create_issue_change`, written in the same commit, and its
  entry keeps them, so that a replay makes the same commit; an entry without `fields` is made as before. The store of
  files reads every header with `tasks.parse_header` alone, and its `state`, `milestone` and `twin` as the catalog
  reads a field of one value (`issues.held`, rule 93): a list of one item on its own line gives that item, and an
  empty value, in quotes too, is none, so that both stores read one header alike, the twin of both through
  `syncstores.twin_in`. It then checks by hand what the schema of the header of an issue file says
  (`stored/issuefile/1/header.schema.json`) of the fields so read, a list with no items counting as a field that is
  not there and a list where one value goes (`issues.several`) staying an error, and the state against the words the
  sync knows; a file that does not fit is given with what is wrong and no sync attributes, and is never written. It
  writes a field with `tasks.with_field`, a title and a text with the writers of `issues.py`, and a file whole, by a
  new file beside it, made with the permissions of the old one so that it is at no moment open to more than that file,
  and a rename, only while the bytes it read and the time the file was modified then still hold, which it looks at
  before it writes the new file and once more after; and it skips a write made over another value than the file holds,
  which is what stops a write once a later read took up the bytes a user saved. It makes a new file only at a path
  that is free. Both stores give a text in one form (rule 710): everything below the line of the title, or below the
  header where there is no heading of level one, without the blank lines at its two ends and with its line ends made
  equal, the blanks at the end of a line kept; and a title with each run of blanks made one and none at its ends, the
  space and the tab alone being blanks: each value a store gives, compares or merges is in the form that
  `syncvalues.form` makes (rule 651), which the stores call and repeat nowhere, as they take their keys from
  `syncconfig.store_key`. `git.merge_texts` merges such texts by lines in a folder of the system's temporary folder
  and reads no repository.
- A sync config is registered by `syncrun.register` alone (rules 715 to 721), which `coduck gh sync new` runs. Its
  checks are `syncrun.registration`, which writes nothing anywhere, so that whatever registers a sync config runs
  the same checks first: it makes every check that asks GitHub nothing before its first request and sends requests
  that read alone (the login, the GitHub Projects it names, the repository, its issue statuses). The login gh runs as
  is the first of them, since in a sync config for CoDuck that names no `username` the reviewer's name stands for
  it: two sync configs of one state repository that both sync assignees are refused where that name stands for
  another login in each (`syncrun.reviewer_clash`, rule 780), as two that map any other value differently are (rule
  626), since they share the issues and their pairs. `register` changes the database only once every check held and
  a public repository was agreed to, in one transaction, so that a refused registration leaves nothing registered
  and a registration writes nothing to either side. It creates no product, no project, no repository and no GitHub
  Project. It registers a sync config for CoDuck under the state repository that is current then, read
  after the recovery of its log of actions, which no row of `coduck gh sync` runs as it starts (`recovers=False`),
  and a sync config for files without reading or writing a state repository, its screen names among them (rule
  720), so that a machine with no state repository, or with a `current` that names none, syncs files. The name of
  a sync config is the name of its file in `configs/`, so `register` holds it to the form of the name of a state
  repository, `common.REPOSITORY_NAME`, before anything else. A command that plans or makes a sync run takes its
  sync config from `syncrun.active`, which refuses a name that is not registered and a sync config that is retired
  (rule 724), the retired one before its file is read; retiring keeps the pairs and the sync log. After the line
  of the registration `register` prints the plan of a first sync run, which reads what the registration never
  asks for, the list of the repository's issues: a plan that cannot be made then is one line that says so, and the
  command ends with 0 all the same, since an exit status of 1 says that nothing was registered.
- `gh sync list` and `gh sync show` only read: they run no gh and take no lock, so that they work while a sync run
  goes (rule 725). A sync config whose file in `configs/` is gone or no longer has its digest is a problem of that
  sync config alone, as a file of the state repository that CoDuck cannot read is: `list` names it with what is
  wrong and goes on with the rest, and `show`, which reads the bytes of the file once, holds them to the digest and
  prints those bytes, refuses that one. `list` with ISSUE names the sets of each sync config that hold the issue
  (`syncrun.holding`, rule 722), and sends no request: it builds the World of each sync config from its local
  issue store as it is, the pairs cache, and what the database holds of GitHub since a sync run last read it, with
  the attribute value mappings of each repository and the state of the GitHub filter in the values an issue holds,
  and reads the sets from `syncplan.sets`, so that it names what a sync run would work out from the same reads. A
  sync config for which no sync run is made, a retired one and one whose file cannot be read, has no sets. A sync
  config for CoDuck is asked only where it belongs to the current state repository, after the screen names were
  read and the log of actions recovered; where none does, the command reads no state repository and no name, so a
  machine that syncs files alone runs it. `gh sync new` and `gh sync retire` write the database, each in one
  transaction that waits `syncdb.TIMEOUT` seconds for the transaction of another process: a command turns a
  database that stayed busy into a refusal (`synccommands.writing`), with nothing written, and every command of
  `coduck gh sync` but `run`, `status` and `watch` ends with 0, 1 or 2 (rule 726).
- One sync run goes at a time on a machine (`syncrun.run`, rules 730 to 738): it holds `syncdb.lock` for as long as
  it goes, and `plan_of`, which `coduck gh sync plan` and `coduck gh sync new` call, takes none. A sync run writes
  nothing before the user agreed, but for finishing the open steps of an earlier sync run of its sync config, which
  that sync run was agreed to: a look at both sides (`looked`) keeps nothing, not what it read of GitHub, not the
  time it read up to, and it binds no issue status; only `Run.keep` does, after the agreement, or where the plan
  holds no step of `syncplan.WRITES`, which needs none. So `plan_of` writes nothing anywhere, the database of the
  GitHub sync among it, but for what GitHub answered about what it can take, which every look keeps there (rule
  895). The World of a look holds the sync config with the state of its GitHub filter in the values
  an issue read on GitHub holds (`syncrun.as_github_holds`, rule 667): the id that a status name was bound to, and
  for a name that is bound to none the id it has in the list of the repository, since only the names of the rows of
  states and of the built-in table are bound, and a filter can name any issue status that the repository has, as
  one that its owner made. A step that makes a file holds the path of that file, which `planned` makes of the number
  and the title of the issue on GitHub, since a plan knows the pattern alone and shows the step a sync run takes.
  So does a step that moves a file of the archive of which the pairs cache holds no path, to the path of a new file.
  An interrupt at the question (rule 842) is caught where the question is written and its answer is read, and
  nowhere else: `Run.agreed` ends the line of the question and raises `syncrun.Interrupted`, and `Run.go` ends the sync run with 130, the status
  of an interrupted `coduck gh sync watch`, after one line on standard error, `syncrun.INTERRUPTED`, and with
  nothing of the plan written; a sync run that has a number by then, since it finished a step of an earlier one,
  keeps 130 as its status. `coduck gh sync setup` keeps its own end: 1 for an interrupt and for the end of its
  input, at any question (rules 805 and 927).
  After a yes at a terminal a sync run makes one round and writes no more than the plan held: a local issue of the
  plan that changed since is skipped (`Run.held_to`), and so is a pair whose twin reads otherwise just before a
  step of the pair, a local write among them. With the agreement given beforehand it goes round until a round wrote
  nothing, `MAX_ROUNDS` at most. The twin field is the truth for as long as a sync run goes: the sync run keeps the
  field of each local issue as it read it when it started or wrote it since (`Run.expected`), reads the field
  again before each pair and each create (`Run.changed`), and skips for all its rounds an issue whose field reads
  otherwise. The exit status is read from the report (`syncplan.left_over`): 3 where an open item remains, a step
  failed or stayed open, an issue was skipped or creates are left, and where a plan that holds a write was not
  carried out. `MAX_ROUNDS`, `CREATES_PER_HOUR`, `WRITE_PAUSE`, `DOUBT_SECONDS`, `ANSWER_SECONDS`, `MARGIN_SECONDS`,
  `SPLIT` and `ORIGIN` are read from the module each time they are used and copied nowhere while it loads: a test
  sets them on the module in the child Python that runs the command.
- A step of a sync run is in the sync log before it is taken (rules 739 to 744). Before a write to GitHub or to a
  local issue, the first entry of the step, `begun`, is committed. For a create on GitHub the second, `answered`,
  holds the number of the new twin once GitHub answered; then the twin field of the local issue is written; and
  only then, in one transaction, the entry that says `done` and the pair with its sync base (`Run.commit`). A local
  issue is created with its twin field at once, and one that the local issue store refuses has failed in that
  sync run alone: the next plans it again. A step that changes neither side is one entry, which says `done`.
  A write that got no answer has not failed: its step stays open, for a later round of the same sync run or for
  the next sync run. A later round takes it up under the same step only where it writes the value of that step
  over the value of that step (`Run.unanswered`), so that the entries of a step never say another value than was
  written; a write of another value is a step of its own. `failed` is said of a write that GitHub or the local
  issue store refused, of one whose answer or whose value read back holds another value than was sent (rule 745),
  and of a step that an earlier sync run left open and that did not happen. What finishing an open step does is
  the table `syncplan.recovery`, which takes the seconds of doubt from its caller at each call, and the next sync
  run of the same sync config follows it before its plan, each entry it writes holding that sync run (`run=` of
  `Db.note`): a create whose step holds the twin is given its field and its pair, one in doubt is looked up among
  the issues the login created since, once its first entry is `DOUBT_SECONDS` old, and created anew only where the
  list holds none, and a write is ended, as done where its side holds the value and as one that never happened
  otherwise, so that the plan merges its pair again. Finishing a create writes the twin field and commits the pair
  and nothing else (`Run.adopt`): what the twin differs in, as the state that a create cannot give, has the sync
  base the twin was made with and is a write of the plan, which waits for the agreement as every write does. For a
  project sync, finishing also puts the new twin into the GitHub Project where that holds no item of it
  (`Run.joined`) and takes an open step of the project that was not made (`Run.finish_memberships`), as the rows of
  an item, a board and a move in the table of the design say, before the plan and with no agreement of its own. The
  twin is taken as GitHub holds it now, one that moved at its new place; where it cannot be read, or its local
  issue cannot, the step stays open with the twin, and only a twin that was deleted ends it. `World.held` holds
  the issues of the open creates and the open posts of the sync config itself (`syncrun.HOLDING`) beside what the
  open steps of other sync configs name, so that no issue ever gets a second counterpart and no comment that a
  post made is brought in as a message of its own. A create in doubt names no twin, so a look would take the issue
  that GitHub may have made for one without a local issue: where the lookup cannot be made, the sync run ends
  before it plans anything, with 1 (`Run.unfinished`, rule 824), or, where a watch makes it, which prints no
  report, by the refusal that the watch waits out or ends on (`Away`, `Unreachable`), and a sync run whose own
  create stays without an answer creates no further twin and makes no further round: `Run.doubt` says each of the
  two, and no open step of another kind that could not be finished keeps a sync run from its plan. Never send a
  create again without that
  lookup, and never plan while a create of the sync config is in doubt. The report counts as a failure a step that
  failed or stayed open, but for a step of an earlier sync run that this one ended as one that never happened,
  whose entries of this sync run do not start with `begun`: the plan takes up anew what is left of it
  (`syncplan.report_json`). The sync log holds which pairs are in a sync set of a sync config (`Run.leaving`): a
  pair is in one from a step that merged it or from `back`, until `left`. A step `found` says nothing of the sync
  sets, since a sync run finds every pair of its local issue store, so a pair of the sync sets that the log does
  not hold as in one gets `back`, also the first time, and a pair outside them that it holds as in one gets
  `left`. Rule 892: a step of the project says nothing of the sync sets either (`syncrun.MERGED` holds none),
  since rule 881 has a sync run take one for a pair in no sync set: the pair of an issue in `inbox` whose twin was
  unlinked left the sync sets with the unlink, and the step that then takes the issue off the board must not bring
  it back into one, or the next round would say `left` a second time, in the report and in the log. A pair of the
  sync sets is held as in one before any step of its project, by the step that made it or by `back`, which
  `leaving` writes before the steps of the project of each plan. A file that such a step moved, into the archive
  or out of it, keeps under its new path what the log says of it, as a file that was renamed does: the entries of
  a `move` hold the old path up to the one that ends it.
- The sync base of a sync attribute moves only once both sides hold the value, read back (rule 741): in the
  transaction of the entry that says the last write of that sync attribute in the sync run is done (`Run.write`),
  after the value that GitHub answered or that the local issue store read back was compared with what was sent. A
  text that was merged by lines is marked there, by a step `merged`, wherever the step that was written holds the
  merge, whether it went to both sides or to one. A sync base that moves without a write is in no step: it is one
  of the merges of the pair whose outcome writes to neither side (`syncrun.moving`, of `syncplan.merges`), and is
  committed after the steps of its pair. Which sides a merge writes is read from its outcome alone, never from a
  value that is None. A new pair has the sync base of each sync attribute in which the twin holds what the local
  issue holds; where a new twin holds another value, as the state of a twin that GitHub made open, its sync base
  is what the twin was made with (`syncrun.as_made`), so that the local value reads as changed and is written by a
  step of its own, also by the next sync run where this one stops first, and never reads as a conflict. Of
  labels and assignees that sync base holds what the twin holds in the half of GitHub, and in the local half the
  counterpart of each of those values that has one: a value with no local counterpart stays in the half of its
  own side (rule 638), and the others are merged all the same. Just
  before a write to a twin the sync run reads the twin by its number, with the tag of its last read
  (`Run.read_again`, rule 746), and merges the pair again where it changed. A twin that moved, was deleted or
  cannot be read is taken out of what the database holds of GitHub (`syncrun.forget`), since a look takes the
  issues of a repository from there, and an issue that is no longer of the repository would get a local issue. So
  is a twin that GitHub answers at another place when it is written, or when a message is posted to it
  (`Run.post`), a `Refusal` of 301: nothing was written, the step has failed, and no failure is kept to wait for a
  change or a try again, so that the next look reads the twin by its number and follows it, and the message is
  posted where the twin is. An issue status is the one write that reaches a twin which moved: it goes by the
  node id of the issue, where every other write goes by its number (`Run.send`, `Run.status_written`). GitHub
  gives an issue that is transferred a new node id, as a check of a transfer on GitHub showed, so the node id
  that the look read names no issue once the twin moved, and a write by it is refused as one of an id that
  GitHub cannot resolve. The step then reads the address the twin left by its number, which GitHub answers with
  the issue where it is now, and writes the issue status by the node id of that answer: one read more, and the
  step is done in the sync run that began it. Where that read answers the twin at its place, the id that GitHub
  could not resolve was another, as that of an issue status that is no more (rule 679), and the refusal stands;
  where the twin cannot be read at its new place, nothing was written, and the step has failed with the 301 of
  that read, with no failure kept. That GitHub refuses a write by the node id an issue had as it refuses a read
  of one, with an error of the type NOT_FOUND (rule 852), is the stand-in's: it was not seen on GitHub. Where
  the read back by the number answers the
  twin at another place, the twin is forgotten as well, and the value it holds there is compared as every answer
  is, so that the step is done where GitHub holds what was sent; the database is then not given the twin again at
  the place it left (`Paired.moved`). Where the twin cannot be read at its new place, nobody knows whether it holds
  the issue status, and the step has failed with the 301 of that read, with no failure kept either. The report of
  a sync run is made from the entries of the sync log that the sync run wrote (`syncplan.report_json`, rule 751),
  and so is its text: a value is in both as the log keeps it, a text as the number of its lines and its digest,
  but for an issue status, which a document names (rule 820). The
  rows of `runs`, the time `configs.agreed` and the issues taken out of `github_issues` are written by the sync run
  through `Db.transaction`, for which `syncdb.Db` has no method of its own.
- What a sync run cannot settle by itself it leaves as an open item (rules 755 to 762), which is always something the
  user can settle: a `conflict`, a merged text that `waits`, a `failure` that stays, a twin that is `gone`, a paired
  file that is a `not-issue-file`, and a twin that is `named-twice`. A sync run finishes every pair before it asks
  anything, keeps the open items it leaves in the table `open_items`, replaced whole when it ends, and ends with 3
  while one remains; `coduck gh sync status` reads that table and ends the same way, and takes from the failures
  that stay only what names an open item further: the message of a post that GitHub refused (rule 833), the
  blocker of each failure of `blocked-by` (rule 922) and the parent of a failure of `parent` (rule 950). A file that is no issue
  file and has no twin is named in the plan and the report and is no open item. The folder of open items,
  `open/NAME/`, is written whole at the end of every sync run that carried a plan out (`syncdb.write_open_folder`):
  built beside its place and renamed into it, so that a stop leaves the old folder or none and never a part of the new
  one. No command names a folder that is not there: the report of a sync run names the one it wrote, in a line of its
  own whether an open item is left or not (`syncplan.report_lines`), and `status` names it only where it stands, with
  null for it in its JSON otherwise. Its file `STATUS` is made from the open items and from the entries of the sync
  log that the sync run wrote (`syncplan.status_lines`), and the four texts of a pair (`syncplan.text_sides`) are the
  local text as the sync run read it, the text on GitHub as the database holds it, the text of the sync base and the
  merge by lines of the two over that base, which is what `coduck gh sync diff` shows too; for a merge that was
  written they are the texts from before its first write. The mark `M` and those texts are for a merge by lines alone,
  which a write names by its `merged_text`: the text of a file that the user gave is none, and shows as its writes.
  `coduck gh sync take` and `coduck gh sync retry` record and never write either side (`syncrun.take`,
  `syncrun.retry`): each is a row of the table `waiting`, made with no request and no lock, so that it works while a
  sync run goes, and `status` and `diff` send no request and take no lock either. `take` and `retry` each write the
  database in one transaction, and are refused in words, with nothing recorded, where the database stayed busy for
  longer than it waits, as `new` and `retire` are (`synccommands.writing`, rule 726). `take` settles a conflict and a
  merged text that waits, and no failure: for a sync attribute of which the last sync run left a failure and neither
  of those two, an open item that `status` lists, its refusal says that the pair holds a failure which `take` does
  not settle, and what does (`syncrun.NOT_BY_TAKE`). The line with which `status` says how a failure is settled
  (`synccommands.SETTLES`) holds for both kinds of failure: the cause is taken away, after which the link of a twin
  that is a sub-issue of another issue is tried again by itself (rules 890 and 906), and every other failure after
  `retry`; it names the one link under another issue that is among those others, the link of a parent issue that the
  sync created (rule 945). A take and a retry of one sync
  attribute are two rows, and a sync run that carried one out takes out that one alone (`Db.drop_waiting` with its
  kind): the write that failed may be the write of the choice. A look reads a choice into its World, where the merge
  reads it only where it would leave the open item. The sync run takes it out of `waiting` in the transaction that
  moves the sync base of its sync attribute, or at its end where it has nothing left to settle
  (`syncrun.choices_dropped`), each time with an entry `take` of the sync log, which holds the side in a mapping, as
  the value after where it was written and as the value before where it was dropped. A choice waits while a sync
  config of its local issue store has an open item for its local issue and its sync attribute, a conflict, a merged
  text that waits or the failure of its write, while the plan of the sync run holds a write of that sync attribute
  which is not done, as for an issue that was skipped, and while the sync run keeps the write of that sync attribute
  back (`Run.keeps_back`), as a milestone that the repository of the twin lacks, which is in no step and leaves no
  open item (rule 782). It is never left to wait once nothing of that is left, as where
  the two sides came to hold the same or the pair left the sync sets, since it would settle a later conflict that the
  user never saw. A try again takes its failure out of those that stay, with an entry `retry`, once a sync run may
  write. The failure of a step of the project of a project sync is tried again under the sync attribute `projects`,
  whichever two projects the database keeps it under (`syncrun.failed_as`), and by a sync run of its own sync
  config alone: a look of another sync config reads that try only where no sync config of the store keeps such a
  failure for the issue any more, so that it does not wait for good. The ISSUE of `diff`, `take` and `retry` is read
  in one place, `syncrun.located`: a path that a sync config for files selects, and else an issue of the current
  state repository. A pattern names its files under the path it
  was written with, symbolic links and all, and a folder that was reached through a symbolic link has two names, so
  a path from the folder the command runs in is read under both (`syncrun.spelled`): first under the folder as the
  user reached it (`syncrun.here`), then under the folder as the system names it, and the one that a pattern selects
  is the key of the local issue. With `-j`, `diff` gives an issue status by its name, as its text does: the id that
  GitHub knows it by says nothing to a reader.
- A project sync keeps one more sync attribute equal, `projects`, for its one project alone (rules 765 to 777): whether
  an issue is in the project. A local issue is in where it stands on the board of the project in CoDuck, the list
  `issues` of the project's file, `Catalog.projects_of` and never `boards_of`, which counts an issue through the issues
  it is a part of; a file is in where the pattern matches it and it does not lie in the archive (`syncplan.inside`); and
  a twin is in where it is an item of the GitHub Project that is not archived (`syncplan.member`). The value is merged
  as every sync attribute is, each side against its own half of the sync base (`syncplan.membership`), and the steps
  that follow, `put-in`, `take-out` and `move`, stand in a plan after the writes of every pair. A pair whose sync base
  says nothing of `projects`, with one issue in and the other out, is put in on the side that is out; a pair of the
  pairs cache whose two issues both left the project is in no sync set, and its sync base then takes both as out, with
  no step, so that an issue put back later is put back on the other side and not taken out again. Rule 881: whether
  an issue is in the project is merged for every pair of which the pairs cache holds, for this sync config, that an
  issue of it was in, also where the pair is in no sync set, as far as the look knows where the twin stands
  (`syncplan.membership`, its second loop): a sub-issue or an item that nobody took on arrives in `inbox`, which the
  default filter leaves out, and without this an unlink of its twin would leave it on the board for good. So the
  look gives the twin of each such pair (`syncrun.standing_in`): with a list that is whole, of the sub-issues or of
  the items, it reads the twin by its number where the list lacks it and the database holds it, with the tag of its
  last read; with a list of items that was asked with a query, `known_to` asks about it by its node id, as before.
  The plan merges the pair where its World holds the twin, and a twin that is gone, cannot be read or that the
  database does not hold changes nothing and is no open item, since the pair is in no sync set. Nothing is taken on
  that was not in: a pair in no sync set with no sync base of `projects`, or with one that says out, is not merged.
  One rule holds for both sides and both modes, and no branch names a mode or a direction. The step of such a pair
  leaves it in no sync set, so the sync run says once that it left (rule 892). Every other sync
  attribute of a pair has one sync base, which the sync configs of its local issue store share; whether its issues are
  in a project is a value of the two projects that one project sync pairs, so the pairs cache keeps that sync base under
  those two (`syncplan.projects_key`), and the database keeps a failure of a step of the project under the same name
  (`syncrun.failure_name`), with whether each of the two issues was in the project as its two forms. The database holds
  one failure of a name for a local issue: under the one name `projects`, the failure of a second project sync of the
  same local issue store would take the place of the first, and a failure that one of them mended would take the other's
  away. A look reads its own as a failure of `projects` and leaves every other as it is. A product sync merges no
  `projects`, and neither does a project sync that leaves it out of what it syncs, which still puts the new counterpart
  of a create into the project. No other project of either issue is read for this or changed. A twin is taken out by
  archiving its item and put back by restoring that item, and added only where the GitHub Project holds no item of it
  (`Run.set_member`): no request deletes an item, and the stand-in for GitHub knows none that does, while it holds every
  type of item that GitHub's schema has, a redacted one among them. The items of the twin are read before such a write
  and after it, and a write after which GitHub holds another than was sent has failed. A file moves only into the
  archive and from the archive to a path that the pattern selects (`FilesStore.put`), to a path that is free, while it
  is as the store read it, and by a link and an unlink, or where the system links none by a copy and an unlink, so that
  a move that stopped between the two is finished by the same move made again: a file at the new path that is a second
  name of the file, or that holds exactly its bytes, is the move begun. The pairs cache keeps the path a file in the
  archive had (`Cached.archived_from`, `syncplan.archived_from`), also for a file that the user moved there. A new twin
  of a project sync is put into the GitHub Project by a request of its own once its twin field is written and before its
  pair is committed (`Run.joined`), so that the next sync run finishes a create that stopped between the two, and a
  refusal of that request commits the pair and is a failed step of its own. That request is sent only where the GitHub
  Project holds no item of the twin: an item that is there is left as it is, so a sync run that finishes a create never
  restores an item that was archived since, and the pair is committed as in on both sides, which the plan then reads as
  a twin taken out. An open step of the project is finished before the plan of the next sync run
  (`Run.finish_memberships`): the side it writes is read, the step is taken where that side is not yet as its first
  entry says, and the pair is committed with both sides as the step left them, so that whatever changed since reads as a
  change and is carried by the plan. The twin field is the truth there as everywhere: a step whose local issue is gone,
  or names another twin than the step by now, is not taken, so that the pairs cache gets no pair that no field names:
  it is ended with a last entry that says `failed`, which is no failure of that sync run, so the sync run can end with
  0. Each entry that finishes such a step holds the sync run that wrote it, as for every open step (`run=`
  of `Db.note`), also the one that says a request got no answer, after which the step stays open and a round of that
  sync run takes it up under the same step where it writes the same (`Run.unanswered`). So the report of that sync run
  holds a step it finished among what was written, one it left open as a failure, and one it ended as failed not at
  all (`syncplan.report_json`); without the entry of its own, a step that it took up again would stand under the sync
  run that began it, and a sync run that left a step open would end with 0.
  After a yes at a terminal, whether a local issue is in the project is a part of what the plan read of it
  (`Run.held_to`), so an issue put onto the board or taken off it since is skipped. A look reads the list of the
  items of each GitHub Project that the sync config names, the one a project sync is rooted in and those of its GitHub
  filter (`syncrun.read_items`), since GitHub gives no list of what changed: the whole list of each that a GitHub
  filter names, and of the one a project sync is rooted in the items that its filters can pass, or the whole list where
  nothing can be sent (rules 860 to 863, in the next bullet). It gives every issue with the GitHub Projects it is an
  item of now, never with those the database kept; pull requests and drafts among the items are dropped there, and
  nothing names them. An issue that was transferred is an item still, under the address it has now,
  which no twin field names: where a field names an address that is no item, and the node id the database keeps for that
  address is the node id of an item, the look gives that item under the address of the field too, as a twin that a read
  by its number found moved, with no request, so that the plan follows it and creates no local issue for it (rule 662),
  also where its local issue is in no sync set and no read by number asks for its twin: one function does that for the
  items of a GitHub Project and for the issues of a repository (`syncrun.known_again`). The address a twin left is taken
  out of the database once its field followed (`Run.follow`), and not by the look, which could not know the twin again
  at a later look without it. That an issue keeps its item when it is transferred is the stand-in's. Its node id it
  does not keep: a check of a transfer on GitHub showed a new node id, and the stand-in gives one, so
  the look knows no twin again by it, a transferred twin is followed only where a look reads its old address by its
  number, and one that no look reads so gets a second local issue. The two name one twin for the plan only once a
  read by its number found the old address moved (`syncplan.read_where`), so the sync reports that twin as named
  twice once a look reads the old address by its number, as when the first local issue comes into a sync set, and
  not before. Of the item, nothing that was seen on GitHub is written down here. A project sync for CoDuck
  names no product for a new local issue, so `at_home` gives it the
  product of its project (`syncrun.with_product`). The sync of a project was built against GitHub's published schema and
  the stand-in alone: nothing of it has been run against GitHub.
- A look of a project sync asks GitHub for what its sync set needs, whatever the GitHub Project holds (rules 860 to
  863). Rule 860: it lists the items of its GitHub Project with what the filters of the sync config can select, as the
  `query` of that list, which GitHub reads in the words of a filter of a project view (`syncrun.item_queries`,
  `syncgithub.item_query`, `GitHub.items`). The one law: together the lists never lack an item that
  `syncplan.selected_on_github` passes. The plan applies the filters itself, so a query may select more than they do,
  never less, and what cannot keep the law is not sent. Rule 861: four qualifiers are sent, and no other, in one
  query: `label:` with names in quotes, one for each label of a choice of every and one with commas between the names
  for a choice of any; `is:open` and `is:closed`; `assignee:` with logins, one with commas between the logins for a
  choice of any, however many, and one for each login of a choice of every; and one `milestone:` with the titles in
  quotes and commas between them. They were tried on a GitHub Project of 7,575 items on 2026-12-18, where each request
  cost one point: one label selected 131 items, 56 of them open and 75 closed, two labels with a comma between them an
  item that holds either, and two `label:` an item that holds both; one assignee selected 90 items and another 106, the
  two with a comma between them 196, and two `assignee:` none; a milestone selected 183 items, and so did its title
  with one that is not there after a comma. GitHub answered a qualifier that it does not know, and a milestone that is
  not there, with no item and with no error. So an answer does not tell a query that GitHub cannot read from one that
  selects nothing, and a qualifier that was not tried would empty a sync set without a word: none is ever sent. Not
  sent: an author, since `author:` with a login gave no item and it is not known whether GitHub knows the qualifier;
  `updated:`, which reads the time of the item and not of its issue, and takes a day alone; a label and a title of a
  milestone that hold a double quote, and with them those that hold a comma (`syncgithub.QUOTABLE`), and a login of
  other characters than `syncgithub.LOGIN`. A choice of any with a name that cannot be sent is not sent, a milestone
  with such a title is not, and of a choice of every such a name is left out. The GitHub filter goes in the names of
  GitHub, and a label, an assignee and a milestone of the filter of both sides as the one counterpart that the
  attribute value mapping gives (`syncrun.counterparts`), which is the same in every repository: a choice of any with a
  name that has none or several is not sent, and of a choice of every assignee such a name is left out. Where both
  filters name labels or assignees, both are sent, and where both name a milestone, the titles of both, and no
  milestone where there is none. The state is sent for the
  GitHub filter alone, by the issue statuses of the repository that the sync config creates twins in, in whose values a
  plan reads that filter (`as_github_holds`): which issue statuses a local state of the filter of both sides stands
  for is a matter of each repository, and the items of a GitHub Project are of any, so the law cannot be kept for it.
  No time is sent: every look lists every item that passes, and an item has an update time of its own, which is not
  that of its issue. Rule 862: a list that was asked with a query lacks an issue that passes it no more, and such an
  issue is an item still, so a look never takes an issue for no item because such a list lacks it. It asks GitHub
  about each issue that it knows as one of the GitHub Project and that its lists lack (`syncrun.known_to`), by its
  node id, `syncgithub.NODES` in a request, for its update time and its item in each GitHub Project
  (`GitHub.memberships`): the twins that the local issues of the sync set name; the twins of the pairs whose sync base
  of projects the pairs cache keeps for the sync config, and of the local issues with a failure of a step of its
  project, since `syncplan.membership` and the look read of those whether the twin is an item, also for a pair in no
  sync set; and the issues that the database holds as items with values that pass the filters
  (`syncrun.kept_items`, by `syncplan.selected_on_github`, with the attribute value mappings and the issue statuses that
  the database holds, and no request). The database holds every issue that a look once read as an item, as each item
  of a look at the whole list before the sync config had a filter, so asking about each of those would cost a request
  for every hundred items of the GitHub Project at every look. What a look asks about follows the sync set: an issue
  held as an item that did not pass the filters when it was last read and passes them now is in the list, and of any
  other a plan reads nothing. An issue whose update time is the
  one the database holds is taken from there. One whose update time is another, that is in another repository now, or
  that GitHub cannot resolve, for which it gives null and an error of the type NOT_FOUND beside the data of the
  others, is read by its number as a twin is (`by_number` in `looked`). Whether an issue is an item comes from that
  answer alone: `read_items` answers the issues that the lists hold, and `looked` adds those of which the answer holds
  an item of the GitHub Project that is not archived. A twin of the sync set that the database does not hold is read
  by its number, as before, and asked about by the node id of that read. What the database holds of the GitHub
  Projects of an issue is what the look that last read it by its number gave, and no write to a GitHub Project
  changes it: it names issues to ask about, and is never the answer. Rule 863: where nothing can be sent, the look
  reads the whole list, by the request that names no query, and asks about no issue, since what the whole list lacks
  is no item; and every other GitHub Project that a filter names is listed whole. The stand-in for GitHub filters the
  items as GitHub was seen to, and answers every other word of a query with no item and no error. The request by node
  ids is that of rule 852 with the field `projectItems` of GitHub's published schema, which the request for the items
  of one issue asks for as well, and was not run against GitHub with it.
- A project sync names one of two things on GitHub (rule 873): a GitHub Project, `project.github.project`, or a
  parent issue, `project.github.parent`, an issue as `OWNER/NAME#N` (`syncconfig.PARENT`), whose direct sub-issues
  are the board of the project. The schema and the checks by hand take exactly one of the two, or the parent issue
  to create of rule 940, which a sync run creates (rules 941 to 949) and which is the parent issue from then on;
  with `project`,
  `create_in` stays required, which the schema says with `if` and `then` and `syncconfig.table` with `with_it`, so
  that the two name the same key, and with `parent` it may be left out and is the repository of the parent issue
  (`Config.create_repo`). A parent issue with `[project.files]` is refused beyond the schema, with the key
  `project.github.parent` (`syncconfig.a_parent_is_of_coduck`): a folder of files has no title, no brief and no
  state to pair with an issue. The format of a sync config stays 1. `Config` holds the parent issue as `parent`,
  and `Config.github_root` is what a project sync is rooted in on GitHub, the one of the two that the sync config
  names. Everything that reads the side of GitHub of a project sync reads that name: `syncplan.projects_key`,
  `syncplan.member`, `syncplan.selected_on_github`, the `where` of a step `put-in` and `take-out`, the login of an
  entry (`Run.begin`), the failure name and `syncrun.github_side`. A look gives each direct sub-issue of the parent
  issue the address of that issue among its `Remote.projects`, where the name of a GitHub Project stands, so that
  the merge of `projects`, the sync sets, the sync base and the failures of rules 765 to 777 hold for both with no
  second code path. A filter on `projects` still names GitHub Projects alone, whose items a look lists as a
  product sync lists them. Add a third thing a project sync can be rooted in by giving `github_root` its name, and
  never by a branch on `config.parent` in the plan.
- A look of a project sync with a parent issue reads two things, and while nothing changed on GitHub nothing else
  (rule 874, `syncrun.read_children`): the parent issue by its number, with the tag the database holds for it, and
  the list of its direct sub-issues, `GET repos/OWNER/NAME/issues/N/sub_issues` (`GitHub.sub_issues`), with the tag
  that the database keeps for this sync config and this list, each page after the first at the address GitHub
  named (rule 691). Both are answered as not modified at no cost. A change is another matter: the twin of a pair
  in no sync set that the list lacks is read by its number while the pairs cache holds that it was in (rule 881).
  `reached` asks nothing about a parent issue, so
  that the look's own read of it is the one request; the request for the login stays, as for every command. The
  list holds each sub-issue as a whole issue and its tag moves with every change of the list and of an issue in
  it, which was seen on GitHub: answered anew, each issue is taken from the list with no read by its number,
  and the look gives the list and its tag to `Run.keep`, as it gives a time read up to; answered as not modified,
  the sub-issues are those the list last named, with the values the database holds. What the list last named is
  kept in the table `reads`, under the source `syncrun.sub_issues_of`, as the JSON list of the addresses in the
  place of a time, and never read from the column `projects` of an issue, which every sync config that keeps the
  issue writes over with its own; `syncrun.sets_as_last_read`, which works out the sets of `coduck gh sync list
  ISSUE` with no request, reads the sub-issues from there too. The tag is sent only while the database holds every
  issue of that list, since an answer of not modified is read from those rows: the database forgets an issue that
  a read by its number found moved, gone or unreadable, and with the tag the look would then give the board
  without it. A list whose first page was full names no tag (rule 692), so that the next look reads it whole: a
  parent issue with a hundred sub-issues, the most GitHub takes, is read anew at every look, since whether the tag
  of a full page moves was not seen. The list takes no
  filter, so nothing of the filters is sent, and no request of `update_times`, `memberships`, `items` or `project`
  is sent for the parent issue. A pull request among the sub-issues is left out with no report. A parent issue
  that gh cannot read, that is gone, that moved to another repository or that is a pull request refuses the look
  and `new` in the words of `syncrun.no_parent`, and is not taken by `setup`, in a line that says what it is. The stand-in for GitHub holds sub-issues as GitHub was
  seen to: one parent for an issue, the list in the order added and paged by number, the parent named in the JSON
  of a sub-issue, the count of its sub-issues in the JSON of an issue, and no update time moved by a link. On
  GitHub the tag of the parent issue was seen to move some seconds after a link, while the update time stays: a
  read one second after the link was still answered as not modified, and in an earlier check the old tag was
  still answered so while the answer for the issue already counted the new sub-issue. So that the tag moves
  together with that count is not what was seen, and whether it moves when a sub-issue is taken out was not seen
  at all. The stand-in makes the tag from the answer, which holds the count, and so moves it at once, for a link
  and for an unlink. Where the tag moved, the look of a sync run reads the parent issue anew, by a request that
  counts, takes it as the twin of the project as before, and gives it with its new tag to `Run.keep`, after
  which the conditional read is answered as not modified again: that is one read anew for the sync runs, while a
  plan keeps no tag, so each plan reads it anew until a sync run kept it. The sync does not need the tag to
  move: where it stays, the read is answered as not modified, and a link or an unlink changes nothing that the
  sync reads of the parent issue itself. A look with nothing changed still
  sends its two conditional reads, each answered as not modified.
- A twin is linked under the parent issue and unlinked by the node ids of the two, in GraphQL (rule 875,
  `Run.set_child`, which `Run.set_member` calls for a parent issue, and which a step of the parent of a pair calls
  with the issue to link under, rule 905). Before it links, the step asks GitHub for the
  parent that the twin has now (`GitHub.parent_of`): with none it sends `addSubIssue`; with this parent it sends
  nothing and is done; with another parent it is refused, in words that name that parent, as a failure of
  `projects` of the pair, which stays while the twin has that parent (rule 890), since GitHub gives an
  issue one parent and the sync never takes an issue from another. GitHub refuses a link of an issue that is a
  sub-issue already, of this parent or of another, and of one that the parent is a sub-issue of, each in words of
  its own, which the stand-in gives as they were seen; the sync asks first all the same, and tells the cases apart
  by that answer and never by the words of a refusal. Before an unlink the step asks for that parent too, and
  sends `removeSubIssue` only where the twin is a sub-issue of this parent issue: one that has no parent, or
  another by then, is out of the sub-issues of this one already, so nothing is sent and the step is done, which
  its entry says and no report lists (rule 891). GitHub
  was seen to answer `removeSubIssue` as done for an issue that has no parent, and what it does with one that has
  another parent was not seen: the sync never sends that request, and the stand-in for GitHub fails on it, which
  the check after every test names. Nothing is archived. Each write answers the parent that the twin
  has after, and a write after which that is another than was sent has failed. A list of GitHub shows a write only some
  seconds later, so a sync run keeps what it linked and unlinked itself (`Sides.link`, in `Sides.linked`, emptied by
  `Sides.anew`), and a later look of that sync run takes those issues as sub-issues, or as none, whatever its list
  says: without that, a round after a create would read the new twin as unlinked and take its issue off the board.
  The database keeps each such write with its time as well, in the table `reads` under the source
  `syncrun.linked_under`, and a look of any sync run of the sync config within `DOUBT_SECONDS` of the write takes it
  in the same way (`syncrun.linked_lately`), so that a sync run that starts right after another does not undo what
  that one wrote; after those seconds the list is the truth. An open step of
  the project is finished by asking for the parent that the twin has (`Run.is_member`).
- The failure of a link under a parent issue keeps the parent that the twin had, and stays only while the twin has it
  (rule 890), so that a twin which someone unlinked from another parent, as the refusal says, is linked by the next sync
  run with no `retry`. `Run.set_child` keeps the parent that GitHub answered when the step asked (`Run.above`), and the
  failure of a step that was to link a twin, one of the plan (`Run.member`) or the link of a new twin (`Run.commit`), is
  kept with it in the place of whether the twin was in the project (`Run.found_out`, `syncrun.under`): a mapping with
  the address of that parent, or none where GitHub refused the link itself. The one judgement is `syncrun.as_it_failed`,
  in `looked`: such a failure stays while the issue stands on the board, the twin is no sub-issue of the parent issue,
  and the twin has that very parent, or none as it had none, or the look does not know its parent, as for a twin that it
  did not read. A twin that has another parent by then is tried again in that sync run and fails anew, in the words for
  that parent. The look learns the parent with no request beyond those it sent before. A twin that a local issue of the
  sync set names and that the list of sub-issues lacks is read by its number at every look, with the tag of its last
  answer; the answer for an issue names its parent, `parent_issue_url` (`syncgithub.parent_named`, `Read.parent`); and
  on GitHub a link under a parent and an unlink were each seen to give the issue a new tag, the answer after the
  unlink naming no parent any more, and the stand-in
  moves the tag for both. So an answer of not modified says that the twin has the parent it had at the read whose tag
  was sent, and a new answer says which it has now. The database keeps the parent of each twin that the last look which
  was kept read by its number, with the tag of that answer, for the sync config: in the table `reads`, under the source
  `syncrun.parents_beside`, as a JSON object in the place of a time, written where `Run.keep` keeps the issues of that
  look, so that the format of the database stays 1. It is not kept in the row of the issue, and the tag of that row is
  not trusted alone: the database holds one tag for an issue, which every read of it by its number renews, also one of
  another sync config, as the project sync of the very parent that the twin was freed from, and with such a tag an
  answer of not modified would say nothing of the parent and keep the failure for good. So the twin of a failure of a
  step of the project, one that the sync config keeps under its own two projects, is read with its tag only where
  `parents_beside` holds a parent with that very tag, and else with no tag, which GitHub answers anew; every other read
  by number carries its tag as before, and so does every read of a project sync with a GitHub Project. The requests of a
  look stay the ones they were, but a read with no tag counts where an answer of not modified costs nothing. It is made
  once for a failure and not at every look: at the look after a read of another sync config renewed the tag; at the look
  after the failure was made, where the look of that sync run had read the twin with a tag whose parent `parents_beside`
  did not hold; and at the first look of this version for a failure that CoDuck 1.9.0 kept. A failure of `projects`
  whose form names no parent, two booleans, is one that CoDuck 1.9.0 kept, or one of this version whose step got no
  answer for the parent of the twin, as where GitHub refused that request (`Run.found_out`): it stays while the read of
  its twin is answered as not modified, and counts as mended once that answer is new, whatever changed on the twin,
  since no look can say whether the twin has the parent it had; the step that is then tried again asks for the parent
  and is judged by it. That holds for every failure of that form with the twin out and the issue in, so also for the
  failure of a step that was to take a local issue off the board, which is then tried again once the answer for its
  twin is new. CoDuck 1.9.0 kept no parent of a twin, so the first look of this version reads the twin of each failure
  that 1.9.0 kept with no tag, and its step is tried again in that sync run, once: a twin that was freed is linked,
  also where the database holds the tag of a read made after the unlink, which a sync run of 1.9.0 or the look of
  another sync config left and with which the read would be answered as not modified for good, and a twin that has a
  parent fails anew, as a failure that names it. The judgement never reads the words of an answer. Add what else a
  failure must hold of the side of GitHub as a key of `under`, with its comparison in `as_it_failed`.
- A step of the project with a parent issue that found the twin as it was to leave it wrote nothing, and no report lists
  it (rule 891): a link whose twin is a sub-issue of the parent issue already, and an unlink whose twin has no parent or
  another one. `Run.set_child` then answers what it found in words, `syncrun.ALREADY_UNDER` or `syncrun.NOT_UNDER`,
  each with `syncrun.THE_PARENT_ISSUE` for the issue it names, which names the other parent where the twin has
  one, and `Run.member` commits the step as done with those words as the
  answer of its last entry (`Run.settled`), with the sync base that a step which wrote leaves, and keeps for the looks
  that follow what the twin is now (`Sides.link`), as before. A step of the project that is done and wrote holds no
  answer, and `syncplan.report_json` takes a step of the project into `pushed` or `pulled` only where its last entry
  holds none, so that the lines of a report and the document of `-j` agree. The file `STATUS` of the folder of open
  items follows the same answer (`syncplan.did_mark`): a step of the project, one of the parent of a pair (rule
  905) and one of what blocks a pair (rule 916), that is done and sent nothing has no mark there, since it did
  nothing. `coduck gh sync log` prints the
  answer at the end of the line of the entry. What a step found is the answer of its last entry only where no
  request of that
  step can have made it so, since GitHub may have taken a link or an unlink whose answer never came. So three kinds of
  step are listed as before, their last entry holding no answer, also where GitHub held the twin as the step was to
  leave it: a step whose own link or unlink got no answer and whose next try finds the twin so (`Run.sent_for`, which
  `Run.set_child` fills before the request goes out); an open step that the plan takes up under its number, in a later
  round or from an earlier sync run (`Run.member`); and an open step that a later sync run finishes before its plan
  (`Run.finish_memberships`). No step that wrote is left out of a report that way, and one that did not write may be
  listed. This holds for a parent issue alone: a step that finds an item of a GitHub Project as it was to leave it is
  listed as it was, since nothing was decided for it.
- The twin field of the project is the record of the pairing of a project sync for CoDuck, with a parent issue and
  with a GitHub Project alike (rule 876): what the sync config names on GitHub, `Config.github_root`, is the twin
  of its project. `syncrun.record_of` is the one judgement: an empty field is to be written, a field that names it
  is left, an owner and a repository read without regard to case, and a field that names anything else refuses
  the command, in `syncrun.ANOTHER_TWIN`, which ends with the name of the sync config of the store, not retired,
  that pairs the project with what the field names, where there is one (`syncrun.pairing`). Two project syncs of
  one project, which a version before 1.9.0 registered, so end: the first to make a sync run writes the field, and
  the other is refused. `registration` makes it, so `new` refuses, and the summary of `setup` holds the refusal,
  which `setup` meets only where the field came to name another thing after the pick, since it does not take such a
  project where it is picked (`Setup.paired`, rule 930); `at_home` makes
  it, before GitHub is asked anything, so a plan, a sync run and a turn of a watch refuse; and `looked` makes it
  again and tells the World (`World.record`), from which `syncplan.record_steps` makes the step `pair-project`
  (`syncplan.RECORD`), the first of the plan. That step is one of `syncplan.WRITES`, since it writes the local
  side: `Run.record` commits `begun` before the write, which the store makes by the maker of `project set`
  (`CoduckStore.pair_project`), and `done` after it, and `Run.finish_records` ends one that an earlier sync run
  left open. The report lists it under `pulled`, with `twin` in the place of a sync attribute, so that the keys of
  a report stay what they were. `retire` leaves the field. With a GitHub Project the field is this record and
  nothing else of the project is synced. A project sync whose project holds the field already plans no such step,
  which is how the tests of a project sync that are about something else seed their project.
- With a parent issue the project and that issue are a pair of the sync (rules 877 to 879), merged by the machinery
  of every pair and by no second one. The store of CoDuck gives the project as a local issue of the key
  `project:NAME`, NAME its full name (`syncplan.project_key`, `CoduckStore.project_local`), with its title, its
  brief and its state as `title`, `text` and `state`, on no board and of no product, and as its twin what its
  field names or, where that is empty, the parent issue, since the sync config pairs the two; the look gives the
  parent issue as its twin with the same three sync attributes (`syncrun.as_twin_of_project`), the state as `open`
  or `closed`, the two states of a project, an issue being closed whatever its issue status and its reason. An
  issue read on GitHub holds one value of its state, the id of its issue status or, without one, a word of
  `syncvalues.PLAIN`, and no plain state beside an issue status; so of an issue with an issue status, whether it
  is closed is read from the category of that status (`syncrun.CLOSED`), to which GitHub gives a state, as
  `local_state` and `openness` read it for every issue. That gives what the plain state gives, since GitHub keeps
  the issue status of an issue in the category of its plain state, which was seen there in a repository with
  issue statuses and which the stand-in holds (`put_state`): an issue closed by its plain state, as completed or
  with no reason, then holds Done, and one opened again by its plain state holds Backlog. So
  `read_pairs`, `merged`, `steps_of`, the sync base, `take`, `diff`, `retry`, the failures, the open items and the
  folder of open items hold for it as they are. What is of this pair alone is said where it differs: it is merged
  by no attribute value mapping (`syncplan.merged`); it is in `paired` whatever the filters and `since` say and in
  no other set (`syncplan.own_project`, rule 878), so it gets no create and counts as no issue; it has no step of
  the project and none of the comments; `Run.send` writes its state as an update of the issue with the plain
  state, closed as completed or open, and sets no issue status; and the database keeps the parent issue as the
  issue it is (`Paired.whole`), never as the twin of a project, since a product sync of its repository reads the
  same row. Labels, assignees, milestone and comments are never merged for it: neither side of the pair holds
  them. A text is written by the makers of `project text` and `project set`, headed as for an issue. The ISSUE of
  `diff`, `take` and `retry` is `project:` and a project, in full, by its id or by its words (`syncrun.located`),
  and a bare id names an issue (rule 879). A local issue whose twin field names the parent issue names the twin of
  the project, and the two are named twice, as two local issues that name one twin are.
- The pair of a project is its own sync config's, and its issue is taken for every other sync config of the state
  repository (rule 879). The twin field of a project is a twin field of the store, and the table `pairs` holds a
  twin once for a store, so a sync config that did not know the pair would give the parent issue a local issue, or
  pair it again, and end in that constraint: a product sync of the repository of the parent issue, any sync config
  whose local issue comes to name it, and the project sync of a parent issue that the parent issue is a sub-issue
  of. `syncrun.paired_projects` gives a look the projects of the state repository that are paired with an issue
  and that its sync config does not pair itself, each by the key of its pair with that issue: by the twin field of
  the project (`CoduckStore.twins_of_projects`), and for a project whose field is empty by the sync config of the
  store, not retired, that names it with a parent issue, since that one writes the field at its sync run. The
  World holds them as `projects`, under the address by which the look holds each issue (`syncrun.as_read`), and
  the plan takes each such issue as named: it is in no set (`syncplan.sets`), so it gets no local issue, and a
  local issue that names it is named twice with the project (`syncplan.read_where`), so it gets no `found`. The
  key of such a project is in no set, whatever a World holds of it. `syncrun.own_pairs` leaves the pair of such a
  project out of what the look reads, since the sync config holds no such project among its local issues and
  would drop the pair as one whose local issue is gone; a pair of a project that is paired with its twin no more,
  the field naming another thing or nothing and no sync config pairing the two, is read by every sync config,
  which drops it so, and its twin is free again. The twins that a look of a product sync takes from the database
  (`syncrun.kept_issues`, rule 852) are those of the pairs it reads, so the issue of a project that another sync
  config pairs is none of them: the look takes it, and asks about it, only where a local issue names it or where
  the database holds it in the sync set of GitHub, and the plan counts it in no set. A failure of the pair of a
  project, and what the user asked to
  try again for it, are left to the sync config that pairs the project (`syncplan.another_project`, in `looked`):
  the failures and the choices of a store are those of every sync config of it, and another one, which holds no
  such local issue, would read the failure as mended and drop it, after which the write that GitHub refused would
  be sent again. Add a thing that is of one sync config alone by giving it to `paired_projects` and
  `another_project`, and never by a branch on the kind of a sync config in the plan.
- `new` takes a sync config with a parent issue, and `setup` takes an issue as what to sync (rule 880), as
  `OWNER/NAME#N` or as the address of its page (`syncsetup.named`, rule 928), which its first question says: an
  issue becomes a project in CoDuck. It then goes the way of a project sync with a project of CoDuck, lists no
  folder of files, and does not take an issue for files or where CoDuck cannot be read. A project that it makes
  for an issue takes the title of that issue, its text as the brief and its state, written after the yes by the
  makers of `project new`, `project text` and `project set`, so that the first sync run finds a pair whose values
  are equal and has nothing to settle; the line it then prints says each thing that was written, the text and that
  the project is closed, and no other. The repository of the issue is where a new issue is created, and the sync
  config leaves `create_in` out until line 4 of the summary names a repository.
- A project sync can create its parent issue (rules 941 to 949; rule 940 holds its format and which issue is its parent
  issue). While the twin field of its project names no issue, `syncplan.awaits_parent`, the sync config is rooted in
  nothing on GitHub: `Config.github_root` is None, no issue on GitHub is in its sync set, a look reads no parent issue
  and no list of sub-issues, and the World holds the project as a local issue with no twin, under the key
  `project:NAME`. The first sync run then creates the issue from the project, links it, and creates the board under it,
  in one round, and writes the field, after which the sync config is read with that issue as its parent issue.
  `tests/oracle/test_gh_sync_created_parent.py` holds all of it against the stand-in for GitHub; no sync run of it was
  made against GitHub.
  Rule 941: `syncplan.parent_steps` gives the plan `create-github` for `project:NAME`, in `Config.create_parent_in`,
  and, where the sync config names `create_parent_under`, the step `link` after it, with `parent` as its sync attribute,
  no twin, and that issue as the value after and in `where`. They stand after the edits of the pairs cache and before
  every other create (`syncplan.create_steps`): a sync run drops the pair of a field that was emptied before it creates,
  and the create of the parent issue is the first that the cap of rule 750 counts, so that with none allowed neither it
  nor its link nor a twin of the board is planned and `creates_left` holds them all. The board gets twins only in a plan
  that holds the create of the parent issue, since without a parent issue `Run.joined` has nothing to link a twin under;
  and `syncplan.membership` merges nothing meanwhile, so an issue of the board that has a twin already gets no step in
  that plan and is linked by the next look, as rule 770 has it. The project gets no create while an open step names it
  (rule 669), as that of another sync config which creates the parent issue of the same project, and while a failure of
  its create stays. A plan that creates the parent issue alone has no local link (`syncrun.links_of`), and what a
  refusal of such a look names is the repository in which the sync config creates twins (`syncrun.read_side`). The plan
  holds no `pair-project`. `select` says nothing of these steps: the pair of a project is in no sync set (rule 878),
  and `select` governs the issues of the board that have no counterpart alone (rule 939), so under `github` the plan
  holds the create and the link with no create of the board and counts the issues of the board without a twin, and
  under `local` a sub-issue that a person adds under the new issue gets no local issue and is counted.
  Rule 942: the create goes as every create does (rules 739 and 740), through `Run.create_twin` and `Run.commit`:
  `sending` gives the title of the project and its brief where `text` is synced, which are all that a project holds of
  what a create sends, so that no attribute value mapping says anything of it and no code keeps one from it, and the
  labels of `create_with` of the side of GitHub (rule 938), as to every issue that the sync creates there, in the one
  request of the create; the pair of the project keeps no labels, so they are out of its merge as well; the
  first entry of the step holds no `projects`; then `answered` with the address; then the field, written by the maker of
  `project set` (`CoduckStore.pair_project`); then, in one transaction, `done` and the pair with its sync base. The new
  issue is merged as the twin of a project (`Run.as_twin`), by no attribute value mapping, which `Run.commit` is the one
  place to say, for the sync run that creates the issue and for one that finishes the create of an earlier one
  (`Run.adopt`) alike: the state of a project is one of two words that no row of states holds. So the issue of a closed
  project, which GitHub made open, is
  closed as completed by a `write-github` of its own in that sync run, from a sync base of an open issue (rule 696), and
  by the next plan where the sync run stopped first; the database keeps the issue as the issue it is; and `Run.joined`
  is not called for it, since the parent issue is put into no project. Its text and its state follow what the sync
  config syncs. `Run.allowed` holds the create back from a watch before a sync run was agreed to (rule 785), and with it
  the `link` that names no twin yet.
  Rule 943: from that create on, in the same round, the sync run reads its sync config with the new issue as its parent
  issue: `Run.commit` says so to `Sides.read_with`, with the node id of the issue, and `Run.config` is the sync config
  of `Sides` and never a copy, so that `Run.joined` links each twin of the board that the sync run creates next under
  the new issue, and `Sides.link` keeps those links for the looks that follow. `Run.carry` creates a twin of the board
  only while the sync config has a parent issue: none where the create of the parent issue failed or stayed without an
  answer.
  Rule 944: the link is a step of its own, `Run.hang`, which `Run.carry` takes right after the create, once the pair is
  committed. It goes through `Run.set_child`, as every link (rule 875): it asks for the parent that the new issue has,
  sends `addSubIssue` where it has none, and nothing where it has the named issue, which the last entry then says and no
  report lists (rule 891). The issue to link under is read by its number first, whatever the database holds of it, and
  linked under by the node id of that answer. The pairs cache keeps for the pair, under
  `syncplan.parent_key(NAME)`, whether the link is made: `Base(None, None)` from `Run.commit` on, and the named issue
  on both sides once the step is done (`Run.settled`).
  `syncplan.awaits_link` is the one judgement of both the plan and the look: only a pair that holds no parent on both
  sides there, of a sync config that names an issue to create under, is linked. So a parent issue that a person unlinked
  or moved later is left where it is, and so is one that the sync did not create, whose pair holds nothing under that
  name. The pair of a project is no pair of `syncplan.kin_pairs`, so that name is free of the sync base of rule 902 for
  it, `Run.relate` takes no such step, and the link is none of the relations of rule 901.
  Rule 945: a link that fails for good leaves the created issue as the parent issue, with the field written and the
  board synced under it: one that GitHub refused, whose words the step holds (rule 924), one whose issue to link under
  is gone, moved or no issue by then (`syncrun.no_issue_above`, by the read that `Run.hang` makes of it before every
  link, with no link sent; how many sub-issues it holds is not judged there, since an issue that is full may hold the
  new one already, and GitHub refuses a link under one that is full), and one of a new issue that has another parent by
  then, which the sync never takes it from (`UNDER_THAT_ISSUE` is its second way out, and names the `retry` that ends
  the failure after either way, and that a sync config which names no issue ends it by itself). It is a failure of
  `parent` of `project:NAME`, kept under `parent_key(NAME)` with the issue named and the parent that the step found.
  `looked` keeps it while the link is still to be made (`awaits_link`), whatever either side holds, until `coduck gh
  sync retry project:NAME parent`, and the plan holds no link while it stays: a read of the parent issue that is
  answered as not modified names no parent, so a look cannot tell for nothing that a person made the link meanwhile,
  and the step that is tried again finds it made. No check is made of a link across two repositories or two owners, nor of the levels of
  sub-issues: where GitHub refuses, it is this failure. The line that `coduck gh sync status` prints for a failure
  (`synccommands.SETTLES`) says that the link of a twin under another issue is tried again by itself, and that this
  link is not: it waits for `coduck gh sync retry project:NAME parent`.
  Rule 946: nothing is created twice, by the means that every create has. `Run.finish_creates` finishes an open create
  of the project as that of an issue: one in doubt is looked up among the issues that the login created in the
  repository of the step since, by the title of the project, and one that was answered is given its field, through
  `pair_project`, and its pair (`Run.adopt`, `Run.commit`), with the link still to be made. A create in doubt ends the
  creates and the rounds of its sync run, the link and the board among them. An open `link` of the project is ended by
  `Run.hung`, which `Run.close_writes` calls once both sides are read: it asks for the parent that the issue has,
  commits the step as done where that is the named issue, with an entry of this sync run, whose report lists it, and
  else ends it as one that never happened, after which the plan links again. The link asks first, so ending it so is
  safe also where the parent could not be asked for. Between the answer of GitHub and the write of the field, the open
  step holds the new issue back from every other sync config (`World.held`), and once the field names it, rule 879 does.
  Rule 947: `new` creates nothing. `registration` reads the sync config with the issue of the field, which it then
  checks as `parent` is checked. While the field is empty it reads the issue of `create_parent_under` by its number and
  refuses one that is none, in the words of `no_parent` for the issue under which the parent issue is created, and one
  that holds `syncrun.SUB_ISSUES` sub-issues, the most GitHub takes, by the count in that answer
  (`syncgithub.Read.sub_issues`, `no_issue_above`); and it holds the login to `writable` in the repository in which the
  parent issue is created and in that of the issue to create it under. `Registration.public` says so of those two
  repositories as well as of the one for a new twin, and `Registration.open_to_all` holds the words of the refusal
  without `-y` for the first public one of them. Each request is sent once (rule 893).
  Rule 948: `syncrun.github_side` names a sync config that is read with no parent issue as `a new issue in OWNER/NAME
  under OWNER/NAME#N`, without the last three words where it names no issue to create under: in the line of the
  registration, which reads the field, and in `ANOTHER_TWIN`. `coduck gh sync list` reads no state repository and so not
  the field: `syncrun.listed_side` names the issue that the pairs cache pairs the project with (`as_last_paired`), and
  while it pairs it with none, `the issue that its project names, or else` and those words, since a field that a person
  set names an issue which no sync run has paired yet, and a line that promised a new issue there would be untrue.
  `no_parent` gives a sync config that creates its parent
  issue the way out in the words of the refusal: for an issue that is gone, `coduck project unset PROJECT twin`, after
  which the next sync run creates a new parent issue, and for one that moved, `coduck project set PROJECT twin ADDRESS`;
  a sync config with `parent` keeps its words. No sync run creates a second parent issue by itself, and none follows a
  transfer. The words for an issue that is gone promise the new parent issue and nothing of the board: the sync run
  after the field was emptied plans `put-in` for each twin of the board in its next round, as for every twin that is no
  sub-issue of the parent issue (rule 770), and what GitHub answers that for a twin which was a sub-issue of a deleted
  issue was not seen; the stand-in refuses it, which no test holds.
  Rule 949: with `-r OLD` of `coduck gh sync new`, `handed_over` hands a sync config that creates its parent issue
  what OLD kept under `parent_key(OLD)` for the pair of its project alone, the sync base and the failure (`renamed` with `only`), so that a
  link which was not made is made under the issue that the new one names, once the user asked to try it again where it
  had failed, and one that was made is not made again. One that takes the place of a sync config with `parent` is handed
  nothing, takes the issue of the field, and creates and links nothing; back, rule 876 takes a sync config with `parent`
  that names the issue of the field and refuses one that names another. A failure handed to a sync config that names no
  issue to create under is over at its next look. Add what else is kept of the link under that name, with its judgement
  in `awaits_link`.
- A command sends the request of a check of a registration once (rule 893). The checks of `new` (`syncrun.registration`)
  read one thing each by its name: the login, a repository, a parent issue by its number, the issue statuses of a
  repository and a GitHub Project (`syncgithub.names_one_thing`). They are made through a `syncgithub.Remembered`, a
  call that answers such a request, where it carries no tag, from what GitHub answered an earlier one with the same
  address and body, where that was a success: a status below 300 and a body that holds no `errors`, since GitHub
  answers a query of GraphQL that failed with 200, as one that met a rate limit. Every other request it sends: a write,
  a list, a search, a count, a read with a tag, and a read that failed before, so that whoever asks for a list gets what
  is there now. `registration` takes the call of its caller or makes one of its own, so the checks of `new` send the
  issue statuses of a repository once, which the read of a parent issue asks for too. `new` holds one call for its
  checks and for the plan of a first sync run that it prints once the sync config is registered (`register`,
  `plan_of`), which asks GitHub afresh what it can take (rule 895): the look of that plan asks for the login and for
  the repository, the GitHub Project or the parent issue again, and sends none of those requests a second time,
  while it reads its lists anew, which the oracle tests of `new` hold for a product sync, a GitHub Project and a
  parent issue (`tests/oracle/test_gh_sync_new.py`, `test_gh_sync_project.py`, `test_gh_sync_parent.py`). The read
  of a parent issue by that look carries no tag, since the database holds none before the first sync run, and is so
  answered from what the checks read; where the database holds a tag of it, as with `-r OLD` after a sync run of
  OLD, the look sends its conditional read, so that the parent issue is asked for twice, which a test of `new`
  with `-r` in `test_gh_sync_parent.py` holds. `setup` holds one call for its
  questions, for the checks of `new` that its summary runs and for the plan of a first sync run (`Setup.once`,
  `syncrun.first_plan`, `sides_of`), and that call remembers more than the checks of `new` do (rule 931): every
  request that reads, a list, a search and a count among them (`Remembered(every=True)`, `syncgithub.reads`), so
  that before the yes nothing is read twice. Where `setup` does not take an answer because of what a read said,
  it forgets that one answer and keeps every other (`Setup.read`, `Remembered.forget` with the keys of what that
  read used, which `Remembered.noting` gives, rule 930): the user may mend that on GitHub, as a right that the
  login lacks, and the return key reads the same thing again, while the login, a repository read before and a list
  of issues are not sent a second time. What a read used is what it asked the call for, sent or answered from what
  the call held: so an answer that setup held before the read is forgotten too, as that of a repository in which
  the login may not write and which the checks of the summary read after a yes that they did not take. With the
  keys that the read added alone, that answer would stay, and the return key would get it again. A request that
  GitHub refused left no answer to forget. For a scope that the login lacks it forgets the
  login, whose answer names the scopes (`syncgithub.ACCOUNT`). An address that names a pull request or an issue
  that moved stays one whatever is mended on GitHub, and gets no such offer. Everything is forgotten only after a
  yes that the checks did not take (`Setup.forgotten`), so that the summary is made anew from what both sides hold
  then. The checks after the yes are made through a call of their own and so ask GitHub anew, each thing once:
  rule 806 has them run on what both sides hold then, to find a repository that is out of reach or turned public
  since. Never give them the call of the questions.
  A sync run, `coduck gh sync plan` and a watch remember nothing in this way, since each look must read what is
  there; what a look
  takes from the database of the answers of GitHub about assignees and milestones is rule 895.
- What a project sync with a parent issue keeps in the table `reads` as JSON, in the place of a time, is read as
  nothing kept where it is in another form than this version writes (rule 894, `syncrun.kept_json`): the list of
  sub-issues as last named (`sub_issues_kept`, read by `read_children` and `sets_as_last_read`), the links that its
  sync runs made lately (`linked_lately`) and the parents of the twins beside the list (`parents_kept`). The database
  stays in format 1, so the versions that share it share these rows, and one that this version cannot read must not
  end a look with a traceback: no JSON, as the time that the other rows of the table hold, a value of another kind, or
  an entry of another shape. The list of sub-issues is then read anew, with no tag; nothing is taken as linked lately;
  and the twin of a failure is read with no tag. The next keep writes each row anew in the form of this version.
  `linked_lately` takes a write only where its time is neither older than `DOUBT_SECONDS` nor ahead of the clock (rule
  875): one ahead of the clock, as one kept before the clock of the machine was set back, would be taken until the
  clock caught up with it. Read another row of this kind through `kept_json`, with what says its form, as the two
  rows of rule 895 are read, which any sync config keeps (`Checks.kept_logins`, `Checks.kept_milestones`).
- The GitHub sync sends GitHub no assignee and no milestone that it cannot take (rules 780 to 782): GitHub refuses a
  whole create that names a login it cannot assign, and a whole update that names a milestone the repository lacks.
  What GitHub can take is asked and never assumed (`syncrun.Checks`): whether a login can be assigned to the issues
  of a repository, and the milestones of a repository with the number of each, each asked once at most for a sync
  run, which starts with nothing that an earlier one held (`Sides.anew`), also where one command makes several;
  what a look takes from the database in the place of asking, and when GitHub is asked again, is rule 895, below.
  Only what the sync would send stays local, and what GitHub holds is read as ever. For an assignee the
  answer goes into the attribute value mappings of that repository (`Checks.fitted`, which `Sides.maps` calls): a
  local assignee whose login cannot be assigned there has no counterpart (`syncrun.without`), while the login an
  issue on GitHub holds still means that name. GitHub answers the question exactly in case and assigns a login
  written in any case, so a no is not the last word (rule 841): `Checks.assignable` then reads the list of the
  logins that can be assigned in the repository (`GitHub.assignees`), once in a sync run and only where a login
  was answered 404, and answers a login that the list holds in another case in the spelling of the list. Such a
  login does not stay local: `syncrun.as_github_spells` gives the mapping in which the rows that name it hold it
  as GitHub spells it, and a login that no row named a row of its own, with that spelling on both sides, so that
  the spelling of the list is the one sent, in a create and in an add, while the local side keeps its own spelling
  and the login on GitHub means what it meant, since a login is compared without regard to case: it arrives as
  GitHub spells it, whatever case the local issues of the sync run write it in. A list that GitHub refuses holds
  no login, and the login stays local as before. So the plan, a function of its World, holds no write of such a login,
  a create leaves it out (`syncrun.carried`), and the merge leaves it where it is and names it as its sync base
  takes it in (`Merged.unmapped`); since the sync base then holds it beside what the two sides share,
  `syncrun.taking_part` takes it out of the sync base a sync run merges with once GitHub can assign it, so that the
  merge reads it as gained since and the sync run writes it. A milestone is one value, and its sync base holds
  nothing but what the two sides last shared: a milestone whose title the repository lacks keeps its counterpart,
  and only its write to a twin is kept back (`Checks.keeps_back`). A create leaves it out (`Checks.creating`), the
  commit of a new pair makes no write of it, and for a pair whose merge would write it `taking_part` gives the merge
  a sync base that holds what the two sides hold now, so that the plan holds no write, while the pairs cache keeps
  the sync base as it was, also for a file under a new path (`Run.edit`). So a milestone that both sides held and
  GitHub renamed or deleted arrives as any change made there, and one that stays local while GitHub changes the
  milestone of the twin is a conflict, never a write over that change. A pair with no sync base of its milestone, as
  one found through its twin field, keeps a milestone that the repository lacks back as well, where its twin holds
  another or none: it is no conflict while GitHub cannot take the local one, and the conflict of rule 653 once the
  repository has it. The World of a plan holds no pair for one that the plan finds, so `syncplan.plan` keeps no
  milestone of such a pair back. `syncrun.planned`, from which `plan`, `new` and a sync run take the plan, therefore
  puts the steps and the open items of the merge of such a pair by `taking_part` in the place of those the plan
  holds for it (`syncrun.as_a_sync_run_merges`): a plan holds the writes a sync run makes and the open items it
  leaves, and the sync run merges such a pair no second time. What stays local `Run.stay_local` writes as the entry
  `stays-local` of the sync log: once, and again only after the value changed, which for a milestone it reads from
  the last entry of the sync log about the milestone of the local issue. The report of a sync run names each such
  entry that the sync run wrote, in `stays_local` and in a line `stays local` (`syncplan.report_json`, rule 638),
  whatever its sync attribute, since a report is made from the sync log. It is no open item and no failure, and
  changes no exit status. The values asked about are the assignees and the milestones of the local issues that a
  sync run may write, those that have a twin or are in the local sync set (`syncrun.may_send`), for every repository
  a look meets, so that a twin elsewhere is asked about in its own repository; a command that makes the mappings
  before its first look, as one that finishes a create, reads the local issues for it. A milestone goes to GitHub by
  its number (`Checks.number`), which refuses a title the repository lacks and never sends it, and the sync creates
  no milestone: no request of `syncgithub.py` does. Assignees go as additions and removals (rule 695), and an answer
  that leaves a login out is a step that failed (rule 745). In a sync config for CoDuck the reviewer's name stands
  for a login (`syncrun.stands_for`), `username` or else the login gh runs as, in the mapping and so in the filter
  of both sides; for files no name does. A local assignee written as that login is the reviewer (rule 840): the
  built-in row of the reviewer's name holds the login as a second local value (`syncvalues.own_row`), so both
  local spellings are written to GitHub as the login, once, the login arrives as the reviewer's name, the first
  of the two, and a local issue that names either holds the login already, so that the merge writes nothing and
  names nobody twice. The login stands there as a spelling of the name: where a row of the sync config names the
  reviewer's name, the row holds the name alone and the login is left with no counterpart, as before, and a row
  that names the login takes it over on the side it names it on, as it takes any value (rule 637). A sync base
  that an earlier version left with the login in its local half alone gives it up as one that stayed local does
  (`syncrun.without_what_stayed`), so the next sync run writes it to the twin.
- What GitHub answered about what it can take is kept between looks (rule 895), since each such request counts
  against the hourly limit while the lists of a look with nothing changed are answered as not modified: a watch
  would else ask about every assignee at every poll. The database keeps, for a sync config, that a login can be
  assigned to the issues of a repository, as GitHub spells it, and the milestones of a repository with their
  numbers, each with the time of the answer (`syncrun.assignable_in`, `syncrun.milestones_of`). They are rows of the
  table `reads`, a JSON value in the place of a time, as what a sync run linked lately is (rule 875): the database
  stays in format 1, so one that an earlier version made is used as it is, and an earlier version opens one that
  holds them and reads none of them. A look takes such an answer while it is younger than `syncrun.ANSWER_SECONDS`,
  an hour, counted from the answer and not from the last look that took it, and asks GitHub otherwise, keeping
  what it gets (`Checks.assignable`, `Checks.milestones`); so `plan_of` keeps these answers too, and nothing else.
  An answer of a time ahead of the clock, as one kept before the clock was set back, is not taken either: it is
  asked again (`syncrun.young`), since it would else be taken until the clock reached that time and for an hour
  more. No format number tells the versions that write these rows apart, so a row, or the answer about one
  login in it, that holds another form than this version keeps there is nothing kept, and never an error of the
  look: no JSON, as the time that the other sources hold, another JSON value, a time that is no number, a spelling
  that is no text, a number of a milestone that is no whole number (`Checks.kept_logins`,
  `Checks.kept_milestones`, each through `syncrun.kept_json`, the one reader of such a row, rule 894). The look asks
  GitHub, and what it keeps takes the place of what was there.
  Only what GitHub can take is kept. That a login cannot be assigned is asked by every look, and a kept list of
  milestones that lacks a title asked for is read anew, since the login may have been given access and the
  milestone made since: the sync run after that sends them, as before. A kept answer goes into no request. A look
  asks for a list by the number of a milestone as GitHub gives it now (`syncrun.asked_of`), and a sync run whose
  plan sends GitHub an assignee or a milestone, in a create, an add or an update (`syncrun.sends`), asks GitHub
  again what its look took from the database before it carries the plan out, or shows it for the agreement
  (`syncrun.planned`, `Checks.again`); where GitHub answers otherwise now, both sides are looked at and planned
  again by those answers. So a sync run asks about each login it sends, as rule 781 says, a login that lost its
  access and a milestone that was deleted within the hour stay local as any other, and only the plan of
  `coduck gh sync plan` can hold a write of one that the sync run then does not make. The one write that goes by
  a kept answer all the same is that to a twin which moved, between the look and its write, to a repository that
  the look did not meet. A write of an assignee or of a milestone that GitHub refuses or answers with another
  value, and a create that carried one and that GitHub refuses, fails as before, and drops what the database kept
  about the assignees or the milestones of that repository, with what the sync run holds of them (`Checks.drop`),
  so that the next look, of the same sync run where it makes another round, asks GitHub again.
  `coduck gh sync new` and `coduck gh sync setup` take no kept
  answer for the plan they show (`Sides.afresh`): they ask GitHub afresh and keep what they get under the name of
  their sync config, setup before its yes. Keeping an answer never fails a look: where another process
  holds a write of the database open for longer than the database waits, nothing is kept, and the next look asks
  again (`Checks.keep`).
- `coduck gh sync watch` is a loop of sync runs of one sync config for issues in CoDuck (`syncrun.watch`, rules 785
  to 790), refused for files. It reads the state repository that its command chose as it started, so a switch
  changes nothing of what it works on. It starts a sync run only for what changed: as it starts; for a line that
  `coduck watch` gives, read in its own process through `watch.tips`, `watch.changes` and `watch.lines` by the
  signal of a change and the fallback of `coduck watch`, where the line is of the project of a project sync, or of
  a local issue that the last plan of the watch had in the sync set of its sync config or among the pairs it merges
  (`Run.synced`), or that is in the sync set as it is now (`syncrun.heard`); at a poll, `POLL_SECONDS` or else the
  `poll_interval` of the sync config after the last sync run ended, read from the module at each turn; and for a
  choice in `waiting` for one of those local issues that was not there when its last sync run started, read with no
  lock. That an issue has a twin, or a pair in the pairs cache, starts nothing: the pairs cache and the choices of
  a state repository hold those of every sync config of it. Its filter leaves out the changes made under
  `syncstores.WRITER`, so what a sync run writes starts none; what the sync writes under another name, as a comment
  under the login of its author, starts one more. A sync run of the watch (`syncrun.turn`) is a `Run` with
  `Asked("watch")` inside `syncdb.lock(True)`, so it waits where `run` is refused, and it takes its sync config
  again once it holds the lock (`at_home`), since `coduck gh sync retire` takes no lock: a sync config retired
  during the wait gets no sync run, and an agreement that came meanwhile holds. Its database is `Told`, which
  prints each entry of the sync log once the transaction that wrote it is committed, so a line never tells of a
  step that was undone. A watch never makes the first creates of a sync config: while `agreed` is not set, such a
  sync run carries out its plan without the creates (`Run.allowed`) and ends with 3 where it held one back, as a
  sync run that leaves creates for a later one, and only a sync run that the user agreed to sets `agreed`. The
  watch ends with 130 on an interrupt, and by a refusal, exit 1, once a sync run of it is refused for another
  reason than `Away`, a gh that got no answer from GitHub, which it waits out: until the next poll it starts no
  sync run, whatever changed meanwhile, since the sync run of the poll reads all of it. A gh that has no login
  (`gh.NoLogin`, rule 827) is no kind of `Away`, so the watch ends with 1 for it, in its words. `Away` is the
  refusal of
  a sync run for a request that failed in a way that goes away (`Passing`), wherever a sync run is refused for a
  request: in `reached`, in `planned`, and in `Run.finish_creates`, where a create in doubt cannot be looked up;
  where GitHub refused the request (`Refusal`), the refusal is `Unreachable` alone and ends the watch. It ends by a
  refusal as well once its output is closed, which it learns between two sync runs as `coduck watch` does
  (`watch.closed`) and during one at the line it writes (`syncrun.Output`), through the stream that takes a write
  to a reader that went and keeps that it did (`watch.Quiet`, rule 910), and ends once the sync run is over.
  No module of the GitHub sync may look a program up (rule 580), so the watch learns that gh is gone from its row:
  before each sync run it runs again what the row checks first (`Command.first`), which `synccommands.watch_command`
  hands it.
- The sync of comments (rules 792 to 800) is for CoDuck alone, where the sync config syncs `comments`, and works on
  the mirrored thread of each pair that a sync run merges. Its plan is a function of the World as every plan is:
  `syncplan.comment_sets` reads the three sets of a thread from the addresses its messages hold and the comments of
  the twin, so a message that holds an address counts as posted whatever issue its comment is on, and a comment is
  brought in only while no message holds its address. A message and a comment are paired by the number of the
  comment (`syncplan.comment_number`, the digits at the end of the address), never by the whole address, which
  changes when GitHub transfers the issue; compare a message with a comment through that function alone. A message
  takes the text of its comment (`syncplan.edited_comments`) where the two differ and the comment was made or
  edited at or after the update time of the twin at which its comments were last read (`World.comments_since`),
  or those comments were never read: so an edit on GitHub and a text that GitHub keeps otherwise than it was sent
  are both followed, once. A step of the comments holds ids and addresses and never a text, so the sync log holds
  none: the sync run takes the text of a message from the thread and that of a comment from the comments its look
  read.
- The sync posts a message once. The first entry of a `post` is committed before the request, and the request is
  sent once, with the text as it is. Its answer is compared with that text, as every answer is (rule 745), but a
  post whose answer holds another text is `done` and not `failed`, since a step that failed after GitHub made the
  comment would post it again: its address is written into the message, its last entry says that GitHub keeps
  another text, and the message takes that text as an edit at the next read of the comments. A post that got no
  answer stays open. While a post is open, the local issue and the twin of its step are in `World.held`, whichever
  sync config began it, and `syncplan.comment_steps` makes no step on the thread of a pair that `World.held`
  names, nor does a look read the comments of its twin (`syncrun.conversing`): the post may have made a comment
  that no message holds the address of yet, and a `receive` of it would leave a second message and, after the
  lookup found no comment free, a second post. That holds in a later round, in a later sync run and for another
  sync config alike. The next sync run of its sync config finishes an open post before its plan
  (`Run.finish_comments`, on the row of `syncplan.recovery`), each entry it writes holding that sync run, so that
  its report holds the post in `posted` as it holds a write that it finished in `pushed`: from the address its
  entry holds, or, once its first entry is `DOUBT_SECONDS` old, since GitHub listed a new comment at once the one
  time that was measured and promises nothing, from the comments that its own login wrote on the twin since the
  step began, by the text of the
  message, never a comment that a message of the thread holds. A `receive` that was left open is `done` where a
  message holds the address of its comment, and an `edit-message` once both sides are read and the message has the
  text of its comment (`Run.close_edits`); each is `failed` otherwise and made again by the plan. A post that
  GitHub refused is a failure of `comments` of its issue, kept with the id of its message: while that message is
  the first of the thread without an address, the failure stays and nothing of the thread is posted, and comments
  still arrive; the look judges it on the thread of its issue whether a sync run merges the pair or not, as it
  judges every failure that stays. `coduck gh sync retry` takes it out of the failures that stay as it takes any
  (`Look.retried`), and the plan then posts the message and those behind it.
- What the database adds to the comments is only when to read: under the source `syncrun.comments_of` of a twin,
  `reads` keeps for a sync config the update time of the twin at which its comments were read and every step they
  gave was done, and a look reads the comments of a twin whose update time is another (rule 698); so a sync run
  that stopped before those steps reads them again, and a database that was lost costs one read of each twin.
  Only a sync run keeps that time (`Run.converse`), since a plan writes nothing but the answers of rule 895: so
  every plan of a sync config that made no sync run yet reads the comments of each twin of its pairs. A sync
  config that takes the place of another of the same local issue store, and that syncs the comments, is handed
  the times that the old one kept, in the transaction of its registration (rule 926, `syncrun.handed_over`): a
  mirrored thread is that of a local issue, whichever sync config carried it, so the new one goes on as a sync
  run of the old one would, and the plan of its registration and each plan before its first sync run read the
  comments of a twin only where it changed since. A sync config that takes the place of none and finds pairs, as
  where another sync config of the store made them, still reads the comments of each twin at every plan until its
  first sync run: sparing it would take a look that reads the time another sync config of the store kept, or a
  plan that keeps the comments it read. A
  comment that arrives is written under the login of its author, as `common.Writer(login, common.AGENT)`, which is
  why `coduck watch` names it though the sync wrote it; an address and an edit are written as `syncstores.WRITER`.
- `coduck gh sync setup` is the guided way to a sync config (rules 805 to 809): `syncsetup.py` holds it, and its
  row in `cli.py` names `syncsetup.arguments` and `syncsetup.command`. Rule 805: it asks at whatever its standard
  input is. Input that is no terminal is read line by line, each answer printed after its prompt, and an argument
  answers its question (rule 932); it is refused only without gh. Rule 806: it reads both sides to show what is
  there and writes nothing, anywhere, before the yes to its last question, but for the answers of rule 895 in the
  database of the GitHub sync: no file, no product, no project, no sync config, and no request that writes to
  GitHub. For its summary it runs `syncrun.registration`, the checks of `new` and no others, on the text it built,
  and makes the plan of a first sync run (`syncrun.first_plan`), which writes nothing as `plan_of` writes nothing
  and keeps in the database what `plan_of` keeps there; it makes that plan of the sync config without its
  comments, so that the look reads none (rule 931). A product and a project that the user asked for are not
  there when those checks run, so `registration` is given their names (`making`), and the checks that they are
  there take them as there (`syncrun.state_repository`); no look can read the board of a project that is not
  there, so for one the plan is counted from the sub-issues that were read at the address and that the rules pass
  (`Setup.plan_of_a_new_project`), and for a GitHub Project, whose items are read without their values, from all of
  its issues. A sync config that the checks refuse ends nothing: the refusal stands above the summary, in the
  words of `new`, with the number of the line that holds what was refused, which `syncrun.about` keeps on the
  refusal as the part of the sync config that the check is about, its `part`, a field of `common.Refused`
  (`syncsetup.LINE_OF`, rule 929). After the yes, before anything is made, a product and a project that setup is
  about to make get the names that are free then (`Setup.named_anew`): the sync config names them by the next id
  of the moment their row was picked, which another command may have taken since, and the makers refuse a name
  whose id is taken. Where a name changed, setup goes back to the summary with nothing written and one line at
  line 2. Then the checks run once more, through a call of their own: where they refuse, where a repository that the
  agreement of a registration is about turned public since the summary, or where a file came to be at the
  path of the copy, setup goes back to the summary with nothing written (`Setup.confirmed`). That repository is the one
  that `syncrun.registration` asks the agreement for, and `Setup.public` follows it for the warning above the last
  question and for its capital: the repository in which the sync creates issues; where issues are selected on GitHub
  alone, so that none is created there, the repository whose issues are synced (rule 939); and for a parent issue to
  create, the repository in which it is created and that of the issue above it (rule 947). One that turned public is
  refused with the number of the line that holds it: line 4 for the one in which the sync creates issues, and line 1
  for the one whose issues are synced, where issues are selected on GitHub alone, and for another one in which the
  sync writes for a parent issue to create, as that of the issue above it, in the words of
  `Registration.open_to_all`. Only then it makes
  the product, by the maker of `coduck product new` with its title alone, and the project, by the maker of `coduck
  project new`, each under the command user's name and with the name that the sync config gave it, and saves the
  sync config through `syncrun.kept`, the one write of a registration, which `syncrun.register` makes too, with the
  sync config it takes the place of, so that what it saves is what `coduck gh sync new` with `-r OLD` would. Rule 807:
  the sync config is the
  data that the answers hold, and its text a function of that data alone (`syncsetup.toml_of`): the format, the
  local side, the side of GitHub, each with its filter, then `[sync]`, the rows and the filter of both sides, every
  key in the order of the schema, `create_with` of a side as one line with the table of its labels, the last of the
  values of its side; so both ways in, from GitHub and from this machine, give the same bytes for the
  same answers. Rule 808: the first question takes what to sync as one address, and the next where it lands, one
  list that is always shown but where a fact settles it: a project whose twin field names the issue, the project
  of a sync config that syncs the same thing, which setup then goes on as the replacement of, and for an issue a
  CoDuck without a product, which is then made after the yes. The sync configs that it holds the thing against are
  read as every command reads one (`Setup.others`, rule 940), so one that creates its parent issue syncs the issue
  that it created. From this machine the replacement is found once the side of GitHub is known, and again at line 1
  (`Setup.takes_the_place`, `Setup.replaced`): a sync config that pairs the project with the issue or the GitHub
  Project of the address,
  and for a new issue one that creates the parent issue of the same project and has none yet, so that no two sync
  configs create one. For a new issue the side of GitHub is known once its row is picked, so the warning comes
  there, before the questions of the new issue, and is not said again when they are answered (`Setup.goes_to`,
  `Setup.said_replacing`). From this machine the row of a project names each sync config that syncs it, as the row
  of a product says what it is synced with: `N issues on its board, synced by NAME`, for a project sync that
  pairs it with an issue or a GitHub Project and for one that is to create its issue (`Setup.on_this_machine`).
  The marked row is the product that is synced with the
  same repository, else the only product, else none. From this machine the second question is where on GitHub it goes: a
  question for an address, but for a project of CoDuck whose twin field is empty, where it is one list (`Setup.goes_to`)
  that takes the address of an issue or of a GitHub Project and has a row for a new issue, which the sync creates from
  the project (rule 929). Everything else is a default on the summary; setup asks
  before the summary only what it holds no default for: a state word of the files that no row names, which is no
  state the sync config knows, so its question has no default; the repository of a new issue for a GitHub Project
  that holds no issue; the path of a new file where one in the folder of the pattern would not match the pattern;
  and which issues, above `syncsetup.LARGE` selected issues of a repository, before they are read. Rule 809: every
  sync config that the schema of format 1 takes can be built, and every key is reached through a line of the
  summary (`Setup.opened`): a filter, what is synced, a setting and a row enter the data only where
  `syncconfig.checked` takes the sync config with them (`Setup.kept`), in a line the return key keeps a value, a
  typed value is written also where it says what holds without it, and `none` takes it out. Three things that the
  schema takes are not built, since they do nothing: `username` of a sync config for files, where nothing stands
  for a login, so line 7 asks for the login for CoDuck alone; and a filter of CoDuck that names a project which
  CoDuck does not hold, which passes no issue, so the rule of a project is asked for its side first and takes on
  the side of CoDuck a project that is there, by its name, its id or its words (`Setup.rule`). A third is `create_with`
  of a side on which the sync config creates no issue, the side of GitHub with `select = "github"` and the local side
  with `select = "local"`: line 4 asks nothing for that side, and setup writes no `create_with` there
  (`Setup.given_labels`). The three
  keys of rules 938 to 940 are built as every other: `select` at line 3, `create_with` at line 4, and a parent issue to
  create at the list of where a project goes on GitHub and at line 1, from this machine alone, since no address names an
  issue that is not there. A list of a line follows the rule of every line: the return key keeps what holds and
  writes nothing, and a row that the user names is written also where it is the one that holds
  (`Setup.named_row`), so a typed 1 at line 3 writes `select = "both"`. The row that setup
  writes for an issue status that the owner of a repository made (`Setup.status_row`) changes how no other value is
  carried where a row can say so: the state the user chose keeps its row of the built-in table, with the issue
  status after its own, and `paused` alone, which stands behind `todo`, gets a row of its own; after every row
  setup says what the row changed, from the attribute value mapping itself (`Setup.carried`). The state of a rule
  that is asked for on GitHub holds issue statuses and is checked against those of the repository, since a local
  state named there passes no issue. A GitHub Project is not read where the answers of GitHub name the scopes of
  the login of gh and `project` is none of them (rule 843): `Setup.github_project` refuses it first, in
  `syncrun.NO_SCOPE`, the one sentence that `registration` refuses such a sync config with. What setup shows is
  what a person who has never seen the sync needs to say yes (rule 844): line 3 says that the closed issues of a
  repository come along, and counts for CoDuck the issues in todo or further, with how many in inbox or proposed
  stay behind, wherever the local filter names no state; line 7 names the reviewer with the login that the name
  stands for; and a name that is taken gets a number. What it sends GitHub before the first sync run are requests
  that read, through `syncgithub.GitHub`; it makes no repository and no GitHub Project. Its row is a loop, since it
  waits on a person and what it reads when it saves must be read then, and it runs no recovery of the log of
  actions as it starts: it reads the state repository as a registration does, when it asks where the address
  lands, and takes one that it cannot read as one that holds nothing, with a warning that says why, so that a
  machine without a state repository sets up a sync of files.
- The plain form of setup, and how it ends (rule 927). The wizard hands its lines to one part that prints them and
  reads the answers, `syncsetup.Plain`: a question, a list with its rows and its marked row, a result, a warning,
  a refusal, the summary and a step of progress. The wizard decides nothing by how they look, so the other form of
  that part, the drawn form of rule 933, changes no question, no answer and nothing that is written. In the plain form a question starts in
  column 1 and everything else is indented; an answer is a line at `> `; the markers are the words `ok:`,
  `warning:` and `not taken:`; a list names the row that the return key takes in its question, since it draws no
  mark; a text is broken between words so that no line of it is wider than `syncsetup.WIDTH`, a row of a list that
  would pass `syncsetup.WIDE` columns, 80, is broken at a blank, what stands beside it under where that starts and
  a row with nothing beside it under its words, and a row that would pass the width in that column, or take more
  lines than without it, as beside a long name, has no column: what stands beside it follows its words after four
  blanks, and the row goes on under its words (`syncsetup.numbered`), a title is cut after
  `syncsetup.CUT` characters and an address never; and an answer that came from an input that is no terminal is printed after its prompt. A no at `Set it
  up?` ends setup with 0 and the line that nothing was written. An interrupt or the end of the input ends it with
  1 and one line, which names the command once, as `gh sync setup` behind the `coduck:` that every refusal starts
  with: before the yes that nothing was written (`syncsetup.STOPPED`), a line of 73 columns, after it what was
  made and the command that finishes
  (`Setup.left`), `coduck gh sync run NAME` once the sync config is saved, and else setup again with what the user
  gave and what was made: the address with its labels as `named` reads them back (`Thing.typed`, one word with
  commas where an issue carries any one of them), the project that was made, or the product where no project was,
  and `-a NAME` where the user gave the name. What was made is kept by its names (`Setup.made_as`), never read
  back from the words of a line. That one line starts on a line of its own: where setup is stopped at a prompt,
  the form ends the line of the prompt and hands it over at once (`Plain.left`), so that the line on standard
  error stands below it also where standard output and standard error are one pipe.
  After the yes setup offers the first sync run, whose capital is a yes where the plan
  creates nothing on GitHub and a no where it does or is not known, so that the return key never creates an issue
  there; with `-y` it is not offered. That run is `syncrun.run` as `coduck gh sync run NAME -y` makes it, with the
  agreement recorded as that command records it. Where it ended with 0, setup says in one line what it created;
  where it failed or left open items, setup prints its report as `coduck gh sync run` prints it and ends with its
  exit status. The form prints that report (`Plain.report`): the plain form each line as it is, and the drawn form
  with each line that is wider than the terminal broken at a blank, what follows set in four columns further
  than the line, so that the terminal cuts no word (`Drawn.report`); the blanks between the columns of a line
  stay, and a word that is wider than the terminal by itself stays whole. A no at that offer ends with 0. The last
  lines name the commands that come next, each with what
  it does beside it (`Setup.from_here`); where such a line would pass `syncsetup.WIDE` columns, 80, as with a long
  name of the sync config, the words of every command stand on the line below it, indented.
- The two forms of setup, and which one it takes (rule 933). `syncsetup.chosen` gives the form and `command` hands
  it to `Setup`: the drawn form, `syncsetup.Drawn`, where standard input and standard output are both a terminal,
  `TERM` is not `dumb` and the terminal has `syncsetup.NARROW` columns, 40, or more; the plain form,
  `syncsetup.Plain`, everywhere else, so that a pipe, an agent and every test that reads a pipe see the plain form.
  A `TERM` that is not set is not `dumb`. The drawn form takes the characters of UTF-8 (`syncsetup.UTF8`) where the
  encoding of the locale is UTF-8, as `locale.getencoding` gives it, which Python's UTF-8 mode does not change, so
  that `LC_ALL=C` gives the characters of ASCII (`syncsetup.ASCII`) though Python would write UTF-8 there; and it
  has colour unless `NO_COLOR` is set and not empty. The drawn form changes no question, no answer and nothing
  that is written: the wizard calls on it what it calls on the plain form, and three things more that are of the
  look alone, `opened` before the first question, `cut` for a title and `left` where setup is stopped, while
  `command` calls `still` however setup ends; the plain form answers each with nothing or with what it did before.
  `again` is the prompt alone of rule 930, a line in both forms: the drawn form reads no key for it, also below a
  list whose row was taken, so that the return key there is no marked row.
  The drawn form adds no word and takes none away, but for four places where it has the words of the design: the
  question of a list names its keys, where the plain form names the row that the return key takes; `The first sync
  run` stands in a rule of the summary, so the first line below that rule starts with `would create`; the heading
  of the summary has no colon; and a step of progress has no ` ...`. No other module of CoDuck knows of the two
  forms, and the drawn form uses the standard library alone.
- The lines of the drawn form (rule 934). It opens with a banner of three lines and an empty one (`Drawn.opened`):
  a duck of ASCII, beside it `CoDuck VERSION   sync setup` with the version of the package, and `Ctrl-C leaves at
  any moment, and nothing is written before your yes.` A marker stands in column 1 and all else is indented: `?`
  before a question, `›` where the user types, `✓` before what was read or done, `!` before a warning and `✗`
  before an answer that was not taken. A short answer is typed on the line of its question, which the form tells
  from the question alone: it takes one line, has no rows below it and ends with a question mark or with a
  bracket, as `[Y/n]` and `[the-split-view]`. Any other answer, as an address, is typed at `›` on a line below the
  question, and so is every answer after one that was not taken. A list prints its rows as the plain form does
  (`syncsetup.numbered`), with `›` in the place of a blank before the number of the marked row; one that takes something
  beside a row, as the list of where a project goes on GitHub takes an address, names it in its question, after the keys
  and the number, and in the plain form after the number (`syncsetup.hinted`). The summary starts
  after an empty line and stands between three rules, `┌─ What would be set up`, `├─ The first sync run` and `└`,
  behind a gutter `│` and with no border on the right, so that an address that is wider than a line breaks none; a
  changed line has a star after its number. Nothing is drawn wider than `syncsetup.WIDE` columns, 80: a rule is 78
  wide, and a text is broken between words within 78, the text of a line of the summary within `syncsetup.TEXT`.
  On a narrower terminal a rule and a text are two columns narrower than the terminal (`Drawn.width`), whose size
  is asked at each use. A row of a list that would pass `syncsetup.WIDE` columns, or those of a narrower terminal,
  is broken at a blank as the plain form breaks it, within the columns of that terminal (`syncsetup.numbered`),
  and `Drawn.listed` holds each row as
  its lines: the mark stands at the first line of the marked row, and every line of that row has the colour of
  the mark (`Drawn.row`). A line that the wizard hands over as it is and an address are never
  broken or cut by the form, but for the lines of the report of a first sync run (rule 927); a title is cut after `syncsetup.CUT` characters, with `…`. Where the locale is not
  UTF-8 (`syncsetup.Signs`), `>`, `+` and `x` stand for `›`, `✓` and `✗`, the cut is three full stops, the spinner
  has the four frames `|`, `/`, `-` and `\`, the question of a list names its keys as `up, down`, and the rules are
  of `+`, `=` and `|`: a rule of ASCII is of `=`, since no source and no document holds a run of hyphens.
- The line of progress (rule 935). In the drawn form a step of progress is one line, a frame of the spinner, a
  blank and what is read (`Drawn.progress`), over which a thread draws the next frame from the start of the line
  every `syncsetup.TICK` seconds, a tenth (`Drawn.turn`): the ten frames `⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏`. Whatever the form prints or
  reads next first ends that line (`Drawn.still`): the thread is told to stop and has ended, and then the line is
  erased from its start, so that the next line stands in its place, as the `✓` line of what was read or the `✗`
  line of why it was not, and no frame stays on the terminal. Where setup is stopped while the line turns, the
  line goes the same way (`Drawn.left`), and `command` ends it however setup ends. What is read is cut where it
  would not fit the line, since a line that the terminal breaks cannot be drawn over; that is the one place where
  the form cuts an address, and the line that follows names it whole.
- The keys of a list, the settings of the terminal and how the drawn form is left (rule 936). A text answer is a
  line that the terminal itself reads, in the settings it has, so that paste and its own editing work as in a
  shell. The answer of a list alone is read key by key (`Drawn.keyed`, `syncsetup.pressed`): `↑` and `↓` move the
  mark and the return key takes the marked row, whose number is then shown where the user types, as a number
  that was typed is, so that no prompt stays alone under a list whose row was taken; a number, a name or an address that
  is typed is shown where the user types, is
  mended with the keys of the terminal that erase a character and the line, and wins over the mark at the return
  key. The return key on the row that was marked when the list was drawn is handed to the wizard as the plain form
  hands the return key over, as no answer, and a row that the mark was moved to by its number (`Drawn.start`), so that
  the wizard tells a row that the user left as it was from one that the user named (rule 809). What was typed is
  drawn anew at each key, which a line that the terminal breaks cannot be, so of a text that is
  wider than the line, as an address that was pasted, the end is shown, where the user types and erases and where an
  address names its issue, with the cut of the set before it, and the text is taken whole
  (`Drawn.fitting`); the form measures no more of the text than the line shows, so that what a key costs does not grow
  with what was typed before it. With no default the mark starts on no row: the return key alone then asks again,
  the down key puts the mark
  on the first row and the up key on the last; at either end of the list the mark stays where it is. The list is
  drawn once. A move draws the row that the mark left and the row it came to where they stand, each line of a row
  that the form broke, also below the
  lines of answers that were not taken, and puts the cursor back (`Drawn.marks`), for which the form counts the
  lines of the terminal that it printed under the list and those of the rows (`Drawn.below`, `Drawn.tall`,
  `Drawn.rows_tall`). So the keys are those of a
  list whose rows the terminal shows whole above the cursor: a list with as many rows as the terminal has lines
  says in its question what the plain form says, and such a list, as one that moved out of reach under lines of
  answers that were not taken, is answered by a line: a number, a name, or the return key for the marked row,
  whose number the form then writes on the line of the prompt (`Drawn.answer`): one line above the cursor, which
  the terminal put on the next line when it showed the return key, and in the line of the cursor where the key
  for the end of the input handed over a line of blanks. For
  the keys the terminal hands over each key at once and shows none (`tty.setcbreak`), with its key of an interrupt
  left on. These settings are changed in `Drawn.keyed` alone, without a loss of what was typed before, and before
  the prompt is printed; they are put back in its one `finally`, whatever ends the list: an answer, an interrupt,
  the end of the input or an error. Ctrl-C at any question, a list among them, and the end of the input leave
  setup as rule 927 says, with 1 and one line; the form first ends the line of progress and the line that the
  cursor stood in (`Drawn.left`), so that this line starts at the start of a line of the terminal.
- Colour and weight in the drawn form (rule 937, `Drawn.styled`). Yellow are the duck and `!`, green `✓`, red `✗`,
  and cyan `?`, `›` and the marked row; bold are the questions, the labels of the summary, the headings in its
  rules and the numbers of the first sync run (`syncsetup.COUNT`), which are those of its sentences and none of a
  name or an address; dim are the line of the banner on Ctrl-C, the keys in the question of a list, the rules,
  the gutter and the lines below the summary. Each code is closed where its text ends. None carries a meaning
  alone: without the codes the drawn form prints the same characters. All are left out where `NO_COLOR` is set
  and not empty.
- What an address names (rule 928). `syncsetup.named` reads one answer as a thing on GitHub and asks GitHub
  nothing: an issue as `OWNER/NAME#N` or by its page, with whatever a browser adds; a repository as `OWNER/NAME`,
  by its page, by the page of a label, by a search of its issues, or with `label:NAME` after it; a GitHub Project
  as `orgs/NAME/projects/N`, `users/NAME/projects/N` or by its page. An issue is a project sync, a repository a
  product sync, and a GitHub Project a project sync, so nothing asks which. Labels that each stand in a word of
  their own are all asked for, as GitHub reads a search, and several in one word with commas any one; of a search
  the labels are taken and the other words are named and left out. The labels are written as the filter on
  GitHub. A pull request and an owner are read as what they are, which setup then says; an owner is named by its
  page or by its name with a slash after it, as `NAME/`. Any other text is not taken in a line that says what it
  is: a word alone, as `hello`, names no account, and what is none of the things that can be pasted gets one
  line with the forms that can (`syncsetup.NO_ADDRESS`). The first word is judged first: several words whose first is no
  address, as `hello world`, get that line, and the line for a word after an address that is no `label:NAME` is for
  words after what is one. The host is that of `links.default_forge`.
- The summary of setup (rule 929). It has seven numbered lines in the order of the user's concern, `Setup.lines`:
  on GitHub, in CoDuck, which issues, new issues, kept equal, the name, and the other settings; below them what the
  first sync run would create and leave to settle, with the links of a plan (`Setup.first_run_lines`). That part
  is never left out without a word. While the checks refuse the sync config of the answers there is no plan, so
  no number and no link, and one line stands in their place, in the plain form below line 7 and in the drawn form
  under the rule of the first sync run, broken within the width of the form as every line is. Where the refusal
  names a line of the summary it is `syncsetup.UNTIL_TAKEN`, `The first sync run cannot be planned until the lines
  above are taken.` Where it names none, since its check is about no part of the sync config, as the open step of
  the sync config that setup replaces (`syncrun.retirable`, rule 825), no line holds what was refused, the refusal
  stands above the summary without `line N:`, and the line is `syncsetup.UNTIL_MENDED`, `The first sync run cannot
  be planned until what is not taken above the summary is mended.` Where the checks hold and the
  plan cannot be made just then, a line says so and names the command that prints the plan. A plan that creates
  nothing from a side has no link for that side (rule 733), and the line of what the run would create stands.
  The address
  on GitHub among those links follows the rules of line 3 where GitHub's search can say them (`Setup.page`): for a
  repository the link of the plan is a search of its issues, and setup writes the words of that search anew: a
  label, every one of several in a word of its own and any one of several in one word with commas, one author,
  one milestone, `is:open` for the rule of the open ones and `assignee:LOGIN` for an assignee, one or every one of
  several. A rule of both sides holds names of CoDuck, and an issue on GitHub passes it with a value that the
  attribute value mapping counts as the same (`syncplan.selected_on_github`), so the search names each value by
  what it stands for on GitHub (`Setup.there_of`, `syncrun.there_of`): a label by every name it has there, with
  commas, of which
  GitHub's search takes any one, and a milestone and an assignee where they have one name there, the reviewer's
  name by the login it stands for. The link of a plan names a label and a milestone so itself (rule 733,
  `syncrun.page_of`), and there is one way for both: the words of the labels and of a milestone are those of
  `syncrun.label_words` and `syncrun.milestone_words` in the link of `coduck gh sync plan` and in the address of
  setup alike, and the link of a plan leaves out what setup names in a line below its address, a label of both
  sides with no name on GitHub and a milestone with none or several. What the address cannot say, a state that is not the open ones, a GitHub
  Project, a date, one of several milestones, assignees or authors, a milestone or an assignee of both sides with
  several names on GitHub, a value of both sides with none, and on the page of an issue or of a GitHub Project
  every rule, is named in a line below it, which says that the address also shows issues left out by those rules.
  The address of CoDuck's page is the link of a plan, with the filter of the sync config (rule 733,
  `syncrun.without_twin`), and a line below it counts issues that the run would not create only where a filter
  cannot leave them out and the list shows one; a second line counts the issues of the inbox that the run would
  create a twin from, which the list does not show, only where there is one.
  Where that address is a search for a label that a new issue on GitHub does not get (`Setup.unpicked`), a line
  below it says that it does not show the issues that the sync creates there without that label. The
  numbers
  of GitHub are those of the plan, and those of CoDuck are counted on the local issues as a sync run reads them
  (`Setup.rooted`, `syncplan.selected_locally`). The name is no question (`Setup.default_name`): for a project the
  words of its title, cut at the last whole word within 24 characters, and where the first word alone is longer
  the first 24 characters of that word; for a product the name of the repository and then the labels of the
  address; `sync` for a title that holds no word; with a number after it where a sync config has that name,
  retired or not.
  No file is written unless line 6 names a path for a copy, which is written after the yes and over no file. A
  number at the last question opens that line, several numbers several lines, and the summary is printed again
  with a star at each line whose text changed; `file` prints the sync config. A rule of line 3 is one narrowing,
  written as one of the three filters by the side it is asked for; its row names what it can be asked for, so the
  rule of a project reads `in a project or a GitHub Project` for issues in CoDuck and `in a GitHub Project` for
  files (`Setup.rules_offered`). The rule of the open ones on GitHub is saved as the state of the filter on GitHub,
  with the statuses of the repository whose issues are open, or the word `open` in a repository without statuses
  (`Setup.open_statuses`); line 3 and the question of line 3 say `only the open ones` of a state that names exactly
  those, with the statuses in brackets after it, behind the other rules on GitHub (`Setup.there_words`). The first
  question of line 5 names the values that line 5 names, and their number, for a product and a project alike:
  `projects`, the board of a project, is none of them. After a change of line 1 or of line 2 the other
  lines keep what the sync config can still hold (`Setup.fitted`). With another address the side of GitHub keeps
  what the user gave it at a line (`Setup.settled`): the rules of line 3 that were asked for on GitHub and the
  repository of line 4 (`Setup.repo_typed`); only the labels that the address before carried go, where the filter
  still holds them as that address wrote them, and a repository of a new issue that setup took from the board of
  a GitHub Project. From this machine the local side stays, so for a folder of files, whose line 1 takes a
  repository and a GitHub Project, the root follows the kind of the address, with `archive` for a GitHub Project
  (`Setup.line_1`). A second sync config of a product is named in
  the row of the product, in the line of the pick and in line 2; where both create issues on GitHub, a warning says that
  a new issue goes to whichever
  of the two runs first (`Setup.warned_of_two`), which follows `select`: it is not said where one of the two selects
  issues on GitHub alone, and it comes at line 3 once this one creates issues on GitHub too. A sync config of the same
  issue or GitHub Project is replaced. Lines 1, 3 and 4 say and ask the three things of rules 938 to 940, in the words
  `on GitHub`, `in CoDuck` and `on both sides`. Line 3 says on which side issues are picked for the sync, `select`: its
  first question, `syncsetup.PICKED`, has the three rows of `syncsetup.PICKS` with what holds as the marked row
  (`Setup.side_picked`), the side on which issues are picked stands first in the line, and of the other side the line
  says that none of its issues gets a counterpart (`Setup.none_of`). A repository that is public starts as picked on
  GitHub alone, `select = "github"`, so that the sync creates no issue there, whichever way in (`Setup.starts`); every
  other thing starts on both sides, with the key left out, an issue and a GitHub Project of a public repository among
  them. What the user picks at line 3 and says at line 4 stays with another address. Line 4 says what follows
  (`Setup.new_issues`): created on both sides, or only in CoDuck, for a public repository with that as the reason, or
  only on GitHub, and that the issues on both sides stay equal both ways; and what each new issue gets on each side,
  `create_with`. Its questions ask where a new issue is created and what it gets for each side on which the sync config
  creates issues (`Setup.creating_on`, `Setup.gets_asked`), and nothing for the other side, where no `create_with` is
  written. Until the user says otherwise at line 4, a new issue on GitHub gets the labels that the address carried and
  that every issue it selects carries, its one label or the labels of which an issue must carry all, and none where an
  issue passes with any one of several (`Setup.given_labels`). What setup gives so, without a question, is given only
  where nothing is in its way, and gives way to what the user says: it is given while the filter on GitHub holds the
  labels as the address wrote them, so not once line 3 gave that filter other labels or took them out; it is out of
  the sync config while a line other than line 4 is asked and is given anew after the line (`Setup.opened`), so that a
  rule of both sides and a row of line 5 that name the label are taken, after which the sync config does not take the
  label and it is not given; and it is not given where the checks would hold the sync config against another one of
  its local issue store for it (`Setup.at_odds`, `Setup.of_the_store`, rule 938). A label that the user typed at
  line 4 stays, and what it is at odds with is refused. A label of `create_with` is out of the merge of labels for
  every sync config of the local issue store, of another product too, so line 5 names each among what is kept equal
  (`Setup.not_carried`): one that this sync config gives, and, where it keeps the labels equal, one that another sync
  config of its store gives, by the name of that sync config, as carried to the other side by no sync of the store.
  Where a new issue on GitHub gets no label and issues are created on both
  sides, line 4 says of
  the labels of the GitHub filter what is true of a new issue there: it carries the labels that its issue has in CoDuck,
  or its file, and those of the filter
  are not added to it; where the labels are not kept equal, it comes without them. Wherever issues are created on
  both sides and a new issue on GitHub does not get a label that the GitHub filter asks for (`Setup.unpicked`): of
  labels of which an issue must carry all those that `create_with` does not give, and of labels of which it
  carries any one all of them where it gives none, such an issue stays synced as a pair and is not in the sync
  set of GitHub for that filter. Line 4 says so in one clause after what a new issue gets (`syncsetup.STAYS_SYNCED`),
  `a new issue stays synced without it`, which names the label where the line did not name it yet, as after other
  labels that the user gave: `without the label NAME, by which issues are picked there`. A new issue that the sync creates
  from a project, a parent issue to create, is the thing of kind `new` (`syncsetup.Thing`): no address names it, so it
  is asked for from this machine alone, for a project whose twin field is empty, in the list of where the project goes
  on GitHub (`Setup.goes_to`), whose second row it is. Setup then asks for the issue under which it is created, with the
  return key for none, and after none for the repository in which it is created (`Setup.new_issue`); line 1 opens the
  list again and asks both with what they hold, where a repository that is typed is written beside the issue. An
  issue above that is closed is taken as an open one is: a warning says, where it is read, that it is closed and
  that the new issue is created under it all the same, and line 1 says `which is closed` after it
  (`Thing.under_closed`), also once the return key kept it. The question for the repository shows the same default
  wherever it is asked: the repository of the issue above, where one is named, else the one in which the other sync
  configs of the product that the project is about create twins, where they name one (`Setup.creates_in`: its
  product syncs and the project syncs of its projects, but for one that selects issues on GitHub alone), and else
  none; at line 1 it is what the line holds, which the return key keeps (rule 809). A default that the return key
  took is no repository that the user named (`Thing.stated`): an issue above that line 1 names after it gives its
  own repository, and the sync config then holds `create_parent_under` alone. Line 1
  says what the first sync run creates and where, with the labels of `create_with` of the side of GitHub, which that
  issue gets whatever `select` says; the second part of the summary names it among the issues that the run would create
  on GitHub and counts the others as its sub-issues (`Setup.creating`), and the line of what the run created names it by
  its address (`Setup.created`). What `coduck gh sync new` checks for such a sync config is checked by the checks of the
  summary, and a refusal stands above it with the number of line 1. A refusal over a label of `create_with` of two
  sync configs of a store has the number of the line that holds what this sync config says of the label: line 4 for
  what a new issue gets, line 3 for a rule of both sides, and line 5 for a row of the labels (rule 938).
- Nothing in the way ends setup (rule 930). An answer that it cannot use, one that a check of a sync config
  refuses, an argument that it cannot use and a row that cannot be picked each get one line that starts with `not
  taken:`, in the words of the question and without the key of the file (`syncsetup.in_words`), and the prompt
  again, without the question (`Setup.asked`). A line that ends with `Enter reads it again` is true wherever it
  stands (`Again.reread`). After an answer that made setup read GitHub and that GitHub refused, at any question,
  the return key gives the same answer again (`Setup.asked`): the same address, the same repository of line 4.
  Where the read was made for no answer, as for the rows below a question or for the default in its text
  (`Setup.reread`), the prompt comes alone (`Plain.again`): the return key makes the read again, and then the
  question comes; any other answer leaves that question (`Left`), so a line of the summary stays as it was and
  the summary comes again, while the question of a large selection before the summary is asked until it is
  answered, and the read for a state word of the files, whose question has no default, is made again whatever
  the answer. So the return key after such a line is never the yes of the last question. Setup forgets only the
  answer that it could not use (rule 931), whether that read added it or setup held it before, as after a yes
  that the checks did not take: there the summary was made with it, so its checks run anew on what the return key
  read (`Setup.unlearned`), and a refusal that was mended on GitHub no longer stands above it. A project whose twin
  field names another thing than what was pasted is not taken when it is picked, in a line that names the sync
  config that pairs it, where one does (`syncrun.pairing`), and the commands that free it; the project is read
  again at each pick. A yes while a refusal of the checks stands reads both sides again. Setup ends only by a no,
  by an interrupt, by the end of its input, or after its last line.
- What setup reads from GitHub, and when (rule 931). At the address it reads the login and the thing: an issue
  with the issue statuses of its repository, that repository and the list of its sub-issues; a repository with its
  issue statuses, the number of its issues and, with labels, the number of those that carry them; a GitHub Project
  with its items. For the summary the plan reads the issues that are selected, with the rules that the list of
  GitHub can carry, and what else a look needs that nothing asked for yet, as the issue statuses of another
  repository. It reads no comments, which would be a request for each issue that is on both sides, as for a
  product that another sync config pairs already: the plan is made of the sync config without its comments
  (`Setup.summarized`), so it holds no step of them, and where issues are on both sides and the sync config
  syncs the comments, one line of the second part of the summary says that the first sync run also brings the
  comments of those issues (`syncsetup.ALSO_COMMENTS`).
  At a line, when it is opened, it reads the labels or the milestones of the repository, or another
  repository. Before the yes nothing is read twice (`Remembered(every=True)`), also where the summary is made
  again and after an answer that was not taken because of what a read said: `Setup.read` forgets the answers
  that this one read used and could not use, and no other, and a request that GitHub refused left none. A read
  that sends a request says so in one step of progress, which `Setup.reaching` prints before
  the first request of a group and not where every answer came from what setup holds; the plan of an issue,
  whose sub-issues were read at its address, has a step in words of its own (`syncsetup.READING_THE_REST`), for
  what a look asks beside them, as whether an assignee can be assigned. After the yes the checks
  ask GitHub anew, each thing once.
- The arguments of setup (rule 932). Each answers the question it is for, once, when that question comes
  (`Setup.given`): ADDRESS with its `label:NAME` words the first question; `-p`, `-t`, `-i` and `-f`, of which the
  parser takes one, where it lands or what on this machine; `-u` the issue under which a new issue is created for a
  project (rule 929), and with it the list of where that project goes and, where no ADDRESS is given, the first question
  as the return key answers it, since no address names a new issue, so that `-i PROJECT -u ISSUE -y` asks nothing; `-a`
  the name; `-y` the last question, a public
  repository included, after which no first sync run is offered; the summary then has no lines below it that
  say how to answer the question, since none follows. An argument that cannot be used is not taken, in
  one line, and its question is asked. No argument is dropped without a word: one for where it lands whose
  question does not come is not taken either, in one line that says why (`Setup.unused`, `syncsetup.ARGUMENTS`),
  at each place where the list is not asked: a folder for an issue, any of the four where a project settles
  where it lands, a product and a project for an issue on a machine without a product, and what names a thing of
  CoDuck where CoDuck cannot be read or holds nothing to start from; and `-u` where no new issue is asked for, as with
  an ADDRESS or for a project whose twin field names an issue. Beside `-p`, `-t` or `-f`, which name no project, no
  new issue can be asked for: `-u` is then not taken at once, before the first question, which it does not answer
  (`Setup.start`). Setup then goes on, and the yes of `-y`
  holds; it does not hold where the checks refuse the sync config, where the last question is asked. What no
  argument answers is asked, and at the end of the input setup ends with 1. No argument sets a line of the summary:
  those are answered on standard input, or the sync config is
  written as a file for `new`.
- What a plan, a report and the sync log tell their reader (rules 820 to 829). The sync knows an issue status by
  its id, and the sync log, the sync base and every plan keep that id. A document that a command prints with `-j`
  names it as the lines do, by the name that the list of the repository of the twin gives the id, through one
  function, `syncplan.status_name` (rule 820), with the names by repository of `syncrun.names_by_repository`:
  `syncplan.in_names` calls it for the steps `write-github` of a plan and for what a report pushed,
  `syncrun.entry_shown` for an entry `write-github` of the sync log, which is what `log -j` and `watch -j` print
  and what the line of `log` and of `watch` is made from (`syncrun.entry_line`), and `diff -j` for the state of
  the twin and of its sync base. A new document that holds a state of GitHub goes through it as well. A local
  write holds local states, which stay, and so do a word of `syncvalues.PLAIN` and an id that no list holds.
  `coduck gh sync plan` takes the names from the lists that its look read (`syncrun.plan_document`), and the
  commands that ask GitHub nothing, as `coduck gh sync log`, from those the database holds, as a watch does for
  what it prints. A step that writes nothing, as `conflict`, `waits` and `merged`, holds a sync attribute and
  no value before or after: a line names that sync attribute alone (`syncplan.change_words`, rule 821), and a
  document holds its `from` and its `to` as null. The number of a sync run, the row of `runs`, and the number of a
  step, its `step_id`, count for the machine, over all its sync configs (rule 822): the docs say so where they
  first show such a number, and no example of theirs shows the first sync run or the first step of a sync config
  as number 1.
  A conflict and a merged text that waits are no steps, so a plan shows its open items as well (rule 823):
  `syncplan.plan_json` holds them in `open_items`, each as the report of a sync run gives one, with `since` null,
  since a plan keeps nothing, and `syncplan.plan_lines` prints them after the steps, in the lines of the report.
  `coduck gh sync plan` ends with 0 all the same: only a sync run ends with 3 for an open item. A sync run that
  cannot finish an open step of an earlier one, since its lookup on GitHub failed, says so through `Run.unfinished`
  (rule 824), whatever the step is, a create, the post of a comment or a step of the project: an entry of this
  sync run repeats what the step says of itself, with why, once for each cause: where the last entry of the step
  says the same already, as that of a sync run before which failed alike, nothing is added, so that sync runs
  which fail alike do not fill the sync log while GitHub is away. The report, which is made from the entries of
  the sync run, names the step among its failures all the same, by that last entry (`Run.stuck`), and the sync run
  ends with 1, never with 0 and the words that nothing is left. What calls that function is the code that finishes
  an open step by a lookup
  which alone tells whether the step was made, where that lookup fails: the list of the issues the login created,
  for a create in doubt (`Run.finish_creates`), the comments of the twin for the post of a comment
  (`Run.finish_comments`), and the items of the twin for a step of the project, where it gets no answer
  (`Run.finish_memberships`). It is not every request that fails over an open step. A create whose twin is known and
  cannot be read stays open with the twin and what GitHub answered, and its sync run ends with 3 (`Run.adopt`); an
  open write whose twin the look could not read is ended as one that never happened, since its pair is merged again
  (`Run.close_writes`). Over a create that it could not look up a sync run plans nothing
  (rule 743): its report then holds the open items as the sync run before left them. It read neither side, so it
  keeps those open items and the choices of the user as they are, dropping no choice as one with nothing left to
  settle (`choices_dropped` is for a sync run that carried a plan out, `Run.report`), and it writes the folder of
  open items anew from those items and the local issues as they are (`Run.told`). That is said by `Run.doubt`
  and not by `Run.stuck`, so a step of another kind that could not be finished, as the post of a comment, is named
  and ends the sync run with 1 after its plan was carried out, wherever the code that finishes it stands, while it
  is open still at the end: a step of the project that the plan took up under its number and ended is none. Only a
  sync run of its own sync config finishes an open step (rule 742), and a retired sync config gets none, so what
  retires a sync config is refused while it has an open step that a sync run can finish (rule 825), in words that
  name the first and say that a sync run finishes it: the step would hold its issue back from every other sync
  config for good (rule 669). `syncrun.retirable` is that check, for `coduck gh sync retire` and for `coduck gh
  sync new -r OLD` alike, and whatever comes to retire a sync config calls it, in the transaction that retires;
  `registration` calls it as well, before GitHub is asked anything. A sync config whose file is gone or no longer
  has its digest gets no sync run (rule 627), so nothing can finish its step: there the check refuses nothing,
  since retiring is the one way on from such a sync config, and the step stays open and holds its issue back. A look
  reads by its number only the twin of a local issue it selected, so a twin that was transferred into the
  repository of the sync config while its local issue is in no sync set would read as an issue with no pair and
  get a second local issue. `syncrun.known_again` knows it again with no request (rule 826), as it knows an item of
  the GitHub Project of a project sync again (rule 662): where a twin field
  names an address the look did not read, and the node id that the database keeps for that address is that of an
  issue the look read which no field names, the look holds that issue under the address the field names too, as
  it holds a twin that a read by its number found moved, and the plan follows it. The address it left stays in
  the database until then, since it alone ties the field to the node id: `Run.follow` takes it out in the
  transaction that commits the pair at its new place. The sync would know a twin again so if GitHub kept the
  node id of an issue that is transferred. It does not: a check of a transfer on GitHub showed a new node id,
  and the stand-in for GitHub gives one too. So `known_again` finds no such twin, and what holds for a twin that
  was transferred is this. It is followed where a look reads the address its field names by its number, which
  GitHub answers with the issue where it is now: the twin of a local issue in a sync set, and that of a pair in
  no sync set which was in the project of a project sync (rule 881). It is written where it is: an update and a
  post of a twin that moved since the look fail with 301 and are made by the next sync run, which follows the
  twin, and an issue status reaches it in the same step (`Run.status_written`). A twin that no look reads by its
  number, as that of a local issue in no sync set of a product sync, or of a pair that left the project of a
  project sync, is not followed: the issue at its new place reads as one without a local issue, and gets a
  second one where it passes the filters. The sync reports the two as naming one twin twice (rule 656) once a
  look reads the old address by its number, as when the first local issue comes into a sync set, and not before.
  A gh that has no login for GitHub ends with 4, gh's own
  status for that, and sends nothing: `gh.api` tells it from a gh that printed no answer because it did not reach
  GitHub and raises `gh.NoLogin` (rule 827), a `common.Refused` whose words name `gh auth login` and no kind of
  `gh.Unreached`, of `syncgithub.Passing` or of `syncrun.Unreachable`. It is no failure that goes away, so
  `syncgithub.GitHub.sent` leaves it as it is, `attempt` sends nothing again for it, and no code of a sync run
  takes it for a refusal of GitHub or of a local issue store: it ends the command where it arises, as a refusal,
  and a step that was begun stays open for the next sync run (`Run.write`). A sync run that it ends is refused as
  any command is: it prints no report, its row of `runs` gets no end, as that of a sync run that was killed, and
  what it wrote until then is in the sync log alone. Whatever waits out a GitHub that was
  not reached tells the two apart by that type and never waits this one out. `configs.agreed` is
  the time of the first sync run of a sync config that the user agreed to, by which what writes without asking
  knows that the first creates were agreed to. `Run.agreed` sets it for a sync run that was given `-y` and for
  one whose question was answered with yes, the first also where its plan holds nothing to write (rule 828), and
  never moves a time that is set; a sync run without `-y` whose plan holds no write asks nothing and sets none.
  A registration holds the `state` of the GitHub filter to what an issue of the repository can hold
  (`syncrun.filter_states`, rule 829): where the repository has issue statuses, the name of one of them, any that
  it has, and a name that it lacks is refused with the list of those it has, as a row that names one is; where
  it has none, the plain words of `syncrun.PLAINLY`, open and closed, or the name of an issue status of the
  built-in table, which stands for open or closed as in a row. `as_github_holds` reads those plain words, closed
  as closed with each reason, so that a filter on closed passes no open issue.
- The failures of a pair go with the pair (rule 831). `Run.edit` takes out every failure that the database keeps
  for the local issue of a pair that it drops, that of each sync attribute and of its comments
  (`Db.drop_failures`), in the transaction that drops the pair and writes the entry of the sync log. And a look
  gives the World no failure kept for a pair that its plan drops (`syncrun.looked`, by `Reading.unpaired` and
  `Reading.gone`), so that the plan holds no open item of it and the sync run that drops the pair leaves none. A
  failure of the look itself, as a twin that cannot be read, is no kept failure and stays an open item, and a
  pair that only left its sync sets keeps its failures.
- The report names an edit that was taken (rule 832). `syncplan.report_json` holds in `edited`, a list of its
  own, each step `edit-message` that the entries of the sync run say is done, with the local issue, its twin,
  the address of the comment and the id of the message, as `posted` and `received` hold theirs; `edits` holds
  the pairs found alone, so that no list holds two kinds of things. `syncplan.report_lines` prints a
  line `edit taken` for it, so that a sync run which took an edit does not print `nothing to write`. An edit that
  an earlier sync run began and this one ended is in the report of this one, as every step that it finished.
- A post that failed names its message (rule 833), by its id in the form `message ID`
  (`syncplan.message_words`). The failure of a `post` in the report holds `message`, the `before` of its step,
  and its line names it after the sync attribute. `coduck gh sync status` names it in the line of the open item
  of the comments of an issue, and as `message` with `-j`: an open item holds no message, so status reads it
  from the failure that the database keeps for those comments (`syncrun.refused_messages`), and an open item of
  comments that cannot be read, which keeps no failure, names none. The line of the sync log
  (`syncrun.entry_line`) names the message of every entry of a `post` in the place of the sync attribute, with
  the address of its comment once the entry holds one. The lines of the file `STATUS` stay as rule 756 has them.
- One form of a time (rule 834). CoDuck writes the time of an event in the form `common.now` gives, a date and a
  time of day in UTC with the offset `+00:00`, as `2026-12-18T06:19:48+00:00`. GitHub gives a time with `Z`, so
  `CoduckStore.receive` gives the action `receive` the time of a comment as `common.iso` writes its moment, and
  the message, the opening and the mark of a thread that the comment starts, and through the message the line of
  an edit that names it, carry that form; the moment does not change. A reader takes both forms, and any
  offset: an event's time is a date and a time of day with an offset or `Z` (`comments.TIME`, and `time` in the
  schema of an event), which `comments.act` takes as it is given and every reader reads through
  `common.seconds`, so that a state repository that holds a message brought in with `Z` is read as before and
  its mirrored thread orders its messages by their moments. No stored time is rewritten.
- A sync config syncs no relation between issues unless it names one (rule 900): `relations` under `[sync]`, a
  list of the relations of `syncconfig.RELATIONS`, of which this version takes `children` and `blocked-by` (rule
  913). The schema
  and the checks by hand both take the key (`syncconfig.relations`, `$defs/relation`), the format of a sync config
  stays 1, and the key is refused beyond the schema for a folder of files, whatever it holds, with the key
  `sync.relations` (`syncconfig.relations_are_of_coduck`): an issue of CoDuck names its children, and nothing says
  which file of a folder is a part of which. `Config.relations` holds them, and `syncplan.syncs_children` is the
  one question that the other modules ask of it. A relation is no sync attribute of `fields`, a filter or a
  mapping: `children` adds one sync attribute to each pair, `syncconfig.PART_OF`, the word `parent`, which
  `syncconfig.ATTRIBUTES` and `BUILT` do not hold, so that no `fields` names it; `synccommands.attributes` adds it
  to what `diff`, `take` and `retry` take. `setup` asks for the relations where line 5 of its summary is opened,
  for issues in CoDuck alone, so that it still builds every sync config that the schema takes. A sync
  config that names no relation plans, sends and prints what it did before: `CoduckStore.read` gives no parent of
  an issue, the look asks nothing of a parent, `syncplan.kinship` answers nothing, and the one thing that differs
  is the key `local_parents` of a report, which is empty.
- With `children`, the parent of each pair is merged as a sync attribute, between the issues that the sync config
  pairs and no others (rules 901 and 902, `syncplan.kinship`, a `Kin` for each pair). The pairs are those that a
  sync run merges (`syncplan.pairs_of` over `Sets.paired`), without the pair of a project, and each pair in no sync
  set whose local issue the plan takes off the board of a project sync, since its twin is no item and no direct
  sub-issue any more (rule 881), as the pair of an issue in the inbox, which the default local filter leaves out:
  it left the sync sets with its twin and no later plan reads its two issues, so its parent is merged in the plan
  that takes it off the board (`syncplan.kin_pairs`, which `kinship` and the look share). The local value is the
  local issue whose list `children` names the local issue, among the local issues of those pairs
  (`Local.parents`, which `CoduckStore.read` fills from `Catalog.parents_of` for such a sync config alone;
  `syncplan.local_parent`); the value on GitHub is the parent of the twin, as the look read it (`World.parents`),
  where that parent is the twin of such a pair. A parent that is no such twin is outside and equals none, so a
  relation whose other end is no pair is synced on neither side: a relation never brings an issue into a sync set
  (rule 907), and nothing of `syncplan.sets` reads a relation. The two mean the same where the one is the local
  issue of the pair whose twin is the other, which the merge is told by an attribute value mapping of one row for
  each pair, the local key and the address that its twin has now; the merge itself is `syncvalues.merge`, with
  the choice of the user for a conflict, and no second merge. The sync base is kept for the sync config, under
  `syncplan.parent_key`, the word `parent` and the name of the sync config, as that of `projects` is kept under
  the two projects (rule 765), since which issues are pairs differs between the sync configs of a local issue
  store; the failure of a step is kept under the same name (`syncrun.failure_name`, `failed_as`, `syncrun.KEYED`),
  and a try again of `parent` is taken by the sync config whose failure it is, as one of `projects` is. A pair
  with no sync base of it whose two sides say the same gets that as its sync base; one whose one side holds a
  parent and the other none gets the relation on the side that lacks it, which `kinship` says before it asks the
  merge, as `membership` does for a board; and two different parents are a conflict. The three pure modules
  change the case of no letter but in `syncconfig.folded`, so a plan compares two addresses as they are written,
  and the look gives each parent in the spelling by which it holds that issue, and the issue that a project of
  the store is paired with as the World names it (`syncrun.read_parents`). A sync config that takes the place of
  another, `coduck gh sync new -r OLD`, is handed the sync bases and the failures of `parent` that OLD kept for
  the pairs of the same local issue store, under its own name and no more under that of OLD, where it syncs the
  children (`syncrun.handed_over`, in the transaction of the registration, as the read times of rule 851): OLD
  kept them only where it synced the children too, and its file is not read for it, since it may be gone. Without
  them the first sync run of the new one would merge each relation as one with no sync base, and a relation that
  one side removed while OLD synced it would come back from the other. A conflict of `parent` is an open item of
  the plan whatever becomes of the other sync attributes of its pair: neither a pair that a plan found and merges
  as a sync run does (`as_a_sync_run_merges`) nor one that a sync run merged again loses it (`Run.report`).
- The sync base of `parent` names a relation between two pairs, and holds only while the local parent and the parent
  on GitHub that it names are a pair of the store, by the twin field of that local issue (rule 909,
  `syncplan.standing`): for a local parent that is gone or names another twin, as one that was deleted and whose twin
  got a new local issue, the child is merged as a pair with no sync base, so that nothing is unlinked and no child is
  taken out for a parent that was deleted or paired anew. While the parent that the sync base names is no pair of a
  look, as one that left the sync sets or whose twin was not read, it equals none on both sides, which is no change
  of either: each side is read by the relation itself, unchanged while the local issue is a child of that local
  parent (`Local.parents` holds every parent, a pair or not) and while the twin has that parent (`World.parents`).
  While either is so, the sync base stays, no step names that parent, and no other local parent is merged in the
  place of one that the local issue is still a child of (`local_parent`); what a side came to hold among the pairs of
  the look is merged as for a pair with no sync base. So the change that the other side made meanwhile is carried
  once the parent is a pair again, and a relation that one side removed does not come back from the other. A local
  issue that moved to a pair meanwhile asks for a link, which the parent that the twin still has stops while it is no
  pair: a failure of rule 906, which goes once that parent is a pair again, so that the merge against the sync base,
  which stayed, unlinks the twin from it and links it under the twin of the new parent. Once
  neither side holds the relation, the two are merged as with no sync base too, so that a twin which the user
  unlinked from that parent by hand, as the failure of its link says, is linked.
- GitHub gives an issue one parent, and an issue in CoDuck can be a child of several (rule 903). A local issue
  with several parents among the pairs is merged with the one whose twin is the parent on GitHub, or else the one
  that the sync base holds, or else the first by the order of names (`syncplan.order`, `local_parent`): the
  parent of the sync base comes before the first by name so that a change which GitHub alone made is read as one,
  whatever the names of the parents are and whichever issue became a pair since, and never as a conflict. The
  others are left alone while the twin has a parent: once it is unlinked on GitHub, the local issue leaves the
  parent that was merged, and the first by name of those left is merged, which links the twin under its twin in
  the next round. No step names the others, and
  `syncplan.local_parents` gives them, each with its child and the twin of that child, as `Plan.local_parents`.
  Every report names them, in a list of its own, `local_parents`, with `local`, `github` and `parent`, after
  `left`, and in a line `parent left local` (`syncplan.report_json`, `report_lines`): the list is made from the
  plan and not from the sync log, since it is said at every sync run, and it is no open item, no failure and
  changes no exit status. This is the one key that a report gained; `REPORT_KEYS` of
  `tests/oracle/test_gh_sync_run.py` holds the keys of a report in their order. The document of a plan keeps its
  keys.
- A look of a sync config that syncs `children` asks for the parent of each twin of the pairs whose parent a plan
  merges (rule 904, `syncrun.read_parents`, `GitHub.parents`, `syncplan.kin_pairs`): by their node ids, in the
  order of the local issues, `syncgithub.NODES` in a request to GitHub's GraphQL API, at every look, since linking
  and unlinking move no update time and no list of a look holds the issues of a changed relation; a look of any
  other sync config sends no such request. The twin of a pair in no sync set that the plan takes off the board is
  asked about in that same request, so the look sends a request more for it only where it merges no other pair or
  where that twin brings the ids past `NODES`. The request reads no issue and no list, and an id that GitHub
  cannot resolve has no answer: the World then holds no parent of that twin, and its parent is not merged. It is
  one of the requests that are
  kept twice, built in `syncgithub.py` (`PARENTS`) and answered in `tests/ghapi.py` (`parents`). The sync takes
  its own link or unlink as made, as rule 875 has it for a board: a sync run keeps the parent that each of its
  steps left a twin under (`Sides.place`, `Sides.placed`, emptied by `Sides.anew`), and the database keeps it
  with its time, in the table `reads` under the source `syncrun.PARENTS_WRITTEN`, a JSON object in the place of a
  time, read by `linked_lately` with the seconds `DOUBT_SECONDS`, so that a look within those seconds gives the
  twin the parent that the step left it under, whatever GitHub answers. Whether GitHub answers that query late
  after a link was not seen; the stand-in does where a test sets a lag of links. What a look that was kept read is
  kept as well, under `syncrun.PARENTS_READ`, by the address that each twin field names, for `coduck gh sync
  diff`, which sends no request (`syncrun.kin_differences`); both rows are read through `kept_json` (rule 894),
  so one in another form is nothing kept, and the database stays in format 1.
- The steps of a parent are `unlink` and `link`, which write GitHub, and `remove-child` and `add-child`, which write
  the local issue (rule 905, `syncplan.KIN`, `KIN_ON_GITHUB`, `kin_steps`). They stand in a plan after the creates,
  after the writes of every pair and after the steps of the project, so that both twins exist and stand where the
  board puts them, and before the comments; a pair that the same sync run creates is no pair of the plan that created
  it, and is linked in the next round. A move is the two steps of its side, the one that takes the relation away
  first; that one leaves a sync base of no parent and the other the sync base of the new relation, so that a move
  which stopped between the two is carried on by the next merge. `Run.relate` carries them out, pair by pair, and
  leaves the rest of a pair whose step did not end as done to the next look; `Run.kin` is one step. The local steps
  go through `CoduckStore.nest`, by the makers of `issue add` and `issue remove`, which `put` shares for a board
  (`CoduckStore.listed`): a child that arrives is added at the end, and the order of the children is not synced (rule
  908). A link and an unlink go through `Run.set_child`, the one function that links and unlinks on GitHub, for a
  board and for a parent alike, given the issue to link under or unlink from: it asks first for the parent that the
  twin has (`GitHub.parent_of`), sends `addSubIssue` only for a twin that has none, sends nothing for one under the
  wanted parent, and refuses one under another issue, in the words of `syncplan.UNDER_ANOTHER`; an unlink is sent
  only for a twin under the parent that the step names, which is the one that the look read the twin under: the
  parent that the sync base holds, unless the user took `local` for a conflict, after which it is the parent that the
  twin has. No request names what replaces a parent (rule 875), which the stand-in takes for no request of the GitHub
  sync and the oracle tests of the children hold with `never_replaces`. A link that the look knows GitHub will not
  take is no step of a plan: where the merge asks for a link and the look read the twin as a sub-issue of an issue
  outside the pairs, `kinship` merges nothing and names that issue (`Kin.blocked`), and the plan holds the pair among
  its open items as the failure that a sync run would make, with the words of that failure (`syncplan.stopped`,
  `Plan.answers`), which the document of a plan gives as `answer` of that open item and its lines after the line of
  the open item; every other open item of a plan keeps its five keys. `Run.relate` makes that failure: a step `link`
  of the sync run that failed, in those words, and the failure kept as rule 906 has it, with no request. So a step
  itself refuses a link only for a twin that came under another issue between the look and the step. What the two
  callers do with an unlink that found the twin under another issue differs, and each says so where it calls: for a
  board the twin is out of the sub-issues already and the step is done (rule 891); for a parent GitHub changed since
  the look, so `Run.kin` ends the step as failed, with no failure kept, in words that end with
  `syncrun.MERGED_ANEW`, and the next look merges anew. An unlink that found the twin with no parent found it as the
  step was to leave it, for a parent as for a board: the local issue is no child of that parent any more and the
  twin has none, so the step is done, with the sync base of no parent on both sides, says what it found as the
  answer of its last entry (`syncrun.NOT_UNDER`, which names the parent that the twin was to be unlinked from), and
  is in no list of a report, by rule 891, so that the sync run does not end with 3 for it; where a request of the
  step itself that got no answer may have unlinked the twin, the last entry holds no answer and a report lists the
  step as pushed. The rest of the pair is carried out after such an unlink as after one that was sent, so the link
  of a move follows it in the same sync run. A link
  that found the twin under the wanted parent is done, with its sync base, says what it found as the answer of its
  last entry (`syncrun.ALREADY_UNDER`, which names the parent), and is in no list of a report, by rule 891. A report
  lists a link and an unlink that were sent under `pushed` and the two local steps under `pulled`, by the word of the
  step, and the file `STATUS` marks them `>` and `<` (`syncplan.did_mark`), with no mark for a step that sent
  nothing, by rule 891. An open step of a parent that an earlier
  sync run left is merged again (`syncplan.recovery`): `Run.close_writes` ends it once both sides are read, as made
  where the look found its side as the step was to leave it (`syncrun.kin_made`) and else as never made, and the plan
  carries what is left. An `unlink` or a `remove-child` that was made is the first step of a move, after which no two
  sides are equal, so it is ended with the sync base of no parent that the step leaves (`settled`), and `Run.go`
  makes its plan anew with that sync base: the move is carried on as the link or the `add-child` that is left, and
  never ends as a conflict. The choice of the user for a parent is over once the last step of the pair is done
  (`choice_written`), and after a yes at a terminal an issue whose parents changed since the plan is skipped
  (`Run.held_to`).
- A failure of a step of a parent is a failure of `parent` of that pair (rule 906), kept for the sync config with the
  local parent that was merged and, in the form `syncrun.under` gives, the parent that the step found the twin under,
  or where the step learnt none, as one whose request for that parent GitHub refused, the parent that the look read:
  every failure of `parent` holds a parent in that form, so that none stays whatever the twin has. It stays only
  while the local issue has that local parent and the twin that parent, by the one judgement of rule 890,
  `syncrun.as_it_failed`, which the look asks with the parent that its own request answered (`Kin.above`), so that no
  further request is sent: a twin that was freed is linked by the next sync run with no `retry`, one that was moved
  under a third issue fails anew, and a failure whose local relation was removed goes with nothing left to link. A
  failure of a pair whose parent is merged no more, as one that left the pairs and one that the board of rule 907 has
  come to hold, is dropped. The failure of a link that another issue stopped holds so, as the key `stopped` of that
  form: the one that `Run.relate` makes of a link which the plan left out (`Kin.blocked`), and the one of a step that
  found the twin under another issue. It stays only while the look finds the link stopped by an issue outside the
  pairs, which `as_it_failed` is told from `Kin.blocked` of the kinship that the look makes with no failure: a parent
  outside the pairs stops a link, and one that is the twin of a pair is a value of the merge. So once the issue that
  the twin is under is the twin of a pair, the failure goes though the twin has the parent it had, and the merge
  carries the relation: where the sync base holds that parent, as one that left the pairs and is a pair again (rule
  909), as the move that the local side made, an unlink from it and a link; and else as the conflict of two different
  parents (rule 902), which a failure would keep from `take`. Every other failure that names a parent, as that of an
  unlink which GitHub refused, stays while both sides are as they were, whichever issues are pairs, so that a request
  which GitHub refused is not sent again at every sync run. What GitHub itself refuses, as a link that would close a loop, is a failure with GitHub's
  words, kept with no parent, which stays while the twin has none; a loop among the local issues is so carried to
  GitHub link by link until GitHub refuses the link that would close it, and CoDuck reports the loop among its issues
  itself. While a failure of `parent` stays, `kinship` merges nothing for the pair and still names the local parents
  that are left alone.
- An issue of the board of a project synced with a parent issue stays a direct sub-issue of the parent issue,
  whatever its local relations say (rule 907). The parent issue is the twin of no pair of an issue, so it reads as
  outside, as any parent outside the pairs does. The twin of an issue on the board is a direct sub-issue of the
  parent issue or is made one by the steps of the project, which stand before those of a parent, so where the merge
  of the parent of such an issue would link its twin under another issue, `kinship` merges nothing for it
  (`Kin.merged` is None, and `Kin.blocked` too): the local relation stays local and is named among `local_parents`,
  as no failure and no open item. Neither is a conflict of two different parents one to settle for such an issue,
  since GitHub's side holds: nothing is merged and the local relation is named, so that a choice of `take` which
  could plan no link does not come back as a conflict at every sync run. An issue of the board is read from the board
  that the plan leaves and for every sync config of the store, not from the local board of the project sync alone:
  one that stands on the board of a project of the store which is paired with an issue (`World.projects`, and the
  project of the sync config itself), one whose twin is a sub-issue of such an issue, and for the project sync one
  whose twin the look gives as a direct sub-issue (`syncplan.member`). So an issue that the plan puts onto the board
  is not linked under the twin of its local parent, which GitHub would refuse for good; an issue that the user takes
  off the board is not linked there in the sync run that unlinks it from the parent issue; and a product sync of the
  same store that syncs the children leaves the twins of the board where they are. These cases are said in `kinship`
  alone: an unlink and the two local steps are planned for a board issue as for any pair, so a twin that a colleague
  moved from the parent issue under the twin of another board issue leaves the board by the merge of `projects` and
  its local issue becomes a child of that issue by the merge of `parent`, where it is a child of no other board
  issue; it is then on no board, outside the sync sets of that project sync, which syncs its pair no more until it
  stands on the board again. So it is for an issue in the inbox, as a sync run makes the issue of a sub-issue that
  nobody took on: its pair is in a sync set only through its twin and left the sync sets with the unlink, and the
  plan that takes it off the board merges its parent all the same (`syncplan.kin_pairs`), since no later plan
  would; where the new parent is the twin of no pair, the issue leaves the board and becomes a child of nothing.
  With a GitHub Project nothing is special: the pairs are the issues on the board, the
  children are synced between the items, and a child of a board issue that does not stand on the board is no pair and
  is not reached. The sync of the children was built against the stand-in for GitHub; the request of the look
  was then tried on GitHub by itself, and sync runs that sync the children were tried there for a product sync
  and for a project synced with a parent issue, not for a GitHub Project.
- A sync config syncs what blocks an issue where its `relations` name `blocked-by` (rule 913, `syncconfig.RELATIONS`,
  `syncplan.syncs_blockers`), beside `children` or without it: each of the two relations is synced without the other.
  The schema and the checks by hand both take the word, the format of a sync config stays 1, and the key is refused
  for a folder of files as rule 900 has it, since nothing says which file of a folder blocks which. `blocked-by` adds
  one sync attribute to each pair, `syncconfig.BLOCKED_BY`, under the same word, which `syncconfig.ATTRIBUTES` and
  `BUILT` do not hold, so that no `fields`, no filter and no mapping names it; `synccommands.attributes` adds it to
  what `diff` and `retry` take, and not to what `take` takes, since nothing of a set is a conflict. `setup` names it
  in its question of the relations (`syncsetup.RELATIONS`). A sync config that does not name it plans, sends
  and prints what it did before: `CoduckStore.read` gives no blocker of an issue, the look asks nothing of a blocker,
  one that syncs the children alone sends the request of rule 904 as it was (`syncgithub.PARENTS`),
  `syncplan.blocking` answers nothing, and no document gained a key.
- With `blocked-by`, the set of issues that block each pair is merged as a sync attribute, between the issues that the
  sync config pairs and no others (rule 914, `syncplan.blocking`, a `Blocked` for each pair). The pairs are those that
  a sync run merges (`syncplan.pairs_of` over `Sets.paired`), without the pair of a project. The local value holds the
  issues that the field `blocked-by` of the local issue names (`Local.blockers`, which `CoduckStore.read` fills for
  such a sync config alone) and that are local issues of those pairs; the value on GitHub holds the issues that block
  the twin, as the look read them (`World.blockers`), that are twins of those pairs, each by the address it has now. A
  blocker that is no pair is in neither value: no step names it, the merge never removes it, and a relation brings no
  issue into a sync set. A member of the one means the same as a member of the other where the two are the issues of
  one pair, which the merge is told by an attribute value mapping of one row for each pair; the merge itself is
  `syncvalues.merged_set`, by the members of the set, with no choice of the user, so that a blocker added on each side
  stays on both and nothing is a conflict. The sync base is kept for the sync config, under `syncplan.blocked_key`,
  the word `blocked-by` and the name of the sync config, as that of `parent` is (rule 902), and the database gives its
  two halves back as sets (`syncdb.given`). A pair with no sync base of it is merged against a sync base of no
  blocker, which gives each side what either holds. The pairs among which the two values are read are those whose
  twins the look read the blockers of: a twin that GitHub could not resolve is no blocker of that look on either
  side, so one that was deleted on GitHub is not read as a blocker that was removed there. A sync config that takes
  the place of another, `coduck gh sync new -r OLD`, is handed the sync bases and the failures of `blocked-by` that
  OLD kept, under its own name, where it syncs `blocked-by` (`syncrun.handed_over`, `renamed`), as rule 902 has it
  for `parent`.
- The sync base of `blocked-by` names relations between two pairs, as that of `parent` does (rule 909), and holds a
  blocker while its local issue is there and names, in its twin field, the twin that the sync base holds for it
  (rule 914, `syncplan.held_blockers`): one whose local issue is gone, and one that names no twin or another, leaves
  it. A blocker that the sync base holds and that is no pair of a look, as one that left the sync sets, one whose
  twin was not read and one that GitHub could not resolve, is set aside: nothing is merged for it in that look,
  whatever the two sides hold of it, and the sync base keeps it, so that what a side changed meanwhile is carried
  once it is a pair again, and a blocker that one side removed does not come back from the other. The sync base
  that a pair has before its steps (`Blocked.base`) holds what was set aside and, of every other blocker, what the
  two sides hold now where they agree, and else what it held. `Run.blockers` commits it before the first step of the
  pair, which is also how a sync base that moves without a write is committed, and each done step moves it by its
  one blocker. So a step that fails, gets no answer or is never taken leaves a sync base that knows what the two
  sides agreed on, at a first merge as at any other, and a blocker of it that a side removes later is removed on
  the other. `Blocked.merged` is the merge of the blockers that are not set aside, from which the steps are made.
- A look of a sync config that syncs `blocked-by` asks for the issues that block each twin of its pairs (rule 915,
  `syncrun.read_relations`, `GitHub.related`, `syncplan.related_pairs`): by their node ids, in the order of the local
  issues, `syncgithub.NODES` in a request to GitHub's GraphQL API, at every look, since adding and removing a blocker
  move no update time. Where the sync config syncs the children too, the request is the one that asks for the parents,
  with the blockers beside them (`syncgithub.PARENTS_AND_BLOCKERS`, the operation `SyncParents`); where it does not,
  it is one request of that kind that asks for no parent (`BLOCKERS_ALONE`, `SyncBlockedBy`); and a sync config that
  syncs neither sends none. The request names the first `syncgithub.BLOCKERS` issues that block each twin, fifty, and
  whether there are more: a twin with more is asked about by itself (`GitHub.blockers_of`, `BLOCKERS_OF`), a hundred
  in a request, each page after the first by the cursor that the answer before it named, and an answer that names a
  cursor already sent is refused. An id that GitHub cannot resolve has no answer, and neither has one that named
  an issue in the request and none when it was asked about by itself (`blockers_of` answers None for it): the World
  then holds no blockers of that twin, its `blocked-by` is not merged, and it is no blocker of that look (rule 914).
  GitHub gives each blocker with its node id (`syncgithub.Blocker`), and the look names it by the address under
  which it holds the issue of that id, so a twin that was moved to another repository and that the look holds
  where it was is the blocker it was; one that the look does not hold is named by the address that GitHub gives.
  What a look that was kept read is kept in the table `reads` under `syncrun.BLOCKERS_READ`, a JSON object in the
  place of a time, by the address that each twin field names, for `coduck gh sync diff`, which sends no request
  (`syncrun.blocker_differences`); the row is read through `kept_json` (rule 894, `blockers_read`), so one in
  another form is nothing kept. Where a sync config syncs the relation and its last look that was kept holds
  nothing of the twin, as before its first sync run, `diff ISSUE blocked-by` is refused in the words of
  `syncrun.NOT_READ_YET`, which name that sync config and say that a sync run of it reads it, and so is `diff ISSUE
  parent` (rule 904); the words that no sync config syncs it are for the case where none does. `diff ISSUE` with
  no sync attribute is not refused there and does not compare such a relation, so it says so (rule 923): after
  what it prints as ever, a line in those same words for the relations that were not read, one line for the
  relations that the same sync configs sync, which names each (`syncrun.not_read_yet`, the last of what
  `differences` answers), and with -j `not_read`, the list of those relations, which the document holds only
  then. So `no sync attribute differs` never stands alone for a pair whose relations were not compared. Nothing
  is kept of the blockers that a sync run itself wrote: a look takes what GitHub answers, where rule 904 takes a link as made
  for some seconds. GitHub was seen to answer this request with a blocker right after `addBlockedBy` answered, and
  without it right after `removeBlockedBy`. These requests are kept twice, built in `syncgithub.py` and answered
  in `tests/ghapi.py`. The request for the twins and the two writes of rule 916 were tried on GitHub by
  hand, and sync runs that sync `blocked-by` were tried there for a product sync, with both relations and with
  `blocked-by` alone; not for a project sync, and not the request for one issue in pages. The update time of an
  issue stays where one of its blockers changes, so no list names it as changed; but GitHub was seen to answer the
  list of the issues of a repository anew after such a change, since each entry of that list holds a count of what
  blocks its issue, so a look after it costs one request for that list. The JSON of an issue in the stand-in
  holds that count, the issues that block the issue and those it blocks, so it answers that list anew as well.
- The steps of what blocks a pair are `block` and `unblock`, which write GitHub, and `add-blocker` and
  `remove-blocker`, which write the local issue (rule 916, `syncplan.BLOCKING`, `BLOCKING_ON_GITHUB`,
  `blocking_steps`), each of one blocker: the step holds that blocker as its value after an addition or before a
  removal and in `where`, an issue on GitHub by its address or a local issue by its key, and as the sync base it
  leaves the two issues of the blocker. They stand in a plan after the steps of a parent and before the comments, pair
  by pair in the order of the local issues, for each pair the writes to GitHub before the local ones, an addition
  before a removal, the blockers of one word in the order of names; a pair that the same sync run creates is no pair
  of the plan that created it, and is carried in the next round. `Run.blockers` carries them out and `Run.blocker` is
  one step. A pair whose twin field changed is skipped, and so is a step whose blocker changed its twin field. A
  `block` and an `unblock` send `addBlockedBy` and `removeBlockedBy` with the node ids of the twin and of the twin of
  the blocker (`GitHub.add_blocker`, `remove_blocker`), with no request before the write, and a write whose answer
  names other issues than were sent has failed. The local steps go through `CoduckStore.block`, by the makers of
  `issue add` and `issue remove`. Before the first step of a pair its sync base is committed with what both sides
  agree on (rule 914). A step that is done is committed with that sync base moved by its one blocker, in one
  transaction (`Run.settled`), so a step that fails ends by itself and keeps no other blocker of its pair back;
  after a step that got no answer the rest of its pair is left for the next look, and a later round of the sync run
  that plans the same step takes the open step up, with no second step for that blocker. GitHub refuses a blocker
  that the issue has already, in words that hold `syncgithub.TAKEN_ALREADY`, and answers the removal of one that it
  does not have as done: so a `block` whose answer was lost is sent again, and that
  refusal is the step done (`Run.set_blocker`). Such a step says what it found as the answer of its last entry
  (`syncrun.FOUND_BLOCKED`) and is in no list of a report, as rule 891 has it, unless a request of the step itself
  may have added the blocker, as an open step that is taken up and a try that got no answer: then its last entry holds
  no answer and a report lists it as pushed. A report lists a `block` and an `unblock` under `pushed` and the two
  local steps under `pulled`, after the steps of a parent, in the order they were taken (`syncplan.report_json`); the
  file `STATUS` marks them `>` and `<` (`did_mark`), with no mark for a step that sent nothing, by rule 891, and a
  plan prints each in the words of `STEP_WORDS`. An open step
  that an earlier sync run left is merged again (`syncplan.recovery`): `Run.close_writes` ends it as made where the
  look found its side as the step was to leave it (`syncrun.blocker_made`) and else as never made, and the sync base
  that is committed before the steps of its pair takes a blocker that both sides hold or lack either way. After a yes
  at a terminal an issue whose blockers changed since the plan is skipped (`Run.held_to`).
- A failure of a step of what blocks a pair is a failure of `blocked-by` of that pair, and it is that of one blocker
  (rule 917). The database keeps it for the sync config under a name that holds the blocker, `syncplan.refused_key`:
  the word `blocked-by`, the name of the sync config and the local issue of the blocker, so that a pair keeps one for
  each blocker that failed, each with its own answer (`Run.blocker`, `Run.fail`; `syncrun.failed_as` reads the sync
  attribute back from that name and `refused_blocker` the blocker). Its local form is whether the local issue was
  blocked by the blocker, and its form of GitHub's side the twin of the blocker, by its address, with whether the
  twin of the pair was blocked by it. The look gives the plan what the database keeps (`syncrun.refusals`,
  `World.refused`, each a `syncplan.Refused`), and `syncplan.blocking` is the one judge of what stays
  (`Blocked.refused`): a failure stays while the blocker is a pair of the look with the twin it had, the local
  issue is blocked by it as it was, and the twin of the pair by its twin as it was, whatever else of the set
  changes. So what GitHub refuses is a failure with GitHub's words that no sync run sends again, and no later round
  of the sync run in which it failed, also where that round wrote another blocker of the pair. It goes once that
  blocker leaves the local issue, once GitHub holds it, once the blocker is no pair of a look, or once the user says
  `coduck gh sync retry ISSUE blocked-by`, which the sync config whose failure it is takes, as one of `parent`, and
  which ends every such failure of the pair. A change on GitHub of the blockers of another issue, which would let
  the refused blocker through, does not end it. GitHub was seen to refuse a blocker of an issue that the blocker is
  itself blocked by, two issues that block each other, and to take a blocker that closes a longer cycle, and the
  stand-in does the same; CoDuck lets both stand among the local issues. While a failure stays, `blocking` merges
  nothing for that one blocker, and the sync base keeps what it held of it; the other blockers of the pair are
  merged, and so is every other pair. The pair is one open item, however many of its blockers failed
  (`syncplan.failures` over `World.failed`), and a report and the sync log name each blocker: the sync log in the
  entry of its step, by the value that the step was to add or remove, and the report in the line of the step that
  failed (rule 921). `coduck gh sync status` and the file `STATUS` list that open item once for each blocker whose
  failure the database keeps (rule 922). A sync config that
  takes the place of another is handed these failures under its own name (`syncrun.renamed`, rule 914).
- A failure of a step of a relation between issues names the other issue of that relation (rule 921). The report
  of a sync run holds it in the failure under `other`, the blocker of a step of what blocks a pair and the parent
  of a step of the parent of a pair, with `local` and `github`: the entry of the step holds one of the two in
  `where`, the twin for a step that writes GitHub and the local issue for one that writes locally, and the plan
  gives the other, null where it holds no local issue with that twin (`syncplan.named_beside`, by the addresses
  as they are written). The key is one for both relations, which the sync attribute of the failure tells apart,
  and it is not `parent`: the report holds that word in `local_parents` as the name of a local issue, and a key
  has one form in a document. The line of the failure names the issue after the sync attribute, by its local
  issue and its twin, each where there is one (`syncplan.related_words`), as `failed block LOCAL TWIN blocked-by
  BLOCKER BLOCKERTWIN: WORDS`. No other failure holds the key.
- The open item of a failure of `blocked-by` names its blocker wherever it is listed (rule 922). The table
  `open_items` holds the pair once, and gains no column: `syncrun.refused_blockers` reads the failures that the
  database keeps for the sync config, each that of one blocker, with the local issue of the blocker, the twin it
  failed with, the words it failed with and the time it failed at. `coduck gh sync status` lists and counts the
  open item once for each (`syncplan.by_blocker`), in the order of the names of the blockers, and as it is where
  none is kept: a line names the blocker after the sync attribute, in the cell of that sync attribute, with the
  time at which that blocker failed as `since`, and -j holds `blocker`, with `local` and `github`, and `answer`.
  The file `STATUS` of the folder of open items holds the same lines (`Run.told`, `syncplan.status_lines`). The
  report of a sync run, the plan and `coduck gh sync list` count the pair once. The documents of a plan and of a
  report name the blockers in that one open item, as `blockers`, a list with `local` and `github` for each
  (`syncplan.open_items_of`): for a report those whose failure the database keeps after the sync run, and for a
  plan those whose failure stays by the merge of that plan (`Plan.refused`), since a plan drops no failure that
  a side mended. Their lines hold a line for each blocker under the count of the pair (`syncplan.item_lines`).
  The line that `coduck gh sync watch` prints for an open item that arose names the pair alone. A failure that
  `coduck gh sync new -r OLD` hands over keeps the time at which it failed (`syncrun.renamed`), and OLD, which
  keeps it no more, lists its pair once, with no blocker, while the file `STATUS` that its last sync run wrote
  still names each: `status` of a retired sync config reads the open items that its last sync run left and the
  failures that it keeps now. The line of `status` that says how a failure is settled says of one of
  `blocked-by` what holds for it (rule 917): it goes once its blocker is taken out of the local issue or GitHub
  takes it.
- The open item of a failure of `parent` names the parent that the pair was to get wherever it is listed (rule
  950), as that of `blocked-by` names its blocker. The table `open_items` gains no column. A plan names the local
  parent that it merges for the pair (`Kin.local`), with the twin of that parent at the address it has now
  (`syncplan.parents_named`, `Plan.parents`): a failure that stays was kept with that local parent (rule 906), and
  a link that a look finds stopped by an issue outside the pairs is that of the same parent. After a sync run,
  `syncrun.failed_parents` reads the failures of `parent` that the database keeps for the sync config, each with
  the local parent it was kept with, and gives that parent with the twin that the pairs cache holds for it, for
  the report of that sync run, for `coduck gh sync status` and for the file `STATUS` (`Run.told`,
  `syncplan.by_parent`). For the pair of a project whose parent issue the sync created (rule 945), the parent is
  the issue that the sync config names to create it under, which the failure of its link was kept with: the twin
  of no local issue, named by its address alone. A failure that was kept with no local parent, as that of an
  unlink which GitHub refused once the local issue had left its parent, names none. A line names the parent after
  the sync attribute, by its local issue and its twin, each where there is one, as `F LOCAL TWIN parent PARENT
  PARENTTWIN`, in the lines of a plan before the words of a failure that no sync run made yet, in the report, in
  `status` and in `STATUS` (`syncplan.item_lines`, `syncplan.status_lines`). With -j the open item holds it as
  `other`, with `local` and `github`, in the documents of a plan, of a report and of `status`
  (`syncplan.open_items_of`, `syncplan.status_json`): the key by which a failure names the other issue of its
  relation (rule 921), and not `parent`, which a report holds in `local_parents` as the name of a local issue,
  since a key has one form in a document. The line that `coduck gh sync watch` prints for an open item that arose
  names the pair alone.
- The link of a plan to CoDuck's page is a filter (rule 733). `syncrun.without_twin` makes, of a sync config for
  CoDuck, the tree of the filter language that keeps the local issues a sync run would create twins from, those of the
  local sync set (`syncplan.selected_locally`) that have no twin, and `syncrun.links_of` writes its text
  (`filters.written`) into `q` of the address of the Issues list, with `state=all` and nothing else, escaped as a
  query is. The link of the summary of `setup` is that link, since the summary is made of the document of a plan
  (`syncrun.first_plan`). The tree holds, in this order: `no:twin`; the product or the project; the states that the
  filter of both sides and the local filter pass (`syncrun.states_passed`), as one condition on those of the seven
  that pass both, or the negation of `inbox` and `proposed` where neither names a state (rule 664); the labels and
  then the assignees of the two filters, a condition for each value of which an issue holds every one and one
  condition for those of which it holds one; their milestones; the projects of the local filter; and `updated` from
  the day of `since` on. Each value is the one that the filter names, which is the local one, whatever an attribute
  value mapping calls it on GitHub. A sync config that selects no local issue has no filter and so no link to the
  page, as a sync config for files has none, since there is nothing to look at first on that side: one with
  `select = "github"`, and one whose two filters pass no state together. No filter that keeps nothing is written for
  it. `filters.checked` holds the tree to the table of an issue before it is written, which is the proof that the
  table can say it, and a tree that no text within the limits says, as one longer than 1000 characters or one with a
  value that holds a line end, gives no link either: the plan of such a sync config creates twins and prints no line
  for that side, which the help of `plan` says. A state that is none of the seven is left out of the condition, since
  the sync compares a state as it is written and no issue holds it. What the tree says as the sync reads it: the twin
  field, which is empty or names an issue in every issue that can be read; the product; a state; a label and an
  assignee, which both compare without regard to case (rules 810 and 963). The tree names the product and the project
  in full; a filter takes a name also for an id (rule 963), so for a product or a project whose whole name is an id,
  as `3`, the tree keeps the issues of another one that starts with that id too, as `3-notes`, where a hand made two
  of one id. What it says more widely, so that the list keeps issues which a sync run would not create: `project:` is
  true of an issue also through an issue that it is a part of (`Catalog.boards_of`), where the sync set holds the
  issues on the board alone (`syncplan.inside`); `updated:` reads the latest activity, which a comment and an attached
  file move, where `since` reads the last change of the file (rule 665); and a milestone is compared without regard to
  case, where the sync compares it as it is written (`syncconfig.folded`). The table of an issue has no attribute for
  an issue on a board itself and none for the last change of the file, and no operator compares with regard to case.
  So for a sync config with a project, as its root or in its local filter, with `since` or with a milestone in a
  filter, and for no other, the links that hold a local link hold two keys more, of `syncplan.LINK_CAVEATS`:
  `shown_too_many`, how many issues outside the inbox `issues.matching` keeps for the tree that are no issue of
  `Sets.missing_remote` last changed on or after `since`, and `cannot_leave_out`, which issues a filter cannot leave
  out for that sync config, in words (`syncrun.A_PART`, `OTHER_CASE`, `ONLY_SAID`). An issue whose create the cap of
  rule 750, a failure that stays or an open step holds back is an issue of the local sync set without a twin: the
  list shows it, and it is none of those counted. The Issues list of the page leaves out the inbox whatever its
  filter keeps (rule 173), so where the filters of a sync config pass the state `inbox`, an issue of the inbox that
  the plan creates from is kept by the filter and not shown by that list. For such a sync config, and for no other,
  the links that hold a local link hold the third key of `LINK_CAVEATS`, `not_shown`: how many issues of
  `Sets.missing_remote` last changed on or after `since` are in the inbox. An issue of the inbox that the filter
  keeps and that a sync run would not create, as a part of an issue on a board, the list does not show either, so it
  is none of those shown too many. The numbers are counted on the catalog of `main` that the look of the plan read
  its local issues from (`Look.catalog`, which `syncrun.looked` reads once and hands to `CoduckStore.read_of`), so
  they and the plan are of one commit of `main`, and counting reads `main` no second time: an issue that comes to
  `main` while the look reads GitHub is in neither. `syncplan.plan_json` holds each key only where the links hold
  it, `syncplan.summary_lines` and `Setup.first_run_lines` print a line under the link for each number only where it
  is not 0, the one of `shown_too_many` with those words and the one of `not_shown` with `coduck issue list -q`,
  which lists the issues of the inbox with the others, and the links of every other sync config count nothing.
  `tests/oracle/test_gh_sync_links.py` holds the filter of each kind of sync config as a table, a filter over
  attribute value mappings among them, the issues that `issues.matching` keeps for the link to the creates of the
  plan, before a sync run and after one, the three counts of what is shown too many and the one of what is not shown,
  a plan made while `main` moves, and the list of the page at the link, with an issue of the inbox and without.
- The last lines of a plan count the relations (rule 925). Where the steps of a plan hold a step of a relation
  between issues, one of `syncplan.KIN` or `BLOCKING`, `syncplan.summary_lines` says in one line how many relations
  a sync run would change on GitHub and how many locally, each such step being one, after the line that counts
  the issues it would create, and the lines of `create_with` where there are any (rule 938), and before the one
  of the comments. The line of the creates stays as it is, and a
  plan with no such step holds no such line.

## `coduck upgrade`

- `coduck upgrade` brings this machine to T, the version of the command that runs it, and T holds all it must know of
  an older version, so that no older version needs to know anything of upgrading: every version from 1.6.0 on is a
  start, those released before the command among them (rule 560). Before its role, in this order, the command
  refuses where it runs from no installed package, where its own version is not three numbers, where its record of
  where it came from cannot be read or names no source, where `uv` is not on the PATH, and where uv names no folder
  of tools (rule 563). It has two roles, told by where it runs (rule 561). Where its `sys.prefix`, resolved, is
  `TOOLDIR/coduck` of `uv tool dir` and that folder holds uv's receipt, it is the installed command; run anywhere
  else it is the driver, which takes no VERSION but its own. The installed command takes the driver's steps itself,
  without the install, where the version asked for is its own: VERSION is its own, or without VERSION the highest
  tag `vX.Y.Z` of its git source is not newer than it, as for an install from a commit past that tag, or it came from
  a wheel file or a folder, which names no other version. A newer VERSION, or none from an index, it hands over to a
  driver, from its own source as its `direct_url.json` names it (`coduck==VERSION`, or `coduck@latest` without
  VERSION; the tag `vVERSION` for git), always through uvx with its isolated option, since uvx runs the installed
  tool itself wherever that tool fits the request and a hand-over must never reach the installed command again; it
  passes its options on and exits with that status, and without `uvx` on the PATH it is refused. An older VERSION is
  refused, and so is a newer one for a wheel file or a folder. The driver then refuses, before anything of its own
  changes, an editable install, a checkout under development, which is no release to install; holds `upgrade.lock`
  of the state folder for its whole run, so that one upgrade runs at a time, though other commands do not wait for
  it; and counts the command in uv's folder of commands as installed only where a tool of this uv owns it, its tool
  folder holding uv's receipt. The installed command's `version`, which the driver runs, may finish at its start a
  write its log of actions left undone, as any command does; that is its own, not the upgrade's (rule 563). The
  service is found by its file, never by the platform: the systemd user unit under the config folder first, else
  the one launch agent in `~/Library/LaunchAgents/` whose `ProgramArguments` run `coduck` with `server` and `run`,
  more than one being a refusal, its label the plist's own, so that the source, the help and the pages name no
  label; the port from `-p`, else the last `-p` of the service's command line, read as the server's command reads
  it, a word of its own, joined to its value or joined to it by `=`, else 8090 (`upgrade.port_in`). Whether the
  service runs is its manager's word, systemd's `is-active` or launchd's `print`, read before the stop: a server
  that answers on the
  port while the service does not run is refused with nothing stopped and nothing started, with what the manager
  answered; a service that runs is stopped, and after the stop command the manager is asked until it says the
  service runs no more, then the port until it falls silent, each for at most 10 seconds, a service still running
  being a refusal that changed nothing and a port still answered one after which the service is started again,
  either leaving things as they were. The service is started again only where it ran before the stop, and the words
  say whether that start went through; the unit and the launch agent's file are never written (rule 564). Any other
  failure before the stop, of uv, of git or of the state folder, is refused in the words of what failed. The
  driver's steps go in the order of the steps by hand of "Upgrading" in `deploy/install.md`, each decided from what
  is there and none from a record of an earlier run, so that a run after one that stopped does what is left (rule
  573): the stop and, only while I is not T, the backup of the current state repository into `backups/before-T/` of
  the state folder as `coduck state backup` makes it, written beside its place and moved there once whole, which a
  later run after the install leaves alone and whose failure starts the service again with an earlier backup as it
  was and nothing else changed (rule 566); while I is not T, the install of the driver's own source, the one the line
  typed names, with `uv tool install`, never with uv's option that forces, since a failed install then leaves the
  older command as it was, and with the Python of the tool's receipt, after which the installed command must print
  T: another version leaves the server stopped and names the upgrade that finishes, and after a failure, which shows
  uv's last ten lines, still I starts the service again and names the backup taken, while a command gone, one that
  cannot be run or another version leaves it stopped with the backup named (rule 567); the driver's own migration of
  the current state repository, in an empty folder made before anything changes, which must lie inside the working
  tree of no git repository, after whose refusal or other failure the server stays stopped and the words name the
  backup and the two ways on (rule 568), and the line for the other machines on the remote whenever the migration
  moved a ref, also when it then refused, before the start (rule 574); the start, confirmed once `GET /api/state`
  answers `release` T within 30 seconds, a start not confirmed ending the run with what the start command said where
  it failed, and with a start alone the unit of the marks restarted where it ran, a restart that fails being one
  line, so that a run stopped between the two, or one that finds everything in place, leaves the marks to a restart
  by hand, which the page `upgrading` gives (rules 569 and 570); and the skill of T written to each value of
  `coduck.skillpath` whose file differs, through a link to the file the link names, a link that cannot be followed
  and a value that is no absolute path once its `~` is read being named as files it cannot write while the others
  are written (rule 571). Where I is T, the server answers as T and nothing in the state repository is in an older
  format, it stops, migrates and starts nothing. It prints a line per step as it is done, its last line naming T
  alone where I was T already, and one line alone where every step found nothing to do on a machine with a service,
  which says where no skill file is set; on a machine with no service it says again that it started no server. A
  last line names the machine's other state repositories, each to be brought along with `coduck state switch NAME`
  and `coduck state migrate` (rules 566 and 572). The pages say only what the code does: a restore after going back
  is needed where the migration's own lines of that run said it brought anything to a newer format, never by the
  version (rule 575).
- The question the upgrade asks the port, `GET /api/state` at 127.0.0.1 (`upgrade.served`), has one deadline for the
  whole of it, `ASK_SECONDS`, from the connect to the end of the answer, and not a limit for each read alone (rule
  920). It is asked as HTTP 1.0, so that the answer ends where the connection closes, and the answer is read in pieces
  against that deadline: one that is not whole by then, and one that holds more than `ASK_BYTES`, 65,536 with its
  status line and its headers, which is more than a server of CoDuck's ever gives, is read no further and is the
  answer of something that is no server of CoDuck's, the empty text. So something on the port that sends its answer a
  byte at a time holds a question no longer than `ASK_SECONDS`, and the waits after the stop and after the start,
  rules 564 and 569, end within the seconds they say and one more question at most, with the pause before it. The
  answer is judged only once it is whole, so that it reads the same wherever it was split, and a whole one gives its
  release only as an answer of HTTP with the status 200: its first line, what stands before its first `\r\n`, is the
  status line of HTTP 1.0 or 1.1 with the status 200, with any reason after a space or with none (`upgrade.ANSWERED`),
  and its body, what follows its first empty line, is JSON. Every other whole answer is the empty text too, and none
  ends the upgrade with an error: one under another first line, as the greeting of another protocol, or under another
  status, though its body gives a release, one of no byte at all, and one whose JSON is nested deeper than Python's
  reader goes, which raises `RecursionError` and no `ValueError`. Every released server of CoDuck's answers this
  question as HTTP 1.0 with the status 200, and none answers it with another status and a release. A connection
  refused stays the one answer that says nothing listens, None: something that accepts the connection and closes it
  without a byte does listen (`tests/oracle/test_upgrade.py`).

## The page: structure

- Every address is a load of the page of its own: `app.js` asks `router.js` which view the address shows, draws
  the top bar and starts that one view, and nothing goes from one view to another without a load. The top bar is
  `header#appbar.appbar` in `index.html`, outside `#app`, and `shell.js` draws it on every page. The Reviews list
  and a review draw `#app`. A review keeps its own bar under the top bar, in `#chrome`: its first line,
  `.topbar`, which holds after the state's pill the mark of how the code here stands to the recorded head
  (`review-relation`), whose words give way after the word Comments (`fitTopbar`), and under it the tab row,
  `nav.tabs` (`review-tabs`), which is no `.topbar`; both stay, and the head of two lines, where the review belongs
  and where it lands, scrolls with the body, in `#rv-top` at the top of `#ov` on Overview and of `#col` on Files
  changed, fitted to its width (`fitHead`) whenever that changes, by the window or by the file tree, which a
  `ResizeObserver` on `#rv-top` follows, since no event of the window tells of the tree.
  `renderChrome` draws the bar from the page's state alone, the words of the last step from `S.navWords`, and
  nothing before the review is read, since it also runs when the stars answer. Every other view draws into
  `main#ck-main` inside `#app`. On the page of an issue and of a review, `way.js` puts the line of the way back,
  `nav#ck-way`, between the notices under the top bar and `#app`, outside both.
- A view offers `mount(root, params)`, `refresh(change)` and `keys`, the literal table of its keys for the
  shortcuts dialog, and may offer `key(event)`, which gets the keys no field, menu or dialog took. `app.js`
  mounts the one view of the address and calls its `refresh` after every change the watch hears of, by anyone,
  but a move of the signal or of the remote alone, which no read of a view follows, and after a read that answered
  another version of `main` than the watch last told, or got no answer; so a poll whose answer moved nothing reads
  nothing more and draws nothing. The view
  draws again in place with `keepPlace`, which keeps the focused control and the open editors, and never
  reloads. The page of an issue, the tab Brief of a project and the comments of the inbox's preview draw nothing
  when a refresh read what they drew, so that the refresh after a post, which drew its comment at once, keeps the
  selection and the control under the reader. The page of an issue and the Brief compare the HTML they drew,
  without the words of the times that `time` of `ui.js` draws (`timeless`), since those step as the clock goes by,
  and the comments they read (`drawnFrom` in `comments.js`); the inbox's preview compares the comments it read. A
  refresh that draws nothing brings up to now in place (`timesNow`) the words of the times that `time` draws and of
  those that `threads.js` draws for messages and for their lines of a resolve or a reopen. A read that fails once
  the view has drawn leaves it as it is, with
  one toast for a run of failures (`failedRead` in `ui.js`). Every request of the page goes through `getJson` of
  `state.js`, those of `things.js` and of a review alike, and fails after 20 seconds without an answer, so that a
  write or the read after it that gets none says so and frees the queue of the review's writes; a caller may ask
  for another limit or for none, as the requests of runs do, which keep their own six seconds through the signal
  they give, which ends a request too, and wait for a start however long it takes.
- Controls of the review page carry `data-act`, which `app.js` dispatches to `ACT` in `actions.js` from its
  listeners on the document, but for those of its head, its labels and About this review ("+N", Change the product,
  the labels, Copy name, the help marks, Add to an issue, Add to a project and the crosses), which carry `data-do`
  and write
  through `things.js`, from the listener that `listen(#app)` puts there. Controls of the other pages carry
  `data-do`, which `ui.js` dispatches through `on(name, fn)` from the listener that `listen(root)` puts on the
  view's root, and the top bar's are handled by `shell.js` on the bar itself. The two stand side by side, and
  neither handles the other's controls. A `data-do`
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
  of the views, and the modules of the top bar and of the other pages may hold none (see the bullet on top level
  values below). `core.js` and `blocks.js` import each other: `core.js` puts
  `blocks.js`'s functions into `CoDuck` while it loads, which works because `app.js` is the one way in. Load
  nothing of the page from another starting point, and add no such value that reads a file later in the order.
- The stylesheets, joined in the order `index.html` links them, are one cascade: `style.css`, `files.css`,
  `threads.css`, `dialogs.css`, `list.css`, `runs.css`, then those of the top bar and the other
  pages, which come last: `shell.css`, `ui.css`, `lists.css`, `board.css`, `issue.css`, `inbox.css`,
  `projects.css`, `home.css`, `products.css`, `problems.css`, `comments.css`. `style.css` makes `body` the column
  that holds the top bar above `#app`. A new stylesheet must be linked, and where it stands in that order decides
  which rule wins.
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
- The page names a review in full everywhere: `S.name` on the review page, `data-name` on every hook that stands for
  a review, `name` in the listing, and the addresses built from it by `reviewUrl`, `apiUrl`, `threadUrl` and
  `blobUrl` alone, which write it as one segment (`nameSegment`). An id, words, or a branch and its round alone in an
  address are looked up with `GET /api/names/reviews/TEXT` and replaced by the full name, as for an issue; a bare
  address of a thread shows short by the review's short form (`CoDuck.idOf`). What the page keeps of a review in the
  browser is keyed by its opening version, `opening`, the action id of its first commit or, opened before 1.5.0,
  that commit's id, never by its name.
- A row of a list keeps its title: the title is one line, cut with an ellipsis, and in a list of 480 px or wider it is
  never narrower than 200 px, or than its own text where that is shorter, and nothing of a row stands past the right
  edge of its list. A row of one line, `.ck-line` on Issues and Home, holds its tools and its state and then
  `.ck-line-main`, which wraps: `.ck-line-tl`, the title and the chip of its name (`num`) in two columns, the title's
  as wide as the title (`max-content`) and the chip's taking the rest (`1fr`), down to the least width of `ui.css`, so
  that the chip is cut before the title is, as in `.r-top` on the Reviews list: the grid gives its room to columns of
  content first and to a flexible one last, which no weights of flex do exactly; and `.ck-line-rest`, which holds the
  parts (`.ck-line-where`), then the marks, then the time. `.ck-line-tl` has a flex basis of 240 px, the least title
  and room for a short id, so the rest stands beside the title while it fits beside that basis, whole, and under the
  title otherwise: no part is cut to keep a row on one line, and the rest is one item that does not wrap, so a row is
  never three lines high. A mark and the time never give way: the marks, what is new for you in a review among them,
  stand after the box of the parts and not in it, since that box clips what a short line cannot hold. On a line that
  is too short the parts give way in their order, by flex shrink weights a million apart, since nearer weights cut two
  at once: the chip of the project first, down to twelve letters and its ellipsis, then that of the product, down to
  eight, then the labels, which such a row cuts at sixteen letters wherever it stands (`cut` of `chip.label`, whose
  tooltip starts with the label) and on a short line shorter, while the count of the others stays; what still does not
  fit is clipped at the end of the box of the parts. The card of a list, `.ck-lcard`, is a size container (`container:
  rows / inline-size`), and what a row says follows the width of that card, never of the window, in one step: under
  860 px of the card, which a query writes as 858 px, the width inside the card's two borders, a row of one line says
  its labels as their number (`label-count`), its marks as an icon and a number, and its product beside a project as its
  icon, and leaves out the words "no product" of a product that no file holds, which no short line can cut and which the
  page of the thing says; a box of the parts in which nothing shows then, as one that holds those words alone or with
  the words that nothing is new in a review, leaves the row too, so that no gap stands before the marks and the time,
  and a new part that a narrow row leaves out is named in that rule; on a line that is too short it cuts the words of a
  chip alone, of the project and of a product that stands alone, down to one letter and the ellipsis and whether the
  builder marked the chip `cut` or not: a line of 480 px with two marks and the widest words of a time, as "23 minutes
  ago", has room for no more, the icon of a product and the number of the labels have no shorter form, and what a line
  cannot hold even so is clipped at the end of the box of the parts; a row of the Reviews list puts what is new and
  when on a line of its own under the title
  and keeps every line under it one line, its counts first and its end fading; both cut the words beside a review's
  state of how the code here stands to 12 letters; a row of the list of projects is two lines, the title with the time
  and then its product and labels, the bar and the blocked count, and the row of a file CoDuck cannot read is its
  title's line and its problem; and a row of a board In order gives its title the whole first line: Accept stands
  under it, at the end of the line of the marks, and a level sets a row in by 10 px, no row more than 20 px, in the
  place of the 24 px a level of a wide board. The line under the title of a row of a board and of a row of the inbox
  and the line of a project's product and labels are one line that fades at its end at every width. On the first two
  what waits on the reader stands first at every width, then the other marks, and what only describes after them,
  since a label can be as long as the line; in the inbox the author stands before the marks, cut at sixteen letters.
  The path of a file CoDuck cannot read gives way before its title does. The two lists of a project's card on Home
  stand in no such card: they keep their words at every width, and cut the words of how the code here stands at every
  width. What leaves a row stays in the `title` of what stands there or on the page of the thing. A new row and a new
  part keep this; `tests/oracle/test_page_row_widths.py` holds every list at 1400, 1100, 900, 700 and 480 px, and
  `tests/test_page_home_more.py` the two columns on a long branch.
- `.ck-tl` is the line a title shares with the short form of a name after it (`num`): a short id stands beside the
  title and is never cut (`flex: none`). The short form of a review named by its branch, which `num` marks
  `by-branch`, can be as long as a title. In the two rows that show a review's title on such a line, the Reviews of an
  issue's side column (`titled` in `issue.js`) and of a project (`reviewRow` in `project.js`), where the title and the
  branch do not fit one line the branch wraps below the title, which keeps the line as the row's link, and is cut
  where it is wider than the line; where they fit, it stands beside the title. The wrap needs `:has()`; without it
  the two shrink together. `tests/test_page_title_beside_a_long_name_more.py` holds the two rows and the short id.
- The way back keeps nothing on the server: the origin and the return live in the tab's session storage as
  `coduck.origin` and `coduck.return`, which only `way.js` reads and writes. A view records only when one of its rows
  opens a thing, through `opens` on its root, which sees the click before the browser follows the link, or by
  `record` just before it sets `location.href`; it records the names of every row of that row's section, all its
  pages, from its own state, never the rows of one page, and none of a row that leads nowhere. A view that lands
  calls `taken()` before its first draw: the return is the next load's alone, whatever its page, so a redraw, the
  watch and a reload never land again. `drawWay` runs before the view of an issue mounts and leaves the return for
  it, since the page of an issue lands too.

## The page: reads, writes and their draw

- A post of a comment or a reply, a Resolve and an Open again are drawn from the comments read once the write and
  the page's watch read after it have answered (`readNow` in `comments.js`), never from the view's refresh that the
  write starts, and only then said in the toast; the composer keeps its words until that draw, which empties it.
  When that read fails the composer is emptied all the same, since the server holds the words, and the failure is
  said as every failed read is. Each write owes its toast (`owe` and `paid`), and every toast owed is kept until it
  is given, once, in the order written: by the first draw of comments that hold its write, those kept from its read
  or a later one, or, when its own read was kept, right after that read also where its thing is not shown; toasts
  given at one moment show as the last of them. `take` drops the
  answer of a read that began before the one it kept last, and only a read whose comments or refusal it keeps counts,
  never one that failed, so that an older read that answers late cannot take the post away again. While a post is on
  its way its composer carries `data-state="sending"` and its button says Sending and is off, through every redraw
  and a press of its paragraph's button, which leaves a composer on its way as it is; its field stays open to
  typing, and what is typed there meanwhile stays after the post.
- That is the case of comments of the rule of every write of the page (rule 488): while it goes, its composer or
  control carries `data-state="sending"` and its button says Sending and is off, through every redraw, and its field
  stays open to typing; once it is answered, which gives `version` and the signal and no view, the page reads at
  once what it moved, and a read begun before that answer never replaces what that read drew; it is drawn in one
  turn, its result in place, the text it sent taken out of its box and what was typed after it kept, the busy state
  ended, and then its toast; and the refresh that its signal starts draws nothing where it read what is drawn and
  never tells the writer's own message, comment or reply as news. A refusal leaves the text in its box with the
  refusal's words beside it. On a review the read is `reload`, run in the queue of `queued` after the write, so that
  no poll's reload runs beside it; a composer of a message keeps the refusal in `composer-error`, and the note's
  dialog stays open to typing while its note goes and keeps what was typed meanwhile as a change of the note saved.
  A control of one click, Resolve, Reopen, Withdraw, Apply and a draft's Delete, hands itself to `write` of
  `review.js` (`o.control`), which keeps it pressed, `data-state="sending"`, off and saying Sending, through every
  redraw until the
  draw that shows what it wrote, and so the control a redraw puts in its place, Reopen in Resolve's once another read
  saw the resolve land, so that a second click meant for the first does nothing; `pressKey` knows a control across
  redraws by its action or the actions that share its place, its `data-id` and the thread and message it stands in.
- A new action on many things goes through `commit` in `ui.js` and `POST /api/changes`, one change per row: one
  commit, its message, its Undo and its turn. Never write many things by a loop of single writes.
- An Undo, and every inverse change, is built from the answer of the write, the results' `wrote`, `was` and `items`
  and the `over` the forward change carried, never from a read: a read can be of another commit than the one the
  write made. It inverts only the changes that wrote, in the reverse order, each over what the write left.
- A lock on a control, and the turn of a pick or a move, ends when the page shows the result (`drawn()`), not when
  the server answers: a second pick before the rows are drawn again would act on rows as they were.
- The page writes no header of a state file: the server does, through `tasks.with_field`.
- A page test waits for what a request brings before it reads the page: a view draws once its reads have come
  back, the counts of the inbox and of the settings once `GET /api/feed` has, and the count of the Reviews tab once
  the listing has. Read a row, a count or a notice through `expect`, which
  waits, never at once after `goto` or a click.
- The Reviews list draws itself again in place on every change, as every list of the list pattern does, keeping the
  reader's place, an open menu, the focus and what is typed; no bar waits for a click before the rows move.
- The page of a review reads its version when the watch's signal moved, also while its tab is hidden, and every three
  seconds while the tab is shown, for its branch, whose moves in a clone move no signal, the poll's reads of it one at
  a time (the read of the version that `reload` makes itself runs beside them), and reads the review again when that
  version moved, its `remote` among it, the digest of the clone's record of the remote
  branch, which a fetch moves with no write and which the branch relation and the refusals follow; a move of the
  signal heard while a write, a reload or a read of the version runs is read once they ended. It reads
  the review again too when the watch hears of a change of `main` or of a write of its own through `things.js`, draws
  its own write from the read after the write's answer, and drops a read that answers after a newer one was drawn;
  the pages of issues and projects read again on a change of the review refs too, since they show the titles and
  states of reviews.

## The page: boxes of a text of the state repository

- A box of a text of the state repository is a `textarea` with `data-attach`, the FOLDER/NAME its files go to, and a
  button Attach (`data-cd=attach`, `data-do` on the other pages and `data-act` on the review) in its foot, both drawn
  only while what the box holds can still be saved or posted. The listeners of `app.js` know a box by that attribute
  alone, and an upload finds its place again by its placeholder in any such box, wherever a redraw put it, or else in
  the text of a review's composer whose field is not drawn, as in its Preview tab, which `tookUpload` of
  `threads.js` takes it into on the event `coduck-attach`, or in the kept words of a composer of comments, which
  `keptUpload` of `comments.js` takes it into; the box's own state follows the bubbling `input` event that
  `attachFiles` sends, as it follows typing. A box's Save, Comment, Reply or Post is off, and its keys do nothing,
  while `uploadingIn` of `ui.js` finds the placeholder of an upload under way in its text, so that no text is ever
  saved or posted with a placeholder in it; a new way to save or post such a text asks it too. A new box of such a
  text gives its field the attribute and the button, and a box of another text, as the dialogs that make a thing,
  gives neither.
- The finder of issues (`issuefinder.js`, rules 491 to 500) works in every box of a text of the state repository,
  and also in the Text or Brief field of a dialog that makes a thing and in the Why of the inbox's Cancel, which
  take no files. It knows them by its one selector, `BOXES`, alone, so a new box of such a text is a
  `textarea[data-attach]` or a field that `BOXES` names. It opens only on text typed, an `input` event of the
  browser that inserts, which a deletion is not, and never on one the page sends, which moves it with its `#`
  instead; it writes nothing but the link a choice puts in, through `swap`, whose `input` event the box's state,
  its kept words and its Save or Post follow, so an upload under way in the box is left as it is. The browser tells
  of caret moves by keys one after another only once, so it also looks at the caret on every key. Its keys are taken
  by a listener on the document in the capture phase, so the box's own keys, a
  dialog's Enter and the review's keys never see them; Escape is the shell's, which closes the finder's popover
  first as the topmost, and the finder closes with its popover, while an Escape that an input method composes is
  neither's. A redraw that draws its box anew keeps it open where
  the new box has the focus with its caret at the same `#`, which it checks once a frame while it is open. It stands
  under the line of the caret, from the `#` or, where the query wrapped, from the start of that line, and `queryAt`
  takes the query as one run of letters, digits, hyphens and spaces and checks its single spaces apart, since a
  pattern that took words and spaces apart would try every split of a long query that a full stop ends, on every
  key.

## The page: comments

- A composer of comments belongs to one thing, and in it to one place: a new comment, a reply to a thread, or the
  lines of a passage. Its identity holds the thing: its element, field and buttons carry `data-thing` (`KIND NAME`)
  and `data-key`, its field's `data-keep` is `cmp KIND NAME KEY`, and its field is looked up by that identity, so
  that the press-once rule, `keepPlace` and a post on one issue never take the composer of another for its own,
  also where the inbox's preview moves from one issue to the next.
- What is typed in a composer and not sent is kept for the tab in session storage, one entry per composer,
  `coduck.comment KIND NAME|KEY`, until it is posted or cancelled; a redraw, a reload, a link and the inbox moving
  on all read it back from there. A refused why of the inbox's Cancel goes there too, as the text of a new comment.
- The text and the comments a page shows are of one commit of `main`: `passage-comment` is offered, and a thread on
  lines sits under its block, only while the comments' `main` is the version the text was read at, since a thread's
  lines are those of the comments' commit; until then such threads stand in the section, and when the two differ
  both are read again. The composers of passages stay under their blocks either way. A passage is
  posted on the lines, the `blob` and the `textLine` of the comments it was opened with (rule 482); one kept by a page
  of before 1.5.0, which names the commit of `main` and no blob, takes the blob of the text shown once the text and
  the comments are of one commit, since its lines are drawn on that text.
- A comment on a passage is judged on the innermost block that holds the selected words, by that block's own
  words: its rendered text outside the blocks nested in it, and its own lines, from its first line to its last line
  of own words before the first nested block. While the own words hold as many line breaks as the own lines hold
  line endings, the comment is on the lines of the selected words, a word's line being the block's first line plus
  the breaks before it. Where they hold fewer, as where a code span or a link's title crosses a line ending and
  CommonMark makes a space of it, the comment is on the block's own lines, never on those of the blocks nested in
  it. The quote is the selected words either way. `lineAt` in `comments.js` is the code. A change to the rendering
  of Markdown that swallows or adds a line break moves a block from one case to the other.
- A thread of comments has the same form as one of a review: the shell of a message and its time, the line of a
  resolve or a reopen, the lines an outdated thread was written on and the row a resolved thread folds to
  (`foldHead`) are those of `threads.js`, which both draw with. Change them there, once, and keep no second copy in
  `comments.js`. A resolved thread of comments folds unless it is in `unfolded`, where the reader's unfold, its
  address and every open, keystroke, post and cancel of its reply box put it, and never while its reply box is open,
  words or none, so that no box is ever hidden and `inText` counts only boxes shown; the reader's Resolve takes it
  out of `unfolded` and closes an empty reply box, so it folds at once, but keeps it there while the box holds words.
  An open thread folds from its chat icon (`thread-fold-open`) into `folded`, with the number of its comments then,
  and never while its reply box is open; the reader's last fold or unfold wins across a resolve and a reopen by
  another writer: a fold, of an open thread or of a resolved row, puts the thread in `folded` and takes it out of
  `unfolded`, and an unfold does the reverse. The reader's own Resolve is no fold: it folds the thread at once, as
  above, and a reopen by another writer shows it unfolded.
- The mirrored thread of an issue (rule 611) is drawn by `sectionHtml` of `comments.js` in a block of its own,
  `data-cd=mirrored-thread`, above the list of the other threads, and nowhere else; it is a thread as every other,
  drawn by `threadHtml`, so it folds from its chat icon as an open thread does, and it has no Resolve. The page
  reads of the sync only what the view gives: a message of the mirrored thread without `comment` carries
  `not-synced`, and a message with `versions` its earlier texts in `message-versions`. It offers the two ways to
  start the mirror, `mirror-new` in the composer of a new comment and `mirror-thread` in the foot of an open thread
  on the whole issue, only while the view says `twinned` and no thread is mirrored, and never decides itself
  whether a write lands: a refusal shows in the server's words. So `mirror-new`, once the reader ticked it, stays
  drawn, ticked, where the page offers the mirror no more, as once a comment that arrived opened the mirrored
  thread, and a post sends the tick as it stands; the page never posts a local thread in the place of the mirrored
  one the reader asked for. The toast of a mark, or of a new thread posted as the mirrored one, is the confirmation
  of the request, `mirror-confirm`, which counts the messages of the thread as the comments read after the write
  hold them. The order of the messages of the mirrored thread, by their times,
  is for the eye alone: a message is numbered by the `number` the view gives it, its place in the thread's log
  (`messageNumbers` of `threads.js`), on its element and in its address, so that an address keeps its message
  whatever arrives, and what came in since the reader folded the thread is told by those numbers too.
