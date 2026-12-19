"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --dry] [-- --cpu --samples=N]  (Blender 5.x), after
python tools/face_paint.py and python tools/desk_wood.py --out tools/chassis.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the plate, 1280 x 628, RGBA on
a transparent film with the pedal's own shadow; make_skin.py lays it over the desk), desk.png (--desk: the butcher-block
desk alone under the same lights), anchors.json (where every live part sits on the screen) and the patches
tog_<0|1|2>.png, recall_<0|1>.png, save_<0|1>.png (the parts that change, as border renders that line up with the
plate). All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Route: handbook references/pedal-3d-process.md and desk-and-margins.md.

The pedal: a satin silver die-cast box with the violet print on top, four spun-aluminium knobs in black knurled rings
(the black pointer nose is a live film strip in the skin), a nickel mini toggle, the lit Recall dome, our SAVE key, a
hex-nut footswitch with its warm button, two jacks on the back wall and the expression jack on the right.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS          # the desk alone (desk.png)
DRY = "--dry" in ARGS            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


def sarg(name, default):
    return next((a.split("=", 1)[1] for a in ARGS if a.startswith("--%s=" % name)), default)


OUTNAME = "desk.png" if DESK else ("pedal_draft.png" if DRAFT else "pedal.png")
TILT = math.radians(arg("tilt", 15.0))
DIST = arg("dist", 22.0)
LENS = arg("lens", 70.0)
SHX = arg("shx", 0.36)
SHY = arg("shy", 0.0)
KEY = arg("key", 1.0)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else int(arg("samples", 220))
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in (() if "--cpu" in ARGS else ("OPTIX", "CUDA", "HIP", "METAL")):   # --cpu: a busy or full GPU
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    if sss:
        p.inputs["Subsurface Weight"].default_value = sss
        p.inputs["Subsurface Radius"].default_value = (0.08, 0.07, 0.06)
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


SILVER = srgb((216, 216, 219))
chrome = material("Chrome", (0.86, 0.85, 0.82), 1.0, 0.09)
nickel = material("Satin nickel", (0.66, 0.62, 0.55), 1.0, 0.26)
black = material("Black knurl", (0.014, 0.014, 0.016), 0.0, 0.32, 0.35)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
button = material("Warm button", srgb((150, 118, 96)), 0.35, 0.46, 0.2)
key_off = material("Violet key", srgb((58, 46, 112)), 0.0, 0.24, 0.6)
key_on = material("Lit key", srgb((206, 196, 255)), 0.0, 0.24, 0.6)
ink_w = material("Key print white", srgb((244, 244, 250)), 0.0, 0.4)
ink_v = material("Key print violet", srgb((58, 44, 116)), 0.0, 0.4)
for m_, c_, s_ in ((key_on, (190, 170, 255), 0.45), (ink_w, (255, 255, 255), 0.10)):
    q = m_.node_tree.nodes["Principled BSDF"]
    q.inputs["Emission Color"].default_value = (*srgb(c_), 1)
    q.inputs["Emission Strength"].default_value = s_


def lens_mat(name, col):
    m_ = material(name, srgb(tuple(int(v * 0.55) for v in col)), 0.0, 0.10, 0.9)
    q = m_.node_tree.nodes["Principled BSDF"]
    q.inputs["Emission Color"].default_value = (*srgb(col), 1)
    q.inputs["Emission Strength"].default_value = 0.95
    return m_


lens_green = lens_mat("Lens green", (60, 225, 105))
lens_red = lens_mat("Lens red", (240, 34, 40))


def top_print(name, image, sx, sy, base_col, metal, rough, coat):
    """A material whose top carries an image projected straight down (Object coordinates); walls keep base_col."""
    m_ = material(name, base_col, metal, rough, coat)
    nt = m_.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (sx, sy, 1)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / image))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    rng_ = nt.nodes.new("ShaderNodeMapRange")
    rng_.inputs["From Min"].default_value = 0.55
    rng_.inputs["From Max"].default_value = 0.90
    mixn = nt.nodes.new("ShaderNodeMix")
    mixn.data_type = "RGBA"
    mixn.inputs["A"].default_value = (*base_col, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
    nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
    nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])
    return m_


enamel = top_print("Silver print", "face.png", 1.0 / G.PED_W, 1.0 / G.PED_L, SILVER, 0.28, 0.36, 0.45)
CAP_R = G.CAP_R * G.UNIT
spun = top_print("Spun aluminium", "cap.png", 0.5 / CAP_R, 0.5 / CAP_R, srgb((200, 200, 205)), 0.55, 0.27, 0.3)

