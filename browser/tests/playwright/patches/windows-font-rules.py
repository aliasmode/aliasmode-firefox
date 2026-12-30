"""
A Windows identity on another OS has the names and the pixels of fonts on Windows.

Windows 11 has a family for each optical size of a variable font. When Firefox has
read the names in the files it also knows the family there, "Sitka", and a page that
asks for that one first does not get "Sitka Banner" any more. local() knows the full
name and the PostScript name in the file, and none of an instance
(zzz-identity-font-names.patch). At the sizes that a font of
East Asia has bitmaps for, it measures whole pixels, and it does not pad the box of
the ink as macOS does (zzz-identity-font-numbers.patch). The guard makes two small
fonts for that.

    python browser/tests/playwright/patches/windows-font-rules.py
"""

import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import font_folder, launch_kwargs  # noqa: E402

UPEM = 256
# Glyphs: none, a space, a letter and a wide character.
WIDTHS = [128, 128, 128, 256]
SITKA_WIDTHS = [128, 128, 100, 256]
WIDE = "\u6c34"
BITMAP_SIZE = 13
# The widths of the letter, the wide character and the space, in pixels.
PIXELS = {
    "13px": [7, 14, 7],
    "bold 13px": [8, 15, 8],
    "13.4px": [7, 14, 7],
    "15px": [7.5, 15, 7.5],
}
# In the order in which the page asks.
FAMILIES = [
    ("Sitka Small", True),
    ("Sitka", True),
    ("Sitka Text", True),
    ("Sitka Banner", False),
    ("Sitka Small", True),
]
LOCAL = {
    "SitkaText": True,
    "Sitka Text": True,
    "Sitka": False,
    "Sitka Banner Semibold": False,
    "Sitka-Small-Bold": False,
}
# The left and the right edge of a letter, and the place and the width of a line of four in SVG.
BOXES = {"canvas": [0, 12.5], "svg": [5, 64]}
PROBE = """async ([sizes, wide, families, local]) => {
  const x = document.createElement("canvas").getContext("2d"), out = {pixels: {}, local: {}};
  const width = (font, text) => { x.font = font; return x.measureText(text).width; };
  for (const size of sizes) out.pixels[size] = ["x", wide, " "].map((text) => width(`${size} Zeichen`, text));
  for (const name of local)
    out.local[name] = await new FontFace("probe", `local("${name}")`).load().then(() => true, () => false);
  // Each question has a size of its own, because Firefox keeps the fonts it found for a text style.
  out.families = families.map((name, i) => [name, width(`${32 * (i + 1)}px "${name}", Zeichen`, "x") === 12.5 * (i + 1)]);
  x.font = "32px Zeichen";
  const ink = x.measureText("x");
  document.body.innerHTML = '<svg><text x="5" y="50" style="font: 32px Zeichen">xxxx</text></svg>';
  const box = document.querySelector("text").getBBox();
  out.boxes = {canvas: [ink.actualBoundingBoxLeft, ink.actualBoundingBoxRight], svg: [box.x, box.width]};
  return out;
}"""


