"""pytest test_suite.py. Needs no Blender: checks the readers against the hand written files, and the checker against deliberate damage."""
import copy, json, os, sys
import numpy as np, pytest
import common, read_gltf, read_usd, refs
H = os.path.dirname(os.path.abspath(__file__))


def read(r, d): p = r["write"](str(d)); return p, (read_gltf if r["fmt"] == "gltf" else read_usd).read(p, r["times"])


@pytest.mark.parametrize("name", refs.REFS)
def test_reader_agrees_with_hand_values(name, tmp_path):
    r = refs.REFS[name]; _, d = read(r, tmp_path)
    assert [common.check(d, f)[0] for f in r["facts"]] == ["preserved"] * len(r["facts"])


def test_moved_part_is_changed_and_missing_part_is_lost(tmp_path):
    r = refs.REFS["u_reference"]; _, d = read(r, tmp_path); f = r["facts"][0]; e = copy.deepcopy(d)
    for o in e["frames"]["0"]["objects"]:
        for q in o["faces"]: q["p"] = [[x + .01, y, z] for x, y, z in q["p"]]
    assert common.check(e, f)[0] == "changed"; e["frames"]["0"]["objects"] = []; assert common.check(e, f)[0] == "lost"


def test_frozen_motion_is_lost(tmp_path):
    p, _ = read(refs.REFS["g_step"], tmp_path); j = json.load(open(p)); del j["animations"]; json.dump(j, open(p, "w"))
    assert common.check(read_gltf.read(p, refs.REFS["g_step"]["times"]), refs.REFS["g_step"]["facts"][0])[0] == "lost"


def test_duplicate_placement_is_seen(tmp_path):
    r = refs.REFS["u_instanceable"]; _, d = read(r, tmp_path); o = d["frames"]["0"]["objects"]; o.append(copy.deepcopy(o[0])); assert common.check(d, r["facts"][2])[0] == "changed"


def test_missing_normals_are_flat_ones(tmp_path):
    _, d = read(refs.REFS["g_shared_mesh"], tmp_path)          # no normals stored: glTF 2.0 asks a viewer to use flat ones
    for f in d["frames"]["0"]["objects"][0]["faces"]:
        a, b, c = (common.np.array(p) for p in f["p"]); n = common.np.cross(b - a, c - a); assert abs(common.np.array(f["nrm"][0]) - n / common.np.linalg.norm(n)).max() < 1e-6


# the comparison used on real files, where no answers are known in advance
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "real"))
import compare


def pair(tmp_path, name): _, d = read(refs.REFS[name], tmp_path); return d, copy.deepcopy(d), list(d["frames"])


@pytest.mark.parametrize("name", refs.REFS)
def test_same_scene_has_no_loss(name, tmp_path):
    a, b, t = pair(tmp_path, name); assert not {k: v for k, v in compare.compare(a, b, t).items() if v[0] in ("changed", "lost")}


def damage(aspect, name, fn):
    return pytest.param(aspect, name, fn, id=aspect)


def each_face(d, fn):
    for fr in d["frames"].values():
        for o in fr["objects"]:
            for f in o["faces"]: fn(f)


@pytest.mark.parametrize("aspect,name,fn", [
    damage("shape", "u_reference", lambda d: each_face(d, lambda f: f.update(p=[[x + .05, y, z] for x, y, z in f["p"]]))),
    damage("shape", "u_instanceable", lambda d: d["frames"]["0"]["objects"].append(copy.deepcopy(d["frames"]["0"]["objects"][0]))),
    damage("normals", "u_faceted", lambda d: each_face(d, lambda f: f.update(nrm=[[-q for q in n] for n in f["nrm"]]))),
    damage("texture coordinates", "g_uv_normalized", lambda d: each_face(d, lambda f: f.update(uv0=[[u, 1 - v + .1] for u, v in f["uv0"]]))),
    damage("texture placement", "u_texture_transform", lambda d: each_face(d, lambda f: f.update(tuv=None))),
    damage("vertex colours", "u_display_color", lambda d: each_face(d, lambda f: f.update(col=[[0, 0, 0]] * 3))),
    damage("material roughness", "g_material_factors", lambda d: each_face(d, lambda f: f["mat"].update(roughness=.1))),
    damage("motion", "u_sixty_fps", lambda d: d["frames"].update({k: d["frames"]["0"] for k in d["frames"]})),
    damage("cameras", "g_camera_ortho", lambda d: d["frames"]["0"]["cameras"][0].update(width=60)),
    damage("lights", "g_spot", lambda d: d["frames"]["0"]["lights"].clear()),
    damage("custom properties", "g_extras", lambda d: (d["props"].clear(), d["prop_list"].clear()))])
