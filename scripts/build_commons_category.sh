#!/usr/bin/env bash
# Build a recitation bed out of a Wikimedia Commons category whose files are
# self-published under a free licence (the category page states the licence).
# Usage: bash scripts/build_commons_category.sh "<Category name>" [out.mp3]
set -euo pipefail
CAT="${1:?category name}"
OUT="${2:-audio/bed.mp3}"
WANT="${WANT:-1800}"
UA="yz-live/1.0 (https://github.com/bhvvccccccxcxe-web/yz-live)"
API="https://commons.wikimedia.org/w/api.php"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

curl -fsS -A "$UA" -G "$API" \
  --data-urlencode action=query --data-urlencode list=categorymembers \
  --data-urlencode "cmtitle=Category:${CAT}" --data-urlencode cmtype=file \
  --data-urlencode cmlimit=50 --data-urlencode format=json > "$TMP/list.json"
python3 - "$TMP/list.json" > "$TMP/titles.txt" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
for m in d.get("query",{}).get("categorymembers",[]):
    print(m["title"])
PY
echo "commons: $(wc -l < "$TMP/titles.txt") files listed in Category:${CAT}"

total=0; n=0; : > "$TMP/files.txt"
while read -r title; do
  [ -n "$title" ] || continue
  url=$(curl -fsS -A "$UA" -G "$API" \
    --data-urlencode action=query --data-urlencode prop=imageinfo \
    --data-urlencode iiprop=url --data-urlencode "titles=${title}" \
    --data-urlencode format=json \
    | python3 -c "import sys,json;d=json.load(sys.stdin);p=list(d['query']['pages'].values())[0];print(p['imageinfo'][0]['url'].split('?')[0])") || { echo "no url for ${title}"; continue; }
  n=$((n+1)); f="$TMP/p${n}.ogg"
  curl -fsSL -A "$UA" --retry 3 --retry-delay 2 -o "$f" "$url" || { echo "skip ${title}"; continue; }
  d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f" || echo 0)
  total=$(python3 -c "print($total + float('${d:-0}'))")
  printf "file '%s'\n" "$f" >> "$TMP/files.txt"
  echo "part ${n}: ${title} +${d}s (total ${total}s)"
  if python3 -c "import sys; sys.exit(0 if float('$total') >= float('$WANT') else 1)"; then break; fi
done < "$TMP/titles.txt"

[ -s "$TMP/files.txt" ] || { echo "commons: nothing downloaded"; exit 1; }
mkdir -p "$(dirname "$OUT")"
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$TMP/files.txt" \
  -c:a libmp3lame -b:a 96k -ar 44100 "$OUT"
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")
echo "commons: bed ${D}s from ${n} files -> ${OUT}"
