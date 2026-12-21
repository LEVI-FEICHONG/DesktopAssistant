#include "ui.h"
#include "net.h"
#include "esp_timer.h"
#include "esp_random.h"
#include "esp_log.h"
#include "esp_attr.h"
#include <stdio.h>
#include <string.h>
#include <stdint.h>

LV_FONT_DECLARE(desk_font_20);
LV_FONT_DECLARE(desk_mascot_112);
#define PAPER 0xf5f5ee
#define WHITE 0xfffefa
#define INK 0x25463b
#define MUTED 0x718675
#define GREEN 0x26755e
#define PALE 0xe3efdf
#define LINE 0xd7e3d7
#define GOLD 0xb67822
#define GOLD_BG 0xffefcc
#define RED 0xa95b39
#define BLUE 0x567798
typedef enum { HOME,TASKS,FOCUS,ME } page_t;
static const char *const phase_text[]={"进行中","待审核","待补做","审核通过"};
static const char *const status_text[]={"未完成","完成中","已完成"};
static const char *const tier_text[]={"短期","中期","长期"};
static const char *const page_text[]={"首页","今日事项","专注","我的"};
static const char *const link_text[]={"未配置","正在联网","连接中断","已连接","访问码失效","服务版本不匹配","联网初始化失败"};
static const char *const notice_text[]={"","操作已保存","清单已更新，请重试","等待确认，自动重试","操作未通过，请核对"};
static EXT_RAM_BSS_ATTR desk_snapshot_t snap, next;
static desk_focus_t focus;
static lv_obj_t *root,*content,*modal,*timer_label,*timer_state,*mascot,*eye1,*eye2,*mouth,*banner,*diag_target;
static lv_obj_t *sparkles[5];
static page_t page;
static char task_id[41];
static int chosen;
static uint64_t pat_until,celebrate_until,timer_tip_until;
static bool started;
static unsigned diag_step;
static const char *TAG="desk_ui";
static uint64_t ms(void){return (uint64_t)esp_timer_get_time()/1000U;}
static lv_color_t color(uint32_t c){return lv_color_hex(c);}
static void render(void);
static void start_app(void);
static lv_obj_t *block(lv_obj_t *parent,int x,int y,int w,int h,uint32_t bg,int radius){
    lv_obj_t *o=lv_obj_create(parent);
    lv_obj_remove_style_all(o);lv_obj_set_pos(o,x,y);lv_obj_set_size(o,w,h);
    lv_obj_set_style_bg_color(o,color(bg),0);lv_obj_set_style_bg_opa(o,LV_OPA_COVER,0);
    lv_obj_set_style_radius(o,radius,0);lv_obj_remove_flag(o,LV_OBJ_FLAG_SCROLLABLE|LV_OBJ_FLAG_CLICKABLE);
    return o;
}
static lv_obj_t *label(lv_obj_t *parent,int x,int y,int w,int h,const char *text,const lv_font_t *font,uint32_t fg,lv_text_align_t align){
    lv_obj_t *o=lv_label_create(parent);
    lv_obj_set_pos(o,x,y);lv_obj_set_size(o,w,h);lv_obj_set_style_text_font(o,font,0);
    lv_obj_set_style_text_color(o,color(fg),0);lv_obj_set_style_text_align(o,align,0);
    lv_label_set_long_mode(o,LV_LABEL_LONG_DOT);lv_label_set_text(o,text);return o;
}
static lv_obj_t *btn(lv_obj_t *parent,int x,int y,int w,int h,const char *text,uint32_t bg,uint32_t fg,lv_event_cb_t cb,void *data){
    lv_obj_t *o=lv_button_create(parent);lv_obj_remove_style_all(o);
    lv_obj_set_pos(o,x,y);lv_obj_set_size(o,w,h);lv_obj_set_style_radius(o,12,0);
    lv_obj_set_style_bg_color(o,color(bg),0);lv_obj_set_style_bg_opa(o,LV_OPA_COVER,0);
    lv_obj_set_style_bg_color(o,color(0xc6dfce),LV_STATE_PRESSED);
    lv_obj_set_style_bg_color(o,color(0xe5e9df),LV_STATE_DISABLED);
    lv_obj_remove_flag(o,LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_t *t=lv_label_create(o);lv_obj_set_width(t,w-12);lv_obj_set_style_text_font(t,&desk_font_20,0);
    lv_obj_set_style_text_color(t,color(fg),0);lv_obj_set_style_text_align(t,LV_TEXT_ALIGN_CENTER,0);
    lv_label_set_long_mode(t,LV_LABEL_LONG_DOT);lv_label_set_text(t,text);lv_obj_center(t);
    if(cb)lv_obj_add_event_cb(o,cb,LV_EVENT_CLICKED,data);
    return o;
}
static void disable(lv_obj_t *o,bool value){if(value){lv_obj_add_state(o,LV_STATE_DISABLED);lv_obj_t *t=lv_obj_get_child(o,0);if(t)lv_obj_set_style_text_color(t,color(MUTED),0);}}
static void modal_close(void){if(modal){lv_obj_delete(modal);modal=NULL;}}
static void close_event(lv_event_t *e){(void)e;modal_close();}
static lv_obj_t *dialog(const char *title){
    modal_close();
    modal=block(root,0,0,800,480,0x152d22,0);lv_obj_set_style_bg_opa(modal,LV_OPA_60,0);
    lv_obj_add_flag(modal,LV_OBJ_FLAG_CLICKABLE);
    lv_obj_t *panel=block(modal,135,71,530,338,WHITE,20);
    label(panel,20,16,490,32,title,&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
    btn(panel,18,278,146,44,"取消",PALE,INK,close_event,NULL);
    return panel;
}
static bool can_write(void){
    return snap.valid&&snap.link==NET_ONLINE&&!snap.busy&&desk_editable(&snap.model);
}
static void send_action(desk_op_t op,const char *id,desk_task_status_t status){
    char key[33];uint32_t a=esp_random(),b=esp_random(),c=esp_random(),d=esp_random();
    snprintf(key,sizeof key,"%08lx%08lx%08lx%08lx",(unsigned long)a,(unsigned long)b,(unsigned long)c,(unsigned long)d);
    desk_action_t action;
    if(can_write()&&desk_make_action(&snap.model,op,id,status,key,&action)&&desk_net_enqueue(&action)){
        snap.busy=true;modal_close();render();
    }else{modal_close();render();}
}
static lv_obj_t *scroll_text(lv_obj_t *parent,int x,int y,int w,int h,const char *text){
    lv_obj_t *container=block(parent,x,y,w,h,WHITE,0);
    lv_obj_add_flag(container,LV_OBJ_FLAG_SCROLLABLE);lv_obj_set_scroll_dir(container,LV_DIR_VER);
    lv_obj_t *t=label(container,0,0,w-8,LV_SIZE_CONTENT,text,&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_LEFT);
    lv_label_set_long_mode(t,LV_LABEL_LONG_WRAP);return container;
}
static void save_status(lv_event_t *e){(void)e;send_action(DESK_SET_STATUS,task_id,chosen);}
static void choose_status(lv_event_t *e){
    chosen=(int)(intptr_t)lv_event_get_user_data(e);
    lv_obj_t *panel=lv_obj_get_child(modal,0);
    for(int i=0;i<3;i++){
        lv_obj_t *o=lv_obj_get_child(panel,3+i);
        if(o)lv_obj_set_style_bg_color(o,color(i==chosen?0xa8d5b8:PALE),0);
    }
}
static void task_dialog(int i){
    if(!snap.valid||i<0||i>=snap.model.task_count)return;
    const desk_task_t *t=&snap.model.tasks[i];memcpy(task_id,t->id,sizeof task_id);chosen=t->status;
    lv_obj_t *p=dialog(t->title);
    char detail[560];snprintf(detail,sizeof detail,"%s\n%s",t->title,t->detail[0]?t->detail:"请选择事项状态");
    scroll_text(p,20,57,490,83,detail);
    for(int k=0;k<3;k++){
        lv_obj_t *b=btn(p,20+k*163,150,155,66,status_text[k],k==chosen?0xa8d5b8:PALE,INK,choose_status,(void*)(intptr_t)k);
        disable(b,!can_write());
    }
    label(p,20,230,490,28,can_write()?"家长审核后才会增加星星":"当前无法修改，请查看连接及审核状态",&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_LEFT);
    disable(btn(p,328,278,184,44,"保存状态",GREEN,WHITE,save_status,NULL),!can_write());
}
static void task_event(lv_event_t *e){task_dialog((int)(intptr_t)lv_event_get_user_data(e));}
static void submit_confirm(lv_event_t *e){(void)e;send_action(DESK_SUBMIT,NULL,DESK_TODO);}
static void submit_event(lv_event_t *e){
    (void)e;if(!can_write()||!snap.model.task_count||desk_done(&snap.model)!=snap.model.task_count)return;
    lv_obj_t *p=dialog("提交今日清单？");char b[96];
    snprintf(b,sizeof b,"%d 项全部完成",snap.model.task_count);label(p,20,73,490,50,b,&desk_font_20,GREEN,LV_TEXT_ALIGN_CENTER);
    snprintf(b,sizeof b,"审核后预计获得 %d 颗星星",desk_reward(&snap.model));label(p,20,138,490,36,b,&desk_font_20,GOLD,LV_TEXT_ALIGN_CENTER);
    label(p,20,203,490,40,"现在的余额保持不变",&desk_font_20,MUTED,LV_TEXT_ALIGN_CENTER);
    btn(p,328,278,184,44,"提交给家长",GREEN,WHITE,submit_confirm,NULL);
}
static const char *submit_text(void){
    if(snap.busy)return "正在确认操作";
    if(snap.model.phase==DESK_PENDING)return "已提交，等待家长审核";
    if(snap.model.phase==DESK_APPROVED)return "已审核，星星到账";
    return "提交今日清单";
}
static void list_tasks(lv_obj_t *parent,int x,int y,int w,int h){
    lv_obj_t *list=block(parent,x,y,w,h,WHITE,0);
    lv_obj_add_flag(list,LV_OBJ_FLAG_SCROLLABLE);lv_obj_set_scroll_dir(list,LV_DIR_VER);
    lv_obj_set_scrollbar_mode(list,LV_SCROLLBAR_MODE_AUTO);
    if(!snap.model.task_count){label(list,8,25,w-16,60,"等待家长安排今日事项",&desk_font_20,MUTED,LV_TEXT_ALIGN_CENTER);return;}
    for(int i=0;i<snap.model.task_count;i++){
        desk_task_t *t=&snap.model.tasks[i];lv_obj_t *r=block(list,0,i*60,w-5,56,0xf7f8f1,9);
        lv_obj_add_flag(r,LV_OBJ_FLAG_CLICKABLE);lv_obj_add_event_cb(r,task_event,LV_EVENT_CLICKED,(void*)(intptr_t)i);
        uint32_t accent=t->status==DESK_DONE?GREEN:t->status==DESK_DOING?GOLD:MUTED;
        char number[8];snprintf(number,sizeof number,"%02d",i+1);
        lv_obj_t *chip=block(r,8,10,36,36,PALE,9);label(chip,0,7,36,25,t->status==DESK_DONE?"完成":number,&lv_font_source_han_sans_sc_16_cjk,accent,LV_TEXT_ALIGN_CENTER);
        label(r,54,4,w-233,28,t->title,&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
        label(r,54,32,w-233,24,t->detail,&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_LEFT);
        char b[20];snprintf(b,sizeof b,"+%d 星",t->stars);
        label(r,w-170,15,67,28,b,&lv_font_source_han_sans_sc_16_cjk,GOLD,LV_TEXT_ALIGN_CENTER);
        label(r,w-101,14,88,30,status_text[t->status],&desk_font_20,accent,LV_TEXT_ALIGN_CENTER);
    }
}
static void change_page(lv_event_t *e){page=(page_t)(intptr_t)lv_event_get_user_data(e);modal_close();render();}
static void pat(lv_event_t *e){(void)e;pat_until=ms()+800;}
static void buddy(lv_obj_t *p,int x,int y){
    mascot=block(p,x,y,148,144,PALE,18);
    lv_obj_set_style_bg_opa(mascot,LV_OPA_TRANSP,0);
    uint32_t body=snap.model.avatar==DESK_LEAF?0x7bba78:0xf1bd56;
    const char *glyph=snap.model.avatar==DESK_LEAF?"●":snap.model.avatar==DESK_MOON?"☾":"★";
    label(mascot,0,-4,148,150,glyph,&desk_mascot_112,body,LV_TEXT_ALIGN_CENTER);
    eye1=block(mascot,54,66,9,15,0x6a4b37,5);
    eye2=block(mascot,84,66,9,15,0x6a4b37,5);
    mouth=block(mascot,64,87,18,8,0x9d5e3d,5);
    lv_obj_add_flag(mascot,LV_OBJ_FLAG_CLICKABLE);lv_obj_add_event_cb(mascot,pat,LV_EVENT_CLICKED,NULL);
}
static void progress_bar(lv_obj_t *p,int x,int y,int w,int h){
    lv_obj_t *bar=block(p,x,y,w,h,0xe4eade,4);
    if(snap.model.task_count&&desk_done(&snap.model))block(bar,0,0,w*desk_done(&snap.model)/snap.model.task_count,h,0x56a789,4);
}
static void home(void){
    lv_obj_t *left=block(content,0,0,246,337,PALE,20);
    lv_obj_t *right=block(content,258,0,514,337,WHITE,20);
    label(left,16,12,130,30,"学习伙伴",&desk_font_20,GREEN,LV_TEXT_ALIGN_LEFT);
    btn(left,166,10,67,43,"拍拍我",WHITE,GREEN,pat,NULL);
    buddy(left,49,62);
    label(left,12,219,222,32,snap.model.name,&desk_font_20,INK,LV_TEXT_ALIGN_CENTER);
    const char *phrase=snap.model.phase==DESK_APPROVED?"今天的努力被看见啦":snap.model.phase==DESK_PENDING?"一起等待家长审核":snap.model.phase==DESK_RETURNED?"我们再补做一下":"我们先完成一件小事";
    label(left,8,252,230,30,phrase,&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_CENTER);
    btn(left,15,287,216,42,"开始专注",WHITE,GREEN,change_page,(void*)(intptr_t)FOCUS);
    label(right,16,10,230,28,"今天的事项",&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
    char b[75];snprintf(b,sizeof b,"%d / %d 已完成",desk_done(&snap.model),snap.model.task_count);
    label(right,16,39,320,25,b,&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_LEFT);
    label(right,340,15,158,28,phase_text[snap.model.phase],&desk_font_20,GREEN,LV_TEXT_ALIGN_RIGHT);
    progress_bar(right,16,68,482,8);
    list_tasks(right,16,88,482,192);
    disable(btn(right,16,287,482,43,submit_text(),GREEN,WHITE,submit_event,NULL),!can_write()||!snap.model.task_count||desk_done(&snap.model)!=snap.model.task_count);
}
static void note_event(lv_event_t *e){
    (void)e;lv_obj_t *p=dialog("家长留言");scroll_text(p,20,63,490,205,snap.model.note);
}
static void tasks_page(void){
    lv_obj_t *p=block(content,0,0,772,337,WHITE,20);
    char b[80];snprintf(b,sizeof b,"%d / %d 已完成   预计 %d 星",desk_done(&snap.model),snap.model.task_count,desk_reward(&snap.model));
    label(p,16,9,460,28,"今日事项",&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
    label(p,16,39,540,26,b,&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_LEFT);
    label(p,570,13,182,30,phase_text[snap.model.phase],&desk_font_20,GREEN,LV_TEXT_ALIGN_RIGHT);
    progress_bar(p,16,66,740,8);
    int top=83;
    if(snap.model.note[0]){btn(p,16,79,220,39,"查看家长留言",GOLD_BG,RED,note_event,NULL);label(p,250,85,502,29,snap.model.note,&desk_font_20,RED,LV_TEXT_ALIGN_LEFT);top=123;}
    list_tasks(p,16,top,740,278-top);
    disable(btn(p,432,286,324,43,submit_text(),GREEN,WHITE,submit_event,NULL),!can_write()||!snap.model.task_count||desk_done(&snap.model)!=snap.model.task_count);
}
static void focus_duration(lv_event_t *e){
    if(focus.running)return;
    char id[41];memcpy(id,focus.task_id,sizeof id);
    desk_focus_init(&focus,(unsigned)(intptr_t)lv_event_get_user_data(e));memcpy(focus.task_id,id,sizeof id);render();
}
static void focus_toggle(lv_event_t *e){(void)e;desk_focus_toggle(&focus,ms());render();}
static void focus_reset(lv_event_t *e){
    (void)e;focus.running=false;focus.left_ms=focus.total_ms;render();
}
static void focus_select(lv_event_t *e){
    if(focus.running)return;
    unsigned idx=lv_dropdown_get_selected(lv_event_get_target(e));
    if(idx<(unsigned)snap.model.task_count)memcpy(focus.task_id,snap.model.tasks[idx].id,sizeof focus.task_id);
}
static void focus_finish(lv_event_t *e){
    (void)e;for(int i=0;i<snap.model.task_count;i++)if(!strcmp(focus.task_id,snap.model.tasks[i].id)){task_dialog(i);break;}
}
static void update_timer(void){
    if(!timer_label)return;
    uint32_t sec=(focus.left_ms+999)/1000;char t[16];
    snprintf(t,sizeof t,"%02lu:%02lu",(unsigned long)(sec/60),(unsigned long)(sec%60));
    if(strcmp(lv_label_get_text(timer_label),t))lv_label_set_text(timer_label,t);
    const char *state=focus.running?"正在专注":focus.left_ms==0?"专注结束":focus.left_ms<focus.total_ms?"已暂停":"准备专注";
    if(strcmp(lv_label_get_text(timer_state),state))lv_label_set_text(timer_state,state);
}
static void focus_page(void){
    lv_obj_t *a=block(content,0,0,376,337,WHITE,20);lv_obj_t *b=block(content,388,0,384,337,PALE,20);
    label(a,16,12,240,28,"专注时光",&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
    lv_obj_t *ring=block(a,96,55,184,184,0xe0eddf,92);lv_obj_t *center=block(ring,9,9,166,166,WHITE,83);
    timer_state=label(center,8,32,150,28,"准备专注",&desk_font_20,MUTED,LV_TEXT_ALIGN_CENTER);
    timer_label=label(center,0,65,166,58,"25:00",&lv_font_montserrat_44,INK,LV_TEXT_ALIGN_CENTER);
    update_timer();
    btn(a,15,280,168,45,"重置",PALE,GREEN,focus_reset,NULL);
    btn(a,193,280,168,45,focus.running?"暂停":"开始",GREEN,WHITE,focus_toggle,NULL);
    label(b,16,9,352,32,"这次做什么？",&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
    if(snap.model.task_count){
        int selected=0;static char options[DESK_MAX_TASKS*122];size_t pos=0;options[0]=0;
        for(int i=0;i<snap.model.task_count;i++){
            if(!strcmp(focus.task_id,snap.model.tasks[i].id))selected=i;
            int n=snprintf(options+pos,sizeof options-pos,"%s%s",i?"\n":"",snap.model.tasks[i].title);
            if(n<0||(size_t)n>=sizeof options-pos)break;
            pos+=(size_t)n;
        }
        memcpy(focus.task_id,snap.model.tasks[selected].id,sizeof focus.task_id);
        lv_obj_t *drop=lv_dropdown_create(b);lv_obj_set_pos(drop,16,52);lv_obj_set_size(drop,352,47);
        lv_obj_set_style_text_font(drop,&lv_font_source_han_sans_sc_16_cjk,0);lv_dropdown_set_options(drop,options);
        lv_dropdown_set_selected(drop,selected);lv_obj_add_event_cb(drop,focus_select,LV_EVENT_VALUE_CHANGED,NULL);
        lv_obj_t *items=lv_dropdown_get_list(drop);if(items)lv_obj_set_style_text_font(items,&lv_font_source_han_sans_sc_16_cjk,0);
        disable(drop,focus.running);
    }else label(b,16,60,352,31,"暂无事项，仍可独立计时",&desk_font_20,MUTED,LV_TEXT_ALIGN_CENTER);
    const char *m[]={"5 分钟","15 分钟","25 分钟"};
    for(int i=0;i<3;i++)disable(btn(b,16+i*118,112,112,45,m[i],focus.total_ms==(uint32_t[]){300000,900000,1500000}[i]?0xb9dfc4:WHITE,INK,focus_duration,(void*)(intptr_t)(int[]){5,15,25}[i]),focus.running);
    buddy(b,118,147);
    lv_obj_set_style_transform_scale_x(mascot,160,0);lv_obj_set_style_transform_scale_y(mascot,160,0); // 62.5% sketch-sized companion
    label(b,16,263,352,28,"计时后由自己确认事项",&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_CENTER);
    disable(btn(b,16,290,352,40,"查看事项 / 确认完成",WHITE,GREEN,focus_finish,NULL),!snap.model.task_count);
}
static void ledger_event(lv_event_t *e){
    (void)e;lv_obj_t *p=dialog("近期星星流水");
    lv_obj_t *list=block(p,16,60,498,209,WHITE,0);lv_obj_add_flag(list,LV_OBJ_FLAG_SCROLLABLE);lv_obj_set_scroll_dir(list,LV_DIR_VER);
    for(int i=0;i<snap.model.ledger_count;i++){
        desk_entry_t *l=&snap.model.ledger[i];char b[24];snprintf(b,sizeof b,"%+ld",(long)l->amount);
        label(list,4,i*52,374,25,l->reason,&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
        label(list,4,i*52+28,330,23,l->created,&lv_font_montserrat_14,MUTED,LV_TEXT_ALIGN_LEFT);
        label(list,386,i*52,104,30,b,&lv_font_montserrat_20,l->amount>=0?GREEN:RED,LV_TEXT_ALIGN_RIGHT);
    }
}
static void me(void){
    lv_obj_t *a=block(content,0,0,260,337,PALE,20);lv_obj_t *b=block(content,272,0,500,337,WHITE,20);
    buddy(a,56,26);
    label(a,12,179,236,35,snap.model.name,&desk_font_20,INK,LV_TEXT_ALIGN_CENTER);
    char count[48];snprintf(count,sizeof count,"★ %ld 星",(long)snap.model.balance);
    lv_obj_t *w=block(a,16,222,228,52,GOLD_BG,12);label(w,0,13,228,30,count,&desk_font_20,GOLD,LV_TEXT_ALIGN_CENTER);
    btn(a,16,284,228,44,"查看星星记录",WHITE,GREEN,ledger_event,NULL);
    label(b,16,12,462,34,"我的愿望",&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
    lv_obj_t *list=block(b,16,53,468,239,WHITE,0);lv_obj_add_flag(list,LV_OBJ_FLAG_SCROLLABLE);lv_obj_set_scroll_dir(list,LV_DIR_VER);
    for(int i=0;i<snap.model.wish_count;i++){
        desk_wish_t *w=&snap.model.wishes[i];char v[42];
        if(w->redeemed)strcpy(v,"已兑换");else snprintf(v,sizeof v,"%ld 星",(long)w->cost);
        lv_obj_t *r=block(list,0,i*68,462,63,0xf8f9f2,10);
        label(r,10,5,316,28,w->title,&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
        label(r,10,35,65,25,tier_text[w->tier],&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_LEFT);
        label(r,328,13,124,32,v,&desk_font_20,GOLD,LV_TEXT_ALIGN_RIGHT);
        lv_obj_t *bar=block(r,80,45,230,6,LINE,3);
        int bw=w->redeemed?230:(int)((int64_t)snap.model.balance*230/w->cost);if(bw>230)bw=230;if(bw>0)block(bar,0,0,bw,6,0x56a789,3);
    }
    label(b,16,304,468,24,snap.model.wish_total>snap.model.wish_count?"仅显示前 24 个愿望，其余请家长查看":"想兑换愿望时，请告诉家长",&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_CENTER);
}
static void render(void){
    modal=NULL;mascot=eye1=eye2=mouth=timer_label=timer_state=banner=NULL;memset(sparkles,0,sizeof sparkles);
    lv_obj_clean(root);lv_obj_set_style_bg_color(root,color(PAPER),0);
    lv_obj_t *header=block(root,0,0,800,61,WHITE,0);
    lv_obj_t *mark=block(header,14,10,43,41,GREEN,12);
    label(mark,0,8,43,29,"★",&desk_font_20,WHITE,LV_TEXT_ALIGN_CENTER);
    char name[101];snprintf(name,sizeof name,"%s的学习伙伴",snap.valid?snap.model.name:"桌面");
    label(header,65,7,342,30,name,&desk_font_20,INK,LV_TEXT_ALIGN_LEFT);
    label(header,65,37,340,22,snap.valid?snap.model.day:"等待连接",&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_LEFT);
    label(header,416,18,204,29,snap.busy?"正在确认":link_text[snap.link],&desk_font_20,snap.link==NET_ONLINE?GREEN:RED,LV_TEXT_ALIGN_RIGHT);
    lv_obj_t *wallet=block(header,633,10,153,41,GOLD_BG,12);char stars[40];
    if(snap.valid)snprintf(stars,sizeof stars,"★ %ld 星",(long)snap.model.balance);else strcpy(stars,"★ -- 星");
    label(wallet,0,8,153,27,stars,&desk_font_20,GOLD,LV_TEXT_ALIGN_CENTER);
    content=block(root,14,73,772,337,PAPER,0);
    if(!snap.valid){
        label(content,25,64,722,50,snap.link==NET_UNCONFIGURED?"请先配置学习伙伴":"正在连接家庭服务",&desk_font_20,INK,LV_TEXT_ALIGN_CENTER);
        label(content,30,131,712,44,snap.link==NET_UNCONFIGURED?"在电脑运行 configure.py 并构建":"检查测试热点、电脑端服务与设备访问码",&desk_font_20,MUTED,LV_TEXT_ALIGN_CENTER);
        if(page==FOCUS){lv_obj_clean(content);focus_page();} // independent local timer remains available
    }else switch(page){case HOME:home();break;case TASKS:tasks_page();break;case FOCUS:focus_page();break;case ME:me();break;}
    lv_obj_t *nav=block(root,0,423,800,57,WHITE,0);
    for(int i=0;i<4;i++)btn(nav,9+i*197,7,189,43,page_text[i],page==(page_t)i?PALE:WHITE,page==(page_t)i?GREEN:MUTED,change_page,(void*)(intptr_t)i);
    if(celebrate_until>ms()&&snap.valid){
        banner=block(root,220,73,360,74,GOLD_BG,12);char txt[96];
        snprintf(txt,sizeof txt,"获得 %d 颗星星！",desk_reward(&snap.model));
        label(banner,0,9,360,32,txt,&desk_font_20,GOLD,LV_TEXT_ALIGN_CENTER);
        label(banner,0,43,360,25,"家长审核通过",&lv_font_source_han_sans_sc_16_cjk,GREEN,LV_TEXT_ALIGN_CENTER);
        for(int i=0;i<5;i++)sparkles[i]=label(root,95+i*151,86+i*22,36,31,"★",&desk_font_20,GOLD,LV_TEXT_ALIGN_CENTER);
    } else if(snap.notice!=NOTICE_NONE&&timer_tip_until>ms()){
        banner=block(root,190,373,420,44,INK,12);label(banner,4,8,412,30,notice_text[snap.notice],&desk_font_20,WHITE,LV_TEXT_ALIGN_CENTER);
    }
}
static int mascot_base_y(void){return page==HOME?62:page==FOCUS?147:26;}
static void tick(lv_timer_t *timer){
    (void)timer;uint64_t now=ms();
    if(desk_net_snapshot(&next,snap.change)){
        bool new_notice=next.notice!=snap.notice;
        bool change=next.valid!=snap.valid||next.link!=snap.link||next.busy!=snap.busy||memcmp(&next.model,&snap.model,sizeof snap.model)!=0;
        if(snap.valid&&next.valid&&desk_celebrate(&snap.model,&next.model)){
            celebrate_until=now+3200;change=true;
        }
        if(next.valid&&snap.valid&&strcmp(next.model.day,snap.model.day)){desk_focus_init(&focus,25);change=true;}
        if(new_notice&&next.notice!=NOTICE_NONE){timer_tip_until=now+2200;change=true;}
        snap=next;if(change)render();
    }
    if(desk_focus_tick(&focus,now)&&page==FOCUS)render();
    if(page==FOCUS)update_timer();
    for(int i=0;i<5;i++)if(sparkles[i]){
        if(now>=celebrate_until){lv_obj_delete(sparkles[i]);sparkles[i]=NULL;}
        else lv_obj_set_y(sparkles[i],85+(int)((now/13+i*53)%292));
    }
    if(banner&&now>=celebrate_until&&now>=timer_tip_until){lv_obj_delete(banner);banner=NULL;}
    if(mascot){
        unsigned p=(unsigned)(now%2800)/100;int offset=(p<14?p:28-p)/2;
        if(now<pat_until)offset+=((pat_until-now)/100)%2?8:2;
        lv_obj_set_y(mascot,mascot_base_y()-offset);
        bool blink=(now%3300)<170;
        lv_obj_set_height(eye1,blink?3:15);lv_obj_set_height(eye2,blink?3:15);
        lv_obj_set_width(mouth,snap.model.phase==DESK_APPROVED||now<pat_until?25:18);
        lv_obj_set_height(mouth,snap.model.phase==DESK_APPROVED||now<pat_until?13:8);
    }
}
static const int positions[5][2]={{24,24},{712,24},{712,392},{24,392},{368,208}};
static void diagnostic_render(void);
static void diagnostic_click(lv_event_t *e){
    lv_indev_t *indev=lv_event_get_indev(e);if(!indev)return;
    lv_point_t pt;lv_indev_get_point(indev,&pt);
    int x=positions[diag_step][0],y=positions[diag_step][1];
    if(pt.x<x||pt.x>=x+64||pt.y<y||pt.y>=y+64)return;
    ESP_LOGI(TAG,"touch %u/5: logical x=%ld y=%ld",diag_step+1,(long)pt.x,(long)pt.y);
    if(++diag_step==5){start_app();}else diagnostic_render();
}
static void diagnostic_render(void){
    lv_obj_clean(root);
    const uint32_t bars[]={0xe93131,0x20c653,0x315adf,0xffffff,0x111111};
    for(int i=0;i<5;i++)block(root,i*160,0,160,480,bars[i],0);
    lv_obj_t *card=block(root,195,145,410,178,PAPER,15);
    label(card,12,9,386,31,"色条与五点触摸检查",&desk_font_20,INK,LV_TEXT_ALIGN_CENTER);
    char b[64];snprintf(b,sizeof b,"请点击高亮目标 %u / 5",diag_step+1);
    label(card,12,49,386,36,b,&desk_font_20,INK,LV_TEXT_ALIGN_CENTER);
    label(card,12,99,386,58,"依次四角、中心。若目标与点击不一致，请停止并调整旋转配置。",&lv_font_source_han_sans_sc_16_cjk,MUTED,LV_TEXT_ALIGN_CENTER);
    diag_target=btn(root,positions[diag_step][0],positions[diag_step][1],64,64,"×",0xffc13e,INK,diagnostic_click,NULL);
}
static void start_app(void){
    if(started)return;
    started=true;desk_focus_init(&focus,25);
    snap.link=NET_UNCONFIGURED;
    if(!desk_net_start())snap.link=NET_START_ERROR;
    page=HOME;render();lv_timer_create(tick,100,NULL);
}
void desk_ui_start(lv_display_t *display,bool touch_check){
    root=lv_display_get_screen_active(display);lv_obj_remove_flag(root,LV_OBJ_FLAG_SCROLLABLE);
    if(touch_check){diag_step=0;diagnostic_render();}else start_app();
}
