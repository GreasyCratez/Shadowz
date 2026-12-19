"""The Shadowz face print (0.2.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the print) and cap.png (the spun knob cap)

The 0.1.x face in the same violet ink on satin silver, at 5 px per face unit: our own moire (sundial rings from the
footswitch that double as record grooves, a fan of rays from the LED), the OUT / power / IN header, the printed names
with our own small signs under them, the mode legends on their bracket, the Recall legend, SHADOWZ, and the
Greasy.wtf mark in the violet footer. Everything is drawn from code with fixed seeds; nothing is traced or copied.
MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_BLOCK = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")

SILVER_HI = (224, 224, 226)
SILVER_LO = (204, 204, 208)
VIOLET = (86, 66, 156)                               # the one ink of the print
GROOVE = (222, 214, 250)
WHITE = (252, 252, 254)


def Q(v):
    return v * K


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb) + (int(a),)


def put(d, cx, cy, text, fnt, fill, track=0.0, stroke=0, stroke_fill=None, anchor="m"):
    """Text with letter spacing, centred on its capital height at cy. With a stroke the outlines of all letters are
    drawn first and the fills after, so a neighbour's outline never eats a letter. anchor: m centred, l left, r right."""
    ws = [fnt.getlength(ch) for ch in text]
    total = sum(ws) + track * (len(text) - 1)
    x = cx - total / 2 if anchor == "m" else (cx - total if anchor == "r" else cx)
    y = cy - fnt.getbbox("H", anchor="ls")[1] / 2
    if stroke:
        xx = x
        for ch, w_ in zip(text, ws):
            d.text((xx, y), ch, font=fnt, fill=stroke_fill, anchor="ls", stroke_width=int(stroke), stroke_fill=stroke_fill)
            xx += w_ + track
    xx = x
    for ch, w_ in zip(text, ws):
        d.text((xx, y), ch, font=fnt, fill=fill, anchor="ls")
        xx += w_ + track
    return total


def text_width(text, fnt, track=0.0):
    return sum(fnt.getlength(ch) for ch in text) + track * (len(text) - 1)


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def shift(a, sx, sy):
    """Move a mask by whole pixels, filling with zero."""
    sx, sy = int(round(sx)), int(round(sy))
    out = np.zeros_like(a)
    h, w = a.shape
    x0, x1 = max(0, sx), min(w, w + sx)
    y0, y1 = max(0, sy), min(h, h + sy)
    if x1 > x0 and y1 > y0:
        out[y0:y1, x0:x1] = a[y0 - sy:y1 - sy, x0 - sx:x1 - sx]
    return out


