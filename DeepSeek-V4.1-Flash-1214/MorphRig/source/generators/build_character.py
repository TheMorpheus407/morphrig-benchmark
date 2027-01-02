#!/usr/bin/env python3
"""Builds the MORPHRIG Operative character asset in Blender 5.1.
Usage: blender -b --factory-startup -P build_character.py -- <out.blend> <textures_dir>
Authored procedurally for this assignment (no third-party character meshes).
"""
import bpy, bmesh, math, os, sys, json, time
from mathutils import Vector, Matrix, Euler, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from char_rig_def import build_skeleton_spec, finger_points, FINGERS, HEIGHT
from char_mesh_common import (Part, MAT_NAMES, SKIN, SUIT, ARMOR, CYBER, ACCENT, HAIR, WHITE, MOUTH,
                              seg_weights, normalize_weights, loft_rings, loft_frames, uv_sphere,
                              ellipsoid_patch, curved_shell, box_part, cylinder_part, disc_part,
                              combine_parts, apply_face_uvs, tile_uv_fn)

# ----------------------------------------------------------------------------
# Skeleton data for weighting
# ----------------------------------------------------------------------------
SPEC = build_skeleton_spec()
DEFORM_SEGS = {n: (d['head'], d['tail']) for n, d in SPEC.items() if d['deform']}

def S(name):
    return SPEC[name]['head'], SPEC[name]['tail']

def w_segs(names, power=4.0, eps=0.012, max_infl=4):
    segs = [(n, *S(n)) for n in names]
    def fn(co):
        return seg_weights(co, segs, power=power, eps=eps, max_infl=max_infl)
    return fn

# ----------------------------------------------------------------------------
# Body part construction
# ----------------------------------------------------------------------------
def torso_weights(co):
    names = ['pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck', 'clavicle.L', 'clavicle.R']
    return seg_weights(co, [(n, *S(n)) for n in names], power=3.2, eps=0.035, max_infl=4)

def build_torso(parts):
    rings = [
        (0.858, 0.138, 0.090, 0.004),
        (0.886, 0.153, 0.101, 0.003),
        (0.922, 0.164, 0.109, 0.002),
        (0.960, 0.168, 0.112, 0.000),
        (0.996, 0.163, 0.108, 0.000),
        (1.032, 0.154, 0.103, 0.000),
        (1.072, 0.142, 0.096, 0.000),
        (1.112, 0.136, 0.092, 0.000),
        (1.158, 0.139, 0.094, 0.000),
        (1.206, 0.146, 0.099, -0.002),
        (1.256, 0.157, 0.106, -0.004),
        (1.306, 0.172, 0.113, -0.006),
        (1.356, 0.185, 0.113, -0.004),
        (1.402, 0.194, 0.106, 0.000),
        (1.434, 0.189, 0.096, 0.002),
        (1.458, 0.154, 0.086, 0.004),
        (1.476, 0.108, 0.075, 0.004),
        (1.488, 0.090, 0.068, 0.004),
    ]
    rings = [((0.0, yc, z), rx, ry) for z, rx, ry, yc in rings]
    p = loft_rings(rings, 32, (1, 0, 0), (0, 1, 0), SUIT, cap_start=True, cap_end=True)
    # sculpt subtle chest and glute volume
    for v in p.verts:
        x, y, z = v
        if y < 0.0:
            d = -0.026 * math.exp(-(((abs(x) - 0.066) / 0.048) ** 2 + ((z - 1.305) / 0.055) ** 2))
            v.y += d * min(1.0, max(0.0, -y / 0.05))
        else:
            d = 0.014 * math.exp(-(((abs(x) - 0.075) / 0.055) ** 2 + ((z - 0.935) / 0.055) ** 2))
            v.y += d * min(1.0, max(0.0, y / 0.05))
    p.set_weights(torso_weights)
    p.name = 'torso'
    parts.append(p)

def build_neck(parts):
    rings = []
    for z, rx, ry in [(1.425, 0.050, 0.047), (1.47, 0.047, 0.044), (1.505, 0.044, 0.042),
                      (1.54, 0.044, 0.043), (1.575, 0.047, 0.047), (1.60, 0.052, 0.054)]:
        rings.append(((0, -0.004, z), rx, ry))
    p = loft_rings(rings, 20, (1, 0, 0), (0, 1, 0), SKIN, cap_start=True, cap_end=True)
    p.set_weights(w_segs(['spine_03', 'neck', 'head'], power=3.0, eps=0.03))
    parts.append(p)

def build_legs(parts):
    for side, s in (('L', 1.0), ('R', -1.0)):
        rings_spec = [
            (0.972, 0.082, 0.090, 0.004),  # top inside pelvis
            (0.945, 0.090, 0.094, 0.003),
            (0.905, 0.089, 0.093, 0.002),
            (0.845, 0.084, 0.089, 0.001),
            (0.775, 0.078, 0.083, 0.000),
            (0.705, 0.072, 0.077, 0.001),
            (0.640, 0.066, 0.071, 0.004),
            (0.585, 0.061, 0.065, 0.006),
            (0.555, 0.059, 0.062, 0.006),
            (0.530, 0.058, 0.061, 0.004),
            (0.505, 0.056, 0.060, 0.002),
            (0.475, 0.054, 0.060, 0.004),
            (0.440, 0.053, 0.062, 0.007),
            (0.395, 0.052, 0.063, 0.010),
            (0.340, 0.050, 0.059, 0.011),
            (0.280, 0.046, 0.052, 0.011),
            (0.220, 0.041, 0.046, 0.010),
            (0.170, 0.037, 0.041, 0.010),
            (0.130, 0.035, 0.039, 0.010),
            (0.100, 0.036, 0.041, 0.010),
            (0.082, 0.038, 0.044, 0.010),
        ]
        rings = []
        for z, rx, ry, yc in rings_spec:
            # leg centerline x smoothly from 0.095 to 0.106
            t = max(0.0, min(1.0, (0.96 - z) / 0.86))
            cx = s * (0.095 + 0.011 * t)
            rings.append(((cx, yc, z), rx, ry))
        p = loft_rings(rings, 20, (1, 0, 0), (0, 1, 0), SUIT, cap_start=True, cap_end=True)
        p.set_weights(w_segs(['pelvis', f'thigh.{side}', f'calf.{side}', f'foot.{side}'], power=4.0, eps=0.012))
        p.name = f'leg_{side}'
        parts.append(p)

def build_feet(parts):
    for side, s in (('L', 1.0), ('R', -1.0)):
        cx = s * 0.106
        # main boot body lofted along -Y; use loft_frames with U=X, V=Z
        ys = [0.080, 0.062, 0.030, -0.010, -0.050, -0.095, -0.140, -0.180, -0.208, -0.220]
        cz = [0.054, 0.062, 0.065, 0.061, 0.055, 0.049, 0.043, 0.037, 0.030, 0.024]
        rxs = [0.030, 0.040, 0.048, 0.052, 0.055, 0.056, 0.052, 0.045, 0.033, 0.018]
        rzs = [0.048, 0.056, 0.059, 0.056, 0.050, 0.044, 0.038, 0.033, 0.025, 0.017]
        centers = [(cx, y, z) for y, z in zip(ys, cz)]
        # tangent along -Y => U=X, V=Z; radii ru=xhalf, rv=zhalf
        p = loft_frames(centers, rxs, rzs, 18, ARMOR, cap_start=True, cap_end=True, hint_u=(1, 0, 0))
        # weights: foot/toe blend by y, calf at top heel
        def fw(co, side=side):
            if co.y < -0.075:
                w = min(1.0, (-co.y - 0.075) / 0.06)
                return normalize_weights({f'toe.{side}': 0.35 + 0.65 * w, f'foot.{side}': 0.65 - 0.65 * w})
            if co.z > 0.085 and co.y > -0.03:
                w = min(1.0, (co.z - 0.085) / 0.06)
                return normalize_weights({f'foot.{side}': 1 - 0.5 * w, f'calf.{side}': 0.5 * w})
            return {f'foot.{side}': 1.0}
        p.set_weights(fw)
        p.name = f'boot_{side}'
        parts.append(p)
        # sole slab
        sole_c = [(cx, y, 0.010) for y in [0.082, 0.060, 0.020, -0.030, -0.085, -0.140, -0.185, -0.222]]
        sole_ru = [0.033, 0.044, 0.053, 0.057, 0.058, 0.055, 0.048, 0.024]
        sole_rv = [0.010, 0.012, 0.012, 0.012, 0.011, 0.010, 0.008, 0.006]
        sole = loft_frames(sole_c, sole_ru, sole_rv, 14, CYBER, cap_start=True, cap_end=True, hint_u=(1, 0, 0))
        sole.set_weights(fw)
        parts.append(sole)
        # toe cap armor
        cap = box_part((cx, -0.176, 0.044), (0.092, 0.078, 0.040), CYBER, rot_euler=(math.radians(-10), 0, 0), bevel=0.012, segments=2)
        cap.set_weights({f'toe.{side}': 0.85, f'foot.{side}': 0.15})
        parts.append(cap)
        # heel guard
        heel = box_part((cx, 0.070, 0.065), (0.070, 0.032, 0.075), CYBER, bevel=0.010, segments=2)
        heel.set_weights({f'foot.{side}': 1.0})
        parts.append(heel)
        # ankle/boot shaft ring
        shaft = loft_rings([((cx, 0.010, 0.115), 0.043, 0.046), ((cx, 0.010, 0.155), 0.040, 0.043),
                            ((cx, 0.010, 0.195), 0.039, 0.042)], 18, (1, 0, 0), (0, 1, 0), SUIT,
                           cap_start=False, cap_end=False)
        shaft.set_weights(w_segs([f'foot.{side}', f'calf.{side}'], power=3.0, eps=0.02))
        parts.append(shaft)
        # accent strip on boot toe top
        strip = box_part((cx, -0.165, 0.066), (0.042, 0.045, 0.006), ACCENT, rot_euler=(math.radians(-10), 0, 0))
        strip.set_weights({f'toe.{side}': 0.85, f'foot.{side}': 0.15})
        parts.append(strip)

