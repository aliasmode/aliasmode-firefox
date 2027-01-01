"""
Verify the browser lives with the clock of its profile.

A site that compares its own time with a page's learns the error of the computer's
clock, which all profiles on a computer had in common. With "clock:offset" (ms) the
browser's clock is that much ahead of the computer's (zzz-clock-offset.patch).

This page asks its server for the time before and after each read, so every value has
to lie between the two, moved by the offset, however busy the computer is. It is read
in a window, a worker and a frame of another site: Date, Temporal, performance, a new
file and a file of the private file system. The window also reads its last change, a
cookie that has run out by one of the clocks only, the end of a call certificate, the
times of a call (one is the NTP time of a sender report), the track ID of a WebM
recording (on Linux, where the random numbers in it are known) and a file of the disk,
which is then opened as a page of its own.
Without the key everything has the computer's time.

    python browser/tests/playwright/patches/clock-offset.py
"""

import ctypes
import http.server
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

OFFSETS = (0, 5000, -90000)
TOLERANCE = 300

PROBE = """
const server = async () => Number(await (await fetch('/now')).text());
const between = async (read) => {
    const before = await server();
    try {
        const value = await read();
        return {before, value, after: await server()};
    } catch (error) { return {error: String(error)}; }
};
const probe = async () => ({
    'Date.now()': await between(() => Date.now()),
    'new Date()': await between(() => new Date().getTime()),
    'Temporal.Now': await between(() => Temporal.Now.instant().epochMilliseconds),
    'performance': await between(() => performance.timeOrigin + performance.now()),
    'a new file': await between(() => new File([], 'a').lastModified),
    'a private file': await between(async () => {
        const root = await navigator.storage.getDirectory();
        const file = await root.getFileHandle('clock' + Math.random(), {create: true});
        const writer = await file.createWritable();
        await writer.write('a');
        await writer.close();
        return (await file.getFile()).lastModified;
    }),
});
"""
WORKER = PROBE + "probe().then(postMessage);"
FRAME = f"<!doctype html><script>{PROBE} probe().then((r) => parent.postMessage(r, '*'));</script>"
PAGE = f"""<!doctype html><title>clock</title><input id=file type=file><pre id=out></pre><pre id=picked></pre><script>
{PROBE}
const message = (target) => new Promise((done) => target.addEventListener('message', (e) => done(e.data), {{once: true}}));
const call = async (read) => {{
    const one = new RTCPeerConnection(), two = new RTCPeerConnection();
    one.onicecandidate = (e) => two.addIceCandidate(e.candidate);
    two.onicecandidate = (e) => one.addIceCandidate(e.candidate);
    const audio = new AudioContext(), sound = audio.createOscillator(), out = audio.createMediaStreamDestination();
    sound.connect(out);
    sound.start();
    one.addTrack(out.stream.getTracks()[0], out.stream);
    await one.setLocalDescription();
    await two.setRemoteDescription(one.localDescription);
    await two.setLocalDescription();
    await one.setRemoteDescription(two.localDescription);
    for (const end = performance.now() + 40000; performance.now() < end;) {{
        const stats = [...(await two.getStats()).values()].find((s) => s.type === 'remote-outbound-rtp');
        if (stats) {{ one.close(); two.close(); return stats[read]; }}
        await new Promise((done) => setTimeout(done, 100));
    }}
    throw new Error('no sender report');
}};
const record = async () => {{
    const canvas = document.createElement('canvas'), context = canvas.getContext('2d');
    const recorder = new MediaRecorder(canvas.captureStream(20), {{mimeType: 'video/webm;codecs=vp8'}});
    const parts = [], stopped = new Promise((done) => recorder.onstop = done);
    recorder.ondataavailable = (e) => parts.push(e.data);
    recorder.start();
    for (let i = 0; i < 12; i++) {{
        context.fillRect(i, 0, 1, 9);
        await new Promise((done) => setTimeout(done, 40));
    }}
    recorder.stop();
    await stopped;
    const bytes = new Uint8Array(await new Blob(parts).arrayBuffer());
    const at = bytes.findIndex((b, i) => b === 0x73 && bytes[i + 1] === 0xc5 && bytes[i + 2] === 0x84);
    if (at < 0) throw new Error('no track ID of four bytes');
    return new DataView(bytes.buffer).getUint32(at + 3);
}};
const run = async () => {{
    // First, as a call takes many numbers of rand() (see recorded_seconds).
    const recording = await between(record);
    const frame = document.createElement('iframe'), framed = message(window);
    frame.src = `http://localhost:${{location.port}}/frame`;
    document.body.append(frame);
    const places = {{window: await probe(), worker: await message(new Worker('/worker.js')), frame: await framed}};
    const more = places.window;
    more['a certificate'] = await between(async () =>
        (await RTCPeerConnection.generateCertificate({{name: 'ECDSA', namedCurve: 'P-256'}})).expires - 30 * 86400000);
    if (!location.search) {{
        more['call statistics'] = await between(() => call('timestamp'));
        more['a sender report'] = await between(() => call('remoteTimestamp'));
    }}
    const now = await server(), offset = Number(location.hash.slice(1));
    // Ends halfway between the clock of the computer and the one of the profile.
    document.cookie = `clock=1; expires=${{new Date(now + offset / 2).toUTCString()}}`;
    return {{places, recording, changed: [now, Date.parse(document.lastModified)], cookie: document.cookie}};
}};
document.querySelector('#file').onchange = (e) => {{ picked.textContent = e.target.files[0].lastModified; }};
run().then((r) => out.textContent = JSON.stringify(r), (e) => out.textContent = JSON.stringify({{error: String(e)}}));
</script>"""


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        kinds = {"/now": ("text/plain", str(time.time() * 1000)), "/frame": ("text/html", FRAME),
                 "/worker.js": ("text/javascript", WORKER)}
        kind, body = kinds.get(self.path, ("text/html", PAGE))
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_args):
        pass


