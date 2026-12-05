# HTTP API

The display has a small JSON API, used by its own pages and the editor, and
usable from scripts. All requests need basic authentication with the web
interface user. `POST` requests must have `Content-Type: application/json`
(so another web site can't make your browser change the display). The API
answers CORS requests, so pages from other places (like the editor as a
file) can use it.

| Request | Does |
| ------- | ---- |
| `GET /api/display/state` | What the display shows now |
| `GET /api/display/layout` | The layout |
| `GET /api/display/default` | The built in layout |
| `GET /api/display/hw` | The hardware settings |
| `POST /api/display/layout` | Check, save and use a new layout |
| `POST /api/display/reset` | Go back to the built in layout |
| `POST /api/display/hw` | Save and use new hardware settings |
| `POST /api/display/cmd` | A command, see below |

`POST` requests answer `{"ok":true}` or `{"ok":false,"error":"…"}`.

## State

```json
{
  "cols": 16, "rows": 2, "charset": "A00", "ip": "192.168.1.42", "name": "Kitchen",
  "lines": ["    ALARM     ", " Zone 3/4 16:31 "],
  "glyphs": [[4, 14, 14, 14, 31, 0, 4, 0]],
  "on": true, "backlight": false, "color": "#ff0000",
  "mode": "alarm", "screen": 1, "screenName": "Date",
  "screens": ["Clock", "Date", "Climate", "Door", "Node"],
  "alarm": "Alarm", "alarms": [{"name": "Alarm", "active": true, "count": 1}],
  "rotate": true, "lcd": "OK", "dropped": 0,
  "vars": [{"name": "temp", "value": "21.5", "unit": "°C", "valid": true, "count": 3, "age": 12}]
}
```

`lines` is the text as the display shows it; user glyph *n* is the
character U+E000 + *n*, and `glyphs` has its eight pixel rows (5 bits
each). `mode` is `screen`, `alarm`, `message` or `status` (start up and WiFi setup).
`backlight` follows the blinking.

## Commands

```bash
curl -u vscp:secret -H 'Content-Type: application/json' \
     -d '{"cmd":"message","text":"Dinner is ready\nCome down!","time":30}' \
     http://192.168.1.42/api/display/cmd
```

| `cmd` | `arg` | Does |
| ----- | ----- | ---- |
| `next`, `prev` | | Next or previous screen |
| `goto` | screen (0 = first) | Show a screen |
| `on`, `backlight` | 0 off, 1 on, 2 toggle | Display or backlight |
| `rotate` | 0 stop, 1 run, 2 toggle | Screen rotation |
| `alarm` | alarm (0 = first) | Start an alarm (test) |
| `ack` | | Acknowledge all alarms |
| `message` | | Show `text` (`\n` for a new row) for `time` seconds |
| `clear` | | Remove the message |

## Hardware settings

```json
{
  "interface": "i2c", "controller": "hd44780", "cols": 16, "rows": 2, "charset": "A00",
  "fontTable": 0, "rowAddr": [-1, -1, -1, -1],
  "i2c": {"sda": 21, "scl": 22, "addr": 39, "freq": 100000,
          "map": {"rs": 0, "rw": 1, "e": 2, "bl": 3, "d4": 4, "d5": 5, "d6": 6, "d7": 7, "e2": -1}},
  "parallel": {"rs": 13, "e": 14, "e2": -1, "d4": 25, "d5": 26, "d6": 32, "d7": 33},
  "backlight": {"type": "i2c", "activeLow": false, "r": 16, "g": 17, "b": 18},
  "contrast": {"pin": -1, "duty": 40},
  "timezone": "CET-1CEST,M3.5.0,M10.5.0/3",
  "status": "No answer at I2C address 0x27"
}
```

`interface`: `i2c`, `parallel`, `none`. `controller`: `hd44780`, `ws0010`.
`charset`: `A00`, `A02`, `raw`. `backlight.type`: `none`, `i2c`, `gpio`,
`pwm`, `rgb`. A pin of -1 is not used.

[filename](./bottom-copyright.md ':include')
