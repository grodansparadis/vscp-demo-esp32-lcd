"""
netlist.py - The circuit of the VSCP LCD display board

One schematic for both board variants (16x2 and 20x4 LCD). Every part is a
Part(...) with the KiCad symbol, the footprint, the value and the net of
each pin (by pin number). gen_hardware.py makes the schematic and the
boards from this list, so the two can't disagree.

Nets that start with '+' are power rails. A pin that isn't listed is not
connected (it gets a no-connect marker in the schematic).

CAN4VSCP connector pinout (RJ-45, as on all CAN4VSCP modules):
  1-3 +9..28 V, 4 CANH, 5 CANL, 6-8 GND
https://grodansparadis.github.io/vscp-doc-spec/#/./vscp_over_can_can4vscp
"""


class Part:
    def __init__(self, ref, symbol, value, footprint, pins, group, desc="", mpn="", dnp=False):
        self.ref = ref  # Reference, U1, R3, ...
        self.symbol = symbol  # KiCad symbol "Library:Name"
        self.value = value  # Value shown in the schematic and the BOM
        self.footprint = footprint  # KiCad footprint "Library:Name"
        self.pins = pins  # {pin number: net}
        self.group = group  # Schematic block
        self.desc = desc  # What it is for (BOM)
        self.mpn = mpn  # Manufacturer part number (BOM)
        self.dnp = dnp  # Not mounted by default


R0603 = "Resistor_SMD:R_0603_1608Metric"
R0805 = "Resistor_SMD:R_0805_2012Metric"
R1206 = "Resistor_SMD:R_1206_3216Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
SOD123 = "Diode_SMD:D_SOD-123"
SMA = "Diode_SMD:D_SMA"
SOT23 = "Package_TO_SOT_SMD:SOT-23"


def R(ref, value, a, b, group, fp=R0603, desc=""):
    return Part(ref, "Device:R", value, fp, {"1": a, "2": b}, group, desc)


def C(ref, value, a, b, group, fp=C0603, desc=""):
    return Part(ref, "Device:C", value, fp, {"1": a, "2": b}, group, desc)