def rr_sdf(w, h, rad, grow=0.0):
    """Signed distance (positive inside) of a w x h rounded rectangle on a w x h pixel grid."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    qx = np.abs(xx + 0.5 - w / 2.0) - (w / 2.0 + grow - rad)
    qy = np.abs(yy + 0.5 - h / 2.0) - (h / 2.0 + grow - rad)
    return rad - (np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) + np.minimum(np.maximum(qx, qy), 0.0))


# ----------------------------------------------------------------------------------------------------------------
# The print: our moire
# ----------------------------------------------------------------------------------------------------------------
def moire(w, h):
    """One smooth potential f; the violet bands are its level sets: rings from the footswitch (the gnomon), bent by a
    slow terrain, and a fan of rays from the LED (the sun) that curls into them. Returns (violet, bright groove),
    both (h*K) x (w*K) floats 0..1."""
    ss = K
    yy, xx = np.mgrid[0:h * ss, 0:w * ss].astype(np.float32)
    x = (xx + 0.5) / ss
    y = (yy + 0.5) / ss
    del xx, yy
    gx, gy = float(G.FS[0]), float(G.FS[1])
    sx, sy = float(G.LED[0]), float(G.LED[1])
    period = 12.0
    r = np.hypot(x - gx, y - gy)
    terrain = (40.0 * np.sin(x * 0.0195 + 0.6) * np.cos(y * 0.0150 + 0.3) + 28.0 * np.sin((x * 0.8 + y) * 0.0125 + 2.1)
               + 15.0 * np.sin(x * 0.043 - y * 0.027 + 0.5))
    fr = (r + terrain * sstep(62.0, 235.0, r)) / period
    lx, ly = x - sx, y - sy
    rl = np.hypot(lx, ly)
    th = np.arctan2(ly, lx)
    th2 = np.arctan2(-ly, -lx)
    ff = th2 * 72.0 / (2.0 * np.pi)
    wf = sstep(0.55, 1.55, np.abs(th)) * sstep(150.0, 36.0, rl)
    f = fr * (1.0 - wf) + ff * wf
    gy_, gx_ = np.gradient(f)
    g = np.hypot(gx_, gy_) * ss
    frac = f - np.floor(f)
    duty = 0.5 + 0.17 * np.sin(x * 0.021 + y * 0.017 + 1.0)
    band = np.abs(frac - 0.5) < duty / 2.0
    band &= fr < 27.0
    groove = (np.abs(frac - 0.5) < 0.70 * g) & (np.floor(f) % 4 == 0) & band & (duty / np.maximum(g, 1e-4) > 4.6) & (wf < 0.15)
    inset = rr_sdf(w * ss, h * ss, 5.0 * ss, grow=-G.PRINT_IN * ss) > 0

    def cut(cx_, cy_, hw_, hh_, rad_):            # a silver cut-out in the print, behind a legend
        qx = np.abs(x - cx_) - (hw_ - rad_)
        qy = np.abs(y - cy_) - (hh_ - rad_)
        return (np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0)) < rad_

    keep = ~(cut(G.TOG[0], G.TOG[1] - 54, 62, 66, 16) | cut(G.REC[0], G.REC[1] - 37, 56, 29, 12))
    band &= keep & inset & (y < G.FOOT_Y0)
    groove &= keep & inset & (y < G.FOOT_Y0)
    return band.astype(np.float32), groove.astype(np.float32)


def polarity(d, cx, cy, col):
    """The centre-negative DC symbol of every pedal's power jack."""
    r, lw = Q(5.6), int(Q(1.7))
    for sgn in (-1, 1):
        x = cx + sgn * Q(21)
        d.ellipse([x - r, cy - r, x + r, cy + r], outline=col, width=lw)
        d.line([(x - r * 0.5, cy), (x + r * 0.5, cy)], fill=col, width=lw)
        if sgn < 0:
            d.line([(x, cy - r * 0.5), (x, cy + r * 0.5)], fill=col, width=lw)
        d.line([(x - sgn * r, cy), (cx + sgn * Q(3.0) if sgn > 0 else cx - Q(8.5), cy)], fill=col, width=lw)
    d.arc([cx - Q(8.5), cy - Q(6.5), cx + Q(4.5), cy + Q(6.5)], 50, 310, fill=col, width=lw)
    d.ellipse([cx - Q(4.4), cy - Q(2.4), cx + Q(0.4), cy + Q(2.4)], fill=col)


