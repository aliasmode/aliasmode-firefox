r"""
The build renders Web Audio exactly as stock Firefox does on the identity's CPU.

Stock Firefox has one audio fingerprint per CPU architecture. The OS, the
sound card and the sample rate do not move it, so a value off those two is one
no real machine produces (ci/tribal-rules.yml: audio-is-not-noised). A Firefox
version can: 152 to 159 gave the same, 162 and 163 have a compressor of their
own each.

AliasMode keeps audio:seed (zz-audio-fingerprint-manager.patch), but its app
sends none, and neither launcher does, so a launch renders stock audio. This
guard launches as they do, without a seed, and checks that:

  * the fingerprintjs render (sum of samples 4500..5000, and the SHA-256 of the
    whole buffer), the CreepJS AnalyserNode reads (getFloatFrequencyData and
    getFloatTimeDomainData), a biquad filter and a plain sine all equal the
    recorded stock values for the processor of the identity: the host's, or the
    other one that the launcher asks for with general.cpu_identity;
  * in the default context, in a NewContext identity claiming another OS, in a
    second launch, and for a macOS identity;
  * a page of a macOS identity goes on where FFmpeg's transforms cannot be loaded.
    An AnalyserNode is silent there, as in stock. Until
    windows-arm64-media-libraries.patch this was every page on a Windows computer
    with an ARM64 processor, and the first AudioContext of a macOS identity ended
    its process.

Provenance of EXPECTED: stock Firefox 163.0b7 on 2026-12-25, with the PROBE
below. x86-64: an AMD EPYC and GitHub's Linux and Windows runners. arm64: an
Apple M1 (virtual) with macOS 15. On an upgrade that moves them, record stock's
again.

What PASS means: every probe in every context and launch equals EXPECTED for
its processor. With an audio:seed it fails.

    python browser/tests/playwright/patches/audio-matches-stock.py
"""

import os
import platform
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs, resolve_binary  # noqa: E402

EXPECTED = {
    "x86_64": {
        "fpjs_sum": 35.749959364533424,
        "fpjs_sha": "54d53d202b31a5152981689660e14db3b294dd85198ffa3a88a8daa7a7cd3104",
        "analyser_freq_sha": "67f24bf01d37790ef606614f831e620bf3e1e5581760e99c3ca846b6d156053a",
        "analyser_time_sha": "7635a05b6a4ac3b1dc970d5c4714df11f9734f232e814207103b7dadc2945cd7",
        "biquad_sum": 21012.13081460159,
        "biquad_sha": "2c227fe59bc7e92e7bca44e22c32ed87cc05f070871a33f3e14bf0cb2e849d08",
        "sine_sha": "b8c3978e7f5ea1c767066b9e7fda85ad011aa6e4e69de6aa0ca2f117c121102f",
    },
    "arm64": {
        "fpjs_sum": 35.749957140535116,
        "fpjs_sha": "b8a2f95afbdc7909e9030bcc3c09ec2e3b06020b5a55fa0ae7a7151cf135663d",
        "analyser_freq_sha": "7cc1042d1657bdc9395355f0807eab068c21a36eec60d3e99417d6c5c006b3d5",
        "analyser_time_sha": "f357e52021fdd4e40dc059e047e7b6420299d1de2283ef39d1f756a5d6c17e36",
        "biquad_sum": 21012.13078325092,
        "biquad_sha": "9fdc1dba7e3a7e10fe22bf1815a533fc69a3dd3ab1190dad8f898d24f3a2f207",
        "sine_sha": "b8c3978e7f5ea1c767066b9e7fda85ad011aa6e4e69de6aa0ca2f117c121102f",
    },
}
ARCH = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "arm64", "arm64": "arm64"}
# The Windows build is x86-64, also on a computer with an ARM64 processor.
BUILD = "x86_64" if sys.platform == "win32" else ARCH.get(platform.machine().lower())
TRANSFORMS = {"linux": "libmozavutil.so", "win32": "mozavutil.dll"}

