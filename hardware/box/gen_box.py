"""
gen_box.py - 3D printable box for the VSCP LCD display board

  freecadcmd -c "exec(open('hardware/box/gen_box.py').read())"

(FreeCAD 1.0; run from the repository folder.) For each LCD size it reads
hardware/kicad/vscp-lcd-<size>/mechanical.json (written by
hardware/tools/gen_hardware.py) and writes to hardware/box/vscp-lcd-<size>/:

  front.step / front.stl   the box: front with the LCD window, the walls,
                           openings for the RJ-45s and USB-C, the button
  back.step  / back.stl    the back cover, with two keyholes for a wall
  stand.step / stand.stl   a desk stand the back cover hangs on

How it goes together (from the front):

  front wall | LCD frame | LCD board | spacers | our board | parts | back
             '-- bosses -'

The LCD rests on four bosses on the inside of the front. Four screws go
from the back through our board, the spacers and the LCD board into the
bosses. The back cover is held by two screws into the side walls.

Print: front with the window down (no supports needed), back and stand
flat. PETG or PLA, 0.2 mm layers, 3 walls.

The numbers that depend on your LCD module are in LCD below. Measure the
height of its metal frame (from the front of its circuit board to the
front of the frame) and change frame_h if it is more than the value here.
"""

import json
import os

import FreeCAD
import Mesh
import MeshPart
import Part
from FreeCAD import Vector as V

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else "hardware/box", ".."))
if not os.path.isdir(os.path.join(ROOT, "kicad")):
    ROOT = os.path.abspath("hardware")

# ----------------------------------------------------------------------------
# The LCD modules (mm, front view, origin at the top left of the LCD board)
#   frame      outline of the metal frame (bezel), centred on the board
#   view       viewing area (the window), centred in the frame
#   frame_h    height of the frame above the LCD board (measure yours)
# ----------------------------------------------------------------------------
LCD = {
    "1602": dict(frame=(71.2, 24.2), view=(64.5, 16.0), frame_h=9.5),
    "2004": dict(frame=(97.0, 40.0), view=(76.0, 25.2), frame_h=9.5),
}

WALL = 2.0  # Wall thickness
GAP = 0.6  # Between the boards and the walls
TOP_EXTRA = 1.0  # More room above the board, for the button
SPACER = 11.0  # LCD board to our board: 8.5 mm socket + 2.5 mm header
PCB = 1.6
PARTS_H = 14.0  # Tallest part on our board (RJ-45 13.5 mm) + room
RJ45_H = 13.6  # Height of the RJ-45 jacks (Amphenol 54602)
USB_H = 3.26  # Height of the USB-C receptacle (HRO TYPE-C-31-M-12)
BUTTON_Z = 1.6  # Height of the button's plunger above our board
SCREW_HOLE = {"M2.5": 2.2, "M3": 2.6}  # Self-tapping holes in plastic
LID_SCREW = 2.2  # Back cover screws: M2.5 self-tapping
KEYHOLE = (8.0, 4.2, 7.0)  # Keyhole: head diameter, slot width, slot length


def rbox(w, h, d, x=0, y=0, z=0):
    """A box from (x, y, z), size w (x) h (y) d (z)"""
    return Part.makeBox(w, h, d, V(x, y, z))


def cyl_z(r, h, x, y, z):
    return Part.makeCylinder(r, h, V(x, y, z), V(0, 0, 1))


def cyl_y(r, h, x, y, z):
    return Part.makeCylinder(r, h, V(x, y, z), V(0, 1, 0))


