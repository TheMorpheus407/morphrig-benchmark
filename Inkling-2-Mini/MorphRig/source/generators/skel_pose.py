"""Pose construction for the deformation skeleton.

The animator builds world matrices per bone in topo order and pushes
them into the armature's pose bones. Rotations are local quaternions
about the bone-parent's local frame axes.
"""
import bpy
import math
from mathutils import Vector, Matrix, Euler

TOPO_ORDER = [
    "root", "pelvis", "spine_01", "spine_02", "chest", "neck", "head",
    "eye_l", "eye_r", "brow_l", "brow_r", "lid_l", "lid_r", "jaw", "tongue",
    "clavicle_l", "clavicle_r",
    "upper_arm_l", "upper_arm_r", "lower_arm_l", "lower_arm_r",
    "hand_l", "hand_r",
    "finger_0_l_1", "finger_0_r_1", "finger_1_l_1", "finger_1_r_1",
    "finger_2_l_1", "finger_2_r_1", "finger_3_l_1", "finger_3_r_1",
    "finger_0_l_2", "finger_0_r_2", "finger_1_l_2", "finger_1_r_2",
    "finger_2_l_2", "finger_2_r_2", "finger_3_l_2", "finger_3_r_2",
    "finger_0_l_3", "finger_0_r_3", "finger_1_l_3", "finger_1_r_3",
    "finger_2_l_3", "finger_2_r_3", "finger_3_l_3", "finger_3_r_3",
    "thumb_l_1", "thumb_r_1", "thumb_l_2", "thumb_r_2", "thumb_l_3", "thumb_r_3",
    "thigh_l", "thigh_r", "shin_l", "shin_r", "foot_l", "foot_r", "toe_l", "toe_r",
]


def quat_align(from_vec, to_vec):
    from_vec = from_vec.normalized()
    to_vec = to_vec.normalized()
    dot = from_vec.dot(to_vec)
    if dot > 0.999999:
        return Vector((1.0, 0.0, 0.0, 0.0))
    if dot < -0.999999:
        axis = Vector((1, 0, 0)) if abs(from_vec.z) < 0.9 else Vector((0, 1, 0))
        axis = axis - from_vec * from_vec.dot(axis)
        axis.normalize()
        return axis.axis_angle(math.pi)
    axis = from_vec.cross(to_vec)
    angle = math.acos(dot)
    return axis.normalized().axis_angle(angle)


