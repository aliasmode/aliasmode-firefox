"""
A stated WebGL limit reads as stated, and a page that tries it gets no error.

webgl-stated-limits.patch binds an identity's webGl2:parameters limits where
the WebGL context runs. Hardware below a stated size limit keeps its own, so
that storage at the reported size succeeds. Sample counts and the viewport are
the stated GPU's on every host, because the host can stand in for them: a
driver clamps a viewport, and a renderbuffer takes the nearest count the host
has. Before, a Windows identity on a Mac or on Linux llvmpipe read MAX_SAMPLES
4 and the counts [4] or [4, 2] next to a Direct3D renderer, where every card
lists [8, 4, 2, 1] or more. A program that uses more than the stated GPU has
does not link, with the log of ANGLE: before, a Windows identity on Linux linked
17 textures, 13 uniform blocks and 1025 vectors next to limits of 16, 12 and
1024, compiled a texel offset of 8 next to a limit of 7, and gave the log of
Mesa where Mesa has no more itself. A uniform block binds at the alignment that
the page reads: before, a macOS identity on Windows read 16, where Direct3D
refuses less than 256. The constants of a shader are the numbers that the page
reads: before, a Windows identity on a Mac read 4096 vertex vectors, and
gl_MaxVertexUniformVectors was 1024.

Values that only the driver of the host decided follow the claimed OS too: a new
context has 32-bit stencil masks with ANGLE (Mesa: 8 bits), Direct3D has four
views, Microsoft's software renderer keeps antialiasing for a card of another
OS, and ANGLE states 5, 6 and 5 bits for RGB565 and reads RGB8 and a canvas
without alpha as RGBA (desktop OpenGL: 8 bits each, and RGB). Only desktop OpenGL
lists sample counts for DEPTH_STENCIL, which has no size, and Direct3D refuses
the question. Only Direct3D has remarks on a good shader and a good program. Too
many uniform blocks fail when the shader is compiled, on every OS and also the
ones that the shader does not use.

Checks (headless), on launches that state a GeForce GTX 980 on Linux (32
samples, sizes of 32768), an Apple M1 on macOS (4 samples, sizes of 8192) and a
GeForce GTX 980 on Windows (8 samples): RGBA8 lists every power of two from MAX_SAMPLES
down to 2, or to 1 with Direct3D; each count allocates and reads back, on the
renderbuffer and on its framebuffer, and one above the largest fails; one
sample draws two shades and more draw edges; MAX_VIEWPORT_DIMS and the vertex
vectors read as stated, four components to a vector; storage at a reported
size succeeds while one above it fails; a uniform block binds at the alignment;
each constant of a shader is the limit that the page reads; and on the Windows
launch, whose limits every host reaches, a program links and
a buffer binds at a limit and not beyond. On Linux a Linux launch keeps the log
of the driver.
Every launch starts with the stencil masks of its card's driver (the Linux one
states NVIDIA's: 32 bits, also where Mesa draws) and reads back the masks a page
sets; a Windows or macOS launch on another OS has ANGLE's colour bits. Every
launch reads three colours into memory and into a buffer, or is refused, as its
OS does, and has that OS's answer for DEPTH_STENCIL; away from its OS a launch
has no remarks of this computer's driver.

    python browser/tests/playwright/patches/webgl-stated-limits.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

MAX_SAMPLES, MAX_RENDERBUFFER_SIZE, MAX_TEXTURE_SIZE = 0x8D57, 0x84E8, 0x0D33
MAX_VIEWPORT_DIMS, MAX_VERTEX_UNIFORM_VECTORS, MAX_VERTEX_UNIFORM_COMPONENTS = 0x0D3A, 0x8DFB, 0x8B4A
MAX_UNIFORM_BUFFER_BINDINGS, UNIFORM_BUFFER_OFFSET_ALIGNMENT = 0x8A2F, 0x8A34
MIN_PROGRAM_TEXEL_OFFSET, MAX_PROGRAM_TEXEL_OFFSET = 0x8904, 0x8905
MAX_FRAGMENT_UNIFORM_VECTORS, MAX_FRAGMENT_UNIFORM_COMPONENTS, MAX_UNIFORM_BLOCK_SIZE = 0x8DFD, 0x8B49, 0x8A30
# What a program may use with Direct3D 11 (the block size is a Mac's), and the log of ANGLE for one more.
BLOCKS = ("Must have a compiled {} shader attached:\nSHADER_INFO_LOG:\n"
          "ERROR: 0:2: '' : uniform block count greater than per stage maximum uniform blocks\n")
PROGRAMS = {
    "MAX_VERTEX_TEXTURE_IMAGE_UNITS": (0x8B4C, 16, "VERTEX shader texture image units count exceeds MAX_VERTEX_TEXTURE_IMAGE_UNITS(16)\n"),
    "MAX_TEXTURE_IMAGE_UNITS": (0x8872, 16, "FRAGMENT shader texture image units count exceeds MAX_TEXTURE_IMAGE_UNITS(16)\n"),
    "MAX_VERTEX_UNIFORM_BLOCKS": (0x8A2B, 12, BLOCKS.format("vertex")),
    "MAX_FRAGMENT_UNIFORM_BLOCKS": (0x8A2D, 12, BLOCKS.format("fragment")),
    "MAX_FRAGMENT_UNIFORM_VECTORS": (MAX_FRAGMENT_UNIFORM_VECTORS, 1024,
                                     "FRAGMENT shader uniforms count exceeds MAX_FRAGMENT_UNIFORM_VECTORS(1024)\n"),
    "MAX_UNIFORM_BLOCK_SIZE": (MAX_UNIFORM_BLOCK_SIZE, 16384, "Size of uniform block webgl_e37538215d83cd1f in VERTEX shader exceeds "
                                              "GL_MAX_UNIFORM_BLOCK_SIZE (16384)\n"),
}
INVALID_ENUM, INVALID_VALUE, INVALID_OPERATION, STENCIL_WRITEMASK = 0x0500, 0x0501, 0x0502, 0x0B98
RGB, RGBA = 0x1907, 0x1908
# Two rows of two pixels of three colours, at the alignment of four bytes that a context starts with.
THREE = [51, 102, 153, 51, 102, 153, 0, 0] * 2
HOST = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")

PROBE = """() => {
  const gl = document.createElement('canvas').getContext('webgl2');
  if (!gl) return JSON.stringify({ error: 'no webgl2' });
  const error = (call) => { while (gl.getError()); call(); return gl.getError(); };
  const make = (type, text) => { const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s); return s; };
  const masks = () => [gl.STENCIL_WRITEMASK, gl.STENCIL_BACK_WRITEMASK, gl.STENCIL_VALUE_MASK, gl.STENCIL_BACK_VALUE_MASK]
    .map(name => gl.getParameter(name));
  const views = gl.getExtension('OVR_multiview2');
  const start = { masks: masks(), antialias: gl.getContextAttributes().antialias, views: views && gl.getParameter(views.MAX_VIEWS_OVR) };
  gl.stencilMask(15); gl.stencilFunc(gl.ALWAYS, 0, 60);
  start.set = masks();
  gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer());
  gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGB565, 4, 4);
  start.bits = ['RED', 'GREEN', 'BLUE', 'ALPHA'].map(c => gl.getRenderbufferParameter(gl.RENDERBUFFER, gl[`RENDERBUFFER_${c}_SIZE`]));
  gl.bindFramebuffer(gl.FRAMEBUFFER, gl.createFramebuffer());
  gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGB8, 4, 4);
  gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, gl.getParameter(gl.RENDERBUFFER_BINDING));
  const three = (gl) => {
    gl.clearColor(0.2, 0.4, 0.6, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    const memory = new Uint8Array(16), buffer = new Uint8Array(16);
    while (gl.getError());
    gl.readPixels(0, 0, 2, 2, gl.RGB, gl.UNSIGNED_BYTE, memory);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, gl.createBuffer());
    gl.bufferData(gl.PIXEL_PACK_BUFFER, 16, gl.STREAM_READ);
    gl.readPixels(0, 0, 2, 2, gl.RGB, gl.UNSIGNED_BYTE, 0);
    gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, buffer);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    return [gl.getParameter(gl.IMPLEMENTATION_COLOR_READ_FORMAT), gl.getError(), Array.from(memory), Array.from(buffer)];
  };
  start.read = [three(gl), three(document.createElement('canvas').getContext('webgl2', { alpha: false }))];
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  while (gl.getError());
  start.unsized = [Array.from(gl.getInternalformatParameter(gl.RENDERBUFFER, gl.DEPTH_STENCIL, gl.SAMPLES)), gl.getError()];
  const p = gl.createProgram();
  gl.attachShader(p, make(gl.VERTEX_SHADER, `#version 300 es
    void main() { gl_Position = vec4(vec2[3](vec2(-0.9, -0.8), vec2(0.8, -0.7), vec2(0.1, 0.9))[gl_VertexID], 0.0, 1.0); }`));
  gl.attachShader(p, make(gl.FRAGMENT_SHADER, `#version 300 es
    precision mediump float; out vec4 c; void main() { c = vec4(1.0); }`));
  gl.linkProgram(p); gl.useProgram(p); gl.viewport(0, 0, 32, 32);

  const remarked = make(gl.FRAGMENT_SHADER, `#version 300 es
    precision highp float; uniform int n; out vec4 c;
    void main() { float z = 0.0; c = vec4(1.0 / z, gl_FragCoord.x / z, 0.0, 1.0);
      switch (n) { case 0: c.x = 2.0; case 1: c.y = 3.0; default: c.z = 1.0; } }`);
  const good = gl.createProgram();
  gl.attachShader(good, make(gl.VERTEX_SHADER, `#version 300 es
    void main() { gl_Position = vec4(0.0, 0.0, 0.0, 1.0); }`));
  gl.attachShader(good, remarked); gl.linkProgram(good);
  start.links = gl.getProgramParameter(good, gl.LINK_STATUS);
  start.remarks = [gl.getShaderInfoLog(remarked), gl.getProgramInfoLog(good)];

  const samples = (n) => error(() => gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, gl.RGBA8, 32, 32));
  const drawn = (n) => {
    const source = gl.createFramebuffer(), target = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, source);
    gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer());
    const at = samples(n);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, gl.getParameter(gl.RENDERBUFFER_BINDING));
    const of = [gl.getRenderbufferParameter(gl.RENDERBUFFER, gl.RENDERBUFFER_SAMPLES), gl.getParameter(gl.SAMPLES)];
    gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindFramebuffer(gl.FRAMEBUFFER, target);
    gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer());
    gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA8, 32, 32);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, gl.getParameter(gl.RENDERBUFFER_BINDING));
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, source);
    gl.blitFramebuffer(0, 0, 32, 32, 0, 0, 32, 32, gl.COLOR_BUFFER_BIT, gl.NEAREST);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, target);
    const pixels = new Uint8Array(32 * 32 * 4);
    gl.readPixels(0, 0, 32, 32, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { at, of, shades: new Set(pixels.filter((_, i) => i % 4 === 0)).size };
  };
  const counts = Array.from(gl.getInternalformatParameter(gl.RENDERBUFFER, gl.RGBA8, gl.SAMPLES));
  const out = { start, counts, drawn: Object.fromEntries([...counts, 3].map(n => [n, drawn(n)])) };

  gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer());
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  const renderbuffer = (n) => error(() => gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA4, n, 1));
  const texture = (n) => error(() => gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, n, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, null));
  out.viewport = Array.from(gl.getParameter(gl.MAX_VIEWPORT_DIMS));
  out.vectors = [gl.getParameter(gl.MAX_VERTEX_UNIFORM_VECTORS), gl.getParameter(gl.MAX_VERTEX_UNIFORM_COMPONENTS)];
  for (const [name, allocate] of [['MAX_SAMPLES', samples], ['MAX_RENDERBUFFER_SIZE', renderbuffer],
                                  ['MAX_TEXTURE_SIZE', texture]]) {
    const limit = gl.getParameter(gl[name]);
    out[name] = { limit, at: allocate(limit), above: allocate(limit + 1) };
  }

  const link = (vertex, fragment) => {
    const program = gl.createProgram();
    gl.attachShader(program, make(gl.VERTEX_SHADER, '#version 300 es\\n' + vertex));
    gl.attachShader(program, make(gl.FRAGMENT_SHADER, '#version 300 es\\nprecision highp float;' + fragment));
    gl.linkProgram(program);
    return [gl.getProgramParameter(program, gl.LINK_STATUS), gl.getProgramInfoLog(program)];
  };
  const list = (n, text, between) => Array.from({ length: n }, (_, i) => text(i)).join(between);
  const textures = (n) => [list(n, i => `uniform sampler2D s${i};`, ''), list(n, i => `texture(s${i}, vec2(0.0))`, '+')];
  const blocks = (n) => [list(n, i => `uniform B${i} { vec4 b${i}; };`, ''), list(n, i => `b${i}`, '+')];
  const block = (size) => [`uniform B { vec4 b[${Math.ceil(size / 16)}]; };`, 'b[gl_VertexID]'];
  const inVertex = ([uniforms, sum]) => link(`${uniforms} void main() { gl_Position = ${sum}; }`, 'out vec4 c; void main() { c = vec4(1.0); }');
  const inFragment = ([uniforms, sum]) => link('void main() { gl_Position = vec4(0.0); }', `${uniforms} out vec4 c; void main() { c = ${sum}; }`);
  out.programs = {};
  for (const [name, use] of [
    ['MAX_VERTEX_TEXTURE_IMAGE_UNITS', n => inVertex(textures(n))], ['MAX_TEXTURE_IMAGE_UNITS', n => inFragment(textures(n))],
    ['MAX_VERTEX_UNIFORM_BLOCKS', n => inVertex(blocks(n))], ['MAX_FRAGMENT_UNIFORM_BLOCKS', n => inFragment(blocks(n))],
    ['MAX_FRAGMENT_UNIFORM_VECTORS', n => inFragment([`uniform int i; uniform float u[${n - 1}];`, 'vec4(u[i])'])],
    ['MAX_UNIFORM_BLOCK_SIZE', n => inVertex(block(n))]]) {
    const limit = gl.getParameter(gl[name]);
    // Eight times the limit is more than the driver of any host has. Of blocks and vectors it does not compile.
    out.programs[name] = [limit, use(limit)[0], ...use(limit + 1), ...(/BLOCKS|VECTORS/.test(name) ? [] : use(limit * 8))];
  }
  const bind = (index) => error(() => gl.bindBufferBase(gl.UNIFORM_BUFFER, index, gl.createBuffer()));
  const bindings = gl.getParameter(gl.MAX_UNIFORM_BUFFER_BINDINGS);
  out.bindings = [bindings, bind(bindings - 1), bind(bindings)];
  const offset = (texels) => inFragment(['uniform sampler2D s;', `textureOffset(s, vec2(0.0), ivec2(${texels}, 0))`])[0];
  out.offsets = [gl.MIN_PROGRAM_TEXEL_OFFSET, gl.MAX_PROGRAM_TEXEL_OFFSET].map(name => {
    const limit = gl.getParameter(name);
    return [limit, offset(limit), offset(limit + Math.sign(limit))];
  });
  gl.bindBuffer(gl.UNIFORM_BUFFER, gl.createBuffer());
  gl.bufferData(gl.UNIFORM_BUFFER, 1024, gl.STATIC_DRAW);
  const range = (start) => error(() => gl.bindBufferRange(gl.UNIFORM_BUFFER, 0, gl.getParameter(gl.UNIFORM_BUFFER_BINDING), start, 256));
  const alignment = gl.getParameter(gl.UNIFORM_BUFFER_OFFSET_ALIGNMENT);
  out.alignment = [alignment, range(alignment), range(alignment / 2)];
  // An array has an element when the shader's constant is the number that the page reads.
  out.constants = [
    ['VertexAttribs', 'MAX_VERTEX_ATTRIBS'], ['VertexUniformVectors', 'MAX_VERTEX_UNIFORM_VECTORS'],
    ['VertexOutputVectors', 'MAX_VERTEX_OUTPUT_COMPONENTS', 4], ['FragmentInputVectors', 'MAX_FRAGMENT_INPUT_COMPONENTS', 4],
    ['VertexTextureImageUnits', 'MAX_VERTEX_TEXTURE_IMAGE_UNITS'], ['CombinedTextureImageUnits', 'MAX_COMBINED_TEXTURE_IMAGE_UNITS'],
    ['TextureImageUnits', 'MAX_TEXTURE_IMAGE_UNITS'], ['FragmentUniformVectors', 'MAX_FRAGMENT_UNIFORM_VECTORS'],
    ['DrawBuffers', 'MAX_DRAW_BUFFERS'], ['ProgramTexelOffset', 'MAX_PROGRAM_TEXEL_OFFSET'],
  ].filter(([name, limit, components = 1]) =>
    !inFragment([`const int n = gl_Max${name} == ${gl.getParameter(gl[limit]) / components} ? 1 : 0;`, 'vec4(float[n](1.0)[0])'])[0])
    .map(([name]) => `gl_Max${name}`);
  return JSON.stringify(out);
}"""


def stated(samples, size, viewport, vectors):
    return {MAX_SAMPLES: samples, MAX_RENDERBUFFER_SIZE: size, MAX_TEXTURE_SIZE: size,
            MAX_VIEWPORT_DIMS: [viewport, viewport], MAX_VERTEX_UNIFORM_VECTORS: vectors,
            MAX_VERTEX_UNIFORM_COMPONENTS: vectors * 4}


# The OS, the stated limits, the smallest sample count of that OS's drivers, and
# whether every host has the stated sizes (each desktop GPU has 8192).
LAUNCHES = (
    ("GeForce GTX 980 (Linux)", "linux", stated(32, 32768, 32768, 4096)
     | {MAX_FRAGMENT_UNIFORM_VECTORS: 4096, MAX_FRAGMENT_UNIFORM_COMPONENTS: 16384, MAX_UNIFORM_BLOCK_SIZE: 65536,
        STENCIL_WRITEMASK: 0xFFFFFFFF}, 2, False),
    ("Apple M1", "macos", stated(4, 8192, 16384, 1024) | {UNIFORM_BUFFER_OFFSET_ALIGNMENT: 16}, 2, True),
    ("GeForce GTX 980 (Windows)", "windows", stated(8, 16384, 32767, 4095) | {MAX_UNIFORM_BUFFER_BINDINGS: 24}
     | {MIN_PROGRAM_TEXEL_OFFSET: -8, MAX_PROGRAM_TEXEL_OFFSET: 7, UNIFORM_BUFFER_OFFSET_ALIGNMENT: 256}
     | {pname: limit for pname, limit, _ in PROGRAMS.values()}, 1, False),
)
ERRORS = {"MAX_SAMPLES": INVALID_OPERATION, "MAX_RENDERBUFFER_SIZE": INVALID_VALUE, "MAX_TEXTURE_SIZE": INVALID_VALUE}
PNAMES = {"MAX_SAMPLES": MAX_SAMPLES, "MAX_RENDERBUFFER_SIZE": MAX_RENDERBUFFER_SIZE, "MAX_TEXTURE_SIZE": MAX_TEXTURE_SIZE}


def check(label, os_name, limits, smallest, every_host, got):
    if "error" in got:
        return [f"{label}: {got['error']}"]
    errors = []
    start = got["start"]
    print(f"  {label} new context: {start}")
    if start["set"] != [15, 15, 60, 60]:
        errors.append(f"{label}: stencil masks set to 15 and 60 read {start['set']}")
    if start["masks"] != [0xFFFFFFFF] * 4:
        errors.append(f"{label}: a new context has the stencil masks {start['masks']}")
    read = [RGB, 0, THREE, THREE] if os_name == "linux" else [RGBA, INVALID_OPERATION, [0] * 16, [0] * 16]
    if start["read"] != [read, read]:
        errors.append(f"{label}: three colours of a renderbuffer and of a canvas without alpha read {start['read']}")
    unsized = {"linux": [got["counts"], 0], "macos": [[], 0], "windows": [[], INVALID_ENUM]}[os_name]
    if start["unsized"] != unsized:
        errors.append(f"{label}: DEPTH_STENCIL lists {start['unsized']}, expected {unsized}")
    # On Windows the Windows launch shows that the shader and the program get remarks at all.
    if not start["links"] or [bool(text) for text in start["remarks"]] != [os_name == HOST == "windows"] * 2:
        errors.append(f"{label}: a good shader and a good program have the remarks {start['remarks']}")
    if os_name != HOST:
        if not start["antialias"]:
            errors.append(f"{label}: a canvas is not antialiased")
        if os_name != "linux" and start["bits"] != [5, 6, 5, 0]:
            errors.append(f"{label}: RGB565 has {start['bits']} bits")
        if os_name == "windows" and start["views"] != 4:
            errors.append(f"{label} MAX_VIEWS_OVR: {start['views']}, Direct3D has 4")
    for name, pname in PNAMES.items():
        g, want = got[name], limits[pname]
        print(f"  {label} {name}: {g['limit']} (stated {want}), at it {g['at']:#x}, above it {g['above']:#x}")
        exact = every_host or name == "MAX_SAMPLES"
        if g["limit"] > want or (exact and g["limit"] != want):
            errors.append(f"{label} {name}: {g['limit']}, stated {want}")
        if g["at"]:
            errors.append(f"{label} {name}: allocation at the reported {g['limit']} fails with {g['at']:#x}")
        if g["above"] != ERRORS[name]:
            errors.append(f"{label} {name}: allocation above {g['limit']} gives {g['above']:#x}, "
                          f"a GPU gives {ERRORS[name]:#x}")

    want = [limits[MAX_SAMPLES]]
    while want[-1] > smallest:
        want.append(want[-1] // 2)
    print(f"  {label} RGBA8 sample counts: {got['counts']}, drawn {got['drawn']}")
    if got["counts"] != want:
        errors.append(f"{label}: RGBA8 lists {got['counts']}, that GPU lists {want}")
    for asked, g in got["drawn"].items():
        count = next(n for n in reversed(want) if n >= int(asked))
        if g["at"] or g["of"] != [count, count]:
            errors.append(f"{label}: {asked} samples read back as {g['of']} (error {g['at']:#x}), expected {count}")
        if (g["shades"] == 2) != (count == 1):
            errors.append(f"{label}: a triangle with {asked} samples has {g['shades']} shades")

    vectors = limits[MAX_VERTEX_UNIFORM_VECTORS]
    print(f"  {label} MAX_VIEWPORT_DIMS {got['viewport']}, vertex vectors and components {got['vectors']}")
    if got["viewport"] != limits[MAX_VIEWPORT_DIMS]:
        errors.append(f"{label} MAX_VIEWPORT_DIMS: {got['viewport']}, stated {limits[MAX_VIEWPORT_DIMS]}")
    if got["vectors"] != [vectors, vectors * 4]:
        errors.append(f"{label} vertex vectors and components: {got['vectors']}, stated {[vectors, vectors * 4]}")

    alignment, at, between = got["alignment"]
    print(f"  {label} uniform blocks bind every {alignment} bytes, texel offsets {got['offsets']}")
    if alignment < limits.get(UNIFORM_BUFFER_OFFSET_ALIGNMENT, 1) or at or between != INVALID_VALUE:
        errors.append(f"{label} UNIFORM_BUFFER_OFFSET_ALIGNMENT {alignment}: errors {at:#x} at it, {between:#x} at half of it")
    if MIN_PROGRAM_TEXEL_OFFSET in limits and got["offsets"] != [[-8, True, False], [7, True, False]]:
        errors.append(f"{label} texel offsets: {got['offsets']}")
    if got["constants"]:
        errors.append(f"{label}: a shader has other numbers than the page: {got['constants']}")

    if os_name == HOST == "linux":
        *_, links, log = got["programs"]["MAX_UNIFORM_BLOCK_SIZE"]
        print(f"  {label} a block of eight times the size: {links}, {log!r}")
        if links or "exceeds GL_MAX_UNIFORM_BLOCK_SIZE" in log:
            errors.append(f"{label}: links {links} a block of eight times the size, not with the log of the driver: {log!r}")
    if MAX_UNIFORM_BUFFER_BINDINGS in limits:
        for name, (_, limit, log) in PROGRAMS.items():
            print(f"  {label} {name}: {got['programs'][name]}")
            want = [limit, True, False, log] + ([] if name.endswith(("BLOCKS", "VECTORS")) else [False, log])
            if got["programs"][name] != want:
                errors.append(f"{label} {name}: {got['programs'][name]}, that GPU gives {want}")
        if got["bindings"] != [24, 0, INVALID_VALUE]:
            errors.append(f"{label} MAX_UNIFORM_BUFFER_BINDINGS: {got['bindings']}")
    return errors


def main() -> int:
    from camoufox.sync_api import Camoufox

    errors = []
    for label, os_name, limits, smallest, every_host in LAUNCHES:
        config = {"webGl2:parameters": {str(pname): value for pname, value in limits.items()}}
        # canvas_noise=False: the pixels are drawn, not the launcher's placeholder.
        with Camoufox(**launch_kwargs(os=os_name, config=config, canvas_noise=False, i_know_what_im_doing=True,
                                      main_world_eval=True)) as browser:
            page = browser.new_page()
            page.goto("about:blank")
            errors += check(label, os_name, limits, smallest, every_host, json.loads(page.evaluate("mw:" + PROBE)))
    for e in errors:
        print(f"FAIL: {e}")
    if errors:
        return 1
    print("PASS: the stated WebGL limits read as stated, and the context delivers what a page tries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
