"""Tessera's meter-scale deformation hierarchy and interactive Blender controls."""

import json
import math
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

SIDES = {'L': 1, 'R': -1}
FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')


def fingers(side):
    sign = SIDES[side]
    wrist = Vector((sign * .474, -.018, .994))
    along = Vector((sign * .416, -.04, -.909)).normalized()
    across = Vector((0, -1, .044)).normalized()
    knuckles = []
    for name, spread, advance, lengths, fan in (
        ('thumb', .028, .018, (.025, .023, .021), .61),
        ('index', .025, .063, (.030, .021, .019), .08),
        ('middle', .007, .072, (.033, .023, .019), .01),
        ('ring', -.012, .067, (.030, .022, .017), -.06),
        ('pinky', -.027, .055, (.025, .017, .016), -.19),
    ):
        start = wrist + along * advance + across * spread
        heading = (along + across * fan).normalized()
        points = [start]
        for length in lengths:
            points.append(points[-1] + heading * length)
        knuckles.append((name, points))
    return knuckles


def base_specs():
    specs = [
        ('root', (0, 0, 0), (0, 0, .20), None),
        ('pelvis', (0, .014, .914), (0, .012, 1.022), 'root'),
        ('spine_01', (0, .012, 1.022), (0, .019, 1.133), 'pelvis'),
        ('spine_02', (0, .019, 1.133), (0, .024, 1.275), 'spine_01'),
        ('chest', (0, .024, 1.275), (0, .012, 1.414), 'spine_02'),
        ('neck', (0, .012, 1.414), (0, .009, 1.524), 'chest'),
        ('head', (0, .009, 1.524), (0, .009, 1.716), 'neck'),
        ('cable_01', (.144, .065, 1.137), (.194, .089, 1.074), 'spine_02'),
        ('cable_02', (.194, .089, 1.074), (.192, .075, .978), 'cable_01'),
        ('prop_cell', (-.420, -.063, 1.080), (-.420, -.118, 1.080), 'root'),
        ('prop_beacon', (.125, .104, .980), (.125, .049, .980), 'root'),
        ('emitter_muzzle', (-.485, -.062, .984), (-.512, -.065, .935), 'forearm.R'),
        ('blade_base', (-.460, .036, 1.076), (-.496, .034, 1.001), 'forearm.R'),
        ('blade_tip', (-.555, .032, .876), (-.577, .032, .827), 'blade_base'),
        ('effect_chest', (0, -.118, 1.325), (0, -.176, 1.325), 'chest'),
        ('effect_ground', (0, 0, .012), (0, 0, .072), 'root'),
    ]
    for side, sign in SIDES.items():
        def pt(x, y, z):
            return sign*x, y, z
        shoulder = pt(.201, .004, 1.407)
        elbow = pt(.365, .004, 1.189)
        wrist = pt(.474, -.018, .994)
        palm = pt(.502, -.021, .933)
        hip = pt(.094, .014, .914)
        knee = pt(.110, -.025, .500)
        ankle = pt(.112, .010, .105)
        ball = pt(.112, -.113, .037)
        toe = pt(.112, -.182, .030)
        specs += [
            (f'clavicle.{side}', pt(.043, .010, 1.396), shoulder, 'chest'),
            (f'upper_arm.{side}', shoulder, elbow, f'clavicle.{side}'),
            (f'forearm.{side}', elbow, wrist, f'upper_arm.{side}'),
            (f'hand.{side}', wrist, palm, f'forearm.{side}'),
            (f'thigh.{side}', hip, knee, 'pelvis'),
            (f'shin.{side}', knee, ankle, f'thigh.{side}'),
            (f'foot.{side}', ankle, ball, f'shin.{side}'),
            (f'toe.{side}', ball, toe, f'foot.{side}'),
        ]
        for name, points in fingers(side):
            parent = f'hand.{side}'
            for i, (head, tail) in enumerate(zip(points, points[1:]), 1):
                bone = f'{name}_{i:02d}.{side}'
                specs.append((bone, head, tail, parent))
                parent = bone
    return specs


def _driver(owner, path, rig, host, attribute, expression, index=None):
    fcurve = owner.driver_add(path) if index is None else owner.driver_add(path, index)
    driver = fcurve.driver
    driver.type = 'SCRIPTED'
    driver.expression = expression
    variable = driver.variables.new()
    variable.name = 'v'
    variable.type = 'SINGLE_PROP'
    variable.targets[0].id = rig
    variable.targets[0].data_path = f'pose.bones["{host}"]["{attribute}"]'


