"""Rules 70, 74, 75 and 76: a script of one or more parts is run on what was asked for, watched and stopped; it runs
in a folder of its own that is gone afterwards, with a small environment and within limits; SQL goes through
DuckDB's command line program as one input with a line between parts, Python through a driver that ships with
redline; and the configuration is measured in the run."""

import fcntl
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

import gitfixtures as g
from runfixtures import (
    DOUBLE,
    REAL_UV,
    REAL_VERSIONS,
    SMALL_CONFIG,
    SMALL_SQL,
    alive,
    finished,
    gone,
    headers,
    make_venv,
    ran,
    real_duckdb,
    run_environment,
    runs_root,
    standin_duckdb,
    standin_uv,
    start_run,
    started,
    starts,
    texts,
    until,
    user_scopes,
    uv_calls,
)

INSTALLED = {"source": "installed", "version": "1.5.6"}
VENV = {"source": "venv"}
PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
STANDIN = "9.9.9 (standin)"
KEPT = 64 * 1024


@pytest.fixture
def running(repo, redline, start_server, note, isolated, tmp_path):
    """Opens the review of the branch, puts a stand-in DuckDB 1.5.6 in the home folder and a virtual environment in
    the branch's worktree, and starts servers that can run code with the environment overrides given."""
    standin_duckdb(isolated.home / ".duckdb" / "cli" / "1.5.6" / "duckdb")
    make_venv(repo.worktree / ".venv")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))

    def start(**overrides):
        return start_server(run_environment(tmp_path, **overrides))

    return start


def program(isolated, version: str = "1.5.6") -> Path:
    return isolated.home / ".duckdb" / "cli" / version / "duckdb"


def installed_real(isolated, version: str) -> dict:
    """Links the machine's DuckDB of the version into the test's home folder and names it to run on."""
    target = program(isolated, version)
    if target.exists() or target.is_symlink():
        target.unlink()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(real_duckdb(version))
    return {"source": "installed", "version": version}


def pid_in(path: Path, timeout: float = 20) -> int:
    deadline = time.monotonic() + timeout
    while not (path.exists() and path.read_text()):
        assert time.monotonic() < deadline, f"{path} was not written"
        time.sleep(0.02)
    return int(path.read_text())


@pytest.mark.parametrize("kind", ["python", "1.5.6", "2.0.1"])
def test_parts_of_one_file_share_state_and_blocks_alone_do_not(repo, running, isolated, kind):
    if kind == "python":
        on, together, alone = VENV, ["x = 41", "x += 1\nprint(x)"], ["print(x)"]
    else:
        on, together, alone = installed_real(isolated, kind), [f"{SMALL_SQL}\ncreate table t as select 42 as v;", "select v from t;"], [f"{SMALL_SQL}\nselect v from t;"]
    server = running()
    kind_name = "python" if kind == "python" else "sql"

    file = ran(server, repo, kind_name, together, on, file="state.py" if kind == "python" else "state.sql")
    block = ran(server, repo, kind_name, alone, on)

    assert file["outcome"] == "finished"
    if kind == "python":
        assert texts(file) == ["", "42\n"]
        assert "NameError: name 'x' is not defined" in texts(block)[0]
        assert headers(block)[0]["exit"] == "1"
    else:
        assert texts(file)[0] == ""
        assert re.search(r"│\s+42\s+│", texts(file)[1]), texts(file)[1]
        assert "Catalog Error" in texts(block)[0]


