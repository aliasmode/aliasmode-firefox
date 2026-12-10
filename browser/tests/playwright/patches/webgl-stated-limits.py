"""
A stated WebGL limit reaches the page only as far as the context delivers it.

webgl-stated-limits.patch binds an identity's webGl2:parameters limits where
the WebGL context runs, downward only: hardware below a stated limit keeps its
own. getParameter() still answered the stated value from the table, so on a
host below it the page read a limit no entry point honoured. On Linux llvmpipe
(MAX_SAMPLES 4, every format at most 4 samples) an identity stating 8 read
MAX_SAMPLES 8 beside getInternalformatParameter(RENDERBUFFER, RGBA8, SAMPLES)
[4], and renderbufferStorageMultisample(8) failed, a pair a checker reads to
call the browser modified. A stated MAX_RENDERBUFFER_SIZE or MAX_TEXTURE_SIZE
above the host's failed allocation at the reported size the same way.

Checks (headless, Linux identity), on one launch stating a high-end GPU's
limits (GeForce GTX 980 on Linux: 32 samples, 32768) and one stating an Apple
M1's (4 samples, 8192): MAX_SAMPLES is the largest count RGBA8 lists, and no
count is above it; storage at each reported limit succeeds and one above it
fails with the error the WebGL 2 spec gives; and limits at or below every
host's minimum read as stated.

    python browser/tests/playwright/patches/webgl-stated-limits.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

MAX_SAMPLES, MAX_RENDERBUFFER_SIZE, MAX_TEXTURE_SIZE = 0x8D57, 0x84E8, 0x0D33
INVALID_VALUE, INVALID_OPERATION = 0x0501, 0x0502

PROBE = """() => {
  const gl = document.createElement('canvas').getContext('webgl2');
  if (!gl) return { error: 'no webgl2' };
  const error = (call) => { while (gl.getError()); call(); return gl.getError(); };
  gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer());
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  const samples = (n) => error(() => gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, gl.RGBA8, 1, 1));
  const renderbuffer = (n) => error(() => gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA4, n, 1));
  const texture = (n) => error(() => gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, n, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, null));
  const out = { counts: Array.from(gl.getInternalformatParameter(gl.RENDERBUFFER, gl.RGBA8, gl.SAMPLES)) };
  for (const [name, allocate] of [['MAX_SAMPLES', samples], ['MAX_RENDERBUFFER_SIZE', renderbuffer],
                                  ['MAX_TEXTURE_SIZE', texture]]) {
    const limit = gl.getParameter(gl[name]);
    out[name] = { limit, at: allocate(limit), above: allocate(limit + 1) };
  }
  return out;
}"""

# Stated limits, and whether every host delivers them: WebGL 2 needs at least
# 4 samples, and every desktop GPU has 8192 textures and renderbuffers.
LAUNCHES = (
    ("GeForce GTX 980 (Linux)", {MAX_SAMPLES: 32, MAX_RENDERBUFFER_SIZE: 32768, MAX_TEXTURE_SIZE: 32768}, False),
    ("Apple M1", {MAX_SAMPLES: 4, MAX_RENDERBUFFER_SIZE: 8192, MAX_TEXTURE_SIZE: 8192}, True),
)
ERRORS = {"MAX_SAMPLES": INVALID_OPERATION, "MAX_RENDERBUFFER_SIZE": INVALID_VALUE, "MAX_TEXTURE_SIZE": INVALID_VALUE}
PNAMES = {"MAX_SAMPLES": MAX_SAMPLES, "MAX_RENDERBUFFER_SIZE": MAX_RENDERBUFFER_SIZE, "MAX_TEXTURE_SIZE": MAX_TEXTURE_SIZE}


def check(label, stated, delivered, got):
    if "error" in got:
        return [f"{label}: {got['error']}"]
    errors = []
    counts = got["counts"]
    for name, pname in PNAMES.items():
        g, want = got[name], stated[pname]
        print(f"  {label} {name}: {g['limit']} (stated {want}), at it {g['at']:#x}, above it {g['above']:#x}")
        if g["limit"] > want or (delivered and g["limit"] != want):
            errors.append(f"{label} {name}: {g['limit']}, stated {want}")
        if g["at"]:
            errors.append(f"{label} {name}: allocation at the reported {g['limit']} fails with {g['at']:#x}")
        if g["above"] != ERRORS[name]:
            errors.append(f"{label} {name}: allocation above {g['limit']} gives {g['above']:#x}, "
                          f"a GPU gives {ERRORS[name]:#x}")
    print(f"  {label} RGBA8 sample counts: {counts}")
    if not counts or max(counts) != got["MAX_SAMPLES"]["limit"]:
        errors.append(f"{label}: MAX_SAMPLES {got['MAX_SAMPLES']['limit']} but RGBA8 lists {counts}")
    return errors


def main() -> int:
    from camoufox.sync_api import Camoufox

    errors = []
    for label, stated, delivered in LAUNCHES:
        config = {"webGl2:parameters": {str(pname): value for pname, value in stated.items()}}
        with Camoufox(**launch_kwargs(os="linux", config=config, i_know_what_im_doing=True,
                                      main_world_eval=True)) as browser:
            page = browser.new_page()
            page.goto("about:blank")
            errors += check(label, stated, delivered, page.evaluate("mw:" + PROBE))
    for e in errors:
        print(f"FAIL: {e}")
    if errors:
        return 1
    print("PASS: every stated WebGL limit the page reads is one the context delivers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
