"""Bake an animator's control-rig pose to a named deform action.

Open source/Operative.blend, pose Operative_Controls (IK/FK/pole/finger/face),
then run:
  blender -b source/Operative.blend -P tools/bake_from_controls.py -- MyPose 30

The control rig drives the deform skeleton through constraints whose influence
is controlled by the custom properties ik_blend / fk_blend. The script turns the
IK influence on, evaluates the dependency graph, keys the deform bones to the
new action, then restores the original influence values so the delivered
animation actions remain clean and exportable.
"""
import bpy, sys

root = bpy.data.objects.get("Operative_Rig")
ctrl = bpy.data.objects.get("Operative_Controls")
if not root or not ctrl:
    raise RuntimeError("Open source/Operative.blend first")
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
name = args[0] if args else "ControlBake"
frames = int(args[1]) if len(args) > 1 else 1
scene = bpy.context.scene

original = {}
for pb in root.pose.bones:
    for c in pb.constraints:
        if c.type == "IK":
            original[c] = c.influence
            c.influence = ctrl.get("ik_blend", 0.0)
bpy.context.view_layer.update()

act = bpy.data.actions.new(name)
act.use_fake_user = True
root.animation_data_create()
root.animation_data.action = act
for f in range(1, frames + 1):
    scene.frame_set(f)
    bpy.context.view_layer.update()
    for pb in root.pose.bones:
        pb.keyframe_insert(data_path="rotation_euler", frame=f, group=pb.name)
        pb.keyframe_insert(data_path="location", frame=f, group=pb.name)
act["baked_from"] = ctrl.name
act["duration_s"] = round(frames / scene.render.fps, 4)
act["frame_count"] = frames
act["fps"] = scene.render.fps
for c, v in original.items():
    c.influence = v
print("BAKED_CONTROL_ACTION", name, frames)