def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mats, seg=160, close_bottom=True):
    """A turned part from a profile [(z, r, material index)], closed with a point on the axis at the top."""
    bm = bmesh.new()
    loops = []
    for z, r, _ in profile:
        loops.append([bm.verts.new((r * math.cos(i * math.tau / seg), r * math.sin(i * math.tau / seg), z)) for i in range(seg)])
    for k, (la, lb) in enumerate(zip(loops, loops[1:])):
        for i in range(seg):
            j = (i + 1) % seg
            f = bm.faces.new((la[i], la[j], lb[j], lb[i]))
            f.material_index = profile[k + 1][2]
    top = bm.verts.new((0, 0, profile[-1][0] + 0.001))
    for i in range(seg):
        f = bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
        f.material_index = profile[-1][2]
    if close_bottom:
        bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    for m in mats:
        me.materials.append(m)
    return o


def dome(R, h, z0=0.0, mat=0, n=10, flat=0.0):
    """A domed top as profile points: from radius R at z0 up to the centre at z0 + h."""
    pts = []
    for i in range(1, n + 1):
        t = i / n
        a = t * math.pi / 2
        pts.append((z0 + h * math.sin(a) ** (1.0 - flat * 0.5), R * math.cos(a), mat))
    return pts


def fluted(name, x, y, z0, r, h, flutes, depth, mat, bevel=0.010):
    """A knurled skirt: a prism whose rim waves in and out `flutes` times."""
    bm = bmesh.new()
    seg = flutes * 4
    ring0, ring1 = [], []
    for i in range(seg):
        a = i * math.tau / seg
        rr = r * (1.0 - depth * (0.5 + 0.5 * math.cos(flutes * a)))
        ring0.append(bm.verts.new((rr * 1.015 * math.cos(a), rr * 1.015 * math.sin(a), 0)))
        ring1.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), h)))
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = len(f.vertices) == 4
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    return finish(o, name, mat, bevel, 3)


# the desk: an oiled butcher-block top (tools/desk_wood.py draws the colour and the relief, 192 px per inch).
# Under the pedal it is the shadow catcher, so the plate carries the pedal's real shadow and the wood's warm bounce;
# with --desk it is rendered by itself, as the page background.
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, 4.0
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

H = G.PED_H
U = G.UNIT
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK
box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), enamel, G.BEVEL, 12)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.04, G.PED_L - 0.04, 0.05), rubber, 0.01)


def ring(name, x, y, z0, r_out, r_in, h, mat):
    """A turned collar: rounded from the outer edge to the inner bore."""
    mid, half = (r_out + r_in) / 2, (r_out - r_in) / 2
    prof = [(0.0, r_out, 0)]
    for i in range(0, 13):
        a = math.pi * i / 12
        prof.append((h * (0.35 + 0.65 * math.sin(a)), mid + half * math.cos(a), 0))
    return lathe(name, x, y, z0, prof + [(0.0, r_in * 0.98, 0)], [mat], 96)


# ---- four knobs: a black knurled ring round a spun-aluminium cap ----
anchors = {}
SKIRT_H, CAP_UP = 0.33, 0.075
for name, (u, v) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    R = G.KNOB_R * U
    cyl("Pot washer", (x, y, H + 0.008), R * 1.02, 0.016, rubber, bevel=0.003)
    fluted("Knob skirt " + name, x, y, H + 0.016, R, SKIRT_H, 46, 0.045, black)
    zs = H + 0.016 + SKIRT_H
    prof = [(0.0, CAP_R * 1.07, 0), (CAP_UP * 0.45, CAP_R * 1.02, 0), (CAP_UP * 0.8, CAP_R, 0), (CAP_UP, CAP_R * 0.94, 0),
            (CAP_UP + 0.006, CAP_R * 0.62, 0), (CAP_UP + 0.009, CAP_R * 0.3, 0)]
    lathe("Knob cap " + name, x, y, zs - 0.004, prof, [spun])
    zc = zs - 0.004 + CAP_UP + 0.010
    anchors[name] = dict(c=(x, y, zc), ex=(x + R, y, zc), ey=(x, y + R, zc),
                         s=(x, y, zs), sx=(x + R, y, zs), sy=(x, y + R, zs),
                         f=(x, y, H), fx=(x + R, y, H), fy=(x, y + R, H))

