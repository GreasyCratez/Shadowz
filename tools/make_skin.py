#!/usr/bin/env python3
"""Shadowz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The PEDAL page is the pedal laid out upright, as it sits on the floor (docs/DESIGN.md, "Reskin 2026-12-08", has the
photo-vs-ours list): a slim die-cast box in satin silver, printed in one violet ink with a moire of our own, and real
hardware on it: four spun-aluminium knobs in a thin black knurled ring with a black pointer nose, a nickel mini toggle,
a lit Recall push switch, a SAVE key, a red LED jewel and one footswitch, jack nuts on the top edge. No brand, logo,
product name or artwork of the real pedal anywhere.

The moire is ours and it tells the plugin's story (a sundial): the footswitch is the gnomon and the LED is the sun.
Rings open from the footswitch like shadows creeping round a dial; they are also record grooves (a fine bright groove
runs in every fourth band); a fan of rays leaves the LED and bends into them. Both are level lines of one smooth
potential, so the bands swell where the potential is flat and thin out where it is steep, with crisp edges.

Things the pedal does not have (output level, stereo width, tempo sync, the expression jack's target and value, touch
shortcuts for the mode and the six slots) sit on an outboard unit to the right: the same print, inverted (violet
ground, silver lettering), the rings carrying on behind it, much quieter.

Two tabs (function keys):
  PEDAL   strip A (TIME, FILTER), strip B (SPAN, PRESET), strip C (mode toggle, Recall lamp, SAVE, footswitch),
          outboard strip D (LEVEL, WIDTH, EXP, SYNC). Each strip is one Q-Link column, read top to bottom.
  BENT    the circuit-bent delay board (tools/bent_board.py, shared by the family; tools/bent_spec.py), two Q-Link
          columns: Umbra, Penumbra, Dusk, Flare | Gnomon, Zenith, Hours, BEND.

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws values in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_BLOCK = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")       # OFL: the heavy block capitals of the print

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/shadow_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Time", "Span", "Filter", "Mode", "Preset", "Recall", "Save", "Engage", "Width", "Sync", "Exp To", "Exp",
          "Umbra", "Penumbra", "Dusk", "Flare", "Gnomon", "Zenith", "Hours", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Mode": ["Sub", "Warp", "Multi"], "Preset": ["1", "2", "3", "4", "5", "6"], "Exp To": ["Off", "Time", "Span", "Filter"],
           "Hours": ["Stock", "Stepped", "Crawl"]}
BOOLS = ["Recall", "Save", "Engage", "Sync", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (sampled from the photo: satin silver, one violet ink) and geometry
# ------------------------------------------------------------------------------------------------------------------
SILVER_HI = (228, 228, 227)
SILVER_LO = (204, 204, 205)
VIOLET = (93, 75, 158)          # the one ink of the print
VIOLET_DK = (62, 48, 124)       # the same ink where it has to carry small text on silver parts of the outboard unit
GROOVE = (226, 219, 250)        # the fine bright groove in every fourth band
WHITE = (252, 252, 254)         # the white outline round the printed letters
RED_LED = (236, 30, 38)
GREEN_LED = (64, 220, 104)
PANEL_TOP, PANEL_BOT = (74, 58, 138), (54, 41, 110)    # the outboard unit: the print inverted
PANEL_TEXT = (246, 244, 253)
PANEL_SOFT = (208, 200, 240)
SHADOW = (30, 22, 62)
BG_TOP, BG_BOT = (27, 23, 44), (11, 9, 20)
W, HT = 1280, 628
SS = 4                          # supersampling of every piece of hardware
PS = 3                          # supersampling of the print

PED_X, PED_Y, PED_W, PED_H = 18, 24, 328, 592
PRINT_IN = 9                    # the print stops this far from the box edge, as on the real box
FOOT_Y0 = PED_Y + 538           # the violet footer strip starts here
FACE_CW = 84                    # width of the face knobs' cells (and of their Q-Link frames, less the gap)
QGAP = 6                        # Q-Link frame gap round a column's controls
KNOB, KNOB_R = 78, 31           # film-strip cell and the radius of the knob's black ring
T_CX, T_CY = 76, 109            # TIME
S_CX, S_CY = 288, 109           # SPAN
F_CX, F_CY = 76, 262            # FILTER
P_CX, P_CY = 288, 262           # PRESET
LABEL_DY = 54                   # printed name centre below the knob centre
SLOT_DY = 66                    # value slot top below the knob centre
PW = 66                         # value slot width on the face
VAL_H = 22
TOG_CX, TOG_CY, TOG = 182, 194, 48
REC_CX, REC_CY, REC = 182, 318, 46
SAVE_CX, SAVE_CY, SAVE_W, SAVE_H = 182, 376, 60, 32
FS_CX, FS_CY, FS = 182, 458, 76
LED_CX, LED_CY, LED = 87, 456, 40
OUT_X, OUT_W = 364, 902
CX_D = 440
OB_CY = (132, 264, 396)
OB_PW = 84
OB_LABEL_DY = -52               # outboard: printed name centre below the knob centre (inside the Q-Link frame)
OB_PILL = 28
SYNC_Y, SYNC_W, SYNC_H = 500, 116, 48
RX = 540                        # left edge of the outboard unit's touch blocks


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb) + (int(a),)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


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


def down(im, w, h):
    """Downsample an RGBA image with premultiplied alpha (no dark fringes round the hardware)."""
    return im.convert("RGBa").resize((w, h), Image.LANCZOS).convert("RGBA")


def gblur(a, sigma):
    """Gaussian blur of a float array (PIL cannot blur floats)."""
    if sigma <= 0:
        return a
    rad = max(1, int(sigma * 3 + 0.5))
    k = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sigma) ** 2).astype(np.float32)
    k /= k.sum()
    p = np.pad(a, ((rad, rad), (0, 0)), mode="edge")
    out = sum(k[i] * p[i:i + a.shape[0]] for i in range(2 * rad + 1))
    p = np.pad(out, ((0, 0), (rad, rad)), mode="edge")
    return sum(k[i] * p[:, i:i + a.shape[1]] for i in range(2 * rad + 1)).astype(np.float32)


def blur8(a, sigma):
    """Fast blur of a 0..1 mask (through an 8-bit image): for shadows and glows."""
    im = Image.fromarray(np.clip(a * 255.0, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(sigma))
    return np.asarray(im, np.float32) / 255.0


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


def aa(d):
    """Coverage of a signed distance (pixels, positive inside)."""
    return np.clip(d + 0.5, 0.0, 1.0).astype(np.float32)


class Cv:
    """A float RGBA canvas for the hardware pieces: layers go 'over' each other, then it is downsampled."""

    def __init__(self, w, h):
        self.C = np.zeros((h, w, 3), np.float32)
        self.A = np.zeros((h, w), np.float32)

    def over(self, rgb, a):
        a = np.clip(a, 0.0, 1.0).astype(np.float32)
        rgb = np.asarray(rgb, np.float32)
        if rgb.ndim == 1:
            rgb = rgb[None, None, :]
        na = a + self.A * (1.0 - a)
        self.C = (rgb * a[..., None] + self.C * (self.A * (1.0 - a))[..., None]) / np.maximum(na, 1e-6)[..., None]
        self.A = na

    def image(self, w, h):
        arr = np.dstack([np.clip(self.C + 0.5, 0, 255), np.clip(self.A * 255.0 + 0.5, 0, 255)]).astype(np.uint8)
        return down(Image.fromarray(arr, "RGBA"), w, h)


# ------------------------------------------------------------------------------------------------------------------
# One light, top left: matte shading and a chrome environment for the nickel parts
# ------------------------------------------------------------------------------------------------------------------
_L = np.array((-0.46, -0.62, 0.64), np.float32)
_L /= np.linalg.norm(_L)
_HV = _L + np.array((0, 0, 1), np.float32)
_HV /= np.linalg.norm(_HV)
_ENV_T = np.array([0.00, 0.18, 0.33, 0.43, 0.50, 0.61, 0.73, 0.86, 1.00])
_ENV_V = np.array([0.40, 0.52, 0.22, 0.50, 0.77, 1.00, 0.84, 0.96, 1.00])     # ground, dark horizon band, bright sky


def normals(Hm):
    gy, gx = np.gradient(Hm.astype(np.float32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    return -gx * inv, -gy * inv, inv


def lit(Hm, amb=0.5, gloss=0.2, shin=24):
    """(diffuse factor, specular add 0..255) of a height map; a flat surface gets (1, 0)."""
    nx, ny, nz = normals(Hm)
    diff = np.clip(nx * _L[0] + ny * _L[1] + nz * _L[2], 0.0, None)
    sh = (amb + (1.0 - amb) * diff) / (amb + (1.0 - amb) * _L[2])
    sp = np.clip(nx * _HV[0] + ny * _HV[1] + nz * _HV[2], 0.0, 1.0) ** shin - _HV[2] ** shin
    return sh.astype(np.float32), (255.0 * gloss * np.clip(sp, 0.0, None)).astype(np.float32)


def chrome_env(Hm, tint=(1.0, 1.0, 1.0)):
    """Polished metal: the surface normal looks up a bright-sky / dark-horizon gradient."""
    nx, ny, _nz = normals(Hm)
    t = 0.5 - 0.5 * (nx * 0.58 + ny * 0.81)
    v = np.interp(t, _ENV_T, _ENV_V).astype(np.float32)
    return np.clip(v[..., None] * 255.0 * np.array(tint, np.float32)[None, None, :], 0, 255)


def grid(big):
    c = (big - 1) / 2.0
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    return xx - c, yy - c


def hexd(dx, dy):
    """Distance field of a hexagon with flat top and bottom (points left and right, as on the photo): the apothem."""
    return np.maximum(np.abs(dy), 0.5 * np.abs(dy) + 0.8660254 * np.abs(dx))


NICKEL = (0.99, 0.915, 0.82)           # the warm nickel of the photo's switch hardware


# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, R, frames=127, sweep=300.0, centre_deg=0.0):
    """The pedal's knob seen from above: a spun-aluminium cap (the conic reflection stays put, the light does not
    turn) in a thin black knurled ring that carries a black pointer nose with a white notch. The nose and the knurl
    turn; the pointer angle is exact in every frame."""
    big = size * SS
    Rb = float(R * SS)
    dx, dy = grid(big)
    rn = np.hypot(dx, dy) / Rb
    th = np.arctan2(dy, dx)
    rng = np.random.default_rng(5)
    la = math.radians(-128.0)                                    # where the light comes from
    conic = 0.770 + 0.150 * np.cos(2 * (th - la)) + 0.070 * np.cos(4 * (th - la)) + 0.035 * np.cos(6 * (th - la) + 0.7)
    nring = max(8, int(R * 0.80 / 0.55))
    ringn = rng.normal(0, 0.020, nring + 2).astype(np.float32)   # fine lathe rings
    capb = conic + ringn[np.clip((rn / 0.80 * nring).astype(np.int32), 0, nring + 1)] * (0.3 + rn)
    capb = capb * (1.0 - 0.05 * rn * rn) + 0.05 * np.exp(-(rn / 0.045) ** 2)
    cap_rgb = np.clip(capb, 0, 1.02)[..., None] * np.array((250, 250, 253), np.float32)
    chb = 0.62 + 0.38 * np.cos(th - la)                          # the chamfer catches the light on the lit side
    ch_rgb = np.clip(chb, 0.3, 1.02)[..., None] * np.array((244, 244, 249), np.float32)
    cap_a = aa((0.800 - rn) * Rb)
    edge_a = aa((0.808 - rn) * Rb)                               # a hairline between the face and the chamfer
    ch_a = aa((0.872 - rn) * Rb)
    lightk = np.clip(np.cos(th - la), 0.0, 1.0) ** 2
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    nk = 46                                                      # knurl ridges
    for fi in range(frames):
        v = fi / max(1, frames - 1)
        ang = math.radians(-90 + centre_deg - sweep / 2 + sweep * v)
        ux, uy = math.cos(ang), math.sin(ang)
        u = (dx * ux + dy * uy) / Rb
        w_ = (-dx * uy + dy * ux) / Rb
        k = 0.5 + 0.5 * np.cos(nk * (th - ang))
        ring_a = aa((1.0 - 0.022 * (1.0 - k) - rn) * Rb)
        ring_b = 15.0 + k * (16.0 + 62.0 * lightk) + 10.0 * sstep(0.955, 0.90, rn)
        s = np.clip((u - 0.84) / 0.44, 0.0, 1.0)
        hw = (0.27 * (1.0 - s) ** 1.25 + 0.072) * np.sqrt(np.clip(1.0 - s ** 8, 0.0, 1.0))
        tab_a = aa((hw - np.abs(w_)) * Rb) * (u > 0.78) * (u < 1.285)
        body_a = np.maximum(ring_a, tab_a)
        tab_b = 20.0 + 24.0 * np.clip(w_ * (-uy * _L[0] + ux * _L[1]) / 0.12, 0.0, 1.0)
        body_b = np.where(rn < 1.0 - 0.022, ring_b, tab_b)
        notch_a = aa((0.040 - np.abs(w_)) * Rb) * aa((u - 1.02) * Rb) * aa((1.225 - u) * Rb)
        sh = blur8(shift(body_a, 0.075 * Rb, 0.135 * Rb), 0.075 * Rb) * 0.46
        sh = np.maximum(sh, blur8(shift(body_a, 0.02 * Rb, 0.045 * Rb), 0.028 * Rb) * 0.40)
        cv = Cv(big, big)
        cv.over(SHADOW, sh)
        cv.over(body_b[..., None] * np.array((1.0, 1.0, 1.06), np.float32), body_a)
        cv.over((246, 246, 248), notch_a)
        cv.over(ch_rgb, ch_a)
        cv.over((120, 120, 128), edge_a * 0.55)
        cv.over(cap_rgb, cap_a)
        strip.paste(cv.image(size, size), (0, fi * size))
    return strip


def toggle_strip(size, positions):
    """Mini toggle seen from above: a nickel hex nut under a stepped round collar, a dark throat, and the bat pointing
    at you (a ball), leaning left or right. positions: lever direction per frame: -1 left, 0 centre, 1 right."""
    big = size * SS
    dx, dy = grid(big)
    r = np.hypot(dx, dy)
    ap = 15.0 * SS                                               # nut apothem
    hd = hexd(dx, dy)
    nut_a = aa(ap - hd)

    def step(rad, height, edge):
        return height * SS * np.sqrt(np.clip(1.0 - (1.0 - np.clip((rad * SS - r) / (edge * SS), 0.0, 1.0)) ** 2, 0.0, 1.0))

    h_nut = 3.2 * SS * sstep(0.0, 1.0, (ap - hd) / (2.0 * SS))
    Hm = gblur(h_nut + step(14.2, 2.6, 2.2) + step(11.0, 1.8, 1.6) - step(7.6, 3.0, 1.2), 0.45 * SS)
    metal = chrome_env(Hm, NICKEL)
    throat = aa(7.2 * SS - r)
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        cv = Cv(big, big)
        cv.over(SHADOW, blur8(shift(nut_a, 2.0 * SS, 3.4 * SS), 2.0 * SS) * 0.55)
        cv.over(SHADOW, blur8(nut_a, 0.9 * SS) * 0.35)
        cv.over(metal, nut_a)
        cv.over((26, 22, 24), throat * 0.94)
        # the bat: a tapered capsule from the pivot to the tip, the tip nearer the eye (bigger, higher)
        L = 9.5 * SS * pos
        t = np.clip((dx * L) / max(L * L, 1e-6), 0.0, 1.0) if pos else np.zeros_like(dx)
        px, py = dx - t * L, dy
        rad = (4.0 + 1.9 * (t if pos else 1.0)) * SS
        dist = np.hypot(px, py)
        bat_a = aa(rad - dist)
        hb = (6.0 + 9.0 * t) * SS + np.sqrt(np.clip(rad * rad - dist * dist, 0.0, None)) * 1.1
        bat = chrome_env(gblur(np.where(dist < rad, hb, 0.0), 0.35 * SS), (1.0, 0.985, 0.95))
        cv.over(SHADOW, blur8(shift(bat_a, 2.4 * SS, 3.4 * SS), 1.5 * SS) * 0.6 * nut_a)
        cv.over((40, 34, 34), aa(rad + 0.7 * SS - dist) * 0.8)
        cv.over(bat, bat_a)
        glint = np.exp(-(((dx - L + 1.7 * SS) / (1.6 * SS)) ** 2 + ((dy + 2.1 * SS) / (1.3 * SS)) ** 2))
        cv.over((255, 255, 255), glint * 0.9 * bat_a)
        strip.paste(cv.image(size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """Footswitch from above: a big nickel hex nut, a polished collar and the dull, warm, flat-topped button."""
    big = size * SS
    dx, dy = grid(big)
    r = np.hypot(dx, dy)
    rng = np.random.default_rng(9)
    ap = 0.392 * big
    hd = hexd(dx, dy)
    nut_a = aa(ap - hd)
    h_nut = 6.0 * SS * sstep(0.0, 1.0, (ap - hd) / (3.0 * SS))
    r_co, r_ci = 0.352 * big, 0.284 * big
    mid, half = (r_co + r_ci) / 2, (r_co - r_ci) / 2
    h_col = 5.5 * SS * np.sqrt(np.clip(1.0 - ((r - mid) / half) ** 2, 0.0, 1.0))
    metal = chrome_env(gblur(h_nut + h_col, 0.5 * SS), NICKEL)
    well = aa(r_ci - r)
    r_cap = (0.270 if not pressed else 0.262) * big
    cap_a = aa(r_cap - r)
    h_cap = 3.2 * SS * np.sqrt(np.clip(1.0 - (1.0 - np.clip((r_cap - r) / (3.4 * SS), 0.0, 1.0)) ** 2, 0.0, 1.0))
    shd, spc = lit(gblur(h_cap, 0.4 * SS), amb=0.58, gloss=0.22, shin=14)
    grain = np.asarray(Image.fromarray(rng.normal(128, 30, (big // 2, big // 2)).clip(0, 255).astype(np.uint8)).resize((big, big), Image.BILINEAR),
                       np.float32) - 128.0
    base = np.array((146, 116, 96) if not pressed else (126, 99, 82), np.float32)
    cap = np.clip(base[None, None, :] * shd[..., None] + spc[..., None] + grain[..., None] * 0.30, 0, 255)
    sheen = np.clip(1.0 - np.hypot(dx + 0.07 * big, dy + 0.08 * big) / (0.26 * big), 0.0, 1.0) ** 2
    cv = Cv(big, big)
    cv.over(SHADOW, blur8(shift(nut_a, 2.6 * SS, 4.2 * SS), 2.8 * SS) * 0.55)
    cv.over(SHADOW, blur8(nut_a, 1.0 * SS) * 0.35)
    cv.over(metal, nut_a)
    cv.over((30, 24, 22), well * 0.94)
    cv.over(SHADOW, blur8(shift(cap_a, 1.2 * SS, 1.8 * SS), 1.2 * SS) * (0.5 if not pressed else 0.2) * well)
    cv.over(cap, cap_a)
    cv.over((255, 244, 232), sheen * (0.30 if not pressed else 0.16) * cap_a)
    return cv.image(size, size)


def led_strip(size, colours):
    """LED jewel: a thin nickel lip and a clear red dome with two small glints; lit frames throw a glow on the face."""
    big = size * SS
    dx, dy = grid(big)
    r = np.hypot(dx, dy)
    r_out, r_in = 0.30 * big, 0.232 * big
    lip_a = aa(r_out - r)
    h_lip = 2.4 * SS * np.sqrt(np.clip(1.0 - ((r - (r_out + r_in) / 2) / ((r_out - r_in) / 2)) ** 2, 0.0, 1.0))
    lip = chrome_env(gblur(h_lip, 0.4 * SS), NICKEL)
    lens_a = aa(r_in - r)
    rr = np.clip(r / r_in, 0.0, 1.0)
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        cv = Cv(big, big)
        if col:
            cv.over(mix(col, (255, 150, 190), 0.35), np.exp(-(r / (0.36 * big)) ** 2.2) * 0.62)
        cv.over(SHADOW, blur8(shift(lip_a, 0.8 * SS, 1.4 * SS), 1.2 * SS) * 0.4)
        cv.over(lip, lip_a)
        if col:
            core = np.array(mix(col, (255, 236, 214), 0.72), np.float32)
            body = np.array(col, np.float32)
            rim = np.array(mix(col, (60, 0, 10), 0.55), np.float32)
            t1 = sstep(0.0, 0.62, rr)[..., None]
            t2 = sstep(0.55, 1.0, rr)[..., None]
            lens = (core * (1 - t1) + body * t1) * (1 - t2) + rim * t2
        else:
            body = np.array((104, 18, 26), np.float32)
            rim = np.array((48, 6, 12), np.float32)
            t2 = sstep(0.2, 1.0, rr)[..., None]
            lens = body * (1 - t2) + rim * t2
        cv.over(lens, lens_a)
        for gx_, gy_ in ((-0.085, -0.09), (0.035, -0.10)):                       # the two little glints of the photo
            g = np.exp(-(((dx - gx_ * big) / (0.034 * big)) ** 2 + ((dy - gy_ * big) / (0.045 * big)) ** 2))
            cv.over((255, 255, 255), g * (0.92 if col else 0.5) * lens_a)
        strip.paste(cv.image(size, size), (0, fi * size))
    return strip


def lamp_button(size, colour):
    """The Recall switch: a small lit dome in a black collar (green = LIVE, red = PRESET)."""
    big = size * SS
    dx, dy = grid(big)
    r = np.hypot(dx, dy)
    r_out, r_in = 0.37 * big, 0.268 * big
    col_a = aa(r_out - r)
    h_ring = 3.0 * SS * np.sqrt(np.clip(1.0 - ((r - (r_out + r_in) / 2) / ((r_out - r_in) / 2)) ** 2, 0.0, 1.0))
    shd, spc = lit(gblur(h_ring, 0.5 * SS), amb=0.45, gloss=0.5, shin=30)
    ring = np.clip(np.array((30, 29, 34), np.float32)[None, None, :] * shd[..., None] + spc[..., None], 0, 255)
    lens_a = aa(r_in - r)
    rr = np.clip(r / r_in, 0.0, 1.0)
    core = np.array(mix(colour, (255, 255, 255), 0.62), np.float32)
    body = np.array(colour, np.float32)
    rim = np.array(mix(colour, (10, 8, 20), 0.5), np.float32)
    off = np.hypot(dx + 0.03 * big, dy + 0.04 * big) / r_in
    t1 = sstep(0.0, 0.7, off)[..., None]
    t2 = sstep(0.62, 1.0, rr)[..., None]
    lens = (core * (1 - t1) + body * t1) * (1 - t2) + rim * t2
    cv = Cv(big, big)
    cv.over(colour, np.exp(-(r / (0.44 * big)) ** 2.6) * 0.5)
    cv.over(SHADOW, blur8(shift(col_a, 1.4 * SS, 2.4 * SS), 1.6 * SS) * 0.5)
    cv.over(ring, col_a)
    cv.over(lens, lens_a)
    g = np.exp(-(((dx + 0.09 * big) / (0.07 * big)) ** 2 + ((dy + 0.11 * big) / (0.05 * big)) ** 2))
    cv.over((255, 255, 255), g * 0.8 * lens_a)
    return cv.image(size, size)


def rr_sdf(w, h, rad, grow=0.0):
    """Signed distance (positive inside) of a w x h rounded rectangle on a w x h pixel grid."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    qx = np.abs(xx + 0.5 - w / 2.0) - (w / 2.0 + grow - rad)
    qy = np.abs(yy + 0.5 - h / 2.0) - (h / 2.0 + grow - rad)
    return rad - (np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) + np.minimum(np.maximum(qx, qy), 0.0))


