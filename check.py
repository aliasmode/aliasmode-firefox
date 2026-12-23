"""What a page reads of its window on real Windows: python check.py <what> <exe> [config]"""
import ctypes, ctypes.wintypes as W, http.server, json, os, subprocess, sys, tempfile, threading, time
what, exe, claim = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "win")
u, sh = ctypes.windll.user32, ctypes.windll.shell32
ctypes.windll.shcore.SetProcessDpiAwareness(2)
class DEVMODE(ctypes.Structure):
    _fields_ = [("name", W.WCHAR * 32), ("spec", W.WORD), ("drv", W.WORD), ("size", W.WORD), ("extra", W.WORD), ("fields", W.DWORD),
        ("px", W.LONG), ("py", W.LONG), ("orient", W.DWORD), ("fixed", W.DWORD), ("a", W.SHORT * 5), ("form", W.WCHAR * 32), ("logpx", W.WORD),
        ("bpp", W.DWORD), ("w", W.DWORD), ("h", W.DWORD), ("flags", W.DWORD), ("freq", W.DWORD), ("rest", W.DWORD * 8)]
class APPBAR(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("hwnd", W.HWND), ("msg", W.UINT), ("edge", W.UINT), ("rc", W.RECT), ("lp", W.LPARAM)]
def resolution(w, h):
    d = DEVMODE(); d.size = ctypes.sizeof(d); u.EnumDisplaySettingsW(None, -1, ctypes.byref(d))
    d.w, d.h, d.fields = w, h, 0x80000 | 0x100000
    r = u.ChangeDisplaySettingsW(ctypes.byref(d), 0); time.sleep(2)
    return r, u.GetSystemMetrics(0), u.GetSystemMetrics(1)
def work():
    r = W.RECT(); u.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0); return [r.left, r.top, r.right, r.bottom]
def taskbar(hidden):
    a = APPBAR(); a.cb = ctypes.sizeof(a); a.hwnd = u.FindWindowW("Shell_TrayWnd", None); a.lp = 1 if hidden else 2
    sh.SHAppBarMessage(0xA, ctypes.byref(a)); time.sleep(1.5); return bool(a.hwnd)
PAGE = b"""<!doctype html><title>geometry</title><body><script>
let pv='';navigator.userAgentData?.getHighEntropyValues(['platformVersion']).then(v=>pv=v.platformVersion);
setInterval(()=>fetch('/r',{method:'POST',body:JSON.stringify({screen:[screen.width,screen.height],avail:[screen.availLeft,screen.availTop,screen.availWidth,screen.availHeight],
outer:[outerWidth,outerHeight],inner:[innerWidth,innerHeight],at:[screenX,screenY],dpr:devicePixelRatio,pv,ua:navigator.userAgent.match(/(Firefox|Chrome).[0-9.]+/)[0]})}),150)
</script>"""
last = {}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.send_header("content-type", "text/html"); self.end_headers(); self.wfile.write(PAGE)
    def do_POST(self):
        last["v"] = json.loads(self.rfile.read(int(self.headers["content-length"]))); last["t"] = time.time()
        self.send_response(204); self.end_headers()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_port}/"
def window():
    best = [0, 0]
    @ctypes.WINFUNCTYPE(ctypes.c_bool, W.HWND, W.LPARAM)
    def cb(h, _):
        t = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, t, 300); c = ctypes.create_unicode_buffer(100); u.GetClassNameW(h, c, 100)
        if u.IsWindowVisible(h) and "geometry" in t.value and c.value in ("MozillaWindowClass", "Chrome_WidgetWin_1"):
            r = W.RECT(); u.GetWindowRect(h, ctypes.byref(r)); a = (r.right - r.left) * (r.bottom - r.top)
            if a > best[0]: best[:] = [a, h]
        return True
    u.EnumWindows(cb, 0); return best[1]
HOLD, LIMIT = (3.5, 14) if what == "cr-app" else (1.3, 6)  # the app reads each window every 2 s
def settled(limit=LIMIT):
    """The value once it held still for 1.3 s: the engine's own correction comes within 0.5 s."""
    end, seen, since = time.time() + limit, None, time.time()
    while time.time() < end:
        v = last.get("v")
        if v != seen: seen, since = v, time.time()
        elif time.time() - since > HOLD: break
        time.sleep(0.1)
    return seen