def test_a_python_file_stops_at_an_exception(repo, running):
    server = running()

    raised = ran(server, repo, "python", ["print('one')", "print('two')\nraise ValueError('bad')\nprint('not here')", "print('three')"], VENV, file="stops.py")
    exited = ran(server, repo, "python", ["import sys\nprint('leaving')\nsys.exit(4)", "print('after')"], VENV, file="exits.py")
    broken = ran(server, repo, "python", ["print('one')", "def broken(:\n    pass"], VENV, file="broken.py")

    assert texts(raised) == ["one\n", "two\nTraceback (most recent call last):\n  File \"stops.py\", line 3, in <module>\n    raise ValueError('bad')\nValueError: bad\n", ""]
    assert headers(raised) == [{"python": PYTHON}, {"python": PYTHON, "exit": "1"}, {"python": PYTHON, "stopped": "not run, part 2 raised ValueError"}]
    assert [p["ran"] for p in raised["parts"]] == [True, True, False]
    assert texts(exited) == ["leaving\n", ""]
    assert headers(exited) == [{"python": PYTHON, "exit": "4"}, {"python": PYTHON, "stopped": "not run, the program ended in part 1"}]
    assert texts(broken)[0] == ""
    assert texts(broken)[1].startswith('  File "broken.py", line 2\n') and "SyntaxError" in texts(broken)[1]
    assert headers(broken) == [{"python": PYTHON, "stopped": "not run, part 2 does not compile"}, {"python": PYTHON, "exit": "1"}]
    assert [r["outcome"] for r in (raised, exited, broken)] == ["finished"] * 3


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_a_sql_file_goes_on_after_an_error(repo, running, isolated, version):
    on = installed_real(isolated, version)
    server = running()

    found = ran(server, repo, "sql", [f"{SMALL_SQL}\nselect nope;", "select 2 as b;"], on, file="goes-on.sql")

    first, second = texts(found)
    assert first.startswith('Binder Error: Referenced column "nope" was not found'), first
    assert re.search(r"│\s+b\s+│", second) and re.search(r"│\s+2\s+│", second), second
    measured = f"{version} ({REAL_VERSIONS[version]})"
    assert headers(found) == [{"duckdb": measured}, {"duckdb": measured, "exit": "1"}]


def test_a_run_reports_its_output_as_it_comes(repo, running, tmp_path):
    server = running()
    flags = [tmp_path / "go-sql", tmp_path / "go-python"]
    runs = [
        started(server, repo, "sql", [f"echo first\nwait for {flags[0]}\necho second", "echo third"], INSTALLED),
        started(server, repo, "python", [f"import os, time\nprint('first')\nwhile not os.path.exists({str(flags[1])!r}):\n    time.sleep(0.02)\nprint('second')", "print('third')"], VENV),
    ]

    early = [until(server, run, lambda found: found["parts"][0]["text"] == "first\n") for run in runs]
    for flag in flags:
        flag.touch()
    late = [finished(server, run) for run in runs]

    for found in early:
        assert (found["phase"], found["preparing"]) == ("running", None)
        assert [(p["text"], p["done"]) for p in found["parts"]] == [("first\n", False), ("", False)]
        assert [p["header"] for p in found["parts"]] == [None, None]
        assert found["seconds"] >= 0
    for found in late:
        assert (found["phase"], found["outcome"], found["error"]) == ("done", "finished", None)
        assert texts(found) == ["first\nsecond\n", "third\n"]
        assert [p["done"] for p in found["parts"]] == [True, True]


def test_stopping_a_run_ends_every_process_of_it(repo, running, isolated, tmp_path):
    hanging = make_venv(tmp_path / "hanging", duckdb="9.9.8", before="import sys, time\nprint('building the client', flush=True)\ntime.sleep(300)\n")
    (repo.worktree / ".venv").rename(tmp_path / "kept-venv")
    hanging.rename(repo.worktree / ".venv")
    server = running()
    pids = [tmp_path / "sql.pid", tmp_path / "python.pid"]
    runs = [
        started(server, repo, "sql", [f"echo going\nspawn {pids[0]}\nsleep 300", "echo never"], INSTALLED),
        started(server, repo, "python", ["print('never')"], VENV),
    ]
    children = [pid_in(pids[0])]
    until(server, runs[0], lambda found: found["parts"][0]["text"] == "going\n")
    preparing = until(server, runs[1], lambda found: "building the client" in found["prepareText"])
    begun = time.monotonic()

    stopping = [server.delete(f"/api/runs/{run}") for run in runs]
    ended = [finished(server, run) for run in runs]

    assert time.monotonic() - begun < 15
    assert [s.status for s in stopping] == [200, 200]
    assert all(s.json["stopping"] or s.json["phase"] == "done" for s in stopping)
    assert (preparing["phase"], preparing["preparing"]) == ("preparing", "building")
    assert [r["outcome"] for r in ended] == ["stopped", "stopped"]
    assert re.fullmatch(r"cancelled at \d+ s", headers(ended[0])[0]["stopped"])
    assert headers(ended[0])[1]["stopped"] == "not run, cancelled in part 1"
    assert headers(ended[1]) == [{"stopped": "not run, cancelled while preparing"}]
    assert [p["ran"] for p in ended[1]["parts"]] == [False]
    assert all(gone(pid) for pid in children + [start["pid"] for start in starts(program(isolated))])
    assert server.delete(f"/api/runs/{runs[0]}").json == ended[0]
    assert server.get("/api/runs/0123456789abcdef").status == 404


