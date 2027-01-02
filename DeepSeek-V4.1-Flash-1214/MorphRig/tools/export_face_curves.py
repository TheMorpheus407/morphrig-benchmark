#!/usr/bin/env python3
"""Bake FACE_* shape-key actions from Operative.blend to compact JSON curves for Unreal transfer.
Run: blender -b --factory-startup -P tools/export_face_curves.py -- <MorphRig_root>
"""
import bpy, json, os, sys
ROOT = os.path.abspath(sys.argv[sys.argv.index('--') + 1]) if '--' in sys.argv else os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BLEND = os.path.join(ROOT, 'source', 'Operative.blend')
DOCS = os.path.join(ROOT, 'docs')
with open(os.path.join(DOCS, 'animation_manifest.json')) as f:
    manifest = json.load(f)
bpy.ops.wm.open_mainfile(filepath=BLEND)
out = {'fps': 30, 'clips': {}}
for e in manifest['entries']:
    cid = e['id']
    fname = 'FACE_' + cid
    act = bpy.data.actions.get(fname)
    if not act:
        continue
    f0 = int(e['frame_start']); f1 = int(e['frame_end'])
    if f1 < f0: f1 = f0
    nframes = max(1, f1 - f0 + 1)
    curves = {}
    # collect fcurves from layered action
    for layer in act.layers:
        for strip in layer.strips:
            for slot in act.slots:
                cb = strip.channelbag(slot)
                if not cb:
                    continue
                for fc in cb.fcurves:
                    path = fc.data_path
                    if not path.startswith('key_blocks["'):
                        continue
                    name = path.split('key_blocks["', 1)[1].split('"]', 1)[0]
                    vals = [float(fc.evaluate(f0 + i)) for i in range(nframes)]
                    # simplify into sparse keys: always first & last, keep point if differs from linear interp of previous kept by > tol
                    tol = 0.006
                    keys = [(0, vals[0])]
                    for i in range(1, nframes - 1):
                        v = vals[i]
                        # predict from last key using constant? keep if changed from last kept by > tol or local extremum
                        lv = keys[-1][1]
                        nxt = vals[i + 1]
                        if abs(v - lv) > tol or (v - lv) * (nxt - v) < -1e-6:
                            keys.append((i, v))
                    if nframes > 1:
                        keys.append((nframes - 1, vals[-1]))
                    # drop trailing keys equal to previous to reduce
                    clean = []
                    for k in keys:
                        if clean and abs(k[1] - clean[-1][1]) < 1e-4 and k[0] == clean[-1][0]:
                            continue
                        clean.append(k)
                    # if all values nearly 0 skip track
                    if max(abs(v) for v in vals) < 0.002:
                        continue
                    curves[name] = [[round(k / 30.0, 4), round(v, 4)] for k, v in clean]
    out['clips'][cid] = curves
with open(os.path.join(DOCS, 'face_animation_curves.json'), 'w') as f:
    json.dump(out, f, indent=1)
nkeys = sum(len(k) for c in out['clips'].values() for k in c.values())
print('FACE_CURVES_DONE clips=%d tracks=%d keys=%d' % (len(out['clips']), sum(len(c) for c in out['clips'].values()), nkeys))
