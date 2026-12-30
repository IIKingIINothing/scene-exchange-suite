"""blender -b --factory-startup -P duplicate_instances.py
Three instances from Instance on Points. USD export with animation and instancing on writes a point instancer and three separate instances."""
import os, tempfile, bpy
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.mesh.primitive_cube_add(); seed = bpy.context.object; seed.name = "Seed"; bpy.context.scene.collection.objects.unlink(seed)
    bpy.ops.mesh.primitive_plane_add(); h = bpy.context.object; h.name = "Scatter"; g = bpy.data.node_groups.new("G", "GeometryNodeTree"); g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry"); n, l = g.nodes, g.links
    a = n.new("GeometryNodeMeshLine"); a.inputs["Count"].default_value = 3; a.inputs["Offset"].default_value = (5, 0, 0); i = n.new("GeometryNodeInstanceOnPoints"); o = n.new("GeometryNodeObjectInfo"); o.inputs[0].default_value = seed; o.inputs["As Instance"].default_value = True
    e = n.new("NodeGroupOutput"); l.new(a.outputs[0], i.inputs["Points"]); l.new(o.outputs["Geometry"], i.inputs["Instance"]); l.new(i.outputs[0], e.inputs[0]); h.modifiers.new("GN", "NODES").node_group = g
for anim in (False, True):
    build(); f = os.path.join(tempfile.mkdtemp(), "x.usda"); bpy.ops.wm.usd_export(filepath=f, export_animation=anim, use_instancing=True); s = open(f).read()
    print("RESULT", bpy.app.version_string, "animation", anim, "| point instancers", s.count("def PointInstancer"), "| placed copies drawn as well", s.count("references = </root/prototypes/"))
