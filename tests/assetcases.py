"""The tables of attached files, which the tests of the server, of the command and of the page all read: the names a
given name is made into (rules 264 to 266), the suffixes the page shows as images and the server serves as one
(rules 277, 289 and 294), and the addresses that are an asset's in a text (rules 275, 276 and 347)."""

import re
from urllib.parse import quote

from coduck import names

# A stored name, rule 264, and the most characters one holds.
STORED = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")
LONGEST = 100
# The most bytes a file attached holds, rule 268.
LIMIT = 5 * 2**20
FOLDERS = ("products", "projects", "issues", "reviews")
IMAGES = ("png", "jpg", "jpeg", "gif", "webp")

# name of the case, the name given (None where none is), the name it is made into, rule 265. Every made name is a
# stored name of rule 264, so a cut to 80 characters that ends in a hyphen or a dot loses it too.
NAMES = [
    ("the example of the command", "Screenshot 2026-12-04 at 10.15.32.png", "screenshot-2026-12-04-at-10.15.32.png"),
    ("a stored name already", "crash.png", "crash.png"),
    ("spaces, brackets and an upper case suffix", "My Report (final).PDF", "my-report-final.pdf"),
    ("a dot first", ".env", "env"),
    ("a dot first and an image suffix", ".png", "png"),
    ("a path", "../../x.txt", "x.txt"),
    ("a path of Windows", "C:\\Users\\eva\\Shot.PNG", "shot.png"),
    ("accents", "Café menu.JPG", "cafe-menu.jpg"),
    ("another script alone", "скриншот.png", "file.png"),
    ("another script and digits", "スクリーンショット 2026-12-04.png", "2026-12-04.png"),
    ("two dots in a row", "a..b.txt", "a-b.txt"),
    ("a lone dot in the stem stays", "archive.tar.gz", "archive.tar.gz"),
    ("underscores", "my_file_v2.csv", "my-file-v2.csv"),
    ("a dot and a space", "v1. final.txt", "v1-final.txt"),
    ("a hyphen and a dot", "a-.b.txt", "a-b.txt"),
    ("space around the stem", "  shot  .png", "shot.png"),
    ("a compatibility form", "\ufb01le.txt", "file.txt"),
    ("a letter that takes no accent off", "Straße.txt", "stra-e.txt"),
    ("no suffix", "Makefile", "makefile"),
    ("a dot last", "notes.", "notes"),
    ("a suffix of other characters", "notes.T-X_T", "notes.txt"),
    ("a suffix of other characters alone", "notes.__", "notes"),
    ("a suffix of more than 10", "data.abcdefghijklmno", "data.abcdefghij"),
    ("a stem of more than 80", "a" * 100 + ".txt", "a" * 80 + ".txt"),
    ("a cut that ends at a hyphen", "a" * 79 + " b.txt", "a" * 79 + ".txt"),
    ("an empty stem and a suffix", " .png", "file.png"),
    ("dots alone", "....", "file"),
    ("no name", None, "pasted"),
    ("an empty name", "", "pasted"),
]

# The type an upload without a name carries, None for none, and the name it is made into, rule 289; the bytes are
# never looked at.
NAMELESS = [
    ("image/png", "pasted.png"),
    ("image/jpeg", "pasted.jpg"),
    ("image/gif", "pasted.gif"),
    ("image/webp", "pasted.webp"),
    ("image/svg+xml", "pasted"),
    ("application/pdf", "pasted"),
    (None, "pasted"),
]

# name of the case, the names the thing's folder holds, the made name, the name stored, rule 266: the next number
# that no file of the folder holds in any case, put after the stem.
NUMBERED = [
    ("one held", ["crash.png"], "crash.png", "crash-2.png"),
    ("two held", ["crash.png", "crash-2.png"], "crash.png", "crash-3.png"),
    ("held in another case", ["Crash.PNG"], "crash.png", "crash-2.png"),
    ("the next held in another case", ["crash.png", "CRASH-2.png"], "crash.png", "crash-3.png"),
    ("only a numbered one held", ["crash-2.png"], "crash.png", "crash.png"),
    ("a numbered name held", ["crash-2.png"], "crash-2.png", "crash-2-2.png"),
    ("no suffix", ["env"], "env", "env-2"),
    ("a lone dot in the stem", ["archive.tar.gz"], "archive.tar.gz", "archive.tar-2.gz"),
]

# A file's name and the type the server serves it as, None for one it serves to download, rules 277, 294 and 295:
# the page shows an asset of the same names as an image when it is written as one. A name in upper case is one a
# hand put there.
SUFFIXES = [
    ("crash.png", "image/png"),
    ("crash.jpg", "image/jpeg"),
    ("crash.jpeg", "image/jpeg"),
    ("crash.gif", "image/gif"),
    ("crash.webp", "image/webp"),
    ("Crash.PNG", "image/png"),
    ("CRASH.JPEG", "image/jpeg"),
    ("flame.svg", None),
    ("report.pdf", None),
    ("notes.txt", None),
    ("page.html", None),
    ("crash.png.txt", None),
    ("crash.bmp", None),
    ("crash.avif", None),
    ("png", None),
    ("crash-png", None),
]

