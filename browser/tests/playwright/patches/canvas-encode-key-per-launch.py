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
    pixels of a profile are stable (aliasmode:canvasSeed);
  - another seed encodes other pixels (no cross-profile link).

Every launch has the same identity, as a profile has, and the two seeds
differ in the seed only.

    python tests/patches/canvas-encode-key-per-launch.py
"""

import base64
import copy
import http.server
import json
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
                  i_know_what_im_doing=True)
    if os.environ.get("CAMOUFOX_EXECUTABLE_PATH"):
        kwargs["executable_path"] = os.environ["CAMOUFOX_EXECUTABLE_PATH"]
    return launch_options(**kwargs)


def with_seed(options: dict, seed: int) -> dict:
    """The same identity with another canvas seed."""
    options = copy.deepcopy(options)
    env = options["env"]
    keys = sorted((k for k in env if k.startswith("CAMOU_CONFIG_")), key=lambda k: int(k.rsplit("_", 1)[1]))
    config = json.loads("".join(env.pop(k) for k in keys))
    config["aliasmode:canvasSeed"] = seed
    env["CAMOU_CONFIG_1"] = json.dumps(config)
    return options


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
        first, second = encode(port, options), encode(port, options)
        other = encode(port, with_seed(options, 7654321))
    finally:
        server.shutdown()
    parsed = [chunks(url) for url in (first, second, other)]
    debg = [c.get("deBG") for c in parsed]
    pixels = [c.get("IDAT") for c in parsed]
    print(f"  seed 1234567, launch 1: deBG {debg[0]}")
    print(f"  seed 1234567, launch 2: deBG {debg[1]}")
    print(f"  seed 7654321          : deBG {debg[2]}")
    failures = []
    if not all(debg):
        failures.append("no deBG chunk: EfficientCanvasRandomization is off, unlike stock Firefox")
    if debg[0] == debg[1]:
        failures.append("two launches wrote the same deBG chunk: stock Firefox keys it anew on every launch")
    if pixels[0] != pixels[1]:
        failures.append("the same seed drew other pixels on its second launch")
    if pixels[0] == pixels[2]:
        failures.append("two seeds drew the same pixels: profiles are linkable")
    print()
    if failures:
        for f in failures:
            print(f"FAIL: {f}")
        return 1
    print("PASS: the deBG chunk is new on every launch, the pixels are the seed's.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