def build_arms(parts):
    # right arm is organic (bare arm) with short sleeve cuff and bracer; left upper arm sleeved, forearm cybernetic
    for side, s in (('L', 1.0), ('R', -1.0)):
        if side == 'R':
            # short sleeve from shoulder to mid bicep
            rings_spec = [
                (1.448, 0.192, 0.055, 0.061),
                (1.405, 0.202, 0.058, 0.063),
                (1.355, 0.211, 0.055, 0.059),
                (1.310, 0.219, 0.053, 0.057),
                (1.292, 0.222, 0.054, 0.058),
            ]
            rings = [((s * x, 0.0, z), rx, ry) for z, x, rx, ry in rings_spec]
            slv = loft_rings(rings, 20, (1, 0, 0), (0, 1, 0), SUIT, cap_start=True, cap_end=False)
            slv.set_weights(w_segs([f'clavicle.{side}', f'upperarm.{side}'], power=3.0, eps=0.025))
            parts.append(slv)
            # organic arm skin from inside sleeve to wrist
            arm_rings_spec = [
                (1.335, 0.215, 0.049, 0.052),
                (1.300, 0.219, 0.049, 0.051),
                (1.255, 0.226, 0.048, 0.050),
                (1.205, 0.232, 0.046, 0.048),
                (1.170, 0.237, 0.045, 0.047),
                (1.145, 0.240, 0.044, 0.046),
                (1.118, 0.244, 0.044, 0.046),
                (1.075, 0.250, 0.043, 0.045),
                (1.020, 0.258, 0.040, 0.042),
                (0.965, 0.266, 0.036, 0.038),
                (0.920, 0.274, 0.033, 0.035),
                (0.892, 0.279, 0.032, 0.034),
                (0.875, 0.282, 0.031, 0.033),
            ]
            rings = [((s * x, 0.0, z), rx, ry) for z, x, rx, ry in arm_rings_spec]
            arm = loft_rings(rings, 20, (1, 0, 0), (0, 1, 0), SKIN, cap_start=True, cap_end=True)
            arm.set_weights(w_segs([f'upperarm.{side}', f'lowerarm.{side}', f'hand.{side}'], power=4.0, eps=0.014))
            parts.append(arm)
            # sleeve cuff ring
            cuff = loft_rings([((s * 0.2205, 0, 1.300), 0.054, 0.057), ((s * 0.2225, 0, 1.286), 0.055, 0.058)],
                              20, (1, 0, 0), (0, 1, 0), CYBER, cap_start=False, cap_end=False)
            cuff.set_weights({f'upperarm.{side}': 1.0})
            parts.append(cuff)
            # forearm bracer (partial shell outer side)
            bracer = curved_shell((s * 0.260, 0.0, 1.010), (0.055, 0.058, 0.150),
                                  math.pi - 1.05, math.pi + 1.05, -0.55, 0.55, thickness=0.010,
                                  nu=12, nv=8, mat=ARMOR)
            bracer.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(bracer)
            bstrip = box_part((s * 0.317, 0.0, 1.02), (0.006, 0.012, 0.13), ACCENT,
                              rot_euler=(0, s * math.radians(-8), 0))
            bstrip.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(bstrip)
            # wrist band
            wb = loft_rings([((s * 0.280, 0, 0.896), 0.036, 0.038), ((s * 0.281, 0, 0.880), 0.035, 0.037)],
                            18, (1, 0, 0), (0, 1, 0), CYBER, cap_start=False, cap_end=False)
            wb.set_weights({f'lowerarm.{side}': 0.5, f'hand.{side}': 0.5})
            parts.append(wb)
        else:
            # left upper arm sleeve down to elbow
            rings_spec = [
                (1.448, 0.192, 0.056, 0.061),
                (1.405, 0.202, 0.059, 0.063),
                (1.355, 0.211, 0.056, 0.060),
                (1.305, 0.218, 0.053, 0.057),
                (1.255, 0.225, 0.051, 0.054),
                (1.205, 0.232, 0.049, 0.052),
                (1.170, 0.237, 0.048, 0.050),
                (1.145, 0.240, 0.047, 0.049),
                (1.132, 0.242, 0.045, 0.047),
            ]
            rings = [((s * x, 0.0, z), rx, ry) for z, x, rx, ry in rings_spec]
            slv = loft_rings(rings, 20, (1, 0, 0), (0, 1, 0), SUIT, cap_start=True, cap_end=True)
            slv.set_weights(w_segs([f'upperarm.{side}', f'lowerarm.{side}'], power=4.0, eps=0.016))
            parts.append(slv)
            # cybernetic forearm shell (16-sided) from elbow to wrist
            cyb_spec = [
                (1.158, 0.240, 0.050, 0.052),
                (1.140, 0.242, 0.056, 0.058),
                (1.110, 0.246, 0.058, 0.060),
                (1.075, 0.250, 0.056, 0.058),
                (1.045, 0.254, 0.050, 0.053),
                (1.010, 0.259, 0.048, 0.050),
                (0.975, 0.265, 0.044, 0.047),
                (0.940, 0.270, 0.042, 0.045),
                (0.910, 0.275, 0.040, 0.043),
                (0.885, 0.279, 0.043, 0.046),
                (0.866, 0.282, 0.037, 0.040),
                (0.858, 0.283, 0.031, 0.033),
            ]
            rings = [((s * x, 0.0, z), rx, ry) for z, x, rx, ry in cyb_spec]
            cyb = loft_rings(rings, 16, (1, 0, 0), (0, 1, 0), CYBER, cap_start=True, cap_end=True)
            cyb.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(cyb)
            # armor rings/bulkheads on cyber forearm
            for zc, xc, rx, ry in [(1.125, 0.245, 0.061, 0.063), (1.035, 0.255, 0.055, 0.058),
                                   (0.955, 0.268, 0.047, 0.050), (0.890, 0.278, 0.047, 0.050)]:
                band = loft_rings([((s * xc, 0, zc - 0.010), rx, ry), ((s * xc, 0, zc + 0.010), rx, ry)],
                                  16, (1, 0, 0), (0, 1, 0), ARMOR, cap_start=False, cap_end=False)
                band.set_weights({f'lowerarm.{side}': 1.0})
                parts.append(band)
            # cyan conduit strips along outer forearm
            for yoff in (-0.022, 0.022):
                pts_c = []
                for z, x in [(1.135, 0.246), (1.075, 0.255), (1.010, 0.263), (0.945, 0.274), (0.900, 0.280)]:
                    xout = x + 0.054 * (1.0 - 0.25 * ((z - 1.03) / 0.12) ** 2)
                    pts_c.append((s * xout, yoff, z))
                strip = loft_frames(pts_c, 0.0045, 0.0045, 6, ACCENT, cap_start=True, cap_end=True, hint_u=(0, 1, 0))
                strip.set_weights({f'lowerarm.{side}': 1.0})
                parts.append(strip)
            # elbow joint sphere/ring
            elbow = uv_sphere((s * 0.241, 0.0, 1.142), (0.049, 0.051, 0.048), 16, 10, ARMOR)
            elbow.set_weights({f'upperarm.{side}': 0.35, f'lowerarm.{side}': 0.65})
            parts.append(elbow)
            # emitter barrel on outer wrist pointing along hand direction (-Z)
            em_cy = cylinder_part((s * 0.314, -0.004, 0.905), (s * 0.314, -0.004, 0.846), 0.019, 0.015, 14, CYBER, cap=True)
            em_cy.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(em_cy)
            em_ring = cylinder_part((s * 0.314, -0.004, 0.856), (s * 0.314, -0.004, 0.842), 0.019, 0.019, 14, ACCENT, cap=True)
            em_ring.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(em_ring)
            em_muzzle_dark = cylinder_part((s * 0.314, -0.004, 0.845), (s * 0.314, -0.004, 0.839), 0.011, 0.010, 12, HAIR, cap=True)
            em_muzzle_dark.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(em_muzzle_dark)
            # emitter heat-sink fins
            for k in range(3):
                fin = box_part((s * 0.300, -0.004, 0.888 - k * 0.012), (0.045, 0.036, 0.005), ARMOR)
                fin.set_weights({f'lowerarm.{side}': 1.0})
                parts.append(fin)
            # blade housing along dorsal/outer forearm
            # box long axis along forearm (tilt ~8 deg around Y)
            housing = box_part((s * 0.313, 0.000, 1.020), (0.030, 0.050, 0.235), ARMOR,
                               rot_euler=(0, s * math.radians(-8), 0), bevel=0.008, segments=2)
            housing.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(housing)
            h_strip = box_part((s * 0.331, 0.000, 1.028), (0.004, 0.020, 0.190), ACCENT,
                               rot_euler=(0, s * math.radians(-8), 0))
            h_strip.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(h_strip)
            # power-cell housing recess on back/outer forearm
            cellhouse = box_part((s * 0.307, 0.046, 1.010), (0.048, 0.022, 0.105), ARMOR,
                                 rot_euler=(0, s * math.radians(-8), 0), bevel=0.006, segments=1)
            cellhouse.set_weights({f'lowerarm.{side}': 1.0})
            parts.append(cellhouse)
            # retractable forearm blade (rest: partially extended past wrist), skinned to blade.L
            # axis from blade bone head to tail (elbow->wrist direction)
            bh, bt = S('blade.L')
            bd = (bt - bh).normalized()
            blen = (bt - bh).length
            # cross-section basis: thickness along +X, width along +Y
            bu = Vector((1, 0, 0))
            bv = bd.cross(bu).normalized()  # roughly -Y or +Y
            # blade from local t=0.70 to t=1.70 of bone length (extends 0.16 past wrist)
            stations = [0.68, 0.90, 1.20, 1.48, 1.66, 1.78]
            thick = [0.010, 0.008, 0.007, 0.005, 0.003, 0.0012]
            width = [0.020, 0.028, 0.030, 0.026, 0.017, 0.003]
            verts = []
            for t, th, wd in zip(stations, thick, width):
                c = bh + bd * (blen * t) + bu * 0.052
                # diamond-ish 6 verts
                verts += [c + bu * th, c + bv * wd, c - bu * th, c - bv * wd]
            nst = len(stations)
            faces = []
            for i in range(nst - 1):
                a = i * 4; b = (i + 1) * 4
                for k in range(4):
                    k2 = (k + 1) % 4
                    faces.append((a + k, a + k2, b + k2, b + k))
            faces.append((0, 1, 2, 3))
            faces.append(((nst - 1) * 4, (nst - 1) * 4 + 1, (nst - 1) * 4 + 2, (nst - 1) * 4 + 3))
            blade = Part('blade', verts, faces, [CYBER] * len(faces))
            blade.set_weights({'blade.L': 1.0})
            blade.add_tag('blade')
            parts.append(blade)
            # blade accent edge (thin)
            verts2 = []
            for t, th, wd in zip(stations, thick, width):
                c = bh + bd * (blen * t) + bu * 0.052
                verts2 += [c + bv * wd, c + bv * (wd + 0.0035), c + bu * (th + 0.002)]
            faces2 = []
            for i in range(nst - 1):
                a = i * 3; b = (i + 1) * 3
                for k in range(2):
                    faces2.append((a + k, a + k + 1, b + k + 1, b + k))
            bedge = Part('blade_edge', verts2, faces2, [ACCENT] * len(faces2))
            bedge.set_weights({'blade.L': 1.0})
            bedge.add_tag('blade')
            parts.append(bedge)

