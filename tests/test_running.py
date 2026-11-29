"""The runner's parts where an order of events that a test cannot wait for must be forced: the key that two servers
make at once, and a SQL program's output that arrives in pieces."""

import re
import secrets
from typing import cast

from redline import runs


def test_two_servers_that_make_the_key_at_once_read_one_whole_key(isolated, monkeypatch):
    folder = isolated.state / "redline"
    folder.mkdir(parents=True)
    path = folder / "key"
    other: list[str] = []
    asked: list[int] = []
    token_hex = secrets.token_hex

    def meanwhile(size: int) -> str:
        """The random bytes of the first server, while the second server makes the key before the first is done."""
        found = token_hex(size)
        if not asked:
            asked.append(size)
            other.append(runs.made_key(path))
        return found

    monkeypatch.setattr(secrets, "token_hex", meanwhile)
    first = runs.made_key(path)

    assert re.fullmatch(r"[0-9a-f]{64}", first)
    assert other == [first]
    assert path.read_text() == first + "\n"
    assert sorted(p.name for p in folder.iterdir()) == ["key"]


class Collected:
    """What a SQL run gives the parts of a run of two parts, without a program."""

    def __init__(self) -> None:
        self.code = ["select 1;\n", "select 2;\n"]
        self.texts = [bytearray(), bytearray()]
        self.marks: dict[int, dict] = {}

    def output(self, n: int, data: bytes) -> None:
        self.texts[n] += data

    def mark(self, n: int, **fields: object) -> None:
        self.marks.setdefault(n, {}).update(fields)

    def take_back_line_break(self, n: int) -> None:
        if self.texts[n].endswith(b"\n"):
            del self.texts[n][-1:]


def test_a_boundary_line_split_over_reads_after_a_long_line_is_no_boundary():
    run = Collected()
    stream = runs.SqlStream(cast(runs.Run, run), "redline-0123")

    stream.feed(b"x" * 1000)
    stream.feed(b"redline-01")
    stream.feed(b"23 1\n")

    assert run.marks == {}
    assert run.texts[0] == b"x" * 1000 + b"redline-0123 1\n"

    stream.feed(b"redline-01")
    stream.feed(b"23 1\nafter\n")

    assert run.marks[0]["done"] is True
    assert run.texts == [b"x" * 1000 + b"redline-0123 1", b"after\n"]
