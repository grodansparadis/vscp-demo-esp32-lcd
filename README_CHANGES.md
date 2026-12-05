# Changes in vscp-demo-esp32-lcd

Every change that goes into a release is listed here, newest release first.
Add each change under **Unreleased** when it is made.

## Unreleased

## v0.0.1 - 2026-12-05

- vscp-firmware 26.12.3 (16bdaba). The display reads the sensor index, zone
  and subzone of measurement events with the vscp-firmware helpers, which
  are fixed for MEASUREZONE/SETVALUEZONE in this version
  (grodansparadis/vscp-firmware#20). Existing build folders keep the old
  vscp-firmware until `idf.py fullclean` (the tag is a CMake cache value).
- First version. ESP32 firmware for a character LCD (HD44780/WS0010, 8x1 to
  40x4, I2C PCF8574 backpack or 4-bit parallel) that shows VSCP events
  through templates with mustache markers: variables from any event,
  rolling text, big digits, user glyphs, animated images, blinking alarms,
  RGB backlight, CLASS1.DISPLAY events.
- Level II VSCP node: GUID from the MAC address, registers, decision matrix,
  MDF (`mdf/esp32lcd_0.json`).
- Transports and web interface from vscp-smart-han-port-interface: VSCP
  link server and client, UDP, multicast, MQTT, websockets ws1/ws2.
- Web pages: live display view and control, display hardware, template
  editor with preview (also standalone: `tools/template-editor.html`).
- Schematics for I2C and parallel connection (`docs/images`,
  `tools/gen_schematics.py`) and docsify documentation (`docs`).
