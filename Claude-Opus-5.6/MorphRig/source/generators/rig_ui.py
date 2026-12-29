# MORPHRIG animator panel (View3D > Sidebar > Operative).  Embedded in Operative.blend as text "rig_ui.py".
# If Blender blocks auto-run: open the Text Editor, choose rig_ui.py, press Run.  The rig itself needs no script.
import bpy, json, math
from mathutils import Matrix, Quaternion

RIG, SKEL, S = 'Operative_Rig', 'Operative_Skeleton', 'c_settings'
FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')

def rig(): return bpy.data.objects.get(RIG)
def skel(): return bpy.data.objects.get(SKEL)
def upd(): rig().update_tag(); bpy.context.view_layer.update()
def rot_to(pb, R, parent):
    """local quaternion that gives control pb the armature-space rotation R under `parent`"""
    b = rig().data.bones; rest = b[parent.name].matrix_local.to_quaternion().inverted() @ b[pb.name].matrix_local.to_quaternion(); return ((parent.matrix.to_quaternion() @ rest).inverted() @ R).normalized()

def key(pb, path): 
    if bpy.context.scene.tool_settings.use_keyframe_insert_auto: pb.keyframe_insert(path)

def arm_fk_from_ik(side):
    p = rig().pose.bones; upd(); R = {b: p[f'o_{b}_{side}'].matrix.to_quaternion() for b in ('upperarm', 'lowerarm', 'hand')}; par = 'o_clavicle_' + side
    q = {}
    for b in ('upperarm', 'lowerarm', 'hand'): q[b] = rot_to(p[f'c_{b}_fk_{side}'], R[b], p[par]); par = f'o_{b}_{side}'
    for b, v in q.items(): c = p[f'c_{b}_fk_{side}']; c.rotation_quaternion = v; key(c, 'rotation_quaternion')
    p[S]['arm_ik_' + side] = 0.0; key(p[S], f'["arm_ik_{side}"]'); upd()

def arm_ik_from_fk(side):
    p = rig().pose.bones; upd(); M = p['o_hand_' + side].matrix.copy(); sh, el, wr = p['o_upperarm_' + side].head.copy(), p['o_lowerarm_' + side].head.copy(), p['o_hand_' + side].head.copy(); mid = (sh + wr) * .5; d = el - mid; d = d.normalized() if d.length > .004 else -(p['o_clavicle_' + side].matrix.to_3x3().col[2])
    p['c_hand_ik_' + side].matrix = M; upd(); p['c_elbow_pole_' + side].matrix = Matrix.Translation(mid + d * .55); key(p['c_hand_ik_' + side], 'location'); key(p['c_hand_ik_' + side], 'rotation_quaternion'); key(p['c_elbow_pole_' + side], 'location'); p[S]['arm_ik_' + side] = 1.0; key(p[S], f'["arm_ik_{side}"]'); upd()

def leg_fk_from_ik(side):
    p = rig().pose.bones; upd(); R = {b: p[f'o_{b}_{side}'].matrix.to_quaternion() for b in ('thigh', 'calf', 'foot', 'ball')}; par = 'o_pelvis'; q = {}
    for b in ('thigh', 'calf', 'foot', 'ball'): q[b] = rot_to(p[f'c_{b}_fk_{side}'], R[b], p[par]); par = f'o_{b}_{side}'
    for b, v in q.items(): c = p[f'c_{b}_fk_{side}']; c.rotation_quaternion = v; key(c, 'rotation_quaternion')
    p[S]['leg_ik_' + side] = 0.0; key(p[S], f'["leg_ik_{side}"]'); upd()

