"""Compares two dumps of one scene when no answers are known in advance: the source file as an independent reader sees it, and the converted copy.
Every aspect is preserved, changed, lost or unresolved (the scene holds it, but this method cannot judge it). An aspect the source does not hold is left out."""
import math
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree
KEYS = ("base", "alpha", "metallic", "roughness", "emission", "translucent")
PIC = dict(roughness="rough_tex", metallic="metal_tex", emission="emit_tex", alpha="alpha_tex"); PICS = ("base_tex", "normal_tex", *PIC.values())
NAMES = dict(base_tex="picture", rough_tex="roughness picture", metal_tex="metallic picture", emit_tex="emission picture", alpha_tex="alpha picture", normal_tex="normal picture", translucent="light through leaves")
PREVIEW = "preview surface alone: see through"      # told apart from a loss: the file holds the glass in its richer material, and a program that reads the preview surface alone shows none


def areas(q):
    """Least and greatest area of a polygon. A bent one has no single area: it depends on how it is cut into triangles."""
    q = q.tolist(); m = len(q); big = []
    for s in range(m if 3 < m <= 8 else 1):
        r = q[s:] + q[:s]; x0, y0, z0 = r[0]; e = [(x - x0, y - y0, z - z0) for x, y, z in r[1:]]; v = [0.0] * 3; t = 0.0
        for (ax, ay, az), (bx, by, bz) in zip(e, e[1:]):
            c = (ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx); t += math.sqrt(c[0] * c[0] + c[1] * c[1] + c[2] * c[2]) / 2
            for i in range(3): v[i] += c[i]
        big.append(t)
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) / 2, max(big)


def arrays(fr):
    """Corners of every visible face as flat arrays."""
    P, F, O = [], [], []; n = lo = hi = 0
    for k, o in enumerate(x for x in fr["objects"] if x["visible"]):
        for f in o["faces"]:
            q = np.asarray(f["p"], float); P.append(q); F += [(f, i) for i in range(len(q))]; O += [k] * len(q); n += 1
            a, b = areas(q); lo += a; hi += b
    return dict(P=np.concatenate(P) if P else np.zeros((0, 3)), F=F, faces=n, area=(lo, hi), objects=len(set(O)))


def far(a, b): return float(cKDTree(b).query(a)[0].max()) if len(a) and len(b) else float("inf")


def shape(a, b, D):
    if not len(a["P"]) and not len(b["P"]): return "preserved", "nothing visible, as it should be"
    if not len(b["P"]): return "lost", "nothing visible arrives"
    d = max(far(a["P"], b["P"]), far(b["P"], a["P"])); r = b["area"][1] / a["area"][1] if a["area"][1] else 1
    if d <= 1e-3 * D and (abs(r - 1) <= .01 or a["area"][0] * .99 <= b["area"][1] and b["area"][0] <= a["area"][1] * 1.01): return "preserved", f"max error {d / D:.1e} of the size, area x{r:.3f}"
    return "changed", f"max error {d / D:.2g} of the size, area x{r:.3f}, {b['objects']} parts of {a['objects']}"


def judge(val, ok, total, need=.99):
    """val: list of True, False, None (not judged). total: how many sampled corners of the source hold the value. A verdict needs at least half of them."""
    v = [x for x in val if x is not None]
    if not v: return "unresolved", "cannot be judged"
    if len(v) < total / 2: return "unresolved", f"only {len(v)} of {total} sampled corners can be judged"
    s = sum(v) / len(v); return ("preserved" if s >= need else "lost" if s <= .01 else "changed"), f"{s:.1%} of {len(v)} sampled corners agree" + ("" if s >= need else ok)


def named(x):
    """One name for a flat light, whatever each reader calls it."""
    return dict(x, type={"RectLight": "area", "DiskLight": "area"}.get(x["type"], x["type"]))


def num(x): return isinstance(x, (int, float, bool)) or (isinstance(x, (list, tuple)) and all(isinstance(q, (int, float)) for q in x))


def unread(m, k):
    """Does the source hold something here that the reader could not work out? Such a corner counts as not judged, and never as absent."""
    if not m or m.get("implicit") or m.get("unlit") and k not in ("base", "alpha", "base_tex", "alpha_tex"): return False
    return isinstance(m.get(k), str) or m.get(k) is None and (k in PICS and k in m or k != "translucent" and set(m) <= {"name", "base"} and isinstance(m.get("base"), str))


