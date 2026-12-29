#!/bin/sh
# Builds the packaged Linux showcase into build/Linux.
#
#   tools/build_linux.sh            compile, cook and package the Unreal project as delivered
#   tools/build_linux.sh --import   first rebuild /Game/MorphRig from export/ (tools/ue_import.py)
#
# Unreal Engine 5.8 is located through UE_ROOT. Where the engine needs a runtime wrapper (NixOS), set
# UE_EXEC to it, e.g. UE_EXEC=/path/to/ue-exec (the wrapper provides UE_ROOT itself).
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PROJECT="$ROOT/unreal/MorphRig.uproject"

# ue <path below the engine root> arguments...
ue() {
    tool=$1
    shift
    if [ -n "${UE_EXEC:-}" ]; then
        "$UE_EXEC" "\$UE_ROOT/$tool" "$@"
    else
        "${UE_ROOT:?set UE_ROOT to the Unreal Engine 5.8 directory, or UE_EXEC to its wrapper}/$tool" "$@"
    fi
}

ue Engine/Build/BatchFiles/Linux/Build.sh MorphRigEditor Linux Development "-project=$PROJECT" -waitmutex

if [ "${1:-}" = "--import" ]; then
    ue Engine/Binaries/Linux/UnrealEditor-Cmd "$PROJECT" -run=pythonscript "-script=$ROOT/tools/ue_import.py" \
        -unattended -nopause -nosplash -nullrhi
    echo "import report: unreal/Saved/MorphImport/report.txt"
fi

ue Engine/Build/BatchFiles/RunUAT.sh BuildCookRun "-project=$PROJECT" -platform=Linux -clientconfig=Development \
    -build -cook -stage -pak -iostore -compressed -nodebuginfo -archive "-archivedirectory=$ROOT/build" -noP4 -utf8output

# The linker records where the engine's third-party libraries sit relative to this checkout. Those run paths lead
# out of the package (nothing it loads is found through them) and name the build machine's folders.
binary="$ROOT/build/Linux/MorphRig/Binaries/Linux/MorphRig"
if command -v patchelf >/dev/null 2>&1; then
    patchelf --force-rpath --set-rpath \
        "$(patchelf --print-rpath "$binary" | tr ':' '\n' | grep -v '/\.\./\.\./\.\./\.\.' | paste -sd:)" "$binary"
else
    echo "note: patchelf not found, the binary keeps run paths into the engine directory"
fi

# the editor creates per-user folders (named after the login) even when they stay empty
find "$ROOT/unreal/Content/Developers" "$ROOT/unreal/Content/Collections" -depth -type d -empty -delete 2>/dev/null || true

echo "packaged client: $ROOT/build/Linux/MorphRig.sh"
