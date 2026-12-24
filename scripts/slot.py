import datetime, sys
now = datetime.datetime.now()
slots = [1, 10, 15, 20]
cands = []
for d in (-1, 0, 1):
    day = (now + datetime.timedelta(days=d)).date()
    for h in slots:
        cands.append(datetime.datetime.combine(day, datetime.time(h, 0)))
target = min(c for c in cands if c >= now - datetime.timedelta(minutes=30))
delay = max(0, int((target - now).total_seconds()))
if delay > 2400:
    delay = 0
print(delay)
