#!/usr/bin/env python3
"""Shadowz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG), plus screen previews.

The PEDAL page is a path-traced 3D pedal lying on a butcher-block desk with the control deck beside it (0.2.0,
docs/DESIGN.md "3D face"). tools/render_pedal.py bakes the plate, the desk, the changing parts and anchors.json into
tools/chassis/ (checked in, so this script never needs Blender); tools/face_paint.py paints the print on the box.
Here: the plate, the live parts on it (pointer strips for the four knobs, the rendered toggle / Recall / SAVE patches,
the LED, a clear button over the footswitch) and the deck, which carries the four Q-Link columns, every value and the
touch keys for the mode, the expression target and the six slots. No brand, logo, product name or artwork of the real
pedal anywhere; the maker's place carries the Greasy.wtf mark (tools/gc_mark.py).

Two tabs (function keys):
  PEDAL   deck columns A (TIME, FILTER), B (SPAN, PRESET), C (MODE, RECALL, SAVE, ENGAGE), D (LEVEL, WIDTH, EXP, SYNC).
          Each column is one Q-Link column, read top to bottom. The pedal's own controls are touch duplicates.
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
sys.path.insert(0, HERE)
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402



def _finger_sized_segments():
    """BENT's switch keys are drawn 40 px tall; give each a 48 px touch area (a clear margin above and below), so the
    page looks exactly as before and passes the SDK's touch-size check. tools/bent_board.py (shared) is not edited."""
    layout, key = bent_board.control_layout, bent_board.seg_button

    def control_layout(ctl, row, col):
        out = layout(ctl, row, col)
        for wd in out:
            if wd["kind"] == "bseg":
                wd["y"], wd["h"] = wd["y"] - 4, 48
        return out

    def seg_button(text, on, w, h, panel):
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        im.paste(key(text, on, w, h - 8, panel).convert("RGBA"), (0, 4))
        return im

    bent_board.control_layout, bent_board.seg_button = control_layout, seg_button


_finger_sized_segments()
CHASSIS = os.path.join(HERE, "chassis")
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
# Palette (one violet ink on satin silver) and geometry
# ------------------------------------------------------------------------------------------------------------------
VIOLET = (93, 75, 158)
VIOLET_DK = (62, 48, 124)
WHITE = (252, 252, 254)
SILVER = (232, 232, 236)
RED_LED = (236, 30, 38)
GREEN_LED = (64, 220, 104)
PANEL_TOP, PANEL_BOT = (80, 62, 148), (56, 42, 114)    # the deck: the print inverted
CARD = (255, 255, 255, 16)
PANEL_TEXT = (246, 244, 253)
PANEL_SOFT = (208, 200, 240)
SHADOW = (30, 22, 62)
W, HT = 1280, 628
SS = 4                          # supersampling of every piece of hardware
PS = 3                          # supersampling of the print

with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)


def _plate(name):
    im = Image.open(os.path.join(CHASSIS, name)).convert("RGBA")
    if im.size != (W, HT):
        raise ValueError("tools/chassis/%s must be %dx%d" % (name, W, HT))
    return im


def _pedal_right():
    a = np.asarray(_plate("pedal.png"))[..., 3]
    return int(np.nonzero((a > 200).any(axis=0))[0].max()) + 1


MARGIN = 26                                  # wood showing round the deck
GAP = 22                                     # wood between the pedal (its side jack) and the deck
PX = _pedal_right() + GAP
PY = MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN

KNOB, KNOB_R = 78, 31           # the deck's knob: film-strip cell and the radius of its black ring
FACE = 92                       # the pedal knobs' pointer strips
LED = 40
QGAP = 5
VAL_H = 26
NAME_H = 18                     # the printed name between a deck knob and its value
CW, CP = 100, 114               # deck column: cell width and pitch
COL_X = [PX + 12 + CP * i for i in range(4)]
ROW_Y = [PY + 56 + 127 * i for i in range(4)]
CELL_H = KNOB + NAME_H + VAL_H
KEY_Y, KEY_H = 26, 70           # a deck switch inside its row
RX = COL_X[3] + CW + 20         # left edge of the deck's touch blocks
RW = PX + PW - 14 - RX
MODE_Y, EXP_Y, SLOT_Y = PY + 74, PY + 308, PY + 418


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


