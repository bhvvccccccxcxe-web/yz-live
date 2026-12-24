#!/usr/bin/env bash
# Build the stream's audio bed from nothing but ffmpeg's own generators.
#
# There is no downloaded audio anywhere in this chain: no recitation, no
# library track, nothing a rights holder can match. Soft noise over a low
# drone, one hour long, built so the file loops without a seam.
#
# Seamless by construction: ten extra seconds are synthesised, that tail is
# folded back over the head with a crossfade, and the result is stitched in
# front of the rest. When the file repeats, the sample after the last one
# continues the waveform the first ten seconds is still fading out, so there
# is no click and no level jump.
#
# Built in passes with small intermediates on purpose: the box has 1 GB of
# memory, and a single-pass graph that holds an hour of audio in flight gets
# killed. Every pass here streams.
set -euo pipefail

OUT="${1:-audio/ambience.flac}"
TOTAL=3600
XFADE=10
SRC_LEN=$((TOTAL + XFADE))

mkdir -p "$(dirname "$OUT")"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Pass 1: synthesise. Three layers -
#   rumble  brown noise, rolled off, the body of the bed
#   hiss    a little filtered white noise, reads as soft rain
#   drone   three low sines with a very slow tremolo, the pad
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "anoisesrc=color=brown:sample_rate=44100:amplitude=0.30:duration=${SRC_LEN}:seed=20261224" \
  -f lavfi -i "anoisesrc=color=white:sample_rate=44100:amplitude=0.05:duration=${SRC_LEN}:seed=7717" \
  -f lavfi -i "sine=frequency=55:sample_rate=44100:duration=${SRC_LEN}" \
  -f lavfi -i "sine=frequency=82.41:sample_rate=44100:duration=${SRC_LEN}" \
  -f lavfi -i "sine=frequency=110:sample_rate=44100:duration=${SRC_LEN}" \
  -filter_complex "\
    [0:a]lowpass=f=900,volume=0.9[rumble];\
    [1:a]highpass=f=1800,lowpass=f=7000,volume=0.35[hiss];\
    [2:a]volume=0.030,tremolo=f=0.10:d=0.5[d1];\
    [3:a]volume=0.022,tremolo=f=0.11:d=0.5[d2];\
    [4:a]volume=0.016,tremolo=f=0.13:d=0.5[d3];\
    [d1][d2][d3]amix=inputs=3:normalize=0[drone];\
    [drone]lowpass=f=400[pad];\
    [rumble][hiss][pad]amix=inputs=3:normalize=0,\
      highpass=f=40,lowpass=f=9000,alimiter=limit=0.7,\
      aformat=sample_fmts=s16:sample_rates=44100:channel_layouts=stereo[bed]" \
  -map "[bed]" -c:a flac "$TMP/source.flac"

# Pass 2: the ten seconds that would sit after the end.
ffmpeg -hide_banner -loglevel error -y -ss "$TOTAL" -i "$TMP/source.flac" \
  -t "$XFADE" -c:a pcm_s16le "$TMP/tail.wav"

# Pass 3: head = the first ten seconds crossfaded with that tail.
ffmpeg -hide_banner -loglevel error -y -i "$TMP/source.flac" -i "$TMP/tail.wav" \
  -filter_complex "\
    [0:a]atrim=0:${XFADE},asetpts=N/SR/TB,afade=t=in:st=0:d=${XFADE}[h];\
    [1:a]afade=t=out:st=0:d=${XFADE}[t];\
    [h][t]amix=inputs=2:normalize=0,\
      aformat=sample_fmts=s16:sample_rates=44100:channel_layouts=stereo[head]" \
  -map "[head]" -c:a pcm_s16le "$TMP/head.wav"

# Pass 4: head followed by the rest of the hour.
ffmpeg -hide_banner -loglevel error -y -i "$TMP/head.wav" -i "$TMP/source.flac" \
  -filter_complex "[1:a]atrim=start=${XFADE}:end=${TOTAL},asetpts=N/SR/TB[rest];[0:a][rest]concat=n=2:v=0:a=1[out]" \
  -map "[out]" -c:a flac -ar 44100 -ac 2 "$OUT"

DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")"
echo "build_ambience: $OUT duration=$DUR"
case "$DUR" in
  "${TOTAL}.0"*|"${TOTAL}") echo "build_ambience: ok" ;;
  *) echo "build_ambience: duration $DUR, wanted ${TOTAL} - refusing" >&2; exit 3 ;;
esac
