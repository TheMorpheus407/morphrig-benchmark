"""Validate the authored clip registry against required_animations.csv (pure Python).

usage: python3 tools/check_clips.py [required_animations.csv] [--json out.json] [clip_id ...]

Checks: inventory coverage, form / root policy, duration ranges, loop closure,
IK reach clamps, feet below ground, locomotion stance speed, dash root travel,
aim-grid muzzle directions, additive / pose connections and required events.
"""
import csv
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "..", "source", "generators")
sys.path.insert(0, GEN)

import clipdef  # noqa: E402
import pose as PS  # noqa: E402
import skeleton_def as S  # noqa: E402
from mathutil import Rx, Rz, V  # noqa: E402

FPS = clipdef.FPS
REQ_EVENTS = {
    "melee_": ["MeleeHitStart", "MeleeHitEnd", "MeleeRecovery"],
    "ranged_fire": ["Muzzle"],
    "ranged_burst": ["Muzzle", "Muzzle", "Muzzle"],
    "reload": ["ReloadCellOut", "ReloadCellIn"],
    "cast_directional": ["CastRelease"],
    "cast_ground": ["CastRelease", "CastImpact"],
    "cast_self": ["CastRelease"],
    "channel_start": ["ChannelStart"],
    "channel_end": ["ChannelEnd"],
    "channel_interrupt": ["ChannelInterrupt"],
    "charge_start": ["ChargeStart"],
    "charge_hold": ["ChargeFull"],
    "charge_release": ["ChargeRelease"],
    "charge_cancel": ["ChargeCancel"],
    "deploy": ["DeployAttach", "DeployRelease"],
    "uplink_start": ["UplinkStart"],
    "uplink_end": ["UplinkEnd"],
    "uplink_cancel": ["UplinkCancel"],
    "blink_out": ["BlinkTeleport"],
    "jump_start": ["JumpTakeoff"],
    "jump_land": ["Land"],
    "land_heavy": ["Land"],
    "dash_": ["DashStart", "DashEnd"],
    "death_": ["DeathImpact"],
    "respawn": ["RespawnDone"],
    "greet": ["EmotePeak"],
    "victory": ["EmotePeak"],
    "defeat": ["EmotePeak"],
}
LOCO = ("walk_", "run_", "sprint_")
AIM = {"down": -35.0, "level": 0.0, "up": 35.0, "left": 60.0, "center": 0.0, "right": -60.0}


def parse_range(s):
    if s.strip() == "pose":
        return None
    a, b = s.replace("–", "-").split("-")
    return float(a), float(b)


def req_events(cid):
    for k, v in REQ_EVENTS.items():
        if cid == k or (k.endswith("_") and cid.startswith(k)):
            return v
    if cid.startswith(LOCO):
        return ["FootContactL", "FootContactR"]
    return []


def _dist(a, b):
    return math.sqrt(sum(float(x - y) ** 2 for x, y in zip(a, b)))


def local_sig(sol):
    out = {}
    for nm, (loc, q) in sol.local.items():
        out[nm] = (tuple(float(c) for c in loc), tuple(float(c) for c in q))
    return out


def sig_diff(a, b):
    m = 0.0
    for nm in a:
        for x, y in zip(a[nm][0] + a[nm][1], b[nm][0] + b[nm][1]):
            m = max(m, abs(x - y))
    return m


