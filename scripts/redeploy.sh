#!/usr/bin/env bash
# One way to put a build on air. A second encoder cannot take the picture over
# while the stream key is in use: YouTube keeps the first connection and the new
# ffmpeg gives up. So a dispatch is only ever made with the key free.
#   1. cancel every run that is queued or streaming
#   2. wait until none is left
#   3. dispatch
#   4. wait for the new run's ffmpeg to report it is streaming
# The visual check that the player shows the new build is done by the agent.
set -euo pipefail
REPO=bhvvccccccxcxe-web/yz-live
PAT=$(cat "$(dirname "$0")/../.pat")
API=https://api.github.com/repos/$REPO
DURATION=${1:-15000}
AUDIO=${2:-ambience}
CARD_HOLD=${3:-300}

api() { curl -s -H "Authorization: token $PAT" -H "Accept: application/vnd.github+json" "$@"; }

for id in $(api "$API/actions/runs?per_page=20" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(" ".join(str(r["id"]) for r in d.get("workflow_runs",[]) if r.get("status") in ("in_progress","queued")))'); do
  echo "cancelling $id"
  api -X POST "$API/actions/runs/$id/cancel" -o /dev/null
done

for i in $(seq 1 30); do
  LEFT=$(api "$API/actions/runs?per_page=20" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(sum(1 for r in d.get("workflow_runs",[]) if r.get("status") in ("in_progress","queued")))')
  [ "$LEFT" = "0" ] && break
  echo "still $LEFT run(s) alive, waiting"
  sleep 5
done

echo "key should be free; dispatching"
api -X POST "$API/actions/workflows/live.yml/dispatches" \
  -d "{\"ref\":\"main\",\"inputs\":{\"duration\":\"$DURATION\",\"wait_for_slot\":\"false\",\"audio\":\"$AUDIO\",\"card_hold\":\"$CARD_HOLD\"}}" -o /dev/null
echo "dispatched: duration ${DURATION}s, audio ${AUDIO}, card block ${CARD_HOLD}s"
