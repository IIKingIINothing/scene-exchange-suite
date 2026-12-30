"""blender -b --factory-startup -P ortho_camera.py
A USD orthographic camera 6 units wide (horizontalAperture 60, in tenths of a unit) imported into Blender."""
import os, tempfile, bpy
f = os.path.join(tempfile.mkdtemp(), "cam.usda")
open(f, "w").write('#usda 1.0\n(\n    metersPerUnit = 1\n    upAxis = "Z"\n)\ndef Camera "Cam"\n{\n    token projection = "orthographic"\n    float horizontalAperture = 60\n    float verticalAperture = 33.75\n}\n')
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.wm.usd_import(filepath=f)
print("RESULT", bpy.app.version_string, "expected width 6, Blender ortho_scale", next(o for o in bpy.data.objects if o.type == "CAMERA").data.ortho_scale)
