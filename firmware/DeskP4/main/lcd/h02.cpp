#include "panel.h"
#include "pins.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_attr.h"

namespace desk::lcd {
namespace {
// H02 KAC-N200-2432KHWIG20-A8. Same wiring, init sequence and color order
// as the H02 diagnostic. Never link the e-paper driver into this target.
constexpr auto CS=gpio_num_t(PIN_CS), DC=gpio_num_t(PIN_DC), RES=gpio_num_t(PIN_RST);
spi_device_handle_t spi;
DMA_ATTR uint8_t row[W*2];

bool send(const uint8_t *p, unsigned len) {
    spi_transaction_t tx{};
    tx.length=len*8;
    tx.tx_buffer=p;
    return spi_device_polling_transmit(spi,&tx)==ESP_OK;
}
bool command(uint8_t cmd,const uint8_t *p=nullptr,int n=0) {
    gpio_set_level(CS,0); gpio_set_level(DC,0);
    bool ok=send(&cmd,1);
    gpio_set_level(DC,1);
    if (ok && n) ok=send(p,n);
    gpio_set_level(CS,1);
    return ok;
}
}

bool panelBegin() {
    gpio_config_t ctl{};
    ctl.pin_bit_mask=(1ULL<<CS)|(1ULL<<DC)|(1ULL<<RES);
    ctl.mode=GPIO_MODE_OUTPUT;
    if(gpio_config(&ctl)!=ESP_OK) return false;
    gpio_set_level(CS,1); gpio_set_level(RES,0);
    spi_bus_config_t bus{};
    bus.mosi_io_num=PIN_DIN; bus.sclk_io_num=PIN_CLK;
    bus.miso_io_num=bus.quadwp_io_num=bus.quadhd_io_num=-1;
    bus.data4_io_num=bus.data5_io_num=bus.data6_io_num=bus.data7_io_num=-1;
    if (spi_bus_initialize(SPI2_HOST,&bus,SPI_DMA_CH_AUTO)!=ESP_OK) return false;
    spi_device_interface_config_t cfg{};
    cfg.clock_speed_hz=10000000; cfg.spics_io_num=-1; cfg.queue_size=1;
    if(spi_bus_add_device(SPI2_HOST,&cfg,&spi)!=ESP_OK) return false;
    vTaskDelay(pdMS_TO_TICKS(100)); gpio_set_level(RES,1);
    vTaskDelay(pdMS_TO_TICKS(200));
    if (!command(0x11)) return false;
    vTaskDelay(pdMS_TO_TICKS(120));
    static constexpr struct { uint8_t cmd,n,data[14]; } seq[]={
        {0x36,1,{0x60}},{0x3a,1,{5}},{0xb2,5,{12,12,0,51,51}},
        {0xb7,1,{0x35}},{0xbb,1,{0x32}},{0xc2,1,{1}},{0xc3,1,{0x15}},
        {0xc4,1,{0x20}},{0xc6,1,{0x0f}},{0xd0,2,{0xa4,0xa1}},
        {0xe0,14,{0xd0,8,14,9,9,5,0x31,0x33,0x48,0x17,0x14,0x15,0x31,0x34}},
        {0xe1,14,{0xd0,8,14,9,9,0x15,0x31,0x33,0x48,0x17,0x14,0x15,0x31,0x34}},
        {0x21,0,{}},{0x29,0,{}}
    };
    for (auto &s:seq) if(!command(s.cmd,s.data,s.n)) return false;
    vTaskDelay(pdMS_TO_TICKS(80));
    return true;
}

bool panelWrite(const Frame &frame, Region r) {
    if (r.x<0 || r.y<0 || r.w<=0 || r.h<=0 || r.x+r.w>W || r.y+r.h>H) return false;
    const int right=r.x+r.w-1, bottom=r.y+r.h-1;
    uint8_t cols[]={uint8_t(r.x>>8),uint8_t(r.x),uint8_t(right>>8),uint8_t(right)};
    uint8_t rows[]={0,uint8_t(r.y),0,uint8_t(bottom)};
    if (!command(0x2a,cols,4) || !command(0x2b,rows,4)) return false;
    gpio_set_level(CS,0); gpio_set_level(DC,0);
    uint8_t ram=0x2c;
    bool ok=send(&ram,1);
    gpio_set_level(DC,1);
    for(int y=r.y;ok && y<r.y+r.h;++y) {
        for(int x=0;x<r.w;++x) {
            uint16_t px=frame.pixels[y*W+r.x+x];
            row[x*2]=px>>8; row[x*2+1]=px&255;
        }
        ok=send(row,r.w*2);
    }
    gpio_set_level(CS,1);
    return ok;
}
} // namespace desk::lcd
