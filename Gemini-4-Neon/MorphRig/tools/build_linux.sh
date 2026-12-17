#!/usr/bin/env bash
# Reproducible Linux x86-64 build, asset import, cook & package script for MorphRig.
# Usage:
#   ./MorphRig/tools/build_linux.sh              # Build + Cook + Stage + Pak + Archive -> MorphRig/build/Linux
#   ./MorphRig/tools/build_linux.sh --full       # Also regenerates Blender .blend, exports FBX, and re-imports into UE5

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MORPHRIG_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
UPROJECT="${MORPHRIG_ROOT}/unreal/MorphRig.uproject"
ARCHIVE_DIR="${MORPHRIG_ROOT}/build/Linux"

if [[ -n "${UE_EXEC:-}" ]]; then
  UE_EXEC_BIN="${UE_EXEC}"
elif command -v ue-exec >/dev/null 2>&1; then
  UE_EXEC_BIN="$(command -v ue-exec)"
elif [[ -x "${HOME}/UnrealEngine/bin/ue-exec" ]]; then
  UE_EXEC_BIN="${HOME}/UnrealEngine/bin/ue-exec"
else
  echo "ERROR: Could not locate ue-exec wrapper. Set UE_EXEC=/path/to/ue-exec and retry." >&2
  exit 1
fi

if [[ "${1:-}" == "--full" ]]; then
  echo "[1/5] Regenerating Blender textures, Operative.blend, and 96 animations..."
  blender -b --factory-startup --python-exit-code 1 -P "${MORPHRIG_ROOT}/source/generators/generate_textures.py"
  blender -b --factory-startup --python-exit-code 1 -P "${MORPHRIG_ROOT}/source/generators/build_base_blend.py"
  blender -b --factory-startup --python-exit-code 1 -P "${MORPHRIG_ROOT}/source/generators/build_animations.py"

  echo "[2/5] Exporting LOD0/1/2, Beacon prop, and 96 baked FBX animation clips..."
  blender -b --factory-startup --python-exit-code 1 -P "${MORPHRIG_ROOT}/tools/export_and_bake.py"

  echo "[3/5] Compiling MorphRigEditor & importing assets headlessly into UE5..."
  "${UE_EXEC_BIN}" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
    MorphRigEditor Linux Development -project="${UPROJECT}" -waitmutex -NoHotReload -NoLiveCoding
  "${UE_EXEC_BIN}" '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' \
    "${UPROJECT}" -unattended -nop4 -nosplash -NullRHI \
    -run=pythonscript -script="${MORPHRIG_ROOT}/tools/import_to_unreal.py"
fi

echo "[4/5] Compiling MorphRigEditor & MorphRig Linux Development targets..."
"${UE_EXEC_BIN}" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
  MorphRigEditor Linux Development -project="${UPROJECT}" -waitmutex -NoHotReload -NoLiveCoding
"${UE_EXEC_BIN}" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
  MorphRig Linux Development -project="${UPROJECT}" -waitmutex -NoHotReload -NoLiveCoding

echo "[5/5] Cooking, staging, paking, and archiving Linux x86-64 showcase client -> ${ARCHIVE_DIR}..."
mkdir -p "${ARCHIVE_DIR}"
"${UE_EXEC_BIN}" '$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh' BuildCookRun \
  -project="${UPROJECT}" \
  -noP4 \
  -platform=Linux \
  -clientconfig=Development \
  -skipbuild -cook -stage -pak -archive \
  -archivedirectory="${ARCHIVE_DIR}" \
  -unattended -utf8output

echo "Packaging complete! Launch standalone showcase via:"
echo "  ${UE_EXEC_BIN} ${ARCHIVE_DIR}/MorphRig.sh"
