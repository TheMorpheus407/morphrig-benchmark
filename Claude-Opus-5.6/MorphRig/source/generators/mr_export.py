"""MORPHRIG - FBX export helpers (inside Blender).

The .blend works in metres.  For export a temporary copy is made in centimetres (scene unit 0.01) so that every node in
the FBX has scale 1 and Unreal imports a 180 cm character with import scale 1.0 and no root scale.
"""
import bpy, math, json
import numpy as np
from mathutils import Matrix, Vector, Quaternion

def cm_skeleton(src, coll):
    """copy of the export armature with 100x bone coordinates"""
    a = src.data.copy(); a.name = 'Operative_Export'; o = bpy.data.objects.new('Armature', a); coll.objects.link(o); bpy.context.view_layer.objects.active = o
    for x in bpy.context.selected_objects: x.select_set(False)
    o.select_set(True); bpy.ops.object.mode_set(mode='EDIT')
    M = {b.name: (b.head.copy(), b.tail.copy(), b.matrix.to_3x3() @ Vector((0, 0, 1))) for b in a.edit_bones}
    for b in a.edit_bones: h, t, z = M[b.name]; b.head = h * 100; b.tail = t * 100; b.align_roll(z)
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in o.pose.bones: pb.rotation_mode = 'QUATERNION'
    return o

def cm_mesh(src, arm, coll, keep_shapes=True):
    me = src.data.copy(); o = bpy.data.objects.new(src.name, me); coll.objects.link(o); n = len(me.vertices); P = np.empty(n * 3, np.float32); me.vertices.foreach_get('co', P); cn = np.empty(len(me.loops) * 3, np.float32); me.corner_normals.foreach_get('vector', cn)
    if me.shape_keys:
        if keep_shapes:
            for k in me.shape_keys.key_blocks:
                Q = np.empty(n * 3, np.float32); k.data.foreach_get('co', Q); k.data.foreach_set('co', Q * 100); k.value = 0
            if me.shape_keys.animation_data: me.shape_keys.animation_data_clear()
        else: o.shape_key_clear()
    me.vertices.foreach_set('co', P * 100); me.update(); me.normals_split_custom_set(cn.reshape(-1, 3).tolist())
    for g in src.vertex_groups:
        if g.name not in o.vertex_groups: o.vertex_groups.new(name=g.name)
    m = o.modifiers.new('Armature', 'ARMATURE'); m.object = arm; o.parent = arm; return o

FBX = dict(use_selection=True, global_scale=1.0, apply_unit_scale=True, apply_scale_options='FBX_SCALE_NONE', use_space_transform=True, bake_space_transform=False, axis_forward='-Z', axis_up='Y', add_leaf_bones=False, primary_bone_axis='Y', secondary_bone_axis='X', use_armature_deform_only=True, armature_nodetype='NULL', mesh_smooth_type='FACE', use_mesh_modifiers=False, use_triangles=False, path_mode='STRIP', embed_textures=False)

def select(obs):
    for o in bpy.context.scene.objects: o.select_set(False)
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]

def export_mesh(path, objs): select(objs); bpy.ops.export_scene.fbx(filepath=path, object_types={'ARMATURE', 'MESH'}, bake_anim=False, **FBX)

def export_anim(path, objs, f0, f1, fps=30):
    sc = bpy.context.scene; sc.render.fps = fps; sc.render.fps_base = 1.0; sc.frame_start, sc.frame_end = int(f0), int(f1); select(objs)
    bpy.ops.export_scene.fbx(filepath=path, object_types={'ARMATURE', 'MESH'}, bake_anim=True, bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False, bake_anim_force_startend_keying=True, bake_anim_step=1.0, bake_anim_simplify_factor=0.0, **FBX)
