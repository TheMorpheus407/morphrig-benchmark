"""MorphRig Operative — Embedded Blender Rig Control & Pose Matching UI Panel.
Auto-registers in the 3D Viewport Sidebar (N-Panel -> 'MorphRig') when Operative.blend opens.
"""

import bpy
from mathutils import Matrix, Vector

EXPRESSION_PRESETS = {
    "neutral": {},
    "joy_confidence": {
        "mouth_smile_l": 0.78, "mouth_smile_r": 0.72, "cheek_raise_l": 0.62, "cheek_raise_r": 0.62,
        "eye_squint_l": 0.24, "eye_squint_r": 0.24, "brow_up_outer_l": 0.35, "brow_up_outer_r": 0.28,
        "brow_up_inner_l": 0.15, "brow_up_inner_r": 0.15, "jaw_open": 0.08,
    },
    "anger": {
        "brow_down_l": 0.92, "brow_down_r": 0.92, "eye_squint_l": 0.52, "eye_squint_r": 0.52,
        "nose_sneer_l": 0.65, "nose_sneer_r": 0.65, "mouth_frown_l": 0.58, "mouth_frown_r": 0.58,
        "mouth_press_l": 0.55, "mouth_press_r": 0.55, "mouth_lower_down_l": 0.22, "mouth_lower_down_r": 0.22,
    },
    "concern_sadness": {
        "brow_up_inner_l": 0.85, "brow_up_inner_r": 0.85, "brow_down_l": 0.20, "brow_down_r": 0.20,
        "eye_blink_l": 0.18, "eye_blink_r": 0.18, "mouth_frown_l": 0.68, "mouth_frown_r": 0.68,
        "mouth_pucker": 0.22,
    },
    "surprise": {
        "brow_up_inner_l": 0.95, "brow_up_inner_r": 0.95, "brow_up_outer_l": 0.92, "brow_up_outer_r": 0.92,
        "eye_wide_l": 0.88, "eye_wide_r": 0.88, "jaw_open": 0.52, "mouth_funnel": 0.42,
    },
    "pain": {
        "eye_squint_l": 0.88, "eye_squint_r": 0.72, "eye_blink_l": 0.45, "eye_blink_r": 0.25,
        "brow_down_l": 0.72, "brow_down_r": 0.55, "brow_up_inner_l": 0.58, "brow_up_inner_r": 0.58,
        "nose_sneer_l": 0.75, "nose_sneer_r": 0.60, "mouth_stretch_l": 0.78, "mouth_stretch_r": 0.65,
        "mouth_upper_up_l": 0.55, "mouth_upper_up_r": 0.42, "jaw_open": 0.26,
    },
    "focus": {
        "brow_down_l": 0.48, "brow_down_r": 0.48, "eye_squint_l": 0.36, "eye_squint_r": 0.36,
        "mouth_press_l": 0.42, "mouth_press_r": 0.42, "mouth_close": 0.25,
    },
}

VISEMES = [
    "vis_PP", "vis_FF", "vis_TH", "vis_DD", "vis_kk",
    "vis_CH", "vis_SS", "vis_RR", "vis_AA", "vis_EE", "vis_OO",
]


def _get_armature():
    obj = bpy.context.active_object
    if obj and obj.type == "ARMATURE":
        return obj
    return bpy.data.objects.get("Armature")


