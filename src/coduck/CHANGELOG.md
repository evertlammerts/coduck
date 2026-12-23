# Changes to CoDuck

What changed in each version for someone who runs the `coduck` command, newest first. `coduck changes` prints the
section of the version installed, and `coduck changes -s X.Y.Z` every section after version X.Y.Z.

## 1.12.1, 2026-12-23

1.12.1 is a release of fixes alone: of what the page shows where the server cannot answer a filter, and of words that
a user reads in the page, in the refusal of a filter and in `coduck gh sync setup`. An ask of a filter that fails
takes down neither Home nor Issues nor the inbox; the empty list of a text that keeps nothing says so in words that
are also true of a filter that rightly keeps nothing; a pinned view whose text is no filter can be unpinned where it
opens; a view too long to pin says so before its dialog; three refusals of a filter say how a quote is written as a
character; a word, a colon and a blank are one refusal, at the colon; and the summary of `setup` says why it shows no
first sync run. No text is taken that 1.12.0 refused, and none is refused that it took. Nothing is to be done after
the upgrade: 1.12.0 and 1.12.1 read and write the same state, the same pins, the same database of the sync and the
same sync configs. No format changed: the state repository, its reviews and its comments are as they were, the pins
keep their formats and their limits, the database of the sync stays at its format 1 with the same tables and columns,
a sync config stays at format 1 with the same keys, the JSON documents of `-j` keep their format 1 with the same
keys, and `GET /api/matching/issues` answers with the keys it had. The file of the cases of the language,
`coduck/stored/filter/1/cases.json`, keeps its format 1. It holds nine cases more, 315 in all; no case went, and the
cases it held keep their order. Eleven of them give the refusal as 1.12.1 says it: ten keep their place, and their
words end with how a quote is written as a character; and `label: core` is refused at 6, its colon, where it was
refused at 7.

**A filter that the server could not be asked about:**

- On Home, a view of Issues whose ask fails, as while the server fails on one text, fails no read of Home. In 1.12.0
  a Home that loaded so drew no list and said "CoDuck could not read the state repository: ...", and one that was
  drawn already kept every list as it stood and said the same in a message. Now every other list is drawn and follows
  every change. A view for whose text Home holds an earlier answer keeps its rows and its count, and Home says
  nothing. A view for whose text it holds none says "not read" in the place of its count, in the grey of a count and
  with no warning sign, and in the place of its rows stand "CoDuck could not ask which issues this view keeps: ...",
  with the words of the failure, and "Home asks again by itself; meanwhile its issues stand under Other open issues."
  Home asks again with each read.
- Issues opened at an address whose ask fails is drawn whole, where 1.12.0 drew no list there, so that a view pinned
  with such a text could be unpinned nowhere in the page. The note under the field says "CoDuck could not ask about
  this text: ..." and "No row shows until CoDuck can ask about it; it asks again by itself.", and offers Empty the
  field; both sections say "Nothing shows until CoDuck can ask about the text."; every count is 0, the address keeps
  its `q`, and nothing marks the field. At the address of a pinned view Pinned is on, so the view can be unpinned
  there. Once the server answers, the list shows the rows of the text, or the note of its refusal. The inbox opened
  at such an address is drawn whole too, its empty list saying "Nothing shows until CoDuck can ask about the text."
  Where the text itself is the cause, as one of tens of thousands of characters, the page does not ask again by
  itself: the note says "CoDuck could not ask about this text: it is too long for a request." and "No row shows,
  since CoDuck cannot ask about it.", and the text is asked again only once `main`, the comments or the pins move.
- A list that shows the rows of a text keeps them when a later ask of that text fails, on Issues, in the inbox and on
  Home: the rows, the counts and the rows checked stay, the page says nothing, and it asks again with each read. In
  1.12.0 such a list stayed as it stood as well, on Issues and in the inbox as on Home, and the page said in a
  message "CoDuck could not read the state repository: ... The page shows what it read before, and reads again on the
  next poll."
- The note of a text that could not be asked about has neither the sentence "To search for a text as it is written,
  put it in quotes." nor How to filter any more, which are about writing a filter: it says the failure and whose rows
  the list still shows, and offers to put that text back.
- An answer that is not the server's, as the page of a proxy in the place of the names, is an ask that failed: the
  note says "CoDuck could not ask about this text: the server's answer could not be read.", and the page asks again.
  1.12.0 showed the words of an error of the browser for such an answer and did not ask again, or, where the answer
  was JSON without names, showed an empty list, as for a filter that keeps nothing.

**The search field and the pinned views:**

- The empty list of a text that keeps no issue says "No issue here is kept by TEXT now. If you expected some, check
  how it is written: a word, a label or a name that no issue holds keeps nothing, with no warning.", and in the inbox
  the same after "No issue in the inbox is kept by TEXT now." 1.12.0 said "No issue here is kept by TEXT. A word, a
  label or a name that no issue holds is no mistake, so check how it is written.", also of a filter that rightly
  keeps nothing, as that of the link of a plan once every issue has its twin.
- Pinned is never off for a text. At a pinned view whose text is no filter, as one opened from Home, Pinned is on,
  its title "Pinned as NAME, whose text is no filter; a click unpins it", and the note says "No row shows: the view
  NAME holds a text that is no filter. Unpin it with Pinned, then mend the text and pin it again." A click unpins the
  view, with Undo in its toast; the control then reads Pin this view and is off while the text is refused, and the
  focus is in the field. Once the text is mended, Pin this view pins it, and its dialog takes the name that the view
  had, which is free by then. 1.12.0 turned Pinned off while the text was refused, so such a view was unpinned on
  Home alone, after it was pinned anew under another name. On Home the line under a view whose text is refused says
  the two steps, "Open the view, unpin it there with Pinned, then mend the text and pin it again.", where it said
  "Open the view, mend the text and pin it again; then unpin this one."
- Pin this view is off for a view too long to pin, on Issues and on the Reviews list, from the moment its text is
  that long: a filter of up to 1000 characters can make an address longer than the 2000 characters that a pinned view
  holds after the `?`. Its title says "Too long to pin: a pinned view holds at most 2000 characters after the ? of
  its address, and this one has N, since an address writes a quote, a colon or a comma as three. Shorten the text to
  pin it." 1.12.0 opened the dialog and refused the view once a name was typed.
- Pin this view is also off at an address whose own text is refused while the note speaks of another text, typed over
  it, that could not be asked about. 1.12.0 pinned the refused text of the address there.
- How to filter says how a quote is written inside quotes: its line of `"list bar"` now ends with the words: and
  inside them a quote is written `\"`.

**The refusals of a filter:**

- Three refusals end with how a quote is written as a character. A quote that is never closed, as `Say "hello`, was
  refused with `the quote at 5 is never closed`; a quote that opens in the middle of a word, as `5" screen`, with
  `the quote at 2 opens in the middle of a word: text in quotes starts a term or a value`; and text that goes on
  right after a closing quote, as `"Say "hello" on start"`, a title with quotes that was put in quotes as it is, with
  `the character at 7 goes on right after text in quotes, which ends a term or a value`. Each is refused at the place
  it had, and its words go on with `; a quote meant as a character stands inside quotes as \"`, so that the first
  reads `the quote at 5 is never closed; a quote meant as a character stands inside quotes as \"`. A text written so,
  as `"Say \"hello"`, keeps the issues whose name or title holds `Say "hello`, as in 1.12.0. A pattern that took the
  whole of the old words finds the clause after them: take their start, or the words with the clause.
- A word that starts with a letter, its one colon and a blank after it are one refusal, at the colon, whatever stands
  before it: `fix: the bar` and `Fix: the bar` are refused with `the colon at 4 is followed by a blank: a condition
  goes on right after its colon, and a word with a colon stands in quotes`, `label: core` in the same words with `the
  colon at 6`, and `no: label` with `the colon at 3`. 1.12.0 refused the four in three different words: `fix: the
  bar` and `label: core` for the value that is missing, as `fix:` and `label:` at the end of a text still are, with
  `a value is missing at 5, after "fix:"` and `a value is missing at 7, after "label:"`; `no: label` as `no:` at the
  end of a text still is, with `the name of an attribute is missing at 4, after "no:"`; and `Fix: the bar` for its
  name, as `Fix:the bar` still is, with `"Fix" at 1 is no name of an attribute, ...`. A pattern that took `a value is
  missing`, `the name of an attribute is missing` or `is no name of an attribute` for a word, a colon and a blank
  finds `is followed by a blank` now.
- The section of 1.12.0, which `coduck changes -s 1.11.1` prints after this one, says three things that 1.12.1
  changes. It gives the refusal of 1.12.0 for `fix: the bar`: its reason in the point on a colon, a value that is
  missing after the colon, and its words in the point on a view that Home refuses. In 1.12.1 the text is refused at
  its colon, and Home says of a view pinned with it `The text of this view is no filter: the colon at 4 is followed
  by a blank: ...`. To search for such a title as it is written, put it in quotes, as before: `"fix: the bar"`. In
  that point on Home it also gives the line and the steps of 1.12.0 to mend a refused view: a new view under a name
  that no view has, and then an unpin on Home. The page now says the two steps that keep the name of the view, which
  the point on Pinned above gives; the steps of 1.12.0 still work. And where it says, in its point on the note of the
  field and in its point on pinning a view, that Pin this view is off while the text of the field is refused, that
  holds where the control reads Pin this view: at a pinned view it reads Pinned and stays on.
- Every other refusal is as it was: `fix:`, `label:` and `no:` at the end of a text, where what follows is on its
  way, and `Fix:the bar`, with no blank after its colon, keep the words quoted above. A word that starts with another
  character is no condition, so `10: 30` is the two words `10:` and `30`, as before.
- The words stand where they stood: after `-q:` in the last line of the error of `coduck issue list -q`, exit 2; as
  `error` in the answer 400 of `GET /api/matching/issues`; in the note under the search field; and on Home under a
  view that is refused. `place` in the answer of the route is the place that the words name, so for a word, a colon
  and a blank it is the place of the colon: 4 for `fix: the bar`, where it was 5, 6 for `label: core`, where it was
  7, 3 for `no: label`, where it was 4, and 4 for `Fix: the bar`, where it was 1. The note marks the colon in its
  copy of the text.

**`coduck gh sync setup`:**

- The summary says why it shows no first sync run. While the checks refuse the sync config, with `not taken: line N:
  WORDS` above the summary, as where another sync config of the same local issue store maps a value differently,
  1.12.0 printed no number of issues and no address under the summary, and no word of why. One line stands in their
  place now: `The first sync run cannot be planned until the lines above are taken.` A refusal that is about no line
  of the summary stands above it without `line N:`, as the one for a sync config that `setup` would replace and that
  has an open step, which a sync run of that sync config finishes. The line is then `The first sync run cannot be
  planned until what is not taken above the summary is mended.` The plain form prints the line below line 7, the
  second one on two lines, and the drawn form sets it under its rule `The first sync run`, without those four words.
  A pattern that took `Nothing is written yet.` right after line 7 of a summary that is refused finds the line
  between.

**The guide:**

- `coduck docs filters` says the two refusals in its parts on a quote and on a colon and in its list of refusals, and
  what the field, Pinned and Home do where an ask fails; `coduck docs reference`, `coduck docs finding-things` and
  `coduck docs sync` say the same of the page and of `setup`. No help text and nothing of the skill changed.

## 1.12.0, 2026-12-23

1.12.0 brings a filter language for issues: one line of text that says which issues a list shows, as `label:core
no:twin is:open`, made so that someone who knows the search of GitHub can guess it. Four places take it: `coduck
issue list -q FILTER`; the search field of Issues and its address; the pinned views of Issues with Home, and the
search field of the inbox; and the link to CoDuck's page that `coduck gh sync plan` and `coduck gh sync setup` print.
`coduck docs filters` prints the page of the language, The filter language. Nothing is to be done after the upgrade,
but look at two things. On Home, a pinned view of Issues whose text the language refuses holds no issue and says
"filter refused", with how to mend it. And a search text of Issues that you kept, in a pinned view, a bookmark or a
link, means something else where it holds a word that starts with a letter and has a colon in it, a double quote, a
parenthesis, a word that starts with a minus, or `AND`, `OR` or `NOT` in capitals: the points on the search field say
what, and how to search for such words now. No format changed: the state repository, its reviews and its comments are
as they were, the pins keep their formats, the database of the sync stays at its format 1 with the same tables and
columns, a sync config stays at format 1 with the same keys, and the JSON documents of `-j` keep their format 1, with
the keys of `links` in the document of a plan changed as the points on the sync say. So 1.11.1 and 1.12.0 read and
write the same state, the same database of the sync and the same sync configs. A version before 1.12.0 knows no
filter. It reads the text of a view that 1.12.0 pinned with a filter, and the `q` of an address with one, as words,
each of which must stand as it is written, case aside, in the name or the title of an issue: so a view pinned with
`label:core no:twin` nearly always shows "The view keeps no issue now." on its Home and an empty list on its Issues,
with nothing that says why. That is so after going back, and on a machine of an earlier version that shares the state
repository through its remote, which carries the pins; such a view can be renamed and unpinned there as any other.

**The filter language:**

- A filter is made of terms. A term is a condition, `ATTRIBUTE:VALUE`, as `label:core`; a word, or text in double
  quotes, which is searched in the name and in the title of an issue; or a group of terms in parentheses. Terms side
  by side mean "and", and `AND` between two terms means the same; `OR` between two terms keeps what one of them
  keeps; and a minus directly before a term, or `NOT` before it, keeps what the term does not keep. The negation
  binds first, then "and", then `OR`. `AND`, `OR` and `NOT` are words of the language only in capitals.
- Several values with commas between are "one of these", as `label:core,p1`, and the same attribute twice is "both",
  as `label:core label:p1`. `has:ATTRIBUTE` keeps what has a value of the attribute and `no:ATTRIBUTE` what has none.
  `is:open`, `is:closed` and `is:blocked` are true or false of an issue. A day is written `2026-12-01` and meant in
  UTC; `>=`, `<=`, `>` and `<` stand right after the colon, and two dots between two days make a range. A thing is
  named in full or by its id, as `parent:412`. Every value and every word is compared with no regard to case, and a
  condition on a value that is not there is false, so that its negation is true: on an issue without a milestone
  `-milestone:1.12.0` is true.
- The attributes of an issue are `state`, `product`, `project`, `label`, `assignee`, `milestone`, `twin`, `author`,
  `parent`, `child`, `blocked-by`, `blocks`, `review`, `pull-request`, `created`, `updated` and `is`. `state:` names
  CoDuck's seven states, as `state:todo,"in progress"`; `project:` keeps an issue of a board also where it is a part
  of an issue on it; and `updated:` is the latest activity of an issue, the time that a row of Issues shows under the
  sort Latest activity.
- Six examples: `fold list`, the name or the title holds both words; `"list bar"`, it holds those words together;
  `no:twin is:open -state:inbox,proposed`, open, not paired with an issue on GitHub, and neither in the inbox nor
  proposed; `(label:core OR label:page) is:open`, open with one of the two labels; `project:3 no:assignee`, of
  project 3 and assigned to nobody; `updated:2026-12-01..2026-12-21 -label:core`, active in those three weeks and
  without the label core.
- A filter with a mistake is refused before any issue is read, with words that name the place of the mistake, counted
  from 1 in the characters of the text: a text that does not parse, as `label:`, which is refused with `a value is
  missing at 7, after "label:"`; an attribute that an issue does not have, as `lable:bug`, which is a mistake and
  never an empty list; and a value that its attribute does not take, as `state:open`. A name that no issue holds, as
  a label that none carries, is no mistake: such a filter keeps nothing. A filter is one line of at most 1000
  characters, with parentheses at most 8 deep, and an empty one keeps every issue that can be read.
- The whole of it is written in the page The filter language, which `coduck docs filters` prints: the grammar, twenty
  examples, each attribute of an issue with its type, the words of every refusal, the limits, the tree that a filter
  is parsed into, with its JSON form, and what it takes to answer a filter by a query on a database. The package
  holds the cases that the language is tested on, `coduck/stored/filter/1/cases.json`, so that another reader of
  filters can be held to them.

**`coduck issue list -q FILTER`:**

- `coduck issue list -q "label:core no:twin is:open"` lists exactly the issues that the filter keeps, of every state,
  the closed ones among them unless the filter says `is:open`, in the lines and the order of the list, and with `-j`
  in the same JSON. An issue that cannot be read is kept by no filter, the empty one among them. Without `-q` the
  command lists what it listed.
- `-q` stands alone: beside `-p`, `-s`, `-l` or `-a` it is a usage error, exit 2, since the filter says all of it.
  Write `product:`, `state:` and `label:` in the filter, as `coduck issue list -q "product:1 state:todo label:core"`.
  They do not read a value as the options do: `product:` takes a product in full or by its id, and not by its words
  alone, as `-p lantern` does, and `label:` compares with no regard to case, where `-l` takes the label as it is
  written.
- `-q` stands once: a second `-q` is a usage error, exit 2. Write two filters as one, as `-q "label:core label:p1"`
  for the issues that carry both labels.
