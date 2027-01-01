"""
Num Lock is the one of the OS the page is told.

On Windows and Linux it is a state of the keyboard that every event of the mouse
and the keyboard tells. macOS has none: Firefox calls it on there for the keys of
the number pad and the arrows only, its key has the name Clear, and Option is
AltGraph too. A macOS identity on a computer with Num Lock on told it with each
move of the mouse (zzz-identity-command-key.patch). The key right of the space bar
is AltGraph in many layouts of the two others, and a second Option key on a Mac.

The keys come from the X server, so the guard needs xdotool and runs on Linux.

    python browser/tests/playwright/patches/num-lock.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import hidden_display, resolve_binary  # noqa: E402

PAGE = """<!doctype html><title>NUMLOCK</title><body style="margin:0;height:9000px"><p id="log"></p><script>
  const seen = [];
  for (const type of ['mousedown', 'keydown']) addEventListener(type, (e) => {
    seen.push([e.code || 'mouse', e.key || '', e.keyCode || 0, e.getModifierState('NumLock'), e.getModifierState('AltGraph')]);
    log.textContent = JSON.stringify(seen);
  });
</script>"""
# Without Num Lock, with it, with Alt, and with AltGraph. 87 is the key 1 of the number pad.
HAND = "click 1 key Num_Lock click 1 key a key 87 key Down keydown Alt_L click 1 keyup Alt_L " \
       "keydown ISO_Level3_Shift click 1 keyup ISO_Level3_Shift key Num_Lock"


def expected(os_name):
    mac = os_name == "macos"
    lock = ["NumLock", "Clear", 12, False, False] if mac else ["NumLock", "NumLock", 144]
    return [
        ["mouse", "", 0, False, False],
        lock,
        ["mouse", "", 0, not mac, False],
        ["KeyA", "a", 65, not mac, False],
        ["Numpad1", "1", 97, True, False],
        ["ArrowDown", "ArrowDown", 40, True, False],
        ["AltLeft", "Alt", 18, not mac, mac],
        ["mouse", "", 0, not mac, mac],
        ["mouse", "Alt" if mac else "AltGraph", 225 if os_name == "linux" else 18, not mac, True],
        ["mouse", "", 0, not mac, True],
        lock,
    ]


def probe(binary, os_name):
    from camoufox.fingerprints import Screen
    from camoufox.sync_api import Camoufox

    with Camoufox(executable_path=str(binary), headless=False, os=os_name, i_know_what_im_doing=True,
                  screen=Screen(max_width=1920, max_height=1080)) as browser:
        page = browser.new_page()
        page.set_content(PAGE)
        window = subprocess.run(["xdotool", "search", "--sync", "--onlyvisible", "--name", "NUMLOCK"],
                                check=True, capture_output=True, text=True).stdout.split()[-1]
        subprocess.run(["xdotool", "mousemove", "--window", window, "300", "400", *HAND.split()], check=True)
        page.wait_for_function("() => document.getElementById('log').textContent.split('[\"NumLock\"').length > 2")
        seen = page.evaluate("() => JSON.parse(document.getElementById('log').textContent)")
    # Whether the lock is on during a press of its own key depends on the X server.
    return [event[:3] if event[1] == "NumLock" else event for event in seen]


def main() -> int:
    if not shutil.which("xdotool"):
        raise SystemExit("xdotool is required for this guard")
    failures = []
    with hidden_display("1920x1080"):
        for os_name in ("windows", "macos", "linux"):
            seen = probe(resolve_binary(), os_name)
            print(f"  {os_name:8} {seen}")
            if seen != expected(os_name):
                failures.append(f"{os_name}: {seen}, not {expected(os_name)}")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS Num Lock is the one of the claimed OS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
