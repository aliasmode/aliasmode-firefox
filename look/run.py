# Draws the scenes with the patched wgpu: once as in stock, then for some profiles.
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from amounts import amounts, mix
exe, out = sys.argv[1:3]
here = os.path.dirname(os.path.abspath(__file__))
seen = {}
for name in ["stock", *range(1, 13), "1 again"]:
    env = dict(os.environ)
    if name != "stock":
        env["PLACE"] = ",".join(f"{v:.9g}" for v in amounts(mix(int(str(name).split()[0]) ^ 0x9e3779b97f4a7c15)))
    r = subprocess.run([exe, os.path.join(here, "scenes.js")], env=env, capture_output=True, text=True, timeout=200)
    line = [l for l in r.stdout.splitlines() if l.startswith("RESULT ")]
    seen[name] = json.loads(line[0][7:]) if line else None
    if name == "stock" or not line:
        print("::", name, r.returncode, r.stdout[-600:] if not line else "", r.stderr[-1500:])
json.dump(seen, open(out, "w"))
stock = seen["stock"]
if not stock:
    sys.exit("no result in stock")
print("stock, not exact:", {k: v for k, v in stock["exact"].items() if v}, stock["errors"])
for name, r in seen.items():
    if name == "stock" or not r: continue
    print(name, "errors", r["errors"], "| not exact", {k: v for k, v in r["exact"].items() if v}, "| grid that differs", [k for k in stock["grid"] if r["grid"][k] != stock["grid"][k]],
          "| like stock", [k for k in stock["scenes"] if r["scenes"][k] == stock["scenes"][k]])
for k in stock["scenes"]:
    print(f"{k:26} different pictures {len({r['scenes'][k] for n, r in seen.items() if r and n not in ('stock', '1 again')})} of 12")
print("the same profile again:", seen[1] == seen["1 again"])