def test_planted_damage_is_found(aspect, name, fn, tmp_path):
    a, b, t = pair(tmp_path, name); fn(b); assert {k for k, v in compare.compare(a, b, t).items() if v[0] in ("changed", "lost")} == {aspect}


def test_a_real_file_agrees_with_itself_even_where_many_corners_meet():
    sys.path.insert(0, os.path.join(H, "real")); import compare
    fan = [dict(p=[[0, 0, 0], [np.cos(a), np.sin(a), 0], [np.cos(a + .01), np.sin(a + .01), 0]], nrm=[[0, 0, 1]] * 3, uv0=[[i / 700, 0], [i / 700, 1], [i / 700, .5]], mat=None) for i, a in enumerate(np.linspace(0, 6, 700))]
    S = dict(frames={"0": dict(objects=[dict(name="fan", visible=True, faces=fan)], cameras=[], lights=[])}, props={})
    assert compare.control(S, ["0"]) == {}
    R = json.loads(json.dumps(S)); [f.update(uv0=[[9, 9]] * 3) for f in R["frames"]["0"]["objects"][0]["faces"]]
    assert compare.compare(S, R, ["0"])["texture coordinates"][0] == "lost"


def test_skinned_normals_follow_the_joint(tmp_path):
    import base64, math, read_gltf
    b = lambda a: base64.b64encode(a.tobytes()).decode(); P = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], "f4"); N = np.array([[0, 0, 1]] * 3, "f4"); J = np.zeros((3, 4), "u1"); W = np.array([[1, 0, 0, 0]] * 3, "f4"); raw = [P, N, J, W]
    g = dict(asset=dict(version="2.0"), scene=0, scenes=[dict(nodes=[0, 1])], nodes=[dict(mesh=0, skin=0), dict(name="j", rotation=[math.sin(math.pi / 4), 0, 0, math.cos(math.pi / 4)])], skins=[dict(joints=[1])],
             meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, NORMAL=1, JOINTS_0=2, WEIGHTS_0=3))])],
             buffers=[dict(byteLength=x.nbytes, uri="data:application/octet-stream;base64," + b(x)) for x in raw], bufferViews=[dict(buffer=i, byteLength=x.nbytes) for i, x in enumerate(raw)],
             accessors=[dict(bufferView=i, componentType=c, count=3, type=t) for i, (c, t) in enumerate(((5126, "VEC3"), (5126, "VEC3"), (5121, "VEC4"), (5126, "VEC4")))])
    p = tmp_path / "s.gltf"; p.write_text(json.dumps(g)); f = read_gltf.read(str(p), ["0"])["frames"]["0"]["objects"][0]["faces"][0]
    q = [np.array(x) for x in f["p"]]; flat = np.cross(q[1] - q[0], q[2] - q[0]); assert np.allclose(f["nrm"][0], flat / np.linalg.norm(flat), atol=1e-6)


def test_unlit_material_is_judged_by_its_colour_alone():
    sys.path.insert(0, os.path.join(H, "real")); import compare
    m = dict(base=[1, 0, 0], alpha=1.0, metallic=0.0, roughness=1.0, emission=[0, 0, 0], base_tex=False, unlit=True); o = lambda m: dict(frames={"0": dict(objects=[dict(name="a", visible=True, faces=[dict(p=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], mat=m)])], cameras=[], lights=[])}, props={})
    r = compare.compare(o(m), o(dict(m, roughness=.9)), ["0"]); assert "material roughness" not in r and r["material base"][0] == "preserved"
    assert compare.compare(o(dict(m, unlit=False)), o(dict(m, roughness=.9)), ["0"])["material roughness"][0] == "lost"


