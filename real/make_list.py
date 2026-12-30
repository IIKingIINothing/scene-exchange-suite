"""python make_list.py POLYHAVEN_DIR KHRONOS_CLONE USDWG_CLONE OUT.csv. Lists every scene used, with its licence. Only CC0, CC BY, CC BY-SA and Apache 2.0 are let in."""
import csv, glob, json, os, sys
PH, KH, UW, OUT = sys.argv[1:5]; rows = []; left = []
OBJ = set("AnimatedCube Avocado AntiqueCamera BarramundiFish BoomBox Corset CesiumMan CesiumMilkTruck Fox FlightHelmet Lantern SciFiHelmet Suzanne ToyCar WaterBottle ChairDamaskPurplegold GlamVelvetSofa SheenChair SheenWoodLeatherSofa RiggedFigure MandarinOrange TrafficCone LightsPunctualLamp".split()) - {"AnimatedCube"}
for x in csv.DictReader(open(os.path.join(PH, "polyhaven.csv"))):
    for k, e in (("blend", "blend"), ("gltf", "gltf"), ("usd", "usdc")): rows.append(dict(id=x["id"], group="Poly Haven", kind=k, path=glob.glob(os.path.join(PH, x["id"], k, "*." + e))[0], licence=x["licence"], credit=x["authors"], source=x["source"]))
for m in sorted(glob.glob(os.path.join(KH, "Models/*/metadata.json"))):
    j = json.load(open(m)); n = os.path.basename(os.path.dirname(m)); lic = sorted({q.get("spdx") or q["license"] for q in j["legal"]}); core = [q for q in lic if "LegalMark" not in q]
    f = glob.glob(os.path.join(glob.escape(os.path.dirname(m)), "glTF/*.gltf"))
    if not all(q in ("CC0-1.0", "CC-BY-4.0") for q in core) or not f: left.append((n, ";".join(lic))); continue
    rows.append(dict(id=n.replace(" ", "_"), group="Khronos objects" if {"showcase", "video"} & set(j["tags"]) or n in OBJ else "Khronos feature tests", kind="gltf", path=f[0], licence=" and ".join(core), credit="; ".join(sorted({q.get("artist") or q.get("owner") or "" for q in j["legal"]})), source="https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/" + n.replace(" ", "%20")))
V = "full_assets/Vehicles/USD_Mini_Car_Kit/assets/vehicles/"
for n, p, lic, c in [("CarbonFrameBike", "full_assets/CarbonFrameBike/CarbonFrameBike.usdz", "CC-BY-SA-4.0", "Robert Schweier; prefrontal cortex"), ("ElephantWithMonochord", "full_assets/ElephantWithMonochord/SoC-ElephantWithMonochord.usdc", "CC-BY-SA-4.0", "A.MUSE"),
                     ("OpenChessSet", "full_assets/OpenChessSet/chess_set.usda", "CC-BY-4.0", "Academy Software Foundation"), ("StandardShaderBall", "full_assets/StandardShaderBall/standard_shader_ball_scene.usda", "CC-BY-4.0", "see source"),
                     ("SpinningPyramids", "full_assets/SubdivisionSurfaces/Creases_SpinningPyramids.usda", "Apache-2.0", "USD Working Group"), ("Teapot", "full_assets/Teapot/Teapot.usd", "CC0-1.0", "see source"), ("UsdCookie", "full_assets/UsdCookie/UsdCookie.usdz", "Apache-2.0", "USD Working Group"),
                     *[(f"MiniCar_{q}", V + f"{q}/asset/{q}FullAsset.usda", "CC0-1.0", "see source") for q in "4wd ambulance formula sedan tractor truckFlat van".split()],
                     *[(q, f"intent-vfx/scenes/{q}.usd", "Apache-2.0", "USD Working Group") for q in "simpleAssetScene teapotScene teapotScene_animCycle teapotScene_camera teapotScene_layout teapotScene_layoutOverrides".split()]]:
    assert os.path.exists(os.path.join(UW, p)), p
    rows.append(dict(id=n, group="USD Working Group", kind="usd", path=os.path.join(UW, p), licence=lic, credit=c, source="https://github.com/usd-wg/assets/tree/main/" + p))
w = csv.DictWriter(open(OUT, "w", newline=""), rows[0].keys()); w.writeheader(); w.writerows(rows); print(len(rows), "files; left out for licence or missing file:", left)
