"""Which pixels of a text differ from start to start, and what else differs then."""
import http.server
import json
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import Marionette, free_port, marionette_args, marionette_env  # noqa: E402

ORDER = [x.split(":") for x in os.environ.get("ORDER", "linux:1234567:3,linux:1234567:2,linux:0:2,windows:1234567:2,windows:0:2,linux:1234567:2,linux:0:2").split(",")]
LOOK = """() => {
  const out = {};
  for (const f of ['Arial', 'serif', 'Courier New']) {
    const c = document.createElement('canvas'); c.width = 240; c.height = 40; const x = c.getContext('2d', {willReadFrequently: true});
    x.font = f === 'serif' ? '14px serif' : `14px "${f}"`; x.fillStyle = '#000'; x.fillText('Cwm fjordbank glyphs vext quiz', 2, 24);
    out[f] = Array.from(x.getImageData(0, 0, 240, 40).data.filter((v, i) => i % 4 === 3)); }
  return out;
}"""


def main():
    from camoufox.utils import launch_options
    from playwright.sync_api import sync_playwright

    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<!doctype html><title>canvas</title><body><script>const go = " + LOOK.encode() + b"; document.documentElement.dataset.out = JSON.stringify(go())</script>")

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    binary = sys.argv[sys.argv.index("--binary") + 1]
    seen = {}
    last = None
    for system, seed, starts in ORDER:
        options = launch_options(headless=True, os=system, config={"aliasmode:canvasSeed": int(seed)}, i_know_what_im_doing=True, canvas_noise=False, executable_path=binary)
        parts = [options["env"][k] for k in sorted((k for k in options["env"] if k.startswith("CAMOU_CONFIG")), key=lambda k: int(k.rsplit("_", 1)[1]))]
        config = json.loads("".join(parts))
        prefs = options["firefox_user_prefs"]
        flat = {**{f"c {k}": v for k, v in config.items()}, **{f"p {k}": v for k, v in prefs.items()}}
        keep = {k: v for k, v in flat.items() if any(w in k.lower() for w in ("font", "text", "canvas", "gfx", "layers", "cleartype", "dpi", "pixel", "webgl", "gpu"))}
        print("==", system, seed, "" if last is None else json.dumps({k: str(keep.get(k))[:40] for k in sorted(set(keep) | set(last)) if keep.get(k) != last.get(k)})[:230], flush=True)
        last = keep
        for start in range(int(starts)):
            with sync_playwright() as p:
                browser = p.firefox.launch(**options)
                page = browser.new_page()
                page.goto(f"http://127.0.0.1:{server.server_address[1]}/")
                page.wait_for_function("() => document.documentElement.dataset.out", timeout=60000)
                out = json.loads(page.evaluate("() => document.documentElement.dataset.out"))
                browser.close()
            line = []
            for name, now in out.items():
                known = seen.setdefault((name, seed), [])
                if now in known:
                    line.append(f"{name}: #{known.index(now) + 1}")
                    continue
                known.append(now)
                if len(known) == 1:
                    line.append(f"{name}: #1 ink {sum(now)}")
                    continue
                first = known[0]
                changed = [(i % 240, i // 240, first[i], v) for i, v in enumerate(now) if v != first[i]]
                line.append(f"{name}: #{len(known)} against #1 {len(changed)} px, up to {max(abs(a - b) for _, _, a, b in changed)}, e.g. {changed[:4]}")
            print("  start", start + 1, "; ".join(line), flush=True)
    server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
