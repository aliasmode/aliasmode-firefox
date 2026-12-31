r"""
Verify window geometry a page reads is the real window, inside the screen the
identity claims (CamoufoxWindow.sys.mjs), with the config the AliasMode app
sends: a Windows identity (fitDesktopPersona) whose available area is the
screen less the 48 px taskbar, at 0,0, as Firefox's baseline protection reports
it, and a first window larger than that area. Read from the page's own world,
a page must see:

  first     outerWidth/outerHeight no larger than screen.availWidth/availHeight,
            and never smaller than innerWidth/innerHeight
  position  screenX/screenY inside the claimed available area, and
            mozInnerScreenX/Y no further from them than the window frame
  frame     the invisible resize border of a window on Windows, where the
            browser runs on another system (zzz-identity-window-frame.patch): 8 px
            at the left, the right and the bottom, and at the top too of a window
            as large as the available area, which reaches past the screen by it,
            as a maximized window on Windows does. All sizes and positions below
            are with it
  pointer   a real click's screenX - clientX equal to mozInnerScreenX; an event
            the page builds keeps the screenX it was given
  resize    a resize past the claimed area is undone
  maximize  on a real screen larger than the claimed one, a maximize gives the
            window the claimed available area at availLeft/availTop, and a
            second maximize brings back the window from before; on a real
            screen no larger than the claimed one, a maximize stays maximized,
            also right after startup
  fullscreen  a window that leaves fullscreen has its size from before, also on
            a real screen larger than the claimed area: the size that the
            window has at that moment was taken for a resize past that area
  own       an identity of the system the browser runs on, on a real screen no
            larger than the claimed one: every window is left as the system
            made it, as in stock, where a window is larger than the available
            area too (on Windows when it is maximized with a small or hidden
            taskbar, or snapped to a side); on a larger real screen a resize
            past the claimed area is undone. It used to be undone on both, and
            a maximize with a 40 px taskbar gave a window that was not
            maximized
  label     the aliasmode:windowLabel config leads the browser window's title,
            while the page's document.title is untouched
  elsewhere on a real desktop whose available area does not start at 0,0 (a
            dock on the left and a panel on top, as on Ubuntu, or a second
            monitor), with an identity whose available area starts at
            x=1920, the window's real position, as stock Firefox reports it:
            the page reads baseline protection's 0,0 area, and screenX/Y,
            mozInnerScreenX/Y and a click's screenX where the window is, less the
            height of the panel, which Windows does not have, and no higher
            than the screen. They used to be moved by the offset between the two areas
            (window-screen-position.patch, removed), so a window at the
            desktop's corner read -70,-32.
  second    on a desktop with two monitors the claimed screen starts where the
            window's monitor does, as in stock: screen.left read 0 beside a
            screenX of 1492. In the second arrangement the first monitor is the
            right one, and smaller than the claimed screen. A pop-up there was the
            smallest window the system allows for a macOS identity, and one asked
            for beyond the screen stopped at the edge of the real one
  unclaimed without a claimed screen a pop-up is where and as large as in stock
            Firefox, on a monitor lower than the first one and at a scale of
            175 %: the monitor's place counted twice, so one of 600x741 was
            600x456, and the area was rounded, 612 px high instead of 617
  framed    under a window manager that draws its frame a moment after a window
            opens, a pop-up of another system's identity has its size and place
            from the first moment on, and with the frame of its own system it
            fits into the available area: it read -1,-20 beside that place at
            first, and 1202x706 where the area is 1200x692. One that its page
            makes larger than the area stays so, one that the person makes
            larger does not
  zoomed    a page that is zoomed before it first reads its window: at 200 % a
            window of 1000x700 on a claimed screen of 1920x1080 read the frame
            of a maximized one
  macos     a macOS identity, whose available area starts below the 25 px menu
            bar, with its window at the top of a real screen that has no
            menu bar, or above it as a maximized window on Windows is: the
            page reads the window below the menu bar, as on a Mac, at
            availTop, and mozInnerScreenY and a click's screenY as much lower
            (zz-window-menu-bar.patch); chrome code reads the real position.
            It used to read screenY 0 under an availTop of 25, and 17 for a
            window 8 px above the screen.
  placed    with window.screenX/Y, which the app draws for each profile, the
            first window of a launch opens there, and a window the user opens
            next where the system puts it, as in stock: it used to open
            exactly over the first one. A window the user moves right after
            startup stays there: it used to jump back for five seconds

  later     a window manager on Linux puts a window back a moment after it was
            asked to. The window from before was read at once: the next maximize
            brought back the maximized size, and no window went to the corner

The headless screen is the real one: MOZ_HEADLESS_WIDTH x MOZ_HEADLESS_HEIGHT,
1366x768 unless set. The elsewhere, second, unclaimed, framed and later cases run on a private Xvfb
display whose window manager the guard plays.

    python tests/patches/window-geometry.py
"""

import contextlib
import ctypes
import ctypes.util
import importlib.util
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from helpers import Marionette, hidden_display, marionette_args, marionette_env, resolve_binary  # noqa: E402

