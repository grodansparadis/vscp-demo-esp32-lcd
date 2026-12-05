# Getting started

## What you need

- An ESP32 board with 4 MB flash (ESP32-WROOM-32 DevKit)
- A character LCD, with an I2C backpack or wired as in [Hardware](hardware.md).
  You can start without one: the web interface shows what it would show.
- A 2.4 GHz WiFi network
- [ESP-IDF](https://docs.espressif.com/projects/esp-idf/) 6

## Build and flash

```bash
cd firmware
idf.py set-target esp32
idf.py build
idf.py -p /dev/ttyUSB0 flash monitor
```

Press `Ctrl-]` to leave the monitor. The
[vscp-firmware](https://github.com/grodansparadis/vscp-firmware) library is
fetched by CMake on the first build.

The log shows the display starting:

```
I (1209) display: Layout: 3 variables, 5 screens, 4 images, 1 alarms
W (1212) lcd: No answer at I2C address 0x27
I (1212) node: No saved registers, using the defaults
```

(*No answer* is what you get without a display; see
[Troubleshooting](#troubleshooting).)

## Connect to WiFi

On first start the node has no WiFi credentials. The display shows

```
WiFi setup BLE
Code K7MXQ2PA
```

and the node waits for provisioning over Bluetooth LE. Use Espressif's
*ESP BLE Prov* app (Android or iOS), choose the node and enter the code from
the display (it is also in the log, with a QR code). Give the app your
network and password.

Every node has its own code. Write it on a label: you need it again to move
the node to another network (see [Security](security.md#wifi-setup)).

When the node is on the network the display shows its address for a few
seconds (`IP 192.168.1.42`), and then the screens of the layout.

## Open the web interface

Browse to the address. The user name is `vscp` and the password `secret`.

!> Change the password under **Configuration → Web interface** first.

1. **Configuration → Display hardware**: choose the interface (I2C or
   parallel), the size and the character ROM, and set the time zone.
   **Save and use** starts the display with the new settings.
2. **Display** shows the display live, with buttons to change screens, test
   alarms and send a message.
3. **Configuration → Display templates** opens the
   [template editor](editor.md).

## Show something from your system

The built in layout has a clock, the date, a climate screen and a door
screen. The climate screen appears as soon as a temperature (CLASS1.MEASUREMENT
type 6) or humidity (type 35) arrives, on any transport.

Try it with the [link protocol](transports.md#vscp-link-server) (port 9598):

```bash
telnet 192.168.1.42 9598
user vscp
pass secret
send 0,10,6,0,,0,-,0x88,0x82,0x08,0x66
send 0,1,2,0,,0,-,0,3,4
send 0,1,13,0,,0,-,0,3,4
```

The first event is 21.50 °C (data coding `0x88`: normalized integer,
Celsius, sensor 0; `0x82`: the decimal point two steps left; `0x0866` =
2150). The second starts the alarm (the backlight blinks, the display shows
zone 3/4), the third ends it.

To show events from your real devices, enable the transport they use:
[multicast](transports.md#multicast) to hear all VSCP nodes on the network,
[MQTT](transports.md#mqtt) to subscribe to a broker, or the
[link client](transports.md#vscp-link-client) to get them from the VSCP
daemon.

## Troubleshooting

| Problem | Check |
| ------- | ----- |
| `No answer at I2C address 0x27` | Wiring, 5 V on the backpack, the level shifter, the address (0x3F?). The hardware page shows the status |
| Backlight on, black boxes in row 1 | Contrast: turn the trimmer. The LCD gets no or wrong commands: check the bit map (I2C) or the pins (parallel) |
| Nothing visible | Contrast, and the backlight jumper on the backpack |
| Wrong characters for ä ö ° | The character ROM setting (A00/A02) |
| A screen never shows | It is *Only with data* and a variable has no fresh value, or it is turned off |
| Time shows `--:--` | The node has no internet time (SNTP) yet |

[filename](./bottom-copyright.md ':include')
