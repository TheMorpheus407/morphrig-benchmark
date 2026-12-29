"""Deformation skeleton definition (the skeleton that is exported to Unreal).

Every bone: name, parent, head, tail, roll reference (bone local Z is aligned to it).
Blender space: +X character left, -Y front, +Z up, metres.
"""
from mathutils import Vector, Matrix
from mg_params import J, V, FINGERS, THUMB_BASE, THUMB_DIR, THUMB_LENGTHS, hand_frame

SIDES = ("l", "r")


def mx(v, side):
    return Vector((v.x if side == "l" else -v.x, v.y, v.z))


def finger_chain(side):
    """Return {finger: [p0, p1, p2, tip]} joint positions for one hand."""
    f, s, n = hand_frame()
    wrist = J["hand"]
    out = {}
    for name, (bf, bs, bn), lengths, radius in FINGERS:
        base = wrist + f * bf + s * bs + n * bn
        d = (f + s * (0.10 if name == "index" else 0.02 if name == "middle" else -0.06 if name == "ring" else -0.14)).normalized()
        pts = [base]
        p = base.copy()
        for i, L in enumerate(lengths):
            # slight natural curl toward the palm
            curl = [0.04, 0.12, 0.20][i]
            dd = (d + n * curl).normalized()
            p = p + dd * L
            pts.append(p.copy())
        out[name] = [mx(q, side) for q in pts]
    tb = wrist + f * THUMB_BASE[0] + s * THUMB_BASE[1] + n * THUMB_BASE[2]
    td = (f * THUMB_DIR[0] + s * THUMB_DIR[1] + n * THUMB_DIR[2]).normalized()
    pts = [tb]
    p = tb.copy()
    for i, L in enumerate(THUMB_LENGTHS):
        dd = (td + f * [0.0, 0.22, 0.38][i] + n * [0.0, 0.05, 0.10][i]).normalized()
        p = p + dd * L
        pts.append(p.copy())
    out["thumb"] = [mx(q, side) for q in pts]
    return out


FINGER_NAMES = ("thumb", "index", "middle", "ring", "pinky")


def bone_defs():
    """Ordered list of (name, parent, head, tail, z_ref, deform)."""
    B = []

    def add(name, parent, head, tail, zref, deform=True):
        B.append((name, parent, head.copy(), tail.copy(), Vector(zref), deform))

    FRONT = (0, -1, 0)
    add("root", None, J["root"], V(0, -0.12, 0), (0, 0, 1), False)
    add("pelvis", "root", J["pelvis"], J["spine_01"], FRONT)
    add("spine_01", "pelvis", J["spine_01"], J["spine_02"], FRONT)
    add("spine_02", "spine_01", J["spine_02"], J["spine_03"], FRONT)
    add("spine_03", "spine_02", J["spine_03"], J["neck_01"], FRONT)
    add("neck_01", "spine_03", J["neck_01"], J["head"], FRONT)
    add("head", "neck_01", J["head"], J["head_end"], FRONT)
    add("jaw", "head", J["jaw"], J["jaw_end"], (0, 0, 1))
    add("tongue_01", "jaw", J["tongue_01"], J["tongue_end"], (0, 0, 1))
    for side in SIDES:
        e = mx(J["eye"], side)
        add("eye_" + side, "head", e, e + V(0, -0.03, 0), (0, 0, 1))
    add("pony_01", "head", J["pony_01"], J["pony_02"], FRONT)
    add("pony_02", "pony_01", J["pony_02"], J["pony_03"], FRONT)
    add("pony_03", "pony_02", J["pony_03"], J["pony_end"], FRONT)

    fr, sr, nr = hand_frame()
    for side in SIDES:
        S = "_" + side
        cl = mx(J["clavicle"], side)
        ua = mx(J["upperarm"], side)
        la = mx(J["lowerarm"], side)
        hd = mx(J["hand"], side)
        add("clavicle" + S, "spine_03", cl, ua, (0, 0, 1))
        add("upperarm" + S, "clavicle" + S, ua, la, FRONT)
        add("upperarm_twist" + S, "upperarm" + S, ua.lerp(la, 0.35), ua.lerp(la, 0.65), FRONT)
        add("lowerarm" + S, "upperarm" + S, la, hd, FRONT)
        add("lowerarm_twist" + S, "lowerarm" + S, la.lerp(hd, 0.55), la.lerp(hd, 0.9), FRONT)
        add("elbow_half" + S, "upperarm" + S, la, la + (hd - la).normalized() * 0.06, FRONT)
        add("shoulder_half" + S, "clavicle" + S, ua, ua + (la - ua).normalized() * 0.08, FRONT)
        chains = finger_chain(side)
        mid = chains["middle"][0]
        add("hand" + S, "lowerarm" + S, hd, mid, mx(nr, side))
        for fn in FINGER_NAMES:
            pts = chains[fn]
            parent = "hand" + S
            for i in range(3):
                nm = "%s_0%d%s" % (fn, i + 1, S)
                add(nm, parent, pts[i], pts[i + 1], mx(nr, side))
                parent = nm
    for side in SIDES:
        S = "_" + side
        th = mx(J["thigh"], side)
        ca = mx(J["calf"], side)
        ft = mx(J["foot"], side)
        bl = mx(J["ball"], side)
        te = mx(J["toe_end"], side)
        add("thigh" + S, "pelvis", th, ca, FRONT)
        add("thigh_twist" + S, "thigh" + S, th.lerp(ca, 0.3), th.lerp(ca, 0.6), FRONT)
        add("calf" + S, "thigh" + S, ca, ft, FRONT)
        add("foot" + S, "calf" + S, ft, bl, (0, 0, 1))
        add("ball" + S, "foot" + S, bl, te, (0, 0, 1))
        add("knee_half" + S, "thigh" + S, ca, ca + (ft - ca).normalized() * 0.08, FRONT)
        add("hip_half" + S, "pelvis", th, th + (ca - th).normalized() * 0.08, FRONT)
    # ---------- props carried by the skeletal mesh
    la = mx(J["lowerarm"], "r")
    hd = mx(J["hand"], "r")
    d = (hd - la).normalized()
    cell_pos = emitter_frame()["cell"]
    add("cell_r", "lowerarm_twist_r", cell_pos, cell_pos + d * 0.04, (0, 0, 1))
    hinge = blade_frame()["hinge"]
    add("blade_r", "lowerarm_twist_r", hinge, hinge + d * 0.10, blade_frame()["side"])
    bp = beacon_frame()["pos"]
    add("beacon", "pelvis", bp, bp + V(0, 0, 0.05), FRONT)
    return B