CONFIG = {
    "navigator.platform": "Win32",
    "screen.width": 1200, "screen.height": 740,
    "screen.availLeft": 0, "screen.availTop": 0, "screen.availWidth": 1200, "screen.availHeight": 692,
    "window.outerWidth": 1500, "window.outerHeight": 1000,
    "aliasmode:windowLabel": "Profile 7",
    "allowMainWorld": True,
}
# An identity drawn on a second monitor, and a desktop with a 70 px dock on the
# left and a 32 px panel on top.
ELSEWHERE = {**CONFIG, "screen.width": 1280, "screen.height": 800, "screen.availLeft": 1920,
             "screen.availWidth": 1280, "screen.availHeight": 752,
             "window.outerWidth": 900, "window.outerHeight": 600}
WORKAREA = (70, 32, 1330, 868)
# What the app sends for a macOS identity (fitDesktopPersona): the available
# area below the menu bar and above the Dock.
MACOS = {**CONFIG, "navigator.platform": "MacIntel", "screen.width": 1440, "screen.height": 900,
         "screen.availTop": 25, "screen.availWidth": 1440, "screen.availHeight": 824,
         "window.outerWidth": 1000, "window.outerHeight": 700}
# Smaller than the monitors of second_monitor().
SMALL_MACOS = {**MACOS, "screen.width": 1280, "screen.height": 800, "screen.availWidth": 1280, "screen.availHeight": 724}
MACOS_SCREEN = {"MOZ_HEADLESS_WIDTH": "1600", "MOZ_HEADLESS_HEIGHT": "1000"}
SMALL_SCREEN = {"MOZ_HEADLESS_WIDTH": "1100", "MOZ_HEADLESS_HEIGHT": "650"}
# An identity of the system this test runs on (elsewhere() needs X11).
OWN = {**CONFIG, "navigator.platform": "Linux x86_64", "screen.width": 1366, "screen.height": 768,
       "screen.availWidth": 1366, "screen.availHeight": 768,
       "window.outerWidth": 1000, "window.outerHeight": 700}
PAGE = "data:text/html,<title>probe</title><body style='margin:0'>probe</body>"
# The border of a window on Windows, which its identity reads on other systems.
FRAME = 0 if sys.platform == "win32" else 8

GEOMETRY = """mw:({
  outer: [outerWidth, outerHeight], inner: [innerWidth, innerHeight],
  screen: [screenX, screenY], mozInner: [mozInnerScreenX, mozInnerScreenY],
  avail: [screen.availLeft, screen.availTop, screen.availWidth, screen.availHeight],
  title: document.title,
})"""

LISTEN = """mw:addEventListener('click', e => {
  window.__click = {screen: [e.screenX, e.screenY], client: [e.clientX, e.clientY],
                    mozInner: [mozInnerScreenX, mozInnerScreenY]};
}, {once: true})"""

BUILT = "mw:new MouseEvent('click', {screenX: 7, screenY: 9}).screenX"

CHROME_WINDOW = 'const w = Services.wm.getMostRecentWindow("navigator:browser");'
CHROME_TITLE = CHROME_WINDOW + " return w.document.title;"
CHROME_RESIZE = CHROME_WINDOW + " w.resizeTo(2400, 1600); return true;"
CHROME_PLACE = CHROME_WINDOW + " w.moveTo(40, 30); w.resizeTo(900, 600); return true;"
CHROME_TALL = CHROME_WINDOW + " w.resizeTo(1300, 900); return true;"
CHROME_MAXIMIZE = CHROME_WINDOW + " w.maximize(); return true;"
CHROME_STATE = CHROME_WINDOW + " return w.windowState;"
CHROME_ENTER = CHROME_WINDOW + " w.fullScreen = true; return true;"
CHROME_LEAVE = CHROME_WINDOW + " w.fullScreen = false; return true;"
STATE_MAXIMIZED = 1


def check_geometry(g, where, failures):
    (ow, oh), (iw, ih) = g["outer"], g["inner"]
    left, top, width, height = g["avail"]
    if ow > width + 2 * FRAME or oh > height + 2 * FRAME:
        failures.append(f"{where}: outer {ow}x{oh} is larger than the claimed available area {width}x{height}")
    if ow < iw or oh < ih:
        failures.append(f"{where}: outer {ow}x{oh} is smaller than inner {iw}x{ih}")
    (x, y), (mx, my) = g["screen"], g["mozInner"]
    if x < left - FRAME or y < top - FRAME or x + ow > left + width + FRAME or y + oh > top + height + FRAME:
        failures.append(f"{where}: window at {x},{y} {ow}x{oh} is outside the claimed area {g['avail']}")
    if not (0 <= mx - x <= ow - iw and 0 <= my - y <= oh - ih):
        failures.append(f"{where}: mozInnerScreen {mx},{my} is not inside the window frame at {x},{y}")


