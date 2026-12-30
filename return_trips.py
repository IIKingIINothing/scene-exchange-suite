"""python return_trips.py OUT --adobe PREFIX [--facts facts.csv]. How often does a return trip through one application look right while the file in the middle is wrong?
Adobe plugins: every hand written file is converted and converted back. Blender: read from the counted run, where each scene was exported and imported again."""
import argparse, collections as C, concurrent.futures as cf, csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common, run
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--adobe", required=True); ap.add_argument("--facts", default=os.path.join(run.HERE, "results", "facts.csv")); a = ap.parse_args()
BAD = ("changed", "lost"); out = os.path.abspath(a.out); os.makedirs(os.path.join(out, "refs"), exist_ok=True); rows = []; R = run.ref_cases()
for r in R.values(): r["path"] = r["write"](os.path.join(out, "refs"))


def trip(k):
    r = R[k]; one, two = (".usdc", ".glb") if r["fmt"] == "gltf" else (".glb", ".usdc"); p, q = os.path.join(out, k, "one" + one), os.path.join(out, k, "two" + two)
    r1, l1 = run.adobe(a.adobe, r["path"], p); r2, l2 = run.adobe(a.adobe, p, q) if r1 == 0 else (1, l1)
    rd = lambda x, rc: run.read_file(x, r["times"], ()) if rc == 0 and os.path.exists(x) else dict(error="no file")
    m, b = rd(p, r1), rd(q, r2); return [dict(application="Adobe plugins", start=r["fmt"], case=k, what=f["kind"] + ":" + str(f.get("key") or f.get("obj") or ""), middle=common.check(m, f)[0], back=common.check(b, f)[0]) for f in r["facts"]]


with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
    for x in ex.map(trip, R): rows += x
for x in csv.DictReader(open(a.facts)):
    if x["version"] == "5.2.6" and x["route"] == "Blender to file" and x["profile"] == "full": rows.append(dict(application="Blender 5.2.6", start="blend to " + x["format"], case=x["case"], what=x["what"], middle=x["file"], back=x["back"]))
with open(os.path.join(out, "return_trips.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
for g in sorted({(r["application"], r["start"]) for r in rows}):
    s = [r for r in rows if (r["application"], r["start"]) == g and "unresolved" not in (r["middle"], r["back"])]; c = C.Counter((r["middle"] in BAD, r["back"] in BAD) for r in s)
    print(g, "values", len(s), "| middle right, back right", c[0, 0], "| middle wrong, back right (hidden)", c[1, 0], "| middle right, back wrong", c[0, 1], "| both wrong", c[1, 1])
    for r in s:
        if r["middle"] in BAD and r["back"] not in BAD: print("   hidden:", r["case"], r["what"], r["middle"])