# ---- the mode toggle's fixed parts: hex nut, stepped collar, bushing, dark well ----
tx, ty = G.model_xy(*G.TOG)
o = cyl("Toggle nut", (tx, ty, H + 0.024), 0.150, 0.048, nickel, bevel=0.009, n=6)
ring("Toggle collar", tx, ty, H + 0.048, 0.118, 0.070, 0.038, chrome)
cyl("Toggle bushing", (tx, ty, H + 0.070), 0.072, 0.060, chrome, bevel=0.008)
cyl("Toggle well", (tx, ty, H + 0.101), 0.052, 0.006, rubber, bevel=0)

# ---- the Recall switch: a black collar; the lit dome is placed per state ----
rx, ry = G.model_xy(*G.REC)
ring("Recall collar", rx, ry, H, 0.185, 0.118, 0.075, black)


def recall_lens(mat):
    prof = [(0.0, 0.122, 0), (0.060, 0.120, 0)] + dome(0.116, 0.070, 0.060, 0, 10, 0.1)
    return [lathe("Recall dome", rx, ry, H, prof, [mat], 96)]


# ---- the SAVE key: a black bezel; the cap and its name are placed per state ----
kx, ky = G.model_xy(*G.SAVE)
KW, KH = G.SAVE_W * U, G.SAVE_H * U
box("Save bezel", (kx, ky, H + 0.03), (KW, KH, 0.06), black, 0.028, 4)
KFONT = bpy.data.fonts.load(str(TOOLS / "fonts" / "ArchivoBlack-Regular.ttf"))


def save_cap(lit):
    z = H + (0.085 if not lit else 0.072)
    cap = box("Save cap", (kx, ky, z), (KW - 0.07, KH - 0.065, 0.07), key_on if lit else key_off, 0.026, 4)
    bpy.ops.object.text_add(location=(kx, ky, z + 0.037))
    t = bpy.context.object
    t.data.body = "SAVE"
    t.data.font = KFONT
    t.data.size = 0.118
    t.data.align_x, t.data.align_y = "CENTER", "CENTER"
    t.data.extrude = 0.003
    t.data.materials.append(ink_v if lit else ink_w)
    return [cap, t]


# ---- the footswitch: washer, hex nut, polished collar, the dull warm flat-topped button ----
fx, fy = G.model_xy(*G.FS)
cyl("Switch washer", (fx, fy, H + 0.010), 0.335, 0.020, nickel, bevel=0.004)
o = cyl("Switch nut", (fx, fy, H + 0.060), 0.325, 0.080, nickel, bevel=0.016, n=6)
ring("Switch collar", fx, fy, H + 0.095, 0.245, 0.170, 0.085, chrome)
cyl("Switch well", (fx, fy, H + 0.104), 0.185, 0.010, rubber, bevel=0)
cyl("Switch button", (fx, fy, H + 0.230), 0.160, 0.240, button, bevel=0.035)

# ---- jacks: two on the back wall (OUT, IN), the expression jack on the right wall ----
JZ = 0.74
for frac in G.TOP_JACKS:
    jx = (frac - 0.5) * G.PED_W
    py = G.PED_L / 2
    rot = (math.pi / 2, 0, 0)
    cyl("Jack washer", (jx, py + 0.012, JZ), 0.285, 0.026, rubber, rot, bevel=0.006)
    cyl("Jack nut", (jx, py + 0.065, JZ), 0.245, 0.080, nickel, rot, bevel=0.016, n=6)
    cyl("Jack sleeve", (jx, py + 0.150, JZ), 0.175, 0.100, chrome, rot, bevel=0.014)
    cyl("Jack ring", (jx, py + 0.210, JZ), 0.150, 0.026, nickel, rot, bevel=0.006)
    cyl("Jack bore", (jx, py + 0.224, JZ), 0.100, 0.004, rubber, rot, bevel=0)
jy = G.model_xy(G.FW, G.SIDE_JACK_V)[1]
px = G.PED_W / 2
rot = (0, math.pi / 2, 0)
cyl("Jack washer", (px + 0.008, jy, JZ), 0.225, 0.016, rubber, rot, bevel=0.004)
cyl("Jack nut", (px + 0.040, jy, JZ), 0.200, 0.050, nickel, rot, bevel=0.012, n=6)
cyl("Jack sleeve", (px + 0.090, jy, JZ), 0.130, 0.055, chrome, rot, bevel=0.010)


