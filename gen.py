import sys, os, time, datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

AR = "٠١٢٣٤٥٦٧٨٩"
def ar(n): return "".join(AR[int(c)] for c in str(n))
def pad2(n): return ("0"+str(n)) if n < 10 else str(n)

S = float(os.environ.get("SCALE", "1"))   # 1.5 renders a native 1080p frame
W, H = int(round(1280 * S)), int(round(720 * S))
HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "fonts") + "/"
if not os.path.exists(FD + "NotoKufiArabic-Bold.ttf"):
    FD = "/usr/share/fonts/truetype/noto/"

f_time  = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", int(round(66*S)))
f_label = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(34*S)))
f_cycle = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(26*S)))
f_clock = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(14*S)))
f_credit = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(20*S)))
f_reciter = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", int(round(30*S)))
f_tribute_line = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(36*S)))

STUDY = 50*60
BREAK = 10*60
CYCLE = STUDY + BREAK
INK = (247,238,226)
AMBER = (232,167,90)
TEAL = (169,230,217)
CAIRO_OFFSET = int(os.environ.get("CAIRO_OFFSET_SECONDS", "7200"))
CREDIT = os.environ.get("CREDIT_TEXT", "").strip()
# A one-off custom break is a full-screen clip in the background. While it is on
# air the overlay draws nothing at all, so the clip is shown exactly as it was
# made instead of carrying a ring, a countdown and a chat strip on top of it.
# Both ends are absolute epochs; unset means there is no custom break.
CYCLE_SHIFT = int(os.environ.get("CYCLE_SHIFT", "0") or 0)
CB_SECONDS = int(os.environ.get("CUSTOM_BREAK_SECONDS", "0") or 0)
CB_OFFSET = 8   # the break-start transition, in seconds, before the clip
import json, threading, urllib.request, re as _re

STATIC_BASE = os.environ.get("TRIBUTE_BASE", "https://yz-static.pages.dev")
TRIBUTE_PATHS = ["/tribute.json", "/api/tribute.json", "/data/tribute.json", "/tribute/index.json"]
TRIBUTE_SIDE = {"study": ["/tribute-study.json", "/api/tribute-study.json"], "live": ["/tribute-live.json", "/api/tribute-live.json"]}
TRIBUTE_CACHE = os.environ.get("TRIBUTE_CACHE", "/tmp/tribute_cache.json")
TRIBUTE = {"study": [], "live": []}
TRIBUTE_DAY = {"study": None, "live": None}
TRIBUTE_AT = {"study": None, "live": None}   # epoch seconds the source generated it
TRIBUTE_EVERY = int(os.environ.get("TRIBUTE_EVERY", "180"))
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

def _load_cache():
    try:
        with open(TRIBUTE_CACHE, encoding="utf-8") as f:
            d = json.load(f)
        for k in TRIBUTE:
            v = d.get(k)
            if isinstance(v, list):
                rows = []
                for row in v:
                    if not row or row[0] is None:
                        continue
                    lb = row[2] if len(row) > 2 else None
                    rows.append((str(row[0])[:26], float(row[1]), lb))
                TRIBUTE[k] = rows[:5]
    except Exception:
        pass

def _save_cache():
    try:
        with open(TRIBUTE_CACHE, "w", encoding="utf-8") as f:
            json.dump({k: [list(r) for r in v] for k, v in TRIBUTE.items()}, f, ensure_ascii=False)
    except Exception:
        pass

def _today():
    return now_local().strftime("%Y-%m-%d")

def _day_of(obj):
    if isinstance(obj, dict):
        for k in ("date", "day", "for_date", "range", "today"):
            v = obj.get(k)
            if isinstance(v, str) and len(v) >= 8:
                return v[:10]
    return None

def _norm(items):
    """Rows come back as (name, value, label). The label is the source's own
    Arabic hours string when it sends one; it is drawn exactly as given."""
    out = []
    for it in items:
        if isinstance(it, (list, tuple)) and len(it) >= 2:
            nm, mv = it[0], it[1]
            lb = it[2] if len(it) > 2 else None
            if isinstance(nm, str) and nm.strip() and isinstance(mv, (int, float)) and not isinstance(mv, bool):
                out.append((nm.strip()[:26], float(mv), lb if isinstance(lb, str) and lb.strip() else None))
            continue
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
        label = None
        for k, v in it.items():
            if str(k).lower() in ("hours", "hour", "label", "display", "text", "ساعات") and isinstance(v, str) and v.strip():
                label = v.strip()
                break
        if name and mins is not None:
            out.append((str(name).strip()[:26], float(mins), label))
    return out


# --- the host's anti-bot check (aes.js) -------------------------------------
# InfinityFree serves a page that sets a __test cookie computed as
# slowAES.decrypt(c, 2, a, b); with no JS engine here we do the same AES-CBC
# decryption in Python. Pure stdlib, tested against the NIST AES-128 vector.
SBOX=[
0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16]
INV=[0]*256
for i,v in enumerate(SBOX): INV[v]=i
RCON=[0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36]
def xt(a): return ((a<<1)^0x1b)&0xff if a&0x80 else (a<<1)
def mul(a,b):
    r=0
    while b:
        if b&1: r^=a
        a=xt(a); b>>=1
    return r&0xff
