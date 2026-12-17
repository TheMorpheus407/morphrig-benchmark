"""Sample edited controls, strip the control hierarchy, export centimetre-native FBX files.

blender -b source/Operative.blend -P tools/export_and_bake.py
Use -- --only walk_f to re-export one action, or -- --bind-only for mesh FBXs.
"""
import argparse
import json
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix, Quaternion
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source/generators'))
import rig as builder
from skeleton_schema import BONES


def set_action(obj,action):
    anim=obj.animation_data_create()
    anim.action=action
    if action and action.slots:
        anim.action_slot=action.slots[0]

def neutral(rig):
    set_action(rig,None)
    for p in rig.pose.bones:
        if p.bone.use_deform or p.name.startswith(('ik_','pole_','foot_board')):
            p.matrix_basis=Matrix.Identity(4)
    for k in rig.keys():
        if k.startswith(('ik_','curl_','spread_','gaze_','toe_roll_','heel_roll_')):rig[k]=0.
    rig.update_tag()

def bake(rig,source,start,end):
    name='Baked • '+source.name
    old=bpy.data.actions.get(name)
    if old:bpy.data.actions.remove(old)
    result=bpy.data.actions.new(name);result.use_fake_user=True
    slot=result.slots.new('OBJECT',rig.name)
    strip=result.layers.new('Evaluated deformation').strips.new(type='KEYFRAME')
    bag=strip.channelbag(slot,ensure=True)
    bones=[rig.pose.bones[n] for n in BONES]
    rest=[(p.parent.bone.matrix_local.inverted()@p.bone.matrix_local if p.parent else p.bone.matrix_local).inverted() for p in bones]
    frames=np.arange(start,end+1,dtype=np.float32)
    vals=np.empty((len(bones),10,len(frames)),np.float32)
    prev=[None]*len(bones)
    neutral(rig);set_action(rig,source)
    for j,frame in enumerate(range(start,end+1)):
        bpy.context.scene.frame_set(frame)
        for i,p in enumerate(bones):
            rel=p.parent.matrix.inverted_safe()@p.matrix if p.parent else p.matrix
            loc,quat,scale=(rest[i]@rel).decompose()
            if prev[i] is not None:quat.make_compatible(prev[i])
            prev[i]=quat
            vals[i,:,j]=(*loc,*quat,*scale)
    identity=(0,0,0,1,0,0,0,1,1,1)
    for i,p in enumerate(bones):
        for c,(path,idx) in enumerate([(k,j) for k,n in [('location',3),('rotation_quaternion',4),('scale',3)] for j in range(n)]):
            values=vals[i,c,:];span=np.ptp(values);ref=identity[c]
            if np.max(abs(values-ref))<3e-6:continue
            curve=bag.fcurves.new(f'pose.bones["{p.name}"].{path}',index=idx)
            if span<2e-6:curve.keyframe_points.insert(start,float(values[0]),options={'FAST'})
            else:
                curve.keyframe_points.add(len(frames))
                curve.keyframe_points.foreach_set('co',np.column_stack((frames,values)).ravel())
                curve.keyframe_points.foreach_set('interpolation',np.full(len(frames),1,dtype=np.int32))
            curve.update()
    for mark in source.pose_markers:
        m=result.pose_markers.new(mark.name);m.frame=mark.frame
    result.use_frame_range=True;result.frame_start=start;result.frame_end=end
    return result


def copy_cm(action):
    out=action.copy()
    for layer in out.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    if curve.data_path.endswith('.location'):
                        for k in curve.keyframe_points:
                            k.co.y*=100;k.handle_left.y*=100;k.handle_right.y*=100
                        curve.update()
    return out

def selection(objects):
    for ob in bpy.context.selected_objects:ob.select_set(False)
    for ob in objects:ob.hide_set(False);ob.select_set(True)
    bpy.context.view_layer.objects.active=objects[0]

