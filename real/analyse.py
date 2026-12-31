"""python analyse.py real_facts.csv OUTDIR. Counts, for each group, file kind and route, in how many files each aspect was kept, changed or lost."""
import csv, math, os, re, sys, collections as C
# A message counts for a loss only if it is about that kind of content. "Said something" is a lower bar, and is counted as well.
GEO = r"blend weight|node_visibility|gpu_instancing|unsupported mode|animation_pointer|subdivision|script error|'animations'"
ABOUT = {"animated material": r"animation_pointer", "shape": GEO, "motion": GEO, "normals": GEO, "lights": r"node_visibility|script error", "cameras": r"node_visibility|script error"}
MATERIAL = r"layerReadMaterial|Expected shader|KHR_materials_unlit|animation_pointer"


def named(r): return bool(re.search(MATERIAL if r["aspect"].startswith(("material", "texture", "vertex")) else ABOUT.get(r["aspect"], r"(?!)"), r["signals"] + r["error"]))


def wilson(k, n, z=1.959964):
    if not n: return (float("nan"),) * 2
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0, c - h), min(1, c + h)


def table(rows):
    BAD = ("changed", "lost"); seen = C.defaultdict(dict); sig = C.defaultdict(str); about = {}
    for r in rows:
        if r["route"] in ("info", "all") or r["aspect"].startswith("preview surface"): continue      # reported on its own
        k = (r["group"], r["kind"], r["route"], r["id"]); seen[k][r["aspect"]] = r["status"]; sig[k] += r["signals"] + r["error"]; about[k + (r["aspect"],)] = named(r)
    out = []
    for g in sorted({k[:3] for k in seen}):
        F = {k: v for k, v in seen.items() if k[:3] == g}; aspects = sorted({a for v in F.values() for a in v})
        for a in ["ANY"] + aspects:
            n = bad = silent = unnamed = 0
            for k, v in F.items():
                st = [s for x, s in v.items() if (a == "ANY" or x == a) and s in ("preserved",) + BAD]
                if not st: continue
                n += 1; b = any(s in BAD for s in st); bad += b; silent += b and not sig[k].strip(); unnamed += any(s in BAD and not about[k + (x,)] for x, s in v.items() if a == "ANY" or x == a)
            if n: lo, hi = wilson(bad, n); out.append(dict(group=g[0], kind=g[1], route=g[2], aspect=a, files=n, affected=bad, share=round(bad / n, 3), low95=round(lo, 3), high95=round(hi, 3), affected_no_message=silent, affected_loss_not_named=unnamed))
    return out


def trips(rows):
    """Return trips: for each value judged at both points, is the middle right, and is the end right?"""
    M = {(r["id"], r["kind"], r["route"], r["aspect"]): r for r in rows}; out = []
    for mid, end in (("Adobe plugins", "Adobe plugins and back"), ("Blender import", "Blender and back")):
        for (i, k, route, a), r in M.items():
            e = M.get((i, k, end, a))
            if route == mid and not a.startswith("preview surface") and e and {r["status"], e["status"]} <= {"preserved", "changed", "lost"}: out.append(dict(id=i, kind=k, group=r["group"], application=mid.split()[0], aspect=a, middle="right" if r["status"] == "preserved" else "wrong", end="right" if e["status"] == "preserved" else "wrong", middle_detail=r["detail"], end_detail=e["detail"]))
    return out


if __name__ == "__main__":
    rows = list(csv.DictReader(open(sys.argv[1]))); T = table(rows); os.makedirs(sys.argv[2], exist_ok=True)
    with open(os.path.join(sys.argv[2], "real_rates.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, T[0].keys()); w.writeheader(); w.writerows(T)
    for t in T:
        if t["affected"] or t["aspect"] == "ANY": print(f"{t['group']:24} {t['kind']:5} {t['route']:24} {t['aspect']:18} {t['affected']:3}/{t['files']:<3} no message {t['affected_no_message']}, loss not named {t['affected_loss_not_named']}")
    for r in rows:
        if r["status"] == "refused": print("stopped:", r["group"], r["kind"], r["id"], r["route"], r["detail"][:140])
    sk = C.Counter((r["group"], r["kind"], r["detail"][:60]) for r in rows if r["route"] == "all")
    for k, n in sorted(sk.items()): print("skipped", n, *k)
    J = trips(rows)
    with open(os.path.join(sys.argv[2], "real_trips.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, J[0].keys()); w.writeheader(); w.writerows(J)
    for k, n in sorted(C.Counter((x["application"], x["kind"], "middle " + x["middle"], "end " + x["end"]) for x in J).items()): print(n, *k)
    st = {(r["id"], r["kind"], r["route"], r["aspect"]): r["status"] for r in rows}
    print("losses in the Adobe plugins, and what Blender's importer made of the same value:", C.Counter(st.get((i, k, "Blender import", a), "not judged") for (i, k, ro, a), v in st.items() if ro == "Adobe plugins" and v in ("changed", "lost")))
    print("losses in Blender's importer, and the plugins on the same value:", C.Counter(st.get((i, k, "Adobe plugins", a), "not judged") for (i, k, ro, a), v in st.items() if ro == "Blender import" and v in ("changed", "lost")))