def _get_lod_meshes():
    return [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Operative_LOD")]


def _set_bone_world_matrix(arm_obj, bone_name: str, target_mat_arm: Matrix):
    """Set pose bone transform in armature space cleanly preserving rest matrix."""
    pbone = arm_obj.pose.bones[bone_name]
    pbone.matrix = target_mat_arm
    bpy.context.view_layer.update()


class MORPHRIG_OT_ResetPose(bpy.types.Operator):
    bl_idname = "morphrig.reset_pose"
    bl_label = "Reset Rest Pose"
    bl_description = "Reset all control bones, rig switches, and facial shape keys to neutral rest pose"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        arm = _get_armature()
        if arm:
            for pb in arm.pose.bones:
                pb.location = (0.0, 0.0, 0.0)
                pb.rotation_euler = (0.0, 0.0, 0.0)
                pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                pb.scale = (1.0, 1.0, 1.0)
            cp = arm.pose.bones.get("ctrl_pelvis")
            if cp:
                defaults = {
                    "ik_fk_arm_l": 0.0, "ik_fk_arm_r": 0.0,
                    "ik_fk_leg_l": 1.0, "ik_fk_leg_r": 1.0,
                    "look_at_eyes": 0.85, "look_at_head": 0.20,
                    "hand_curl_l": 0.0, "hand_spread_l": 0.0,
                    "hand_curl_r": 0.0, "hand_spread_r": 0.0,
                    "blade_extend": 0.0,
                    "cell_attach_emitter": 1.0, "cell_attach_hand_l": 0.0,
                    "beacon_attach_hip": 1.0, "beacon_attach_hand_l": 0.0,
                }
                for k, v in defaults.items():
                    if k in cp:
                        cp[k] = v
        for ob in _get_lod_meshes():
            if ob.data.shape_keys:
                for kb in ob.data.shape_keys.key_blocks:
                    if kb.name != "Basis" and not kb.name.startswith("corr_"):
                        kb.value = 0.0
        context.view_layer.update()
        return {"FINISHED"}


class MORPHRIG_OT_SnapIKFK(bpy.types.Operator):
    bl_idname = "morphrig.snap_ikfk"
    bl_label = "Snap IK/FK"
    bl_description = "Pose-matched switching between IK and FK for arms or legs"
    bl_options = {"REGISTER", "UNDO"}

    limb: bpy.props.StringProperty()   # arm_l, arm_r, leg_l, leg_r
    to_ik: bpy.props.BoolProperty(default=True)

    def execute(self, context):
        arm = _get_armature()
        if not arm:
            return {"CANCELLED"}
        pb = arm.pose.bones
        cp = pb["ctrl_pelvis"]
        sfx = self.limb[-1]
        is_arm = self.limb.startswith("arm")

        if is_arm:
            if self.to_ik:
                # Match IK hand & elbow pole to current DEF arm pose, then switch to IK!
                hand_m = pb[f"hand_{sfx}"].matrix.copy()
                el_h = pb[f"lowerarm_{sfx}"].head.copy()
                sh_h = pb[f"upperarm_{sfx}"].head.copy()
                wr_h = pb[f"hand_{sfx}"].head.copy()
                mid = (sh_h + wr_h) * 0.5
                pole_dir = el_h - mid
                if pole_dir.length < 1e-4:
                    pole_dir = Vector((0.0, 1.0, 0.0))
                pole_pos = el_h + pole_dir.normalized() * 0.40
                _set_bone_world_matrix(arm, f"ctrl_hand_ik_{sfx}", hand_m)
                pm = pb[f"ctrl_elbow_pole_{sfx}"].matrix.copy()
                pm.translation = pole_pos
                _set_bone_world_matrix(arm, f"ctrl_elbow_pole_{sfx}", pm)
                cp[f"ik_fk_arm_{sfx}"] = 1.0
            else:
                # Match FK chain to current DEF arm pose, then switch to FK!
                u_m = pb[f"upperarm_{sfx}"].matrix.copy()
                l_m = pb[f"lowerarm_{sfx}"].matrix.copy()
                h_m = pb[f"hand_{sfx}"].matrix.copy()
                _set_bone_world_matrix(arm, f"ctrl_upperarm_fk_{sfx}", u_m)
                _set_bone_world_matrix(arm, f"ctrl_lowerarm_fk_{sfx}", l_m)
                _set_bone_world_matrix(arm, f"ctrl_hand_fk_{sfx}", h_m)
                cp[f"ik_fk_arm_{sfx}"] = 0.0
        else:
            if self.to_ik:
                # Match IK foot & knee pole to current DEF leg pose
                pb[f"ctrl_foot_roll_{sfx}"].rotation_euler = (0.0, 0.0, 0.0)
                foot_h = pb[f"foot_{sfx}"].head.copy()
                foot_m = pb[f"foot_{sfx}"].matrix.copy()
                target_m = foot_m.copy()
                target_m.translation = Vector((foot_h.x, foot_h.y, max(0.0, foot_h.z - 0.090)))
                _set_bone_world_matrix(arm, f"ctrl_foot_ik_{sfx}", target_m)
                kn_h = pb[f"calf_{sfx}"].head.copy()
                hp_h = pb[f"thigh_{sfx}"].head.copy()
                mid = (hp_h + foot_h) * 0.5
                pdir = kn_h - mid
                if pdir.length < 1e-4:
                    pdir = Vector((0.0, -1.0, 0.0))
                pm = pb[f"ctrl_knee_pole_{sfx}"].matrix.copy()
                pm.translation = kn_h + pdir.normalized() * 0.48
                _set_bone_world_matrix(arm, f"ctrl_knee_pole_{sfx}", pm)
                cp[f"ik_fk_leg_{sfx}"] = 1.0
            else:
                t_m = pb[f"thigh_{sfx}"].matrix.copy()
                c_m = pb[f"calf_{sfx}"].matrix.copy()
                f_m = pb[f"foot_{sfx}"].matrix.copy()
                b_m = pb[f"ball_{sfx}"].matrix.copy()
                _set_bone_world_matrix(arm, f"ctrl_thigh_fk_{sfx}", t_m)
                _set_bone_world_matrix(arm, f"ctrl_calf_fk_{sfx}", c_m)
                _set_bone_world_matrix(arm, f"ctrl_foot_fk_{sfx}", f_m)
                _set_bone_world_matrix(arm, f"ctrl_ball_fk_{sfx}", b_m)
                cp[f"ik_fk_leg_{sfx}"] = 0.0
        context.view_layer.update()
        return {"FINISHED"}


class MORPHRIG_OT_ApplyExpression(bpy.types.Operator):
    bl_idname = "morphrig.apply_expression"
    bl_label = "Apply Expression"
    bl_options = {"REGISTER", "UNDO"}

    preset: bpy.props.StringProperty(default="neutral")

    def execute(self, context):
        vals = EXPRESSION_PRESETS.get(self.preset, {})
        for ob in _get_lod_meshes():
            if not ob.data.shape_keys:
                continue
            for kb in ob.data.shape_keys.key_blocks:
                if kb.name == "Basis" or kb.name.startswith("corr_"):
                    continue
                kb.value = float(vals.get(kb.name, 0.0))
        context.view_layer.update()
        return {"FINISHED"}


class MORPHRIG_OT_SwitchTeam(bpy.types.Operator):
    bl_idname = "morphrig.switch_team"
    bl_label = "Switch Team Accent"
    bl_options = {"REGISTER", "UNDO"}

    variant: bpy.props.StringProperty(default="A")

    def execute(self, context):
        mat_a = bpy.data.materials.get("MI_Operative_TeamAccent")
        mat_b = bpy.data.materials.get("MI_Operative_TeamAccent_B")
        target = mat_a if self.variant == "A" else mat_b
        if not target:
            return {"CANCELLED"}
        for ob in _get_lod_meshes():
            if len(ob.data.materials) >= 7:
                ob.data.materials[6] = target
        return {"FINISHED"}


class MORPHRIG_PT_MainPanel(bpy.types.Panel):
    bl_label = "MorphRig Operative"
    bl_idname = "MORPHRIG_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MorphRig"

    def draw(self, context):
        layout = self.layout
        arm = _get_armature()
        layout.operator("morphrig.reset_pose", icon="LOOP_BACK")

        row = layout.row(align=True)
        op_a = row.operator("morphrig.switch_team", text="Team A (Cyan/Chevron)")
        op_a.variant = "A"
        op_b = row.operator("morphrig.switch_team", text="Team B (Amber/Hex)")
        op_b.variant = "B"

        if arm and "ctrl_pelvis" in arm.pose.bones:
            cp = arm.pose.bones["ctrl_pelvis"]
            box = layout.box()
            box.label(text="IK / FK Controls & Pose Matching", icon="ARMATURE_DATA")
            for limb, label in [("arm_l", "Arm L"), ("arm_r", "Arm R"), ("leg_l", "Leg L"), ("leg_r", "Leg R")]:
                r = box.row(align=True)
                r.prop(cp, f'["ik_fk_{limb}"]', text=label, slider=True)
                o1 = r.operator("morphrig.snap_ikfk", text="->IK")
                o1.limb = limb; o1.to_ik = True
                o2 = r.operator("morphrig.snap_ikfk", text="->FK")
                o2.limb = limb; o2.to_ik = False

            box2 = layout.box()
            box2.label(text="Hands, Look-At & Props", icon="HAND")
            for pname in ("hand_curl_l", "hand_spread_l", "hand_curl_r", "hand_spread_r",
                          "look_at_eyes", "look_at_head", "blade_extend",
                          "cell_attach_emitter", "cell_attach_hand_l",
                          "beacon_attach_hip", "beacon_attach_hand_l"):
                if pname in cp:
                    box2.prop(cp, f'["{pname}"]', slider=True)

        box3 = layout.box()
        box3.label(text="Facial Expression Presets", icon="SHAPEKEY_DATA")
        grid = box3.grid_flow(columns=2, align=True)
        for pkey in EXPRESSION_PRESETS.keys():
            op = grid.operator("morphrig.apply_expression", text=pkey.replace("_", " ").title())
            op.preset = pkey

        lod0 = bpy.data.objects.get("Operative_LOD0")
        if lod0 and lod0.data.shape_keys:
            box4 = layout.box()
            box4.label(text="Visemes", icon="SPEAKER")
            for vn in VISEMES:
                kb = lod0.data.shape_keys.key_blocks.get(vn)
                if kb:
                    box4.prop(kb, "value", text=vn, slider=True)


CLASSES = (
    MORPHRIG_OT_ResetPose,
    MORPHRIG_OT_SnapIKFK,
    MORPHRIG_OT_ApplyExpression,
    MORPHRIG_OT_SwitchTeam,
    MORPHRIG_PT_MainPanel,
)


def register():
    for cls in CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception:
            pass


def unregister():
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


if __name__ == "__main__":
    register()