def test_strip_and_fan_give_the_same_square(tmp_path):
    import base64, read_gltf
    P = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], "f4"); b = lambda a: "data:application/octet-stream;base64," + base64.b64encode(a.tobytes()).decode()
    for mode, order in ((5, [0, 1, 2, 3]), (6, [0, 1, 3, 2])):
        I = np.array(order, "u2"); g = dict(asset=dict(version="2.0"), scenes=[dict(nodes=[0])], scene=0, nodes=[dict(mesh=0)], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0), indices=1, mode=mode)])], buffers=[dict(byteLength=x.nbytes, uri=b(x)) for x in (P, I)],
            bufferViews=[dict(buffer=k, byteLength=x.nbytes) for k, x in enumerate((P, I))], accessors=[dict(bufferView=0, componentType=5126, count=4, type="VEC3"), dict(bufferView=1, componentType=5123, count=4, type="SCALAR")])
        p = tmp_path / f"{mode}.gltf"; p.write_text(json.dumps(g)); F = read_gltf.read(str(p), ["0"])["frames"]["0"]["objects"][0]["faces"]
        assert len(F) == 2 and all(np.ptp([f["nrm"][0][k] for f in F]) < 1e-9 for k in range(3))


def test_colour_from_the_geometry_is_no_picture(tmp_path):
    p = str(tmp_path / "a.usda"); open(p, "w").write('''#usda 1.0
def Xform "r" (prepend apiSchemas = ["MaterialBindingAPI"]) {
    rel material:binding = </r/m>
    def Mesh "t" {
        int[] faceVertexCounts = [3]
        int[] faceVertexIndices = [0, 1, 2]
        point3f[] points = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        color3f[] primvars:displayColor = [(1, 0, 0)]
    }
    def Material "m" {
        token outputs:surface.connect = </r/m/s.outputs:surface>
        def Shader "s" {
            uniform token info:id = "UsdPreviewSurface"
            color3f inputs:diffuseColor.connect = </r/m/c.outputs:result>
            token outputs:surface
        }
        def Shader "c" {
            uniform token info:id = "UsdPrimvarReader_float3"
            string inputs:varname = "displayColor"
            float3 outputs:result
        }
    }
}
''')
    m = read_usd.read(p, ["0"])["frames"]["0"]["objects"][0]["faces"][0]["mat"]; assert m["base_tex"] is False and str(m["base"]).startswith("unresolved")


def test_mesh_with_null_primitives_is_empty(tmp_path):
    p = str(tmp_path / "a.gltf"); json.dump(dict(asset=dict(version="2.0"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)], meshes=[dict(primitives=None)]), open(p, "w"))
    assert not any(o["faces"] for o in read_gltf.read(p, ["0"])["frames"]["0"]["objects"])


# ------------------------------------------------- raised by an outside review
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "real"))
import compare as RC


def scene(faces, **k): return dict(frames={"0": dict(objects=[dict(visible=True, faces=faces)], cameras=k.get("cameras", []), lights=k.get("lights", []))}, props=k.get("props", {}))
def tri(x=0, mat=None, tuv=None, n=(0, 0, 1)): return dict(p=[[x, 0, 0], [x + 1, 0, 0], [x, 1, 0]], mat=mat, tuv=tuv, nrm=[list(n)] * 3, uv0=None, col=None)
def m(**k): return dict(dict(base=[1, 1, 1], alpha=1.0, see=0.0, metallic=0.0, roughness=.5, emission=[0, 0, 0], base_tex=False), **k)
def light(x, s, d=(0, 0, -1), t="spot"): return dict(type=t, pos=[x, 0, 0], dir=list(d), color=[1, 1, 1], outer=30.0, strength=s)


def test_flipped_normals_are_caught():
    f = dict(kind="outward", obj="Part", expected=True, key="nrm"); face = lambda s: dict(p=[[0, 0, 1], [1, 0, 1], [0, 1, 1]], nrm=[[0, 0, s]] * 3)
    base = dict(p=[[0, 0, 0], [0, 1, 0], [1, 0, 0]], nrm=[[0, 0, -1]] * 3)
    assert [common.check(dict(frames={"0": dict(objects=[dict(name="Part", faces=[base, face(s)])])}, clips={}), f)[0] for s in (1, -1, 0)] == ["preserved", "changed", "changed"]


