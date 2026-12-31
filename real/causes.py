"""python causes.py OUTDIR --blender PATH --adobe PREFIX. Repeats, in files of a few triangles, each frequent cause of loss found in the public files."""
import argparse, csv, json, os, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(H)]
import read_gltf, read_usd, run
USD = '''#usda 1.0
(
    defaultPrim = "r"
    upAxis = "Z"
    metersPerUnit = 1
)
def Xform "r" {
  def Mesh "m" ( prepend apiSchemas = ["MaterialBindingAPI"] ) {
    int[] faceVertexCounts = [3]
    int[] faceVertexIndices = [0, 1, 2]
    point3f[] points = [(0,0,0), (1,0,0), (0,1,0)]
    uniform token subdivisionScheme = "none"
    texCoord2f[] primvars:st = [(0,0), (1,0), (0,1)] ( interpolation = "vertex" )
    rel material:binding = </r/mat>
  }
  def Material "mat" {
    token outputs:surface.connect = </r/mat/p.outputs:surface>
    %s
    def Shader "p" {
      uniform token info:id = "UsdPreviewSurface"
    color3f inputs:diffuseColor.connect = </r/mat/t.outputs:rgb>
    token outputs:surface
    }
    def Shader "t" {
      uniform token info:id = "UsdUVTexture"
    asset inputs:file = @./p.png@
    float2 inputs:st.connect = </r/mat/s.outputs:result>
    float3 outputs:rgb
    }
    def Shader "s" {
      uniform token info:id = "UsdPrimvarReader_float2"
    string inputs:varname = "st"
    float2 outputs:result
    }
    %s
  }
}
'''


X = 'token outputs:mtlx:surface.connect = </r/mat/x.outputs:out>'
NODE = """def Shader "x" {
      uniform token info:id = "%s"
      %s
      token outputs:out
    }
    def Shader "i" {
      uniform token info:id = "ND_image_color4"
      asset inputs:file = @./p.png@
      color4f outputs:out
    }
    def Shader "c" {
      uniform token info:id = "ND_convert_color4_color3"
      color4f inputs:in.connect = </r/mat/i.outputs:out>
      color3f outputs:out
    }
    def Shader "d" {
      uniform token info:id = "ND_image_color3"
      asset inputs:file = @./p.png@
      color3f outputs:out
    }"""
MTLX = {"preview surface alone": ("", ""),       # every MaterialX version shows the same picture as the preview surface beside it
        "beside it, Standard Surface": (X, NODE % ("ND_standard_surface_surfaceshader", "float inputs:base = 1\n      color3f inputs:base_color.connect = </r/mat/d.outputs:out>")),
        "beside it, OpenPBR with the picture wired directly": (X, NODE % ("ND_open_pbr_surface_surfaceshader", "color3f inputs:base_color.connect = </r/mat/d.outputs:out>")),
        "beside it, OpenPBR with a colour conversion node": (X, NODE % ("ND_open_pbr_surface_surfaceshader", "color3f inputs:base_color.connect = </r/mat/c.outputs:out>"))}


