"""python options.py FACTS LIST OUT --blender PATH. Exports each Blender file that lost something in glTF again, once with Apply Modifiers as the only change and once with two further options on, to confirm which option brings what back."""
import argparse, concurrent.futures as cf, csv, os, pickle, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.dirname(H)]
import compare, read_gltf


def one(x, out, exe):
    d = os.path.join(out, x["id"]); os.makedirs(d, exist_ok=True); rows = []
    subprocess.run([exe, "-b", "--factory-startup", "--disable-autoexec", "-P", os.path.join(H, "real_worker.py"), "--", "export", x["path"], d, "s", "options"], capture_output=True, text=True, timeout=400)
    r = pickle.load(open(os.path.join(d, "s.pkl"), "rb")); t = r["time"]; truths = [dict(q, props={}) for q in (r["native"], r["rendered"]) if "frames" in q]
    bad = {k: w for q in truths for k, w in compare.control(q, [t]).items()}
    if "ARMATURE" in r["modifiers"]: bad["normals"] = "skinned"
    for k, e in r["runs"].items():
        R = read_gltf.read(e["file"], [t]) if e["file"] else dict(error=e["error"])
        res = compare.best(truths, R, [t], skip=bad); rows.append(dict(id=x["id"], options=k, still_affected=" ".join(a for a, (s, w) in res.items() if s in ("lost", "changed")), error=e["error"] or ""))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("facts"); ap.add_argument("list"); ap.add_argument("out"); ap.add_argument("--blender", required=True); a = ap.parse_args()
    hit = {r["id"] for r in csv.DictReader(open(a.facts)) if r["route"].startswith("Blender to gltf") and r["status"] in ("lost", "changed")}
    L = [x for x in csv.DictReader(open(a.list)) if x["kind"] == "blend" and x["id"] in hit]; os.makedirs(a.out, exist_ok=True)
    with cf.ThreadPoolExecutor(2) as ex: rows = sum(ex.map(lambda x: one(x, a.out, a.blender), L), [])
    with open(os.path.join(a.out, "options.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
    print(len(L), "files")
