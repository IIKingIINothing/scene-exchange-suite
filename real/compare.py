"""Compares two dumps of one scene when no answers are known in advance: the source file as an independent reader sees it, and the converted copy.
Every aspect is preserved, changed, lost or unresolved (the scene holds it, but this method cannot judge it). An aspect the source does not hold is left out."""
import math
import numpy as np
from scipy.spatial import cKDTree
KEYS = ("base", "alpha", "metallic", "roughness", "emission")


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


def judge(val, ok, need=.99):
    """val: list of True, False, None (not judged)."""
    v = [x for x in val if x is not None]
    if not v: return "unresolved", "cannot be judged"
    s = sum(v) / len(v); return ("preserved" if s >= need else "lost" if s <= .01 else "changed"), f"{s:.1%} of {len(v)} sampled corners agree" + ("" if s >= need else ok)


def named(x):
    """One name for a flat light, whatever each reader calls it."""
    return dict(x, type={"RectLight": "area", "DiskLight": "area"}.get(x["type"], x["type"]))


def num(x): return isinstance(x, (int, float, bool)) or (isinstance(x, (list, tuple)) and all(isinstance(q, (int, float)) for q in x))


def compare(S, R, times, subdiv=False, skip=()):
    """times: strings, seconds. skip: aspects that the source reader cannot judge, with the reason."""
    if R is None or "frames" not in R: return {"file": ("lost", (R or {}).get("error", "no file")[-200:])}
    out = {}; fs, fr = S["frames"][times[0]], R["frames"][times[0]]; a, b = arrays(fs), arrays(fr)
    if len(a["P"]):
        D = float(np.linalg.norm(np.ptp(a["P"], 0))) or 1.0; out["shape"] = shape(a, b, D)
        rng = np.random.default_rng(0); ix = rng.choice(len(a["F"]), min(1500, len(a["F"])), False)
        near = cKDTree(b["P"]).query_ball_point(a["P"][ix], 1e-4 * D + 1e-7) if len(b["P"]) else [[]] * len(ix)
        hit = [(a["F"][i][0], a["F"][i][1], [b["F"][q] for q in n]) for i, n in zip(ix, near) if n]      # a corner that moved is a shape fault, counted once
        def attr(k, tol, ang=False):
            v = []; miss = 0
            for f, i, C in hit:
                if f.get(k) is None: continue
                g = [c[k][q] for c, q in C if c.get(k) is not None]
                if k == "tuv" and not g and any(c.get("mat") and (c["mat"].get("base_tex") is None or c["mat"].get("uv_unknown")) for c, _ in C): continue      # the reader cannot follow this material
                miss += not g
                x = np.asarray(f[k][i], float)
                v.append(bool(g) and bool(((np.asarray(g, float) @ x).max() > np.cos(np.radians(3))) if ang else np.abs(np.asarray(g, float) - x).max(1).min() <= tol))
            return judge(v, f", absent on {miss}" if miss else "") if v else ("unresolved", "no corner to compare")
        has = lambda k: any(f.get(k) is not None for f, _ in a["F"][:: max(1, len(a["F"]) // 5000)])
        if has("nrm"): out["normals"] = ("unresolved", "subdivision surface") if subdiv else attr("nrm", 0, True)
        if has("uv0"): out["texture coordinates"] = attr("uv0", 2e-3)
        if has("tuv"): out["texture placement"] = attr("tuv", 2e-3)
        if has("col"): out["vertex colours"] = attr("col", .01)
        if any(f.get("mat") for f, _ in a["F"]):
            for k in KEYS + ("base_tex",):
                v = []; ex = ""
                for f, i, C in hit:
                    m = f.get("mat"); x = m.get(k) if m else None
                    if x is None or not num(x) or m.get("unlit") and k in ("metallic", "roughness", "emission"): continue      # an unlit material shows its base colour alone
                    g = [c["mat"].get(k) if c.get("mat") else "absent" for c, _ in C]; h = [q for q in g if num(q)]
                    t = any(np.abs(np.asarray(q, float) - np.asarray(x, float)).max() <= .01 * max(1, np.abs(np.asarray(x, float)).max()) for q in h)
                    if not t and any(not num(q) and q != "absent" for q in g): v.append(None); continue      # parts touch here and one of them holds a value the reader cannot work out
                    v.append(t)
                    if not t and not ex: ex = f", e.g. {np.round(np.asarray(x, float), 3).tolist()} became {np.round(np.asarray(h[0], float), 3).tolist() if h else 'no material'}"
                if v: out["material " + {"base_tex": "picture"}.get(k, k)] = judge(v, ex)
        if len(times) > 1:
            A = [arrays(S["frames"][t]) for t in times]; same = all(len(x["P"]) == len(a["P"]) and np.abs(x["P"] - a["P"]).max(initial=0) <= 1e-4 * D for x in A)
            if not same:
                w = max((shape(x, arrays(R["frames"][t]), D) + (t,) for x, t in zip(A[1:], times[1:])), key=lambda q: q[0] != "preserved")
                B = [arrays(R["frames"][t])["P"] for t in times]; still = all(len(x) == len(B[0]) and np.abs(x - B[0]).max(initial=0) <= 1e-5 * D for x in B)
                out["motion"] = ("preserved", w[1]) if w[0] == "preserved" else ("lost" if still else "changed", ("nothing moves, " if still else "") + w[1] + f" at {w[2]} s")
    for kind, ks in (("cameras", ("type", "pos", "forward", "width", "fov")), ("lights", ("type", "pos", "color", "outer"))):
        L, M = [named(x) for x in fs[kind]], [named(x) for x in fr[kind]]
        if not L: continue
        if not M: out[kind] = ("lost", f"none of {len(L)}"); continue
        bad = []; D2 = max([1e-6] + [float(np.linalg.norm(x["pos"])) for x in L])
        for x in L:
            y = min(M, key=lambda q: (q["type"] != x["type"], np.linalg.norm(np.subtract(q["pos"], x["pos"])) + np.linalg.norm(np.subtract(q.get("dir", q.get("forward")), x.get("dir", x.get("forward")))) + (np.linalg.norm(np.subtract(q["color"], x["color"])) if kind == "lights" else 0)))
            for k in ks:
                if k == "fov":          # width and height of the view both follow from the picture's shape, which these formats do not fix: one right angle is enough
                    p = [q for q in ("vfov", "hfov") if x.get(q) is not None and y.get(q) is not None]
                    if p and not any(abs(x[q] - y[q]) <= .01 * max(1, x[q]) for q in p): bad.append(f"view {x[p[0]]:.2f} became {y[p[0]]:.2f} degrees")
                    continue
                if x.get(k) is None or (x["type"] in ("directional",) and k == "pos"): continue
                if isinstance(x[k], str): ok = x[k] == y.get(k)
                else: ok = y.get(k) is not None and np.abs(np.asarray(x[k], float) - np.asarray(y[k], float)).max() <= (1e-3 * D2 + 1e-5 if k == "pos" else .01 * max(1, abs(np.max(x[k]))))
                if not ok: bad.append(f"{k} {np.round(x[k], 3).tolist() if not isinstance(x[k], str) else x[k]} became {y.get(k)}")
        if len(M) != len(L): bad.append(f"{len(M)} of {len(L)}")
        out[kind] = ("changed", "; ".join(bad)[:200]) if bad else ("preserved", str(len(L)))
    if S["props"]:
        n = sum(k in R["props"] for k in S["props"]); out["custom properties"] = ("preserved" if n == len(S["props"]) else "changed" if n else "lost", f"{n} of {len(S['props'])}")
    for k, why in dict(skip).items():
        for q in [q for q in out if q.startswith(k)]: out[q] = ("unresolved", why)
    return out


def best(truths, R, times, **kw):
    """A Blender file has two readings, as shown in the viewport and as rendered. The export is judged by the one it follows more closely."""
    return min((compare(S, R, times, **kw) for S in truths), key=lambda c: sum(v[0] in ("changed", "lost") for v in c.values()))


def control(S, times, **kw):
    """The source compared with itself must come out preserved. An aspect that does not is one this method cannot judge in this file."""
    return {k: "this file differs from itself under this comparison" for k, v in compare(S, S, times, **kw).items() if v[0] in ("changed", "lost")}
