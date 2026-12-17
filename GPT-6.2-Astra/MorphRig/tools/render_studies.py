import bpy,sys,json
from mathutils import Vector
from pathlib import Path
import numpy as np
base=Path(__file__).resolve().parents[1];sys.path.insert(0,str(base/'source/generators'))
from rig_ui import reset
(base/'.work/motion').mkdir(parents=True,exist_ok=True)
scene=bpy.context.scene
rig=next(o for o in scene.objects if o.type=='ARMATURE')
scene.render.engine='CYCLES';scene.cycles.samples=12;scene.cycles.use_denoising=True
prefs=bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type='OPTIX';prefs.get_devices()
for dev in prefs.devices:dev.use=dev.type=='OPTIX'
scene.cycles.device='GPU'
scene.world=bpy.data.worlds.new('Background');scene.world.use_nodes=True
scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.55,.6,.62,1)
scene.world.node_tree.nodes['Background'].inputs[1].default_value=.60
for i,loc in enumerate([(-2,-3,4),(3,-2,3),(2,2,3)]):
    data=bpy.data.lights.new('Source','AREA');data.energy=(420,180,380)[i];data.size=(2.1,2.8,2.0)[i]
    data.color=((1,.86,.75),(.69,.85,1),(.76,1,.95))[i]
    ob=bpy.data.objects.new('Source',data);scene.collection.objects.link(ob);ob.location=loc
    ob.rotation_euler=(Vector((0,0,1))-ob.location).to_track_quat('-Z','Y').to_euler()
cam=bpy.data.objects.new('Camera',bpy.data.cameras.new('Study camera'));scene.collection.objects.link(cam);scene.camera=cam;cam.data.type='ORTHO'
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.001))
mat=bpy.data.materials.new('Satin gray');mat.diffuse_color=(.23,.29,.30,1);bpy.context.object.data.materials.append(mat)
scene.render.resolution_x=500;scene.render.resolution_y=494;scene.render.resolution_percentage=100
studies=['Overhead reach','Deep squat','Cross-body reach','Axial twist','One knee','Palm support','Closed grip']
stats={}
for i,n in enumerate(studies):
    reset(rig);a=bpy.data.actions['Study • '+n];rig.animation_data.action=a;rig.animation_data.action_slot=a.slots[0]
    scene.frame_set(1)
    o=next(o for o in scene.objects if o.type=='MESH' and o.get('operative_lod')==0)
    ob=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    vertices=np.zeros(len(ob.data.vertices)*3,np.float32);ob.data.vertices.foreach_get('co',vertices);vertices=vertices.reshape(-1,3)
    low,high=vertices.min(0),vertices.max(0)
    at=Vector((low+high)/2)
    stats[n]={'bounds_min':low.tolist(),'bounds_max':high.tolist(),'hand_L':list(rig.pose.bones['hand.L'].head),'knee_R':list(rig.pose.bones['shin.R'].head)}
    offsets=[(1.0,-4,.46),(3.0,-3,.85),(.6,-4,.53),(1.6,-4,.67),(3.3,-3,.7),(3.6,-3,.88),(2.8,-3,.24)]
    offset=Vector(offsets[i])
    height=high[2]-low[2]
    cam.data.ortho_scale=max(height+.17,1.25)
    if n=='Closed grip':
        at=(rig.pose.bones['hand.L'].tail+rig.pose.bones['cell'].head)/2;cam.data.ortho_scale=.235
        offset=Vector((1.8,-3,.4))
    cam.location=at+offset;cam.rotation_euler=(at-cam.location).to_track_quat('-Z','Y').to_euler()
    scene.render.filepath=str(base/'.work/motion'/f'study_{i}.png');bpy.ops.render.render(write_still=True)
(base/'.work/motion/study_stats.json').write_text(json.dumps(stats,indent=2))
