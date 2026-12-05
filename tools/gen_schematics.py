#!/usr/bin/env python3
"""Draw the schematics of vscp-demo-esp32-lcd as SVG.

    python3 tools/gen_schematics.py      -> docs/images/schematic-i2c.svg
                                            docs/images/schematic-parallel.svg

The pins are the firmware defaults (firmware/main/lcd.c, main.h). If you
change them in the web interface, change the drawing too.
"""
import os

OUT = os.path.join(os.path.dirname(__file__), '..', 'docs', 'images')

STYLE = '''<style>
text{font-family:Helvetica,Arial,sans-serif;font-size:12px;fill:#1b2a33}
.t{font-size:20px;font-weight:bold}.st{font-size:13px;fill:#4a5d66}
.h{font-size:14px;font-weight:bold}.s{font-size:10.5px;fill:#4a5d66}.pn{font-size:10px;fill:#7a8a92}
.b{fill:#f4f8fa;stroke:#1b2a33;stroke-width:1.6}.bm{fill:#fff7e3;stroke:#1b2a33;stroke-width:1.6}
.w{fill:none;stroke:#1565c0;stroke-width:1.6}.p{fill:none;stroke:#c62828;stroke-width:1.6}
.g{fill:none;stroke:#2e7d32;stroke-width:1.6}.c{fill:none;stroke:#1b2a33;stroke-width:1.6}
.o{fill:none;stroke:#6d4c41;stroke-width:1.6;stroke-dasharray:6 4}.dot{fill:#1b2a33}
.note{fill:#fffde7;stroke:#d8c96a;stroke-width:1}
</style>'''


