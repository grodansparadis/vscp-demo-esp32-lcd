"""
gen_hardware.py - Make the KiCad projects of the VSCP LCD display board

  <kicad python> hardware/tools/gen_hardware.py

Run it with the Python that comes with KiCad 10 (it needs the pcbnew
module), for example from the KiCad AppImage:

  kicad --appimage-mount            # prints the mount folder, M
  $M/bin/python3.11 hardware/tools/gen_hardware.py

It writes, for each LCD size (16x2 and 20x4):

  hardware/kicad/vscp-lcd-<size>/vscp-lcd-<size>.kicad_pro
                                 vscp-lcd-<size>.kicad_sch   schematic
                                 vscp-lcd-<size>.kicad_pcb   board, parts placed
                                 vscp-lcd-<size>.dsn         for an autorouter

The board has no tracks yet: route it with Freerouting and put the tracks
on with import_ses.py (see that file, and docs/board.md).

The circuit is in netlist.py. The board size, the LCD's mounting holes and
the position of its 16-pin connector are in VARIANTS below: check them
against the data sheet of your LCD module before you order boards.

How the board sits: the board is screwed to the back of the LCD with four
spacers, and the LCD's 16 pins go into the socket J4. J4 is on the bottom
side (B), facing the LCD; all other parts are on the top side (F), away
from the LCD. Seen from the top side the LCD's pin 1 is therefore on the
right.
"""

import math
import os
import sys
import uuid

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netlist  # noqa: E402
from sexpr import Q, dump, find, find_all, parse  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
KICAD_SHARE = os.environ.get(
    "KICAD_SHARE", os.path.abspath(os.path.join(os.path.dirname(pcbnew.__file__), "../../../../usr/share/kicad"))
)
SYMBOLS = os.path.join(KICAD_SHARE, "symbols")
FOOTPRINTS = os.path.join(KICAD_SHARE, "footprints")

REVISION = "A"
DATE = "2026-12-06"

# ----------------------------------------------------------------------------
# The two LCD sizes. All values in mm, seen from the FRONT of the LCD, with
# the 16-pin connector at the top:
#   size         outline of the LCD's circuit board
#   holes        centres of its four mounting holes
#   pin1         centre of pin 1 of the 16-pin connector
#   hole_keep    half size of the free area around a mounting hole
# These are the usual values of "1602A" and "2004A" modules. Check yours.
#
# The board is ANTENNA mm wider than the LCD, on the side of the ESP32's
# antenna: the antenna then sticks out beside the LCD instead of sitting
# behind its circuit board and metal frame, which would shorten the WiFi
# range. Seen from the front, the extra width is on the right.
# ----------------------------------------------------------------------------
VARIANTS = {
    "1602": dict(
        title="VSCP LCD 16x2",
        size=(80.0, 36.0),
        holes=[(2.5, 2.5), (77.5, 2.5), (2.5, 33.5), (77.5, 33.5)],
        pin1=(8.0, 2.5),
        hole_keep=3.0,
    ),
    "2004": dict(
        title="VSCP LCD 20x4",
        size=(98.0, 60.0),
        holes=[(2.5, 2.5), (95.5, 2.5), (2.5, 57.5), (95.5, 57.5)],
        pin1=(10.0, 2.5),
        hole_keep=3.3,
    ),
}

ORIGIN = (100.0, 100.0)  # Board top left corner on the KiCad page
ANTENNA = 8.0  # Extra board width for the antenna (mm)


def board_size(cfg):
    w, h = cfg["size"]
    return w + ANTENNA, h


def lcd_to_top(cfg, x, y):
    """A point given from the LCD's front to board coordinates seen from the
    top side (mirrored, and moved by the antenna extension)"""
    return ANTENNA + cfg["size"][0] - x, y


def nid():
    return Q(str(uuid.uuid4()))


# ============================================================================
#                                 Schematic
# ============================================================================

_symcache = {}


def load_symbol(lib_id):
    """The symbol from the KiCad library, with 'extends' resolved, named Lib:Name"""
    if lib_id in _symcache:
        return _symcache[lib_id]
    lib, name = lib_id.split(":")
    path = os.path.join(SYMBOLS, lib + ".kicad_symdir", name + ".kicad_sym")
    tree = parse(open(path, encoding="utf-8").read())
    sym = find(tree, "symbol")
    ext = find(sym, "extends")
    if ext is not None:
        parent = load_symbol(lib + ":" + ext[1])
        own_props = {p[1]: p for p in find_all(sym, "property")}
        flat = ["symbol", Q(lib_id)]
        for item in parent[2:]:
            if isinstance(item, list) and item and item[0] == "property" and item[1] in own_props:
                flat.append(own_props.pop(item[1]))
            elif isinstance(item, list) and item and item[0] == "symbol":
                sub = list(item)
                sub[1] = Q(name + sub[1][len(parent[1].split(":")[1]):])
                flat.append(sub)
            else:
                flat.append(item)
        for prop in own_props.values():  # Properties the parent doesn't have
            first_unit = next(i for i, x in enumerate(flat) if isinstance(x, list) and x[0] == "symbol")
            flat.insert(first_unit, prop)
        sym = flat
    else:
        sym = list(sym)
        sym[1] = Q(lib_id)
    _symcache[lib_id] = sym
    return sym


