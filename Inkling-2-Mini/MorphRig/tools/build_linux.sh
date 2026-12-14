#!/bin/bash
# Build the MorphRigEditor Linux target
set -e
PROJECT=${PROJECT:-/home/candidate/workspace/MorphRig/unreal/MorphRig.uproject}
CONFIG=${CONFIG:-DebugGame}
exec /home/morpheus/UnrealEngine/bin/ue-exec '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRigEditor Linux $CONFIG -Project=$PROJECT
