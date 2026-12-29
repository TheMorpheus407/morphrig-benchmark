"""MorphRig animator tools (embedded in Operative.blend).

3D View > Sidebar (N) > MorphRig. Provides pose reset, IK/FK switching with pose matching, clip
selection and the facial controls. If Blender blocked auto-run, open this text in the Text Editor and
press "Run Script". The rig itself works without it (only simple drivers are used)."""
import math
import bpy
from mathutils import Matrix, Vector

RIG = "Operative_Rig"
LIMBS = {
    "arm": dict(upper="upperarm", lower="lowerarm", end="hand", settings="CTRL_hand_{s}", target="CTRL_hand_ik_{s}",
                pole="CTRL_elbow_pole_{s}", fk=("CTRL_upperarm_fk_{s}", "CTRL_lowerarm_fk_{s}", "CTRL_hand_fk_{s}")),
    "leg": dict(upper="thigh", lower="calf", end="foot", settings="CTRL_foot_ik_{s}", target="CTRL_foot_ik_{s}",
                pole="CTRL_knee_pole_{s}",
                fk=("CTRL_thigh_fk_{s}", "CTRL_calf_fk_{s}", "CTRL_foot_fk_{s}", "CTRL_toe_fk_{s}")),
}


def get_rig():
    return bpy.data.objects.get(RIG)


def update():
    bpy.context.view_layer.update()


def set_matrix(pb, m):
    pb.matrix = m
    update()


def reset_pose(rig):
    for pb in rig.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)
        for key in list(pb.keys()):
            if key == "_RNA_UI":
                continue
            pb[key] = 1.0 if key == "ik_fk" else 0.0
    rig.update_tag()
    update()


def pole_offset(rig, limb, s):
    """Angle between the pole direction and the middle joint at rest (preserved by the IK solver)."""
    spec = LIMBS[limb]
    bones = rig.data.bones
    s0 = bones["ORG_%s_%s" % (spec["upper"], s)].head_local
    e0 = bones["ORG_%s_%s" % (spec["lower"], s)].head_local
    w0 = bones["ORG_%s_%s" % (spec["end"], s)].head_local
    a = (w0 - s0).normalized()
    pole = bones[spec["pole"].format(s=s)].head_local - s0
    pole = (pole - a * pole.dot(a)).normalized()
    mid = e0 - s0
    mid = (mid - a * mid.dot(a)).normalized()
    return math.atan2(pole.cross(mid).dot(a), pole.dot(mid))


def snap_fk_to_ik(rig, limb, s):
    """Copy the current IK result onto the FK controls and switch to FK."""
    spec = LIMBS[limb]
    pb = rig.pose.bones
    update()
    names = [n.format(s=s) for n in spec["fk"]]
    sources = ["ORG_%s_%s" % (spec["upper"], s), "ORG_%s_%s" % (spec["lower"], s), "ORG_%s_%s" % (spec["end"], s)]
    if limb == "leg":
        sources.append("ORG_ball_%s" % s)
    targets = [pb[n].matrix.copy() for n in sources]
    pb[spec["settings"].format(s=s)]["ik_fk"] = 0.0
    rig.update_tag()
    update()
    for name, m in zip(names, targets):
        set_matrix(pb[name], m)


def snap_ik_to_fk(rig, limb, s):
    """Place the IK target and pole so that IK reproduces the current FK pose, then switch to IK."""
    spec = LIMBS[limb]
    pb = rig.pose.bones
    update()
    upper = pb["ORG_%s_%s" % (spec["upper"], s)]
    lower = pb["ORG_%s_%s" % (spec["lower"], s)]
    end = pb["ORG_%s_%s" % (spec["end"], s)]
    S, E, W = upper.head.copy(), lower.head.copy(), end.head.copy()
    end_m = end.matrix.copy()
    target = pb[spec["target"].format(s=s)]
    if limb == "leg":
        for key in ("roll", "heel_twist", "toe_twist", "toe_bend"):
            target[key] = 0.0
        ball_m = pb["ORG_ball_%s" % s].matrix.copy()
        rel = rig.data.bones["ORG_foot_%s" % s].matrix_local.inverted() @ \
            rig.data.bones[target.name].matrix_local
        set_matrix(target, end_m @ rel)
        toe_rel = rig.data.bones["ORG_foot_%s" % s].matrix_local.inverted() @ \
            rig.data.bones["ORG_ball_%s" % s].matrix_local
        bend = (end_m @ toe_rel).inverted() @ ball_m
        target["toe_bend"] = max(-90.0, min(90.0, math.degrees(bend.to_euler("XYZ").x)))
    else:
        set_matrix(target, end_m)
    a = (W - S).normalized()
    mid = E - S
    mid = mid - a * mid.dot(a)
    if mid.length < 1e-5:
        mid = Vector((0, 1, 0)) if limb == "arm" else Vector((0, -1, 0))
    direction = Matrix.Rotation(-pole_offset(rig, limb, s), 3, a) @ mid.normalized()
    pole = pb[spec["pole"].format(s=s)]
    m = pole.matrix.copy()
    m.translation = (S + W) * 0.5 + direction * 0.55
    set_matrix(pole, m)
    pb[spec["settings"].format(s=s)]["ik_fk"] = 1.0
    rig.update_tag()
    update()


