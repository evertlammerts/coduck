"""The stand-in for herdr of the tests of coduck herdr, rule 546: an executable herdr in a folder of the test, a Python
script that notes each start with its arguments and what it read on standard input as a line of JSON in a log beside
it and answers from files the test changes, ending with 64 for anything it does not answer; a folder that holds a link
to git and nothing else behind it on the PATH, so that a command under test reaches no other herdr; and a stand-in
for the listing of the server, the two routes the marks read, on 127.0.0.1 at a free port. Also the readers of what a
command asked of herdr, the pieces of a status line, and the start of a command in a child Python that sets the
constants of coduck.herdr first.

The one test file besides gitfixtures.py and ghfixtures.py where long options may appear, and only in the arguments
of herdr and of the agents it starts.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ghfixtures import only_git

# What the stand-in ends with for anything it does not answer, as a program ends on a wrong use.
UNKNOWN = 64
# The end of herdr's options in agent start, after which come the arguments of the agent it starts.
END = "--"
# herdr's options of the steps the commands take, rules 534 and 543.
SOURCE = "--source"
TOKEN = "--token"
CLEAR = "--clear-token"
TTL = "--ttl-ms"
WORKSPACE = "--workspace"
CWD = "--cwd"
LABEL = "--label"
FOCUS = "--focus"
KIND = "--kind"
PANE = "--pane"
# The options of herdr that take no value.
FLAGS = (FOCUS,)
# Claude Code's options that resume a session as a fork under a name of its own, rule 540.
RESUME = "--resume"
FORK_SESSION = "--fork-session"
NAME = "--name"
# herdr's sources of the marks and of a discussion, rules 534 and 543.
MARKS_SOURCE = "coduck-marks"
DISCUSS_SOURCE = "coduck-discuss"
# The expiry of a slot the marks set, rule 534, in herdr's milliseconds.
EXPIRY_MS = "90000"
SLOTS = ("rv", "rq")
OPEN_GLYPH, READY_GLYPH = "◆", "✓"
# The colours of the status line: the reviews new for the reviewer, the others, and the thread a session discusses.
PEACH, GREY, DIM = "38;2;250;179;135", "38;2;147;153;178", "38;2;108;112;134"

# The stand-in runs Python without its site, so that it starts fast and imports nothing of the tests' packages.
STANDIN = """#!{python} -sS
import json
import os
import re
import sys

args = sys.argv[1:]
folder = {folder!r}
typed = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
with open(os.path.join(folder, "starts.jsonl"), "a") as log:
    log.write(json.dumps({{"program": os.path.basename(sys.argv[0]), "args": args, "stdin": typed}}) + "\\n")


def load(name, empty):
    try:
        with open(os.path.join(folder, name)) as kept:
            return json.load(kept)
    except FileNotFoundError:
        return empty


def save(name, value):
    with open(os.path.join(folder, name), "w") as kept:
        json.dump(value, kept)


def value(option):
    for at, arg in enumerate(args):
        if arg == option and at + 1 < len(args):
            return args[at + 1]
        if arg.startswith(option + "="):
            return arg.partition("=")[2]
    return ""


def answer(result):
    print(json.dumps({{"id": "cli", "result": result}}))
    sys.exit(0)


def refuse(code, message):
    sys.stderr.write(json.dumps({{"error": {{"code": code, "message": message}}}}) + "\\n")
    sys.exit(1)


step = " ".join(args[:2])
asked = load("asked.json", {{}})
if step in asked:
    given = asked[step]
    sys.stdout.write(given["out"])
    sys.stderr.write(given["err"])
    sys.exit(given["code"])
if step == "pane list":
    answer({{"type": "pane_list", "panes": load("panes.json", [])}})
if step == "agent list":
    answer({{"type": "agent_list", "agents": load("agents.json", [])}})
