"""python run.py OUT [--blender PATH] [--adobe PREFIX] [--converter SPEC] [--only substr]. Runs every case and writes facts.csv.
SPEC names any other converter that runs from a command line: NAME:FROM:EXT=COMMAND, where FROM is gltf or usd, EXT is the ending of
the file it writes, and COMMAND holds {in} and {out}. Example: --converter "mytool:usd:glb=mytool {in} -o {out}". Each option may be repeated."""
import argparse, collections, concurrent.futures as cf, csv, json, os, re, shlex, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cases_export as C, common, read_gltf, read_usd
HERE = os.path.dirname(os.path.abspath(__file__))
ADOBE = "Adobe plugins 2026.12 (58ef483)"
NOISE = re.compile(r"warn|error|not supported|unsupported|skip|could not|cannot|unable|fail|ignored|lossy|missing", re.I)


EVERY_LINE = False                       # --every-line: store all the console says, to check that no loss is mentioned in other words


def signals(log):
    return [l.strip() for l in (log or "").splitlines() if (l.strip() if EVERY_LINE else NOISE.search(l))]


def blender(exe, args):
    p = subprocess.run([exe, "-b", "--factory-startup", "--python-exit-code", "9", "-P", os.path.join(HERE, "worker.py"), "--", *args], capture_output=True, text=True, timeout=300)
    return p.returncode, (p.stdout + p.stderr)[-3000:]


def ref_cases():
    import refs
    return refs.REFS


def read_file(path, times, clips):
    try: return (read_gltf if path.endswith((".glb", ".gltf")) else read_usd).read(path, times, clips)
    except Exception as e: return dict(error=f"{type(e).__name__}: {e}")


Converter = collections.namedtuple("Converter", "name reads ext run")      # run(input path, output path) returns the exit code and the console text


def command(spec):
    """--converter SPEC to a Converter."""
    m = re.fullmatch(r"([^:=]+):(gltf|usd):(\w+)=(.+)", spec, re.S)
    if not m or "{in}" not in m[4] or "{out}" not in m[4]: raise SystemExit(f"--converter needs NAME:FROM:EXT=COMMAND with {{in}} and {{out}}, got {spec!r}")
    if m[1].split()[0] in ("Adobe", "Blender"): raise SystemExit("--converter: that name is taken")
    def go(path, out):
        try: p = subprocess.run([w.replace("{in}", path).replace("{out}", out) for w in shlex.split(m[4])], capture_output=True, text=True, timeout=120); return p.returncode, p.stdout + p.stderr
        except (OSError, subprocess.TimeoutExpired) as e: return 1, f"error: {e}"
    return Converter(m[1], m[2], m[3], go)


def adobe(prefix, path, out):
    """Second application: Adobe's USD-Fileformat-plugins, glTF to USD and USD to glTF. PREFIX holds usd/ (OpenUSD with Python) and plugins/ (the built plugins)."""
    u, p = os.path.join(prefix, "usd"), os.path.join(prefix, "plugins"); os.makedirs(os.path.dirname(out), exist_ok=True)
    env = dict(os.environ, PXR_PLUGINPATH_NAME=os.path.join(p, "plugin/usd"), LD_LIBRARY_PATH=os.path.join(u, "lib") + ":" + os.path.join(p, "lib")); env.pop("PYTHONPATH", None)
    r = subprocess.run([os.path.join(u, "bin/python"), os.path.join(HERE, "convert_adobe.py"), path, out], capture_output=True, text=True, timeout=120, env=env)
    log = re.sub(r"extensions:\s*\n\s*", "extensions: ", r.stdout + r.stderr)          # keep the named extension on the warning's line
    log = re.sub(r"at line \d+ of \S*/(\w+\.cpp)", r"in \1", log)
    return r.returncode, "\n".join(l for l in log.splitlines() if EVERY_LINE or not re.search("deprecated|No texture coordinates", l, re.I))   # said for nearly every file


def validate(paths):
    """Khronos validator for glTF, OpenUSD's own compliance checker for USD. {path: (errors, warnings)}"""
    res = {}; node = os.environ.get("GLTF_VALIDATOR_DIR"); g = [p for p in paths if p.endswith((".glb", ".gltf"))]
    if node and g:
        js = "const v=require(process.argv[1]+'/node_modules/gltf-validator'),fs=require('fs'),pa=require('path');(async()=>{const o={};for(const p of JSON.parse(fs.readFileSync(0))){try{const r=await v.validateBytes(new Uint8Array(fs.readFileSync(p)),{externalResourceFunction:u=>Promise.resolve(new Uint8Array(fs.readFileSync(pa.join(pa.dirname(p),decodeURIComponent(u)))))});o[p]=[r.issues.numErrors,r.issues.numWarnings]}catch(e){o[p]=[-1,-1]}}console.log(JSON.stringify(o))})()"
        res.update(json.loads(subprocess.run(["node", "-e", js, node], input=json.dumps(g), capture_output=True, text=True).stdout))
    from pxr import Usd, UsdValidation as V
    ctx = V.ValidationContext(V.ValidationRegistry().GetOrLoadAllValidators())
    for p in paths:
        if p.endswith((".usdc", ".usda")):
            e = [x for x in ctx.Validate(Usd.Stage.Open(p)) if not x.HasNoError()]
            res[p] = (sum(x.GetType() == V.ValidationErrorType.Error for x in e), sum(x.GetType() != V.ValidationErrorType.Error for x in e), "; ".join(sorted({x.GetName() for x in e})))
    return res