class Svg:
    def __init__(self, w, h, title, subtitle):
        self.w, self.h = w, h
        self.e = [f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
                  f'<text x="24" y="34" class="t">{title}</text>',
                  f'<text x="24" y="54" class="st">{subtitle}</text>']

    def add(self, s):
        self.e.append(s)

    def text(self, x, y, s, cls='', anchor='start'):
        c = f' class="{cls}"' if cls else ''
        self.add(f'<text x="{x}" y="{y}"{c} text-anchor="{anchor}">{s}</text>')

    def wire(self, pts, cls='w'):
        d = 'M' + ' L'.join(f'{x},{y}' for x, y in pts)
        self.add(f'<path d="{d}" class="{cls}"/>')

    def dot(self, x, y):
        self.add(f'<circle cx="{x}" cy="{y}" r="3.2" class="dot"/>')

    def chip(self, x, y, w, title, left=(), right=(), sub='', cls='b', pitch=22, top=34):
        """Box with pins. left/right: lists of (label, pin number or '') or None for a gap.
        Returns a dict label -> (x, y) of the pin ends."""
        n = max(len(left), len(right))
        h = top + n * pitch + 10
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" class="{cls}"/>')
        self.text(x + w / 2, y + 18, title, 'h', 'middle')
        if sub:
            self.text(x + w / 2, y + 31, sub, 's', 'middle')
        pins = {}
        for side, lst in (('l', left), ('r', right)):
            for i, p in enumerate(lst):
                if p is None:
                    continue
                label, num = p
                py = y + top + 8 + i * pitch
                if side == 'l':
                    self.add(f'<line x1="{x - 18}" y1="{py}" x2="{x}" y2="{py}" class="c"/>')
                    self.text(x + 6, py + 4, label)
                    if num != '':
                        self.text(x - 3, py - 3, num, 'pn', 'end')
                    pins[label] = (x - 18, py)
                else:
                    self.add(f'<line x1="{x + w}" y1="{py}" x2="{x + w + 18}" y2="{py}" class="c"/>')
                    self.text(x + w - 6, py + 4, label, anchor='end')
                    if num != '':
                        self.text(x + w + 3, py - 3, num, 'pn')
                    pins[label] = (x + w + 18, py)
        return pins, h

    def res_h(self, x, y, label, length=60, below=False):
        """Horizontal resistor from (x, y) to (x + length, y)."""
        b = (length - 34) / 2
        self.add(f'<line x1="{x}" y1="{y}" x2="{x + b}" y2="{y}" class="c"/>'
                 f'<rect x="{x + b}" y="{y - 6}" width="34" height="12" fill="#fff" class="c"/>'
                 f'<line x1="{x + b + 34}" y1="{y}" x2="{x + length}" y2="{y}" class="c"/>')
        self.text(x + length / 2, y + 20 if below else y - 10, label, 's', 'middle')

    def res_v(self, x, y, label, length=60, side='r'):
        b = (length - 34) / 2
        self.add(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + b}" class="c"/>'
                 f'<rect x="{x - 6}" y="{y + b}" width="12" height="34" fill="#fff" class="c"/>'
                 f'<line x1="{x}" y1="{y + b + 34}" x2="{x}" y2="{y + length}" class="c"/>')
        if side == 'r':
            self.text(x + 10, y + length / 2 + 4, label, 's')
        else:
            self.text(x - 13, y + length / 2 + 4, label, 's', 'end')

    def cap_v(self, x, y, label, length=40):
        m = y + length / 2
        self.add(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{m - 4}" class="c"/>'
                 f'<line x1="{x - 10}" y1="{m - 4}" x2="{x + 10}" y2="{m - 4}" class="c"/>'
                 f'<line x1="{x - 10}" y1="{m + 4}" x2="{x + 10}" y2="{m + 4}" class="c"/>'
                 f'<line x1="{x}" y1="{m + 4}" x2="{x}" y2="{y + length}" class="c"/>')
        self.text(x + 14, m + 4, label, 's')

    def led_v(self, x, y, label, length=44):
        """LED pointing down from (x, y)."""
        t = y + (length - 16) / 2
        self.add(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{t}" class="c"/>'
                 f'<path d="M{x - 8},{t} L{x + 8},{t} L{x},{t + 14} Z" fill="#fff" class="c"/>'
                 f'<line x1="{x - 8}" y1="{t + 14}" x2="{x + 8}" y2="{t + 14}" class="c"/>'
                 f'<line x1="{x}" y1="{t + 14}" x2="{x}" y2="{y + length}" class="c"/>'
                 f'<path d="M{x + 10},{t + 2} l8,-6 M{x + 13},{t + 8} l8,-6" class="c"/>')
        if label:
            self.text(x + 14, t + 24, label, 's')

    def gnd(self, x, y):
        self.add(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + 8}" class="g"/>'
                 f'<line x1="{x - 9}" y1="{y + 8}" x2="{x + 9}" y2="{y + 8}" class="g"/>'
                 f'<line x1="{x - 5}" y1="{y + 12}" x2="{x + 5}" y2="{y + 12}" class="g"/>'
                 f'<line x1="{x - 2}" y1="{y + 16}" x2="{x + 2}" y2="{y + 16}" class="g"/>')

    def rail(self, x, y, label, cls='p'):
        self.add(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y - 10}" class="{cls}"/>'
                 f'<line x1="{x - 8}" y1="{y - 10}" x2="{x + 8}" y2="{y - 10}" class="{cls}"/>')
        self.text(x, y - 15, label, 's', 'middle')

    def nmos(self, x, y, label, gate_left=True):
        """N-MOSFET, drain at (x, y), source at (x, y + 50), gate at (x - 30, y + 25)."""
        self.add(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + 14}" class="c"/>'
                 f'<line x1="{x}" y1="{y + 14}" x2="{x - 12}" y2="{y + 14}" class="c"/>'
                 f'<line x1="{x}" y1="{y + 36}" x2="{x - 12}" y2="{y + 36}" class="c"/>'
                 f'<line x1="{x}" y1="{y + 36}" x2="{x}" y2="{y + 50}" class="c"/>'
                 f'<line x1="{x - 12}" y1="{y + 10}" x2="{x - 12}" y2="{y + 40}" class="c"/>'
                 f'<line x1="{x - 17}" y1="{y + 12}" x2="{x - 17}" y2="{y + 38}" class="c"/>'
                 f'<line x1="{x - 17}" y1="{y + 25}" x2="{x - 30}" y2="{y + 25}" class="c"/>'
                 f'<path d="M{x - 12},{y + 25} l6,-4 l0,8 Z" class="dot"/>'
                 f'<line x1="{x - 12}" y1="{y + 25}" x2="{x}" y2="{y + 25}" class="c"/>'
                 f'<line x1="{x}" y1="{y + 25}" x2="{x}" y2="{y + 36}" class="c"/>')
        self.text(x + 8, y + 29, label, 's')

    def button(self, x, y, label):
        """Push button from (x, y) to (x + 50, y)."""
        self.add(f'<line x1="{x}" y1="{y}" x2="{x + 14}" y2="{y}" class="c"/>'
                 f'<circle cx="{x + 16}" cy="{y}" r="2" fill="#fff" class="c"/>'
                 f'<circle cx="{x + 34}" cy="{y}" r="2" fill="#fff" class="c"/>'
                 f'<line x1="{x + 36}" y1="{y}" x2="{x + 50}" y2="{y}" class="c"/>'
                 f'<line x1="{x + 12}" y1="{y - 9}" x2="{x + 38}" y2="{y - 9}" class="c"/>'
                 f'<line x1="{x + 25}" y1="{y - 9}" x2="{x + 25}" y2="{y - 17}" class="c"/>')
        self.text(x + 25, y - 21, label, 's', 'middle')

    def note(self, x, y, w, lines):
        h = 14 + 16 * len(lines)
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" class="note"/>')
        for i, s in enumerate(lines):
            self.text(x + 10, y + 20 + i * 16, s, 's')

    def save(self, name):
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                    f'viewBox="0 0 {self.w} {self.h}">\n{STYLE}\n' + '\n'.join(self.e) + '\n</svg>\n')


