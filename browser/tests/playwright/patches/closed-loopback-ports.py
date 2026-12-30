"""
Verify a page finds a listed loopback port closed, whatever listens there.

A page can ask for http://127.0.0.1:<port> (fetch, an image, a WebSocket, a
TURN server...) and read the error or the time it took, which tells it what
runs on this machine. aliasmode:closedLoopbackPorts lists ports that must
answer a page as a closed port does: zz-network-closed-loopback-ports.patch
sends such a connection to a port that the browser holds as the local port of a
connected socket, so the operating system refuses it at once.

The guard runs a real server on a listed port and compares it, from a page of
another origin, with a port nothing listens on and no list names. The page is
route-fulfilled, so it needs no network.

What PASS means:
    * each API reports the listed port exactly as it reports the closed one;
    * the server on the listed port heard no connection from that page;
    * the driver still opens the listed port, and the page it serves, being
      on this machine itself, still fetches from it.

    python browser/tests/playwright/patches/closed-loopback-ports.py
"""

import asyncio
import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

SCANNER = "http://scanner.test/"
SERVED = b"<!doctype html><title>local</title><body>local"

# Each probe resolves to what a page can read of the outcome, however long the
# browser takes over it; LIMIT only bounds a probe that never answers. An
# iframe fires no event for an error page, so its probe reports whether a load
# event came in the time a served document needs.
PROBE = """async ([name, url]) => {
  const LIMIT = 30000;
  const probes = {
    fetchCors: u => fetch(u, {cache: 'no-store'}).then(r => 'ok ' + r.type, e => e.name + ': ' + e.message),
    fetchNoCors: u => fetch(u, {mode: 'no-cors', cache: 'no-store'}).then(r => 'ok ' + r.type, e => e.name + ': ' + e.message),
    xhr: u => new Promise(done => {
      const x = new XMLHttpRequest(), seen = [];
      for (const n of ['loadstart', 'progress', 'load', 'error', 'abort', 'timeout', 'loadend'])
        x.addEventListener(n, () => { seen.push(n); if (n === 'loadend') done(seen.join(',') + ' status=' + x.status); });
      x.open('GET', u); x.send();
    }),
    img: u => new Promise(done => { const i = new Image(); i.onload = () => done('load'); i.onerror = () => done('error'); i.src = u; }),
    script: u => new Promise(done => {
      const s = document.createElement('script'); s.onload = () => done('load'); s.onerror = () => done('error');
      s.src = u; document.head.append(s);
    }),
    stylesheet: u => new Promise(done => {
      const l = document.createElement('link'); l.rel = 'stylesheet'; l.onload = () => done('load'); l.onerror = () => done('error');
      l.href = u; document.head.append(l);
    }),
    iframe: u => new Promise(done => {
      const f = document.createElement('iframe'); f.onload = () => done('load'); f.onerror = () => done('error');
      f.src = u; document.body.append(f);
      setTimeout(() => done('no load event'), 5000);
    }),
    webSocket: u => new Promise(done => {
      const seen = [], w = new WebSocket(u.replace(/^http/, 'ws'));
      w.onopen = () => seen.push('open'); w.onerror = () => seen.push('error');
      w.onclose = e => done(seen.join(',') + ',close ' + e.code + ' clean=' + e.wasClean);
    }),
    webSocketTls: u => probes.webSocket(u.replace(/^http:/, 'https:')),
    fetchTls: u => probes.fetchNoCors(u.replace(/^http:/, 'https:')),
    eventSource: u => new Promise(done => {
      const seen = [], s = new EventSource(u);
      s.onopen = () => seen.push('open');
      s.onerror = () => { seen.push('error readyState=' + s.readyState); s.close(); done(seen.join(',')); };
    }),
    beacon: async u => { const sent = navigator.sendBeacon(u, 'x'); await new Promise(r => setTimeout(r, 500)); return 'returned ' + sent; },
    preconnect: async u => {
      const l = document.createElement('link'); l.rel = 'preconnect'; l.href = u; document.head.append(l);
      await new Promise(r => setTimeout(r, 500)); return 'added';
    },
    turnTcp: u => new Promise(async done => {
      const seen = [], host = new URL(u).host;
      const pc = new RTCPeerConnection({iceServers: [{urls: 'turn:' + host + '?transport=tcp', username: 'u', credential: 'p'}],
                                        iceTransportPolicy: 'relay'});
      pc.onicecandidateerror = e => seen.push('error ' + e.errorCode);
      pc.onicecandidate = e => { if (!e.candidate) { pc.close(); done(seen.join(',') + ',gathered'); } else seen.push(e.candidate.type); };
      pc.createDataChannel('probe');
      await pc.setLocalDescription(await pc.createOffer());
    }),
  };
  const start = performance.now();
  const outcome = await Promise.race([probes[name](url + '?' + name + Math.random()),
                                      new Promise(r => setTimeout(() => r('no answer'), LIMIT))]);
  return [outcome, Math.round(performance.now() - start)];
}"""

