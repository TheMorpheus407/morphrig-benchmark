"""Run this Text Editor script to add the Tessera panel to the 3D View sidebar."""

import math

import bpy
from mathutils import Matrix, Quaternion, Vector


CHAINS = {
    'hand': ('upper_arm', 'forearm', 'hand', 'elbow'),
    'foot': ('thigh', 'shin', 'foot', 'knee'),
}


def _rig(context):
    obj = context.object
    return obj if obj and obj.type == 'ARMATURE' and 'CTRL_foot.L' in obj.pose.bones else None


def _evaluate(rig):
    rig.update_tag()
    bpy.context.view_layer.update()


def _radial(start, end, point):
    axis = (end-start).normalized()
    radial = point - start - axis * (point-start).dot(axis)
    return axis, radial


def match_limb(rig, kind, side, use_ik):
    upper, lower, tip, pole_name = (f'{name}.{side}' for name in CHAINS[kind])
    pbs = rig.pose.bones
    control = pbs[f'CTRL_{kind}.{side}']
    pole = pbs[f'CTRL_{pole_name}']
    chain = [pbs[name] for name in (upper, lower, tip)]
    _evaluate(rig)
    matrices = [bone.matrix.copy() for bone in chain]
    if use_ik:
        if kind == 'foot':
            control['Foot Roll'] = 0.0
        control.matrix = matrices[2]
        points = [matrix.translation for matrix in matrices]
        axis, elbow = _radial(*points)
        if elbow.length < 1e-5:
            _, elbow = _radial(points[0], points[2], pole.head)
        desired = elbow.normalized()
        pole_matrix = pole.matrix.copy()
        control['IK'] = 1.0

        def evaluate_pole(angle):
            facing = Quaternion(axis, angle) @ desired
            pole_matrix.translation = points[0].lerp(points[2], .5) + facing * .36
            pole.matrix = pole_matrix
            _evaluate(rig)
            return (chain[1].head - points[1]).length_squared

        offset = 0.0
        step = math.tau / 12
        offset = min((index*step for index in range(12)), key=evaluate_pole)
        for _ in range(4):
            step /= 4
            offset = min((offset+index*step for index in range(-4, 5)), key=evaluate_pole)
        evaluate_pole(offset)
    else:
        control['IK'] = 0.0
        _evaluate(rig)
        for bone, matrix in zip(chain, matrices):
            bone.matrix = matrix
            _evaluate(rig)


def reset_pose(rig):
    if rig.animation_data:
        rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
        for name in ('IK','Foot Roll','Curl','Spread','Look'):
            if name in pb:
                pb[name] = 0.0
    _evaluate(rig)


class TESSERA_OT_match(bpy.types.Operator):
    bl_idname = 'tessera.match_limb'
    bl_label = 'Match Tessera Limb'
    bl_options = {'REGISTER','UNDO'}

    kind: bpy.props.StringProperty()
    side: bpy.props.StringProperty()
    use_ik: bpy.props.BoolProperty()

    @classmethod
    def poll(cls, context):
        return _rig(context) is not None

    def execute(self, context):
        match_limb(context.object, self.kind, self.side, self.use_ik)
        return {'FINISHED'}


class TESSERA_OT_reset(bpy.types.Operator):
    bl_idname = 'tessera.reset_pose'
    bl_label = 'Tessera Reset Pose'
    bl_options = {'REGISTER','UNDO'}

    @classmethod
    def poll(cls, context):
        return _rig(context) is not None

    def execute(self, context):
        reset_pose(context.object)
        return {'FINISHED'}


class TESSERA_OT_team(bpy.types.Operator):
    bl_idname = 'tessera.set_team'
    bl_label = 'Set Tessera Team Accent'
    bl_options = {'UNDO'}

    amber: bpy.props.BoolProperty()

    def execute(self, context):
        mat = bpy.data.materials.get('accent')
        rgb = mat['team_2_srgb' if self.amber else 'team_1_srgb']
        rgba = tuple(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in rgb) + (1.0,)
        mat.diffuse_color = rgba
        node = mat.node_tree.nodes['Principled BSDF']
        node.inputs['Base Color'].default_value = rgba
        node.inputs['Emission Color'].default_value = rgba
        for obj in bpy.data.objects:
            if obj.get('team_icon') == 'B':
                obj.hide_set(not self.amber)
                obj.hide_render = not self.amber
        return {'FINISHED'}


class TESSERA_PT_rig(bpy.types.Panel):
    bl_label = 'Tessera'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Tessera'

    @classmethod
    def poll(cls, context):
        return _rig(context) is not None

    def draw(self, context):
        rig = context.object
        layout = self.layout
        layout.operator('tessera.reset_pose', icon='LOOP_BACK')
        if rig.animation_data:
            layout.prop_search(rig.animation_data, 'action', bpy.data, 'actions', text='Action')
        group = layout.column(align=True)
        for name in ('Core / FK','IK Targets','Hand FK','Face','Attachments'):
            group.prop(rig.data.collections[name], 'is_visible', text=name)
        for side, label in (('L','Left'),('R','Right')):
            box = layout.box()
            box.label(text=f'{label} limbs')
            for kind in CHAINS:
                row = box.row(align=True)
                row.label(text=kind.title())
                for active in (False, True):
                    op = row.operator('tessera.match_limb', text='IK' if active else 'FK')
                    op.kind, op.side, op.use_ik = kind, side, active
                pb = rig.pose.bones[f'CTRL_{kind}.{side}']
                for prop in ('IK','Curl','Spread','Foot Roll'):
                    if prop in pb:
                        box.prop(pb, f'["{prop}"]', text=prop, slider=True)
            eye = rig.pose.bones.get(f'CTRL_eye.{side}')
            if eye:
                box.prop(eye, '["Look"]', text='Eye Target')
        layout.prop(rig.pose.bones['CTRL_look'], '["Look"]', text='Head Target')
        row = layout.row(align=True)
        row.operator('tessera.set_team', text='Lagoon').amber = False
        row.operator('tessera.set_team', text='Signal Amber').amber = True


CLASSES = (TESSERA_OT_match, TESSERA_OT_reset, TESSERA_OT_team, TESSERA_PT_rig)


def register():
    for cls in CLASSES:
        prior = getattr(bpy.types, cls.__name__, None)
        if prior:
            bpy.utils.unregister_class(prior)
    for cls in CLASSES:
        bpy.utils.register_class(cls)


if __name__=='__main__':
    register()