def look(m, k, mixed):
    """One material value. When either side is a USD preview surface, what counts for alpha is how much light goes straight through."""
    if m is None: return "absent"
    if k == "translucent": return m.get(k, m.get("diffuse_transmission", 0.0 if not isinstance(m.get("base"), str) or "see" in m else None))      # only a Blender scene asks for it here; a file without the extension has none
    return m.get("see") if k == "alpha" and mixed else m.get(k)


def has_pic(m, k, mixed):
    """Does a picture drive this value? Opacity written as one minus transmission is the same picture under another name."""
    return bool(m.get(k) or k == "alpha_tex" and mixed and m.get("trans_tex")) if m.get(k) is not None else None


def materials(a, ix, hit, keys=KEYS + PICS, only=None):
    """only: a function that says whether a source corner's value is to be judged, for values that change over time."""
    out = {}
    def held(m, k): return m and not m.get("implicit") and m.get(k) is not None and num(m[k]) and not (m.get("unlit") and k in ("metallic", "roughness", "emission", "rough_tex", "metal_tex", "emit_tex", "normal_tex")) and not (k in PICS and not m[k])      # an unlit material shows its base colour alone; only a corner that has a picture can lose it
    for k in keys:
        v = []; ex = ""; total = sum(bool(held(a["F"][i][0].get("mat"), k) or unread(a["F"][i][0].get("mat"), k)) and (only is None or only(i, k)) for i in ix)
        for f, i, C, n in hit:
            m = f.get("mat")
            if not held(m, k) or only is not None and not only(n, k): continue
            g = []; t = False
            for c, _ in C:
                q = c.get("mat"); mixed = bool(m.get("mixed") or q and q.get("mixed")); x, y = look(m, k, mixed), has_pic(q, k, mixed) if q and k == "alpha_tex" else look(q, k, mixed)
                if not num(x) or q and k in PIC and m.get(PIC[k]) and not has_pic(q, PIC[k], mixed): g.append(None); continue      # where a picture drove the value and is gone, that loss is counted once, as the picture
                p = PIC.get(k, "base_tex" if k == "base" else None)
                if q and p and m.get(p) is False and has_pic(q, p, mixed) and num(y) and np.any(np.asarray(y, float)): g.append(None); continue      # the number moved into a picture, whose pixels are not read; a picture times zero is still zero
                g.append(y)
                for z in [x] + ([m["see_preview"]] if k == "alpha" and num(m.get("see_preview")) else []):         # a USD source can say it twice, and either is a faithful reading
                    t |= num(y) and bool(np.abs(np.asarray(y, float) - np.asarray(z, float)).max() <= .01 * max(1, np.abs(np.asarray(z, float)).max()))
            if not t and any(not num(q) and q != "absent" for q in g): v.append(None); continue      # parts touch here and one of them holds a value the reader cannot work out
            v.append(t); h = [q for q in g if num(q)]
            if not t and not ex: ex = f", e.g. {'share of light let through ' if k == 'alpha' and mixed else ''}{np.round(np.asarray(look(m, k, mixed), float), 3).tolist()} became {np.round(np.asarray(h[0], float), 3).tolist() if h else 'no material'}"
        if v: out[k] = judge(v, ex, total)
        elif only is None and any(unread(a["F"][i][0].get("mat"), k) for i in ix): out[k] = ("unresolved", "the reader cannot follow this material")
    return out