- The filter is the argument after `-q`, whatever it starts with, so one that starts with a minus is written as any
  other: `coduck issue list -q -label:core`, or `-q "-label:core no:twin"`. So `-q -h` is the filter `-h`, and no
  call for the help. `-q=FILTER` gives the same filter in one argument.
- A filter that is refused is a usage error, exit 2, before anything is read. The words of the refusal stand after
  `-q:` in the line of the error, as `coduck issue list: error: -q: "lable" at 1 is no attribute of an issue: a
  filter names assignee, author, ...`.

**The search field of Issues:**

- The search field takes a filter: its placeholder reads "Search the issues by title or name, or filter them:
  label:core no:twin". The server reads the text and the page does not: at every change of the text the page asks the
  server which issues the text keeps, and for an empty text it asks nothing. The list keeps what the text, the state
  and the filters at the left all keep, and the counts of the states and of those filters are taken through the text.
- The question mark at the right end of the field opens How to filter, at a click or at Enter: ten lines of the
  language, examples that a click adds to the field, the names that a condition takes, and `coduck docs filters`,
  with a button that copies it.
- A text that the server refuses changes nothing at first, since `label:` is on its way to `label:core`: the rows and
  the address stay those of the text that was taken last. Once the text stood unchanged for one second, or at Enter,
  a note under the field says the server's words, as "OR at 12 has no term after it", shows a copy of the text with
  the character at that place marked, a click on which selects it in the field, says whose rows the list still shows,
  and offers Put TEXT back, or Empty the field, and How to filter. The field has the border and the sign of a warning
  meanwhile, and Pin this view is off. Escape puts the text of the list back while the text is refused, and else
  empties the field. A text that the server could not be asked about, as while the server is away, says so in the
  note, "CoDuck could not ask about this text: ...", and marks nothing; the page asks again once the server can
  answer.
- The address keeps the text as `q`, once the server took it, so the address of a list with a filter can be kept,
  sent and pinned. An address whose `q` the server refuses, as a link written by hand, shows the note at once, no row
  and every count 0, and keeps its `q` until a text is taken.
- **Some texts of `q` change their meaning.** Words alone mean what they meant, but for the case folding of the last
  point of this group: an issue is kept where its name or its title holds each of them. A text means something else
  where it holds one of these five: a word that starts with a letter and has a colon in it, a double quote, a
  parenthesis, a word that starts with a minus, or `AND`, `OR` or `NOT` in capitals. Such a text searched for those
  characters in 1.11.1 and is a filter now, or is refused. The next five points say what each has become.
- A colon: a word that starts with a letter and holds a colon is a condition. `label:core` keeps the issues that
  carry the label, where it searched for those ten characters; `fix:this` is refused, since `fix` is no attribute of
  an issue, and `fix: the bar`, since a value is missing after the colon. A word that starts with another character
  keeps its colons, as `10:30`, and is searched for as before.
- A double quote: text in double quotes is searched for as a whole, so `"list bar"` keeps what holds those words
  together, where 1.11.1 searched for `"list` and for `bar"`, each with its quote. A quote that is never closed, one
  that opens in the middle of a word, as `a"b`, and two quotes with nothing between them, `""`, are refused. A single
  quote is a character like any other, so `don't` is searched for as before.
- A parenthesis: parentheses group terms, and one that is never closed, one that closes nothing, as `x)`, one
  directly after a word, as `f(x)`, and a pair with nothing between them, `()`, are refused.
- A minus at the start of a word: `-fold` keeps what does not hold `fold`, where it searched for the five characters.
  A minus that stands alone, as in `a - b`, and a word that starts with two of them are refused.
- `AND`, `OR` and `NOT` in capitals: `fold OR bar` keeps what holds one of the two words, where it kept what held
  `fold`, `or` and `bar`; `fold AND bar` keeps what holds both words, where it asked for `and` too; and `NOT fold`
  keeps what does not hold `fold`, where it kept what held `not` and `fold`. Each is refused where a term that it
  needs is missing: `AND` and `OR` stand between two terms, so `OR` alone and `fold AND` are refused, and `NOT`
  stands before one, so `NOT` alone is. In any other case, as `and`, they are words to search for, as before.
- To search for such a text as it is written, put it in double quotes: `"fix:this"`, `"-fold"`, `"f(x)"`, `"OR"`.
  Inside quotes `\"` is a quote and `\\` a backslash. Also refused now are a text of more than 1000 characters and
  one with a control character other than the tab, which is a blank.
- Words are compared by case folding now, as the server compares every value, where the page compared them in lower
  case. So a few letters find each other that did not: `strasse` finds a title with "Straße", and `ß` every title
  that holds "ss". A text with such a letter finds more than it did and never less.

**Pinned views, Home and the inbox:**

- A view of Issues is pinned with the text of its search field as the address holds it, so a view is pinned with its
  filter, in the format that the pins had. The dialog of Pin this view shows the address and, under it, the text as
  it is written, as "Its text: label:core no:twin". No view is pinned while the text of the field is refused: Pin
  this view is off then, and its title says "The text in the field is no filter, so there is no view to pin".
- On Home the list of a view of Issues shows the issues that Issues shows at the view's address: Home asks the server
  which issues the text of each view keeps, once for each text and never for a row, when it loads and whenever it
  reads again after a change.
- A view whose text the server refuses, as one pinned before 1.12.0 with words that are no filter now, holds no issue
  on Home. Its heading says "filter refused" in the place of its count, and in the place of its rows stand the
  server's words, as `The text of this view is no filter: a value is missing at 5, after "fix:"` for a view of `fix:
  the bar`, a copy of the text with the place marked, and "Open the view, mend the text and pin it again; then unpin
  this one." Its issues stand under Other open issues meanwhile. To mend it, press Open the view, which shows Issues
  at its address with the note under the field; write the text as a filter, or put it in quotes to search for it as
  it is written, as `"fix: the bar"`; press Pin this view and give it a name that no view has; and unpin the old view
  on Home, where the pencil of the new one renames it.
- A view whose words are a filter now is not refused and says nothing: it shows what the filter keeps. So open each
  view of Issues whose text holds one of the characters that the points on the search field name, and see that it
  still shows what you pinned it for.
- The search field of the inbox takes a filter by the rules of the field of Issues, with the same note, the same
  times and How to filter; its placeholder reads "Filter by words, or as no:label". A few things differ, since the
  inbox is worked through by its keys. Enter leaves the field once its text is taken and stays in it on a text that
  is refused, where it left the field whatever it held; Escape puts the text of the list back, or empties the field,
  and then leaves it; the note stands under the row of the field and of the filters chosen; the chip of the text
  beside the field says the text of the list; and where a text keeps no issue of the inbox, the empty list says so.
- The Reviews list and Projects take no filter: their fields search words, as before.

**The GitHub sync, the link to CoDuck's page:**

- The link `on this machine` of `coduck gh sync plan`, and the address of CoDuck's page under `See them first:` in
  the summary of `coduck gh sync setup`, are the Issues list with a filter in `q` and every state, as
  `http://localhost:8090/issues?q=no%3Atwin+product%3A2-client+-state%3Ainbox%2Cproposed+label%3Ashared&state=all`.
  Its filter, `no:twin product:2-client -state:inbox,proposed label:shared`, keeps the local issues that the sync
  config selects and that have no twin, so the list shows the issues that a sync run would create twins from, and
  `coduck issue list -q` with that filter lists them at the command. 1.11.1 linked the list with `product=` or
  `project=`, a `label=` for each label that the filters ask all of and `state=all`, which could show more than a
  sync run would create, as proposed issues and issues that have a twin.
- The line under the link that counts what the list shows too many, `(also shows N issues that a sync run would not
  create)`, is printed only where a filter cannot leave such issues out, and then says which they can be, after a
  colon: for a project sync and a sync config whose local filter names projects, `an issue that is only a part of an
  issue on a board`; for one whose filters name a milestone, `an issue whose milestone differs from the one named by
  the case of a letter`; and for one that names `since`, `an issue of which only a comment or an attached file is
  from the day of since or later`. So it reads `(also shows 2 issues that a sync run would not create: a filter
  cannot leave out an issue that is only a part of an issue on a board)`, and in `setup` it starts with `(it also
  shows` or `(the second also shows`, as before. A pattern that took the closing parenthesis right after `create` now
  finds the colon there.
- A new line counts what the list does not show. The Issues list leaves out the inbox whatever its filter keeps, so
  for a sync config whose filters pass the state `inbox`, and where a sync run would create a twin from an issue of
  the inbox, the next line is `(does not show 1 issue in the inbox that a sync run would create a twin from: coduck
  issue list -q with this filter lists it)`; in `setup` it starts with `(it does not show` or `(the second does not
  show`.
- A sync config whose filter would be longer than a filter may be, 1000 characters, or would hold a value that no
  filter holds, as one with a line end, gets no link to CoDuck's page: its plan creates twins and prints no line `on
  this machine`. One that selects no local issue has none either, as before.
- With `-j`, the document of `coduck gh sync plan` keeps `format` 1, and its `links` changed. `links.local` is the
  address with the filter, or null. `links.shown_too_many`, which every document held, with 0 where the list showed
  nothing too many, is there only where `links.local` is an address and the sync config is one whose filter cannot
  leave such issues out, the three kinds of the point above; a script that reads it takes 0 where the key is absent.
  `links.cannot_leave_out` came with it, in the same documents: a list of the words that say which issues those can
  be. `links.not_shown` came, only where `links.local` is an address and the filters of the sync config pass the
  state `inbox`: how many issues of the inbox a sync run would create a twin from, which the list at `links.local`
  leaves out. `links.github` is as it was.

**For a program that reads CoDuck:**

- `GET /api/matching/issues?q=TEXT` is new. It answers `{"version", "names"}`: the names of the issues that the
  filter TEXT keeps, in the order of names, of every state, the inbox among them, as `coduck issue list -q TEXT`
  lists them, and the commit of `main` they were read at. An empty TEXT keeps every issue that can be read. A filter
  that is refused answers 400 with `error`, the words of the refusal, and `place`, the place of the mistake, counted
  from 1 in the characters of TEXT; a query that is not one `q` and nothing else answers 400 too, and a state
  repository that cannot be read answers 409, as to every read. The search fields of Issues and of the inbox and Home
  ask by it.

**The help, the skill and the guide:**

- `coduck issue list -h` describes `-q`, and the one line of the command in `coduck issue -h` is now `list the open
  issues, or those a filter keeps`. `coduck gh sync plan -h` says what the link to CoDuck's page holds and names the
  keys of `links`. The skill that `coduck skill` prints says how to list issues by a filter, and `coduck docs cli`,
  `coduck docs finding-things`, `coduck docs sync` and `coduck docs reference` say the same of the command, the page
  and the link.

## 1.11.1, 2026-12-22

1.11.1 is a release of fixes alone: of what `coduck gh sync setup` says, of what a plan, the report of a sync run and
`coduck gh sync status` say about a link that failed, and of the link to GitHub that a plan prints. `setup` says that
an issue above a new parent issue is closed, which sync config syncs a project already, and that a new issue on
GitHub stays synced without a label by which issues are picked there; it breaks a row of a list that would pass 80
columns, and offers a default for the repository of a new parent issue under no issue. The open item of a link that
failed names the parent that the pair was to get. Nothing is to be done after the upgrade: 1.11.0 and 1.11.1 read and
write the same state, the same database of the sync and the same sync configs. No format changed: the state
repository and its reviews are as they were, the database of the sync stays at its format 1 with the same tables and
columns, a sync config stays at format 1 with the same keys, and the JSON documents of `-j` keep their format 1, with
the key `other` added to the open item of a failure of `parent`.

**`coduck gh sync setup`:**

- An issue above a new parent issue that is closed is taken as in 1.11.0, now with a warning right below the line of
  its read, `warning: OWNER/NAME#N is closed: the new issue is created under it all the same.`, also for the issue of
  `-u`, and line 1 says so after it: `a new issue "TITLE", which the first sync run creates in OWNER/NAME under #N,
  which is closed, with the brief as text`. The return key at line 1 keeps those words and warns of nothing anew.
- From this machine, in `What on this machine?`, the row of a project that a sync config syncs, one that is not
  retired, ends with `, synced by NAME`, as `3 issues on its board, synced by parser-rewrite`: for one that pairs the
  project with an issue or a GitHub Project, and for one that is to create its issue. Where a sync config is to
  create the issue of the project, `warning: Setup goes on as the replacement of NAME, which creates a new issue for
  PROJECT already: ...` comes once the row `to a new issue, which the sync creates from the project` is picked,
  before the question for the issue above, where 1.11.0 printed it after the questions of the new issue.
- Where issues are created on both sides and a new issue on GitHub does not get a label that the filter on GitHub
  asks for, so that a search by that label does not show it, line 4 ends with one clause more: `; a new issue stays
  synced without it`, or `without them`, as after `with the labels it has in CoDuck; NAME is not added` or after
  `without the label NAME`, and where a new issue gets other labels by `create_with`, `; a new issue stays synced
  without the label NAME, by which issues are picked there`. A pattern that took the end of line 4 after those words
  now finds the clause there. Below the summary, a line under the address on GitHub says `(the first does not show
  the issues that the sync creates there without the label NAME)`, or `(it does not show` where it is the only
  address.
- A row of a list that would pass 80 columns is broken at a blank, in both forms, and in the drawn form also one that
  would pass a narrower terminal. What stands beside the row goes on in its column where the row then stays within
  the width and takes no more lines than without the column; else it follows the words of the row after four blanks,
  and the row goes on under its words. In the drawn form the mark stands at the first line of such a row, and the
  arrow keys move it over the row in place. 1.11.0 printed each row on one line, which the terminal broke where it
  would.
- Where the new parent issue goes under no issue, `In which repository is it created? Paste its address.` shows a
  default in brackets, as `[acme/work]`: the repository in which the other sync configs of the product that the
  project is about create twins, its product syncs and the project syncs of its projects, but for one that selects
  issues on GitHub alone; none where they name none or several. The return key takes it and writes it as
  `create_parent_in`, where 1.11.0 did not take the return key there. A default that the return key took is no
  repository that was typed: where line 1 then names an issue above, the question shows the repository of that
  issue, and the sync config holds `create_parent_under` alone.
- In the drawn form, where the first sync run left something to settle, each line of its report that is wider than
  the terminal is broken at a blank, with what follows set in four columns further, so that the terminal cuts no
  word; a word that is wider than the terminal by itself, as the path of the folder of open items, stays whole. The
  plain form prints the report as `coduck gh sync run` prints it, as before.

**`coduck gh sync`, a link that failed:**

- The open item of a failure of `parent` names the parent that the pair was to get, after the sync attribute, by its
  local issue and its twin, as the open item of `blocked-by` names its blocker: in a plan and in the report of a sync
  run as `F LOCAL TWIN parent PARENT PARENTTWIN`, in a plan with `: WORDS` after it where the line has them, in
  `coduck gh sync status` as `F  LOCAL  TWIN  parent  PARENT  PARENTTWIN  since TIME`, and in the file `STATUS` as
  `F LOCAL TWIN parent PARENT PARENTTWIN`. 1.11.0 printed no parent there, so a pattern that takes the end of the
  line, `since` or the colon right after `parent` now finds the two names between.
- With `-j` such an open item holds `other`, with `local` and `github`, in the documents of `coduck gh sync plan`,
  `run` and `status`: the key by which a failure of a report names the other issue of its relation, since a report
  holds `parent` already, in `local_parents`, as the name of a local issue. For the link of a parent issue that the
  sync created, the parent is the issue that `create_parent_under` names: the lines give it by its address alone, as
  `F project:NAME OWNER/NAME#M parent OWNER/NAME#N`, and `other` holds it as `github`, with `local` null. The open
  item of a failure that was kept with no local parent, as that of an unlink that GitHub refused after the local
  issue left its parent, names none and holds no `other`.
- `status` and the report of a sync run name the parent that the database kept with the failure, which 1.11.0 kept
  too, so they name it also for a failure from before the upgrade. The file `STATUS` has the new line from the first
  sync run after the upgrade, which writes the folder of open items anew.

**`coduck gh sync plan`, its link to GitHub:**

- The link to GitHub of a plan, in its line `on GitHub` and as `links.github` of `-j`, names a label and a milestone
  of the filter of both sides as GitHub has them, as the address of `setup` does: where a row of
  `sync.value_mappings.labels` or `sync.value_mappings.milestone` gives one other names on GitHub, a label by every
  name it has there, with commas, of which GitHub's search takes any one, and a milestone by its one name there. A
  label of that filter that has no name on GitHub, and a milestone that has none or several, are left out of the
  search. 1.11.0 named them by their names in CoDuck, so that its search could list other issues than the plan
  counted. The labels and the milestone of the filter on GitHub are named as before.

**The help and the guide:**

- The help of `coduck gh sync plan` says that its steps are the exact ones but for the state of a twin that a sync
  run creates, which the sync run writes right after the create, since GitHub creates every issue open, and in a
  repository with issue statuses in Backlog: the plan shows the create alone. The steps of a plan are as in 1.11.0.
  `coduck docs sync` says the same, why the first line of a plan can count more pairs than local issues, and what
  GitHub was seen to do with a label that a repository lacks, with the case of a label, and with the tags of a
  parent issue that was unlinked from the issue above it.

