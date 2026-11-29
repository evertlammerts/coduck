"""The cases by which the page reads runnable blocks and their outputs: the first line of a block (rule 69), the
blocks that are one script (rule 70), the output block (rule 71) and the table that DuckDB's command line program
draws, which the page reads back into cells (rule 77).

The drawn tables are real: printed by DuckDB's command line programs 1.5.6 and 2.0.1, started with a clean
environment, 2.0.1 with its option -no-agent, after SET memory_limit='1GB' and SET threads=2, with .maxwidth 80
where a table is cut, and errors in the order the program printed them. A name ending in _156 or _201 is the output
of that version alone; the others are the same on both. The two outputs of 1500 rows are in the folder drawn, as
DuckDB printed them with .maxrows 2000. POLARS is a real table that the polars package printed, which is no table of
DuckDB's. No test starts DuckDB."""

from pathlib import Path

FENCE = "`" * 3
DRAWN = Path(__file__).resolve().parent / "drawn"


def lines(*rows: str) -> str:
    """A printed text: the rows, each ended by a line end."""
    return "".join(row + "\n" for row in rows)


ROUNDED_156 = lines(
    "┌────────┬────────┐",
    "│ price  │ cents  │",
    "│ double │ double │",
    "├────────┼────────┤",
    "│  2.675 │   2.68 │",
    "│  0.125 │   0.13 │",
    "│  1.005 │    1.0 │",
    "│  0.015 │   0.02 │",
    "└────────┴────────┘",
)

ROUNDED_201 = lines(
    "┌────────┬────────┐",
    "│ price  │ cents  │",
    "│ double │ double │",
    "├────────┼────────┤",
    "│  2.675 │   2.67 │",
    "│  0.125 │   0.13 │",
    "│  1.005 │    1.0 │",
    "│  0.015 │   0.01 │",
    "└────────┴────────┘",
)

ONE_VALUE = lines(
    "┌────────┐",
    "│ answer │",
    "│ int32  │",
    "├────────┤",
    "│     42 │",
    "└────────┘",
)

NULLS = lines(
    "┌───────┬─────────┬─────────┬──────────────┐",
    "│   i   │    s    │    t    │      d       │",
    "│ int32 │ varchar │ varchar │ decimal(2,1) │",
    "├───────┼─────────┼─────────┼──────────────┤",
    "│  NULL │ x       │ NULL    │          1.5 │",
    "└───────┴─────────┴─────────┴──────────────┘",
)

EMPTY = lines(
    "┌───────┬─────────┐",
    "│   a   │    b    │",
    "│ int32 │ varchar │",
    "└───────┴─────────┘",
    "      0 rows     ",
)

NESTED = lines(
    "┌──────────────┬──────────────────────────────┬─────────────────────────┐",
    "│     list     │              st              │            m            │",
    "│   int32[]    │ struct(a integer, b varchar) │ map(varchar, integer[]) │",
    "├──────────────┼──────────────────────────────┼─────────────────────────┤",
    "│ [1, 2, NULL] │ {'a': 1, 'b': two}           │ {k=[1]}                 │",
    "└──────────────┴──────────────────────────────┴─────────────────────────┘",
)

PRICES_156 = lines(
    "┌────────┬────────┐",
    "│ price  │ cents  │",
    "│ double │ double │",
    "├────────┼────────┤",
    "│  0.005 │   0.01 │",
    "│  0.015 │   0.02 │",
    "│  0.025 │   0.03 │",
    "│  0.035 │   0.04 │",
    "│  0.045 │   0.05 │",
    "│  0.055 │   0.06 │",
    "│  0.065 │   0.07 │",
    "│  0.075 │   0.08 │",
    "│  0.085 │   0.09 │",
    "│  0.095 │    0.1 │",
    "│  0.105 │   0.11 │",
    "│  0.115 │   0.12 │",
    "│  0.125 │   0.13 │",
    "│  0.135 │   0.14 │",
    "│  0.145 │   0.14 │",
    "│  0.155 │   0.16 │",
    "│  0.165 │   0.17 │",
    "│  0.175 │   0.18 │",
    "│  0.185 │   0.19 │",
    "│  0.195 │    0.2 │",
    "│    ·   │     ·  │",
    "│    ·   │     ·  │",
    "│    ·   │     ·  │",
    "│  9.805 │   9.81 │",
    "│  9.815 │   9.82 │",
    "│  9.825 │   9.82 │",
    "│  9.835 │   9.84 │",
    "│  9.845 │   9.85 │",
    "│  9.855 │   9.86 │",
    "│  9.865 │   9.87 │",
    "│  9.875 │   9.88 │",
    "│  9.885 │   9.89 │",
    "│  9.895 │    9.9 │",
    "│  9.905 │    9.9 │",
    "│  9.915 │   9.91 │",
    "│  9.925 │   9.93 │",
    "│  9.935 │   9.94 │",
    "│  9.945 │   9.95 │",
    "│  9.955 │   9.96 │",
    "│  9.965 │   9.97 │",
    "│  9.975 │   9.98 │",
    "│  9.985 │   9.99 │",
    "│  9.995 │   9.99 │",
    "└────────┴────────┘",
    "     1000 rows   ",
    "    (40 shown)    ",
)

