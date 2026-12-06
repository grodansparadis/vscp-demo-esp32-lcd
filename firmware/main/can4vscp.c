/*
  can4vscp.c - CAN4VSCP transport (VSCP Level I events on a CAN bus)

  VSCP ESP32 LCD display demo (vscp-demo-esp32-lcd)

  How it works (see can4vscp.h for what CAN4VSCP is):

    Receiving
      The TWAI driver calls rx_done_isr() from an interrupt when a frame has
      arrived. Code in an interrupt must be short and must not block, so it
      only copies the frame into a FreeRTOS queue (s_rxq). The task
      can4vscp_rx_task() waits on that queue, turns each frame into a VSCP
      event and gives it to handle_incoming_event() in main.c, which feeds
      the display and the node.

    Sending
      can4vscp_send() turns the event into a frame and puts it on another
      queue (s_txq), so the caller never waits for the bus. The task
      can4vscp_tx_task() takes frames from that queue and gives them to the
      driver one at a time. The driver keeps a pointer to the frame until
      it is sent, so the task waits for "all done" before it reuses it.

    Errors
      A CAN controller that sees too many errors (no other node on the bus,
      a missing terminator, a short circuit) switches itself off: "bus
      off". state_change_isr() notices it and the rx task starts a recovery,
      so the node comes back by itself when the bus is fixed.

  This file is part of the VSCP (https://www.vscp.org)

  The MIT License (MIT)
  Copyright (C) 2026 Ake Hedman, the VSCP project <info@vscp.org>
*/

#include <string.h>

#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>

#include <driver/gpio.h>
#include <esp_log.h>
#include <esp_twai.h>
#include <esp_twai_onchip.h>

#include "vscp-compiler.h"
#include "vscp-projdefs.h"

#include <vscp-firmware-helper.h>
#include <vscp.h>

#include "can4vscp.h"
#include "main.h"

static const char *TAG = "can4vscp";

#define RX_QUEUE_SIZE 32 // Frames waiting for the rx task
#define TX_QUEUE_SIZE 32 // Frames waiting for the tx task
#define TASK_STACK    4096
#define TASK_PRIORITY 6   // Above the node task (5): frames must not wait
#define TX_DONE_WAIT  500 // ms to wait for a frame to leave (retries included)
#define TX_RETRIES    8   // Hardware retries of a frame nobody acknowledges

// CAN4VSCP id bits (29-bit extended id)
//   28-26 priority, 25 hard coded, 24-16 class (9 bits), 15-8 type, 7-0 nickname
#define ID_PRIORITY(id) (((id) >> 26) & 0x07)
#define ID_HARDCODED    (1UL << 25)
#define ID_CLASS(id)    (((id) >> 16) & 0x1ff)
#define ID_TYPE(id)     (((id) >> 8) & 0xff)
#define ID_NICKNAME(id) ((id) & 0xff)

// One frame in a queue. Small and copied by value, so no memory to free.
typedef struct {
  uint32_t id;
  uint8_t len;
  uint8_t data[8];
} can_msg_t;

extern node_persistent_config_t g_persistent;

static twai_node_handle_t s_node;
static QueueHandle_t s_rxq;
static QueueHandle_t s_txq;
static can4vscp_status_t s_status;
static volatile bool s_recover; // Set in the interrupt, handled in the rx task

// ----------------------------------------------------------------------------
//                       Interrupt callbacks (keep short)
// ----------------------------------------------------------------------------

// A frame has arrived: copy it to the rx queue.
// IRAM_ATTR keeps the function in internal RAM, so it runs even while the
// flash is busy (for example while settings are written).
static bool IRAM_ATTR
rx_done_isr(twai_node_handle_t handle, const twai_rx_done_event_data_t *edata, void *user_ctx)
{
  uint8_t buf[8];
  twai_frame_t frame = { .buffer = buf, .buffer_len = sizeof(buf) };
  if (ESP_OK != twai_node_receive_from_isr(handle, &frame)) {
    return false;
  }

  // CAN4VSCP uses extended data frames only
  if (!frame.header.ide || frame.header.rtr) {
    return false;
  }

  can_msg_t msg = { .id = frame.header.id, .len = (frame.header.dlc > 8) ? 8 : frame.header.dlc };
  memcpy(msg.data, buf, msg.len);

  // Tell FreeRTOS if a task with higher priority than the interrupted one
  // was woken, so it switches to it when the interrupt ends.
  BaseType_t woken = pdFALSE;
  if (pdTRUE != xQueueSendFromISR(s_rxq, &msg, &woken)) {
    s_status.rx_overruns++;
  }
  return (pdTRUE == woken);
}

