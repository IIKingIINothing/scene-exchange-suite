"""Turns the open Blender scene into the neutral dump. Uses only Blender's evaluated state."""
import math
import bpy
import numpy as np


def _const(sock, sub=None):
    """Follow a socket to constants. Returns (value, texture node or None) or 'unresolved: ...'."""
    if not sock.is_linked:
        v = sock.default_value
        return ([float(x) for x in v][:3] if hasattr(v, "__len__") else float(v)), None
    n = sock.links[0].from_node; o = sock.links[0].from_socket
    if n.type == "TEX_IMAGE": return [1.0, 1.0, 1.0], n
    if n.type == "REROUTE": return _const(n.inputs[0])
    if n.type == "VERTEX_COLOR" and o.name == "Color": return [1.0, 1.0, 1.0], None      # colours stored on the mesh are judged on their own
    if n.type == "RGB": return [float(x) for x in n.outputs[0].default_value][:3], None
    if n.type == "VALUE": return float(n.outputs[0].default_value), None
    if n.type == "SEPARATE_COLOR": v = _const(n.inputs[0]); return v if isinstance(v, str) else (1.0, v[1])
    if n.type == "MIX" and n.data_type == "RGBA":
        s = {x.identifier: x for x in n.inputs}; f = s["Factor_Float"]
        a, b = _const(s["A_Color"]), _const(s["B_Color"])
        if isinstance(a, str) or isinstance(b, str) or f.is_linked: return "unresolved: mix"
        k = f.default_value
        if n.blend_type == "MULTIPLY": return [x * (1 - k + k * y) for x, y in zip(a[0], b[0])], a[1] or b[1]
        if n.blend_type == "MIX" and not (a[1] or b[1]): return [x * (1 - k) + k * y for x, y in zip(a[0], b[0])], None
    if n.type == "MATH" and n.operation in ("MULTIPLY", "SUBTRACT", "ADD"):
        a, b = _const(n.inputs[0]), _const(n.inputs[1])
        if isinstance(a, str) or isinstance(b, str): return "unresolved: math"
        f = {"MULTIPLY": lambda x, y: x * y, "SUBTRACT": lambda x, y: x - y, "ADD": lambda x, y: x + y}[n.operation]
        x, y = (np.mean(a[0]), np.mean(b[0])); return float(f(x, y)), a[1] or b[1]
    if n.type == "VECT_MATH" and n.operation in ("MULTIPLY", "MULTIPLY_ADD"):
        v = [_const(x) for x in n.inputs[:3 if n.operation == "MULTIPLY_ADD" else 2]]
        if any(isinstance(x, str) for x in v) or (len(v) == 3 and any(v[2][0])): return "unresolved: vector math"
        return [x * y for x, y in zip(v[0][0], v[1][0])], v[0][1] or v[1][1]
    return "unresolved: node " + n.type


