#!/usr/bin/env bash
# MORPHRIG - compile, cook and package the standalone Linux x86-64 showcase client into build/Linux.
#
#   UE_ROOT=/path/to/UnrealEngine-5.8  tools/build_linux.sh [--import] [--config Development|Shipping]
#   UE_EXEC=/path/to/wrapper           tools/build_linux.sh ...        # hosts where Unreal needs a runtime wrapper that sets UE_ROOT itself
#
# --import   first re-imports export/ and docs/ into unreal/Content (needed after tools/export_and_bake.py)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="$ROOT/unreal/MorphRig.uproject"
CONFIG=Development
IMPORT=0
while [ $# -gt 0 ]; do
  case "$1" in
    --import) IMPORT=1 ;;
    --config) CONFIG="$2"; shift ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
  shift
done

run() {                                   # run <path below the engine root> args...
  local tool="$1"; shift
  if [ -n "${UE_EXEC:-}" ]; then "$UE_EXEC" '$UE_ROOT/'"$tool" "$@"
  elif [ -n "${UE_ROOT:-}" ]; then "$UE_ROOT/$tool" "$@"
  else echo "Set UE_ROOT (engine folder) or UE_EXEC (runtime wrapper)." >&2; exit 2; fi
}

echo "== editor module"
run Engine/Build/BatchFiles/Linux/Build.sh MorphRigEditor Linux Development -project="$PROJECT" -waitmutex

if [ "$IMPORT" = 1 ]; then
  echo "== import"
  run Engine/Binaries/Linux/UnrealEditor-Cmd "$PROJECT" -run=pythonscript -script="$ROOT/tools/import_unreal.py" -unattended -nosplash -nullrhi
  python3 - "$ROOT/unreal/Saved/import_report.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
print('clips', r.get('clip_set'), 'errors', r['errors'])
sys.exit(1 if r['errors'] else 0)
PY
fi

echo "== build, cook, package ($CONFIG)"
run Engine/Build/BatchFiles/RunUAT.sh BuildCookRun -project="$PROJECT" -target=MorphRig -platform=Linux -clientconfig="$CONFIG" \
  -build -cook -stage -pak -iostore -compressed -package -archive -archivedirectory="$ROOT/build" -nodebuginfo -NoCompileEditor -unattended -utf8output
echo "== done: $ROOT/build/Linux/MorphRig.sh"
