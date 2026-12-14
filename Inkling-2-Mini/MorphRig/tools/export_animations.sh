#!/bin/bash
# Export all animations from the source .blend in fresh subprocesses.
# Usage: export_animations.sh <blend_file> <out_dir>
set -e
BLEND=$1
OUTDIR=$2
BLENDER=${BLENDER:-/run/current-system/sw/bin/blender}
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$OUTDIR"
# get the list of actions from the source blend (parse stdout only)
ACTION_LIST=$("$BLENDER" -b "$BLEND" --factory-startup -noaudio --python-expr "
import bpy
names = sorted(a.name for a in bpy.data.actions)
print('ACTIONS_START')
for n in names:
    print(n)
print('ACTIONS_END')
" 2>/dev/null | sed -n '/^ACTIONS_START$/,/^ACTIONS_END$/p' | grep -v -E '^(ACTIONS_START|ACTIONS_END|Blender)')
count=$(echo "$ACTION_LIST" | grep -c .)
echo "exporting $count animations to $OUTDIR"
i=0
for name in $ACTION_LIST; do
    i=$((i+1))
    echo "[$i/$count] $name"
    "$BLENDER" -b "$BLEND" --factory-startup -noaudio --python "$SCRIPT_DIR/export_one_action.py" -- "$name" "$OUTDIR/$name.fbx" 2>&1 | tail -1
done
echo "DONE"
