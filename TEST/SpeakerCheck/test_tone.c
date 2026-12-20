// Host test of the same PCM generator compiled for the ESP32-P4.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "main/recording.h"
#include "main/monitor.h"

static void check_manual(void)
{
    assert(volume_register(64) == 0x9b && volume_register(76) == 0xa7);
    assert(volume_register(88) == 0xb3 && volume_register(100) == 0xbf);
    assert(volume_register(0) == 0 && volume_register(101) == 0);
    for (int n = 1; n <= 100; ++n) assert(volume_register(n) > volume_register(n-1));
    // Three blocks leave one at full gain between the two 10 ms fades.
    enum { LENGTH = 3 * FRAMES };
    int16_t take[LENGTH], frame[2 * FRAMES];
    for (int i = 0; i < LENGTH; ++i) take[i] = i%2 ? 300 : -300;
    int divisor = manual_divisor(measure(take, LENGTH));
    int ramp = 2048 * (FRAMES - 1) / FRAMES;
    replay_block_n(frame, take, 0, divisor, LENGTH);
    assert(!frame[0] && abs(frame[2*FRAMES-2]) == ramp);
    replay_block_n(frame, take, FRAMES, divisor, LENGTH);
    assert(measure(frame, 2*FRAMES).rms == 2048);
    replay_block_n(frame, take, 2*FRAMES, divisor, LENGTH);
    assert(abs(frame[0]) == ramp && !frame[2*FRAMES-1]);
    puts("manual: mute, DAC range, variable duration fade and gain passed");
}

static void check_loopback(void)
{
    static int16_t samples[TOTAL_SAMPLES];
    int16_t frame[2 * FRAMES];
    assert(QUIET_SAMPLES == 32000 && TOTAL_SAMPLES == 128000);
    for (int i = 0; i < QUIET_SAMPLES; i++) samples[i] = i % 2 ? 80 : 120;
    for (int i = QUIET_SAMPLES; i < TOTAL_SAMPLES; i++) samples[i] = i % 2 ? -300 : 300;
    level_t q = measure(samples, QUIET_SAMPLES);
    level_t s = measure(samples + QUIET_SAMPLES, TOTAL_SAMPLES - QUIET_SAMPLES);
    assert(q.rms == 20 && q.peak == 120 && s.rms == 300 && s.clips == 0);
    assert(playback_divisor(q, q) == PEAK);
    replay_block(frame, samples, QUIET_SAMPLES, playback_divisor(q, s));
    assert(measure(frame, 2*FRAMES).rms == 2048);
    for (int i = QUIET_SAMPLES; i < TOTAL_SAMPLES; i++) samples[i] = i % 2 ? INT16_MIN : INT16_MAX;
    s = measure(samples + QUIET_SAMPLES, TOTAL_SAMPLES - QUIET_SAMPLES);
    assert(s.peak == 32768 && s.clips == 96000 && s.rms == 32768);
    int divisor = playback_divisor(q, s);
    for (int pos = 0; pos < TOTAL_SAMPLES; pos += FRAMES) {
        replay_block(frame, samples, pos, divisor);
        for (int i = 0; i < FRAMES; i++) {
            assert(frame[2*i] == frame[2*i+1] && abs(frame[2*i]) <= PEAK);
            if (pos+i == 0 || pos+i == TOTAL_SAMPLES-1) assert(frame[2*i] == 0);
        }
    }
    for (int i = 0; i < TOTAL_SAMPLES; i++) samples[i] = INT16_MIN;
    assert(measure(samples, TOTAL_SAMPLES).rms == 0);
    wipe_audio(samples, TOTAL_SAMPLES);
    for (int i = 0; i < TOTAL_SAMPLES; i++) assert(!samples[i]);
    puts("8 s loopback: DC, AC RMS, clipping, gain, peak limit, channels, fade and wipe passed");
}

// Synthetic take matching the reported levels. A single transient must not
// suppress six seconds of otherwise audible low-level speech.
static int check_transient(void)
{
    static int16_t samples[TOTAL_SAMPLES];
    int16_t frame[2*FRAMES];
    for (int i = 0; i < TOTAL_SAMPLES; ++i) {
        int amplitude = i < QUIET_SAMPLES ? 53 : 88;
        samples[i] = i % 2 ? amplitude : -amplitude;
    }
    samples[1000] = 26623;
    level_t q = measure(samples, QUIET_SAMPLES);
    level_t s = measure(samples + QUIET_SAMPLES, TOTAL_SAMPLES - QUIET_SAMPLES);
    int divisor = playback_divisor(q, s);
    replay_block(frame, samples, QUIET_SAMPLES, divisor);
    int output = measure(frame, 2*FRAMES).rms;
    printf("Transient test: quiet %d, speech %d, peak %d, speech output %d\n",
           q.rms, s.rms, q.peak, output);
    if (output < 1400 || output > 2600) return 1;
    replay_block(frame, samples, 960, divisor);
    return measure(frame, 2*FRAMES).peak > 8192;
}

int main(void)
{
    for (int hz = 440; hz <= 880; hz += 220) {
        int peak = 0, crossings = 0, prev = 0;
        for (int b = 0; b < NOTE_BLOCKS; ++b) {
            int16_t frame[2 * FRAMES];
            tone_block(frame, hz, b);
            for (int i = 0; i < FRAMES; ++i) {
                int value = frame[2*i];
                assert(value == frame[2*i+1]);
                if (!b && !i) assert(value == 0);
                if (value > 0 && prev <= 0) crossings++;
                if (abs(value) > peak) peak = abs(value);
                prev = value;
            }
        }
        assert(prev == 0 && peak <= 8192 && peak >= 8190);
        assert(crossings * RATE == hz * FRAMES * NOTE_BLOCKS);
        printf("%d Hz, %d cycles, peak %d, zero ends, matched channels\n", hz, crossings, peak);
    }
    check_loopback();
    check_manual();
    return check_transient();
}
