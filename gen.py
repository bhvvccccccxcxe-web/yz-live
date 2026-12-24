import sys, os, time, datetime
from PIL import Image, ImageDraw, ImageFont

AR = "٠١٢٣٤٥٦٧٨٩"
def ar(n): return "".join(AR[int(c)] for c in str(n))
def pad2(n): return ("0"+str(n)) if n < 10 else str(n)

W, H = 1280, 720
HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "fonts") + "/"
if not os.path.exists(FD + "NotoKufiArabic-Bold.ttf"):
    FD = "/usr/share/fonts/truetype/noto/"
f_time  = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", 89)
f_label = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 22)
f_cycle = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 11)
f_clock = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 13)

BASE = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "backdrop.png")).convert("RGB")

STUDY = 50*60
BREAK = 10*60
CYCLE = STUDY + BREAK
INK = (247,238,226)
CAIRO_OFFSET = int(os.environ.get("CAIRO_OFFSET_SECONDS", "7200"))

def now_local():
    # Derived from the epoch plus a fixed offset, so the runner's own timezone can never move the clock.
    return datetime.datetime.utcfromtimestamp(time.time() + CAIRO_OFFSET)

def state_for(now):
    d = now.replace(hour=10, minute=0, second=0, microsecond=0)
    if now < d: d -= datetime.timedelta(days=1)
    elapsed = int((now - d).total_seconds())
    idx = elapsed % CYCLE
    rnd = elapsed // CYCLE + 1
    if idx < STUDY: return "study", STUDY - idx, rnd
    return "break", CYCLE - idx, rnd

def ink_layer(w, h):
    return Image.new("RGBA", (w, h), (0,0,0,0))

def text_layer(txt, font, color, direction=None):
    tmp = ink_layer(1000, 200)
    d = ImageDraw.Draw(tmp)
    kw = {"anchor": "ls"}
    if direction: kw["direction"] = direction
    d.text((60, 150), txt, font=font, fill=color, **kw)
    bb = tmp.getbbox()
    return tmp.crop(bb) if bb else None

def paste_center(canvas, layer, cx, cy):
    if layer is None: return
    canvas.paste(layer, (int(round(cx - layer.width/2)), int(round(cy - layer.height/2))), layer)

def timer_layer(rem):
    m, s = rem//60, rem % 60
    p1, p2 = ar(pad2(m)), ar(pad2(s))
    tmp = ink_layer(700, 200)
    d = ImageDraw.Draw(tmp)
    w1 = d.textlength(p1, font=f_time)
    w2 = d.textlength(p2, font=f_time)
    g1, cw, g2 = 17, 12, 15
    x = 60; base_y = 160
    d.text((x, base_y), p1, font=f_time, fill=INK+(255,), anchor="ls", direction="ltr")
    cx = x + w1 + g1
    d.rectangle([cx, base_y-60, cx+cw, base_y-48], fill=INK+(255,))
    d.rectangle([cx, base_y-27, cx+cw, base_y-15], fill=INK+(255,))
    d.text((cx+cw+g2, base_y), p2, font=f_time, fill=INK+(255,), anchor="ls", direction="ltr")
    bb = tmp.getbbox()
    return tmp.crop(bb)

def clock_layer(now):
    h = now.hour
    suffix = "ص" if h < 12 else "م"
    h12 = h % 12 or 12
    txt = ar(h12) + ":" + ar(pad2(now.minute)) + " " + suffix
    return text_layer(txt, f_clock, (247,238,226,140), direction="rtl")

def build(now):
    st, rem, rnd = state_for(now)
    fr = BASE.copy()
    paste_center(fr, timer_layer(rem), 640, 237.5)
    if st == "study":
        lab, col = "وقت المذاكرة", (255,217,160,255)
    else:
        lab, col = "وقت الراحة", (169,230,217,255)
    paste_center(fr, text_layer(lab, f_label, col), 640, 64.8)
    paste_center(fr, text_layer("الجولة " + ar(rnd), f_cycle, (247,238,226,107)), 572, 682.5)
    paste_center(fr, clock_layer(now), 71, 36.5)
    return fr

def main():
    out = sys.stdout.buffer
    duration = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    start = time.time()
    nxt = start
    n = 0
    while True:
        now = now_local()
        fr = build(now)
        data = fr.tobytes()
        while time.time() >= nxt:
            out.write(data); out.flush()
            nxt += 1.0
            n += 1
        if duration and time.time() - start >= duration: break
        time.sleep(max(0.0, min(0.25, nxt - time.time())))

if __name__ == "__main__":
    main()
