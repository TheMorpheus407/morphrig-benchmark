#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/ue_env.sh"
MORPH_BUILD_PHASE="${1:-all}"
if [[ $MORPH_BUILD_PHASE == all || $MORPH_BUILD_PHASE == editor ]]; then
    ue '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRigEditor Linux Development \
        "-Project=$PROJECT" "-Log=$UE_WORK/logs/editor-build.log" -NoHotReload -MaxParallelActions=8
fi
if [[ $MORPH_BUILD_PHASE == all || $MORPH_BUILD_PHASE == import ]]; then
    mkdir -p "$MORPH_DIR/unreal/Content/MotionData"
    cp "$MORPH_DIR/docs/animation_manifest.json" "$MORPH_DIR/unreal/Content/MotionData/manifest.json"
    cp "$MORPH_DIR/source/audio/dialogue_face.json" "$MORPH_DIR/unreal/Content/MotionData/dialogue_face.json"
    ue '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' "$PROJECT" -run=pythonscript \
        "-script=$MORPH_DIR/tools/import_unreal.py" -unattended -nop4 -nosplash -nosound -NullRHI \
        "-userdir=$UE_WORK/user" "-abslog=$UE_WORK/logs/import.log"
fi
if [[ $MORPH_BUILD_PHASE == all || $MORPH_BUILD_PHASE == package ]]; then
    ue '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRig Linux Development \
        "-Project=$PROJECT" "-Log=$UE_WORK/logs/client-build.log" -NoHotReload -MaxParallelActions=8
    ue '$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh' BuildCookRun "-project=$PROJECT" \
        -platform=Linux -clientconfig=Development -skipbuild -cook -stage -pak -archive \
        "-archivedirectory=$MORPH_DIR/build" "-additionalcookeroptions=-notrace" \
        -unattended -utf8output -nocompileuat -nodebuginfo
fi
