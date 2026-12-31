"""python summarize.py OUT. Joins facts.csv with findings.csv, checks that every failure is explained, and writes summary.csv and REPORT_TABLES.md."""
import collections, csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = sys.argv[1]
facts = list(csv.DictReader(open(os.path.join(OUT, "facts.csv")))); find = {(f["case"], f["format"], f["side"]): f for f in csv.DictReader(open(os.path.join(HERE, "findings.csv")))}
bad = ("changed", "lost"); unexplained, rows = set(), []


def tally(version, name, sel, col, side):
    c = collections.Counter()
    for x in sel:
        s = x[col]
        if s == "unresolved": c["not judged"] += 1; continue
        c["facts"] += 1; c["preserved" if s == "preserved" else s] += 1
        if s in bad:
            f = find.get((x["case"], x["format"], side + ", one set")) if x["profile"] == "fixed" else None; f = f or find.get((x["case"], x["format"], side))
            if x["error"] and s == "lost": c["announced"] += 1
            elif f is None: unexplained.add((version, x["case"], x["format"], side, x["what"], x["profile"])); c["unexplained"] += 1
            else: c[f["class"]] += 1
    rows.append(dict(version=version, route=name, **{k: c[k] for k in ("facts", "preserved", "changed", "lost", "announced", "documented", "format or app limit", "undocumented", "unexplained", "not judged")}))


for v in sorted({x["version"] for x in facts}):
    for fmt in ("gltf", "usd"):
        a = [x for x in facts if x["version"] == v and x["format"] == fmt]
        for name, prof in (("one set of options", "fixed"), ("options chosen for each scene", "full")):
            s = [x for x in a if x["profile"] == prof and x["route"] == "Blender to file"]
            tally(v, f"Blender to {fmt}, {name}", s, "file", "export")
        tally(v, f"hand written {fmt} into Blender", [x for x in a if x["route"].startswith("reference to Blender")], "back", "import")
for v in sorted({x["version"] for x in facts if x["route"] == "reference to Adobe"}):
    rows = [r for r in rows if r["version"] != v]
    for fmt, to in (("gltf", "usd"), ("usd", "gltf")):
        tally(v, f"hand written {fmt} to {to}", [x for x in facts if x["version"] == v and x["format"] == fmt], "back", "adobe")
with open(os.path.join(OUT, "summary.csv"), "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
for r in rows: print(r)
print("default settings:", {(v, f): collections.Counter(x["file"] for x in facts if x["profile"] == "default" and x["route"] == "Blender to file" and x["version"] == v and x["format"] == f) for v in {x["version"] for x in facts} for f in ("gltf", "usd")})
# round trip only: file right, Blender's own importer wrong
rt = sorted({(x["version"], x["format"], x["case"]) for x in facts if x["profile"] == "full" and x["file"] in ("preserved", "unresolved") and x["back"] in bad}); print("importer faults seen on Blender's own files:", rt)
for v, f, c in rt:
    if (c, f, "import") not in find and (c, f, "export") not in find: unexplained.add((v, c, f, "import", "round trip", "full"))
v = list(csv.DictReader(open(os.path.join(OUT, "validators.csv")))); failing = {(x["version"], x["case"], x["format"]) for x in facts if x["profile"] == "fixed" and x["route"] == "Blender to file" and x["file"] in bad and not x["error"]}
aw = {(x["version"], x["case"]) for x in facts if x["route"] == "reference to Adobe" and x["back"] in bad}
print("Adobe wrong files:", len(aw), "with errors from a validator:", [q["file"] for q in v if q["file"].startswith("adobe/") and int(q["errors"]) and q["file"].split("/")[1] in {k for _, k in aw}])
hit = [k for k in failing for q in v if q["file"].startswith(f"{k[0]}/{k[1]}.fixed") and (q["file"].endswith("glb") == (k[2] == "gltf")) and int(q["errors"]) + int(q["warnings"]) > 0]
print("wrong files:", len(failing), "of them flagged by a validator:", len(hit), hit)
if unexplained: print("UNEXPLAINED", sorted(unexplained)); sys.exit(1)
print("every failure has an entry in findings.csv")
