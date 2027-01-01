"""Turns the open Blender scene into the neutral dump. Uses only Blender's evaluated state."""
import math, os
import bpy
import numpy as np


def picture(im):
    """Is there a picture behind this node, or only a name?"""
    if im is None: return False
    return im.source in ("GENERATED", "VIEWER") or bool(im.packed_file or im.packed_files) or im.source in ("TILED", "SEQUENCE", "MOVIE") or os.path.exists(bpy.path.abspath(im.filepath, library=im.library))


def jpeg(im): return im.packed_file.data[:2] == b"\xff\xd8" if im.packed_file else im.filepath.lower().endswith((".jpg", ".jpeg"))


def _const(sock, sub=()):
    """Follow a socket to constants. Returns (value, texture node or None) or 'unresolved: ...'. sub: the group nodes we are inside of, outermost first."""
    if not sock.is_linked:
        v = sock.default_value
        return ([float(x) for x in v][:3] if hasattr(v, "__len__") else float(v)), None
    n = sock.links[0].from_node; o = sock.links[0].from_socket
    if n.type == "TEX_IMAGE": return [1.0, 1.0, 1.0], n
    if n.type == "REROUTE": return _const(n.inputs[0], sub)
    if n.type == "GROUP_INPUT" and sub: return _const(next(x for x in sub[-1].inputs if x.identifier == o.identifier), sub[:-1])
    if n.type == "VERTEX_COLOR" and o.name == "Color": return [1.0, 1.0, 1.0], None      # colours stored on the mesh are judged on their own
    if n.type == "RGB": return [float(x) for x in n.outputs[0].default_value][:3], None
    if n.type == "VALUE": return float(n.outputs[0].default_value), None
    if n.type == "SEPARATE_COLOR":
        v = _const(n.inputs[0], sub); return v if isinstance(v, str) else "unresolved: colour model" if n.mode != "RGB" else (v[0][[x.name for x in n.outputs].index(o.name)] if hasattr(v[0], "__len__") else v[0], v[1])
    if n.type == "MIX" and n.data_type == "RGBA":
        s = {x.identifier: x for x in n.inputs}; f = s["Factor_Float"]
        a, b, k = _const(s["A_Color"], sub), _const(s["B_Color"], sub), _const(f, sub)
        if isinstance(a, str) or isinstance(b, str) or isinstance(k, str) or k[1]: return "unresolved: mix"
        k = float(np.mean(k[0]))
        if n.blend_type == "MULTIPLY": return [x * (1 - k + k * y) for x, y in zip(a[0], b[0])], a[1] or b[1]
        if n.blend_type == "MIX" and not (a[1] or b[1]): return [x * (1 - k) + k * y for x, y in zip(a[0], b[0])], None
    if n.type == "MATH" and n.operation in ("MULTIPLY", "SUBTRACT", "ADD"):
        a, b = _const(n.inputs[0], sub), _const(n.inputs[1], sub)
        if isinstance(a, str) or isinstance(b, str): return "unresolved: math"
        f = {"MULTIPLY": lambda x, y: x * y, "SUBTRACT": lambda x, y: x - y, "ADD": lambda x, y: x + y}[n.operation]
        x, y = (np.mean(a[0]), np.mean(b[0])); return float(f(x, y)), a[1] or b[1]
    if n.type == "VECT_MATH" and n.operation in ("MULTIPLY", "MULTIPLY_ADD"):
        v = [_const(x, sub) for x in n.inputs[:3 if n.operation == "MULTIPLY_ADD" else 2]]
        if any(isinstance(x, str) for x in v) or (len(v) == 3 and any(v[2][0])): return "unresolved: vector math"
        return [x * y for x, y in zip(v[0][0], v[1][0])], v[0][1] or v[1][1]
    return "unresolved: node " + n.type


def pictured(sock, sub=()):
    """Is there a picture behind nodes that only change its colours? For a value that _const cannot work out."""
    if not sock.is_linked: return False
    n, o = sock.links[0].from_node, sock.links[0].from_socket
    if n.type == "TEX_IMAGE": return picture(n.image)
    if n.type == "GROUP_INPUT" and sub: return pictured(next(x for x in sub[-1].inputs if x.identifier == o.identifier), sub[:-1])
    if n.type in ("REROUTE", "HUE_SAT", "CURVE_RGB", "BRIGHTCONTRAST", "GAMMA", "INVERT", "MIX"): return any(pictured(x, sub) for x in n.inputs if x.type in ("RGBA", "SHADER") or n.type == "REROUTE")
    return False


