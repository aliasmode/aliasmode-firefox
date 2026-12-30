r"""
A Linux computer without FFmpeg plays AAC, H.264 and HEVC and records H.264 like Windows and macOS.

Firefox takes these codecs from the system. On Linux that is libavcodec, which
a server or a fresh desktop does not have, and Firefox knows it two seconds after
its start: canPlayType("audio/aac") changes from "maybe" to "", which no Firefox
on Windows or macOS says. VideoEncoder.isConfigSupported() said no to every H.264
configuration there. The Linux package has a library with the three decoders and
an H.264 encoder for this case (linux-own-avcodec.patch, scripts/build-avcodec.sh).

EXPECTED: stock Firefox 159.0.1 on Windows 11 and on macOS 15.
What PASS means: an identity of Windows and one of macOS give these answers five
seconds after the start of the browser, decodeAudioData() gives the tone that is in
the AAC file, and a VideoEncoder makes one H.264 chunk of one picture. On a host with
an own libavcodec Firefox uses that one.

    python browser/tests/playwright/patches/linux-own-avcodec.py
"""

import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

# WebCodecs needs a secure page.
ORIGIN = "https://camoufox.test/"
EXPECTED = {
    "audio/aac": "maybe",
    'audio/mp4; codecs="mp4a.40.2"': "probably",
    'video/mp4; codecs="avc1.42e01e, mp4a.40.2"': "probably",
    'video/mp4; codecs="hvc1.1.6.L93.B0"': "probably",
}

# A tenth of a second of 440 Hz, FFmpeg's encoder, 24 kbit/s.
TONE = (
    "//FQQBAf/NwATGF2YzYzLjEuMTAxAAJsnlMJmjsOiN+/ddHGlSRJLWesn/rIP0X7n+l/N7F32ipalpH5d7wdXTy3bkUoyaJGJGJC+XH5fL5Zcv"
    "y48ePHLlmi48auOXLliiRx45csUUSEey+lS6D4qXQexeW+HeG9Rew+Pdg9RcD/8VBAEB/8AUKQ2sldVEuLJcWS4eP8e2uG1x/9Of388Xxx/8fP"
    "8+da6v/x8/z5411oQv2o0fQagJeiX2UjeTIGhBvkNfyH0+UIGs3y+QH0o+XyA+n0yLupV4Qtxb/BBUTJ4ueeLnnERfRnNP8ovp9J1cYvp9HPKx"
    "zUUUUGoooo4P/xUEAH3/wBTO8LGmd95/E/fz7XOnFaXa5I4JJIEup903ZmzO+5DJ8AZ9AGTMA7oIZMwGf3AyZgM+gB/MBw//FQQAi//AFGTxMa"
    "Zveev7f+V3x7OK4rS7i44ZJYAAAAAGCgAAADDA8PPrEACnjD1vAAKeMPW8AAw9oe7uAKe0PW8ABw//FQQAzf/AE6kbLKXVZHiyXAcvz+/nWnPr"
    "+vz+vXGuNf6/n4u9ccDsb1N3ys/oXAAutWS2SswMVmBgnKZwYlRlYoy1U5dL2MKEYw9R/I/kP5fyD+X8g/l/IwUtmkZ+4ovlPOroo4//FQQAGf"
    "/AEYgbRw"
)

PROBE = r"""async ([types, tone]) => {
  const out = {types: Object.fromEntries(types.map((t) => [t, document.createElement("video").canPlayType(t)]))};
  try {
    const sound = await new OfflineAudioContext(1, 4410, 44100).decodeAudioData(Uint8Array.from(atob(tone), (c) => c.charCodeAt(0)).buffer);
    const samples = new Float32Array(2400);
    sound.copyFromChannel(samples, 0, 1600);
    out.peak = samples.reduce((a, b) => Math.max(a, Math.abs(b)), 0);
    out.waves = samples.filter((v, i) => i && v >= 0 && samples[i - 1] < 0).length;
  } catch (e) { out.error = String(e); }
  try {
    out.chunks = 0;
    const encoder = new VideoEncoder({output: () => { out.chunks++; }, error: () => {}});
    encoder.configure({codec: "avc1.42E01F", width: 64, height: 64});
    const picture = new OffscreenCanvas(64, 64);
    picture.getContext("2d").fillRect(0, 0, 32, 32);
    const frame = new VideoFrame(picture, {timestamp: 0});
    encoder.encode(frame);
    frame.close();
    await encoder.flush();
  } catch (e) { out.recording = String(e); }
  return out;
}"""


def main() -> int:
    from camoufox.sync_api import Camoufox

    if platform.system() != "Linux":
        print("SKIP: Windows and macOS have the decoders in the system")
        return 0
    failed = 0
    for claimed in ("windows", "macos"):
        with Camoufox(**launch_kwargs(os=claimed)) as browser:
            page = browser.new_page()
            page.route(ORIGIN, lambda route: route.fulfill(content_type="text/html", body="x"))
            page.goto(ORIGIN)
            page.evaluate(PROBE, [list(EXPECTED), TONE])
            page.wait_for_timeout(5000)
            got = page.evaluate(PROBE, [list(EXPECTED), TONE])
        wrong = {t: f"{got['types'][t]!r} (stock {v!r})" for t, v in EXPECTED.items() if got["types"][t] != v}
        # 440 waves a second in 2,400 of 44,100 samples.
        if not (22 <= got.get("waves", 0) <= 26 and 0.3 < got.get("peak", 0) < 0.7):
            wrong["the tone"] = got.get("error") or f"{got['waves']} waves, peak {got['peak']:.2f}"
        if got["chunks"] != 1:
            wrong["the H.264 recording"] = got.get("recording") or f"{got['chunks']} chunks"
        print(f"  {claimed}: {len(EXPECTED) - len([t for t in wrong if t in EXPECTED])}/{len(EXPECTED)} answers of stock Firefox")
        if wrong:
            failed += 1
            print(f"FAIL: {wrong}")
    if not failed:
        print("PASS: AAC, H.264 and HEVC play and H.264 is recorded as on Windows and macOS.")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
