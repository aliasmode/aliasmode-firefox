r"""
What a page is told about names of files, addresses and an empty program follows
its identity's OS, on every host.

Four answers are compiled for one system in Firefox, so a page read the real one
under another identity:

- the private file system refuses a name with a backslash on Windows only;
- "file:///c:" is a drive on Windows and gets a slash;
- smb: and sftp: have a host, in small letters, on Linux only;
- on macOS every WebGL program is valid, also one that was never linked.

    python browser/tests/playwright/patches/identity-names-and-addresses.py
"""

import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

READ = """async () => {
  const folder = await navigator.storage.getDirectory();
  const allowed = await folder.getFileHandle('a\\\\b', {create: true}).then(() => true, e => e.name);
  const gl = document.createElement('canvas').getContext('webgl');
  const program = gl && gl.createProgram();
  gl && gl.validateProgram(program);
  return {
    backslash: allowed,
    drive: new URL('file:///c:').href,
    share: new URL('smb://ExAmple/a').host,
    valid: gl && gl.getProgramParameter(program, gl.VALIDATE_STATUS),
  };
}"""

# Stock Firefox 163 on each system.
STOCK = {
    "windows": {"backslash": "TypeError", "drive": "file:///c:/", "share": "ExAmple", "valid": False},
    "macos": {"backslash": True, "drive": "file:///c:", "share": "ExAmple", "valid": True},
    "linux": {"backslash": True, "drive": "file:///c:", "share": "example", "valid": False},
}


class Page(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<!doctype html>")

    def log_message(self, *_args) -> None:
        pass


def main() -> int:
    from camoufox.sync_api import Camoufox

    server = HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = []
    for name, stock in STOCK.items():
        with Camoufox(**launch_kwargs(os=name, canvas_noise=False, i_know_what_im_doing=True)) as browser:
            page = browser.new_page()
            page.goto(f"http://localhost:{server.server_port}/")
            seen = page.evaluate(READ)
        expected = {key: value for key, value in stock.items() if key != "valid" or seen["valid"] is not None}
        got = {key: seen[key] for key in expected}
        print(f"{'ok  ' if got == expected else 'FAIL'} {name}: {seen}")
        if got != expected:
            failures.append(name)
    server.shutdown()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