def table_font(names: dict, widths: list, east_asian: bool) -> bytes:
    """A TrueType font whose drawn glyphs are boxes."""
    box = struct.pack(">hhhhhHH4B4h4h", 1, 0, 0, 100, 200, 3, 0, 1, 1, 1, 1, 0, 100, 0, -100, 0, 0, 200, 0)
    glyphs = [box, b"", box, box]
    offsets = [0]
    for glyph in glyphs:
        offsets.append(offsets[-1] + len(glyph))
    strings, records = b"", b""
    for number, text in names.items():
        data = text.encode("utf-16-be")
        records += struct.pack(">6H", 3, 1, 0x409, number, len(data), len(strings))
        strings += data
    # The space, the digits and the letters, the wide character and the end.
    segments = [(0x20, 0x20, 1), (0x30, 0x7A, 2), (ord(WIDE), ord(WIDE), 3), (0xFFFF, 0xFFFF, 0)]
    count = len(segments)
    glyph_ids = [2] * (0x7A - 0x30 + 1)
    ends = [end for _, end, _ in segments]
    starts = [start for start, _, _ in segments]
    deltas = [0 if start == 0x30 else (glyph - start) & 0xFFFF for start, _, glyph in segments]
    ranges = [2 * (count - 1) if start == 0x30 else 0 for start in starts]
    subtable = struct.pack(f">4H{count}HH{count}H{count}H{count}H{len(glyph_ids)}H", 2 * count, 8, 2, 2 * count - 8,
                           *ends, 0, *starts, *deltas, *ranges, *glyph_ids)
    tables = {
        "OS/2": struct.pack(">Hh3H11h10s4I4s3H3h2H2I2h3H", 4, 128, 400, 5, 0, *[0] * 11, bytes(10), 1, 0, 0, 0, b"TEST",
                            0x40, 0x20, 0x7A, 200, -56, 0, 200, 56, 1 << 17 if east_asian else 1, 0, 100, 200, 0, 32, 1),
        "cmap": struct.pack(">HHHHI", 0, 1, 3, 1, 12) + struct.pack(">HHH", 4, len(subtable) + 6, 0) + subtable,
        "glyf": b"".join(glyphs),
        "head": struct.pack(">4I2H2Q4h2H3h", 0x10000, 0x10000, 0, 0x5F0F3CF5, 0, UPEM, 0, 0, 0, 0, 100, 200, 0, 8, 2, 1, 0),
        "hhea": struct.pack(">I3hH11hH", 0x10000, 200, -56, 0, max(widths), *[0] * 11, len(widths)),
        "hmtx": b"".join(struct.pack(">Hh", width, 0) for width in widths),
        "loca": struct.pack(f">{len(offsets)}I", *offsets),
        "maxp": struct.pack(">I14H", 0x10000, len(widths), 4, 1, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0),
        "name": struct.pack(">3H", 0, len(names), 6 + 12 * len(names)) + records + strings,
        "post": struct.pack(">IihhI4I", 0x30000, 0, -20, 10, 1, 0, 0, 0, 0),
    }
    if east_asian:
        # The place, the size and the number of its lists, no colour, 24 bytes of lines, the first
        # and the last glyph, the size twice, one bit, and that it is for horizontal text.
        tables["EBLC"] = struct.pack(">II", 0x20000, 1) + struct.pack(
            ">4I24s2H4B", 56, 0, 0, 0, bytes(24), 0, len(widths) - 1, BITMAP_SIZE, BITMAP_SIZE, 1, 1)
    header, body = struct.pack(">I4H", 0x10000, len(tables), 128, 3, 16 * len(tables) - 128), b""
    start = len(header) + 16 * len(tables)
    for tag, data in sorted(tables.items()):
        padded = data + bytes(-len(data) % 4)
        checksum = sum(struct.unpack(f">{len(padded) // 4}I", padded)) & 0xFFFFFFFF
        header += tag.encode() + struct.pack(">3I", checksum, start + len(body), len(data))
        body += padded
    return header + body


def main() -> int:
    if sys.platform == "win32":
        print("SKIP a Windows identity has the fonts of the computer here")
        return 0
    from camoufox.sync_api import Camoufox

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        # The numbers of the names: family, style, full name, PostScript name, and the family and style of today.
        names = {1: "Zeichen", 2: "Regular", 4: "Zeichen", 6: "Zeichen"}
        (Path(folder) / "one.ttf").write_bytes(table_font(names, WIDTHS, True))
        names = {1: "Sitka Text", 2: "Regular", 4: "Sitka Text", 6: "SitkaText", 16: "Sitka", 17: "Text"}
        (Path(folder) / "two.ttf").write_bytes(table_font(names, SITKA_WIDTHS, False))
        options = font_folder(Path(folder).resolve())
        # At 1.25 or 1.5 Firefox itself rounds the text size of a canvas (QuantizeFontSize).
        options["config"]["window.devicePixelRatio"] = 1
        with Camoufox(**launch_kwargs(os="windows", fonts=["Zeichen", "Sitka", "Sitka Text"], i_know_what_im_doing=True, **options)) as browser:
            got = browser.new_page().evaluate(PROBE, [list(PIXELS), WIDE, [name for name, _ in FAMILIES], list(LOCAL)])
    failures = 0
    for part, want in (("pixels", PIXELS), ("families", [list(pair) for pair in FAMILIES]), ("local", LOCAL), ("boxes", BOXES)):
        print(f"  {part}: {got[part]}")
        if got[part] != want:
            failures += 1
            print(f"FAIL {part}: {want} expected")
    if not failures:
        print("PASS a Windows identity has the names and the pixels of fonts on Windows")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
