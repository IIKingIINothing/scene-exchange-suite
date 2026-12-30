"""blender -b --factory-startup -P uv_mapping_node.py
A cube with an image texture, a UV Map node and a Mapping node, exported to USD with default settings."""
import os, re, tempfile, bpy
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.mesh.primitive_cube_add(); m = bpy.data.materials.new("M"); bpy.context.object.data.materials.append(m); t = m.node_tree; N = t.nodes
b = next(n for n in N if n.type == "BSDF_PRINCIPLED"); i = N.new("ShaderNodeTexImage"); i.image = bpy.data.images.new("I", 4, 4); u = N.new("ShaderNodeUVMap"); u.uv_map = "UVMap"; p = N.new("ShaderNodeMapping")
t.links.new(u.outputs[0], p.inputs[0]); t.links.new(p.outputs[0], i.inputs[0]); t.links.new(i.outputs[0], b.inputs["Base Color"])
f = os.path.join(tempfile.mkdtemp(), "cube.usda"); bpy.ops.wm.usd_export(filepath=f); s = open(f).read()
print("RESULT", bpy.app.version_string, "mesh has", re.findall(r"primvars:(\w+) =", s), "texture reads", re.findall(r'varname = "(\w+)"', s))
