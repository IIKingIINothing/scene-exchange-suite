"""Scenes built in Blender. Every expected value is written by hand or from plain maths in
common.py, never read back from Blender. `build` returns nothing; `facts` are fixed here."""
import math, os
import numpy as np
from common import T, S, R, X, Y, Z, TET, TET_FACES, pts

CASES = {}
FPS = 24


def case(id, topic, facts, times=("0",), clips=(), gltf=None, usd=None, select=None, formats=("gltf", "usd"), note="", fix_gltf=None, fix_usd=None):
    def deco(fn):
        CASES[id] = dict(id=id, topic=topic, facts=facts, times=list(times), clips=list(clips), gltf=gltf or {}, usd=usd or {},
                         build=fn, select=select, formats=formats, note=note, fix=dict(gltf=fix_gltf, usd=fix_usd))
        return fn
    return deco


def F(kind, expected, obj=None, **k):
    return dict(kind=kind, expected=expected, obj=obj, **k)


def tet(name="Part", coll=True, data=None):
    import bpy
    if data is None:
        data = bpy.data.meshes.new(name + "Mesh"); data.from_pydata(TET, [], TET_FACES); data.update()
    o = bpy.data.objects.new(name, data)
    if coll: bpy.context.scene.collection.objects.link(o)
    return o


def mat4(m):
    import mathutils
    return mathutils.Matrix([list(r) for r in m])


def empty(name="Rig"):
    import bpy
    o = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(o); return o


def principled(name, **k):
    import bpy
    m = bpy.data.materials.new(name)
    try: m.use_nodes = True
    except Exception: pass
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for s, v in k.items(): b.inputs[s.replace("_", " ")].default_value = v
    return m, m.node_tree, b


def key(idb, path, frames, index=-1, interp="LINEAR"):
    """frames: {frame: value}. Sets the value and keys it, then sets the interpolation."""
    for f, v in frames.items():
        if path.startswith("["): idb[path[2:-2]] = v
        elif index >= 0: getattr(idb, path)[index] = v
        else: setattr(idb, path, v)
        idb.keyframe_insert(path, index=index, frame=f)
    for c in curves(idb):
        if c.data_path.endswith(path.split(".")[-1]) or c.data_path == path:
            for kp in c.keyframe_points: kp.interpolation = interp


def curves(idb):
    ad = idb.animation_data
    return [c for l in ad.action.layers for s in l.strips for b in s.channelbags for c in b.fcurves]


def clear_inverse(c):
    """Child Of stores the target's pose at first use unless told otherwise. The scenes want none."""
    import mathutils
    if c.type == "CHILD_OF": c.inverse_matrix = mathutils.Matrix.Identity(4); c.set_inverse_pending = False


def rng(a, b):
    import bpy
    s = bpy.context.scene; s.frame_start, s.frame_end = a, b


# ---------------------------------------------------------------- transforms
P1 = R(Z, 40) @ S(1, 3, 1)
case("xf_shear_chain", "transforms", [F("points", pts(P1 @ R(Z, 30)), "Part")], note="stretched parent, turned child")(
    lambda: _chain(np.eye(4)))
case("xf_shear_parent_inverse", "transforms", [F("points", pts(R(Z, 30)), "Part")], usd=dict(xform_op_mode="MAT"), fix_gltf=dict(export_hierarchy_flatten_objs=True),
     note="parented with Keep Transform to a stretched parent")(lambda: _chain(np.linalg.inv(P1)))


def _chain(inv):
    p = tet("Holder"); p.rotation_euler = (0, 0, math.radians(40)); p.scale = (1, 3, 1)
    c = tet("Part"); c.parent = p; c.matrix_parent_inverse = mat4(inv); c.rotation_euler = (0, 0, math.radians(30))


@case("xf_mirror", "transforms", [F("points", pts(T(1, 2, 3) @ S(-1, 1, 1)), "Part"),
      F("corner", [[[1, 2, 6], [0, 0, 0]]], "Part", key="skip")][:1])
def _():
    o = tet(); o.location = (1, 2, 3); o.scale = (-1, 1, 1)


@case("xf_delta", "transforms", [F("points", pts(T(1, 0, 0) @ T(0, 0, 2) @ R(Z, 90) @ R(Z, 45)), "Part")], note="delta transform on top of the normal one")
def _():
    o = tet(); o.location = (1, 0, 0); o.delta_location = (0, 0, 2); o.rotation_euler = (0, 0, math.radians(45)); o.delta_rotation_euler = (0, 0, math.radians(90))


