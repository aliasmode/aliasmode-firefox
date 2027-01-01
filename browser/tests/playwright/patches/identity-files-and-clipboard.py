r"""
The type of a chosen file and the frame of pasted HTML follow the identity's OS,
on every host.

Both came from the computer: a Windows identity on a Linux host read
application/zip for a ZIP and text/vnd.trolltech.linguist for a .ts file, and
pasted HTML without the frame that Firefox on Windows gives it.

    python browser/tests/playwright/patches/identity-files-and-clipboard.py
"""

import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

FILES = ["a.zip", "a.gz", "a.ts", "a.heic", "a.avi", "a.7z", "a.m4a", "a.png"]
# Stock Firefox 163 on Windows 11, macOS 15 and a Linux desktop.
TYPES = {
    "windows": ["application/x-zip-compressed", "application/x-gzip", "video/vnd.dlna.mpeg-tts", "",
                "video/avi", "application/x-compressed", "audio/mp4", "image/png"],
    "macos": ["application/zip", "application/x-gzip", "", "image/heic",
              "video/x-msvideo", "application/x-7z-compressed", "audio/x-m4a", "image/png"],
    "linux": ["application/zip", "application/gzip", "text/vnd.trolltech.linguist", "image/heic",
              "video/x-msvideo", "application/x-7z-compressed", "audio/mp4", "image/png"],
}
# The command key of this computer, which a page reads as that of the identity.
COMMAND = "Meta" if sys.platform == "darwin" else "Control"
COPIED = 'one <b>two</b>'
PASTED = {
    "windows": f"<html><body>\n<!--StartFragment-->{COPIED}<!--EndFragment-->\n</body>\n</html>",
    "macos": COPIED,
    "linux": COPIED,
}
PAGE = f"""<!doctype html><input type=file multiple>
<div id=from contenteditable>{COPIED}</div><div id=to contenteditable>x</div>
<script>// Kept in the document: the driver's evaluate() is in a world of its own.
const keep = (key, value) => document.documentElement.dataset[key] = value;
addEventListener("paste", e => keep("paste", e.clipboardData.getData("text/html")));
const read = async () => (await (await navigator.clipboard.read())[0].getType("text/html")).text();
</script><button onclick="read().then(t => keep('read', t), e => keep('read', e.name))">read</button>""".encode()


class Page(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *_args) -> None:
        pass


def main() -> int:
    from camoufox.sync_api import Camoufox

    server = HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = []
    with tempfile.TemporaryDirectory() as folder:
        files = [Path(folder) / name for name in FILES]
        for file in files:
            file.write_bytes(b"x")
        for name in TYPES:
            # Its own registry gives a Windows computer the types, as in stock, and
            # stock's headless clipboard gives HTML without the frame.
            if name == "windows" and sys.platform == "win32":
                continue
            with Camoufox(**launch_kwargs(os=name, i_know_what_im_doing=True)) as browser:
                page = browser.new_page()
                page.goto(f"http://localhost:{server.server_port}/")
                page.set_input_files("input", files)
                types = page.evaluate("[...document.querySelector('input').files].map(f => f.type)")
                page.click("#from")
                page.keyboard.press(f"{COMMAND}+a")
                page.keyboard.press(f"{COMMAND}+c")
                page.click("#to")
                page.keyboard.press(f"{COMMAND}+v")
                page.wait_for_function("'paste' in document.documentElement.dataset")
                page.click("button")
                page.wait_for_function("'read' in document.documentElement.dataset")
                kept = page.evaluate("({...document.documentElement.dataset})")
                seen = {"types": types, "paste": kept["paste"], "read": kept["read"]}
            wanted = {"types": TYPES[name], "paste": PASTED[name]}
            ok = all(seen[key] == value for key, value in wanted.items())
            # A read is sanitized: only the frame that this computer or the OS puts there counts.
            ok = ok and ("StartFragment" in seen["read"]) == (name == "windows") and "two" in seen["read"]
            print(f"{'ok  ' if ok else 'FAIL'} {name}: {seen}")
            if not ok:
                failures.append(name)
    server.shutdown()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
