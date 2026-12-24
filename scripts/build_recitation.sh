#!/usr/bin/env bash
# Recitation bed: the full take of محمد القلاجي (3:39), from the file nourelquran.com
# serves on play-10166.html, a page that names the reciter.
#
# The clip is committed in the repo as assets/qalaji-full.m4a so the stream never
# depends on a tokenised download link that expires. This is the same 60 seconds
# that was uploaded to Studio as a private test and passed the copyright check.
set -euo pipefail

OUT="${1:-audio/recitation.mp3}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/../assets/qalaji-full.m4a"

mkdir -p "$(dirname "$OUT")"
[ -s "$SRC" ] || { echo "build_recitation: missing $SRC"; exit 1; }

ffmpeg -hide_banner -loglevel error -y -i "$SRC" -ar 48000 -ac 2 -c:a libmp3lame -b:a 128k "$OUT"

DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")"
echo "build_recitation: $OUT duration=$DUR"
awk -v d="$DUR" 'BEGIN{ if (d < 200) { print "build_recitation: only " d "s, wanted at least 200"; exit 1 } }'
echo "build_recitation: ok"
