r"""
Verify a profile draws WebGL geometry in its own places, and that nothing a page
copies, computes or asks about shows it.

Two profiles on one machine share a GPU, so stock draws the same WebGL image for
both and links them. zz-webgl-geometry-per-profile.patch moves a vertex by up to
a twelfth of a pixel, by an amount of the profile's own (aliasmode:canvasSeed).
It replaced a variation of the pixels readPixels returned, which a page found
with data it knew (a texture copied 1:1 came back changed) and passed by with a
read into a pixel buffer. With a seed:

  - random data drawn from a texture over the whole viewport, with either filter
    and with anti-aliasing, and an integer pattern from a fragment shader read
    back exactly, through readPixels and through a pixel buffer;
  - a shape on whole pixels covers those pixels and no others, with 4x
    anti-aliasing too;
  - transform feedback captures gl_Position as the shader wrote it;
  - the program lists only its own uniforms, and one that uses every uniform
    vector the context states still links;
  - a triangle inside the viewport reads the same on a second launch, and
    differently for another seed (no cross-profile link).

    python tests/patches/webgl-geometry-per-profile.py
"""

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

PROBE = """() => {
  const W = 160, H = 96, out = {};
  const open = (antialias) => { const c = document.createElement('canvas'); c.width = W; c.height = H;
    const gl = c.getContext('webgl2', { antialias, preserveDrawingBuffer: true }); if (!gl) throw new Error('no webgl2'); return gl; };
  const program = (gl, vs, fs, captured) => {
    const p = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type); gl.shaderSource(s, '#version 300 es\\n' + source); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    if (captured) gl.transformFeedbackVaryings(p, captured, gl.INTERLEAVED_ATTRIBS);
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('link: ' + gl.getProgramInfoLog(p));
    gl.useProgram(p); return p; };
  const vertices = (gl, p, values) => { gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(values), gl.STATIC_DRAW);
    const at = gl.getAttribLocation(p, 'p'); gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0); };
  const pixels = (gl) => { const p = new Uint8Array(W * H * 4); gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, p); return p; };
  const buffered = (gl) => { const p = new Uint8Array(W * H * 4); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, gl.createBuffer());
    gl.bufferData(gl.PIXEL_PACK_BUFFER, p.length, gl.STREAM_READ); gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, 0);
    gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, p); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); return p; };
  const diff = (a, b) => { let n = 0; for (let i = 0; i < a.length; i += 4) if (a[i] !== b[i] || a[i + 1] !== b[i + 1] || a[i + 2] !== b[i + 2] || a[i + 3] !== b[i + 3]) n++; return n; };
  const hash = (a) => { let h = 0x811c9dc5; for (const v of a) h = Math.imul(h ^ v, 16777619) >>> 0; return h.toString(16); };
  const QUAD = [-1, -1, 1, -1, -1, 1, 1, 1], BIG = [-1, -1, 3, -1, -1, 3];
  const VS = 'in vec2 p; out vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }';

  // Data over the whole viewport, copied and computed.
  let seed = 7; const next = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) >> 16 & 255;
  const data = new Uint8Array(W * H * 4).map((_, i) => i % 4 === 3 ? 255 : next());
  out.exact = {};
  for (const antialias of [false, true]) for (const filter of ['NEAREST', 'LINEAR']) for (const [shape, at] of [['quad', QUAD], ['triangle', BIG]]) {
    const gl = open(antialias);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, W, H, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
    for (const k of ['MIN', 'MAG']) gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${k}_FILTER`], gl[filter]);
    for (const k of ['S', 'T']) gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_WRAP_${k}`], gl.CLAMP_TO_EDGE);
    vertices(gl, program(gl, VS, 'precision highp float; in vec2 u; uniform sampler2D s; out vec4 o; void main() { o = texture(s, u); }'), at);
    gl.drawArrays(shape === 'quad' ? gl.TRIANGLE_STRIP : gl.TRIANGLES, 0, at.length / 2);
    out.exact[`${filter} ${shape}${antialias ? ' aa' : ''}`] = [diff(pixels(gl), data), diff(buffered(gl), data)];
  }
  { const gl = open(false), want = new Uint8Array(W * H * 4);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const h = (x * 73 + y * 151 + x * y * 13) & 255; want.set([h, (h * 7 + 31) & 255, (h * 29 + x) & 255, 255], (y * W + x) * 4); }
    vertices(gl, program(gl, VS, `precision highp float; precision highp int; out vec4 o; void main() { ivec2 q = ivec2(gl_FragCoord.xy);
      int h = (q.x * 73 + q.y * 151 + q.x * q.y * 13) & 255; o = vec4(h, (h * 7 + 31) & 255, (h * 29 + q.x) & 255, 255) / 255.; }`), QUAD);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); out.exact.pattern = [diff(pixels(gl), want), diff(buffered(gl), want)]; }

  // A flat shape on whole pixels, inside the viewport: 40..104 x 24..72.
  out.cover = [false, true].map((antialias) => { const gl = open(antialias);
    vertices(gl, program(gl, VS, 'precision highp float; out vec4 o; void main() { o = vec4(.2, .4, .6, 1.); }'), [-.5, -.5, .3, -.5, -.5, .5, .3, .5]);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    const want = new Uint8Array(W * H * 4);
    for (let y = 24; y < 72; y++) for (let x = 40; x < 104; x++) want.set([51, 102, 153, 255], (y * W + x) * 4);
    return diff(pixels(gl), want); });

  // What the program tells about itself.
  { const gl = open(false), at = [-.7, -.6, .4, -.26, .1, .73];
    const p = program(gl, 'in vec2 p; uniform vec2 shift; void main() { gl_Position = vec4(p + shift, 0., 1.); }', 'precision highp float; out vec4 o; void main() { o = vec4(1.); }', ['gl_Position']);
    out.uniforms = Array.from({ length: gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) }, (_, i) => gl.getActiveUniform(p, i).name);
    vertices(gl, p, at);
    const kept = gl.createBuffer(); gl.bindBufferBase(gl.TRANSFORM_FEEDBACK_BUFFER, 0, kept);
    gl.bufferData(gl.TRANSFORM_FEEDBACK_BUFFER, 48, gl.STREAM_READ);
    gl.beginTransformFeedback(gl.TRIANGLES); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.endTransformFeedback();
    const got = new Float32Array(12); gl.getBufferSubData(gl.TRANSFORM_FEEDBACK_BUFFER, 0, got);
    out.captured = Array.from(got).filter((v, i) => v !== Math.fround([at[(i >> 2) * 2], at[(i >> 2) * 2 + 1], 0, 1][i % 4])).length;
    const most = gl.getParameter(gl.MAX_VERTEX_UNIFORM_VECTORS);
    try { program(gl, `in vec2 p; uniform vec4 all[${most}]; void main() { vec4 sum = vec4(0.); for (int i = 0; i < ${most}; i++) sum += all[i]; gl_Position = vec4(p, 0., 1.) + sum; }`,
      'precision highp float; out vec4 o; void main() { o = vec4(1.); }'); out.most = 'linked'; } catch (e) { out.most = String(e); } }

  // A shaded triangle inside the viewport, moved from draw to draw by nothing.
  { const gl = open(true), p = program(gl, VS, 'precision highp float; in vec2 u; out vec4 o; void main() { o = vec4(u, .5, 1.); }');
    vertices(gl, p, [-.2, -.9, .4, -.26, 0, .732134444]);
    const draw = () => { gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3); return pixels(gl); };
    const first = draw(); out.again = [diff(draw(), first), diff(buffered(gl), first)]; out.hash = hash(first);
    let drawn = 0; for (let i = 3; i < first.length; i += 4) if (first[i]) drawn++; out.drawn = drawn; }
  return out;
}"""


