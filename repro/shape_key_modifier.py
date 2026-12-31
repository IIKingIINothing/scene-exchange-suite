"""blender -b --factory-startup -P repro/shape_key_modifier.py
A shape key that moves one corner 2 m, on a part with no modifier, an Array or an Armature, exported to glTF with Apply Modifiers off and on.
Says whether the file holds a morph target, and whether Blender can read the file back."""
import json, os, struct, sys, tempfile, bpy


def build(modifier):
    bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene; s.frame_start, s.frame_end = 0, 24
    me = bpy.data.meshes.new("M"); me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 2, 0), (0, 0, 3)], [], [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]); o = bpy.data.objects.new("Part", me); s.collection.objects.link(o)
    o.shape_key_add(name="Basis"); k = o.shape_key_add(name="Up"); k.data[3].co = (0, 0, 5)
    for f, v in ((0, 0), (24, 1)): k.value = v; k.keyframe_insert("value", frame=f)
    if modifier == "Array": m = o.modifiers.new("Array", "ARRAY"); m.count = 2
    if modifier == "Armature":
        rig = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig")); s.collection.objects.link(rig); bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
        b = rig.data.edit_bones.new("Bone"); b.head, b.tail = (0, 0, 0), (0, 0, 1); bpy.ops.object.mode_set(mode="OBJECT")
        o.vertex_groups.new(name="Bone").add([0, 1, 2, 3], 1, "REPLACE"); o.parent = rig; o.modifiers.new("Armature", "ARMATURE").object = rig


for modifier in ("none", "Array", "Armature"):
    for apply in (False, True):
        build(modifier); f = os.path.join(tempfile.mkdtemp(), "x.glb"); bpy.ops.export_scene.gltf(filepath=f, export_apply=apply)
        b = open(f, "rb").read(); g = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]]); prim = next(m for m in g["meshes"] if m["name"] == "M")["primitives"][0]
        curve = any(c["target"]["path"] == "weights" for a in g.get("animations", []) for c in a["channels"])
        bpy.ops.wm.read_factory_settings(use_empty=True)
        try: bpy.ops.import_scene.gltf(filepath=f); back = "reads back"
        except Exception as e: back = "import fails: " + next((l for l in str(e).splitlines() if "Error" in l and "Traceback" not in l), type(e).__name__)[:120]
        print("RESULT", bpy.app.version_string, "| modifier", modifier, "| Apply Modifiers", apply, "| morph target", "targets" in prim, "| weights animated", curve, "| corners", g["accessors"][prim["attributes"]["POSITION"]]["count"], "|", back)