## 1.11.0, 2026-12-22

`coduck gh sync setup` is built anew: it starts from one address on GitHub, shows everything else on one summary of
seven numbered lines that you change by their numbers, writes nothing before your yes, offers the first sync run
after it, reads input that is no terminal, and draws at a terminal. A sync config can hold three new keys, each off
unless it names it: `select`, on which side issues are picked for the sync; `create_with`, the labels that every
issue the sync creates on a side gets; and `create_parent_under` with `create_parent_in`, a parent issue that a
project sync creates. And every list of the page keeps the title of each row. Nothing is to be done after the
upgrade. No format changed: the state repository and its reviews are as they were, the database of the sync stays at
its format 1 with the same tables and columns, a sync config stays at format 1, and the JSON documents of `-j` keep
their format 1, with the keys that the points below name added. Only a sync config that holds one of the new keys is
for 1.11.0 alone, also one with `select = "both"`: a version before it refuses such a file by that key, as
`product.github.create_with is no key of a sync config of format 1`, at `coduck gh sync new` and each time it reads
one that is registered. So after going back to such a version, as 1.10.2, `plan`, `run` and `watch` of such a sync
config are refused, `coduck gh sync list` shows it with `its file is no sync config that this version reads`, and
`show`, `status`, `log` and `retire` work. While it is registered and not retired, that version also refuses `coduck
gh sync new` and `setup` of every sync config of the same local issue store, for CoDuck its state repository, and
`coduck gh sync diff` of every issue of it, since they read each sync config of that store: retire it, or register a
file without the key in its place with `coduck gh sync new -r NAME NEWNAME FILE`. `setup` writes such keys by itself,
as the points below say.

**`coduck gh sync setup`, built anew:**

- It starts from one address, at `What do you want to sync? Paste its address on GitHub:`. An issue, as
  `OWNER/NAME#N` or the address of its page, becomes a project whose board holds its sub-issues; a repository, as
  `OWNER/NAME`, by the address of its page, by the page of a label, by the address of a search of its issues, or with
  `label:NAME` after it, feeds a product; a GitHub Project becomes a project. The return key there starts from this
  machine instead: `What on this machine?` lists the products, the open projects and a folder of Markdown files, and
  the next question asks where on GitHub it goes. 1.10.2 asked its questions one after another, from the side you
  started from, before it showed anything.
- Where it lands in CoDuck is one list, `Where does it go in CoDuck?`: for an issue or a GitHub Project a new project
  about each product, each open project and a new project about a new product; for a repository each product, a new
  product and a folder of Markdown files. A project whose `twin` names the issue already, and the project of a sync
  config that syncs the same issue or GitHub Project, settle it in one line, and that sync config is replaced after
  the yes, as `coduck gh sync new -r OLD` replaces one. For an issue in a CoDuck that holds no product, `setup` asks
  `What is that software called?` and makes the product after the yes.
- Everything else is a default on one summary of seven numbered lines, `On GitHub`, `In CoDuck`, `Which issues`, `New
  issues`, `Kept equal`, `Name` and `Other`, which ends with what the first sync run would create and, under `See
  them first:`, the links of `coduck gh sync plan`. At `Set it up? [Y/n]` a number opens the questions of its line,
  several numbers, as `3 5`, those of several lines, and `file` prints the sync config; the summary then comes again,
  with a `*` at each line that changed. Every key that a sync config of format 1 can hold is set through a line, but
  for `username` of a sync config for files and `create_with` of a side on which nothing is created, which do
  nothing. The name of the sync config is made from the title of the project, or from the name of the repository and
  the label of the address, with a number after it where it is taken; line 6 changes it, and `-a NAME` gives it.
- Nothing is written before the yes, and no file is written after it unless line 6 names a path for a copy: CoDuck
  keeps the sync config beside the database of the sync, and `coduck gh sync show NAME` prints it. 1.10.2 asked for a
  file and wrote the sync config there. After the yes the checks of `coduck gh sync new` run once more; then `setup`
  makes the product and the project you asked for, saves the sync config and offers the first sync run, the one of
  `coduck gh sync run NAME -y`: `Run it now? [Y/n]`, or `[y/N]` where that run would create an issue on GitHub or its
  plan is not known. The last lines, under `From here:`, name `coduck gh sync watch NAME` and `coduck gh sync run
  NAME`.
- A sync config that the checks refuse no longer ends `setup`, which 1.10.2 ended with 1: the refusal stands above
  the summary as `not taken: line N: WORDS`, N being the line that holds what was refused, and `Set it up?` comes
  again. Nor does an answer that it cannot use: it gets one line that says what is wrong and the prompt again, and
  after a read that GitHub refused, as for a login that lacks a scope, the return key reads the same thing again once
  you mended it.
- Arguments answer the questions beforehand: `coduck gh sync setup [-p PRODUCT | -t TITLE | -i PROJECT | -f FOLDER]
  [-u ISSUE] [-a NAME] [-y] [ADDRESS] [label:NAME ...]`. ADDRESS answers the first question; `-p` names the product,
  for an issue the one that a new project is about; `-t` the title of a new product; `-i` a project that exists; `-f`
  a folder of Markdown files; `-u` the issue under which the sync creates a new issue for a project; `-a` the name;
  and `-y` the yes, also for a public repository, after which no first sync run is offered. What is left is asked,
  so `coduck gh sync setup acme/work#128 -p 2-python-client -y` asks nothing. An argument that cannot be used gets a
  line `not taken:` and its question; one whose question does not come, as `-f` with an issue, gets a line that says
  why, and `setup` goes on, with a `-y` that was given still holding.
- Input that is no terminal is read line by line, each answer printed after its prompt, so an agent or a script can
  drive `setup`; 1.10.2 refused to run without a terminal. The questions and their order are all new, so a script
  that typed the answers of 1.10.2 at a pseudo terminal must be written anew: pass the address and the arguments,
  with `-y`, or type the answers to the summary on standard input; a script that writes the sync config itself
  registers it with `coduck gh sync new NAME FILE`, as before. A no at `Set it up?` ends with 0 and `Nothing was set
  up, and nothing was written.`; an interrupt or the end of the input ends with 1, before the yes with `coduck: gh
  sync setup was stopped before your yes, so nothing was written`, and after it with a line that says what was made
  and the command that finishes.
- Before the yes `setup` reads nothing from GitHub twice and no comments at all, also not those of a product that
  another sync config pairs already: the first sync run reads them, which the summary says where issues are on both
  sides already. After the yes the checks ask GitHub anew, each thing once.
- At a terminal `setup` draws: where its standard input and its standard output are both a terminal, `TERM` is not
  `dumb` and the terminal has 40 columns or more. It opens with a banner, `CoDuck VERSION   sync setup`, puts a
  marker in column 1 (`?` a question, `›` where you type, `✓` what was read or done, `!` a warning, `✗` an answer not
  taken), draws the summary between rules no wider than 80 columns, turns a spinner while GitHub is read, and in a
  list `↑` and `↓` move the mark and the return key takes the marked row. Where the locale is not UTF-8 it draws in
  ASCII, and `NO_COLOR`, set and not empty, takes the colours away. Everywhere else, as in a pipe, with `TERM=dumb` or
  on a narrower terminal, it takes the plain form, which asks and writes the same, with the words `ok:`, `warning:`
  and `not taken:`.
- `setup` asks for the three new keys. Line 3 first asks `3 Where are issues picked for the sync?` (`select`), with
  the rows `on both sides`, `on GitHub alone: its issues come in, and none of PRODUCT goes out` and `in CoDuck alone:
  its issues go out, and none of OWNER/NAME comes in`; the return key keeps what holds. Line 4 asks, for each side on
  which issues are created, `What does each new issue on GitHub get? A label, or several with commas; none for
  nothing.` (`create_with`), and the same for a new issue in CoDuck and a new file. From this machine, for a project
  whose `twin` is empty, `Where on GitHub does it go?` also takes the row `to a new issue, which the sync creates
  from the project`, after which `setup` asks `Under which issue is the new one created? Paste its address; Enter for
  none.` and, after the return key, `In which repository is it created? Paste its address.`; `-u ISSUE` answers the
  first, so `coduck gh sync setup -i PROJECT -u ISSUE -y` asks nothing.
- Two keys come as defaults. A repository that is public starts as picked on GitHub alone, `select = "github"`,
  so that the sync creates no issue there, and line 4 reads `only in CoDuck, since OWNER/NAME is public`: with `-y`,
  `setup` of a public repository saves a sync config that creates no issue on GitHub, and `on both sides` at line 3
  gives the sync both ways. And a repository given with a label gives that label to each new issue on GitHub,
  `create_with = { labels = ["NAME"] }` under its side of GitHub, which line 4 says as `each with the label NAME` and
  line 5 as `not the label NAME, which each new issue on GitHub gets: no sync of this CoDuck carries it to the other
  side`. `none` at line 4 takes it out. It is given only while the filter on GitHub holds the label as the address
  wrote it: not once a rule of line 3 gives that filter other labels, takes its labels out or names the label on both
  sides, once a row of line 5 gives the label another name, or where another sync config of the state repository
  gives it a counterpart; line 4 then says that the label is not added.

**`coduck gh sync`, on which side issues are picked: `select`:**

- `select` under `[sync]` says on which side issues are picked for the sync: `both`, the default, `github` or
  `local`. With `github` the issues on GitHub that pass the filters come in, and a local issue that has no twin gets
  none; with `local` the local issues go out, and an issue on GitHub that no twin field names gets no local issue.
  Every pair is synced both ways as ever, with its comments, its place in a project and its relations. Its use is the
  public repository of a piece of software, from which issues come in and where the sync creates nothing. Another
  value is refused with the key `sync.select`, in the words `sync.select must be "both", "local" or "github"` and
  the value.
- An issue of the side that picks nothing, which passes the filters, has no counterpart and was last changed on or
  after `since`, is in no step and no open item and changes no exit status. A plan counts it in a line after the line
  of the creates, as `3 local issues stay without a twin: this sync config selects issues on GitHub alone.` or `2
  issues on GitHub stay without a local issue: this sync config selects local issues alone.`, and `plan -j` names
  each under `not_selected`, a key that the document holds only where `select` is not `both`. A report has neither,
  and `coduck gh sync list ISSUE` names such an issue in none of the sets of that sync config.
- With `github`, which creates no twin, `coduck gh sync new` asks the agreement `-y` for the repository whose issues
  the sync config syncs, `repo` of a product sync also where `create_in` names another, and refuses without it in
  the words `the repository OWNER/NAME, whose issues the sync config writes, is public, so anyone can read everything
  that is synced there; agree to that with -y`. `new` checks `select` against no other sync config, and `new -r`
  hands nothing over for it.

**`coduck gh sync`, what each new issue gets: `create_with`:**

- Each side of a sync config, `github`, `coduck` and `files` of a product sync and of a project sync, can name the
  labels that every issue the sync creates there gets, as `create_with = { labels = ["Python"] }` under
  `[product.github]`. A new twin is created with those of the side of GitHub, in the one request of its create and
  beside the labels of its local issue, and a new local issue or file with those of the local side, both also where
  the sync config does not sync `labels`. Nothing else gets them: a pair that the sync found gets none, and a create
  that an earlier sync run began is finished with what its request held.
- Such a label is out of the merge of labels for every sync config of the same local issue store, which for CoDuck is
  the whole state repository: also for the sync config of another product, which names no `create_with` itself. Once
  one sync config of a state repository is registered with a label there, no sync config of that state repository
  carries a label of that name, in any case of its letters, to the other side, takes it off either side, puts it
  back where a person took it off, or finds a conflict in it, and `coduck gh sync diff` lists no difference for it.
  So a label of that name that your issues carry in CoDuck no longer reaches GitHub, and the other way round. Only a
  sync config that is retired, or whose file cannot be read as it was registered, names no label any more.
- A plan says what a new issue gets, in a line after the count of its creates, as `Each issue created on GitHub gets
  the label Python.`, and with `-j` its document holds `create_with`, with `github` and `local`, only where the sync
  config names labels there. A filter of one side by such a label selects what the sync created.
- `coduck gh sync new` refuses a label of `create_with` that stands in its list twice in another case, that is no one
  line or has a blank at an end, or that a row of `sync.value_mappings.labels` names on its side, each by its own
  key, as `product.github.create_with.labels.1: "Python" stands in row 1 of sync.value_mappings.labels as well, and a
  label of create_with is out of the merge of labels, so no row gives it a counterpart`; and a label of the filter of
  both sides that stands for one, which belongs under the filter of a side. It also refuses a sync config that gives
  a label of `create_with` of another sync config of the same local issue store a counterpart, by a row of its labels
  or by its filter of both sides, in words that say `is a label of create_with in one of the two, which no merge
  carries`.

**`coduck gh sync`, a project sync that creates its parent issue:**

- Under `[project.github]`, in the place of `project` or `parent`, a project sync can name a parent issue that the
  sync creates: `create_parent_under = "OWNER/NAME#N"`, the issue under which it is created, `create_parent_in =
  "OWNER/NAME"`, the repository of one that hangs under no issue, or both. Its parent issue is the issue that the
  `twin` field of its project names. While that field is empty, the first sync run creates the issue from the title
  and the brief of the project, writes it into the field, links it once under the issue of `create_parent_under`, and
  creates the twins of the board under it, all in one round. From then on it is a project sync with a parent issue,
  as 1.9.0 brought them. A `twin` that a person set names the parent issue too, and then nothing is created.
- A plan holds that create as the first of its creates, `create on GitHub  project:NAME  in OWNER/NAME`, with `link
  under OWNER/NAME#N  project:NAME` after it. `coduck gh sync new` names the side of GitHub as `a new issue in
  OWNER/NAME under OWNER/NAME#N`, reads the issue to create under and refuses one that is gone, moved, a pull request
  or holds a hundred sub-issues, and asks the agreement `-y` also for a public repository of the new issue or of the
  issue above it. `coduck gh sync list`, which reads no state repository, names that side as `the issue that its
  project names, or else a new issue in OWNER/NAME under OWNER/NAME#N` until a sync run paired the project.
- A parent issue that a person unlinked or moved later is left where it is. A link that fails, as one that GitHub
  refuses or one under an issue that is gone by then, leaves the new issue as the parent issue, with the board synced
  under it, and is a failure of `parent` of `project:NAME`, which stays until `coduck gh sync retry project:NAME
  parent`.
- Each of the three keys was tried against GitHub, in one private repository of a user account: a create with a label
  that the repository lacks, which GitHub then makes; two sync configs of one product, one of them with `select =
  "github"`; and a parent issue created under an issue, with its board. Not tried there: a public repository, a link
  under an issue of another repository or of another owner, and a GitHub Project. `coduck docs sync` says all of it
  under "On which side issues are selected" and "What a new issue gets", in "A sync config", and under "A parent issue
  that the sync creates" and "Setting a sync up by questions".

**`coduck gh sync`, every sync config:**

- A `[project.github]` that names no thing on GitHub, or two, is refused with the same key in other words:
  `project.github names one thing on GitHub, project, parent, or a parent issue to create with create_parent_under or
  create_parent_in, and this one names project and parent`, or `and this one names none`. 1.10.2 said `project.github
  holds one of project and parent, and this one holds both`, or `neither`.
- A twin that GitHub refused to create is an open item, and `coduck gh sync retry` of it a try again, only of a sync
  config whose local sync set holds its local issue. 1.10.2 could list such a failure among the open items of another
  sync config of the same state repository whose filters do not pass that issue, as the sync config of another
  product, and a `retry` there took the try away from the sync config that creates the twin. Where no sync config
  selects the issue any more, the failure and its try wait until one does.
- The line of `coduck gh sync status` that says how an `F` is settled names the link of a parent issue that the sync
  created: `Take its cause away: the link of a twin that is a sub-issue of another issue is then tried again by
  itself, while the link of a parent issue that the sync created waits for coduck gh sync retry project:NAME parent,
  and a failure of blocked-by goes once ...`, the rest as in 1.10.2.
- `coduck gh sync list` gained the words above for a sync config that creates its parent issue, in its line and as
  `github` of `-j`, and a plan the lines of `create_with` and of the issues that are not selected, with the keys
  `create_with` and `not_selected` of `-j`. For a sync config that names none of the three keys both print what
  1.10.2 printed. The one line of `setup` in `coduck gh sync -h` is now `set up a sync by a few questions, and offer
  its first sync run`.

**The page:**

- A row of Issues, of Home, of the Reviews list, of the list of projects, of a board In order and of the inbox keeps
  its title: the title is one line, cut with an ellipsis, and in a list of 480 pixels or wider it is at least 200
  pixels wide unless it shows whole. What does not fit beside it stands under it, so that a row of Issues and of
  Home is then two lines, never three, and nothing of a row stands past the edge of its list. Before, every other
  part of a row kept its whole width, and in a narrow list, as Issues beside its filters in a small window, the
  title of a row could get no room at all.