if step == "tab create" and value({workspace!r}):
    space = value({workspace!r})
    answer({{"type": "tab_created", "tab": {{"tab_id": space + ":t3"}}, "root_pane": {{"pane_id": space + ":p7"}}}})
if step == "agent start" and len(args) > 2:
    left = load("unready.json", 0)
    if left > 0:
        save("unready.json", left - 1)
        refuse("pane_unavailable", "pane " + value({pane!r}) + " is not an available shell")
    name = args[2]
    if re.fullmatch("[a-z][a-z0-9_-]{{0,31}}", name) is None or name in {{agent.get("name") for agent in load("agents.json", [])}}:
        refuse("invalid_agent_name", "agent name " + name + " is invalid or taken")
    answer({{}})
if step in ("agent prompt", "pane report-metadata", "workspace report-metadata") and len(args) > 2:
    if args[2] in load("refused-targets.json", []):
        sys.stderr.write("no such target " + args[2] + "\\n")
        sys.exit(1)
    answer({{}})
sys.stderr.write("the stand-in for herdr does not know: " + " ".join(args) + "\\n")
sys.exit({unknown})
"""


@dataclass(frozen=True)
class Start:
    """One start of the stand-in: the name it was started by, its arguments, and what it read on standard input."""

    program: str
    args: list[str]
    stdin: str

    @property
    def step(self) -> str:
        """The step herdr was asked for, its first two words, as `agent start`."""
        return " ".join(self.args[:2])

    @property
    def target(self) -> str | None:
        """The word after the step: the pane or workspace of a report or a prompt, the name of an agent to start."""
        return self.args[2] if len(self.args) > 2 else None

    def options(self) -> list[tuple[str, str | None]]:
        """herdr's options of the start, before its end of options, each with its value, None for one that takes
        none, in their order."""
        found: list[tuple[str, str | None]] = []
        given = self.args[2 : self.args.index(END)] if END in self.args else self.args[2:]
        at = 0
        while at < len(given):
            arg = given[at]
            if arg.startswith("-") and arg in FLAGS:
                found.append((arg, None))
            elif arg.startswith("-") and "=" in arg:
                option, _, value = arg.partition("=")
                found.append((option, value))
            elif arg.startswith("-"):
                found.append((arg, given[at + 1] if at + 1 < len(given) else None))
                at += 1
            at += 1
        return found

    def value(self, option: str) -> str | None:
        """The value of herdr's option in the start, None where it is not given."""
        return next((value for name, value in self.options() if name == option), None)

    @property
    def passed(self) -> list[str]:
        """The arguments after herdr's end of options, which go to the agent it starts."""
        return self.args[self.args.index(END) + 1 :] if END in self.args else []


