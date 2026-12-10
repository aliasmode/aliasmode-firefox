"""
Verify the ICE agent behind the proxy runs its checks as stock Firefox does
when the peer cannot be reached: also after an ICE restart, and without the
connection failing before ICE does.

Behind a proxy that relays no UDP the ICE agent behind the proxy shows the page
what stock Firefox on the identity's network would show (ci/tribal-rules.yml:
no-made-up-srflx). Its checks ran once. Measured on stock Firefox 159 with a
peer that answers no check:
    * an answer that names a candidate: "checking" / "connecting" at once,
      "failed" 11.1 s later; the DTLS transport is "new" until then;
    * an answer that names none: no change, "failed" after 5.0 s;
    * the answer to an ICE restart starts the checks again, also from "failed":
      with a candidate "checking" (connectionState stays "failed") and "failed"
      11.1 s later; without one no change and 5.0 s for the peer to send one,
      which gives "checking" and 11.1 s; a candidate after the 5.0 s changes
      nothing.
Ours stayed "failed" after the first failure whatever the restart's answer
said, kept the first timer when the restart's answer named no candidate, and
showed connectionState "failed" with a failed DTLS transport a few
milliseconds after the first answer, while ICE was still "checking": a state
stock never shows, on every connection behind such a proxy.

What PASS means, behind an HTTP proxy with the app's prefs:
    * 1 s after an answer with a candidate: "checking", "connecting", DTLS
      "new"; ICE fails not sooner than 10 s after it, then DTLS is "failed"
      and the data channel's transport "closed";
    * the restart's answer with a candidate gives "checking" again, with
      connectionState still "failed", and "failed" not sooner than 10 s later;
    * a restart's answer without a candidate during "checking" fails between
      4 s and 7 s after it;
    * from "failed", a candidate 1 s after such an answer gives "checking",
      and one 7 s after it gives nothing.
The times are the page's own, between two of its events.

    python browser/tests/playwright/patches/webrtc-ice-restart-checks.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

SPOOFED_IP = "203.0.113.9"
STUN = "stun:198.51.100.2:3478"
PAGE = b"<!doctype html><title>proxied</title><body>"
# What the AliasMode app sets behind a proxy (firefox-worker.mjs).
APP_PREFS = {
    "media.peerconnection.ice.proxy_only": True,
    "media.peerconnection.ice.default_address_only": True,
    "media.peerconnection.ice.no_host": True,
}

# Runs one connection through its steps and returns what the page saw: the
# events with the page's own clock, and the snapshots the steps asked for. The
# peer never learns a candidate of ours and names none, or one nobody answers
# at: a peer that cannot be reached.
RUN = r"""async (a) => {
  const t0 = performance.now();
  const T = () => Math.round(performance.now() - t0);
  const log = [], snaps = {}, marks = {};
  const pc = new RTCPeerConnection({iceServers: [{urls: a.stun}]});
  const peer = new RTCPeerConnection();
  const ev = (k, v) => log.push([T(), k, v]);
  pc.onicegatheringstatechange = () => ev('gathering', pc.iceGatheringState);
  pc.oniceconnectionstatechange = () => ev('ice', pc.iceConnectionState);
  pc.onconnectionstatechange = () => ev('conn', pc.connectionState);
  let onNull = null;
  pc.onicecandidate = e => {
    ev('cand', e.candidate ? e.candidate.candidate : null);
    if (!e.candidate && onNull) onNull();
  };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const lines = d => d ? d.sdp.split('\r\n').filter(l => l.startsWith('a=candidate:')) : [];
  const strip = sdp => sdp.split('\r\n')
    .filter(l => !l.startsWith('a=candidate:') && !l.startsWith('a=end-of-candidates')).join('\r\n');
  const dead = 'candidate:0 1 UDP 2122252543 198.51.100.77 50000 typ host';
  pc.createDataChannel('probe');
  for (const [op, x] of a.steps) {
    if (op === 'offer') {
      const ended = new Promise(r => { onNull = r; });
      await pc.setLocalDescription(await pc.createOffer());
      if (x !== 'no wait') await Promise.race([ended, sleep(20000)]);
      onNull = null;
    } else if (op === 'answer') {
      await peer.setRemoteDescription({type: 'offer', sdp: strip(pc.localDescription.sdp)});
      await peer.setLocalDescription(await peer.createAnswer());
      let sdp = strip(peer.localDescription.sdp);
      if (x === 'candidate') sdp = sdp.replace(/(a=mid:[^\r\n]*\r\n)/g, '$1a=' + dead + '\r\n');
      await pc.setRemoteDescription({type: 'answer', sdp});
    } else if (op === 'candidate') {
      await pc.addIceCandidate({candidate: dead, sdpMid: pc.localDescription.sdp.match(/a=mid:(\S+)/)[1]});
    } else if (op === 'restart') pc.restartIce();
    else if (op === 'rollback') await pc.setLocalDescription({type: 'rollback'});
    else if (op === 'sleep') await sleep(x);
    else if (op === 'failed') {
      const until = performance.now() + 20000;
      while (pc.iceConnectionState !== 'failed' && performance.now() < until) await sleep(20);
    } else if (op === 'mark') marks[x] = T();
    else if (op === 'snap') {
      const local = [];
      let dtls = null;
      (await pc.getStats()).forEach(s => {
        if (s.type === 'local-candidate') local.push(s.candidateType + ' ' + s.protocol + ' ' + s.port);
        if (s.type === 'transport') dtls = s.dtlsState;
      });
      snaps[x] = {ice: pc.iceConnectionState, conn: pc.connectionState, gathering: pc.iceGatheringState,
                  dtls, sctp: pc.sctp.state, local: local.sort(), current: lines(pc.currentLocalDescription),
                  pending: lines(pc.pendingLocalDescription)};
    }
  }
  pc.close();
  peer.close();
  return {log, snaps, marks};
}"""


async def run_cases(cases: dict) -> dict:
    """Each case's connection, all at once, in a page behind an HTTP proxy of
    this guard's own. No STUN server exists: the answers are the ones of the
    ICE agent behind the proxy. The steps run in the page's own world, as a
    site's script does."""
    from camoufox.async_api import AsyncCamoufox

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = await reader.readline()
            while (await reader.readline()) not in (b"\r\n", b""):
                pass
            if not request.startswith(b"CONNECT "):
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                             b"Content-Length: %d\r\n\r\n%s" % (len(PAGE), PAGE))
                await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()

    proxy = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = proxy.sockets[0].getsockname()[1]
    async with AsyncCamoufox(headless=True, os="linux", config={"webrtc:ipv4": SPOOFED_IP},
                             proxy={"server": f"http://127.0.0.1:{port}"}, geoip=False,
                             firefox_user_prefs=APP_PREFS, main_world_eval=True, i_know_what_im_doing=True,
                             executable_path=str(resolve_binary())) as browser:
        page = await browser.new_page()
        await page.goto("http://parity.test/")
        results = await asyncio.gather(*(page.evaluate("mw:" + RUN, {"stun": STUN, "steps": steps})
                                         for steps in cases.values()))
    proxy.close()
    return dict(zip(cases, results))


