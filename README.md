# vscp-demo-esp32-lcd

A [VSCP](https://www.vscp.org) display: an ESP32 and a character LCD (16x2,
20x4, 40x4 …) that show what happens in your VSCP system, with the data
always coming as VSCP events.

**Documentation: <https://grodansparadis.github.io/vscp-demo-esp32-lcd/>**

![The display page of the web interface](docs/images/web-display.png)

- **Displays**: HD44780-compatible and Winstar WS0010, 8x1 to 40x4, over
  I2C (PCF8574 backpack) or 4-bit parallel. The size is a setting.
- **Templates** with mustache markers: `{{temp}}{{temp.unit}}`,
  `{{time|%H:%M}}`, `{{door}}`, `{{event.zone}}` … filled from measurements
  and any part of any event.
- **Rolling text**, big digits, user glyphs (å ä ö é € °), images and
  animations, RGB backlight colour per screen.
- **Alarms** that blink the display, started and cleared by events.
- **VSCP node** with a GUID from the MAC address, registers, decision matrix
  and [MDF](mdf/esp32lcd_0.json).
- **Transports**: VSCP tcp/ip link server and client, UDP, multicast, MQTT,
  websockets ws1/ws2, over WiFi, and **CAN4VSCP** on a CAN bus.
- **A board and a box**: KiCad projects for a board on the back of a 16x2
  or 20x4 LCD, with ESP32, CAN4VSCP and power from the bus, and a 3D
  printed box ([docs](https://grodansparadis.github.io/vscp-demo-esp32-lcd/#/board)).
- **Web interface** with a live view of the display and a **template
  editor** with preview, also usable as a file
  ([tools/template-editor.html](tools/template-editor.html)).

## Repository

| Folder | Content |
| ------ | ------- |
| `firmware` | ESP-IDF 6 project (`idf.py set-target esp32 build flash monitor`). New to ESP-IDF? Read the [code tour](https://grodansparadis.github.io/vscp-demo-esp32-lcd/#/code-tour) |
| `docs` | [Documentation](https://grodansparadis.github.io/vscp-demo-esp32-lcd) (docsify) |
| `docs/images` | Schematics: [I2C](docs/images/schematic-i2c.svg), [parallel](docs/images/schematic-parallel.svg) |
| `hardware` | The LCD board (KiCad 10, `kicad`), its box (FreeCAD, `box`) and the scripts that make them (`tools`) |
| `mdf` | Module description file |
| `tools` | Template editor, schematic and unit table generators |

## Quick start

```bash
cd firmware
idf.py set-target esp32
idf.py build
idf.py -p /dev/ttyUSB0 flash monitor
```

Provision WiFi with the *ESP BLE Prov* app (the code is shown on the display
and in the log), open the node's address in a browser (`vscp` / `secret`)
and set up the display under **Configuration → Display hardware**. See
[Getting started](docs/getting-started.md).

## License

MIT, see [LICENSE](LICENSE). The documentation is CC BY 4.0.

## Manual as PDF

The whole manual is available as a PDF:
[vscp-demo-esp32-lcd.pdf](https://github.com/grodansparadis/vscp-demo-esp32-lcd/releases/download/docs-latest/vscp-demo-esp32-lcd.pdf) (latest, made from the docs on main).
Every release includes the PDF manual of its own version, made by the
**PDF manual** workflow; see [docs/tools/README.md](docs/tools/README.md).