@case("xf_axis_angle", "transforms", [F("points", pts(R((1, 1, 0), 70)), "Part")])
def _():
    o = tet(); o.rotation_mode = "AXIS_ANGLE"; o.rotation_axis_angle = (math.radians(70), 1, 1, 0)


@case("xf_centimetre_scene", "transforms", [F("points", pts(T(2, 0, 0)), "Part")], note="unit scale 0.01, 200 cm = 2 m")
def _():
    import bpy
    bpy.context.scene.unit_settings.scale_length = 0.01
    o = tet(); o.scale = (100, 100, 100); o.location = (200, 0, 0)


# ---------------------------------------------------------------- geometry
@case("geo_two_uv", "geometry", [F("corner", [[[0, 0, 0], [.1, .2]], [[1, 0, 0], [.9, .2]], [[0, 2, 0], [.1, .7]]], "Part", key="uv0"),
      F("corner", [[[0, 0, 0], [.5, .5]], [[1, 0, 0], [.6, .5]], [[0, 2, 0], [.5, .8]]], "Part", key="uv1")])
def _():
    o = tet(); me = o.data; a = {0: (.1, .2), 1: (.9, .2), 2: (.1, .7), 3: (.3, .3)}; b = {0: (.5, .5), 1: (.6, .5), 2: (.5, .8), 3: (0, 0)}
    for n, tb in (("UVMap", a), ("Lightmap", b)):
        l = me.uv_layers.new(name=n)
        for lp in me.loops: l.data[lp.index].uv = tb[lp.vertex_index]
    m, _, _ = principled("M"); me.materials.append(m)


@case("geo_attributes", "geometry", [F("corner", [[[0, 0, 0], [1, 0, 0]], [[1, 0, 0], [0, 1, 0]], [[0, 0, 3], [.25, .5, .75]]], "Part", key="col", tol=.005),
      F("corner", [[[0, 0, 0], [1.5]], [[1, 0, 0], [2.5]], [[0, 0, 3], [4.5]]], "Part", key="attr_wear")], gltf=dict(export_vertex_color="ACTIVE"))
def _():
    o = tet(); me = o.data
    c = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT"); w = me.attributes.new("_wear", "FLOAT", "POINT")
    for i, q in enumerate([(1, 0, 0, 1), (0, 1, 0, 1), (0, 0, 1, 1), (.25, .5, .75, 1)]): c.data[i].color = q
    for i in range(4): w.data[i].value = 1.5 + i
    m, _, _ = principled("M"); me.materials.append(m)


_arr = pts() + pts(T(5, 0, 0)) + pts(T(10, 0, 0))
@case("geo_array_modifier", "geometry", [F("points", _arr, "Part")])
def _():
    o = tet(); m = o.modifiers.new("Array", "ARRAY"); m.count = 3; m.use_relative_offset = False; m.use_constant_offset = True; m.constant_offset_displace = (5, 0, 0)


@case("geo_nodes_instances", "instancing", [F("points", _arr, None), F("sharing", 1, None), F("placements", 3, None)])
def _():
    import bpy
    src = tet("Seed", coll=False)
    h = tet("Scatter"); g = bpy.data.node_groups.new("G", "GeometryNodeTree"); g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = g.nodes; l = g.links; ln = n.new("GeometryNodeMeshLine"); ln.inputs["Count"].default_value = 3; ln.inputs["Offset"].default_value = (5, 0, 0)
    i = n.new("GeometryNodeInstanceOnPoints"); oi = n.new("GeometryNodeObjectInfo"); oi.inputs[0].default_value = src; oi.inputs["As Instance"].default_value = True
    out = n.new("NodeGroupOutput"); l.new(ln.outputs[0], i.inputs["Points"]); l.new(oi.outputs["Geometry"], i.inputs["Instance"]); l.new(i.outputs[0], out.inputs[0])
    h.modifiers.new("GN", "NODES").node_group = g


