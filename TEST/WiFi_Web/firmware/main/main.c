// DeskP4 temporary diagnostic. UART0 is a trusted, local, wired connection.
// #WF carries control events. #MON carries numeric soak samples only.
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "nvs_flash.h"
#include "driver/uart.h"
#include "driver/i2c_master.h"
#include "esp_heap_caps.h"
#include "lwip/sockets.h"
#include "lwip/netdb.h"
#include "h02.h"

enum { STARTED=1, UP=2, LOST=4 };
static EventGroupHandle_t events;
static volatile unsigned last_reason;
static esp_netif_t *station;
static bool watch_outage;
static bool soak_mode;
#define UART UART_NUM_0

static void report(const char *name, int value)
{
    static bool local_only=false;
    static int shown=-1;
    int phase=-1;
    if (!strcmp(name,"INIT")) phase=X_SCAN;
    else if (!strcmp(name,"READY")) phase=X_CONNECT;
    else if (!strcmp(name,"IP")) phase=value==1 ? X_FIRST : X_SECOND;
    else if (!strcmp(name,"DROP")) phase=X_REJOIN;
    else if (!strcmp(name,"REASON")) phase=X_RETRY;
    else if (!strcmp(name,"DNS")) {
        local_only=value==0;
        if (value) phase=X_DNS;
    } else if (!strcmp(name,"TCP")) local_only=value==0;
    else if (!strcmp(name,"DONE")) phase=local_only ? X_LOCAL : X_ONLINE;
    else if (strcmp(name,"LCD") && strcmp(name,"APS")) phase=X_FAIL;
    if (!watch_outage && !soak_mode && phase>=0 && phase!=shown && xready) {
        if (!h02_draw(phase)) {
            const char *msg="#WF LCD 0\r\n";
            uart_write_bytes(UART,msg,strlen(msg));
        }
        shown=phase;
        if (phase==X_FAIL || phase==X_LOCAL || phase==X_ONLINE)
            vTaskDelay(pdMS_TO_TICKS(4000));
    }
    char buf[68];
    int n=snprintf(buf, sizeof buf, "#WF %s %d\r\n", name, value);
    if (n>0 && (size_t)n<sizeof buf) uart_write_bytes(UART, buf, n);
}

static void wipe(void *data, size_t size)
{
    volatile uint8_t *p=data;
    while (size--) *p++=0;
}

static void event(void *ctx, esp_event_base_t base, int32_t id, void *data)
{
    (void)ctx;
    if (base==WIFI_EVENT && id==WIFI_EVENT_STA_START) {
        xEventGroupSetBits(events, STARTED);
    } else if (base==WIFI_EVENT && id==WIFI_EVENT_STA_DISCONNECTED) {
        last_reason=data ? ((wifi_event_sta_disconnected_t *)data)->reason : 0;
        xEventGroupClearBits(events, UP);
        xEventGroupSetBits(events, LOST);
    } else if (base==IP_EVENT && id==IP_EVENT_STA_GOT_IP && data) {
        ip_event_got_ip_t *info=data;
        if (info->esp_netif==station && info->ip_info.ip.addr!=0)
            xEventGroupSetBits(events, UP);
    }
}

static int digit(char c)
{
    if (c>='0' && c<='9') return c-'0';
    if (c>='a' && c<='f') return c-'a'+10;
    return -1;
}

static int unpack(const char *s, uint8_t *out, size_t low, size_t high)
{
    size_t n=strlen(s);
    if ((n&1) || n<2*low || n>2*high) return 0;
    for (size_t i=0; i<n; i+=2) {
        int a=digit(s[i]), b=digit(s[i+1]);
        if (a<0 || b<0 || (a==0 && b==0)) return 0;
        out[i/2]=(uint8_t)((a<<4)|b);
    }
    return 1;
}

// Probe/response avoids missing early boot messages when the COM port reopens.
static int read_config(wifi_config_t *cfg)
{
    char line[208]={0};
    size_t n=0;
    TickType_t start=xTaskGetTickCount();
    while (xTaskGetTickCount()-start<pdMS_TO_TICKS(120000)) {
        uint8_t c;
        if (uart_read_bytes(UART,&c,1,pdMS_TO_TICKS(250))!=1) continue;
        if (c=='\r') continue;
        if (c=='\n') {
            line[n]=0;
            if (watch_outage && !strcmp(line,"!")) report("WATCH_READY",1);
            if (soak_mode && !strcmp(line,"~")) report("SOAK_READY",1);
            if (!watch_outage && !soak_mode && !strcmp(line,"WIFI?")) report("READY",1);
            if (!strncmp(line,"JOIN ",5)) {
                char *pw=strchr(line+5,' ');
                int ok=0;
                if (pw) {
                    *pw++=0;
                    ok=unpack(line+5,cfg->sta.ssid,1,32) && unpack(pw,cfg->sta.password,8,63);
                }
                wipe(line,sizeof line);
                return ok;
            }
            wipe(line,sizeof line);
            n=0;
        } else if (n<sizeof(line)-1 && c>=32 && c<127) {
            line[n++]=(char)c;
        } else break;
    }
    wipe(line,sizeof line);
    return 0;
}

