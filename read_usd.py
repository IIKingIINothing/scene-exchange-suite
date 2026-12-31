"""Independent OpenUSD reader (usd-core). Turns a USD stage into the neutral dump."""
import math
import numpy as np
from pxr import Usd, UsdGeom, UsdShade, UsdSkel, UsdLux, Gf, Sdf


def npm(m):                                     # Gf is row-vector; transpose to column-vector
    return np.array(m).T


def shader_in(sh, name, tc):
    """(constant, texture shader) for a UsdPreviewSurface input."""
    i = sh.GetInput(name)
    if not i: return None, None
    for a in UsdShade.Utils.GetValueProducingAttributes(i):
        if UsdShade.Utils.GetType(a.GetName()) == UsdShade.AttributeType.Output:
            return None, (UsdShade.Shader(a.GetPrim()), a.GetName().split(":")[-1])
        return a.Get(tc), None
    return i.Get(tc), None


def tex_info(sh, tc):
    """Follow a UsdUVTexture back to its primvar, collecting the 2D transform."""
    st, name, xf = sh.GetInput("st"), "st", None
    while st:
        src = st.GetConnectedSources()[0]
        if not src: break
        n = UsdShade.Shader(src[0].source.GetPrim()); k = n.GetIdAttr().Get()
        if k == "UsdTransform2d":
            g = lambda q, d: (n.GetInput(q).Get(tc) if n.GetInput(q) and n.GetInput(q).Get(tc) is not None else d)
            xf = (g("scale", (1, 1)), g("rotation", 0.0), g("translation", (0, 0))); st = n.GetInput("in"); continue
        if k and k.startswith("UsdPrimvarReader"):
            v, _ = shader_in(n, "varname", tc); name = v or name
        break
    sc = sh.GetInput("scale"); sc = sc.Get(tc) if sc else None
    return name, xf, list(sc)[:3] if sc is not None else [1, 1, 1]


DEF = dict(diffuseColor=(.18, .18, .18), opacity=1.0, metallic=0.0, roughness=.5, emissiveColor=(0, 0, 0), ior=1.5, clearcoat=0.0, clearcoatRoughness=.01)


def material(prim, tc, double):
    m, rel = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
    if not m: return None
    s = m.ComputeSurfaceSource()[0]
    if not s or s.GetIdAttr().Get() != "UsdPreviewSurface":
        return dict(name=m.GetPrim().GetName(), base="unresolved: no preview surface")
    v = {}; tex = None
    for k, d in DEF.items():
        c, t = shader_in(s, k, tc)
        if t:
            if k == "diffuseColor" and "Texture" in (t[0].GetIdAttr().Get() or ""): tex = tex_info(t[0], tc); c = tex[2]
            elif k == "diffuseColor": c = "unresolved: colour taken from the geometry or another node"      # a primvar reader, for one, brings no picture
            else: c = f"unresolved: textured {k}"
        elif c is None: c = d
        v[k] = c if isinstance(c, str) else ([float(x) for x in c] if hasattr(c, "__len__") else float(c))
    o = m.ComputeSurfaceSource("mtlx")[0]; tw = None         # the preview surface has no transmission, an OpenPBR one beside it may
    if o and "open_pbr" in (o.GetIdAttr().Get() or ""):
        c, t = shader_in(o, "transmission_weight", tc); tw = "unresolved: textured transmission" if t else 0.0 if c is None else float(c)
    return dict(name=m.GetPrim().GetName(), base=v["diffuseColor"], alpha=v["opacity"], metallic=v["metallic"], roughness=v["roughness"],
                emission=v["emissiveColor"], ior=v["ior"], transmission=tw, coat=v["clearcoat"], coat_rough=v["clearcoatRoughness"],
                double_sided=double, base_tex=tex is not None, _tex=tex,
                see=v["opacity"] if isinstance(v["opacity"], str) else 1 - v["opacity"], mixed=True)      # opacity holds coverage and glass in one number, so only their joint effect can be compared


def corner_vals(pv, tc, idx, fi, corner0):
    """Value of a primvar at each corner of face fi."""
    v, ip = pv
    if v is None or len(v) == 0: return None
    L = lambda x: [float(q) for q in x] if hasattr(x, "__len__") else [float(x)]
    if ip == "faceVarying": return [L(v[corner0 + k]) for k in range(len(idx))]
    if ip in ("vertex", "varying"): return [L(v[i]) for i in idx]
    if ip == "uniform": return [L(v[fi])] * len(idx)
    return [L(v[0])] * len(idx)


