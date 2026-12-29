r"""
A driver that copies the cookies of one profile to another gives the sites back what they had.

A site that another site embeds keeps its cookies there in a partition, apart from those that it sets when it
is visited. Juggler read and wrote cookies without the partition, so a copied session had the cookie of the
embedded site in place of the site's own one of the same name. It also passed on a cookie for more than 400
days as it was, and Firefox drops such a cookie without an error. And it listed a changed cookie last, so the
copy got it at another place in the Cookie header.

The guard copies the cookies of one context to another one and compares what the site gets in both.

    python browser/tests/playwright/patches/driven-cookie-partitions.py
"""

import http.server
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import Juggler, resolve_binary  # noqa: E402

DAY = 86400
# The embedded pages are on 127.0.0.1 and the page around them on localhost, which is another site.
PAGES = {
    "/own": "",
    "/embedded": "",
    "/around": '<iframe src="http://127.0.0.1:{port}/embedded"></iframe>',
}


class _Site(http.server.BaseHTTPRequestHandler):
    requests = []
    set_cookies = True

    def log_message(self, *args):
        pass

    def do_GET(self):
        _Site.requests.append((self.path, self.headers.get("Cookie", "")))
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        if _Site.set_cookies and self.path in ("/own", "/embedded"):
            # A changed cookie keeps its place in the Cookie header.
            for cookie in ("who=nobody", "later=1", f"who={self.path[1:]}"):
                self.send_header("Set-Cookie", f"{cookie}; Max-Age={DAY}")
        self.end_headers()
        body = PAGES.get(self.path, "").replace("{port}", str(self.server.server_address[1]))
        self.wfile.write(f"<!doctype html>{body}".encode())


def request(path: str) -> str:
    """The Cookie header of the next request for `path`, waited for."""
    deadline = time.monotonic() + Juggler.TIMEOUT
    while time.monotonic() < deadline:
        for seen in _Site.requests:
            if seen[0] == path:
                _Site.requests.remove(seen)
                return seen[1]
        time.sleep(0.05)
    raise TimeoutError(f"nothing asked for {path}")


def cookies_sent(juggler: Juggler, context: str, port: int) -> dict:
    for url in (f"http://127.0.0.1:{port}/own", f"http://localhost:{port}/around"):
        _, session, frame = juggler.open_page(context)
        juggler.call("Page.navigate", {"frameId": frame, "url": url}, session)
    return {path: request(path) for path in ("/own", "/embedded")}


def main() -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    failures = []

    def check(label: str, got, expected) -> None:
        print(f"  {label}: {got}")
        if got != expected:
            failures.append(f"{label}: {got}, expected {expected}")

    with tempfile.TemporaryDirectory() as profile:
        juggler = Juggler(resolve_binary(), profile)
        try:
            juggler.call("Browser.enable", {"attachToDefaultContext": False})
            first, second = (juggler.call("Browser.createBrowserContext", {})["browserContextId"] for _ in range(2))

            cookies_sent(juggler, first, port)  # the site sets its cookies
            _Site.set_cookies = False
            before = cookies_sent(juggler, first, port)
            check("the first context sends", before, {"/own": "who=own; later=1", "/embedded": "who=embedded; later=1"})

            cookies = juggler.call("Browser.getCookies", {"browserContextId": first})["cookies"]
            check("the driver reads", {c["value"]: (c.get("partitionKey") or {}).get("topLevelSite")
                                       for c in cookies if c["name"] == "who"},
                  {"own": None, "embedded": "http://localhost"})
            read_only = ("size", "session")
            juggler.call("Browser.setCookies", {"browserContextId": second, "cookies": [
                {name: value for name, value in cookie.items() if name not in read_only} for cookie in cookies]})
            check("the second context sends", cookies_sent(juggler, second, port), before)

            juggler.call("Browser.setCookies", {"browserContextId": second, "cookies": [
                {"name": "long", "value": "1", "domain": "127.0.0.1", "path": "/", "expires": time.time() + 800 * DAY}]})
            long = [c["expires"] for c in juggler.call("Browser.getCookies", {"browserContextId": second})["cookies"]
                    if c["name"] == "long"]
            check("a cookie for 800 days stays for", [round((expires - time.time()) / DAY) for expires in long], [400])
        except (RuntimeError, TimeoutError) as error:
            failures.append(str(error).splitlines()[-1])
        finally:
            juggler.close()
    server.shutdown()

    for failure in failures:
        print(f"FAIL: {failure}")
    if not failures:
        print("PASS: copied cookies keep their partition and order, and one for 800 days stays for 400")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
