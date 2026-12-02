"""Rules 91 to 95 for products: a product is its title and text, with a header only for an origin or labels it
offers, issues and projects name a product that exists, and a product that cannot be read keeps its issues."""

import statecases as cases
import statefixtures as sf

F = cases.F
CODUCK = "https://example.test/coduck"
BROKEN_PRODUCT = f"{F}\norigin: https://example.test/broken\n\nlabels:\n  - x\n{F}\n# Broken product\n"
UNREADABLE = "product 3-broken cannot be changed while its header cannot be read: products/3-broken.md:3: an empty line inside the header"


def test_a_product_with_nothing_is_its_title_alone(coduck, isolated, note, tmp_path):
    sf.seed(isolated, {})
    path = sf.state_path(isolated)

    made = coduck(tmp_path, "products", "new", "-t", "CoDuck")
    from_a_file = coduck(tmp_path, "products", "new", note("# Café crème\n\nA product of the kitchen.\n"))
    sf.hand_commit(path, {"products/3-empty.md": ""}, when=None)
    shown = coduck(tmp_path, "products", "show", "3")
    listed = coduck(tmp_path, "products", "list")
    files = sf.files_at(path)

    assert sf.outcome(made) == (0, "created product 1-coduck\n", "")
    assert sf.outcome(from_a_file) == (0, "created product 2-cafe-creme\n", "")
    assert (files["products/1-coduck.md"], files["products/2-cafe-creme.md"]) == ("# CoDuck\n", "# Café crème\n\nA product of the kitchen.\n")
    assert sf.subjects(path)[1:] == ["create product 2-cafe-creme", "create product 1-coduck", "Bring in the files"]
    assert shown.out.split("\n")[0] == "product 3-empty: 3-empty"
    assert sorted(listed.out.splitlines()) == sorted(sf.aligned([("1-coduck", "no origin", "CoDuck"), ("2-cafe-creme", "no origin", "Café crème"), ("3-empty", "no origin", "3-empty")]).splitlines())


def test_origin_and_labels_make_and_drop_the_header(coduck, isolated, tmp_path):
    coduck.ok(tmp_path, "products", "new", "-t", "CoDuck")
    path = sf.state_path(isolated)

    results = []
    files = []
    for args in (("set", "1", "origin", CODUCK), ("add", "1", "labels", "defect", "feature"), ("set", "-d", "1", "origin"), ("remove", "1", "labels", "defect", "feature")):
        results.append(coduck(tmp_path, "products", *args))
        files.append(sf.file_at(path, "products/1-coduck.md"))
    written = sf.head(path)
    refused = coduck(tmp_path, "products", "set", "1", "origin", "x", "y")
    usage = [coduck(tmp_path, "products", "set", *args) for args in (("-d", "1", "title"), ("1", "title"), ("1", "origin"), ("1", "labels", "x"))]
    with_both = coduck(tmp_path, "products", "new", "-o", "https://example.test/coduck-page", "-l", "page", "-l", "command", "-t", "CoDuck's page")
    shown = coduck(tmp_path, "products", "show", "2")

    assert [sf.outcome(result) for result in results] == [
        (0, f"origin of product 1-coduck: {CODUCK}\n", ""),
        (0, "labels of product 1-coduck: defect, feature\n", ""),
        (0, "origin of product 1-coduck: none\n", ""),
        (0, "labels of product 1-coduck: none\n", ""),
    ]
    assert files == [
        f"{F}\norigin: {CODUCK}\n{F}\n# CoDuck\n",
        f"{F}\norigin: {CODUCK}\nlabels:\n  - defect\n  - feature\n{F}\n# CoDuck\n",
        f"{F}\nlabels:\n  - defect\n  - feature\n{F}\n# CoDuck\n",
        "# CoDuck\n",
    ]
    assert sf.subjects(path, written)[:4] == [
        "remove defect, feature from labels of product 1-coduck",
        "remove origin of product 1-coduck",
        "add defect, feature to labels of product 1-coduck",
        f"set origin of product 1-coduck to {CODUCK}",
    ]
    assert sf.outcome(refused) == (1, "", "coduck: an origin is one line without white space or control characters: 'x y'\n")
    assert [(result.status, result.out) for result in usage] == [(2, "")] * 4
    assert sf.outcome(with_both) == (0, "created product 2-coducks-page\n", "")
    assert sf.file_at(path, "products/2-coducks-page.md") == f"{F}\norigin: https://example.test/coduck-page\nlabels:\n  - page\n  - command\n{F}\n# CoDuck's page\n"
    assert shown.out.split("\n")[:3] == ["product 2-coducks-page: CoDuck's page", "origin: https://example.test/coduck-page", "labels offered: page, command"]


