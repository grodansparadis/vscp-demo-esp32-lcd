# VSCP ESP32 LCD display demo

**vscp-demo-esp32-lcd** turns an ESP32 and an ordinary character LCD into a
VSCP display. Other devices send VSCP events (a temperature, a door that
opens, an alarm) and the display shows them, the way you describe in a
template.

The data always comes over VSCP. The display is the same idea as
[Pixelix](https://github.com/BlueAndi/Pixelix), on a cheap text display:
screens that change by themselves, rolling text, a clock with big digits,
small pictures and animations, and an alarm screen that blinks.

[![The I2C version](images/schematic-i2c.svg)](images/schematic-i2c.svg)

## What it does

- **Any character LCD**: 8x1 to 40x4 (16x2, 16x4, 20x4, 40x2, 40x4 …), with
  an HD44780-compatible controller or a Winstar WS0010 OLED. The size is a
  setting. Connected over **I2C** (the common PCF8574 backpack) or a
  **4-bit parallel** bus. See [Hardware](hardware.md).
- **Templates**: each screen has up to four rows of text with
  [mustache markers](templates.md#markers): `{{temp}}{{temp.unit}}`,
  `{{time|%H:%M}}`, `{{door}}`, `{{ip}}` … Markers are filled from the
  events that arrive.
- **Variables** take their value from matching events: any measurement (with
  its unit), or any part of any event: a data byte, a 16-bit number, a bit,
  the event type mapped to a text ("Open"/"Closed").
- **Rolling text** for rows longer than the display, **big digits** two
  rows high, **user glyphs** (å ä ö é € ° and your own), **images** of up to
  eight cells and **animations**.
- **Alarms**: an event (for example CLASS1.ALARM *Alarm occurred*) starts an
  alarm screen with the event's details; the backlight and/or the text
  blinks until a clear event, a time out, the button or an acknowledge.
- **Colour** for RGB backlights per screen and alarm, brightness and
  contrast by PWM.
- **CLASS1.DISPLAY** events: show a text, write characters, set the
  backlight and colour, set template parameters.
- **A VSCP node** with a GUID made from the MAC address, registers, a
  decision matrix and an [MDF](vscp-node.md#mdf).
- **Transports**: VSCP tcp/ip link server and client, UDP, multicast,
  MQTT and websockets (ws1/ws2), all over WiFi.
- **Web interface**: a live view of the display, control, hardware setup
  and a [template editor](editor.md) with a preview. The editor also works
  as a file on your computer.

## How it works

```
 sensors, controllers,            ┌──────────────── ESP32 ───────────────┐
 VSCP daemon, MQTT …              │                                      │
   ──── events ────►  transports ─┼─► variables ─► template ─► LCD       │
   (link, UDP, multicast,         │        alarms ─┘    ▲                │
    MQTT, websockets)             │   registers, DM ────┘   web view     │
   ◄─── button events ────────────┼─ button                              │
                                  └──────────────────────────────────────┘
```

1. An event arrives on any transport.
2. Every [variable](templates.md#variables) whose filter matches the event
   takes the value it is set up to take. [Alarms](templates.md#alarms) whose
   filter matches start (or clear).
3. The display task draws the screen shown 25 times a second: it fills in
   the markers, scrolls long rows, animates the images and blinks alarms.
   Only the characters that change are sent to the LCD.
4. The [decision matrix](vscp-node.md#decision-matrix) can change screens,
   turn the display on and off and so on, on any event.

## Limits

| Item | Limit |
| ---- | ----- |
| Display | 8–40 columns, 1–4 rows, at most 160 characters (two controllers for 40x4) |
| Screens | 24, each up to 4 rows |
| Variables | 32 |
| Alarms | 8 |
| Glyphs and images | 16 (an image is up to 8 cells) |
| User glyphs on the display at a time | 8 (a limit of the LCD controllers) |
| Layout | 24 kB of JSON |
| Map entries per variable, frames per image, images per screen | 8, 8, 4 |

!> **80x6 and other large sizes**: HD44780-type controllers address at most
80 characters, and the largest character LCDs (40x4) use two controllers.
There are no 80x6 character LCDs with this interface; for more text use a
graphic display.

## Where to go next

- [Getting started](getting-started.md): build, flash, WiFi, first screen
- [Hardware](hardware.md): schematics and parts
- [Templates](templates.md): the layout reference
- [VSCP node](vscp-node.md): registers, decision matrix and events

[filename](./bottom-copyright.md ':include')
