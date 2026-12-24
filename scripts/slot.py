import os, time
# Fixed Cairo offset so the runner's own timezone can never move the clock.
OFFSET = int(os.environ.get("CAIRO_OFFSET_SECONDS", "7200"))
now = int(time.time()) + OFFSET
day = now - (now % 86400)
# slot hour -> seconds to stream from that slot (overlaps the next job by 90s)
PLAN = {10: 18090, 15: 18090, 20: 7290}
cands = []
for d in (-1, 0, 1):
    for h, dur in PLAN.items():
        t = day + d * 86400 + h * 3600
        if t >= now - 1800:
            cands.append((t, dur))
target, dur = min(cands)
delay = max(0, target - now)
if delay > 3000:
    delay = 0
print(delay, dur)
