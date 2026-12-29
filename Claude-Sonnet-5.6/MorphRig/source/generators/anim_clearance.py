"""Keep hands and forearms out of the torso, the head and the legs.

Sampled poses are evaluated on the LOD0 mesh. Where a forearm or hand is inside the torso suit or the head, the IK
hand target is moved out of the body and the arm is solved again. Corrections are widened and smoothed over time so that they
do not pop (the same idea as the floor settling). Poses without penetration are not touched, which keeps the
seams between connected clips exact. tools/check_penetration.py verifies the result for every clip."""
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from anim_core import write_action, assign, reset_rig, merge
from anim_util import to_world_hand

# clips whose authored poses bring an arm across the body or a hand down to the legs
CLIPS = ("idle_wounded", "melee_1", "melee_2", "melee_3", "cast_directional", "channel_start", "charge_release",
         "deploy", "stun_start", "stun_loop", "stun_end", "getup_front", "getup_back", "start_f", "jump_land",
         "land_heavy", "sleep_start", "sleep_end", "death_front", "death_back", "respawn", "defeat")
LEG_TOLERANCE = 0.012
LEG_PARTS = (("thigh", "thigh_", "calf_"), ("calf", "calf_", "foot_"))
TOLERANCE = 0.008
DIRECTIONS = [Vector(d).normalized() for d in ((0.011, 1, 0.017), (0.013, -1, 0.019), (1, 0.023, 0.011),
                                               (-1, 0.029, 0.007))]
HEAD_DIRECTIONS = [Vector(d).normalized() for d in ((0.013, 0.021, 1), (1, 0.031, 0.017), (-1, 0.019, 0.023))]


def _body(ctx):
    if not hasattr(ctx, "body"):
        mesh = [o for o in ctx.meshes if o.name.endswith("LOD0")][0]
        names = {g.index: g.name for g in mesh.vertex_groups}
        top = [names[max(v.groups, key=lambda g: g.weight).group] for v in mesh.data.vertices]
        materials = [m.name for m in mesh.data.materials]
        torso = {i for i, n in enumerate(top) if n in ("pelvis", "spine_01", "spine_02", "spine_03")}
        faces = [list(p.vertices) for p in mesh.data.polygons
                 if materials[p.material_index] == "M_Suit" and all(i in torso for i in p.vertices)]
        arms = {s: [i for i, n in enumerate(top) if n.endswith("_" + s) and
                    n.split("_")[0] in ("lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")]
                for s in ("l", "r")}
        skull = {i for i, n in enumerate(top) if n in ("head", "jaw")}
        head = [list(p.vertices) for p in mesh.data.polygons
                if materials[p.material_index] == "M_Skin" and all(i in skull for i in p.vertices)]
        ctx.body = (mesh, faces, arms, head, _leg_radii(mesh, top, materials))
    return ctx.body


def _leg_radii(mesh, top, materials):
    """Radius of each leg segment along its bone, in ten steps, from the rest mesh."""
    suit = {i for p in mesh.data.polygons if materials[p.material_index] == "M_Suit" for i in p.vertices}
    bones = bpy.data.objects["Operative_Deform"].data.bones
    legs = []
    for side in ("l", "r"):
        for part, start, end in LEG_PARTS:
            a, b = bones[start + side].head_local, bones[end + side].head_local
            d = b - a
            steps = [[] for _ in range(10)]
            for i in suit:
                if top[i] in (start + side, part + "_twist_" + side):
                    p = mesh.data.vertices[i].co
                    t = (p - a).dot(d) / d.length_squared
                    if 0.0 <= t < 1.0:
                        steps[int(t * 10)].append((p - a - d * t).length)
            radii = [sorted(s)[int(len(s) * 0.35)] if s else 0.0 for s in steps]
            legs.append((start + side, end + side, radii))
    return legs


def _inside(tree, point, directions=DIRECTIONS, needed=3):
    votes = 0
    for direction in directions:
        count, origin = 0, point.copy()
        for _ in range(12):
            hit = tree.ray_cast(origin, direction)
            if hit[0] is None:
                break
            count += 1
            origin = hit[0] + direction * 1e-5
        votes += count % 2
    return votes >= needed


