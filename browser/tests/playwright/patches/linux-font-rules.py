"""
A Linux identity has the system font, the font names and the font numbers of Linux on every OS.

Each platform picks other numbers of a font and rounds them in its own way, and the
names that a page finds fonts by are those of the computer: with a Linux identity on
Windows and macOS the keywords and the controls of CSS named "Ubuntu" at 14.6667px,
which the fonts of Linux do not hold, so a text field was 167 and 189 px wide where it
is 180; "Arial" was the computer's own; and a line of text had DirectWrite's or Core
Text's height (zz-linux-identity-system-font.patch, zzz-identity-font-names.patch,
zzz-identity-font-numbers.patch).

NUMBERS are what stock Firefox 163 answers on Linux. There the guard reads them from
FreeType, and the other two parts are the desktop's and fontconfig's own
(linux-identity-system-font.py).

    python browser/tests/playwright/patches/linux-font-rules.py
"""

import base64
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import font_folder, launch_kwargs, table_font  # noqa: E402

LETTERS = Path(__file__).resolve().parent / "assets" / "letters" / "letters.ttf"
# For each size: the height of a line, the ascent, the descent, the widths of a word, of a text
# field and of 100ch, and how far the ink of four letters goes to the left, up, to the right and
# down, for which FreeType's light hinting moves each letter to whole pixels.
NUMBERS = {
    "9": [12, 9, 3, 19.07, 121.67, 573.33, 1, 9, 24.22, 2],
    "13.3333": [17, 13, 4, 28.35, 182.67, 848.33, 1, 13, 35.6, 3],
    "15": [18, 14, 4, 31.78, 206, 955, 1, 15, 39.68, 4],
    "17": [21, 16, 5, 36, 234.33, 1081.67, 1, 17, 44.5, 4],
    "22.5": [27, 21, 6, 47.63, 311.33, 1431.67, 1, 22, 59.03, 5],
    "31": [37, 29, 8, 65.65, 429.67, 1971.67, 1, 28, 80.3, 6],
}
# The width of a letter in units of 256 to the em, by which the page knows the family.
FAMILIES = {"Arimo": 100, "Tinos": 110, "Cousine": 120}
# The fonts that fontconfig gives for three of Windows, and its names of generics, which a page
# finds in quotes too.
NAMES = {
    "Arial, monospace": "Arimo",
    '"Courier New", serif': "Cousine",
    '"Times New Roman", monospace': "Tinos",
    "Sans, monospace": "Arimo",
    "Sans Serif, monospace": "Arimo",
    "Mono, serif": "Cousine",
    '"Sans", monospace': "Arimo",
    '"Mono", serif': "Cousine",
    '"serif", monospace': "Tinos",
    '"sans-serif", monospace': "Arimo",
    '"monospace", serif': "Cousine",
    "Helvetica, monospace": "Cousine",
    "system-ui, monospace": "Arimo",
}
LOCAL = {"Arial": False, "Arimo": True}
KEYWORDS = ["caption", "icon", "menu", "message-box", "small-caption", "status-bar"]
SYSTEM_FONT = ["Sans 13.3333px"]
PROBE = """async ([letters, sizes, names, local, keywords]) => {
  document.fonts.add(await new FontFace("Letters", Uint8Array.from(atob(letters), (c) => c.charCodeAt(0))).load());
  document.body.innerHTML = '<div style="position: absolute"><div>stav</div><p style="width: 100ch"></p>' +
    '<input size="20" style="border: 0; padding: 0; font: inherit"><button>x</button></div>';
  const [box, line, ch, field, button] = document.querySelectorAll("div, p, input, button");
  const x = document.createElement("canvas").getContext("2d"), out = {numbers: {}, names: {}, local: {}};
  const round = (value) => Math.round(value * 100) / 100, width = (element) => round(element.getBoundingClientRect().width);
  for (const size of sizes) {
    box.style.font = x.font = `${size}px Letters`;
    const text = x.measureText("stav");
    const ink = x.measureText("jg@Å");
    out.numbers[size] = [line.getBoundingClientRect().height, text.fontBoundingBoxAscent, text.fontBoundingBoxDescent,
      round(text.width), width(field), width(ch),
      ...["Left", "Ascent", "Right", "Descent"].map((side) => round(ink[`actualBoundingBox${side}`]))];
  }
  for (const name of local)
    out.local[name] = await new FontFace("probe", `local("${name}")`).load().then(() => true, () => false);
  // Each question has a size of its own, because Firefox keeps the fonts it found for a text style,
  // and the sizes are ones that the canvas does not round.
  names.forEach((name, i) => { x.font = `${64 * (i + 1)}px ${name}`; out.names[name] = x.measureText("x").width * 4 / (i + 1); });
  const style = getComputedStyle(line);
  out.system = [...new Set(keywords.map((keyword) => { line.style.font = keyword; return `${style.fontFamily} ${style.fontSize}`; }))];
  out.button = getComputedStyle(button).fontFamily;
  return out;
}"""


def main() -> int:
    from camoufox.sync_api import Camoufox

    letters = base64.b64encode(LETTERS.read_bytes()).decode()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for family, width in FAMILIES.items():
            names = {1: family, 2: "Regular", 4: family, 6: family}
            (Path(folder) / f"{family}.ttf").write_bytes(table_font(names, [128, 128, width, 256], False))
        options = font_folder(Path(folder).resolve())
        # A canvas rounds its text size to 7 bits (QuantizeFontSize), at 1.25 or 1.5 to another one.
        options["config"]["window.devicePixelRatio"] = 1
        for generic, family in (("sans-serif", "Arimo"), ("serif", "Tinos"), ("monospace", "Cousine")):
            options["firefox_user_prefs"][f"font.name-list.{generic}.x-western"] = family
        with Camoufox(**launch_kwargs(os="linux", fonts=list(FAMILIES), i_know_what_im_doing=True, **options)) as browser:
            got = browser.new_page().evaluate(PROBE, [letters, list(NUMBERS), list(NAMES), list(LOCAL), KEYWORDS])
    got["names"] = {name: next((family for family, units in FAMILIES.items() if abs(width - units) < 0.1), width)
                    for name, width in got["names"].items()}
    wanted = {"numbers": NUMBERS}
    if not sys.platform.startswith("linux"):
        wanted.update(names=NAMES, local=LOCAL, system=SYSTEM_FONT, button="Sans")
    failures = 0
    for part, want in wanted.items():
        print(f"  {part}: {got[part]}")
        if got[part] != want:
            failures += 1
            print(f"FAIL {part}: {want} expected")
    if not failures:
        print("PASS a Linux identity has the system font, the font names and the font numbers of Linux")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