_nest = [q for a in (0, 20) for b in (0, 5) for q in pts(T(0, a, 0) @ T(b, 0, 0))]
@case("geo_nested_collections", "instancing", [F("points", _nest, "Part"), F("sharing", 1, "Part"), F("placements", 4, "Part")], note="a collection of collections, placed twice")
def _():
    import bpy
    inner = bpy.data.collections.new("Inner"); inner.objects.link(tet("Part", coll=False)); outer = bpy.data.collections.new("Outer")
    for k, x in enumerate((0, 5)):
        e = bpy.data.objects.new(f"PlaceInner{k}", None); e.instance_type = "COLLECTION"; e.instance_collection = inner; e.location = (x, 0, 0); outer.objects.link(e)
    for k, y in enumerate((0, 20)):
        e = empty(f"PlaceOuter{k}"); e.instance_type = "COLLECTION"; e.instance_collection = outer; e.location = (0, y, 0)


@case("geo_shared_mesh_two_materials", "instancing", [F("sharing", 1, None), F("material", [.8, .1, .1], key="base", at=[1/3, 2/3, 0]), F("material", [.1, .1, .8], key="base", at=[4+1/3, 2/3, 0])],
      note="one mesh, material set on each object")
def _():
    a = tet("Red"); b = tet("Blue", data=a.data); b.location = (4, 0, 0); a.data.materials.append(None)
    for o, c in ((a, (.8, .1, .1, 1)), (b, (.1, .1, .8, 1))):
        o.material_slots[0].link = "OBJECT"; o.material_slots[0].material = principled(o.name + "Mat", Base_Color=c)[0]


@case("geo_face_materials", "materials", [F("material", [.8, .1, .1], "Part", key="base", at=[1/3, 2/3, 0]), F("material", [.1, .8, .1], "Part", key="base", at=[1/3, 0, 1])])
def _():
    o = tet(); o.data.materials.append(principled("Red", Base_Color=(.8, .1, .1, 1))[0]); o.data.materials.append(principled("Green", Base_Color=(.1, .8, .1, 1))[0])
    o.data.polygons[1].material_index = 1


@case("geo_curve", "geometry", [F("points", [[x, y, z] for x in (0, 2) for y, z in ((.5, 0), (-.5, 0), (0, .5), (0, -.5))], "Rail")], formats=("gltf",), note="a 2 m rail made from a bevelled curve")
def _():
    import bpy
    c = bpy.data.curves.new("RailCurve", "CURVE"); c.dimensions = "3D"; s = c.splines.new("POLY"); s.points.add(1)
    s.points[0].co = (0, 0, 0, 1); s.points[1].co = (2, 0, 0, 1); c.bevel_depth = .5; c.bevel_resolution = 0
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("Rail", c))


@case("geo_hidden_object", "visibility", [F("visible", {"0": False}, "Spare"), F("visible", {"0": True}, "Part")], note="Spare is switched off for viewport and render", fix_gltf=dict(use_renderable=True))
def _():
    tet("Part"); o = tet("Spare"); o.location = (5, 0, 0); o.hide_render = True; o.hide_viewport = True


# ---------------------------------------------------------------- materials
@case("mat_factors", "materials", [F("material", v, "Part", key=k) for k, v in dict(base=[.2, .4, .6], metallic=.3, roughness=.7, ior=1.33, transmission=.25,
      coat=.6, coat_rough=.2, emission=[3, 1.5, 0]).items()])
def _():
    o = tet(); m, _, _ = principled("M", Base_Color=(.2, .4, .6, 1), Metallic=.3, Roughness=.7, IOR=1.33, Transmission_Weight=.25, Coat_Weight=.6,
                                    Coat_Roughness=.2, Emission_Color=(1, .5, 0, 1), Emission_Strength=3); o.data.materials.append(m)


@case("mat_alpha", "materials", [F("material", .5, "Part", key="alpha")])
def _():
    o = tet(); m, _, _ = principled("M", Alpha=.5); o.data.materials.append(m)


@case("mat_alpha_and_transmission", "materials", [F("material", .5, "Part", key="alpha")], note="alpha 0.5 together with transmission 0.25")
def _():
    o = tet(); m, _, _ = principled("M", Alpha=.5, Transmission_Weight=.25); o.data.materials.append(m)


def _uvquad(o):
    l = o.data.uv_layers.new(name="UVMap"); l.active = True; tb = {0: (0, 0), 1: (1, 0), 2: (0, 1), 3: (.5, .5)}
    for lp in o.data.loops: l.data[lp.index].uv = tb[lp.vertex_index]


def _img():
    import bpy
    i = bpy.data.images.new("Tex", 4, 4); i.pixels = [.5, .25, .75, 1] * 16; i.filepath_raw = os.path.join(bpy.app.tempdir, "tex.png"); i.file_format = "PNG"; i.save(); i.pack(); return i


