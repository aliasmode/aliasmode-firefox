"""
A page is printed on its paper, not on the claimed screen.

A print job asks the printer for the size of its sheet by the function that
also tells the size of the screen, which answers with the claimed screen. A page of
an identity with a 1920x1080 screen was printed on sheets of 1440x810 points
(screen-spoofing.patch, nsDeviceContext::GetDeviceSurfaceDimensions).

The control is the same browser without an identity.

    python browser/tests/playwright/patches/print-page-size.py
"""

import base64
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import Marionette, free_port, marionette_args, marionette_env, resolve_binary  # noqa: E402

CLAIM = {"screen.width": 1920, "screen.height": 1080, "screen.availLeft": 0, "screen.availTop": 0,
         "screen.availWidth": 1920, "screen.availHeight": 1080}


def sheets(binary, config):
    """The MediaBox of every sheet of a printed page."""
    port = free_port()
    env = {**marionette_env(), "CAMOU_PREFS_1": json.dumps({"marionette.port": port}), **config}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        browser = subprocess.Popen([str(binary), "--headless", "--no-remote", "--profile", profile, *marionette_args()],
                                   env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            driver = Marionette(port)
            driver.call("Marionette:SetContext", {"value": "content"})
            driver.call("WebDriver:Navigate", {"url": "data:text/html," + "word " * 3000})
            pdf = base64.b64decode(driver.call("WebDriver:Print", {})["value"])
            driver.close()
        finally:
            browser.kill()
            browser.wait()
    return [box.decode() for box in re.findall(rb"/MediaBox\s*\[([^\]]*)\]", pdf)]


def main() -> int:
    binary = resolve_binary()
    paper = sheets(binary, {})
    claimed = sheets(binary, {"CAMOU_CONFIG_1": json.dumps(CLAIM)})
    print(f"  without an identity {paper}\n  with one            {claimed}")
    if not paper:
        print("FAIL: the control printed nothing")
        return 1
    if claimed != paper:
        print("FAIL: an identity's page is not printed on the paper")
        return 1
    print("PASS: an identity's page is printed on the paper")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