def test_a_third_run_is_refused(repo, running, tmp_path):
    server = running()
    flag = tmp_path / "go"
    going = [started(server, repo, "sql", [f"wait for {flag}\necho {n}"], INSTALLED) for n in (1, 2)]

    third = start_run(server, repo, "sql", ["echo 3"], INSTALLED)
    python = start_run(server, repo, "python", ["print(3)"], VENV)

    assert (third.status, python.status) == (409, 409)
    assert third.json["error"] == "two runs go at once at most: wait for one to end, or stop one"
    server.delete(f"/api/runs/{going[0]}").expect_ok()
    finished(server, going[0])
    taken = started(server, repo, "sql", ["echo 3"], INSTALLED)
    flag.touch()
    assert texts(finished(server, taken)) == ["3\n"]
    assert texts(finished(server, going[1])) == ["2\n"]


def test_a_run_writes_nothing_to_git_or_the_state_folder(repo, running, isolated):
    server = running()
    refs, status = g.refs(repo.root), g.status(repo.worktree)

    def state() -> dict:
        return {str(p.relative_to(isolated.state)): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None) for p in sorted(isolated.state.rglob("*"))}

    before = state()

    found = [
        ran(server, repo, "sql", ["echo hello", "complain oops"], INSTALLED),
        ran(server, repo, "python", ["open('made.txt', 'w').write('x')\nprint('hello')", "raise SystemExit(2)"], VENV),
    ]

    assert [texts(f) for f in found] == [["hello\n", "oops\n"], ["hello\n", ""]]
    assert g.refs(repo.root) == refs
    assert g.status(repo.worktree) == status
    assert state() == before


def test_a_script_runs_in_a_folder_that_is_gone_afterwards(repo, running, tmp_path):
    server = running()

    found = [
        ran(server, repo, "sql", ["where\ntouch made.txt"], INSTALLED),
        ran(server, repo, "python", ["import os\nprint(os.getcwd())\nopen('made.txt', 'w').write('x')\nprint(sorted(os.listdir('.')))"], VENV),
    ]

    folders = [Path(texts(f)[0].split("\n")[0]) for f in found]
    assert texts(found[1])[0].split("\n")[1] == "['made.txt']"
    assert folders[0] != folders[1]
    for folder in folders:
        assert folder.is_absolute() and folder.is_relative_to(runs_root(tmp_path))
        assert not folder.exists()
        assert not folder.is_relative_to(repo.worktree)
    (own,) = [p for p in runs_root(tmp_path).iterdir() if p.is_dir()]
    assert sorted(p.name for p in runs_root(tmp_path).iterdir()) == [own.name, f"{own.name}.lock"]
    assert list(own.iterdir()) == []


def test_the_time_limit_stops_a_script(repo, running, tmp_path):
    server = running(settings={"redline.runseconds": "2"})
    pid = tmp_path / "child.pid"
    begun = time.monotonic()

    found = [
        ran(server, repo, "python", ["import time\nprint('start')\ntime.sleep(300)", "print('later')"], VENV),
        ran(server, repo, "sql", [f"echo start\nspawn {pid}\nsleep 300", "echo later"], INSTALLED),
    ]

    assert time.monotonic() - begun < 20
    for run in found:
        assert texts(run) == ["start\n", ""]
        assert [h["stopped"] for h in headers(run)] == ["time limit 2 s", "not run, the time limit stopped part 1"]
        assert run["outcome"] == "stopped"
        assert run["limits"]["seconds"] == 2
    assert gone(pid_in(pid))

    wrong = [running(settings={"redline.runseconds": "soon"}), running(settings={"redline.runmemory": "lots"})]
    refused = [start_run(s, repo, "sql", ["echo x"], INSTALLED) for s in wrong]

    assert [r.status for r in refused] == [409, 409]
    assert "redline.runseconds" in refused[0].json["error"] and "redline.runmemory" in refused[1].json["error"]


