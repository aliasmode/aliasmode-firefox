r"""
Math.pow has the last bit of the claimed macOS or Linux.

Math.pow is the C library's, and every system's rounds about one result in a
thousand another way, so a few thousand powers name the system.
javascript.options.pow_library (zzz-identity-pow.patch) computes them as the
claimed system's on a host of another.

STOCK has the SHA-256 of 3,000 powers from the C library of each system. Without
the pref the results are the host's own.

    python browser/tests/playwright/patches/identity-pow.py
"""

import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

# Often enough that every compiler of SpiderMonkey has its turn.
POWERS = """() => {
  const powers = [];
  for (let round = 0; round < 100; round++)
    for (let i = 0; i < 3000; i++) powers[i] = Math.pow((i + 1) * 0.000317 + 0.0001, 7.3);
  return powers;
}"""

STOCK = {
    "linux": "76e7b46ada539c478a4afba9e60d9155763d052917eb8a1e655194642e271ca4",
    "macos": "08fdc9ab0e718319d3f0517c493104089cad73ab7f80d4ee63c0452dc2ceea41",
}
LIBRARY = {"linux": 1, "macos": 2}
HOST = {"linux": "linux", "darwin": "macos"}.get(sys.platform)


def digest(os_name: str, prefs: dict) -> str:
    from camoufox.sync_api import Camoufox

    with Camoufox(**launch_kwargs(os=os_name, firefox_user_prefs=prefs, i_know_what_im_doing=True)) as browser:
        powers = browser.new_page().evaluate(POWERS)
    return hashlib.sha256(struct.pack(f"<{len(powers)}d", *powers)).hexdigest()


def main() -> int:
    failures = []
    for name, library in LIBRARY.items():
        got = digest(name, {"javascript.options.pow_library": library})
        print(f"{'ok  ' if got == STOCK[name] else 'FAIL'} {name}: {got}")
        if got != STOCK[name]:
            failures.append(name)
    # An identity of this system: for another one the launcher sets the pref itself.
    own = digest(HOST or "windows", {})
    right = own == STOCK[HOST] if HOST else own not in STOCK.values()
    print(f"{'ok  ' if right else 'FAIL'} without the pref: {own}")
    return 1 if failures or not right else 0


if __name__ == "__main__":
    sys.exit(main())