# The page's own script runs the probes. An element that evaluate() fills loads for
# the driver, not for the page, and the driver keeps its access.
RUNNER = f"""<script>const probe = {PROBE};
addEventListener('message', async e => document.body.dataset.result = JSON.stringify(await probe(e.data)));</script>"""

PROBES = ("fetchCors", "fetchNoCors", "xhr", "img", "script", "stylesheet", "iframe", "webSocket", "webSocketTls",
          "fetchTls", "eventSource", "beacon", "preconnect", "turnTcp")


class Server:
    """A plain HTTP server on one port of 127.0.0.1 and, where it exists, [::1],
    counting every connection it accepts."""

    def __init__(self) -> None:
        self.connections = 0
        self.port = 0
        self.hosts = ["127.0.0.1", "localhost"]
        self._servers = []

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        try:
            await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nAccess-Control-Allow-Origin: *\r\n"
                         b"Connection: close\r\nContent-Length: %d\r\n\r\n%s" % (len(SERVED), SERVED))
            await writer.drain()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
            pass
        writer.close()

    async def start(self) -> None:
        v4 = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = v4.sockets[0].getsockname()[1]
        self._servers.append(v4)
        try:
            self._servers.append(await asyncio.start_server(self._serve, "::1", self.port))
            self.hosts.append("[::1]")
        except OSError as error:
            print(f"  NOTE [::1]:{self.port} cannot be bound ({error}); IPv6 loopback is not probed")

    def close(self) -> None:
        for server in self._servers:
            server.close()


def closed_port(listed: int) -> int:
    """A port nothing listens on, on either loopback address."""
    while True:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        if port != listed:
            return port


async def as_page(page, args: list) -> list:
    await page.evaluate("a => { delete document.body.dataset.result; postMessage(a, '*'); }", args)
    # Longer than LIMIT, so a probe that never answers says so.
    result = await page.wait_for_function("() => document.body.dataset.result", timeout=45_000)
    return json.loads(await result.json_value())


async def main() -> int:
    from camoufox.async_api import AsyncCamoufox

    server = Server()
    await server.start()
    listed, closed = server.port, closed_port(server.port)

    passed = True
    async with AsyncCamoufox(**launch_kwargs(os="linux", i_know_what_im_doing=True,
                                             config={"aliasmode:closedLoopbackPorts": f"1-2,{listed}"})) as browser:
        page = await browser.new_page()
        await page.route(SCANNER + "**", lambda route: route.fulfill(
            status=200, content_type="text/html", body="<!doctype html><title>scanner</title><body>" + RUNNER))
        await page.goto(SCANNER)
        # The probes' own requests then go out as a page's do, with no route
        # in their way.
        await page.unroute(SCANNER + "**")
        for host in server.hosts:
            for name in PROBES:
                (listed_outcome, listed_ms), (closed_outcome, closed_ms) = [
                    await as_page(page, [name, f"http://{host}:{port}/"]) for port in (listed, closed)]
                ok = listed_outcome == closed_outcome
                passed &= ok
                print(f"  {'PASS' if ok else 'FAIL'} {name} {host}: listed port {listed_outcome!r} in {listed_ms} ms, "
                      f"closed port {closed_outcome!r} in {closed_ms} ms", flush=True)
        heard = server.connections

        # The driver opens the listed port, and the page it serves fetches
        # from the same port.
        local = await browser.new_page()
        response = await local.goto(f"http://127.0.0.1:{listed}/")
        driver_status = response.status if response else None
        own_fetch = await local.evaluate(PROBE, ["fetchCors", f"http://127.0.0.1:{listed}/"])
        own_other = await local.evaluate(PROBE, ["fetchCors", f"http://localhost:{listed}/"])
    server.close()

    checks = [
        ("the server on the listed port heard nothing from the page", heard == 0, heard),
        ("the driver opens the listed port", driver_status == 200, driver_status),
        ("a page on this machine fetches from the listed port", own_fetch[0] == "ok basic", own_fetch),
        ("and from the same port under another loopback name", own_other[0] == "ok cors", own_other),
    ]
    for label, ok, got in checks:
        print(f"  {'PASS' if ok else 'FAIL'} {label}: {got}")
        passed &= ok
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
