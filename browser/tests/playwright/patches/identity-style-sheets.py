"""
Firefox's own style sheets give a page the rules of the OS it is told.

html.css has font-variant-east-asian: ruby for ruby text on every OS but
Windows, and forms.css a thin scrollbar for a list on macOS. Stock Firefox 163
on Windows 11, macOS 15 and Linux has the values below
(zzz-identity-style-sheets.patch). Two identities can share a process, and its
cache of style sheets, so each also reads them in a second page.

    python browser/tests/playwright/patches/identity-style-sheets.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

STOCK = {"windows": ["normal", "auto"], "macos": ["ruby", "thin"], "linux": ["ruby", "auto"]}
PAGE = "<ruby>a<rt>b</rt></ruby><select multiple><option>a</select>"
READ = """() => [getComputedStyle(document.querySelector('rt')).fontVariantEastAsian,
               getComputedStyle(document.querySelector('select')).scrollbarWidth]"""


def main() -> int:
    from camoufox.sync_api import Camoufox

    failures = []
    for os_name, stock in STOCK.items():
        with Camoufox(**launch_kwargs(headless=True, os=os_name, i_know_what_im_doing=True)) as browser:
            for _ in range(2):
                page = browser.new_page()
                page.set_content(PAGE)
                got = page.evaluate(READ)
                print(f"  {os_name:8} {got}")
                if got != stock:
                    failures.append(f"{os_name}: {got}, stock has {stock}")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS the style sheets are those of the claimed OS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
