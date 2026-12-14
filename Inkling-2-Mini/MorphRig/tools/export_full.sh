#!/bin/bash
set -e
SOURCE=$1     # source blend
OUTDIR=$2     # output directory for animation FBXs
PYTHON_BLEND=${PYTHON_BLEND:-/run/current-system/sw/bin/blender}
WORK=$(mktemp -d)
trap "rm -rf $WORK" EXIT
cp "$SOURCE" "$WORK/export_source.blend"
"$PYTHON_BLEND" -b "$WORK/export_source.blend" --factory-startup -noaudio --python "$(dirname "$0")/export_animations.py" -- "$OUTDIR"