def test_verdict_needs_half_of_the_corners():
    a = scene([tri(x, m()) for x in range(0, 40, 2)]); b = scene([tri(0, m())] + [tri(x + .02, m()) for x in range(2, 40, 2)]); r = RC.compare(a, b, ["0"])
    assert r["shape"][0] == "preserved" and r["normals"][0] == "unresolved" and r["material base"][0] == "unresolved"


def test_lost_picture_is_counted_once():
    uv = [[0, 0], [1, 0], [0, 1]]; r = RC.compare(scene([tri(0, m(base_tex=True), uv), tri(5, m())]), scene([tri(0, m()), tri(5, m())]), ["0"])
    assert r["material picture"][0] == "lost" and r["texture placement"][0] == "unresolved"


def test_glass_and_opacity_are_the_same_look():
    glass = m(see=1.0, transmission=1.0); f = lambda b: RC.compare(scene([tri(0, glass)]), scene([tri(0, b)]), ["0"])["material alpha"][0]
    assert f(m(alpha=0.0, see=1.0, mixed=True)) == "preserved" and f(m(alpha=1.0, see=0.0, mixed=True)) == "lost"


def test_lights_match_one_to_one_with_direction_and_brightness():
    L = [light(0, 10), light(5, 5)]; f = lambda *y: RC.compare(scene([tri()], lights=L), scene([tri()], lights=list(y)), ["0"])["lights"][0]
    assert f(light(0, 200), light(5, 100)) == "preserved" and f(light(0, 200), light(5, 200)) == "changed" and f(light(0, 2), light(5, 1, (1, 0, 0))) == "changed" and f(light(0, 10), light(0, 10)) == "changed"


def test_property_value_counts():
    f = lambda v: RC.compare(scene([tri()], props=dict(a=7)), scene([tri()], props=dict(a=v)), ["0"])["custom properties"][0]
    assert f(7.0) == "preserved" and f(8) == "lost"


def test_colour_that_stops_changing_is_caught():
    s = lambda c1: dict(frames={t: dict(objects=[dict(visible=True, faces=[tri(0, m(base=c))])], cameras=[], lights=[]) for t, c in (("0", [1, 0, 0]), ("1", c1))}, props={})
    assert RC.compare(s([0, 1, 0]), s([1, 0, 0]), ["0", "1"])["animated material"][0] == "lost" and RC.compare(s([0, 1, 0]), s([0, 1, 0]), ["0", "1"])["animated material"][0] == "preserved"


def test_part_without_material_has_the_gltf_defaults(): assert read_gltf.material(None, None, {})["metallic"] == 1.0


# Added after the second outside review: each of these was wrong before.
def gltf_file(d, j, files=()):
    import json, struct, base64
    b = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0) + struct.pack("<6f", 0, 0, 1, 0, 0, 1)
    j = dict(dict(asset=dict(version="2.0"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, TEXCOORD_0=1), material=0)])],
             accessors=[dict(bufferView=0, componentType=5126, count=3, type="VEC3"), dict(bufferView=1, componentType=5126, count=3, type="VEC2")], bufferViews=[dict(buffer=0, byteLength=36), dict(buffer=0, byteOffset=36, byteLength=24)],
             buffers=[dict(byteLength=60, uri="data:application/octet-stream;base64," + base64.b64encode(b).decode())]), **j)
    for f in files: (d / f).write_bytes(b"x")
    p = d / "a.gltf"; p.write_text(json.dumps(j)); return str(p)


def first(p, t="0"): return (read_gltf if p.endswith(("f", "b")) else read_usd).read(p, [t])["frames"][t]["objects"][0]["faces"][0]


