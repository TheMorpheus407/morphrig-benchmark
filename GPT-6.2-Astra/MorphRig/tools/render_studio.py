"""Render the production LOD0 for the three presentation films, from the saved blend."""
import argparse,json,math,sys
from pathlib import Path
import bpy
from mathutils import Vector,Matrix
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source/generators'))
import motion

def make_material(name,color,roughness=.5,metallic=0):
    mat=bpy.data.materials.new(name);mat.diffuse_color=(*color,1);mat.use_nodes=True
    p=mat.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=roughness;p.inputs['Metallic'].default_value=metallic
    return mat

def tile(name,radius,depth,z,mat,bev=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=160,radius=radius,depth=depth,location=(0,0,z))
    ob=bpy.context.object;ob.name=name;ob.data.materials.append(mat)
    if bev:
        b=ob.modifiers.new('Edge radius','BEVEL');b.width=bev;b.segments=3
        ob.modifiers.new('Corner normals','WEIGHTED_NORMAL')
    return ob

def light(name,loc,power,size,col,tgt):
    d=bpy.data.lights.new(name,'AREA');d.energy=power;d.shape='DISK';d.size=size;d.color=col
    ob=bpy.data.objects.new(name,d);bpy.context.scene.collection.objects.link(ob)
    ob.location=loc;ob.rotation_euler=(Vector(tgt)-ob.location).to_track_quat('-Z','Y').to_euler()
    return ob

def bind(r,name):
    a=bpy.data.actions[name]
    r.animation_data_create().action=a;r.animation_data.action_slot=a.slots[0]
    motion.bind_face(name)