def wordmark(ov, cx, cy, size, long_shadow=7.0):
    """SHADOWZ in block capitals: SHADOW as outlined letters, the Z solid, and the whole word casting a long block
    shadow down to the right (the light is top left, as on the hardware)."""
    fnt = font(FONT_BLOCK, Q(size))
    track = Q(1.6)
    text = "SHADOWZ"
    total = text_width(text, fnt, track)
    pad = int(Q(long_shadow + 8))
    cap = -fnt.getbbox("H", anchor="ls")[1]
    lw, lh = int(total + 2 * pad), int(cap + 2 * pad)
    letters = Image.new("L", (lw, lh), 0)
    solid = Image.new("L", (lw, lh), 0)
    dl, ds = ImageDraw.Draw(letters), ImageDraw.Draw(solid)
    x = pad
    for ch in text:
        dl.text((x, pad + cap), ch, font=fnt, fill=255, anchor="ls")
        if ch == "Z":
            ds.text((x, pad + cap), ch, font=fnt, fill=255, anchor="ls")
        x += fnt.getlength(ch) + track
    la = np.asarray(letters, np.float32) / 255.0
    ow = int(Q(1.5))
    outline = np.asarray(letters.filter(ImageFilter.MaxFilter(2 * ow + 1)), np.float32) / 255.0
    ext = np.zeros_like(la)
    for k in range(1, int(Q(long_shadow)) + 1):
        ext = np.maximum(ext, shift(outline, k, k))
    halo_r = int(Q(2.2))
    halo = Image.fromarray((np.maximum(outline, ext) * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(2 * halo_r + 1))
    halo = halo.filter(ImageFilter.GaussianBlur(Q(0.4)))
    ox, oy = int(cx - lw / 2), int(cy - lh / 2)

    def stamp(mask, col):
        m = mask if isinstance(mask, Image.Image) else Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8), "L")
        ov.paste(Image.new("RGBA", m.size, rgba(col)), (ox, oy), m)

    stamp(halo, WHITE)
    stamp(np.maximum(ext, outline), VIOLET)
    stamp(la, WHITE)
    yy, xx = np.mgrid[0:lh, 0:lw].astype(np.float32)
    stripes = (((xx + yy) / Q(6.2)) % 1.0) < 0.68                    # the Z is filled with the print's own bands
    stamp(np.asarray(solid, np.float32) / 255.0 * stripes, VIOLET)


def bracket(d):
    """The mode legends on their bracket above the toggle: SUB left, WARP centre, MULTI right."""
    ink, wh = rgba(VIOLET), rgba(WHITE)
    ow = int(Q(2.4))
    gf = font(FONT_BLOCK, Q(13.5))
    cx, cy = G.TOG
    lw = int(Q(2.6))
    for col, extra in ((wh, int(Q(1.8))), (ink, 0)):
        wd_ = lw + 2 * extra
        for sgn in (-1, 1):
            bx = cx + sgn * 34
            acx = bx - sgn * 8
            d.line([(Q(bx), Q(cy - 44)), (Q(bx), Q(cy - 8))], fill=col, width=wd_)
            d.arc([Q(acx - 8), Q(cy - 16), Q(acx + 8), Q(cy)], 0 if sgn > 0 else 90, 90 if sgn > 0 else 180, fill=col, width=wd_)
            d.line([(Q(acx), Q(cy)), (Q(cx + sgn * 22), Q(cy))], fill=col, width=wd_)
        d.line([(Q(cx), Q(cy - 66)), (Q(cx), Q(cy - 34))], fill=col, width=wd_)
    put(d, Q(cx - 34), Q(cy - 55), "SUB", gf, ink, track=Q(0.5), stroke=ow, stroke_fill=wh)
    put(d, Q(cx + 34), Q(cy - 55), "MULTI", gf, ink, track=Q(0.5), stroke=ow, stroke_fill=wh)
    put(d, Q(cx), Q(cy - 78), "WARP", gf, ink, track=Q(0.5), stroke=ow, stroke_fill=wh)


