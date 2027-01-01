"""
A notch of the user's mouse wheel is the one of the OS the page is told.

Stock Firefox gives a page 6 lines and wheelDelta -120 for a notch on Windows and
Linux: 3 lines of the system, doubled by mousewheel.system_scroll_override. macOS
has no such factor and no notches: the lines grow with the speed of the wheel, and
wheelDelta is three times the pixels (driven-wheel-notches.py has the numbers).
An identity of macOS elsewhere showed -120 there (zzz-identity-wheel.patch). The
launcher sets the pref of the factor.

With Shift, macOS makes a notch a sideways one before Firefox gets it, and a page
reads deltaX. The others leave it to Firefox, and a page reads deltaY. The page
scrolls sideways on all of them, which needs the launcher's
mousewheel.with_shift.action.

The wheel is turned with XTest, so the guard needs xdotool and runs on Linux.

    python browser/tests/playwright/patches/wheel-notch.py
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import hidden_display, resolve_binary  # noqa: E402

PAGE = """<!doctype html><title>WHEEL</title><body style="margin:0;height:9000px;width:9000px"><p id="log"></p><p id="shift"></p><script>
  const seen = [];
  const on = (e) => { if (e.shiftKey) { if (e.type === 'wheel') shift.textContent = JSON.stringify([e.deltaMode, e.deltaX, e.deltaY]); return; }
                      seen.push(e.type === 'wheel' ? [e.type, e.deltaMode, e.deltaY, e.wheelDeltaY] : [e.type, e.detail]);
                      log.textContent = JSON.stringify(seen); };
  for (const type of ['wheel', 'DOMMouseScroll', 'MozMousePixelScroll']) addEventListener(type, on);
</script>"""


def probe(binary, os_name):
    from camoufox.sync_api import Camoufox

    with Camoufox(executable_path=str(binary), headless=False, os=os_name, i_know_what_im_doing=True) as browser:
        page = browser.new_page()
        page.set_content(PAGE)
        page.wait_for_timeout(500)
        subprocess.run(["xdotool", "mousemove", "500", "500", "click", "5"], check=True)
        page.wait_for_timeout(800)
        subprocess.run(["xdotool", "keydown", "shift", "click", "5", "keyup", "shift"], check=True)
        page.wait_for_timeout(800)
        return page.evaluate("() => [...['log', 'shift'].map((id) => JSON.parse(document.getElementById(id).textContent || '[]')), [scrollX, scrollY]]")


def main() -> int:
    if not shutil.which("xdotool"):
        raise SystemExit("xdotool is required for this guard")
    binary, failures = resolve_binary(), []
    with hidden_display() as display:
        os.environ["DISPLAY"] = display
        for os_name in ("windows", "macos", "linux"):
            seen, shifted, scrolled = probe(binary, os_name)
            line = next((e[1] / 3 for e in seen if e[0] == "MozMousePixelScroll"), 0)
            lines, delta = (3, -9 * line) if os_name == "macos" else (6, -120)
            want = [["wheel", 1, lines, delta], ["DOMMouseScroll", 3], ["MozMousePixelScroll", 3 * line]]
            print(f"  {os_name:8} {seen}, with Shift {shifted}, scrolled {scrolled}")
            if not line or seen != want:
                failures.append(f"{os_name}: {seen}, stock has {want}")
            if shifted != ([1, 3, 0] if os_name == "macos" else [1, 0, 6]):
                failures.append(f"{os_name}: {shifted} with Shift")
            if not scrolled[0] or scrolled[0] != scrolled[1]:
                failures.append(f"{os_name}: scrolled {scrolled} by a notch down and one with Shift")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS a notch is the one of the claimed OS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
