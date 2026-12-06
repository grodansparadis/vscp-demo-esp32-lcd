# The VSCP LCD board and box

A circuit board that goes on the back of a standard character LCD, with an
ESP32, a CAN4VSCP interface and its own power supply, and a 3D printed box
for it. There are two variants, one for each common LCD size:

| Board | LCD | Board size | Box (outside) | Mounting |
| ----- | --- | ---------- | ------------- | -------- |
| `vscp-lcd-1602` | 16x2, 80 x 36 mm | 88 x 36 mm | 93 x 42 x 42 mm | M2.5 |
| `vscp-lcd-2004` | 20x4, 98 x 60 mm | 106 x 60 mm | 111 x 66 x 42 mm | M3 |

The board has the same holes as the LCD and is 8 mm wider, on the side of
the ESP32's antenna, so the antenna is not behind the LCD's metal.

![The 16x2 board, parts side](images/vscp-lcd-1602-top.png)

!> **Status: routed, not yet built.** Both boards are routed (four
layers, the inner two ground planes, power tracks 0.4 mm) and pass the
electrical and design rules checks with no errors. No board has been made
and tested yet: check the design yourself before you order. The Gerber
files to order with are `hardware/kicad/<board>/<board>-gerbers.zip`.

## What is on it

- **ESP32-WROOM-32E** (4 MB flash), with the antenna past the board's edge.
- **CAN4VSCP**: an SN65HVD230 transceiver on GPIO23 (TX) and GPIO19 (RX),
  ESD protection (NUP2105L) and a 120 Ω terminator that is on with a jumper
  (JP2). Two RJ-45 jacks, so the bus goes in and out (daisy chain).
- **Power from the bus**: 9–28 V on the RJ-45s (pins 1–3) → polyfuse,
  reverse polarity diode and TVS → 5 V buck converter (AP63205) → 3.3 V
  LDO for the ESP32. Or 5 V from USB-C; the two are ORed with diodes, so
  both can be connected.
- **USB-C** with a CH340C and auto reset: flash and see the log with
  `idf.py flash monitor`, no buttons needed.
- **The LCD**, 4-bit parallel at 5 V through a 74HCT245: RS GPIO13,
  E GPIO14, D4–D7 GPIO25/26/32/33. Backlight on/off and dimming (GPIO16
  and a MOSFET), contrast with a trimmer or by PWM (GPIO27, solder jumper
  JP1). These are the firmware's [default parallel pins](hardware.md#parallel).
- **A button** on the top edge (side push, pressed through the box) on
  GPIO0: the display's button, and BOOT when held at reset.
- Two LEDs: Wi-Fi (GPIO2) and status (GPIO4), and a reset button.

The LCD sits on a 16 pin socket on the back of the board: the LCD's pin
header plugs into it. Four screws hold the stack together.

### The RJ-45 pins (CAN4VSCP)

| Pin | Signal |
| --- | ------ |
| 1, 2, 3 | +9…28 V |
| 4 | CANH |
| 5 | CANL |
| 6, 7, 8 | GND |

The bus is 125 kbit/s. Put the terminator jumper (JP2) only on the two
nodes at the ends of the bus.

## CAN4VSCP in the firmware

With a CAN transceiver the display is also a node on a CAN4VSCP bus: it
shows the events on the bus and answers on it like any other Level I node.
It needs no network for that; Wi-Fi and the other transports still work at
the same time.

**Configuration → CAN4VSCP** in the web interface:

| Setting | Default | |
| ------- | ------- | - |
| Mode | Auto | *Off*: no CAN. *On*: always. *Auto*: on if a transceiver is found at start (the RX pin is high) |
| TX pin | GPIO23 | To the transceiver's D (TXD) |
| RX pin | GPIO19 | From the transceiver's R (RXD) |

Changes are used after a restart. The information page shows if CAN is on,
the bus state and counters (frames in and out, errors).

