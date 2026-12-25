"""
Emoji of a macOS identity measure and look as on a Mac.

Core Text draws the pictures of Apple Color Emoji larger than the font up to 24 px,
puts them on whole pixels and gives them widths of their own. The numbers here are
those of stock Firefox 159.0.1 on macOS 15 (zzz-identity-mac-emoji.patch). Firefox
on Windows draws no fonts of bitmaps itself, and an identity of macOS there had no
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
# Font size: the width of an emoji, the side of its picture, how far that reaches below the line, and where it
# begins when the text is drawn at 20.25.
STOCK = {8: (11, 10, 2, 20), 12: (16, 15, 3, 21), 16: (21, 20, 4, 21), 20: (23, 22, 3, 21), 24: (25, 24, 3, 21),
         28: (28, 28, 3, 20), 32: (32, 32, 4, 20), 64: (64, 64, 8, 20)}

PAGE = """<!doctype html><title>EMOJI</title><style>input {padding: 0; border: 0}</style><body><p id="log"></p><span id="line" style="font:16px 'Apple Color Emoji'">&#x1F600;</span>
  <p><input style="font:20px 'Apple Color Emoji'"><input style="font:bold 20px 'Apple Color Emoji'"></p><script>
  const c = document.createElement("canvas"); c.width = c.height = 120;
  const x = c.getContext("2d", {willReadFrequently: true}), out = {}, face = "\\u{1F600}";
  const ink = (draw) => {
    x.clearRect(0, 0, 120, 120); draw();
    const d = x.getImageData(0, 0, 120, 120).data; let l = 999, t = 999, r = -1, b = -1, most = 0;
    for (let i = 0; i < 14400; i++) if (d[i * 4 + 3] > 63) {
      l = Math.min(l, i % 120); r = Math.max(r, i % 120); t = Math.min(t, i / 120 | 0); b = Math.max(b, i / 120 | 0);
      most = Math.max(most, d[i * 4 + 3]); }
    return [l, t, r, b, most, d[36096]];
  };
  for (const s of SIZES) {
    x.font = `${s}px "Apple Color Emoji"`; const m = x.measureText(face);
    out[s] = {width: m.width, box: [m.actualBoundingBoxLeft, m.actualBoundingBoxRight, m.actualBoundingBoxAscent,
      m.actualBoundingBoxDescent], space: x.measureText(" ").width, ink: ink(() => x.fillText(face, 20, 80)),
      between: ink(() => x.fillText(face, 20.25, 80.5))};
    x.font = `bold ${s}px "Apple Color Emoji"`; const b = x.measureText(face); out[s].bold = [b.width, b.actualBoundingBoxRight];
  }
  x.font = '32px "Apple Color Emoji"'; out.stroke = ink(() => x.strokeText(face, 20, 80));
  x.globalAlpha = 0.5; out.half = ink(() => x.fillText(face, 20, 80)); x.globalAlpha = 1;
  x.font = 'bold 32px "Apple Color Emoji"'; out.bold = ink(() => x.fillText(face, 20, 80));
  const box = line.getBoundingClientRect(); out.page = [box.width, box.height];
  out.fields = [...document.querySelectorAll("input")].map((field) => field.getBoundingClientRect().width);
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
    for size, (width, side, depth, left) in STOCK.items():
        got = seen[str(size)]
        print(f"  {size:3} px {got}")
        extra = 0.25 + 0.75 * size / 48 if size < 48 else size / 48  # of simulated bold: gfxFont::GetSyntheticBoldOffset
        want = {"width": width, "box": [1, size + 1, size, math.ceil(size * 0.3125)], "space": size,
                "bold": [width + extra, size + extra + 1]}
        failures += [f"{size} px: {k} {got[k]}, macOS has {v}" for k, v in want.items()
                     if not all(abs(a - b) < 0.02 for a, b in zip(*[x if isinstance(x, list) else [x] for x in (got[k], v)]))]
        for name, x, y in (("ink", 20, 80), ("between", left, 81)):
            ink = [x, y + depth - side, x + side - 1, y + depth - 1, 255, 255]
            if got[name] != ink:
                failures.append(f"{size} px: the picture is at {got[name]}, macOS has it at {ink}")
    for name, ink in (("bold", [20, 52, 52, 83, 255, 255]), ("half", [20, 52, 51, 83, 128, 255]), ("stroke", [999, 999, -1, -1, 0, 0])):
        print(f"  {name} {seen[name]}")
        if max(abs(a - b) for a, b in zip(seen[name], ink)) > 1 or seen[name][:4] != ink[:4]:
            failures.append(f"{name}: {seen[name]}, macOS has {ink}")
    if seen["page"] != [21, 21]:
        failures.append(f"in the page an emoji of 16 px is {seen['page']}, macOS has [21, 21]")
    if any(abs(a - b) > 0.02 for a, b in zip(seen["fields"], (400.333, 411.333))):
        failures.append(f"a text field of 20 px is {seen['fields']} wide, on macOS 400.333, and 411.333 in bold")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS emoji of a macOS identity measure and look as on a Mac")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