def test_output_beyond_the_limit_is_dropped_and_counted(repo, running):
    server = running()

    found = [
        ran(server, repo, "python", ["import sys\nsys.stdout.write('x' * 200000)", "print('small')"], VENV),
        ran(server, repo, "sql", ["bytes 100000", "echo small"], INSTALLED),
    ]

    for run, total in zip(found, (200000, 100000), strict=True):
        first, second = run["parts"]
        assert first["dropped"] == total - KEPT
        assert first["text"] == "x" * KEPT + f"\n[{total - KEPT} more bytes were dropped: a part keeps 64 KiB of output]\n"
        assert (second["text"], second["dropped"]) == ("small\n", 0)


def test_the_environment_of_a_script_is_small(repo, running, isolated, tmp_path):
    older = standin_duckdb(program(isolated, "1.4.4"), "1.4.4", no_agent=False)
    noisy = {"CLAUDECODE": "1", "DUCKDB_AGENT_MODE": "1", "PYTHONPATH": str(tmp_path), "PYTHONSTARTUP": str(tmp_path / "startup.py"), "LC_ALL": "C", "LANG": "C", "SOMETHING": "else"}
    server = running(**noisy)
    path = os.environ["PATH"]

    found = [
        ran(server, repo, "python", ["import json, os\nprint(json.dumps(dict(os.environ), sort_keys=True))"], VENV),
        ran(server, repo, "sql", ["environment"], INSTALLED),
        ran(server, repo, "sql", ["environment"], {"source": "installed", "version": "1.4.4"}),
    ]

    small = {"HOME": str(isolated.home), "PATH": path, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    assert [json.loads(texts(f)[0]) for f in found] == [small] * 3
    newer, old = starts(program(isolated)), starts(older)
    assert all(start["argv"] == ["-help"] or start["argv"][:1] == ["-no-agent"] for start in newer)
    assert any(start["argv"][:1] == ["-no-agent"] for start in newer)
    assert all("-no-agent" not in start["argv"] for start in old)


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_a_real_duckdb_prints_for_people_whatever_the_server_sees(repo, running, isolated, version):
    on = installed_real(isolated, version)
    server = running(CLAUDECODE="1", CODEX_SANDBOX="seatbelt")

    found = ran(server, repo, "sql", [f"{SMALL_SQL}\nselect 42 as answer;", "select nope;"], on)

    first, second = texts(found)
    assert first.startswith("┌") and re.search(r"│\s+answer\s+│", first), first
    assert second.startswith("Binder Error"), second
    assert "agent" not in first + second


def test_leftover_folders_are_swept_at_start(repo, redline, start_server, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    root = runs_root(tmp_path)
    dead, live, unlocked = root / "server-1-dead", root / "server-2-live", root / "server-3-unlocked"
    for folder in (dead, live, unlocked):
        (folder / "run-0123" / "work").mkdir(parents=True)
        (folder / "run-0123" / "work" / "made.txt").write_text("x")
    for folder in (dead, live):
        Path(f"{folder}.lock").write_text("")
    holder = subprocess.Popen([sys.executable, "-c", "import fcntl, sys, time\nf = open(sys.argv[1], 'a')\nfcntl.flock(f, fcntl.LOCK_EX)\nprint('held', flush=True)\ntime.sleep(300)", f"{live}.lock"], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        start_server(run_environment(tmp_path))

        assert not dead.exists() and not Path(f"{dead}.lock").exists() and not unlocked.exists()
        assert (live / "run-0123" / "work" / "made.txt").exists() and Path(f"{live}.lock").exists()
    finally:
        holder.kill()
        holder.wait()
    with Path(f"{live}.lock").open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


@pytest.mark.parametrize("kind", ["standin", *REAL_VERSIONS])
def test_sql_parts_are_told_apart_and_a_swallowed_line_is_said(repo, running, isolated, kind):
    if kind == "standin":
        on, parts = INSTALLED, ["echo one", "echo two\nswallow", "echo three"]
    else:
        on, parts = installed_real(isolated, kind), [f"{SMALL_SQL}\nselect 1 as a;", "select 'abc", "select 3 as c;"]
    server = running()

    found = ran(server, repo, "sql", [*parts, parts[0]], on, file="apart.sql")

    first, second, third, fourth = found["parts"]
    if kind == "standin":
        assert (first["text"], second["text"]) == ("one\n", "two\n")
        measured = STANDIN
    else:
        assert re.search(r"│\s+a\s+│", first["text"]) and re.search(r"│\s+1\s+│", first["text"]), first["text"]
        assert "Error" in second["text"], second["text"]
        measured = f"{kind} ({REAL_VERSIONS[kind]})"
    assert [p["joined"] for p in found["parts"]] == [None, None, 2, 2]
    for part in (third, fourth):
        assert part["text"] == "[its output could not be told apart from that of part 2, where it is shown]\n"
    assert all(h["duckdb"] == measured for h in headers(found))


def test_python_parts_are_captured_apart_with_file_line_numbers(repo, running):
    server = running()

    found = ran(server, repo, "python", ["import sys\ndef f():\n    raise ValueError('deep')\nprint('one')\nprint('one err', file=sys.stderr)", "print('two')\nf()"], VENV, file="invoice.py")
    alone = ran(server, repo, "python", ["import sys\nprint('out')\nprint('err', file=sys.stderr)\nraise KeyError('k')"], VENV)

    assert texts(found) == [
        "one\none err\n",
        "two\nTraceback (most recent call last):\n  File \"invoice.py\", line 7, in <module>\n    f()\n  File \"invoice.py\", line 3, in f\n    raise ValueError('deep')\nValueError: deep\n",
    ]
    assert texts(alone) == ["out\nerr\nTraceback (most recent call last):\n  File \"<block>\", line 4, in <module>\n    raise KeyError('k')\nKeyError: 'k'\n"]


def test_the_configuration_is_measured_not_declared(repo, running, isolated, tmp_path):
    standin_duckdb(program(isolated), "9.9.9", extensions=(("httpfs", "v9.9.9"), ("spatial", "")))
    (repo.worktree / ".venv").rename(tmp_path / "plain-venv")
    make_venv(repo.worktree / ".venv", duckdb="9.9.8", packages={"tinypkg": "1.2.3", "unused": "4.5.6"})
    server = running()

    found = [
        ran(server, repo, "sql", ["echo one", "echo two"], INSTALLED),
        ran(server, repo, "python", ["import duckdb, tinypkg\nprint(duckdb.__version__)", "print(tinypkg.__version__)"], VENV),
        ran(server, repo, "python", ["print('nothing loaded')"], VENV),
    ]

    sql = {"duckdb": STANDIN, "extensions": "httpfs v9.9.9, spatial"}
    assert headers(found[0]) == [sql, sql]
    assert found[0]["configuration"] == sql
    python = {"python": PYTHON, "duckdb": "9.9.8 (standin)", "packages": "tinypkg 1.2.3"}
    assert headers(found[1]) == [python, python]
    assert texts(found[1]) == ["9.9.8\n", "1.2.3\n"]
    assert headers(found[2]) == [{"python": PYTHON}]


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_the_configuration_of_a_real_duckdb_is_measured(repo, running, isolated, version):
    on = installed_real(isolated, version)
    server = running()

    found = ran(server, repo, "sql", [f"{SMALL_SQL}\nselect 42;"], on)

    assert headers(found) == [{"duckdb": f"{version} ({REAL_VERSIONS[version]})"}]


def test_a_run_is_asked_for_with_what_it_runs_on(repo, running, isolated):
    server = running()
    refs = g.refs(repo.root)
    good = {"kind": "sql", "file": None, "parts": ["echo x"], "on": INSTALLED}
    malformed = [
        good | {"kind": "ruby"},
        good | {"parts": []},
        good | {"parts": "echo x"},
        good | {"parts": ["echo x", 5]},
        good | {"parts": ["echo\0x"]},
        good | {"file": "../x.sql"},
        good | {"file": "a b.sql"},
        good | {"file": ".."},
        good | {"file": "x" * 61 + ".sql"},
        good | {"on": {"source": "installed", "version": "1.5"}},
        good | {"on": {"source": "installed"}},
        good | {"on": {"source": "installed", "version": "1.5.6", "path": "/usr/bin/true"}},
        good | {"on": {"source": "release", "version": "latest"}},
        good | {"on": {"source": "build", "build": "../build"}},
        good | {"on": {"source": "venv"}},
        good | {"on": {"source": "elsewhere"}},
        good | {"kind": "python", "on": INSTALLED},
        good | {"kind": "python", "on": {"source": "spec", "spec": "not an id"}},
        good | {"more": 1},
        {k: v for k, v in good.items() if k != "file"},
    ]
    missing = [
        good | {"on": {"source": "installed", "version": "1.5.5"}},
        good | {"on": {"source": "build", "build": "release"}},
        good | {"kind": "python", "on": {"source": "spec", "spec": "0123abcd"}},
    ]

    assert [server.post(f"/api/reviews/{repo.name}/1/runs", body).status for body in malformed] == [400] * len(malformed)
    assert [server.post(f"/api/reviews/{repo.name}/1/runs", body).status for body in missing] == [404] * len(missing)
    assert server.post(f"/api/reviews/{repo.name}/9/runs", good).status == 404
    assert server.post(f"/api/reviews/{repo.name}/1/runs", good, write_header=False).status == 403
    assert server.request("DELETE", "/api/runs/0123456789abcdef", write_header=False).status == 403
    assert g.refs(repo.root) == refs
    assert starts(program(isolated)) == []


def test_a_release_is_fetched_through_uv_while_preparing(repo, running, isolated, tmp_path):
    release = standin_duckdb(tmp_path / "uv-cache" / "duckdb_cli" / "duckdb", "1.5.3")
    hold = tmp_path / "fetched"
    uv = standin_uv(tmp_path / "uv-bin", release=release, hold=hold)
    server = running(path=(uv,))

    run = started(server, repo, "sql", ["echo fetched"], {"source": "release", "version": "1.5.3"})
    fetching = until(server, run, lambda found: "Downloading duckdb-cli" in found["prepareText"])
    hold.touch()
    found = finished(server, run)

    assert (fetching["phase"], fetching["preparing"]) == ("preparing", "fetching")
    assert texts(found) == ["fetched\n"]
    assert headers(found) == [{"duckdb": "1.5.3 (standin)"}]
    (call,) = [c for c in uv_calls(uv) if c["argv"][:1] == ["run"]]
    assert call["argv"][:4] == ["run", DOUBLE + "no-project", DOUBLE + "with", "duckdb-cli==1.5.3.*"]
    assert any(start["argv"][:1] == ["-no-agent"] for start in starts(release))


def test_a_specification_runs_through_uv(repo, running, tmp_path):
    hold = tmp_path / "fetched"
    interpreter = make_venv(tmp_path / "spec-venv", duckdb="9.9.7") / "bin" / "python"
    uv = standin_uv(tmp_path / "uv-bin", interpreter=interpreter, hold=hold)
    server = running(path=(uv,))
    sid = server.post(f"/api/reviews/{repo.name}/1/specs", {"name": "two", "python": "3.12", "requirements": ["duckdb==2.0.1", "pandas>=2"]}).expect_ok().json["spec"]

    run = started(server, repo, "python", ["import duckdb\nprint('specified')"], {"source": "spec", "spec": sid})
    fetching = until(server, run, lambda found: "Downloading" in found["prepareText"])
    hold.touch()
    found = finished(server, run)

    assert (fetching["phase"], fetching["preparing"]) == ("preparing", "fetching")
    assert texts(found) == ["specified\n"]
    assert headers(found) == [{"python": PYTHON, "duckdb": "9.9.7 (standin)"}]
    (call,) = [c for c in uv_calls(uv) if c["argv"][:1] == ["run"]]
    assert call["argv"][:2] == ["run", DOUBLE + "script"]
    header = call["script"].split("# ///\n")[0] + "# ///\n"
    assert header == '# /// script\n# requires-python = "==3.12.*"\n# dependencies = [\n#     "duckdb==2.0.1",\n#     "pandas>=2",\n# ]\n# ///\n'
    assert "specified" not in call["script"]


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_a_specification_runs_on_what_uv_has_offline(repo, running, version):
    if REAL_UV is None:
        pytest.skip("uv is not on the path")
    probe = subprocess.run(["uv", "run", "-q", DOUBLE + "no-project", DOUBLE + "python", "3.12", DOUBLE + "with", f"duckdb=={version}", "python", "-c", "import duckdb"], env=dict(os.environ, UV_OFFLINE="1", **REAL_UV), capture_output=True, text=True, timeout=60, check=False)
    if probe.returncode != 0:
        pytest.skip(f"uv's cache holds no duckdb {version} for Python 3.12: {probe.stderr.strip()}")
    server = running(UV_OFFLINE="1", **REAL_UV)
    sid = server.post(f"/api/reviews/{repo.name}/1/specs", {"name": version, "python": "3.12", "requirements": [f"duckdb=={version}"]}).expect_ok().json["spec"]

    found = ran(server, repo, "python", [f"import duckdb\ncon = duckdb.connect({SMALL_CONFIG})\nprint(con.sql('select 42 as answer').fetchall())"], {"source": "spec", "spec": sid}, timeout=60)

    assert texts(found) == ["[(42,)]\n"]
    assert headers(found)[0]["duckdb"] == f"{version} ({REAL_VERSIONS[version]})"
    assert headers(found)[0]["python"].startswith("3.12.")
    assert "packages" not in headers(found)[0]


def test_a_branch_venv_is_prepared_before_the_script(repo, running, tmp_path):
    built = tmp_path / "built"
    (repo.worktree / ".venv").rename(tmp_path / "plain-venv")
    make_venv(repo.worktree / ".venv", duckdb="9.9.6", before=f"import os\nif not os.path.exists({str(built)!r}):\n    print('building the client')\n    open({str(built)!r}, 'w').close()\n")
    server = running()

    found = ran(server, repo, "python", ["import duckdb\nprint('imported')"], VENV)

    assert found["prepareText"] == "building the client\n"
    assert texts(found) == ["imported\n"]
    assert headers(found) == [{"python": PYTHON, "duckdb": "9.9.6 (standin)"}]


def test_the_server_stops_its_runs_when_it_stops(repo, running, isolated, tmp_path):
    server = running()
    pid = tmp_path / "child.pid"
    started(server, repo, "sql", [f"spawn {pid}\nsleep 300"], INSTALLED)
    child = pid_in(pid)
    (standin,) = starts(program(isolated))[1:]
    assert alive(child) and alive(standin["pid"])

    server.stop()

    assert gone(child) and gone(standin["pid"])
    assert list(runs_root(tmp_path).iterdir()) == []


def test_a_scope_holds_the_memory_limit_and_every_process(repo, running, isolated, tmp_path):
    scopes = user_scopes()
    server = running(settings={"redline.runmemory": "200M"}, **scopes)
    pid = tmp_path / "escaped.pid"

    big = ran(server, repo, "python", ["print('before')\nheld = bytearray(1024 * 1024 * 1024)\nprint('after')", "print('later')"], VENV)
    run = started(server, repo, "sql", [f"escape {pid}\nsleep 300"], INSTALLED)
    escaped = pid_in(pid)
    server.delete(f"/api/runs/{run}").expect_ok()
    stopped = finished(server, run)

    assert big["limits"] == {"seconds": 60, "memory": "200M", "scope": True}
    assert texts(big)[0] == "before\n"
    assert headers(big)[0]["exit"] == "killed by SIGKILL"
    assert headers(big)[1]["stopped"] == "not run, the program ended in part 1"
    assert re.fullmatch(r"cancelled at \d+ s", headers(stopped)[0]["stopped"])
    assert gone(escaped)
