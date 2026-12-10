"""
Verify gathering with a TURN server over TCP behind a proxy without UDP ends
when the relay candidate and the answers for the UDP servers are in, as on
stock Firefox, and not after 11.1 s of STUN retransmissions nobody hears.

Behind an HTTP proxy the ICE agent behind the proxy answers for the servers
reached over UDP, and with a TURN server over TCP the real agent gathers too,
for the relay candidate it gets through the proxy (ci/tribal-rules.yml:
no-made-up-srflx). The real agent used to ask the UDP servers as well. Nothing
it sends over UDP leaves behind such a proxy, so each request ran its 11.1 s of
retransmissions, and end-of-candidates and "complete" waited for them: a page
had its host, srflx and relay candidates within a few round trips and then
waited 11 s more, with no icecandidateerror for a server that had not
answered. Stock Firefox 159 with a STUN server and a TURN server over TCP that
both answer ends gathering with the relay candidate (measured: relay and
end-of-candidates in the same millisecond).

The guard runs its own HTTP proxy, which serves the page and carries CONNECT
to a TURN server of its own (Allocate with long-term credentials). No STUN
server exists: a request that left this machine over UDP would reach nothing.

What PASS means, behind an HTTP proxy with the app's prefs, for a STUN server
with a TURN server over TCP, and for one TURN server given over UDP and TCP:
    * the page gets the host candidates, a srflx at the identity's address and
      the relay candidate the TURN server allocated through the proxy;
    * end-of-candidates comes less than 5 s after the relay candidate (the
      retransmissions took 11 s; the bound is on what the browser did between
      two of its own events);
    * no icecandidateerror names a server reached over UDP, and no candidate
      follows end-of-candidates.

    python browser/tests/playwright/patches/webrtc-turn-tcp-gathering.py
"""

import asyncio
import hashlib
import hmac
import ipaddress
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import STUN_COOKIE, resolve_binary  # noqa: E402

SPOOFED_IP = "203.0.113.9"
SERVER = "198.51.100.2:3478"
RELAY_IP = "198.51.100.3"
USER, PASSWORD, REALM = "guard", "guard", "guard.test"
PAGE = b"<!doctype html><title>proxied</title><body>"
# What the AliasMode app sets behind a proxy (firefox-worker.mjs).
APP_PREFS = {
    "media.peerconnection.ice.proxy_only": True,
    "media.peerconnection.ice.default_address_only": True,
    "media.peerconnection.ice.no_host": True,
}
# The relay candidate and end-of-candidates came 11 s apart; now together.
END_AFTER_RELAY_MS = 5000

GATHER = """async (servers) => {
  const pc = new RTCPeerConnection({iceServers: servers});
  const events = [], errors = [];
  const start = performance.now();
  const ended = new Promise(resolve => {
    setTimeout(() => resolve(false), 30000);
    pc.onicecandidate = e => {
      events.push([Math.round(performance.now() - start), e.candidate ? e.candidate.candidate : null]);
      if (!e.candidate) resolve(true);
    };
    pc.onicecandidateerror = e => errors.push(e.url);
  });
  pc.createDataChannel('probe');
  await pc.setLocalDescription(await pc.createOffer());
  const done = await ended;
  // Anything late would arrive in this time.
  await new Promise(resolve => setTimeout(resolve, 500));
  pc.close();
  return {done, events, errors};
}"""


def attribute(kind: int, value: bytes) -> bytes:
    return struct.pack("!HH", kind, len(value)) + value + b"\0" * (-len(value) % 4)


def xor_address(kind: int, ip: str, port: int) -> bytes:
    return attribute(kind, struct.pack("!BBHI", 0, 1, port ^ (STUN_COOKIE >> 16),
                                       int(ipaddress.IPv4Address(ip)) ^ STUN_COOKIE))


