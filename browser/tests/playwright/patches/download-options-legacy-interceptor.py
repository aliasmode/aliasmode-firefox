r"""
Browser.setDownloadOptions accepts Playwright's legacyInterceptor, and the
download it configures still lands on disk (#1103).

Playwright 1.65 sends downloadOptions.legacyInterceptor with every context.
Juggler checks parameters against the protocol schema and rejects unknown ones,
so a browser whose schema lacked the field failed every launch at its first
page: "Found property <root>.downloadOptions.legacyInterceptor ... which is not
described in this scheme".

The driver's Playwright ceiling decides which client CI installs, and a client
older than 1.65 never sends the field. So the guard speaks Juggler over the
pipe itself: it sets the download options with the field, false and then true,
on a context each, navigates a page of that context to an attachment, and
checks that the download is reported finished and that the file is in the
directory the options named.

    python browser/tests/playwright/patches/download-options-legacy-interceptor.py
"""

import http.server
import os
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import Juggler, resolve_binary  # noqa: E402

BODY = b"camoufox download guard\n"


class _Attachment(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", 'attachment; filename="guard.txt"')
        self.send_header("Content-Length", str(len(BODY)))
        self.end_headers()
        self.wfile.write(BODY)


def download(juggler: Juggler, url: str, legacy: bool, directory: str) -> str:
    """One download in a context of its own; "" or what went wrong."""
    context = juggler.call("Browser.createBrowserContext", {})["browserContextId"]
    juggler.call("Browser.setDownloadOptions", {"browserContextId": context, "downloadOptions": {
        "behavior": "saveToDisk", "downloadsDir": directory, "legacyInterceptor": legacy}})
    target, session, frame = juggler.open_page(context)
    juggler.call("Page.navigate", {"frameId": frame, "url": url}, session)
    created = juggler.event("Browser.downloadCreated", lambda p: p["pageTargetId"] == target)["params"]
    finished = juggler.event("Browser.downloadFinished", lambda p: p["uuid"] == created["uuid"])["params"]
    if finished.get("error") or finished.get("canceled"):
        return f"the download did not finish: {finished}"
    saved = Path(directory) / created["uuid"]
    if not saved.is_file() or saved.read_bytes() != BODY:
        return f"{saved} does not hold the served file"
    return ""


def main() -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Attachment)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/guard.txt"
    failures = []
    with tempfile.TemporaryDirectory() as profile, tempfile.TemporaryDirectory() as downloads:
        juggler = Juggler(resolve_binary(), profile)
        try:
            juggler.call("Browser.enable", {"attachToDefaultContext": False})
            for legacy in (False, True):
                directory = os.path.join(downloads, str(legacy).lower())
                os.mkdir(directory)
                try:
                    problem = download(juggler, url, legacy, directory)
                except (RuntimeError, TimeoutError) as error:
                    problem = str(error).splitlines()[-1]
                print(f"  legacyInterceptor={str(legacy).lower():5s}: {problem or 'downloaded'}")
                if problem:
                    failures.append(f"legacyInterceptor={str(legacy).lower()}: {problem}")
        finally:
            juggler.close()
    server.shutdown()
    for failure in failures:
        print(f"FAIL: {failure}")
    if not failures:
        print("PASS: setDownloadOptions accepts legacyInterceptor and the download lands on disk")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
