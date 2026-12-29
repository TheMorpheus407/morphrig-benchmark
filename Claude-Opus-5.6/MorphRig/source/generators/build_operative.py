"""MORPHRIG - builds source/Operative.blend from the cached parts, painted textures and clip modules.

blender -b --factory-startup -P build_operative.py -- <cache_dir> <MorphRig root> [--quick clip1,clip2]
The delivered .blend already contains the finished asset; this script only documents / reproduces how it was made.
"""
import sys, os, json, time, math, pickle
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bpy, numpy as np
from mathutils import Matrix, Vector
import mr_skeleton as SK, mr_build_blend as BB, mr_materials as MT, mr_face as FC, mr_anim as AN, mr_clips, mr_rig, mr_sockets, mr_export as X

def face_drivers(ob, rig):
    K = ob.data.shape_keys
    def drv(name, expr, vs):
        d = K.driver_add(f'key_blocks["{name}"].value').driver; d.type = 'SCRIPTED'
        for n, v in vs.items():
            q = d.variables.new(); q.name = n
            if v == 'EYE': q.type = 'TRANSFORMS'; t = q.targets[0]; t.id = rig; t.bone_target = 'c_eyes'; t.transform_type = 'ROT_X'; t.transform_space = 'LOCAL_SPACE'; t.rotation_mode = 'XYZ'
            else: q.type = 'SINGLE_PROP'; q.targets[0].id = rig; q.targets[0].data_path = f'pose.bones["c_face"]["{v}"]'
        d.expression = expr
    for n in FC.SHAPES:
        s = n[-1]
        if n.startswith('lid_down'): drv(n, 'min(a+max(degrees(e),0)/32,1.2)', dict(a=n, e='EYE'))
        elif n.startswith('lid_up'): drv(n, 'min(a+max(-degrees(e),0)/26,1.2)', dict(a=n, e='EYE'))
        elif n.startswith('blink_mid'): c = 'clamp(b+.46*min(a+max(degrees(e),0)/32,1.2),0,1)'; drv(n, f'4*{c}*(1-{c})', dict(b='blink_' + s, a='lid_down_' + s, e='EYE'))
        else: drv(n, 'a', dict(a=n))

def tests():
    """deformation demonstration poses (section 6) - extra pose actions, not part of the 96 entries"""
    from mr_clips_util import READY, RELAX, over, W, SW, F, FA, FB
    B = over(RELAX, cog=(0, 0, 0, 0, 0, 0), pelvis=(0, 0, 0), torso=(0, 0, 0), foot_l=dict(x=1, yaw=3), foot_r=dict(x=-1, yaw=-3), head=(0, 0, 0), neck=(0, 0, 0)); P = {}
    P['test_overhead_reach'] = over(B, torso=(-8, 0, 0), clav_l=(26, 4), clav_r=(26, 4), arm_l=W((15, 4, 206), (0, .1, 1), (0, 1, 0), (1, -.2, 0)), arm_r=W((-15, 4, 206), (0, .1, 1), (0, 1, 0), (-1, -.2, 0)), fing_l='open', fing_r='open', head=(-14, 0, 0))
    P['test_deep_squat'] = over(B, cog=(0, -10, -53, 26, 0, 0), torso=(12, 0, 0), foot_l=dict(x=6, yaw=20, knee=(10, 0, 0)), foot_r=dict(x=-6, yaw=-20, knee=(-10, 0, 0)), arm_l=W((15, 44, 92), (-.1, 1, .1), (0, 0, -1), (1, -.2, -.6)), arm_r=W((-15, 44, 92), (.1, 1, .1), (0, 0, -1), (-1, -.2, -.6)), head=(-26, 0, 0))
    P['test_crossed_arms'] = over(B, torso=(5, 0, 0), clav_l=(2, 18), clav_r=(2, 16), arm_l=W((-11, 25, 141), (-.88, -.30, .36), (.1, -1, -.2), (.5, .5, -1)), arm_r=W((11, 31, 133), (.88, -.30, .36), (-.1, -1, -.2), (-.5, .5, -1)), fing_l=(.2, .35, .4, .45, .5, 0, .2), fing_r=(.2, .35, .4, .45, .5, 0, .2))
    P['test_torso_twist'] = over(B, torso=(0, 0, 62), pelvis=(0, 0, -12), head=(0, 0, 18), arm_l=W((36, -36, 126), (.3, -1, .1), (0, 0, -1), (.6, .2, -1)), arm_r=W((4, 50, 128), (.2, 1, 0), (0, 0, -1), (-.8, 0, -1)))
    P['test_kneel'] = over(READY, cog=(2, -2, -48, 6, 0, -4), torso=(8, 0, 4), foot_l=FB(READY, 'l', dy=6), foot_r=FB(READY, 'r', dx=2, dy=-18, pitch=56), arm_l=W((22, 28, 62), (-.3, .8, -.5), (-.4, -.2, -.9), (.9, -.4, 0)), arm_r=SW(4, 18, 24, 8, 4), fing_r='relax')
    P['test_planted_hand'] = over(READY, cog=(4, 6, -50, 48, 6, 2), torso=(24, 4, 0), neck=(-14, 0, 0), head=(-24, 0, 0), foot_l=FB(READY, 'l', dy=8), foot_r=FB(READY, 'r', dx=2, dy=-34, pitch=52), arm_l=W((27, 58, 5.3), (-.05, 1, 0), (0, 0, -1), (1, -.3, .5)), fing_l='plant', arm_r=W((-28, 34, 70), (.2, .9, -.2), (.7, 0, -.7), (-.8, -.5, .2)), clav_l=(4, 8))
    P['test_closed_grip'] = over(READY, arm_l=W((9, 36, 122), (-.72, .62, .30), (-.55, -.72, -.4), (.9, -.2, -.6)), fing_l='fist', arm_r=W((-14, 38, 122), (.45, .85, .2), (.8, -.45, -.4), (-.9, -.2, -.6)), fing_r='grip_cyl', head=(8, 0, 0), eyes=(0, 14))
    for n, b in P.items(): c = AN.Clip(n, 1, 'pose', base=b, end=b, layer='test', group='deformation_test', entry='-', exit_='-', desc='Deformation demonstration pose (rig test, not one of the 96 required entries).'); c.notes['test'] = True
    return list(P)

