#!/usr/bin/env bash
# Build cycle.mp4: one full 50-minute study block + 10-minute break block,
# cut frame-exactly so the stream can loop it forever and seek to any phase.
#
# Study block  = loop.mp4 repeated to exactly 30000 frames (50:00 at 10fps)
# Break block  = break-start (once) + break-hold (still, held) + break-end (once)
#                padded to exactly 6000 frames (10:00 at 10fps)
#
# A sixth argument replaces the held card with a one-off custom clip: the clip
# plays from the head of the break and the still covers whatever is left of the
# 10 minutes, so a 40-second clip costs nothing and a 10-minute one fills it.
#
# All pieces are stream-copied into the cycle, so building an hour costs
# seconds. Only the study tail is re-encoded, because a stream copy cannot
# cut mid-clip.
#
# Exits non-zero if any input is missing or the arithmetic does not land,
# so the caller can fall back to streaming the study clip alone.
set -euo pipefail

STUDY="${1:-loop.mp4}"
START="${2:-scene/break-start.mp4}"
HOLD="${3:-scene/break-hold.png}"
END="${4:-scene/break-end.mp4}"
OUT="${5:-cycle.mp4}"
CUSTOM="${6:-}"

FPS=10
STUDY_FRAMES=$((50 * 60 * FPS))   # 30000
BREAK_FRAMES=$((10 * 60 * FPS))   # 6000

for f in "$STUDY" "$START" "$HOLD" "$END"; do
  [ -f "$f" ] || { echo "build_cycle: missing $f" >&2; exit 2; }
done

rm -f "${OUT%.mp4}.custom_frames" "${OUT%.mp4}_audio.m4a"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

enc() {  # re-encode to the params the study clip uses, so concat -c copy works
  local out="$1"; shift
  ffmpeg -v error -y "$@" -r "$FPS" -c:v libx264 -profile:v high -level 3.1 \
    -pix_fmt yuv420p -g 20 -crf 18 -preset veryfast "$out"
}

probe_frames() {
  # container frame count when present (instant); decode only as a fallback
  local n
  n="$(ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames -of csv=p=0 "$1" 2>/dev/null || true)"
  case "$n" in
    ''|*[!0-9]*)
      n="$(ffprobe -v error -select_streams v:0 -count_frames \
        -show_entries stream=nb_read_frames -of csv=p=0 "$1")" ;;
  esac
  printf '%s' "$n"
}

probe_dur() {
  ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"
}

# --- study block -------------------------------------------------------------
SF="$(probe_frames "$STUDY")"
[ "$SF" -gt 0 ] || { echo "build_cycle: study clip has no frames" >&2; exit 3; }
FULL=$((STUDY_FRAMES / SF))
TAIL=$((STUDY_FRAMES % SF))
echo "build_cycle: study $SF frames -> $FULL full loops + $TAIL frame tail"

: > "$TMP/list.txt"
i=0
while [ "$i" -lt "$FULL" ]; do
  printf "file '%s'\n" "$(cd "$(dirname "$STUDY")" && pwd)/$(basename "$STUDY")" >> "$TMP/list.txt"
  i=$((i + 1))
done
if [ "$TAIL" -gt 0 ]; then
  enc "$TMP/tail.mp4" -i "$STUDY" -frames:v "$TAIL"
  got="$(probe_frames "$TMP/tail.mp4")"
  [ "$got" -eq "$TAIL" ] || { echo "build_cycle: tail $got frames, wanted $TAIL" >&2; exit 4; }
  printf "file '%s'\n" "$TMP/tail.mp4" >> "$TMP/list.txt"
fi

# --- break block -------------------------------------------------------------
enc "$TMP/start.mp4" -i "$START"
enc "$TMP/end.mp4" -i "$END"
SFR="$(probe_frames "$TMP/start.mp4")"
EFR="$(probe_frames "$TMP/end.mp4")"
HFR=$((BREAK_FRAMES - SFR - EFR))
[ "$HFR" -gt 0 ] || { echo "build_cycle: break clips too long ($SFR + $EFR >= $BREAK_FRAMES frames)" >&2; exit 5; }
echo "build_cycle: break start $SFR + hold $HFR + end $EFR = $BREAK_FRAMES frames"

