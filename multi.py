"""Two monitors on real Windows: python multi.py <what> <exe>. What a page reads and where menus open."""
import ctypes, ctypes.wintypes as W, http.server, json, subprocess, sys, tempfile, threading, time
what, exe = sys.argv[1], sys.argv[2]
u = ctypes.windll.user32; ctypes.windll.shcore.SetProcessDpiAwareness(2)
class DEVMODE(ctypes.Structure):
    _fields_ = [("name", W.WCHAR * 32), ("spec", W.WORD), ("drv", W.WORD), ("size", W.WORD), ("extra", W.WORD), ("fields", W.DWORD),
        ("px", W.LONG), ("py", W.LONG), ("orient", W.DWORD), ("fixed", W.DWORD), ("a", W.SHORT * 5), ("form", W.WCHAR * 32), ("logpx", W.WORD),
        ("bpp", W.DWORD), ("w", W.DWORD), ("h", W.DWORD), ("flags", W.DWORD), ("freq", W.DWORD), ("rest", W.DWORD * 8)]
class DD(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("name", W.WCHAR * 32), ("text", W.WCHAR * 128), ("flags", W.DWORD), ("id", W.WCHAR * 128), ("key", W.WCHAR * 128)]
class MI(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("mon", W.RECT), ("work", W.RECT), ("flags", W.DWORD)]
xy = lambda r: [r.left, r.top, r.right - r.left, r.bottom - r.top]
def devices():
    out, i = [], 0
    while True:
        d = DD(); d.cb = ctypes.sizeof(d)
        if not u.EnumDisplayDevicesW(None, i, ctypes.byref(d), 0): return out
        out.append((d.name, d.text, d.flags)); i += 1
def monitors():
    out = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, W.HMONITOR, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)
    def cb(m, *_):
        i = MI(); i.cb = ctypes.sizeof(i); u.GetMonitorInfoW(m, ctypes.byref(i)); out.append((xy(i.mon), xy(i.work), i.flags)); return True
    u.EnumDisplayMonitors(None, None, cb, 0); return sorted(out)
def place(name, x, w=1920, h=1080):
    d = DEVMODE(); d.size = ctypes.sizeof(d); u.EnumDisplaySettingsW(name, -1, ctypes.byref(d))
    d.w, d.h, d.px, d.py, d.fields = w, h, x, 0, 0x80000 | 0x100000 | 0x20
    return u.ChangeDisplaySettingsExW(name, ctypes.byref(d), None, 1, None)
print(devices()); subprocess.run(["DisplaySwitch.exe", "/extend"]); time.sleep(4)
on = [d for d in devices() if d[2] & 1]; on.sort(key=lambda d: not d[2] & 4)
print("attached", on, [place(d[0], 1920 * n) for n, d in enumerate(on)]); time.sleep(3)
mons = monitors(); print("MONITORS", mons)
if len(mons) < 2: print("NO SECOND MONITOR"); sys.exit(1)
PAGE = b"""<!doctype html><title>geometry</title><body style="margin:0;height:3000px"><select id=s style="position:fixed;left:200px;top:200px;width:200px;height:30px"><option>one<option>two<option>three</select><script>
setInterval(()=>fetch('/r',{method:'POST',body:JSON.stringify({screen:[screen.width,screen.height],avail:[screen.availLeft,screen.availTop,screen.availWidth,screen.availHeight],
at:[screenX,screenY],outer:[outerWidth,outerHeight],inner:[innerWidth,innerHeight],ext:screen.isExtended,dpr:devicePixelRatio})}),150)
</script>"""
last = {}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.send_header("content-type", "text/html"); self.end_headers(); self.wfile.write(PAGE)
    def do_POST(self): last["v"] = json.loads(self.rfile.read(int(self.headers["content-length"]))); self.send_response(204); self.end_headers()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_port}/"
def windows():
    out = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, W.HWND, W.LPARAM)
    def cb(h, _):
        c = ctypes.create_unicode_buffer(100); u.GetClassNameW(h, c, 100)
        if u.IsWindowVisible(h) and c.value.startswith("Chrome_WidgetWin"):
            t = ctypes.create_unicode_buffer(200); u.GetWindowTextW(h, t, 200); r = W.RECT(); u.GetWindowRect(h, ctypes.byref(r)); out.append((h, t.value, xy(r)))
        return True
    u.EnumWindows(cb, 0); return out
def content(h):
    best = [0, None]
    @ctypes.WINFUNCTYPE(ctypes.c_bool, W.HWND, W.LPARAM)
    def cb(c, _):
        n = ctypes.create_unicode_buffer(100); u.GetClassNameW(c, n, 100); r = W.RECT(); u.GetWindowRect(c, ctypes.byref(r)); a = xy(r)
        if n.value == "Chrome_RenderWidgetHostHWND" and u.IsWindowVisible(c) and a[2] * a[3] > best[0]: best[:] = [a[2] * a[3], a]
        return True
    u.EnumChildWindows(h, cb, 0); return best[1]
def click(x, y, right=False):
    u.SetCursorPos(x, y); time.sleep(0.3); a, b = (8, 16) if right else (2, 4); u.mouse_event(a, 0, 0, 0, 0); time.sleep(0.05); u.mouse_event(b, 0, 0, 0, 0)
def esc(): u.keybd_event(0x1B, 0, 0, 0); u.keybd_event(0x1B, 0, 2, 0); time.sleep(0.6)
def popup(main):
    time.sleep(1.2); found = [w[2] for w in windows() if w[0] != main]; return found
for scale in (None, 1, 1.25, 1.5):
    last.clear(); a = [exe, f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run", "--no-default-browser-check", "--window-size=900,600", "--window-position=40,30"]
    if scale: a.append(f"--force-device-scale-factor={scale}")
    if what != "cr-stock":
        s = scale or 1; a += ["--fingerprint=12345", "--fingerprint-platform=windows", f"--fingerprint-screen-width={round(1920 / s)}", f"--fingerprint-screen-height={round(1080 / s)}", "--test-type"]
    subprocess.Popen(a + [url]); end = time.time() + 40; h = None
    while time.time() < end and not (h and last.get("v")): time.sleep(0.3); h = next((w[0] for w in windows() if "geometry" in w[1]), None)
    if not h: print("NO WINDOW", scale); continue
    time.sleep(2)
    for name, x in (("left", 60), ("right half", 1000), ("second", 1980)):
        u.ShowWindow(h, 9); u.SetWindowPos(h, 0, x, 40, 860, 900, 0x4); time.sleep(1.5)
        u.keybd_event(0x12, 0, 0, 0); u.keybd_event(0x12, 0, 2, 0); u.SetForegroundWindow(h); time.sleep(0.3); esc()
        v = dict(last["v"]); c = content(h); row = {"what": what, "scale": scale, "window": name, **v}
        d = v["dpr"]; q = lambda p: [round(p[0]), round(p[1])]
        p = q((c[0] + 260 * d, c[1] + 320 * d)); click(*p, right=True); row["menu"] = [p, popup(h)]; esc()
        p = q((c[0] + 300 * d, c[1] + 215 * d)); click(*p); row["select"] = [p, popup(h)]; esc()
        if name == "second": u.ShowWindow(h, 3); time.sleep(1.5); m = last["v"]; row["max"] = [m["outer"], m["avail"], m["at"]]; u.ShowWindow(h, 9)
        print("ROW", json.dumps(row), flush=True)
    subprocess.run(["taskkill", "/F", "/T", "/IM", "chrome.exe"], capture_output=True); time.sleep(1.5)