def build_hands(parts):
    for side, s in (('L', 1.0), ('R', -1.0)):
        organic = (side == 'R')
        cx = s * 0.286
        if organic:
            # organic palm
            rings = []
            for z, rx, ry, cy in [(0.874, 0.021, 0.032, 0.0), (0.855, 0.023, 0.038, -0.002),
                                  (0.830, 0.022, 0.042, -0.003), (0.808, 0.019, 0.041, -0.004),
                                  (0.798, 0.017, 0.038, -0.004)]:
                rings.append(((cx, cy, z), rx, ry))
            palm = loft_rings(rings, 18, (1, 0, 0), (0, 1, 0), SKIN, cap_start=True, cap_end=True)
            palm.set_weights(w_segs([f'hand.{side}'], power=4))
            palm.add_tag('hand_skin')
            parts.append(palm)
            # thenar bump
            thenar = uv_sphere((s * 0.276, -0.030, 0.845), (0.016, 0.020, 0.026), 12, 8, SKIN)
            thenar.set_weights({f'hand.{side}': 1.0})
            parts.append(thenar)
        else:
            # cyber palm: angular plates
            rings = []
            for z, rx, ry, cy in [(0.874, 0.021, 0.031, 0.0), (0.855, 0.024, 0.038, -0.002),
                                  (0.830, 0.023, 0.042, -0.003), (0.810, 0.020, 0.040, -0.004),
                                  (0.798, 0.017, 0.037, -0.004)]:
                rings.append(((cx, cy, z), rx, ry))
            palm = loft_rings(rings, 12, (1, 0, 0), (0, 1, 0), CYBER, cap_start=True, cap_end=True)
            palm.set_weights({f'hand.{side}': 1.0})
            parts.append(palm)
            backplate = box_part((s * 0.297, -0.004, 0.832), (0.014, 0.074, 0.072), ARMOR, bevel=0.006, segments=2)
            backplate.set_weights({f'hand.{side}': 1.0})
            parts.append(backplate)
            bpl_strip = box_part((s * 0.305, -0.004, 0.834), (0.004, 0.040, 0.022), ACCENT)
            bpl_strip.set_weights({f'hand.{side}': 1.0})
            parts.append(bpl_strip)
            # knuckle guard
            kn = box_part((s * 0.288, -0.004, 0.801), (0.030, 0.080, 0.020), ARMOR, bevel=0.005, segments=1)
            kn.set_weights({f'hand.{side}': 1.0})
            parts.append(kn)
        # fingers
        fp = finger_points(s)
        for fname, pts in fp.items():
            seg_bones = [f'{fname}_{i+1:02d}.{side}' for i in range(3)]
            if organic:
                allowed = [(f'hand.{side}', *S(f'hand.{side}'))] + [(b, pts[i], pts[i + 1]) for i, b in enumerate(seg_bones)]
                def fw(co, allowed=allowed, side=side):
                    return seg_weights(co, allowed, power=5.0, eps=0.006, max_infl=3)
                # radii
                base_r = 0.0105 if fname == 'thumb' else (0.0092 if fname != 'pinky' else 0.0080)
                radii = [base_r, base_r * 0.92, base_r * 0.82, base_r * 0.66]
                for i in range(3):
                    p0, p1 = pts[i], pts[i + 1]
                    seg = cylinder_part(p0, p1, radii[i], radii[i + 1], 10, SKIN, cap=True)
                    seg.set_weights(fw)
                    seg.add_tag('finger_skin')
                    parts.append(seg)
                    # joint sphere
                    if i < 2:
                        js = uv_sphere(p1, (radii[i + 1] * 1.08,) * 3, 10, 6, SKIN)
                        js.set_weights(fw)
                        parts.append(js)
            else:
                # mechanical phalanges: rigid per bone, segment cylinders + joint discs
                for i in range(3):
                    p0, p1 = pts[i], pts[i + 1]
                    r0 = (0.0108 if fname == 'thumb' else 0.0090) * (1.0 - 0.12 * i)
                    r1 = r0 * 0.82
                    seg = cylinder_part(p0, p1, r0, r1, 8, CYBER, cap=True)
                    seg.set_weights({seg_bones[i]: 1.0})
                    parts.append(seg)
                    # armor sleeve over proximal/middle segment
                    if i < 2:
                        d = (p1 - p0)
                        m0 = p0 + d * 0.18; m1 = p0 + d * 0.86
                        capseg = cylinder_part(m0, m1, r0 * 1.18, r1 * 1.20, 8, ARMOR, cap=True)
                        capseg.set_weights({seg_bones[i]: 1.0})
                        parts.append(capseg)
                    if i > 0:
                        jd = uv_sphere(p0, (r0 * 1.12,) * 3, 8, 5, ARMOR)
                        jd.set_weights({seg_bones[i]: 0.5, seg_bones[i - 1]: 0.5})
                        parts.append(jd)
                    if i == 0:
                        # accent tiny strip on outer side
                        c = (p0 + p1) * 0.5 + Vector((s * (r0 + 0.002), 0, 0))
                        st = box_part(c, (0.003, 0.006, (p1 - p0).length * 0.5), ACCENT)
                        st.set_weights({seg_bones[i]: 1.0})
                        parts.append(st)

