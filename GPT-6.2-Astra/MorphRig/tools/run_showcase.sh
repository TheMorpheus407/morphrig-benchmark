#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
client="$root/build/Linux/MorphRig.sh"
display_mode=auto
args=()
for option in "$@"; do
    case "$option" in
        --virtual-display) display_mode=virtual ;;
        --native-window) display_mode=native ;;
        -RenderOffscreen|-renderoffscreen|-MorphDisplay=*|-MorphFilm=*|-nullrhi|-NullRHI)
            display_mode=native
            args+=("$option")
            ;;
        *) args+=("$option") ;;
    esac
done
# An X virtual framebuffer exposes a display but has no GPU swapchain.
# On actual GPU-backed X11 and Wayland sessions the Unreal window presents directly.
if [[ "$display_mode" == auto && -n "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
    xinfo="$(command -v xdpyinfo || true)"
    if [[ -z "$xinfo" && -d /nix/store ]]; then
        for candidate in /nix/store/*-xdpyinfo-*/bin/xdpyinfo; do
            if [[ -x "$candidate" ]]; then xinfo="$candidate"; break; fi
        done
    fi
    if [[ -n "$xinfo" ]]; then
        extensions="$("$xinfo" -display "$DISPLAY" 2>/dev/null || true)"
        if [[ -n "$extensions" && "$extensions" != *DRI3* && "$extensions" != *NV-GLX* ]]; then display_mode=virtual; fi
    fi
fi
if [[ "$display_mode" == virtual ]]; then
    exec "$root/tools/display_fallback/launch.sh" "${args[@]}"
fi
if [[ -d /nix/store || -n "${UE_WRAPPER:-}" ]]; then
    source "$root/tools/ue_env.sh"
    ue "$client" "-userdir=$UE_WORK/user" "${args[@]}"
else
    exec "$client" "${args[@]}"
fi
