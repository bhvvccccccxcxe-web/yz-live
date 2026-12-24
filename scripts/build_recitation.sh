#!/usr/bin/env bash
# Build the recitation bed: Adel Al-Kalbani (عادل الكلباني), murattal, from
# mp3quran's credited files.
#
# Every track is a direct file from cdn.mp3quran.net, whose page names the
# reciter. Nothing is taken from a re-upload.
#
# The six surahs are concatenated into one continuous file and normalised to a
# single format so the concat has no seams; the stream then loops that file.
set -euo pipefail

OUT="${1:-audio/recitation.mp3}"
BASE="https://cdn.mp3quran.net/audio/adel-kalbani/r1"
SURAHS="018 036 055 067 056 019"

mkdir -p "$(dirname "$OUT")"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

: > "$TMP/list.txt"
for s in $SURAHS; do
  f="$TMP/$s.mp3"
  if [ ! -s "$f" ]; then
    curl -fsSL --retry 5 --retry-delay 3 --max-time 900 -o "$f" "$BASE/$s.mp3"
  fi
  printf "file '%s'\n" "$f" >> "$TMP/list.txt"
done

# One continuous file, one sample rate, so the joins are clean.
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$TMP/list.txt" \
  -ar 44100 -ac 2 -c:a libmp3lame -b:a 96k "$OUT"

DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")"
echo "build_recitation: $OUT duration=$DUR"
awk -v d="$DUR" 'BEGIN{ if (d < 3000) { print "build_recitation: only " d "s, wanted at least 3000"; exit 1 } }'
echo "build_recitation: ok"