// A frame has left, or failed after the retries (nobody acknowledged it:
// no other node on the bus, or no transceiver)
static bool IRAM_ATTR
tx_done_isr(twai_node_handle_t handle, const twai_tx_done_event_data_t *edata, void *user_ctx)
{
  if (edata->is_tx_success) {
    s_status.tx_frames++;
  }
  else {
    s_status.tx_errors++;
  }
  return false;
}

// The controller's error state changed (active, warning, passive, bus off)
static bool IRAM_ATTR
state_change_isr(twai_node_handle_t handle, const twai_state_change_event_data_t *edata, void *user_ctx)
{
  s_status.bus_off = (TWAI_ERROR_BUS_OFF == edata->new_sta);
  if (s_status.bus_off) {
    s_recover = true;
  }
  return false;
}

// ----------------------------------------------------------------------------
//                                   Tasks
// ----------------------------------------------------------------------------

// Received frames -> VSCP events -> display and node
static void
can4vscp_rx_task(void *arg)
{
  can_msg_t msg;
  uint8_t data[8];

  for (;;) {
    if (pdTRUE == xQueueReceive(s_rxq, &msg, pdMS_TO_TICKS(100))) {
      s_status.rx_frames++;

      // A stack event pointing at a stack buffer: handle_incoming_event()
      // copies what it keeps.
      vscp_event_t ev;
      memset(&ev, 0, sizeof(ev));
      ev.head       = (uint16_t) (ID_PRIORITY(msg.id) << 5) | ((msg.id & ID_HARDCODED) ? VSCP_HEADER_HARD_CODED : 0);
      ev.year       = 0xffff; // CAN frames carry no date/time
      ev.month      = 0xff;
      ev.vscp_class = ID_CLASS(msg.id);
      ev.vscp_type  = ID_TYPE(msg.id);
      ev.GUID[15]   = ID_NICKNAME(msg.id); // Level I: the sender is known by its nickname
      ev.sizeData   = msg.len;
      memcpy(data, msg.data, msg.len);
      ev.pdata = msg.len ? data : NULL;

      handle_incoming_event(&ev, CH_CAN);
    }

    if (s_recover) {
      // Bus off: the controller stopped. Recovery waits for 128 idle
      // periods on the bus and then starts it again.
      s_recover = false;
      ESP_LOGW(TAG, "Bus off, recovering");
      twai_node_recover(s_node);
    }
  }
}

// Frames to send -> driver, one at a time
static void
can4vscp_tx_task(void *arg)
{
  // The driver uses this frame (and its buffer) until the frame has been
  // sent, so they are static and only reused after "all done".
  static uint8_t buf[8];
  static twai_frame_t frame;
  can_msg_t msg;

  for (;;) {
    if (pdTRUE != xQueueReceive(s_txq, &msg, portMAX_DELAY)) {
      continue;
    }

    memset(&frame, 0, sizeof(frame));
    memcpy(buf, msg.data, msg.len);
    frame.header.id  = msg.id;
    frame.header.ide = 1; // Extended id
    frame.header.dlc = msg.len;
    frame.buffer     = buf;
    frame.buffer_len = msg.len;

    if (ESP_OK != twai_node_transmit(s_node, &frame, 0)) {
      s_status.tx_errors++; // Bus off, or the driver queue is full
      continue;
    }

    // Wait until the frame has left, or failed after TX_RETRIES.
    // tx_done_isr() counts it.
    if (ESP_OK != twai_node_transmit_wait_all_done(s_node, TX_DONE_WAIT)) {
      // Still in use by the driver (bus off): wait before buf is reused
      twai_node_transmit_wait_all_done(s_node, -1);
    }
  }
}

// ----------------------------------------------------------------------------
//                                  Public
// ----------------------------------------------------------------------------

bool
can4vscp_detect(int rx_gpio)
{
  if (!GPIO_IS_VALID_GPIO(rx_gpio)) {
    return false;
  }

  gpio_reset_pin(rx_gpio);
  gpio_set_direction(rx_gpio, GPIO_MODE_INPUT);
  gpio_set_pull_mode(rx_gpio, GPIO_PULLDOWN_ONLY);
  vTaskDelay(pdMS_TO_TICKS(2)); // Let the pull-down discharge the pin

  bool high = false;
  for (int i = 0; (i < 20) && !high; i++) {
    high = gpio_get_level(rx_gpio);
    vTaskDelay(pdMS_TO_TICKS(1));
  }

  gpio_reset_pin(rx_gpio); // The TWAI driver sets the pin up again
  return high;
}