def _property(pb, label, value, lower, upper, description):
    pb[label] = value
    pb.id_properties_ui(label).update(min=lower, max=upper, description=description)


def _shape(name, vertices, edges, collection):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, edges, [])
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.hide_render = True
    obj.hide_set(True)
    return obj


def build_rig(collection, face_specs=()):
    armature = bpy.data.armatures.new('Tessera Deformation')
    rig = bpy.data.objects.new('OperativeRig', armature)
    collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    rig.show_in_front = True
    armature.display_type = 'OCTAHEDRAL'
    deform = base_specs() + list(face_specs)
    face_names = {spec[0] for spec in face_specs}
    indexed = {s[0]: s[1:] for s in deform}
    controls = []
    mechanisms = []
    for side, sign in SIDES.items():
        wrist, palm, _ = indexed[f'hand.{side}']
        ankle, ball, _ = indexed[f'foot.{side}']
        knee = indexed[f'shin.{side}'][0]
        elbow = indexed[f'forearm.{side}'][0]
        heel = (ankle[0], .078, .015)
        toe = (ankle[0], -.157, .015)
        controls.extend([
            (f'CTRL_hand.{side}', wrist, palm, 'root'),
            (f'CTRL_elbow.{side}', (elbow[0], .29, elbow[2]), (elbow[0], .29, elbow[2] + .085), 'root'),
            (f'CTRL_foot.{side}', ankle, ball, 'root'),
            (f'CTRL_knee.{side}', (knee[0], -.335, knee[2]), (knee[0], -.335, knee[2] + .10), 'root'),
        ])
        mechanisms.extend([
            (f'MCH_heel.{side}', heel, (heel[0], heel[1], heel[2] + .07), f'CTRL_foot.{side}'),
            (f'MCH_toe.{side}', toe, (toe[0], toe[1], toe[2] + .07), f'MCH_heel.{side}'),
            (f'MCH_ankle.{side}', ankle, ball, f'MCH_toe.{side}'),
        ])
        for finger, points in fingers(side):
            for index, (head, tail) in enumerate(zip(points, points[1:]), 1):
                mechanisms.append((f'MCH_{finger}_{index:02d}.{side}', head, tail, f'hand.{side}'))
        eye = indexed.get(f'eye.{side}')
        if eye:
            eye_head = eye[0]
            controls.append((f'CTRL_eye.{side}', (eye_head[0], -.47, eye_head[2]), (eye_head[0], -.47, eye_head[2] + .047), 'root'))
    controls.append(('CTRL_look', (0, -.46, 1.68), (0, -.46, 1.77), 'root'))
    bpy.ops.object.mode_set(mode='EDIT')
    for name, head, tail, _ in deform + controls + mechanisms:
        bone = armature.edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        bone.use_deform = not name.startswith(('CTRL_', 'MCH_'))
        if 'thumb_' in name or any(f'{finger}_' in name for finger in FINGERS[1:]):
            bone.align_roll(Vector((0, -1, 0)))
        if name in face_names:
            bone.align_roll(Vector((0, 0, 1)))
    for name, _, _, parent in deform + controls + mechanisms:
        if parent:
            armature.edit_bones[name].parent = armature.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')

    display = bpy.data.collections.new('Rig Widgets')
    collection.children.link(display)
    ring = _shape('WGT Ring', [(math.cos(i*math.tau/24), 0, math.sin(i*math.tau/24)) for i in range(24)], [(i, (i+1)%24) for i in range(24)], display)
    prism = _shape('WGT Box', [(x, y, z) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)], [(i, j) for i in range(8) for j in range(i + 1, 8) if (i^j) in (1, 2, 4)], display)
    diamond = _shape('WGT Diamond', [(0,1,0),(1,0,0),(0,0,1),(-1,0,0),(0,0,-1),(0,-1,0)], [(0,i) for i in range(1,5)]+[(5,i) for i in range(1,5)]+[(1,2),(2,3),(3,4),(4,1)], display)
    collections = {label: armature.collections.new(label) for label in ('Core / FK', 'Hand FK', 'Face', 'IK Targets', 'Attachments', 'Mechanisms')}
    for bone in rig.pose.bones:
        name = bone.name
        bone.rotation_mode = 'XYZ'
        if name.startswith('MCH_'):
            group = 'Mechanisms'
        elif name.startswith('CTRL_'):
            group = 'IK Targets'
            bone.custom_shape = diamond if name.startswith(('CTRL_elbow', 'CTRL_knee', 'CTRL_eye')) else prism
            bone.use_custom_shape_bone_size = False
            bone.custom_shape_scale_xyz = (.040, .034, .028) if 'eye' not in name else (.014,)*3
            bone.color.palette = 'THEME04' if name.endswith('.L') else 'THEME03'
        elif name in face_names:
            group = 'Face'
        elif name.partition('_')[0] in FINGERS:
            group = 'Hand FK'
        elif name.startswith(('prop_', 'blade_', 'emitter_', 'effect_')):
            group = 'Attachments'
        else:
            group = 'Core / FK'
            bone.color.palette = 'THEME09'
        collections[group].assign(bone)
    collections['Mechanisms'].is_visible = False
    collections['Attachments'].is_visible = False
    collections['Hand FK'].is_visible = False
    collections['Face'].is_visible = False
    root = rig.pose.bones['root']
    root.custom_shape = ring
    root.use_custom_shape_bone_size = False
    root.custom_shape_scale_xyz = (.27, .27, .27)
    root.color.palette = 'THEME06'
    for side in SIDES:
        for kind, lower, tip, target, pole in (
            ('hand', 'forearm', 'hand', 'CTRL_hand', 'CTRL_elbow'),
            ('foot', 'shin', 'foot', 'MCH_ankle', 'CTRL_knee'),
        ):
            ctrl = f'CTRL_{kind}.{side}'
            _property(rig.pose.bones[ctrl], 'IK', 0.0, 0.0, 1.0, '0 = manual FK; 1 = follow matched target and pole')
            ik = rig.pose.bones[f'{lower}.{side}'].constraints.new('IK')
            ik.name = 'Animator IK'
            ik.target, ik.subtarget = rig, f'{target}.{side}'
            ik.pole_target, ik.pole_subtarget = rig, f'{pole}.{side}'
            ik.chain_count = 2
            ik.use_stretch = False
            _driver(ik, 'influence', rig, ctrl, 'IK', 'v')
            rotation = rig.pose.bones[f'{tip}.{side}'].constraints.new('COPY_ROTATION')
            rotation.name = 'IK target orientation'
            rotation.target, rotation.subtarget = rig, f'{target}.{side}'
            _driver(rotation, 'influence', rig, ctrl, 'IK', 'v')
        foot = f'CTRL_foot.{side}'
        _property(rig.pose.bones[foot], 'Foot Roll', 0.0, -1.0, 1.0, 'Negative rolls on the heel. Positive rolls on the toe.')
        _driver(rig.pose.bones[f'MCH_heel.{side}'], 'rotation_euler', rig, foot, 'Foot Roll', 'min(v,0)*0.58', 0)
        _driver(rig.pose.bones[f'MCH_toe.{side}'], 'rotation_euler', rig, foot, 'Foot Roll', 'max(v,0)*0.95', 0)
        hand = f'CTRL_hand.{side}'
        _property(rig.pose.bones[hand], 'Curl', 0.0, 0.0, 1.0, 'Drive the flexor tendons of the hand')
        _property(rig.pose.bones[hand], 'Spread', 0.0, -1.0, 1.0, 'Fan fingers outward or inward')
        for finger_index, finger in enumerate(FINGERS):
            for index, strength in enumerate((1.02, 1.30, .88), 1):
                bone_name = f'{finger}_{index:02d}.{side}'
                mechanism = rig.pose.bones['MCH_' + bone_name]
                direction = SIDES[side]
                gain = strength * direction * (.55 if finger == 'thumb' else 1)
                _driver(mechanism, 'rotation_euler', rig, hand, 'Curl', f'v*{gain:.5f}', 2)
                if index == 1:
                    spread = (.27, .16, .025, -.13, -.24)[finger_index]
                    _driver(mechanism, 'rotation_euler', rig, hand, 'Spread', f'v*{spread}', 0)
                constraint = rig.pose.bones[bone_name].constraints.new('COPY_ROTATION')
                constraint.name = 'Add hand curl and spread'
                constraint.target, constraint.subtarget = rig, mechanism.name
                constraint.owner_space, constraint.target_space = 'LOCAL', 'LOCAL'
                constraint.mix_mode = 'ADD'
        if f'eye.{side}' in rig.pose.bones:
            eye_ctrl = f'CTRL_eye.{side}'
            _property(rig.pose.bones[eye_ctrl], 'Look', 0.0, 0.0, 1.0, 'Follow independent gaze target')
            constraint = rig.pose.bones[f'eye.{side}'].constraints.new('DAMPED_TRACK')
            constraint.target, constraint.subtarget = rig, eye_ctrl
            constraint.track_axis = 'TRACK_Y'
            _driver(constraint, 'influence', rig, eye_ctrl, 'Look', 'v')
    _property(rig.pose.bones['CTRL_look'], 'Look', 0.0, 0.0, 1.0, 'Follow the head target along the face-forward axis')
    head_look = rig.pose.bones['head'].constraints.new('DAMPED_TRACK')
    head_look.target, head_look.subtarget = rig, 'CTRL_look'
    head_look.track_axis = 'TRACK_Z'
    _driver(head_look, 'influence', rig, 'CTRL_look', 'Look', 'v')
    bpy.context.view_layer.update()
    _calibrate_poles(rig)
    return rig


