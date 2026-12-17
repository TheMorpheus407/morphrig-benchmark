"""MorphRig rig tools (Blender 5.1): sidebar panel and operators for the Operative rig.

tools/export_and_bake.py stores this file inside source/Operative.blend as the
text block "morphrig_rig_tools.py" with Register enabled.  Either allow
auto-run scripts (Edit > Preferences > Save & Load > Auto Run Python Scripts)
or press Alt+P once in the Text Editor; the panel then appears in the 3D
Viewport sidebar (N), tab "MorphRig".

The same operations are available from the Python console, e.g.
    bpy.ops.morphrig.reset_pose()
    bpy.ops.morphrig.match(side="r", limb="arm", to_fk=True)
    bpy.ops.morphrig.preset(name="expr_focus")
"""
import bpy
from mathutils import Matrix, Vector

RIG_NAME = "OperativeRig"
PRESETS = {}          # expressions + visemes, filled in by the export driver


def _rig(context):
    ob = context.object
    if ob is not None and ob.type == "ARMATURE" and ob.name == RIG_NAME:
        return ob
    return bpy.data.objects.get(RIG_NAME)


def _reset_bone(pb):
    pb.location = (0.0, 0.0, 0.0)
    pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    pb.rotation_euler = (0.0, 0.0, 0.0)
    pb.scale = (1.0, 1.0, 1.0)
    for k in list(pb.keys()):
        if k.startswith("_"):
            continue
        try:
            pb[k] = pb.id_properties_ui(k).as_dict().get("default", pb[k])
        except Exception:
            pass


class MORPHRIG_OT_reset_pose(bpy.types.Operator):
    """Reset every control bone and custom property to the rest pose"""
    bl_idname = "morphrig.reset_pose"
    bl_label = "Reset Pose"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        ob = _rig(context)
        if ob is None:
            self.report({"ERROR"}, "OperativeRig not found")
            return {"CANCELLED"}
        for pb in ob.pose.bones:
            _reset_bone(pb)
        context.view_layer.update()
        return {"FINISHED"}


class MORPHRIG_OT_match(bpy.types.Operator):
    """Pose-match one limb: copy the IK result onto the FK controls, or the FK pose onto the IK targets"""
    bl_idname = "morphrig.match"
    bl_label = "Match IK / FK"
    bl_options = {"REGISTER", "UNDO"}

    side: bpy.props.EnumProperty(items=[("l", "Left", ""), ("r", "Right", "")], default="l")
    limb: bpy.props.EnumProperty(items=[("arm", "Arm", ""), ("leg", "Leg", "")], default="arm")
    to_fk: bpy.props.BoolProperty(default=True)

    def execute(self, context):
        ob = _rig(context)
        if ob is None:
            self.report({"ERROR"}, "OperativeRig not found")
            return {"CANCELLED"}
        s, arm = self.side, self.limb == "arm"
        end = "hand" if arm else "foot"
        mid = "lowerarm" if arm else "calf"
        pole = "ctrl_%s_pole_%s" % ("elbow" if arm else "knee", s)
        target = ob.pose.bones["ctrl_%s_ik_%s" % (end, s)]
        context.view_layer.update()
        ev = ob.evaluated_get(context.evaluated_depsgraph_get())
        if self.to_fk:
            chain = ("upperarm", "lowerarm", "hand") if arm else ("thigh", "calf", "foot", "ball")
            for nm in chain:
                dst = ob.pose.bones["ctrl_%s_%s" % (nm, s)]
                dst.matrix = ev.pose.bones["%s_%s" % (nm, s)].matrix.copy()
                context.view_layer.update()
                ev = ob.evaluated_get(context.evaluated_depsgraph_get())
            target["ik"] = 0.0
        else:
            # FK -> IK: put the target on the FK end bone and the pole beyond the FK elbow / knee
            target.matrix = ev.pose.bones["%s_%s" % (end, s)].matrix.copy()
            root = ev.pose.bones["%s_%s" % ("upperarm" if arm else "thigh", s)].head
            joint = ev.pose.bones["%s_%s" % (mid, s)].head
            tip = ev.pose.bones["%s_%s" % (end, s)].head
            out = Vector(joint) - (Vector(root) + Vector(tip)) * 0.5
            if out.length > 1e-5:
                out.normalize()
                pb = ob.pose.bones[pole]
                pb.matrix = Matrix.Translation(Vector(joint) + out * 0.30) @ pb.matrix.to_3x3().to_4x4()
            target["ik"] = 1.0
        context.view_layer.update()
        return {"FINISHED"}


