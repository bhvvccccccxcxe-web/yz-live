import os, time
# Fixed Cairo offset so the runner's own timezone can never move the clock.
OFFSET = int(os.environ.get("CAIRO_OFFSET_SECONDS", "7200"))
# The stream stops this many seconds before each boundary, so the next scheduled
# fire lands on a free stream key and the break is short and deliberate.
GAP = int(os.environ.get("SLOT_GAP_SECONDS", "420"))
# Never ask for more than the job can stream inside GitHub's six-hour ceiling.
MAX = int(os.environ.get("SLOT_MAX_SECONDS", "20700"))

now = int(time.time()) + OFFSET
day = now - (now % 86400)
BOUNDARIES = (0, 6, 12, 18)          # Cairo hours: four breaks a day, six hours apart

nxt = None
for d in (-1, 0, 1, 2):
    for h in BOUNDARIES:
        t = day + d * 86400 + h * 3600
        if t > now and (nxt is None or t < nxt):
            nxt = t

dur = (nxt - GAP - now) if nxt else MAX
if dur > MAX:
    dur = MAX
if dur < 600:
    dur = 600
print(0, dur)
