"""
Verify that a page reaching a TURN server over TLS through an HTTP proxy leaves
the driver connected.

Behind a proxy, Firefox reaches a TURN server over TCP or TLS through the
proxy's CONNECT, on a channel Juggler reports to Playwright like any request
(cause TYPE_PROXIED_WEBRTC_MEDIA). For TLS that channel holds a server
certificate but no TLS version: reading securityInfo.protocolVersion throws
NS_ERROR_NOT_AVAILABLE. The throw lost the request's response event, and
Playwright's client then crashed on the requestFinished that followed, which
closed the browser. A Fingerprint Pro page did this on every load behind a
proxy.

The guard runs an HTTP proxy that tunnels every CONNECT to its own TLS server,
and a page that gathers with a turns: server.

What PASS means:
    * the proxy was asked to CONNECT to the TURN server;
    * Playwright reported that request as finished, with its response;
    * the page still answers once gathering is over.

    python browser/tests/playwright/patches/proxied-turn-tls-request.py
"""

import asyncio
import ssl
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

TURN_HOST = "turn.relay.test"
PAGE = b"<!doctype html><title>proxied</title><body>"

GATHER = """mw:async (url) => {
  const pc = new RTCPeerConnection({iceServers: [{urls: url, username: 'guard', credential: 'guard'}]});
  pc.createDataChannel('guard');
  const complete = new Promise(resolve => {
    setTimeout(() => resolve(pc.iceGatheringState), 30000);
    pc.onicegatheringstatechange = () => { if (pc.iceGatheringState === 'complete') resolve('complete'); };
  });
  await pc.setLocalDescription(await pc.createOffer());
  const state = await complete;
  pc.close();
  return state;
}"""


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except ConnectionError:
        pass
    finally:
        writer.close()


async def main() -> int:
    from camoufox.async_api import AsyncCamoufox

    tls_context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    with tempfile.TemporaryDirectory() as tmp:
        key, cert = Path(tmp) / "key.pem", Path(tmp) / "cert.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key),
                        "-out", str(cert), "-days", "1", "-subj", f"/CN={TURN_HOST}"], check=True, capture_output=True)
        tls_context.load_cert_chain(cert, key)

    async def turn(reader, writer) -> None:
        try:
            while await reader.read(65536):
                pass
        except (ConnectionError, ssl.SSLError):
            pass
        writer.close()

    tls = await asyncio.start_server(turn, "127.0.0.1", 0, ssl=tls_context)
    tls_port = tls.sockets[0].getsockname()[1]

    connects = []

    async def proxy(reader, writer) -> None:
        line = (await reader.readline()).decode().strip()
        while (await reader.readline()) not in (b"\r\n", b""):
            pass
        if not line.startswith("CONNECT "):
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                         b"Content-Length: %d\r\n\r\n%s" % (len(PAGE), PAGE))
            await writer.drain()
            writer.close()
            return
        connects.append(line.split()[1])
        upstream_reader, upstream_writer = await asyncio.open_connection("127.0.0.1", tls_port)
        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await writer.drain()
        await asyncio.gather(pipe(reader, upstream_writer), pipe(upstream_reader, writer))

    http = await asyncio.start_server(proxy, "127.0.0.1", 0)
    http_port = http.sockets[0].getsockname()[1]

    finished = []
    launch = dict(headless=True, os="linux", geoip=False, i_know_what_im_doing=True, main_world_eval=True,
                  executable_path=str(resolve_binary()))
    try:
        async with AsyncCamoufox(**launch) as browser:
            context = await browser.new_context(proxy={"server": f"http://127.0.0.1:{http_port}"},
                                                ignore_https_errors=True)

            async def on_finished(request) -> None:
                finished.append((request.url, await request.response() is not None))

            context.on("requestfinished", on_finished)
            page = await context.new_page()
            await page.goto("http://parity.test/")
            gathering = await page.evaluate(GATHER, f"turns:{TURN_HOST}:443?transport=tcp")
            answer = await page.evaluate("1 + 1")
    except Exception as e:  # noqa: BLE001 - a driver that lost the browser is the failure
        gathering = answer = "error: " + str(e).splitlines()[0][:160]
    finally:
        http.close()
        tls.close()

    turn_url = f"https://{TURN_HOST}:443/"
    checks = [
        ("the proxy was asked to CONNECT to the TURN server", f"{TURN_HOST}:443" in connects, connects),
        ("Playwright reported the TURN request finished, with its response",
         (turn_url, True) in finished, [f for f in finished if TURN_HOST in f[0]]),
        ("the page still answers once gathering is over", gathering == "complete" and answer == 2,
         f"gathering {gathering}, answer {answer}"),
    ]
    passed = True
    for label, ok, got in checks:
        print(f"  {'PASS' if ok else 'FAIL'} {label}: {got}")
        passed &= ok
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
