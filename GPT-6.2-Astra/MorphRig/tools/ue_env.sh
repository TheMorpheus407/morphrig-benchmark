#!/usr/bin/env bash
# Source this file from any working directory.
set -euo pipefail
MORPH_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="$MORPH_DIR/unreal/MorphRig.uproject"
MORPH_ENV_FILE="${MORPH_ENVIRONMENT:-$MORPH_DIR/tools/reference_environment.json}"
UE_WORK="$MORPH_DIR/.work/ue"
mkdir -p "$UE_WORK"/{tmp,logs,cache,config,data,state,user,dotnet,ddc,zen,uatlogs,uatsaved}
export XDG_CACHE_HOME="$UE_WORK/cache" XDG_CONFIG_HOME="$UE_WORK/config"
export XDG_DATA_HOME="$UE_WORK/data" XDG_STATE_HOME="$UE_WORK/state"
export TMPDIR="$UE_WORK/tmp" DOTNET_CLI_HOME="$UE_WORK/dotnet" DOTNET_NOLOGO=1
export DOTNET_CLI_TELEMETRY_OPTOUT=1
if [[ -z "${UE_WRAPPER:-}" ]]; then
    UE_WRAPPER="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["unreal_engine"]["runtime_wrapper"].split(" ")[0])' "$MORPH_ENV_FILE")"
fi
ue() {
    local isolate=()
    # Some Unreal helpers query passwd directly for user directories. Map their
    # profile to the project scratch area while preserving the source tree.
    if [[ -d /nix/store && -n "${HOME:-}" && "$MORPH_DIR" == "$HOME"/* ]]; then
        local candidate binpath parent_dir
        parent_dir="$(cd "$MORPH_DIR/.." && pwd)"
        for candidate in /nix/store/*-bubblewrap-*/bin/bwrap; do
            if [[ -x "$candidate" ]]; then
                binpath="$candidate"
                mkdir -p "$UE_WORK/profile/${parent_dir#"$HOME"/}"
                isolate=("$binpath" --bind / / --dev-bind /dev /dev --proc /proc
                    --bind "$UE_WORK/profile" "$HOME" --bind "$parent_dir" "$parent_dir")
                local engine_stage
                if [[ -r "$HOME/.Xauthority" ]]; then
                    isolate+=(--ro-bind "$HOME/.Xauthority" "$HOME/.Xauthority")
                fi
                if [[ -f "$MORPH_ENV_FILE" ]]; then
                    engine_stage="$(python3 -c 'import json,sys,os; print(os.path.realpath(json.load(open(sys.argv[1]))["unreal_engine"]["root"])+"/Engine/Intermediate/Build/BuildCookRun")' "$MORPH_ENV_FILE")"
                else
                    engine_stage="$("$UE_WRAPPER" /bin/sh -c 'realpath "$UE_ROOT/Engine/Intermediate/Build/BuildCookRun"')"
                fi
                if [[ -d "$engine_stage" ]]; then
                    mkdir -p "$UE_WORK/engine-staging"
                    isolate+=(--bind "$UE_WORK/engine-staging" "$engine_stage")
                fi
                break
            fi
        done
    fi
    "${isolate[@]}" env "UE-LocalDataCachePath=$UE_WORK/ddc" "UE-ZenDataPath=$UE_WORK/zen" \
        "uebp_LogFolder=$UE_WORK/uatlogs" "uebp_EngineSavedFolder=$UE_WORK/uatsaved" "$UE_WRAPPER" "$@"
}
