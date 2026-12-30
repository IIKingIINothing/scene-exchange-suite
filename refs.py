"""Files written by hand (JSON, buffers and usda text), with expected values worked out by hand.
They test importers and converters alone, because no exporter is involved."""
import base64, json, math, os
import numpy as np
from common import T, S, R, X, Y, Z, TET, TET_FACES, pts

REFS = {}
Y2Z = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])
TM = ("0", "0.25", "0.5", "0.75", "1")


def F(kind, expected, obj=None, **k): return dict(kind=kind, expected=expected, obj=obj, **k)
def mv(fn, times=TM): return {t: pts(fn(float(t))) for t in times}
def g2z(m=np.eye(4)): return pts(Y2Z @ m)


# ------------------------------------------------------------------ glTF
class B:
    """Smallest possible glTF writer. The tetrahedron is written in glTF's own axes."""
    def __init__(s): s.b = b""; s.j = dict(asset=dict(version="2.0"), buffers=[], bufferViews=[], accessors=[], meshes=[], nodes=[], scenes=[dict(nodes=[])], scene=0)
    def view(s, a, **k):
        s.b += b"\0" * (-len(s.b) % 4); s.j["bufferViews"].append(dict(buffer=0, byteOffset=len(s.b), byteLength=a.nbytes, **k)); s.b += a.tobytes(); return len(s.j["bufferViews"]) - 1
    def acc(s, a, ty, ct=5126, **k):
        a = np.asarray(a, {5126: "<f4", 5123: "<u2", 5121: "u1", 5125: "<u4"}[ct]); d = dict(bufferView=s.view(a), componentType=ct, count=len(a), type=ty, **k)
        if ty in ("VEC3", "SCALAR") and ct == 5126: q = a.reshape(len(a), -1); d["min"], d["max"] = q.min(0).tolist(), q.max(0).tolist()
        s.j["accessors"].append(d); return len(s.j["accessors"]) - 1
    def tet(s, **attrs):
        p = dict(attributes=dict(POSITION=s.acc(TET, "VEC3"), **attrs), indices=s.acc(np.ravel(TET_FACES), "SCALAR", 5123)); s.j["meshes"].append(dict(primitives=[p])); return p
    def node(s, root=True, **k):
        s.j["nodes"].append(k); i = len(s.j["nodes"]) - 1
        if root: s.j["scenes"][0]["nodes"].append(i)
        return i
    def anim(s, times, vals, target, ty="VEC3", mode="LINEAR"):
        a = s.j.setdefault("animations", [dict(name="Clip", channels=[], samplers=[])])[0]
        a["samplers"].append(dict(input=s.acc(times, "SCALAR"), output=s.acc(vals, ty), interpolation=mode)); a["channels"].append(dict(sampler=len(a["samplers"]) - 1, target=target))
    def use(s, *e): s.j.setdefault("extensionsUsed", []).extend(e)
    def save(s, path):
        s.j["buffers"] = [dict(byteLength=len(s.b), uri="data:application/octet-stream;base64," + base64.b64encode(s.b).decode())] if s.b else []
        json.dump({k: v for k, v in s.j.items() if v != []}, open(path, "w"), indent=1); return path


def gltf(id, topic, facts, times=("0",), note=""):
    def deco(fn):
        def write(d): b = B(); fn(b); return b.save(os.path.join(d, id + ".gltf"))
        REFS[id] = dict(fmt="gltf", topic=topic, facts=facts, times=list(times), note=note, write=write); return fn
    return deco