def mesh_faces(prim, M, tc, cache_pts=None):
    me = UsdGeom.Mesh(prim); P = me.GetPointsAttr().Get(tc)
    if not P: return []
    P = np.array(P, float); Pw = (M @ np.c_[P, np.ones(len(P))].T).T[:, :3]
    cnt, ix = me.GetFaceVertexCountsAttr().Get(tc) or [], me.GetFaceVertexIndicesAttr().Get(tc) or []
    left = me.GetOrientationAttr().Get(tc) == "leftHanded"
    holes = set(me.GetHoleIndicesAttr().Get(tc) or []); dbl = bool(me.GetDoubleSidedAttr().Get(tc))
    whole = material(prim, tc, dbl); per = {}
    for s in UsdShade.MaterialBindingAPI(prim).GetMaterialBindSubsets():
        for f in s.GetIndicesAttr().Get(tc) or []: per[f] = material(s.GetPrim(), tc, dbl)
    pvs = {p.GetPrimvarName(): p for p in UsdGeom.PrimvarsAPI(prim).FindPrimvarsWithInheritance() if p.HasValue()}
    flat = {n: (p.ComputeFlattened(tc), p.GetInterpolation()) for n, p in pvs.items()}       # once for each mesh, since a real mesh has many faces
    uvn = [n for n, p in pvs.items() if str(p.GetTypeName()) in ('texCoord2f[]', 'float2[]')]
    uvn.sort(key=lambda n: (n != "st", n))
    try: np_inv = np.linalg.inv(M[:3, :3]).T
    except np.linalg.LinAlgError: np_inv = np.linalg.pinv(M[:3, :3]).T      # a part scaled to nothing
    out = []; c0 = 0
    nv = me.GetNormalsAttr().Get(tc); ni = me.GetNormalsInterpolation()
    if "normals" in pvs: nv, ni = pvs["normals"].ComputeFlattened(tc), pvs["normals"].GetInterpolation()
    for fi, n in enumerate(cnt):
        idx = list(ix[c0:c0 + n])
        if fi in holes: c0 += n; continue
        mt = per.get(fi, whole); mt = dict(mt) if mt else None
        f = dict(p=[Pw[i].tolist() for i in idx], mat=mt, uv0=None, uv1=None, tuv=None, col=None, nrm=None)
        for k, nme in enumerate(uvn[:2]): f[f"uv{k}"] = corner_vals(flat[nme], tc, idx, fi, c0)
        tx = mt.pop("_tex", None) if mt else None
        if tx and tx[0] in pvs:
            uv = corner_vals(flat[tx[0]], tc, idx, fi, c0)
            if tx[1]:
                sc, ro, tr = tx[1]; c, s = math.cos(math.radians(ro)), math.sin(math.radians(ro))
                uv = [[c * u * sc[0] - s * v * sc[1] + tr[0], s * u * sc[0] + c * v * sc[1] + tr[1]] for u, v in uv]
            f["tuv"] = uv
        cn = "displayColor" if "displayColor" in pvs else next((k for k, p in pvs.items() if "color" in str(p.GetTypeName())), None)
        if cn: f["col"] = [v[:3] for v in corner_vals(flat[cn], tc, idx, fi, c0) or []] or None
        for k, p in pvs.items():
            if k not in uvn and k not in ("displayColor", "displayOpacity", "normals") and "skel" not in k:
                try: f["attr_" + k.lower().lstrip("_")] = corner_vals(flat[k], tc, idx, fi, c0)
                except (TypeError, IndexError): pass
        if nv:
            q = [nv[c0 + k] if ni == "faceVarying" else nv[fi] if ni == "uniform" else nv[i] for k, i in enumerate(idx)]
        else:                                   # no authored normals: take them from the winding
            a, b, c = (np.array(P[i]) for i in idx[:3]); q = [np.cross(b - a, c - a) * (-1 if left else 1)] * n
        if True:
            q = [np_inv @ np.array(x, float) for x in q]; f["nrm"] = [(x / max(np.linalg.norm(x), 1e-30)).tolist() for x in q]
        out.append(f); c0 += n
    return out


GP = {"Cube": lambda g, t: [(x, y, z) for x in (-g.GetSizeAttr().Get(t) / 2, g.GetSizeAttr().Get(t) / 2)
                            for y in (-g.GetSizeAttr().Get(t) / 2, g.GetSizeAttr().Get(t) / 2) for z in (-g.GetSizeAttr().Get(t) / 2, g.GetSizeAttr().Get(t) / 2)]}


