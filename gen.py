import sys, os, time, datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter

AR = "٠١٢٣٤٥٦٧٨٩"
def ar(n): return "".join(AR[int(c)] for c in str(n))
def pad2(n): return ("0"+str(n)) if n < 10 else str(n)

W, H = 1280, 720
HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "fonts") + "/"
if not os.path.exists(FD + "NotoKufiArabic-Bold.ttf"):
    FD = "/usr/share/fonts/truetype/noto/"

f_time  = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", 66)
f_label = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 34)
f_cycle = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 26)
f_clock = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 14)
f_credit = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 20)

STUDY = 50*60
BREAK = 10*60
CYCLE = STUDY + BREAK
INK = (247,238,226)
AMBER = (232,167,90)
TEAL = (169,230,217)
CAIRO_OFFSET = int(os.environ.get("CAIRO_OFFSET_SECONDS", "7200"))
CREDIT = os.environ.get("CREDIT_TEXT", "").strip()
import json, threading, urllib.request, re as _re

TRIBUTE_URLS = {
    "study": "http://yalla-zaker.kesug.com/api.php?action=tribute&kind=study&range=today",
    "live":  "http://yalla-zaker.kesug.com/api.php?action=tribute&kind=live",
}
TRIBUTE_CACHE = os.environ.get("TRIBUTE_CACHE", "/tmp/tribute_cache.json")
TRIBUTE = {"study": [], "live": []}
TRIBUTE_EVERY = int(os.environ.get("TRIBUTE_EVERY", "180"))
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

def _load_cache():
    try:
        with open(TRIBUTE_CACHE, encoding="utf-8") as f:
            d = json.load(f)
        for k in TRIBUTE:
            v = d.get(k)
            if isinstance(v, list):
                TRIBUTE[k] = [(str(a)[:26], float(b)) for a, b in v if a is not None][:5]
    except Exception:
        pass

def _save_cache():
    try:
        with open(TRIBUTE_CACHE, "w", encoding="utf-8") as f:
            json.dump({k: [[a, b] for a, b in v] for k, v in TRIBUTE.items()}, f, ensure_ascii=False)
    except Exception:
        pass

def _norm(items):
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        name = None
        mins = None
        for k, v in it.items():
            kl = str(k).lower()
            if name is None and isinstance(v, str) and v.strip():
                if any(t in kl for t in ("name", "user", "display", "اسم", "nick")):
                    name = v
            if mins is None and isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
                if any(t in kl for t in ("min", "دقيق", "study", "watch", "total")):
                    mins = v
        if name is None:
            for k, v in it.items():
                if isinstance(v, str) and v.strip() and not _re.fullmatch(r"[\d\s:.,/-]+", v.strip()):
                    name = v
                    break
        if mins is None:
            for k, v in it.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                    mins = v
                    break
        if name and mins is not None:
            out.append((str(name).strip()[:26], float(mins)))
    return out

def _fetch(kind):
    req = urllib.request.Request(TRIBUTE_URLS[kind], headers={"User-Agent": UA, "Accept": "application/json, text/plain, */*", "Accept-Language": "ar,en"})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read().decode("utf-8", "replace")
    if raw.lstrip().startswith("<"):
        return None            # hosting challenge page: keep the last good list
    d = json.loads(raw)
    if isinstance(d, dict):
        cand = None
        for v in d.values():
            if isinstance(v, list) and v:
                cand = v
                break
        items = cand if cand is not None else []
    elif isinstance(d, list):
        items = d
    else:
        items = []
    rows = _norm(items)
    return rows[:5] if rows else None

def _poller():
    while True:
        for kind in ("study", "live"):
            try:
                rows = _fetch(kind)
                if rows:
                    TRIBUTE[kind] = rows
                    _save_cache()
            except Exception:
                pass
        time.sleep(max(60, TRIBUTE_EVERY))

_load_cache()


CX, CY, R = 268, 342, 122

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
    d.ellipse([CX-R-5, CY-R-5, CX+R+5, CY+R+5], outline=color+(70,), width=14)
    glow = glow.filter(ImageFilter.GaussianBlur(9))
    base = Image.new("RGBA", (W,H), (0,0,0,0))
    d2 = ImageDraw.Draw(base)
    d2.ellipse([CX-R, CY-R, CX+R, CY+R], outline=color+(210,), width=4)
    return Image.alpha_composite(glow, base)

RING_STUDY = ring_layer(AMBER)
RING_BREAK = ring_layer(TEAL)

def ink_layer(w, h):
    return Image.new("RGBA", (w,h), (0,0,0,0))

def text_layer(txt, font, color, direction=None):
    tmp = ink_layer(900, 200)
    d = ImageDraw.Draw(tmp)
    kw = {"anchor": "ls"}
    if direction: kw["direction"] = direction
    d.text((60, 150), txt, font=font, fill=color, **kw)
    bb = tmp.getbbox()
    return tmp.crop(bb) if bb else None

def paste_center(canvas, layer, cx, cy):
    if layer is None: return
    canvas.alpha_composite(layer, (int(round(cx - layer.width/2)), int(round(cy - layer.height/2))))

