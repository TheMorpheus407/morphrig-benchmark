"""MORPHRIG step 1 (run inside Blender): build all parts, unwrap + pack UVs, create LOD index sets, cache arrays.

blender -b --factory-startup -P mr_build_mesh.py -- <cache_dir>
"""
import sys, os, pickle, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, bpy, bmesh
import mr_assemble as A, mr_skeleton as SK, mr_weights as W
from mr_topo import tri_count, topology

SETS = {'skin': 4096, 'suit': 4096, 'armor': 4096, 'hair': 2048, 'eyes': 1024}
T = lambda p: np.stack([p[:, 0], -p[:, 1], p[:, 2]], 1) * .01

def mesh_from(V, F, name='tmp'):
    me = bpy.data.meshes.new(name); me.from_pydata(T(np.asarray(V, float)).tolist(), [], [list(q) for q in F]); me.update(); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob

def only(ob):
    for o in bpy.context.scene.objects: o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob

def read_uv(me):
    a = np.empty(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get('uv', a); a = a.reshape(-1, 2); out = []; k = 0
    for p in me.polygons: out.append(a[p.loop_start:p.loop_start + p.loop_total].copy())
    return out

def face_area(P, q): 
    p = P[list(q)]; return .5 * np.linalg.norm(sum(np.cross(p[i] - p[0], p[i + 1] - p[0]) for i in range(1, len(q) - 1)))
def uv_area(u): return .5 * abs(sum((u[i][0] - u[0][0]) * (u[i + 1][1] - u[0][1]) - (u[i + 1][0] - u[0][0]) * (u[i][1] - u[0][1]) for i in range(1, len(u) - 1)))

def islands(F, uv):
    """group faces that share a uv edge"""
    par = list(range(len(F)))
    def find(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    ed = {}
    for fi, q in enumerate(F):
        n = len(q)
        for i in range(n):
            a, b = q[i], q[(i + 1) % n]; ua, ub = tuple(np.round(uv[fi][i], 5)), tuple(np.round(uv[fi][(i + 1) % n], 5)); k = (a, b, ua, ub) if a < b else (b, a, ub, ua)
            if k in ed: par[find(fi)] = find(ed[k])
            else: ed[k] = fi
    g = {}
    for f in range(len(F)): g.setdefault(find(f), []).append(f)
    return list(g.values())

def unwrap(part):
    V, F = part.cage.arrays(); ob = mesh_from(V, F); me = ob.data; only(ob); me.uv_layers.new(name='UVMap')
    if part.soft or part.name in ('teeth_u', 'teeth_d'):
        se = getattr(part.cage, 'seams', set())
        for e in me.edges:
            if tuple(sorted(e.vertices)) in se: e.use_seam = True
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    if part.soft and getattr(part.cage, 'seams', set()): bpy.ops.uv.unwrap(method='ANGLE_BASED', fill_holes=False, margin=0)
    else: bpy.ops.uv.smart_project(angle_limit=np.radians(60), island_margin=0, area_weight=.3, correct_aspect=False, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode='OBJECT'); uv = read_uv(me); bpy.data.objects.remove(ob); P = np.asarray(V)
    for isl in islands(F, uv):
        a3 = sum(face_area(P, F[f]) for f in isl); a2 = sum(uv_area(uv[f]) for f in isl); s = np.sqrt(a3 / max(a2, 1e-12)) * part.dens
        dens = 1.0
        if part.name == 'head':
            tg = {part.cage.ftag[f] for f in isl}
            if tg <= {'mouthbag'}: dens = .35
            elif tg <= {'nostril', 'ear', 'eyelid', 'lips'}: dens = .7
            elif 'face' in tg and 'lips' in tg: dens = 1.25
            else: dens = .62
        for f in isl: uv[f] = uv[f] * s * dens
    return uv

def pack(parts, mat):
    ps = [p for p in parts if p.mat == mat and p.share is None]; V, F, U, o = [], [], [], 0
    for p in ps:
        v, f = p.cage.arrays(); V.append(v); F += [tuple(i + o for i in q) for q in f]; U += p.uv; o += len(v)
    ob = mesh_from(np.vstack(V), F, 'pack'); me = ob.data; uvl = me.uv_layers.new(name='UVMap'); uvl.data.foreach_set('uv', np.concatenate(U).astype(np.float32).ravel()); only(ob)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(udim_source='CLOSEST_UDIM', rotate=True, rotate_method='ANY', scale=True, margin_method='FRACTION', margin=8 / SETS[mat] , shape_method=os.environ.get('MR_SHAPE', 'CONCAVE')); bpy.ops.object.mode_set(mode='OBJECT')
    uv = read_uv(me); bpy.data.objects.remove(ob); k = 0
    for p in ps: m = len(p.uv); p.uv = uv[k:k + m]; k += m
    a = np.concatenate(uv); used = sum(uv_area(u) for u in uv); print(f'{mat}: uv range {a.min(0).round(3)} {a.max(0).round(3)} coverage {used:.2f}')

def subdiv_uv(uv):
    out = []
    for u in uv:
        m = len(u); c = u.mean(0)
        for i in range(m): out.append(np.array([u[i], .5 * (u[i] + u[(i + 1) % m]), c, .5 * (u[i] + u[i - 1])]))
    return out

def mixed(F, uv, tags, info, fine_tags):
    """faces of a mixed-resolution mesh indexing the LOD0 vertices: `fine_tags` regions subdivided, others coarse (T-junction free)"""
    ev, ef, fe = topology(F, info['n']); n, ne = info['n'], info['ne']; fine = [t in fine_tags for t in tags]; split = np.zeros(ne, bool)
    for i, f in enumerate(fine):
        if f: split[fe[i]] = True
    oF, oU, oT = [], [], []
    for i, q in enumerate(F):
        m = len(q); u = uv[i]
        if fine[i]:
            c = n + ne + i
            for k in range(m): oF.append((q[k], n + fe[i][k], c, n + fe[i][k - 1])); oU.append(np.array([u[k], .5 * (u[k] + u[(k + 1) % m]), u.mean(0), .5 * (u[k] + u[k - 1])])); oT.append(tags[i])
        else:
            poly, pu = [], []
            for k in range(m):
                poly.append(q[k]); pu.append(u[k])
                if split[fe[i][k]]: poly.append(n + fe[i][k]); pu.append(.5 * (u[k] + u[(k + 1) % m]))
            if len(poly) <= 4: oF.append(tuple(poly)); oU.append(np.array(pu)); oT.append(tags[i])
            else:                                                       # fan from a split vertex
                s = next(j for j in range(len(poly)) if poly[j] >= n); poly = poly[s:] + poly[:s]; pu = pu[s:] + pu[:s]
                for k in range(1, len(poly) - 1): oF.append((poly[0], poly[k], poly[k + 1])); oU.append(np.array([pu[0], pu[k], pu[k + 1]])); oT.append(tags[i])
    return oF, oU, oT

def decimate(V, F, uv, tag, w, ratio):
    if ratio >= 1: return dict(V=V, F=F, UV=uv, W=w, tag=tag)
    ob = mesh_from(V, F); me = ob.data; ul = me.uv_layers.new(name='UVMap'); ul.data.foreach_set('uv', np.concatenate(uv).astype(np.float32).ravel()); names = sorted(set(tag)); me.polygons.foreach_set('material_index', [names.index(t) for t in tag])
    for _ in names: me.materials.append(None)
    at = me.attributes.new('src', 'INT', 'POINT'); at.data.foreach_set('value', np.arange(len(V), dtype=np.int32)); only(ob); m = ob.modifiers.new('d', 'DECIMATE'); m.ratio = ratio; m.use_collapse_triangulate = False
    dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg); m2 = bpy.data.meshes.new_from_object(ev); P = np.empty(len(m2.vertices) * 3, np.float32); m2.vertices.foreach_get('co', P); P = P.reshape(-1, 3).astype(float) * 100 * [1, -1, 1]
    F2 = [tuple(p.vertices) for p in m2.polygons]; u2 = read_uv(m2); t2 = [names[p.material_index] for p in m2.polygons]; w2 = W.nearest(P, np.asarray(V), w, k=1); bpy.data.objects.remove(ob); return dict(V=P, F=F2, UV=u2, W=w2, tag=t2)

def hair_lod(p, V, w, rs, cols):
    F, U, T_ = [], [], []; k = 0; uvs = p.cage.uv
    for ids, fl in p.extra['strips']:
        R, Cn = ids.shape; r = sorted(set(list(range(0, R, rs)) + [R - 1])); c = sorted(set(np.round(np.linspace(0, Cn - 1, min(cols, Cn))).astype(int))); cu = np.zeros((R, Cn, 2))
        for i in range(R - 1):
            for j in range(Cn - 1): u = uvs[k]; k += 1; cu[i, j], cu[i, j + 1], cu[i + 1, j + 1], cu[i + 1, j] = u
        for a, b in zip(r, r[1:]):
            for x, y in zip(c, c[1:]): F.append((ids[a, x], ids[a, y], ids[b, y], ids[b, x])); U.append(np.array([cu[a, x], cu[a, y], cu[b, y], cu[b, x]])); T_.append('hair')
    return dict(V=V, F=F, UV=U, W=w, tag=T_)

FINE1 = {'head': ('face', 'lips', 'eyelid', 'nostril'), 'arm_l': ('hand', 'finger')}
FINE0 = {'head': ('face', 'lips', 'eyelid', 'nostril', 'ear', 'neck', 'mouthbag', 'scalp')}

def main(out):
    t0 = time.time(); bpy.ops.wm.read_factory_settings(use_empty=True); parts = A.build()
    for p in parts:
        if p.share is None and p.uv is None: p.uv = unwrap(p)
    print('unwrapped', round(time.time() - t0, 1))
    for mat in ('skin', 'suit', 'armor'): pack(parts, mat)
    by = {p.name: p for p in parts}
    for p in parts:
        if p.share: src = by[p.share]; p.uv = [u[::-1] for u in src.uv]
    print('packed', round(time.time() - t0, 1)); res = []; tot = [0, 0, 0]
    for p in parts:
        V, F, w, info = A.fine(p); lods = []
        if p.subdiv:
            uv2 = subdiv_uv(p.uv); tg2 = [t for q, t in zip(p.cage.f, p.cage.ftag) for _ in q]; lods.append(dict(V=V, F=F, UV=uv2, W=w, tag=tg2))
            for fine in (FINE1.get(p.name, ()), ()): f, u, tg = mixed(p.cage.f, p.uv, p.cage.ftag, info, fine); lods.append(dict(V=V, F=f, UV=u, W=w, tag=tg))
        elif p.name == 'hair': lods = [dict(V=V, F=F, UV=p.uv, W=w, tag=['hair'] * len(F)), hair_lod(p, V, w, 2, 3), hair_lod(p, V, w, 3, 2)]
        elif p.mat == 'hair' or p.mat == 'eyes': lods = [dict(V=V, F=F, UV=p.uv, W=w, tag=p.cage.ftag)] * 3
        else:
            r = (1, .52, .26) if p.mat == 'armor' else ((1, .5, .22) if p.mat == 'skin' else (1, .8, .34)); lods = [decimate(V, F, p.uv, p.cage.ftag, w, k) for k in r]
        for i in range(3): tot[i] += tri_count(lods[i]['F'])
        ex = {k: v for k, v in p.extra.items() if k != 'strips'}; ex['info'] = info
        if p.name in ('head', 'arm_l'): ex['tags'] = p.cage.tags; ex['cageV'] = np.array(p.cage.v); ex['cageF'] = p.cage.f; ex['cageW'] = p.W; ex['mirror'] = getattr(p.cage, 'mirror', None)
        attr = None
        if p.name == 'head':                                       # paint coordinates: lip ring / eye ring index
            from mr_topo import subdivide
            at = np.zeros((len(p.cage.v), 3))
            for k, ids in p.cage.tags.items():
                if k.startswith('lip'): at[ids, 0] = int(k[3:-2])
                if k.startswith('eye'): at[ids, 1] = int(k[3:-2])
                if k.startswith('nostril'): at[ids, 2] = int(k[7:-2])
            attr = subdivide(at, p.cage.f, linear=True)[0]
        res.append(dict(attr=attr, name=p.name, mat=p.mat, side=p.side, soft=p.soft, subdiv=p.subdiv, share=p.share, lods=lods, extra=ex))
    print('LOD tris', tot, round(time.time() - t0, 1), 's'); os.makedirs(out, exist_ok=True); pickle.dump(res, open(os.path.join(out, 'parts.pkl'), 'wb'), protocol=4)

if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []; main(a[0] if a else os.path.join(os.path.dirname(os.path.abspath(__file__)), '_cache'))
