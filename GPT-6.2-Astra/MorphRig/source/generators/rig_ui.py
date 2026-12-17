"""Embedded rig utilities. In Blender's Text Editor use Run Script to enable the panel."""
import bpy
import math
from mathutils import Matrix, Vector

def update():
    bpy.context.view_layer.update()

def set_scalar(rig,name,value):
    rig[name]=float(value)
    rig.update_tag()
    update()

def set_pose(rig,name,matrix):
    rig.pose.bones[name].matrix=matrix
    update()

def speech(enabled):
    seq=bpy.context.scene.sequence_editor
    strip=seq.strips.get('Operative dialogue') if seq else None
    if strip:strip.mute=not enabled

def reset(rig):
    speech(False)
    if rig.animation_data: rig.animation_data.action=None
    for key in rig.keys():
        if key.startswith(('ik_','curl_','spread_','heel_roll_','toe_roll_','gaze_')):
            rig[key]=0.
    for p in rig.pose.bones: p.matrix_basis=Matrix.Identity(4)
    for ob in bpy.context.scene.objects:
        if ob.type=='MESH' and ob.parent==rig and ob.data.shape_keys:
            keys=ob.data.shape_keys
            if keys.animation_data: keys.animation_data.action=None
            for key in list(keys.key_blocks)[1:]: key.value=0
    rig.update_tag()
    update()

def switch(rig,part,side,enable,keyframe=False):
    upper,lower,end=('upper_arm','forearm','hand') if part=='arm' else ('thigh','shin','foot')
    upper,lower,end=(x+'.'+side for x in (upper,lower,end))
    target='ik_'+part+'.'+side
    pole='pole_'+part+'.'+side
    prop='ik_'+part+'_'+side
    if (rig[prop]>.5)==enable: return
    keep={n:rig.pose.bones[n].matrix.copy() for n in (upper,lower,end)}
    if enable:
        a,b,c=[keep[n].translation for n in (upper,lower,end)]
        axis=(c-a).normalized()
        tangent=b-a-axis*(b-a).dot(axis)
        if tangent.length<.00001:
            tangent=Vector((0,1 if part=='arm' else -1,0))
            tangent-=axis*tangent.dot(axis)
        m=rig.pose.bones[pole].matrix.copy()
        m.translation=b+tangent.normalized()*.32
        set_pose(rig,pole,m);set_pose(rig,target,keep[end])
        con=rig.pose.bones[lower].constraints['Two-link '+part]
        set_scalar(rig,prop,1)
        # Select the pole roll reproducing the previous elbow/knee, including on mirrored limbs.
        def error(angle):
            con.pole_angle=(angle+math.pi)%math.tau-math.pi
            update()
            return (rig.pose.bones[lower].matrix.translation-b).length_squared
        step=math.tau/12
        best=min([i*step for i in range(12)],key=error)
        for _ in range(6):
            step/=3;best=min([best+k*step for k in (-2,-1,0,1,2)],key=error)
        error(best)
        names=[pole,target]
        if keyframe: con.keyframe_insert('pole_angle')
    else:
        set_scalar(rig,prop,0)
        for n in (upper,lower,end): set_pose(rig,n,keep[n])
        names=[upper,lower,end]
    if keyframe:
        for n in names:
            p=rig.pose.bones[n]
            for prop_path in ('location','rotation_quaternion' if p.rotation_mode=='QUATERNION' else 'rotation_euler','scale'):
                p.keyframe_insert(prop_path)
        rig.keyframe_insert(data_path=f'["{prop}"]')

def expr_values(rig,preset):
    import json
    return json.loads(rig.get('expression_library','{}')).get(preset,{})

class MORPH_OT_reset(bpy.types.Operator):
    bl_idname='morphrig.reset_pose'
    bl_label='Reset to neutral'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        reset(context.object);return {'FINISHED'}

