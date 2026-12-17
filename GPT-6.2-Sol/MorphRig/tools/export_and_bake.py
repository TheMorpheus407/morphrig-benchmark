"""Build the editable Operative, or rebake actions/LODs from the saved scene."""

import argparse
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
from mathutils import Matrix, Quaternion

PROJECT = Path(__file__).resolve().parents[1]
GENERATORS = PROJECT / 'source/generators'
sys.path.insert(0, str(GENERATORS))
from model import make_body, unwrap_body
from rig import build_rig, write_skeleton
from surfaces import PALETTE, TEAM_B, build_materials, generate_maps


def args():
    parser = argparse.ArgumentParser()
    parser.add_argument('--geometry-only', action='store_true', help='Build source and mesh FBXs before motion authoring.')
    parser.add_argument('--rebake', action='store_true', help='Export meshes and evaluated actions from current Operative.blend.')
    parser.add_argument('--skip-mesh', action='store_true', help='Bake actions from the saved project only.')
    parser.add_argument('--skip-animation', action='store_true', help='Author source but skip animation FBXs.')
    parser.add_argument('--preview', action='store_true', help='Build a temporary LOD0 source without face dependency.')
    parser.add_argument('--props-only', action='store_true', help='Export separate reusable equipped props.')
    return parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])


def collection(parent, name):
    new = bpy.data.collections.new(name)
    parent.children.link(new)
    return new


def reveal_geometry():
    layers = bpy.context.view_layer.layer_collection.children
    for lod in range(3):
        layer = layers.get(f'LOD{lod} · Operative')
        if layer:
            layer.hide_viewport = False
            layer.collection.hide_render = False


def for_editing():
    layers = bpy.context.view_layer.layer_collection.children
    for lod in (1, 2):
        layer = layers.get(f'LOD{lod} · Operative')
        if layer:
            layer.hide_viewport = True
            layer.collection.hide_render = True


def preview_setup(scene):
    scene.render.fps = 30
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'METERS'
    scene.unit_settings.scale_length = 1.0
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.view_settings.view_transform = 'AgX'
    scene.world = bpy.data.worlds.new('Inspection World')
    scene.world.color = (.16, .17, .19)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != 'VIEW_3D':
                continue
            space = area.spaces.active
            space.region_3d.view_rotation = Quaternion((.702,.685,.136,.138)).normalized()
            space.region_3d.view_location = (0,0,.92)
            space.region_3d.view_distance = 2.85
            space.region_3d.view_perspective = 'PERSP'
            space.clip_end = 80
            space.shading.color_type = 'MATERIAL'
            space.shading.light = 'STUDIO'
            space.overlay.show_relationship_lines = False
            space.overlay.show_cursor = False
            space.overlay.show_floor = False
            space.overlay.show_axis_x = False
            space.overlay.show_axis_y = False


def report_details(lods, rig):
    recorded = []
    body_materials = set()
    for index, parts in enumerate(lods):
        triangles = 0
        influences = 0
        lod_materials = set()
        for obj in parts:
            if obj.get('team_icon'):
                continue
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            lod_materials.update(mat.name for mat in obj.data.materials)
            influences = max(influences, max((sum(g.weight > 1e-6 for g in v.groups) for v in obj.data.vertices), default=0))
        body_materials.update(lod_materials)
        recorded.append(dict(index=index, triangles=triangles, material_slots=sorted(lod_materials), max_effective_influences=influences))
    textures = []
    for path in sorted((PROJECT / 'source/textures').glob('*.png')):
        image = bpy.data.images.load(str(path), check_existing=False)
        width, height = image.size
        textures.append(dict(file=f'source/textures/{path.name}', width=width, height=height,
                             rgba8_full_mip_estimate_bytes=round(width*height*4*4/3)))
        bpy.data.images.remove(image)
    data = dict(
        lods=recorded, material_slot_count=len(body_materials), materials={
            name:{'base_color_srgb': list(rgb), 'roughness':rough, 'metallic':metal}
            for name, (rgb, rough, metal) in PALETTE.items() if name in body_materials},
        team_variants={'lagoon': list(PALETTE['accent'][0]), 'signal_amber': list(TEAM_B), 'secondary_icon': 'two-stroke lagoon outline / three-stripe amber option'},
        texture_maps=textures, rgba8_full_mip_memory_estimate_bytes=sum(t['rgba8_full_mip_estimate_bytes'] for t in textures),
        deformation_bones=sum(bone.use_deform for bone in rig.data.bones), source_height_m=1.8,
        uv_channels=['UVMap (packed edit/bake islands)', 'DetailUV (repeat coordinates for tailor-knit and ceramic detail)'],
    )
    (PROJECT/'docs/material_and_lod_report.json').write_text(json.dumps(data, indent=2)+'\n')


