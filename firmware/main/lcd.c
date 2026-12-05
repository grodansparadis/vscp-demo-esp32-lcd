/*
  lcd.c - Character LCD driver (HD44780 and compatible, WS0010 OLED)

  VSCP ESP32 LCD display demo (vscp-demo-esp32-lcd)

  See lcd.h. The driver keeps a copy of what the display shows and only sends
  the cells and glyphs that changed, so a frame that did not change costs
  nothing on the bus.

  This file is part of the VSCP (https://www.vscp.org)

  The MIT License (MIT)
  Copyright (C) 2026 Ake Hedman, the VSCP project <info@vscp.org>
*/

#include <stdio.h>
#include <string.h>

#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#include <driver/gpio.h>
#include <driver/i2c_master.h>
#include <driver/ledc.h>
#include <esp_log.h>
#include <esp_rom_sys.h>

#include "lcd.h"

static const char *TAG = "lcd";

// HD44780 instructions
#define CMD_CLEAR         0x01
#define CMD_HOME          0x02
#define CMD_ENTRY_MODE    0x04
#define CMD_ENTRY_INC     0x02
#define CMD_DISPLAY       0x08
#define CMD_DISPLAY_ON    0x04
#define CMD_SHIFT         0x10
#define CMD_FUNCTION      0x20
#define CMD_FUNCTION_2L   0x08
#define CMD_SET_CGRAM     0x40
#define CMD_SET_DDRAM     0x80
#define WS0010_POWER_ON   0x17 // Character mode, internal power on (cursor/shift instruction)

#define EXEC_US           50   // Execution time of most instructions (37 us) with margin
#define EXEC_CLEAR_MS     3    // Clear and home (1.52 ms)

#define I2C_CHUNK         128  // Bytes per I2C transfer
#define I2C_TIMEOUT_MS    50

// LEDC (backlight and contrast)
#define LEDC_MODE         LEDC_LOW_SPEED_MODE
#define LEDC_TIMER        LEDC_TIMER_1
#define LEDC_CH_R         LEDC_CHANNEL_1
#define LEDC_CH_G         LEDC_CHANNEL_2
#define LEDC_CH_B         LEDC_CHANNEL_3
#define LEDC_CH_CONTRAST  LEDC_CHANNEL_4

static lcd_config_t s_cfg;
static bool s_started;
static bool s_ok;
static char s_status[48] = "Not started";

static i2c_master_bus_handle_t s_bus;
static i2c_master_dev_handle_t s_dev;
static uint8_t s_i2c_buf[I2C_CHUNK];
static size_t s_i2c_len;
static uint8_t s_pcf_bl; // Backlight bit state of the PCF8574 port

static uint8_t s_ctrls;         // Number of controllers (1 or 2)
static uint8_t s_rows_per_ctrl; // Rows on each controller
static bool s_display_on = true;

static uint8_t s_shadow[LCD_MAX_ROWS * LCD_MAX_COLS];
static bool s_shadow_valid;
static uint8_t s_glyph[LCD_GLYPHS][8];
static uint8_t s_glyph_valid; // Bit per glyph

static bool s_ledc_timer;
static bool s_ledc_ch[8];

// ----------------------------------------------------------------------------
//                                    Bus
// ----------------------------------------------------------------------------

static void
i2c_flush(void)
{
  if (0 == s_i2c_len) {
    return;
  }
  if (s_ok || !s_started) {
    esp_err_t rv = i2c_master_transmit(s_dev, s_i2c_buf, s_i2c_len, I2C_TIMEOUT_MS);
    if (ESP_OK != rv) {
      if (s_ok) {
        ESP_LOGW(TAG, "No answer from the display at 0x%02X (%s)", s_cfg.i2c_addr, esp_err_to_name(rv));
      }
      s_ok = false;
      snprintf(s_status, sizeof(s_status), "No answer at I2C address 0x%02X", s_cfg.i2c_addr);
    }
  }
  s_i2c_len = 0;
}

static void
i2c_put(uint8_t b)
{
  if (s_i2c_len >= sizeof(s_i2c_buf)) {
    i2c_flush();
  }
  s_i2c_buf[s_i2c_len++] = b;
}

