#include "panel.h"
#include "pins.h"
#include "protocol.h"
#include "driver/gpio.h"
#include "driver/uart.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "esp_timer.h"
#include "nvs.h"
#include "nvs_flash.h"
#include <cstdio>
#include <cstring>

namespace {
using namespace desk;
using namespace desk::lcd;
constexpr auto port=UART_NUM_0;
nvs_handle_t db;
QueueHandle_t updates;
Study live;
Buttons buttons;
bool keys;
uint32_t lastSave;
Frame frame;
struct Update { Study state; unsigned pose; };
constexpr const char *events[]={"INVALID","K1","K2","K3","K4","APPROVED","BACK1","BACK2","BACK3","NEW_DEMO"};

uint32_t nowMs() { return uint32_t(esp_timer_get_time()/1000); }
void status(const char *event) {
    char line[140];
    int n=snprintf(line,sizeof line,"#D6 %d %lu %d -1 %s\r\n",
        live.session.m.code(),(unsigned long)live.session.rev,keys?1:0,event);
    if(n>0 && n<int(sizeof line)) uart_write_bytes(port,line,n);
}
void timerStatus() {
    char line[100];
    int n=snprintf(line,sizeof line,"#H02 %s %d %lu\r\n",
        !live.focused?"IDLE":live.running?"RUN":live.seconds()?"PAUSE":"END",
        live.focused?live.session.m.pos+1:0,(unsigned long)live.seconds());
    if(n>0 && n<int(sizeof line)) uart_write_bytes(port,line,n);
}
bool openSaved() {
    if(nvs_flash_init()!=ESP_OK || nvs_open("desk6_demo",NVS_READWRITE,&db)!=ESP_OK) return false;
    uint64_t saved=0;
    esp_err_t rc=nvs_get_u64(db,"snapshot",&saved);
    if(rc==ESP_ERR_NVS_NOT_FOUND) return true;
    if(rc!=ESP_OK || !live.session.load(saved)) return false;
    Checkpoint cp{};
    size_t bytes=sizeof cp;
    rc=nvs_get_blob(db,"focus1",&cp,&bytes);
    if(rc==ESP_ERR_NVS_NOT_FOUND) return true;
    if(rc!=ESP_OK || bytes!=sizeof cp) return false;
    // Another firmware may have edited the original snapshot since our last run.
    return cp.owner!=saved || live.restore(cp);
}
void storageError() {
    live.storageError=true;
    live.running=false;
    status("NVS_ERROR");
}
bool save(const Study &next) {
    Checkpoint cp=next.checkpoint();
    if ((cp.owner!=live.session.record() && nvs_set_u64(db,"snapshot",cp.owner)!=ESP_OK) ||
        nvs_set_blob(db,"focus1",&cp,sizeof cp)!=ESP_OK || nvs_commit(db)!=ESP_OK) {
        storageError();
        return false;
    }
    lastSave=nowMs();
    return true;
}
void show(uint32_t t) {
    if (updates) {
        Update u{live,poseAt(t)};
        xQueueOverwrite(updates,&u);
    }
}
void display(void *) {
    bool ok=panelBegin(), first=true;
    Study prev;
    Update u{};
    while(ok && xQueueReceive(updates,&u,portMAX_DELAY)==pdTRUE) {
        Region area=first ? Region{0,0,W,H} : damage(prev,u.state);
        frame.render(u.state,u.pose);
        ok=panelWrite(frame,area);
        if(first && ok) uart_write_bytes(port,"#H02 LCD_OK\r\n",13);
        first=false;
        prev=u.state;
    }
    uart_write_bytes(port,"#H02 LCD_ERROR\r\n",16);
    vTaskDelete(nullptr);
}
void act(Command cmd) {
    if(live.storageError) { status("NVS_ERROR"); return; }
    if(cmd.code==HELLO) {status("HELLO"); timerStatus(); return;}
    if(cmd.code==PAPER) {status("PANEL_LOCKED");return;}
    if(cmd.code==KEYS) {
        gpio_config_t cfg{};
        for(int pin:KEY_PINS) cfg.pin_bit_mask|=1ULL<<pin;
        cfg.mode=GPIO_MODE_INPUT; cfg.pull_up_en=GPIO_PULLUP_ENABLE;
        buttons=Buttons{};
        keys=gpio_config(&cfg)==ESP_OK;
        status(keys?"KEYS_ON":"KEYS_ERROR");
        return;
    }
    if(!cmd.code) {status("INVALID");return;}
    Study next=live;
    if (!next.apply(cmd.code,cmd.version)) {status("STALE");return;}
    if (next.session.record()!=live.session.record() || next.running!=live.running ||
        cmd.code==9) {
        if(!save(next)) {show(nowMs());return;}
    }
    live=next;
    show(nowMs());
    status(events[cmd.code]); timerStatus();
}
} // namespace

extern "C" void app_main() {
    ESP_ERROR_CHECK(uart_driver_install(port,1024,0,0,nullptr,0));
    ESP_ERROR_CHECK(uart_set_baudrate(port,115200));
    if (!openSaved()) storageError(); else status("BOOT");
    updates=xQueueCreate(1,sizeof(Update));
    if (!updates || xTaskCreate(display,"h02",4096,nullptr,4,nullptr)!=pdPASS) {
        updates=nullptr;
        uart_write_bytes(port,"#H02 LCD_ERROR\r\n",16);
    }
    uint32_t prev=nowMs();
    show(prev);
    Input input{};
    for(;;) {
        uint8_t data[64];
        const int n=uart_read_bytes(port,data,sizeof data,1);
        uint32_t t=nowMs(), before=live.seconds();
        bool ended=live.tick(t-prev);
        if (ended || (live.running && t-lastSave>=30000)) {
            if(!save(live)) show(t);
            else if(ended) timerStatus();
        }
        if(before!=live.seconds() || (animated(live) && poseAt(prev)!=poseAt(t))) show(t);
        prev=t;
        for(int i=0;i<n;++i) {
            const char *line=input.feed(data[i]);
            if(!line) continue;
            if (!std::strcmp(line,"STATUS")) timerStatus();
            else act(parse(line));
        }
        if(keys && !live.storageError) {
            int mask=0;
            for(int i=0;i<4;++i) if(!gpio_get_level(gpio_num_t(KEY_PINS[i]))) mask|=1<<i;
            int k=buttons.sample(mask,esp_timer_get_time()/1000);
            if(k) act({k,0});
        }
    }
}