def first(result: dict, kind: str, value, after: int):
    """When the page first saw this event after a mark, or None."""
    return next((at for at, k, v in result["log"] if k == kind and v == value and at >= after), None)


CASES = {
    "restart with a candidate": [
        ["offer"], ["mark", "answer"], ["answer", "candidate"], ["sleep", 1000], ["snap", "checking"],
        ["failed"], ["snap", "failed"], ["restart"], ["offer"], ["mark", "restart"], ["answer", "candidate"],
        ["sleep", 1000], ["snap", "restarted"], ["failed"]],
    "restart without a candidate while checking": [
        ["offer"], ["answer", "candidate"], ["sleep", 2000], ["restart"], ["offer"], ["mark", "restart"],
        ["answer", "none"], ["failed"]],
    "candidate in the grace time": [
        ["offer"], ["answer", "none"], ["failed"], ["restart"], ["offer"], ["answer", "none"], ["sleep", 1000],
        ["mark", "candidate"], ["candidate"], ["sleep", 500], ["snap", "checking"], ["failed"]],
    "candidate after the grace time": [
        ["offer"], ["answer", "none"], ["failed"], ["restart"], ["offer"], ["answer", "none"], ["sleep", 7000],
        ["mark", "late"], ["candidate"], ["sleep", 2000], ["snap", "end"]],
}


def expect(failures: list, label: str, snap: dict, **wanted) -> None:
    for key, value in wanted.items():
        if snap[key] != value:
            failures.append(f"{label}: {key} is {snap[key]!r}, stock has {value!r}")


def check(results: dict) -> list:
    failures = []

    r = results["restart with a candidate"]
    expect(failures, "1 s after an answer with a candidate", r["snaps"]["checking"],
           ice="checking", conn="connecting", dtls="new", sctp="connecting")
    failed = first(r, "ice", "failed", r["marks"]["answer"])
    if failed is None or failed - r["marks"]["answer"] < 10000:
        failures.append(f"first checks: failed at {failed}, answer at {r['marks']['answer']}")
    expect(failures, "after the checks failed", r["snaps"]["failed"],
           ice="failed", conn="failed", dtls="failed", sctp="closed")
    expect(failures, "1 s after the restart's answer with a candidate", r["snaps"]["restarted"],
           ice="checking", conn="failed")
    again = first(r, "ice", "failed", r["marks"]["restart"])
    if again is None or again - r["marks"]["restart"] < 10000:
        failures.append(f"checks of the restart: failed at {again}, restart at {r['marks']['restart']}")

    r = results["restart without a candidate while checking"]
    failed = first(r, "ice", "failed", 0)
    if failed is None or not 4000 <= failed - r["marks"]["restart"] < 7000:
        failures.append(f"restart without a candidate while checking: failed at {failed}, "
                        f"restart at {r['marks']['restart']}; stock fails 5.0 s after its answer")

    r = results["candidate in the grace time"]
    expect(failures, "a candidate 1 s after the restart's answer", r["snaps"]["checking"], ice="checking")
    again = first(r, "ice", "failed", r["marks"]["candidate"])
    if again is None or again - r["marks"]["candidate"] < 10000:
        failures.append(f"a candidate in the grace time: failed at {again}, candidate at {r['marks']['candidate']}")

    r = results["candidate after the grace time"]
    late = [event for event in r["log"] if event[1] in ("ice", "conn") and event[0] >= r["marks"]["late"]]
    if late or r["snaps"]["end"]["ice"] != "failed":
        failures.append(f"a candidate after the grace time changed the state: {late}, {r['snaps']['end']['ice']}")
    return failures


async def main() -> int:
    results = await run_cases(CASES)
    for label, r in results.items():
        print(f"  {label}: {[e for e in r['log'] if e[1] in ('ice', 'conn')]} marks {r['marks']}")
    failures = check(results)
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: the checks behind the proxy start again with an ICE restart, and the connection fails with ICE")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
