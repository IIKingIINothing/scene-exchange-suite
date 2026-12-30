"""python fetch_polyhaven.py OUT [N]. A seeded random sample of Poly Haven models (all CC0), each as .blend, .gltf and .usdc with 1k pictures."""
import concurrent.futures as cf, csv, hashlib, json, os, random, sys, urllib.request as u
OUT, N = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 40
def get(url): return u.urlopen(u.Request(url, headers={"User-Agent": "scene-exchange-suite"}), timeout=60).read()
A = json.loads(get("https://api.polyhaven.com/assets?t=models")); ids = sorted(k for k in A if A[k].get("polycount")); pick = sorted(random.Random(20261230).sample(ids, N))
def one(k):
    f = json.loads(get("https://api.polyhaven.com/files/" + k)); size = 0; base = os.path.realpath(os.path.join(OUT, k))
    for fmt in ("blend", "gltf", "usd"):
        e = f[fmt]["1k"][fmt]; jobs = {os.path.basename(e["url"]): e, **e.get("include", {})}
        for name, x in jobs.items():
            p = os.path.realpath(os.path.join(base, fmt, name)); assert p.startswith(base + os.sep), name
            if os.path.exists(p) and hashlib.md5(open(p, "rb").read()).hexdigest() == x["md5"]: size += x["size"]; continue
            b = get(x["url"]); assert hashlib.md5(b).hexdigest() == x["md5"], (k, name); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b); size += len(b)
    return dict(id=k, title=A[k]["name"], licence="CC0-1.0", authors="; ".join(A[k]["authors"]), polycount=A[k]["polycount"], source="https://polyhaven.com/a/" + k, mb=round(size / 1e6, 1))
rows = []
with cf.ThreadPoolExecutor(8) as ex:
    for k, fu in [(k, ex.submit(one, k)) for k in pick]:
        try: rows.append(fu.result())
        except Exception as e: print("FAILED", k, repr(e)[:200])
w = csv.DictWriter(open(os.path.join(OUT, "polyhaven.csv"), "w", newline=""), rows[0].keys()); w.writeheader(); w.writerows(rows)
print(len(ids), "models offered,", len(rows), "fetched,", round(sum(r["mb"] for r in rows)), "MB, polygons", sorted(r["polycount"] for r in rows))
