"""bent_spec.py - Shadowz's BENT page: the delay board after a circuit bender got to it (drawn by tools/bent_board.py,
the family's shared board; this file only says what is on Shadowz's board).

The board: a DSP (U3) with its crystal (Y1) and a pair of clock RC caps (C4, C5), the delay SRAM (U1), a divide-by-two
sub-octave chip (U2), the resonant loop filter's trimpot (RV1) and film cap (C7), the envelope follower (U5) with its
gate pot, an input-gain trimpot (VGG), the shifter clock (U7) with its jumper block (JP1), and the output amp (U4). The bends:
  UMBRA      a lead from the input to a second divider on U2        -> a -2 octave voice in every mode
  PENUMBRA   brass body contacts on the clock RC caps               -> a finger on the clock: the delay time drifts
  DUSK       a cap bodged across the loop filter's trimpot          -> darker and darker repeats
  FLARE      a trimpot on the input stage's gain                    -> run hot: a clipped copy joins the delay
  GNOMON     a bodge across the feedback pot                        -> more repeats than the knob allows
  ZENITH     a jumper on the shifter's clock                        -> an octave-up voice joins the input
  HOURS      three jumpers on the clock block                       -> Stock / Stepped (a 12-step dial) / Crawl (a slow drift)
  BEND       the toggle that switches all of it in (down = the stock pedal)
Brick solder mask (a dark red-brown), a sundial in the copper, REV GC-47.

Q-Links in COLUMNS (the house direction): left column (bank 1) Umbra, Penumbra, Dusk, Flare; right column (bank 2)
Gnomon, Zenith, Hours, BEND. The two-column layout is registered here at import (the Lost Hertz way), so bent_board.py
stays identical to MoodRing's master. The brick mask and the sundial are registered here too.
"""

import math

import bent_board as bb

# ---- Shadowz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("brick", dict(sub=(54, 16, 12), pour=(128, 52, 40), hi=(150, 64, 48), hi2=(190, 98, 72),
                                  hatch=(180, 90, 66), panel=(34, 10, 8), line=(250, 238, 230),
                                  dim=(232, 206, 194), edge=(44, 12, 10), bevel=(168, 80, 60)))

_mascot_mask = bb.mascot_mask


def _sundial_mask(kind, x, y, s=1.0):
    """A sundial: a round plate on a plinth, hour ticks round the rim, a tall triangular gnomon casting a long shadow."""
    if kind != "sundial":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    cx, cy, rx, ry = 100, 150, 96, 40                       # the plate seen from a slant: an ellipse
    for k in range(64):                                     # the plate
        a0 = 2 * math.pi * k / 64
        a1 = 2 * math.pi * (k + 1) / 64
        poly([(cx, cy), (cx + rx * math.cos(a0), cy + ry * math.sin(a0)), (cx + rx * math.cos(a1), cy + ry * math.sin(a1))])
    poly([(cx - 60, cy + 30), (cx + 60, cy + 30), (cx + 70, cy + 62), (cx - 70, cy + 62)])       # the plinth
    poly([(cx - 84, cy + 58), (cx + 84, cy + 58), (cx + 90, cy + 74), (cx - 90, cy + 74)])
    for k in range(12):                                     # hour ticks, cut out
        a0 = 2 * math.pi * k / 12
        for rr in (0.80, 0.93):
            pass
        p0 = (cx + rx * 0.78 * math.cos(a0), cy + ry * 0.78 * math.sin(a0))
        p1 = (cx + rx * 0.94 * math.cos(a0), cy + ry * 0.94 * math.sin(a0))
        d.line(bb.pts([T(*p0), T(*p1)]), fill=0, width=int(3 * bb.K * s))
    poly([(cx - 10, cy), (cx + 10, cy), (cx + 2, cy - 120)])                                       # the gnomon
    poly([(cx + 4, cy + 2), (cx + 14, cy + 6), (cx + 92, cy + 20), (cx + 80, cy + 10)], 0)           # its shadow, cut out
    for k in range(3):                                                                              # rays of light
        extras.append((bb.bezier(T(-40 - k * 10, 20 + k * 30), T(-10, 40 + k * 30), T(30, 60 + k * 30), T(70, 78 + k * 30), 20), 1.6))
    dots.append((T(cx + 2, cy - 124)[0], T(cx + 2, cy - 124)[1], 4 * s))
    return m, extras, dots


