"""
Verify WebRTC candidate ports are the ones the identity's OS would give out.

A UDP candidate's port is the ephemeral port the OS gave its socket: 32768-60999
on Linux (the kernel's ip_local_port_range), 49152-65535 on Windows and macOS.
The host kernel picked it, so a Windows or macOS identity on a Linux host showed
Linux ports in its host candidates, and in the srflx candidate that reuses the
host port: ports the claimed OS could not have used.

Windows hands them out one after the other, from one counter for the whole
computer. On a Windows host that counter showed a page which profiles share the
computer, so behind a proxy, where no UDP leaves this host, every identity counts
on its own. Without one a Windows host keeps its kernel's ports: binding another
makes the Windows firewall ask the user.

The probe gathers several peer connections against a STUN server on this host that
answers, so the run needs no network and every connection gets a real srflx
candidate. Twelve connections make a range that is off by one OS fail almost every run, while a correct one
always passes.

What PASS means: for a Windows, a macOS and a Linux identity, every UDP host
and srflx candidate port is inside that OS's range; behind a proxy the ports of a
Windows identity are also next to each other and those of the others are not, and
none is one that the kernel of a Windows host gave out meanwhile.

    python browser/tests/playwright/patches/webrtc-port-range.py
"""

import asyncio
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import AnsweringStun, resolve_binary  # noqa: E402

RANGES = {"windows": (49152, 65535), "macos": (49152, 65535), "linux": (32768, 60999)}
CONNECTIONS = 12

PROBE = """async ([iceServers, count]) => {
  const gather = async () => {
    const pc = new RTCPeerConnection({iceServers});
    const ports = {host: [], srflx: []};
    const done = new Promise(resolve => {
      setTimeout(resolve, 30000);
      pc.onicecandidate = e => {
        if (!e.candidate) return resolve();
        const m = e.candidate.candidate.match(/ UDP \\d+ \\S+ (\\d+) typ (host|srflx)/);
        if (m) ports[m[2]].push(Number(m[1]));
      };
    });
    pc.createDataChannel('probe');
    await pc.setLocalDescription(await pc.createOffer());
    await done;
    pc.close();
    return ports;
  };
  const all = await Promise.all(Array.from({length: count}, gather));
  return {host: all.flatMap(p => p.host), srflx: all.flatMap(p => p.srflx)};
}"""


def kernel_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("", 0))
        return probe.getsockname()[1]


async def gather(os_name: str, ice_servers: list, **launch) -> dict:
    from camoufox.async_api import AsyncCamoufox

    async with AsyncCamoufox(headless=True, os=os_name, config={"webrtc:ipv4": "203.0.113.9"},
                             i_know_what_im_doing=True,
                             executable_path=str(resolve_binary()), **launch) as browser:
        page = await browser.new_page()
        await page.goto("about:blank")
        return await page.evaluate(PROBE, [ice_servers, CONNECTIONS])


async def main() -> int:
    stun = AnsweringStun()
    passed = True

    def report(label: str, ports: list, wrong: str) -> None:
        nonlocal passed
        passed = passed and not wrong
        print(f"  {'FAIL' if wrong else 'PASS'} {label}: {len(ports)} ports {sorted(ports)}{wrong and ': ' + wrong}")

    for os_name, (lo, hi) in RANGES.items():
        def range_error(ports: list) -> str:
            return "" if len(ports) >= CONNECTIONS and all(lo <= p <= hi for p in ports) else (
                f"expected {CONNECTIONS} or more, all in {lo}-{hi}")

        if (sys.platform, os_name) != ("win32", "linux"):
            for kind, ports in (await gather(os_name, [{"urls": stun.url}])).items():
                report(f"{os_name} {kind}", ports, range_error(ports))

        before = kernel_port()
        ports = (await gather(os_name, [], proxy={"server": "http://127.0.0.1:9"}))["host"]
        kernels = range(before, kernel_port()) if sys.platform == "win32" else ()
        near = all(min((p - ports[0]) % 16384, (ports[0] - p) % 16384) <= 4 * CONNECTIONS for p in ports)
        report(f"{os_name} host behind a proxy", ports, range_error(ports)
               or ("" if near == (os_name == "windows") else f"next to each other: {near}")
               or ("the kernel's" if any(p in kernels for p in ports) else ""))
    stun.close()
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
