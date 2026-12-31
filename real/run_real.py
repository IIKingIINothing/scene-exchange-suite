"""python run_real.py LIST.csv OUT --blender PATH --adobe PREFIX [--only substr]. LIST has id, group, kind (gltf, usd, blend), path, licence. Writes real_facts.csv."""
import argparse, concurrent.futures as cf, csv, json, os, pickle, re, subprocess, sys, time
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.dirname(H)]
import compare, read_gltf, read_usd, run
LIMIT = 150000


def usd_info(p):
    from pxr import Usd, UsdGeom, UsdSkel
    s = Usd.Stage.Open(p); n = 0; sub = False; other = set(); inst = 0
    for q in Usd.PrimRange(s.GetPseudoRoot(), Usd.TraverseInstanceProxies()):
        if q.IsA(UsdGeom.Mesh): n += len(UsdGeom.Mesh(q).GetFaceVertexCountsAttr().Get() or UsdGeom.Mesh(q).GetFaceVertexCountsAttr().Get(Usd.TimeCode.EarliestTime()) or []); sub |= UsdGeom.Mesh(q).GetSubdivisionSchemeAttr().Get() != "none"
        elif q.IsA(UsdGeom.PointInstancer): inst += 1
        elif q.IsA(UsdGeom.Gprim) and not q.IsA(UsdGeom.Cube): other.add(q.GetTypeName())
    k = s.GetTimeCodesPerSecond() or 24; a, b = s.GetStartTimeCode() / k, s.GetEndTimeCode() / k
    return dict(faces=n, subdiv=sub, other=sorted(other), t=(a, b) if b > a else None, skip=dict(normals="skinned mesh, and each application bends normals its own way") if any(q.IsA(UsdSkel.Root) for q in s.Traverse()) else {})


