"""Shadowz face geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py) and the skin. No imports.

Face units: 328 wide x 592 tall, origin top left (the layout of the 0.1.x flat face, so the print carries over).
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 328, 592
PED_W = 2.60                          # inches across (a 125B-sized die-cast box)
PED_L = PED_W * FH / FW               # 4.69 long
PED_H = 1.25
UNIT = PED_W / FW                     # inches per face unit
BEVEL = 0.09                          # rolled edge of the box, inches

KNOBS = {"Time": (62, 92), "Span": (266, 92), "Filter": (62, 240), "Preset": (266, 240)}
KNOB_R = 32                           # the black knurled ring
CAP_R = 25.5                          # the spun aluminium cap
SWEEP = {"Time": 300.0, "Span": 300.0, "Filter": 300.0, "Preset": 180.0}
NUM_RX, NUM_RY = 50, 64               # the preset numbers round the PRESET knob (ellipse, clear of the standing knob)

TOG = (164, 192)                      # the mode toggle: left SUB, centre WARP, right MULTI
TOG_LEAN = 30.0                       # degrees
REC = (164, 300)                      # the lit Recall switch
SAVE = (164, 358)                     # our SAVE key
SAVE_W, SAVE_H = 62, 30
FS = (164, 440)                       # footswitch
LED = (70, 440)
TOP_JACKS = (0.295, 0.705)            # fractions of the width
SIDE_JACK_V = 346                     # the expression jack on the right wall
LABEL_DY = 50                         # printed name below the knob centre
PRINT_IN = 9                          # the print stops this far from the box edge
FOOT_Y0 = 538                         # the violet footer strip starts here
WORD_Y = 505                          # the wordmark's centre


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