def frame(stage, sec, fix):
    tc = Usd.TimeCode(sec * stage.GetTimeCodesPerSecond()); xc = UsdGeom.XformCache(tc)
    out = dict(objects=[], cameras=[], lights=[]); K = np.linalg.norm(fix[:3, 0])
    W = lambda p: fix @ npm(xc.GetLocalToWorldTransform(p))
    inside = set()
    for pi in Usd.PrimRange(stage.GetPseudoRoot(), Usd.TraverseInstanceProxies()):
        if pi.IsA(UsdGeom.PointInstancer):
            I = UsdGeom.PointInstancer(pi); inside.add(str(pi.GetPath())); base = W(pi)
            vis = UsdGeom.Imageable(pi).ComputeVisibility(tc) != "invisible"
            xs = I.ComputeInstanceTransformsAtTime(tc, tc, UsdGeom.PointInstancer.ExcludeProtoXform) or []
            pr = I.GetProtoIndicesAttr().Get(tc); mask = I.ComputeMaskAtTime(tc); tg = I.GetPrototypesRel().GetTargets()
            pr = [q for k, q in enumerate(pr or []) if not mask or mask[k]]
            for x, q in zip(xs, pr):
                root = stage.GetPrimAtPath(tg[q]); r0 = np.linalg.inv(npm(xc.GetParentToWorldTransform(root)))
                # prototypes usually sit below an "over", so do not ask for defined prims here
                for m in Usd.PrimRange(root, Usd.TraverseInstanceProxies(Usd.PrimIsActive & Usd.PrimIsLoaded)):
                    if m.IsA(UsdGeom.Mesh):
                        M = base @ npm(x) @ r0 @ npm(xc.GetLocalToWorldTransform(m))
                        src = m.GetPrimInPrototype() if m.IsInstanceProxy() else m
                        out["objects"].append(dict(name=m.GetName(), path=str(pi.GetPath()).strip("/").split("/"), data=str(src.GetPath()), visible=vis, faces=mesh_faces(m, M, tc)))
    for p in Usd.PrimRange(stage.GetPseudoRoot(), Usd.TraverseInstanceProxies()):
        if any(str(p.GetPath()).startswith(q + "/") for q in inside): continue
        im = UsdGeom.Imageable(p)
        if p.IsA(UsdGeom.Mesh) or p.IsA(UsdGeom.Cube):
            vis = im.ComputeVisibility(tc) != "invisible" and im.ComputePurpose() in ("default", "render"); M = W(p)
            src = p.GetPrimInPrototype() if p.IsInstanceProxy() else p
            if p.IsA(UsdGeom.Mesh): fs = mesh_faces(p, M, tc)
            else: fs = [dict(p=[(M @ [*q, 1])[:3].tolist() for q in GP["Cube"](UsdGeom.Cube(p), tc)], mat=None)]
            out["objects"].append(dict(name=p.GetName(), path=str(p.GetPath()).strip("/").split("/")[:-1], data=str(src.GetPath()), visible=vis, faces=fs)) if fs else None
        elif p.IsA(UsdGeom.Camera):
            c = UsdGeom.Camera(p).GetCamera(tc); M = W(p)
            d = dict(type=c.projection.name.lower(), pos=M[:3, 3].tolist(), forward=(-M[:3, 2] / np.linalg.norm(M[:3, 2])).tolist())
            r = c.clippingRange; d.update(near=r.min * K, far=r.max * K)
            if "ersp" in str(c.projection): d.update(type="perspective", vfov=c.GetFieldOfView(Gf.Camera.FOVVertical), hfov=c.GetFieldOfView(Gf.Camera.FOVHorizontal),
                                                     shift=[c.horizontalApertureOffset / c.horizontalAperture, c.verticalApertureOffset / c.horizontalAperture])
            else: d.update(type="orthographic", width=c.horizontalAperture / 10 * K, height=c.verticalAperture / 10 * K)
            out["cameras"].append(d)
        elif p.HasAPI(UsdLux.LightAPI) and im.ComputeVisibility(tc) != "invisible":
            l = UsdLux.LightAPI(p); M = W(p); k = p.GetTypeName()
            d = dict(type={"DistantLight": "directional", "SphereLight": "point"}.get(k, k), color=list(l.GetColorAttr().Get(tc)),
                     strength=float(l.GetIntensityAttr().Get(tc)) * 2 ** float(l.GetExposureAttr().Get(tc)), pos=M[:3, 3].tolist(), dir=(-M[:3, 2] / np.linalg.norm(M[:3, 2])).tolist())
            sh = UsdLux.ShapingAPI(p); a = sh.GetShapingConeAngleAttr().Get(tc) if p.HasAPI(UsdLux.ShapingAPI) else None
            if k in ("SphereLight", "DiskLight") and a is not None and a < 90: d.update(type="spot", outer=float(a), inner=float(a) * (1 - float(sh.GetShapingConeSoftnessAttr().Get(tc) or 0)))
            if k != "DomeLight": out["lights"].append(d)
    return out


def read(path, times, clips=()):
    stage = Usd.Stage.Open(path)
    k = UsdGeom.GetStageMetersPerUnit(stage)
    ax = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]]) if UsdGeom.GetStageUpAxis(stage) == "Y" else np.eye(4)
    fix = np.diag([k, k, k, 1.0]) @ ax
    props, names = {}, []
    for p in Usd.PrimRange(stage.GetPseudoRoot(), Usd.TraverseInstanceProxies()):
        names.append(p.GetDisplayName() or p.GetName())
        for a in p.GetAttributes():
            n = a.GetName()
            if n.startswith("userProperties:") and "blender" not in n:
                v = a.Get(); props[n.split(":")[-1]] = list(v) if hasattr(v, "__len__") and not isinstance(v, str) else v
    if any(p.IsA(UsdSkel.Root) for p in stage.Traverse()):       # let OpenUSD apply skinning and blend shapes
        flat = Usd.Stage.Open(stage.Flatten()); r = Usd.PrimRange(flat.GetPseudoRoot()); UsdSkel.BakeSkinning(r); stage = flat
    return dict(frames={t: frame(stage, float(t), fix) for t in times}, clips={}, clip_names=[], props=props, names=names, extensions=[])
