#pragma once
// Waveshare 32054 only. Numbers are ESP32-P4 GPIO numbers, never header positions.
// Leave J9 (I3C) empty. Pins 32/33 have external pull-ups on the board.
constexpr int KEY_PINS[4] = {2, 3, 4, 5};
constexpr int PIN_CLK=20, PIN_DIN=21, PIN_CS=22, PIN_DC=23, PIN_RST=32, PIN_BUSY=33;
