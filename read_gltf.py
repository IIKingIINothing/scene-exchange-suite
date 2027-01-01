"""Independent glTF 2.0 reader (numpy only). Turns a .glb/.gltf into the neutral dump."""
import base64, json, math, os, struct, sys
from urllib.parse import unquote
import numpy as np

CT = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}     # smaller matrices have padding rules of their own, and nothing read here uses them
YUP = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])   # glTF Y up to Z up


class G:
    def __init__(s, path):
        raw = open(path, "rb").read(); s.dir = os.path.dirname(path); s.bin = None
        if raw[:4] == b"glTF":
            off = 12
            while off < len(raw):
                n, k = struct.unpack_from("<I4s", raw, off); c = raw[off + 8:off + 8 + n]; off += 8 + n
                if k == b"JSON": s.j = json.loads(c)
                elif k[:3] == b"BIN": s.bin = c
        else:
            s.j = json.loads(raw)
        s.bufs = []
        for b in s.j.get("buffers", []):
            u = b.get("uri")
            s.bufs.append(s.bin if u is None else base64.b64decode(u.split(",", 1)[1]) if u.startswith("data:")
                          else open(os.path.join(s.dir, unquote(u)), "rb").read())

    def picture(s, info, alpha=False):
        """Does this texture reference lead to a picture that is really there? alpha: and can the picture hold alpha? A JPEG cannot."""
        if not info: return False
        t = s.j["textures"][info["index"]]; src = [t["source"]] if "source" in t else [e["source"] for e in t.get("extensions", {}).values() if "source" in e]
        if not src: return False
        im = s.j["images"][src[0]]; u = im.get("uri"); jpg = "jpeg" in im.get("mimeType", "") or bool(u) and (u.startswith("data:image/jpeg") or unquote(u).lower().endswith((".jpg", ".jpeg")))
        return ("bufferView" in im or bool(u) and (u.startswith("data:") or os.path.exists(os.path.join(s.dir, unquote(u))))) and not (alpha and jpg)

    def _view(s, bv, off, dt, n, nc):
        v = s.j["bufferViews"][bv]; dt = np.dtype(dt); stride = v.get("byteStride") or dt.itemsize * nc
        b = s.bufs[v["buffer"]]; o = v.get("byteOffset", 0) + off
        return np.ndarray((n, nc), dt, b, o, (stride, dt.itemsize)).copy() if n else np.zeros((0, nc), dt)

    def acc(s, i):
        a = s.j["accessors"][i]; nc, dt = NC[a["type"]], CT[a["componentType"]]
        r = s._view(a["bufferView"], a.get("byteOffset", 0), dt, a["count"], nc).copy() if "bufferView" in a \
            else np.zeros((a["count"], nc), dt)
        if "sparse" in a:
            sp = a["sparse"]; k = sp["count"]
            ix = s._view(sp["indices"]["bufferView"], sp["indices"].get("byteOffset", 0), CT[sp["indices"]["componentType"]], k, 1)[:, 0]
            r[ix] = s._view(sp["values"]["bufferView"], sp["values"].get("byteOffset", 0), dt, k, nc)
        if a.get("normalized"):
            m = np.iinfo(np.dtype(dt)).max; r = np.maximum(r.astype(float) / m, -1)
        return r


def inv(M):
    """Inverse for normals. A part scaled to nothing has none, so take the nearest thing to one."""
    try: return np.linalg.inv(M)
    except np.linalg.LinAlgError: return np.linalg.pinv(M)


def unit(N): return N / np.maximum(np.linalg.norm(N, axis=1), 1e-30)[:, None]


