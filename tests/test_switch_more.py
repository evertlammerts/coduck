"""coduck state list where the oracle tests do not reach it, rule 466 of the commands: the URL of a state repository's
remote is listed without the credentials it holds, as every URL CoDuck shows."""

from __future__ import annotations

import gitfixtures as g
import repositoryfixtures as rp
import statefixtures as sf

TOKEN_URL = "https://ada:token-of-example@example.test/team/state.git?key=secret#part"
SHOWN = "https://example.test/team/state.git"


def test_switch_lists_a_remote_without_its_credentials(coduck, isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    team = rp.made(isolated, "team", sf.PRODUCTS, url=TOKEN_URL, letter="b")

    listing = coduck(tmp_path, "state", "list")

    assert sf.outcome(listing) == (0, rp.listed([("default", "no remote", "ids of digits"), ("team", SHOWN, "instance b")], "default"), "")
    assert "token-of-example" not in listing.out + listing.err
    assert g.git(team, "config", "remote.origin.url").strip() == TOKEN_URL