bb.mascot_mask = _sundial_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
U3 = (470, 100)          # the DSP
U1 = (700, 100)          # the delay SRAM
U4 = (870, 232)          # output amp
Y1 = (470, 214)          # crystal
RV1 = (420, 318)         # loop filter trimpot (DUSK)
U2 = (600, 330)          # the divide-by-two sub-octave chip (UMBRA)
CAPS = ((730, 330), (790, 330))      # clock RC caps
CONTACTS = ((730, 292), (790, 292))  # PENUMBRA body contacts
VGG = (850, 100)         # input gain trimpot (FLARE)
VTL = (640, 460)         # the shifter clock (ZENITH)
U5 = (800, 460)          # envelope follower
DEPTHPOT = (880, 360)    # the feedback pot (GNOMON)
JMP = (460, 450)         # clock jumpers (HOURS)


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U3[0], U3[1], 8, 96, 44, ["DSP", "32-BIT FLOAT"], print_size=13)
    bb.silk_text(d, (U3[0] - 70, U3[1] - 40), "U3", 14)
    bb.dip(d, U1[0], U1[1], 16, 176, 56, ["SRAM  1M", "DELAY LINE"], print_size=14)
    bb.silk_text(d, (U1[0] - 110, U1[1] + 38), "U1", 14)
    bb.crystal(d, Y1[0], Y1[1], "12.288")
    bb.silk_text(d, (Y1[0] - 10, Y1[1] - 32), "Y1", 13)
    bb.ceramic(d, Y1[0] + 54, Y1[1] - 6, 9, "22p")
    bb.trimpot(d, RV1[0], RV1[1], 28, 60)
    bb.silk_text(d, (RV1[0] - 12, RV1[1] + 22), "RV1  LOOP", 13)
    bb.dip(d, U2[0], U2[1], 8, 96, 44, ["DIV 2", "SUB OCTAVE"], print_size=13)
    bb.silk_text(d, (U2[0] - 74, U2[1] - 40), "U2", 14)
    for k, c in enumerate(CAPS):
        bb.film_box(d, c[0], c[1], 40, 22, "1u" if k == 0 else "470n")
        bb.silk_text(d, (c[0] - 12, c[1] + 18), "C%d" % (4 + k), 12)
    for c in CONTACTS:
        bb.body_contact(d, c[0], c[1])
    bb.trimpot(d, VGG[0], VGG[1], 26, 120)
    bb.silk_text(d, (VGG[0] - 14, VGG[1] + 20), "VGG", 12)
    bb.dip(d, U4[0], U4[1], 8, 90, 38, ["OUT", "NE5532"], print_size=13)
    bb.silk_text(d, (U4[0] + 54, U4[1] - 6), "U4", 14)
    bb.dip(d, VTL[0], VTL[1], 8, 90, 38, ["SHIFT", "CLK X2"], print_size=13)
    bb.silk_text(d, (VTL[0] - 34, VTL[1] + 30), "U7  SHIFTER CLOCK", 12)
    bb.dip(d, U5[0], U5[1], 8, 90, 38, ["ENV", "TL072"], print_size=13)
    bb.silk_text(d, (U5[0] + 54, U5[1] - 6), "U5", 14)
    bb.pot(d, DEPTHPOT[0], DEPTHPOT[1], 22, "SPAN")
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 44, JMP[1] + 16), "JP1  STOCK STEP CRAWL", 12)
    bb.film_box(d, 560, 540, 34, 18, "100n")
    bb.silk_text(d, (556, 564), "C7", 12)
    bb.resistor(d, 380, 450, 540)
    bb.silk_text(d, (410, 516), "R9", 13)
    bb.resistor(d, 700, 770, 540)


