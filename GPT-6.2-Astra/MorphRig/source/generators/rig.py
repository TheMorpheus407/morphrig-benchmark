"""Construct the animator's rig and a precisely matching deformation armature."""
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector
from skeleton_schema import BONES, SOCKETS


def make_armature(name="Operative • Controls", scale=1, controls=True):
    data = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    data.display_type = 'OCTAHEDRAL'
    bpy.ops.object.mode_set(mode='EDIT')
    for name, desc in BONES.items():
        b = data.edit_bones.new(name)
        b.head = Vector(desc['head']) * scale
        b.tail = Vector(desc['tail']) * scale
        if desc['parent']:
            b.parent = data.edit_bones[desc['parent']]
    if controls:
        def ctrl(name, head, tail, parent="root"):
            b = data.edit_bones.new(name)
            b.head, b.tail, b.use_deform = head, tail, False
            b.parent = data.edit_bones[parent]
        for side, s in [('L',1),('R',-1)]:
            for part, end, pole in [('arm','hand',(s*.42,.32,1.17)),('leg','foot',(s*.11,-.43,.52))]:
                target = BONES[end+'.'+side]
                ctrl(f'pole_{part}.{side}',pole,(pole[0],pole[1]+.062,pole[2]))
                if part=='leg':
                    ctrl('foot_board.'+side,(s*.112,0,.015),(s*.112,-.14,.015))
                    ctrl('heel_pivot.'+side,(s*.112,.072,.022),(s*.112,.01,.022),'foot_board.'+side)
                    ctrl('toe_pivot.'+side,(s*.112,-.190,.022),(s*.112,-.13,.022),'heel_pivot.'+side)
                ctrl(f'ik_{part}.{side}',target['head'],target['tail'],'root' if part=='arm' else 'toe_pivot.'+side)
            ctrl('finger_dials.'+side,(s*.55,-.02,.95),(s*.55,-.02,.995))
        ctrl('gaze',(0,-.62,1.68),(0,-.62,1.74))
    bpy.ops.object.mode_set(mode='OBJECT')
    if controls:
        configure(obj)
    return obj


def pathdriver(owner, path, rig, prop, expression, index=None):
    fc = owner.driver_add(path) if index is None else owner.driver_add(path,index)
    v = fc.driver.variables.new()
    v.name = 'v'
    v.type = 'SINGLE_PROP'
    v.targets[0].id = rig
    v.targets[0].data_path = f'["{prop}"]'
    fc.driver.expression = expression


def slider(rig,k, default=0.0,low=0.0,high=1.0,desc=''):
    rig[k] = default
    rig.id_properties_ui(k).update(min=low,max=high,soft_min=low,soft_max=high,default=default,description=desc)


def shapes():
    coll = bpy.data.collections.new('Rig widgets')
    bpy.context.scene.collection.children.link(coll)
    coll.hide_render=True
    coll.hide_viewport=True
    def wire(name,verts,edges):
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata(verts,edges,[])
        ob=bpy.data.objects.new(name,mesh);coll.objects.link(ob)
        ob.hide_render=True
        return ob
    circle=[(math.cos(i*math.tau/40),math.sin(i*math.tau/40),0) for i in range(40)]
    ring=wire('WGT • ring',circle,[(i,(i+1)%40) for i in range(40)])
    octa=wire('WGT • diamond',[(1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)],
        [(a,b) for a in [0,1] for b in [2,3,4,5]]+[(a,b) for a in [2,3] for b in [4,5]])
    return ring,octa


