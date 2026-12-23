"""Rules 958 to 965: the filter language of `coduck.filters`, one line of text that says which things of a kind a
list shows. The parse makes a tree of it, or refuses it with the place and the words (rule 958); a tree is one of
four kinds of node, with a JSON form (rule 959) and one text, which the parse reads back as the same tree (rule
960); the check holds a tree to the table of the attributes of a kind of thing (rule 961); every refusal is one
class, with its place counted from 1 (rule 962); the walk answers a checked tree for one thing (rule 963); the
cases ship in the package as `stored/filter/1/cases.json` (rule 964); and the page `docs/filters.md` is the
specification of the language (rule 965). No test here needs a repository but the two that run the command."""

import ast
import json
import os
import random
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

from coduck import common, filters, issues
from coduck.filters import And, Attribute, Condition, Not, Or
from runfixtures import REAL_UV

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs" / "filters.md"
STORED = ROOT / "src" / "coduck" / "stored" / "filter" / "1"
CASES_FILE = STORED / "cases.json"
IN_THE_PACKAGE = "stored/filter/1"
STORED_CASES = json.loads(CASES_FILE.read_text(encoding="utf-8"))
CASES = STORED_CASES["cases"]
TREES = [case for case in CASES if "tree" in case]
ERRORS = [case for case in CASES if "error" in case]
DOUBLE = "-" * 2
TITLE = "The filter language"
PARTS = ["A filter in words", "The grammar", "Examples", "The attributes of an issue", "What is taken from GitHub, and where it differs", "Errors", "Limits", "The tree", "The cases", "A filter as a query"]
GRAMMAR = [
    "filter    = [ or ]",
    'or        = and { "OR" and }',
    'and       = not { [ "AND" ] not }',
    'not       = [ "-" | "NOT" ] atom',
    'atom      = "(" or ")" | presence | condition | word',
    'presence  = ( "has" | "no" ) ":" name',
    'condition = name ":" value { "," value }',
    '          | name ":" compare value',
    '          | name ":" value ".." value',
    'name      = "a".."z" { "a".."z" | "0".."9" | "-" | "." }',
    'compare   = ">=" | "<=" | ">" | "<"',
    "word      = bare | quoted",
    "value     = plain | quoted",
    "bare      = one or more characters, none of them a blank, a quote or a parenthesis",
    "plain     = a bare with no comma in it",
    """quoted    = '"' { any character but a quote or a backslash | '\\"' | '\\\\' } '"'""",
]
# What ends the words of each refusal that a quote meant as a character causes, rule 962.
AS_A_CHARACTER = '; a quote meant as a character stands inside quotes as \\"'
# The words of the refusal of a word, a colon and a blank, rule 962, after the place of the colon.
AFTER_THE_COLON = "is followed by a blank: a condition goes on right after its colon, and a word with a colon stands in quotes"
# The words of each refusal, rule 962: N stands for the place and X for what the filter holds there.
PARSE_REFUSALS = [
    "a filter is one line, and this one breaks at N",
    "the character at N is a control character, and a filter holds none but the tab",
    "the character at N is one too many: a filter has at most 1000",
    f"the quote at N is never closed{AS_A_CHARACTER}",
    "the backslash at N is followed by neither a quote nor a backslash",
    "the quotes at N hold nothing",
    f"the quote at N opens in the middle of a word: text in quotes starts a term or a value{AS_A_CHARACTER}",
    f"the character at N goes on right after text in quotes, which ends a term or a value{AS_A_CHARACTER}",
    "a blank is missing before the character at N",
    "the parenthesis at N is never closed",
    "the parenthesis at N closes nothing",
    "the parentheses at N hold nothing",
    "the parenthesis at N is more than 8 deep",
    "X at N has no term before it",
    "X at N has no term after it",
    "the minus at N stands directly before no term",
    "the minus at N negates a negation: a negation that is negated stands in parentheses",
    "NOT at N negates a negation: a negation that is negated stands in parentheses",
    f"the colon at N {AFTER_THE_COLON}",
    "a value is missing at N, after X",
    "the name of an attribute is missing at N, after X",
    'the quote at N stands after "X", which takes one name, without quotes',
    '"X" at N is no name of an attribute, and "X" takes one name',
    '"X" at N is no name of an attribute, which holds lowercase letters, digits, hyphens and dots alone; a word with a colon stands in quotes',
    '"X" at N does not fit: after the colon stand values with commas between, or one comparison, or one range as a..b',
]
CHECK_REFUSALS = [
    '"X" at N is no attribute of X: a filter names X',
    '"X" at N is never empty, so has: and no: do not take it',
    '"X" at N is no day: only a day takes >, >=, <, <= and a..b',
    '"X" at N is no value of X: it takes X',
    '"X" at N is no day: a day is written as 2026-12-01',
]
NO_TREE = "this is no tree of a filter: "
# A fenced block of a page that names no language.
BLOCK = re.compile(r"^```\n(.*?)\n```$", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def form(words: str) -> re.Pattern[str]:
    """The words of a refusal as a pattern: N is a place and X whatever the filter holds there."""
    return re.compile(re.sub(r"\bX\b", ".+", re.sub(r"\bN\b", "[0-9]+", re.escape(words))), re.DOTALL)


def refused(text: str) -> tuple[int, str]:
    """The place and the words that the parse refuses a text with."""
    with pytest.raises(filters.Invalid) as invalid:
        filters.parsed(text)
    return invalid.value.place, invalid.value.words


def sections(text: str) -> dict[str, str]:
    """Each section of level two of a page, by its title."""
    parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def placed(held: object) -> bool:
    """Whether a part of a case is a refusal: its place and its words, and nothing else."""
    return isinstance(held, dict) and list(held) == ["place", "words"] and type(held["place"]) is int and isinstance(held["words"], str)


def shaped(case: dict) -> bool:
    """Rule 964: whether a case has the shape of the file. It has a name and a text, and then either the error
    with which the parse refuses the text, or the tree and the text written back; a case with a tree may hold one
    part more, the things of the world that its filter keeps, by their names, or the refusal of the check."""
    keys = list(case)
    if keys[:2] != ["name", "text"] or not isinstance(case["name"], str) or not isinstance(case["text"], str):
        return False
    if keys[2:] == ["error"]:
        return placed(case["error"])
    if keys[2:4] != ["tree", "canonical"] or not isinstance(case["tree"], dict) or not isinstance(case["canonical"], str):
        return False
    if keys[4:] == ["issues"]:
        return isinstance(case["issues"], list) and all(isinstance(name, str) for name in case["issues"])
    return keys[4:] == [] or (keys[4:] == ["refused"] and placed(case["refused"]))


def test_the_file_of_cases_has_its_format_and_its_cases():
    """Rule 964: the file is one object with its format, the number 1, and the cases, and beside them the world
    once a list takes a filter, in the form that comes with it, and nothing else; every case has the shape of the
    file; and no name stands twice."""
    names = [case["name"] for case in CASES]

    assert set(STORED_CASES) - {"world"} == {"format", "cases"}
    assert STORED_CASES["format"] == 1
    assert [case["name"] for case in CASES if not shaped(case)] == []
    assert sorted(name for name in set(names) if names.count(name) > 1) == []
    assert Path(filters.__file__).parent / "stored" / "filter" / "1" / "cases.json" == CASES_FILE


def test_a_case_holds_what_the_parse_says_and_then_what_the_check_or_the_walk_says():
    """Rule 964: `error` is the refusal of the parse and stands alone. What the check and the walk say of a text
    that parses stands after its tree and the text written back: `issues`, the names of the things of the world
    that the filter keeps, or `refused`, the place and the words of the check's refusal, and never both. So a
    reader of the parse alone reads every case as it is, whatever comes after `canonical`."""
    tree = {"name": "a", "text": "label:core", "tree": LABEL, "canonical": "label:core"}
    refusal = {"place": 1, "words": '"lable" at 1 is no attribute'}
    error = {"name": "a", "text": "label:", "error": {"place": 7, "words": "a value is missing at 7"}}

    assert [shaped(case) for case in (tree, tree | {"issues": []}, tree | {"issues": ["1-fold", "2-list"]}, tree | {"refused": refusal}, error)] == [True] * 5
    assert [
        shaped(case)
        for case in (
            tree | {"issues": [], "refused": refusal},
            tree | {"issues": "1-fold"},
            tree | {"issues": [1]},
            tree | {"refused": '"lable" at 1 is no attribute'},
            tree | {"refused": refusal | {"at": 1}},
            tree | {"refused": {"place": "1", "words": "x"}},
            tree | {"error": refusal},
            tree | {"world": {}},
            error | {"issues": []},
            error | {"refused": refusal},
            error | {"canonical": "label:"},
            {"name": "a", "text": "label:core", "tree": LABEL},
            {"name": "a", "text": "label:core", "canonical": "label:core", "tree": LABEL},
            {"text": "label:core", "name": "a", "tree": LABEL, "canonical": "label:core"},
            {"name": "a", "text": "label:core"},
        )
    ] == [False] * 15


def test_the_cases_hold_the_twenty_examples_and_every_refusal_of_the_parse():
    """Rule 964: the cases hold each of the twenty examples of the page under its number, and for each refusal of
    the parse at least one case; the words of every error of the file are those of exactly one refusal, and name
    its place."""
    numbers = {int(case["name"].split(":")[0].removeprefix("example ")) for case in CASES if case["name"].startswith("example ")}
    fits = {case["name"]: [words for words in PARSE_REFUSALS if form(words).fullmatch(case["error"]["words"])] for case in ERRORS}
    used = {words for found in fits.values() for words in found}

    assert numbers == set(range(1, 21))
    assert {name: found for name, found in fits.items() if len(found) != 1} == {}
    assert [words for words in PARSE_REFUSALS if words not in used] == []
    assert [case["name"] for case in ERRORS if f" at {case['error']['place']}" not in case["error"]["words"]] == []


@pytest.mark.parametrize("case", TREES, ids=[case["name"] for case in TREES])
def test_a_text_parses_to_its_tree(case):
    """Rule 958: the tree of each case, in its JSON form."""
    assert filters.as_json(filters.parsed(case["text"])) == case["tree"]


@pytest.mark.parametrize("case", ERRORS, ids=[case["name"] for case in ERRORS])
def test_a_text_that_does_not_parse_is_refused_with_its_place_and_its_words(case):
    """Rules 958 and 962: the place, counted from 1, and the words of each case that is refused; the refusal is
    one that a request answers as malformed, and it reads as its words."""
    with pytest.raises(filters.Invalid) as invalid:
        filters.parsed(case["text"])

    assert (invalid.value.place, invalid.value.words) == (case["error"]["place"], case["error"]["words"])
    assert str(invalid.value) == case["error"]["words"]
    assert isinstance(invalid.value, common.Malformed)


def test_the_limits_are_1000_characters_and_parentheses_8_deep():
    """Rule 958: a filter of 1000 characters parses and one of 1001 is refused at its first character too many,
    whatever it holds; parentheses 8 deep parse, and the ninth is refused where it stands."""
    long = " ".join(["label:core"] * 91)
    deep = "(" * 8 + "label:a OR label:b" + ")" * 8
    side_by_side = " ".join(["(label:a OR label:b)"] * 20) + " " + deep
    later = "(label:a) " + "(" * 9 + "label:b" + ")" * 9

    assert (filters.LENGTH, filters.DEPTH) == (1000, 8)
    assert len(long) == 1000 and isinstance(filters.parsed(long), And)
    assert refused(long + " ") == (1001, "the character at 1001 is one too many: a filter has at most 1000")
    assert refused('"' + "x" * 1200) == (1001, "the character at 1001 is one too many: a filter has at most 1000")
    assert filters.parsed(deep) == Or((Condition("label", "=", ("a",)), Condition("label", "=", ("b",))))
    assert refused("(" + deep + ")") == (9, "the parenthesis at 9 is more than 8 deep")
    assert filters.parsed(side_by_side) == And((*[Or((Condition("label", "=", ("a",)), Condition("label", "=", ("b",))))] * 21,))
    assert refused(later) == (19, "the parenthesis at 19 is more than 8 deep")


@pytest.mark.parametrize("ending", ["\n", "\r", "\r\n"])
def test_a_filter_is_one_line(ending):
    """Rule 958: a line feed or a carriage return is refused wherever it stands, at the end too, before the length
    is looked at; every white space that is no control character is a blank, and so is the tab."""
    for text in (f"label:a{ending}", f"{ending}label:a", f'label:"a{ending}b"', "x" * 1200 + ending):
        place = text.index(ending[0]) + 1
        assert refused(text) == (place, f"a filter is one line, and this one breaks at {place}")

    assert filters.parsed("label:a\tlabel:b\u00a0label:c\u2003label:d") == And(tuple(Condition("label", "=", (value,)) for value in "abcd"))


def test_a_filter_holds_no_control_character_but_the_tab():
    """Rule 958: every character that no value of CoDuck holds, common.CONTROL, is refused where it stands,
    between two terms, in a word and in quotes alike, before the length is looked at and the first of them alone;
    the one exception is the tab, which is a blank between two terms and a character in quotes."""
    controls = [chr(n) for n in (*range(0x20), 0x7F)]
    told = "is a control character, and a filter holds none but the tab"

    assert [char for char in controls if not common.CONTROL.fullmatch(char)] == []
    for char in controls:
        if char not in "\t\n\r":
            for text in (f"label:a{char}label:b", f"{char}fold", f"fold{char}", f'label:"a{char}b"', f"fo{char}ld", "x" * 1200 + char):
                place = text.index(char) + 1
                assert refused(text) == (place, f"the character at {place} {told}"), repr(text)
    assert refused("a\x00b\nc") == (2, f"the character at 2 {told}")
    assert refused("a\nb\x00c") == (2, "a filter is one line, and this one breaks at 2")
    assert filters.parsed('label:a\tlabel:"b\tc"') == And((Condition("label", "=", ("a",)), Condition("label", "=", ("b\tc",))))
    assert filters.written(Condition("label", "=", ("b\tc",))) == 'label:"b\tc"'


def test_the_parse_refuses_what_a_read_from_the_left_meets_first():
    """Rule 962: of several things wrong the one refused is the one that a read from the left meets first, so a
    quote that is never closed further on is not looked at, and what stands after has: or no: and is no name is
    refused before the quote that follows it; that a parenthesis is never closed shows only at the end of the
    text."""
    assert refused('label:a OR OR "x') == (9, "OR at 9 has no term after it")
    assert refused('label:a ) "x') == (9, "the parenthesis at 9 closes nothing")
    assert refused('(label:a "x') == (10, f"the quote at 10 is never closed{AS_A_CHARACTER}")
    assert refused("(label:a OR") == (10, "OR at 10 has no term after it")
    assert refused('OR "x') == (1, "OR at 1 has no term before it")
    assert refused('AND "x') == (1, "AND at 1 has no term before it")
    assert refused(') "x') == (1, "the parenthesis at 1 closes nothing")
    assert refused('(OR "x') == (2, "OR at 2 has no term before it")
    assert refused('label:a (AND "x') == (10, "AND at 10 has no term before it")
    assert refused("(" * 9 + '"x') == (9, "the parenthesis at 9 is more than 8 deep")
    assert refused('NOT NOT "x') == (5, "NOT at 5 negates a negation: a negation that is negated stands in parentheses")
    assert refused('("x') == (2, f"the quote at 2 is never closed{AS_A_CHARACTER}")
    assert refused('has:twiN"x') == (5, '"twiN" at 5 is no name of an attribute, and "has:" takes one name')
    assert refused('no:has"x"') == (4, '"has" at 4 is no name of an attribute, and "no:" takes one name')
    assert refused('no:twin,label"x"') == (4, '"twin,label" at 4 is no name of an attribute, and "no:" takes one name')
    assert refused('has:twin"x') == (9, 'the quote at 9 stands after "has:", which takes one name, without quotes')
    assert refused('has:"') == (5, 'the quote at 5 stands after "has:", which takes one name, without quotes')


def test_the_same_term_is_never_negated_twice():
    """Rules 958 and 962: two minus signs before one term are refused as NOT and a minus are, at the second of
    them, in words that name it and say how a negation is negated."""
    assert refused(DOUBLE + "label:core") == (2, "the minus at 2 negates a negation: a negation that is negated stands in parentheses")
    assert refused(f"label:a {DOUBLE}(label:b)") == (10, "the minus at 10 negates a negation: a negation that is negated stands in parentheses")
    assert filters.parsed("-(-label:core)") == filters.parsed("NOT (NOT label:core)") == Not(Not(Condition("label", "=", ("core",))))


NO_NAME = "is no name of an attribute, which holds lowercase letters, digits, hyphens and dots alone; a word with a colon stands in quotes"
# A quote meant as a character: each text with the place and the words of the refusal that the quote causes, and
# the first of them as it is written with the quote inside quotes.
BY_A_QUOTE = [
    ('Say "hello', 5, f"the quote at 5 is never closed{AS_A_CHARACTER}"),
    ('5" screen', 2, f"the quote at 2 opens in the middle of a word: text in quotes starts a term or a value{AS_A_CHARACTER}"),
    ('"Say "hello" on start"', 7, f"the character at 7 goes on right after text in quotes, which ends a term or a value{AS_A_CHARACTER}"),
]
MENDED = '"Say \\"hello"'
# A word, a colon and a blank, each with the place of its colon, and three texts without that blank, which keep
# the refusal that they had.
AT_THE_COLON = [("Fix: the bar", 4), ("fix: the bar", 4), ("label: core", 6), ("no: label", 3)]
AS_IT_WAS = [("label:", 7, 'a value is missing at 7, after "label:"'), ("fix:", 5, 'a value is missing at 5, after "fix:"'), ("Fix:the bar", 1, f'"Fix" at 1 {NO_NAME}')]


def test_a_quote_meant_as_a_character_is_refused_in_words_that_say_how_to_write_it():
    """Rules 958 and 962: a quote is a character inside quotes alone, written there as a backslash and a quote. The
    three refusals that a quote meant as a character causes, a quote that is never closed, one that opens in the
    middle of a word, and text that goes on right after a closing quote, as in a title with quotes that was put in
    quotes, each end with the clause that says so, in a word and in a value alike, and no other refusal does.
    Written as the clause says, the text is taken: it searches for the characters with the quote among them, keeps
    a thing whose title holds them, and is written back as it was typed."""
    in_a_value = [
        ('label:"needs review', 7, f"the quote at 7 is never closed{AS_A_CHARACTER}"),
        ('label:co"re"', 9, f"the quote at 9 opens in the middle of a word: text in quotes starts a term or a value{AS_A_CHARACTER}"),
        ('label:"core"x', 13, f"the character at 13 goes on right after text in quotes, which ends a term or a value{AS_A_CHARACTER}"),
    ]
    tree = filters.parsed(MENDED)

    assert AS_A_CHARACTER == "; a quote meant as a character stands inside quotes as " + "\\" + '"'
    assert {text: refused(text) for text, _, _ in (*BY_A_QUOTE, *in_a_value)} == {text: (place, words) for text, place, words in (*BY_A_QUOTE, *in_a_value)}
    assert [words.removesuffix(AS_A_CHARACTER) for words in PARSE_REFUSALS if words.endswith(AS_A_CHARACTER)] == [
        "the quote at N is never closed",
        "the quote at N opens in the middle of a word: text in quotes starts a term or a value",
        "the character at N goes on right after text in quotes, which ends a term or a value",
    ]
    assert [refused(text)[1].endswith(AS_A_CHARACTER) for text in ('""', '"a\\b"', 'has:"twin"', 'no:tw"in"')] == [False] * 4
    assert tree == Condition("text", "holds", ('Say "hello',))
    assert (filters.written(tree), filters.parsed(filters.written(tree))) == (MENDED, tree)
    assert [filters.matches(filters.checked(tree, TABLE), TABLE, {"text": ["9-greeting", title]}.get) for title in ('Say "hello" on start', "Say hello on start", 'say "HELLO')] == [True, False, True]


def test_a_word_a_colon_and_a_blank_are_one_refusal_at_the_colon():
    """Rules 958 and 962: a bare word that starts with a letter, whose one colon is its last character and which a
    blank follows, is refused at that colon before its name is looked at, in the same words whatever stands
    before the colon: a title, the name of an attribute, has and no, a word that is no name, after a minus, in a
    group and after another term alike, also where the blank is a tab, where quotes follow the blank and where
    the blank ends the text. Without that blank the refusal is the one that it was: at the end of the text,
    where a value is on its way, before a parenthesis, and for a word that goes on after its colon. Quotes right
    after the colon hold a value. A word with a second colon and one that starts with no letter are read as they
    were, and in quotes the text is searched for as it is written."""
    at_the_colon = [*AT_THE_COLON, ("has: twin", 4), ("-fix: it", 5), ("NOT Fix: it", 8), ("(Fix: it)", 5), ("label:core fix: it", 15), ("fold,x: y", 7), ("état: x", 5), ("label:\tcore", 6), ('label: "core"', 6), ("label: ", 6)]
    as_it_was = [*AS_IT_WAS, ("no:", 4, 'the name of an attribute is missing at 4, after "no:"'), ("Fix:", 1, f'"Fix" at 1 {NO_NAME}'), ("label:(core)", 7, 'a value is missing at 7, after "label:"'), ("label:)", 7, 'a value is missing at 7, after "label:"')]

    assert {text: refused(text) for text, _ in at_the_colon} == {text: (place, f"the colon at {place} {AFTER_THE_COLON}") for text, place in at_the_colon}
    assert [text for text, place in at_the_colon if text[place - 1] != ":"] == []
    assert {text: refused(text) for text, _, _ in as_it_was} == {text: (place, words) for text, place, words in as_it_was}
    assert filters.parsed('label:"a b"') == Condition("label", "=", ("a b",))
    assert filters.parsed("a:b: c") == And((Condition("a", "=", ("b:",)), Condition("text", "holds", ("c",))))
    assert filters.parsed("fix:: it") == And((Condition("fix", "=", (":",)), Condition("text", "holds", ("it",))))
    assert filters.parsed("10: 30 : x") == And(tuple(Condition("text", "holds", (word,)) for word in ("10:", "30", ":", "x")))
    assert filters.parsed('"Fix: the bar"') == Condition("text", "holds", ("Fix: the bar",))


def test_the_refusal_at_the_colon_takes_the_place_of_a_refusal_and_of_nothing_else():
    """Rule 962: the refusal at the colon stands only where a text was refused before that refusal had words of
    its own. The parse read a blank after such a colon as it reads the end of the text there, so a text that is
    refused at a colon was refused where the text that ends at that colon is: for the word before the colon,
    which is no name, or for the value or the name that is missing after it. Of the texts above, the cases of
    the file and 20000 texts made of the pieces of the language, each one that is refused at a colon holds a
    blank right after it, and cut off after that colon it is refused in the words of one of those three. The
    other way needs no test of its own: the check at the colon only refuses and reads nothing, so no text that
    was refused is taken now, and every case that the parse refuses is held to its refusal one by one."""
    pieces = ["label:", "created:", "has:", "no:", "is:", "Fix:", "a", "b", "core", " ", " ", " ", " OR ", "(", ")", '"', ",", "..", ">=", "-", "NOT", ":", "X", "é", "\t"]
    chosen = random.Random(962)
    texts = [text for text, _ in AT_THE_COLON] + [case["text"] for case in CASES] + ["".join(chosen.choice(pieces) for _ in range(chosen.randint(0, 10))) for _ in range(20000)]
    as_before = [form(words) for words in ("a value is missing at N, after X", "the name of an attribute is missing at N, after X", f'"X" at N {NO_NAME}')]
    at_a_colon = []
    for text in texts:
        try:
            filters.parsed(text)
        except filters.Invalid as invalid:
            if invalid.words == f"the colon at {invalid.place} {AFTER_THE_COLON}":
                at_a_colon.append((text, invalid.place))

    cut = {text: refused(text[:place]) for text, place in at_a_colon}

    seen = {one.pattern for one in as_before for _, words in cut.values() if one.fullmatch(words)}

    assert [text for text, place in at_a_colon if text[place - 1] != ":" or not text[place].isspace()] == []
    assert {text: found for text, found in cut.items() if not any(one.fullmatch(found[1]) for one in as_before)} == {}
    assert len(at_a_colon) > 1000 and len(seen) == 3


def test_the_cases_hold_a_quote_meant_as_a_character_and_a_word_a_colon_and_a_blank():
    """Rule 964: the file of cases holds each text of the two tests above as a case, so that every reader of the
    file is held to them: the three that a quote meant as a character makes, with the clause; the first of them
    written with its quote inside quotes, which parses and is written back as it is; the four of a word, a colon
    and a blank, refused at the colon; and the three without that blank, with the refusal that they had."""
    errors = {case["text"]: (case["error"]["place"], case["error"]["words"]) for case in ERRORS}
    wanted = {text: (place, words) for text, place, words in (*BY_A_QUOTE, *AS_IT_WAS)} | {text: (place, f"the colon at {place} {AFTER_THE_COLON}") for text, place in AT_THE_COLON}

    assert {text: errors.get(text) for text in wanted} == wanted
    assert [(case["tree"], case["canonical"]) for case in TREES if case["text"] == MENDED] == [({"attribute": "text", "op": "holds", "values": ['Say "hello']}, MENDED)]


def test_a_name_holds_letters_digits_hyphens_and_dots():
    """Rule 958: the parse knows no attribute, so it takes any name of the form: a lowercase letter, then
    lowercase letters, digits, hyphens and dots."""
    assert filters.parsed("field.owner:ada x2:1 a-.b:c") == And((Condition("field.owner", "=", ("ada",)), Condition("x2", "=", ("1",)), Condition("a-.b", "=", ("c",))))
    assert filters.parsed("has:field.owner no:x2") == And((Condition("field.owner", "has"), Not(Condition("x2", "has"))))
    assert filters.parsed("text:fold has:text") == And((Condition("text", "=", ("fold",)), Condition("text", "has")))


def test_a_condition_knows_its_place_and_the_place_of_each_value():
    """Rules 958 and 962: the parse notes where each condition names its attribute and where each of its values
    starts, counted from 1; two trees are the same tree whatever their places."""
    tree = filters.parsed('fold -(label:a,"b c" OR no:twin) created:2026-12-01..2026-12-21 "x y"')
    found = [(one.attribute, one.op, one.at, one.places) for one in filters.conditions(tree)]

    assert found == [("text", "holds", 1, (1,)), ("label", "=", 8, (14, 16)), ("twin", "has", 28, ()), ("created", ">=", 34, (42,)), ("created", "<=", 34, (54,)), ("text", "holds", 65, (65,))]
    assert tree == filters.parsed('   fold   -(label:a,"b c" OR no:twin) created:2026-12-01..2026-12-21 "x y"')
    assert Condition("label", "=", ("a",), 3, (9,)) == Condition("label", "=", ("a",)) and hash(Condition("label", "=", ("a",), 3, (9,))) == hash(Condition("label", "=", ("a",)))


def test_no_text_makes_the_parse_fail_in_another_way():
    """Rules 958, 959, 960 and 962: of 20000 texts made of the pieces of the language, each either parses to a
    tree whose text written back is no longer and parses to the same tree, and which reads from its JSON form, or
    is refused with a place inside the text or right after it that its words name."""
    pieces = ["label:", "created:", "has:", "no:", "is:", "a", "b", "core", "2026-12-01", " ", " ", " ", " OR ", "(", ")", '"', "\\", ",", ".", "..", ">=", "<", "-", "OR", "AND", "NOT", ":", "X", "é", "\t"]
    chosen = random.Random(950)
    outcomes = {"tree": 0, "refused": 0}
    for _ in range(20000):
        text = "".join(chosen.choice(pieces) for _ in range(chosen.randint(0, 12)))
        try:
            tree = filters.parsed(text)
        except filters.Invalid as invalid:
            assert 1 <= invalid.place <= len(text) + 1 and f" at {invalid.place}" in invalid.words, text
            outcomes["refused"] += 1
        else:
            back = filters.written(tree)
            assert len(back) <= len(text) and filters.parsed(back) == tree and filters.written(filters.parsed(back)) == back, text
            assert filters.tree_of(filters.as_json(tree)) == tree, text
            outcomes["tree"] += 1

    assert min(outcomes.values()) > 2500, outcomes


@pytest.mark.parametrize("case", TREES, ids=[case["name"] for case in TREES])
def test_a_tree_reads_from_its_json_form_and_writes_back_to_it(case):
    """Rule 959: the JSON form of each case reads as the tree that its text parses to, and writes back as it was,
    also through a JSON text."""
    tree = filters.tree_of(case["tree"])

    assert tree == filters.parsed(case["text"])
    assert filters.as_json(tree) == case["tree"]
    assert filters.tree_of(json.loads(json.dumps(filters.as_json(tree)))) == tree


LABEL = {"attribute": "label", "op": "=", "values": ["core"]}
# What is no tree, in its JSON form, and the words after "this is no tree of a filter: ".
A_NODE_IS = "a node is an and or an or of a list of nodes, a not of one node, or a condition of an attribute, an operator and its values, each of them text"
NO_VALUE = "a value holds a character or more, and no control character but the tab"
NO_TREES = [
    ("a list", [LABEL], A_NODE_IS),
    ("a text", "label:core", A_NODE_IS),
    ("nothing", None, A_NODE_IS),
    ("an object with no key", {}, A_NODE_IS),
    ("a key that is none of a node", {"nor": [LABEL, LABEL]}, A_NODE_IS),
    ("two kinds of node in one", {"and": [LABEL, LABEL], "or": [LABEL, LABEL]}, A_NODE_IS),
    ("a condition with a key too many", LABEL | {"at": 1}, A_NODE_IS),
    ("an and of one object", {"and": LABEL}, A_NODE_IS),
    ("a not of a list", {"not": [LABEL]}, A_NODE_IS),
    ("values that are one text", {"attribute": "label", "op": "=", "values": "core"}, A_NODE_IS),
    ("a value that is a number", {"attribute": "label", "op": "=", "values": [3]}, A_NODE_IS),
    ("an attribute that is a number", {"attribute": 3, "op": "has"}, A_NODE_IS),
    ("a condition with no operator", {"attribute": "label", "values": ["core"]}, A_NODE_IS),
    ("has with a list of no values", {"attribute": "twin", "op": "has", "values": []}, A_NODE_IS),
    ("an operator with no list of values", {"attribute": "label", "op": "="}, A_NODE_IS),
    ("an and of one node", {"and": [LABEL]}, "an and of one node is that node"),
    ("an or of one node", {"or": [LABEL]}, "an or holds two nodes or more"),
    ("an or of no node", {"or": []}, "an or holds two nodes or more"),
    ("an and of no node inside an and", {"and": [LABEL, {"and": []}]}, "an and of no node is a whole filter, the empty one, and no part of another"),
    ("an and of no node inside an or", {"or": [{"and": []}, LABEL]}, "an and of no node is a whole filter, the empty one, and no part of another"),
    ("an and of no node under a not", {"not": {"and": []}}, "an and of no node is a whole filter, the empty one, and no part of another"),
    ("a refusal deep in the tree", {"not": {"or": [LABEL, {"and": [LABEL, {"or": [LABEL]}]}]}}, "an or holds two nodes or more"),
    ("an operator that is none", {"attribute": "label", "op": "!=", "values": ["core"]}, '"!=" is no operator: those are =, has, holds, >=, <=, > and <'),
    ("an attribute in capitals", {"attribute": "Label", "op": "=", "values": ["core"]}, '"Label" is no name of an attribute'),
    ("an attribute with a blank", {"attribute": "blocked by", "op": "has"}, '"blocked by" is no name of an attribute'),
    ("an attribute of no letter", {"attribute": "", "op": "has"}, '"" is no name of an attribute'),
    ("the attribute has", {"attribute": "has", "op": "=", "values": ["twin"]}, '"has" is no name of an attribute'),
    ("the attribute no", {"attribute": "no", "op": "has"}, '"no" is no name of an attribute'),
    ("equality with no value", {"attribute": "label", "op": "=", "values": []}, '"=" takes one value or more, and here are 0'),
    ("a comparison with two values", {"attribute": "created", "op": ">=", "values": ["2026-12-01", "2026-12-02"]}, '">=" takes one value, and here are 2'),
    ("a search for two texts", {"attribute": "text", "op": "holds", "values": ["fold", "list"]}, '"holds" takes one value, and here are 2'),
    ("a search of an attribute", {"attribute": "label", "op": "holds", "values": ["core"]}, '"holds" searches the text, and "label" is an attribute'),
    ("an empty value", {"attribute": "label", "op": "=", "values": ["core", ""]}, NO_VALUE),
    ("a value of two lines", {"attribute": "label", "op": "=", "values": ["co\nre"]}, NO_VALUE),
    ("a value with a carriage return", {"attribute": "text", "op": "holds", "values": ["co\rre"]}, NO_VALUE),
    ("a value with a control character", {"attribute": "label", "op": "=", "values": ["co\x00re"]}, NO_VALUE),
    ("a word with a control character", {"attribute": "text", "op": "holds", "values": ["co\x1bre"]}, NO_VALUE),
]


@pytest.mark.parametrize(("data", "why"), [case[1:] for case in NO_TREES], ids=[case[0] for case in NO_TREES])
def test_what_is_no_tree_is_refused(data, why):
    """Rules 959 and 962: a JSON value that is no tree is refused in words that say why, with the place 0, since
    it is no text."""
    with pytest.raises(filters.Invalid) as invalid:
        filters.tree_of(data)

    assert (invalid.value.place, invalid.value.words) == (0, NO_TREE + why)
    assert isinstance(invalid.value, common.Malformed)


def levels(tree: filters.Node) -> int:
    """How many nodes of a tree stand inside each other, the tree itself among them."""
    return 1 if isinstance(tree, Condition) else 1 + max([levels(node) for node in ((tree.node,) if isinstance(tree, Not) else tree.nodes)], default=0)


def test_a_tree_whose_text_breaks_a_limit_of_a_filter_is_no_tree():
    """Rules 959 and 961: a tree read from JSON is refused, with the place 0, where its text would be longer than
    a filter or hold parentheses deeper than one, however deep its JSON is nested, so that every tree that was
    read has a text that the parse reads back; a parenthesis in quotes is none. The check refuses a tree that code
    built in the same words, and names no place of a text that nobody typed; it refuses a tree that code joined of
    the trees of two texts alike, though each of its conditions has its place, and takes the tree of a text that
    stands at the limits."""
    label = {"attribute": "label", "op": "=", "values": ["core"]}
    long = "its text has 1011 characters, and a filter has at most 1000"
    deep = "its text has parentheses more than 8 deep"

    def nested(kind: str, times: int) -> dict:
        tree = label
        for _ in range(times):
            tree = {"not": tree} if kind == "not" else {kind: [tree, label]}
        return tree

    def no_tree(data: object) -> tuple[int, str]:
        with pytest.raises(filters.Invalid) as invalid:
            filters.tree_of(data)
        return invalid.value.place, invalid.value.words

    assert len(filters.written(filters.tree_of({"and": [label] * 91}))) == 1000
    assert no_tree({"and": [label] * 92}) == (0, NO_TREE + long)
    assert filters.written(filters.tree_of(nested("or", 9))) == "(" * 8 + "label:core" + " OR label:core)" * 8 + " OR label:core"
    assert filters.written(filters.tree_of(nested("not", 9))) == "-(" * 8 + "-label:core" + ")" * 8
    assert [no_tree(nested(kind, times)) for kind in ("or", "and", "not") for times in (10, 40, 3000)] == [(0, NO_TREE + deep)] * 9
    assert no_tree({"or": [nested("not", 3000), label]}) == (0, NO_TREE + deep)
    assert filters.tree_of({"attribute": "label", "op": "=", "values": ['\\"' + "(" * 9, "a b" + ")" * 9]}) == Condition("label", "=", ('\\"' + "(" * 9, "a b" + ")" * 9))

    many = And((Condition("tag", "=", ("maps",)),) * 112)
    stacked = Condition("tag", "=", ("maps",))
    for _ in range(10):
        stacked = Or((stacked, Condition("tag", "=", ("sea",))))
    joined = filters.all_of([filters.parsed(" ".join(["tag:maps"] * 60)), filters.parsed(" ".join(["tag:sea"] * 70))])
    grown = filters.parsed("tag:maps OR tag:sea")
    for _ in range(9):
        grown = filters.any_of([filters.all_of([grown, filters.parsed("tag:field")]), filters.parsed("tag:night")])
    refusals = []
    for tree in (many, stacked, joined, grown):
        with pytest.raises(filters.Invalid) as invalid:
            filters.checked(tree, TABLE)
        refusals.append((invalid.value.place, invalid.value.words))
    assert all(one.at for tree in (joined, grown) for one in filters.conditions(tree))
    assert filters.written(grown).startswith("(" * 9 + "tag:maps OR tag:sea) tag:field OR tag:night) ")
    assert refusals == [
        (0, NO_TREE + "its text has 1007 characters, and a filter has at most 1000"),
        (0, NO_TREE + deep),
        (0, NO_TREE + "its text has 1103 characters, and a filter has at most 1000"),
        (0, NO_TREE + deep),
    ]
    assert filters.checked(And((Condition("tag", "=", ("maps",)),) * 111), TABLE) == And((Condition("tag", "=", ("maps",)),) * 111)

    longest = " ".join(["tag:maps"] * 110 + ["tag:maps,a"])
    deepest = "x OR y -(" * 8 + "x OR y -no:due" + ")" * 8
    assert (len(longest), filters.written(filters.parsed(longest)), filters.written(filters.parsed(deepest))) == (1000, longest, deepest)
    assert [filters.checked(filters.parsed(text), TABLE) == filters.parsed(text) for text in (longest, deepest)] == [True, True]


def test_the_deepest_tree_that_a_filter_makes_reads_from_its_json_form():
    """Rule 959: an or, an and and a not stand inside each other with no parenthesis, each parenthesis lets three
    more, and a range or a no: under the last not is two nodes, so the nodes of a filter stand at most
    filters.NESTED deep; a tree that deep reads from its JSON form, and the read of a JSON value goes no deeper."""
    deepest = ["x OR y -(" * 8 + f"x OR y -{last}" + ")" * 8 for last in ("created:2026-12-01..2026-12-21", "no:twin")]
    trees = [filters.parsed(text) for text in deepest]

    assert filters.NESTED == 29
    assert [levels(tree) for tree in trees] == [filters.NESTED] * 2
    assert [filters.tree_of(filters.as_json(tree)) for tree in trees] == trees
    assert [filters.written(tree) for tree in trees] == deepest
    assert max(levels(filters.parsed(case["text"])) for case in TREES) < filters.NESTED


def test_no_node_that_is_no_tree_can_be_made():
    """Rule 959: the nodes refuse what is no tree as they are made, so that every tree there is has a text: an and
    of one node, an or of fewer than two, an and of no node as a part, a condition whose operator takes other
    values, and a name or a value that no filter can write."""
    label = Condition("label", "=", ("core",))
    made_wrong = [
        lambda: And((label,)),
        lambda: Or((label,)),
        lambda: Or(()),
        lambda: And((label, And(()))),
        lambda: Not(And(())),
        lambda: Condition("label", "has", ("core",)),
        lambda: Condition("label", "="),
        lambda: Condition("label", "<", ("1", "2")),
        lambda: Condition("label", "holds", ("core",)),
        lambda: Condition("Label", "=", ("core",)),
        lambda: Condition("no", "=", ("core",)),
        lambda: Condition("label", "=", ("",)),
        lambda: Condition("label", "=", ("a\nb",)),
        lambda: Condition("label", "=", ("a\x7fb",)),
        lambda: Condition("label", "is", ("core",)),
    ]
    refusals = []
    for make in made_wrong:
        with pytest.raises(filters.Invalid) as invalid:
            make()
        refusals.append((invalid.value.place, invalid.value.words.startswith(NO_TREE)))

    assert refusals == [(0, True)] * len(made_wrong)
    assert filters.parsed("") == And(()) and filters.as_json(And(())) == {"and": []}


def test_all_of_and_any_of_make_a_tree_of_any_number_of_nodes():
    """Rule 959: code joins nodes with all_of and any_of, which give the node itself where there is one, and for
    no node the empty filter, which keeps all; nothing keeps nothing, so any_of of no node is refused."""
    a, b = Condition("label", "=", ("a",)), Condition("label", "=", ("b",))

    assert (filters.all_of([]), filters.all_of([a]), filters.all_of([a, b]), filters.all_of(iter((a, b, a)))) == (And(()), a, And((a, b)), And((a, b, a)))
    assert (filters.any_of([a]), filters.any_of((a, b))) == (a, Or((a, b)))
    with pytest.raises(filters.Invalid):
        filters.any_of([])


@pytest.mark.parametrize("case", TREES, ids=[case["name"] for case in TREES])
def test_a_tree_is_written_back_in_one_form(case):
    """Rule 960: the tree of each case is written as the text the case gives, which parses to that same tree, is
    written back as itself, and is no longer than the text it came from."""
    back = filters.written(filters.tree_of(case["tree"]))

    assert back == case["canonical"]
    assert filters.parsed(back) == filters.parsed(case["text"])
    assert filters.written(filters.parsed(back)) == back
    assert len(back) <= len(case["text"])


# A tree that code builds, with values and words that only quotes can hold, and the text it is written as.
BUILT = [
    (Condition("label", "=", ("a b", "c,d", ">x", "<=y", "e..f", 'g"h', "i\\j", "(k)", "-l", "é", "m:n")), 'label:"a b","c,d",">x","<=y","e..f","g\\"h",i\\j,"(k)",-l,é,m:n'),
    (Condition("label", "=", (" ", "a\\ b", "\\", '"')), 'label:" ","a\\\\ b",\\,"\\""'),
    (And(tuple(Condition("text", "holds", (word,)) for word in ("AND", "OR", "NOT", "and", "-x", "a:b", "10:30", "x y", "x,y", "é:e", "a(b", ">3", "a..b", 'q"'))), '"AND" "OR" "NOT" and "-x" "a:b" 10:30 "x y" x,y "é:e" "a(b" >3 a..b "q\\""'),
    (And(tuple(Condition("text", "holds", (word,)) for word in (",", "x,", ",x:y", "x,y:z", "a...b", "a.", ".b"))), ', x, ,x:y "x,y:z" a...b a. .b'),
    (Condition("created", ">=", ("a..b",)), 'created:>="a..b"'),
    (And((Condition("created", "<", ("=a",)), Condition("created", ">", ("=b",)), Condition("created", "<=", ("=c",)), Condition("created", "=", ("=d",)))), 'created:<"=a" created:>"=b" created:<==c created:=d'),
    (And((Condition("created", ">=", (">a",)), Condition("created", "<=", ("b c",)))), 'created:">a".."b c"'),
    (And((Condition("created", ">=", ("2026.",)), Condition("created", "<=", ("x",)))), 'created:"2026."..x'),
    (And((Condition("created", ">=", ("a",)), Condition("created", "<=", (".x",)))), 'created:a..".x"'),
    (And((Condition("created", ">=", (".",)), Condition("created", "<=", (".",)))), 'created:".".."."'),
    (And((Condition("created", ">=", (".a",)), Condition("created", "<=", ("b.",)))), "created:.a..b."),
    (And((Condition("created", ">=", ("a.",)), Condition("created", "<=", ("b",)), Condition("created", "=", ("c.", ".d")))), "created:>=a. created:<=b created:c.,.d"),
    (And((Condition("created", "<=", ("b",)), Condition("created", ">=", ("a",)))), "created:<=b created:>=a"),
    (And((Condition("created", ">=", ("a",)), Condition("updated", "<=", ("b",)))), "created:>=a updated:<=b"),
    (And((Condition("created", ">=", ("a",)), Condition("created", "<=", ("b",)), Condition("label", "has"))), "created:>=a created:<=b has:label"),
    (Not(Not(Not(Condition("twin", "has")))), "-(-no:twin)"),
    (Not(And((Not(Condition("twin", "has")), Not(Or((Condition("label", "has"), Not(Condition("text", "holds", ("x",))))))))), "-(no:twin -(has:label OR -x))"),
    (Or((And((Or((Condition("is", "=", ("a",)), Condition("is", "=", ("b",)))), Condition("is", "=", ("c",)))), Condition("is", "=", ("d",)))), "(is:a OR is:b) is:c OR is:d"),
    (Condition("text", "=", ("x",)), "text:x"),
]


@pytest.mark.parametrize(("tree", "text"), BUILT, ids=[text for _, text in BUILT])
def test_a_tree_that_code_built_is_written_as_a_filter_that_reads_back(tree, text):
    """Rule 960: a tree made by code is written in the one form, in quotes whatever the parse would read otherwise,
    and parses back to itself."""
    assert filters.written(tree) == text
    assert filters.parsed(text) == tree


def test_every_tree_has_a_text_that_parses_back_to_it():
    """Rules 959 and 960: of 500 trees built from the four kinds of node, with a range for more than one node in
    ten and with values of the characters the language gives a meaning, each whose text is no longer than a
    filter may be reads back from its JSON form and is written as a text that parses to the same tree and is
    written back as itself."""
    chosen = random.Random(952)
    letters = ["a", "b", " ", '"', "\\", ",", "(", ")", ":", "-", ".", "..", "<", ">", "=", "O", "R", "AND", "é", "\t"]

    def value() -> str:
        return "".join(chosen.choice(letters) for _ in range(chosen.randint(1, 4)))

    def node(depth: int) -> filters.Node:
        kind = chosen.choice(["and", "or", "not", "condition", "condition", "word", "range"] if depth < 3 else ["condition", "word", "range"])
        if kind == "range":
            made.append(kind)
            return And((Condition("created", ">=", (value(),)), Condition("created", "<=", (value(),))))
        if kind in ("and", "or"):
            return (And if kind == "and" else Or)(tuple(node(depth + 1) for _ in range(chosen.randint(2, 3))))
        if kind == "not":
            return Not(node(depth + 1))
        if kind == "word":
            return Condition("text", "holds", (value(),))
        op = chosen.choice(["=", "=", "has", ">=", "<=", ">", "<"])
        return Condition(chosen.choice(["label", "created", "is", "blocked-by"]), op, () if op == "has" else tuple(value() for _ in range(chosen.randint(1, 3) if op == "=" else 1)))

    held = 0
    made = []
    for _ in range(500):
        tree = node(0)
        text = filters.written(tree)
        if len(text) <= filters.LENGTH:
            assert filters.tree_of(json.loads(json.dumps(filters.as_json(tree)))) == tree, text
            assert filters.parsed(text) == tree and filters.written(filters.parsed(text)) == text, text
            held += 1

    assert held > 450 and len(made) > 200


# The table of the tests, of a kind of thing of its own.

TABLE = filters.Table(
    "a book",
    (
        Attribute("state", filters.CHOICE, ("on the shelf", "lent", "lost"), empty=False),
        Attribute("cover", filters.CHOICE, ("hard", "soft")),
        Attribute("shelf", filters.ONE),
        Attribute("tag", filters.SET),
        Attribute("series", filters.THING),
        Attribute("bought", filters.DAY, empty=False),
        Attribute("due", filters.DAY),
        Attribute("is", filters.PROPERTIES, ("lent", "overdue", "new"), empty=False),
    ),
)
NAMES = "a filter names bought, cover, due, is, series, shelf, state and tag"
STATES = 'it takes "on the shelf", lent and lost'
NO_DAY = "only a day takes >, >=, <, <= and a..b"
AS_A_DAY = "a day is written as 2026-12-01"
# A text that parses, with the place and the words that the check refuses it with.
UNCHECKED = [
    ("an attribute that the table lacks", "titel:atlas", 1, f'"titel" at 1 is no attribute of a book: {NAMES}'),
    ("one that it lacks, after another term", "tag:maps titel:atlas", 10, f'"titel" at 10 is no attribute of a book: {NAMES}'),
    ("one that it lacks, in a group under a minus", "-(tag:maps OR titel:1)", 15, f'"titel" at 15 is no attribute of a book: {NAMES}'),
    ("has: of one that it lacks", "has:titel", 5, f'"titel" at 5 is no attribute of a book: {NAMES}'),
    ("no: of one that it lacks", "no:titel", 4, f'"titel" at 4 is no attribute of a book: {NAMES}'),
    ("the text is no attribute that a filter names", "text:atlas", 1, f'"text" at 1 is no attribute of a book: {NAMES}'),
    ("nor one that is there or not", "has:text", 5, f'"text" at 5 is no attribute of a book: {NAMES}'),
    ("has: of a value of a fixed list that is always there", "has:state", 5, '"state" at 5 is never empty, so has: and no: do not take it'),
    ("no: of a day that is always there", "tag:maps no:bought", 13, '"bought" at 13 is never empty, so has: and no: do not take it'),
    ("has: of the properties", "has:is", 5, '"is" at 5 is never empty, so has: and no: do not take it'),
    ("a comparison of a set", "tag:>3", 1, f'"tag" at 1 is no day: {NO_DAY}'),
    ("a range of one value", "shelf:a..b", 1, f'"shelf" at 1 is no day: {NO_DAY}'),
    ("a comparison of a value of a fixed list", "tag:maps state:<lent", 10, f'"state" at 10 is no day: {NO_DAY}'),
    ("a comparison of a thing", "series:>=7", 1, f'"series" at 1 is no day: {NO_DAY}'),
    ("a comparison of a property", "is:<=new", 1, f'"is" at 1 is no day: {NO_DAY}'),
    ("a value that the fixed list lacks", "state:gone", 7, f'"gone" at 7 is no value of state: {STATES}'),
    ("the second of two values", "state:lent,gone", 12, f'"gone" at 12 is no value of state: {STATES}'),
    ("a value in quotes, by its quote", 'tag:maps -state:"Gone away"', 17, f'"Gone away" at 17 is no value of state: {STATES}'),
    ("the place is one of the text as it was typed, not as it is written back", "  tag:maps AND NOT state:gone", 26, f'"gone" at 26 is no value of state: {STATES}'),
    ("a value that a fixed list which may be empty lacks", "cover:cloth", 7, '"cloth" at 7 is no value of cover: it takes hard and soft'),
    ("a property that is none", "is:starred", 4, '"starred" at 4 is no value of is: it takes lent, overdue and new'),
    ("a word that is no day", "bought:>=yesterday", 10, f'"yesterday" at 10 is no day: {AS_A_DAY}'),
    ("the last day of a range", "bought:2026-12-01..today", 20, f'"today" at 20 is no day: {AS_A_DAY}'),
    ("a day that no month has", "due:2026-02-30", 5, f'"2026-02-30" at 5 is no day: {AS_A_DAY}'),
    ("a day of fewer digits", "due:2026-2-3", 5, f'"2026-2-3" at 5 is no day: {AS_A_DAY}'),
    ("a day without hyphens", "due:20261201", 5, f'"20261201" at 5 is no day: {AS_A_DAY}'),
    ("a day with a time", "due:<2026-12-01T10:00", 6, f'"2026-12-01T10:00" at 6 is no day: {AS_A_DAY}'),
    ("a day of other digits", "due:２０２６-12-01", 5, f'"２０２６-12-01" at 5 is no day: {AS_A_DAY}'),
    ("the first of two refusals", "titel:1 state:gone", 1, f'"titel" at 1 is no attribute of a book: {NAMES}'),
]
CHECKED = [
    "",
    'atlas -"night sky"',
    'state:LENT,"On The Shelf"',
    "cover:Hard,soft has:cover no:cover",
    "shelf:north has:shelf no:shelf",
    "tag:maps,field has:tag -no:tag",
    "series:7,7-the-skies no:series",
    "bought:2026-12-01 bought:>=2026-12-01 bought:>2026-12-01 bought:<2026-12-01 bought:<=2026-12-01 bought:2026-12-01..2026-12-21 bought:2026-12-01,2024-02-29",
    "due:2026-12-01..2026-12-21 has:due no:due",
    "is:LENT,new -is:overdue",
    "(state:lent OR -tag:maps) NOT (shelf:north due:<2026-12-01)",
]


@pytest.mark.parametrize(("text", "place", "words"), [case[1:] for case in UNCHECKED], ids=[case[0] for case in UNCHECKED])
def test_the_check_refuses_what_the_table_does_not_take(text, place, words):
    """Rules 961 and 962: an attribute that the table lacks, with the attributes it has; has: and no: of an
    attribute that is never empty; a comparison or a range of what is no day; a value that a fixed list lacks,
    with the list; and a value that is no day; each with the place of what is refused, and the first of them in
    the order of the text."""
    with pytest.raises(filters.Invalid) as invalid:
        filters.checked(filters.parsed(text), TABLE)

    assert (invalid.value.place, invalid.value.words) == (place, words)
    assert [refusal for refusal in CHECK_REFUSALS if form(refusal).fullmatch(words)] != []


def test_every_refusal_of_the_check_has_a_case():
    assert [words for words in CHECK_REFUSALS if not any(form(words).fullmatch(case[3]) for case in UNCHECKED)] == []


@pytest.mark.parametrize("text", CHECKED)
def test_the_check_takes_each_type_with_its_operators_and_answers_the_tree(text):
    """Rule 961: every type takes one of its values; a day takes the comparisons and a range too; has: and no:
    take what can be empty; and a value is one of a fixed list whatever its case. What is checked is answered as
    it was given."""
    tree = filters.parsed(text)

    assert filters.checked(tree, TABLE) is tree


def test_a_tree_that_code_built_is_checked_by_the_places_of_its_text():
    """Rules 961 and 962: a tree that was not read from a text has no places, so the check names those of the
    text it is written as, and so it does where one condition of a tree has no place. A tree that code joined of
    the trees of two texts keeps the places of each, so its refusal names the place in the text that was typed."""
    lacking = Condition("titel", "=", ("atlas",))
    built = And((Condition("tag", "=", ("maps",)), Not(Condition("state", "=", ("lent", "Gone away")))))
    of_two_texts = filters.all_of([filters.parsed("tag:maps"), filters.parsed("state:gone")])
    of_a_text_and_a_node = filters.all_of([filters.parsed("tag:maps"), Condition("state", "=", ("gone",))])
    refusals = []
    for tree in (lacking, built, filters.tree_of(filters.as_json(built)), of_two_texts, of_a_text_and_a_node):
        with pytest.raises(filters.Invalid) as invalid:
            filters.checked(tree, TABLE)
        refusals.append((invalid.value.place, invalid.value.words))

    assert filters.written(built) == 'tag:maps -state:lent,"Gone away"'
    assert filters.written(of_two_texts) == filters.written(of_a_text_and_a_node) == "tag:maps state:gone"
    assert refusals == [
        (1, f'"titel" at 1 is no attribute of a book: {NAMES}'),
        *[(22, f'"Gone away" at 22 is no value of state: {STATES}')] * 2,
        (7, f'"gone" at 7 is no value of state: {STATES}'),
        (16, f'"gone" at 16 is no value of state: {STATES}'),
    ]
    assert filters.checked(And((Condition("tag", "=", ("maps",)), Condition("due", "has"))), TABLE) == filters.parsed("tag:maps has:due")


WRONG_TABLES = [
    ("a name twice", (Attribute("tag", filters.SET), Attribute("tag", filters.ONE))),
    ("a name in capitals", (Attribute("Tag", filters.SET),)),
    ("the name has", (Attribute("has", filters.SET),)),
    ("the name no", (Attribute("no", filters.ONE),)),
    ("the name of the text", (Attribute("text", filters.ONE),)),
    ("a type that is none", (Attribute("tag", "list"),)),
    ("a fixed list with no value", (Attribute("state", filters.CHOICE),)),
    ("properties with no word", (Attribute("is", filters.PROPERTIES),)),
    ("a list of values for a set", (Attribute("tag", filters.SET, ("maps",)),)),
    ("a list of values for a day", (Attribute("due", filters.DAY, ("2026-12-01",)),)),
]


@pytest.mark.parametrize("attributes", [case[1] for case in WRONG_TABLES], ids=[case[0] for case in WRONG_TABLES])
def test_a_table_names_each_attribute_once_with_a_type_and_a_fixed_list_where_the_type_has_one(attributes):
    """Rule 961: a table is no input of a user, so one that is none fails as a mistake of the code that made it."""
    with pytest.raises(ValueError, match="no table of attributes"):
        filters.Table("a book", attributes)


def test_a_table_answers_an_attribute_by_its_name():
    assert TABLE.of("due") == Attribute("due", filters.DAY) and TABLE.of("titel") is None and TABLE.of("text") is None
    assert filters.TYPES == (filters.CHOICE, filters.ONE, filters.SET, filters.THING, filters.DAY, filters.PROPERTIES)
    assert len(set(filters.TYPES)) == 6


def moment(text: str) -> int:
    """A time written as 2026-12-01 23:59:59, in UTC, in seconds since the epoch."""
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).timestamp())