@gltf("g_stretched_parent", "transforms", [F("points", g2z(S(1, 3, 1) @ R(Z, 30)), "Part")])
def _(b): b.tet(); c = b.node(False, name="Part", mesh=0, rotation=[0, 0, math.sin(math.radians(15)), math.cos(math.radians(15))]); b.node(name="Holder", scale=[1, 3, 1], children=[c])
@gltf("g_sparse_positions", "geometry", [F("points", [[0, 0, 0], [1, 0, 0], [0, 0, 2], [0, -5, 0]], "Part")], note="one point moved by a sparse accessor")
def _(b):
    b.tet(); b.node(name="Part", mesh=0); a = b.j["accessors"][0]; a["max"] = [1, 2, 5]
    a["sparse"] = dict(count=1, indices=dict(bufferView=b.view(np.array([3], "<u2")), componentType=5123), values=dict(bufferView=b.view(np.array([[0, 0, 5]], "<f4"))))
@gltf("g_uv_normalized", "geometry", [F("corner", [[[0, 0, 0], [0, 1]], [[1, 0, 0], [1, 1]], [[0, 0, 2], [0, .5]]], "Part", key="uv0")], note="16 bit normalized texture coordinates")
def _(b): b.tet(TEXCOORD_0=b.acc([[0, 0], [65535, 0], [0, 32768], [0, 0]], "VEC2", 5123, normalized=True)); b.node(name="Part", mesh=0)
@gltf("g_vertex_color", "geometry", [F("corner", [[[0, 0, 0], [1, 0, 0]], [[1, 0, 0], [0, 1, 0]], [[0, -3, 0], [.25, .5, .75]]], "Part", key="col", tol=.005)])
def _(b): b.tet(COLOR_0=b.acc([[1, 0, 0], [0, 1, 0], [0, 0, 1], [.25, .5, .75]], "VEC3")); b.node(name="Part", mesh=0)


PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
def _kt(u, v):      # KHR_texture_transform: offset, then turn, then scale, V down; the answer is given V up
    c, s = math.cos(.5), math.sin(.5); x, y = 2 * u, 3 * v; return [.1 + c * x + s * y, 1 - (.2 - s * x + c * y)]
@gltf("g_texture_second_uv", "materials", [F("material", True, "Part", key="base_tex"), F("material", [.5, .8, .2], "Part", key="base"),
      F("corner", [[[0, 0, 0], _kt(.1, .2)], [[1, 0, 0], _kt(.9, .2)], [[0, 0, 2], _kt(.1, .7)]], "Part", key="tuv")], note="colour texture on the second UV set, moved, turned and scaled, times a colour")
def _(b):
    p = b.tet(TEXCOORD_0=b.acc(np.zeros((4, 2)), "VEC2"), TEXCOORD_1=b.acc([[.1, .2], [.9, .2], [.1, .7], [.3, .3]], "VEC2")); p["material"] = 0; b.node(name="Part", mesh=0); b.use("KHR_texture_transform")
    b.j.update(images=[dict(uri=PNG)], textures=[dict(source=0)], materials=[dict(name="M", pbrMetallicRoughness=dict(baseColorFactor=[.5, .8, .2, 1], baseColorTexture=dict(index=0, texCoord=1,
               extensions=dict(KHR_texture_transform=dict(offset=[.1, .2], rotation=.5, scale=[2, 3])))))])
@gltf("g_material_factors", "materials", [F("material", v, "Part", key=k) for k, v in dict(base=[.2, .4, .6], alpha=.5, metallic=.3, roughness=.7, ior=1.33, transmission=.25, coat=.6, coat_rough=.2, emission=[3, 1.5, 0], double_sided=False).items()])
def _(b):
    b.tet()["material"] = 0; b.node(name="Part", mesh=0); e = dict(KHR_materials_ior=dict(ior=1.33), KHR_materials_transmission=dict(transmissionFactor=.25), KHR_materials_clearcoat=dict(clearcoatFactor=.6, clearcoatRoughnessFactor=.2), KHR_materials_emissive_strength=dict(emissiveStrength=3)); b.use(*e)
    b.j["materials"] = [dict(name="M", alphaMode="BLEND", emissiveFactor=[1, .5, 0], pbrMetallicRoughness=dict(baseColorFactor=[.2, .4, .6, .5], metallicFactor=.3, roughnessFactor=.7), extensions=e)]