def measure(ctx, keys, loop):
    """Per frame {side: (depth in metres, outward direction in root space)} of the solved clip.

    The keys are solved exactly as write_action will store them, including the temporal choice of the elbow."""
    mesh, faces, arms, skull, legs = _body(ctx)
    act, slot = write_action(ctx.posing, ctx.rig, "__clear", keys, loop=loop, last_frame=keys[-1][0])
    assign(ctx.rig, act, slot)
    hidden = mesh.hide_viewport
    mesh.hide_viewport = False
    mesh.hide_set(False)
    results = []
    for frame, _, _ in keys:
        bpy.context.scene.frame_set(frame)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        data = mesh.evaluated_get(graph).to_mesh()
        points = [v.co.copy() for v in data.vertices]
        mesh.evaluated_get(graph).to_mesh_clear()
        rig = ctx.rig.evaluated_get(graph)
        low = rig.pose.bones["ORG_pelvis"].matrix.translation.copy()
        high = rig.pose.bones["ORG_spine_03"].matrix.translation.copy()
        front = (rig.pose.bones["ORG_spine_03"].matrix.to_3x3() @
                 ctx.rig.data.bones["ORG_spine_03"].matrix_local.to_3x3().inverted()) @ Vector((0, -1, 0))
        tree = BVHTree.FromPolygons(points, faces)
        head = BVHTree.FromPolygons(points, skull)
        middle = sum((points[i] for i in skull[0]), Vector()) / len(skull[0])
        deform = bpy.data.objects["Operative_Deform"].evaluated_get(graph).pose.bones
        segments = [(deform[a].matrix.translation.copy(), deform[b].matrix.translation.copy(), r) for a, b, r in legs]
        result = {}
        for side, indices in arms.items():
            worst, push = 0.0, Vector()
            for i in indices:
                point = points[i]
                for a, b, radii in segments:
                    d = b - a
                    t = (point - a).dot(d) / d.length_squared
                    if 0.0 <= t < 1.0:
                        radial = point - a - d * t
                        depth = radii[int(t * 10)] - radial.length
                        if depth > LEG_TOLERANCE and radial.length > 1e-4:
                            push += radial.normalized() * depth
                            worst = max(worst, depth)
                if (point - middle).length < 0.3 and _inside(head, point, HEAD_DIRECTIONS, 2):
                    depth = head.find_nearest(point)[3]
                    if depth > TOLERANCE:
                        away = point - rig.pose.bones["ORG_head"].matrix.translation - Vector((0, 0, 0.08))
                        push += (away.normalized() + front.normalized() * 0.5).normalized() * depth
                        worst = max(worst, depth)
                if tree.find_nearest(point, 0.1)[0] is None or not _inside(tree, point):
                    continue
                depth = tree.find_nearest(point)[3]
                if depth <= TOLERANCE:
                    continue
                t = max(0.0, min(1.0, (point.z - low.z) / max(0.05, high.z - low.z)))
                radial = point - low.lerp(high, t)
                radial.z = 0.0
                push += (radial.normalized() + front.normalized() * 0.8).normalized() * depth
                worst = max(worst, depth)
            if worst > 0.0:
                result[side] = (worst, push.normalized())
        results.append(result)
    mesh.hide_viewport = hidden
    ctx.rig.animation_data.action = None
    bpy.data.actions.remove(act)
    reset_rig(ctx.rig)
    return results


def _corrected(pose, offsets):
    out = merge(pose, {})
    for side, offset in offsets.items():
        if offset.length < 1e-4 or not out.get("hand_" + side):
            continue
        spec = to_world_hand(out, side)
        pos = Vector(spec["pos"]) + offset
        if spec["pos"][2] < 0.15:
            pos.z = max(pos.z, spec["pos"][2])  # a hand resting on the floor is never pushed down through it
        spec["pos"] = tuple(pos)
        out["hand_" + side] = spec
    return out


def _smooth(values, loop):
    n = len(values)

    def window(seq, i):
        if loop:
            return [seq[(i + k) % (n - 1)] for k in range(-3, 4)]
        return seq[max(0, i - 3):i + 4]

    wide = [max(window(values, i), key=lambda v: v.length).copy() for i in range(n)]
    soft = [sum(window(wide, i), Vector()) / len(window(wide, i)) for i in range(n)]
    out = [v if v.length > s.length else s for v, s in zip(values, soft)]
    out[0], out[-1] = values[0].copy(), values[-1].copy()
    if loop:
        out[-1] = out[0].copy()
    return out


def clear_body(ctx, clip, keys, passes=7):
    """keys: densely sampled (frame, pose, ease). Returns corrected keys."""
    n = len(keys)
    if n != clip.frames + 1:
        return keys
    loop = clip.form == "loop"
    total = {s: [Vector() for _ in range(n)] for s in ("l", "r")}
    poses = [p for _, p, _ in keys]
    for _ in range(passes):
        current = [(f, _corrected(p, {s: total[s][i] for s in total}), e) for i, (f, p, e) in enumerate(keys)]
        need = {s: [Vector() for _ in range(n)] for s in ("l", "r")}
        found = False
        for i, result in enumerate(measure(ctx, current, loop)):
            for side, (depth, direction) in result.items():
                if current[i][1].get("hand_" + side):
                    # the forearm moves less than the wrist that is pushed, hence more than the measured depth
                    need[side][i] = direction * (depth * 1.25 + 0.008)
                    found = True
        if not found:
            break
        for side in total:
            if any(v.length > 0 for v in need[side]):
                if loop:
                    need[side][-1] = need[side][0].copy()
                total[side] = [a + b for a, b in zip(total[side], _smooth(need[side], loop))]
    return [(f, _corrected(p, {s: total[s][i] for s in total}), e) for i, (f, p, e) in enumerate(keys)]