bool
can4vscp_start(void)
{
  if (CAN4VSCP_MODE_OFF == g_persistent.canMode) {
    ESP_LOGI(TAG, "CAN4VSCP is off");
    return false;
  }

  if (g_persistent.canTxPin == g_persistent.canRxPin) {
    ESP_LOGE(TAG, "CAN TX and RX must be different GPIOs");
    return false;
  }

  if (CAN4VSCP_MODE_AUTO == g_persistent.canMode) {
    s_status.detected = can4vscp_detect(g_persistent.canRxPin);
    if (!s_status.detected) {
      ESP_LOGI(TAG, "No CAN transceiver on GPIO%d, CAN4VSCP not used", g_persistent.canRxPin);
      return false;
    }
    ESP_LOGI(TAG, "CAN transceiver found on GPIO%d", g_persistent.canRxPin);
  }

  twai_onchip_node_config_t cfg = {
    .io_cfg.tx                = g_persistent.canTxPin,
    .io_cfg.rx                = g_persistent.canRxPin,
    .io_cfg.quanta_clk_out    = -1,
    .io_cfg.bus_off_indicator = -1,
    .bit_timing.bitrate       = CAN4VSCP_BITRATE,
    .fail_retry_cnt           = TX_RETRIES,
    .tx_queue_depth           = 1, // Our own queue (s_txq) holds the rest
  };

  esp_err_t rv = twai_new_node_onchip(&cfg, &s_node);
  if (ESP_OK != rv) {
    ESP_LOGE(TAG, "Could not create the TWAI node (%s)", esp_err_to_name(rv));
    return false;
  }

  s_rxq = xQueueCreate(RX_QUEUE_SIZE, sizeof(can_msg_t));
  s_txq = xQueueCreate(TX_QUEUE_SIZE, sizeof(can_msg_t));
  if ((NULL == s_rxq) || (NULL == s_txq)) {
    ESP_LOGE(TAG, "Out of memory");
    return false;
  }

  twai_event_callbacks_t cbs = {
    .on_rx_done      = rx_done_isr,
    .on_tx_done      = tx_done_isr,
    .on_state_change = state_change_isr,
  };
  twai_node_register_event_callbacks(s_node, &cbs, NULL);

  rv = twai_node_enable(s_node);
  if (ESP_OK != rv) {
    ESP_LOGE(TAG, "Could not start the TWAI node (%s)", esp_err_to_name(rv));
    return false;
  }

  xTaskCreate(can4vscp_rx_task, "can-rx", TASK_STACK, NULL, TASK_PRIORITY, NULL);
  xTaskCreate(can4vscp_tx_task, "can-tx", TASK_STACK, NULL, TASK_PRIORITY, NULL);

  s_status.active = true;
  ESP_LOGI(TAG,
           "CAN4VSCP started: TX GPIO%d, RX GPIO%d, %d kbit/s",
           g_persistent.canTxPin,
           g_persistent.canRxPin,
           CAN4VSCP_BITRATE / 1000);
  return true;
}

bool
can4vscp_active(void)
{
  return s_status.active;
}

int
can4vscp_send(const vscp_event_t *pev, uint8_t nickname)
{
  if (NULL == pev) {
    return VSCP_ERROR_INVALID_POINTER;
  }
  if (!s_status.active) {
    return VSCP_ERROR_NOT_OPEN;
  }

  // Only Level I events fit in a CAN frame
  if ((pev->vscp_class >= 512) || (pev->sizeData > 8) || (pev->sizeData && (NULL == pev->pdata))) {
    return VSCP_ERROR_PARAMETER;
  }

  can_msg_t msg;
  msg.id = ((uint32_t) ((pev->head >> 5) & 0x07) << 26) | ((pev->head & VSCP_HEADER_HARD_CODED) ? ID_HARDCODED : 0) |
           ((uint32_t) (pev->vscp_class & 0x1ff) << 16) | ((uint32_t) (pev->vscp_type & 0xff) << 8) | nickname;
  msg.len = (uint8_t) pev->sizeData;
  if (msg.len) {
    memcpy(msg.data, pev->pdata, msg.len);
  }

  if (pdTRUE != xQueueSend(s_txq, &msg, 0)) {
    s_status.tx_errors++;
    return VSCP_ERROR_TRM_FULL;
  }
  return VSCP_ERROR_SUCCESS;
}

void
can4vscp_get_status(can4vscp_status_t *pstatus)
{
  if (NULL == pstatus) {
    return;
  }
  *pstatus = s_status;
  if (s_status.active) {
    twai_node_status_t st;
    if (ESP_OK == twai_node_get_info(s_node, &st, NULL)) {
      pstatus->tec     = st.tx_error_count;
      pstatus->rec     = st.rx_error_count;
      pstatus->bus_off = (TWAI_ERROR_BUS_OFF == st.state);
    }
  }
}