@dataclass(frozen=True)
class Herdr:
    """The stand-in in its folder, the folder that holds git alone, which follows it on the PATH, and the files the
    stand-in answers from."""

    folder: Path
    git_folder: Path
    name: str = "herdr"

    @property
    def program(self) -> Path:
        return self.folder / self.name

    @property
    def log(self) -> Path:
        return self.folder / "starts.jsonl"

    def env(self) -> dict[str, str | None]:
        """The environment overrides of a command under test: a PATH of the stand-in first, then git alone."""
        return {"PATH": f"{self.folder}{os.pathsep}{self.git_folder}"}

    def write(self, name: str, value: object) -> None:
        (self.folder / name).write_text(json.dumps(value, ensure_ascii=False))

    def panes(self, titles: dict[str, str | None], workspaces: dict[str, str] | None = None) -> None:
        """Lists the panes with their titles, a title of None leaving the field out, each in the workspace its id
        begins with unless workspaces names another."""
        self.write("panes.json", [{"pane_id": pane, "workspace_id": (workspaces or {}).get(pane, pane.split(":")[0])} | ({} if title is None else {"terminal_title_stripped": title}) for pane, title in titles.items()])

    def agents(self, *listed: dict) -> None:
        """Lists the agents, each as agent() makes one."""
        self.write("agents.json", list(listed))

    def answer(self, step: str, out: str = "", err: str = "", code: int = 0) -> None:
        """What the stand-in prints and ends with for the step, as `tab create`, in place of its own answer."""
        asked = json.loads((self.folder / "asked.json").read_text()) if (self.folder / "asked.json").exists() else {}
        self.write("asked.json", asked | {step: {"out": out, "err": err, "code": code}})

    def refuse(self, step: str, words: str | None = None, on_stdout: bool = False) -> None:
        """Has the stand-in refuse the step with exit 1, saying the words on standard error, or on standard output
        with nothing on standard error; by default a refusal in herdr's form that names the step."""
        said = words if words is not None else json.dumps({"error": {"code": "refused", "message": f"herdr refused {step}"}}, separators=(",", ":"))
        self.answer(step, out=said + "\n" if on_stdout else "", err="" if on_stdout else said + "\n", code=1)

    def forget(self, step: str) -> None:
        """The step answered by the stand-in's own answer again."""
        asked = json.loads((self.folder / "asked.json").read_text()) if (self.folder / "asked.json").exists() else {}
        asked.pop(step, None)
        self.write("asked.json", asked)

    def refuse_targets(self, *targets: str) -> None:
        """The panes and workspaces whose reports and prompts the stand-in refuses, none when given none."""
        self.write("refused-targets.json", list(targets))

    def unready(self, times: int) -> None:
        """The number of times agent start says the pane is not an available shell before it starts the agent."""
        self.write("unready.json", times)

    def starts(self) -> list[Start]:
        """Every start of the stand-in, in the order they came."""
        if not self.log.exists():
            return []
        return [Start(found["program"], found["args"], found["stdin"]) for found in map(json.loads, self.log.read_text().splitlines())]

    def taken(self) -> list[Start]:
        """The starts since the last look, which it forgets."""
        found = self.starts()
        self.log.unlink(missing_ok=True)
        return found


def stand_in(folder: Path, name: str = "herdr") -> Herdr:
    """Writes the stand-in for herdr into the folder, which it makes, under the name given, and a folder that holds git
    alone beside it; answers the two. It lists no pane and no agent until the test lists some."""
    folder.mkdir(parents=True)
    made = Herdr(folder, only_git(folder.with_name(f"{folder.name}-git")), name)
    made.program.write_text(STANDIN.format(python=sys.executable, folder=str(folder), workspace=WORKSPACE, pane=PANE, unknown=UNKNOWN))
    made.program.chmod(0o755)
    made.panes({})
    made.agents()
    return made


def agent(title: str | None, pane: str, kind: str = "claude", session: str | None = None, cwd: str = "/work/lantern", name: str | None = None) -> dict:
    """An agent as herdr agent list prints it, in the workspace its pane id begins with: its terminal title, none for
    None; the id of its session where herdr knows one; and the name herdr knows it by, which only an agent started
    through agent start has."""
    workspace = pane.split(":")[0]
    return (
        {"pane_id": pane, "workspace_id": workspace, "tab_id": f"{workspace}:t1", "cwd": cwd, "agent": kind, "status": "idle"}
        | ({} if title is None else {"terminal_title": f"✳ {title}", "terminal_title_stripped": title})
        | ({} if session is None else {"agent_session": {"source": f"herdr:{kind}", "agent": kind, "kind": "id", "value": session}})
        | ({} if name is None else {"name": name})
    )


