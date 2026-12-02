"""The page at the size of a state of 500 issues: Issues draws its rows in under 1.5 seconds from the start of the
load, and its search field narrows them in under 100 milliseconds a key."""

from playwright.sync_api import expect

import pagefixtures as pf
from pagefixtures import cd

# The time from the start of the load to the moment the rows are all there, as the page's own clock says it.
DRAWN = """(count) => {
  window.drawnAt = null;
  const seen = () => {
    if (window.drawnAt === null && document.querySelectorAll('[data-cd="issue-row"]').length >= count) window.drawnAt = performance.now();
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
    """Whether the generated issue n stands on Issues: in no project, which holds the first 200, and open, not in the
    inbox."""
    return n > 200 and pf.BIG_STATES[n % 7] in ("proposed", "todo", "in progress", "paused")


def test_issues_draws_500_issues_in_under_a_second_and_a_half(server, big_state, tab):
    count = sum(shown(n) for n in range(1, pf.BIG + 1))
    tab.add_init_script(f"({DRAWN})({count})")

    tab.goto(server.url("/issues"))

    expect(tab.locator(cd("issue-row"))).to_have_count(count)
    drawn = tab.evaluate("() => window.drawnAt")
    assert drawn is not None and drawn < 1500, f"the rows were drawn {drawn} milliseconds after the load started"


def test_filtering_500_issues_takes_under_100_milliseconds_a_key(server, big_state, tab):
    count = sum(shown(n) for n in range(1, pf.BIG + 1))
    left = sum(shown(n) and n % 5 == 1 for n in range(1, pf.BIG + 1))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row"))).to_have_count(count)

    took = tab.evaluate(TYPED, WORDS)

    expect(tab.locator(cd("issue-row"))).to_have_count(left)
    assert max(took) < 100, f"a key took {max(took):.0f} milliseconds: {[round(t) for t in took]}"
