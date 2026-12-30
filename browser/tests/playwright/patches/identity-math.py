r"""
sin(), tan() and others in CSS, colors, SVG, DOMMatrix, canvas and pointer
events have the last bit of the claimed OS, and so have pictures.

Firefox takes them from the C library, and those of Windows, macOS and Linux
round some results another way. zzz-identity-math.patch gives an identity of
another OS that system's results (camoucfg/ClaimedMath.h); an identity of the
host's own OS keeps the C library. The decoder of JPEG XL calls powf() and
cbrtf(). A picture with a color profile is converted for the display, which has
an sRGB file of its own on Windows (zzz-identity-display-profile.patch).

STOCK has the start of the SHA-256 of each list from stock Firefox 163 on
Windows (x64) and on macOS 15 (Apple chip).

    python browser/tests/playwright/patches/identity-math.py
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

# A CSS number is printed with six digits: rem() of a large multiple shows its
# last bits.
LISTS = r"""async () => {
  let state;
  const mask = (1n << 64n) - 1n;
  const next = () => {
    state ^= (state << 13n) & mask;
    state ^= state >> 7n;
    state ^= (state << 17n) & mask;
    return Number(state >> 44n) / 1048576;
  };
  const random = (low, high) => low + (high - low) * next();
  const list = (seed, count, row) => {
    state = 88172645463325252n + BigInt(seed);
    for (let i = 0; i < 9; i++) next();
    return Array.from({length: count}, row).flat();
  };
  const float = new Float64Array(1), integer = new BigUint64Array(float.buffer);
  const bits = (number) => { float[0] = number; return integer[0].toString(16); };
  const plane = (m) => [m.a, m.b, m.c, m.d].map(bits);
  const space = (m) => [m.m11, m.m12, m.m13, m.m21, m.m22, m.m23, m.m31, m.m32, m.m33].map(bits);
  const box = document.createElement("a");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  document.body.append(box, svg);
  const set = (property, value) => {
    box.style[property] = "";
    box.style[property] = value;
    return box.style[property];
  };
  const width = (sum) => set("width", `calc(1px * rem(${sum}, 4096))`);
  const angle = (sum) => set("rotate", `calc(rem(${sum}, 4096deg))`);
  const color = (value) => { set("color", value); return getComputedStyle(box).color; };
  const canvas = document.createElement("canvas").getContext("2d");
  const picture = async (type, data, colorSpaceConversion) => {
    const blob = await (await fetch(`data:image/${type};base64,${data}`)).blob();
    const bitmap = await createImageBitmap(blob, {colorSpaceConversion});
    canvas.resetTransform();
    canvas.drawImage(bitmap, 0, 0);
    return [...canvas.getImageData(0, 0, bitmap.width, bitmap.height).data];
  };
  svg.innerHTML = '<path id="line"/><text font-size="10"><textPath href="#line">i</textPath></text><g/>';
  const [line, text, group] = svg.children;
  return {
    "sin": list(1, 400, () => width(`sin(${random(-8, 8)}) * ${2 ** 27}`)),
    "cos": list(5, 400, () => width(`cos(${random(-4e9, 4e9)}) * ${2 ** 27}`)),
    "tan": list(7, 400, () => width(`tan(${random(-4e9, 4e9)}) * ${2 ** 24}`)),
    "asin": list(16, 400, () => angle(`asin(${random(-1, 1)}) * ${2 ** 19}`)),
    "acos": list(17, 400, () => angle(`acos(${random(-1, 1)}) * ${2 ** 18}`)),
    "atan": list(18, 400, () => angle(`atan(${random(-6, 6)}) * ${2 ** 18}`)),
    "atan2": list(19, 400, () => angle(`atan2(${random(-20, 20)}, ${random(-20, 20)}) * ${2 ** 17}`)),
    // Sixteen colors of Display P3, and noise. No pixel shows the processor.
    "color profile": await picture("png", "iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAABGNJQ1AMDQABbgPj7wAAAD9JREFUeNoBNADL/wFm25tPhRcLyA48RBAAlN2qIfnvuAH+X5vqARL3KKQzZhpTsevmhAFhI6YPzURPX1ML8fVNJBcY9DOp1QAAAABJRU5ErkJggg==", "default"),
    "JPEG XL": await picture("jxl", "/wpHBkAWiAYADAGRVB8AgAqVUcYNXs71fPmhw2LaxnWGttq2sIQx8YyDhYQT8OaDWs0T3+7vyZf2NTdFYSYLAKiEEtPNdhp/xQbgUsgN", "none"),
    // Linux has other weights for two of these blurs.
    "blur": list(130, 1, () => {
      const noise = Uint8ClampedArray.from({length: 4 * 300 * 150}, (_, i) => i % 4 == 3 ? 255 : random(0, 256));
      const source = new OffscreenCanvas(300, 150), pixels = source.getContext("2d");
      for (let i = 0; i < 300 * 150; i++) {
        pixels.fillStyle = `rgb(${noise.slice(4 * i, 4 * i + 3).join()})`;
        pixels.fillRect(i % 300, Math.floor(i / 300), 1, 1);
      }
      group.innerHTML = '<filter id="blur" color-interpolation-filters="sRGB"><feGaussianBlur/></filter>';
      return [0.887, 1.672, 1.774].map((radius) => {
        group.querySelector("feGaussianBlur").setAttribute("stdDeviation", radius);
        canvas.resetTransform();
        canvas.clearRect(0, 0, 300, 150);
        canvas.filter = "url(#blur)";
        canvas.drawImage(source, 0, 0);
        canvas.filter = "none";
        return [...canvas.getImageData(8, 8, 284, 134).data].reduce((sum, value) => (sum * 31 + value) | 0, 7);
      });
    }),
    // Here only the numbers of Windows are not the nearest ones.
    "chosen": ["tan(-0.743357658)", "tan(1.28252017)", "exp(5.67048788)", "exp(4.5111537)", "log(6.30125141)", "log(3.92975211)",
      "pow(2.01831889, 1.61205804)", "pow(0.24092631, -2.54653525)"].map((sum) => width(`${sum} * ${2 ** 20}`)),
    "lab color": list(72, 150, () => color(`lab(from rgb(${[0, 0, 0].map(() => Math.round(random(0, 255)))}) calc(rem(l * 512, 1) * 100) calc(rem(a * 512, 1) * 100) calc(rem(b * 512, 1) * 100))`)),
    "hue": list(75, 150, () => color(`lch(from lab(50 ${random(-90, 90)} ${random(-90, 90)}) l c rem(h * 4096, 1))`)),
    "DOMMatrix rotate": list(50, 400, () => plane(new DOMMatrix().rotate(random(-400, 400)))),
    "DOMMatrix axis": list(53, 100, () => space(new DOMMatrix().rotateAxisAngle(random(-2, 2), random(-2, 2), random(-2, 2), random(-400, 400)))),
    "DOMMatrix vector": list(54, 400, () => plane(new DOMMatrix().rotateFromVector(random(-20, 20), random(-20, 20)))),
    "DOMMatrix skew": list(55, 400, () => bits(new DOMMatrix().skewX(random(-89, 89)).c)),
    "canvas rotate": list(58, 400, () => { canvas.resetTransform(); canvas.rotate(random(-8, 8)); return plane(canvas.getTransform()); }),
    "SVGMatrix vector": list(60, 100, () => plane(svg.createSVGMatrix().rotateFromVector(random(-20, 20), random(-20, 20)))),
    "text on a path": list(111, 400, () => { line.setAttribute("d", `M0 0 L${random(-90, 90)} ${random(-90, 90)}`); return bits(text.getRotationOfChar(0)); }),
    "motion on a path": list(115, 60, () => { group.innerHTML = `<animateMotion path='M0 0 L${random(-90, 90)} ${random(-90, 90)}' rotate='auto' dur='1s' fill='freeze'/>`; svg.setCurrentTime(2); const m = group.getCTM(); return [bits(m.a), bits(m.b)]; }),
    // The last bits decide whether half an ellipse is drawn in two pieces or in three.
    "SVG arc": ["10.367 7.280 226.416 0 0 7.195 77.630", "4.029 10.594 12.835 0 1 30.948 51.405", "13.858 8.477 22.989 1 1 60.418 62.113",
      "2.050 9.552 239.994 1 0 -24.466 -6.605", "12.848 3.691 313.849 1 1 67.512 -37.953", "9.567 20.937 248.209 0 1 60.033 24.304"]
      .map((arc) => { line.setAttribute("d", `M0 0 A${arc}`); return bits(line.getTotalLength()); }),
    "matrix animation": list(118, 400, () => {
      const matrix = () => ({transform: `matrix(${[0, 0, 0, 0].map(() => random(-2, 2))}, 0, 0)`});
      const animation = svg.animate([matrix(), matrix()], 3);
      animation.pause();
      animation.currentTime = 1;
      const {transform} = getComputedStyle(svg);
      animation.cancel();
      return transform;
    }),
    "pointer": list(64, 200, () => { const e = new PointerEvent("pointermove", {tiltX: Math.round(random(-89, 89)), tiltY: Math.round(random(-89, 89))}); return [bits(e.altitudeAngle), bits(e.azimuthAngle)]; }),
  };
}"""

STOCK = {
    "sin": ("b3eb8a5d2896ce00", "3fb8a3be85774e6b"),
    "cos": ("c614e122bf5161d4", "b95b6524370c9294"),
    "tan": ("ea19b7e607a16f6a", "d1f60d4ce83f2074"),
    "asin": ("6de41229f23eefa7", "2a7886d079708963"),
    "acos": ("b41f80f7af75d25f", "fafc24df340b5e92"),
    "atan": ("db6de0cdd6af2b70", "e589cdd086b23367"),
    "atan2": ("fde7d9ce39aae1ea", "eaacd13403a56c14"),
    "color profile": ("1daa05a261cf13c5", "0cdb6a61f4c417f2"),
    "JPEG XL": ("36040da6d848fdf6", "892c1ea38eb61a4f"),
    "blur": ("44c42246f06e6d05", "44c42246f06e6d05"),
    "chosen": ("ec876da253a7127a", "d9a0d731428b21d1"),
    "lab color": ("0c6105432890ecd1", "8fb37fd01d58e135"),
    "hue": ("d8685b19fc3ce116", "0af5fe619367109e"),
    "DOMMatrix rotate": ("b86a695e23217253", "c68cd8c1ffda7eef"),
    "DOMMatrix axis": ("05f767a00b89c7fd", "1631e2579231a020"),
    "DOMMatrix vector": ("993c34b6cddb0e09", "490cc538bc78ac79"),
    "DOMMatrix skew": ("8e91efe93b71adec", "1dffe7b66f7495ad"),
    "canvas rotate": ("dc1f5865ad2130e4", "27f82e533a46cf86"),
    "SVGMatrix vector": ("92b842cb6c29edda", "81ed2ac6cfc2815b"),
    "text on a path": ("dd4be5a0d9e17903", "3600ed9dd7522992"),
    "motion on a path": ("67751c73a4a8dbc4", "cd41e1be1d50dae5"),
    "SVG arc": ("652b4b8a20a64a4c", "5eb7a853f2a67bd5"),
    "matrix animation": ("92f4826c501860a2", "5afad4628a401c59"),
    "pointer": ("775af008c01ab84d", "5070fc410daf1975"),
}
HOST = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def digests(os_name: str) -> dict:
    from camoufox.sync_api import Camoufox

    # The launcher covers the canvas of an identity of another OS with random data. On a Windows
    # host a macOS identity needs the pref, else its picture is converted for this computer's display.
    with Camoufox(**launch_kwargs(os=os_name, canvas_noise=False, i_know_what_im_doing=True,
                                  firefox_user_prefs={"gfx.color_management.force_srgb": True})) as browser:
        page = browser.new_page()
        page.set_content("<!doctype html><body></body>")
        lists = page.evaluate(LISTS)
    return {name: hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:16] for name, rows in lists.items()}


def main() -> int:
    failures = 0
    for column, os_name in enumerate(("windows", "macos")):
        if os_name == HOST:
            continue
        got = digests(os_name)
        wrong = [name for name, stock in STOCK.items() if got[name] != stock[column]]
        print(f"{'FAIL' if wrong else 'ok  '} {os_name} identity: {len(STOCK) - len(wrong)} of {len(STOCK)} lists {wrong}")
        failures += bool(wrong)
    if HOST == "linux":
        # The positive control: this host's own library has other last bits. Only these sines and the pictures are the same as on macOS.
        got = digests("linux")
        same = [name for name, stock in STOCK.items() if name not in ("sin", "color profile", "JPEG XL") and got[name] in stock]
        print(f"{'FAIL' if same else 'ok  '} linux identity: the C library of this computer {same}")
        failures += bool(same)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
