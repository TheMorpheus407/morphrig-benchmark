"""Import FBX assets into the UE content tree.

Run via: UnrealEditor-Cmd -run=pythonscript -script=<path> -project=<uproject>
"""
import unreal
import os
import glob

from unreal import (
    AssetToolsHelpers,
    AssetFactoryUtilities,
    AssetToolsHelpers,
)

PROJECT_DIR = "/home/candidate/workspace/MorphRig/unreal"
EXPORT_DIR = "/home/candidate/workspace/MorphRig/export"
CONTENT_DIR = os.path.join(PROJECT_DIR, "Content")

print("=== MorphRig FBX import ===")
print("project:", PROJECT_DIR)
print("export:", EXPORT_DIR)

# 1. Import skeleton/meshes
meshes = ["Operative.fbx", "Operative_LOD0.fbx", "Operative_LOD1.fbx", "Operative_LOD2.fbx"]
imported_meshes = {}
for name in meshes:
    path = os.path.join(EXPORT_DIR, name)
    if not os.path.exists(path):
        print("MISSING", path)
        continue
    factory = AssetToolsHelpers.get_asset_factory_manager().get_asset_factory(
        "FactoryClass=/Script/Engine.SkeletalMeshFactory"
    )
    if factory is None:
        print("No SkeletalMeshFactory found")
        continue
    dest = "/Game/Operative"
    result = unreal.load_assets_from_file(
        [path],
        "/Game/Operative",
    )
    print("imported", name, "->", result)

print("=== import done ===")