def configure(rig):
    rig.show_in_front = True
    data=rig.data
    groups={k:data.collections.new(k) for k in ('Body FK','Face & fingers','IK goals & pivots','Props & secondary','Twist helpers')}
    ring,diamond=shapes()
    for b in data.bones:
        for c in list(b.collections):
            c.unassign(b)
        pb=rig.pose.bones[b.name]
        pb.rotation_mode='QUATERNION'
        name=b.name
        if not b.use_deform:
            group='IK goals & pivots'
            pb.custom_shape=diamond
            size=.035 if 'pivot' not in name else .016
            pb.use_custom_shape_bone_size=False;pb.custom_shape_scale_xyz=(size,)*3
        elif name.startswith(('thumb','index','middle','pinky','ring','eye','jaw')):
            group='Face & fingers'
        elif name.startswith(('cable','beacon','blade','cell')):
            group='Props & secondary'
        elif 'twist' in name:
            group='Twist helpers'
        else:
            group='Body FK'
        groups[group].assign(b)
        b.color.palette = ('THEME04' if name.endswith('.L') else 'THEME03' if name.endswith('.R') else 'THEME09') if b.use_deform else 'THEME02'
    for n,sz in [('root',.28),('gaze',.038)]:
        p=rig.pose.bones[n];p.custom_shape=ring;p.use_custom_shape_bone_size=False;p.custom_shape_scale_xyz=(sz,)*3
    for side,s in [('L',1),('R',-1)]:
        for part,end,joint in [('arm','hand','forearm'),('leg','foot','shin')]:
            switch=f'ik_{part}_{side}'
            slider(rig,switch,desc='Blend the two-link limb solver over keyed FK.')
            p=rig.pose.bones[joint+'.'+side]
            con=p.constraints.new('IK')
            con.name='Two-link '+part
            con.target=rig;con.subtarget='ik_'+part+'.'+side;con.chain_count=2;con.use_stretch=False
            con.pole_target=rig;con.pole_subtarget='pole_'+part+'.'+side
            pathdriver(con,'influence',rig,switch,'v')
            copy=rig.pose.bones[end+'.'+side].constraints.new('COPY_ROTATION')
            copy.name='Match goal orientation';copy.target=rig;copy.subtarget=con.subtarget
            copy.target_space='POSE';copy.owner_space='POSE'
            pathdriver(copy,'influence',rig,switch,'v')
        for pivot,limit in [('heel',.55),('toe',.98)]:
            k=f'{pivot}_roll_{side}'
            slider(rig,k,desc='Pitch around the sole contact in IK mode.')
            p=rig.pose.bones[pivot+'_pivot.'+side]
            p.rotation_mode='XYZ'
            pathdriver(p,'rotation_euler',rig,k,f'{limit}*v',0)
        tw=rig.pose.bones['forearm_twist.'+side].constraints.new('COPY_ROTATION')
        tw.name='Half wrist twist';tw.target=rig;tw.subtarget='hand.'+side;tw.use_x=False;tw.use_z=False
        tw.target_space='LOCAL';tw.owner_space='LOCAL';tw.influence=.5
        slider(rig,'gaze_'+side,desc='Aim this eye at the shared gaze target.')
        look=rig.pose.bones['eye.'+side].constraints.new('DAMPED_TRACK')
        look.name='Eye target';look.target=rig;look.subtarget='gaze';look.track_axis='TRACK_Y'
        pathdriver(look,'influence',rig,'gaze_'+side,'v')
        slider(rig,'curl_'+side,desc='Add finger closure over individual rotations.')
        slider(rig,'spread_'+side,low=-1.0,desc='Spread the four fingers around the middle ray.')
        # Add local rotation after FK. Dials never overwrite the keyed bone rotations.
        dial=rig.pose.bones['finger_dials.'+side]
        dial.rotation_mode='XYZ'
        pathdriver(dial,'rotation_euler',rig,'curl_'+side,f'{s*1.04}*v',2)
        pathdriver(dial,'rotation_euler',rig,'spread_'+side,'0.36*v',0)
        for fi,finger in enumerate(['pinky','ring','middle','index','thumb']):
            for i in range(1,4):
                q=rig.pose.bones[f'{finger}.{i:02}.{side}']
                c=q.constraints.new('COPY_ROTATION')
                c.name='Curl overlay';c.target=rig;c.subtarget=dial.name;c.target_space='LOCAL';c.owner_space='LOCAL'
                c.use_x=False;c.use_y=False;c.mix_mode='AFTER';c.influence=.55 if finger=='thumb' else .95
                if i==1 and fi!=2 and finger!='thumb':
                    c=q.constraints.new('COPY_ROTATION');c.name='Spread overlay';c.target=rig;c.subtarget=dial.name
                    c.target_space='LOCAL';c.owner_space='LOCAL';c.use_y=False;c.use_z=False;c.mix_mode='AFTER'
                    c.invert_x=(fi<2);c.influence=abs(fi-2)/2
    groups['Twist helpers'].is_visible=False
    data.pose_position='POSE'
    rig['unit_notes']='Metres. Object scale is global. Select root for character travel and pelvis for weight shifts.'


def document(path):
    sockets=[dict(name=n,bone=b,position_m=p,offset_from_head_m=[round(x-y,8) for x,y in zip(p,BONES[b]['head'])])
             for n,(b,p) in SOCKETS.items()]
    path.write_text(json.dumps(dict(units='Blender metres, FBX and Unreal centimetres',axes='Blender -Y forward, +Z up, +X anatomical left. All rest coordinates are armature space.',unreal_mesh_axes='Convert Blender rest positions (x,y,z) to UE mesh-local centimetres (100*x,-100*y,100*z). Component yaw -90 degrees maps mesh forward +Y to actor forward +X. Root and actor have unit scale.',deformation_bones=len(BONES),bones=[dict(name=k,unreal_name=k.replace(".","_"),**v) for k,v in BONES.items()],sockets=sockets),indent=2)+'\n')
