#pragma once
#include <stdint.h>

// One synchronous full refresh of Waveshare 13353, monochrome V2 only.
// The caller owns 300 rows of 50 bytes, MSB at left, 1 = white.
// Serialize calls, enforce the refresh interval and latch failures in the caller.
// A non-OK result requires inspection before another attempt.
const char* epd_print(const uint8_t* frame);
