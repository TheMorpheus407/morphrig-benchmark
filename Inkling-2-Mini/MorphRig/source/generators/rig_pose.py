"""Pose solving utilities for the deformation skeleton.

All matrices are in armature (= world) space. The skeleton is posed by
writing per-bone world matrices, which are then converted to local matrices
for the pose bones with the correct rest local offsets.
"""
import bpy
import math
import numpy as np
from mathutils import Vector, Matrix, Euler

import rig_defs


class PoseSolver:
    def __init__(self, arm_obj):
        self.arm = arm_obj
        self._rest_world = {}
        self._local_rest = {}
        self._parents = {}
        self._order = []
        self._compute_rest()

    def _compute_rest(self):
        bones = self.arm.data.bones
        # collect pose-bone order (DFS from root)
        def dfs(b, depth):
            self._order.append((b.name, depth))
            for c in b.children:
                dfs(c, depth + 1)
        dfs(bones["root"], 0)
        self._order.sort(key=lambda x: x[1])
        self._order = [name for name, _ in self._order]

        for pb in self.arm.pose.bones:
            self._local_rest[pb.name] = pb.matrix.copy()
            self._parents[pb.name] = pb.parent.name if pb.parent else None
        # compute rest world matrices (bottom-up)
        for name, _ in [(n, d) for n, d in sorted(self._order, key=lambda x: -x[1])]:
            pass
        # simpler: compute recursively
        def compute_world(name):
            if name in self._rest_world:
                return self._rest_world[name]
            parent = self._parents[name]
            M = self._local_rest[name]
            if parent is None:
                world = M
            else:
                world = compute_world(parent) @ M
            self._rest_world[name] = world
            return world

        for n in list(self._local_rest.keys()):
            compute_world(n)

    def rest_world(self, name):
        return self._rest_world[name]

    def apply_world(self, world_matrix_map):
        """Assign pose bones from world matrices. world_matrix_map: dict name->Matrix.

        Any bone missing from the map keeps its rest pose (computed from parent world
        if parent is present in the map; otherwise rest world).
        """
        for name in self._order:
            pb = self.arm.pose.bones[name]
            parent = self._parents[name]
            parent_world = world_matrix_map.get(parent) if parent else None
            if parent_world is None and parent is not None:
                parent_world = self._rest_world[parent]
            target = world_matrix_map.get(name)
            if target is None:
                target = parent_world @ self._local_rest[name] if parent_world else self._local_rest[name]
            if parent_world is None:
                local = target
            else:
                local = parent_world.inverted() @ target
            pb.matrix = local
        bpy.context.view_layer.update()


def leg_ik(solver, hip_pos, ankle_target, pole_dir, thigh_len, shin_len, knee_sign=1.0):
    """Compute knee/thigh/shin/foot target rotations in world space.

    hip_pos: Vector (world), ankle_target: Vector (world)
    pole_dir: Vector (world, normalized) — direction the knee points (typically forward)
    Returns: dict with thigh_rot (Quaternion), knee_rot (Quaternion)
    """
    d = hip_pos.distance(ankle_target)
    # clamp distance so IK stays valid
    max_reach = thigh_len + shin_len - 0.001
    if d > max_reach:
        d = max_reach
    d = max(d, 0.05)

    direction = (ankle_target - hip_pos).normalized()

    # project pole direction into plane perpendicular to direction
    proj_pole = pole_dir - direction * pole_dir.dot(direction)
    if proj_pole.length < 1e-4:
        # pole parallel to direction: choose default perpendicular
        # use character forward -Y as default
        proj_pole = Vector((-0.0, -1.0, 0.0)) - direction * (Vector((0, -1.0, 0)).dot(direction))
        if proj_pole.length < 1e-4:
            proj_pole = Vector((1, 0, 0)) - direction * (Vector((1, 0, 0)).dot(direction))
    proj_pole = proj_pole.normalized()

    # cosine law: angle at hip
    cos_a = (thigh_len ** 2 + d ** 2 - shin_len ** 2) / (2 * thigh_len * d)
    cos_a = max(-1.0, min(1.0, cos_a))
    theta_hip = math.acos(cos_a)

    # knee position: project direction to angle theta_hip toward pole side
    knee_dir = direction * math.cos(theta_hip) + proj_pole * math.sin(theta_hip)
    knee_dir = knee_dir.normalized()
    knee = hip_pos + knee_dir * thigh_len

    # angles at knee (interior): compute from geometry
    shin_dir = (ankle_target - knee).normalized()
    # thigh world rotations: thigh bone rest direction is from head (hip) to tail (knee)
    return {
        "knee": knee,
        "thigh_dir": knee_dir,
        "shin_dir": shin_dir,
    }


def point_on_segment(a, b, t):
    return a + (b - a) * t


def quat_align(from_vec, to_vec):
    """Return quaternion that rotates from_vec to to_vec (both unit vectors)."""
    from_vec = from_vec.normalized()
    to_vec = to_vec.normalized()
    dot = from_vec.dot(to_vec)
    if dot > 0.999999:
        return Vector((1.0, 0.0, 0.0, 0.0))
    if dot < -0.999999:
        # pick arbitrary perpendicular
        axis = Vector((1, 0, 0)) if abs(from_vec.z) < 0.9 else Vector((0, 1, 0))
        axis = axis - from_vec * from_vec.dot(axis)
        axis.normalize()
        return axis.axis_angle(math.pi)
    axis = from_vec.cross(to_vec)
    angle = math.acos(dot)
    axis_angle = axis.normalized().axis_angle(angle)
    # axis_angle is a quaternion in mathutils
    return axis_angle


def quat_align_matrix(from_vec, to_vec):
    q = quat_align(from_vec, to_vec)
    return q.to_matrix()


def rest_segment_dir_point(seg_start, seg_end):
    v = seg_end - seg_start
    return v.normalized()


def place_matrix_from_vec_to_anchor(anchor_point, direction, roll=0.0):
    """Build a world matrix with local axes: +Y = direction."""
    # build a frame: X = right, Y = forward, Z = up
    f = direction.normalized()
    up = Vector((0, 0, 1))
    if abs(f.dot(up)) > 0.98:
        # nearly vertical — pick different up
        up = Vector((0, 1, 0))
    right = up.cross(f).normalized()
    # recompute up
    real_up = right.cross(f).normalized()
    rot = Matrix(
        (
            (right.x, real_up.x, f.x, anchor_point.x),
            (right.y, real_up.y, f.y, anchor_point.y),
            (right.z, real_up.z, f.z, anchor_point.z),
            (0.0, 0.0, 0.0, 1.0),
        )
    )
    return rot
