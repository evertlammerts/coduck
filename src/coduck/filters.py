"""The filter language, rules 958 to 963: one line of text that says which things of a kind a list shows, as
`label:core no:twin is:open`. The parse makes a tree of four kinds of node of the text and knows no attribute
(`parsed`); a tree has a JSON form (`as_json`, `tree_of`) and one text, which the parse reads back as the same
tree (`written`); the check holds a tree to the table of the attributes of a kind of thing (`Table`, `checked`);
and the walk answers a checked tree for one thing, given a function that reads one attribute of that thing
(`matches`). Every refusal is an `Invalid`, with its place in the text.

The module is pure: it runs no git and reads no file, no clock and no setting, and of CoDuck's modules it imports
`common` alone, for the refusal that a request answers as malformed and for the control characters, which no value
of CoDuck holds. `docs/filters.md` is the specification of the language, and `stored/filter/1/cases.json` holds
the cases it is tested on."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date

from coduck import common

# Rule 958: the limits of a filter, in characters and in parentheses inside each other.
LENGTH = 1000
DEPTH = 8
# The text of a tree keeps DEPTH only where its nodes stand no deeper than this: an or, an and and a not stand
# inside each other without a parenthesis, each parenthesis lets three more, and a range or a no: under the last
# not is two.
NESTED = 3 * (DEPTH + 1) + 2
NAME = re.compile(r"[a-z][a-z0-9.-]*")
# The attribute of a search of the text, which no filter names, and the two words before a colon that ask whether
# an attribute is there.
TEXT = "text"
PRESENCE = ("has", "no")
EQUALS, HAS, HOLDS = "=", "has", "holds"
# The longer of two that start alike stands first, so that a read takes >= before >.
COMPARISONS = (">=", "<=", ">", "<")
OPERATORS = (EQUALS, HAS, HOLDS, *COMPARISONS)
KEYWORDS = ("AND", "OR", "NOT")
# Rule 961: the types of an attribute: one value of a fixed list, as a state; one value; several values in no
# order; one thing or several, each named in full or by its id; a time, which a filter compares with a day; and
# the properties that is: takes, each true or false of a thing.
CHOICE, ONE, SET, THING, DAY, PROPERTIES = "choice", "one", "set", "thing", "day", "properties"
TYPES = (CHOICE, ONE, SET, THING, DAY, PROPERTIES)
A_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
EPOCH = date(1970, 1, 1).toordinal()
SECONDS_OF_A_DAY = 86400
# The id that a name starts with, which repeats issues.LEADING_ID, since issues stands after this module.
ID = re.compile(r"([a-z]*(?:0|[1-9][0-9]*))(?=-|$)")
END = "end"
TERM = "term"
NO_TREE = "this is no tree of a filter: "
TOO_DEEP = f"its text has parentheses more than {DEPTH} deep"
# Text in quotes as the writer writes it, in which a parenthesis is a character.
QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
A_NODE_IS = "a node is an and or an or of a list of nodes, a not of one node, or a condition of an attribute, an operator and its values, each of them text"
UNFIT = "does not fit: after the colon stand values with commas between, or one comparison, or one range as a..b"
# What ends the words of each refusal that a quote meant as a character causes.
AS_A_CHARACTER = '; a quote meant as a character stands inside quotes as \\"'

# What a reader gives of one attribute of a thing: one text or several, a time in seconds since the epoch, or
# None where the thing has none.
Read = Callable[[str], str | float | Iterable[str] | None]


class Invalid(common.Malformed):
    """A filter that is refused, rule 962: the place of what is wrong in its text, counted from 1, and the words,
    which name that place. A tree that is none has no text, and its place is 0."""

    def __init__(self, place: int, words: str) -> None:
        super().__init__(words)
        self.place = place
        self.words = words


@dataclass(frozen=True)
class Condition:
    """Rule 959: an attribute, an operator and its values. `=` holds one value or more and is true of one of them,
    `has` holds none, a comparison holds one, and `holds`, the search of the text, one on the attribute `text`.
    `at` is the place where the text names the attribute and `places` that of each value, both left out of a
    comparison of two trees; a condition that no text was read to has neither."""

    attribute: str
    op: str
    values: tuple[str, ...] = ()
    at: int = field(default=0, compare=False)
    places: tuple[int, ...] = field(default=(), compare=False)

    def __post_init__(self) -> None:
        if not NAME.fullmatch(self.attribute) or self.attribute in PRESENCE:
            raise Invalid(0, f'{NO_TREE}"{self.attribute}" is no name of an attribute')
        if self.op not in OPERATORS:
            raise Invalid(0, f'{NO_TREE}"{self.op}" is no operator: those are {listed(OPERATORS)}')
        if self.op == HOLDS and self.attribute != TEXT:
            raise Invalid(0, f'{NO_TREE}"{HOLDS}" searches the text, and "{self.attribute}" is an attribute')
        count = len(self.values)
        takes = ("one value or more", count >= 1) if self.op == EQUALS else ("no value", count == 0) if self.op == HAS else ("one value", count == 1)
        if not takes[1]:
            raise Invalid(0, f'{NO_TREE}"{self.op}" takes {takes[0]}, and here are {count}')
        if not all(value and _unheld(value) is None for value in self.values):
            raise Invalid(0, f"{NO_TREE}a value holds a character or more, and no control character but the tab")


@dataclass(frozen=True)
class And:
    """Rule 959: true where every node is. It holds two nodes or more, or none as the whole of an empty filter,
    which keeps all."""

    nodes: tuple[Node, ...]

    def __post_init__(self) -> None:
        if len(self.nodes) == 1:
            raise Invalid(0, f"{NO_TREE}an and of one node is that node")
        _parts(self.nodes)


@dataclass(frozen=True)
class Or:
    """Rule 959: true where one node is. It holds two nodes or more."""

    nodes: tuple[Node, ...]

    def __post_init__(self) -> None:
        if len(self.nodes) < 2:
            raise Invalid(0, f"{NO_TREE}an or holds two nodes or more")
        _parts(self.nodes)


@dataclass(frozen=True)
class Not:
    """Rule 959: true where its node is not."""

    node: Node

    def __post_init__(self) -> None:
        _parts((self.node,))


Node = And | Or | Not | Condition


def _parts(nodes: tuple[Node, ...]) -> None:
    if any(isinstance(node, And) and not node.nodes for node in nodes):
        raise Invalid(0, f"{NO_TREE}an and of no node is a whole filter, the empty one, and no part of another")


def _unheld(text: str) -> int | None:
    """Where a text first holds a character that no filter holds, counted from 0: a control character other than
    the tab, which is a blank; None where it holds none."""
    return next((found.start() for found in common.CONTROL.finditer(text) if found[0] != "\t"), None)


def all_of(nodes: Iterable[Node]) -> Node:
    """The tree that is true where every one of the nodes is: the node itself where there is one, and the empty
    filter where there is none."""
    held = tuple(nodes)
    return held[0] if len(held) == 1 else And(held)


def any_of(nodes: Iterable[Node]) -> Node:
    """The tree that is true where one of the nodes is: the node itself where there is one. Of no node there is no
    such tree, since no filter keeps nothing."""
    held = tuple(nodes)
    return held[0] if len(held) == 1 else Or(held)


def conditions(tree: Node) -> Iterator[Condition]:
    """The conditions of a tree in the order of its text."""
    if isinstance(tree, Condition):
        yield tree
    else:
        for node in (tree.node,) if isinstance(tree, Not) else tree.nodes:
            yield from conditions(node)


def listed(words: Sequence[str]) -> str:
    """Words as a sentence lists them: `a`, `a and b`, `a, b and c`."""
    return " and ".join(part for part in (", ".join(words[:-1]), *words[-1:]) if part)


def folded(value: str) -> str:
    """Rule 963: what a value is compared by, so that no comparison regards the case of a letter."""
    return value.casefold()


def day_start(value: str) -> int | None:
    """The start of the day written as 2026-12-01, midnight in UTC, in seconds since the epoch; None for a text
    that is no day."""
    if not A_DAY.fullmatch(value):
        return None
    try:
        return (date.fromisoformat(value).toordinal() - EPOCH) * SECONDS_OF_A_DAY
    except ValueError:
        return None


def id_of(name: str) -> str | None:
    """The id that the name of a thing starts with, as 412 of 412-fix-the-bar; None where it starts with none."""
    found = ID.match(name)
    return found[1] if found else None


def as_json(tree: Node) -> dict:
    """Rule 959: a tree as JSON: `{"and": [...]}`, `{"or": [...]}`, `{"not": {...}}`, and for a condition
    `{"attribute", "op", "values"}`, without `values` where the operator is `has`."""
    if isinstance(tree, Condition):
        return {"attribute": tree.attribute, "op": tree.op} | ({} if tree.op == HAS else {"values": list(tree.values)})
    if isinstance(tree, Not):
        return {"not": as_json(tree.node)}
    return {"and" if isinstance(tree, And) else "or": [as_json(node) for node in tree.nodes]}


def _node(data: object, deep: int) -> Node:
    """The node that a JSON value is the form of, `deep` nodes down from the whole."""
    if deep > NESTED:
        raise Invalid(0, NO_TREE + TOO_DEEP)
    if isinstance(data, dict):
        keys = sorted(str(key) for key in data)
        held = data.get("and", data.get("or"))
        if keys in (["and"], ["or"]) and isinstance(held, list):
            return (And if keys == ["and"] else Or)(tuple(_node(one, deep + 1) for one in held))
        if keys == ["not"] and isinstance(data["not"], dict):
            return Not(_node(data["not"], deep + 1))
        values = data.get("values", [])
        texts = isinstance(data.get("attribute"), str) and isinstance(data.get("op"), str) and isinstance(values, list) and all(isinstance(value, str) for value in values)
        if texts and keys == (["attribute", "op"] if data["op"] == HAS else ["attribute", "op", "values"]):
            return Condition(data["attribute"], data["op"], tuple(values))
    raise Invalid(0, NO_TREE + A_NODE_IS)


def tree_of(data: object) -> Node:
    """Rule 959: the tree that a JSON value is the form of; what is none is refused, with the place 0, and so is a
    tree whose text breaks the limits of a filter."""
    tree = _node(data, 1)
    _within(tree)
    return tree


@dataclass(frozen=True)
class _Token:
    """A piece of a filter: a parenthesis, a minus, one of AND, OR and NOT, a term with its node, or the end; and
    its place, counted from 1."""

    kind: str
    at: int
    node: Node | None = None


def _upto(text: str, at: int, stops: str = "") -> int:
    """Where the run of characters from `at` ends: at a blank, at a parenthesis, at one of `stops`, or at the end
    of the text."""
    while at < len(text) and not (text[at].isspace() or text[at] in "()" or text[at] in stops):
        at += 1
    return at


def _quoted(text: str, at: int) -> tuple[str, int]:
    """The text in the quotes that open at `at`, and where what follows its closing quote starts."""
    held = []
    n = at + 1
    while n < len(text) and text[n] != '"':
        if text[n] != "\\":
            held.append(text[n])
            n += 1
        elif n + 1 == len(text):
            break
        elif text[n + 1] in '"\\':
            held.append(text[n + 1])
            n += 2
        else:
            raise Invalid(n + 1, f"the backslash at {n + 1} is followed by neither a quote nor a backslash")
    if n >= len(text) or text[n] != '"':
        raise Invalid(at + 1, f"the quote at {at + 1} is never closed{AS_A_CHARACTER}")
    if not held:
        raise Invalid(at + 1, f"the quotes at {at + 1} hold nothing")
    return "".join(held), n + 1


def _ended(text: str, at: int) -> None:
    """Text in quotes ends a term or a value: a blank, a parenthesis or the end follows it."""
    if _upto(text, at) != at:
        raise Invalid(at + 1, f"the character at {at + 1} goes on right after text in quotes, which ends a term or a value{AS_A_CHARACTER}")


def _in_a_word(at: int) -> Invalid:
    return Invalid(at + 1, f"the quote at {at + 1} opens in the middle of a word: text in quotes starts a term or a value{AS_A_CHARACTER}")


def _value(text: str, at: int, after: str) -> tuple[str, int]:
    """The value of a condition that starts at `at`, bare or in quotes, and where it ends; `after` is what it
    follows, for the words of a value that is missing."""
    if text.startswith('"', at):
        return _quoted(text, at)
    end = _upto(text, at, '",')
    if (range_at := text.find("..", at, end)) != -1:
        end = range_at
    if end == at:
        raise Invalid(at + 1, f"a value is missing at {at + 1}, after {after}")
    if text[at] in "<>":
        raise Invalid(at + 1, f'"{_comparison(text, at)}" at {at + 1} {UNFIT}')
    if text.startswith('"', end):
        raise _in_a_word(end)
    return text[at:end], end


def _comparison(text: str, at: int) -> str | None:
    return next((op for op in COMPARISONS if text.startswith(op, at)), None)


def _condition(text: str, start: int, name: str, at: int) -> tuple[Node, int]:
    """The node of the term that names an attribute at `start` and goes on after its colon at `at`, and where the
    term ends."""
    if name in PRESENCE:
        end = _upto(text, at, '"')
        named = text[at:end]
        quoted = text.startswith('"', end)
        if not named and not quoted:
            raise Invalid(at + 1, f'the name of an attribute is missing at {at + 1}, after "{name}:"')
        if named and (not NAME.fullmatch(named) or named in PRESENCE):
            raise Invalid(at + 1, f'"{named}" at {at + 1} is no name of an attribute, and "{name}:" takes one name')
        if quoted:
            raise Invalid(end + 1, f'the quote at {end + 1} stands after "{name}:", which takes one name, without quotes')
        there = Condition(named, HAS, (), at + 1)
        return (there if name == HAS else Not(there)), end
    op = _comparison(text, at)
    after = f'"{name}:"' if op is None else f'"{op}"'
    at += len(op or "")
    values: list[str] = []
    places: list[int] = []
    joins: list[str] = []
    while True:
        places.append(at + 1)
        value, at = _value(text, at, after)
        values.append(value)
        join = "," if text.startswith(",", at) else ".." if text.startswith("..", at) else None
        if join is None:
            break
        dots = text.startswith("...", at)
        if op is not None or ".." in joins or (join == ".." and joins) or dots:
            raise Invalid(at + 1, f'"{"..." if dots else join}" at {at + 1} {UNFIT}')
        joins.append(join)
        after = "the comma" if join == "," else '".."'
        at += len(join)
    _ended(text, at)
    if op is not None:
        return Condition(name, op, (values[0],), start + 1, (places[0],)), at
    if joins == [".."]:
        return And((Condition(name, ">=", (values[0],), start + 1, (places[0],)), Condition(name, "<=", (values[1],), start + 1, (places[1],)))), at
    return Condition(name, EQUALS, tuple(values), start + 1, tuple(places)), at


def _names(word: str) -> bool:
    """Whether a bare term names an attribute and so is a condition, which the parse and the writer decide by this
    one test: it starts with a letter and holds a colon."""
    return word[0].isalpha() and ":" in word


def _term(text: str, at: int) -> tuple[_Token, int]:
    """The token that starts at `at`, where no blank, parenthesis or minus stands, and where it ends: text in
    quotes, a condition, one of AND, OR and NOT, or a word. A word that would be a condition, whose one colon is
    its last character and which a blank follows, is refused at that colon before its name is looked at: a title
    as `Fix: the bar` and a condition typed with a blank are one mistake, whatever stands before the colon."""
    if text[at] == '"':
        value, end = _quoted(text, at)
        _ended(text, end)
        return _Token(TERM, at + 1, Condition(TEXT, HOLDS, (value,), at + 1, (at + 1,))), end
    end = _upto(text, at, '"')
    word = text[at:end]
    if _names(word):
        name = word[: word.index(":")]
        if word == f"{name}:" and text[end : end + 1].isspace():
            raise Invalid(end, f"the colon at {end} is followed by a blank: a condition goes on right after its colon, and a word with a colon stands in quotes")
        if not NAME.fullmatch(name):
            raise Invalid(at + 1, f'"{name}" at {at + 1} is no name of an attribute, which holds lowercase letters, digits, hyphens and dots alone; a word with a colon stands in quotes')
        node, end = _condition(text, at, name, at + len(name) + 1)
        return _Token(TERM, at + 1, node), end
    if text.startswith('"', end):
        raise _in_a_word(end)
    return (_Token(word, at + 1) if word in KEYWORDS else _Token(TERM, at + 1, Condition(TEXT, HOLDS, (word,), at + 1, (at + 1,)))), end


def _tokens(text: str) -> Iterator[_Token]:
    """The tokens of a filter in their order, the end last. A token is read as the parse asks for it, so that of
    several things wrong the one refused is the one that a read from the left meets first. Two terms stand apart
    by a blank: only a parenthesis that opens and a minus stand directly before what follows them, and only a
    parenthesis that closes directly after what it follows."""
    at = 0
    before = "("
    while True:
        ended = at
        while at < len(text) and text[at].isspace():
            at += 1
        if at == len(text):
            break
        if at == ended and before not in ("(", "-") and text[at] != ")":
            raise Invalid(at + 1, f"a blank is missing before the character at {at + 1}")
        if text[at] in "()":
            token, at = _Token(text[at], at + 1), at + 1
        elif text[at] == "-":
            if _upto(text, at + 1) == at + 1 and not text.startswith("(", at + 1):
                raise Invalid(at + 1, f"the minus at {at + 1} stands directly before no term")
            token, at = _Token("-", at + 1), at + 1
        else:
            token, at = _term(text, at)
        before = token.kind
        yield token
    yield _Token(END, len(text) + 1)


class _Parse:
    """The parse of the tokens of one filter by its grammar, one token ahead."""

    def __init__(self, text: str) -> None:
        self.tokens = _tokens(text)
        self.next = next(self.tokens)
        self.depth = 0

    def take(self) -> _Token:
        taken = self.next
        if taken.kind != END:
            self.next = next(self.tokens)
        return taken

    def starts(self) -> bool:
        return self.next.kind in ("(", "-", "NOT", TERM)

    def whole(self) -> Node:
        if self.next.kind == END:
            return And(())
        tree = self.either()
        if self.next.kind != END:
            raise Invalid(self.next.at, f"the parenthesis at {self.next.at} closes nothing")
        return tree

    def either(self) -> Node:
        nodes = [self.both()]
        while self.next.kind == "OR":
            self.joined(self.take())
            nodes.append(self.both())
        return any_of(nodes)

    def both(self) -> Node:
        nodes = [self.negated()]
        while self.next.kind == "AND" or self.starts():
            if self.next.kind == "AND":
                self.joined(self.take())
            nodes.append(self.negated())
        return all_of(nodes)

    def joined(self, word: _Token) -> None:
        if not self.starts():
            raise Invalid(word.at, f"{word.kind} at {word.at} has no term after it")

    def negated(self) -> Node:
        if self.next.kind not in ("-", "NOT"):
            return self.atom()
        sign = self.take()
        if self.next.kind in ("-", "NOT"):
            second = "the minus" if self.next.kind == "-" else "NOT"
            raise Invalid(self.next.at, f"{second} at {self.next.at} negates a negation: a negation that is negated stands in parentheses")
        if self.next.kind not in ("(", TERM):
            raise Invalid(sign.at, f"the minus at {sign.at} stands directly before no term" if sign.kind == "-" else f"NOT at {sign.at} has no term after it")
        return Not(self.atom())

    def atom(self) -> Node:
        token = self.next
        if token.kind in ("AND", "OR"):
            raise Invalid(token.at, f"{token.kind} at {token.at} has no term before it")
        if token.kind not in ("(", TERM):
            raise Invalid(token.at, f"the parenthesis at {token.at} closes nothing")
        if token.kind == "(" and self.depth == DEPTH:
            raise Invalid(token.at, f"the parenthesis at {token.at} is more than {DEPTH} deep")
        self.take()
        if token.node is not None:
            return token.node
        if self.next.kind == ")":
            raise Invalid(token.at, f"the parentheses at {token.at} hold nothing")
        self.depth += 1
        tree = None if self.next.kind == END else self.either()
        if tree is None or self.next.kind != ")":
            raise Invalid(token.at, f"the parenthesis at {token.at} is never closed")
        self.take()
        self.depth -= 1
        return tree


def parsed(text: str) -> Node:
    """Rule 958: the tree of a filter, by the grammar of `docs/filters.md`; the parse knows no attribute. A text
    of more than one line, with a control character other than the tab, of more than LENGTH characters or with
    parentheses more than DEPTH deep is refused, as is one that the grammar does not take, each with its place; an
    empty one is the and of no node, which keeps all."""
    unheld = _unheld(text)
    if unheld is not None:
        broken = text[unheld] in "\n\r"
        raise Invalid(unheld + 1, f"a filter is one line, and this one breaks at {unheld + 1}" if broken else f"the character at {unheld + 1} is a control character, and a filter holds none but the tab")
    if len(text) > LENGTH:
        raise Invalid(LENGTH + 1, f"the character at {LENGTH + 1} is one too many: a filter has at most {LENGTH}")
    return _Parse(text).whole()


def _bare(text: str) -> bool:
    """Whether a text holds only what a bare word may hold."""
    return not any(char.isspace() or char in '"()' for char in text)


def _in_quotes(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _as_word(text: str) -> str:
    """A text to search for, in quotes where the parse would read it bare as something else."""
    bare = _bare(text) and text[0] != "-" and text not in KEYWORDS and not _names(text)
    return text if bare else _in_quotes(text)


def _as_value(text: str, before: str = "", after: str = "") -> str:
    """A value, in quotes where the parse would read it bare as something else, by itself or with what stands
    directly `before` or `after` it: an equals sign after < or > would be read as a part of the comparison, and a
    dot beside the two dots of a range would make three in a row."""
    bare = _bare(text) and "," not in text and ".." not in text and text[0] not in "<>"
    joined = (before in ("<", ">") and text[0] == "=") or (before == ".." and text[0] == ".") or (after == ".." and text[-1] == ".")
    return text if bare and not joined else _in_quotes(text)


def _range(node: Node) -> str | None:
    """The text of a range a..b, which is the and of >= and <= on one attribute, in that order; None for any
    other node."""
    if isinstance(node, And) and len(node.nodes) == 2:
        first, last = node.nodes
        if isinstance(first, Condition) and isinstance(last, Condition) and (first.op, last.op) == (">=", "<=") and first.attribute == last.attribute:
            return f"{first.attribute}:{_as_value(first.values[0], after='..')}..{_as_value(last.values[0], before='..')}"
    return None


def _single(node: Node) -> str:
    """A node as one term that starts with no minus, in parentheses where it is more than one."""
    if isinstance(node, Condition):
        if node.op == HOLDS:
            return _as_word(node.values[0])
        if node.op == HAS:
            return f"{HAS}:{node.attribute}"
        return f"{node.attribute}:{'' if node.op == EQUALS else node.op}{','.join(_as_value(value, before=node.op) for value in node.values)}"
    if isinstance(node, Not) and isinstance(node.node, Condition) and node.node.op == HAS:
        return f"no:{node.node.attribute}"
    return _range(node) or f"({written(node)})"


def _one(node: Node) -> str:
    """A node as one term."""
    if isinstance(node, Not) and not (isinstance(node.node, Condition) and node.node.op == HAS):
        return "-" + _single(node.node)
    return _single(node)


def written(tree: Node) -> str:
    """Rule 960: a tree as a filter, in one form: one blank between the terms of an and, ` OR ` between those of
    an or, a minus for not and `no:` for not of `has`, a..b for the and of >= and <= on one attribute, parentheses
    only where the tree needs them, and quotes only around a word or a value that the parse would read otherwise.
    The parse reads the text back as the same tree wherever the text keeps the limits of a filter, and the text of
    a tree that was parsed keeps them, being no longer and no deeper than the text it was parsed from."""
    if isinstance(tree, And) and _range(tree) is None:
        return " ".join(_one(node) for node in tree.nodes)
    if isinstance(tree, Or):
        return " OR ".join(written(node) if isinstance(node, And) else _one(node) for node in tree.nodes)
    return _one(tree)


def _within(tree: Node) -> str:
    """The text of a tree that keeps the limits of a filter; a tree whose text breaks one is no tree of a filter,
    since no text says it."""
    text = written(tree)
    if len(text) > LENGTH:
        raise Invalid(0, f"{NO_TREE}its text has {len(text)} characters, and a filter has at most {LENGTH}")
    depth = deepest = 0
    for char in QUOTED.sub("", text):
        depth += (char == "(") - (char == ")")
        deepest = max(deepest, depth)
    if deepest > DEPTH:
        raise Invalid(0, NO_TREE + TOO_DEEP)
    return text


@dataclass(frozen=True)
class Attribute:
    """Rule 961: one attribute of a kind of thing: its name as a filter writes it, its type, the values of its
    fixed list where its type has one, and whether a thing can be without it, so that has: and no: take it."""

    name: str
    type: str
    values: tuple[str, ...] = ()
    empty: bool = True


@dataclass(frozen=True)
class Table:
    """Rule 961: the attributes of a kind of thing, and the kind as the words of a refusal name it, with its
    article, as `an issue`. Each attribute stands once, under a name that a filter can write, with one of TYPES,
    and with a fixed list of values where it is a CHOICE or the PROPERTIES and nowhere else."""

    kind: str
    attributes: tuple[Attribute, ...]

    def __post_init__(self) -> None:
        names = [one.name for one in self.attributes]
        wrong = [one.name for one in self.attributes if not NAME.fullmatch(one.name) or one.name in (TEXT, *PRESENCE) or one.type not in TYPES or bool(one.values) != (one.type in (CHOICE, PROPERTIES))]
        if wrong or len(set(names)) != len(names):
            raise ValueError(f"no table of attributes of {self.kind}: {listed(wrong or names)}")

    def of(self, name: str) -> Attribute | None:
        return next((one for one in self.attributes if one.name == name), None)


def _check(one: Condition, table: Table) -> None:
    if one.op == HOLDS:
        return
    known = table.of(one.attribute)
    if known is None:
        raise Invalid(one.at, f'"{one.attribute}" at {one.at} is no attribute of {table.kind}: a filter names {listed(sorted(each.name for each in table.attributes))}')
    if one.op == HAS:
        if not known.empty:
            raise Invalid(one.at, f'"{one.attribute}" at {one.at} is never empty, so has: and no: do not take it')
        return
    if one.op != EQUALS and known.type != DAY:
        raise Invalid(one.at, f'"{one.attribute}" at {one.at} is no day: only a day takes >, >=, <, <= and a..b')
    for value, place in zip(one.values, one.places, strict=True):
        if known.values and folded(value) not in {folded(each) for each in known.values}:
            raise Invalid(place, f'"{value}" at {place} is no value of {one.attribute}: it takes {listed([_as_value(each) for each in known.values])}')
        if known.type == DAY and day_start(value) is None:
            raise Invalid(place, f'"{value}" at {place} is no day: a day is written as 2026-12-01')


def checked(tree: Node, table: Table) -> Node:
    """Rule 961: the tree, where the table takes every condition of it. Refused, with the place of what is wrong
    and the first such in the order of the text, are an attribute that the table lacks, has: and no: of one that
    is never empty, a comparison or a range of one that is no day, a value that a fixed list lacks, and a value of
    a day that is no day. Every tree whose text written back breaks the limits of a filter is refused first, as no
    tree and with the place 0: the tree of a text keeps them, and one that code built, or joined of the trees of
    two texts, may not. A tree of which a condition has no place is checked by the places of its text written
    back."""
    text = _within(tree)
    placed = tree if all(one.at for one in conditions(tree)) else parsed(text)
    for one in conditions(placed):
        _check(one, table)
    return tree


def _held(value: str | float | Iterable[str] | None) -> tuple[str | float, ...]:
    """What a reader gave of one attribute, as the values that are there."""
    return () if value is None else (value,) if isinstance(value, str | int | float) else tuple(value)


def _on(op: str, start: int, when: float) -> bool:
    """Whether a time stands to the day that starts at `start` as the operator says: a day alone is that whole day
    in UTC, and before and after are before its start and from its end on."""
    end = start + SECONDS_OF_A_DAY
    return {EQUALS: start <= when < end, ">=": when >= start, ">": when >= end, "<": when < start, "<=": when < end}[op]


def _texts(attribute: str, read: Read, folds: dict[str, list[str]]) -> list[str]:
    """The texts of one attribute of a thing as they are compared, folded. One walk reads and folds them once, at
    the first condition that compares them, and keeps them in `folds` for every other."""
    if attribute not in folds:
        folds[attribute] = [folded(value) for value in _held(read(attribute)) if isinstance(value, str)]
    return folds[attribute]


def _true(one: Condition, table: Table, read: Read, folds: dict[str, list[str]]) -> bool:
    if one.op == HOLDS:
        word = folded(one.values[0])
        # A loop, here and over the names below: any() of a generator took as long as the rest of a word's search.
        for text in _texts(one.attribute, read, folds):
            if word in text:
                return True
        return False
    known = table.of(one.attribute)
    days = known is not None and known.type == DAY
    starts = [start for value in one.values if (start := day_start(value)) is not None] if days else []
    if known is None or (days and len(starts) < len(one.values)) or (not days and one.op in COMPARISONS):
        raise ValueError(f"no checked tree of {table.kind}: {written(one)}")
    if one.op == HAS:
        return bool(_held(read(one.attribute)))
    if known.type == DAY:
        return any(_on(one.op, start, when) for when in _held(read(one.attribute)) if not isinstance(when, str) for start in starts)
    wanted = {folded(value) for value in one.values}
    for name in _texts(one.attribute, read, folds):
        if name in wanted or (known.type == THING and id_of(name) in wanted):
            return True
    return False


def _answer(tree: Node, table: Table, read: Read, folds: dict[str, list[str]]) -> bool:
    if isinstance(tree, Condition):
        return _true(tree, table, read, folds)
    if isinstance(tree, Not):
        return not _answer(tree.node, table, read, folds)
    return (all if isinstance(tree, And) else any)(_answer(node, table, read, folds) for node in tree.nodes)


def matches(tree: Node, table: Table, read: Read) -> bool:
    """Rule 963: whether a checked tree is true of one thing, of which `read` gives one attribute at a time: one
    text, several, a time in seconds since the epoch, or None where the thing has none; for `text` the texts
    that a word is searched in. A condition is true or false, never unknown: on a value that is not there it is
    false, so that its negation is true. Values are compared folded, a thing by its full name or its id, a time
    with a day in UTC, and a word is held by one of the texts. One walk folds the texts of an attribute once,
    those that a word is searched in among them, however many conditions compare them, so that what a filter
    folds grows with its conditions and not with its conditions times what the thing holds; each condition
    still looks at every text of its attribute. A condition that the check would refuse and that has no answer,
    on an attribute that the table lacks, a comparison of what is no day or a day that is none, fails as a
    mistake of the code that walked a tree it did not check."""
    return _answer(tree, table, read, {})
