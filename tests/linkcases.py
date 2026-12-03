"""Rule 155 and the route under rules 157 to 165: the addresses of a file on github.com that CoDuck reads, and the
addresses it leaves ordinary links. Data alone, read by the tests of the route and of the page.

An address names a file when it is https://github.com/OWNER/REPO/blob/REF/PATH, with any query and # part and no user,
password or port, and no empty, . or .. segment. What follows blob is split at its slashes before each segment is
decoded, so that %2F stays inside its segment, and a segment that decodes to a control character names no file; which leading segments are the ref is the clone's to say (rule 158).
The owner and repository are as written; the host is read as a URL reads it, whatever its case."""

from __future__ import annotations

from dataclasses import dataclass

# An owner and a repository that no one has on github.com; nothing is ever fetched from them.
OWNER, REPO = "coduck-examples", "linked-demo"
BASE = f"https://github.com/{OWNER}/{REPO}"
COMMIT = "9f1c2e4b7a0d3c5e8f6a1b2c3d4e5f6a7b8c9d0e"


@dataclass(frozen=True)
class Named:
    """What an address of a file names: its owner and repository as written, the segments after blob, each decoded,
    and its query and # part without their marks, empty where there is none."""

    owner: str
    repo: str
    segments: tuple[str, ...]
    query: str = ""
    anchor: str = ""


# name, the address, what it names, or None for an address that stays an ordinary link and that the route refuses.
# A . or .. segment is refused by the route too, but a browser resolves it before the page reads the address, so it
# stands in DOTTED, for the route alone.
ADDRESSES = [
    ("a file on a branch", f"{BASE}/blob/main/docs/usage.md", Named(OWNER, REPO, ("main", "docs", "usage.md"))),
    ("a heading", f"{BASE}/blob/main/docs/usage.md#options", Named(OWNER, REPO, ("main", "docs", "usage.md"), anchor="options")),
    ("a query", f"{BASE}/blob/main/docs/usage.md?plain=1", Named(OWNER, REPO, ("main", "docs", "usage.md"), query="plain=1")),
    ("a query and a line anchor", f"{BASE}/blob/main/docs/usage.md?plain=1#L10-L20", Named(OWNER, REPO, ("main", "docs", "usage.md"), query="plain=1", anchor="L10-L20")),
    ("a ref with a slash", f"{BASE}/blob/release/1.1/docs/usage.md", Named(OWNER, REPO, ("release", "1.1", "docs", "usage.md"))),
    ("an encoded slash stays in its segment", f"{BASE}/blob/release%2F1.1/docs/usage.md", Named(OWNER, REPO, ("release/1.1", "docs", "usage.md"))),
    ("an encoded space", f"{BASE}/blob/main/docs/my%20notes.md", Named(OWNER, REPO, ("main", "docs", "my notes.md"))),
    ("HEAD", f"{BASE}/blob/HEAD/README.md", Named(OWNER, REPO, ("HEAD", "README.md"))),
    ("a full commit", f"{BASE}/blob/{COMMIT}/README.md", Named(OWNER, REPO, (COMMIT, "README.md"))),
    ("an owner and repository in capitals", "https://github.com/CoDuck-Examples/Linked-Demo/blob/main/README.md", Named("CoDuck-Examples", "Linked-Demo", ("main", "README.md"))),
    ("the host in capitals", f"https://GitHub.com/{OWNER}/{REPO}/blob/main/README.md", Named(OWNER, REPO, ("main", "README.md"))),
    ("another scheme", f"http://github.com/{OWNER}/{REPO}/blob/main/README.md", None),
    ("another host", f"https://www.github.com/{OWNER}/{REPO}/blob/main/README.md", None),
    ("a folder's address", f"{BASE}/tree/main/docs", None),
    ("a raw address", f"{BASE}/raw/main/docs/usage.md", None),
    ("the host of raw files", f"https://raw.githubusercontent.com/{OWNER}/{REPO}/main/docs/usage.md", None),
    ("a user and password", f"https://reader:not-a-real-token@github.com/{OWNER}/{REPO}/blob/main/README.md", None),
    ("a user alone", f"https://reader@github.com/{OWNER}/{REPO}/blob/main/README.md", None),
    ("a port", f"https://github.com:443/{OWNER}/{REPO}/blob/main/README.md", None),
    ("an empty segment", f"{BASE}/blob/main//README.md", None),
    ("a closing slash", f"{BASE}/blob/main/docs/", None),
    ("a ref and no path", f"{BASE}/blob/main", None),
    ("no repository", f"https://github.com/{OWNER}", None),
    ("a repository's page", BASE, None),
    ("a relative address", "docs/usage.md", None),
    ("an encoded NUL in a segment", f"{BASE}/blob/main/docs/usage%00.md", None),
    ("an encoded line feed in a segment", f"{BASE}/blob/main/docs/usage%0A.md", None),
    ("an encoded tab in a segment", f"{BASE}/blob/main/docs/usage%09.md", None),
    # A URL parser drops white space before the address, the browser's and the server's alike.
    ("white space before the address", f" {BASE}/blob/main/README.md", Named(OWNER, REPO, ("main", "README.md"))),
]

DOTTED = [
    ("a dot segment", f"{BASE}/blob/main/./README.md"),
    ("a dot dot segment", f"{BASE}/blob/main/docs/../README.md"),
]
