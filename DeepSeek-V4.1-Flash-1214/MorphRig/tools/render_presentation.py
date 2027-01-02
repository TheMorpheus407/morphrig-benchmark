#!/usr/bin/env python3
"""Render the MORPHRIG presentation videos from the delivered Blender source.

Run (headless, Cycles OptiX on the RTX 5090):
    blender -b --factory-startup -P tools/render_presentation.py -- all
    blender -b --factory-startup -P tools/render_presentation.py -- turntable
    blender -b --factory-startup -P tools/render_presentation.py -- motion
    blender -b --factory-startup -P tools/render_presentation.py -- face
    blender -b --factory-startup -P tools/render_presentation.py -- encode   (only ffmpeg encode)

Frames are written to build/render_frames/<video>/ and skipped if already
present (so an interrupted render can be resumed).  Finished MP4s are written
to presentation/turntable.mp4, presentation/motion_showcase.mp4 and
presentation/face_performance.mp4.

All footage is rendered from source/Operative.blend (the delivered editable
asset and its baked actions); no other character model is used.
"""
import bpy, os, sys, math, time, subprocess, glob, shutil, json
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
BLEND = os.path.join(ROOT, 'source', 'Operative.blend')
FRAMES_ROOT = os.path.join(ROOT, 'build', 'render_frames')
PRES_DIR = os.path.join(ROOT, 'presentation')
AUDIO = os.path.join(ROOT, 'source', 'audio', 'dialogue.wav')

FPS = 30
TURN_FRAMES = 150          # 5.0 s @ 30 fps
FACE_RES = (1280, 720)
TURN_RES = (1280, 720)
MOTION_RES = (960, 540)


