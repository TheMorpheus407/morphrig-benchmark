"""MORPHRIG - reproducible bake + export from the finished .blend.

  blender -b source/Operative.blend --python-exit-code 1 -P tools/export_and_bake.py -- [--rebake] [--only a,b] [--skip-mesh] [--skip-anim]

--rebake   re-evaluates every control action on Operative_Rig and rewrites BAKED_<name> before exporting (use after editing curves)
Writes export/Operative.fbx (LOD0), Operative_LOD1.fbx, Operative_LOD2.fbx, SM_Operative_Beacon.fbx, SM_Operative_Cell.fbx, export/animations/<id>.fbx, export/textures/,
docs/animation_manifest.json and docs/skeleton_and_sockets.json.  All FBX data is in centimetres, node scale 1.
"""
import bpy, sys, os, json, math, shutil, time
import numpy as np
from mathutils import Matrix, Vector
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.join(ROOT, 'source', 'generators'))
import mr_export as X

A = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []; ONLY = A[A.index('--only') + 1].split(',') if '--only' in A else None; UE_ANIM = '/Game/MorphRig/Animations/A_'

def portable_fbx():
    """the FBX exporter writes the absolute path of the .blend and of every texture; replace both by paths relative to the export folder"""
    import io_scene_fbx.export_fbx_bin as fb
    class Data:
        filepath = 'Operative.blend'
        def __getattr__(s, n): return getattr(bpy.data, n)
    class Bpy:
        data = Data()
        def __getattr__(s, n): return getattr(bpy, n)
    fb.bpy = Bpy(); fb._gen_vid_path = lambda img, scene_data: ('textures/' + bpy.path.basename(img.filepath),) * 2
portable_fbx()

META = json.loads(bpy.data.texts['clip_metadata.json'].as_string()); SK_OBJ, RIG = bpy.data.objects['Operative_Skeleton'], bpy.data.objects['Operative_Rig']; EXP, DOC = os.path.join(ROOT, 'export'), os.path.join(ROOT, 'docs'); t0 = time.time()
for d in (EXP, os.path.join(EXP, 'animations'), os.path.join(EXP, 'textures'), DOC): os.makedirs(d, exist_ok=True)

if '--rebake' in A:
    ns = {'__name__': 'rig_ui'}; exec(compile(bpy.data.texts['rig_ui.py'].as_string(), 'rig_ui.py', 'exec'), ns)
    for n in META['clips']:
        if ONLY is None or n in ONLY: ns['rebake'](n)
    print('rebaked', round(time.time() - t0, 1), 's')
for o_ in [bpy.data.objects[f'Operative_LOD{i}'] for i in range(3)]:          # the FBX carries the team A slots, the variants are material instances in Unreal
    for sl in o_.material_slots: sl.material = bpy.data.materials[sl.material.name.replace('_TeamB', '')]
if RIG.animation_data: RIG.animation_data.action = None
for c in [c for pb in SK_OBJ.pose.bones for c in pb.constraints]: c.mute = True
sc = bpy.context.scene; col = bpy.data.collections.new('Export'); sc.collection.children.link(col); arm = X.cm_skeleton(SK_OBJ, col); sc.unit_settings.scale_length = .01; tri = {}

def prop_mesh(group, socket, name):
    """a rigid prop (deployable beacon / removable power cell) as its own static mesh, origin and axes = its socket"""
    src = bpy.data.objects['Operative_LOD0']; me = src.data; g = src.vertex_groups[group].index; on = {v.index for v in me.vertices if any(x.group == g and x.weight > .99 for x in v.groups)}; e = bpy.data.objects['SOCKET_' + socket]; b = SK_OBJ.data.bones[e.parent_bone]; M = (b.matrix_local @ Matrix.Translation((0, b.length, 0))) @ e.matrix_parent_inverse @ e.matrix_basis; inv = M.inverted()
    F = [p for p in me.polygons if all(v in on for v in p.vertices)]; idx = {v: i for i, v in enumerate(sorted({v for p in F for v in p.vertices}))}; m = bpy.data.meshes.new(name); m.from_pydata([tuple((inv @ me.vertices[v].co) * 100) for v in idx], [], [[idx[v] for v in p.vertices] for p in F]); uv = m.uv_layers.new(name='UVMap'); k = 0; nr = []
    for p in F:
        for li in p.loop_indices: uv.data[k].uv = me.uv_layers[0].data[li].uv; nr.append(tuple(inv.to_3x3() @ me.corner_normals[li].vector)); k += 1
    m.materials.append(bpy.data.materials['M_Operative_Armor']); m.polygons.foreach_set('use_smooth', [True] * len(m.polygons)); m.normals_split_custom_set(nr); o = bpy.data.objects.new(name, m); col.objects.link(o); return o