def expand(key):
    w=[list(key[i*4:i*4+4]) for i in range(4)]
    for i in range(4,44):
        t=list(w[i-1])
        if i%4==0:
            t=t[1:]+t[:1]; t=[SBOX[x] for x in t]; t[0]^=RCON[i//4-1]
        w.append([w[i-4][j]^t[j] for j in range(4)])
    return w
def add_round_key(s,w,rnd):
    for c in range(4):
        for r in range(4):
            s[r+4*c]^=w[rnd*4+c][r]
def inv_shift_rows(s):
    # row r shifted left by r in encryption => right by r for decryption
    out=list(s)
    for r in range(1,4):
        row=[s[r+4*c] for c in range(4)]
        row=row[-r:]+row[:-r]
        for c in range(4): out[r+4*c]=row[c]
    return out
def inv_sub_bytes(s): return [INV[x] for x in s]
def inv_mix_columns(s):
    out=[0]*16
    for c in range(4):
        a=[s[r+4*c] for r in range(4)]
        out[0+4*c]=mul(a[0],14)^mul(a[1],11)^mul(a[2],13)^mul(a[3],9)
        out[1+4*c]=mul(a[0],9)^mul(a[1],14)^mul(a[2],11)^mul(a[3],13)
        out[2+4*c]=mul(a[0],13)^mul(a[1],9)^mul(a[2],14)^mul(a[3],11)
        out[3+4*c]=mul(a[0],11)^mul(a[1],13)^mul(a[2],9)^mul(a[3],14)
    return out
def decrypt_block(block,key):
    w=expand(key); s=list(block)
    add_round_key(s,w,10)
    for rnd in range(9,0,-1):
        s=inv_shift_rows(s); s=inv_sub_bytes(s); add_round_key(s,w,rnd); s=inv_mix_columns(s)
    s=inv_shift_rows(s); s=inv_sub_bytes(s); add_round_key(s,w,0)
    return s
def cbc_decrypt(ct,key,iv):
    out=[]; prev=list(iv)
    for i in range(0,len(ct),16):
        blk=list(ct[i:i+16]); dec=decrypt_block(blk,key)
        out+= [dec[j]^prev[j] for j in range(16)]; prev=blk
    return bytes(out)

_COOKIE = {"__test": None}

def _solve_challenge(html):
    try:
        m = _re.search(r'a=toNumbers\("([0-9a-fA-F]+)"\).*?b=toNumbers\("([0-9a-fA-F]+)"\).*?c=toNumbers\("([0-9a-fA-F]+)"\)', html, _re.S)
        if not m:
            return None
        key = bytes.fromhex(m.group(1)); iv = bytes.fromhex(m.group(2)); ct = bytes.fromhex(m.group(3))
        if len(key) != 16 or len(iv) != 16 or not ct:
            return None
        return cbc_decrypt(ct, key, iv).hex()
    except Exception:
        return None

def _get(url):
    hdrs = {"User-Agent": UA, "Accept": "application/json, text/plain, */*", "Accept-Language": "ar,en"}
    if _COOKIE["__test"]:
        hdrs["Cookie"] = "__test=" + _COOKIE["__test"]
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode("utf-8", "replace")

def _json(url):
    try:
        raw = _get(url).strip()
        if not raw or raw[0] not in "[{":
            return None
        return json.loads(raw)
    except Exception:
        return None

def _rows_from(obj, kind):
    """Pull a top list out of whatever shape the publisher wrote."""
    if isinstance(obj, list):
        items = obj
    elif isinstance(obj, dict):
        items = None
        for key in (kind, "rows", "items", "data", "top", "list", "users"):
            v = obj.get(key)
            if isinstance(v, list):
                items = v
                break
        if items is None:
            for v in obj.values():
                if isinstance(v, list):
                    items = v
                    break
        if items is None and ("name" in obj or "user" in obj):
            items = [obj]
    else:
        items = []
    return _norm(items or []) or None

def _fetch(kind):
    for path in TRIBUTE_PATHS:
        obj = _json(STATIC_BASE + path)
        if isinstance(obj, dict):
            rows = _rows_from(obj.get(kind) if kind in obj else obj, kind)
            if rows:
                TRIBUTE_DAY[kind] = _day_of(obj)
                return rows[:5]
    for path in TRIBUTE_SIDE[kind]:
        obj = _json(STATIC_BASE + path)
        rows = _rows_from(obj, kind)
        if rows:
            return rows[:5]
    return None


ENGAGEMENT_REPO = os.environ.get("ENGAGEMENT_REPO", "bhvvccccccxcxe-web/yz-live")
ENGAGEMENT_PATH = os.environ.get("ENGAGEMENT_PATH", "tribute-engagement.json")
STUDY_PATH = os.environ.get("STUDY_PATH", "tribute-study.json")
GH_TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""

def _fetch_repo(path, kind):
    """A board published into this repo by whichever agent owns the source.

    The site agent pushes the study board here; the comment reader pushes the
    engagement board. Reading the repo rather than the site is deliberate: the
    host puts an aes.js cookie challenge in front of every plain client.
    """
    import base64
    url = "https://api.github.com/repos/%s/contents/%s?ref=main" % (ENGAGEMENT_REPO, path)
    hdrs = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if GH_TOKEN:
        hdrs["Authorization"] = "Bearer " + GH_TOKEN
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    raw = base64.b64decode(d.get("content", "")).decode("utf-8", "replace")
    obj = json.loads(raw)
    rows = _rows_from(obj, kind)
    if not rows:
        return rows
    at = _at_of(obj)
    prev = TRIBUTE_AT.get(kind)
    if at and prev and at <= prev:
        # an older push must never overwrite a newer board
        return None
    TRIBUTE_DAY[kind] = _day_of(obj)
    if at:
        TRIBUTE_AT[kind] = at
    return rows

def _at_of(obj):
    """When the source generated the board, if it says so."""
    if not isinstance(obj, dict):
        return None
    for k in ("generated_at", "generatedAt", "generated", "at", "ts", "time", "updated_at"):
        v = obj.get(k)
        if isinstance(v, (int, float)) and v > 1e9:
            return float(v)
        if isinstance(v, str) and len(v) >= 10:
            try:
                return datetime.datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
            except Exception:
                continue
    return None

def _fetch_engagement():
    return _fetch_repo(ENGAGEMENT_PATH, "live")

def _fetch_study():
    return _fetch_repo(STUDY_PATH, "study")

def _poller():
    while True:
        changed = False
        try:
            rows = _fetch_study()
            if rows:
                TRIBUTE["study"] = rows
                changed = True
        except Exception:
            pass
        try:
            rows = _fetch_engagement()
            if rows:
                TRIBUTE["live"] = rows
                changed = True
        except Exception:
            pass
        if changed:
            _save_cache()
        time.sleep(max(60, TRIBUTE_EVERY))

_load_cache()


CX, CY, R = int(int(os.environ.get("RING_CX", "520"))*S), int(int(os.environ.get("RING_CY", "342"))*S), int(round(122*S))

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
    return (int((now - d).total_seconds()) + CYCLE_SHIFT) % cycle

def state_for(now):
    d = now.replace(hour=10, minute=0, second=0, microsecond=0)
    if now < d: d -= datetime.timedelta(days=1)
    elapsed = int((now - d).total_seconds()) + CYCLE_SHIFT
    idx = elapsed % CYCLE
    rnd = elapsed // CYCLE + 1
    if idx < STUDY: return "study", STUDY - idx, rnd
    return "break", CYCLE - idx, rnd

def ring_layer(color):
    glow = Image.new("RGBA", (W,H), (0,0,0,0))
    d = ImageDraw.Draw(glow)
    q = int(round(5*S))
    d.ellipse([CX-R-q, CY-R-q, CX+R+q, CY+R+q], outline=color+(70,), width=max(2,int(round(14*S))))
    glow = glow.filter(ImageFilter.GaussianBlur(9*S))
    base = Image.new("RGBA", (W,H), (0,0,0,0))
    d2 = ImageDraw.Draw(base)
    d2.ellipse([CX-R, CY-R, CX+R, CY+R], outline=color+(210,), width=max(2,int(round(4*S))))
    return Image.alpha_composite(glow, base)

RING_STUDY = ring_layer(AMBER)
RING_BREAK = ring_layer(TEAL)

def ink_layer(w, h):
    return Image.new("RGBA", (w,h), (0,0,0,0))

def text_layer(txt, font, color, direction=None):
    tmp = ink_layer(int(round(900*S)), int(round(200*S)))
    d = ImageDraw.Draw(tmp)
    kw = {"anchor": "ls"}
    if direction: kw["direction"] = direction
    d.text((int(round(60*S)), int(round(150*S))), txt, font=font, fill=color, **kw)
    bb = tmp.getbbox()
    return tmp.crop(bb) if bb else None

def paste_center(canvas, layer, cx, cy):
    if layer is None: return
    canvas.alpha_composite(layer, (int(round(cx - layer.width/2)), int(round(cy - layer.height/2))))

def timer_layer(rem):
    m, s = rem//60, rem % 60
    p1, p2 = ar(pad2(m)), ar(pad2(s))
    tmp = ink_layer(int(round(700*S)), int(round(200*S)))
    d = ImageDraw.Draw(tmp)
    w1 = d.textlength(p1, font=f_time)
    w2 = d.textlength(p2, font=f_time)
    g1, cw, g2 = int(round(13*S)), int(round(9*S)), int(round(11*S))
    x = int(round(60*S)); base_y = int(round(160*S))
    d.text((x, base_y), p1, font=f_time, fill=INK+(255,), anchor="ls", direction="ltr")
    cx = x + w1 + g1
    d.rectangle([cx, base_y-int(round(46*S)), cx+cw, base_y-int(round(37*S))], fill=INK+(255,))
    d.rectangle([cx, base_y-int(round(21*S)), cx+cw, base_y-int(round(12*S))], fill=INK+(255,))
    d.text((cx+cw+g2, base_y), p2, font=f_time, fill=INK+(255,), anchor="ls", direction="ltr")
    bb = tmp.getbbox()
    return tmp.crop(bb)

def clock_layer(now):
    h = now.hour
    suffix = "ص" if h < 12 else "م"
    h12 = h % 12 or 12
    return text_layer(ar(h12) + ":" + ar(pad2(now.minute)) + " " + suffix, f_clock, (247,238,226,150), direction="rtl")


f_board_title = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", int(round(19*S)))
f_board_name  = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(20*S)))
f_board_name1 = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", int(round(20*S)))
f_board_min   = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(17*S)))
LATIN_FD = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
if not os.path.exists(LATIN_FD):
    LATIN_FD = FD + "NotoKufiArabic-Regular.ttf"
