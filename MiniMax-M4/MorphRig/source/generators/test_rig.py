"""Compare the Blender control rig evaluation with the analytic solver.

blender -b --factory-startup -P test_rig.py
"""
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import clips_common as C  # noqa: E402
import pose as PS  # noqa: E402
import rig  # noqa: E402

t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
ob = rig.build_rig()
print("RIG bones", len(ob.data.bones), "build s", round(time.time() - t0, 2))

bent = C.combat()
cal = rig.calibrate_poles(ob, [bent])
print("POLE", {k: (round(a, 1), round(e, 5)) for k, (a, e) in cal.items()})

mixed = PS.Pose().set(
    pelvis=(0.02, -0.03, -0.09), pelvis_rot=(6, 18, -3), spine=(14, -30, 6), neck=(-5, 10, 0), head=(-4, 14, 3),
    clav_l=(12, 8), clav_r=(-4, 10),
    arm_l=dict(hand=(0.18, -0.42, 1.32), rot=(-60, 20, 0), pole=(0.6, 0.4, -0.7)),
    arm_r=dict(hand=(-0.42, -0.20, 0.95), pole=(-0.8, 0.5, 0.2), wrist=(-20, 10, -40)),
    leg_l=dict(foot=(0.16, -0.24, 0.0), yaw=14, heel_lift=0.7, toe_bend=0.4, pole=(0.3, -1, 0)),
    leg_r=dict(foot=(-0.14, 0.22, 0.06), yaw=-30, pitch=25, toe_lift=0.3, pole=(-0.5, -1, 0)),
    fingers_l=dict(curl=0.9, thumb=0.8, spread=0.6, thumb_opp=0.7, index_02=0.3),
    fingers_r=dict(curl=0.2, thumb=0.1, spread=-0.5),
    face=dict(jaw_open=1.0, blink_l=1.0, blink_r=0.4, brow_up_l=1.0, lip_corner_l=0.8, lip_corner_r=-0.6,
              eye_l_yaw=0.8, eye_r_pitch=-0.7, tongue_up=1.0, lip_pucker=0.5),
    blade=1.0, cell="hand_l", beacon="world", beacon_pos=(0.4, -0.5, 0.0), beacon_yaw=30.0,
    hair=((10, 0, 0), (14, 0, 0), (18, 0, 0)), cable=((5, 0, 0), (8, 0, 0), (10, 0, 0)))

fk = PS.Pose().set(
    arm_l=dict(mode="fk", fk=((0.2, -0.6, -0.6), 75.0, -20.0), wrist=(10, 5, 30)),
    arm_r=dict(mode="fk", fk=((-0.5, 0.2, 0.7), 30.0, 10.0)),
    leg_l=dict(mode="fk", fk=((0.1, -0.5, -0.8), 60.0, 0.0), ankle=(10, 0, 0)),
    leg_r=dict(mode="fk", fk=((-0.1, 0.3, -0.9), 20.0, 0.0)),
    pelvis=(0, 0, -0.05))

rest_bad = []
for nm in rig.EXPORTED:
    r = np.array(ob.data.bones[nm].matrix_local)
    w = PS.W_rest(nm) if hasattr(PS, "W_rest") else None
    if w is not None:
        d = float(np.abs(r - w).max())
        if d > 1e-4:
            rest_bad.append((round(d, 4), nm))
print("REST mismatch", rest_bad[:12], "count", len(rest_bad))

tests = {"stand": C.stand(), "combat": bent, "mixed": PS.normalize_pose(mixed), "fk": fk}
worst_all = 0.0
for name, p in tests.items():
    sol = PS.solve(p)
    rig.apply_ctrl(ob, sol)
    bpy.context.view_layer.update()
    M = rig.evaluated_matrices(ob)
    rows = []
    for nm in rig.EXPORTED:
        pe = float(np.linalg.norm(M[nm][:3, 3] - sol.W[nm][:3, 3])) * 1000.0
        re = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(M[nm][:3, :3].T @ sol.W[nm][:3, :3]) - 1.0) / 2.0))))
        rows.append((pe + re * 0.5, nm, pe, re))
    rows.sort(reverse=True)
    worst_all = max(worst_all, rows[0][0])
    print("TEST", name, "worst:", ", ".join(f"{n} pos {pe:.2f}mm rot {re:.2f}deg" for _, n, pe, re in rows[:7]))
    if name in ("combat", "mixed"):
        by = {n: (pe, re) for _, n, pe, re in rows}
        print("   CHAIN", " ".join(f"{n}:{by[n][0]:.1f}/{by[n][1]:.2f}" for n in
              ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
               "lowerarm_twist_01_l", "lowerarm_twist_02_l")))
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        print("   TWIST mch euler", [round(math.degrees(v), 2) for v in ev.pose.bones["mch_hand_twist_l"].rotation_euler],
              "solver twist", round(PS.twist_angle(sol.D["lowerarm_l"].T @ sol.D["hand_l"]), 2))
    if name == "mixed":
        for nm in ("blade_02", "prop_cell", "prop_beacon", "ball_l", "foot_l"):
            print("   ", nm, np.round(M[nm][:3, 3], 3).tolist(), "solver", np.round(sol.P[nm], 3).tolist())
rig.reset_pose(ob)
print("DONE worst", round(worst_all, 5), "s", round(time.time() - t0, 1))