def render():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['turntable','motion_showcase','face_performance'])
    p.add_argument('--preview',action='store_true')
    p.add_argument('--frames',nargs='+',type=int)
    p.add_argument('--directory',type=Path,default=ROOT/'.work'/'studio')
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    folder=args.directory/args.mode;folder.mkdir(parents=True,exist_ok=True)
    s=bpy.context.scene
    r=next(o for o in s.objects if o.type=='ARMATURE' and 'ik_arm_L' in o)
    s.render.engine='CYCLES'
    cp=bpy.context.preferences.addons['cycles'].preferences
    try:
        cp.compute_device_type='OPTIX';cp.refresh_devices()
        gpu=False
        for d in cp.devices:
            d.use=d.type=='OPTIX';gpu=gpu or d.use
        s.cycles.device='GPU' if gpu else 'CPU'
    except TypeError:s.cycles.device='CPU'
    s.cycles.samples=14 if args.mode=='face_performance' else 10
    s.cycles.use_denoising=True;s.cycles.denoising_use_gpu=True;s.cycles.max_bounces=4;s.cycles.transparent_max_bounces=2
    s.render.use_persistent_data=True;s.render.threads_mode='FIXED';s.render.threads=6
    s.render.resolution_x=928;s.render.resolution_y=624
    s.render.resolution_percentage=100
    s.render.image_settings.file_format='JPEG';s.render.image_settings.quality=94
    s.view_settings.view_transform='AgX'
    s.world=bpy.data.worlds.new('Softbox environment');s.world.use_nodes=True
    bg=s.world.node_tree.nodes.get('Background');bg.inputs[0].default_value=(.55,.67,.68,1);bg.inputs[1].default_value=.46
    floor=make_material('Studio / cyclorama',(.16,.215,.213),.73)
    srf=make_material('Studio / deck',(.235,.288,.272),.47,.07)
    steel=make_material('Studio / rim',(.100,.137,.133),.35,.46)
    bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.058))
    bpy.context.object.data.materials.append(floor)
    if args.mode=='turntable':
        tile('Turntable / edge',.65,.052,-.028,steel,.008)
        tile('Turntable / face',.641,.009,-.0062,srf,.005)
        for j in range(60):
            a=j*math.tau/60
            bpy.ops.mesh.primitive_cube_add(size=1,location=(.622*math.sin(a),.622*math.cos(a),-.00155))
            ob=bpy.context.object;ob.dimensions=(.0025,.020 if j%5==0 else .009,.0005);ob.rotation_euler.z=-a
            ob.data.materials.append(steel)
    else:bpy.context.object.location.z=0
    light('Key / broad',(-2.1,-3.0,3.8),330,2.8,(1,.85,.70),(0,0,1))
    light('Fill / soft', (2.5,-2.0,2.3),190,2.3,(.76,.89,1),(0,0,1.2))
    light('Rim / top',(.4,1.7,3.8),305,1.7,(1,.91,.72),(0,0,1.1))
    d=bpy.data.cameras.new('Inspection lens');cam=bpy.data.objects.new('Inspection camera',d);s.collection.objects.link(cam);s.camera=cam
    def camera(yaw,alt,distance,target,scale):
        yaw=math.radians(yaw);alt=math.radians(alt)
        v=Vector((math.sin(yaw)*math.cos(alt),-math.cos(yaw)*math.cos(alt),math.sin(alt)))
        cam.location=Vector(target)+v*distance;cam.rotation_euler=(-v).to_track_quat('-Z','Y').to_euler()
        cam.data.type='ORTHO';cam.data.ortho_scale=scale
    manifest=json.loads((ROOT/'docs/animation_manifest.json').read_text())
    clips={c['id']:c for c in manifest['clips']}
    schedule=[]
    def shot(name,start,count,rate=1,view='three_quarter'):
        for i in range(count):
            span=clips[name]['frame_range'][1]-1
            sample=start+int(i*rate)
            if sample>span+1:sample=1+(sample-1)%max(span,1) if clips[name]['loop'] else span+1
            schedule.append((name,sample,view,rate))
    if args.mode=='turntable':
        schedule=[('idle_relaxed',12,'orbit',1.) for _ in range(180)]
    elif args.mode=='face_performance':
        shot('dialogue',1,clips['dialogue']['frame_count'],1,'close')
    else:
        for name,repetitions,rate,view in [
            ('idle_combat',1,1,'three_quarter'),('walk_fl',2,1,'front'),('run_r',2,1,'front'),
            ('sprint_f',2,1,'side'),('ranged_burst',2,.75,'torso'),('melee_1',1,.75,'three_quarter'),
            ('melee_2',1,1,'three_quarter'),('melee_3',1,1.5,'three_quarter'),('reload',1,1,'torso'),
            ('channel_start',1,1,'three_quarter'),('channel_loop',1,1,'three_quarter'),('channel_interrupt',1,1,'three_quarter'),
            ('deploy',1,1,'three_quarter'),('knockdown_back',1,1.25,'side'),('prone_back',1,1,'side'),('getup_back',1,1.25,'side'),('greet',1,1,'three_quarter')]:
            shot(name,1,max(2,int((clips[name]['frame_count']-1)*repetitions/rate)),rate,view)
    (folder/'timeline.json').write_text(json.dumps(schedule))
    previous=None
    frames=args.frames if args.frames else [0,len(schedule)//3,len(schedule)*2//3] if args.preview else range(len(schedule))
    for i in frames:
        name,k,view,rate=schedule[i]
        path=folder/f'{i:05}.jpg'
        if path.exists() and not args.preview and not args.frames:continue
        if previous!=name:
            for pb in r.pose.bones:
                if pb.bone.use_deform:pb.matrix_basis=Matrix.Identity(4)
            bind(r,name);previous=name
        s.frame_set(k)
        if view=='orbit':camera(-25+360*i/len(schedule),8,5,(0,0,.91),3.05)
        elif view=='close':
            h=r.pose.bones['head'].matrix.translation
            camera(-9,4.5,4,(h.x,h.y-.025,h.z+.064),.69)
        elif view=='torso':camera(-29,5,4,(0,-.025,1.265),1.66)
        elif view=='side':camera(-73,8,5,(0,0,.85),3.08)
        else:camera(-7 if view=='front' else -29,8,5,(0,0,.89),3.14)
        s.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
    print('STUDIO FINISHED',args.mode,flush=True)
if __name__=='__main__':render()
