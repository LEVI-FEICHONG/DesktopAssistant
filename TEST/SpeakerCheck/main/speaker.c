// Waveshare ESP32-P4-WIFI6-DEV-KIT (32054). No network or storage.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/i2s_std.h"
#include "driver/uart.h"
#include "monitor.h"

#define AMP GPIO_NUM_53
#define PORT UART_NUM_0
#define TRY(expr) do { esp_err_t e = (expr); if (e != ESP_OK) return e; } while (0)
enum { DAC_VOLUME = 0x9b }; // -18 dB at 0.5 dB/step, 0xbf = unity
static i2c_master_bus_handle_t bus;
static i2c_master_dev_handle_t dev;
static i2s_chan_handle_t tx, rx;
static bool running, receiving, identified;
static int16_t *recording;
static int16_t stereo[2 * FRAMES];

static void event(const char *kind, int value)
{
    char line[64];
    int n = snprintf(line, sizeof line, "#SPK %s %d\r\n", kind, value);
    if (n > 0 && n < sizeof line) uart_write_bytes(PORT, line, n);
}

static esp_err_t put(uint8_t reg, uint8_t value)
{
    uint8_t pair[] = {reg, value};
    return i2c_master_transmit(dev, pair, sizeof pair, 100);
}

static esp_err_t expect(uint8_t reg, uint8_t mask, uint8_t expected)
{
    uint8_t value = 0;
    TRY(i2c_master_transmit_receive(dev, &reg, 1, &value, 1, 100));
    return (value & mask) == expected ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
}

// Configure and verify the input once, with the PGA and modulator powered
// down, serial output muted and RX stopped. Only the reference bias settles.
static esp_err_t prepare_input(void)
{
    static const uint8_t input[][2] = {
        {0x03,0x10}, {0x0a,0x4c}, {0x0d,0x01},
        {0x14,0x18}, {0x15,0x40}, {0x16,0x24}, {0x17,0xbf}, {0x18,0x00},
        {0x1b,0x0a}, {0x1c,0x6a},
    };
    for (size_t i = 0; i < sizeof input / sizeof input[0]; ++i)
        TRY(put(input[i][0], input[i][1]));
    vTaskDelay(pdMS_TO_TICKS(300));
    TRY(expect(0x31, 0x60, 0x60));
    TRY(expect(0x0a, 0x5f, 0x4c));
    TRY(expect(0x0e, 0x60, 0x60));
    TRY(expect(0x14, 0x5f, 0x18));
    TRY(expect(0x17, 0xff, 0xbf));
    event("PGA", 24);
    return ESP_OK;
}

static esp_err_t setup(bool mic)
{
    i2c_master_bus_config_t cfg = {
        .i2c_port=I2C_NUM_0, .sda_io_num=GPIO_NUM_7, .scl_io_num=GPIO_NUM_8,
        .clk_source=I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt=7,
        .flags.enable_internal_pullup=true,
    };
    i2c_device_config_t device = {
        .dev_addr_length=I2C_ADDR_BIT_LEN_7, .device_address=0x18, .scl_speed_hz=100000,
    };
    TRY(i2c_new_master_bus(&cfg, &bus));
    TRY(i2c_master_bus_add_device(bus, &device, &dev));
    TRY(expect(0xfd, 0xff, 0x83));
    TRY(expect(0xfe, 0xff, 0x11));
    identified = true;
    event("ID", 0x8311);

    i2s_chan_config_t channel = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    channel.dma_desc_num = 4;
    channel.dma_frame_num = FRAMES;
    channel.auto_clear = true;
    TRY(i2s_new_channel(&channel, &tx, mic ? &rx : NULL));
    i2s_std_config_t i2s = {
        .clk_cfg=I2S_STD_CLK_DEFAULT_CONFIG(RATE),
        .slot_cfg=I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO),
        .gpio_cfg={.mclk=GPIO_NUM_13, .bclk=GPIO_NUM_12, .ws=GPIO_NUM_10,
                   .dout=GPIO_NUM_9, .din=mic ? GPIO_NUM_11 : I2S_GPIO_UNUSED},
    };
    TRY(i2s_channel_init_std_mode(tx, &i2s));
    if (mic) TRY(i2s_channel_init_std_mode(rx, &i2s));
    TRY(i2s_channel_enable(tx));
    running = true;

    // ES8311 register map, rev 10.0. MCLK=256*Fs, codec slave, 16-bit I2S.
    // Keep ADC clocks off, SDP out muted, PGA and modulator powered down.
    static const uint8_t init[][2] = {
        {0x0d,0xfa}, {0x44,0x08}, {0x44,0x08}, {0x01,0x30}, {0x02,0x00},
        {0x04,0x20}, {0x05,0x00}, {0x06,0x03}, {0x07,0x00}, {0x08,0xff},
        {0x10,0x1f}, {0x11,0x7f}, {0x00,0x80}, {0x01,0x35},
        {0x09,0x0c}, {0x0a,0x40}, {0x0e,0x62}, {0x14,0x00},
        {0x31,0x60}, {0x32,DAC_VOLUME}, {0x34,0x00}, {0x37,0x08},
        {0x13,0x10}, {0x0d,0x31}, {0x12,0x00},
    };
    for (size_t i = 0; i < sizeof init / sizeof init[0]; ++i)
        TRY(put(init[i][0], init[i][1]));
    vTaskDelay(pdMS_TO_TICKS(150));
    TRY(expect(0x0a, 0x40, 0x40));
    TRY(expect(0x0e, 0x60, 0x60));
    TRY(expect(0x12, 0x02, 0));
    TRY(expect(0x32, 0xff, DAC_VOLUME));
    event("VOLUME", -18);
    return mic ? prepare_input() : ESP_OK;
}

