"""python repro/advice_adobe.py WORKDIR --adobe PREFIX
Two remedies for USD to glTF with Adobe's plugins, each beside the file it repairs, judged by the suite's own reader and answers:
a Cube turned into a mesh, and timeCodesPerSecond set to 1 with the keys moved to seconds."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pxr import Sdf, Usd, UsdGeom
import common, refs, run
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--adobe", required=True); a = ap.parse_args(); W = os.path.abspath(a.out); os.makedirs(W, exist_ok=True)


def cube_to_mesh(path):
    s = Usd.Stage.Open(path)
    for p in [p for p in s.Traverse() if p.IsA(UsdGeom.Cube)]:
        h = UsdGeom.Cube(p).GetSizeAttr().Get() / 2; p.SetTypeName("Xform"); p.RemoveProperty("size"); m = UsdGeom.Mesh.Define(s, p.GetPath().AppendChild("Geo"))   # a mesh with no Xform above it loses its name
        m.CreatePointsAttr([(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)]); m.CreateSubdivisionSchemeAttr("none")
        m.CreateFaceVertexCountsAttr([4] * 6); m.CreateFaceVertexIndicesAttr([0, 1, 3, 2, 4, 6, 7, 5, 0, 4, 5, 1, 2, 3, 7, 6, 0, 2, 6, 4, 1, 5, 7, 3])
    return s


def seconds(path):
    s = Usd.Stage.Open(path); f = s.GetTimeCodesPerSecond(); flat = s.Flatten()
    def fix(p):
        if p.IsPropertyPath():
            ks = {t: flat.QueryTimeSample(p, t) for t in flat.ListTimeSamplesForPath(p)}
            for t in ks: flat.EraseTimeSample(p, t)
            for t, v in ks.items(): flat.SetTimeSample(p, t / f, v)
    flat.Traverse(Sdf.Path.absoluteRootPath, fix); q = Usd.Stage.Open(flat); lo, hi = s.GetStartTimeCode(), s.GetEndTimeCode()
    q.SetTimeCodesPerSecond(1); q.SetFramesPerSecond(1); q.SetStartTimeCode(lo / f); q.SetEndTimeCode(hi / f); return q


for case, remedy in (("u_cube", cube_to_mesh), ("u_sixty_fps", seconds), ("u_layer_offset", seconds)):
    r = refs.REFS[case]; src = r["write"](W); fixed = os.path.join(W, case + "_fixed.usda"); remedy(src).Export(fixed)
    for name, p in (("as written", src), ("with the remedy", fixed)):
        out = os.path.join(W, "glb", os.path.basename(p) + ".glb"); rc, log = run.adobe(a.adobe, p, out)
        for f in r["facts"]: print("RESULT", case, "|", name, "| source", common.check(run.read_file(p, r["times"], ()), f)[0], "| glTF", *(common.check(run.read_file(out, r["times"], ()), f)))