def save_key(w, h, lit_up):
    """Our SAVE key (the real pedal saves on a long press): a small glossy key cap with its name on it, lit when held."""
    bw, bh = w * SS, h * SS
    d0 = rr_sdf(bw, bh, 6.5 * SS, grow=-2.0 * SS)
    d1 = rr_sdf(bw, bh, 5.0 * SS, grow=-4.2 * SS)
    body_a = aa(d0)
    cap_a = aa(d1)
    h_cap = 3.0 * SS * np.sqrt(np.clip(1.0 - (1.0 - np.clip(d1 / (3.6 * SS), 0.0, 1.0)) ** 2, 0.0, 1.0))
    shd, spc = lit(gblur(h_cap, 0.5 * SS), amb=0.5, gloss=0.55, shin=26)
    base = np.array((214, 204, 255) if lit_up else (58, 46, 112), np.float32)
    cap = np.clip(base[None, None, :] * shd[..., None] + spc[..., None], 0, 255)
    cv = Cv(bw, bh)
    if lit_up:
        cv.over((200, 184, 255), blur8(body_a, 2.0 * SS) * 0.7)
    cv.over(SHADOW, blur8(shift(body_a, 1.0 * SS, 1.8 * SS), 1.3 * SS) * 0.5)
    cv.over((24, 20, 40), body_a)
    cv.over(cap, cap_a)
    im = Image.fromarray(np.dstack([np.clip(cv.C + 0.5, 0, 255), np.clip(cv.A * 255 + 0.5, 0, 255)]).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im)
    put(d, bw / 2, bh / 2 - (0 if lit_up else 0.4 * SS), "SAVE", font(FONT_BLOCK, 15 * SS), rgba(VIOLET_DK if lit_up else WHITE), track=0.8 * SS)
    return down(im, w, h)


