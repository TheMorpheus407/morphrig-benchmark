"""2-bone leg IK + world-orientation conversion to local euler."""
import math
from mathutils import Vector, Euler, Quaternion, Matrix


def quat_align(from_vec, to_vec):
    from_vec = from_vec.normalized()
    to_vec = to_vec.normalized()
    dot = from_vec.dot(to_vec)
    if dot > 0.999999:
        return Quaternion((1.0, 0.0, 0.0, 0.0))
    if dot < -0.999999:
        axis = Vector((1, 0, 0)) if abs(from_vec.z) < 0.9 else Vector((0, 1, 0))
        axis = axis - from_vec * from_vec.dot(axis)
        axis.normalize()
        return Quaternion(axis.normalized(), math.pi)
    axis = from_vec.cross(to_vec)
    angle = math.acos(dot)
    return Quaternion(axis.normalized(), angle)


# rest bone directions (world, character facing -Y, right +X, up +Z)
REST_THIGH_DIR = Vector((0, 0, -1))
REST_SHIN_DIR = Vector((0, 0, -1))
REST_FOOT_DIR = Vector((0, -0.9021, -0.4315)).normalized()

# rest eulers (local frame, before any pose change)
REST_THIGH_EULER = Euler((-math.pi / 2, 0, 0), "XYZ")   # thigh points down
REST_SHIN_EULER = Euler((-math.pi / 2, 0, 0), "XYZ")
REST_FOOT_EULER = Euler((-2.6955, 0, 0), "XYZ")

THIGH_LEN = 0.42
SHIN_LEN = 0.39


def solve_leg(hip, ankle, pole_dir=Vector((0, -1, 0)), thigh_len=THIGH_LEN, shin_len=SHIN_LEN):
    """Compute thigh and shin world rotations for leg reaching (hip -> ankle).

    hip, ankle: Vector world positions
    pole_dir: Vector world unit — knee forward direction (typically character forward)
    Returns dict with:
      'thigh_dir': Vector (world), 'shin_dir': Vector (world),
      'knee': Vector (world), 'reach': float
    """
    d = (hip - ankle).length
    max_reach = thigh_len + shin_len - 0.0005
    if d > max_reach:
        d = max_reach
    d = max(d, 0.05)

    direction = (ankle - hip).normalized()

    # pole direction perpendicular to leg direction
    proj_pole = pole_dir - direction * pole_dir.dot(direction)
    if proj_pole.length < 0.02:
        # direction ~ parallel to pole: choose any perpendicular
        proj_pole = Vector((1, 0, 0)) - direction * direction.dot(Vector((1, 0, 0)))
        if proj_pole.length < 0.02:
            proj_pole = Vector((0, 0, 1)) - direction * direction.dot(Vector((0, 0, 1)))
    proj_pole = proj_pole.normalized()

    cos_a = (thigh_len ** 2 + d ** 2 - shin_len ** 2) / (2 * thigh_len * d)
    cos_a = max(-1.0, min(1.0, cos_a))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))

    knee = hip + direction * (thigh_len * cos_a) + proj_pole * (thigh_len * sin_a)
    thigh_dir = (knee - hip).normalized()
    shin_dir = (ankle - knee).normalized()
    return {"knee": knee, "thigh_dir": thigh_dir, "shin_dir": shin_dir, "d": d}


def leg_eulers(hip, ankle, yaw=0.0, pole_dir=None, foot_tilt=0.0, thigh_len=THIGH_LEN, shin_len=SHIN_LEN):
    """Compute the local euler for thigh/shin/foot that places the leg legibly.

    hip, ankle: Vector world positions (character-facing -Y at yaw=0; apply yaw via rotation)
    yaw: character yaw (rotation about Z); if non-zero, pelvis not rest-pose. For
         in-place animation yaw is applied at root so legs are computed in rest frame.
    foot_tilt: extra euler_x on foot (heel/toe pivot in rest frame)
    Returns (thigh_euler, shin_euler, foot_euler)
    """
    if pole_dir is None:
        pole_dir = Vector((0, -1, 0))  # character forward

    ik = solve_leg(hip, ankle, pole_dir, thigh_len, shin_len)

    # world rotations (character frame, yaw applied via rotation_euler composition internally)
    thigh_world_rot = quat_align(REST_THIGH_DIR, ik["thigh_dir"])
    shin_world_rot = quat_align(REST_SHIN_DIR, ik["shin_dir"])

    # local eulers (rest @ extra composition)
    thigh_rest_quat = REST_THIGH_EULER.to_quaternion().normalized()
    shin_rest_quat = REST_SHIN_EULER.to_quaternion().normalized()
    foot_rest_quat = REST_FOOT_EULER.to_quaternion().normalized()

    # local_extra = rest⁻¹ @ world  (since world = rest @ extra => extra = rest⁻¹ @ world)
    thigh_extra = thigh_rest_quat.inverted() * thigh_world_rot
    shin_extra = shin_rest_quat.inverted() * shin_world_rot

    thigh_euler = thigh_extra.to_euler("XYZ")
    shin_euler = shin_extra.to_euler("XYZ")

    # foot: rotate foot to keep toe/ankle direction aligned with computed ankle target.
    # Keep same rest frame (feet always flat-ish); just add heel/toe tilt extra.
    foot_extra_quat = Euler((foot_tilt, 0, 0), "XYZ").to_quaternion().normalized()
    foot_extra = foot_extra_quat
    foot_euler = foot_extra.to_euler("XYZ")

    return thigh_euler, shin_euler, foot_euler
