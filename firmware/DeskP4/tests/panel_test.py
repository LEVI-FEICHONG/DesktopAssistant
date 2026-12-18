"""Run with Python 3 and g++. Mock only the GPIO, timing and SPI transport."""
from pathlib import Path
import subprocess
import tempfile

source = (Path(__file__).resolve().parents[1] / "main/epd.cpp").read_text(encoding="utf-8")
source = '\n'.join(l for l in source.splitlines() if not l.startswith('#include'))
mock = r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <vector>
#include <cstdio>
using gpio_num_t=int;
using esp_err_t=int;
using spi_device_handle_t=void*;
enum {PIN_CLK=4, PIN_DIN, PIN_CS, PIN_DC, PIN_RST, PIN_BUSY, GPIO_NUM_MAX=55};
enum {ESP_OK=0,GPIO_MODE_OUTPUT=1, GPIO_MODE_INPUT, GPIO_PULLUP_ENABLE,SPI2_HOST,SPI_DMA_DISABLED};
#define GPIO_IS_VALID_GPIO(x) ((x)<55)
#define GPIO_IS_VALID_OUTPUT_GPIO(x) ((x)<55)
#define pdMS_TO_TICKS(x) ((x)/10)
struct gpio_config_t{int mode,pull_up_en; unsigned long long pin_bit_mask;};
struct spi_transaction_t{int length; const void* tx_buffer;};
struct spi_bus_config_t{int mosi_io_num,miso_io_num,sclk_io_num,quadwp_io_num,quadhd_io_num,data4_io_num,data5_io_num,data6_io_num,data7_io_num,max_transfer_sz;};
struct spi_device_interface_config_t{int mode,clock_speed_hz,spics_io_num,queue_size;};
int64_t now_us=0,started=-1,low_time=-1;
int pins[55],host,device_count,errors,reset_pulses,scenario;
struct Packet { int dc; std::vector<uint8_t> buf; };
std::vector<Packet> log_data;
int64_t esp_timer_get_time(){return now_us;}
void vTaskDelay(int d){now_us+=10000*d;}
void esp_rom_delay_us(int d){now_us+=d;}
int gpio_set_level(int pin,int value){
    if(pin==PIN_RST && value==0) low_time=now_us;
    if(pin==PIN_RST && value==1 && low_time>=0){
        assert(now_us-low_time==2000); low_time=-1; ++reset_pulses;
    }
    pins[pin]=value; return 0;
}
int gpio_config(gpio_config_t*){return 0;}
int gpio_get_level(int pin){
    assert(pin==PIN_BUSY);
    if(scenario==1) return 1;
    if(scenario==2 || started<0) return 0;
    if(scenario==3) return 1;
    return now_us>started && now_us-started<4000000;
}
int spi_bus_initialize(int h,spi_bus_config_t* b,int dma){
    assert(!host && h==SPI2_HOST && dma==SPI_DMA_DISABLED && b->sclk_io_num==PIN_CLK);
    assert(b->mosi_io_num==PIN_DIN && b->miso_io_num==-1);
    ++host;return 0;
}
int spi_bus_add_device(int,spi_device_interface_config_t* cfg,spi_device_handle_t* d){
    assert(cfg->mode==0 && cfg->spics_io_num==-1 && cfg->clock_speed_hz==2000000);
    if(scenario==5)return 1;
    *d=&host;++device_count;return 0;
}
int spi_device_polling_transmit(spi_device_handle_t,spi_transaction_t* t){
    assert(device_count==1 && !pins[PIN_CS] && pins[PIN_RST]);
    assert(t->length>0 && t->length<=512 && t->length%8==0);
    auto p=static_cast<const uint8_t*>(t->tx_buffer);
    if(scenario==4 && t->length==400) {++errors;return 1;}
    log_data.push_back({pins[PIN_DC],{p,p+t->length/8}});
    if(!pins[PIN_DC] && p[0]==0x20) started=now_us;
    return 0;
}
int spi_bus_remove_device(spi_device_handle_t){--device_count;return 0;}
int spi_bus_free(int){assert(!device_count);--host;return 0;}
"""
checks = r"""
int main(){
    uint8_t img[15000]; for(int i=0;i<15000;++i)img[i]=(i*17+31)&255;
    assert(!strcmp(epd_print(nullptr),"NULL_FRAME") && !host && !reset_pulses);
    const char* status[]={"OK","BUSY_STUCK_HIGH","BUSY_NO_RISE","BUSY_TIMEOUT","SPI_FRAME_FAILED","SPI_DEVICE_FAILED","OK"};
    for(scenario=0;scenario<7;++scenario){
        log_data.clear(); now_us=0;started=-1;reset_pulses=0;
        const auto result=epd_print(img);
        assert(!strcmp(result,status[scenario]));
        assert(host==0 && device_count==0 && pins[PIN_CS]==1 && pins[PIN_RST]==1);
        assert(now_us<17000000 && reset_pulses==(scenario==5?0:1));
        if(scenario==1 || scenario==5)assert(log_data.empty());
        if(scenario==4)assert(errors==1 && started<0);
        if(scenario==2 || scenario==3)assert(started>=0 && log_data.back().buf[0]==0x20);
        if(scenario==0 || scenario==6){
            size_t cursor=0;
            auto expect=[&](int dc,std::vector<uint8_t> b){
                auto& a=log_data.at(cursor++);assert(a.dc==dc && a.buf==b);
            };
            expect(0,{0x12}); expect(0,{0x21}); expect(1,{0x40,0});
            expect(0,{0x3c}); expect(1,{5}); expect(0,{0x11}); expect(1,{3});
            expect(0,{0x44}); expect(1,{0,49}); expect(0,{0x45}); expect(1,{0,0,43,1});
            expect(0,{0x4e}); expect(1,{0}); expect(0,{0x4f}); expect(1,{0,0});
            for(uint8_t plane:{0x24,0x26}){
                expect(0,{plane}); for(int j=0;j<300;++j) expect(1,{img+j*50,img+(j+1)*50});
            }
            expect(0,{0x22});expect(1,{0xf7});expect(0,{0x20});
            expect(0,{0x10});expect(1,{1});
            assert(cursor==log_data.size() && now_us-started>=4200000);
        }
    }
    puts("EPD mock: two full frames, exact bytes, reset, sleep, BUSY failures, SPI failures and cleanup passed.");
}
"""
with tempfile.TemporaryDirectory() as d:
    binary = Path(d) / 'panel-test'
    subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-x','c++','-','-o',str(binary)],
                   input=(mock + source + checks).encode(),check=True)
    subprocess.run([str(binary)],check=True,timeout=10)