_c, _s = math.cos(math.radians(30)), math.sin(math.radians(30))
def _tx(u, v): x, y = 2 * u, 3 * v; return [_c * x - _s * y + .1, _s * x + _c * y + .2]
@case("mat_texture_transform", "materials", [F("material", True, "Part", key="base_tex"), F("corner", [[[0, 0, 0], _tx(0, 0)], [[1, 0, 0], _tx(1, 0)], [[0, 2, 0], _tx(0, 1)]], "Part", key="tuv")],
      note="Mapping node: scale 2 and 3, turn 30 degrees, shift 0.1 and 0.2", fix_usd=dict(rename_uvmaps=False))
def _():
    o = tet(); _uvquad(o); m, t, b = principled("M"); o.data.materials.append(m); n = t.nodes
    i = n.new("ShaderNodeTexImage"); i.image = _img(); mp = n.new("ShaderNodeMapping"); uv = n.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"
    mp.inputs["Location"].default_value = (.1, .2, 0); mp.inputs["Rotation"].default_value = (0, 0, math.radians(30)); mp.inputs["Scale"].default_value = (2, 3, 1)
    t.links.new(uv.outputs[0], mp.inputs[0]); t.links.new(mp.outputs[0], i.inputs[0]); t.links.new(i.outputs[0], b.inputs["Base Color"])


@case("mat_texture_two_uv_maps", "materials", [F("material", True, "Part", key="base_tex"), F("corner", [[[0, 0, 0], [0, 0]], [[1, 0, 0], [1, 0]], [[0, 2, 0], [0, 1]]], "Part", key="tuv")],
      note="texture on the first UV map by name, while the second map is the one selected in the interface", fix_usd=dict(rename_uvmaps=False))
def _():
    o = tet(); _uvquad(o); l = o.data.uv_layers.new(name="Lightmap"); l.active = True; m, t, b = principled("M"); o.data.materials.append(m)
    i = t.nodes.new("ShaderNodeTexImage"); i.image = _img(); uv = t.nodes.new("ShaderNodeUVMap"); uv.uv_map = "UVMap"; t.links.new(uv.outputs[0], i.inputs[0]); t.links.new(i.outputs[0], b.inputs["Base Color"])


@case("mat_texture_tint", "materials", [F("material", True, "Part", key="base_tex"), F("material", [.5, .8, .2], "Part", key="base")], note="image multiplied by a colour")
def _():
    o = tet(); _uvquad(o); m, t, b = principled("M"); o.data.materials.append(m); i = t.nodes.new("ShaderNodeTexImage"); i.image = _img()
    x = t.nodes.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; s = {q.identifier: q for q in x.inputs}
    s["Factor_Float"].default_value = 1; s["B_Color"].default_value = (.5, .8, .2, 1); t.links.new(i.outputs[0], s["A_Color"])
    t.links.new(next(q for q in x.outputs if q.identifier == "Result_Color"), b.inputs["Base Color"])


@case("mat_constant_mix", "materials", [F("material", [.5, .3, .1], "Part", key="base")], note="two plain colours mixed half and half")
def _():
    o = tet(); m, t, b = principled("M"); o.data.materials.append(m); x = t.nodes.new("ShaderNodeMix"); x.data_type = "RGBA"; s = {q.identifier: q for q in x.inputs}
    s["Factor_Float"].default_value = .5; s["A_Color"].default_value = (.8, .4, .2, 1); s["B_Color"].default_value = (.2, .2, 0, 1)
    t.links.new(next(q for q in x.outputs if q.identifier == "Result_Color"), b.inputs["Base Color"])


@case("mat_roughness_math", "materials", [F("material", .3, "Part", key="roughness")], note="roughness is 1 minus 0.7 through a Math node")
def _():
    o = tet(); m, t, b = principled("M"); o.data.materials.append(m); x = t.nodes.new("ShaderNodeMath"); x.operation = "SUBTRACT"; x.inputs[0].default_value = 1; x.inputs[1].default_value = .7
    t.links.new(x.outputs[0], b.inputs["Roughness"])


@case("mat_procedural", "materials", [F("material", True, "Part", key="base_tex")], note="checker texture node drives the colour")
def _():
    o = tet(); _uvquad(o); m, t, b = principled("M"); o.data.materials.append(m); x = t.nodes.new("ShaderNodeTexChecker"); t.links.new(x.outputs[0], b.inputs["Base Color"])


