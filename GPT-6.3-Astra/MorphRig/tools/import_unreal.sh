#!/usr/bin/env bash
# Save prior generated packages to a dated directory before clean import.
set -euo pipefail
ulimit -c 0
cd "$(dirname "$(realpath "$0")")/.."
wrapper="${UE_EXEC:-/home/morpheus/UnrealEngine/bin/ue-exec}"
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}"
if [[ -z "${MORPH_CLIP:-}" ]] && [[ -d unreal/Content/Unit || -d unreal/Content/Motion || -d unreal/Content/Controls ]]; then
    backup=$(mktemp -d "$PWD/ue-asset-backup.XXXXXXXX")
    for group in Unit Motion Controls; do
        if [[ -d "unreal/Content/$group" ]]; then mv "unreal/Content/$group" "$backup/"; fi
    done
    echo "Saved prior imports in $backup"
fi
exec "$wrapper" '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor' "$PWD/unreal/MorphRig.uproject" -run=pythonscript -script="$PWD/tools/import_unreal.py" -unattended -NoCrashDialog -NoCrashReports -NoAnalytics -NullRHI -nosound -NoSplash -stdout -NoLogTimes -FullStdOutLogOutput -NoP4 -NoAssetRegistryCache -ini:Engine:[ConsoleVariables]:Interchange.FeatureFlags.Import.FBX=False
