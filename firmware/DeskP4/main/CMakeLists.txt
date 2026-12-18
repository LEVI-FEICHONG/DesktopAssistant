idf_component_register(SRCS "main.cpp" "screen.cpp" "epd.cpp" INCLUDE_DIRS "."
    PRIV_REQUIRES esp_driver_gpio esp_driver_spi esp_driver_uart esp_timer esp_rom freertos nvs_flash)
target_compile_features(${COMPONENT_LIB} PUBLIC cxx_std_17)
