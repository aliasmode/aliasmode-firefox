"""
Letters of a macOS identity have the ink and the heights that a Mac gives them.

Core Graphics fills a letter a little outside its outline, squares the empty part of
each pixel, and moves the tops of "o" and "X" of small text to whole pixels
(zzz-identity-text-macos.patch). It turns a part of a letter that runs the wrong way,
or an accent would become thinner. A page chooses thin letters by the style
-moz-osx-font-smoothing. The numbers here are those of stock Firefox 163.0b7 on
macOS 15. Letters of a broken web font must not take the memory or stop the page:
a box with a line of no width far above and below it, a mark far away, letters made
of others twice as large, and one of 32,000 lines.

    python browser/tests/playwright/patches/mac-letters.py
"""

import http.server
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

FONTS = Path(__file__).resolve().parent / "assets" / "letters"
WAYS = ("filled", "thin", "outlined", "turned", "white")
# How many pixels the ink of a word fills, for each of WAYS.
INK = {
    "13px": (252.45, 223.27, 295.11, 253.01, 315.92),
    "16px": (384.87, 338.88, 328.84, 385.36, 461.46),
    "24px": (871.31, 760.71, 482.84, 873.35, 990.47),
    "40px": (2445.74, 2123.57, 800.92, 2448.98, 2642.64),
    "italic 24px": (878.10, 760.71, 483.23, 878.23, 998.58),
    "bold 24px": (1037.02, 927.41, 761.01, 1041.18, 1141.30),
}
# The same at 16 px for letters of cubic curves whose parts run the wrong way: a ring with a dot, a sign above a letter, two
# boxes over each other as crossing parts and as one in the other, a line that is no box, three rings, and a sign above 1024
# steps, the most that a Mac turns, and above 1025.
TURNED = {"A": 70.50, "B": 85.89, "C": 106.34, "D": 67.19, "F": 144.50, "H": 48.85, "I": 81.76, "M": 98.51, "N": 96.32}
# How high the "o" and the "X" of a font are at 7 to 18 px, two bars named as these letters. In "Bars" they are 0.45 and 0.65
# of the size. In "Capitals" the "o" is higher than the "X", as in fonts of capitals; at 650 it is lower, and the "X" ends
# between two whole units. In "Thousand", of 1000 units, the last digit of the height decides at 9 and 17 px.
HEIGHTS = {
    "Bars, filled": (3.01, 4.59, 4, 5.26, 4.01, 6, 5, 7, 5, 7.01, 6, 7.95, 6, 8.56, 7.01, 10, 7, 10, 7, 10.02, 8, 11.22, 8.02, 11.91),
    "Bars, thin": (3, 4.55, 4, 5.2, 4, 6, 5, 7, 5, 7, 6, 7.8, 6, 9, 7, 10, 7, 10, 7, 10, 8, 12, 8, 12),
    "Capitals, filled": (4.35, 4.29, 5, 4.95, 5.6, 5.91, 6.23, 6.14, 6.89, 6.89, 7.47, 7.36, 8.12, 7.87, 8.74, 8.85, 9.36, 9.22, 10.01, 9.84, 10.6, 10.82, 11.24, 11.07),
    "Capitals, thin": (4.3, 4.23, 5, 4.92, 6, 5.91, 6.14, 6.04, 7, 6.89, 7.37, 7.25, 8, 7.87, 9, 8.86, 9.21, 9.07, 10, 9.84, 11, 10.82, 11, 10.83),
    "Thousand, filled": (4.45, 4.38, 5.12, 5.04, 5.75, 5.91, 6.38, 6.29, 7.05, 6.89, 7.67, 7.87, 8.31, 8.18, 9, 8.85, 9.59, 9.84, 10.24, 10.09, 10.91, 10.82, 11.51, 11.33),
    "Thousand, thin": (4.41, 4.34, 5.04, 4.96, 5.67, 5.91, 6.3, 6.2, 7, 6.89, 8, 7.87, 8.19, 8.06, 9, 8.86, 10, 9.84, 10.08, 9.92, 11, 10.83, 11.34, 11.16),
    "650 Capitals, filled": (3.95, 4.28, 4.03, 4.95, 5, 5.5, 5.04, 6.14, 6, 6.87, 7, 7.64, 7, 8, 7.89, 8.58, 8, 9.21, 8.89, 9.84, 9, 10.43, 9.91, 11.07),
    "650 Capitals, thin": (4, 4.23, 4, 4.84, 5, 5.44, 5, 6, 6, 7, 7, 8, 7, 7.85, 8, 8.45, 8, 9.06, 9, 9.67, 9, 10.27, 10, 10.87),
}
BROKEN = "UNabcdefghijklmnxyzF"

