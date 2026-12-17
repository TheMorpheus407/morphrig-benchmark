"""Softbox rig for inspection and editorial cameras."""
import bpy,math
from mathutils import Vector as V
from model import lin
def setup(size=(740,1080),samples=6,floor=False):
    sc=bpy.context.scene
    sc.render.engine='CYCLES'
    sc.cycles.samples=samples
    sc.cycles.use_denoising=True
    sc.cycles.max_bounces=3
    sc.cycles.use_adaptive_sampling=False
    cp=bpy.context.preferences.addons['cycles'].preferences
    cp.compute_device_type='OPTIX'
    cp.get_devices()
    for d in cp.devices:
        d.use=d.type=='OPTIX'
    if any(d.use for d in cp.devices):sc.cycles.device='GPU'
    sc.render.resolution_x,sc.render.resolution_y=size
    sc.render.resolution_percentage=100
    sc.view_settings.view_transform='AgX'
    sc.view_settings.look='AgX - Medium High Contrast'
    sc.world=bpy.data.worlds.new('Studio')
    sc.world.color=(.29,.34,.48)
    focus=V((0,0,1.1))
    for pos,power,r,col in [((-1.85,-2.14,3.57),206,1.8,(1,.85,.77)),((2.44,-1.96,2.13),131,2,(.66,.86,1)),((-.78,1.68,2.32),235,1.34,(.33,.75,1)),((1.45,1.41,2.8),152,1.66,(1,.72,.44))]:
        bpy.ops.object.light_add(type='AREA',location=pos)
        l=bpy.context.object
        l.data.energy=power;l.data.size=r;l.data.color=col
        l.rotation_euler=(focus-V(pos)).to_track_quat('-Z','Y').to_euler()
        l.hide_set(True)
    if floor:
        bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.002))
        plane=bpy.context.object
        mat=bpy.data.materials.new('Sweep');mat.use_nodes=True
        mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=lin('#545D76')
        plane.data.materials.append(mat);plane.hide_set(True)
    bpy.ops.object.camera_add()
    cam=bpy.context.object;cam.hide_set(True)
    sc.camera=cam
    frame()
def frame(angle=0,look=(0,0,.91),span=2.1,tilt=6):
    sc=bpy.context.scene;cam=sc.camera
    cam.data.type='ORTHO'
    cam.data.ortho_scale=span
    t=math.radians(angle);a=math.radians(tilt)
    cam.location=V(look)+V((math.sin(t)*math.cos(a),-math.cos(t)*math.cos(a),math.sin(a)))*5
    cam.rotation_euler=(V(look)-cam.location).to_track_quat('-Z','Y').to_euler()
