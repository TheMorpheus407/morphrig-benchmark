"""Animation clip builder for the deformation skeleton (FK/IK).

Usage:
    builder = ClipBuilder(arm_obj, duration=2.0, fps=30, loop=True)
    builder.build(pose_fn)      # pose_fn(f) sets pose for frame f (0-indexed)
    builder.action              # finished Action
    builder.n_frames            # frame count
"""
import bpy
import math
from mathutils import Vector, Matrix, Euler, Quaternion

FPS = 30


class ClipBuilder:
    def __init__(self, arm_obj, duration=1.0, fps=FPS, loop=False, markers=None, name="clip"):
        self.arm = arm_obj
        self.fps = fps
        self.duration = duration
        self.n_frames = max(2, int(round(duration * fps)))
        self.loop = loop
        self.markers = markers or []
        self.name = name
        self.action = None
        self._rest_euler = {}
        self._rest_location = {}
        self._rest_rot_quat = {}

    def _setup(self):
        arm = self.arm
        arm.animation_data_create()
        self.action = bpy.data.actions.new(name=self.name)
        self.action.use_fake_user = True
        arm.animation_data.action = self.action
        self.action.use_cyclic = self.loop
        self.action.frame_start = 0
        self.action.frame_end = self.n_frames
        self.action.use_frame_range = True
        for pb in arm.pose.bones:
            M = pb.matrix.copy()
            self._rest_euler[pb.name] = pb.rotation_euler.copy()
            self._rest_location[pb.name] = pb.location.copy()
            self._rest_rot_quat[pb.name] = M.to_quaternion()

    def set_euler(self, name, euler):
        self.arm.pose.bones[name].rotation_euler = euler

    def set_euler_extra(self, name, extra_euler):
        """Set local euler delta (applied after rest rotation in local frame)."""
        pb = self.arm.pose.bones[name]
        pb.rotation_euler = extra_euler

    def set_loc(self, name, loc):
        self.arm.pose.bones[name].location = loc

    def build(self, pose_fn):
        self._setup()
        arm = self.arm
        prev = {}
        for f in range(self.n_frames):
            pose_fn(f, self)
            # insert keys for changed bones
            for name, pb in arm.pose.bones.items():
                e = pb.rotation_euler
                if (name, "e") not in prev or abs(prev[(name, "e")].x - e.x) > 1e-6 or abs(prev[(name, "e")].y - e.y) > 1e-6 or abs(prev[(name, "e")].z - e.z) > 1e-6:
                    arm.keyframe_insert(data_path=f'pose.bones["{name}"].rotation_euler', frame=f + 1)
                    prev[(name, "e")] = e.copy()
                loc = pb.location
                if (name, "loc") not in prev or abs(prev[(name, "loc")].x - loc.x) > 1e-7 or abs(prev[(name, "loc")].y - loc.y) > 1e-7 or abs(prev[(name, "loc")].z - loc.z) > 1e-7:
                    for idx in range(3):
                        arm.keyframe_insert(data_path=f'pose.bones["{name}"].location', frame=f + 1, index=idx)
                    prev[(name, "loc")] = loc.copy()
        # loop clips: insert final pose at frame n+1 so the cycle wraps smoothly
        if self.loop:
            pose_fn(self.n_frames, self)
            for name, pb in arm.pose.bones.items():
                e = pb.rotation_euler
                arm.keyframe_insert(data_path=f'pose.bones["{name}"].rotation_euler', frame=self.n_frames + 1)
                loc = pb.location
                for idx in range(3):
                    arm.keyframe_insert(data_path=f'pose.bones["{name}"].location', frame=self.n_frames + 1, index=idx)

        # assign the slot so the action is actually evaluated
        try:
            suitable = arm.animation_data.action_suitable_slots
            if suitable:
                arm.animation_data.action_slot = suitable[0]
        except Exception:
            pass
        # markers
        for frame, marker_name in self.markers:
            m = self.action.pose_markers.new(marker_name)
            m.frame = frame + 1
        return self.action


def init_rest():
    pass


def compute_world_root(root_pos, root_yaw):
    """World matrix of root: translation @ yaw rotation."""
    return Matrix.Rotation(root_yaw, 4, Vector((0, 0, 1))) @ Matrix.Translation(root_pos)


def bone_world_rotation_desired(local_rest_quat, desired_world_rot):
    """Return the local rotation quaternion: Q_local_extra that, when applied
    as the pose-bone's extra rotation, produces the desired world rotation.

    local_rest_quat: the rest rotation quaternion of the bone (world space at rest)
    desired_world_rot: the desired world rotation quaternion of the bone
    """
    # total = rest @ extra = desired_world_rot (parent world = identity at rest;
    # but for pivoted bones (like pelvis in rotated frame), parent world rotation
    # applies on top.
    # local = rest @ extra = parent_world⁻¹ @ desired
    # local_extra must equal parent_world⁻¹ @ desired @ rest⁻¹... complicated.
    raise NotImplementedError