def symbol_pins(sym):
    """{number: (x, y, rot)} of the pins of unit 1 (and the common unit 0).
    KiCad 10 can stack pins in one: number "[1,15,38,39]"."""
    pins = {}
    for sub in find_all(sym, "symbol"):
        unit = sub[1].rsplit("_", 2)[-2]
        if unit not in ("0", "1"):
            continue
        for pin in find_all(sub, "pin"):
            at = find(pin, "at")
            num = find(pin, "number")[1]
            pins.setdefault(num, (float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0))
    return pins


def pin_numbers(num):
    """The pad numbers of a (maybe stacked) pin number"""
    if num.startswith("[") and num.endswith("]"):
        return [n.strip() for n in num[1:-1].split(",")]
    return [num]


def pin_names(sym):
    """{pad number: pin name}"""
    names = {}
    for sub in find_all(sym, "symbol"):
        for pin in find_all(sub, "pin"):
            name = find(pin, "name")[1]
            for n in pin_numbers(find(pin, "number")[1]):
                names.setdefault(n, name)
    return names


def symbol_extent(sym):
    """Bounding box (x0, y0, x1, y1) of pins and graphics, in symbol coordinates (y up)"""
    xs, ys = [0.0], [0.0]
    for x, y, _ in symbol_pins(sym).values():
        xs.append(x)
        ys.append(y)
    for sub in find_all(sym, "symbol"):
        for node in sub:
            if not isinstance(node, list):
                continue
            for key in ("start", "end", "center", "xy"):
                for pt in find_all(node, key):
                    xs.append(float(pt[1]))
                    ys.append(float(pt[2]))
            pts = find(node, "pts")
            if pts:
                for pt in find_all(pts, "xy"):
                    xs.append(float(pt[1]))
                    ys.append(float(pt[2]))
    return min(xs), min(ys), max(xs), max(ys)


def snap(v, g=2.54):
    return round(v / g) * g


def fmt(v):
    return "%g" % round(v, 4)


def effects(hide=False, justify=None):
    e = ["effects", ["font", ["size", "1.27", "1.27"]]]
    if justify:
        e.append(["justify"] + justify)
    if hide:
        e.append(["hide", "yes"])
    return e


GROUP_TITLES = {
    "power": "Power: CAN4VSCP bus 9-28 V -> 5 V -> 3.3 V",
    "usb": "USB: power and programming",
    "esp32": "ESP32",
    "lcd": "LCD: 4-bit parallel, backlight, contrast",
    "can": "CAN4VSCP: transceiver and terminator",
    "mech": "Mounting holes",
    "flags": "Power flags",
}