def pill_button(text, on, w, h, size=17):
    """Touch keys of the outboard unit: a silver outline; the chosen one is a solid silver key with violet print."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    rad = 9 * SS
    box = [2 * SS, 2 * SS, w * SS - 2 * SS, h * SS - 2 * SS]
    if on:
        d.rounded_rectangle([box[0], box[1] + SS, box[2], box[3] + SS], radius=rad, fill=rgba(SHADOW, 120))
        d.rounded_rectangle(box, radius=rad, fill=(238, 238, 242, 255))
        d.rounded_rectangle([box[0] + SS, box[1] + SS, box[2] - SS, box[1] + (box[3] - box[1]) * 0.5], radius=rad - SS, fill=(250, 250, 253, 255))
        d.rounded_rectangle(box, radius=rad, outline=(255, 255, 255, 255), width=SS)
    else:
        d.rounded_rectangle(box, radius=rad, fill=(255, 255, 255, 22), outline=rgba(PANEL_SOFT, 235), width=int(SS * 1.6))
    put(d, w * SS / 2, h * SS / 2, text, font(FONT_BLOCK, size * SS), rgba(VIOLET_DK) if on else rgba(PANEL_TEXT), track=0.9 * SS)
    return down(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# TUI plumbing (as in the other pedals)
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_size(wd):
    return wd.get("cw", max(wd["size"], wd["pw"]) + 8), wd["size"] + wd["pill"] + VAL_H


def knob_cell_def(wd):
    """Knob + value readout. The cell is the knob plus a strip below it (the printed name is in the background)."""
    w, h = knob_cell_size(wd)
    size = wd["size"]
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd.get("frames", 127)), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(wd["vcol"]), 21.0),
                      "%d %d %d %d" % ((w - wd["pw"]) // 2, size + wd["pill"] - 1, wd["pw"], VAL_H), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def lever_def(strip, w, h, frames):
    children = [focus_child(w, h),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (w, h),
                      "No", "Show", "Always")]
    return component_definition(acts("menu overlay"), children, "00000000")


def cell_name(wd):
    return "knob_%s_%d_%d_%d_%s" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"], argb(wd["vcol"])[2:])


# ------------------------------------------------------------------------------------------------------------------
# The print: our moire
# ------------------------------------------------------------------------------------------------------------------
def moire(w, h):
    """Our own pattern, in face coordinates. One smooth potential f; the violet bands are the level sets of f.

      rings   f = distance from the footswitch (the gnomon) in band widths, pushed about by a slow terrain that grows
              with the distance: round the switch the rings are true circles (record grooves), further out they bend,
              swell where the terrain flattens the slope and thin out where it steepens it;
      rays    f = the angle round the LED (the sun), blended in near it: a fan of rays that curls into the rings;
      bay     a hill at the mode switch lifts f past the last ring there, so the print opens round the legends.

    Returns (violet coverage, bright-groove coverage), both h x w floats 0..1."""
    ss = 4
    yy, xx = np.mgrid[0:h * ss, 0:w * ss].astype(np.float32)
    x = (xx + 0.5) / ss
    y = (yy + 0.5) / ss
    gx, gy = float(FS_CX - PED_X), float(FS_CY - PED_Y)
    sx, sy = float(LED_CX - PED_X), float(LED_CY - PED_Y)
    period = 12.0
    r = np.hypot(x - gx, y - gy)
    terrain = (40.0 * np.sin(x * 0.0195 + 0.6) * np.cos(y * 0.0150 + 0.3) + 28.0 * np.sin((x * 0.8 + y) * 0.0125 + 2.1)
               + 15.0 * np.sin(x * 0.043 - y * 0.027 + 0.5))
    fr = (r + terrain * sstep(62.0, 235.0, r)) / period
    fr = fr + 0.0 * np.exp(-(((x - (TOG_CX - PED_X)) / 74.0) ** 2 + ((y - (TOG_CY - PED_Y + 20)) / 62.0) ** 2))     # the bay
    lx, ly = x - sx, y - sy
    rl = np.hypot(lx, ly)
    th = np.arctan2(ly, lx)                   # 0 = toward the footswitch
    th2 = np.arctan2(-ly, -lx)                # the same angle with its cut on the footswitch side, where the fan is off
    ff = th2 * 72.0 / (2.0 * np.pi)
    wf = sstep(0.55, 1.55, np.abs(th)) * sstep(150.0, 36.0, rl)
    f = fr * (1.0 - wf) + ff * wf
    gy_, gx_ = np.gradient(f)
    g = np.hypot(gx_, gy_) * ss               # slope of f per face pixel
    frac = f - np.floor(f)
    duty = 0.5 + 0.17 * np.sin(x * 0.021 + y * 0.017 + 1.0)
    band = np.abs(frac - 0.5) < duty / 2.0
    band &= fr < 27.0                         # the last ring
    groove = (np.abs(frac - 0.5) < 0.70 * g) & (np.floor(f) % 4 == 0) & band & (duty / np.maximum(g, 1e-4) > 4.6) & (wf < 0.15)
    inset = rr_sdf(w * ss, h * ss, 5.0 * ss, grow=-PRINT_IN * ss) > 0

    def cut(cx_, cy_, hw_, hh_, rad_):            # a silver cut-out in the print, as the real one has behind its legends
        qx = np.abs(x - (cx_ - PED_X)) - (hw_ - rad_)
        qy = np.abs(y - (cy_ - PED_Y)) - (hh_ - rad_)
        return (np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0)) < rad_

    keep = ~(cut(TOG_CX, TOG_CY - 46, 66, 68, 14) | cut(REC_CX, REC_CY - 20, 52, 38, 12))
    band &= keep
    groove &= keep
    band &= inset & (y < FOOT_Y0 - PED_Y)
    groove &= inset & (y < FOOT_Y0 - PED_Y)

    def cov(m):
        return np.asarray(Image.fromarray((m * 255).astype(np.uint8), "L").resize((w, h), Image.LANCZOS), np.float32) / 255.0

    return cov(band), cov(groove)


def sparkle(arr, seed, amount=1.0):
    """The satin metallic finish: fine grain and a few bright flakes, on the silver and on the ink alike."""
    rng = np.random.default_rng(seed)
    h, w = arr.shape[:2]
    n = rng.normal(0.0, 3.2 * amount, (h, w)).astype(np.float32)
    n += (rng.random((h, w)) < 0.025) * 9.0 * amount
    return np.clip(arr + n[..., None], 0, 255)


def pedal_face():
    w, h = PED_W, PED_H
    cv_, gr_ = moire(w, h)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.clip((xx * 0.35 + yy * 0.65) / (w * 0.35 + h * 0.65), 0, 1)[..., None]
    base = np.array(SILVER_HI, np.float32) * (1 - t) + np.array(SILVER_LO, np.float32) * t
    face = base * (1 - cv_[..., None]) + np.array(VIOLET, np.float32) * cv_[..., None]
    face = face * (1 - gr_[..., None]) + np.array(GROOVE, np.float32) * gr_[..., None]
    return face


def panel_face():
    """The outboard unit's ground: the ink as the paint, and the footswitch's rings carrying on behind it, faint."""
    w, h = OUT_W, PED_H
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (yy / h)[..., None]
    base = np.array(PANEL_TOP, np.float32) * (1 - t) + np.array(PANEL_BOT, np.float32) * t
    r = np.hypot(xx + OUT_X - FS_CX, yy + PED_Y - FS_CY)
    f = r / 22.0
    frac = f - np.floor(f)
    band = np.clip((0.25 - np.abs(frac - 0.5)) * 22.0 + 0.5, 0, 1)
    groove = np.clip(0.8 - np.abs(frac - 0.5) * 22.0, 0, 1) * (np.floor(f) % 4 == 0)
    fade = (0.35 + 0.65 * sstep(w * 1.0, 0.0, xx)) * (rr_sdf(w, h, 5.0, grow=-PRINT_IN) > 0)
    out = base + (band * 7.0 * fade)[..., None] + (groove * 16.0 * fade)[..., None]
    return out


def box(im, x, y, face, seed, rad=13.0, roll=6.0):
    """Put a die-cast box on the page: rounded corners, a rolled edge that catches the light top left and falls into
    shade bottom right, the satin sparkle, and a soft shadow on the bench."""
    h, w = face.shape[:2]
    d = rr_sdf(w, h, rad)
    edge = np.clip(d / roll, 0.0, 1.0)
    Hm = roll * 0.62 * np.sqrt(np.clip(1.0 - (1.0 - edge) ** 2, 0.0, 1.0))
    shd, spc = lit(Hm, amb=0.5, gloss=0.35, shin=18)
    arr = sparkle(face, seed) * shd[..., None] + spc[..., None]
    a = aa(d)
    pad = 40
    sh = np.zeros((h + 2 * pad, w + 2 * pad), np.float32)
    sh[pad:pad + h, pad:pad + w] = a
    sh = blur8(shift(sh, 5, 9), 9.0) * 0.62
    shadow = Image.fromarray(np.dstack([np.zeros(sh.shape + (3,), np.float32), sh[..., None] * 255]).astype(np.uint8), "RGBA")
    im.alpha_composite(shadow, (x - pad, y - pad), (0, 0))
    layer = Image.fromarray(np.dstack([np.clip(arr, 0, 255), a[..., None] * 255]).astype(np.uint8), "RGBA")
    im.alpha_composite(layer, (x, y))


def jack_top(im, cx, top):
    """A 1/4 inch jack on the top edge, seen from above at a grazing angle: black washer, nickel hex nut (three
    facets), the threaded bush with the dark mouth of the socket."""
    s = SS
    w, h = 80, 26
    big = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = w * s / 2
    b = h * s

    def bar(x0, x1, y0, y1, ctop, cbot, rad=0.0):
        n = max(1, int((y1 - y0) * s))
        for k in range(n):
            t = k / max(1, n - 1)
            d.line([(c + x0 * s, b - y1 * s + k), (c + x1 * s, b - y1 * s + k)], fill=rgba(mix(ctop, cbot, t)))
        if rad:
            pass

    bar(-18, 18, 15.5, 21.5, (236, 232, 218), (150, 146, 132))                       # the bush
    d.rounded_rectangle([c - 11 * s, b - 21.8 * s, c + 11 * s, b - 20.2 * s], radius=s, fill=(36, 32, 30, 255))
    for k in range(3):
        yy = b - (17.0 + 1.5 * k) * s
        d.line([(c - 18 * s, yy), (c + 18 * s, yy)], fill=(118, 114, 104, 255), width=max(1, s // 3))
    for x0, x1, ctop, cbot in ((-27, -13.5, (176, 174, 176), (104, 102, 108)), (-13.5, 14, (255, 255, 255), (188, 188, 194)),
                               (14, 27, (214, 212, 216), (128, 126, 132))):          # the nut's three facets
        bar(x0, x1, 5.5, 15.5, ctop, cbot)
    for xx in (-13.5, 14):
        d.line([(c + xx * s, b - 15.5 * s), (c + xx * s, b - 5.5 * s)], fill=(96, 94, 100, 255), width=max(1, s // 2))
    d.line([(c - 27 * s, b - 15.3 * s), (c + 27 * s, b - 15.3 * s)], fill=(255, 255, 255, 255), width=max(1, s // 2))
    d.rounded_rectangle([c - 34 * s, b - 6.5 * s, c + 34 * s, b + 2 * s], radius=2.5 * s, fill=(20, 20, 23, 255))    # washer
    d.line([(c - 32 * s, b - 5.6 * s), (c + 32 * s, b - 5.6 * s)], fill=(84, 84, 92, 255), width=max(1, int(s * 0.8)))
    im.alpha_composite(down(big, w, h), (int(cx - w / 2), int(top - h + 2)))


def plug_side(im, x0, x1, cy):
    """The expression jack on the pedal's right side, with a short patch plug into the outboard unit (EXP lives there)."""
    s = SS
    w, h = x1 - x0, 44
    big = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    m = h * s / 2
    d.rounded_rectangle([-2 * s, m - 17 * s, 4 * s, m + 17 * s], radius=1.5 * s, fill=(20, 20, 23, 255))               # washer
    d.rectangle([4 * s, m - 12 * s, 8 * s, m + 12 * s], fill=(204, 202, 206, 255))                                     # nut
    d.rectangle([4 * s, m - 12 * s, 8 * s, m - 8 * s], fill=(246, 246, 248, 255))
    d.rectangle([4 * s, m + 7 * s, 8 * s, m + 12 * s], fill=(128, 126, 132, 255))
    d.rounded_rectangle([8 * s, m - 8 * s, w * s + 4 * s, m + 8 * s], radius=2 * s, fill=(30, 28, 36, 255))            # plug barrel
    d.rectangle([8 * s, m - 8 * s, w * s, m - 5.4 * s], fill=(84, 80, 96, 255))
    d.rectangle([8 * s, m + 5 * s, w * s, m + 8 * s], fill=(12, 11, 16, 255))
    d.rectangle([10.5 * s, m - 8 * s, 12 * s, m + 8 * s], fill=(160, 156, 172, 255))
    sh = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([0, m - 4 * s, w * s, m + 16 * s], radius=4 * s, fill=(0, 0, 0, 120))
    im.alpha_composite(down(sh.filter(ImageFilter.GaussianBlur(3 * s)), w, h), (x0, int(cy - h / 2 + 3)))
    im.alpha_composite(down(big, w, h), (x0, int(cy - h / 2)))