def face_poses():
    out = []
    from mr_clips_loco import RELAX
    for n, d in FC.EXPRESSIONS.items(): c = AN.Clip('face_' + n, 1, 'pose', base=dict(RELAX, face=dict(d)), end=dict(RELAX, face=dict(d)), layer='face', group='face_preset', desc='Facial expression preset.'); c.notes['test'] = True; out.append(c.name)
    for n, d in FC.VISEMES.items(): c = AN.Clip('viseme_' + n, 1, 'pose', base=dict(RELAX, face=dict(d)), end=dict(RELAX, face=dict(d)), layer='face', group='viseme', desc='Viseme control pose.'); c.notes['test'] = True; out.append(c.name)
    return out

def main():
    a = sys.argv[sys.argv.index('--') + 1:]; cache, root = a[0], os.path.abspath(a[1]); quick = a[a.index('--quick') + 1].split(',') if '--quick' in a else None; t0 = time.time(); bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.name = 'Operative'; sc.unit_settings.system = 'METRIC'; sc.unit_settings.scale_length = 1.0; sc.render.fps = 30
    tex = os.path.join(root, 'source', 'textures'); matB = MT.make(tex, accent=(.90, .28, .03), icon='B')
    for k, m in matB.items(): m.name = m.name + '_TeamB'; m.use_fake_user = True
    mats = MT.make(tex); S = BB.scene(cache, (0, 1, 2), mats); parts = {p['name']: p for p in S['parts']}; D, F = FC.compute(parts['head']); rig, skel = S['rig'], S['skel']; skel.hide_render = True; FC.export_map(os.path.join(root, 'docs', 'face_map.json'))
    for i, (ob, vm) in enumerate(S['meshes']): BB.add_shapes(ob, vm, parts, i, D, F); face_drivers(ob, rig); ob['lod'] = i; ob['triangles'] = sum(len(p.vertices) - 2 for p in ob.data.polygons); ob.hide_render = i > 0
    # sockets as empties parented to the deform skeleton
    cs = bpy.data.collections.new('Sockets'); sc.collection.children.link(cs)
    for n, s in mr_sockets.table().items():
        e = bpy.data.objects.new('SOCKET_' + n, None); e.empty_display_type = 'ARROWS'; e.empty_display_size = .04; cs.objects.link(e); x = Vector((s['x'][0], -s['x'][1], s['x'][2])); z = Vector((s['z'][0], -s['z'][1], s['z'][2])); y = z.cross(x); M = Matrix((x, y, z)).transposed().to_4x4(); M.translation = Vector(SK.bl(s['pos'])); b = skel.data.bones[s['bone']]; e.parent = skel; e.parent_type = 'BONE'; e.parent_bone = s['bone']; e.matrix_parent_inverse = (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted(); e.matrix_basis = M; e['note'] = s['note']
    cs.hide_viewport = True
    # actions
    bpy.context.view_layer.update(); vis = [o for o, _ in S['meshes']]; [setattr(o, 'hide_viewport', True) for o in vis]; mr_clips.register_all(); T = tests() + face_poses(); B = AN.Builder(S); SKN = AN.Skinner(B, S['parts'], 2); names = [n for n in AN.CLIPS if not quick or n in quick or AN.CLIPS[n].notes.get('test')]; rep = {}; store = {}
    for n in names:
        c = AN.CLIPS[n]; r = AN.produce(B, SKN, c, sim=not c.pose); B.write_baked(c, r); a_ = bpy.data.actions['BAKED_' + n]; s2 = a_.slots.new('KEY', 'Face'); cb = a_.layers[0].strips[0].channelbag(s2, ensure=True); fr = np.arange(len(r['face']), dtype=float)
        for i, k in enumerate(FC.SHAPES):
            if np.abs(r['face'][:, i]).max() > 1e-4: B.fast(cb, f'key_blocks["{k}"].value', 0, fr, r['face'][:, i], 'face')
        # the simulated hair / strap motion becomes editable keys on the control rig as well
        bs = B.basis(r) if not c.pose or c.notes.get('held_from') else {}; act = bpy.data.actions[n]; cbr = act.layers[0].strips[0].channelbag(act.slots[0]); st = 1
        for ch in ('hair', 'strap'):
            for i in (1, 2, 3):
                if f'{ch}_0{i}' in bs: q = bs[f'{ch}_0{i}'][1][::st]; fk = fr[::st]; B.vec(cbr, f'pose.bones["c_{ch}_0{i}"].rotation_quaternion', q, list(fk), [None] * len(fk), c.loop, f'c_{ch}_0{i}')
        rep[n] = AN.check(B, r) if not c.notes.get('test') else {}; store[n] = dict(n=c.n)
    print('actions', len(names), round(time.time() - t0, 1), 's'); [setattr(o, 'hide_viewport', False) for o in vis]
    for m in S['meshes'][1:]: m[0].hide_set(True)
    json.dump(rep, open(os.path.join(cache, 'clip_checks.json'), 'w'), indent=1, default=str); json.dump({n: dict(frames=c.n, form=c.form, layer=c.layer, root=c.root, speed=c.speed, entry=c.entry, exit=c.exit, interrupt=c.interrupt, desc=c.desc, group=c.group, events=c.events, contacts=c.contacts, notes=c.notes) for n, c in AN.CLIPS.items()}, open(os.path.join(cache, 'clips.json'), 'w'), indent=1, default=str)
    meta = dict(shapes=FC.SHAPES, clips={n: dict(frames=c.n, form=c.form, layer=c.layer, root=c.root, speed=c.speed, entry=c.entry, exit=c.exit, interrupt=c.interrupt, desc=c.desc, group=c.group, events=c.events, contacts=c.contacts, notes=c.notes) for n, c in AN.CLIPS.items() if n in names and not n.startswith(('face_', 'viseme_', 'tmp_'))}); md = bpy.data.texts.new('clip_metadata.json'); md.write(json.dumps(meta, indent=1, default=str))
    # ui script, sound, stage
    tx = bpy.data.texts.new('rig_ui.py'); tx.write(open(os.path.join(HERE, 'rig_ui.py')).read()); tx.use_module = True; rd = bpy.data.texts.new('README'); rd.write('MORPHRIG Operative\n\nOperative_Rig: animate with c_* controls (Sidebar > Operative).  Operative_Skeleton: 93 export bones following the rig.\nActions: <name> = editable controls, BAKED_<name> = baked export action (skeleton slot + face slot).\nOne-key reset: Operative panel > Reset pose.  Details: docs/rig_usage.md\n')
    se = sc.sequence_editor_create(); wav = os.path.join(root, 'source', 'audio', 'dialogue.wav'); st = se.strips if hasattr(se, 'strips') else se.sequences; sd = st.new_sound('dialogue', wav, 1, 0); sd.mute = True
    stage = bpy.data.collections.new('Stage'); sc.collection.children.link(stage)
    def link(o): stage.objects.link(o); return o
    for nme, loc, size, pw in (('Key', (1.8, -2.8, 3.0), 1.2, 190), ('Fill', (-2.8, -2.0, 1.6), 2.4, 60), ('Rim', (-1.2, 2.8, 2.6), 1.2, 170)): l = bpy.data.lights.new(nme, 'AREA'); l.size = size; l.energy = pw; o = link(bpy.data.objects.new(nme, l)); o.location = loc; o.rotation_euler = (Vector((0, 0, 1.0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    cam = bpy.data.cameras.new('Camera'); cam.lens = 70; co = link(bpy.data.objects.new('Camera', cam)); co.location = (1.7, -4.2, 1.5); co.rotation_euler = (Vector((0, 0, .95)) - co.location).to_track_quat('-Z', 'Y').to_euler(); sc.camera = co; w = bpy.data.worlds.new('World'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.20, .21, .23, 1); sc.render.engine = 'BLENDER_EEVEE'; sc.render.filepath = '//render/'
    mr_rig.reset_pose(rig); first = bpy.data.actions['idle_combat' if 'idle_combat' in names else names[0]]; rig.animation_data.action = first; rig.animation_data.action_slot = first.slots[0]; sc.frame_start, sc.frame_end = 0, int(first.frame_end); sc.frame_set(0)
    if skel.animation_data: skel.animation_data.action = None
    for o in bpy.context.selected_objects: o.select_set(False)
    bpy.context.view_layer.objects.active = rig; out = os.path.join(root, 'source', 'Operative.blend'); bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, relative_remap=True)
    for im in bpy.data.images:
        if im.filepath: im.filepath = bpy.path.relpath(bpy.path.abspath(im.filepath))
    for s_ in bpy.data.sounds: s_.filepath = bpy.path.relpath(bpy.path.abspath(s_.filepath))
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, relative_remap=False); print('saved', out, os.path.getsize(out) // 1024, 'KB', round(time.time() - t0, 1), 's')

if __name__ == '__main__': main()
