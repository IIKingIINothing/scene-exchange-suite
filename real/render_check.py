"""python render_check.py LIST OUT --blender PATH [--only name]. A second opinion on the verdicts: renders every Blender file and its glTF copy (Apply Modifiers and Visible Objects on, Rest Position Armature off) in Blender under the same light and camera.
Writes renders_public.csv with the share of pixels that differ by more than a tenth of full brightness in any channel. It finds what the readers do not follow, and cannot say which value was lost. Needs Pillow."""
import argparse, concurrent.futures as cf, csv, json, os, re, subprocess
import numpy as np
from PIL import Image
H = os.path.dirname(os.path.abspath(__file__))


def one(x, out, exe):
    d = os.path.join(out, x["id"]); p = [f"{d}_{k}.png" for k in ("source", "copy")]
    def shot(**j):
        q = subprocess.run([exe, "-b", "--factory-startup", "--disable-autoexec", "-P", os.path.join(H, "render_scene.py"), "--", json.dumps(j)], capture_output=True, text=True, timeout=900)
        m = re.search(r"^FRAME (.*)$", q.stdout, re.M)
        if not m or not os.path.exists(j["out"]): raise RuntimeError((q.stdout + q.stderr)[-200:])
        return json.loads(m[1])
    try: shot(file=d + ".glb", out=p[1], frame=shot(file=x["path"], out=p[0], export=d + ".glb"))
    except Exception as e: return dict(id=x["id"], pixels_over_a_tenth_percent="", mean_difference_of_255="", error=f"{type(e).__name__}: {e}"[:200])
    a, b = [np.asarray(Image.open(q).convert("RGB"), float) for q in p]; e = np.abs(a - b).max(2)
    return dict(id=x["id"], pixels_over_a_tenth_percent=round(float((e > 25).mean() * 100), 2), mean_difference_of_255=round(float(e.mean()), 3), error="")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("list"); ap.add_argument("out"); ap.add_argument("--blender", required=True); ap.add_argument("--only", default=""); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    L = [x for x in csv.DictReader(open(a.list)) if x["kind"] == "blend" and a.only in x["id"]]
    with cf.ThreadPoolExecutor(2) as ex: rows = sorted(ex.map(one, L, [a.out] * len(L), [a.blender] * len(L)), key=lambda r: -float(r["pixels_over_a_tenth_percent"] or 0))
    with open(os.path.join(a.out, "renders_public.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
    for r in rows: print(*r.values())
