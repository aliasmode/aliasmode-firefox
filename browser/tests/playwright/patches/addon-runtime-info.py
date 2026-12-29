"""
Verify an add-on is told what a page is told, and gets the popup it asks for
(addon-runtime-info.patch, CamoufoxWindow.sys.mjs).

browser.runtime.getBrowserInfo() and getPlatformInfo() need no permission. They
answered "AliasMode", "163.0b7-beta.43", this build's own ID, and the system of
the computer beside a navigator.platform of another one. A popup window of an
add-on, as a wallet opens it to ask for a signature, got the identity's size.
management.getSelf() called an add-on in the profile's extensions folder, where
AliasMode puts it, "sideload".

    browser   Firefox, Mozilla, the plain version, and the build ID of that release
    platform  the system of navigator.platform, and the processor of general.cpu_identity
    install   "normal", as from addons.mozilla.org
    popup     the size it was opened with, once the startup hold is over

    python browser/tests/playwright/patches/addon-runtime-info.py
"""

import http.server
import json
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "scripts"))
import pgo  # noqa: E402
from helpers import launch_kwargs  # noqa: E402

ADDON_ID = "guard@aliasmode.test"
POPUP = {"width": 360, "height": 600}
MANIFEST = {
    "manifest_version": 2, "name": "guard", "version": "1",
    "browser_specific_settings": {"gecko": {"id": ADDON_ID}},
    "background": {"scripts": ["background.js"]},
    "content_scripts": [{"matches": ["http://127.0.0.1/*"], "js": ["content.js"]}],
}
BACKGROUND = """
browser.runtime.onMessage.addListener(async () => {
  const { id } = await browser.windows.create({ type: "popup", ...%s });
  await new Promise(resolve => setTimeout(resolve, 1500));
  const { width, height } = await browser.windows.get(id);
  await browser.windows.remove(id);
  return { browser: await browser.runtime.getBrowserInfo(),
           platform: await browser.runtime.getPlatformInfo(),
           install: (await browser.management.getSelf()).installType, popup: { width, height } };
});
""" % json.dumps(POPUP)
CONTENT = "browser.runtime.sendMessage('').then(seen => { document.title = JSON.stringify(seen); });"
# navigator.platform's system, a processor for general.cpu_identity, and the answer.
IDENTITIES = {
    "windows": (1, {"os": "win", "arch": "x86-64"}),
    "macos": (3, {"os": "mac", "arch": "arm64"}),
    "linux": (2, {"os": "linux", "arch": "x86-64"}),
}


def write_addon(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as xpi:
        xpi.writestr("manifest.json", json.dumps(MANIFEST))
        xpi.writestr("background.js", BACKGROUND)
        xpi.writestr("content.js", CONTENT)


class Quiet(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<!doctype html><title></title>")

    def log_message(self, *a):
        pass


def seen_as(os_name: str, cpu: int, url: str) -> dict:
    from camoufox.sync_api import Camoufox

    with tempfile.TemporaryDirectory() as profile:
        extensions = Path(profile) / "extensions"
        extensions.mkdir()
        write_addon(extensions / f"{ADDON_ID}.xpi")
        with Camoufox(**launch_kwargs(
            os=os_name, i_know_what_im_doing=True, persistent_context=True, user_data_dir=profile,
            firefox_user_prefs={"general.cpu_identity": cpu, "xpinstall.signatures.required": False},
        )) as context:
            page = context.new_page()
            page.goto(url)
            page.wait_for_function("document.title", timeout=30000)
            return json.loads(page.title())


def main() -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    version = pgo.upstream_version()
    expected = {"name": "Firefox", "vendor": "Mozilla", "version": version.split("b")[0],
                "buildID": pgo.load_pin(version)["buildid"]}
    failures = []
    for os_name, (cpu, platform) in IDENTITIES.items():
        seen = seen_as(os_name, cpu, f"http://127.0.0.1:{server.server_address[1]}/")
        print(f"{os_name}: {seen}")
        for what, want in (("browser", expected), ("platform", platform), ("install", "normal"), ("popup", POPUP)):
            if seen[what] != want:
                failures.append(f"{what}: {os_name}: {seen[what]}, not {want}")
    for line in failures:
        print("FAIL:", line)
    if failures:
        return 1
    print("PASS: an add-on is told Firefox and the identity's system, and gets its popup.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