class SkeletonRig:
    def __init__(self):
        self.arm = None
        self._local = {}
        self._parents = {}
        self._rest_world = None

    def setup(self, arm_obj):
        self.arm = arm_obj
        for pb in arm_obj.pose.bones:
            self._local[pb.name] = pb.matrix.copy()
            self._parents[pb.name] = pb.parent.name if pb.parent else None
            pb.rotation_mode = "XYZ"
        self._compute_rest()

    def _compute_rest(self):
        self._rest_world = {}
        for name in TOPO_ORDER:
            if name not in self._local:
                continue
            parent = self._parents[name]
            if parent is None:
                self._rest_world[name] = self._local[name]
            else:
                self._rest_world[name] = self._rest_world[parent] @ self._local[name]

    def rest(self, name):
        return self._rest_world[name]

    def local(self, name):
        return self._local[name]

    def parent(self, name):
        return self._parents[name]

    # ---------- helpers ----------
    def local_rotate(self, name, q_extra, T_extra=None):
        """Return local matrix: rest translation + extra local rotation."""
        rest = self._local[name]
        T = rest.to_translation()
        if T_extra is not None:
            T = T + T_extra
        R_rest = rest.to_quaternion()
        q = q_extra * R_rest
        return Matrix.Translation(T) @ q.to_matrix().to_4x4()

    def world_from_direction(self, bone_name, head_world, desired_dir, extra_q=None):
        """World matrix for a bone with head at head_world and local +Y pointing
        along desired_dir (world). extra_q applied additionally about bone's local axes."""
        rest_local = self._local[bone_name]
        rest_y_local = rest_local.to_quaternion().to_matrix().col[1].normalized()
        # local Y direction in world at rest (in bone's own rest local frame)
        q_rest = rest_local.to_quaternion()
        # new world rotation: rotate by quat_align(rest_y_local_world_direction, desired_dir)
        world_rest_y = self._rest_world[bone_name].to_quaternion().to_matrix().col[1].normalized()
        q_align = quat_align(world_rest_y, desired_dir.normalized())
        q_world = q_align * self._rest_world[bone_name].to_quaternion()
        if extra_q is not None:
            q_world = q_world * extra_q
        return Matrix.Translation(head_world) @ q_world.to_matrix().to_4x4()

    # ---------- apply ----------
    def apply(self, world_dict):
        """Push world matrices into pose bones. world_dict: name -> Matrix (world).
        Any bone missing from dict keeps rest rotation relative to parent."""
        world = {}
        for name in TOPO_ORDER:
            if name not in self._local:
                continue
            parent = self._parents[name]
            if name in world_dict:
                world[name] = world_dict[name]
            elif parent is None:
                world[name] = self._local[name]
            else:
                world[name] = world[parent] @ self._local[name]
        for name in TOPO_ORDER:
            pb = self.arm.pose.bones[name]
            if name not in world:
                continue
            parent = self._parents[name]
            if parent is None:
                pb.matrix = world[name]
            else:
                parent_world = world.get(parent)
                if parent_world is None:
                    pb.matrix = world[name]
                else:
                    pb.matrix = parent_world.inverted() @ world[name]
        bpy.context.view_layer.update()

    # ---------- world composition helpers ----------
    def root_world(self, pos, yaw):
        return Matrix.Rotation(yaw, 4, Vector((0, 0, 1))) @ Matrix.Translation(Vector(pos))

    def bone_world_chain(self, name, parent_world, extra_q=None):
        """World matrix of `name` with extra local quaternion applied."""
        rest = self._local[name]
        T = rest.to_translation()
        R_rest = rest.to_quaternion()
        if extra_q is None:
            return parent_world @ rest
        q = extra_q * R_rest
        return parent_world @ (Matrix.Translation(T) @ q.to_matrix().to_4x4())

    def head_world(self, name, parent_world):
        """World translation of the bone head, starting from parent_world."""
        return parent_world @ self._local[name].to_translation()


def compute_leg_ik(hip_world, ankle_target, pole_dir, thigh_len, shin_len, knee_sign=1.0):
    """Compute knee position and world matrices for thigh, shin, foot.

    hip_world: Vector
    ankle_target: Vector
    pole_dir: Vector (unit) — knee forward direction (e.g. character forward)
    Returns dict:
      'knee': Vector
      'thigh_rot': Quaternion (world rotation for thigh bone)
      'shin_rot': Quaternion (world rotation for shin bone)
      'thigh_len': float, 'shin_len': float
    """
    d = hip_world.distance(ankle_target)
    max_reach = thigh_len + shin_len - 0.0005
    if d > max_reach:
        d = max_reach
    d = max(d, 0.05)

    direction = (ankle_target - hip_world).normalized()
    proj_pole = pole_dir - direction * pole_dir.dot(direction)
    if proj_pole.length < 1e-4:
        proj_pole = Vector((0, -1.0, 0.0)) - direction * (Vector((0, -1.0, 0)).dot(direction))
        if proj_pole.length < 1e-4:
            proj_pole = Vector((1, 0, 0)) - direction * (Vector((1, 0, 0)).dot(direction))
    proj_pole = proj_pole.normalized()

    cos_a = (thigh_len ** 2 + d ** 2 - shin_len ** 2) / (2 * thigh_len * d)
    cos_a = max(-1.0, min(1.0, cos_a))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))

    knee = hip_world + direction * (thigh_len * cos_a) + proj_pole * (thigh_len * sin_a)
    # guard: if knee is behind (wrong side), flip pole contribution
    knee_side_dot = (knee - hip_world).dot(pole_dir)
    if knee_side_dot < 0 and sin_a > 0.001:
        knee = hip_world + direction * (thigh_len * cos_a) - proj_pole * (thigh_len * sin_a)

    thigh_dir = (knee - hip_world).normalized()
    shin_dir = (ankle_target - knee).normalized()
    return {"knee": knee, "thigh_dir": thigh_dir, "shin_dir": shin_dir, "d": d}
