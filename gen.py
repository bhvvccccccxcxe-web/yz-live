import sys, os, time, datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter

AR = "٠١٢٣٤٥٦٧٨٩"
def ar(n): return "".join(AR[int(c)] for c in str(n))
def pad2(n): return ("0"+str(n)) if n < 10 else str(n)

W, H = 1080, 1920
HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "fonts") + "/"
if not os.path.exists(FD + "NotoKufiArabic-Bold.ttf"):
    FD = "/usr/share/fonts/truetype/noto/"

f_time  = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", 150)
f_label = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 74)
f_cycle = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 54)
f_clock = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 30)
f_credit = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 40)

STUDY = 50*60
BREAK = 10*60
CYCLE = STUDY + BREAK
INK = (247,238,226)
AMBER = (232,167,90)
TEAL = (169,230,217)
CAIRO_OFFSET = int(os.environ.get("CAIRO_OFFSET_SECONDS", "7200"))

CX, CY, R = 540, 640, 300

def now_local():
    # epoch + fixed offset: the machine's own timezone can never move the clock
    return datetime.datetime.utcfromtimestamp(time.time() + CAIRO_OFFSET)

def phase_seconds(now=None, cycle=3600):
    """Seconds into the 60-minute study/break cycle, measured from the 10:00 anchor.

    The cycle file is built to start at a study block, so seeking the background
    video by this value puts the picture exactly where the timer overlay says it
    should be. Both read the same wall clock, so they cannot drift apart.
    """
    now = now or now_local()
    d = now.replace(hour=10, minute=0, second=0, microsecond=0)
    if now < d:
        d -= datetime.timedelta(days=1)
    return int((now - d).total_seconds()) % cycle

def state_for(now):
    d = now.replace(hour=10, minute=0, second=0, microsecond=0)
    if now < d: d -= datetime.timedelta(days=1)
    elapsed = int((now - d).total_seconds())
    idx = elapsed % CYCLE
    rnd = elapsed // CYCLE + 1
    if idx < STUDY: return "study", STUDY - idx, rnd
    return "break", CYCLE - idx, rnd

def ring_layer(color):
    glow = Image.new("RGBA", (W,H), (0,0,0,0))
    d = ImageDraw.Draw(glow)
    d.ellipse([CX-R-8, CY-R-8, CX+R+8, CY+R+8], outline=color+(70,), width=30)
    glow = glow.filter(ImageFilter.GaussianBlur(20))
    base = Image.new("RGBA", (W,H), (0,0,0,0))
    d2 = ImageDraw.Draw(base)
    d2.ellipse([CX-R, CY-R, CX+R, CY+R], outline=color+(210,), width=9)
    return Image.alpha_composite(glow, base)

def scrim_layer():
    """Soft dark vignette behind the timer block so the type reads over the scene.

    Full bleed means the picture runs edge to edge, so contrast comes from a
    blurred ellipse rather than a panel with visible edges.
    """
    lay = Image.new("RGBA", (W,H), (0,0,0,0))
    d = ImageDraw.Draw(lay)
    d.ellipse([CX-470, CY-560, CX+470, CY+520], fill=(8,7,6,140))
    return lay.filter(ImageFilter.GaussianBlur(90))

SCRIM = scrim_layer()

RING_STUDY = ring_layer(AMBER)
RING_BREAK = ring_layer(TEAL)

def ink_layer(w, h):
    return Image.new("RGBA", (w,h), (0,0,0,0))

def text_layer(txt, font, color, direction=None):
    tmp = ink_layer(1700, 460)
    d = ImageDraw.Draw(tmp)
    kw = {"anchor": "ls"}
    if direction: kw["direction"] = direction
    d.text((80, 340), txt, font=font, fill=color, **kw)
    bb = tmp.getbbox()
    return tmp.crop(bb) if bb else None

def paste_center(canvas, layer, cx, cy):
    if layer is None: return
    canvas.alpha_composite(layer, (int(round(cx - layer.width/2)), int(round(cy - layer.height/2))))

def timer_layer(rem):
    m, s = rem//60, rem % 60
    p1, p2 = ar(pad2(m)), ar(pad2(s))
    tmp = ink_layer(1200, 420)
    d = ImageDraw.Draw(tmp)
    w1 = d.textlength(p1, font=f_time)
    w2 = d.textlength(p2, font=f_time)
    g1, cw, g2 = 26, 18, 22
    x = 80; base_y = 330
    d.text((x, base_y), p1, font=f_time, fill=INK+(255,), anchor="ls", direction="ltr")
    cx = x + w1 + g1
    d.rectangle([cx, base_y-104, cx+cw, base_y-84], fill=INK+(255,))
    d.rectangle([cx, base_y-48, cx+cw, base_y-28], fill=INK+(255,))
    d.text((cx+cw+g2, base_y), p2, font=f_time, fill=INK+(255,), anchor="ls", direction="ltr")
    bb = tmp.getbbox()
    return tmp.crop(bb)

def clock_layer(now):
    h = now.hour
    suffix = "ص" if h < 12 else "م"
    h12 = h % 12 or 12
    return text_layer(ar(h12) + ":" + ar(pad2(now.minute)) + " " + suffix, f_clock, (247,238,226,190), direction="rtl")

def build(now):
    st, rem, rnd = state_for(now)
    study = st == "study"
    fr = SCRIM.copy()
    fr.alpha_composite(RING_STUDY if study else RING_BREAK)
    paste_center(fr, timer_layer(rem), CX, CY)
    paste_center(fr, text_layer("وقت المذاكرة" if study else "وقت الراحة", f_label,
                               (255,217,160,255) if study else (169,230,217,255)), CX, CY-R-96)
    paste_center(fr, text_layer("الجولة " + ar(rnd), f_cycle, (247,238,226,255)), CX, CY+R+86)
    paste_center(fr, text_layer("تلاوة عادل الكلباني", f_credit, (247,238,226,205)), CX, CY+R+160)
    paste_center(fr, text_layer("يلا نذاكر", f_cycle, (247,238,226,200)), CX, H-120)
    paste_center(fr, clock_layer(now), 150, H-120)
    return fr

def main():
    out = sys.stdout.buffer
    duration = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    start = time.time()
    nxt = start
    while True:
        fr = build(now_local())
        data = fr.tobytes()
        while time.time() >= nxt:
            out.write(data); out.flush()
            nxt += 1.0
        if duration and time.time() - start >= duration: break
        time.sleep(max(0.0, min(0.25, nxt - time.time())))

if __name__ == "__main__":
    main()
