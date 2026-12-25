"""
A 4xx or 5xx response that turns out to be empty ends goto() at once, and its page is loaded.

Firefox shows its own page for one (about:neterror, e=httpErrorPage or serverError),
which never fires load, in stock Firefox either: a wait for load lasted until it timed
out. Since Firefox 163 the request itself fails, as it does in Chromium
(net::ERR_HTTP_RESPONSE_CODE_FAILURE), so goto() raises Firefox's name for it, whether the
response said it is empty (Content-Length: 0) or not.

    python browser/tests/playwright/patches/driven-empty-error.py
"""

import http.server
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402


ERRORS = {404: "NS_ERROR_NET_EMPTY_RESPONSE", 403: "NS_ERROR_NET_EMPTY_RESPONSE", 503: "NS_ERROR_NET_ERROR_RESPONSE"}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        length, status = self.path.split("/")[1:] if self.path.count("/") == 2 else ("told", "404")
        self.send_response(int(status))
        if length == "told":
            self.send_header("Content-Length", "0")
        self.end_headers()


def main() -> int:
    from camoufox.sync_api import Camoufox

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_address[1]}"
    failures = []
    with Camoufox(headless=True, executable_path=str(resolve_binary()), i_know_what_im_doing=True) as browser:
        for length in ("untold", "told"):
            for status in (404, 200, 403, 503):
                page = browser.new_page()
                try:
                    got = page.goto(f"{site}/{length}/{status}", timeout=10_000).status
                except Exception as error:
                    got = str(error).splitlines()[0]
                try:
                    page.wait_for_load_state("load", timeout=10_000)
                    loaded = "loaded"
                except Exception as error:
                    loaded = str(error).splitlines()[0]
                print(f"  an empty {status}, length {length}: {got}, {loaded}")
                if ERRORS.get(status, str(status)) not in str(got) or loaded != "loaded":
                    failures.append(f"an empty {status}, length {length}: {got}, {loaded}")
                page.close()
    for failure in failures:
        print(f"FAIL: {failure}")
    if not failures:
        print("PASS: an empty error response ends goto() at once, and its page is loaded")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
