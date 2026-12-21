idf_component_register(SRCS "main.c" "model.c" "net.c" "ui.c" "desk_font.c"
    INCLUDE_DIRS "."
    REQUIRES nvs_flash esp_wifi esp_event esp_netif esp_http_client esp_timer json esp_hw_support)
