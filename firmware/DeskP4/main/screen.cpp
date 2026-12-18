#include "screen.h"
#include "labels.h"
#include <cstring>
#include <cassert>

namespace desk {
namespace {
struct Canvas{
 uint8_t *data;
 void dot(int x,int y,bool black=true){
   if(unsigned(x)>=400 || unsigned(y)>=300) {assert(false);return;}
   uint8_t &p=data[y*50+x/8]; unsigned m=0x80u>>(x&7);
   if(black) p&=~m; else p|=m;
 }
 void rect(int x,int y,int w,int h,bool ink=true){
   for(int v=0;v<h;++v) for(int u=0;u<w;++u)dot(x+u,y+v,ink);
 }
 void disc(int x,int y,int w,int h,bool ink=true){
   for(int v=-h;v<=h;++v)for(int u=-w;u<=w;++u)
     if(v*v*w*w+u*u*h*h<=h*h*w*w) dot(x+u,y+v,ink);
 }
 void text(const char *s,int sz,int x,int cy,bool center=false,bool ink=true){
   if(!s || !*s)return;
   for(auto &g:font) if(g.size==sz && !std::strcmp(s,g.str)){
     int left=x-(center?g.w/2:0),y=cy-g.h/2;
     for(int v=0;v<g.h;++v)for(int u=0;u<g.w;++u)
       if(g.pixels[v*((g.w+7)/8)+u/8]&(128>>(u&7))) dot(left+u,y+v,ink);
     return;
   }
   assert(false && "Regenerate labels.h after caption changes");
 }
 void fish(int x,int y,int k=1){
   for(int i=0;i<10*k;i++) rect(x-20*k+i,y-9*k+i,1,18*k-2*i);
   disc(x+2*k,y,14*k,10*k);disc(x+8*k,y-k*2,k*3,k*3,false);disc(x+k*9,y-k*2,k,k);
   disc(x+17*k,y-10*k,2*k,2*k);
   for(int j=0;j<k*3;j++)rect(x-4*k+j,y+j,2*k,1,false);
 }
 void top(const char* title,const Model &m){
   fish(35,27);text(title,23,65,26);
   rect(290,10,98,34);text(m.balance()==2?"可用 2 星":"可用 6 星",19,339,27,true,false);
   rect(12,53,376,2);
 }
 void bar(const char* a,const char* b="",const char* c="",const char* d="",bool highlight=false){
   const char *txt[]={a,b,c,d};rect(0,254,400,2);
   for(int i=0;i<4;i++){
     if(i)rect(100*i,263,1,30);
     bool rev=i==3 && highlight;
     if(rev)rect(301,256,99,44);
     text(txt[i],16,50+i*100,278,true,!rev);
   }
 }
 void mark(int code,int x,int y,bool ink){
   disc(x,y,9,9,ink);disc(x,y,7,7,!ink);
   if(code==DOING)disc(x,y,4,4,ink);
   if(code==DONE){
     disc(x,y,9,9,ink);
     for(int i=0;i<5;i++)rect(x-5+i,y-1+i,2,2,!ink);
     for(int i=0;i<7;i++)rect(x-1+i,y+3-i,2,2,!ink);
   }
 }
 void rule(int x,int y,int w){for(int i=0;i+3<=w;i+=7)rect(x+i,y,3,1);}
};
const char* names[]={"数学第 32 页","阅读 15 分钟","整理书包"};
const char* hint[]={"做完第 1 至 6 题，检查一遍","读完后，说说你最喜欢的部分","对照明天的课表检查书本和文具"};
const char* note[]={"","数学第 4 题还要检查","再说说你读到了什么","再核对一下明天的课表"};
const char* state[]={"未完成","完成中","已完成"};
}
void render(const Model &m,uint8_t *frame){
 std::memset(frame,0xff,BYTES); Canvas g{frame};
 const int n=m.count(),j=m.pos;
 switch(m.page){
 case HOME:
 case LIST:{
   bool list=m.page==LIST;
   g.top(list?"今日事项":"小禾的今天",m);
   const char* count[]={"已做 0 / 3","已做 1 / 3","已做 2 / 3","已做 3 / 3"};
   g.text(count[n],19,16,75);
   for(int i=0;i<3;i++){
     int x=129+87*i;g.rect(x,70,80,10);if(i>=n)g.rect(x+2,72,76,6,false);
     int y=111+i*41;bool sel=list && i==j;
     if(sel)g.rect(11,y-19,378,38);
     g.mark(m.task[i],31,y,!sel);
     g.text(names[i],19,54,y,false,!sel);
     g.text(state[m.task[i]],19,310,y,false,!sel);
     if(i!=2)g.rule(16,y+20,366);
   }
   if(list){
     g.text(m.note==j+1 && m.task[j]!=DONE ? note[j+1] : hint[j],17,200,233,true);
     g.bar("返回","上一项","下一项",m.phase?"只读":"改状态",!m.phase);
   } else {
     const char *msg=m.phase==PAID?"家长已通过，收到了 4 颗星":m.phase==WAIT?"等家长审核，预计奖励 4 星":
       n==3?(m.note?"已补好，按「完成」重新提交":"都做好了，按「完成」交给家长"):
       (m.note && m.task[m.note-1]!=DONE?note[m.note]:"做完三件事，再交给家长");
     g.text(msg,17,200,233,true);
     const char *key[]={"0 / 3","1 / 3","2 / 3","完成"};
     g.bar("今日事项","个人信息","愿望",m.phase==PAID?"已通过":m.phase==WAIT?"待审核":key[n],!m.phase&&n==3);
   }
   break;
 }
 case EDIT:
   g.top("修改状态",m);g.text(names[j],25,200,91,true);
   g.text(m.note==j+1?note[j+1]:hint[j],17,200,128,true);g.rule(27,152,346);
   g.text("当前状态",16,112,182);g.rect(200,165,92,35);g.text(state[m.task[j]],19,246,182,true,false);
   g.text("按下方按键，选择新的状态",17,200,228,true);
   g.bar("返回","未完成","完成中","已完成");break;
 case PROFILE:
   g.top("个人信息",m);g.fish(107,136,3);
   g.text("小禾",23,240,105,true);g.text(m.phase==PAID?"6 颗星":"2 颗星",25,240,151,true);
   g.rule(16,195,368);g.text(m.phase==PAID?"今天的 4 颗星已到账":m.phase==WAIT?"已提交，等家长审核":"通过审核后才能获得星星",17,200,224,true);
   g.bar("返回","今日事项","愿望");break;
 case WISH:{
   g.top("我的愿望",m);
   const char *term[]={"短期","中期","长期"},*wish[]={"周末亲子游戏","一本喜欢的书","全家去海洋馆"},*cost[]={"5 星","20 星","50 星"};
   for(int i=0;i<3;++i){
     int y=86+i*52;g.rect(17,y-14,54,28);g.text(term[i],16,44,y,true,false);
     g.text(wish[i],19,89,y);g.text(cost[i],19,345,y,true);
     if(i<2)g.rule(16,y+26,368);
   }
   g.text("和家长一起兑换愿望",17,200,232,true);g.bar("返回","个人信息");break;
 }
 }
}
}
