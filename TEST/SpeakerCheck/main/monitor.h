#pragma once
#include "recording.h"

// ES8311 DAC 0x32. Each slider step is 0.5 dB; 64 restores the tested -18 dB.
// Zero additionally sets DAC mute. No positive DAC gain.
static inline uint8_t volume_register(int percent)
{
    return percent > 0 && percent <= 100 ? 0xbf - (100 - percent) : 0;
}

// No designated quiet interval in manual mode. Limit gain on very quiet takes.
static inline int manual_divisor(level_t audio)
{
    int floor = audio.active < 24 ? PEAK / 8 : PEAK / 64;
    int target = 4 * audio.active;
    return target > floor ? target : floor;
}