def build_head(parts):
    segs, rings = 96, 64
    center = Vector((0.0, -0.002, 1.667))
    radii = Vector((0.081, 0.090, 0.117))
    head = uv_sphere(center, radii, segs, rings, SKIN)
    # sculpt facial features via displacement
    for v in head.verts:
        x, y, z = v.x, v.y, v.z
        # jaw taper and chin
        if z < 1.63:
            f = max(0.0, min(1.0, (1.63 - z) / 0.085))
            v.x *= (1.0 - 0.28 * (f ** 1.5))
            if y < 0.02:
                v.y -= 0.013 * (f ** 2) * min(1.0, max(0.0, (0.02 - y) / 0.05))
        # cheekbones slight widening
        if 1.60 < z < 1.70:
            w = math.exp(-((z - 1.648) / 0.028) ** 2)
            v.x *= (1.0 + 0.028 * w)
        # flatten face front slightly
        if y < -0.04:
            v.y = -0.04 + (v.y + 0.04) * 0.95
        # forehead/brow ridge
        if z > 1.695 and y < -0.02:
            br = math.exp(-((z - 1.713) / 0.016) ** 2)
            v.y -= 0.0040 * br * min(1.0, max(0.0, (-y - 0.02) / 0.05))
        # gentle eye socket recess
        for ex in (0.031, -0.031):
            dx = (x - ex) / 0.027
            dz = (z - 1.686) / 0.020
            if y < -0.03:
                dep = math.exp(-(dx * dx + dz * dz))
                v.y += 0.0030 * dep * min(1.0, max(0.0, (-y - 0.03) / 0.04))
        # nose bridge and tip (restrained projection)
        if y < -0.02:
            front = min(1.0, max(0.0, (-y - 0.02) / 0.05))
            nose = 0.0125 * math.exp(-((x / 0.013) ** 2 + ((z - 1.666) / 0.024) ** 2))
            tip = 0.0095 * math.exp(-((x / 0.018) ** 2 + ((z - 1.649) / 0.011) ** 2))
            nostrils = 0.0045 * math.exp(-(((abs(x) - 0.013) / 0.008) ** 2 + ((z - 1.642) / 0.007) ** 2))
            v.y -= (nose + tip + nostrils) * front
        # mouth support
        if y < -0.02:
            front = min(1.0, max(0.0, (-y - 0.02) / 0.05))
            mouth_sup = 0.0030 * math.exp(-((x / 0.035) ** 2 + ((z - 1.611) / 0.022) ** 2))
            v.y -= mouth_sup * front
        # chin protrusion
        if z < 1.60 and y < -0.02:
            ch = math.exp(-((x / 0.028) ** 2 + ((z - 1.575) / 0.018) ** 2))
            v.y -= 0.0045 * ch
    # cut eye openings so eyes sit in sockets rather than in front of the face
    keep_faces = []
    for f in head.faces:
        cx = sum(head.verts[i].x for i in f) / len(f)
        cy = sum(head.verts[i].y for i in f) / len(f)
        cz = sum(head.verts[i].z for i in f) / len(f)
        cut = False
        for ex in (0.031, -0.031):
            if cy < -0.03 and ((cx - ex) / 0.0092) ** 2 + ((cz - 1.686) / 0.0088) ** 2 < 1.0:
                cut = True
        if cy < -0.03 and (cx / 0.0190) ** 2 + ((cz - 1.6105) / 0.0048) ** 2 < 1.0:
            cut = True
        if not cut:
            keep_faces.append(f)
    used = sorted(set(i for f in keep_faces for i in f))
    remap = {old: new for new, old in enumerate(used)}
    head.faces = [tuple(remap[i] for i in f) for f in keep_faces]
    head.verts = [head.verts[i] for i in used]
    # tags and weights (built after face culling; tags/weights sized to all verts)
    tags = []
    for v in head.verts:
        t = {'head_skin'}
        if v.z < 1.625 and v.y < 0.025:
            t.add('jaw_region')
        if 1.695 < v.z < 1.745 and v.y < -0.01 and 0.008 < abs(v.x) < 0.075:
            t.add('brow_skin_L' if v.x > 0 else 'brow_skin_R')
        if 1.615 < v.z < 1.675 and v.y < -0.03 and 0.015 < abs(v.x) < 0.07:
            t.add('cheek_L' if v.x > 0 else 'cheek_R')
        tags.append(t)
    head.tags = tags
    head.mats = [SKIN] * len(head.faces)
    def hw(co):
        if co.z < 1.625 and co.y < 0.025:
            f = max(0.0, min(1.0, (1.625 - co.z) / 0.045))
            f = f * f * (3 - 2 * f)
            wj = 0.85 * f
            return normalize_weights({'head': 1.0 - wj, 'jaw': wj})
        return {'head': 1.0}
    head.set_weights(hw)
    parts.append(head)

    # ears
    for s in (1.0, -1.0):
        ear = uv_sphere((s * 0.0800, 0.000, 1.665), (0.0075, 0.017, 0.028), 14, 10, SKIN)
        ear.set_weights({'head': 1.0})
        parts.append(ear)
        inner = uv_sphere((s * 0.0835, -0.004, 1.665), (0.0045, 0.009, 0.016), 10, 8, SKIN)
        inner.set_weights({'head': 1.0})
        parts.append(inner)

    # eyes, lids, brows
    for side, s in (('L', 1.0), ('R', -1.0)):
        ex, ey, ez = s * 0.031, -0.0705, 1.686
        er = 0.0145
        # eyeball
        eye = uv_sphere((ex, ey, ez), (er, er, er), 24, 16, WHITE)
        eye.set_weights({f'eye.{side}': 1.0})
        eye.add_tag(f'eyeball_{side}')
        parts.append(eye)
        # iris / pupil discs facing forward -Y
        iris = disc_part((ex, ey - er - 0.0005, ez), (0, -1, 0), 0.0068, 20, ACCENT)
        iris.set_weights({f'eye.{side}': 1.0})
        parts.append(iris)
        pupil = disc_part((ex, ey - er - 0.0009, ez), (0, -1, 0), 0.0030, 16, HAIR)
        pupil.set_weights({f'eye.{side}': 1.0})
        parts.append(pupil)
        # eyelids: spherical patches around eye
        lc = (ex, ey, ez)
        lr = (er + 0.0015, er + 0.0015, er + 0.0015)
        lid_up = ellipsoid_patch(lc, lr, -math.pi / 2 - 1.08, -math.pi / 2 + 1.08, 0.22, 1.32, 14, 8, SKIN)
        lid_up.set_weights({'head': 1.0}); lid_up.add_tag(f'lid_up_{side}')
        parts.append(lid_up)
        lid_lo = ellipsoid_patch(lc, lr, -math.pi / 2 - 1.02, -math.pi / 2 + 1.02, -1.32, -0.46, 12, 7, SKIN)
        lid_lo.set_weights({'head': 1.0}); lid_lo.add_tag(f'lid_lo_{side}')
        parts.append(lid_lo)
        lash = ellipsoid_patch((ex, ey, ez), (er + 0.0021,) * 3, -math.pi / 2 - 1.00, -math.pi / 2 + 1.00, 0.20, 0.27, 14, 2, HAIR)
        lash.set_weights({'head': 1.0}); lash.add_tag(f'lid_up_{side}')
        parts.append(lash)
        # eyebrow strip above eye, sitting on the forehead surface
        bx0, bx1 = s * 0.012, s * 0.058
        bpts = []
        for k in range(5):
            u = k / 4.0
            x = bx0 + (bx1 - bx0) * u
            z = 1.7075 + 0.0060 * math.sin(math.pi * u) + 0.0015 * (1 - u)
            y = -0.0775 + 0.016 * (abs(x) / 0.060) ** 2
            bpts.append(((x, y, z), 0.0030 * (1 - 0.35 * u), 0.0050 * (1 - 0.35 * u)))
        brow = loft_rings(bpts, 10, (0, 1, 0), (0, 0, 1), HAIR, cap_start=True, cap_end=True)
        brow.set_weights({'head': 1.0})
        brow.add_tag(f'brow_{side}')
        parts.append(brow)

    # mouth: thinner lips hugging the face, dark cavity behind, teeth, tongue
    upper_pts = []
    lower_pts = []
    for k in range(13):
        u = k / 12.0
        x = -0.024 + 0.048 * u
        bump = math.exp(-((abs(x) - 0.008) / 0.010) ** 2)
        center_f = math.exp(-(x / 0.022) ** 2)
        # face surface curves back toward corners
        yc = -0.0835 + 0.010 * (abs(x) / 0.024) ** 2
        zu = 1.6135 + 0.0015 * bump - 0.0003 * center_f
        zl = 1.6080 - 0.0005 * center_f + 0.0004 * (1 - center_f)
        ru = 0.0032 + 0.0010 * center_f
        rv_u = 0.0032 + 0.0005 * center_f
        upper_pts.append(((x, yc, zu), ru, rv_u))
        ru_l = 0.0033 + 0.0010 * center_f
        rv_l = 0.0034 + 0.0009 * center_f
        lower_pts.append(((x, yc - 0.0003, zl), ru_l, rv_l))
    ulip = loft_rings(upper_pts, 12, (0, 1, 0), (0, 0, 1), MOUTH, cap_start=True, cap_end=True)
    ulip.set_weights({'head': 1.0}); ulip.add_tag('lip_upper'); ulip.add_tag('face_mouth')
    apply_face_uvs(ulip, None, 0, 1, (-0.03, 0.03), (1.60, 1.625))
    parts.append(ulip)
    llip = loft_rings(lower_pts, 12, (0, 1, 0), (0, 0, 1), MOUTH, cap_start=True, cap_end=True)
    llip.set_weights({'jaw': 0.9, 'head': 0.1}); llip.add_tag('lip_lower'); llip.add_tag('face_mouth')
    apply_face_uvs(llip, None, 0, 1, (-0.03, 0.03), (1.595, 1.62))
    parts.append(llip)
    # mouth cavity
    cav = uv_sphere((0.0, 0.002, 1.602), (0.040, 0.050, 0.055), 24, 14, MOUTH)
    cav.set_weights({'head': 1.0}); cav.add_tag('mouth_cavity'); cav.add_tag('face_mouth')
    apply_face_uvs(cav, None, 0, 0, (-0.03, 0.03), (1.59, 1.63))
    parts.append(cav)
    # teeth
    for row, zc, bone, tag in [('upper', 1.6105, 'head', 'teeth_upper'), ('lower', 1.6058, 'jaw', 'teeth_lower')]:
        for k in range(10):
            u = (k - 4.5) / 4.5
            x = 0.018 * math.sin(u * 1.25)
            y = -0.0810 + 0.0040 * (u ** 2)
            w = 0.0035 if abs(u) < 0.95 else 0.0032
            tooth = box_part((x, y, zc), (w, 0.0032, 0.0044 if row == 'lower' else 0.0058), WHITE, bevel=0.0010, segments=1)
            tooth.set_weights({bone: 1.0})
            tooth.add_tag(tag); tooth.add_tag('face_mouth')
            parts.append(tooth)
    # tongue
    tongue = uv_sphere((0.0, -0.062, 1.6000), (0.014, 0.010, 0.0045), 16, 10, MOUTH)
    tongue.set_weights({'jaw': 1.0}); tongue.add_tag('tongue'); tongue.add_tag('face_mouth')
    apply_face_uvs(tongue, None, 1, 1, (-0.02, 0.02), (1.59, 1.62))
    parts.append(tongue)

    # hair: skull cap + back/side shell + swept fringe locks + ponytail
    cap = ellipsoid_patch((0.0, 0.002, 1.678), (0.086, 0.097, 0.121), 0.0, 2 * math.pi, 0.50, 1.505, 40, 10, HAIR)
    cap.set_weights({'head': 1.0}); cap.add_tag('hair')
    parts.append(cap)
    back = ellipsoid_patch((0.0, 0.004, 1.672), (0.086, 0.097, 0.119), -0.30, math.pi + 0.30, -0.42, 0.56, 36, 8, HAIR)
    back.set_weights({'head': 1.0}); back.add_tag('hair')
    parts.append(back)
    # swept fringe locks (flatter, close to scalp)
    locks = [
        ([(0.054, -0.048, 1.760), (0.028, -0.075, 1.748), (-0.004, -0.085, 1.736), (-0.032, -0.080, 1.723)], 0.012, 0.0045),
        ([(0.046, -0.060, 1.750), (0.016, -0.080, 1.739), (-0.014, -0.085, 1.729), (-0.040, -0.075, 1.720)], 0.010, 0.0040),
        ([(0.026, -0.045, 1.772), (-0.002, -0.066, 1.760), (-0.032, -0.078, 1.748), (-0.054, -0.062, 1.736)], 0.010, 0.0038),
    ]
    for pts, wd, th in locks:
        centers = [Vector(p) for p in pts]
        lock = loft_frames(centers, [wd, wd * 0.95, wd * 0.72, wd * 0.30], [th, th, th * 0.75, th * 0.30], 10, HAIR,
                           cap_start=True, cap_end=True, hint_u=(0, 0, 1))
        lock.set_weights({'head': 1.0}); lock.add_tag('hair')
        parts.append(lock)
    # ponytail / data-cable braid with accent clasp
    tail_pts = [Vector(p) for p in [(0, 0.068, 1.715), (0, 0.090, 1.685), (0, 0.105, 1.640),
                                    (0, 0.115, 1.600), (0, 0.118, 1.565), (0, 0.112, 1.530),
                                    (0, 0.105, 1.495), (0, 0.100, 1.478)]]
    tail_r = [0.026, 0.028, 0.026, 0.022, 0.019, 0.016, 0.011, 0.004]
    tail = loft_frames(tail_pts, tail_r, [r * 0.85 for r in tail_r], 14, HAIR, cap_start=True, cap_end=True, hint_u=(1, 0, 0))
    def hair_w(co):
        return seg_weights(co, [('head', *S('head')), ('hair_01', *S('hair_01')), ('hair_02', *S('hair_02')), ('hair_03', *S('hair_03'))],
                           power=4.0, eps=0.02, max_infl=3)
    tail.set_weights(hair_w)
    tail.add_tag('hair')
    parts.append(tail)
    d = (tail_pts[1] - tail_pts[0]).normalized()
    ring = cylinder_part(tail_pts[0] + d * 0.012, tail_pts[0] + d * 0.034, 0.0305, 0.0315, 16, ACCENT, cap=True)
    ring.set_weights({'hair_01': 1.0}); ring.add_tag('hair')
    parts.append(ring)

