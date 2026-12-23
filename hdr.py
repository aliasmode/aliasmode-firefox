"""The request headers Chrome sends to google.com: python hdr.py <label> <exe> [args]"""
import json, os, subprocess, sys, tempfile, time
label, exe, extra = sys.argv[1], sys.argv[2], sys.argv[3:]
d = tempfile.mkdtemp(); log = os.path.join(d, "net.json")
p = subprocess.Popen([exe, f"--user-data-dir={d}/p", "--no-first-run", "--no-default-browser-check", f"--log-net-log={log}", "--net-log-capture-mode=IncludeSensitive", *extra, "https://www.google.com/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(22)
if os.name == "nt": subprocess.run(["taskkill", "/T", "/IM", "chrome.exe"], capture_output=True); time.sleep(3); subprocess.run(["taskkill", "/F", "/T", "/IM", "chrome.exe"], capture_output=True)
else: p.terminate(); time.sleep(3); p.kill()
events, ver = [], None
for line in open(log, encoding="utf-8", errors="replace"):
    line = line.strip().rstrip(",")
    if '"clientInfo"' in line:
        import re
        m = re.search(r'"version":"([\d.]+[^"]*)"', line); ver = m and m.group(1)
    if not line.startswith("{") or '"headers"' not in line: continue
    try: events.append(json.loads(line))
    except Exception: pass
seen = {}; order = None; hosts = {}
for e in events:
    h = (e.get("params") or {}).get("headers")
    if not h: continue
    h = h if isinstance(h, list) else [f"{k}: {v}" for k, v in h.items()]
    names = [x.split(":")[0].lower() if not x.startswith(":") else x.split(":")[1] for x in h]
    x = [y for y in h if y.lower().startswith("x-browser") or y.lower().startswith("x-client-data")]
    for y in x:
        if y.lower().startswith("x-browser"): seen[y] = seen.get(y, 0) + 1
    if order is None and any("www.google.com" in y for y in h) and x: order = [y[:150] for y in h if not y.lower().startswith(("cookie", "x-client-data"))]
print("HDR", label, json.dumps({"version": ver, "seen": seen, "order": order}), flush=True)