def placed(kind, L, M):
    """Cameras or lights of one moment, matched one to one."""
    ks = ("type", "pos", "forward", "width", "fov") if kind == "cameras" else ("type", "pos", "dir", "color", "outer", "strength"); bad = []
    if not M: return "lost", f"none of {len(L)}"
    D2 = max([1e-6] + [float(np.linalg.norm(x["pos"])) for x in L]); u = lambda q: np.asarray(q.get("dir", q.get("forward")), float)
    top = lambda X, ty: max([x["strength"] for x in X if x["type"] == ty] or [0])      # units differ between formats, so brightness is compared with the brightest light of the same type
    cost = [[1e6 * (y["type"] != x["type"]) + float(np.linalg.norm(np.subtract(y["pos"], x["pos"])) + np.linalg.norm(u(y) - u(x)) + (np.linalg.norm(np.subtract(y["color"], x["color"])) if kind == "lights" else 0)) for y in M] for x in L]
    for p, q in zip(*linear_sum_assignment(cost)):
        x, y = L[p], M[q]
        for k in ks:
            if k == "fov":          # width and height of the view both follow from the picture's shape, which these formats do not fix: one right angle is enough
                w = [e for e in ("vfov", "hfov") if x.get(e) is not None and y.get(e) is not None]
                if w and not any(abs(x[e] - y[e]) <= .01 * max(1, x[e]) for e in w): bad.append(f"view {x[w[0]]:.2f} became {y[w[0]]:.2f} degrees")
                continue
            if x.get(k) is None or x["type"] == "directional" and k == "pos" or x["type"] == "point" and k == "dir": continue
            if k == "strength":
                s, r = top(L, x["type"]), top(M, y["type"])
                if s and (not r or abs(x[k] / s - y[k] / r) > .01): bad.append(f"relative brightness {x[k] / s:.2f} became {y[k] / r if r else 0:.2f}")
                continue
            if isinstance(x[k], str): ok = x[k] == y.get(k)
            else: ok = y.get(k) is not None and np.abs(np.asarray(x[k], float) - np.asarray(y[k], float)).max() <= (1e-3 * D2 + 1e-5 if k == "pos" else .01 * max(1, abs(np.max(x[k]))))
            if not ok: bad.append(f"{k} {np.round(x[k], 3).tolist() if not isinstance(x[k], str) else x[k]} became {y.get(k)}")
    if len(M) != len(L): bad.append(f"{len(M)} of {len(L)}")
    return ("changed", "; ".join(bad)[:200]) if bad else ("preserved", str(len(L)))


def equal(x, y):
    """A custom property keeps its name and its value. Formats differ in whether 1 is a whole number."""
    if num(x) and num(y): x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float)); return x.shape == y.shape and bool(np.abs(x - y).max(initial=0) <= 1e-5 * max(1, np.abs(x).max(initial=0)))
    return x == y


