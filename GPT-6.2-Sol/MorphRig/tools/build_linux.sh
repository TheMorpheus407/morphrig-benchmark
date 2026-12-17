#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
wrapper="${UE_EXEC:-/home/morpheus/UnrealEngine/bin/ue-exec}"
project="$project_root/unreal/MorphRig.uproject"
work="$project_root/.work/ue"
mkdir -p "$work"/{config,cache/derived,data,tmp,logs} "$project_root/build/Linux"
export XDG_CONFIG_HOME="$work/config" XDG_CACHE_HOME="$work/cache" XDG_DATA_HOME="$work/data"
export TMPDIR="$work/tmp"
export uebp_LogFolder="$work/logs/uat" uebp_FinalLogFolder="$work/logs/uat"
export UE_PYTHON_DIR="$work"

run_ue() {
    env "UE-LocalDataCachePath=$work/cache/derived" "$wrapper" "$@"
}

stage_package() {
    mkdir -p "$work/staging-intermediate" "$work/staging-uat"
    run_ue /bin/sh -c '
        engine="$(realpath "$UE_ROOT")"
        intermediate="$1"
        responses="$2"
        shift 2
        target="$engine/Engine/Intermediate/Build/BuildCookRun"
        saved="$engine/Engine/Programs/AutomationTool/Saved"
        uat="$engine/Engine/Build/BatchFiles/RunUAT.sh"
        if [ -w "$target" ] && [ -w "$saved" ]; then
            exec "$uat" "$@"
        fi

        bubblewrap="${UE_BWRAP:-$(command -v bwrap || true)}"
        if [ -z "$bubblewrap" ]; then
            for candidate in /nix/store/*-bubblewrap-*/bin/bwrap; do
                if [ -x "$candidate" ]; then
                    bubblewrap="$candidate"
                    break
                fi
            done
        fi
        if [ -z "$bubblewrap" ]; then
            printf "%s\n" "Staging needs bubblewrap to redirect Unreal scratch files into this workspace." >&2
            exit 1
        fi
        exec "$bubblewrap" --dev-bind / / --bind "$intermediate" "$target" \
            --bind "$responses" "$saved" -- "$uat" "$@"
    ' morphpackage "$work/staging-intermediate" "$work/staging-uat" BuildCookRun \
        -project="$project" -platform=Linux -clientconfig=Development \
        -skipbuild -skipcook -stage -pak -archive -archivedirectory="$project_root/build/Linux" \
        -unattended -nop4 -utf8output
}

case "${1:-package}" in
    editor)
        run_ue '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRigEditor Linux Development \
            -Project="$project" -NoHotReload -MaxParallelActions=12
        ;;
    import|sockets|materials|animations|mesh)
        "$0" editor
        options=()
        [[ "${1:-import}" == sockets ]] && options+=(-MorphSocketsOnly)
        [[ "${1:-import}" == materials ]] && options+=(-MorphMaterialsOnly)
        [[ "${1:-import}" == animations ]] && options+=(-MorphNormalizeAnimations)
        [[ "${1:-import}" == mesh ]] && options+=(-MorphMeshOnly)
        run_ue '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' "$project" \
            -run=pythonscript -script="$project_root/tools/import_unreal.py" \
            -unattended -notraceserver -nullrhi -nosplash -NoSound -NoZenAutoLaunch -ddc=MorphRigWorkspace \
            -LocalDataCachePath="$work/cache/derived" -userdir="$work" -abslog="$work/logs/import.log" "${options[@]}"
        ;;
    package)
        "$0" editor
        run_ue '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRig Linux Development \
            -Project="$project" -NoHotReload -MaxParallelActions=12
        run_ue '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' "$project" \
            -run=cook -targetplatform=Linux -map=/Game/Showcase/Range -cookcultures=en \
            '-ini:Engine:[DevOptions.Shaders]:MaxShaderJobBatchSize=1' \
            -unversioned -unattended -nullrhi -nosplash -notraceserver -NoZenAutoLaunch \
            -ddc=MorphRigWorkspace -LocalDataCachePath="$work/cache/derived" -abslog="$work/logs/cook.log"
        stage_package
        ;;
    stage)
        stage_package
        ;;
    *)
        printf 'Usage: %s {editor|import|sockets|materials|animations|mesh|package|stage}\n' "$0" >&2
        exit 2
        ;;
esac
