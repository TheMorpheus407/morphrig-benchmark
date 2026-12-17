"""Non-deforming handles. Targets live under root so that a hip adjustment preserves contact."""
from studio import *
from math import sin,cos,tau
from mathutils import Euler
def build(arm):
    active(arm)
    a=arm.data
    cats={n:a.collections.new(n) for n in ('01 · Body FK','02 · IK and look','03 · Hands','04 · Expression','05 · Attachments')}
    bpy.ops.object.mode_set(mode='EDIT')
    def target(name,location,parent='root',size=.05,end=None):
        b=a.edit_bones.new(name);b.head=location;b.tail=end if end is not None else V(location)+V((0,0,size))
        b.parent=a.edit_bones[parent];b.use_deform=False
    for s,d in rig.sides:
        target('heel'+d,(.11*s,.055,0),size=.075)
        target('roll'+d,(.11*s,-.136,0),'heel'+d,size=.07)
        target('IK_foot'+d,pos('foot'+d),'roll'+d,end=rig.tips['foot'+d])
        target('IK_hand'+d,pos('hand'+d),end=rig.tips['hand'+d])
        target('knee'+d,(s*.145,-.47,.515))
        target('elbow'+d,(s*.39,.48,1.1))
        target('grip'+d,(s*.408,0,.825),'hand'+d)
    target('look',(0,-.55,1.66),size=.1)
    bpy.ops.object.mode_set(mode='POSE')
    for s,d in rig.sides:
        for b,j,f,p in [('arm','forearm','hand','elbow'),('thigh','shin','foot','knee')]:
            ik=arm.pose.bones[j+d].constraints.new('IK')
            ik.name='Plant';ik.target=arm;ik.subtarget='IK_'+f+d;ik.pole_target=arm;ik.pole_subtarget=p+d
            ik.chain_count=2;ik.use_stretch=False;ik.influence=0
            c=arm.pose.bones[f+d].constraints.new('COPY_ROTATION')
            c.name='Plant';c.target=arm;c.subtarget='IK_'+f+d;c.influence=0
        for dig,name in enumerate(rig.digits):
            for i in [1,2,3]:
                pb=arm.pose.bones[name+str(i)+d]
                c=pb.constraints.new('TRANSFORM')
                c.name='Grip';c.target=arm;c.subtarget='grip'+d
                c.target_space='LOCAL';c.owner_space='LOCAL';c.map_from='ROTATION';c.map_to='ROTATION';c.mix_mode_rot='AFTER'
                c.from_min_x_rot=-1;c.from_max_x_rot=1;c.from_min_y_rot=-1;c.from_max_y_rot=1
                c.map_to_x_from='Y';c.map_to_z_from='X'
                curl=(s*math.radians([63,82,48][i-1]) if dig else s*.44)
                fan=.22*(dig-2.5) if i==1 else 0
                c.to_min_x_rot=-fan;c.to_max_x_rot=fan
                c.to_min_z_rot=-curl;c.to_max_z_rot=curl
        eye=arm.pose.bones.get('eye'+d)
        if eye:
            c=eye.constraints.new('DAMPED_TRACK')
            c.name='Gaze';c.target=arm;c.subtarget='look';c.track_axis='TRACK_NEGATIVE_Y';c.influence=0
    bpy.ops.object.mode_set(mode='OBJECT')
    # Lightweight curve glyphs are datablocks only. They are never rendered.
    def widget(name,vs,edges):
        data=bpy.data.meshes.new(name);data.from_pydata(vs,edges,[])
        o=bpy.data.objects.new(name,data)
        return o
    ring=widget('Orbit',[(sin(i*tau/32),0,cos(i*tau/32)) for i in range(32)],[(i,(i+1)%32) for i in range(32)])
    gem=widget('Diamond',[(s*(axis==0),s*(axis==1),s*(axis==2)) for axis in range(3) for s in (-1,1)],[(i,j) for i in range(6) for j in range(i) if i//2!=j//2])
    for pb in arm.pose.bones:
        b=pb.bone;n=b.name
        if n.startswith(tuple(rig.digits)) or n.startswith('grip'):idx=2
        elif not b.use_deform:idx=1
        elif n.startswith(('tab','tail','blade','cell','beacon','emitter','fx')):idx=4
        elif n not in rig.tips:idx=3
        else:idx=0
        for c in list(b.collections):c.unassign(b)
        list(cats.values())[idx].assign(b)
        b.color.palette=['THEME04','THEME03','THEME09','THEME02','THEME01'][idx]
        if not b.use_deform or n in ('root','pelvis','spine','chest','head','neck'):
            pb.custom_shape=ring if b.use_deform or n.startswith(('grip','heel','roll')) else gem
            pb.use_custom_shape_bone_size=False
            r={'root':.34,'pelvis':.202,'spine':.162,'chest':.2,'head':.136,'neck':.074}.get(n,.051)
            pb.custom_shape_scale_xyz=(r,)*3
            if n.startswith(('grip','heel','roll')):pb.rotation_mode='XYZ'
    list(cats.values())[3].is_visible=False
    a.display_type='OCTAHEDRAL'
    bpy.data.texts.load(str(Path(__file__).with_name('pose_tools.py'))).use_module=False
