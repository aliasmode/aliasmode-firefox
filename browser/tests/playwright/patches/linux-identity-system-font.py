r"""
A Linux identity on a Linux host shows the host's desktop font, when its font list has it.

`font: caption` and the other CSS2 system-font keywords, `system-ui`, buttons and
text fields take the desktop's interface font. They named "Ubuntu" at 14.6667 px on
every Linux host. Most hosts do not have that family (Ubuntu 24.04's own is "Ubuntu
Sans"), and no font list named it, so a page read a desktop font it could not draw.
Stock Firefox reads what GTK names: the desktop's font, or "Sans" at 13.3333 px
where no desktop sets one (measured on stock Firefox 159.0.1 with this guard's
settings file: "DejaVu Sans Mono 14.6667px", and system-ui as wide as that family).

The guard gives GTK a font through its settings file and reads the keywords:

    * with no font list, and with one that has the family, the page reads that
      family at that size, and system-ui draws in it;
    * with a list that lacks it, the page reads GTK's own default and system-ui
      draws as sans-serif: the family is the user's choice, and the list hides it.

    python browser/tests/playwright/patches/linux-identity-system-font.py
"""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import hidden_display, resolve_binary  # noqa: E402

# A monospaced family: text in it is never as wide as in the host's sans-serif.
FAMILIES = ["DejaVu Sans Mono", "Liberation Mono", "Noto Sans Mono", "Ubuntu Mono", "Noto Mono", "FreeMono"]
POINTS, PIXELS = 11, "14.6667px"
KEYWORDS = ["caption", "icon", "menu", "message-box", "small-caption", "status-bar"]
READ = """(args) => {
  const [keywords, family] = args, probe = document.createElement('span'), button = document.createElement('button');
  probe.textContent = 'mmmmmmmmmmlli1WQ@#'; probe.style.whiteSpace = 'nowrap'; document.body.append(probe, button);
  const fonts = keywords.map(k => { probe.style.font = k; const s = getComputedStyle(probe); return s.fontFamily + ' ' + s.fontSize; });
  const width = f => { probe.style.font = '72px ' + f; return probe.getBoundingClientRect().width; };
  return {fonts: [...new Set(fonts)], button: getComputedStyle(button).fontFamily, systemUi: width('system-ui'),
          sans: width('sans-serif'), named: width(`"${family}", serif`), hidden: width('serif')};
}"""


async def read(binary: Path, config_home: str, family: str, fonts: Optional[List[str]]) -> Dict[str, Any]:
    from playwright.async_api import async_playwright

    config: Dict[str, Any] = {"navigator.platform": "Linux x86_64"}
    if fonts is not None:
        config["fonts"] = fonts
    env = {**os.environ, "XDG_CONFIG_HOME": config_home, "CAMOU_CONFIG_1": json.dumps(config)}
    async with async_playwright() as p:
        browser = await p.firefox.launch(executable_path=str(binary), headless=False, env=env)
        try:
            page = await browser.new_page()
            await page.goto("data:text/html,<!doctype html><body>")
            return await page.evaluate(READ, [KEYWORDS, family])
        finally:
            await browser.close()


async def main() -> int:
    if not sys.platform.startswith("linux"):
        print("SKIP: the desktop font is GTK's on Linux only")
        return 0
    binary = resolve_binary()
    installed = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, check=True).stdout
    family = next((f for f in FAMILIES if f in installed.replace(",", "\n").split("\n")), None)
    if not family:
        print(f"FAIL: the host has none of {', '.join(FAMILIES)}")
        return 1
    failures: List[str] = []
    with tempfile.TemporaryDirectory() as home, hidden_display():
        settings = Path(home) / "gtk-3.0" / "settings.ini"
        settings.parent.mkdir()
        settings.write_text(f"[Settings]\ngtk-font-name={family} {POINTS}\n")
        for label, fonts, shown in (("no font list", None, True), ("a list with it", ["Twemoji Mozilla", family], True),
                                    ("a list without it", ["Twemoji Mozilla"], False)):
            got = await read(binary, home, family, fonts)
            print(f"  {label}: {got}")
            want = [f"{family} {PIXELS}"] if shown else ["Sans 13.3333px"]
            if got["fonts"] != want:
                failures.append(f"{label}: the system-font keywords read {got['fonts']}, want {want}")
            if got["button"] != (family if shown else "Sans"):
                failures.append(f"{label}: a button's font reads {got['button']}")
            if got["systemUi"] != (got["named"] if shown else got["sans"]):
                failures.append(f"{label}: system-ui is {got['systemUi']} px wide, {family} {got['named']}, sans-serif {got['sans']}")
            if (got["named"] != got["hidden"]) != shown:
                failures.append(f"{label}: a page that names {family} {'does not get' if shown else 'gets'} it")

    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: a Linux identity's desktop font is the host's, or GTK's own where the font list hides it")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
