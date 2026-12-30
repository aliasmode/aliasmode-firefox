"""
Input under a Windows identity is stamped on the Windows system tick.

Windows stamps each input message with its tick count (GetMessageTime): whole
milliseconds that advance in steps of 15.625 ms. People's recordings on stock
159.0 (private, a mouse and a touchpad) put every gap between pointermoves,
keydowns and mouse wheel events on that grid: 15, 16, 31, 32, 47 ms and so
on. macOS stamps input from a high-resolution clock, as a driven event
always was.

The guard moves, types and wheels under a Windows identity and checks that
every gap between two input events is a whole number of milliseconds that a
run of 15.625 ms ticks can span. Gaps are taken within the mouse and wheel
events, which the parent process stamps, and within the keys, which the
content process stamps. Under a macOS identity it checks that most gaps are
not on the tick. It does the same with moves, clicks, keys, composed letters
and wheel notches of the X server, which carry the time of the host as a
user's own do.

Both events of a key, the keydown and the keypress, have the time of the native
key on Windows and macOS, 15 of 15 on stock 163.0. GTK makes the two one after
the other, so 18 of 36 were a millisecond or more apart.

    python browser/tests/playwright/patches/driven-input-timestamp-grid.py
"""

import http.server
import math
import shutil
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import hidden_display, resolve_binary  # noqa: E402

PAGE = b"""<!doctype html><html><title>TICKS</title><body style="margin:0;height:3000px">
<input id="field" style="margin:200px"><script>
  const seen = [];
  for (const type of TYPES)
    addEventListener(type, (e) => {
      for (const c of (type === 'pointermove' ? e.getCoalescedEvents() : [e])) seen.push([type, c.timeStamp]);
      document.body.dataset.seen = JSON.stringify(seen);
    }, true);
</script></body></html>"""
TYPES = ["pointermove", "pointerdown", "pointerup", "keydown", "keypress", "keyup", "compositionstart",
         "compositionend", "wheel"]
TICK = 15.625


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE.replace(b"TYPES", repr(TYPES).encode()))


def on_grid(gap):
    whole = round(gap)
    if abs(gap - whole) > 0.05:
        return False
    k = round(whole / TICK)
    return whole in {math.floor(k * TICK), math.ceil(k * TICK)}


def by_hand():
    """60 moves, 6 keys, 6 accented letters, 6 clicks and 6 wheel notches that reach the browser from the X server."""
    window = subprocess.run(["xdotool", "search", "--sync", "--onlyvisible", "--name", "TICKS"],
                            check=True, capture_output=True, text=True).stdout.split()[-1]
    moves = [word for i in range(60)
             for word in ("mousemove", "--window", window, str(100 + i * 7), str(400 + i % 9), "sleep", "0.019")]
    rest = [word for action in ("key a", "key dead_acute key e", "click 1", "click 5")
            for word in [*action.split(), "sleep", "0.037"] * 6]
    subprocess.run(["xdotool", *moves, *rest], check=True)


def gaps(seen):
    found = []
    for keys in (False, True):
        stamps = sorted(t for type, t in seen if type.startswith(("key", "composition")) == keys)
        found += [b - a for a, b in zip(stamps, stamps[1:]) if b > a]
    return found


def apart(seen):
    """How long after its keydown each keypress is."""
    return [t - before for (_, before), (type, t) in zip(seen, seen[1:]) if type == "keypress"]


def probe(binary, os_name):
    from camoufox.fingerprints import Screen
    from camoufox.sync_api import Camoufox

    # getCoalescedEvents() needs a secure context, which a loopback http page is.
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # Timer clamping jitters each stamp by up to a millisecond, on Windows too; the
    # recordings were made without it, so the guard reads the stamps unclamped.
    prefs = {"privacy.reduceTimerPrecision": False}
    try:
        with Camoufox(executable_path=str(binary), headless=False, os=os_name, firefox_user_prefs=prefs,
                      screen=Screen(max_width=1920, max_height=1080), i_know_what_im_doing=True) as browser:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_address[1]}/")
            for i in range(60):
                page.mouse.move(100 + i * 7, 100 + i * 3)
                page.wait_for_timeout(7 + i % 5)
            page.click("#field")
            page.keyboard.type("timestamps", delay=23)
            for _ in range(6):
                page.mouse.wheel(0, 100)
                page.wait_for_timeout(37)
            events = []
            for hand in (lambda: None, by_hand):
                hand()
                page.wait_for_timeout(200)
                events.append(page.evaluate("() => JSON.parse(document.body.dataset.seen || '[]')"))
    finally:
        server.shutdown()
    driven, both = events
    hand = both[len(driven):]
    missing = set(TYPES) - {type for type, _ in hand}
    if missing:
        raise SystemExit(f"FAIL: no {sorted(missing)} came from the X server")
    return {"driven": (gaps(driven), apart(driven)), "by hand": (gaps(hand), apart(hand))}


def main() -> int:
    if not shutil.which("xdotool"):
        raise SystemExit("xdotool is required for this guard")
    failures = []
    with hidden_display("1920x1080"):
        windows = probe(resolve_binary(), "windows")
        macos = probe(resolve_binary(), "macos")
    for kind in windows:
        found = windows[kind][0]
        off = [round(g, 3) for g in found if not on_grid(g)]
        print(f"  windows, {kind}: {len(off)} of {len(found)} gaps off the tick")
        if len(found) < 50 or off:
            failures.append(f"windows, {kind}: {len(off)} of {len(found)} gaps off the 15.625 ms tick: {off[:8]}")
        found = macos[kind][0]
        share = sum(map(on_grid, found)) / max(1, len(found))
        print(f"  macos, {kind}: {share:.0%} of {len(found)} gaps on the tick")
        if len(found) < 50 or share > 0.5:
            failures.append(f"macos, {kind}: {share:.0%} of {len(found)} gaps on the Windows tick; macOS stamps at high resolution")
        for name, (_, both) in (("windows", windows[kind]), ("macos", macos[kind])):
            late = [round(ms, 3) for ms in both if ms]
            print(f"  {name}, {kind}: {len(late)} of {len(both)} keypresses at another time than their keydown")
            if len(both) < 6 or late:
                failures.append(f"{name}, {kind}: {len(late)} of {len(both)} keypresses at another time than their keydown: {late[:8]}")
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: input has the times of the claimed OS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
