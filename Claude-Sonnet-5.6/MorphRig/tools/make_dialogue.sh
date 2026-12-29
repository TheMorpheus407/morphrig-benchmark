#!/usr/bin/env bash
# Regenerate source/audio from the script in source/generators/make_dialogue.py.
#   tools/make_dialogue.sh /path/to/en_GB-cori-high.onnx [python-with-piper-tts]
# On NixOS either run inside `nix-shell -p piper-tts espeak-ng`, or pass the python of a virtualenv
# that has `pip install piper-tts onnx` (the script then borrows libstdc++/zlib from the Nix store).
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
voice="${1:?usage: make_dialogue.sh VOICE.onnx [PYTHON]}"
py="${2:-python3}"
if command -v gcc >/dev/null; then
  cxx="$(dirname "$(readlink -f "$(gcc -print-file-name=libstdc++.so.6)")")"
  zl="$(ls -d /nix/store/*-zlib-*/lib 2>/dev/null | head -1 || true)"
  export LD_LIBRARY_PATH="$cxx${zl:+:$zl}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
exec "$py" "$here/source/generators/make_dialogue.py" --voice "$voice" --out "$here/source/audio"