def with_seed(options: dict, seed: int) -> dict:
    """The same identity with another canvas seed."""
    options = copy.deepcopy(options)
    env = options["env"]
    keys = sorted((k for k in env if k.startswith("CAMOU_CONFIG_")), key=lambda k: int(k.rsplit("_", 1)[1]))
    config = json.loads("".join(env.pop(k) for k in keys))
    config["aliasmode:canvasSeed"] = seed
    env["CAMOU_CONFIG_1"] = json.dumps(config)
    return options


def probe(options: dict) -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.firefox.launch(**options)
        try:
            page = browser.new_page()
            page.goto("data:text/html,<!doctype html><title>webgl</title>")
            return page.evaluate(PROBE)
        finally:
            browser.close()


def main() -> int:
    from camoufox.utils import launch_options
    host = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    options = launch_options(**launch_kwargs(os=host, config={"aliasmode:canvasSeed": 1234567}, i_know_what_im_doing=True))
    first, second = probe(options), probe(options)
    other = probe(with_seed(options, 7654321))
    print(f"  seed 1234567, launch 1: {json.dumps(first)}")
    print(f"  seed 1234567, launch 2: triangle {second['hash']}")
    print(f"  seed 7654321          : triangle {other['hash']}")
    failures = []
    for run in (first, other):
        changed = {name: counts for name, counts in run["exact"].items() if any(counts)}
        if changed:
            failures.append(f"known data read back changed (readPixels, pixel buffer): {changed}")
        if any(run["cover"]):
            failures.append(f"a shape on whole pixels covers others (plain, anti-aliased): {run['cover']}")
        if run["uniforms"] != ["shift"]:
            failures.append(f"the program lists other uniforms than its own: {run['uniforms']}")
        if run["captured"]:
            failures.append(f"{run['captured']} captured gl_Position values differ from what the shader wrote")
        if run["most"] != "linked":
            failures.append(f"a program with every uniform vector the context states fails: {run['most']}")
        if any(run["again"]) or not run["drawn"]:
            failures.append(f"a triangle reads back differently (drawn again, pixel buffer): {run['again']}, {run['drawn']} px drawn")
    if first["hash"] != second["hash"]:
        failures.append("the same seed drew another triangle on its second launch")
    if first["hash"] == other["hash"]:
        failures.append("two seeds draw the same triangle: profiles are linkable")
    print()
    if failures:
        for f in sorted(set(failures)):
            print(f"FAIL: {f}")
        return 1
    print("PASS: geometry lands in the profile's own places, and data over the viewport comes back as written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