def _calibrate_poles(rig):
    """Resolve Blender's roll-dependent pole offset in the authored neutral pose."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for side in SIDES:
        for lower, kind in (('forearm', 'hand'), ('shin', 'foot')):
            name = f'{lower}.{side}'
            pb = rig.pose.bones[name]
            ik = pb.constraints['Animator IK']
            goal = pb.bone.head_local.copy()
            ctrl = rig.pose.bones[f'CTRL_{kind}.{side}']
            ctrl['IK'] = 1.0
            rig.update_tag()
            angle, step = 0, math.pi / 8
            for _ in range(3):
                candidates = [angle + index * step for index in range(-8, 9)]
                def score(value):
                    ik.pole_angle = (value + math.pi) % math.tau - math.pi
                    bpy.context.view_layer.update()
                    return (rig.evaluated_get(depsgraph).pose.bones[name].head - goal).length_squared
                angle = min(candidates, key=score)
                step *= .16
            ik.pole_angle = (angle + math.pi) % math.tau - math.pi
            ctrl['IK'] = 0.0
            rig.update_tag()
    bpy.context.view_layer.update()


def bind(obj, rig, weights):
    """Bind mesh vertices from a bone name or a normalized per-vertex map."""
    if isinstance(weights, str):
        group = obj.vertex_groups.new(name=weights)
        group.add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')
    else:
        groups = {}
        for index, influences in enumerate(weights):
            influence_total = sum(influences.values())
            for bone, weight in influences.items():
                if weight <= 0:
                    continue
                if bone not in groups:
                    groups[bone] = obj.vertex_groups.new(name=bone)
                groups[bone].add([index], weight / influence_total, 'REPLACE')
    modifier = obj.modifiers.new('Tessera Deform', 'ARMATURE')
    modifier.object = rig
    modifier.use_deform_preserve_volume = True
    obj.parent = rig


def write_skeleton(rig, filename):
    sockets = {
        'hand_r': 'hand.R', 'hand_l': 'hand.L', 'emitter_muzzle': 'emitter_muzzle',
        'blade_base': 'blade_base', 'blade_tip': 'blade_tip', 'effect_chest': 'effect_chest',
        'effect_ground': 'effect_ground', 'emitter_cell': 'prop_cell', 'beacon': 'prop_beacon',
    }
    data = {
        'blender': {'units': 'meters', 'up': '+Z', 'forward': '-Y', 'character_left': '+X', 'object_scale': [1,1,1]},
        'unreal': {'units': 'centimeters', 'up': '+Z', 'forward': '+X', 'skeleton': '/Game/Operative/Operative_Skeleton',
                   'bone_name_conversion': 'Legacy FBX import replaces periods with underscores.',
                   'mesh_component_scale': [1,1,1], 'import_uniform_scale': 1.0,
                   'fbx_bind_root_scale': [100,100,100],
                   'animation_binding': 'The Unreal import tool restores bind root scale and orientation on animation takes and normalizes dash root travel to 200 cm.'},
        'bind_height_meters': 1.8, 'deform_root': 'root',
        'bones': [
            {'name': bone.name, 'unreal_name': bone.name.replace('.', '_'),
             'parent': bone.parent.name if bone.parent else None,
             'head_m': list(bone.head_local), 'tail_m': list(bone.tail_local)}
            for bone in rig.data.bones if bone.use_deform
        ],
        'sockets': [{'name': name, 'bone': bone, 'unreal_bone': bone.replace('.', '_'),
                     'local_translation': [0,0,0], 'local_rotation_degrees': [0,0,0]} for name,bone in sockets.items()],
    }
    Path(filename).write_text(json.dumps(data, indent=2) + '\n')
