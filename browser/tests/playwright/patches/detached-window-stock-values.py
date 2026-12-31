"""
A document that is not laid out answers what stock's does there.

The window of a removed iframe has no pres context and no widget. Stock Firefox
then answers devicePixelRatio 1, navigator.maxTouchPoints 0 and screen.colorDepth
24, whatever the screen (measured on Windows at 250 %, on Linux, and on a Mac with
a 30-bit screen), and the media query (color) in a frame with display: none goes
by 24 bits too. Camoufox answered the identity's values there
(fingerprint-injection.patch, zz-stock-cost-parity.patch, screen-spoofing.patch),
so a page read a value no stock browser gives.

The fonts of such a document are the page's own in stock. Its canvases and font
sets have no font visibility provider, as the browser's own lookups in the parent
process: both went past the identity's fonts to all of the computer's
(font-hijacker.patch, IsPageLookup).

    python browser/tests/playwright/patches/detached-window-stock-values.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs, resolve_binary  # noqa: E402

# A touchscreen identity: stock's baseline fingerprinting protection reports
# more than one touch point as 5 (nsRFPService::CollapseMaxTouchPoints), and the
# launcher claims what the browser reports (follow_baseline_protection), so 5
# is the only multi-touch value an identity can answer.
SCALE = 2.5
CONFIG = {"window.devicePixelRatio": SCALE, "navigator.maxTouchPoints": 5, "screen.colorDepth": 30, "screen.pixelDepth": 30}
# Families of a stock Linux, Windows and macOS, none of them in the identity's list.
FONTS = """const fonts = async (d, w) => {
  const names = ['DejaVu Sans', 'DejaVu Serif', 'Liberation Serif', 'Segoe UI', 'Cambria', 'Menlo', 'Didot'];
  const c = d.createElement('canvas').getContext('2d');
  const width = (font) => { c.font = '60px ' + font; return c.measureText('mmmWWliQ@& 0O').width; };
  const local = await Promise.all(names.map((n) => new w.FontFace('q', `local("${n}")`).load().then(() => true, () => false)));
  return { canvas: names.filter((n) => ['monospace', 'serif'].some((g) => width(`"${n}", ${g}`) !== width(g))),
           local: names.filter((_, i) => local[i]) };
};"""
PROBE = """async () => {
  """ + FONTS + """
  const frame = (style = '') => { const f = document.createElement('iframe'); f.style = style; return document.documentElement.appendChild(f); };
  const read = (w) => [w.devicePixelRatio, w.navigator.maxTouchPoints, w.screen.colorDepth, w.screen.pixelDepth];
  const removed = frame(), hidden = frame('display: none');
  const w = removed.contentWindow, d = removed.contentDocument;
  const attached = read(w);
  removed.remove();
  return JSON.stringify({ attached, detached: read(w), deep: matchMedia('(color: 10)').matches,
    hiddenDepth: hidden.contentWindow.matchMedia('(color: 8)').matches,
    fonts: { page: await fonts(document, window), hidden: await fonts(hidden.contentDocument, hidden.contentWindow),
             removed: await fonts(d, window), created: await fonts(document.implementation.createHTMLDocument(''), window) } });
}"""


def evaluate(options: dict, script: str) -> dict:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.firefox.launch(**options)
        try:
            return json.loads(browser.new_page(device_scale_factor=SCALE).evaluate(script))
        finally:
            browser.close()


def main() -> int:
    from camoufox.utils import launch_options

    options = launch_options(**launch_kwargs(os="windows", config=CONFIG, fonts=["Arial"], custom_fonts_only=True,
                                             i_know_what_im_doing=True))
    # The launcher's own keeps the computer's fonts away on Linux, where the list has to.
    options["env"].pop("FONTCONFIG_FILE", None)
    got = evaluate(options, PROBE)
    there = evaluate({"executable_path": str(resolve_binary()), "headless": True},
                     "async () => { " + FONTS + " return JSON.stringify(await fonts(document, window)); }")
    print(f"  {got}\n  this computer's fonts: {there}")
    failures = []
    if got["attached"] != [SCALE, 5, 30, 30] or not got["deep"]:
        failures.append("the page or an attached frame does not answer the identity's values, so nothing was tested")
    if got["detached"] != [1, 0, 24, 24]:
        failures.append(f"a removed frame's window answers {got['detached']}, stock's answers [1, 0, 24, 24]")
    if not got["hiddenDepth"]:
        failures.append("a frame with display: none has more than the 8 bits per colour of stock's")
    if not there["canvas"] or not there["local"]:
        failures.append("this computer has none of the fonts the test asks for, so nothing was tested")
    for where, fonts in got["fonts"].items():
        if fonts != {"canvas": [], "local": []}:
            failures.append(f"{where}: fonts of the computer that the identity does not have: {fonts}")
    for failure in failures:
        print(f"FAIL: {failure}")
    if not failures:
        print("PASS: removed, hidden and created documents answer as stock's do, with the fonts of the page")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