# ------------------------------------------------------------------------------------------------------------------
# The print: lettering (drawn PS times larger on one overlay, in screen coordinates)
# ------------------------------------------------------------------------------------------------------------------
def Q(v):
    return v * PS


def crate(d, cx, cy, s, col, bg):
    """The GreasyCratez record crate: a slatted box with two records standing in it. bg = the colour behind it."""
    x0, y0, x1, y1 = cx - s * 0.54, cy - s * 0.02, cx + s * 0.54, cy + s * 0.5
    for rx, ry, rr in ((cx + s * 0.20, cy - s * 0.02, s * 0.30), (cx - s * 0.14, cy - s * 0.14, s * 0.38)):
        d.ellipse([rx - rr - s * 0.05, ry - rr - s * 0.05, rx + rr + s * 0.05, ry + rr + s * 0.05], fill=bg)
        d.ellipse([rx - rr, ry - rr, rx + rr, ry + rr], fill=col)
        d.ellipse([rx - rr * 0.36, ry - rr * 0.36, rx + rr * 0.36, ry + rr * 0.36], fill=bg)
        d.ellipse([rx - rr * 0.10, ry - rr * 0.10, rx + rr * 0.10, ry + rr * 0.10], fill=col)
    d.rectangle([x0 - s * 0.05, y0 - s * 0.06, x1 + s * 0.05, y1], fill=bg)
    d.rounded_rectangle([x0, y0, x1, y1], radius=s * 0.05, fill=col)
    for k in (1, 2):
        yy = y0 + (y1 - y0) * k / 3.0
        d.line([(x0 + s * 0.09, yy), (x1 - s * 0.09, yy)], fill=bg, width=max(1, int(s * 0.07)))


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
    stripes = (((xx + yy) / Q(3.4)) % 1.0) < 0.5                    # the Z is filled with the print's own bands
    stamp(np.asarray(solid, np.float32) / 255.0 * stripes, VIOLET)


