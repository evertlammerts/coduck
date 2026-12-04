"""The page at the size of a state of 500 issues: Issues draws its first page in under 1.5 seconds from the start of
the load, its sections counting every open issue outside the inbox, and its search field narrows them in under 100
milliseconds a key."""

from playwright.sync_api import expect

import pagefixtures as pf
from pagefixtures import cd

# The time from the start of the load to the moment the first page is there and its section counts every row it
# holds, as the page's own clock says it.
DRAWN = """(count) => {
  window.drawnAt = null;
  const seen = () => {
    const rest = document.querySelector('[data-cd="section"][data-section="rest"]');
    if (window.drawnAt === null && rest && rest.dataset.n === String(count) && document.querySelectorAll('[data-cd="issue-row"]').length) window.drawnAt = performance.now();
  };
  new MutationObserver(seen).observe(document, { childList: true, subtree: true });
}"""
# Types the words into the search field a key at a time, each key as one input event, and answers how long each took
# until the next frame.
TYPED = """async (words) => {
  const field = document.querySelector('[data-cd="list-search"]');
  const took = [];
  for (let n = 1; n <= words.length; n += 1) {
    const start = performance.now();
    field.value = words.slice(0, n);
    field.dispatchEvent(new Event("input", { bubbles: true }));
    await new Promise((done) => requestAnimationFrame(() => done()));
    took.push(performance.now() - start);
  }
  return took;
}"""
WORDS = "about pins"


def shown(n: int) -> bool:
    """Whether the generated issue n stands on Issues while it shows the open ones: open and not in the inbox, in a
    project or in none."""
    return pf.BIG_STATES[n % 7] in ("proposed", "todo", "in progress", "paused")


def rest(tab):
    return tab.locator(cd("section", section="rest"))


def test_issues_draws_500_issues_in_under_a_second_and_a_half(server, big_state, tab):
    count = sum(shown(n) for n in range(1, pf.BIG + 1))
    tab.add_init_script(f"({DRAWN})({count})")

    tab.goto(server.url("/issues"))

    expect(rest(tab)).to_have_attribute("data-n", str(count))
    expect(tab.locator(cd("issue-row"))).to_have_count(min(count, 25))
    drawn = tab.evaluate("() => window.drawnAt")
    assert drawn is not None and drawn < 1500, f"the rows were drawn {drawn} milliseconds after the load started"


def test_filtering_500_issues_takes_under_100_milliseconds_a_key(server, big_state, tab):
    count = sum(shown(n) for n in range(1, pf.BIG + 1))
    left = sum(shown(n) and n % 5 == 1 for n in range(1, pf.BIG + 1))
    tab.goto(server.url("/issues"))
    expect(rest(tab)).to_have_attribute("data-n", str(count))

    took = tab.evaluate(TYPED, WORDS)

    expect(rest(tab)).to_have_attribute("data-n", str(left))
    expect(tab.locator(cd("issue-row"))).to_have_count(min(left, 25))
    assert max(took) < 100, f"a key took {max(took):.0f} milliseconds: {[round(t) for t in took]}"