def signs(d):
    """Our own small signs under the four names: repeats that fade (TIME), two arrows (SPAN), a low-pass slope
    (FILTER), an endless loop (PRESET)."""
    def stroke(pts, w):
        for col, extra in ((rgba(WHITE), 2.0), (rgba(VIOLET), 0.0)):
            d.line([(Q(x), Q(y)) for x, y in pts], fill=col, width=int(Q(w + 2 * extra)), joint="curve")

    def head(x, y, sgn):
        for col, g in ((rgba(WHITE), 2.0), (rgba(VIOLET), 0.0)):
            d.polygon([(Q(x + sgn * (7 + g * 1.4)), Q(y)), (Q(x - sgn * g), Q(y - 5.5 - g)), (Q(x - sgn * g), Q(y + 5.5 + g))], fill=col)

    cx, cy = G.KNOBS["Time"]
    y = cy + G.LABEL_DY + 19
    x = cx - 27
    for wid in (17, 10, 6, 3.5, 2.5):
        stroke([(x, y), (x + wid, y)], 3.2)
        x += wid + 5.5
    cx, cy = G.KNOBS["Span"]
    y = cy + G.LABEL_DY + 19
    for sgn in (-1, 1):
        stroke([(cx + sgn * 6, y), (cx + sgn * 17, y)], 2.6)
        head(cx + sgn * 16, y, sgn)
    cx, cy = G.KNOBS["Filter"]
    y = cy + G.LABEL_DY + 18
    stroke([(cx - 25, y - 4), (cx + 2, y - 4), (cx + 7, y - 6), (cx + 22, y + 7)], 2.8)
    cx, cy = G.KNOBS["Preset"]
    y = cy + G.LABEL_DY + 19
    loop = [(cx + 13 * math.sin(t) , y + 6.0 * math.sin(2 * t)) for t in [2 * math.pi * k / 48 for k in range(49)]]
    stroke(loop, 2.4)
    stroke([(cx - 30, y), (cx - 19, y)], 2.4)
    stroke([(cx + 19, y), (cx + 30, y)], 2.4)


