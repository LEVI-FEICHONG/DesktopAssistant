"""Mock the storage, ESP timer, UART and buttons. C++ runs unchanged command dispatcher."""
import pathlib, tempfile, subprocess
root=pathlib.Path(__file__).resolve().parents[1]
names=['driver/gpio.h','driver/uart.h','esp_timer.h','freertos/FreeRTOS.h','freertos/task.h','nvs.h','nvs_flash.h']
stubs=r"""
#include <cassert>
#include <string>
#include <vector>
using namespace desk;
using nvs_handle_t=unsigned;
using esp_err_t=int;
using uart_port_t=int;
using gpio_num_t=int;
#define ESP_ERROR_CHECK(x) assert((x)==0)
constexpr int UART_NUM_0=0, ESP_OK=0, NVS_READWRITE=1, ESP_ERR_NVS_NOT_FOUND=50, GPIO_MODE_INPUT=1, GPIO_PULLUP_ENABLE=1;
struct gpio_config_t { uint64_t pin_bit_mask;int pull_up_en,mode; };
std::string last_response;
int gpio_config(const gpio_config_t *p){assert(p->pin_bit_mask==60);return 0;}
int gpio_get_level(int){return 1;}
int uart_driver_install(int,int,int,int,void*,int){return 0;}
int uart_set_baudrate(int,int){return 0;}
int uart_write_bytes(int,const char*s,int n){last_response.assign(s,n);return n;}
int uart_read_bytes(int,uint8_t*,int,int){return 0;}
int uart_flush_input(int){return 0;}
uint64_t nv=0,pending=0;
int commits=0;
bool fail=false;
int nvs_flash_init(){return 0;}
int nvs_open(const char*,int,unsigned*){return 0;}
int nvs_get_u64(unsigned,const char*,uint64_t *val){*val=nv;return nv?0:ESP_ERR_NVS_NOT_FOUND;}
int nvs_set_u64(unsigned,const char*,uint64_t val){pending=val;return 0;}
int nvs_commit(unsigned){if(fail)return -1; nv=pending; commits++; return 0;}
int64_t us=0;
int64_t esp_timer_get_time(){return us;}
int prints=0;
const char* epd_print(const uint8_t*){return ++prints==1?"OK":"BUSY_TIMEOUT";}
"""
checks=r"""
int main(){
  assert(open_saved());writable=true;
  act(parse("HELLO"));assert(last_response=="#D6 0 0 0 0 HELLO\r\n");assert(!prints && !keys);
  act(parse("KEYS"));assert(keys);
  for(char c:std::string("14434434414"))act({c-'0',0});
  assert(commits==4 && live.m.phase==WAIT && live.rev==1);
  act(parse("CHECK 2 0"));assert(last_response.find("STALE")!=std::string::npos);
  act(parse("CHECK 1 0"));assert(commits==5 && live.m.balance()==6);
  act(parse("CHECK 1 0"));assert(commits==5);
  live=Session{};assert(open_saved());assert(live.m.balance()==6);
  act(parse("PAPER V2"));assert(prints==1 && remaining()==180);
  us=179999999;act(parse("PAPER V2"));assert(prints==1 && remaining()==1);
  us=180000000;act(parse("PAPER V2"));assert(prints==2 && fault);
  us*=3;act(parse("PAPER V2"));assert(prints==2);
  fail=true;act(parse("RESET DEMO"));assert(!writable && live.m.balance()==6);
  assert(last_response.find("NVS_ERROR")!=std::string::npos);
  puts("PASS UART dispatch, write count, recovery, NVS error, manual refresh cooldown, failure latch");
}
"""
with tempfile.TemporaryDirectory() as td:
 d=pathlib.Path(td)
 for name in names:
    (d/name).parent.mkdir(parents=True,exist_ok=True)
    (d/name).write_text(stubs if name=='driver/gpio.h' else '')
 (d/'test.cpp').write_text('#include "main.cpp"\n'+checks)
 subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(d),'-I'+str(root/'main'),str(d/'test.cpp'),str(root/'main/screen.cpp'),'-o',str(d/'test')],check=True)
 subprocess.run([str(d/'test')],check=True,timeout=10)
