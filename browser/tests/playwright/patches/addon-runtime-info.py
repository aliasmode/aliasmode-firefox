"""
Verify an add-on is told what a page is told, and gets the popup it asks for
(addon-runtime-info.patch, CamoufoxWindow.sys.mjs).

browser.runtime.getBrowserInfo() and getPlatformInfo() need no permission. They
answered "AliasMode", "163.0b7-beta.43", this build's own ID, and the system of
the computer beside a navigator.platform of another one. A popup window of an
add-on, as a wallet opens it to ask for a signature, got the identity's size.

    browser   Firefox, Mozilla, the plain version, and the build ID of that release
    platform  the system of navigator.platform, and the processor of general.cpu_identity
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
from helpers import Marionette, free_port, launch_kwargs, marionette_args, marionette_env  # noqa: E402

POPUP = {"width": 360, "height": 600}
MANIFEST = {
    "manifest_version": 2, "name": "guard", "version": "1",
    "browser_specific_settings": {"gecko": {"id": "guard@aliasmode.test"}},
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
           platform: await browser.runtime.getPlatformInfo(), popup: { width, height } };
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


def seen_as(os_name: str, cpu: int, url: str, addon: Path) -> dict:
    from camoufox.sync_api import Camoufox

    port = free_port()
    with Camoufox(**launch_kwargs(
        os=os_name, i_know_what_im_doing=True, args=marionette_args(), env=marionette_env(),
        firefox_user_prefs={"marionette.port": port, "general.cpu_identity": cpu},
    )) as browser:
        page = browser.new_page()
        session = Marionette(port)
        try:
            session.call("Addon:Install", {"path": str(addon), "temporary": True})
        finally:
            session.close()
        page.goto(url)
        page.wait_for_function("document.title", timeout=30000)
        return json.loads(page.title())


def main() -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    addon = Path(tempfile.mkdtemp()) / "guard.xpi"
    write_addon(addon)
    version = pgo.upstream_version()
    expected = {"name": "Firefox", "vendor": "Mozilla", "version": version.split("b")[0],
                "buildID": pgo.load_pin(version)["buildid"]}
    failures = []
    for os_name, (cpu, platform) in IDENTITIES.items():
        seen = seen_as(os_name, cpu, f"http://127.0.0.1:{server.server_address[1]}/", addon)
        print(f"{os_name}: {seen}")
        for what, want in (("browser", expected), ("platform", platform), ("popup", POPUP)):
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