f_latin      = ImageFont.truetype(LATIN_FD, int(round(21*S)))
f_board_title_sm = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", int(round(17*S)))
f_board_name_sm  = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(18*S)))
f_board_name_sm1 = ImageFont.truetype(FD+"NotoKufiArabic-Bold.ttf", int(round(18*S)))
f_board_min_sm   = ImageFont.truetype(FD+"NotoKufiArabic-Regular.ttf", int(round(16*S)))
f_latin_min  = ImageFont.truetype(LATIN_FD, int(round(19*S)))

def has_arabic(t):
    return any("\u0600" <= ch <= "\u06ff" for ch in t)

def _draw_rows(canvas, rows, x, y, w, pad, row_h, f_name, f_name1, f_min, accent_first=True, unit=" د"):
    d = ImageDraw.Draw(canvas)
    for i, row in enumerate(rows):
        name, mins = row[0], row[1]
        label = row[2] if len(row) > 2 else None
        cy = y + row_h * i + row_h // 2
        first = (i == 0 and accent_first)
        col = (146, 104, 34, 255) if first else (62, 48, 30, 235)
        fnt = f_name1 if first else f_name
        mcol = (146, 104, 34, 250) if first else (128, 106, 74, 210)
        m = label if label else ar(int(mins)) + unit
        try:
            d.text((x + pad, cy), m, font=f_min, fill=mcol, anchor="lm", direction="rtl")
        except Exception:
            d.text((x + pad, cy), m, font=f_min, fill=mcol, anchor="lm")
        nm = name if len(name) <= 22 else name[:21] + "…"
        if has_arabic(nm):
            try:
                d.text((x + w - pad, cy), nm, font=fnt, fill=col, anchor="rm", direction="rtl")
            except Exception:
                d.text((x + w - pad, cy), nm, font=fnt, fill=col, anchor="rm")
        else:
            d.text((x + w - pad, cy), nm, font=f_latin, fill=col, anchor="rm")
    return y + row_h * len(rows)

def draw_tribute(canvas, x, y, w):
    """One quiet panel, two sections: top studiers, then top watchers."""
    today = _today()
    study = [r for r in (TRIBUTE.get("study") or []) if not _excluded(r[0])][:5]
    live = (TRIBUTE.get("live") or [])[:2]
    # A list from another day is dropped only when the source never said when it
    # was generated. With a generation time we keep showing it: the panel must
    # never blank out, and past midnight the new day's list replaces it.
    if TRIBUTE_DAY.get("study") and TRIBUTE_DAY["study"] != today and not TRIBUTE_AT.get("study"):
        study = []
    if TRIBUTE_DAY.get("live") and TRIBUTE_DAY["live"] != today and not TRIBUTE_AT.get("live"):
        live = []
    if not study and not live:
        return
    pad = 10
    h = pad
    if study:
        h += 22 + 22 * len(study)
    if study and live:
        h += 8
    if live:
        h += 20 + 20 * len(live)
    h += pad - 2
    panel = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=14, fill=(250, 244, 233, 236), outline=(198, 160, 96, 120), width=1)
    canvas.alpha_composite(panel, (x, y))
    d2 = ImageDraw.Draw(canvas)
    cy = y + pad
    if study:
        try:
            d2.text((x + w - pad, cy + 12), "أكثر مذاكرة", font=f_board_title, fill=(138, 106, 60, 255), anchor="rm", direction="rtl")
        except Exception:
            d2.text((x + w - pad, cy + 12), "أكثر مذاكرة", font=f_board_title, fill=(138, 106, 60, 255), anchor="rm")
        cy += 22
        cy = _draw_rows(canvas, study, x, cy, w, pad, 22, f_board_name, f_board_name1, f_board_min)
    if study and live:
        d2.line([x + pad, cy + 4, x + w - pad, cy + 4], fill=(198, 160, 96, 90), width=1)
        cy += 8
    if live:
        try:
            d2.text((x + w - pad, cy + 11), "أكثر متابعة", font=f_board_title_sm, fill=(150, 112, 48, 240), anchor="rm", direction="rtl")
        except Exception:
            d2.text((x + w - pad, cy + 11), "أكثر متابعة", font=f_board_title_sm, fill=(150, 112, 48, 240), anchor="rm")
        cy += 20
        _draw_rows(canvas, live, x, cy, w, pad, 20, f_board_name_sm, f_board_name_sm1, f_board_min_sm, accent_first=False, unit="")