def check_clip(c, row):
    issues = []
    warns = []
    cid = c.id
    if c.form != row["form"]:
        issues.append(f"form {c.form} != {row['form']}")
    if c.root_motion != row["root_movement"]:
        issues.append(f"root_motion {c.root_motion} != {row['root_movement']}")
    rng = parse_range(row["duration_seconds"])
    if rng is None:
        if c.frames != 1:
            issues.append(f"pose must be 1 frame, has {c.frames}")
    else:
        if not (rng[0] - 1e-6 <= c.dur <= rng[1] + 1e-6):
            issues.append(f"duration {c.dur}s outside {rng[0]}-{rng[1]}s")
        if c.frames < 2:
            issues.append("motion clip has fewer than 2 frames")
    sols = []
    max_clamp = 0.0
    slide = 0.0
    werr = 0.0
    prev = {}
    for f in range(c.frames + (0 if c.form == "pose" else 1)):
        t = f / FPS
        p = c.at(t)
        for s in ("l", "r"):
            if p["leg_" + s].foot[2] < -0.002:
                warns.append(f"foot_{s} below ground at f{f}")
        sol = PS.solve(p)
        if not all(math.isfinite(float(v)) for nm in sol.local for v in sol.local[nm][0]):
            issues.append(f"non-finite transform at f{f}")
            break
        for limb, over in sol.clamps:
            max_clamp = max(max_clamp, over)
        # A planted foot must not slide.  Foot targets are authored in root space, so the
        # world target is root + Droot @ foot and the world yaw is root_yaw + yaw; whenever
        # neither changes between two frames the ball of the foot must not move in armature
        # space.  This is what the dash (root translation) and the turn / pivot (root yaw)
        # clips rely on, and it fails loudly if the solver stops honouring the root transform.
        proot, Droot = sol.frames["root"]
        for s in ("l", "r"):
            leg = p["leg_" + s]
            if leg.mode != "ik":
                continue
            w = proot + Droot @ V(*leg.foot)
            key = (round(float(w[0]), 5), round(float(w[1]), 5), round(float(w[2]), 5),
                   round(float(p.root_yaw) + float(leg.yaw), 3), round(float(leg.pitch), 3),
                   round(float(leg.roll), 3), round(float(leg.toe_lift), 3))
            ball = sol.W["ball_" + s][:3, 3]
            if prev.get(s, (None, None))[0] == key:
                slide = max(slide, _dist(ball, prev[s][1]))
            prev[s] = (key, ball)
        if getattr(c, "world_check", None) is not None:
            werr = max(werr, float(c.world_check(t, p, sol)))
        sols.append(sol)
    if max_clamp > 0.004:
        warns.append(f"IK target out of reach by up to {max_clamp * 100:.1f} cm")
    if slide > 1e-3:
        warns.append(f"planted foot slides {slide * 1000:.1f} mm")
    if werr > 1e-3:
        warns.append(f"pelvis leaves its world path by {werr * 1000:.1f} mm")
    if c.form == "loop":
        d = sig_diff(local_sig(sols[0]), local_sig(sols[-1]))
        if d > 2e-3:
            issues.append(f"loop does not close (max local diff {d:.4f})")
    if cid.startswith(LOCO):
        sp = c.speed / 100.0
        dv = V(*c.direction)
        dv = dv / max(math.sqrt(dv.dot(dv)), 1e-9)
        worst = 0.0
        for s in ("l", "r"):
            prev = None
            for f in range(len(sols)):
                leg = c.at(f / FPS)["leg_" + s]
                cur = V(leg.foot[0], leg.foot[1])
                if prev is not None and leg.foot[2] < 1e-4 and prev[1] < 1e-4:
                    vel = (cur - prev[0]) * FPS
                    worst = max(worst, abs(vel.dot(dv) + sp))
                prev = (cur, leg.foot[2])
        if worst > 0.12 * sp:
            issues.append(f"stance foot speed error {worst:.2f} m/s (nominal {sp:.2f})")
    if cid.startswith("dash_"):
        a, b = sols[0].W["root"][:3, 3], sols[-1].W["root"][:3, 3]
        dist = float(((b - a)[:2]).dot(((b - a)[:2])) ** 0.5)
        if abs(dist - 2.0) > 0.06:
            issues.append(f"dash root travel {dist:.2f} m (want 2.0)")
        if float((b - a)[2]) != 0.0:
            warns.append("dash root leaves the ground plane")
    if cid.startswith("aim_"):
        _, pitch_k, yaw_k = cid.split("_")
        want = Rz(AIM[yaw_k]) @ Rx(-AIM[pitch_k]) @ V(0, -1, 0)
        rest_axis = V(*S.BONE_BY_NAME["socket_emitter_muzzle"]["tail"]) - V(*S.BONE_BY_NAME["socket_emitter_muzzle"]["head"])
        rest_axis = rest_axis / max(math.sqrt(float(rest_axis.dot(rest_axis))), 1e-9)      # direction, not the 5 cm bone
        got = sols[0].D["socket_emitter_muzzle"] @ rest_axis
        ang = math.degrees(math.acos(max(-1.0, min(1.0, float(got.dot(want))))))
        if ang > 3.0:
            issues.append(f"muzzle direction off by {ang:.1f} deg")
    if c.form == "additive" and c.additive_base:
        base = clipdef.CLIPS.get(c.additive_base)
        if base is None:
            issues.append(f"additive base {c.additive_base} missing")
        else:
            bs = local_sig(PS.solve(base.at(0.0)))
            for f in (0, len(sols) - 1):
                d = sig_diff(local_sig(sols[f]), bs)
                if d > 2e-3:
                    issues.append(f"additive clip differs from base at f{f} ({d:.4f})")
    if cid in ("dead_front", "dead_back"):
        src = clipdef.CLIPS.get(cid.replace("dead_", "death_"))
        if src is None:
            issues.append("source death clip missing")
        else:
            d = sig_diff(local_sig(sols[0]), local_sig(PS.solve(src.at(src.dur))))
            if d > 2e-3:
                issues.append(f"pose differs from the end of {src.id} ({d:.4f})")
    names = [e["name"] for e in c.events]
    for ev in req_events(cid):
        if ev not in names:
            issues.append(f"missing event {ev}")
    for e in c.events:
        if not (0.0 <= e["t"] <= c.dur + 1e-6):
            issues.append(f"event {e['name']} outside the clip")
    if cid == "dialogue":
        if not (12.0 <= c.dur <= 18.0):
            issues.append("dialogue must be 12-18 s")
        if sum(1 for n in names if n == "SpeechWord") < 20:
            issues.append("dialogue needs SpeechWord events")
    if cid.startswith("melee_") and "BladeExtend" not in names:
        warns.append("no BladeExtend event")
    return issues, warns, max_clamp, slide, werr


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out_json = None
    if "--json" in sys.argv:
        out_json = sys.argv[sys.argv.index("--json") + 1]
        args = [a for a in args if a != out_json]
    csv_path = next((a for a in args if a.endswith(".csv")), os.path.join(HERE, "..", "..", "required_animations.csv"))
    only = [a for a in args if not a.endswith(".csv")]
    clipdef.load_all()
    rows = list(csv.DictReader(open(csv_path, newline="", encoding="utf-8-sig")))
    report = {"clips": {}, "summary": {}}
    n_ok = n_warn = n_fail = 0
    for row in rows:
        cid = row["id"]
        if only and cid not in only:
            continue
        c = clipdef.CLIPS.get(cid)
        if c is None:
            report["clips"][cid] = {"status": "MISSING"}
            n_fail += 1
            print(f"MISSING {cid}")
            continue
        issues, warns, clamp, slide, werr = check_clip(c, row)
        status = "FAIL" if issues else ("WARN" if warns else "PASS")
        n_ok += status == "PASS"
        n_warn += status == "WARN"
        n_fail += status == "FAIL"
        report["clips"][cid] = {"status": status, "issues": issues, "warnings": warns, "frames": c.frames,
                                "duration_s": c.dur, "max_reach_clamp_m": round(clamp, 4),
                                "max_planted_foot_slide_m": round(slide, 5),
                                "max_world_path_error_m": round(werr, 5),
                                "events": [e["name"] for e in c.events]}
        print(f"{status:7s} {cid:22s} f{c.frames:<4d} {c.dur:5.2f}s  " + "; ".join(issues + warns))
    extra = sorted(set(clipdef.CLIPS) - {r["id"] for r in rows})
    report["summary"] = {"required": len(rows), "pass": n_ok, "warn": n_warn, "fail": n_fail, "extra_clips": extra}
    print(f"\nrequired {len(rows)}  pass {n_ok}  warn {n_warn}  fail {n_fail}  extra {extra}")
    if out_json:
        with open(out_json, "w") as f:
            json.dump(report, f, indent=1)
        print("wrote", out_json)
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