# Four books, each as what a reader of its attributes gives: one text or a list, a time in seconds, or nothing.
BOOKS = {
    "1-atlas": {"text": ["1-atlas", "Atlas of the Night Sky"], "state": "on the shelf", "cover": "Hard", "shelf": "North", "tag": ["Maps", "night"], "series": ["7-the-skies"], "bought": moment("2026-12-01 00:00:00"), "is": ["new"]},
    "2-tides": {"text": ["2-tides", "Tide Tables"], "state": "Lent", "cover": "soft", "tag": ["maps", "sea"], "series": ["7-the-skies", "12-field-guides"], "bought": moment("2026-12-01 23:59:59"), "due": moment("2026-12-21 23:59:59"), "is": ["lent"]},
    "3-moss": {"text": ["3-moss", "A Field Guide to Moss"], "state": "lent", "cover": "hard", "shelf": "south", "tag": ["field"], "series": "12-field-guides", "bought": moment("2026-12-02 00:00:00"), "due": moment("2026-12-22 00:00:00"), "is": ["lent", "overdue"]},
    "4-roads": {"text": ["4-roads", "Die Straße nach Süden"], "state": "lost", "shelf": "North", "tag": [], "series": None, "bought": moment("2026-11-30 23:59:59"), "is": []},
}
ALL = sorted(BOOKS)
ATLAS, TIDES, MOSS, ROADS = ALL
# A filter and the books it keeps.
WALKS = [
    ("an empty filter keeps all", "", ALL),
    ("a word in the title", "night", [ATLAS]),
    ("a word in the name", "3-mo", [MOSS]),
    ("a word in neither", "comet", []),
    ("a word in other case", "FIELD", [MOSS]),
    ("a word folded as no lowercase makes it", "STRASSE süden", [ROADS]),
    ("two words, each held", "guide moss", [MOSS]),
    ("two words, one of them held by no book that holds the other", "guide night", []),
    ("words in quotes, held together", '"field guide"', [MOSS]),
    ("words in quotes in another order", '"guide field"', []),
    ("words in quotes are held by the name or by the title, never by the two as one text", '"atlas atlas"', []),
    ("a word and its negation", "-atlas", [TIDES, MOSS, ROADS]),
    ("a value of a fixed list", "state:lent", [TIDES, MOSS]),
    ("a value of a fixed list in other case", 'state:LENT,"On The Shelf"', [ATLAS, TIDES, MOSS]),
    ("the negation of a value of a fixed list", "-state:lent", [ATLAS, ROADS]),
    ("a value of a fixed list that is not there is false", "cover:hard", [ATLAS, MOSS]),
    ("and so its negation is true", "-cover:hard", [TIDES, ROADS]),
    ("a value of a fixed list that is there", "has:cover", [ATLAS, TIDES, MOSS]),
    ("a value of a fixed list that is not there", "no:cover", [ROADS]),
    ("one value", "shelf:north", [ATLAS, ROADS]),
    ("one of two values", "shelf:NORTH,south", [ATLAS, MOSS, ROADS]),
    ("one value twice is both, which no single value is", "shelf:north shelf:south", []),
    ("one value that is there", "has:shelf", [ATLAS, MOSS, ROADS]),
    ("one value that is not there", "no:shelf", [TIDES]),
    ("a condition on a value that is not there is false", "shelf:north OR shelf:south", [ATLAS, MOSS, ROADS]),
    ("and so its negation is true", "-shelf:north", [TIDES, MOSS]),
    ("a set that holds the value", "tag:maps", [ATLAS, TIDES]),
    ("a set that holds one of two", "tag:night,FIELD", [ATLAS, MOSS]),
    ("a set that holds both", "tag:maps tag:sea", [TIDES]),
    ("a set that is not empty", "has:tag", [ATLAS, TIDES, MOSS]),
    ("a set that is empty", "no:tag", [ROADS]),
    ("the negation of a set that holds a value", "-tag:maps", [MOSS, ROADS]),
    ("a thing by its id", "series:7", [ATLAS, TIDES]),
    ("a thing by its full name", "series:7-the-skies", [ATLAS, TIDES]),
    ("a thing by its full name in other case", "series:12-FIELD-guides", [TIDES, MOSS]),
    ("an id is the whole id", "series:1", []),
    ("a thing by neither its full name nor its id", "series:7-the", []),
    ("one of two things", "series:7,12", [ATLAS, TIDES, MOSS]),
    ("no thing", "no:series", [ROADS]),
    ("a day alone is that whole day", "bought:2026-12-01", [ATLAS, TIDES]),
    ("a day and after starts as the day starts", "bought:>=2026-12-01", [ATLAS, TIDES, MOSS]),
    ("after starts as the day ends", "bought:>2026-12-01", [MOSS]),
    ("before ends as the day starts", "bought:<2026-12-01", [ROADS]),
    ("a day and before ends as the day ends", "bought:<=2026-12-01", [ATLAS, TIDES, ROADS]),
    ("a range runs from the start of its first day to the end of its last", "bought:2026-11-30..2026-12-01", [ATLAS, TIDES, ROADS]),
    ("a range of one day is that day", "bought:2026-12-01..2026-12-01", [ATLAS, TIDES]),
    ("a range whose last day is before its first keeps nothing", "bought:2026-12-02..2026-12-01", []),
    ("one of two days", "bought:2026-11-30,2026-12-02", [MOSS, ROADS]),
    ("a comparison with a time that is not there is false", "due:<=2026-12-21", [TIDES]),
    ("and so its negation is true", "-due:<=2026-12-21", [ATLAS, MOSS, ROADS]),
    ("a range of a time that is not there", "due:2026-12-01..2026-12-21 OR due:>2026-12-21", [TIDES, MOSS]),
    ("a day alone of a time that is not there is false", "due:2026-12-21", [TIDES]),
    ("and so its negation is true", "-due:2026-12-21", [ATLAS, MOSS, ROADS]),
    ("a day and after of a time that is not there is false", "due:>=2026-12-01", [TIDES, MOSS]),
    ("and so its negation is true", "-due:>=2026-12-01", [ATLAS, ROADS]),
    ("before a day of a time that is not there is false", "due:<2026-12-30", [TIDES, MOSS]),
    ("and so its negation is true", "-due:<2026-12-30", [ATLAS, ROADS]),
    ("after a day of a time that is not there is false", "due:>2026-12-01", [TIDES, MOSS]),
    ("and so its negation is true", "-due:>2026-12-01", [ATLAS, ROADS]),
    ("the negation of a range of a time that is not there is true", "-due:2026-12-01..2026-12-21", [ATLAS, MOSS, ROADS]),
    ("a time that is there", "has:due", [TIDES, MOSS]),
    ("a time that is not there", "no:due", [ATLAS, ROADS]),
    ("a property", "is:overdue", [MOSS]),
    ("one of two properties, in other case", "is:NEW,Overdue", [ATLAS, MOSS]),
    ("the negation of a property", "-is:lent", [ATLAS, ROADS]),
    ("and binds before OR, on the left", "tag:maps state:lent OR state:lost", [TIDES, ROADS]),
    ("and binds before OR, on the right", "state:lost OR tag:maps state:lent", [TIDES, ROADS]),
    ("parentheses change the order", "tag:maps (state:lent OR state:lost)", [TIDES]),
    ("the minus binds before and", "-state:lent tag:maps", [ATLAS]),
    ("the minus before a group", "-(state:lent tag:maps)", [ATLAS, MOSS, ROADS]),
    ("NOT binds before OR", "NOT state:lent OR tag:sea", [ATLAS, TIDES, ROADS]),
    ("the negation of no:", "-no:shelf", [ATLAS, MOSS, ROADS]),
    ("NOT of a group of has: and a value", "NOT (has:due OR state:lost)", [ATLAS]),
]