def make_schematic(variant, parts, path, project):
    cfg = VARIANTS[variant]
    root_uuid = nid()
    lib_symbols = ["lib_symbols"]
    for lib_id in sorted({p.symbol for p in parts}):
        lib_symbols.append(load_symbol(lib_id))

    items = []
    label_margin = 17.78  # Room for the net labels beside a symbol

    # Place the groups in columns, the symbols of a group in rows
    col_w = 150.0
    x0, y0 = 25.4, 30.48
    cx, cy = x0, y0
    col_max_y = y0
    page_bottom = 0
    order = ["power", "usb", "esp32", "lcd", "can", "mech", "flags"]
    for group in order:
        gparts = [p for p in parts if p.group == group]
        if not gparts:
            continue
        # Measure the group
        boxes = []
        for p in gparts:
            ex = symbol_extent(load_symbol(p.symbol))
            w = (ex[2] - ex[0]) + 2 * label_margin
            h = (ex[3] - ex[1]) + 15.24
            boxes.append((p, ex, w, h))
        # Rows
        rows, row, row_w = [], [], 0
        for b in boxes:
            if row and row_w + b[2] > col_w:
                rows.append(row)
                row, row_w = [], 0
            row.append(b)
            row_w += b[2]
        if row:
            rows.append(row)
        gh = 10.16 + sum(max(b[3] for b in r) for r in rows)
        if cy + gh > 395 and cy > y0:
            cx += col_w + 12.7
            cy = y0
        items.append(["text", Q(GROUP_TITLES[group]), ["exclude_from_sim", "no"], ["at", fmt(snap(cx)), fmt(snap(cy)), "0"],
                      ["effects", ["font", ["size", "2.54", "2.54"], ["bold", "yes"]], ["justify", "left", "bottom"]],
                      ["uuid", nid()]])
        y = cy + 7.62
        for r in rows:
            rh = max(b[3] for b in r)
            x = cx
            for p, ex, w, h in r:
                # Symbol origin so that its box starts at (x + margin, y)
                sx = snap(x + label_margin - ex[0])
                sy = snap(y + 6.35 + ex[3])
                items.extend(place_symbol(p, sx, sy, ex, root_uuid, project))
                x += w
            y += rh
        cy = y + 7.62
        col_max_y = max(col_max_y, cy)
        page_bottom = max(page_bottom, cy)
    page_right = cx + col_w

    paper = "A3" if (page_right < 410 and page_bottom < 287) else ("A2" if (page_right < 584 and page_bottom < 410) else "A1")

    sch = ["kicad_sch", ["version", "20251024"], ["generator", Q("vscp_gen_hardware")], ["generator_version", Q("1.0")],
           ["uuid", root_uuid], ["paper", Q(paper)],
           ["title_block", ["title", Q(cfg["title"] + " - VSCP display node with CAN4VSCP")], ["date", Q(DATE)],
            ["rev", Q(REVISION)], ["company", Q("The VSCP project - vscp-demo-esp32-lcd")],
            ["comment", "1", Q("Generated by hardware/tools/gen_hardware.py from netlist.py: change those, not this file")],
            ["comment", "2", Q("CAN4VSCP RJ-45: 1-3 +9..28 V, 4 CANH, 5 CANL, 6-8 GND. 125 kbit/s")],
            ["comment", "3", Q("MIT license")]],
           lib_symbols]
    sch.extend(items)
    sch.append(["sheet_instances", ["path", Q("/"), ["page", Q("1")]]])
    sch.append(["embedded_fonts", "no"])
    with open(path, "w", encoding="utf-8") as f:
        f.write(dump(sch) + "\n")
    return root_uuid


def place_symbol(p, sx, sy, ex, root_uuid, project):
    """The symbol instance, its wire stubs, labels and no-connect markers"""
    sym = load_symbol(p.symbol)
    out = []
    p.uuid = nid()
    props = {pr[1]: pr for pr in find_all(sym, "property")}
    inst = ["symbol", ["lib_id", Q(p.symbol)], ["at", fmt(sx), fmt(sy), "0"], ["unit", "1"],
            ["exclude_from_sim", "no"], ["in_bom", find(sym, "in_bom")[1] if find(sym, "in_bom") else "yes"],
            ["on_board", "no" if p.ref.startswith("#") else "yes"], ["dnp", "yes" if p.dnp else "no"],
            ["uuid", p.uuid]]
    top = sy - ex[3]
    bottom = sy - ex[1]
    hide_ref = p.ref.startswith("#")
    p.desc_eff = p.desc or (props["Description"][2] if "Description" in props else "")
    p.datasheet = props["Datasheet"][2] if "Datasheet" in props else ""
    p.pin_names = pin_names(sym)
    fields = [
        ("Reference", p.ref, (sx, top - 1.27), hide_ref),
        ("Value", p.value, (sx, bottom + 2.54), False),
        ("Footprint", p.footprint, (sx, sy), True),
        ("Datasheet", props["Datasheet"][2] if "Datasheet" in props else "", (sx, sy), True),
        ("Description", p.desc or (props["Description"][2] if "Description" in props else ""), (sx, sy), True),
    ]
    if p.mpn:
        fields.append(("MPN", p.mpn, (sx, sy), True))
    for name, val, (fx, fy), hide in fields:
        inst.append(["property", Q(name), Q(val), ["at", fmt(fx), fmt(fy), "0"], effects(hide)])
    for num in symbol_pins(sym):
        inst.append(["pin", Q(num), ["uuid", nid()]])
    inst.append(["instances", ["project", Q(project), ["path", Q("/" + root_uuid),
                                                      ["reference", Q(p.ref)], ["unit", "1"]]]])
    out.append(inst)

    # Pins: a short wire outwards and a label with the net name
    done = set()
    for num, (px, py, rot) in symbol_pins(sym).items():
        x, y = sx + px, sy - py  # Symbol y is up, schematic y is down
        net = next((p.pins[n] for n in pin_numbers(num) if n in p.pins), None)
        key = (round(x, 3), round(y, 3))
        if net is None:
            if key not in done:
                out.append(["no_connect", ["at", fmt(x), fmt(y)], ["uuid", nid()]])
                done.add(key)
            continue
        if key in done:
            continue  # Stacked pins (same net) share one label
        done.add(key)
        if p.ref.startswith("#FLG"):
            # Flag: label right on the pin
            out.append(label(net, x, y, 0))
            continue
        # Pin direction 'rot' points from the connection point into the body
        ang = math.radians(rot)
        dx, dy = -math.cos(ang), math.sin(ang)  # Outwards, schematic y down
        ex_, ey_ = x + 2.54 * dx, y + 2.54 * dy
        out.append(["wire", ["pts", ["xy", fmt(x), fmt(y)], ["xy", fmt(ex_), fmt(ey_)]],
                    ["stroke", ["width", "0"], ["type", "default"]], ["uuid", nid()]])
        if abs(dx) > 0.5:
            lang = 0 if dx > 0 else 180
        else:
            lang = 90 if dy < 0 else 270
        out.append(label(net, ex_, ey_, lang))
    return out


