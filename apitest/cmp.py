import json, sys
a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])); n = 0
for k in sorted(set(a) | set(b)):
    x, y = a.get(k, "<none>"), b.get(k, "<none>")
    if x != y: n += 1; print(f"{k}\n    A {json.dumps(x)[:int(sys.argv[3]) if len(sys.argv) > 3 else 330]}\n    B {json.dumps(y)[:int(sys.argv[3]) if len(sys.argv) > 3 else 330]}")
print(n, "differ of", len(set(a) | set(b)))
