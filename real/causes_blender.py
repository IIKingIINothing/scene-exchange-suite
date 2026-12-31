"""Runs inside Blender: small scenes, each holding one cause of loss found in the public files. causes_blender.py -- OUTDIR"""
import bpy, os, sys
d = sys.argv[sys.argv.index("--") + 1]; os.makedirs(d, exist_ok=True)


def fresh(): bpy.ops.wm.read_factory_settings(use_empty=True)
def tri(n, z=0.0):
    m = bpy.data.meshes.new(n); m.from_pydata([(0, 0, z), (1, 0, z), (0, 1, z)], [], [(0, 1, 2)]); o = bpy.data.objects.new(n, m); bpy.context.collection.objects.link(o); return o
def out(n, **k):
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=f"{d}/{n}.glb", **k); bpy.ops.wm.usd_export(filepath=f"{d}/{n}.usdc"); bpy.ops.wm.usd_export(filepath=f"{d}/{n}_animation.usdc", export_animation=True)


fresh(); o = tri("key"); o.shape_key_add(name="Basis"); k = o.shape_key_add(name="up"); [setattr(p, "co", (p.co[0], p.co[1], 2)) for p in k.data]; k.value = 1.0; out("shape_key_held")
def rig():
    fresh(); o = tri("skin"); a = bpy.data.armatures.new("rig"); r = bpy.data.objects.new("rig", a); bpy.context.collection.objects.link(r); bpy.context.view_layer.objects.active = r
    bpy.ops.object.mode_set(mode="EDIT"); b = a.edit_bones.new("b"); b.head = (0, 0, 0); b.tail = (0, 0, 1); bpy.ops.object.mode_set(mode="OBJECT")
    o.vertex_groups.new(name="b").add([0, 1, 2], 1, "REPLACE"); o.modifiers.new("a", "ARMATURE").object = r; r.pose.bones["b"].location = (0, 2, 0)      # along the bone: 2 m up
rig(); out("pose_held"); rig(); out("pose_held_option", export_rest_position_armature=False)
fresh(); tri("shown"); tri("off", 5).hide_render = True; bpy.data.objects["off"].hide_viewport = True; out("hidden_part"); out("hidden_part_option", use_renderable=True)
def excluded():                                                    # a whole collection taken out of the view layer, as the public files do with their coarser versions
    fresh(); tri("shown"); c = bpy.data.collections.new("off"); bpy.context.scene.collection.children.link(c); o = tri("off", 5); bpy.context.collection.objects.unlink(o); c.objects.link(o)
    bpy.context.view_layer.layer_collection.children["off"].exclude = True
excluded(); out("excluded_collection"); excluded(); out("excluded_collection_option", use_visible=True)
fresh(); o = tri("mod"); o.modifiers.new("a", "ARRAY").count = 3; out("modifier"); out("modifier_option", export_apply=True)