# ---------------------------------------------------------------------------
# Scene preparation
# ---------------------------------------------------------------------------
def prepare_scene(res, samples=16):
    sc = bpy.context.scene
    rig = bpy.data.objects['Operative_Rig']
    lod = bpy.data.objects['Operative_LOD0']
    # hide LOD1/LOD2, props/power cell/beacon stay as authored on the character
    for ob in bpy.data.objects:
        if ob.type == 'MESH' and ob.name.startswith('Operative_LOD') and ob.name != 'Operative_LOD0':
            ob.hide_render = True
            ob.hide_viewport = True
    # remove any existing cameras/lights/floor from earlier runs (none in source)
    for ob in list(bpy.data.objects):
        if ob.type in {'CAMERA', 'LIGHT'} or ob.name.startswith('PRES_'):
            bpy.data.objects.remove(ob, do_unlink=True)

    sc.render.fps = FPS
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.compression = 20
    sc.render.film_transparent = False
    sc.render.use_file_extension = True
    # Cycles OptiX on the RTX 5090 (falls back to CUDA/CPU if OptiX is absent)
    sc.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        gpu_ok = False
        for d in prefs.devices:
            d.use = (d.type == 'OPTIX')
            if d.use:
                gpu_ok = True
        if not gpu_ok:
            prefs.compute_device_type = 'CUDA'
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == 'CUDA')
        sc.cycles.device = 'GPU'
    except Exception as e:
        print('[render] GPU device setup warning:', e)
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = False
    try:
        sc.cycles.denoiser = 'OPTIX'
    except Exception:
        try:
            sc.cycles.denoiser = 'OPENIMAGEDENOISE'
        except Exception:
            pass
    try:
        sc.render.use_persistent_data = True
    except Exception:
        pass
    sc.view_settings.view_transform = 'AgX'
    try:
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass

    # World: dark studio backdrop with slight blue lift
    w = bpy.data.worlds.get('PRES_World') or bpy.data.worlds.new('PRES_World')
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (0.030, 0.040, 0.062, 1.0)
    bg.inputs[1].default_value = 0.75

    # Studio floor (infinite-ish matte dark floor catching soft shadows)
    bpy.ops.mesh.primitive_circle_add(vertices=96, radius=14.0, fill_type='NGON', location=(0, 0, 0))
    floor = bpy.context.object
    floor.name = 'PRES_Floor'
    fm = bpy.data.materials.get('PRES_FloorMat') or bpy.data.materials.new('PRES_FloorMat')
    fm.use_nodes = True
    bsdf = fm.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (0.095, 0.11, 0.135, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.58
    try:
        bsdf.inputs['Metallic'].default_value = 0.15
    except Exception:
        pass
    floor.data.materials.append(fm)

    # Backdrop accent ring on the floor (subtle cyan brand ring)
    bpy.ops.mesh.primitive_torus_add(major_radius=1.35, minor_radius=0.012, major_segments=96,
                                     minor_segments=8, location=(0, 0, 0.004))
    ring = bpy.context.object
    ring.name = 'PRES_Ring'
    rm = bpy.data.materials.get('PRES_RingMat') or bpy.data.materials.new('PRES_RingMat')
    rm.use_nodes = True
    rb = rm.node_tree.nodes.get('Principled BSDF')
    rb.inputs['Base Color'].default_value = (0.04, 0.55, 0.70, 1.0)
    rb.inputs['Roughness'].default_value = 0.35
    try:
        rb.inputs['Emission Color'].default_value = (0.05, 0.75, 0.95, 1.0)
        rb.inputs['Emission Strength'].default_value = 1.2
    except Exception:
        pass
    ring.data.materials.append(rm)

    def area(name, loc, energy, size, color=(1, 1, 1), target=(0, 0, 0.95)):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy = energy
        ld.size = size
        ld.color = color
        ob = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        return ob

    area('PRES_Key', (2.6, -3.4, 3.0), 520, 3.0, (1.0, 0.95, 0.90))
    area('PRES_Fill', (-3.2, -1.6, 2.1), 240, 3.2, (0.72, 0.85, 1.0))
    area('PRES_Rim', (0.4, 3.2, 2.8), 520, 2.4, (0.45, 0.80, 1.0))
    area('PRES_Kick', (-1.6, -1.2, 0.7), 120, 1.4, (1.0, 0.72, 0.45), target=(0, 0, 1.1))

    camd = bpy.data.cameras.new('PRES_Cam')
    cam = bpy.data.objects.new('PRES_Cam', camd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    camd.sensor_width = 36.0
    camd.clip_start = 0.05
    camd.clip_end = 200.0
    return sc, rig, lod, cam


def set_cam(cam, pos, target, lens):
    cam.location = Vector(pos)
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens


def set_action(rig, lod, action_name, frame, face_action=None, face_frame=None):
    sc = bpy.context.scene
    act = bpy.data.actions.get(action_name)
    if act is None:
        raise RuntimeError('missing action ' + action_name)
    if rig.animation_data is None:
        rig.animation_data_create()
    rig.animation_data.action = act
    try:
        if act.slots:
            rig.animation_data.action_slot = act.slots[0]
    except Exception:
        pass
    sk = lod.data.shape_keys
    fa = bpy.data.actions.get(face_action) if face_action else None
    if sk is not None:
        if fa is not None:
            if sk.animation_data is None:
                sk.animation_data_create()
            sk.animation_data.action = fa
            try:
                if fa.slots:
                    sk.animation_data.action_slot = fa.slots[0]
            except Exception:
                pass
        else:
            if sk.animation_data:
                sk.animation_data.action = None
            for kb in sk.key_blocks:
                if kb.name != 'Basis':
                    kb.value = 0.0
    sc.frame_set(int(frame))
    if fa is not None and face_frame is not None:
        # allow the face action to be sampled at an independent frame
        try:
            sk.animation_data.action_frame = float(face_frame)
        except Exception:
            pass
    bpy.context.view_layer.update()


def render_to(path):
    sc = bpy.context.scene
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Video 1: neutral full-body turntable
# ---------------------------------------------------------------------------
def render_turntable(sc, rig, lod, cam):
    outdir = os.path.join(FRAMES_ROOT, 'turntable')
    os.makedirs(outdir, exist_ok=True)
    res = TURN_RES
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.cycles.samples = 12
    # neutral relaxed stand (frame 1 of idle_relaxed), neutral face
    set_action(rig, lod, 'idle_relaxed', 1, face_action=None)
    # Freeze frame: hold frame 1 (small breathing is not needed for a turntable)
    radius = 5.25
    height = 1.18
    target = (0, 0, 0.93)
    t0 = time.time()
    for i in range(TURN_FRAMES):
        fp = os.path.join(outdir, f'{i:04d}.png')
        if os.path.exists(fp):
            continue
        ang = math.radians(-25.0) + 2.0 * math.pi * i / TURN_FRAMES
        pos = (radius * math.sin(ang), -radius * math.cos(ang), height)
        set_cam(cam, pos, target, 50.0)
        render_to(fp)
        if i % 20 == 0:
            print(f'[turntable] frame {i}/{TURN_FRAMES} elapsed {time.time()-t0:.0f}s', flush=True)
    print('[turntable] frames done', flush=True)


# ---------------------------------------------------------------------------
# Video 2: motion & state overview
# ---------------------------------------------------------------------------
# (action, face_action or None, first, last, camera, caption)
MOTION_SEGMENTS = [
    ('idle_relaxed', 'FACE_idle_relaxed', 1, 45, 'full34', 'idle_relaxed — relaxed breathing idle'),
    ('idle_combat', 'FACE_idle_combat', 1, 60, 'full34', 'idle_combat — ready combat stance'),
    ('walk_f', 'FACE_walk_f', 1, 24, 'side', 'walk_f — forward walk (150 cm/s nominal)'),
    ('run_f', 'FACE_run_f', 1, 20, 'side', 'run_f — forward run (400 cm/s nominal)'),
    ('sprint_f', 'FACE_sprint_f', 1, 18, 'side', 'sprint_f — full-effort sprint (650 cm/s)'),
    ('dash_f', 'FACE_dash_f', 1, 16, 'side', 'dash_f — 2 m forward root-motion dash'),
    ('jump_start', 'FACE_jump_start', 1, 22, 'full34', 'jump_start — anticipation + takeoff'),
    ('jump_air', 'FACE_jump_air', 1, 14, 'full34', 'jump_air — airborne loop'),
    ('jump_land', 'FACE_jump_land', 1, 22, 'full34', 'jump_land — compression + recovery'),
    ('melee_1', 'FACE_melee_1', 1, 25, 'full34', 'melee_1 — diagonal forearm-blade slash'),
    ('melee_2', 'FACE_melee_2', 1, 25, 'full34', 'melee_2 — reverse slash'),
    ('ranged_fire', 'FACE_ranged_fire', 1, 12, 'full34', 'ranged_fire — wrist emitter shot + recoil'),
    ('ranged_burst', 'FACE_ranged_burst', 1, 21, 'full34', 'ranged_burst — three-shot burst'),
    ('reload', 'FACE_reload', 1, 45, 'full34', 'reload — power-cell manipulation + contact'),
    ('deploy', 'FACE_deploy', 1, 41, 'full34', 'deploy — place beacon prop with hand contact'),
    ('charge_start', 'FACE_charge_start', 1, 24, 'full34', 'charge_start — wind up and accumulate'),
    ('charge_release', 'FACE_charge_release', 1, 21, 'full34', 'charge_release — forceful release'),
    ('channel_loop', 'FACE_channel_loop', 1, 30, 'full34', 'channel_loop — sustained wrist-emitter channel'),
    ('hit_f', 'FACE_hit_f', 1, 10, 'full34', 'hit_f — directional additive hit reaction'),
    ('knockdown_front', 'FACE_knockdown_front', 1, 30, 'floor', 'knockdown_front — fall to prone'),
    ('getup_front', 'FACE_getup_front', 1, 43, 'floor', 'getup_front — stand with supporting contacts'),
    ('death_back', 'FACE_death_back', 1, 52, 'floor', 'death_back — back-impact death'),
    ('dead_back', None, 1, 14, 'floor', 'dead_back — held final death pose'),
    ('respawn', 'FACE_respawn', 1, 46, 'floor', 'respawn — reconstruct and settle'),
    ('aim_level_left', 'FACE_aim_level_left', 1, 12, 'full34', 'aim_level_left — aim grid sample'),
    ('aim_up_center', 'FACE_aim_up_center', 1, 12, 'full34', 'aim_up_center — aim grid sample'),
    ('aim_down_right', 'FACE_aim_down_right', 1, 12, 'full34', 'aim_down_right — aim grid sample'),
    ('dialogue', 'FACE_dialogue', 80, 124, 'face', 'dialogue — speech performance (full 15.2 s in face_performance.mp4)'),
    ('victory', 'FACE_victory', 1, 40, 'full34', 'victory — confident celebration'),
]


def motion_camera(cam, view):
    if view == 'full34':
        set_cam(cam, (2.0, -4.1, 1.5), (0, 0, 0.95), 44.0)
    elif view == 'side':
        set_cam(cam, (5.25, -0.55, 1.22), (0, -0.10, 0.92), 47.0)
    elif view == 'floor':
        set_cam(cam, (2.7, -4.7, 3.05), (0, 0.15, 0.48), 42.0)
    elif view == 'face':
        set_cam(cam, (0.30, -1.02, 1.67), (0.0, -0.03, 1.63), 74.0)


def render_motion(sc, rig, lod, cam):
    outdir = os.path.join(FRAMES_ROOT, 'motion')
    os.makedirs(outdir, exist_ok=True)
    sc.render.resolution_x, sc.render.resolution_y = MOTION_RES
    sc.cycles.samples = 10
    t0 = time.time()
    gframe = 0
    timeline = []
    for (act, face, f0, f1, view, caption) in MOTION_SEGMENTS:
        motion_camera(cam, view)
        start_g = gframe
        for f in range(f0, f1 + 1):
            fp = os.path.join(outdir, f'{gframe:05d}.png')
            if not os.path.exists(fp):
                # face action uses same frame as body; clip body + face both authored on 1-based frames
                set_action(rig, lod, act, f, face_action=face, face_frame=f if face else None)
                render_to(fp)
                if gframe % 25 == 0:
                    print(f'[motion] global frame {gframe} ({act} f{f}) elapsed {time.time()-t0:.0f}s', flush=True)
            gframe += 1
        timeline.append({'caption': caption, 'action': act, 'start_frame': start_g, 'end_frame': gframe - 1,
                         'start_s': start_g / FPS, 'end_s': (gframe - 1) / FPS,
                         'duration_s': (gframe - start_g) / FPS})
    with open(os.path.join(FRAMES_ROOT, 'motion_timeline.json'), 'w') as fh:
        json.dump({'fps': FPS, 'frames': gframe, 'segments': timeline}, fh, indent=2)
    print(f'[motion] frames done: {gframe} in {time.time()-t0:.0f}s', flush=True)
    return timeline, gframe


# ---------------------------------------------------------------------------
# Video 3: close-up speech performance
# ---------------------------------------------------------------------------
def render_face(sc, rig, lod, cam):
    outdir = os.path.join(FRAMES_ROOT, 'face')
    os.makedirs(outdir, exist_ok=True)
    sc.render.resolution_x, sc.render.resolution_y = FACE_RES
    sc.cycles.samples = 12
    act = bpy.data.actions['dialogue']
    f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
    # gentle 3/4 close-up that keeps eyes, lips, teeth and tongue readable
    set_cam(cam, (0.26, -1.06, 1.675), (0.0, -0.035, 1.625), 70.0)
    t0 = time.time()
    for f in range(f0, f1 + 1):
        idx = f - f0
        fp = os.path.join(outdir, f'{idx:04d}.png')
        if os.path.exists(fp):
            continue
        set_action(rig, lod, 'dialogue', f, face_action='FACE_dialogue', face_frame=f)
        render_to(fp)
        if idx % 20 == 0:
            print(f'[face] frame {idx}/{f1-f0} elapsed {time.time()-t0:.0f}s', flush=True)
    print('[face] frames done', flush=True)
    return f1 - f0 + 1


# ---------------------------------------------------------------------------
# Encode with ffmpeg
# ---------------------------------------------------------------------------
def find_font():
    for pat in ('/nix/store/*dejavu-fonts*/share/fonts/truetype/DejaVuSans.ttf',
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                '/run/current-system/sw/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        m = sorted(glob.glob(pat))
        if m:
            return m[0]
    try:
        r = subprocess.run(['fc-match', '-f', '%{file}', 'DejaVu Sans'], capture_output=True, text=True)
        if r.stdout.strip() and os.path.exists(r.stdout.strip()):
            return r.stdout.strip()
    except Exception:
        pass
    return None


def run(cmd):
    print('[ffmpeg]', ' '.join(cmd[:8]), '...', flush=True)
    subprocess.run(cmd, check=True)


def encode_turntable():
    outdir = os.path.join(FRAMES_ROOT, 'turntable')
    out = os.path.join(PRES_DIR, 'turntable.mp4')
    font = find_font()
    vf = []
    if font:
        vf.append(f"drawtext=fontfile={font}:text='MORPHRIG // OPERATIVE VEX-7  -  neutral turntable (delivered source asset)':x=28:y=h-46:fontsize=20:fontcolor=white@0.85:box=1:boxcolor=0x000000AA:boxborderw=8")
    cmd = ['ffmpeg', '-y', '-framerate', str(FPS), '-i', os.path.join(outdir, '%04d.png')]
    if vf:
        cmd += ['-vf', ','.join(vf)]
    cmd += ['-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out]
    run(cmd)
    print('[encode] wrote', out)


def encode_motion():
    outdir = os.path.join(FRAMES_ROOT, 'motion')
    tl_path = os.path.join(FRAMES_ROOT, 'motion_timeline.json')
    timeline = json.load(open(tl_path))['segments'] if os.path.exists(tl_path) else []
    out = os.path.join(PRES_DIR, 'motion_showcase.mp4')
    font = find_font()
    vf = []
    if font:
        # persistent header
        vf.append(f"drawbox=x=0:y=0:w=iw:h=44:color=0x05080D@0.72:t=fill")
        vf.append(f"drawtext=fontfile={font}:text='MORPHRIG // MOTION & STATE OVERVIEW  -  delivered source asset, Blender Cycles render':x=20:y=13:fontsize=19:fontcolor=white@0.92")
        # captions in the timeline
        capdir = os.path.join(FRAMES_ROOT, 'captions')
        os.makedirs(capdir, exist_ok=True)
        for i, seg in enumerate(timeline):
            txtp = os.path.join(capdir, f'cap_{i:02d}.txt')
            with open(txtp, 'w') as fh:
                fh.write(seg['caption'])
            dur = seg['duration_s']
            sel = f"between(t,{seg['start_s']:.3f},{seg['end_s']:.3f})"
            vf.append(f"drawbox=x=0:y=ih-54:w=iw:h=54:color=0x05080D@0.70:t=fill:enable='{sel}'")
            vf.append(f"drawtext=fontfile={font}:textfile={txtp}:x=20:y=h-38:fontsize=21:fontcolor=white@0.96:enable='{sel}'")
    cmd = ['ffmpeg', '-y', '-framerate', str(FPS), '-i', os.path.join(outdir, '%05d.png')]
    if vf:
        cmd += ['-vf', ','.join(vf)]
    cmd += ['-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out]
    run(cmd)
    print('[encode] wrote', out)


def encode_face():
    outdir = os.path.join(FRAMES_ROOT, 'face')
    out = os.path.join(PRES_DIR, 'face_performance.mp4')
    font = find_font()
    vf = []
    if font:
        vf.append(f"drawtext=fontfile={font}:text='MORPHRIG // OPERATIVE VEX-7  -  dialogue speech performance (15.2 s, 30 FPS, authored audio + visemes)':x=24:y=18:fontsize=19:fontcolor=white@0.88:box=1:boxcolor=0x000000AA:boxborderw=8")
    cmd = ['ffmpeg', '-y', '-framerate', str(FPS), '-i', os.path.join(outdir, '%04d.png')]
    if os.path.exists(AUDIO):
        cmd += ['-i', AUDIO]
    if vf:
        cmd += ['-vf', ','.join(vf)]
    cmd += ['-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p']
    if os.path.exists(AUDIO):
        cmd += ['-c:a', 'aac', '-b:a', '192k', '-shortest']
    cmd += ['-movflags', '+faststart', out]
    run(cmd)
    print('[encode] wrote', out)


# ---------------------------------------------------------------------------
def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['all']
    mode = argv[0] if argv else 'all'
    os.makedirs(FRAMES_ROOT, exist_ok=True)
    os.makedirs(PRES_DIR, exist_ok=True)

    if mode == 'encode':
        if os.path.isdir(os.path.join(FRAMES_ROOT, 'turntable')):
            encode_turntable()
        if os.path.isdir(os.path.join(FRAMES_ROOT, 'motion')):
            encode_motion()
        if os.path.isdir(os.path.join(FRAMES_ROOT, 'face')):
            encode_face()
        return

    bpy.ops.wm.open_mainfile(filepath=BLEND)
    bpy.context.scene.render.fps = FPS
    if mode == 'turntable':
        sc, rig, lod, cam = prepare_scene(TURN_RES, 16)
        render_turntable(sc, rig, lod, cam)
    elif mode == 'face':
        sc, rig, lod, cam = prepare_scene(FACE_RES, 16)
        render_face(sc, rig, lod, cam)
    elif mode == 'motion':
        sc, rig, lod, cam = prepare_scene(MOTION_RES, 12)
        render_motion(sc, rig, lod, cam)
    elif mode == 'all':
        # render each video with its own resolution/sample settings in one process
        sc, rig, lod, cam = prepare_scene(TURN_RES, 16)
        render_turntable(sc, rig, lod, cam)
        render_face(sc, rig, lod, cam)
        render_motion(sc, rig, lod, cam)
    elif mode == 'test':
        sc, rig, lod, cam = prepare_scene(MOTION_RES, 12)
        td = os.path.join(FRAMES_ROOT, 'test')
        os.makedirs(td, exist_ok=True)
        set_action(rig, lod, 'idle_combat', 1, 'FACE_idle_combat', 1)
        motion_camera(cam, 'full34'); render_to(os.path.join(td, 'idle_combat.png'))
        set_action(rig, lod, 'dialogue', 90, 'FACE_dialogue', 90)
        motion_camera(cam, 'face'); render_to(os.path.join(td, 'dialogue_face.png'))
        set_action(rig, lod, 'idle_relaxed', 1, None, None)
        set_cam(cam, (5.25 * math.sin(math.radians(-25)), -5.25 * math.cos(math.radians(-25)), 1.18), (0, 0, 0.93), 50.0)
        render_to(os.path.join(td, 'turntable_front.png'))
    else:
        raise SystemExit('unknown mode: ' + mode)


if __name__ == '__main__':
    main()