def rr_sdf(w, h, rad, grow=0.0):
    """Signed distance (positive inside) of a w x h rounded rectangle on a w x h pixel grid."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    qx = np.abs(xx + 0.5 - w / 2.0) - (w / 2.0 + grow - rad)
    qy = np.abs(yy + 0.5 - h / 2.0) - (h / 2.0 + grow - rad)
    return rad - (np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) + np.minimum(np.maximum(qx, qy), 0.0))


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
                entry("value", "Label", label("Value", argb(wd["vcol"]), 22.0),
                      "%d %d %d %d" % ((w - wd["pw"]) // 2, size + wd["pill"] - 1, wd["pw"], VAL_H), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def lever_def(strip, w, h, frames):
    children = [focus_child(w, h),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (w, h),
                      "No", "Show", "Always")]
    return component_definition(acts("menu overlay"), children, "00000000")


def cell_name(wd):
    return "knob_%s_%d_%d_%d_%s" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"], argb(wd["vcol"])[2:])


def sparkle(arr, seed, amount=1.0):
    """The satin metallic finish: fine grain and a few bright flakes, on the silver and on the ink alike."""
    rng = np.random.default_rng(seed)
    h, w = arr.shape[:2]
    n = rng.normal(0.0, 3.2 * amount, (h, w)).astype(np.float32)
    n += (rng.random((h, w)) < 0.025) * 9.0 * amount
    return np.clip(arr + n[..., None], 0, 255)


# ------------------------------------------------------------------------------------------------------------------
# The live parts on the plate
# ------------------------------------------------------------------------------------------------------------------
def face_origin(name):
    c = ANCH["knobs"][name]["c"]
    return int(round(c[0])) - FACE // 2, int(round(c[1])) - FACE // 2


def pointer_strip(name, frames=127):
    """What turns on a rendered knob: the black pointer nose standing out of the knurled ring (with its thickness, its
    white notch and its shadow on the face) and a dark line cut into the spun cap. All in the plate's own perspective,
    from the projected anchors."""
    a_ = ANCH["knobs"][name]
    off = np.array(face_origin(name), np.float64)

    def frame_of(c, x, y):
        c = np.array(a_[c])
        return c - off, np.array(a_[x]) - c, np.array(a_[y]) - c

    cap, skirt, face = frame_of("c", "ex", "ey"), frame_of("s", "sx", "sy"), frame_of("f", "fx", "fy")
    big = FACE * SS

    def pt(fr, x, y, dx=0.0, dy=0.0):
        c, ex, ey = fr
        v = c + ex * x + ey * y
        return (float(v[0] + dx) * SS, float(v[1] + dy) * SS)

    # the knob's own outline (top ring and foot), where the nose's shadow cannot fall
    ring_pts = sorted(pt(fr, math.cos(t), math.sin(t)) for fr in (skirt, face) for t in np.linspace(0, 2 * math.pi, 72))

    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])

    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and cross(out[-2], out[-1], p) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]

    keep = Image.new("L", (big, big), 255)
    ImageDraw.Draw(keep).polygon(half(ring_pts) + half(ring_pts[::-1]), fill=0)
    keep = np.asarray(keep, np.float32) / 255.0
    drop = face[0] - skirt[0]                       # screen offset from the ring's top down to the face
    sweep = G.SWEEP[name]
    strip = Image.new("RGBA", (FACE, FACE * frames), (0, 0, 0, 0))
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        sa, ca = math.sin(ang), math.cos(ang)

        def q(u, w):
            return u * sa + w * ca, u * ca - w * sa

        us = np.linspace(0.90, 1.21, 16)
        s = np.clip((us - 0.90) / 0.31, 0.0, 1.0)
        hw = (0.16 * (1.0 - s) ** 1.2 + 0.075) * np.sqrt(np.clip(1.0 - s ** 8, 0.0, 1.0))
        outline = [q(u, w) for u, w in zip(us, hw)] + [q(u, -w) for u, w in zip(us[::-1], hw[::-1])]
        sh = Image.new("L", (big, big), 0)
        ImageDraw.Draw(sh).polygon([pt(face, x, y, 2.0, 2.6) for x, y in outline], fill=150)
        sh = sh.filter(ImageFilter.GaussianBlur(1.6 * SS))
        im = Image.new("RGBA", (big, big), (20, 14, 40, 0))
        im.putalpha(Image.fromarray((np.asarray(sh, np.float32) * keep).astype(np.uint8), "L"))
        d = ImageDraw.Draw(im)
        for k in range(7, 0, -1):                   # the nose's thickness, from its foot up
            t = 0.55 * k / 7.0
            shade = 46 - 4 * k
            d.polygon([pt(skirt, x, y, drop[0] * t, drop[1] * t) for x, y in outline], fill=(shade, shade, shade + 6, 255))
        top = [pt(skirt, x, y) for x, y in outline]
        d.polygon(top, fill=(24, 23, 29, 255))
        d.line(top + [top[0]], fill=(150, 148, 164, 255), width=int(0.9 * SS), joint="curve")
        d.line([pt(skirt, *q(1.02, 0)), pt(skirt, *q(1.13, 0))], fill=(252, 252, 252, 255), width=int(2.6 * SS))
        line = [q(0.28, 0), q(0.71, 0)]
        d.line([pt(cap, x, y, 0.9, 1.0) for x, y in line], fill=(255, 255, 255, 120), width=int(2.6 * SS))
        pts = [pt(cap, x, y) for x, y in line]
        d.line(pts, fill=(34, 30, 48, 255), width=int(2.8 * SS))
        for p in pts:
            r = 1.4 * SS
            d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=(34, 30, 48, 255))
        strip.paste(down(im, FACE, FACE), (0, fi * FACE))
    return strip


def patch(name, state, feather=5):
    """One rendered state of a changing part, feathered into the plate at its edges."""
    im = Image.open(os.path.join(CHASSIS, "%s_%d.png" % (name, state))).convert("RGBA")
    _x, _y, pw, ph = ANCH["patch"][name]
    if im.size != (pw, ph):
        raise ValueError("tools/chassis/%s_%d.png must be %dx%d" % (name, state, pw, ph))
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    edge = np.clip((np.minimum(np.minimum(xx, pw - 1 - xx), np.minimum(yy, ph - 1 - yy)) + 0.5) / feather, 0.0, 1.0)
    a = np.asarray(im, np.float32).copy()
    a[..., 3] *= edge
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def toggle_frames():
    _x, _y, pw, ph = ANCH["patch"]["tog"]
    strip = Image.new("RGBA", (pw, ph * 3), (0, 0, 0, 0))
    for i in range(3):
        strip.paste(patch("tog", i), (0, i * ph))
    return strip


def fs_size():
    fs = ANCH["footswitch"]
    return int(round(fs["right"][0] - fs["left"][0])) + 8


# ------------------------------------------------------------------------------------------------------------------
# The deck's keys
# ------------------------------------------------------------------------------------------------------------------
def deck_key(w, h, title, sub, on, lamp=None, tsize=17):
    """A deck switch: a violet key with a silver rim; on, a solid silver key with violet print. lamp = its colour."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    rad = 11 * SS
    box_ = [3 * SS, 2 * SS, w * SS - 3 * SS, h * SS - 6 * SS]
    d.rounded_rectangle([box_[0] + SS, box_[1] + 4 * SS, box_[2] + SS, box_[3] + 4 * SS], radius=rad, fill=(16, 10, 40, 150))
    if on:
        d.rounded_rectangle(box_, radius=rad, fill=(226, 226, 232, 255))
        d.rounded_rectangle([box_[0] + 2 * SS, box_[1] + 2 * SS, box_[2] - 2 * SS, box_[1] + (box_[3] - box_[1]) * 0.5], radius=rad - 2 * SS,
                            fill=(248, 248, 252, 255))
        d.rounded_rectangle(box_, radius=rad, outline=(255, 255, 255, 255), width=int(1.6 * SS))
        ink, soft = rgba(VIOLET_DK), rgba(VIOLET)
    else:
        d.rounded_rectangle(box_, radius=rad, fill=(48, 36, 102, 255), outline=rgba(PANEL_SOFT, 235), width=int(1.6 * SS))
        ink, soft = rgba(PANEL_TEXT), rgba(PANEL_SOFT)
    cx = w * SS / 2
    y = h * SS / 2 - (11 if sub else 2) * SS
    if lamp is not None:
        dim = (92, 40, 66)
        col = lamp if (on or lamp == GREEN_LED) else dim
        ly, r = 14 * SS, 5 * SS
        if col != dim:
            glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([cx - 2 * r, ly - 2 * r, cx + 2 * r, ly + 2 * r], fill=rgba(col, 150))
            big.alpha_composite(glow.filter(ImageFilter.GaussianBlur(3 * SS)))
            d = ImageDraw.Draw(big)
        d.ellipse([cx - r - SS, ly - r - SS, cx + r + SS, ly + r + SS], fill=(24, 18, 44, 255))
        d.ellipse([cx - r, ly - r, cx + r, ly + r], fill=rgba(col))
        d.ellipse([cx - r * 0.55, ly - r * 0.65, cx, ly - r * 0.15], fill=(255, 255, 255, 170))
        y = 31 * SS
    put(d, cx, y, title, font(FONT_BLOCK, tsize * SS), ink, track=0.7 * SS)
    if sub:
        put(d, cx, y + 17 * SS, sub, font(FONT_SEMI, 15 * SS), soft, track=0.5 * SS)
    return down(big, w, h)