def build_armor(parts):
    # chest cuirass shell around torso
    cuirass = curved_shell((0.0, -0.004, 1.350), (0.203, 0.132, 0.135),
                           -math.pi / 2 - 1.05, -math.pi / 2 + 1.05, -0.42, 0.62,
                           thickness=0.014, nu=18, nv=8, mat=ARMOR)
    cuirass.set_weights(w_segs(['spine_02', 'spine_03'], power=3.0, eps=0.04))
    cuirass.add_tag('armor_chest')
    parts.append(cuirass)
    # back plate
    backplate = curved_shell((0.0, 0.004, 1.350), (0.202, 0.132, 0.135),
                             math.pi / 2 - 0.95, math.pi / 2 + 0.95, -0.48, 0.58,
                             thickness=0.014, nu=16, nv=8, mat=ARMOR)
    backplate.set_weights(w_segs(['spine_02', 'spine_03'], power=3.0, eps=0.04))
    parts.append(backplate)
    # center chest emblem (3 slashes on right chest, accent chevron on left)
    for i in range(3):
        bar = box_part((-0.058 - i * 0.018, -0.134 - 0.003 * i, 1.372), (0.043, 0.006, 0.0075), ACCENT,
                       rot_euler=(0, math.radians(38), 0))
        bar.set_weights({'spine_03': 1.0}); parts.append(bar)
    chevron = box_part((0.070, -0.134, 1.370), (0.070, 0.008, 0.012), CYBER,
                       rot_euler=(0, math.radians(-12), 0))
    chevron.set_weights({'spine_03': 1.0}); parts.append(chevron)
    chev2 = box_part((0.082, -0.133, 1.350), (0.045, 0.008, 0.010), ACCENT,
                     rot_euler=(0, math.radians(-12), 0))
    chev2.set_weights({'spine_03': 1.0}); parts.append(chev2)
    # collar armor ring
    collar = loft_rings([((0, -0.002, 1.452), 0.108, 0.092), ((0, -0.002, 1.482), 0.094, 0.082),
                         ((0, -0.002, 1.515), 0.082, 0.074)], 28, (1, 0, 0), (0, 1, 0), ARMOR,
                        cap_start=False, cap_end=False)
    collar.set_weights(w_segs(['spine_03', 'neck'], power=3.0, eps=0.03))
    parts.append(collar)
    ctrim = loft_rings([((0, -0.002, 1.507), 0.084, 0.076), ((0, -0.002, 1.518), 0.081, 0.073)],
                       28, (1, 0, 0), (0, 1, 0), ACCENT, cap_start=False, cap_end=False)
    ctrim.set_weights(w_segs(['spine_03', 'neck'], power=3.0, eps=0.03))
    parts.append(ctrim)
    # spine rail on back
    for i in range(4):
        seg = box_part((0.0, 0.135, 1.30 + i * 0.032), (0.035, 0.020, 0.026), CYBER, bevel=0.004, segments=1)
        seg.set_weights({'spine_02': 0.4, 'spine_03': 0.6})
        parts.append(seg)
    # side waist plates
    for s in (1.0, -1.0):
        wp = box_part((s * 0.160, 0.004, 1.115), (0.024, 0.095, 0.105), ARMOR, bevel=0.008, segments=2)
        wp.set_weights({'spine_01': 0.7, 'spine_02': 0.3}); parts.append(wp)
    # belt
    belt = loft_rings([((0, 0.002, 0.982), 0.171, 0.115), ((0, 0.002, 0.998), 0.174, 0.118),
                       ((0, 0.002, 1.018), 0.172, 0.116), ((0, 0.002, 1.030), 0.166, 0.112)],
                      32, (1, 0, 0), (0, 1, 0), ARMOR, cap_start=False, cap_end=False)
    belt.set_weights({'pelvis': 1.0}); parts.append(belt)
    buckle = box_part((0.0, -0.119, 1.006), (0.060, 0.016, 0.038), CYBER, bevel=0.005, segments=2)
    buckle.set_weights({'pelvis': 1.0}); parts.append(buckle)
    bacc = box_part((0.0, -0.128, 1.006), (0.030, 0.006, 0.018), ACCENT)
    bacc.set_weights({'pelvis': 1.0}); parts.append(bacc)
    for s in (1.0, -1.0):
        pouch = box_part((s * 0.155, 0.020, 0.975), (0.040, 0.065, 0.075), SUIT, bevel=0.008, segments=1)
        pouch.set_weights({'pelvis': 1.0}); parts.append(pouch)
        clasp = box_part((s * 0.176, 0.020, 0.975), (0.008, 0.030, 0.018), ACCENT)
        clasp.set_weights({'pelvis': 1.0}); parts.append(clasp)
    # thigh strap/holster right, band left
    bandr = loft_rings([((-0.101, 0.0, 0.742), 0.080, 0.086), ((-0.101, 0.0, 0.762), 0.082, 0.088),
                        ((-0.101, 0.0, 0.782), 0.079, 0.085)], 20, (1, 0, 0), (0, 1, 0), SUIT,
                       cap_start=False, cap_end=False)
    bandr.set_weights({'thigh.R': 1.0}); parts.append(bandr)
    holster = box_part((-0.150, 0.006, 0.755), (0.044, 0.075, 0.130), ARMOR, bevel=0.008, segments=2)
    holster.set_weights({'thigh.R': 1.0}); parts.append(holster)
    hstrip = box_part((-0.174, 0.006, 0.760), (0.005, 0.040, 0.060), ACCENT)
    hstrip.set_weights({'thigh.R': 1.0}); parts.append(hstrip)
    bandl = loft_rings([((0.099, 0.0, 0.780), 0.080, 0.085), ((0.099, 0.0, 0.802), 0.083, 0.088),
                        ((0.099, 0.0, 0.815), 0.080, 0.085)], 20, (1, 0, 0), (0, 1, 0), CYBER,
                       cap_start=False, cap_end=False)
    bandl.set_weights({'thigh.L': 1.0}); parts.append(bandl)
    lplate = box_part((0.185, -0.005, 0.790), (0.022, 0.095, 0.085), ARMOR, bevel=0.006, segments=2)
    lplate.set_weights({'thigh.L': 1.0}); parts.append(lplate)
    lstrip = box_part((0.198, -0.005, 0.790), (0.006, 0.050, 0.020), ACCENT)
    lstrip.set_weights({'thigh.L': 1.0}); parts.append(lstrip)
    # shoulder pauldrons
    for side, s, big in (('L', 1.0, True), ('R', -1.0, False)):
        c = (s * 0.198, 0.0, 1.438)
        if big:
            rad = (0.108, 0.096, 0.082)
            lon_c = 0.0  # +X outer for left
            shell = curved_shell(c, rad, lon_c - 1.35, lon_c + 1.35, 0.12, 1.35, thickness=0.014, nu=14, nv=8, mat=ARMOR)
            shell.set_weights({f'upperarm.{side}': 1.0}); parts.append(shell)
            trim = curved_shell(c, (rad[0] + 0.002, rad[1] + 0.002, rad[2] + 0.002), lon_c - 1.35, lon_c + 1.35, 0.10, 0.22,
                                thickness=0.017, nu=14, nv=2, mat=ACCENT)
            trim.set_weights({f'upperarm.{side}': 1.0}); parts.append(trim)
            top = curved_shell((s * 0.192, 0.0, 1.452), (0.090, 0.080, 0.072), lon_c - 1.1, lon_c + 1.1, 0.25, 1.4,
                               thickness=0.016, nu=12, nv=6, mat=CYBER)
            top.set_weights({f'upperarm.{side}': 1.0}); parts.append(top)
        else:
            rad = (0.088, 0.085, 0.072)
            lon_c = math.pi  # -X outer for right
            shell = curved_shell(c, rad, lon_c - 1.15, lon_c + 1.15, 0.12, 1.32, thickness=0.012, nu=12, nv=7, mat=ARMOR)
            shell.set_weights({f'upperarm.{side}': 1.0}); parts.append(shell)
            trim = curved_shell(c, (rad[0] + 0.002, rad[1] + 0.002, rad[2] + 0.002), lon_c - 1.15, lon_c + 1.15, 0.10, 0.20,
                                thickness=0.015, nu=12, nv=2, mat=ACCENT)
            trim.set_weights({f'upperarm.{side}': 1.0}); parts.append(trim)
    # knee pads, shin guards
    for side, s in (('L', 1.0), ('R', -1.0)):
        knee = curved_shell((s * 0.105, -0.008, 0.535), (0.070, 0.078, 0.090),
                            -math.pi / 2 - 0.85, -math.pi / 2 + 0.85, -0.55, 0.55,
                            thickness=0.013, nu=12, nv=7, mat=ARMOR)
        knee.set_weights({f'calf.{side}': 1.0}); parts.append(knee)
        kstrip = box_part((s * 0.105, -0.083, 0.535), (0.045, 0.006, 0.055), ACCENT)
        kstrip.set_weights({f'calf.{side}': 1.0}); parts.append(kstrip)
        shin = curved_shell((s * 0.106, 0.004, 0.315), (0.063, 0.072, 0.205),
                            -math.pi / 2 - 0.80, -math.pi / 2 + 0.80, -0.68, 0.68,
                            thickness=0.012, nu=12, nv=8, mat=ARMOR)
        shin.set_weights({f'calf.{side}': 1.0}); parts.append(shin)
        sstrip = box_part((s * 0.106, -0.070, 0.310), (0.012, 0.006, 0.22), CYBER)
        sstrip.set_weights({f'calf.{side}': 1.0}); parts.append(sstrip)
    # back cabling/utility pouch
    util = box_part((0.08, 0.125, 1.13), (0.09, 0.040, 0.10), SUIT, bevel=0.012, segments=2)
    util.set_weights({'spine_01': 0.6, 'spine_02': 0.4}); parts.append(util)

# ----------------------------------------------------------------------------
# Separate props: PowerCell and Beacon
# ----------------------------------------------------------------------------
def build_power_cell():
    """Local-space mesh centered at origin with long axis along +Z (0.078m long, 0.044m dia)."""
    parts = []
    body = cylinder_part((0, 0, -0.034), (0, 0, 0.034), 0.0205, 0.0205, 20, CYBER, cap=True)
    parts.append(body)
    for z in (-0.034, 0.034):
        cap = cylinder_part((0, 0, z - 0.004 if z > 0 else z), (0, 0, z + 0.004 if z > 0 else z), 0.022, 0.022, 20, ARMOR, cap=True)
        parts.append(cap)
    band = cylinder_part((0, 0, -0.008), (0, 0, 0.008), 0.0215, 0.0215, 20, ACCENT, cap=True)
    parts.append(band)
    # grip handle/latch on side
    latch = box_part((0.024, 0, 0.0), (0.012, 0.018, 0.058), ARMOR, bevel=0.003, segments=1)
    parts.append(latch)
    grip = box_part((0.031, 0, 0.0), (0.006, 0.012, 0.036), ACCENT)
    parts.append(grip)
    return parts

def build_beacon():
    """Small deployable beacon/drone prop in local space, base at z=0, approx 0.10m tall."""
    parts = []
    # central body
    body = box_part((0, 0, 0.052), (0.055, 0.040, 0.062), ARMOR, bevel=0.010, segments=2)
    parts.append(body)
    top = box_part((0, 0.002, 0.088), (0.035, 0.028, 0.014), CYBER, bevel=0.004, segments=1)
    parts.append(top)
    lens = cylinder_part((0, -0.021, 0.060), (0, -0.026, 0.060), 0.013, 0.011, 16, ACCENT, cap=True)
    parts.append(lens)
    # three deployed stabilizer legs/prongs
    for k in range(3):
        a = 2 * math.pi * k / 3 + math.pi / 2
        p0 = Vector((math.cos(a) * 0.022, math.sin(a) * 0.022, 0.032))
        p1 = Vector((math.cos(a) * 0.058, math.sin(a) * 0.058, 0.006))
        leg = cylinder_part(p0, p1, 0.007, 0.0045, 8, CYBER, cap=True, rv_scale=0.75)
        parts.append(leg)
        foot = box_part((p1.x, p1.y, 0.006), (0.018, 0.018, 0.010), ARMOR, bevel=0.003, segments=1)
        parts.append(foot)
    # antenna
    ant = cylinder_part((0.015, 0.010, 0.094), (0.022, 0.016, 0.128), 0.0022, 0.0012, 6, CYBER, cap=True)
    parts.append(ant)
    tip = uv_sphere((0.022, 0.016, 0.129), 0.0042, 8, 6, ACCENT)
    parts.append(tip)
    # accent ring around body
    ring = box_part((0, 0, 0.052), (0.059, 0.044, 0.008), ACCENT)
    parts.append(ring)
    return parts

