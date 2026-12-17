"""Expected Unreal component-space bone transforms for a sample of takes.

Pure Python (numpy only, no Blender).  Writes the fixture the Unreal side uses to
prove that the imported animation is the authored animation:

    python3 tools/make_ue_expected_poses.py [--out tools/ue_expected_poses.json]

For every sampled frame the file carries, for all 102 exported bones:

  pos   component-space head position in Unreal axes, centimetres
  rot   the rotation that takes the bone from its reference orientation to the
        animated orientation, expressed in Unreal axes, as (w, x, y, z)

The rotation is a delta from the reference pose (R_anim * R_ref^-1), so the check
does not depend on how the importer labels the local axes of a bone: the Unreal
side builds the same delta from the evaluated pose and the skeleton reference pose
and compares the two as rotations (angular distance).

Axes (docs/asset_contract.md): Blender (x, y, z) metres -> Unreal (x, -y, z)
centimetres.  That mapping is a reflection, so a rotation R becomes M R M with
M = diag(1, -1, 1); this is a proper rotation and is what "rot" holds.

The values come from the same analytic solver the bake uses (source/generators/
pose.py).  Face sweeps use the definition of tools/check_fbx_takes.py: default
pose, one channel swept from its minimum to its maximum over 30 frames.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "source", "generators"))

import clipdef  # noqa: E402
import pose as PS  # noqa: E402
import skeleton_def as S  # noqa: E402
from mathutil import mat_to_quat  # noqa: E402

FPS = 30
FACE_SWEEP_FRAMES = 30
MIRROR = np.diag([1.0, -1.0, 1.0])
POS_LIMIT_CM = 0.25
ROT_LIMIT_DEG = 3.5

# Body clips sampled at frames 0, n/2 and n.  The list deliberately covers every
# authoring path: root-space legs, world-space dash feet, root yaw, props, the
# dialogue face, secondary chains, states and the single frame poses.
BODY_CLIPS = [
    "idle_relaxed", "idle_combat", "walk_f", "walk_l", "run_f", "run_b", "sprint_f",
    "start_f", "stop_f", "turn_l90", "pivot_l180", "jump_start", "jump_land", "fall",
    "dash_f", "dash_l", "blink_out", "melee_1", "melee_3", "ranged_fire", "reload",
    "deploy", "cast_ground", "charge_release", "uplink_loop", "stun_loop", "knockback",
    "knockdown_back", "getup_back", "sleep_loop", "death_back", "respawn", "greet",
    "dialogue", "aim_up_left", "dead_back",
]


def ue_pos(p):
    """Blender metres -> Unreal centimetres (contract section 1)."""
    return [round(float(p[0]) * 100.0, 4), round(float(-p[1]) * 100.0, 4), round(float(p[2]) * 100.0, 4)]


def ue_delta_quat(W, nm):
    """Rotation from the reference orientation to the animated one, Unreal axes."""
    d = W[nm][:3, :3] @ PS.REST_ROT[nm].T
    q = mat_to_quat(MIRROR @ d @ MIRROR)
    if q[0] < 0.0:
        q = -q
    return [round(float(c), 6) for c in q]


def sample(pose, bones):
    sol = PS.solve(pose)
    return dict(pos=[ue_pos(sol.W[nm][:3, 3]) for nm in bones],
                rot=[ue_delta_quat(sol.W, nm) for nm in bones])


def body_take(c, bones):
    frames = [0] if c.form == "pose" else [0, c.frames // 2, c.frames]
    return dict(id=c.id, kind="body", unreal_asset="/Game/Operative/Anims/" + c.id,
                form=c.form, root_motion=c.root_motion, duration_s=round(c.dur, 6),
                samples=[dict(frame=f, time_s=round(f / float(FPS), 6), **sample(c.at(f / float(FPS)), bones))
                         for f in frames])


def face_take(name, lo, hi, bones):
    frames = [0, FACE_SWEEP_FRAMES // 2, FACE_SWEEP_FRAMES]
    samples = []
    for f in frames:
        p = PS.Pose()
        p.face[name] = lo + (hi - lo) * (f / float(FACE_SWEEP_FRAMES))
        samples.append(dict(frame=f, time_s=round(f / float(FPS), 6), **sample(p, bones)))
    return dict(id="face_" + name, kind="face", unreal_asset="/Game/Operative/Face/face_" + name,
                form="one_shot", root_motion="in_place", duration_s=1.0, samples=samples)


def main():
    args = sys.argv[1:]
    out = args[args.index("--out") + 1] if "--out" in args else os.path.join(HERE, "ue_expected_poses.json")
    clips = clipdef.load_all()
    bones = list(PS.BONE_NAMES)
    unknown = [cid for cid in BODY_CLIPS if cid not in clips]
    if unknown:
        raise SystemExit("unknown clip ids: %s" % unknown)

    takes = [body_take(clips[cid], bones) for cid in BODY_CLIPS]
    base = clips["idle_combat"].at(0.0)
    takes.append(dict(id="additive_base", kind="body", unreal_asset="/Game/Operative/Anims/additive_base",
                      form="pose", root_motion="in_place", duration_s=0.0,
                      samples=[dict(frame=0, time_s=0.0, **sample(base, bones))]))
    for name, lo, hi, _ in S.FACE_CHANNELS:
        takes.append(face_take(name, float(lo), float(hi), bones))

    ref = PS.solve(PS.Pose())
    data = dict(
        schema="morphrig.ue_expected_poses/1",
        generated_by="tools/make_ue_expected_poses.py",
        units="cm",
        axes=dict(
            position="Blender (x, y, z) m -> Unreal (x, -y, z) cm (docs/asset_contract.md section 1)",
            rotation="delta = M * R_anim * R_ref^T * M with M = diag(1, -1, 1); quaternion order (w, x, y, z)",
            reference="R_ref is the skeleton reference pose, so the delta is identity at rest"),
        limits=dict(pos_cm=POS_LIMIT_CM, rot_deg=ROT_LIMIT_DEG),
        fps=FPS,
        bones=bones,
        reference=dict(pos=[ue_pos(ref.W[nm][:3, 3]) for nm in bones]),
        takes=takes)
    with open(out, "w") as fh:
        json.dump(data, fh, separators=(",", ":"))

    n_samples = sum(len(t["samples"]) for t in takes)
    print("[expected] wrote %s" % out)
    print("[expected] takes %d (body %d, face %d)  samples %d  bones %d" % (
        len(takes), sum(t["kind"] == "body" for t in takes), sum(t["kind"] == "face" for t in takes),
        n_samples, len(bones)))
    by = {nm: i for i, nm in enumerate(bones)}
    rp = data["reference"]["pos"]
    for nm in ("root", "pelvis", "head", "foot_l", "foot_r", "ball_l"):
        print("[expected] reference %-8s %8.3f %8.3f %8.3f" % tuple([nm] + rp[by[nm]]))
    print("[expected] ball_l - foot_l = %s" % [round(rp[by["ball_l"]][k] - rp[by["foot_l"]][k], 3) for k in range(3)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
