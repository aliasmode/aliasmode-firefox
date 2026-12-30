"""
The claimed screen has fewer CSS pixels in a page that is zoomed in, as a real one.

Firefox tells the screen in the CSS pixels of the page: at 110 % a screen of
1920 px is 1760 px wide, for screen.width, screen.availHeight and device-width
alike. The claimed screen stayed at 1920 px while innerWidth, outerWidth and
devicePixelRatio followed the zoom, so at 50 % the window was larger than its
screen (screen-spoofing.patch).

The guard zooms a page of an identity whose screen is not the real one, and of
one that claims the real screen, whose size is a fraction of a pixel. The
control is the same browser without an identity on a real screen of that size.

    python browser/tests/playwright/patches/screen-follows-zoom.py
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import Marionette, free_port, marionette_args, marionette_env, resolve_binary  # noqa: E402

# (the real screen in device pixels, its scale, the claimed screen, the screen behind the claim)
CASES = [((1920, 1080), 1, (1920, 1080), (2560, 1440)),
         ((2256, 1504), 1.5, (1504, 1003), (2256, 1504))]
ZOOMS = [1, 1.1, 1.33, 2, 0.9, 0.67, 0.5]
PROBE = """() => {
  let low = 0, high = 9000;
  while (high - low > 0.01) {
    const middle = (low + high) / 2;
    if (matchMedia(`(min-device-width: ${middle}px)`).matches) low = middle; else high = middle;
  }
  return [screen.width, screen.height, screen.availWidth, screen.availHeight, Math.round(low * 10) / 10];
}"""


def zoomed(playwright, binary, screen, scale, claim=None):
    """The probe's answer at each zoom of ZOOMS, on a real screen of this size and scale."""
    port = free_port()
    prefs = {"marionette.port": port, "layout.css.devPixelsPerPx": str(scale)}
    env = {**marionette_env(), "MOZ_HEADLESS_WIDTH": str(screen[0]), "MOZ_HEADLESS_HEIGHT": str(screen[1]),
           "CAMOU_PREFS_1": json.dumps(prefs)}
    if claim:
        width, height = claim
        env["CAMOU_CONFIG_1"] = json.dumps({
            "screen.width": width, "screen.height": height, "screen.availLeft": 0, "screen.availTop": 0,
            "screen.availWidth": width, "screen.availHeight": height})
    browser = playwright.firefox.launch(executable_path=str(binary), headless=True, args=marionette_args(), env=env)
    chrome = None
    try:
        page = browser.new_page(no_viewport=True)
        page.goto("data:text/html,<body>zoom")
        chrome = Marionette(port)
        answers = {}
        for zoom in ZOOMS:
            chrome.js(f"ZoomManager.setZoomForBrowser(gBrowser.selectedBrowser, {zoom}); return true;")
            deadline = time.time() + 10
            while abs(page.evaluate("devicePixelRatio") - zoom * scale) > 0.05 and time.time() < deadline:
                time.sleep(0.05)
            answers[zoom] = page.evaluate(PROBE)
        return answers
    finally:
        if chrome:
            chrome.close()
        browser.close()


def main() -> int:
    from playwright.sync_api import sync_playwright

    binary = resolve_binary()
    failures = 0
    with sync_playwright() as playwright:
        for screen, scale, claim, behind in CASES:
            real = zoomed(playwright, binary, screen, scale)
            claimed = zoomed(playwright, binary, behind, scale, claim)
            print(f"  {claim[0]}x{claim[1]} on a real screen of {behind[0]}x{behind[1]} at {scale}")
            for zoom in ZOOMS:
                same = claimed[zoom] == real[zoom]
                failures += not same
                print(f"  {zoom:>4}  claimed {claimed[zoom]}  real {real[zoom]}{'' if same else '  DIFFERENT'}")
            if real[1][0] != claim[0] or real[1.1][0] >= claim[0]:
                print(f"FAIL: the control is no {claim[0]} px screen that follows the zoom")
                return 1
    if failures:
        print(f"FAIL: at {failures} zoom levels the claimed screen is not that of a real one")
        return 1
    print("PASS: the claimed screen follows the zoom of a page as a real one")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
