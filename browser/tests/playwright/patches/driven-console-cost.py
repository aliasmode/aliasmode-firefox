"""
A console call costs a driven page what it costs stock Firefox, and reads nothing.

Juggler's console listener runs inside the page's console call. It used to
turn the arguments into remote objects and send them to the parent process
there, so with Playwright attached console.debug() took ~50 us against stock
Firefox 159's ~6 (an 8x gap a page times with no reference machine), and a
checker that does that reported "Debugger attached". The call now only queues
the message; it is sent when the thread is idle (content/Runtime.js).

The page times console.debug() on a string, a 300-key object, and an Error
whose stack is a counting getter on its prototype (what a DevTools-style
serializer reads, and the page counts), in a loop timed up to the next
microtask checkpoint, so work deferred to a microtask counts, and once more
with an await after each call. It runs
in stock Firefox of the version in browser/upstream.sh (--stock <firefox
binary>, else downloaded and verified as stock-gpu-parity does) and in
Camoufox under Playwright on the same machine. A cost over SLOWER_FACTOR times
stock's and at least MIN_GAP_NS more fails, and so does any read of the getter.
Each figure is the fastest of several rounds, so a busy runner inflates both
browsers rather than one; an untouched getter checks they are comparable.

    python browser/tests/playwright/patches/driven-console-cost.py
    python browser/tests/playwright/patches/driven-console-cost.py --stock FIREFOX
"""

import http.server
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from helpers import launch_kwargs  # noqa: E402

SLOWER_FACTOR = 2.0
MIN_GAP_NS = 5000.0
CONTROL_FACTOR = 2.0
PAGE_TIMEOUT_S = 240

# Each case doubles its calls until a round takes ROUND_MS (the page's clock has
# 1 ms steps), then keeps the fastest of ROUNDS rounds. A round ends after an
# await, so microtasks the calls queued run inside it. All of it runs in one
# task, so nothing a browser defers to a later task lands inside a round.
PAGE = b"""<!doctype html><meta charset=utf-8><body><script>
const ROUNDS = 5, ROUND_MS = 10;
const big = {};
for (let i = 0; i < 300; i++) big['k' + i] = {a: i, b: [i, i + 1], c: 'v' + i};
let reads = 0;
const error = new Error('');
const own = Object.getOwnPropertyDescriptor(error, 'stack');
if (own && own.configurable) delete error.stack;
Object.setPrototypeOf(error, Object.create(Error.prototype,
  {stack: {get() { reads++; return ''; }, configurable: true}}));
const CASES = {
  'console.debug(string)': n => { for (let i = 0; i < n; i++) console.debug('x'); },
  'console.debug(object)': n => { for (let i = 0; i < n; i++) console.debug(big); },
  'console.debug(error)': n => { for (let i = 0; i < n; i++) console.debug(error); },
  'console.debug(string); await': async n => { for (let i = 0; i < n; i++) { console.debug('x'); await null; } },
  'navigator.onLine (control)': n => { let x; for (let i = 0; i < n; i++) x = navigator.onLine; },
};
async function time(f, n) {
  const t = performance.now();
  await f(n);
  return performance.now() - t;
}
setTimeout(async () => {
  const ns = {};
  for (const [name, f] of Object.entries(CASES)) {
    let n = 50;
    while (n < 1e7 && await time(f, n) < ROUND_MS) n *= 2;
    let best = Infinity;
    for (let r = 0; r < ROUNDS; r++) best = Math.min(best, await time(f, n));
    ns[name] = best * 1e6 / n;
  }
  fetch('/result', {method: 'POST', body: JSON.stringify({ns, reads})});
}, 500);
</script></body>"""

CONTROL = "navigator.onLine (control)"


class Server(http.server.ThreadingHTTPServer):
    results = None


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def do_POST(self):
        self.server.results.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(204)
        self.end_headers()


def getter_cost_parity():
    """getter-cost-parity's stock Firefox download and launch helpers."""
    spec = importlib.util.spec_from_file_location("getter_cost_parity", HERE / "getter-cost-parity.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def wait_for(server, who):
    deadline = time.time() + PAGE_TIMEOUT_S
    while not server.results and time.time() < deadline:
        time.sleep(0.5)
    if not server.results:
        raise SystemExit(f"FAIL: {who} never reported -- check is vacuous")
    return server.results[0]


def main() -> int:
    from camoufox.sync_api import Camoufox

    parity = getter_cost_parity()
    stock_bin = parity.stock_firefox()
    server = Server(("127.0.0.1", 0), Handler)
    server.results = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        profile, proc = parity.run_stock(stock_bin, url)
        try:
            stock = wait_for(server, "stock Firefox")
        finally:
            parity.stop_stock(profile, proc)
        server.results = []
        with Camoufox(**launch_kwargs(os="linux")) as browser:
            browser.new_page().goto(url)
            camoufox = wait_for(server, "Camoufox")
    finally:
        server.shutdown()

    failures = []
    print(f"{'':32s} {'stock':>8s} {'camoufox':>9s}  ns/call")
    for name, s in stock["ns"].items():
        c = camoufox["ns"][name]
        slow = c > SLOWER_FACTOR * s and c - s >= MIN_GAP_NS
        print(f"{name:32s} {s:8.0f} {c:9.0f}{'  <- SLOWER' if slow else ''}")
        if name == CONTROL:
            if max(c, s) > CONTROL_FACTOR * min(c, s):
                failures.append(f"control {name} differs ({c:.0f} vs {s:.0f} ns): "
                                f"the two browsers are not comparable here -- check is vacuous")
        elif slow:
            failures.append(f"{name}: {c:.0f} ns vs stock {s:.0f} ns")
    print(f"{'stack getter reads':32s} {stock['reads']:8d} {camoufox['reads']:9d}")
    if camoufox["reads"] != stock["reads"]:
        failures.append(f"the Error's stack getter was read {camoufox['reads']} times, "
                        f"{stock['reads']} in stock Firefox")

    print()
    for f in failures:
        print(f"FAIL: {f}")
    if failures:
        return 1
    print(f"PASS: a driven page's console calls cost within {SLOWER_FACTOR}x of stock Firefox's "
          f"and read nothing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
