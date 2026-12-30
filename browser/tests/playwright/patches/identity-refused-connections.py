"""
Verify a refused connection takes the time it takes on the OS a page is told.

Windows asks a port that refuses four more times, each 500 ms after the answer,
and only then reports the refusal; Linux and macOS report the first answer. A
page can time that on a port of the computer itself with any fetch or WebSocket,
so a Windows identity on a Mac answered in a few milliseconds, and a macOS
identity on Windows in two seconds.

A WebSocket to localhost asks 127.0.0.1 and then [::1], and Firefox tries the
name once more 250 ms later, on 127.0.0.1 only: the refusal of that second try is
the one the page learns of. The app says network:ipv4Only for an identity without
a proxy, and then localhost had only 127.0.0.1: the first try ended the
WebSocket, and a server that listens on [::1] could not be reached.

What PASS means, for an identity of each OS on every host:
    * fetch and WebSocket learn of a closed port of 127.0.0.1 and [::1] as late
      as on that OS, and a WebSocket to localhost as late as its second try;
    * a port with a server still answers at once;
    * localhost opens a server that listens on [::1] only.

    python browser/tests/playwright/patches/identity-refused-connections.py
"""

import asyncio
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

# What Windows waits before it reports a refusal, in ms.
WAIT = 2000
# When Firefox tries a name a second time, in ms.
SECOND_TRY = 250
# What a slow machine may add.
SLACK = 1500

PROBE = """async ([name, url]) => {
  const start = performance.now();
  const outcome = await (name === 'fetch'
    ? fetch(url, {mode: 'no-cors', cache: 'no-store'}).then(() => 'answered', () => 'refused')
    : new Promise(done => {
        const socket = new WebSocket(url.replace(/^http/, 'ws'));
        socket.onopen = () => done('answered');
        socket.onclose = () => done('refused');
      }));
  return [outcome, Math.round(performance.now() - start)];
}"""


async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 15\r\n"
                     b"Connection: close\r\n\r\n<!doctype html>")
        await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    writer.close()


def closed_port() -> int:
    """A port nothing listens on, on either loopback address."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


async def main() -> int:
    from camoufox.async_api import AsyncCamoufox

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    only_v6 = await asyncio.start_server(serve, "::1", 0)
    v6_port = only_v6.sockets[0].getsockname()[1]
    passed = True

    def check(label: str, ok: bool, got) -> None:
        nonlocal passed
        passed &= ok
        print(f"  {'PASS' if ok else 'FAIL'} {label}: {got}", flush=True)

    for name in ("windows", "macos", "linux"):
        print(name, flush=True)
        wait = WAIT if name == "windows" else 0
        async with AsyncCamoufox(**launch_kwargs(os=name, i_know_what_im_doing=True,
                                                 config={"network:ipv4Only": True})) as browser:
            page = await browser.new_page()
            await page.goto(f"http://127.0.0.1:{port}/")
            for probe, host, late in (("fetch", "127.0.0.1", 0), ("fetch", "[::1]", 0), ("webSocket", "127.0.0.1", 0),
                                      ("webSocket", "[::1]", 0), ("webSocket", "localhost", SECOND_TRY)):
                outcome, ms = await page.evaluate(PROBE, [probe, f"http://{host}:{closed_port()}/"])
                least = wait + late if wait else 0
                check(f"{probe} to a closed port of {host}",
                      outcome == "refused" and least <= ms + 20 and ms < least + SLACK, f"{outcome} in {ms} ms")
            for label, host in (("a port with a server", f"127.0.0.1:{port}"),
                                ("localhost with a server on [::1] only", f"localhost:{v6_port}")):
                outcome, ms = await page.evaluate(PROBE, ["fetch", f"http://{host}/"])
                check(f"fetch to {label}", outcome == "answered" and ms < SLACK, f"{outcome} in {ms} ms")
    server.close()
    only_v6.close()
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