On the bus the node is a **Level I node**, known by a one byte nickname
instead of its GUID. The first time it finds a free nickname by itself
(nickname discovery) and keeps it; it keeps it also when the node is reset
to defaults. The registers, decision matrix and display are the same on the
bus as on the network ([VSCP node](vscp-node.md)): a register written from
the bus is the same register as on tcp/ip.

Events from the bus go to the display and the node; they are not passed on
to the network transports, nor network events to the bus. The node's own
events (the button, heartbeats) are sent on both.

Any ESP32 board can have CAN: connect an SN65HVD230 module (3.3 V) to the
two pins and set the mode to *On* or *Auto*.

## The box

A two part box for the wall or the desk, made to be 3D printed:

![The 16x2 box](images/box-1602.png)

- **Front**: the LCD window (bevelled), bosses for the four screws, a
  tab in the top wall that presses the board's button, openings for the
  RJ-45s and USB-C in the bottom wall.
- **Back cover**: two screws into the side walls, two keyholes for a wall,
  vent slots.
- **Desk stand**: the box hangs on its two pegs (the same keyholes),
  leaning back 15°, high enough for the cables under it.

Print the front with the window face down (no supports), the cover and the
stand flat. PETG or PLA, 0.2 mm layers, three walls.

Assembly: plug the LCD into the board's socket with spacers (11 mm) between
them; put the stack in the front, LCD first; screw it to the bosses from
the back (M2.5 or M3 self-tapping, about 25 mm); close the cover with two
M2.5 x 8 mm self-tapping screws.

?> The box is made for LCD modules with a 9.5 mm high frame (the usual
ones). Measure yours and change `frame_h` in `hardware/box/gen_box.py` if
it is higher.

## Files

| Folder | What |
| ------ | ---- |
| `hardware/kicad/vscp-lcd-1602`, `-2004` | KiCad 10 projects: schematic, board, PDF, BOM, part positions, ERC/DRC reports, Gerbers (`gerbers/` and a zip), the Specctra files for the router (`.dsn` in, `.ses` out) |
| `hardware/box/vscp-lcd-1602`, `-2004` | The box: STEP (to change it in CAD) and STL (to print) |
| `hardware/tools/netlist.py` | The circuit: every part, value and connection |
| `hardware/tools/gen_hardware.py` | Makes the KiCad projects from `netlist.py` |
| `hardware/tools/import_ses.py` | Puts the router's tracks on the board |
| `hardware/tools/export.sh` | PDF, BOM, pictures, reports, Gerbers |
| `hardware/box/gen_box.py` | Makes the box (FreeCAD) from the board's `mechanical.json` |

The designs are made by scripts, so a change is made once for both sizes:
change `netlist.py` (the circuit) or `gen_hardware.py` (placement, board),
then run

```bash
# KiCad 10 AppImage: ./kicad.AppImage --appimage-mount prints its folder, $K
$K/bin/python3.11 hardware/tools/gen_hardware.py
# Route with Freerouting: freerouting-cli from the
# freerouting-cli-<version>-linux-x64.tar.gz of its GitHub releases
for b in vscp-lcd-1602 vscp-lcd-2004; do
  d=hardware/kicad/$b
  freerouting-cli -de $d/$b.dsn -do $d/$b.ses -mp 100
  $K/bin/python3.11 hardware/tools/import_ses.py $d/$b.kicad_pcb $d/$b.ses
done
hardware/tools/export.sh $K/bin/kicad-cli
freecadcmd -c "exec(open('hardware/box/gen_box.py').read())"
python3 hardware/box/render_box.py
```

!> Running `gen_hardware.py` again makes the boards anew, without
tracks: route them again as above. Tracks changed by hand in KiCad are lost
then; after hand work, change the board in KiCad only.

Schematics: [16x2](images/vscp-lcd-1602-schematic.svg ':ignore'),
[20x4](images/vscp-lcd-2004-schematic.svg ':ignore').

[filename](./bottom-copyright.md ':include')
