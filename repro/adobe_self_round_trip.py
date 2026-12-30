"""python adobe_self_round_trip.py WORKDIR, with the Python and plugins of README "Second application".
Shows two faults of a converter that a round trip through the same converter hides."""
import json, os, struct, sys
from pxr import Usd, UsdGeom
W = sys.argv[1]; os.makedirs(W, exist_ok=True); P = lambda n: os.path.join(W, n)


def glb(p): b = open(p, "rb").read(); return json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]])
def last_key(j): return max(a["max"][0] for a in j["accessors"] if a.get("name") == "times")


HEAD = '#usda 1.0\n(\n    defaultPrim = "World"\n    metersPerUnit = 1\n    upAxis = "Y"\n    timeCodesPerSecond = 24\n    startTimeCode = 0\n    endTimeCode = 48\n)\n'
open(P("hand.usda"), "w").write(HEAD + '''def Xform "World"
{
    def Camera "Cam"
    {
        token projection = "orthographic"
        float horizontalAperture = 60
        float verticalAperture = 60
    }
    def Xform "Part"
    {
        double3 xformOp:translate.timeSamples = { 0: (0, 0, 0), 48: (4, 0, 0) }
        uniform token[] xformOpOrder = ["xformOp:translate"]
        def Mesh "Geo"
        {
            int[] faceVertexCounts = [3]
            int[] faceVertexIndices = [0, 1, 2]
            point3f[] points = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        }
    }
}
''')
Usd.Stage.Open(P("hand.usda")).Export(P("one.glb")); a = glb(P("one.glb"))
print("USD to glTF     view width: expected 6 m, got", 2 * a["cameras"][0]["orthographic"]["xmag"], "   clip: expected 2 s, got", last_key(a), "s")
Usd.Stage.Open(P("one.glb")).Export(P("two.usda")); s = Usd.Stage.Open(P("two.usda"))
cam = next(UsdGeom.Camera(p) for p in s.Traverse() if p.IsA(UsdGeom.Camera)); w = cam.GetHorizontalApertureAttr().Get() / 10
print("and back to USD view width:", w, "m, which equals the start, though the glTF file in the middle was wrong")
g = dict(asset=dict(version="2.0"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(name="Cam", camera=0)], cameras=[dict(type="orthographic", orthographic=dict(xmag=3, ymag=3, znear=.1, zfar=100))])
json.dump(g, open(P("hand.gltf"), "w")); Usd.Stage.Open(P("hand.gltf")).Export(P("three.usda")); s = Usd.Stage.Open(P("three.usda"))
print("glTF to USD     view width: expected 6 m, got", next(UsdGeom.Camera(p) for p in s.Traverse() if p.IsA(UsdGeom.Camera)).GetHorizontalApertureAttr().Get() / 10)
