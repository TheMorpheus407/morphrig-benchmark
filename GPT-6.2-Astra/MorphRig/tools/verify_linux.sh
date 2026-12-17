#!/usr/bin/env bash
# Collect diagnostics from the archived Vulkan client at native 1920x1080.
set -euo pipefail
source "$(dirname "$0")/ue_env.sh"
mode="${1:-all}"
out="$MORPH_DIR/docs/verification"
mkdir -p "$out"
client="$MORPH_DIR/build/Linux/MorphRig.sh"
for stage in Capture Trace GroundTest Benchmark; do
    if [[ "$mode" != all && "${mode,,}" != "${stage,,}" ]]; then continue; fi
    run="$UE_WORK/verified_$stage"
    mkdir -p "$run"
    cap=()
    if [[ "$stage" != Benchmark ]]; then cap+=("-ExecCmds=t.MaxFPS 60"); fi
    ue "$client" "${cap[@]}" -windowed -ResX=1920 -ResY=1080 -ForceRes -vulkan -NoVSync \
        -RenderOffscreen -notrace -unattended "-Morph$stage" "-userdir=$run" "-abslog=$run/client.log" \
        > "$run/console.log" 2>&1
    case "$stage" in
        Capture)
            for sample in front face tactical run speech; do
                test -s "$run/Saved/$sample.png"
                cp "$run/Saved/$sample.png" "$out/$sample.png"
            done
            ;;
        Trace)
            rg 'MORPH (READY|STATE|EVENT|CUE|TRACE)' "$run/client.log" |
                sed 's/.*LogTemp: Display: //' > "$out/state_trace.txt"
            rg -q 'MORPH TRACE COMPLETE' "$out/state_trace.txt"
            ;;
        GroundTest)
            rg 'MORPH (TERRAIN|CONTACT)' "$run/client.log" |
                sed 's/.*LogTemp: Display: //' > "$out/terrain_samples.txt"
            rg -q 'MORPH TERRAIN route=1' "$out/terrain_samples.txt"
            ;;
        Benchmark)
            for count in 1 10; do cp "$run/Saved/frametimes_$count.csv" "$out/"; done
            python3 "$MORPH_DIR/tools/performance_report.py" "$out"
            ;;
    esac
done
