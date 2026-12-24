#!/usr/bin/env bash
# Recitation bed for the live stream: Aaqib Azeez / عاقب عزيز.
#
# Rights: the reciter uploads his own recordings to Wikimedia Commons under
# CC0 1.0 (public domain dedication). The licence is stated on every file page
# ({{self|cc-zero}}) and on the category page, which also says the recordings
# are not registered with YouTube Content ID.
#   category: https://commons.wikimedia.org/wiki/Category:Recitations_of_the_Qur%27an_by_Aaqib_Azeez
#   licence:  https://creativecommons.org/publicdomain/zero/1.0/
#
# Four surahs, 23014 s (6 h 23 m) in total, longer than the longest run the
# scheduler can ask for (SLOT_MAX_SECONDS = 21180 s), so the bed never repeats
# inside a run. Chapter titles are resolved through the Commons API at build
# time, so a re-upload with a new hash path cannot break the build. The files
# are all 320 kbps CBR 44.1 kHz stereo, so the parts are joined with a stream
# copy: no re-encode, no quality loss, seconds to build.
#
# Usage: bash scripts/build_recitation_commons.sh [out.mp3]
set -euo pipefail

OUT="${1:-audio/recitation.mp3}"
WANT=21180
UA='yz-live-recitation/1.0 (https://github.com/bhvvccccccxcxe-web/yz-live)'
API='https://commons.wikimedia.org/w/api.php'

TITLES=(
  "File:Chapter 2, Al-Baqarah (Murattal) - Recitation of the Holy Qur'an.mp3"
  "File:Chapter 4, An-Nisa (Murattal) v2 - Recitation of the Holy Qur'an.mp3"
  "File:Chapter 5, Al-Ma'idah (Murattal) v2 - Recitation of the Holy Qur'an.mp3"
  "File:Chapter 6, Al-An'am (Murattal) v2 - Recitation of the Holy Qur'an.mp3"
)

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# 1. Resolve download URLs through the API.
python3 - "$API" "$UA" "$TMP/urls.txt" "${TITLES[@]}" <<'PY'
import json, sys, urllib.parse, urllib.request
api, ua, out = sys.argv[1], sys.argv[2], sys.argv[3]
titles = sys.argv[4:]
q = urllib.parse.urlencode({"action": "query", "titles": "|".join(titles),
                            "prop": "imageinfo", "iiprop": "url", "format": "json"})
req = urllib.request.Request(api + "?" + q, headers={"User-Agent": ua})
data = json.load(urllib.request.urlopen(req, timeout=60))
pages = data.get("query", {}).get("pages", {})
urls = {p.get("title"): p["imageinfo"][0]["url"] for p in pages.values() if p.get("imageinfo")}
missing = [t for t in titles if t not in urls]
if missing:
    sys.exit("build_recitation: not found on Commons: " + "; ".join(missing))
with open(out, "w") as fh:
    for t in titles:
        fh.write(urls[t].split("?")[0] + "\n")
PY

# 2. Download the parts in parallel.
pids=()
n=0
while read -r url; do
  n=$((n + 1))
  curl -fsSL --retry 3 --retry-delay 2 -A "$UA" -o "$TMP/part$n.mp3" "$url" &
  pids+=("$!")
done < "$TMP/urls.txt"

fail=0
for p in "${pids[@]}"; do
  wait "$p" || fail=1
done
[ "$fail" -eq 0 ] || { echo "build_recitation: a download failed"; exit 1; }

: > "$TMP/list.txt"
for f in "$TMP"/part*.mp3; do
  [ -s "$f" ] || { echo "build_recitation: empty part $f"; exit 1; }
  printf "file '%s'\n" "$f" >> "$TMP/list.txt"
done

# 3. Join. Identical codec parameters throughout, so this is a stream copy.
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy "$TMP/bed.mp3"

DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$TMP/bed.mp3")"
echo "build_recitation: bed duration=${DUR}s"
awk -v d="$DUR" -v w="$WANT" 'BEGIN{ if (d + 0 < w + 0) { print "build_recitation: " d "s is shorter than one run (" w "s)"; exit 1 } }'

mkdir -p "$(dirname "$OUT")"
mv "$TMP/bed.mp3" "$OUT"
echo "build_recitation: ok -> $OUT"