// One 4-bit transfer to controller ctrl (0/1). rs: data (1) or instruction (0)
static void
write_nibble(uint8_t ctrl, uint8_t nibble, bool rs)
{
  if (LCD_IF_I2C == s_cfg.interface) {
    const lcd_pcf_map_t *m = &s_cfg.pcf;
    uint8_t port           = s_pcf_bl;
    if (nibble & 1) {
      port |= 1 << m->d4;
    }
    if (nibble & 2) {
      port |= 1 << m->d5;
    }
    if (nibble & 4) {
      port |= 1 << m->d6;
    }
    if (nibble & 8) {
      port |= 1 << m->d7;
    }
    if (rs) {
      port |= 1 << m->rs;
    }
    uint8_t e = (ctrl && (m->e2 >= 0)) ? (1 << m->e2) : (1 << m->e);
    // The PCF8574 sets its port after each byte: E high, then E low latches.
    // At 100-400 kHz each byte takes 22-90 us, longer than the E pulse
    // (450 ns) and the setup and hold times need.
    i2c_put(port | e);
    i2c_put(port);
  }
  else if (LCD_IF_PARALLEL == s_cfg.interface) {
    gpio_set_level(s_cfg.pin_rs, rs ? 1 : 0);
    gpio_set_level(s_cfg.pin_d4, (nibble >> 0) & 1);
    gpio_set_level(s_cfg.pin_d5, (nibble >> 1) & 1);
    gpio_set_level(s_cfg.pin_d6, (nibble >> 2) & 1);
    gpio_set_level(s_cfg.pin_d7, (nibble >> 3) & 1);
    int pin_e = (ctrl && (s_cfg.pin_e2 >= 0)) ? s_cfg.pin_e2 : s_cfg.pin_e;
    esp_rom_delay_us(1); // Address setup 60 ns
    gpio_set_level(pin_e, 1);
    esp_rom_delay_us(1); // E pulse 450 ns
    gpio_set_level(pin_e, 0);
    esp_rom_delay_us(1); // Hold and cycle time 1 us
  }
}

static void
write_byte(uint8_t ctrl, uint8_t b, bool rs)
{
  write_nibble(ctrl, b >> 4, rs);
  write_nibble(ctrl, b & 0x0f, rs);
  if (LCD_IF_PARALLEL == s_cfg.interface) {
    esp_rom_delay_us(EXEC_US);
  }
  // I2C: the next two bytes take longer than the execution time
}

static void
command(uint8_t ctrl, uint8_t cmd)
{
  write_byte(ctrl, cmd, false);
}

static void
command_all(uint8_t cmd)
{
  for (uint8_t c = 0; c < s_ctrls; c++) {
    command(c, cmd);
  }
}

static void
flush(void)
{
  if (LCD_IF_I2C == s_cfg.interface) {
    i2c_flush();
  }
}

// ----------------------------------------------------------------------------
//                                  Helpers
// ----------------------------------------------------------------------------

static uint8_t
row_address(uint8_t row)
{
  if (s_cfg.row_addr[row] >= 0) {
    return (uint8_t) s_cfg.row_addr[row] & 0x7f;
  }
  uint8_t local = row % s_rows_per_ctrl;
  static const uint8_t base[4] = { 0x00, 0x40, 0x00, 0x40 };
  uint8_t addr                 = base[local];
  if (local >= 2) {
    addr += s_cfg.cols; // 16 x 4: 0x10, 0x50. 20 x 4: 0x14, 0x54
  }
  return addr;
}

static uint8_t
row_controller(uint8_t row)
{
  return (s_ctrls > 1) ? (row / s_rows_per_ctrl) : 0;
}

static void
ledc_setup_channel(ledc_channel_t ch, int pin, uint32_t duty)
{
  if (pin < 0) {
    return;
  }
  if (!s_ledc_timer) {
    ledc_timer_config_t t = {
      .speed_mode      = LEDC_MODE,
      .duty_resolution = LEDC_TIMER_8_BIT,
      .timer_num       = LEDC_TIMER,
      .freq_hz         = 5000,
      .clk_cfg         = LEDC_AUTO_CLK,
    };
    if (ESP_OK != ledc_timer_config(&t)) {
      ESP_LOGE(TAG, "LEDC timer setup failed");
      return;
    }
    s_ledc_timer = true;
  }
  ledc_channel_config_t c = {
    .gpio_num   = pin,
    .speed_mode = LEDC_MODE,
    .channel    = ch,
    .timer_sel  = LEDC_TIMER,
    .duty       = duty,
    .hpoint     = 0,
  };
  if (ESP_OK == ledc_channel_config(&c)) {
    s_ledc_ch[ch] = true;
  }
}

