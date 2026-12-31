"""
Under Wayland a page reads a window where it was asked to be.

A Wayland desktop tells no application where its windows are, so stock Firefox
reads each at 0,0 and moveTo does nothing. No window of Windows or macOS is like
that: every profile with such an identity had its window at one place, and a
pop-up stood at -8,-31, beyond the edge of the screen
(zzz-identity-window-place.patch). The shadow GTK draws around a window is 3 px
higher below it than at its sides, and a page read that too
(zzz-identity-window-frame.patch).

On a private Wayland desktop (labwc without a screen, where GTK draws every
frame, as on GNOME), for each of the two identities:

  first     the window has the frame of the claimed OS on every side and stands
            on its screen
  moved     moved by 200,50, it reads that much further, and a click agrees
  full      full screen is at 0,0, on a screen smaller than the claimed one too,
            and the place from before is back after it
  pop-up    reads the place that window.open and moveTo gave it, in the corner
            of the screen too; without one it stands 22 px beside its opener, and
            without a size it is as large (zzz-identity-window-frame.patch). One
            nearly as high as the screen has the size that was asked for
            (CamoufoxWindow.sys.mjs)

A Linux identity reads 0,0, as stock Firefox does.

    python browser/tests/playwright/patches/window-place-wayland.py
"""

import contextlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from helpers import resolve_binary  # noqa: E402

spec = importlib.util.spec_from_file_location("window_geometry", HERE / "window-geometry.py")
geometry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(geometry)

PLACE = (120, 60)
SCREEN = {"screen.width": 1366, "screen.height": 768, "screen.availLeft": 0, "screen.availWidth": 1366,
          "window.outerWidth": 900, "window.outerHeight": 600,
          "window.screenX": PLACE[0], "window.screenY": PLACE[1], "allowMainWorld": True}
# The platform, the available area's top and height, the border at the left, the
# right and the bottom, and the title bar of a pop-up.
IDENTITIES = {
    "windows": ("Win32", 0, 720, 8, 31),
    "macos": ("MacIntel", 25, 692, 0, 28),
    "linux": ("Linux x86_64", 0, 768, None, None),
}
LABWC = "<labwc_config><core><decoration>client</decoration></core></labwc_config>"
OPEN = "mw:(window.p = open('about:blank', 'p', '{}'), true)"
POPUP = """mw:({ screen: [p.screenX, p.screenY], outer: [p.outerWidth, p.outerHeight],
                inner: [p.innerWidth, p.innerHeight] })"""
PAINTED = "mw:new Promise(done => p.requestAnimationFrame(() => p.requestAnimationFrame(() => done(true))))"


@contextlib.contextmanager
def wayland_desktop():
    """A labwc of its own; yields the environment that a browser finds it by."""
    runtime = tempfile.mkdtemp(prefix="window-place-wayland-")
    (Path(runtime) / "rc.xml").write_text(LABWC)
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "SWAYSOCK")}
    env.update(XDG_RUNTIME_DIR=runtime, WLR_BACKENDS="headless", WLR_LIBINPUT_NO_DEVICES="1", WLR_RENDERER="pixman")
    with open(Path(runtime) / "log", "w") as log:
        proc = subprocess.Popen(["labwc", "-C", runtime], env=env, stdout=log, stderr=log)
    try:
        deadline = time.time() + 15
        while not (sockets := [p for p in Path(runtime).glob("wayland-*") if p.suffix != ".lock"]):
            if time.time() > deadline or proc.poll() is not None:
                raise SystemExit("FAIL: labwc did not start\n" + (Path(runtime) / "log").read_text()[-2000:])
            time.sleep(0.1)
        yield {"XDG_RUNTIME_DIR": runtime, "WAYLAND_DISPLAY": sockets[0].name, "XDG_SESSION_TYPE": "wayland",
               "GDK_BACKEND": "wayland", "MOZ_ENABLE_WAYLAND": "1"}
    finally:
        proc.terminate()
        proc.wait(10)
        shutil.rmtree(runtime, ignore_errors=True)


def until(read, wanted, seconds=10):
    """The last value of read(), which is asked until it is the wanted one."""
    deadline = time.time() + seconds
    while (value := read()) != wanted and time.time() < deadline:
        time.sleep(0.1)
    return value


