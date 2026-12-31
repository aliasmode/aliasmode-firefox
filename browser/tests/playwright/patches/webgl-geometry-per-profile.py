r"""
Verify a profile draws WebGL geometry in its own places, and that nothing a page
copies, computes or asks about shows it.

Two profiles on one machine share a GPU, so stock draws the same WebGL image for
both and links them. zz-webgl-geometry-per-profile.patch moves a vertex by up to
an eighth of a pixel, by an amount of the profile's own (aliasmode:canvasSeed).
It replaced a variation of the pixels readPixels returned, which a page found
with data it knew (a texture copied 1:1 came back changed) and passed by with a
read into a pixel buffer. With a seed:

  - random data drawn from a texture over the whole viewport, with either filter
    and with anti-aliasing, and an integer pattern from a fragment shader read
    back exactly, through readPixels and through a pixel buffer;
  - tiles, a part of a texture, and shapes whose corners lie on whole or half
    pixels are drawn as without a seed, one shape at two places a whole number
    of pixels apart is one picture, and so are two triangles in one call, in two
    calls and as one instance;
  - transform feedback captures gl_Position as the shader wrote it;
  - the program lists only its own uniforms, a uniform block names its own
    members (with ANGLE it named the next uniform of each), and a program that
    uses every uniform vector the context states still links;
  - the scenes fingerprint pages draw, and one in perspective, read the same on a
    second launch and differently for another seed (no cross-profile link);
  - a picture of a few pixels, where one pixel is many levels of colour, stays
    within the rounding of two machines.

With aliasmode:exactGeometry every picture is the one of the profile without a
seed, whatever its seed.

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

  // Shapes on the pixel grid, as every machine draws them.
  const scene = (w, h, antialias, vs, fs, points, mode, texture) => {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const gl = c.getContext('webgl2', { antialias, preserveDrawingBuffer: true }), p = program(gl, vs, fs);
    if (texture) { gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, W, H, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
      for (const k of ['MIN', 'MAG']) gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${k}_FILTER`], gl.LINEAR); }
    vertices(gl, p, points); gl.drawArrays(gl[mode], 0, points.length / 2);
    const o = new Uint8Array(w * h * 4); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, o); return o; };
  const at = (w, h, places) => places.map((v, i) => i % 2 ? v / h * 2 - 1 : v / w * 2 - 1);
  const box = (x0, y0, x1, y1) => [x0, y0, x1, y0, x0, y1, x0, y1, x1, y0, x1, y1];
  const FLAT = 'precision highp float; out vec4 o; void main() { o = vec4(.2, .4, .6, 1.); }';
  const COLOURS = 'precision highp float; in vec2 u; out vec4 o; void main() { o = vec4(u, .5, 1.); }';
  const COPY = 'precision highp float; in vec2 u; uniform sampler2D s; out vec4 o; void main() { o = texture(s, u); }';
  out.grid = {};
  for (const antialias of [false, true]) {
    const aa = antialias ? ' aa' : '', drawn = (name, w, h, fs, points, texture) => { out.grid[name + aa] = hash(scene(w, h, antialias, VS, fs, at(w, h, points), 'TRIANGLES', texture)); };
    drawn('tiles', W, H, COPY, [0, 1, 2, 3, 4, 5, 6, 7].flatMap((i) => box(i % 4 * 40, (i >> 2) * 48, i % 4 * 40 + 40, (i >> 2) * 48 + 48)), true);
    drawn('part of a texture', W, H, COPY, box(37, 21, 101, 69), true);
    drawn('whole pixels', W, H, COLOURS, box(40, 24, 104, 72));
    drawn('half pixels', W, H, COLOURS, box(20.5, 10.5, 90.5, 60.5));
    drawn('rows through pixel centres', 300, 150, FLAT, box(15, 7.5, 285, 142.5));
    drawn('diagonals', W, H, FLAT, [16, 16, 80, 16, 16, 80, 90, 90, 150, 90, 90, 30]);
  }
  out.moved = [false, true].map((antialias) => { const [a, b] = [[5, 3], [78, 41]].map(([x, y]) => {
    const o = scene(W, H, antialias, `in vec2 p; out vec2 u; void main() { u = p / 48.; gl_Position = vec4((p + vec2(${x}., ${y}.)) / vec2(80., 48.) - 1., 0., 1.); }`, COLOURS,
      [3.3, 2.71, 40.62, 9.12, 17.9, 37.45, 17.9, 37.45, 40.62, 9.12, 44.2, 44.9], 'TRIANGLES');
    return Array.from({ length: 48 }, (_, i) => Array.from(o.subarray(((y + i) * W + x) * 4, ((y + i) * W + x + 48) * 4))).flat(); });
    return diff(a, b); });

  // Two triangles in one call, in two calls, and as one instance.
  out.calls = Object.fromEntries([false, true].flatMap((antialias) => [
    ['between pixels', [-.9, -.8, .7, -.6, -.2, .9, .9, .9, .8, -.5, .1, .8]],
    ['on whole pixels', at(W, H, [16, 16, 80, 16, 16, 80, 90, 90, 150, 90, 90, 30])],
  ].map(([name, points]) => {
    const [one, two, instance] = [
      (gl) => gl.drawArrays(gl.TRIANGLES, 0, 6),
      (gl) => { gl.drawArrays(gl.TRIANGLES, 0, 3); gl.drawArrays(gl.TRIANGLES, 3, 3); },
      (gl) => gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, 1),
    ].map((draw) => { const gl = open(antialias); vertices(gl, program(gl, VS, COLOURS), points); draw(gl); return pixels(gl); });
    return [name + (antialias ? ' aa' : ''), diff(one, two) + diff(one, instance)];
  })));

  // The scenes of FingerprintJS, CreepJS and BrowserScan, a fan, and one in perspective.
  const POINTS = [-.2, -.9, .4, -.26, 0, .732134444], LINES = [-.9, -.7, .8, -.7, 0, .5], turn = (i) => [.5 * Math.cos(i / 9), .5 * Math.sin(i / 9)];
  const SOLID = 'in vec2 p; out vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p.x * 1.2, p.y * 2.4 + .1, .9, 1.9 + p.x * .7); }';
  const scenes = () => Object.fromEntries([['triangle', 300, 150, VS, POINTS, 'TRIANGLE_STRIP'], ['lines', 300, 150, VS, LINES, 'LINE_LOOP'], ['strip', 300, 150, VS, LINES, 'TRIANGLE_STRIP'],
    ['triangle on whole pixels', 300, 300, VS, [-.2, -.9, .4, -.26, 0, .8], 'TRIANGLE_STRIP'], ['fan', 256, 128, VS, [0, 0, ...[...Array(60).keys()].flatMap(turn)], 'TRIANGLE_FAN'],
    ['perspective', 256, 256, SOLID, QUAD.map((v) => v * .6), 'TRIANGLE_STRIP']].map(([name, w, h, vs, points, mode]) => [name, hash(scene(w, h, true, vs, COLOURS, points, mode))]));
  out.scenes = scenes(); out.again = scenes();
  // The red of one triangle over a small viewport, with a corner that moves.
  out.small = Object.fromEntries([4, 8].map((size) => [size, Array.from(
    scene(size, size, false, VS, COLOURS, [-5, 0, 3, -7, 3, 7], 'TRIANGLES')).filter((_, i) => i % 4 === 0)]));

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
    const q = program(gl, 'in vec2 p; uniform vec2 shift; uniform One { vec4 a; vec4 b; }; uniform Two { vec4 c; }; void main() { gl_Position = vec4(p + shift, 0., 1.) + a + b + c; }',
      'precision highp float; out vec4 o; void main() { o = vec4(1.); }');
    out.members = Object.fromEntries(['One', 'Two'].map((name) => { const block = gl.getUniformBlockIndex(q, name);
      return [name, Array.from(gl.getActiveUniformBlockParameter(q, block, gl.UNIFORM_BLOCK_ACTIVE_UNIFORM_INDICES), (i) => gl.getActiveUniform(q, i)?.name).sort()]; }));
    const most = gl.getParameter(gl.MAX_VERTEX_UNIFORM_VECTORS);
    try { program(gl, `in vec2 p; uniform vec4 all[${most}]; void main() { vec4 sum = vec4(0.); for (int i = 0; i < ${most}; i++) sum += all[i]; gl_Position = vec4(p, 0., 1.) + sum; }`,
      'precision highp float; out vec4 o; void main() { o = vec4(1.); }'); out.most = 'linked'; } catch (e) { out.most = String(e); } }

  return JSON.stringify(out);
}"""


