"""Reproducible export entry point.

Usage:
  blender -b --factory-startup -P export_and_bake.py -- <blend_file> <out_dir>
  python3 export_and_bake.py --blend <blend_file> --out <out_dir>   (headless via blender)
"""
import bpy
import sys
import os

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BLEND = argv[0] if argv else None
OUT = argv[1] if len(argv) > 1 else None

if not BLEND or not OUT:
    print("usage: blender -b --factory-startup -P export_and_bake.py -- <blend_file> <out_dir>")
    sys.exit(1)

os.makedirs(OUT, exist_ok=True)

# export LODs
import subprocess
for lod in ("LOD0", "LOD1", "LOD2"):
    out_path = os.path.join(OUT, f"Operative_{lod}.fbx")
    subprocess.run(["/run/current-system/sw/bin/blender", "-b", BLEND, "--factory-startup", "-noaudio",
                    "-P", os.path.join(os.path.dirname(__file__), "export_one_lod.py"),
                    "--", lod, out_path], check=True)

# export animations
os.makedirs(os.path.join(OUT, "animations"), exist_ok=True)
action_names = sorted(a.name for a in bpy.data.actions)
for name in action_names:
    out_path = os.path.join(OUT, "animations", name + ".fbx")
    subprocess.run(["/run/current-system/sw/bin/blender", "-b", BLEND, "--factory-startup", "-noaudio",
                    "-P", os.path.join(os.path.dirname(__file__), "export_one_action.py"),
                    "--", name, out_path], check=True)

print("export done")