static int join(int round, TickType_t loss_time)
{
    const bool recovering=watch_outage && round==2;
    const TickType_t limit=pdMS_TO_TICKS(soak_mode ? 90000 : 150000);
    if (soak_mode) loss_time=xTaskGetTickCount();
    for (int attempt=0; attempt<(recovering || soak_mode ? 40 : 3); ++attempt) {
        TickType_t wait=pdMS_TO_TICKS(23000);
        if (recovering || soak_mode) {
            TickType_t elapsed=xTaskGetTickCount()-loss_time;
            if (elapsed>=limit) break;
            if (wait>limit-elapsed) wait=limit-elapsed;
            if (recovering) report("ATTEMPT",attempt+1);
        }
        xEventGroupClearBits(events, UP|LOST);
        esp_err_t e=esp_wifi_connect();
        if (e!=ESP_OK) { report("CONNECT_ERR",e); return 0; }
        EventBits_t b=xEventGroupWaitBits(events, UP|LOST, pdFALSE,pdFALSE,wait);
        if (b&LOST) {
            report("REASON",last_reason);
            // An absent hotspot can take a while to appear. Do not extend
            // the usual retry count for authentication failures.
            if (soak_mode && last_reason!=WIFI_REASON_NO_AP_FOUND && attempt>=2) break;
            vTaskDelay(pdMS_TO_TICKS(recovering || soak_mode ? 3000 : 1400));
            continue;
        }
        if (!(b&UP)) { report("IP_TIMEOUT",round); return 0; }
        if (recovering) report("LOSS_MS",(int)((xTaskGetTickCount()-loss_time)*portTICK_PERIOD_MS));
        report("IP",round);
        return 1;
    }
    report(soak_mode ? "SOAK_NO_LINK" : "NO_LINK",round);
    return 0;
}

// Single TCP handshake, no HTTP payload or account data is sent.
static int tcp_test(const struct addrinfo *ai)
{
    int fd=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
    if (fd<0) return 0;
    int ok=0;
    if (fcntl(fd,F_SETFL,O_NONBLOCK)==0) {
        int rc=connect(fd,ai->ai_addr,ai->ai_addrlen);
        if (rc==0) ok=1;
        else if (errno==EINPROGRESS) {
            fd_set wf;
            FD_ZERO(&wf);
            FD_SET(fd,&wf);
            struct timeval tv={.tv_sec=5,.tv_usec=0};
            if (select(fd+1,NULL,&wf,NULL,&tv)>0 && FD_ISSET(fd,&wf)) {
                int err=-1;
                socklen_t len=sizeof err;
                ok=(getsockopt(fd,SOL_SOCKET,SO_ERROR,&err,&len)==0 && err==0);
            }
        }
    }
    close(fd);
    return ok;
}

#include "soak.h"

#define CHECK(call,tag) do { esp_err_t rc_=(call); if (rc_!=ESP_OK) { report(tag,rc_); goto done; } } while(0)