def bat(ang):
    """The toggle's bat, leaning left (ang < 0), centre, or right: a tapered stem with a ball end."""
    pivot = Vector((tx, ty, H + 0.090))
    d = Vector((math.sin(ang), 0, math.cos(ang)))
    rot = (0, ang, 0)
    a = cyl("Toggle bat", pivot + 0.135 * d, 0.043, 0.25, chrome, rot, 0.022, 48)
    b = cyl("Toggle bat root", pivot + 0.015 * d, 0.050, 0.055, chrome, rot, 0.018, 48)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.064, location=pivot + 0.27 * d)
    c = bpy.context.object
    for f in c.data.polygons:
        f.use_smooth = True
    c.data.materials.append(chrome)
    return [a, b, c]


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-7.5, 4.0, 12), 1500 * KEY, (1.0, 0.97, 0.92), 9, 7)
area("Front fill", (1.5, -11, 7.0), 420 * KEY, (1.0, 0.98, 0.95), 10, 3)
area("Right edge", (9, 1, 5.5), 420 * KEY, (0.86, 0.92, 1.0), 4, 6)
area("Back strip", (0, 11, 7.0), 380 * KEY, (1.0, 0.92, 0.82), 10, 1.2)

# camera: in front of and above the pedal, the pedal framed on the left of the screen
target = Vector((0, 0.0, H * 0.6))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


def patch(pos, w, h):
    c = pixel(pos)
    return [round(c[0]) - w // 2, round(c[1]) - h // 2, w, h]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors.items()}}
layout["patch"] = {"tog": patch((tx, ty, H + 0.19), 92, 76), "recall": patch((rx, ry, H + 0.07), 62, 60),
                   "save": patch((kx, ky, H + 0.07), 76, 46)}
layout["led"] = dict(c=pixel((*G.model_xy(*G.LED), H)), ex=pixel((G.model_xy(*G.LED)[0] + 20 * U, G.model_xy(*G.LED)[1], H)))
layout["footswitch"] = dict(c=pixel((fx, fy, H + 0.22)), left=pixel((fx - 0.34, fy, H + 0.05)), right=pixel((fx + 0.34, fy, H + 0.05)))
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"], "JACKTOP", pixel((0, G.PED_L / 2 + 0.23, JZ + 0.175)))
if DRY:
    sys.exit(0)
if DESK:
    for ob in scene.objects:
        if ob.type in ("MESH", "FONT") and ob is not catcher:
            ob.hide_render = True
    scene.render.filepath = str(OUT / OUTNAME)
    bpy.ops.render.render(write_still=True)
    sys.exit(0)
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")

STATES = {"tog": [lambda: bat(math.radians(-G.TOG_LEAN)), lambda: bat(0.0), lambda: bat(math.radians(G.TOG_LEAN))],
          "recall": [lambda: recall_lens(lens_green), lambda: recall_lens(lens_red)],
          "save": [lambda: save_cap(False), lambda: save_cap(True)]}
DEFAULT = {"tog": 0, "recall": 0, "save": 0}          # what the plate itself shows


def drop(objs):
    for ob in objs:
        bpy.data.objects.remove(ob, do_unlink=True)


shown = {k: STATES[k][DEFAULT[k]]() for k in STATES}
# only the pedal's side of the frame is path traced for the plate (the rest of the film stays clear; the desk is desk.png)
scene.render.use_border = True
scene.render.use_crop_to_border = False
scene.render.border_min_x, scene.render.border_max_x = 0.0, 480.0 / SW
scene.render.border_min_y, scene.render.border_max_y = 0.0, 1.0
scene.render.filepath = str(OUT / OUTNAME)
bpy.ops.render.render(write_still=True)
if not DRAFT:
    # each changing part in each state, as a patch of whole screen pixels that lines up with the plate
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    for name, states in STATES.items():
        x0, y0, pw, ph = layout["patch"][name]
        scene.render.border_min_x = (x0 + 0.01) / SW
        scene.render.border_max_x = (x0 + pw + 0.01) / SW
        scene.render.border_min_y = (SH - y0 - ph + 0.01) / SH
        scene.render.border_max_y = (SH - y0 + 0.01) / SH
        drop(shown[name])
        for i, make in enumerate(states):
            objs = make()
            scene.render.filepath = str(OUT / ("%s_%d.png" % (name, i)))
            bpy.ops.render.render(write_still=True)
            drop(objs)
        shown[name] = states[DEFAULT[name]]()