def test_gltf_pictures_of_every_channel_are_seen(tmp_path):
    mat = dict(pbrMetallicRoughness=dict(metallicRoughnessTexture=dict(index=0), metallicFactor=0), emissiveTexture=dict(index=0), normalTexture=dict(index=1), alphaMode="MASK")
    j = dict(materials=[mat], textures=[dict(source=0), dict(source=1)], images=[dict(uri="my%20map.png"), dict(uri="gone.png")])
    q = first(gltf_file(tmp_path, j, ["my map.png"]))["mat"]
    assert q["rough_tex"] and not q["metal_tex"] and not q["emit_tex"] and not q["normal_tex"]        # a factor of 0 switches a picture off, and a name with no file is no picture


def test_cut_out_without_a_picture_is_there_or_not(tmp_path):
    for a, want in ((.4, 0.0), (.6, 1.0)):
        assert first(gltf_file(tmp_path, dict(materials=[dict(pbrMetallicRoughness=dict(baseColorFactor=[1, 1, 1, a]), alphaMode="MASK")])))["mat"]["alpha"] == want


def test_properties_are_matched_one_to_one(tmp_path):
    p = gltf_file(tmp_path, dict(nodes=[dict(mesh=0, extras=dict(size=1))], materials=[dict(extras=dict(size=2))])); S = read_gltf.read(p, ["0"]); assert sorted(S["prop_list"]) == [("size", 1), ("size", 2)]
    R = copy.deepcopy(S); R["prop_list"].pop(); assert compare.compare(S, R, ["0"])["custom properties"] == ("changed", "1 of 2")


def usd_file(d, shaders, st="texCoord2f[] primvars:st", extra=""):
    (d / "p.png").write_bytes(b"x"); p = d / "a.usda"
    p.write_text(f'''#usda 1.0
(
 upAxis = "Z"
 metersPerUnit = 1
)
def Mesh "m" (prepend apiSchemas = ["MaterialBindingAPI"]) {{
 int[] faceVertexCounts = [4]
 int[] faceVertexIndices = [0, 1, 2, 3]
 point3f[] points = [(0,0,0), (1,0,0), (2,0,0), (0,2,0)]
 {st} = [(0,0), (1,0), (1,1), (0,1)] (interpolation = "faceVarying")
 {extra}
 rel material:binding = </M>
}}
def Material "M" {{
 token outputs:surface.connect = </M/S.outputs:surface>
 {shaders}
}}
'''); return str(p)


S_ = '''def Shader "S" {{ uniform token info:id = "UsdPreviewSurface"
 {}
 token outputs:surface
}}
'''
TEX = '''def Shader "T" { uniform token info:id = "UsdUVTexture"
 asset inputs:file = @./p.png@
 float4 inputs:scale = (1, 0.5, 1, 1)
 float2 inputs:st.connect = </M/A.outputs:result>
 float outputs:g
 float3 outputs:rgb
}
def Shader "A" { uniform token info:id = "UsdTransform2d"
 float2 inputs:scale = (2, 2)
 float2 inputs:in.connect = </M/B.outputs:result>
 float2 outputs:result
}
def Shader "B" { uniform token info:id = "UsdTransform2d"
 float2 inputs:translation = (1, 0)
 float2 inputs:in.connect = </M/P.outputs:result>
 float2 outputs:result
}
def Shader "P" { uniform token info:id = "UsdPrimvarReader_float2"
 string inputs:varname = "st"
 float2 outputs:result
}'''


def test_usd_pictures_factors_and_chained_transforms(tmp_path):
    for ty in ("texCoord2f[] primvars:st", "double2[] primvars:st"):
        f = first(usd_file(tmp_path, S_.format("color3f inputs:diffuseColor.connect = </M/T.outputs:rgb>\n float inputs:roughness.connect = </M/T.outputs:g>") + TEX, ty))
        assert f["mat"]["base_tex"] and f["mat"]["rough_tex"] and f["mat"]["roughness"] == .5 and f["mat"]["metal_tex"] is False
        assert f["tuv"][0] == [2, 0]                                                # moved by the inner transform, then doubled by the outer one
    assert abs(f["nrm"][0][2]) == 1                                                  # its first three corners lie on one line


def test_one_constant_normal_serves_the_whole_mesh(tmp_path):
    assert first(usd_file(tmp_path, S_.format(""), extra='normal3f[] normals = [(0,1,0)] (interpolation = "constant")'))["nrm"] == [[0, 1, 0]] * 4


