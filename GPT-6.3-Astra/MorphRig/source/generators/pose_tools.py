"""Run once from the Text Editor to show the Motion panel. No external dependencies."""
import bpy
from mathutils import Matrix,Vector
from math import pi
def update():
    bpy.context.view_layer.update()
def match(arm,limb,side,to_ik):
    bb=arm.pose.bones
    n,m,e,p=('arm','forearm','hand','elbow') if limb=='arm' else ('thigh','shin','foot','knee')
    top,mid,end,pole,goal=[bb[x+side] for x in (n,m,e,p,'IK_'+e)]
    c=mid.constraints['Plant'];lock=end.constraints['Plant']
    mats=[b.matrix.copy() for b in (top,mid,end)]
    if to_ik:
        goal.matrix=mats[2];update()
        a,b,d=[q.translation for q in mats]
        axis=(d-a).normalized()
        bend=b-a-axis*(b-a).dot(axis)
        if bend.length<.00001:bend=Vector((0,1 if limb=='arm' else -1,0))
        mat=pole.matrix.copy();mat.translation=b+bend.normalized()*.35;pole.matrix=mat
        update();c.influence=lock.influence=1;update()
        # Choose twist that preserves the FK hinge plane. Probe both angular signs
        # to handle mirrored limbs and differently rolled rest bones.
        observed=mid.matrix.translation-a
        observed-=axis*observed.dot(axis)
        angle=observed.angle(bend,0)
        prior=c.pole_angle
        best=float('inf');winner=prior
        for option in (prior,prior+angle,prior-angle):
            c.pole_angle=(option+pi)%(2*pi)-pi;update()
            err=(mid.matrix.translation-b).length
            if err<best:best=err;winner=c.pole_angle
        c.pole_angle=winner;update()
    else:
        c.influence=lock.influence=0
        for bone,mat in zip((top,mid,end),mats):
            update();bone.matrix=mat;update()
def reset(arm):
    if arm.animation_data:arm.animation_data.action=None
    for b in arm.pose.bones:
        b.matrix_basis=Matrix.Identity(4)
        for c in b.constraints:
            if c.name in ('Plant','Gaze'):c.influence=0
    update()
class MR_Act(bpy.types.Operator):
    bl_idname='mr.apply'
    bl_label='Motion rig'
    bl_options={'REGISTER','UNDO'}
    mode:bpy.props.StringProperty()
    def execute(self,ctx):
        arm=ctx.object
        if self.mode=='reset':reset(arm)
        elif self.mode=='variant':
            mat=bpy.data.materials['Team']
            key=mat.node_tree.nodes.get('Principled BSDF')
            alt=key.inputs['Base Color'].default_value[0]<.5
            color=(1.,.112,.024,1.) if alt else (.024,1.,.716,1.)
            key.inputs['Base Color'].default_value=color
            key.inputs['Emission Color'].default_value=color
            # The solid vertex paint view intentionally shows the source colors.
        elif self.mode=='gaze':
            for n in ['eye.L','eye.R']:
                c=arm.pose.bones[n].constraints['Gaze'];c.influence=1-c.influence
        elif self.mode=='range':
            f=arm.animation_data.action.frame_range
            ctx.scene.frame_start=int(f[0]);ctx.scene.frame_end=max(int(f[1]),2);ctx.scene.frame_set(1)
        elif self.mode=='bake':
            bpy.ops.nla.bake(frame_start=ctx.scene.frame_start,frame_end=ctx.scene.frame_end,only_selected=False,
                visual_keying=True,clear_constraints=False,bake_types={'POSE'},use_current_action=False)
            baked=arm.animation_data.action
            baked.use_fake_user=True
            # The evaluated finger tracks already contain the contribution of
            # the grip. Discard its source drivers on this baked copy.
            for layer in baked.layers:
                for strip in layer.strips:
                    for bag in strip.channelbags:
                        for curve in list(bag.fcurves):
                            if curve.data_path.startswith('pose.bones["grip.'):
                                bag.fcurves.remove(curve)
            for b in arm.pose.bones:
                for c in b.constraints:
                    if c.name in ('Plant','Gaze'):c.influence=0
                if b.name.startswith('grip'):b.matrix_basis=Matrix.Identity(4)
        else:
            limb,side,op=self.mode.split()
            match(arm,limb,side,op=='IK')
        return {'FINISHED'}
class MR_UI(bpy.types.Panel):
    bl_idname='MR_PT_handles'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Motion'
    bl_label='Operative   /   controls'
    @classmethod
    def poll(cls,c):
        return c.object and c.object.type=='ARMATURE' and c.object.pose.bones.get('IK_hand.L') is not None
    def draw(self,ctx):
        def btn(ui,text,cmd):ui.operator('mr.apply',text=text).mode=cmd
        ui=self.layout
        btn(ui,'Reset to bind pose','reset')
        if ctx.object.animation_data and ctx.object.animation_data.action:
            btn(ui,'Fit range to action','range')
        for side in ['.L','.R']:
            for limb in ['arm','leg']:
                row=ui.row(align=True);row.label(text=limb.title()+side)
                for mode in ('IK','FK'):btn(row,mode,limb+' '+side+' '+mode)
        btn(ui,'Toggle eye target','gaze')
        btn(ui,'Switch team material','variant')
        btn(ui,'Bake range to new action','bake')
        ui.label(text='Grip X • curl    Y • spread')
        ui.label(text='Heel & roll • local X')
def register():
    for cls in (MR_Act,MR_UI):
        prev=getattr(bpy.types,cls.__name__,None)
        if prev:bpy.utils.unregister_class(prev)
        bpy.utils.register_class(cls)
if __name__=='__main__':register()