def dial_emblem(d, cx, cy, R):
    """Our mark on the outboard unit: a record as a sundial. Grooves, a centre label with the crate, hour ticks round
    the rim, the spindle as the gnomon and the wedge of shadow it casts."""
    soft = rgba(PANEL_SOFT, 120)
    line = rgba(PANEL_SOFT, 200)
    a0, a1 = math.radians(24), math.radians(44)
    d.polygon([(cx, cy)] + [(cx + R * 0.97 * math.cos(a0 + (a1 - a0) * k / 12.0), cy + R * 0.97 * math.sin(a0 + (a1 - a0) * k / 12.0))
                            for k in range(13)], fill=rgba((38, 28, 84), 150))
    k = 0
    rr = R * 0.36
    while rr < R * 0.80:
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=rgba(PANEL_SOFT, 150 if k % 4 == 0 else 62), width=max(1, int(Q(0.8))))
        rr += Q(4.2)
        k += 1
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=line, width=int(Q(1.6)))
    d.ellipse([cx - R * 0.84, cy - R * 0.84, cx + R * 0.84, cy + R * 0.84], outline=soft, width=int(Q(1.0)))
    for h_ in range(24):
        a = 2 * math.pi * h_ / 24.0
        r0 = R * (0.86 if h_ % 2 == 0 else 0.90)
        d.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + R * 0.97 * math.cos(a), cy + R * 0.97 * math.sin(a))], fill=line,
               width=int(Q(1.4 if h_ % 6 == 0 else 1.0)))
    d.ellipse([cx - R * 0.30, cy - R * 0.30, cx + R * 0.30, cy + R * 0.30], fill=rgba(PANEL_SOFT, 235))
    crate(d, cx, cy + R * 0.02, R * 0.30, rgba(VIOLET_DK), rgba(PANEL_SOFT))
    ga = math.radians(-140)                                       # the gnomon leans toward the light
    d.line([(cx, cy), (cx + R * 0.44 * math.cos(ga), cy + R * 0.44 * math.sin(ga))], fill=rgba(WHITE), width=int(Q(2.2)))
    d.ellipse([cx - Q(2.6), cy - Q(2.6), cx + Q(2.6), cy + Q(2.6)], fill=rgba(WHITE))