- What a row says follows the width of its list, not of the window. In a list narrower than 860 pixels the labels of
  an issue show as a tag with their number, the threads that wait and the problems as their icon and their number,
  and a product beside a project as its icon alone; on Home a review's row says what is new as a clock with its age,
  and on the Reviews list what is new, when the review was updated and "N new" stand on a line of their own under
  the title. A label of more than sixteen letters is cut at every width; "N threads waiting", "N problems" and the
  time are never cut, and a tooltip says what a row cut or left out.
- The id of an issue stands right after its title, where 1.10.2 put it at the right end of the room of the title.
- On a board In order "N waiting for you" stands first on the line under the title, before the other marks and the
  labels, and the inbox starts that line with who reported the issue, then the marks, then the project and the
  labels. In 1.10.2 the labels stood before the marks there, and long labels could push the marks out of the row.

## 1.10.2, 2026-12-22

1.10.2 is a release of fixes alone. The GitHub sync says more of a relation between issues that failed: the report
of a sync run, `coduck gh sync status`, a plan and the file `STATUS` name the blocker or the parent that the failed
step was about, `diff` says which relations it could not compare yet, and a refusal names no status that GitHub
never gave. `coduck gh pr watch` counts a check that GitHub marked stale as failed. Two things of `coduck upgrade`
are mended: the question it asks the server's port, which something slow or strange on that port can no longer
hold up or end with a traceback, and the port it reads from a command line that writes it as `-p=PORT`. Nothing is
to be done after the upgrade: 1.10.1 and 1.10.2 read and write the same state and the same database of the sync.
No format changed: the state repository and its reviews are as they were, the database of the sync stays at its
format 1 with the same tables and columns, a sync config stays at format 1, and the JSON documents of `-j` keep
their format 1, with the keys that the points below name added.

**`coduck gh sync`, a relation between issues that failed:**

- The line of a failed step of a relation in the report of a sync run names the other issue of that relation after
  the sync attribute, by its local issue and its twin: the blocker of a `block`, `unblock`, `add-blocker` or
  `remove-blocker`, and the parent of a `link`, `unlink`, `add-child` or `remove-child`, as in `failed  block
  14-add-y  acme/work#43  blocked-by  12-fix-x  acme/work#41: GitHub refused: WORDS`. 1.10.1 printed `failed  STEP
  LOCAL  TWIN  ATTRIBUTE: WORDS` with no other issue, so a pattern that takes the colon right after `blocked-by` or
  `parent` now finds the two names between. With `-j` such a failure holds `other`, with `local` and `github`, one
  of them null where the sync config holds no pair of that issue.
- `coduck gh sync status` lists a failure of `blocked-by` once for each blocker that GitHub refused, with the local
  issue of that blocker and its twin after `blocked-by` and the time at which that blocker failed, and counts each:
  a pair with two refused blockers is `2 open items`. 1.10.1 listed the pair once, as `F  LOCAL  TWIN  blocked-by
  since TIME`. With `-j` each such open item also holds `blocker`, with `local` and `github`, and `answer`,
  GitHub's words. The file `STATUS` of the folder of open items has the same line for each blocker, `F LOCAL TWIN
  blocked-by BLOCKER BLOCKERTWIN`, from the first sync run after the upgrade, which writes that folder anew.
  `coduck gh sync list` and the report of a sync run count the pair once, as before.
- A plan and the report of a sync run name each refused blocker of an open item of `blocked-by`: a line for each
  under the count of the open items, as `status` lists it, where 1.10.1 printed one line for the pair. With `-j`
  that open item holds `blockers`, a list with `local` and `github` for each.
- The line of `status` that says how an `F` is settled names a failure of `blocked-by` now: `Take its cause away:
  the link of a twin that is a sub-issue of another issue is then tried again by itself, and a failure of
  blocked-by goes once its blocker is taken out of the local issue or GitHub takes it, which coduck gh sync retry
  ISSUE blocked-by has the next sync run ask again. For every other failure coduck gh sync retry ISSUE makes the
  next sync run try again.`
- A request that GitHub refused with 200 and an error in its answer, as it refuses a link, a blocker, an issue
  status and a GitHub Project, fails with `GitHub refused: WORDS`, where 1.10.1 wrote `GitHub answered 422: WORDS`,
  or 403 or 404, with a status that GitHub never gave: in the answer of such a failure, match `GitHub refused:` now.
  A look that GitHub refused so says `which refused: WORDS`, as in `coduck: gh cannot read OWNER/NAME on GitHub,
  which refused: WORDS`, where 1.10.1 said `which answered 422: WORDS`, and a check of `coduck gh sync new` and
  `setup` says `GitHub refused: WORDS` where it said `GitHub answered 422, WORDS`. A refusal that came with a
  status keeps `GitHub answered STATUS` before its words, and so does a refusal that the sync makes itself, with
  the status by which it judges it: an answer of 200 that does not hold what was sent, as a twin that is no
  sub-issue of its parent after the request that linked it, and a write that it never sends, as a milestone that
  the repository lacks. A failure that 1.10.1 kept keeps the words it was kept with until a sync run sends its step
  again. What the sync does with a refusal is as it was.

**`coduck gh sync`, other mends:**

- `coduck gh sync diff ISSUE` with no sync attribute ends with a line for the relations, `parent` and `blocked-by`,
  that a sync config syncs and that no sync run of it has read from GitHub for the pair yet, in the words that
  refuse `diff ISSUE parent` and `diff ISSUE blocked-by` there, as `the GitHub sync holds no parent and no
  blocked-by of both LOCAL and TWIN yet: ...`. 1.10.1 printed `no sync attribute differs` alone for such a pair,
  though it compared neither. With `-j` the document then holds `not_read`, as `["parent", "blocked-by"]`. It ends
  with 0, as before.
- A plan that holds a step of a relation between issues counts them in a line after the one that counts the issues
  it would create: `It would change 2 relations on GitHub and 1 relation locally.` So a plan whose only steps are
  links or blockers no longer reads as one that changes nothing.
- `coduck gh sync new -r OLD NAME FILE` hands NAME the update time at which OLD last read the comments of each twin,
  where NAME syncs the comments of the same local issue store, so a plan of NAME before its first sync run reads
  the comments of a twin only where they changed since a sync run of OLD read them. 1.10.1 read the comments of
  every twin at each such plan, one request for each. A sync config that takes the place of none still does so at
  each plan before its first sync run. A failure of a blocker that `new -r` hands over keeps the time at which it
  failed, where 1.10.1 gave it the time of the registration, and `status OLD` lists such a pair once, with no
  blocker.
- An issue status reaches a twin that was transferred to another repository since the look. GitHub gives an issue
  that is transferred a new node id and refuses a write by the one that the look read, so on GitHub the step of
  1.10.1 failed. The sync run now reads the address the twin left, which GitHub answers with the issue where it is
  now, and writes the issue status by the node id of that answer, one read more. Where the twin cannot be read at
  its new place, the step fails with the 301 of that read, and no failure is kept.
- Not mended: a twin that was transferred and that no look reads by its number still gets a second local issue. In
  a product sync that is the twin of a local issue in no sync set, as one in `inbox`, where the issue at its new
  address passes the filters; in a project sync the twin of a pair that left the project, where its item is
  restored after the transfer. Once a look reads the old address by its number, the sync reports the two local
  issues as a twin that is named twice, as in 1.10.1.

**`coduck gh pr watch`:**

- A check whose run GitHub marked stale counts as failed and is named among the failed checks, in `checks: N
  failed (NAMES)`, where 1.10.1 counted it as running. GitHub changes such a run no more: a new result comes only
  with a new run of the check. So the checks of its pull request are finished once nothing else runs, and a watch
  that waits for that ends. The state of a pull request with such a check is another one now, so a watch started
  with `-s` and a state that 1.10.1 printed for it prints at its first look.

**`coduck upgrade`:**

- Each question to the server's port, `GET /api/state` at 127.0.0.1, waits at most 2 seconds for the whole answer,
  where that limit held for each read alone, so something on the port that answers a byte at a time no longer
  holds the upgrade. An answer that is not whole by then, or that holds more than 65,536 bytes with its status line
  and its headers, counts as the answer of something that is no server of CoDuck's.
- An answer counts as one of CoDuck's server only where it is an answer of HTTP 1.0 or 1.1 with the status 200 and
  JSON as its body. One with another status counts as the answer of something that is no server of CoDuck's, also
  where its body names a release, and so does one whose JSON is nested too deep to read, which ended the upgrade of
  1.10.1 with a traceback of Python.
- The port of the service is read from its command line also where it is written as `-p=PORT`, as `coduck server
  run` reads it, beside `-p PORT` and `-pPORT`. 1.10.1 did not read that form: for a service that gave its port
  only so, it asked port 8090.

## 1.10.1, 2026-12-21

1.10.1 is a release of fixes, with one thing more that `coduck gh sync` can sync: what blocks an issue. A sync
config that names `blocked-by` among its `relations` keeps, between the issues it pairs, the issues that block a
local issue equal to those that block its twin. It is off unless a sync config names it, so every sync config
that exists syncs what it did. Small things of the GitHub sync are mended, in what `status`, `take` and `new` say
and send. And a command whose reader stops reading, as in `coduck issue list -a | head -1`, says nothing of it
and ends with the exit status it would have ended with. Nothing is to be done after the upgrade: 1.10.0 and
1.10.1 read and write the same state and the same database of the sync. Only a sync config that names
`blocked-by` is for 1.10.1 alone. 1.10.0 takes `children` as its one relation: its `coduck gh sync new` refuses
such a file, and its `run` and `plan` refuse a sync config that 1.10.1 registered with it, each in words that say
`must be a relation between issues that this version syncs, which is children`.

**`coduck gh sync`, what blocks an issue:**

- A sync config turns it on with `blocked-by` among `relations` under `[sync]`, as `relations = ["blocked-by"]`
  or `relations = ["children", "blocked-by"]`: each of the two relations is synced without the other, and the
  format of a sync config stays 1. The local side is a product or a project in CoDuck: with a folder of files
  `relations` is refused. It is no sync attribute, so `fields` and `excluded_fields` do not name it.
- To turn it on for a sync config that exists, register its file with `blocked-by` among `relations` under a new
  name in its place, `coduck gh sync new -r OLD NAME FILE`. The first sync run of NAME merges what blocks each
  pair for the first time: it gives each side the blockers that either holds, and removes none. Where OLD synced
  `blocked-by` too, NAME goes on from the sync base and the failures that OLD kept for each pair, so that a
  blocker which one side removed while OLD synced it is removed on the other and does not come back.
- What is synced is, for each pair, the set of issues that block it, among the issues that the sync config pairs:
  the sync attribute `blocked-by` of the pair. Locally it is the field `blocked-by` of the local issue, which you
  change as before, with `coduck issue add ISSUE blocked-by OTHER` and `coduck issue remove ISSUE blocked-by
  OTHER`, and on GitHub the issues that block the twin. The set is merged by its members, as the labels of an
  issue are: a blocker that is added on one side is added on the other, one that is removed is removed there, and
  a blocker that each side added since the last sync run stays on both. Nothing of it is a conflict, so `coduck
  gh sync take` does not take `blocked-by`.
- A blocker that is no pair of the sync config is never removed, on either side, and gets no counterpart. A local
  issue that the sync config does not pair, as one in the inbox or one of another product, stays in the field
  `blocked-by` and gets no twin for it, and an issue on GitHub that is the twin of no pair, as one of another
  repository, goes on blocking the twin and gets no local issue. A relation never brings an issue into a sync
  set. In a project sync the pairs are the issues on the board. A blocker that is no pair for a while, as one
  that lost the label of a filter, is kept in the sync base, and nothing is merged for it meanwhile: once it is a
  pair again, what a side changed meanwhile is carried.
- A plan, a report and the sync log name four new steps, each of one blocker and with the sync attribute
  `blocked-by`: `block` and `unblock` write GitHub, and `add-blocker` and `remove-blocker` write the local issue.
  `coduck gh sync plan` prints them as `block on GitHub by BLOCKER`, `unblock on GitHub from BLOCKER`, `block
  locally by BLOCKER` and `unblock locally from BLOCKER`, each before the local issue and its twin. They stand
  after the steps of a parent and before the comments. A report lists a `block` and an `unblock` that were sent
  under `pushed` and the two local steps under `pulled`. A local issue and its blocker that both get their twin
  in one sync run are carried in its next round, which `run -y` and `watch` make; `run` at a terminal makes one
  round, and the next sync run carries them.
- `coduck gh sync diff ISSUE blocked-by` prints the issues that block the local issue now, those that blocked its
  twin when the sync last read it, each among the issues that the sync config pairs, and the sync base. `diff`
  and `retry` take `blocked-by` as ATTRIBUTE, and `take` does not. Where a sync config syncs a relation and no
  sync run of it has read it from GitHub for the pair yet, as right after `coduck gh sync new`, `diff ISSUE
  blocked-by` and `diff ISSUE parent` are refused in words that name that sync config and say that a sync run of
  it reads it. For `parent`, 1.10.0 said there that no sync config syncs it.
- What GitHub refuses is a failure of `blocked-by` of that pair, an open item `F` with GitHub's words, and it is
  the failure of one blocker: the other blockers of the pair are synced as ever. GitHub was seen to refuse a
  cycle of two issues, a blocker of an issue that the blocker is itself blocked by, in the words `this dependency
  would create a cycle where the target is already blocked by the source`, and to take a blocker that closes a
  longer cycle. CoDuck lets both stand among your issues. The failure stays while the local issue is blocked by
  that blocker and the twin is not, and no sync run sends that blocker again meanwhile. It goes once you take
  that blocker out of the local issue, once the twin is blocked by it on GitHub, or once you say `coduck gh sync
  retry ISSUE blocked-by`, which tries every refused blocker of the pair again. Another change on GitHub does not
  end it, as where a colleague takes away the blocker that made the cycle: say `retry` then. Two blockers of one
  pair that GitHub refuses are two failures and one open item.
- GitHub refuses a blocker that the issue has already, and answers the removal of one that it does not have as
  done. So a `block` whose answer was lost is sent again, and the refusal that follows is the step done, listed
  under `pushed`. Where a colleague added that very blocker between the look and the step, the step is done too
  and is in no list of the report: `coduck gh sync log` says `the twin was blocked by BLOCKER already, so nothing
  was sent`.
- A look of a sync config that syncs `blocked-by` asks GitHub at every look, also while nothing changed, for the
  issues that block each twin of its pairs, since adding and removing a blocker move no update time there. Where
  the sync config syncs the children too, that is the request which asks for the parent of each twin, so it sends
  no request more than in 1.10.0; where it does not, it is one request of that kind for every hundred pairs. The
  request names the first fifty issues that block each twin, and a twin that more issues block is asked about by
  itself, a hundred blockers in a request. Tried on GitHub by itself, the request counted one point for a hundred
  issues with their parents beside it. GitHub was also seen to answer the list of the issues of a repository
  anew, and not as not modified, after a blocker changed, so a look after such a change costs one request for
  that list. A sync config that names no relation sends none of this. Sync runs that sync `blocked-by` were tried
  against a repository on GitHub for a product sync; a project sync that syncs it, and the request for a twin
  with more than fifty blockers, ran against a stand-in for GitHub alone. `coduck docs sync` says all of it under
  "What blocks an issue".
- `coduck gh sync setup` names `blocked-by` beside `children` where it asks `Which relations between issues are
  synced?`. Two refusals of a sync config changed their words: `relations` for a folder of files is refused with
  `which name their children and what blocks them`, and a word that is no relation with `which is children or
  blocked-by`.

**`coduck gh sync`, every sync config:**

- `coduck gh sync status` says both ways in which a failure goes, in the line that says how an `F` is settled:
  `Take its cause away: the link of a twin that is a sub-issue of another issue is then tried again by itself,
  and for every other failure coduck gh sync retry ISSUE makes the next sync run try again.` 1.10.0 named `retry`
  for every failure.
- `coduck gh sync take` for a sync attribute of which the last sync run left a failure and no conflict is refused
  as before, with 1, now in words that name the failure and what settles it: `the pair of ISSUE holds a failure
  of its ATTRIBUTE, which take does not settle: take its cause away, and coduck gh sync retry ISSUE makes the
  next sync run try again where it does not by itself`. 1.10.0 said `there is no open item to settle`, while
  `status` lists that failure among the open items.
- The file `STATUS` of the folder of open items holds no line for a step that sent nothing: a step of the board
  of a project synced with a parent issue, of `parent` or of `blocked-by` that found the twin as it was to leave
  it. 1.10.0 marked such a step of the board or of `parent` with `>`, as a write to GitHub, while the report
  listed it nowhere.
- `coduck gh sync new` sends each read of its checks once: the login, the repository, the parent issue or the
  GitHub Project. The plan of a first sync run that it prints takes what the checks read, and reads its lists
  anew. 1.10.0 sent each of these requests twice. One read still comes twice: with `-r OLD` after a sync run of
  OLD, for a project synced with a parent issue, the plan sends the read of the parent issue that every look
  sends, which GitHub answers as not modified.
- `coduck docs sync` and `coduck docs reference` say what a check on GitHub showed of an issue that is
  transferred to another repository: it gets a new node id, where the two pages said that it keeps the one it
  had. So a twin that was transferred is followed only where a look reads its old address by its number. One that
  no look reads so, as the twin of a local issue in no sync set, gets a second local issue, and the sync reports
  the two as a twin that is named twice once a look does read the old address. Nothing of the sync changed with
  it. The guide also says that a pair made by hand leaves a conflict for each sync attribute in which the two
  differ, each settled with `coduck gh sync take`.

**The command line:**

- A command whose reader stops reading says nothing of it and goes on: `head` after its lines, as in `coduck
  issue list -a | head -1`, a `grep -q` that found its line, a pager that is quit. The command drops what nobody
  reads, does everything it would have done, and ends with the exit status it would have ended with, 0 for a
  command that succeeds. 1.10.0 printed `coduck: [Errno 32] Broken pipe`, or Python's `Exception ignored` with
  `BrokenPipeError`. So the exit status says what the command did, never who read it: `coduck state problems |
  head -1` ends with 1 where it found a problem, and `coduck upgrade` takes every step. The same holds for
  standard error whose reader went. `coduck watch` still ends with 0 and `coduck gh sync watch` with 1 once
  nobody reads their lines.
- A question that nobody can read counts as answered with no. Where the reader of the output on which a command
  asks went before the question, as after `head -1` took its line of a long plan in `coduck gh sync run NAME |
  head -1` at a terminal, the command waits for no answer. `coduck gh sync run` writes nothing and ends with 3,
  as after a no; with `-j` it asks on standard error, so there the reader of standard error counts. `coduck gh
  sync setup` registers nothing, writes nothing and ends with 0, as after a no to its last question, at whichever
  question the reader went. A reader that goes while a question waits is not looked for: the command waits for
  its answer, as before.

**`coduck gh pr`:**

- `coduck gh pr watch` and `coduck gh pr checkout` no longer end with a traceback of Python on JSON of gh that is
  nested too deep to read. A look of the watch fails on it as on an answer that is no JSON, with 2, at once
  without `-s` and with `-s` after five looks in a row, and the checkout says that `gh pr view` printed no JSON
  object.
- A look of `coduck gh pr watch` also fails, with 2 and in words that name the entry, on a review that names no
  state, and on a check that names no status, no conclusion and no state; a field that is null counts as missing.
  Before, such a review was left out, and such a check counted as running at every look.

## 1.10.0, 2026-12-21

`coduck gh sync` can now sync the children of an issue with the sub-issues of its twin. A sync config that names
`relations = ["children"]` under `[sync]` keeps, between the issues it pairs, a local issue a child of another
exactly where its twin is a sub-issue of the twin of the other. It is off unless a sync config names it, so every
sync config that exists syncs what it did and sends the requests it sent. Two things show for every sync config:
`coduck gh sync setup` asks one more question where you make a choice of what is synced, and the report of
`coduck gh sync run -j` holds one more key, `local_parents`. Nothing is to be done after the upgrade: 1.9.1 and
1.10.0 read and write the same state and the same database of the sync. Only a sync config that names
`relations` is for 1.10.0 alone, since 1.9.1 refuses a key that it does not know.

**`coduck gh sync`, the children of an issue:**

- A sync config turns it on with `relations = ["children"]` under `[sync]`. `children` is the one relation that
  this version takes, and the format of a sync config stays 1. The local side is a product or a project in
  CoDuck: with a folder of files `relations` is refused, since nothing says which file is a part of which. It is
  no sync attribute, so `fields` and `excluded_fields` do not name it.
- To turn it on for a sync config that exists, register its file with `relations` under a new name in its place,
  `coduck gh sync new -r OLD NAME FILE`. The first sync run of NAME merges each relation for the first time, and
  takes none away. Where both sides say the same, that is the sync base. A relation that only one side holds is
  made on the other: the twin of a local child is linked under the twin of its parent, and the local issue of a
  sub-issue is added to the children of the local issue of its parent. Two different parents are a conflict.
  Where OLD synced the children too, NAME goes on from the sync base and the failures that OLD kept for each
  pair, so that a relation which one side removed while OLD synced it is removed on the other and does not come
  back.
- What is synced is, for each pair, which issue it is a part of: the sync attribute `parent` of the pair of the
  child. Locally the parent is the issue whose `children` name the local issue, among the local issues that the
  sync config pairs. On GitHub it is the issue that the twin is a sub-issue of, where that issue is the twin of a
  pair. A child that is added on one side is added on the other, one that is removed is removed, and one that is
  moved from one parent to another, both of them pairs, is moved. Change the children as before, with `coduck
  issue add PARENT children CHILD` and `coduck issue remove PARENT children CHILD`.
- A relation that both sides changed, to two different parents, is a conflict, which waits as an open item of
  `parent`. `coduck gh sync diff ISSUE parent` prints the local parent, the parent on GitHub and the sync base,
  and `coduck gh sync take ISSUE parent local`, or `github`, settles it: the next sync run moves the twin under
  the twin of the local parent, or the local issue under the local issue of the parent on GitHub. `diff`, `take`
  and `retry` take `parent` as ATTRIBUTE.
- A plan and the sync log hold four new steps, each with the sync attribute `parent`: `unlink` and `link` write
  GitHub, and `remove-child` and `add-child` write the local issue. `coduck gh sync plan` prints them as `unlink
  from PARENT`, `link under PARENT`, `take out of the children of PARENT` and `add to the children of PARENT`,
  each before the local issue and its twin. They stand after the creates, after the writes of every pair and
  after the steps of a project. A move is two steps, and a sync run that stopped between them is carried on by
  the next one. A report lists a link and an unlink that were sent under `pushed` and the two local steps under
  `pulled`. A local issue and its child that both get their twin in one sync run are linked in its next round,
  which `run -y` and `watch` make; `run` at a terminal makes one round, and the next sync run links them.
- Not synced is a relation whose other end is no pair of the sync config. A relation never brings an issue into
  a sync set: a child of a local issue that the sync config does not pair stays a child locally, a twin that is
  a sub-issue of an issue which is the twin of no pair stays where it is, and neither issue gets a counterpart
  for it. In a project sync the pairs are the issues on the board, so a child of a board issue that does not
  stand on the board itself is not reached. The order of the children is not synced either: a child that arrives
  is added at the end.
- GitHub gives an issue one parent, and an issue in CoDuck can be a child of several. The sync merges the
  relation with one of the local parents: the one whose twin is the parent on GitHub, or else the one that the
  sync base holds, or else the first by the order of names. The others stay as they are, on the local side
  alone, and every report names them, so that nobody takes them for synced: in a line `parent left local  CHILD
  TWIN  PARENT`, and with `-j` in the new key `local_parents`, which stands after `left` and holds `local`,
  `github` and `parent` for each. They are no open item and no failure, and change no exit status. Once a
  colleague unlinks the twin on GitHub, the local issue leaves the children of the parent that was merged, and
  the next round links the twin under the twin of a local parent that is left: where the issue is to have no
  parent, take it out of those children too.
- An issue is never taken from another parent, and no request asks GitHub to replace a parent. Before it links
  or unlinks a twin, the sync run asks GitHub which parent the twin has now. A link is sent only for a twin that
  has none. A twin that is a sub-issue of another issue, as one outside the pairs, stays there, and the link is
  a failure of `parent` of that pair, in words that name that issue: `its twin is a sub-issue of OTHER on
  GitHub, which gives an issue one parent, and the GitHub sync never takes an issue from another parent: unlink
  it from OTHER there, or take CHILD out of the children of PARENT`.
- That failure stays only while the twin has that parent and the local issue that local parent, and `coduck gh
  sync status` lists it meanwhile. Once the twin is freed, the next sync run links it, with no `coduck gh sync
  retry`, and once the local relation is removed nothing is left to link. The failure also goes once the issue
  that the twin is under is the twin of a pair, as one that came into the sync sets: the two sides then hold
  different parents, a conflict that `take` settles, or, where the sync base of the pair holds that parent, the
  next sync run moves the twin to the parent that you gave the local issue.
- An unlink is sent only for a twin that is under the parent which the look read it under. One that finds the
  twin with no parent, as after a colleague unlinked it, sends nothing and is in no list of the report, and a
  move then goes on with its link. One that finds the twin under another issue sends nothing and fails, with no
  failure kept, and the next sync run merges the relation anew. What GitHub itself refuses is a failure with
  GitHub's words, which stays until the local relation changes or you say `coduck gh sync retry ISSUE parent`: a
  link that would close a loop, and what its documentation names as limits, a hundred sub-issues of one issue
  and eight levels.
- A plan holds no link that its look knows GitHub will not take. Where the look read the twin as a sub-issue of
  an issue outside the pairs, `coduck gh sync plan` names the pair among the open items that a sync run would
  leave, as the failure that a sync run would make: a line `F CHILD TWIN parent`, with the words of the failure
  after it, and with `-j` those words as `answer` of that open item, the one kind of open item of a plan that
  holds this key. A sync run records the failure and sends no request for the link.
- In a project synced with a parent issue, an issue on the board stays a direct sub-issue of the parent issue,
  whatever it is a child of locally. Its twin is not linked under the twin of another board issue, and the local
  relation stays local and is named in `local_parents`, as no failure and no open item, also where the two sides
  hold different parents. That holds for every sync config of the state repository, as a product sync that syncs
  the children beside the project. A twin that a colleague moved on GitHub from the parent issue under the twin
  of another board issue leaves the board, and its local issue becomes a child of that issue; it is then outside
  the sync sets of that project sync, which syncs its pair no more until it stands on the board again. With a
  GitHub Project nothing is special: the children are synced between the issues on the board.
- A look of a sync config that syncs the children sends one request more for every hundred pairs, at every look,
  also while nothing changed on GitHub. Linking and unlinking move no update time there, so no list of a look
  shows a changed relation, and the look asks for the parent of each twin of its pairs, by their ids. The
  request counts against GitHub's limit of requests in an hour; tried on GitHub by itself, it counted one point
  for a hundred issues. A sync config that names no relation sends none. The sync takes its own link or unlink
  as made, whatever GitHub answers: in the sync run that made it, and for 15 seconds in every later look.
  `coduck docs sync` says all of it under "The children of an issue".

**`coduck gh sync`, every sync config:**

- `coduck gh sync setup` asks one more question, `Which relations between issues are synced?`, after the sync
  attributes that are synced and those that are left out. It asks only where you answer `What is synced?` with a
  choice, and only for issues in CoDuck: `children` turns the sync of the children on, and the return key leaves
  it off, as the default of `What is synced?` does.
- The report of `coduck gh sync run -j` holds one more key, `local_parents`, after `left`: a list, which is
  empty for a sync config that names no relation. The document of `coduck gh sync plan -j` keeps its keys.

## 1.9.1, 2026-12-20

1.9.1 is a release of fixes. It mends what 1.9.0 left in the project sync with a parent issue, and it makes a
look of `coduck gh sync` cheaper: the sync now keeps for an hour which logins GitHub can assign and which
milestones a repository has. No command changed, and nothing is to be done after the upgrade. 1.9.0 and 1.9.1
read and write the same state and the same database of the sync.

**`coduck gh sync`, a project synced with a parent issue:**

- An issue whose twin was freed from another parent is linked by the next sync run, with no `coduck gh sync
  retry`. Where the twin of an issue on the board is a sub-issue of another issue, the step that links it fails,
  and the section of 1.9.0 below says that the failure stays until someone unlinks the twin on GitHub. That was
  not so in 1.9.0: after the unlink the failure stayed until `coduck gh sync retry ISSUE`. The failure now keeps
  the parent that the twin had, and stays only while the twin has that parent. A twin that has no parent any more
  is linked, and one that was moved under a third issue fails anew, in the words for that issue. The sync learns
  it from the read of the twin that every look makes anyway, so a look sends no request more than before. A
  failure that 1.9.0 kept is tried again once, at the first sync run of 1.9.1: a twin that was unlinked from the
  other parent since is linked, and one that still has a parent fails anew, from then on as a failure that names
  that parent.
- A step that had nothing to write is no longer reported as written. An unlink whose twin is no sub-issue of the
  parent issue any more, and a link whose twin is one already, send nothing, and 1.9.0 listed them under `pushed`
  all the same. They are now in no list of the report of `coduck gh sync run`, in its lines and with `-j` alike,
  and `coduck gh sync log` says what the step found, as `the twin was no sub-issue of the parent issue any more
  but one of acme/work#131, so nothing was sent`. A step that may have written is always reported: one whose link
  or unlink got no answer from GitHub, in this sync run or in one that stopped, is listed under `pushed` also
  where the next try finds the twin as the step was to leave it, since GitHub may have taken its first request.