def probe(origin, offset, disk):
    from playwright.sync_api import sync_playwright

    config = json.dumps({"navigator.language": "en-US", **({"clock:offset": offset} if offset else {})})
    # In two parts that divide the key, as a long configuration can.
    half = config.find("offset") if offset else len(config) // 2
    env = {**os.environ, "CAMOU_CONFIG_1": config[:half], "CAMOU_CONFIG_2": config[half:]}
    prefs = {"media.autoplay.default": 0, "media.autoplay.blocking_policy": 0}
    with sync_playwright() as p:
        browser = p.firefox.launch(executable_path=str(resolve_binary()), headless=True, env=env,
                                   firefox_user_prefs=prefs)
        try:
            page = browser.new_page()
            page.goto(f"{origin}#{offset}")
            page.set_input_files("#file", disk)
            page.wait_for_function("document.getElementById('picked').textContent")
            page.wait_for_function("document.getElementById('out').textContent", timeout=120000)
            result = json.loads(page.evaluate("document.getElementById('out').textContent"))
            result["picked"] = int(page.evaluate("document.getElementById('picked').textContent"))
            page.goto(disk.as_uri())
            result["opened"] = page.evaluate("Date.parse(document.lastModified)")
            return result
        finally:
            browser.close()


def recorded_seconds(track_id, near):
    """The time in the track ID: XORed with a number of rand(), which nobody seeds."""
    libc = ctypes.CDLL("libc.so.6")
    libc.srand(1)
    times = [track_id ^ (libc.rand() & 0xFFFFFFFF) for _ in range(200)]
    return min(times, key=lambda seconds: abs(seconds - near))


def main() -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    failures = []

    def check(name, value, first, last):
        if not first <= value <= last:
            failures.append(f"{name}: {value - last if value > last else value - first:.0f} ms from the profile's clock")

    with tempfile.TemporaryDirectory() as folder:
        disk = Path(folder) / "disk.txt"
        disk.write_text("a")
        page = "/"
        for offset in OFFSETS:
            result = probe(origin + page, offset, disk)
            if "error" in result:
                failures.append(f"{offset}: the page got an error: {result['error']}")
                continue
            # GitHub's Macs carry no call at all, whatever the clock: nothing to read there.
            if sys.platform == "darwin" and not offset and "error" in result["places"]["window"]["call statistics"]:
                print("  no call on this computer: its two times are not read")
                del result["places"]["window"]["call statistics"], result["places"]["window"]["a sender report"]
                page = "/?no-calls"
            reads = [(f"{place}, {name}", read) for place, values in result["places"].items() for name, read in values.items()]
            for name, read in reads:
                if "error" in read:
                    failures.append(f"{offset}, {name}: {read['error']}")
                else:
                    check(f"{offset}, {name}", read["value"], read["before"] + offset - TOLERANCE,
                          read["after"] + offset + TOLERANCE)
            now, changed = result["changed"]
            check(f"{offset}, document.lastModified", changed, now + offset - TOLERANCE - 1000, now + offset + TOLERANCE)
            check(f"{offset}, a file of the disk", result["picked"], disk.stat().st_mtime_ns // 1000000 + offset,
                  disk.stat().st_mtime_ns // 1000000 + offset)
            check(f"{offset}, a page of the disk", result["opened"], disk.stat().st_mtime_ns // 1000000 + offset - 1000,
                  disk.stat().st_mtime_ns // 1000000 + offset)
            if offset and bool(result["cookie"]) != (offset < 0):
                failures.append(f"{offset}, a cookie: it ran out by another clock")
            recording = result["recording"]
            if "error" in recording:
                failures.append(f"{offset}, a recording: {recording['error']}")
            elif sys.platform == "linux":
                seconds = recorded_seconds(recording["value"], (recording["after"] + offset) / 1000)
                check(f"{offset}, a recording", seconds * 1000, recording["before"] + offset - TOLERANCE - 1000,
                      recording["after"] + offset + TOLERANCE)
            print(f"  {offset} ms: {len(reads) + 5} values read")
    for failure in failures:
        print("FAIL:", failure)
    print("failed" if failures else "passed")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