def test_labels_offered_and_in_use(coduck, server, isolated, tmp_path):
    sf.seed(
        isolated,
        {
            "products/1-coduck.md": sf.product("CoDuck", labels=["defect", "feature"]),
            "products/2-coducks-page.md": sf.product("CoDuck's page"),
            "issues/1-a.md": sf.issue("A", labels=["defect", "crash"]),
            "issues/2-b.md": sf.issue("B", state="todo", labels=["defect"]),
            "issues/3-c.md": sf.issue("C", product="2-coducks-page", labels=["defect", "elsewhere"]),
            "projects/1-p.md": sf.project("P", labels=["defect"]),
        },
    )

    product = server.get("/api/products/1-coduck").expect_ok().json["product"]
    issue = server.get("/api/issues/1-a").expect_ok().json["issue"]
    elsewhere = server.get("/api/issues/3-c").expect_ok().json["issue"]
    shown = coduck(tmp_path, "products", "show", "coduck")
    lines = shown.out.split("\n")

    assert product["labels"] == ["defect", "feature"]
    assert product["labelsInUse"] == [{"label": "defect", "issues": 2, "projects": 1, "offered": True}, {"label": "crash", "issues": 1, "projects": 0, "offered": False}]
    assert (issue["offered"], elsewhere["offered"]) == (["defect", "feature"], [])
    assert "labels offered: defect, feature" in lines
    assert "labels in use: defect (2 issues, 1 project), crash (1 issue, not offered)" in lines
    assert "issues: 2 open, 0 closed" in lines
    assert "projects: 1 open, 0 closed" in lines


def test_issues_and_projects_need_a_product_that_exists(coduck, server, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    results = [
        coduck(tmp_path, "issues", "new", "-p", "99", "-t", "X"),
        coduck(tmp_path, "projects", "new", "-p", "nothing", "-t", "X"),
        coduck(tmp_path, "issues", "set", "1", "product", "99"),
        coduck(tmp_path, "projects", "new", "-p", "issues/1-a.md", "-t", "X"),
    ]
    answers = [
        server.post("/api/issues", {"title": "X", "product": "99-gone"}),
        server.post("/api/projects", {"title": "X", "product": "99-gone"}),
        server.put("/api/issues/1-a/product", {"value": "99-gone"}),
        server.post("/api/issues", {"title": "X", "product": "1-a"}),
    ]

    assert [sf.outcome(result) for result in results] == [
        (1, "", "coduck: there is no product 99\n"),
        (1, "", "coduck: there is no product nothing\n"),
        (1, "", "coduck: there is no product 99\n"),
        (1, "", "coduck: there is no product issues/1-a.md\n"),
    ]
    assert [(answer.status, answer.json) for answer in answers] == [
        (404, {"error": "there is no product 99-gone"}),
        (404, {"error": "there is no product 99-gone"}),
        (404, {"error": "there is no product 99-gone"}),
        (404, {"error": "there is no product 1-a"}),
    ]
    assert sf.main(path) == before


def test_a_product_that_cannot_be_read_shows_by_its_file_name_and_keeps_its_issues(coduck, server, isolated, tmp_path):
    sf.seed(isolated, {"products/3-broken.md": BROKEN_PRODUCT, "issues/1-a.md": sf.issue("A", product="3-broken"), "projects/1-p.md": sf.project("P", product="3-broken", issues=["1-a"])})
    path = sf.state_path(isolated)
    before = sf.main(path)

    product = server.get("/api/products/3-broken").expect_ok().json["product"]
    issue = server.get("/api/issues/1-a").expect_ok().json["issue"]
    project = server.get("/api/projects/1-p").expect_ok().json["project"]
    problems = coduck(tmp_path, "problems")
    shown = coduck(tmp_path, "products", "show", "3")
    listed = coduck(tmp_path, "issues", "list")
    refused = [coduck(tmp_path, "products", *args) for args in (("add", "3", "labels", "y"), ("set", "3", "title", "Mended"), ("set", "-d", "3", "origin"))]

    assert (product["title"], product["unreadable"], product["issues"], product["projects"]) == ("3-broken", True, {"open": 1, "closed": 0}, {"open": 1, "closed": 0})
    assert (issue["product"], issue["offered"], issue["problems"], issue["unreadable"]) == ({"name": "3-broken", "title": "3-broken"}, [], [], False)
    assert project["product"] == {"name": "3-broken", "title": "3-broken"}
    assert sf.outcome(problems) == (1, "products/3-broken.md:3: an empty line inside the header\n", "")
    assert shown.out.split("\n")[:3] == ["product 3-broken: 3-broken", "cannot be read:", "  products/3-broken.md:3: an empty line inside the header"]
    assert sf.outcome(listed) == (0, "1-a  inbox  3-broken  A\n", "")
    assert [sf.outcome(result) for result in refused] == [(1, "", f"coduck: {UNREADABLE}\n")] * 3
    assert sf.main(path) == before