def front(h):
    u.keybd_event(0x12, 0, 0, 0); u.keybd_event(0x12, 0, 2, 0); u.SetForegroundWindow(h); time.sleep(0.3)
    if u.GetForegroundWindow() == h: u.keybd_event(0x1B, 0, 0, 0); u.keybd_event(0x1B, 0, 2, 0)
def keys(*ks):
    for k in ks: u.keybd_event(k, 0, 1 if k in (0x25, 0x5B) else 0, 0)
    for k in reversed(ks): u.keybd_event(k, 0, (1 if k in (0x25, 0x5B) else 0) | 2, 0)
CLAIMS = {"win": ("Win32", 1920, 1080, 0, 1032), "small": ("Win32", 1536, 864, 0, 816), "mac": ("MacIntel", 1920, 1080, 25, 1004)}
def start(profile):
    env = dict(os.environ)
    if what.startswith("cr"):
        a = [exe, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--window-size=1500,900", "--window-position=40,30"]
        if what != "cr-stock": a += ["--fingerprint=12345", "--fingerprint-platform=windows", "--fingerprint-screen-width=1920", "--fingerprint-screen-height=1080"]
        if what == "cr-app": a += ["--remote-debugging-port=9555"]
        return subprocess.Popen(a + [url], env=env)
    open(os.path.join(profile, "user.js"), "w").write("".join(f'user_pref("{k}", {json.dumps(v)});\n' for k, v in {
        "browser.aboutwelcome.enabled": False, "browser.preonboarding.enabled": False, "datareporting.policy.dataSubmissionEnabled": False,
        "browser.shell.checkDefaultBrowser": False, "browser.startup.homepage_override.mstone": "ignore", "startup.homepage_welcome_url": "", "app.update.auto": False}.items()))
    if what != "ff-stock":
        p, w, h, top, ah = CLAIMS[claim]
        env["CAMOU_CONFIG_1"] = json.dumps({"navigator.platform": p, "screen.width": w, "screen.height": h, "screen.availLeft": 0, "screen.availTop": top,
            "screen.availWidth": w, "screen.availHeight": ah, "window.outerWidth": 1400, "window.outerHeight": 800})
    return subprocess.Popen([exe, "-no-remote", "-profile", profile, url], env=env)
print("display", resolution(1920, 1080)); rows = []
for hidden in (False, True):
    ok = taskbar(hidden); area = work(); last.clear()
    p = start(tempfile.mkdtemp()); end = time.time() + 60
    while time.time() < end and not (last.get("v") and window()): time.sleep(0.3)
    h = window()
    if not h: print("NO WINDOW"); sys.exit(1)
    time.sleep(6)  # past the engine's 5 s startup hold
    fit = subprocess.Popen(["bun", "fit.ts"], stdout=sys.stderr) if what == "cr-app" else None
    if fit: time.sleep(5); print("watcher", "stopped" if fit.poll() is not None else "runs")
    def note(op):
        v = settled(); r = W.RECT(); u.GetWindowRect(h, ctypes.byref(r))
        row = {"what": what, "claim": claim if what in ("ff-old", "ff-new") else "-", "taskbar": 1080 - area[3], "op": op, "zoomed": bool(u.IsZoomed(h)), "rect": [r.left, r.top, r.right - r.left, r.bottom - r.top], **v}
        rows.append(row); print("ROW", json.dumps(row), flush=True)
    note("first")
    u.ShowWindow(h, 3); note("maximize"); u.ShowWindow(h, 9); note("restore")
    front(h); keys(0x5B, 0x25); time.sleep(0.8); keys(0x1B); note("snap-left")
    u.ShowWindow(h, 3); note("maximize again"); u.ShowWindow(h, 9); u.SetWindowPos(h, 0, 60, 0, 1300, 1070, 0x14); note("tall 1070")
    front(h); keys(0x7A); time.sleep(1); note("fullscreen"); keys(0x7A)
    if fit: fit.kill()
    for n in ("firefox.exe", "aliasmode.exe", "chrome.exe"): subprocess.run(["taskkill", "/F", "/T", "/IM", n], capture_output=True)
    time.sleep(1)
taskbar(False)
