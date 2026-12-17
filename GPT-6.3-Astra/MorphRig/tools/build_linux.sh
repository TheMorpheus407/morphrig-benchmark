#!/usr/bin/env bash
# Build the native host, cook the room and imported character, or launch the standalone player.
set -euo pipefail
ulimit -c 0
cd "$(dirname "$(realpath "$0")")/.."
project="$PWD/unreal/MorphRig.uproject"
archive="$PWD/build/Linux"
wrapper="${UE_EXEC:-/home/morpheus/UnrealEngine/bin/ue-exec}"
mode=${1:-package}
if (( $# > 0 )); then shift; fi
case "$mode" in
editor|client)
  mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}"
  target=MorphRig; if [ "$mode" = editor ]; then target=MorphRigEditor; fi
  exec "$wrapper" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' "$target" Linux Development "-Project=$project" -NoHotReloadFromIDE -NoUBA -MaxParallelActions=10 "$@" ;;
package)
  test -s unreal/Content/Unit/Operative_Skeleton.uasset || { echo "Run the Unit import first (missing Operative_Skeleton.uasset)" >&2; exit 1; }
  export uebp_EngineSavedFolder="$PWD/unreal/Saved/AutomationTool"
  mkdir -p "$uebp_EngineSavedFolder" "${XDG_CONFIG_HOME:-$HOME/.config}"
  # Explicit targets keep the native build identical to the interactive development loop.
  "$PWD/tools/build_linux.sh" editor
  "$PWD/tools/build_linux.sh" client
  # In the provided read-only installation UAT writes a staging flag under the
  # engine. Redirect just its scratch directory into the project for this process.
  bwrap=$(command -v bwrap || find /nix/store -maxdepth 1 -name '*-bubblewrap-[0-9]*' -type d 2>/dev/null | sort | head -1 || true)
  if [[ -d "$bwrap" && -n "$bwrap" ]]; then bwrap="$bwrap/bin/bwrap"; fi
  export STAGE_SCRATCH="$PWD/unreal/Saved/BuildCookRun" STAGE_BWRAP="$bwrap"
  mkdir -p "$STAGE_SCRATCH"
  exec "$wrapper" /bin/bash -c '
    dir="$UE_ROOT/Engine/Intermediate/Build/BuildCookRun"
    uat="$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh"
    if [[ -d "$dir" && ! -w "$dir" && -x "$STAGE_BWRAP" ]]; then
      exec "$STAGE_BWRAP" --bind / / --dev-bind /dev /dev --bind "$STAGE_SCRATCH" "$(realpath "$dir")" "$uat" "$@"
    fi
    exec "$uat" "$@"
  ' run-uat BuildCookRun "-project=$project" -nop4 -utf8output -unattended -platform=Linux -clientconfig=Development -skipbuild -skipbuildeditor -cook -AdditionalCookerOptions="-NoCrashDialog -NoCrashReports -NoAnalytics" -allmaps -stage -pak -archive -nodebuginfo "-archivedirectory=$archive" "$@" ;;
run)
  cd "$archive"
  exec "$wrapper" "$PWD/MorphRig.sh" -windowed -ResX=1920 -ResY=1080 -nosplash -NoCrashDialog -NoCrashReports -NoAnalytics "$@" ;;
*) echo "usage: $0 [editor|client|package|run] [extra arguments]" >&2; exit 2 ;;
esac
