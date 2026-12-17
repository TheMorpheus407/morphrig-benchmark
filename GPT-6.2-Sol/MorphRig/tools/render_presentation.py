"""Render the full-body presentation with the live Blender deformation rig."""

import argparse
import math
import subprocess
import sys
from pathlib import Path

import bpy
from mathutils import Vector

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'source/generators'))
from animation import activate


def options():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('check', 'turntable', 'motion'))
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--samples', type=int, default=20)
    parser.add_argument('--step', type=int, default=1, choices=(1,2))
    parser.add_argument('--path-trace', action='store_true')
    parser.add_argument('--check-count', type=int, default=1)
    return parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])


def rgb(srgb):
    return tuple(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in srgb)


def material(name, color, roughness, emission=0):
    data = bpy.data.materials.new(name)
    data.use_nodes = True
    shader = data.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = (*rgb(color), 1)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Emission Color'].default_value = (*rgb(color), 1)
    shader.inputs['Emission Strength'].default_value = emission
    return data


def area(name, position, power, size, color, target):
    light = bpy.data.lights.new(name, 'AREA')
    light.energy, light.shape, light.size, light.color = power, 'DISK', size, color
    obj = bpy.data.objects.new(name, light)
    bpy.context.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


def stage_disc(name, radius, width, material_data, count=120, pieces=1):
    verts, faces = [], []
    for i in range(count):
        if i % max(1,count//pieces) >= max(1,count//pieces)-1 and pieces>1:
            continue
        theta0, theta1 = math.tau*i/count, math.tau*(i+1)/count
        vertices = [(r*math.cos(theta),r*math.sin(theta),.0015) for r,theta in ((radius-width,theta0),(radius,theta0),(radius,theta1),(radius-width,theta1))]
        n = len(verts)
        verts.extend(vertices)
        faces.append(tuple(range(n,n+4)))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    mesh.materials.append(material_data)
    obj = bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(obj)


def stage(scene, opts):
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.105,.145,.20,1)
    background.inputs['Strength'].default_value = .34
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0,0,-.003))
    bpy.context.object.name = 'Inspection Stage'
    bpy.context.object.data.materials.append(material('Stage · midnight slate', (.095,.149,.171), .78))
    stage_disc('Near track', .72, .005, material('Stage · enamel registration', (.16,.47,.48),.61,.24), pieces=12)
    stage_disc('Outer track', .95, .002, material('Stage · secondary line',(.21,.36,.39),.71,.14), pieces=4)
    area('Warm softbox',(-3.5,-4.5,5.4),930,4.1,(1,.81,.64),(0,0,1.04))
    area('Face fill',(2.8,-3.7,2.9),610,4.2,(.71,.86,1),(0,0,1.20))
    area('Lagoon rim',(.4,3,3.65),920,3.0,(.43,1,.96),(0,0,1.07))
    area('Footlight',(-1,.7,.65),48,1.4,(.84,.48,.30),(0,0,.78))
    cam_data = bpy.data.cameras.new('Inspection Camera')
    cam = bpy.data.objects.new('Inspection Camera',cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = 4.25
    cam_data.clip_end = 120
    scene.render.engine = 'CYCLES' if opts.path_trace else 'BLENDER_EEVEE'
    if opts.path_trace:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        for device in prefs.devices:
            device.use = device.type == 'OPTIX'
        scene.cycles.device = 'GPU'
        scene.cycles.samples = opts.samples
        scene.cycles.use_denoising = True
        scene.render.use_persistent_data = True
    else:
        scene.eevee.taa_render_samples = opts.samples
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .39
    scene.render.resolution_x, scene.render.resolution_y = opts.width, round(opts.width*9/16/2)*2
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 18
    scene.render.use_sequencer = False
    return cam


def point_camera(camera, angle, radius, height, target, horizontal=.52):
    position = Vector(target)+Vector((radius*math.sin(angle), -radius*math.cos(angle), height))
    camera.location = position
    camera.rotation_euler = (Vector(target)-position).to_track_quat('-Z','Y').to_euler()
    camera.data.shift_x = horizontal


def render_at(scene, directory, frame):
    scene.render.filepath = str(directory / f'{frame:04d}.png')
    bpy.ops.render.render(write_still=True)


def render_folder(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for previous in directory.glob('[0-9][0-9][0-9][0-9].png'):
        previous.unlink()
    return directory


def encode(folder, destination, title, description, fps, shot_label=None):
    font = subprocess.check_output(['fc-match','-f','%{file}','DejaVu Sans'],text=True).strip()
    mono = subprocess.check_output(['fc-match','-f','%{file}','DejaVu Sans Mono'],text=True).strip()
    font_bold = subprocess.check_output(['fc-match','-f','%{file}','DejaVu Sans:style=Bold'],text=True).strip()
    label = shot_label or '01 / FULL-BODY INSPECTION'
    def caption(label, name, ff, color, size, x, y):
        textfile = folder / f'{name}.txt'
        textfile.write_text(label)
        return f"drawtext=fontfile='{ff}':textfile='{textfile}':fontcolor={color}:fontsize=h*{size}:x=w*{x}:y=h*{y}:expansion=none"
    filters = [
        'drawbox=x=iw*0.055:y=ih*0.084:w=iw*0.030:h=ih*0.005:color=0x6AD4C2@0.95:t=fill',
        caption('MORPHRIG / OPERATIVE 07', 'eyebrow', mono, '0x6AD4C2', '.022', '.055','.106'),
        caption(title, 'title', font_bold, '0xEAE9DD', '.070', '.051','.151'),
        caption(description, 'description', font, '0xC0C9CC', '.025', '.055','.265'),
        'drawbox=x=iw*0.055:y=ih*0.890:w=iw*0.240:h=1:color=0x718B90@0.7:t=fill',
        caption(label, 'label', mono, '0xABBEBD', '.019', '.055','.908'),
        'fps=30', 'format=yuv420p',
    ]
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-framerate',str(fps),'-pattern_type','glob','-i',str(folder/'*.png'),'-vf',','.join(filters),'-c:v','libx264','-threads','5','-preset','fast','-crf','18','-movflags','+faststart',str(destination)],check=True)


def turntable(scene, camera, rig, opts):
    directory = render_folder(PROJECT/'.work/presentation/turntable')
    rig.animation_data.action = None
    scene.frame_set(1)
    count = 240
    for index, frame in enumerate(range(0,count,opts.step)):
        point_camera(camera, -.30+math.tau*frame/count,5.10,1.15,(0,0,.88),horizontal=-.20)
        render_at(scene,directory,index)
    encode(directory, PROJECT/'presentation/turntable.mp4','TESSERA','Ceramic armor · organic and cybernetic articulation',30//opts.step)


MOTION_SHOTS = (
    ('walk_fl','Directional walk','In-place eight-way gait','01 / LOCOMOTION',0,1),
    ('run_br','Directional run','Backward-right travel','02 / LOCOMOTION',.35,1),
    ('sprint_f','Sprint','Forward acceleration cadence','03 / LOCOMOTION',.11,.83),
    ('jump_start','Takeoff','Anticipation into a jump','04 / TRAVERSAL',.30,1),
    ('dash_l','Root-motion dash','2.00 m nominal displacement','05 / TRAVERSAL · 0.5X',.10,.5),
    ('melee_2','Reverse slash','Forearm blade and weight transfer','06 / ACTION',-.56,.74),
    ('ranged_burst','Emitter burst','Three independently marked discharges','07 / ACTION · 1.5X',-.34,1.5),
    ('reload','Cell exchange','Emitter handoff and return','08 / CONTACT',-.31,.77),
    ('deploy','Beacon placement','Grip, lower and release','09 / CONTACT',.31,.85),
    ('channel_loop','Channel sustain','Hands retain the emission pose','10 / SUSTAIN',-.26,1),
    ('channel_interrupt','Channel interruption','Forced release and recovery','11 / INTERRUPT',-.33,.63),
    ('knockdown_front','Front knockdown','Fall into face-down support','12 / DISABLE',.34,.84),
    ('getup_front','Front recovery','Prone through hand support','13 / RECOVERY',.34,.83),
    ('death_back','Back-impact death','Terminal hold follows the fall','14 / TERMINAL',.22,1),
    ('respawn','Respawn','Reconstruction into readiness','15 / RECOVERY',.14,1),
)


def motion(scene, camera, rig, opts):
    workspace = PROJECT/'.work/presentation/motion'
    workspace.mkdir(parents=True,exist_ok=True)
    clips = []
    for index,(name,title,desc,label,azimuth,rate) in enumerate(MOTION_SHOTS):
        path=render_folder(workspace/f'{index:02d}_{name}')
        action=bpy.data.actions[name]
        activate(rig,action)
        start,end=map(round,action.frame_range)
        running_count=end-start if action.use_cyclic else end-start+1
        count=math.ceil(running_count/rate)
        cycles=max(1, math.ceil(1.70*30/count)) if action.use_cyclic else 1
        held=max(0,round(1.30*30-count)) if cycles==1 else 0
        for frame_num, tick in enumerate(range(0,count*cycles+held,opts.step)):
            frame=min(end,start+tick*rate)
            if cycles>1:
                frame=start+((tick*rate)%running_count)
            integer=math.floor(frame)
            scene.frame_set(integer,subframe=frame-integer)
            target=Vector((0,0,.89))
            if name.startswith('dash'):
                target.x=rig.pose.bones['root'].head.x*.75
            if 'knockdown' in name or 'death' in name or 'getup' in name:
                target.z=.65
            point_camera(camera,azimuth,4.80,1.02,target,horizontal=-.19)
            render_at(scene,path,frame_num)
        clip=workspace/f'{index:02d}_{name}.mp4'
        encode(path,clip,title,desc,30//opts.step,label)
        clips.append(clip)
    concat=workspace/'concat.txt'
    concat.write_text(''.join(f"file '{clip.name}'\n" for clip in clips))
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy','-movflags','+faststart',str(PROJECT/'presentation/motion_showcase.mp4')],check=True)


def main():
    opts=options()
    scene=bpy.context.scene
    rig=bpy.data.objects['OperativeRig']
    camera=stage(scene,opts)
    if opts.mode=='check':
        point_camera(camera,-.23,4.80,.46,(0,0,.90),horizontal=0)
        work=PROJECT/'.work/presentation'
        work.mkdir(parents=True,exist_ok=True)
        for index in range(opts.check_count):
            render_at(scene,work,index)
    elif opts.mode=='turntable':
        turntable(scene,camera,rig,opts)
    else:
        motion(scene,camera,rig,opts)


if __name__=='__main__':
    main()