# --- the tribute screen -----------------------------------------------------
# The card is portrait and the frame is not, so it is fitted by height and
# never cropped: every name on it has to survive. It shows for a few seconds at
# the head of every run and again around the halfway mark, then the normal
# scene comes back. Because it is driven by the run's own clock it repeats in
# any later run without anyone touching it.
TRIBUTE_CARD = os.environ.get("TRIBUTE_CARD", "scene/tribute-1.png")
TRIBUTE_GLOB = os.environ.get("TRIBUTE_GLOB", "scene/tribute-*.png")
CARD_PAGE_SECS = int(os.environ.get("TRIBUTE_PAGE_SECS", "60"))
CARD_BLOCK_SECS = int(os.environ.get("TRIBUTE_BLOCK_SECS", "0"))   # 0 = tribute off
# The admins do not go on the public board. Their names are dropped and the list
# pulls the next students up to keep the same number of rows.
TRIBUTE_EXCLUDE = [n for n in os.environ.get("TRIBUTE_EXCLUDE", "اسامة احمد,احمد محمود").split(",") if n.strip()]

def _squash(v):
    return " ".join(str(v).split())

def _excluded(name):
    n = _squash(name)
    return any(n == _squash(e) for e in TRIBUTE_EXCLUDE)
CARD_HEAD_SECS = int(os.environ.get("TRIBUTE_HEAD", "300"))
CARD_HALF_SECS = 20
RUN_T0 = time.time()
RUN_SECS = int(sys.argv[1]) if len(sys.argv) > 1 and str(sys.argv[1]).isdigit() else 0
_card_state = {}

def _card_image():
    if "im" not in _card_state:
        try:
            _card_state["im"] = Image.open(TRIBUTE_CARD).convert("RGB")
        except Exception:
            _card_state["im"] = None
    return _card_state["im"]

def _pages():
    """Every tribute page on the branch, in order: tribute-1.png, tribute-2.png...
    Page 1 is the card the site agent made first; the rest are added by dropping
    the file in. One page is a valid cycle of one."""
    if "pages" not in _card_state:
        import glob as _glob
        found = sorted(_glob.glob(TRIBUTE_GLOB))
        if not found and os.path.exists(TRIBUTE_CARD):
            found = [TRIBUTE_CARD]
        _card_state["pages"] = found
    return _card_state["pages"]

def _page_image(path):
    key = "im:" + path
    if key not in _card_state:
        try:
            _card_state[key] = Image.open(path).convert("RGB")
        except Exception:
            _card_state[key] = None
    return _card_state[key]

def tribute_due():
    """One short tribute block at the head of the run: the pages turn every
    CARD_PAGE_SECS until the block is over, then the study scene runs the rest."""
    if CARD_BLOCK_SECS <= 0:
        return False
    return (time.time() - RUN_T0) < CARD_BLOCK_SECS

def _block_offset():
    return time.time() - RUN_T0

def _warm_bg():
    if "bg" not in _card_state:
        bg = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(bg)
        top, bot = (251, 245, 234), (234, 223, 202)
        for y in range(H):
            t = y / float(H - 1)
            d.line([(0, y), (W, y)], fill=tuple(int(round(a + (b - a) * t)) for a, b in zip(top, bot)))
        _card_state["bg"] = bg
    return _card_state["bg"]

