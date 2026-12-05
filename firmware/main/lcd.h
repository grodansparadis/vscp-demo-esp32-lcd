/*
  lcd.h - Character LCD driver (HD44780 and compatible, WS0010 OLED)

  VSCP ESP32 LCD display demo (vscp-demo-esp32-lcd)

  Drives HD44780 type character displays of any size up to 40 x 4 (80
  characters per controller, two controllers for 40 x 4) over

    - I2C through a PCF8574 port expander ("backpack"), pin mapping settable
    - a 4-bit parallel bus on ESP32 GPIOs (RW tied to GND)

  The display is write only: no busy flag reads, the driver waits the
  instruction execution times instead.

  The backlight can be switched (PCF8574 bit or a GPIO), dimmed (one PWM
  channel) or coloured (three PWM channels, RGB backlight). The contrast can
  be set with a PWM pin and an RC filter if the board has no trimmer.

  All functions are called from the display task only (not thread safe).

  This file is part of the VSCP (https://www.vscp.org)

  The MIT License (MIT)
  Copyright (C) 2026 Ake Hedman, the VSCP project <info@vscp.org>
*/

#ifndef _VSCP_LCD_H_
#define _VSCP_LCD_H_

#include <stdbool.h>
#include <stdint.h>

#include <esp_err.h>

#define LCD_MAX_COLS        40 // Per row
#define LCD_MAX_ROWS        4  // In all (two controllers for 40 x 4)
#define LCD_MAX_CONTROLLERS 2  // HD44780 drives at most 80 characters
#define LCD_GLYPHS          8  // User defined characters (CGRAM)
#define LCD_GLYPH_BASE      8  // Character code of glyph 0 (8-15 mirror CGRAM 0-7)

typedef enum {
  LCD_IF_NONE = 0, // No display: everything is rendered, nothing is sent (web mirror only)
  LCD_IF_I2C,      // PCF8574 backpack
  LCD_IF_PARALLEL, // 4-bit parallel bus
} lcd_interface_t;

typedef enum {
  LCD_CTRL_HD44780 = 0, // HD44780, KS0066, ST7066 and the like
  LCD_CTRL_WS0010,      // Winstar WS0010 OLED (font table in the function set)
} lcd_controller_t;

typedef enum {
  LCD_BL_NONE = 0, // Backlight not controlled
  LCD_BL_I2C,      // On/off with the PCF8574 backlight bit
  LCD_BL_GPIO,     // On/off with a GPIO
  LCD_BL_PWM,      // Dimmed with one PWM GPIO
  LCD_BL_RGB,      // RGB backlight, three PWM GPIOs
} lcd_backlight_t;

// Bits of the PCF8574 port that the LCD signals are on
typedef struct {
  uint8_t rs;
  uint8_t rw; // Held low
  uint8_t e;
  uint8_t bl; // Backlight
  uint8_t d4;
  uint8_t d5;
  uint8_t d6;
  uint8_t d7;
  int8_t e2; // Enable of the second controller (40 x 4), -1 none. Often the RW bit.
} lcd_pcf_map_t;

typedef struct {
  lcd_interface_t interface;
  lcd_controller_t controller;
  uint8_t cols;          // Columns, 8 - 40
  uint8_t rows;          // Rows, 1 - 4
  uint8_t font_table;    // WS0010: font table 0-3 (function set FT bits)
  int16_t row_addr[LCD_MAX_ROWS]; // DDRAM address of each row, -1 = standard

  // I2C
  int8_t i2c_sda;
  int8_t i2c_scl;
  uint8_t i2c_addr;      // 7-bit address, 0x27 and 0x3F are common
  uint32_t i2c_freq;     // Hz
  lcd_pcf_map_t pcf;

  // Parallel (4-bit)
  int8_t pin_rs;
  int8_t pin_e;
  int8_t pin_e2; // Second controller (40 x 4), -1 none
  int8_t pin_d4;
  int8_t pin_d5;
  int8_t pin_d6;
  int8_t pin_d7;

  // Backlight
  lcd_backlight_t backlight;
  bool bl_active_low; // GPIO/PWM backlight is on when low
  int8_t pin_bl_r;    // GPIO / PWM / red
  int8_t pin_bl_g;    // Green (RGB)
  int8_t pin_bl_b;    // Blue (RGB)

  // Contrast (PWM + RC filter to V0), -1 = trimmer on the board
  int8_t pin_contrast;
  uint8_t contrast; // PWM duty 0-255
} lcd_config_t;

/*!
  Fill a configuration with the defaults (16 x 2 on a PCF8574 at 0x27,
  SDA GPIO21, SCL GPIO22).
*/
void
lcd_config_defaults(lcd_config_t *cfg);

/*!
  Start the display with a configuration. Can be called again with a new
  configuration (the old bus is released first).

  @return ESP_OK if the display answered (I2C) or was set up (parallel).
          For LCD_IF_NONE ESP_OK.
*/
esp_err_t
lcd_init(const lcd_config_t *cfg);

/*!
  Release the bus and the pins.
*/
void
lcd_deinit(void);

/*!
  @return true if the last write to the display went well (I2C ACK)
*/
bool
lcd_ok(void);

/*!
  @return Text describing the display state ("OK", "No answer at 0x27", ...)
*/
const char *
lcd_status(void);

/*!
  Write a whole frame. Only cells that differ from what the display shows are
  sent.

  @param cells rows * cols character codes, row by row. Codes 8-15 are the
               user defined glyphs 0-7.
*/
void
lcd_write_frame(const uint8_t *cells);

/*!
  Define a user glyph (CGRAM). Only sent if it changed.

  @param idx 0-7
  @param rows 8 bytes, bit 4 is the leftmost pixel
*/
void
lcd_define_glyph(uint8_t idx, const uint8_t rows[8]);

/*!
  Turn the display (characters, not the backlight) on or off. Used to blink.
*/
void
lcd_display_on(bool on);

/*!
  Set the backlight.

  @param on Backlight on
  @param r,g,b Colour (RGB backlight). The other kinds use the largest of them
               as the brightness.
*/
void
lcd_backlight(bool on, uint8_t r, uint8_t g, uint8_t b);

/*!
  Set the contrast (PWM pin only).
*/
void
lcd_contrast(uint8_t duty);

/*!
  Send everything again (after a display power glitch or a failed write).
*/
void
lcd_refresh(void);

#endif