class MORPH_OT_switch(bpy.types.Operator):
    bl_idname='morphrig.match_limb'
    bl_label='Match limb'
    bl_options={'REGISTER','UNDO'}
    part:bpy.props.StringProperty()
    side:bpy.props.StringProperty()
    def execute(self,context):
        r=context.object
        switch(r,self.part,self.side,r['ik_'+self.part+'_'+self.side]<.5,context.scene.tool_settings.use_keyframe_insert_auto)
        return {'FINISHED'}

class MORPH_OT_face(bpy.types.Operator):
    bl_idname='morphrig.expression'
    bl_label='Apply expression'
    bl_options={'REGISTER','UNDO'}
    preset:bpy.props.StringProperty()
    def execute(self,context):
        r=context.object
        values=expr_values(r,self.preset)
        for ob in context.scene.objects:
            if ob.parent!=r or ob.type!='MESH' or not ob.data.shape_keys:continue
            keys=ob.data.shape_keys
            if keys.animation_data:keys.animation_data.action=None
            for block in list(keys.key_blocks)[1:]:
                block.value=values.get(block.name,0)
        update()
        return {'FINISHED'}

class MORPH_OT_play(bpy.types.Operator):
    bl_idname='morphrig.load_clip'
    bl_label='Load body and face'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        r=context.object
        a=bpy.data.actions.get(r.get('clip_picker',''))
        if not a or a.name.startswith('FACE__'):
            self.report({'WARNING'},'Select a skeletal action.');return {'CANCELLED'}
        reset(r)
        r.animation_data_create().action=a
        if a.slots:r.animation_data.action_slot=a.slots[0]
        face=bpy.data.actions.get('FACE__'+a.name)
        for ob in context.scene.objects:
            if face and ob.parent==r and ob.type=='MESH' and ob.data.shape_keys:
                data=ob.data.shape_keys.animation_data_create()
                data.action=face;data.action_slot=face.slots[0]
        speech(a.name=='dialogue')
        context.scene.frame_start=max(1,int(a.frame_range[0]))
        context.scene.frame_end=max(context.scene.frame_start+1,int(a.frame_range[1]))
        context.scene.frame_set(context.scene.frame_start)
        return {'FINISHED'}

class MORPH_PT_controls(bpy.types.Panel):
    bl_label='Operative controls'
    bl_idname='MORPH_PT_controls'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='MorphRig'
    @classmethod
    def poll(cls,context):
        return context.object and context.object.type=='ARMATURE' and 'ik_arm_L' in context.object
    def draw(self,context):
        l=self.layout;r=context.object
        l.prop_search(r,'["clip_picker"]',bpy.data,'actions',text='Action')
        l.operator('morphrig.load_clip',icon='ACTION')
        l.operator('morphrig.reset_pose',icon='LOOP_BACK')
        box=l.box();box.label(text='Expressions')
        import json
        grid=box.grid_flow(columns=2,align=True)
        for n in json.loads(r.get('expression_library','{}')):
            op=grid.operator('morphrig.expression',text=n.replace('_',' ').title());op.preset=n
        for side,title in [('L','Left'),('R','Right')]:
            box=l.box();box.label(text=title)
            line=box.row(align=True)
            for part in ('arm','leg'):
                op=line.operator('morphrig.match_limb',text=part.title()+' → '+('FK' if r['ik_'+part+'_'+side]>.5 else 'IK'))
                op.part=part;op.side=side
            for k in ('curl','spread','heel_roll','toe_roll','gaze'):
                box.prop(r,f'["{k}_{side}"]',text=k.replace('_',' ').title(),slider=True)
classes=[MORPH_OT_reset,MORPH_OT_switch,MORPH_OT_face,MORPH_OT_play,MORPH_PT_controls]
def register():
    for cls in classes:
        old=getattr(bpy.types,cls.__name__,None)
        if old:
            try: bpy.utils.unregister_class(old)
            except RuntimeError: pass
        bpy.utils.register_class(cls)
register()
