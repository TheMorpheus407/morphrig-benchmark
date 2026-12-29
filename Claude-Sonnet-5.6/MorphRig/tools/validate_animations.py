"""Numeric checks on the baked actions of source/Operative.blend.

    blender -b source/Operative.blend -P tools/validate_animations.py -- [--json report.json] [clip ...]

Per clip: foot slip during contact frames (with nominal travel applied), lowest mesh point,
loop closure, largest per-frame joint rotation, and the pose seam between clips that must connect."""
import json
import math
import sys

import bpy
from mathutils import Vector, Matrix

# clip A (frame) must equal clip B (frame); -1 = last frame
CONNECTIONS = [
    ("jump_start", -1, "jump_air", 0), ("jump_air", 0, "jump_land", 0), ("fall", 0, "land_heavy", 0),
    ("blink_out", -1, "blink_in", 0),
    ("channel_start", -1, "channel_loop", 0), ("channel_loop", 0, "channel_end", 0),
    ("channel_loop", 0, "channel_interrupt", 0),
    ("charge_start", -1, "charge_hold", 0), ("charge_hold", 0, "charge_release", 0),
    ("charge_hold", 0, "charge_cancel", 0),
    ("uplink_start", -1, "uplink_loop", 0), ("uplink_loop", 0, "uplink_end", 0),
    ("uplink_loop", 0, "uplink_cancel", 0),
    ("stun_start", -1, "stun_loop", 0), ("stun_loop", 0, "stun_end", 0),
    ("knockup_start", -1, "knockup_air", 0),
    ("knockdown_front", -1, "prone_front", 0), ("prone_front", 0, "getup_front", 0),
    ("knockdown_back", -1, "prone_back", 0), ("prone_back", 0, "getup_back", 0),
    ("sleep_start", -1, "sleep_loop", 0), ("sleep_loop", 0, "sleep_end", 0),
    ("death_front", -1, "dead_front", 0), ("death_back", -1, "dead_back", 0),
]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out_json = None
    if "--json" in argv:
        i = argv.index("--json")
        out_json = argv[i + 1]
        del argv[i:i + 2]
    only = set(argv)
    table = json.loads(bpy.data.texts["morphrig_clips.json"].as_string())
    deform = bpy.data.objects["Operative_Deform"]
    mesh = bpy.data.objects["SK_Operative_LOD2"]
    for o in (deform, mesh):
        o.hide_set(False)
        o.hide_viewport = False
    for pb in deform.pose.bones:
        for c in pb.constraints:
            c.mute = True
    sc = bpy.context.scene
    rest = {b.name: b.matrix_local.copy() for b in deform.data.bones}
    # sole points carried by the foot and ball bones
    pts = {}
    for side in "lr":
        sx = 1 if side == "l" else -1
        foot, ball = rest["foot_" + side], rest["ball_" + side]
        pts[side] = [("foot_" + side, foot.inverted() @ Vector((sx * 0.100, 0.070, 0.0))),
                     ("foot_" + side, foot.inverted() @ Vector((sx * 0.103, -0.108, 0.0))),
                     ("ball_" + side, ball.inverted() @ Vector((sx * 0.104, -0.190, 0.0)))]

    def set_clip(name):
        act = bpy.data.actions["BAKE_" + name]
        if deform.animation_data is None:
            deform.animation_data_create()
        for pb in deform.pose.bones:
            pb.location = (0, 0, 0)
            pb.rotation_quaternion = (1, 0, 0, 0)
        deform.animation_data.action = act
        deform.animation_data.action_slot = act.slots[0]

    def sample(frame):
        sc.frame_set(frame)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = deform.evaluated_get(dg)
        return {pb.name: pb.matrix.copy() for pb in ev.pose.bones}

    report = {}
    first_last = {}
    for clip in table:
        cid = clip["id"]
        if only and cid not in only:
            continue
        set_clip(cid)
        n = clip["frames"]
        poses = [sample(f) for f in range(n + 1)]
        first_last[cid] = (poses[0], poses[n])
        travel = clip["nominal_travel"] or [[0, 0, 0]] * (n + 1)
        r = {}
        # ---- foot slip: during contacts some sole point must stay put in the world
        slips = []
        for side in "lr":
            for a, b in clip["contacts"][side]:
                for f in range(a, min(b, n)):
                    best = 1e9
                    for bone, local in pts[side]:
                        w = []
                        for g in (f, f + 1):
                            tx, ty, yaw = travel[g]
                            p = poses[g][bone] @ local
                            p = Matrix.Rotation(math.radians(yaw), 3, "Z") @ p + Vector((tx, ty, 0))
                            w.append(p)
                        if min(w[0].z, w[1].z) < 0.035:
                            best = min(best, (Vector((w[1].x - w[0].x, w[1].y - w[0].y))).length)
                    if best < 1e9:
                        slips.append((best * 1000, f, side))
        r["slip_max_mm"] = round(max(slips)[0], 2) if slips else 0.0
        r["slip_mean_mm"] = round(sum(s[0] for s in slips) / len(slips), 3) if slips else 0.0
        if slips:
            r["slip_at"] = [max(slips)[1], max(slips)[2]]
        # ---- floor penetration of the deformed mesh (airborne clips are lifted by the capsule)
        low = (0.0, 0)
        airborne = cid in ("jump_air", "fall", "knockup_air")
        for f in range(0, n + 1 if not airborne else 0, max(1, n // 24)):
            sc.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            ob = mesh.evaluated_get(dg)
            me = ob.to_mesh()
            z = min((ob.matrix_world @ v.co).z for v in me.vertices)
            ob.to_mesh_clear()
            if z < low[0]:
                low = (z, f)
        r["lowest_mm"] = round(low[0] * 1000, 1)
        r["lowest_frame"] = low[1]
        # ---- loop closure and pops
        if clip["form"] == "loop":
            err = 0.0
            for b in poses[0]:
                d = (poses[0][b].translation - poses[n][b].translation).length * 1000
                q = poses[0][b].to_quaternion().rotation_difference(poses[n][b].to_quaternion())
                err = max(err, d, math.degrees(min(q.angle, 2 * math.pi - q.angle)))
            r["loop_error"] = round(err, 3)
        pop = (0.0, "", 0)
        for f in range(n):
            for b in poses[0]:
                if b.startswith(("cell", "blade", "pony", "beacon", "thumb", "index", "middle", "ring", "pinky")):
                    continue
                q = poses[f][b].to_quaternion().rotation_difference(poses[f + 1][b].to_quaternion())
                a = math.degrees(min(q.angle, 2 * math.pi - q.angle))
                if a > pop[0]:
                    pop = (a, b, f)
        # wrist twist relative to the forearm (anatomical range check)
        tw = (0.0, 0, "")
        for f in range(n + 1):
            for side in "lr":
                lo, hd = "lowerarm_" + side, "hand_" + side
                rel = rest[lo].inverted() @ rest[hd]
                q = ((poses[f][lo] @ rel).inverted() @ poses[f][hd]).to_quaternion()
                if q.w < 0:
                    q.negate()
                a = abs(math.degrees(2 * math.atan2(q.y, q.w)))
                if a > tw[0]:
                    tw = (a, f, side)
        r["wrist_twist_deg"] = round(tw[0], 1)
        r["wrist_twist_at"] = [tw[1], tw[2]]
        r["max_step_deg"] = round(pop[0], 1)
        r["max_step_bone"] = pop[1]
        r["max_step_frame"] = pop[2]
        report[cid] = r
    seams = []
    for a, fa, b, fb in CONNECTIONS:
        if a not in first_last or b not in first_last:
            continue
        pa = first_last[a][0 if fa == 0 else 1]
        pb_ = first_last[b][0 if fb == 0 else 1]
        worst = (0.0, "")
        for bone in pa:
            if bone.startswith("pony"):
                continue
            d = (pa[bone].translation - pb_[bone].translation).length * 1000
            if d > worst[0]:
                worst = (d, bone)
        seams.append(dict(a=a, b=b, max_mm=round(worst[0], 1), bone=worst[1]))
    print("%-20s %8s %8s %8s %4s %6s %4s %s" % ("clip", "slip max", "slip avg", "lowest", "at", "step", "wrst",
                                                 "loop (largest step)"))
    for cid, r in report.items():
        print("%-20s %8.2f %8.3f %8.1f %4d %6.1f %4.0f %s  (%s f%d)" % (
            cid, r["slip_max_mm"], r["slip_mean_mm"], r["lowest_mm"], r["lowest_frame"], r["max_step_deg"],
            r["wrist_twist_deg"], r.get("loop_error", ""), r["max_step_bone"], r["max_step_frame"]))
    print("seams:")
    for s in seams:
        print("  %-18s -> %-18s %7.1f mm  %s" % (s["a"], s["b"], s["max_mm"], s["bone"]))
    if out_json:
        with open(out_json, "w") as fh:
            json.dump(dict(clips=report, seams=seams), fh, indent=1)


main()