MODE_TEXT = (("SUB", "Fuzzed delay with a polyphonic sub octave", "TIME delay   SPAN repeats + 2nd sub   FILTER envelope + gate"),
             ("WARP", "Repeats that climb and fall in pitch", "TIME delay   SPAN repeats + interval   FILTER = the mix"),
             ("MULTI", "Four-tap delay, resonant low-pass, comb", "TIME delay   SPAN taps + repeats   FILTER cutoff + comb"))
MODE_Y = (104, 164, 224)
EXP_Y = 322
SLOT_Y = 436


def slot(d, cx, top, pw, fill, outline):
    d.rounded_rectangle([Q(cx - pw / 2.0 - 1.6), Q(top - 1.6), Q(cx + pw / 2.0 + 1.6), Q(top + VAL_H + 1.6)], radius=Q(4.6), fill=rgba(outline))
    d.rounded_rectangle([Q(cx - pw / 2.0), Q(top), Q(cx + pw / 2.0), Q(top + VAL_H)], radius=Q(3.2), fill=rgba(fill))


TW_W, TW_H, TW_TY = 92, 104, 80  # the mode lever's cell: the legend is part of it, so the Q-Link frame encloses legend + toggle


def tog_cell(positions):
    """The mode lever's film strip: the toggle with its printed SUB / WARP / MULTI bracket legend above it, in every frame."""
    base = toggle_strip(TOG, positions)
    big = Image.new("RGBA", (TW_W * PS, TW_H * PS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    ink, wh = rgba(VIOLET), rgba(WHITE)
    ow = int(Q(2.4))
    gf = font(FONT_SEMI, Q(15))
    cx, by = TW_W / 2.0, float(TW_TY)
    lw = int(Q(2.4))
    for col, extra in ((wh, int(Q(1.8))), (ink, 0)):
        wd_ = lw + 2 * extra
        for sgn in (-1, 1):
            bx = cx + sgn * 22
            acx = bx - sgn * 6
            d.line([(Q(bx), Q(by - 35)), (Q(bx), Q(by - 6))], fill=col, width=wd_)
            d.arc([Q(acx - 6), Q(by - 12), Q(acx + 6), Q(by)], 0 if sgn > 0 else 90, 90 if sgn > 0 else 180, fill=col, width=wd_)
            d.line([(Q(acx), Q(by)), (Q(cx + sgn * 12), Q(by))], fill=col, width=wd_)
        d.line([(Q(cx), Q(by - 56)), (Q(cx), Q(by - 19))], fill=col, width=wd_)
    put(d, Q(cx - 22), Q(by - 46), "SUB", gf, ink, track=Q(0.5), stroke=ow, stroke_fill=wh)
    put(d, Q(cx + 22), Q(by - 46), "MULTI", gf, ink, track=Q(0.5), stroke=ow, stroke_fill=wh)
    put(d, Q(cx), Q(by - 67), "WARP", gf, ink, track=Q(0.5), stroke=ow, stroke_fill=wh)
    leg = big.resize((TW_W, TW_H), Image.LANCZOS)
    strip = Image.new("RGBA", (TW_W, TW_H * len(positions)), (0, 0, 0, 0))
    for fi in range(len(positions)):
        fr_ = leg.copy()
        fr_.alpha_composite(frame(base, fi, len(positions)), ((TW_W - TOG) // 2, TW_TY - TOG // 2))
        strip.paste(fr_, (0, fi * TW_H))
    return strip


def draw_print():
    """Everything that is printed, on both boxes, as one transparent overlay in screen coordinates."""
    ov = Image.new("RGBA", (W * PS, HT * PS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    ink, wh = rgba(VIOLET), rgba(WHITE)
    ow = int(Q(2.4))
    # ---- the pedal: header strip (OUT, the power symbol, IN), as on the real box
    x0, x1, y0, y1 = PED_X + PRINT_IN, PED_X + PED_W - PRINT_IN, PED_Y + 15, PED_Y + 41
    d.rounded_rectangle([Q(x0), Q(y0), Q(x1), Q(y1)], radius=Q(3.5), fill=ink)
    hf = font(FONT_BLOCK, Q(17))
    put(d, Q(x0 + 12), Q((y0 + y1) / 2.0), "OUT", hf, wh, track=Q(0.6), anchor="l")
    put(d, Q(x1 - 12), Q((y0 + y1) / 2.0), "IN", hf, wh, track=Q(0.6), anchor="r")
    polarity(d, Q(PED_X + PED_W / 2.0 - 2), Q((y0 + y1) / 2.0), wh)
    # ---- knob names straight on the print, violet capitals with a white outline; values in slim violet slots
    lf = font(FONT_BLOCK, Q(18))
    for cx, cy, txt in ((T_CX, T_CY, "TIME"), (S_CX, S_CY, "SPAN"), (F_CX, F_CY, "FILTER"), (P_CX, P_CY, "PRESET")):
        put(d, Q(cx), Q(cy + LABEL_DY), txt, lf, ink, track=Q(0.5), stroke=ow, stroke_fill=wh)
        slot(d, cx, cy + SLOT_DY, PW, VIOLET, WHITE)
    # ---- the rotary's numbers, 1 .. 6 across a 200 degree sweep
    nf = font(FONT_BLOCK, Q(13.5))
    for k in range(6):
        a = math.radians(-100 + 40 * k)
        put(d, Q(P_CX + 38 * math.sin(a)), Q(P_CY - 50 * math.cos(a)), str(k + 1), nf, ink, stroke=int(Q(2.6)), stroke_fill=wh)
    # ---- Recall legend (the lit switch), in the lighter hand of the real one
    put(d, Q(REC_CX), Q(REC_CY - 46), "Recall", font(FONT_SEMI, Q(19)), ink, track=Q(0.3), stroke=ow, stroke_fill=wh)
    put(d, Q(REC_CX), Q(REC_CY - 30), "LIVE · PRESET", font(FONT_MED, Q(15)), ink, track=Q(0.0), stroke=int(Q(2.0)), stroke_fill=wh)
    # ---- the name block at the bottom
    wordmark(ov, Q(PED_X + PED_W / 2.0 + 2), Q(PED_Y + 506), 41)
    fy1 = PED_Y + PED_H - PRINT_IN
    d.rounded_rectangle([Q(x0), Q(FOOT_Y0), Q(x1), Q(fy1)], radius=Q(3.5), fill=ink)
    mf = font(FONT_BLOCK, Q(17))
    tw = text_width("GREASYCRATEZ", mf, Q(1.6))
    mx = PED_X + PED_W / 2.0 + 14
    put(d, Q(mx), Q(FOOT_Y0 + 15), "GREASYCRATEZ", mf, wh, track=Q(1.6), stroke=int(Q(1.0)), stroke_fill=ink)
    cxc, cyc = Q(mx) - tw / 2.0 - Q(18), Q(FOOT_Y0 + 14)
    crate(d, cxc, cyc, Q(20), wh, ink)
    put(d, Q(PED_X + PED_W / 2.0), Q(FOOT_Y0 + 33), "CRATE-DUG FILTH  •  MADE FOR MPC", font(FONT_SEMI, Q(15)), rgba(GROOVE), track=Q(0.9))

    # ---- the outboard unit: the same print, inverted
    px0, px1 = OUT_X + PRINT_IN, OUT_X + OUT_W - PRINT_IN
    silver, dk = rgba((234, 234, 238)), rgba(VIOLET_DK)
    d.rounded_rectangle([Q(px0), Q(y0), Q(px1), Q(y1)], radius=Q(3.5), fill=silver)
    put(d, Q(px0 + 14), Q((y0 + y1) / 2.0), "OURS", hf, dk, track=Q(0.6), anchor="l")
    put(d, Q(px0 + 76), Q((y0 + y1) / 2.0), "OUTSIDE THE BOX", font(FONT_SEMI, Q(18)), dk, track=Q(2.4), anchor="l")
    gw = text_width("GREASYCRATEZ", hf, Q(1.2))
    put(d, Q(px1 - 14), Q((y0 + y1) / 2.0), "GREASYCRATEZ", hf, dk, track=Q(1.2), anchor="r")
    crate(d, Q(px1 - 14) - gw - Q(16), Q((y0 + y1) / 2.0 - 1), Q(17), dk, silver)
    soft = rgba(PANEL_SOFT)
    txt = rgba(PANEL_TEXT)
    of = font(FONT_BLOCK, Q(19))
    hb = font(FONT_BLOCK, Q(17))
    b18 = font(FONT_SEMI, Q(18))
    b15 = font(FONT_MED, Q(15.5))
    for cy, nm in zip(OB_CY, ("LEVEL", "WIDTH", "EXP")):
        put(d, Q(CX_D), Q(cy - OB_LABEL_DY), nm, of, txt, track=Q(0.8))
        slot(d, CX_D, cy + KNOB // 2 + OB_PILL, OB_PW, (234, 234, 238), VIOLET_DK)
    put(d, Q(CX_D), Q(SYNC_Y + SYNC_H + 19), "TIME FOLLOWS THE MPC", b15, soft, track=Q(0.9))
    d.line([(Q(516), Q(84)), (Q(516), Q(560))], fill=rgba(PANEL_SOFT, 70), width=int(Q(1.2)))
    # mode block
    put(d, Q(RX), Q(87), "MODE", hb, txt, track=Q(1.4), anchor="l")
    put(d, Q(RX) + text_width("MODE", hb, Q(1.4)) + Q(12), Q(87), "the toggle on the box, as three keys", b15, soft, track=Q(0.3), anchor="l")
    for y, (_nm, l1, l2) in zip(MODE_Y, MODE_TEXT):
        put(d, Q(RX + 164), Q(y + 17), l1, b18, txt, track=Q(0.3), anchor="l")
        put(d, Q(RX + 164), Q(y + 38), l2, b15, soft, track=Q(0.2), anchor="l")
    # expression target
    put(d, Q(RX), Q(EXP_Y - 17), "EXPRESSION JACK GOES TO", hb, txt, track=Q(1.4), anchor="l")
    put(d, Q(RX), Q(EXP_Y + 60), "The knob it takes over stays put until this goes back to OFF.", b15, soft, track=Q(0.2), anchor="l")
    # preset slots
    put(d, Q(RX), Q(SLOT_Y - 17), "PRESET SLOTS", hb, txt, track=Q(1.4), anchor="l")
    put(d, Q(RX) + text_width("PRESET SLOTS", hb, Q(1.4)) + Q(12), Q(SLOT_Y - 17), "tap to choose; SAVE writes what plays now", b15, soft,
        track=Q(0.3), anchor="l")
    for k, line in enumerate(("RECALL on the box is the lit switch: green = LIVE, red = PRESET.",
                              "A slot keeps TIME, SPAN, FILTER and the mode. In PRESET it plays",
                              "without moving a knob; a knob you touch takes over from the slot.")):
        put(d, Q(RX), Q(SLOT_Y + 68 + 19 * k), line, b15, soft, track=Q(0.2), anchor="l")
    # our mark: the record as a sundial, and the signature
    dial_emblem(d, Q(1124), Q(432), Q(104))
    put(d, Q(RX), Q(PED_Y + PED_H - 24), "CRATE-DUG FILTH  •  MADE FOR MPC", font(FONT_SEMI, Q(15)), rgba(PANEL_SOFT, 190), track=Q(1.2), anchor="l")
    return ov.resize((W, HT), Image.LANCZOS)


def draw_pedal_tab():
    yy = np.linspace(0.0, 1.0, HT, dtype=np.float32)[:, None, None]
    bg = np.array(BG_TOP, np.float32) * (1 - yy) + np.array(BG_BOT, np.float32) * yy
    bg = np.broadcast_to(bg, (HT, W, 3)).copy()
    im = Image.fromarray(np.dstack([bg, np.full((HT, W, 1), 255.0, np.float32)]).astype(np.uint8), "RGBA")
    for fx in (0.295, 0.705):
        jack_top(im, PED_X + PED_W * fx, PED_Y)
    box(im, OUT_X, PED_Y, panel_face(), seed=23)
    plug_side(im, PED_X + PED_W - 1, OUT_X + 3, PED_Y + int(PED_H * 0.585))
    box(im, PED_X, PED_Y, pedal_face(), seed=11)
    im.alpha_composite(draw_print())
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def knob_widget(p, cx, cy, col, strip="knob_face.png", size=KNOB, pw=PW, pill=SLOT_DY - KNOB // 2, vcol=WHITE, frames=127, cw=None):
    extra = {} if cw is None else {"cw": cw}
    return dict(extra, kind="knob", param=p, cx=cx, cy=cy, size=size, strip=strip, pill=pill, pw=pw, vcol=tuple(int(v) for v in vcol), col=col,
                frames=frames)


def pedal_widgets():
    wg = []
    wg.append(knob_widget("Time", T_CX, T_CY, "A", cw=FACE_CW))
    wg.append(knob_widget("Filter", F_CX, F_CY, "A", cw=FACE_CW))
    wg.append(knob_widget("Span", S_CX, S_CY, "B", cw=FACE_CW))
    wg.append(knob_widget("Preset", P_CX, P_CY, "B", strip="knob_preset.png", frames=6, cw=FACE_CW))
    wg.append(dict(kind="lever", param="Mode", cx=TOG_CX, cy=TOG_CY, size=TOG, w=TW_W, h=TW_H, ty=TW_TY, strip="tog3.png", frames=3, col="C"))
    wg.append(dict(kind="button", param="Recall", cx=REC_CX, cy=REC_CY, size=REC, on="recall_on.png", off="recall_off.png", col="C"))
    wg.append(dict(kind="pill", param="Save", idx=1, n=1, x=SAVE_CX - SAVE_W // 2, y=SAVE_CY - SAVE_H // 2, w=SAVE_W, h=SAVE_H, img="pill_save",
                   text="SAVE", col="C", face=True))
    wg.append(dict(kind="led", param="Engage", cx=LED_CX, cy=LED_CY, size=LED, strip="led_red.png", frames=2, col=""))
    wg.append(dict(kind="stomp", param="Engage", cx=FS_CX, cy=FS_CY, size=FS, col="C"))
    for r, p in enumerate(("Level", "Width", "Exp")):
        wg.append(knob_widget(p, CX_D, OB_CY[r], "D", pw=OB_PW, pill=OB_PILL, vcol=VIOLET_DK))
    wg.append(dict(kind="pill", param="Sync", idx=1, n=1, x=CX_D - SYNC_W // 2, y=SYNC_Y, w=SYNC_W, h=SYNC_H, img="pill_sync", text="SYNC MPC",
                   col="D", tsize=15))
    for k, (nm, _l1, _l2) in enumerate(MODE_TEXT):
        wg.append(dict(kind="pill", param="Mode", idx=k, n=3, x=RX, y=MODE_Y[k], w=150, h=52, img="pill_mode_%d" % k, text=nm, col=""))
    for k, t in enumerate(("OFF", "TIME", "SPAN", "FILTER")):
        wg.append(dict(kind="pill", param="Exp To", idx=k, n=4, x=RX + k * 104, y=EXP_Y, w=98, h=46, img="pill_exp_%d" % k, text=t, col=""))
    for k in range(6):
        wg.append(dict(kind="pill", param="Preset", idx=k, n=6, x=RX + k * 66, y=SLOT_Y, w=60, h=52, img="pill_slot_%d" % k, text=str(k + 1), col=""))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
def build_tui(widgets, cell_defs, cell_sizes):
    defs = list(cell_defs.items())
    bgc = "ff1c1816"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    ch = []
    late = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        if k == "knob":
            name = cell_name(wd)
            cw, chh = cell_sizes[name]
            ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
        elif k == "lever":
            name = "lever_%s" % wd["strip"].split(".")[0]
            late.append(entry(p + " lever", name, obj(("version", 1), ("handleName", "Data")),
                              "%d %d %d %d" % (wd["cx"] - wd["w"] // 2, wd["cy"] - wd["ty"], wd["w"], wd["h"]), "Yes", "Hide", "Always", remap=remap))
        elif k == "pill":
            bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
            late.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                              "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on, off = (("stomp_on.png", "stomp_off.png") if k == "stomp" else (wd["on"], wd["off"]))
            late.append(entry(p + (" stomp" if k == "stomp" else ""), "Button", button_data(on, off, 1, 1),
                              "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always", remap=remap))
        elif k == "led":
            s = wd["size"]
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                            remap=remap))
    ch.extend(late)
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff1c1816", bg_image="bg_pedal.png")),
                ("qlinkBoundsData", pedal_qrects())),
            obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], bchildren, "ff1c1816", bg_image="bg_bent.png")),
                ("qlinkBoundsData", brects))]
    replacements = []
    for n, c in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(c))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        w = wd.get("cw", max(wd["size"], wd["pw"]))
        return wd["cx"] - w // 2, wd["cy"] - wd["size"] // 2, w, wd["size"] + wd["pill"] + VAL_H
    if k == "lever":
        return wd["cx"] - wd["w"] // 2, wd["cy"] - wd["ty"], wd["w"], wd["h"]
    if k in ("stomp", "button", "led"):
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


QTOP = {}                # the outboard column's names are printed above its knobs: the frame takes the first one in


def column_qrect(col, gap=QGAP):
    boxes = [widget_box(wd) for wd in pedal_widgets() if wd.get("col") == col]
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in boxes) - gap - QTOP.get(col, 0)
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in boxes) + gap
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def pedal_qrects():
    return [column_qrect(c) for c in "ABCD"]


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                if p:
                    m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    face = [["Time", "Filter", None, None], ["Span", "Preset", None, None], ["Mode", "Recall", "Save", "Engage"],
            ["Level", "Width", "Exp", "Sync"]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(face))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([["Time", "Span", "Filter", "Mode"], ["Preset", "Recall", "Engage", "Level"], ["Width", "Sync", "Exp", "Exp To"],
                 ["Save", None, None, None]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 64, "Time": 64, "Span": 56, "Filter": 64, "Mode": 0, "Preset": 2, "Recall": 0, "Save": 0, "Engage": 1, "Width": 64,
        "Sync": 0, "Exp To": 0, "Exp": 0}
DEMO_TEXT = {"Level": "+0.0 dB", "Time": "190 ms", "Span": "44 %", "Filter": "50 %", "Preset": "3", "Width": "50 %", "Exp": "0 %"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    return v / 127.0


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 18)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            put(d, wd["cx"], py_ + VAL_H / 2, DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.4)
        elif k == "lever":
            n = wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (n - 1))), n), (wd["cx"] - wd["w"] // 2, wd["cy"] - wd["ty"]))
        elif k == "pill":
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on, off = (("stomp_on.png", "stomp_off.png") if k == "stomp" else (wd["on"], wd["off"]))
            im.alpha_composite(assets[on if norm_of(p) >= 0.5 else off], (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
    for q in (qrects or []):
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_face.png", knob_strip(KNOB, KNOB_R))
    save("knob_preset.png", knob_strip(KNOB, KNOB_R, frames=6, sweep=200.0))
    save("tog3.png", tog_cell([-1, 0, 1]))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_red.png", led_strip(LED, [None, RED_LED]))
    save("recall_off.png", lamp_button(REC, GREEN_LED))
    save("recall_on.png", lamp_button(REC, RED_LED))
    for wd in pedal_widgets():
        if wd["kind"] == "pill":
            if wd.get("face"):
                save(wd["img"] + "_on.png", save_key(wd["w"], wd["h"], True))
                save(wd["img"] + "_off.png", save_key(wd["w"], wd["h"], False))
            else:
                save(wd["img"] + "_on.png", pill_button(wd["text"], True, wd["w"], wd["h"], wd.get("tsize", 17)))
                save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], wd.get("tsize", 17)))

    # The value slots are printed into the background (an Image widget under the value label was not drawn on the MPC)
    bg_pedal = draw_pedal_tab()
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs, cell_sizes = {}, {}
    for wd in pedal_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = knob_cell_def(wd)
                cell_sizes[name] = knob_cell_size(wd)
        if wd["kind"] == "lever":
            cell_defs["lever_%s" % wd["strip"].split(".")[0]] = lever_def(wd["strip"], wd["w"], wd["h"], wd["frames"])
    tui = build_tui(pedal_widgets(), cell_defs, cell_sizes)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, pedal_widgets(), assets, pedal_qrects()).convert("RGB").save(os.path.join(a.preview, "Shadowz - PEDAL.png"))
        render_preview(bg_pedal, pedal_widgets(), assets, None).convert("RGB").save(os.path.join(a.preview, "Shadowz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Shadowz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