def shaders(ma):
    """Every shader that reaches the output: (node, group nodes it sits in, its share, whether a picture drives the share). A share that cannot be worked out is None."""
    out = ma.node_tree.get_output_node("ALL") if ma.node_tree else None; L = []
    def walk(s, sub, w, pic):
        if not s.is_linked: return
        n, o = s.links[0].from_node, s.links[0].from_socket
        if n.type == "REROUTE": walk(n.inputs[0], sub, w, pic)
        elif n.type == "GROUP_INPUT" and sub: walk(next(x for x in sub[-1].inputs if x.identifier == o.identifier), sub[:-1], w, pic)
        elif n.type == "GROUP" and n.node_tree:
            e = next((x for x in n.node_tree.nodes if x.type == "GROUP_OUTPUT" and x.is_active_output), None)
            if e: walk(next(x for x in e.inputs if x.identifier == o.identifier), (*sub, n), w, pic)
        elif n.type == "ADD_SHADER":
            for x in n.inputs: walk(x, sub, w, pic)
        elif n.type == "MIX_SHADER":
            f = _const(n.inputs[0], sub); k = None if isinstance(f, str) else float(np.mean(f[0])); p = isinstance(f, str) or f[1] is not None
            walk(n.inputs[1], sub, None if k is None or w is None else w * (1 - k), pic or p); walk(n.inputs[2], sub, None if k is None or w is None else w * k, pic or p)      # a picture leaves its factor
        else: L.append((n, sub, w, pic))
    if out is not None: walk(out.inputs["Surface"], (), 1.0, False)
    return L


PIC = dict(roughness="rough_tex", metallic="metal_tex", alpha="alpha_tex")


def seen(v, alpha=False):
    """Does a picture drive this value? None: not known."""
    return None if isinstance(v, str) else v[1] is not None and picture(v[1].image) and not (alpha and jpeg(v[1].image))


def unlit(ma):
    """The way the glTF importer builds an unlit material: one Emission node, shown to the camera, with transparency mixed in."""
    out = ma.node_tree.get_output_node("ALL") if ma.node_tree else None; E = []; al = [1.0, None]
    def walk(s):
        if not s.is_linked: return True
        n = s.links[0].from_node
        if n.type == "EMISSION": E.append(n); return True
        if n.type == "BSDF_TRANSPARENT": return True
        if n.type == "REROUTE": return walk(n.inputs[0])
        if n.type != "MIX_SHADER": return False
        f = n.inputs[0]
        if not (f.is_linked and f.links[0].from_node.type == "LIGHT_PATH"): v = _const(f); al[:] = [v, None] if isinstance(v, str) else v
        return walk(n.inputs[1]) and walk(n.inputs[2])
    if out is None or not walk(out.inputs["Surface"]) or len(E) != 1: return None
    v, st = _const(E[0].inputs["Color"]), _const(E[0].inputs["Strength"])
    if isinstance(v, str) or isinstance(st, str) or st[1]: return None
    a = al[0]; known = not isinstance(a, str); a = float(np.mean(a)) if known else a
    return dict(name=ma.name, unlit=True, base=[x * st[0] for x in v[0]], base_tex=v[1] is not None and picture(v[1].image), alpha=a, alpha_tex=seen(tuple(al), True) if known else None, see=1 - a if known else a, uv_unknown=True, double_sided=not ma.use_backface_culling)


