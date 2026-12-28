"""
Verify what a page's WebRTC shows behind a proxy: the network of the proxy's exit.

A page's own process sends no UDP behind a proxy, whether HTTP or SOCKS5. The
sockets of the ICE agent stand for the network of the exit instead
(zzzz-webrtc-exit-network.patch; ci/tribal-rules.yml: no-made-up-srflx), so the
page sees the agent a machine at the exit has. (webrtc-proxy-no-udp-around.py
covers the local network: no exception there either.)

What PASS means, behind an HTTP proxy, a SOCKS5 proxy, a SOCKS5 proxy with
RFC 1929 credentials and a launch-level SOCKS5 proxy:
    * the proxy is asked for no UDP relay (UDP ASSOCIATE);
    * one of Google's public STUN servers gives one srflx with the identity's
      address, the same in the candidate, the SDP and getStats(), and gathering
      ends long before it does for a server that never answers;
    * a server that the page could run itself, given by address or by name,
      stays silent until nICEr gives up, also next to a public one: its owner
      can see that nobody asked it;
    * a special-use STUN name gives none;
    * behind an exit with an IPv6 address the public server gives one srflx with
      that address, as on a computer with an IPv6 line;
    * so it is on a top-level blob: page the proxied page opened with noopener,
      which no document loaded over HTTP leads back to, and on about:blank and
      data: pages, whose documents loaded nothing through the proxy;
    * a TURN server over TCP is asked through the proxy, SOCKS5 or HTTP, and an
      HTTP proxy that hangs up right after CONNECT does not take the browser
      down (stock reports the close before the connect, then calls through the
      callbacks the close cleared);
    * with capture permission, which is what opens a real host candidate on
      stock, a proxied page finds this machine's address in no candidate, SDP
      or stat, while a direct page on the same browser does find it.

    python browser/tests/playwright/patches/webrtc-exit-network.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import PUBLIC_STUN, own_address, resolve_binary  # noqa: E402

SPOOFED_IP, SPOOFED_IP6 = "203.0.113.9", "2001:db8:5::7"
STUN_ADDR = ("9.9.9.9", 3478)
STUN_NAME = "stun.relay.test"  # asked by nobody
OWN_STUN = [f"stun:{STUN_ADDR[0]}:{STUN_ADDR[1]}", "stun:stun.services.mozilla.com:3478"]
PAGE = b"<!doctype html><title>proxied</title><body>"
TURN_TCP = f"turn:{STUN_ADDR[0]}:{STUN_ADDR[1]}?transport=tcp"
CREDENTIALS = ("guard-user", "guard-password")
# An unanswered STUN server holds gathering for 11.1 s, an answer from the exit's
# network for a round trip; the margin is for a loaded CI runner.
TIMER_TOLERANCE_MS = 1000

# The page scripts run in the main world: an isolated world cannot read the
# RTCStatsReport getStats() returns.
GATHER = """mw:async (stun) => {
  const pc = new RTCPeerConnection({iceServers: [{urls: stun, username: 'guard', credential: 'guard'}]});
  const srflx = [];
  const start = performance.now();
  const ended = new Promise(resolve => {
    setTimeout(() => resolve(null), 30000);
    pc.onicecandidate = e => {
      if (!e.candidate) return resolve(performance.now() - start);
      const m = e.candidate.candidate.match(/ (\\S+) (\\d+) typ srflx/);
      if (m) srflx.push(m[1] + ':' + m[2]);
    };
  });
  pc.createDataChannel('probe');
  await pc.setLocalDescription(await pc.createOffer());
  const elapsed = await ended;
  const sdp = [...pc.localDescription.sdp.matchAll(/ (\\S+) (\\d+) typ srflx/g)]
    .map(m => m[1] + ':' + m[2]);
  const stats = [];
  (await pc.getStats()).forEach(s => {
    if (s.type === 'local-candidate' && s.candidateType === 'srflx')
      stats.push(s.address + ':' + s.port);
  });
  pc.close();
  return {srflx, sdp, stats, elapsed};
}"""

# Everything a page can read about its own candidates while it is capturing.
CAPTURING = """mw:async (stun) => {
  const stream = await navigator.mediaDevices.getUserMedia({audio: true});
  const pc = new RTCPeerConnection({iceServers: [{urls: stun}]});
  stream.getTracks().forEach(track => pc.addTrack(track, stream));
  const cands = [];
  const ended = new Promise(resolve => {
    setTimeout(resolve, 30000);
    pc.onicecandidate = e => e.candidate ? cands.push(e.candidate.candidate) : resolve();
  });
  await pc.setLocalDescription(await pc.createOffer());
  await ended;
  const stats = [];
  (await pc.getStats()).forEach(s => stats.push(s));
  const seen = JSON.stringify([cands, pc.localDescription.sdp, stats]);
  pc.close();
  stream.getTracks().forEach(track => track.stop());
  return seen;
}"""

# A button the guard clicks, since the popup blocker stops an untrusted open.
OPEN_BLOB = """mw:() => {
  const button = document.body.appendChild(document.createElement('button'));
  button.id = 'open-blob';
  button.textContent = 'open';
  button.onclick = () => window.open(URL.createObjectURL(
    new Blob(['<!doctype html><title>blob</title>'], {type: 'text/html'})),
    '_blank', 'noopener');
}"""

async def read_addr(reader: asyncio.StreamReader, atyp: int) -> tuple:
    if atyp == 3:
        host = (await reader.readexactly((await reader.readexactly(1))[0])).decode()
    else:
        raw = await reader.readexactly(4 if atyp == 1 else 16)
        host = ".".join(map(str, raw)) if atyp == 1 else raw.hex()
    return host, int.from_bytes(await reader.readexactly(2), "big")


class Socks5Proxy:
    """A SOCKS5 proxy that serves the page on CONNECT and counts the requests for
    a UDP relay it refuses. `auth` requires those RFC 1929 credentials."""

    def __init__(self, auth: tuple = None) -> None:
        self.auth = auth
        self.connects = []  # (host, port) of every CONNECT
        self.associations = 0
        self.server = None

    async def start(self) -> int:
        self.server = await asyncio.start_server(self.serve, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await self.handle(reader, writer)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    async def handle(self, reader, writer) -> None:
        version, count = await reader.readexactly(2)
        methods = await reader.readexactly(count)
        method = 2 if self.auth else 0
        if version != 5 or method not in methods:
            writer.write(b"\x05\xff")
            return
        writer.write(bytes((5, method)))
        if self.auth:
            await reader.readexactly(1)
            user = (await reader.readexactly((await reader.readexactly(1))[0])).decode()
            password = (await reader.readexactly((await reader.readexactly(1))[0])).decode()
            if (user, password) != self.auth:
                writer.write(b"\x01\x01")
                return
            writer.write(b"\x01\x00")
        _, cmd, _, atyp = await reader.readexactly(4)
        host, port = await read_addr(reader, atyp)
        if cmd != 1:
            self.associations += cmd == 3
            writer.write(b"\x05\x07\x00\x01" + bytes(6))
            return
        self.connects.append((host, port))
        # Only plain HTTP: refusing 443 lets HTTPS-First fall back at once.
        if port != 80:
            writer.write(b"\x05\x05\x00\x01" + bytes(6))
            return
        writer.write(b"\x05\x00\x00\x01" + bytes(6))
        while (await reader.readline()) not in (b"\r\n", b""):
            pass
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                     b"Content-Length: %d\r\n\r\n%s" % (len(PAGE), PAGE))
        await writer.drain()

    def close(self) -> None:
        self.server.close()


async def serve_http_proxy(requests: list, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    requests.append((await reader.readline()).decode().strip())
    while (await reader.readline()) not in (b"\r\n", b""):
        pass
    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                 b"Content-Length: %d\r\n\r\n%s" % (len(PAGE), PAGE))
    await writer.drain()
    writer.close()


async def main() -> int:
    from camoufox.async_api import AsyncCamoufox

    plain, authed, launched = Socks5Proxy(), Socks5Proxy(auth=CREDENTIALS), Socks5Proxy()
    ports = {proxy: await proxy.start() for proxy in (plain, authed, launched)}
    http_requests = []
    http = await asyncio.start_server(lambda r, w: serve_http_proxy(http_requests, r, w), "127.0.0.1", 0)
    http_url = f"http://127.0.0.1:{http.sockets[0].getsockname()[1]}"

    def socks(proxy: Socks5Proxy) -> str:
        return f"socks5://127.0.0.1:{ports[proxy]}"

    async def page_behind(browser, server: str, **credentials):
        context = await browser.new_context(proxy={"server": server, **credentials})
        page = await context.new_page()
        await page.goto("http://parity.test/")
        return page

    async def blob_page_of(page):
        await page.evaluate(OPEN_BLOB)
        async with page.context.expect_page() as opened:
            await page.click("#open-blob")
        blob = await opened.value
        await blob.wait_for_load_state()
        return blob

    launch = dict(headless=True, os="linux", geoip=False, i_know_what_im_doing=True, main_world_eval=True,
                  executable_path=str(resolve_binary()))
    spoofed = {"config": {"webrtc:ipv4": SPOOFED_IP}, **launch}
    seen, named, own, both = {}, {}, {}, {}
    async with AsyncCamoufox(**spoofed) as browser:
        # Without a proxy the request really goes out, and no STUN server is there.
        unanswered = await (await browser.new_page()).evaluate(GATHER, OWN_STUN[0])
        http_page = await page_behind(browser, http_url)
        page = await page_behind(browser, socks(plain))
        for label, proxied in (("HTTP proxy", http_page), ("SOCKS5", page)):
            seen[label] = await proxied.evaluate(GATHER, PUBLIC_STUN)
            named[label] = await proxied.evaluate(GATHER, f"stun:{STUN_NAME}:{STUN_ADDR[1]}")
            own[label], both[label] = await asyncio.gather(
                proxied.evaluate(GATHER, OWN_STUN), proxied.evaluate(GATHER, [*OWN_STUN, PUBLIC_STUN]))
        blob_page = await blob_page_of(page)
        blob_url = blob_page.url
        seen["SOCKS5, a top-level blob: page opened with noopener"] = await blob_page.evaluate(GATHER, PUBLIC_STUN)
        blank = await page.context.new_page()
        seen["SOCKS5, about:blank"] = await blank.evaluate(GATHER, PUBLIC_STUN)
        await blank.goto("data:text/html,<!doctype html><title>data</title>")
        seen["SOCKS5, a data: page"] = await blank.evaluate(GATHER, PUBLIC_STUN)
        seen["SOCKS5 requiring credentials"] = await (await page_behind(
            browser, socks(authed), username=CREDENTIALS[0], password=CREDENTIALS[1])).evaluate(GATHER, PUBLIC_STUN)
        await page.evaluate(GATHER, TURN_TCP)
        await http_page.evaluate(GATHER, TURN_TCP)

    async with AsyncCamoufox(proxy={"server": socks(launched)}, **spoofed) as browser:
        page = await (await browser.new_context()).new_page()
        seen["launch proxy, about:blank"] = await page.evaluate(GATHER, PUBLIC_STUN)
        await page.goto("http://parity.test/")
        seen["launch proxy, a loaded page"] = await page.evaluate(GATHER, PUBLIC_STUN)

    async with AsyncCamoufox(config={"webrtc:ipv6": SPOOFED_IP6}, **launch) as browser:
        ipv6_exit = "HTTP proxy, an exit with an IPv6 address"
        seen[ipv6_exit] = await (await page_behind(browser, http_url)).evaluate(GATHER, PUBLIC_STUN)

    # No webrtc:ipv4 here, which would hide the address behind its own replacement.
    machine = own_address()
    capture_prefs = {"media.navigator.streams.fake": True, "media.navigator.permission.disabled": True,
                     "media.devices.insecure.enabled": True, "media.getusermedia.insecure.enabled": True}
    async with AsyncCamoufox(firefox_user_prefs=capture_prefs, **launch) as browser:
        direct_page = await browser.new_page()
        await direct_page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html", body=PAGE))
        await direct_page.goto("http://parity.test/")
        captured_direct = await direct_page.evaluate(CAPTURING, OWN_STUN[0])
        captured = {label: await (await page_behind(browser, server)).evaluate(CAPTURING, PUBLIC_STUN)
                    for label, server in (("SOCKS5", socks(plain)), ("HTTP proxy", http_url))}
    for proxy in ports:
        proxy.close()
    http.close()

    checks = [("the blob: page is one", blob_url.startswith("blob:"), blob_url)]
    for label, gather in seen.items():
        address = SPOOFED_IP6 if label == ipv6_exit else SPOOFED_IP
        checks += [
            (f"{label}: the one srflx carries the identity's address, in the SDP and getStats() too",
             len(gather["srflx"]) == 1 and gather["srflx"][0].startswith(f"{address}:")
             and gather["sdp"] == gather["srflx"] and gather["stats"] == gather["srflx"],
             f"{gather['srflx']} sdp {gather['sdp']} stats {gather['stats']}"),
            (f"{label}: gathering ends well before an unanswered STUN server's",
             gather["elapsed"] is not None and unanswered["elapsed"] is not None
             and gather["elapsed"] < unanswered["elapsed"] - TIMER_TOLERANCE_MS,
             f"{gather['elapsed']} against {unanswered['elapsed']}"),
        ]
    for label in own:
        checks += [
            (f"{label}: a server that the page could run stays silent until nICEr gives up",
             own[label]["srflx"] == [] and own[label]["stats"] == [] and own[label]["elapsed"] is not None
             and own[label]["elapsed"] > unanswered["elapsed"] - TIMER_TOLERANCE_MS, own[label]),
            (f"{label}: next to it, a public one still answers",
             len(both[label]["srflx"]) == 1 and both[label]["srflx"][0].startswith(f"{SPOOFED_IP}:"), both[label]),
        ]
    checks += [(f"{label}: a special-use STUN name gives no srflx",
                gather["srflx"] == [] and gather["stats"] == [], gather["srflx"]) for label, gather in named.items()]
    checks += [
        ("no SOCKS5 proxy is asked for a UDP relay", not any(proxy.associations for proxy in ports),
         [proxy.associations for proxy in ports]),
        ("SOCKS5: a TURN server over TCP is asked through the proxy", STUN_ADDR in plain.connects, plain.connects),
        ("HTTP proxy: a TURN server over TCP is asked through CONNECT",
         any(r.startswith(f"CONNECT {STUN_ADDR[0]}:{STUN_ADDR[1]} ") for r in http_requests), http_requests),
        ("capturing, direct: this machine's address reaches the page, so its absence below means something",
         machine in captured_direct, machine),
        *[(f"capturing, {label}: this machine's address reaches the page nowhere",
           machine not in text, f"{len(text)} bytes of candidates, SDP and stats") for label, text in captured.items()],
    ]
    passed = True
    for label, ok, got in checks:
        print(f"  {'PASS' if ok else 'FAIL'} {label}: {got}")
        passed &= ok
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
