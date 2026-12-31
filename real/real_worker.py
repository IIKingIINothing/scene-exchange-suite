"""Runs inside Blender for real files. import FILE OUT TIMES [BACK], or export BLEND OUTDIR NAME [options]: dumps the scene and writes default and full exports."""
import os, pickle, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
a = sys.argv[sys.argv.index("--") + 1:]; sys.argv = sys.argv[:sys.argv.index("--")] + ["--", "none", "x", "x", "x"]
import bpy, dump_blender as D
src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "worker.py")).read().split("\na = sys.argv")[0]; W = {"__file__": os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "worker.py")}; exec(src, W)
if a[0] == "import":
    W["fresh"](); log, err = W["imp"](a[1]); r = dict(log=log, error=err, back=W["safe"](lambda: D.dump(a[3].split(","))))
    if len(a) > 4:                                                  # and back: the scene as imported goes out again in its first format, every preserving option on
        op, full = (bpy.ops.wm.usd_export, W["FULL_USD"]) if a[4].endswith(".usdc") else (bpy.ops.export_scene.gltf, W["FULL_GLTF"]); r["log2"], r["error2"] = W["quiet"](lambda: op(filepath=a[4], **W["supported"](op, full)[0]))
    pickle.dump(r, open(a[2], "wb"))
else:
    bpy.ops.wm.open_mainfile(filepath=a[1], use_scripts=False); sc = bpy.context.scene; t = f"{sc.frame_start / (sc.render.fps / sc.render.fps_base):.6f}"
    def viewport():                                                 # as shown on screen: parts switched off with the eye icon do not show, though they render
        dg = bpy.context.evaluated_depsgraph_get(); own, copied = set(), set()
        for i in dg.object_instances: (copied if i.is_instance else own).add(i.object.original.name)
        off = {n for n in own - copied if not bpy.data.objects[n].visible_get()}; q = D.dump([t])
        for f in q["frames"].values():
            for o in f["objects"]: o["visible"] = o["visible"] and o["name"] not in off
        return q
    r = dict(time=t, native=W["safe"](viewport), runs={})
    def layers(l):
        l.hide_viewport = False; l.collection.hide_viewport = l.collection.hide_render
        for k in l.children: layers(k)
    def rendered():                                                 # the same scene as the renderer sees it: its own switches for objects, collections and modifiers
        layers(bpy.context.view_layer.layer_collection)
        for o in bpy.context.view_layer.objects:
            o.hide_viewport = o.hide_render; o.hide_set(False)
            for m in o.modifiers:
                m.show_viewport = m.show_render
                if m.type in ("SUBSURF", "MULTIRES"): m.levels = m.render_levels
        return D.dump([t])
    r["rendered"] = W["safe"](rendered); bpy.ops.wm.open_mainfile(filepath=a[1], use_scripts=False); bpy.context.scene.frame_set(bpy.context.scene.frame_start)
    r["mapping_nodes"] = sum(n.type == "MAPPING" and any(l.to_node.type == "TEX_IMAGE" for l in n.outputs[0].links) for m in bpy.data.materials if m.node_tree for n in m.node_tree.nodes)
    r["modifiers"] = sorted({m.type for o in bpy.data.objects for m in o.modifiers})
    for fmt, op, ext, full in (("gltf", bpy.ops.export_scene.gltf, "glb", W["FULL_GLTF"]), ("usd", bpy.ops.wm.usd_export, "usdc", W["FULL_USD"])):
        ONE = dict(apply=dict(export_apply=True), visible=dict(use_visible=True), pose=dict(export_rest_position_armature=False)) if fmt == "gltf" else dict(animation=dict(export_animation=True), instancing=dict(use_instancing=True))
        for prof in ("default", "full") if len(a) < 5 else ("default", "apply", "visible", "pose", "apply+visible", "apply+pose", "apply+visible+pose") if fmt == "gltf" else ("default", "animation", "instancing", "animation+instancing"):
            p = os.path.join(a[2], f"{a[3]}.{prof}.{ext}"); kw = full if prof == "full" else {k: v for o in prof.split("+") if o in ONE for k, v in ONE[o].items()}; kw = W["supported"](op, kw)[0]
            log, err = W["quiet"](lambda: op(filepath=p, **kw)); r["runs"][f"{fmt}.{prof}"] = dict(file=p if os.path.exists(p) else None, log=log, error=err)
    pickle.dump(r, open(os.path.join(a[2], a[3] + ".pkl"), "wb"))