- `left its sync sets` is printed once, and the sync log holds one such step, for an issue outside the local sync
  set, as one in `inbox`, whose twin was unlinked on GitHub. 1.9.0 printed the line before the step that takes
  the issue off the board and again after it.

**`coduck gh sync`, every sync config:**

- The sync keeps for an hour what GitHub can take of assignees and milestones: that a login can be assigned in a
  repository, and the milestones of a repository. Until now every look of a sync config that syncs assignees or
  the milestone asked GitHub about each login that its local issues hold, and read the milestones where one of
  them holds a milestone, and each of these requests counts against GitHub's limit of requests in an hour. A look
  within an hour of the answer now sends none of them, so a look with nothing changed, as each poll of `coduck gh
  sync watch`, asks nothing of this kind. What GitHub cannot take is not kept: every look asks again about a
  login that cannot be assigned, and reads the milestones again where a local issue holds one that the kept list
  lacks, so both are sent by the next sync run once GitHub can take them, as before. A sync run sends nothing by
  a kept answer: where its plan sends an assignee or a milestone, it asks GitHub again first and plans by what
  GitHub says now. `coduck gh sync plan` does not ask again: within the hour its plan can show a write of a login
  that lost its access, or of a milestone that was deleted, which the sync run then does not make. `plan` now
  keeps these answers in the database of the sync, and writes nothing else; `coduck gh sync new` and `setup`
  always ask, for the plan they show, and keep what they get. `coduck docs sync` says all of it under "Assignees
  and milestone", in "What these questions cost".
- `coduck gh sync setup` sends each request of its checks once before its last question. Its questions, the
  checks of `coduck gh sync new` that it runs and the plan of a first sync run each read the login, the
  repository, the parent issue or the GitHub Project, and the issue statuses of a repository, and 1.9.0 sent each
  of these requests two or three times. After the yes the checks ask GitHub once more, each thing once, since
  they are there to find what changed while you read and answered. An answer that `setup` does not take because
  of what it read on GitHub, as a GitHub Project that the login may not change, is read anew when it is typed
  again, as before. The checks of `coduck gh sync new` send each of their requests once too, as the one for the
  issue statuses of a repository, which the read of a parent issue asks for as well; the plan that `new` prints
  once the sync config is registered asks again for the login and for the repository, the GitHub Project or the
  parent issue, as before.
- An interrupt of `coduck gh sync watch`, or of any other command of the GitHub sync, that arrives as a
  transaction of the sync's database ends prints nothing on standard error. In 1.9.0 Python could then print a
  message that starts with `Exception ignored in: <generator object Told.transaction`. What the database keeps
  did not change: the transaction that was cut off is undone, and the next sync run finishes a step that was left
  open, as before.
- A row that the sync keeps in its database as JSON, and that holds another form than this version writes, as a
  later version may write it, is read as nothing kept, and the next sync run keeps it anew: for a parent issue the
  list of its sub-issues as last named, the links of the last seconds and the parents of the twins, and for every
  sync config the answers of GitHub about assignees and milestones. In 1.9.0 such a row of a parent issue ended
  the sync run with an error of Python. A link that the database holds with a time ahead of the clock, as one
  kept before the clock of the machine was set back, is no longer taken as made.

**The state repository:**

- A read that is made while a write is taken in that the remote holds as well, as `coduck state problems` or a
  request of the page, no longer names the ref of that write, for that moment, as one that was rewritten by hand at
  the remote. The refs of such a step are now moved in the order in which a read lists them.

## 1.9.0, 2026-12-20

A project sync, a sync config of `coduck gh sync` that is rooted in a project, can now name a parent issue on
GitHub in the place of a GitHub Project: an issue with sub-issues, often called an epic. The board of the project
is then the list of the direct sub-issues of that issue, and the project itself is synced with the issue: its
title, its brief and whether it is open. A project has a new field, `twin`, which names what it is synced with,
and one new command, `coduck project unset`. Beside that, a look of a product sync asks GitHub about fewer
issues, and the state folder can be named in a config file or by an environment variable, with the new command
`coduck state folder`. Nothing is to be done after the upgrade, but where two sync configs sync one project,
which the last point on every project sync below is about: 1.8.3 and 1.9.0 read and write the same state, and a
project that holds a `twin` is read by 1.8.3 as before, with the field among its other fields.

**A project has a `twin`:**

- The header of a project can hold `twin`, one value: what the project is kept equal to on GitHub. That is an
  issue, as `OWNER/NAME#N`, or a GitHub Project, as `orgs/NAME/projects/N` or `users/NAME/projects/N`. A project
  whose `twin` has another form cannot be read, as an issue whose twin cannot.
- `coduck project set PROJECT twin VALUE` sets it and prints `twin of project NAME: VALUE`, and the new command
  `coduck project unset PROJECT twin` empties it and prints `twin of project NAME: none`. `coduck project show`
  prints a line `twin: VALUE` where the project has one, and with `-j` the project holds `twin` there; a project
  without one is shown as before.