static void
ledc_duty(ledc_channel_t ch, uint8_t duty)
{
  if (!s_ledc_ch[ch]) {
    return;
  }
  ledc_set_duty(LEDC_MODE, ch, duty);
  ledc_update_duty(LEDC_MODE, ch);
}

static bool
pin_ok(int pin)
{
  return (pin >= 0) && GPIO_IS_VALID_OUTPUT_GPIO(pin);
}

// ----------------------------------------------------------------------------
//                                    API
// ----------------------------------------------------------------------------

void
lcd_config_defaults(lcd_config_t *cfg)
{
  memset(cfg, 0, sizeof(*cfg));
  cfg->interface  = LCD_IF_I2C;
  cfg->controller = LCD_CTRL_HD44780;
  cfg->cols       = 16;
  cfg->rows       = 2;
  for (int i = 0; i < LCD_MAX_ROWS; i++) {
    cfg->row_addr[i] = -1;
  }
  cfg->i2c_sda  = 21;
  cfg->i2c_scl  = 22;
  cfg->i2c_addr = 0x27;
  cfg->i2c_freq = 100000;
  // The common "LCM1602" backpack: P0 RS, P1 RW, P2 E, P3 backlight, P4-P7 D4-D7
  cfg->pcf = (lcd_pcf_map_t) { .rs = 0, .rw = 1, .e = 2, .bl = 3, .d4 = 4, .d5 = 5, .d6 = 6, .d7 = 7, .e2 = -1 };
  cfg->pin_rs       = 13;
  cfg->pin_e        = 14;
  cfg->pin_e2       = -1;
  cfg->pin_d4       = 25;
  cfg->pin_d5       = 26;
  cfg->pin_d6       = 32;
  cfg->pin_d7       = 33;
  cfg->backlight    = LCD_BL_I2C;
  cfg->pin_bl_r     = 16;
  cfg->pin_bl_g     = 17;
  cfg->pin_bl_b     = 18;
  cfg->pin_contrast = -1;
  cfg->contrast     = 40;
}

void
lcd_deinit(void)
{
  if (s_dev) {
    i2c_master_bus_rm_device(s_dev);
    s_dev = NULL;
  }
  if (s_bus) {
    i2c_del_master_bus(s_bus);
    s_bus = NULL;
  }
  for (int ch = 0; ch < 8; ch++) {
    if (s_ledc_ch[ch]) {
      ledc_stop(LEDC_MODE, ch, 0);
      s_ledc_ch[ch] = false;
    }
  }
  if (LCD_IF_PARALLEL == s_cfg.interface) {
    int pins[] = { s_cfg.pin_rs, s_cfg.pin_e, s_cfg.pin_e2, s_cfg.pin_d4, s_cfg.pin_d5, s_cfg.pin_d6, s_cfg.pin_d7 };
    for (size_t i = 0; i < sizeof(pins) / sizeof(pins[0]); i++) {
      if (pins[i] >= 0) {
        gpio_reset_pin(pins[i]);
      }
    }
  }
  if ((LCD_BL_GPIO == s_cfg.backlight) && (s_cfg.pin_bl_r >= 0)) {
    gpio_reset_pin(s_cfg.pin_bl_r);
  }
  s_started = false;
  s_ok      = false;
  snprintf(s_status, sizeof(s_status), "Not started");
}