PRICES_201 = lines(
    "┌────────┬────────┐",
    "│ price  │ cents  │",
    "│ double │ double │",
    "├────────┼────────┤",
    "│  0.005 │   0.01 │",
    "│  0.015 │   0.01 │",
    "│  0.025 │   0.03 │",
    "│  0.035 │   0.04 │",
    "│  0.045 │   0.04 │",
    "│  0.055 │   0.06 │",
    "│  0.065 │   0.07 │",
    "│  0.075 │   0.07 │",
    "│  0.085 │   0.09 │",
    "│  0.095 │    0.1 │",
    "│  0.105 │    0.1 │",
    "│  0.115 │   0.12 │",
    "│  0.125 │   0.13 │",
    "│  0.135 │   0.14 │",
    "│  0.145 │   0.14 │",
    "│  0.155 │   0.15 │",
    "│  0.165 │   0.17 │",
    "│  0.175 │   0.17 │",
    "│  0.185 │   0.18 │",
    "│  0.195 │    0.2 │",
    "│    ·   │     ·  │",
    "│    ·   │     ·  │",
    "│    ·   │     ·  │",
    "│  9.805 │    9.8 │",
    "│  9.815 │   9.81 │",
    "│  9.825 │   9.82 │",
    "│  9.835 │   9.84 │",
    "│  9.845 │   9.85 │",
    "│  9.855 │   9.86 │",
    "│  9.865 │   9.87 │",
    "│  9.875 │   9.88 │",
    "│  9.885 │   9.88 │",
    "│  9.895 │   9.89 │",
    "│  9.905 │    9.9 │",
    "│  9.915 │   9.91 │",
    "│  9.925 │   9.93 │",
    "│  9.935 │   9.94 │",
    "│  9.945 │   9.95 │",
    "│  9.955 │   9.96 │",
    "│  9.965 │   9.96 │",
    "│  9.975 │   9.97 │",
    "│  9.985 │   9.98 │",
    "│  9.995 │   9.99 │",
    "└────────┴────────┘",
    "     1000 rows   ",
    "    (40 shown)    ",
)

CUT = lines(
    "┌───────┬─────────┬─────────────────────────┬───┬──────────────────────┬───────┐",
    "│   i   │  name   │            a            │ … │          c           │   d   │",
    "│ int64 │ varchar │         varchar         │ … │       varchar        │ int64 │",
    "├───────┼─────────┼─────────────────────────┼───┼──────────────────────┼───────┤",
    "│     0 │ name 0  │ long value long value … │ … │ third third third t… │     0 │",
    "│     1 │ name 1  │ long value long value … │ … │ third third third t… │     2 │",
    "│     2 │ name 2  │ long value long value … │ … │ third third third t… │     4 │",
    "└───────┴─────────┴─────────────────────────┴───┴──────────────────────┴───────┘",
    "  3 rows          use .last to show entire result          6 columns (5 shown)",
)

WIDE = lines(
    "┌───────┬───────┬───────┬───────┬───────┬───┬───────┬───────┬───────┬───────┐",
    "│  c01  │  c02  │  c03  │  c04  │  c05  │ … │  c15  │  c16  │  c17  │  c18  │",
    "│ int32 │ int32 │ int32 │ int32 │ int32 │ … │ int32 │ int32 │ int32 │ int32 │",
    "├───────┼───────┼───────┼───────┼───────┼───┼───────┼───────┼───────┼───────┤",
    "│     1 │     2 │     3 │     4 │     5 │ … │    15 │    16 │    17 │    18 │",
    "└───────┴───────┴───────┴───────┴───────┴───┴───────┴───────┴───────┴───────┘",
    "  1 rows        use .last to show entire result        18 columns (9 shown)",
)

WRAPPED = lines(
    "┌──────────────────────────────────────────────────────────────────────┬───────┐",
    "│                              long_text                               │  one  │",
    "│                               varchar                                │ int32 │",
    "├──────────────────────────────────────────────────────────────────────┼───────┤",
    "│ abcdefghijabcdefghijabcdefghijabcdefghijabcdefghijabcdefghijabcdefgh │     1 │",
    "│ ijabcdefghijabcdefghijabcdefghijabcdefghijabcdefghijabcdefghijabcdef │       │",
    "│ ghijabcdefghij                                                       │       │",
    "└──────────────────────────────────────────────────────────────────────┴───────┘",
)

BARS = lines(
    "┌────────────┬─────────┬────────────┐",
    "│ with │ bar │   cjk   │ Mixed Case │",
    "│   int32    │ varchar │  varchar   │",
    "├────────────┼─────────┼────────────┤",
    "│          1 │ 日本語  │ a          │",
    "└────────────┴─────────┴────────────┘",
)

ERROR_THEN_TABLE = lines(
    "Catalog Error: Table with name nope does not exist!",
    "Did you mean \"pg_enum\"?",
    "",
    "LINE 1: SELECT * FROM nope;",
    "                      ^^^^",
    "┌───────┬───────┐",
    "│   a   │   b   │",
    "│ int32 │ int32 │",
    "├───────┼───────┤",
    "│     1 │     2 │",
    "└───────┴───────┘",
)

PLAN_156 = lines(
    "",
    "┌─────────────────────────────┐",
    "│┌───────────────────────────┐│",
    "││       Physical Plan       ││",
    "│└───────────────────────────┘│",
    "└─────────────────────────────┘",
    "┌───────────────────────────┐",
    "│          SEQ_SCAN         │",
    "│    ────────────────────   │",
    "│    Table: memory.main.t   │",
    "│   Type: Sequential Scan   │",
    "│       Projections: a      │",
    "│                           │",
    "│           ~1 row          │",
    "└───────────────────────────┘",
)

PLAN_201 = lines(
    "╭─ Seq Scan ────────────╮",
    "│ Table: memory.main.t  │",
    "│ Type: Sequential Scan │",
    "│ Projections: a        │",
    "│ ~1 row                │",
    "╰───────────────────────╯",
)

BOX_MODE = lines(
    "┌───┬───┐",
    "│ a │ b │",
    "├───┼───┤",
    "│ 1 │ x │",
    "└───┴───┘",
)