@contextlib.contextmanager
def launch(binary, profile, env=None, config=CONFIG, headless=True):
    """A persistent context, launched as the app launches the engine: the
    config in CAMOU_CONFIG, through Playwright, with no viewport."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        # Marionette takes a free port, as other guards may run at the same time,
        # and writes it into the profile.
        context = p.firefox.launch_persistent_context(
            profile, executable_path=str(binary), headless=headless, args=marionette_args(),
            env={**marionette_env(), "CAMOU_CONFIG_1": json.dumps(config),
                 "CAMOU_PREFS_1": json.dumps({"marionette.port": 0}), **(env or {})},
            no_viewport=True)
        try:
            yield context
        finally:
            context.close()


def marionette(profile) -> Marionette:
    port_file = Path(profile) / "MarionetteActivePort"
    deadline = time.time() + 30
    while not port_file.exists() and time.time() < deadline:
        time.sleep(0.5)
    return Marionette(int(port_file.read_text()))


def own_system(binary, failures):
    """An identity of this system: a window taller than the claimed available
    area, on a real screen of the claimed size and on a larger one."""
    for where, env, expected in (("own, the claimed screen", {}, [1300, 900]),
                                 ("own, a larger screen", MACOS_SCREEN, [1300, 768])):
        profile = tempfile.mkdtemp(prefix="window-geometry-own-")
        with launch(binary, profile, env, config=OWN) as context:
            hold_ends = time.time() + 5.5
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(PAGE)
            m = marionette(profile)
            try:
                time.sleep(max(0.0, hold_ends - time.time()))
                m.js(CHROME_TALL)
                time.sleep(1.5)
                tall = page.evaluate(GEOMETRY)
            finally:
                m.close()
        print(f"{where}: a window made 1300x900 reads {tall['outer']}, available area {tall['avail']}")
        if tall["outer"] != expected:
            failures.append(f"{where}: a window made 1300x900 reads {tall['outer']}, not {expected}")


def frame_extents():
    """The guard that has the X11 calls of a window manager."""
    spec = importlib.util.spec_from_file_location("frame_extents", HERE / "startup-size-frame-extents.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ClientMessage(ctypes.Structure):
    """An XClientMessageEvent, padded to the size of an XEvent."""
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int), ("data", ctypes.c_long * 5), ("pad", ctypes.c_long * 24)]


def maximize_for(x, stop, put_back):
    """Maximizes a window when it asks to, and puts it back half a second after
    it asks for that."""
    wm = x.X11()
    state = wm.atom("_NET_WM_STATE")
    sides = [wm.atom(f"_NET_WM_STATE_MAXIMIZED_{side}") for side in ("VERT", "HORZ")]
    wm.set32(wm.root, "_NET_SUPPORTING_WM_CHECK", x.XA_WINDOW, [wm.root])
    wm.set32(wm.root, "_NET_SUPPORTED", x.XA_ATOM, [state, *sides])
    # A window can be gone when its turn comes; Xlib would end the process.
    ignore = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda *_: 0)
    wm.lib.XSetErrorHandler(ignore)
    wm.lib.XSelectInput(wm.dpy, ctypes.c_ulong(wm.root), ctypes.c_long(1 << 19))  # SubstructureNotifyMask
    wm.lib.XSync(wm.dpy, False)
    before = None
    while not stop.is_set():
        if not wm.lib.XPending(wm.dpy):
            time.sleep(0.02)
            continue
        event = ClientMessage()
        wm.lib.XNextEvent(wm.dpy, ctypes.byref(event))
        if event.type != 33 or event.message_type != state or event.data[1] not in sides:
            continue
        window = ctypes.c_ulong(event.window)
        if event.data[0]:
            root, left, top, width, height, border, depth = (ctypes.c_ulong(), ctypes.c_int(), ctypes.c_int(), ctypes.c_uint(),
                                                             ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint())
            wm.lib.XGetGeometry(wm.dpy, window, *(ctypes.byref(v) for v in (root, left, top, width, height, border, depth)))
            before = (left, top, width, height)
            wm.set32(event.window, "_NET_WM_STATE", x.XA_ATOM, sides)
            wm.lib.XMoveResizeWindow(wm.dpy, window, 0, 0, 1400, 900)
        elif before:
            time.sleep(0.5)
            wm.set32(event.window, "_NET_WM_STATE", x.XA_ATOM, [])
            wm.lib.XMoveResizeWindow(wm.dpy, window, *before)
            before = None
            put_back.set()
        wm.lib.XSync(wm.dpy, False)


def restored_later(binary, failures):
    """A maximize on a screen larger than the claimed one, twice, where the
    window manager puts the window back later."""
    x = frame_extents()
    config = {**CONFIG, "window.outerWidth": 900, "window.outerHeight": 600, "window.screenX": 120, "window.screenY": 40}
    with hidden_display(screen="1400x900"):
        stop, put_back = threading.Event(), threading.Event()
        manager = threading.Thread(target=maximize_for, args=(x, stop, put_back))
        manager.start()
        profile = tempfile.mkdtemp(prefix="window-geometry-later-")
        try:
            with launch(binary, profile, config=config, headless=False) as context:
                hold_ends = time.time() + 5.5
                page = context.pages[0] if context.pages else context.new_page()
                page.goto(PAGE)
                m = marionette(profile)

                def reads(wanted):
                    deadline = time.time() + 10
                    while (got := [(g := page.evaluate(GEOMETRY))["screen"], g["outer"]]) != wanted and time.time() < deadline:
                        time.sleep(0.1)
                    return got
                try:
                    time.sleep(max(0.0, hold_ends - time.time()))
                    first = reads([[120 - FRAME, 40], [900 + 2 * FRAME, 600 + FRAME]])
                    m.js(CHROME_MAXIMIZE)
                    put_back.wait(10)
                    full = [[-FRAME, -FRAME], [1200 + 2 * FRAME, 692 + 2 * FRAME]]
                    maximized = reads(full)
                    put_back.clear()
                    m.js(CHROME_MAXIMIZE)
                    put_back.wait(10)
                    again = reads(first)
                finally:
                    m.close()
        finally:
            stop.set()
            manager.join()
    print(f"later: before {first}, maximized {maximized}, maximized again {again}")
    if maximized != full:
        failures.append(f"later: a maximize gave a window at {maximized[0]}, {maximized[1]}, not {full[1]} at {full[0]}")
    if again != first:
        failures.append(f"later: a second maximize gave a window at {again[0]}, {again[1]}, not the one from before")


def elsewhere(binary, failures):
    """The window's real position on a desktop whose available area does not
    start at 0,0, for an identity drawn on a second monitor."""
    x = frame_extents()
    with hidden_display(screen="1400x900"):
        # The EWMH workarea a desktop's window manager announces; GDK reads it
        # as the screen's available area.
        x11 = x.X11()
        x11.set32(x11.root, "_NET_SUPPORTING_WM_CHECK", x.XA_WINDOW, [x11.root])
        x11.set32(x11.root, "_NET_SUPPORTED", x.XA_ATOM,
                  [x11.atom("_NET_WORKAREA"), x11.atom("_NET_CURRENT_DESKTOP")])
        x11.set32(x11.root, "_NET_CURRENT_DESKTOP", x.XA_CARDINAL, [0])
        x11.set32(x11.root, "_NET_WORKAREA", x.XA_CARDINAL, list(WORKAREA))
        profile = tempfile.mkdtemp(prefix="window-geometry-elsewhere-")
        with launch(binary, profile, config=ELSEWHERE, headless=False) as context:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(PAGE)
            m = marionette(profile)
            try:
                corner = page.evaluate(GEOMETRY)
                real_corner = m.js(CHROME_WINDOW + " return [w.screenX, w.screenY];")
                m.js(CHROME_WINDOW + " w.moveTo(300, 100); return true;")
                deadline = time.time() + 10
                while m.js(CHROME_WINDOW + " return [w.screenX, w.screenY];") != [300, 100]:
                    if time.time() > deadline:
                        failures.append("elsewhere: the window never reached 300,100")
                        return
                    time.sleep(0.2)
                moved = page.evaluate(GEOMETRY)
                page.evaluate(LISTEN)
                page.mouse.click(100, 100)
                time.sleep(0.5)
                click = page.evaluate("mw:window.__click")
            finally:
                m.close()
    print(f"elsewhere: at {real_corner} the page read {corner}; at [300, 100] {moved}, click {click}")
    for where, g, real in (("elsewhere, first", corner, real_corner), ("elsewhere, moved", moved, [300, 100])):
        if g["avail"] != [0, 0, 1280, 752]:
            failures.append(f"{where}: the page reads the available area {g['avail']}, "
                            "not baseline protection's 1280x752 at 0,0")
        expected = [real[0] - FRAME, max(real[1] - (WORKAREA[1] if FRAME else 0), 0)]
        if g["screen"] != expected:
            failures.append(f"{where}: the page reads the window at {g['screen']}, not where it is, {expected}")
        if not (0 <= g["mozInner"][0] - g["screen"][0] <= g["outer"][0] - g["inner"][0]
                and 0 <= g["mozInner"][1] - g["screen"][1] <= g["outer"][1] - g["inner"][1]):
            failures.append(f"{where}: mozInnerScreen {g['mozInner']} is not inside the window frame at {g['screen']}")
    if not click:
        failures.append("elsewhere: the click never reached the page")
    elif any(abs(click["screen"][i] - click["client"][i] - round(click["mozInner"][i])) > 1 for i in (0, 1)):
        failures.append(f"elsewhere: click screen {click['screen']} - client {click['client']} "
                        f"!= mozInnerScreen {click['mozInner']}")


class MonitorInfo(ctypes.Structure):
    """RandR's XRRMonitorInfo."""
    _fields_ = [("name", ctypes.c_ulong), ("primary", ctypes.c_int), ("automatic", ctypes.c_int),
                ("noutput", ctypes.c_int), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("width", ctypes.c_int), ("height", ctypes.c_int), ("mwidth", ctypes.c_int),
                ("mheight", ctypes.c_int), ("outputs", ctypes.POINTER(ctypes.c_ulong))]


