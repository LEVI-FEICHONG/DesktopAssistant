#pragma once

// Waveshare 32054. Only set the ES8311 register pointer and read the two ID
// bytes. Do not configure codec registers, audio clocks, ADC, DAC or PA.
static int codec_id(void)
{
    const i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0, .sda_io_num = GPIO_NUM_7, .scl_io_num = GPIO_NUM_8,
        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    const i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x18, .scl_speed_hz = 100000,
    };
    i2c_master_bus_handle_t bus = NULL;
    i2c_master_dev_handle_t dev = NULL;
    esp_err_t err = i2c_new_master_bus(&bus_cfg, &bus);
    if (err != ESP_OK) return err > 0 ? -err : err;
    err = i2c_master_bus_add_device(bus, &dev_cfg, &dev);
    uint8_t id[2] = {0};
    if (err == ESP_OK) {
        for (int i = 0; i < 2 && err == ESP_OK; ++i) {
            uint8_t reg = 0xfd + i;
            err = i2c_master_transmit_receive(dev, &reg, 1, &id[i], 1, 100);
        }
        i2c_master_bus_rm_device(dev);
    }
    i2c_del_master_bus(bus);
    return err == ESP_OK ? (id[0] << 8) | id[1] : (err > 0 ? -err : err);
}

// One baseline plus twenty samples on the board's monotonic clock. A missed
// network probe cannot erase a disconnect: LOST stays latched until consumed.
static void monitor_station(void)
{
    const uint32_t caps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
    const TickType_t start = xTaskGetTickCount();
    int disconnects = 0;
    for (int index = 0; index <= 20; ++index) {
        TickType_t due = pdMS_TO_TICKS(index * 30000);
        for (;;) {
            TickType_t elapsed = xTaskGetTickCount() - start;
            if (elapsed >= due) break;
            EventBits_t bits = xEventGroupWaitBits(events, LOST, pdTRUE, pdFALSE, due - elapsed);
            if (bits & LOST) {
                ++disconnects;
                report("LINK_LOST", last_reason);
                vTaskDelay(pdMS_TO_TICKS(1500));
                esp_err_t err = esp_wifi_connect();
                if (err != ESP_OK) report("RETRY_ERR", err);
            }
        }

        int ms = (int)((xTaskGetTickCount() - start) * portTICK_PERIOD_MS);
        int codec = codec_id();
        int dns = -1, tcp = -1, rssi = -128;
        wifi_ap_record_t ap = {0};
        esp_netif_ip_info_t ip = {0};
        bool up = (xEventGroupGetBits(events) & UP) &&
                  esp_netif_get_ip_info(station, &ip) == ESP_OK && ip.ip.addr != 0;
        if (up && esp_wifi_sta_get_ap_info(&ap) == ESP_OK) rssi = ap.rssi;
        if (up && index % 2 == 0) {
            struct addrinfo hints = {.ai_family=AF_INET, .ai_socktype=SOCK_STREAM};
            struct addrinfo *ai = NULL;
            dns = getaddrinfo("www.espressif.com","443",&hints,&ai) == 0 && ai != NULL;
            if (dns) tcp = tcp_test(ai);
            if (ai) freeaddrinfo(ai);
        }
        char msg[160];
        int n = snprintf(msg, sizeof msg, "#MON %d %d %d %d %zu %zu %zu %d %d %d %d\r\n",
                         index, ms, (int)up, rssi, heap_caps_get_free_size(caps),
                         heap_caps_get_largest_free_block(caps), heap_caps_get_minimum_free_size(caps),
                         dns, tcp, disconnects, codec);
        if (n > 0 && n < (int)sizeof msg) uart_write_bytes(UART, msg, n);
    }
    if (xEventGroupGetBits(events) & LOST) {
        ++disconnects;
        report("LINK_LOST", last_reason);
    }
    report("SOAK_DONE", disconnects);
}