ISSUE = "12-the-board-forgets-its-filter"
# An address in a text and the asset it is, as (folder, name, file), None where it is none, rule 275: a path from the
# root of the state repository of exactly four segments, the first assets and the second one of FOLDERS; or, rule
# 347, assets, branches, the path of a review's ref after refs/coduck/branches/ and the file, the name read from that
# path as names.name_of reads the ref, so that no folder of one review is a file of another.
ADDRESSES = [
    (f"/assets/issues/{ISSUE}/crash.png", ("issues", ISSUE, "crash.png")),
    ("/assets/products/1-coduck/logo.png", ("products", "1-coduck", "logo.png")),
    ("/assets/projects/1-the-feed/plan.pdf", ("projects", "1-the-feed", "plan.pdf")),
    ("/assets/reviews/7-faster-board/flame.svg", ("reviews", "7-faster-board", "flame.svg")),
    ("/assets/issues/99-gone/crash.png", ("issues", "99-gone", "crash.png")),
    (f"/assets/issues/{ISSUE}/Crash.PNG", ("issues", ISSUE, "Crash.PNG")),
    (f"/assets/notes/{ISSUE}/crash.png", None),
    (f"/assets/Issues/{ISSUE}/crash.png", None),
    (f"/assets/issues/{ISSUE}", None),
    (f"/assets/issues/{ISSUE}/", None),
    ("/assets/issues//crash.png", None),
    (f"/assets/issues/{ISSUE}/shots/crash.png", None),
    (f"/assets/issues/{ISSUE}/../13-the-pager/crash.png", None),
    ("/assets/issues/./crash.png", None),
    ("/assets/crash.png", None),
    (f"assets/issues/{ISSUE}/crash.png", None),
    (f"//assets/issues/{ISSUE}/crash.png", None),
    (f"https://example.test/assets/issues/{ISSUE}/crash.png", None),
    ("/assets/branches/2-pond/feature/fix-null-arrays/@2/shot.png", ("branches", "2-pond:feature/fix-null-arrays:2", "shot.png")),
    ("/assets/branches/1-coduck/instances/%401/crash.png", ("branches", "1-coduck:instances", "crash.png")),
    ("/assets/branches/3-reeds/user@@host/x/@1/plan.pdf", ("branches", "3-reeds:user@host/x", "plan.pdf")),
    ("/assets/branches/1-coduck/fix%231/@1/crash.png", ("branches", "1-coduck:fix#1", "crash.png")),
    ("/assets/branches/1-coduck/a%252Fb/@1/crash.png", ("branches", "1-coduck:a%2Fb", "crash.png")),
    ("/assets/branches/1-coduck/instances/crash.png", None),
    ("/assets/branches/1-coduck/@1/crash.png", None),
    ("/assets/branches/1-coduck/instances/@1", None),
    ("/assets/branches/1-coduck/instances/@01/crash.png", None),
    ("/assets/branches/Coduck/instances/@1/crash.png", None),
    ("/assets/branches/1-coduck/user@host/@1/crash.png", None),
    ("/assets/branches/1-coduck/a/@1/b/@1/crash.png", None),
    ("/assets/branches/1-coduck/instances/@1/shots/crash.png", None),
    ("/assets/branches/1-coduck/a..b/@1/crash.png", None),
]

# The file of a thing, a relative address in its text or its comments, and the address of the asset it resolves to,
# None where it resolves to none, rule 276; in a review's texts a relative address is never an asset.
RELATIVE = [
    (f"issues/{ISSUE}.md", f"../assets/issues/{ISSUE}/crash.png", f"/assets/issues/{ISSUE}/crash.png"),
    (f"issues/{ISSUE}.md", f"./../assets/issues/{ISSUE}/crash.png", f"/assets/issues/{ISSUE}/crash.png"),
    (f"issues/{ISSUE}.md", "../assets/issues/13-the-pager/plan.pdf", "/assets/issues/13-the-pager/plan.pdf"),
    ("projects/1-the-feed.md", "../assets/projects/1-the-feed/plan.pdf", "/assets/projects/1-the-feed/plan.pdf"),
    ("products/1-coduck.md", "../assets/products/1-coduck/logo.png", "/assets/products/1-coduck/logo.png"),
    (f"issues/{ISSUE}.md", f"assets/issues/{ISSUE}/crash.png", None),
    (f"issues/{ISSUE}.md", f"../assets/notes/{ISSUE}/crash.png", None),
    (f"issues/{ISSUE}.md", f"../assets/issues/{ISSUE}/shots/crash.png", None),
    (f"issues/{ISSUE}.md", "../assets/branches/1-coduck/instances/@1/crash.png", "/assets/branches/1-coduck/instances/%401/crash.png"),
    (f"issues/{ISSUE}.md", "../assets/branches/1-coduck/instances/crash.png", None),
]


def path_of(folder: str, name: str, file: str) -> str:
    """Rules 260 and 347: the path on main of a file attached to the thing of the folder and the name,
    assets/FOLDER/NAME/FILE; a review named by its branch, given under reviews or under branches, keeps its files
    under branches at the path of its ref after refs/coduck/branches/."""
    if folder in ("reviews", "branches") and names.parts(name) is not None:
        return f"assets/branches/{names.ref_of(name).removeprefix(names.PREFIX)}/{file}"
    return f"assets/{folder}/{name}/{file}"


def address_of(folder: str, name: str, file: str) -> str:
    """Rule 347: the address of a file attached, its path on main after a slash with each segment percent-encoded as
    quote with no safe character writes it."""
    return "/" + "/".join(quote(part, safe="") for part in path_of(folder, name, file).split("/"))


def markdown(folder: str, name: str, file: str) -> str:
    """The line that an attach prints and an upload answers, rule 280: an image for a suffix of IMAGES, else a link."""
    link = f"[{file}]({address_of(folder, name, file)})"
    return "!" + link if file.rpartition(".")[2] in IMAGES and "." in file else link