# ----------------------------------------------------------------------------
# Materials
# ----------------------------------------------------------------------------
def make_material(name, base_prefix, texdir, emission_color=None, emission_strength=0.0, metal_override=None, base_tint=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes; links = nt.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new('ShaderNodeOutputMaterial'); out.location = (520, 0)
    bsdf = nodes.new('ShaderNodeBsdfPrincipled'); bsdf.location = (180, 0)
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    def load_img(suffix, colorspace='sRGB'):
        fn = os.path.join(texdir, f'T_{base_prefix}_{suffix}.png')
        if not os.path.exists(fn):
            return None
        img = bpy.data.images.load(fn, check_existing=True)
        img.colorspace_settings.name = colorspace
        try:
            img.pack()
        except Exception:
            pass
        return img

    base = load_img('BaseColor', 'sRGB')
    if base:
        tex = nodes.new('ShaderNodeTexImage'); tex.image = base; tex.location = (-520, 240); tex.label = 'BaseColor'
        if base_tint:
            mix = nodes.new('ShaderNodeMixRGB'); mix.blend_type = 'MULTIPLY'; mix.inputs[0].default_value = 1.0
            mix.inputs[2].default_value = (*base_tint, 1.0); mix.location = (-260, 240)
            links.new(tex.outputs['Color'], mix.inputs[1]); links.new(mix.outputs['Color'], bsdf.inputs['Base Color'])
        else:
            links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    orm = load_img('ORM', 'Non-Color')
    if orm:
        tex = nodes.new('ShaderNodeTexImage'); tex.image = orm; tex.location = (-520, -40); tex.label = 'ORM'
        sep = nodes.new('ShaderNodeSeparateColor'); sep.location = (-260, -40)
        links.new(tex.outputs['Color'], sep.inputs['Color'])
        links.new(sep.outputs['Green'], bsdf.inputs['Roughness'])
        if metal_override is None:
            links.new(sep.outputs['Blue'], bsdf.inputs['Metallic'])
    if metal_override is not None:
        bsdf.inputs['Metallic'].default_value = metal_override
    nrm = load_img('Normal', 'Non-Color')
    if nrm:
        tex = nodes.new('ShaderNodeTexImage'); tex.image = nrm; tex.location = (-520, -320); tex.label = 'Normal'
        nm = nodes.new('ShaderNodeNormalMap'); nm.location = (-260, -320); nm.inputs['Strength'].default_value = 1.0
        links.new(tex.outputs['Color'], nm.inputs['Color'])
        links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    emis = load_img('Emissive', 'sRGB')
    if emission_color is not None:
        bsdf.inputs['Emission Color'].default_value = (*emission_color, 1.0)
        bsdf.inputs['Emission Strength'].default_value = emission_strength
        if base_tint is not None:
            bsdf.inputs['Base Color'].default_value = (*base_tint, 1.0)
    else:
        bsdf.inputs['Emission Strength'].default_value = 0.0
    # viewport settings
    if base_tint:
        mat.diffuse_color = (*base_tint, 1.0)
    else:
        mat.diffuse_color = (0.5, 0.5, 0.5, 1.0)
    mat.use_backface_culling = False
    return mat

def create_materials(texdir):
    mats = {}
    mats['M_Skin'] = make_material('M_Skin', 'Skin', texdir)
    mats['M_Suit'] = make_material('M_Suit', 'Suit', texdir)
    mats['M_Armor'] = make_material('M_Armor', 'Armor', texdir)
    mats['M_CyberMetal'] = make_material('M_CyberMetal', 'CyberMetal', texdir)
    mats['M_Hair'] = make_material('M_Hair', 'Hair', texdir)
    mats['M_EyeTeeth'] = make_material('M_EyeTeeth', 'EyeTeeth', texdir)
    mats['M_Mouth'] = make_material('M_Mouth', 'Mouth', texdir)
    # Accent variants share the same texture set and differ by team parameter (color + emission)
    mats['M_Accent_Cyan'] = make_material('M_Accent_Cyan', 'Accent', texdir,
                                          emission_color=(0.02, 0.78, 1.0), emission_strength=2.2,
                                          base_tint=(0.02, 0.55, 0.80))
    mats['M_Accent_Amber'] = make_material('M_Accent_Amber', 'Accent', texdir,
                                           emission_color=(1.0, 0.32, 0.02), emission_strength=2.2,
                                           base_tint=(0.85, 0.30, 0.03))
    mats['M_Accent_Amber'].use_fake_user = True
    return mats

# ----------------------------------------------------------------------------
# Shape keys
# ----------------------------------------------------------------------------
def smoothstep(a, b, x):
    if a == b:
        return 0.0 if x < a else 1.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)

def gauss(x, s):
    return math.exp(-(x * x) / (s * s))

BASE_SHAPE_KEYS = [
    'blink_L', 'blink_R', 'squint_L', 'squint_R',
    'brow_raise_L', 'brow_raise_R', 'brow_lower_L', 'brow_lower_R',
    'cheek_raise_L', 'cheek_raise_R',
    'mouth_smile_L', 'mouth_smile_R', 'mouth_frown_L', 'mouth_frown_R',
    'mouth_wide', 'mouth_pucker', 'mouth_funnel', 'mouth_close',
    'lip_upper_raise', 'lip_lower_raise', 'tongue_raise', 'tongue_out', 'jaw_open',
]
VISEME_KEYS = [
    'viseme_SIL', 'viseme_AA', 'viseme_AE', 'viseme_EE', 'viseme_IH', 'viseme_OH',
    'viseme_OO', 'viseme_UH', 'viseme_PP', 'viseme_MM', 'viseme_FF', 'viseme_TH',
    'viseme_SS', 'viseme_CH', 'viseme_RR', 'viseme_LL', 'viseme_NN',
]
ALL_SHAPE_KEYS = BASE_SHAPE_KEYS + VISEME_KEYS

VISEME_PARAMS = {
    'viseme_SIL': dict(),
    'viseme_AA': dict(jaw=1.0, wide=0.32),
    'viseme_AE': dict(jaw=0.72, wide=0.50, smile=0.15),
    'viseme_EE': dict(jaw=0.42, wide=0.82, smile=0.22),
    'viseme_IH': dict(jaw=0.34, wide=0.52, smile=0.10),
    'viseme_OH': dict(jaw=0.72, pucker=0.32, funnel=0.35, wide=0.05),
    'viseme_OO': dict(jaw=0.42, pucker=0.78, funnel=0.60),
    'viseme_UH': dict(jaw=0.38, pucker=0.48, funnel=0.28, wide=0.05),
    'viseme_PP': dict(close=1.0, pucker=0.18),
    'viseme_MM': dict(close=0.85, pucker=0.12),
    'viseme_FF': dict(jaw=0.10, lower_raise=1.0, close=0.35, wide=0.15),
    'viseme_TH': dict(jaw=0.18, wide=0.15, tongue_out=0.85, tongue_raise=0.25),
    'viseme_SS': dict(jaw=0.10, wide=0.68, smile=0.10),
    'viseme_CH': dict(jaw=0.20, wide=0.20, pucker=0.35, funnel=0.18),
    'viseme_RR': dict(jaw=0.30, pucker=0.52, wide=0.08),
    'viseme_LL': dict(jaw=0.42, wide=0.22, tongue_raise=0.85, tongue_out=0.15),
    'viseme_NN': dict(jaw=0.18, wide=0.24, close=0.10, tongue_raise=0.35),
}


def compute_face_displacements(co, tags, params):
    """Compute displacement (dx,dy,dz) for one vertex given shape parameter dict."""
    x, y, z = co
    if z < 1.54 or z > 1.80 or abs(x) > 0.13:
        return (0.0, 0.0, 0.0)
    dx = dy = dz = 0.0
    # --- eyes / lids ---
    for side, s in (('L', 1.0), ('R', -1.0)):
        ex, ey, ez = s * 0.031, -0.0705, 1.686
        is_up = f'lid_up_{side}' in tags
        is_lo = f'lid_lo_{side}' in tags
        blink = params.get(f'blink_{side}', 0.0)
        squint = params.get(f'squint_{side}', 0.0)
        if is_up or is_lo:
            # rotation around X through eye center
            ang = 0.0
            if is_up:
                ang += blink * 1.05 + squint * 0.22
            if is_lo:
                ang += (-blink * 0.78 - squint * 0.34)
            if abs(ang) > 1e-6:
                ry = y - ey; rz = z - ez
                ca, sa = math.cos(ang), math.sin(ang)
                ny = ry * ca - rz * sa
                nz = ry * sa + rz * ca
                dy += ny - ry
                dz += nz - rz
        # brow raise/lower
        brow = params.get(f'brow_raise_{side}', 0.0) - params.get(f'brow_lower_{side}', 0.0)
        if abs(brow) > 1e-6:
            if f'brow_{side}' in tags:
                m = 1.0
            elif f'brow_skin_{side}' in tags:
                m = 0.75
            else:
                m = 0.0
            if m > 0:
                dz += 0.0065 * brow * m
                dy += -0.0012 * abs(brow) * m
        # cheek raise
        ch = params.get(f'cheek_raise_{side}', 0.0)
        if abs(ch) > 1e-6:
            m = 0.0
            if f'cheek_{side}' in tags:
                m = 1.0
            elif f'lid_lo_{side}' in tags:
                m = 0.45
            elif f'lid_up_{side}' in tags:
                m = 0.15
            if m > 0:
                dz += 0.0045 * ch * m
                dy += -0.0015 * ch * m
                dx -= s * 0.0012 * ch * m
    # --- mouth / jaw ---
    jaw = params.get('jaw', 0.0)
    wide = params.get('wide', 0.0)
    pucker = params.get('pucker', 0.0)
    funnel = params.get('funnel', 0.0)
    close = params.get('close', 0.0)
    lup = params.get('upper_raise', 0.0)
    llo = params.get('lower_raise', 0.0)
    t_raise = params.get('tongue_raise', 0.0)
    t_out = params.get('tongue_out', 0.0)
    smileL = params.get('smile_L', 0.0) + params.get('smile', 0.0)
    smileR = params.get('smile_R', 0.0) + params.get('smile', 0.0)
    frownL = params.get('frown_L', 0.0)
    frownR = params.get('frown_R', 0.0)

    is_mouth = any(t in tags for t in ('lip_upper', 'lip_lower', 'mouth_cavity', 'teeth_upper', 'teeth_lower', 'tongue', 'face_mouth'))
    if is_mouth or ('jaw_region' in tags and y < 0.02) or (abs(x) < 0.055 and 1.58 < z < 1.65 and y < -0.025):
        # facial mask around mouth for skin
        mouth_r = math.sqrt((x / 0.045) ** 2 + ((z - 1.608) / 0.040) ** 2)
        skin_m = max(0.0, 1.0 - smoothstep(0.75, 1.45, mouth_r)) if not is_mouth else 1.0
        is_upper = 'lip_upper' in tags or 'teeth_upper' in tags
        is_lower = 'lip_lower' in tags or 'teeth_lower' in tags or 'tongue' in tags
        is_tongue = 'tongue' in tags
        # jaw open rotation about pivot (0, -0.012, 1.632)
        if jaw != 0.0:
            if is_lower or (('jaw_region' in tags) and (not is_upper)):
                if is_lower:
                    m = 1.0
                else:
                    m = smoothstep(1.632, 1.600, z) * min(1.0, max(0.0, (0.03 - y) / 0.04))
                ang = 0.24 * jaw * m
                py, pz = y + 0.012, z - 1.632
                ca, sa = math.cos(ang), math.sin(ang)
                ny = py * ca - pz * sa
                nz = py * sa + pz * ca
                dy += ny - py
                dz += nz - pz
                if 'lip_lower' in tags:
                    dz -= 0.0035 * jaw
                if ('teeth_upper' in tags or 'lip_upper' in tags):
                    dz += 0.0015 * jaw
        # width / pucker / funnel changes around mouth center
        if abs(wide) + abs(pucker) + abs(funnel) > 1e-6:
            if is_mouth or (abs(x) < 0.055 and 1.58 < z < 1.65 and y < -0.025):
                m = 1.0 if is_mouth else 0.55 * skin_m
                # scale x about 0
                sx = 1.0 + 0.16 * wide - 0.15 * pucker - 0.08 * funnel
                dx += x * (sx - 1.0) * m
                # push lips forward
                fy = -0.0075 * pucker - 0.0055 * funnel + 0.0025 * wide
                dy += fy * m * max(0.0, min(1.0, (-y + 0.01) / 0.05))
                # funnel/pucker vertical compression or rounding
                dz += (z - 1.608) * (-0.08 * pucker - 0.04 * funnel) * m
        if close > 0.0:
            if is_mouth or (abs(x) < 0.045 and 1.59 < z < 1.63 and y < -0.03):
                m = 1.0 if is_mouth else 0.6 * skin_m
                # move upper/lower lips toward z=1.612
                if is_upper:
                    dz += (1.6106 - z) * 0.75 * close * m
                    dy += -0.001 * close * m
                elif is_lower:
                    dz += (1.6106 - z) * 0.70 * close * m
                    dy += -0.0005 * close * m
                else:
                    dz += (1.6106 - z) * 0.18 * close * m
        if lup != 0.0:
            if is_upper or (is_mouth is False and abs(x) < 0.04 and 1.612 < z < 1.635 and y < -0.03):
                m = 1.0 if is_upper else 0.45
                dz += 0.0050 * lup * m
                dy += -0.0015 * lup * m
        if llo != 0.0:
            if is_lower or (is_mouth is False and abs(x) < 0.04 and 1.585 < z < 1.612 and y < -0.03):
                m = 1.0 if is_lower else 0.45
                dz += 0.0060 * llo * m
                dy += -0.0020 * llo * m
        # smile/frown corners
        for s, sm, fr in ((1.0, smileL, smileR), (-1.0, smileL, frownL)) if False else ((1.0, smileL, frownL), (-1.0, smileR, frownR)):
            if abs(sm) + abs(fr) > 1e-6:
                # corner weight: strongest near x = s*0.027, z~1.612
                corner = math.exp(-(((x - s * 0.028) / 0.022) ** 2 + ((z - 1.612) / 0.024) ** 2))
                m = corner if not is_mouth else max(corner, 0.4 * max(0.0, 1.0 - abs(x) / 0.03))
                if m > 1e-4:
                    dz += 0.0085 * (sm - fr) * m
                    dx += s * (0.0040 * sm - 0.0015 * fr) * m
                    dy += -0.0015 * sm * m
        if t_raise != 0.0 or t_out != 0.0:
            if is_tongue:
                dz += 0.0065 * t_raise
                dy += -0.016 * t_out - 0.002 * t_raise
                dz += -0.003 * t_out
            elif is_lower and t_raise > 0:
                dz += 0.001 * t_raise
    return (dx, dy, dz)