@case("mat_single_sided", "materials", [F("material", False, "Part", key="double_sided")])
def _():
    o = tet(); m, _, _ = principled("M"); m.use_backface_culling = True; o.data.materials.append(m)


# ---------------------------------------------------------------- cameras and lights
def cam(**k):
    import bpy
    c = bpy.data.cameras.new("Cam"); o = bpy.data.objects.new("Cam", c); bpy.context.scene.collection.objects.link(o); bpy.context.scene.camera = o
    for a, v in k.items(): setattr(c, a, v)
    return o


def res(w, h):
    import bpy
    r = bpy.context.scene.render; r.resolution_x, r.resolution_y = w, h


_f = lambda s, l: math.degrees(2 * math.atan(s / 2 / l))
@case("cam_landscape", "cameras", [F("camera", _f(36, 35), key="hfov", tol=.01), F("camera", _f(36 * 9 / 16, 35), key="vfov", tol=.01), F("camera", [1, 2, 3], key="pos"), F("camera", .25, key="near"), F("camera", 80, key="far", tol=.01)])
def _():
    res(1920, 1080); o = cam(lens=35, clip_start=.25, clip_end=80); o.location = (1, 2, 3)


@case("cam_portrait", "cameras", [F("camera", _f(36, 50), key="vfov", tol=.01), F("camera", _f(36 * 9 / 16, 50), key="hfov", tol=.01)], note="phone shaped picture, 1080 by 1920")
def _(): res(1080, 1920); cam(lens=50)


@case("cam_shift", "cameras", [F("camera", [.2, .1], key="shift")], note="lens shift, common in architecture")
def _(): res(1920, 1080); cam(lens=35, shift_x=.2, shift_y=.1)


@case("cam_ortho", "cameras", [F("camera", "orthographic", key="type"), F("camera", 6, key="width"), F("camera", 6 * 9 / 16, key="height")])
def _(): res(1920, 1080); cam(type="ORTHO", ortho_scale=6)


def lamp(kind, **k):
    import bpy
    l = bpy.data.lights.new("Lamp", kind); o = bpy.data.objects.new("Lamp", l); bpy.context.scene.collection.objects.link(o)
    for a, v in k.items(): setattr(l, a, v)
    return o


@case("light_spot", "lights", [F("light", "spot", key="type"), F("light", 30, key="outer", tol=.01), F("light", [0, 0, -1], key="dir"), F("light", [1, .5, .25], key="color")])
def _(): lamp("SPOT", energy=100, spot_size=math.radians(60), spot_blend=.5, color=(1, .5, .25))


@case("light_area", "lights", [F("light", [0, 0, 4], key="pos")], note="area light: is any light left at its place")
def _(): lamp("AREA", energy=100, size=2).location = (0, 0, 4)


@case("light_point", "lights", [F("light", "point", key="type"), F("light", [0, 0, 4], key="pos"), F("light", 100, key="strength", tol=.01, native_only=True)], note="strength is compared after the full round trip only, because each format has its own unit")
def _(): lamp("POINT", energy=100).location = (0, 0, 4)


# ---------------------------------------------------------------- animation
TM = ("0", "0.25", "0.5", "0.75", "1")
def mv(fn): return {t: pts(fn(float(t))) for t in TM}
SCN = dict(export_animation_mode="SCENE", export_anim_scene_split_object=False)      # one timeline, one clip


@case("anim_keyed", "animation", [F("motion", mv(lambda t: T(4 * t, 0, 0)), "Part")], TM, gltf=SCN)
def _(): rng(0, 24); key(tet(), "location", {0: (0, 0, 0), 24: (4, 0, 0)})


@case("anim_fps_and_start", "animation", [F("motion", {t: pts(T(4 * (float(t) - .5), 0, 0)) for t in ("0.5", "0.75", "1", "1.5")}, "Part")], ("0.5", "0.75", "1", "1.5"), gltf=SCN, note="60 fps, first frame 30")
def _():
    import bpy
    bpy.context.scene.render.fps = 60; rng(30, 90); key(tet(), "location", {30: (0, 0, 0), 90: (4, 0, 0)})


