"""Round-trip verification of the exported FBX asset."""
import bpy, os, json, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=os.path.join(ROOT, "export", "Operative.fbx"))
actions = [a.name for a in bpy.data.actions]
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
report = {
    "imported_bones": len(arms[0].data.bones) if arms else 0,
    "imported_meshes": [o.name for o in meshes],
    "imported_triangles": sum(sum(len(p.vertices) - 2 for p in o.data.polygons)
                              for o in meshes),
    "imported_morphs": (len(meshes[0].data.shape_keys.key_blocks)
                        if meshes and meshes[0].data.shape_keys else 0),
    "imported_material_slots": len(meshes[0].data.materials) if meshes else 0,
    "takes": len(actions),
    "sample_takes": actions[:5],
}
print("VERIFY_EXPORT", json.dumps(report))
if "--json" in sys.argv:
    with open(os.path.join(ROOT, "docs", "export_verification.json"), "w") as f:
        json.dump(report, f, indent=2)
