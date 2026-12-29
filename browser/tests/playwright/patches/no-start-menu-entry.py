r"""
Verify a start puts no "AliasMode Private Browsing" into the Start menu of Windows.

Firefox makes that shortcut for every new profile, so that a person can pin
private windows to the taskbar. It opens this program without the launcher:
without a profile, its identity and its proxy. camoufox.cfg turns separate
private windows off (browser.privateWindowSeparation.enabled).

The guard calls Firefox's own function in the chrome context. With the feature
off it returns at once. With the feature on it writes the shortcut and notes
that in a pref; on Linux it fails, because it needs Windows for that.

    python browser/tests/playwright/patches/no-start-menu-entry.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import Marionette, free_port, launch_kwargs, marionette_args, marionette_env  # noqa: E402

MAKE = """
const { StartupOSIntegration } = ChromeUtils.importESModule("moz-src:///browser/components/shell/StartupOSIntegration.sys.mjs");
return StartupOSIntegration.ensurePrivateBrowsingShortcutExists().then(
  () => Services.prefs.getBoolPref("browser.privacySegmentation.createdShortcut", false), String);
"""


def main() -> int:
    from camoufox.sync_api import Camoufox

    port = free_port()
    with Camoufox(**launch_kwargs(args=marionette_args(), env=marionette_env(), i_know_what_im_doing=True,
                                  firefox_user_prefs={"marionette.port": port})) as browser:
        browser.new_page()
        marionette = Marionette(port)
        try:
            made = marionette.js(MAKE)
        finally:
            marionette.close()
    if made is not False:
        print(f"FAIL: a new profile gets a private browsing entry in the Start menu ({made})")
        return 1
    print("PASS: a new profile makes no Start menu entry.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