void app_main(void)
{
    esp_log_level_set("*",ESP_LOG_NONE);
    if (uart_driver_install(UART,2048,0,0,NULL,0)!=ESP_OK) return;
    if (uart_set_baudrate(UART,115200)!=ESP_OK) return;
    report("BOOT",1);
    wifi_config_t config={0};
    int started=0;
    // Start radio only after the PC is listening, then require RAM storage.
    uint8_t ch=0;
    TickType_t start=xTaskGetTickCount();
    while (xTaskGetTickCount()-start<pdMS_TO_TICKS(60000)) {
        if (uart_read_bytes(UART,&ch,1,pdMS_TO_TICKS(200))==1 &&
            (ch=='?' || ch=='!' || ch=='~' || ch=='%')) break;
    }
    if (ch=='%') {
        report("CODEC",codec_id());
        return;
    }
    if (ch!='?' && ch!='!' && ch!='~') return;
    watch_outage=ch=='!';
    soak_mode=ch=='~';
    if (!watch_outage && !soak_mode) {
        bool drawn=h02_begin() && h02_draw(X_CARD);
        report("LCD",drawn ? 1 : 0);
        if (drawn) vTaskDelay(pdMS_TO_TICKS(4500));
    }
    report("INIT",1);
    if (soak_mode) report("CODEC",codec_id());
    events=xEventGroupCreate();
    if (!events) { report("MEM_ERR",1); return; }
    CHECK(nvs_flash_init(),"NVS_ERR");
    CHECK(esp_netif_init(),"NETIF_ERR");
    CHECK(esp_event_loop_create_default(),"LOOP_ERR");
    station=esp_netif_create_default_wifi_sta();
    if (!station) { report("NETIF_ERR",1); return; }
    wifi_init_config_t init=WIFI_INIT_CONFIG_DEFAULT();
    init.nvs_enable=0;
    CHECK(esp_wifi_init(&init),"RADIO_ERR");
    CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM),"STORAGE_ERR");
    CHECK(esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,event,NULL),"EVENT_ERR");
    CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,event,NULL),"EVENT_ERR");
    CHECK(esp_wifi_set_mode(WIFI_MODE_STA),"MODE_ERR");
    CHECK(esp_wifi_start(),"START_ERR");
    started=1;
    if (!(xEventGroupWaitBits(events,STARTED,pdTRUE,pdFALSE,pdMS_TO_TICKS(10000))&STARTED)) {
        report("START_ERR",-1);
        goto done;
    }
    uint16_t count=0;
    esp_err_t scan=esp_wifi_scan_start(NULL,true);
    if (scan==ESP_OK) {
        scan=esp_wifi_scan_get_ap_num(&count);
        esp_wifi_clear_ap_list();
    }
    report("APS",scan==ESP_OK ? (int)count : -1);
    report(soak_mode ? "SOAK_READY" : (watch_outage ? "WATCH_READY" : "READY"),1);
    if (!read_config(&config)) { report("INPUT_ERR",1); goto done; }
    config.sta.threshold.authmode=WIFI_AUTH_WPA2_PSK;
    config.sta.sae_pwe_h2e=WPA3_SAE_PWE_BOTH;
    esp_err_t set=esp_wifi_set_config(WIFI_IF_STA,&config);
    wipe(&config,sizeof config);
    CHECK(set,"CONFIG_ERR");
    if (!join(1,0)) goto done;
    if (soak_mode) {
        monitor_station();
        goto done;
    }
    vTaskDelay(pdMS_TO_TICKS(1300));
    if (xEventGroupGetBits(events)&LOST) { report("UNSTABLE",last_reason); goto done; }
    if (watch_outage) {
        // The AP owner turns off the hotspot. Never initiate this disconnect.
        report("ARMED",1);
        if (!(xEventGroupWaitBits(events,LOST,pdTRUE,pdFALSE,pdMS_TO_TICKS(120000))&LOST)) {
            report("NO_OUTAGE",1); goto done;
        }
        TickType_t loss_time=xTaskGetTickCount();
        report("OUTAGE",last_reason);
        if (!join(2,loss_time)) goto done;
    } else {
        CHECK(esp_wifi_disconnect(),"DROP_ERR");
        if (!(xEventGroupWaitBits(events,LOST,pdTRUE,pdFALSE,pdMS_TO_TICKS(10000))&LOST)) {
            report("DROP_ERR",-1); goto done;
        }
        report("DROP",1);
        vTaskDelay(pdMS_TO_TICKS(1800));
        if (!join(2,0)) goto done;
    }
    vTaskDelay(pdMS_TO_TICKS(watch_outage ? 5000 : 900));
    if (xEventGroupGetBits(events)&LOST) { report("UNSTABLE",last_reason); goto done; }
    struct addrinfo hints={.ai_family=AF_INET,.ai_socktype=SOCK_STREAM};
    struct addrinfo *ai=NULL;
    int dns=getaddrinfo("www.espressif.com","443",&hints,&ai)==0 && ai!=NULL;
    report("DNS",dns);
    if (dns) report("TCP",tcp_test(ai));
    if (ai) freeaddrinfo(ai);
    if (xEventGroupGetBits(events)&LOST) { report("UNSTABLE",last_reason); goto done; }
    report("DONE",1);
done:
    wipe(&config,sizeof config);
    if (started) {
        esp_wifi_disconnect();
        esp_wifi_stop();
    }
}
