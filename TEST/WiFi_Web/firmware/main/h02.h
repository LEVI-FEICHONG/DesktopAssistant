#pragma once
// KAC-N200-2432KHWIG20-A8, H02. Run only with the e-paper display unplugged.
// Wiring uses the P4 header as GPIO numbers, not physical pin numbers.
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "captions.h"

enum { X_CLK=20, X_MOSI=21, X_CS=22, X_DC=23, X_RES=32, X_W=320, X_H=240 };
#define X_ROTATION 0x60
static spi_device_handle_t xdev;
static bool xready;

static bool transmit(const void *data, size_t count)
{
    const uint8_t *src=data;
    while (count) {
        size_t n=count>32 ? 32 : count;
        spi_transaction_t tx={.length=n*8,.tx_buffer=src};
        if (spi_device_polling_transmit(xdev,&tx)!=ESP_OK) return false;
        src+=n;
        count-=n;
    }
    return true;
}

static bool command(uint8_t cmd, const uint8_t *payload, size_t length)
{
    gpio_set_level(X_CS,0);
    gpio_set_level(X_DC,0);
    bool ok=transmit(&cmd,1);
    gpio_set_level(X_DC,1);
    if (ok && length) ok=transmit(payload,length);
    gpio_set_level(X_CS,1);
    return ok;
}

static bool h02_begin(void)
{
    gpio_config_t ctl={.pin_bit_mask=(1ULL<<X_CS)|(1ULL<<X_DC)|(1ULL<<X_RES),
                       .mode=GPIO_MODE_OUTPUT};
    if (gpio_config(&ctl)!=ESP_OK) return false;
    gpio_set_level(X_CS,1);
    gpio_set_level(X_RES,0);
    spi_bus_config_t bus={.mosi_io_num=X_MOSI,.miso_io_num=-1,.sclk_io_num=X_CLK,
        .quadwp_io_num=-1,.quadhd_io_num=-1,.data4_io_num=-1,.data5_io_num=-1,
        .data6_io_num=-1,.data7_io_num=-1};
    if (spi_bus_initialize(SPI2_HOST,&bus,SPI_DMA_DISABLED)!=ESP_OK) return false;
    spi_device_interface_config_t device={.mode=0,.clock_speed_hz=10000000,
        .spics_io_num=-1,.queue_size=1};
    if (spi_bus_add_device(SPI2_HOST,&device,&xdev)!=ESP_OK) return false;
    vTaskDelay(pdMS_TO_TICKS(100));
    gpio_set_level(X_RES,1);
    vTaskDelay(pdMS_TO_TICKS(200));
    if (!command(0x11,NULL,0)) return false;
    vTaskDelay(pdMS_TO_TICKS(120));
    // 沿用灵鱼 H02 的初始化参数，仅调整横屏方向。
    static const struct { uint8_t cmd,n,data[14]; } seq[]={
        {0x36,1,{X_ROTATION}},{0x3a,1,{5}},{0xb2,5,{12,12,0,51,51}},
        {0xb7,1,{0x35}},{0xbb,1,{0x32}},{0xc2,1,{1}},{0xc3,1,{0x15}},
        {0xc4,1,{0x20}},{0xc6,1,{0x0f}},{0xd0,2,{0xa4,0xa1}},
        {0xe0,14,{0xd0,8,14,9,9,5,0x31,0x33,0x48,0x17,0x14,0x15,0x31,0x34}},
        {0xe1,14,{0xd0,8,14,9,9,0x15,0x31,0x33,0x48,0x17,0x14,0x15,0x31,0x34}},
        {0x21,0,{0}},{0x29,0,{0}}
    };
    for (unsigned i=0;i<sizeof seq/sizeof seq[0];++i)
        if (!command(seq[i].cmd,seq[i].data,seq[i].n)) return false;
    vTaskDelay(pdMS_TO_TICKS(80));
    xready=true;
    return true;
}

// 只保留一行像素，给联网组件留出内存。
static uint8_t linebuf[X_W*2];
static void put(int x,uint16_t c)
{
    if ((unsigned)x<X_W) {
        linebuf[x*2]=(uint8_t)(c>>8);
        linebuf[x*2+1]=(uint8_t)c;
    }
}

static void caption(int y,int top,int x,const Word *word,uint16_t color)
{
    int row=y-top;
    if ((unsigned)row>=word->h) return;
    if (x<0) x=(X_W-word->w)/2;
    const uint8_t *bits=word->mask+row*((word->w+7)/8);
    for (int i=0;i<word->w;++i)
        if (bits[i/8]&(128>>(i%8))) put(x+i,color);
}

enum { X_CARD, X_SCAN, X_CONNECT, X_FIRST, X_REJOIN, X_SECOND, X_DNS,
       X_ONLINE, X_LOCAL, X_RETRY, X_FAIL };
static bool h02_draw(int phase)
{
    if (!xready) return false;
    const uint8_t cols[]={0,0,1,63}, rows[]={0,0,0,239};
    if (!command(0x2a,cols,4) || !command(0x2b,rows,4)) return false;
    gpio_set_level(X_CS,0);
    gpio_set_level(X_DC,0);
    uint8_t ramwr=0x2c;
    bool ok=transmit(&ramwr,1);
    gpio_set_level(X_DC,1);
    const uint16_t bg=0x08e5, ink=0xf7df, muted=0xa61b, mint=0x56d6;
    const uint16_t mark=(phase==X_FAIL)?0xf30a:
        ((phase==X_LOCAL || phase==X_RETRY)?0xfe68:mint);
    static const uint16_t bars[]={0xf800,0x07e0,0x001f,0xffff,0x0000};
    static const int progress[]={0,1,2,3,4,5,6,7,6,2,0};
    for (int y=0;ok && y<X_H;++y) {
        for (int x=0;x<X_W;++x) {
            uint16_t c=bg;
            if (phase==X_CARD) {
                if (x==0 || x==319 || y==0 || y==239) c=ink;
                if (y>=80 && y<164 && x>=15 && x<305) c=bars[(x-15)/58];
                if (y>=17 && y<=29 && x>=160-(y-17) && x<=160+(y-17)) c=mint;
            } else {
                if (y>=47 && y<49 && x>=19 && x<301) c=0x222a;
                int dx=x-160,dy=y-116, r2=dx*dx+dy*dy;
                if (dy<=0 && dx>=dy && dx<=-dy &&
                    ((r2>=1764 && r2<2304)||(r2>=784 && r2<1156)||
                     (r2>=196 && r2<400))) c=mark;
                if (r2<=36) c=mark;
                if (x>=22 && x<298 && y>=207 && y<214 && (x-22)%40<36)
                    c=((x-22)/40<progress[phase])?mark:0x2a8d;
            }
            put(x,c);
        }
        if (phase==X_CARD) {
            caption(y,42,-1,&word_card,ink);
            caption(y,179,-1,&word_order,ink);
            caption(y,209,-1,&word_panel,muted);
        } else {
            caption(y,18,20,&word_head,ink);
            caption(y,19,300-word_radio.w,&word_radio,muted);
            caption(y,139,-1,labels[phase],ink);
            caption(y,177,-1,(phase==X_FAIL || phase==X_LOCAL)?&word_detail:&word_note,muted);
        }
        ok=transmit(linebuf,sizeof linebuf);
        if ((y&63)==63) vTaskDelay(1);
    }
    gpio_set_level(X_CS,1);
    if (!ok) xready=false;
    return ok;
}