def fbx(path,objects,anim):
    selection(objects)
    bpy.ops.export_scene.fbx(filepath=str(path),check_existing=False,use_selection=True,
        object_types={'ARMATURE','MESH'},global_scale=1.0,apply_unit_scale=True,apply_scale_options='FBX_SCALE_UNITS',
        axis_forward='-Y',axis_up='Z',use_mesh_modifiers=False,mesh_smooth_type='FACE',use_triangles=True,
        add_leaf_bones=False,use_custom_props=False,armature_nodetype='NULL',primary_bone_axis='Y',secondary_bone_axis='X',
        bake_anim=anim,bake_anim_use_all_bones=True,bake_anim_use_nla_strips=False,bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=True,bake_anim_step=1,bake_anim_simplify_factor=0,path_mode='RELATIVE')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--only',nargs='+');parser.add_argument('--bind-only',action='store_true')
    parser.add_argument('--use-bakes',action='store_true')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    scene=bpy.context.scene
    rig=next(o for o in scene.objects if o.type=='ARMATURE' and 'ik_arm_L' in o)
    lods={i:[o for o in scene.objects if o.get('operative_lod')==i] for i in range(3)}
    catalog=json.loads((ROOT/'docs/animation_manifest.json').read_text())['clips']
    jobs=[] if args.bind_only else [d for d in catalog if not args.only or d['id'] in args.only]
    # Evaluate the armature, free of the cost of posing three shape-key meshes.
    for obs in lods.values():
        for ob in obs:ob.hide_viewport=True
    if not args.use_bakes and jobs:
        for info in jobs:
            n=info['id'];print('SAMPLING',n,flush=True)
            bake(rig,bpy.data.actions[n],*info['frame_range'])
        neutral(rig)
        scene.frame_set(1)
        for obs in lods.values():
            for ob in obs:ob.hide_viewport=False
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'source/Operative.blend'),compress=True)
    scene.unit_settings.scale_length=.01
    ex=builder.make_armature('Armature',100,False)
    out_mesh={}
    for i,obs in lods.items():
        out_mesh[i]=[]
        for ob in obs:
            key=ob.copy();key.data=ob.data.copy()
            key.name=f'Operative_LOD{i}_Surface'
            bpy.context.scene.collection.objects.link(key)
            key.parent=ex;key.matrix_parent_inverse=Matrix.Identity(4);key.matrix_basis=Matrix.Identity(4)
            key.data.transform(Matrix.Scale(100,4),shape_keys=True);key.data.update()
            for mod in key.modifiers:
                if mod.type=='ARMATURE':mod.object=ex
            key.hide_viewport=False;key.hide_render=False
            if key.data.shape_keys:
                set_action(key.data.shape_keys,None)
                for block in key.data.shape_keys.key_blocks:block.value=0
            out_mesh[i].append(key)
            ob.hide_viewport=True
    for im in bpy.data.images:
        if im.source=='FILE' and im.filepath:im.filepath=str(ROOT/'export/textures'/Path(im.filepath).name)
    if not args.only:
        for i,mesh in out_mesh.items():
            path=ROOT/'export'/('Operative.fbx' if i==0 else f'Operative_LOD{i}.fbx')
            fbx(path,[ex]+mesh,False)
    for info in jobs:
        n=info['id']
        a=copy_cm(bpy.data.actions['Baked • '+n])
        scene.name=n;scene.frame_start,scene.frame_end=info['frame_range']
        for p in ex.pose.bones:p.matrix_basis=Matrix.Identity(4)
        set_action(ex,a)
        face=bpy.data.actions.get('FACE__'+n)
        obs=[ex]
        if face:
            for ob in out_mesh[0]:
                keys=ob.data.shape_keys
                if keys:
                    for block in keys.key_blocks:block.value=0
                    set_action(keys,face);obs.append(ob)
        scene.frame_set(scene.frame_start)
        fbx(ROOT/'export/animations'/(n+'.fbx'),obs,True)
        set_action(ex,None);bpy.data.actions.remove(a)
        for ob in out_mesh[0]:
            if ob.data.shape_keys:set_action(ob.data.shape_keys,None)
    print('EXPORT COMPLETE',len(jobs),flush=True)
if __name__=='__main__':main()