**`coduck gh sync`, a project synced with a parent issue:**

- A sync config names the parent issue under `[project.github]`, as `parent = "OWNER/NAME#N"`, in the place of
  `project`: it holds exactly one of the two. With `parent`, `create_in` can be left out, and a new twin is then
  made in the repository of the parent issue. The local side is a project in CoDuck: `parent` with
  `[project.files]` is refused. The sync config names an issue that exists; the sync creates no parent issue.
  `coduck gh sync setup` takes a parent issue where it asks what to sync with on GitHub, as `OWNER/NAME#N` or as
  the address of its page, into a project that exists or into a new one, which it makes with the title and the
  text of the issue.
- The board is the sub-issues: a new sub-issue arrives on the board, an issue put onto the board has its twin
  linked under the parent issue, and one that leaves on one side leaves on the other. Only direct sub-issues
  count. The filters of the sync config apply to the sub-issues: an issue on the board gets its twin once the
  local filter passes it, so by default not while it is in `inbox` or `proposed`, the state that `coduck issue new
  -i PROJECT` gives it; `coduck issue set ISSUE state todo` takes it on.
- An issue is never taken from another parent. GitHub gives an issue one parent: where the twin of an issue on the
  board is a sub-issue of another issue, it stays there, and the step is a failure that `coduck gh sync status`
  names, until someone unlinks it on GitHub or takes the issue off the board. Before it unlinks a twin the sync
  asks for its parent as well, and unlinks only a sub-issue of the parent issue of its sync config.
- The project and the parent issue are a pair. Its title, its brief and its state, open or closed, are merged with
  the title, the text and the state of the issue as the sync attributes of every pair are, with conflicts that
  `coduck gh sync take` settles. `plan`, `run`, `status` and `log` name the pair `project:` and the name of the
  project, as `project:4-the-split-view`, and `diff`, `take` and `retry` take that, or `project:4`, where they
  take ISSUE. Labels, assignees, milestone and comments of the parent issue are not synced. The parent issue is
  taken by the project: no other sync config of the state repository gives it a local issue, also not a product
  sync of its repository.
- A look costs two requests while nothing changes on GitHub, after the one for the login: the parent issue and the
  list of its sub-issues, each answered as not modified, which counts for nothing against the limit of requests.
  A parent issue with a hundred sub-issues, the most GitHub takes, has that list read anew at every look.
  `coduck docs sync` says all of it under "A project synced with a parent issue".

**`coduck gh sync`, every project sync:**

- A project sync for a project in CoDuck now writes what its sync config names on GitHub, the GitHub Project or
  the parent issue, into the `twin` of its project. A sync config that is registered already does so at its next
  sync run: its plan holds one more step, `pair the project  project:NAME  GITHUB`, and nothing else changes for
  it. That step writes the project, so `coduck gh sync run NAME` asks before it, or wants `-y`; `coduck gh sync
  watch` writes it without asking.
- A pair that was in the project on both sides is now kept equal also where the filters leave it out of the sync
  sets. A twin that a colleague takes out of the GitHub Project, or unlinks from the parent issue, takes its issue
  off the board also where that issue is in `inbox` or `proposed`, which the default filter does not pass, as
  every issue is that arrived from GitHub and that nobody took on; and an issue that you take off the board has
  its twin taken out also where the GitHub filter does not pass that twin. Before, such a pair stayed as it was.
  Nothing is taken on that way: an issue that the sync never had in the project is not put in.
- A project whose `twin` names something else than the sync config is refused by `coduck gh sync new`, `setup`,
  `plan`, `run` and `watch`, in words that name the project and both names: a project has one counterpart on
  GitHub. Empty the field with `coduck project unset PROJECT twin`, so that the sync run writes it, or retire the
  sync config that is not to sync the project; where a sync config is registered for what the `twin` names, the
  refusal ends with the command that retires it.
- Two sync configs of one project, each with a GitHub Project of its own, which 1.8.3 registered: the first of
  them to make a sync run under 1.9.0 writes its GitHub Project into the `twin` of the project, and the other is
  refused from then on. Say which one stays before either makes a sync run: `coduck project set PROJECT twin VALUE`
  with what that one names, and `coduck gh sync retire NAME` for the other.

**`coduck gh sync`, a product sync:**

- A look of a product sync whose filters narrow its list asks GitHub only about the issues that its sync can act
  on: the twins of its pairs, and the issues that passed the filters when the sync last read them and that wait
  for their local issue. Until now such a look asked when every issue last changed that the sync had ever read of
  the repository, a hundred of them in one request. So beside a database that holds a whole repository, as where
  another sync config with no filter read it, a look no longer asks about every issue of it: what it asks about
  follows the sync set and the pairs. A sync config that names `since` still asks about the issues that the sync
  read with an update time before that day, since its lists start at that day and lack them. The plan of a look
  is the one it was, and nothing is to be done.

**The state folder:**

- The state folder, which holds every state repository of the machine, can now be named by an environment
  variable of CoDuck's own and in a config file. Every command, the server and `deploy/backup.sh` find it in this
  order: the folder that `CODUCK_STATE_HOME` names, for one process and those it starts, as a scratch run; else
  the key `folder` of the table `[state]` in CoDuck's config file, `$XDG_CONFIG_HOME/coduck/config.toml`, else
  `~/.config/coduck/config.toml`, for every process of the user, the service among them; else
  `$XDG_STATE_HOME/coduck`, else `~/.local/state/coduck`, as before. Both name an absolute path, the key also
  with a `~` at its start for the home folder, and anything else is refused. The new command `coduck state
  folder` prints the folder, and with `-j` also what put it there: `env`, `config` or `default`. Where the config
  file names the folder, `XDG_STATE_HOME` moves it no more, so a scratch run that must not touch the real state
  sets `CODUCK_STATE_HOME`. To move a state folder that exists, stop the server, move the folder, set the key and
  start the server again, and take `deploy/backup.sh` of this version, since an older copy looks in the default
  folder alone. Nothing changes for who sets neither: the state folder is where it was.

## 1.8.3, 2026-12-18

1.8.3 does for a project sync, a sync config of `coduck gh sync` that is rooted in a project, what 1.8.2 did for a
product sync: a look asks GitHub only for the items of the GitHub Project that the filters of its sync config can
select, so that what a look costs follows the sync set and not the size of the GitHub Project. No command changed,
and 1.8.2 and 1.8.3 read and write the same state.

**`coduck gh sync`**:

- A project sync reads from GitHub the items of its GitHub Project that its filters can select, at every look, the
  first and every later one. Until now a look read the whole list of the items, a hundred at a request, and at
  its first look every issue of it: on a GitHub Project of 7,575 items, about 7,600 requests at the first look and
  76 at every later one, for a sync config that selects 131 of them by a label. A look now sends the GitHub filter
  and the filter of both sides to GitHub with the request for the list, as far as that list takes them: labels, a
  milestone, assignees, and open or closed issues where every state that the GitHub filter names is one of an open
  issue, or every one is one of a closed issue. It then reads by its number only the issues of that list that
  changed. So a first look reads one issue for each item that the filters can select, and a look after which
  nothing changed reads no issue, whatever the GitHub Project holds. The sync applies the filters itself to what
  comes back, as before, and `plan`, `run`, `new` and `watch` print what they printed. `coduck docs sync` says
  under "What a look costs" what is sent for each filter.
- An issue that the sync knows and that the list holds no more, as a twin that lost the label a filter asks for,
  is asked about itself, a hundred of them in one request: whether it changed, and whether it is an item of the
  GitHub Project still. So such a twin is read once more and stays in the project, and one that a colleague took
  out of the GitHub Project is known as taken out.
- Not sent are an author and the states of `[sync.filters]`, the filter of both sides, and neither is a label or
  a milestone whose name holds a double quote or a comma. A sync config whose filters name nothing that is sent,
  as one with no filter or with an author alone, still reads the whole list of the items at every look, and at
  its first look every issue of it. On a large GitHub Project, give it a filter that GitHub can take.

## 1.8.2, 2026-12-18

1.8.2 mends two things in the GitHub sync: a product sync of a repository with many issues and pull requests no
longer fails, and it asks GitHub only for the issues that the filters of its sync config can pass, so that what a
look costs follows the sync set and not the size of the repository. No command changed, and 1.8.1 and 1.8.2 read
and write the same state.

**`coduck gh sync`**:

- A product sync of a large repository failed at its first look. `coduck gh sync plan` and `run` printed `gh cannot
  read OWNER/NAME on GitHub, which answered 422: Pagination with the page parameter is not supported for large
  datasets, please use cursor based pagination (after/before)`, and `setup` failed with the same answer of GitHub
  where it counts the issues of such a repository. The sync asked for the pages of a list by their number, which
  GitHub refuses deep into a long list of issues. It now asks for each page after the first at the address that
  GitHub's answer before it names as the next one, in every list it reads, and such a sync goes through.
- A product sync reads from GitHub what its filters can pass, at every look, the first and every later one. Until
  now a look read every issue and every pull request of the repository and applied the filters afterwards: 265
  requests on a repository of 26,000, for a sync config that selects ten issues by a label, made again by every
  `coduck gh sync plan` until a sync run had ended. A look now sends the GitHub filter and the filter of both sides
  to GitHub as far as its list of issues takes them: labels, a milestone, an assignee, an author, open or closed
  issues, and the day `since`. The sync applies the filters itself to what comes back, as before, and `plan`,
  `run`, `new` and `watch` print what they printed. `coduck docs sync` says under "What a look of a product sync
  costs" what is sent for each filter.
- A twin that loses the label a filter asks for, or is closed under a filter on open issues, is seen all the same:
  such a look also asks GitHub when the issues it knows last changed, a hundred of them in one request, and reads
  each one that changed, was deleted or was transferred.
- A sync config whose filters give GitHub nothing to select by, as one with no filter, with a local filter alone
  or with a filter on `projects`, still reads the whole repository at its first look, a hundred issues and pull
  requests at a request, and what changed since at each later one. On a large repository, give it a filter that
  GitHub can take.
- With `coduck gh sync new -r OLD NAME FILE`, NAME goes on from the time up to which OLD had read GitHub where
  its filters ask GitHub for the same issues as those of OLD. Where they ask for others, its first look reads all
  that they can pass, so that an issue which OLD never listed arrives.
- `coduck gh sync setup` shows a repository as fast whatever its size. The number of its issues comes from one
  search, and it prints the labels of the repository by their names, the first ten and how many more there are,
  as `Labels: bug, docs, search.`, where it printed the labels that the issues carry with the number of issues of
  each, as `Labels in use: bug (31), docs (12).`. The numbers after the questions of the filters, as `2 of the 143
  issues of acme/work are in the sync set`, come from asking GitHub for what the filters so far can pass.

## 1.8.1, 2026-12-18

1.8.0 was never published, so 1.8.1 is the first release with the GitHub sync and with comments in format 3. The
section of 1.8.0 below says what came with them and holds for 1.8.1 as it is written, and `coduck changes -s 1.7.2`
prints both sections. Beside that, 1.8.1 mends one thing: a machine that upgrades after another machine on the
remote of its state repository did meets no refusal. No command changed, and 1.8.0 and 1.8.1 read and write the same
state.

**`coduck state migrate`**, which `coduck upgrade` runs:

- Where the state repository has a remote, the migration fetches it and first takes in what the remote holds
  further than this machine, as the server does: `main`, a review, a ref of comments or the pins that the remote
  holds at a commit which comes after the one here. It pushes nothing. On a machine that upgrades after another
  machine of its remote did, the remote holds each ref of comments one commit further, in format 3 already, and the
  migration prints `took 83 refs of comments in from the remote of the state repository` and then `every review and
  every ref of comments of the state repository is in the format this version reads`. `coduck upgrade` goes on and
  starts the server. The migration of 1.8.0 refused each of those refs there, as `REF here is not what the remote
  holds`, and the upgrade left the server stopped.
- The line of what was taken in names `main` and the reviews too where the remote moved them, as `took main, 1
  review and 83 refs of comments in from the remote of the state repository`. It is left out where nothing was taken
  in, as on the first machine that upgrades and on a machine without a remote. What is still in an older format
  after the taking in, as the comments of an issue that the remote does not hold, is rewritten as before, with its
  line `brought 2 refs of comments to format 3 in the state repository`.
- Refused still, with nothing rewritten, is a ref that the migration would rewrite and that differs from the remote
  after the taking in. Its line now says how the two stand: `REF here holds commits that the remote lacks; start the
  server of the version that wrote them, so that it pushes them, or mend it by hand, then run coduck state migrate
  again`; `REF here and at the remote each hold commits that the other lacks; mend it by hand, then run coduck state
  migrate again`; or, for a ref that a hand moved back here, `REF at the remote holds commits that this state
  repository lacks, and they could not be taken in; mend it by hand, then run coduck state migrate again`.

## 1.8.0, 2026-12-18

`coduck gh sync` keeps a set of local issues, those of a product or of a project in CoDuck or those in a folder of
Markdown files, equal to a set of issues on GitHub, those of a repository or of a GitHub Project, in both directions.
It compares the names of labels and the logins of assignees without regard to case, as GitHub does: a local label
`Kind-Docs` and a label `kind-docs` on GitHub are the same label, nothing is written for that difference, and each
side keeps its own spelling. The filters and the checks of a sync config compare them so too: a filter that names
the label `Bug` selects an issue labelled `bug`, and two rows of an attribute value mapping that name `bug` and
`Bug` on one side are refused, as one value in two rows.

The form of the header that opens an issue's file is a specification of its own now, the Issue File Header
Specification, which `coduck docs headers` prints: where a header is, what each of its lines reads as, every error,
the fields of an issue file and how CoDuck writes a header. The package ships two files of data with it, under
`coduck/stored/issuefile/1/`: `header.schema.json`, the JSON Schema of those fields, and `cases.json`, the cases
that both of CoDuck's readers are tested on, so that a program of your own can be checked against them. CoDuck
reads and writes headers as it did.

**An issue** can hold three more fields in its header, each of which may be left out: `twin`, the issue on GitHub it
is paired with, as `OWNER/NAME#N`; `assignees`, the people it is assigned to; and `milestone`. The format of the
state repository stays 1: a version before 1.8.0 keeps the three as written and shows them among an issue's other
fields.

- `coduck issue set ISSUE twin OWNER/NAME#N` sets the twin, N being a number from 1 up, and the new command
  `coduck issue unset ISSUE twin` empties it and prints `twin of issue NAME: none`.
- `coduck issue add ISSUE assignees PERSON ...` and `coduck issue remove ISSUE assignees PERSON ...` change the
  assignees, each a line of text as a label is.
- No command sets the milestone: it is written by hand, or by `coduck gh sync`.
- `coduck issue show` prints the three on lines of their own, where they hold a value, and its `-j` gives `twin`,
  `milestone` and `assignees` for an issue that holds them. An issue that holds none of the three prints what it
  printed before, with `-j` too. The page shows them under "The header of the file, as written".
- A twin in another form than `OWNER/NAME#N`, two values or a value in brackets where the twin or the milestone
  goes, and a milestone of blanks alone are problems of the issue's file, which `coduck state problems` lists: CoDuck
  uses none of the fields of such a file and refuses to change it, as for a state it does not know, until the file is
  mended by hand. A file that held a field of one of the three names before 1.8.0, for something of its own, is read
  by these rules too: run `coduck state problems` after the upgrade.
- The server takes them as it takes the other fields: `PUT /api/issues/NAME/twin` and
  `PUT /api/issues/NAME/milestone` set a value, a `value` of null taking the twin away as it takes the origin of a
  product away, `POST /api/issues/NAME/assignees` adds and removes assignees, and `POST /api/changes` takes all
  three.

`coduck watch` prints a line for each change of a project's file, as it does for an issue's: `kind` is `project`,
`event` is `file`, and the line holds `action` and the project's `state`, `product` and `labels`. Naming an issue or
a review in a project, taking one out and moving one each change the project's file, so the watch tells at once that
an issue was put onto a board or taken off it. `coduck watch -k project` prints these lines alone; `-p` and `-l`
hold for them, `-i PROJECT` keeps the lines of that project, and the changes made under your own name are left out.
A watch with no `-k` prints them too: where you read its output and know only issues and reviews, pass over the
lines whose `kind` is `project`, or type `coduck watch -k issue -k review`. A line is now known by its `commit`,
`kind`, `name`, `event` and `asset` together, since one commit can change an issue and a project of one name.

**The comments on issues and projects** are kept in format 3, and `coduck state migrate`, which `coduck upgrade`
runs, brings every ref of comments to it. A version before 1.8.0 reads none of them from then on, so upgrade every
machine that shares the state repository through its remote, and run no server of a version before beside one of
1.8.0. The migration adds one commit to each ref of comments, so the `version` that `coduck issue comments` and
`coduck project comments` print is another one after the upgrade, and with `-j` the `digest` of the comments too.

- An issue that has a twin can have one mirrored thread, whose messages are also the comments of the twin; every
  other thread stays local. `coduck issue comments` and `coduck issue show -u` say which thread it is, as `thread
  5be07d21 on the issue, mirrored, open`, and `"mirrored": true` with `-j`. Leave it alone unless you are told to
  write in it: what is written there is posted to GitHub as it is.
