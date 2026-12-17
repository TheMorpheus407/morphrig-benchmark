"""blender -b --factory-startup -P tools/create_source.py"""
import sys
from pathlib import Path
import bpy

ROOT=Path(__file__).resolve().parents[1]
GEN=ROOT/'source/generators'
sys.path.insert(0,str(GEN))
import rig,geometry,motion,studies,rig_ui

def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene;scene.name='Operative'
    scene.unit_settings.system='METRIC';scene.unit_settings.scale_length=1
    scene.render.fps=30
    arm=rig.make_armature()
    arm['expression_library']=(GEN/'expressions.json').read_text()
    arm['clip_picker']='idle_relaxed'
    lods=geometry.build(arm,ROOT)
    for i,meshes in lods.items():
        coll=bpy.data.collections.new('Geometry / LOD '+str(i))
        scene.collection.children.link(coll)
        for ob in meshes:
            for old in list(ob.users_collection):old.objects.unlink(ob)
            coll.objects.link(ob);ob['operative_lod']=int(i)
        coll.hide_render=bool(i);coll.hide_viewport=bool(i)
    studies.create(arm)
    motion.build_actions(arm)
    rig_ui.reset(arm)
    # A muted, packed sound strip lets the rig panel audition the facial take in sync.
    sound=scene.sequence_editor_create().strips.new_sound("Operative dialogue",str(ROOT/'source/audio/dialogue.wav'),1,1)
    sound.sound.pack();sound.sound.filepath='//audio/dialogue.wav';sound.mute=True
    scene.sync_mode='AUDIO_SYNC';scene.render.use_sequencer=False
    rig.document(ROOT/'docs/skeleton_and_sockets.json')
    text=bpy.data.texts.load(str(GEN/'rig_ui.py'),internal=True)
    text.name='Operative rig tools.py';text.use_module=True
    notes=bpy.data.texts.new('Read me')
    notes.write('OPERATIVE / CONTROL RIG\n\nUse the Action Editor for the 96 motion entries and seven deformation studies.\nSelect the armature in Pose Mode. Enable the adjacent rig tools text for the MorphRig sidebar.\nSee docs/rig_usage.md and source/generators for controls, expressions and regeneration.\n')
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True);bpy.context.view_layer.objects.active=arm
    arm.show_in_front=False
    from mathutils import Vector
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                sp=area.spaces.active
                sp.shading.type='SOLID';sp.shading.color_type='TEXTURE'
                sp.shading.light='STUDIO';sp.shading.show_shadows=True
                sp.overlay.show_overlays=False
                sp.region_3d.view_distance=3.28
                sp.region_3d.view_location=(0,0,.94)
                sp.region_3d.view_rotation=Vector((.49,-1,.16)).to_track_quat('Z','Y')
    scene.frame_start=1;scene.frame_end=109;scene.frame_set(1)
    for img in bpy.data.images:
        if img.source=='FILE' and img.filepath:
            if not img.packed_file:img.pack()
            img.filepath='//textures/'+Path(img.filepath).name
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'source/Operative.blend'),compress=True)
if __name__=='__main__':build()
