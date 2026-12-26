"""
Verify WebGPU does not tell a page when the computer was started.

The clock of a graphics card counts from the start of the computer, and WebGPU gives
it to any page (`timestamp-query`). The time of day minus that clock is one moment for
every profile on the computer, to the millisecond, so it links them.
zzz-webgpu-clock-per-start.patch counts from another moment in each start:

  - two starts with a profile count from different moments, and neither is the one a
    start without a profile shows;
  - the clock still measures: two stamps are as far apart as the page's own clock says,
    and the end of a pass is not before its beginning;
  - all results of one call move alike, more of them than one work group has, and a
    query that was never written stays 0.

Needs an adapter with `timestamp-query`: on Linux a Vulkan driver, for example Mesa's
lavapipe or the SwiftShader of a Chromium (VK_DRIVER_FILES names its .json file).

    python browser/tests/playwright/patches/webgpu-clock-per-start.py
"""

import http.server
import json
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

READ = """async () => {
    const adapter = await navigator.gpu?.requestAdapter();
    if (!adapter?.features.has('timestamp-query')) return null;
    const device = await adapter.requestDevice({requiredFeatures: ['timestamp-query']}), errors = [];
    device.onuncapturederror = (event) => errors.push(event.error.message);
    // 75 passes write two stamps each, and the last two queries stay unwritten.
    const count = 152, offset = 256, size = count * 8;
    const querySet = device.createQuerySet({type: 'timestamp', count});
    const results = device.createBuffer({size: offset + size, usage: GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC});
    const stamps = async () => {
        const read = device.createBuffer({size, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
        const encoder = device.createCommandEncoder();
        for (let i = 0; i < count - 2; i += 2) {
            encoder.beginComputePass({timestampWrites: {querySet, beginningOfPassWriteIndex: i, endOfPassWriteIndex: i + 1}}).end();
        }
        encoder.resolveQuerySet(querySet, 0, count, results, offset);
        encoder.copyBufferToBuffer(results, offset, read, 0, size);
        const before = performance.timeOrigin + performance.now();
        device.queue.submit([encoder.finish()]);
        await read.mapAsync(GPUMapMode.READ);
        const at = performance.timeOrigin + performance.now();
        const values = Array.from(new BigUint64Array(read.getMappedRange()), (value) => Number(value) / 1e6);
        return {before, at, first: values[0], last: values[count - 3], unwritten: values.slice(-2),
                ordered: values.slice(0, -2).every((value, i, all) => !i || value >= all[i - 1])};
    };
    await stamps();
    const one = await stamps();
    await new Promise((done) => setTimeout(done, 700));
    const two = await stamps();
    return {one, two, errors};
}"""
PAGE = f"""<!doctype html><title>webgpu</title><pre id=out></pre><script>
({READ})().then((r) => out.textContent = JSON.stringify(r), (e) => out.textContent = JSON.stringify(String(e)));
</script>"""


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE.encode())

    def log_message(self, *_args):
        pass


def probe(url, config):
    from playwright.sync_api import sync_playwright

    # Firefox reads these prefs once, before Playwright's own arrive.
    prefs = {"dom.webgpu.enabled": True, "gfx.webgpu.ignore-blocklist": True}
    env = {**os.environ, "CAMOU_PREFS_1": json.dumps(prefs), "CAMOU_CONFIG_1": json.dumps(config)}
    with sync_playwright() as p:
        browser = p.firefox.launch(executable_path=str(resolve_binary()), headless=True, env=env)
        try:
            page = browser.new_page()
            page.goto(url)
            page.wait_for_function("document.getElementById('out').textContent", timeout=60000)
            return json.loads(page.evaluate("document.getElementById('out').textContent"))
        finally:
            browser.close()


def main() -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    none = probe(url, {})
    if none is None:
        print("SKIP: no WebGPU adapter with timestamp-query on this computer")
        return 0
    # The second profile has no seed for its pictures, as on a computer without a graphics card.
    runs = {"no profile": none, "a profile": probe(url, {"aliasmode:canvasSeed": 2}),
            "a profile without a seed": probe(url, {"aliasmode:canvasSeed": 0, "navigator.language": "en-US"})}
    failures, starts = [], {}
    for name, run in runs.items():
        if not isinstance(run, dict) or run["errors"]:
            failures.append(f"{name}: the page got an error: {run}")
            continue
        one, two = run["one"], run["two"]
        starts[name] = one["at"] - one["last"]
        # Each stamp lies between the page's times before and after its call, however busy the computer is.
        counted, least, most = two["last"] - one["last"], two["before"] - one["at"], two["at"] - one["before"]
        between = f"{counted:.1f} ms in {least:.1f} to {most:.1f} ms"
        print(f"  {name}: counts from {starts[name]:.0f}, {between}")
        if not least - 5 <= counted <= most + 5:
            failures.append(f"{name}: the clock counted {between}")
        for stamps in (one, two):
            if not stamps["ordered"] or stamps["last"] - stamps["first"] > 5000:
                failures.append(f"{name}: stamps of one call are out of order or far apart: {stamps}")
            if stamps["unwritten"] != [0, 0]:
                failures.append(f"{name}: a query nothing wrote is {stamps['unwritten']}")
    if len(starts) == len(runs):
        moments = sorted(starts.values())
        if min(b - a for a, b in zip(moments, moments[1:])) < 1000:
            failures.append(f"two starts count from the same moment, which links their profiles: {starts}")
    for failure in failures:
        print("FAIL:", failure)
    print("failed" if failures else "passed")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
