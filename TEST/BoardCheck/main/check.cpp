// C1 on the P4. No key scan, NVS, Wi-Fi or automatic display initialization.
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <new>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/uart.h"
#include "esp_chip_info.h"
#include "esp_flash.h"
#include "esp_heap_caps.h"
#include "esp_psram.h"
#include "esp_system.h"
#include "lcd/panel.h"

namespace {
constexpr auto port = UART_NUM_0;
constexpr auto external = MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT;
constexpr auto internal = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
constexpr size_t sample = 800 * 480 * sizeof(uint16_t) * 2;
constexpr size_t MiB = 1024 * 1024;

void send(const char *s) {
    uart_write_bytes(port, s, strlen(s));
}

// Write the whole block before reading it back. The second pass inverts every bit.
const char *testMemory() {
    auto *block = static_cast<uint32_t *>(heap_caps_malloc(sample, external));
    if (!block) return "NO_BLOCK";
    volatile uint32_t *words = block;
    const size_t count = sample / sizeof(uint32_t);
    bool ok = true;
    for (uint32_t mask : {0xa5a5a5a5u, 0x5a5a5a5au}) {
        for (size_t i = 0; i < count; ++i) words[i] = i ^ mask;
        for (size_t i = 0; i < count; ++i) {
            if (words[i] != (i ^ mask)) {
                ok = false;
                break;
            }
        }
        if (!ok) break;
    }
    heap_caps_free(block);
    return ok ? "OK" : "MISMATCH";
}

bool report(const char *prefix) {
    esp_chip_info_t chip{};
    esp_chip_info(&chip);
    uint32_t physical = 0, configured = 0;
    esp_err_t status = esp_flash_get_physical_size(nullptr, &physical);
    esp_err_t header = esp_flash_get_size(nullptr, &configured);
    bool initialized = esp_psram_is_initialized();
    size_t size = initialized ? esp_psram_get_size() : 0;
    size_t freeRam = heap_caps_get_free_size(external);
    size_t largest = heap_caps_get_largest_free_block(external);
    const char *result = initialized ? testMemory() : "NO_PSRAM";
    char line[448];
    int n = snprintf(line, sizeof line,
        "%s {\"rev\":%u,\"cores\":%u,\"reset\":%u,\"flash\":%lu,\"configured\":%lu,"
        "\"flash_err\":%d,\"header_err\":%d,\"psram_init\":%d,\"psram\":%zu,"
        "\"psram_free\":%zu,\"psram_largest\":%zu,\"internal_free\":%zu,"
        "\"internal_largest\":%zu,\"sample\":%zu,\"test\":\"%s\"}\r\n",
        prefix, unsigned(chip.revision), unsigned(chip.cores), unsigned(esp_reset_reason()),
        (unsigned long)physical, (unsigned long)configured, status, header, initialized,
        size, freeRam, largest, heap_caps_get_free_size(internal),
        heap_caps_get_largest_free_block(internal), sample, result);
    if (n <= 0 || size_t(n) >= sizeof line) return false;
    send(line);
    return status == ESP_OK && header == ESP_OK && physical == 16 * MiB &&
           configured == physical && size == 32 * MiB && !strcmp(result, "OK");
}

// There is no MISO readback. Completion only certifies SPI transmission.
void solidColors() {
    using namespace desk::lcd;
    static const bool ready = panelBegin();
    if (!ready) { send("#H02 INIT_ERROR\r\n"); return; }
    void *memory = heap_caps_malloc(sizeof(Frame), external);
    if (!memory) { send("#H02 NO_BLOCK\r\n"); return; }
    Frame *frame = new (memory) Frame;
    static constexpr struct { uint16_t rgb; const char *message; } colors[] = {
        {0xf800, "#H02 RED\r\n"}, {0x07e0, "#H02 GREEN\r\n"},
        {0x001f, "#H02 BLUE\r\n"}, {0xffff, "#H02 WHITE\r\n"},
        {0x0000, "#H02 BLACK\r\n"}
    };
    bool sent = true;
    for (const auto &color : colors) {
        for (auto &px : frame->pixels) px = color.rgb;
        if (!panelWrite(*frame, {0, 0, W, H})) { sent = false; break; }
        send(color.message);
        vTaskDelay(pdMS_TO_TICKS(2000));
    }
    frame->~Frame();
    heap_caps_free(memory);
    send(sent ? "#H02 TX_DONE\r\n" : "#H02 SPI_ERROR\r\n");
}
}

extern "C" void app_main() {
    ESP_ERROR_CHECK(uart_driver_install(port, 1024, 0, 0, nullptr, 0));
    ESP_ERROR_CHECK(uart_set_baudrate(port, 115200));
    report("#BOOT");
    bool allowPanel = false;
    char line[16];
    size_t used = 0;
    bool invalid = false;
    for (;;) {
        char ch;
        if (uart_read_bytes(port, &ch, 1, pdMS_TO_TICKS(250)) != 1) continue;
        if (ch == '\r' || ch == '\n') {
            line[used] = 0;
            if (!invalid && !strcmp(line, "C1")) allowPanel = report("#C1");
            if (!invalid && !strcmp(line, "H02")) {
                if (allowPanel) solidColors();
                else send("#H02 BLOCKED\r\n");
            }
            used = 0;
            invalid = false;
        } else if (ch < ' ' || ch > '~' || used == sizeof line - 1) {
            invalid = true;
        } else {
            line[used++] = ch;
        }
    }
}
