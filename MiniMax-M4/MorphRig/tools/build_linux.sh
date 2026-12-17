#!/usr/bin/env bash
#
# MorphRig Unreal build / import / package helper (Linux).
#
#   tools/build_linux.sh editor     build the MorphRigEditor target
#   tools/build_linux.sh game       build the MorphRig game target
#   tools/build_linux.sh import     run tools/ue_import.py headless
#   tools/build_linux.sh package    cook + package a Linux client
#   tools/build_linux.sh all        editor, game, import, package
#
# Every path is derived from the location of this script, so the project can
# be rebuilt from any checkout.  The engine is reached through the Unreal FHS
# runtime wrapper; override it with MORPHRIG_UE_EXEC when the engine lives
# somewhere else.  The export directory can be overridden with MORPHRIG_SOURCE.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
PROJECT="$ROOT/unreal/MorphRig.uproject"
SOURCE="${MORPHRIG_SOURCE:-$ROOT/export}"
BUILD_DIR="$ROOT/build/Linux"
LOG_DIR="$ROOT/unreal/logs"
# The shadow engine root must live OUTSIDE the project directory: the
# automation tool stages every loose file of the project into the client, so
# a shadow root inside the project would end up in the packaged game.
SHADOW_ROOT="${TMPDIR:-/tmp}/MorphRig_engine_root"

# The Unreal FHS runtime wrapper (see environment.json).
UE_EXEC="${MORPHRIG_UE_EXEC:-/home/morpheus/UnrealEngine/bin/ue-exec}"
if [ ! -x "$UE_EXEC" ]; then
    if [ -n "${UE_ROOT:-}" ] && [ -x "$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh" ]; then
        UE_EXEC=""
    else
        echo "no engine runtime found (set MORPHRIG_UE_EXEC)" >&2
        exit 1
    fi
fi

mkdir -p "$LOG_DIR"

run_ue() {
    if [ -n "$UE_EXEC" ]; then
        "$UE_EXEC" "$@"
    else
        bash -c "$*"
    fi
}

# NOTE: the engine paths are single quoted on purpose.  UE_ROOT only exists
# inside the Unreal FHS runtime, so ue-exec has to expand it there.
# The engine tree is read only in this environment, so UBT is always called
# with -NoHotReloadFromIDE.
#
# Every commandlet runs with -nullrhi: the cooker and the python import
# commandlet initialise the RHI otherwise and take VRAM from the GPU, which
# is not available for rendering while the pipeline runs.
build_target() {
    local target="$1" log="$2"
    echo "== building $target"
    run_ue '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' "$target" Linux Development \
        -project="$PROJECT" -waitmutex -NoHotReloadFromIDE 2>&1 | tee "$LOG_DIR/$log"
}

do_editor() { build_target MorphRigEditor build_editor.log; }
do_game()   { build_target MorphRig build_game.log; }

do_import() {
    echo "== importing assets from $SOURCE"
    # Start from a clean slate: the assets are deleted and recreated, so the
    # showcase map must not keep references to the old ones.
    rm -rf "$ROOT/unreal/Content/Operative" "$ROOT/unreal/Content/Maps"
    MORPHRIG_SOURCE="$SOURCE" run_ue '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' \
        "$PROJECT" -run=pythonscript \
        -script="$ROOT/tools/ue_import.py" \
        -stdout -FullStdOutLogOutput -unattended -nosplash -nullrhi 2>&1 | tee "$LOG_DIR/import.log"
}

# The Unreal FHS runtime mounts the engine tree read only, but the automation
# tool has to write into it while staging:
#   * Engine/Programs/AutomationTool/Saved/Cook-*.txt  (commandlet log)
#   * Engine/Intermediate/Build/BuildCookRun/StagedBuild_<project>.ini
# Both are redirected instead of patching the engine:
#   uebp_EngineSavedFolder  -> the project Saved folder
#   -rootdirectory=<shadow> -> a shadow engine root that mirrors the real
#     engine with symlinks but keeps Engine/Intermediate writable
make_shadow_root() {
    local script
    script=$(cat <<'SHADOW_EOF'
set -euo pipefail
REAL="$UE_ROOT"
SHADOW="$1"
rm -rf "$SHADOW"
mkdir -p "$SHADOW/Engine"
for entry in "$REAL"/Engine/*; do
    name="$(basename "$entry")"
    case "$name" in
        Intermediate|Saved) continue ;;
    esac
    ln -s "$entry" "$SHADOW/Engine/$name"
done
# Engine/Intermediate has to stay readable (the script module build records
# live in Engine/Intermediate/ScriptModules) but BuildCookRun has to be
# writable, so mirror it one level deeper.
mkdir -p "$SHADOW/Engine/Intermediate"
for entry in "$REAL"/Engine/Intermediate/*; do
    name="$(basename "$entry")"
    case "$name" in
        Build) continue ;;
    esac
    ln -s "$entry" "$SHADOW/Engine/Intermediate/$name"
done
mkdir -p "$SHADOW/Engine/Intermediate/Build"
for entry in "$REAL"/Engine/Intermediate/Build/*; do
    name="$(basename "$entry")"
    case "$name" in
        BuildCookRun) continue ;;
    esac
    ln -s "$entry" "$SHADOW/Engine/Intermediate/Build/$name"
done
mkdir -p "$SHADOW/Engine/Intermediate/Build/BuildCookRun" "$SHADOW/Engine/Saved"
SHADOW_EOF
)
    run_ue 'bash' '-c' "$script" shadow "$SHADOW_ROOT"
}

do_package() {
    echo "== packaging linux client"
    mkdir -p "$BUILD_DIR"
    # -nocompileeditor / -skipbuildclient: the engine tree is read only, so UBT
    # must not run here (its IDE hot reload cleanup writes into
    # Engine/Intermediate/EditorRuns).  Build the targets first:
    #   bash tools/build_linux.sh editor   /   bash tools/build_linux.sh game
    mkdir -p "$ROOT/unreal/Saved/AutomationTool"
    export uebp_EngineSavedFolder="$ROOT/unreal/Saved/AutomationTool"
    make_shadow_root
    run_ue '$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh' BuildCookRun \
        -project="$PROJECT" -platform=Linux -clientconfig=Development \
        -nocompileeditor -skipbuildclient \
        -rootdirectory="$SHADOW_ROOT" \
        -cook -stage -pak -archive \
        -archivedirectory="$BUILD_DIR" \
        -AdditionalCookerOptions="-nullrhi" 2>&1 | tee "$LOG_DIR/package.log"
}

case "${1:-all}" in
    editor)  do_editor ;;
    game)    do_game ;;
    import)  do_import ;;
    package) do_package ;;
    all)     do_editor; do_game; do_import; do_package ;;
    *)       echo "usage: $0 {editor|game|import|package|all}" >&2; exit 2 ;;
esac

echo "== done"
