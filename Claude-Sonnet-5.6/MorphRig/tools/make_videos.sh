#!/bin/sh
# Records the presentation videos with the packaged client and encodes them with ffmpeg.
#
#   tools/make_videos.sh [turntable] [motion] [face]      (default: all three)
#
# Needs build/Linux (tools/build_linux.sh) and ffmpeg with libx264. Where the engine needs a runtime
# wrapper (NixOS), set UE_EXEC to it. Recording runs offscreen with a fixed 30 fps simulation step.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
CLIENT="$ROOT/build/Linux/MorphRig.sh"
FRAMES="$ROOT/build/capture"
mkdir -p presentation

client() {
    if [ -n "${UE_EXEC:-}" ]; then
        "$UE_EXEC" "$CLIENT" "$@"
    else
        "$CLIENT" "$@"
    fi
}

[ $# -gt 0 ] || set -- turntable motion face

for kind in "$@"; do
    case $kind in
        turntable) name=turntable ;;
        motion) name=motion_showcase ;;
        face) name=face_performance ;;
        *) echo "unknown recording: $kind" >&2; exit 1 ;;
    esac
    rm -rf "$FRAMES/$kind"
    mkdir -p "$FRAMES"
    client -RenderOffScreen -ForceRes -ResX=1920 -ResY=1080 -benchmark -fps=30 -unattended -nosplash \
        "-MorphCapture=$kind" "-MorphOut=$FRAMES" -MorphExit > "$FRAMES/$kind.log" 2>&1

    # the speech sample is added where its audio marker fired during the recording
    inputs=""
    filter=""
    mix=""
    count=0
    if [ -s "$FRAMES/$kind/audio_frames.txt" ]; then
        while read -r frame; do
            [ -n "$frame" ] || continue
            count=$((count + 1))
            ms=$((frame * 1000 / 30))
            inputs="$inputs -i source/audio/dialogue.wav"
            filter="${filter}[${count}:a]adelay=${ms}|${ms}[a${count}];"
            mix="${mix}[a${count}]"
        done < "$FRAMES/$kind/audio_frames.txt"
    fi
    if [ "$count" -gt 0 ]; then
        # $inputs holds only fixed relative file names, so it can be split on spaces
        # shellcheck disable=SC2086
        ffmpeg -loglevel error -y -framerate 30 -i "$FRAMES/$kind/frame_%05d.png" $inputs \
            -filter_complex "${filter}${mix}amix=inputs=${count}:normalize=0,apad[aout]" -map 0:v -map "[aout]" \
            -c:v libx264 -preset slow -crf 20 -pix_fmt yuv420p -c:a aac -b:a 160k -shortest -movflags +faststart \
            "presentation/$name.mp4"
    else
        ffmpeg -loglevel error -y -framerate 30 -i "$FRAMES/$kind/frame_%05d.png" \
            -c:v libx264 -preset slow -crf 20 -pix_fmt yuv420p -movflags +faststart "presentation/$name.mp4"
    fi
    echo "presentation/$name.mp4"
done
