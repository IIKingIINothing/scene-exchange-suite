"""Plain maths, expected-value helpers and the comparison of a scene dump with facts.
Nothing here imports Blender or USD. Canonical space: right-handed, Z up, metres, seconds."""
import math
import numpy as np

TET = [(0, 0, 0), (1, 0, 0), (0, 2, 0), (0, 0, 3)]          # no symmetry, so any wrong axis shows
TET_FACES = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]    # outward winding


def T(x, y, z):
    m = np.eye(4); m[:3, 3] = (x, y, z); return m


def S(x, y, z):
    return np.diag([x, y, z, 1.0])


def R(axis, deg):
    a = np.array(axis, float); a /= np.linalg.norm(a); t = math.radians(deg)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    m = np.eye(4); m[:3, :3] = np.eye(3) + math.sin(t) * k + (1 - math.cos(t)) * k @ k
    return m


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def pts(m=None, base=TET):
    m = np.eye(4) if m is None else m
    return [[float(v) for v in (m @ np.array([*p, 1.0]))[:3]] for p in base]


def hausdorff(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if not len(a) or not len(b):
        return float("inf")
    d = np.linalg.norm(a[:, None] - b[None], axis=2)
    return float(max(d.min(1).max(), d.min(0).max()))


def clean(name):
    return "".join(c if c.isalnum() else "_" for c in name)


def pick(frame, obj):
    if obj is None:
        return frame["objects"]
    k = clean(obj)
    own = [o for o in frame["objects"] if clean(o["name"]).startswith(k)]
    return own or [o for o in frame["objects"] if any(clean(n).startswith(k) for n in o.get("path", []))]


def points_of(objs):
    out = {tuple(round(c, 6) for c in p) for o in objs for f in o["faces"] for p in f["p"]}
    return [list(p) for p in out]


def _corner(objs, p, key):
    """Values of a corner attribute at world position p."""
    got = []
    for o in objs:
        for f in o["faces"]:
            if f.get(key) is None:
                continue
            for q, v in zip(f["p"], f[key]):
                if max(abs(a - b) for a, b in zip(p, q)) < 1e-3:
                    got.append(v)
    return got


def _num(got, exp, tol):
    if got is None:
        return "lost", "absent"
    if isinstance(got, str) and got.startswith("unresolved"):
        return "unresolved", got
    if isinstance(exp, (bool, str)) or exp is None:
        return ("preserved" if got == exp else "changed"), f"{got!r}, expected {exp!r}"
    if isinstance(got, str):
        return "changed", f"{got!r}, expected {exp!r}"
    a, b = np.atleast_1d(np.asarray(got, float)), np.atleast_1d(np.asarray(exp, float))
    if a.shape != b.shape:
        return "changed", f"{got}, expected {exp}"
    e = float(np.abs(a - b).max())
    return ("preserved" if e <= tol else "changed"), f"{np.round(a, 5).tolist()}, expected {np.round(b, 5).tolist()}"


def check(dump, fact):
    """Return (status, detail). status: preserved, changed, lost, unresolved."""
    kind, tol = fact["kind"], fact.get("tol", 1e-3)
    obj, exp = fact.get("obj"), fact.get("expected")
    if dump is None or "error" in dump:
        return "lost", "no scene: " + str((dump or {}).get("error"))[:200]
    clip = fact.get("clip")
    frames = dump["clips"].get(clip) if clip else dump["frames"]
    if frames is None:
        return "lost", f"no clip {clip!r}; clips are {sorted(dump['clips'])}"
    if kind == "motion":            # expected: {time: points}
        seen, worst, wt = [], 0.0, None
        for t, e in exp.items():
            p = points_of(pick(frames[t], obj)); seen.append(p)
            if not p:
                return "lost", "object absent"
            d = hausdorff(p, e)
            if d > worst:
                worst, wt = d, t
        if worst <= tol:
            return "preserved", f"max error {worst:.2g} m"
        still = all(hausdorff(seen[0], s) <= tol for s in seen)
        moves = any(hausdorff(exp[t], next(iter(exp.values()))) > tol for t in exp)
        return ("lost" if still and moves else "changed"), f"max error {worst:.4g} m at {wt} s" + (", object does not move" if still and moves else "")
    f0 = frames[fact.get("t") or next(iter(frames))]
    if kind == "points":
        p = points_of(pick(f0, obj))
        if not p:
            return "lost", "object absent"
        d = hausdorff(p, exp)
        return ("preserved" if d <= tol else "changed"), f"max error {d:.4g} m, {len(p)} points of {len(exp)}"
    if kind == "visible":           # expected: {time: bool}
        got = {t: any(o["visible"] for o in pick(frames[t], obj)) for t in exp}
        if got == exp:
            return "preserved", str(got)
        return ("lost" if len(set(got.values())) == 1 and len(set(exp.values())) > 1 else "changed"), f"{got}, expected {exp}"
    if kind == "corner":            # expected: [[point, value], ...] for attribute fact["key"]
        objs = pick(f0, obj)
        if not objs:
            return "lost", "object absent"
        if not any(f.get(fact["key"]) is not None for o in objs for f in o["faces"]):
            return "lost", f"{fact['key']} absent"
        worst = 0.0
        for p, v in exp:
            g = _corner(objs, p, fact["key"])
            if not g:
                return "changed", f"no corner at {p}"
            worst = max(worst, min(float(np.abs(np.array(x) - np.array(v)).max()) for x in g))
        return ("preserved" if worst <= tol else "changed"), f"max error {worst:.4g}"
    if kind == "outward":           # on a convex part, the mean stored normal of every face points away from the middle, whether the shading is smooth or flat
        objs = pick(f0, obj); P = [q for o in objs for f in o["faces"] for q in f["p"]]
        if not P: return "lost", "object absent"
        c = np.mean(np.unique(np.round(P, 6), axis=0), 0); d = [float(np.dot(np.mean(f.get("nrm") or [[0, 0, 0]], 0), np.mean(f["p"], 0) - c)) for o in objs for f in o["faces"]]
        return ("preserved" if min(d) > 0 else "changed"), f"{sum(x > 0 for x in d)} of {len(d)} faces point outward"
    if kind == "material":
        objs = pick(f0, obj)
        if not objs:
            return "lost", "object absent"
        face = objs[0]["faces"][0]
        if "at" in fact:            # the face whose centre is nearest a point
            c = [(np.linalg.norm(np.mean(f["p"], 0) - np.array(fact["at"])), f) for o in objs for f in o["faces"]]
            face = min(c, key=lambda x: x[0])[1]
        m = face.get("mat")
        return _num(None if m is None else m.get(fact["key"]), exp, tol)
    if kind == "sharing":           # number of distinct meshes behind the placements
        objs = [o for o in pick(f0, obj) if o["visible"]]
        if not objs:
            return "lost", "object absent"
        n = len({o["data"] for o in objs})
        if len(objs) == 1 and fact.get("of", 2) > 1: return "lost", "one placement is left, so nothing is shared"
        return ("preserved" if n == exp else "lost"), f"{len(objs)} placements of {n} meshes, expected {exp}"
    if kind == "placements":
        n = len([o for o in pick(f0, obj) if o["visible"]])
        return ("preserved" if n == exp else "changed"), f"{n}, expected {exp}"
    if kind == "motion_value":      # expected {time: value} for a camera, light or material key
        got = {}
        for t in exp:
            src = fact["source"]
            if src == "mat":
                o = pick(frames[t], obj); v = o and o[0]["faces"][0].get("mat") or None
            else:
                v = frames[t][src][0] if frames[t][src] else None
            got[t] = None if v is None else v.get(fact["key"])
        res = [_num(got[t], exp[t], tol) for t in exp]
        if all(r[0] == "preserved" for r in res):
            return "preserved", str(got)
        if any(r[0] == "unresolved" for r in res):
            return "unresolved", str(got)
        g = [str(np.round(v, 5)) if v is not None else "None" for v in got.values()]
        return ("lost" if len(set(g)) == 1 else "changed"), f"{dict(zip(got, g))}, expected {exp}"
    if kind in ("camera", "light"):
        L = f0[kind + "s"]
        if not L:
            return "lost", f"no {kind}"
        return _num(L[0].get(fact["key"]), exp, tol)
    if kind == "prop":
        return _num(dump["props"].get(fact["key"]), exp, tol)
    if kind == "name":
        ok = exp in dump["names"]
        return ("preserved" if ok else "changed"), f"{exp!r} in {sorted(dump['names'])[:8]}"
    raise ValueError(kind)
