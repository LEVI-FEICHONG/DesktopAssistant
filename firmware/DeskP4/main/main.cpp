#include "flow.h"
#include "protocol.h"
#include "pins.h"
#include "screen.h"
#include "epd.h"
#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include <cstdio>
#include <cstring>

namespace {
using namespace desk;
Session live;
Buttons buttons;
Input input;
nvs_handle_t db;
bool writable=false,keys=false,fault=false;
int64_t next_paper=0;
uint8_t frame[BYTES];
constexpr uart_port_t port=UART_NUM_0;
constexpr const char *signals[]={"INVALID","K1","K2","K3","K4","APPROVED","BACK1","BACK2","BACK3","NEW_DEMO"};

int remaining(){
    int64_t left=next_paper-esp_timer_get_time();
    return left>0?int((left+999999)/1000000):0;
}
void status(const char* event){
    char line[140];
    int n=snprintf(line,sizeof(line),"#D6 %d %lu %d %d %s\r\n",live.m.code(),
        (unsigned long)live.rev,keys?1:0,fault?-1:remaining(),event);
    if(n>0 && (unsigned)n<sizeof(line))uart_write_bytes(port,line,n);
}
bool open_saved(){
    if(nvs_flash_init()!=ESP_OK || nvs_open("desk6_demo",NVS_READWRITE,&db)!=ESP_OK)return false;
    uint64_t x=0; esp_err_t e=nvs_get_u64(db,"snapshot",&x);
    return e==ESP_ERR_NVS_NOT_FOUND || (e==ESP_OK && live.load(x));
}
bool enable_keys(){
    gpio_config_t c{};
    for(int pin:KEY_PINS)c.pin_bit_mask|=1ULL<<pin;
    c.mode=GPIO_MODE_INPUT;
    c.pull_up_en=GPIO_PULLUP_ENABLE;
    buttons=Buttons{};
    return gpio_config(&c)==ESP_OK;
}
void act(Command cmd){
    if(!writable){status("NVS_ERROR");return;}
    if(cmd.code==HELLO){status("HELLO");return;}
    if(cmd.code==KEYS){keys=enable_keys();status(keys?"KEYS_ON":"KEYS_ERROR");return;}
    if(cmd.code==PAPER){
        if(fault){status("PANEL_LOCKED");return;}
        if(remaining()){status("COOLDOWN");return;}
        render(live.m,frame);
        status("PRINTING");
        const char *r=epd_print(frame);
        fault=std::strcmp(r,"OK")!=0;
        next_paper=esp_timer_get_time()+180000000LL;
        buttons=Buttons{}; input=Input{};
        uart_flush_input(port);
        status(fault?r:"PAPER_OK");
        return;
    }
    if(!cmd.code){status("INVALID");return;}
    Session tx=live;
    if(!tx.apply(cmd.code,cmd.version)){status("STALE");return;}
    if(tx.record()!=live.record()){
        if(nvs_set_u64(db,"snapshot",tx.record())!=ESP_OK || nvs_commit(db)!=ESP_OK){
            writable=false;status("NVS_ERROR");return;
        }
    }
    live=tx;status(signals[cmd.code]);
}
}
extern "C" void app_main(){
    // UART0 console set by IDF at boot. Do not change the board's UART routing.
    ESP_ERROR_CHECK(uart_driver_install(port,1024,0,0,nullptr,0));
    ESP_ERROR_CHECK(uart_set_baudrate(port,115200));
    writable=open_saved();status(writable?"BOOT":"NVS_ERROR");
    for(;;){
        uint8_t data[64];
        const int n=uart_read_bytes(port,data,sizeof(data),1);
        for(int i=0;i<n;++i){
            const char* line=input.feed(data[i]);
            if(!line)continue;
            const auto cmd=desk::parse(line);act(cmd);
            if(cmd.code==desk::PAPER)break;
        }
        if(keys && writable){
            int mask=0;
            for(int i=0;i<4;i++)if(!gpio_get_level(static_cast<gpio_num_t>(KEY_PINS[i])))mask|=(1<<i);
            int k=buttons.sample(mask,esp_timer_get_time()/1000);
            if(k)act({k,0});
        }
    }
}
