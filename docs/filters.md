# The filter language

A filter is one line of text that says which things of a kind a list shows: `label:core no:twin is:open` keeps the
issues that carry the label core, have no twin and are open. This page is the specification of that language: its
grammar, what a filter means, the attributes of an issue, the errors, the limits, the tree that a filter is parsed
into, the cases that a reader of filters is held to, and what it takes to answer a filter by a query. Three things
take a filter: the command `coduck issue list -q FILTER`, which lists the issues that the filter keeps (see [The
attributes of an issue](#the-attributes-of-an-issue)), the search field of the Issues list of the page, which shows
them (see [In the search field of Issues](#in-the-search-field-of-issues)), and the field of the inbox, which takes a
filter as that field does. The other lists of the page take none. A filter also stands in two places where nobody
types it: in a pinned view of Issues, which keeps the text of the search field and whose list on Home shows the
issues that it keeps (see [In the search field of Issues](#in-the-search-field-of-issues), which describes the
pinned views and the inbox too); and in the link to the Issues list that `coduck gh sync plan` and `coduck gh sync
setup` print, which holds a filter that CoDuck made of the sync config (see [The tree](#the-tree)). This is version
1.

CoDuck reads a filter in `coduck.filters` (`src/coduck/filters.py`), in steps that this page follows: the parse,
which makes a tree of the text and knows no attribute; the check, which holds the tree to the table of the
attributes of one kind of thing, as an issue; and the walk, which answers the tree for one thing at a time. The tree
is the part to build on: another reader of a filter, as one that answers it with a query on a database, starts from
the tree and not from the text.

## A filter in words

- A filter is made of **terms**. A term is a condition, as `label:core`, a word, text in quotes, or a group of
  terms in parentheses.
- Terms side by side mean "and": `label:core label:p1` keeps what carries both labels. `AND` between two terms
  means the same.
- `OR` between two terms keeps what one of them keeps.
- A minus directly before a term, or `NOT` before it, keeps what the term does not keep: `-label:core`, `NOT
  label:core`. Both negate any term: a condition, a word, a group, and `no:` too. A term is negated once; to negate
  a negation, put it in parentheses.
- The negation binds first, then "and", then `OR`: `-label:a label:b OR label:c` is `((-label:a) label:b) OR
  label:c`. Parentheses change the order: `label:a (label:b OR label:c)`.
- `AND`, `OR` and `NOT` are words of the language only in capitals. In any other case, and in quotes, they are
  words to search for.
- **A word** alone, or **text in quotes**, searches the text of a thing: the thing is kept where one of its texts,
  as its name or its title, holds the word. `fold list` keeps what holds both words, each anywhere; `"list bar"`
  keeps what holds those words together. The search is for the characters as they are, with no regard to case; it
  knows no word stems, no wildcards and no regular expressions.
- **A condition** is the name of an attribute, a colon and a value: `label:core`. Several values with commas
  between are "one of these": `label:core,p1`. The same attribute twice is "both": `label:core label:p1`.
- `has:ATTRIBUTE` keeps what has a value of that attribute, and `no:ATTRIBUTE` what has none: `has:twin`,
  `no:label`. `no:` is the negation of `has:`.
- `is:WORD` is a property that is true or false of a thing, as `is:open`.
- An attribute that holds a time is compared with a day, written `2026-12-01` and meant in UTC. A day alone is
  that whole day: `created:2026-12-01`. `>=`, `<=`, `>` and `<` right after the colon are "on that day or after",
  "on that day or before", "after that day" and "before that day": `created:>=2026-12-01`. Two days with two dots
  between are a range, from the start of the first day to the end of the last: `updated:2026-12-01..2026-12-21`.
- A value that names a thing is its full name or its id: `parent:412` is `parent:412-fix-the-bar`, and every thing
  of that id matches.
- **Case.** The names of attributes are lowercase. Every value and every word is compared with no regard to case,
  by one function of CoDuck's own, Python's `casefold`.
- **A value that is not there.** A condition is true or false, never unknown. On a thing without a milestone,
  `milestone:1.12.0` is false, and so `-milestone:1.12.0` is true.
- **Blanks.** A tab is a blank, and so is any white space that is no control character. Two terms stand apart by
  one blank or more. Only a parenthesis that opens and a minus stand directly before what follows them, and only a
  parenthesis that closes directly after what it follows.
- **Control characters.** A filter holds no control character but the tab, between its terms and in quotes alike,
  since no name, label or title of CoDuck holds one.
- **Quotes.** A word or a value stands in double quotes where it holds a blank, a parenthesis or a quote, and
  where the language would read it otherwise: a word that starts with a minus, one of `AND`, `OR` and `NOT`, a
  word that starts with a letter and holds a colon, a value that holds a comma, a value that starts with `<` or
  `>`, a value with two dots in a row, and, after `<` or `>`, a value that starts with `=`. In a range, the first
  value stands in quotes where it ends with a dot and the last where it starts with one: `created:"a."..b`. Inside
  quotes, `\"` is a quote and `\\` is a backslash, and a backslash stands before nothing else. Outside quotes a
  backslash is a character like any other.
- **A quote as a character.** A quote is a character inside quotes alone, written `\"`: `"Say \"hello"` searches
  for `Say "hello`. Anywhere else a quote opens or closes text in quotes, so `Say "hello`, `5" screen` and a
  title with quotes that is put in quotes as it is, `"Say "hello" on start"`, are refused, each in words that end
  with how such a quote is written.
- **A colon.** A word that starts with a letter and holds a colon is a condition, and what stands before its
  first colon must be a name, whatever it holds: `fold,x:y` is refused, since `fold,x` is no name. Any other word
  may hold colons: `10:30`. After the first colon of a condition, a colon is a character of the value:
  `review:1-lantern:fold-the-list`. A condition goes on right after its colon: a word that starts with a letter
  and ends with its one colon, with a blank after it, is refused at that colon, whatever name or word stands
  before it, the name of an attribute as in `label: core` or a word of a title as in `Fix: the bar`, which is
  searched for in quotes: `"Fix: the bar"`.
- **A comma** after the colon of a condition stands between two values, with a value on each side of it:
  `label:core,` is refused, since a comma promises a value. Anywhere else a comma is a character of a word, so
  that a title can be searched for as it is written: `fix, the bar` is the three words `fix,`, `the` and `bar`.
- **Dots.** Two dots after a value make a range, and three dots in a row there are refused, since `a...b` could be
  read in two ways. One dot is a character of a value: `milestone:1.12.0`.

Which attributes a kind of thing has, which of them can be empty, which values a state takes and which words
`is:` takes are no part of the grammar. They are a table of that kind, which the check holds a filter to. The table
of an issue is [below](#the-attributes-of-an-issue).

## The grammar

```
filter    = [ or ]
or        = and { "OR" and }
and       = not { [ "AND" ] not }
not       = [ "-" | "NOT" ] atom
atom      = "(" or ")" | presence | condition | word
presence  = ( "has" | "no" ) ":" name
condition = name ":" value { "," value }
          | name ":" compare value
          | name ":" value ".." value
name      = "a".."z" { "a".."z" | "0".."9" | "-" | "." }
compare   = ">=" | "<=" | ">" | "<"
word      = bare | quoted
value     = plain | quoted
bare      = one or more characters, none of them a blank, a quote or a parenthesis
plain     = a bare with no comma in it
quoted    = '"' { any character but a quote or a backslash | '\"' | '\\' } '"'
```

What the grammar does not say:

- A bare word does not start with a minus, is none of `AND`, `OR` and `NOT`, and holds no colon after a first
  letter: each of those is read as what it is in the language.
- A plain value does not start with `<` or `>` and holds no two dots in a row, and no dot stands directly
  before or after the two dots of a range.
- No character is a control character, but the tab.
- `has` and `no` are no names of attributes, since `has:` and `no:` are taken.
- A name may hold a dot, which no attribute has yet.

## Examples

Twenty filters, written for issues. The names of the attributes are those of an issue, which the next part lists;
the language itself fixes none.

1. `fold list`: the name or the title holds "fold" and holds "list".
2. `"list bar"`: holds those words together.
3. `label:core`: carries the label core.
4. `label:core label:p1`: carries both.
5. `label:core,p1`: carries one of them.
6. `-label:core`: does not carry it.
7. `no:label`: carries no label.
8. `has:twin`: is paired with an issue on GitHub.
9. `no:twin is:open -state:inbox,proposed`: open, not paired, and neither in the inbox nor proposed.
10. `twin:acme/work#12`: paired with that issue.
11. `state:todo,"in progress"`: in one of the two states.
12. `is:blocked`: an issue that blocks it is open.
13. `product:1-lantern`, or `product:1`: of that product.
14. `project:3 no:assignee`: of project 3, and assigned to nobody.
15. `assignee:ada OR assignee:grace`: the same as `assignee:ada,grace`.
16. `(label:core OR label:page) is:open`: open, with one of the labels.
17. `NOT (has:twin OR state:inbox)`: neither paired nor in the inbox.
18. `created:>=2026-12-01`: made on or after that day.
19. `updated:2026-12-01..2026-12-21 author:scout`: active in those three weeks, and reported by scout.
20. `parent:412 no:child`: a child of issue 412 that has no children itself.

## The attributes of an issue

`coduck issue list -q FILTER` lists the issues that a filter keeps, and these are the attributes that such a filter
names. Each has a type, which says what its values are and how a value of the filter is compared with them:

- **one of a list**: the issue has one value of a fixed list, and the filter names values of that list.
- **one value**: the issue has one value or none, which is compared whole.
- **several values**: the issue has any number of values, each compared whole, and the condition is true where one
  of them is one of the filter's.
- **things**: the issue names a product, or any number of projects or issues, and the filter names each in full or
  by its id, so that `parent:412` is `parent:412-fix-the-bar`.
- **a day**: the issue has a time, which the filter compares with a day in UTC.
- **properties**: the words that `is:` takes, each true or false of the issue.

An attribute that an issue can be without takes `has:` and `no:`. One that is never empty is refused there.

- `state` (one of a list): the state, one of `inbox`, `proposed`, `todo`, `in progress`, `paused`, `complete` and
  `cancelled`; never empty. `state:todo,"in progress"`.
- `product` (things): the product of the issue; never empty. `product:1-lantern`, or `product:1`.
- `project` (things): each project whose board holds the issue, itself or through an issue that it is a part of, a
  part of a part among them. `project:3`; `no:project` is an issue on no board.
- `label` (several values): its labels. `label:core,p1`; `no:label`.
- `assignee` (several values): who it is assigned to. `assignee:ada`; `no:assignee`.
- `milestone` (one value): its milestone. `milestone:1.12.0`.
- `twin` (one value): the issue on GitHub that it is paired with, as `owner/repo#N`. `twin:acme/work#12`; `no:twin`.
- `author` (one value): who made the issue, the author of the commit that added its file. `author:scout`.
- `parent` (things): each issue that names it among its children. `parent:412`.
- `child` (things): each name that it holds among its children, one that leads to no issue among them.
  `child:414`; `no:child`.
- `blocked-by` (things): each name that it holds as blocking it, of an issue that is open, of one that is closed
  and one that leads to no issue alike. `blocked-by:412`.
- `blocks` (things): each issue that names it as blocking. `blocks:412`.
- `review` (several values): the reviews that it names, each by its whole name, since a review named by its branch
  has no id of its own. `review:1-lantern:fold-the-list`; `has:review`.
- `pull-request` (several values): its pull requests, as `owner/repo#N`. `pull-request:acme/work#7`;
  `has:pull-request`.
- `created` (a day): when its file was added. `created:>=2026-12-01`.
- `updated` (a day): its latest activity, `activity` in a row of `coduck issue list -j`, which a row of the
  Issues list shows under the sort Latest activity: the newest of the last change of its file, the newest comment,
  reply, resolve or reopen on it and the newest file attached to it. `updated:2026-12-01..2026-12-21`.
- `is` (properties): `open` for an issue in one of the first five states, `closed` for one that is `complete` or
  `cancelled`, and `blocked` while an issue that it names in `blocked-by` is open, whatever its own state; never
  empty. `is:open`, `is:blocked`.

A word alone, and words in quotes, are searched in the name of the issue and in its title, each by itself, and in
nothing else of it: no label, no product and no text below the title.

An issue has an author and a time created from the commit that added its file. One that a merge alone brought in
has neither, and no activity until someone comments on it or attaches a file to it; a change of its file gives it
none. So `no:author`, `no:created` and `no:updated` keep such an issue, and so does the negation of a condition on
one of the three, as `-author:scout` and `-created:>=2026-12-01`.

`child:` and `blocked-by:` compare the names that the issue holds and do not look whether an issue of that name is
there. So a child or a blocker whose name leads to no issue still counts: `child:408` and `has:child` keep an issue
that names `408-a-part-that-is-gone` among its children, though there is no such issue. `is:blocked` does look, at
the state of each blocker, and a blocker that leads nowhere blocks nothing. `parent` and `blocks` are read from the
issues that CoDuck can read: what an issue that cannot be read names among its children has no parent by it, and
what it names as blocking it blocks nothing by it.

The command lists exactly what the filter keeps, of every state, the closed ones among them, in the rows and the
order of the list, and with `-j` as JSON:

```sh
coduck issue list -q "label:core no:twin is:open"
```

- An issue that CoDuck cannot read is kept by no filter, the empty one among them, since none of its fields is
  used.
- `-q` stands alone. Beside `-p`, `-s`, `-l` or `-a` it is a usage error, since the filter says all of it: write
  `product:`, `state:` and `label:` in the filter. They do not read a value as those options do: `product:` takes a
  product in full or by its id, as `product:1`, and not by its words alone, as `-p lantern` does, and `label:`
  compares with no regard to case, where `-l` takes the label as it is written. A filter lists the issues of every
  state, so `is:open` leaves the closed ones out.
- `-q` stands once. A second `-q` is a usage error, since one filter says all of it: `-q "label:core label:p1"`
  lists the issues that carry both labels.
- The filter is the argument after `-q`, whatever it starts with, so that one which starts with a minus is written
  as any other: `coduck issue list -q -label:core`, or `-q "-label:core no:twin"`.
- A filter that is refused is a usage error, with exit 2, before anything is read. The words of the refusal stand
  after `-q:` in the line of the error, as `-q: "lable" at 1 is no attribute of an issue: a filter names ...`.

## What is taken from GitHub, and where it differs

Taken from the search of GitHub as it is, so that someone who knows it can guess: `attribute:value`; a blank for
"and"; `AND`, `OR` and parentheses; the minus before a term; `no:` and `has:`; a comma for "one of" and a repeated
term for "both"; quotes around a value with a blank; `is:` for a property; names of attributes in the singular;
`>`, `>=`, `<`, `<=` and `..` on days; no regard to case.

Where it differs, and why:

- The minus and `NOT` negate any term, a group and `no:` too. GitHub keeps `NOT` for words and refuses a minus
  before `no:`. One negation for everything is one node of the tree and one rule to explain.
- An attribute that the kind of thing does not have is an error. GitHub's filter of the items of a project answers
  one that it does not know with no item and no error, which hides a typing mistake.
- For the same reason a word that starts with a letter and holds a colon is always a condition, and is refused
  where what stands before the colon is no name, as `Label:core`.
- A word searches the texts that the kind of thing names for it, as the name and the title, not every text there
  is.
- The order of "and" and `OR` is stated: "and" binds first.
- Not taken: `sort:`, `in:`, `@me`, `*` in a range, a time of day, and days counted from today.

## Errors

A filter is refused before any thing is read, since an error needs the text and the table of attributes alone.
Every refusal is one class, `filters.Invalid`, with the place of what is wrong, counted from 1 in the characters
of the text, and words that name that place. `coduck issue list -q` refuses such a filter as a usage error, with
exit 2 and these words after `-q:`, and the server answers it as a malformed request with the same words: `GET
/api/matching/issues?q=TEXT`, the route by which the page asks which issues a text keeps, answers 400 with
`error`, the words, and `place`, the place.

A text that does not parse is refused with one of these, where `N` stands for the place and `X` for what the
filter holds there:

```
a filter is one line, and this one breaks at N
the character at N is a control character, and a filter holds none but the tab
the character at N is one too many: a filter has at most 1000
the quote at N is never closed; a quote meant as a character stands inside quotes as \"
the backslash at N is followed by neither a quote nor a backslash
the quotes at N hold nothing
the quote at N opens in the middle of a word: text in quotes starts a term or a value; a quote meant as a character stands inside quotes as \"
the character at N goes on right after text in quotes, which ends a term or a value; a quote meant as a character stands inside quotes as \"
a blank is missing before the character at N
the parenthesis at N is never closed
the parenthesis at N closes nothing
the parentheses at N hold nothing
the parenthesis at N is more than 8 deep
X at N has no term before it
X at N has no term after it
the minus at N stands directly before no term
the minus at N negates a negation: a negation that is negated stands in parentheses
NOT at N negates a negation: a negation that is negated stands in parentheses
the colon at N is followed by a blank: a condition goes on right after its colon, and a word with a colon stands in quotes
a value is missing at N, after X
the name of an attribute is missing at N, after X
the quote at N stands after "X", which takes one name, without quotes
"X" at N is no name of an attribute, and "X" takes one name
"X" at N is no name of an attribute, which holds lowercase letters, digits, hyphens and dots alone; a word with a colon stands in quotes
"X" at N does not fit: after the colon stand values with commas between, or one comparison, or one range as a..b
```

`label:` is refused with `a value is missing at 7, after "label:"`, `label:core OR` with `OR at 12 has no term
after it`, and `()` with `the parentheses at 1 hold nothing`. A line break or a control character is refused
first, wherever it stands, and then a text that is too long. After those the parse reads a text from the left and
refuses the first thing it cannot read past, so a later mistake shows once the earlier one is mended: `OR "fold` is
refused for its `OR`, which has no term before it, and not for the quote that is never closed, and `has:Twin"x"`
for `Twin`, which is no name, and not for the quote after it. That a parenthesis is never closed shows only at the
end of the text.

Two mistakes are refused in words that say what to type. A quote meant as a character causes one of three
refusals, and each ends with how it is written: `Say "hello` is refused with `the quote at 5 is never closed; a
quote meant as a character stands inside quotes as \"`, `5" screen` for the quote at 2, which opens in the middle
of a word, and `"Say "hello" on start"`, a title with quotes that was put in quotes as it is, for the character at
7, which goes on right after text in quotes. `"Say \"hello"` is taken. And a word that starts with a letter, its
colon and a blank are one refusal, whatever stands before the colon, since a title and a condition typed with a
blank look alike: `Fix: the bar` and `fix: the bar` are refused with `the colon at 4 is followed by a blank: a
condition goes on right after its colon, and a word with a colon stands in quotes`, `label: core` at 6 and `no:
label` at 3, each before the word is looked at as a name. Without that blank the refusals are those of the name
and of what is missing: `label:` and `fix:` at the end of the text, where a value is on its way, and `Fix:the
bar`, where `Fix` is no name. A word that starts with another character is no condition, so `10: 30` is taken, as
the two words `10:` and `30`.

A text that parses is then held to the table of attributes of its kind, and refused with one of these:

```
"X" at N is no attribute of X: a filter names X
"X" at N is never empty, so has: and no: do not take it
"X" at N is no day: only a day takes >, >=, <, <= and a..b
"X" at N is no value of X: it takes X
"X" at N is no day: a day is written as 2026-12-01
```

The first names the kind of thing and lists its attributes; the fourth lists the values that the attribute takes,
as the states, or the words that `is:` takes, each as a filter writes it, so one with a blank stands in quotes. Of
several such mistakes, the first in the text is the one refused.

A name that nothing holds, as a label that no thing carries, is no error: such a filter keeps nothing.

### In the search field of Issues

The search field above the Issues list takes a filter. Words alone keep the issues whose name or title holds each
of them, as they did before the field took a filter, with one difference: they are compared as every value is, by
case folding, where the page compared them in lower case. So a few letters find each other that did not, as `ß` and
`ss`: `strasse` now finds a title with "Straße", and `ß` every title that holds "ss"; a text with such a letter
finds more than it did and never less. A text that holds anything else of the language, as a condition, text in
quotes, a minus before a term or `OR`, is read as a filter. The page itself reads nothing of the language: it sends
the text to the server as the field holds it, at every change of it, and shows what the server answers. The list
keeps what the text, the state and the facets at the left all keep, and the address holds the text as `q` once the
server took it.

A text that the server refuses is a mistake only once it is finished, and `label:` is on its way to `label:core`.
So nothing changes at first: the rows and the address stay those of the text that was taken last. Once the text
stood unchanged for one second, or at Enter, a note under the field says the refusal:

- the server's words, as `OR at 12 has no term after it`;
- a copy of the text with the character at that place marked, tinted and underlined, or an empty cell where the
  place is past the end of the text, as after `label:`; a click on the copy selects that character in the field;
- whose rows the list still shows, and that a text in quotes is searched for as it is written;
- Put TEXT back, which gives the field the text that was taken last, or Empty the field where the list has no
  text, each as Escape does, and How to filter.

The field then has the border and the sign of a warning, and Pin this view is off, since the rows are not those
of the text. While the note shows, the refusal of each further text takes its place as it comes, and the note goes
when a text is taken. An address whose `q` the server refuses, as a link written by hand, shows the note at once,
no row, and every count 0, and keeps its `q` until a text is taken.

A text that the server could not be asked about is no mistake that anyone knows of: the note says that CoDuck
could not ask, and the field gets no border and no sign of a warning. Such a note says whose rows the list still
shows and nothing of how a filter is written, so it has neither the sentence on quotes nor How to filter. Pin
this view stays on under such a note, unless the text of the list is itself refused, as at an address written by
hand, where it is off whatever the note says. A text
too long for a request, of tens of thousands of characters, is one such: the server cannot read it, so it cannot
say that a filter has at most 1000 characters. An answer that is not the server's, as the page of a proxy in the
place of the names, is one such too, and the page asks again.

An ask that fails never takes the place of an answer. A list that holds what the server answered for its text
keeps that, with its rows, when an ask of the text fails later, says nothing, and asks again with each read. A list
that holds no answer yet, as one opened at an address whose ask fails, is drawn whole all the same: the note
stands at once, with the words of the failure, that no row shows until CoDuck can ask and that it asks again by
itself; no row shows and every count is 0; the field is not marked, and Pin this view stays on. Once the server
answers, the list draws the rows of the text, or the note of its refusal.

The question mark at the right end of the field opens How to filter: ten lines of the language, examples that a
click adds to the field, the names that a condition takes, and the command that prints this page.

A pinned view of Issues holds the text of the field as the address holds it, so a view is pinned with its filter,
and the dialog that pins it shows the text as it is written under the address, which holds it percent encoded. On
Home the list of such a view shows the issues that the list at its address shows: Home asks the server which issues
the text of each view keeps, once for each text and never for a row, when it loads and whenever it reads again
after a change. A view whose text the server refuses, as one pinned before the field took a filter, with words
that are no filter now, holds no issue: its heading says "filter refused", and in the place of its rows stand the
server's words, the copy of the text with the place marked, and how to mend it, in two steps that keep its name:
open the view and unpin it there with Pinned, then mend the text and pin it again. Pinned stays on over a refused
text for that: it unpins the view whose filters the rows show, which a text in the field does not change, so only
Pin this view is off for a refused text. A view whose ask fails fails no read of Home: it keeps the rows of what
Home read for its text before, and where Home read nothing for that text its heading says "not read", in the place
of its rows stand the
words of the failure and that Home asks again by itself, and every other list is drawn and follows every change.

A filter of up to 1000 characters can make a query longer than the 2000 characters that a pinned view holds, since
an address writes a quote, a colon or a comma as three characters. Pin this view is off for such a text, its
title saying how long the query is, so that nobody fills in a dialog to be refused.

The field of the inbox takes a filter by the same rules, with the same note, times and help. A few things differ
there, since the inbox is worked through by its keys: Enter leaves the field once its text is taken, and stays in
it on a text that is refused; Escape puts the text of the list back or empties the field, as on Issues, and then
leaves the field; the note stands under the row of the field and of the filters chosen; and where a text keeps no
issue of the inbox, the empty list says so. The inbox opened at an address whose ask fails is drawn whole, as
Issues is, its empty list saying why.

## Limits

- A filter is one line. A line feed or a carriage return anywhere in it is refused, and so is every other control
  character but the tab.
- A filter has at most 1000 characters.
- Parentheses stand at most 8 deep inside each other.
- An empty filter, and one of blanks alone, keeps every thing that CoDuck can read.
- The limits hold for a tree as they hold for a text: a tree whose text would be longer or deeper is no tree of a
  filter, and is refused where it is read from its JSON form and where it is held to a table. That holds for a
  tree that code joined of two filters too, each of which keeps the limits: the two together may not.

## The tree

The parse makes one tree of four kinds of node. As JSON, the filter

```
label:core,p1 no:twin (fold OR created:>=2026-12-01)
```

is the tree

```json
{"and": [
  {"attribute": "label", "op": "=", "values": ["core", "p1"]},
  {"not": {"attribute": "twin", "op": "has"}},
  {"or": [{"attribute": "text", "op": "holds", "values": ["fold"]},
          {"attribute": "created", "op": ">=", "values": ["2026-12-01"]}]}
]}
```

- `and` and `or` hold a list of nodes, `not` holds one node, and a condition holds an `attribute`, an `op` and its
  `values`.
- The operators are `=`, which is true of one of its values, `has`, which has no `values`, `holds`, the search of
  the text, and the comparisons `<`, `<=`, `>` and `>=`, each with one value.
- Nothing of the text needs a node of its own: `no:x` is `not` of `has`; a range `a..b` is the `and` of `>=` and
  `<=`; a word is a condition on the attribute `text`, which no filter names; and `is:open` is a condition on the
  attribute `is`.
- The values of a condition are those of the text, as typed and in their order: `label:Core,core` holds both, and
  `label:core,core` holds `core` twice. The walk folds the case of a value, not the parse.
- An `and` and an `or` hold two nodes or more. The one exception is the `and` of no node, which is the whole tree
  of an empty filter. What is none of this is no tree, and is refused where it is read or made.
- A tree is written back as text in one form: one blank between the terms of an `and`, ` OR ` between those of an
  `or`, a minus for `not` and `no:` for `not` of `has`, `a..b` for the `and` of `>=` and `<=` on one attribute,
  parentheses only where the tree needs them, and quotes only where a word or a value needs them. The parse reads
  that text back as the same tree. The text of a tree that was parsed is never longer than the text it was parsed
  from, so it keeps the limits. So code can build a filter as a tree and hand it out as text, as long as that text
  keeps the limits.

The GitHub sync builds one. The link that `coduck gh sync plan` and `coduck gh sync setup` print to CoDuck's page
is the Issues list with a filter in `q` and every state: a tree made of the sync config (`syncrun.without_twin`)
and written as text, which keeps the local issues that a sync run would create twins from, as
`no:twin product:2-client -state:inbox,proposed label:shared`. A sync config that selects no local issue gets no
such link, and no filter that keeps nothing is written for it; neither does one whose tree has no text within the
limits. The language says three rules of a sync config more widely than the sync reads them: a project, which a
filter keeps also for a part of an issue on the board; `since`, which becomes `updated:>=DAY`, the latest activity;
and a milestone, which a filter compares without regard to case. The plan then counts what the list shows too
many, and, since the Issues list leaves out the inbox whatever its filter keeps, what it does not show of the inbox
(see [the page on the sync](sync.md#a-sync-run)).

## The cases

The cases that CoDuck's parse, its writer and its list of issues are tested on ship with the package as a file of
data, `stored/filter/1/cases.json`, so that another reader of the language can be held to them: in CoDuck's
repository the folder is `src/coduck/stored/filter/1/`.

The file is one JSON object with `format`, the number 1, `world` and `cases`. Each of `cases` has a `name`, which
says what the case shows, a `text`, the filter, and then one of two:

- `tree`, the tree that the text parses to, in the JSON form above, and `canonical`, the text that the tree is
  written back as;
- `error`, for a text that does not parse, with its `place`, counted from 1, and its `words`.

So `error` says one thing to every reader: the parse refuses the text. A case with a `tree` holds one part more,
after its `canonical`, which says what the table of an issue makes of the filter:

- `issues`: the names of the issues of the world that the filter keeps, in the order of their names;
- `refused`, in the place of `issues`: the `place` and the `words` with which the check refuses a text that
  parses, as `lable:bug` for an attribute that an issue does not have. Such a case keeps its `tree` and its
  `canonical`, since the parse takes the text.

The twenty examples of this page are cases, each under its number.

`world` holds the things that the filters are answered for, an object of three lists:

- `products`, each a `name` and a `title`;
- `projects`, each with its `name`, its `title`, its `product`, its `state` and `issues`, the issues of its board;
- `issues`, each with its `name`, its `title`, its `product` and its `state`, then the fields of its header that it
  holds, under their names there, `labels`, `assignees`, `milestone`, `twin`, `children`, `blocked-by`,
  `pull-requests` and `reviews`, and last its `author` and the times `created` and `updated`, its latest activity,
  each in UTC to the second. An issue holds all three or none: one without them has no author, no time created
  and no activity, as an issue that a merge alone brought in.

What a filter reads and the world does not say follows from it: the parents of an issue and what it blocks, the
projects whose board holds it, and whether it is open or blocked. The world is small: two products, one project and
fourteen issues, among them a twin on two, assignees, two milestones, a child of a child on the board, a blocker
that is open and one that is closed, an issue whose child and whose blocker lead to no issue, one without an
author, a time created and an activity, labels that differ only in case, and issues made and last active in the
first and the last second of a day.

The cases hold each attribute with a value, with `has:` and with `no:`, a condition on a value that is not there
with its negation, every comparison of a day at its edges, a thing in full and by its id, and a value in other
case. Two rules they do not hold, since the world has no value for them, and a reader is tested on these apart: that
a milestone is compared with no regard to case, the milestones of the world holding no letter; and that a label, a
milestone, a twin and a pull request are compared whole where one starts as the name of a thing does, with an id
and a hyphen, which none of the world does. Nor does the world hold an issue that cannot be read, or one with two
projects, two parents, two reviews or two pull requests.

A reader that keeps its issues elsewhere, as in a database, loads the world into its own store. CoDuck's tests make
a state repository of it: the first commit holds the products and the project, then the file of each issue is added
by a commit of its `author` at its time `created`, and an issue whose `updated` is later gains a text in a commit
at that time, so that the history gives each issue its author, its day of creation and its day of activity. The
issue without the three comes last, in a merge that brings its file in, which gives it none of them.

## A filter as a query

CoDuck keeps issues in files and answers a filter by the walk. A backend that keeps them in a database would answer
the same tree with a query, and the language is made so that it can: it asks for no code to run over every issue
when a filter is answered. What a query needs of CoDuck's code is written before, when an issue or a board changes:
the folded copy of each value and the id that a name starts with, beside the value, and the time of the latest
activity of an issue, which a comment on it and a file attached to it move too. CoDuck has no backend of that kind.
A test stands in its place, so that the language still translates when an attribute or an operator is added: in
CoDuck's repository, `tests/oracle/test_filter_queries.py` makes one `SELECT` with its parameters of the tree of
every case that keeps issues (`tests/filterqueries.py`), runs it over the world of the cases, loaded into tables,
and holds the answer to the issues that the case names and to what the walk keeps of the same world. SQLite stands
for a database.

The tables are `issues`, a row for each issue with its state, its product, its milestone, its twin, its author and
its two times; `labels` and `assignees`, a row for each of an issue; `relations`, a row for each child, blocker,
review and pull request that an issue names, with its kind; and `boards`, a row for each issue that a project names.
A row holds what one file says, of an issue or of a project, with the author and the times of the issue: no table
holds what follows from several files, as the parents of an issue, what it blocks or the boards above it, which a
query joins. What a query keeps of the walk, and how:

- **A condition is never unknown.** To SQL, a comparison with a value that is not there is neither true nor false,
  and neither is its negation, so `-milestone:1.12.0` would lose every issue without a milestone. A comparison of a
  column of the row of the issue that can be empty is therefore guarded by `IS NOT NULL`. Several values are an
  `EXISTS` over their rows, which is true or false whatever the rows hold, so a comparison inside it needs no guard:
  a row of which it is unknown is not taken, as a child whose name starts with no id where a filter asks for an id.
  "and", `OR` and the negation are then `AND`, `OR` and `NOT` as they are.
- **The database folds nothing.** Beside each value as written stands the value folded by CoDuck's one function,
  and a query compares that column with a parameter folded the same way. No value stands in the text of a query.
- **A thing by its full name or its id.** The id that a name starts with stands in a column beside the name, so
  that the database reads no id out of a text. A child and a blocker are compared as the names that the issue
  holds, with no join to the issues, since a name that leads to no issue still counts.
- **A project through the parents** is one recursive query, of each issue with everything that it is a part of,
  joined to the boards. It is the one such closure that the language asks for.
- **A day** is a comparison of a time in seconds with the start of a day in UTC, or of the day after. The two times
  are whole numbers of 64 bits, `BIGINT` in the tables.
- **A word** is a search of the folded name and of the folded title for the characters as they are, by the function
  `instr` and by no pattern, in which a percent sign and an underscore would stand for other characters. It is a
  search inside a text and no comparison of a value, so it is where a backend may want a text index of its own.

What the test does not prove:

- That a backend exists or how it is built. Nothing in CoDuck writes such tables, and nothing keeps the folded
  values, the ids and the time of the latest activity, which is a column here, current while issues change.
- That another database takes the queries and answers them alike: the test runs them on SQLite alone. In the
  queries, the search of a word is a function that has another name elsewhere, `instr` here and `strpos` in
  PostgreSQL, and the mark of a parameter, `?` here, is that of the driver. Of the database, two things must hold.
  It compares two texts by their characters, as SQLite does unless a column is given another collation: one that
  compares with no regard to case or to accents folds after all, and keeps issues that the walk does not. And it
  holds a time in 64 bits: an `INTEGER`, which is that wide in SQLite, is 32 bits in PostgreSQL and in DuckDB, where
  the seconds of a day after 2038 do not fit.
- How fast a query is. The world has fourteen issues, and the test looks at no index and no plan.
- What a backend does with an issue that CoDuck cannot read, which the walk keeps out of every filter: the tables
  have no row for one.
- The order of a list, which is no part of a filter: a query says which issues, in no order.
