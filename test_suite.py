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
    damage("custom properties", "g_extras", lambda d: d["props"].clear())])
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