PAGE = """<!doctype html><meta charset="utf-8"><title>LETTERS</title><style>
  @font-face {font-family: Letters; src: url(letters.ttf)} @font-face {font-family: Bars; src: url(bars.ttf)}
  @font-face {font-family: Limits; src: url(limits.ttf)} @font-face {font-family: Turned; src: url(turned.otf)}
  @font-face {font-family: Capitals; src: url(capitals.ttf); font-weight: 400 900}
  @font-face {font-family: Thousand; src: url(thousand.ttf)}
</style><body><p id="log"></p><script>
  const draw = (font, how, opaque, text, column) => {
    const canvas = document.body.appendChild(document.createElement("canvas")); canvas.width = 300; canvas.height = 150;
    canvas.style.setProperty("-moz-osx-font-smoothing", how === "thin" ? "grayscale" : "auto");
    const x = canvas.getContext("2d", {alpha: !opaque, willReadFrequently: true});
    if (opaque) { x.fillStyle = "#fff"; x.fillRect(0, 0, 300, 150); }
    x.fillStyle = how === "white" ? "#fff" : "#000"; x.font = font; x.translate(column === undefined ? 10 : 0, 60);
    if (how === "turned") { x.translate(0, 30); x.rotate(-0.2); }
    how === "outlined" ? x.strokeText(text, 0, 0) : x.fillText(text, 0, 0);
    const {data} = x.getImageData(column || 0, 0, column === undefined ? 300 : 1, 150); canvas.remove();
    return data.reduce((sum, value, i) => sum + (i % 4 !== 3 ? 0 : opaque ? 255 - data[i - 1] : value), 0) / 255;
  };
  const ink = (font, how, opaque) => draw(`${font} Letters`, how, opaque, "Hagjx01&\\u00c5");
  const heights = (row) => {
    const [font, how] = row.split(", "), [name, weight = 400] = font.split(" ").reverse();
    return [7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18].flatMap((size) =>
      [..."oX"].map((letter) => draw(`${weight} ${size}px ${name}`, how, false, letter, Math.round(0.28 * size))));
  };
  Promise.all(["Letters", "Bars", "Limits", "Turned", "Capitals", "Thousand"].map((name) => document.fonts.load(`16px ${name}`, name === "Limits" ? "F" : "o"))).then(() => {
    const broken = [16, 48].map((size) => ["filled", "thin"].map((how) => [..."BROKEN"].map((letter) => draw(`${size}px Limits`, how, false, letter)).at(-1)));
    log.textContent = JSON.stringify({broken, ink: FONT_LIST.map((font) => WAY_LIST.map((how) => ink(font, how, false))),
      turned: [..."TURNED"].map((letter) => draw("16px Turned", "filled", false, letter)),
      opaque: ["filled", "thin"].map((how) => ink("16px", how, true)), heights: ROW_LIST.map(heights)});
  });
</script>""".replace("FONT_LIST", json.dumps(list(INK))).replace("WAY_LIST", json.dumps(WAYS)).replace("ROW_LIST", json.dumps(list(HEIGHTS))).replace("BROKEN", BROKEN).replace("TURNED", "".join(TURNED))


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        font = FONTS / self.path[1:]
        body = font.read_bytes() if font.is_file() else PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "font/sfnt" if font.is_file() else "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def main() -> int:
    from camoufox.sync_api import Camoufox

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = []
    prefs = {"layout.css.osx-font-smoothing.enabled": True}  # on in Firefox for macOS only
    with Camoufox(**launch_kwargs(os="macos", canvas_noise=False, i_know_what_im_doing=True, firefox_user_prefs=prefs)) as browser:
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        seen = json.loads(page.locator("#log:not(:empty)").text_content())
    print(json.dumps(seen))
    for (font, stock), got in zip(INK.items(), seen["ink"]):
        failures += [f"{font}, {how}: the ink fills {a:.2f} pixels, on a Mac {b}"
                     for how, a, b in zip(WAYS, got, stock) if abs(a / b - 1) > 0.005]
    for how, a, b in zip(("filled", "thin"), seen["opaque"], INK["16px"]):
        if abs(a / b - 1) > 0.005:
            failures.append(f"16px, {how} on an opaque canvas: the ink fills {a:.2f} pixels, on a Mac {b}")
    failures += [f"{letter}: the ink of its parts fills {got:.2f} pixels, on a Mac {stock}"
                 for (letter, stock), got in zip(TURNED.items(), seen["turned"]) if abs(got - stock) > 0.02]
    for size, inks in zip((16, 48), seen["broken"]):  # the box is 8 by 11 of the 16 units of the size
        failures += [f"{size}px, {how}: the ink of a box fills {ink:.2f} pixels, not {88 * (size / 16) ** 2}"
                     for how, ink in zip(("filled", "thin"), inks) if not 0.99 < ink / (88 * (size / 16) ** 2) < 1.15]
    for (row, stock), got in zip(HEIGHTS.items(), seen["heights"]):
        failures += [f"{7 + i // 2}px {row}: \"{'oX'[i % 2]}\" is {a:.2f} high, on a Mac {b}"
                     for i, (a, b) in enumerate(zip(got, stock)) if abs(a - b) > 0.02]
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS letters of a macOS identity have the ink and the heights that a Mac gives them")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
