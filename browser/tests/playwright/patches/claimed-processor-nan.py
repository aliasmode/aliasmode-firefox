r"""
A NaN that a page computes has the bits it has on the claimed processor.

Infinity - Infinity, 0 * Infinity and the square root of -1 give a NaN with the
sign bit on x86 and one without it on ARM64. A page reads the bits through a
typed array, a DataView, WebAssembly's memory, its reinterpret instructions, its
vectors or a DOMMatrix. zzz-identity-processor.patch corrects a NaN where an
operation makes it; a NaN that the page negated keeps its bits. Infinity % 2 comes from
the C library: that of Windows gives it the sign of the first number
(zzz-identity-pow.patch).

EXPECTED: stock Firefox 159.0.1 on an Apple chip (macOS 15) and on x86-64 Linux, and
163.0b7 on Windows Server 2025.
What PASS means: on an x86-64 host, an identity with an ARM64 processor answers as
the Apple chip, one without answers as x86, and one of Windows as Windows. Every case
runs twice, before and after the code is hot enough for the optimising compilers.

    python browser/tests/playwright/patches/claimed-processor-nan.py
"""

import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

PROBE = r"""async () => {
  const [I, zero, low] = ["Infinity", "0", "-1"].map(Number), out = {};
  const one = new Float64Array(1), bits = new BigUint64Array(one.buffer), hex = (v) => BigInt.asUintN(64, v).toString(16);
  const read = (v) => { one[0] = v; return hex(bits[0]); }, single = new Float32Array(1);
  const script = {
    sub: (a) => a - a, mul: (a, z) => a * z, div: (a, z) => z / z, mod: (a) => a % 2, modMinus: (a, z, l) => -a % l, sqrt: (a, z, l) => Math.sqrt(l),
    pow: (a, z, l) => Math.pow(l, 0.5), sin: (a) => Math.sin(a), log: (a, z, l) => Math.log(l), later: (a) => a - a + 1, negated: (a) => -(a - a),
  };
  bits[0] = 0xfff8000000000000n; const own = one[0];
  const js = () => {
    const r = Object.fromEntries(Object.entries(script).map(([k, f]) => [k, read(f(I, zero, low))]));
    r.own = read(own); r.passed = read(own + 1); r.literal = read(NaN); r.negative = read(-NaN);
    single[0] = I - I; r.single = new Uint32Array(single.buffer)[0].toString(16);
    const view = new DataView(new ArrayBuffer(8)); view.setFloat64(0, I - I); r.view = hex(view.getBigUint64(0));
    r.matrix = [...new Uint8Array(new DOMMatrix([I, 0, 0, 1, 0, 0]).multiply(new DOMMatrix([0, 0, 0, 1, 0, 0])).toFloat32Array().buffer, 0, 4)].reverse().map((b) => b.toString(16).padStart(2, "0")).join("");
    return r;
  };
  // Functions of a module: () -> i64, each the bits of what the instructions leave.
  const f64 = (v) => [0x44, ...new Uint8Array(Float64Array.of(v).buffer)], f32 = (v) => [0x43, ...new Uint8Array(Float32Array.of(v).buffer)];
  const vec = (T, ...v) => [0xfd, 0x0c, ...new Uint8Array(T.of(...v).buffer)], op = (n) => [0xfd, n & 127 | 128, n >> 7], wide = [0xad], low64 = [0xfd, 0x1d, 0];
  const D = Float64Array, S = Float32Array;
  const cases = {
    sub64: [...f64(I), ...f64(I), 0xa1, 0xbd], mul64: [...f64(0), ...f64(I), 0xa2, 0xbd], div64: [...f64(0), ...f64(0), 0xa3, 0xbd], sqrt64: [...f64(-1), 0x9f, 0xbd],
    negated64: [...f64(I), ...f64(I), 0xa1, 0x9a, 0xbd], sub32: [...f32(I), ...f32(I), 0x93, 0xbc, ...wide], sqrt32: [...f32(-1), 0x91, 0xbc, ...wide], demoted: [...f64(I), ...f64(I), 0xa1, 0xb6, 0xbc, ...wide],
    vsub32: [...vec(S, I, 1, 1, 1), ...vec(S, I, 1, 1, 1), ...op(0xe5), ...low64], vadd64: [...vec(D, I, 1), ...vec(D, -I, 1), ...op(0xf0), ...low64],
    vmul64: [...vec(D, 0, 1), ...vec(D, I, 1), ...op(0xf2), ...low64], vdiv32: [...vec(S, 0, 1, 1, 1), ...vec(S, 0, 1, 1, 1), ...op(0xe7), ...low64], vsqrt64: [...vec(D, -1, 1), ...op(0xef), ...low64],
    vpassed: [...vec(D, NaN, 1), ...vec(D, 1, 1), ...op(0xf0), ...low64],
  }, names = Object.keys(cases), leb = (n) => n > 127 ? [n & 127 | 128, ...leb(n >> 7)] : [n];
  const section = (id, items) => { const b = [...leb(items.length), ...items.flat()]; return [id, ...leb(b.length), ...b]; };
  const code = names.map((k) => { const b = [0, ...cases[k], 0x0b]; return [...leb(b.length), ...b]; });
  const {exports} = (await WebAssembly.instantiate(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, ...section(1, [[96, 0, 1, 126]]), ...section(3, names.map(() => [0])),
    ...section(7, names.map((k, i) => [k.length, ...[...k].map((c) => c.charCodeAt(0)), 0, ...leb(i)])), ...section(10, code)]))).instance;
  const wasm = () => Object.fromEntries(names.map((k) => [k, hex(exports[k]())]));
  const cold = {...js(), ...wasm()};
  for (let i = 0; i < 3e4; i++) { for (const k in script) one[0] = script[k](i, 1, 4); for (const k of names) exports[k](); }
  await new Promise((r) => setTimeout(r, 300));
  const hot = {...js(), ...wasm()};
  for (const k in cold) out[k] = cold[k] === hot[k] ? cold[k] : cold[k] + " then " + hot[k];
  return out;
}"""