TWO_RESULTS = lines(
    "┌──────────────┐",
    "│     half     │",
    "│ decimal(2,1) │",
    "├──────────────┤",
    "│          2.5 │",
    "└──────────────┘",
    "┌─────────┐",
    "│    w    │",
    "│ varchar │",
    "├─────────┤",
    "│ two     │",
    "└─────────┘",
)

DOT_VALUE = lines(
    "┌─────────┐",
    "│    d    │",
    "│ varchar │",
    "├─────────┤",
    "│ ·       │",
    "└─────────┘",
)

DOT_VALUES = lines(
    "┌─────────┬─────────┐",
    "│    a    │    b    │",
    "│ varchar │ varchar │",
    "├─────────┼─────────┤",
    "│ ·       │ …       │",
    "└─────────┴─────────┘",
)

DOT_AMONG_MANY = lines(
    "┌────────────┐",
    "│     v      │",
    "│  varchar   │",
    "├────────────┤",
    "│ ·          │",
    "│ 1          │",
    "│ 2          │",
    "│ 3          │",
    "│ 4          │",
    "│ 5          │",
    "│ 6          │",
    "│ 7          │",
    "│ 8          │",
    "│ 9          │",
    "│ 10         │",
    "│ 11         │",
    "│ 12         │",
    "│ 13         │",
    "│ 14         │",
    "│ 15         │",
    "│ 16         │",
    "│ 17         │",
    "│ 18         │",
    "│ 19         │",
    "│ ·          │",
    "│ ·          │",
    "│ ·          │",
    "│ 80         │",
    "│ 81         │",
    "│ 82         │",
    "│ 83         │",
    "│ 84         │",
    "│ 85         │",
    "│ 86         │",
    "│ 87         │",
    "│ 88         │",
    "│ 89         │",
    "│ 90         │",
    "│ 91         │",
    "│ 92         │",
    "│ 93         │",
    "│ 94         │",
    "│ 95         │",
    "│ 96         │",
    "│ 97         │",
    "│ 98         │",
    "│ 99         │",
    "└────────────┘",
    "   100 rows ",
    "  (40 shown) ",
)

# Real dots in the first rows, as many as DuckDB's own line of dots: only the lines after the first half of the rows
# shown stand for the rows left out.
DOTS_BEFORE_THE_GAP = DOT_AMONG_MANY.replace("│ 1          │\n│ 2          │\n", "│ ·          │\n│ ·          │\n")

# With .maxrows 5 DuckDB shows the first three rows, here dots, then its own line of dots, which is drawn as the
# values are, and the last two.
DOTS_ON_TOP = lines(
    "┌───────────┐",
    "│     v     │",
    "│  varchar  │",
    "├───────────┤",
    *["│ ·         │"] * 6,
    "│ 98        │",
    "│ 99        │",
    "└───────────┘",
    "  100 rows ",
    "  (5 shown) ",
)


def many_rows(rows: list[str]) -> str:
    """A drawn table of one varchar column holding the rows, each of at most eight characters."""
    return lines("┌──────────┐", "│    v     │", "│ varchar  │", "├──────────┤", *(f"│ {row:<8} │" for row in rows), "└──────────┘")


ROW_ADDED = lines(
    "┌────────┬────────┐",
    "│ price  │ cents  │",
    "│ double │ double │",
    "├────────┼────────┤",
    "│  2.675 │   2.67 │",
    "│  0.125 │   0.13 │",
    "│    0.5 │    0.5 │",
    "│  1.005 │    1.0 │",
    "│  0.015 │   0.01 │",
    "└────────┴────────┘",
)

MARKUP = lines(
    "┌──────────────────────────────────────┬─────────────────────┐",
    "│   <script>window.pwned=2</script>    │         a&b         │",
    "│               varchar                │       varchar       │",
    "├──────────────────────────────────────┼─────────────────────┤",
    "│ <img src=x onerror=\"window.pwned=1\"> │ \"quoted\" & 'single' │",
    "└──────────────────────────────────────┴─────────────────────┘",
)

LONG_WIDE = lines(
    "┌───────┬──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐",
    "│   i   │                                                                                                    w                                                                                                     │",
    "│ int64 │                                                                                                 varchar                                                                                                  │",
    "├───────┼──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤",
    "│     0 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     1 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     2 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     3 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     4 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     5 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     6 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     7 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     8 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│     9 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    10 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    11 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    12 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    13 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    14 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    15 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    16 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    17 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    18 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    19 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    20 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    21 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    22 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    23 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    24 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    25 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    26 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    27 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    28 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    29 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    30 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    31 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    32 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    33 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    34 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    35 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    36 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    37 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    38 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "│    39 │ wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide wide  │",
    "└───────┴──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘",
    "  40 rows                                                                                                                                                                                                2 columns",
)

PRICES_LONG_156 = (DRAWN / "prices-1500-156.txt").read_text()
PRICES_LONG_201 = (DRAWN / "prices-1500-201.txt").read_text()

# Polars draws a rule of three hyphens under each column name.
RULE = "-" * 3
POLARS = lines(
    "shape: (1, 2)",
    "┌───────┬───────┐",
    "│ price ┆ cents │",
    f"│ {RULE}   ┆ {RULE}   │",
    "│ f64   ┆ f64   │",
    "╞═══════╪═══════╡",
    "│ 2.675 ┆ 2.67  │",
    "└───────┴───────┘",
    "[2.67] 2.2.0",
)

