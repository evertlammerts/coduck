"""What the tests ask the system about processes, sockets and open files, answered from /proc where there is one and
from ps, lsof and fcntl where there is not; and the pseudo terminal of a test, with a locale of UTF-8 that the
machine has."""

from __future__ import annotations

import fcntl
import locale
import os
import pty
import subprocess
import sys
import termios
from ipaddress import IPv4Address, IPv6Address
from pathlib import Path

PROC = Path("/proc")
LISTEN = "0A"
# The lines of Python by which a child that leads a session of its own takes its standard input, a terminal, as the
# terminal that controls it, as a shell gives a command one: the key of an interrupt then reaches it as the signal.
OWN_TERMINAL = "import fcntl, termios\nfcntl.ioctl(0, termios.TIOCSCTTY, 0)\n"
# The locales of UTF-8 that a machine may have: Linux has the first, macOS the second.
UTF8_LOCALES = ("C.UTF-8", "en_US.UTF-8")


def on_proc() -> bool:
    return PROC.joinpath("self").exists()


def path_of(handle: int) -> str:
    """The path of the file or folder that an open handle of this process is of, with its links followed."""
    if sys.platform == "darwin":
        # macOS has no /proc: fcntl answers the path there.
        return os.path.realpath(os.fsdecode(fcntl.fcntl(handle, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0")))
    return os.path.realpath(f"/proc/self/fd/{handle}")


def run(*argv: str) -> str:
    return subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False).stdout


def lsof(select: list[str], fields: str) -> list[dict[str, str]]:
    """The open files lsof lists for the selection, one dict for each file with the fields asked for by their letters
    and the process's pid under `p`."""
    found: list[dict[str, str]] = []
    pid = ""
    for line in run("lsof", "-nP", *select, f"-Fpf{fields}").splitlines():
        if line[:1] == "p":
            pid = line[1:]
        elif line[:1] == "f":
            found.append({"p": pid})
        elif found and line:
            found[-1][line[0]] = line[1:]
    return found


def ps() -> list[tuple[int, int, str]]:
    """Every process as (pid, process group, state letter), as ps lists them."""
    rows = []
    for line in run("ps", "-axo", "pid=,pgid=,state=").splitlines():
        fields = line.split()
        if len(fields) == 3:
            rows.append((int(fields[0]), int(fields[1]), fields[2][0]))
    return rows


def arguments() -> dict[int, list[str]]:
    """The command line of every process, by pid, a process whose command line cannot be read left out; where there is
    no /proc, as ps prints it, split at its spaces."""
    found: dict[int, list[str]] = {}
    if on_proc():
        for entry in PROC.iterdir():
            try:
                raw = (entry / "cmdline").read_bytes() if entry.name.isdigit() else b""
            except OSError:
                continue
            if raw:
                found[int(entry.name)] = raw.decode(errors="surrogateescape").removesuffix("\0").split("\0")
        return found
    for line in run("ps", "-axww", "-o", "pid=,args=").splitlines():
        pid, _, args = line.strip().partition(" ")
        if pid.isdigit() and args:
            found[int(pid)] = args.split()
    return found


def working_folder(pid: int) -> Path | None:
    """The folder a process works in, None when it does not exist or its folder cannot be read."""
    if on_proc():
        try:
            return Path(os.readlink(PROC / str(pid) / "cwd"))
        except OSError:
            return None
    found = lsof(["-a", "-d", "cwd", "-p", str(pid)], "n")
    folder = found[0].get("n") if found else None
    return Path(folder) if folder else None


def state(pid: int) -> str | None:
    """The state letter of a process, Z for a zombie, None when it does not exist."""
    if on_proc():
        try:
            return (PROC / str(pid) / "stat").read_text().rpartition(")")[2].split()[0]
        except FileNotFoundError:
            return None
    return run("ps", "-o", "state=", "-p", str(pid)).strip()[:1] or None


def alive(pid: int) -> bool:
    """Whether a process of the pid runs, a zombie that waits for its parent counting as gone."""
    return state(pid) not in (None, "Z")


def group_members(group: int) -> list[int]:
    """The processes of a process group that still run, a zombie counting as gone."""
    if on_proc():
        found = []
        for entry in PROC.iterdir():
            try:
                fields = (entry / "stat").read_text().rpartition(")")[2].split()
            except (OSError, ValueError):
                continue
            if entry.name.isdigit() and fields[0] != "Z" and int(fields[2]) == group:
                found.append(int(entry.name))
        return found
    return [pid for pid, pgid, letter in ps() if pgid == group and letter != "Z"]


def working_in(folder: Path) -> list[int]:
    """The processes whose working folder is the folder or one inside it."""
    if on_proc():
        found = []
        for entry in PROC.iterdir():
            try:
                pid = int(entry.name)
                working = Path(os.readlink(entry / "cwd"))
            except (ValueError, OSError):
                continue
            if working.is_relative_to(folder):
                found.append(pid)
        return found
    root = folder.resolve()
    listed = lsof(["-a", "-d", "cwd"], "n")
    return [int(file["p"]) for file in listed if "n" in file and Path(file["n"]).is_relative_to(root)]


def listening(port: int) -> list[tuple[str, str]]:
    """The sockets listening on a TCP port, as (tcp or tcp6, address in the usual text form)."""
    found = []
    if on_proc():
        for protocol in ("tcp", "tcp6"):
            for line in (PROC / "net" / protocol).read_text().splitlines()[1:]:
                fields = line.split()
                address, _, hex_port = fields[1].partition(":")
                if int(hex_port, 16) == port and fields[3] == LISTEN:
                    found.append((protocol, readable(protocol, address)))
        return found
    for file in lsof(["-a", f"-iTCP:{port}", "-sTCP:LISTEN"], "tn"):
        host = file.get("n", "").rpartition(":")[0]
        protocol = "tcp6" if file.get("t") == "IPv6" else "tcp"
        wild = "::" if protocol == "tcp6" else "0.0.0.0"
        entry = (protocol, wild if host == "*" else host.strip("[]"))
        if entry not in found:
            found.append(entry)
    return found


def readable(protocol: str, address: str) -> str:
    """An address of /proc/net as text: each four byte word is in the byte order of the machine."""
    raw = bytes.fromhex(address)
    words = [raw[i : i + 4] for i in range(0, len(raw), 4)]
    if sys.byteorder == "little":
        words = [word[::-1] for word in words]
    joined = b"".join(words)
    return str(IPv4Address(joined) if protocol == "tcp" else IPv6Address(joined))


def terminal(columns: int, lines: int) -> tuple[int, int]:
    """A new pseudo terminal of that size, as two handles: the one that stands for its screen and its keyboard, and
    the terminal itself, which a program runs at."""
    screen, own = pty.openpty()
    termios.tcsetwinsize(own, (lines, columns))
    return screen, own


def utf8_locale() -> str | None:
    """The name of a locale of this machine whose characters are UTF-8, None where it has none."""
    before = locale.setlocale(locale.LC_CTYPE)
    try:
        for name in UTF8_LOCALES:
            try:
                locale.setlocale(locale.LC_CTYPE, name)
            except locale.Error:
                continue
            return name
        return None
    finally:
        locale.setlocale(locale.LC_CTYPE, before)
