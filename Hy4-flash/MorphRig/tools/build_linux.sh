#!/usr/bin/env bash
# Reproduce the whole MORPHRIG asset and package the standalone Linux showcase.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BLENDER="${BLENDER:-blender}"
UE_EXEC="$ROOT/tools/ue-exec-writable.sh"
PROJ="$ROOT/unreal/MorphRig.uproject"
mkdir -p "$ROOT/build/Linux/UATSaved" "$ROOT/build/Linux/BuildCookRun" "$ROOT/build/Linux/EditorRuns"

"$BLENDER" -b --factory-startup -P "$ROOT/tools/build_blend.py"
"$BLENDER" -b --factory-startup -P "$ROOT/tools/write_docs.py"
"$BLENDER" -b --factory-startup -P "$ROOT/tools/export_and_bake.py"

"$UE_EXEC" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
  MorphRigEditor Linux Development -Project="$PROJ" -WaitMutex -NoHotReloadFromIDE
"$UE_EXEC" '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' "$PROJ" \
  -run=pythonscript -script="$ROOT/tools/ue_import.py" \
  -nullrhi -unattended -nosplash -stdout -FullStdOutLogOutput
uebp_EngineSavedFolder="$ROOT/build/Linux/UATSaved" "$UE_EXEC" \
  '$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh' BuildCookRun \
  -project="$PROJ" -platform=Linux -clientconfig=Development \
  -build -cook -stage -pak -archive \
  -archivedirectory="$ROOT/build/Linux" -unattended -utf8output -nop4 \
  '-ubtargs=-NoHotReloadFromIDE'

echo "MORPHRIG_BUILD_OK $ROOT/build/Linux/MorphRig.sh"
