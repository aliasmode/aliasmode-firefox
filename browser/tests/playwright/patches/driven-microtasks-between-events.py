"""
What a page queues in one input event runs before the next, as when a person types.

The browser empties the microtask queue after each listener of an event it fires
itself. A driver's message arrives in a script, and events fired from inside a
script leave the queue full until that script ends: keydown, keypress, beforeinput
and input would then all come before the first queued task, which no person's
typing does. PageAgent.js fires keys and touches outside the script's level.

    python browser/tests/playwright/patches/driven-microtasks-between-events.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

PAGE = """<!doctype html><html><body><input id="field"><button id="button">b</button><script>
  const seen = [];
  for (const type of ['keydown', 'keypress', 'beforeinput', 'input', 'keyup', 'mousedown', 'mouseup', 'click', 'touchstart', 'touchend'])
    addEventListener(type, (e) => { seen.push(type); queueMicrotask(() => seen.push('task')); }, true);
</script></body></html>"""


def main() -> int:
    from camoufox.sync_api import Camoufox

    failures = []
    with Camoufox(executable_path=str(resolve_binary()), headless=True, os="linux", main_world_eval=True,
                  i_know_what_im_doing=True) as browser:
        page = browser.new_context(has_touch=True).new_page()
        page.set_content(PAGE)
        page.click("#field")
        for name, act, wanted in (
            ("a key", lambda: page.keyboard.press("a"), ["keydown", "keypress", "beforeinput", "input", "keyup"]),
            ("a click", lambda: page.click("#button"), ["mousedown", "mouseup", "click"]),
            ("a touch", lambda: page.touchscreen.tap(20, 20), ["touchstart", "touchend"]),
        ):
            page.evaluate("mw:() => { seen.length = 0; }")
            act()
            page.wait_for_timeout(200)
            seen = page.evaluate("mw:() => seen")
            print(f"{name}: {seen}")
            order = [entry for event in wanted for entry in (event, "task")]
            if seen[: len(order)] != order:
                failures.append(f"{name}: {seen[: len(order)]}, not {order}")
    for failure in failures:
        print("FAIL:", failure)
    print("failed" if failures else "passed")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