@gltf("g_gpu_instancing", "instancing", [F("points", [q for x in (0, 5, 10) for q in g2z(T(x, 0, 0))]), F("sharing", 1), F("placements", 3)])
def _(b): b.tet(); b.use("EXT_mesh_gpu_instancing"); b.node(name="Part", mesh=0, extensions=dict(EXT_mesh_gpu_instancing=dict(attributes=dict(TRANSLATION=b.acc([[0, 0, 0], [5, 0, 0], [10, 0, 0]], "VEC3")))))
@gltf("g_shared_mesh", "instancing", [F("sharing", 1), F("placements", 2)])
def _(b): b.tet(); b.node(name="A", mesh=0); b.node(name="B", mesh=0, translation=[5, 0, 0])
@gltf("g_camera", "cameras", [F("camera", 40, key="vfov", tol=.01), F("camera", [1, -3, 2], key="pos"), F("camera", [0, 1, 0], key="forward"), F("camera", .25, key="near"), F("camera", 80, key="far", tol=.01)])
def _(b): b.j["cameras"] = [dict(type="perspective", perspective=dict(yfov=math.radians(40), aspectRatio=16 / 9, znear=.25, zfar=80))]; b.node(name="Cam", camera=0, translation=[1, 2, 3])
@gltf("g_camera_ortho", "cameras", [F("camera", "orthographic", key="type"), F("camera", 6, key="width"), F("camera", 3.375, key="height")])
def _(b): b.j["cameras"] = [dict(type="orthographic", orthographic=dict(xmag=3, ymag=1.6875, znear=.1, zfar=100))]; b.node(name="Cam", camera=0)
@gltf("g_spot", "lights", [F("light", "spot", key="type"), F("light", 30, key="outer", tol=.01), F("light", [0, 1, 0], key="dir"), F("light", [1, .5, .25], key="color")])
def _(b): b.use("KHR_lights_punctual"); b.j["extensions"] = dict(KHR_lights_punctual=dict(lights=[dict(type="spot", intensity=100, color=[1, .5, .25], spot=dict(innerConeAngle=.1, outerConeAngle=math.radians(30)))])); b.node(name="L", extensions=dict(KHR_lights_punctual=dict(light=0)))
def _h(t): return 16 * (t**3 - 2 * t**2 + t) + 4 * (-2 * t**3 + 3 * t**2)
@gltf("g_cubic_spline", "animation", [F("motion", {t: g2z(T(_h(float(t)), 0, 0)) for t in TM}, "Part")], TM)
def _(b): b.tet(); b.node(name="Part", mesh=0); b.anim([0, 1], [[0, 0, 0], [0, 0, 0], [16, 0, 0], [0, 0, 0], [4, 0, 0], [0, 0, 0]], dict(node=0, path="translation"), mode="CUBICSPLINE")
_st = {"0.25": 0, "0.48": 0, "0.5": 4, "0.75": 4}
@gltf("g_step", "animation", [F("motion", {t: g2z(T(x, 0, 0)) for t, x in _st.items()}, "Part")], tuple(_st))
def _(b): b.tet(); b.node(name="Part", mesh=0); b.anim([0, .5, 1], [[0, 0, 0], [4, 0, 0], [4, 0, 0]], dict(node=0, path="translation"), mode="STEP")
_ok = lambda t: 5 * t / .1 if t < .1 else 5 - 5 * (t - .1) / .9
@gltf("g_keys_between_frames", "animation", [F("motion", {t: g2z(T(_ok(float(t)), 0, 0)) for t in ("0", "0.125", "0.5", "1")}, "Part")], ("0", "0.125", "0.5", "1"), note="a key at 0.1 s, which is frame 2.4")
def _(b): b.tet(); b.node(name="Part", mesh=0); b.anim([0, .1, 1], [[0, 0, 0], [5, 0, 0], [0, 0, 0]], dict(node=0, path="translation"))
@gltf("g_morph", "animation", [F("motion", {t: [[0, 0, 0], [1, 0, 0], [0, 0, 2], [0, -3 - 2 * float(t), 0]] for t in TM}, "Part")], TM)
def _(b): p = b.tet(); p["targets"] = [dict(POSITION=b.acc([[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 2]], "VEC3"))]; b.j["meshes"][0]["weights"] = [0]; b.node(name="Part", mesh=0); b.anim([0, 1], [0, 1], dict(node=0, path="weights"), "SCALAR")
@gltf("g_hidden_node", "visibility", [F("visible", {"0": False}, "Spare"), F("visible", {"0": True}, "Part")], note="KHR_node_visibility, visible false")
def _(b): b.tet(); b.use("KHR_node_visibility"); b.node(name="Part", mesh=0); b.node(name="Spare", mesh=0, translation=[5, 0, 0], extensions=dict(KHR_node_visibility=dict(visible=False)))
@gltf("g_pointer_color", "animation", [F("motion_value", {"0": [1, 0, 0], "0.5": [.5, 0, .5], "1": [0, 0, 1]}, "Part", source="mat", key="base", tol=.002)], ("0", "0.5", "1"), note="KHR_animation_pointer on the base colour")
def _(b): b.tet()["material"] = 0; b.node(name="Part", mesh=0); b.use("KHR_animation_pointer"); b.j["materials"] = [dict(name="M", pbrMetallicRoughness=dict(baseColorFactor=[1, 0, 0, 1]))]; b.anim([0, 1], [[1, 0, 0, 1], [0, 0, 1, 1]], dict(path="pointer", extensions=dict(KHR_animation_pointer=dict(pointer="/materials/0/pbrMetallicRoughness/baseColorFactor"))), "VEC4")
@gltf("g_second_scene", "references", [F("placements", 1), F("points", g2z(T(5, 0, 0)))], note="the file says that the second scene is the one to show")
def _(b): b.tet(); b.node(name="Old", mesh=0); i = b.node(False, name="New", mesh=0, translation=[5, 0, 0]); b.j["scenes"].append(dict(nodes=[i])); b.j["scene"] = 1
@gltf("g_extras", "metadata", [F("prop", 7, key="count"), F("prop", "oak", key="wood"), F("prop", [1, 2, 3], key="grid")])
def _(b): b.tet(); b.node(name="Part", mesh=0, extras=dict(count=7, wood="oak", grid=[1.0, 2.0, 3.0]))