def make(variant):
    mech = json.load(open(os.path.join(ROOT, "kicad", "vscp-lcd-" + variant, "mechanical.json")))
    lcd = LCD[variant]
    W, H = mech["board"]
    lw, lh = mech["lcd_size"]

    # Box coordinates: x right and y down as seen from the front, z from the
    # front face backwards. Board coordinates (top view) are mirrored in x.
    ox = WALL + GAP  # Board's left edge (front view)
    oy = WALL + GAP + TOP_EXTRA  # Board's top edge
    Wo = W + 2 * (WALL + GAP)
    Ho = H + 2 * (WALL + GAP) + TOP_EXTRA

    def bx(x_top):
        """Board top view x -> box x"""
        return ox + (W - x_top)

    boss_h = lcd["frame_h"] + 0.5
    z_lcd = WALL + boss_h  # Front of the LCD board
    z_pcb = z_lcd + PCB + SPACER  # Front (LCD side) of our board
    z_top = z_pcb + PCB  # Parts side of our board
    z_back = z_top + PARTS_H  # Inside of the back cover
    depth = z_back  # The front part is open at the back

    # ---- Front part: shell -------------------------------------------------
    front = rbox(Wo, Ho, depth)
    front = front.cut(rbox(Wo - 2 * WALL, Ho - 2 * WALL, depth, WALL, WALL, WALL))

    # Window: viewing area + 1 mm, bevelled to the outside
    vw, vh = lcd["view"]
    cx, cy = ox + lw / 2, oy + lh / 2  # Centre of the LCD (front view)
    m = 1.0
    inner = Part.makePolygon([V(cx - vw / 2 - m, cy - vh / 2 - m, WALL + 0.01), V(cx + vw / 2 + m, cy - vh / 2 - m, WALL + 0.01),
                              V(cx + vw / 2 + m, cy + vh / 2 + m, WALL + 0.01), V(cx - vw / 2 - m, cy + vh / 2 + m, WALL + 0.01),
                              V(cx - vw / 2 - m, cy - vh / 2 - m, WALL + 0.01)])
    b = m + WALL
    outer = Part.makePolygon([V(cx - vw / 2 - b, cy - vh / 2 - b, -0.01), V(cx + vw / 2 + b, cy - vh / 2 - b, -0.01),
                              V(cx + vw / 2 + b, cy + vh / 2 + b, -0.01), V(cx - vw / 2 - b, cy + vh / 2 + b, -0.01),
                              V(cx - vw / 2 - b, cy - vh / 2 - b, -0.01)])
    window = Part.makeLoft([outer, inner], True)
    front = front.cut(window)

    # Bosses for the LCD screws
    hole_d = SCREW_HOLE[mech["hole_size"]]
    for hx, hy in mech["lcd_holes_front"]:
        x, y = ox + hx, oy + hy
        front = front.fuse(cyl_z(2.6, boss_h, x, y, WALL - 0.01))
        front = front.cut(cyl_z(hole_d / 2, boss_h + 0.02, x, y, WALL + 1.0))

    # RJ-45 openings in the bottom wall, open to the back (the cover closes them)
    for x0, y0, x1, y1 in mech["rj45"]:
        a, c = bx(x1) - 0.4, bx(x0) + 0.4
        front = front.cut(rbox(c - a, WALL + 0.2, depth - (z_top - 0.3) + 0.1, a, Ho - WALL - 0.1, z_top - 0.3))

    # USB-C opening: rounded slot around the receptacle
    x0, y0, x1, y1 = mech["usb"]
    ucx = (bx(x0) + bx(x1)) / 2
    uw, uh = (x1 - x0) + 0.8, USB_H + 0.8
    uz = z_top + USB_H / 2
    slot = rbox(uw - uh, WALL + 0.4, uh, ucx - (uw - uh) / 2, Ho - WALL - 0.2, uz - uh / 2)
    slot = slot.fuse(cyl_y(uh / 2, WALL + 0.4, ucx - (uw - uh) / 2, Ho - WALL - 0.2, uz))
    slot = slot.fuse(cyl_y(uh / 2, WALL + 0.4, ucx + (uw - uh) / 2, Ho - WALL - 0.2, uz))
    front = front.cut(slot)

    # Button: a tab in the top wall that bends in and presses the side
    # button's plunger. U-shaped slot around the tab, a nub under it.
    x0, y0, x1, y1 = mech["button"]
    bcx = (bx(x0) + bx(x1)) / 2
    bz = z_top + BUTTON_Z
    tab_w, tab_l, s = 7.0, 10.0, 0.8
    za, zb = bz - 3.0, bz - 3.0 + tab_l  # Tab from za (free end) to zb (hinge)
    front = front.cut(rbox(tab_w + 2 * s, WALL + 0.2, s, bcx - tab_w / 2 - s, -0.1, za - s))
    front = front.cut(rbox(s, WALL + 0.2, tab_l, bcx - tab_w / 2 - s, -0.1, za))
    front = front.cut(rbox(s, WALL + 0.2, tab_l, bcx + tab_w / 2, -0.1, za))
    plunger_y = oy + y0  # Top of the plunger (board y is the same in both views)
    nub = plunger_y - WALL - 0.3
    if nub > 0.2:
        front = front.fuse(rbox(3.0, nub, 3.0, bcx - 1.5, WALL - 0.01, bz - 1.5))
    # A dot on the outside to find it
    front = front.cut(cyl_y(1.2, 0.4, bcx, -0.01, bz))

    # Back cover screws: blocks on the left and right walls, above the parts
    # near the edges (they start 4 mm above our board)
    lid_y = Ho / 2
    for side in (0, 1):
        x = WALL - 0.01 if side == 0 else Wo - WALL - 5.0 + 0.01
        zs = z_top + 4.0
        front = front.fuse(rbox(5.0, 7.0, depth - zs, x, lid_y - 3.5, zs))
        hx = WALL + 2.5 if side == 0 else Wo - WALL - 2.5
        front = front.cut(cyl_z(LID_SCREW / 2, 10.0, hx, lid_y, depth - 10.0 + 0.01))

    # ---- Back cover ------------------------------------------------------------
    back = rbox(Wo, Ho, WALL, 0, 0, depth)
    for side in (0, 1):
        hx = WALL + 2.5 if side == 0 else Wo - WALL - 2.5
        back = back.cut(cyl_z(1.5, WALL + 0.02, hx, lid_y, depth - 0.01))
        back = back.cut(Part.makeCone(1.5, 3.0, 1.5, V(hx, lid_y, depth + WALL - 1.5 + 0.01), V(0, 0, 1)))
    keyholes = []
    kd, kw, kl = KEYHOLE
    for kx in (Wo / 2 - min(30.0, Wo / 2 - 12), Wo / 2 + min(30.0, Wo / 2 - 12)):
        ky = Ho * 0.42
        keyholes.append((kx, ky))
        back = back.cut(cyl_z(kd / 2, WALL + 0.02, kx, ky, depth - 0.01))
        back = back.cut(rbox(kw, kl, WALL + 0.02, kx - kw / 2, ky - kl, depth - 0.01))
        back = back.cut(cyl_z(kw / 2, WALL + 0.02, kx, ky - kl, depth - 0.01))
    # Vent slots near the top (the buck converter and the LDO get warm)
    for i in range(5):
        back = back.cut(rbox(1.5, 8.0, WALL + 0.02, Wo / 2 - 8 + i * 4, 4.0, depth - 0.01))

    # ---- Desk stand ------------------------------------------------------------
    # Its own coordinates: z up, y backwards, x as the box. A base on the
    # desk (two rails and a cross bar) and an upright leaning back 15
    # degrees with two pegs. The box hangs on the pegs by its keyholes, its
    # bottom 20 mm above the desk so the cables can go out under it.
    lift, tilt, t = 20.0, 15.0, 3.0
    peg_z = [lift + (Ho - (ky - kl)) for kx, ky in keyholes]  # Peg height on the upright
    up_h = max(peg_z) + 10.0
    upright = rbox(Wo - 10.0, t, up_h, 5.0, 0, 0)
    for (kx, ky), pz in zip(keyholes, peg_z):
        # Shaft through the cover's slot, head behind the cover (inside the box)
        upright = upright.fuse(Part.makeCylinder(kw / 2 - 0.3, WALL + 0.4, V(kx, 0.01, pz), V(0, -1, 0)))
        upright = upright.fuse(Part.makeCylinder(kd / 2 - 0.6, 1.5, V(kx, -WALL - 0.4 + 0.01, pz), V(0, -1, 0)))
    upright.rotate(V(0, 0, 0), V(1, 0, 0), -tilt)  # Top goes back (+y)
    base = rbox(8.0, 95.0, t, 5.0, -55.0, -t)
    base = base.fuse(rbox(8.0, 95.0, t, Wo - 13.0, -55.0, -t))
    base = base.fuse(rbox(Wo - 10.0, 10.0, t, 5.0, 25.0, -t))
    base = base.fuse(rbox(Wo - 10.0, 8.0, t, 5.0, -3.0, -t))
    stand = upright.fuse(base)

    out = os.path.join(ROOT, "box", "vscp-lcd-" + variant)
    os.makedirs(out, exist_ok=True)
    for name, shape in (("front", front), ("back", back), ("stand", stand)):
        shape = shape.removeSplitter()
        shape.exportStep(os.path.join(out, name + ".step"))
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.05, AngularDeflection=0.3)
        mesh.write(os.path.join(out, name + ".stl"))
        print(variant, name, "volume %.1f cm3" % (shape.Volume / 1000), "valid", shape.isValid())
    print(variant, "outside %.1f x %.1f x %.1f mm" % (Wo, Ho, depth + WALL))
    json.dump({"outside": [round(Wo, 1), round(Ho, 1), round(depth + WALL, 1)], "z_back": z_back,
               "z_pcb": z_pcb, "z_lcd": z_lcd},
              open(os.path.join(out, "box.json"), "w"), indent=2)


for v in ("1602", "2004"):
    make(v)