def leg_ik_from_fk(side):
    r = rig(); p, b = r.pose.bones, r.data.bones; upd(); F = p['o_foot_' + side].matrix.copy(); T = p['o_ball_' + side].matrix.copy(); hip, kn, an = p['o_thigh_' + side].head.copy(), p['o_calf_' + side].head.copy(), p['o_foot_' + side].head.copy(); c = p['c_foot_ik_' + side]
    for k in ('roll', 'toe_tip', 'heel_twist', 'ball_twist', 'bank', 'ankle_pitch'): c[k] = 0.0
    c.matrix = F @ b['o_foot_' + side].matrix_local.inverted() @ b[c.name].matrix_local; upd(); t = p['c_toe_' + side]; t.matrix = T @ b['o_ball_' + side].matrix_local.inverted() @ b[t.name].matrix_local; upd(); mid = (hip + an) * .5; d = kn - mid; d = d.normalized() if d.length > .004 else -(p['o_pelvis'].matrix.to_3x3().col[1]); p['c_knee_pole_' + side].matrix = Matrix.Translation(mid + d * .7)
    for q, a in ((c, 'location'), (c, 'rotation_quaternion'), (t, 'rotation_quaternion'), (p['c_knee_pole_' + side], 'location')): key(q, a)
    p[S]['leg_ik_' + side] = 1.0; key(p[S], f'["leg_ik_{side}"]'); upd()

def reset_pose(selected_only=False):
    for pb in rig().pose.bones:
        if selected_only and not getattr(pb, 'select', False): continue
        pb.matrix_basis.identity()
        for k in pb.keys():
            try: pb[k] = type(pb[k])(pb.id_properties_ui(k).as_dict().get('default', 0))
            except Exception: pass
    upd()

def face_values(ob):
    return {k.name: k.value for k in ob.data.shape_keys.key_blocks if k.name != 'Basis'}

def rebake(name):
    """evaluate the control action `name` and rewrite BAKED_<name> (deform skeleton + face morph slot)"""
    r, k = rig(), skel(); act = bpy.data.actions[name]; r.animation_data_create(); r.animation_data.action = None; reset_pose(); r.animation_data.action = act; r.animation_data.action_slot = act.slots[0]; M = json.loads(r['export_map']); sc = bpy.context.scene; f0, f1 = int(act.frame_start), int(act.frame_end); bn = k.data.bones; par = {b.name: b.parent.name if b.parent else None for b in bn}; rl = {b.name: (b.parent.matrix_local.inverted() @ b.matrix_local) if b.parent else b.matrix_local.copy() for b in bn}
    mesh = bpy.data.objects['Operative_LOD0']; dg = bpy.context.evaluated_depsgraph_get(); ch, face = {n: [] for n in M}, []
    for f in range(f0, f1 + 1):
        sc.frame_set(f); W = {n: r.pose.bones[t].matrix.copy() for n, t in M.items()}
        for n in M: L = (W[par[n]].inverted() @ W[n]) if par[n] else W[n]; ch[n].append(rl[n].inverted() @ L)
        dg = bpy.context.evaluated_depsgraph_get(); face.append(face_values(mesh.evaluated_get(dg)))
    old = bpy.data.actions.get('BAKED_' + name); 
    if old: bpy.data.actions.remove(old)
    a = bpy.data.actions.new('BAKED_' + name); a.use_fake_user = True; a.use_frame_range = True; a.frame_start, a.frame_end = f0, f1; a.use_cyclic = act.use_cyclic; strip = a.layers.new('Baked').strips.new(type='KEYFRAME'); s1 = a.slots.new('OBJECT', 'Skeleton'); s2 = a.slots.new('KEY', 'Face'); cb = strip.channelbag(s1, ensure=True); cf = strip.channelbag(s2, ensure=True)
    def put(bag, path, i, v):
        c = bag.fcurves.new(path, index=i); fr = list(range(f0, f1 + 1))
        if max(v) - min(v) < 1e-7: fr, v = [f0, f1], [v[0], v[-1]]
        c.keyframe_points.add(len(fr)); c.keyframe_points.foreach_set('co', [x for p in zip(fr, v) for x in p]); c.keyframe_points.foreach_set('interpolation', [1] * len(fr)); c.update()
    for n, L in ch.items():
        q = [m.to_quaternion() for m in L]
        for i in range(1, len(q)):
            if q[i].dot(q[i - 1]) < 0: q[i].negate()
        for i in range(3):
            v = [m.translation[i] for m in L]
            if n == 'root' or max(map(abs, v)) > 2e-5: put(cb, f'pose.bones["{n}"].location', i, v)
        for i in range(4): put(cb, f'pose.bones["{n}"].rotation_quaternion', i, [x[i] for x in q])
    for s in face[0]:
        v = [f[s] for f in face]
        if max(map(abs, v)) > 1e-4: put(cf, f'key_blocks["{s}"].value', 0, v)
    return a