# One-off custom break: encode the clip to the cycle's params and cut it to the
# frames the break has free, so the concat stays a stream copy.
CFR=0
if [ -n "$CUSTOM" ] && [ -f "$CUSTOM" ]; then
  enc "$TMP/custom.mp4" -i "$CUSTOM" -vf "scale=1920:1080:flags=lanczos,setsar=1" -frames:v "$HFR"
  CFR="$(probe_frames "$TMP/custom.mp4")"
  case "$CFR" in ''|*[!0-9]*) CFR=0 ;; esac
  if [ "$CFR" -le 0 ]; then
    echo "build_cycle: custom break produced no frames - streaming the normal break" >&2
    CFR=0
  elif [ "$CFR" -gt "$HFR" ]; then
    CFR="$HFR"
  fi
  echo "build_cycle: custom break $CFR frames, hold covers the other $((HFR - CFR))"
  # The clip's own sound goes onto a track that sits on the cycle's timeline, so
  # the encoder can loop it together with the picture. Sound and picture then
  # share one clock and cannot drift apart, whatever the machine is doing.
  ACYCLE="${OUT%.mp4}_audio.m4a"
  CYCLE_SECS=$(( (STUDY_FRAMES + BREAK_FRAMES) / FPS ))
  ADELAY_MS=$(( (STUDY_FRAMES + SFR) * 1000 / FPS ))
  ffmpeg -v error -y -f lavfi -i "anullsrc=r=48000:cl=stereo:d=${CYCLE_SECS}" -i "$CUSTOM" \
    -filter_complex "[1:a]aresample=48000,aformat=channel_layouts=stereo,adelay=${ADELAY_MS}:all=1[ca];[0:a][ca]amix=inputs=2:duration=first:normalize=0,atrim=0:${CYCLE_SECS}[a]" \
    -map "[a]" -c:a aac -b:a 128k "$ACYCLE"
  echo "build_cycle: clip sound on the cycle timeline at ${ADELAY_MS}ms -> $ACYCLE"
  # the clip starts after the break-start transition, so the overlay that draws
  # over the picture has to blank from that offset, not from the head of the break
  printf '%s %s\n' "$SFR" "$CFR" > "${OUT%.mp4}.custom_frames"
fi

# The hold is a still, so it is encoded once as a 10s unit and repeated in the
# concat list. Encoding the full 9-10 minutes in one go means decoding the PNG
# once per frame, which takes minutes; repeating an identical clip is instant
# and has no seam because every frame is the same picture.
printf "file '%s'\n" "$TMP/start.mp4" >> "$TMP/list.txt"
if [ "$CFR" -gt 0 ]; then
  printf "file '%s'\n" "$TMP/custom.mp4" >> "$TMP/list.txt"
  HFR=$((HFR - CFR))
fi
HUNIT=100
HK=$((HFR / HUNIT))
HREM=$((HFR % HUNIT))
if [ "$HK" -gt 0 ]; then
  enc "$TMP/hold_unit.mp4" -loop 1 -i "$HOLD" -frames:v "$HUNIT" -preset ultrafast
  got="$(probe_frames "$TMP/hold_unit.mp4")"
  [ "$got" -eq "$HUNIT" ] || { echo "build_cycle: hold unit $got frames, wanted $HUNIT" >&2; exit 6; }
  i=0
  while [ "$i" -lt "$HK" ]; do
    printf "file '%s'\n" "$TMP/hold_unit.mp4" >> "$TMP/list.txt"
    i=$((i + 1))
  done
fi
if [ "$HREM" -gt 0 ]; then
  enc "$TMP/hold_rem.mp4" -loop 1 -i "$HOLD" -frames:v "$HREM" -preset ultrafast
  got="$(probe_frames "$TMP/hold_rem.mp4")"
  [ "$got" -eq "$HREM" ] || { echo "build_cycle: hold tail $got frames, wanted $HREM" >&2; exit 6; }
  printf "file '%s'\n" "$TMP/hold_rem.mp4" >> "$TMP/list.txt"
fi
printf "file '%s'\n" "$TMP/end.mp4" >> "$TMP/list.txt"

# --- assemble ----------------------------------------------------------------
ffmpeg -v error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy "$OUT"
TOTAL="$(probe_frames "$OUT")"
DUR="$(probe_dur "$OUT")"
WANT=$((STUDY_FRAMES + BREAK_FRAMES))
echo "build_cycle: $OUT frames=$TOTAL duration=$DUR (wanted $WANT)"
[ "$TOTAL" -eq "$WANT" ] || { echo "build_cycle: frame count off by $((TOTAL - WANT))" >&2; exit 7; }
echo "build_cycle: ok"
