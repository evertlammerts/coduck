"""Rule 72: what a block can run on is found, not installed. The server lists, for one review, the DuckDB programs
installed under ~/.duckdb/cli/, the released versions uv can fetch, the programs built in the worktree of the
review's branch, its .venv, the Python versions uv has and the review's run specifications, and starts nothing that
fetches to say so."""

import os
import shutil
import sys

import gitfixtures as g
from runfixtures import (
    DOUBLE,
    bin_with,
    finished,
    make_venv,
    run_environment,
    standin_duckdb,
    standin_uv,
    start_run,
    started,
    starts,
    texts,
    uv_calls,
)

SPEC = {"name": "pandas on 3.12", "python": "3.12", "requirements": ["duckdb==2.0.1", "pandas"]}
PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


def runtimes(server, name: str) -> dict:
    found = server.get(f"/api/reviews/{name}/runtimes")
    assert found.status == 200, found.body
    return found.json


def version_key(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in text.split("."))


def test_installed_programs_and_the_branch_build_are_found(repo, coduck, start_server, note, isolated, tmp_path):
    cli = isolated.home / ".duckdb" / "cli"
    installed = {v: standin_duckdb(cli / v / "duckdb", v) for v in ("2.0.1", "1.5.6", "1.10.0")}
    (cli / "latest").symlink_to(cli / "2.0.1")
    (cli / "1.4.4").mkdir()
    standin_duckdb(cli / "nightly" / "duckdb")
    (cli / "1.5.5").mkdir()
    (cli / "1.5.5" / "duckdb").write_text("not a program\n")
    build = repo.worktree / "build"
    builds = {name: standin_duckdb(build / name / "duckdb") for name in ("release", "debug")}
    (build / "relassert").mkdir()
    (build / "reldebug").mkdir()
    (build / "reldebug" / "duckdb").write_text("not a program\n")
    standin_duckdb(build / "release" / "tools" / "duckdb")
    venv = make_venv(repo.worktree / ".venv", duckdb="1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    loose = g.branch_worktree(repo, "loose", {"loose.txt": "loose\n"}, "Add loose")
    loose_name = coduck.opened(coduck(loose, "review", "new", note("# Add loose\n")))
    g.remove_worktree(repo, loose)
    uv = standin_uv(tmp_path / "uv-bin", pythons=("3.13.1", "3.12.8", "3.13.1"))
    server = start_server(run_environment(tmp_path, path=(uv,)))
    sid = server.post(f"/api/reviews/{name}/specs", SPEC).expect_ok().json["spec"]

    found = runtimes(server, name)
    elsewhere = runtimes(server, loose_name)

    releases = found["sql"].pop("releases")
    assert releases[0] == "1.5.0" and "2.0.1" in releases
    assert releases == sorted(releases, key=version_key) and len(set(releases)) == len(releases)
    specs = found["python"].pop("specs")
    assert [s["id"] for s in specs] == [sid] and specs[0]["requirements"] == SPEC["requirements"]
    assert found == {
        "off": None,
        "home": str(isolated.home),
        "worktree": str(repo.worktree),
        "uv": True,
        "sql": {
            "installed": [{"version": v, "path": str(installed[v])} for v in ("1.5.6", "1.10.0", "2.0.1")],
            "builds": [{"build": name, "path": str(builds[name])} for name in ("debug", "release")],
        },
        "python": {
            "venv": {"path": str(venv), "python": PYTHON, "duckdb": "1.5.6", "editable": False},
            "pythons": [{"version": "3.13.1", "implementation": "cpython"}, {"version": "3.12.8", "implementation": "cpython"}],
        },
    }
    assert elsewhere["worktree"] is None
    assert (elsewhere["sql"]["builds"], elsewhere["python"]["venv"], elsewhere["python"]["specs"]) == ([], None, [])
    assert elsewhere["sql"]["installed"] == found["sql"]["installed"]


def test_without_uv_only_what_is_there_is_offered(repo, coduck, start_server, note, isolated, tmp_path):
    standin_duckdb(isolated.home / ".duckdb" / "cli" / "1.5.6" / "duckdb", "1.5.6")
    standin_duckdb(repo.worktree / "build" / "release" / "duckdb")
    make_venv(repo.worktree / ".venv")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    path = bin_with(tmp_path / "bin", "git")
    assert shutil.which("uv", path=str(path)) is None
    server = start_server(run_environment(tmp_path, PATH=str(path)))
    sid = server.post(f"/api/reviews/{name}/specs", SPEC).expect_ok().json["spec"]

    found = runtimes(server, name)
    fetched = start_run(server, name, "sql", ["echo fetched"], {"source": "release", "version": "1.5.3"})
    specified = start_run(server, name, "python", ["print('specified')"], {"source": "spec", "spec": sid})
    there = [
        finished(server, started(server, name, "sql", ["echo installed"], {"source": "installed", "version": "1.5.6"})),
        finished(server, started(server, name, "sql", ["echo built"], {"source": "build", "build": "release"})),
        finished(server, started(server, name, "python", ["print('in the venv')"], {"source": "venv"})),
    ]

    assert found["uv"] is False
    assert found["python"]["pythons"] == []
    assert found["sql"]["releases"][0] == "1.5.0"
    assert [i["version"] for i in found["sql"]["installed"]] == ["1.5.6"]
    assert [b["build"] for b in found["sql"]["builds"]] == ["release"]
    assert found["python"]["venv"] is not None
    assert [s["id"] for s in found["python"]["specs"]] == [sid]
    for refused in (fetched, specified):
        assert refused.status == 409, refused.body
        assert "uv" in refused.json["error"]
    assert [texts(run) for run in there] == [["installed\n"], ["built\n"], ["in the venv\n"]]


def test_listing_what_is_available_fetches_nothing(repo, coduck, start_server, note, isolated, tmp_path):
    programs = [standin_duckdb(isolated.home / ".duckdb" / "cli" / v / "duckdb", v) for v in ("1.5.6", "2.0.1")]
    programs.append(standin_duckdb(repo.worktree / "build" / "release" / "duckdb"))
    venv = make_venv(repo.worktree / ".venv", duckdb="1.5.6")
    python, log = venv / "bin" / "python", tmp_path / "python.log"
    real = python.resolve()
    python.unlink()
    python.write_text(f"#!/bin/sh\necho started >> {log}\nexec {real} \"$@\"\n")
    python.chmod(0o755)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    uv = standin_uv(tmp_path / "uv-bin")
    server = start_server(run_environment(tmp_path, path=(uv,)))
    temporary = sorted(os.listdir(tmp_path / "tmp"))

    first, second = runtimes(server, name), runtimes(server, name)

    assert first == second
    assert [p["version"] for p in first["python"]["pythons"]] == ["3.13.1", "3.12.8"]
    assert [starts(program) for program in programs] == [[], [], []]
    assert not log.exists()
    assert [(call["argv"], call["offline"]) for call in uv_calls(uv)] == [(["python", "list", DOUBLE + "only-installed", DOUBLE + "output-format", "json"], "1")] * 2
    assert sorted(os.listdir(tmp_path / "tmp")) == temporary
