"""pytest test_suite.py. Needs no Blender: checks the readers against the hand written files, and the checker against deliberate damage."""
import copy, json, pytest
import common, read_gltf, read_usd, refs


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