def test_lamp_size_counts_unless_normalized(tmp_path):
    p = tmp_path / "l.usda"; p.write_text('''#usda 1.0
(
 metersPerUnit = 1
)
def RectLight "a" { float inputs:width = 2
 float inputs:height = 3
}
def RectLight "b" { float inputs:width = 2
 float inputs:height = 3
 bool inputs:normalize = true
}''')
    a, b = read_usd.read(str(p), ["0"])["frames"]["0"]["lights"]; assert abs(a["strength"] - 6 * b["strength"]) < 1e-5


def test_lost_roughness_picture_is_a_loss_and_counted_once():
    a, b = scene([tri(mat=m(rough_tex=True, roughness=1.0))]), scene([tri(mat=m(rough_tex=False, roughness=.3))]); r = compare.compare(a, b, ["0"])
    assert r["material roughness picture"][0] == "lost" and r["material roughness"][0] == "unresolved"
    c = scene([tri(mat=m(rough_tex=None, roughness="unresolved: x"))]); assert compare.compare(a, c, ["0"])["material roughness picture"][0] == "unresolved"


def test_glass_kept_in_the_richer_material_is_kept_and_reported_apart():
    a, b = scene([tri(mat=m(see=.9))]), scene([tri(mat=m(see=.9, see_preview=0.0, mixed=True))]); r = compare.compare(a, b, ["0"])
    assert r["material alpha"][0] == "preserved" and r[compare.PREVIEW][0] == "lost"
    assert compare.compare(a, scene([tri(mat=m(see=0.0, see_preview=0.0, mixed=True))]), ["0"])["material alpha"][0] == "lost"


def test_one_placement_shares_nothing():
    import common
    d = dict(clips={}, frames={"0": dict(objects=[dict(name="P", data="x", visible=True)])}); f = dict(kind="sharing", expected=1)
    assert common.check(d, f)[0] == "lost"; d["frames"]["0"]["objects"] *= 2; assert common.check(d, f)[0] == "preserved"


def test_a_number_moved_into_a_picture_is_not_judged():
    a, b = scene([tri(mat=m(rough_tex=False, roughness=.4))]), scene([tri(mat=m(rough_tex=True, roughness=1.0))])
    assert compare.compare(a, b, ["0"])["material roughness"][0] == "unresolved"
    assert compare.compare(a, scene([tri(mat=m(rough_tex=False, roughness=1.0))]), ["0"])["material roughness"][0] == "lost"
    a, b = scene([tri(mat=m(metal_tex=False, metallic=0.0))]), scene([tri(mat=m(metal_tex=True, metallic=0.0))]); assert compare.compare(a, b, ["0"])["material metallic"][0] == "preserved"


def test_opacity_kept_as_transmission_keeps_its_picture():
    a = scene([tri(mat=m(alpha_tex=True, see=0.0, mixed=True))]); w = lambda t: compare.compare(a, scene([tri(mat=m(alpha_tex=False, trans_tex=t, see=0.0))]), ["0"])["material alpha picture"][0]
    assert w(True) == "preserved" and w(False) == "lost"


# ---- another converter, and the check that findings.csv is complete and current
def test_any_command_line_converter_can_be_run(tmp_path):
    import csv, sys, run
    copy = tmp_path / "copy.py"; copy.write_text("import shutil, sys; print('warning: only a copy'); shutil.copytree(sys.argv[1].rsplit('/', 1)[0], sys.argv[2].rsplit('/', 1)[0], dirs_exist_ok=True); shutil.copy(sys.argv[1], sys.argv[2])")
    ext = os.path.splitext(run.ref_cases()["g_camera_ortho"]["write"](str(tmp_path)))[1][1:]
    run.main([str(tmp_path / "out"), "--only", "camera_ortho", "--converter", f"copy:gltf:{ext}={sys.executable} {copy} {{in}} {{out}}"])
    rows = list(csv.DictReader(open(tmp_path / "out/facts.csv"))); assert len(rows) == 3 and {r["back"] for r in rows} == {"preserved"} and {r["signals"] for r in rows} == {"warning: only a copy"}


