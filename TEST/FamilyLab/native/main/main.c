#include "sdkconfig.h"
#include "esp_log.h"
#include "esp_heap_caps.h"
#include "bsp/esp32_p4_platform.h"
#include "ui.h"
#include "net.h"

static const char *TAG="desk_native";
#if defined(CONFIG_DESK_ENABLE_DSI) && !defined(CONFIG_BSP_LCD_TYPE_480_800_4_3_INCH_A)
#error "Select the 4.3-DSI-TOUCH-A BSP panel; other panels are not supported by this project."
#endif
void app_main(void){
#ifndef CONFIG_DESK_ENABLE_DSI
    ESP_LOGW(TAG,"DSI disabled. Verify the exact 4.3-DSI-TOUCH-A connection, then enable it in menuconfig. No display or WiFi initialized.");
#else
    if(heap_caps_get_total_size(MALLOC_CAP_SPIRAM)<8*1024*1024){
        ESP_LOGE(TAG,"PSRAM absent or too small; stopping before display init.");return;
    }
    bsp_display_cfg_t cfg={
        .lv_adapter_cfg=ESP_LV_ADAPTER_DEFAULT_CONFIG(),
#ifdef CONFIG_DESK_ROTATE_270
        .rotation=ESP_LV_ADAPTER_ROTATE_270,
#else
        .rotation=ESP_LV_ADAPTER_ROTATE_90,
#endif
        .tear_avoid_mode=ESP_LV_ADAPTER_TEAR_AVOID_MODE_TRIPLE_PARTIAL,
        .touch_flags={
#ifdef CONFIG_DESK_TOUCH_SWAP
            .swap_xy=1,
#endif
#ifdef CONFIG_DESK_TOUCH_MIRROR_X
            .mirror_x=1,
#endif
#ifdef CONFIG_DESK_TOUCH_MIRROR_Y
            .mirror_y=1,
#endif
        }
    };
    lv_display_t *disp=bsp_display_start_with_config(&cfg);
    if(!disp){ESP_LOGE(TAG,"Display/touch initialization failed.");return;}
    if(lv_display_get_horizontal_resolution(disp)!=800||lv_display_get_vertical_resolution(disp)!=480||!bsp_display_get_input_dev()){
        ESP_LOGE(TAG,"Expected logical 800x480 and touch device. Stop; check BSP/rotation.");return;
    }
    if(bsp_display_lock(1000)!=ESP_OK){ESP_LOGE(TAG,"LVGL lock failed");return;}
    // Touch gate is built before network start. UI uses only the BSP's LVGL task.
#ifdef CONFIG_DESK_TOUCH_CHECK
    desk_ui_start(disp,true);
#else
    desk_ui_start(disp,false);
#endif
    bsp_display_unlock();
    if(bsp_display_brightness_set(40)!=ESP_OK)ESP_LOGE(TAG,"Backlight I2C command failed; check connection.");
#endif
}
