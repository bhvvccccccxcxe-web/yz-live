#!/usr/bin/env bash
# Recitation bed for the live stream.
#
# Primary: Aaqib Azeez / عاقب عزيز, CC0 1.0, recordings he publishes himself on
# Wikimedia Commons (see scripts/build_recitation_commons.sh for the licence
# trail). Fallback: the committed take of محمد القلاجي, so a bad download can
# never cost a slot.
#
# The credit line the stream prints is read from audio/credit.txt, which this
# script writes to match whichever bed it produced.
set -euo pipefail

OUT="${1:-audio/recitation.mp3}"
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$(dirname "$OUT")"
CREDIT_FILE="$(dirname "$OUT")/credit.txt"

if bash "$HERE/build_recitation_commons.sh" "$OUT"; then
  printf '%s' "تلاوة عاقب عزيز" > "$CREDIT_FILE"
  echo "build_recitation: using Aaqib Azeez (CC0, Wikimedia Commons)"
  exit 0
fi

echo "build_recitation: Commons build failed - using the committed clip" >&2
SRC="$HERE/../assets/qalaji-full.m4a"
[ -s "$SRC" ] || { echo "build_recitation: missing $SRC"; exit 1; }

ffmpeg -hide_banner -loglevel error -y -i "$SRC" -ar 48000 -ac 2 -c:a libmp3lame -b:a 128k "$OUT"
DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")"
echo "build_recitation: $OUT duration=$DUR"
awk -v d="$DUR" 'BEGIN{ if (d < 200) { print "build_recitation: only " d "s, wanted at least 200"; exit 1 } }'
printf '%s' "تلاوة محمد القلاجي" > "$CREDIT_FILE"
echo "build_recitation: ok"