# ------------------------------------------------------------------ USD
HEAD = '#usda 1.0\n(\n    defaultPrim = "World"\n    metersPerUnit = {m}\n    upAxis = "{up}"\n    timeCodesPerSecond = {fps}\n    startTimeCode = 0\n    endTimeCode = {fps}\n)\n'
def mesh(extra="", api="", pts_=TET):
    a = f' (prepend apiSchemas = ["{api}"])' if api else ""
    return f'def Mesh "Geo"{a}\n{{\n    int[] faceVertexCounts = [3, 3, 3, 3]\n    int[] faceVertexIndices = {[i for f in TET_FACES for i in f]}\n    point3f[] points = {[tuple(p) for p in pts_]}\n    uniform token subdivisionScheme = "none"\n{extra}\n}}\n'
def xf(name, body, ops="", meta=""):
    body = body.replace('"Geo"', f'"{name}Geo"') if name != "World" else body
    return f'def Xform "{name}"{meta}\n{{\n{ops}\n{body}\n}}\n'
def tr(x, y=0, z=0): return f'    double3 xformOp:translate = ({x}, {y}, {z})\n    uniform token[] xformOpOrder = ["xformOp:translate"]'
def trt(d): return "    double3 xformOp:translate.timeSamples = {" + ", ".join(f"{t}: ({x}, 0, 0)" for t, x in d.items()) + '}\n    uniform token[] xformOpOrder = ["xformOp:translate"]'
def mat(name, c, more=""): return f'def Material "{name}"\n{{\n    token outputs:surface.connect = <{{P}}/{name}/S.outputs:surface>\n    def Shader "S"\n    {{\n        uniform token info:id = "UsdPreviewSurface"\n        color3f inputs:diffuseColor = {c}\n{more}        token outputs:surface\n    }}\n}}\n'.replace("{P}", "/World")