def eval_shape(coords, tags_per_vert, params):
    out = []
    for co, tags in zip(coords, tags_per_vert):
        d = compute_face_displacements(co, tags, params)
        out.append((co.x + d[0], co.y + d[1], co.z + d[2]))
    return out


def read_region_tags(obj):
    """Return list of tag sets per vertex from R_* vertex groups."""
    tag_idx = {}
    for vg in obj.vertex_groups:
        if vg.name.startswith('R_'):
            tag_idx[vg.index] = vg.name[2:]
    tags = [set() for _ in obj.data.vertices]
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group in tag_idx and g.weight > 0.12:
                tags[v.index].add(tag_idx[g.group])
    return tags


def add_shape_keys(obj):
    coords = [v.co.copy() for v in obj.data.vertices]
    tags = read_region_tags(obj)
    if not obj.data.shape_keys:
        obj.shape_key_add(name='Basis')
    # all shape keys stored relative to Basis
    for name in ALL_SHAPE_KEYS:
        if name in BASE_SHAPE_KEYS:
            params = {}
            if name.startswith('blink_'):
                params[name] = 1.0
            elif name.startswith('squint_'):
                params[name] = 1.0
            elif name.startswith('brow_raise_'):
                params[name] = 1.0
            elif name.startswith('brow_lower_'):
                params[name] = 1.0
            elif name.startswith('cheek_raise_'):
                params[name] = 1.0
            elif name.startswith('mouth_smile_'):
                params['smile'] = 1.0
            elif name.startswith('mouth_frown_'):
                params['frown'] = 0.0  # handled below per-side
            elif name == 'mouth_wide':
                params['wide'] = 1.0
            elif name == 'mouth_pucker':
                params['pucker'] = 1.0
            elif name == 'mouth_funnel':
                params['funnel'] = 1.0
            elif name == 'mouth_close':
                params['close'] = 1.0
            elif name == 'lip_upper_raise':
                params['upper_raise'] = 1.0
            elif name == 'lip_lower_raise':
                params['lower_raise'] = 1.0
            elif name == 'tongue_raise':
                params['tongue_raise'] = 1.0
            elif name == 'tongue_out':
                params['tongue_out'] = 1.0
            elif name == 'jaw_open':
                params['jaw'] = 1.0
            # side-specific corrections
            if name == 'mouth_smile_L':
                params = {'smile_L': 1.0}
            elif name == 'mouth_smile_R':
                params = {'smile_R': 1.0}
            elif name == 'mouth_frown_L':
                params = {'frown_L': 1.0}
            elif name == 'mouth_frown_R':
                params = {'frown_R': 1.0}
        else:
            params = VISEME_PARAMS[name]
        sk = obj.shape_key_add(name=name)
        sk.value = 0.0
        new_coords = eval_shape(coords, tags, params)
        # bulk write
        flat = []
        for c in new_coords:
            flat.extend((c[0], c[1], c[2]))
        sk.data.foreach_set('co', flat)

# ----------------------------------------------------------------------------
# Mesh object creation, UV, weights, LODs
# ----------------------------------------------------------------------------
def make_mesh_object(name, parts, mats, collection):
    verts, faces, mats_idx, weights, tags, face_uvs = combine_parts(parts)
    me = bpy.data.meshes.new(name + '_mesh')
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    # material slots
    for mname in MAT_NAMES:
        me.materials.append(mats[mname])
    me.polygons.foreach_set('material_index', mats_idx)
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    # UV layer & smart projection
    uv = me.uv_layers.new(name='UVMap')
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.0025, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    obj.select_set(False)
    # restore custom mouth atlas UVs
    if face_uvs:
        uvl = me.uv_layers.active.data
        for fi, fuvs in face_uvs.items():
            poly = me.polygons[fi]
            ls = poly.loop_start
            for k, uvco in enumerate(fuvs):
                if k < poly.loop_total:
                    uvl[ls + k].uv = uvco
    # vertex groups for skin weights (batched by quantized weight)
    bone_bins = {}
    for vi, w in enumerate(weights):
        for b, val in normalize_weights(w, 8).items():
            q = max(0.01, round(val * 100) / 100.0)
            bone_bins.setdefault(b, {}).setdefault(q, []).append(vi)
    for b, bins in bone_bins.items():
        vg = obj.vertex_groups.new(name=b)
        for q, idxs in bins.items():
            vg.add(idxs, q, 'REPLACE')
    # region tag groups
    tag_bins = {}
    for vi, tset in enumerate(tags):
        for t in tset:
            tag_bins.setdefault(t, []).append(vi)
    for t, idxs in tag_bins.items():
        vg = obj.vertex_groups.new(name='R_' + t)
        vg.add(idxs, 1.0, 'REPLACE')
    # store stats
    obj['tri_count_raw'] = sum(max(0, len(f) - 2) for f in faces)
    return obj, len(verts), len(faces)

def assign_armature(obj, rig):
    mod = obj.modifiers.new('Armature', 'ARMATURE')
    mod.object = rig
    mod.use_vertex_groups = True
    # corrective smooth for volume preservation in extreme poses (Blender-side)
    # (not exported to UE; weights carry deformation real-time)
    return mod

def make_lod(src, name, ratio, collection, rig):
    obj = src.copy()
    obj.data = src.data.copy()
    obj.name = name
    obj.data.name = name + '_mesh'
    collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    dec = obj.modifiers.new('LOD_Decimate', 'DECIMATE')
    dec.decimate_type = 'COLLAPSE'
    dec.ratio = ratio
    dec.use_collapse_triangulate = True
    # apply decimate first (before armature modifier? modifiers order: copy has Armature; add decimate after; apply first modifier)
    bpy.ops.object.modifier_move_up(modifier=dec.name)
    bpy.ops.object.modifier_apply(modifier=dec.name)
    obj.select_set(False)
    obj['tri_count_raw'] = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
    return obj

# ----------------------------------------------------------------------------
# Armature build + controls
# ----------------------------------------------------------------------------
def build_armature(collection):
    arm = bpy.data.armatures.new('Operative_Rig_Armature')
    rig = bpy.data.objects.new('Operative_Rig', arm)
    collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones
    for name, d in SPEC.items():
        b = eb.new(name)
        b.head = d['head']; b.tail = d['tail']
        b.use_deform = d['deform']
        b.roll = d.get('roll', 0.0)
    for name, d in SPEC.items():
        if d['parent']:
            eb[name].parent = eb[d['parent']]
            eb[name].use_connect = d['connect']
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.select_set(False)
    rig.show_in_front = True
    arm.display_type = 'OCTAHEDRAL'
    # rotation mode quaternion for all pose bones
    for pb in rig.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    # custom properties
    props = {
        'ik_arm_L': (0.0, 0.0, 1.0), 'ik_arm_R': (0.0, 0.0, 1.0),
        'ik_leg_L': (0.0, 0.0, 1.0), 'ik_leg_R': (0.0, 0.0, 1.0),
        'global_scale': (1.0, 0.1, 10.0),
        'lookat_weight': (0.0, 0.0, 1.0),
        'eye_lookat': (0.0, 0.0, 1.0),
        'secondary_strength': (1.0, 0.0, 2.0),
        'twist_correction': (0.0, 0.0, 1.0),
        'finger_curl_L': (0.0, 0.0, 1.0), 'finger_curl_R': (0.0, 0.0, 1.0),
        'finger_spread_L': (0.0, 0.0, 1.0), 'finger_spread_R': (0.0, 0.0, 1.0),
        'hair_secondary_bake': (0.0, 0.0, 1.0),
    }
    for k, (val, mn, mx) in props.items():
        rig[k] = val
        try:
            rig.id_properties_ui(k).update(min=mn, max=mx, soft_min=mn, soft_max=mx, description=k)
        except Exception:
            pass
    # IK constraints on deform bones (driven by custom properties, default 0 = FK / baked playback)
    def add_driver(constraint_prop, prop_name, obj=rig):
        fc = constraint_prop.driver_add('influence')
        drv = fc.driver
        drv.type = 'AVERAGE'
        var = drv.variables.new()
        var.name = 'v'
        var.type = 'SINGLE_PROP'
        var.targets[0].id = obj
        var.targets[0].data_path = f'["{prop_name}"]'
        drv.expression = 'v'

    for side in ('L', 'R'):
        pb = rig.pose.bones[f'lowerarm.{side}']
        con = pb.constraints.new('IK')
        con.name = f'IK_arm_{side}'
        con.target = rig; con.subtarget = f'ik_hand.{side}'
        con.pole_target = rig; con.pole_subtarget = f'pole_elbow.{side}'
        con.pole_angle = math.radians(-90)
        con.chain_count = 2
        con.use_stretch = False
        add_driver(con, f'ik_arm_{side}')
        hb = rig.pose.bones[f'hand.{side}']
        con2 = hb.constraints.new('COPY_ROTATION')
        con2.name = f'IK_handrot_{side}'
        con2.target = rig; con2.subtarget = f'ik_hand.{side}'
        con2.owner_space = 'WORLD'; con2.target_space = 'WORLD'; con2.mix_mode = 'REPLACE'
        add_driver(con2, f'ik_arm_{side}')
        # legs
        cb = rig.pose.bones[f'calf.{side}']
        con3 = cb.constraints.new('IK')
        con3.name = f'IK_leg_{side}'
        con3.target = rig; con3.subtarget = f'ik_foot.{side}'
        con3.pole_target = rig; con3.pole_subtarget = f'pole_knee.{side}'
        con3.pole_angle = math.radians(-90)
        con3.chain_count = 2
        con3.use_stretch = False
        add_driver(con3, f'ik_leg_{side}')
        fb = rig.pose.bones[f'foot.{side}']
        con4 = fb.constraints.new('COPY_ROTATION')
        con4.name = f'IK_footrot_{side}'
        con4.target = rig; con4.subtarget = f'foot_roll.{side}'
        con4.owner_space = 'WORLD'; con4.target_space = 'WORLD'; con4.mix_mode = 'REPLACE'
        add_driver(con4, f'ik_leg_{side}')
        # eyes lookat via Damped Track
        ebp = rig.pose.bones[f'eye.{side}']
        con5 = ebp.constraints.new('DAMPED_TRACK')
        con5.name = f'EyeLookAt_{side}'
        con5.target = rig; con5.subtarget = 'lookat_target'
        con5.track_axis = 'TRACK_Y'
        add_driver(con5, 'eye_lookat')
    # global scale driver on root bone scale
    root_pb = rig.pose.bones['root']
    for idx in range(3):
        fc = root_pb.driver_add('scale', idx)
        drv = fc.driver
        drv.type = 'AVERAGE'
        var = drv.variables.new(); var.name = 'v'; var.type = 'SINGLE_PROP'
        var.targets[0].id = rig; var.targets[0].data_path = '["global_scale"]'
        drv.expression = 'v'
    return rig