static esp_err_t stream(int hz, int blocks)
{
    int16_t frame[FRAMES * 2] = {0};
    for (int b = 0; b < blocks; ++b) {
        if (hz) tone_block(frame, hz, b);
        size_t written = 0;
        TRY(i2s_channel_write(tx, frame, sizeof frame, &written, 250));
        if (written != sizeof frame) return ESP_ERR_INVALID_SIZE;
    }
    return ESP_OK;
}

static esp_err_t enable_speaker(int volume)
{
    TRY(expect(0x0a, 0x40, 0x40));
    TRY(expect(0x0e, 0x60, 0x60));
    TRY(stream(0, 15));
    TRY(put(0x31, volume ? 0 : 0x60));
    TRY(expect(0x31, 0x60, volume ? 0 : 0x60));
    TRY(gpio_set_level(AMP, 1));
    return stream(0, 15);
}

static esp_err_t play(void)
{
    TRY(setup(false));
    TRY(enable_speaker(64));
    for (int repeat = 0; repeat < 2; ++repeat) {
        for (int hz = 440; hz <= 880; hz += 220) {
            event("TONE", hz);
            TRY(stream(hz, NOTE_BLOCKS));
            TRY(stream(0, 16));
        }
        TRY(stream(0, 60));
    }
    return ESP_OK;
}

static esp_err_t read_block(void)
{
    size_t bytes = 0;
    TRY(i2s_channel_read(rx, stereo, sizeof stereo, &bytes, 250));
    return bytes == sizeof stereo ? ESP_OK : ESP_ERR_INVALID_SIZE;
}

// One-byte commands in interactive mode only. A lost host ends the session.
static TickType_t last_contact;
static bool quitting;
static int control(int wait_ms)
{
    uint8_t key;
    if (uart_read_bytes(PORT, &key, 1, pdMS_TO_TICKS(wait_ms)) == 1) {
        last_contact = xTaskGetTickCount();
        if (key == '.') event("PONG", 1);
        if (key == 'q') quitting = true;
        return key;
    }
    if (xTaskGetTickCount() - last_contact >= pdMS_TO_TICKS(12000)) quitting = true;
    return -1;
}