def material(ma):
    if ma is None: return None
    b = next((n for n in ma.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if ma.node_tree else None
    if b is None: return dict(name=ma.name, base="unresolved: no Principled node")
    I = b.inputs; r = dict(name=ma.name, double_sided=not ma.use_backface_culling)
    for k, s in (("base", "Base Color"), ("alpha", "Alpha"), ("metallic", "Metallic"), ("roughness", "Roughness"), ("ior", "IOR"),
                 ("transmission", "Transmission Weight"), ("coat", "Coat Weight"), ("coat_rough", "Coat Roughness")):
        v = _const(I[s]); r[k] = v if isinstance(v, str) else v[0]
        if k == "base": tex = None if isinstance(v, str) else v[1]
    e, st = _const(I["Emission Color"]), _const(I["Emission Strength"])
    r["emission"] = e if isinstance(e, str) else st if isinstance(st, str) else [x * st[0] for x in e[0]]
    r["base_tex"] = True if tex is not None else ("TEX_" in r["base"] or None) if isinstance(r["base"], str) else False      # None: not known
    r["see"] = "unresolved: see through" if isinstance(r["alpha"], str) or isinstance(r["transmission"], str) else 1 - float(np.mean(r["alpha"])) * (1 - float(np.mean(r["transmission"])))      # a picture leaves its factor, once per channel
    if tex is not None:
        uv, xf = None, None; s = tex.inputs["Vector"]
        while s.is_linked:
            n = s.links[0].from_node
            if n.type == "MAPPING":
                g = lambda k: np.array(n.inputs[k].default_value)
                xf = (n.vector_type, g("Location")[:2] if "Location" in n.inputs else np.zeros(2), float(g("Rotation")[2]), g("Scale")[:2]); s = n.inputs["Vector"]
            elif n.type == "UVMAP": uv = n.uv_map; break
            elif n.type == "ATTRIBUTE": uv = n.attribute_name; break
            elif n.type in ("TEX_COORD", "REROUTE"):
                if n.type == "TEX_COORD": break
                s = n.inputs[0]
            else: r["_uv"] = "unresolved"; r["uv_unknown"] = True; break
        r.setdefault("_uv", (uv, xf))
    return r


def _xf(uv, xf):
    if xf is None: return uv
    ty, l, a, s = xf; c, si = math.cos(a), math.sin(a); out = []
    for u, v in uv:
        if ty == "POINT": x, y = u * s[0], v * s[1]; out.append([c * x - si * y + l[0], si * x + c * y + l[1]])
        else: x, y = u - l[0], v - l[1]; out.append([(c * x + si * y) / s[0], (-si * x + c * y) / s[1]])
    return [[float(p) for p in q] for q in out]


def frame(sec, unit):
    sc = bpy.context.scene; fps = sc.render.fps / sc.render.fps_base; f = sec * fps
    sc.frame_set(int(math.floor(f + 1e-6)), subframe=max(0.0, min(.9999, f - math.floor(f + 1e-6))) if abs(f - round(f)) > 1e-4 else 0.0)
    dg = bpy.context.evaluated_depsgraph_get(); out = dict(objects=[], cameras=[], lights=[]); U = np.diag([unit, unit, unit, 1.0])
    for it in dg.object_instances:
        ob = it.object; M = U @ np.array(it.matrix_world); org = ob.original
        vis = not org.hide_render and not (it.is_instance and it.parent and it.parent.original.hide_render)
        path = [it.parent.original.name] if it.is_instance and it.parent else []
        q = org.parent
        while q: path.append(q.name); q = q.parent
        path += [c.name for c in org.users_collection] if org.name in bpy.data.objects else []
        if ob.type in ("MESH", "CURVE", "FONT", "SURFACE", "META"):
            if not it.show_self: continue
            try: me = ob.to_mesh()
            except RuntimeError: continue
            if me is None: continue
            faces = []; P = np.array([v.co for v in me.vertices]); mats = {}
            rnd = [u for u in me.uv_layers if u.active_render][:1]; uvs = rnd + [u for u in me.uv_layers if not u.active_render]      # the one used for rendering first
            Ni = (np.linalg.inv if abs(np.linalg.det(M[:3, :3])) > 0 else np.linalg.pinv)(M[:3, :3]).T
            for p in me.polygons:
                li = list(p.loop_indices); idx = list(p.vertices)
                sl = ob.material_slots[p.material_index].material if p.material_index < len(ob.material_slots) else None
                key = sl.name if sl else None
                if key not in mats: mats[key] = material(sl)
                mt = dict(mats[key]) if mats[key] else None
                d = dict(p=[(M @ [*P[i], 1])[:3].tolist() for i in idx], mat=mt, uv0=None, uv1=None, tuv=None, col=None)
                for k, u in enumerate(uvs[:2]): d[f"uv{k}"] = [list(map(float, u.data[i].uv)) for i in li]
                ux = mt.pop("_uv", None) if mt else None
                if ux and ux != "unresolved" and uvs:
                    u = me.uv_layers.get(ux[0]) if ux[0] else (rnd[0] if rnd else uvs[0])
                    if u: d["tuv"] = _xf([list(map(float, u.data[i].uv)) for i in li], ux[1])
                for a in me.attributes:
                    if a.name.startswith(".") or a.name in ("position", "sharp_face", "material_index") or a.data_type not in ("FLOAT", "FLOAT_VECTOR", "FLOAT_COLOR", "BYTE_COLOR"): continue
                    ix = idx if a.domain == "POINT" else li if a.domain == "CORNER" else None
                    if ix is None: continue
                    g = [(list(map(float, a.data[i].color))[:3] if "COLOR" in a.data_type else list(map(float, a.data[i].vector)) if "VECTOR" in a.data_type else [float(a.data[i].value)]) for i in ix]
                    if "COLOR" in a.data_type:
                        if d["col"] is None: d["col"] = g
                    else: d["attr_" + a.name.lower().lstrip("_")] = g
                n = [Ni @ np.array(me.corner_normals[i].vector) for i in li]; d["nrm"] = [(x / np.linalg.norm(x)).tolist() for x in n]
                faces.append(d)
            if faces: out["objects"].append(dict(name=org.name, path=path, data=f"{org.type}:{ob.data.name}", visible=vis, faces=faces))
            ob.to_mesh_clear()
        elif ob.type == "CAMERA":
            c = ob.data; vw = c.view_frame(scene=sc); w = abs(vw[0].x - vw[2].x); h = abs(vw[0].y - vw[2].y); z = abs(vw[0].z)
            d = dict(pos=M[:3, 3].tolist(), forward=(-M[:3, 2] / np.linalg.norm(M[:3, 2])).tolist(), near=c.clip_start * unit, far=c.clip_end * unit)
            if c.type == "PERSP": d.update(type="perspective", vfov=math.degrees(2 * math.atan(h / 2 / z)), hfov=math.degrees(2 * math.atan(w / 2 / z)), shift=[c.shift_x, c.shift_y])
            else: d.update(type="orthographic", width=w * unit, height=h * unit)
            out["cameras"].append(d)
        elif ob.type == "LIGHT" and vis:
            l = ob.data; d = dict(type={"SUN": "directional"}.get(l.type, l.type.lower()), color=list(l.color), strength=l.energy * 2 ** getattr(l, "exposure", 0),
                                  pos=M[:3, 3].tolist(), dir=(-M[:3, 2] / np.linalg.norm(M[:3, 2])).tolist())
            if l.type == "SPOT": d.update(outer=math.degrees(l.spot_size) / 2, inner=None)
            out["lights"].append(d)
    return out


def _py(v):
    return v.to_list() if hasattr(v, "to_list") else v


def dump(times, clips=(), select=None):
    u = bpy.context.scene.unit_settings; unit = u.scale_length if u.system != "NONE" else 1.0
    d = dict(clips={}, clip_names=[], extensions=[])
    for c in clips:
        if select and select(c): d["clips"][c] = {t: frame(float(t), unit) for t in times}
    if select: select(None)
    d["frames"] = {t: frame(float(t), unit) for t in times}
    d["props"] = {k: _py(v) for g in (bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.meshes, bpy.data.objects) for o in g for k, v in o.items() if isinstance(v, (int, float, str)) or hasattr(v, "to_list")}
    d["names"] = [o.name for o in bpy.data.objects]
    return d
