"""
The events of the computer's own mouse and keyboard are those of the OS the page is told.

Recorded with a real hand in stock Firefox 163 on each OS:
- A right click opens the menu with the press on macOS and Linux, on Windows after
  the release.
- `detail` of its contextmenu is 1, but 0 on macOS.
- `detail` of a mousemove is 0. On Windows it is the click count while the mouse
  is within 3 pixels of its last release.
- keydown and keypress of a key have one timeStamp on Windows and macOS.
driven-right-click-order.py has the clicks of Playwright, driven-input-timestamp-grid.py the
times on Linux.

The input comes from the X server (xdotool) or from SendInput on Windows. The app
sets the pref of the menu, as this guard does.

    python browser/tests/playwright/patches/native-input-events.py
"""

import contextlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import hidden_display, resolve_binary  # noqa: E402

PAGE = """<!doctype html><title>NATIVEINPUT</title><body style="margin:0;height:9000px"><p id="log">[]</p><script>
  const seen = [];
  const on = (type, read) => addEventListener(type, (e) => {
    seen.push([type, ...read(e)]);
    log.textContent = JSON.stringify(seen);
    if (type === 'contextmenu') e.preventDefault();
  }, true);
  for (const type of ['mousedown', 'mouseup', 'mousemove', 'auxclick', 'contextmenu']) on(type, (e) => [e.button, e.detail]);
  for (const type of ['keydown', 'keypress']) on(type, (e) => [e.timeStamp]);
</script>"""
LOG = "JSON.parse(document.getElementById('log').textContent)"
KEYS = 10


class XHand:
    """The X server's mouse and keyboard."""

    def __init__(self) -> None:
        self.window = self.do("search", "--sync", "--onlyvisible", "--name", "NATIVEINPUT").split()[-1]

    @staticmethod
    def do(*words: str) -> str:
        return subprocess.run(["xdotool", *words], check=True, capture_output=True, text=True).stdout

    def to(self, x: int, y: int) -> None:
        self.do("mousemove", "--window", self.window, str(x), str(y))

    def click(self, button: int) -> None:
        self.do("click", str(button))

    def key(self) -> None:
        self.do("key", "a")


class WindowsHand:
    """SendInput of Windows."""

    PRESS = {1: 0x2, 3: 0x8}  # MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_RIGHTDOWN; the release is the next bit

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self.user32 = ctypes.windll.user32
        self.point = wintypes.POINT
        self.window = 0
        found = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def look(window, _):
            title = ctypes.create_unicode_buffer(256)
            self.user32.GetWindowTextW(window, title, 256)
            if "NATIVEINPUT" in title.value:
                self.window = window
            return True

        deadline = time.time() + 30
        while not self.window and time.time() < deadline:
            self.user32.EnumWindows(found(look), 0)
            time.sleep(0.1)
        # Windows gives the foreground only to a process that had the last input.
        self.user32.keybd_event(0x12, 0, 0, 0)
        self.user32.SetForegroundWindow(self.window)
        self.user32.keybd_event(0x12, 0, 2, 0)

    def to(self, x: int, y: int) -> None:
        import ctypes

        point = self.point(x, y)
        self.user32.ClientToScreen(self.window, ctypes.byref(point))
        width, height = self.user32.GetSystemMetrics(0), self.user32.GetSystemMetrics(1)
        # Half a pixel further, so that the 65536 steps of the screen meet the pixel itself.
        self.user32.mouse_event(0x8001, (point.x * 2 + 1) * 32768 // width, (point.y * 2 + 1) * 32768 // height, 0, 0)

    def click(self, button: int) -> None:
        self.user32.mouse_event(self.PRESS[button], 0, 0, 0, 0)
        self.user32.mouse_event(self.PRESS[button] * 2, 0, 0, 0, 0)

    def key(self) -> None:
        self.user32.keybd_event(0x41, 0x1E, 0, 0)
        self.user32.keybd_event(0x41, 0x1E, 2, 0)


def expected(os_name):
    """The events of a left click, two moves away from it and one back, and a right click there."""
    click = 1 if os_name == "windows" else 0
    menu = ["contextmenu", 2, 0 if os_name == "macos" else 1]
    release = [["mouseup", 2, 1], ["auxclick", 2, 1]]
    return [
        ["mousemove", 0, 0], ["mousedown", 0, 1], ["mouseup", 0, 1],
        ["mousemove", 0, click], ["mousemove", 0, 0], ["mousemove", 0, 0],
        ["mousedown", 2, 1], *(release + [menu] if os_name == "windows" else [menu] + release),
    ]


def probe(binary, os_name):
    from camoufox.fingerprints import Screen
    from camoufox.sync_api import Camoufox

    with Camoufox(executable_path=str(binary), headless=False, os=os_name, i_know_what_im_doing=True,
                  screen=Screen(max_width=1920, max_height=1080),
                  firefox_user_prefs={"ui.context_menus.after_mouseup": os_name == "windows"}) as browser:
        page = browser.new_page()
        page.set_content(PAGE)
        hand = WindowsHand() if sys.platform == "win32" else XHand()
        want = expected(os_name)

        def wait(count):
            with contextlib.suppress(Exception):  # a missing event shows in the comparison
                page.wait_for_function(f"() => {LOG}.length >= {count}", timeout=10_000)
            return page.evaluate(f"() => {LOG}")

        # The mouse comes to rest in the page before the events count.
        for x in (250, 260):
            hand.to(x, 400)
            page.wait_for_timeout(300)
        start = len(wait(1))
        steps = [(1, lambda: hand.to(300, 400)), (3, lambda: hand.click(1)), (4, lambda: hand.to(302, 401)),
                 (5, lambda: hand.to(340, 400)), (6, lambda: hand.to(302, 400)), (len(want), lambda: hand.click(3))]
        for count, step in steps:
            step()
            seen = wait(start + count)[start:]
        for _ in range(KEYS):
            hand.key()
            page.wait_for_timeout(37)
        keys = wait(start + len(seen) + 2 * KEYS)[start + len(seen):]
    same = sum(a[0] == "keydown" and b[0] == "keypress" and a[1] == b[1] for a, b in zip(keys[::2], keys[1::2]))
    return seen, want, len(keys), same


def main() -> int:
    if sys.platform == "darwin":
        print("PASS (skipped): a Mac posts input only for a program with the right to control it")
        return 0
    if sys.platform != "win32" and not shutil.which("xdotool"):
        raise SystemExit("xdotool is required for this guard")
    failures = []
    with contextlib.nullcontext() if sys.platform == "win32" else hidden_display("1920x1080"):
        for os_name in ("windows", "macos", "linux"):
            seen, want, keys, same = probe(resolve_binary(), os_name)
            print(f"  {os_name:8} {seen} keys {keys}, of them pairs with one time {same}")
            if seen != want:
                failures.append(f"{os_name}: {seen}, stock has {want}")
            if keys != 2 * KEYS or os_name != "linux" and same != KEYS:
                failures.append(f"{os_name}: {same} of {KEYS} keys ({keys} events) have one time for keydown and keypress")
    for failure in failures:
        print(f"FAIL {failure}")
    if not failures:
        print("PASS the events of the mouse and the keyboard are those of the claimed OS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
