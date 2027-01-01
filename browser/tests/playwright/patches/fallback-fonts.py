"""
A page finds a font for a character that its own fonts lack as on the OS it is told.

When Firefox's lists have no font for it either, Firefox asks DirectWrite or Core Text.
They name a family, and its face for the style of the text counts if it has the
character. Otherwise the first fitting font of all counts (zzz-identity-fonts-
fallback.patch). In the font packs of this guard the first family of the alphabet has
every character, and the slanted face of the system's font has none, so both ways show.
Core Text names Lucida Grande, about which it is asked, for all that this font has.

And only macOS reads the characters beyond U+FFFF that a font lists for the Unicode
platform alone, as PingFang and Songti do (zzz-identity-font-numbers.patch).

    python browser/tests/playwright/patches/fallback-fonts.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import font_folder, launch_kwargs  # noqa: E402

FONTS = Path(__file__).resolve().parent / "assets" / "letters"
# Its characters have one glyph, the fourth, which is 900 units wide. U+20000 and U+11005 are only in the table for the
# Unicode platform. The names of the two fonts are as long as "Segoe UI".
WITH, WITH_NAME = "tables.ttf", "TwoLists"
# It has no character of this guard.
WITHOUT, WITHOUT_NAME = "thousand.ttf", "Thousand"
# The faces of a font pack: file, family, slanted, and how wide that glyph is, in hundredths of an em.
FACES = {
    "macos": [
        ("Family00", "Ander", False, 64),
        ("Family01", "Menlo", False, 61),
        ("Family02", "Noto Sans Brahmi", False, 62),
        ("Family03", "System Font", False, 63),
        ("Family04", "System Font", True, 0),
        ("Standard", "Helvetica", False, 0),
        ("Thousand", "Thousand", False, 0),
    ],
    "windows": [
        ("Ander UI", "Ander UI", False, 64),
        ("Segoe UI", "Segoe UI", False, 61),
        ("Segoe UI", "Segoe UI", True, 0),
        ("Thousand", "Thousand", False, 0),
        # The default font, as Helvetica above: without it the first font of the pack is the last resort. Fontconfig
        # cuts the spaces.
        ("Arial   ", "Arial", False, 0),
    ],
}
# Each case: OS, faces, texts, and the widths of their characters.
MISSING = [
    (
        "macos",
        FACES["macos"],
        {"100px Thousand": "\ua71b\U00011005\u2095", "italic 100px Thousand": "\u2095"},
        [61, 62, 63, 64],
    ),
    ("macos", [*FACES["macos"], ("Family05", "Lucida Grande", False, 65)], {"100px Thousand": "\ua71b"}, [65]),
    ("windows", FACES["windows"], {"100px Thousand": "\ua71b", "italic 100px Thousand": "\ua71b"}, [61, 64]),
]
# A Windows profile on Windows has the fonts and the DirectWrite of the computer, not these packs.
SYSTEMS = ("macos",) if sys.platform == "win32" else ("macos", "windows")
# In an Arabic page the lists of Firefox name no font of these packs for a symbol.
PROBE = """(texts) => {
  document.documentElement.lang = "ar";
  const x = document.body.appendChild(document.createElement("canvas")).getContext("2d");
  return Object.entries(texts).flatMap(([font, text]) => {
    x.font = font;
    return [...text].map((letter) => Math.round(x.measureText(letter).width));
  });
}"""


def make_font(name: str, slanted: bool, width: int) -> bytes:
    """One of the two fonts with another name, and with that width of the fourth glyph."""
    font = (FONTS / (WITH if width else WITHOUT)).read_bytes()
    for encoding in ("ascii", "utf-16-be"):
        font = font.replace((WITH_NAME if width else WITHOUT_NAME).encode(encoding), name.encode(encoding))
    # fsSelection: 1 is italic.
    numbers = {b"hmtx": (16, width * 10)} if width else {b"OS/2": (62, 1)} if slanted else {}
    for record in range(12, 12 + 16 * int.from_bytes(font[4:6], "big"), 16):
        offset, number = numbers.get(font[record:record + 4], (0, 0))
        if number:
            place = int.from_bytes(font[record + 8:record + 12], "big") + offset
            font = font[:place] + number.to_bytes(2, "big") + font[place + 2:]
    return font


def make_pack(folder: Path, os: str, faces: list) -> None:
    table = ""
    for number, (name, family, slanted, width) in enumerate(faces):
        (folder / f"{number}.ttf").write_bytes(make_font(name, slanted, width))
        table += "\t".join([name, "400", "100", str(int(slanted)), "0", f"{number}.ttf", "0", "1", family]) + "\n"
    if os == "macos":  # see mac-font-names.py
        (folder / "mac-names.tsv").write_text(table, encoding="utf-8", newline="\n")


def main() -> int:
    if sys.platform == "darwin":
        print("SKIP: a Mac finds its fonts itself")
        return 0
    from camoufox.sync_api import Camoufox

    def widths(os: str, folder: str, fonts: list, texts: dict) -> list:
        options = font_folder(Path(folder).resolve())
        # Without it, the first search for a character only starts to read the fonts.
        options["firefox_user_prefs"]["gfx.font_rendering.fallback.async"] = False
        with Camoufox(**launch_kwargs(os=os, fonts=fonts, i_know_what_im_doing=True, **options)) as browser:
            return browser.new_page().evaluate(PROBE, texts)

    failures = 0
    for os in SYSTEMS:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            (Path(folder) / WITH).write_bytes((FONTS / WITH).read_bytes())
            got = widths(os, folder, [WITH_NAME], {f"100px {WITH_NAME}": "\ua71b\U00020000"})
        print(f"  {os}, a table for the Unicode platform: {got}")
        if got[0] != 90 or (got[1] == 90) != (os == "macos"):
            failures += 1
            print(f"FAIL {os} {'reads' if os == 'macos' else 'does not read'} the characters beyond U+FFFF there")
    for os, faces, texts, want in MISSING:
        if os not in SYSTEMS:
            continue
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            make_pack(Path(folder), os, faces)
            got = widths(os, folder, sorted({face[1] for face in faces}), texts)
        print(f"  {os}, characters that no list has: {got}")
        if got != want:
            failures += 1
            print(f"FAIL {os}, characters that no list has: {want} expected")
    if not failures:
        print("PASS a page finds the fonts for characters as on the OS it is told")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