# Rendered offline, so no audio device is needed. Every buffer is copied into an
# array of the probe's own (copyFromChannel, or the analyser filling it): this
# runs in the isolated world, which may not read the page's typed arrays.
PROBE = """async () => {
  const sha256 = (bytes) => {
    const K = new Uint32Array([0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2]);
    const H = new Uint32Array([0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19]);
    const l = bytes.length, nb = ((l + 9 + 63) >> 6) << 6;
    const m = new Uint8Array(nb); m.set(bytes); m[l] = 0x80;
    const bits = l * 8; const dv = new DataView(m.buffer);
    dv.setUint32(nb - 4, bits >>> 0); dv.setUint32(nb - 8, Math.floor(bits / 4294967296));
    const W = new Uint32Array(64);
    const r = (x, n) => (x >>> n) | (x << (32 - n));
    for (let o = 0; o < nb; o += 64) {
      for (let i = 0; i < 16; i++) W[i] = dv.getUint32(o + i * 4);
      for (let i = 16; i < 64; i++) {
        const s0 = r(W[i-15],7) ^ r(W[i-15],18) ^ (W[i-15] >>> 3);
        const s1 = r(W[i-2],17) ^ r(W[i-2],19) ^ (W[i-2] >>> 10);
        W[i] = (W[i-16] + s0 + W[i-7] + s1) >>> 0;
      }
      let [a,b,c,d,e,f,g,h] = H;
      for (let i = 0; i < 64; i++) {
        const t1 = (h + (r(e,6) ^ r(e,11) ^ r(e,25)) + ((e & f) ^ (~e & g)) + K[i] + W[i]) >>> 0;
        const t2 = ((r(a,2) ^ r(a,13) ^ r(a,22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
        h = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
      }
      H[0]+=a; H[1]+=b; H[2]+=c; H[3]+=d; H[4]+=e; H[5]+=f; H[6]+=g; H[7]+=h;
    }
    return Array.from(H, x => x.toString(16).padStart(8, "0")).join("");
  };
  const sha = (arr) => sha256(new Uint8Array(arr.buffer));
  const sumAbs = (arr, from = 0) => { let s = 0; for (let i = from; i < arr.length; i++) s += Math.abs(arr[i]); return s; };
  const samples = async (ctx, frames) => {
    const out = new Float32Array(frames);
    (await ctx.startRendering()).copyFromChannel(out, 0);
    return out;
  };
  const res = {};

  // fingerprintjs getUnstableAudioFingerprint
  let ctx = new OfflineAudioContext(1, 5000, 44100);
  let osc = ctx.createOscillator();
  osc.type = "triangle"; osc.frequency.value = 10000;
  const comp = ctx.createDynamicsCompressor();
  comp.threshold.value = -50; comp.knee.value = 40; comp.ratio.value = 12;
  comp.attack.value = 0; comp.release.value = 0.25;
  osc.connect(comp); comp.connect(ctx.destination); osc.start(0);
  let data = await samples(ctx, 5000);
  res.fpjs_sum = sumAbs(data, 4500);
  res.fpjs_sha = sha(data);

  // CreepJS: an AnalyserNode behind the compressor
  ctx = new OfflineAudioContext(1, 5000, 44100);
  const analyser = ctx.createAnalyser();
  osc = ctx.createOscillator();
  osc.type = "triangle"; osc.frequency.value = 10000;
  const dc = ctx.createDynamicsCompressor();
  dc.threshold.value = -50; dc.knee.value = 40; dc.attack.value = 0;
  osc.connect(dc); dc.connect(analyser); dc.connect(ctx.destination); osc.start(0);
  await ctx.startRendering();
  dc.disconnect(); osc.disconnect();
  const freq = new Float32Array(analyser.frequencyBinCount);
  analyser.getFloatFrequencyData(freq);
  const time = new Float32Array(analyser.fftSize);
  analyser.getFloatTimeDomainData(time);
  res.analyser_freq_sha = sha(freq);
  res.analyser_time_sha = sha(time);

  // a biquad lowpass on a sawtooth
  ctx = new OfflineAudioContext(1, 44100, 44100);
  osc = ctx.createOscillator(); osc.type = "sawtooth"; osc.frequency.value = 440;
  const f = ctx.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = 1000; f.Q.value = 5;
  osc.connect(f); f.connect(ctx.destination); osc.start(0);
  data = await samples(ctx, 44100);
  res.biquad_sum = sumAbs(data);
  res.biquad_sha = sha(data);

  // a plain sine
  ctx = new OfflineAudioContext(1, 44100, 44100);
  osc = ctx.createOscillator(); osc.type = "sine"; osc.frequency.value = 1000;
  osc.connect(ctx.destination); osc.start(0);
  res.sine_sha = sha(await samples(ctx, 44100));
  return res;
}"""


