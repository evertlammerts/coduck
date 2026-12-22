# The filter language

A filter is one line of text that says which things of a kind a list shows: `label:core no:twin is:open` keeps the
issues that carry the label core, have no twin and are open. This page is the specification of that language: its
grammar, what a filter means, the errors, the limits, and the tree that a filter is parsed into. No command and no
list takes a filter yet. This is version 1.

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
- **A colon.** A word that starts with a letter and holds a colon is a condition, and what stands before its
  first colon must be a name, whatever it holds: `fold,x:y` is refused, since `fold,x` is no name. Any other word
  may hold colons: `10:30`. After the first colon of a condition, a colon is a character of the value:
  `review:1-lantern:fold-the-list`.
- **A comma** after the colon of a condition stands between two values, with a value on each side of it:
  `label:core,` is refused, since a comma promises a value. Anywhere else a comma is a character of a word, so
  that a title can be searched for as it is written: `fix, the bar` is the three words `fix,`, `the` and `bar`.
- **Dots.** Two dots after a value make a range, and three dots in a row there are refused, since `a...b` could be
  read in two ways. One dot is a character of a value: `milestone:1.12.0`.

Which attributes a kind of thing has, which of them can be empty, which values a state takes and which words
`is:` takes are no part of the grammar. They are a table of that kind, which the check holds a filter to.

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

Twenty filters, written for issues. The names of the attributes are those that a list of issues is to take; the
language itself fixes none.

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
of the text, and words that name that place. It is made so that a command can refuse such a filter as a usage
error, and the server can answer it as a malformed request, both with these words.

A text that does not parse is refused with one of these, where `N` stands for the place and `X` for what the
filter holds there:

```
a filter is one line, and this one breaks at N
the character at N is a control character, and a filter holds none but the tab
the character at N is one too many: a filter has at most 1000
the quote at N is never closed
the backslash at N is followed by neither a quote nor a backslash
the quotes at N hold nothing
the quote at N opens in the middle of a word: text in quotes starts a term or a value
the character at N goes on right after text in quotes, which ends a term or a value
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

## Limits

- A filter is one line. A line feed or a carriage return anywhere in it is refused, and so is every other control
  character but the tab.
- A filter has at most 1000 characters.
- Parentheses stand at most 8 deep inside each other.
- An empty filter, and one of blanks alone, keeps all.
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

## The cases

The cases that CoDuck's parse and its writer are tested on ship with the package as a file of data,
`stored/filter/1/cases.json`, so that another reader of the language can be held to them: in CoDuck's repository
the folder is `src/coduck/stored/filter/1/`.

The file is one JSON object with `format`, the number 1, and `cases`. Each of `cases` has a `name`, which says what
the case shows, a `text`, the filter, and then one of two:

- `tree`, the tree that the text parses to, in the JSON form above, and `canonical`, the text that the tree is
  written back as;
- `error`, for a text that does not parse, with its `place`, counted from 1, and its `words`.

So `error` says one thing to every reader: the parse refuses the text.

The twenty examples of this page are cases, each under its number.

Three parts have their names and their places now and are not in the file yet. They come with the first list that
takes a filter, and no case that is there changes for them:

- `world`, beside `cases`: the things of a kind that the filters are answered for. Its form, a list or an object,
  comes with it; nothing fixes it yet.
- `issues`, in a case after its `canonical`: the names of the things of the world that the filter keeps, in the
  order of their names.
- `refused`, in a case after its `canonical` and in the place of `issues`: the `place` and the `words` with which
  the check refuses a text that parses, as `lable:bug` for an attribute that an issue does not have. Such a case
  keeps its `tree` and its `canonical`, since the parse takes the text.