def reports(starts: list[Start]) -> dict[str, dict[str, dict[str, str | None]]]:
    """What the marks reported per pane and per workspace in the starts given: the glyphs of each slot it set, or
    None for a slot it cleared, after checking that it asked herdr for nothing but the list of panes and reports with
    its source, that it touched only the slots rv and rq, and that a report sets an expiry of 90 seconds exactly where
    it sets a slot."""
    found: dict[str, dict[str, dict[str, str | None]]] = {"pane": {}, "workspace": {}}
    for start in starts:
        if start.step == "pane list":
            continue
        kind, verb = start.args[:2]
        assert verb == "report-metadata" and kind in found and start.target is not None, start.args
        options = start.options()
        assert (SOURCE, MARKS_SOURCE) in options and {option for option, _ in options} <= {SOURCE, TOKEN, CLEAR, TTL}, start.args
        slots: dict[str, str | None] = {}
        for option, value in options:
            if option == TOKEN and value is not None:
                slot, _, glyphs = value.partition("=")
                slots[slot] = glyphs
            elif option == CLEAR and value is not None:
                slots[value] = None
        assert slots and set(slots) <= set(SLOTS), start.args
        assert ((TTL, EXPIRY_MS) in options) == any(glyphs is not None for glyphs in slots.values()), start.args
        found[kind][start.target] = slots
    return found


def prompt_of(starts: list[Start]) -> str:
    """The opening prompt that the one agent prompt among the starts sent, after checking that it names the pane and
    the prompt alone."""
    [prompt] = [start for start in starts if start.step == "agent prompt"]
    assert len(prompt.args) == 4, prompt.args
    return prompt.args[3]


PIECE = re.compile(r"\x1b\]8;;([^\x07]*)\x07\x1b\[([0-9;]*)m([^\x1b]*)\x1b\[0m\x1b\]8;;\x07")


def plain(text: str) -> str:
    """A status line as the terminal shows it, without colours and links."""
    return re.sub(r"\x1b\[[0-9;]*m", "", PIECE.sub(lambda found: found[3], text))


def pieces(text: str) -> list[tuple[str, str, str]]:
    """Each piece of a status line: its text, its colour and where it links to."""
    return [(shown, colour, url) for url, colour, shown in PIECE.findall(text)]


class Listing:
    """The stand-in for the listing of the server: /api/reviews and /api/version on 127.0.0.1 at a free port, answered
    only to a request with the page's header. The reviews answer as the server's, or the text given in their place;
    the version changes whenever they do."""

    def __init__(self) -> None:
        self.reviews: list[dict] | None = []
        self.text: str | None = None
        self.asked: list[str] = []
        listing = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                listing.asked.append(self.path)
                if self.headers.get("X-Coduck") != "1" or self.path not in ("/api/reviews", "/api/version"):
                    self.send_response(404)
                    self.end_headers()
                    return
                listed = listing.text if listing.text is not None else json.dumps({"reviews": listing.reviews})
                body = (listed if self.path == "/api/reviews" else json.dumps({"version": str(hash(listed))})).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def free_port() -> int:
    """A port of 127.0.0.1 that nothing listens on, as a server that does not run leaves it."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


CHILD = "import sys\nfrom coduck import cli, herdr\n{settings}sys.exit(cli.main(sys.argv[1:]))\n"


def child(*args: object, **constants: float) -> list[str]:
    """The command line of a child Python that sets the constants of coduck.herdr given and then runs the command with
    the arguments, as the command does; the package holds no variable of the environment for its constants."""
    settings = "".join(f"herdr.{name} = {value!r}\n" for name, value in constants.items())
    return [sys.executable, "-c", CHILD.format(settings=settings), *map(str, args)]


def environment(overrides: dict[str, str | None]) -> dict[str, str]:
    """The current environment with the overrides, a value of None removing the variable."""
    env = dict(os.environ)
    for name, value in overrides.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return env


def watching(folder: Path, overrides: dict[str, str | None], *args: object, **constants: float) -> subprocess.Popen[bytes]:
    """Starts the command with the arguments in a child Python that sets the constants of coduck.herdr first, in the
    folder given, its output in files there, so that a test of a loop need not wait for the pace of the package."""
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "child.out").open("wb") as out, (folder / "child.err").open("wb") as err:
        return subprocess.Popen(child(*args, **constants), cwd=folder, env=environment(overrides), stdin=subprocess.DEVNULL, stdout=out, stderr=err)
