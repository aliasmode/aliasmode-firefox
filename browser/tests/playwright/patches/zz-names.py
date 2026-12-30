"""What this Windows computer's font list holds in normal Firefox and in ours, and the text pixels of each start."""
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OURS = sys.argv[sys.argv.index("--binary") + 1]
NAMES = ["Sitka Banner", "Sitka Display", "Sitka Heading", "Sitka Small", "Sitka Subheading", "Sitka Text", "Sitka", "Segoe UI Variable Display", "Segoe UI Variable Small", "Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI Light", "Franklin Gothic Medium", "Yu Gothic Medium"]
W5 = ["", " Light", " SemiLight", " SemiBold", " Bold"]
W6 = ["", " ExtraLight", " Light", " SemiLight", " SemiBold", " Bold"]
FULL = [f"Bahnschrift{w}{c}" for w in W5 for c in ("", " SemiCondensed", " Condensed")]
FULL += [f"Cascadia {k}{w}" for k in ("Code", "Mono") for w in W6]
FULL += [f"Segoe UI Variable{z}{w}" for z in (" Small", " Text", " Display") for w in ("", " Light", " Semilight", " Semibold", " Bold")]
FULL += [f"Sitka{z}{w}{i}" for z in (" Small", " Text", " Subheading", " Heading", " Display", " Banner") for w in ("", " Semibold", " Bold") for i in ("", " Italic")]
PS = [n.replace(" ", "-").replace("Cascadia-Code", "CascadiaCodeRoman").replace("Cascadia-Mono", "CascadiaMonoRoman") for n in FULL]
IN_FILE = ["Cascadia Code Regular", "Cascadia Mono Regular", "CascadiaCode-Roman", "CascadiaMono-Roman", "CascadiaCode-Regular", "CascadiaMono-Regular", "Segoe UI Variable", "SegoeUIVariable", "SegoeUIVariable-Regular", "SitkaText", "SitkaTextItalic", "SitkaText-Italic", "SitkaText-Bold", "Sitka", "Bahnschrift Regular", "Bahnschrift-Regular"]
USUAL = ["Arial", "ArialMT", "Arial Bold", "Arial-BoldMT", "Arial Black", "Arial-Black", "Segoe UI", "SegoeUI", "Segoe UI Semibold", "SegoeUI-Semibold", "Segoe UI Light", "SegoeUI-Light", "Calibri", "Calibri Light", "Calibri-Light", "Yu Gothic Medium", "YuGothic-Medium", "Yu Gothic Bold", "MS Gothic", "MS-Gothic", "Franklin Gothic Medium", "FranklinGothic-Medium", "Helvetica", "Times", "Courier", "Helv", "Times New Roman", "TimesNewRomanPSMT", "Consolas", "Segoe Fluent Icons", "SegoeFluentIcons"]
LOCAL = list(dict.fromkeys(FULL + PS + IN_FILE + USUAL))
PAGE = """<!doctype html><meta charset=utf-8><title>t</title><body><script>
const listed = %s;
const names = /alpha/.test(location.search) ? listed.slice().sort() : listed;
const post = o => fetch('/r', { method: 'POST', body: JSON.stringify(o) });
const x0 = document.createElement('canvas').getContext('2d');
const T = 'mmmmmmmmmmlli1WQ@#';
const w = f => { x0.font = f; return x0.measureText(T).width; };
const has = n => ['serif', 'monospace'].some(g => w(`72px "${n}", ${g}`) !== w('72px ' + g));
const ink = () => { const out = {};
  for (const f of ['Arial', 'serif', 'Courier New']) {
    const c = document.createElement('canvas'); c.width = 240; c.height = 40; const x = c.getContext('2d', { willReadFrequently: true });
    x.font = f === 'serif' ? '14px serif' : `14px "${f}"`; x.fillStyle = '#000'; x.fillText('Cwm fjordbank glyphs vext quiz', 2, 24);
    out[f] = Array.from(x.getImageData(0, 0, 240, 40).data.filter((v, i) => i %% 4 === 3)); }
  return out; };
(async () => {
  if (location.search.startsWith('?wait')) {  // only names that come late, until they are there; then another site, which has a process of its own
    const t = performance.now(); let k = 0; const now = n => { k++; const f = g => `${72 + k / 50}px ${g}`; return ['serif', 'monospace'].some(g => w(f(`"${n}", ${g}`)) !== w(f(g))); };
    while (performance.now() - t < 20000 && !['Segoe UI Light', 'Segoe UI Semibold'].every(now)) await new Promise(r => setTimeout(r, 150));
    await new Promise(r => setTimeout(r, 2500)); location.href = location.href.replace('127.0.0.1', 'localhost').replace('?wait', '?'); return;
  }
  if (/local/.test(location.search)) {
    const out = {}; let i = 0;
    for (const n of %s) { const f = 'p' + i++, face = new FontFace(f, `local("${n}")`); try { await face.load(); document.fonts.add(face); out[n] = Math.round(100 * w(`72px ${f}, monospace`)) / 100; } catch { out[n] = 0; } }
    await post({ local: out }); return;
  }
  const first = ink(); const t0 = performance.now(); const states = [];
  while (performance.now() - t0 < %d) { const h = {}; for (const n of names) h[n] = has(n); const s = listed.map(n => h[n] ? '1' : '0').join(''); if (!states.length || states[states.length - 1][1] !== s) states.push([Math.round(performance.now()), s]); await new Promise(r => setTimeout(r, 150)); }
  await post({ states, first, later: ink(), widths: Object.fromEntries(listed.map(n => [n, Math.round(1000 * w(`72px "${n}", monospace`)) / 1000])), base: w('72px monospace') });
})();
</script>"""


