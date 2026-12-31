"""python validate_public.py LIST OUT [--converted RUN_REAL_OUT]. Runs the Khronos glTF validator on every public glTF file and, with --converted, on every glTF file the applications wrote. Needs GLTF_VALIDATOR_DIR. Writes validators_public.csv."""
import argparse, collections as C, csv, json, os, subprocess
JS = """const v=require(process.argv[1]+'/node_modules/gltf-validator'),fs=require('fs'),pa=require('path');(async()=>{const o=[];for(const p of JSON.parse(fs.readFileSync(0))){try{const r=await v.validateBytes(new Uint8Array(fs.readFileSync(p)),{maxIssues:1000000,externalResourceFunction:u=>Promise.resolve(new Uint8Array(fs.readFileSync(pa.join(pa.dirname(p),decodeURIComponent(u)))))});o.push([p,r.issues.numErrors,r.issues.numWarnings,[...new Set(r.issues.messages.filter(m=>m.severity==0).map(m=>m.code))].sort().join(' '),r.validatorVersion])}catch(e){o.push([p,-1,-1,String(e).slice(0,150),''])}}console.log(JSON.stringify(o))})()"""
ap = argparse.ArgumentParser(); ap.add_argument("list"); ap.add_argument("out"); ap.add_argument("--converted"); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
L = list(csv.DictReader(open(a.list))); J = [(x, "source", x["path"]) for x in L if x["kind"] == "gltf"]
if a.converted:
    for x in L:
        d = os.path.join(a.converted, x["group"], x["kind"], x["id"])
        for n, w in (("a.glb", "Adobe plugins, USD to glTF"), ("a_back.glb", "Adobe plugins, glTF to USD to glTF"), ("b_back.glb", "Blender, glTF in and out"), ("s.default.glb", "Blender export, defaults"), ("s.full.glb", "Blender export, options on")):
            if os.path.exists(os.path.join(d, n)): J.append((x, w, os.path.join(d, n)))
r = {p: q for p, *q in json.loads(subprocess.run(["node", "--max-old-space-size=4096", "-e", JS, os.environ["GLTF_VALIDATOR_DIR"]], input=json.dumps([j[2] for j in J]), capture_output=True, text=True, check=True).stdout)}
rows = [dict(id=x["id"], group=x["group"], kind=x["kind"], file=w, errors=r[p][0], warnings=r[p][1], error_codes=r[p][2], validator=r[p][3]) for x, w, p in J]
with open(os.path.join(a.out, "validators_public.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
for k, n in sorted(C.Counter((q["file"], "no errors" if q["errors"] == 0 else "could not run" if q["errors"] < 0 else "errors") for q in rows).items()): print(n, *k)