PRICES_156_ROWS = [["0.005", "0.01"], ["0.015", "0.02"], ["0.025", "0.03"], ["0.035", "0.04"], ["0.045", "0.05"], ["0.055", "0.06"], ["0.065", "0.07"], ["0.075", "0.08"], ["0.085", "0.09"], ["0.095", "0.1"], ["0.105", "0.11"], ["0.115", "0.12"], ["0.125", "0.13"], ["0.135", "0.14"], ["0.145", "0.14"], ["0.155", "0.16"], ["0.165", "0.17"], ["0.175", "0.18"], ["0.185", "0.19"], ["0.195", "0.2"], ["9.805", "9.81"], ["9.815", "9.82"], ["9.825", "9.82"], ["9.835", "9.84"], ["9.845", "9.85"], ["9.855", "9.86"], ["9.865", "9.87"], ["9.875", "9.88"], ["9.885", "9.89"], ["9.895", "9.9"], ["9.905", "9.9"], ["9.915", "9.91"], ["9.925", "9.93"], ["9.935", "9.94"], ["9.945", "9.95"], ["9.955", "9.96"], ["9.965", "9.97"], ["9.975", "9.98"], ["9.985", "9.99"], ["9.995", "9.99"]]

# The rows of PRICES whose cents 2.0.1 prints otherwise than 1.5.6, counted from 0 among the rows shown, and what
# 2.0.1 prints there.
PRICES_DIFFER = [1, 4, 7, 10, 15, 17, 18, 20, 21, 28, 29, 36, 37, 38]
PRICES_201_CENTS = ["0.01", "0.04", "0.07", "0.1", "0.15", "0.17", "0.18", "9.8", "9.81", "9.88", "9.89", "9.96", "9.97", "9.98"]

# Two outputs of Python's print, as a Python block on two versions of duckdb would print them.
FETCHED_156 = lines("(2.675, 2.68)", "Python's own round: 2.67")
FETCHED_201 = lines("(2.675, 2.67)", "Python's own round: 2.67")
TRACEBACK = lines(
    "Traceback (most recent call last):",
    '  File "invoice.py", line 5, in <module>',
    "    print(rel.fetchone())",
    "          ^^^^^^^^^^^^",
    "AttributeError: 'DuckDBPyRelation' object has no attribute 'fetchone'",
)

KIND = "only a block marked python run or sql run runs"
MORE = "after run comes one file name and nothing more"
LONG = "a file name has at most 64 characters"


def plain_name(name: str) -> str:
    return f"{name} is no plain file name: it holds letters, digits, dots, hyphens and underscores only"


def folder(name: str) -> str:
    return f"{name} names a folder, not a file"


def runs(kind: str, name: str | None = None) -> dict:
    return {"kind": kind, "name": name}


def wrong(why: str) -> dict:
    return {"why": why}


# Rule 69: the info string of a fenced block, the words after its opening backticks, and what the page reads in it:
# a runnable block's kind and file name, why a block marked run does not run, or None for a block that is no
# runnable block and says nothing.
RUN_LINES = [
    ("python run", runs("python")),
    ("sql run", runs("sql")),
    ("python", None),
    ("sql", None),
    ("", None),
    ("python running", None),
    ("sql runs", None),
    ("output v1", None),
    ("python run  ", runs("python")),
    ("python\trun", runs("python")),
    ("Python run", runs("python")),
    ("SQL run", runs("sql")),
    ("PYTHON run", runs("python")),
    ("sql Run", None),
    ("bash run", wrong(KIND)),
    ("mermaid run", wrong(KIND)),
    ("run", None),
    ("output run", wrong(KIND)),
]

# Rule 69: the third word, a file name.
FILE_NAMES = [
    ("python run invoice.py", runs("python", "invoice.py")),
    ("sql run prices.sql", runs("sql", "prices.sql")),
    ("sql run   setup", runs("sql", "setup")),
    ("python run a_b-c.1.PY", runs("python", "a_b-c.1.PY")),
    ("python run .env", runs("python", ".env")),
    ("python run " + "a" * 64, runs("python", "a" * 64)),
    ("python run " + "a" * 65, wrong(LONG)),
    ("python run a.py b.py", wrong(MORE)),
    ("sql run prices.sql please", wrong(MORE)),
    ("python run dir/a.py", wrong(plain_name("dir/a.py"))),
    ("python run ../a.py", wrong(plain_name("../a.py"))),
    ("python run C:\\a.py", wrong(plain_name("C:\\a.py"))),
    ("python run café.py", wrong(plain_name("café.py"))),
    ('python run "a.py"', wrong(plain_name('"a.py"'))),
    ("python run .", wrong(folder("."))),
    ("python run ..", wrong(folder(".."))),
    ("python run ...", runs("python", "...")),
    ("sql run .sql", runs("sql", ".sql")),
]


def block(info: str, *rows: str, fence: str = FENCE) -> str:
    """A fenced block as Markdown: the opening line with its info string, the rows, and the closing line."""
    return lines(fence + info, *rows, fence)


def read(fields: list[tuple[str, str]], text: str, form: str = "full", version: str | None = "v1") -> dict:
    """How the page reads an output block: its version, the header fields in the order they stand, with names in
    lowercase, the form (full: a header and the empty line; lenient: header lines and then text with no empty line
    between; none: no header, all text) and the text."""
    return {"version": version, "plain": False, "fields": [list(f) for f in fields], "form": form, "text": text}


def plain(version: str) -> dict:
    """An output block of another version, which the page shows as a plain block."""
    return {"version": version, "plain": True}


BOX = lines("┌───┐", "│ a │", "└───┘")

