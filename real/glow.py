"""python real/glow.py LIST RUN_REAL_OUT OUT. Which Poly Haven USD files gain a glow in the glTF that Adobe's plugins write? Reads every material, so parts too small for the sampled comparison count too. Writes glow.csv."""
import argparse, csv, json, os, struct
from pxr import Usd, UsdShade
ap = argparse.ArgumentParser(); ap.add_argument("list"); ap.add_argument("run"); ap.add_argument("out"); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); rows = []
for x in csv.DictReader(open(a.list)):
    p = os.path.join(a.run, x["group"], x["kind"], x["id"], "a.glb")
    if x["group"] != "Poly Haven" or x["kind"] != "usd" or not os.path.exists(p): continue
    b = open(p, "rb").read(); g = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]]); S = {}
    stage = Usd.Stage.Open(x["path"])
    for q in stage.Traverse():
        if q.IsA(UsdShade.Shader) and "open_pbr" in str(q.GetAttribute("info:id").Get()):
            c, l = (q.GetAttribute("inputs:" + n) for n in ("emission_color", "emission_luminance")); wired = any(t and t.HasAuthoredConnections() for t in (c, l))
            S[q.GetParent().GetName()] = (wired, list(c.Get()) if c and c.Get() is not None else [1, 1, 1], l.Get() if l and l.Get() is not None else 0)
    for m in g.get("materials", []):
        e = m.get("emissiveFactor", [0, 0, 0]); k = m.get("extensions", {}).get("KHR_materials_emissive_strength", {}).get("emissiveStrength", 1); s = S.get(m.get("name"))
        rows.append(dict(id=x["id"], material=m.get("name"), openpbr=s is not None, source_colour="" if not s else "wired" if s[0] else [round(v, 4) for v in s[1]], source_strength="" if not s else s[2], gltf_emission=[round(v * k, 4) for v in e], gltf_picture="emissiveTexture" in m, gains_glow=bool(s and not s[0] and not s[2] and max(e) * k > 0)))
with open(os.path.join(a.out, "glow.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
print("files", len({r["id"] for r in rows}), "| with OpenPBR", len({r["id"] for r in rows if r["openpbr"]}), "| that gain a glow", len({r["id"] for r in rows if r["gains_glow"]}))
