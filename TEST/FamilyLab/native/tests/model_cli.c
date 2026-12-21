#include "model.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>

static desk_model_t model, prior;
static char payload[DESK_RESPONSE_MAX];
static const char *fixed_key="0123456789abcdef0123456789abcdef";
static void core_test(void){
    desk_focus_t f;
    desk_focus_init(&f,5);assert(f.left_ms==300000&&!f.running);
    desk_focus_toggle(&f,1000);assert(f.running);
    assert(!desk_focus_tick(&f,1500)&&f.left_ms==299500);
    desk_focus_toggle(&f,2000);assert(!f.running&&f.left_ms==299000);
    desk_focus_toggle(&f,10000);assert(f.running);
    assert(!desk_focus_tick(&f,308999)&&f.left_ms==1);
    assert(desk_focus_tick(&f,309000)&&!f.running&&f.left_ms==0);
    desk_focus_toggle(&f,310000);assert(f.running&&f.left_ms==300000);
    strcpy(model.child_id,"abc");strcpy(model.day,"2026-12-21");model.phase=DESK_PENDING;
    prior=model;model.phase=DESK_APPROVED;assert(desk_celebrate(&prior,&model));assert(!desk_celebrate(&model,&model));
    strcpy(model.day,"2026-12-22");assert(!desk_celebrate(&prior,&model));
    strcpy(model.day,"2026-12-21");strcpy(model.child_id,"def");assert(!desk_celebrate(&prior,&model));
    puts("C focus and celebration checks passed");
}
int main(int argc,char **argv){
    if(argc==2&&!strcmp(argv[1],"core")){core_test();return 0;}
    size_t n=fread(payload,1,sizeof payload-1,stdin);if(!feof(stdin))return 2;payload[n]=0;
    if(!desk_decode(payload,&model))return 3;
    if(argc==2&&!strcmp(argv[1],"state")){
        printf("{\"balance\":%ld,\"revision\":%ld,\"version\":%ld,\"phase\":%d,\"done\":%d,\"reward\":%d,\"tasks\":%ld,\"wishes\":%ld,\"ledger\":%ld}\n",
            (long)model.balance,(long)model.revision,(long)model.version,model.phase,desk_done(&model),desk_reward(&model),
            (long)model.task_count,(long)model.wish_count,(long)model.ledger_count);
        return 0;
    }
    desk_action_t a;bool ok=false;
    if(argc==5&&!strcmp(argv[1],"task")){
        desk_task_status_t st=(desk_task_status_t)atoi(argv[3]);
        ok=desk_make_action(&model,DESK_SET_STATUS,argv[2],st,argv[4],&a);
    }else if(argc==3&&!strcmp(argv[1],"submit"))ok=desk_make_action(&model,DESK_SUBMIT,NULL,DESK_TODO,argv[2],&a);
    else if(argc==2&&!strcmp(argv[1],"submit"))ok=desk_make_action(&model,DESK_SUBMIT,NULL,DESK_TODO,fixed_key,&a);
    char out[512];if(!ok||!desk_encode_action(&a,out,sizeof out))return 4;
    puts(out);return 0;
}