def stock() -> str:
    folder = Path(tempfile.mkdtemp(prefix="stock-"))
    setup = folder / "setup.exe"
    urllib.request.urlretrieve("https://archive.mozilla.org/pub/firefox/releases/163.0b7/win64/en-US/Firefox%20Setup%20163.0b7.exe", setup)
    subprocess.run(["7z", "x", str(setup), f"-o{folder / 'x'}", "-y"], check=True, stdout=subprocess.DEVNULL)
    return str(folder / "x" / "core" / "firefox.exe")


def main() -> int:
    got = []
    ready = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = (PAGE % (json.dumps(NAMES), json.dumps(LOCAL), int(os.environ.get("LOOK", "6000")))).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body if self.path.split("?")[0] == "/" else b" " * len(body))

        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()
            ready.set()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}/"
    programs = {"stock": stock() if "stock" in os.environ["ORDER"] else "", "ours": OURS}
    app = json.loads((HERE / "zz-names.json").read_text())
    base = {"browser.shell.checkDefaultBrowser": False, "browser.aboutwelcome.enabled": False, "datareporting.policy.dataSubmissionEnabled": False, "toolkit.telemetry.reportingpolicy.firstRun": False, "app.update.enabled": False, "browser.startup.homepage_override.mstone": "ignore", "startup.homepage_welcome_url": ""}
    seen = {}
    print("names:", " | ".join(NAMES), flush=True)
    for item in os.environ["ORDER"].split(","):
        who, kind = item.split(":")
        prefs = dict(base)
        url = base_url + ("?wait" if "2" in kind else "?") + ("alpha" if "a" in kind else "") + ("local" if "L" in kind else "")
        env = {k: v for k, v in os.environ.items() if not k.startswith("CAMOU")}
        if "0" in kind:
            prefs["gfx.font_loader.delay"] = 0
        if "b" in kind:
            prefs["gfx.bundled-fonts.activate"] = 0
        if "p" in kind:
            prefs.update(app["prefs"])
        if "c" in kind:
            text = json.dumps(app["config"])
            for i in range(0, len(text), 30000):
                env[f"CAMOU_CONFIG_{i // 30000 + 1}"] = text[i:i + 30000]
        folder = Path(tempfile.mkdtemp(prefix="names-"))
        (folder / "user.js").write_text("".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n" for k, v in prefs.items()), encoding="utf-8")
        log = folder / "log"
        if "l" in kind:
            env.update(MOZ_LOG="fontlist:5,fontinit:5", MOZ_LOG_FILE=str(log))
        ready.clear()
        start = time.monotonic()
        if "w" in kind:
            from playwright.sync_api import sync_playwright
            (folder / "user.js").unlink()
            with sync_playwright() as p:
                context = p.firefox.launch_persistent_context(str(folder), executable_path=programs[who], headless="H" not in kind, firefox_user_prefs=prefs, env=env)
                page = context.new_page() if "n" in kind else context.pages[0]
                page.goto(url)
                answered = ready.wait(60)
                context.close()
        else:
            process = subprocess.Popen([programs[who], "-headless", "-no-remote", "-profile", str(folder), "-wait-for-browser", url], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            answered = ready.wait(90)
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            process.wait()
        print(f"== {who} {kind}: {'answer after %.1f s' % (time.monotonic() - start) if answered else 'NO ANSWER'}", flush=True)
        if answered:
            out = got[-1]
            if "local" in out:
                key = json.dumps(out["local"])
                print(f"   local(): {sum(1 for v in out['local'].values() if v)} of {len(out['local'])} known,", hashlib.sha256(key.encode()).hexdigest()[:12], flush=True)
                if key not in seen.setdefault("local", []):
                    seen["local"].append(key)
                    print("   LOCAL", json.dumps({k: v for k, v in out["local"].items() if v}), flush=True)
                shutil.rmtree(folder, ignore_errors=True)
                continue
            print("   names over time:", "  ".join(f"{t} ms {s}" for t, s in out["states"][:8]), flush=True)
            print("   widths:", " ".join(f"{n}={v}" for n, v in out["widths"].items()), "monospace", out["base"], flush=True)
            for when in ("first", "later"):
                line = []
                for name, now in out[when].items():
                    known = seen.setdefault(name, [])
                    if now not in known:
                        known.append(now)
                    number = known.index(now)
                    changed = [abs(a - b) for a, b in zip(known[0], now) if a != b]
                    line.append(f"{name} #{number + 1}" + (f" ({len(changed)} px, up to {max(changed)})" if changed else ""))
                print(f"   text {when}:", "; ".join(line), flush=True)
        if "l" in kind:
            for file in sorted(folder.glob("log.*")):
                lines = [re.sub(r"^.*?(\((?:shared-)?fontlist\)|\(fontinit\))", r"\1", x) for x in file.read_text(errors="replace").splitlines() if re.search(r"sitka|segoe ui variable|segoeuivariable|mismatch", x, re.I) and "added face" not in x]
                lines = [x.encode("ascii", "replace").decode() for x in lines]
                print(f"   {file.name}: {len(lines)} lines", flush=True)
                for x in lines[:int(os.environ.get("LINES", "40"))]:
                    print("     ", x[:200])
        shutil.rmtree(folder, ignore_errors=True)
    server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