- No command starts a mirrored thread. The reviewer does, on the page: with "Mirror this thread" under the field of
  a new comment, or with Mirror in the foot of an open thread on the whole issue. The page shows the mirrored thread
  in a block of its own above the other threads, says "not synced" on a message that was not posted yet, and shows
  the earlier versions of a message that was edited on the twin.
- Refused now: `coduck issue resolve` of the mirrored thread, as `thread 5be07d21 of issue NAME is mirrored, and a
  mirrored thread does not resolve`, and `coduck issue reply` in it while the issue has no twin, as `issue NAME has
  no twin, so its mirrored thread 5be07d21 takes no message`.
- Refused too: a message of more than 65536 characters in the mirrored thread, by `coduck issue reply` and on the
  page alike, as `thread 5be07d21 of issue NAME is mirrored, and a mirrored thread takes no message of more than
  65536 characters, since GitHub says that a comment holds no more: this one holds 70000`, and the mark on a thread
  that holds such a message. Write a shorter message, or write it in another thread, which takes a message of any
  length.
- With `-j`, and in what `GET /api/issues/NAME/comments` answers, every message has `id`, `number`, its place among
  the messages of its thread, `comment`, the address of its comment on the twin or null, and `versions`, its earlier
  texts; a thread has `mirrored`, and the view `twinned`. The mirrored thread gives its messages in the order of
  their times, and waits on whoever did not write the message that came in last, whatever its time. `coduck watch`
  names three more events of an issue: `mirror`, `receive` and `edit`, and `coduck issue wait` wakes on them, its
  news headed `thread 5be07d21 on the issue, mirrored` where they are in the mirrored thread.
- `coduck issue comments` prints an edit of a message where the log holds it, as `NAME edited the message of AUTHOR
  at WRITTEN at TIME, which said:` with the text the edit replaced; the message's own line holds the text it has
  now. `coduck issue wait` prints it as `..., which now says:` with the new text.

**`coduck gh sync`**, which `coduck docs sync` explains:

- A sync config is a TOML file that says which local issues are synced with which issues on GitHub, and how.
  `coduck gh sync new [-r OLD] [-y] NAME FILE` checks it against both sides and registers it under NAME, writing
  nothing to either side; it needs gh. It is refused where the file is no sync config, where the name is taken, where
  the product, the project, the folder of the files, the repository or the GitHub Project is missing, where the login
  of gh may not write issues in the repository, where a row names an issue status the repository lacks, where another
  sync config of the same local issues maps a value differently or has your name stand for another login, and without
  `-y` where the repository is public. A sync config never changes: `-r OLD` registers one in the place of OLD, which
  is retired. `coduck gh sync list [-j] [ISSUE]` prints every sync config, and with ISSUE, a local issue or an issue
  on GitHub as `OWNER/NAME#N`, only those that have it in one of their sets, with the names of those sets (`local`,
  `paired`, `missing_remote`, `gh`, `missing_local`), from the local side as it is and GitHub as a sync run last read
  it, with no request. `coduck gh sync show [-j] NAME` prints one as it was registered, its file byte for byte, and
  `coduck gh sync retire NAME` ends one, keeping its pairs and its sync log; it is refused while the sync config has
  an open step, which `coduck gh sync run NAME` finishes, and so is `new` with `-r NAME`, but for a sync config whose
  file is gone or changed, which gets no sync run. The three need no gh; `show` and `retire` read no screen name, and
  `list` reads them only with ISSUE, for a sync config for CoDuck. What the GitHub sync keeps is in `gh-sync/` of the
  state folder, in no state repository and no backup. `new` also refuses a GitHub filter on a `state` that names no
  issue status of the repository; where the repository has none, the values are `open` and `closed`.
- `coduck gh sync run [-j] [-y] NAME` makes one sync run of a sync config: it reads both sides, creates a twin for
  each local issue of the sync config that has none and a local issue for each issue of the repository that no
  local issue names, and for each pair writes what one side changed to the other. It syncs the title, the text,
  the state, the labels, the assignees and the milestone of an issue, for issues in CoDuck its comments, and for a
  project sync whether it is in the project. At a terminal it prints its plan and asks `Write this? [y/N]` before
  it writes, and an interrupt at that question ends it with 130 and one line, with nothing of the plan written;
  where standard input is no terminal, as for an agent or a script, it prints the plan, writes nothing and ends
  with 3 where the plan holds a write; with `-y` it writes without asking and goes round until nothing is left to
  write. It then prints its report. It ends with 0 where nothing is left and with 3 where something is, as a
  conflict, a write that failed or creates beyond the 400 of an hour, and is refused, with 1, while another sync run
  goes on the machine, where gh cannot reach the repository or the GitHub Project, where the product, the project or
  the folder of the files is gone, and while another state repository is the current one. It ends with 1 as well,
  after a report that names the step, where it could not finish a step that an earlier sync run left open, as a
  create whose issue gh cannot look up. `coduck gh sync plan [-j] NAME` prints what a sync run would do, with a link
  to look at the issues it would create and the open items it would leave, as a conflict, and writes nothing.
  `coduck gh sync log [-j] [-s TIME] NAME` prints the sync log, every step of every sync run; a sync run that was
  cut off is finished from it by the next one, so that no issue is created twice. `coduck gh sync new` prints the
  plan of a first sync run after the line of the registration, or, where that plan cannot be made just then, a line
  that says so, and ends with 0 either way. Where gh has no login for GitHub, `new`, `plan` and `run` are refused in
  words that name `gh auth login`, and a watch ends with 1 in those words.
- `coduck gh sync setup` builds a sync config by questions, for a person at a terminal: where you start, GitHub or
  this machine, what on each side, where a new issue is made, which issues, what is synced, which values mean the
  same, more settings, the name and the file. It shows what both sides hold before each question, and both ways in
  give the same sync config. It then prints the sync config, runs the checks of `new`, prints how many issues a
  first sync run would create on each side with the links of `plan`, asks once more for a public repository, and
  writes nothing before the yes to `Register it?`: after it, it makes a local project you asked for, writes the
  file and registers the sync config. It is refused where its input is no terminal, so a script or an agent writes
  the file and uses `new`. Where gh lacks the scope `project` for a GitHub Project, it says so in one sentence,
  which names `gh auth refresh -s project`, and asks again.
- An assignee is the same text on both sides, locally a name and on GitHub a login. In CoDuck your own name stands
  for a login: the one that `username` names under `github` in the sync config, or the login gh runs as. That
  login written as a local assignee is you as well, so it reaches the twin and nobody is named twice. Rows
  under `sync.value_mappings.assignees` map other names; for files `username` does nothing. A milestone is known by
  its title, which a row under `sync.value_mappings.milestone` can map. GitHub refuses a whole request that names a
  login it cannot assign or a milestone the repository lacks, so the sync asks first and sends neither: such a
  value stays in the local issue, and the sync run that first finds it names it once, in a line `stays local` of
  its report, with `-j` in `stays_local`, and in the sync log, as `stays-local`. The next sync run sends it once
  GitHub can take it. The sync creates no milestone. A login written in another case than GitHub spells it does
  not stay local: it is sent in GitHub's spelling, and the local issue keeps its own.
- A sync run finishes every pair before it asks anything, and leaves an open item for what only you can settle: a
  conflict, a text that merged by lines and waits, with `text_merge = "confirm"`, a failure that stays, a twin that
  is gone, a paired file that is no issue file any more, and a twin that two local issues name.
  `coduck gh sync status [-j] NAME` lists them, with the folder that the last sync run wrote, `gh-sync/open/NAME/`
  in the state folder: its file `STATUS`, and for each pair whose text is open the local text, the text on GitHub,
  the text of the sync base and their merge by lines. It ends with 3 while an open item remains, as `run` does.
  `coduck gh sync diff [-j] ISSUE [ATTRIBUTE]` prints the two values and the sync base of a pair.
  `coduck gh sync take ISSUE ATTRIBUTE SIDE` settles a conflict or a merged text, SIDE being `local`, `github`,
  `merged` or a file of your own, and the next sync run writes the choice to both sides.
  `coduck gh sync retry ISSUE [ATTRIBUTE]` makes the next sync run try a failure again. The four ask GitHub
  nothing, need no gh and read no screen name.
- `coduck gh sync watch [-j] NAME` runs until it is stopped and makes a sync run of a sync config for issues in
  CoDuck whenever something changed: as it starts, for each change of a local issue that the sync config syncs, at
  every poll of GitHub, `poll_interval` seconds apart, and at once when an open item is settled from another
  terminal. It writes without asking, and creates no issue on either side until one `coduck gh sync run NAME` was
  agreed to, which it says once. It prints a line for each step as it ends and for each open item as it arises,
  and with `-j` each entry of the sync log as one JSON object on a line. An open item does not stop it, and it
  waits while another sync run goes. It ends with 130 on an interrupt and with 1 once it can no longer work, as
  when gh is gone or the sync config was retired, and is refused for a sync config for files.
- A sync run of a sync config for issues in CoDuck also syncs the comments: the mirrored thread of an issue and the
  comments of its twin are one conversation. It posts every message of the mirrored thread that was not posted yet,
  in the order of the thread, with its text as it is and under the login of gh, and brings in every comment of the
  twin as a message under the GitHub login of its author, at the time of the comment, written in the form every
  other message has, as `2026-12-18T06:19:48+00:00`; an edit of a comment arrives
  as a new text of its message, and a comment that was deleted on GitHub keeps its message. What pairs a message
  with its comment is the address that the message holds, so nothing is posted or brought in twice, also after a
  sync run was cut off, the database of the sync was lost or the twin was transferred to another repository. While
  a post got no answer, no sync run takes a step on its thread, until the next sync run of its sync config has
  looked the comment up. `coduck gh sync plan` names the steps `post`, `receive` and `edit-message`, and the report
  of `coduck gh sync run` holds what was posted and received, as `posted` and `received` with `-j`, and each edit
  of a comment that it took into a message, in a line `edit taken` and with `-j` in a list of its own, `edited`,
  with `comment` and `message`. A post that GitHub refuses is an open item, with which the sync run ends with 3,
  and the messages behind it wait, until `coduck gh sync retry ISSUE` has the next sync run post it again. The
  line of a post that failed names its message, as `message 5be07d21`, in the report, in `coduck gh sync status`
  and in `coduck gh sync log`, and with `-j` the failure of the report and the open item of `status` hold
  `message`. A sync config syncs the comments unless its `excluded_fields` name `comments` or its `fields` leave
  them out; one for files that names them is refused.
- The failures of a pair go with the pair: a sync run that drops a pair from the pairs cache, as after you emptied
  the `twin` field of its issue, takes out the failures kept for it and leaves no open item of them, with no
  `coduck gh sync retry` asked for. A pair that only left its sync sets keeps its failures.
- A sync config rooted in a project, `[project]`, is a project sync: it pairs the issues on the board of one project
  in CoDuck, or the files of a pattern with a folder `archive`, with the issues in one GitHub Project, whatever
  their repository. `coduck gh sync new` takes one where the project is there, `[project.github]` names in
  `create_in` the repository in which a new twin is made, gh has the scope `project`, which
  `gh auth refresh -s project` gives, and the login of gh may change the GitHub Project. A sync run then
  gives every issue on the board a twin, put into the GitHub Project, and every issue in the GitHub Project a
  local issue on the board; pull requests and drafts there are left out. From then on an issue stands on the board
  exactly when its twin is an item of the GitHub Project: taking an issue off the board archives the item of its
  twin and deletes nothing, putting it back restores that item, and what a colleague does to an item reaches the
  board. For files, a file is moved into `archive` and back to the path it had, and nowhere else. No other project
  of either issue changes. A plan shows these steps as `put into`, `take out of` and `move to`, a report lists
  them under `pushed` and `pulled` with the sync attribute `projects`, and `coduck gh sync log` names the project
  or the path. The filters of a sync config can name `projects`: the local filter for CoDuck the projects
  whose boards hold an issue, and the GitHub filter the GitHub Projects it is an item of, whose items a product
  sync then reads at every look. The sync of a project has not been run against GitHub yet: it is built against
  GitHub's published schema and tested against a stand-in for it.

## 1.7.2, 2026-12-17

The page reads and writes long texts better, and threads of comments on issues and projects gained a fold and an
address. No command changed and nothing stored changed: 1.7.1 and 1.7.2 read and write the same state, and the skill
is the same.

**The page:**

- Zoom, in the head of the text of an issue, of a product, of a project's brief and of a review's description, or
  the key `z`, lays that text over the whole window, its editor too, until a second press or Escape. The editors of
  a file and of a note have Zoom in their foot.
- Preview, in the foot of an editor, hides the editor's preview, so that the Markdown takes the whole width. The
  choice holds for every editor and is kept in the browser.
- The pages are wider: their column is 1240 px up to a window of 1600 px and grows with a wider window.
- A table breaks no word in a cell, and a table wider than its column scrolls sideways.
- An open thread of comments on an issue's text or a project's brief folds from its chat icon to one row, as a
  resolved one does, and the row unfolds it. Your last fold or unfold of a thread holds when someone else resolves or
  reopens it.
- A thread of an issue or a project has an address, `/issues/NAME/thread/ID` or `/projects/NAME/thread/ID`, with
  `/N` after it for one comment. A link to it in a text or a comment opens that thread, and Back leads to the link
  that was clicked.
- A name with a dot that is no address stays text: `MORNING.md`, `notes.py:42` and `example.com` are links no more.
  An address is a link when it starts with `http://`, `https://`, `ftp://` or `www.`, or is an email address; write
  `https://` before a bare domain to link it.
- A diagram that was drawn before shows at once when the page draws again, so that a post below a diagram keeps
  your place.

**The command:** nothing changed. `coduck upgrade` brings a machine to 1.7.2 as to any version.

## 1.7.1, 2026-12-11

`coduck upgrade` upgrades CoDuck on this machine in one command. Nothing stored changed: 1.7.0 and 1.7.1 read and
write the same state, and no command is refused that was taken before.

- From 1.6.0, 1.6.1 or 1.7.0, installed from PyPI, type `uvx coduck@latest upgrade`; installed from a tag of a clone,
  or from a wheel file or a folder, the line that "Upgrading" in `deploy/install.md` gives. From 1.7.1 on, type
  `coduck upgrade`, or `coduck upgrade VERSION` for a version other than the newest; installed from a file, the line
  for a file still. `coduck docs upgrading` prints the page on it.
- The version you upgrade to does the upgrade, the steps of "Upgrading" in `deploy/install.md` in their order: it
  stops the server's service where it runs, backs up the current state repository into `backups/before-VERSION/` of
  the state folder, installs the new version with uv, migrates the current state repository, starts the service and
  waits until the server answers as the new version, and writes the skill of the new version to each file that the
  git setting `coduck.skillpath` names. It installs from the source that the line you type names, which for
  `coduck upgrade` is where the installed version came from; a line with `uvx` names its own, so a line for PyPI
  typed where CoDuck came from a clone moves it to PyPI. It names the machine's other state repositories, for you to
  bring along with `coduck state switch NAME` and `coduck state migrate`. It never writes the unit of the service or
  the file of the launch agent of CoDuck's server. One upgrade runs at a time.
- It refuses, before it changes anything, without uv, run from a checkout under development, while another upgrade
  runs, for CoDuck not installed as a uv tool, for a version before 1.6.0 or one newer than the one that upgrades, for
  a server on the port while no service of CoDuck's runs, as one you started yourself, while an action is held back
  or waits to be pushed, and where the folder its migration runs in would lie inside the working tree of a git
  repository. After the stop command it refuses where the service still runs 10 seconds later, or something still
  answers on the port, leaving things as they were. Stop a server you started yourself before the upgrade, and start
  it again after.
- A backup or an install that fails leaves the older version installed and starts its server again, where it ran;
  where an install leaves no usable command, or another version than the one that upgrades, the server stays
  stopped, and the words say what to do.
- Run again, it does what a run that stopped left undone: typed again with the version installed, a line finishes
  what is left, or says that nothing is left to do; `coduck upgrade` without a version looks for the newest again.
- `GET /api/state` answers `release` too, the version of CoDuck the server runs.
- The skill says that an agent never runs `coduck upgrade` unless its user asks. Write the skill of 1.7.1 where your
  agents read it, as after every upgrade, and name those files in `coduck.skillpath`, so that the next upgrade writes
  it for you.

## 1.7.0, 2026-12-11

The page was redesigned around the paths people take through it, two integrations with programs beside CoDuck came
in, `coduck gh` and `coduck herdr`, and the documentation has pages of its own, which `coduck docs` prints.
Nothing stored changed: 1.6.1 and 1.7.0 read and write the same state, and no address of the server changed. One
spelling is refused now: `coduck pr checkout` is `coduck gh pr checkout`.

**The page:**

- The feed is gone. The Reviews tab carries the count of the reviews that hold something new for you, and the
  Reviews list has a state New for you, which a click on that count opens. What the feed showed is on Home.
