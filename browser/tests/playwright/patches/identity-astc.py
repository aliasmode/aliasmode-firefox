"""
The ASTC textures of a macOS identity have a real Mac's pixels on every card.

Apple's chips have WEBGL_compressed_texture_astc, and most cards of other
computers do not. Before, the extension was listed and given, but an upload
raised INVALID_ENUM and drew black. zzz-identity-astc.patch gives such a card
the decoded pixels.

Checks (headless) that a macOS identity uploads and draws an ASTC block, as
plain values and as sRGB, whole and cut at an edge, in WebGL 1 and 2, and in
WebGL 2 also from a buffer, into storage, as two layers and as a volume; and
that the calls which stock refuses for ASTC stay refused. The colors are those of stock
Firefox 163 on an Apple chip. On Linux the driver hides its own ASTC, so the
decoder draws there; on Windows it draws unless the card has the format.

    python browser/tests/playwright/patches/identity-astc.py
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

# A 4x4 block: which of four colors each pixel has.
BLOCK, PIXELS = "4220755ffb97853a0747cb68fd39dc00", "0000323003123332"
FORMATS = {
    "plain": (0x93B0, ("ddfea1ff", "e5f5a6ff", "edecaaff", "f4e3afff")),
    "srgb": (0x93D0, ("b8fd5bff", "c8e961ff", "d6d666ff", "e7c46dff")),
}
# What a block of zeros means: the error color.
ERROR_COLOR = "ff00ffff"
INVALID_VALUE, INVALID_OPERATION, INCOMPLETE_ATTACHMENT = 0x0501, 0x0502, 0x8CD6
REFUSED = {"part": INVALID_OPERATION, "plain part": INVALID_OPERATION, "mipmap": INVALID_OPERATION,
           "short": INVALID_VALUE, "target": INCOMPLETE_ATTACHMENT}

PROBE = """([kind, format, block]) => {
  const canvas = document.createElement('canvas');
  canvas.width = 8; canvas.height = 4;
  const gl = canvas.getContext(kind, { premultipliedAlpha: false });
  if (!gl) return null;
  const extension = gl.getExtension('WEBGL_compressed_texture_astc');
  const seen = { profiles: extension && extension.getSupportedProfiles() };
  if (!extension) return seen;
  const program = gl.createProgram();
  for (const [type, source] of [
    [gl.VERTEX_SHADER, `attribute vec2 p; varying vec2 u;
      void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }`],
    [gl.FRAGMENT_SHADER, `precision highp float; varying vec2 u; uniform sampler2D s;
      void main() { gl_FragColor = texture2D(s, u); }`],
  ]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source); gl.compileShader(shader); gl.attachShader(program, shader);
  }
  gl.bindAttribLocation(program, 0, 'p'); gl.linkProgram(program); gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);

  const one = Uint8Array.from(block.match(/../g), (byte) => parseInt(byte, 16)), none = new Uint8Array(16);
  const join = (...blocks) => Uint8Array.from(blocks.flatMap((bytes) => [...bytes]));
  const after = (call) => { while (gl.getError()) {} call(); return gl.getError(); };
  const fresh = (target) => {
    gl.bindTexture(target, gl.createTexture());
    for (const name of ['MIN_FILTER', 'MAG_FILTER']) gl.texParameteri(target, gl[`TEXTURE_${name}`], gl.NEAREST);
    for (const name of ['WRAP_S', 'WRAP_T']) gl.texParameteri(target, gl[`TEXTURE_${name}`], gl.CLAMP_TO_EDGE);
  };
  const read = (width, height) => {
    const pixels = new Uint8Array(width * height * 4);
    gl.viewport(0, 0, width, height); gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    return [...pixels];
  };
  const T = gl.TEXTURE_2D;
  const upload = (width, height, data) => after(() => gl.compressedTexImage2D(T, 0, format, width, height, 0, data));
  fresh(T); seen.whole = [upload(8, 4, join(one, none)), read(8, 4)];
  seen.refused = {
    part: after(() => gl.compressedTexSubImage2D(T, 0, 4, 0, 4, 4, format, one)),
    'plain part': after(() => gl.texSubImage2D(T, 0, 0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4))),
    mipmap: after(() => gl.generateMipmap(T)), short: upload(8, 4, one),
  };
  gl.bindFramebuffer(gl.FRAMEBUFFER, gl.createFramebuffer());
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, T, gl.getParameter(gl.TEXTURE_BINDING_2D), 0);
  seen.refused.target = gl.checkFramebufferStatus(gl.FRAMEBUFFER); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  fresh(T); seen.edge = [upload(3, 2, one), read(3, 2)];
  if (kind === 'webgl') return seen;

  fresh(T); gl.texStorage2D(T, 1, format, 8, 4); seen.empty = [gl.getError(), read(8, 4)];
  seen.stored = [after(() => gl.compressedTexSubImage2D(T, 0, 0, 0, 8, 4, format, join(one, none))), read(8, 4)];
  fresh(T); gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, gl.createBuffer());
  gl.bufferData(gl.PIXEL_UNPACK_BUFFER, join(none, one, none), gl.STATIC_DRAW);
  seen.buffer = [after(() => gl.compressedTexImage2D(T, 0, format, 8, 4, 0, 32, 16)), read(8, 4)];
  gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, null);
  // Two images, of which the second has the picture.
  for (const [name, target, sampler, z] of [
    ['layer', gl.TEXTURE_2D_ARRAY, 'sampler2DArray', '1.'], ['volume', gl.TEXTURE_3D, 'sampler3D', '.75'],
  ]) {
    fresh(target);
    const at = after(() => gl.compressedTexImage3D(target, 0, format, 8, 4, 2, 0, join(none, none, one, none)));
    const second = gl.createProgram();
    for (const [type, source] of [
      [gl.VERTEX_SHADER, `#version 300 es
        in vec2 p; out vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }`],
      [gl.FRAGMENT_SHADER, `#version 300 es
        precision highp float; precision highp ${sampler}; in vec2 u; uniform ${sampler} s; out vec4 c;
        void main() { c = texture(s, vec3(u, ${z})); }`],
    ]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source); gl.compileShader(shader); gl.attachShader(second, shader);
    }
    gl.bindAttribLocation(second, 0, 'p'); gl.linkProgram(second); gl.useProgram(second);
    seen[name] = [at, read(8, 4)];
  }
  return seen;
}"""


def far(drawn: list, colors: tuple, width: int, height: int) -> int:
    """The largest difference from a real Mac: the block at the left, and the error color beside it."""
    want = [value for y in range(height) for x in range(width)
            for value in bytes.fromhex(colors[int(PIXELS[y * 4 + x])] if x < 4 else ERROR_COLOR)]
    return max(abs(a - b) for a, b in zip(drawn, want))


def main() -> int:
    from camoufox.sync_api import Camoufox

    env = {**os.environ, "MESA_EXTENSION_OVERRIDE": "-GL_KHR_texture_compression_astc_ldr"}
    config = {f"{kind}:supportedExtensions": ["WEBGL_compressed_texture_astc"] for kind in ("webGl", "webGl2")}
    # canvas_noise=False: the pixels are drawn, not the launcher's placeholder.
    kwargs = launch_kwargs(os="macos", config=config, canvas_noise=False, i_know_what_im_doing=True,
                           main_world_eval=True, env=env)
    failures = []
    with Camoufox(**kwargs) as browser:
        page = browser.new_page()
        page.goto("about:blank")
        for kind in ("webgl", "webgl2"):
            for name, (number, colors) in FORMATS.items():
                seen = page.evaluate(f"mw:({PROBE})({json.dumps([kind, number, BLOCK])})")
                if not seen:
                    failures.append(f"{kind}: no context")
                    continue
                print(f"  {kind} {name}: profiles {seen['profiles']}, refused {seen.get('refused')}")
                # A Mac answers for its own chip, and a virtual one has no "hdr".
                own = sys.platform == "darwin"
                if "ldr" not in (seen["profiles"] or []) or not own and seen["profiles"] != ["ldr", "hdr"]:
                    failures.append(f"{kind} {name}: profiles {seen['profiles']}")
                if seen.get("refused") != REFUSED:
                    failures.append(f"{kind} {name}: refused {seen.get('refused')}")
                for case in ("whole", "edge", "empty", "stored", "buffer", "layer", "volume"):
                    if case not in seen:
                        continue
                    if case == "volume" and "hdr" not in seen["profiles"]:
                        # Only the second profile has volumes.
                        continue
                    error, drawn = seen[case]
                    size = (3, 2) if case == "edge" else (8, 4)
                    # An empty texture is blocks of zeros.
                    step = (max(abs(a - b) for a, b in zip(drawn, bytes.fromhex(ERROR_COLOR) * 32)) if case == "empty"
                            else far(drawn, colors, *size))
                    print(f"  {kind} {name} {case}: error {error:#x}, at most {step} from a Mac")
                    # The card turns sRGB into light itself, a step apart.
                    if error or step > (name == "srgb"):
                        failures.append(f"{kind} {name} {case}: error {error:#x}, {step} from a Mac")
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: a macOS identity draws its ASTC textures like a Mac")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