static esp_err_t
check_config(const lcd_config_t *cfg)
{
  if ((cfg->cols < 1) || (cfg->cols > LCD_MAX_COLS) || (cfg->rows < 1) || (cfg->rows > LCD_MAX_ROWS)) {
    snprintf(s_status, sizeof(s_status), "Bad size %ux%u", cfg->cols, cfg->rows);
    return ESP_ERR_INVALID_ARG;
  }
  bool two = (cfg->cols * cfg->rows) > 80;
  if (LCD_IF_I2C == cfg->interface) {
    if (!pin_ok(cfg->i2c_sda) || !pin_ok(cfg->i2c_scl) || (cfg->i2c_addr < 0x08) || (cfg->i2c_addr > 0x77)) {
      snprintf(s_status, sizeof(s_status), "Bad I2C pins or address");
      return ESP_ERR_INVALID_ARG;
    }
    const lcd_pcf_map_t *m = &cfg->pcf;
    if ((m->rs > 7) || (m->rw > 7) || (m->e > 7) || (m->bl > 7) || (m->d4 > 7) || (m->d5 > 7) || (m->d6 > 7) ||
        (m->d7 > 7) || (m->e2 > 7)) {
      snprintf(s_status, sizeof(s_status), "Bad PCF8574 pin map");
      return ESP_ERR_INVALID_ARG;
    }
    if (two && (m->e2 < 0)) {
      snprintf(s_status, sizeof(s_status), "%ux%u needs a second enable (E2)", cfg->cols, cfg->rows);
      return ESP_ERR_INVALID_ARG;
    }
  }
  else if (LCD_IF_PARALLEL == cfg->interface) {
    if (!pin_ok(cfg->pin_rs) || !pin_ok(cfg->pin_e) || !pin_ok(cfg->pin_d4) || !pin_ok(cfg->pin_d5) ||
        !pin_ok(cfg->pin_d6) || !pin_ok(cfg->pin_d7) || ((cfg->pin_e2 >= 0) && !pin_ok(cfg->pin_e2))) {
      snprintf(s_status, sizeof(s_status), "Bad parallel bus pins");
      return ESP_ERR_INVALID_ARG;
    }
    if (two && (cfg->pin_e2 < 0)) {
      snprintf(s_status, sizeof(s_status), "%ux%u needs a second enable (E2)", cfg->cols, cfg->rows);
      return ESP_ERR_INVALID_ARG;
    }
  }
  return ESP_OK;
}

esp_err_t
lcd_init(const lcd_config_t *cfg)
{
  lcd_deinit();
  s_cfg = *cfg;

  esp_err_t rv = check_config(cfg);
  if (ESP_OK != rv) {
    s_cfg.interface = LCD_IF_NONE;
    ESP_LOGE(TAG, "%s", s_status);
    return rv;
  }

  s_ctrls         = ((cfg->cols * cfg->rows) > 80) ? 2 : 1;
  s_rows_per_ctrl = (s_ctrls > 1) ? ((cfg->rows + 1) / 2) : cfg->rows;
  s_shadow_valid  = false;
  s_glyph_valid   = 0;
  s_display_on    = true;
  s_pcf_bl        = 0;
  s_i2c_len       = 0;

  // Contrast and backlight first, so a display that does not answer is still lit
  if (pin_ok(cfg->pin_contrast)) {
    ledc_setup_channel(LEDC_CH_CONTRAST, cfg->pin_contrast, cfg->contrast);
  }
  switch (cfg->backlight) {
    case LCD_BL_GPIO:
      if (pin_ok(cfg->pin_bl_r)) {
        gpio_reset_pin(cfg->pin_bl_r);
        gpio_set_direction(cfg->pin_bl_r, GPIO_MODE_OUTPUT);
      }
      break;
    case LCD_BL_PWM:
      if (pin_ok(cfg->pin_bl_r)) {
        ledc_setup_channel(LEDC_CH_R, cfg->pin_bl_r, 0);
      }
      break;
    case LCD_BL_RGB:
      if (pin_ok(cfg->pin_bl_r)) {
        ledc_setup_channel(LEDC_CH_R, cfg->pin_bl_r, 0);
      }
      if (pin_ok(cfg->pin_bl_g)) {
        ledc_setup_channel(LEDC_CH_G, cfg->pin_bl_g, 0);
      }
      if (pin_ok(cfg->pin_bl_b)) {
        ledc_setup_channel(LEDC_CH_B, cfg->pin_bl_b, 0);
      }
      break;
    default:
      break;
  }

  if (LCD_IF_NONE == cfg->interface) {
    s_ok      = true;
    s_started = true;
    snprintf(s_status, sizeof(s_status), "No display (web mirror only)");
    return ESP_OK;
  }

  if (LCD_IF_I2C == cfg->interface) {
    i2c_master_bus_config_t bus_cfg = {
      .i2c_port                     = -1,
      .sda_io_num                   = cfg->i2c_sda,
      .scl_io_num                   = cfg->i2c_scl,
      .clk_source                   = I2C_CLK_SRC_DEFAULT,
      .glitch_ignore_cnt            = 7,
      .flags.enable_internal_pullup = true, // Backpacks have their own (to 5 V, see the docs)
    };
    rv = i2c_new_master_bus(&bus_cfg, &s_bus);
    if (ESP_OK != rv) {
      snprintf(s_status, sizeof(s_status), "I2C bus setup failed");
      ESP_LOGE(TAG, "%s: %s", s_status, esp_err_to_name(rv));
      s_cfg.interface = LCD_IF_NONE;
      return rv;
    }
    i2c_device_config_t dev_cfg = {
      .dev_addr_length = I2C_ADDR_BIT_LEN_7,
      .device_address  = cfg->i2c_addr,
      .scl_speed_hz    = cfg->i2c_freq ? cfg->i2c_freq : 100000,
    };
    rv = i2c_master_bus_add_device(s_bus, &dev_cfg, &s_dev);
    if (ESP_OK != rv) {
      snprintf(s_status, sizeof(s_status), "I2C device setup failed");
      ESP_LOGE(TAG, "%s: %s", s_status, esp_err_to_name(rv));
      return rv;
    }
    if (ESP_OK != i2c_master_probe(s_bus, cfg->i2c_addr, I2C_TIMEOUT_MS)) {
      snprintf(s_status, sizeof(s_status), "No answer at I2C address 0x%02X", cfg->i2c_addr);
      ESP_LOGW(TAG, "%s", s_status);
      s_started = true;
      s_ok      = false;
      return ESP_ERR_NOT_FOUND; // lcd_refresh() tries again
    }
  }
  else {
    int pins[] = { cfg->pin_rs, cfg->pin_e, cfg->pin_e2, cfg->pin_d4, cfg->pin_d5, cfg->pin_d6, cfg->pin_d7 };
    for (size_t i = 0; i < sizeof(pins) / sizeof(pins[0]); i++) {
      if (pins[i] >= 0) {
        gpio_reset_pin(pins[i]);
        gpio_set_direction(pins[i], GPIO_MODE_OUTPUT);
        gpio_set_level(pins[i], 0);
      }
    }
  }

  s_started = true;
  s_ok      = true;
  lcd_refresh();
  return s_ok ? ESP_OK : ESP_FAIL;
}

