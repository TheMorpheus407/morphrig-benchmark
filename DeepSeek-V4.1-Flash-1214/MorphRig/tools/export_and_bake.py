#!/usr/bin/env python3
"""Bake/export the MORPHRIG Operative production assets from source/Operative.blend.
Run: blender -b --factory-startup -P tools/export_and_bake.py -- <MorphRig_root>
Outputs:
  export/Operative.fbx (+ LOD1/LOD2), export/PowerCell.fbx, export/Beacon.fbx
  export/animations/<ID>.fbx (96 baked clips)
  export/textures/*
  docs/material_and_lod_report.json, docs/skeleton_and_sockets.json
"""
import bpy, os, sys, json, math, shutil, struct, time
from mathutils import Vector, Matrix

ROOT = os.path.abspath(sys.argv[sys.argv.index('--') + 1]) if '--' in sys.argv else os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BLEND = os.path.join(ROOT, 'source', 'Operative.blend')
OUT_EXPORT = os.path.join(ROOT, 'export')
OUT_ANIMS = os.path.join(OUT_EXPORT, 'animations')
OUT_TEX = os.path.join(OUT_EXPORT, 'textures')
DOCS = os.path.join(ROOT, 'docs')


def png_size(path):
    with open(path, 'rb') as f:
        head = f.read(26)
    if head[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    w, h = struct.unpack('>II', head[16:24])
    return w, h


def export_fbx(filepath, obj_types, selection, **kwargs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in selection:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = selection[0]
    bpy.context.view_layer.update()
    opts = dict(
        filepath=filepath, use_selection=True, object_types=obj_types,
        apply_scale_options='FBX_SCALE_UNITS', apply_unit_scale=True,
        add_leaf_bones=False, use_armature_deform_only=True,
        use_mesh_modifiers=False, mesh_smooth_type='FACE',
        path_mode='AUTO', embed_textures=False, use_custom_props=True,
    )
    opts.update(kwargs)
    bpy.ops.export_scene.fbx(**opts)


def make_export_mesh(source_obj, name, prop_copies, collection, rig):
    """Duplicate a LOD mesh and join world-space copies of props skinned to their prop bones."""
    bpy.ops.object.select_all(action='DESELECT')
    source_obj.hide_set(False)
    source_obj.select_set(True)
    bpy.context.view_layer.objects.active = source_obj
    bpy.ops.object.duplicate()
    dup = bpy.context.object
    dup.name = name
    dup.data.name = name + '_mesh'
    # keep/rebuild only the Armature modifier so skinning survives export
    for m in list(dup.modifiers):
        dup.modifiers.remove(m)
    dup.parent = rig
    dup.parent_type = 'OBJECT'
    dup.matrix_parent_inverse = Matrix.Identity(4)
    dup.matrix_world = Matrix.Identity(4)
    amod = dup.modifiers.new('Armature', 'ARMATURE')
    amod.object = rig
    for src, bone_name in prop_copies:
        bpy.ops.object.select_all(action='DESELECT')
        src.hide_set(False)
        src.select_set(True)
        bpy.context.view_layer.objects.active = src
        bpy.ops.object.duplicate()
        pc = bpy.context.object
        mw = pc.matrix_world.copy()
        pc.parent = None
        pc.matrix_world = mw
        bpy.ops.object.select_all(action='DESELECT')
        pc.select_set(True); bpy.context.view_layer.objects.active = pc
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if pc.data.shape_keys is None:
            pc.shape_key_add(name='Basis')
        # clear existing groups and weight all to prop bone
        for vg in list(pc.vertex_groups):
            pc.vertex_groups.remove(vg)
        vg = pc.vertex_groups.new(name=bone_name)
        vg.add(list(range(len(pc.data.vertices))), 1.0, 'REPLACE')
        # join into dup
        bpy.ops.object.select_all(action='DESELECT')
        pc.select_set(True); dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        bpy.ops.object.join()
    dup.parent = rig
    dup.parent_type = 'OBJECT'
    dup.matrix_parent_inverse = Matrix.Identity(4)
    dup.matrix_world = Matrix.Identity(4)
    return dup


def main():
    t0 = time.time()
    os.makedirs(OUT_ANIMS, exist_ok=True)
    os.makedirs(OUT_TEX, exist_ok=True)
    os.makedirs(DOCS, exist_ok=True)
    # copy textures
    src_tex = os.path.join(ROOT, 'source', 'textures')
    for fn in sorted(os.listdir(src_tex)):
        if fn.lower().endswith('.png'):
            shutil.copy2(os.path.join(src_tex, fn), os.path.join(OUT_TEX, fn))
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    sc = bpy.context.scene
    rig = bpy.data.objects['Operative_Rig']
    # Always export from neutral control state (FK, scale 1, look-at off) so
    # interactive rig settings left in the .blend cannot alter baked clips.
    for k, v in {'ik_arm_L': 0.0, 'ik_arm_R': 0.0, 'ik_leg_L': 0.0, 'ik_leg_R': 0.0,
                 'global_scale': 1.0, 'lookat_weight': 0.0, 'eye_lookat': 0.0,
                 'twist_correction': 0.0, 'secondary_strength': 1.0}.items():
        rig[k] = v
    lod0 = bpy.data.objects['Operative_LOD0']
    lod1 = bpy.data.objects['Operative_LOD1']
    lod2 = bpy.data.objects['Operative_LOD2']
    cell = bpy.data.objects['PowerCell']
    beacon = bpy.data.objects['Beacon']
    with open(os.path.join(DOCS, 'animation_manifest.json')) as f:
        manifest = json.load(f)
    entries = manifest['entries']

    # Ensure clean rest state for static exports
    if rig.animation_data:
        rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)
    sc.frame_set(1)
    bpy.context.view_layer.update()

    # temp collection for export meshes
    exp_col = bpy.data.collections.new('EXPORT_TMP')
    sc.collection.children.link(exp_col)
    prop_copies = [(cell, 'prop_cell'), (beacon, 'prop_beacon')]
    # Export separate static props first (local coords at origin)
    for prop, pname in ((cell, 'PowerCell'), (beacon, 'Beacon')):
        bpy.ops.object.select_all(action='DESELECT')
        prop.hide_set(False)
        prop.select_set(True)
        bpy.context.view_layer.objects.active = prop
        bpy.ops.object.duplicate()
        pc = bpy.context.object
        pc.name = 'EXPORT_' + pname
        mw = pc.matrix_world.copy()
        pc.parent = None
        pc.matrix_world = Matrix.Identity(4)  # mesh local coords, centered/base at origin
        pc.data = pc.data.copy()
        pc.hide_set(False)
        export_fbx(os.path.join(OUT_EXPORT, pname + '.fbx'), {'MESH'}, [pc], bake_anim=False,
                   apply_scale_options='FBX_SCALE_UNITS')
        bpy.data.objects.remove(pc, do_unlink=True)
        prop.hide_set(True)

    # Character LOD export meshes (LOD0 + props skinned)
    exp_mesh0 = make_export_mesh(lod0, 'Operative', prop_copies, exp_col, rig)
    exp_col.objects.link(exp_mesh0) if exp_mesh0.name not in exp_col.objects else None
    exp_mesh1 = make_export_mesh(lod1, 'Operative_LOD1', prop_copies, exp_col, rig)
    exp_col.objects.link(exp_mesh1) if exp_mesh1.name not in exp_col.objects else None
    exp_mesh2 = make_export_mesh(lod2, 'Operative_LOD2', prop_copies, exp_col, rig)
    exp_col.objects.link(exp_mesh2) if exp_mesh2.name not in exp_col.objects else None
    # hide original lod objects to avoid accidental export
    for o in (lod0, lod1, lod2):
        o.hide_set(True)
    for em, fname in ((exp_mesh0, 'Operative.fbx'), (exp_mesh1, 'Operative_LOD1.fbx'), (exp_mesh2, 'Operative_LOD2.fbx')):
        export_fbx(os.path.join(OUT_EXPORT, fname), {'ARMATURE', 'MESH'}, [rig, em], bake_anim=False,
                   apply_scale_options='FBX_SCALE_UNITS')
    # collect export stats before deleting temp meshes
    lod_stats = []
    for idx, em in enumerate((exp_mesh0, exp_mesh1, exp_mesh2)):
        me = em.data
        tris = sum(max(0, len(p.vertices) - 2) for p in me.polygons)
        verts = len(me.vertices)
        # max influences
        max_infl = 0
        for v in me.vertices:
            n = sum(1 for g in v.groups if g.weight > 1e-5)
            max_infl = max(max_infl, n)
        lod_stats.append({'lod': idx, 'export_mesh': em.name, 'vertices': verts, 'triangles': tris,
                          'material_slots': [m.name for m in me.materials], 'max_bone_influences': max_infl,
                          'shape_keys': len(me.shape_keys.key_blocks) if me.shape_keys else 0})
    # delete temp export meshes
    for em in (exp_mesh0, exp_mesh1, exp_mesh2):
        bpy.data.objects.remove(em, do_unlink=True)
    bpy.data.collections.remove(exp_col)
    for o in (lod0, lod1, lod2):
        o.hide_set(False)

    # Animation export (armature only, baked)
    for i, e in enumerate(entries):
        cid = e['id']
        act = bpy.data.actions[cid]
        rig.animation_data_create()
        rig.animation_data.action = act
        try:
            rig.animation_data.action_slot = act.slots[0]
        except Exception:
            pass
        sc.frame_start = int(e['frame_start'])
        sc.frame_end = int(e['frame_end'])
        sc.frame_set(int(e['frame_start']))
        out = os.path.join(OUT_ANIMS, cid + '.fbx')
        export_fbx(out, {'ARMATURE'}, [rig], bake_anim=True,
                   bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
                   bake_anim_use_all_actions=False, bake_anim_force_startend_keying=True,
                   bake_anim_step=1.0, bake_anim_simplify_factor=0.0)
        e['export_file'] = f'export/animations/{cid}.fbx'
        if (i + 1) % 16 == 0:
            print('[export] animations %d/%d t=%.1fs' % (i + 1, len(entries), time.time() - t0))
    # restore reference action in memory (not saving blend)
    rig.animation_data.action = bpy.data.actions['idle_relaxed']

    # ---------- reports ----------
    tex_files = []
    total_tex_bytes = 0
    for fn in sorted(os.listdir(OUT_TEX)):
        if not fn.lower().endswith('.png'):
            continue
        p = os.path.join(OUT_TEX, fn)
        wh = png_size(p)
        w, h = wh if wh else (0, 0)
        mip = int(w * h * 4 * 1.3334) if w else 0
        total_tex_bytes += mip
        tex_files.append({'file': f'export/textures/{fn}', 'width': w, 'height': h,
                          'format': 'PNG RGBA8/RGB8', 'disk_bytes': os.path.getsize(p),
                          'estimated_compressed_mip_bytes_uncompressed_rgba8': mip})
    mats = [m.name for m in lod0.data.materials]
    material_report = {
        'blender': bpy.app.version_string,
        'character_total_material_slots': len(mats),
        'material_slots_lod0': mats,
        'material_variants': ['M_Accent_Cyan', 'M_Accent_Amber'],
        'team_accent_secondary_indicator': 'HUD team badge/icon outline (diamond for Cyan, chevron/ring for Amber) + optional custom-depth outline; colour alone is not the only cue.',
        'lod_stats': lod_stats,
        'lod_limits': {'LOD0': 80000, 'LOD1': 40000, 'LOD2': 20000},
        'texture_max_dimension': max(max(t['width'], t['height']) for t in tex_files) if tex_files else 0,
        'textures': tex_files,
        'texture_memory_estimate_bytes': total_tex_bytes,
        'texture_memory_estimate_mib': round(total_tex_bytes / (1024 * 1024), 2),
        'deformation_bone_count': sum(1 for b in rig.data.bones if b.use_deform),
        'total_bones_including_controls': len(rig.data.bones),
        'height_m': 1.80,
        'source_units': 'meters (Blender unit scale 1.0); Unreal import centimeters via standard FBX unit conversion, verified 180 cm bounds, no manual scale repair',
        'forward_up_convention': 'Blender: -Y forward, +Z up, +X character-left. FBX/Unreal import: +Y forward (bounds-verified), +Z up, cm units; showcase actor rotates mesh component yaw -90 deg so actor forward is standard Unreal +X.',
        'shape_keys': [kb.name for kb in lod0.data.shape_keys.key_blocks if kb.name != 'Basis'],
        'face_deformation': 'hybrid: jaw and eye bones plus 41 facial/viseme morph targets',
        'fps': 30,
        'animation_entry_count': len(entries),
    }
    with open(os.path.join(DOCS, 'material_and_lod_report.json'), 'w') as f:
        json.dump(material_report, f, indent=2)

    # skeleton & sockets
    bone_entries = []
    for b in rig.data.bones:
        bone_entries.append({
            'name': b.name,
            'parent': b.parent.name if b.parent else None,
            'use_deform': bool(b.use_deform),
            'head_m': [round(x, 5) for x in b.head_local],
            'tail_m': [round(x, 5) for x in b.tail_local],
            'length_m': round(b.length, 5),
            'connected': bool(b.use_connect),
        })
    # clamp sockets => helper coordinates
    def bone_pt(name, frac=0.0):
        b = rig.data.bones[name]
        p = b.head_local.lerp(b.tail_local, frac)
        return [round(p.x, 4), round(p.y, 4), round(p.z, 4)]
    def ue_pt(p):
        return [round(p[0] * 100, 2), round(-p[1] * 100, 2), round(p[2] * 100, 2)]  # Blender x,y,z -> UE x,-y,z cm
    sockets = {
        'hand_R': {'bone': 'hand.R', 'location_blender_m': bone_pt('hand.R', 0.55), 'location_ue_cm': ue_pt(bone_pt('hand.R', 0.55)), 'axes': 'bone local: +Y along hand, palm inward'},
        'hand_L': {'bone': 'hand.L', 'location_blender_m': bone_pt('hand.L', 0.55), 'location_ue_cm': ue_pt(bone_pt('hand.L', 0.55)), 'axes': 'bone local: +Y along cyber hand'},
        'emitter_muzzle': {'bone': 'emitter.L', 'location_blender_m': bone_pt('emitter.L', 1.0), 'location_ue_cm': ue_pt(bone_pt('emitter.L', 1.0)), 'direction': 'forearm/hand direction (Blender -Z near wrist at rest)'},
        'blade_base': {'bone': 'blade.L', 'location_blender_m': bone_pt('blade.L', 0.0), 'location_ue_cm': ue_pt(bone_pt('blade.L', 0.0))},
        'blade_tip': {'bone': 'blade.L', 'location_blender_m': bone_pt('blade.L', 1.0), 'location_ue_cm': ue_pt(bone_pt('blade.L', 1.0)), 'extended_tip_blender_m': [0.303, 0.0, 0.66]},
        'cell_slot': {'bone': 'prop_cell', 'location_blender_m': bone_pt('prop_cell', 0.5), 'location_ue_cm': ue_pt(bone_pt('prop_cell', 0.5))},
        'beacon_stow': {'bone': 'prop_beacon', 'location_blender_m': [0.185, 0.095, 1.015], 'location_ue_cm': ue_pt([0.185, 0.095, 1.015])},
        'head_look': {'bone': 'head', 'location_blender_m': bone_pt('head', 0.5), 'location_ue_cm': ue_pt(bone_pt('head', 0.5))},
        'eye_L': {'bone': 'eye.L', 'location_blender_m': bone_pt('eye.L', 0.0), 'location_ue_cm': ue_pt(bone_pt('eye.L', 0.0))},
        'eye_R': {'bone': 'eye.R', 'location_blender_m': bone_pt('eye.R', 0.0), 'location_ue_cm': ue_pt(bone_pt('eye.R', 0.0))},
        'effect_root': {'bone': 'root', 'location_blender_m': [0, 0, 0], 'location_ue_cm': [0, 0, 0]},
        'foot_L': {'bone': 'foot.L', 'location_blender_m': bone_pt('foot.L', 0.0), 'location_ue_cm': ue_pt(bone_pt('foot.L', 0.0))},
        'foot_R': {'bone': 'foot.R', 'location_blender_m': bone_pt('foot.R', 0.0), 'location_ue_cm': ue_pt(bone_pt('foot.R', 0.0))},
    }
    skel_doc = {
        'units': {'source': 'meters', 'unreal': 'centimeters', 'fbx_export_scale': 'FBX_SCALE_UNITS'},
        'coordinate_conventions': {
            'blender': 'Z up, character faces -Y, character-left +X, right-handed',
            'unreal_import': 'Z up, character faces +Y after FBX import (verified from bounds), X mirrors Blender X, Y = -Blender Y, cm = 100*m',
            'showcase_actor': 'mesh component is rotated -90 deg yaw in the actor so actor forward is Unreal +X',
        },
        'root_bone': 'root',
        'bone_count_total_in_file': len(bone_entries),
        'deform_bone_count': sum(1 for b in bone_entries if b['use_deform']),
        'root_motion_bone': 'root',
        'skeleton_hierarchy': bone_entries,
        'sockets': sockets,
        'prop_attachment': {
            'PowerCell': 'skinned to prop_cell bone in export mesh; separate export/PowerCell.fbx has origin at cell centre, long axis +Z',
            'Beacon': 'skinned to prop_beacon bone in export mesh; separate export/Beacon.fbx origin at base centre, +Z up',
        },
        'emitter_muzzle_bone': 'emitter.L',
        'blade_bone': 'blade.L',
        'blade_extension_axis': 'local +Y of blade.L (0.21 m typical extension)',
    }
    with open(os.path.join(DOCS, 'skeleton_and_sockets.json'), 'w') as f:
        json.dump(skel_doc, f, indent=2)
    # rewrite manifest with export info
    with open(os.path.join(DOCS, 'animation_manifest.json'), 'w') as f:
        json.dump(manifest, f, indent=2)
    print('[export] DONE in %.1fs; LODs %s; anims %d; textures %d' % (
        time.time() - t0, [(x['lod'], x['triangles']) for x in lod_stats], len(entries), len(tex_files)))


if __name__ == '__main__':
    main()
