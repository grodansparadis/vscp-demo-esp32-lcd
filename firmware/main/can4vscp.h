/*
  can4vscp.h - CAN4VSCP transport (VSCP Level I events on a CAN bus)

  VSCP ESP32 LCD display demo (vscp-demo-esp32-lcd)

  CAN4VSCP is VSCP on CAN: every VSCP Level I event is one CAN frame with an
  extended (29-bit) id, at 125 kbit/s. The id holds the priority, the class,
  the type and the sender's nickname (an 8-bit address); the frame's data
  bytes (0-8) are the event's data. See
  https://grodansparadis.github.io/vscp-doc-spec/#/./vscp_over_can_can4vscp

  The ESP32 has a CAN controller built in (Espressif calls it TWAI, "Two-Wire
  Automotive Interface"). It only needs a CAN transceiver chip, such as the
  SN65HVD230, between two GPIOs and the bus wires (CANH, CANL).

  This module:
    - finds out if a transceiver is mounted (can4vscp_detect()),
    - starts the TWAI driver and two tasks, one that receives and one that
      sends frames,
    - hands received events to handle_incoming_event() (display and node),
      as the other transports do,
    - sends the events of the node's Level I firmware (node.c).

  This file is part of the VSCP (https://www.vscp.org)

  The MIT License (MIT)
  Copyright (C) 2026 Ake Hedman, the VSCP project <info@vscp.org>
*/

#ifndef __CAN4VSCP_H__
#define __CAN4VSCP_H__

#include <stdbool.h>
#include <stdint.h>

#include <vscp.h>

// g_persistent.canMode
#define CAN4VSCP_MODE_OFF  0 // CAN is not used
#define CAN4VSCP_MODE_ON   1 // CAN is always used
#define CAN4VSCP_MODE_AUTO 2 // CAN is used if a transceiver is found at start

#define CAN4VSCP_BITRATE 125000 // Fixed by the CAN4VSCP specification

// Counters and state, shown on the web interface
typedef struct {
  bool active;          // The driver runs
  bool detected;        // A transceiver was found (auto mode)
  bool bus_off;         // The controller is bus off (too many errors)
  uint32_t rx_frames;   // Frames received
  uint32_t tx_frames;   // Frames sent
  uint32_t tx_errors;   // Frames that could not be sent
  uint32_t rx_overruns; // Frames lost because the receive queue was full
  uint16_t tec;         // Transmit error counter of the controller
  uint16_t rec;         // Receive error counter of the controller
} can4vscp_status_t;

/*!
  Find out if a CAN transceiver is connected to the RX pin.

  A transceiver drives its RX output high while the bus is idle (recessive).
  With no transceiver, the pin floats; the internal pull-down then reads it
  low. The pin is sampled for 20 ms: one high is enough.

  @param rx_gpio GPIO of the CAN RX signal
  @return true if a transceiver seems to be there
*/
bool
can4vscp_detect(int rx_gpio);

/*!
  Start CAN4VSCP according to g_persistent.canMode, canTxPin and canRxPin.
  Call it once at start, after node_start().

  @return true if CAN is used
*/
bool
can4vscp_start(void);

/*!
  @return true if CAN4VSCP runs
*/
bool
can4vscp_active(void);

/*!
  Send a VSCP Level I event on the CAN bus. The event is copied, so the
  caller keeps it. Events that don't fit in a CAN frame (Level II classes,
  more than 8 data bytes) are refused.

  @param pev Event to send
  @param nickname Sender nickname, put in the low 8 bits of the CAN id
  @return VSCP_ERROR_SUCCESS, or an error code
*/
int
can4vscp_send(const vscp_event_t *pev, uint8_t nickname);

/*!
  Get the counters and state.
*/
void
can4vscp_get_status(can4vscp_status_t *pstatus);

#endif