def check(binary, name, env, failures):
    platform, top, height, border, title = IDENTITIES[name]
    config = {**SCREEN, "navigator.platform": platform, "screen.availTop": top, "screen.availHeight": height}
    profile = tempfile.mkdtemp(prefix=f"window-place-{name}-")
    with geometry.launch(binary, profile, env, config=config, headless=False) as context:
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(geometry.PAGE)
        m = geometry.marionette(profile)
        try:
            time.sleep(2)  # The place is held until a second after the first paint.
            first = page.evaluate(geometry.GEOMETRY)
            m.js(geometry.CHROME_WINDOW + f" w.moveTo({PLACE[0] + 200}, {PLACE[1] + 50}); return true;")
            x, y = first["screen"]
            moved_to = [x + 200, y + 50] if border is not None else [0, 0]
            moved = until(lambda: page.evaluate(geometry.GEOMETRY)["screen"], moved_to)
            page.evaluate(geometry.LISTEN)
            page.mouse.click(100, 100)
            click = page.evaluate("mw:window.__click")
            full = {}
            for wanted, on in (([[0, 0], [1280, 720]], "true"), ([moved_to, first["outer"]], "false")):
                m.js(geometry.CHROME_WINDOW + f" w.fullScreen = {on}; return true;")
                full[on] = until(lambda: [(g := page.evaluate(geometry.GEOMETRY))["screen"], g["outer"]], wanted), wanted
        finally:
            m.close()
        print(f"{name}: first {first}, moved {moved}, click {click}, full screen {full}")
        if moved != moved_to:
            failures.append(f"{name}: a window at {first['screen']} moved by 200,50 reads {moved}, not {moved_to}")
        for on, (got, wanted) in full.items():
            if got != wanted:
                failures.append(f"{name}: with full screen {on} the window reads {got}, not {wanted}")
        if border is None:
            if first["screen"] != [0, 0]:
                failures.append(f"{name}: the window reads {first['screen']}, not 0,0 as in stock Firefox")
            return
        (ow, oh), (iw, ih) = first["outer"], first["inner"]
        frame = [first["mozInner"][0] - x, oh - ih - (first["mozInner"][1] - y), ow - iw]
        if frame != [border, border, 2 * border]:
            failures.append(f"{name}: the frame is {frame} at the left, the bottom and both sides, not {border} each")
        if x < 0 or y < top or x + ow > 1366 or y + oh > top + height:
            failures.append(f"{name}: the window {ow}x{oh} at {x},{y} is not on the claimed screen")
        if not click or [click["screen"][i] - click["client"][i] for i in (0, 1)] != click["mozInner"]:
            failures.append(f"{name}: the click {click} is not where the page reads the window")

        page.evaluate(OPEN.format("left=300,top=200,width=400,height=300"))
        opened = until(lambda: page.evaluate(POPUP)["screen"], [300, 200])
        page.evaluate("mw:(p.moveTo(500, 260), true)")
        placed = until(lambda: page.evaluate(POPUP)["screen"], [500, 260])
        popup = page.evaluate(POPUP)
        page.evaluate("mw:(p.close(), true)")
        beside = [moved_to[0] + 22, moved_to[1] + 22]
        free = {}
        for features, key, size in (("width=410,height=310", "inner", [410, 310]), ("popup", "outer", first["outer"])):
            page.evaluate(OPEN.format(features))
            wanted = [beside, size]
            free[features] = until(lambda: [(p := page.evaluate(POPUP))["screen"], p[key]], wanted), wanted
            page.evaluate("mw:(p.close(), true)")
        page.evaluate(OPEN.format("left=0,top=0,width=400,height=300"))
        corner = until(lambda: page.evaluate(POPUP)["screen"], [0, top])
        # The module read the size too early in some pop-ups only, so open several.
        high = {}
        for height in range(520, 570, 10):
            page.evaluate("mw:(p.close(), true)")
            page.evaluate(OPEN.format(f"left=300,top=80,width=400,height={height}"))
            page.evaluate(PAINTED)
            high[height] = page.evaluate(POPUP)["inner"]
        print(f"{name}: a pop-up for 300,200 at {opened}, moved to 500,260 at {placed}, {popup}, for 0,0 at {corner}, without a place {free}, high {high}")
        if opened != [300, 200] or placed != [500, 260]:
            failures.append(f"{name}: a pop-up opened for 300,200 reads {opened}, and moved to 500,260 {placed}")
        if corner != [0, top]:
            failures.append(f"{name}: a pop-up opened for 0,0 reads {corner}, not 0,{top}")
        if popup["outer"][0] - popup["inner"][0] != 2 * border or popup["outer"][1] - popup["inner"][1] < title + border:
            failures.append(f"{name}: a pop-up reads {popup}, without the frame of its OS")
        for features, (got, wanted) in free.items():
            if got != wanted:
                failures.append(f"{name}: a pop-up opened with only {features!r} reads {got}, not {wanted}")
        if any(size != [400, height] for height, size in high.items()):
            failures.append(f"{name}: pop-ups 400 wide on a screen that is high enough for them read {high}")


def main() -> int:
    if not shutil.which("labwc"):
        print("SKIP: needs labwc, a Wayland desktop that runs without a screen")
        return 0
    binary = resolve_binary()
    failures = []
    with wayland_desktop() as env:
        for name in IDENTITIES:
            check(binary, name, env, failures)
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: under Wayland a page of a Windows or macOS identity reads each window where it was asked to be")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
