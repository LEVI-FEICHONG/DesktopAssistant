#include "model.h"
#include "cJSON.h"
#include <string.h>
#include <limits.h>
#include <math.h>

static const char *const tasks[]={"todo","doing","done"};
static const char *const phases[]={"open","pending","returned","approved"};
static const char *const avatars[]={"star","leaf","moon"};
static const char *const tiers[]={"short","middle","long"};
static cJSON *get(const cJSON *j,const char *key) { return cJSON_GetObjectItemCaseSensitive(j,key); }
static bool str(const cJSON *j,const char *k,char *out,size_t cap) {
    const cJSON *v=get(j,k);
    if(!cJSON_IsString(v)||!v->valuestring||strlen(v->valuestring)>=cap) return false;
    memcpy(out,v->valuestring,strlen(v->valuestring)+1);return true;
}
static bool num(const cJSON *j,const char *k,int32_t *out,int32_t low,int32_t high) {
    const cJSON *v=get(j,k);
    if(!cJSON_IsNumber(v)||!isfinite(v->valuedouble)||v->valuedouble<low||v->valuedouble>high) return false;
    int32_t n=(int32_t)v->valuedouble;
    if((double)n!=v->valuedouble)return false;
    *out=n;return true;
}
static int choice(const cJSON *j,const char *k,const char *const *options,int n) {
    const cJSON *v=get(j,k);
    if(!cJSON_IsString(v))return -1;
    for(int i=0;i<n;i++)if(!strcmp(v->valuestring,options[i]))return i;
    return -1;
}
static bool day_ok(const char *s) {
    if(strlen(s)!=10||s[4]!='-'||s[7]!='-')return false;
    for(int i=0;i<10;i++)if(i!=4&&i!=7&&(s[i]<'0'||s[i]>'9'))return false;
    return true;
}
bool desk_decode(const char *json,desk_model_t *m) {
    if(!json||!m)return false;
    cJSON *r=cJSON_ParseWithOpts(json,NULL,1);
    if(!r)return false;
    memset(m,0,sizeof *m);
    bool ok=false;
    int32_t schema=0;char role[8];int field;
    const cJSON *child=get(r,"child"),*daily=get(r,"daily");
    const cJSON *ts=get(r,"tasks"),*ws=get(r,"wishes"),*ls=get(r,"ledger");
    if(!num(r,"schema",&schema,1,1)||!str(r,"role",role,sizeof role)||strcmp(role,"device")
        ||!str(r,"day",m->day,sizeof m->day)||!day_ok(m->day)
        ||!str(child,"id",m->child_id,sizeof m->child_id)||!m->child_id[0]
        ||!str(child,"name",m->name,sizeof m->name)
        ||!num(child,"balance",&m->balance,0,INT32_MAX)
        ||!num(daily,"revision",&m->revision,0,INT32_MAX)
        ||!num(daily,"version",&m->version,0,INT32_MAX)
        ||!str(daily,"note",m->note,sizeof m->note)
        ||!num(r,"wishTotal",&m->wish_total,0,INT32_MAX))goto finish;
    field=choice(child,"avatar",avatars,3);if(field<0)goto finish;m->avatar=field;
    field=choice(daily,"phase",phases,4);if(field<0)goto finish;m->phase=field;
    if(!cJSON_IsArray(ts)||!cJSON_IsArray(ws)||!cJSON_IsArray(ls))goto finish;
    m->task_count=cJSON_GetArraySize(ts);m->wish_count=cJSON_GetArraySize(ws);m->ledger_count=cJSON_GetArraySize(ls);
    if(m->task_count>DESK_MAX_TASKS||m->wish_count>DESK_MAX_WISHES||m->ledger_count>DESK_MAX_LEDGER||m->wish_total<m->wish_count)goto finish;
    for(int i=0;i<m->task_count;i++){
        const cJSON *t=cJSON_GetArrayItem(ts,i);desk_task_t *d=&m->tasks[i];
        if(!str(t,"id",d->id,sizeof d->id)||!d->id[0]||!str(t,"title",d->title,sizeof d->title)
            ||!str(t,"detail",d->detail,sizeof d->detail)||!num(t,"stars",&d->stars,0,99))goto finish;
        for(int j=0;j<i;j++)if(!strcmp(d->id,m->tasks[j].id))goto finish;
        field=choice(t,"status",tasks,3);if(field<0)goto finish;d->status=field;
    }
    for(int i=0;i<m->wish_count;i++){
        const cJSON *w=cJSON_GetArrayItem(ws,i);desk_wish_t *d=&m->wishes[i];int32_t redeemed;
        if(!str(w,"id",d->id,sizeof d->id)||!str(w,"title",d->title,sizeof d->title)
            ||!num(w,"cost",&d->cost,1,99999)||!num(w,"redeemed",&redeemed,0,1))goto finish;
        field=choice(w,"tier",tiers,3);if(field<0)goto finish;d->tier=field;d->redeemed=redeemed==1;
    }
    for(int i=0;i<m->ledger_count;i++){
        const cJSON *l=cJSON_GetArrayItem(ls,i);desk_entry_t *d=&m->ledger[i];
        if(!str(l,"reason",d->reason,sizeof d->reason)||!str(l,"created",d->created,sizeof d->created)
            ||!num(l,"amount",&d->amount,INT32_MIN,INT32_MAX))goto finish;
    }
    ok=true;
finish:
    cJSON_Delete(r);return ok;
}
int desk_done(const desk_model_t *m){int n=0;for(int i=0;i<m->task_count;i++)n+=m->tasks[i].status==DESK_DONE;return n;}
int desk_reward(const desk_model_t *m){int n=0;for(int i=0;i<m->task_count;i++)n+=m->tasks[i].stars;return n;}
bool desk_editable(const desk_model_t *m){return m->phase==DESK_OPEN||m->phase==DESK_RETURNED;}
bool desk_make_action(const desk_model_t *m,desk_op_t op,const char *id,desk_task_status_t status,const char *key,desk_action_t *a){
    if(!m||!a||!desk_editable(m)||!key||strlen(key)!=32||!day_ok(m->day))return false;
    if(op==DESK_SUBMIT){if(m->task_count==0||desk_done(m)!=m->task_count)return false;}
    else if(op==DESK_SET_STATUS){
        if(!id||status<DESK_TODO||status>DESK_DONE)return false;
        int i;for(i=0;i<m->task_count;i++)if(!strcmp(m->tasks[i].id,id))break;
        if(i==m->task_count||m->tasks[i].status==status)return false;
    } else return false;
    memset(a,0,sizeof *a);a->op=op;a->revision=m->revision;a->version=m->version;a->status=status;
    memcpy(a->day,m->day,sizeof a->day);memcpy(a->key,key,33);
    if(op==DESK_SET_STATUS)memcpy(a->id,id,strlen(id)+1);
    return true;
}
bool desk_encode_action(const desk_action_t *a,char *out,size_t cap){
    if(!a||!out||cap<2||cap>INT_MAX)return false;
    cJSON *j=cJSON_CreateObject();if(!j)return false;
    bool ok=cJSON_AddStringToObject(j,"op",a->op==DESK_SUBMIT?"submit":"task_status")
      &&cJSON_AddStringToObject(j,"key",a->key)&&cJSON_AddStringToObject(j,"day",a->day)
      &&cJSON_AddNumberToObject(j,"revision",a->revision)&&cJSON_AddNumberToObject(j,"version",a->version);
    if(a->op==DESK_SET_STATUS)ok=ok&&a->status>=DESK_TODO&&a->status<=DESK_DONE
        &&cJSON_AddStringToObject(j,"id",a->id)&&cJSON_AddStringToObject(j,"status",tasks[a->status]);
    ok=ok&&cJSON_PrintPreallocated(j,out,(int)cap,0);cJSON_Delete(j);return ok;
}
bool desk_celebrate(const desk_model_t *before,const desk_model_t *after){
    return before&&after&&before->child_id[0]&&!strcmp(before->child_id,after->child_id)
        &&!strcmp(before->day,after->day)&&before->phase!=DESK_APPROVED&&after->phase==DESK_APPROVED;
}
void desk_focus_init(desk_focus_t *f,unsigned minutes){
    memset(f,0,sizeof *f);if(minutes!=5&&minutes!=15&&minutes!=25)minutes=25;
    f->total_ms=f->left_ms=minutes*60000U;
}
bool desk_focus_tick(desk_focus_t *f,uint64_t now){
    if(!f->running)return false;
    if(now>=f->deadline_ms){f->running=false;f->left_ms=0;return true;}
    f->left_ms=(uint32_t)(f->deadline_ms-now);return false;
}
void desk_focus_toggle(desk_focus_t *f,uint64_t now){
    if(f->running){desk_focus_tick(f,now);f->running=false;}
    else {if(!f->left_ms)f->left_ms=f->total_ms;f->deadline_ms=now+f->left_ms;f->running=true;}
}