def op(idname, label, fn, doc=''):
    def execute(self, ctx): fn(self, ctx); return {'FINISHED'}
    return type('MORPHRIG_OT_' + idname, (bpy.types.Operator,), dict(bl_idname='morphrig.' + idname, bl_label=label, bl_description=doc, bl_options={'REGISTER', 'UNDO'}, execute=execute, __annotations__=dict(side=bpy.props.StringProperty(default='l'), arg=bpy.props.StringProperty(default=''))))

def _act(self, ctx):
    a = rig().animation_data.action if rig().animation_data else None
    if a: rebake(a.name); self.report({'INFO'}, 'rebaked BAKED_' + a.name)
def _all(self, ctx):
    n = 0
    for a in [a for a in bpy.data.actions if bpy.data.actions.get('BAKED_' + a.name)]: rebake(a.name); n += 1
    self.report({'INFO'}, f'rebaked {n} actions')
def _play(self, ctx):
    a = bpy.data.actions[self.arg]; r = rig(); r.animation_data_create(); r.animation_data.action = None; reset_pose(); r.animation_data.action = a          # reset first: channels an action does not key must not inherit the previous clip
    r.animation_data.action_slot = a.slots[0]; ctx.scene.frame_start, ctx.scene.frame_end = int(a.frame_start), int(a.frame_end); ctx.scene.frame_set(int(a.frame_start))

def set_team(b):
    """swap the material set on every LOD; slots, mesh and rig stay untouched"""
    for i in range(3):
        o = bpy.data.objects.get(f'Operative_LOD{i}')
        for sl in (o.material_slots if o else []):
            n = sl.material.name.replace('_TeamB', ''); m = bpy.data.materials.get(n + ('_TeamB' if b else ''))
            if m: sl.material = m

OPS = [op('arm_ik2fk', 'FK > match IK', lambda s, c: arm_fk_from_ik(s.side), 'Copy the current IK arm onto the FK controls and switch to FK'), op('arm_fk2ik', 'IK > match FK', lambda s, c: arm_ik_from_fk(s.side), 'Move hand target and elbow pole onto the FK arm and switch to IK'),
       op('leg_ik2fk', 'FK > match IK', lambda s, c: leg_fk_from_ik(s.side), 'Copy the current IK leg onto the FK controls and switch to FK'), op('leg_fk2ik', 'IK > match FK', lambda s, c: leg_ik_from_fk(s.side), 'Move foot target, toe and knee pole onto the FK leg and switch to IK'),
       op('reset', 'Reset pose', lambda s, c: reset_pose(), 'Return every control and slider to the rest pose'), op('reset_sel', 'Reset selected', lambda s, c: reset_pose(True), 'Reset only the selected controls'), op('team_a', 'Team A', lambda s, c: set_team(False), 'Cyan accent, triangle icon'), op('team_b', 'Team B', lambda s, c: set_team(True), 'Orange accent, square icon'), op('rebake', 'Rebake active action', _act, 'Evaluate the rig and rewrite BAKED_<action>'), op('rebake_all', 'Rebake all actions', _all, 'Rebuild every baked action'), op('load', 'Load action', _play, 'Assign a control action to the rig and set the frame range')]