# Rule 71: an output block as Markdown, and how the page reads it.
READS = [
    (
        "the form",
        block("output v1", "python: 3.14.0", "duckdb: 2.0.1 (8d78114e90)", "packages: pandas 2.2.3, numpy 2.1.0", "", "(2.675, 2.67)", "done"),
        read([("python", "3.14.0"), ("duckdb", "2.0.1 (8d78114e90)"), ("packages", "pandas 2.2.3, numpy 2.1.0")], "(2.675, 2.67)\ndone\n"),
    ),
    (
        "all six names",
        block("output v1", "python: 3.13.1", "duckdb: 1.5.6 (069cc9f9b5)", "packages: polars 2.2.0", "extensions: tpch, spatial", "exit: 1", "stopped: time limit 60 s", "", "x"),
        read([("python", "3.13.1"), ("duckdb", "1.5.6 (069cc9f9b5)"), ("packages", "polars 2.2.0"), ("extensions", "tpch, spatial"), ("exit", "1"), ("stopped", "time limit 60 s")], "x\n"),
    ),
    ("a drawn table as the text", block("output v1", "duckdb: 2.0.1 (8d78114e90)", "", *ROUNDED_201.splitlines()), read([("duckdb", "2.0.1 (8d78114e90)")], ROUNDED_201)),
    ("no v1, as a person may write it", block("output", "duckdb: 1.5.6", "", "x"), read([("duckdb", "1.5.6")], "x\n", version=None)),
    ("the first word in any case", block("Output v1", "duckdb: 1.5.6", "", "x"), read([("duckdb", "1.5.6")], "x\n")),
    ("the first word in capitals, with no version", block("OUTPUT", "duckdb: 1.5.6", "", "x"), read([("duckdb", "1.5.6")], "x\n", version=None)),
    ("an empty duckdb line is read as written", block("output v1", "duckdb:", "python: 3.13.1", "", "x"), read([("duckdb", ""), ("python", "3.13.1")], "x\n")),
    ("names in capitals, in any case", block("output v1", "DuckDB: v1.5.6", "PYTHON: 3.13.1", "Exit: 1", "", "x"), read([("duckdb", "v1.5.6"), ("python", "3.13.1"), ("exit", "1")], "x\n")),
    ("another order", block("output v1", "stopped: cancelled at 8 s", "exit: 1", "duckdb: 2.0.1", "", "x"), read([("stopped", "cancelled at 8 s"), ("exit", "1"), ("duckdb", "2.0.1")], "x\n")),
    ("no header", block("output v1", "(2.675, 2.68)", "Python's own round: 2.67"), read([], FETCHED_156, "none")),
    ("an empty header: the block starts with the empty line", block("output v1", "", *BOX.splitlines()), read([], BOX)),
    ("a first line that looks like a header but names none of the six", block("output v1", "total: 2.81", "", "x"), read([], "total: 2.81\n\nx\n", "none")),
    ("a name that goes on past one of the six", block("output v1", "duckdbx: 1", "", "x"), read([], "duckdbx: 1\n\nx\n", "none")),
    ("a space before the colon", block("output v1", "duckdb : 2.0.1", "", "x"), read([], "duckdb : 2.0.1\n\nx\n", "none")),
    ("an indented name", block("output v1", " duckdb: 2.0.1", "", "x"), read([], " duckdb: 2.0.1\n\nx\n", "none")),
    ("a text that holds a fence", block("output v1", "duckdb: 2.0.1", "", FENCE + "sql", "SELECT 1;", FENCE, fence="`" * 4), read([("duckdb", "2.0.1")], f"{FENCE}sql\nSELECT 1;\n{FENCE}\n")),
    ("an unknown version", block("output v2", "duckdb: 2.0.1", "", "x"), plain("v2")),
    ("more words after the version", block("output v1 extra", "duckdb: 2.0.1", "", "x"), plain("v1 extra")),
    ("a version in capitals is another version", block("output V1", "duckdb: 2.0.1", "", "x"), plain("V1")),
    ("no empty line after the header", block("output", "DuckDB: v1.5.6", *BOX.splitlines()), read([("duckdb", "v1.5.6")], BOX, "lenient", None)),
    ("a header and nothing printed", block("output v1", "duckdb: 2.0.1", ""), read([("duckdb", "2.0.1")], "")),
    ("a header alone, without the empty line", block("output v1", "duckdb: 2.0.1"), read([("duckdb", "2.0.1")], "", "lenient")),
    ("an empty block", block("output v1"), read([], "", "none")),
    ("the empty line alone", block("output v1", ""), read([], "")),
    ("the empty line may hold spaces and tabs", block("output v1", "duckdb: 2.0.1", " \t ", "x"), read([("duckdb", "2.0.1")], "x\n")),
    ("space around a value, and none after the colon", block("output v1", "duckdb:2.0.1", "python: \t3.14.0 \t", "", "x"), read([("duckdb", "2.0.1"), ("python", "3.14.0")], "x\n")),
    ("a name with no value", block("output v1", "duckdb: 2.0.1", "exit:", "", "x"), read([("duckdb", "2.0.1"), ("exit", "")], "x\n")),
    ("a name given twice keeps both", block("output v1", "duckdb: 1.5.6", "duckdb: 2.0.1", "", "x"), read([("duckdb", "1.5.6"), ("duckdb", "2.0.1")], "x\n")),
    ("duckdb as duckdb -version prints it", block("output v1", "duckdb: v2.0.1 (Cyanoptera) 8d78114e90", "", "x"), read([("duckdb", "v2.0.1 (Cyanoptera) 8d78114e90")], "x\n")),
    ("the text keeps its own empty lines", block("output v1", "duckdb: 2.0.1", "", "", "x", ""), read([("duckdb", "2.0.1")], "\nx\n\n")),
    ("a text line that looks like a header after the empty line", block("output v1", "duckdb: 2.0.1", "", "exit: 3"), read([("duckdb", "2.0.1")], "exit: 3\n")),
]


def written(*rows: str, fence: str = FENCE) -> str:
    return block("output v1", *rows, fence=fence)


