"""
Verify a profile with one locale has the language list of Firefox's own build of that language.

CamoufoxWindow.sys.mjs once made the list of the locale: "de-DE, de" for de-DE. Mozilla's German
build has "de, en-US, en", the Chinese one "zh-CN, zh, zh-TW, zh-HK, en-US, en", and none has a
locale and its bare language alone, so one line told these profiles from Firefox. The browser now
keeps the list that Firefox makes for the language it runs in (LocaleService::GetAcceptLanguages).

The guard launches with one locale after the other and compares navigator.languages and the
Accept-Language header with the lists of Mozilla's builds. A language that Firefox has no build
of stands before the list of the English one, and so does every language that the tested build
lacks: an unpackaged one, as CI tests it, has only en-US (scripts/package.py injects the packs).

    python browser/tests/playwright/patches/accept-languages-stock.py
"""

import http.server
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

LISTS = {
    "de-DE": "de, en-US, en",
    "fr-CA": "fr, fr-FR, en-US, en",
    "ru-RU": "ru-RU, ru, en-US, en",
    "zh-CN": "zh-CN, zh, zh-TW, zh-HK, en-US, en",
    "ja-JP": "ja, en-US, en",
    "en-AU": "en-US, en",
    "sw-KE": "sw-KE, sw, en-US, en",
}


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(self.headers.get("Accept-Language", "").encode())

    def log_message(self, *args):
        pass


def main() -> int:
    from camoufox.sync_api import Camoufox

    binary = resolve_binary()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = []
    for locale, wanted in LISTS.items():
        with Camoufox(headless=True, executable_path=str(binary), locale=locale, i_know_what_im_doing=True) as b:
            page = b.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            got = page.evaluate("navigator.languages.join(', ')")
            header = ", ".join(part.split(";")[0] for part in page.inner_text("body").split(","))
            packed = page.evaluate("new Intl.Locale(Intl.DateTimeFormat().resolvedOptions().locale).language")
        if packed != locale[:2]:
            wanted = f"{locale}, {locale[:2]}, en-US, en"
        print(f"  {locale}: {got}")
        if (got, header) != (wanted, wanted):
            failures.append(f"{locale}: navigator.languages {got!r}, Accept-Language {header!r}, expected {wanted!r}")
    server.shutdown()
    print()
    if failures:
        for f in failures:
            print(f"FAIL: {f}")
        return 1
    print("PASS: a profile with one locale has the language list of Firefox's own build of that language.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