if '--skip-mesh' not in A:
    for i, f in enumerate(('Operative.fbx', 'Operative_LOD1.fbx', 'Operative_LOD2.fbx')):
        src = bpy.data.objects[f'Operative_LOD{i}']; src.hide_set(False); m = X.cm_mesh(src, arm, col); m.name = f'Operative_LOD{i}_export'; X.export_mesh(os.path.join(EXP, f), [arm, m]); tri[i] = sum(len(p.vertices) - 2 for p in m.data.polygons); bpy.data.objects.remove(m)
    for g_, s_, n_ in (('beacon', 'beacon', 'SM_Operative_Beacon'), ('cell', 'cell_core', 'SM_Operative_Cell')):
        b = prop_mesh(g_, s_, n_); X.select([b]); bpy.ops.export_scene.fbx(filepath=os.path.join(EXP, n_ + '.fbx'), object_types={'MESH'}, bake_anim=False, **X.FBX); bpy.data.objects.remove(b)
    for f in os.listdir(os.path.join(ROOT, 'source', 'textures')): shutil.copy2(os.path.join(ROOT, 'source', 'textures', f), os.path.join(EXP, 'textures', f))
    print('meshes', tri, round(time.time() - t0, 1), 's')

def proxy():
    """one tiny triangle per bone carrying all morph names: keeps the animation files small while bones and face curves stay complete"""
    bones = list(arm.data.bones); V, F = [], []
    for b in bones: h = b.head_local; k = len(V); V += [tuple(h), tuple(h + Vector((.2, 0, 0))), tuple(h + Vector((0, 0, .2)))]; F.append((k, k + 1, k + 2))
    m = bpy.data.meshes.new('AnimProxy'); m.from_pydata(V, [], F); o = bpy.data.objects.new('AnimProxy', m); col.objects.link(o)
    for i, b in enumerate(bones): o.vertex_groups.new(name=b.name).add([3 * i, 3 * i + 1, 3 * i + 2], 1.0, 'REPLACE')
    o.shape_key_add(name='Basis')
    for n in META['shapes']: k = o.shape_key_add(name=n); k.data[0].co.x += .5; k.slider_max = 1.2; k.value = 0
    md = o.modifiers.new('Armature', 'ARMATURE'); md.object = arm; o.parent = arm; return o

if '--skip-anim' not in A:
    px = proxy(); KEY = px.data.shape_keys; count = 0
    for n, c in META['clips'].items():
        if ONLY and n not in ONLY: continue
        src = bpy.data.actions['BAKED_' + n]; act = src.copy(); act.name = n; st = act.layers[0].strips[0]; s_ob = next(s for s in act.slots if s.identifier.startswith('OB')); s_k = next((s for s in act.slots if s.identifier.startswith('KE')), None)
        for fc in st.channelbag(s_ob).fcurves:
            if fc.data_path.endswith('.location'): q = np.empty(len(fc.keyframe_points) * 2, np.float32); fc.keyframe_points.foreach_get('co', q); q[1::2] *= 100; fc.keyframe_points.foreach_set('co', q); fc.update()
        for pb in arm.pose.bones: pb.matrix_basis.identity()
        for k in KEY.key_blocks: k.value = 0
        arm.animation_data_create(); arm.animation_data.action = act; arm.animation_data.action_slot = s_ob; KEY.animation_data_create(); KEY.animation_data.action = act if s_k else None
        if s_k: KEY.animation_data.action_slot = s_k
        sc.frame_set(0); X.export_anim(os.path.join(EXP, 'animations', n + '.fbx'), [arm, px], 0, max(c['frames'], 1)); arm.animation_data.action = None; KEY.animation_data.action = None; bpy.data.actions.remove(act); count += 1
    print('animations', count, round(time.time() - t0, 1), 's')