def compare(S, R, times, subdiv=False, skip=()):
    """times: strings, seconds. skip: aspects that the source reader cannot judge, with the reason."""
    if R is None or "frames" not in R: return {"file": ("lost", (R or {}).get("error", "no file")[-200:])}
    out = {}; fs, fr = S["frames"][times[0]], R["frames"][times[0]]; a, b = arrays(fs), arrays(fr)
    if len(a["P"]):
        D = float(np.linalg.norm(np.ptp(a["P"], 0))) or 1.0; out["shape"] = shape(a, b, D)
        rng = np.random.default_rng(0); ix = rng.choice(len(a["F"]), min(1500, len(a["F"])), False)
        near = cKDTree(b["P"]).query_ball_point(a["P"][ix], 1e-4 * D + 1e-7) if len(b["P"]) else [[]] * len(ix)
        hit = [(a["F"][i][0], a["F"][i][1], [b["F"][q] for q in n], i) for i, n in zip(ix, near) if n]      # a corner that moved is a shape fault, counted once
        def attr(k, tol, ang=False):
            v = []; miss = 0; total = sum(a["F"][i][0].get(k) is not None for i in ix)
            for f, i, C, _ in hit:
                if f.get(k) is None: continue
                g = [c[k][q] for c, q in C if c.get(k) is not None]
                if k == "tuv" and not g and any(c.get("mat") and (c["mat"].get("base_tex") is None or c["mat"].get("uv_unknown")) for c, _ in C): continue      # the reader cannot follow this material
                if k == "tuv" and not g and any(c.get("mat") for c, _ in C) and not any(c["mat"].get("base_tex") for c, _ in C if c.get("mat")): continue      # a placement cannot outlive its picture, whose loss is counted once
                miss += not g
                x = np.asarray(f[k][i], float)
                v.append(bool(g) and bool(((np.asarray(g, float) @ x).max() > np.cos(np.radians(3))) if ang else np.abs(np.asarray(g, float) - x).max(1).min() <= tol))
            return judge(v, f", absent on {miss}" if miss else "", total) if v else ("unresolved", "no corner to compare")
        has = lambda k: any(f.get(k) is not None for f, _ in a["F"][:: max(1, len(a["F"]) // 5000)])
        if has("nrm"): out["normals"] = ("unresolved", "subdivision surface") if subdiv else attr("nrm", 0, True)
        if has("uv0"): out["texture coordinates"] = attr("uv0", 2e-3)
        if has("tuv"): out["texture placement"] = attr("tuv", 2e-3)
        if has("col"): out["vertex colours"] = attr("col", .01)
        out.update({"material " + NAMES.get(k, k): w for k, w in materials(a, ix, hit).items()})
        if "material alpha" in out and any((f.get("mat") or {}).get("see_preview") is not None for f, _ in b["F"][:: max(1, len(b["F"]) // 5000)]):
            v = [abs(f["mat"]["see"] - min((c["mat"]["see_preview"] for c, _ in C if c.get("mat") and num(c["mat"].get("see_preview"))), key=lambda y: abs(y - f["mat"]["see"]), default=9)) <= .01 for f, i, C, _ in hit if f.get("mat") and num(f["mat"].get("see")) and f["mat"]["see"] > .01]
            if v: out[PREVIEW] = judge(v, "", len(v))
        if len(times) > 1:
            A = [arrays(S["frames"][t]) for t in times]; same = all(len(x["P"]) == len(a["P"]) and np.abs(x["P"] - a["P"]).max(initial=0) <= 1e-4 * D for x in A)
            if not same:
                w = max((shape(x, arrays(R["frames"][t]), D) + (t,) for x, t in zip(A[1:], times[1:])), key=lambda q: q[0] != "preserved")
                B = [arrays(R["frames"][t])["P"] for t in times]; still = all(len(x) == len(B[0]) and np.abs(x - B[0]).max(initial=0) <= 1e-5 * D for x in B)
                out["motion"] = ("preserved", w[1]) if w[0] == "preserved" else ("lost" if still else "changed", ("nothing moves, " if still else "") + w[1] + f" at {w[2]} s")
            moving = {}
            for t, x in zip(times[1:], A[1:]):              # a material that changes over time: judged at each later moment, where the source differs from its start
                if len(x["F"]) != len(a["F"]): break
                y = arrays(R["frames"][t]); start = [q[0].get("mat") for q in a["F"]]
                def turned(i, k):
                    p, q = start[i], x["F"][i][0].get("mat"); return bool(p and q) and num(p.get(k)) and num(q.get(k)) and p[k] != q[k]
                if not any(turned(i, k) for i in ix for k in KEYS): continue
                nr = cKDTree(y["P"]).query_ball_point(x["P"][ix], 1e-4 * D + 1e-7) if len(y["P"]) else [[]] * len(ix)
                for k, w in materials(x, ix, [(x["F"][i][0], x["F"][i][1], [y["F"][q] for q in n], i) for i, n in zip(ix, nr) if n], KEYS, turned).items():
                    if k not in moving or moving[k][0] == "preserved": moving[k] = (w[0], f"{k} at {t} s: {w[1]}")
            if moving: out["animated material"] = min(moving.values(), key=lambda w: ("lost", "changed", "preserved", "unresolved").index(w[0]))
    for kind in ("cameras", "lights"):
        res = [placed(kind, [named(x) for x in S["frames"][t][kind]], [named(x) for x in R["frames"][t][kind]]) + (t,) for t in times if S["frames"][t][kind]]
        if not res: continue
        w = next((r for r in res if r[0] != "preserved"), res[0]); out[kind] = (w[0], w[1] + (f" at {w[2]} s" if w[2] != times[0] else ""))
    if S["props"]:
        P, left = S["prop_list"] if "prop_list" in S else list(S["props"].items()), list(R["prop_list"] if "prop_list" in R else R["props"].items()); n = 0
        for k, v in P:                                      # one to one, so two parts with the same property need it twice
            j = next((j for j, (q, w) in enumerate(left) if q == k and equal(v, w)), None)
            if j is not None: left.pop(j); n += 1
        out["custom properties"] = ("preserved" if n == len(P) else "changed" if n else "lost", f"{n} of {len(P)}")
    for k, why in dict(skip).items():
        for q in [q for q in out if q.startswith(k)]: out[q] = ("unresolved", why)
    return out


def best(truths, R, times, **kw):
    """A Blender file has two readings, as shown in the viewport and as rendered. The export is judged by the one it follows more closely."""
    return min((compare(S, R, times, **kw) for S in truths), key=lambda c: (c.get("shape", ("",))[0] in ("changed", "lost"), sum(v[0] in ("changed", "lost") for v in c.values())))      # the shape first: a reading whose parts lie elsewhere leaves little to judge, and would win by silence


def control(S, times, **kw):
    """The source compared with itself must come out preserved. An aspect that does not is one this method cannot judge in this file."""
    return {k: "this file differs from itself under this comparison" for k, v in compare(S, S, times, **kw).items() if v[0] in ("changed", "lost")}
