"""
What a page queues in one input event runs before the next, as when a person types.

The browser empties the microtask queue after each listener of an event it fires
itself. A driver's message arrives in a script, and events fired from inside a
script, or from a microtask of one, leave the queue full until that ends: keydown,
keypress, beforeinput and input would then all come before the first queued task,
which no person's typing does. PageAgent.js fires keys and touches from tasks of
their own.

The wanted order is stock Firefox's, 163.0b7 with real X keys and clicks. The two
tasks of beforeinput and input come after both, because the editor fires them from
its own listener for keypress.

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

DOWN = ["keydown", "task", "keypress", "task", "beforeinput", "input", "task", "task"]
UP = ["keyup", "task"]
CLICK = ["mousedown", "task", "mouseup", "task", "click", "task"]


def main() -> int:
    from camoufox.sync_api import Camoufox

    failures = []
    with Camoufox(executable_path=str(resolve_binary()), headless=True, os="linux", main_world_eval=True,
                  i_know_what_im_doing=True) as browser:
        page = browser.new_context(has_touch=True).new_page()
        page.set_content(PAGE)
        page.click("#field")
        for name, act, wanted in (
            ("a key", lambda: page.keyboard.press("a"), DOWN + UP),
            # The driver presses Shift first, and waits before the letter.
            ("a capital", lambda: page.keyboard.type("A"), ["keydown", "task"] + DOWN + UP + UP),
            ("a click", lambda: page.click("#button"), CLICK),
            ("a touch", lambda: page.touchscreen.tap(20, 20), ["touchstart", "task", "touchend", "task"] + CLICK),
        ):
            page.evaluate("mw:() => { seen.length = 0; }")
            act()
            page.wait_for_timeout(400)
            seen = page.evaluate("mw:() => seen")
            print(f"{name}: {seen}")
            if seen != wanted:
                failures.append(f"{name}: {seen}, not {wanted}")
    for failure in failures:
        print("FAIL:", failure)
    print("failed" if failures else "passed")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