def label(net, x, y, angle):
    """A global label: its net name is the text, with no sheet path in front"""
    justify = ["left"] if angle in (0, 90) else ["right"]
    return ["global_label", Q(net), ["shape", "passive"], ["at", fmt(x), fmt(y), str(angle)],
            ["fields_autoplaced", "yes"],
            ["effects", ["font", ["size", "1.27", "1.27"]], ["justify"] + justify], ["uuid", nid()],
            ["property", Q("Intersheetrefs"), Q("${INTERSHEET_REFS}"), ["at", fmt(x), fmt(y), "0"],
             effects(hide=True)]]


# ============================================================================
#                                   Board
# ============================================================================

MM = pcbnew.FromMM


def pt(x, y):
    """Board coordinates (mm from the top left corner) to KiCad"""
    return pcbnew.VECTOR2I(MM(ORIGIN[0] + x), MM(ORIGIN[1] + y))


def un(v, axis):
    return pcbnew.ToMM(v) - ORIGIN[axis]


def layer_box(fp, layers):
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayer() in layers:
            b = g.GetBoundingBox()
            xs += [b.GetLeft(), b.GetRight()]
            ys += [b.GetTop(), b.GetBottom()]
    if not xs:
        for pad in fp.Pads():
            b = pad.GetBoundingBox()
            xs += [b.GetLeft(), b.GetRight()]
            ys += [b.GetTop(), b.GetBottom()]
    return un(min(xs), 0), un(min(ys), 1), un(max(xs), 0), un(max(ys), 1)


def fab_box(fp):
    return layer_box(fp, (pcbnew.F_Fab, pcbnew.B_Fab))


def crt_box(fp):
    b = layer_box(fp, (pcbnew.F_CrtYd, pcbnew.B_CrtYd))
    return b


def pad_pos(fp, num):
    for pad in fp.Pads():
        if pad.GetNumber() == num:
            p = pad.GetPosition()
            return un(p.x, 0), un(p.y, 1)
    raise KeyError(num)


def move_by(fp, dx, dy):
    p = fp.GetPosition()
    fp.SetPosition(pcbnew.VECTOR2I(p.x + MM(dx), p.y + MM(dy)))