def kept(tree: filters.Node) -> list[str]:
    return [name for name in ALL if filters.matches(tree, TABLE, BOOKS[name].get)]


@pytest.mark.parametrize(("text", "books"), [case[1:] for case in WALKS], ids=[f"{n} {case[0]}" for n, case in enumerate(WALKS)])
def test_the_walk_answers_a_tree_for_one_thing(text, books):
    """Rule 963: the books that each filter keeps, read through the function that gives one attribute of a book;
    the text written back keeps the same."""
    tree = filters.checked(filters.parsed(text), TABLE)

    assert kept(tree) == books
    assert kept(filters.parsed(filters.written(tree))) == books


# One condition of each type with each operator that the type takes, a word and words in quotes.
EACH = [
    "atlas",
    '"night sky"',
    "state:lent",
    "cover:hard",
    "shelf:north",
    "tag:maps",
    "series:7",
    "series:7-the-skies",
    "is:new",
    "bought:2026-12-01",
    "due:2026-12-01",
    "due:>=2026-12-01",
    "due:<=2026-12-01",
    "due:>2026-12-01",
    "due:<2026-12-01",
    "due:2026-12-01..2026-12-21",
    "due:2026-12-01,2026-12-21",
    "has:cover",
    "has:shelf",
    "has:tag",
    "has:series",
    "has:due",
]