@case("anim_step_keys", "animation", [F("motion", {"0": pts(), "0.25": pts(), "0.48": pts(), "0.5": pts(T(4, 0, 0)), "0.75": pts(T(4, 0, 0))}, "Part")], ("0", "0.25", "0.48", "0.5", "0.75"), gltf=SCN, note="a jump at frame 12, read just before it as well", fix_gltf=dict(export_animation_mode="ACTIONS", export_force_sampling=False, export_bake_animation=False))
def _(): rng(0, 24); o = tet(); key(o, "location", {0: (0, 0, 0), 12: (4, 0, 0), 24: (4, 0, 0)}, interp="CONSTANT")


def follower(kind):
    rng(0, 24); d = tet("Door"); p = tet("Pull"); p.location = (0, 0, 0) if kind == "COPY_LOCATION" else (1, 0, 0)
    c = p.constraints.new(kind); c.target = d; clear_inverse(c)
    key(d, "rotation_euler" if kind == "CHILD_OF" else "location", {0: (0, 0, 0), 24: (0, 0, math.radians(90)) if kind == "CHILD_OF" else (4, 0, 0)})


case("anim_child_of", "animation", [F("motion", mv(lambda t: R(Z, 90 * t)), "Door"), F("motion", mv(lambda t: R(Z, 90 * t) @ T(1, 0, 0)), "Pull")], TM, gltf=SCN, note="a pull held to a turning door by Child Of")(lambda: follower("CHILD_OF"))
case("anim_copy_location", "animation", [F("motion", mv(lambda t: T(4 * t, 0, 0)), "Pull")], TM, gltf=SCN)(lambda: follower("COPY_LOCATION"))


@case("anim_driver", "animation", [F("motion", mv(lambda t: T(4 * t, 0, 0)), "Part"), F("motion", mv(lambda t: T(8 * t, 9, 0)), "Slave")], TM, gltf=SCN, note="a driver doubles another object's position")
def _():
    rng(0, 24); a = tet(); b = tet("Slave"); b.location = (0, 9, 0); f = b.driver_add("location", 0); v = f.driver.variables.new(); v.type = "TRANSFORMS"
    v.targets[0].id = a; v.targets[0].transform_type = "LOC_X"; v.targets[0].transform_space = "WORLD_SPACE"; f.driver.expression = v.name + " * 2" ; f.driver.type = "SUM"
    v2 = f.driver.variables.new(); v2.type = "TRANSFORMS"; v2.targets[0].id = a; v2.targets[0].transform_type = "LOC_X"
    key(a, "location", {0: (0, 0, 0), 24: (4, 0, 0)})


@case("anim_custom_property_driver", "animation", [F("motion", mv(lambda t: T(0, 0, 3 * t)), "Part")], TM, gltf=SCN, note="an animated custom property on a control moves the part")
def _():
    rng(0, 24); a = empty("Control"); a["lift"] = 0.0; b = tet(); f = b.driver_add("location", 2); f.driver.type = "SUM"; v = f.driver.variables.new(); v.targets[0].id = a; v.targets[0].data_path = '["lift"]'
    key(a, '["lift"]', {0: 0.0, 24: 3.0})


@case("anim_parent_switch", "animation", [F("motion", {"0": pts(T(1, 0, 0)), "0.25": pts(T(1, 0, 0)), "0.5": pts(T(3, 0, 0)), "0.75": pts(T(4, 0, 0)), "1": pts(T(5, 0, 0))}, "Part")], TM, gltf=SCN, note="Child Of influence is switched on halfway")
def _():
    rng(0, 24); d = empty("Hand"); key(d, "location", {0: (0, 0, 0), 24: (4, 0, 0)}); p = tet(); p.location = (1, 0, 0); c = p.constraints.new("CHILD_OF"); c.target = d; clear_inverse(c)
    for f, v in ((0, 0.0), (12, 1.0)): c.influence = v; c.keyframe_insert("influence", frame=f)
    for fc in curves(p):
        for kp in fc.keyframe_points: kp.interpolation = "CONSTANT"


@case("anim_follow_path", "animation", [F("motion", mv(lambda t: T(4 * t, 0, 0)), "Part")], TM, gltf=SCN, note="the keys sit on the path, not on the part")
def _():
    import bpy
    rng(0, 24); c = bpy.data.curves.new("Path", "CURVE"); c.dimensions = "3D"; s = c.splines.new("POLY"); s.points.add(1); s.points[0].co = (0, 0, 0, 1); s.points[1].co = (4, 0, 0, 1)
    c.use_path = True; c.path_duration = 100; o = bpy.data.objects.new("Path", c); bpy.context.scene.collection.objects.link(o)
    p = tet(); k = p.constraints.new("FOLLOW_PATH"); k.target = o; k.use_curve_follow = False; key(c, "eval_time", {0: 0.0, 24: 100.0})