def z(d): return [round(sum(p[2] for p in f["p"]) / 3, 3) for o in d["frames"]["0"]["objects"] if o["visible"] for f in o["faces"]]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--blender", required=True); ap.add_argument("--adobe", required=True); a = ap.parse_args(); d = a.out; os.makedirs(d, exist_ok=True); rows = []
    q = subprocess.run([a.blender, "-b", "--factory-startup", "--disable-autoexec", "-P", os.path.join(H, "causes_blender.py"), "--", d], capture_output=True, text=True); assert "Error" not in q.stdout + q.stderr, q.stdout[-900:] + q.stderr[-900:]
    def add(n, route, want, got, log=""): rows.append(dict(cause=n, route=route, expected=want, found=got, kept=want == got, messages=" | ".join(run.signals(log))[:200]))
    for n, want in (("shape_key_held", [2.0]), ("pose_held", [2.0]), ("pose_held_option", [2.0]), ("hidden_part", [0.0]), ("hidden_part_option", [0.0]), ("excluded_collection", [0.0]), ("excluded_collection_option", [0.0]), ("modifier", [0.0] * 3), ("modifier_option", [0.0] * 3)):
        for r, e in ((read_gltf, "glb"), (read_usd, "usdc")):
            if "option" in n and e == "usdc": continue
            if e == "usdc": add(n, "Blender to USD, animation on", want, z(r.read(f"{d}/{n}_animation.usdc", ["0"])))
            add(n, "Blender to " + ("glTF" if e == "glb" else "USD"), want, z(r.read(f"{d}/{n}.{e}", ["0"])))
    import struct, zlib
    ch = lambda t, b: struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b)); open(f"{d}/p.png", "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(b"\0\xff\0\0")) + ch(b"IEND", b""))
    for q, (n, x) in enumerate(MTLX.items()):
        p = f"{d}/material{q}.usda"; open(p, "w").write(USD % x); rc, log = run.adobe(a.adobe, p, p[:-5] + ".glb")
        add(n, "Adobe USD to glTF, picture", True, read_gltf.read(p[:-5] + ".glb", ["0"])["frames"]["0"]["objects"][0]["faces"][0]["mat"]["base_tex"], log)
    for q, (n, c) in enumerate((("OpenPBR glow colour black, strength 0", "0, 0, 0"), ("OpenPBR glow colour white, strength 0", "1, 1, 1"))):
        p = f"{d}/glow{q}.usda"; open(p, "w").write((USD % (X, NODE % ("ND_open_pbr_surface_surfaceshader", f"color3f inputs:emission_color = ({c})\n      float inputs:emission_luminance = 0"))).replace("token outputs:surface.connect = </r/mat/p.outputs:surface>", "")); rc, log = run.adobe(a.adobe, p, p[:-5] + ".glb")
        add(n, "Adobe USD to glTF, glow", [0.0] * 3, [float(v) for v in read_gltf.read(p[:-5] + ".glb", ["0"])["frames"]["0"]["objects"][0]["faces"][0]["mat"]["emission"]], log)
    for n, c in (("light with colour white", dict(color=[1, 1, 1])), ("light with no colour given", {})):
        p = f"{d}/light{len(c)}.gltf"; json.dump(dict(asset=dict(version="2.0"), extensionsUsed=["KHR_lights_punctual"], extensions=dict(KHR_lights_punctual=dict(lights=[dict(type="point", intensity=10, **c)])), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(name="l", extensions=dict(KHR_lights_punctual=dict(light=0)))]), open(p, "w"))
        rc, log = run.adobe(a.adobe, p, p[:-5] + ".usdc"); add(n, "Adobe glTF to USD, light colour", [1.0] * 3, [round(float(v), 3) for v in read_usd.read(p[:-5] + ".usdc", ["0"])["frames"]["0"]["lights"][0]["color"]], log)
    import base64
    tri = base64.b64encode(struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)).decode()
    for n, m, want in (("half covered by alpha", dict(alphaMode="BLEND", pbrMetallicRoughness=dict(baseColorFactor=[1, 1, 1, .5])), .5), ("clear glass by transmission", dict(extensions=dict(KHR_materials_transmission=dict(transmissionFactor=1))), 1.0)):
        p = f"{d}/glass{int(want == 1)}.gltf"; json.dump(dict(asset=dict(version="2.0"), extensionsUsed=["KHR_materials_transmission"], scene=0, scenes=[dict(nodes=[0])], nodes=[dict(name="g", mesh=0)], materials=[m], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0), material=0)])],
            buffers=[dict(byteLength=36, uri="data:application/octet-stream;base64," + tri)], bufferViews=[dict(buffer=0, byteLength=36)], accessors=[dict(bufferView=0, componentType=5126, count=3, type="VEC3", min=[0, 0, 0], max=[1, 1, 0])]), open(p, "w"))
        rc, log = run.adobe(a.adobe, p, p[:-5] + ".usdc"); add(n, "Adobe glTF to USD, light let through by the preview surface", want, round(read_usd.read(p[:-5] + ".usdc", ["0"])["frames"]["0"]["objects"][0]["faces"][0]["mat"]["see_preview"], 3), log)
    with open(f"{d}/causes.csv", "w", newline="") as fh: w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
    for r in rows: print(r)
