#!/usr/bin/env bash
# Rotate cycle.mp4 so that playback starts at a given phase.
#
# Why this exists: `-ss N -stream_loop -1 -i cycle.mp4` does not loop the whole
# file, it rewinds to N and replays from there, so the background silently
# becomes a (3600-N) second loop and drifts away from the timer. Rotating the
# file once and looping it from 0 keeps every cycle exactly 3600s.
#
# The cut is a stream copy at a keyframe boundary (the cycle is encoded with
# -g 20 at 10fps, so keyframes sit every 2s), which keeps the rotated file
# exactly 3600s long - no drift per loop. The phase is rounded down to that
# boundary, so the picture can start at most 2s early, once.
set -euo pipefail

SRC="${1:-cycle.mp4}"
PHASE="${2:?phase seconds required}"
OUT="${3:-cycle_phase.mp4}"

[ -f "$SRC" ] || { echo "rotate_cycle: no $SRC" >&2; exit 2; }

TOTAL="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$SRC")"
TOTAL="${TOTAL%.*}"

PHASE=$(( PHASE % TOTAL ))
EVEN=$(( PHASE - PHASE % 2 ))
echo "rotate_cycle: phase ${PHASE}s -> cut at ${EVEN}s of ${TOTAL}s"

if [ "$EVEN" -eq 0 ]; then
  echo "rotate_cycle: phase is already 0, nothing to do"
  cp "$SRC" "$OUT"
  exit 0
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

FPS=10
ffmpeg -v error -y -ss "$EVEN" -i "$SRC" -frames:v $(( (TOTAL - EVEN) * FPS )) -c copy -avoid_negative_ts make_zero "$TMP/tail.mp4"
ffmpeg -v error -y -i "$SRC" -frames:v $(( EVEN * FPS )) -c copy -avoid_negative_ts make_zero "$TMP/head.mp4"
printf "file '%s'\nfile '%s'\n" "$TMP/tail.mp4" "$TMP/head.mp4" > "$TMP/list.txt"
ffmpeg -v error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy "$OUT"

GOT="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")"
FRAMES="$(ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames -of csv=p=0 "$OUT")"
echo "rotate_cycle: $OUT duration=$GOT frames=$FRAMES"
WANT=$(( TOTAL * 10 ))
[ "$FRAMES" = "$WANT" ] || { echo "rotate_cycle: rotated file has $FRAMES frames, wanted $WANT - refusing" >&2; exit 3; }
echo "rotate_cycle: ok"