static esp_err_t capture(int *length)
{
    // Start only the capture path. Setup, settling and gain reporting are
    // complete before the host is allowed to issue the first record command.
    TRY(expect(0x31, 0x60, 0x60));
    TRY(put(0x01, 0x3f));
    TRY(put(0x0e, 0x02));
    TRY(put(0x0a, 0x0c));
    TRY(expect(0x0a, 0x5f, 0x0c));
    TRY(i2s_channel_enable(rx));
    receiving = true;
    int peak = 0;
    if (length) event("REC", 0);
    for (int pos = 0; pos < TOTAL_SAMPLES; pos += FRAMES) {
        if (!length && pos % RATE == 0) {
            if (pos < QUIET_SAMPLES) event("QUIET", (QUIET_SAMPLES - pos) / RATE);
            else event("SPEAK", (TOTAL_SAMPLES - pos) / RATE);
        }
        TRY(read_block());
        for (int i = 0; i < FRAMES; ++i) {
            int x = stereo[2*i];
            recording[pos+i] = x;
            if (abs(x) > peak) peak = abs(x);
        }
        if (length) {
            *length = pos + FRAMES;
            if (*length % (RATE / 10) == 0) {
                event("METER", peak);
                event("REC", *length / (RATE / 1000));
                peak = 0;
            }
            if (control(0) == 's' || quitting) break;
        }
    }

    TRY(put(0x0a, 0x4c));
    TRY(put(0x0e, 0x62));
    TRY(put(0x01, 0x35));
    TRY(expect(0x0a, 0x40, 0x40));
    TRY(expect(0x0e, 0x60, 0x60));
    // Overwrite all four DMA descriptors with muted data, including queued blocks.
    for (int b = 0; b < 8; ++b) TRY(read_block());
    TRY(i2s_channel_disable(rx));
    receiving = false;
    event("MIC_OFF", length ? *length : TOTAL_SAMPLES);
    return ESP_OK;
}

static esp_err_t loopback(void)
{
    recording = calloc(TOTAL_SAMPLES, sizeof *recording);
    if (!recording) return ESP_ERR_NO_MEM;
    TRY(setup(true));
    TRY(capture(NULL));
    level_t quiet = measure(recording, QUIET_SAMPLES);
    level_t speech = measure(recording + QUIET_SAMPLES, TOTAL_SAMPLES - QUIET_SAMPLES);
    event("QUIET_RMS", quiet.rms);
    event("SPEECH_RMS", speech.rms);
    event("PEAK", quiet.peak > speech.peak ? quiet.peak : speech.peak);
    event("CLIPS", quiet.clips + speech.clips);
    event("QUIET_ACTIVE", quiet.active);
    event("SPEECH_ACTIVE", speech.active);
    int divisor = playback_divisor(quiet, speech);
    TRY(enable_speaker(64));
    event("REF", 440);
    TRY(stream(440, NOTE_BLOCKS));
    TRY(stream(0, 40));
    event("REPLAY", SECONDS);
    int64_t sum = 0, squares = 0;
    int peak = 0;
    for (int pos = 0; pos < TOTAL_SAMPLES; pos += FRAMES) {
        replay_block(stereo, recording, pos, divisor);
        for (int i = 0; i < FRAMES; ++i) {
            int x = stereo[2*i];
            if (abs(x) > peak) peak = abs(x);
            if (pos >= QUIET_SAMPLES) {
                sum += x;
                squares += x*x;
            }
        }
        size_t bytes = 0;
        TRY(i2s_channel_write(tx, stereo, sizeof stereo, &bytes, 250));
        if (bytes != sizeof stereo) return ESP_ERR_INVALID_SIZE;
    }
    TRY(stream(0, 40));
    event("OUT_RMS", ac_rms(sum, squares, TOTAL_SAMPLES - QUIET_SAMPLES));
    event("OUT_PEAK", peak);
    event("REF", 880);
    TRY(stream(880, NOTE_BLOCKS));
    return stream(0, 20);
}

static int web_volume = 64;

static esp_err_t adjust(int percent, bool playing)
{
    uint8_t reg = volume_register(percent);
    TRY(put(0x32, reg));
    TRY(expect(0x32, 0xff, reg));
    if (playing && (!web_volume || !percent)) {
        TRY(put(0x31, percent ? 0 : 0x60));
        TRY(expect(0x31, 0x60, percent ? 0 : 0x60));
    }
    web_volume = percent;
    event("VOL", percent);
    return ESP_OK;
}

static esp_err_t preview(int length)
{
    int divisor = manual_divisor(measure(recording, length));
    TRY(enable_speaker(web_volume));
    event("PLAY", 0);
    for (int pos = 0; pos < length; pos += FRAMES) {
        int key = control(0);
        if (key == 's' || quitting) break;
        if (key >= 128 && key <= 228) TRY(adjust(key - 128, true));
        replay_block_n(stereo, recording, pos, divisor, length);
        size_t bytes = 0;
        TRY(i2s_channel_write(tx, stereo, sizeof stereo, &bytes, 250));
        if (bytes != sizeof stereo) return ESP_ERR_INVALID_SIZE;
        if ((pos + FRAMES) % (RATE / 10) == 0) event("PLAY", (pos + FRAMES) / (RATE / 1000));
    }
    TRY(stream(0, 6));
    TRY(gpio_set_level(AMP, 0));
    TRY(put(0x31, 0x60));
    wipe_audio(stereo, FRAMES * 2);
    return ESP_OK;
}

