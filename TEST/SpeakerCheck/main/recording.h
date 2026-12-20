#pragma once
#include <stddef.h>
#include "tone.h"

enum { QUIET_SECONDS = 2, SPEECH_SECONDS = 6, SECONDS = QUIET_SECONDS + SPEECH_SECONDS,
       QUIET_SAMPLES = QUIET_SECONDS * RATE, TOTAL_SAMPLES = SECONDS * RATE };
_Static_assert(QUIET_SAMPLES % FRAMES == 0 && TOTAL_SAMPLES % FRAMES == 0, "partial block");

typedef struct {
    int rms, peak, clips, active;
} level_t;

// Convert before multiplication to avoid overflow for 96000 full-scale samples.
static inline int ac_rms(int64_t sum, int64_t squares, int count)
{
    double mean = (double)sum / count;
    double variance = (double)squares / count - mean * mean;
    return variance > 0 ? (int)(sqrt(variance) + 0.5) : 0;
}

// Keep only levels, never individual frames. The 90th percentile of 50 ms
// windows tracks active speech without relying on the largest single sample.
static inline level_t measure(const int16_t *samples, int count)
{
    enum { WINDOW = RATE / 20 };
    uint16_t levels[TOTAL_SAMPLES / WINDOW];
    int windows = 0;
    int64_t sum = 0, squares = 0;
    int64_t part_sum = 0, part_squares = 0;
    level_t level = {0};
    for (int i = 0; i < count; ++i) {
        int x = samples[i];
        int magnitude = x < 0 ? -x : x;
        if (magnitude > level.peak) level.peak = magnitude;
        if (x == INT16_MAX || x == INT16_MIN) level.clips++;
        part_sum += x;
        part_squares += x * x;
        if ((i+1) % WINDOW == 0) {
            int rms = ac_rms(part_sum, part_squares, WINDOW);
            int k = windows++;
            while (k && levels[k-1] > rms) {
                levels[k] = levels[k-1];
                --k;
            }
            levels[k] = rms;
            sum += part_sum;
            squares += part_squares;
            part_sum = part_squares = 0;
        }
    }
    level.rms = ac_rms(sum + part_sum, squares + part_squares, count);
    level.active = windows ? levels[(9*windows - 1) / 10] : level.rms;
    return level;
}

// Aim for PEAK / 4 RMS in active windows. Apply one gain to both sections.
static inline int playback_divisor(level_t quiet, level_t speech)
{
    int target = 4 * speech.active;
    int floor = speech.active > quiet.active ? PEAK / 64 : PEAK;
    return target > floor ? target : floor;
}

static inline void replay_block_n(int16_t *frame, const int16_t *samples, int pos, int divisor, int length)
{
    for (int i = 0; i < FRAMES; ++i) {
        int n = pos + i;
        int sample = samples[n] * PEAK / divisor;
        // Linear below half peak, continuous soft limit above it.
        int magnitude = sample < 0 ? -sample : sample;
        if (magnitude > PEAK / 2) {
            magnitude = PEAK - (PEAK / 2) * (PEAK / 2) / magnitude;
            sample = sample < 0 ? -magnitude : magnitude;
        }
        if (n < FRAMES) sample = sample * n / FRAMES;
        if (n >= length - FRAMES) sample = sample * (length - 1 - n) / FRAMES;
        frame[2*i] = frame[2*i+1] = (int16_t)sample;
    }
}

static inline void replay_block(int16_t *frame, const int16_t *samples, int pos, int divisor)
{
    replay_block_n(frame, samples, pos, divisor, TOTAL_SAMPLES);
}

static inline void wipe_audio(int16_t *data, size_t count)
{
    volatile int16_t *p = data;
    for (size_t i = 0; i < count; ++i) p[i] = 0;
}
