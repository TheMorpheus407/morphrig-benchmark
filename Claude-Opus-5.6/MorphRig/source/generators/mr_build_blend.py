"""MORPHRIG step 3 (inside Blender): meshes + rig -> scene.  Used by build_operative.py and by the test scripts."""
import bpy, os, sys, pickle, json, math
import numpy as np
from mathutils import Vector
import mr_skeleton as SK, mr_weights as W, mr_rig
from mr_topo import vnormals

MATS = ['skin', 'eyes', 'hair', 'suit', 'armor']
T = lambda p: np.stack([p[:, 0], -p[:, 1], p[:, 2]], 1) * .01

def corner_normals(P, F, soft, angle=38.0):
    """per-corner normals: soft = area weighted smooth; hard = smoothing by angle, face-area weighted"""
    nf = len(F); fn = np.zeros((nf, 3))
    for i, q in enumerate(F):
        p = P[list(q)]; fn[i] = np.cross(p[2] - p[0], p[3] - p[1]) if len(q) == 4 else sum(np.cross(p[k] - p[0], p[k + 1] - p[0]) for k in range(1, len(q) - 1))
    ln = np.linalg.norm(fn, axis=1, keepdims=True); un = fn / np.maximum(ln, 1e-15); out = []
    if soft:
        N = np.zeros_like(P)
        for i, q in enumerate(F):
            for v in q: N[v] += fn[i]
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-15)
        for q in F: out += [N[v] for v in q]
    else:
        at = {}; 
        for i, q in enumerate(F):
            for v in q: at.setdefault(v, []).append(i)
        c = math.cos(math.radians(angle))
        for i, q in enumerate(F):
            for v in q:
                k = [j for j in at[v] if un[i] @ un[j] > c]; n = fn[k].sum(0); out.append(n / max(np.linalg.norm(n), 1e-15))
    return np.array(out)

def make_mesh(parts, lod, name, coll, materials, only=None):
    """join all parts of one LOD into a single skinned mesh. returns object + vertex map (part -> (offset, src index array))"""
    V, F, U, Wt, MI, NR, vm, o = [], [], [], [], [], [], {}, 0
    for p in parts:
        if only and p['name'] not in only: continue
        L = p['lods'][lod]; used = np.unique(np.concatenate([np.array(q) for q in L['F']])); m = -np.ones(len(L['V']), int); m[used] = np.arange(len(used)); P = T(np.asarray(L['V'])[used]); f = [tuple(int(m[i]) for i in q) for q in L['F']]
        NR.append(corner_normals(P, f, p['soft'])); V.append(P); F += [tuple(i + o for i in q) for q in f]; U += list(L['UV']); Wt.append(np.asarray(L['W'])[used]); MI += [MATS.index(p['mat'])] * len(f); vm[p['name']] = (o, used); o += len(used)
    V = np.vstack(V); Wt = W.limit(np.vstack(Wt)); me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], F); me.update()
    for k in MATS: me.materials.append(materials[k])
    me.polygons.foreach_set('material_index', np.array(MI, dtype=np.int32)); uv = me.uv_layers.new(name='UVMap'); uv.data.foreach_set('uv', np.concatenate(U).astype(np.float32).ravel()); me.polygons.foreach_set('use_smooth', np.ones(len(F), bool))
    me.normals_split_custom_set(np.vstack(NR).tolist()); ob = bpy.data.objects.new(name, me); coll.objects.link(ob)
    for bi, b in enumerate(W.BN):
        w = Wt[:, bi]; idx = np.where(w > 0)[0]
        g = ob.vertex_groups.new(name=b)
        for val in np.unique(np.round(w[idx], 4)): g.add(idx[np.round(w[idx], 4) == val].tolist(), float(val), 'REPLACE')
    return ob, vm

def add_shapes(ob, vm, parts, lod, D, F):
    """shape keys for head + lashes on a joined LOD mesh. D: LOD0 deltas (cm, head local), F: mr_face.Face"""
    import mr_face as FC
    n = len(ob.data.vertices); co = np.empty(n * 3, np.float32); ob.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    if not ob.data.shape_keys: ob.shape_key_add(name='Basis', from_mix=False)
    for nme in FC.SHAPES:
        q = co.copy(); o, used = vm['head']; q[o:o + len(used)] += (D[nme][used] * [1, -1, 1] * .01).astype(np.float32)
        for s in 'lr':
            if 'lash_' + s not in vm: continue
            p = parts['lash_' + s]; V = np.asarray(p['lods'][lod]['V']) - SK.HEAD_ORIGIN; d = FC.lash_delta(F, nme, V, p['extra']['drv'], s)
            if d is not None: o2, u2 = vm['lash_' + s]; q[o2:o2 + len(u2)] += (d[u2] * [1, -1, 1] * .01).astype(np.float32)
        k = ob.shape_key_add(name=nme, from_mix=False); k.data.foreach_set('co', q.ravel()); k.slider_min, k.slider_max = 0, 1.2; k.value = 0
    ob.data.shape_keys.name = 'Operative_Face' + ob.name[-5:]

def simple_materials():
    out = {}; C = dict(skin=(.42, .24, .16), eyes=(.8, .8, .8), hair=(.7, .68, .65), suit=(.07, .08, .10), armor=(.5, .49, .46))
    for k in MATS: m = bpy.data.materials.new('M_Operative_' + k.capitalize()); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (*C[k], 1); b.inputs['Roughness'].default_value = .5; out[k] = m
    return out

def scene(cache, lods=(0,), materials=None, only=None):
    parts = pickle.load(open(os.path.join(cache, 'parts.pkl'), 'rb')); sc = bpy.context.scene; mats = materials or simple_materials()
    cr = bpy.data.collections.new('Rig'); cm = bpy.data.collections.new('Operative'); sc.collection.children.link(cr); sc.collection.children.link(cm)
    sk = mr_rig.make_skeleton(cr); rb = mr_rig.build(cr, sk); mr_rig.widgets(rb); obs = []
    for l in lods:
        ob, vm = make_mesh(parts, l, f'Operative_LOD{l}', cm, mats, only); ob.parent = sk; m = ob.modifiers.new('Armature', 'ARMATURE'); m.object = sk; m.use_deform_preserve_volume = False; obs.append((ob, vm))
    return dict(parts=parts, skel=sk, rig=rb.ob, builder=rb, meshes=obs, coll_mesh=cm, coll_rig=cr, mats=mats)