SPEC = dict(
    mask="brick",
    title="SHADOWZ",
    rev="REV GC-47",
    mascot=("sundial", 560, 250, 0.84),
    seed=47,
    top=[
        dict(kind="knob", param="Umbra", name="Umbra", pad_dx=LPAD, to=(U2[0] - 70, U2[1] - 40),
             path=bb.route_hv(lpad(0), (U2[0] - 70, U2[1] - 40))),
        dict(kind="knob", param="Penumbra", name="Penumbra", pad_dx=LPAD, to=(CONTACTS[0][0], CONTACTS[0][1] - 12),
             path=bb.route_hv(lpad(1), (CONTACTS[0][0], CONTACTS[0][1] - 12))),
        dict(kind="knob", param="Dusk", name="Dusk", pad_dx=LPAD, to=(RV1[0] - 14, RV1[1] + 10),
             path=bb.route_hv(lpad(2), (RV1[0] - 14, RV1[1] + 10))),
        dict(kind="knob", param="Flare", name="Flare", pad_dx=LPAD, to=(VGG[0] - 14, VGG[1] + 10),
             path=bb.route_hv(lpad(3), (VGG[0] - 14, VGG[1] + 10))),
    ],
    bottom=[
        dict(kind="knob", param="Gnomon", name="Gnomon", pad_dx=RPAD, to=(DEPTHPOT[0] + 20, DEPTHPOT[1]),
             path=bb.route_hv(rpad(0), (DEPTHPOT[0] + 20, DEPTHPOT[1]))),
        dict(kind="knob", param="Zenith", name="Zenith", pad_dx=RPAD, to=(VTL[0] + 20, VTL[1] - 6),
             path=bb.route_hv(rpad(1), (VTL[0] + 20, VTL[1] - 6))),
        dict(kind="seg", param="Hours", name="Hours", options=["Stock", "Stepped", "Crawl"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U3[0] + 48, U3[1]), (U1[0] - 100, U1[1])],                                  # DSP -> SRAM
        [(U1[0] + 88, U1[1] + 12), (U4[0] - 46, U4[1] - 10)],                         # SRAM -> out amp
        [(Y1[0] + 30, Y1[1]), (U3[0], U3[1] + 36)],                                   # crystal -> DSP
        [(U2[0] + 48, U2[1]), (CAPS[0][0] - 22, CAPS[0][1])],                         # divider -> clock RC
        [(CAPS[1][0] + 22, CAPS[1][1]), (880, 330), (U1[0] + 40, 190), (U1[0] + 40, U1[1] + 40)],   # RC -> SRAM clock
        [(U5[0] - 48, U5[1]), (VTL[0] + 20, VTL[1])],                                 # envelope -> shifter clock
        [(VTL[0], VTL[1] - 18), (U2[0], U2[1] + 40)],                                 # shifter clock -> divider
    ],
    parts=parts,
    tape=[(520, 395, 70, 20, -8, 47)],
    wires=[
        ((VGG[0] - 12, VGG[1] - 6), (800, 60), (740, 60), (U1[0] + 70, U1[1] - 30), (226, 60, 60)),               # FLARE -> input stage
        ((U5[0] + 40, U5[1] - 10), (900, 430), (900, 400), (DEPTHPOT[0] + 4, DEPTHPOT[1] + 20), (240, 200, 40)),   # GNOMON: env -> feedback pot
        ((RV1[0] + 12, RV1[1] - 10), (440, 270), (456, 250), (Y1[0] - 20, Y1[1] + 8), (60, 160, 236)),            # DUSK: pot -> filter
    ],
    leads=[((U4[0] + 40, U4[1] + 10), (U1[0] - 90, U1[1] + 26), 20, 160, (220, 40, 40), 50)],                    # UMBRA: in -> divider
    glue=[(VTL[0], VTL[1], 40, 30)],
    kapton=[(JMP[0] + 6, JMP[1] - 30, 56, 14, 8, 21)],
    sticker=(1190, 396),
    notes=[
        (360, 360, "darker still", 19, -3),
        (740, 256, "touch the clock", 19, 3),
        (560, 40, "deeper down", 19, -3),
        (910, 150, "run it hot", 19, 4),
        (700, 410, "octave up", 19, -4),
        (884, 408, "more repeats", 19, 3),
        (440, 490, "pick an hour", 19, 4),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(360, 250), (944, 500)],
    tag=(840, 395),
    legend=(360, 570),
)

PRODUCT = "Shadowz"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Umbra": (0.4, "40 %"), "Penumbra": (0.25, "25 %"), "Dusk": (0.0, "Off"), "Flare": (0.35, "35 %"),
        "Gnomon": (0.5, "50 %"), "Zenith": (0.15, "15 %"), "Hours": (1, ""), "Bend": (1, "")}