# Rule 71: the header fields and the text the page writes an output block from; the block it writes; and what the
# page reads back from that block, its fields in the order written and its text.
WRITES = [
    ("a SQL output", {"duckdb": "2.0.1 (8d78114e90)"}, ROUNDED_201, written("duckdb: 2.0.1 (8d78114e90)", "", *ROUNDED_201.splitlines()), [("duckdb", "2.0.1 (8d78114e90)")], ROUNDED_201),
    (
        "a Python output, its header in the order of the form",
        {"packages": "pandas 2.2.3, numpy 2.1.0", "duckdb": "2.0.1 (8d78114e90)", "python": "3.14.0"},
        FETCHED_201,
        written("python: 3.14.0", "duckdb: 2.0.1 (8d78114e90)", "packages: pandas 2.2.3, numpy 2.1.0", "", *FETCHED_201.splitlines()),
        [("python", "3.14.0"), ("duckdb", "2.0.1 (8d78114e90)"), ("packages", "pandas 2.2.3, numpy 2.1.0")],
        FETCHED_201,
    ),
    (
        "all six names",
        {"stopped": "time limit 60 s", "exit": "1", "extensions": "tpch", "packages": "polars 2.2.0", "duckdb": "1.5.6", "python": "3.13.1"},
        "x\n",
        written("python: 3.13.1", "duckdb: 1.5.6", "packages: polars 2.2.0", "extensions: tpch", "exit: 1", "stopped: time limit 60 s", "", "x"),
        [("python", "3.13.1"), ("duckdb", "1.5.6"), ("packages", "polars 2.2.0"), ("extensions", "tpch"), ("exit", "1"), ("stopped", "time limit 60 s")],
        "x\n",
    ),
    (
        "lists and numbers",
        {"duckdb": "2.0.1", "packages": ["pandas 2.2.3", "numpy 2.1.0"], "extensions": ["tpch", "spatial"], "exit": 1},
        TRACEBACK,
        written("duckdb: 2.0.1", "packages: pandas 2.2.3, numpy 2.1.0", "extensions: tpch, spatial", "exit: 1", "", *TRACEBACK.splitlines()),
        [("duckdb", "2.0.1"), ("packages", "pandas 2.2.3, numpy 2.1.0"), ("extensions", "tpch, spatial"), ("exit", "1")],
        TRACEBACK,
    ),
    ("empty values are left out", {"duckdb": "2.0.1", "packages": [], "extensions": "", "exit": None}, "x\n", written("duckdb: 2.0.1", "", "x"), [("duckdb", "2.0.1")], "x\n"),
    ("no header", {}, "x\n", written("", "x"), [], "x\n"),
    ("nothing printed", {"duckdb": "2.0.1"}, "", written("duckdb: 2.0.1", ""), [("duckdb", "2.0.1")], ""),
    ("a text without a line end at its end gets one", {"duckdb": "2.0.1"}, "x", written("duckdb: 2.0.1", "", "x"), [("duckdb", "2.0.1")], "x\n"),
    ("a text that holds a fence gets a longer fence", {"duckdb": "2.0.1"}, f"{FENCE}sql\nSELECT 1;\n{FENCE}\n", written("duckdb: 2.0.1", "", FENCE + "sql", "SELECT 1;", FENCE, fence="`" * 4), [("duckdb", "2.0.1")], f"{FENCE}sql\nSELECT 1;\n{FENCE}\n"),
    ("a run of four backticks gets a fence of five", {}, "a " + "`" * 4 + " b\n", written("", "a " + "`" * 4 + " b", fence="`" * 5), [], "a " + "`" * 4 + " b\n"),
    ("a first line that looks like a header stays text", {}, "duckdb: 1.5.6\n", written("", "duckdb: 1.5.6"), [], "duckdb: 1.5.6\n"),
    ("a text that starts and ends with empty lines", {"duckdb": "2.0.1"}, "\n\nx\n\n", written("duckdb: 2.0.1", "", "", "", "x", ""), [("duckdb", "2.0.1")], "\n\nx\n\n"),
    ("an exit status of 0 is left out", {"duckdb": "2.0.1", "exit": 0}, "x\n", written("duckdb: 2.0.1", "", "x"), [("duckdb", "2.0.1")], "x\n"),
    ("an exit status of 0 as text is left out", {"duckdb": "2.0.1", "exit": "0"}, "x\n", written("duckdb: 2.0.1", "", "x"), [("duckdb", "2.0.1")], "x\n"),
    ("Windows line ends are kept as lines", {"duckdb": "2.0.1"}, "a\r\nb\r\n", written("duckdb: 2.0.1", "", "a", "b"), [("duckdb", "2.0.1")], "a\nb\n"),
    ("a lone carriage return ends a line", {"duckdb": "2.0.1"}, "a\rb", written("duckdb: 2.0.1", "", "a", "b"), [("duckdb", "2.0.1")], "a\nb\n"),
    ("a NUL is written as the replacement character", {"duckdb": "2.0.1"}, "a\x00b\n", written("duckdb: 2.0.1", "", "a\ufffdb"), [("duckdb", "2.0.1")], "a\ufffdb\n"),
    ("a NUL in a value too", {"stopped": "why\x00not"}, "x\n", written("stopped: why\ufffdnot", "", "x"), [("stopped", "why\ufffdnot")], "x\n"),
]

# Header fields the page refuses to write: a value that holds a line break of any kind, and a name that is none of the
# six.
WRITE_REFUSED = [
    ("a value of two lines", {"duckdb": "2.0.1\n1.5.6"}),
    ("a value that ends in a carriage return", {"stopped": "time limit 60 s\r"}),
    ("a line separator", {"stopped": "a\u2028b"}),
    ("a paragraph separator", {"stopped": "a\u2029b"}),
    ("a next line character", {"packages": "a\x85b"}),
    ("a vertical tab and a form feed", {"extensions": "a\x0bb\x0cc"}),
    ("a name that is none of the six", {"duckdb": "2.0.1", "platform": "linux aarch64"}),
    ("an empty name", {"duckdb": "2.0.1", "": "x"}),
]