@case("anim_visibility", "animation", [F("visible", {"0": True, "0.25": True, "0.5": False, "0.75": False}, "Part")], ("0", "0.25", "0.5", "0.75"), gltf=SCN, note="the part is switched off at frame 12")
def _():
    rng(0, 24); o = tet()
    for p in ("hide_render", "hide_viewport"): key(o, p, {0: False, 12: True}, interp="CONSTANT")


@case("anim_material_color", "animation", [F("motion_value", {"0": [1, 0, 0], "0.5": [.5, 0, .5], "1": [0, 0, 1]}, "Part", source="mat", key="base", tol=.002)], ("0", "0.5", "1"), gltf=SCN)
def _():
    rng(0, 24); o = tet(); m, t, b = principled("M"); o.data.materials.append(m); s = b.inputs["Base Color"]
    for f, v in ((0, (1, 0, 0, 1)), (24, (0, 0, 1, 1))): s.default_value = v; s.keyframe_insert("default_value", frame=f)
    for c in curves(t):
        for kp in c.keyframe_points: kp.interpolation = "LINEAR"


@case("anim_camera_lens", "animation", [F("motion_value", {"0": _f(36, 35), "1": _f(36, 70)}, source="cameras", key="hfov", tol=.01)], ("0", "1"), gltf=SCN, note="a zoom from 35 to 70 mm")
def _(): res(1920, 1080); rng(0, 24); o = cam(lens=35); key(o.data, "lens", {0: 35, 24: 70})


@case("anim_light_energy", "animation", [F("motion_value", {"0": 0.0, "1": 100.0}, source="lights", key="strength", tol=.01, native_only=True)], ("0", "1"), gltf=SCN)
def _(): rng(0, 24); o = lamp("POINT"); key(o.data, "energy", {0: 0, 24: 100})


@case("anim_shape_key", "animation", [F("motion", {t: [[0, 0, 0], [1, 0, 0], [0, 2, 0], [0, 0, 3 + 2 * float(t)]] for t in TM}, "Part")], TM, gltf=dict(SCN, export_apply=False))
def _():
    rng(0, 24); o = tet(); o.shape_key_add(name="Basis"); k = o.shape_key_add(name="Up"); k.data[3].co = (0, 0, 5); 
    for f, v in ((0, 0), (24, 1)): k.value = v; k.keyframe_insert("value", frame=f)
    for c in curves(o.data.shape_keys):
        for kp in c.keyframe_points: kp.interpolation = "LINEAR"


@case("anim_modifier_deform", "animation", [F("motion", {t: pts(T(0, 0, 2 * float(t))) for t in TM}, "Part")], TM, gltf=SCN, note="a Displace modifier lifts the whole part")
def _():
    rng(0, 24); o = tet(); m = o.modifiers.new("D", "DISPLACE"); m.direction = "Z"; m.mid_level = 0; m.strength = 0
    for f, v in ((0, 0), (24, 2)): m.strength = v; m.keyframe_insert("strength", frame=f)
    for c in curves(o):
        for kp in c.keyframe_points: kp.interpolation = "LINEAR"


def arm():
    import bpy
    a = bpy.data.armatures.new("Arm"); o = bpy.data.objects.new("Arm", a); bpy.context.scene.collection.objects.link(o); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); b = a.edit_bones.new("Bone"); b.head = (0, 0, 0); b.tail = (0, 0, 1); b.roll = 0; bpy.ops.object.mode_set(mode="OBJECT")
    p = o.pose.bones["Bone"]; p.rotation_mode = "XYZ"
    for f, v in ((0, 0), (24, 90)): p.rotation_euler = (0, math.radians(v), 0); p.keyframe_insert("rotation_euler", frame=f)
    for c in curves(o):
        for kp in c.keyframe_points: kp.interpolation = "LINEAR"
    return o


@case("anim_skin", "animation", [F("motion", mv(lambda t: R(Z, 90 * t)), "Part")], TM, gltf=dict(SCN, export_apply=False), note="a skinned part, bone twists 90 degrees")
def _():
    rng(0, 24); a = arm(); o = tet(); o.parent = a; g = o.vertex_groups.new(name="Bone"); g.add([0, 1, 2, 3], 1, "REPLACE"); o.modifiers.new("A", "ARMATURE").object = a