def material(ma):
    if ma is None: return None
    L = shaders(ma); A = list({x[0].as_pointer(): x[:2] for x in L if x[0].type == "BSDF_PRINCIPLED"}.values())
    if not L and ma.node_tree: A = [(n, ()) for n in ma.node_tree.nodes if n.type == "BSDF_PRINCIPLED"][:1]
    if len(A) > 1: return dict(name=ma.name, base="unresolved: several Principled nodes")
    if not A: return unlit(ma) or dict(name=ma.name, base="unresolved: no Principled node")
    b, sub = A[0]; rest = sorted({x[0].type for x in L} - {"BSDF_PRINCIPLED", "BSDF_TRANSPARENT", "BSDF_TRANSLUCENT"})
    if rest: return dict(name=ma.name, base="unresolved: mixed with " + " ".join(rest))
    I = b.inputs; r = dict(name=ma.name, double_sided=not ma.use_backface_culling)
    for k, s in (("base", "Base Color"), ("alpha", "Alpha"), ("metallic", "Metallic"), ("roughness", "Roughness"), ("ior", "IOR"),
                 ("transmission", "Transmission Weight"), ("coat", "Coat Weight"), ("coat_rough", "Coat Roughness")):
        v = _const(I[s], sub); r[k] = v if isinstance(v, str) else v[0]
        if k == "base": tex = None if isinstance(v, str) else v[1]
        if k == "transmission": r["trans_tex"] = seen(v)
        if k in PIC: r[PIC[k]] = seen(v, k == "alpha")
        if k in PIC and r[PIC[k]] is False and v[1] is not None and not picture(v[1].image): r[k] = "unresolved: its picture is missing"
    s = I["Normal"]
    while s.is_linked and s.links[0].from_node.type == "REROUTE": s = s.links[0].from_node.inputs[0]
    n = s.links[0].from_node if s.is_linked else None; r["normal_tex"] = False if n is None else seen(_const(n.inputs["Color"], sub)) if n.type == "NORMAL_MAP" else None
    e, st = _const(I["Emission Color"], sub), _const(I["Emission Strength"], sub)
    r["emission"] = e if isinstance(e, str) else st if isinstance(st, str) else [x * st[0] for x in e[0]]
    r["emit_tex"] = False if not isinstance(st, str) and st[1] is None and st[0] == 0 else seen(e)
    r["base_tex"] = picture(tex.image) if tex is not None else ("TEX_" in r["base"] or pictured(I["Base Color"], sub) or None) if isinstance(r["base"], str) else False      # None: not known
    r["see"] = "unresolved: see through" if isinstance(r["alpha"], str) or isinstance(r["transmission"], str) else 1 - float(np.mean(r["alpha"])) * (1 - float(np.mean(r["transmission"])))      # a picture leaves its factor, once per channel
    T, S = ([x for x in L if x[0].type == t] for t in ("BSDF_TRANSPARENT", "BSDF_TRANSLUCENT"))
    if T:                                                   # a transparent shader beside the main one: a second way to write opacity
        w = [None if x[2] is None else x[2] * float(np.mean(_const(x[0].inputs["Color"], x[1])[0])) if not isinstance(_const(x[0].inputs["Color"], x[1]), str) else None for x in T]; t = None if None in w else min(1.0, sum(w))
        if any(x[3] for x in T): r["alpha_tex"] = True if all(x[2] == 0 for x in T if x[3]) else None; r["alpha"] = r["alpha"] if t == 0 else "unresolved: a picture turned round"
        elif t is None: r["alpha"] = r["see"] = "unresolved: mixed shaders"
        elif sum(x[2] or 0 for x in L) > 1.001: r.update(alpha=1 - t, see=1.0 if t == 1 else "unresolved: added shaders", mixed=True)      # added, the surface lies on top of all that is behind it
        elif not isinstance(r["alpha"], str): r["alpha"] = float(np.mean(r["alpha"])) * (1 - t); r["see"] = r["see"] if isinstance(r["see"], str) else 1 - (1 - r["see"]) * (1 - t)
    if S: r["translucent"] = "unresolved: mixed shaders" if None in [x[2] for x in S] else sum(x[2] for x in S) or "unresolved: a picture turned round"
    if tex is not None:
        uv, xf = None, []; s = tex.inputs["Vector"]
        while s.is_linked:
            n = s.links[0].from_node
            if n.type == "MAPPING":
                g = lambda k: np.array(n.inputs[k].default_value)
                if n.vector_type == "NORMAL" or any(x.is_linked for x in n.inputs if x.name != "Vector") or any(abs(q) > 1e-6 for q in g("Rotation")[:2]): r["_uv"] = "unresolved"; r["uv_unknown"] = True; break
                xf.append((n.vector_type, g("Location")[:2] if "Location" in n.inputs and n.vector_type != "VECTOR" else np.zeros(2), float(g("Rotation")[2]), g("Scale")[:2])); s = n.inputs["Vector"]
            elif n.type == "UVMAP": uv = n.uv_map; break
            elif n.type == "ATTRIBUTE": uv = n.attribute_name; break
            elif n.type in ("TEX_COORD", "REROUTE"):
                if n.type == "TEX_COORD": break
                s = n.inputs[0]
            else: r["_uv"] = "unresolved"; r["uv_unknown"] = True; break
        r.setdefault("_uv", (uv, xf))
    return r


