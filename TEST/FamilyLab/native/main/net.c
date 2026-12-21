#include "net.h"
#include "esp_wifi.h"
#include "esp_attr.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_log.h"
#include "esp_http_client.h"
#include "esp_heap_caps.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "freertos/semphr.h"
#include "freertos/queue.h"
#include "nvs_flash.h"
#include <string.h>
#include <stdio.h>
#if __has_include("local_config.h")
#include "local_config.h"
#else
#define DESK_WIFI_SSID ""
#define DESK_WIFI_PASSWORD ""
#define DESK_SERVER ""
#define DESK_ACCESS_CODE ""
#endif
static SemaphoreHandle_t lock;
static QueueHandle_t actions;
static EventGroupHandle_t events;
static EXT_RAM_BSS_ATTR desk_snapshot_t shared;
static EXT_RAM_BSS_ATTR desk_model_t candidate;
static const char *TAG="desk_net";
enum { IP_READY=1 };
typedef struct {char *data;size_t len,cap;bool overflow;} response_t;

static void report(desk_link_t link,bool busy,desk_notice_t notice,const desk_model_t *m){
    xSemaphoreTake(lock,portMAX_DELAY);
    busy=busy||uxQueueMessagesWaiting(actions)>0;
    bool changed=shared.link!=link||shared.busy!=busy||shared.notice!=notice;
    if(m&&(!shared.valid||memcmp(m,&shared.model,sizeof *m))){
        shared.model=*m;shared.valid=true;changed=true;
    }
    if(link==NET_AUTH_ERROR&&shared.valid){
        memset(&shared.model,0,sizeof shared.model);shared.valid=false;changed=true;
    }
    shared.link=link;shared.busy=busy;shared.notice=notice;
    if(changed)shared.change++;
    xSemaphoreGive(lock);
}
bool desk_net_snapshot(desk_snapshot_t *dst,uint32_t known){
    if(!lock)return false;
    if(xSemaphoreTake(lock,0)!=pdTRUE)return false;
    bool changed=known!=shared.change;
    if(changed)*dst=shared;
    xSemaphoreGive(lock);return changed;
}
bool desk_net_enqueue(const desk_action_t *a){
    if(!lock||!actions||!a||xSemaphoreTake(lock,0)!=pdTRUE)return false;
    bool ok=false;
    if(shared.valid&&shared.link==NET_ONLINE&&!shared.busy&&shared.model.revision==a->revision
        &&shared.model.version==a->version&&!strcmp(shared.model.day,a->day)){
        ok=xQueueSend(actions,a,0)==pdTRUE;
        if(ok){shared.busy=true;shared.notice=NOTICE_NONE;shared.change++;}
    }
    xSemaphoreGive(lock);return ok;
}
static void wifi_event(void *ctx,esp_event_base_t base,int32_t id,void *data){
    (void)ctx;(void)data;
    if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_DISCONNECTED)xEventGroupClearBits(events,IP_READY);
    if(base==IP_EVENT&&id==IP_EVENT_STA_GOT_IP)xEventGroupSetBits(events,IP_READY);
}
static bool boot_wifi(void){
    if(nvs_flash_init()!=ESP_OK)return false; // Never erase existing NVS automatically.
    if(esp_netif_init()!=ESP_OK||esp_event_loop_create_default()!=ESP_OK)return false;
    if(!esp_netif_create_default_wifi_sta())return false;
    wifi_init_config_t init=WIFI_INIT_CONFIG_DEFAULT();init.nvs_enable=0;
    if(esp_wifi_init(&init)!=ESP_OK||esp_wifi_set_storage(WIFI_STORAGE_RAM)!=ESP_OK)return false;
    if(esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,wifi_event,NULL)!=ESP_OK||
       esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,wifi_event,NULL)!=ESP_OK)return false;
    wifi_config_t cfg={0};
    memcpy(cfg.sta.ssid,DESK_WIFI_SSID,strlen(DESK_WIFI_SSID));
    memcpy(cfg.sta.password,DESK_WIFI_PASSWORD,strlen(DESK_WIFI_PASSWORD));
    cfg.sta.threshold.authmode=WIFI_AUTH_WPA2_PSK;
    cfg.sta.sae_pwe_h2e=WPA3_SAE_PWE_BOTH;
    if(esp_wifi_set_mode(WIFI_MODE_STA)!=ESP_OK||esp_wifi_set_config(WIFI_IF_STA,&cfg)!=ESP_OK||esp_wifi_start()!=ESP_OK)return false;
    return true;
}
static esp_err_t receive(esp_http_client_event_t *ev){
    if(ev->event_id==HTTP_EVENT_ON_DATA){
        response_t *r=ev->user_data;
        if(ev->data_len<0||(size_t)ev->data_len>=r->cap-r->len){r->overflow=true;return ESP_FAIL;}
        memcpy(r->data+r->len,ev->data,(size_t)ev->data_len);r->len+=(size_t)ev->data_len;r->data[r->len]=0;
    }
    return ESP_OK;
}
static int http(const char *path,const char *body,response_t *r){
    char url[128],auth[80];
    if(snprintf(url,sizeof url,"%s%s",DESK_SERVER,path)>=(int)sizeof url)return 0;
    if(snprintf(auth,sizeof auth,"Bearer %s",DESK_ACCESS_CODE)>=(int)sizeof auth)return 0;
    r->len=0;r->overflow=false;r->data[0]=0;
    esp_http_client_config_t cfg={
        .url=url,.timeout_ms=4000,.event_handler=receive,.user_data=r,
        .disable_auto_redirect=true,.buffer_size=2048
    };
    esp_http_client_handle_t h=esp_http_client_init(&cfg);if(!h)return 0;
    esp_err_t err=esp_http_client_set_header(h,"Authorization",auth);
    if(err==ESP_OK&&body){
        err=esp_http_client_set_method(h,HTTP_METHOD_POST);
        if(err==ESP_OK)err=esp_http_client_set_header(h,"Content-Type","application/json");
        if(err==ESP_OK)err=esp_http_client_set_post_field(h,body,(int)strlen(body));
    }
    if(err==ESP_OK)err=esp_http_client_perform(h);
    int status=err==ESP_OK&&!r->overflow?esp_http_client_get_status_code(h):0;
    esp_http_client_cleanup(h);return status;
}
static void worker(void *unused){
    (void)unused;
    if(!boot_wifi()){report(NET_START_ERROR,false,NOTICE_NONE,NULL);vTaskDelete(NULL);return;}
    char *buffer=heap_caps_malloc(DESK_RESPONSE_MAX,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    if(!buffer){report(NET_START_ERROR,false,NOTICE_NONE,NULL);vTaskDelete(NULL);return;}
    response_t response={.data=buffer,.cap=DESK_RESPONSE_MAX};
    desk_action_t pending={0};bool have=false;
    desk_notice_t notice=NOTICE_NONE;
    for(;;){
        if(!have&&xQueueReceive(actions,&pending,0)==pdTRUE){have=true;notice=NOTICE_NONE;}
        if(!(xEventGroupGetBits(events)&IP_READY)){
            report(NET_OFFLINE,have,notice,NULL);
            (void)esp_wifi_connect();
            xEventGroupWaitBits(events,IP_READY,pdFALSE,pdTRUE,pdMS_TO_TICKS(4000));
            if(!(xEventGroupGetBits(events)&IP_READY)){vTaskDelay(pdMS_TO_TICKS(1200));continue;}
        }
        if(have){
            char body[512];
            if(!desk_encode_action(&pending,body,sizeof body)){
                have=false;notice=NOTICE_REJECTED;
            }else{
                int rc=http("/api/action",body,&response);
                if(rc>=200&&rc<300){have=false;notice=NOTICE_SAVED;}
                else if(rc==401||rc==403){have=false;notice=NOTICE_REJECTED;report(NET_AUTH_ERROR,false,notice,NULL);}
                else if(rc==409){have=false;notice=NOTICE_STALE;}
                else if(rc>=400&&rc<500){have=false;notice=NOTICE_REJECTED;}
                else {notice=NOTICE_UNKNOWN;report(NET_OFFLINE,true,notice,NULL);vTaskDelay(pdMS_TO_TICKS(2000));continue;}
            }
        }
        int rc=http("/api/device/state",NULL,&response);
        if(rc==200&&desk_decode(response.data,&candidate))report(NET_ONLINE,have,notice,&candidate);
        else if(rc==401||rc==403)report(NET_AUTH_ERROR,have,notice,NULL);
        else if(rc==200||rc==404)report(NET_SCHEMA_ERROR,have,notice,NULL);
        else report(NET_OFFLINE,have,notice,NULL);
        // Poll with a bounded interval, but wake early for a touch action.
        if(!have&&xQueueReceive(actions,&pending,pdMS_TO_TICKS(1500))==pdTRUE){have=true;notice=NOTICE_NONE;}
    }
}
static bool private_url(const char *url){
    unsigned a,b,c,d,port;int end=0;
    if(sscanf(url,"http://%u.%u.%u.%u:%u%n",&a,&b,&c,&d,&port,&end)!=5||
       end<=0||url[end]||a>255||b>255||c>255||d>255||port==0||port>65535)return false;
    return a==10||(a==172&&b>=16&&b<=31)||(a==192&&b==168);
}
bool desk_net_start(void){
    lock=xSemaphoreCreateMutex();actions=xQueueCreate(1,sizeof(desk_action_t));events=xEventGroupCreate();
    if(!lock||!actions||!events)return false;
    shared.change=1;shared.link=NET_UNCONFIGURED;
    if(!strlen(DESK_WIFI_SSID)||!strlen(DESK_ACCESS_CODE)||!strlen(DESK_SERVER))return true;
    if(strlen(DESK_WIFI_SSID)>32||strlen(DESK_WIFI_PASSWORD)<8||strlen(DESK_WIFI_PASSWORD)>63||strlen(DESK_ACCESS_CODE)!=32||!private_url(DESK_SERVER)){
        report(NET_START_ERROR,false,NOTICE_NONE,NULL);return false;
    }
    report(NET_CONNECTING,false,NOTICE_NONE,NULL);
    if(xTaskCreate(worker,"desk_cloud",8192,NULL,4,NULL)!=pdPASS){
        ESP_LOGE(TAG,"Network task allocation failed");report(NET_START_ERROR,false,NOTICE_NONE,NULL);return false;
    }
    return true;
}