void
lcd_refresh(void)
{
  if (!s_started || (LCD_IF_NONE == s_cfg.interface)) {
    return;
  }

  if ((LCD_IF_I2C == s_cfg.interface) && !s_ok) {
    if (ESP_OK != i2c_master_probe(s_bus, s_cfg.i2c_addr, I2C_TIMEOUT_MS)) {
      return; // Still not there
    }
    ESP_LOGI(TAG, "Display at 0x%02X answers", s_cfg.i2c_addr);
  }
  s_ok = true;

  // Power on: the controllers may be in 8-bit or 4-bit mode. Three times
  // "8-bit" then "4-bit" brings both to 4-bit mode (HD44780U datasheet fig. 24).
  vTaskDelay(pdMS_TO_TICKS(50));
  for (uint8_t c = 0; c < s_ctrls; c++) {
    write_nibble(c, 0x03, false);
  }
  flush();
  vTaskDelay(pdMS_TO_TICKS(5));
  for (uint8_t c = 0; c < s_ctrls; c++) {
    write_nibble(c, 0x03, false);
  }
  flush();
  esp_rom_delay_us(150);
  for (uint8_t c = 0; c < s_ctrls; c++) {
    write_nibble(c, 0x03, false);
  }
  flush();
  esp_rom_delay_us(150);
  for (uint8_t c = 0; c < s_ctrls; c++) {
    write_nibble(c, 0x02, false);
  }
  flush();
  esp_rom_delay_us(150);

  uint8_t fs = CMD_FUNCTION | ((s_rows_per_ctrl > 1) ? CMD_FUNCTION_2L : 0);
  if (LCD_CTRL_WS0010 == s_cfg.controller) {
    fs |= (s_cfg.font_table & 0x03); // FT1 FT0
  }
  command_all(fs);
  command_all(CMD_DISPLAY); // Off
  if (LCD_CTRL_WS0010 == s_cfg.controller) {
    command_all(WS0010_POWER_ON);
  }
  command_all(CMD_CLEAR);
  flush();
  vTaskDelay(pdMS_TO_TICKS(EXEC_CLEAR_MS));
  command_all(CMD_ENTRY_MODE | CMD_ENTRY_INC);
  command_all(CMD_DISPLAY | (s_display_on ? CMD_DISPLAY_ON : 0));
  flush();

  memset(s_shadow, ' ', sizeof(s_shadow)); // Cleared
  s_shadow_valid = s_ok;
  s_glyph_valid  = 0;

  if (s_ok) {
    snprintf(s_status,
             sizeof(s_status),
             "OK, %ux%u, %s",
             s_cfg.cols,
             s_cfg.rows,
             (LCD_IF_I2C == s_cfg.interface) ? "I2C" : "parallel");
  }
}

