#!/usr/bin/env bash
# Put one custom clip on air as the break, once.
#
#   scripts/oneoff_break.sh <clip> [--keep-until HH:MM] [--no-dispatch]
#
# The clip becomes assets/custom-break.mp4 on main, a run is dispatched that asks
# for it (custom_break=true), and that run is sized to end before the following
# :50 so the clip is seen exactly once. The caller then takes the key over by
# cancelling the run that is streaming, which is a 10-25 second cut on the same
# broadcast and the same URL.
set -euo pipefail
SRC="${1:?clip path required}"
END_AT=""
DISPATCH=1
shift || true
while [ $# -gt 0 ]; do
  case "$1" in
    --keep-until) END_AT="$2"; shift 2 ;;
    --no-dispatch) DISPATCH=0; shift ;;
    *) echo "unknown arg $1" >&2; exit 2 ;;
  esac
done
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"

[ -f "$SRC" ] || { echo "no such clip: $SRC" >&2; exit 2; }

DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$SRC")
DUR=${DUR%.*}
[ -n "$DUR" ] && [ "$DUR" -gt 0 ] || { echo "clip has no duration" >&2; exit 2; }
if [ "$DUR" -gt 600 ]; then echo "clip is ${DUR}s - the break cuts it to 600s"; fi
RES=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x "$SRC" | head -1)
BYTES=$(stat -c%s "$SRC")
echo "clip: ${DUR}s ${RES} ${BYTES} bytes"

# A big file makes every clone slower for good; keep the committed copy lean.
if [ "$BYTES" -gt 40000000 ]; then
  echo "clip is ${BYTES} bytes - re-encoding to a lean 1080p copy"
  ffmpeg -v error -y -i "$SRC" -an -vf "scale=1920:1080:flags=lanczos,setsar=1" \
    -c:v libx264 -profile:v high -level 4.1 -crf 23 -preset veryfast -pix_fmt yuv420p \
    assets/custom-break.mp4
else
  cp "$SRC" assets/custom-break.mp4
fi
ls -l assets/custom-break.mp4

git add assets/custom-break.mp4
git -c user.name="live" -c user.email="live@local" commit -q -m "break: the custom clip that takes the held card's place for one break"
git push -q origin main
echo "pushed $(git rev-parse --short HEAD)"

[ "$DISPATCH" -eq 1 ] || { echo "no dispatch asked"; exit 0; }

# How long the run may stream: until END_AT (Cairo, default 40 minutes from now),
# and never past the :50 that follows the break it plays at, so it plays once.
NOW=$(date +%s)
if [ -n "$END_AT" ]; then
  END=$(python3 -c "
import datetime,time,sys
o=7200
n=datetime.datetime.utcfromtimestamp(time.time()+o)
h,m=sys.argv[1].split(':')
t=n.replace(hour=int(h),minute=int(m),second=0,microsecond=0)
if t<=n: t+=datetime.timedelta(days=1)
print(int(t.timestamp())-o)" "$END_AT")
else
  END=$((NOW+2400))
fi
DURATION=$((END-NOW))
[ "$DURATION" -gt 600 ] || { echo "only ${DURATION}s of run left - not dispatching" >&2; exit 3; }

PAT=$(cat .pat)
API=https://api.github.com/repos/bhvvccccccxcxe-web/yz-live
curl -s -X POST -H "Authorization: token $PAT" -H "Accept: application/vnd.github+json" \
  "$API/actions/workflows/live.yml/dispatches" \
  -d "{\"ref\":\"main\",\"inputs\":{\"duration\":\"$DURATION\",\"wait_for_slot\":\"false\",\"audio\":\"recitation\",\"card_hold\":\"0\",\"custom_break\":\"true\"}}" \
  -o /dev/null -w "dispatch http %{http_code}\n"
echo "dispatched: duration ${DURATION}s, custom_break=true"
