r"""
Verify the profile label and badge (CamoufoxWindow.sys.mjs) change browser
chrome only. The AliasMode app sends aliasmode:windowLabel, the profile's name
and number, and aliasmode:windowBadge, its number. Against a launch without
the two keys, on the same display:

  page     every window, screen and viewport value a page reads is the same,
           in the first window and in a popup it opens
  toolbar  the label shows in a pill right after the address bar, and the
           navigation toolbar and the content area below it keep their place
           and size; a popup shows no pill
  icon     on Linux each window's icon is the app icon with the number on a
           dark plate in its bottom right corner

Windows sets the same icon through nsIWindowsUIUtils and macOS draws the plate
on the Dock icon (mac-dock-badge-size.patch); this guard does not reach those.

    python tests/patches/profile-badge.py
"""

import contextlib
import ctypes
import importlib.util
import json
import struct
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from helpers import Marionette, hidden_display, marionette_args, marionette_env, resolve_binary  # noqa: E402

CONFIG = {
    "navigator.platform": "Linux x86_64",
    "screen.width": 1400, "screen.height": 900,
    "screen.availLeft": 0, "screen.availTop": 0, "screen.availWidth": 1400, "screen.availHeight": 900,
    "window.outerWidth": 1100, "window.outerHeight": 760,
    "allowMainWorld": True,
}
LABEL = "Ventas USA · #12"
BADGED = {**CONFIG, "aliasmode:windowLabel": LABEL, "aliasmode:windowBadge": "12"}
PAGE = "data:text/html,<title>probe</title><body style='margin:0'><button id=open>open</button></body>"
# The startup hold of the window size ends five seconds after the window loads.
SETTLE_S = 6

GEOMETRY = """mw:({
  outer: [outerWidth, outerHeight], inner: [innerWidth, innerHeight],
  screen: [screenX, screenY], mozInner: [mozInnerScreenX, mozInnerScreenY],
  screenArea: [screen.width, screen.height, screen.availLeft, screen.availTop, screen.availWidth, screen.availHeight],
  client: [document.documentElement.clientWidth, document.documentElement.clientHeight],
  viewport: [visualViewport.width, visualViewport.height],
  dpr: devicePixelRatio, title: document.title,
})"""

CHROME = """const out = [];
for (const w of Services.wm.getEnumerator("navigator:browser")) {
  const d = w.document;
  const rect = e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; };
  const pill = d.getElementById("aliasmode-profile-label");
  out.push({
    popup: d.documentElement.hasAttribute("popup-window"),
    navbar: rect(d.getElementById("nav-bar")),
    urlbar: rect(d.getElementById("urlbar-container")),
    content: rect(w.gBrowser.selectedBrowser.closest(".browserStack")),
    pill: pill && { text: pill.textContent, rect: rect(pill), shown: pill.checkVisibility(),
                    after: pill.previousElementSibling?.id },
    icon: d.documentElement.getAttribute("icon"),
  });
}
return out;"""

XA_CARDINAL = 6


@contextlib.contextmanager
def launch(binary, config):
    """A persistent context launched as the app launches the engine, headed,
    with a Marionette port for the chrome checks."""
    from playwright.sync_api import sync_playwright

    profile = tempfile.mkdtemp(prefix="profile-badge-")
    with sync_playwright() as p:
        context = p.firefox.launch_persistent_context(
            profile, executable_path=str(binary), headless=False, args=marionette_args(),
            env={**marionette_env(), "CAMOU_CONFIG_1": json.dumps(config),
                 "CAMOU_PREFS_1": json.dumps({"marionette.port": 0})}, no_viewport=True)
        try:
            port_file = Path(profile) / "MarionetteActivePort"
            deadline = time.time() + 30
            while not port_file.exists() and time.time() < deadline:
                time.sleep(0.5)
            m = Marionette(int(port_file.read_text()))
            try:
                yield context, m
            finally:
                m.close()
        finally:
            context.close()


