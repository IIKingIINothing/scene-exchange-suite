"""blender -b --factory-startup -P repro/mixed_shaders.py
A flat square with one picture that holds colour and opacity, wired in six ways that look right in Blender. Each is read from the scene, exported to glTF and USD, and the files are searched for the same values.
Plain works in both. Opacity made by mixing in a Transparent shader is dropped by both exporters, and so is a Translucent shader. A main shader inside a node group reaches glTF and leaves USD with no surface at all. Nothing is announced."""
import json, os, struct, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.argv = sys.argv[:1] + ["--", "none", "x", "x", "x"]
import bpy, dump_blender as D


def build(opacity, group, leaf):
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.mesh.primitive_plane_add(); im = bpy.data.images.new("Leaf", 4, 4, alpha=True); im.pixels = [.1, .6, .1, .5] * 16; im.pack()
    ma = bpy.data.materials.new("Leaf"); bpy.context.object.data.materials.append(ma); t = ma.node_tree; t.nodes.clear(); tex = t.nodes.new("ShaderNodeTexImage"); tex.image = im; out = t.nodes.new("ShaderNodeOutputMaterial"); I, i = t, {}
    if group:
        I = bpy.data.node_groups.new("Leaf shader", "ShaderNodeTree"); I.interface.new_socket("Colour", in_out="INPUT", socket_type="NodeSocketColor"); I.interface.new_socket("Opacity", in_out="INPUT", socket_type="NodeSocketFloat"); I.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
        g = t.nodes.new("ShaderNodeGroup"); g.node_tree = I; t.links.new(tex.outputs["Color"], g.inputs["Colour"]); t.links.new(tex.outputs["Alpha"], g.inputs["Opacity"]); t.links.new(g.outputs[0], out.inputs["Surface"]); gi = I.nodes.new("NodeGroupInput"); end = I.nodes.new("NodeGroupOutput").inputs[0]; i = dict(c=gi.outputs["Colour"], a=gi.outputs["Opacity"])
    else: end = out.inputs["Surface"]; i = dict(c=tex.outputs["Color"], a=tex.outputs["Alpha"])
    p = I.nodes.new("ShaderNodeBsdfPrincipled"); I.links.new(i["c"], p.inputs["Base Color"]); last = p.outputs[0]
    if opacity == "input": I.links.new(i["a"], p.inputs["Alpha"])
    if leaf: x = I.nodes.new("ShaderNodeBsdfTranslucent"); a = I.nodes.new("ShaderNodeAddShader"); I.links.new(last, a.inputs[0]); I.links.new(x.outputs[0], a.inputs[1]); last = a.outputs[0]
    if opacity == "mixed": x = I.nodes.new("ShaderNodeBsdfTransparent"); a = I.nodes.new("ShaderNodeMixShader"); I.links.new(i["a"], a.inputs[0]); I.links.new(x.outputs[0], a.inputs[1]); I.links.new(last, a.inputs[2]); last = a.outputs[0]
    I.links.new(last, end); return ma


d = tempfile.mkdtemp(); print(bpy.app.version_string, flush=True)
for name, k in dict(plain=("input", False, False), mixed=("mixed", False, False), grouped=("input", True, False), grouped_mixed=("mixed", True, False), leaf=("input", False, True), leaf_mixed=("mixed", False, True)).items():
    m = D.material(build(*k)); assert m["base_tex"] and m["alpha_tex"] and (m.get("translucent") == 1.0) == k[2], (name, m)      # the reader sees all of it, however it is wired
    bpy.context.view_layer.update(); g, u = os.path.join(d, name + ".glb"), os.path.join(d, name + ".usda"); bpy.ops.export_scene.gltf(filepath=g); bpy.ops.wm.usd_export(filepath=u)
    b = open(g, "rb").read(); j = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]])["materials"][0]; s = open(u).read()
    print(f"RESULT {name:14} glTF: colour picture {'baseColorTexture' in j['pbrMetallicRoughness']}, opacity {j.get('alphaMode', 'OPAQUE') != 'OPAQUE'}, light through {'KHR_materials_diffuse_transmission' in j.get('extensions', {})} | USD: surface {'outputs:surface.connect' in s}, colour picture {'diffuseColor.connect' in s}, opacity {'opacity.connect' in s}", flush=True)