def lettering():
    """Everything printed, as one transparent overlay at K px per face unit."""
    ov = Image.new("RGBA", (G.FW * K, G.FH * K), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    ink, wh = rgba(VIOLET), rgba(WHITE)
    ow = int(Q(2.4))
    # header strip: OUT, the power symbol, IN
    x0, x1, y0, y1 = G.PRINT_IN + 2, G.FW - G.PRINT_IN - 2, 16, 43
    d.rounded_rectangle([Q(x0), Q(y0), Q(x1), Q(y1)], radius=Q(3.5), fill=ink)
    hf = font(FONT_BLOCK, Q(17))
    put(d, Q(x0 + 12), Q((y0 + y1) / 2.0), "OUT", hf, wh, track=Q(0.6), anchor="l")
    put(d, Q(x1 - 12), Q((y0 + y1) / 2.0), "IN", hf, wh, track=Q(0.6), anchor="r")
    polarity(d, Q(G.FW / 2.0 - 2), Q((y0 + y1) / 2.0), wh)
    # names straight on the print, violet capitals with a white outline
    lf = font(FONT_BLOCK, Q(19))
    for name, (cx, cy) in G.KNOBS.items():
        put(d, Q(cx), Q(cy + G.LABEL_DY), name.upper(), lf, ink, track=Q(0.5), stroke=ow, stroke_fill=wh)
    signs(d)
    # the rotary's numbers, 1 .. 6
    nf = font(FONT_BLOCK, Q(14))
    cx, cy = G.KNOBS["Preset"]
    sw = G.SWEEP["Preset"]
    for k in range(6):
        a = math.radians(-sw / 2 + sw / 5 * k)
        put(d, Q(cx + G.NUM_RX * math.sin(a)), Q(cy - G.NUM_RY * math.cos(a)), str(k + 1), nf, ink, stroke=int(Q(2.6)), stroke_fill=wh)
    bracket(d)
    rx, ry = G.REC
    put(d, Q(rx), Q(ry - 49), "Recall", font(FONT_SEMI, Q(21)), ink, track=Q(0.3), stroke=ow, stroke_fill=wh)
    put(d, Q(rx), Q(ry - 31), "LIVE \u00b7 PRESET", font(FONT_SEMI, Q(14)), ink, track=Q(0.2), stroke=int(Q(2.0)), stroke_fill=wh)
    # the name block at the bottom
    wordmark(ov, Q(G.FW / 2.0 + 2), Q(G.WORD_Y), 41)
    fy1 = G.FH - G.PRINT_IN - 1
    d.rounded_rectangle([Q(x0), Q(G.FOOT_Y0), Q(x1), Q(fy1)], radius=Q(3.5), fill=ink)
    mid = (G.FOOT_Y0 + fy1) / 2.0
    mw = 104.0                                                      # the Greasy.wtf mark, where the maker's name sits
    m = gc_mark.mask(Q(mw))
    ov.paste(Image.new("RGBA", m.size, rgba(WHITE)), (int(Q(G.FW / 2.0) - m.width / 2), int(Q(mid) - m.height / 2)), m)
    tf = font(FONT_SEMI, Q(14))
    for x, lines in ((x0 + 48, ("CRATE-DUG", "FILTH")), (x1 - 48, ("MADE FOR", "MPC"))):
        for k, t in enumerate(lines):
            put(d, Q(x), Q(mid - 8 + 16 * k), t, tf, rgba(GROOVE), track=Q(0.8))
    return ov


def noise(w, h, cell, rng):
    small = rng.random((h // cell + 2, w // cell + 2)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize(((w // cell + 2) * cell, (h // cell + 2) * cell), Image.BILINEAR)
    return np.asarray(im.crop((0, 0, w, h)), np.float32) / 255.0 - 0.5


def paint():
    """The whole top face as an RGB image, FW*K x FH*K."""
    w, h = G.FW * K, G.FH * K
    cv_, gr_ = moire(G.FW, G.FH)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.clip((xx * 0.35 + yy * 0.65) / (w * 0.35 + h * 0.65), 0, 1)[..., None]
    face = np.array(SILVER_HI, np.float32) * (1 - t) + np.array(SILVER_LO, np.float32) * t
    del xx, yy, t
    face += (np.array(VIOLET, np.float32) - face) * cv_[..., None]
    face += (np.array(GROOVE, np.float32) - face) * gr_[..., None]
    ov = np.asarray(lettering(), np.float32)
    face += (ov[..., :3] - face) * (ov[..., 3:] / 255.0)
    del ov, cv_, gr_
    # the satin metal-flake finish: fine grain and a few bright flakes, on the silver and on the ink alike
    rng = np.random.default_rng(11)
    face += (noise(w, h, 4, rng) * 17.0)[..., None]
    fl = noise(w, h, 5, rng)
    face += (np.clip((fl - 0.30) * 5.0, 0, 1) * 30.0)[..., None]
    return Image.fromarray(np.clip(face, 0, 255).astype(np.uint8), "RGB")


def cap_texture(n=512):
    """The spun-aluminium knob cap seen from above: conic reflections and fine lathe rings."""
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    dx, dy = xx - (n - 1) / 2.0, yy - (n - 1) / 2.0
    rn = np.hypot(dx, dy) / (n / 2.0)
    th = np.arctan2(dy, dx)
    rng = np.random.default_rng(5)
    la = math.radians(-128.0)
    conic = 0.755 + 0.170 * np.cos(2 * (th - la)) + 0.080 * np.cos(4 * (th - la)) + 0.045 * np.cos(6 * (th - la) + 0.7)
    ring = rng.normal(0, 0.030, 70).astype(np.float32)
    v = conic + ring[np.clip((rn * 64).astype(np.int32), 0, 69)] * (0.3 + rn)
    v += 0.05 * np.exp(-(rn / 0.045) ** 2)
    return Image.fromarray(np.clip(v[..., None] * np.array((246, 246, 250), np.float32), 0, 255).astype(np.uint8), "RGB")


if __name__ == "__main__":
    out_dir = os.path.join(HERE, "chassis")
    os.makedirs(out_dir, exist_ok=True)
    im = paint()
    im.save(os.path.join(out_dir, "face.png"), optimize=True)
    cap_texture().save(os.path.join(out_dir, "cap.png"), optimize=True)
    print("face_paint: %dx%d -> %s" % (im.width, im.height, os.path.join(out_dir, "face.png")))