@pytest.mark.parametrize("text", EACH)
def test_a_condition_on_a_value_that_is_not_there_is_false_and_its_negation_true(text):
    """Rule 963: of a thing that has nothing, every condition is false and its negation true, for each type, each
    operator that the type takes and the search of the text, whether the reader gives nothing or a list of
    nothing. A later translation to a query must keep exactly this, since SQL does otherwise by default."""
    tree = filters.checked(filters.parsed(text), TABLE)
    negation = filters.checked(filters.parsed(f"-{text}"), TABLE)

    assert negation == Not(tree)
    for nothing in (None, [], ()):
        assert (filters.matches(tree, TABLE, lambda attribute, nothing=nothing: nothing), filters.matches(negation, TABLE, lambda attribute, nothing=nothing: nothing)) == (False, True)


def test_only_a_thing_is_named_by_its_id():
    """Rule 963: the id of a name stands for the name where the attribute is a THING and nowhere else: a label or
    a milestone that starts as an id does is one value, which a filter names whole."""
    read = {"shelf": "3-north", "tag": ["7-wonders", "maps"], "series": ["7-the-skies"], "state": "lent", "cover": "hard", "is": ["new"]}.get
    texts = ["series:7", "series:7-the-skies", "tag:7", "tag:7-wonders", "shelf:3", "shelf:3-north", "-tag:7", "-shelf:3"]

    assert [filters.matches(filters.checked(filters.parsed(text), TABLE), TABLE, read) for text in texts] == [True, True, False, True, False, True, True, True]
    for kind in (filters.CHOICE, filters.PROPERTIES):
        fixed = filters.Table("a book", (Attribute("state", kind, ("7", "7-lent")),))
        assert [filters.matches(filters.checked(filters.parsed(f"state:{value}"), fixed), fixed, {"state": "7-lent"}.get) for value in ("7", "7-lent")] == [False, True]


