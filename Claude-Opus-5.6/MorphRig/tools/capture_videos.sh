#!/usr/bin/env bash
# MORPHRIG - render presentation/*.mp4 from the packaged client (real-time character, fixed time step, no post editing).
#
#   tools/capture_videos.sh [turntable] [motion] [face]        # default: all three
#
# UE_EXEC  optional runtime wrapper, see docs/build_and_import_instructions.md
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; OUT="$ROOT/presentation"; mkdir -p "$OUT"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
CLIENT="$ROOT/build/Linux/MorphRig.sh"; [ -x "$CLIENT" ] || { echo "package the client first: tools/build_linux.sh" >&2; exit 2; }
W=1920; H=1080
[ $# -gt 0 ] || set -- turntable motion face

for KIND in "$@"; do
  case "$KIND" in
    turntable) NAME=turntable ;;
    motion) NAME=motion_showcase ;;
    face) NAME=face_performance ;;
    *) echo "unknown film $KIND" >&2; exit 2 ;;
  esac
  PIPE="$TMP/$KIND.bgra"; mkfifo "$PIPE"
  AUDIO=(); MAP=(-map 0:v)
  # the speech clip starts on the first film frame, its audio starts with clip frame 0
  if [ "$KIND" = face ]; then AUDIO=(-i "$ROOT/source/audio/dialogue.wav"); MAP=(-map 0:v -map 1:a -c:a aac -b:a 160k); fi
  ffmpeg -loglevel error -y -f rawvideo -pixel_format bgra -video_size ${W}x${H} -framerate 30 -i "$PIPE" "${AUDIO[@]}" "${MAP[@]}" \
    -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart "$OUT/$NAME.mp4" &
  ENC=$!
  ${UE_EXEC:+"$UE_EXEC"} "$CLIENT" -RenderOffscreen -ResX=$W -ResY=$H -ForceRes -windowed -unattended -nosound -MorphCapture="$KIND" -MorphOut="$PIPE" > "$TMP/$KIND.log" 2>&1 || { tail -5 "$TMP/$KIND.log" >&2; kill $ENC 2>/dev/null || true; exit 1; }
  wait $ENC
  echo "$NAME.mp4: $(ffprobe -v error -select_streams v -show_entries stream=nb_frames,duration -of csv=p=0 "$OUT/$NAME.mp4")"
done