def usd(id, topic, facts, times=("0",), m=1, up="Z", fps=24, side=None, note=""):
    def deco(fn):
        def write(d):
            for n, t in (side or {}).items(): open(os.path.join(d, n), "w").write(t)
            p = os.path.join(d, id + ".usda"); open(p, "w").write(HEAD.format(m=m, up=up, fps=fps) + xf("World", fn())); return p
        REFS[id] = dict(fmt="usd", topic=topic, facts=facts, times=list(times), note=note, write=write); return fn
    return deco


U = usd
U("u_centimetre_y_up", "transforms", [F("points", pts(np.diag([.01, .01, .01, 1]) @ Y2Z @ T(200, 0, 0) @ S(100, 100, 100)), "Part")], m=.01, up="Y")(lambda: xf("Part", mesh(), '    double3 xformOp:translate = (200, 0, 0)\n    float3 xformOp:scale = (100, 100, 100)\n    uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:scale"]'))
U("u_pivot", "transforms", [F("points", pts(T(1, 0, 0) @ R(Z, 90) @ T(-1, 0, 0)), "Part")], note="turned about a pivot")(lambda: xf("Part", mesh(), '    float3 xformOp:translate:pivot = (1, 0, 0)\n    float xformOp:rotateZ = 90\n    uniform token[] xformOpOrder = ["xformOp:translate:pivot", "xformOp:rotateZ", "!invert!xformOp:translate:pivot"]'))
_sh = np.array([[1, .5, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])
U("u_sheared_matrix", "transforms", [F("points", pts(_sh), "Part")], note="a legal USD matrix that no move, turn and scale can express")(lambda: xf("Part", mesh(), "    matrix4d xformOp:transform = ( (1, 0, 0, 0), (0.5, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1) )\n    uniform token[] xformOpOrder = [\"xformOp:transform\"]"))
U("u_reset_stack", "transforms", [F("points", pts(T(1, 0, 0)), "Part")], note="child that ignores its parent through !resetXformStack!")(lambda: xf("Holder", xf("Part", mesh(), '    double3 xformOp:translate = (1, 0, 0)\n    uniform token[] xformOpOrder = ["!resetXformStack!", "xformOp:translate"]'), tr(10)))
ASSET = '#usda 1.0\n(\n    defaultPrim = "Asset"\n    metersPerUnit = {m}\n    upAxis = "Z"\n    timeCodesPerSecond = 24\n)\n' + 'def Xform "Asset"\n{{\n{b}\n}}\n'
U("u_reference", "references", [F("points", pts(T(3, 0, 0)), "Part")], side={"a_ref.usda": ASSET.format(m=1, b=mesh().replace("Geo", "PartGeo"))})(lambda: xf("Part", "", tr(3), ' (prepend references = @./a_ref.usda@)'))
U("u_payload", "references", [F("points", pts(T(3, 0, 0)), "Part")], side={"a_pay.usda": ASSET.format(m=1, b=mesh().replace("Geo", "PartGeo"))})(lambda: xf("Part", "", tr(3), ' (prepend payload = @./a_pay.usda@)'))
U("u_variant", "references", [F("points", pts(T(0, 0, 0), [(2 * x, 2 * y, 2 * z) for x, y, z in TET]), "Part")], note="the chosen variant is the large one")(lambda: 'def Xform "Part" (\n    variants = { string size = "large" }\n    prepend variantSets = "size"\n)\n{\n    variantSet "size" = {\n        "large" {\n' + mesh(pts_=[(2 * x, 2 * y, 2 * z) for x, y, z in TET]).replace("Geo", "PartGeo") + '        }\n        "small" {\n' + mesh() + '        }\n    }\n}\n')
U("u_instanceable", "instancing", [F("points", pts() + pts(T(5, 0, 0))), F("sharing", 1), F("placements", 2)], side={"a_inst.usda": ASSET.format(m=1, b=mesh())})(lambda: xf("A", "", tr(0), ' (instanceable = true\n prepend references = @./a_inst.usda@)') + xf("B", "", tr(5), ' (instanceable = true\n prepend references = @./a_inst.usda@)'))
U("u_point_instancer", "instancing", [F("points", pts(S(2, 2, 2)) + pts(T(10, 0, 0) @ R(Z, 90))), F("sharing", 1), F("placements", 2)], note="three points, the middle one switched off")(lambda: 'def PointInstancer "Scatter"\n{\n    int64[] ids = [0, 1, 2]\n    int64[] invisibleIds = [1]\n    int[] protoIndices = [0, 0, 0]\n    point3f[] positions = [(0, 0, 0), (5, 0, 0), (10, 0, 0)]\n    float3[] scales = [(2, 2, 2), (1, 1, 1), (1, 1, 1)]\n    quath[] orientations = [(1, 0, 0, 0), (1, 0, 0, 0), (0.70710677, 0, 0, 0.70710677)]\n    rel prototypes = </World/Scatter/Protos/P>\n    def Scope "Protos"\n    {\n' + xf("P", mesh()) + '    }\n}\n')
U("u_hidden", "visibility", [F("visible", {"0": False}, "Spare"), F("visible", {"0": True}, "Part")])(lambda: xf("Part", mesh()) + xf("Spare", mesh(), '    token visibility = "invisible"\n' + tr(5)))
U("u_visibility_animated", "visibility", [F("visible", {"0": True, "0.25": True, "0.5": False, "0.75": False}, "Part")], ("0", "0.25", "0.5", "0.75"))(lambda: xf("Part", mesh(), '    token visibility.timeSamples = { 0: "inherited", 12: "invisible" }'))
U("u_proxy_purpose", "visibility", [F("visible", {"0": False}, "Stand"), F("visible", {"0": True}, "Part")], note="a proxy stand in must stay out of the final picture")(lambda: xf("Part", mesh(), '    uniform token purpose = "render"') + xf("Stand", mesh(), '    uniform token purpose = "proxy"\n' + tr(5)))
U("u_sixty_fps", "animation", [F("motion", mv(lambda t: T(4 * t, 0, 0)), "Part")], TM, fps=60)(lambda: xf("Part", mesh(), trt({0: 0, 60: 4})))
U("u_layer_offset", "animation", [F("motion", {"0": pts(), "0.5": pts(), "0.75": pts(T(1, 0, 0)), "1": pts(T(2, 0, 0))}, "Part")], ("0", "0.5", "0.75", "1"), side={"a_off.usda": ASSET.format(m=1, b=xf("PartMove", mesh(), trt({0: 0, 12: 4})))}, note="a referenced clip that starts at frame 12 and runs at half speed")(lambda: xf("Part", "", "", ' (prepend references = @./a_off.usda@ (offset = 12; scale = 2))'))
U("u_animated_points", "animation", [F("motion", {t: [[0, 0, 0], [1, 0, 0], [0, 2, 0], [0, 0, 3 + 2 * float(t)]] for t in TM}, "Part")], TM)(lambda: xf("Part", mesh().replace("point3f[] points = ", "point3f[] points.timeSamples = { 0: ").replace("(0, 0, 3)]", "(0, 0, 3)], 24: [(0, 0, 0), (1, 0, 0), (0, 2, 0), (0, 0, 5)] }")))
U("u_material_on_parent", "materials", [F("material", [.8, .1, .1], "Part", key="base")], note="material bound on the parent and inherited")(lambda: mat("Red", (.8, .1, .1)) + xf("Part", mesh(), "    rel material:binding = </World/Red>", ' (prepend apiSchemas = ["MaterialBindingAPI"])'))
U("u_material_stronger", "materials", [F("material", [.8, .1, .1], "Part", key="base")], note="parent binding marked stronger than descendants")(lambda: mat("Red", (.8, .1, .1)) + mat("Blue", (.1, .1, .8)) + xf("Part", mesh("    rel material:binding = </World/Blue>", "MaterialBindingAPI"), '    rel material:binding = </World/Red> (\n        bindMaterialAs = "strongerThanDescendants"\n    )', ' (prepend apiSchemas = ["MaterialBindingAPI"])'))
_sub = lambda n, f, m: f'    def GeomSubset "{n}" (prepend apiSchemas = ["MaterialBindingAPI"])\n    {{\n        uniform token elementType = "face"\n        uniform token familyName = "materialBind"\n        int[] indices = {f}\n        rel material:binding = </World/{m}>\n    }}\n'
U("u_face_subsets", "materials", [F("material", [.8, .1, .1], "Part", key="base", at=[1/3, 2/3, 0]), F("material", [.1, .1, .8], "Part", key="base", at=[1/3, 0, 1])])(lambda: mat("Red", (.8, .1, .1)) + mat("Blue", (.1, .1, .8)) + xf("Part", mesh('    uniform token subsetFamily:materialBind:familyType = "partition"\n' + _sub("A", [0, 2, 3], "Red") + _sub("B", [1], "Blue"))))
U("u_preview_factors", "materials", [F("material", v, "Part", key=k) for k, v in dict(base=[.2, .4, .6], alpha=.5, metallic=.3, roughness=.7, ior=1.33, coat=.6, coat_rough=.2, emission=[.9, .5, .1], double_sided=False).items()])(lambda: mat("M", (.2, .4, .6), "".join(f"        {t} inputs:{k} = {v}\n" for t, k, v in (("float", "opacity", .5), ("float", "metallic", .3), ("float", "roughness", .7), ("float", "ior", 1.33), ("float", "clearcoat", .6), ("float", "clearcoatRoughness", .2), ("color3f", "emissiveColor", "(0.9, 0.5, 0.1)")))) + xf("Part", mesh("    rel material:binding = </World/M>", "MaterialBindingAPI")))
def _ut(u, v): c, s = math.cos(math.radians(30)), math.sin(math.radians(30)); x, y = 2 * u, 3 * v; return [c * x - s * y + .1, s * x + c * y + .2]
def _texd():
    return 'def Material "M"\n{\n    token outputs:surface.connect = </World/M/S.outputs:surface>\n    def Shader "S"\n    {\n        uniform token info:id = "UsdPreviewSurface"\n        color3f inputs:diffuseColor.connect = </World/M/T.outputs:rgb>\n        token outputs:surface\n    }\n    def Shader "T"\n    {\n        uniform token info:id = "UsdUVTexture"\n        asset inputs:file = @./white.png@\n        float4 inputs:scale = (0.5, 0.8, 0.2, 1)\n        float2 inputs:st.connect = </World/M/X.outputs:result>\n        float3 outputs:rgb\n    }\n    def Shader "X"\n    {\n        uniform token info:id = "UsdTransform2d"\n        float2 inputs:in.connect = </World/M/R.outputs:result>\n        float2 inputs:scale = (2, 3)\n        float inputs:rotation = 30\n        float2 inputs:translation = (0.1, 0.2)\n        float2 outputs:result\n    }\n    def Shader "R"\n    {\n        uniform token info:id = "UsdPrimvarReader_float2"\n        string inputs:varname = "st"\n        float2 outputs:result\n    }\n}\n' \
        + xf("Part", mesh("    rel material:binding = </World/M>\n    texCoord2f[] primvars:st = [(0, 0), (1, 0), (0, 1), (0.5, 0.5)] (interpolation = \"vertex\")", "MaterialBindingAPI"))
U("u_texture_transform", "materials", [F("material", True, "Part", key="base_tex"), F("material", [.5, .8, .2], "Part", key="base"), F("corner", [[[0, 0, 0], _ut(0, 0)], [[1, 0, 0], _ut(1, 0)], [[0, 2, 0], _ut(0, 1)]], "Part", key="tuv")], note="texture times a colour, with a 2D transform")(_texd)
U("u_left_handed", "geometry", [F("corner", [[[0, 0, 3], [-.33, -.33, .67]]], "Part", key="nrm", tol=1.01)], note="same surface, faces wound the other way and marked leftHanded")(lambda: xf("Part", mesh('    uniform token orientation = "leftHanded"').replace(str([i for f in TET_FACES for i in f]), str([i for f in TET_FACES for i in reversed(f)]))))
U("u_faceted", "geometry", [F("corner", [[[0, 0, 0], [0, 0, -1]], [[0, 0, 0], [0, -1, 0]]], "Part", key="nrm")], note="no normals and no subdivision, which USD defines as faceted")(lambda: xf("Part", mesh()))
U("u_display_color", "geometry", [F("corner", [[[0, 0, 0], [1, 0, 0]], [[1, 0, 0], [0, 1, 0]], [[0, 0, 3], [.25, .5, .75]]], "Part", key="col", tol=.005)])(lambda: xf("Part", mesh('    color3f[] primvars:displayColor = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (0.25, 0.5, 0.75)] (interpolation = "vertex")')))
U("u_cube", "geometry", [F("points", [[x, y, z] for x in (-1.5, 1.5) for y in (-1.5, 1.5) for z in (-1.5, 1.5)], "Box")])(lambda: 'def Cube "Box"\n{\n    double size = 3\n}\n')
U("u_camera", "cameras", [F("camera", math.degrees(2 * math.atan(.36)), key="hfov", tol=.01), F("camera", [1, 2, 3], key="pos"), F("camera", .25, key="near"), F("camera", 80, key="far", tol=.01), F("camera", [.2, .1], key="shift")])(lambda: 'def Camera "Cam"\n{\n    float focalLength = 50\n    float horizontalAperture = 36\n    float verticalAperture = 20.25\n    float horizontalApertureOffset = 7.2\n    float verticalApertureOffset = 3.6\n    float2 clippingRange = (0.25, 80)\n' + tr(1, 2, 3) + "\n}\n")
U("u_camera_ortho", "cameras", [F("camera", "orthographic", key="type"), F("camera", 6, key="width")], note="aperture is in tenths of a stage unit, so 60 means 6 m")(lambda: 'def Camera "Cam"\n{\n    token projection = "orthographic"\n    float horizontalAperture = 60\n    float verticalAperture = 33.75\n    float2 clippingRange = (0.1, 100)\n}\n')
U("u_custom_data", "metadata", [F("prop", 7, key="count"), F("prop", "oak", key="wood")])(lambda: xf("Part", mesh(), '    custom int userProperties:count = 7\n    custom string userProperties:wood = "oak"'))
U("u_names", "metadata", [F("name", "Door"), F("name", "Handle")], note="usual layout: a named Xform holding one mesh")(lambda: xf("Door", mesh()) + xf("Handle", mesh(), tr(5)))
_w0 = REFS["u_texture_transform"]["write"]
def _w(d): open(os.path.join(d, "white.png"), "wb").write(base64.b64decode(PNG.split(",")[1])); return _w0(d)
REFS["u_texture_transform"]["write"] = _w