def tribute_frame():
    """The card on air. A landscape card that is already the frame size is shown
    whole, nothing added around it. A portrait card is fitted to the full height
    with one calm line beside it, because under it there is no room."""
    pages = _pages()
    if not pages:
        return None
    idx = int(_block_offset() // max(1, CARD_PAGE_SECS)) % len(pages)
    card = _page_image(pages[idx])
    if card is None:
        return None
    if card.width >= card.height * 1.4:
        fr = Image.new("RGBA", (W, H), (246, 238, 226, 255))
        if (card.width, card.height) == (W, H):
            fr.paste(card, (0, 0))
        else:
            fit = card.copy()
            fit.thumbnail((W, H), Image.LANCZOS)
            fr.paste(fit, ((W - fit.width) // 2, (H - fit.height) // 2))
        return fr
    fr = _warm_bg().convert("RGBA")
    ch = H
    cw = max(1, int(round(card.width * ch / float(card.height))))
    cx = W - cw - int(round(135*S))
    fr.paste(card.resize((cw, ch), Image.LANCZOS), (cx, 0))
    try:
        lay = text_layer("شكرًا لكل من ذاكر معنا", f_tribute_line, (138, 106, 60, 255), direction="rtl")
        if lay is not None:
            x = max(24, cx - 40 - lay.width)
            fr.alpha_composite(lay, (x, (H - lay.height) // 2))
    except Exception:
        pass
    return fr

PANEL_CARD = os.environ.get("PANEL_CARD", "scene/tribute-panel.png")
_CARD_CACHE = {}

def draw_panel_card(canvas):
    """The site's own tribute card, small, as part of the scene. It replaces the
    cream list entirely: the names live inside its frame."""
    im = _page_image(PANEL_CARD)
    if im is None:
        return
    w = int(round(int(os.environ.get("PANEL_CARD_W", "250")) * S))
    h = max(1, int(round(im.height * w / float(im.width))))
    x = int(round(int(os.environ.get("PANEL_CARD_X", "24")) * S))
    y = H - h - int(round(int(os.environ.get("PANEL_CARD_PAD", "10")) * S))
    key = (PANEL_CARD, w, h)
    cached = _CARD_CACHE.get(key)
    if cached is None:
        cached = im.convert("RGBA").resize((w, h), Image.LANCZOS)
        _CARD_CACHE[key] = cached
    canvas.alpha_composite(cached, (x, y))

_FCH = {}

def _fch(kind, size):
    key = (kind, size)
    f = _FCH.get(key)
    if f is None:
        if kind == "latin":
            f = ImageFont.truetype(LATIN_FD, size)
        else:
            name = "NotoKufiArabic-Bold.ttf" if kind == "bold" else "NotoKufiArabic-Regular.ttf"
            f = ImageFont.truetype(FD + name, size)
        _FCH[key] = f
    return f

CHANNEL_HANDLE = os.environ.get("CHANNEL_HANDLE", "@YallaZaker1")

# ---- top strip: who is taking part in the live chat -------------------------
# The encoder runs on a fresh runner with no browser, so it reads the public
# live chat the same way a viewer does: the page's own continuation, then the
# youtubei live_chat endpoint. Polled every couple of minutes, never per frame.
VIDEO_ID = os.environ.get("VIDEO_ID", "ITNm4Z1yQ4A")
CHAT_POLL_SECS = int(os.environ.get("CHAT_POLL_SECS", "45"))
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
_CHAT = {"rank": [], "at": 0.0, "first": {}, "last": {}, "new": []}
_CHAT_LOCK = threading.Lock()

def clean_name(raw):
    """Names only, never handles: drop @, YouTube's auto-handle tail, digits."""
    if not raw:
        return ""
    t = raw.strip().lstrip("@")
    # YouTube builds handles as <name>-<junk>: -q1d, -ظ5ذ, _ghgjggg. The junk
    # tail is what put tofu boxes on screen, because the Arabic face has no
    # hyphen. Strip it, twice, in case a name was already odd.
    for _ in range(2):
        t2 = _re.sub(r"[-_.][^\s]{2,8}$", "", t).strip()
        if t2 == t:
            break
        t = t2
    t = _re.sub(r"\d+[A-Za-z\u0600-\u06ff]?$", "", t).strip()
    t = _re.sub(r"[-_.\s]+$", "", t).strip()
    t = _re.sub(r"[-_]+", " ", t).strip()
    if not t or t.isdigit():
        return ""
    return t[:22]

def _chat_get(url, data=None):
    import urllib.request
    h = {"User-Agent": _UA, "Accept-Language": "ar,en;q=0.8"}
    if data is not None:
        h["Content-Type"] = "application/json"
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=20).read().decode("utf-8", "replace")

def _chat_walk(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "liveChatTextMessageRenderer":
                try:
                    nm = v["authorName"]["simpleText"]
                    mid = v.get("id", "")
                    out.append((mid, nm))
                except Exception:
                    pass
            _chat_walk(v, out)
    elif isinstance(node, list):
        for v in node:
            _chat_walk(v, out)

def _chat_bootstrap():
    """Return (api_key, continuation, visitor_data).

    The page's own first continuation is an invalidation feed: it only carries
    messages from the moment you start listening, which is why the strip stayed
    empty on a chat that already had traffic. The sort sub-menu ("top chat" /
    "live chat") continuations are reload feeds and return recent history, so
    those are the seed.
    """
    html = _chat_get("https://www.youtube.com/live_chat?is_popout=1&v=" + VIDEO_ID)
    m = _re.search(r'window\["ytInitialData"\]\s*=\s*(\{.*?\});</script>', html, _re.S)
    k = _re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html)
    if not m or not k:
        raise ValueError("no chat bootstrap")
    data = json.loads(m.group(1))
    vd = _re.search(r'"visitorData":"([^"]+)"', html)
    seed = None
    try:
        subs = data["contents"]["liveChatRenderer"]["header"]["liveChatHeaderRenderer"][
            "viewSelector"]["sortFilterSubMenuRenderer"]["subMenuItems"]
        for item in reversed(subs):
            c = item.get("continuation", {}).get("reloadContinuationData", {}).get("continuation")
            if c:
                seed = c
                break
    except Exception:
        seed = None
    if seed is None:
        c = _re.search(r'"continuation":"([^"]{20,})"', m.group(1))
        if not c:
            raise ValueError("no continuation")
        seed = c.group(1)
    return k.group(1), seed, (vd.group(1) if vd else "")

def _chat_poll():
    counts = {}
    seen = set()
    cont = None
    key = None
    vd = ""
    while True:
        try:
            if cont is None:
                key, cont, vd = _chat_bootstrap()
            body = json.dumps({"context": {"client": {"clientName": "WEB", "clientVersion": "2.20240101.00.00", "hl": "ar", "gl": "EG", "visitorData": vd}}, "continuation": cont}).encode()
            d = json.loads(_chat_get("https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?key=" + key, body))
            msgs = []
            _chat_walk(d, msgs)
            now_ts = time.time()
            fresh = []
            for mid, nm in msgs:
                if mid and mid in seen:
                    continue
                if mid:
                    seen.add(mid)
                nm2 = clean_name(nm)
                if not nm2 or _is_admin(nm2):
                    continue
                counts[nm2] = counts.get(nm2, 0) + 1
                if nm2 not in _CHAT["first"]:
                    _CHAT["first"][nm2] = now_ts
                    if _name_quality(nm2) >= 1:
                        fresh.append(nm2)
                _CHAT["last"][nm2] = now_ts
            top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            with _CHAT_LOCK:
                _CHAT["rank"] = top
                _CHAT["at"] = now_ts
                if fresh:
                    _CHAT["new"].extend((n, now_ts) for n in fresh)
                    _CHAT["new"] = _CHAT["new"][-12:]
            s2 = json.dumps(d, ensure_ascii=False)
            c2 = _re.search(r'"continuation":"([^"]{20,})"', s2)
            if c2:
                cont = c2.group(1)
            else:
                cont = None
        except Exception:
            cont = None
        time.sleep(CHAT_POLL_SECS)

def draw_chat_strip(canvas):
    with _CHAT_LOCK:
        rank = list(_CHAT["rank"])
    if not rank:
        return                      # empty or unreadable: no box at all
    h = int(round(58 * S))
    x0 = int(round(24 * S))
    w = W - 2 * x0 - int(round(302 * S))
    y0 = int(round(14 * S))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=int(round(12 * S)),
                        fill=(250, 244, 233, 226), outline=(198, 160, 96, 210),
                        width=max(1, int(round(2 * S))))
    n = len(rank)
    cw = w / float(n)
    f_rank = _fch("bold", int(round(19 * S)))
    f_num = _fch("reg", int(round(16 * S)))
    for i, (name, cnt) in enumerate(rank):
        right = x0 + w - int(round(i * cw)) - int(round(14 * S))
        badge = text_layer(ar(i + 1), f_rank, (146, 104, 34, 255), direction="ltr")
        arabic = any("\u0600" <= ch <= "\u06ff" for ch in name)
        nm = text_layer(name, (f_rank if arabic else _fch("latin", int(round(18 * S)))),
                        (62, 48, 30, 255), direction=("rtl" if arabic else "ltr"))
        cn = text_layer(ar(cnt), f_num, (120, 86, 40, 255), direction="ltr")
        cy = y0 + h // 2
        if badge is not None:
            canvas.alpha_composite(badge, (right - badge.width, cy - badge.height // 2))
            right -= badge.width + int(round(6 * S))
        if nm is not None:
            canvas.alpha_composite(nm, (right - nm.width, cy - nm.height // 2))
            right -= nm.width + int(round(6 * S))
        if cn is not None:
            canvas.alpha_composite(cn, (right - cn.width, cy - cn.height // 2))

_BREAK_NAME = None

def break_name_layer():
    """«يلا نذاكر» is burned into the study footage only; the break footage has
    no name at all. During breaks, draw the same line in the same face and the
    same place. Geometry measured from loop1080.mp4 at 1920x1080: the ink box
    runs x 51..363, y 881..960, and the study blocks are left untouched."""
    global _BREAK_NAME
    if _BREAK_NAME is None:
        lay = text_layer("يلا نذاكر", _fch("bold", int(round(90 * S))), (248, 241, 229, 255), direction="rtl")
        if lay is not None:
            lay = lay.resize((int(round(313 / 1920.0 * W)), int(round(80 / 1080.0 * H))), Image.LANCZOS)
            off = max(2, int(round(3 * S)))
            sh = Image.new("RGBA", lay.size, (0, 0, 0, 0))
            sh.putalpha(lay.getchannel("A").point(lambda v: int(v * 0.5)))
            sh = sh.filter(ImageFilter.GaussianBlur(off))
            plate = Image.new("RGBA", (lay.width + off * 2, lay.height + off * 2), (0, 0, 0, 0))
            plate.alpha_composite(sh, (off, off))
            plate.alpha_composite(lay, (0, 0))
            lay = plate
        _BREAK_NAME = lay
    return _BREAK_NAME

def draw_channel_card(canvas):
    """Bottom-left corner: the channel itself, not the site's honour list.
    Cream and gold, small, part of the scene."""
    w = int(round(286 * S))
    h = int(round(104 * S))
    x = W - w - int(round(24 * S))
    # top right, clear of everything: the bottom-left corner belongs to the
    # channel name burned into the background video
    y = int(round(14 * S))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([x, y, x + w, y + h], radius=int(round(14 * S)),
                        fill=(250, 244, 233, 236), outline=(198, 160, 96, 255),
                        width=max(1, int(round(2 * S))))
    lines = [
        ("اشترك في القناة", _fch("bold", int(round(23 * S))), (146, 104, 34, 255), int(round(20 * S))),
        (CHANNEL_HANDLE, _fch("latin", int(round(20 * S))), (62, 48, 30, 255), int(round(62 * S))),
    ]
    for txt, font, color, dy in lines:
        lay = text_layer(txt, font, color, direction=("ltr" if txt.startswith("@") else "rtl"))
        if lay is None:
            continue
        canvas.alpha_composite(lay, (x + (w - lay.width) // 2, y + dy))

def break_window(now=None):
    # (break start, clip start, clip end) in epoch seconds, on the picture's own
    # clock. The encoder cues the clip's sound from this, so sound and picture
    # cannot land in different places even when the background file is rotated.
    now = now or now_local()
    st, rem, rnd = state_for(now)
    e = int(time.time())
    start = e + rem if st == "study" else e - (BREAK - rem)
    return start, start + CB_OFFSET, start + CB_OFFSET + CB_SECONDS

def in_custom_break(now):
    if CB_SECONDS <= 0:
        return False
    st, rem, rnd = state_for(now)
    if st != "break":
        return False
    into = BREAK - rem
    return CB_OFFSET <= into < CB_OFFSET + CB_SECONDS

# --- the reader card --------------------------------------------------------
# A guest recitation rides a dispatch: for the first READER_CARD_SECS of the run
# the picture is the reader's own card, so the stream says who is reciting
# instead of showing a study scene under someone else's voice. Off unless the
# dispatch sets it, so every ordinary run draws exactly what it drew before.
READER_CARD_IMAGE = os.environ.get("READER_CARD_IMAGE", "").strip()
READER_CARD_SECS = int(os.environ.get("READER_CARD_SECS", "0") or 0)
READER_NAME = os.environ.get("READER_NAME", "").strip()
READER_SURAH = os.environ.get("READER_SURAH", "").strip()
READER_BADGE = os.environ.get("READER_BADGE", "قراء يلا نذاكر").strip()

# Two reciters share the sound (see the workflow's Assets step): the guest's
# surah opens every MIX_PERIOD seconds, the usual bed fills the rest. The
# screen says who is reading right now, name only, nothing else changes.
MIX_PERIOD = float(os.environ.get("MIX_PERIOD", "0") or 0)
MIX_A_SECS = float(os.environ.get("MIX_A_SECS", "0") or 0)
MIX_A_NAME = os.environ.get("MIX_A_NAME", "").strip()
MIX_B_NAME = os.environ.get("MIX_B_NAME", "").strip()


def reciter_name():
    if MIX_PERIOD > 0:
        t = (time.time() - RUN_T0) % MIX_PERIOD
        if t < MIX_A_SECS and MIX_A_NAME:
            return MIX_A_NAME
        if MIX_B_NAME:
            return MIX_B_NAME
    return CREDIT or MIX_B_NAME
CREAM = (247, 242, 234)
ORANGE = (217, 132, 37)
BROWN = (107, 58, 30)

def reader_due():
    return READER_CARD_SECS > 0 and (time.time() - RUN_T0) < READER_CARD_SECS

def _round_mask(size, radius):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    return m

def _fit_text(txt, kind, size, color, maxw):
    """Draw the line at the biggest size that fits the column."""
    while size > int(round(16 * S)):
        lay = text_layer(txt, _fch(kind, size), color, direction="rtl")
        if lay is not None and lay.width <= maxw:
            return lay
        size = int(round(size * 0.92))
    return text_layer(txt, _fch(kind, size), color, direction="rtl")

def reader_frame():
    if "reader" not in _card_state:
        try:
            _card_state["reader"] = Image.open(READER_CARD_IMAGE).convert("RGB")
        except Exception:
            _card_state["reader"] = None
    im = _card_state["reader"]
    if im is None:
        return None
    fr = Image.new("RGBA", (W, H), CREAM + (255,))
    d = ImageDraw.Draw(fr)
    # the site's own warm paper: a soft cream wash, no hard edges
    d.rectangle([0, int(round(H * 0.78)), W, H], fill=(242, 233, 219, 255))
    pad = int(round(36 * S))
    ph = H - 2 * pad
    pw = max(1, int(round(im.width * ph / float(im.height))))
    maxpw = int(round(W * 0.46))
    if pw > maxpw:
        pw = maxpw
        ph = max(1, int(round(im.height * pw / float(im.width))))
    px = W - pad - pw
    py = (H - ph) // 2
    radius = int(round(24 * S))
    border = int(round(7 * S))
    ring = Image.new("RGBA", (pw + 2 * border, ph + 2 * border), ORANGE + (255,))
    fr.paste(ring, (px - border, py - border), _round_mask(ring.size, radius + border))
    photo = im.resize((pw, ph), Image.LANCZOS)
    fr.paste(photo, (px, py), _round_mask((pw, ph), radius))
    # the text column sits in what is left, never under the photo
    x = pad + int(round(12 * S))
    colw = px - x - int(round(28 * S))
    # badge
    fb = _fch("bold", int(round(24 * S)))
    bl = text_layer(READER_BADGE, fb, CREAM + (255,), direction="rtl")
    if bl is not None:
        bx0 = x
        by0 = int(round(96 * S))
        bw = bl.width + int(round(40 * S))
        bh = bl.height + int(round(16 * S))
        d.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=bh // 2, fill=ORANGE + (255,))
        fr.alpha_composite(bl, (bx0 + int(round(20 * S)), by0 + int(round(8 * S))))
        ty = by0 + bh + int(round(34 * S))
    else:
        ty = int(round(120 * S))
    # name
    if READER_NAME:
        nl = _fit_text(READER_NAME, "bold", int(round(58 * S)), BROWN + (255,), colw)
        if nl is not None:
            fr.alpha_composite(nl, (x, ty))
            ty += nl.height + int(round(18 * S))
    # surah
    if READER_SURAH:
        sl = _fit_text(READER_SURAH, "reg", int(round(38 * S)), ORANGE + (255,), colw)
        if sl is not None:
            fr.alpha_composite(sl, (x, ty))
            ty += sl.height + int(round(16 * S))
    # a quiet rule and the channel line, so the card belongs to the stream
    d.rectangle([x, ty + int(round(6 * S)), x + min(colw, int(round(150 * S))), ty + int(round(9 * S))], fill=BROWN + (120,))
    fa = _fch("reg", int(round(20 * S)))
    l1 = text_layer("بث المذاكرة", fa, BROWN + (175,), direction="rtl")
    l2 = text_layer("يلا نذاكر", fa, ORANGE + (225,), direction="rtl")
    if l1 is not None and l2 is not None:
        yy = ty + int(round(26 * S))
        fr.alpha_composite(l1, (x, yy))
        dx = x + l1.width + int(round(13 * S))
        mid = yy + l1.height // 2
        d.ellipse([dx, mid - int(round(2 * S)), dx + int(round(5 * S)), mid + int(round(2 * S))], fill=ORANGE + (225,))
        fr.alpha_composite(l2, (dx + int(round(18 * S)), yy))
    return fr

def build(now):
    if in_custom_break(now):
        return Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if reader_due():
        rf = reader_frame()
        if rf is not None:
            return rf
    if tribute_due():
        tf = tribute_frame()
        if tf is not None:
            return tf
    st, rem, rnd = state_for(now)
    study = st == "study"
    fr = (RING_STUDY if study else RING_BREAK).copy()
    paste_center(fr, timer_layer(rem), CX, CY)
    paste_center(fr, text_layer("وقت المذاكرة" if study else "وقت الراحة", f_label,
                               (255,217,160,255) if study else (169,230,217,255)), CX, CY-int(round(58*S)))
    paste_center(fr, text_layer("الجولة " + ar(rnd), f_cycle, (247,238,226,255)), CX, CY+R+int(round(10*S)))
    _clk = clock_layer(now)
    if _clk is not None:
        fr.alpha_composite(_clk, (W - int(round(24*S)) - _clk.width, H - int(round(52*S)) - _clk.height))
    _rn = reciter_name()
    if _rn:
        lay = text_layer(_rn, f_reciter, (247,238,226,235), direction="rtl")
        if lay is not None:
            _d = ImageDraw.Draw(fr)
            _px = int(round(14 * S)); _py = int(round(7 * S))
            _x = W - int(round(24*S)) - lay.width
            _y = H - int(round(26*S)) - lay.height
            _d.rounded_rectangle([_x-_px, _y-_py, _x+lay.width+_px, _y+lay.height+_py],
                                 radius=int(round(10*S)), fill=(24, 17, 10, 160))
            fr.alpha_composite(lay, (_x, _y))
    if not study:
        _bn = break_name_layer()
        if _bn is not None:
            fr.alpha_composite(_bn, (int(round(51 / 1920.0 * W)), int(round(881 / 1080.0 * H))))
    lay = text_layer("ذاكر معانا", _fch("reg", int(round(22 * S))), (232, 167, 90, 255), direction="rtl")  # the caption is burned into the scene
    if lay is not None:
        fr.alpha_composite(lay, (int(round(46 * S)), int(round(658 * S))))
    draw_channel_card(fr)
    draw_chat_strip(fr)
    draw_chat_side(fr)
    draw_welcome(fr)
    return fr

def main():
    try:
        threading.Thread(target=_poller, daemon=True).start()
    except Exception:
        pass
    try:
        threading.Thread(target=_chat_poll, daemon=True).start()
    except Exception:
        pass
    out = sys.stdout.buffer
    duration = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    # The custom break is blanked on the encoder's own frame count, not on the
    # clock: the pipe feeds one frame a second from t=0, so frame N is the N-th
    # second of the picture, wherever the picture happens to be against the wall.
    CB_AT = int(os.environ.get("CUSTOM_BREAK_AT", "0") or 0)
    CB_LEN = int(os.environ.get("CUSTOM_BREAK_SECONDS", "0") or 0)
    blank = Image.new("RGBA", (W, H), (0, 0, 0, 0)).tobytes()
    start = time.time()
    nxt = start
    while True:
        sec = int(time.time() - start)
        if CB_AT > 0 and CB_LEN > 0 and CB_AT <= sec < CB_AT + CB_LEN:
            data = blank
        else:
            data = build(now_local()).tobytes()
        while time.time() >= nxt:
            out.write(data); out.flush()
            nxt += 1.0
        if duration and time.time() - start >= duration: break
        time.sleep(max(0.0, min(0.25, nxt - time.time())))

# ---- side list: who has been here longest, and a welcome for new names ------
# YouTube never says who is watching, only who writes. So presence is measured
# from the chat: a name is "here" while it has written inside PRESENT_WINDOW,
# and its stay starts at its first message. A viewer who never writes is
# invisible to this, and the picture must not pretend otherwise.
PRESENT_WINDOW = int(os.environ.get("CHAT_PRESENT_SECS", "900"))
WELCOME_SECS = int(os.environ.get("CHAT_WELCOME_SECS", "25"))
SIDE_MAX = int(os.environ.get("CHAT_SIDE_MAX", "6"))
_ADMIN = [clean_name(x).lower() for x in os.environ.get(
    "CHAT_ADMIN", "k11mal80029,k11mal8,احمد محمود,ahmed mahmoud,yallazaker1").split(",") if x.strip()]

def _is_admin(nm):
    n = (nm or "").strip().lower()
    if not n:
        return True
    if n == clean_name(CHANNEL_HANDLE).lower():
        return True
    return any(n == a or (a and n.startswith(a)) for a in _ADMIN)

def _name_quality(nm):
    """2 = reads like a person, 1 = plain word, 0 = handle or random letters."""
    if not nm:
        return 0
    if any(ch.isdigit() for ch in nm) or "_" in nm or "." in nm:
        return 0
    letters = [c for c in nm if c.isalpha()]
    if len(letters) < 3:
        return 0
    if any("\u0600" <= ch <= "\u06ff" for ch in nm):
        return 2
    words = nm.split()
    if len(words) >= 2 and all(w[:1].isupper() for w in words):
        return 2
    if nm[:1].isupper() and nm[1:].islower() and len(nm) >= 4:
        return 2
    return 1

def _shadowed(canvas, lay, x, y, alpha=180):
    if lay is None:
        return
    sh = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    sh.putalpha(lay.getchannel("A"))
    sh = sh.point(lambda v: int(v * alpha / 255))
    for dx, dy in ((2, 3), (-2, 3), (0, 4)):
        canvas.alpha_composite(sh, (x + int(round(dx * S / 1.5)), y + int(round(dy * S / 1.5))))
    canvas.alpha_composite(lay, (x, y))

def chat_side_names(now_ts=None):
    now_ts = now_ts if now_ts is not None else time.time()
    with _CHAT_LOCK:
        first = dict(_CHAT["first"]); last = dict(_CHAT["last"])
    here = [(n, first.get(n, now_ts)) for n, t in last.items() if now_ts - t <= PRESENT_WINDOW and not _is_admin(n)]
    # longest stay first; names that read like handles drop to the end
    here.sort(key=lambda kv: (-_name_quality(kv[0]), kv[1]))
    people = [n for n, _ in here if _name_quality(n) >= 2]
    if len(people) >= 4:
        here = [(n, t) for n, t in here if _name_quality(n) >= 1]
    return [n for n, _ in here][:SIDE_MAX]

def draw_chat_side(canvas):
    """Names only, no panel: a slow vertical ticker down the right edge.

    The band is a fixed window; names drift upward, wrap, and fade out at the
    top and bottom so nothing pops. Cream text with a soft shadow, so it reads
    on the wall, the lamp or the notes without a box behind it.
    """
    if os.environ.get("CHAT_SIDE", "1") != "1":
        return
    names = chat_side_names()
    if not names:
        return
    x_right = W - int(round(40 * S))
    band_top = int(round(160 * S))
    gap = int(round(34 * S))
    # never taller than the list itself, or the loop would show a name twice
    band_h = min(int(round(270 * S)), max(2, len(names) - 1) * gap + int(round(30 * S)))
    speed = float(os.environ.get("CHAT_SIDE_SPEED", "16"))   # pixels per second
    f_ar = _fch("reg", int(round(20 * S)))
    f_la = _fch("latin", int(round(19 * S)))

    band = Image.new("RGBA", (W, band_h), (0, 0, 0, 0))
    total = gap * len(names)
    shift = (time.time() * speed) % total
    rows = []
    for i, nm in enumerate(names):
        arabic = any("\u0600" <= ch <= "\u06ff" for ch in nm)
        lay = text_layer(nm, (f_ar if arabic else f_la), (247, 238, 226, 215),
                         direction=("rtl" if arabic else "ltr"))
        if lay is None:
            continue
        rows.append(lay)
    if not rows:
        return
    for i, lay in enumerate(rows):
        for wrap in (0, total):
            y = i * gap - shift + wrap
            if y < -gap or y > band_h:
                continue
            x = x_right - lay.width
            _shadowed(band, lay, x, int(round(y)), alpha=190)
    # fade the ends so names slide in and out instead of jumping
    fade = min(int(round(46 * S)), max(12, band_h // 4))
    mask = Image.new("L", (1, band_h), 255)
    px = mask.load()
    for y in range(band_h):
        v = 255
        if y < fade:
            v = int(255 * y / float(fade))
        elif y > band_h - fade:
            v = int(255 * (band_h - y) / float(fade))
        px[0, y] = max(0, min(255, v))
    band.putalpha(ImageChops.multiply(band.getchannel("A"), mask.resize(band.size)))
    canvas.alpha_composite(band, (0, band_top))

def draw_welcome(canvas):
    """The newest first-time name, for a few seconds."""
    if os.environ.get("CHAT_WELCOME", "1") != "1":
        return
    with _CHAT_LOCK:
        new = list(_CHAT["new"])
    if not new:
        return
    name, ts = new[-1]
    if time.time() - ts > WELCOME_SECS:
        return
    lay = text_layer("أهلاً وسهلاً " + name, _fch("bold", int(round(20 * S))),
                     (255, 217, 160, 235), direction="rtl")
    if lay is None:
        return
    _shadowed(canvas, lay, int(round(31 * S)), int(round(69 * S)))

def draw_chat_strip(canvas):
    """Top strip: the day's most active chatters. Off by default until the
    layout holds for long and Arabic handles: every cell is measured and the
    name is cut to the room it has, so nothing can run into the next cell or
    under the subscribe card."""
    if os.environ.get("CHAT_STRIP", "0") != "1":
        return                      # layout not finished: keep it off the picture
    with _CHAT_LOCK:
        rank = list(_CHAT["rank"])
    if not rank:
        return                      # empty or unreadable: no box at all
    h = int(round(58 * S))
    x0 = int(round(24 * S))
    w = W - 2 * x0 - int(round(302 * S))
    y0 = int(round(14 * S))
    if w <= int(round(140 * S)):
        return
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=int(round(12 * S)),
                        fill=(250, 244, 233, 226), outline=(198, 160, 96, 210),
                        width=max(1, int(round(2 * S))))
    f_rank = _fch("bold", int(round(19 * S)))
    f_num = _fch("reg", int(round(16 * S)))
    pad = int(round(14 * S))
    gap = int(round(6 * S))
    cell_min = int(round(104 * S))
    n_show = max(1, min(len(rank), int(w) // cell_min))
    cw = w / float(n_show)
    cy = y0 + h // 2
    for i, (name, cnt) in enumerate(rank[:n_show]):
        cell_r = x0 + w - int(round(i * cw)) - pad
        cell_l = x0 + w - int(round((i + 1) * cw)) + gap
        badge = text_layer(ar(i + 1), f_rank, (146, 104, 34, 255), direction="ltr")
        arabic = any("\u0600" <= ch <= "\u06ff" for ch in name)
        font = f_rank if arabic else _fch("latin", int(round(18 * S)))
        direction = "rtl" if arabic else "ltr"
        cn = text_layer(ar(cnt), f_num, (120, 86, 40, 255), direction="ltr")
        room = cell_r - cell_l
        if badge is not None:
            room -= badge.width + gap
        if cn is not None:
            room -= cn.width + gap
        nm = None
        txt = name
        while txt:
            cand = text_layer(txt, font, (62, 48, 30, 255), direction=direction)
            if cand is not None and cand.width <= room:
                nm = cand
                break
            txt = txt[:-1]
        if nm is None:
            nm = text_layer("\u2026", font, (62, 48, 30, 255), direction=direction)
        right = cell_r
        if badge is not None:
            canvas.alpha_composite(badge, (right - badge.width, cy - badge.height // 2))
            right -= badge.width + gap
        if nm is not None:
            canvas.alpha_composite(nm, (right - nm.width, cy - nm.height // 2))
            right -= nm.width + gap
        if cn is not None:
            canvas.alpha_composite(cn, (right - cn.width, cy - cn.height // 2))

if __name__ == "__main__":
    main()