def table(names: list[str], types: list[str] | None, rows: list[list[str]], gap: int | None = None, gap_column: int | None = None, footer: tuple[str, ...] = ()) -> dict:
    """How the page reads a drawn table into cells: the column names, the types under them (None where the table
    shows none), the rows, where DuckDB left rows out (the number of rows above its line of dots), which column stands
    for the columns it left out, and the parts of the lines under the table."""
    return {"names": names, "types": types, "rows": rows, "gap": gap, "gapColumn": gap_column, "footer": list(footer)}


# Rule 77: a printed text, and the one table of DuckDB's that it is, or None when it is no such table.
TABLES = [
    ("doubles", ROUNDED_156, table(["price", "cents"], ["double", "double"], [["2.675", "2.68"], ["0.125", "0.13"], ["1.005", "1.0"], ["0.015", "0.02"]])),
    ("a result of one value", ONE_VALUE, table(["answer"], ["int32"], [["42"]])),
    ("NULL in numbers and in text", NULLS, table(["i", "s", "t", "d"], ["int32", "varchar", "varchar", "decimal(2,1)"], [["NULL", "x", "NULL", "1.5"]])),
    ("an empty result", EMPTY, table(["a", "b"], ["int32", "varchar"], [], footer=("0 rows",))),
    ("nested types", NESTED, table(["list", "st", "m"], ["int32[]", "struct(a integer, b varchar)", "map(varchar, integer[])"], [["[1, 2, NULL]", "{'a': 1, 'b': two}", "{k=[1]}"]])),
    ("many rows, with the line of dots and the row count", PRICES_156, table(["price", "cents"], ["double", "double"], PRICES_156_ROWS, gap=20, footer=("1000 rows", "(40 shown)"))),
    (
        "long text that DuckDB cuts, and the column of dots",
        CUT,
        table(
            ["i", "name", "a", "…", "c", "d"],
            ["int64", "varchar", "varchar", "…", "varchar", "int64"],
            [[str(i), f"name {i}", "long value long value …", "…", "third third third t…", str(2 * i)] for i in range(3)],
            gap_column=3,
            footer=("3 rows", "use .last to show entire result", "6 columns (5 shown)"),
        ),
    ),
    (
        "many columns",
        WIDE,
        table(
            ["c01", "c02", "c03", "c04", "c05", "…", "c15", "c16", "c17", "c18"],
            ["int32"] * 5 + ["…"] + ["int32"] * 4,
            [["1", "2", "3", "4", "5", "…", "15", "16", "17", "18"]],
            gap_column=5,
            footer=("1 rows", "use .last to show entire result", "18 columns (9 shown)"),
        ),
    ),
    (
        "a long value DuckDB wraps: each line is a row",
        WRAPPED,
        table(["long_text", "one"], ["varchar", "int32"], [["abcdefghij" * 6 + "abcdefgh", "1"], ["ij" + "abcdefghij" * 6 + "abcdef", ""], ["ghijabcdefghij", ""]]),
    ),
    ("names without types, as .mode box draws them", BOX_MODE, table(["a", "b"], None, [["1", "x"]])),
    ("a name that holds the line between cells is not read", BARS, None),
    ("an error and then a table is more than one table", ERROR_THEN_TABLE, None),
    ("two tables", TWO_RESULTS, None),
    ("a plan of 1.5.6", PLAN_156, None),
    ("a plan of 2.0.1", PLAN_201, None),
    ("a table of polars", POLARS, None),
    ("plain text", FETCHED_156, None),
    ("nothing", "", None),
    ("a row with a cell too few", ROUNDED_156.replace("│  0.125 │   0.13 │", "│  0.125   0.13 │"), None),
    ("a table without its last line", ROUNDED_156.replace("└────────┴────────┘\n", ""), None),
    ("a cell with no space at its edge", ROUNDED_156.replace("│  2.675 │", "│  2.675│ "), None),
    ("blank lines around one table", "\n" + ONE_VALUE + "\n", table(["answer"], ["int32"], [["42"]])),
    ("a value that is the dot of rows left out", DOT_VALUE, table(["d"], ["varchar"], [["·"]])),
    ("values that are the dots of rows and columns left out", DOT_VALUES, table(["a", "b"], ["varchar", "varchar"], [["·", "…"]])),
    (
        "a value of a dot among rows left out",
        DOT_AMONG_MANY,
        table(["v"], ["varchar"], [["·"]] + [[str(i)] for i in range(1, 20)] + [[str(i)] for i in range(80, 100)], gap=20, footer=("100 rows", "(40 shown)")),
    ),
    ("lines of dots with no footer that says rows were left out are rows", ROUNDED_156.replace("│  1.005 │    1.0 │", "│    ·   │     ·  │"), table(["price", "cents"], ["double", "double"], [["2.675", "2.68"], ["0.125", "0.13"], ["·", "·"], ["0.015", "0.02"]])),
    (
        "as many real dots as DuckDB's own line of dots, before it",
        DOTS_BEFORE_THE_GAP,
        table(["v"], ["varchar"], [["·"]] * 3 + [[str(i)] for i in range(3, 20)] + [[str(i)] for i in range(80, 100)], gap=20, footer=("100 rows", "(40 shown)")),
    ),
    ("real dots that run into DuckDB's own line of dots", DOTS_ON_TOP, table(["v"], ["varchar"], [["·"]] * 3 + [["98"], ["99"]], gap=3, footer=("100 rows", "(5 shown)"))),
]


def text_part(text: str) -> list:
    return ["text", text]


def table_part(text: str) -> list:
    return ["table", text]