def launch_without_seed(claimed: str) -> tuple:
    """This library's launch options (no audio:seed, as the AliasMode app sends none), and the CPU they claim."""
    from camoufox.utils import launch_options

    options = launch_options(**launch_kwargs(os=claimed, i_know_what_im_doing=True))
    arch = {0: BUILD, 3: "arm64"}.get(options["firefox_user_prefs"].get("general.cpu_identity", 0), "x86_64")
    return options, arch


def without_transforms(folder: Path) -> Path:
    """The browser under test in `folder`, without FFmpeg's transforms."""
    binary = resolve_binary()

    def link(source: str, target: str) -> None:
        try:
            os.link(source, target)
        except OSError:  # another file system
            shutil.copy2(source, target)

    shutil.copytree(binary.parent, folder, copy_function=link,
                    ignore=shutil.ignore_patterns(TRANSFORMS[sys.platform]))
    return folder / binary.name


def render(context) -> dict:
    page = context.new_page()
    page.set_content("<p>x</p>")
    return page.evaluate(PROBE)


def main() -> int:
    from camoufox.sync_api import Camoufox, NewContext

    seen = []
    options, arch = launch_without_seed("linux")
    with Camoufox(from_options=options) as browser:
        seen.append(("default context", arch, render(browser.new_context())))
        seen.append(("NewContext claiming Windows", arch, render(NewContext(browser, os="windows"))))
    for name, claimed in (("second launch", "linux"), ("macOS identity", "macos")):
        options, arch = launch_without_seed(claimed)
        with Camoufox(from_options=options) as browser:
            seen.append((name, arch, render(browser.new_context())))

    failures = []
    if sys.platform in TRANSFORMS:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            options, _ = launch_without_seed("macos")
            options["executable_path"] = str(without_transforms(Path(folder) / "browser"))
            with Camoufox(from_options=options) as browser:
                try:
                    got = render(browser.new_context())
                except Exception as error:  # the page's process is gone
                    failures.append(f"without FFmpeg's transforms: {str(error).splitlines()[0]}")
                else:
                    print(f"  without FFmpeg's transforms: the page goes on, analyser {got['analyser_freq_sha'][:12]}")
                    if got["analyser_freq_sha"] in [stock["analyser_freq_sha"] for stock in EXPECTED.values()]:
                        failures.append("without FFmpeg's transforms: the analyser still has them")
    for name, arch, got in seen:
        if arch not in EXPECTED:
            failures.append(f"{name}: no stock audio values recorded for {platform.machine()}")
            continue
        wrong = {k: got.get(k) for k, v in EXPECTED[arch].items() if got.get(k) != v}
        print(f"  {name} ({arch}): fpjs {got.get('fpjs_sum')!r}, buffer {str(got.get('fpjs_sha'))[:12]}"
              f"{'' if not wrong else ', differs in ' + ', '.join(sorted(wrong))}")
        if wrong:
            failures.append(f"{name}: {wrong} (stock {arch}: {EXPECTED[arch]})")

    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: every context and launch renders the stock audio of its processor.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