class MORPHRIG_OT_reset(bpy.types.Operator):
    bl_idname = "morphrig.reset_pose"
    bl_label = "Reset Pose"
    bl_description = "Clear all controls and properties back to the rest pose"
    bl_options = {"UNDO"}

    def execute(self, context):
        rig = get_rig()
        if rig.animation_data:
            rig.animation_data.action = None
        reset_pose(rig)
        return {"FINISHED"}


class MORPHRIG_OT_snap(bpy.types.Operator):
    bl_idname = "morphrig.snap"
    bl_label = "Match and switch"
    bl_options = {"UNDO"}

    limb: bpy.props.StringProperty()
    side: bpy.props.StringProperty()
    to: bpy.props.StringProperty()

    def execute(self, context):
        fn = snap_fk_to_ik if self.to == "FK" else snap_ik_to_fk
        fn(get_rig(), self.limb, self.side)
        return {"FINISHED"}


class MORPHRIG_OT_clip(bpy.types.Operator):
    bl_idname = "morphrig.load_clip"
    bl_label = "Load Clip"
    bl_description = "Assign an authored control action and set the scene frame range"
    bl_options = {"UNDO"}

    clip: bpy.props.StringProperty()

    def execute(self, context):
        rig = get_rig()
        act = bpy.data.actions.get(self.clip)
        if act is None:
            return {"CANCELLED"}
        if rig.animation_data is None:
            rig.animation_data_create()
        rig.animation_data.action = None
        reset_pose(rig)
        rig.animation_data.action = act
        rig.animation_data.action_slot = act.slots[0]
        context.scene.frame_start = int(act.frame_start)
        context.scene.frame_end = int(act.frame_end)
        context.scene.frame_set(int(act.frame_start))
        return {"FINISHED"}


class MORPHRIG_MT_clips(bpy.types.Menu):
    bl_idname = "MORPHRIG_MT_clips"
    bl_label = "Clips"

    def draw(self, context):
        rows = self.layout.row()
        names = sorted(a.name for a in bpy.data.actions if not a.name.startswith("BAKE_"))
        per = 26
        for i in range(0, len(names), per):
            col = rows.column()
            for n in names[i:i + per]:
                col.operator("morphrig.load_clip", text=n).clip = n


class MORPHRIG_PT_panel(bpy.types.Panel):
    bl_label = "MorphRig"
    bl_idname = "MORPHRIG_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MorphRig"

    def draw(self, context):
        layout = self.layout
        rig = get_rig()
        if rig is None:
            layout.label(text="Operative_Rig not found")
            return
        layout.operator("morphrig.reset_pose", icon="LOOP_BACK")
        layout.menu("MORPHRIG_MT_clips", icon="ACTION")
        pb = rig.pose.bones
        for limb, spec in LIMBS.items():
            for s in ("l", "r"):
                box = layout.box()
                settings = pb[spec["settings"].format(s=s)]
                box.prop(settings, '["ik_fk"]', text="%s %s  (0 FK, 1 IK)" % (limb, s.upper()))
                row = box.row(align=True)
                for label, to in (("FK <- IK", "FK"), ("IK <- FK", "IK")):
                    op = row.operator("morphrig.snap", text=label)
                    op.limb, op.side, op.to = limb, s, to
                if limb == "leg":
                    box.prop(settings, '["roll"]', text="foot roll")
                else:
                    for key in ("curl", "spread", "thumb_out"):
                        box.prop(settings, '["%s"]' % key, text=key)
        layout.label(text="Global scale: scale CTRL_root uniformly")
        layout.prop(pb["CTRL_blade"], '["deploy"]', text="blade deploy")


class MORPHRIG_PT_face(bpy.types.Panel):
    bl_label = "Face"
    bl_idname = "MORPHRIG_PT_face"
    bl_parent_id = "MORPHRIG_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MorphRig"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        rig = get_rig()
        face = rig.pose.bones["CTRL_face"]
        layout = self.layout
        keys = [k for k in face.keys() if k != "_RNA_UI"]
        for title, pick in (("Expressions", lambda k: k.startswith("exp_")),
                            ("Visemes", lambda k: k.startswith("vis_")),
                            ("Eyes", lambda k: k.startswith("eye") or k.startswith("look")),
                            ("Shapes", lambda k: not k.startswith(("exp_", "vis_", "eye", "look")))):
            box = layout.box()
            box.label(text=title)
            col = box.column(align=True)
            for k in sorted(filter(pick, keys)):
                col.prop(face, '["%s"]' % k, text=k)


CLASSES = (MORPHRIG_OT_reset, MORPHRIG_OT_snap, MORPHRIG_OT_clip, MORPHRIG_MT_clips, MORPHRIG_PT_panel,
           MORPHRIG_PT_face)


def register():
    for cls in CLASSES:
        old = getattr(bpy.types, cls.__name__, None)
        if old is not None:
            try:
                bpy.utils.unregister_class(old)
            except RuntimeError:
                pass
        bpy.utils.register_class(cls)


if __name__ == "__main__" or __name__.startswith("morphrig_ui"):
    register()
