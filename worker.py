"""Runs inside Blender. Export mode: build, native control, export, re-import. Import mode: import a reference file."""
import json, os, sys, tempfile, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import dump_blender as D

FULL_GLTF = dict(export_cameras=True, export_lights=True, export_extras=True, export_apply=True, export_attributes=True, export_gn_mesh=True,
                 export_gpu_instances=True, export_bake_animation=True, export_pointer_animation=True, export_convert_animation_pointer=True)
FULL_USD = dict(export_animation=True, use_instancing=True)


def quiet(fn):
    """Run an operator and return everything it printed, Python and C alike."""
    sys.stdout.flush(); sys.stderr.flush(); a, b = os.dup(1), os.dup(2); f = tempfile.TemporaryFile(); os.dup2(f.fileno(), 1); os.dup2(f.fileno(), 2); err = None
    try: r = fn(); err = None if r == {"FINISHED"} else f"returned {r}"
    except Exception as e: err = f"{type(e).__name__}: {e}"
    finally: sys.stdout.flush(); sys.stderr.flush(); os.dup2(a, 1); os.dup2(b, 2)
    f.seek(0); return f.read().decode(errors="replace"), err


def imp(path):
    return quiet(lambda: bpy.ops.import_scene.gltf(filepath=path) if path.endswith((".glb", ".gltf")) else bpy.ops.wm.usd_import(filepath=path))


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True); u = bpy.context.scene.unit_settings; u.system = "METRIC"; u.scale_length = 1.0


def safe(fn):
    try: return fn()
    except Exception: return dict(error=traceback.format_exc())


def supported(op, kw):
    ok = {p.identifier for p in op.get_rna_type().properties}; return {k: v for k, v in kw.items() if k in ok}, sorted(set(kw) - ok)


def run_export(cid, out):
    import cases_export as C
    c = C.CASES[cid]; res = dict(case=cid, version=bpy.app.version_string, runs={})
    fresh(); c["build"](); bpy.context.view_layer.update(); sel = c["select"](c["clips"]) if c["select"] else None
    res["native"] = safe(lambda: D.dump(c["times"], c["clips"], sel))
    for fmt in c["formats"]:
        for prof in ("default", "fixed", "full", "workaround"):      # fixed: one set of options for every scene. full: the same with what this scene needs on top
            if prof == "workaround" and not c["fix"][fmt]: continue
            fresh(); c["build"](); bpy.context.view_layer.update()
            path = os.path.join(out, f"{cid}.{prof}." + ("glb" if fmt == "gltf" else "usdc")); op = bpy.ops.export_scene.gltf if fmt == "gltf" else bpy.ops.wm.usd_export
            kw = {} if prof == "default" else dict(FULL_GLTF if fmt == "gltf" else FULL_USD, **({} if prof == "fixed" else c[fmt])); kw.update(c["fix"][fmt] if prof == "workaround" else {}); kw, skipped = supported(op, kw)
            log, err = quiet(lambda: op(filepath=path, **kw)); r = dict(file=path if os.path.exists(path) else None, log=log, error=err, settings=kw, skipped=skipped)
            if r["file"]:
                q = bpy.context.scene.render; size = (q.resolution_x, q.resolution_y); fresh()
                r["import_log"], r["import_error"] = imp(path); q = bpy.context.scene.render; q.resolution_x, q.resolution_y = size      # picture shape is not part of either file
                r["back"] = safe(lambda: D.dump(c["times"]))
            res["runs"][f"{fmt}.{prof}"] = r
    return res


def run_import(path, times):
    fresh(); log, err = imp(path); return dict(file=path, version=bpy.app.version_string, log=log, error=err, back=safe(lambda: D.dump(times)))


a = sys.argv[sys.argv.index("--") + 1:]
r = run_export(a[1], a[2]) if a[0] == "export" else run_import(a[1], a[3].split(","))
name = os.path.join(a[2], (a[1] if a[0] == "export" else os.path.basename(a[1])) + ".json")
json.dump(r, open(name, "w"), default=lambda o: float(o) if hasattr(o, "__float__") else str(o))