def parts(variant):
    """All parts. variant is '1602' or '2004' (only the mounting holes differ)."""
    hole = "MountingHole:MountingHole_2.7mm_M2.5" if variant == "1602" else "MountingHole:MountingHole_3.2mm_M3"
    hole_value = "M2.5" if variant == "1602" else "M3"

    p = []

    # ------------------------------------------------------------------
    # Power: CAN4VSCP bus (9-28 V) -> 5 V (buck) -> 3.3 V (LDO), or USB
    # ------------------------------------------------------------------
    rj45 = {"1": "+VBUS_CAN", "2": "+VBUS_CAN", "3": "+VBUS_CAN", "4": "CANH", "5": "CANL",
            "6": "GND", "7": "GND", "8": "GND"}
    p.append(Part("J1", "Connector:RJ45", "RJ45 CAN4VSCP", "Connector_RJ:RJ45_Amphenol_54602-x08_Horizontal",
                  dict(rj45), "power", "CAN4VSCP bus in", "Amphenol 54602-908LF"))
    p.append(Part("J2", "Connector:RJ45", "RJ45 CAN4VSCP", "Connector_RJ:RJ45_Amphenol_54602-x08_Horizontal",
                  dict(rj45), "power", "CAN4VSCP bus out (daisy chain)", "Amphenol 54602-908LF"))
    p.append(Part("F1", "Device:Polyfuse_Small", "0.5A", "Fuse:Fuse_1206_3216Metric",
                  {"1": "+VBUS_CAN", "2": "VBUS_F"}, "power", "Resettable fuse, 0.5 A hold, 30 V",
                  "Bourns MF-MSMF050-2"))
    p.append(Part("D1", "Device:D_Schottky", "SS14", SMA, {"1": "+VIN", "2": "VBUS_F"}, "power",
                  "Reverse polarity protection", "SS14"))
    p.append(Part("D2", "Diode:SMAJ30A", "SMAJ28CA", SMA, {"1": "+VIN", "2": "GND"}, "power",
                  "Surge protection (TVS, 28 V standoff)", "SMAJ28CA"))
    p.append(C("C1", "10u 50V", "+VIN", "GND", "power", C1206, "Buck input"))
    p.append(C("C2", "100n 50V", "+VIN", "GND", "power", C0603, "Buck input"))
    p.append(Part("U1", "Regulator_Switching:AP63205WU", "AP63205WU", "Package_TO_SOT_SMD:TSOT-23-6",
                  {"1": "+5V_REG", "2": "+VIN", "3": "+VIN", "4": "GND", "5": "SW", "6": "BST"}, "power",
                  "Buck 3.8-32 V to 5 V, 2 A", "Diodes AP63205WU-7"))
    p.append(C("C3", "100n", "BST", "SW", "power", C0603, "Bootstrap"))
    p.append(Part("L1", "Device:L", "6.8u", "Inductor_SMD:L_Taiyo-Yuden_NR-40xx", {"1": "SW", "2": "+5V_REG"},
                  "power", "Buck inductor, Isat > 1.5 A", "Taiyo Yuden NR4018T6R8M"))
    p.append(C("C4", "22u 10V", "+5V_REG", "GND", "power", C0805, "Buck output"))
    p.append(C("C5", "22u 10V", "+5V_REG", "GND", "power", C0805, "Buck output"))
    p.append(Part("D4", "Device:D_Schottky", "B5819W", SOD123, {"1": "+5V", "2": "+5V_REG"}, "power",
                  "5 V from the bus (OR with USB)", "B5819W"))
    p.append(Part("U2", "Regulator_Linear:AP7361C-33E", "AP7361C-33E", "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
                  {"1": "+5V", "2": "GND", "3": "+3V3"}, "power", "LDO 3.3 V 1 A", "Diodes AP7361C-33E-13"))
    p.append(C("C6", "10u", "+5V", "GND", "power", C0805, "LDO input"))
    p.append(C("C7", "22u", "+3V3", "GND", "power", C0805, "LDO output"))
    p.append(C("C8", "100n", "+3V3", "GND", "power", C0603))

    # ------------------------------------------------------------------
    # USB: power and programming (CH340C, auto reset)
    # ------------------------------------------------------------------
    p.append(Part("J3", "Connector:USB_C_Receptacle_USB2.0_16P", "USB-C",
                  "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
                  {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND",
                   "A4": "VUSB", "A9": "VUSB", "B4": "VUSB", "B9": "VUSB",
                   "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM",
                   "SH": "GND"}, "usb", "USB-C, power and programming", "HRO TYPE-C-31-M-12"))
    p.append(R("R10", "5.1k", "CC1", "GND", "usb", desc="USB-C: we are a device"))
    p.append(R("R11", "5.1k", "CC2", "GND", "usb", desc="USB-C: we are a device"))
    p.append(Part("D3", "Device:D_Schottky", "B5819W", SOD123, {"1": "+5V", "2": "VUSB"}, "usb",
                  "5 V from USB (OR with the bus)", "B5819W"))
    p.append(Part("U4", "Interface_USB:CH340C", "CH340C", "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm",
                  {"1": "GND", "2": "RXD0", "3": "TXD0", "4": "+3V3", "5": "USB_DP", "6": "USB_DM",
                   "13": "DTR", "14": "RTS", "16": "+3V3"}, "usb", "USB serial for flashing and the log",
                  "WCH CH340C"))
    p.append(C("C12", "100n", "+3V3", "GND", "usb"))
    # Auto reset: the flasher (esptool) uses DTR and RTS to reset the
    # ESP32 into the boot loader. Two transistors so both lines low = run.
    p.append(Part("Q1", "Transistor_BJT:MMBT3904", "MMBT3904", SOT23, {"1": "Q1B", "2": "RTS", "3": "EN"}, "usb",
                  "Auto reset: EN"))
    p.append(Part("Q2", "Transistor_BJT:MMBT3904", "MMBT3904", SOT23, {"1": "Q2B", "2": "DTR", "3": "IO0"}, "usb",
                  "Auto reset: IO0 (boot mode)"))
    p.append(R("R3", "10k", "DTR", "Q1B", "usb"))
    p.append(R("R4", "10k", "RTS", "Q2B", "usb"))

    # ------------------------------------------------------------------
    # ESP32
    # ------------------------------------------------------------------
    p.append(Part("U3", "RF_Module:ESP32-WROOM-32E", "ESP32-WROOM-32E-N4", "RF_Module:ESP32-WROOM-32E",
                  {"1": "GND", "15": "GND", "38": "GND", "39": "GND", "2": "+3V3", "3": "EN",
                   "25": "IO0", "24": "LED_WIFI", "26": "LED_STAT",
                   "16": "RS_3V", "13": "E_3V", "10": "D4_3V", "11": "D5_3V", "8": "D6_3V", "9": "D7_3V",
                   "27": "BL_PWM", "12": "CONTRAST_PWM", "37": "CAN_TX", "31": "CAN_RX",
                   "34": "RXD0", "35": "TXD0"}, "esp32", "ESP32 module, 4 MB flash", "ESP32-WROOM-32E-N4"))
    p.append(C("C9", "10u", "+3V3", "GND", "esp32", C0805, "ESP32 supply"))
    p.append(C("C10", "100n", "+3V3", "GND", "esp32", C0603, "ESP32 supply"))
    p.append(R("R1", "10k", "EN", "+3V3", "esp32", desc="EN pull-up"))
    p.append(C("C11", "1u", "EN", "GND", "esp32", C0603, "EN delay at power on"))
    p.append(Part("SW1", "Switch:SW_Push", "RESET", "Button_Switch_SMD:SW_SPST_B3U-1000P", {"1": "EN", "2": "GND"},
                  "esp32", "Reset", "Omron B3U-1000P"))
    p.append(R("R2", "10k", "IO0", "+3V3", "esp32", desc="IO0 pull-up (run mode)"))
    p.append(Part("SW2", "Switch:SW_Push", "BUTTON", "Button_Switch_SMD:Panasonic_EVQPUL_EVQPUC",
                  {"1": "IO0", "2": "GND"}, "esp32",
                  "The display's button (side push, through the box). BOOT when held at reset",
                  "Panasonic EVQ-PUL02K"))
    p.append(R("R5", "1k", "LED_WIFI", "LED1_A", "esp32"))
    p.append(Part("D5", "Device:LED", "green", "LED_SMD:LED_0603_1608Metric", {"1": "GND", "2": "LED1_A"},
                  "esp32", "WiFi LED (GPIO2)"))
    p.append(R("R6", "1k", "LED_STAT", "LED2_A", "esp32"))
    p.append(Part("D6", "Device:LED", "yellow", "LED_SMD:LED_0603_1608Metric", {"1": "GND", "2": "LED2_A"},
                  "esp32", "Status LED (GPIO4)"))

    # ------------------------------------------------------------------
    # LCD: 4-bit parallel, 5 V levels, backlight and contrast
    # ------------------------------------------------------------------
    p.append(Part("U5", "74xx:74HC245", "74HCT245", "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
                  {"1": "+5V", "2": "RS_3V", "3": "E_3V", "4": "D4_3V", "5": "D5_3V", "6": "D6_3V",
                   "7": "D7_3V", "8": "GND", "9": "GND", "10": "GND",
                   "18": "LCD_RS", "17": "LCD_E", "16": "LCD_D4", "15": "LCD_D5", "14": "LCD_D6",
                   "13": "LCD_D7", "19": "GND", "20": "+5V"}, "lcd",
                  "3.3 V to 5 V for the LCD (HCT: TTL inputs)", "74HCT245PW"))
    p.append(C("C13", "100n", "+5V", "GND", "lcd"))
    p.append(Part("J4", "Connector:Conn_01x16_Socket", "LCD", "Connector_PinSocket_2.54mm:PinSocket_1x16_P2.54mm_Vertical",
                  {"1": "GND", "2": "+5V", "3": "LCD_V0", "4": "LCD_RS", "5": "GND", "6": "LCD_E",
                   "11": "LCD_D4", "12": "LCD_D5", "13": "LCD_D6", "14": "LCD_D7", "15": "LCD_A", "16": "LCD_K"},
                  "lcd", "To the LCD's 16 pins (on the LCD side of the board)", "1x16 female header 8.5 mm"))
    p.append(R("R12", "0R", "+5V", "LCD_A", "lcd", R1206,
               "Backlight resistor: 0R if the LCD has one (most have), else see its data sheet"))
    p.append(Part("Q3", "Transistor_FET:AO3400A", "AO3400A", SOT23, {"1": "Q3G", "2": "GND", "3": "LCD_K"}, "lcd",
                  "Backlight on/off and PWM", "AO3400A"))
    p.append(R("R7", "100R", "BL_PWM", "Q3G", "lcd"))
    p.append(R("R8", "100k", "Q3G", "GND", "lcd", desc="Backlight off while the ESP32 starts"))
    p.append(Part("RV1", "Device:R_Potentiometer_Trim", "10k", "Potentiometer_SMD:Potentiometer_Bourns_3314J_Vertical",
                  {"1": "+5V", "2": "RV_WIPER", "3": "GND"}, "lcd", "Contrast", "Bourns 3314J-1-103E"))
    p.append(Part("JP1", "Jumper:SolderJumper_3_Bridged12", "CONTRAST",
                  "Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm",
                  {"1": "RV_WIPER", "2": "LCD_V0", "3": "CONTRAST_RC"}, "lcd",
                  "Contrast from RV1 (1-2, default) or from GPIO27 PWM (2-3)"))
    p.append(R("R9", "1k", "CONTRAST_PWM", "CONTRAST_RC", "lcd", desc="PWM contrast filter"))
    p.append(C("C14", "10u", "CONTRAST_RC", "GND", "lcd", C0805, "PWM contrast filter"))

    # ------------------------------------------------------------------
    # CAN: SN65HVD230 (3.3 V), protection, terminator
    # ------------------------------------------------------------------
    p.append(Part("U6", "Interface_CAN_LIN:SN65HVD230", "SN65HVD230", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                  {"1": "CAN_TX", "2": "GND", "3": "+3V3", "4": "CAN_RX", "6": "CANL", "7": "CANH", "8": "CAN_RS"},
                  "can", "CAN transceiver, 3.3 V", "TI SN65HVD230DR"))
    p.append(C("C15", "100n", "+3V3", "GND", "can"))
    p.append(R("R13", "10k", "CAN_RS", "GND", "can", desc="Slope control (less EMI at 125 kbit/s)"))
    p.append(Part("D7", "Power_Protection:NUP2105L", "NUP2105L", SOT23, {"1": "CANH", "2": "CANL", "3": "GND"},
                  "can", "CAN bus ESD protection", "onsemi NUP2105LT1G"))
    p.append(R("R14", "120R", "CANH", "CAN_TERM", "can", R0805, "Bus terminator"))
    p.append(Part("JP2", "Connector_Generic:Conn_01x02", "TERM", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
                  {"1": "CAN_TERM", "2": "CANL"}, "can",
                  "Put a jumper on it if this node is at one end of the bus", "2.54 mm header + jumper"))

    # ------------------------------------------------------------------
    # Mechanical
    # ------------------------------------------------------------------
    for i in range(1, 5):
        p.append(Part("H%d" % i, "Mechanical:MountingHole", hole_value, hole, {}, "mech",
                      "To the LCD with %s spacers" % hole_value))

    # Power flags: tell the electrical rules check where power comes from
    for i, net in enumerate(["+VBUS_CAN", "GND", "+5V", "VUSB", "+5V_REG", "+VIN"], start=1):
        p.append(Part("#FLG0%d" % i, "power:PWR_FLAG", "PWR_FLAG", "", {"1": net}, "flags"))

    return p
