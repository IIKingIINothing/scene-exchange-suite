"""Runs inside Blender for render_check.py. Takes one JSON argument: file, out (a PNG), and if wanted export (a glb to write first), frame (the box to look at), samples, size.
Renders with Cycles under one fixed light, floor and camera, so that a source and its copy can be compared pixel by pixel."""
import json, math, sys
import bpy
from mathutils import Vector
J = json.loads(sys.argv[sys.argv.index("--") + 1]); f = J["file"]
if f.endswith(".blend"): bpy.ops.wm.open_mainfile(filepath=f, use_scripts=False)
else: bpy.ops.wm.read_factory_settings(use_empty=True); (bpy.ops.import_scene.gltf if f.endswith((".glb", ".gltf")) else bpy.ops.wm.usd_import)(filepath=f)
if J.get("export"): bpy.ops.export_scene.gltf(filepath=J["export"], export_apply=True, use_visible=True, export_rest_position_armature=False)
sc = bpy.context.scene
for o in list(bpy.data.objects):
    if o.type in ("LIGHT", "CAMERA"): bpy.data.objects.remove(o)
bpy.context.view_layer.update(); lo = Vector((1e9,) * 3); hi = -lo
for i in bpy.context.evaluated_depsgraph_get().object_instances:
    if i.object.type in ("MESH", "CURVE") and not i.object.hide_render:
        for c in i.object.bound_box: p = i.matrix_world @ Vector(c); lo = Vector(map(min, lo, p)); hi = Vector(map(max, hi, p))
if J.get("frame"): lo, hi = map(Vector, J["frame"])
print("FRAME", json.dumps([list(lo), list(hi)])); c = (lo + hi) / 2; r = (hi - lo).length / 2
def toward(az, el): a, e = math.radians(az), math.radians(el); return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
cd = bpy.data.cameras.new("view"); cam = bpy.data.objects.new("view", cd); sc.collection.objects.link(cam); d = toward(-35, 18); cd.lens = 70; cam.location = c + d * r * 4.4; cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler(); cd.clip_start = r * .01; cd.clip_end = r * 200
bpy.ops.mesh.primitive_plane_add(size=r * 60, location=(c.x, c.y, lo.z - r * .002)); m = bpy.data.materials.new("floor"); b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (.55, .55, .55, 1); b.inputs["Roughness"].default_value = .9; bpy.context.object.data.materials.append(m)
for energy, az, el, soft in ((3.2, -60, 48, .25), (.9, 50, 30, 1.0)):
    l = bpy.data.lights.new("sun", "SUN"); l.energy = energy; l.angle = soft; o = bpy.data.objects.new("sun", l); sc.collection.objects.link(o); o.rotation_euler = (-toward(az, el)).to_track_quat("-Z", "Y").to_euler()
w = bpy.data.worlds.new("sky"); g = w.node_tree.nodes["Background"]; g.inputs[0].default_value = (1, 1, 1, 1); g.inputs[1].default_value = .45; sc.world = w
R = sc.render; sc.camera = cam; R.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = J.get("samples", 16); sc.cycles.use_denoising = True; R.use_compositing = R.use_sequencer = R.use_border = R.film_transparent = False; R.resolution_x = R.resolution_y = J.get("size", 320); R.resolution_percentage = 100
R.image_settings.file_format = "PNG"; R.image_settings.color_mode = "RGB"; v = sc.view_settings; v.view_transform = "Standard"; v.look = "None"; v.exposure = -.3; v.gamma = 1; R.filepath = J["out"]; bpy.ops.render.render(write_still=True)
