"""python options.py LIST OUT --blender PATH. Exports every Blender file with each option alone and in combination, to show which option brings what back and whether any option breaks a file that was fine."""
import argparse, collections as C, concurrent.futures as cf, csv, os, pickle, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.dirname(H)]
import compare, read_gltf, read_usd


def one(x, out, exe):
    d = os.path.join(out, x["id"]); os.makedirs(d, exist_ok=True); rows = []
    subprocess.run([exe, "-b", "--factory-startup", "--disable-autoexec", "-P", os.path.join(H, "real_worker.py"), "--", "export", x["path"], d, "s", "options"], capture_output=True, text=True, timeout=900)
    try: r = pickle.load(open(os.path.join(d, "s.pkl"), "rb"))
    except (OSError, EOFError): print(x["id"], "gave no result", flush=True); return rows
    t = r["time"]; truths = [dict(q, props={}) for q in (r["native"], r["rendered"]) if "frames" in q]
    if not truths or not 0 < sum(len(o["faces"]) for o in truths[0]["frames"][t]["objects"]) <= 150000: return rows      # the same limit as the counted run
    bad = {k: w for q in truths for k, w in compare.control(q, [t]).items()}
    if "ARMATURE" in r["modifiers"]: bad["normals"] = "skinned"
    for k, e in r["runs"].items():
        R = (read_gltf if k.startswith("gltf") else read_usd).read(e["file"], [t]) if e["file"] else dict(error=e["error"])
        res = compare.best(truths, R, [t], skip=bad); rows.append(dict(id=x["id"], format=k.split(".")[0], options=k.split(".", 1)[1], still_affected=" ".join(a.replace(" ", "_") for a, (s, w) in res.items() if s in ("lost", "changed")), error=e["error"] or ""))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("list"); ap.add_argument("out"); ap.add_argument("--blender", required=True); a = ap.parse_args()
    L = [x for x in csv.DictReader(open(a.list)) if x["kind"] == "blend"]; os.makedirs(a.out, exist_ok=True)
    with cf.ProcessPoolExecutor(3) as ex: rows = sum(ex.map(one, L, [a.out] * len(L), [a.blender] * len(L)), [])
    with open(os.path.join(a.out, "options.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
    n = C.Counter((r["format"], r["options"]) for r in rows if r["still_affected"]); base = {(r["id"], r["format"]): set(r["still_affected"].split()) for r in rows if r["options"] == "default"}
    for f, o in sorted({(r["format"], r["options"]) for r in rows}): print(f, o, n[f, o], "of", len({r["id"] for r in rows}), "affected; new faults in", [r["id"] for r in rows if (r["format"], r["options"]) == (f, o) and set(r["still_affected"].split()) - base[r["id"], f]])