def esp32(s, x, right):
    """The DevKit with the BOOT button and the two indicator LEDs on the left side."""
    left = [None, None, None, ('GPIO0', ''), ('GPIO2', ''), ('GPIO4', '')]
    pins, h = s.chip(x, 110, 190, 'ESP32 DevKit', sub='ESP32-WROOM-32 (-D0WD)', left=left, right=right)
    s.text(x + 95, 110 + h + 16, 'USB 5 V → VIN', 's', 'middle')
    # BOOT button (on the DevKit) GPIO0 -> GND
    bx, by = pins['GPIO0']
    s.wire([(bx, by), (bx - 22, by)], 'c')
    s.button(bx - 72, by, 'BOOT (on the board)')
    s.wire([(bx - 72, by), (100, by)], 'c')
    s.gnd(100, by)
    # Indicators
    for name, lx, rl, dl in (('GPIO2', 130, 'R5 330 Ω', 'D1 Wi-Fi (blue, on the board)'),
                             ('GPIO4', 215, 'R6 330 Ω', 'D2 status (green)')):
        px, py = pins[name]
        s.wire([(px, py), (lx, py)])
        s.res_v(lx, py, rl, 60, 'l')
        s.led_v(lx, py + 60, '', 44)
        s.gnd(lx, py + 104)
        s.text(lx, py + 140, dl, 's', 'middle')
    return pins, h