UNANSWERED = ["titel:atlas", "has:titel", "no:titel", "text:atlas", "has:text", "tag:<a", "shelf:a..b", "state:>=lent", "cover:>hard", "is:<=new", "series:>7", "due:yesterday", "due:>=today", "bought:soon,2026-12-01", "due:2026-02-30..2026-12-01"]


@pytest.mark.parametrize("text", UNANSWERED)
def test_the_walk_fails_on_a_tree_that_the_check_refuses_and_that_has_no_answer(text):
    """Rule 963: the walk answers a checked tree. A condition on an attribute that the table lacks, a comparison
    of what is no day and a day that is none have no answer, so the walk of a tree that skipped the check fails
    where it reaches one, for each of them alike, as a mistake of the code, whatever the thing holds."""
    tree = filters.parsed(text)

    with pytest.raises(filters.Invalid):
        filters.checked(tree, TABLE)
    for book in (*BOOKS.values(), {}):
        with pytest.raises(ValueError, match="no checked tree of a book: ") as mistake:
            filters.matches(tree, TABLE, book.get)
        assert not isinstance(mistake.value, common.Refused)


def test_the_walk_reads_only_the_attributes_that_the_answer_needs():
    """Rule 963: the walk asks for an attribute as it reaches a condition on it, and stops where an and or an or
    is decided."""
    asked = []

    def read(attribute: str):
        asked.append(attribute)
        return BOOKS[MOSS].get(attribute)

    answers = [filters.matches(filters.parsed(text), TABLE, read) for text in ("state:lost tag:field", "state:lent OR shelf:north", "-state:lent (night OR has:due)")]

    assert answers == [False, True, False]
    assert asked == ["state", "state", "state"]


