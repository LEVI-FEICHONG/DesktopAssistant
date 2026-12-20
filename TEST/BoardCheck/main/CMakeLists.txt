set(DESK_MAIN "${CMAKE_CURRENT_LIST_DIR}/../../../firmware/DeskP4/main")
idf_component_register(SRCS "check.cpp" "${DESK_MAIN}/lcd/h02.cpp"
    INCLUDE_DIRS "${DESK_MAIN}"
    PRIV_REQUIRES esp_psram spi_flash esp_driver_gpio esp_driver_spi esp_driver_uart esp_system heap)
