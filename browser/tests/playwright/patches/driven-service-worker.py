r"""
A page load that a service worker lets pass stays under that worker's control.

Most service workers answer only some requests, so a page load goes on to the
network, and Firefox gives the new page its worker all the same:
`navigator.serviceWorker.controller` is set and the page's own requests go to
the worker. Juggler sent every such load on with the worker switched off. The
page then had an active registration in its scope and no controller, which a
page in stock Firefox has only after a forced reload, and whatever the site
does in its worker did not work.

Without routes Juggler now leaves such a request to Firefox, and with routes
the resumed request keeps the worker (`service-worker-page-control.patch`).
Each case loads a page twice and reloads it, for a worker with a fetch handler
and for one without.

    python browser/tests/playwright/patches/driven-service-worker.py
"""

import http.server
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

LIFE = """
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(clients.claim()));
"""
WORKERS = {
    "/some/sw.js": LIFE + """
self.addEventListener('fetch', e => {
  if (e.request.url.endsWith('/from-worker')) e.respondWith(new Response('worker'));
});""",
    "/none/sw.js": LIFE,
}
# The page looks at its controller while it loads, as a site's first script does.
PAGE = """<!doctype html><title>page</title><script>
const controlled = !!navigator.serviceWorker.controller;
document.documentElement.dataset.seen = '';
(async () => {
  const answer = await (await fetch('from-worker')).text();
  if (location.search === '?register') {
    await navigator.serviceWorker.register('sw.js');
    await navigator.serviceWorker.ready;
    while (!navigator.serviceWorker.controller) await new Promise(r => setTimeout(r, 20));
  }
  const registrations = (await navigator.serviceWorker.getRegistrations()).length;
  document.documentElement.dataset.seen = JSON.stringify({controlled, answer, registrations});
})();
</script>"""


class _Server(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in WORKERS:
            body, ctype = WORKERS[path], "text/javascript"
        elif path.endswith("/from-worker"):
            body, ctype = "network", "text/plain"
        else:
            body, ctype = PAGE, "text/html"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body.encode())


def seen(page) -> dict:
    page.wait_for_function("document.documentElement.dataset.seen", timeout=15000)
    return json.loads(page.evaluate("document.documentElement.dataset.seen"))


def main() -> int:
    from camoufox.sync_api import Camoufox

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_address[1]}"

    failures = []
    with Camoufox(**launch_kwargs(i_know_what_im_doing=True)) as browser:
        for routed in (False, True):
            for scope, answer in (("some", "worker"), ("none", "network")):
                case = f"{'with' if routed else 'without'} a route, worker {'with' if scope == 'some' else 'without'} a fetch handler"
                context = browser.new_context()
                if routed:
                    context.route("**/*", lambda route: route.continue_())
                page = context.new_page()
                page.goto(f"{site}/{scope}/?register")
                first = seen(page)
                if first["controlled"] or first["registrations"] != 1:
                    failures.append(f"{case}: the first load says {first}, the check proves nothing")
                loads = {}
                second = context.new_page()
                response = second.goto(f"{site}/{scope}/")
                loads["second load"] = seen(second)
                second.reload()
                loads["reload"] = seen(second)
                for name, got in loads.items():
                    print(f"  {case}, {name}: {got}")
                    if not got["controlled"]:
                        failures.append(f"{case}, {name}: an active registration and no controller")
                    if got["answer"] != answer:
                        failures.append(f"{case}, {name}: the page's own request was answered by the {got['answer']}")
                if response.status != 200:
                    failures.append(f"{case}: the driver saw the page load as {response.status}")
                context.close()
    server.shutdown()

    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: a page keeps its service worker whether or not the worker answers the page load.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