def _xf(uv, xf):
    if len(xf) != 1:                                        # none, or a chain: the node furthest from the picture works first
        for x in reversed(xf): uv = _xf(uv, [x])
        return uv
    ty, l, a, s = xf[0]; c, si = math.cos(a), math.sin(a); out = []
    for u, v in uv:
        if ty != "TEXTURE": x, y = u * s[0], v * s[1]; out.append([c * x - si * y + l[0], si * x + c * y + l[1]])
        else: x, y = u - l[0], v - l[1]; out.append([(c * x + si * y) / s[0], (-si * x + c * y) / s[1]])
    return [[float(p) for p in q] for q in out]


def frame(sec, unit):
    sc = bpy.context.scene; fps = sc.render.fps / sc.render.fps_base; f = sec * fps
    k = round(f) if abs(f - round(f)) <= 1e-4 else math.floor(f); sc.frame_set(int(k), subframe=min(.9999, max(0.0, f - k)))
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
                n = [Ni @ np.array(me.corner_normals[i].vector) for i in li]; d["nrm"] = [(x / max(np.linalg.norm(x), 1e-30)).tolist() for x in n]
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
            l = ob.data; col = [a * b for a, b in zip(l.color, l.temperature_color)] if getattr(l, "use_temperature", False) else list(l.color)
            d = dict(type={"SUN": "directional"}.get(l.type, l.type.lower()), color=col, strength=l.energy * 2 ** getattr(l, "exposure", 0) * (1.0 if getattr(l, "normalize", True) else area(l, M)),
                                  pos=M[:3, 3].tolist(), dir=(-M[:3, 2] / np.linalg.norm(M[:3, 2])).tolist())
            if l.type == "SPOT": d.update(outer=math.degrees(l.spot_size) / 2, inner=None)
            out["lights"].append(d)
    return out


def area(l, M):
    """With Normalize off, a light grows with the size of its lamp."""
    x, y, z = np.linalg.norm(M[:3, :3], axis=0)
    if l.type == "AREA": return l.size * x * (l.size_y if l.shape in ("RECTANGLE", "ELLIPSE") else l.size) * y * (1 if l.shape in ("SQUARE", "RECTANGLE") else math.pi / 4)
    return 4 * math.pi * l.shadow_soft_size ** 2 * (x * y * z) ** (2 / 3) if l.type in ("POINT", "SPOT") and l.shadow_soft_size else 1.0


def _py(v):
    if hasattr(v, "to_dict"): v = v.to_dict()
    if isinstance(v, dict): return {k: _py(w) for k, w in v.items()}
    if hasattr(v, "to_list"): v = v.to_list()
    if isinstance(v, (list, tuple)): return [_py(w) for w in v]
    return v.name if isinstance(v, bpy.types.ID) else v     # a link to another part of the file becomes its name


def dump(times, clips=(), select=None):
    u = bpy.context.scene.unit_settings; unit = u.scale_length if u.system != "NONE" else 1.0
    d = dict(clips={}, clip_names=[], extensions=[])
    for c in clips:
        if select and select(c): d["clips"][c] = {t: frame(float(t), unit) for t in times}
    if select: select(None)
    d["frames"] = {t: frame(float(t), unit) for t in times}
    d["prop_list"] = [(k, _py(v)) for g in (bpy.data.scenes, bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.meshes, bpy.data.objects) for o in g for k, v in o.items() if isinstance(v, (int, float, str)) or hasattr(v, "to_list") or hasattr(v, "to_dict")]
    d["props"] = dict(d["prop_list"])
    d["names"] = [o.name for o in bpy.data.objects]
    return d
