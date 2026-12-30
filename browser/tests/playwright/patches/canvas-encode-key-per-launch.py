r"""
Verify a profile's canvas encodes as stock Firefox's does: new on every launch.

Stock Firefox (EfficientCanvasRandomization, on in normal windows) writes a
deBG chunk into every PNG toDataURL/toBlob encodes: a hash of the pixels keyed
by a browsing session key, a fresh UUID per launch. So stock's toDataURL of one
canvas differs on every launch and between profiles, while the pixels stay the
same (measured on stock 159.0.1 on Linux, Windows and macOS). A profile whose
toDataURL is the same on every launch is one no stock Firefox is, and the chunk
is a value a site can follow across launches. The session key is stock's again:

  - the deBG chunk is there, as in stock Firefox;
  - one profile encodes the same canvas to other bytes on a second launch;
  - with the deBG chunk left out, the two launches encode the same PNG: the
    pixels of a profile are stable (aliasmode:canvasSeed).

Both launches have the same identity, as a profile has.

    python tests/patches/canvas-encode-key-per-launch.py
"""

import base64
import http.server
import os
import struct
import sys
import threading

DRAW = """() => {
  const c = document.createElement('canvas'); c.width = 240; c.height = 60;
  const x = c.getContext('2d');
  x.font = '14px Arial'; x.fillStyle = '#069'; x.fillText('Cwm fjordbank glyphs vext quiz', 2, 30);
  x.beginPath(); x.arc(200, 30, 15, 0, Math.PI * 2); x.strokeStyle = '#a0f'; x.stroke();
  return c.toDataURL();
}"""


def chunks(data_url: str) -> dict:
    png = base64.b64decode(data_url.split(",", 1)[1])
    found, i = {}, 8
    while i < len(png):
        (n,) = struct.unpack(">I", png[i:i + 4])
        found.setdefault(png[i + 4:i + 8].decode("latin-1"), []).append(png[i + 8:i + 8 + n])
        i += 12 + n
    return found


def identity(seed: int) -> dict:
    """Launch options with one identity drawn once, as a profile keeps it."""
    from camoufox.utils import launch_options
    kwargs = dict(headless=True, os="linux", config={"aliasmode:canvasSeed": seed},
                  canvas_noise=False, i_know_what_im_doing=True)
    if os.environ.get("CAMOUFOX_EXECUTABLE_PATH"):
        kwargs["executable_path"] = os.environ["CAMOUFOX_EXECUTABLE_PATH"]
    return launch_options(**kwargs)


def encode(port: int, options: dict) -> str:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.firefox.launch(**options)
        try:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/")
            return page.evaluate(DRAW)
        finally:
            browser.close()


def main() -> int:
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<!doctype html><title>canvas</title>")

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        options = identity(1234567)
        # The first browser on a new Windows fills the system's font cache, and draws a few
        # pixels of its letters unlike every later one, without a seed too.
        if sys.platform == "win32":
            encode(port, options)
        first, second = encode(port, options), encode(port, options)
    finally:
        server.shutdown()
    parsed = [chunks(url) for url in (first, second)]
    debg = [c.get("deBG") for c in parsed]
    pixels = [c.get("IDAT") for c in parsed]
    print(f"  launch 1: deBG {debg[0]}")
    print(f"  launch 2: deBG {debg[1]}")
    failures = []
    if not all(debg):
        failures.append("no deBG chunk: EfficientCanvasRandomization is off, unlike stock Firefox")
    if debg[0] == debg[1]:
        failures.append("two launches wrote the same deBG chunk: stock Firefox keys it anew on every launch")
    if pixels[0] != pixels[1]:
        failures.append("the same seed drew other pixels on its second launch")
    print()
    if failures:
        for f in failures:
            print(f"FAIL: {f}")
        return 1
    print("PASS: the deBG chunk is new on every launch, the pixels are the seed's.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