class MORPHRIG_PT_panel(bpy.types.Panel):
    bl_label = 'Operative Rig'; bl_idname = 'MORPHRIG_PT_panel'; bl_space_type = 'VIEW_3D'; bl_region_type = 'UI'; bl_category = 'Operative'
    def draw(self, ctx):
        r = rig(); L = self.layout
        if not r: L.label(text='Operative_Rig not found'); return
        p = r.pose.bones; s = p[S]; row = L.row(align=True); row.operator('morphrig.reset'); row.operator('morphrig.reset_sel')
        for t, lim in (('Arms', 'arm'), ('Legs', 'leg')):
            b = L.box(); b.label(text=t)
            for side, n in (('l', 'Left'), ('r', 'Right (cyber)')): row = b.row(align=True); row.prop(s, f'["{lim}_ik_{side}"]', text=n + ' IK', slider=True); o = row.operator(f'morphrig.{lim}_ik2fk', text='to FK'); o.side = side; o = row.operator(f'morphrig.{lim}_fk2ik', text='to IK'); o.side = side
            if lim == 'arm': row = b.row(align=True); row.prop(s, '["hand_space_l"]', text='L space'); row.prop(s, '["hand_space_r"]', text='R space')
            else:
                for side in 'lr':
                    c = p['c_foot_ik_' + side]; col = b.column(align=True); col.label(text='Foot ' + side.upper()); row = col.row(align=True)
                    for k in ('roll', 'toe_tip', 'bank'): row.prop(c, f'["{k}"]', text=k)
                    row = col.row(align=True)
                    for k in ('heel_twist', 'ball_twist', 'ankle_pitch'): row.prop(c, f'["{k}"]', text=k)
        b = L.box(); b.label(text='Head / gaze')
        for k in ('head_follow', 'look_head', 'eye_track'): b.prop(s, f'["{k}"]', text=k, slider=True)
        b = L.box(); b.label(text='Props'); b.prop(s, '["blade"]', text='Blade extension', slider=True); row = b.row(align=True); row.prop(s, '["cell_space"]', text='Cell space'); row.prop(s, '["beacon_space"]', text='Beacon space')
        for side in 'lr':
            b = L.box(); b.label(text='Fingers ' + side.upper()); c = p['c_fingers_' + side]; col = b.column(align=True)
            for f in FINGERS: col.prop(c, f'["curl_{f}"]', text=f, slider=True)
            row = col.row(align=True); row.prop(c, '["spread"]', text='spread'); row.prop(c, '["thumb_opp"]', text='thumb opp.')
        b = L.box(); b.label(text='Team material'); row = b.row(align=True); row.operator('morphrig.team_a'); row.operator('morphrig.team_b')
        b = L.box(); b.label(text='Actions'); b.operator('morphrig.rebake'); b.operator('morphrig.rebake_all')

class MORPHRIG_PT_face(bpy.types.Panel):
    bl_label = 'Operative Face'; bl_idname = 'MORPHRIG_PT_face'; bl_space_type = 'VIEW_3D'; bl_region_type = 'UI'; bl_category = 'Operative'; bl_options = {'DEFAULT_CLOSED'}
    def draw(self, ctx):
        r = rig(); 
        if not r: return
        c = r.pose.bones['c_face']; col = self.layout.column(align=True)
        for k in ('jaw', 'tongue_up', 'tongue_out', 'tongue_back'): col.prop(c, f'["{k}"]', text=k, slider=True)
        ks = sorted(k for k in c.keys() if k not in ('jaw', 'tongue_up', 'tongue_out', 'tongue_back') and 'mid' not in k)
        for k in [k for k in ks if k.endswith('_l')]: row = col.row(align=True); row.prop(c, f'["{k}"]', text=k, slider=True); row.prop(c, f'["{k[:-2]}_r"]', text=k[:-2] + '_r', slider=True)
        for k in [k for k in ks if k[-2:] not in ('_l', '_r')]: col.prop(c, f'["{k}"]', text=k, slider=True)

class MORPHRIG_PT_library(bpy.types.Panel):
    bl_label = 'Operative Clips'; bl_idname = 'MORPHRIG_PT_library'; bl_space_type = 'VIEW_3D'; bl_region_type = 'UI'; bl_category = 'Operative'; bl_options = {'DEFAULT_CLOSED'}
    def draw(self, ctx):
        col = self.layout.column(align=True)
        for a in sorted((a.name for a in bpy.data.actions if not a.name.startswith('BAKED_'))): col.operator('morphrig.load', text=a).arg = a

CLS = OPS + [MORPHRIG_PT_panel, MORPHRIG_PT_face, MORPHRIG_PT_library]
def register():
    for c in CLS:
        try: bpy.utils.unregister_class(c)
        except Exception: pass
        bpy.utils.register_class(c)
if __name__ == '__main__': register()