class Placer:
    """Places parts without overlaps: fixed parts first, then each small part
    at the free spot nearest to where it should be (next to the pin it
    belongs to)."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.used = []  # (x0, y0, x1, y1, side)
        self.edge = 0.4

    def block(self, box, side="FB"):
        self.used.append((box[0], box[1], box[2], box[3], side))

    def free(self, box, side, gap):
        x0, y0, x1, y1 = box
        if x0 < self.edge or y0 < self.edge or x1 > self.w - self.edge or y1 > self.h - self.edge:
            return False
        for u in self.used:
            if side not in u[4]:
                continue
            if x0 < u[2] + gap and x1 > u[0] - gap and y0 < u[3] + gap and y1 > u[1] - gap:
                return False
        return True

    def place(self, fp, want, rots=(0, 90), side="F", gap=0.25):
        best = None
        for rot in rots:
            fp.SetOrientationDegrees(rot)
            fp.SetPosition(pt(*want))
            b = crt_box(fp)
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            ox, oy = want[0] - cx, want[1] - cy  # Centre the courtyard on want
            step = 0.25
            for ring in range(0, 160):
                found = None
                for dx, dy in spiral(ring):
                    tx, ty = ox + dx * step, oy + dy * step
                    box = (b[0] + tx, b[1] + ty, b[2] + tx, b[3] + ty)
                    if self.free(box, side, gap):
                        found = (tx, ty, box)
                        break
                if found:
                    dist = ring
                    if best is None or dist < best[0]:
                        best = (dist, rot, found)
                    break
        if best is None:
            raise RuntimeError("No room for " + fp.GetReference())
        _, rot, (tx, ty, box) = best
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(pt(*want))
        move_by(fp, tx, ty)
        self.block(box, side)
        return box


def spiral(r):
    if r == 0:
        return [(0, 0)]
    pts = []
    for i in range(-r, r + 1):
        pts += [(i, -r), (i, r)]
    for i in range(-r + 1, r):
        pts += [(-r, i), (r, i)]
    pts.sort(key=lambda d: d[0] * d[0] + d[1] * d[1])
    return pts


def set_field(fp, name, value):
    """Set a footprint field (as the schematic has it), add it if needed"""
    new = not fp.HasField(name)
    fp.SetField(name, value)
    if new:
        fp.GetField(name).SetVisible(False)


def load_fp(fpid):
    lib, name = fpid.split(":")
    fp = pcbnew.FootprintLoad(os.path.join(FOOTPRINTS, lib + ".pretty"), name)
    if fp is None:
        raise RuntimeError("Footprint not found: " + fpid)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def make_board(variant, parts, path, root_uuid):
    cfg = VARIANTS[variant]
    W, H = board_size(cfg)
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(MM(1.6))

    # Nets
    nets = {}
    for p in parts:
        for net in p.pins.values():
            if net not in nets:
                ni = pcbnew.NETINFO_ITEM(board, net)
                board.Add(ni)
                nets[net] = ni

    fps = {}
    for p in parts:
        if not p.footprint:
            continue
        fp = load_fp(p.footprint)
        fp.SetReference(p.ref)
        fp.SetValue(p.value)
        fp.SetPath(pcbnew.KIID_PATH("/" + p.uuid))
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
        fp.Reference().SetTextThickness(MM(0.12))
        fp.Value().SetVisible(False)
        set_field(fp, "Description", p.desc_eff)
        set_field(fp, "Datasheet", p.datasheet)
        if p.mpn:
            set_field(fp, "MPN", p.mpn)
        if p.dnp:
            fp.SetDNP(True)
        for pad in fp.Pads():
            num = pad.GetNumber()
            net = p.pins.get(num)
            if not net and num in p.pin_names:
                # Not connected: the name KiCad gives such a pin's net
                net = "unconnected-(%s-%s-Pad%s)" % (p.ref, p.pin_names[num], num)
                if net not in nets:
                    nets[net] = pcbnew.NETINFO_ITEM(board, net)
                    board.Add(nets[net])
            if net:
                pad.SetNet(nets[net])
        board.Add(fp)
        fps[p.ref] = fp

    pl = Placer(W, H)

    # ---- Fixed parts ------------------------------------------------------
    # Mounting holes
    for i, (hx, hy) in enumerate(cfg["holes"], start=1):
        x, hy = lcd_to_top(cfg, hx, hy)
        fps["H%d" % i].SetPosition(pt(x, hy))
        k = cfg["hole_keep"]
        pl.block((x - k, hy - k, x + k, hy + k))

    # J4, the LCD socket, on the bottom side. Pin 1 at the LCD's pin 1.
    j4 = fps["J4"]
    p1 = lcd_to_top(cfg, *cfg["pin1"])
    j4.SetPosition(pt(*p1))
    j4.Flip(j4.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    for rot in (0, 90, 180, 270):
        j4.SetOrientationDegrees(rot)
        a, b = pad_pos(j4, "1"), pad_pos(j4, "16")
        if b[0] < a[0] - 30 and abs(b[1] - a[1]) < 0.01:
            break
    a = pad_pos(j4, "1")
    move_by(j4, p1[0] - a[0], p1[1] - a[1])
    b = crt_box(j4)
    pl.block(b, "FB")  # Through-hole pins: both sides

    # ESP32 module on the left edge (top view), the antenna pointing out of
    # the board's left edge, beside the LCD. Turn it until the footprint's
    # antenna keep-out area is on the left.
    u3 = fps["U3"]
    for rot in (0, 90, 180, 270):
        u3.SetOrientationDegrees(rot)
        u3.SetPosition(pt(50, 50))
        kz = next(iter(u3.Zones())).GetBoundingBox()
        if pcbnew.ToMM(kz.GetRight()) < pcbnew.ToMM(u3.GetPosition().x) - 5:
            break
    f = fab_box(u3)
    move_by(u3, 0.0 - f[0], H / 2 - (f[1] + f[3]) / 2)
    f = fab_box(u3)
    kz = next(iter(u3.Zones())).GetBoundingBox()
    keep_right = un(kz.GetRight(), 0)
    pl.block((f[0], f[1] - 0.6, f[2] + 0.8, f[3] + 0.6))
    pl.block((0, 0, keep_right + 0.4, H), "FB")  # Antenna keep-out: no parts

    # RJ-45 J1 and J2 on the bottom edge, openings down, right of the module
    x = f[2] + 1.2
    for ref in ("J1", "J2"):
        fp = fps[ref]
        fp.SetPosition(pt(0, 0))
        fb, cb = fab_box(fp), crt_box(fp)
        move_by(fp, x - cb[0], H - fb[3])
        pl.block(crt_box(fp), "FB")
        x = crt_box(fp)[2] + 0.1

    # USB-C next to them
    fp = fps["J3"]
    fp.SetPosition(pt(0, 0))
    fb = fab_box(fp)
    move_by(fp, x + 1.0 - crt_box(fp)[0], H + 0.3 - fb[3])
    cb = crt_box(fp)
    pl.block((cb[0], cb[1], cb[2], H), "F")

    # The button (side push) on the top edge, between the module and J4
    fp = fps["SW2"]
    fp.SetPosition(pt(0, 0))
    fb = fab_box(fp)
    gap_l = max(f[2] + 1.0, lcd_to_top(cfg, *cfg["holes"][1])[0] + cfg["hole_keep"])
    gap_r = crt_box(j4)[0]
    move_by(fp, (gap_l + gap_r) / 2 - (fb[0] + fb[2]) / 2, -0.3 - fb[1])
    cb = crt_box(fp)
    pl.block((cb[0], max(cb[1], 0.5), cb[2], cb[3]), "F")

    # ---- Placed near what they belong to ----------------------------------
    def near(ref, other, pad, dx=0.0, dy=0.0, rots=(0, 90)):
        x, y = pad_pos(fps[other], pad)
        pl.place(fps[ref], (x + dx, y + dy), rots)

    def at(ref, x, y, rots=(0, 90)):
        pl.place(fps[ref], (x, y), rots)

    # Areas (top view):
    #   left        ESP32, below it the USB serial chip
    #   middle top  74HCT245, contrast, backlight (close to J4)
    #   middle      CAN transceiver (above J1/J2)
    #   right       power supply
    mod = fab_box(u3)
    j1 = fab_box(fps["J1"])
    j2 = fab_box(fps["J2"])
    j3 = fab_box(fps["J3"])
    right_x = (j3[0] + W) / 2 + 3

    # Power supply, right side
    at("U1", right_x, H * 0.30, (90, 0))
    near("L1", "U1", "5", 0, 4.5)
    near("C3", "U1", "6", -2.5, 0)
    near("C1", "U1", "3", 3.0, 0, (90, 0))
    near("C2", "U1", "3", 3.0, 2.0)
    near("C4", "L1", "2", 0, 3.0)
    near("C5", "L1", "2", 2.5, 3.0)
    near("D1", "U1", "3", 0, -5.0, (0, 90))
    near("D2", "D1", "2", 0, 3.0, (0, 90))
    near("F1", "D1", "2", -3.0, 0, (90, 0))
    near("D4", "L1", "2", -2.0, 4.0, (90, 0))
    at("U2", right_x - 6, H * 0.62, (0, 90, 180, 270))
    near("C6", "U2", "1", 0, 3.0)
    near("C7", "U2", "3", 0, 3.0)
    near("C8", "U2", "3", 2.0, 3.0)

    # USB
    near("D3", "J3", "A4", 0, -3.5, (90, 0))
    near("R10", "J3", "A5", 0, -3.0, (90,))
    near("R11", "J3", "B5", 0, -3.0, (90,))

    # USB serial below the module (or left of J1 when there is no room)
    at("U4", mod[2] - 6.0, (mod[3] + H) / 2 + 0.3, (90, 0))
    near("C12", "U4", "16", 0, -2.0)
    near("Q1", "U4", "13", 0, 2.5)
    near("Q2", "U4", "14", 0, 2.5)
    near("R3", "Q1", "1", 0, 2.0)
    near("R4", "Q2", "1", 0, 2.0)

    # ESP32 support parts
    near("C10", "U3", "2", 0, -2.0)
    near("C9", "U3", "2", 2.0, -2.0)
    near("R1", "U3", "3", 0, -2.0)
    near("C11", "U3", "3", 2.0, -2.0)
    near("SW1", "U3", "3", 0, -3.0)
    near("R2", "U3", "25", 0, 2.0)
    near("R5", "U3", "24", 0, 2.0)
    near("D5", "R5", "2", 0, 1.5)
    near("R6", "U3", "26", 0, 2.0)
    near("D6", "R6", "2", 0, 1.5)

    # LCD
    jx16, jy = pad_pos(j4, "16")
    jx1, _ = pad_pos(j4, "1")
    at("U5", (jx1 + jx16) / 2 - 3, jy + 7.0, (90, 0))
    near("C13", "U5", "20", 0, -2.0)
    near("RV1", "J4", "3", 0, 6.5, (0, 90))
    near("JP1", "RV1", "2", 0, 4.5, (0, 90))
    near("R9", "JP1", "3", 0, 2.5)
    near("C14", "JP1", "3", 2.5, 2.5)
    near("Q3", "J4", "16", 0, 5.5)
    near("R7", "Q3", "1", -2.5, 0)
    near("R8", "Q3", "1", -2.5, 2.0)
    near("R12", "J4", "15", 0, 5.5, (90, 0))

    # CAN above the RJ-45s
    cx = (j1[0] + j2[2]) / 2
    at("U6", cx, j1[1] - 4.0, (0, 90))
    near("C15", "U6", "3", 0, -2.0)
    near("R13", "U6", "8", 0, -2.0)
    near("D7", "U6", "7", 4.0, 0)
    near("R14", "J2", "4", 3.0, -5.0, (0, 90))
    near("JP2", "J2", "5", 6.0, -6.0, (0, 90))

    # ---- Board outline ---------------------------------------------------
    corners = [(0, 0), (W, 0), (W, H), (0, H)]
    for i in range(4):
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(MM(0.1))
        seg.SetStart(pt(*corners[i]))
        seg.SetEnd(pt(*corners[(i + 1) % 4]))
        board.Add(seg)

    # ---- Texts -------------------------------------------------------------
    def text(s, x, y, size=1.0, layer=pcbnew.F_SilkS, mirror=False):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(s)
        t.SetPosition(pt(x, y))
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
        t.SetTextThickness(MM(size * 0.15))
        if mirror:
            t.SetMirrored(True)
        board.Add(t)

    # On the LCD side, where there is room (mirrored: read from that side)
    bs = pcbnew.B_SilkS
    text("%s rev %s - vscp.org" % (cfg["title"], REVISION), W / 2, H / 2 - 2.0, 1.2, bs, True)
    text("CAN4VSCP RJ-45: 1-3 +9..28 V  4 CANH  5 CANL  6-8 GND", W / 2, H / 2 + 0.5, 0.9, bs, True)
    text("TERM: jumper on JP2 at the ends of the bus", W / 2, H / 2 + 2.3, 0.9, bs, True)
    text("LCD side", W / 2, H - 3.0, 1.0, bs, True)

    # ---- Ground on all four layers -----------------------------------------
    gnd = nets["GND"]
    for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(gnd)
        z.SetLocalClearance(MM(0.25))
        z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetIsFilled(False)
        o = z.Outline()
        o.NewOutline()
        for cx_, cy_ in [(0.3, 0.3), (W - 0.3, 0.3), (W - 0.3, H - 0.3), (0.3, H - 0.3)]:
            p_ = pt(cx_, cy_)
            o.Append(p_.x, p_.y)
        board.Add(z)

    # ---- Positions for the box (hardware/box/gen_box.py) --------------------
    import json

    def boxof(ref, fn=fab_box):
        b = fn(fps[ref])
        return [round(v, 3) for v in b]

    mech = {
        "variant": variant,
        "note": "Board coordinates in mm seen from the top side (parts side), origin top left",
        "board": [W, H],
        "antenna_extension": ANTENNA,
        "lcd_size": list(cfg["size"]),
        "lcd_holes_front": cfg["holes"],
        "holes": [list(lcd_to_top(cfg, *h)) for h in cfg["holes"]],
        "hole_size": "M2.5" if variant == "1602" else "M3",
        "rj45": [boxof("J1"), boxof("J2")],
        "usb": boxof("J3"),
        "button": boxof("SW2"),
        "module": boxof("U3"),
        "lcd_pin1": list(pad_pos(j4, "1")),
    }
    with open(os.path.join(os.path.dirname(path), "mechanical.json"), "w") as f:
        json.dump(mech, f, indent=2)

    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(path, board)
    pcbnew.ExportSpecctraDSN(board, path.replace(".kicad_pcb", ".dsn"))
    dsn_power_class(path.replace(".kicad_pcb", ".dsn"))
    return board


# ============================================================================
#                                  Project
# ============================================================================

ERC_PIN_MAP = [
    [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2],
    [0, 2, 0, 1, 0, 0, 1, 0, 2, 2, 2, 2],
    [0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 2],
    [0, 1, 0, 0, 0, 0, 1, 1, 2, 1, 1, 2],
    [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2],
    [1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 2],
    [0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 2],
    [0, 2, 1, 2, 0, 0, 1, 0, 1, 2, 2, 2],
    [0, 2, 0, 1, 0, 0, 1, 0, 2, 0, 0, 2],
    [0, 2, 1, 1, 0, 0, 1, 0, 2, 0, 0, 2],
    [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2],
]


# Nets that carry current get wider tracks (netclass Power). 0.4 mm carries
# about 1.2 A on the outer layers and still fits into the 0.65 mm pitch pads
# of U5 (TSSOP) with 0.2 mm clearance; the router can not make a track
# narrower where it enters a pad.
POWER_WIDTH = 0.4
EDGE_CLEARANCE = 0.3  # Copper to board edge
POWER_NETS = ["+VBUS_CAN", "VBUS_F", "+VIN", "SW", "+5V_REG", "+5V", "+3V3", "VUSB", "GND", "LCD_A", "LCD_K"]


def dsn_power_class(dsn):
    """Put the power nets in a class of their own in the Specctra file.

    The board is saved without its project, so KiCad writes every net in
    the default class; Freerouting then routes them all 0.2 mm wide."""
    text = open(dsn).read()
    a = text.index("(class kicad_default")
    depth, b = 0, a
    while True:
        if text[b] == "(":
            depth += 1
        elif text[b] == ")":
            depth -= 1
            if depth == 0:
                break
        b += 1
    block = text[a:b + 1]
    c = block.index("(circuit")
    head, tail = block[:c], block[c:]
    import shlex
    names = shlex.split(head[len("(class kicad_default"):])
    keep = [n for n in names if n not in POWER_NETS]
    power = [n for n in names if n in POWER_NETS]

    def q(n):
        return '"%s"' % n if any(ch in n for ch in " ()~{}") else n

    width = int(POWER_WIDTH * 1000)
    new = "(class kicad_default %s\n      %s\n    (class Power %s\n      %s" % (
        " ".join(q(n) for n in keep), tail, " ".join(q(n) for n in power),
        tail.replace("(width 200)", "(width %d)" % width))
    text = text[:a] + new + text[b + 1:]

    # Freerouting keeps tracks 0.2 mm (the clearance) from the board edge,
    # KiCad wants EDGE_CLEARANCE: give the router a smaller rectangle
    import re
    m = re.search(r"\(boundary\s*\(path pcb 0([-\d\s]+)\)", text)
    nums = [int(v) for v in m.group(1).split()]
    xs, ys = nums[0::2], nums[1::2]
    d = int(round((EDGE_CLEARANCE - 0.2) * 1000)) + 10
    x0, x1, y0, y1 = min(xs) + d, max(xs) - d, min(ys) + d, max(ys) - d
    path = "(path pcb 0  %d %d  %d %d  %d %d  %d %d\n            %d %d)" % (
        x1, y0, x0, y0, x0, y1, x1, y1, x1, y0)
    text = text[:m.start()] + "(boundary\n      " + path + text[m.end():]
    open(dsn, "w").write(text)


def make_project(path):
    import json

    pro = {
        "board": {"design_settings": {"rules": {"min_clearance": 0.15, "min_track_width": 0.15,
                                                "min_via_diameter": 0.45, "min_through_hole_diameter": 0.2,
                                                "min_copper_edge_clearance": EDGE_CLEARANCE}}},
        "meta": {"filename": os.path.basename(path), "version": 3},
        # Electrical rules check: the default pin map, except that two power
        # outputs on one net is a warning instead of an error. The CH340C's
        # V3 pin is a power output that its data sheet says to connect to
        # VCC when it runs on 3.3 V, so +3V3 has two.
        "erc": {"pin_map": ERC_PIN_MAP},
        "net_settings": {
            "classes": [
                {"name": "Default", "clearance": 0.15, "track_width": 0.2, "via_diameter": 0.6, "via_drill": 0.3,
                 "diff_pair_width": 0.2, "diff_pair_gap": 0.2, "wire_width": 6, "bus_width": 12,
                 "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
                 "priority": 2147483647},
                {"name": "Power", "clearance": 0.2, "track_width": POWER_WIDTH, "via_diameter": 0.8, "via_drill": 0.4,
                 "diff_pair_width": 0.2, "diff_pair_gap": 0.2, "wire_width": 6, "bus_width": 12,
                 "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
                 "priority": 0},
            ],
            "netclass_patterns": [{"netclass": "Power", "pattern": p} for p in POWER_NETS],
            "meta": {"version": 4},
        },
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pro, f, indent=2)


def main():
    for variant in VARIANTS:
        name = "vscp-lcd-" + variant
        out = os.path.join(ROOT, "kicad", name)
        os.makedirs(out, exist_ok=True)
        parts = netlist.parts(variant)
        root = make_schematic(variant, parts, os.path.join(out, name + ".kicad_sch"), name)
        make_board(variant, parts, os.path.join(out, name + ".kicad_pcb"), root)
        make_project(os.path.join(out, name + ".kicad_pro"))
        print("Wrote", out)


if __name__ == "__main__":
    main()