PLUS, MINUS = "7ff8000000000000", "fff8000000000000"
MADE = ["sub", "mul", "mod", "modMinus", "sqrt", "pow", "sin", "log", "later", "view", "sub64", "mul64", "div64", "sqrt64", "vadd64", "vmul64", "vsqrt64"]
EXPECTED = {
    "ARM64": {**dict.fromkeys(MADE, PLUS), "negated": MINUS, "negated64": MINUS, "single": "7fc00000", "matrix": "7fc00000", "sub32": "7fc00000",
           "sqrt32": "7fc00000", "demoted": "7fc00000", "vsub32": "7fc00000", "vdiv32": "3f8000007fc00000"},
    "x86-64": {**dict.fromkeys(MADE, MINUS), "negated": PLUS, "negated64": PLUS, "single": "ffc00000", "matrix": "ffc00000", "sub32": "ffc00000",
            "sqrt32": "ffc00000", "demoted": "ffc00000", "vsub32": "ffc00000", "vdiv32": "3f800000ffc00000"},
}
EXPECTED["Windows"] = {**EXPECTED["x86-64"], "mod": PLUS}
# Firefox itself takes the plain NaN for 0 / 0 in a script and for one that a page reads from memory.
SAME = {"div": PLUS, "own": PLUS, "passed": PLUS, "literal": PLUS, "negative": MINUS, "vpassed": PLUS}


def answers(**kwargs) -> dict:
    from camoufox.sync_api import Camoufox

    with Camoufox(**launch_kwargs(**kwargs)) as browser:
        page = browser.new_page()
        page.goto("about:blank")
        return page.evaluate(PROBE)


def main() -> int:
    if platform.machine().lower() not in ("x86_64", "amd64"):
        print("SKIP: needs an x86-64 host")
        return 0
    failed = 0
    for name, kwargs in (("x86-64", {"os": "linux"}), ("ARM64", {"os": "linux", "cpu": {"arch": "arm"}}), ("Windows", {"os": "windows"})):
        got, want = answers(**kwargs), {**EXPECTED[name], **SAME}
        wrong = {k: f"{got.get(k)} (stock {v})" for k, v in want.items() if got.get(k) != v}
        print(f"  {name}: {len(want) - len(wrong)}/{len(want)} answers of stock Firefox")
        if wrong:
            failed += 1
            print(f"FAIL: {wrong}")
    if not failed:
        print("PASS: a computed NaN has the bits of the claimed processor and system.")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