# ------------------------------------------------------------------ prop frames (right forearm)
def forearm_frame(side="r"):
    """Return (elbow, wrist, along, dorsal, ulnar) unit axes for a forearm."""
    la = mx(J["lowerarm"], side)
    hd = mx(J["hand"], side)
    d = (hd - la).normalized()
    f, s, n = hand_frame()
    s = mx(s, side)
    n = mx(n, side)
    dorsal = -(n - d * n.dot(d)).normalized()          # back of the hand / forearm
    ulnar = -(s - d * s.dot(d) - dorsal * s.dot(dorsal)).normalized()   # pinky side
    return la, hd, d, dorsal, ulnar


def emitter_frame():
    la, hd, d, dorsal, ulnar = forearm_frame("r")
    L = (hd - la).length
    base = la + d * (L * 0.62) + dorsal * 0.043
    muzzle = la + d * (L * 1.06) + dorsal * 0.052
    cell = la + d * (L * 0.55) + dorsal * 0.074
    return dict(base=base, muzzle=muzzle, cell=cell, d=d, dorsal=dorsal, ulnar=ulnar, length=L)


def blade_frame():
    la, hd, d, dorsal, ulnar = forearm_frame("r")
    L = (hd - la).length
    hinge = la + d * (L * 0.86) + ulnar * 0.050
    return dict(hinge=hinge, d=d, side=ulnar, dorsal=dorsal, length=0.285)


def beacon_frame():
    return dict(pos=V(0.110, 0.135, 1.000))


def build_armature(bpy, name="Operative_Deform", collection=None):
    """Create the deform armature object and return it."""
    arm = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, arm)
    (collection or bpy.context.scene.collection).objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    for bname, parent, head, tail, zref, deform in bone_defs():
        eb = arm.edit_bones.new(bname)
        eb.head = head
        eb.tail = tail
        if (tail - head).length < 1e-4:
            eb.tail = head + Vector((0, 0, 0.02))
        eb.align_roll(zref)
        if parent:
            eb.parent = arm.edit_bones[parent]
            eb.use_connect = False
        eb.use_deform = deform
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob
