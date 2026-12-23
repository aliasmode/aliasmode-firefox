r"""
A Linux identity on a Linux host draws the CSS generics, and emoji, as the host does.

On Linux fontconfig names the families of serif, sans-serif, monospace and the
default font; no pref does. A Linux identity's font list ("fonts") is made from
the fonts a Linux font pack has, which a host need not have. Before
zz-linux-identity-host-generics.patch the list also filtered fontconfig's
choice, so every generic resolved to nothing and all text drew in the first
family of the host's font list, as if the page had named it: serif, sans-serif
and monospace had one width (monospace 423 px where stock measures 313 px), and
U+1F600 drew that family's outline glyph (706 inked pixels, none coloured, 41.7
px wide) where stock draws Twemoji Mozilla (1324 inked, 1300 coloured, 40 px).
A generic's name in quotes ("serif", "sans-serif", "monospace") is no family
either: fontconfig's aliases for it name the host's families. The list filtered
those too, so all three drew in the default font, where stock draws the alias's
(measured on Ubuntu 24.04: stock 199.7, 195.55 and 211.93 px for 16 px
'Cwm fjordbank gly 0123'; ours 199.7 for all three).

The reference is the same binary with the same identity and no font list, which
resolves fonts as stock Firefox does on this host. The launch under test adds a
list that names the two families Firefox looks for emoji in (a pref names them:
the host's Noto Color Emoji, then its own Twemoji Mozilla) and no other family of
the host. The generics, their
names in quotes, a family that does not exist and the emoji must measure and
draw the same in both, and a family of the host that a page names must stay
hidden.

    python browser/tests/playwright/patches/linux-identity-host-generics.py
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

ORIGIN = "https://camoufox.test/"
# Monospaced families of the common Linux distributions. The host must have one:
# it is how the guard sees that a named host family stays hidden.
HOST_FAMILIES = ["DejaVu Sans Mono", "Liberation Mono", "Noto Sans Mono", "Ubuntu Mono", "Noto Mono", "FreeMono"]
FONT_LIST = ["Noto Color Emoji", "Twemoji Mozilla", "Font The Host Does Not Have"]
PAGE = r"""<!doctype html><meta charset=utf-8><body><script>
const hostFamilies = %HOST_FAMILIES%;
const text = 'mmmmmmmmmmlli1WQ@#';
const ctx = document.createElement('canvas').getContext('2d');
const width = (font, sample = text) => { ctx.font = font; return ctx.measureText(sample).width; };
const generics = {};
for (const family of ['serif', 'sans-serif', 'monospace', 'system-ui', '"serif"', '"sans-serif"', '"monospace"',
                      '"font that does not exist"']) {
  const span = document.createElement('span');
  span.style.cssText = `position:absolute;white-space:nowrap;font-size:72px;font-family:${family}`;
  span.textContent = text;
  document.body.append(span);
  generics[family] = [width(`72px ${family}`), span.getBoundingClientRect().width, span.getBoundingClientRect().height];
  span.remove();
}
// A named family renders when it changes the width of both a serif and a
// sans-serif fallback.
const named = hostFamilies.filter(f => ['serif', 'sans-serif'].every(g => width(`72px "${f}", ${g}`) !== width(`72px ${g}`)));
const emoji = {};
for (const family of ['serif', 'sans-serif', 'monospace']) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 60;
  const c = canvas.getContext('2d');
  c.font = `40px ${family}`;
  c.fillText('\u{1F600}', 5, 45);
  const data = c.getImageData(0, 0, 60, 60).data;
  let inked = 0, coloured = 0;
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3]) { inked++; if (data[i] !== data[i + 1] || data[i + 1] !== data[i + 2]) coloured++; }
  }
  emoji[family] = {inked, coloured, width: c.measureText('\u{1F600}').width};
}
document.documentElement.dataset.probe = JSON.stringify({generics, named, emoji});
</script>"""


async def probe(binary: Path, fonts: Optional[List[str]]) -> Dict[str, Any]:
    from playwright.async_api import async_playwright

    config: Dict[str, Any] = {"navigator.platform": "Linux x86_64"}
    if fonts is not None:
        config["fonts"] = fonts
    env = {**os.environ, "CAMOU_CONFIG_1": json.dumps(config)}
    page_html = PAGE.replace("%HOST_FAMILIES%", json.dumps(HOST_FAMILIES))
    async with async_playwright() as p:
        browser = await p.firefox.launch(executable_path=str(binary), headless=True, env=env)
        try:
            page = await browser.new_page()
            await page.route(ORIGIN, lambda route: route.fulfill(content_type="text/html", body=page_html))
            await page.goto(ORIGIN)
            result = await page.wait_for_function("() => document.documentElement.dataset.probe")
            return json.loads(await result.json_value())
        finally:
            await browser.close()


async def main() -> int:
    if not sys.platform.startswith("linux"):
        print("SKIP: fontconfig names the generics on Linux only")
        return 0
    binary = resolve_binary()
    print(f"Binary: {binary}")
    host = await probe(binary, None)
    listed = await probe(binary, FONT_LIST)
    failures: List[str] = []

    if not host["named"]:
        failures.append(f"the host has none of {', '.join(HOST_FAMILIES)}: the guard cannot see a named family stay hidden")
    for serif, monospace in (("serif", "monospace"), ('"serif"', '"monospace"')):
        if host["generics"][serif] == host["generics"][monospace]:
            failures.append(f"the host draws {serif} and {monospace} alike: the guard cannot tell them apart")
    for family, size in listed["generics"].items():
        print(f"  {family}: {size} with the font list, {host['generics'][family]} host")
        if size != host["generics"][family]:
            failures.append(f"{family} measures {size} with the font list, the host's {host['generics'][family]}")
    for family, drawn in listed["emoji"].items():
        print(f"  U+1F600 in {family}: {drawn} with the font list, {host['emoji'][family]} host")
        if drawn != host["emoji"][family]:
            failures.append(f"U+1F600 in {family} draws {drawn} with the font list, the host's {host['emoji'][family]}")
    print(f"  named host families that render: {host['named']} host, {listed['named']} with the font list")
    if listed["named"]:
        failures.append(f"host families outside the font list render by name: {', '.join(listed['named'])}")

    print()
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: a Linux identity's generics and emoji are the host's, and its font list still hides named families")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