def test_one_walk_folds_the_texts_of_an_attribute_once(monkeypatch):
    """Rule 963: for one thing, a walk reads and folds the texts of an attribute once, however many conditions of
    the filter compare them: the texts that a word is searched in, under a filter of many words, and the values
    of an attribute that a filter names many times. A condition folds each of its own values at most once, and
    the walk folds nothing else. So the texts of the thing are counted, each once and never again for each
    condition, and the values of the conditions are held to no more than once each, which a walk that folds
    them less often keeps. The book is one of the test's own, each attribute with its texts, and no value of
    the two filters is a text of it as the book holds it, which tells the two apart."""
    book = {"text": ["2-tides", "Tide Tables"], "tag": ["maps", "sea"], "series": ["7-the-skies", "12-field-guides"], "state": ["Lent"]}
    held = {text for texts in book.values() for text in texts}
    words = filters.checked(filters.parsed(" ".join(["TIDE", "TABLES", "2-T", "IDES"] * 30)), TABLE)
    named = filters.checked(filters.parsed("-tag:NIGHT " * 30 + "tag:SEA,FIELD series:12 -series:3,7-THE series:7-THE-SKIES state:LENT -state:lost"), TABLE)
    folds: Counter[str] = Counter()
    reads: list[str] = []
    fold = filters.folded

    def folded(value: str) -> str:
        folds[value] += 1
        return fold(value)

    def read(attribute: str) -> list[str] | None:
        reads.append(attribute)
        return book.get(attribute)

    def walked(tree: filters.Node) -> tuple[bool, Counter[str], Counter[str], list[str]]:
        """The answer, how often each text of the book was folded, what was folded beyond each value of each
        condition once, and the attributes in the order they were read."""
        own = Counter(value for one in filters.conditions(tree) for value in one.values)
        folds.clear()
        del reads[:]
        answer = filters.matches(tree, TABLE, read)
        of_the_book = Counter({text: count for text, count in folds.items() if text in held})
        return answer, of_the_book, folds - of_the_book - own, list(reads)

    monkeypatch.setattr(filters, "folded", folded)

    of_words = walked(words)
    of_names = walked(named)

    assert (len(list(filters.conditions(words))), len(list(filters.conditions(named)))) == (120, 36)
    assert held.isdisjoint(value for tree in (words, named) for one in filters.conditions(tree) for value in one.values)
    assert of_words == (True, Counter(book["text"]), Counter(), ["text"])
    assert of_names == (True, Counter([*book["tag"], *book["series"], *book["state"]]), Counter(), ["tag", "series", "state"])