DECK_KEYS = {"Recall": ("key_recall", ("RECALL", "LIVE", GREEN_LED), ("RECALL", "PRESET", RED_LED)),
             "Save": ("key_save", ("SAVE", "TO SLOT", None), ("SAVE", "TO SLOT", None)),
             "Engage": ("key_engage", ("ENGAGE", "OFF", RED_LED), ("ENGAGE", "ON", RED_LED)),
             "Sync": ("key_sync", ("SYNC", "MPC OFF", None), ("SYNC", "MPC ON", None))}


# ------------------------------------------------------------------------------------------------------------------
# The page: desk, deck, deck print, then the pedal plate
# ------------------------------------------------------------------------------------------------------------------
def deck_panel():
    """The deck's sheet: the violet ink as paint, the footswitch's rings carrying on across it, a lip in shade."""
    w, h = PW, PH
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (yy / h)[..., None]
    base = np.array(PANEL_TOP, np.float32) * (1 - t) + np.array(PANEL_BOT, np.float32) * t
    fsx, fsy = ANCH["footswitch"]["c"]
    r = np.hypot(xx + PX - fsx, yy + PY - fsy)
    f = r / 22.0
    frac = f - np.floor(f)
    band = np.clip((0.25 - np.abs(frac - 0.5)) * 22.0 + 0.5, 0, 1)
    groove = np.clip(0.8 - np.abs(frac - 0.5) * 22.0, 0, 1) * (np.floor(f) % 4 == 0)
    fade = 0.35 + 0.65 * sstep(w * 1.0, 0.0, xx)
    arr = base + (band * 7.0 * fade)[..., None] + (groove * 16.0 * fade)[..., None]
    arr = sparkle(arr, 23)
    a = aa(rr_sdf(w, h, 16.0))
    im = Image.fromarray(np.dstack([np.clip(arr, 0, 255), a * 255]).astype(np.uint8), "RGBA")
    m = im.getchannel("A")
    side = np.clip(np.maximum((xx - (w - 60)) / 60.0, (yy - (h - 60)) / 60.0), 0.0, 1.0)

    def edge(col, width, weight):
        lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(lay).rounded_rectangle([0, 0, w - 1, h - 1], radius=16, outline=col, width=width)
        la = np.asarray(lay, np.float32).copy()
        la[..., 3] *= weight
        im.alpha_composite(Image.fromarray(la.astype(np.uint8), "RGBA"))

    edge((255, 255, 255, 88), 2, 1.0 - side)
    edge((20, 12, 46, 255), 3, side * 0.75)
    im.putalpha(m)
    return im


