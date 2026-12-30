"""
Emoji of a macOS identity measure and look as on a Mac.

Core Text draws the pictures of Apple Color Emoji larger than the font up to 24 px,
puts them on whole pixels and gives them widths of their own. The numbers here are
those of stock Firefox 163 on macOS 15 (zzz-identity-mac-emoji.patch). Firefox
on Windows draws no fonts of bitmaps itself, and an identity of macOS there had no
emoji. The font of this guard is built as Apple's and has its name: a striped picture
in five sizes, of which a Mac makes the others smaller, and a digit without a picture.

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
# Font size: the width of an emoji, the side of its picture, how far that reaches below the line, where it begins when
# the text is drawn at 20.25, and a sum of its pixels.
STOCK = {8: (11, 10, 2, 20, "c2def22d"), 12: (16, 15, 3, 21, "1cd03857"), 16: (21, 20, 4, 21, "5d4d152e"),
         20: (23, 22, 3, 21, "ec333ce4"), 24: (25, 24, 3, 21, "5f666a82"), 28: (28, 28, 3, 20, "fb4b99a0"),
         32: (32, 32, 4, 20, "239eab2d"), 64: (64, 64, 8, 20, "4d13790e")}
# The middle of a digit drawn at 20, 80, and how many pixels its ink fills.
DIGIT = {8: (24.19, 78.97, 16.1), 12: (26.35, 78.45, 36.2), 16: (28.40, 77.93, 64.4), 20: (30.38, 75.91, 100.7),
         24: (32.23, 73.89, 145.0), 28: (34.01, 72.88, 197.3), 32: (36.01, 71.86, 257.8), 64: (51.97, 63.72, 1031.0)}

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
    return [l, t, r, b, most];
  };
  const sum = ([l, t, r, b]) => r < 0 ? "" : x.getImageData(l, t, r - l + 1, b - t + 1).data
    .reduce((h, value) => Math.imul(h ^ value, 16777619) >>> 0, 2166136261).toString(16);
  // The middle of what is drawn, and how many pixels it fills.
  const middle = (draw) => {
    x.clearRect(0, 0, 120, 120); draw();
    const d = x.getImageData(0, 0, 120, 120).data; let all = 0, across = 0, down = 0;
    for (let i = 0; i < 14400; i++) {
      const a = d[i * 4 + 3]; all += a; across += a * (i % 120 + 0.5); down += a * ((i / 120 | 0) + 0.5); }
    return all ? [across / all, down / all, all / 255] : [0, 0, 0];
  };
  for (const s of SIZES) {
    x.font = `${s}px "Apple Color Emoji"`; const m = x.measureText(face);
    out[s] = {width: m.width, box: [m.actualBoundingBoxLeft, m.actualBoundingBoxRight, m.actualBoundingBoxAscent,
      m.actualBoundingBoxDescent], space: x.measureText(" ").width, digitWidth: x.measureText("0").width,
      noBreakSpace: x.measureText("\\u00a0").width, missing: x.measureText("\\u{1FAFF}").width};
    for (const [name, left, line] of [["ink", 20, 80], ["between", 20.25, 80.5]]) {
      const at = ink(() => x.fillText(face, left, line)); out[s][name] = [...at, sum(at)]; }
    out[s].digit = middle(() => x.fillText("0", 20, 80));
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
    if sys.platform == "darwin":
        print("SKIP: a Mac names and draws its fonts itself")
        return 0
    from camoufox.sync_api import Camoufox

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    options, failures = font_folder(FONTS), []
    with Camoufox(**launch_kwargs(os="macos", canvas_noise=False, i_know_what_im_doing=True, **options)) as browser:
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        seen = json.loads(page.evaluate("() => document.getElementById('log').textContent"))
    for size, (width, side, depth, left, pixels) in STOCK.items():
        got = seen[str(size)]
        print(f"  {size:3} px {got}")
        extra = 0.25 + 0.75 * size / 48 if size < 48 else size / 48  # of simulated bold: gfxFont::GetSyntheticBoldOffset
        want = {"width": width, "digitWidth": width, "space": size, "noBreakSpace": width,
                "missing": max(17, 733 / 800 * size), "bold": [width + extra, size + extra + 1],
                "box": [1, size + 1, size, math.ceil(size * 0.3125)]}
        failures += [f"{size} px: {k} {got[k]}, macOS has {v}" for k, v in want.items()
                     if not all(abs(a - b) < 0.02 for a, b in zip(*[x if isinstance(x, list) else [x] for x in (got[k], v)]))]
        for name, x, y in (("ink", 20, 80), ("between", left, 81)):
            ink = [x, y + depth - side, x + side - 1, y + depth - 1, 255, pixels]
            if got[name] != ink:
                failures.append(f"{size} px: the picture is {got[name]}, macOS has {ink}")
        *place, ink = DIGIT[size]
        if max(abs(a - b) for a, b in zip(got["digit"], place)) > 0.05 or abs(got["digit"][2] / ink - 1) > 0.01:
            failures.append(f"{size} px: the digit is at and fills {got['digit']}, on macOS {DIGIT[size]}")
    for name, ink in (("bold", [20, 52, 52, 83, 255]), ("half", [20, 52, 51, 83, 128]), ("stroke", [999, 999, -1, -1, 0])):
        print(f"  {name} {seen[name]}")
        if max(abs(a - b) for a, b in zip(seen[name], ink)) > 1 or seen[name][:4] != ink[:4]:
            failures.append(f"{name}: {seen[name]}, macOS has {ink}")
    if seen["page"] != [21, 21]:
        failures.append(f"in the page an emoji of 16 px is {seen['page']}, macOS has [21, 21]")
    if any(abs(a - b) > 0.02 for a, b in zip(seen["fields"], (400, 411.333))):
        failures.append(f"a text field of 20 px is {seen['fields']} wide, on macOS 400, and 411.333 in bold")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS emoji of a macOS identity measure and look as on a Mac")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