def quat(q):
    x, y, z, w = np.array(q, float) / np.linalg.norm(q)
    m = np.eye(4)
    m[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                 [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                 [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return m


def trs(t, r, s):
    m = quat(r); m[:3, :3] = m[:3, :3] * np.array(s, float); m[:3, 3] = t; return m


def sample(tm, v, mode, t, rot):
    if mode == "CUBICSPLINE":
        v = v.reshape(len(tm), 3, -1)
        if t <= tm[0]: r = v[0, 1]
        elif t >= tm[-1]: r = v[-1, 1]
        else:
            i = int(np.searchsorted(tm, t, "right")) - 1; d = tm[i + 1] - tm[i]; u = (t - tm[i]) / d
            r = (2 * u**3 - 3 * u**2 + 1) * v[i, 1] + d * (u**3 - 2 * u**2 + u) * v[i, 2] \
                + (-2 * u**3 + 3 * u**2) * v[i + 1, 1] + d * (u**3 - u**2) * v[i + 1, 0]
        return r / np.linalg.norm(r) if rot else r
    if t <= tm[0]: return v[0]
    if t >= tm[-1]: return v[-1]
    i = int(np.searchsorted(tm, t + 1e-6, "right")) - 1
    if i >= len(tm) - 1: return v[-1]
    if mode == "STEP": return v[i]
    u = max(0.0, (t - tm[i]) / (tm[i + 1] - tm[i])); a, b = v[i].astype(float), v[i + 1].astype(float)
    if rot:
        d = a @ b
        if d < 0: b, d = -b, -d
        if d < 0.9995:
            th = math.acos(min(d, 1)); return (math.sin((1 - u) * th) * a + math.sin(u * th) * b) / math.sin(th)
        r = a + u * (b - a); return r / np.linalg.norm(r)
    return a + u * (b - a)


DEFAULT = dict(name=None, base=[1.0, 1.0, 1.0], alpha=1.0, see=0.0, metallic=1.0, roughness=1.0, emission=[0.0, 0.0, 0.0], ior=1.5, transmission=0.0, coat=0.0, coat_rough=0.0, double_sided=False, base_tex=False, rough_tex=False, metal_tex=False, emit_tex=False, alpha_tex=False, normal_tex=False, unlit=False, implicit=True)


def material(g, i, extra):
    if i is None: return dict(DEFAULT)          # glTF 2.0 gives a part with no material these values
    m = json.loads(json.dumps(g.j["materials"][i]))
    for path, val in extra.items():             # animated pointers: /materials/i/...
        d = m; keys = path
        for k in keys[:-1]: d = d.setdefault(k, {})
        d[keys[-1]] = val
    p, e = m.get("pbrMetallicRoughness", {}), m.get("extensions", {})
    bc = p.get("baseColorFactor", [1, 1, 1, 1]); tex = p.get("baseColorTexture")
    em = np.array(m.get("emissiveFactor", [0, 0, 0]), float) * e.get("KHR_materials_emissive_strength", {}).get("emissiveStrength", 1.0)
    mode = m.get("alphaMode", "OPAQUE")
    mr, at = g.picture(p.get("metallicRoughnessTexture")), mode != "OPAQUE" and g.picture(tex, True)
    al = 1.0 if mode == "OPAQUE" else float(bc[3]) if mode == "BLEND" or at else float(bc[3] >= m.get("alphaCutoff", .5))      # with no picture, a cut out material is either there or not
    r = dict(name=m.get("name"), base=[float(c) for c in bc[:3]], alpha=al,
             metallic=p.get("metallicFactor", 1.0), roughness=p.get("roughnessFactor", 1.0), emission=em.tolist(),
             ior=e.get("KHR_materials_ior", {}).get("ior", 1.5),
             transmission=e.get("KHR_materials_transmission", {}).get("transmissionFactor", 0.0),
             coat=e.get("KHR_materials_clearcoat", {}).get("clearcoatFactor", 0.0),
             coat_rough=e.get("KHR_materials_clearcoat", {}).get("clearcoatRoughnessFactor", 0.0),
             double_sided=m.get("doubleSided", False), base_tex=g.picture(tex), alpha_tex=at,
             rough_tex=mr and p.get("roughnessFactor", 1.0) > 0, metal_tex=mr and p.get("metallicFactor", 1.0) > 0, emit_tex=g.picture(m.get("emissiveTexture")) and max(m.get("emissiveFactor", [0, 0, 0])) > 0,       # a factor of 0 switches the picture off
             normal_tex=g.picture(m.get("normalTexture")), unlit="KHR_materials_unlit" in e, **({"diffuse_transmission": e["KHR_materials_diffuse_transmission"].get("diffuseTransmissionFactor", 0.0)} if "KHR_materials_diffuse_transmission" in e else {}))
    if "metallicRoughnessTexture" in p and not mr: r["roughness"] = r["metallic"] = "unresolved: its picture is missing"
    if "emissiveTexture" in m and not g.picture(m["emissiveTexture"]): r["emission"] = "unresolved: its picture is missing"
    tr = r["transmission"]; r["see"] = "unresolved: scattering inside" if tr and "KHR_materials_scatter" in e else "unresolved: textured transmission" if "transmissionTexture" in e.get("KHR_materials_transmission", {}) else 1 - r["alpha"] * (1 - tr)      # how much light goes straight through, whichever way it is written
    if tex:
        x = tex.get("extensions", {}).get("KHR_texture_transform", {})
        r["_uv"] = (x.get("texCoord", tex.get("texCoord", 0)), x.get("offset", [0, 0]), x.get("rotation", 0.0), x.get("scale", [1, 1]))
    return r


def uv_up(uv):                                  # glTF V runs down, the dump's V runs up
    return [[float(u), float(1 - v)] for u, v in uv]


def frame(g, t, anims):
    j = g.j; nodes = j.get("nodes", []); tr = {}; W = {}; vis = {}; ptr = {}
    for a in anims:
        for c in a["channels"]:
            sm = a["samplers"][c["sampler"]]; tm = g.acc(sm["input"])[:, 0].astype(float); v = g.acc(sm["output"])
            tg = c["target"]; path = tg["path"]; mode = sm.get("interpolation", "LINEAR")
            if path == "pointer":
                pt = tg["extensions"]["KHR_animation_pointer"]["pointer"].strip("/").split("/")
                if pt[0] in ("nodes", "meshes") and pt[-1] == "weights":
                    w = sample(tm, v.reshape(len(tm), -1), mode, t, False)
                    for q, nd in enumerate(nodes):
                        if (q if pt[0] == "nodes" else nd.get("mesh")) == int(pt[1]): tr[(q, "weights")] = w
                    continue
                val = sample(tm, v, mode, t, pt[0] == "nodes" and pt[-1] == "rotation"); val = val.tolist() if len(val) > 1 else float(val[0])
                if pt[0] == "nodes" and pt[-1] in ("translation", "rotation", "scale"): tr[(int(pt[1]), pt[-1])] = val
                elif pt[0] == "nodes" and pt[-1] == "visible": vis[int(pt[1])] = bool(val)
                else: ptr[tuple(pt)] = val
                continue
            if "node" not in tg: continue
            if path == "weights":
                n = len(j["meshes"][nodes[tg["node"]]["mesh"]]["primitives"][0].get("targets", []))
                v = v.reshape(len(tm), -1) if mode != "CUBICSPLINE" else v.reshape(len(tm), 3 * n)
            tr[(tg["node"], path)] = sample(tm, v, mode, t, path == "rotation")

    def local(i):
        n = nodes[i]
        if "matrix" in n: return np.array(n["matrix"], float).reshape(4, 4).T
        return trs(tr.get((i, "translation"), n.get("translation", [0, 0, 0])), tr.get((i, "rotation"), n.get("rotation", [0, 0, 0, 1])),
                   tr.get((i, "scale"), n.get("scale", [1, 1, 1])))
    scn = j.get("scenes") or [{"nodes": []}]
    order = []

    def walk(i, M, v, path):
        W[i] = M @ local(i); v = v and vis.get(i, nodes[i].get("extensions", {}).get("KHR_node_visibility", {}).get("visible", True))
        p = path + [nodes[i].get("name", f"node{i}")]; order.append((i, v, p))
        for c in nodes[i].get("children", []): walk(c, W[i], v, p)
    for r in scn[j.get("scene", 0)].get("nodes", []): walk(r, YUP, True, [])

    out = dict(objects=[], cameras=[], lights=[])
    for i, v, path in order:
        n = nodes[i]
        if "mesh" in n:
            me = j["meshes"][n["mesh"]]; w = tr.get((i, "weights"), n.get("weights", me.get("weights")))
            Ms = [W[i]]
            gi = n.get("extensions", {}).get("EXT_mesh_gpu_instancing")
            if gi:
                A = {k: g.acc(x) for k, x in gi["attributes"].items() if not k.startswith("_")}; k = len(next(iter(A.values())))
                Ms = [W[i] @ trs(A["TRANSLATION"][q] if "TRANSLATION" in A else [0, 0, 0], A["ROTATION"][q] if "ROTATION" in A else [0, 0, 0, 1],
                                 A["SCALE"][q] if "SCALE" in A else [1, 1, 1]) for q in range(k)]
            for M in Ms:
                faces = []
                for pr in me["primitives"] or []:         # the Adobe plugins write null for a mesh they could not fill
                    if pr.get("mode", 4) not in (4, 5, 6): continue
                    at = pr["attributes"]; P = g.acc(at["POSITION"]).astype(float)
                    N = g.acc(at["NORMAL"]).astype(float) if "NORMAL" in at else None
                    if w is not None:
                        for q, tg in enumerate(pr.get("targets", [])):
                            if "POSITION" in tg: P = P + float(w[q]) * g.acc(tg["POSITION"])
                            if "NORMAL" in tg and N is not None: N = N + float(w[q]) * g.acc(tg["NORMAL"])
                    if "skin" in n:
                        sk = j["skins"][n["skin"]]; sets = [q for q in range(9) if f"JOINTS_{q}" in at]; J = np.concatenate([g.acc(at[f"JOINTS_{q}"]) for q in sets], 1); Q = np.concatenate([g.acc(at[f"WEIGHTS_{q}"]).astype(float) for q in sets], 1)
                        ib = g.acc(sk["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1) if "inverseBindMatrices" in sk else [np.eye(4)] * len(sk["joints"])
                        JM = np.array([W[q] @ b for q, b in zip(sk["joints"], ib)])
                        B = np.einsum("vk,vkij->vij", Q, JM[J]); Pw = np.einsum("vij,vj->vi", B, np.c_[P, np.ones(len(P))])[:, :3]
                        Nw = None if N is None else unit(np.einsum("vji,vj->vi", inv(B[:, :3, :3]), N))
                    else:
                        Pw = (M @ np.c_[P, np.ones(len(P))].T).T[:, :3]
                        Nw = None
                        if N is not None:
                            Nw = unit(N @ inv(M[:3, :3]))
                    ix = g.acc(pr["indices"])[:, 0] if "indices" in pr else np.arange(len(P))
                    if pr.get("mode", 4) == 5: ix = ix[[k for q in range(len(ix) - 2) for k in ((q, q + 1, q + 2) if q % 2 == 0 else (q, q + 2, q + 1))]]      # strip
                    elif pr.get("mode", 4) == 6: ix = ix[[k for q in range(len(ix) - 2) for k in (q + 1, q + 2, 0)]]      # fan
                    mi = pr.get("material")
                    mt = material(g, mi, {k[2:]: x for k, x in ptr.items() if k[0] == "materials" and int(k[1]) == mi})
                    U = [uv_up(g.acc(at[f"TEXCOORD_{q}"])) if f"TEXCOORD_{q}" in at else None for q in (0, 1)]
                    tu = None
                    if mt and "_uv" in mt:
                        tc, of, ro, sc = mt.pop("_uv")
                        if f"TEXCOORD_{tc}" in at:
                            c, s_ = math.cos(ro), math.sin(ro)
                            tu = uv_up([(of[0] + c * u * sc[0] + s_ * vv * sc[1], of[1] - s_ * u * sc[0] + c * vv * sc[1]) for u, vv in g.acc(at[f"TEXCOORD_{tc}"]).astype(float)])
                    C = g.acc(at["COLOR_0"]).astype(float)[:, :3].tolist() if "COLOR_0" in at else None
                    cust = {k[1:].lower(): g.acc(x).astype(float) for k, x in at.items() if k.startswith("_")}
                    for a in range(0, len(ix) - 2, 3):
                        q = [int(x) for x in ix[a:a + 3]]
                        f = dict(p=[Pw[x].tolist() for x in q], mat=mt)
                        for key, arr in (("uv0", U[0]), ("uv1", U[1]), ("tuv", tu), ("col", C)):
                            f[key] = [list(arr[x]) for x in q] if arr is not None else None
                        if Nw is not None: f["nrm"] = [Nw[x].tolist() for x in q]
                        else:        # glTF 2.0: with no normals stored, a viewer must use flat ones
                            fl = np.cross(Pw[q[1]] - Pw[q[0]], Pw[q[2]] - Pw[q[0]]) * (-1 if "skin" not in n and np.linalg.det(M[:3, :3]) < 0 else 1); ln = np.linalg.norm(fl)
                            f["nrm"] = [(fl / ln).tolist()] * 3 if ln else None
                        for k, arr in cust.items(): f["attr_" + k] = [arr[x].tolist() for x in q]
                        faces.append(f)
                out["objects"].append(dict(name=path[-1], path=path[:-1], data=n["mesh"], visible=v, faces=faces))
        if "camera" in n:
            c = json.loads(json.dumps(j["cameras"][n["camera"]])); M = W[i]
            for k, x in ptr.items():
                if k[0] == "cameras" and int(k[1]) == n["camera"]: c[k[2]][k[3]] = x
            d = dict(type=c["type"], pos=M[:3, 3].tolist(), forward=(-M[:3, 2] / np.linalg.norm(M[:3, 2])).tolist())
            if c["type"] == "perspective":
                q = c["perspective"]; d.update(vfov=math.degrees(q["yfov"]), near=q["znear"], far=q.get("zfar"), shift=None)
                if "aspectRatio" in q: d["hfov"] = math.degrees(2 * math.atan(math.tan(q["yfov"] / 2) * q["aspectRatio"]))
            else:
                q = c["orthographic"]; d.update(width=2 * q["xmag"], height=2 * q["ymag"], near=q["znear"], far=q["zfar"])
            out["cameras"].append(d)
        li = n.get("extensions", {}).get("KHR_lights_punctual")
        if li and v:              # KHR_node_visibility holds for lights too
            l = json.loads(json.dumps(j["extensions"]["KHR_lights_punctual"]["lights"][li["light"]])); M = W[i]
            for k, x in ptr.items():
                if k[:3] == ("extensions", "KHR_lights_punctual", "lights") and int(k[3]) == li["light"]: l[k[4]] = x
            d = dict(type=l["type"], color=l.get("color", [1, 1, 1]), strength=l.get("intensity", 1.0), pos=M[:3, 3].tolist(),
                     dir=(-M[:3, 2] / np.linalg.norm(M[:3, 2])).tolist())
            if l["type"] == "spot": q = l.get("spot", {}); d.update(outer=math.degrees(q.get("outerConeAngle", math.pi / 4)), inner=math.degrees(q.get("innerConeAngle", 0)))
            out["lights"].append(d)
    return out


def read(path, times, clips=()):
    g = G(path); an = g.j.get("animations", [])
    d = dict(frames={t: frame(g, float(t), an) for t in times}, clips={})
    for a in an:
        if a.get("name") in clips: d["clips"][a["name"]] = {t: frame(g, float(t), [a]) for t in times}
    d["clip_names"] = [a.get("name") for a in an]
    own = [x for k in ("scenes", "nodes", "meshes", "materials", "cameras") for x in g.j.get(k, [])] + g.j.get("extensions", {}).get("KHR_lights_punctual", {}).get("lights", [])
    d["prop_list"] = [(k, v) for n in own if isinstance(n.get("extras"), dict) for k, v in n["extras"].items() if k != "targetNames"]      # targetNames is how shape keys are named, not a custom property
    d["props"] = dict(d["prop_list"])
    d["names"] = [n.get("name", "") for n in g.j.get("nodes", [])]
    d["extensions"] = g.j.get("extensionsUsed", [])
    return d