def test_one_function_folds_every_value():
    """Rule 963: values are compared without regard to case by filters.folded, which is Python's casefold, and no
    other line of the module changes the case of a letter."""
    tree = ast.parse(Path(filters.__file__).read_text())
    changes = [node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr in ("casefold", "lower", "upper", "title", "capitalize", "swapcase")]
    (folding,) = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "folded"]

    assert (filters.folded("Straße"), filters.folded("ǅ"), filters.folded("In Progress")) == ("strasse", "ǆ", "in progress")
    assert changes == ["casefold"]
    assert [node.attr for node in ast.walk(folding) if isinstance(node, ast.Attribute)] == ["casefold"]


def test_a_day_starts_at_midnight_in_utc():
    """Rule 963: the start of a day in seconds since the epoch, and nothing for a text that is no day."""
    assert (filters.day_start("1970-01-01"), filters.day_start("1970-01-02")) == (0, 86400)
    assert filters.day_start("2026-12-01") == moment("2026-12-01 00:00:00")
    assert filters.day_start("2024-02-29") == moment("2024-02-29 00:00:00")
    assert [filters.day_start(text) for text in ("2026-02-29", "2026-13-01", "0000-01-01", "26-12-01", "2026-12-1", " 2026-12-01", "2026-12-01 ", "today", "")] == [None] * 9


