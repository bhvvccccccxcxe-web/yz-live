#!/usr/bin/env bash
# Build the recitation bed for one stream of the multi-stream setup.
# Free licences, stated on each source page:
#   aqib     CC0, uploaded by the reciter himself on Wikimedia Commons
#   omar     Omar Rabie's own recording, published on yallanzaker (owner holds permission)
#   khazi    CC0, uploaded by the reciter himself on archive.org (creator field
#            names him; never an anonymous uploader)
# Usage: bash scripts/build_bed.sh <id> [out.mp3]
set -euo pipefail
ID="${1:?reciter id}"
OUT="${2:-audio/bed.mp3}"
DIR="$(dirname "$OUT")"
mkdir -p "$DIR"

# The runner caches the built bed between runs: khazi's comes from 115 files on
# Commons and takes a quarter of an hour to fetch, which kept his stream dark
# long after the other two were back. A cached bed is the same file, so reuse
# it and skip the download.
if [ -s "$OUT" ] && [ -s "$DIR/credit.txt" ] && [ "${FORCE_BED:-0}" != "1" ]; then
  D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT" 2>/dev/null || echo "?")
  echo "build_bed: reusing cached $OUT (${D}s) credit=$(cat "$DIR/credit.txt")"
  exit 0
fi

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
    # Surah Maryam, the full take. The 4.5-minute "clean" cut that used to sit
    # here was a continuous noise/music file with no pauses at all - Ahmed
    # listened to both and confirmed it was not recitation, so it is gone.
    # No network in this path: the stream never waits on the site.
    cp assets/guest-maryam.mp3 "$OUT"
    printf '%s' "تلاوة عمر ربيع" > "$DIR/credit.txt"
    ;;
  minshawi)
    # Sheikh Muhammad Siddiq El-Minshawi, from the Wikimedia Commons category
    # "Recitations of the Qur'an by Al Minshawi" (115 files, public-domain tag,
    # reviewed on Commons). The old archive.org compilation only carried a
    # Public Domain Mark from an anonymous uploader, which protects nothing.
    WANT="${WANT:-3600}" bash scripts/build_commons_category.sh \
      "Recitations of the Qur'an by Al Minshawi" "$OUT"
    printf '%s' "تلاوة المنشاوي" > "$DIR/credit.txt"
    ;;
  khazi)
    ia_download "6.-surah-al-anaam" "ana" "$OUT"
    printf '%s' "تلاوة خازي محمد أويس" > "$DIR/credit.txt"
    ;;
  *)
    echo "build_bed: unknown reciter '$ID'"; exit 1;;
esac

D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")
echo "build_bed: $ID -> $OUT (${D}s) credit=$(cat "$DIR/credit.txt")"
awk -v d="$D" 'BEGIN{ if (d < 120) { print "build_bed: too short"; exit 1 } }'
