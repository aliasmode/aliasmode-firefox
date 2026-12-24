"""
Emoji of a macOS identity measure and look as on a Mac.

Core Text draws the pictures of Apple Color Emoji larger than the font up to 24 px
and gives them widths of their own in whole pixels. The numbers here are those of
stock Firefox 159.0.1 on macOS 15 (zzz-identity-mac-emoji.patch). Firefox on
Windows draws no fonts of bitmaps itself, and an identity of macOS there had no
emoji. The font of this guard has one picture, a red square, under Apple's name.

    python browser/tests/playwright/patches/mac-emoji.py
"""

import http.server
import json
import math
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import font_folder, launch_kwargs  # noqa: E402

FONTS = Path(__file__).resolve().parent / "assets" / "picture-emoji"
# Font size: the width of an emoji, the side of its picture, how far that reaches below the line.
STOCK = {8: (11, 10, 2), 12: (16, 15, 3), 16: (21, 20, 4), 20: (23, 22, 3.5), 24: (25, 24, 3), 28: (28, 28, 3.5),
         32: (32, 32, 4), 64: (64, 64, 8)}

PAGE = """<!doctype html><title>EMOJI</title><body><p id="log"></p><span id="line" style="font:16px 'Apple Color Emoji'">&#x1F600;</span><script>
  const c = document.createElement("canvas"); c.width = c.height = 120;
  const x = c.getContext("2d", {willReadFrequently: true}), out = {}, face = "\\u{1F600}";
  for (const s of SIZES) {
    x.clearRect(0, 0, 120, 120); x.font = `${s}px "Apple Color Emoji"`;
    const m = x.measureText(face); x.fillText(face, 20, 80);
    const d = x.getImageData(0, 0, 120, 120).data; let l = 999, t = 999, r = -1, b = -1;
    for (let i = 0; i < 14400; i++) if (d[i * 4 + 3] > 127) {
      l = Math.min(l, i % 120); r = Math.max(r, i % 120); t = Math.min(t, i / 120 | 0); b = Math.max(b, i / 120 | 0); }
    out[s] = {width: m.width, box: [m.actualBoundingBoxLeft, m.actualBoundingBoxRight, m.actualBoundingBoxAscent,
      m.actualBoundingBoxDescent], ink: [l, t, r, b], space: x.measureText(" ").width, colour: [...d.slice(36096, 36100)]};
  }
  const box = line.getBoundingClientRect(); out.page = [box.width, box.height];
  log.textContent = JSON.stringify(out);
</script>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE.replace("SIZES", str(list(STOCK))).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def main() -> int:
    from camoufox.sync_api import Camoufox

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    options, failures = font_folder(FONTS), []
    with Camoufox(**launch_kwargs(os="macos", canvas_noise=False, i_know_what_im_doing=True, **options)) as browser:
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        seen = json.loads(page.evaluate("() => document.getElementById('log').textContent"))
    for size, (width, side, depth) in STOCK.items():
        got = seen[str(size)]
        print(f"  {size:3} px {got}")
        want = {"width": width, "box": [1, size + 1, size, math.ceil(size * 0.3125)], "space": size}
        failures += [f"{size} px: {k} {got[k]}, macOS has {v}" for k, v in want.items()
                     if not all(abs(a - b) < 0.02 for a, b in zip(*[x if isinstance(x, list) else [x] for x in (got[k], v)]))]
        ink = [20, 80 + depth - side, 20 + side - 1, 80 + depth - 1]
        if max(abs(a - b) for a, b in zip(got["ink"], ink)) > 0.5:
            failures.append(f"{size} px: the picture is at {got['ink']}, macOS has it at {ink}")
    if seen["32"]["colour"] != [255, 0, 0, 255]:
        failures.append(f"the picture has the colour {seen['32']['colour']}, not red")
    if seen["page"] != [21, 21]:
        failures.append(f"in the page an emoji of 16 px is {seen['page']}, macOS has [21, 21]")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS emoji of a macOS identity measure and look as on a Mac")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
