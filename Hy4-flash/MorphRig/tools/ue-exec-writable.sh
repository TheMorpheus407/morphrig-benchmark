#!/usr/bin/env bash
set -euo pipefail
exec "$(dirname "${BASH_SOURCE[0]}")/ue-fhs-writable" -c 'export UE_ROOT=/home/morpheus/UnrealEngine/5.8.3; cmd=$(eval echo "$1"); shift; exec "$cmd" "$@"' ue-exec "$@"
