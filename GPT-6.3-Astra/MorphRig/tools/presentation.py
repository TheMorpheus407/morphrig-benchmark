"""Frame the asset at native LOD0. Run in Blender with Operative.blend already open."""
import sys,math,pathlib,bpy,json
from mathutils import Vector as V,Matrix as M
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'source/generators'))
import stage
from studio import use
args=sys.argv[sys.argv.index('--')+1:]
out=pathlib.Path(args[0]).resolve()
which=args[1]
test='--test' in args
arm=bpy.data.objects['Armature']
sc=bpy.context.scene
sc.render.use_sequencer=False
sc.render.use_persistent_data=True
sc.render.image_settings.file_format='JPEG'
sc.render.image_settings.quality=98
sc.render.resolution_x,sc.render.resolution_y=(1600,900) if which!='turntable' else (1280,1280)
sc.render.resolution_percentage=65 if test else 100
sc.cycles.samples=6 if test else 12
if which=='motion_showcase':
    sc.cycles.samples=8
    sc.render.resolution_x,sc.render.resolution_y=1280,720
if which=='face_performance':sc.cycles.samples=10
sc.cycles.denoiser='OPTIX';sc.cycles.denoising_use_gpu=True
cp=bpy.context.preferences.addons['cycles'].preferences
cp.compute_device_type='OPTIX';cp.get_devices()
for d in cp.devices:d.use=d.type=='OPTIX'
sc.cycles.device='GPU'
out.mkdir(parents=True,exist_ok=True)
def take(name):
    for pb in arm.pose.bones:pb.matrix_basis=M.Identity(4)
    use(arm,bpy.data.actions[name])
def render(i):
    if '--part' in args:
        idx=args.index('--part')
        if not int(args[idx+1])<=i<int(args[idx+2]):return
    sc.render.filepath=str(out/('%05d.jpg'%i))
    if not pathlib.Path(sc.render.filepath).exists():bpy.ops.render.render(write_still=True)
if which=='turntable':
    take('idle_relaxed')
    for i in range(228):
        if test and i%38:continue
        sc.frame_set(i%114+1)
        stage.frame(-11+i*360/228,(0,0,.91),2.055,5)
        render(i)
elif which=='face_performance':
    take('dialogue')
    # Slight orbit and a soft camera track follow the eyes and admit the countdown hand.
    for i in range(412):
        if test and i not in (0,18,55,96,128,165,184,216,245,268,345,369,402):continue
        sc.frame_set(i+1)
        t=i/412
        eye=arm.pose.bones['head'].matrix.translation
        focus=(eye.x*.55,eye.y*.68-.034,eye.z*.53+1.55*.47+.025)
        stage.frame(-7+13*math.sin(3.14*t),focus,1.015+.11*math.sin(3.14*t),4)
        render(i)
elif which=='motion_showcase':
    plan=[
      ('idle_combat',1,-18,3.55,.91),('walk_f',2,-63,3.56,.91),('walk_l',1,12,3.56,.91),('run_fl',3,41,3.56,.91),
      ('sprint_f',4,92,3.56,.91),('dash_r',1,7,3.84,.93),('jump_start',1,46,3.72,.94),('jump_air',1,46,3.72,.94),('jump_land',1,46,3.72,.94),
      ('ranged_burst',1,-47,2.14,1.25),('reload',1,-11,1.99,1.29),
      ('melee_1',1,36,3.7,.95),('melee_2',1,36,3.7,.95),('melee_3',1,36,3.7,.95),('deploy',1,48,3.6,.9),
      ('channel_start',1,-39,3.6,.91),('channel_loop',1,-39,3.6,.91),('channel_interrupt',1,-39,3.6,.91),
      ('uplink_start',1,19,2.02,1.29),('uplink_loop',1,19,2.02,1.29),('uplink_end',1,19,2.02,1.29),
      ('stun_start',1,30,3.6,.91),('stun_loop',1,30,3.6,.91),('stun_end',1,30,3.6,.91),
      ('knockdown_front',1,69,3.92,.86),('prone_front',1,69,3.92,.86),('getup_front',1,69,3.92,.86),
      ('death_front',1,-58,3.9,.87),('respawn',1,-41,3.8,.91),('victory',1,-12,4.22,1.08)]
    cursor=0;cue=[]
    for name,reps,az,span,z in plan:
        take(name);n=int(bpy.data.actions[name].frame_range[1])-1
        cue.append(dict(id=name,first=cursor,count=n*reps))
        for i in range(n*reps):
            if test and i!=int(n*.46):continue
            sc.frame_set(i%n+1)
            # Apply actor height during the jump as in the showcase.
            arm.location.z=.255*math.sin(math.pi*i/n) if name=='jump_air' else 0
            if name in ['jump_start','jump_land','jump_air']:z=1.;span=3.98
            stage.frame(az,(0,0,z),span,11 if span>2.5 else 14)
            if name=='dash_r':stage.frame(az,(-1.,0,z),span,8)
            render(cursor+i)
        cursor+=n*reps
    (out/'cue.json').write_text(json.dumps(cue,indent=2))