def i2c():
    s = Svg(1250, 720, 'vscp-demo-esp32-lcd — I2C display (PCF8574 backpack)',
            'Character LCD 8x1 … 40x4 (HD44780 / KS0066 / ST7066, or WS0010 OLED) on the common "I2C LCD" backpack. '
            'Firmware defaults.')
    esp, eh = esp32(s, 280, [('VIN', ''), ('3V3', ''), ('GND', ''), None, ('GPIO21 SDA', ''), ('GPIO22 SCL', '')])
    s.wire([esp['VIN'], (510, esp['VIN'][1])], 'p')
    s.rail(510, esp['VIN'][1], '+5 V')
    s.wire([esp['3V3'], (545, esp['3V3'][1])], 'p')
    s.rail(545, esp['3V3'][1], '3V3')
    s.wire([esp['GND'], (510, esp['GND'][1])], 'g')
    s.gnd(510, esp['GND'][1])

    # Level shifter: two BSS138 channels, LV node x=640, FET x=690, HV node x=740
    s.add('<rect x="600" y="140" width="190" height="335" rx="8" fill="none" stroke="#9aa9b0" stroke-dasharray="5 4"/>')
    s.text(695, 448, 'Level shifter 3.3 V ↔ 5 V', 's', 'middle')
    s.text(695, 462, '(or a ready BSS138 module)', 's', 'middle')
    lv, q, hv = 640, 690, 740
    sx, sy = esp['GPIO21 SDA']
    cx, cy = esp['GPIO22 SCL']
    s.wire([(sx, sy), (lv, sy)])
    s.wire([(cx, cy), (580, cy), (580, 400), (lv, 400)])
    for i, y in enumerate((sy, 400)):
        top = y - 70
        s.rail(lv, top, '3V3')
        s.res_v(lv, top, f'R{2 * i + 1} 10 kΩ', 70, 'l')
        s.rail(hv, top, '+5 V')
        s.res_v(hv, top, f'R{2 * i + 2} 10 kΩ', 70)
        s.rail(q, top + 22, '3V3')
        s.wire([(q, top + 22), (q, y - 14)], 'p')
        # N-MOSFET drawn sideways: source (left) to LV, drain (right) to HV, gate up
        s.add(f'<line x1="{lv}" y1="{y}" x2="{q - 14}" y2="{y}" class="c"/>'
              f'<line x1="{q + 14}" y1="{y}" x2="{hv}" y2="{y}" class="c"/>'
              f'<line x1="{q - 14}" y1="{y}" x2="{q - 14}" y2="{y - 9}" class="c"/>'
              f'<line x1="{q + 14}" y1="{y}" x2="{q + 14}" y2="{y - 9}" class="c"/>'
              f'<line x1="{q - 18}" y1="{y - 9}" x2="{q + 18}" y2="{y - 9}" class="c"/>'
              f'<line x1="{q - 18}" y1="{y - 14}" x2="{q + 18}" y2="{y - 14}" class="c"/>'
              f'<path d="M{q - 10},{y - 9} l4,5 l4,-5 Z" class="dot"/>')
        s.text(q, y + 18, f'Q{i + 1} BSS138', 's', 'middle')
        s.dot(lv, y)
        s.dot(hv, y)

    bp, bh = s.chip(890, 198, 190, 'I2C backpack', sub='PCF8574(A), 0x27 (0x3F)',
                    left=[('SDA', ''), ('SCL', '')], right=[('VCC', ''), ('GND', '')], cls='bm')
    s.wire([(hv, sy), bp['SDA']])
    s.wire([(hv, 400), (850, 400), (850, bp['SCL'][1]), bp['SCL']])
    s.wire([bp['VCC'], (1120, bp['VCC'][1])], 'p')
    s.rail(1120, bp['VCC'][1], '+5 V')
    s.wire([bp['GND'], (1135, bp['GND'][1])], 'g')
    s.gnd(1135, bp['GND'][1])
    s.add(f'<line x1="985" y1="{198 + bh}" x2="985" y2="360" stroke="#1b2a33" stroke-width="5"/>')
    s.text(995, 340, '16-pin header (LCD pins 1–16)', 's')
    s.chip(890, 360, 190, 'LCD module', sub='16x2 … 40x4, 5 V', cls='bm', top=34)
    s.note(890, 430, 330, ['PCF8574 → LCD (default map, can be changed)', 'P0 → RS (4)   P1 → RW (5)   P2 → E (6)',
                           'P3 → backlight transistor', 'P4–P7 → D4–D7 (11–14)',
                           '40x4: E2 on a free bit, set in the web interface',
                           'Trimmer on the backpack: contrast'])

    s.note(40, 560, 1170, [
        'Notes',
        '• The backpack has 4.7–10 kΩ pull-ups to 5 V on SDA/SCL and the ESP32 is not 5 V tolerant: use the level shifter '
        '(or a 3.3 V LCD and backpack on 3V3, no shifter).',
        '• Address 0x27 (PCF8574T) or 0x3F (PCF8574AT); the A0–A2 jumpers change it. Set it in Configuration → Display '
        'hardware. I2C runs at 100 kHz (400 kHz with short wires).',
        '• BOOT button: acknowledges an alarm or removes a message, else click = next screen, double click = previous. '
        'Also sends CLASS1.INFORMATION Button.',
        '• GPIO numbers are the firmware defaults; any free GPIO can be used (set in the web interface).'])
    s.save('schematic-i2c.svg')


