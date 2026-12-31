"""
The edges of letters are those of the OS that a page is told.

A box whose right side covers 1/16 to 15/16 of a pixel tells how a system fills letters.
FreeType gives the area, for black and for white text alike. DirectWrite takes four samples
across a pixel and makes black text lighter and white text stronger
(zzz-identity-text-outlines.patch). The numbers of Windows are those of stock Firefox 163.0b7
on Windows with a gamma of 1.8 and a contrast of 50, the preferences of the browser elsewhere.

Only identities of another OS than the computer's are checked, because the own ones are drawn as
in stock, on Windows with the ClearType settings of the computer. So Linux, where CI runs, checks
the Windows identity; the Linux identity needs a run on a Mac and on Windows.

    python browser/tests/playwright/patches/letter-edges.py
"""

import http.server
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

HOST = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
FONT = Path(__file__).resolve().parent / "assets" / "letters" / "edges.ttf"
# The covers of the boxes from 0/16 to 15/16, in black and in white text.
EDGES = {
    "windows": [[0] * 2 + [54] * 4 + [108] * 4 + [164] * 4 + [255] * 2,
                [0] * 2 + [118] * 4 + [174] * 4 + [217] * 4 + [255] * 2],
    "linux": [[16 * i for i in range(16)]] * 2,
}
# The sum of the covers of a triangle and of a round letter at 40 px on Windows.
INK = [6258, 12209]

PAGE = """<!doctype html><meta charset="utf-8"><title>EDGES</title><style>
  @font-face {font-family: Edges; src: url(edges.ttf)}
</style><body><p id="log"></p><script>
  const draw = (letter, size, color) => {
    const canvas = document.createElement("canvas"); canvas.width = canvas.height = 24;
    const x = canvas.getContext("2d", {willReadFrequently: true});
    x.font = `${size}px Edges`; x.fillStyle = color; x.fillText(letter, 0, 18);
    return (column, row) => x.getImageData(column, row, 1, 1).data[3];
  };
  const pixels = [...Array(24).keys()];
  document.fonts.load("64px Edges").then(() => {
    const colors = ["#000", "#fff"], boxes = [..."CDEFGHIJKLMNOPQR"];
    log.textContent = JSON.stringify({
      right: colors.map((color) => boxes.map((box) => draw(box, 64, color)(4, 16))),
      top: colors.map((color) => boxes.map((box) => draw(box, 64, color)(3, 13))),
      ink: ["A", "B"].map((letter) => { const at = draw(letter, 40, "#000"); return pixels.flatMap((y) => pixels.map((x) => at(x, y))).reduce((a, b) => a + b); }),
    });
  });
</script>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        font = self.path == "/edges.ttf"
        body = FONT.read_bytes() if font else PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "font/ttf" if font else "text/html")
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
    for os, stock in EDGES.items():
        if os == HOST:
            continue
        # The random screen of a profile can have a ratio of 1.25 or 1.5, at which the edges fall between pixels.
        options = {"canvas_noise": False, "config": {"window.devicePixelRatio": 1}}
        with Camoufox(**launch_kwargs(os=os, i_know_what_im_doing=True, **options)) as browser:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            seen = json.loads(page.locator("#log:not(:empty)").text_content())
        print(os, json.dumps(seen))
        # The light hints of FreeType on a real Linux move the tops of letters.
        for side in ("right", "top") if os == "windows" else ("right",):
            failures += [f"{os}, {color} text: the {side} edges cover {got}, not {want}"
                         for color, got, want in zip(("black", "white"), seen[side], stock) if got != want]
        if os == "windows" and seen["ink"] != INK:
            failures.append(f"{os}: the covers of two letters add up to {seen['ink']}, not {INK}")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS the edges of letters are those of every claimed OS but the computer's own")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
