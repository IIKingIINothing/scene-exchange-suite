"""convert_adobe.py IN OUT. Runs inside a Python whose OpenUSD has Adobe's USD-Fileformat-plugins on PXR_PLUGINPATH_NAME."""
import os, sys
from pxr import Usd
src, dst = sys.argv[1:3]; gltf = src.endswith((".glb", ".gltf"))
stage = Usd.Stage.Open(src + (f":SDF_FORMAT_ARGS:assetsPath={os.path.dirname(os.path.abspath(dst))}" if gltf else ""))
if not stage or not stage.Export(dst): sys.exit("conversion refused")