- Products is the fourth tab, and a product's card and page count its open reviews.
- The head of a review is two lines: where the review belongs, its product, project and issue, and where it lands,
  the repository, the branch and the base. The id after the title is gone. Change base, the change of the product
  and the review's name stand in "About this review" in Overview's column, where Copy name copies the name a command
  takes.
- The way back leads to the thing you came from: a review opened from an issue leads back to that issue.
- A pinned view is renamed and unpinned on Home and at its list, and an unpin offers Undo.
- A resolved thread of comments on an issue's text or on a project's brief folds to one row, as on a review.
- In a window narrower than 1024 px the tabs show their words without their icons.

**The command:**

- `coduck docs` lists the pages of CoDuck's documentation, which ship with the package, and `coduck docs PAGE`
  prints one, as `coduck docs concepts`; `-j` prints them as JSON. What the README said of each command and of the
  page is now the page `reference`, word for word, and the README keeps the Quickstart.
- An integration is a group of commands named after its program, which works with that program where it is
  installed, and `coduck -h` lists them under the heading "Integrations". CoDuck needs neither program: a command
  that runs one refuses without it, with exit 1 and words that say where to install it, once its own words are
  taken, and everything else works as before.
- `coduck gh` runs gh, GitHub's command line program, with the credentials you gave it. `coduck gh pr checkout` is
  what `coduck pr checkout` was, but for one thing: CoDuck's options, which stood between `pr` and `checkout`, now
  follow `checkout`, and the first word that is none of them starts gh's words, as in
  `coduck gh pr checkout -l page 12`.
- `coduck gh pr link -R OWNER/NAME -b BASE -H OWNER:BRANCH -t TITLE FILE` prints the address that opens GitHub's
  form for a new pull request, filled in, so that it is opened with one click; it needs no gh.
- `coduck gh pr watch -R OWNER/NAME -H OWNER:BRANCH` says how the pull request of a branch stands, and with
  `-s STATE` waits for news on it: a check that failed, a review, a comment, a merge. The skill says how an agent
  carries an approved review to a merged pull request with these two.
- `coduck herdr` works with herdr, the terminal workspace for coding agents. `coduck herdr marks watch` keeps the
  marks of each session's open reviews in herdr's sidebar current, and runs as a user service of systemd from
  `deploy/coduck-herdr-marks.service`, as "The marks in herdr" in `deploy/install.md` says; `coduck herdr marks once`
  sets them once; and `coduck herdr marks line NAME COLUMNS USED` prints a session's reviews for its status line,
  each by the short form of its name, as `split-height` or `split-height:2`, and needs no herdr.
- `coduck herdr discuss ADDRESS` takes one thread of a review into a discussion with the reviewer in a new tab of
  herdr, in a fork of the review's own Claude Code session; `coduck herdr discuss -k KIND ADDRESS` starts a fresh
  session of that kind of agent instead, as `-k codex`. The skill holds the rules of such a discussion.
- What the integration with herdr keeps lives in `herdr/` of CoDuck's state folder, `~/.local/state/coduck/herdr/`:
  `marks.json`, the discussions in `discussions/`, and `owners.json`, which you write by hand when a review belongs
  to another session than its author. None of it is in a state repository or a backup.
- Write the skill of 1.7.0 where your agents read it, as after every upgrade.

**What changed in 1.7.0.** `...` stands for the rest of the words, as they were.

| In 1.6.1 | In 1.7.0 | For example, now |
|-|-|-|
| `coduck pr checkout ...` | `coduck gh pr checkout ...` | `coduck gh pr checkout -l page 12` |

## 1.6.1, 2026-12-10

No command changed. Where git is 2.51 or later, the page of a review that changes a submodule answered an error
that said git cat-file had ended. It now shows as it does with an earlier git.

## 1.6.0, 2026-12-09

Every command now names its thing first and what it does second, as `coduck review show` and `coduck issue reply`.
Nothing stored changed: 1.5.0 and 1.6.0 read and write the same state.

**The loop on a review**, in the worktree that has its branch checked out:

- `coduck -n NAME review show -u` prints what waits on you, and last `version: VERSION`.
- `coduck -n NAME review reply THREAD FILE` answers a thread, and `coduck -n NAME review pull` takes the
  reviewer's edits into the worktree, for you to commit.
- `coduck -n NAME review wait -s VERSION` waits for news after that version; then start again with `review show -u`.
- `coduck -n NAME review ready` gives the ready signal, after an approval, once the branch is pushed.

**The loop on an issue**, from any folder, and the same on a project with `project` in place of `issue`:

- `coduck -n NAME issue show -u ISSUE` prints what waits on you in the comments on the issue, and last the version.
- `coduck -n NAME issue reply ISSUE THREAD FILE` answers a thread.
- `coduck -n NAME issue wait -s VERSION ISSUE` waits for news after that version.

**What changed, and why:**

- The thing comes first. The things are `review`, `issue`, `project`, `product`, `server` and `state`, and
  `coduck THING -h` lists the verbs of one; `worktree add`, `pr checkout` and `clone` run git or gh as before, and
  `watch`, `held`, `link`, `changes`, `skill` and `version` cut across things.
- One vocabulary of verbs: the same action has the same verb on every thing that has it, `new`, `list`, `show`,
  `text`, `set`, `unset`, `add`, `remove`, `move`, `attach`, `comments`, `comment`, `reply`, `resolve`, `reopen`
  and `wait`, so a review is opened with `review new` and its description replaced with `review text`, as an
  issue's text is with `issue text`.
- A review is named by `-r REVIEW` after the verb, and by nothing in its own worktree, as before; an issue, a
  project and a product are named first after the verb, and `-n NAME` and `-C DIR` still stand before the thing.
- An action is a verb and never a flag: where an option chose one of several actions, each is a verb now, as
  `review note add`, `review note edit` and `review note remove`, `held retry` and `held drop`, `state remote set`
  and `state remote remove`, `product register` and `product unregister`, `review remove labels` and
  `product unset PRODUCT origin`.
- `show -u` is what waits on you everywhere: on a review, an issue and a project alike it prints only what waits on
  the caller and ends with the version that `wait -s` takes; `comments` prints every thread and takes no `-u`, and
  `review comments` is new, the threads of a review alone.
- Every command that prints a thing or a list takes `-j`, and `watch -k` takes the name of a thing, `review` or
  `issue`.
- A spelling that is gone is refused, never run: a word that is no command exits 2 with
  `coduck: WORD is no command; coduck -h lists them`, and only a near miss is named, as `did you mean issue?` after
  `issues`; nothing else of the old words is known to the command.
- What is stored did not change, so 1.5.0 and 1.6.0 read each other's state, and no address of the server changed:
  `review text` writes the commit `describe by NAME` that the old command wrote, and the line a write prints names
  the verb typed, as `text: review NAME`.
- The service runs `coduck server run`: change the command of the systemd unit or of the launch agent, as
  `deploy/install.md` says under "Upgrading", run `coduck state migrate` before the server starts again, and put
  the backup script of 1.6.0 in place, which runs `coduck state backup DIR NAME`.
- `coduck changes` prints what changed, from this file: the section of the version installed, or with `-s VERSION`
  every section after VERSION.

**What each command of 1.5.0 became.** `...` stands for the rest of the words, as they were. A command that is in
no row, as `watch`, `link`, `clone`, `worktree add`, `pr checkout`, `skill` and `version`, is typed as before.

| In 1.5.0 | In 1.6.0 | For example, now |
|-|-|-|
| `coduck open ...` | `coduck review new ...` | `coduck review new -b main -p 1-coduck -l slow description.md` |
| `coduck product ...` | `coduck review set product ...` | `coduck review set -r 1-coduck:topic product other` |
| `coduck label -d ...` | `coduck review remove labels ...` | `coduck review remove -r 1-coduck:topic labels slow backport` |
| `coduck label ...` | `coduck review add labels ...` | `coduck review add labels slow backport` |
| `coduck base ...` | `coduck review set base ...` | `coduck review set -r 1-coduck:topic base release/1.5` |
| `coduck describe ...` | `coduck review text ...` | `coduck review text description.md` |
| `coduck show ...` | `coduck review show ...` | `coduck review show -r 1-coduck:topic -u -j` |
| `coduck reply ...` | `coduck review reply ...` | `coduck review reply -w -i conversation answer.md` |
| `coduck resolve ...` | `coduck review resolve ...` | `coduck review resolve a1b2c3d4` |
| `coduck reopen ...` | `coduck review reopen ...` | `coduck review reopen -r 1-coduck:topic a1b2c3d4` |
| `coduck comment ...` | `coduck review comment ...` | `coduck review comment -i src/coduck/cli.py:10-12 old comment.md` |
| `coduck pull ...` | `coduck review pull ...` | `coduck review pull` |
| `coduck ready ...` | `coduck review ready ...` | `coduck review ready -o origin` |
| `coduck head ...` | `coduck review head ...` | `coduck review head -r 1-coduck:topic` |
| `coduck note -e ID ...` | `coduck review note edit ID ...` | `coduck review note edit -r 1-coduck:topic 2 note.md` |
| `coduck note -d ID ...` | `coduck review note remove ID ...` | `coduck review note remove 2` |
| `coduck note ...` | `coduck review note add ...` | `coduck review note add note.md` |
| `coduck done ...` | `coduck review done ...` | `coduck review done` |
| `coduck wait ...` | `coduck review wait ...` | `coduck review wait -s 0123abcd -t 5` |
| `coduck register -d -p PRODUCT ...` | `coduck product unregister PRODUCT ...` | `coduck product unregister 1-coduck` |
| `coduck register -d ...` | `coduck product unregister ...` | `coduck product unregister` |
| `coduck register -p PRODUCT ...` | `coduck product register PRODUCT ...` | `coduck product register 1-coduck` |
| `coduck register ...` | `coduck product register ...` | `coduck product register` |
| `coduck list ...` | `coduck review list ...` | `coduck review list -j -a -p 1-coduck` |
| `coduck migrate ...` | `coduck state migrate ...` | `coduck state migrate -m map.txt` |
| `coduck serve ...` | `coduck server run ...` | `coduck server run -p 0` |
| `coduck key ...` | `coduck server key ...` | `coduck server key` |
| `coduck products list ...` | `coduck product list ...` | `coduck product list -j` |
| `coduck products show ...` | `coduck product show ...` | `coduck product show -j 1-coduck` |
| `coduck products new ...` | `coduck product new ...` | `coduck product new -o https://example.test/coduck.git -t CoDuck` |
| `coduck products set -d ...` | `coduck product unset ...` | `coduck product unset 1-coduck origin` |
| `coduck products set ...` | `coduck product set ...` | `coduck product set 1-coduck title CoDuck itself` |
| `coduck products add ...` | `coduck product add ...` | `coduck product add 1-coduck labels slow` |
| `coduck products remove ...` | `coduck product remove ...` | `coduck product remove 1-coduck labels slow` |
| `coduck products text ...` | `coduck product text ...` | `coduck product text 1-coduck text.md` |
| `coduck projects list ...` | `coduck project list ...` | `coduck project list -j -p 1-coduck -a` |
| `coduck projects show ...` | `coduck project show ...` | `coduck project show -j 3-launch` |
| `coduck projects new ...` | `coduck project new ...` | `coduck project new -p 1-coduck -l slow -t Launch` |
| `coduck projects set ...` | `coduck project set ...` | `coduck project set 3-launch state closed` |
| `coduck projects add ...` | `coduck project add ...` | `coduck project add -b 4-other 3-launch issues 2-wait-never-returns` |
| `coduck projects remove ...` | `coduck project remove ...` | `coduck project remove 3-launch issues 2-wait-never-returns` |
| `coduck projects move ...` | `coduck project move ...` | `coduck project move 3-launch issues 2-wait-never-returns` |
| `coduck projects text ...` | `coduck project text ...` | `coduck project text 3-launch brief.md` |
| `coduck projects comments -u ...` | `coduck project show -u ...` | `coduck project show -u -j 3-launch` |
| `coduck projects comments ...` | `coduck project comments ...` | `coduck project comments -j 3-launch` |
| `coduck projects comment ...` | `coduck project comment ...` | `coduck project comment -w -l 3-4 3-launch comment.md` |
| `coduck projects reply ...` | `coduck project reply ...` | `coduck project reply 3-launch a1b2c3d4 answer.md` |
| `coduck projects resolve ...` | `coduck project resolve ...` | `coduck project resolve 3-launch a1b2c3d4` |
| `coduck projects reopen ...` | `coduck project reopen ...` | `coduck project reopen 3-launch a1b2c3d4` |
| `coduck projects wait ...` | `coduck project wait ...` | `coduck project wait -s 0123abcd -t 5 3-launch` |
| `coduck issues list ...` | `coduck issue list ...` | `coduck issue list -j -p 1-coduck -s todo -l slow -a` |
| `coduck issues inbox ...` | `coduck issue inbox ...` | `coduck issue inbox -j -p 1-coduck` |
| `coduck issues show ...` | `coduck issue show ...` | `coduck issue show -j 2-wait-never-returns` |
| `coduck issues new ...` | `coduck issue new ...` | `coduck issue new -p 1-coduck -s todo -l slow -i 3-launch -t Hang` |
| `coduck issues set ...` | `coduck issue set ...` | `coduck issue set 2-wait-never-returns state in progress` |
| `coduck issues add ...` | `coduck issue add ...` | `coduck issue add -b 5-first 2-wait-never-returns children 6-part` |
| `coduck issues remove ...` | `coduck issue remove ...` | `coduck issue remove 2-wait-never-returns labels slow` |
| `coduck issues move ...` | `coduck issue move ...` | `coduck issue move -b 5-first 2-wait-never-returns children 6-part` |
| `coduck issues text ...` | `coduck issue text ...` | `coduck issue text 2-wait-never-returns text.md` |
| `coduck issues comments -u ...` | `coduck issue show -u ...` | `coduck issue show -u 2-wait-never-returns` |
| `coduck issues comments ...` | `coduck issue comments ...` | `coduck issue comments -j 2-wait-never-returns` |
| `coduck issues comment ...` | `coduck issue comment ...` | `coduck issue comment -l 3 2-wait-never-returns comment.md` |
| `coduck issues reply ...` | `coduck issue reply ...` | `coduck issue reply -w 2-wait-never-returns a1b2c3d4 answer.md` |
| `coduck issues resolve ...` | `coduck issue resolve ...` | `coduck issue resolve 2-wait-never-returns a1b2c3d4` |
| `coduck issues reopen ...` | `coduck issue reopen ...` | `coduck issue reopen 2-wait-never-returns a1b2c3d4` |
| `coduck issues wait ...` | `coduck issue wait ...` | `coduck issue wait -t 5 2-wait-never-returns` |
| `coduck problems ...` | `coduck state problems ...` | `coduck state problems -j` |
| `coduck attach review NAME ...` | `coduck review attach -r NAME ...` | `coduck review attach -r 1-coduck:topic shot.png` |
| `coduck attach issue ...` | `coduck issue attach ...` | `coduck issue attach 2-wait-never-returns shot.png` |
| `coduck attach project ...` | `coduck project attach ...` | `coduck project attach 3-launch shot.png` |
| `coduck attach product ...` | `coduck product attach ...` | `coduck product attach 1-coduck shot.png` |
| `coduck watch -k reviews ...` | `coduck watch -k review ...` | `coduck watch -k review -p 1-coduck` |
| `coduck watch -k issues ...` | `coduck watch -k issue ...` | `coduck watch -k issue -a` |
| `coduck remote -d` | `coduck state remote remove` | `coduck state remote remove` |
| `coduck remote URL` | `coduck state remote set URL` | `coduck state remote set https://example.test/state.git` |
| `coduck remote` | `coduck state remote show` | `coduck state remote show` |
| `coduck held -t ID ...` | `coduck held retry ID ...` | `coduck held retry 3f2a` |
| `coduck held -d ID ...` | `coduck held drop ID ...` | `coduck held drop 3f2a` |
| `coduck held ...` | `coduck held list ...` | `coduck held list -j` |
| `coduck backup ...` | `coduck state backup ...` | `coduck state backup backups/state default` |
| `coduck switch NAME` | `coduck state switch NAME` | `coduck state switch work` |
| `coduck switch` | `coduck state list` | `coduck state list` |
| `coduck join ...` | `coduck state join ...` | `coduck state join work https://example.test/state.git` |

## 1.5.0, 2026-12-09

CoDuck 1.5.0 is installed; run `coduck skill` for the new skill. What changes for you: a review is named by its product, branch and round, `3-coduck:split-height`, then `3-coduck:split-height:2`; `-r` takes the full name, the branch, or `BRANCH:N`, and reviews opened before keep their names. Without `-r`, a command takes the open review of your branch for your clone's product, in any clone of it. `open` takes no description when you have none yet; `describe` gives it later. `coduck worktree add PATH -b BRANCH` and `coduck pr checkout N` start a worktree or a pull request with its review. Push the branch before `ready`: it is refused with "push the branch first" until a remote branch holds the approved commit; a plain `git push REMOTE BRANCH` is enough, and `-o REMOTE` names one where two hold it. A clone with only a fork's remote needs `-p PRODUCT` once; never make a product, ask the user. `coduck held` lists writes that did not land; try again or drop only your own. In a page's address, write each slash of a name as `%2F`.
