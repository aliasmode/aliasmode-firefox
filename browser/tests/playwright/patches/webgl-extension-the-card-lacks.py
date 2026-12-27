"""
A page can call an extension that the identity's card has and this card lacks.

webgl-spoofing.patch shows the extensions of the identity's card. The process
that draws knows only its own card, and stock ends it when a page calls an
extension that is not on: a Windows identity on OpenGL 4.1 lost the whole
browser to one clipControlEXT().

Checks (headless), in WebGL 1 and 2, that such calls do nothing: no error, the
context stays and the page draws. On Linux the driver hides EXT_clip_control and
EXT_polygon_offset_clamp. Elsewhere the card may have them.

Stock leaves out WEBGL_provoking_vertex on Linux although the card has it, so
there the call did nothing for a Windows identity. Checks that a flat triangle
takes the vertex that the page asked for.

    python browser/tests/playwright/patches/webgl-extension-the-card-lacks.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

EXTENSIONS = ["EXT_clip_control", "EXT_polygon_offset_clamp", "OES_draw_buffers_indexed", "WEBGL_provoking_vertex"]
HIDDEN = {
    "MESA_GL_VERSION_OVERRIDE": "4.1FC", "MESA_GLSL_VERSION_OVERRIDE": "410",
    "MESA_EXTENSION_OVERRIDE": "-GL_ARB_clip_control -GL_EXT_clip_control "
                               "-GL_ARB_polygon_offset_clamp -GL_EXT_polygon_offset_clamp",
}

PROBE = """(kind) => {
  const gl = document.createElement('canvas').getContext(kind);
  if (!gl) return null;
  const calls = {
    EXT_clip_control: (e) => e.clipControlEXT(e.LOWER_LEFT_EXT, e.ZERO_TO_ONE_EXT),
    EXT_polygon_offset_clamp: (e) => e.polygonOffsetClampEXT(1, 1, 1),
    OES_draw_buffers_indexed: (e) => {
      e.enableiOES(gl.BLEND, 0); e.blendEquationiOES(0, gl.FUNC_ADD); e.blendFunciOES(0, gl.ONE, gl.ZERO);
      e.colorMaskiOES(0, true, true, true, true);
    },
    WEBGL_provoking_vertex: (e) => e.provokingVertexWEBGL(e.FIRST_VERTEX_CONVENTION_WEBGL),
  };
  const seen = {};
  for (const name of gl.getSupportedExtensions()) if (name in calls) {
    calls[name](gl.getExtension(name));
    seen[name] = gl.getError();
  }
  gl.clearColor(1, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
  const pixel = new Uint8Array(4);
  const read = () => { gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel); return [...pixel]; };
  const out = { seen, pixel: read(), vertex: [] };
  const vertex = gl.getExtension('WEBGL_provoking_vertex');
  if (kind === 'webgl2' && vertex) {
    const program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, `flat out float v;
      void main() { v = float(gl_VertexID); gl_Position = vec4(gl_VertexID == 1 ? 3 : -1, gl_VertexID == 2 ? 3 : -1, 0, 1); }`],
      [gl.FRAGMENT_SHADER, `precision highp float; flat in float v; out vec4 c; void main() { c = vec4(v / 255.0); }`]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, '#version 300 es\\n' + source); gl.compileShader(shader); gl.attachShader(program, shader);
    }
    gl.linkProgram(program); gl.useProgram(program); gl.disable(gl.BLEND);
    for (const mode of [vertex.FIRST_VERTEX_CONVENTION_WEBGL, vertex.LAST_VERTEX_CONVENTION_WEBGL]) {
      vertex.provokingVertexWEBGL(mode); gl.drawArrays(gl.TRIANGLES, 0, 3); out.vertex.push(read()[0]);
    }
  }
  return { ...out, lost: gl.isContextLost() };
}"""


def main() -> int:
    from camoufox.sync_api import Camoufox

    config = {f"{kind}:supportedExtensions": EXTENSIONS for kind in ("webGl", "webGl2")}
    # canvas_noise=False: the pixels are drawn, not the launcher's placeholder.
    kwargs = launch_kwargs(os="windows", config=config, canvas_noise=False, i_know_what_im_doing=True,
                           env={**os.environ, **HIDDEN})
    want = {"seen": dict.fromkeys(EXTENSIONS, 0), "lost": False, "pixel": [255, 0, 0, 255]}
    vertex = {"webgl": [], "webgl2": [0, 2]}
    failures = []
    with Camoufox(**kwargs) as browser:
        page = browser.new_page()
        page.goto("about:blank")
        for kind in ("webgl", "webgl2"):
            got = page.evaluate(PROBE, kind)
            print(f"  {kind}: {got}")
            if got != {**want, "vertex": vertex[kind]}:
                failures.append(f"{kind}: {got}, expected {want} and the vertices {vertex[kind]}")
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: a call of an extension that only the identity's card has does no harm")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
