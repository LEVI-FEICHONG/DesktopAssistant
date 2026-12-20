if(CONFIG_DESK_H02)
    set(desk_sources lcd/board.cpp lcd/h02.cpp lcd/view.cpp)
else()
    set(desk_sources main.cpp screen.cpp epd.cpp)
endif()
idf_component_register(SRCS ${desk_sources} INCLUDE_DIRS "."
    PRIV_REQUIRES esp_driver_gpio esp_driver_spi esp_driver_uart esp_timer esp_rom freertos nvs_flash)
target_compile_features(${COMPONENT_LIB} PUBLIC cxx_std_17)