static esp_err_t interactive(void)
{
    recording = calloc(TOTAL_SAMPLES, sizeof *recording);
    if (!recording) return ESP_ERR_NO_MEM;
    TRY(setup(true));
    int length = 0;
    last_contact = xTaskGetTickCount();
    event("WEB", 2);
    while (!quitting) {
        int key = control(100);
        if (key >= 128 && key <= 228) {
            TRY(adjust(key - 128, false));
        } else if (key == 'r' || key == 'c') {
            wipe_audio(recording, TOTAL_SAMPLES);
            wipe_audio(stereo, FRAMES * 2);
            length = 0;
            if (key == 'r') TRY(capture(&length));
            if (!quitting) event("IDLE", length / (RATE / 1000));
        } else if (key == 'p' && length > 0) {
            TRY(preview(length));
            if (!quitting) event("IDLE", length / (RATE / 1000));
        }
    }
    return ESP_OK;
}

static bool stop(void)
{
    bool ok = gpio_set_level(AMP, 0) == ESP_OK;
    if (identified) {
        if (rx) {
            ok &= put(0x0a, 0x4c) == ESP_OK;
            ok &= put(0x14, 0) == ESP_OK;
            ok &= put(0x0e, 0x62) == ESP_OK;
        }
        ok &= put(0x31, 0x60) == ESP_OK;
        ok &= put(0x32, 0) == ESP_OK;
        ok &= put(0x12, 0x02) == ESP_OK;
        ok &= put(0x0d, 0xfc) == ESP_OK;
        ok &= put(0x01, 0) == ESP_OK;
    }
    if (receiving) ok &= i2s_channel_disable(rx) == ESP_OK;
    if (running) ok &= i2s_channel_disable(tx) == ESP_OK;
    if (rx) ok &= i2s_del_channel(rx) == ESP_OK;
    if (tx) ok &= i2s_del_channel(tx) == ESP_OK;
    if (recording) {
        wipe_audio(stereo, 2 * FRAMES);
        wipe_audio(recording, TOTAL_SAMPLES);
        free(recording);
        recording = NULL;
    }
    if (dev) ok &= i2c_master_bus_rm_device(dev) == ESP_OK;
    if (bus) ok &= i2c_del_master_bus(bus) == ESP_OK;
    return ok;
}

void app_main(void)
{
    ESP_ERROR_CHECK(gpio_set_level(AMP, 0));
    ESP_ERROR_CHECK(gpio_set_direction(AMP, GPIO_MODE_OUTPUT));
    ESP_ERROR_CHECK(uart_driver_install(PORT, 1024, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_set_baudrate(PORT, 115200));
    // Boot is silent. Allow time for a local Enter, then accept one operation only.
    char line[16];
    size_t used = 0;
    bool armed = false, invalid = false;
    TickType_t start = xTaskGetTickCount();
    while (xTaskGetTickCount() - start < pdMS_TO_TICKS(120000)) {
        char ch;
        if (uart_read_bytes(PORT, &ch, 1, pdMS_TO_TICKS(250)) != 1) continue;
        if (ch == '\n' || ch == '\r') {
            line[used] = 0;
            if (!invalid && !strcmp(line, "SPK?")) {
                event("READY", 1);
                armed = true;
            } else if (armed && !invalid && (!strcmp(line, "SPK PLAY") ||
                       !strcmp(line, "SPK RECORD 8") || !strcmp(line, "SPK WEB"))) {
                bool mic = !strcmp(line, "SPK RECORD 8");
                bool web = !strcmp(line, "SPK WEB");
                esp_err_t result = web ? interactive() : mic ? loopback() : play();
                bool stopped = stop();
                if (result != ESP_OK || !stopped) event("ERROR", result != ESP_OK ? result : ESP_FAIL);
                else if (web) event("BYE", 1);
                else if (mic) event("CLEARED", TOTAL_SAMPLES);
                else event("TX_DONE", 6);
                return;
            }
            used = 0;
            invalid = false;
        } else if (used == sizeof line - 1 || ch < ' ' || ch > '~') {
            invalid = true;
        } else line[used++] = ch;
    }
}