def x11_helper():
    spec = importlib.util.spec_from_file_location("frame_extents", HERE / "startup-size-frame-extents.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.X11()


def window_icons(x11) -> list:
    """The _NET_WM_ICON images of every top-level window, as (width, height, ARGB pixels)."""
    lib = x11.lib
    root_ret, parent_ret = ctypes.c_ulong(), ctypes.c_ulong()
    children, count = ctypes.POINTER(ctypes.c_ulong)(), ctypes.c_uint()
    lib.XQueryTree(x11.dpy, ctypes.c_ulong(x11.root), ctypes.byref(root_ret), ctypes.byref(parent_ret),
                   ctypes.byref(children), ctypes.byref(count))
    windows = [children[i] for i in range(count.value)]
    if children:
        lib.XFree(children)
    icons = []
    for window in windows:
        actual_type, actual_format = ctypes.c_ulong(), ctypes.c_int()
        nitems, after = ctypes.c_ulong(), ctypes.c_ulong()
        data = ctypes.POINTER(ctypes.c_ulong)()
        lib.XGetWindowProperty(x11.dpy, ctypes.c_ulong(window), ctypes.c_ulong(x11.atom("_NET_WM_ICON")),
                               ctypes.c_long(0), ctypes.c_long(1 << 20), False, ctypes.c_ulong(XA_CARDINAL),
                               ctypes.byref(actual_type), ctypes.byref(actual_format), ctypes.byref(nitems),
                               ctypes.byref(after), ctypes.byref(data))
        # Xlib hands 32-bit items back as longs.
        values = [data[i] & 0xFFFFFFFF for i in range(nitems.value)]
        if data:
            lib.XFree(data)
        images, i = [], 0
        while i + 2 <= len(values):
            width, height = values[i], values[i + 1]
            images.append((width, height, values[i + 2:i + 2 + width * height]))
            i += 2 + width * height
        if images:
            icons.append(images)
    return icons


def badged_icon(images) -> bool:
    """One 128 px image with a dark plate at the bottom right, white text on it and the app icon above it."""
    if [(w, h) for w, h, _ in images] != [(128, 128)]:
        return False
    pixels = images[0][2]

    def argb(x, y):
        return [(pixels[y * 128 + x] >> s) & 0xFF for s in (24, 16, 8, 0)]

    a, r, g, b = argb(124, 100)
    text = sum(argb(x, 88)[1:] == [255, 255, 255] for x in range(128))
    return a == 255 and max(r, g, b) < 60 and text > 10 and argb(64, 30) != argb(124, 100)


def probe(binary, config, x11):
    with launch(binary, config) as (context, m):
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(PAGE)
        time.sleep(SETTLE_S)
        first = page.evaluate(GEOMETRY)
        chrome = m.js(CHROME)
        page.evaluate("mw:document.getElementById('open').onclick = "
                      "() => open('about:blank', '', 'popup,width=500,height=400')")
        with context.expect_page() as opened:
            page.click("#open")
        popup = opened.value
        time.sleep(2)
        popup_geometry = popup.evaluate(GEOMETRY)
        popup_chrome = [w for w in m.js(CHROME) if w["popup"]]
        icons = []
        if x11:
            # The icon is drawn and written after the window loads.
            deadline = time.time() + 10
            while time.time() < deadline:
                icons = window_icons(x11)
                if config is CONFIG or (len(icons) >= 2 and all(badged_icon(i) for i in icons)):
                    break
                time.sleep(0.5)
    return {"first": first, "popup": popup_geometry, "chrome": chrome, "popupChrome": popup_chrome, "icons": icons}


def main() -> int:
    binary = resolve_binary()
    failures = []
    linux = sys.platform.startswith("linux")
    with hidden_display(screen="1400x900") if linux else contextlib.nullcontext():
        x11 = x11_helper() if linux else None
        plain = probe(binary, CONFIG, x11)
        badged = probe(binary, BADGED, x11)

    for where in ("first", "popup"):
        print(f"{where}: plain  {plain[where]}\n{where}: badged {badged[where]}")
        if plain[where] != badged[where]:
            failures.append(f"page: the {where} window reads {badged[where]} with the label, {plain[where]} without")

    main_plain = next(w for w in plain["chrome"] if not w["popup"])
    main_badged = next(w for w in badged["chrome"] if not w["popup"])
    print(f"chrome: plain  {main_plain}\nchrome: badged {main_badged}")
    pill = main_badged["pill"]
    if not pill or pill["text"] != LABEL or not pill["shown"]:
        failures.append(f"toolbar: no pill reading {LABEL!r}: {pill}")
    elif pill["after"] != "urlbar-container":
        failures.append(f"toolbar: the pill follows {pill['after']!r}, not the address bar")
    elif pill["rect"][3] > main_badged["urlbar"][3]:
        failures.append(f"toolbar: the pill is {pill['rect'][3]} px tall, the address bar {main_badged['urlbar'][3]}")
    for part in ("navbar", "content"):
        # The vertical place and size; the pill takes its width from the address bar.
        if main_plain[part][1::2] != main_badged[part][1::2]:
            failures.append(f"toolbar: {part} spans {main_badged[part]} with the label, {main_plain[part]} without")
    popup_pill = badged["popupChrome"][0]["pill"] if badged["popupChrome"] else None
    if popup_pill and popup_pill["shown"]:
        failures.append("popup: the popup shows the pill")

    if linux:
        icons = badged["icons"]
        print(f"icon: {len(icons)} windows with an icon, sizes {[[(w, h) for w, h, _ in i] for i in icons]}, "
              f"file {main_badged['icon']}")
        if len(icons) < 2 or not all(badged_icon(i) for i in icons):
            failures.append("icon: not every window shows the app icon with the badge")
        path = Path(main_badged["icon"] or "/nonexistent")
        if not path.is_file() or struct.unpack(">II", path.read_bytes()[16:24]) != (128, 128):
            failures.append(f"icon: {path} is not a 128 px PNG")
        if any(w["icon"] for w in plain["chrome"]):
            failures.append("icon: a window without the badge key changed its icon")

    for failure in failures:
        print(f"FAIL: {failure}")
    if not failures:
        print("PASS: the label and the badge change browser chrome only")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