def parallel():
    s = Svg(1290, 800, 'vscp-demo-esp32-lcd — parallel display (4-bit, write only)',
            'HD44780-compatible LCD on six GPIOs through a 74HCT245 (3.3 V → 5 V levels). RW is tied to GND. '
            'Firmware defaults; dashed parts are an option.')
    right = [('VIN', ''), None, ('GND', ''), None, ('GPIO13 RS', ''), ('GPIO14 E', ''), ('GPIO25 D4', ''),
             ('GPIO26 D5', ''), ('GPIO32 D6', ''), ('GPIO33 D7', ''), None, ('GPIO16 BL', ''), ('GPIO27 V0', '')]
    esp, eh = esp32(s, 280, right)
    s.wire([esp['VIN'], (510, esp['VIN'][1])], 'p')
    s.rail(510, esp['VIN'][1], '+5 V')
    s.wire([esp['GND'], (510, esp['GND'][1])], 'g')
    s.gnd(510, esp['GND'][1])

    buf, bh = s.chip(620, 176, 150, 'U1 74HCT245', sub='buffer, VCC 5 V',
                     left=[('DIR', '1'), ('A1', '2'), ('A2', '3'), ('A3', '4'), ('A4', '5'), ('A5', '6'), ('A6', '7'),
                           ('A7', '8'), ('A8', '9'), ('GND', '10')],
                     right=[('OE', '19'), ('B1', '18'), ('B2', '17'), ('B3', '16'), ('B4', '15'), ('B5', '14'),
                            ('B6', '13'), ('B7', '12'), ('B8', '11'), ('VCC', '20')], cls='bm')
    s.wire([buf['DIR'], (585, buf['DIR'][1])], 'p')
    s.rail(585, buf['DIR'][1], '+5 V')
    s.wire([buf['A7'], (585, buf['A7'][1]), (585, buf['GND'][1]), buf['GND']], 'g')
    s.wire([buf['A8'], (585, buf['A8'][1])], 'g')
    s.dot(585, buf['A8'][1])
    s.dot(585, buf['GND'][1])
    s.gnd(585, buf['GND'][1])
    s.wire([buf['OE'], (805, buf['OE'][1])], 'g')
    s.gnd(805, buf['OE'][1])
    vx, vy = buf['VCC']
    s.wire([(vx, vy), (870, vy)], 'p')
    s.rail(870, vy, '+5 V')
    s.dot(840, vy)
    s.cap_v(840, vy, 'C1 100 nF', 40)
    s.gnd(840, vy + 40)
    for b in ('B7', 'B8'):
        x, y = buf[b]
        s.text(x + 4, y + 4, 'nc', 's')

    sig = [('GPIO13 RS', 'A1', 'B1'), ('GPIO14 E', 'A2', 'B2'), ('GPIO25 D4', 'A3', 'B3'), ('GPIO26 D5', 'A4', 'B4'),
           ('GPIO32 D6', 'A5', 'B5'), ('GPIO33 D7', 'A6', 'B6')]
    lcd, lh = s.chip(930, 198, 170, 'LCD module', sub='HD44780, 16x2 … 40x4, 5 V',
                     left=[('RS', '4'), ('E', '6'), ('D4', '11'), ('D5', '12'), ('D6', '13'), ('D7', '14')],
                     right=[('VDD', '2'), None, ('VSS', '1'), ('RW', '5'), None, ('V0', '3'), None, ('A', '15'),
                            ('K', '16')], cls='bm')
    for g, a, b in sig:
        s.wire([esp[g], buf[a]])
        s.wire([buf[b], lcd[{'B1': 'RS', 'B2': 'E', 'B3': 'D4', 'B4': 'D5', 'B5': 'D6', 'B6': 'D7'}[b]]])
    s.text(1015, 198 + lh + 16, 'D0–D3 (7–10) open', 's', 'middle')
    x, y = lcd['VDD']
    s.wire([(x, y), (1140, y)], 'p')
    s.rail(1140, y, '+5 V')
    x, y1 = lcd['VSS']
    _, y2 = lcd['RW']
    s.wire([(x, y1), (1140, y1), (1140, y2), (x, y2)], 'g')
    s.dot(1140, y2)
    s.gnd(1140, y2)

    # Contrast trimmer RV1 at x=1230
    x, y = lcd['V0']
    px = 1230
    s.wire([(x, y), (px - 14, y)], 'c')
    s.add(f'<path d="M{px - 14},{y} l8,-4 l0,8 Z" class="dot"/>')
    s.rail(px, y - 40, '+5 V')
    s.res_v(px, y - 40, '', 80)
    s.gnd(px, y + 40)
    s.text(px + 12, y + 4, 'RV1', 's')
    s.text(px + 12, y + 18, '10 kΩ', 's')

    # Backlight: A to +5 V through R1, K switched by Q1
    x, y = lcd['A']
    s.res_h(x, y, 'R1 0–47 Ω', 50, below=True)
    s.wire([(x + 50, y), (1160, y)], 'p')
    s.rail(1160, y, '+5 V')
    x, y = lcd['K']
    s.wire([(x, y), (1130, y), (1130, 470)], 'c')
    s.nmos(1130, 470, 'Q1 AO3400')
    s.gnd(1130, 520)
    gx, gy = esp['GPIO16 BL']
    s.wire([(gx, gy), (540, gy), (540, 600), (1000, 600), (1000, 495), (1040, 495)])
    s.res_h(1040, 495, 'R2 100 Ω', 60)
    s.wire([(1020, 495), (1020, 505)], 'c')
    s.dot(1020, 495)
    s.res_v(1020, 505, 'R3 100 kΩ', 44, 'l')
    s.gnd(1020, 549)

    # Option: PWM contrast GPIO27 -> R4 -> V0, C2 to GND
    ox, oy = esp['GPIO27 V0']
    s.wire([(ox, oy), (520, oy), (520, 640), (1000, 640)], 'o')
    s.res_h(1000, 640, 'R4 1 kΩ', 60)
    s.wire([(1060, 640), (1200, 640), (1200, lcd['V0'][1])], 'o')
    s.dot(1200, lcd['V0'][1])
    s.dot(1100, 640)
    s.cap_v(1100, 640, 'C2 10 µF', 40)
    s.gnd(1100, 680)
    s.text(640, 632, 'Option: PWM contrast (set the contrast GPIO; leave out RV1)', 's')
    s.text(640, 592, 'Backlight on/off or PWM dimming', 's')

    s.note(40, 715, 1220, [
        'Notes: U1 gives 5 V levels to a 5 V LCD; a 3.3 V LCD can be connected directly (no U1). RGB backlight: common '
        'anode to +5 V and one Q1/R2/R3 per colour on GPIO16 (red), GPIO17 (green), GPIO18 (blue).',
        '40x4 LCDs have a second enable (E2): connect it from a free GPIO through A7/B7 of U1 and set it in the web '
        'interface. GPIO numbers are the firmware defaults and can be changed there.'])
    s.save('schematic-parallel.svg')


if __name__ == '__main__':
    i2c()
    parallel()
    print('Wrote', os.path.abspath(OUT))
