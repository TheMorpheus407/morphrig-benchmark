#!/usr/bin/env bash
# Run from any location. Stages only intermediate JPEGs below presentation/frames.
set -euo pipefail
cd "$(dirname "$0")/.."
for shot in face_performance turntable motion_showcase; do
    frames="presentation/frames/$shot"
    blender -b --factory-startup -t 8 source/Operative.blend --python-exit-code 1 -P tools/presentation.py -- "$frames" "$shot"
    python3 tools/encode.py "$shot"
done