def split_display(wm, monitors):
    """Gives a display these monitors, each (left, top, width, height)."""
    randr = ctypes.CDLL(ctypes.util.find_library("Xrandr") or "libXrandr.so.2")
    randr.XRRGetMonitors.restype = ctypes.POINTER(MonitorInfo)
    root, count = ctypes.c_ulong(wm.root), ctypes.c_int()
    outputs = randr.XRRGetMonitors(wm.dpy, root, True, ctypes.byref(count))[0].outputs
    for i, (left, top, width, height) in enumerate(monitors):
        # Xvfb has one output. GDK shows a monitor only if its first output is connected, and finds that of the
        # next monitor behind an empty list: the last one has it.
        monitor = MonitorInfo(name=wm.atom(f"guard-{i}"), noutput=int(i == len(monitors) - 1), x=left, y=top, width=width,
                              height=height, mwidth=width // 4, mheight=height // 4, outputs=outputs)
        randr.XRRSetMonitor(wm.dpy, root, ctypes.byref(monitor))
    wm.lib.XSync(wm.dpy, False)


def second_monitor(binary, failures, monitors):
    """On each of these monitors the claimed screen starts at the monitor's corner,
    with a Mac's menu bar there, and a pop-up has the size and the place it was asked for."""
    for config, frame, bar in ((CONFIG, FRAME, 0), (SMALL_MACOS, 0, 25)):
        config = {**config, "window.outerWidth": 900, "window.outerHeight": 600}
        profile = tempfile.mkdtemp(prefix="window-geometry-second-")
        with hidden_display(screen="2800x900"):
            split_display(frame_extents().X11(), monitors)
            with launch(binary, profile, config=config, headless=False) as context:
                page = context.pages[0] if context.pages else context.new_page()
                page.goto(PAGE)
                m = marionette(profile)

                def reads(what, page, values, expected):
                    deadline = time.time() + 10
                    while (got := page.evaluate(f"mw:[{values}]")) != expected and time.time() < deadline:
                        time.sleep(0.1)
                    said = f"second: {config['navigator.platform']}, {what} reads {got}"
                    print(said)
                    if got != expected:
                        failures.append(f"{said}, not {expected}")

                def popup(left, top):
                    with context.expect_page() as opened:
                        page.evaluate(f"mw:void window.open('', '', 'width=420,height=310,left={left},top={top}')")
                    return opened.value

                try:
                    for left, top, width, _ in sorted(monitors):
                        m.js(CHROME_WINDOW + f" w.moveTo({left + 100}, {top + 100}); return true;")
                        # A monitor smaller than the claimed screen has the menu bar of that screen itself.
                        reads(f"the window at {left + 100},{top + 100}", page, "screen.left, screen.top, screenX, screenY",
                              [left, top, left + 100 - frame, top + 100 + (bar if width >= config["screen.width"] else 0)])
                        small = popup(left + 300, top + 220)
                        reads("its pop-up", small, "screenX, screenY, innerWidth, innerHeight", [left + 300, top + 220, 420, 310])
                        small.close()
                    reads("a pop-up beyond the last monitor", popup(9999, 9999), "screenX + outerWidth, screenY + outerHeight",
                          [left + config["screen.availWidth"], top + bar + config["screen.availHeight"]])
                finally:
                    m.close()


def unclaimed(binary, failures):
    """Pop-ups without a claimed screen. The numbers are those of stock Firefox 163.0b7."""
    read = "[w.screenX, w.screenY, w.outerWidth, w.outerHeight]"
    for monitors, scale, asked in (
            ([(0, 312, 1366, 768), (1366, 0, 1920, 1080)], "1.0",
             {"width=600,height=700": [0, 312, 600, 741], "left=100,top=350,width=600,height=700": [100, 339, 600, 741]}),
            ([(0, 0, 1920, 1080)], "1.75",
             {"width=9999,height=9999": [0, 0, 1097, 617], "left=100,top=350,width=600,height=700": [100, 0, 600, 617]})):
        width = max(left + width for left, _, width, _ in monitors)
        prefs = {"CAMOU_PREFS_1": json.dumps({"marionette.port": 0, "layout.css.devPixelsPerPx": scale})}
        with hidden_display(screen=f"{width}x1080"):
            split_display(frame_extents().X11(), monitors)
            with launch(binary, tempfile.mkdtemp(prefix="window-geometry-unclaimed-"), prefs,
                        config={"allowMainWorld": True}, headless=False) as context:
                page = context.pages[0] if context.pages else context.new_page()
                page.goto(PAGE)
                for features, expected in asked.items():
                    got = page.evaluate(f"mw:(() => {{ const w = open('', '', '{features}'); const read = {read}; w.close(); return read; }})()")
                    said = f"unclaimed: on {monitors[0]} at {scale}, a pop-up with {features} reads {got}"
                    print(said)
                    if got != expected:
                        failures.append(f"{said}, not {expected}")


def framed(binary, failures):
    """The pop-ups of an identity of another system, under a window manager whose
    frame, that of openbox, comes after a window is mapped."""
    x = frame_extents()
    left, right, top, bottom = 1, 1, 20, 5
    read = "[w.screenX, w.screenY, w.outerWidth, w.outerHeight, w.mozInnerScreenX, w.mozInnerScreenY]"
    # What a page reads of a pop-up: its size around the content, and where the content of the window starts in it.
    for config, (around, above), (inset, title), bar in ((CONFIG, (16, 80), (8, 72), 0), (SMALL_MACOS, (0, 69), (0, 69), 25)):
        config = {**config, "window.outerWidth": 900, "window.outerHeight": 600, "window.screenX": 120, "window.screenY": 40}
        width, height = config["screen.availWidth"], config["screen.availHeight"]
        name = config["navigator.platform"]
        profile = tempfile.mkdtemp(prefix="window-geometry-framed-")
        with hidden_display(screen="1400x900"):
            wm = x.X11()
            wm.advertise_frame_extents()
            with launch(binary, profile, config=config, headless=False) as context:
                hold_ends = time.time() + 5.5
                page = context.pages[0] if context.pages else context.new_page()
                page.goto(PAGE)
                m = marionette(profile)

                def draw_frame(window):
                    """Moves the content inside the frame, and waits until the browser counts that."""
                    wm.set32(window, "_NET_FRAME_EXTENTS", x.XA_CARDINAL, [left, right, top, bottom])
                    until(lambda: m.js(CHROME_WINDOW + " return w.outerWidth - w.document.documentElement.clientWidth;"), left + right)

                def until(value, expected):
                    deadline = time.time() + 10
                    while (got := value()) != expected and time.time() < deadline:
                        time.sleep(0.05)
                    return got

                try:
                    known = [wm.browser_window()]
                    draw_frame(known[0])
                    time.sleep(max(0.0, hold_ends - time.time()))
                    for what, features, at, size in (
                            ("the largest pop-up", "width=9999,height=9999", (0, bar), (width, height)),
                            ("a pop-up beyond the corner", "width=300,height=200,left=9999,top=9999",
                             (width - 300 - around, bar + height - 200 - above), (300 + around, 200 + above)),
                            ("a pop-up at 100,90", "width=300,height=200,left=100,top=90", (100, 90), (300 + around, 200 + above))):
                        expected = [*at, *size, at[0] + inset, at[1] + title]
                        now = page.evaluate(f"mw:(() => {{ const w = window.popup = open('', '', '{features}'); return {read}; }})()")
                        window = wm.browser_window(known)
                        known.append(window)
                        geometry = m.js(CHROME_WINDOW + " return [w.screenX, w.screenY];")
                        wm.lib.XMoveWindow(wm.dpy, x.ctypes.c_ulong(window), geometry[0] + left, geometry[1] + top)
                        draw_frame(window)
                        later = until(lambda: page.evaluate(f"mw:(w => {read})(popup)"), expected)
                        print(f"framed: {name}, {what} reads {now}, with its frame {later}")
                        for when, got in (("at once", now), ("with its frame", later)):
                            if got != expected:
                                failures.append(f"framed: {name}, {what} reads {got} {when}, not {expected}")
                        if what != "a pop-up at 100,90":
                            page.evaluate("mw:popup.close()")
                    size = "mw:[popup.outerWidth, popup.outerHeight]"
                    page.evaluate("mw:popup.resizeTo(1390, 880)")
                    until(lambda: page.evaluate(size), [1390, 880])
                    time.sleep(1)  # Long enough for an answer to it.
                    by_page = page.evaluate(size)
                    m.js(CHROME_WINDOW + " w.resizeTo(1395, 885); return true;")
                    by_person = until(lambda: page.evaluate(size), [width, height])
                finally:
                    m.close()
        print(f"framed: {name}, a pop-up made 1390x880 by its page reads {by_page}, then made larger by the person {by_person}")
        if by_page != [1390, 880]:
            failures.append(f"framed: {name}, a pop-up that its page makes 1390x880 reads {by_page}")
        if by_person != [width, height]:
            failures.append(f"framed: {name}, a pop-up that the person makes larger than the screen reads {by_person}, "
                            f"not the available area {width}x{height}")


def macos(binary, failures):
    """A macOS identity's window at the top of a real screen with no menu bar,
    and above it, where a maximized window's resize border is on Windows."""
    profile = tempfile.mkdtemp(prefix="window-geometry-macos-")
    with launch(binary, profile, MACOS_SCREEN, config=MACOS) as context:
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(PAGE)
        m = marionette(profile)
        try:
            for y in (0, -8):
                if macos_at(m, page, y, failures):
                    return
        finally:
            m.close()


def zoomed(binary, failures):
    """A page that is zoomed before it first reads its window: a normal and a maximized one."""
    normal = {**CONFIG, "screen.width": 1920, "screen.height": 1080, "screen.availWidth": 1920, "screen.availHeight": 1032,
              "window.outerWidth": 1000, "window.outerHeight": 700, "window.screenX": 120, "window.screenY": 40}
    # On a screen as small as the one of CONFIG the first window opens maximized. At 110 % Firefox
    # divides the window by 1.1 and the screen by 60/55.
    for config, zoom, window in ((normal, 2, (120 - FRAME, 40, 1000 + 2 * FRAME, 700 + FRAME)),
                                 (CONFIG, 1.1, (-FRAME, -FRAME, 1200 + 2 * FRAME, 692 + 2 * FRAME))):
        expected = [round(value / zoom) for value in window]
        profile = tempfile.mkdtemp(prefix="window-geometry-zoomed-")
        with launch(binary, profile, config=config) as context:
            m = marionette(profile)
            try:
                m.js(CHROME_WINDOW + f" w.gBrowser.selectedBrowser.fullZoom = {zoom}; return true;")
            finally:
                m.close()
            deadline = time.time() + 10
            while (read := context.pages[0].evaluate("mw:[screenX, screenY, outerWidth, outerHeight]")) != expected and time.time() < deadline:
                time.sleep(0.1)
        print(f"zoomed: at {zoom:.0%} the window reads {read}")
        if read != expected:
            failures.append(f"zoomed: a page at {zoom:.0%} reads its window as {read}, not {expected}")


def placed_window(binary, failures):
    """The first window where the identity puts it until it is moved, and the next one elsewhere."""
    profile = tempfile.mkdtemp(prefix="window-geometry-placed-")
    config = {**CONFIG, "window.outerWidth": 900, "window.outerHeight": 600, "window.screenX": 120, "window.screenY": 40}
    with launch(binary, profile, config=config):
        m = marionette(profile)
        try:
            first = m.js(CHROME_WINDOW + " return [w.screenX, w.screenY];")
            time.sleep(1.5)  # The hold ends a second after the first paint.
            m.js(CHROME_WINDOW + " w.moveTo(200, 90); return true;")
            m.js(CHROME_WINDOW + " w.OpenBrowserWindow(); return true;")
            time.sleep(4)
            windows = m.js("return [...Services.wm.getEnumerator('navigator:browser')].map(w => [w.screenX, w.screenY]);")
        finally:
            m.close()
    print(f"placed: the first window at {first}, then at {windows[0]}, the second at {windows[1:]}")
    if first != [120, 40]:
        failures.append(f"placed: the first window opens at {first}, not at 120,40")
    if windows[0] != [200, 90]:
        failures.append(f"placed: a window moved to 200,90 right after startup is at {windows[0]}")
    if len(windows) != 2 or windows[1] == [120, 40]:
        failures.append(f"placed: the second window opens at {windows[1:]}, not where the system puts it")


def macos_at(m, page, y, failures):
    """The macOS case with the real window at 40,y; True when it never got there."""
    where = f"macos at y={y}"
    m.js(CHROME_WINDOW + f" w.moveTo(40, {y}); return true;")
    deadline = time.time() + 10
    while (real := m.js(CHROME_WINDOW + " return [w.screenX, w.screenY];")) != [40, y]:
        if time.time() > deadline:
            failures.append(f"{where}: the window never got there (at {real})")
            return True
        time.sleep(0.2)
    top = page.evaluate(GEOMETRY)
    page.evaluate(LISTEN)
    page.mouse.click(100, 100)
    time.sleep(0.5)
    click = page.evaluate("mw:window.__click")
    print(f"{where}: at {real} the page read {top}, click {click}")
    if top["avail"][1] != 25:
        failures.append(f"{where}: the page reads the available area {top['avail']}, not below the menu bar")
    if top["screen"] != [40, top["avail"][1]]:
        failures.append(f"{where}: a window at the top of the screen reads {top['screen']}, "
                        f"not below the menu bar at availTop {top['avail'][1]}")
    if not (0 <= top["mozInner"][1] - top["screen"][1] <= top["outer"][1] - top["inner"][1]):
        failures.append(f"{where}: mozInnerScreen {top['mozInner']} is not inside the window frame at {top['screen']}")
    if not click:
        failures.append(f"{where}: the click never reached the page")
    elif any(abs(click["screen"][i] - click["client"][i] - round(click["mozInner"][i])) > 1 for i in (0, 1)):
        failures.append(f"{where}: click screen {click['screen']} - client {click['client']} "
                        f"!= mozInnerScreen {click['mozInner']}")
    return False


def main() -> int:
    binary = resolve_binary()
    failures = []
    profile = tempfile.mkdtemp(prefix="window-geometry-")
    with launch(binary, profile) as context:
        # The window loaded before the launch returned; the startup hold ends five seconds after that.
        hold_ends = time.time() + 5.5
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(PAGE)
        time.sleep(1)
        first = page.evaluate(GEOMETRY)
        print(f"first:  {first}")
        check_geometry(first, "first", failures)

        page.evaluate(LISTEN)
        page.mouse.click(100, 100)
        time.sleep(0.5)
        click = page.evaluate("mw:window.__click")
        built = page.evaluate(BUILT)
        print(f"click:  {click}, page-built event screenX {built}")
        if not click:
            failures.append("pointer: the click never reached the page")
        elif any(abs(click["screen"][i] - click["client"][i] - round(click["mozInner"][i])) > 1 for i in (0, 1)):
            failures.append(f"pointer: screen {click['screen']} - client {click['client']} != mozInnerScreen {click['mozInner']}")
        if built != 7:
            failures.append(f"pointer: a page-built MouseEvent reads screenX {built}, not the 7 it was given")

        m = marionette(profile)
        try:
            chrome_title = m.js(CHROME_TITLE)
            m.js(CHROME_RESIZE)
            time.sleep(2)
            resized = page.evaluate(GEOMETRY)
            print(f"resize: {resized}")
            check_geometry(resized, "resize", failures)

            # The real 1366x768 screen is larger than the claimed 1200x692 area.
            time.sleep(max(0.0, hold_ends - time.time()))
            m.js(CHROME_PLACE)
            time.sleep(1)
            placed = page.evaluate(GEOMETRY)
            m.js(CHROME_MAXIMIZE)
            time.sleep(1.5)
            maximized = page.evaluate(GEOMETRY)
            m.js(CHROME_MAXIMIZE)
            time.sleep(1.5)
            again = page.evaluate(GEOMETRY)
            m.js(CHROME_ENTER)
            time.sleep(1.5)
            full = page.evaluate(GEOMETRY)
            m.js(CHROME_LEAVE)
            time.sleep(1.5)
            back = page.evaluate(GEOMETRY)
        finally:
            m.close()
        print(f"maximize: before {placed['outer']} at {placed['screen']}, maximized {maximized['outer']} at "
              f"{maximized['screen']}, maximized again {again['outer']} at {again['screen']}")
        # Placed at 40,30 with 900x600.
        if placed["outer"] != [900 + 2 * FRAME, 600 + FRAME] or placed["screen"] != [40 - FRAME, 30]:
            failures.append(f"frame: a window of 900x600 at 40,30 reads {placed['outer']} at {placed['screen']}")
        if placed["mozInner"][0] != 40:
            failures.append(f"frame: the page's own position moved to {placed['mozInner']}")
        check_geometry(maximized, "maximize", failures)
        if maximized["outer"] != [1200 + 2 * FRAME, 692 + 2 * FRAME] or maximized["screen"] != [-FRAME, -FRAME]:
            failures.append(f"maximize: on a larger real screen a maximize gave {maximized['outer']} at {maximized['screen']}, "
                            "not the claimed available area 1200x692 at 0,0 and its border")
        if (again["outer"], again["screen"]) != (placed["outer"], placed["screen"]):
            failures.append(f"maximize: a second maximize gave {again['outer']} at {again['screen']}, "
                            f"not the window from before, {placed['outer']} at {placed['screen']}")
        print(f"fullscreen: {full['outer']}, then {back['outer']} at {back['screen']}")
        if full["outer"] != [1366, 768]:
            failures.append(f"fullscreen: the window is {full['outer']}, not the real screen, 1366x768")
        if (back["outer"], back["screen"]) != (again["outer"], again["screen"]):
            failures.append(f"fullscreen: a window that left it is {back['outer']} at {back['screen']}, "
                            f"not the one from before, {again['outer']} at {again['screen']}")

    # A real 1100x650 screen is smaller than the claimed area. Maximize at once, inside the startup hold.
    small = tempfile.mkdtemp(prefix="window-geometry-small-")
    with launch(binary, small, SMALL_SCREEN) as context:
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(PAGE)
        m = marionette(small)
        try:
            m.js(CHROME_MAXIMIZE)
            time.sleep(1.5)
            state = m.js(CHROME_STATE)
        finally:
            m.close()
        held = page.evaluate(GEOMETRY)
    print(f"maximize on a smaller screen: state {state}, {held}")
    check_geometry(held, "maximize on a smaller screen", failures)
    if state != STATE_MAXIMIZED or held["outer"] != [1100 + 2 * FRAME, 650 + 2 * FRAME]:
        failures.append(f"maximize: on a real screen smaller than the claimed one the window is in state {state} "
                        f"at {held['outer']}, not maximized at 1100x650 and its border")

    own_system(binary, failures)
    elsewhere(binary, failures)
    second_monitor(binary, failures, [(0, 0, 1400, 900), (1400, 60, 1400, 840)])
    second_monitor(binary, failures, [(1400, 60, 1000, 700), (0, 0, 1400, 900)])
    unclaimed(binary, failures)
    framed(binary, failures)
    restored_later(binary, failures)
    macos(binary, failures)
    placed_window(binary, failures)
    zoomed(binary, failures)

    print(f"label:  window title {chrome_title!r}, page title {first['title']!r}")
    if not chrome_title.startswith("Profile 7 — "):
        failures.append(f"label: the window title {chrome_title!r} does not start with the label")
    if first["title"] != "probe":
        failures.append(f"label: the page's document.title is {first['title']!r}, not 'probe'")

    print()
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: pages read the real window, inside the claimed screen and where it really is, a maximize "
          "keeps to that screen, a window that leaves fullscreen has its size from before, an identity of this system "
          "keeps the windows it is given, and only the window title carries the label.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