@pytest.mark.parametrize("spec", ["tool=cp {in} {out}", "tool:obj:glb=cp {in} {out}", "tool:usd:glb=cp {in}", "Adobe:usd:glb=cp {in} {out}"])
def test_a_wrong_converter_line_is_refused(spec):
    import run
    with pytest.raises(SystemExit): run.command(spec)


@pytest.mark.parametrize("change, code", [("none", 0), ("repaired", 1), ("new fault", 1), ("new converter", 1)])
def test_findings_must_be_complete_and_current(tmp_path, change, code):
    import csv, shutil, subprocess, sys
    here = os.path.dirname(os.path.abspath(__file__)); rows = list(csv.DictReader(open(os.path.join(here, "results/facts.csv")))); shutil.copy(os.path.join(here, "results/validators.csv"), tmp_path)
    ad = [r for r in rows if r["route"] == "reference to Adobe"]
    if change == "repaired":
        for r in ad: r["back"] = "preserved" if r["case"] == "u_cube" else r["back"]
    if change == "new fault": next(r for r in ad if r["back"] == "preserved" and not any(q["case"] == r["case"] and q["back"] != "preserved" for q in ad))["back"] = "changed"
    if change == "new converter": rows += [dict(r, version="other 1.0", route="reference to other") for r in ad if r["case"] == "u_cube"]
    with open(tmp_path / "facts.csv", "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
    p = subprocess.run([sys.executable, os.path.join(here, "summarize.py"), str(tmp_path)], capture_output=True, text=True); assert p.returncode == code, p.stdout[-800:] + p.stderr
    assert change != "repaired" or "u_cube" in p.stdout.split("NO LONGER SEEN")[1]


# ------------------------------------------------- found by rendering both sides, release candidate 0.7
def test_unreadable_materials_count_against_the_half():
    lost = dict(name="grouped", base="unresolved: no Principled node")
    f = lambda k: RC.compare(scene([tri(x, m()) for x in range(0, 2 * k, 2)] + [tri(x, lost) for x in range(2 * k, 20, 2)]), scene([tri(x, m()) for x in range(0, 20, 2)]), ["0"])["material base"][0]
    assert f(6) == "preserved" and f(4) == "unresolved" and f(0) == "unresolved"


def test_known_absence_is_still_no_picture():
    r = RC.compare(scene([tri(0, m(base_tex=True)), tri(5, m()), tri(10, m()), tri(15, m())]), scene([tri(x, m(base_tex=x == 0)) for x in (0, 5, 10, 15)]), ["0"]); assert r["material picture"][0] == "preserved"


def test_light_through_leaves_is_judged():
    f = lambda q: RC.compare(scene([tri(0, m(translucent=.5))]), scene([tri(0, q)]), ["0"]).get("material light through leaves", ("none",))[0]
    assert f(m()) == "lost" and f(m(diffuse_transmission=.5)) == "preserved" and f(dict(name="x", base="unresolved: no preview surface")) == "unresolved"
    assert "material light through leaves" not in RC.compare(scene([tri(0, m())]), scene([tri(0, m(translucent=.5))]), ["0"])


def test_material_with_no_surface_is_no_material():
    from pxr import Usd, UsdGeom, UsdShade
    s = Usd.Stage.CreateInMemory(); g = UsdGeom.Mesh.Define(s, "/M"); w = UsdShade.Material.Define(s, "/W"); UsdShade.MaterialBindingAPI.Apply(g.GetPrim()).Bind(w)
    assert read_usd.material(g.GetPrim(), 0, False) is None


def test_best_reading_is_the_one_whose_shape_agrees():
    leaf = m(base_tex=True, alpha_tex=True); right, wrong, out = (scene([tri(x + d, q) for x in range(0, 40, 2)]) for d, q in ((0, leaf), (.3, leaf), (0, m(alpha_tex=False))))
    for r in ([right, wrong], [wrong, right]): b = RC.best(r, out, ["0"]); assert b["shape"][0] == "preserved" and b["material picture"][0] == b["material alpha picture"][0] == "lost"