def with_seed(options: dict, seed: int | None, **more) -> dict:
    """The same identity with another canvas seed, or none."""
    options = copy.deepcopy(options)
    env = options["env"]
    keys = sorted((k for k in env if k.startswith("CAMOU_CONFIG_")), key=lambda k: int(k.rsplit("_", 1)[1]))
    config = json.loads("".join(env.pop(k) for k in keys))
    config.pop("aliasmode:canvasSeed")
    config.update(more)
    if seed is not None:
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
            # In the page's world: Playwright's own cannot read a Uint32Array of the page.
            return json.loads(page.evaluate("mw:" + PROBE))
        finally:
            browser.close()


def main() -> int:
    from camoufox.utils import launch_options
    host = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    options = launch_options(**launch_kwargs(os=host, config={"aliasmode:canvasSeed": 1234567}, i_know_what_im_doing=True, canvas_noise=False,
                                             main_world_eval=True))
    first, second = probe(options), probe(options)
    other, none = probe(with_seed(options, 7654321)), probe(with_seed(options, None))
    exact = probe(with_seed(options, 1234567, **{"aliasmode:exactGeometry": True}))
    print(f"  seed 1234567: {json.dumps(first)}")
    print(f"  seed 7654321: {json.dumps(other['scenes'])}")
    print(f"  no seed     : {json.dumps(none)}")
    failures = []
    for run in (first, other):
        # Apple's software renderer blends the neighbours of a smooth, anti-aliased picture without a seed too.
        changed = {name: counts for name, counts in run["exact"].items() if counts != none["exact"][name]}
        if changed:
            failures.append(f"known data read back changed (readPixels, pixel buffer): {changed}")
        changed = [name for name, value in run["grid"].items() if value != none["grid"][name]]
        if changed:
            failures.append(f"shapes on the pixel grid are not drawn as without a seed: {changed}")
        changed = {name: count for name, count in run["calls"].items() if count}
        if changed:
            failures.append(f"two triangles are another picture in two calls, or as an instance: {changed}")
        # A renderer without a graphics card may round one pixel by its place.
        if any(count > base + 1 for count, base in zip(run["moved"], none["moved"])):
            failures.append(f"one shape at two places is two pictures (plain, anti-aliased): {run['moved']} px")
        if run["uniforms"] != ["shift"]:
            failures.append(f"the program lists other uniforms than its own: {run['uniforms']}")
        if run["members"] != {"One": ["a", "b"], "Two": ["c"]}:
            failures.append(f"a uniform block names uniforms that are not its members: {run['members']}")
        if run["captured"]:
            failures.append(f"{run['captured']} captured gl_Position values differ from what the shader wrote")
        if run["most"] != "linked":
            failures.append(f"a program with every uniform vector the context states fails: {run['most']}")
        far = {size: max(abs(a - b) for a, b in zip(red, none["small"][size])) for size, red in run["small"].items()}
        if max(far.values()) > 1:
            failures.append(f"a small picture is further from the one without a seed than a rounding: {far} levels")
        if run["again"] != run["scenes"]:
            failures.append(f"a scene drawn again reads back differently: {run['scenes']}, {run['again']}")
    changed = [name for name in none if exact[name] != none[name]]
    if changed:
        failures.append(f"with aliasmode:exactGeometry these are not as without a seed: {changed}")
    if first["scenes"] != second["scenes"]:
        failures.append(f"the same seed draws other scenes on its second launch: {second['scenes']}")
    for name in first["scenes"]:
        if len({run["scenes"][name] for run in (first, other, none)}) != 3:
            failures.append(f"two seeds, or a seed and none, draw the same {name}: profiles are linkable")
    print()
    if failures:
        for f in sorted(set(failures)):
            print(f"FAIL: {f}")
        return 1
    print("PASS: geometry lands in the profile's own places, and what every machine draws alike stays exact.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