class MORPHRIG_OT_preset(bpy.types.Operator):
    """Apply a face expression preset or viseme (clears the other face channels)"""
    bl_idname = "morphrig.preset"
    bl_label = "Face Preset"
    bl_options = {"REGISTER", "UNDO"}

    name: bpy.props.StringProperty()

    def execute(self, context):
        ob = _rig(context)
        if ob is None or self.name not in PRESETS:
            self.report({"ERROR"}, "unknown preset %s" % self.name)
            return {"CANCELLED"}
        pb = ob.pose.bones["ctrl_face"]
        for k in list(pb.keys()):
            if not k.startswith("_"):
                pb[k] = 0.0
        for k, v in PRESETS[self.name].items():
            pb[k] = float(v)
        context.view_layer.update()
        return {"FINISHED"}


class MORPHRIG_PT_rig(bpy.types.Panel):
    bl_label = "MorphRig"
    bl_idname = "MORPHRIG_PT_rig"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MorphRig"

    def draw(self, context):
        layout = self.layout
        ob = _rig(context)
        if ob is None:
            layout.label(text="OperativeRig not found", icon="ERROR")
            return
        P = ob.pose.bones
        layout.operator("morphrig.reset_pose", icon="LOOP_BACK")
        if "ctrl_look" in P:
            layout.prop(P["ctrl_look"], '["look_w"]', text="Look-at weight", slider=True)
        for s, title in (("l", "Left"), ("r", "Right")):
            box = layout.box()
            box.label(text=title)
            for limb in ("arm", "leg"):
                end = "hand" if limb == "arm" else "foot"
                row = box.row(align=True)
                row.prop(P["ctrl_%s_ik_%s" % (end, s)], '["ik"]', text="%s IK" % limb.capitalize(), slider=True)
                op = row.operator("morphrig.match", text="to FK")
                op.side, op.limb, op.to_fk = s, limb, True
                op = row.operator("morphrig.match", text="to IK")
                op.side, op.limb, op.to_fk = s, limb, False
            col = box.column(align=True)
            for k in ("heel_lift", "toe_lift", "toe_bend"):
                col.prop(P["ctrl_foot_ik_" + s], '["%s"]' % k, text=k.replace("_", " "), slider=True)
            col = box.column(align=True)
            for k in ("curl", "thumb", "spread", "thumb_opp"):
                col.prop(P["ctrl_fingers_" + s], '["%s"]' % k, text="fingers " + k.replace("_", " "), slider=True)
        box = layout.box()
        box.label(text="Face")
        col = box.column(align=True)
        names = [n for n in PRESETS if n.startswith("expr_")]
        for i in range(0, len(names), 2):
            row = col.row(align=True)
            for n in names[i:i + 2]:
                row.operator("morphrig.preset", text=n[5:]).name = n
        col = box.column(align=True)
        names = [n for n in PRESETS if n.startswith("vis_")]
        for i in range(0, len(names), 3):
            row = col.row(align=True)
            for n in names[i:i + 3]:
                row.operator("morphrig.preset", text=n[4:]).name = n
        box = layout.box()
        box.label(text="Devices")
        col = box.column(align=True)
        for k in ("blade", "cell_in_hand", "beacon_in_hand", "beacon_deployed"):
            col.prop(P["ctrl_devices"], '["%s"]' % k, text=k.replace("_", " "), slider=True)


CLASSES = (MORPHRIG_OT_reset_pose, MORPHRIG_OT_match, MORPHRIG_OT_preset, MORPHRIG_PT_rig)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