bool
lcd_ok(void)
{
  return s_ok;
}

const char *
lcd_status(void)
{
  return s_status;
}

void
lcd_define_glyph(uint8_t idx, const uint8_t rows[8])
{
  if ((idx >= LCD_GLYPHS) || (NULL == rows)) {
    return;
  }
  if ((s_glyph_valid & (1 << idx)) && (0 == memcmp(s_glyph[idx], rows, 8))) {
    return;
  }
  memcpy(s_glyph[idx], rows, 8);
  s_glyph_valid |= (1 << idx);

  if (!s_ok || (LCD_IF_NONE == s_cfg.interface)) {
    return;
  }
  for (uint8_t c = 0; c < s_ctrls; c++) {
    command(c, CMD_SET_CGRAM | (idx << 3));
    for (int r = 0; r < 8; r++) {
      write_byte(c, rows[r] & 0x1f, true);
    }
  }
  // The address counter now points into CGRAM: the next frame write sets a
  // DDRAM address before it writes a cell
  s_shadow_valid = s_shadow_valid && s_ok;
  flush();
}

void
lcd_write_frame(const uint8_t *cells)
{
  if (NULL == cells) {
    return;
  }
  if ((LCD_IF_NONE == s_cfg.interface) || !s_started) {
    return;
  }
  if (!s_ok) {
    return; // lcd_refresh() brings it back
  }

  for (uint8_t row = 0; row < s_cfg.rows; row++) {
    uint8_t ctrl     = row_controller(row);
    int next_col     = -1; // Column the address counter points at, -1 unknown
    const uint8_t *p = cells + row * s_cfg.cols;
    uint8_t *sh      = s_shadow + row * LCD_MAX_COLS;
    for (uint8_t col = 0; col < s_cfg.cols; col++) {
      if (s_shadow_valid && (sh[col] == p[col])) {
        continue;
      }
      if (next_col != col) {
        command(ctrl, CMD_SET_DDRAM | ((row_address(row) + col) & 0x7f));
      }
      write_byte(ctrl, p[col], true);
      sh[col]  = p[col];
      next_col = col + 1;
    }
  }
  flush();
  s_shadow_valid = s_ok;
}

void
lcd_display_on(bool on)
{
  if (on == s_display_on) {
    return;
  }
  s_display_on = on;
  if (!s_ok || (LCD_IF_NONE == s_cfg.interface)) {
    return;
  }
  command_all(CMD_DISPLAY | (on ? CMD_DISPLAY_ON : 0));
  flush();
}

void
lcd_backlight(bool on, uint8_t r, uint8_t g, uint8_t b)
{
  uint8_t level = r;
  if (g > level) {
    level = g;
  }
  if (b > level) {
    level = b;
  }
  if (!on) {
    level = r = g = b = 0;
  }

  switch (s_cfg.backlight) {
    case LCD_BL_I2C: {
      uint8_t bit = (on && level) ? (1 << s_cfg.pcf.bl) : 0;
      if ((bit != s_pcf_bl) && s_started && (LCD_IF_I2C == s_cfg.interface)) {
        s_pcf_bl = bit;
        i2c_put(s_pcf_bl); // All other lines low, E low
        flush();
      }
      s_pcf_bl = bit;
    } break;
    case LCD_BL_GPIO:
      if (s_cfg.pin_bl_r >= 0) {
        gpio_set_level(s_cfg.pin_bl_r, ((on && level) ? 1 : 0) ^ (s_cfg.bl_active_low ? 1 : 0));
      }
      break;
    case LCD_BL_PWM:
      ledc_duty(LEDC_CH_R, s_cfg.bl_active_low ? (255 - level) : level);
      break;
    case LCD_BL_RGB:
      ledc_duty(LEDC_CH_R, s_cfg.bl_active_low ? (255 - r) : r);
      ledc_duty(LEDC_CH_G, s_cfg.bl_active_low ? (255 - g) : g);
      ledc_duty(LEDC_CH_B, s_cfg.bl_active_low ? (255 - b) : b);
      break;
    default:
      break;
  }
}

void
lcd_contrast(uint8_t duty)
{
  s_cfg.contrast = duty;
  ledc_duty(LEDC_CH_CONTRAST, duty);
}
