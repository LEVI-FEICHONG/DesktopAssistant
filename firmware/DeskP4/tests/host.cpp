#include "flow.h"
#include "protocol.h"
#include "screen.h"
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <map>
#include <queue>
#include <string>
using namespace desk;
static void tests(){
    assert(parse("CHECK 27 3").code==8 && parse("CHECK 27 3").version==27);
    assert(!parse("CHECK 0 0").code && !parse("CHECK 4294967296 1").code);
    assert(!parse("CHECK 2 0!").code && parse("PAPER V2").code==PAPER);
    assert(!parse("PAPER").code && parse("KEYS").code==KEYS);
    Input buf;
    for(int i=0;i<80;++i)assert(!buf.feed('a'));
    assert(!buf.feed('4') && !parse(buf.feed('\n')).code);
    assert(!buf.feed('3') && parse(buf.feed('\r')).code==3 && !buf.feed('\n'));
    Buttons b;
    assert(!b.sample(1,0) && !b.sample(1,50));
    assert(!b.sample(0,65) && !b.sample(0,110));
    assert(!b.sample(2,111) && !b.sample(0,115) && !b.sample(2,120));
    assert(!b.sample(2,154) && b.sample(2,155)==2 && !b.sample(2,900));
    assert(!b.sample(0,930) && !b.sample(0,970) && !b.sample(3,980) && !b.sample(3,1050) && !b.sample(1,1200) && !b.sample(1,1300));
    Session s;
    auto keys=[&](const char* seq){while(*seq)assert(s.apply(*seq++-'0',s.rev));};
    keys("4");assert(!s.m.phase && !s.rev);
    keys("143");assert(s.m.task[0]==DOING && s.m.count()==0);
    keys("44344344");assert(s.m.count()==3);
    keys("43");assert(s.m.count()==2);keys("14");assert(!s.m.phase);
    keys("1334414"); // return to list, move to last, complete, back, submit
    assert(s.m.count()==3 && s.m.phase==WAIT && s.m.balance()==2);
    keys("44"); assert(s.rev==1);
    assert(s.apply(6,1) && s.m.count()==2 && s.m.note==1 && !s.apply(5,1));
    keys("14414");assert(s.rev==2 && s.m.phase==WAIT && !s.apply(5,1));
    Session restored;assert(restored.load(s.record()) && restored.record()==s.record());
    assert(s.apply(5,2) && !s.apply(5,2) && s.m.balance()==6);
    keys("1444");assert(s.m.phase==PAID && s.m.balance()==6);
    assert(restored.load(s.record()) && restored.m.balance()==6 && !restored.load(0));
    assert(s.apply(9,0) && s.rev==2 && s.m.balance()==2);
}
int main(int argc,char** argv){
    tests();assert(argc==2);
    std::queue<Session> todo;std::map<int,bool> seen;
    todo.push(Session{});
    while(!todo.empty()){
      auto s=todo.front();todo.pop();auto &m=s.m;int id=m.code();
      if(seen[id])continue;
      seen[id]=true;
      assert(m.count()<=3 && m.balance()==(m.phase==PAID?6:2));
      Session t;assert(t.load(s.record()) && s.record()==t.record());
      uint8_t frame[BYTES];render(m,frame);
      FILE* out=fopen((std::string(argv[1])+"/"+std::to_string(id)+".bin").c_str(),"wb");assert(out);
      assert(fwrite(frame,1,BYTES,out)==BYTES);fclose(out);
      printf("%d %d %d %d %d %d %d %d %d",id,m.page,m.pos,m.phase,m.note,m.task[0],m.task[1],m.task[2],m.balance());
      for(int k=1;k<=8;k++){
        Session u=s;u.apply(k,s.rev);
        if(k<=4)assert(u.m.balance()==m.balance());
        if(m.phase && k<=4)assert(u.record()==s.record());
        if(k>=5 && m.phase!=WAIT)assert(u.record()==s.record());
        if(u.m.phase && !m.phase)assert(m.count()==3 && k==4 && m.page==HOME);
        if(k>=6 && m.phase==WAIT)assert(u.m.count()==2 && u.m.note==k-5);
        printf(" %d",u.m.code());todo.push(u);
      }
      puts("");
    }
    fprintf(stderr,"PASS %zu reachable states, %zu transitions, persistence, debounce, stale decisions, one-time stars\n",seen.size(),seen.size()*8);
}
