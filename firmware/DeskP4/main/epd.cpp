#include "epd.h"
#include "pins.h"

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {
constexpr int kRowBytes = 400 / 8;
constexpr int kRows = 300;
constexpr gpio_num_t cs = static_cast<gpio_num_t>(PIN_CS);
constexpr gpio_num_t dc = static_cast<gpio_num_t>(PIN_DC);
constexpr gpio_num_t resetPin = static_cast<gpio_num_t>(PIN_RST);
constexpr gpio_num_t busy = static_cast<gpio_num_t>(PIN_BUSY);

bool valid_wiring() {
    const int pins[] = {PIN_CLK, PIN_DIN, PIN_CS, PIN_DC, PIN_RST, PIN_BUSY};
    for (int i = 0; i < 6; ++i) {
        const int pin = pins[i];
        if (pin < 0 || pin >= GPIO_NUM_MAX || !GPIO_IS_VALID_GPIO(pin)) return false;
        if (i != 5 && !GPIO_IS_VALID_OUTPUT_GPIO(pin)) return false;
        for (int j = 0; j < i; ++j) {
            if (pin == pins[j]) return false;
        }
    }
    return true;
}

void wait_ms(unsigned ms) {
    // One extra tick avoids undershooting a settling interval at a tick boundary.
    vTaskDelay(pdMS_TO_TICKS(ms) + 1);
}

bool wait_busy(int level, int timeout_ms) {
    const int64_t end = esp_timer_get_time() + static_cast<int64_t>(timeout_ms) * 1000;
    do {
        if (gpio_get_level(busy) == level) return true;
        vTaskDelay(1);
    } while (esp_timer_get_time() < end);
    return gpio_get_level(busy) == level;
}

bool setup_controls() {
    // Preload high before enabling output. Keep CS deasserted between transfers.
    if (gpio_set_level(cs, 1) != ESP_OK || gpio_set_level(dc, 1) != ESP_OK ||
        gpio_set_level(resetPin, 1) != ESP_OK) return false;
    gpio_config_t outputs{};
    outputs.mode = GPIO_MODE_OUTPUT;
    outputs.pin_bit_mask = (1ULL << cs) | (1ULL << dc) | (1ULL << resetPin);
    if (gpio_config(&outputs) != ESP_OK) return false;
    gpio_config_t sense{};
    sense.mode = GPIO_MODE_INPUT;
    sense.pin_bit_mask = 1ULL << busy;
    sense.pull_up_en = GPIO_PULLUP_ENABLE; // An open BUSY line should fail closed.
    return gpio_config(&sense) == ESP_OK;
}

class Panel {
public:
    explicit Panel(spi_device_handle_t device) : device_(device) {}

    const char* print(const uint8_t* image) {
        if (gpio_set_level(resetPin, 1) != ESP_OK) return "GPIO_ERROR";
        wait_ms(100);
        if (gpio_set_level(resetPin, 0) != ESP_OK) return "GPIO_ERROR";
        esp_rom_delay_us(2000); // The V2 reset pulse is shorter than a 100 Hz tick.
        if (gpio_set_level(resetPin, 1) != ESP_OK) return "GPIO_ERROR";
        wait_ms(100);
        if (!wait_busy(0, 2000)) return "BUSY_STUCK_HIGH";
        if (!command(0x12)) return "SPI_RESET_FAILED";
        wait_ms(10);
        if (!wait_busy(0, 2000)) return "BUSY_STUCK_HIGH";

        // Register values for the 400 x 300 monochrome V2, X in bytes, Y in rows.
        struct Setting { uint8_t reg, length, payload[4]; };
        static constexpr Setting setup[] = {
            {0x21, 2, {0x40, 0x00}},             // display update control
            {0x3C, 1, {0x05}},                   // border
            {0x11, 1, {0x03}},                   // increment both axes, X first
            {0x44, 2, {0x00, 0x31}},             // byte columns 0..49
            {0x45, 4, {0x00, 0x00, 0x2B, 0x01}}, // rows 0..299
            {0x4E, 1, {0x00}},
            {0x4F, 2, {0x00, 0x00}}
        };
        for (const auto& s : setup) {
            if (!command(s.reg) || !send(true, s.payload, s.length)) return "SPI_INIT_FAILED";
        }
        if (!wait_busy(0, 2000)) return "BUSY_STUCK_HIGH";

        // Fill both planes with the same binary image. Each row fits a 64-byte FIFO.
        static constexpr uint8_t planes[] = {0x24, 0x26};
        for (uint8_t plane : planes) {
            if (!command(plane)) return "SPI_FRAME_FAILED";
            for (int y = 0; y < kRows; ++y) {
                if (!send(true, image + y * kRowBytes, kRowBytes)) return "SPI_FRAME_FAILED";
            }
        }
        if (!wait_busy(0, 1000)) return "BUSY_STUCK_HIGH";
        if (!command(0x22) || !data(0xF7) || !command(0x20)) return "SPI_REFRESH_FAILED";
        // A floating or shorted-low pin must not make an absent panel look healthy.
        if (!wait_busy(1, 1000)) return "BUSY_NO_RISE";
        if (!wait_busy(0, 15000)) return "BUSY_TIMEOUT";
        if (!command(0x10) || !data(0x01)) return "SPI_SLEEP_FAILED";
        wait_ms(200);
        return "OK";
    }

private:
    spi_device_handle_t device_;

    bool send(bool is_data, const uint8_t* bytes, int count) {
        spi_transaction_t tx{};
        tx.length = count * 8;
        tx.tx_buffer = bytes;
        if (gpio_set_level(dc, is_data ? 1 : 0) != ESP_OK ||
            gpio_set_level(cs, 0) != ESP_OK) return false;
        const esp_err_t sent = spi_device_polling_transmit(device_, &tx);
        const esp_err_t released = gpio_set_level(cs, 1);
        return sent == ESP_OK && released == ESP_OK;
    }

    bool command(uint8_t v) { return send(false, &v, 1); }
    bool data(uint8_t v) { return send(true, &v, 1); }
};
} // namespace

const char* epd_print(const uint8_t* frame) {
    if (!frame) return "NULL_FRAME";
    if (!valid_wiring()) return "INVALID_PINS";
    if (!setup_controls()) return "GPIO_ERROR";

    spi_bus_config_t bus{};
    bus.mosi_io_num = PIN_DIN;
    bus.miso_io_num = -1;
    bus.sclk_io_num = PIN_CLK;
    bus.quadwp_io_num = -1;
    bus.quadhd_io_num = -1;
    bus.data4_io_num = bus.data5_io_num = bus.data6_io_num = bus.data7_io_num = -1;
    bus.max_transfer_sz = 64;
    if (spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_DISABLED) != ESP_OK) return "SPI_BUS_FAILED";

    spi_device_interface_config_t config{};
    config.mode = 0;
    config.clock_speed_hz = 2 * 1000 * 1000;
    config.spics_io_num = -1; // manual CS for commands and data
    config.queue_size = 1;
    spi_device_handle_t device = nullptr;
    if (spi_bus_add_device(SPI2_HOST, &config, &device) != ESP_OK) {
        spi_bus_free(SPI2_HOST);
        return "SPI_DEVICE_FAILED";
    }
    const char* result = Panel(device).print(frame);
    gpio_set_level(cs, 1);
    gpio_set_level(resetPin, 1);
    const esp_err_t removed = spi_bus_remove_device(device);
    const esp_err_t released = spi_bus_free(SPI2_HOST);
    if (removed != ESP_OK || released != ESP_OK) return "SPI_RELEASE_FAILED";
    return result;
}