def gltf_info(p):
    g = read_gltf.G(p); j = g.j; use = {}
    for n in j.get("nodes", []):
        if "mesh" in n: use[n["mesh"]] = use.get(n["mesh"], 0) + 1
    faces = sum(k * (j["accessors"][q["indices"] if "indices" in q else q["attributes"]["POSITION"]]["count"] // 3) for m, k in use.items() for q in j["meshes"][m]["primitives"] if q.get("mode", 4) in (4, 5, 6))
    req = set(j.get("extensionsRequired", [])) & {"KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression"}
    an = j.get("animations", []); end = max([float(g.acc(s["input"]).max()) for a in an for s in a["samplers"]] or [0]); skip = {}; other = sorted({q.get("mode", 4) for m in j.get("meshes", []) for q in m["primitives"]} - {4, 5, 6})
    if any("KHR_materials_pbrSpecularGlossiness" in m.get("extensions", {}) for m in j.get("materials", [])): skip["material"] = "specular glossiness material"
    if j.get("skins"): skip["normals"] = "skinned mesh, and each application bends normals its own way"
    def target(c): t = c["target"]; return t.get("extensions", {}).get("KHR_animation_pointer", {}).get("pointer") or (t.get("node"), t["path"])
    if any(len({target(c) for c in q["channels"]}) < len(q["channels"]) for q in an): req.add("invalid: one clip drives the same property twice")
    if len(an) > 1: skip.update(motion="more than one animation", shape="more than one animation", normals="more than one animation")
    return dict(faces=faces, subdiv=False, other=[f"mode {m}" for m in other], t=(0, end) if end else None, skip=skip, unreadable=sorted(req))


def readf(reader, path, times, err=""):
    try: return reader.read(path, times) if not err and os.path.exists(path) else dict(error=err or "no file")
    except Exception as z: return dict(error=f"reader: {type(z).__name__}: {z}")


def brief(log):
    """Every different message, once. Messages that differ only in the part they name are one message."""
    seen = {}
    for l in run.signals(log): seen.setdefault(re.sub(r"[<\"'/][^ ]*", "", l), l)
    return " | ".join(l[:300] for l in seen.values())


def refused(err): return {"file": ("refused", "the application stopped: " + err.strip().splitlines()[-1][-250:])}       # a stop is not a conversion with a loss, so it is counted on its own


def one(x, out, exe, prefix):
    rows = []; base = dict(id=x["id"], group=x["group"], kind=x["kind"], licence=x["licence"]); d = os.path.join(out, x["group"], x["kind"], x["id"]); os.makedirs(d, exist_ok=True); t0 = time.time()
    def add(route, res, log="", err=""):
        for k, (s, w) in res.items(): rows.append(dict(base, route=route, aspect=k, status=s, detail=w, signals=brief(log), error=(err or "")[-200:]))
    def blender(*a): return subprocess.run([exe, "-b", "--factory-startup", "--disable-autoexec", "-P", os.path.join(H, "real_worker.py"), "--", *a], capture_output=True, text=True, timeout=400)
    try:
        if x["kind"] == "blend":
            q = blender("export", x["path"], d, "s"); pk = os.path.join(d, "s.pkl")
            if not os.path.exists(pk): add("all", {"file": ("skipped", "Blender stopped: " + (q.stdout + q.stderr)[-150:])}); return rows
            r = pickle.load(open(pk, "rb")); os.remove(pk); t = r["time"]; n = sum(len(o["faces"]) for o in r["native"].get("frames", {t: dict(objects=[])})[t]["objects"]); truths = [dict(q, props={}) for q in (r["native"], r["rendered"]) if "frames" in q]
            if not truths: add("all", {"file": ("skipped", "our reader failed: " + r["native"].get("error", "")[-150:])}); return rows
            if not n or n > LIMIT: add("all", {"file": ("skipped", f"{n} faces")}); return rows
            bad = {k: w for q in truths for k, w in compare.control(q, [t]).items()}
            if "ARMATURE" in r["modifiers"]: bad["normals"] = "skinned mesh, and each application bends normals its own way"
            for k, e in r["runs"].items():
                fmt = k.split(".")[0]
                try: R = (read_gltf if fmt == "gltf" else read_usd).read(e["file"], [t]) if e["file"] else dict(error=e["error"] or "no file")
                except Exception as z: R = dict(error=f"reader: {type(z).__name__}: {z}")
                add(f"Blender to {k}", compare.best(truths, R, [t], skip=bad), e["log"], e["error"])
                add("info", {f"faults of {k} against the viewport and the render": ("info", " ".join(str(sum(v[0] in ("changed", "lost") for v in compare.compare(q, R, [t], skip=bad).values())) for q in truths))})
            add("info", {"not judged after the self check": ("info", " ".join(bad))}); add("info", {"viewport and render agree": ("info", str(len(truths) == 2 and not any(v[0] in ("changed", "lost") for v in compare.compare(truths[0], truths[1], [t]).values()))), "mapping nodes": ("info", str(r["mapping_nodes"])), "modifiers": ("info", " ".join(r["modifiers"])), "faces": ("info", str(n))}); return rows
        I = (gltf_info if x["kind"] == "gltf" else usd_info)(x["path"])
        add("info", {"faces": ("info", str(I["faces"])), "other shapes": ("info", " ".join(I["other"]))})
        if I.get("unreadable") or not I["faces"] or I["faces"] > LIMIT: add("all", {"file": ("skipped", ", ".join(q if ":" in q else "compressed: " + q for q in I["unreadable"]) if I.get("unreadable") else f"{I['faces']} faces")}); return rows
        T = [f"{I['t'][0] + (I['t'][1] - I['t'][0]) * f:.4f}" for f in (0, .37, .71)] if I["t"] and I["faces"] < 40000 else [f"{I['t'][0]:.4f}" if I["t"] else "0"]
        rd = read_gltf if x["kind"] == "gltf" else read_usd; S = rd.read(x["path"], T)
        if x["kind"] == "usd":
            bad = sum(1 for o in S["frames"][T[0]]["objects"] if any(f.get("mat") and f["mat"].get("base_tex") and f.get("tuv") is None for f in o["faces"][:1])); add("info", {"parts whose picture asks for a missing UV map": ("info", str(bad))})
        if x["kind"] == "gltf" and len(read_gltf.G(x["path"]).j.get("animations", [])) > 1:       # several clips: whatever they move has no one right value
            g = read_gltf.G(x["path"]); rest = read_gltf.frame(g, 0.0, []); I["skip"].update({k: "more than one animation" for k in ("cameras", "lights") if any(json.dumps(S["frames"][t][k]) != json.dumps(rest[k]) for t in T)}); I["skip"]["animated"] = "more than one animation"
        bad = compare.control(S, T, subdiv=I["subdiv"]); I["skip"].update(bad); add("info", {"not judged after the self check": ("info", " ".join(bad))})
        pk = os.path.join(d, "b.pkl"); bk = os.path.join(d, "b_back" + (".glb" if x["kind"] == "gltf" else ".usdc")); q = blender("import", x["path"], pk, ",".join(T), bk)
        r = pickle.load(open(pk, "rb")) if os.path.exists(pk) else dict(back=dict(error="Blender stopped: " + (q.stdout + q.stderr)[-150:]), log="", error="crash")
        if os.path.exists(pk): os.remove(pk)
        ours = not r["error"] and r["back"].get("error")      # our fault, never the application's
        stop = r["error"]; add("Blender import", {"file": ("unresolved", "our reader failed: " + ours[-150:])} if ours else refused(stop) if stop else compare.compare(S, r["back"], T, I["subdiv"], I["skip"]), r["log"], r["error"]); lg, er = r.get("log2", ""), r.get("error2", ""); del r
        if not stop: add("Blender and back", refused(er) if er else compare.compare(S, readf(rd, bk, T), T, I["subdiv"], I["skip"]), lg, er)
        o = os.path.join(d, "a" + (".usdc" if x["kind"] == "gltf" else ".glb")); rc, log = run.adobe(prefix, x["path"], o)
        R = readf(read_usd if x["kind"] == "gltf" else read_gltf, o, T, "" if rc == 0 else (log.strip().splitlines() or ["no message"])[-1])
        add("Adobe plugins", compare.compare(S, R, T, I["subdiv"], I["skip"]) if rc == 0 else refused(log or "no message"), log, "" if rc == 0 else log[-200:]); del R
        o2 = os.path.join(d, "a_back" + (".glb" if x["kind"] == "gltf" else ".usdc")); go = rc == 0 and os.path.exists(o); rc, log = run.adobe(prefix, o, o2) if go else (1, "no first file")
        if go: add("Adobe plugins and back", compare.compare(S, readf(rd, o2, T), T, I["subdiv"], I["skip"]) if rc == 0 else refused(log or "no message"), log, "" if rc == 0 else log[-200:])
    except Exception as e: add("all", {"file": ("skipped", f"harness: {type(e).__name__}: {e}"[:200])})
    rows.append(dict(base, route="info", aspect="seconds", status="info", detail=f"{time.time() - t0:.0f}", signals="", error="")); return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("list"); ap.add_argument("out"); ap.add_argument("--blender", required=True); ap.add_argument("--adobe", required=True); ap.add_argument("--only", default=""); a = ap.parse_args()
    L = [x for x in csv.DictReader(open(a.list)) if a.only in x["group"] + "/" + x["kind"] + "/" + x["id"]]; os.makedirs(a.out, exist_ok=True); rows = []
    L.sort(key=lambda x: -os.path.getsize(x["path"]))
    with cf.ProcessPoolExecutor(os.cpu_count()) as ex:
        for fu in cf.as_completed([ex.submit(one, x, a.out, a.blender, a.adobe) for x in L]): rows += fu.result()
    rows.sort(key=lambda r: (r["group"], r["kind"], r["id"], r["route"], r["aspect"]))
    with open(os.path.join(a.out, "real_facts.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
    print(len(L), "files,", len(rows), "rows")
