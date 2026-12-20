#pragma once
#include <math.h>
#include <stdint.h>

// 10 ms blocks. The envelope reaches zero at both ends of each note.
enum { RATE = 16000, FRAMES = 160, NOTE_BLOCKS = 35, PEAK = 8192 };
static inline void tone_block(int16_t *out, int hz, int block)
{
    for (int i = 0; i < FRAMES; ++i) {
        int n = block * FRAMES + i;
        int remaining = NOTE_BLOCKS * FRAMES - 1 - n;
        int ramp = n < remaining ? n : remaining;
        if (ramp > 2 * FRAMES) ramp = 2 * FRAMES;
        float gain = (float)ramp / (2 * FRAMES);
        int16_t sample = (int16_t)(PEAK * gain * sinf(6.28318530718f * hz * n / RATE));
        out[2 * i] = out[2 * i + 1] = sample;
    }
}