def timer_layer(rem):
    m, s = rem//60, rem % 60
    p1, p2 = ar(pad2(m)), ar(pad2(s))
    tmp = ink_layer(700, 200)
    d = ImageDraw.Draw(tmp)
    w1 = d.textlength(p1, font=f_time)
    w2 = d.textlength(p2, font=f_time)
    g1, cw, g2 = 13, 9, 11
    x = 60; base_y = 160
    d.text((x, base_y), p1, font=f_time, fill=INK+(255,), anchor="ls", direction="ltr")
    cx = x + w1 + g1
    d.rectangle([cx, base_y-46, cx+cw, base_y-37], fill=INK+(255,))
    d.rectangle([cx, base_y-21, cx+cw, base_y-12], fill=INK+(255,))
    d.text((cx+cw+g2, base_y), p2, font=f_time, fill=INK+(255,), anchor="ls", direction="ltr")
    bb = tmp.getbbox()
    return tmp.crop(bb)

def clock_layer(now):
    h = now.hour
    suffix = "ص" if h < 12 else "م"
    h12 = h % 12 or 12
    return text_layer(ar(h12) + ":" + ar(pad2(now.minute)) + " " + suffix, f_clock, (247,238,226,150), direction="rtl")


f_board_title = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", 19)
f_board_name  = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 21)
f_board_name1 = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", 21)
f_board_min   = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", 19)
LATIN_FD = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
if not os.path.exists(LATIN_FD):
    LATIN_FD = FD + "NotoKufiArabic-Regular.ttf"
f_latin      = ImageFont.truetype(LATIN_FD, 21)
f_latin_min  = ImageFont.truetype(LATIN_FD, 19)

def has_arabic(t):
    return any("\u0600" <= ch <= "\u06ff" for ch in t)

def draw_board(canvas, title, rows, x, y, w, compact=False):
    """A quiet panel: title, then up to len(rows) rows of name + minutes."""
    if not rows:
        return
    rows = rows[:3] if compact else rows[:5]
    pad = 12
    title_h = 24
    row_h = 26 if not compact else 23
    h = pad + title_h + row_h * len(rows) + pad - 4
    panel = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=14, fill=(10, 12, 16, 132), outline=(247, 238, 226, 40), width=1)
    canvas.alpha_composite(panel, (x, y))
    d2 = ImageDraw.Draw(canvas)
    # title, right aligned
    try:
        d2.text((x + w - pad, y + pad + title_h // 2), title, font=f_board_title, fill=(232, 167, 90, 220), anchor="rm", direction="rtl")
    except Exception:
        d2.text((x + w - pad, y + pad + title_h // 2), title, font=f_board_title, fill=(232, 167, 90, 220), anchor="rm")
    for i, (name, mins) in enumerate(rows):
        cy = y + pad + title_h + row_h * i + row_h // 2
        first = (i == 0)
        col = (255, 217, 160, 255) if first else (247, 238, 226, 215)
        fnt = f_board_name1 if first else f_board_name
        mfnt = f_latin_min
        mcol = (232, 167, 90, 235) if first else (247, 238, 226, 150)
        m = ar(int(mins)) + "د"
        try:
            d2.text((x + pad, cy), m, font=f_board_min, fill=mcol, anchor="lm", direction="rtl")
        except Exception:
            d2.text((x + pad, cy), m, font=f_board_min, fill=mcol, anchor="lm")
        nm = name if len(name) <= 22 else name[:21] + "…"
        if has_arabic(nm):
            try:
                d2.text((x + w - pad - 58, cy), nm, font=fnt, fill=col, anchor="rm", direction="rtl")
            except Exception:
                d2.text((x + w - pad - 58, cy), nm, font=fnt, fill=col, anchor="rm")
        else:
            d2.text((x + w - pad, cy), nm, font=f_latin, fill=col, anchor="rm")

def build(now):
    st, rem, rnd = state_for(now)
    study = st == "study"
    fr = (RING_STUDY if study else RING_BREAK).copy()
    paste_center(fr, timer_layer(rem), CX, CY)
    paste_center(fr, text_layer("وقت المذاكرة" if study else "وقت الراحة", f_label,
                               (255,217,160,255) if study else (169,230,217,255)), CX, CY-R-58)
    paste_center(fr, text_layer("الجولة " + ar(rnd), f_cycle, (247,238,226,255)), CX, CY+R+10)
    paste_center(fr, clock_layer(now), 74, 688)
    if CREDIT:
        lay = text_layer(CREDIT, f_credit, (247,238,226,120), direction="rtl")
        if lay is not None:
            fr.alpha_composite(lay, (W - 24 - lay.width, H - 26 - lay.height))
    draw_board(fr, "أكثر مذاكرة", TRIBUTE.get("study") or [], 236, 500, 264)
    draw_board(fr, "أكثر متابعة", TRIBUTE.get("live") or [], 1000, 36, 252, compact=True)
    return fr

def main():
    try:
        threading.Thread(target=_poller, daemon=True).start()
    except Exception:
        pass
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