# ----------------------------------------------------------------------------
# Main build
# ----------------------------------------------------------------------------
def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    out_blend = argv[0] if len(argv) > 0 else os.path.join(HERE, '..', 'Operative.blend')
    texdir = argv[1] if len(argv) > 1 else os.path.join(HERE, '..', 'textures')
    out_blend = os.path.abspath(out_blend); texdir = os.path.abspath(texdir)
    t0 = time.time()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.render.fps = 30
    scene.frame_start = 1; scene.frame_end = 120

    col_char = bpy.data.collections.new('CHARACTER')
    scene.collection.children.link(col_char)
    col_lod = bpy.data.collections.new('LODS')
    scene.collection.children.link(col_lod)
    col_props = bpy.data.collections.new('PROPS')
    scene.collection.children.link(col_props)

    print('[build] constructing parts...')
    parts = []
    build_torso(parts)
    build_neck(parts)
    build_legs(parts)
    build_feet(parts)
    build_arms(parts)
    build_hands(parts)
    build_head(parts)
    build_armor(parts)
    print('[build] parts:', len(parts), 'source tris ~', sum(max(0, len(f) - 2) for p in parts for f in p.faces))

    mats = create_materials(texdir)
    rig = build_armature(col_char)
    print('[build] armature bones:', len(rig.data.bones))

    # LOD0 main mesh
    lod0, nv0, nf0 = make_mesh_object('Operative_LOD0', parts, mats, col_char)
    apply_face_uvs_done = True
    print('[build] LOD0 verts', nv0, 'faces', nf0, 'tris', lod0['tri_count_raw'], 't=%.1fs' % (time.time() - t0))
    # LOD1/LOD2: decimate copies before shape keys exist, then regenerate facial shapes
    lod1 = make_lod(lod0, 'Operative_LOD1', 0.52, col_lod, rig)
    lod2 = make_lod(lod0, 'Operative_LOD2', 0.27, col_lod, rig)
    add_shape_keys(lod0)
    print('[build] LOD0 shape keys', len(lod0.data.shape_keys.key_blocks), 't=%.1fs' % (time.time() - t0))
    add_shape_keys(lod1)
    add_shape_keys(lod2)
    print('[build] LOD tris:', lod0['tri_count_raw'], lod1['tri_count_raw'], lod2['tri_count_raw'],
          't=%.1fs' % (time.time() - t0))

    # parent/skin all LODs
    for lo in (lod0, lod1, lod2):
        assign_armature(lo, rig)
        lo.parent = rig
        lo.matrix_parent_inverse = Matrix.Identity(4)
        lo.location = (0, 0, 0)
        lo.rotation_euler = (0, 0, 0)
        lo.scale = (1, 1, 1)

    # correctives modifier on LOD0 (Blender-side only; evaluator-friendly)
    cs = lod0.modifiers.new('CorrectiveSmooth', 'CORRECTIVE_SMOOTH')
    cs.factor = 0.45; cs.iterations = 4; cs.smooth_type = 'LENGTH_WEIGHTED'
    cs.rest_source = 'ORCO'

    # hide LOD1/LOD2 in viewport/render
    for lo in (lod1, lod2):
        lo.hide_render = True
        lo.hide_set(True)

    # separate props
    def build_prop_object(name, prop_parts, bone_name, local_center_world, align_quat):
        pverts, pfaces, pmats, pw, ptag, pfuv = combine_parts(prop_parts)
        me = bpy.data.meshes.new(name + '_mesh')
        me.from_pydata([tuple(v) for v in pverts], [], pfaces)
        me.update()
        ob = bpy.data.objects.new(name, me)
        col_props.objects.link(ob)
        for mname in MAT_NAMES:
            me.materials.append(mats[mname])
        me.polygons.foreach_set('material_index', pmats)
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        # simple box UV
        uv = me.uv_layers.new(name='UVMap')
        for poly in me.polygons:
            for li in poly.loop_indices:
                v = me.vertices[me.loops[li].vertex_index].co
                uv.data[li].uv = (0.5 + 0.5 * v.x / 0.06, 0.5 + 0.5 * v.z / 0.08)
        # place in world at local_center_world with align_quat
        M = Matrix.Translation(local_center_world) @ align_quat.to_matrix().to_4x4()
        ob.matrix_world = M
        # parent to bone preserving rest world transform
        bone_mat = rig.matrix_world @ rig.data.bones[bone_name].matrix_local
        ob.parent = rig
        ob.parent_type = 'BONE'
        ob.parent_bone = bone_name
        ob.matrix_parent_inverse = bone_mat.inverted()
        ob.matrix_world = M
        return ob

    # Power cell aligned along prop_cell bone axis
    bcell_h, bcell_t = S('prop_cell')
    cell_center = (bcell_h + bcell_t) * 0.5
    cell_axis = (bcell_t - bcell_h).normalized()
    cell_quat = Vector((0, 0, 1)).rotation_difference(cell_axis)
    cell_parts = build_power_cell()
    # put grip/latch outward (+X) in local space; rotate accordingly
    power_cell = build_prop_object('PowerCell', cell_parts, 'prop_cell', cell_center, cell_quat)
    # Beacon at hip on prop_beacon bone: model local base at z=0; center_origin at base; offset upward rest
    beacon_h, beacon_t = S('prop_beacon')
    beacon_center = (beacon_h + beacon_t) * 0.5
    # Prop origin at base center (z=0 local); place so base sits on hip rest at z=0.975, y=0.092, x=0.145
    beacon_origin_world = Vector((0.185, 0.095, 0.972))
    beacon_quat = Quaternion((1, 0, 0, 0))
    beacon = build_prop_object('Beacon', build_beacon(), 'prop_beacon', beacon_origin_world, beacon_quat)

    # store custom metadata
    rig['asset_name'] = 'MORPHRIG Operative VEX-7'
    rig['source_units'] = 'meters'
    rig['forward_axis'] = '-Y'
    rig['up_axis'] = '+Z'
    rig['height_m'] = 1.80
    lod0['lod'] = 0; lod1['lod'] = 1; lod2['lod'] = 2

    # add text datablock for rig controls if present
    rig_script_path = os.path.join(HERE, 'rig_controls.py')
    if os.path.exists(rig_script_path):
        txt = bpy.data.texts.new('rig_controls.py')
        with open(rig_script_path, 'r') as f:
            txt.write(f.read())
        txt.use_fake_user = True
    qs = bpy.data.texts.new('RIG_QUICKSTART.txt')
    qs.write('MORPHRIG Operative rig quick start\n'
             '1. Scripting workspace -> select text rig_controls.py -> Run Script (Alt+P).\n'
             '2. 3D Viewport -> N panel -> MORPHRIG tab: Reset, IK/FK (pose matched), foot roll, fingers, twist, look-at, secondary bake, FK action bake.\n'
             '3. All 96 actions live in Action Editor (fake user). Actions key deform bones only at 30 FPS; controls are for authoring new/edited poses.\n'
             '4. After editing, use Bake Constrained Pose to FK Action (or save keys directly) then re-export with tools/export_and_bake.py.\n')
    qs.use_fake_user = True

    # set active object
    bpy.context.view_layer.objects.active = rig
    # save
    os.makedirs(os.path.dirname(out_blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_blend, compress=True)
    # write build stats
    stats = {
        'blender': bpy.app.version_string,
        'height_m': 1.80,
        'lods': {
            'LOD0': {'object': lod0.name, 'verts': len(lod0.data.vertices), 'tris': lod0['tri_count_raw']},
            'LOD1': {'object': lod1.name, 'verts': len(lod1.data.vertices), 'tris': lod1['tri_count_raw']},
            'LOD2': {'object': lod2.name, 'verts': len(lod2.data.vertices), 'tris': lod2['tri_count_raw']},
        },
        'material_slots': [m.name for m in lod0.data.materials],
        'shape_keys': [kb.name for kb in lod0.data.shape_keys.key_blocks],
        'bones_total': len(rig.data.bones),
        'bones_deform': sum(1 for b in rig.data.bones if b.use_deform),
        'bone_names_deform': [b.name for b in rig.data.bones if b.use_deform],
        'build_seconds': round(time.time() - t0, 1),
    }
    stats_path = os.path.join(os.path.dirname(out_blend), '..', 'docs', 'build_stats.json')
    os.makedirs(os.path.dirname(stats_path), exist_ok=True)
    with open(stats_path, 'w') as f:
        json.dump(stats, f, indent=2)
    print('[build] DONE in %.1fs -> %s' % (time.time() - t0, out_blend))


if __name__ == '__main__':
    main()
