"""
A site that asks for an HTTP login gets Firefox's own login window.

Juggler stands between each request and Firefox's prompts, for Playwright's
httpCredentials and the proxy's password. It also answered the requests it had
no credentials for, by refusing them: a person at the browser never saw a login
window, and the site's 401 page came at once. Such a login now goes to
Firefox's own prompt.

What PASS means:
    * a page, a frame, a fetch and a picture of the site each open the window;
      Cancel gives the 401, a wrong password asks again, and the right one
      reaches the site;
    * a picture of another site opens none, as in stock Firefox;
    * httpCredentials still answer alone, right or wrong;
    * a proxy's wrong password opens no window, and neither does a headless
      browser.

    python browser/tests/playwright/patches/http-login-prompt.py
"""

import base64
import http.server
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import (  # noqa: E402
    Marionette,
    free_port,
    hidden_display,
    launch_kwargs,
    marionette_args,
    marionette_env,
    resolve_binary,
)

RIGHT, WRONG, CANCEL = ["person", "right"], ["person", "wrong"], None
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")

# Answers each login window with the next entry of `answers` and counts it. It
# runs in the browser: Marionette dismisses an open prompt at every command.
ANSWER_LOGINS = """
window.answers = [];
window.asked = 0;
Services.obs.addObserver(dialog => {
  if (dialog.Dialog.args.promptType != "promptUserAndPass")
    return;
  window.asked++;
  const answer = window.answers.shift();
  const box = dialog.document.getElementById("commonDialog");
  if (!answer)
    return box.cancelDialog();
  [dialog.document.getElementById("loginTextbox").value,
   dialog.document.getElementById("password1Textbox").value] = answer;
  box.acceptDialog();
}, "common-dialog-loaded");
"""


def basic(login) -> str:
    return "Basic " + base64.b64encode(":".join(login).encode()).decode()


class Site(http.server.BaseHTTPRequestHandler):
    """/open/ is free. Every other folder is a realm of its own for person:right."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        body, kind = b"<!doctype html><title>in</title>", "text/html"
        if self.path.endswith(".png"):
            body, kind = PNG, "image/png"
        allowed = self.path.startswith("/open/") or self.headers.get("Authorization") == basic(RIGHT)
        self.send_response(200 if allowed else 401)
        if not allowed:
            self.send_header("WWW-Authenticate", f'Basic realm="{self.path}"')
            body, kind = b"<!doctype html><title>refused</title>", "text/html"
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class RefusingProxy(http.server.BaseHTTPRequestHandler):
    logins = set()

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.logins.add(self.headers.get("Proxy-Authorization"))
        self.send_response(407)
        self.send_header("Proxy-Authenticate", 'Basic realm="proxy"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_CONNECT = do_GET


def serve(handler) -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


def status(page, url):
    """The status of a navigation. A login window nobody answers is a timeout."""
    try:
        return page.goto(url, timeout=15000).status
    except Exception as e:  # noqa: BLE001 - any failure to load is the answer
        return str(e).splitlines()[0][:100]


FRAME = """url => new Promise(done => {
  const frame = document.createElement("iframe");
  frame.onload = () => done(frame.contentDocument.title);
  frame.src = url;
  document.body.append(frame);
})"""
FETCH = "url => fetch(url).then(answer => answer.status)"
SHARED_WORKER = """url => new Promise(done => {
  const script = `onconnect = ({ports: [port]}) => {
    const request = new XMLHttpRequest();
    request.onloadend = () => port.postMessage(request.status);
    request.open("GET", "${url}");
    request.send();
  }`;
  const worker = new SharedWorker(URL.createObjectURL(new Blob([script])));
  worker.port.onmessage = message => done(message.data);
})"""
PICTURE = """url => new Promise(done => {
  const picture = new Image();
  picture.onload = () => done("shown");
  picture.onerror = () => done("broken");
  picture.src = url;
})"""


def main() -> int:
    from camoufox.sync_api import Camoufox

    resolve_binary()
    port = serve(Site)
    site, other = f"http://127.0.0.1:{port}", f"http://localhost:{port}"
    results = []

    def check(label, got, want):
        results.append(got == want)
        print(f"  {'PASS' if got == want else 'FAIL'} {label}: {got}" + ("" if got == want else f", want {want}"))

    with hidden_display():
        marionette_port = free_port()
        with Camoufox(**launch_kwargs(headless=False, os="linux", i_know_what_im_doing=True, args=marionette_args(),
                                      env=marionette_env(),
                                      firefox_user_prefs={"marionette.port": marionette_port})) as browser:
            page = browser.new_context().new_page()
            page.goto(f"{site}/open/")
            browser_ui = Marionette(marionette_port)
            browser_ui.js(ANSWER_LOGINS)

            def ask(answers, act):
                """What `act` gives, and how many login windows it opened."""
                browser_ui.js(f"window.answers = {json.dumps(answers)}; window.asked = 0;")
                got = act()
                return got, browser_ui.js("return window.asked;")

            check("Cancel gives the site's 401", ask([CANCEL], lambda: status(page, f"{site}/page/")), (401, 1))
            check("a wrong password asks again, the right one opens the page",
                  ask([WRONG, RIGHT], lambda: status(page, f"{site}/page/")), (200, 2))
            page.goto(f"{site}/open/")
            check("a frame", ask([RIGHT], lambda: page.evaluate(FRAME, f"{site}/frame/")), ("in", 1))
            check("a fetch", ask([RIGHT], lambda: page.evaluate(FETCH, f"{site}/fetch/")), (200, 1))
            check("a picture", ask([RIGHT], lambda: page.evaluate(PICTURE, f"{site}/picture/a.png")), ("shown", 1))
            check("a picture of another site asks nobody",
                  ask([RIGHT], lambda: page.evaluate(PICTURE, f"{other}/other/a.png")), ("broken", 0))

            for password, want in (("right", 200), ("wrong", 401)):
                context = browser.new_context(http_credentials={"username": "person", "password": password})
                check(f"httpCredentials with the {password} password answer alone",
                      ask([RIGHT], lambda: status(context.new_page(), f"{site}/page/")), (want, 0))
                context.close()

            context = browser.new_context(http_credentials={"username": "person", "password": "right"})
            page = context.new_page()
            page.goto(f"{site}/open/")
            check("httpCredentials: a shared worker's request asks nobody",
                  ask([CANCEL], lambda: page.evaluate(SHARED_WORKER, f"{site}/worker/")), (401, 0))
            context.close()

            context = browser.new_context(proxy={"server": f"http://127.0.0.1:{serve(RefusingProxy)}",
                                                 "username": "person", "password": "wrong"})
            check("a proxy's wrong password asks nobody",
                  ask([RIGHT], lambda: status(context.new_page(), "http://login.test/")),
                  ("Page.goto: NS_ERROR_PROXY_CONNECTION_REFUSED", 0))
            check("the proxy got that password", basic(WRONG) in RefusingProxy.logins, True)
            browser_ui.close()

    with Camoufox(**launch_kwargs(os="linux", i_know_what_im_doing=True)) as browser:
        check("headless gives the 401", status(browser.new_page(), f"{site}/page/"), 401)
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
