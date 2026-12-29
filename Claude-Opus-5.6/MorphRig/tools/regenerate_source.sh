#!/usr/bin/env bash
# MORPHRIG - rebuild mesh, textures and source/Operative.blend from source/generators. Optional: the delivered .blend is complete.
#
#   tools/regenerate_source.sh [cache folder]          # default: a new temporary folder, removed afterwards
#
# BLENDER  Blender 5.1 binary (default: blender)
# PYTHON   Python 3 with numpy, scipy and pillow for the texture painters (default: python3)
# Replaces source/textures/*.png and source/Operative.blend. Manual edits in the .blend are lost: work on a copy.
# Took 17 to 25 minutes on 16 cores, about half of it for the 4096 px skin texture.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; G="$ROOT/source/generators"; T="$ROOT/source/textures"
BLENDER="${BLENDER:-blender}"; PYTHON="${PYTHON:-python3}"
if [ $# -gt 0 ]; then CACHE="$1"; mkdir -p "$CACHE"; else CACHE="$(mktemp -d)"; trap 'rm -rf "$CACHE"' EXIT; fi
bl() { "$BLENDER" -b --factory-startup --python-exit-code 1 -P "$@"; }

echo "== mesh, UVs, LODs";      bl "$G/mr_build_mesh.py" -- "$CACHE"
echo "== ambient occlusion";    bl "$G/mr_bake_ao.py" -- "$CACHE" 2048
echo "== textures";             export PYTHONPATH="$G${PYTHONPATH:+:$PYTHONPATH}"
"$PYTHON" "$G/mr_paint_eyes.py"  "$CACHE" "$T" 1024
"$PYTHON" "$G/mr_tex_hair.py"    "$CACHE" "$T" 2048
"$PYTHON" "$G/mr_paint_armor.py" "$CACHE" "$T" 4096
"$PYTHON" "$G/mr_paint_suit.py"  "$CACHE" "$T" 4096
"$PYTHON" "$G/mr_paint_skin.py"  "$CACHE" "$T" 4096
echo "== rig, clips, .blend";   bl "$G/build_operative.py" -- "$CACHE" "$ROOT"
