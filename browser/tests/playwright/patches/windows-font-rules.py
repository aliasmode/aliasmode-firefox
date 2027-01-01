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

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import BITMAP_SIZE, WIDE, font_folder, launch_kwargs, table_font  # noqa: E402

# Glyphs: none, a space, a letter and a wide character.
WIDTHS = [128, 128, 128, 256]
SITKA_WIDTHS = [128, 128, 100, 256]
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