def lay_panel(im, pan, x, y):
    """Lay the deck on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def Q(v):
    return v * PS


def slot(d, cx, top, pw, fill, outline):
    d.rounded_rectangle([Q(cx - pw / 2.0 - 1.6), Q(top - 0.6), Q(cx + pw / 2.0 + 1.6), Q(top + VAL_H + 0.6)], radius=Q(7), fill=rgba(outline))
    d.rounded_rectangle([Q(cx - pw / 2.0), Q(top + 1.0), Q(cx + pw / 2.0), Q(top + VAL_H - 1.0)], radius=Q(5.6), fill=rgba(fill))


def dial_emblem(d, cx, cy, R):
    """Our emblem on the deck: a record as a sundial. Grooves, hour ticks, the spindle as the gnomon and the wedge of
    shadow it casts."""
    soft = rgba(PANEL_SOFT, 120)
    line = rgba(PANEL_SOFT, 200)
    a0, a1 = math.radians(24), math.radians(44)
    d.polygon([(cx, cy)] + [(cx + R * 0.97 * math.cos(a0 + (a1 - a0) * k / 12.0), cy + R * 0.97 * math.sin(a0 + (a1 - a0) * k / 12.0))
                            for k in range(13)], fill=rgba((38, 28, 84), 170))
    k = 0
    rr_ = R * 0.36
    while rr_ < R * 0.80:
        d.ellipse([cx - rr_, cy - rr_, cx + rr_, cy + rr_], outline=rgba(PANEL_SOFT, 150 if k % 4 == 0 else 62), width=max(1, int(Q(0.8))))
        rr_ += Q(4.2)
        k += 1
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=line, width=int(Q(1.6)))
    d.ellipse([cx - R * 0.84, cy - R * 0.84, cx + R * 0.84, cy + R * 0.84], outline=soft, width=int(Q(1.0)))
    for h_ in range(24):
        a = 2 * math.pi * h_ / 24.0
        r0 = R * (0.86 if h_ % 2 == 0 else 0.90)
        d.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + R * 0.97 * math.cos(a), cy + R * 0.97 * math.sin(a))], fill=line,
               width=int(Q(1.4 if h_ % 6 == 0 else 1.0)))
    d.ellipse([cx - R * 0.30, cy - R * 0.30, cx + R * 0.30, cy + R * 0.30], fill=rgba(PANEL_SOFT, 235))
    ga = math.radians(-140)                                       # the gnomon leans toward the light
    d.line([(cx, cy), (cx + R * 0.46 * math.cos(ga), cy + R * 0.46 * math.sin(ga))], fill=rgba(WHITE), width=int(Q(2.6)))
    d.ellipse([cx - Q(4.0), cy - Q(4.0), cx + Q(4.0), cy + Q(4.0)], fill=rgba(VIOLET_DK))


MODE_TEXT = (("SUB", "Fuzzed delay with a polyphonic sub octave", "SPAN repeats + 2nd sub   FILTER envelope + gate"),
             ("WARP", "Repeats that climb and fall in pitch", "SPAN repeats + interval   FILTER wet level"),
             ("MULTI", "Four-tap delay, resonant low-pass, comb", "SPAN taps + repeats   FILTER cutoff + comb"))


def deck_print():
    """Everything printed on the deck, as one transparent overlay in screen coordinates."""
    ov = Image.new("RGBA", (W * PS, HT * PS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    soft, txt, dk = rgba(PANEL_SOFT), rgba(PANEL_TEXT), rgba(VIOLET_DK)
    # one card per Q-Link column (A and B are two controls high; C and D four). RGBA draws do not blend, so the cards go
    # down first, on the empty overlay.
    for i, x in enumerate(COL_X):
        bottom = ROW_Y[1] + CELL_H + 6 if i < 2 else PY + PH - 6
        d.rounded_rectangle([Q(x - 6), Q(PY + 50), Q(x + CW + 6), Q(bottom)], radius=Q(12), fill=CARD)
    # header: a silver band with the Greasy.wtf mark where a maker's name would sit
    hx0, hx1, hy0, hy1 = PX + 10, PX + PW - 10, PY + 8, PY + 43
    d.rounded_rectangle([Q(hx0), Q(hy0), Q(hx1), Q(hy1)], radius=Q(5), fill=rgba(SILVER))
    hf = font(FONT_BLOCK, Q(18))
    put(d, Q(hx0 + 16), Q((hy0 + hy1) / 2.0), "OURS", hf, dk, track=Q(0.6), anchor="l")
    put(d, Q(hx0 + 92), Q((hy0 + hy1) / 2.0), "OUTSIDE THE BOX", font(FONT_SEMI, Q(19)), dk, track=Q(2.4), anchor="l")
    m = gc_mark.mask(Q(86))
    ov.paste(Image.new("RGBA", m.size, dk), (int(Q(hx1 - 14) - m.width), int(Q((hy0 + hy1) / 2.0) - m.height / 2)), m)
    # deck names between knob and value, and the value windows
    nf = font(FONT_BLOCK, Q(15))
    for wd in pedal_widgets():
        if wd["kind"] != "knob":
            continue
        put(d, Q(wd["cx"]), Q(wd["cy"] + KNOB // 2 + NAME_H / 2.0 - 1), wd["param"].upper(), nf, txt, track=Q(0.8))
        slot(d, wd["cx"], wd["cy"] + KNOB // 2 + NAME_H - 1, wd["pw"], SILVER, VIOLET_DK)
    # the touch blocks
    hb = font(FONT_BLOCK, Q(17))
    b18 = font(FONT_SEMI, Q(17.5))
    b15 = font(FONT_MED, Q(15.5))
    put(d, Q(RX), Q(MODE_Y - 14), "MODE", hb, txt, track=Q(1.4), anchor="l")
    put(d, Q(RX) + text_width("MODE", hb, Q(1.4)) + Q(12), Q(MODE_Y - 14), "the toggle on the box, as three keys", b15, soft,
        track=Q(0.3), anchor="l")
    y = MODE_Y + 70
    for name, l1, l2 in MODE_TEXT:
        put(d, Q(RX), Q(y), name, font(FONT_BLOCK, Q(13)), txt, track=Q(0.6), anchor="l")
        put(d, Q(RX + 58), Q(y), l1, b18, txt, track=Q(0.2), anchor="l")
        put(d, Q(RX + 58), Q(y + 18), l2, b15, soft, track=Q(0.1), anchor="l")
        y += 41
    put(d, Q(RX), Q(EXP_Y - 15), "EXPRESSION JACK GOES TO", hb, txt, track=Q(1.4), anchor="l")
    put(d, Q(RX), Q(EXP_Y + 63), "The knob it takes over holds until this is OFF.", b15, soft, track=Q(0.2), anchor="l")
    put(d, Q(RX), Q(SLOT_Y - 15), "PRESET SLOTS", hb, txt, track=Q(1.4), anchor="l")
    put(d, Q(RX) + text_width("PRESET SLOTS", hb, Q(1.4)) + Q(12), Q(SLOT_Y - 15), "SAVE writes what plays now", b15, soft,
        track=Q(0.3), anchor="l")
    for k, line in enumerate(("RECALL: green = LIVE, red = PRESET.",
                              "A slot keeps TIME, SPAN, FILTER and the mode. In PRESET it",
                              "plays without moving a knob; a knob you touch takes over.")):
        put(d, Q(RX), Q(SLOT_Y + 72 + 18 * k), line, b15, soft, track=Q(0.2), anchor="l")
    # our emblem and signature line under columns A and B
    ex = (COL_X[0] + COL_X[1] + CW) / 2.0
    dial_emblem(d, Q(ex), Q(ROW_Y[2] + 108), Q(96))
    put(d, Q(ex), Q(PY + PH - 22), "CRATE-DUG FILTH  \u2022  MADE FOR MPC", font(FONT_SEMI, Q(14)), rgba(PANEL_SOFT, 200), track=Q(0.2))
    return ov.resize((W, HT), Image.LANCZOS)


def pedal_plate():
    """The rendered pedal with its shadow, the shadow faded out over the deck's first few pixels: a live knob cannot
    be shadowed by a baked shadow (handbook desk-and-margins.md)."""
    a = np.asarray(_plate("pedal.png"), np.float32).copy()
    right = PX - GAP
    a[..., 3] *= 1.0 - sstep(right + 6.0, PX + 34.0, np.arange(W, dtype=np.float32))[None, :]
    return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), "RGBA")


def draw_pedal_tab():
    im = _plate("desk.png")
    lay_panel(im, deck_panel(), PX, PY)
    im.alpha_composite(deck_print())
    im.alpha_composite(pedal_plate())                # last: its shadow falls across the deck's near edge
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def knob_widget(p, col, row, strip="knob_face.png", frames=127):
    return dict(kind="knob", param=p, cx=COL_X["ABCD".index(col)] + CW // 2, cy=ROW_Y[row] + KNOB // 2, size=KNOB, strip=strip,
                pill=NAME_H, pw=88, vcol=VIOLET_DK, col=col, frames=frames, cw=CW)


def pedal_widgets():
    wg = []
    # on the pedal: touch duplicates of the deck's controls, over the 3D hardware
    x, y, pw, ph = ANCH["patch"]["tog"]
    wg.append(dict(kind="lever", param="Mode", x=x, y=y, w=pw, h=ph, strip="tog3.png", frames=3, col=""))
    for p in ("Time", "Filter", "Span", "Preset"):
        ox, oy = face_origin(p)
        wg.append(dict(kind="face", param=p, x=ox, y=oy, w=FACE, h=FACE, strip="face_%s.png" % p.lower(),
                       frames=6 if p == "Preset" else 127, col=""))
    for p, patch_name, img in (("Recall", "recall", "recall"), ("Save", "save", "pill_save")):
        x, y, pw, ph = ANCH["patch"][patch_name]
        y, ph = y - (max(ph, 48) - ph) // 2, max(ph, 48)          # at least a finger tall (the image is padded to match)
        wg.append(dict(kind="button", param=p, x=x, y=y, w=pw, h=ph, on=img + "_on.png", off=img + "_off.png", col=""))
    lx, ly = ANCH["led"]["c"]
    wg.append(dict(kind="led", param="Engage", x=int(round(lx)) - LED // 2, y=int(round(ly)) - LED // 2, w=LED, h=LED,
                   strip="led_red.png", frames=2, col=""))
    s = fs_size()
    fx, fy = ANCH["footswitch"]["c"]
    wg.append(dict(kind="button", param="Engage", x=int(round(fx)) - s // 2, y=int(round(fy)) - s // 2, w=s, h=s, on="stomp_on.png",
                   off="stomp_off.png", col="", tag=" stomp"))
    # the deck: four Q-Link columns
    wg.append(knob_widget("Time", "A", 0))
    wg.append(knob_widget("Filter", "A", 1))
    wg.append(knob_widget("Span", "B", 0))
    wg.append(knob_widget("Preset", "B", 1, strip="knob_preset.png", frames=6))
    wg.append(knob_widget("Mode", "C", 0, strip="knob_mode.png", frames=3))
    for r, p in enumerate(("Level", "Width", "Exp")):
        wg.append(knob_widget(p, "D", r))
    for p, col, row in (("Recall", "C", 1), ("Save", "C", 2), ("Engage", "C", 3), ("Sync", "D", 3)):
        img = DECK_KEYS[p][0]
        wg.append(dict(kind="button", param=p, x=COL_X["ABCD".index(col)], y=ROW_Y[row] + KEY_Y, w=CW, h=KEY_H, on=img + "_on.png",
                       off=img + "_off.png", col=col, tag=" key"))
    # the touch blocks
    mw = (RW - 16) // 3
    for k, (nm, _l1, _l2) in enumerate(MODE_TEXT):
        wg.append(dict(kind="pill", param="Mode", idx=k, n=3, x=RX + k * (mw + 8), y=MODE_Y, w=mw, h=52, img="pill_mode_%d" % k, text=nm, col=""))
    ew = (RW - 24) // 4
    for k, t in enumerate(("OFF", "TIME", "SPAN", "FILTER")):
        wg.append(dict(kind="pill", param="Exp To", idx=k, n=4, x=RX + k * (ew + 8), y=EXP_Y, w=ew, h=48, img="pill_exp_%d" % k, text=t, col=""))
    sw = (RW - 35) // 6
    for k in range(6):
        wg.append(dict(kind="pill", param="Preset", idx=k, n=6, x=RX + k * (sw + 7), y=SLOT_Y, w=sw, h=54, img="pill_slot_%d" % k,
                       text=str(k + 1), col=""))
    return wg


def face_def(wd):
    children = [focus_child(wd["w"], wd["h"]),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "0 0 %d %d" % (wd["w"], wd["h"]), "No", "Show",
                      "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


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
        elif k in ("lever", "face"):
            name = "%s_%s" % (k, wd["strip"].split(".")[0])
            # the toggle's patch is opaque, so it goes first: the knobs' pointers draw over it
            (ch if k == "lever" else late).append(entry(p + " " + k, name, obj(("version", 1), ("handleName", "Data")),
                                                        "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "Yes", "Hide", "Always",
                                                        remap=remap))
        elif k == "pill":
            bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
            late.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                              "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "button":
            ch.append(entry(p + wd.get("tag", ""), "Button", button_data(wd["on"], wd["off"], 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "led":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always",
                            remap=remap))
    ch.extend(late)
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff5e4330", bg_image="bg_pedal.png")),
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
    if wd["kind"] == "knob":
        return wd["cx"] - wd["cw"] // 2, wd["cy"] - wd["size"] // 2, wd["cw"], wd["size"] + wd["pill"] + VAL_H
    return wd["x"], wd["y"], wd["w"], wd["h"]


def column_qrect(col, gap=QGAP):
    boxes = [widget_box(wd) for wd in pedal_widgets() if wd.get("col") == col]
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in boxes) - gap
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
    vf = font(FONT_SEMI, 22)
    order = ([w for w in widgets if w["kind"] in ("lever", "led", "button", "knob")] +
             [w for w in widgets if w["kind"] in ("face", "pill")])
    for wd in order:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            text = DEMO_TEXT.get(p) or (CHOICES[p][DEMO.get(p, 0)] if p in CHOICES else str(DEMO.get(p, "")))
            put(d, wd["cx"], py_ + VAL_H / 2 - 1, text, vf, rgba(wd["vcol"]), track=0.3)
        elif k in ("lever", "face", "led"):
            n = wd["frames"]
            fi = int(DEMO.get(p, 0)) if k == "led" else int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["x"], wd["y"]))
        elif k == "pill":
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "button":
            im.alpha_composite(assets[wd["on"] if norm_of(p) >= 0.5 else wd["off"]], (wd["x"], wd["y"]))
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
    save("knob_mode.png", knob_strip(KNOB, KNOB_R, frames=3, sweep=90.0))
    for name in ("Time", "Filter", "Span"):
        save("face_%s.png" % name.lower(), pointer_strip(name))
    save("face_preset.png", pointer_strip("Preset", frames=6))
    save("tog3.png", toggle_frames())
    save("recall_off.png", patch("recall", 0))
    save("recall_on.png", patch("recall", 1))
    for state, i in (("off", 0), ("on", 1)):
        key = patch("save", i)
        pad = Image.new("RGBA", (key.width, max(key.height, 48)), (0, 0, 0, 0))
        pad.paste(key, (0, (pad.height - key.height) // 2))
        save("pill_save_%s.png" % state, pad)
    clear = Image.new("RGBA", (fs_size(), fs_size()), (0, 0, 0, 0))
    save("stomp_off.png", clear)
    save("stomp_on.png", clear)
    save("led_red.png", led_strip(LED, [None, RED_LED]))
    for img, off, on in DECK_KEYS.values():
        for state, (title, sub, lamp) in (("off", off), ("on", on)):
            save("%s_%s.png" % (img, state), deck_key(CW, KEY_H, title, sub, state == "on", lamp))
    for wd in pedal_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", pill_button(wd["text"], True, wd["w"], wd["h"], 17))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], 17))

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
        elif wd["kind"] == "face":
            cell_defs["face_%s" % wd["strip"].split(".")[0]] = face_def(wd)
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