# Rule 77: a printed text, and the parts the page shows it in: each table of DuckDB's and the text around them, with
# the lines each part holds.
PARTS = [
    ("one table", ROUNDED_201, [table_part(ROUNDED_201)]),
    ("an error and then a table", ERROR_THEN_TABLE, [text_part(ERROR_THEN_TABLE.split("┌")[0]), table_part("┌" + ERROR_THEN_TABLE.split("┌", 1)[1])]),
    ("two tables", TWO_RESULTS, [table_part(TWO_RESULTS.split("┌─────────┐")[0]), table_part("┌─────────┐" + TWO_RESULTS.split("┌─────────┐")[1])]),
    ("text between tables and after them", ROUNDED_201 + "a note\n" + EMPTY + "done\n", [table_part(ROUNDED_201), text_part("a note\n"), table_part(EMPTY), text_part("done\n")]),
    ("a plan is all text", PLAN_156, [text_part(PLAN_156)]),
    ("a table of polars is all text", POLARS, [text_part(POLARS)]),
    ("nothing", "", []),
]


def script(kind: str, name: str | None, part: int, parts: int, outputs: int = 0) -> list:
    return [kind, name, part, parts, outputs]


SQL_RUN = block("sql run", "SELECT 1;")
OUT = block("output v1", "duckdb: 2.0.1", "", "x")

# Rule 70: a Markdown text, and its runnable blocks in order: each one's kind, file name, which part of its script it
# is, of how many, and how many outputs follow it.
SCRIPTS = [
    ("blocks without a name are scripts of their own", SQL_RUN + "\n" + SQL_RUN, [script("sql", None, 1, 1), script("sql", None, 1, 1)]),
    (
        "blocks with one name are the parts of one script, in the order they stand",
        "# Invoice\n\n" + block("python run invoice.py", "a = 1") + "\nText.\n\n" + SQL_RUN + "\n" + block("python run invoice.py", "b = a") + "\n" + OUT + "\n## Totals\n\n" + block("python run invoice.py", "print(a + b)") + "\n" + OUT + "\n" + OUT,
        [script("python", "invoice.py", 1, 3), script("sql", None, 1, 1), script("python", "invoice.py", 2, 3, 1), script("python", "invoice.py", 3, 3, 2)],
    ),
    ("one name in two kinds is two scripts", block("python run shared", "x = 1") + block("sql run shared", "SELECT 1;") + block("python run shared", "print(x)"), [script("python", "shared", 1, 2), script("sql", "shared", 1, 1), script("python", "shared", 2, 2)]),
    ("names differ by case", block("sql run a.sql", "SELECT 1;") + block("sql run A.sql", "SELECT 2;"), [script("sql", "a.sql", 1, 1), script("sql", "A.sql", 1, 1)]),
    ("a block marked run wrongly is no part", block("sql run a.sql", "SELECT 1;") + block("sql run a.sql now", "SELECT 2;") + block("sql run a.sql", "SELECT 3;"), [script("sql", "a.sql", 1, 2), script("sql", "a.sql", 2, 2)]),
    (
        "parts in a list and in a quote",
        "- one\n\n  " + "  ".join(block("sql run a.sql", "SELECT 1;").splitlines(keepends=True)) + "\n> " + "> ".join(block("sql run a.sql", "SELECT 2;").splitlines(keepends=True)) + ">\n> " + "> ".join(OUT.splitlines(keepends=True)),
        [script("sql", "a.sql", 1, 2), script("sql", "a.sql", 2, 2, 1)],
    ),
    ("an output after a line of text belongs to no block", SQL_RUN + "Text.\n\n" + OUT, [script("sql", None, 1, 1)]),
    ("an output with no blank line between", SQL_RUN + OUT, [script("sql", None, 1, 1, 1)]),
    ("the outputs stop at an output of another version", SQL_RUN + "\n" + OUT + "\n" + block("output v2", "x") + "\n" + OUT, [script("sql", None, 1, 1, 1)]),
    ("an output after a plain block belongs to no block", block("sql", "SELECT 1;") + "\n" + OUT, []),
]

# What a run prints and the text the page keeps of it, rule 78: terminal escape sequences, in their two byte and
# their one byte forms and also unfinished, and every control character but the tab and the line ends, taken out.
ESC = "\x1b"
PRINTED = [
    ("colours", f"{ESC}[1;32mok{ESC}[0m\n", "ok\n"),
    ("the one byte form of a colour", "\x9b31mok\x9b0m\n", "ok\n"),
    ("a colour cut off at the end", f"ok{ESC}[3", "ok"),
    ("a colour cut off at a line end", f"a{ESC}[3\nb\n", "a\nb\n"),
    ("a title ended by a bell", f"{ESC}]0;title\x07ok\n", "ok\n"),
    ("a link ended by the string terminator", f"{ESC}]8;;https://example.invalid{ESC}\\ok{ESC}]8;;{ESC}\\\n", "ok\n"),
    ("the one byte form of a title", "\x9d0;title\x9cok\n", "ok\n"),
    ("a title cut off at the end", f"ok{ESC}]0;tit", "ok"),
    ("a character set chosen", f"{ESC}(Bok\n", "ok\n"),
    ("an escape alone", f"ok{ESC}", "ok"),
    ("tabs and line ends are kept", "a\tb\r\nc\rd\n", "a\tb\r\nc\rd\n"),
    ("a bell, a backspace and a NUL", "a\x07b\x08c\x00d\n", "abcd\n"),
    ("delete and the controls of the one byte range", "a\x7fb\x85c\x8fd\n", "abcd\n"),
    ("a form feed and a vertical tab", "a\x0cb\x0bc\n", "abc\n"),
    ("an escape that begins no sequence goes alone", f"{ESC}hello\n", "hello\n"),
    ("an escape before a capital goes alone", f"{ESC}Hi\n", "Hi\n"),
    ("text with no control is the same", "│  2.675 │   2.67 │\n", "│  2.675 │   2.67 │\n"),
]