def pick(rig, objects=()):
    bpy.ops.object.select_all(action='DESELECT')
    rig.hide_set(False)
    rig.select_set(True)
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig


def write_fbx(filename, **settings):
    with TemporaryDirectory(prefix='.fbx-', dir=filename.parent) as work:
        staged = Path(work) / filename.name
        bpy.ops.export_scene.fbx(filepath=str(staged), **settings)
        staged.replace(filename)


def export(rig, filename, animate=False):
    temporary_name = rig.name
    rig.name = 'Armature'
    try:
        write_fbx(
            filename, use_selection=True,
            object_types={'ARMATURE'} if animate else {'ARMATURE','MESH'},
            use_mesh_modifiers=animate, apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS',
            axis_forward='-Y', axis_up='Z', armature_nodetype='NULL',
            add_leaf_bones=False, use_armature_deform_only=True, mesh_smooth_type='FACE',
            bake_anim=animate, bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
            bake_anim_use_all_actions=False, bake_anim_force_startend_keying=True,
            bake_anim_step=1.0, bake_anim_simplify_factor=0.0,
            use_custom_props=False, path_mode='STRIP',
        )
    finally:
        rig.name = temporary_name


def _clear_pose(rig):
    rig.animation_data.action = None
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def export_meshes(rig, lods, preview=False):
    _clear_pose(rig)
    for index, parts in enumerate(lods):
        part_selection = [obj for obj in parts if not obj.get('team_icon')]
        pick(rig, part_selection)
        suffix = f'_LOD{index}' if index else ''
        filename=PROJECT / ('.work' if preview else 'export') / f'Operative{suffix}.fbx'
        export(rig, filename)


def export_props(rig, parts):
    for name, attachment in (('Beacon', 'prop_beacon'), ('Cell', 'prop_cell')):
        anchor = rig.data.bones[attachment].head_local
        copies = []
        bpy.ops.object.select_all(action='DESELECT')
        for original in parts:
            if not original.name.startswith(name + ' /'):
                continue
            obj = bpy.data.objects.new(original.name + ' export', original.data.copy())
            bpy.context.scene.collection.objects.link(obj)
            obj.data.transform(Matrix.Translation(-anchor))
            obj.select_set(True)
            copies.append(obj)
        bpy.context.view_layer.objects.active = copies[0]
        bpy.ops.object.join()
        merged = bpy.context.view_layer.objects.active
        merged.name = name
        write_fbx(
            PROJECT / 'export' / f'{name}.fbx', use_selection=True,
            object_types={'MESH'}, apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS',
            axis_forward='-Y', axis_up='Z', bake_anim=False, path_mode='STRIP', mesh_smooth_type='FACE',
        )
        bpy.data.objects.remove(merged, do_unlink=True)


def load_action(rig, action):
    rig.animation_data.action = action
    candidates = [slot for slot in action.slots if slot.target_id_type == 'OBJECT']
    if candidates:
        rig.animation_data.action_slot = candidates[0]


def bake_actions(rig):
    source = sorted(bpy.data.actions, key=lambda action: action.name)
    scene = bpy.context.scene
    pick(rig)
    for action in source:
        if not action.name.startswith(('BAKED_', 'face_')):
            continue
        folder = 'face' if action.name.startswith('face_') else 'animations'
        export_name = action.name.removeprefix('BAKED_')
        if not any(slot.target_id_type == 'OBJECT' for slot in action.slots):
            continue
        _clear_pose(rig)
        load_action(rig, action)
        a, b = action.frame_range
        scene.frame_start, scene.frame_end = int(round(a)), max(int(round(a))+1, int(round(b)))
        scene.frame_set(scene.frame_start)
        export(rig, PROJECT / 'export' / folder / f'{export_name}.fbx', animate=True)
    _clear_pose(rig)
    scene.frame_start, scene.frame_end = 1, 97
    scene.frame_set(1)


