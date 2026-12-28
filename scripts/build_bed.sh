#!/usr/bin/env bash
# Build the recitation bed for one stream of the multi-stream setup.
# Free licences, stated on each source page:
#   aqib     CC0, uploaded by the reciter himself on Wikimedia Commons
#   omar     Omar Rabie's own recording, published on yallanzaker (owner holds permission)
#   khazi    CC0, uploaded by the reciter himself on archive.org
#   awaysheh CC0, uploaded by the reciter himself on archive.org
# Usage: bash scripts/build_bed.sh <id> [out.mp3]
set -euo pipefail
ID="${1:?reciter id}"
OUT="${2:-audio/bed.mp3}"
DIR="$(dirname "$OUT")"
mkdir -p "$DIR"

ia_download() { # item-id, filename match, out
  local item="$1" match="$2" out="$3"
  local url
  url=$(curl -fsS "https://archive.org/metadata/${item}" | python3 -c "
import sys,json
d=json.load(sys.stdin)
names=[f['name'] for f in d['files'] if f['name'].lower().endswith(('.mp3','.ogg')) and sys.argv[1].lower() in f['name'].lower()]
print('https://archive.org/download/%s/%s' % (sys.argv[2], names[0].replace(' ','%20')))
" "$match" "$item")
  echo "downloading $url"
  curl -fsSL --retry 3 -o "$out" "$url"
}

case "$ID" in
  aqib)
    bash scripts/build_recitation_commons.sh "$OUT"
    printf '%s' "تلاوة عاقب عزيز" > "$DIR/credit.txt"
    ;;
  omar)
    # All nine recordings on his reciter page, in the order the page lists them,
    # joined into one bed the stream loops.
    BASE="http://yallanzaker.byethost10.com/reciters/audio"
    TMPD=$(mktemp -d)
    i=0
    for f in maryam1 maryam2 baqara baqara2 muzzammil naziat shuara sharh yusuf; do
      i=$((i+1))
      if curl -fsSL --retry 3 --retry-delay 2 -o "$TMPD/p$i.mp3" "$BASE/$f.mp3" && [ -s "$TMPD/p$i.mp3" ]; then
        printf "file '%s'\n" "$TMPD/p$i.mp3" >> "$TMPD/list.txt"
      else
        echo "omar: could not fetch $f.mp3"
      fi
    done
    if [ ! -s "$TMPD/list.txt" ]; then
      echo "omar: site audio unreachable, using the committed take"
      cp assets/omar-rabie-maryam-clean.mp3 "$OUT"
      rm -rf "$TMPD"
      printf '%s' "تلاوة عمر ربيع" > "$DIR/credit.txt"
      exit 0
    fi
    ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$TMPD/list.txt" -c:a libmp3lame -b:a 128k "$OUT"
    rm -rf "$TMPD"
    printf '%s' "تلاوة عمر ربيع" > "$DIR/credit.txt"
    ;;
  khazi)
    ia_download "6.-surah-al-anaam" "ana" "$OUT"
    printf '%s' "تلاوة خازي محمد أويس" > "$DIR/credit.txt"
    ;;
  awaysheh)
    ia_download "01-04" "01-04.mp3" "$OUT"
    printf '%s' "تلاوة عويشة" > "$DIR/credit.txt"
    ;;
  *)
    echo "build_bed: unknown reciter '$ID'"; exit 1;;
esac

D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")
echo "build_bed: $ID -> $OUT (${D}s) credit=$(cat "$DIR/credit.txt")"
awk -v d="$D" 'BEGIN{ if (d < 120) { print "build_bed: too short"; exit 1 } }'
