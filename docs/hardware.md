# Hardware

An ESP32 board, a character LCD and a few parts. The LCD is connected in one
of two ways:

- **I2C**: the common "I2C LCD" backpack with a PCF8574. Four wires, and
  the backpack has the contrast trimmer and the backlight transistor.
- **Parallel**: six GPIOs, 4-bit mode, write only. Faster, and gives
  PWM/RGB backlight and PWM contrast.

There is also a ready [board with CAN4VSCP and a box](board.md) for 16x2
and 20x4 LCDs.

All pins are settings (**Configuration → Display hardware**); the
schematics show the defaults. The firmware runs without a display too
(interface *None*): the web interface shows what the display would show.

## Displays

| Type | Sizes | Notes |
| ---- | ----- | ----- |
| HD44780 and compatibles (KS0066, ST7066, SPLC780, Winstar WH…) | 8x1 … 40x2, 16x4, 20x4 | The usual character LCD, 5 V or 3.3 V |
| 40x4 | 40x4 | Two controllers: a second enable (E2) |
| Winstar WS0010 OLED (WEH…) | 16x2, 20x4 … | Same bus; four built in font tables |
| 16x1 "split" modules | 16x1 | Internally 8x2: set the size 8x2 (the second half of the row is row 1) |

The size is set as columns and rows: 8–40 columns, 1–4 rows. Odd modules
get their DDRAM row addresses set by hand.

!> There are no 80x6 (or larger) character LCDs with this controller: an
HD44780 addresses 80 characters, and the biggest modules use two of them
(40x4). For more text, use a graphic display.

The **row addresses** (DDRAM address of each row) are standard for 1, 2 and
4 rows; set them by hand only for odd modules.

The **character ROM** decides which characters exist besides ASCII. Most
displays have **A00** (Japanese); European versions have **A02**. Look at
the letters on the controller (…A00 / …A02), or set *raw*, send the text
`äöü°` and see what appears. Missing characters are drawn with user
glyphs (see [Characters](templates.md#characters)).

## I2C

[![I2C schematic](images/schematic-i2c.svg)](images/schematic-i2c.svg)

| ESP32 | Level shifter | Backpack | |
| ----- | ------------- | -------- | - |
| VIN (5 V) | HV | VCC | 5 V from USB |
| 3V3 | LV, gates of Q1 and Q2 | | |
| GND | GND | GND | |
| GPIO21 | LV1 | → HV1 → SDA | I2C data |
| GPIO22 | LV2 | → HV2 → SCL | I2C clock |

The backpack's default bit map is RS P0, RW P1, E P2, backlight P3, D4–D7
P4–P7. Some backpacks use another map (for example D4–D7 on P0–P3); it can
be changed on the hardware page. The address is 0x27 (PCF8574T) or 0x3F
(PCF8574AT), less if the A0–A2 jumpers are closed.

!> Most backpacks have pull-ups to 5 V on SDA and SCL. The ESP32's pins are
**not 5 V tolerant**: use the level shifter (a ready 4-channel BSS138 board
works), or remove the backpack pull-ups and use a 3.3 V LCD on 3V3.

## Parallel

[![Parallel schematic](images/schematic-parallel.svg)](images/schematic-parallel.svg)

| ESP32 | 74HCT245 | LCD | |
| ----- | -------- | --- | - |
| GPIO13 | A1 → B1 | 4 RS | Register select |
| GPIO14 | A2 → B2 | 6 E | Enable |
| GPIO25 | A3 → B3 | 11 D4 | |
| GPIO26 | A4 → B4 | 12 D5 | |
| GPIO32 | A5 → B5 | 13 D6 | |
| GPIO33 | A6 → B6 | 14 D7 | |
| | | 5 RW → GND | Write only |
| | | 7–10 D0–D3 | Not connected |
| | | 3 V0 | Contrast: RV1 10 kΩ trimmer, or PWM (option) |
| GPIO16 | | 16 K through Q1 | Backlight (on/off or PWM) |
| GPIO27 | | (option) R4/C2 → V0 | PWM contrast |
| (free GPIO) | A7 → B7 | E2 | Second enable of a 40x4 |

The 74HCT245 has TTL inputs, so 3.3 V from the ESP32 is a valid high, and
drives the LCD with 5 V levels. With a 3.3 V LCD, leave it out and connect
the GPIOs directly.

**RGB backlight**: modules with an RGB backlight have a common anode and
three cathodes. Use one Q1/R2/R3 for each colour, on GPIO16 (red), GPIO17
(green) and GPIO18 (blue), and choose *RGB* on the hardware page. The colour
is set by the screens and alarms of the layout and by registers 7–9.

## Common

| Part | GPIO | Use |
| ---- | ---- | --- |
| BOOT button | GPIO0 | On the DevKit. Acknowledges alarms and removes messages; otherwise a click shows the next screen, a double click the previous one. Sends CLASS1.INFORMATION *Button* |
| D1 Wi-Fi LED | GPIO2 | On most DevKits. Shows the WiFi state |
| D2 status LED | GPIO4 | Activity |

GPIOs to avoid for the display: 0, 2, 5, 12, 15 (strapping pins), 1 and 3
(serial), 6–11 (flash), 34–39 (input only).

## Parts

| Ref | Part | Note |
| --- | ---- | ---- |
| | ESP32 DevKit (ESP32-WROOM-32, 4 MB flash) | Any ESP32 board with 4 MB |
| | Character LCD, HD44780 compatible | 16x2 to 40x4 |
| **I2C** | | |
| | PCF8574 I2C LCD backpack | Often sold soldered to the LCD |
| Q1, Q2 | BSS138 N-MOSFET (SOT-23) | Or a BSS138 level shifter module |
| R1–R4 | 10 kΩ | |
| **Parallel** | | |
| U1 | 74HCT245 | 74AHCT245 also works |
| C1 | 100 nF | Next to U1 |
| RV1 | 10 kΩ trimmer | Contrast |
| R1 | 0–47 Ω | Backlight current, if the LCD has no resistor (check its data sheet) |
| Q1 | AO3400 (or 2N7002 for < 200 mA) | One per colour for RGB |
| R2 | 100 Ω | Gate |
| R3 | 100 kΩ | Gate pull-down |
| R4, C2 | 1 kΩ, 10 µF | Option: PWM contrast |
| **Both** | | |
| R5, R6 | 330 Ω | LEDs |
| D1, D2 | LED 3 mm | D1 is on most DevKits |

Schematics are drawn by `tools/gen_schematics.py`; change and run it to
update them.

[filename](./bottom-copyright.md ':include')
