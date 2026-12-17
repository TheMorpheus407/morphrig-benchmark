"""Skeleton construction, dense skeletal track writing and FBX publication."""
from pathlib import Path
import bpy,sys,math
from mathutils import Matrix as M, Vector as V, Quaternion as Q
import rig
from rig import bones,pos,rot,zero
root=Path(__file__).resolve().parents[2]
def active(ob):
    if bpy.context.object and bpy.context.object.mode!='OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active=ob
    ob.select_set(True)
def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    s.unit_settings.system='METRIC'
    s.render.fps=30
    s.render.fps_base=1
    s.frame_start=1
    s.frame_end=115
    return s
def armature(name='Armature'):
    a=bpy.data.armatures.new(name)
    ob=bpy.data.objects.new(name,a)
    bpy.context.collection.objects.link(ob)
    active(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    for b,(parent,p) in bones.items():
        eb=a.edit_bones.new(b)
        eb.head=p
        eb.tail=rig.tips.get(b,p+V((0,.014,0)))
        if parent: eb.parent=a.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    a.display_type='STICK'
    return ob
def bind(o,arm):
    m=o.modifiers.new('Skin','ARMATURE')
    m.object=arm
    o.parent=arm
def local(solved,face):
    ans={}
    for b in bones:
        if b not in solved:
            v,r=face.get(b,(zero,zero))
            ans[b]=(V(v),rot(r));continue
        parent,p=bones[b]
        mat=solved[b]
        if parent:
            mat=solved[parent].inverted()@mat
            ans[b]=(mat.translation-p+pos(parent),mat.to_quaternion())
        else:
            ans[b]=(mat.translation,mat.to_quaternion())
    return ans
def basis(arm):
    return {b.name:b.matrix_local.to_quaternion() for b in arm.data.bones}
def apply_pose(arm,localpose):
    for b,pb in arm.pose.bones.items():
        if b not in localpose:continue
        v,q=localpose[b]; a=pb.bone.matrix_local.to_quaternion()
        pb.location=a.inverted()@v
        pb.rotation_quaternion=a.inverted()@q@a
def action(arm,name,frames,markers=(),scale=1):
    """Samples are parent-relative pivot deltas in unrolled rest space."""
    a=bpy.data.actions.new(name); a.use_fake_user=True
    slot=a.slots.new('OBJECT',arm.name)
    bag=a.layers.new('Take').strips.new(type='KEYFRAME').channelbag(slot,ensure=True)
    for n,h in basis(arm).items():
        if n not in bones:continue
        inv=h.inverted(); loc=[]; quat=[]
        group=bag.groups.new(n)
        for f in frames:
            v,q=f[n]
            r=inv@q@h
            if quat and quat[-1].dot(r)<0:r.negate()
            quat.append(r)
            loc.append(inv@v*scale)
        for channel,data in [('location',loc),('rotation_quaternion',quat)]:
            if channel=='location' and n not in ('root','pelvis','cell','beacon','blade') and n in rig.tips:continue

            for i,values in enumerate(zip(*data)):
                fcurve=bag.fcurves.new('pose.bones["'+n+'"].'+channel,index=i)
                fcurve.group=group
                fcurve.keyframe_points.add(len(values))
                fcurve.keyframe_points.foreach_set('co',[x for f,val in enumerate(values,1) for x in (f,val)])
                for key in fcurve.keyframe_points:key.interpolation='LINEAR'
                fcurve.update()
    for e in markers:
        a.pose_markers.new(e['name']).frame=e['frame']
    return a
def use(arm,a):
    ad=arm.animation_data_create()
    ad.action=a
    if a:ad.action_slot=a.slots[0]
def export(arm,path,mesh=None,a=None):
    s=bpy.context.scene
    active(arm)
    use(arm,a)
    for b in arm.pose.bones:b.matrix_basis=M.Identity(4)
    if mesh:mesh.select_set(True)
    s.frame_start=1;s.frame_end=max(2,int(a.frame_range[1])) if a else 1
    s.frame_set(1)
    bpy.ops.export_scene.fbx(filepath=str(path),use_selection=True,object_types={'ARMATURE','MESH'},
        axis_forward='-Y',axis_up='Z',apply_unit_scale=True,colors_type='LINEAR',
        mesh_smooth_type='FACE',add_leaf_bones=False,bake_anim=bool(a),bake_anim_use_all_actions=False,
        bake_anim_use_nla_strips=False,bake_anim_simplify_factor=0,use_triangles=True,path_mode='STRIP')
def centimeters(arm,meshes):
    s=bpy.context.scene;s.unit_settings.scale_length=.01
    active(arm)
    bpy.ops.object.mode_set(mode='EDIT')
    for b in arm.data.edit_bones:
        b.tail*=100;b.head*=100
    bpy.ops.object.mode_set(mode='OBJECT')
    for ob in meshes:ob.data.transform(M.Scale(100,4))
