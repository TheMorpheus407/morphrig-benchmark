"""Generate the editable asset, then publish the mesh and animation FBXs.
blender -b --factory-startup --python-exit-code 1 -P tools/export_and_bake.py
With -- --source: build .blend only. With -- --publish: re-export that file.
"""
import os,sys,json
from pathlib import Path
src=Path(__file__).resolve().parents[1]/'source'
sys.path.insert(0,str(src/'generators'))
from studio import *
import body,model,motion,face,stage,finishing,handles,catalog
args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
for folder in ('source/textures','docs','export/textures','export/controls','export/animations','unreal/Content/Catalog'):
    (root/folder).mkdir(exist_ok=True,parents=True)
def skeleton():
    entries=[]
    for n,(parent,p) in bones.items():
        entries.append(dict(name=n,unreal=n.replace('.','_'),parent=parent,head=list(p),tail=list(rig.tips.get(n,p+V((0,.014,0))))))
    info=dict(blender='Metres. Ground origin. +Z up, -Y forward, +X character left. Object rotation zero, scale 1. Bone local Y runs head to tail. Zero edit roll.',
              fbx='Coordinates in cm, -Y forward and Z up. Export copy changes scene units to 0.01 and applies x100 to vertices, joint positions and translation keys.',
              unreal='Centimetres, import scale 1, Y forward, X character left, Z up. Showcase mesh yaw -90 degrees. Bone periods convert to underscores.',
              bones=entries,root='root',anchor_type='Skeletal bone sockets, zero local offsets. Use the Unreal names with GetSocketTransform.',
              sockets=dict(hand_left='hand_L',hand_right='hand_R',emitter_muzzle='emitter',blade_base='blade',blade_tip='blade_tip',cell='cell',beacon='beacon',chest_effect='fx',ground_effect='root'))
    (root/'docs/skeleton_and_sockets.json').write_text(json.dumps(info,indent=2)+'\n')
def build():
    sc=clear()
    sc.render.use_persistent_data=True
    sc.render.film_transparent=False
    data=model.Mesh()
    body.build(data)
    rig.preserve_volume(data)
    face.build(data)
    ob=data.create()
    finishing.unwrap(ob);finishing.surface(ob)
    parts=finishing.lods(ob)
    finishing.report(parts);skeleton()
    arm=armature()
    for i,o in enumerate(parts):
        bind(o,arm)
        if i:
            o.hide_set(True);o.hide_render=True
    handles.build(arm)
    info=[]
    rows=list(map(catalog.describe,catalog.inventory))
    held={}
    for row in rows:
        n=row['id']
        print('Scoring',n,flush=True)
        ff=catalog.frames(row,motion.sample)
        if n.startswith('death_'):held[n.replace('death','dead')]=ff[-1]
        if n.startswith('dead_'):ff=[held[n]]
        a=action(arm,n,ff,row['events'])
        a['intent']=row['intent']
        a['root_policy']=row['root_movement']
        a['speed_cm_s']=row['speed'];a['loop']=row['loop']
        info.append(row)
    for n in catalog.controls:
        action(arm,'Face_'+n,catalog.facial(n))
    catalog.write(info)
    stage.setup((1200,1400),12,True)
    stage.frame(-16)
    sc.cycles.denoiser='OPTIX';sc.cycles.denoising_use_gpu=True
    use(arm,bpy.data.actions['idle_relaxed']);sc.frame_set(1)
    sc.render.fps=30
    sc.frame_end=114
    sc.render.filepath='//../presentation/Frame_'
    audio=sc.sequence_editor_create()
    track=audio.strips.new_sound('Dialogue',str(src/'audio/dialogue.wav'),channel=1,frame_start=1)
    track.mute=True;track.sound.pack()
    active(arm)
    arm.show_in_front=False
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            space=area.spaces.active
            space.region_3d.view_rotation=sc.camera.rotation_euler.to_quaternion()
            space.region_3d.view_location=(0,0,.92);space.region_3d.view_distance=3.1
            space.region_3d.view_perspective='ORTHO'
            space.shading.type='SOLID';space.shading.color_type='VERTEX'
            space.shading.show_cavity=True;space.shading.cavity_type='WORLD'
            space.overlay.show_overlays=False
            space.clip_start=.002
    text=bpy.data.texts.new('START HERE')
    text.write('OPERATIVE    /    Motion library\n\nSelect Armature, Pose Mode. Alt-Z toggles X-Ray. Shift-Alt-Z for overlays.\nUse the Action Editor to browse takes at 30 fps.\nRun pose_tools.py in this file for the Motion panel (3D View, N).\nUnmute the sound strip in the Sequencer for dialogue.\nThe alternate levels of detail are hidden in the Outliner.\nSee docs/rig_usage.md for the full control map.\n')
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.file.pack_all()
    out=src/'Operative.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(out),compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=str(out),compress=True)
def publish():
    bpy.ops.wm.open_mainfile(filepath=str(src/'Operative.blend'))
    sc=bpy.context.scene
    arm=bpy.data.objects['Armature']
    slots=[b.name for b in arm.data.bones if b.use_deform]
    meshes=[bpy.data.objects[n] for n in ('Operative','Operative_LOD1','Operative_LOD2')]
    # Restore the deform hierarchy from the actual saved source, omitting IK and handles.
    bones.clear();rig.tips.clear()
    for name in slots:
        b=arm.data.bones[name]
        rig.bone(name,b.parent.name if b.parent else None,b.head_local.copy(),b.tail_local.copy())
    arm.name='Author'; arm.data.name='Author'
    active(arm)
    use(arm,None);sc.frame_set(1)
    for b in arm.pose.bones:b.matrix_basis=M.Identity(4)
    skel=armature()
    for obj in meshes:
        obj.hide_set(False);obj.hide_render=False;obj.parent=skel;obj.modifiers['Skin'].object=skel
    centimeters(skel,meshes)
    if '--only' not in args:
        for obj in meshes:export(skel,root/'export'/(obj.name+'.fbx'),mesh=obj)
    manifest=json.loads((root/'docs/animation_manifest.json').read_text())
    tasks=[(r['source_action'],root/r['exported_file']) for r in manifest['clips']]
    tasks+=[('Face_'+n,root/'export/controls'/(n+'.fbx')) for n in manifest['controls']]
    for name,target in tasks:
        if '--only' in args and name not in args[args.index('--only')+1:]:continue
        a=bpy.data.actions[name].copy()
        for layer in a.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in list(bag.fcurves):
                        key=curve.data_path.split('"')
                        if len(key)<3 or key[1] not in bones or '.constraints' in curve.data_path:
                            bag.fcurves.remove(curve);continue
                        if curve.data_path.endswith('.location'):
                            for kp in curve.keyframe_points:
                                kp.co.y*=100
                                kp.handle_left.y*=100;kp.handle_right.y*=100
                            curve.update()
        export(skel,target,a=a)
        use(skel,None)
        bpy.data.actions.remove(a)
if '--publish' not in args:build()
if '--source' not in args:publish()
