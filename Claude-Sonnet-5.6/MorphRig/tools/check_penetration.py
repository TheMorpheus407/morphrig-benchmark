"""Report forearms and hands that go into the head, the torso or the legs, over every authored clip.

    blender -b source/Operative.blend -P tools/check_penetration.py -- [clip ...]

A vertex counts as inside the head or torso when rays leaving it cross that surface an odd number of times in most
of several directions; the depth is its distance to the surface. The legs are tested as tapered capsules around
thigh and shin (radii measured on the rest mesh). Every second frame is tested."""
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

rig = bpy.data.objects["Operative_Rig"]
mesh = bpy.data.objects["SK_Operative_LOD0"]
groups = {g.index: g.name for g in mesh.vertex_groups}
top = []
for vertex in mesh.data.vertices:
    weights = [(groups[g.group], g.weight) for g in vertex.groups]
    top.append(max(weights, key=lambda w: w[1])[0])
materials = [m.name for m in mesh.data.materials]


def faces(bones, material):
    keep = {i for i, name in enumerate(top) if name in bones}
    return [list(p.vertices) for p in mesh.data.polygons
            if materials[p.material_index] == material and all(i in keep for i in p.vertices)]


HEAD = faces({"head", "jaw"}, "M_Skin")
TORSO = faces({"pelvis", "spine_01", "spine_02", "spine_03"}, "M_Suit")
ARM = [i for i, name in enumerate(top) if name.split("_")[0] in
       ("lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")]
HEAD_DIRECTIONS = [Vector(d).normalized() for d in ((0.013, 0.021, 1), (1, 0.031, 0.017), (-1, 0.019, 0.023))]
TORSO_DIRECTIONS = [Vector(d).normalized() for d in ((0.011, 1, 0.017), (0.013, -1, 0.019), (1, 0.023, 0.011),
                                                    (-1, 0.029, 0.007))]


def leg_radii():
    suit = {i for p in mesh.data.polygons if materials[p.material_index] == "M_Suit" for i in p.vertices}
    bones = bpy.data.objects["Operative_Deform"].data.bones
    legs = []
    for side in ("l", "r"):
        for start, end in (("thigh_", "calf_"), ("calf_", "foot_")):
            a, b = bones[start + side].head_local, bones[end + side].head_local
            d = b - a
            steps = [[] for _ in range(10)]
            for i in suit:
                if top[i] in (start + side, start + "twist_" + side):
                    p = mesh.data.vertices[i].co
                    t = (p - a).dot(d) / d.length_squared
                    if 0.0 <= t < 1.0:
                        steps[int(t * 10)].append((p - a - d * t).length)
            legs.append((start + side, end + side, [sorted(s)[int(len(s) * 0.35)] if s else 0.0 for s in steps]))
    return legs


LEGS = leg_radii()


def crossings(tree, point, direction):
    count, origin = 0, point.copy()
    for _ in range(12):
        hit = tree.ray_cast(origin, direction)
        if hit[0] is None:
            break
        count += 1
        origin = hit[0] + direction * 1e-5
    return count


def depth(tree, point, directions, needed):
    if sum(crossings(tree, point, d) % 2 for d in directions) < needed:
        return 0.0
    return tree.find_nearest(point)[3]


def evaluate(frame):
    bpy.context.scene.frame_set(frame)
    evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = evaluated.to_mesh()
    points = [v.co.copy() for v in data.vertices]
    evaluated.to_mesh_clear()
    head = BVHTree.FromPolygons(points, HEAD)
    torso = BVHTree.FromPolygons(points, TORSO)
    centre_head = sum((points[i] for i in HEAD[0]), Vector()) / len(HEAD[0])
    deform = bpy.data.objects["Operative_Deform"].evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
    segments = [(deform[a].matrix.translation.copy(), deform[b].matrix.translation.copy(), r) for a, b, r in LEGS]
    worst = {"head": 0.0, "torso": 0.0, "legs": 0.0}
    for i in ARM:
        p = points[i]
        for a, b, radii in segments:
            d = b - a
            t = (p - a).dot(d) / d.length_squared
            if 0.0 <= t < 1.0:
                inside = radii[int(t * 10)] - (p - a - d * t).length
                if inside > 0.006:  # the legs get 6 mm of extra slack: a capsule is only an approximation
                    worst["legs"] = max(worst["legs"], inside - 0.006)
        if (p - centre_head).length < 0.3:
            worst["head"] = max(worst["head"], depth(head, p, HEAD_DIRECTIONS, 2))
        if torso.find_nearest(p, 0.09)[0] is not None:
            worst["torso"] = max(worst["torso"], depth(torso, p, TORSO_DIRECTIONS, 3))
    return worst


wanted = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
import json  # noqa: E402  (after bpy)
clips = [c["id"] for c in json.loads(bpy.data.texts["morphrig_clips.json"].as_string())]
problems = 0
for name in wanted or clips:
    action = bpy.data.actions[name]
    rig.animation_data_create()
    rig.animation_data.action = action
    rig.animation_data.action_slot = action.slots[0]
    result = {"head": (0.0, -1), "torso": (0.0, -1), "legs": (0.0, -1)}
    for frame in range(0, int(action.frame_end) + 1, 2):
        for part, value in evaluate(frame).items():
            if value > result[part][0]:
                result[part] = (value, frame)
    line = "  ".join("%s %.0f mm @%d" % (part, value * 1000, frame) for part, (value, frame) in result.items() if value > 0.008)
    if line:
        problems += 1
        print("PENETRATION %-20s %s" % (name, line))
print("checked %d clips, %d with more than 8 mm of penetration" % (len(wanted or clips), problems))