def main(argv=None):
    global EVERY_LINE
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--blender", action="append", default=[]); ap.add_argument("--only", default=""); ap.add_argument("--converter", action="append", default=[], help="NAME:FROM:EXT=COMMAND with {in} and {out}"); ap.add_argument("--adobe", help="folder with usd/ and plugins/, see README"); ap.add_argument("--every-line", action="store_true"); a = ap.parse_args(argv); EVERY_LINE = a.every_line
    converters = [command(c) for c in a.converter]
    if a.adobe: converters += [Converter(ADOBE, "gltf", "usdc", lambda p, q: adobe(a.adobe, p, q)), Converter(ADOBE, "usd", "glb", lambda p, q: adobe(a.adobe, p, q))]
    rows = []; jobs = []; out = os.path.abspath(a.out); refdir = os.path.join(out, "refs"); os.makedirs(refdir, exist_ok=True)
    R = {k: r for k, r in ref_cases().items() if a.only in k}; E = {k: c for k, c in C.CASES.items() if a.only in k}
    for k, r in R.items(): r["path"] = r["write"](refdir)
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for exe in a.blender:
            v = re.search(r"blender-([\d.]+)", exe); v = v.group(1) if v else os.path.basename(exe); d = os.path.join(out, v); os.makedirs(d, exist_ok=True)
            for k in E: jobs.append((v, "export", k, d, ex.submit(blender, exe, ["export", k, d])))
            for k, r in R.items(): jobs.append((v, "import", k, d, ex.submit(blender, exe, ["import", r["path"], d, ",".join(r["times"])])))
        conv = []
        for c in converters:
            for k, r in R.items():
                if r["fmt"] == c.reads:
                    q = os.path.join(out, re.sub(r"\W+", "_", c.name.split()[0]).lower(), k, f"{k}.{c.ext}"); os.makedirs(os.path.dirname(q), exist_ok=True)
                    if os.path.exists(q): os.remove(q)          # a file left by an earlier run is no result of this one
                    conv.append((c.name, k, q, ex.submit(c.run, r["path"], q)))
    for app, k, q, fu in conv:
        rc, log = fu.result(); r = R[k]; ctrl = read_file(r["path"], r["times"], ()); last = (log.strip().splitlines() or ["no message"])[-1]; made = os.path.exists(q)
        q = read_file(q, r["times"], ()) if rc == 0 and made else dict(error=last)
        for i, f in enumerate(r["facts"]):
            c, b = common.check(ctrl, f), common.check(q, f)
            rows.append(dict(version=app, route="reference to " + app.split()[0], format=r["fmt"], profile="default", case=k, topic=r["topic"], fact=i, what=f["kind"] + ":" + str(f.get("key") or f.get("obj") or ""),
                             control=c[0], file="", file_detail=c[1], back=b[0], back_detail=b[1], signals=" | ".join(signals(log))[:4000 if not EVERY_LINE else 100000] if rc == 0 else "", error="" if rc == 0 and made else last[:200], note=r["note"]))
    paths = [r["path"] for r in R.values()] + [q for _, _, q, _ in conv if os.path.exists(q)]
    for v, mode, k, d, fu in jobs:
        rc, log = fu.result()
        if mode == "import":
            r = R[k]; ctrl = read_file(r["path"], r["times"], ()); js = os.path.join(d, os.path.basename(r["path"]) + ".json")
            back = json.load(open(js)) if os.path.exists(js) else dict(back=dict(error="worker crashed: " + log[-400:]), log=log, error="crash")
            for i, f in enumerate(r["facts"]):
                c = common.check(ctrl, f); b = common.check(back["back"], f)
                rows.append(dict(version=v, route="reference to Blender", format=r["fmt"], profile="default", case=k, topic=r["topic"], fact=i, what=f["kind"] + ":" + str(f.get("key") or f.get("obj") or ""),
                                 control=c[0], file="", file_detail=c[1], back=b[0], back_detail=b[1], signals=" | ".join(signals(back.get("log")))[:4000 if not EVERY_LINE else 100000], error=(back.get("error") or "")[:200], note=r["note"]))
            continue
        c = C.CASES[k]; js = os.path.join(d, k + ".json")
        if not os.path.exists(js): print("CRASH", v, k, log[-1500:]); continue
        res = json.load(open(js))
        paths += [r["file"] for r in res["runs"].values() if r["file"]]
        for rk, r in res["runs"].items():
            fmt, prof = rk.split("."); D = read_file(r["file"], c["times"], c["clips"]) if r["file"] else dict(error=r["error"] or "no file")
            for i, f in enumerate(c["facts"]):
                n = common.check(res["native"], f); q = ("unresolved", "unit differs by format") if f.get("native_only") else common.check(D, f)
                b = ("unresolved", "clips are not read back") if f.get("clip") else common.check(r.get("back"), f)
                rows.append(dict(version=v, route="Blender to file", format=fmt, profile=prof, case=k, topic=c["topic"], fact=i, what=f["kind"] + ":" + str(f.get("key") or f.get("obj") or "") + (f"@{f['clip']}" if f.get("clip") else ""),
                                 control=n[0], file=q[0], file_detail=q[1], back=b[0], back_detail=b[1], signals=" | ".join(signals(r["log"]))[:4000 if not EVERY_LINE else 100000], error=(r["error"] or "")[:200], note=c["note"]))
    with open(os.path.join(out, "facts.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
    val = validate(paths)
    with open(os.path.join(out, "validators.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["file", "errors", "warnings", "names"]); w.writerows([os.path.relpath(p, out), *n] for p, n in sorted(val.items()))
    print(len(rows), "facts,", len(val), "files validated")


if __name__ == "__main__": main()
