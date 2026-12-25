"""
Verify the rollback of an ICE restart's offer behind a proxy without UDP leaves
what stock Firefox leaves: the candidates of before the restart, and no gather
of its own.

Behind such a proxy the ICE agent behind the proxy gathers (ci/tribal-rules.yml:
no-made-up-srflx), once per set of credentials. A rollback gives the transport
its old credentials back, and the agent took that for one more ICE restart: it
gathered a third time, with new ports under the old ufrag, added those
candidates to currentLocalDescription, and getStats() listed them. Measured on
stock Firefox 159:
    * rollback while the restart gathers: "complete" and the null candidate
      2 ms later, no more candidates; after the restart's gather ended: no
      event at all;
    * currentLocalDescription and getStats() have the candidates of before the
      restart again; while the restart's offer waits for its answer getStats()
      lists no local candidate, and after the answer the restart's;
    * checks that ran run their 11.1 s again from the rollback;
    * the next offer gathers the restart anew.

What PASS means, behind an HTTP proxy with the app's prefs:
    * no candidate arrives after the rollback resolved, and gathering is
      "complete" 1.5 s later;
    * currentLocalDescription's candidates and getStats()'s local candidates
      are those of before the restart; none is pending;
    * getStats() lists no local candidate while the restart's offer is
      pending, and three with other ports after its answer;
    * after a rollback during "checking", ICE fails not sooner than 10 s
      after it;
    * the offer after the rollback gathers host and srflx candidates on a new
      port.
The times and the order are the page's own.

    python browser/tests/playwright/patches/webrtc-ice-restart-rollback.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

SPOOFED_IP = "203.0.113.9"
STUN = "stun:9.9.9.9:3478"
PAGE = b"<!doctype html><title>proxied</title><body>"
# What the AliasMode app sets behind a proxy (firefox-worker.mjs).
APP_PREFS = {
    "media.peerconnection.ice.proxy_only": True,
    "media.peerconnection.ice.default_address_only": True,
}

# Runs one connection through its steps and returns what the page saw: the
# events with the page's own clock, and the snapshots the steps asked for. The
# peer never learns a candidate of ours and names none, or one nobody answers
# at: a peer that cannot be reached.
RUN = r"""async (a) => {
  const t0 = performance.now();
  const T = () => Math.round(performance.now() - t0);
  const log = [], snaps = {}, marks = {}, places = {};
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
    } else if (op === 'mark') { marks[x] = T(); places[x] = log.length; }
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
  return {log, snaps, marks, places};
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
    "rollback while the restart gathers": [
        ["offer"], ["answer", "candidate"], ["sleep", 3000], ["snap", "before"], ["restart"],
        ["offer", "no wait"], ["sleep", 5], ["rollback"], ["mark", "rolled back"], ["sleep", 1500], ["mark", "settled"],
        ["snap", "after"], ["failed"], ["mark", "again"], ["offer"], ["snap", "again"]],
    "rollback after the restart gathered": [
        ["offer"], ["answer", "candidate"], ["sleep", 1000], ["snap", "before"], ["restart"], ["offer"],
        ["snap", "pending"], ["rollback"], ["mark", "rolled back"], ["sleep", 1500], ["mark", "settled"],
        ["snap", "after"]],
    "restart with its answer": [
        ["offer"], ["answer", "candidate"], ["sleep", 500], ["snap", "before"], ["restart"], ["offer"],
        ["answer", "candidate"], ["sleep", 300], ["snap", "after"]],
}


def ports(lines: list) -> set:
    """The ports of candidate lines or of getStats() entries, without TCP's: 9 in a line, 0 in an entry since 163."""
    return {line.split()[5] if line.startswith("a=") else line.split()[2] for line in lines} - {"9", "0"}


def restored(label: str, r: dict) -> list:
    failures = []
    before, after = r["snaps"]["before"], r["snaps"]["after"]
    # By place in the log: a candidate from just before the rollback can have the same millisecond.
    start, end = r["places"]["rolled back"], r["places"]["settled"]
    late = [event for event in r["log"][start:end] if event[1] == "cand" and event[2]]
    if late:
        failures.append(f"candidates after the rollback: {late}")
    if after["gathering"] != "complete":
        failures.append(f"gathering is {after['gathering']!r} 1.5 s after the rollback")
    if after["current"] != before["current"]:
        failures.append(f"currentLocalDescription has {after['current']}, before the restart {before['current']}")
    if after["local"] != before["local"]:
        failures.append(f"getStats() has {after['local']}, before the restart {before['local']}")
    if after["pending"]:
        failures.append(f"candidates still pending: {after['pending']}")
    return [f"{label}: {f}" for f in failures]


def check(results: dict) -> list:
    label = "rollback while the restart gathers"
    r = results[label]
    failures = restored(label, r)
    failed = first(r, "ice", "failed", 0)
    if failed is None or failed - r["marks"]["rolled back"] < 10000:
        failures.append(f"{label}: failed at {failed}, rollback at {r['marks']['rolled back']}; "
                        "stock's checks run 11.1 s from the rollback")
    again = [event[2] for event in r["log"][r["places"]["again"]:] if event[1] == "cand" and event[2]]
    kinds = {(line.split()[7], line.split()[2].lower()) for line in again}
    if kinds != {("host", "udp"), ("host", "tcp"), ("srflx", "udp")}:
        failures.append(f"{label}: the next offer gathered {again}")
    if not ports(r["snaps"]["again"]["pending"]) or \
            ports(r["snaps"]["again"]["pending"]) & ports(r["snaps"]["before"]["current"]):
        failures.append(f"{label}: the next offer has no port of its own: {r['snaps']['again']['pending']}")

    label = "rollback after the restart gathered"
    r = results[label]
    failures += restored(label, r)
    if r["snaps"]["pending"]["local"]:
        failures.append(f"{label}: getStats() lists {r['snaps']['pending']['local']} while the restart's offer "
                        "is pending; stock lists none")
    quiet = r["log"][r["places"]["rolled back"]:r["places"]["settled"]]
    if quiet:
        failures.append(f"{label}: events after the rollback: {quiet}")

    label = "restart with its answer"
    r = results[label]
    before, after = r["snaps"]["before"]["local"], r["snaps"]["after"]["local"]
    if len(after) != 3 or ports(after) & ports(before):
        failures.append(f"{label}: getStats() has {after}, before the restart {before}")
    return failures


async def main() -> int:
    results = await run_cases(CASES)
    for label, r in results.items():
        print(f"  {label}: {r['log']} marks {r['marks']}")
    failures = check(results)
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: the rollback of an ICE restart's offer leaves the candidates of before the restart")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
