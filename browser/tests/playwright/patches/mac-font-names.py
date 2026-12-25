"""
The font pack of macOS says which style and names its fonts have on a Mac.

Core Text has weights, widths and slants of its own for many fonts, and finds a font
in src: local() by other names than Firefox reads in the file. The mac-names.tsv of
the font pack has them by PostScript name (zzz-identity-font-names.patch). The table
of this guard gives its font a heavy weight, so Firefox does not make it bolder, and
two names in place of the file's. Without the table the file counts.

    python browser/tests/playwright/patches/mac-font-names.py
"""

import http.server
import shutil
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import font_folder, launch_kwargs  # noqa: E402

FONT = Path(__file__).resolve().parent / "assets" / "picture-emoji" / "AppleColorEmoji.ttf"
TABLE = "AppleColorEmoji\t900\t100\t0\tName in the Table\tEin Zweiter Name\n"
PAGE = b"<!doctype html><title>NAMES</title>"
PROBE = """async () => {
  const x = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
  const ink = (font) => {
    x.clearRect(0, 0, 99, 99); x.font = font; x.fillText("\\u{1F600}", 20, 80);
    const d = x.getImageData(0, 0, 99, 99).data; let columns = 0;
    for (let i = 0; i < 99; i++) for (let j = 0; j < 99; j++) if (d[(j * 99 + i) * 4 + 3]) { columns++; break; }
    return columns;
  };
  const out = {normal: ink("32px 'Apple Color Emoji'"), bold: ink("bold 32px 'Apple Color Emoji'"), names: []};
  for (const name of ["name in the table", "Ein Zweiter Name", "Apple Color Emoji", "AppleColorEmoji"])
    try { await new FontFace("probe", `local("${name}")`).load(); out.names.push(name); } catch (e) {}
  return out;
}"""
WANT = {
    True: {"normal": 32, "bold": 32, "names": ["name in the table", "Ein Zweiter Name"]},
    False: {"normal": 32, "bold": 33, "names": ["Apple Color Emoji", "AppleColorEmoji"]},
}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *_args):
        pass


def main() -> int:
    from camoufox.sync_api import Camoufox

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = 0
    for table, want in WANT.items():
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            shutil.copy(FONT, folder)
            if table:
                (Path(folder) / "mac-names.tsv").write_text(TABLE, encoding="utf-8", newline="\n")
            options = font_folder(Path(folder).resolve())
            with Camoufox(**launch_kwargs(os="macos", canvas_noise=False, i_know_what_im_doing=True, **options)) as browser:
                page = browser.new_page()
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                got = page.evaluate(PROBE)
        name = "with" if table else "without"
        print(f"  {name} the table: {got}")
        if got != want:
            failures += 1
            print(f"FAIL {name} the table: {want} expected")
    if not failures:
        print("PASS the table of the font pack has the styles and names of its fonts")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
