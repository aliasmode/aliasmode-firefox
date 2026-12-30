"""
The font pack of macOS says which style and names its fonts have on a Mac.

Core Text has weights, widths and slants of its own for many fonts, and finds a font
in src: local() by other names than Firefox reads in the file. The mac-names.tsv of
the font pack has them, one line for each font (zzz-identity-font-names.patch). The
table of this guard gives its font a heavy weight, so Firefox does not make it
bolder, one width, so a text field gets no room for wider glyphs, a second family
name, and two names in place of the file's. Without the table the file counts. The
names are there from the start: on Windows, Firefox reads the names of the files only
after a minute, and before that it looks for a local() name in the families that start
with the same letter.

    python browser/tests/playwright/patches/mac-font-names.py
"""

import http.server
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import font_folder, launch_kwargs  # noqa: E402

FONT = Path(__file__).resolve().parent / "assets" / "picture-emoji" / "AppleColorEmoji.ttf"
# The font of a family that does not exist: the same with another name and half as wide.
OTHER = "AnderColorEmoji.ttf"
# The PostScript name, weight, width, italic, one width, file, number in the file, number of families, families, names.
TABLE = [
    ["AppleColorEmoji", "900", "100", "0", "1", FONT.name, "0", "2", "Apple Color Emoji", "Zweite Familie",
     "Name in the Table", "Ein Zweiter Name"],
    ["AnderColorEmoji", "400", "100", "0", "1", OTHER, "0", "1", "Ander Color Emoji", "Ander Color Emoji"],
]
# The families that the page may use.
FAMILIES = ["Apple Color Emoji", "Zweite Familie", "Ander Color Emoji"]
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
  const field = document.body.appendChild(document.createElement("input"));
  field.style = "font: 32px 'Apple Color Emoji'; padding: 0; border: 0";
  out.field = field.getBoundingClientRect().width;
  const space = (family) => {
    x.font = `32px '${family}', 'Ander Color Emoji'`;
    const {fontBoundingBoxAscent, width} = x.measureText(" ");
    return `${fontBoundingBoxAscent} ${width}`;
  };
  out.families = ["Zweite Familie", "Keine Familie"].map((name) => space(name) === space("Apple Color Emoji"));
  for (const name of ["name in the table", "Ein Zweiter Name", "Apple Color Emoji", "AppleColorEmoji"])
    try { await new FontFace("probe", `local("${name}")`).load(); out.names.push(name); } catch (e) {}
  return out;
}"""
WANT = {
    True: {"normal": 32, "bold": 32, "families": [True, False], "field": 640, "names": ["name in the table", "Ein Zweiter Name"]},
    False: {"normal": 32, "bold": 33, "families": [False, False], "field": 700, "names": ["Apple Color Emoji", "AppleColorEmoji"]},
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


def copy_of_font(name: str) -> bytes:
    """The font with the family name of its file; its widest glyph, says the font, is two em."""
    font = FONT.read_bytes()
    numbers = {b"hhea": (10, 1600)}
    if name != FONT.name:
        numbers[b"hmtx"] = (0, 400)
        for encoding in ("ascii", "utf-16-be"):
            font = font.replace("Apple".encode(encoding), name[:5].encode(encoding))
    for record in range(12, 12 + 16 * int.from_bytes(font[4:6], "big"), 16):
        offset, number = numbers.get(font[record:record + 4], (0, None))
        if number:
            place = int.from_bytes(font[record + 8:record + 12], "big") + offset
            font = font[:place] + number.to_bytes(2, "big") + font[place + 2:]
    return font


def main() -> int:
    if sys.platform == "darwin":
        print("SKIP: a Mac names and draws its fonts itself")
        return 0
    from camoufox.sync_api import Camoufox

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = 0
    for table, want in WANT.items():
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            for name in (FONT.name, OTHER):
                (Path(folder) / name).write_bytes(copy_of_font(name))
            if table:
                rows = "".join("\t".join(row) + "\n" for row in TABLE)
                (Path(folder) / "mac-names.tsv").write_text(rows, encoding="utf-8", newline="\n")
            options = font_folder(Path(folder).resolve())
            with Camoufox(**launch_kwargs(os="macos", fonts=FAMILIES, canvas_noise=False, i_know_what_im_doing=True, **options)) as browser:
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