class TurnServer:
    """TURN over TCP (RFC 8656): Allocate with long-term credentials, and the
    Refresh that ends the allocation. It sees its clients at SPOOFED_IP."""

    def __init__(self) -> None:
        self.key = hashlib.md5(f"{USER}:{REALM}:{PASSWORD}".encode()).digest()
        self.allocations = 0

    def answer(self, request: bytes, port: int) -> bytes:
        kind = struct.unpack("!H", request[:2])[0]
        transaction = request[8:20]
        attributes, i = set(), 20
        while i + 4 <= len(request):
            attr, length = struct.unpack("!HH", request[i:i + 4])
            attributes.add(attr)
            i += 4 + length + (-length % 4)
        if 0x0008 not in attributes:  # no MESSAGE-INTEGRITY yet: 401, with the realm and a nonce
            body = (attribute(0x0009, struct.pack("!HBB", 0, 4, 1) + b"Unauthorized")
                    + attribute(0x0014, REALM.encode()) + attribute(0x0015, b"guard-nonce"))
            return struct.pack("!HHI", kind | 0x0110, len(body), STUN_COOKIE) + transaction + body
        if kind == 0x0003:
            self.allocations += 1
            body = (xor_address(0x0016, RELAY_IP, 50000 + self.allocations)
                    + xor_address(0x0020, SPOOFED_IP, port) + attribute(0x000D, struct.pack("!I", 600)))
        else:
            body = attribute(0x000D, struct.pack("!I", 0))
        signed = struct.pack("!HHI", kind | 0x0100, len(body) + 24, STUN_COOKIE) + transaction + body
        body += attribute(0x0008, hmac.new(self.key, signed, hashlib.sha1).digest())
        return struct.pack("!HHI", kind | 0x0100, len(body), STUN_COOKIE) + transaction + body

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        port = writer.get_extra_info("peername")[1]
        while True:
            head = await reader.readexactly(4)
            length = struct.unpack("!H", head[2:])[0]
            writer.write(self.answer(head + await reader.readexactly(16 + length), port))
            await writer.drain()


def check(label: str, r: dict) -> list:
    failures = []
    lines = [line for _, line in r["events"] if line]
    kinds = [(line.split()[7], line.split()[2].lower()) for line in lines]
    if not r["done"]:
        failures.append("gathering never ends")
    for kind in (("host", "udp"), ("host", "tcp"), ("srflx", "udp"), ("relay", "udp")):
        if kind not in kinds:
            failures.append(f"no {kind[0]} {kind[1]} candidate in {lines}")
    for line in lines:
        fields = line.split()
        if fields[7] == "srflx" and fields[4] != SPOOFED_IP:
            failures.append(f"srflx {line} is not at the identity's address")
        if fields[7] == "relay" and fields[4] != RELAY_IP:
            failures.append(f"relay {line} is not the TURN server's allocation")
    relay = next((at for at, line in r["events"] if line and " typ relay" in line), None)
    end = next((at for at, line in r["events"] if line == ""), None)
    if relay is not None and end is not None and end - relay >= END_AFTER_RELAY_MS:
        failures.append(f"end-of-candidates {end - relay} ms after the relay candidate")
    if r["events"] and r["events"][-1][1] is not None:
        failures.append(f"events after the final end-of-candidates: {r['events']}")
    after_end = [line for at, line in r["events"] if line and end is not None and at > end]
    if after_end:
        failures.append(f"candidates after end-of-candidates: {after_end}")
    udp_errors = [url for url in r["errors"] if not url.endswith("?transport=tcp")]
    if udp_errors:
        failures.append(f"icecandidateerror for servers reached over UDP: {udp_errors}")
    print(f"  {label}: {r['events']}, errors {r['errors']}")
    return [f"{label}: {f}" for f in failures]


async def main() -> int:
    from camoufox.async_api import AsyncCamoufox

    turn = TurnServer()
    connects = []

    async def serve_proxy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = await reader.readline()
            while (await reader.readline()) not in (b"\r\n", b""):
                pass
            if request.startswith(b"CONNECT "):
                connects.append(request.split()[1].decode())
                writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                await turn.serve(reader, writer)
                return
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                         b"Content-Length: %d\r\n\r\n%s" % (len(PAGE), PAGE))
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    credentials = {"username": USER, "credential": PASSWORD}
    cases = [
        ("STUN and TURN over TCP",
         [{"urls": f"stun:{SERVER}"}, {"urls": f"turn:{SERVER}?transport=tcp", **credentials}]),
        ("TURN over UDP and TCP",
         [{"urls": [f"turn:{SERVER}", f"turn:{SERVER}?transport=tcp"], **credentials}]),
    ]
    proxy = await asyncio.start_server(serve_proxy, "127.0.0.1", 0)
    port = proxy.sockets[0].getsockname()[1]
    results = {}
    async with AsyncCamoufox(headless=True, os="linux", config={"webrtc:ipv4": SPOOFED_IP},
                             proxy={"server": f"http://127.0.0.1:{port}"}, geoip=False,
                             firefox_user_prefs=APP_PREFS, i_know_what_im_doing=True,
                             executable_path=str(resolve_binary())) as browser:
        page = await browser.new_page()
        await page.goto("http://parity.test/")
        for label, servers in cases:
            results[label] = await page.evaluate(GATHER, servers)
    proxy.close()

    failures = []
    for label, r in results.items():
        failures += check(label, r)
    if SERVER not in connects:
        failures.append(f"the TURN server was not asked through the proxy: {connects}")
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: with a TURN server over TCP, gathering behind the proxy ends with the relay candidate")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