def save_source(rig, path):
    for_editing()
    pick(rig)
    rig.show_in_front = False
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 97
    bpy.context.scene.frame_set(1)
    rig.animation_data.action = None
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    text = (GENERATORS / 'rig_tools.py')
    if text.exists() and not bpy.data.texts.get('Tessera Rig Tools.py'):
        bpy.data.texts.new('Tessera Rig Tools.py').write(text.read_text())
    if path.name == 'Operative.blend':
        prepare_audio(bpy.context.scene)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, relative_remap=False)


def prepare_audio(scene):
    editor = scene.sequence_editor_create()
    if 'Dialogue · unmute for playback' in editor.strips:
        return
    clip = editor.strips.new_sound(
        'Dialogue · unmute for playback', str(PROJECT / 'source/audio/dialogue.wav'), 1, 1,
    )
    clip.sound.pack()
    clip.sound.filepath = '//audio/dialogue.wav'
    clip.mute = True


def create(opts):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = 'TESSERA / Operative 07'
    preview_setup(scene)
    project_root = scene.collection
    rig_group = collection(project_root, 'Rig · Tessera')
    if not opts.preview:
        import face
    rig = build_rig(rig_group, [] if opts.preview else face.bone_specs())
    rig.animation_data_create()
    generate_maps(PROJECT)
    materials = build_materials(PROJECT)
    lods=[]
    for lod in range(1 if opts.preview else 3):
        group = collection(project_root, f'LOD{lod} · Operative')
        parts = make_body(rig, materials, group, lod)
        unwrap_body(parts)
        if not opts.preview:
            parts.extend(face.build_face(rig, materials, group, lod))
        lods.append(parts)
    if not opts.preview:
        for image in bpy.data.images:
            if image.type=='IMAGE' and image.filepath and 'textures/' in image.filepath.replace('\\','/'):
                filename=Path(bpy.path.abspath(image.filepath)).name
                original=PROJECT/'source/textures'/filename
                if original.is_file():
                    image.filepath=f'//textures/{filename}'
                    if not image.packed_file:
                        image.pack()
        for filename in (PROJECT/'source/textures').glob('*.png'):
            shutil.copy2(filename, PROJECT/'export/textures'/filename.name)
        report_details(lods,rig)
        write_skeleton(rig,PROJECT/'docs/skeleton_and_sockets.json')
    return rig, lods


def main():
    opts = args()
    for subdir in ('source/textures','export/textures','export/animations','export/face','docs','.work'):
        (PROJECT / subdir).mkdir(parents=True, exist_ok=True)
    if opts.props_only:
        if not bpy.data.filepath:
            bpy.ops.wm.open_mainfile(filepath=str(PROJECT/'source/Operative.blend'))
        export_props(bpy.data.objects['OperativeRig'], list(bpy.data.collections['LOD0 · Operative'].objects))
        return
    if opts.rebake:
        if not bpy.data.filepath:
            bpy.ops.wm.open_mainfile(filepath=str(PROJECT/'source/Operative.blend'))
        reveal_geometry()
        rig=bpy.data.objects['OperativeRig']
        lods=[list(bpy.data.collections[f'LOD{i} · Operative'].objects) for i in range(3)]
        if not opts.skip_animation:
            from animation import bake_action
            for entry in json.loads((PROJECT/'docs/animation_manifest.json').read_text())['animations']:
                existing = bpy.data.actions.get(entry['baked_action'])
                if existing:
                    bpy.data.actions.remove(existing)
                bake_action(rig, bpy.data.actions[entry['source_action']], entry['baked_action'])
    else:
        rig, lods = create(opts)
    if not opts.skip_mesh:
        export_meshes(rig,lods,opts.preview)
        if not opts.preview:
            export_props(rig, lods[0])
    if not opts.geometry_only and not opts.preview and not opts.rebake:
        import animation
        import face
        animation.build_actions(rig,PROJECT)
        face.build_face_actions(rig)
    if not opts.rebake:
        save_source(rig, PROJECT/('.work/body_preview.blend' if opts.preview else 'source/Operative.blend'))
    else:
        save_source(rig, Path(bpy.data.filepath))
    if not (opts.geometry_only or opts.preview or opts.skip_animation):
        bake_actions(rig)


if __name__=='__main__':
    main()
