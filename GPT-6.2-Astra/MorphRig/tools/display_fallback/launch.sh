#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
morph_root="$(cd "$here/../.." && pwd)"
if [[ "${1:-}" != --engine ]]; then
    exec python3 "$here/viewer.py" -- "$@"
fi
session="$2"
shift 2
client="$morph_root/build/Linux/MorphRig.sh"
options=(-RenderOffscreen -windowed "-MorphDisplay=$session" "-userdir=$session/engine")
if [[ " $* " != *" -ResX="* && " $* " != *" -resx="* ]]; then options+=(-ResX=1280); fi
if [[ " $* " != *" -ResY="* && " $* " != *" -resy="* ]]; then options+=(-ResY=720); fi
if [[ -d /nix/store || -n "${UE_WRAPPER:-}" ]]; then
    source "$morph_root/tools/ue_env.sh"
    ue "$client" "${options[@]}" "$@"
else
    exec "$client" "${options[@]}" "$@"
fi
