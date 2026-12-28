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
# The bed is every Murattal chapter he published, in mushaf order, downloaded
# one by one until it is longer than the longest run the scheduler can ask for,
# so the stream plays his recordings in order instead of one fixed surah.
#
# Usage: bash scripts/build_recitation_commons.sh [out.mp3]
set -euo pipefail

OUT="${1:-audio/recitation.mp3}"
WANT="${WANT:-21180}"
UA='yz-live-recitation/1.0 (https://github.com/bhvvccccccxcwe-web/yz-live)'
API='https://commons.wikimedia.org/w/api.php'

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# 1. List the category, keep the Murattal chapters, order them by chapter number.
python3 - "$API" "$UA" > "$TMP/urls.txt" <<'PY'
import json, re, sys, urllib.parse, urllib.request
api, ua = sys.argv[1], sys.argv[2]
q = urllib.parse.urlencode({"action": "query", "list": "categorymembers",
                            "cmtitle": "Category:Recitations of the Qur'an by Aaqib Azeez",
                            "cmlimit": "500", "format": "json"})
req = urllib.request.Request(api + "?" + q, headers={"User-Agent": ua})
data = json.load(urllib.request.urlopen(req, timeout=60))
names = [m["title"] for m in data.get("query", {}).get("categorymembers", [])]
rows = []
for n in names:
    m = re.search(r"Chapter (\d+),.*\(Murattal\)", n)
    if m:
        rows.append((int(m.group(1)), n))
rows.sort()
titles = [n for _, n in rows]
if not titles:
    sys.exit("no murattal chapters found")
for i in range(0, len(titles), 40):
    batch = titles[i:i+40]
    q = urllib.parse.urlencode({"action": "query", "titles": "|".join(batch),
                                "prop": "imageinfo", "iiprop": "url", "format": "json"})
    req = urllib.request.Request(api + "?" + q, headers={"User-Agent": ua})
    d = json.load(urllib.request.urlopen(req, timeout=60))
    got = {}
    for p in d.get("query", {}).get("pages", {}).values():
        ii = p.get("imageinfo")
        if ii:
            got[p["title"]] = ii[0]["url"].split("?")[0]
    for t in batch:
        if t in got:
            print(got[t])
PY

# 2. Download in order until the bed is long enough.
: > "$TMP/list.txt"
total=0
n=0
while read -r url; do
  [ -n "$url" ] || continue
  n=$((n+1))
  f="$TMP/p$n.mp3"
  curl -fsSL --retry 3 --retry-delay 2 -A "$UA" -o "$f" "$url" || { echo "skip $url"; continue; }
  d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f" || echo 0)
  total=$(python3 -c "print($total + float('${d:-0}'))")
  printf "file '%s'\n" "$f" >> "$TMP/list.txt"
  echo "part $n: +${d}s (total ${total}s)"
  if python3 -c "import sys; sys.exit(0 if float('$total') >= float('$WANT') else 1)"; then
    echo "bed is long enough after $n chapters"
    break
  fi
done < "$TMP/urls.txt"

# 3. Join. Same codec parameters throughout, so this is a stream copy.
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy "$TMP/bed.mp3"
DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$TMP/bed.mp3")"
echo "build_recitation: bed duration=${DUR}s from $n chapters"
# The stream feeds this file with -stream_loop -1, so a bed shorter than
# one run still covers it. Warn instead of failing the job.
awk -v d="$DUR" -v w="$WANT" 'BEGIN{ if (d + 0 < w + 0) { print "build_recitation: " d "s is shorter than one run (" w "s) - the stream loops it" } }'
mkdir -p "$(dirname "$OUT")"
mv "$TMP/bed.mp3" "$OUT"
echo "build_recitation: ok -> $OUT"