@case("anim_bone_parent", "animation", [F("motion", mv(lambda t: R(Z, 90 * t) @ T(2, 0, 0)), "Part")], TM, gltf=SCN, note="a rigid part parented to a bone")
def _():
    a = arm(); rng(0, 24); o = tet(); o.parent = a; o.parent_type = "BONE"; o.parent_bone = "Bone"
    import bpy
    bpy.context.scene.frame_set(0); bpy.context.view_layer.update(); o.matrix_world = mat4(T(2, 0, 0))


# two clips on one timeline, the glTF way of shipping several actions
def solo(names):
    def select(c):
        import bpy
        for o in bpy.data.objects:
            if o.animation_data:
                o.animation_data.action = None
                for t in o.animation_data.nla_tracks: t.mute = c is not None and t.name != c
        return True
    return select


def two_clips(constraint):
    import bpy
    rng(0, 24); door = tet("Door"); lid = tet("Lid"); lid.location = (0, 9, 0); objs = [(door, "Open", (0, 0, 90)), (lid, "Lift", (45, 0, 0))]
    for o, n, r in objs:
        key(o, "rotation_euler", {0: (0, 0, 0), 24: tuple(math.radians(v) for v in r)}); a = o.animation_data.action; a.name = n; o.animation_data.action = None
        t = o.animation_data.nla_tracks.new(); t.name = n; t.strips.new(n, 0, a)
    for q, o in (("Pull", door), ("Knob", lid)):
        p = tet(q); p.location = (1, 0, 0)
        if constraint: c = p.constraints.new("CHILD_OF"); c.target = o; clear_inverse(c)
        else: p.parent = o


_cl = [F("motion", mv(lambda t: R(Z, 90 * t)), "Door", clip="Open"), F("motion", mv(lambda t: R(Z, 90 * t) @ T(1, 0, 0)), "Pull", clip="Open"),
       F("motion", mv(lambda t: T(0, 9, 0) @ R(X, 45 * t)), "Lid", clip="Lift"), F("motion", mv(lambda t: T(0, 9, 0) @ R(X, 45 * t) @ T(1, 0, 0)), "Knob", clip="Lift")]
NLA = dict(export_animation_mode="NLA_TRACKS")
case("clips_parented", "animation clips", _cl, TM, clips=("Open", "Lift"), gltf=NLA, select=solo, formats=("gltf",), note="two clips, small parts held by parenting")(lambda: two_clips(False))
case("clips_constrained", "animation clips", _cl, TM, clips=("Open", "Lift"), gltf=NLA, select=solo, formats=("gltf",), note="two clips, small parts held by Child Of")(lambda: two_clips(True))


# ---------------------------------------------------------------- references and data
@case("ref_linked_library", "references", [F("points", pts(T(3, 0, 0)) + pts(T(3, 5, 0)), "Part"), F("sharing", 1, "Part")], note="an asset linked from another .blend, placed twice")
def _():
    import bpy
    p = os.path.join(bpy.app.tempdir, "lib.blend"); c = bpy.data.collections.new("Asset"); o = tet("Part", coll=False); c.objects.link(o)
    bpy.data.libraries.write(p, {c}); bpy.data.collections.remove(c); me = o.data; bpy.data.objects.remove(o); bpy.data.meshes.remove(me)
    with bpy.data.libraries.load(p, link=True) as (a, b): b.collections = ["Asset"]
    for k, y in enumerate((0, 5)): e = empty(f"Use{k}"); e.instance_type = "COLLECTION"; e.instance_collection = b.collections[0]; e.location = (3, y, 0)


@case("data_custom_properties", "metadata", [F("prop", 7, key="count"), F("prop", 2.5, key="gap"), F("prop", "oak", key="wood"), F("prop", [1, 2, 3], key="grid"), F("prop", True, key="fire_rated")])
def _():
    o = tet(); o["count"] = 7; o["gap"] = 2.5; o["wood"] = "oak"; o["grid"] = [1.0, 2.0, 3.0]; o["fire_rated"] = True


@case("data_names", "metadata", [F("name", "Door.L 1"), F("name", "Étagère")], note="names with a dot, a space and accents")
def _(): tet("Door.L 1"); tet("Étagère").location = (3, 0, 0)
