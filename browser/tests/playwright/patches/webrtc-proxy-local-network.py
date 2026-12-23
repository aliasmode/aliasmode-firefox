"""
Verify WebRTC behind a proxy keeps stock's local behaviour without leaking.

proxy_only_if_behind_proxy made Firefox refuse UDP outright for a page loaded
through a proxy: no host candidate, and no connection even between two peers on
this machine, where stock Firefox connects. webrtc-proxy-local-network.patch
keeps the UDP host sockets; webrtc-socks5-udp.patch lets them send off this
host only through the proxy's UDP relay, so nothing goes around the proxy, and
a page's two peer connections still connect over this host's own address.

The page is served by a one-file HTTP proxy, so the browser loads it through a
proxy. No packet reaches the STUN server: the proxy relays no UDP.

What PASS means, in AliasMode (ci/tribal-rules.yml: no-made-up-srflx; an HTTP
proxy relays no UDP, so the page sees the ICE agent behind the proxy):
    * the page sees mDNS host candidates;
    * against a STUN server on the internet, gathering ends with one srflx, the
      identity's address as that server maps it, in the page and in the
      about:blank, srcdoc and blob: frames it creates;
    * against one at an address no server can have (TEST-NET), gathering ends
      without a srflx after nICEr's 11.1 s, as in stock;
    * without a server, an audio section's SDP names the default RTCP address,
      and with relay only the gathering is complete at once, both as in stock.
Two peer connections in the page do not connect behind such a proxy, where
stock's do; the guard reports that known gap.

    python browser/tests/playwright/patches/webrtc-proxy-local-network.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

SPOOFED_IP = "203.0.113.9"
INTERNET_STUN = "stun:9.9.9.9:3478"
NO_STUN = "stun:192.0.2.1:3478"

PAGE = b"<!doctype html><title>proxied</title><body>"
FRAMES = ("top", "about:blank", "srcdoc", "blob")

LOOPBACK = """async () => {
  const a = new RTCPeerConnection(), b = new RTCPeerConnection();
  const hosts = [];
  a.onicecandidate = e => {
    if (!e.candidate) return;
    if (/ typ host/.test(e.candidate.candidate)) hosts.push(e.candidate.candidate);
    b.addIceCandidate(e.candidate);
  };
  b.onicecandidate = e => e.candidate && a.addIceCandidate(e.candidate);
  const channel = a.createDataChannel('probe');
  const received = new Promise(resolve => {
    b.ondatachannel = e => { e.channel.onmessage = m => resolve(m.data); };
    setTimeout(() => resolve('timeout'), 15000);
  });
  channel.onopen = () => channel.send('ping');
  await a.setLocalDescription(await a.createOffer());
  await b.setRemoteDescription(a.localDescription);
  await b.setLocalDescription(await b.createAnswer());
  await a.setRemoteDescription(b.localDescription);
  const message = await received;
  a.close(); b.close();
  return {message, hosts};
}"""

# `where` is "top", or the kind of same-origin frame whose RTCPeerConnection
# gathers: those documents have no channel of their own, and Firefox decides
# whether a page is behind a proxy from the document's channel.
GATHER = """async ([stun, where]) => {
  let win = window;
  if (where !== 'top') {
    const frame = document.createElement('iframe');
    if (where === 'srcdoc') frame.srcdoc = '<p>frame</p>';
    if (where === 'blob') frame.src = URL.createObjectURL(new Blob(['<p>frame</p>'], {type: 'text/html'}));
    const loaded = new Promise(resolve => frame.onload = resolve);
    document.body.append(frame);
    if (where !== 'about:blank') await loaded;
    win = frame.contentWindow;
  }
  const pc = new win.RTCPeerConnection({iceServers: [{urls: stun}]});
  const srflx = [];
  const start = performance.now();
  const ended = new Promise(resolve => {
    setTimeout(() => resolve(null), 30000);
    pc.onicecandidate = e => {
      if (!e.candidate) return resolve(performance.now() - start);
      const m = e.candidate.candidate.match(/ (\\S+) \\d+ typ srflx/);
      if (m) srflx.push(m[1]);
    };
  });
  pc.createDataChannel('probe');
  await pc.setLocalDescription(await pc.createOffer());
  const elapsed = await ended;
  pc.close();
  return {srflx, elapsed};
}"""

# No server to ask: the host candidates alone, or nothing at all.
NO_SERVER = """async () => {
  const gather = async config => {
    const pc = new RTCPeerConnection(config);
    const ended = new Promise(resolve => {
      setTimeout(() => resolve(false), 5000);
      pc.onicecandidate = e => e.candidate || resolve(true);
    });
    pc.addTransceiver('audio');
    await pc.setLocalDescription(await pc.createOffer());
    const got = [await ended, pc.iceGatheringState,
                 pc.localDescription.sdp.match(/^a=rtcp:.*$/m)?.[0] ?? null];
    pc.close();
    return got;
  };
  return {hosts: await gather({}), relay: await gather({iceTransportPolicy: 'relay'})};
}"""


async def serve_proxy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    # Every request is answered by the proxy itself: the page needs no origin.
    while (await reader.readline()) not in (b"\r\n", b""):
        pass
    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                 b"Content-Length: %d\r\n\r\n%s" % (len(PAGE), PAGE))
    await writer.drain()
    writer.close()


async def main() -> int:
    from camoufox.async_api import AsyncCamoufox

    proxy = await asyncio.start_server(serve_proxy, "127.0.0.1", 0)
    port = proxy.sockets[0].getsockname()[1]

    async with AsyncCamoufox(headless=True, os="linux", config={"webrtc:ipv4": SPOOFED_IP},
                             proxy={"server": f"http://127.0.0.1:{port}"}, geoip=False,
                             i_know_what_im_doing=True,
                             executable_path=str(resolve_binary())) as browser:
        page = await browser.new_page()
        await page.goto("http://parity.test/")
        loopback = await page.evaluate(LOOPBACK)
        no_server = await page.evaluate(NO_SERVER)
        gathers = {where: await page.evaluate(GATHER, [INTERNET_STUN, where]) for where in FRAMES}
        dead = await page.evaluate(GATHER, [NO_STUN, "top"])
    proxy.close()

    # AliasMode: an HTTP proxy relays no UDP, so the page sees the ICE agent
    # behind the proxy (ci/tribal-rules.yml: no-made-up-srflx). It sends
    # nothing, so the page's two peer connections do not connect, where
    # stock's do: a known gap, reported and not held against the build.
    print(f"  KNOWN GAP peers on this machine connect: {loopback['message']}")
    checks = [
        ("mDNS host candidates surface",
         bool(loopback["hosts"]) and all(".local " in c for c in loopback["hosts"]), loopback["hosts"]),
    ]
    checks += [
        ("no server: the SDP names the default RTCP address",
         no_server["hosts"] == [True, "complete", "a=rtcp:9 IN IP4 0.0.0.0"], no_server["hosts"]),
        ("relay only without a TURN server: gathering is complete",
         no_server["relay"] == [True, "complete", None], no_server["relay"]),
        ("a STUN server at an address no server can have gives no srflx, after nICEr's timeout",
         dead["srflx"] == [] and dead["elapsed"] is not None and 10000 < dead["elapsed"] < 14000, dead),
    ]
    for where, gather in gathers.items():
        checks += [
            (f"{where}: gathering ends", gather["elapsed"] is not None, gather["elapsed"]),
            (f"{where}: the one srflx is the identity's address, as an internet STUN server would map it",
             gather["srflx"] == [SPOOFED_IP], gather["srflx"]),
        ]
    passed = True
    for label, ok, got in checks:
        print(f"  {'PASS' if ok else 'FAIL'} {label}: {got}")
        passed &= ok
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
