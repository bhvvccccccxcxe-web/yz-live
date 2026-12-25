import os, time
# Fixed Cairo offset so the runner's own timezone can never move the clock.
OFFSET = int(os.environ.get("CAIRO_OFFSET_SECONDS", "7200"))
# A scheduled fire lands this many seconds before its boundary.
GAP = int(os.environ.get("SLOT_GAP_SECONDS", "300"))
# Never ask for more than the job can stream inside GitHub's six-hour ceiling.
MAX = int(os.environ.get("SLOT_MAX_SECONDS", "21360"))
# Breaks sit at the quietest hours the analytics show, in Cairo time. Four runs
# cover the day, and GitHub kills a job at six hours, so the boundaries stay
# about six hours apart.
BOUNDARIES = (3, 9, 15, 21)
# The six-hour ceiling leaves about six minutes between the end of a run and the
# next one going live. A quiet hour gets a longer break: that run stops this many
# seconds earlier. 09:00 is the busiest hour of the day, so it takes the shortest
# break the ceiling allows.
EXTRA = {3: 120, 9: 0, 15: 120, 21: 120}

now = int(time.time()) + OFFSET
day = now - (now % 86400)

nxt = None
for d in (-1, 0, 1, 2):
    for h in BOUNDARIES:
        t = day + d * 86400 + h * 3600
        # a fire lands GAP seconds before a boundary: that boundary is the break
        # we are about to take, so the run has to reach the one after it
        if t > now + GAP and (nxt is None or t < nxt):
            nxt = t

dur = (nxt - GAP - now) if nxt else MAX
if dur > MAX:
    dur = MAX
if nxt is not None:
    dur -= EXTRA.get((nxt // 3600) % 24, 0)
if dur < 600:
    dur = 600
print(0, dur)