def test_the_id_of_a_name_is_the_id_an_issue_has():
    """Rule 963: a value names a thing in full or by its id. The module is pure and stands before issues in the
    order of the modules, so it repeats the form of an id, which is the one of issues."""
    assert filters.ID.pattern == issues.LEADING_ID.pattern
    assert [filters.id_of(name) for name in ("412-fix-the-bar", "b12-fix", "7", "0-x", "fix-the-bar", "12x-y", "")] == ["412", "b12", "7", "0", None, None, None]


def test_the_module_is_pure():
    """Rule 958: the module runs no git and reads no file, no clock and no setting. Of CoDuck's modules it imports
    common alone, and names nothing of it but the refusal that a request answers as malformed and the control
    characters, which no value of CoDuck holds; of the standard library it imports what parses and compares, and
    of datetime the date alone, whose today it does not name."""
    tree = ast.parse(Path(filters.__file__).read_text())
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported_from = {(node.module, alias.name) for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) for alias in node.names}
    of_common = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "common"}
    of_date = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "date"}
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}

    assert imported == {"re"}
    assert {module for module, _ in imported_from} == {"__future__", "collections.abc", "dataclasses", "datetime", "coduck"}
    assert {name for module, name in imported_from if module in ("coduck", "datetime")} == {"common", "date"}
    assert of_common == {"Malformed", "CONTROL"}
    assert of_date <= {"fromisoformat", "toordinal"}
    assert names & {"open", "print", "input", "eval", "exec", "__import__", "git", "os", "sys", "time"} == set()


def test_the_page_is_the_specification_of_the_language():
    """Rule 965: the page has its parts in their order, the grammar line for line, each of the twenty examples in
    the part of the examples, the limits, the words of every refusal of the parse and of the check, each on a line
    of a block of its part, and the file of cases by its path in the package with each of its parts by name; the
    index of the pages, the README and the reference lead to it."""
    page = PAGE.read_text(encoding="utf-8")
    found = sections(page)
    examples = [case["text"] for case in CASES if case["name"].startswith("example ")]
    said = {line for block in BLOCK.findall(found.get("Errors", "")) for line in block.split("\n")}
    index = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")

    assert page.split("\n", 1)[0] == f"# {TITLE}"
    assert list(found) == PARTS
    assert [line for line in GRAMMAR if line not in found["The grammar"].split("\n")] == []
    assert [text for text in examples if f"`{text}`" not in found["Examples"]] == []
    assert len(re.findall(r"^[0-9]+\. ", found["Examples"], re.MULTILINE)) == 20
    assert [words for words in (*PARSE_REFUSALS, *CHECK_REFUSALS) if words not in said] == []
    assert "1000 characters" in found["Limits"] and "8 deep" in found["Limits"]
    assert f"{IN_THE_PACKAGE}/cases.json" in found["The cases"]
    assert [part for part in ("format", "cases", "name", "text", "tree", "canonical", "error", "place", "words", "world", "issues", "refused") if f"`{part}`" not in found["The cases"]] == []
    assert "filters.md" in LINK.findall(index)
    assert any(target.endswith("/docs/filters.md") for target in LINK.findall(readme))
    assert "filters.md" in LINK.findall(reference)


def test_the_tree_the_page_shows_is_the_tree_of_the_filter_it_shows():
    """Rule 965: the part on the tree shows one filter and its tree in the JSON form, which is the tree that the
    filter parses to."""
    part = sections(PAGE.read_text(encoding="utf-8"))["The tree"]
    (shown,) = re.findall(r"^```json\n(.*?)^```$", part, re.MULTILINE | re.DOTALL)
    (text,) = BLOCK.findall(part)

    assert filters.as_json(filters.parsed(text)) == json.loads(shown)


def test_docs_prints_the_page_and_lists_it(coduck, tmp_path):
    """Rule 965: coduck docs filters prints the page as docs/ holds it, and coduck docs lists it with its title."""
    printed = coduck(tmp_path, "docs", "filters")
    listed = coduck(tmp_path, "docs", "-j")

    assert (printed.status, printed.err) == (0, "")
    assert printed.out == PAGE.read_text(encoding="utf-8")
    assert (listed.status, listed.err) == (0, "")
    assert {"name": "filters", "title": TITLE} in json.loads(listed.out)


def test_the_installed_package_holds_the_cases_and_prints_the_page(tmp_path):
    """Rule 964: the package built and installed, as the sdist and from it the wheel, holds cases.json under
    stored/filter/1/ byte for byte and nothing else there, and its coduck docs filters prints the page."""
    uv = shutil.which("uv")
    assert uv, "the check builds and installs the package with uv"
    source = tmp_path / "source"
    shutil.copytree(ROOT / "src", source / "src", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "docs", source / "docs", ignore=shutil.ignore_patterns("pictures"))
    for named_by_the_metadata in ("LICENSE", "README.md", "pyproject.toml"):
        shutil.copy(ROOT / named_by_the_metadata, source / named_by_the_metadata)
    # A source tree on the import path would stand in for the installed package.
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"} | (REAL_UV or {})
    built = subprocess.run([uv, "build", "-q", f"{DOUBLE}offline", "-o", str(tmp_path / "dist"), str(source)], env=env, capture_output=True, text=True, timeout=60, check=False)
    assert built.returncode == 0, built.stderr
    (wheel,) = (tmp_path / "dist").glob("*.whl")
    isolated_run = [uv, "run", "-q", f"{DOUBLE}offline", f"{DOUBLE}no-project", f"{DOUBLE}isolated", f"{DOUBLE}python", sys.executable, f"{DOUBLE}with", str(wheel)]

    located = subprocess.run([*isolated_run, "python", "-c", "import coduck; print(coduck.__file__)"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    printed = subprocess.run([*isolated_run, "coduck", "docs", "filters"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)

    assert located.returncode == 0, located.stderr
    package = Path(located.stdout.strip()).parent
    assert not package.resolve().is_relative_to(ROOT)
    shipped = package / IN_THE_PACKAGE
    assert sorted(path.name for path in shipped.iterdir()) == ["cases.json"]
    assert (shipped / "cases.json").read_bytes() == CASES_FILE.read_bytes()
    assert (printed.returncode, printed.stdout) == (0, PAGE.read_bytes())
