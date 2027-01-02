#!/usr/bin/env bash
# MORPHRIG — reproducible Linux build & package script (Unreal Engine 5.8.3)
#
# Usage:
#   tools/build_linux.sh                 # build game module, cook, stage, pak -> build/Linux
#   tools/build_linux.sh --skipbuild     # reuse compiled module
#   tools/build_linux.sh --skipcook      # restage/pak using existing cooked content
#   tools/build_linux.sh --skipbuild --skipcook
#
# Environment overrides:
#   UE_WRAPPER   wrapper used to enter the Unreal FHS runtime (default /home/morpheus/UnrealEngine/bin/ue-exec)
#   UE_ROOT      engine root inside that runtime (default /home/morpheus/UnrealEngine/5.8.3)
#
# Notes
# - On the supplied reference host the engine installation mounted at
#   /mnt/daten/UnrealEngine is read-only, while UAT writes its staging/log
#   folders under Engine/Intermediate/Build/BuildCookRun and Engine/Saved.
#   This script therefore creates a writable "shadow" engine root under
#   build/_engine_local (symlinks for all read-only engine folders, real
#   directories only where UAT writes) and passes -rootdirectory to UAT.
# - A cold cook of all shaders takes roughly 20 minutes on the reference host;
#   incremental builds/restages take well under a minute.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
PROJECT="${ROOT}/unreal/MorphRig.uproject"
ARCHIVE_DIR="${ROOT}/build"
SHADOW="${ROOT}/build/_engine_local"
UE_WRAPPER="${UE_WRAPPER:-/home/morpheus/UnrealEngine/bin/ue-exec}"
UE_ROOT="${UE_ROOT:-/home/morpheus/UnrealEngine/5.8.3}"

SKIP_BUILD=0
SKIP_COOK=0
for arg in "$@"; do
  case "$arg" in
    --skipbuild) SKIP_BUILD=1 ;;
    --skipcook)  SKIP_COOK=1 ;;
    -h|--help) sed -n '2,28p' "$0"; exit 0 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

mkdir -p "${ROOT}/build"

# ---------------------------------------------------------------------------
# 1. Writable shadow engine root (needed when the engine install is read-only)
# ---------------------------------------------------------------------------
make_shadow() {
  if [ -d "${SHADOW}/Engine/Intermediate/Build" ] && [ -d "${SHADOW}/Engine/Programs/AutomationTool/Saved" ]; then
    return 0
  fi
  echo "[shadow] creating writable engine shadow root at ${SHADOW}"
  mkdir -p "${SHADOW}/Engine"
  local e="${UE_ROOT}/Engine"
  for d in Binaries Build Config Content DerivedDataCache Documentation Extras Platforms Plugins Shaders Source; do
    [ -e "${e}/${d}" ] && ln -sfn "${e}/${d}" "${SHADOW}/Engine/${d}"
  done
  # Intermediate: symlink children from the real engine, keep Build local
  mkdir -p "${SHADOW}/Engine/Intermediate/Build"
  if [ -d "${e}/Intermediate" ]; then
    for c in "${e}"/Intermediate/*; do
      b="$(basename "$c")"
      [ "$b" = "Build" ] && continue
      ln -sfn "$c" "${SHADOW}/Engine/Intermediate/${b}"
    done
  fi
  # Programs: symlink each tool, keep AutomationTool/Saved local
  mkdir -p "${SHADOW}/Engine/Programs/AutomationTool/Saved"
  if [ -d "${e}/Programs" ]; then
    for c in "${e}"/Programs/*; do
      b="$(basename "$c")"
      [ "$b" = "AutomationTool" ] && continue
      ln -sfn "$c" "${SHADOW}/Engine/Programs/${b}"
    done
  fi
  mkdir -p "${SHADOW}/Engine/Saved"
}
make_shadow

# ---------------------------------------------------------------------------
# 2. Compile the native game module (MorphRigEditor is only needed for imports)
# ---------------------------------------------------------------------------
if [ "${SKIP_BUILD}" -eq 0 ]; then
  echo "[build] compiling MorphRig game target (Linux Development)"
  "${UE_WRAPPER}" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRig Linux Development \
      -Project="${PROJECT}" -WaitMutex
fi

# ---------------------------------------------------------------------------
# 3. Cook + stage + pak + archive to build/Linux
# ---------------------------------------------------------------------------
export uebp_EngineSavedFolder="${SHADOW}/Engine/Programs/AutomationTool/Saved"
export uebp_LogFolder="${SHADOW}/Engine/Programs/AutomationTool/Saved/Logs"
export uebp_FinalLogFolder="${SHADOW}/Engine/Programs/AutomationTool/Saved/Logs"

UAT_ARGS=(
  BuildCookRun
  "-project=${PROJECT}"
  -platform=Linux
  -clientconfig=Development
  -stage -pak -archive
  "-archivedirectory=${ARCHIVE_DIR}"
  "-rootdirectory=${SHADOW}"
  -unattended -utf8output -nop4
)
if [ "${SKIP_BUILD}" -eq 1 ]; then UAT_ARGS+=(-skipbuild); fi
if [ "${SKIP_COOK}" -eq 1 ];  then UAT_ARGS+=(-skipcook); fi

echo "[uat] ${UAT_ARGS[*]}"
"${UE_WRAPPER}" '$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh' "${UAT_ARGS[@]}"

echo "[done] packaged Linux client: ${ARCHIVE_DIR}/Linux"
echo "       run: cd ${ARCHIVE_DIR}/Linux && ${UE_WRAPPER} ${ARCHIVE_DIR}/Linux/MorphRig.sh -windowed -ResX=1920 -ResY=1080"

# ---------------------------------------------------------------------------
# Optional full pipeline (documented for reproducibility; run manually):
#   Blender 5.1.1:  blender -b --factory-startup -P source/generators/build_character.py -- source/Operative.blend source/textures
#                   blender -b --factory-startup -P source/generators/gen_textures.py -- source/textures
#                   blender -b --factory-startup -P source/generators/build_animations.py -- source/Operative.blend docs
#                   blender -b --factory-startup -P tools/export_and_bake.py -- .
#                   blender -b --factory-startup -P tools/export_face_curves.py -- .
#                   python3 tools/gen_ue_data_header.py
#   Unreal Editor (commandlet): import textures/materials/meshes/anims/audio/map with tools/ue_import_assets.py
#   Build/presentations:  blender -b --factory-startup -P tools/render_presentation.py -- all
# ---------------------------------------------------------------------------
