r"""
WEBGL_debug_shaders shows a shader in the language of the OS a page is told.

`getTranslatedShaderSource()` gives a page the text that Firefox made of its
shader for the driver. The text is one per OS: GLSL ES for ANGLE on Windows and
macOS ("#version 300 es" for WebGL 2, no version line for WebGL 1), GLSL 4.50
with Mesa on Linux. On macOS a vertex shader also sets gl_PointSize first, for
a fault of its drivers. An identity of another OS showed the text of the host
next to a renderer that names Direct3D or Apple.

zzz-identity-shader-text.patch translates the shader once more the way the
claimed OS does. The shader that draws stays the same, so a triangle still has
the colour its shader gives it, and a shader with an error has no text and the
same message as before.

Each identity reads its text on the page and in a worker (OffscreenCanvas), in
WebGL 1 and in WebGL 2.

    python browser/tests/playwright/patches/webgl-shader-text.py
"""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

READ = """(kind) => {
  const gl = new OffscreenCanvas(8, 8).getContext(kind);
  if (!gl) return null;
  const two = kind === 'webgl2', debug = gl.getExtension('WEBGL_debug_shaders');
  const make = (type, text) => { const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s); return s; };
  const v = make(gl.VERTEX_SHADER, two
    ? '#version 300 es\\nin vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }'
    : 'attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }');
  const f = make(gl.FRAGMENT_SHADER, two
    ? '#version 300 es\\nprecision mediump float; out vec4 c; void main() { c = vec4(0.0, 1.0, 0.0, 1.0); }'
    : 'precision mediump float; void main() { gl_FragColor = vec4(0.0, 1.0, 0.0, 1.0); }');
  const bad = make(gl.VERTEX_SHADER, 'void main() { nothing(); }');
  const p = gl.createProgram(); gl.attachShader(p, v); gl.attachShader(p, f); gl.linkProgram(p); gl.useProgram(p);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const a = gl.getAttribLocation(p, 'a'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
  const pixel = new Uint8Array(4); gl.readPixels(4, 4, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
  return {vertex: debug.getTranslatedShaderSource(v), fragment: debug.getTranslatedShaderSource(f),
          bad: debug.getTranslatedShaderSource(bad), log: gl.getShaderInfoLog(bad), pixel: [...pixel]};
}"""

PROBE = """async () => {
  const read = %s;
  const out = {page: {webgl: read('webgl'), webgl2: read('webgl2')}};
  const src = 'const read = ' + read.toString() + '; postMessage({webgl: read("webgl"), webgl2: read("webgl2")})';
  const worker = new Worker(URL.createObjectURL(new Blob([src])));
  out.worker = await new Promise(r => { worker.onmessage = e => r(e.data); worker.onerror = e => r(String(e.message)); });
  return JSON.stringify(out);
}""" % READ

# The first words of a translated vertex shader, per OS and kind of context.
STARTS = {
    "windows": {"webgl": "attribute highp vec2 ", "webgl2": "#version 300 es\n"},
    "macos": {"webgl": "attribute highp vec2 ", "webgl2": "#version 300 es\n"},
    "linux": {"webgl": "#version 450\n", "webgl2": "#version 450\n"},
}


async def run(binary):
    from camoufox.async_api import AsyncCamoufox

    failures, logs = [], {}
    for os_name, starts in STARTS.items():
        # The launcher covers the canvas of an identity of another OS with noise.
        async with AsyncCamoufox(headless="virtual", os=os_name, executable_path=str(binary),
                                 canvas_noise=False, i_know_what_im_doing=True) as browser:
            page = await browser.new_page()
            await page.goto("about:blank")
            out = json.loads(await page.evaluate(PROBE))
        for where, kinds in out.items():
            for kind, start in starts.items():
                got = kinds[kind] if isinstance(kinds, dict) else None
                at = f"{os_name} {where} {kind}"
                if not got:
                    failures.append(f"{at}: no WebGL context ({kinds!r})")
                    continue
                print(f"{at}: {got['vertex'][:60]!r}")
                if not got["vertex"].startswith(start):
                    failures.append(f"{at}: the vertex shader starts with {got['vertex'][:60]!r}, not {start!r}")
                if ("gl_PointSize" in got["vertex"]) != (os_name == "macos"):
                    failures.append(f"{at}: the vertex shader sets the point size or not: {got['vertex']!r}")
                if got["fragment"].startswith("#version") != start.startswith("#version"):
                    failures.append(f"{at}: the fragment shader starts with {got['fragment'][:60]!r}")
                if got["pixel"] != [0, 255, 0, 255]:
                    failures.append(f"{at}: the triangle is {got['pixel']}, not green")
                if got["bad"]:
                    failures.append(f"{at}: a shader with an error has the text {got['bad'][:60]!r}")
                if logs.setdefault(kind, got["log"]) != got["log"] or not got["log"]:
                    failures.append(f"{at}: a shader with an error says {got['log']!r}, elsewhere {logs[kind]!r}")
    return failures


def main() -> int:
    failures = asyncio.run(run(resolve_binary()))
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: every identity reads its shaders in the language of its OS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
