"""python causes_rotation.py LIST --blender PATH. Three rotation clips differ between keys after Blender's import. Is that because it blends the four numbers of a rotation one by one, where glTF asks for the arc?"""
import argparse, csv, os, pickle, subprocess, sys, tempfile
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.dirname(H)]
import compare, read_gltf
arc = read_gltf.sample


def plain(tm, v, mode, t, rot):
    if not rot or mode != "LINEAR" or t <= tm[0] or t >= tm[-1]: return arc(tm, v, mode, t, rot)
    i = int(np.searchsorted(tm, t + 1e-6, "right")) - 1
    if i >= len(tm) - 1: return v[-1]
    u = (t - tm[i]) / (tm[i + 1] - tm[i]); a, b = v[i].astype(float), v[i + 1].astype(float); q = a + u * ((-b if a @ b < 0 else b) - a); return q / np.linalg.norm(q)


ap = argparse.ArgumentParser(); ap.add_argument("list"); ap.add_argument("--blender", required=True); a = ap.parse_args(); P = {(x["id"], x["kind"]): x["path"] for x in csv.DictReader(open(a.list))}
for n in ("AnimatedCube", "AnimatedTriangle", "BoxAnimated"):
    p = P[n, "gltf"]; g = read_gltf.G(p); end = max(float(g.acc(s["input"]).max()) for q in g.j["animations"] for s in q["samplers"]); T = [f"{end * f:.4f}" for f in (0, .13, .37, .55, .71, .9)]; o = os.path.join(tempfile.mkdtemp(), "r.pkl")
    subprocess.run([a.blender, "-b", "--factory-startup", "--disable-autoexec", "-P", os.path.join(H, "real_worker.py"), "--", "import", p, o, ",".join(T)], capture_output=True); r = pickle.load(open(o, "rb"))["back"]
    for name, f in (("along the arc, as glTF asks", arc), ("each number on its own", plain)):
        read_gltf.sample = f; S = read_gltf.read(p, T); read_gltf.sample = arc; e = []
        for t in T: x, y = compare.arrays(S["frames"][t]), compare.arrays(r["frames"][t]); e.append(max(compare.far(x["P"], y["P"]), compare.far(y["P"], x["P"])) / np.linalg.norm(np.ptp(x["P"], 0)))
        print(f"{n}, {name}: largest distance {max(e):.1e} of the size")
