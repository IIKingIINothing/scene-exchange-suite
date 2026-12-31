"""python causes_public.py LIST OUT --adobe PREFIX. For every public USD file with a MaterialX material beside a preview surface: convert it as it is, then with the MaterialX connection alone removed, and say which corners still carry a base colour picture.
The edit is a layer above the file, so the file itself is never changed."""
import argparse, collections as C, concurrent.futures as cf, csv, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.dirname(H)]
import compare, read_usd, run, run_real
from pxr import Sdf, Usd, UsdShade


def one(x, out, prefix):
    n = run_real.usd_info(x["path"])["faces"]
    if not 0 < n <= run_real.LIMIT: return []
    s = Usd.Stage.Open(x["path"]); mats = [UsdShade.Material(p) for p in s.TraverseAll() if p.IsA(UsdShade.Material)]; ids = C.Counter()
    for m in mats:
        o = m.GetSurfaceOutput("mtlx"); c = m.ComputeSurfaceSource("mtlx")[0] if o and o.HasConnectedSource() else None; ids[c.GetIdAttr().Get() if c else "none"] += 1
    rows = []; src = read_usd.read(x["path"], ["0"])
    for name in ("as published", "MaterialX removed"):
        d = os.path.join(out, x["id"], name.split()[0]); os.makedirs(d, exist_ok=True); p = os.path.join(d, "top.usda"); L = Sdf.Layer.CreateNew(p) if not os.path.exists(p) else Sdf.Layer.FindOrOpen(p); L.Clear(); L.subLayerPaths.append(x["path"])
        r = s.GetRootLayer()
        for k in ("metersPerUnit", "upAxis", "timeCodesPerSecond", "startTimeCode", "endTimeCode"):
            if r.pseudoRoot.HasInfo(k): L.pseudoRoot.SetInfo(k, r.pseudoRoot.GetInfo(k))
        L.defaultPrim = r.defaultPrim; t = Usd.Stage.Open(L)
        if name != "as published":
            for m in mats:
                a = t.GetPrimAtPath(m.GetPath()).GetAttribute("outputs:mtlx:surface")
                if a: a.SetConnections([])
        L.Save(); q = os.path.join(d, "out.glb"); rc, log = run.adobe(prefix, p, q)
        got = run.read_file(q, ["0"], ()) if os.path.exists(q) else dict(error=log[-200:]); res = compare.compare(src, got, ["0"])      # the plugins can raise an error and still leave a whole file
        rows.append(dict(id=x["id"], materialx=" ".join(f"{k}:{q}" for k, q in sorted(ids.items())), file=name, **{k.replace(" ", "_"): " ".join(res.get(k, ("absent", ""))) for k in ("material picture", "texture placement", "material base", "material roughness")}, messages=len(run.signals(log)), exit_code=rc, last_message=(log.strip().splitlines() or [""])[-1][:200] if rc else ""))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("list"); ap.add_argument("out"); ap.add_argument("--adobe", required=True); a = ap.parse_args()
    L = [x for x in csv.DictReader(open(a.list)) if x["kind"] == "usd" and "oly" in x["group"]]; os.makedirs(a.out, exist_ok=True)
    with cf.ProcessPoolExecutor(os.cpu_count()) as ex: rows = sum(ex.map(one, L, [a.out] * len(L), [a.adobe] * len(L)), [])
    with open(os.path.join(a.out, "causes_public.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
    print(C.Counter((r["file"], r["material_picture"].split()[0], r["texture_placement"].split()[0], r["messages"] > 0) for r in rows))