# ------------------------------------------------------------------ documentation data
def manifest():
    out = []; ex = []
    for n, c in META['clips'].items():
        f = max(c['frames'], 1); pose = c['form'] == 'pose'; e = dict(id=n, form=c['form'], group=c['group'], description=c['desc'], source_action=n, baked_action='BAKED_' + n, blend_file='source/Operative.blend', export_file=f'export/animations/{n}.fbx', export_take=n, unreal_asset=f'{UE_ANIM}{n}.A_{n}', frame_range=[0, f], sample_rate=30, frames=1 if pose else f, duration_seconds='pose' if pose else round(f / 30, 4), loop=c['form'] == 'loop', additive=c['form'] == 'additive', root_motion=c['root'], intended_layer=c['layer'], nominal_speed_cm_s=c['speed'], entry_state=c['entry'], exit_state=c['exit'], interrupt_rule=c['interrupt'],
                 events=[dict(name=q['name'], frame=q['frame'], time=round(q['frame'] / 30, 4), **{k: v for k, v in q.items() if k not in ('name', 'frame')}) for q in sorted(c['events'], key=lambda q: q['frame'])], planted_foot_intervals_frames=c['contacts'], curves={k: v for k, v in c['notes'].items() if k in ('speed_curve', 'speed_curve_back', 'yaw_curve', 'dissolve', 'root_curve', 'aim', 'visemes', 'contact', 'beacon_floor', 'audio')})
        (ex if c['notes'].get('test') else out).append(e)
    json.dump(dict(asset='MORPHRIG Operative', units='centimetres, seconds; frames at 30 FPS', conventions=dict(component_space='X = character left, Y = forward, Z = up (Unreal mesh component space); the Character rotates the mesh by yaw -90 so forward becomes actor +X', aim='yaw + = right, pitch + = up, grid -60/0/+60 x -35/0/+35', yaw_curve='degrees the body has turned (+ = left) for clips whose turn is taken over by the controller', speed_curve='controller speed (cm/s, + = forward at clip start) the planted feet are authored for', dissolve='0 solid .. 1 gone, material parameter'), clip_count=len(out), motion_count=sum(e['form'] != 'pose' for e in out), pose_count=sum(e['form'] == 'pose' for e in out), clips=out, extra_deformation_tests=ex), open(os.path.join(DOC, 'animation_manifest.json'), 'w'), indent=1)
    return len(out)

def skeleton():
    B = SK_OBJ.data.bones; ue = lambda v: [round(v[0] * 100, 4), round(-v[1] * 100, 4), round(v[2] * 100, 4)]; d = lambda v: [round(v[0], 5), round(-v[1], 5), round(v[2], 5)]; bones = []
    for b in B: m = b.matrix_local; bones.append(dict(name=b.name, parent=b.parent.name if b.parent else None, head_cm=ue(b.head_local), tail_cm=ue(b.tail_local), axis_x=d(m.col[0]), axis_y_along_bone=d(m.col[1]), axis_z=d(m.col[2]), length_cm=round(b.length * 100, 3)))
    so = []
    for e in bpy.data.objects:
        if not e.name.startswith('SOCKET_'): continue
        b = B[e.parent_bone]; M = (b.matrix_local @ Matrix.Translation((0, b.length, 0))) @ e.matrix_parent_inverse @ e.matrix_basis; so.append(dict(name=e.name[7:], bone=e.parent_bone, component_position_cm=ue(M.translation), axis_x=d(M.col[0]), axis_z=d(M.col[2]), purpose=e['note']))
    p = os.path.join(DOC, 'skeleton_and_sockets.json'); old = json.load(open(p)) if os.path.exists(p) else {}
    json.dump(dict(skeleton='Operative_Skeleton', root='root', bone_count=len(bones), units='centimetres in the component space of the exported asset (identical to Unreal mesh component space)', axes=dict(component='X = character left, Y = forward (character faces +Y), Z = up', blender='source file: metres, character faces -Y, +X = left, Z up', bone='local Y runs along the bone (head to tail), local Z is the hint axis listed per bone; axis_y in Unreal is negated by the FBX handedness conversion'), neutral_pose='A-pose, arms 42 degrees below horizontal, soles on Z = 0, height 180.0 cm', helper_bones={'*_twist_*': 'roll distribution', 'shoulder_corr / elbow_corr / hip_corr / knee_corr / pauldron_r': 'half-rotation volume helpers, recomputed in Unreal after IK', 'hair_* / strap_*': 'secondary motion chains'}, bones=bones, sockets=so, **{k: v for k, v in old.items() if k.startswith('unreal_')}), open(p, 'w'), indent=1); return len(bones), len(so)
if not ONLY: print('manifest clips', manifest(), 'bones/sockets', skeleton())
print('export finished', round(time.time() - t0, 1), 's')
