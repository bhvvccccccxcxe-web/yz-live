import time, sys
# Fixed Cairo offset, independent of the runner's own timezone.
OFFSET = int(__import__("os").environ.get("CAIRO_OFFSET_SECONDS", "7200"))
now = int(time.time()) + OFFSET          # seconds in "Cairo wall clock" since epoch
day = now - (now % 86400)                # start of the Cairo day
slots = [1, 10, 15, 20]
cands = []
for d in (-1, 0, 1):
    for h in slots:
        cands.append(day + d * 86400 + h * 3600)
target = min(c for c in cands if c >= now - 1800)
delay = max(0, target - now)
if delay > 2400:
    delay = 0
print(delay)
