"""Host test of the H02 firmware loop with fake ESP-IDF UART, clock, queue and NVS."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
headers=("driver/gpio.h driver/uart.h freertos/FreeRTOS.h freertos/queue.h "
         "freertos/task.h esp_timer.h nvs.h nvs_flash.h").split()
stubs=r"""
#include <cassert>
#include <cstring>
#include <cstdio>
#include <string>
#include <vector>
#include "lcd/panel.h"
using namespace desk::lcd;
using nvs_handle_t=unsigned;
using QueueHandle_t=void*;
using esp_err_t=int;
using gpio_num_t=int;
constexpr int ESP_OK=0, ESP_ERR_NVS_NOT_FOUND=50, GPIO_MODE_INPUT=1,
    GPIO_PULLUP_ENABLE=1, NVS_READWRITE=1, UART_NUM_0=0, pdTRUE=1, pdPASS=1, portMAX_DELAY=42;
#define ESP_ERROR_CHECK(x) assert((x)==ESP_OK)
struct gpio_config_t {uint64_t pin_bit_mask; int mode,pull_up_en;};
int gpio_config(gpio_config_t*){return 0;}
int gpio_get_level(int){return 1;}
int uart_driver_install(int,int,int,int,void*,int){return 0;}
int uart_set_baudrate(int,int){return 0;}
int q;
void *xQueueCreate(int,size_t){return &q;}
int xQueueReceive(void*,void*,int){return 0;}
void xQueueOverwrite(void*,const void*){}
int xTaskCreate(void(*)(void*),const char*,int,void*,int,void*){return pdPASS;}
void vTaskDelete(void*){}
bool desk::lcd::panelBegin(){return false;}
bool desk::lcd::panelWrite(const Frame&,Region){return false;}
uint64_t snapshot,pending;
Checkpoint cp,staged;
int commits;
bool failure;
int nvs_flash_init(){return 0;}
int nvs_open(const char*,int,unsigned*){return 0;}
int nvs_get_u64(unsigned,const char*,uint64_t* val){
    *val=snapshot;return snapshot?0:ESP_ERR_NVS_NOT_FOUND;
}
int nvs_set_u64(unsigned,const char*,uint64_t val){pending=val;return 0;}
int nvs_get_blob(unsigned,const char*,void* dest,size_t* size){
    assert(*size==sizeof cp);memcpy(dest,&cp,sizeof cp);
    return cp.owner?0:ESP_ERR_NVS_NOT_FOUND;
}
int nvs_set_blob(unsigned,const char*,const void* src,size_t size){
    assert(size==sizeof cp);memcpy(&staged,src,size);return 0;
}
int nvs_commit(unsigned){
    if(failure)return -1;
    snapshot=pending;cp=staged;++commits;return 0;
}
struct End{};
struct Packet {unsigned ms; const char *text;};
std::vector<Packet> packets;
std::string logText;
size_t packet;
uint64_t us;
uint64_t esp_timer_get_time(){return us;}
int uart_write_bytes(int,const char *s,int n){logText.append(s,n);return n;}
int uart_read_bytes(int,uint8_t *out,int size,int){
    if(packet==packets.size()) throw End{};
    auto p=packets[packet++];us+=1000ULL*p.ms;
    int n=(int)strlen(p.text);assert(n<=size);memcpy(out,p.text,n);return n;
}
"""
checks=r"""
#include "lcd/board.cpp"
void run(std::vector<Packet> data){
    packets=data;packet=0;logText.clear();live=Study{};
    try{app_main();} catch(const End&){}
}
int main(int argc,char**argv){
    run({{0,"HEL"},{5,"LO\nPAPER V2\n4\n"},{29999,"STATUS\n"},{1,"STATUS\n"}});
    assert(logText.find("#D6 0 0 0 -1 HELLO")!=std::string::npos);
    assert(logText.find("PANEL_LOCKED")!=std::string::npos);
    assert(logText.find("#H02 RUN 1 1170")!=std::string::npos);
    assert(commits==2 && cp.left[0]==1170000);
    run({{0,"4\n"},{2000,"2\n"},{60000,"STATUS\n"}});
    assert(logText.find("#H02 PAUSE 1 1168")!=std::string::npos);
    assert(cp.left[0]==1168000);
    run({{0,"4\n"},{1168000,"STATUS\n"}});
    assert(live.focused && !live.running && live.session.m.count()==0);
    assert(logText.find("#H02 END 1 0")!=std::string::npos);
    run({{0,"RESET DEMO\n1\n4\n4\n3\n4\n4\n3\n4\n4\n1\n4\n"}});
    assert(live.session.rev==1 && live.session.m.phase==desk::WAIT);
    frame.render(live,0);
    if(argc>1) {
        auto *file=fopen(argv[1],"wb");assert(file);
        assert(fwrite(frame.pixels,1,sizeof frame.pixels,file)==sizeof frame.pixels);
        fclose(file);
    }
    run({{0,"CHECK 1 1\n1\n4\n4\n1\n4\nCHECK 1 0\nCHECK 2 0\nCHECK 2 0\n"}});
    assert(live.session.rev==2 && live.session.m.balance()==6);
    assert(logText.find("STALE")!=std::string::npos);
    failure=true;
    run({{0,"RESET DEMO\n"}});
    assert(live.storageError && live.session.m.balance()==6);
    assert(logText.find("NVS_ERROR")!=std::string::npos);
    // Compare every changing pixel against the actual display task's dirty region.
    static Frame other;
    Study s{};
    for(int k:{0,4,2,2,4,1,2}){
        if(k) s.apply(k);
        for(int i=0;i<5;++i) {
            frame.render(s,i);
            auto prior=s;
            s.tick(450);
            auto r=damage(prior,s);
            other.render(s,(i+1)%5);
            for(int y=0;y<H;++y)for(int x=0;x<W;++x)
                if(frame.pixels[y*W+x]!=other.pixels[y*W+x])
                    assert(x>=r.x && x<r.x+r.w && y>=r.y && y<r.y+r.h);
        }
    }
    puts("PASS H02 UART, paper lockout, timer checkpoints, storage errors, review, dirty regions");
}
"""
with tempfile.TemporaryDirectory() as temp:
    folder=Path(temp)
    for header in headers:
        dest=folder/header
        dest.parent.mkdir(exist_ok=True)
        dest.touch()
    (folder/"host.cpp").write_text(stubs+checks,encoding="utf-8")
    target=folder/("host.exe" if os.name=="nt" else "host")
    sources=["host.cpp",str(root/"main/lcd/view.cpp")]
    if os.environ.get("ZIG"):
        args=[os.environ["ZIG"],"c++","-std=c++17","-I.","-I"+str(root/"main"),
              *sources,"-o",str(target)]
    elif os.name=="nt" and shutil.which("cl"):
        args=["cl","/nologo","/EHsc","/utf-8","/std:c++17","/I.","/I"+str(root/"main"),
              "/Fe:"+str(target),*sources]
    else:
        args=[os.environ.get("CXX","g++"),"-std=c++17","-I.","-I"+str(root/"main"),
              *sources,"-o",str(target)]
    subprocess.run(args,cwd=folder,check=True)
    native=folder/"native.bin"
    preview=folder/"preview.bin"
    subprocess.run([str(target),str(native)],cwd=folder,check=True,timeout=15)
    subprocess.run(["node",str(root/"tests/lcd.cjs"),str(preview)],cwd=folder,check=True,timeout=15)
    assert native.read_bytes()==preview.read_bytes()
    print("PASS native and WebAssembly pending-review frames match (76,800 pixels)")
